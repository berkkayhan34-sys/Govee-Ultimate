# SPDX-License-Identifier: GPL-3.0-or-later
"""Actions that leave the legacy Home Assistant integrations in charge of state."""

import asyncio
import base64
from binascii import Error as Base64Error
from dataclasses import replace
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

from .const import DOMAIN
from .core.ble_preview import play_ring, ring_packets
from .core.ble_protocol import MAX_SCENE_BYTES, h60a6_scene, segment_color
from .core.effects import RingEffect, parse_ring_effect

H60A6_PROVIDER = "govee_h60a6_local"
SET_SEGMENT = "set_segment_color"
SET_SEGMENTS = "set_segments"
GET_SEGMENT_STATE = "get_segment_state"
PLAY_LOCAL_SCENE = "play_local_scene"
LIST_LOCAL_SCENES = "list_local_scenes"
PLAY_EFFECT = "play_effect"

_CHANNEL = vol.All(int, vol.Range(min=0, max=255))
_TARGET = {
    vol.Required(ATTR_ENTITY_ID): cv.entity_id,
    vol.Required("confirm"): vol.All(bool, vol.In([True])),
}
_SEGMENT_SCHEMA = vol.Schema(
    {
        **_TARGET,
        vol.Required("segment"): vol.In(["ring", "center"]),
        vol.Required("rgb_color"): vol.All([_CHANNEL], vol.Length(min=3, max=3)),
    }
)
_SEGMENTS_SCHEMA = vol.Schema(
    {
        **_TARGET,
        vol.Required("segments"): vol.All(
            [vol.All(int, vol.Range(min=1, max=12))], vol.Length(min=1, max=12)
        ),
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


class CoexistenceActions:
    """Route explicit BLE writes and bounded previews to registered fixtures."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._active: dict[str, tuple[asyncio.Event, asyncio.Future]] = {}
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
            self.hass, DOMAIN, SET_SEGMENTS, self._set_segments, schema=_SEGMENTS_SCHEMA
        )
        async_register_admin_service(
            self.hass,
            DOMAIN,
            GET_SEGMENT_STATE,
            self._get_segment_state,
            schema=vol.Schema({vol.Required(ATTR_ENTITY_ID): cv.entity_id}),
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
            GET_SEGMENT_STATE,
            PLAY_LOCAL_SCENE,
            LIST_LOCAL_SCENES,
            PLAY_EFFECT,
        ):
            self.hass.services.async_remove(DOMAIN, action)
        active = tuple(self._active.values())
        for stop, _ in active:
            stop.set()
        if active:
            await asyncio.gather(*(done for _, done in active))

    def _reserve(self, entity_id: str) -> tuple[asyncio.Event, asyncio.Future]:
        if self._closing or entity_id in self._active:
            raise HomeAssistantError("A Govee Ultimate action already owns this light.")
        operation = (asyncio.Event(), asyncio.get_running_loop().create_future())
        self._active[entity_id] = operation
        return operation

    def _release(self, entity_id: str) -> None:
        _, done = self._active.pop(entity_id)
        done.set_result(None)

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

    def _ble_client(self, entry: ConfigEntry):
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

    async def _get_segment_state(self, call: ServiceCall) -> dict:
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        client = self._ble_client(entry)
        if not self.hass.states.is_state(entity_id, STATE_ON):
            raise HomeAssistantError("Turn on the H60A6 to read its segments.")
        self._reserve(entity_id)
        try:
            async with asyncio.timeout(7):
                state = await client.async_get_ble_status(timeout=4)
        except Exception:
            raise HomeAssistantError(
                "The H60A6 did not return a Bluetooth segment status."
            ) from None
        finally:
            self._release(entity_id)
        if (
            state is None
            or not state.is_on
            or state.color_temp_kelvin
            or state.scene_code is not None
        ):
            raise HomeAssistantError("The H60A6 must be in static RGB mode.")
        if len(state.ring_segments) != 12:
            raise HomeAssistantError("The H60A6 did not report all 12 ring segments.")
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

    async def _list_local_scenes(
        self, call: ServiceCall
    ) -> dict[str, list[dict[str, str]]]:
        entry = self._target(call.data[ATTR_ENTITY_ID])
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
        return {"scenes": metadata}

    async def _set_segments(self, call: ServiceCall) -> None:
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        client = self._ble_client(entry)
        if not self.hass.states.is_state(entity_id, STATE_ON):
            raise HomeAssistantError(
                "Turn on the H60A6 before changing its ring segments."
            )
        indexes = {value - 1 for value in call.data["segments"]}
        rgb = tuple(call.data["rgb_color"])
        packet = segment_color(sum(1 << index for index in indexes), rgb)
        self._reserve(entity_id)
        try:
            async with asyncio.timeout(12):
                before = await client.async_get_ble_status(timeout=3)
                if (
                    before is None
                    or not before.is_on
                    or before.color_temp_kelvin
                    or before.scene_code is not None
                ):
                    raise HomeAssistantError("The H60A6 must be in static RGB mode.")
                await client.ble.async_send_packets([packet])
                after = await client.async_get_ble_status(timeout=3)
                if (
                    after is None
                    or not after.is_on
                    or len(after.ring_segments) != 12
                    or any(
                        tuple(after.ring_segments[index][1]) != rgb for index in indexes
                    )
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
        client = self._ble_client(entry)
        coordinator = self._coordinator(entry)
        scene = getattr(coordinator, "scenes", {}).get(call.data["scene"])
        payload = getattr(scene, "scene_param", None)
        if not isinstance(payload, str) or not 1 <= len(payload) <= 4 * (
            (MAX_SCENE_BYTES + 2) // 3
        ):
            raise HomeAssistantError(
                "This scene has no supported local H60A6 catalogue payload."
            )
        try:
            frames = h60a6_scene(
                scene.scene_code, base64.b64decode(payload, validate=True)
            )
        except Base64Error, ValueError, TypeError:
            raise HomeAssistantError(
                "The local scene payload is invalid or unsupported."
            ) from None
        if not self.hass.states.is_state(entity_id, STATE_ON):
            raise HomeAssistantError("Turn on the H60A6 before playing a local scene.")
        self._reserve(entity_id)
        try:
            async with asyncio.timeout(25):
                # Use the provider's locked batch writer for encryption and inter-frame pacing.
                await client.ble.async_send_packets(list(frames))
                actual = await client.async_get_ble_status(timeout=3)
                if actual is None or actual.scene_code != scene.scene_code:
                    raise HomeAssistantError(
                        "The H60A6 did not confirm the selected local scene."
                    )
                await coordinator.async_refresh_status()
        except HomeAssistantError:
            raise
        except Exception:
            raise HomeAssistantError(
                "The local Bluetooth scene could not be confirmed."
            ) from None
        finally:
            self._release(entity_id)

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
        client = self._ble_client(entry)

        stop, _ = self._reserve(entity_id)
        changed = False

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
                raise HomeAssistantError("The H60A6 changed before preview.")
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
                        if client is not self._ble_client(self._target(entity_id)):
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
            return {
                "frames_sent": count,
                "ring_restored": started_writing and not changed,
            }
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
            self._release(entity_id)
