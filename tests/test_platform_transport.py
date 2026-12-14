# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the Platform API HTTP request boundary without external connectivity."""

from unittest.mock import MagicMock

import pytest
from aiohttp import ClientError

from custom_components.govee_ultimate.core.platform_api import PlatformError
from custom_components.govee_ultimate.transports.platform_api import (
    MAX_RESPONSE_BYTES,
    platform_catalogue,
)


def _session(status, chunks=()):
    async def response_chunks(_):
        for chunk in chunks:
            yield chunk

    session = MagicMock()
    response = MagicMock()
    session.request.return_value.__aenter__.return_value = response
    response.status = status
    response.content.iter_chunked.side_effect = response_chunks
    return session


async def test_only_fixed_https_origin_receives_key():
    session = _session(200, (b'{"code":200,"data":[]}',))
    assert await platform_catalogue(session, "test-only").devices() == ()

    args, kwargs = session.request.call_args
    assert args == ("GET", "https://openapi.api.govee.com/router/api/v1/user/devices")
    assert kwargs["headers"] == {"Govee-API-Key": "test-only"}
    assert kwargs["allow_redirects"] is False
    assert kwargs["timeout"].total == 10


async def test_redirect_replies_fail_without_a_second_request():
    session = _session(302)
    with pytest.raises(PlatformError, match="unsuccessful response"):
        await platform_catalogue(session, "test-only").devices()
    session.request.assert_called_once()


async def test_oversized_response_fails_before_json_parse():
    session = _session(200, (bytes(65536),) * (MAX_RESPONSE_BYTES // 65536 + 1))
    with pytest.raises(PlatformError, match="response is too large"):
        await platform_catalogue(session, "test-only").devices()


async def test_connection_error_does_not_expose_upstream_text():
    session = MagicMock()
    session.request.side_effect = ClientError("upstream included test-only")
    with pytest.raises(PlatformError, match="^Govee Platform API request failed$"):
        await platform_catalogue(session, "test-only").devices()
