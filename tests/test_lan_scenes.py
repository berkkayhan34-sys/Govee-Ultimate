# SPDX-License-Identifier: GPL-3.0-or-later
"""The bundled scenes of the Wi-Fi lights (catalogue/lan_scenes.json) and the frames that play them."""

import base64
import json
import unittest

from core.lan_protocol import encode_frames
from lan_scenes import OFFERED, load_lan_scenes, offered

ACTIVATE = bytes([0x33, 0x05, 0x04])
UPLOAD = 0xA3


def _checksum_ok(frame: bytes) -> bool:
    check = 0
    for byte in frame[:-1]:
        check ^= byte
    return check == frame[-1]


class LanSceneTests(unittest.TestCase):
    def setUp(self):
        self.scenes = load_lan_scenes()

    def test_the_strip_has_the_govee_app_list(self):
        h612f = self.scenes["H612F"]
        self.assertEqual(len(h612f), 78)
        self.assertEqual(
            sorted({s.category for s in h612f.values()}),
            ["Emotion", "Festival", "Funny", "Life", "Natural"],
        )

    def test_the_strip_is_offered_only_the_scenes_watched_on_it(self):
        strip = offered(self.scenes)["H612F"]
        self.assertEqual(set(strip), OFFERED["H612F"])
        self.assertEqual(len(strip), 11)
        self.assertNotIn("Aurora", strip)
        self.assertEqual(
            list(strip),
            [n for n in self.scenes["H612F"] if n in OFFERED["H612F"]],
            "in the Govee app's order",
        )

    def test_every_scene_fits_one_datagram_and_ends_with_its_activation(self):
        for sku, scenes in self.scenes.items():
            for name, scene in scenes.items():
                with self.subTest(sku=sku, scene=name):
                    frames = scene.frames()
                    packet = json.loads(encode_frames(frames))["msg"]["data"]["command"]
                    self.assertEqual(
                        [base64.b64decode(c) for c in packet], list(frames)
                    )
                    *upload, activate = frames
                    self.assertTrue(all(map(_checksum_ok, frames)))
                    self.assertEqual(activate[:3], ACTIVATE)
                    self.assertEqual(
                        int.from_bytes(activate[3:5], "little"), scene.code
                    )
                    self.assertEqual(bool(upload), scene.param is not None)
                    self.assertTrue(all(f[0] == UPLOAD for f in upload))
                    if upload:
                        self.assertEqual(
                            upload[0][1], 0, "the upload starts at frame 0"
                        )
                        self.assertEqual(
                            upload[-1][1], 0xFF, "and ends with the END frame"
                        )

    def test_an_upload_carries_the_scene_data(self):
        aurora = self.scenes["H612F"]["Aurora"]
        *upload, _ = aurora.frames()
        # START: a3 00 01 <count> <comm> then the data; later frames: a3 <seq> data.
        self.assertEqual(upload[0][2], 0x01)
        self.assertEqual(upload[0][3], len(upload))
        carried = upload[0][5:19] + b"".join(f[2:19] for f in upload[1:])
        data = base64.b64decode(aurora.param)
        self.assertEqual(carried[: len(data)], data)
        self.assertFalse(carried[len(data) :].strip(b"\0"))


if __name__ == "__main__":
    unittest.main()
