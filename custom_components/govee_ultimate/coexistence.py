# SPDX-License-Identifier: GPL-3.0-or-later
"""Actions that leave the legacy Home Assistant integrations in charge of state."""

import asyncio
import socket
from ipaddress import IPv4Address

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
from .core.effects import moving_point
from .core.frame_player import play_frames
from .core.lan_protocol import DEVICE_PORT

H60A6_PROVIDER = "govee_h60a6_local"
SET_SEGMENT = "set_segment_color"
PLAY_EFFECT = "play_effect"
BLACK = (0, 0, 0)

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
_EFFECT_SCHEMA = vol.Schema(
    {
        **_TARGET,
        vol.Required("frames_per_second"): vol.All(int, vol.Range(min=1, max=12)),
        vol.Required("arm_delay_ms"): vol.All(int, vol.Range(min=80, max=2000)),
        vol.Required("duration"): vol.All(int, vol.Range(min=1, max=30)),
    }
)


class CoexistenceActions:
    """Route explicit BLE writes and bounded LAN previews to registered fixtures."""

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

    async def close(self) -> None:
        """Signal attached previews to disarm before Home Assistant unloads."""
        self._closing = True
        for action in (SET_SEGMENT, PLAY_EFFECT):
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

    async def _play_effect(self, call: ServiceCall) -> dict[str, int]:
        entity_id = call.data[ATTR_ENTITY_ID]
        entry = self._target(entity_id)
        config = entry.data | entry.options
        try:
            host = IPv4Address(config.get("host"))
        except TypeError, ValueError:
            raise HomeAssistantError(
                "H60A6 Local does not have a valid LAN address."
            ) from None
        if (
            not host.is_private
            or host.is_loopback
            or host.is_reserved
            or host.is_unspecified
            or host.is_link_local
        ):
            raise HomeAssistantError(
                "The H60A6 LAN address must be on the local network."
            )
        state = self.hass.states.get(entity_id)
        if state is None or state.state != STATE_ON:
            raise HomeAssistantError(
                "Turn on the H60A6 before starting the effect preview."
            )

        stop, _ = self._reserve(entity_id)
        loop = asyncio.get_running_loop()
        timer = loop.call_later(call.data["duration"], stop.set)

        @callback
        def state_changed(event) -> None:
            previous = event.data["old_state"]
            current = event.data["new_state"]
            if (
                current is None
                or previous is None
                or current.state != STATE_ON
                or current.attributes != previous.attributes
            ):
                stop.set()

        unsubscribe = async_track_state_change_event(
            self.hass, [entity_id], state_changed
        )
        rendered = 0

        def render(step: int):
            nonlocal rendered
            rendered += 1
            return moving_point(
                step,
                ((64, 0, 0), (0, 32, 64)),
                clockwise=True,
                background=BLACK,
                center=BLACK,
            )

        async def keep_external_state() -> None:
            # Disarm releases the overlay; the owning integration retains power and color.
            # Replaying an old snapshot here could override a concurrent command.
            return None

        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
                udp.setblocking(False)
                await play_frames(
                    render=render,
                    send=lambda packet: udp.sendto(packet, (str(host), DEVICE_PORT)),
                    restore=keep_external_state,
                    stop=stop,
                    frames_per_second=call.data["frames_per_second"],
                    arm_delay=call.data["arm_delay_ms"] / 1000,
                )
        except OSError:
            raise HomeAssistantError(
                "The H60A6 effect datagram could not be sent."
            ) from None
        finally:
            unsubscribe()
            timer.cancel()
            self._release(entity_id)
        return {"frames_sent": rendered}
