# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the documented H60A6 RGBIC packet layout."""

import unittest

from core.ble_protocol import (
    CENTER_MASK,
    RING_MASK,
    h60a6_scene,
    legacy_scene,
    ring_brightness,
    segment_color,
)


class SegmentColorTests(unittest.TestCase):
    def test_independent_ring_and_center(self):
        # Header, padding, little-endian masks and XOR evaluated from the wire spec.
        self.assertEqual(
            segment_color(RING_MASK, (255, 0, 0)),
            bytes.fromhex(
                "33 05 15 01 FF 00 00 00 00 00 00 00 FF 0F 00 00 00 00 00 2D"
            ),
        )
        self.assertEqual(
            segment_color(CENTER_MASK, (0, 0, 255)),
            bytes.fromhex(
                "33 05 15 01 00 00 FF 00 00 00 00 00 00 10 00 00 00 00 00 CD"
            ),
        )

    def test_invalid_mask_and_color(self):
        for mask, rgb in [(0, (0, 0, 0)), (0x2000, (0, 0, 0)), (1, (0, -1, 0))]:
            with self.subTest(mask=mask, rgb=rgb), self.assertRaises(ValueError):
                segment_color(mask, rgb)


class RingBrightnessTests(unittest.TestCase):
    def test_masked_brightness_from_documented_packet_layout(self):
        self.assertEqual(
            ring_brightness(0x0005, 50),
            bytes.fromhex(
                "33 05 15 02 32 05 00 00 00 00 00 00 00 00 00 00 00 00 00 16"
            ),
        )

    def test_reject_zero_percent_and_out_of_ring_masks(self):
        for mask, percent in [(0, 50), (CENTER_MASK, 50), (1, 0), (1, True), (1, 101)]:
            with (
                self.subTest(mask=mask, percent=percent),
                self.assertRaises(ValueError),
            ):
                ring_brightness(mask, percent)


class LegacySceneTests(unittest.TestCase):
    def test_builtin_scene_uses_only_activation(self):
        self.assertEqual(
            h60a6_scene(0x1234, b""),
            (
                bytes.fromhex(
                    "33 05 04 34 12 00 00 00 00 00 00 00 00 00 00 00 00 00 00 14"
                ),
            ),
        )

    def test_header_rewrite_terminal_index_and_activation(self):
        # A length-tagged 16-byte input assembled from the documented A3 layout.
        parameters = bytes.fromhex("50 0D 00 00 00 00 00 00 00 00 00 00 00 00 00 FF")
        self.assertEqual(
            legacy_scene(0x1234, parameters),
            (
                bytes.fromhex(
                    "A3 00 01 02 58 0D 00 00 00 00 00 00 00 00 00 00 00 00 00 F5"
                ),
                bytes.fromhex(
                    "A3 FF FF 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 A3"
                ),
                bytes.fromhex(
                    "33 05 04 34 12 00 00 00 00 00 00 00 00 00 00 00 00 00 00 14"
                ),
            ),
        )

    def test_ambiguous_a4_profile_is_rejected(self):
        with self.assertRaises(ValueError):
            legacy_scene(0x1234, bytes.fromhex("50 20 00 01"))
