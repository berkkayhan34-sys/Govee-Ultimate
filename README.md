<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Govee Ultimate

An unofficial Home Assistant integration for local-first control of Govee lighting.

## Current development scope

Phase 0 provides a single installable hub entry. Lighting control starts in Phase 1.
See the [roadmap](docs/roadmap.md) for implementation and acceptance status.

## Test installation

1. In Home Assistant Marketplace (HACS), add
   `https://github.com/berkkayhan34-sys/Govee-Ultimate` as a custom Integration repository.
2. Once the branch used for installation contains the integration, download it.
3. Restart the test instance if needed, then open **Settings → Devices & services → Add integration → Govee Ultimate**.
4. Confirm setup and verify that the hub is listed once. A repeat setup reports that it is already configured.

See [development checks](docs/testing.md) and [architecture](docs/architecture.md).

Licensed under GPL-3.0-or-later. Govee Ultimate is an independent project.
