# SPDX-License-Identifier: GPL-3.0-or-later
"""Built-in smooth H60A6 effects.

Each preset is an ordinary ``type: smooth`` effect definition (see
:mod:`.effects`), so it is validated and uploaded exactly like a user's own
effect, and a user can copy one with ``list_effects`` and change it.

The light renders these DIY effects itself, as smoothly as its factory scenes.
Every preset copies the layout of a factory DIY effect that was checked on the
light, changing only the colours, speed and direction:

* Flowing colour bands show the background colour between them. Two flow
  layers with different areas cover each other's gaps, as in the factory
  ``Rainbow`` (areas 196 and 136, spread 60) and ``Stream`` (areas 50 and 100,
  spread 50). The background colour also lights the outer ring.
* Twinkles follow the factory ``Firefly`` over a dim background.
* ``rotate`` sweeps a wedge ``angle`` degrees wide round the light like a
  radar, a new palette colour each lap; ``breathe`` breathes the whole light;
  ``fade`` cross-fades the centre dot and the rings between the colours.

Pictures are drawings: a still picture uses ``static`` layers, and a moving
one ``rotate`` at speed 100, which the light steps about 45 times a second.
"""

from __future__ import annotations

import copy
from typing import Any

# Effect ids as the light lists them: Home Control plays an effect with a colour
# only when its id is lower case letters, digits and "_" (its declaration
# schema), so the presets use ids and carry their labels separately.
PREFIX = "ultimate_"

Colours = list[list[int]]


def _flow(
    colours: Colours, *, speed: int, direction: int, area: int, spread: int
) -> dict[str, Any]:
    return {
        "style": "flow",
        "colors": colours,
        "speed": speed,
        "direction": direction,
        "area": [area, 0],
        "spread": [spread, spread],
    }


def rainbow_layout(
    first: Colours,
    second: Colours,
    background: list[int],
    *,
    speed: int = 85,
    direction: int = 4,
    brightness: int = 60,
) -> dict[str, Any]:
    """Two wide bands, the layout of the factory ``Rainbow``."""
    return {
        "type": "smooth",
        "background": background,
        "background_brightness": brightness,
        "layers": [
            _flow(first, speed=speed, direction=direction, area=196, spread=60),
            _flow(second, speed=speed, direction=direction, area=136, spread=60),
        ],
    }


def stream_layout(
    first: Colours,
    second: Colours,
    background: list[int],
    *,
    speed: int = 100,
    direction: int = 3,
    brightness: int = 100,
) -> dict[str, Any]:
    """Two narrower bands, the layout of the factory ``Stream``."""
    return {
        "type": "smooth",
        "background": background,
        "background_brightness": brightness,
        "layers": [
            _flow(first, speed=speed, direction=direction, area=50, spread=50),
            _flow(second, speed=speed, direction=direction, area=100, spread=50),
        ],
    }


def twinkle_layout(
    first: Colours, second: Colours, background: list[int], *, brightness: int = 12
) -> dict[str, Any]:
    """Two twinkling layers over a dim background, the layout of the factory ``Firefly``."""
    return {
        "type": "smooth",
        "background": background,
        "background_brightness": brightness,
        "layers": [
            {"style": "twinkle", "colors": first, "speed": 90, "count": 3},
            {"style": "twinkle", "colors": second, "speed": 73, "count": 3},
        ],
    }


def single(
    layer: dict[str, Any], background: list[int], brightness: int
) -> dict[str, Any]:
    return {
        "type": "smooth",
        "background": background,
        "background_brightness": brightness,
        "layers": [layer],
    }


# The light shows warm colours yellower than a screen does (checked 2026-12-17:
# 255,240,180 looked pure white and 255,40,0 orange), so green is kept low.
SUN_CELLS = {
    "panel": [255, 25, 0],
    "ring3": [255, 50, 0],
    "ring2": [255, 85, 0],
    "ring1": [255, 130, 0],
    "centre": [255, 180, 40],
    "outer": [255, 8, 0],
}


def flower_cells() -> dict[str, list[int]]:
    # Mixed or dim channels look pale on the light ((0, 120, 20) read as
    # turquoise, (70, 255, 0) as washed out); keep one channel at 0.
    cells: dict[str, list[int]] = {"panel": [0, 255, 0], "outer": [0, 255, 0]}
    for wedge in range(0, 12, 2):  # six petals
        cells[f"wedge{wedge}"] = [255, 0, 40]
    cells["ring1"] = [255, 90, 0]
    cells["centre"] = [255, 90, 0]
    return cells


def orbit() -> dict[str, Any]:
    """Two bright dots circling in opposite directions over deep blue."""
    return {
        "type": "drawing",
        "background": [0, 0, 0],
        "layers": [
            {
                # Pure white looked cool and dim on a small dot: warm white, 3 cells
                # (a dimmer tail cell read as a second, orange colour).
                "cells": {"12-14": [255, 200, 140]},
                "motion": "rotate",
                "speed": 100,
            },
            {
                "cells": {"96-97": [255, 0, 110], "98": [160, 0, 60]},
                "motion": "rotate_reverse",
                "speed": 100,
            },
            {
                "cells": {
                    "60-95": [0, 0, 40],
                    "120-132": [0, 0, 60],
                    "outer": [0, 0, 90],
                },
                "motion": "static",
            },
        ],
    }


PRESETS: dict[str, dict[str, Any]] = {
    f"{PREFIX}neon": rainbow_layout(
        [[255, 0, 0], [255, 80, 0], [255, 0, 120]],
        [[0, 0, 255], [0, 180, 255], [139, 0, 255]],
        [139, 0, 255],
    ),
    f"{PREFIX}sunset": rainbow_layout(
        [[255, 60, 0], [255, 140, 0], [255, 0, 60]],
        [[255, 0, 120], [180, 0, 255], [255, 100, 0]],
        [255, 40, 0],
        speed=60,
    ),
    f"{PREFIX}full_spectrum": rainbow_layout(
        [[255, 0, 0], [255, 255, 0], [0, 255, 0]],
        [[0, 255, 255], [0, 0, 255], [255, 0, 255]],
        [255, 0, 255],
        direction=3,
    ),
    f"{PREFIX}ocean": stream_layout(
        [[0, 60, 255], [0, 160, 255], [0, 255, 220]],
        [[0, 20, 180], [0, 200, 255], [60, 120, 255]],
        [0, 40, 200],
        speed=70,
        brightness=60,
    ),
    f"{PREFIX}aurora": stream_layout(
        [[0, 255, 120], [0, 255, 200], [120, 0, 255]],
        [[0, 200, 80], [60, 255, 160], [180, 0, 255]],
        [0, 180, 120],
        speed=60,
        brightness=40,
    ),
    f"{PREFIX}fire": stream_layout(
        [[255, 20, 0], [255, 90, 0], [255, 160, 0]],
        [[255, 0, 0], [255, 120, 0], [255, 60, 0]],
        [255, 30, 0],
        brightness=40,
    ),
    f"{PREFIX}radar": single(
        {
            "style": "rotate",
            "colors": [[0, 255, 90], [0, 200, 255]],
            "speed": 70,
            "angle": 90,
        },
        [0, 0, 0],
        0,
    ),
    f"{PREFIX}breathing": single(
        {
            "style": "breathe",
            "colors": [[255, 90, 0], [255, 0, 90], [140, 0, 255]],
            "speed": 50,
        },
        [0, 0, 0],
        0,
    ),
    f"{PREFIX}rings": single(
        # Fade blends its colours as it goes (red and green read as orange).
        # At speed 30 it looked still on the light (2026-12-18); 90 moves smoothly.
        {"style": "fade", "colors": [[255, 0, 0], [0, 0, 255]], "speed": 90},
        [0, 0, 0],
        0,
    ),
    f"{PREFIX}sun": {
        "type": "drawing",
        "layers": [{"cells": SUN_CELLS, "motion": "static"}],
    },
    f"{PREFIX}flower": {
        "type": "drawing",
        "layers": [{"cells": flower_cells(), "motion": "static"}],
    },
    f"{PREFIX}spinning_flower": {
        "type": "drawing",
        "layers": [{"cells": flower_cells(), "motion": "rotate", "speed": 100}],
    },
    f"{PREFIX}orbit": orbit(),
    f"{PREFIX}starfield": twinkle_layout(
        [[255, 255, 255], [180, 200, 255], [255, 230, 180]],
        [[120, 160, 255], [255, 255, 255], [200, 180, 255]],
        [0, 10, 80],
    ),
}


def preset_definitions() -> dict[str, dict[str, Any]]:
    return copy.deepcopy(PRESETS)


# Label (English, Turkish) and group of each preset: Home Control's catalogue, the
# light's translated effect names and the Govee pages show these.
SMOOTH, PICTURE = "smooth", "pictures"
LABELS: dict[str, tuple[str, str, str]] = {
    f"{PREFIX}neon": ("Neon", "Neon", SMOOTH),
    f"{PREFIX}sunset": ("Sunset", "Gün batımı", SMOOTH),
    f"{PREFIX}full_spectrum": ("Full spectrum", "Tüm renkler", SMOOTH),
    f"{PREFIX}ocean": ("Ocean", "Okyanus", SMOOTH),
    f"{PREFIX}aurora": ("Aurora", "Kutup ışıkları", SMOOTH),
    f"{PREFIX}fire": ("Fire", "Ateş", SMOOTH),
    f"{PREFIX}radar": ("Radar", "Radar", SMOOTH),
    f"{PREFIX}breathing": ("Breathing", "Nefes", SMOOTH),
    f"{PREFIX}rings": ("Rings", "Halkalar", SMOOTH),
    f"{PREFIX}starfield": ("Starfield", "Yıldızlar", SMOOTH),
    f"{PREFIX}sun": ("Sun", "Güneş", PICTURE),
    f"{PREFIX}flower": ("Flower", "Çiçek", PICTURE),
    f"{PREFIX}spinning_flower": ("Spinning flower", "Dönen çiçek", PICTURE),
    f"{PREFIX}orbit": ("Orbit", "Yörünge", PICTURE),
}
