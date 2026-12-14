# SPDX-License-Identifier: GPL-3.0-or-later
"""Plaintext command framing for the H60A6 Bluetooth profile."""

from functools import reduce
from operator import xor

from .lan_protocol import RGB

RING_MASK = 0x0FFF
CENTER_MASK = 0x1000
FIXTURE_MASK = RING_MASK | CENTER_MASK
MAX_SCENE_BYTES = 4096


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


def ring_brightness(mask: int, percent: int) -> bytes:
    """Encode a brightness-only command for selected H60A6 ring positions."""
    if type(mask) is not int or not 1 <= mask <= RING_MASK:
        raise ValueError("Invalid H60A6 ring mask")
    if type(percent) is not int or not 1 <= percent <= 100:
        raise ValueError("Ring brightness must be from 1 to 100")
    return _frame(b"\x33\x05\x15\x02" + bytes([percent]) + mask.to_bytes(2, "little"))


def legacy_scene(code: int, parameters: bytes) -> tuple[bytes, ...]:
    """Encode a legacy length-tagged A3 upload followed by its activation frame."""
    activation = _scene_activation(code)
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
    frames.append(activation)
    return tuple(frames)


def h60a6_scene(code: int, parameters: bytes) -> tuple[bytes, ...]:
    """Activate a built-in scene or upload its A3/A4 catalogue parameters."""
    if parameters == b"":
        return (_scene_activation(code),)
    if not 3 <= len(parameters) <= MAX_SCENE_BYTES or parameters[0] not in (0x50, 0x58):
        raise ValueError("Invalid H60A6 scene parameters")
    if int.from_bytes(parameters[1:3], "little") == len(parameters) - 3:
        return legacy_scene(code, parameters)
    if parameters[1] != 0x20:
        raise ValueError("Unsupported H60A6 scene header")

    payload = bytes([0x58]) + parameters[1:]
    chunks = [payload[start : start + 240] for start in range(237, len(payload), 240)]
    if not chunks:
        chunks.append(b"")
    packet_count = len(chunks) + 1
    initial = b"\xa4\x00\x00\x01" + packet_count.to_bytes(2, "little")
    packets = [_checksum(initial + payload[:237])]
    for index, chunk in enumerate(chunks, start=1):
        sequence = 0xFFFF if index == len(chunks) else index
        packets.append(_checksum(b"\xa4" + sequence.to_bytes(2, "little") + chunk))
    return (*packets, _scene_activation(code))


def _scene_activation(code: int) -> bytes:
    if type(code) is not int or not 0 <= code <= 0xFFFF:
        raise ValueError("Invalid BLE scene code")
    return _frame(b"\x33\x05\x04" + code.to_bytes(2, "little"))


def _checksum(payload: bytes) -> bytes:
    return payload + bytes([reduce(xor, payload)])


def _frame(payload: bytes) -> bytes:
    return _checksum(payload.ljust(19, b"\0"))
