<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Govee Ultimate

An unofficial Home Assistant integration that controls Govee lights locally,
over Wi-Fi or Bluetooth. A Govee account is optional.

## Supported lights

| Model | Connection | What works |
| --- | --- | --- |
| H60A6 ceiling light | Bluetooth | Power, brightness, colour, white, separate centre and ring, ring segments, 85 Govee scenes, 14 built-in effects and your own effects |
| H612F light strip | Wi-Fi (LAN) | Power, brightness, colour, white, transitions, 11 Govee scenes, and streamed Rainbow and Fade effects |
| H80A4 | Wi-Fi (LAN) | Power, brightness, colour, white and transitions |

Other Govee lights that answer Govee's LAN Control are added with power,
brightness, colour and white. They have not been tested.

## Requirements

- Home Assistant 2026.10.4 or later.
- **Wi-Fi lights:** turn on **LAN Control** for each light in the Govee Home
  app. The light and Home Assistant must be on the same network.
- **H60A6:** a Bluetooth adapter that Home Assistant can use, within range of
  the light.
- **Optional:** [Home Control](https://github.com/bora-yarkin/home-control)
  0.54.0 or later, for the scene pictures, colour choices and ring painter.

Only one integration can listen for Govee lights on the network (UDP port
4002). Disable other Govee LAN integrations, such as Govee Lights Local. The
[migration guide](docs/manual/migration.md) explains how to replace one.
While another one holds the port, Govee Ultimate starts without its Wi-Fi
lights.

## Install through HACS

1. In Home Assistant Marketplace (HACS), add
   `https://github.com/berkkayhan34-sys/Govee-Ultimate` as a custom
   repository of type Integration.
2. Download the latest version.
3. Restart Home Assistant.
4. Open **Settings → Devices & services → Add integration → Govee Ultimate**
   and confirm. Your lights are found automatically.

### Upgrading from 0.2.2

- The H60A6 no longer needs the H60A6 Local integration. Disable it, so that
  the two do not compete for the light's Bluetooth connection. Govee Ultimate
  adds its own entities for the light; the
  [migration guide](docs/manual/migration.md) shows how to keep your entity IDs.
- `play_effect` now starts an effect that keeps playing, instead of a short
  preview.
- These `govee_ultimate` actions were removed. Update automations and scripts
  that use them:
  `apply_ring_design`, `get_fixture_state`, `get_segment_state`,
  `list_local_scenes`, `load_ring_design`, `migration_adopt`,
  `migration_prepare`, `migration_preview`, `play_local_scene`,
  `save_ring_design`, `set_segment_brightness`, `set_segment_color`,
  `set_segments`, `stop_effect`.
  To play a scene, use `light.turn_on` with the scene as the effect. To colour
  the ring, use `paint_ring`.

## Scenes and effects

Scenes and effects are in each light's effect list, so they work from any
dashboard, automation or script through `light.turn_on`. With Home Control
they are also in the light's popup, with pictures.

These actions add more control:

| Action | What it does |
| --- | --- |
| `govee_ultimate.set_effect` | Starts an effect or scene on one or more lights, in up to five colours of your choice and at a chosen speed |
| `govee_ultimate.play_effect` | Starts an effect or scene on an H60A6, optionally in one colour and at a chosen speed |
| `govee_ultimate.save_effect` | Saves your own H60A6 effect, which then appears in the light's effect list |
| `govee_ultimate.list_effects`, `govee_ultimate.delete_effect` | List or delete your saved effects |
| `govee_ultimate.paint_ring` | Sets the colours of the H60A6's ring wedges and centre |
| `govee_ultimate.read_ring` | Returns the colours and brightness the H60A6 last reported |
| `govee_ultimate.list_lights` | Lists your lights with their model and connection |

Scenes built into a light's firmware play only as they are, without a choice
of colour or speed. On the H612F, `set_effect` works with Rainbow and Fade
only; start its other scenes with `light.turn_on`.

In Home Control, administrators can open **Settings → Govee** to see each
light's connection and delete saved effects. The ring painter for the H60A6
sets each ring wedge and centre cell to its own colour.

## Govee account features (optional)

DIY scenes, snapshots and music modes stored in your Govee account run through
Govee's cloud. To use them, open **Settings → Devices & services → Govee
Ultimate → Configure** and enter a Govee Platform API key. Local control works
without a key. The light must have LAN Control turned on, including the H60A6.

- `govee_ultimate.list_diy_scenes` and `govee_ultimate.play_diy_scene`: DIY
  scenes.
- `govee_ultimate.cloud_capabilities`: the snapshots, music modes, segments
  and switches Govee reports for a light.
- `govee_ultimate.play_cloud_snapshot`, `govee_ultimate.play_cloud_music` and
  `govee_ultimate.play_factory_scene`: start a snapshot, a music mode or an
  original Govee scene.
- `govee_ultimate.set_cloud_segments` and `govee_ultimate.set_cloud_toggle`:
  change segments and switches.

These actions are for administrators. The ones that change a light also need
`confirm: true`.

## Development

See the [development checks](docs/testing.md),
[architecture](docs/architecture.md) and [roadmap](docs/roadmap.md).

Licensed under GPL-3.0-or-later. Govee Ultimate is an independent project and
is not affiliated with Govee.
