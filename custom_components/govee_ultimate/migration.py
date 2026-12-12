# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only pilot migration report for Home Assistant administrators."""

from collections import Counter
from collections.abc import Mapping

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.service import async_register_admin_service

from .cloud_actions import LAN_PROVIDER
from .coexistence import H60A6_PROVIDER
from .const import DOMAIN
from .core.lan_protocol import DEVICE_ID, SKU
from .core.session import LightSession

ACTION = "migration_preview"
LEGACY = frozenset({"govee", LAN_PROVIDER, "govee_light_local", H60A6_PROVIDER})


def register_preview(
    hass: HomeAssistant, entry: ConfigEntry, devices: Mapping[str, LightSession]
) -> None:
    """Report replacement candidates without editing entries, entities or lights."""

    async def preview(_call: ServiceCall) -> dict:
        return build_preview(hass, entry, devices)

    async_register_admin_service(
        hass, DOMAIN, ACTION, preview, supports_response=SupportsResponse.ONLY
    )


def build_preview(
    hass: HomeAssistant, entry: ConfigEntry, devices: Mapping[str, LightSession]
) -> dict:
    registry = er.async_get(hass)
    verified = {}
    for identity, session in devices.items():
        if not session.online:
            continue
        target_id = registry.async_get_entity_id("light", DOMAIN, identity)
        if target_id is None:
            continue
        row = registry.async_get(target_id)
        state = hass.states.get(target_id)
        if (
            row is not None
            and row.config_entry_id == entry.entry_id
            and row.disabled_by is None
            and state is not None
            and state.state in (STATE_ON, STATE_OFF)
        ):
            key = (session.discovery.sku, identity.casefold())
            verified.setdefault(key, []).append(target_id)

    rows = []
    for legacy in registry.entities.values():
        if legacy.platform not in LEGACY or legacy.domain != "light":
            continue
        identity, status = _legacy_identity(hass, legacy)
        replacement = None
        if identity is not None:
            matches = verified.get(identity, [])
            if len(matches) == 1:
                replacement = matches[0]
                status = "candidate"
            else:
                status = "ambiguous" if matches else "waiting_for_ultimate_light"
        rows.append(
            {
                "entity_id": legacy.entity_id,
                "replacement": replacement,
                "status": status,
            }
        )
    claims = Counter(
        row["replacement"] for row in rows if row["replacement"] is not None
    )
    for row in rows:
        if claims[row["replacement"]] > 1:
            row["replacement"] = None
            row["status"] = "ambiguous"
    return {"lights": sorted(rows, key=lambda row: row["entity_id"])}


def _legacy_identity(
    hass: HomeAssistant, legacy: er.RegistryEntry
) -> tuple[tuple[str, str] | None, str]:
    if legacy.platform == H60A6_PROVIDER:
        return None, "bluetooth_provider_required"
    if legacy.platform != LAN_PROVIDER or legacy.config_entry_id is None:
        return None, "manual_review"
    config = hass.config_entries.async_get_entry(legacy.config_entry_id)
    if config is None or config.domain != LAN_PROVIDER:
        return None, "manual_review"
    identity = config.data.get("lan_device_id")
    sku = config.data.get("lan_sku")
    if (
        not isinstance(identity, str)
        or DEVICE_ID.fullmatch(identity) is None
        or not isinstance(sku, str)
        or SKU.fullmatch(sku) is None
    ):
        return None, "manual_review"
    main_ids = {identity.replace(":", "").casefold(), identity.casefold()}
    if config.unique_id:
        main_ids.add(config.unique_id.casefold())
    if legacy.unique_id.casefold() not in main_ids:
        return None, "manual_review"
    if sku == "H60A6":
        return None, "bluetooth_provider_required"
    return (sku, identity.casefold()), "manual_review"
