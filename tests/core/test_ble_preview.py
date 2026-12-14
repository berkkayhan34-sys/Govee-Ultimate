# SPDX-License-Identifier: GPL-3.0-or-later
"""Check that the BLE preview moves a point without including the center."""

import asyncio
import unittest

from core.ble_preview import play_ring, ring_packets
from core.effects import RingEffect


class BlePreviewTests(unittest.IsolatedAsyncioTestCase):
    def test_restore_groups_rgb_masks_without_the_center(self):
        black = (0, 0, 0)
        packets = ring_packets(((64, 0, 0),) + (black,) * 11)
        self.assertEqual(len(packets), 2)
        self.assertEqual(packets[0][4:7], bytes((64, 0, 0)))
        self.assertEqual(packets[0][12:14], bytes.fromhex("0100"))
        self.assertEqual(packets[1][12:14], bytes.fromhex("fe0f"))

    async def test_motion_keeps_distinct_segment_masks(self):
        stop = asyncio.Event()
        writes = []

        async def write(packets):
            writes.append([(packet[4:7], packet[12:14]) for packet in packets])
            if len(writes) == 2:
                stop.set()

        async with asyncio.timeout(1):
            count = await play_ring(
                write, stop, 10, 0, RingEffect(((64, 0, 0),), 5, True)
            )
        self.assertEqual(count, 2)
        self.assertEqual(
            writes,
            [
                [(bytes(3), bytes.fromhex("ff0f")), (b"@\0\0", bytes.fromhex("0100"))],
                [(bytes(3), bytes.fromhex("0100")), (b"@\0\0", bytes.fromhex("0200"))],
            ],
        )
