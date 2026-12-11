# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuration flow for a single Govee Ultimate hub."""

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN, HUB_TITLE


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
