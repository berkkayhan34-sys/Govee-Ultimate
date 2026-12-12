# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the read-only migration report without a production registry."""

from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.govee_ultimate.const import DOMAIN
from custom_components.govee_ultimate.migration import ACTION, register_preview

IDENTITY = "00:00:00:00:00:00:00:01"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_migration_reports_candidates_without_changing_registry(
    hass: HomeAssistant,
):
    hub = MockConfigEntry(domain=DOMAIN)
    hub.add_to_hass(hass)
    legacy = MockConfigEntry(
        domain="govee_lights",
        data={"lan_device_id": IDENTITY, "lan_sku": "H80A4"},
    )
    legacy.add_to_hass(hass)
    bluetooth = MockConfigEntry(domain="govee_h60a6_local", data={"sku": "H60A6"})
    bluetooth.add_to_hass(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "light", "govee_lights", IDENTITY.replace(":", ""), config_entry=legacy
    )
    zone = registry.async_get_or_create(
        "light", "govee_lights", "zone_segment_1", config_entry=legacy
    )
    target = registry.async_get_or_create("light", DOMAIN, IDENTITY, config_entry=hub)
    ceiling = registry.async_get_or_create(
        "light",
        "govee_h60a6_local",
        f"{bluetooth.entry_id}_main",
        config_entry=bluetooth,
    )
    session = SimpleNamespace(online=False, discovery=SimpleNamespace(sku="H80A4"))
    register_preview(hass, hub, {IDENTITY: session})

    async def preview():
        result = await hass.services.async_call(
            DOMAIN, ACTION, {}, blocking=True, return_response=True
        )
        return {row["entity_id"]: row for row in result["lights"]}

    result = await preview()
    assert result[old.entity_id]["status"] == "waiting_for_ultimate_light"
    assert result[zone.entity_id]["status"] == "manual_review"
    assert result[ceiling.entity_id]["status"] == "bluetooth_provider_required"
    hass.states.async_set(target.entity_id, "off")
    assert (await preview())[old.entity_id]["status"] == "waiting_for_ultimate_light"
    session.online = True
    result = await preview()
    assert result[old.entity_id] == {
        "entity_id": old.entity_id,
        "replacement": target.entity_id,
        "status": "candidate",
    }
    assert registry.async_get(old.entity_id) == old
    assert registry.async_get(target.entity_id) == target

    duplicate = registry.async_get_or_create(
        "light", "govee_lights", IDENTITY, config_entry=legacy
    )
    result = await preview()
    for light in (old, duplicate):
        assert result[light.entity_id]["status"] == "ambiguous"
        assert result[light.entity_id]["replacement"] is None
