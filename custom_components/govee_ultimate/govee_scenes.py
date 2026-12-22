# SPDX-License-Identifier: GPL-3.0-or-later
"""Govee's own H60A6 scenes: what they look like, and played in another colour or speed.

All 85 scenes are bundled with govee-ble-local and start over Bluetooth with no
cloud. 74 of them carry their content as an upload (``Scene.param``): a DIY
value (``sceneType`` 5, smooth sub-effects) or a drawing (graffiti), both
parsed and written back by the library's Kaitai ``GoveeUpload`` structures
(read-write, and every bundled scene round-trips byte for byte, see
tests/test_govee_scenes.py). Recolouring rewrites only the colour fields and a
new speed only the ``speed`` fields, so the lengths never change. The other 11
are firmware scenes (no param): they start by code only and cannot be changed.

Tied to govee-ble-local 1.10.0 (pinned in manifest.json): ``_generated`` is
the library's own generated parser, not a public API.
"""

from __future__ import annotations

import base64
import io
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from govee_ble_local import Scene
from govee_ble_local._generated.govee_upload import GoveeUpload
from kaitaistruct import KaitaiStream

from .drawing import CENTRE, CLOUD_LEAD, OUTER_RING, wedge_cells
from .recolour import DARK, FASTEST, RGB, SLOWEST, main_hue_of, repaint, turned

DIY, DRAWING, FIRMWARE = "diy", "drawing", "firmware"
_KINDS = (
    (DIY, GoveeUpload.UploadKind.h60a6_diy),
    (DRAWING, GoveeUpload.UploadKind.h60a6_graffiti),
)


class SceneVariantError(ValueError):
    """A scene cannot be played the way that was asked."""


@dataclass(frozen=True)
class Parsed:
    """A scene's upload as the library's structure, and which kind it is."""

    kind: str
    upload: Any
    size: int


def _read(kind: Any, form: Any, raw: bytes) -> Any | None:
    try:
        upload = GoveeUpload(kind, form, KaitaiStream(io.BytesIO(raw)))
        upload._read()
    except Exception:  # noqa: BLE001 - Kaitai raises many types for bytes it does not take
        return None
    return upload


def parse(scene: Scene) -> Parsed | None:
    """The scene's upload, or None for a firmware scene; raise for one that does not parse."""
    if not scene.param:
        return None
    raw = base64.b64decode(scene.param)
    lead = _read(GoveeUpload.UploadKind.h60a6_diy, GoveeUpload.UploadForm.cloud, raw)
    if lead is None or raw[0] != CLOUD_LEAD:
        raise SceneVariantError(f"{scene.name!r} is not an upload this light takes")
    value = bytes(lead.value)
    for kind, structure in _KINDS:
        if (upload := _read(structure, GoveeUpload.UploadForm.wire, value)) is not None:
            return Parsed(kind, upload, len(value))
    raise SceneVariantError(f"{scene.name!r} has an upload of an unknown form")


def walk(node: Any, seen: set[int]) -> Iterator[Any]:
    """Every structure below ``node`` (a parsed upload), depth first."""
    if id(node) in seen:
        return
    seen.add(id(node))
    if isinstance(node, list):
        for item in node:
            yield from walk(item, seen)
        return
    if not hasattr(node, "__dict__"):
        return
    yield node
    for key, value in vars(node).items():
        if not key.startswith("_") and not isinstance(value, (int, float, str, bytes)):
            yield from walk(value, seen)


def _colour_slots(parsed: Parsed) -> list[Any]:
    """The structures that hold one colour (``r``, ``g``, ``b``)."""
    return [
        node
        for node in walk(parsed.upload, set())
        if all(isinstance(getattr(node, c, None), int) for c in "rgb")
    ]


def _speed_slots(parsed: Parsed) -> list[Any]:
    """The layers that move: a ``speed`` above 0 (0 is a still drawing layer)."""
    return [
        node
        for node in walk(parsed.upload, set())
        if isinstance(getattr(node, "speed", None), int) and node.speed > 0
    ]


def _encode(parsed: Parsed) -> str:
    # Kaitai writes a structure only after its _check() has passed since its last change.
    for node in walk(parsed.upload, set()):
        node._check()
    buffer = io.BytesIO(bytearray(parsed.size))
    parsed.upload._write(KaitaiStream(buffer))
    return base64.b64encode(bytes([CLOUD_LEAD]) + buffer.getvalue()).decode("ascii")


def base_speed(parsed: Parsed) -> int | None:
    """The speed of the scene's fastest moving layer, or None when nothing moves."""
    speeds = [node.speed for node in _speed_slots(parsed)]
    return max(speeds) if speeds else None


def _drawn_cells(parsed: Parsed) -> list[RGB] | None:
    """Every cell of a drawing as it starts (None for a DIY value).

    With ``show_type`` 0 the layers show together and a lower ``priority``
    number is drawn over a higher one (Dandelion's moving dots over its still
    rings); with 1 they play one after another, so it starts on the first.
    Cells no layer paints show the background.
    """
    if parsed.kind != DRAWING:
        return None
    value = parsed.upload.value
    layers = list(value.layers)
    if value.show_type == 0:
        layers.sort(key=lambda layer: layer.body.priority, reverse=True)
    else:
        layers = layers[:1]
    cells: dict[int, RGB] = {}
    for layer in layers:
        for group in layer.body.groups:
            for pixel in group.pixels:
                cells[pixel] = (group.color.r, group.color.g, group.color.b)
    background = (value.background.r, value.background.g, value.background.b)
    return [cells.get(i, background) for i in range(CENTRE + 1)]


def _base_hue(parsed: Parsed) -> float | None:
    """The scene's main hue: of what a drawing shows, else of its colours."""
    shown = _drawn_cells(parsed)
    if shown is None:
        shown = [(s.r, s.g, s.b) for s in _colour_slots(parsed)]
    return main_hue_of(shown)


def varied_param(
    scene: Scene,
    colour: tuple[RGB, bool] | None,
    speed: float | None,
    colours: list[RGB] | None = None,
) -> str:
    """The scene's upload in ``colour`` ((rgb, is_white) or None), or repainted
    with ``colours`` for its own (its look's palette, see recolour.repaint), at
    ``speed`` (0-1 or None)."""
    parsed = parse(scene)
    if parsed is None:
        raise SceneVariantError(
            f"{scene.name!r} is built into the light's firmware: it plays only as it is"
        )
    if colours:
        slots = _colour_slots(parsed)
        new = repaint([(s.r, s.g, s.b) for s in slots], _palette(parsed), colours)
        for slot, (r, g, b) in zip(slots, new, strict=True):
            slot.r, slot.g, slot.b = r, g, b
    elif colour is not None:
        slots = _colour_slots(parsed)
        new = turned(
            [(s.r, s.g, s.b) for s in slots],
            colour[0],
            white=colour[1],
            base=_base_hue(parsed),
        )
        for slot, (r, g, b) in zip(slots, new, strict=True):
            slot.r, slot.g, slot.b = r, g, b
    if speed is not None:
        moving = _speed_slots(parsed)
        if not moving:
            raise SceneVariantError(f"{scene.name!r} does not move: it has no speed")
        target = SLOWEST + max(0.0, min(1.0, speed)) * (FASTEST - SLOWEST)
        # Every moving layer keeps its speed relative to the fastest one.
        factor = target / max(node.speed for node in moving)
        for node in moving:
            node.speed = max(1, min(100, round(node.speed * factor)))
    return _encode(parsed)


@dataclass(frozen=True)
class Look:
    """What a scene looks like, for Home Control's catalogue."""

    kind: str
    palette: tuple[
        RGB, ...
    ]  # most shown first (a drawing: by cells), near-black left out
    hue: float | None  # 0-1, None when it has no colour
    speed: int | None  # the fastest layer's speed, None when nothing moves
    outer: tuple[RGB, ...] | None  # the 12 outer ring cells (drawings only)
    wedges: tuple[RGB, ...] | None  # the 12 panel wedges, by majority (drawings only)
    # (outer, wedges and centre: the drawing as it starts, see _drawn_cells)
    centre: RGB | None


def _dark(rgb: RGB) -> bool:
    return max(rgb) < DARK


def _palette(parsed: Parsed) -> tuple[RGB, ...]:
    """The scene's own colours, most shown first (a drawing: by cells), near-black left out."""
    shown = _drawn_cells(parsed)
    counted = Counter(
        c
        for c in (shown or [(s.r, s.g, s.b) for s in _colour_slots(parsed)])
        if not _dark(c)
    )
    return tuple(c for c, _ in counted.most_common(5))


def look(scene: Scene) -> Look | None:
    """How ``scene`` looks, or None for a firmware scene."""
    parsed = parse(scene)
    if parsed is None:
        return None
    shown = _drawn_cells(parsed)
    outer = wedges = centre = None
    if shown is not None:

        def majority(indices: Any) -> RGB:
            return Counter(shown[i] for i in indices).most_common(1)[0][0]

        outer = tuple(shown[i] for i in OUTER_RING)
        wedges = tuple(majority(wedge_cells(w)) for w in range(12))
        centre = shown[CENTRE]
    return Look(
        kind=parsed.kind,
        palette=_palette(parsed),
        hue=_base_hue(parsed),
        speed=base_speed(parsed),
        outer=outer,
        wedges=wedges,
        centre=centre,
    )
