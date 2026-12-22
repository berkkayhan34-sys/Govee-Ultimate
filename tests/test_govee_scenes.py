# SPDX-License-Identifier: GPL-3.0-or-later
"""Govee's own H60A6 scenes: read, recoloured and re-timed (govee_scenes.py).

Needs govee-ble-local (manifest.json's pin). Runs without Home Assistant:

    python -m unittest tests/test_govee_scenes.py
"""

import base64
import colorsys
import dataclasses
import importlib
import sys
import types
import unittest
from pathlib import Path

from govee_ble_local.scenes import load_scenes

INTEGRATION = (
    Path(__file__).resolve().parents[1] / "custom_components" / "govee_ultimate"
)
if "govee_ultimate" not in sys.modules:
    package = types.ModuleType("govee_ultimate")
    package.__path__ = [str(INTEGRATION)]
    sys.modules["govee_ultimate"] = package
gs = importlib.import_module("govee_ultimate.govee_scenes")

SCENES = load_scenes("H60A6")
UPLOADS = {name: scene for name, scene in SCENES.items() if scene.param}
FIRMWARE = {name: scene for name, scene in SCENES.items() if not scene.param}
RED = ((255, 0, 0), False)


def _value(param: str) -> bytes:
    return base64.b64decode(param)


def _with_param(scene, param: str):
    return dataclasses.replace(scene, param=param)


def _rgbs(parsed) -> list:
    return [(s.r, s.g, s.b) for s in gs._colour_slots(parsed)]


class SceneTests(unittest.TestCase):
    def test_the_catalogue_is_what_the_module_was_written_for(self):
        self.assertEqual((len(SCENES), len(UPLOADS), len(FIRMWARE)), (85, 74, 11))

    def test_every_upload_is_written_back_byte_for_byte(self):
        for name, scene in UPLOADS.items():
            with self.subTest(name):
                self.assertEqual(gs._encode(gs.parse(scene)), scene.param)

    def test_a_colour_changes_only_colour_bytes(self):
        for name, scene in UPLOADS.items():
            with self.subTest(name):
                before = _value(scene.param)
                after = _value(gs.varied_param(scene, RED, None))
                self.assertEqual(len(before), len(after))
                parsed = gs.parse(scene)
                again = gs.parse(_with_param(scene, gs.varied_param(scene, RED, None)))
                self.assertEqual(
                    len(gs._colour_slots(parsed)), len(gs._colour_slots(again))
                )
                self.assertEqual(
                    [n.speed for n in gs._speed_slots(parsed)],
                    [n.speed for n in gs._speed_slots(again)],
                    "a colour leaves the speeds alone",
                )

    def test_red_turns_a_green_scene_red(self):
        aurora = SCENES["Aurora"]
        look = gs.look(_with_param(aurora, gs.varied_param(aurora, RED, None)))
        self.assertIsNotNone(look.hue)
        self.assertLess(min(look.hue, 1 - look.hue), 0.05, "the main hue is red")

    def test_a_colour_keeps_every_shade_near_it(self):
        # Aurora spans green to blue (120 degrees); turned red it must not reach
        # yellow or violet, which the owner saw before the spread was squeezed.
        limit = (30 + 2) / 360  # 30 degrees, plus rounding to whole RGB values
        for name, scene in UPLOADS.items():
            with self.subTest(name):
                parsed = gs.parse(_with_param(scene, gs.varied_param(scene, RED, None)))
                for r, g, b in _rgbs(parsed):
                    h, light, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
                    if s < 0.05 or light < 0.03 or light > 0.97:
                        continue  # grey, black or white has no hue to check
                    self.assertLessEqual(min(h, 1 - h), limit, (r, g, b))

    def test_its_own_colours_give_the_scene_back_unchanged(self):
        for name, scene in UPLOADS.items():
            with self.subTest(name):
                own = list(gs.look(scene).palette)
                self.assertEqual(gs.varied_param(scene, None, None, own), scene.param)

    def test_new_colours_take_the_place_of_its_own_in_order(self):
        for name, scene in UPLOADS.items():
            with self.subTest(name):
                own = gs.look(scene).palette
                new = [
                    (255, 0, 0),
                    (0, 0, 255),
                    (0, 255, 0),
                    (255, 255, 0),
                    (0, 255, 255),
                ][: len(own)]
                after = _rgbs(
                    gs.parse(
                        _with_param(scene, gs.varied_param(scene, None, None, new))
                    )
                )
                before = _rgbs(gs.parse(scene))
                for old, colour in zip(before, after, strict=True):
                    if old in own:
                        self.assertEqual(colour, new[own.index(old)], old)
                    elif max(old) < gs.DARK:
                        self.assertEqual(colour, old, "near-black stays")

    def test_repainting_changes_only_colour_bytes(self):
        for name, scene in UPLOADS.items():
            with self.subTest(name):
                param = gs.varied_param(scene, None, None, [(255, 0, 0)])
                self.assertEqual(len(_value(param)), len(_value(scene.param)))
                self.assertEqual(
                    [n.speed for n in gs._speed_slots(gs.parse(scene))],
                    [
                        n.speed
                        for n in gs._speed_slots(gs.parse(_with_param(scene, param)))
                    ],
                )

    def test_a_speed_sets_the_fastest_layer_and_keeps_the_others_relative(self):
        moving = [s for s in UPLOADS.values() if gs.base_speed(gs.parse(s))]
        self.assertTrue(moving)
        for scene in moving:
            with self.subTest(scene.name):
                fast = gs.parse(_with_param(scene, gs.varied_param(scene, None, 1.0)))
                slow = gs.parse(_with_param(scene, gs.varied_param(scene, None, 0.0)))
                self.assertEqual(gs.base_speed(fast), gs.FASTEST)
                self.assertLessEqual(gs.base_speed(slow), gs.SLOWEST)
                self.assertEqual(_rgbs(fast), _rgbs(gs.parse(scene)))

    def test_a_still_scene_refuses_a_speed(self):
        still = [s for s in UPLOADS.values() if not gs.base_speed(gs.parse(s))]
        self.assertTrue(still)
        with self.assertRaises(gs.SceneVariantError):
            gs.varied_param(still[0], None, 0.5)

    def test_a_firmware_scene_refuses_any_change(self):
        for scene in FIRMWARE.values():
            with self.subTest(scene.name), self.assertRaises(gs.SceneVariantError):
                gs.varied_param(scene, RED, None)
            with self.subTest(scene.name), self.assertRaises(gs.SceneVariantError):
                gs.varied_param(scene, None, None, [(255, 0, 0)])
            self.assertIsNone(gs.look(scene))

    def test_a_drawing_has_a_picture_of_the_ring(self):
        drawings = [
            gs.look(s) for s in UPLOADS.values() if gs.parse(s).kind == gs.DRAWING
        ]
        self.assertTrue(drawings)
        for look in drawings:
            self.assertEqual((len(look.outer), len(look.wedges)), (12, 12))
            self.assertIsNotNone(look.centre)

    def test_a_drawing_shows_its_layers_together(self):
        # Dandelion: moving yellow dots over still green and blue rings, on a
        # white background no cell shows. Its first layer alone is the dots.
        look = gs.look(SCENES["Dandelion"])
        self.assertNotIn((255, 255, 255), look.palette)
        self.assertIn((0, 230, 123), look.palette)


if __name__ == "__main__":
    unittest.main()
