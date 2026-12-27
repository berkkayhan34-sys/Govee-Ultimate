# SPDX-License-Identifier: GPL-3.0-or-later
"""Govee Ultimate integration entry lifecycle."""

import logging
from errno import EADDRINUSE
from ipaddress import IPv4Address
from pathlib import Path

from aiohttp import web
from govee_ble_local.scenes import load_scenes
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.network import async_get_enabled_source_ips
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from . import effect_services
from .ble import BLE_PRIMARY_SKUS
from .const import DOMAIN
from .lan_scenes import load_lan_scenes, offered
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
    """Serve the Home Control menu."""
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
    # Read govee-ble-local's bundled scene catalogue off the event loop once;
    # the light entities then read scene names from memory.
    for sku in BLE_PRIMARY_SKUS:
        await hass.async_add_executor_job(load_scenes, sku)
    lan_scenes = offered(await hass.async_add_executor_job(load_lan_scenes))
    runtime = Runtime(hass, entry, interfaces, ranges, lan_scenes)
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

    await runtime.effects.load()
    entry.runtime_data = runtime
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await runtime.close()
        raise
    runtime.cloud.register()
    effect_services.register(hass, runtime)
    runtime.ble.start()
    if runtime.lan_bound:
        runtime.start(entry, hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GoveeConfigEntry) -> bool:
    """Unload the entity platforms and release the shared LAN listener."""
    entry.runtime_data.unloading = True
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        entry.runtime_data.unloading = False
        return False
    effect_services.unregister(hass)
    entry.runtime_data.cloud.close()
    await entry.runtime_data.close()
    return True


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: GoveeConfigEntry, device_entry
) -> bool:
    """Allow removing a stale device; a light that is still present is re-added on discovery."""
    return True
