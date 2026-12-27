<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Architecture

One Home Assistant installation has one Govee Ultimate hub. The hub owns the
UDP listener, the Bluetooth sessions, the saved effects and the entity
platforms. A repeat setup is refused. Unloading the hub stops its tasks,
closes the Bluetooth links and releases the socket.

## Source layout

| Path | Responsibility |
| --- | --- |
| `core/` | LAN packets, per-light command order and verification, and Platform API rules. No Home Assistant imports. |
| `transports/` | UDP and HTTPS input and output. |
| `runtime.py` | The hub: discovery, polling, and which session owns each light. |
| `ble.py` | Bluetooth sessions, through Home Assistant's Bluetooth stack and `govee-ble-local`. |
| `light.py`, `ble_light.py`, `entity.py` | Light entities for Wi-Fi lights and for the H60A6. |
| `sensor.py` | Diagnostic sensors: the active connection and the last command's result. |
| `lan_scenes.py`, `flows.py` | Govee scenes and streamed effects for Wi-Fi lights. |
| `effects.py`, `presets.py`, `diy.py`, `drawing.py` | H60A6 effects: definitions, built-in effects and their two upload formats. |
| `govee_scenes.py`, `recolour.py` | Playing an effect or a Govee scene in other colours or at another speed. |
| `effect_services.py` | Actions for effects and the ring, used by Home Control and by automations. |
| `cloud_actions.py` | Administrator actions for the optional Govee account. |
| `catalogue/` | White ranges per model and the bundled H612F scenes. |
| `home_control.json`, `static/menu.js` | What Home Control reads. |

## Wi-Fi lights

The LAN transport accepts replies only from a discovered address or for an
outstanding status request. One session per light sends its commands in order,
checks the fields it changed against a fresh status and retries at most once.
A newer command or a changed address supersedes older polls and retries.
Timeouts and unconfirmed commands are reported; state is never invented.

A Home Assistant transition is sent as paced absolute commands from a fresh
status, and the final state is verified. A newer request cancels it. After a
finished fade-out, the next turn-on restores the earlier brightness while the
hub stays loaded.

The H612F's effect list has two kinds of entry:

- **Govee scenes** (`lan_scenes.py`) are bundled. The light receives a scene's
  Bluetooth-format frames through the LAN `ptReal` command and animates it
  itself. Only the 11 scenes in `OFFERED` are listed; the others dropped
  frames on the light.
- **Streamed effects** (`flows.py`), Rainbow and Fade, are sent picture by
  picture, 25 a second, until another command arrives, the light reports that
  it is off, or the hub unloads. The streamed Rainbow replaces the light's own.
  A light that misses a status poll is put into streaming mode again when it
  answers, because a restart ends that mode.

The H612F can also be coloured in five sections (`sections.py`), each two of its
ten segments. The colours go out as the app's segment colour frames through
`ptReal` and the strip keeps them. Sections asked for within 50 ms are sent as one
picture of the whole strip. The status reply does not contain section colours, so
Home Assistant shows the last ones it sent; a change made in the Govee app is not
seen.

The status reply does not say which effect is playing. The effect shown is the
last one started from Home Assistant.

## H60A6

The H60A6's full feature set is available only over Bluetooth, and the light
accepts one connection at a time. Govee Ultimate finds it through Home
Assistant's Bluetooth stack and keeps the connection open, so commands are fast
and another app cannot take the light between them. It polls the light every
30 seconds and marks it unavailable after 95 seconds without an answer. A
command is retried once on a fresh connection. This is safe because light
commands set absolute values.

If the light also answers on the LAN, both connections belong to the same
device and entities, and the LAN session is the fallback for basic control.

The entities are the whole light, its centre panel and its ring. The 12 ring
segments have entities too, disabled by default.

An effect is one of:

- a `smooth` definition, which the light's firmware animates (`diy.py`);
- a `drawing` on the light's 133 cells, which moves cell by cell
  (`drawing.py`);
- one of Govee's 85 scenes, bundled with `govee-ble-local`. 74 of them can be
  replayed in other colours or at another speed. The other 11 are built into
  the firmware and play only as they are.

Saved effects are shared by every H60A6 and kept in Home Assistant's storage.
The same upload is not sent again while the light still shows it.

## Working beside other Govee integrations

Only one integration can listen on UDP 4002. If the port is taken when the hub
starts, Govee Ultimate loads without its LAN listener and Wi-Fi lights, and its
Bluetooth lights and actions keep working. Reload the integration after
removing the other listener. Diagnostics report `lan_listener` as `bound`,
`occupied` or `no_ipv4`.

## Govee account

The Platform API client is optional. It uses HTTPS with bounded responses and
one shared pace per account. Each action finds the light in the account by the
device ID learned from LAN discovery, so the light must have answered on the
LAN since the hub started, including the H60A6.

## Home Control

Home Control reads `home_control.json`. It declares which lights belong to
Govee Ultimate, the `play_effect` and `set_effect` actions, and the catalogue
of effects and scenes with their pictures, colours and speeds.
`scripts/generate_home_control.py` generates the file.

`static/menu.js` uses only Home Control's documented plugin API, version 1. It
adds the ring painter to the H60A6's popup, and a page under **Settings →
Govee** with each light's connection, saved effects and account scenes. The
script contains no household data and is the same for every caller. It is served
with `Cache-Control: no-store`, so an old copy cannot outlive an update.

The two integrations do not import each other. The effects also work without
Home Control.
