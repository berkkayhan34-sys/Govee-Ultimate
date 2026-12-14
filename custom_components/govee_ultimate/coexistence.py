# SPDX-License-Identifier: GPL-3.0-or-later
"""Actions that leave the legacy Home Assistant integrations in charge of state."""

import asyncio
import base64
import re
from binascii import Error as Base64Error
from dataclasses import dataclass, replace
from pathlib import Path

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_ON
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .core.ble_preview import play_ring, ring_packets
from .core.ble_protocol import (
    MAX_SCENE_BYTES,
    h60a6_scene,
    ring_brightness,
    segment_color,
)
from .core.ble_status import parse_fixture_status
from .core.effects import RING_SEGMENTS, RingEffect, parse_ring_effect

H60A6_PROVIDER = "govee_h60a6_local"
_BLUETOOTH_DOMAIN = "bluetooth"
_BLE_ADDRESS = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", re.IGNORECASE)
_FIXTURE_QUERY_TIMEOUT = 12
_FIXTURE_SCAN_SECONDS = 10
SET_SEGMENT = "set_segment_color"
SET_SEGMENTS = "set_segments"
SET_RING_BRIGHTNESS = "set_segment_brightness"
GET_SEGMENT_STATE = "get_segment_state"
GET_FIXTURE_STATE = "get_fixture_state"
APPLY_RING = "apply_ring_design"
SAVE_RING = "save_ring_design"
LOAD_RING = "load_ring_design"
PLAY_LOCAL_SCENE = "play_local_scene"
LIST_LOCAL_SCENES = "list_local_scenes"
PLAY_EFFECT = "play_effect"
STOP_EFFECT = "stop_effect"


class _BluetoothReadError(HomeAssistantError):
    """An H60A6 status query returned no usable observation."""


def _channel(value: object) -> int:
    if type(value) is not int or not 0 <= value <= 255:
        raise vol.Invalid("Expected an RGB channel from 0 to 255")
    return value


_CHANNEL = _channel
_TARGET = {
    vol.Required(ATTR_ENTITY_ID): cv.entity_id,
    vol.Required("confirm"): vol.All(bool, vol.In([True])),
}
_ENTITY = vol.Schema({vol.Required(ATTR_ENTITY_ID): cv.entity_id})
_RING_COLORS = vol.Schema(
    vol.All(
        [vol.All([_CHANNEL], vol.Length(min=3, max=3))],
        vol.Length(min=RING_SEGMENTS, max=RING_SEGMENTS),
    )
)
_SEGMENT_SCHEMA = vol.Schema(
    {
        **_TARGET,
        vol.Required("segment"): vol.In(["ring", "center"]),
        vol.Required("rgb_color"): vol.All([_CHANNEL], vol.Length(min=3, max=3)),
    }
)


def _strict_number(value: object) -> int:
    if type(value) is not int:
        raise vol.Invalid("Expected a whole number")
    return value


_SELECTION = vol.All(
    [vol.All(_strict_number, vol.Range(min=1, max=RING_SEGMENTS))],
    vol.Length(min=1, max=RING_SEGMENTS),
)
_SEGMENTS_SCHEMA = vol.Schema(
    {
        **_TARGET,
        vol.Required("segments"): _SELECTION,
        vol.Required("rgb_color"): vol.All([_CHANNEL], vol.Length(min=3, max=3)),
    }
)
_LOCAL_SCENE_SCHEMA = vol.Schema(
    {
        **_TARGET,
        vol.Required("scene"): vol.All(cv.string, vol.Length(min=1, max=128)),
    }
)
_EFFECT_SCHEMA = vol.Schema(
    {
        **_TARGET,
        vol.Optional("frames_per_second"): vol.All(int, vol.Range(min=1, max=12)),
        vol.Optional("palette"): vol.All(
            [vol.All([_CHANNEL], vol.Length(min=3, max=3))], vol.Length(min=1, max=5)
        ),
        vol.Optional("clockwise"): bool,
        vol.Required("arm_delay_ms"): vol.All(int, vol.Range(min=80, max=2000)),
        vol.Required("duration"): vol.All(int, vol.Range(min=1, max=30)),
    }
)


def _load_ring_effect() -> RingEffect:
    source = Path(__file__).with_name("catalogue") / "h60a6_moving_point.json"
    with source.open("rb") as file:
        return parse_ring_effect(file.read(1025))


@dataclass(slots=True)
class _Operation:
    stop: asyncio.Event
    done: asyncio.Future[dict[str, int | bool] | None]
    preview: bool


class CoexistenceActions:
    """Route explicit BLE writes and bounded previews to registered fixtures."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._active: dict[str, _Operation] = {}
        self._closing = False

    def _target(self, entity_id: str) -> ConfigEntry:
        registry_entry = er.async_get(self.hass).async_get(entity_id)
        if registry_entry is not None and registry_entry.platform == H60A6_PROVIDER:
            entry = self.hass.config_entries.async_get_entry(
                registry_entry.config_entry_id
            )
            if (
                entry is not None
                and entry.domain == H60A6_PROVIDER
                and entry.state is ConfigEntryState.LOADED
                and registry_entry.unique_id == f"{entry.entry_id}_main"
                and entry.data.get("sku") == "H60A6"
            ):
                return entry
        raise HomeAssistantError(
            "Select the main light of a loaded H60A6 Local integration."
        )

    def register(self) -> None:
        """Register administrator-only actions. No raw packets are accepted."""
        async_register_admin_service(
            self.hass, DOMAIN, SET_SEGMENT, self._set_segment, schema=_SEGMENT_SCHEMA
        )
        async_register_admin_service(
            self.hass,
            DOMAIN,
            PLAY_EFFECT,
            self._play_effect,
            schema=_EFFECT_SCHEMA,
            supports_response=SupportsResponse.OPTIONAL,
        )

        async_register_admin_service(
            self.hass,
            DOMAIN,
            STOP_EFFECT,
            self._stop_effect,
            schema=vol.Schema(_TARGET),
            supports_response=SupportsResponse.ONLY,
        )
        async_register_admin_service(
            self.hass, DOMAIN, SET_SEGMENTS, self._set_segments, schema=_SEGMENTS_SCHEMA
        )
        async_register_admin_service(
            self.hass,
            DOMAIN,
            SET_RING_BRIGHTNESS,
            self._set_segment_brightness,
            schema=vol.Schema(
                {
                    **_TARGET,
                    vol.Required("segments"): _SELECTION,
                    vol.Required("brightness_pct"): vol.All(
                        _strict_number, vol.Range(min=1, max=100)
                    ),
                }
            ),
            supports_response=SupportsResponse.ONLY,
        )
        async_register_admin_service(
            self.hass,
            DOMAIN,
            GET_SEGMENT_STATE,
            self._get_segment_state,
            schema=_ENTITY,
            supports_response=SupportsResponse.ONLY,
        )
        async_register_admin_service(
            self.hass,
            DOMAIN,
            GET_FIXTURE_STATE,
            self._get_fixture_state,
            schema=_ENTITY,
            supports_response=SupportsResponse.ONLY,
        )
        async_register_admin_service(
            self.hass,
            DOMAIN,
            APPLY_RING,
            self._apply_ring_design,
            schema=vol.Schema(
                {
                    **_TARGET,
                    vol.Required("baseline"): _RING_COLORS,
                    vol.Required("colors"): _RING_COLORS,
                }
            ),
            supports_response=SupportsResponse.ONLY,
        )
        async_register_admin_service(
            self.hass,
            DOMAIN,
            SAVE_RING,
            self._save_ring_design,
            schema=vol.Schema({**_TARGET, vol.Required("colors"): _RING_COLORS}),
            supports_response=SupportsResponse.ONLY,
        )
        async_register_admin_service(
            self.hass,
            DOMAIN,
            LOAD_RING,
            self._load_ring_design,
            schema=_ENTITY,
            supports_response=SupportsResponse.ONLY,
        )
        async_register_admin_service(
            self.hass,
            DOMAIN,
            PLAY_LOCAL_SCENE,
            self._play_local_scene,
            schema=_LOCAL_SCENE_SCHEMA,
        )
        async_register_admin_service(
            self.hass,
            DOMAIN,
            LIST_LOCAL_SCENES,
            self._list_local_scenes,
            schema=vol.Schema({vol.Required(ATTR_ENTITY_ID): cv.entity_id}),
            supports_response=SupportsResponse.ONLY,
        )

    async def close(self) -> None:
        """Signal attached previews to disarm before Home Assistant unloads."""
        self._closing = True
        for action in (
            SET_SEGMENT,
            SET_SEGMENTS,
            SET_RING_BRIGHTNESS,
            GET_SEGMENT_STATE,
            GET_FIXTURE_STATE,
            APPLY_RING,
            SAVE_RING,
            LOAD_RING,
            PLAY_LOCAL_SCENE,
            LIST_LOCAL_SCENES,
            PLAY_EFFECT,
            STOP_EFFECT,
        ):
            self.hass.services.async_remove(DOMAIN, action)
        active = tuple(self._active.values())
        for operation in active:
            operation.stop.set()
        if active:
            await asyncio.gather(
                *(asyncio.shield(operation.done) for operation in active)
            )

    def _reserve(self, entity_id: str, *, preview: bool = False) -> _Operation:
        if self._closing or entity_id in self._active:
            raise HomeAssistantError("A Govee Ultimate action already owns this light.")
        operation = _Operation(
            asyncio.Event(), asyncio.get_running_loop().create_future(), preview
        )
        self._active[entity_id] = operation
        return operation

    def _release(
        self, entity_id: str, result: dict[str, int | bool] | None = None
    ) -> None:
        self._active.pop(entity_id).done.set_result(result)

    async def _set_segment(self, call: ServiceCall) -> None:
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        config = entry.data | entry.options
        if not config.get("ble_address") or config.get("transport_mode") not in {
            "ble_only",
            "wifi_preferred",
        }:
            raise HomeAssistantError("Enable Bluetooth for this light in H60A6 Local.")
        if not self.hass.states.is_state(entity_id, STATE_ON):
            raise HomeAssistantError(
                "Turn on the H60A6 before changing a Bluetooth zone."
            )
        zone = er.async_get(self.hass).async_get_entity_id(
            "light", H60A6_PROVIDER, f"{entry.entry_id}_{call.data['segment']}"
        )
        if zone is None:
            raise HomeAssistantError("Enable the requested zone in H60A6 Local.")
        self._reserve(entity_id)
        try:
            async with asyncio.timeout(20):
                await self.hass.services.async_call(
                    "light",
                    "turn_on",
                    {ATTR_ENTITY_ID: zone, "rgb_color": call.data["rgb_color"]},
                    blocking=True,
                    context=call.context,
                )
        except Exception:
            raise HomeAssistantError(
                "The H60A6 Bluetooth segment write failed."
            ) from None
        finally:
            self._release(entity_id)

    def bluetooth_client(self, entry: ConfigEntry):
        # This interface is the same provider used for zone writes. A missing
        # status or write method makes the preview unavailable, never LAN fallback.
        client = getattr(self._coordinator(entry), "client", None)
        if (
            client is None
            or not getattr(client, "ble_enabled", False)
            or not callable(getattr(client, "async_get_ble_status", None))
            or not callable(
                getattr(getattr(client, "ble", None), "async_send_packets", None)
            )
        ):
            raise HomeAssistantError(
                "This H60A6 provider has no available Bluetooth preview connection."
            )
        return client

    def _coordinator(self, entry: ConfigEntry):
        provider = self.hass.data.get(H60A6_PROVIDER, {})
        return provider.get("coordinators", {}).get(entry.entry_id)

    async def _read_ble_status(
        self, client, *, retry: bool = False, complete_ring: bool = False
    ):
        attempts = 2 if retry else 1
        query_frames = getattr(client.ble, "async_query_status", None)
        incomplete_burst = False
        state = None
        for attempt in range(attempts):
            if (
                attempt
                and complete_ring
                and (incomplete_burst or self._partial_static_ring(state))
            ):
                await self._reopen_ring_session(client)
            try:
                if callable(query_frames):
                    sample = parse_fixture_status(await query_frames(timeout=3))
                    incomplete_burst = sample is None
                else:
                    sample = await client.async_get_ble_status(timeout=3)
            except asyncio.CancelledError:
                # The provider cancels its response future when the link drops.
                # A cancellation requested on this service task must propagate.
                if asyncio.current_task().cancelling():
                    raise
                continue
            except Exception:
                continue
            if sample is None:
                continue
            state = sample
            if not complete_ring or not self._partial_static_ring(state):
                break
        if state is None:
            if incomplete_burst:
                raise _BluetoothReadError(
                    "The H60A6 returned an incomplete or invalid Bluetooth status burst."
                )
            raise _BluetoothReadError(
                "The H60A6 did not return a Bluetooth segment status."
            )
        return state

    @staticmethod
    def _partial_static_ring(state) -> bool:
        return (
            state is not None
            and state.is_on
            and not state.color_temp_kelvin
            and state.scene_code is None
            and getattr(state, "static_rgb", True)
            and len(state.ring_segments) != RING_SEGMENTS
        )

    @staticmethod
    async def _reopen_ring_session(client) -> None:
        # The provider already disconnects failed queries, but a partial
        # response leaves that connection open. Its disconnect serializes
        # with provider reads/writes. The next query opens a fresh session.
        disconnect = getattr(client.ble, "async_disconnect", None)
        if callable(disconnect):
            try:
                await disconnect()
            except Exception:
                raise HomeAssistantError(
                    "Could not reopen the H60A6 Bluetooth connection."
                ) from None

    async def _read_static_ring(self, client, *, retry: bool = False):
        state = await self._read_ble_status(client, retry=retry, complete_ring=True)
        if (
            not state.is_on
            or state.color_temp_kelvin
            or state.scene_code is not None
            or not getattr(state, "static_rgb", True)
        ):
            raise HomeAssistantError("The H60A6 must be in static RGB mode.")
        if len(state.ring_segments) != RING_SEGMENTS:
            raise HomeAssistantError("The H60A6 did not report all 12 ring segments.")
        return state

    async def _get_fixture_state(self, call: ServiceCall) -> dict:
        """Report the physical snapshot even when power or RGB mode is off."""
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        client = self.bluetooth_client(entry)
        self._reserve(entity_id)
        try:
            state = await self._read_fixture_snapshot(entry, client)
        finally:
            self._release(entity_id)
        return {
            "on": state.is_on,
            "brightness_pct": state.brightness,
            "color_temp_kelvin": state.color_temp_kelvin or None,
            "rgb": list(state.rgb),
            "scene_code": state.scene_code,
            "ring": [
                {"rgb": list(rgb), "brightness": brightness}
                for brightness, rgb in state.ring_segments
            ]
            if len(state.ring_segments) == RING_SEGMENTS
            else None,
            "center": {
                "on": state.center_on,
                "rgb": list(state.center_rgb),
            }
            if state.center_rgb is not None
            else None,
        }

    async def _read_fixture_snapshot(self, entry: ConfigEntry, client):
        try:
            async with asyncio.timeout(_FIXTURE_QUERY_TIMEOUT):
                return await self._read_ble_status(
                    client, retry=True, complete_ring=True
                )
        except _BluetoothReadError, TimeoutError:
            await self._wait_for_fixture_advertisement(entry)
            try:
                async with asyncio.timeout(_FIXTURE_QUERY_TIMEOUT):
                    return await self._read_ble_status(
                        client, retry=True, complete_ring=True
                    )
            except TimeoutError:
                raise _BluetoothReadError(
                    "The H60A6 Bluetooth state query timed out."
                ) from None

    async def _wait_for_fixture_advertisement(self, entry: ConfigEntry) -> None:
        address = (entry.data | entry.options).get("ble_address")
        if (
            not isinstance(address, str)
            or _BLE_ADDRESS.fullmatch(address) is None
            or _BLUETOOTH_DOMAIN not in self.hass.config.components
        ):
            raise _BluetoothReadError("The H60A6 Bluetooth state could not be read.")

        # Only explicit state reads request an active scan.
        from homeassistant.components import bluetooth

        if not bluetooth.async_scanner_count(self.hass, connectable=True):
            raise HomeAssistantError(
                "Home Assistant has no connectable Bluetooth scanner."
            )
        started = bluetooth.MONOTONIC_TIME()
        heard = self.hass.loop.create_future()

        @callback
        def advertisement(info) -> None:
            if info.connectable and info.time >= started and not heard.done():
                heard.set_result(None)

        # A fixed advertisement payload still proves the fixture is reachable.
        # The discovery callback only emits changes, so it can miss these packets.
        unsubscribe = bluetooth.async_register_advertisement_callback(
            self.hass, advertisement, address.upper()
        )
        scan = self.hass.async_create_task(
            bluetooth.async_request_active_scan(self.hass, _FIXTURE_SCAN_SECONDS)
        )
        try:
            async with asyncio.timeout(_FIXTURE_SCAN_SECONDS):
                await asyncio.wait((heard, scan), return_when=asyncio.FIRST_COMPLETED)
                if scan.done():
                    scan.result()
                await heard
        except TimeoutError:
            raise HomeAssistantError(
                "No recent H60A6 advertisement reached a connectable Home Assistant scanner."
            ) from None
        finally:
            unsubscribe()
            heard.cancel()
            scan.cancel()
            await asyncio.gather(scan, return_exceptions=True)

    async def _get_segment_state(self, call: ServiceCall) -> dict:
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        client = self.bluetooth_client(entry)
        cached = self.hass.states.get(entity_id)
        self._reserve(entity_id)
        try:
            try:
                async with asyncio.timeout(_FIXTURE_QUERY_TIMEOUT):
                    state = await self._read_static_ring(client, retry=True)
            except _BluetoothReadError, TimeoutError:
                if _BLUETOOTH_DOMAIN not in self.hass.config.components:
                    raise
                await self._wait_for_fixture_advertisement(entry)
                async with asyncio.timeout(_FIXTURE_QUERY_TIMEOUT):
                    state = await self._read_static_ring(client, retry=True)
            async with asyncio.timeout(_FIXTURE_QUERY_TIMEOUT):
                if (
                    cached is not None
                    and cached.state != STATE_ON
                    and self.hass.states.get(entity_id) is cached
                    and self._target(entity_id) is entry
                ):
                    # The provider's regular poll only reads LAN. Its explicit
                    # refresh can publish a Bluetooth observation for the light.
                    refresh = getattr(
                        self._coordinator(entry), "async_refresh_status", None
                    )
                    if callable(refresh):
                        await refresh()
        except HomeAssistantError:
            raise
        except Exception:
            raise HomeAssistantError(
                "The H60A6 did not return a Bluetooth segment status."
            ) from None
        finally:
            self._release(entity_id)
        registry = er.async_get(self.hass)
        center_id = registry.async_get_entity_id(
            "light", H60A6_PROVIDER, f"{entry.entry_id}_center"
        )
        center = registry.async_get(center_id) if center_id else None
        return {
            "ring": [
                {"brightness": brightness, "rgb": list(rgb)}
                for brightness, rgb in state.ring_segments
            ],
            "center": (
                {"on": state.center_on, "rgb": list(state.center_rgb)}
                if center is not None
                and center.disabled_by is None
                and type(state.center_on) is bool
                and state.center_rgb is not None
                else None
            ),
        }

    async def _apply_ring_design(self, call: ServiceCall) -> dict[str, int]:
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        client = self.bluetooth_client(entry)
        if not self.hass.states.is_state(entity_id, STATE_ON):
            raise HomeAssistantError(
                "Turn on the H60A6 before applying its ring design."
            )
        baseline = tuple(tuple(rgb) for rgb in call.data["baseline"])
        colors = tuple(tuple(rgb) for rgb in call.data["colors"])
        mask = sum(
            1 << index
            for index, (old, new) in enumerate(zip(baseline, colors, strict=True))
            if old != new
        )
        stop = self._reserve(entity_id).stop
        writing = False
        try:
            async with asyncio.timeout(17):
                before = await self._read_static_ring(client, retry=True)
                if tuple(tuple(rgb) for _, rgb in before.ring_segments) != baseline:
                    raise HomeAssistantError(
                        "The ring changed. Read its current colors before applying."
                    )
                if (
                    stop.is_set()
                    or self._target(entity_id) is not entry
                    or self.bluetooth_client(entry) is not client
                    or not self.hass.states.is_state(entity_id, STATE_ON)
                ):
                    raise HomeAssistantError(
                        "The H60A6 changed before the ring design was sent."
                    )
                if not mask:
                    return {"updated_segments": 0}
                packets = ring_packets(colors, mask=mask)
                writing = True
                await client.ble.async_send_packets(packets)
                after = await self._read_static_ring(client, retry=True)
                if tuple(tuple(rgb) for _, rgb in after.ring_segments) != colors:
                    raise HomeAssistantError(
                        "The reported ring colors do not match the design."
                    )
        except Exception as error:
            if writing:
                raise HomeAssistantError(
                    "The ring design could not be confirmed and may be partially applied. "
                    "Read the current ring before applying again."
                ) from None
            if isinstance(error, HomeAssistantError):
                raise
            raise HomeAssistantError(
                "Could not read the ring before applying the design."
            ) from None
        finally:
            self._release(entity_id)
        return {"updated_segments": mask.bit_count()}

    def _ring_store(self, entry: ConfigEntry) -> Store:
        return Store(
            self.hass,
            1,
            f"{DOMAIN}.ring_design.{entry.entry_id}",
            private=True,
            atomic_writes=True,
        )

    async def _load_ring_design(self, call: ServiceCall) -> dict:
        entity_id = call.data[ATTR_ENTITY_ID]
        store = self._ring_store(self._target(entity_id))
        self._reserve(entity_id)
        try:
            data = await store.async_load()
            return {"colors": None if data is None else _RING_COLORS(data["colors"])}
        except Exception:
            raise HomeAssistantError(
                "The stored ring design could not be read."
            ) from None
        finally:
            self._release(entity_id)

    async def _save_ring_design(self, call: ServiceCall) -> dict[str, bool]:
        entity_id = call.data[ATTR_ENTITY_ID]
        store = self._ring_store(self._target(entity_id))
        colors = call.data["colors"]
        self._reserve(entity_id)
        try:
            previous = await store.async_load()
            if previous is not None:
                _RING_COLORS(previous["colors"])
            await store.async_save({"colors": colors})
            if await store.async_load() != {"colors": colors}:
                raise OSError("The saved design did not match the request")
        except Exception:
            raise HomeAssistantError("The ring design could not be saved.") from None
        finally:
            self._release(entity_id)
        return {"saved": True}

    async def _list_local_scenes(
        self, call: ServiceCall
    ) -> dict[str, list[dict[str, str]]]:
        entry = self._target(call.data[ATTR_ENTITY_ID])
        return {"scenes": self.local_scene_metadata(entry)}

    def local_scene_metadata(self, entry: ConfigEntry) -> list[dict[str, str]]:
        """Describe the local catalogue without exposing commands or device identifiers."""
        catalogue = getattr(self._coordinator(entry), "scenes", {})
        metadata = []
        for effect, scene in catalogue.items():
            name = getattr(scene, "name", None)
            category = getattr(scene, "category", None)
            if (
                isinstance(effect, str)
                and effect.startswith("Scene: ")
                and isinstance(name, str)
                and 1 <= len(name) <= 128
                and isinstance(category, str)
                and 1 <= len(category) <= 128
            ):
                metadata.append({"effect": effect, "name": name, "category": category})
        return metadata

    async def _set_segment_brightness(self, call: ServiceCall) -> dict[str, int]:
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        client = self.bluetooth_client(entry)
        if not self.hass.states.is_state(entity_id, STATE_ON):
            raise HomeAssistantError(
                "Turn on the H60A6 before changing ring brightness."
            )
        indexes = {segment - 1 for segment in call.data["segments"]}
        percent = call.data["brightness_pct"]
        operation = self._reserve(entity_id)
        writing = False
        try:
            async with asyncio.timeout(17):
                before = await self._read_static_ring(client, retry=True)
                expected = tuple(
                    (percent if index in indexes else current, tuple(rgb))
                    for index, (current, rgb) in enumerate(before.ring_segments)
                )
                changed = [
                    index
                    for index in indexes
                    if before.ring_segments[index][0] != percent
                ]
                if (
                    operation.stop.is_set()
                    or self._target(entity_id) is not entry
                    or self.bluetooth_client(entry) is not client
                    or not self.hass.states.is_state(entity_id, STATE_ON)
                ):
                    raise HomeAssistantError(
                        "The H60A6 changed before the brightness command."
                    )
                if not changed:
                    return {"updated_segments": 0}
                packet = ring_brightness(sum(1 << index for index in changed), percent)
                writing = True
                await client.ble.async_send_packets([packet])
                after = await self._read_static_ring(client, retry=True)
                if (
                    tuple((level, tuple(rgb)) for level, rgb in after.ring_segments)
                    != expected
                ):
                    raise HomeAssistantError(
                        "The reported ring brightness differs from the request."
                    )
        except Exception as error:
            if writing:
                raise HomeAssistantError(
                    "The brightness change could not be confirmed. Read the ring before trying again."
                ) from None
            if isinstance(error, HomeAssistantError):
                raise
            raise HomeAssistantError(
                "Could not read the ring before changing brightness."
            ) from None
        finally:
            self._release(entity_id)
        return {"updated_segments": len(changed)}

    async def _set_segments(self, call: ServiceCall) -> None:
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        client = self.bluetooth_client(entry)
        if not self.hass.states.is_state(entity_id, STATE_ON):
            raise HomeAssistantError(
                "Turn on the H60A6 before changing its ring segments."
            )
        indexes = {value - 1 for value in call.data["segments"]}
        rgb = tuple(call.data["rgb_color"])
        packet = segment_color(sum(1 << index for index in indexes), rgb)
        stop = self._reserve(entity_id).stop
        try:
            async with asyncio.timeout(17):
                before = await self._read_static_ring(client, retry=True)
                expected = tuple(
                    rgb if index in indexes else tuple(current)
                    for index, (_, current) in enumerate(before.ring_segments)
                )
                if (
                    stop.is_set()
                    or self._target(entity_id) is not entry
                    or self.bluetooth_client(entry) is not client
                    or not self.hass.states.is_state(entity_id, STATE_ON)
                ):
                    raise HomeAssistantError(
                        "The H60A6 changed before the segment colors were sent."
                    )
                await client.ble.async_send_packets([packet])
                after = await self._read_static_ring(client, retry=True)
                if (
                    tuple(tuple(current) for _, current in after.ring_segments)
                    != expected
                ):
                    raise HomeAssistantError(
                        "The H60A6 did not confirm the requested ring segment colors."
                    )
        except HomeAssistantError:
            raise
        except Exception:
            raise HomeAssistantError(
                "The Bluetooth segment command could not be confirmed."
            ) from None
        finally:
            self._release(entity_id)

    async def _play_local_scene(self, call: ServiceCall) -> None:
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        client = self.bluetooth_client(entry)
        coordinator = self._coordinator(entry)
        scene = getattr(coordinator, "scenes", {}).get(call.data["scene"])
        payload = getattr(scene, "scene_param", None)
        code = getattr(scene, "scene_code", None)
        if not isinstance(payload, str) or len(payload) > 4 * (
            (MAX_SCENE_BYTES + 2) // 3
        ):
            raise HomeAssistantError(
                "This scene has no supported local H60A6 catalogue payload."
            )
        try:
            frames = h60a6_scene(code, base64.b64decode(payload, validate=True))
        except Base64Error, ValueError, TypeError:
            raise HomeAssistantError(
                "The local scene payload is invalid or unsupported."
            ) from None
        if not self.hass.states.is_state(entity_id, STATE_ON):
            raise HomeAssistantError("Turn on the H60A6 before playing a local scene.")
        operation = self._reserve(entity_id)
        try:
            async with asyncio.timeout(25):
                before = await self._read_ble_status(client, retry=True)
                if (
                    not before.is_on
                    or operation.stop.is_set()
                    or self._target(entity_id) is not entry
                    or not self.hass.states.is_state(entity_id, STATE_ON)
                    or self.bluetooth_client(entry) is not client
                ):
                    raise HomeAssistantError(
                        "The H60A6 changed before the local scene was sent."
                    )
                # Use the provider's locked batch writer for encryption and inter-frame pacing.
                await client.ble.async_send_packets(list(frames))
                actual = await self._read_ble_status(client, retry=True)
                if not actual.is_on or actual.scene_code != code:
                    raise HomeAssistantError(
                        "The H60A6 did not confirm the selected local scene."
                    )
                await coordinator.async_refresh_status()
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            raise HomeAssistantError(
                "The local Bluetooth scene could not be confirmed."
            ) from None
        except HomeAssistantError:
            raise
        except Exception:
            raise HomeAssistantError(
                "The local Bluetooth scene could not be confirmed."
            ) from None
        finally:
            self._release(entity_id)

    async def _stop_effect(self, call: ServiceCall) -> dict[str, bool]:
        entity_id = call.data[ATTR_ENTITY_ID]
        self._target(entity_id)
        operation = self._active.get(entity_id)
        if operation is None or not operation.preview:
            return {"stopped": False, "ring_restored": False}
        operation.stop.set()
        result = await asyncio.shield(operation.done)
        if result is None:
            raise HomeAssistantError(
                "The preview ended without confirming the original H60A6 ring."
            )
        return {"stopped": True, "ring_restored": bool(result["ring_restored"])}

    async def _play_effect(self, call: ServiceCall) -> dict[str, int | bool]:
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        state = self.hass.states.get(entity_id)
        if (
            state is None
            or state.state != STATE_ON
            or state.attributes.get("color_mode") != "rgb"
        ):
            raise HomeAssistantError(
                "The Bluetooth preview requires a powered-on H60A6 in RGB mode."
            )
        client = self.bluetooth_client(entry)

        stop = self._reserve(entity_id, preview=True).stop
        changed = False
        result = None

        @callback
        def state_changed(event) -> None:
            nonlocal changed
            previous = event.data["old_state"]
            current = event.data["new_state"]
            if (
                current is None
                or previous is None
                or current.state != STATE_ON
                or current.attributes != previous.attributes
            ):
                changed = True
                stop.set()

        unsubscribe = async_track_state_change_event(
            self.hass, [entity_id], state_changed
        )
        timer = None
        try:
            effect = await self.hass.async_add_executor_job(_load_ring_effect)
            effect = replace(
                effect,
                palette=tuple((r, g, b) for r, g, b in call.data["palette"])
                if "palette" in call.data
                else effect.palette,
                clockwise=call.data.get("clockwise", effect.clockwise),
            )
            before = None
            async with asyncio.timeout(12):
                for _ in range(3):
                    if stop.is_set():
                        break
                    before = await client.async_get_ble_status(timeout=2)
                    if (
                        before is not None
                        and before.is_on
                        and before.scene_code is None
                        and before.color_temp_kelvin == 0
                        and len(before.ring_segments) == 12
                    ):
                        break
                    await asyncio.sleep(0.25)
            if stop.is_set():
                if changed:
                    raise HomeAssistantError("The H60A6 changed before preview.")
                result = {"frames_sent": 0, "ring_restored": False}
                return result
            if before is None:
                raise HomeAssistantError(
                    "The H60A6 did not reply to the Bluetooth status query."
                )
            if (
                not before.is_on
                or before.scene_code is not None
                or before.color_temp_kelvin != 0
            ):
                raise HomeAssistantError(
                    "The H60A6 reports power off, a scene or white mode. Use static RGB for preview."
                )
            if len(before.ring_segments) != 12:
                raise HomeAssistantError(
                    "The H60A6 did not report all 12 ring segments. The preview sent no frames."
                )
            baseline = tuple(
                (brightness, tuple(rgb)) for brightness, rgb in before.ring_segments
            )
            restoration = ring_packets(tuple(rgb for _, rgb in baseline))
            loop = asyncio.get_running_loop()
            duration = call.data["duration"]
            timer = loop.call_later(duration, stop.set)
            started_writing = False

            async def write(packets: list[bytes]) -> None:
                nonlocal started_writing
                if not stop.is_set():
                    started_writing = True
                    await client.ble.async_send_packets(packets)

            try:
                async with asyncio.timeout(duration + 3):
                    count = await play_ring(
                        write,
                        stop,
                        call.data.get("frames_per_second", effect.frames_per_second),
                        call.data["arm_delay_ms"] / 1000,
                        effect,
                    )
            finally:
                if started_writing and not changed:
                    async with asyncio.timeout(12):
                        if client is not self.bluetooth_client(self._target(entity_id)):
                            raise HomeAssistantError(
                                "The Bluetooth fixture changed during preview."
                            )
                        current = await client.async_get_ble_status(timeout=3)
                        if (
                            changed
                            or current is None
                            or not current.is_on
                            or current.scene_code is not None
                            or current.color_temp_kelvin != 0
                        ):
                            raise HomeAssistantError(
                                "The Bluetooth fixture changed or became unavailable during preview."
                            )
                        await client.ble.async_send_packets(restoration)
                        after = await client.async_get_ble_status(timeout=3)
                        if (
                            after is None
                            or not after.is_on
                            or tuple(
                                (brightness, tuple(rgb))
                                for brightness, rgb in after.ring_segments
                            )
                            != baseline
                        ):
                            raise HomeAssistantError(
                                "The H60A6 did not confirm restoration of its original ring."
                            )
            result = {
                "frames_sent": count,
                "ring_restored": started_writing and not changed,
            }
            return result
        except HomeAssistantError:
            raise
        except Exception:
            raise HomeAssistantError(
                "H60A6 Bluetooth preview or restoration failed."
            ) from None
        finally:
            unsubscribe()
            if timer is not None:
                timer.cancel()
            self._release(entity_id, result)
