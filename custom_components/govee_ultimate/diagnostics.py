# SPDX-License-Identifier: GPL-3.0-or-later
"""Download diagnostics that omit device identifiers and network addresses."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from .const import DOMAIN
from .core.session import LightSession
from .runtime import GoveeConfigEntry, Runtime


def _device_status(runtime: Runtime, device: LightSession) -> dict[str, object]:
    return {
        "sku": device.discovery.sku,
        "wifi_firmware": device.discovery.wifi_version,
        "catalogued_model": runtime.known_model(device.discovery.sku),
        "active_transport": "lan" if device.online else "offline",
        "last_command_result": device.last_command_result,
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: GoveeConfigEntry
) -> dict[str, object]:
    """Return model and operational status only."""
    runtime = entry.runtime_data
    return {
        "lan_listener": "bound" if runtime.lan_bound else "occupied",
        "devices": [
            _device_status(runtime, device)
            for device in runtime.devices.values()
            if device.state is not None
        ],
    }


async def async_get_device_diagnostics(
    hass: HomeAssistant, entry: GoveeConfigEntry, registry_entry: DeviceEntry
) -> dict[str, object]:
    """Return only the selected fixture's redacted LAN record."""
    runtime = entry.runtime_data
    for domain, identity in registry_entry.identifiers:
        if domain == DOMAIN and (device := runtime.devices.get(identity)) is not None:
            return _device_status(runtime, device)
    return {"active_transport": "offline"}
