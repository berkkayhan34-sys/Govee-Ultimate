# SPDX-License-Identifier: GPL-3.0-or-later
"""Home Assistant light entities backed by confirmed LAN state, and the effects they play."""

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    ATTR_TRANSITION,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import color as color_util

from .ble import BleLight
from .ble_light import entities_for
from .const import DOMAIN
from .core.lan_protocol import RGB, Intent
from .core.session import (
    CommandUnconfirmedError,
    LightSession,
    UnsafeLanPowerOffError,
)
from .entity import GoveeEntity
from .flows import Flow, flows_for
from .lan_scenes import LanScene
from .runtime import GoveeConfigEntry
from .sections import section_frames, sections_of


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoveeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add exactly one light entity per verified LAN device."""
    runtime = entry.runtime_data

    @callback
    def add_light(device: LightSession) -> None:
        async_add_entities(
            [
                GoveeLight(
                    device,
                    runtime.temperature_range(device.discovery.sku),
                    runtime.lan_scenes(device.discovery.sku),
                    flows_for(device.discovery.sku),
                    runtime.flow_players,
                ),
                *(
                    SectionLight(device, index)
                    for index in range(sections_of(device.discovery.sku))
                ),
            ]
        )

    entry.async_on_unload(runtime.listen(add_light))

    @callback
    def add_ble_light(light: BleLight) -> None:
        async_add_entities(
            entities_for(light, lambda: runtime.lan_for(light), runtime.effects)
        )

    entry.async_on_unload(runtime.listen_ble(add_ble_light))


class GoveeLight(GoveeEntity, LightEntity):
    """A local light whose state is updated solely by device observations.

    A model with bundled Govee scenes lists them as effects; the light plays a
    scene itself. A streamed effect (flows.py) is sent picture by picture and
    takes the place of a scene of the same name. The status does not say
    which effect plays, so the effect shown is the last one started here,
    until a colour or white is set here. A change made elsewhere (the Govee
    app) is not seen.
    """

    _attr_name = None
    _attr_supported_color_modes = {ColorMode.RGB, ColorMode.COLOR_TEMP}

    def __init__(
        self,
        session: LightSession,
        white_range: tuple[int, int],
        scenes: Mapping[str, LanScene],
        flows: Mapping[str, Flow],
        flow_players: dict[str, Callable[..., Awaitable[None]]],
    ) -> None:
        super().__init__(session)
        self._flow_players = flow_players
        self._attr_unique_id = session.discovery.device_id
        self._attr_min_color_temp_kelvin, self._attr_max_color_temp_kelvin = white_range
        self._scenes = scenes
        self._flows = flows
        self._effect: str | None = None
        self._attr_supported_features = LightEntityFeature.TRANSITION
        if effects := list(dict.fromkeys((*scenes, *flows))):
            self._attr_supported_features |= LightEntityFeature.EFFECT
            self._attr_effect_list = effects

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._flows:
            device_id = self.session.discovery.device_id
            self._flow_players[device_id] = self.play_flow
            self.async_on_remove(lambda: self._flow_players.pop(device_id, None))

    @property
    def available(self) -> bool:
        return self.session.online

    @property
    def is_on(self) -> bool | None:
        return state.on if (state := self.session.state) else None

    @property
    def brightness(self) -> int | None:
        return (
            round(state.brightness * 255 / 100)
            if (state := self.session.state)
            else None
        )

    @property
    def color_mode(self) -> ColorMode | None:
        if (state := self.session.state) is None:
            return None
        if self.session.sections is not None:
            return ColorMode.RGB
        return ColorMode.COLOR_TEMP if state.kelvin else ColorMode.RGB

    @property
    def effect(self) -> str | None:
        return self._effect if self.is_on and self.session.sections is None else None

    @property
    def rgb_color(self) -> RGB | None:
        if self.session.sections is not None:
            return self.session.sections[0]
        return state.rgb if (state := self.session.state) and not state.kelvin else None

    @property
    def color_temp_kelvin(self) -> int | None:
        if self.session.sections is not None:
            return None
        return (state.kelvin or None) if (state := self.session.state) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """A strip whose sections are all enabled, as a light made of zones (Home Control's D-17).

        ``entity_id`` lists the section lights from the strip's start and
        ``zone_colors`` their colours as CIE xy. With one of them disabled the
        strip is a light of one colour.
        """
        discovery = self.session.discovery
        if self.hass is None or not (count := sections_of(discovery.sku)):
            return None
        registry = er.async_get(self.hass)
        members = []
        for index in range(count):
            entity_id = registry.async_get_entity_id(
                "light", DOMAIN, section_unique_id(discovery.device_id, index)
            )
            entry = registry.async_get(entity_id) if entity_id else None
            if entry is None or entry.disabled_by is not None:
                return None
            members.append(entry.entity_id)
        colours = [
            color_util.color_RGB_to_xy(*rgb)
            for rgb in self.session.sections or (self.session.whole_colour,) * count
        ]
        return {
            "entity_id": members,
            "zone_colors": [[round(x, 4), round(y, 4)] for x, y in colours],
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        kelvin = kwargs.get(ATTR_COLOR_TEMP_KELVIN)
        rgb = kwargs.get(ATTR_RGB_COLOR)
        if (effect := kwargs.get(ATTR_EFFECT)) is not None:
            if rgb is not None or kelvin is not None:
                raise HomeAssistantError("Choose either an effect or a colour")
            await self._play(effect)
            if brightness is None:
                return
        try:
            intent = Intent(
                on=True,
                brightness=max(1, round(brightness * 100 / 255))
                if brightness is not None
                else None,
                rgb=tuple(rgb) if rgb is not None else None,
                kelvin=(
                    min(
                        self.max_color_temp_kelvin,
                        max(self.min_color_temp_kelvin, kelvin),
                    )
                    if kelvin is not None
                    else None
                ),
            )
        except ValueError as error:
            raise HomeAssistantError(str(error)) from None
        await self._apply(intent, kwargs.get(ATTR_TRANSITION))
        if rgb is not None or kelvin is not None:
            self._effect = None
            self.async_write_ha_state()

    async def play_flow(
        self, name: str, colours: Sequence[RGB] | None, speed: float | None
    ) -> None:
        """Stream the effect ``name`` in these colours and at this speed (None: its own)."""
        if (flow := self._flows.get(name)) is None:
            raise ServiceValidationError(
                f"{self.entity_id} has no effect called {name!r} that takes colours"
            )
        try:
            painter = flow(colours, speed)
        except ValueError as error:
            raise ServiceValidationError(str(error)) from None
        await self._start(name, self.session.stream(painter))

    async def _play(self, name: str) -> None:
        if (flow := self._flows.get(name)) is not None:
            start = self.session.stream(flow(None, None))
        elif (scene := self._scenes.get(name)) is not None:
            try:
                frames = scene.frames()
            except ValueError as error:  # the bundled data, checked when fetched
                raise HomeAssistantError(
                    f"The scene {name!r} cannot be sent: {error}"
                ) from None
            start = self.session.play_frames(frames)
        else:
            raise HomeAssistantError(f"This light has no effect called {name!r}")
        await self._start(name, start)

    async def _start(self, name: str, start: Awaitable[None]) -> None:
        try:
            await start
        except CommandUnconfirmedError:
            raise HomeAssistantError(
                "The Govee light did not confirm the LAN command."
            ) from None
        self._effect = name
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._apply(Intent(on=False), kwargs.get(ATTR_TRANSITION))

    async def _apply(self, intent: Intent, transition: float | None) -> None:
        try:
            await self.session.apply(intent, transition=transition)
        except UnsafeLanPowerOffError:
            raise HomeAssistantError(
                "LAN power-off is blocked for H60A6 with Wi-Fi firmware below 1.00.49 "
                "or an unreadable version because the fixture can reboot and turn back on."
            ) from None
        except CommandUnconfirmedError:
            raise HomeAssistantError(
                "The Govee light did not confirm the LAN command."
            ) from None


def section_unique_id(device_id: str, index: int) -> str:
    return f"{device_id}_segment_{index}"


class SectionLight(GoveeEntity, LightEntity):
    """One part of a strip, with a still colour of its own.

    Brightness and power are the whole strip's. Disabled until someone wants
    the strip in sections.
    """

    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB
    _attr_translation_key = "section"
    _attr_entity_registry_enabled_default = False

    def __init__(self, session: LightSession, index: int) -> None:
        super().__init__(session)
        self.index = index
        self._attr_unique_id = section_unique_id(session.discovery.device_id, index)
        self._attr_translation_placeholders = {"number": str(index + 1)}

    @property
    def available(self) -> bool:
        return self.session.online

    @property
    def is_on(self) -> bool | None:
        return state.on if (state := self.session.state) else None

    @property
    def brightness(self) -> int | None:
        state = self.session.state
        return round(state.brightness * 255 / 100) if state else None

    @property
    def rgb_color(self) -> RGB | None:
        if self.session.sections is not None:
            return self.session.sections[self.index]
        return self.session.whole_colour if self.session.state else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        rgb = kwargs.get(ATTR_RGB_COLOR)
        level = max(1, round(brightness * 100 / 255)) if brightness else None
        sku = self.session.discovery.sku
        try:
            if rgb is None:
                await self.session.apply(Intent(on=True, brightness=level))
            else:
                await self.session.paint_sections(
                    {self.index: tuple(rgb)},
                    sections_of(sku),
                    lambda colours: section_frames(sku, colours),
                    level,
                )
        except CommandUnconfirmedError:
            raise HomeAssistantError(
                "The Govee light did not confirm the LAN command."
            ) from None

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the whole strip off."""
        try:
            await self.session.apply(Intent(on=False))
        except CommandUnconfirmedError:
            raise HomeAssistantError(
                "The Govee light did not confirm the LAN command."
            ) from None
