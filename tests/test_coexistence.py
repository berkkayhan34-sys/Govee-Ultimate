# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise HA actions without a radio or live fixture."""

import asyncio
from errno import EADDRINUSE
from ipaddress import IPv6Address
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
import voluptuous as vol
from homeassistant import components
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.govee_ultimate.cloud_actions import CloudActions
from custom_components.govee_ultimate.coexistence import (
    APPLY_RING,
    GET_FIXTURE_STATE,
    GET_SEGMENT_STATE,
    H60A6_PROVIDER,
    LIST_LOCAL_SCENES,
    LOAD_RING,
    PLAY_EFFECT,
    PLAY_LOCAL_SCENE,
    SAVE_RING,
    SET_RING_BRIGHTNESS,
    SET_SEGMENT,
    SET_SEGMENTS,
    STOP_EFFECT,
)
from custom_components.govee_ultimate.const import DOMAIN
from custom_components.govee_ultimate.diagnostics import (
    async_get_config_entry_diagnostics,
)

pytestmark = pytest.mark.usefixtures("isolate_govee_network")


async def test_cloud_segment_service_checks_target_and_bounds(hass, monkeypatch):
    identity = "00:00:00:00:00:00:00:01"
    unique_id = identity.replace(":", "")
    entry = MockConfigEntry(
        domain="govee_lights",
        data={"lan_sku": "H80A4"},
    )
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    entry.runtime_data = SimpleNamespace(
        unique_device_id=unique_id,
        device=SimpleNamespace(sku="H80A4", fingerprint=identity),
    )
    entity = er.async_get(hass).async_get_or_create(
        "light", "govee_lights", unique_id, config_entry=entry
    )
    fields = [
        {
            "fieldName": "segment",
            "dataType": "Array",
            "elementType": "INTEGER",
            "elementRange": {"min": 0, "max": 10},
            "size": {"min": 1, "max": 11},
        },
        {
            "fieldName": "brightness",
            "dataType": "INTEGER",
            "range": {"min": 0, "max": 100},
        },
    ]
    client = SimpleNamespace(
        device_capabilities=AsyncMock(
            return_value=[
                {
                    "type": "devices.capabilities.segment_color_setting",
                    "instance": "segmentedBrightness",
                    "parameters": {"dataType": "STRUCT", "fields": fields},
                }
            ]
        ),
        set_segments=AsyncMock(),
    )
    actions = CloudActions(hass, MockConfigEntry(domain=DOMAIN), {})
    monkeypatch.setattr(actions, "_client", lambda: client)
    monkeypatch.setattr(actions, "_confirm_target", AsyncMock())
    actions.register()

    async def set_brightness(segments, **changes):
        await hass.services.async_call(
            DOMAIN,
            "set_cloud_segments",
            {
                "entity_id": entity.entity_id,
                "control": "brightness",
                "segments": segments,
                "value": 50,
                "confirm": True,
                **changes,
            },
            blocking=True,
        )

    hass.states.async_set(entity.entity_id, "off")
    with pytest.raises(HomeAssistantError, match="Turn on"):
        await set_brightness([10])
    client.device_capabilities.assert_not_awaited()
    hass.states.async_set(entity.entity_id, "on")
    with pytest.raises(HomeAssistantError, match="does not support"):
        await set_brightness([11])
    with pytest.raises(vol.Invalid):
        await set_brightness([0], value=True)
    client.set_segments.assert_not_awaited()
    await set_brightness([0, 10])
    client.set_segments.assert_awaited_once_with(
        "H80A4", identity, "brightness", [0, 10], 50
    )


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


async def test_ipv6_only_keeps_bluetooth_actions_without_binding(hass, monkeypatch):
    component = "custom_components.govee_ultimate"
    open_lan = AsyncMock()
    monkeypatch.setattr(
        f"{component}.async_get_enabled_source_ips",
        AsyncMock(return_value=[IPv6Address("2001:db8::1")]),
    )
    monkeypatch.setattr(f"{component}.transports.lan.LanHub.open", open_lan)
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert not entry.runtime_data.lan_bound
    open_lan.assert_not_awaited()
    entry.runtime_data.start.assert_not_called()
    assert hass.services.has_service(DOMAIN, GET_FIXTURE_STATE)
    assert hass.services.has_service(DOMAIN, SET_RING_BRIGHTNESS)
    assert await async_get_config_entry_diagnostics(hass, entry) == {
        "lan_listener": "no_ipv4",
        "devices": [],
    }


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


@pytest.mark.parametrize(
    "outcome", ["confirmed", "builtin", "off", "interrupted", "wrong_scene"]
)
async def test_local_scene_uses_fresh_power_and_scene_readback(hass, outcome):
    await _setup(hass)
    entry = MockConfigEntry(domain=H60A6_PROVIDER, data={"sku": "H60A6"})
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    light = er.async_get(hass).async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
    )
    hass.states.async_set(light.entity_id, "on")
    # Short status replies and A4 frames use the documented layouts.
    rgb = bytes.fromhex("ac 00 01 00 0c 03 00 01 01 01 04 01 0f 05 04 15 01 00 00 bc")
    off = bytes.fromhex("ac 00 01 00 06 03 00 01 01 00 04 01 0f 00 00 00 00 00 00 a2")
    native = bytes.fromhex(
        "ac 00 01 00 0b 03 00 01 01 01 04 01 0f 05 03 04 34 12 00 8a"
    )
    read = AsyncMock(
        side_effect=[
            [off if outcome == "off" else rgb],
            [rgb if outcome == "wrong_scene" else native],
        ]
    )
    write = AsyncMock(
        side_effect=OSError("lost link") if outcome == "interrupted" else None
    )
    legacy_read = AsyncMock()
    client = SimpleNamespace(
        ble_enabled=True,
        async_get_ble_status=legacy_read,
        ble=SimpleNamespace(async_send_packets=write, async_query_status=read),
    )
    refresh = AsyncMock()
    hass.data[H60A6_PROVIDER] = {
        "coordinators": {
            entry.entry_id: SimpleNamespace(
                client=client,
                scenes={
                    "Scene: Example": SimpleNamespace(
                        scene_code=0x1234,
                        scene_param="" if outcome == "builtin" else "UCABAg==",
                    )
                },
                async_refresh_status=refresh,
            )
        }
    }

    async def play():
        await hass.services.async_call(
            DOMAIN,
            PLAY_LOCAL_SCENE,
            {"entity_id": light.entity_id, "scene": "Scene: Example", "confirm": True},
            blocking=True,
        )

    if outcome == "off":
        with pytest.raises(HomeAssistantError, match="changed before"):
            await play()
        write.assert_not_awaited()
    else:
        if outcome in {"confirmed", "builtin"}:
            await play()
            refresh.assert_awaited_once()
        else:
            with pytest.raises(
                HomeAssistantError, match="could not be confirmed|did not confirm"
            ):
                await play()
            refresh.assert_not_awaited()
        activation = bytes.fromhex(
            "33 05 04 34 12 00 00 00 00 00 00 00 00 00 00 00 00 00 00 14"
        )
        expected = [activation]
        if outcome != "builtin":
            expected[:0] = [
                bytes.fromhex("a4 00 00 01 02 00 58 20 01 02 dc"),
                bytes.fromhex("a4 ff ff a4"),
            ]
        write.assert_awaited_once_with(expected)
    assert read.await_count == (1 if outcome in {"off", "interrupted"} else 2)
    legacy_read.assert_not_awaited()


async def test_segment_snapshot_requires_complete_static_status(hass: HomeAssistant):
    await _setup(hass)
    entry = MockConfigEntry(domain=H60A6_PROVIDER, data={"sku": "H60A6"})
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    registry = er.async_get(hass)
    main = registry.async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
    )
    registry.async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_center", config_entry=entry
    )
    status = SimpleNamespace(
        is_on=True,
        brightness=60,
        color_temp_kelvin=0,
        rgb=(8, 16, 28),
        scene_code=None,
        ring_segments=[(45, (8, 48, 20))] * 12,
        center_on=True,
        center_rgb=(8, 16, 28),
    )
    read = AsyncMock(return_value=status)
    write = AsyncMock()
    disconnect = AsyncMock()
    client = SimpleNamespace(
        ble_enabled=True,
        async_get_ble_status=read,
        ble=SimpleNamespace(async_send_packets=write, async_disconnect=disconnect),
    )
    refresh = AsyncMock(side_effect=lambda: hass.states.async_set(main.entity_id, "on"))
    hass.data[H60A6_PROVIDER] = {
        "coordinators": {
            entry.entry_id: SimpleNamespace(client=client, async_refresh_status=refresh)
        }
    }

    async def snapshot():
        return await hass.services.async_call(
            DOMAIN,
            GET_SEGMENT_STATE,
            {"entity_id": main.entity_id},
            blocking=True,
            return_response=True,
        )

    hass.states.async_set(main.entity_id, "off")
    status.is_on = False
    with pytest.raises(HomeAssistantError, match="static RGB"):
        await snapshot()
    read.assert_awaited_once()
    refresh.assert_not_awaited()
    disconnect.assert_not_awaited()

    status.is_on = True
    incomplete = SimpleNamespace(**vars(status))
    incomplete.ring_segments = status.ring_segments[:4]
    read.reset_mock(side_effect=True)
    read.side_effect = [incomplete, status]
    result = await snapshot()
    assert len(result["ring"]) == 12
    assert read.await_count == 2
    disconnect.assert_awaited_once()
    refresh.assert_awaited_once()
    assert hass.states.is_state(main.entity_id, "on")

    read.reset_mock(side_effect=True)
    read.side_effect = [OSError("fixture link disconnected"), status]
    result = await snapshot()
    assert read.await_count == 2
    assert result["ring"] == [{"rgb": [8, 48, 20], "brightness": 45}] * 12
    assert result["center"] == {"on": True, "rgb": [8, 16, 28]}
    disconnect.assert_awaited_once()

    read.side_effect = [OSError("fixture link disconnected"), None]
    with pytest.raises(
        HomeAssistantError, match="did not return a Bluetooth segment status"
    ):
        await snapshot()
    assert read.await_count == 4

    read.side_effect = None
    status.ring_segments.pop()
    with pytest.raises(HomeAssistantError, match="all 12"):
        await snapshot()
    assert read.await_count == 6
    status.is_on = False
    status.color_temp_kelvin = 4000
    hass.states.async_set(main.entity_id, "off")
    raw = await hass.services.async_call(
        DOMAIN,
        GET_FIXTURE_STATE,
        {"entity_id": main.entity_id},
        blocking=True,
        return_response=True,
    )
    assert raw == {
        "on": False,
        "brightness_pct": 60,
        "color_temp_kelvin": 4000,
        "rgb": [8, 16, 28],
        "scene_code": None,
        "ring": None,
        "center": {"on": True, "rgb": [8, 16, 28]},
    }
    assert read.await_count == 7
    write.assert_not_awaited()

    # A provider with the raw transport must bypass its legacy decoder.
    frame = bytes.fromhex("ac 00 01 00 06 03 00 01 01 00 04 01 0f 00 00 00 00 00 00 a2")
    client.ble.async_query_status = AsyncMock(return_value=[frame])
    with pytest.raises(HomeAssistantError, match="static RGB"):
        await snapshot()
    client.ble.async_query_status.assert_awaited_once_with(timeout=3)
    assert read.await_count == 7
    write.assert_not_awaited()

    client.ble.async_query_status.reset_mock()
    disconnect.reset_mock()
    client.ble.async_query_status.side_effect = [[frame[:8]], [frame]]
    recovered = await hass.services.async_call(
        DOMAIN,
        GET_FIXTURE_STATE,
        {"entity_id": main.entity_id},
        blocking=True,
        return_response=True,
    )
    assert recovered["on"] is False
    assert client.ble.async_query_status.await_count == 2
    disconnect.assert_awaited_once()
    write.assert_not_awaited()


@pytest.mark.parametrize("seen_on_scan", [False, True])
@pytest.mark.parametrize("service", [GET_FIXTURE_STATE, GET_SEGMENT_STATE])
async def test_fixture_snapshot_uses_only_fresh_connectable_advertisements(
    hass, monkeypatch, seen_on_scan, service
):
    await _setup(hass)
    address = "02:00:00:00:00:01"
    entry = MockConfigEntry(
        domain=H60A6_PROVIDER, data={"sku": "H60A6", "ble_address": address}
    )
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    entity = er.async_get(hass).async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
    )
    status = SimpleNamespace(
        is_on=True,
        brightness=70,
        color_temp_kelvin=0,
        rgb=(12, 32, 64),
        scene_code=None,
        ring_segments=[(70, (12, 32, 64))] * 12,
        center_rgb=None,
    )
    misses = 2
    read = AsyncMock(side_effect=[asyncio.CancelledError()] * misses + [status])
    write = AsyncMock()
    radio = SimpleNamespace(
        ble_enabled=True,
        async_get_ble_status=read,
        ble=SimpleNamespace(async_send_packets=write),
    )
    hass.data[H60A6_PROVIDER] = {
        "coordinators": {entry.entry_id: SimpleNamespace(client=radio)}
    }
    hass.config.components.add("bluetooth")
    scanner_count = Mock(return_value=1)
    unsubscribe = Mock()
    listener = None

    def register(source, receive, target):
        nonlocal listener
        assert source is hass
        assert target == address
        listener = receive
        return unsubscribe

    async def scan(source, timeout):
        assert source is hass
        assert timeout == 10
        payload = {1: b"unchanged"}
        listener(
            SimpleNamespace(time=99.9, connectable=True, manufacturer_data=payload)
        )
        listener(
            SimpleNamespace(time=100.1, connectable=False, manufacturer_data=payload)
        )
        if not seen_on_scan:
            raise TimeoutError
        listener(
            SimpleNamespace(time=100.2, connectable=True, manufacturer_data=payload)
        )

    monkeypatch.setattr(
        components,
        "bluetooth",
        SimpleNamespace(
            MONOTONIC_TIME=lambda: 100,
            async_scanner_count=scanner_count,
            async_register_advertisement_callback=register,
            async_request_active_scan=scan,
        ),
        raising=False,
    )

    async def snapshot():
        return await hass.services.async_call(
            DOMAIN,
            service,
            {"entity_id": entity.entity_id},
            blocking=True,
            return_response=True,
        )

    if seen_on_scan:
        assert (await snapshot())["ring"] == [
            {"rgb": [12, 32, 64], "brightness": 70}
        ] * 12
        assert read.await_count == misses + 1
    else:
        with pytest.raises(HomeAssistantError, match="No recent H60A6 advertisement"):
            await snapshot()
        assert read.await_count == misses
    scanner_count.assert_called_once_with(hass, connectable=True)
    unsubscribe.assert_called_once_with()
    write.assert_not_awaited()


async def test_ring_design_checks_baseline_and_verifies_changed_colors(
    hass: HomeAssistant,
):
    await _setup(hass)
    entry = MockConfigEntry(domain=H60A6_PROVIDER, data={"sku": "H60A6"})
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    light = er.async_get(hass).async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
    )
    hass.states.async_set(light.entity_id, "on")
    original = [[8, 48, 20] for _ in range(12)]
    desired = [[8, 48, 20] for _ in range(12)]
    for index in (0, 5, 10):
        desired[index] = [10, 20, 30]

    def status(colors):
        return SimpleNamespace(
            is_on=True,
            color_temp_kelvin=0,
            scene_code=None,
            ring_segments=[(45, tuple(rgb)) for rgb in colors],
        )

    read = AsyncMock(return_value=status(original))
    write = AsyncMock()
    client = SimpleNamespace(
        ble_enabled=True,
        async_get_ble_status=read,
        ble=SimpleNamespace(async_send_packets=write),
    )
    hass.data[H60A6_PROVIDER] = {
        "coordinators": {entry.entry_id: SimpleNamespace(client=client)}
    }
    request = {
        "entity_id": light.entity_id,
        "baseline": original,
        "colors": desired,
        "confirm": True,
    }
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            DOMAIN,
            APPLY_RING,
            {**request, "colors": [[True, 20, 30]] * 12},
            blocking=True,
            return_response=True,
        )
    read.assert_not_awaited()
    with pytest.raises(HomeAssistantError, match="The ring changed"):
        await hass.services.async_call(
            DOMAIN,
            APPLY_RING,
            {**request, "baseline": desired},
            blocking=True,
            return_response=True,
        )
    write.assert_not_awaited()

    read.side_effect = [status(original), status(desired)]
    count = await hass.services.async_call(
        DOMAIN, APPLY_RING, request, blocking=True, return_response=True
    )
    assert count == {"updated_segments": 3}
    (packet,) = write.await_args.args[0]
    assert packet[4:7] == bytes([10, 20, 30])
    assert packet[12:14] == bytes([0x21, 0x04])

    read.side_effect = [status(original), status(original)]
    with pytest.raises(HomeAssistantError, match="may be partially applied"):
        await hass.services.async_call(
            DOMAIN, APPLY_RING, request, blocking=True, return_response=True
        )
    assert write.await_count == 2


@pytest.mark.parametrize("result", ["isolated", "neighbor", "incomplete"])
async def test_ring_selection_requires_complete_readback(hass, result):
    await _setup(hass)
    entry = MockConfigEntry(domain=H60A6_PROVIDER, data={"sku": "H60A6"})
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    light = er.async_get(hass).async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
    )
    hass.states.async_set(light.entity_id, "on")
    original_rgb = (8, 48, 20)
    selected_rgb = (10, 20, 30)
    before = [original_rgb] * 12
    after = before.copy()
    after[2] = selected_rgb
    if result == "neighbor":
        after[3] = selected_rgb
    if result == "incomplete":
        before.pop()

    def status(colors):
        return SimpleNamespace(
            is_on=True,
            color_temp_kelvin=0,
            scene_code=None,
            ring_segments=[(45, rgb) for rgb in colors],
        )

    read = AsyncMock(
        side_effect=[
            status(before),
            status(before if result == "incomplete" else after),
        ]
    )
    write = AsyncMock()
    client = SimpleNamespace(
        ble_enabled=True,
        async_get_ble_status=read,
        ble=SimpleNamespace(async_send_packets=write),
    )
    hass.data[H60A6_PROVIDER] = {
        "coordinators": {entry.entry_id: SimpleNamespace(client=client)}
    }

    async def change():
        await hass.services.async_call(
            DOMAIN,
            SET_SEGMENTS,
            {
                "entity_id": light.entity_id,
                "confirm": True,
                "segments": [3],
                "rgb_color": list(selected_rgb),
            },
            blocking=True,
        )

    if result == "incomplete":
        with pytest.raises(HomeAssistantError, match="all 12"):
            await change()
        write.assert_not_awaited()
    else:
        if result == "neighbor":
            with pytest.raises(HomeAssistantError, match="did not confirm"):
                await change()
        else:
            await change()
        write.assert_awaited_once()
        (packet,) = write.await_args.args[0]
        assert packet[4:7] == bytes(selected_rgb)
        assert packet[12:14] == b"\x04\x00"


@pytest.mark.parametrize("neighbor_changed", [False, True])
async def test_ring_brightness_detects_unselected_changes(hass, neighbor_changed):
    await _setup(hass)
    entry = MockConfigEntry(domain=H60A6_PROVIDER, data={"sku": "H60A6"})
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    light = er.async_get(hass).async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
    )

    def state(levels):
        return SimpleNamespace(
            is_on=True,
            color_temp_kelvin=0,
            scene_code=None,
            ring_segments=[(level, (18, 20, 45)) for level in levels],
        )

    before = [40] * 12
    before[0] = 50
    after = before.copy()
    after[2] = 50
    if neighbor_changed:
        after[3] = 50
    read = AsyncMock(side_effect=[state(before), state(after[:4]), state(after)])
    write = AsyncMock()
    disconnect = AsyncMock()
    client = SimpleNamespace(
        ble_enabled=True,
        async_get_ble_status=read,
        ble=SimpleNamespace(async_send_packets=write, async_disconnect=disconnect),
    )
    hass.data[H60A6_PROVIDER] = {
        "coordinators": {entry.entry_id: SimpleNamespace(client=client)}
    }

    async def change(**extra):
        return await hass.services.async_call(
            DOMAIN,
            SET_RING_BRIGHTNESS,
            {
                "entity_id": light.entity_id,
                "confirm": True,
                "segments": [1, 3, 3],
                "brightness_pct": 50,
                **extra,
            },
            blocking=True,
            return_response=True,
        )

    hass.states.async_set(light.entity_id, "off")
    with pytest.raises(HomeAssistantError, match="Turn on"):
        await change()
    with pytest.raises(vol.Invalid):
        await change(brightness_pct=0)
    read.assert_not_awaited()
    write.assert_not_awaited()
    hass.states.async_set(light.entity_id, "on")
    if neighbor_changed:
        with pytest.raises(HomeAssistantError, match="could not be confirmed"):
            await change()
    else:
        assert await change() == {"updated_segments": 1}
    write.assert_awaited_once()
    disconnect.assert_awaited_once()
    (packet,) = write.await_args.args[0]
    assert packet[:7] == bytes.fromhex("33 05 15 02 32 04 00")
    assert read.await_count == 3


async def test_saved_ring_design_is_private_per_light_and_requires_confirmation(
    hass: HomeAssistant,
):
    await _setup(hass)
    registry = er.async_get(hass)
    lights = []
    for _ in range(2):
        entry = MockConfigEntry(domain=H60A6_PROVIDER, data={"sku": "H60A6"})
        entry.add_to_hass(hass)
        entry._async_set_state(hass, ConfigEntryState.LOADED, None)
        light = registry.async_get_or_create(
            "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
        )
        lights.append(light.entity_id)
    colors = [[31, 14, 23]] * 12

    async def run(action, entity_id, **data):
        return await hass.services.async_call(
            DOMAIN,
            action,
            {"entity_id": entity_id, **data},
            blocking=True,
            return_response=True,
        )

    assert await run(LOAD_RING, lights[0]) == {"colors": None}
    with pytest.raises(vol.Invalid):
        await run(SAVE_RING, lights[0], colors=colors)
    assert await run(SAVE_RING, lights[0], colors=colors, confirm=True) == {
        "saved": True
    }
    assert await run(LOAD_RING, lights[0]) == {"colors": colors}
    assert await run(LOAD_RING, lights[1]) == {"colors": None}


async def test_preview_uses_explicit_palette_and_direction(
    hass: HomeAssistant, monkeypatch
):
    await _setup(hass)
    entry = MockConfigEntry(domain=H60A6_PROVIDER, data={"sku": "H60A6"})
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    entity = er.async_get(hass).async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
    )
    hass.states.async_set(entity.entity_id, "on", {"color_mode": "rgb"})
    client = SimpleNamespace(
        ble_enabled=True,
        async_get_ble_status=AsyncMock(
            return_value=SimpleNamespace(
                is_on=True,
                scene_code=None,
                color_temp_kelvin=0,
                ring_segments=[(100, (0, 0, 0))] * 12,
            )
        ),
        ble=SimpleNamespace(async_send_packets=AsyncMock()),
    )
    hass.data[H60A6_PROVIDER] = {
        "coordinators": {entry.entry_id: SimpleNamespace(client=client)}
    }
    player = AsyncMock(return_value=0)
    monkeypatch.setattr(
        "custom_components.govee_ultimate.coexistence.play_ring", player
    )
    data = {
        "entity_id": entity.entity_id,
        "confirm": True,
        "duration": 3,
        "arm_delay_ms": 250,
        "clockwise": False,
        "palette": [[16, 32, 48]],
    }
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            DOMAIN,
            PLAY_EFFECT,
            {**data, "palette": [[256, 32, 48]]},
            blocking=True,
        )
    player.assert_not_awaited()
    await hass.services.async_call(DOMAIN, PLAY_EFFECT, data, blocking=True)
    effect = player.await_args.args[4]
    assert effect.clockwise is False
    assert effect.palette == ((16, 32, 48),)


@pytest.mark.parametrize("restore_confirmed", [True, False])
async def test_stop_effect_waits_for_ring_readback(
    hass, monkeypatch, restore_confirmed
):
    await _setup(hass)
    entry = MockConfigEntry(domain=H60A6_PROVIDER, data={"sku": "H60A6"})
    entry.add_to_hass(hass)
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    entity = er.async_get(hass).async_get_or_create(
        "light", H60A6_PROVIDER, f"{entry.entry_id}_main", config_entry=entry
    )
    hass.states.async_set(entity.entity_id, "on", {"color_mode": "rgb"})
    before = SimpleNamespace(
        is_on=True,
        scene_code=None,
        color_temp_kelvin=0,
        ring_segments=[(55, (4, 8, 16))] * 12,
    )
    preview_state = SimpleNamespace(
        is_on=True,
        scene_code=None,
        color_temp_kelvin=0,
        ring_segments=[(55, (25, 50, 75))] * 12,
    )
    read = AsyncMock(
        side_effect=[
            before,
            preview_state,
            before if restore_confirmed else preview_state,
        ]
    )
    write = AsyncMock()
    client = SimpleNamespace(
        ble_enabled=True,
        async_get_ble_status=read,
        ble=SimpleNamespace(async_send_packets=write),
    )
    hass.data[H60A6_PROVIDER] = {
        "coordinators": {entry.entry_id: SimpleNamespace(client=client)}
    }
    sent = asyncio.Event()

    async def play(send, stop, rate, delay, effect):
        await send([b"fixture frame"])
        sent.set()
        await stop.wait()
        return 1

    monkeypatch.setattr("custom_components.govee_ultimate.coexistence.play_ring", play)
    request = {"entity_id": entity.entity_id, "confirm": True}

    async def request_stop():
        return await hass.services.async_call(
            DOMAIN, STOP_EFFECT, request, blocking=True, return_response=True
        )

    assert await request_stop() == {"stopped": False, "ring_restored": False}
    play_task = asyncio.create_task(
        hass.services.async_call(
            DOMAIN,
            PLAY_EFFECT,
            {**request, "duration": 3, "arm_delay_ms": 250},
            blocking=True,
            return_response=True,
        )
    )
    async with asyncio.timeout(4):
        await sent.wait()
        if restore_confirmed:
            assert await request_stop() == {"stopped": True, "ring_restored": True}
            assert await play_task == {"frames_sent": 1, "ring_restored": True}
        else:
            with pytest.raises(HomeAssistantError, match="ended without confirming"):
                await request_stop()
            with pytest.raises(HomeAssistantError, match="did not confirm restoration"):
                await play_task
    assert read.await_count == 3
    assert write.await_count == 2
    assert await request_stop() == {"stopped": False, "ring_restored": False}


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
