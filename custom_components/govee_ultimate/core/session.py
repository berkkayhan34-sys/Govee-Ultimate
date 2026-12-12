# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-device serialization and verification for Govee LAN."""

import asyncio
from collections.abc import Callable
from ipaddress import IPv4Address
from typing import Protocol

from .lan_protocol import Discovery, Intent, LightState, encode_intent

COMMAND_SPACING = 0.1
SETTLE_TIME = 1.0
DEVICE_TIMEOUT = 45.0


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
            self._last_seen = None
            self.state = None
        self.discovery = discovery
        self._assigned = True

    def disconnect(self) -> None:
        """Stop using an address that no longer belongs to this device."""
        self._assigned = False
        self._sequence += 1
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

    async def apply(self, intent: Intent) -> None:
        """Send the command once, then verify and retry at most once."""
        self._sequence += 1
        sequence = self._sequence

        try:
            async with self._lock:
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

                initial = encode_intent(
                    intent,
                    needs_power=(
                        not any(
                            value is not None
                            for value in (intent.brightness, intent.rgb, intent.kelvin)
                        )
                        or not self.online
                        or self.state is None
                        or self.state.on != intent.on
                    ),
                )
                if not await self._send(initial, discovery):
                    return
                if not await self._verify(intent, sequence):
                    retry = encode_intent(intent)
                    if not await self._send(retry, discovery, retry_sequence=sequence):
                        return
                    if not await self._verify(intent, sequence):
                        self.last_command_result = "unconfirmed"
                        raise CommandUnconfirmedError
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
        self._last_seen = asyncio.get_running_loop().time()
        if not intent.matches(state):
            return False

        self.last_command_result = "confirmed"
        self._accept(state)
        return True

    async def _send(
        self,
        packets: tuple[bytes, ...],
        discovery: Discovery,
        *,
        retry_sequence: int | None = None,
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
                or (retry_sequence is not None and retry_sequence != self._sequence)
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
