<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Moving to Govee Ultimate

Use this guide to replace another Govee integration, such as Govee Lights
Local, Govee Lights ++ or H60A6 Local, and keep your entity IDs. It also
covers the H60A6 when you upgrade from Govee Ultimate 0.2.2.

Earlier versions had `migration_preview`, `migration_prepare` and
`migration_adopt` actions for this. They were removed in 0.3.1. Lights that
were already moved with them keep their entity IDs.

## Before you start

1. [Back up Home Assistant](https://www.home-assistant.io/common-tasks/general/#backups).
2. Write down the entity ID of each light you are moving.
3. Check what uses each light: dashboards, automations, scripts and scenes.
   Automations that use a device instead of an entity must be edited by hand,
   because the new light is a new device.

## Move the lights

1. While the old integration still runs, open each old light's settings and
   change its entity ID, for example by adding `_old`. This frees the original
   ID.
2. In **Settings → Devices & services**, disable the old integration's entries.
   Wi-Fi lights need UDP port 4002, and the H60A6 accepts only one Bluetooth
   connection, so the old and new integrations cannot share them.
3. Reload Govee Ultimate, or add it if it is not set up yet. Wait for the lights
   to appear.
4. Turn each new light on and off to check that it is the right one.
5. Open the new light's settings and enter the original entity ID.
6. Test the dashboards, automations, scripts and scenes you noted.
7. When everything works, delete the old integration.

Effect names can differ between integrations. Check automations that start an
effect by name.

## Go back

Rename or remove the Govee Ultimate entity, disable Govee Ultimate, enable the
old integration and give its light the original entity ID again. If that does
not work, restore the backup.
