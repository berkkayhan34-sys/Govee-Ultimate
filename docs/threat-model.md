<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Threat model

## What is protected

- The optional Govee Platform API key.
- Control of the lights.
- Household details: device IDs, network and Bluetooth addresses, and the names
  of account scenes.

UDP and Bluetooth messages, cloud replies and action data are untrusted. Their
size, range and duration are bounded where they enter.

## Installation

The trust boundary is the GitHub source installed into Home Assistant. CI has
read-only access to the repository and pins its actions. The integration has one
runtime package, `govee-ble-local`, pinned to an exact version. The scene
catalogues are bundled, so playing a scene downloads nothing.

## LAN

Discovery uses only the IPv4 interfaces enabled in Home Assistant and one
exclusive socket on UDP port 4002. A discovery reply must report the address it
came from. A status reply must match a pending query to that address.

Govee's LAN protocol has no authentication. A hostile device on the same network
can control the lights or pretend to be one. Do not expose ports 4001 to 4003 to
untrusted networks.

LAN power-off is refused for an H60A6 whose Wi-Fi firmware is older than 1.00.49
or unknown, because that light can restart and turn back on.

## Bluetooth

Lights are found by their advertised name and model. A nearby device could
advertise the same name. It would receive light commands only; no account data or
credentials are sent over Bluetooth.

The integration sends light commands only: power, colour, brightness, scenes and
effects. It never sends firmware or factory-reset commands. Effect definitions
are validated before they are uploaded.

## Actions and permissions

| Actions | Who can run them |
| --- | --- |
| Govee account actions (`list_diy_scenes`, `play_diy_scene`, `cloud_capabilities`, `play_cloud_*`, `play_factory_scene`, `set_cloud_*`) | Administrators. Actions that change a light also need `confirm: true`. |
| Effect and ring actions (`play_effect`, `set_effect`, `save_effect`, `delete_effect`, `list_effects`, `list_lights`, `read_ring`, `paint_ring`) | Any signed-in Home Assistant user, because Home Control calls them for everyone. |

Known limits of the second group:

- They do not check per-entity permissions, so a user who is restricted to some
  lights can still use them on the others.
- `list_lights` returns each light's Bluetooth address.
- Any signed-in user can save or delete a custom effect.

## Govee account

The API key is stored in the hub's options in Home Assistant. The options form
never shows it, and it is sent only in a request header to Govee's official
HTTPS API. Redirects are disabled, response size and duration are bounded, and
error texts from Govee are not passed on. A rejected key creates a repair issue
that does not contain the key.

Starting an account scene resolves the exact name in that light's current
catalogue, then checks the account and the light again before one command is
sent. That command is not retried.

## Home Control script

The menu script is public to anyone who can reach Home Assistant. It contains no
household data or credentials. Home Control loads it for administrators only.
The script keeps the ring painter's last drawing in the browser's local storage.

## Diagnostics and logs

Downloaded diagnostics contain models, Wi-Fi firmware versions, connection
status and the last command's result. They leave out device IDs, addresses and
credentials. Home Assistant's log can contain a light's Bluetooth address, so
check a log before sharing it.
