# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-device serialization and verification for Govee LAN."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from ipaddress import IPv4Address
from math import isfinite
from typing import Protocol

from .lan_protocol import (
    RAZER_OFF,
    RAZER_ON,
    RGB,
    Discovery,
    Intent,
    LightState,
    encode_frames,
    encode_intent,
    encode_razer_colours,
)

COMMAND_SPACING = 0.1
SETTLE_TIME = 1.0
DEVICE_TIMEOUT = 45.0
# A light silent for longer than this missed a status poll (one every 10 to 15
# seconds). It may have restarted, which ends its streaming mode.
STREAM_RESUME_GAP = 25.0
TRANSITION_INTERVAL = 0.4
MAX_TRANSITION_STEPS = 60
WHITE: RGB = (255, 255, 255)
GATHER_TIME = 0.05  # how long a section's colour waits for the other sections
STREAM_FPS = 25  # watched on the H612F: faster is no smoother, slower steps

type SectionFrames = Callable[[tuple[RGB, ...]], tuple[bytes, ...]]
"""The Bluetooth-format frames that give a strip's sections these colours."""

type Painter = Callable[[float], tuple[RGB, ...]]
"""The picture to show a number of seconds into a stream."""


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
        self._stream: asyncio.Task | None = None
        self._resume_stream = False
        self._asked: tuple[dict[int, RGB], int | None] | None = None
        self._painting: asyncio.Task[None] | None = None
        self.sections: tuple[RGB, ...] | None = None
        """The still colours last given to a strip's sections; None once it shows anything else."""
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

    @property
    def whole_colour(self) -> RGB:
        """The colour the light reports; white when it reports none (a white temperature)."""
        return self.state.rgb if self.state and any(self.state.rgb) else WHITE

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

    async def close(self) -> None:
        """End any stream, handing the light back, then stop using the device."""
        self._sequence += 1
        self._superseded.set()
        await self._end_stream()
        self.disconnect()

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
        if not intent.on:
            self._asked = None
        if intent.rgb is not None or intent.kelvin is not None:
            self._asked = self.sections = None
        self._sequence += 1
        sequence = self._sequence
        self._superseded.set()
        superseded = self._superseded = asyncio.Event()

        try:
            async with self._lock:
                if sequence != self._sequence:
                    return
                await self._end_stream()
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

    async def paint_sections(
        self,
        colours: Mapping[int, RGB],
        count: int,
        encode: SectionFrames,
        brightness: int | None = None,
    ) -> None:
        """Give some of a strip's ``count`` sections a still colour; the others keep theirs.

        Sections asked for at the same moment (a scene sets each with a call of
        its own) go to the light together, so it never shows a mix of the old
        and the new colours. The light holds the colours itself. Its status
        does not say them, so only the power-on is confirmed.
        """
        if self._asked is None or self._painting is None:
            self._asked = ({}, None)
            self._painting = asyncio.create_task(self._paint_asked(count, encode))
        asked, level = self._asked
        asked.update(colours)
        self._asked = (asked, level if brightness is None else brightness)
        await asyncio.shield(self._painting)

    async def _paint_asked(self, count: int, encode: SectionFrames) -> None:
        await asyncio.sleep(GATHER_TIME)
        if self._asked is None:
            return  # a newer command for the whole light took over
        asked, brightness = self._asked
        before = self.sections or (self.whole_colour,) * count
        sections = tuple(asked.get(i, before[i]) for i in range(count))
        packet = encode_frames(encode(sections))
        level = encode_intent(Intent(on=True, brightness=brightness), needs_power=False)

        async def run(discovery: Discovery, sequence: int, _: asyncio.Event) -> None:
            # Nothing confirms the colours, so they are sent twice.
            await self._send((*level, packet, packet), discovery, sequence=sequence)

        # Kept from here on, so that sections asked for meanwhile add to them.
        self.sections = sections
        await self._after_power_on(run, already_on=True)

    async def play_frames(self, frames: tuple[bytes, ...]) -> None:
        """Turn the light on (confirmed), then hand it Bluetooth-format frames to run itself.

        Used for the light's own scenes. The status reply does not say which
        scene plays, so only the power-on is confirmed.
        """
        packet = encode_frames(frames)  # refuse bad frames before anything is sent

        async def run(discovery: Discovery, sequence: int, _: asyncio.Event) -> None:
            await self._send((packet,), discovery, sequence=sequence)

        self.sections = None
        await self._after_power_on(run)

    async def stream(self, painter: Painter) -> None:
        """Turn the light on (confirmed), then keep sending it pictures until another command.

        Returns once the stream runs. It ends when a newer command arrives
        (which waits for it to end), the light reports itself off, or the
        address goes; the light then returns to what it showed before.
        """
        encode_razer_colours(
            painter(0.0)
        )  # refuse a bad painter before anything is sent

        async def run(
            discovery: Discovery, sequence: int, superseded: asyncio.Event
        ) -> None:
            if await self._send((RAZER_ON,), discovery, sequence=sequence):
                self._resume_stream = False
                self._stream = asyncio.create_task(
                    self._run_stream(painter, discovery, sequence, superseded),
                    name=f"govee_ultimate stream {discovery.device_id}",
                )

        self.sections = None
        await self._after_power_on(run)

    async def _after_power_on(
        self,
        then: Callable[[Discovery, int, asyncio.Event], Awaitable[None]],
        *,
        already_on: bool = False,
    ) -> None:
        # With already_on a light that reports itself on is not switched on first.
        # The power-on and what follows are one command: a newer command, even
        # one sent during the power-on, supersedes both.
        self._asked = None
        self._sequence += 1
        sequence = self._sequence
        self._superseded.set()
        superseded = self._superseded = asyncio.Event()
        power = Intent(on=True)
        try:
            async with self._lock:
                if sequence != self._sequence:
                    return
                await self._end_stream()
                if not self._assigned:
                    raise OSError("Govee LAN device has no assigned address")
                discovery = self.discovery
                lit = self.online and self.state is not None and self.state.on
                for attempt in range(0 if already_on and lit else 2):
                    if not await self._send(
                        self._encode(power), discovery, sequence=sequence
                    ):
                        return
                    if await self._verify(power, sequence):
                        break
                    if attempt:
                        self.last_command_result = "unconfirmed"
                        raise CommandUnconfirmedError
                # _verify also returns when a newer command took over.
                if sequence != self._sequence:
                    return
                await then(discovery, sequence, superseded)
                if sequence == self._sequence:
                    self._restore_brightness = None
                    self.last_command_result = "sent"
        except OSError as error:
            if sequence == self._sequence:
                self.last_command_result = "transport_error"
            raise CommandUnconfirmedError from error
        finally:
            self._notify()

    async def _run_stream(
        self,
        painter: Painter,
        discovery: Discovery,
        sequence: int,
        superseded: asyncio.Event,
    ) -> None:
        loop = asyncio.get_running_loop()
        started = loop.time()
        sent = 0
        try:
            while (
                sequence == self._sequence
                and self._assigned
                and self.discovery == discovery
                and (self.state is None or self.state.on)
            ):
                if self._resume_stream:
                    # Without this a light that restarted ignores the pictures
                    # and shows its own white or colour until the next command.
                    self._resume_stream = False
                    self._io.send(discovery.host, RAZER_ON)
                self._io.send(
                    discovery.host,
                    encode_razer_colours(painter(loop.time() - started)),
                )
                sent += 1
                delay = started + sent / STREAM_FPS - loop.time()
                if delay > 0:
                    try:
                        await asyncio.wait_for(superseded.wait(), delay)
                    except TimeoutError:
                        pass
        except OSError:
            if sequence == self._sequence:
                self.last_command_result = "transport_error"
        finally:
            # Hand the light back unless its address went to another device.
            if self._assigned and self.discovery == discovery:
                try:
                    self._io.send(discovery.host, RAZER_OFF)
                except OSError:
                    if sequence == self._sequence:
                        self.last_command_result = "transport_error"

    async def _end_stream(self) -> None:
        """Wait for a running stream to hand the light back (the caller already superseded it)."""
        if (task := self._stream) is not None:
            self._stream = None
            await task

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
        now = asyncio.get_running_loop().time()
        if self._last_seen is not None and now - self._last_seen > STREAM_RESUME_GAP:
            self._resume_stream = True
        self.state = state
        self._last_seen = now

    def _notify(self) -> None:
        for listener in tuple(self.listeners):
            listener()
