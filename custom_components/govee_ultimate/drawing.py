# SPDX-License-Identifier: GPL-3.0-or-later
"""H60A6 drawings ("Parmakla çizim efekti"): canvas geometry and wire encoding.

The H60A6 shows a 133-cell canvas: cells 0-11 are the 12 wedges of the outer
(background) ring; cells 12-132 are the centre panel, drawn by the Govee app as
rings of 48, 36, 24 and 12 cells around one centre cell. Geometry was read from
the app's bundled drawings (``Rainbow Circle`` paints 12 wedges that line up
exactly with these ranges, confirmed on the light). Wedge w of the outer ring
lines up with cells 4w-1..4w+2 of the 48-ring, 3w-1..3w+1 of the 36-ring,
2w-1..2w of the 24-ring and cell w of the 12-ring (indices wrap within a ring).

A drawing is uploaded with the app's graffiti upload (0xA4 frames, comm 0x58)
and then activated like a scene. The byte layout below is the one
govee-ble-local's Kaitai ``GraffitiValue`` parses; :func:`encode` is checked
against every bundled drawing in the tests.
"""

from __future__ import annotations

import base64
import struct
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

RGB = tuple[int, int, int]

OUTER_RING = tuple(range(0, 12))
PANEL_RINGS: tuple[tuple[int, ...], ...] = (
    tuple(range(12, 60)),  # outermost panel ring, 48 cells
    tuple(range(60, 96)),  # 36 cells
    tuple(range(96, 120)),  # 24 cells
    tuple(range(120, 132)),  # innermost ring, 12 cells
)
CENTRE = 132
CELL_COUNT = 133


def wedge_cells(wedge: int) -> tuple[int, ...]:
    """Panel cells under outer-ring wedge ``wedge`` (0-11), lined up with outer ring cell ``wedge``."""
    outer, ring36, ring24, inner = PANEL_RINGS
    return (
        *(outer[(4 * wedge + k) % 48] for k in range(-1, 3)),
        *(ring36[(3 * wedge + k) % 36] for k in range(-1, 2)),
        *(ring24[(2 * wedge + k) % 24] for k in range(-1, 1)),
        inner[wedge],
    )


GRAFFITI_MARKER = 0x20
CLOUD_LEAD = 0x50
LAYER_TYPE = 3
MAX_LAYERS = 8
MAX_DURATION_MS = 0xFFFF


class Motion:
    """Layer animation codes, as observed on an H60A6 (firmware 1.00.49).

    Codes 1-4 and 6 are the ones the app's own drawings use; 5 was never seen
    and is not offered.
    """

    FRAME = 1  # one frame of a frame-by-frame animation (show_type 1)
    STATIC = 2
    ROTATE = 3  # the layer turns around the centre
    ROTATE_REVERSE = 4  # the same, the other way round
    RIPPLE = 6  # the painted cells spread outwards in waves


@dataclass(frozen=True)
class Layer:
    """One layer: coloured cells plus how the layer moves."""

    cells: Mapping[int, RGB]
    motion: int = Motion.STATIC
    speed: int = 0  # 0..100
    duration_ms: int = 10000
    brightness: int = 100  # 0..100 (the app's per-layer "bg_brightness")


@dataclass(frozen=True)
class Drawing:
    layers: Sequence[Layer]
    background: RGB = (0, 0, 0)
    background_brightness: int = 100  # 1..100
    frames: bool = False  # True: layers play one after another (show_type 1)
    extra: Mapping[str, object] = field(default_factory=dict)


class DrawingError(ValueError):
    """The drawing cannot be expressed on the light."""


def _byte(value: int, name: str, low: int = 0, high: int = 255) -> int:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not low <= value <= high
    ):
        raise DrawingError(f"{name} must be an integer from {low} to {high}")
    return value


def _rgb(value: Iterable[int], name: str) -> RGB:
    parts = tuple(value)
    if len(parts) != 3:
        raise DrawingError(f"{name} must be three numbers (red, green, blue)")
    return tuple(_byte(v, name) for v in parts)  # type: ignore[return-value]


def _layer_body(layer: Layer, priority: int) -> bytes:
    groups: dict[RGB, list[int]] = {}
    for cell, colour in layer.cells.items():
        _byte(cell, "cell", 0, CELL_COUNT - 1)
        groups.setdefault(_rgb(colour, f"cell {cell} colour"), []).append(cell)
    group_bytes = b"".join(
        struct.pack("<H", len(cells)) + bytes(colour) + bytes(sorted(cells))
        for colour, cells in sorted(groups.items())
    )
    inner = struct.pack("<H", len(groups)) + group_bytes
    return (
        bytes([LAYER_TYPE])
        + struct.pack("<H", len(inner))
        + inner
        + bytes(
            [
                _byte(layer.motion, "motion", 1, 255),
                _byte(layer.speed, "speed", 0, 100),
                _byte(layer.brightness, "layer brightness", 0, 100),
                priority,
            ]
        )
        + struct.pack("<H", _byte(layer.duration_ms, "duration", 1, MAX_DURATION_MS))
        + b"\x00\x00\x00\x00"
    )


def encode(drawing: Drawing) -> bytes:
    """The graffiti value (marker 0x20 onwards) for ``drawing``."""
    if not 1 <= len(drawing.layers) <= MAX_LAYERS:
        raise DrawingError(f"a drawing needs 1 to {MAX_LAYERS} layers")
    out = bytearray([GRAFFITI_MARKER])
    out += bytes(_rgb(drawing.background, "background"))
    out.append(_byte(drawing.background_brightness, "background brightness", 1, 100))
    out.append(1 if drawing.frames else 0)
    out.append(len(drawing.layers))
    for priority, layer in enumerate(drawing.layers, start=1):
        body = _layer_body(layer, priority)
        out += struct.pack("<H", len(body)) + body
    return bytes(out)


def cloud_param(drawing: Drawing) -> str:
    """The scene ``param`` the app stores for a drawing (0x50 lead + value), base64."""
    return base64.b64encode(bytes([CLOUD_LEAD]) + encode(drawing)).decode("ascii")
