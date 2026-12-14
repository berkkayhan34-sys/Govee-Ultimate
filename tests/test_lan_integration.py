# SPDX-License-Identifier: GPL-3.0-or-later
"""Drive the Home Assistant light platform using a fake LAN boundary."""

import json
from ipaddress import IPv4Address
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.govee_ultimate.const import DOMAIN
from custom_components.govee_ultimate.core.lan_protocol import Discovery, LightState
from custom_components.govee_ultimate.core.session import LightSession

pytestmark = pytest.mark.usefixtures("isolate_govee_network")


async def test_discovery_and_light_services(hass: HomeAssistant, monkeypatch) -> None:
    """Register one actual light entity and control it through normal services."""
    monkeypatch.setattr(
        "custom_components.govee_ultimate.runtime.SCAN_RESPONSE_WINDOW", 0
    )
    monkeypatch.setattr("custom_components.govee_ultimate.core.session.SETTLE_TIME", 0)
    init = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(init["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    runtime = result["result"].runtime_data
    assert hass.states.async_all(LIGHT_DOMAIN) == []
    discovery = Discovery("1F:80:C5:32:32:36:72:4E", "H80A4", IPv4Address("192.0.2.10"))
    off = LightState(False, 50, (10, 20, 30), 0)
    on = LightState(True, 50, (10, 20, 30), 0)
    monkeypatch.setattr(runtime.hub, "read", AsyncMock(side_effect=[off, on, off]))
    runtime._discover(discovery)
    runtime._discover(discovery)
    assert isinstance(runtime.devices[discovery.device_id], LightSession)
    await runtime.poll()
    await hass.async_block_till_done()

    lights = hass.states.async_all(LIGHT_DOMAIN)
    assert len(lights) == 1
    entity_id = lights[0].entity_id
    assert lights[0].state == STATE_OFF

    await hass.services.async_call(
        LIGHT_DOMAIN, "turn_on", {"entity_id": entity_id}, blocking=True
    )
    assert (state := hass.states.get(entity_id)) is not None
    assert state.state == STATE_ON
    await hass.services.async_call(
        LIGHT_DOMAIN, "turn_off", {"entity_id": entity_id}, blocking=True
    )
    assert (state := hass.states.get(entity_id)) is not None
    assert state.state == STATE_OFF

    monkeypatch.setattr(runtime.hub, "scan", Mock(side_effect=OSError))
    monkeypatch.setattr(runtime.hub, "read", AsyncMock(return_value=on))
    await runtime.poll()
    assert (state := hass.states.get(entity_id)) is not None
    assert state.state == STATE_ON

    monkeypatch.setattr(
        "custom_components.govee_ultimate.core.session.TRANSITION_INTERVAL", 0.01
    )
    monkeypatch.setattr(
        "custom_components.govee_ultimate.core.session.COMMAND_SPACING", 0
    )
    faded = LightState(True, 30, (100, 110, 120), 0)
    monkeypatch.setattr(runtime.hub, "read", AsyncMock(side_effect=[on, faded]))
    send = Mock()
    monkeypatch.setattr(runtime.hub, "send", send)
    await hass.services.async_call(
        LIGHT_DOMAIN,
        "turn_on",
        {
            "entity_id": entity_id,
            "transition": 0.05,
            "brightness_pct": 30,
            "rgb_color": [100, 110, 120],
        },
        blocking=True,
    )
    commands = [json.loads(call.args[1])["msg"] for call in send.call_args_list]
    levels = [
        frame["data"]["value"] for frame in commands if frame["cmd"] == "brightness"
    ]
    assert levels[0] == 50 and levels[-1] == 30
    assert any(30 < level < 50 for level in levels)
    assert hass.states.get(entity_id).attributes["rgb_color"] == (100, 110, 120)
