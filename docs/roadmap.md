<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Roadmap

Order and acceptance come from §13 of the design specification and
[confirmed decisions](decisions.md). See [testing](testing.md) for evidence.

| ID | Status | Requirement and acceptance |
| --- | --- | --- |
| P0.1 | complete | Integration scaffold, deterministic metadata generation and single-hub flow implemented. Lint, metadata checks, and hub creation, duplicate rejection and lifecycle tests passed in [CI](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/48861922866). |
| P0.2 | complete | [GitHub validation](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/48862689667) passed. Marketplace installed main commit `c7aa0f4`. Home Assistant created one hub and rejected a second attempt. |
| P1.1 | complete | R-DEV, R-CTL. All three models passed power, RGB, brightness and white checks through the installed providers. Both H80A4 fixtures reported fresh LAN state at 4000 K. Final configuration leaves one UDP 4002 receiver and uses Bluetooth for H60A6. The native Ultimate UDP path has automated coverage. The 24-hour test was waived. See [evidence](testing.md). |
| P2.1 | in_progress | R-SCN-1, R-SEG. H60A6 success cases through the existing Bluetooth provider include ring and center operations, three simultaneous ring segments, and an extended A4 Ocean upload with matching native scene code. A plain RGB command worked after an interrupted upload. Standalone Home Assistant Bluetooth, full catalogue and region qualification, and optical validation remain open. Test proxy support if a proxy is available. |
| P3.1 | in_progress | R-SCN-2, R-MUS. Home Assistant options, invalid-key repair, DIY listing and activation, saved snapshot and music actions have automated coverage. Govee acknowledged the live H60A6 GTA VI and H612F music actions. GTA VI powered on the fixture, and both fixtures returned to their original power. Active DIY scene ID and audio response were not observed. This account advertised no saved snapshots. Local DIY playback remains unverified. |
| P4.1 | in_progress | R-SCN-5. Moving-point rendering, candidate Razer encoding, and player shutdown pass offline checks. LAN transmission did not yield a matching ring readback. Independent Bluetooth replies confirmed moving positions and ring restoration. A 12 fps request sent 31 frames over six seconds during status polling. The H60A6 preset stays at the qualified 5 fps setting. Maximum rate and qualification of other models remain pending. |
| P5.1 | in_progress | The live Home Control loader accepted the declaration and served the expected menu script. Device brightness, categorized scenes, DIY playback, multi-select ring color, capability-driven music controls and bounded effect previews with palette, direction and browser-local settings are implemented. Live scenario 10, scene details, advanced segment editing, additional effects and remaining visual comparisons are open. |
| P6.1 | planned | §11. Prepare migration mapping, manual, changelog and HACS release. Verify one supervised migration, then the rest, preserving dashboards and scripts. |
