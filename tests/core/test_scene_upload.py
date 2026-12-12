# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify incomplete uploads never issue an activation command."""

import unittest
from unittest.mock import AsyncMock

from core.ble_protocol import h60a6_scene
from core.scene_upload import upload_legacy_scene

PARAMETERS = bytes.fromhex("50 0D 00 00 00 00 00 00 00 00 00 00 00 00 00 FF")


class SceneUploadTests(unittest.IsolatedAsyncioTestCase):
    async def test_activation_is_written_after_all_parameter_frames(self):
        writer = AsyncMock()
        await upload_legacy_scene(0x1234, PARAMETERS, writer)
        frames = [call.args[0] for call in writer.await_args_list]
        self.assertEqual([frame[0] for frame in frames], [0xA3, 0xA3, 0x33])
        self.assertEqual(frames[-1][:5], bytes.fromhex("33 05 04 34 12"))

    async def test_failed_write_aborts_without_activation_or_retry(self):
        writer = AsyncMock(side_effect=[None, OSError("fixture disconnected")])
        with self.assertRaises(OSError):
            await upload_legacy_scene(0x1234, PARAMETERS, writer)
        self.assertEqual(
            [call.args[0][0] for call in writer.await_args_list], [0xA3, 0xA3]
        )


class ExtendedSceneTests(unittest.TestCase):
    def test_short_extended_scene_has_distinct_terminator(self):
        first, final, activation = h60a6_scene(0x1234, bytes.fromhex("50 20 01 AB"))
        self.assertEqual(first, bytes.fromhex("A4 00 00 01 02 00 58 20 01 AB 75"))
        self.assertEqual(final, bytes.fromhex("A4 FF FF A4"))
        self.assertEqual(activation[:5], bytes.fromhex("33 05 04 34 12"))

    def test_extended_scene_chunks_at_the_transmitted_limits(self):
        chunks = h60a6_scene(0x1234, bytes.fromhex("50 20 01") + bytes(490))
        self.assertEqual(tuple(map(len, chunks)), (244, 244, 20, 20))
        self.assertEqual(chunks[0][:6], bytes.fromhex("A4 00 00 01 03 00"))
        self.assertEqual(chunks[1][:3], bytes.fromhex("A4 01 00"))
        self.assertEqual(chunks[2][:3], bytes.fromhex("A4 FF FF"))

    def test_legacy_header_with_length_32_stays_a3(self):
        packet, *_ = h60a6_scene(0x1234, bytes.fromhex("50 20 00") + bytes(32))
        self.assertEqual(packet[0], 0xA3)
