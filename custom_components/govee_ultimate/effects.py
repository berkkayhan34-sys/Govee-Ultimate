# SPDX-License-Identifier: GPL-3.0-or-later
"""Custom H60A6 effects: definitions, storage and upload.

An effect definition is plain data (YAML/JSON friendly):

    background: [0, 0, 0]          # colour of cells no layer paints
    background_brightness: 100     # 1..100
    frames: false                  # true: layers play one after another
    layers:
      - cells:                     # cell -> colour; keys may be a cell number,
          centre: [255, 255, 255]  # a range "12-59", or a region name
          ring2: [0, 0, 255]
        motion: static             # static | rotate | rotate_reverse | ripple | frame
        speed: 0                   # 0..100
        duration: 10000            # milliseconds
        brightness: 100            # 0..100

Uploading reuses govee-ble-local's own scene path (upload, ack, activation),
so a custom effect is sent exactly like a bundled drawing.
"""

from __future__ import annotations

import base64
import logging
import re
from collections.abc import Mapping
from typing import Any

import govee_ble_local.devices.device as gbl_device
from govee_ble_local import Device, Scene
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from . import diy
from .const import DOMAIN
from .drawing import (
    CELL_COUNT,
    CENTRE,
    CLOUD_LEAD,
    OUTER_RING,
    PANEL_RINGS,
    Drawing,
    DrawingError,
    Layer,
    Motion,
    cloud_param,
    wedge_cells,
)
from .presets import preset_definitions

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
MAX_EFFECTS = 100
MAX_NAME = 40
# Activation code for uploaded drawings: the code of the bundled drawing
# "Ocean". The firmware plays whatever drawing was uploaded last; the code
# only selects "drawing" mode.
DRAWING_CODE = 19080
# The same for uploaded DIY (smooth) effects: the code of the bundled "Rainbow".
DIY_CODE = 19077
INTERNAL_PREFIX = "govee_ultimate:"

MOTIONS = {
    "frame": Motion.FRAME,
    "static": Motion.STATIC,
    "rotate": Motion.ROTATE,
    "rotate_reverse": Motion.ROTATE_REVERSE,
    "ripple": Motion.RIPPLE,
}

REGIONS: dict[str, tuple[int, ...]] = {
    "all": tuple(range(CELL_COUNT)),
    "panel": tuple(range(12, CELL_COUNT)),
    "outer": OUTER_RING,
    "ring": OUTER_RING,
    "centre": (CENTRE,),
    "center": (CENTRE,),
    # ring1 is the innermost panel ring, ring4 the outermost.
    "ring1": PANEL_RINGS[3],
    "ring2": PANEL_RINGS[2],
    "ring3": PANEL_RINGS[1],
    "ring4": PANEL_RINGS[0],
}


# wedge0 .. wedge11: a pie slice of the centre panel, lined up with ring cell N.
REGIONS.update({f"wedge{w}": wedge_cells(w) for w in range(12)})
_RANGE = re.compile(r"^(\d{1,3})-(\d{1,3})$")


def _cells_for(key: Any) -> tuple[int, ...]:
    if isinstance(key, int) and not isinstance(key, bool):
        cells: tuple[int, ...] = (key,)
    else:
        text = str(key).strip().lower()
        if text.isdigit():
            cells = (int(text),)
        elif (match := _RANGE.match(text)) is not None:
            low, high = int(match[1]), int(match[2])
            if low > high:
                raise DrawingError(f"range {text} runs backwards")
            cells = tuple(range(low, high + 1))
        elif text in REGIONS:
            cells = REGIONS[text]
        else:
            raise DrawingError(
                f"unknown cell {key!r}: use 0-132, a range like 12-59, or one of {sorted(REGIONS)}"
            )
    if any(not 0 <= cell < CELL_COUNT for cell in cells):
        raise DrawingError(f"cell {key!r} is outside 0-132")
    return cells


def _colour_list(value: Any, name: str) -> list[tuple[int, int, int]]:
    if not isinstance(value, list) or not value:
        raise DrawingError(f"{name} must be a list of [r, g, b] colours")
    if all(isinstance(v, int) for v in value):  # a single colour
        value = [value]
    return [tuple(c) for c in value]  # type: ignore[misc]


_PULSES = {"fade": diy.FADE, "breathe": diy.BREATHE}
SMOOTH_STYLES = ("flow", "twinkle", "line", "rotate", *_PULSES)


def _smooth_layer(raw: Mapping[str, Any], number: int) -> diy.DiyLayer:
    style = raw.get("style", "flow")
    colours = _colour_list(
        raw.get("colors", raw.get("colours")), f"layer {number} colors"
    )
    speed = raw.get("speed", 80)
    if style == "flow":
        area = raw.get("area", (50, 0))
        spread = raw.get("spread", (50, 50))
        return diy.flow(
            colours,
            speed=speed,
            direction=raw.get("direction", 3),
            area=(area[0], area[1]),
            spread=(spread[0], spread[1]),
            brightness=raw.get("brightness", 100),
            variant=raw.get("variant", 1),
        )
    if style == "twinkle":
        return diy.twinkle(
            colours,
            speed=speed,
            count=raw.get("count", 6),
            grouped=bool(raw.get("grouped", False)),
        )
    if style == "line":
        return diy.line(
            colours,
            speed=speed,
            direction=raw.get("direction", 10),
            stops=raw.get("stops", [25, 50, 75, 100]),
            colourful=bool(raw.get("colourful", True)),
            reverse=bool(raw.get("reverse", False)),
        )
    if style == "rotate":
        return diy.rotate(
            colours,
            speed=speed,
            direction=raw.get("direction", 1),
            angle=raw.get("angle", 360),
            extra=raw.get("extra", 0),
        )
    if style in _PULSES:
        return diy.pulse(
            colours, kind=_PULSES[style], speed=speed, extra=raw.get("extra", 0)
        )
    raise DrawingError(
        f"layer {number}: style must be one of {', '.join(SMOOTH_STYLES)}"
    )


def parse_smooth(definition: Mapping[str, Any]) -> diy.DiyEffect:
    raw_layers = definition.get("layers")
    if not isinstance(raw_layers, list) or not raw_layers:
        raise DrawingError("an effect needs a non-empty 'layers' list")
    layers = []
    for number, raw in enumerate(raw_layers, start=1):
        if not isinstance(raw, Mapping):
            raise DrawingError(f"layer {number} must be a mapping")
        layers.append(_smooth_layer(raw, number))
    return diy.DiyEffect(
        layers=layers,
        background=_colour_list(definition.get("background", [0, 0, 0]), "background"),
        background_brightness=definition.get("background_brightness", 50),
    )


def parse_definition(definition: Mapping[str, Any]) -> Drawing | diy.DiyEffect:
    """Validate a user definition and build the effect; raise DrawingError."""
    if not isinstance(definition, Mapping):
        raise DrawingError("an effect definition must be a mapping")
    if definition.get("type", "drawing") == "smooth":
        effect = parse_smooth(definition)
        diy.encode(effect)  # full validation before anything is sent
        return effect
    if definition.get("type", "drawing") != "drawing":
        raise DrawingError("type must be 'drawing' or 'smooth'")
    raw_layers = definition.get("layers")
    if not isinstance(raw_layers, list) or not raw_layers:
        raise DrawingError("an effect needs a non-empty 'layers' list")
    layers = []
    for number, raw in enumerate(raw_layers, start=1):
        if not isinstance(raw, Mapping) or not isinstance(raw.get("cells"), Mapping):
            raise DrawingError(f"layer {number} needs a 'cells' mapping")
        cells: dict[int, tuple[int, int, int]] = {}
        # Later keys win, so "panel: blue" then "centre: white" works.
        for key, colour in raw["cells"].items():
            if not isinstance(colour, (list, tuple)):
                raise DrawingError(
                    f"layer {number}: colour for {key!r} must be [r, g, b]"
                )
            for cell in _cells_for(key):
                cells[cell] = tuple(colour)  # type: ignore[assignment]
        if not cells:
            raise DrawingError(f"layer {number} paints no cells")
        motion = raw.get("motion", "frame" if definition.get("frames") else "static")
        if motion not in MOTIONS:
            raise DrawingError(
                f"layer {number}: motion must be one of {sorted(MOTIONS)}"
            )
        layers.append(
            Layer(
                cells=cells,
                motion=MOTIONS[motion],
                speed=raw.get("speed", 50 if motion != "static" else 0),
                duration_ms=raw.get("duration", 10000),
                brightness=raw.get("brightness", 100),
            )
        )
    return Drawing(
        layers=layers,
        background=tuple(definition.get("background", (0, 0, 0))),  # type: ignore[arg-type]
        background_brightness=definition.get("background_brightness", 100),
        frames=bool(definition.get("frames", False)),
    )


# -- upload through govee-ble-local's scene path --------------------------------
#
# Device.set_scene_by_name() looks a name up with the module-level
# async_load_scenes() and then uploads and activates that Scene with the same
# locks, acks and pacing the app uses. Custom drawings are added to that lookup
# under a reserved prefix, so they travel the identical, tested path. Tied to
# govee-ble-local 1.10.0 (pinned in manifest.json); the tests check the hook.

_custom: dict[str, dict[str, Scene]] = {}
# The last effect uploaded to each light (by address): its scene code and param.
_last_upload: dict[str, tuple[int, str]] = {}
_original_loader = gbl_device.async_load_scenes


async def _load_with_custom(sku: str, *, scene_versions=None) -> dict[str, Scene]:
    scenes = await _original_loader(sku, scene_versions=scene_versions)
    if extra := _custom.get(sku.upper()):
        scenes = {**scenes, **extra}
    return scenes


def install_hook() -> None:
    if gbl_device.async_load_scenes is not _load_with_custom:
        gbl_device.async_load_scenes = _load_with_custom


def forget_upload(device: Device) -> None:
    """Something else was sent to the light: the next effect is uploaded again."""
    _last_upload.pop(device.address, None)


async def play(device: Device, effect: Drawing | diy.DiyEffect) -> None:
    """Upload ``effect`` and start it on ``device``."""
    if isinstance(effect, diy.DiyEffect):
        code = DIY_CODE
        param = base64.b64encode(bytes([CLOUD_LEAD]) + diy.encode(effect)).decode(
            "ascii"
        )
    else:
        code = DRAWING_CODE
        param = cloud_param(effect)
    await upload(device, code, param, scene_type=5, cmd_version=0)


async def upload(
    device: Device, code: int, param: str, *, scene_type: int, cmd_version: int | None
) -> None:
    """Upload ``param`` and start it under scene ``code`` (a Govee scene's own, varied)."""
    install_hook()
    name = f"{INTERNAL_PREFIX}current"
    state = device.state
    if (
        _last_upload.get(device.address) == (code, param)
        and state.is_on
        and state.scene_code == code
    ):
        # The light still shows exactly this upload: Home Control's live scenes
        # send the same effect again every few seconds, and a Bluetooth upload
        # each time would only load the link.
        return
    _custom.setdefault(device.sku.upper(), {})[name] = Scene(
        name=name,
        code=code,
        param=param,
        category="Custom",
        scene_type=scene_type,
        cmd_version=cmd_version,
    )
    await device.set_scene_by_name(name)
    _last_upload[device.address] = (code, param)


class EffectStore:
    """Saved custom effects, shared by every H60A6 of this installation."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.effects"
        )
        self.effects: dict[str, dict[str, Any]] = {}
        self.presets: dict[str, dict[str, Any]] = preset_definitions()

    def names(self) -> list[str]:
        """Built-in effects first, then the user's, in saved order."""
        return [*self.presets, *self.effects]

    def get(self, name: str) -> dict[str, Any] | None:
        return self.presets.get(name) or self.effects.get(name)

    async def load(self) -> None:
        data = await self._store.async_load() or {}
        effects = data.get("effects", {})
        self.effects = {}
        for name, definition in effects.items():
            try:
                parse_definition(definition)
            except DrawingError as err:
                _LOGGER.warning("Ignoring saved effect %r: %s", name, err)
                continue
            self.effects[name] = definition

    async def save(self, name: str, definition: Mapping[str, Any]) -> None:
        name = name.strip()
        if not name or len(name) > MAX_NAME:
            raise DrawingError(f"the name must be 1 to {MAX_NAME} characters")
        if name in self.presets:
            raise DrawingError(f"{name!r} is a built-in effect; choose another name")
        parse_definition(definition)
        if name not in self.effects and len(self.effects) >= MAX_EFFECTS:
            raise DrawingError(f"at most {MAX_EFFECTS} effects can be saved")
        self.effects[name] = dict(definition)
        await self._store.async_save({"effects": self.effects})

    async def delete(self, name: str) -> bool:
        if self.effects.pop(name, None) is None:
            return False
        await self._store.async_save({"effects": self.effects})
        return True
