<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Roadmap

Order and acceptance come from §13 of the design specification and
[confirmed decisions](decisions.md). See [testing](testing.md) for evidence.

| ID | Status | Requirement and acceptance |
| --- | --- | --- |
| P0.1 | complete | Integration scaffold, deterministic metadata generation and single-hub flow implemented. Lint, metadata checks, and hub creation, duplicate rejection and lifecycle tests passed in [CI](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/48861922866). |
| P0.2 | complete | [GitHub validation](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/48862689667) passed. Marketplace installed main commit `c7aa0f4`. Home Assistant created one hub and rejected a second attempt. |
| P1.1 | blocked | R-DEV, R-CTL. LAN controls, state verification, and scenarios 1, 2, 3 and 7 pass automated checks. H60A6 and H80A4 power passed on hardware. Coexistence mode leaves occupied UDP 4002 to its current owner. Live coexistence verification is pending and H612F did not answer. Real brightness, RGB and white remain open. The owner waived the 24-hour test. See [evidence](testing.md). |
| P2.1 | in_progress | R-SCN-1, R-SEG. H60A6 ring/center packet encoding, legacy A3 encoding and failed-write handling pass offline checks. HA ring/center actions can use H60A6 Local Bluetooth. Direct HA Bluetooth, A4, catalogue, regions, Ocean playback and hardware recovery are pending. Test proxy support if a proxy is available. |
| P3.1 | in_progress | R-SCN-2, R-MUS. Official DIY read path passes offline contract tests, including invalid key and local rate limits. HA configuration and repairs, DIY playback, snapshots and music are pending. Local DIY playback remains unverified. |
| P4.1 | in_progress | R-SCN-5. Moving-point rendering, candidate Razer encoding, and player shutdown pass offline checks. The HA preview action sends bounded frames without binding UDP 4002. Effects file, physical playback, per-device/transport measurement and device restoration are pending. |
| P5.1 | planned | §7. Verify each Home Control page against the approved reference, pass manifest checks and scenario 10. |
| P6.1 | planned | §11. Prepare migration mapping, manual, changelog and HACS release. Verify one supervised migration, then the rest, preserving dashboards and scripts. |
