<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Migration preview and pilot

In Home Assistant, open **Developer Tools → Actions** and run
`govee_ultimate.migration_preview` as an administrator.

~~~yaml
action: govee_ultimate.migration_preview
data: {}
~~~

This reads the entity registry and the current Ultimate LAN lights. It
does not send Govee commands or change entity IDs, dashboards, or
configuration entries. Keep the returned household entity names private.

| Status | Meaning |
| --- | --- |
| `candidate` | A Govee Lights ++ or Home Assistant Govee Lights Local main light has a matching model and device ID on an available Ultimate LAN entity. Verify the physical fixture before using the suggested ID. |
| `waiting_for_ultimate_light` | A recognized old light has no available matching Ultimate entity. Check discovery and which integration owns UDP 4002. |
| `ambiguous` | Multiple old or new entities claim the same replacement. Resolve the identity conflict before moving anything. |
| `bluetooth_provider_required` | Keep H60A6 Local for the functions that still depend on its Bluetooth session. |
| `manual_review` | No verified automatic match is available, for example a segment or an older integration without a supported identity. |

Core's Govee Lights Local integration provides the same fingerprint as
the main light's unique ID and the linked device identifier. Ultimate
requires both to match and takes the model from that same device before
preparing a handover. See the [Core light implementation](https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/govee_light_local/light.py).
Some older Govee Lights ++ entries have an empty stored device fingerprint.
The preview can recover it while the legacy main light is loaded and its
LAN discovery agrees with the registered entry's model and address.
Prepare its handover before disabling the old provider. The address
alone cannot identify a replacement.

## Pilot gate

The hardware checklist must pass for the candidate's required features
before a pilot. While Govee Lights ++ owns UDP 4002, Ultimate can serve
actions through existing providers but may have no native LAN light to
list as a replacement. Retain the existing provider until the pilot
window. Use [the Home Assistant backup and restore procedure](https://www.home-assistant.io/common-tasks/general/#backups)
to create and retain a full recovery point before a supervised cutover.

The pilot must confirm the same physical light and model, preserve the
old entity ID, and verify every dashboard, script, automation and Home
Control scene that uses it. Record the original ID, config entry and UDP
owner before changing anything. If the old and new integrations cannot
coexist on the listener, verify the proposed mapping before removing
any registry entry. Stop if a required control or reference fails.
For automations or scripts that pass `transition`, exercise the
transition on the native replacement as part of the compatibility check.
The entity ID alone cannot preserve behavior for unsupported attributes.

### Transfer one entity ID

1. Choose a main light from the Govee Lights ++ or Home Assistant Govee Lights Local preview. It may be
   `waiting_for_ultimate_light` while the legacy provider owns UDP 4002.
   Confirm its physical identity and keep the full backup before proceeding.
2. While the old light is still registered, run
   `govee_ultimate.migration_prepare` with its exact `legacy_entity_id` and
   `confirm: true`. A new preparation replaces the previous single-light
   plan. The plan survives a Home Assistant reload.
3. During the supervised cutover, disable the old provider's applicable
   config entries, release its LAN listener, and wait for Ultimate to
   discover the verified replacement. If the old provider controls other lights, plan that
   interruption and keep their registry entries until each cutover.
4. Run `govee_ultimate.migration_adopt` with the same `legacy_entity_id`
   and `confirm: true`. If the old registry row is still present, set
   `retire_disabled_legacy: true`. This only applies to the exact row
   stored by the preparation, after its config entry is disabled and
   unloaded. Home Assistant keeps the retired record for recovery.
   The action refuses a missing replacement, an active old light or
   competing claims. A repeat of a successful adoption
   reports the ID is already adopted. The private plan contains only the
   selected entity ID, model, LAN identity and Home Assistant registry IDs.
   It contains no credentials. Prepare again if the plan was saved before
   registry IDs were added.
5. Verify the new entity under its original ID. Exercise its links from
   dashboards, scripts and Home Control scenes before preparing the next
   light. Device IDs may differ even though the entity ID is preserved.
   Review automations that target device IDs separately.

Both actions require a Home Assistant administrator. The transfer changes
one registry name and sends no Govee commands.

## Rollback

If no references have been changed, use the retained full backup for
rollback. This restores the original registry and provider configuration
together. For a manual rollback, free the reused entity ID by renaming or
removing the Ultimate entity before restoring the old provider and its
original ID. Confirm that the old provider again owns the expected transport.
If its settings or registry references cannot be restored through
Home Assistant, restore the pre-pilot full backup. Verify the original
entity's device state and exercise its saved dashboard and automation
references before migrating any additional light.
