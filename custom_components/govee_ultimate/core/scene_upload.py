# SPDX-License-Identifier: GPL-3.0-or-later
"""Send the legacy H60A6 scene sequence through an authenticated writer."""

import asyncio
from collections.abc import Awaitable, Callable

from .ble_protocol import legacy_scene

FRAME_INTERVAL = 0.015
ACTIVATION_DELAY = 0.22


async def upload_legacy_scene(
    code: int, parameters: bytes, write: Callable[[bytes], Awaitable[None]]
) -> None:
    """Send one upload without retrying or activating after a failed write.

    The owner serializes writes and supplies the session's encrypted,
    time-bounded writer. Successful writes do not confirm device playback.
    """
    *frames, activation = legacy_scene(code, parameters)
    for index, frame in enumerate(frames):
        if index:
            await asyncio.sleep(FRAME_INTERVAL)
        await write(frame)
    await asyncio.sleep(ACTIVATION_DELAY)
    await write(activation)
