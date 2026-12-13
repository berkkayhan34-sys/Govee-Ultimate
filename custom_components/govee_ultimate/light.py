# SPDX-License-Identifier: GPL-3.0-or-later
"""Home Assistant light entities backed by confirmed LAN state."""

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
    ATTR_TRANSITION,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .core.lan_protocol import RGB, Intent
from .core.session import CommandUnconfirmedError, LightSession, UnsafeLanPowerOffError
from .entity import GoveeEntity
from .runtime import GoveeConfigEntry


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
            [GoveeLight(device, runtime.temperature_range(device.discovery.sku))]
        )

    entry.async_on_unload(runtime.listen(add_light))


class GoveeLight(GoveeEntity, LightEntity):
    """A local light whose state is updated solely by device observations."""

    _attr_name = None
    _attr_supported_color_modes = {ColorMode.RGB, ColorMode.COLOR_TEMP}
    _attr_supported_features = LightEntityFeature.TRANSITION

    def __init__(self, session: LightSession, white_range: tuple[int, int]) -> None:
        super().__init__(session)
        self._attr_unique_id = session.discovery.device_id
        self._attr_min_color_temp_kelvin, self._attr_max_color_temp_kelvin = white_range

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
        return ColorMode.COLOR_TEMP if state.kelvin else ColorMode.RGB

    @property
    def rgb_color(self) -> RGB | None:
        return state.rgb if (state := self.session.state) and not state.kelvin else None

    @property
    def color_temp_kelvin(self) -> int | None:
        return (state.kelvin or None) if (state := self.session.state) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        kelvin = kwargs.get(ATTR_COLOR_TEMP_KELVIN)
        rgb = kwargs.get(ATTR_RGB_COLOR)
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
