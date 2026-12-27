# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify actual send order and confirmation behavior with scripted device replies."""

import asyncio
import base64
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

    async def test_rgb_transition_sends_intermediate_levels_then_confirms(self):
        target = LightState(True, 30, (30, 60, 90), 0)
        lan = FakeLan(ON, target)
        light = self.session(lan)
        with patch("core.session.TRANSITION_INTERVAL", 0.005):
            await light.apply(
                Intent(on=True, brightness=30, rgb=(30, 60, 90)), transition=0.02
            )
        levels = [
            data["data"]["value"] for _, data in lan.sent if data["cmd"] == "brightness"
        ]
        self.assertEqual(levels, [70, 60, 50, 40, 30])
        colors = [
            data["data"]["color"] for _, data in lan.sent if data["cmd"] == "colorwc"
        ]
        self.assertIn({"r": 20, "g": 40, "b": 60}, colors)
        self.assertFalse(any(data["cmd"] == "turn" for _, data in lan.sent))
        self.assertEqual(light.state, target)

    async def test_off_interrupts_a_transition_without_replaying_power(self):
        start = LightState(False, 70, (10, 20, 30), 0)
        sent_first = asyncio.Event()
        lan = FakeLan(start, OFF)
        send = lan.send

        def notice_send(host, packet):
            send(host, packet)
            sent_first.set()

        lan.send = notice_send
        light = self.session(lan)
        fade = asyncio.create_task(
            light.apply(Intent(on=True, brightness=70), transition=3)
        )
        await sent_first.wait()
        await light.apply(Intent(on=False))
        await fade
        power = [data["data"]["value"] for _, data in lan.sent if data["cmd"] == "turn"]
        self.assertEqual(power, [1, 0])
        self.assertEqual(lan.sent[-1][1]["cmd"], "turn")
        self.assertEqual(light.state, OFF)

    async def test_fade_off_restores_the_previous_level_only_on_explicit_on(self):
        dim_off = LightState(False, 1, ON.rgb, 0)
        lan = FakeLan(ON, dim_off, ON)
        light = self.session(lan)
        await light.apply(Intent(on=False), transition=0.01)
        self.assertEqual(lan.sent[-1][1], {"cmd": "turn", "data": {"value": 0}})
        await light.apply(Intent(on=True))
        self.assertEqual(lan.sent[-1][1], {"cmd": "brightness", "data": {"value": 70}})
        self.assertEqual(light.state, ON)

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

    async def test_frames_follow_a_confirmed_power_on(self):
        frame = bytes([0x33, 5, 4, 1] + [0] * 16)
        lan = FakeLan(ON)
        light = self.session(lan, sku="H612F")
        await light.play_frames((frame,))
        self.assertEqual([m["cmd"] for _, m in lan.sent], ["turn", "ptReal"])
        command = lan.sent[-1][1]["data"]["command"]
        self.assertEqual([base64.b64decode(c) for c in command], [frame])
        self.assertEqual(light.last_command_result, "sent")

    async def test_frames_are_not_sent_to_a_light_that_did_not_turn_on(self):
        lan = FakeLan(OFF, OFF)
        light = self.session(lan, sku="H612F")
        with self.assertRaises(CommandUnconfirmedError):
            await light.play_frames((bytes(20),))
        self.assertNotIn("ptReal", [m["cmd"] for _, m in lan.sent])

    async def test_bad_frames_send_nothing(self):
        lan = FakeLan()
        light = self.session(lan, sku="H612F")
        with self.assertRaises(ValueError):
            await light.play_frames((bytes(7),))
        self.assertEqual(lan.sent, [])

    async def test_a_command_during_the_power_on_supersedes_the_frames(self):
        lan = FakeLan(ON, OFF)
        light = self.session(lan, sku="H612F")
        await light.refresh()  # the light is on; the next reply is the off
        play = asyncio.create_task(light.play_frames((bytes(20),)))
        await asyncio.sleep(0)  # the power-on is sent and awaits its reply
        await light.apply(Intent(on=False))
        await play
        self.assertEqual(
            [(m["cmd"], m["data"]["value"]) for _, m in lan.sent],
            [("turn", 1), ("turn", 0)],
        )
        self.assertEqual(light.state, OFF)

    def razer(self, lan):
        """The streamed packets, decoded; anything else as its command name."""
        return [
            base64.b64decode(m["data"]["pt"]).hex() if m["cmd"] == "razer" else m["cmd"]
            for _, m in lan.sent
        ]

    async def streaming(self, lan, *replies_after_on):
        light = self.session(lan, sku="H612F")
        with patch("core.session.STREAM_FPS", 1000):
            await light.stream(lambda seconds: ((255, 0, 0),) * 10)
            await asyncio.sleep(0.02)  # some pictures go out
        return light

    async def test_a_stream_runs_until_the_next_command_and_ends_before_it(self):
        lan = FakeLan(ON, OFF)
        light = await self.streaming(lan)
        await light.apply(Intent(on=False))
        sent = self.razer(lan)
        self.assertEqual(sent[:2], ["turn", "bb0001b1010a"])
        pictures = sent[2:-2]
        self.assertGreater(len(pictures), 3)
        self.assertTrue(all(p.startswith("bb0020b0000a") for p in pictures))
        # The light is handed back before the newer command, and nothing after.
        self.assertEqual(sent[-2:], ["bb0001b1000b", "turn"])
        self.assertEqual(light.state, OFF)

    async def test_a_stream_ends_when_the_light_reports_itself_off(self):
        lan = FakeLan(ON, OFF)
        light = await self.streaming(lan)
        await light.refresh()  # turned off elsewhere
        await asyncio.sleep(0.01)
        sent = self.razer(lan)
        self.assertEqual(sent[-1], "bb0001b1000b")
        await asyncio.sleep(0.01)
        self.assertEqual(self.razer(lan), sent)

    async def test_a_light_that_was_away_is_put_back_into_streaming(self):
        lan = FakeLan(ON, ON, ON)
        light = await self.streaming(lan)
        arm = "bb0001b1010a"
        with patch("core.session.STREAM_FPS", 1000):
            await light.refresh()  # an ordinary poll
            await asyncio.sleep(0.01)
            self.assertEqual(self.razer(lan).count(arm), 1)
            light._last_seen -= 60  # no reply for a minute: it may have restarted
            await light.refresh()
            await asyncio.sleep(0.01)
        sent = self.razer(lan)
        self.assertEqual(sent.count(arm), 2)
        again = len(sent) - 1 - sent[::-1].index(arm)
        self.assertTrue(sent[again + 1].startswith("bb0020b0000a"))
        await light.close()

    @staticmethod
    def _frames(colours):
        """Stand-in frames that spell the section colours."""
        return tuple(bytes((i, *rgb)).ljust(20, b"\0") for i, rgb in enumerate(colours))

    def painted(self, lan):
        """The colours of every section packet sent, and the other commands' names."""
        out = []
        for _, m in lan.sent:
            if m["cmd"] != "ptReal":
                out.append(m["cmd"])
                continue
            frames = [base64.b64decode(c) for c in m["data"]["command"]]
            out.append([tuple(f[1:4]) for f in frames])
        return out

    async def test_sections_asked_for_together_are_sent_together(self):
        lan = FakeLan(ON)
        light = self.session(lan, sku="H612F")
        await light.refresh()
        red, blue = (255, 0, 0), (0, 0, 255)
        await asyncio.gather(
            light.paint_sections({0: red}, 3, self._frames, 40),
            light.paint_sections({2: blue}, 3, self._frames, 60),
        )
        whole = [red, ON.rgb, blue]
        self.assertEqual(self.painted(lan), ["brightness", whole, whole])
        self.assertEqual(lan.sent[0][1]["data"]["value"], 60)
        self.assertEqual(light.sections, tuple(whole))
        await light.paint_sections({1: blue}, 3, self._frames)
        self.assertEqual(self.painted(lan)[3:], [[red, blue, blue]] * 2)

    async def test_sections_switch_an_off_light_on_first_and_end_a_stream(self):
        lan = FakeLan(OFF, ON)
        light = self.session(lan, sku="H612F")
        await light.refresh()
        await light.paint_sections({0: (1, 2, 3)}, 1, self._frames)
        self.assertEqual(self.painted(lan), ["turn", [(1, 2, 3)], [(1, 2, 3)]])
        lan = FakeLan(ON)
        light = await self.streaming(lan)
        await light.paint_sections({0: (1, 2, 3)}, 1, self._frames)
        names = [m["cmd"] for _, m in lan.sent]
        self.assertEqual(names[-3:], ["razer", "ptReal", "ptReal"])
        self.assertEqual(self.razer(lan)[-3], "bb0001b1000b")

    async def test_a_colour_for_the_whole_light_replaces_the_sections(self):
        whole = LightState(True, 70, (9, 9, 9), 0)
        lan = FakeLan(ON, whole, whole)
        light = self.session(lan, sku="H612F")
        await light.refresh()
        await light.paint_sections({0: (1, 2, 3)}, 2, self._frames)
        await light.apply(Intent(on=True, brightness=70))
        self.assertIsNotNone(light.sections, "a brightness keeps the colours")
        asked = asyncio.create_task(
            light.paint_sections({1: (4, 5, 6)}, 2, self._frames)
        )
        await asyncio.sleep(0)
        sent = len(lan.sent)
        await light.apply(Intent(on=True, rgb=(9, 9, 9)))
        await asked
        self.assertIsNone(light.sections)
        self.assertNotIn("ptReal", [m["cmd"] for _, m in lan.sent[sent:]])

    async def test_closing_hands_a_streaming_light_back(self):
        lan = FakeLan(ON)
        light = await self.streaming(lan)
        await light.close()
        sent = self.razer(lan)
        self.assertEqual(sent[-1], "bb0001b1000b")
        await asyncio.sleep(0.01)
        self.assertEqual(self.razer(lan), sent)

    async def test_a_stream_is_not_started_on_a_light_that_did_not_turn_on(self):
        lan = FakeLan(OFF, OFF)
        light = self.session(lan, sku="H612F")
        with self.assertRaises(CommandUnconfirmedError):
            await light.stream(lambda seconds: ((255, 0, 0),))
        self.assertNotIn("razer", [m["cmd"] for _, m in lan.sent])

    async def test_a_bad_painter_sends_nothing(self):
        lan = FakeLan()
        light = self.session(lan, sku="H612F")
        with self.assertRaises(ValueError):
            await light.stream(lambda seconds: ((255, 0, 0),) * 11)
        self.assertEqual(lan.sent, [])
