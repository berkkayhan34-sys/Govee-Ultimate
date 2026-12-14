# SPDX-License-Identifier: GPL-3.0-or-later
"""Check candidate streaming datagrams against independently specified bytes."""

import base64
import json
import unittest

from core.frame_protocol import stream_frame, stream_toggle


def unwrap(test: unittest.TestCase, datagram: bytes) -> bytes:
    command = json.loads(datagram)["msg"]
    test.assertEqual(command["cmd"], "razer")
    return base64.b64decode(command["data"]["pt"], validate=True)


class StreamFrameTests(unittest.TestCase):
    def test_enable_and_disable(self):
        self.assertEqual(
            unwrap(self, stream_toggle(True)), bytes.fromhex("BB 00 01 B1 01 0A")
        )
        self.assertEqual(
            unwrap(self, stream_toggle(False)), bytes.fromhex("BB 00 01 B1 00 0B")
        )

    def test_two_distinct_segments_keep_order(self):
        self.assertEqual(
            unwrap(self, stream_frame(((255, 0, 0), (0, 0, 255)), gradient=True)),
            bytes.fromhex("BB 00 08 B0 01 02 FF 00 00 00 00 FF 00"),
        )

    def test_oversize_frames_are_not_truncated(self):
        with self.assertRaises(ValueError):
            stream_frame(((0, 0, 0),) * 256)

    def test_reject_invalid_colors(self):
        with self.assertRaises(ValueError):
            stream_frame(((256, 0, 0),))
