# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify actual send order and confirmation behavior with scripted device replies."""

import asyncio
import json
import unittest
from collections import deque
from ipaddress import IPv4Address
from unittest.mock import patch

from core.lan_protocol import Discovery, Intent, LightState
from core.session import CommandUnconfirmedError, LightSession, UnsafeLanPowerOffError

ON = LightState(True, 70, (10, 20, 30), 0)
OFF = LightState(False, 70, (10, 20, 30), 0)
HOST = IPv4Address("192.0.2.10")


class FakeLan:
    def __init__(self, *replies):
        self.replies = deque(replies)
        self.sent = []

    def send(self, host, packet):
        self.sent.append((host, json.loads(packet)["msg"]))

    async def read(self, host):
        reply = self.replies.popleft()
        return await reply() if callable(reply) else reply


class TestLanSession(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        timing = patch.multiple("core.session", COMMAND_SPACING=0, SETTLE_TIME=0)
        timing.start()
        self.addCleanup(timing.stop)

    def session(self, lan, sku="H80A4", firmware=None, host=HOST):
        return LightSession(
            Discovery("1F:80:C5:32:32:36:72:4E", sku, host, firmware), lan
        )

    async def test_late_on_poll_never_replays_on(self):
        read_started = asyncio.Event()
        release_read = asyncio.Event()

        async def late_status():
            read_started.set()
            await release_read.wait()
            return ON

        lan = FakeLan(ON, late_status, OFF)
        light = self.session(lan)
        await light.refresh()
        poll = asyncio.create_task(light.refresh())
        await read_started.wait()
        switch_off = asyncio.create_task(light.apply(Intent(on=False)))
        await asyncio.sleep(0)
        release_read.set()
        await asyncio.gather(poll, switch_off)
        self.assertEqual(light.state, OFF)
        self.assertEqual(lan.sent, [(HOST, {"cmd": "turn", "data": {"value": 0}})])

    async def test_newer_off_supersedes_an_unconfirmed_on(self):
        read_started = asyncio.Event()
        release_read = asyncio.Event()

        async def old_status():
            read_started.set()
            await release_read.wait()
            return OFF

        lan = FakeLan(old_status, OFF)
        light = self.session(lan)
        switch_on = asyncio.create_task(light.apply(Intent(on=True)))
        await read_started.wait()
        switch_off = asyncio.create_task(light.apply(Intent(on=False)))
        await asyncio.sleep(0)
        release_read.set()
        await asyncio.gather(switch_on, switch_off)
        self.assertEqual(light.state, OFF)
        self.assertEqual(
            lan.sent,
            [
                (HOST, {"cmd": "turn", "data": {"value": 1}}),
                (HOST, {"cmd": "turn", "data": {"value": 0}}),
            ],
        )

    async def test_stale_color_retries_once_and_preserves_confirmed_state(self):
        lan = FakeLan(ON, ON, ON)
        light = self.session(lan)
        await light.refresh()
        with self.assertRaises(CommandUnconfirmedError):
            await light.apply(Intent(on=True, rgb=(111, 12, 9)))
        self.assertEqual(light.state, ON)
        self.assertEqual(light.last_command_result, "unconfirmed")
        self.assertEqual(
            [message["cmd"] for _, message in lan.sent], ["colorwc", "colorwc"]
        )

    async def test_each_light_progresses_independently(self):
        read_started = asyncio.Event()
        release_read = asyncio.Event()

        async def slow_reply():
            read_started.set()
            await release_read.wait()
            return ON

        slow = self.session(FakeLan(slow_reply))
        fast = [
            self.session(FakeLan(ON), host=IPv4Address(f"192.0.2.{number}"))
            for number in range(11, 16)
        ]
        first = asyncio.create_task(slow.apply(Intent(on=True)))
        await read_started.wait()
        async with asyncio.timeout(1):
            await asyncio.gather(*(light.apply(Intent(on=True)) for light in fast))
        self.assertTrue(all(light.state == ON for light in fast))
        self.assertFalse(first.done())
        release_read.set()
        await first

    async def test_firmware_guard_blocks_lan_off_before_any_packet(self):
        for firmware in (None, "1.00.48"):
            with self.subTest(firmware=firmware):
                lan = FakeLan()
                light = self.session(lan, sku="H60A6", firmware=firmware)
                with self.assertRaises(UnsafeLanPowerOffError):
                    await light.apply(Intent(on=False))
                self.assertEqual(lan.sent, [])
                self.assertEqual(light.last_command_result, "firmware_guard")

        lan = FakeLan(OFF)
        light = self.session(lan, sku="H60A6", firmware="1.00.49")
        await light.apply(Intent(on=False))
        self.assertEqual(lan.sent, [(HOST, {"cmd": "turn", "data": {"value": 0}})])

    async def test_readdressed_session_ignores_in_flight_reply(self):
        read_started = asyncio.Event()
        release_read = asyncio.Event()

        async def late_status():
            read_started.set()
            await release_read.wait()
            return ON

        lan = FakeLan(late_status)
        light = self.session(lan)
        poll = asyncio.create_task(light.refresh())
        await read_started.wait()
        light.update_discovery(
            Discovery(light.discovery.device_id, "H80A4", IPv4Address("192.0.2.15"))
        )
        release_read.set()
        await poll
        self.assertIsNone(light.state)
        self.assertEqual(lan.sent, [])

    async def test_rejected_white_keeps_reported_temperature_without_replaying_power(
        self,
    ):
        reported = LightState(True, 70, (10, 20, 30), 3900)
        lan = FakeLan(ON, reported, reported)
        light = self.session(lan)
        await light.refresh()

        with self.assertRaises(CommandUnconfirmedError):
            await light.apply(Intent(on=True, kelvin=4000))

        self.assertEqual(light.state, reported)
        self.assertEqual(light.last_command_result, "unconfirmed")
        self.assertEqual(
            [message["cmd"] for _, message in lan.sent], ["colorwc", "colorwc"]
        )
