# SPDX-License-Identifier: GPL-3.0-or-later
"""Govee Ultimate integration entry lifecycle."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Load the Phase 0 hub, which owns no runtime resources yet."""
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the Phase 0 hub so it can be removed or set up again."""
    return True
