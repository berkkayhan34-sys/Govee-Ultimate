# SPDX-License-Identifier: GPL-3.0-or-later
"""Light entities for BLE-primary Govee lights (whole light, zones, segments)."""

from __future__ import annotations

import logging
from typing import Any

from govee_ble_local import Device, GoveeBleError, Zone
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.util import color as color_util

from .ble import BleLight
from .const import DOMAIN
from .core.lan_protocol import Intent
from .core.session import LightSession
from .drawing import DrawingError
from .effects import (
    DIY_CODE,
    DRAWING_CODE,
    EffectStore,
    forget_upload,
    parse_definition,
)
from .effects import play as play_custom

_LOGGER = logging.getLogger(__name__)
BLACK = (0, 0, 0)


def to_pct(value: int) -> int:
    return max(1, min(100, round(value * 100 / 255)))


def to_ha(value: int | None) -> int | None:
    return None if value is None else round(value * 255 / 100)


class BleEntity(Entity):
    """Common device registry and state plumbing."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, light: BleLight) -> None:
        self.light = light
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, light.address)},
            connections={(CONNECTION_BLUETOOTH, light.address)},
            manufacturer="Govee",
            model=light.sku,
            model_id=light.sku,
            name=light.sku,
        )

    @property
    def available(self) -> bool:
        return self.light.available

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.light.listeners.add(self.async_write_ha_state)
        self.async_on_remove(
            lambda: self.light.listeners.discard(self.async_write_ha_state)
        )

    async def _ble(self, operation) -> None:
        """Run a zone or segment command; it replaces any effect on the light."""

        async def replacing_effect(device: Device) -> None:
            forget_upload(device)
            await operation(device)

        try:
            await self.light.run(replacing_effect)
        except GoveeBleError as err:
            raise HomeAssistantError(
                f"The {self.light.sku} did not accept the Bluetooth command: {err}"
            ) from None


class BleMainLight(BleEntity, LightEntity):
    """The whole light: power, brightness, colour, white and scenes."""

    _attr_name = None
    # Only for the preset effects' translated names (state_attributes.effect).
    _attr_translation_key = "main"
    _attr_supported_color_modes = {ColorMode.RGB, ColorMode.COLOR_TEMP}
    _attr_supported_features = LightEntityFeature.EFFECT

    def __init__(self, light: BleLight, lan: callable, store: EffectStore) -> None:
        super().__init__(light)
        self._lan = lan
        self._store = store
        self._attr_unique_id = light.address

    @property
    def available(self) -> bool:
        if self.light.available:
            return True
        session = self._lan()
        return session is not None and session.online

    def _lan_state(self):
        session = self._lan()
        return session.state if session is not None and session.online else None

    @property
    def min_color_temp_kelvin(self) -> int:
        return (self.light.device and self.light.device.min_kelvin) or 2700

    @property
    def max_color_temp_kelvin(self) -> int:
        return (self.light.device and self.light.device.max_kelvin) or 6500

    @property
    def is_on(self) -> bool | None:
        if self.light.available and (state := self.light.state):
            return state.is_on
        return lan.on if (lan := self._lan_state()) else None

    @property
    def brightness(self) -> int | None:
        if self.light.available and (state := self.light.state):
            return to_ha(state.brightness)
        return to_ha(lan.brightness) if (lan := self._lan_state()) else None

    @property
    def color_mode(self) -> ColorMode:
        state = self.light.state
        if state is not None and state.color_temp_kelvin and not state.scene_code:
            return ColorMode.COLOR_TEMP
        return ColorMode.RGB

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        state = self.light.state
        if state is None:
            return None
        if state.rgb_color:
            return state.rgb_color
        # Segments differ: show the centre panel's colour.
        for segment in reversed(state.segments):
            if segment.rgb:
                return segment.rgb
        return None

    @property
    def color_temp_kelvin(self) -> int | None:
        state = self.light.state
        return state.color_temp_kelvin if state else None

    @property
    def effect_list(self) -> list[str] | None:
        device = self.light.device
        if device is None:
            return None
        try:
            factory = device.scene_names
        except GoveeBleError:
            factory = []
        custom = [name for name in self._store.names() if name not in factory]
        return [*factory, *custom] or None

    @property
    def effect(self) -> str | None:
        device = self.light.device
        if device is None:
            return None
        if self.light.custom_effect and device.state.scene_code in (
            DRAWING_CODE,
            DIY_CODE,
        ):
            return self.light.custom_effect
        try:
            return device.active_scene
        except GoveeBleError:
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """A light group of its own lights (H60A6: the centre panel and the outer ring).

        ``entity_id`` lists them, so Home Assistant and Home Control show the
        light as a group with a light inside for each part. Its scenes stay
        its own: the parts list none.
        """
        device = self.light.device
        if device is None or self.hass is None:
            return None
        try:
            zones = list(device.zones)
        except GoveeBleError:
            return None
        registry = er.async_get(self.hass)
        members = [
            entity_id
            for zone in zones
            if (
                entity_id := registry.async_get_entity_id(
                    "light", DOMAIN, f"{self.light.address}_zone_{zone.name}"
                )
            )
            is not None
        ]
        return {"entity_id": members} if len(members) > 1 else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        effect = kwargs.get(ATTR_EFFECT)
        rgb = kwargs.get(ATTR_RGB_COLOR)
        kelvin = kwargs.get(ATTR_COLOR_TEMP_KELVIN)
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        pct = to_pct(brightness) if brightness is not None else None
        if kelvin is not None:
            kelvin = max(
                self.min_color_temp_kelvin, min(self.max_color_temp_kelvin, kelvin)
            )

        custom = None
        if effect is not None and effect not in (self._factory_scenes() or ()):
            if (definition := self._store.get(effect)) is None:
                raise HomeAssistantError(f"Unknown effect {effect!r}")
            try:
                custom = parse_definition(definition)
            except DrawingError as err:
                raise HomeAssistantError(
                    f"Effect {effect!r} is invalid: {err}"
                ) from None

        async def apply(device: Device) -> None:
            if effect is not None:
                if custom is not None:
                    await play_custom(device, custom)
                else:
                    forget_upload(device)
                    await device.set_scene_by_name(effect)
                self.light.custom_effect = effect if custom is not None else None
                if pct is not None:
                    await device.set_brightness(pct)
                return
            self.light.custom_effect = None
            forget_upload(device)
            await device.turn_on(
                brightness=pct,
                rgb=tuple(rgb) if rgb is not None else None,
                kelvin=kelvin,
            )

        await self._with_lan_fallback(
            apply,
            None
            if effect is not None
            else Intent(
                on=True,
                brightness=pct,
                rgb=tuple(rgb) if rgb is not None else None,
                kelvin=kelvin,
            ),
        )

    def _factory_scenes(self) -> list[str] | None:
        if self.light.device is None:
            return None
        try:
            return self.light.device.scene_names
        except GoveeBleError:
            return None

    async def async_turn_off(self, **kwargs: Any) -> None:
        async def apply(device: Device) -> None:
            await device.turn_off()

        await self._with_lan_fallback(apply, Intent(on=False))

    async def _with_lan_fallback(self, apply, intent: Intent | None) -> None:
        """Bluetooth first; if it fails, LAN for what LAN can express."""
        try:
            await self.light.run(apply)
            return
        except GoveeBleError as err:
            session: LightSession | None = self._lan()
            if intent is None or session is None or not session.online:
                raise HomeAssistantError(
                    f"The {self.light.sku} did not accept the Bluetooth command: {err}"
                ) from None
            _LOGGER.warning(
                "%s: Bluetooth failed (%s); using LAN", self.light.address, err
            )
        try:
            await session.apply(intent)
        except Exception as err:  # the LAN session raises several domain errors
            raise HomeAssistantError(
                f"Neither Bluetooth nor LAN reached the light: {err}"
            ) from None
        self.async_write_ha_state()


class BleZoneLight(BleEntity, LightEntity):
    """One independently switched zone (H60A6: centre panel, outer ring)."""

    _attr_supported_color_modes = {ColorMode.RGB, ColorMode.COLOR_TEMP}

    def __init__(self, light: BleLight, zone: Zone) -> None:
        super().__init__(light)
        self.zone = zone
        self._attr_unique_id = f"{light.address}_zone_{zone.name}"
        self._attr_translation_key = f"zone_{zone.name}"

    @property
    def min_color_temp_kelvin(self) -> int:
        return (self.light.device and self.light.device.min_kelvin) or 2700

    @property
    def max_color_temp_kelvin(self) -> int:
        return (self.light.device and self.light.device.max_kelvin) or 6500

    def _segment(self):
        state = self.light.state
        if state is None:
            return None
        by_index = {segment.index: segment for segment in state.segments}
        for index in self.zone.segments:
            if (segment := by_index.get(index)) is not None:
                return segment
        return None

    @property
    def is_on(self) -> bool | None:
        device = self.light.device
        if device is None:
            return None
        state = device.state
        on = device.zone_is_on(self.zone.name)
        return None if on is None else bool(on and state.is_on)

    @property
    def brightness(self) -> int | None:
        segment = self._segment()
        if segment is not None and segment.brightness is not None:
            return to_ha(segment.brightness)
        return to_ha(self.light.state.brightness) if self.light.state else None

    def _kelvin(self) -> int | None:
        """The zone's white temperature, or None when it shows a colour."""
        device = self.light.device
        if device is None:
            return None
        if kelvin := device.zone_color_temp_kelvin(self.zone.name):
            return kelvin
        # The H60A6 reports no temperature per zone. While the whole light is
        # white (the library clears its temperature once a segment differs),
        # every zone is that white, not the RGB tint its segments report.
        state = device.state
        if state.color_temp_kelvin and not state.scene_code:
            return state.color_temp_kelvin
        return None

    @property
    def color_mode(self) -> ColorMode:
        return ColorMode.COLOR_TEMP if self._kelvin() else ColorMode.RGB

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        segment = self._segment()
        return segment.rgb if segment is not None else None

    @property
    def color_temp_kelvin(self) -> int | None:
        return self._kelvin()

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """A zone of several segments as a light made of zones (Home Control's D-17).

        H60A6: the ring, a zone per wedge. ``entity_id`` lists the wedge lights
        clockwise and ``zone_colors`` their colours as CIE xy, so Home Control
        draws the ring as a gradient light. Only with every wedge light
        enabled: a ring with gaps would put colours on the wrong wedges.
        """
        if len(self.zone.segments) < 2 or self.hass is None:
            return None
        registry = er.async_get(self.hass)
        state = self.light.state
        by_index = {s.index: s for s in state.segments} if state is not None else {}
        fallback = self.rgb_color or (255, 255, 255)
        members, colours = [], []
        for index in self.zone.segments:
            entity_id = registry.async_get_entity_id(
                "light", DOMAIN, f"{self.light.address}_segment_{index}"
            )
            entry = registry.async_get(entity_id) if entity_id else None
            if entry is None or entry.disabled_by is not None:
                return None
            segment = by_index.get(index)
            rgb = segment.rgb if segment is not None and segment.rgb else fallback
            x, y = color_util.color_RGB_to_xy(*rgb)
            members.append(entry.entity_id)
            colours.append([round(x, 4), round(y, 4)])
        return {"entity_id": members, "zone_colors": colours}

    async def async_turn_on(self, **kwargs: Any) -> None:
        rgb = kwargs.get(ATTR_RGB_COLOR)
        kelvin = kwargs.get(ATTR_COLOR_TEMP_KELVIN)
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        name = self.zone.name
        segments = list(self.zone.segments)

        async def apply(device: Device) -> None:
            if not device.state.is_on:
                await device.turn_on()
            if not device.zone_is_on(name):
                await device.set_zone_power(name, True)
            if rgb is not None:
                await device.set_zone_rgb(name, tuple(rgb))
            elif kelvin is not None:
                await device.set_zone_color_temp(
                    name,
                    max(
                        self.min_color_temp_kelvin,
                        min(self.max_color_temp_kelvin, kelvin),
                    ),
                )
            if (
                brightness is not None
                and device.supports_segment_brightness
                and segments
            ):
                await device.set_segment_brightness(segments, to_pct(brightness))

        await self._ble(apply)

    async def async_turn_off(self, **kwargs: Any) -> None:
        name = self.zone.name

        async def apply(device: Device) -> None:
            await device.set_zone_power(name, False)

        await self._ble(apply)


class BleSegmentLight(BleEntity, LightEntity):
    """One addressable segment (H60A6: a ring wedge)."""

    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB
    _attr_entity_registry_enabled_default = False

    def __init__(self, light: BleLight, index: int, number: int) -> None:
        super().__init__(light)
        self.index = index
        self._attr_unique_id = f"{light.address}_segment_{index}"
        self._attr_translation_key = "segment"
        self._attr_translation_placeholders = {"number": str(number)}

    def _segment(self):
        state = self.light.state
        if state is None:
            return None
        return next((s for s in state.segments if s.index == self.index), None)

    @property
    def is_on(self) -> bool | None:
        segment = self._segment()
        if segment is None or segment.rgb is None:
            return None
        return bool(self.light.state.is_on) and segment.rgb not in (BLACK, (1, 1, 1))

    @property
    def brightness(self) -> int | None:
        segment = self._segment()
        return to_ha(segment.brightness) if segment is not None else None

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        segment = self._segment()
        return segment.rgb if segment is not None else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        rgb = kwargs.get(ATTR_RGB_COLOR)
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        index = self.index
        current = self.rgb_color

        async def apply(device: Device) -> None:
            if not device.state.is_on:
                await device.turn_on()
            colour = tuple(rgb) if rgb is not None else None
            if colour is None and (current is None or current in (BLACK, (1, 1, 1))):
                colour = (255, 255, 255)
            if colour is not None:
                await device.set_segment_rgb([index], colour)
            if brightness is not None and device.supports_segment_brightness:
                await device.set_segment_brightness([index], to_pct(brightness))

        await self._ble(apply)

    async def async_turn_off(self, **kwargs: Any) -> None:
        index = self.index

        async def apply(device: Device) -> None:
            await device.set_segment_rgb([index], BLACK)

        await self._ble(apply)


@callback
def entities_for(light: BleLight, lan, store: EffectStore) -> list[Entity]:
    """Build every entity of one BLE-primary light."""
    entities: list[Entity] = [BleMainLight(light, lan, store)]
    if light.sku == "H60A6":
        # Profile facts (govee-ble-local H60A6 profile): zone "main" is
        # segment 12, the centre panel; zone "background" is segments 0-11,
        # the outer ring of 12 wedges.
        entities.append(BleZoneLight(light, Zone("main", 0, (12,))))
        entities.append(BleZoneLight(light, Zone("background", 1, tuple(range(12)))))
        entities.extend(BleSegmentLight(light, i, i + 1) for i in range(12))
    return entities
