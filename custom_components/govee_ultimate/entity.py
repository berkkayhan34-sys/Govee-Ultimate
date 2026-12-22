# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared registry and update behavior for a Govee light's entities."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .core.session import LightSession


class GoveeEntity(Entity):
    """Associate an entity with its physical device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, session: LightSession) -> None:
        self.session = session
        discovery = session.discovery
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, discovery.device_id)},
            manufacturer="Govee",
            # The model as well as the model id: Home Assistant's frontend is
            # given the model only, and Home Control's catalogue entries for a
            # model (home_control.json) are matched by it.
            model=discovery.sku,
            model_id=discovery.sku,
            name=discovery.sku,
            sw_version=discovery.wifi_version,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.session.listeners.add(self.async_write_ha_state)
        self.async_on_remove(
            lambda: self.session.listeners.discard(self.async_write_ha_state)
        )
