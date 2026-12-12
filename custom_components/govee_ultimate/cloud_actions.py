# SPDX-License-Identifier: GPL-3.0-or-later
"""Administrator actions for optional official cloud scenes."""

import asyncio
from collections.abc import Mapping

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_register_admin_service

from .coexistence import H60A6_PROVIDER
from .const import CONF_API_KEY, DOMAIN, ISSUE_INVALID_API_KEY
from .core.lan_protocol import DEVICE_ID, SKU
from .core.platform_api import (
    REQUEST_INTERVAL,
    InvalidKey,
    PlatformCatalogue,
    PlatformError,
    RateLimited,
)
from .core.session import LightSession
from .transports.platform_api import platform_catalogue

LIST = "list_diy_scenes"
PLAY = "play_diy_scene"
_TARGET = {vol.Required(ATTR_ENTITY_ID): cv.entity_id}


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
            self._hass,
            DOMAIN,
            PLAY,
            self._play,
            schema=vol.Schema(
                {
                    **_TARGET,
                    vol.Required("scene"): vol.All(
                        cv.string, vol.Length(min=1, max=256)
                    ),
                    vol.Required("confirm"): vol.All(bool, vol.In([True])),
                }
            ),
        )

    def close(self) -> None:
        """Stop accepting requests on unload."""
        self._active = False
        self._catalogue = None
        self._key = None
        for action in (LIST, PLAY):
            self._hass.services.async_remove(DOMAIN, action)

    def _client(self) -> PlatformCatalogue:
        key = self._entry.options.get(CONF_API_KEY)
        if not self._active or not isinstance(key, str) or not key:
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
            await asyncio.sleep(REQUEST_INTERVAL)
            if client is not self._client() or target != self._target(entity_id):
                raise HomeAssistantError(
                    "The Govee account or target changed before scene activation."
                )
            await client.activate_diy_scene(*target, matches[0])
        except PlatformError as err:
            raise self._service_error(err) from None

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
