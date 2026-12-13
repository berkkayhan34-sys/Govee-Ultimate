# SPDX-License-Identifier: GPL-3.0-or-later
"""Administrator actions for optional official cloud scenes."""

import asyncio
from collections.abc import Mapping

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_ON
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_register_admin_service

from .coexistence import H60A6_PROVIDER
from .const import CONF_API_KEY, DOMAIN, ISSUE_INVALID_API_KEY, ISSUE_MISSING_API_KEY
from .core.lan_protocol import DEVICE_ID, SKU
from .core.platform_api import (
    LIGHT_TOGGLES,
    MAX_SEGMENTS,
    REQUEST_INTERVAL,
    SEGMENT_CONTROLS,
    InvalidKey,
    PlatformCatalogue,
    PlatformError,
    RateLimited,
    checked_music_value,
    light_toggles,
    music_controls,
    music_fields,
    music_options,
    segment_controls,
    snapshots,
)
from .core.session import LightSession
from .transports.platform_api import platform_catalogue

LIST = "list_diy_scenes"
PLAY = "play_diy_scene"
CAPABILITIES = "cloud_capabilities"
PLAY_SNAPSHOT = "play_cloud_snapshot"
PLAY_FACTORY = "play_factory_scene"
PLAY_MUSIC = "play_cloud_music"
SET_SEGMENTS = "set_cloud_segments"
SET_TOGGLE = "set_cloud_toggle"
LAN_PROVIDER = "govee_lights"
_TARGET = {vol.Required(ATTR_ENTITY_ID): cv.entity_id}
_CONFIRMED = {**_TARGET, vol.Required("confirm"): vol.All(bool, vol.In([True]))}
_NAMED_SCENE = vol.Schema(
    {
        **_CONFIRMED,
        vol.Required("scene"): vol.All(cv.string, vol.Length(min=1, max=256)),
    }
)


def _strict_integer(value: object) -> int:
    if type(value) is not int:
        raise vol.Invalid("Expected an integer")
    return value


class CloudActions:
    """Use a single paced catalogue for the configured account."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        devices: Mapping[str, LightSession],
    ):
        self._hass = hass
        self._entry = entry
        self._devices = devices
        self._key: str | None = None
        self._catalogue: PlatformCatalogue | None = None
        self._active = False

    def register(self) -> None:
        """Expose discovery and explicit, confirmed scene activation."""
        self._active = True
        async_register_admin_service(
            self._hass,
            DOMAIN,
            LIST,
            self._list,
            schema=vol.Schema(_TARGET),
            supports_response=SupportsResponse.ONLY,
        )
        async_register_admin_service(
            self._hass, DOMAIN, PLAY, self._play, schema=_NAMED_SCENE
        )
        async_register_admin_service(
            self._hass,
            DOMAIN,
            CAPABILITIES,
            self._capabilities,
            schema=vol.Schema(_TARGET),
            supports_response=SupportsResponse.ONLY,
        )
        async_register_admin_service(
            self._hass, DOMAIN, PLAY_SNAPSHOT, self._play_snapshot, schema=_NAMED_SCENE
        )
        async_register_admin_service(
            self._hass, DOMAIN, PLAY_FACTORY, self._play_factory, schema=_NAMED_SCENE
        )
        async_register_admin_service(
            self._hass,
            DOMAIN,
            PLAY_MUSIC,
            self._play_music,
            schema=vol.Schema(
                {
                    **_CONFIRMED,
                    vol.Required("mode"): vol.All(int, vol.Range(min=0, max=255)),
                    vol.Required("sensitivity"): vol.All(
                        int, vol.Range(min=0, max=100)
                    ),
                    vol.Optional("auto_color"): bool,
                    vol.Optional("rgb"): vol.All(int, vol.Range(min=0, max=16777215)),
                }
            ),
        )
        async_register_admin_service(
            self._hass,
            DOMAIN,
            SET_SEGMENTS,
            self._set_segments,
            schema=vol.Schema(
                {
                    **_CONFIRMED,
                    vol.Required("control"): vol.In(SEGMENT_CONTROLS),
                    vol.Required("segments"): vol.All(
                        [
                            vol.All(
                                _strict_integer, vol.Range(min=0, max=MAX_SEGMENTS - 1)
                            )
                        ],
                        vol.Length(min=1, max=MAX_SEGMENTS),
                        vol.Unique(),
                    ),
                    vol.Required("value"): vol.All(
                        _strict_integer, vol.Range(min=0, max=16777215)
                    ),
                }
            ),
        )
        async_register_admin_service(
            self._hass,
            DOMAIN,
            SET_TOGGLE,
            self._set_toggle,
            schema=vol.Schema(
                {
                    **_CONFIRMED,
                    vol.Required("toggle"): vol.In(LIGHT_TOGGLES),
                    vol.Required("enabled"): bool,
                }
            ),
        )

    def close(self) -> None:
        """Stop accepting requests on unload."""
        self._active = False
        self._catalogue = None
        self._key = None
        for action in (
            LIST,
            PLAY,
            CAPABILITIES,
            PLAY_SNAPSHOT,
            PLAY_FACTORY,
            PLAY_MUSIC,
            SET_SEGMENTS,
            SET_TOGGLE,
        ):
            self._hass.services.async_remove(DOMAIN, action)

    def _client(self) -> PlatformCatalogue:
        key = self._entry.options.get(CONF_API_KEY)
        if not self._active:
            raise HomeAssistantError("The Govee Platform API actions are inactive.")
        if not isinstance(key, str) or not key:
            ir.async_create_issue(
                self._hass,
                DOMAIN,
                ISSUE_MISSING_API_KEY,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_MISSING_API_KEY,
            )
            raise HomeAssistantError(
                "Configure the Govee Platform API key in Govee Ultimate options."
            )
        if self._catalogue is None or key != self._key:
            self._catalogue = platform_catalogue(
                async_get_clientsession(self._hass), key
            )
            self._key = key
        return self._catalogue

    def _target(self, entity_id: str) -> tuple[str, str]:
        entity = er.async_get(self._hass).async_get(entity_id)
        if (
            entity is not None
            and entity.disabled_by is None
            and entity.domain == "light"
        ):
            if (
                entity.platform == DOMAIN
                and entity.config_entry_id == self._entry.entry_id
            ):
                if device := self._devices.get(entity.unique_id):
                    return device.discovery.sku, device.discovery.device_id
            if entity.platform == H60A6_PROVIDER and entity.config_entry_id:
                entry = self._hass.config_entries.async_get_entry(
                    entity.config_entry_id
                )
                if (
                    entry is not None
                    and entry.domain == H60A6_PROVIDER
                    and entry.state is ConfigEntryState.LOADED
                    and entity.unique_id == f"{entry.entry_id}_main"
                ):
                    sku, device_id = entry.data.get("sku"), entry.data.get("device_id")
                    if (
                        isinstance(sku, str)
                        and SKU.fullmatch(sku)
                        and isinstance(device_id, str)
                        and DEVICE_ID.fullmatch(device_id)
                    ):
                        return sku, device_id
            if entity.platform == LAN_PROVIDER and entity.config_entry_id:
                entry = self._hass.config_entries.async_get_entry(
                    entity.config_entry_id
                )
                runtime = getattr(entry, "runtime_data", None)
                device = getattr(runtime, "device", None)
                if (
                    entry is not None
                    and entry.domain == LAN_PROVIDER
                    and entry.state is ConfigEntryState.LOADED
                    and entity.unique_id == getattr(runtime, "unique_device_id", None)
                    and isinstance(sku := getattr(device, "sku", None), str)
                    and sku == entry.data.get("lan_sku")
                    and SKU.fullmatch(sku)
                    and isinstance(
                        device_id := getattr(device, "fingerprint", None), str
                    )
                    and DEVICE_ID.fullmatch(device_id)
                ):
                    return sku, device_id
        raise HomeAssistantError(
            "Select a registered Govee light with a known Platform API identity."
        )

    async def _list(self, call: ServiceCall) -> dict:
        client = self._client()
        target = self._target(call.data[ATTR_ENTITY_ID])
        try:
            scenes = await client.diy_scenes(*target)
        except PlatformError as err:
            raise self._service_error(err) from None
        return {"scenes": [scene.name for scene in scenes]}

    async def _play(self, call: ServiceCall) -> None:
        client = self._client()
        entity_id = call.data[ATTR_ENTITY_ID]
        target = self._target(entity_id)
        try:
            scenes = await client.diy_scenes(*target)
            matches = [scene for scene in scenes if scene.name == call.data["scene"]]
            if len(matches) != 1:
                raise HomeAssistantError(
                    "The requested DIY scene is absent or ambiguous on this light."
                )
            await self._confirm_target(client, entity_id, target)
            await client.activate_diy_scene(*target, matches[0])
        except PlatformError as err:
            raise self._service_error(err) from None

    async def _capabilities(self, call: ServiceCall) -> dict:
        client = self._client()
        try:
            caps = await client.device_capabilities(
                *self._target(call.data[ATTR_ENTITY_ID])
            )
        except PlatformError as err:
            raise self._service_error(err) from None
        fields = music_fields(caps)
        return {
            "snapshots": [entry.name for entry in snapshots(caps)],
            "music_modes": [
                {"id": mode, "name": name}
                for mode, name in music_options(fields).items()
            ],
            "music_controls": music_controls(fields),
            "segment_controls": segment_controls(caps),
            "light_toggles": light_toggles(caps),
        }

    async def _set_segments(self, call: ServiceCall) -> None:
        entity_id = call.data[ATTR_ENTITY_ID]
        if not self._hass.states.is_state(entity_id, STATE_ON):
            raise HomeAssistantError(
                "Turn on the light before changing cloud segments."
            )
        client = self._client()
        target = self._target(entity_id)
        control, indexes, value = (
            call.data["control"],
            call.data["segments"],
            call.data["value"],
        )
        try:
            caps = await client.device_capabilities(*target)
            supported = segment_controls(caps).get(control)
            if (
                supported is None
                or not supported["min_selected"]
                <= len(indexes)
                <= supported["max_selected"]
                or not set(indexes).issubset(supported["segments"])
                or not supported["min_value"] <= value <= supported["max_value"]
            ):
                raise HomeAssistantError(
                    "This light does not support the requested segments or value."
                )
            await self._confirm_target(client, entity_id, target)
            if not self._hass.states.is_state(entity_id, STATE_ON):
                raise HomeAssistantError(
                    "The light turned off before the segment change."
                )
            await client.set_segments(*target, control, indexes, value)
        except PlatformError as err:
            raise self._service_error(err) from None

    async def _set_toggle(self, call: ServiceCall) -> None:
        client = self._client()
        entity_id = call.data[ATTR_ENTITY_ID]
        target = self._target(entity_id)
        toggle = call.data["toggle"]
        try:
            caps = await client.device_capabilities(*target)
            if toggle not in light_toggles(caps):
                raise HomeAssistantError(
                    "This light does not advertise the requested switch."
                )
            await self._confirm_target(client, entity_id, target)
            await client.set_toggle(*target, toggle, call.data["enabled"])
        except PlatformError as err:
            raise self._service_error(err) from None

    async def _play_snapshot(self, call: ServiceCall) -> None:
        client = self._client()
        entity_id = call.data[ATTR_ENTITY_ID]
        target = self._target(entity_id)
        try:
            caps = await client.device_capabilities(*target)
            matches = [
                item for item in snapshots(caps) if item.name == call.data["scene"]
            ]
            if len(matches) != 1:
                raise HomeAssistantError(
                    "The requested snapshot is absent or ambiguous on this light."
                )
            await self._confirm_target(client, entity_id, target)
            await client.activate_scene(*target, "snapshot", matches[0])
        except PlatformError as err:
            raise self._service_error(err) from None

    async def _play_factory(self, call: ServiceCall) -> None:
        client = self._client()
        entity_id = call.data[ATTR_ENTITY_ID]
        target = self._target(entity_id)
        try:
            scenes = await client.factory_scenes(*target)
            matches = [scene for scene in scenes if scene.name == call.data["scene"]]
            if len(matches) != 1:
                raise HomeAssistantError(
                    "The requested factory scene is absent or ambiguous on this light."
                )
            await self._confirm_target(client, entity_id, target)
            await client.activate_factory_scene(*target, matches[0])
        except PlatformError as err:
            raise self._service_error(err) from None

    async def _play_music(self, call: ServiceCall) -> None:
        client = self._client()
        entity_id = call.data[ATTR_ENTITY_ID]
        target = self._target(entity_id)
        request = {
            "musicMode": call.data["mode"],
            "sensitivity": call.data["sensitivity"],
        }
        if "auto_color" in call.data:
            request["autoColor"] = int(call.data["auto_color"])
        if "rgb" in call.data:
            request["rgb"] = call.data["rgb"]
        try:
            caps = await client.device_capabilities(*target)
            fields = checked_music_value(music_fields(caps), request)
            await self._confirm_target(client, entity_id, target)
            await client.activate_music(*target, fields)
        except ValueError:
            raise HomeAssistantError(
                "The requested music settings are unsupported on this light."
            ) from None
        except PlatformError as err:
            raise self._service_error(err) from None

    async def _confirm_target(
        self, client: PlatformCatalogue, entity_id: str, target: tuple[str, str]
    ) -> None:
        await asyncio.sleep(REQUEST_INTERVAL)
        if client is not self._client() or target != self._target(entity_id):
            raise HomeAssistantError(
                "The Govee account or target changed before activation."
            )

    def _service_error(self, error: PlatformError) -> HomeAssistantError:
        if isinstance(error, InvalidKey):
            ir.async_create_issue(
                self._hass,
                DOMAIN,
                ISSUE_INVALID_API_KEY,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key=ISSUE_INVALID_API_KEY,
            )
            return HomeAssistantError(
                "The Govee Platform API rejected the configured key."
            )
        if isinstance(error, RateLimited):
            return HomeAssistantError(
                "The Govee Platform API is rate limited. Wait before retrying."
            )
        return HomeAssistantError("The Govee Platform API request failed.")
