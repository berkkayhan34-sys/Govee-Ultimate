# SPDX-License-Identifier: GPL-3.0-or-later
"""Encode and decode the documented Govee LAN API, its Bluetooth pass-through (``ptReal``)
and its live colour stream (``razer``)."""

import base64
import json
import re
from dataclasses import dataclass
from ipaddress import IPv4Address

DISCOVERY_TARGET = ("239.255.255.250", 4001)
CLIENT_PORT = 4002
DEVICE_PORT = 4003
MAX_DATAGRAM_BYTES = 4096
MIN_KELVIN = 2000
MAX_KELVIN = 9000
DEVICE_ID = re.compile(r"(?:[0-9A-Fa-f]{2}:){7}[0-9A-Fa-f]{2}")
SKU = re.compile(r"H[0-9A-Z]{4}")
WIFI_VERSION = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,3}){2}")

type RGB = tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class Discovery:
    """Identity advertised by a local device."""

    device_id: str
    sku: str
    host: IPv4Address
    wifi_version: str | None = None


@dataclass(frozen=True, slots=True)
class LightState:
    """State reported by a Govee light."""

    on: bool
    brightness: int
    rgb: RGB
    kelvin: int


@dataclass(frozen=True, slots=True)
class Intent:
    """The absolute fields a caller wants to change."""

    on: bool
    brightness: int | None = None
    rgb: RGB | None = None
    kelvin: int | None = None

    def __post_init__(self) -> None:
        if type(self.on) is not bool:
            raise ValueError("Invalid power state")
        if self.brightness is not None and not _integer(self.brightness, 1, 100):
            raise ValueError("Invalid brightness")
        if self.rgb is not None and (
            len(self.rgb) != 3 or not all(_integer(value, 0, 255) for value in self.rgb)
        ):
            raise ValueError("Invalid RGB color")
        if self.kelvin is not None and not _integer(
            self.kelvin, MIN_KELVIN, MAX_KELVIN
        ):
            raise ValueError("Invalid color temperature")
        if self.kelvin is not None and self.rgb is not None:
            raise ValueError("Choose either RGB or color temperature")
        if not self.on and any(
            value is not None for value in (self.brightness, self.rgb, self.kelvin)
        ):
            raise ValueError("Power-off only accepts a power state")

    def matches(self, state: LightState) -> bool:
        """Compare the fields changed by this exact operation."""
        return (
            self.on == state.on
            and (self.brightness is None or self.brightness == state.brightness)
            and (self.rgb is None or (self.rgb == state.rgb and state.kelvin == 0))
            and (self.kelvin is None or self.kelvin == state.kelvin)
        )


def _message(cmd: str, data: dict[str, object]) -> bytes:
    return json.dumps(
        {"msg": {"cmd": cmd, "data": data}}, separators=(",", ":")
    ).encode()


SCAN = _message("scan", {"account_topic": "reserve"})
STATUS = _message("devStatus", {})


def encode_intent(intent: Intent, *, needs_power: bool = True) -> tuple[bytes, ...]:
    """Encode the specified changes in device command order."""
    packets = []
    if needs_power:
        packets.append(_message("turn", {"value": int(intent.on)}))
    if intent.brightness is not None:
        packets.append(_message("brightness", {"value": intent.brightness}))
    if intent.rgb is not None or intent.kelvin is not None:
        rgb = intent.rgb if intent.rgb is not None else (0, 0, 0)
        packets.append(
            _message(
                "colorwc",
                {
                    "color": dict(zip("rgb", rgb, strict=True)),
                    "colorTemInKelvin": intent.kelvin or 0,
                },
            )
        )
    return tuple(packets)


BLE_FRAME_BYTES = 20


def encode_frames(frames: tuple[bytes, ...]) -> bytes:
    """Wrap Bluetooth-format command frames for the LAN pass-through (``ptReal``).

    The light runs them as if written over Bluetooth, in order. Each is one
    20-byte frame; the whole datagram must fit what the light reads.
    """
    if not frames or any(len(frame) != BLE_FRAME_BYTES for frame in frames):
        raise ValueError("Pass-through frames must be 20 bytes each")
    packet = _message(
        "ptReal", {"command": [base64.b64encode(frame).decode() for frame in frames]}
    )
    if len(packet) > MAX_DATAGRAM_BYTES:
        raise ValueError("Too many pass-through frames for one datagram")
    return packet


RAZER_MAX_COLOURS = 10  # the H612F shows white or nothing for 15 or 20


def _razer(command: int, payload: bytes) -> bytes:
    body = bytes((0xBB, len(payload) >> 8, len(payload) & 0xFF, command)) + payload
    checksum = 0
    for byte in body:
        checksum ^= byte
    frame = body + bytes((checksum,))
    return _message("razer", {"pt": base64.b64encode(frame).decode()})


# The light shows streamed colours only between these two, then returns to
# what it showed before.
RAZER_ON = _razer(0xB1, b"\x01")
RAZER_OFF = _razer(0xB1, b"\x00")


def encode_razer_colours(colours: tuple[RGB, ...], *, blend: bool = False) -> bytes:
    """One streamed picture: the colours laid out evenly from the strip's start to its end.

    With ``blend`` the light shades between neighbouring colours; without it
    each colour is a block.
    """
    if not 1 <= len(colours) <= RAZER_MAX_COLOURS or not all(
        len(colour) == 3 and all(_integer(value, 0, 255) for value in colour)
        for colour in colours
    ):
        raise ValueError(f"A streamed picture is 1 to {RAZER_MAX_COLOURS} RGB colours")
    payload = bytes((int(blend), len(colours))) + bytes(
        value for colour in colours for value in colour
    )
    return _razer(0xB0, payload)


def _integer(value: object, minimum: int, maximum: int) -> bool:
    return type(value) is int and minimum <= value <= maximum


def decode_response(packet: bytes) -> Discovery | LightState | None:
    """Reject malformed, unsupported or oversized UDP responses."""
    if not packet or len(packet) > MAX_DATAGRAM_BYTES:
        return None

    try:
        envelope = json.loads(packet.decode("utf-8"))
    except UnicodeError, ValueError, RecursionError:
        return None

    if not isinstance(envelope, dict) or not isinstance(
        message := envelope.get("msg"), dict
    ):
        return None
    if not isinstance(data := message.get("data"), dict):
        return None

    match message.get("cmd"):
        case "scan":
            return _decode_discovery(data)
        case "devStatus":
            return _decode_state(data)
        case _:
            return None


def _decode_discovery(data: dict) -> Discovery | None:
    device_id, sku, host = (data.get(key) for key in ("device", "sku", "ip"))
    if not isinstance(device_id, str) or not DEVICE_ID.fullmatch(device_id):
        return None
    if not isinstance(sku, str) or not SKU.fullmatch(sku) or not isinstance(host, str):
        return None
    try:
        address = IPv4Address(host)
    except ValueError:
        return None
    if (
        address.is_multicast
        or address.is_unspecified
        or address.is_reserved
        or address.is_global
    ):
        return None
    wifi_version = data.get("wifiVersionSoft")
    return Discovery(
        device_id.upper(),
        sku,
        address,
        wifi_version
        if isinstance(wifi_version, str) and WIFI_VERSION.fullmatch(wifi_version)
        else None,
    )


def _decode_state(data: dict) -> LightState | None:
    power, brightness, kelvin = (
        data.get(key) for key in ("onOff", "brightness", "colorTemInKelvin")
    )
    if not _integer(power, 0, 1) or not _integer(brightness, 1, 100):
        return None
    if not _integer(kelvin, 0, MAX_KELVIN) or 0 < kelvin < MIN_KELVIN:
        return None
    if not isinstance(color := data.get("color"), dict):
        return None
    red, green, blue = (color.get(key) for key in "rgb")
    if not all(_integer(channel, 0, 255) for channel in (red, green, blue)):
        return None
    return LightState(bool(power), brightness, (red, green, blue), kelvin)
