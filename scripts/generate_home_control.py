# SPDX-License-Identifier: GPL-3.0-or-later
"""Write home_control.json, the declaration Home Control reads, from the presets
and Govee's own scenes.

Home Control (docs/plugin-api.md, schema 1) learns from it which lights are
Govee Ultimate's, which effects take a colour and a speed in live scenes (the
presets), the two services that play them, the script of the Govee pages and
the effects' catalogue: labels, groups, a picture, their own colours and a speed.
Govee's scenes are described from their own data (govee_scenes.look): their
colours, their speed and, for a drawing, a picture of the ring as it starts.

Needs govee-ble-local (the version manifest.json pins) installed:

    python scripts/generate_home_control.py          # write
    python scripts/generate_home_control.py --check  # fail if it is stale
"""

import argparse
import colorsys
import importlib
import json
import math
import sys
import types
from pathlib import Path

from govee_ble_local.scenes import load_scenes

INTEGRATION = (
    Path(__file__).resolve().parents[1] / "custom_components" / "govee_ultimate"
)
TARGET = INTEGRATION / "home_control.json"


def _module(name: str):
    """A module of the integration, without its __init__ (which needs Home Assistant)."""
    if "govee_ultimate" not in sys.modules:
        package = types.ModuleType("govee_ultimate")
        package.__path__ = [str(INTEGRATION)]
        sys.modules["govee_ultimate"] = package
    return importlib.import_module(f"govee_ultimate.{name}")


def _hue(colour: list[int]) -> int:
    h, _l, _s = colorsys.rgb_to_hls(*(v / 255 for v in colour))
    return round(h * 360) % 360


# Govee's scene categories, in the Govee app's order, as catalogue groups.
CATEGORIES = {
    "Natural": "natural",
    "Festival": "festival",
    "Soothing": "soothing",
    "Life": "life",
    "Zootopia 2": "zootopia",
    "Disney's Moana": "moana",
}
# The 11 firmware scenes carry no data to read: their colours are taken from how
# they look on the light. Color Split, Garden, Peaceful and Radiance were watched
# on 2026-12-17, the other seven on 2026-12-18. Each is the centre panel's
# colours and, where it differs, the ring's: Clear lake's centre flows like
# Ocean, Ribbon's rainbow circles the ring, and Sunset B's centre runs from
# orange in the middle to yellow; the shades are as described, not measured.
FIRMWARE_PALETTES = {
    "Blue Sky & White Clouds": (["#4aa8ff", "#ffffff", "#1f5fbf"], None),
    "Clear lake": (["#c9c27a", "#8fb07a", "#7f95b0"], ["#ffffff"]),
    "Color Split": (["#ff0000", "#8c00ff", "#ffd000"], None),
    "Garden": (["#ff4fa0", "#ffffff", "#3c6cff"], None),
    "Illumination": (["#ffffff"], None),
    "Peaceful": (["#1f4fff"], None),
    "Radiance": (["#ffffff"], None),
    "Relax": (["#ffffff"], ["#7a2cff", "#c27aff"]),
    "Ribbon": (
        ["#ffffff"],
        ["#ff0000", "#ff8c00", "#ffe600", "#00d23c", "#0064ff", "#8c00ff"],
    ),
    "Sunset B": (["#ff7a1e", "#ffc83c"], ["#ffd9a0"]),
    "White Light": (["#ffa957"], None),
}


def _hex(rgb) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _point(r: float, degrees: float) -> str:
    # Wedge 0 at the top, clockwise, as the ring page draws the light.
    a = math.radians(degrees)
    return f"{50 + r * math.sin(a):.1f} {50 - r * math.cos(a):.1f}"


def _sector(r0: float, r1: float, index: int, colour) -> str:
    a0, a1 = index * 30 - 15, index * 30 + 15
    return (
        f"<path d='M{_point(r0, a0)}L{_point(r1, a0)}A{r1} {r1} 0 0 1 {_point(r1, a1)}"
        f"L{_point(r0, a1)}A{r0} {r0} 0 0 0 {_point(r0, a0)}Z' fill='{_hex(colour)}'/>"
    )


def _ring_art(outer, wedges, centre) -> str:
    """The light from below: the outer ring, the panel's 12 wedges and the centre."""
    parts = [
        "<svg viewBox='0 0 100 100' preserveAspectRatio='xMidYMid slice'>",
        "<rect width='100' height='100' fill='#0b0b0f'/>",
    ]
    parts += [_sector(9, 41, i, c) for i, c in enumerate(wedges)]
    parts += [_sector(44, 49, i, c) for i, c in enumerate(outer)]
    parts.append(f"<circle cx='50' cy='50' r='8' fill='{_hex(centre)}'/>")
    parts.append("</svg>")
    return "".join(parts)


def _rgb(text: str):
    return tuple(int(text[i : i + 2], 16) for i in (1, 3, 5))


def _palette_ring(palette, ring=None) -> str:
    """A scene without a picture of its own: its colours around the centre
    panel, and around the ring the ring's own when they differ."""

    def around(colours):
        rgb = [_rgb(c) if isinstance(c, str) else c for c in colours] or [
            (255, 255, 255)
        ]
        return [rgb[i % len(rgb)] for i in range(12)]

    panel = around(palette)
    return _ring_art(around(ring) if ring else panel, panel, panel[0])


def _step(speed: int, slowest: int, fastest: int) -> int:
    """Home Control's speed step (1-12) for a layer speed, as govee_scenes maps it back."""
    return max(1, min(12, 1 + round((speed - slowest) / (fastest - slowest) * 11)))


def _scene_effects(scenes_module, recolour) -> tuple[list[dict], list[dict]]:
    groups, effects = [], []
    for name, scene in load_scenes("H60A6").items():
        category = scene.category or "Life"
        if category not in CATEGORIES:
            raise SystemExit(
                f"Govee scene {name!r} is in an unknown category {category!r}"
            )
        group = CATEGORIES[category]
        if group not in [g["id"] for g in groups]:
            groups.append({"id": group, "label": category})
        look = scenes_module.look(scene)
        entry = {
            "id": name,
            "label": name,
            "group": group,
            "models": ["H60A6"],
            "default_label": "Govee",
        }
        if look is None:
            # Built into the firmware: it plays only as it is.
            panel, ring = FIRMWARE_PALETTES[name]
            # The tile's colours: the centre's, then the ring's it does not have.
            # Home Control takes 1 to 5 palette colours (Ribbon's ring alone has six).
            palette = (panel + [c for c in ring or [] if c not in panel])[:5]
            entry["fixed"] = True
            entry["palette"] = palette
            entry["hue"] = _hue(list(_rgb(palette[0])))
            entry["art"] = _palette_ring(panel, ring)
        else:
            entry["palette"] = [_hex(c) for c in look.palette] or ["#ffffff"]
            if look.hue is not None:
                entry["hue"] = round(look.hue * 360) % 360
            entry["art"] = (
                _ring_art(look.outer, look.wedges, look.centre)
                if look.wedges is not None
                else _palette_ring(look.palette)
            )
            if look.speed is not None:
                entry["speed"] = _step(look.speed, recolour.SLOWEST, recolour.FASTEST)
        effects.append(entry)
    order = list(CATEGORIES.values())
    groups.sort(key=lambda g: order.index(g["id"]))
    return groups, effects


# The strip's scene categories (its Govee app list) as groups; three are the H60A6's too.
STRIP_CATEGORIES = {
    "Natural": "natural",
    "Festival": "festival",
    "Life": "life",
    "Emotion": "emotion",
    "Funny": "funny",
}
# The strip's offered scenes (lan_scenes.OFFERED) as the owner watched them on
# 2026-12-18. Moving or alternating colours are listed in the order they show.
STRIP_WATCHED_PALETTES = {
    "Sunrise": ["#ff1e00"],  # static red (a timed sunrise would change slowly)
    "Sunset": ["#ff7a00"],  # static orange
    "Rainbow": ["#ff0000", "#ffd000", "#00ff00", "#0080ff", "#8c00ff"],  # moving
    "Candlelight": ["#ffd1a3", "#ff9f46"],  # about 4000 K and 2400 K, in turn, smooth
    "Romantic": [
        "#ff0000",
        "#8c00ff",
    ],  # the whole strip red and purple in turn, smooth
    "Movie": ["#1f3fbf"],  # static dim blue
    "Energetic": ["#ff0000", "#ffd000", "#00ff00", "#0080ff"],  # fast jumps
    "Twinkle": [
        "#ff0000",
        "#ffd000",
        "#00ff00",
        "#0080ff",
        "#ff00ff",
    ],  # one colour flashing at a time
    "Breathe": [
        "#ff0000",
        "#00ff00",
        "#0000ff",
    ],  # one colour at a time, fading on and off
    "Halloween": ["#ff7800", "#ffd000"],  # orange and yellow in turn, smooth
    "Sweet": ["#8c00ff"],  # static purple
}


def _strip_effects() -> tuple[list[dict], list[dict]]:
    """The H612F strip's Govee scenes it is offered: its own entries, beside the H60A6's of the same names."""
    groups, effects = [], []
    lan_scenes = _module("lan_scenes")
    streamed = _module("flows").flows_for("H612F")
    for name, scene in lan_scenes.offered(lan_scenes.load_lan_scenes())[
        "H612F"
    ].items():
        if scene.category not in STRIP_CATEGORIES:
            raise SystemExit(
                f"Strip scene {name!r} is in an unknown category {scene.category!r}"
            )
        group = STRIP_CATEGORIES[scene.category]
        if group not in [g["id"] for g in groups]:
            groups.append({"id": group, "label": scene.category})
        if name not in STRIP_WATCHED_PALETTES:
            raise SystemExit(
                f"Strip scene {name!r} is offered but was not watched: watch it and"
                " add it to STRIP_WATCHED_PALETTES"
            )
        palette = STRIP_WATCHED_PALETTES[name]
        entry = {
            "id": name,
            "label": name,
            "group": group,
            "models": ["H612F"],
            "palette": palette or ["#ffffff"],
        }
        # A scene the light plays itself over the LAN takes no colours or speed;
        # a streamed one (flows.py) takes both.
        if name not in streamed:
            entry["fixed"] = True
        if (hue := _hue(list(_rgb(entry["palette"][0])))) is not None:
            entry["hue"] = hue
        effects.append(entry)
    # A streamed effect that is no scene of the strip's (Fade) has an entry of
    # its own, in the first group, in its own colours (flows.OWN_COLOURS).
    flows = _module("flows")
    for name in streamed:
        if any(e["id"] == name for e in effects):
            continue
        if name not in flows.OWN_COLOURS:
            raise SystemExit(f"Streamed effect {name!r} has no colours of its own")
        colours = flows.OWN_COLOURS[name]
        effects.append(
            {
                "id": name,
                "label": name,
                "group": groups[0]["id"],
                "models": ["H612F"],
                "palette": [_hex(c) for c in colours],
                "hue": _hue(list(colours[0])),
            }
        )
    return groups, effects


def declaration() -> dict:
    presets = _module("presets")
    recolour = _module("recolour")
    groups = {presets.SMOOTH: "Smooth effects", presets.PICTURE: "Pictures"}
    effects = []
    for effect_id, definition in presets.PRESETS.items():
        label, _tr, group = presets.LABELS[effect_id]
        colours = recolour.own_palette(definition)
        entry = {
            "id": effect_id,
            "label": label,
            "group": group,
            # set_effect's rgb_colors take the place of these, in this order.
            "palette": [_hex(c) for c in colours],
        }
        if colours:
            entry["hue"] = _hue(colours[0])
        effects.append(entry)
    scenes_module = _module("govee_scenes")
    scene_groups, scene_effects = _scene_effects(scenes_module, recolour)
    strip_groups, strip_effects = _strip_effects()
    known = {g["id"] for g in scene_groups}
    scene_groups += [g for g in strip_groups if g["id"] not in known]
    return {
        "schema": 1,
        "name": "Govee Ultimate",
        "lights": {
            "govee_ultimate": {
                # One Bluetooth adapter and the LAN share the work; a live scene
                # that sends more than this only queues commands up.
                "group": "govee_ultimate",
                "rate": 3.0,
                "effects": True,
                # The ring's zones and segments are parts of the ceiling light.
                "parent": "_(zone_[a-z]+|segment_[0-9]+)$",
            }
        },
        "effects": list(presets.PRESETS),
        "play_effect": "play_effect",
        "set_effect": "set_effect",
        # set_effect takes up to this many colours (rgb_colors) for an effect's own.
        "set_effect_colors": recolour.MAX_COLOURS,
        "menu": {"url": "/govee_ultimate_static/menu-v1.js"},
        "replaces": ["govee", "govee_lights", "govee_light_local", "govee_h60a6_local"],
        "catalogue": {
            "groups": [{"id": key, "label": label} for key, label in groups.items()]
            + scene_groups,
            "effects": effects + scene_effects + strip_effects,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    text = json.dumps(declaration(), ensure_ascii=False, indent=2) + "\n"
    if parser.parse_args().check:
        if not TARGET.is_file() or TARGET.read_text(encoding="utf-8") != text:
            print(f"{TARGET} is stale; run scripts/generate_home_control.py")
            return 1
        return 0
    TARGET.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
