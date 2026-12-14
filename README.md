<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Govee Ultimate

An unofficial Home Assistant integration for local-first control of Govee lighting.

## Features and requirements

The integration uses a single hub entry. Enable LAN Control in Govee Home
for each fixture. When UDP 4002 is occupied, Ultimate starts its actions
without taking over the existing LAN listener.

For an H60A6 with H60A6 Local and Bluetooth configured, open the scene
page from **Home Control → Settings → Govee Ultimate → your light**.
Scene details offer native playback and an optional original preset
from the Govee Platform API. The star saves a scene to **Favorites**
for that light in the current browser. Open **Effects** for the moving-point
preview, which requires a powered-on light and an observable static RGB ring.
Use **Stop preview** to end it early. Ultimate verifies the original colors
when the device remains in static RGB mode.
`govee_ultimate.play_local_scene` loads a scene from the H60A6 Local
catalogue and checks the device's Bluetooth response.
`govee_ultimate.set_segments` applies one color to selected ring
segments in static RGB mode and checks the reported segment colors.
The separate segment brightness action checks both the selected levels
and the rest of the ring. Color and brightness readback were verified
on an H60A6 using the H60A6 Local provider.
The **Ring design** page lets you paint individual wedges on the ring.
Switch to segment selection for gradients and color sampling, or mirror
the whole draft. You can open it or start a draft while the light is off. It can
save one design per light in Home Assistant. Applying the draft requires a
fresh static RGB reading and explicit confirmation.

For account DIY scenes, use **Settings → Devices & services → Govee
Ultimate → Configure** to enter a Govee Platform API key. The optional
`govee_ultimate.list_diy_scenes` action lists the target's scene names.
`govee_ultimate.play_diy_scene` uses an exact name and explicit confirmation.
The `govee_ultimate.cloud_capabilities` action lists snapshots and music modes. Use
`play_cloud_snapshot` or `play_cloud_music` to start an advertised feature.

Dashboard authors can use the authenticated [capabilities command](docs/architecture.md#capability-discovery).

See the [roadmap](docs/roadmap.md) for implementation and hardware acceptance.
For an existing installation, see the [migration preview and pilot](docs/manual/migration.md).

## Install through HACS

1. In Home Assistant Marketplace (HACS), add
   `https://github.com/berkkayhan34-sys/Govee-Ultimate` as a custom Integration repository.
2. Download the latest stable version offered by HACS.
3. Restart Home Assistant when prompted, then open **Settings → Devices & services → Add integration → Govee Ultimate**.
4. Confirm setup and verify that the hub is listed once. A repeat setup reports that it is already configured.

See [development checks](docs/testing.md) and [architecture](docs/architecture.md).

Licensed under GPL-3.0-or-later. Govee Ultimate is an independent project.
