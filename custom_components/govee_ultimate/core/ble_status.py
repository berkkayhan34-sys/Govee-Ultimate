# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode the H60A6 multi-packet Bluetooth status response."""

from dataclasses import dataclass

from .lan_protocol import RGB

_STATUS_REPLY = b"\x03\x00"
_RING_GROUPS = (1, 2, 3)
_CENTER_GROUP = 4

Segment = tuple[int, RGB]


@dataclass(frozen=True)
class FixtureStatus:
    is_on: bool
    brightness: int
    color_temp_kelvin: int
    rgb: RGB
    scene_code: int | None
    static_rgb: bool
    ring_segments: tuple[Segment, ...]
    center_on: bool | None
    center_rgb: RGB | None


def _status_payload(frames: list[bytes]) -> bytes | None:
    parts: list[bytes] = []
    count = final_size = 0
    for frame in frames:
        if len(frame) != 20 or frame[0] != 0xAC:
            continue
        index = frame[1]
        if index == 0:
            if frame[5:7] != _STATUS_REPLY:
                continue
            if parts:
                return None  # Never splice two responses together.
            count, final_size = int.from_bytes(frame[2:4], "little"), frame[4]
            if not 1 <= count <= 256 or final_size > (12 if count == 1 else 17):
                return None
            if count == 1:
                return frame[7 : 7 + final_size]
            parts.append(frame[7:19])
        elif parts:
            final = len(parts) == count - 1
            if index != len(parts) and not (index == 0xFF and final):
                continue
            if final:
                parts.append(frame[2 : 2 + final_size])
                return b"".join(parts)
            parts.append(frame[2:19])
    return None


def parse_fixture_status(frames: list[bytes]) -> FixtureStatus | None:
    """Return a single current observation, with empty segments if a group is absent."""
    payload = _status_payload(frames)
    if payload is None:
        return None

    fields: dict[int, bytes] = {}
    groups: dict[int, tuple[Segment, ...]] = {}
    offset = 0
    while offset + 2 <= len(payload):
        tag, size = payload[offset : offset + 2]
        start = offset + 2
        offset = start + size
        if offset > len(payload):
            return None
        value = payload[start:offset]
        if tag in (0x01, 0x04, 0x05, 0x30):
            if fields.setdefault(tag, value) != value:
                return None
        elif tag == 0xA5 and value and 1 <= value[0] <= _CENTER_GROUP:
            group = value[0]
            if size != (5 if group == _CENTER_GROUP else 17):
                return None
            records = tuple(
                (level, (red, green, blue))
                for level, red, green, blue in zip(
                    value[1::4], value[2::4], value[3::4], value[4::4], strict=True
                )
            )
            if any(level > 100 for level, _ in records):
                return None
            if groups.setdefault(group, records) != records:
                return None

    power, level = fields.get(0x01, b""), fields.get(0x04, b"")
    if offset != len(payload) or not power or not level or level[0] > 100:
        return None
    mode = fields.get(0x05, b"")
    kelvin = (
        int.from_bytes(mode[2:4], "big")
        if mode[:1] == b"\x15" and len(mode) >= 4
        else 0
    )
    scene = (
        int.from_bytes(mode[1:3], "little")
        if mode[:1] == b"\x04" and len(mode) >= 3
        else None
    )
    ring = (
        tuple(segment for group in _RING_GROUPS for segment in groups[group])
        if groups.keys() >= set(_RING_GROUPS)
        else ()
    )
    center = groups.get(_CENTER_GROUP, ())
    center_rgb = center[0][1] if center else None
    zones = fields.get(0x30, b"")
    return FixtureStatus(
        is_on=bool(power[0]),
        brightness=level[0],
        color_temp_kelvin=kelvin,
        rgb=center_rgb or (ring[0][1] if ring else (255, 255, 255)),
        scene_code=scene,
        static_rgb=len(mode) >= 4 and mode[0] == 0x15 and kelvin == 0,
        ring_segments=ring,
        center_on=bool(zones[0] & 1) if len(zones) >= 2 else None,
        center_rgb=center_rgb,
    )
