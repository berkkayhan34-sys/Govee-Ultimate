# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuration flow for a single Govee Ultimate hub."""

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_API_KEY,
    DOMAIN,
    HUB_TITLE,
    ISSUE_INVALID_API_KEY,
    ISSUE_MISSING_API_KEY,
)
from .core.platform_api import InvalidKey, PlatformError
from .transports.platform_api import platform_catalogue


class GoveeUltimateConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create one hub entry for the whole Home Assistant installation."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show a confirmation and prevent duplicate hub entries."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title=HUB_TITLE, data={})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Open the optional Platform API configuration."""
        return GoveeCloudOptionsFlow()


class GoveeCloudOptionsFlow(OptionsFlow):
    """Validate a replacement key without revealing the stored key."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Save, retain or remove the optional API key."""
        errors = {}
        if user_input is not None:
            options = dict(self.config_entry.options)
            key = user_input.get(CONF_API_KEY, "").strip()
            if user_input.get("remove_key"):
                options.pop(CONF_API_KEY, None)
            elif key:
                if (
                    len(key) > 128
                    or not key.isascii()
                    or any(not char.isprintable() or char.isspace() for char in key)
                ):
                    errors[CONF_API_KEY] = "invalid_key"
                else:
                    try:
                        await platform_catalogue(
                            async_get_clientsession(self.hass), key
                        ).devices()
                    except InvalidKey:
                        errors[CONF_API_KEY] = "invalid_key"
                    except PlatformError:
                        errors["base"] = "cloud_unavailable"
                    else:
                        options[CONF_API_KEY] = key
            if not errors:
                if user_input.get("remove_key") or key:
                    ir.async_delete_issue(self.hass, DOMAIN, ISSUE_INVALID_API_KEY)
                    ir.async_delete_issue(self.hass, DOMAIN, ISSUE_MISSING_API_KEY)
                return self.async_create_entry(title="", data=options)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_API_KEY): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    ),
                    vol.Optional(
                        "remove_key", default=False
                    ): selector.BooleanSelector(),
                }
            ),
            errors=errors,
        )
