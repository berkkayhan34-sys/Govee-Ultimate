# SPDX-License-Identifier: GPL-3.0-or-later
"""The streamed effects: the rainbow the owner settled on, the same flow in chosen colours, and Fade."""

import unittest

from custom_components.govee_ultimate.core.lan_protocol import encode_razer_colours
from custom_components.govee_ultimate.flows import (
    FADE_COLOURS,
    FADE_SECONDS_PER_COLOUR,
    FASTEST_FADE,
    FASTEST_PASSES,
    RAINBOW_PASSES_PER_SECOND,
    SLOWEST_FADE,
    SLOWEST_PASSES,
    fade_flow,
    flows_for,
    palette_flow,
    rainbow,
    rainbow_flow,
)


class TestRainbow(unittest.TestCase):
    def test_ten_blocks_every_one_equally_bright(self):
        for seconds in (0, 0.37, 1.9, 123.4):
            picture = rainbow(seconds)
            self.assertEqual(len(picture), 10)
            for colour in picture:
                self.assertAlmostEqual(sum(colour), 255, delta=1)
            encode_razer_colours(picture)  # the strip can show it

    def test_it_flows_from_the_start_of_the_strip_to_the_end(self):
        one_block = 1 / (10 * RAINBOW_PASSES_PER_SECOND)
        before, after = rainbow(3.0), rainbow(3.0 + one_block)
        for block in range(1, 10):
            for a, b in zip(after[block], before[block - 1], strict=True):
                self.assertAlmostEqual(a, b, delta=1)

    def test_the_whole_wheel_is_on_the_strip(self):
        picture = rainbow(0)
        self.assertEqual(picture[0], (255, 0, 0))
        self.assertTrue(any(g > 200 for _, g, _ in picture))
        self.assertTrue(any(b > 200 for _, _, b in picture))

    def test_its_own_colours_and_speed_are_the_settled_rainbow(self):
        self.assertIs(rainbow_flow(None, None), rainbow)

    def test_chosen_colours_flow_along_the_strip_blending_into_each_other(self):
        paint = rainbow_flow([(255, 0, 0), (0, 0, 255)], None)
        picture = paint(0)
        self.assertEqual(len(picture), 10)
        self.assertEqual(picture[0], (255, 0, 0))
        self.assertEqual(picture[5], (0, 0, 255), "half way along: the second colour")
        self.assertEqual(picture[2], (153, 0, 102), "between them: a blend")
        for colour in picture:
            self.assertEqual(colour[1], 0, "no colour that is not between the two")
        encode_razer_colours(picture)
        one_block = 1 / (10 * RAINBOW_PASSES_PER_SECOND)
        after = paint(one_block)
        for block in range(1, 10):
            self.assertEqual(
                after[block], picture[block - 1], "it moves towards the end"
            )

    def test_one_colour_is_the_whole_strip_and_six_are_refused(self):
        self.assertEqual(set(palette_flow([(1, 2, 3)], 0.2)(4.2)), {(1, 2, 3)})
        with self.assertRaises(ValueError):
            palette_flow([(0, 0, 0)] * 6, 0.2)
        with self.assertRaises(ValueError):
            palette_flow([], 0.2)

    def test_speed_sets_how_fast_the_colours_pass(self):
        colours = [(255, 0, 0), (0, 0, 255)]
        slow, fast = rainbow_flow(colours, 0), rainbow_flow(colours, 1)
        self.assertEqual(slow(1 / SLOWEST_PASSES), slow(0), "a whole pass")
        self.assertEqual(fast(1 / FASTEST_PASSES), fast(0))
        self.assertNotEqual(fast(0.5), slow(0.5))
        quick_rainbow = rainbow_flow(None, 1)
        self.assertEqual(
            quick_rainbow(1), rainbow(FASTEST_PASSES / RAINBOW_PASSES_PER_SECOND)
        )
        with self.assertRaises(ValueError):
            rainbow_flow(colours, 1.5)

    def test_fade_is_the_whole_strip_one_colour_crossfading_to_the_next(self):
        colours = [(255, 0, 0), (0, 0, 255)]
        paint = fade_flow(colours, None)
        step = FADE_SECONDS_PER_COLOUR
        self.assertEqual(paint(0), ((255, 0, 0),) * 10)
        self.assertEqual(paint(step / 2), ((128, 0, 128),) * 10, "half way: a blend")
        self.assertEqual(paint(step), ((0, 0, 255),) * 10)
        self.assertEqual(paint(step * 1.5), ((128, 0, 128),) * 10, "and back")
        self.assertEqual(paint(step * 2), paint(0), "round again")
        for seconds in (0, 0.3, 5.1):
            self.assertEqual(len(set(paint(seconds))), 1, "never two colours at once")
        encode_razer_colours(paint(1.3))

    def test_fade_in_its_own_colours_and_at_a_chosen_speed(self):
        self.assertEqual(fade_flow(None, None)(0)[0], FADE_COLOURS[0])
        self.assertEqual(fade_flow(None, 0)(SLOWEST_FADE)[0], FADE_COLOURS[1])
        self.assertEqual(fade_flow(None, 1)(FASTEST_FADE)[0], FADE_COLOURS[1])
        with self.assertRaises(ValueError):
            fade_flow(None, -0.1)
        with self.assertRaises(ValueError):
            fade_flow([(0, 0, 0)] * 6, None)

    def test_only_the_watched_strip_streams(self):
        self.assertEqual(list(flows_for("H612F")), ["Rainbow", "Fade"])
        self.assertEqual(dict(flows_for("H60A6")), {})
