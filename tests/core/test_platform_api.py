# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the Platform API catalogue independently of Home Assistant."""

import asyncio
import unittest
from unittest.mock import AsyncMock
from uuid import UUID

from core.platform_api import (
    DiyScene,
    FactoryScene,
    InvalidKey,
    PlatformCatalogue,
    PlatformError,
    RateLimited,
    checked_music_value,
    light_toggles,
    music_controls,
    music_fields,
    music_options,
    segment_controls,
    snapshots,
)

DEVICE = "00:00:00:00:00:00:00:01"


def test_music_controls_only_include_representable_settings():
    fields = {
        "sensitivity": {"dataType": "INTEGER", "range": {"min": 10, "max": 120}},
        "autoColor": {"dataType": "ENUM", "options": [{"value": 1}, {"value": 9}]},
        "rgb": {"dataType": "INTEGER", "range": {"min": 0, "max": 0xFFFFFF}},
    }
    assert music_controls(fields) == {
        "sensitivity": {"min": 10, "max": 100},
        "auto_color": [1],
        "rgb": True,
    }
    assert music_controls({**fields, "extra": {"required": True}}) is None


class PlatformCatalogueTests(unittest.IsolatedAsyncioTestCase):
    def test_segment_ranges_and_toggles_use_device_definitions(self):
        brightness = {
            "type": "devices.capabilities.segment_color_setting",
            "instance": "segmentedBrightness",
            "parameters": {
                "dataType": "STRUCT",
                "fields": [
                    {
                        "fieldName": "segment",
                        "dataType": "Array",
                        "elementType": "INTEGER",
                        "elementRange": {"min": 0, "max": 10},
                        "size": {"min": 1, "max": 11},
                        "required": True,
                    },
                    {
                        "fieldName": "brightness",
                        "dataType": "INTEGER",
                        "range": {"min": 0, "max": 100, "precision": 1},
                        "required": True,
                    },
                ],
            },
        }
        toggle = {
            "type": "devices.capabilities.toggle",
            "instance": "backgroundLightToggle",
            "parameters": {
                "dataType": "ENUM",
                "options": [{"name": "on", "value": 1}, {"name": "off", "value": 0}],
            },
        }
        self.assertEqual(
            segment_controls([brightness, toggle]),
            {
                "brightness": {
                    "segments": list(range(11)),
                    "min_selected": 1,
                    "max_selected": 11,
                    "min_value": 0,
                    "max_value": 100,
                }
            },
        )
        self.assertEqual(light_toggles([brightness, toggle]), ["backgroundLightToggle"])
        self.assertEqual(segment_controls([brightness, brightness]), {})
        brightness["parameters"]["fields"][0]["elementRange"]["max"] = 10**9
        self.assertEqual(segment_controls([brightness]), {})
        self.assertEqual(light_toggles([toggle, toggle]), [])

    async def test_segment_control_uses_the_documented_payload(self):
        async def request(method, path, body):
            self.assertEqual((method, path), ("POST", "/router/api/v1/device/control"))
            self.assertEqual(
                body["payload"],
                {
                    "sku": "H80A4",
                    "device": DEVICE,
                    "capability": {
                        "type": "devices.capabilities.segment_color_setting",
                        "instance": "segmentedBrightness",
                        "value": {"segment": [0, 10], "brightness": 50},
                    },
                },
            )
            return 200, {"requestId": body["requestId"], "code": 200}

        await PlatformCatalogue(request).set_segments(
            "H80A4", DEVICE, "brightness", [0, 10], 50
        )

    async def test_diy_documented_response(self):
        async def request(method, path, body):
            self.assertEqual(
                (method, path), ("POST", "/router/api/v1/device/diy-scenes")
            )
            self.assertEqual(body["payload"], {"device": DEVICE, "sku": "H618E"})
            self.assertEqual(UUID(body["requestId"]).version, 4)
            return 200, {
                "requestId": body["requestId"],
                "code": 200,
                "payload": {
                    "sku": "H618E",
                    "device": DEVICE,
                    "capabilities": [
                        {
                            "type": "devices.capabilities.diy_color_setting",
                            "instance": "diyScene",
                            "parameters": {
                                "dataType": "ENUM",
                                "options": [
                                    {"name": "Xmas lights 2", "value": 8216931}
                                ],
                            },
                        }
                    ],
                },
            }

        catalogue = PlatformCatalogue(request)
        self.assertEqual(
            await catalogue.diy_scenes("H618E", DEVICE),
            (DiyScene("Xmas lights 2", 8216931),),
        )

    async def test_wrong_request_is_not_accepted(self):
        request = AsyncMock(return_value=(200, {"code": 200, "requestId": "stale"}))
        with self.assertRaisesRegex(PlatformError, "did not match"):
            await PlatformCatalogue(request).diy_scenes("H618E", DEVICE)

    async def test_rate_limit_is_account_wide_and_has_no_backlog(self):
        now = 0.0
        request = AsyncMock(side_effect=[(429, None), (200, {"code": 200, "data": []})])
        catalogue = PlatformCatalogue(request, clock=lambda: now)

        with self.assertRaises(RateLimited):
            await catalogue.devices()
        now = 59.9
        with self.assertRaises(RateLimited):
            await catalogue.diy_scenes("H618E", DEVICE)
        now = 60.0
        self.assertEqual(await catalogue.devices(), ())
        now = 61.9
        with self.assertRaises(RateLimited):
            await catalogue.devices()
        self.assertEqual(request.await_count, 2)

    async def test_parallel_requests_are_rejected(self):
        entered = asyncio.Event()
        resume = asyncio.Event()

        async def request(*_):
            entered.set()
            await resume.wait()
            return 200, {"code": 200, "data": []}

        catalogue = PlatformCatalogue(request)
        async with asyncio.TaskGroup() as group:
            group.create_task(catalogue.devices())
            await entered.wait()
            with self.assertRaises(RateLimited):
                await catalogue.devices()
            resume.set()

    async def test_key_error_does_not_include_upstream_message(self):
        request = AsyncMock(return_value=(200, {"code": 401, "msg": "secret value"}))
        with self.assertRaisesRegex(
            InvalidKey, "^Govee Platform API rejected the configured key$"
        ):
            await PlatformCatalogue(request).devices()

    async def test_diy_activation_uses_dynamic_scene_control(self):
        async def request(method, path, body):
            self.assertEqual((method, path), ("POST", "/router/api/v1/device/control"))
            self.assertEqual(
                body["payload"],
                {
                    "sku": "H618E",
                    "device": DEVICE,
                    "capability": {
                        "type": "devices.capabilities.dynamic_scene",
                        "instance": "diyScene",
                        "value": 8216931,
                    },
                },
            )
            return 200, {"requestId": body["requestId"], "code": 200}

        await PlatformCatalogue(request).activate_diy_scene(
            "H618E", DEVICE, DiyScene("Xmas lights 2", 8216931)
        )


class CloudFeaturesTests(unittest.IsolatedAsyncioTestCase):
    async def test_factory_scene_reuses_the_advertised_pair_without_speed_override(
        self,
    ):
        now = 0
        calls = []

        async def request(method, path, body):
            calls.append((method, path, body["payload"]))
            response = {"requestId": body["requestId"], "code": 200}
            if path == "/router/api/v1/device/scenes":
                response["payload"] = {
                    "sku": "H60A6",
                    "device": DEVICE,
                    "capabilities": [
                        {
                            "type": "devices.capabilities.dynamic_scene",
                            "instance": "lightScene",
                            "parameters": {
                                "dataType": "ENUM",
                                "options": [
                                    {
                                        "name": "Rainbow",
                                        "value": {"id": 3858, "paramId": 4285},
                                    },
                                    {
                                        "name": "Invalid",
                                        "value": {"id": True, "paramId": 4285},
                                    },
                                ],
                            },
                        }
                    ],
                }
            return 200, response

        catalogue = PlatformCatalogue(request, clock=lambda: now)
        scenes = await catalogue.factory_scenes("H60A6", DEVICE)
        assert scenes == (FactoryScene("Rainbow", 3858, 4285),)
        now = 2
        await catalogue.activate_factory_scene("H60A6", DEVICE, scenes[0])
        assert calls == [
            (
                "POST",
                "/router/api/v1/device/scenes",
                {"sku": "H60A6", "device": DEVICE},
            ),
            (
                "POST",
                "/router/api/v1/device/control",
                {
                    "sku": "H60A6",
                    "device": DEVICE,
                    "capability": {
                        "type": "devices.capabilities.dynamic_scene",
                        "instance": "lightScene",
                        "value": {"id": 3858, "paramId": 4285},
                    },
                },
            ),
        ]

    async def test_control_payloads_for_snapshot_and_music(self):
        sent = []

        async def request(method, path, body):
            self.assertEqual((method, path), ("POST", "/router/api/v1/device/control"))
            sent.append(body["payload"]["capability"])
            return 200, {"requestId": body["requestId"], "code": 200}

        await PlatformCatalogue(request).activate_scene(
            "H612F", DEVICE, "snapshot", DiyScene("Desk", 4)
        )
        await PlatformCatalogue(request).activate_music(
            "H612F", DEVICE, {"musicMode": 1, "sensitivity": 16}
        )
        self.assertEqual(
            sent,
            [
                {
                    "type": "devices.capabilities.dynamic_scene",
                    "instance": "snapshot",
                    "value": 4,
                },
                {
                    "type": "devices.capabilities.music_setting",
                    "instance": "musicMode",
                    "value": {"musicMode": 1, "sensitivity": 16},
                },
            ],
        )

    def test_only_advertised_settings_and_no_fabricated_snapshots(self):
        capabilities = [
            {
                "type": "devices.capabilities.music_setting",
                "instance": "musicMode",
                "parameters": {
                    "dataType": "STRUCT",
                    "fields": [
                        {
                            "fieldName": "musicMode",
                            "dataType": "ENUM",
                            "required": True,
                            "options": [{"name": "Rhythm", "value": 1}],
                        },
                        {
                            "fieldName": "sensitivity",
                            "dataType": "INTEGER",
                            "required": True,
                            "range": {"min": 10, "max": 70},
                        },
                    ],
                },
            }
        ]
        fields = music_fields(capabilities)
        self.assertEqual(snapshots(capabilities), ())
        self.assertEqual(music_options(fields), {1: "Rhythm"})
        self.assertEqual(
            checked_music_value(fields, {"musicMode": 1, "sensitivity": 16}),
            {"musicMode": 1, "sensitivity": 16},
        )
        for invalid in (
            {"musicMode": 0, "sensitivity": 16},
            {"musicMode": 1},
            {"musicMode": 1, "sensitivity": 100},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                checked_music_value(fields, invalid)
