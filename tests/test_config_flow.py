# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the actual Home Assistant config-entry flow and lifecycle."""

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.govee_ultimate.const import DOMAIN

pytestmark = pytest.mark.usefixtures("isolate_govee_network")


async def test_hub_can_be_added_once_and_recreated(hass: HomeAssistant) -> None:
    """Add the hub, reject another, then remove it and add it again."""
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert flow["type"] is FlowResultType.FORM
    assert flow["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.title == "Govee Ultimate"
    assert entry.unique_id == DOMAIN
    assert entry.data == {}
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    duplicate = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert duplicate["type"] is FlowResultType.ABORT
    assert duplicate["reason"] == "already_configured"
    assert hass.config_entries.async_entries(DOMAIN) == [entry]

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not hass.config_entries.async_entries(DOMAIN)

    repeated = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert repeated["type"] is FlowResultType.FORM
    recreated = await hass.config_entries.flow.async_configure(repeated["flow_id"], {})
    assert recreated["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert recreated["result"].state is ConfigEntryState.LOADED


async def test_second_setup_while_first_is_open(hass: HomeAssistant) -> None:
    """Two concurrent setup attempts cannot reserve the same hub ID."""
    first = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert first["type"] is FlowResultType.FORM

    second = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert second["type"] is FlowResultType.ABORT
    assert second["reason"] == "already_in_progress"

    confirmed = await hass.config_entries.flow.async_configure(first["flow_id"], {})
    assert confirmed["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
