# SPDX-License-Identifier: GPL-3.0-or-later
"""Render a moving point into the H60A6 ring and independent center."""

from .lan_protocol import RGB

RING_SEGMENTS = 12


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
