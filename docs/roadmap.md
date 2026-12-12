<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Roadmap

Order and acceptance come from §13 of the design specification and
[confirmed decisions](decisions.md). See [testing](testing.md) for evidence.

| ID | Status | Requirement and acceptance |
| --- | --- | --- |
| P0.1 | complete | Integration scaffold, deterministic metadata generation and single-hub flow implemented. Lint, metadata checks, and hub creation, duplicate rejection and lifecycle tests passed in [CI](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/48861922866). |
| P0.2 | complete | [GitHub validation](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/48862689667) passed. Marketplace installed main commit `c7aa0f4`. Home Assistant created one hub and rejected a second attempt. |
| P1.1 | blocked | R-DEV, R-CTL. LAN controls, state verification, and scenarios 1, 2, 3 and 7 pass automated checks. H60A6 and H80A4 power passed on hardware. UDP 4002 ownership conflicts with the existing H60A6 integration and H612F did not answer. Real brightness, RGB, white and the 24-hour test remain open. See [evidence](testing.md). |
| P2.1 | planned | R-SCN-1, R-SEG. Verify independent H60A6 ring and center, animated Ocean scene and recovery from an interrupted upload. Test proxy support if a proxy is available. |
| P3.1 | planned | R-SCN-2, R-MUS. Verify the owner's selected DIY scene, invalid-key repair and compliance with cloud rate limits. Document local DIY findings. |
| P4.1 | planned | R-SCN-5. Measure frame rate per device and transport. Play moving points on H60A6 and restore the previous state when stopped. |
| P5.1 | planned | §7. Verify each Home Control page against the approved reference, pass manifest checks and scenario 10. |
| P6.1 | planned | §11. Prepare migration mapping, manual, changelog and HACS release. Verify one supervised migration, then the rest, preserving dashboards and scripts. |
