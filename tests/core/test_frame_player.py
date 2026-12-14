# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify frame playback shutdown across early stop and transport failure."""

import asyncio
import base64
import json
import unittest
from unittest.mock import AsyncMock

from core.frame_player import play_frames


class FramePlayerTests(unittest.IsolatedAsyncioTestCase):
    async def test_stop_disarms_before_restoring(self):
        stop = asyncio.Event()
        events = []

        def send(datagram):
            body = base64.b64decode(json.loads(datagram)["msg"]["data"]["pt"])
            events.append(body[3])
            if body[3] == 0xB0:
                stop.set()

        async def restore():
            events.append("restore")

        await play_frames(
            render=lambda _: ((255, 0, 0),),
            send=send,
            restore=restore,
            stop=stop,
            frames_per_second=20,
            arm_delay=0,
        )
        self.assertEqual(events, [0xB1, 0xB0, 0xB1, "restore"])

    async def test_cancel_restores_even_if_disarming_fails(self):
        armed = asyncio.Event()
        restore = AsyncMock()

        def send(_):
            if armed.is_set():
                raise OSError("disarm could not be sent")
            armed.set()

        task = asyncio.create_task(
            play_frames(
                render=lambda _: self.fail("canceled stream rendered a frame"),
                send=send,
                restore=restore,
                stop=asyncio.Event(),
                frames_per_second=20,
                arm_delay=1,
            )
        )
        async with asyncio.timeout(1):
            await armed.wait()
            task.cancel()
            with self.assertRaisesRegex(OSError, "disarm could not be sent"):
                await task
        restore.assert_awaited_once()
