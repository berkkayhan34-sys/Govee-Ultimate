# SPDX-License-Identifier: GPL-3.0-or-later
"""Govee Ultimate integration entry lifecycle."""

import logging
from errno import EADDRINUSE
from ipaddress import IPv4Address
from pathlib import Path

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.network import async_get_enabled_source_ips
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .capabilities import register_capabilities
from .const import DOMAIN
from .migration import ACTIONS as MIGRATION_ACTIONS
from .migration import register_migration
from .runtime import GoveeConfigEntry, LanListener, Runtime, load_temperature_ranges

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = (Platform.LIGHT, Platform.SENSOR)


class MenuView(HomeAssistantView):
    """Serve the read-only Home Control script without intermediary caches."""

    url = "/govee_ultimate_static/menu-v1.js"
    extra_urls = ["/govee_ultimate_static/menu.js"]
    name = "govee_ultimate:menu"
    requires_auth = False

    async def get(self, _request: web.Request) -> web.FileResponse:
        return web.FileResponse(
            Path(__file__).with_name("static") / "menu.js",
            headers={
                "Cache-Control": "no-store",
                "Content-Type": "application/javascript; charset=utf-8",
            },
        )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the capability query and serve the Home Control menu."""
    register_capabilities(hass)
    if (http := getattr(hass, "http", None)) is not None:
        http.register_view(MenuView)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GoveeConfigEntry) -> bool:
    """Start one exclusive UDP listener and the entity platforms."""
    interfaces = tuple(
        address
        for address in await async_get_enabled_source_ips(hass)
        if isinstance(address, IPv4Address)
    )
    ranges = await hass.async_add_executor_job(load_temperature_ranges)
    runtime = Runtime(hass, entry, interfaces, ranges)
    if interfaces:
        try:
            await runtime.hub.open()
        except OSError as error:
            if error.errno != EADDRINUSE:
                raise ConfigEntryNotReady(
                    "Could not open the Govee LAN listener on UDP port 4002"
                ) from None
            runtime.lan_listener = LanListener.OCCUPIED
            _LOGGER.warning(
                "UDP 4002 is occupied; Govee Ultimate actions will coexist without a LAN listener"
            )
        else:
            runtime.lan_listener = LanListener.BOUND
    else:
        _LOGGER.info(
            "No enabled IPv4 interfaces; Govee Ultimate will start without LAN"
        )

    entry.runtime_data = runtime
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await runtime.close()
        raise
    runtime.actions.register()
    runtime.cloud.register()
    register_migration(hass, entry, runtime.devices)
    if runtime.lan_bound:
        runtime.start(entry, hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GoveeConfigEntry) -> bool:
    """Unload the entity platforms and release the shared LAN listener."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    for action in MIGRATION_ACTIONS:
        hass.services.async_remove(DOMAIN, action)

    entry.runtime_data.cloud.close()
    await entry.runtime_data.actions.close()
    await entry.runtime_data.close()
    return True
