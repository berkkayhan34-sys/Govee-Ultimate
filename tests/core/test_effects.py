# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify distinct animation frames without a live fixture."""

import unittest
from pathlib import Path

from core.effects import moving_point, parse_ring_effect

BLACK = (0, 0, 0)
RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)


class MovingPointTests(unittest.TestCase):
    def test_ring_moves_in_both_directions_and_center_stays_constant(self):
        settings = {"background": BLACK, "center": BLUE}
        self.assertEqual(
            moving_point(1, (RED,), clockwise=True, **settings),
            (BLACK, RED) + (BLACK,) * 10 + (BLUE,),
        )
        self.assertEqual(
            moving_point(1, (RED,), clockwise=False, **settings),
            (BLACK,) * 11 + (RED, BLUE),
        )
        self.assertEqual(
            moving_point(12, (RED, GREEN), clockwise=True, **settings),
            (GREEN,) + (BLACK,) * 11 + (BLUE,),
        )


class RingEffectFileTests(unittest.TestCase):
    def test_preserved_preset_and_motion_rate(self):
        source = (
            Path(__file__).resolve().parents[2]
            / "custom_components/govee_ultimate/catalogue/h60a6_moving_point.json"
        )
        effect = parse_ring_effect(source.read_bytes())
        self.assertEqual(effect.palette, ((64, 0, 0), (0, 32, 64)))
        self.assertEqual(effect.frames_per_second, 5)
        self.assertIs(effect.clockwise, True)

    def test_rejects_invalid_palette_and_unbounded_data(self):
        for source in (
            b'{"version":1,"pattern":"moving_point","palette":[[256,0,0]],"frames_per_second":5,"clockwise":true}',
            b" " * 1025,
        ):
            with self.subTest(source_length=len(source)), self.assertRaises(ValueError):
                parse_ring_effect(source)
