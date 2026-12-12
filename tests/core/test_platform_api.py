# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the Platform API catalogue independently of Home Assistant."""

import asyncio
import unittest
from unittest.mock import AsyncMock
from uuid import UUID

from core.platform_api import (
    DiyScene,
    InvalidKey,
    PlatformCatalogue,
    PlatformError,
    RateLimited,
)

DEVICE = "00:00:00:00:00:00:00:01"


class PlatformCatalogueTests(unittest.IsolatedAsyncioTestCase):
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
