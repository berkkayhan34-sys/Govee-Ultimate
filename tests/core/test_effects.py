# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify distinct animation frames without a live fixture."""

import unittest

from core.effects import moving_point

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
