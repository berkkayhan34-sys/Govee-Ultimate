# SPDX-License-Identifier: GPL-3.0-or-later
"""HTTPS boundary for the official Govee Platform API catalogue and DIY control."""

import json

from aiohttp import ClientError, ClientSession, ClientTimeout

from ..core.platform_api import (
    CONTROL_PATH,
    DEVICES_PATH,
    DIY_PATH,
    FACTORY_PATH,
    PlatformCatalogue,
    PlatformError,
)

ORIGIN = "https://openapi.api.govee.com"
TIMEOUT = ClientTimeout(total=10)
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


def platform_catalogue(session: ClientSession, api_key: str) -> PlatformCatalogue:
    """Build one catalogue using Home Assistant's existing HTTPS session."""

    async def request(
        method: str, path: str, payload: dict | None
    ) -> tuple[int, object]:
        if (method, path) not in {
            ("GET", DEVICES_PATH),
            ("POST", DIY_PATH),
            ("POST", FACTORY_PATH),
            ("POST", CONTROL_PATH),
        }:
            raise PlatformError("Unsupported Govee Platform API operation")
        try:
            async with session.request(
                method,
                ORIGIN + path,
                headers={"Govee-API-Key": api_key},
                json=payload,
                timeout=TIMEOUT,
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    return response.status, None
                body = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                        raise PlatformError("Govee Platform API response is too large")
                    body.extend(chunk)
                return response.status, json.loads(body)
        except ClientError, TimeoutError, ValueError, RecursionError:
            raise PlatformError("Govee Platform API request failed") from None

    return PlatformCatalogue(request)
