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
| `candidate` | A Govee Lights ++ main light has a matching model and device ID on an available Ultimate LAN entity. Verify the physical fixture before using the suggested ID. |
| `waiting_for_ultimate_light` | A recognized old light has no available matching Ultimate entity. Check discovery and which integration owns UDP 4002. |
| `ambiguous` | Multiple old or new entities claim the same replacement. Resolve the identity conflict before moving anything. |
| `bluetooth_provider_required` | Keep H60A6 Local for the functions that still depend on its Bluetooth session. |
| `manual_review` | No verified automatic match is available, for example a segment or an older integration without a supported identity. |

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

The preview does not reserve or transfer entity IDs. Duplicated names
do not prove a match and must not be used to pick a replacement.

## Rollback

Stop using the Ultimate replacement, restore the old provider and its
original entity ID, and confirm it again owns the expected transport.
If its settings or registry references cannot be restored through
Home Assistant, restore the pre-pilot full backup. Verify the original
entity's device state and exercise its saved dashboard and automation
references before migrating any additional light.
