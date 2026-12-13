# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the read-only preview and a reversible single-light cutover."""

from ipaddress import IPv4Address
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.govee_ultimate.const import DOMAIN
from custom_components.govee_ultimate.core.lan_protocol import Discovery, LightState
from custom_components.govee_ultimate.migration import (
    ADOPT,
    PREPARE,
    PREVIEW,
    build_preview,
    register_migration,
)

IDENTITY = "00:00:00:00:00:00:00:01"


async def test_legacy_entry_without_fingerprint_uses_main_light_discovery(hass):
    hub = MockConfigEntry(domain=DOMAIN)
    hub.add_to_hass(hass)
    legacy = MockConfigEntry(
        domain="govee_lights",
        unique_id="fixture-key",
        data={"lan_device_id": "", "lan_sku": "H612F", "lan_ip": "192.0.2.11"},
    )
    legacy.add_to_hass(hass)
    legacy._async_set_state(hass, ConfigEntryState.LOADED, None)
    discovered = SimpleNamespace(sku="H612F", ip="192.0.2.11", fingerprint=IDENTITY)
    legacy.runtime_data = SimpleNamespace(
        unique_device_id="fixture-key", device=discovered
    )
    registry = er.async_get(hass)
    main = registry.async_get_or_create(
        "light", "govee_lights", "fixture-key", config_entry=legacy
    )
    segment = registry.async_get_or_create(
        "light", "govee_lights", "fixture-key_segment_1", config_entry=legacy
    )

    def statuses():
        return {
            row["entity_id"]: row["status"]
            for row in build_preview(hass, hub, {})["lights"]
        }

    assert statuses() == {
        main.entity_id: "waiting_for_ultimate_light",
        segment.entity_id: "manual_review",
    }
    discovered.ip = "192.0.2.12"
    assert statuses()[main.entity_id] == "manual_review"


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
    register_migration(hass, hub, {IDENTITY: session})

    async def preview():
        result = await hass.services.async_call(
            DOMAIN, PREVIEW, {}, blocking=True, return_response=True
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


@pytest.mark.usefixtures("isolate_govee_network")
@pytest.mark.parametrize("retire", [False, True])
async def test_migration_adopts_only_the_prepared_online_fixture(
    hass: HomeAssistant, monkeypatch, retire
):
    hub = MockConfigEntry(domain=DOMAIN)
    hub.add_to_hass(hass)
    assert await hass.config_entries.async_setup(hub.entry_id)
    legacy = MockConfigEntry(
        domain="govee_lights", data={"lan_device_id": IDENTITY, "lan_sku": "H80A4"}
    )
    legacy.add_to_hass(hass)
    registry = er.async_get(hass)
    original = registry.async_get_or_create(
        "light",
        "govee_lights",
        IDENTITY.replace(":", ""),
        config_entry=legacy,
        suggested_object_id="existing_ceiling",
    ).entity_id

    async def action(name, *, confirm=True, legacy_id=original, **options):
        return await hass.services.async_call(
            DOMAIN,
            name,
            {"legacy_entity_id": legacy_id, "confirm": confirm, **options},
            blocking=True,
            return_response=True,
        )

    with pytest.raises(vol.Invalid):
        await action(PREPARE, confirm=False)
    with pytest.raises(HomeAssistantError, match="Prepare this legacy"):
        await action(ADOPT)
    duplicate = registry.async_get_or_create(
        "light", "govee_lights", IDENTITY, config_entry=legacy
    )
    with pytest.raises(HomeAssistantError, match="unambiguous supported"):
        await action(PREPARE)
    registry.async_remove(duplicate.entity_id)
    assert await action(PREPARE) == {"legacy_entity_id": original, "status": "prepared"}
    assert await hass.config_entries.async_unload(hub.entry_id)
    assert await hass.config_entries.async_setup(hub.entry_id)
    runtime = hub.runtime_data
    off = LightState(False, 50, (10, 20, 30), 0)
    on = LightState(True, 50, (10, 20, 30), 0)
    read = AsyncMock(return_value=off)
    monkeypatch.setattr(runtime.hub, "read", read)
    fixture = Discovery(IDENTITY, "H80A4", IPv4Address("192.0.2.11"))
    runtime._discover(fixture)
    await runtime._refresh(runtime.devices[IDENTITY])
    await hass.async_block_till_done()
    target = registry.async_get_entity_id("light", DOMAIN, IDENTITY)
    assert target != original
    with pytest.raises(HomeAssistantError, match="Remove the old light"):
        await action(ADOPT)

    if retire:
        with pytest.raises(HomeAssistantError, match="disable and unload"):
            await action(ADOPT, retire_disabled_legacy=True)
        assert registry.async_get(original).platform == "govee_lights"
        await hass.config_entries.async_set_disabled_by(
            legacy.entry_id, ConfigEntryDisabler.USER
        )
        await hass.async_block_till_done()
        hass.states.async_set(original, "off")
        with pytest.raises(HomeAssistantError, match="disable and unload"):
            await action(ADOPT, retire_disabled_legacy=True)
        hass.states.async_set(original, "unavailable")
        original_row_id = registry.async_get(original).id
        update = registry.async_update_entity

        def reject_one_transfer(entity_id, **changes):
            if entity_id == target and changes.get("new_entity_id") == original:
                raise ValueError("fixture registry rejected the rename")
            return update(entity_id, **changes)

        with monkeypatch.context() as transaction:
            transaction.setattr(registry, "async_update_entity", reject_one_transfer)
            with pytest.raises(HomeAssistantError, match="legacy record was restored"):
                await action(ADOPT, retire_disabled_legacy=True)
        await hass.async_block_till_done()
        assert registry.async_get(original).id == original_row_id
        assert registry.async_get(original).platform == "govee_lights"
        assert registry.async_get(target).platform == DOMAIN
    else:
        registry.async_remove(original)
        await hass.async_block_till_done()
        hass.states.async_set(original, "off")
        with pytest.raises(HomeAssistantError, match="still in use"):
            await action(ADOPT)
        hass.states.async_remove(original)
    with pytest.raises(HomeAssistantError, match="Prepare this legacy"):
        await action(ADOPT, legacy_id="light.wrong")
    assert await action(ADOPT, retire_disabled_legacy=retire) == {
        "entity_id": original,
        "status": "adopted",
    }
    await hass.async_block_till_done()
    assert registry.async_get(target) is None
    assert registry.async_get(original).unique_id == IDENTITY
    assert hass.states.get(original).state == "off"
    assert await action(ADOPT) == {"entity_id": original, "status": "already_adopted"}

    read.return_value = on
    await hass.services.async_call(
        "light",
        "turn_on",
        {"entity_id": original},
        blocking=True,
    )
    assert hass.states.get(original).state == "on"


@pytest.mark.usefixtures("isolate_govee_network")
async def test_core_govee_lan_requires_matching_registered_device(hass, monkeypatch):
    hub = MockConfigEntry(domain=DOMAIN)
    hub.add_to_hass(hass)
    assert await hass.config_entries.async_setup(hub.entry_id)
    provider = "govee_light_local"
    legacy = MockConfigEntry(domain=provider)
    legacy.add_to_hass(hass)
    registry = er.async_get(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=legacy.entry_id,
        identifiers={(provider, IDENTITY)},
        model_id="H80A4",
    )
    original = registry.async_get_or_create(
        "light",
        provider,
        IDENTITY,
        config_entry=legacy,
        device_id=device.id,
        suggested_object_id="fixture_lamp",
    ).entity_id
    unproven = registry.async_get_or_create(
        "light",
        provider,
        "AA:00:00:00:00:00:00:01",
        config_entry=legacy,
        device_id=device.id,
    ).entity_id

    async def action(name, legacy_id=original):
        return await hass.services.async_call(
            DOMAIN,
            name,
            {"legacy_entity_id": legacy_id, "confirm": True},
            blocking=True,
            return_response=True,
        )

    with pytest.raises(HomeAssistantError, match="unambiguous supported"):
        await action(PREPARE, unproven)
    assert (await action(PREPARE))["status"] == "prepared"
    runtime = hub.runtime_data
    read = AsyncMock(return_value=LightState(False, 50, (10, 20, 30), 0))
    monkeypatch.setattr(runtime.hub, "read", read)
    runtime._discover(Discovery(IDENTITY, "H80A4", IPv4Address("192.0.2.11")))
    await runtime._refresh(runtime.devices[IDENTITY])
    await hass.async_block_till_done()
    registry.async_remove(original)
    await hass.async_block_till_done()
    assert await action(ADOPT) == {"entity_id": original, "status": "adopted"}
    await hass.async_block_till_done()
    assert registry.async_get(original).platform == DOMAIN
    assert registry.async_get(unproven).platform == provider
