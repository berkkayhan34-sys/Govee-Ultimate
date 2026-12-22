# SPDX-License-Identifier: GPL-3.0-or-later
"""Giving an effect definition another colour and speed (Home Control's live scenes and effects page).

Home Control plays an effect "with a colour": it sends one colour and a speed
from 0 (slowest) to 1 (fastest). Every colour of the definition is turned
around the colour wheel by the same amount, so that the effect's main colour
becomes the one asked for while its other colours keep their distance from it,
squeezed in proportion when needed so that none lies more than SPREAD from it
(a green-to-blue scene turned red stays in pinks and oranges, not yellow);
saturation and lightness stay, so a pattern stays readable. A white (Kelvin)
colour has no hue to turn to, so it takes the colour of that white and the
effect's own lightness.

It can also send several colours (``rgb_colors``, up to MAX_COLOURS): they
stand for the effect's own colours as its catalogue entry lists them (its
palette), the first for the first and so on, and the effect is repainted with
them (:func:`repaint`).
"""

from __future__ import annotations

import colorsys
import copy
import math
from collections.abc import Iterable, Iterator, Sequence
from typing import Any

RGB = tuple[int, int, int]

# Speeds the effects take: DIY layers 0-100, drawing motions 0-100. The bottom of
# the scale barely moves, so Home Control's slowest step is still visible.
SLOWEST, FASTEST = 15, 100

# The most colours an effect is repainted with (Home Control's markers).
MAX_COLOURS = 5

# A colour darker than this in every channel is a background, not one of the
# effect's colours: repainting leaves it.
DARK = 24

# A colour this little saturated is a grey or a white: it has no hue to speak of.
GREY = 0.05

# How far (as a fraction of the colour wheel) a turned colour may lie from the
# colour asked for: 30 degrees.
SPREAD = 30 / 360


def _colours(definition: dict[str, Any]) -> Iterator[tuple[Any, Any]]:
    """Every colour slot of a definition, as (container, key) pairs."""
    if (
        isinstance(definition.get("background"), list)
        and len(definition["background"]) == 3
    ):
        yield definition, "background"
    for layer in definition.get("layers") or ():
        if not isinstance(layer, dict):
            continue
        colours = layer.get("colors", layer.get("colours"))
        if isinstance(colours, list):
            for index, colour in enumerate(colours):
                if isinstance(colour, list) and len(colour) == 3:
                    yield colours, index
        cells = layer.get("cells")
        if isinstance(cells, dict):
            for key, colour in cells.items():
                if isinstance(colour, list) and len(colour) == 3:
                    yield cells, key


def _hls(rgb: Any) -> tuple[float, float, float]:
    r, g, b = (max(0, min(255, int(v))) / 255 for v in rgb)
    return colorsys.rgb_to_hls(r, g, b)


def _rgb(h: float, light: float, s: float) -> RGB:
    r, g, b = (round(v * 255) for v in colorsys.hls_to_rgb(h % 1.0, light, s))
    return r, g, b


def main_hue_of(colours: Iterable[Any]) -> float | None:
    """The hue (0-1) the colours are mostly in: the saturation-weighted circular mean."""
    x = y = 0.0
    for colour in colours:
        h, light, s = _hls(colour)
        weight = s * min(light, 1 - light) * 2  # colourful and not near black or white
        x += weight * math.cos(h * 2 * math.pi)
        y += weight * math.sin(h * 2 * math.pi)
    if abs(x) < 1e-6 and abs(y) < 1e-6:
        return None
    return (math.atan2(y, x) / (2 * math.pi)) % 1.0


def main_hue(definition: dict[str, Any]) -> float | None:
    """The hue (0-1) a definition is mostly in."""
    return main_hue_of(container[key] for container, key in _colours(definition))


def turned(
    colours: Sequence[Any],
    target: RGB,
    *,
    white: bool = False,
    base: float | None = None,
) -> list[RGB]:
    """``colours`` turned to ``target`` (the rule in the module docstring), in order.

    ``base`` is the hue to turn from when it is not the colours' own main hue
    (a drawing's is that of the cells it shows, not of its colour list).
    """
    th, _tl, ts = _hls(target)
    out: list[RGB] = []
    if white:
        for colour in colours:
            _, light, _ = _hls(colour)
            out.append(_rgb(th, light, ts))
        return out
    if base is None:
        base = main_hue_of(colours)
    if base is None:  # no colour of its own: colour what is lit
        for colour in colours:
            _h, light, s = _hls(colour)
            out.append(_rgb(th, light, max(s, ts)) if light > 0.02 else tuple(colour))
        return out
    shades = [_hls(colour) for colour in colours]
    offsets = [_offset(h, base) for h, _light, _s in shades]
    widest = max(
        (abs(o) for o, (_h, _l, s) in zip(offsets, shades) if s > 0), default=0
    )
    squeeze = min(1.0, SPREAD / widest) if widest else 1.0
    for offset, (_h, light, s) in zip(offsets, shades):
        out.append(_rgb(th + offset * squeeze, light, s))
    return out


def _offset(hue: float, base: float) -> float:
    """``hue``'s distance from ``base`` round the wheel, from -0.5 to 0.5."""
    return (hue - base + 0.5) % 1.0 - 0.5


def recoloured(
    definition: dict[str, Any], target: RGB, *, white: bool = False
) -> dict[str, Any]:
    """A copy of ``definition`` turned to ``target``; ``white`` for a Kelvin colour."""
    result = copy.deepcopy(definition)
    slots = list(_colours(result))
    for (container, key), colour in zip(
        slots, turned([c[k] for c, k in slots], target, white=white), strict=True
    ):
        container[key] = list(colour)
    return result


def with_speed(definition: dict[str, Any], speed: float) -> dict[str, Any]:
    """A copy whose moving layers run at ``speed`` (0 slowest, 1 fastest)."""
    result = copy.deepcopy(definition)
    value = round(SLOWEST + max(0.0, min(1.0, speed)) * (FASTEST - SLOWEST))
    for layer in result.get("layers") or ():
        if not isinstance(layer, dict):
            continue
        if result.get("type") == "smooth" or layer.get("motion") not in (
            None,
            "static",
            "frame",
        ):
            layer["speed"] = value
    return result


def own_palette(definition: dict[str, Any]) -> list[RGB]:
    """A definition's own colours as its catalogue entry lists them: in order,
    without repeats, near-black left out (a dark background is not part of the
    picture), at most MAX_COLOURS."""
    slots = list(_colours(definition))
    # The layers' colours come first and the background last, as the picture shows them.
    slots.sort(key=lambda slot: slot[1] == "background")
    out: list[RGB] = []
    for container, key in slots:
        colour = tuple(int(v) for v in container[key])
        if max(colour) > 40 and colour not in out:
            out.append(colour)  # type: ignore[arg-type]
    return out[:MAX_COLOURS]


def repaint(
    colours: Sequence[Any], palette: Sequence[RGB], targets: Sequence[RGB]
) -> list[RGB]:
    """``colours`` with the effect's own ``palette`` swapped for ``targets``, in order.

    Own colour i becomes target i. With fewer targets than own colours they
    are used in turn (own colour i takes target i % n); with more, the extra
    ones share an own colour's places with it: the places of own colour i take
    targets i, i + k, i + 2k ... one after another (k own colours). A colour
    that is not in the palette (a shade between them, or one past the first
    MAX_COLOURS) moves with the own colour nearest to it: by the same turn of
    hue, its saturation and lightness in proportion. A near-black one stays.
    """
    own = [tuple(int(v) for v in c) for c in palette]
    if not own or not targets:
        return [tuple(int(v) for v in c) for c in colours]  # type: ignore[misc]
    k, n = len(own), len(targets)
    turns = [
        [tuple(targets[m]) for m in range(i, n, k)] or [tuple(targets[i % n])]
        for i in range(k)
    ]
    used = [0] * k
    out: list[RGB] = []
    for colour in colours:
        rgb = tuple(int(v) for v in colour)
        exact = rgb in own
        if not exact and max(rgb) < DARK:
            out.append(rgb)  # type: ignore[arg-type]
            continue
        i = (
            own.index(rgb)
            if exact
            else min(
                range(k), key=lambda j: sum((a - b) ** 2 for a, b in zip(rgb, own[j]))
            )
        )
        target = turns[i][used[i] % len(turns[i])]
        used[i] += 1
        out.append(target if exact else _moved(rgb, own[i], target))  # type: ignore[arg-type]
    return out


def _moved(colour: RGB, source: RGB, target: RGB) -> RGB:
    """``colour`` changed as ``source`` changes to ``target``."""
    if source == target:
        return colour
    h, light, s = _hls(colour)
    sh, sl, ss = _hls(source)
    th, tl, ts = _hls(target)
    light = min(1.0, light * tl / sl) if sl else tl
    if ss < GREY:  # a grey or a white has no hue to turn from
        return _rgb(th if ts >= GREY else h, light, max(s, ts))
    return _rgb(h + th - sh, light, min(1.0, s * ts / ss))


def repainted(definition: dict[str, Any], targets: Sequence[RGB]) -> dict[str, Any]:
    """A copy of ``definition`` repainted with ``targets`` for its own colours (:func:`repaint`)."""
    result = copy.deepcopy(definition)
    slots = list(_colours(result))
    new = repaint([c[k] for c, k in slots], own_palette(definition), targets)
    for (container, key), colour in zip(slots, new, strict=True):
        container[key] = list(colour)
    return result
