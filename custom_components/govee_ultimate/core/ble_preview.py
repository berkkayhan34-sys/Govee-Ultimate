# SPDX-License-Identifier: GPL-3.0-or-later
"""Render and pace an H60A6 Bluetooth ring preview."""

import asyncio
from collections.abc import Awaitable, Callable

from .ble_protocol import RING_MASK, segment_color
from .effects import RING_SEGMENTS, RingEffect, moving_point
from .lan_protocol import RGB

BLACK = (0, 0, 0)


def ring_packets(colors: tuple[RGB, ...], *, mask: int = RING_MASK) -> list[bytes]:
    """Group the selected ring segments into one write per distinct color."""
    if len(colors) != RING_SEGMENTS:
        raise ValueError("Expected the H60A6's complete ring map")
    if type(mask) is not int or mask & ~RING_MASK:
        raise ValueError("Expected a mask containing only H60A6 ring segments")
    masks: dict[RGB, int] = {}
    for index, color in enumerate(colors):
        bit = 1 << index
        if mask & bit:
            masks[color] = masks.get(color, 0) | bit
    return [segment_color(bits, color) for color, bits in masks.items()]


async def play_ring(
    write: Callable[[list[bytes]], Awaitable[None]],
    stop: asyncio.Event,
    frames_per_second: int,
    delay: float,
    effect: RingEffect,
) -> int:
    """Move a point on the ring while leaving the center and power untouched."""
    loop = asyncio.get_running_loop()
    if await _stopped(stop, delay):
        return 0
    started = loop.time()
    previous = (BLACK,) * RING_SEGMENTS
    count = 0
    step = 0
    while not stop.is_set():
        colors = moving_point(
            step,
            effect.palette,
            clockwise=effect.clockwise,
            background=BLACK,
            center=BLACK,
        )[:-1]
        packets = [] if count else [segment_color(RING_MASK, BLACK)]
        packets.extend(
            segment_color(1 << index, color)
            for index, color in enumerate(colors)
            if color != previous[index]
        )
        await write(packets)
        previous = colors
        count += 1
        next_frame = started + (step + 1) / frames_per_second
        if await _stopped(stop, max(0, next_frame - loop.time())):
            break
        step = max(step + 1, int((loop.time() - started) * frames_per_second))
    return count


async def _stopped(stop: asyncio.Event, delay: float) -> bool:
    if delay <= 0:
        await asyncio.sleep(0)
        return stop.is_set()
    try:
        async with asyncio.timeout(delay):
            await stop.wait()
    except TimeoutError:
        return stop.is_set()
    return True
