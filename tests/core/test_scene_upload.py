# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify incomplete uploads never issue an activation command."""

import unittest
from unittest.mock import AsyncMock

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
