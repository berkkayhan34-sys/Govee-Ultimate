# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect and transfer one verified LAN light identity at a time."""

import asyncio
from collections import Counter
from collections.abc import Mapping

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.storage import Store

from .cloud_actions import LAN_PROVIDER
from .coexistence import H60A6_PROVIDER
from .const import DOMAIN
from .core.lan_protocol import DEVICE_ID, SKU
from .core.session import LightSession

PREVIEW = "migration_preview"
PREPARE = "migration_prepare"
ADOPT = "migration_adopt"
ACTIONS = (PREVIEW, PREPARE, ADOPT)
CORE_LAN_PROVIDER = "govee_light_local"
LAN_PROVIDERS = frozenset({LAN_PROVIDER, CORE_LAN_PROVIDER})
LEGACY = LAN_PROVIDERS | {"govee", H60A6_PROVIDER}
_CONFIRMED_ID = vol.Schema(
    {
        vol.Required("legacy_entity_id"): cv.entity_id,
        vol.Required("confirm"): vol.All(bool, vol.In([True])),
    }
)
_RECORD = vol.Schema(
    {
        vol.Required("entity_id"): cv.entity_id,
        vol.Required("sku"): vol.Match(SKU.pattern + r"\Z"),
        vol.Required("identity"): vol.Match(DEVICE_ID.pattern + r"\Z"),
        vol.Optional("legacy_entry_id"): cv.string,
        vol.Optional("legacy_registry_id"): cv.string,
    }
)


def register_migration(
    hass: HomeAssistant, entry: ConfigEntry, devices: Mapping[str, LightSession]
) -> None:
    """Register the read-only preview and the confirmed single-light cutover."""
    store: Store[dict[str, str]] = Store(
        hass,
        1,
        f"{DOMAIN}.migration.{entry.entry_id}",
        private=True,
        atomic_writes=True,
    )
    lock = asyncio.Lock()

    async def preview(_call: ServiceCall) -> dict:
        return build_preview(hass, entry, devices)

    async def prepare(call: ServiceCall) -> dict:
        legacy_id = call.data["legacy_entity_id"]
        async with lock:
            registry = er.async_get(hass)
            legacy = registry.async_get(legacy_id)
            if legacy is None or legacy.domain != "light":
                raise HomeAssistantError("Select an existing legacy light entity.")
            identity, _ = _legacy_identity(hass, legacy)
            if identity is None or _legacy_claims(hass, identity) != [legacy_id]:
                raise HomeAssistantError(
                    "The legacy light has no unambiguous supported LAN identity."
                )
            sku, fingerprint = identity
            sessions = [
                session
                for key, session in devices.items()
                if key.casefold() == fingerprint
            ]
            if len(sessions) > 1 or any(
                session.discovery.sku != sku for session in sessions
            ):
                raise HomeAssistantError("The local identity or model is ambiguous.")
            record = {
                "entity_id": legacy_id,
                "sku": sku,
                "identity": fingerprint,
                "legacy_entry_id": legacy.config_entry_id,
                "legacy_registry_id": legacy.id,
            }
            try:
                stored = await store.async_load()
                if stored is not None:
                    _RECORD(stored)
                await store.async_save(record)
                if await store.async_load() != record:
                    raise OSError("Migration plan did not survive storage readback")
            except Exception:
                raise HomeAssistantError(
                    "The migration could not be prepared in private storage."
                ) from None
            return {"legacy_entity_id": legacy_id, "status": "prepared"}

    async def adopt(call: ServiceCall) -> dict:
        legacy_id = call.data["legacy_entity_id"]
        async with lock:
            try:
                stored = await store.async_load()
                record = _RECORD(stored) if stored is not None else None
            except Exception:
                raise HomeAssistantError(
                    "The prepared migration could not be loaded."
                ) from None
            if record is None or record["entity_id"] != legacy_id:
                raise HomeAssistantError(
                    "Prepare this legacy light before adopting its entity ID."
                )
            if entry.state is not ConfigEntryState.LOADED:
                raise HomeAssistantError(
                    "Govee Ultimate must be loaded before migration."
                )
            identity = (record["sku"], record["identity"])
            registry = er.async_get(hass)
            targets = _verified_targets(hass, entry, devices).get(identity, [])
            if len(targets) != 1:
                raise HomeAssistantError(
                    "An unambiguous, online Ultimate replacement is required."
                )
            (replacement,) = targets
            claims = _legacy_claims(hass, identity)
            retire = call.data.get("retire_disabled_legacy", False)
            if claims and (not retire or any(claim != legacy_id for claim in claims)):
                raise HomeAssistantError(
                    "Remove the old light entity before adopting its ID."
                )
            if replacement == legacy_id:
                return {"entity_id": legacy_id, "status": "already_adopted"}
            legacy = registry.async_get(legacy_id)
            if legacy is not None and retire:
                _retire_and_adopt(hass, registry, legacy, replacement, record)
                return {"entity_id": legacy_id, "status": "adopted"}
            if legacy is not None or not hass.states.async_available(legacy_id):
                raise HomeAssistantError("The old entity ID is still in use.")
            try:
                registry.async_update_entity(replacement, new_entity_id=legacy_id)
            except ValueError:
                raise HomeAssistantError(
                    "Home Assistant rejected the entity ID transfer."
                ) from None
            return {"entity_id": legacy_id, "status": "adopted"}

    async_register_admin_service(
        hass, DOMAIN, PREVIEW, preview, supports_response=SupportsResponse.ONLY
    )
    for action, handler in ((PREPARE, prepare), (ADOPT, adopt)):
        async_register_admin_service(
            hass,
            DOMAIN,
            action,
            handler,
            schema=(
                _CONFIRMED_ID.extend({vol.Optional("retire_disabled_legacy"): bool})
                if action == ADOPT
                else _CONFIRMED_ID
            ),
            supports_response=SupportsResponse.ONLY,
        )


def _retire_and_adopt(
    hass: HomeAssistant,
    registry: er.EntityRegistry,
    legacy: er.RegistryEntry,
    replacement: str,
    record: dict,
) -> None:
    """Soft-remove the exact disabled legacy row and transfer its ID."""
    old_config = (
        hass.config_entries.async_get_entry(legacy.config_entry_id)
        if legacy.config_entry_id
        else None
    )
    old_state = hass.states.get(legacy.entity_id)
    if (
        legacy.platform not in LAN_PROVIDERS
        or legacy.config_entry_id != record.get("legacy_entry_id")
        or legacy.id != record.get("legacy_registry_id")
        or legacy.disabled_by is None
        or old_config is None
        or old_config.domain != legacy.platform
        or old_config.disabled_by is None
        or old_config.state is not ConfigEntryState.NOT_LOADED
        or (old_state is not None and old_state.state != STATE_UNAVAILABLE)
    ):
        raise HomeAssistantError(
            "Reprepare the exact legacy light, then disable and unload its integration entry."
        )
    if old_state is not None:
        hass.states.async_remove(legacy.entity_id)
    registry.async_remove(legacy.entity_id)
    try:
        registry.async_update_entity(replacement, new_entity_id=legacy.entity_id)
    except ValueError:
        restored = registry.async_get_or_create(
            legacy.domain,
            legacy.platform,
            legacy.unique_id,
            config_entry=old_config,
            device_id=legacy.device_id,
        )
        if restored.entity_id != legacy.entity_id:
            raise HomeAssistantError(
                "The transfer and registry recovery failed. Restore the pre-migration backup."
            ) from None
        raise HomeAssistantError(
            "Home Assistant rejected the transfer. The disabled legacy record was restored."
        ) from None


def _verified_targets(
    hass: HomeAssistant, entry: ConfigEntry, devices: Mapping[str, LightSession]
) -> dict[tuple[str, str], list[str]]:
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
    return verified


def _legacy_claims(hass: HomeAssistant, identity: tuple[str, str]) -> list[str]:
    return [
        legacy.entity_id
        for legacy in er.async_get(hass).entities.values()
        if legacy.platform in LAN_PROVIDERS
        and legacy.domain == "light"
        and _legacy_identity(hass, legacy)[0] == identity
    ]


def build_preview(
    hass: HomeAssistant, entry: ConfigEntry, devices: Mapping[str, LightSession]
) -> dict:
    registry = er.async_get(hass)
    verified = _verified_targets(hass, entry, devices)
    identities = {
        legacy.entity_id: _legacy_identity(hass, legacy)
        for legacy in registry.entities.values()
        if legacy.platform in LEGACY and legacy.domain == "light"
    }
    claims = Counter(
        identity for identity, _ in identities.values() if identity is not None
    )
    rows = []
    for legacy_id, (identity, status) in identities.items():
        replacement = None
        if identity is not None:
            matches = verified.get(identity, [])
            if claims[identity] > 1 or len(matches) > 1:
                status = "ambiguous"
            elif matches:
                replacement = matches[0]
                status = "candidate"
            else:
                status = "waiting_for_ultimate_light"
        rows.append(
            {"entity_id": legacy_id, "replacement": replacement, "status": status}
        )
    return {"lights": sorted(rows, key=lambda row: row["entity_id"])}


def _legacy_identity(
    hass: HomeAssistant, legacy: er.RegistryEntry
) -> tuple[tuple[str, str] | None, str]:
    if legacy.platform == H60A6_PROVIDER:
        return None, "bluetooth_provider_required"
    if legacy.platform not in LAN_PROVIDERS or legacy.config_entry_id is None:
        return None, "manual_review"
    config = hass.config_entries.async_get_entry(legacy.config_entry_id)
    if config is None or config.domain != legacy.platform:
        return None, "manual_review"
    if legacy.platform == CORE_LAN_PROVIDER:
        device = (
            dr.async_get(hass).async_get(legacy.device_id) if legacy.device_id else None
        )
        if (
            device is None
            or config.entry_id not in device.config_entries
            or (CORE_LAN_PROVIDER, legacy.unique_id) not in device.identifiers
        ):
            return None, "manual_review"
        identity = legacy.unique_id
        sku = device.model_id
    else:
        identity = config.data.get("lan_device_id")
        sku = config.data.get("lan_sku")
        if identity == "":
            # Older LAN entries can have an empty stored fingerprint. Only
            # the loaded coordinator for the registered main light can fill it
            # from its discovery result. The IP itself is not a device ID.
            runtime = getattr(config, "runtime_data", None)
            discovered = getattr(runtime, "device", None)
            if (
                config.state is ConfigEntryState.LOADED
                and config.unique_id == legacy.unique_id
                and getattr(runtime, "unique_device_id", None) == legacy.unique_id
                and getattr(discovered, "sku", None) == sku
                and str(getattr(discovered, "ip", None)) == config.data.get("lan_ip")
            ):
                identity = getattr(discovered, "fingerprint", None)
    if (
        not isinstance(identity, str)
        or DEVICE_ID.fullmatch(identity) is None
        or not isinstance(sku, str)
        or SKU.fullmatch(sku) is None
    ):
        return None, "manual_review"
    if legacy.platform == LAN_PROVIDER:
        main_ids = {identity.replace(":", "").casefold(), identity.casefold()}
        if config.unique_id:
            main_ids.add(config.unique_id.casefold())
        if legacy.unique_id.casefold() not in main_ids:
            return None, "manual_review"
    if sku == "H60A6":
        return None, "bluetooth_provider_required"
    return (sku, identity.casefold()), "manual_review"
