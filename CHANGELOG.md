<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Changelog

## Unreleased

- Play H60A6 presets that require only a scene activation. Verify device
  power and the returned scene code using fresh Bluetooth status.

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
