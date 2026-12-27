# SPDX-License-Identifier: GPL-3.0-or-later
"""Drive the Home Assistant light platform using a fake LAN boundary."""

import asyncio
import base64
import json
from ipaddress import IPv4Address
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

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


async def test_strip_plays_its_govee_scenes(hass: HomeAssistant, monkeypatch) -> None:
    """A model with bundled scenes lists them and plays one over the pass-through."""
    monkeypatch.setattr(
        "custom_components.govee_ultimate.runtime.SCAN_RESPONSE_WINDOW", 0
    )
    monkeypatch.setattr("custom_components.govee_ultimate.core.session.SETTLE_TIME", 0)
    monkeypatch.setattr(
        "custom_components.govee_ultimate.core.session.COMMAND_SPACING", 0
    )
    init = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(init["flow_id"], {})
    await hass.async_block_till_done()
    runtime = result["result"].runtime_data
    discovery = Discovery("00:11:AA:BB:CC:DD:EE:02", "H612F", IPv4Address("192.0.2.20"))
    on = LightState(True, 50, (10, 20, 30), 0)
    monkeypatch.setattr(runtime.hub, "read", AsyncMock(return_value=on))
    runtime._discover(discovery)
    await runtime.poll()
    await hass.async_block_till_done()
    (light,) = hass.states.async_all(LIGHT_DOMAIN)
    entity_id = light.entity_id
    device = dr.async_get(hass).async_get(
        er.async_get(hass).async_get(entity_id).device_id
    )
    assert (device.model, device.model_id) == ("H612F", "H612F"), (
        "the frontend gets the model; Home Control matches catalogue entries by it"
    )
    assert "Halloween" in light.attributes["effect_list"]
    assert "Aurora" not in light.attributes["effect_list"], (
        "a scene that drops frames on the strip is never offered"
    )
    assert len(light.attributes["effect_list"]) == 12, "11 scenes and Fade"
    assert light.attributes.get("effect") is None

    send = Mock()
    monkeypatch.setattr(runtime.hub, "send", send)
    await hass.services.async_call(
        LIGHT_DOMAIN,
        "turn_on",
        {"entity_id": entity_id, "effect": "Halloween"},
        blocking=True,
    )
    commands = [json.loads(call.args[1])["msg"] for call in send.call_args_list]
    assert [c["cmd"] for c in commands] == ["turn", "ptReal"]
    assert hass.states.get(entity_id).attributes["effect"] == "Halloween"

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            LIGHT_DOMAIN,
            "turn_on",
            {"entity_id": entity_id, "effect": "Halloween", "rgb_color": [1, 2, 3]},
            blocking=True,
        )

    monkeypatch.setattr(
        runtime.hub, "read", AsyncMock(return_value=LightState(True, 50, (1, 2, 3), 0))
    )
    await hass.services.async_call(
        LIGHT_DOMAIN,
        "turn_on",
        {"entity_id": entity_id, "rgb_color": [1, 2, 3]},
        blocking=True,
    )
    assert hass.states.get(entity_id).attributes.get("effect") is None

    # Rainbow is streamed, in the place of the light's own Rainbow.
    effects = light.attributes["effect_list"]
    assert effects.count("Rainbow") == 1
    send.reset_mock()
    await hass.services.async_call(
        LIGHT_DOMAIN,
        "turn_on",
        {"entity_id": entity_id, "effect": "Rainbow"},
        blocking=True,
    )
    await asyncio.sleep(0.1)  # a few pictures
    assert hass.states.get(entity_id).attributes["effect"] == "Rainbow"
    await hass.services.async_call(
        LIGHT_DOMAIN,
        "turn_on",
        {"entity_id": entity_id, "rgb_color": [1, 2, 3]},
        blocking=True,
    )
    sent = [
        base64.b64decode(m["data"]["pt"]).hex()[:12]
        if m["cmd"] == "razer"
        else m["cmd"]
        for m in (json.loads(call.args[1])["msg"] for call in send.call_args_list)
    ]
    assert sent[:2] == ["turn", "bb0001b1010a"]
    assert sent.count("bb0020b0000a") >= 2
    assert sent[-2:] == ["bb0001b1000b", "colorwc"]
    assert hass.states.get(entity_id).attributes.get("effect") is None

    # The same flow in a scene's colours, through set_effect (Home Control).
    send.reset_mock()
    await hass.services.async_call(
        DOMAIN,
        "set_effect",
        {
            "lights": [entity_id],
            "effect": "Rainbow",
            "rgb_colors": [[0, 200, 255], [0, 0, 255]],
        },
        blocking=True,
    )
    await asyncio.sleep(0.1)  # a few pictures
    assert hass.states.get(entity_id).attributes["effect"] == "Rainbow"
    pictures = [
        base64.b64decode(m["data"]["pt"])
        for m in (json.loads(call.args[1])["msg"] for call in send.call_args_list)
        if m["cmd"] == "razer" and base64.b64decode(m["data"]["pt"])[3] == 0xB0
    ]
    assert pictures
    for picture in pictures:
        colours = [tuple(picture[6 + 3 * i : 9 + 3 * i]) for i in range(10)]
        assert all(r == 0 and b == 255 and g <= 200 for r, g, b in colours), (
            "only shades between the two colours, no rainbow"
        )
    with pytest.raises(HomeAssistantError, match="no effect called 'Halloween'"):
        await hass.services.async_call(
            DOMAIN,
            "set_effect",
            {"lights": [entity_id], "effect": "Halloween", "rgb_colors": [[1, 2, 3]]},
            blocking=True,
        )


async def test_a_light_that_answers_during_an_unload_is_not_added(
    hass: HomeAssistant, monkeypatch
) -> None:
    """Its entities would outlive the unload and block those of the next setup."""
    monkeypatch.setattr(
        "custom_components.govee_ultimate.runtime.SCAN_RESPONSE_WINDOW", 0
    )
    init = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(init["flow_id"], {})
    await hass.async_block_till_done()
    entry = result["result"]
    runtime = entry.runtime_data
    on = LightState(True, 50, (10, 20, 30), 0)
    discovery = Discovery("00:11:AA:BB:CC:DD:EE:02", "H612F", IPv4Address("192.0.2.20"))
    unload = hass.config_entries.async_unload_platforms

    async def unload_then_answer(*args):
        done = await unload(*args)
        monkeypatch.setattr(runtime.hub, "read", AsyncMock(return_value=on))
        runtime._discover(discovery)
        await runtime.poll()
        await hass.async_block_till_done()
        return done

    monkeypatch.setattr(
        hass.config_entries, "async_unload_platforms", unload_then_answer
    )
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.async_all(LIGHT_DOMAIN) == []


async def test_strip_in_sections(hass: HomeAssistant, monkeypatch) -> None:
    """With its section lights enabled the strip is a light made of zones, painted in one go."""
    session = "custom_components.govee_ultimate.core.session."
    monkeypatch.setattr(
        "custom_components.govee_ultimate.runtime.SCAN_RESPONSE_WINDOW", 0
    )
    monkeypatch.setattr(session + "SETTLE_TIME", 0)
    monkeypatch.setattr(session + "COMMAND_SPACING", 0)
    init = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(init["flow_id"], {})
    await hass.async_block_till_done()
    entry = result["result"]
    discovery = Discovery("00:11:AA:BB:CC:DD:EE:02", "H612F", IPv4Address("192.0.2.20"))
    on = LightState(True, 50, (10, 20, 30), 0)

    async def discover():
        monkeypatch.setattr(entry.runtime_data.hub, "read", AsyncMock(return_value=on))
        entry.runtime_data._discover(discovery)
        await entry.runtime_data.poll()
        await hass.async_block_till_done()

    await discover()
    (strip,) = hass.states.async_all(LIGHT_DOMAIN)
    assert "zone_colors" not in strip.attributes, "one colour until they are enabled"
    registry = er.async_get(hass)
    sections = [
        registry.async_get_entity_id(
            "light", DOMAIN, f"{discovery.device_id}_segment_{index}"
        )
        for index in range(5)
    ]
    for entity_id in sections:
        registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await discover()
    strip = hass.states.get(strip.entity_id)
    assert strip.attributes["entity_id"] == sections
    assert len(strip.attributes["zone_colors"]) == 5

    send = Mock()
    monkeypatch.setattr(entry.runtime_data.hub, "send", send)
    colours = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 0, 0), (0, 255, 0)]
    await asyncio.gather(
        *(
            hass.services.async_call(
                LIGHT_DOMAIN,
                "turn_on",
                {"entity_id": entity_id, "rgb_color": list(rgb)},
                blocking=True,
            )
            for entity_id, rgb in zip(sections, colours, strict=True)
        )
    )
    commands = [json.loads(call.args[1])["msg"] for call in send.call_args_list]
    assert [c["cmd"] for c in commands] == ["ptReal", "ptReal"]
    frames = [base64.b64decode(f).hex() for f in commands[0]["data"]["command"]]
    assert [f[:14] for f in frames] == [
        "33051501ff0000",
        "3305150100ff00",
        "330515010000ff",
    ]
    # Sections 1 and 4, 2 and 5, 3. No bit past the fifth: the strip reads such a
    # mask as all of it.
    assert [f[24:28] for f in frames] == ["0900", "1200", "0400"]
    assert [hass.states.get(e).attributes["rgb_color"] for e in sections] == colours
    assert hass.states.get(strip.entity_id).attributes["color_mode"] == "rgb"
