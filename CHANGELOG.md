<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Changelog

## 0.4.1

- The H612F's section lights show their own colours. Version 0.4.0 addressed ten
  segments where the strip takes five over Wi-Fi, which coloured all of it.
- A light that answers while the integration is being reloaded no longer stays
  unavailable until Home Assistant is restarted.

## 0.4.0

- The H612F strip can show several still colours. It has five section lights,
  disabled by default. Enable all five and Home Control treats the strip as a
  light made of zones, so an auto scene gives each section a colour. The strip
  holds the colours itself; nothing is streamed. Disable a section light to go
  back to one colour. This is a trial and has not been seen on a strip yet.

## 0.3.2

- A Wi-Fi strip that drops off the network while it plays Rainbow or Fade goes
  back to the effect when it returns. It used to stay in its own white or
  colour until the effect was started again.

## 0.3.1

The first release since 0.2.2. Version 0.3.0 was not published.

### Before you update

- **The H60A6 connects directly over Bluetooth.** It no longer needs the H60A6
  Local integration. Disable that integration, because the light accepts one
  Bluetooth connection at a time. See the
  [migration guide](docs/manual/migration.md) to keep your entity IDs.
- **These actions were removed:** `apply_ring_design`, `get_fixture_state`,
  `get_segment_state`, `list_local_scenes`, `load_ring_design`,
  `migration_adopt`, `migration_prepare`, `migration_preview`,
  `play_local_scene`, `save_ring_design`, `set_segment_brightness`,
  `set_segment_color`, `set_segments` and `stop_effect`. Start scenes with
  `light.turn_on` and colour the ring with `paint_ring`.
- **`play_effect` changed.** It now starts an effect that keeps playing, instead
  of a short preview. Update automations that use it.
- **Home Control 0.54.0 or later is needed** for the effects in Home Control.
  Older versions refuse this version's declaration.

### H60A6 ceiling light

- All 85 Govee scenes play over Bluetooth without the cloud. 74 of them can be
  played in other colours or at another speed.
- 14 built-in effects, ten smooth ones and four pictures.
- Your own effects, with `save_effect`, `delete_effect` and `list_effects`.
- Separate entities for the centre panel and the ring, and for each ring
  segment (disabled by default).
- A ring painter in Home Control. It paints each ring wedge and each cell of the
  centre as soon as you pick a colour, and has undo.
- White is reported as white, not as an orange tint.

### H612F light strip

- 11 Govee scenes play over Wi-Fi. The others dropped frames on the strip and
  are not offered.
- Rainbow flows along the strip, and Fade cross-fades the whole strip from one
  colour to the next. Both take your own colours and speed.

### Home Control

- Effects and scenes are in each light's popup, in groups and with pictures that
  show how they look on the light.
- An effect can be played in up to five colours of your choice (`set_effect`).
- Settings → Govee shows each light's connection, saved effects and account
  scenes.

## 0.2.2

- Add Home Control pages for per-light brightness, categorized H60A6
  scenes, saved DIY playback, ring segment colors and music.
- Add a bounded H60A6 moving-point preview with a custom palette,
  logical segment order and browser-local settings.
- Read the H60A6's current ring colors and brightness and offer a
  separate center color control.
- Decode H60A6 ring groups by number and reject incomplete Bluetooth
  bursts before verifying a ring update.
- Use complete ring snapshots when editing a segment selection and verify
  that colors outside the selection are preserved.
- Retry H60A6 status reads after an incomplete Bluetooth burst or a fresh
  advertisement even when its contents did not change.
- Design H60A6 ring colors with gradients, color sampling and mirroring.
  Save one design per light in Home Assistant and verify changes by Bluetooth.
- Save and filter scene favorites separately for each light in the
  current Home Control browser.
- Add administrator-only migration preview and single-light entity ID
  handover. The live pilot preserved the main entity IDs for two H80A4
  lights and one H612F.
- Honor Home Assistant brightness and color transitions on LAN lights.
- Show Govee cloud segment controls and switches for models that
  advertise them.

The H60A6 hardware test verified one ring segment's color and brightness
and restored the original ring, center and power state. H60A6 ring
control requires the H60A6 Local provider and a working Bluetooth
connection. See the [roadmap](docs/roadmap.md) for remaining qualification.
