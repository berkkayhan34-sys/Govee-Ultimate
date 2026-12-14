# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent wire examples based on the H60A6 status format in docs/protocol.md."""

import unittest

from core.ble_status import parse_fixture_status

# Groups 2, 1, 4, 3 are interleaved with zone and device-info fields.
FRAMES = [
    bytes.fromhex(line)
    for line in (
        "ac 00 06 00 06 03 00 01 01 01 04 01 0f 05 04 15 01 00 00 b1",
        "ac 01 a5 11 02 05 15 25 35 06 16 26 36 07 17 27 37 08 18 0b",
        "ac 02 28 38 30 02 02 01 a5 11 01 01 11 21 31 02 12 22 32 3a",
        "ac 03 03 13 23 33 04 14 24 34 07 04 a5 11 03 ff a5 05 04 40",
        "ac 04 0f ff 10 20 a5 11 03 09 19 29 39 0a 1a 2a 3a 0b 1b cf",
        "ac ff 2b 3b 0c 1c 2c 3c 00 00 00 00 00 00 00 00 00 00 00 43",
    )
]


class FixtureStatusTests(unittest.TestCase):
    def test_groups_use_position_and_zone_flag(self):
        state = parse_fixture_status(FRAMES)
        self.assertIsNotNone(state)
        self.assertTrue(state.is_on)
        self.assertTrue(state.static_rgb)
        self.assertEqual(state.brightness, 15)
        self.assertEqual(
            state.ring_segments,
            tuple((n, (0x10 + n, 0x20 + n, 0x30 + n)) for n in range(1, 13)),
        )
        self.assertEqual(state.center_rgb, (255, 16, 32))
        self.assertFalse(state.center_on)

    def test_terminal_does_not_establish_completeness(self):
        for frames in (FRAMES[:-1], FRAMES[:2] + FRAMES[3:]):
            with self.subTest(frames=len(frames)):
                self.assertIsNone(parse_fixture_status(frames))

    def test_marker_inside_another_field_is_not_a_group(self):
        frames = FRAMES.copy()
        # Treat the last colour group as an unknown tag, leaving the fake A5
        # marker in device info. A full transport burst has only eight pieces.
        frames[4] = bytes.fromhex(
            "ac 04 0f ff 10 20 31 11 03 09 19 29 39 0a 1a 2a 3a 0b 1b 5b"
        )
        state = parse_fixture_status(frames)
        self.assertTrue(state.static_rgb)
        self.assertEqual(state.ring_segments, ())
        self.assertEqual(state.center_rgb, (255, 16, 32))

    def test_off_short_reply_does_not_invent_a_ring(self):
        frame = bytes.fromhex(
            "ac 00 01 00 06 03 00 01 01 00 04 01 0f 00 00 00 00 00 00 a2"
        )
        state = parse_fixture_status([frame])
        self.assertFalse(state.is_on)
        self.assertFalse(state.static_rgb)
        self.assertEqual(state.ring_segments, ())
        self.assertIsNone(state.center_on)
