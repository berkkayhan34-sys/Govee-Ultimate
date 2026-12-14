# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only capability discovery for authenticated Home Assistant clients."""

from collections import defaultdict
from itertools import islice
from typing import Any

import probatio
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.light import (
    ATTR_MAX_COLOR_TEMP_KELVIN,
    ATTR_MIN_COLOR_TEMP_KELVIN,
    ATTR_SUPPORTED_COLOR_MODES,
    ColorMode,
)
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify

from .coexistence import H60A6_PROVIDER
from .const import CONF_API_KEY, DOMAIN, HUB_TITLE
from .core.effects import RING_SEGMENTS

COMMAND = f"{DOMAIN}/capabilities"
MAX_SCENES = 256


@callback
def register_capabilities(hass: HomeAssistant) -> None:
    """Register the versioned query once for the lifetime of the Core process."""
    websocket_api.async_register_command(hass, _capabilities)


def _light(sku: str, state: State, transport: str) -> dict[str, Any]:
    modes = state.attributes.get(ATTR_SUPPORTED_COLOR_MODES, ())
    minimum = state.attributes.get(ATTR_MIN_COLOR_TEMP_KELVIN)
    maximum = state.attributes.get(ATTR_MAX_COLOR_TEMP_KELVIN)
    white = (
        {"min": minimum, "max": maximum}
        if ColorMode.COLOR_TEMP in modes
        and type(minimum) is int
        and type(maximum) is int
        and 0 < minimum <= maximum
        else None
    )
    return {
        "sku": sku,
        "transports": [transport],
        "active_transport": transport
        if transport == "lan" and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
        else None,
        "colour": any(
            mode in modes
            for mode in (
                ColorMode.RGB,
                ColorMode.RGBW,
                ColorMode.RGBWW,
                ColorMode.HS,
                ColorMode.XY,
            )
        ),
        "white": white,
        "scene_categories": [],
        "segments": None,
        "music_modes": [],
        "frame_rate_max": 0,
    }


def _categories(metadata: list[dict[str, str]]) -> list[dict[str, Any]]:
    grouped = defaultdict(list)
    for scene in islice(metadata, MAX_SCENES):
        grouped[scene["category"]].append(scene["effect"])
    categories = []
    used_ids = set()
    for name, effects in sorted(grouped.items()):
        base = slugify(name) or "scene"
        category_id = base
        suffix = 2
        while category_id in used_ids:
            category_id = f"{base}_{suffix}"
            suffix += 1
        used_ids.add(category_id)
        categories.append({"id": category_id, "label": name, "scenes": sorted(effects)})
    return categories


@callback
@websocket_api.websocket_command({probatio.Required("type"): COMMAND})
def _capabilities(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Report registered lights and capabilities without polling any device."""
    registry = er.async_get(hass)
    user = connection.user
    hubs = []

    def readable_state(entity_id: str | None) -> State | None:
        if entity_id is None:
            return None
        if not user.is_admin and not user.permissions.check_entity(
            entity_id, POLICY_READ
        ):
            return None
        return hass.states.get(entity_id)

    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        runtime = entry.runtime_data
        lights = {}
        for session in runtime.devices.values():
            entity_id = registry.async_get_entity_id(
                Platform.LIGHT, DOMAIN, session.discovery.device_id
            )
            if (state := readable_state(entity_id)) is not None:
                lights[state.entity_id] = _light(session.discovery.sku, state, "lan")

        for provider in hass.config_entries.async_loaded_entries(H60A6_PROVIDER):
            if provider.data.get("sku") != "H60A6":
                continue
            entity_id = registry.async_get_entity_id(
                Platform.LIGHT, H60A6_PROVIDER, f"{provider.entry_id}_main"
            )
            if (state := readable_state(entity_id)) is None:
                continue
            try:
                runtime.actions.bluetooth_client(provider)
            except HomeAssistantError:
                continue
            reported = _light("H60A6", state, "ble")
            zones = {}
            for zone, suffix in (("ring", "ring"), ("centre", "center")):
                zone_id = registry.async_get_entity_id(
                    Platform.LIGHT, H60A6_PROVIDER, f"{provider.entry_id}_{suffix}"
                )
                if (zone_state := readable_state(zone_id)) is not None:
                    zones[zone] = zone_state.entity_id
            reported["segments"] = {
                "layout": "ring_centre",
                "count": RING_SEGMENTS + 1,
                "zones": {
                    "ring": [1, RING_SEGMENTS],
                    "centre": [RING_SEGMENTS + 1] * 2,
                },
                "entities": zones,
            }
            reported["scene_categories"] = _categories(
                runtime.actions.local_scene_metadata(provider)
            )
            lights[state.entity_id] = reported

        if lights or user.is_admin:
            modules = ["lights"]
            if any(light["scene_categories"] for light in lights.values()):
                modules.append("scenes")
            if any(light["segments"] for light in lights.values()):
                modules.append("segments")
            configured = bool(user.is_admin and entry.options.get(CONF_API_KEY))
            hubs.append(
                {
                    "config_entry_id": entry.entry_id,
                    "name": HUB_TITLE,
                    "modules": modules,
                    "cloud": {"configured": configured, "diy_scenes": configured},
                    "lights": dict(sorted(lights.items())),
                }
            )
    connection.send_result(msg["id"], {"version": 1, "hubs": hubs})
