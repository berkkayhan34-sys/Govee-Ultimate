# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent JSON vectors from Govee's browser-rendered LAN guide."""

import json
import unittest
from ipaddress import IPv4Address

from core.lan_protocol import (
    SCAN,
    STATUS,
    Discovery,
    Intent,
    LightState,
    decode_response,
    encode_intent,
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
