# SPDX-License-Identifier: GPL-3.0-or-later
"""Repainting an effect with several colours for its own (recolour.repaint), as
Home Control's multi-colour markers ask through set_effect's rgb_colors.

Runs without Home Assistant:

    python -m unittest tests/test_repaint.py
"""

import importlib
import sys
import types
import unittest
from pathlib import Path

INTEGRATION = (
    Path(__file__).resolve().parents[1] / "custom_components" / "govee_ultimate"
)
if "govee_ultimate" not in sys.modules:
    package = types.ModuleType("govee_ultimate")
    package.__path__ = [str(INTEGRATION)]
    sys.modules["govee_ultimate"] = package
rc = importlib.import_module("govee_ultimate.recolour")
presets = importlib.import_module("govee_ultimate.presets")

RED, GREEN, BLUE, WHITE, BLACK = (
    (255, 0, 0),
    (0, 255, 0),
    (0, 0, 255),
    (255, 255, 255),
    (0, 0, 0),
)


class RepaintTests(unittest.TestCase):
    def test_each_own_colour_takes_its_marker(self):
        self.assertEqual(
            rc.repaint([RED, GREEN, RED, BLUE], [RED, GREEN, BLUE], [WHITE, BLUE, RED]),
            [WHITE, BLUE, WHITE, RED],
        )

    def test_fewer_markers_are_used_in_turn(self):
        self.assertEqual(
            rc.repaint([RED, GREEN, BLUE], [RED, GREEN, BLUE], [WHITE, BLACK]),
            [WHITE, BLACK, WHITE],
        )

    def test_more_markers_share_the_places_of_an_own_colour(self):
        # One own colour in four places and three markers: the places take them in turn.
        self.assertEqual(
            rc.repaint([RED, RED, RED, RED], [RED], [GREEN, BLUE, WHITE]),
            [GREEN, BLUE, WHITE, GREEN],
        )
        # Two own colours and three markers: the third shares the first's places.
        self.assertEqual(
            rc.repaint([RED, GREEN, RED, GREEN], [RED, GREEN], [WHITE, BLUE, BLACK]),
            [WHITE, BLUE, BLACK, BLUE],
        )

    def test_near_black_stays_and_a_shade_moves_with_its_nearest_colour(self):
        dark_red = (128, 0, 0)
        out = rc.repaint([(10, 10, 10), dark_red], [RED], [BLUE])
        self.assertEqual(out[0], (10, 10, 10))
        self.assertEqual(
            out[1], (0, 0, 128), "half as light as red, so half as light as blue"
        )

    def test_no_palette_or_no_markers_change_nothing(self):
        self.assertEqual(rc.repaint([RED, GREEN], [], [BLUE]), [RED, GREEN])
        self.assertEqual(rc.repaint([RED, GREEN], [RED], []), [RED, GREEN])

    def test_a_preset_given_its_own_colours_is_unchanged(self):
        for name, definition in presets.PRESETS.items():
            with self.subTest(name):
                own = rc.own_palette(definition)
                self.assertEqual(rc.repainted(definition, own), definition)

    def test_a_preset_repainted_shows_the_new_colours_for_its_own(self):
        for name, definition in presets.PRESETS.items():
            own = rc.own_palette(definition)
            with self.subTest(name):
                new = [RED, GREEN, BLUE, WHITE, (255, 255, 0)][: len(own)]
                after = rc.repainted(definition, new)
                slots = list(rc._colours(definition))
                for (container, key), (again, key2) in zip(
                    slots, rc._colours(after), strict=True
                ):
                    before = tuple(container[key])
                    if before in own:
                        self.assertEqual(
                            tuple(again[key2]), new[own.index(before)], before
                        )

    def test_a_shade_near_white_keeps_its_hue_when_white_stays(self):
        pale_blue = (230, 230, 255)
        self.assertEqual(
            rc.repaint([pale_blue, RED], [WHITE, RED], [WHITE, BLUE])[0], pale_blue
        )

    def test_own_palette_puts_the_background_last(self):
        definition = {
            "background": [200, 200, 200],
            "layers": [{"colors": [[255, 0, 0]]}],
        }
        self.assertEqual(rc.own_palette(definition), [RED, (200, 200, 200)])


if __name__ == "__main__":
    unittest.main()
