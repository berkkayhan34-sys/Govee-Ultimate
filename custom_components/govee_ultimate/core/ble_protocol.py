# SPDX-License-Identifier: GPL-3.0-or-later
"""Plaintext command framing for the H60A6 Bluetooth profile."""

from functools import reduce
from operator import xor

from .lan_protocol import RGB

RING_MASK = 0x0FFF
CENTER_MASK = 0x1000
FIXTURE_MASK = RING_MASK | CENTER_MASK


def segment_color(mask: int, rgb: RGB) -> bytes:
    """Encode the plaintext RGB packet before session encryption."""
    if type(mask) is not int or not 1 <= mask <= FIXTURE_MASK:
        raise ValueError("Invalid H60A6 segment mask")
    if len(rgb) != 3 or any(
        type(channel) is not int or not 0 <= channel <= 255 for channel in rgb
    ):
        raise ValueError("Invalid RGB color")
    payload = b"\x33\x05\x15\x01" + bytes(rgb) + bytes(5) + mask.to_bytes(2, "little")
    return _frame(payload)


def legacy_scene(code: int, parameters: bytes) -> tuple[bytes, ...]:
    """Encode a legacy length-tagged A3 upload followed by its activation frame."""
    if type(code) is not int or not 0 <= code <= 0xFFFF:
        raise ValueError("Invalid BLE scene code")
    if (
        not 3 <= len(parameters) <= 15 + 254 * 17
        or parameters[0] not in (0x50, 0x58)
        or int.from_bytes(parameters[1:3], "little") != len(parameters) - 3
    ):
        raise ValueError("Unsupported legacy BLE scene parameters")

    data = b"\x58" + parameters[1:]
    tails = tuple(data[offset : offset + 17] for offset in range(15, len(data), 17))
    first = _frame(bytes([0xA3, 0, 1, 1 + len(tails)]) + data[:15])
    frames = [first]
    for index, chunk in enumerate(tails, 1):
        sequence = 0xFF if index == len(tails) else index
        frames.append(_frame(bytes([0xA3, sequence]) + chunk))
    frames.append(_frame(b"\x33\x05\x04" + code.to_bytes(2, "little")))
    return tuple(frames)


def _frame(payload: bytes) -> bytes:
    padded = payload.ljust(19, b"\0")
    return padded + bytes([reduce(xor, padded)])
