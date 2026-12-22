# SPDX-License-Identifier: GPL-3.0-or-later
"""Actions for the H60A6's effects and ring, and for Home Control.

``play_effect`` and ``set_effect`` are the two services Home Control's
declaration names (``home_control.json``): its live scenes call
``play_effect`` (entity_id, effect, xy, brightness, speed) and its effects page
``set_effect`` (lights, effect, hs_color, kelvin or rgb_colors, speed; a Wi-Fi
light's streamed effect, flows.py, takes them too). Both
take the same effects: the presets, saved effects, an inline definition and the light's own
Govee scenes, turned to the colour and speed asked for, or repainted with the
colours asked for in place of their own (:mod:`.recolour`,
:mod:`.govee_scenes`). ``list_lights``, ``read_ring`` and ``paint_ring`` serve
Govee Ultimate's own pages in Home Control.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from govee_ble_local import Device, GoveeBleError, Scene
from govee_ble_local.scenes import load_scenes
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.util import color as color_util

from .ble import BleLight, ble_mac_for_lan_id
from .const import DOMAIN
from .drawing import DrawingError
from .effects import forget_upload, parse_definition, play, upload
from .govee_scenes import SceneVariantError, varied_param
from .presets import LABELS
from .recolour import MAX_COLOURS, recoloured, repainted, with_speed

if TYPE_CHECKING:
    from .runtime import Runtime

_BYTE = vol.All(vol.Coerce(int), vol.Range(min=0, max=255))
_RGB = vol.All([_BYTE], vol.Length(min=3, max=3))
_SPEED = vol.All(vol.Coerce(float), vol.Range(min=0, max=1))
_COLOUR = {
    vol.Exclusive("xy", "colour"): vol.All(
        [vol.All(vol.Coerce(float), vol.Range(min=0, max=1))], vol.Length(min=2, max=2)
    ),
    vol.Exclusive("hs_color", "colour"): vol.All(
        [vol.Coerce(float)], vol.Length(min=2, max=2)
    ),
    vol.Exclusive("rgb_color", "colour"): _RGB,
    vol.Exclusive("kelvin", "colour"): vol.All(
        vol.Coerce(int), vol.Range(min=1000, max=20000)
    ),
    vol.Optional("speed"): _SPEED,
}
PLAY_SCHEMA = vol.Schema(
    {
        vol.Required("entity_id"): cv.entity_id,
        vol.Exclusive("effect", "what"): cv.string,
        vol.Exclusive("definition", "what"): dict,
        vol.Optional("brightness"): vol.All(vol.Coerce(int), vol.Range(min=1, max=255)),
        **_COLOUR,
    }
)
SET_SCHEMA = vol.Schema(
    {
        vol.Required("lights"): vol.All(
            cv.ensure_list, [cv.entity_id], vol.Length(min=1, max=32)
        ),
        vol.Required("effect"): cv.string,
        **_COLOUR,
        # Colours for the effect's own, in the order of its palette (Home Control's markers).
        vol.Exclusive("rgb_colors", "colour"): vol.All(
            [_RGB], vol.Length(min=1, max=MAX_COLOURS)
        ),
    }
)
SAVE_SCHEMA = vol.Schema(
    {vol.Required("name"): cv.string, vol.Required("definition"): dict}
)
DELETE_SCHEMA = vol.Schema({vol.Required("name"): cv.string})
TARGET_SCHEMA = vol.Schema({vol.Required("entity_id"): cv.entity_id})
MAX_PAINT_GROUPS = 16
PAINT_SCHEMA = vol.Schema(
    {
        vol.Required("entity_id"): cv.entity_id,
        vol.Required("colours"): vol.All(
            [
                vol.Schema(
                    {
                        vol.Required("segments"): vol.All(
                            [vol.All(vol.Coerce(int), vol.Range(min=0, max=255))],
                            vol.Length(min=1, max=64),
                        ),
                        vol.Required("rgb"): _RGB,
                    }
                )
            ],
            vol.Length(min=1, max=MAX_PAINT_GROUPS),
        ),
    }
)
ACTIONS = (
    "play_effect",
    "set_effect",
    "save_effect",
    "delete_effect",
    "list_effects",
    "list_lights",
    "read_ring",
    "paint_ring",
)


def target_colour(data: dict[str, Any]) -> tuple[tuple[int, int, int], bool] | None:
    """The colour a call asks for as (rgb, is_white), or None for the effect's own."""
    if "rgb_color" in data:
        return tuple(data["rgb_color"]), False  # type: ignore[return-value]
    if "xy" in data:
        x, y = data["xy"]
        return color_util.color_xy_to_RGB(x, y), False
    if "hs_color" in data:
        h, s = data["hs_color"]
        return color_util.color_hs_to_RGB(h % 360, max(0.0, min(100.0, s))), False
    if "kelvin" in data:
        return color_util.color_temperature_to_rgb(data["kelvin"]), True
    return None


def register(hass: HomeAssistant, runtime: Runtime) -> None:
    store = runtime.effects

    def light_for(entity_id: str) -> BleLight:
        entry = er.async_get(hass).async_get(entity_id)
        light = (
            runtime.ble.lights.get(entry.unique_id)
            if entry is not None and entry.platform == DOMAIN
            else None
        )
        if light is None:
            raise ServiceValidationError(
                f"{entity_id} is not a Govee Ultimate light with Bluetooth effects"
            )
        return light

    def refresh(lights: Iterable[BleLight]) -> None:
        for light in lights:
            for listener in tuple(light.listeners):
                listener()

    async def govee_scene(light: BleLight, name: str) -> Scene | None:
        """The light's own Govee scene called ``name``, or None."""
        device = light.device
        if device is None:
            return None
        try:
            if name not in device.scene_names:
                return None
        except GoveeBleError:
            return None
        catalogue = await hass.async_add_executor_job(
            lambda: load_scenes(device.sku, scene_versions=device.scene_versions)
        )
        return catalogue.get(name)

    def definition_for(data: dict[str, Any]) -> dict[str, Any] | None:
        """The definition to play, turned as asked; None for a name that is not ours."""
        definition = data.get("definition")
        if (name := data.get("effect")) is not None:
            definition = store.get(name)
            if definition is None:
                return None
        if definition is None:
            raise ServiceValidationError("Give either an effect name or a definition")
        if colours := data.get("rgb_colors"):
            definition = repainted(definition, [tuple(c) for c in colours])
        elif (colour := target_colour(data)) is not None:
            definition = recoloured(definition, colour[0], white=colour[1])
        if "speed" in data:
            definition = with_speed(definition, data["speed"])
        return definition

    async def start(
        light: BleLight, data: dict[str, Any], brightness: int | None
    ) -> None:
        """Play what ``data`` asks for on ``light``."""
        name = data.get("effect")
        definition = definition_for(data)
        scene = None
        if definition is None:
            scene = await govee_scene(light, name)
            if scene is None:
                raise ServiceValidationError(
                    f"{name!r} is not a preset, a saved effect or a scene of this light"
                )
        colours = [tuple(c) for c in data.get("rgb_colors") or ()]
        varied = scene is not None and (
            target_colour(data) is not None or "speed" in data or bool(colours)
        )
        try:
            if definition is not None:
                effect = parse_definition(definition)
            elif varied:
                param = varied_param(
                    scene, target_colour(data), data.get("speed"), colours or None
                )
        except (DrawingError, SceneVariantError) as err:
            raise ServiceValidationError(str(err)) from None

        async def apply(device: Device) -> None:
            if definition is not None:
                await play(device, effect)
            elif varied:
                await upload(
                    device,
                    scene.code,
                    param,
                    scene_type=scene.scene_type or 5,
                    cmd_version=scene.cmd_version,
                )
            else:
                forget_upload(device)
                await device.set_scene_by_name(scene.name)
            if brightness is not None:
                await device.set_brightness(
                    max(1, min(100, round(brightness * 100 / 255)))
                )

        try:
            await light.run(apply)
        except GoveeBleError as err:
            raise HomeAssistantError(
                f"The light did not take the effect: {err}"
            ) from None
        if definition is not None:
            light.custom_effect = name or "Custom"

    async def play_effect(call: ServiceCall) -> None:
        light = light_for(call.data["entity_id"])
        await start(light, dict(call.data), call.data.get("brightness"))
        refresh([light])

    def flow_player(entity_id: str):
        """A Wi-Fi light's player of streamed effects in chosen colours, or None."""
        entry = er.async_get(hass).async_get(entity_id)
        if entry is None or entry.platform != DOMAIN:
            return None
        return runtime.flow_players.get(entry.unique_id)

    async def set_effect(call: ServiceCall) -> None:
        data = dict(call.data)
        players = {e: flow_player(e) for e in call.data["lights"]}
        lights = [light_for(e) for e, player in players.items() if player is None]
        colour = target_colour(data)
        flow_colours = [tuple(c) for c in data.get("rgb_colors") or ()] or (
            [colour[0]] if colour is not None else None
        )
        failed = []
        for entity_id, player in players.items():
            try:
                if player is not None:
                    await player(data["effect"], flow_colours, data.get("speed"))
                else:
                    await start(light_for(entity_id), data, None)
            except HomeAssistantError as err:
                failed.append(f"{entity_id}: {err}")
        refresh(lights)
        if failed:
            raise HomeAssistantError("; ".join(failed))

    async def save_effect(call: ServiceCall) -> None:
        try:
            await store.save(call.data["name"], call.data["definition"])
        except DrawingError as err:
            raise ServiceValidationError(str(err)) from None
        refresh(runtime.ble.lights.values())

    async def delete_effect(call: ServiceCall) -> None:
        if not await store.delete(call.data["name"]):
            raise ServiceValidationError(f"No saved effect named {call.data['name']!r}")
        refresh(runtime.ble.lights.values())

    async def list_effects(_call: ServiceCall) -> dict[str, Any]:
        return {
            "presets": store.presets,
            "labels": {
                key: {"en": en, "tr": tr, "group": group}
                for key, (en, tr, group) in LABELS.items()
            },
            "effects": store.effects,
        }

    async def list_lights(_call: ServiceCall) -> dict[str, Any]:
        registry = er.async_get(hass)
        out = []
        for entry in er.async_entries_for_config_entry(registry, runtime.entry_id):
            if entry.domain != "light" or entry.disabled_by is not None:
                continue
            if (light := runtime.ble.lights.get(entry.unique_id)) is not None:
                device = light.device
                out.append(
                    {
                        "entity_id": entry.entity_id,
                        "sku": light.sku,
                        "kind": "ble",
                        "address": light.address,
                        "transport": light.transport,
                        "last_error": light.last_error,
                        "ring": bool(device and device.segment_count),
                        "segments": device.segment_count if device else 0,
                    }
                )
            elif (session := runtime.devices.get(entry.unique_id)) is not None:
                out.append(
                    {
                        "entity_id": entry.entity_id,
                        "sku": session.discovery.sku,
                        "kind": "lan",
                        "address": ble_mac_for_lan_id(session.discovery.device_id),
                        "transport": "lan" if session.online else "offline",
                        "last_error": None,
                        "ring": False,
                        "segments": 0,
                    }
                )
        return {"lights": out}

    async def read_ring(call: ServiceCall) -> dict[str, Any]:
        light = light_for(call.data["entity_id"])
        device = light.device
        if device is None or not light.available:
            raise HomeAssistantError("The light is not reachable over Bluetooth")
        state = device.state
        return {
            "on": bool(state.is_on),
            "scene": state.scene_code is not None,
            "segments": [
                {
                    "index": s.index,
                    "rgb": list(s.rgb) if s.rgb else None,
                    "brightness": s.brightness,
                }
                for s in state.segments
            ],
            "zones": {zone.name: list(zone.segments) for zone in device.zones},
            "count": device.segment_count,
        }

    async def paint_ring(call: ServiceCall) -> None:
        light = light_for(call.data["entity_id"])
        device = light.device
        if device is None:
            raise HomeAssistantError("The light is not reachable over Bluetooth")
        count = device.segment_count
        groups = call.data["colours"]
        for group in groups:
            if any(index >= count for index in group["segments"]):
                raise ServiceValidationError(
                    f"This light has segments 0 to {count - 1}"
                )

        async def apply(dev: Device) -> None:
            forget_upload(dev)
            if not dev.state.is_on:
                await dev.turn_on()
            for group in groups:
                await dev.set_segment_rgb(
                    sorted(set(group["segments"])), tuple(group["rgb"])
                )

        try:
            await light.run(apply)
        except GoveeBleError as err:
            raise HomeAssistantError(
                f"The light did not take the colours: {err}"
            ) from None
        light.custom_effect = None
        refresh([light])

    hass.services.async_register(DOMAIN, "play_effect", play_effect, PLAY_SCHEMA)
    hass.services.async_register(DOMAIN, "set_effect", set_effect, SET_SCHEMA)
    hass.services.async_register(DOMAIN, "save_effect", save_effect, SAVE_SCHEMA)
    hass.services.async_register(DOMAIN, "delete_effect", delete_effect, DELETE_SCHEMA)
    hass.services.async_register(
        DOMAIN, "list_effects", list_effects, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN, "list_lights", list_lights, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN,
        "read_ring",
        read_ring,
        TARGET_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(DOMAIN, "paint_ring", paint_ring, PAINT_SCHEMA)


def unregister(hass: HomeAssistant) -> None:
    for action in ACTIONS:
        hass.services.async_remove(DOMAIN, action)
