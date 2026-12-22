# SPDX-License-Identifier: GPL-3.0-or-later
"""H60A6 DIY effects: palettes the light's firmware animates itself.

Unlike drawings (cells moved one step at a time), DIY effects are rendered by
the firmware with smooth in-between shades, which is why the app's DIY scenes
look fluid. The byte layout is govee-ble-local's Kaitai ``DiyValue``; fields
the Govee app always sends with fixed values are kept at those values, and
:func:`encode` is checked against every bundled DIY scene in the tests.
"""

from __future__ import annotations

import struct
from collections.abc import Sequence
from dataclasses import dataclass

from .drawing import RGB, DrawingError

FLOW = 1  # "LiuDong": a palette flowing across the light
LINE = 2  # moving bands
ROTATE = 4  # "XuanZhuan": a radar-like wedge sweeping round, a new colour per lap
TWINKLE = 5  # random dots breathing in and out
TWINKLE_GROUPED = 7
FADE = 8  # the centre dot and rings take turns, cross-fading between the colours
BREATHE = 9  # "HuXi": the whole light breathes, a new colour each breath
# Not offered yet: 3 "KuoSan" (spread), 6 "SuiJiLiuXing" (meteor) and 10
# "ShanShuo" (blink). With the field values tried so far (2026-12-17) spread and
# blink showed nothing and meteor did not show its palette; their untraced
# fields still need working out on the light.

MAX_LAYERS = 4
MIN_COLOURS = 1
MAX_COLOURS = 8


@dataclass(frozen=True)
class DiyLayer:
    effect: int
    fields: bytes  # the effect's fields before its palette, in wire order
    palette: Sequence[RGB]


@dataclass(frozen=True)
class DiyEffect:
    layers: Sequence[DiyLayer]
    background: Sequence[RGB] = ((0, 0, 0),)
    background_brightness: int = 50  # 0..100


def _u8(value: int, name: str, low: int = 0, high: int = 255) -> int:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not low <= value <= high
    ):
        raise DrawingError(f"{name} must be an integer from {low} to {high}")
    return value


def _palette(colours: Sequence[RGB], name: str) -> bytes:
    if not MIN_COLOURS <= len(colours) <= MAX_COLOURS:
        raise DrawingError(f"{name} needs {MIN_COLOURS} to {MAX_COLOURS} colours")
    out = bytearray([len(colours)])
    for colour in colours:
        parts = tuple(colour)
        if len(parts) != 3:
            raise DrawingError(f"{name}: every colour must be [r, g, b]")
        out += bytes(_u8(v, name) for v in parts)
    return bytes(out)


def flow(
    palette: Sequence[RGB],
    *,
    speed: int,
    direction: int,
    area: tuple[int, int] = (50, 0),
    spread: tuple[int, int] = (50, 50),
    brightness: int = 100,
    variant: int = 1,
) -> DiyLayer:
    """A flowing palette. ``area`` and ``spread`` are copied from the app's scenes."""
    return DiyLayer(
        FLOW,
        bytes(
            [
                _u8(speed, "speed", 0, 100),
                _u8(area[0], "area"),
                _u8(area[1], "area"),
                _u8(spread[0], "spread"),
                _u8(spread[1], "spread"),
                _u8(direction, "direction", 1, 4),
                0,
                0,
                0,
                0,
                _u8(brightness, "brightness", 0, 100),
                100,
                _u8(variant, "variant", 1, 10),
                1,
            ]
        ),
        palette,
    )


def twinkle(
    palette: Sequence[RGB], *, speed: int, count: int, grouped: bool = False
) -> DiyLayer:
    """Random dots fading in and out."""
    return DiyLayer(
        TWINKLE_GROUPED if grouped else TWINKLE,
        bytes(
            [
                _u8(speed, "speed", 0, 100),
                _u8(count, "count", 1, 30),
                12 if grouped else 1,
            ]
        ),
        palette,
    )


def line(
    palette: Sequence[RGB],
    *,
    speed: int,
    direction: int,
    stops: Sequence[int],
    colourful: bool = True,
    reverse: bool = False,
) -> DiyLayer:
    """Bands of colour moving along the light; ``stops`` are positions 0..100."""
    if not 1 <= len(stops) <= 10:
        raise DrawingError("a line needs 1 to 10 stops")
    return DiyLayer(
        LINE,
        bytes(
            [
                _u8(speed, "speed", 0, 100),
                _u8(direction, "direction", 1, 20),
                1,
                len(stops),
                *(_u8(s, "stop", 0, 100) for s in stops),
                100,
                100,
                1,
                1 if colourful else 0,
                1 if reverse else 0,
            ]
        ),
        palette,
    )


def encode(effect: DiyEffect) -> bytes:
    """The DIY value (length-prefixed body) for ``effect``."""
    if not 1 <= len(effect.layers) <= MAX_LAYERS:
        raise DrawingError(f"a smooth effect needs 1 to {MAX_LAYERS} layers")
    if not 1 <= len(effect.background) <= MAX_COLOURS:
        raise DrawingError("a smooth effect needs 1 to 8 background colours")
    body = bytearray([len(effect.layers), len(effect.background)])
    for colour in effect.background:
        body += _palette([colour], "background")[1:]
    body.append(_u8(effect.background_brightness, "background brightness", 0, 100))
    for number, layer in enumerate(effect.layers, start=1):
        sub = (
            bytes([layer.effect])
            + layer.fields
            + _palette(layer.palette, f"layer {number} colours")
        )
        body += struct.pack("<H", len(sub)) + sub
    return struct.pack("<H", len(body)) + bytes(body)


def rotate(
    palette: Sequence[RGB],
    *,
    speed: int,
    direction: int = 1,
    angle: int = 360,
    extra: int = 0,
) -> DiyLayer:
    """A wedge ``angle`` degrees wide sweeping round; 360 just changes the whole colour."""
    return DiyLayer(
        ROTATE,
        bytes([_u8(speed, "speed", 0, 100), _u8(direction, "direction", 0, 20)])
        + struct.pack("<H", _u16(angle, "angle"))
        + bytes([_u8(extra, "extra")]),
        palette,
    )


def pulse(palette: Sequence[RGB], *, kind: int, speed: int, extra: int = 0) -> DiyLayer:
    """The light fading or breathing through its colours."""
    if kind not in (FADE, BREATHE):
        raise DrawingError("pulse kind must be fade or breathe")
    return DiyLayer(
        kind, bytes([_u8(speed, "speed", 0, 100), _u8(extra, "extra")]), palette
    )


def _u16(value: int, name: str) -> int:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not 0 <= value <= 0xFFFF
    ):
        raise DrawingError(f"{name} must be an integer from 0 to 65535")
    return value
