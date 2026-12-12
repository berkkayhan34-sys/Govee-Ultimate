# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise HA actions without a radio or live fixture."""

from errno import EADDRINUSE
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import voluptuous as vol
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.govee_ultimate.coexistence import (
    H60A6_PROVIDER,
    LIST_LOCAL_SCENES,
    PLAY_EFFECT,
    SET_SEGMENT,
)
from custom_components.govee_ultimate.const import DOMAIN

pytestmark = pytest.mark.usefixtures("isolate_govee_network")


async def _setup(hass: HomeAssistant):
    init = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(init["flow_id"], {})
    await hass.async_block_till_done()
    return result["result"]


async def test_port_conflict_keeps_actions_available(hass: HomeAssistant, monkeypatch):
    start = monkeypatch.setattr
    component = "custom_components.govee_ultimate"
    start(
        f"{component}.transports.lan.LanHub.open",
        AsyncMock(side_effect=OSError(EADDRINUSE, "busy")),
    )
    entry = await _setup(hass)
    assert not entry.runtime_data.lan_bound
    entry.runtime_data.start.assert_not_called()
    assert hass.services.has_service(DOMAIN, SET_SEGMENT)
    assert hass.services.has_service(DOMAIN, PLAY_EFFECT)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not hass.services.has_service(DOMAIN, PLAY_EFFECT)
    assert not hass.services.has_service(DOMAIN, LIST_LOCAL_SCENES)


async def test_local_scene_metadata_excludes_transport_data(hass: HomeAssistant):
    await _setup(hass)
    entry = MockConfigEntry(domain=H60A6_PROVIDER, data={"sku": "H60A6"})
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    registry = er.async_get(hass)
    main = registry.async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
    )
    ring = registry.async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_ring", config_entry=entry
    )
    catalogue = {
        "Scene: Ocean": SimpleNamespace(
            name="Ocean",
            category="Natural",
            scene_code=42,
            scene_param="private-payload",
        )
    }
    hass.data[H60A6_PROVIDER] = {
        "coordinators": {entry.entry_id: SimpleNamespace(scenes=catalogue)}
    }
    response = await hass.services.async_call(
        DOMAIN,
        LIST_LOCAL_SCENES,
        {"entity_id": main.entity_id},
        blocking=True,
        return_response=True,
    )
    assert response == {
        "scenes": [{"effect": "Scene: Ocean", "name": "Ocean", "category": "Natural"}]
    }
    with pytest.raises(HomeAssistantError, match="Select the main light"):
        await hass.services.async_call(
            DOMAIN,
            LIST_LOCAL_SCENES,
            {"entity_id": ring.entity_id},
            blocking=True,
            return_response=True,
        )


async def test_light_action_requires_confirmation_and_resolves_provider(
    hass: HomeAssistant, monkeypatch
):
    await _setup(hass)
    entry = MockConfigEntry(
        domain=H60A6_PROVIDER,
        data={
            "sku": "H60A6",
            "ble_address": "02:00:00:00:00:01",
            "transport_mode": "wifi_preferred",
        },
    )
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    entity = er.async_get(hass).async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
    )
    zone = er.async_get(hass).async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_center", config_entry=entry
    )
    hass.states.async_set(entity.entity_id, "on")
    recorded = []

    async def set_segment_provider(call):
        recorded.append(dict(call.data))

    hass.services.async_register("light", "turn_on", set_segment_provider)
    data = {
        "entity_id": entity.entity_id,
        "segment": "center",
        "rgb_color": [10, 20, 30],
    }
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, SET_SEGMENT, data, blocking=True)
    await hass.services.async_call(
        DOMAIN, SET_SEGMENT, {**data, "confirm": True}, blocking=True
    )
    assert recorded == [{"entity_id": zone.entity_id, "rgb_color": [10, 20, 30]}]

    hass.states.async_set(entity.entity_id, "off")
    with pytest.raises(HomeAssistantError, match="requires a powered-on H60A6"):
        entry_data = {**entry.data, "host": "192.168.1.100"}
        hass.config_entries.async_update_entry(entry, data=entry_data)
        await hass.services.async_call(
            DOMAIN,
            PLAY_EFFECT,
            {
                "entity_id": entity.entity_id,
                "confirm": True,
                "frames_per_second": 5,
                "arm_delay_ms": 200,
                "duration": 3,
            },
            blocking=True,
        )
