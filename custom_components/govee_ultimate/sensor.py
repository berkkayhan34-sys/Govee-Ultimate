# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic sensors for transport reachability and command result."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .core.session import LightSession
from .entity import GoveeEntity
from .runtime import GoveeConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoveeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add diagnostic sensors for each verified light."""

    @callback
    def add_diagnostics(device: LightSession) -> None:
        async_add_entities([ActiveTransportSensor(device), CommandResultSensor(device)])

    entry.async_on_unload(entry.runtime_data.listen(add_diagnostics))


class ActiveTransportSensor(GoveeEntity, SensorEntity):
    """Report whether LAN recently answered a status read."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "active_transport"

    def __init__(self, session: LightSession) -> None:
        super().__init__(session)
        self._attr_unique_id = f"{session.discovery.device_id}_active_transport"

    @property
    def native_value(self) -> str:
        return "lan" if self.session.online else "offline"


class CommandResultSensor(GoveeEntity, SensorEntity):
    """Report the last attempted change and its verification outcome."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "last_command_result"

    def __init__(self, session: LightSession) -> None:
        super().__init__(session)
        self._attr_unique_id = f"{session.discovery.device_id}_last_command_result"

    @property
    def native_value(self) -> str | None:
        return self.session.last_command_result
