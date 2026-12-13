# SPDX-License-Identifier: GPL-3.0-or-later
"""Platform API discovery, DIY catalogue and activation."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from .lan_protocol import DEVICE_ID, SKU

DEVICES_PATH = "/router/api/v1/user/devices"
DIY_PATH = "/router/api/v1/device/diy-scenes"
FACTORY_PATH = "/router/api/v1/device/scenes"
CONTROL_PATH = "/router/api/v1/device/control"
REQUEST_INTERVAL = 2.0
RATE_LIMIT_COOLDOWN = 60.0
SEGMENT_CONTROLS = {
    "rgb": ("segmentedColorRgb", 16777215),
    "brightness": ("segmentedBrightness", 100),
}
LIGHT_TOGGLES = ("mainLightToggle", "backgroundLightToggle", "gradientToggle")
MAX_SEGMENTS = 256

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


@dataclass(frozen=True, slots=True)
class FactoryScene:
    """A factory scene and parameter ID advertised together by Govee."""

    name: str
    scene_id: int
    param_id: int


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
        return _scene_options(
            await self._scene_capabilities(DIY_PATH, sku, identity), "diyScene"
        )

    async def factory_scenes(self, sku: str, identity: str) -> tuple[FactoryScene, ...]:
        """Read the device's published native presets and their unmodified IDs."""
        capabilities = await self._scene_capabilities(FACTORY_PATH, sku, identity)
        scenes = []
        for capability in capabilities:
            if (
                not isinstance(capability, dict)
                or capability.get("type") != "devices.capabilities.dynamic_scene"
                or capability.get("instance") != "lightScene"
                or not isinstance(parameters := capability.get("parameters"), dict)
                or parameters.get("dataType") != "ENUM"
                or not isinstance(options := parameters.get("options"), list)
            ):
                continue
            for option in options:
                if (
                    isinstance(option, dict)
                    and isinstance(name := option.get("name"), str)
                    and 1 <= len(name) <= 256
                    and isinstance(value := option.get("value"), dict)
                    and _is_scene_id(scene_id := value.get("id"))
                    and _is_scene_id(param_id := value.get("paramId"))
                ):
                    scenes.append(FactoryScene(name, scene_id, param_id))
        return tuple(dict.fromkeys(scenes))

    async def _scene_capabilities(self, path: str, sku: str, identity: str) -> list:
        if not _valid_identity(sku, identity):
            raise ValueError("Invalid Govee device identity")
        identity = identity.upper()
        result = await self._fetch(
            "POST",
            path,
            {"requestId": str(uuid4()), "payload": {"sku": sku, "device": identity}},
        )
        payload = result.get("payload")
        if (
            not isinstance(payload, dict)
            or payload.get("sku") != sku
            or payload.get("device") != identity
            or not isinstance(capabilities := payload.get("capabilities"), list)
        ):
            raise PlatformError("Invalid Govee Platform API scene response")
        return capabilities

    async def device_capabilities(self, sku: str, identity: str) -> list:
        """Return one exact account device's advertised capability records."""
        if not _valid_identity(sku, identity):
            raise ValueError("Invalid Govee device identity")
        reply = await self._fetch("GET", DEVICES_PATH, None)
        devices = reply.get("data")
        if not isinstance(devices, list):
            raise PlatformError("Invalid Govee Platform API device list")
        matches = [
            device.get("capabilities")
            for device in devices
            if isinstance(device, dict)
            and device.get("sku") == sku
            and isinstance(device.get("device"), str)
            and device["device"].upper() == identity.upper()
        ]
        if len(matches) != 1 or not isinstance(matches[0], list):
            raise PlatformError("The Govee account did not advertise this light")
        return matches[0]

    async def activate_diy_scene(
        self, sku: str, identity: str, scene: DiyScene
    ) -> None:
        """Apply a scene previously returned by this device's DIY catalogue."""
        await self.activate_scene(sku, identity, "diyScene", scene)

    async def activate_scene(
        self, sku: str, identity: str, instance: str, scene: DiyScene
    ) -> None:
        """Apply a reported DIY scene or snapshot without retrying."""
        if instance not in {"diyScene", "snapshot"} or not _is_scene_id(scene.value):
            raise ValueError("Invalid Govee scene")
        await self._control(sku, identity, "dynamic_scene", instance, scene.value)

    async def activate_music(
        self, sku: str, identity: str, fields: dict[str, int]
    ) -> None:
        """Apply validated device-advertised music controls."""
        await self._control(sku, identity, "music_setting", "musicMode", fields)

    async def set_segments(
        self, sku: str, identity: str, control: str, segments: list[int], value: int
    ) -> None:
        """Send one validated segment setting with no automatic replay."""
        instance, _ = SEGMENT_CONTROLS[control]
        await self._control(
            sku,
            identity,
            "segment_color_setting",
            instance,
            {"segment": segments, control: value},
        )

    async def set_toggle(
        self, sku: str, identity: str, toggle: str, enabled: bool
    ) -> None:
        """Send an explicit setting for an advertised light toggle."""
        if toggle not in LIGHT_TOGGLES or type(enabled) is not bool:
            raise ValueError("Invalid Govee light toggle")
        await self._control(sku, identity, "toggle", toggle, int(enabled))

    async def activate_factory_scene(
        self, sku: str, identity: str, scene: FactoryScene
    ) -> None:
        """Play the original factory preset without specifying speed or RGB."""
        if not _is_scene_id(scene.scene_id) or not _is_scene_id(scene.param_id):
            raise ValueError("Invalid Govee factory scene IDs")
        await self._control(
            sku,
            identity,
            "dynamic_scene",
            "lightScene",
            {"id": scene.scene_id, "paramId": scene.param_id},
        )

    async def _control(
        self, sku: str, identity: str, kind: str, instance: str, value: int | dict
    ) -> None:
        if not _valid_identity(sku, identity):
            raise ValueError("Invalid Govee device identity")
        await self._fetch(
            "POST",
            CONTROL_PATH,
            {
                "requestId": str(uuid4()),
                "payload": {
                    "sku": sku,
                    "device": identity.upper(),
                    "capability": {
                        "type": f"devices.capabilities.{kind}",
                        "instance": instance,
                        "value": value,
                    },
                },
            },
        )


def _is_scene_id(value: object) -> bool:
    return type(value) is int and 0 <= value <= 2**63 - 1


def _scene_options(capabilities: list, instance: str) -> tuple[DiyScene, ...]:
    scenes = []
    for capability in capabilities:
        if (
            isinstance(capability, dict)
            and capability.get("instance") == instance
            and isinstance(parameters := capability.get("parameters"), dict)
            and parameters.get("dataType") == "ENUM"
            and isinstance(options := parameters.get("options"), list)
        ):
            for option in options:
                if (
                    isinstance(option, dict)
                    and isinstance(name := option.get("name"), str)
                    and 0 < len(name) <= 256
                    and _is_scene_id(value := option.get("value"))
                ):
                    scenes.append(DiyScene(name, value))
    return tuple(dict.fromkeys(scenes))


def snapshots(capabilities: list) -> tuple[DiyScene, ...]:
    """List named snapshots advertised for one device."""
    return _scene_options(capabilities, "snapshot")


def _parameters(capabilities: list, kind: str, instance: str) -> dict:
    matches = [
        cap.get("parameters")
        for cap in capabilities
        if isinstance(cap, dict)
        and cap.get("type") == f"devices.capabilities.{kind}"
        and cap.get("instance") == instance
    ]
    return matches[0] if len(matches) == 1 and isinstance(matches[0], dict) else {}


def _integer_limits(raw: object, maximum: int) -> tuple[int, int] | None:
    if not isinstance(raw, dict):
        return None
    low, high = raw.get("min"), raw.get("max")
    if type(low) is int and type(high) is int and 0 <= low <= high <= maximum:
        return low, high
    return None


def segment_controls(capabilities: list) -> dict[str, dict]:
    """Return only unambiguous, bounded segment choices advertised by this light."""
    controls = {}
    for control, (instance, maximum) in SEGMENT_CONTROLS.items():
        params = _parameters(capabilities, "segment_color_setting", instance)
        fields = params.get("fields")
        if params.get("dataType") != "STRUCT" or not isinstance(fields, list):
            continue
        if len(fields) != 2 or any(not isinstance(field, dict) for field in fields):
            continue
        segment = next(
            (field for field in fields if field.get("fieldName") == "segment"), {}
        )
        value = next(
            (field for field in fields if field.get("fieldName") == control), {}
        )
        size = _integer_limits(segment.get("size"), MAX_SEGMENTS)
        limits = _integer_limits(value.get("range"), maximum)
        if (
            segment.get("dataType") != "Array"
            or value.get("dataType") != "INTEGER"
            or size is None
            or size[0] < 1
            or limits is None
            or value["range"].get("precision", 1) != 1
        ):
            continue
        options = segment.get("options")
        if isinstance(options, list):
            indexes = [
                option.get("value") if isinstance(option, dict) else None
                for option in options
            ]
            if any(
                type(index) is not int or not 0 <= index < MAX_SEGMENTS
                for index in indexes
            ):
                continue
            indexes = sorted(set(indexes))
        else:
            bounds = _integer_limits(segment.get("elementRange"), MAX_SEGMENTS - 1)
            if bounds is None or segment.get("elementType") != "INTEGER":
                continue
            indexes = list(range(bounds[0], bounds[1] + 1))
        if size[0] <= len(indexes):
            controls[control] = {
                "segments": indexes,
                "min_selected": size[0],
                "max_selected": min(size[1], len(indexes)),
                "min_value": limits[0],
                "max_value": limits[1],
            }
    return controls


def light_toggles(capabilities: list) -> list[str]:
    """Return supported light switches using the advertised on/off enum."""
    toggles = []
    for instance in LIGHT_TOGGLES:
        params = _parameters(capabilities, "toggle", instance)
        options = params.get("options")
        if params.get("dataType") != "ENUM" or not isinstance(options, list):
            continue
        if {
            (item.get("name"), item["value"])
            for item in options
            if isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and type(item.get("value")) is int
        } == {("on", 1), ("off", 0)}:
            toggles.append(instance)
    return toggles


def music_fields(capabilities: list) -> dict[str, dict]:
    """Return the one unambiguous music field definition for this model."""
    matches = [
        cap["parameters"]["fields"]
        for cap in capabilities
        if isinstance(cap, dict)
        and cap.get("type") == "devices.capabilities.music_setting"
        and cap.get("instance") == "musicMode"
        and isinstance(cap.get("parameters"), dict)
        and cap["parameters"].get("dataType") == "STRUCT"
        and isinstance(cap["parameters"].get("fields"), list)
    ]
    if len(matches) != 1:
        return {}
    fields = {}
    for field in matches[0]:
        if (
            not isinstance(field, dict)
            or not isinstance(name := field.get("fieldName"), str)
            or name in fields
        ):
            return {}
        fields[name] = field
    return fields


def music_options(fields: dict[str, dict]) -> dict[int, str]:
    """Return strictly typed numeric mode IDs and their labels."""
    options = fields.get("musicMode", {}).get("options")
    if not isinstance(options, list):
        return {}
    return {
        item["value"]: item["name"]
        for item in options
        if isinstance(item, dict)
        and _is_scene_id(item.get("value"))
        and isinstance(item.get("name"), str)
        and 0 < len(item["name"]) <= 256
    }


def checked_music_value(
    fields: dict[str, dict], requested: dict[str, int]
) -> dict[str, int]:
    """Reject unsupported values and missing required device parameters."""
    if requested.get("musicMode") not in music_options(fields) or any(
        name not in requested and field.get("required") is True
        for name, field in fields.items()
    ):
        raise ValueError("Unsupported music mode or missing fields")
    for name, value in requested.items():
        field = fields.get(name, {})
        if type(value) is not int:
            raise ValueError("Invalid music field")
        if field.get("dataType") == "ENUM":
            options = field.get("options")
            if isinstance(options, list) and any(
                isinstance(option, dict)
                and type(option.get("value")) is int
                and option["value"] == value
                for option in options
            ):
                continue
        elif field.get("dataType") == "INTEGER":
            limits = field.get("range")
            if (
                isinstance(limits, dict)
                and type(limits.get("min")) is int
                and type(limits.get("max")) is int
                and limits["min"] <= value <= limits["max"]
            ):
                continue
        raise ValueError("Unsupported music setting")
    return requested


def music_controls(fields: dict[str, dict]) -> dict | None:
    """Describe music settings representable by the Home Assistant action."""
    sensitivity = fields.get("sensitivity", {})
    limits = sensitivity.get("range")
    if sensitivity.get("dataType") != "INTEGER" or not isinstance(limits, dict):
        return None
    minimum, maximum = limits.get("min"), limits.get("max")
    if type(minimum) is not int or type(maximum) is not int:
        return None
    minimum, maximum = max(0, minimum), min(100, maximum)
    if minimum > maximum:
        return None

    auto = fields.get("autoColor", {})
    options = auto.get("options")
    auto_colors = (
        sorted(
            {
                option["value"]
                for option in options
                if isinstance(option, dict)
                and type(option.get("value")) is int
                and option["value"] in (0, 1)
            }
        )
        if auto.get("dataType") == "ENUM" and isinstance(options, list)
        else []
    )
    rgb = fields.get("rgb", {})
    rgb_limits = rgb.get("range")
    full_rgb = (
        rgb.get("dataType") == "INTEGER"
        and isinstance(rgb_limits, dict)
        and type(rgb_limits.get("min")) is int
        and type(rgb_limits.get("max")) is int
        and rgb_limits["min"] <= 0
        and rgb_limits["max"] >= 0xFFFFFF
    )
    supported = {"musicMode", "sensitivity"}
    if auto_colors:
        supported.add("autoColor")
    if full_rgb:
        supported.add("rgb")
    if any(
        field.get("required") is True and name not in supported
        for name, field in fields.items()
    ):
        return None

    return {
        "sensitivity": {"min": minimum, "max": maximum},
        "auto_color": auto_colors,
        "rgb": full_rgb,
    }


def _valid_identity(sku: object, identity: object) -> bool:
    return (
        isinstance(sku, str)
        and SKU.fullmatch(sku) is not None
        and isinstance(identity, str)
        and DEVICE_ID.fullmatch(identity) is not None
    )
