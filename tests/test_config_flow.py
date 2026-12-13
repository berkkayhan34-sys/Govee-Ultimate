# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the actual Home Assistant config-entry flow and lifecycle."""

from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir

from custom_components.govee_ultimate.cloud_actions import LIST
from custom_components.govee_ultimate.const import (
    CONF_API_KEY,
    DOMAIN,
    ISSUE_MISSING_API_KEY,
)
from custom_components.govee_ultimate.core.platform_api import InvalidKey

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


async def test_cloud_options_store_only_valid_replacement(
    hass: HomeAssistant, monkeypatch
):
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    setup = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    entry = setup["result"]
    await hass.async_block_till_done()
    repairs = ir.async_get(hass)
    discovery = Mock()
    monkeypatch.setattr(
        "custom_components.govee_ultimate.cloud_actions.platform_catalogue", discovery
    )
    assert repairs.async_get_issue(DOMAIN, ISSUE_MISSING_API_KEY) is None
    with pytest.raises(
        HomeAssistantError, match="Configure the Govee Platform API key"
    ):
        await hass.services.async_call(
            DOMAIN,
            LIST,
            {"entity_id": "light.test"},
            blocking=True,
            return_response=True,
        )
    issue = repairs.async_get_issue(DOMAIN, ISSUE_MISSING_API_KEY)
    assert issue is not None and issue.translation_key == ISSUE_MISSING_API_KEY
    discovery.assert_not_called()
    client = Mock()
    client.devices = AsyncMock(side_effect=[InvalidKey(), ()])
    monkeypatch.setattr(
        "custom_components.govee_ultimate.config_flow.platform_catalogue",
        Mock(return_value=client),
    )
    options = await hass.config_entries.options.async_init(entry.entry_id)
    rejected = await hass.config_entries.options.async_configure(
        options["flow_id"], {CONF_API_KEY: "invalid-test-key"}
    )
    assert rejected["errors"] == {CONF_API_KEY: "invalid_key"}
    assert CONF_API_KEY not in entry.options

    accepted = await hass.config_entries.options.async_configure(
        options["flow_id"], {CONF_API_KEY: "accepted-test-key"}
    )
    assert accepted["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_API_KEY] == "accepted-test-key"
    assert repairs.async_get_issue(DOMAIN, ISSUE_MISSING_API_KEY) is None
    options = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        options["flow_id"], {"remove_key": True}
    )
    assert CONF_API_KEY not in entry.options
