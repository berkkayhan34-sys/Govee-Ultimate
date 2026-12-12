# SPDX-License-Identifier: GPL-3.0-or-later
"""Platform API discovery, DIY catalogue and activation."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from .lan_protocol import DEVICE_ID, SKU

DEVICES_PATH = "/router/api/v1/user/devices"
DIY_PATH = "/router/api/v1/device/diy-scenes"
CONTROL_PATH = "/router/api/v1/device/control"
REQUEST_INTERVAL = 2.0
RATE_LIMIT_COOLDOWN = 60.0

type Request = Callable[[str, str, dict | None], Awaitable[tuple[int, object]]]


class PlatformError(Exception):
    """A response that callers can report without exposing upstream details."""


class InvalidKey(PlatformError):
    """The Platform API rejected the configured key."""


class RateLimited(PlatformError):
    """The account is in cooldown or has no local request budget."""


@dataclass(frozen=True, slots=True)
class DiyScene:
    """A DIY scene identifier as published for one device."""

    name: str
    value: int


class PlatformCatalogue:
    """List one account's devices and scenes without retrying requests."""

    def __init__(
        self, request: Request, *, clock: Callable[[], float] = monotonic
    ) -> None:
        self._request = request
        self._clock = clock
        self._next_request = float("-inf")
        self._busy = False

    async def _fetch(self, method: str, path: str, payload: dict | None) -> dict:
        now = self._clock()
        if self._busy or now < self._next_request:
            raise RateLimited("Govee Platform API request budget is exhausted")
        self._busy = True
        self._next_request = now + REQUEST_INTERVAL
        try:
            status, result = await self._request(method, path, payload)
        finally:
            self._busy = False
            # Start the interval at completion to avoid bursts following transport stalls.
            self._next_request = self._clock() + REQUEST_INTERVAL

        body_status = result.get("code") if isinstance(result, dict) else None
        if status == 401 or body_status == 401:
            raise InvalidKey("Govee Platform API rejected the configured key")
        if status == 429 or body_status == 429:
            self._next_request = self._clock() + RATE_LIMIT_COOLDOWN
            raise RateLimited("Govee Platform API requested a cooldown")
        if status != 200 or body_status != 200 or not isinstance(result, dict):
            raise PlatformError("Govee Platform API returned an unsuccessful response")
        if payload is not None and result.get("requestId") != payload["requestId"]:
            raise PlatformError("Govee Platform API response did not match the request")
        return result

    async def devices(self) -> tuple[tuple[str, str], ...]:
        """Return the validated device identities advertised by the account."""
        result = await self._fetch("GET", DEVICES_PATH, None)
        if not isinstance(devices := result.get("data"), list):
            raise PlatformError("Invalid Govee Platform API device list")
        identities = []
        for device in devices:
            if isinstance(device, dict):
                sku, identity = device.get("sku"), device.get("device")
                if _valid_identity(sku, identity):
                    identities.append((sku, identity.upper()))
        return tuple(dict.fromkeys(identities))

    async def diy_scenes(self, sku: str, identity: str) -> tuple[DiyScene, ...]:
        """Read DIY names and numeric IDs without sending a control command."""
        if not _valid_identity(sku, identity):
            raise ValueError("Invalid Govee device identity")
        identity = identity.upper()
        result = await self._fetch(
            "POST",
            DIY_PATH,
            {"requestId": str(uuid4()), "payload": {"sku": sku, "device": identity}},
        )
        payload = result.get("payload")
        if (
            not isinstance(payload, dict)
            or payload.get("sku") != sku
            or payload.get("device") != identity
            or not isinstance(capabilities := payload.get("capabilities"), list)
        ):
            raise PlatformError("Invalid Govee Platform API DIY scene response")
        scenes = []
        for capability in capabilities:
            if (
                isinstance(capability, dict)
                and capability.get("instance") == "diyScene"
                and isinstance(parameters := capability.get("parameters"), dict)
                and parameters.get("dataType") == "ENUM"
                and isinstance(options := parameters.get("options"), list)
            ):
                for option in options:
                    if (
                        isinstance(option, dict)
                        and isinstance(name := option.get("name"), str)
                        and 0 < len(name) <= 256
                        and type(value := option.get("value")) is int
                        and 0 <= value <= 2**63 - 1
                    ):
                        scenes.append(DiyScene(name, value))
        return tuple(dict.fromkeys(scenes))

    async def activate_diy_scene(
        self, sku: str, identity: str, scene: DiyScene
    ) -> None:
        """Apply a scene previously returned by this device's DIY catalogue."""
        if not _valid_identity(sku, identity):
            raise ValueError("Invalid Govee device identity")
        if type(scene.value) is not int or not 0 <= scene.value <= 2**63 - 1:
            raise ValueError("Invalid Govee DIY scene identifier")
        await self._fetch(
            "POST",
            CONTROL_PATH,
            {
                "requestId": str(uuid4()),
                "payload": {
                    "sku": sku,
                    "device": identity.upper(),
                    "capability": {
                        "type": "devices.capabilities.dynamic_scene",
                        "instance": "diyScene",
                        "value": scene.value,
                    },
                },
            },
        )


def _valid_identity(sku: object, identity: object) -> bool:
    return (
        isinstance(sku, str)
        and SKU.fullmatch(sku) is not None
        and isinstance(identity, str)
        and DEVICE_ID.fullmatch(identity) is not None
    )
