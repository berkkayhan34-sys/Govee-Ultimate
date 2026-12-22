# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent JSON vectors from Govee's browser-rendered LAN guide."""

import base64
import json
import unittest
from ipaddress import IPv4Address

from core.lan_protocol import (
    RAZER_OFF,
    RAZER_ON,
    SCAN,
    STATUS,
    Discovery,
    Intent,
    LightState,
    decode_response,
    encode_frames,
    encode_intent,
    encode_razer_colours,
)


class TestLanProtocol(unittest.TestCase):
    def test_scan_and_status_queries(self):
        self.assertEqual(
            json.loads(SCAN),
            {"msg": {"cmd": "scan", "data": {"account_topic": "reserve"}}},
        )
        self.assertEqual(json.loads(STATUS), {"msg": {"cmd": "devStatus", "data": {}}})

    def test_power_and_brightness(self):
        commands = [
            json.loads(packet)
            for packet in encode_intent(Intent(on=True, brightness=20))
        ]
        self.assertEqual(
            commands,
            [
                {"msg": {"cmd": "turn", "data": {"value": 1}}},
                {"msg": {"cmd": "brightness", "data": {"value": 20}}},
            ],
        )
        (off,) = encode_intent(Intent(on=False))
        self.assertEqual(
            json.loads(off), {"msg": {"cmd": "turn", "data": {"value": 0}}}
        )

    def test_rgb_and_white(self):
        (rgb,) = encode_intent(Intent(on=True, rgb=(0, 12, 8)), needs_power=False)
        (white,) = encode_intent(Intent(on=True, kelvin=7200), needs_power=False)
        self.assertEqual(
            json.loads(rgb),
            {
                "msg": {
                    "cmd": "colorwc",
                    "data": {"color": {"r": 0, "g": 12, "b": 8}, "colorTemInKelvin": 0},
                }
            },
        )
        self.assertEqual(
            json.loads(white),
            {
                "msg": {
                    "cmd": "colorwc",
                    "data": {
                        "color": {"r": 0, "g": 0, "b": 0},
                        "colorTemInKelvin": 7200,
                    },
                }
            },
        )

    def test_discovery_and_firmware(self):
        reply = b'{"msg":{"cmd":"scan","data":{"ip":"192.168.1.23","device":"1F:80:C5:32:32:36:72:4E","sku":"H60A6","wifiVersionSoft":"1.00.49"}}}'
        self.assertEqual(
            decode_response(reply),
            Discovery(
                "1F:80:C5:32:32:36:72:4E",
                "H60A6",
                IPv4Address("192.168.1.23"),
                "1.00.49",
            ),
        )

    def test_status_from_govee_guide(self):
        reply = b'{"msg":{"cmd":"devStatus","data":{"onOff":1,"brightness":100,"color":{"r":255,"g":0,"b":0},"colorTemInKelvin":7200}}}'
        self.assertEqual(
            decode_response(reply), LightState(True, 100, (255, 0, 0), 7200)
        )

    def test_hostile_datagrams(self):
        cases = [
            b"\xff",
            b"{}x",
            b" " * 4097,
            b"[" * 1500 + b"]" * 1500,
            b'{"msg":{"cmd":"devStatus","data":[]}}',
            b'{"msg":{"cmd":"devStatus","data":{"onOff":true,"brightness":100,"color":{"r":255,"g":0,"b":0},"colorTemInKelvin":7200}}}',
            b'{"msg":{"cmd":"scan","data":{"ip":"8.8.8.8","device":"1F:80:C5:32:32:36:72:4E","sku":"H60A6"}}}',
        ]
        for packet in cases:
            with self.subTest(packet=packet[:100]):
                self.assertIsNone(decode_response(packet))

    def test_pass_through_carries_frames_in_order(self):
        first, second = bytes(range(20)), bytes([0x33, 5, 4] + [0] * 17)
        message = json.loads(encode_frames((first, second)))["msg"]
        self.assertEqual(message["cmd"], "ptReal")
        self.assertEqual(
            [base64.b64decode(c) for c in message["data"]["command"]], [first, second]
        )

    def test_pass_through_refuses_what_the_light_cannot_read(self):
        for frames in ((), (bytes(19),), (bytes(20), bytes(21)), (bytes(20),) * 200):
            with self.subTest(count=len(frames)):
                with self.assertRaises(ValueError):
                    encode_frames(frames)

    def razer(self, packet):
        message = json.loads(packet)["msg"]
        self.assertEqual(message["cmd"], "razer")
        return base64.b64decode(message["data"]["pt"]).hex()

    def test_stream_start_and_end_are_what_the_strip_took(self):
        # Sent to the H612F by hand on 2026-12-17.
        self.assertEqual(self.razer(RAZER_ON), "bb0001b1010a")
        self.assertEqual(self.razer(RAZER_OFF), "bb0001b1000b")

    def test_a_streamed_picture(self):
        self.assertEqual(
            self.razer(encode_razer_colours(((1, 2, 3),), blend=True)),
            "bb0005b001010102030e",  # checksum worked by hand
        )
        self.assertTrue(
            self.razer(encode_razer_colours(((255, 0, 0),) * 10)).startswith(
                "bb0020b0000a" + "ff0000" * 10
            )
        )

    def test_a_picture_the_strip_cannot_show_is_refused(self):
        for colours in (
            (),
            ((0, 0, 0),) * 11,
            ((256, 0, 0),),
            ((0, 0),),
            ((0, 0, 1.0),),
        ):
            with self.subTest(colours=colours):
                with self.assertRaises(ValueError):
                    encode_razer_colours(colours)
