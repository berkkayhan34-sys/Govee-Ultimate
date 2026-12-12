# SPDX-License-Identifier: GPL-3.0-or-later
"""Pace a frame stream and release it through the owning device session."""

import asyncio
from collections.abc import Awaitable, Callable
from math import floor, isfinite

from .frame_protocol import stream_frame, stream_toggle
from .lan_protocol import RGB


async def play_frames(
    *,
    render: Callable[[int], tuple[RGB, ...]],
    send: Callable[[bytes], None],
    restore: Callable[[], Awaitable[None]],
    stop: asyncio.Event,
    frames_per_second: float,
    arm_delay: float,
) -> None:
    """Run under the device session's exclusive ownership and restoration policy.

    The caller must supply measured timing and a restore operation for the
    captured state. It must serialize this operation with normal light control.
    The sender is a bounded, non-blocking datagram write.
    """
    if not isfinite(frames_per_second) or frames_per_second <= 0:
        raise ValueError("Playback needs a positive measured frame rate")
    if not isfinite(arm_delay) or arm_delay < 0:
        raise ValueError("Playback needs a nonnegative measured arming delay")
    if stop.is_set():
        return

    loop = asyncio.get_running_loop()
    try:
        send(stream_toggle(True))
        await _wait_for_stop(stop, arm_delay)
        started = loop.time()
        step = 0
        while not stop.is_set():
            send(stream_frame(render(step)))
            next_frame = started + (step + 1) / frames_per_second
            await _wait_for_stop(stop, max(0, next_frame - loop.time()))
            step = max(step + 1, floor((loop.time() - started) * frames_per_second))
    finally:
        try:
            send(stream_toggle(False))
        finally:
            await restore()


async def _wait_for_stop(stop: asyncio.Event, delay: float) -> None:
    if delay == 0:
        await asyncio.sleep(0)
        return
    try:
        async with asyncio.timeout(delay):
            await stop.wait()
    except TimeoutError:
        pass
