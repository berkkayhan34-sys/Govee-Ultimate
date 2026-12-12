# SPDX-License-Identifier: GPL-3.0-or-later
"""Encode the documented community candidate for LAN RGB frame streaming."""

import base64
import json
from functools import reduce
from operator import xor

from .lan_protocol import RGB


def _datagram(command: int, payload: bytes) -> bytes:
    frame = b"\xbb" + len(payload).to_bytes(2, "big") + bytes([command]) + payload
    encoded = base64.b64encode(frame + bytes([reduce(xor, frame)])).decode("ascii")
    return json.dumps(
        {"msg": {"cmd": "razer", "data": {"pt": encoded}}},
        separators=(",", ":"),
    ).encode()


def stream_toggle(enabled: bool) -> bytes:
    """Encode the explicit enable or disable command."""
    if type(enabled) is not bool:
        raise ValueError("Invalid stream state")
    return _datagram(0xB1, bytes([enabled]))


def stream_frame(colors: tuple[RGB, ...], *, gradient: bool = False) -> bytes:
    """Encode one frame, preserving every submitted color in order."""
    if not 1 <= len(colors) <= 255 or type(gradient) is not bool:
        raise ValueError("Invalid stream frame")
    if any(
        len(color) != 3
        or any(type(channel) is not int or not 0 <= channel <= 255 for channel in color)
        for color in colors
    ):
        raise ValueError("Invalid RGB color")
    channels = bytes(channel for color in colors for channel in color)
    return _datagram(0xB0, bytes([gradient, len(colors)]) + channels)
