# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-device serialization and verification for Govee LAN."""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from ipaddress import IPv4Address
from math import isfinite
from typing import Protocol

from .lan_protocol import Discovery, Intent, LightState, encode_intent

COMMAND_SPACING = 0.1
SETTLE_TIME = 1.0
DEVICE_TIMEOUT = 45.0
TRANSITION_INTERVAL = 0.4
MAX_TRANSITION_STEPS = 60


class LanIO(Protocol):
    """Network operations used by one device session."""

    def send(self, host: IPv4Address, packet: bytes) -> None:
        """Send one control packet."""

    async def read(self, host: IPv4Address) -> LightState | None:
        """Return a status response or None on timeout."""


class CommandUnconfirmedError(Exception):
    """The device did not confirm an absolute command."""


class UnsafeLanPowerOffError(Exception):
    """The device may reboot if it receives a LAN power-off request."""


class LightSession:
    """Own the confirmed state and command ordering for one physical light."""

    def __init__(self, discovery: Discovery, io: LanIO) -> None:
        self.discovery = discovery
        self._io = io
        self._lock = asyncio.Lock()
        self._sequence = 0
        self._last_send: float | None = None
        self._last_seen: float | None = None
        self._assigned = True
        self._superseded = asyncio.Event()
        self._restore_brightness: int | None = None
        self.state: LightState | None = None
        self.last_command_result: str | None = None
        self.listeners: set[Callable[[], None]] = set()

    @property
    def online(self) -> bool:
        """Whether a recent status reply confirmed reachability."""
        return (
            self._assigned
            and self._last_seen is not None
            and asyncio.get_running_loop().time() - self._last_seen < DEVICE_TIMEOUT
        )

    def update_discovery(self, discovery: Discovery) -> None:
        """Discard state and cancel retries when the device moves endpoints."""
        if discovery.host != self.discovery.host:
            self._sequence += 1
            self._superseded.set()
            self._restore_brightness = None
            self._last_seen = None
            self.state = None
        self.discovery = discovery
        self._assigned = True

    def disconnect(self) -> None:
        """Stop using an address that no longer belongs to this device."""
        self._assigned = False
        self._sequence += 1
        self._superseded.set()
        self._restore_brightness = None
        self._last_seen = None
        self.state = None
        self._notify()

    async def refresh(self) -> None:
        """Read status without generating any control command."""
        if not self._assigned or self._lock.locked():
            return
        async with self._lock:
            sequence = self._sequence
            state = await self._io.read(self.discovery.host)
            if sequence == self._sequence and state is not None:
                self._accept(state)
        self._notify()

    async def apply(self, intent: Intent, *, transition: float | None = None) -> None:
        """Apply the newest intent, with a paced fade when requested."""
        self._sequence += 1
        sequence = self._sequence
        self._superseded.set()
        superseded = self._superseded = asyncio.Event()

        try:
            async with self._lock:
                if sequence != self._sequence:
                    return
                if not self._assigned:
                    raise OSError("Govee LAN device has no assigned address")
                discovery = self.discovery
                if (
                    not intent.on
                    and discovery.sku == "H60A6"
                    and (
                        discovery.wifi_version is None
                        or tuple(map(int, discovery.wifi_version.split(".")))
                        < (1, 0, 49)
                    )
                ):
                    self.last_command_result = "firmware_guard"
                    raise UnsafeLanPowerOffError

                if (
                    intent.on
                    and intent.brightness is None
                    and self._restore_brightness is not None
                    and self.state is not None
                    and not self.state.on
                ):
                    intent = replace(intent, brightness=self._restore_brightness)
                faded = False
                if transition is not None and isfinite(transition) and transition > 0:
                    state = await self._io.read(discovery.host)
                    if superseded.is_set():
                        return
                    if state is None:
                        self.last_command_result = "unconfirmed"
                        raise CommandUnconfirmedError(
                            "No fresh state to start a transition"
                        )
                    self._accept(state)
                    faded = await self._fade(intent, transition, sequence, superseded)
                    if superseded.is_set():
                        return
                initial = () if faded and intent.on else self._encode(intent)
                if not await self._send(initial, discovery, sequence=sequence):
                    return
                if not await self._verify(intent, sequence):
                    if (
                        faded
                        and intent.on
                        and self.state is not None
                        and not self.state.on
                    ):
                        self.last_command_result = "unconfirmed"
                        raise CommandUnconfirmedError
                    retry = self._encode(intent, powered_on=faded and intent.on)
                    if not await self._send(retry, discovery, sequence=sequence):
                        return
                    if not await self._verify(intent, sequence):
                        self.last_command_result = "unconfirmed"
                        raise CommandUnconfirmedError
                if intent.on and sequence == self._sequence:
                    self._restore_brightness = None
        except OSError as error:
            if sequence == self._sequence:
                self.last_command_result = "transport_error"
            raise CommandUnconfirmedError from error
        finally:
            self._notify()

    async def _verify(self, intent: Intent, sequence: int) -> bool:
        await asyncio.sleep(SETTLE_TIME)
        if sequence != self._sequence:
            return True

        state = await self._io.read(self.discovery.host)
        if sequence != self._sequence:
            return True
        if state is None:
            return False
        self._accept(state)
        if not intent.matches(state):
            return False

        self.last_command_result = "confirmed"
        return True

    async def _fade(
        self, intent: Intent, duration: float, sequence: int, superseded: asyncio.Event
    ) -> bool:
        before = self.state
        assert before is not None
        if not before.on and not intent.on:
            return False
        if not intent.on:
            self._restore_brightness = max(1, before.brightness)
        start_level = max(1, before.brightness) if before.on else 1
        end_level = (intent.brightness or max(1, before.brightness)) if intent.on else 1
        count = max(1, min(MAX_TRANSITION_STEPS, int(duration / TRANSITION_INTERVAL)))
        loop = asyncio.get_running_loop()
        started = loop.time()
        discovery = self.discovery
        previous = None
        for step in range(count + 1):
            delay = started + duration * step / count - loop.time()
            if delay > 0:
                try:
                    await asyncio.wait_for(superseded.wait(), delay)
                    return False
                except TimeoutError:
                    pass
            if superseded.is_set():
                return False
            fraction = step / count
            rgb = None
            kelvin = None
            if intent.rgb is not None:
                rgb = tuple(
                    round(a + (b - a) * fraction)
                    for a, b in zip(before.rgb, intent.rgb, strict=True)
                )
            if intent.kelvin is not None:
                start_kelvin = before.kelvin or intent.kelvin
                kelvin = round(start_kelvin + (intent.kelvin - start_kelvin) * fraction)
            frame = Intent(
                on=True,
                brightness=round(start_level + (end_level - start_level) * fraction),
                rgb=rgb,
                kelvin=kelvin,
            )
            if frame == previous:
                continue
            packets = encode_intent(frame, needs_power=step == 0 and not before.on)
            if not await self._send(packets, discovery, sequence=sequence):
                return False
            previous = frame
        return True

    def _encode(self, intent: Intent, *, powered_on: bool = False) -> tuple[bytes, ...]:
        changes_appearance = any(
            value is not None
            for value in (intent.brightness, intent.rgb, intent.kelvin)
        )
        return encode_intent(
            intent,
            needs_power=not powered_on
            and (
                not changes_appearance
                or not self.online
                or self.state is None
                or self.state.on != intent.on
            ),
        )

    async def _send(
        self,
        packets: tuple[bytes, ...],
        discovery: Discovery,
        *,
        sequence: int,
    ) -> bool:
        loop = asyncio.get_running_loop()
        for packet in packets:
            if self._last_send is not None:
                remaining = self._last_send + COMMAND_SPACING - loop.time()
                if remaining > 0:
                    await asyncio.sleep(remaining)
            if (
                not self._assigned
                or self.discovery != discovery
                or sequence != self._sequence
            ):
                return False
            self._io.send(discovery.host, packet)
            self._last_send = loop.time()
        return True

    def _accept(self, state: LightState) -> None:
        self.state = state
        self._last_seen = asyncio.get_running_loop().time()

    def _notify(self) -> None:
        for listener in tuple(self.listeners):
            listener()
