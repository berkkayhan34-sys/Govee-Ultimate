<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Roadmap

Order and acceptance come from §13 of the design specification and
[confirmed decisions](decisions.md). See [testing](testing.md) for evidence.

| ID | Status | Requirement and acceptance |
| --- | --- | --- |
| P0.1 | complete | Integration scaffold, deterministic metadata generation and single-hub flow implemented. Lint, metadata checks, and hub creation, duplicate rejection and lifecycle tests passed in [CI](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/48861922866). |
| P0.2 | complete | [GitHub validation](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/48862689667) passed. Marketplace installed main commit `c7aa0f4`. Home Assistant created one hub and rejected a second attempt. |
| P1.1 | blocked | R-DEV, R-CTL. LAN controls, state verification, and scenarios 1, 2, 3 and 7 pass automated checks. H60A6 and H80A4 power passed on hardware. Coexistence mode leaves occupied UDP 4002 to its current owner. The live candidate started without binding occupied UDP 4002. H612F did not answer. Real brightness, RGB and white remain open. The owner waived the 24-hour test. See [evidence](testing.md). |
| P2.1 | in_progress | R-SCN-1, R-SEG. H60A6 ring/center packet encoding, legacy A3 encoding and failed-write handling pass offline checks. Live HA ring/center actions via H60A6 Local Bluetooth returned matching provider state. Ocean activation matched the scene code read back over BLE on H60A6. Direct HA Bluetooth, A4, catalogue, regions, optical motion and hardware upload recovery are pending. Test proxy support if a proxy is available. |
| P3.1 | in_progress | R-SCN-2, R-MUS. Official DIY read path passes offline contract tests, including invalid key and local rate limits. HA configuration and repairs, DIY playback, snapshots and music are pending. GTA VI was absent from the local light catalogue and no Platform API account was configured. Local DIY playback remains unverified. |
| P4.1 | in_progress | R-SCN-5. Moving-point rendering, candidate Razer encoding, and player shutdown pass offline checks. A three-second HA preview submitted 14 frame datagrams without binding UDP 4002 and restored the reported power state. A follow-up submitted 58 frames in 12 seconds. Three BLE status replies did not match the moving segment pattern. Effects file, physical playback, per-device/transport measurement and device restoration are pending. |
| P5.1 | in_progress | Home Control v1 declaration, admin settings, light and scene rows, and a bounded preview are implemented. The live Home Control loader accepted the declaration and served the expected menu script. Detailed pages, reference comparison and slider scenario 10 remain open. |
| P6.1 | planned | §11. Prepare migration mapping, manual, changelog and HACS release. Verify one supervised migration, then the rest, preserving dashboards and scripts. |
