# SPDX-License-Identifier: GPL-3.0-or-later
"""Render a moving point into the H60A6 ring and independent center."""

import json
from dataclasses import dataclass

from .lan_protocol import RGB

RING_SEGMENTS = 12


@dataclass(frozen=True, slots=True)
class RingEffect:
    """Validated movement parameters for the H60A6 preset."""

    palette: tuple[RGB, ...]
    frames_per_second: int
    clockwise: bool


def parse_ring_effect(data: bytes) -> RingEffect:
    """Load the bounded v1 moving-point definition."""
    if len(data) > 1024:
        raise ValueError("Effect preset is too large")
    try:
        value = json.loads(data)
    except ValueError, RecursionError:
        raise ValueError("Invalid effect JSON") from None
    fields = {"version", "pattern", "palette", "frames_per_second", "clockwise"}
    if (
        not isinstance(value, dict)
        or value.keys() != fields
        or type(value["version"]) is not int
        or value["version"] != 1
        or value["pattern"] != "moving_point"
    ):
        raise ValueError("Unsupported effect format")
    palette = value["palette"]
    rate = value["frames_per_second"]
    clockwise = value["clockwise"]
    if (
        not isinstance(palette, list)
        or not 1 <= len(palette) <= 5
        or any(
            not isinstance(color, list)
            or len(color) != 3
            or any(
                type(channel) is not int or not 0 <= channel <= 255 for channel in color
            )
            for color in palette
        )
        or type(rate) is not int
        or not 1 <= rate <= 12
        or type(clockwise) is not bool
    ):
        raise ValueError("Invalid ring effect parameters")
    return RingEffect(tuple((r, g, b) for r, g, b in palette), rate, clockwise)


def moving_point(
    step: int,
    palette: tuple[RGB, ...],
    *,
    clockwise: bool,
    background: RGB,
    center: RGB,
) -> tuple[RGB, ...]:
    """Render one logical step. The input step comes from elapsed playback time."""
    if type(step) is not int or step < 0 or not palette:
        raise ValueError("Invalid moving point step or palette")
    revolution, position = divmod(step, RING_SEGMENTS)
    if not clockwise:
        position = -position % RING_SEGMENTS
    ring = [background] * RING_SEGMENTS
    ring[position] = palette[revolution % len(palette)]
    return (*ring, center)
