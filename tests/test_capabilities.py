# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the registered capabilities command and entity permissions."""

import json
from ipaddress import IPv4Address
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.govee_ultimate.capabilities import COMMAND
from custom_components.govee_ultimate.coexistence import H60A6_PROVIDER
from custom_components.govee_ultimate.const import CONF_API_KEY, DOMAIN
from custom_components.govee_ultimate.core.lan_protocol import Discovery, LightState

pytestmark = pytest.mark.usefixtures("isolate_govee_network")
FIXTURE_KEY = "fixture-only-not-a-secret"


async def test_capabilities_registration_loaded_hub_and_provider(
    hass, hass_ws_client, monkeypatch
):
    hub = MockConfigEntry(domain=DOMAIN, options={CONF_API_KEY: FIXTURE_KEY})
    hub.add_to_hass(hass)
    assert await hass.config_entries.async_setup(hub.entry_id)
    runtime = hub.runtime_data
    discovery = Discovery("1F:80:C5:32:32:36:72:4E", "H80A4", IPv4Address("192.0.2.10"))
    monkeypatch.setattr(
        runtime.hub,
        "read",
        AsyncMock(return_value=LightState(False, 50, (10, 20, 30), 0)),
    )
    runtime._discover(discovery)
    await runtime._refresh(runtime.devices[discovery.device_id])
    await hass.async_block_till_done()

    provider = MockConfigEntry(domain=H60A6_PROVIDER, data={"sku": "H60A6"})
    provider.add_to_hass(hass)
    provider._async_set_state(hass, ConfigEntryState.LOADED, None)
    registry = er.async_get(hass)
    ids = {}
    for suffix in ("main", "ring", "center"):
        row = registry.async_get_or_create(
            "light",
            H60A6_PROVIDER,
            f"{provider.entry_id}_{suffix}",
            config_entry=provider,
        )
        ids[suffix] = row.entity_id
        hass.states.async_set(
            row.entity_id,
            "off",
            {
                "supported_color_modes": ["rgb", "color_temp"],
                "min_color_temp_kelvin": 2200,
                "max_color_temp_kelvin": 6500,
            },
        )
    read = AsyncMock()
    write = AsyncMock()
    radio = SimpleNamespace(
        ble_enabled=True,
        async_get_ble_status=read,
        ble=SimpleNamespace(async_send_packets=write),
    )
    hass.data[H60A6_PROVIDER] = {
        "coordinators": {
            provider.entry_id: SimpleNamespace(
                client=radio,
                scenes={
                    "Scene: Ocean": SimpleNamespace(name="Ocean", category="Natural")
                },
            )
        }
    }
    socket = await hass_ws_client(hass)
    await socket.send_json({"id": 1, "type": COMMAND})
    reply = await socket.receive_json()
    assert reply["success"] is True
    assert reply["result"]["version"] == 1
    (result,) = reply["result"]["hubs"]
    assert result["config_entry_id"] == hub.entry_id
    assert result["cloud"] == {"configured": True, "diy_scenes": True}
    assert result["modules"] == ["lights", "scenes", "segments"]
    assert FIXTURE_KEY not in json.dumps(reply)
    assert str(discovery.host) not in json.dumps(reply)
    assert discovery.device_id not in json.dumps(reply)
    lan = next(light for light in result["lights"].values() if light["sku"] == "H80A4")
    assert lan["transports"] == ["lan"]
    assert lan["white"] == {"min": 2000, "max": 9000}
    assert lan["active_transport"] == "lan"
    ceiling = result["lights"][ids["main"]]
    assert ceiling["transports"] == ["ble"]
    assert ceiling["scene_categories"] == [
        {"id": "natural", "label": "Natural", "scenes": ["Scene: Ocean"]}
    ]
    assert ceiling["segments"] == {
        "layout": "ring_centre",
        "count": 13,
        "zones": {"ring": [1, 12], "centre": [13, 13]},
        "entities": {"ring": ids["ring"], "centre": ids["center"]},
    }

    handler, _ = hass.data["websocket_api"][COMMAND]
    checker = Mock(
        side_effect=lambda entity, policy: (
            policy == POLICY_READ and entity in {ids["main"], ids["ring"]}
        )
    )
    restricted = SimpleNamespace(
        user=SimpleNamespace(
            is_admin=False, permissions=SimpleNamespace(check_entity=checker)
        ),
        send_result=Mock(),
    )
    handler(hass, restricted, {"id": 2, "type": COMMAND})
    (visible,) = restricted.send_result.call_args.args[1]["hubs"]
    assert visible["cloud"] == {"configured": False, "diy_scenes": False}
    assert list(visible["lights"]) == [ids["main"]]
    assert visible["lights"][ids["main"]]["segments"]["entities"] == {
        "ring": ids["ring"]
    }
    assert ids["center"] not in json.dumps(visible)
    read.assert_not_awaited()
    write.assert_not_awaited()

    assert await hass.config_entries.async_unload(hub.entry_id)
    await socket.send_json({"id": 3, "type": COMMAND})
    assert (await socket.receive_json())["result"] == {"version": 1, "hubs": []}
