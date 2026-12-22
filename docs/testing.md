<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Verification

Use Python 3.14 through uv. The test harness pins Home Assistant 2026.10.4.
Home Assistant tests run on Linux (including GitHub Actions).

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/generate_services.py --check
uv run --locked python scripts/generate_home_control.py --check
uv run --locked pytest
node --test tests/frontend/*.cjs
```

The `generate_home_control.py` and `node` checks are not part of the GitHub
workflow, so run them locally. The GitHub workflow also runs Hassfest and HACS.

## 0.3.1

On 2026-12-22 the commands above passed on Linux with Home Assistant 2026.10.4:
99 Python tests and 28 frontend tests. Hassfest reported no invalid
integration. HACS validation runs only on GitHub.

Watched on the lights by the owner:

| Light | Checked | Date |
| --- | --- | --- |
| H60A6 | The smooth built-in effects and the 11 scenes built into the firmware | 2026-12-17 and 2026-12-18 |
| H60A6 | Ring painter with a centre of several colours | 2026-12-18 |
| H612F | The 11 offered Govee scenes, and the LAN stream settings used for Rainbow | 2026-12-17 and 2026-12-18 |

Not checked: other Govee models, several H60A6 lights at once, Bluetooth
proxies, account snapshots, and whether music modes react to sound.

## Development log

The sections below are dated records of earlier versions, kept as evidence. Up
to and including "H60A6 ring design" they describe 0.2.2 and its candidates,
which used the H60A6 Local integration for Bluetooth. Many actions and pages
named there no longer exist. Do not follow them as test instructions for the
current version.

Phase 0 tests verify hub creation, duplicate setup rejection, deletion and
creation again, and generated translation freshness. The three GitHub jobs
must pass. Follow the README's installation instructions on a test instance.
Confirm the integration is loaded and the second setup is rejected.

Run the LAN protocol and state tests with only Python:

```powershell
$env:PYTHONPATH = "custom_components/govee_ultimate"
python -m unittest discover -s tests/core -v
```

The Home Assistant test drives discovery and the normal `light.turn_on`
and `light.turn_off` service paths against an isolated LAN transport.

2026-12-11 LAN read-only check: discovery and status replied from one H60A6
(Wi-Fi firmware 1.00.49) and two H80A4 fixtures (1.00.29). H612F did not
reply in that check. This initial check established status communication only.

The Phase 1 candidate `6003f44` was installed on Home Assistant 2026.12.2.
One H60A6 (Wi-Fi 1.00.49) and one H80A4 (Wi-Fi 1.00.29) confirmed power-on
and power-off over LAN through the Home Assistant light UI. Both were
restored to their initial off state. A follow-up poll still reported the
H60A6 off after the previously reported reboot window.

H612F was present in the Home Assistant device registry but did not answer
a status query at its saved LAN endpoint. The Phase 1 candidate bound UDP
4002 and the existing H60A6 integration reported dropping into send-only
mode. The Phase 0 package was restored to keep the existing installation
working. The full model, colour and brightness checks remain open.
An independent follow-up sent three status queries from an ephemeral port.
All three fixtures answered on UDP 4002 and none answered on the sending
port, so choosing a different client port does not resolve this conflict.

## Device tests for later phases

Use real captures or trustworthy independent reference vectors for packets.
Use simulated failures at transport boundaries and test each scenario in
specification §10.3. Run hardware acceptance per SKU and record the firmware,
transport, expected behavior and observation. Ask the owner for the exact
device and time window before any test that changes a light. Obtain separate
authorization for a live restart.

## Phase 2–4 offline checks

The core suite verifies the ring and center masks, the length-tagged A3
sequence and aborted writes, DIY response correlation and request limits,
and distinct rendered frames and Razer binary commands. The player tests verify that
stop and cancellation run cleanup even if the disarm write fails.
The expected packets come from [protocol evidence](protocol.md). The BLE
test inputs are synthetic examples constructed from the documented
layout. The Razer arm packet is a published example. The offline tests
do not connect to Bluetooth, a live cloud account or any light.

The owner waived the 24-hour test and set a three-minute maximum per
test until Phase 5. A passed protocol test does not confirm runtime or
hardware acceptance.

## Coexistence smoke test

Leave the current UDP 4002 owner installed. Check Ultimate diagnostics
for `lan_listener: occupied` and verify that its actions are registered.
On a configured H60A6 Local main light, try the ring and center separately
through `govee_ultimate.set_segment_color`. Restore the original fixture
state. Run `govee_ultimate.play_effect` only while the fixture is on, with
a short duration. Its response counts transmitted frames. Actual motion,
frame rate, and restored appearance require independent observation.

2026-12-12, Home Assistant 2026.12.2, live candidate `50d0928`:
Ultimate reported UDP 4002 occupied and loaded without its own LAN
listener. The configured H60A6 Local provider routed the ring and
center actions through Bluetooth. Both zone entities reported the
requested RGB values. These are provider-side state results, not
optical or Bluetooth notification measurements. The three-second LAN
preview submitted 14 datagrams containing color frames at the requested
5 fps, and the original reported main power state was restored. The
test has no visual measurement, so it does not establish movement,
physical zone order, maximum frame rate, or restored appearance on the
fixture. The launch-only test automation was removed from configuration.
Home Assistant responded with HTTP 200 after the test.

## Live Ocean and frame readback

On 2026-12-12, Home Assistant 2026.12.2 ran candidate `68344f0`.
The H60A6 Local catalogue supplied Ocean and the provider uploaded it
over Bluetooth. A separate device status query returned the same native
scene code. Home Assistant also reported Ocean.

The 12-second LAN moving-point preview submitted 58 frames. Three BLE
status replies were collected while the preview was active. None showed
the requested moving point on the reported ring segments. This does
not establish whether the firmware exposes rendered LAN overlay colors
in its BLE status. There was no optical observation, so physical
playback and maximum frame rate remain unverified. The original main
power state was reported after restoration. The live sequence took
about 15 seconds and its temporary startup probe was removed.

GTA VI was absent from the H60A6 scene list and no Platform API account
was configured in Home Assistant. A similarly named local room script
sets fixed colors on multiple fixtures; it was not activated as a DIY
scene.

## Home Control start

Home Control 0.49.1 loaded the v1 provider and registered the expected
menu path. An HTTP download of the menu matched the deployed file hash.
Run `node --test tests/frontend/` for the current Home Control pages (see
"Home Control pages and the ring painter" below). The checks described in
the rest of this section were made on the 0.2.2 menu, which has since
been replaced. The
selected-light page sets brightness only on the selected powered-on
light when the slider is released or adjusted by keyboard. In an
isolated browser fixture with two lights and Home Control's slider
implementation, Arrow Right and a pointer drag each recorded one
service call addressed only to the selected light. The frontend test
also checks that an off or foreign light receives no brightness command.
Detailed screens, app-reference visual comparison and the live
dashboard run of scenario 10 remain open.

The H60A6 Govee Home references show Natural, Festival, Soothing,
and Life scene categories. Ocean appears in Natural. The Ultimate
library uses the provider's category metadata and only offers scenes
that the light advertises in Home Assistant. Unknown categories or
unclassified scenes remain accessible. The reference for the GTA VI
pattern shows a segmented concentric drawing; it does not provide
protocol data or establish that all of those segments are addressable
through Home Assistant. The DIY page lists and plays the account's
exact saved names, without recreating or editing the drawing.
An isolated browser fixture showed all four categories in Turkish,
switched from Ocean to the Festival list, and recorded an explicitly
confirmed GTA VI command addressed to the selected fixture.

The ring page offers the H60A6's twelve verified logical segment indices.
In a browser fixture, selecting 1 and 11 and confirming a color sent a
single request addressed to those indices on the selected light. The
music page loaded the selected strip's capabilities and sent the
advertised mode and settings to that strip. The effects page defaults
to five frames per second and three seconds. Frontend tests reject an
out-of-range effect rate and music sensitivity, exercise browser-only
preset saving, and verify that a custom two-color palette and logical
segment order reach the selected-light action. The service integration
test verifies the same parameters reach the player and that invalid
RGB values are rejected before the player runs. The concentric center
layout, optical segment order and controls beyond the verified ring
command are still pending.

On the live Home Assistant installation, the Phase 5 candidate read 86
H60A6 scenes, found Ocean in Natural, and obtained three H612F music modes.
The migration preview returned registry rows without changing any entries.
A native Home Assistant action moved the H612F to 25% brightness and
restored its original brightness and off state in 13 seconds. The H60A6
stayed off and its existing provider reported that Home Assistant Bluetooth
could not see the fixture during the H60A6 attempt. The full live
Home Control slider scenario remains open.

Home Control 0.49.1 maps its registry helper to a redraw registration
function. The menu reads the documented Home Assistant entity registry
facade instead. During the deployment check, Cloudflare returned an
older script for the versioned menu request. The declaration now uses
a separate v1 URL and its response explicitly disallows caching.
The live v1 URL returned `Cache-Control: no-store` and Cloudflare
reported `BYPASS`. The versioned public response matched the installed
file hash. The live dashboard showed four Govee fixtures, the four
scene categories with Ocean in Natural, and GTA VI from the configured
account. Pressing Enter on the H60A6 row opened exactly one device page.
The post-restart Bluetooth read still did not see the H60A6, so the
follow-up performed no writes to it. The temporary probe was removed
and Home Assistant's configuration check passed.

A later H60A6 editor test used a Bluetooth status fixture with 12 RGB
and brightness entries and a separate center entry. The browser showed
each returned value and sent one center-only color command after keyboard
selection. The service test verifies that an off light is not queried,
an incomplete ring reply is rejected, and a successful read sends no
color commands. The live controller accepted a short discovery session
but did not report the configured H60A6 address. The new editor's live
readback remains pending.

The Govee Home Rainbow reference has a speed control and palette choices.
The Home Control detail page provides native playback and an explicitly
confirmed factory preset command. The moving-point preview is limited to
the Effects page. The installed H60A6 catalogue has no verified adjustable
speed metadata; the detail screen does not offer that setting.

On 2026-12-12, Govee acknowledged a Rainbow request based on the exact
factory option advertised for the powered-on H60A6. The status response
confirmed that power remained on. It returned an empty native scene value
and no animation cadence, so the visual result was not verified.

The favorite star and filter use Home Control's browser storage. In an
isolated browser fixture, keyboard selection saved Rainbow, a full
reload retained it, and removal showed the empty state. The frontend
test verifies that another light with the same scene remains independent
and that changing favorites sends no light service calls.

## Bluetooth fallback and LAN fixture retest

On 2026-12-12, Home Assistant 2026.12.2 ran Govee Ultimate 0.2.2.
An independent BLE probe moved a single lit H60A6 segment between
three positions and read the same positions back from the fixture.
The installed action then ran an eight-second Bluetooth preview.
It wrote 36 frames and six independent device replies identified six
different requested positions. The action checked all ring entries
after cleanup and confirmed the original brightness and RGB values.
The test provided a static RGB ring with a full 12-segment readback.
The action refuses incomplete snapshots, white mode and active scenes.

The existing LAN owner supplied fresh RGB and 45% brightness for the
H60A6. It confirmed the restored original power. H60A6 white did not
receive a LAN status reply at the requested 4000 K. H612F responded to
LAN again and confirmed power, RGB, 43% brightness, and 4000 K. An H80A4
confirmed power, RGB and 43% brightness. Its white target did not match
the requested 4000 K during the observation window.

The deployed account screen accepts a replacement key and registers
DIY list/play actions. With no configured key, the live action failed
before any cloud request. Local contract tests covered validation,
pacing, and the activation payload. GTA VI still requires a real account
that advertises that exact DIY scene.

A separate power readback after the retest confirmed that H612F was
back off, matching its pre-test state. One H80A4 reported off; the other
was unavailable during the final check. The temporary diagnostic
integration and package were removed. Home Assistant was healthy and the
0.2.2 candidate remained active.

For Ultimate-owned LAN sockets, a failed white confirmation now keeps
the temperature actually reported by the fixture. A retry on an already
powered fixture sends the appearance command again without a second
power-on packet. The fixture must report the requested value for the
action to count as confirmed. The shared installation's legacy LAN
owner was not modified by this change.

## Single LAN receive socket and white readback

On 2026-12-12 the H60A6 and both H80A4 fixtures answered at 4000 K.
The initial audit found two receive sockets on UDP 4002. The existing
LAN and H60A6 integrations both requested that port. A hot options
reload left two sockets and was reverted.

A fresh Core start with H60A6 Local set to BLE-only and its optional
Wi-Fi host cleared left exactly one UDP 4002 socket. Govee Lights ++
kept the LAN listener. The H60A6 confirmed 4000 K in a Bluetooth query.
Both H80A4 fixtures confirmed 4000 K in fresh LAN replies. Each fixture's
original power was verified after restoring it. The checks took under
20 seconds from the first socket observation to the final result.

The repair kept the existing entity registrations and provider code.
The previous H60A6 options were retained under
`/backup/govee-single-lan-owner/original_options.json` on the test host.
The temporary probe was removed and Home Assistant served HTTP 200.

## Account scenes, music and native Bluetooth upload

On 2026-12-12, an account configured in Home Assistant advertised one
exact GTA VI DIY scene on the H60A6. The Home Assistant action received
a correlated success response from Govee. An independent cloud check
confirmed that the light went from off to on and back to off on cleanup.
The status API did not report the active DIY scene ID, and no optical
observation was made.

The H612F advertised three music modes. Home Assistant's
`play_cloud_music` action was acknowledged by Govee. A fresh LAN reply
confirmed restoration of the original power state. Audio response was
not observed. No account device advertised a saved snapshot, so
`play_cloud_snapshot` has automated coverage and awaits a live fixture
with a saved snapshot.

On candidate `cf1e7ef`, `play_local_scene` sent the extended A4 Ocean
upload over the existing H60A6 Local Bluetooth session. The device
returned the matching native scene code. After an intentionally
incomplete A4 upload, a plain RGB command cleared the scene and returned
the expected RGB status. A subsequent BLE query failed during the
combined test, so segment and frame-rate checks were isolated. The
original power was restored.

The isolated follow-up independently confirmed the RGB values of ring
segments 1, 6 and 11. The six-second preview requested 12 fps, sent
31 complete frames (about 5.2 fps), and returned seven distinct moving
point positions in independent BLE replies. The ring and original
power were confirmed after playback. This test ran with concurrent
status reads, so it does not establish the maximum write rate without
polling. The qualified preset stays at 5 fps. The follow-up took about
12 seconds. The temporary integration and startup package were removed.
The Home Assistant configuration check passed and Core served HTTP 200.

## Home Control live H60A6 slider

On 2026-12-13 the installed migration preview returned two candidates
waiting for Ultimate discovery. The legacy provider still owned UDP 4002.
No registry entries were moved. The selected H60A6 was initially off.
After turning it on, Home Assistant reported 4000 K and 100% brightness.
The Home Control slider reached 1% for that entity. A 100% brightness
command was issued for restoration and the original off state was
verified 137 seconds into the test. The browser test covers targeting
only the selected light, but the live session did not independently
track neighboring fixtures. No ring colors were sent in that session.

## Legacy entity ID handover

An in-process Home Assistant test records an identified legacy light,
reloads Ultimate, and checks that adoption rejects conflicts. It then
verifies that a light action sent through the old entity ID reaches the
newly discovered replacement. The production migration pilot remains open.

## Stopping a preview

The frontend stop action sends the selected light ID and confirmation.
The Home Assistant test stops an active preview after one write and checks
that stopping waits for a successful restoration readback. It also
exercises mismatched readback and the no-preview case. Live verification
of this stop action remains open.

## Optional cloud credentials

A local-only hub starts without a repair issue. Requesting a cloud action
without a key creates a setup issue without contacting Govee. The options
test confirms that a valid replacement clears the issue and a rejected
replacement never reaches stored settings.

## Capability discovery

The Home Assistant suite opens an authenticated WebSocket, queries the
versioned response, and checks it again after the hub unloads. It also
checks that a restricted reader sees only permitted lights and zones,
and that capability discovery performs no radio reads or writes.

## H60A6 ring design

The frontend suite checks gradient interpolation, mirroring and saving
or loading a draft without a light write. The confirmed apply carries
the original twelve-color baseline and the changed draft. A local
browser fixture displayed the gradient, saved the design and confirmed
apply through simulated Home Assistant service responses.

The Home Assistant tests cover refusing a changed baseline, rejecting a
boolean color channel, sending only the changed segment mask, reporting
an unconfirmed write, and isolating saved designs across config entries.
The read-only snapshot test simulates one link failure followed by a
successful reconnect. It also checks that two failures stop the action
and an incomplete ring does not trigger a retry. No device write is
made by these query attempts. The apply action can retry status queries
without replaying a light write. A partial static ring prompts one new
provider connection before the second query. Physical segment order
and applied colors still require
a live H60A6. The administrator-only `govee_ultimate.get_fixture_state`
action also reads the original power, Kelvin, brightness and available
zones when the fixture is off or in white mode. An incomplete ring is
reported as null. It sends no light commands and can capture a fixture
snapshot before temporary hardware tests. If that read fails, the command
uses Home Assistant's managed scanner to look for a newly received,
connectable advertisement from the configured H60A6 before one final
query. Tests exercise stale advertisements, missed discovery and a
successful reconnection without writing any light state.

On 2026-12-13, revision `b65c52b` loaded on the test installation. The
first off-state query timed out. After a short Bluetooth scan found the
configured fixture, a new read returned all 12 ring entries and the
center. Power was off. The fixture reported a retained scene code of
100, absent from both the installed scene catalogue and the public
H60A6 app catalogue. Since the original scene could not be identified
for restoration, that run sent no light changes. A known static RGB
baseline is still required for the color and per-segment dimming test.

The per-segment dimming tests check exact plaintext bytes and mask, skip
selected positions that are already at the desired level, reject off
targets and reject an unexpected change to an unselected segment.
Physical brightness readback and visual response remain unverified.

On 2026-12-13 the installed design service returned an empty preset slot.
The H60A6 was initially off. Its Bluetooth segment action did not return
a live ring while the short power test ran. The original off state was
verified after restoration. No ring colors were sent. The off-state
editor regression test verifies navigation and draft creation without
a Bluetooth read or power command.

On 2026-12-13, [CI](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/49112232444)
passed 74 tests, Hassfest and HACS for `73c7302`. Home Assistant passed
its configuration check and restarted once with this revision. The live
snapshot first returned an on-state static RGB baseline, 12 ring segments
and the center. Follow-up queries returned an on-state with an incomplete
ring and no center data. The legacy light entity still reported off after
a refresh, so the segment query refused to proceed. The legacy provider's
ordinary status polling does not reconcile power from its Bluetooth-only
transport. No color, brightness or power commands were sent by the test.

The same installation's read-only migration preview found no available
LAN replacements. Two recognized lights were waiting for Ultimate
entities while UDP 4002 was occupied. The household pilot and release
remain pending.

The follow-up revision `abbcca3` passed
[GitHub validation](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/49113551289)
and was loaded on Home Assistant 2026.12.2 after a successful configuration
check and one approved restart. The served menu matched the packaged file.
The explicit H60A6 segment read returned all 12 ring positions and a center
once, then rejected the next incomplete response. No ring color or
brightness command was issued on that baseline. The configured account
and local action reported the two H60A6 cloud switches. The new cloud
controls were checked against documented request shapes and live,
read-only capability data. Their hardware writes remain unverified.

A separate LAN client, with its own UDP 4002 socket, discovered the H60A6,
H612F and both H80A4 fixtures. A discovery followed by a unicast status
query returned fresh state for the three legacy LAN lights at the
configured addresses and matching models. This check did not change
their state or the Home Assistant listener. The Home Assistant preview
still had no candidate for an entity handover.

The next revision, `af88d80`, passed
[GitHub validation](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/49114963948)
with 78 tests, Hassfest and HACS. The test installation passed its
configuration check and restarted once with this revision. A 102-second
H60A6 test could not establish a fresh complete baseline. A local adapter
saw the fixture during a short scan, but Home Assistant's managed scanner
reported no recent connectable advertisement in either fallback check.
No hardware changes were sent.

The revised migration preview now recognizes the H612F main light along
with both H80A4 main lights. All three are still waiting for available
Ultimate entities and the legacy integration still owns UDP 4002.
An independent discovery matched both H80A4 stored hardware fingerprints,
and the H612F answered at its configured address with the expected model.
Reference inspection found existing configuration or dashboard references
to all three main entities. The live port and entity handover remain open.

A later local adapter scan saw H60A6 signal updates. A targeted reload of
the existing H60A6 integration completed without restarting Home Assistant.
The retry stopped after 26 seconds because the managed scanner still had
no connectable advertisement. No control packets were sent by the test.

Migration inspection found a script that turns on a legacy LAN light with
RGB, brightness, and a two-second transition. Home Assistant strips that
parameter when the entity lacks the transition feature flag. The new
native transition tests cover intermediate RGB and brightness frames,
verified completion, an interrupting power-off, and brightness restoration
on explicit turn-on after a fade-out. Native transition behavior on the
physical LAN devices remains to be verified before handover.

Revision `79e29ba` passed
[81 tests, Hassfest and HACS](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/49116389262).
The native LAN code performed a two-second RGB and brightness transition
on an H80A4 from a separate client. It emitted six distinct brightness
levels and six RGB frames, confirmed the target state and restored the
original off state and settings. The complete exercise took 8.6 seconds.
The installation passed the configuration check and restarted once.

During the live port rehearsal, Ultimate acquired UDP 4002 and reported
fresh state for both H80A4 units and the H612F. The two H80A4 rows matched
the migration preview and the H612F fingerprint matched its stored
plan. The Home Assistant entity screen did not allow removal of the
disabled legacy row. No old registry records were removed or reassigned.
The three legacy entries were re-enabled with their original entity IDs
and all three reported state again. Ultimate was re-enabled in
coexistence mode. Full local backup `4e222736` was retained.

Revision `aef49d6` passed
[82 tests, Hassfest and HACS](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/49145272252).
Home Assistant checked its configuration and restarted once with this
revision. After the three old LAN entries were disabled, Ultimate took
UDP 4002 and reported fresh state for all three matching LAN lights.
The prepared H612F and both H80A4 entities were adopted under their
original IDs. The three IDs reported on, off and off, respectively,
and their registry owner was Ultimate. Device names and areas were
restored. Checksums for the existing automation, script and dashboard
configuration files were unchanged. No additional light commands were
sent during the ID transfer.

The H60A6 Bluetooth diagnostic returned a complete ring and center while
the light was off with a retained 2875 K white setting. The two follow-up
queries returned power and white temperature without a complete ring.
The test stopped after 23 seconds and issued no power or color commands.
Stable ring reads and a reversible color write in static RGB remain
unverified. A stable release has not been published.

In the next live trial, H60A6 reported power on, static RGB and 15%
brightness, but did not return a complete ring or center. Two subsequent
segment reads also rejected incomplete data. After the phone app and
its Bluetooth were turned off, a 32-second retry still produced an
incomplete segment reply and then no fresh connectable advertisement.
The test sent no light commands and the release acceptance remains open.

Revision `95c60d6` passed
[GitHub tests, Hassfest and HACS](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/49176117908).
Home Assistant passed its configuration check and restarted once. Two live
Bluetooth reads both reported twelve ring segments and the center while
the fixture was off. A 54-second power and ring trial then lost the
connectable advertisement before it could confirm the powered-on baseline.
Home Assistant reported off after the power restore action. No ring
color or brightness commands were sent in that trial. A direct BlueZ scan
saw the fixture, but Home Assistant's managed scan still timed out.
The powered-on write and physical restoration checks remain open.

Revision `2567ab3` passed
[GitHub tests, Hassfest and HACS](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/49179269476)
and Home Assistant's configuration check. It was installed with one Core
restart. Both status actions now retry after an unchanged, fresh,
connectable advertisement. A live read returned all 12 segments and the
center on a powered-off fixture. Follow-up reads still lost the connection
before the powered-on baseline. The retries including a direct BlueZ scan
produced no ring writes.

The host has one Bluetooth adapter, a TP-Link UB500 (USB 2357:0604).
Its kernel log shows RTL8761BU firmware `0xdfc6d922`. A bounded BlueZ
scan observed the fixture, and a direct LE connection succeeded.
Home Assistant could still not obtain a connectable advertisement on
repeat reads. The [Home Assistant adapter guide](https://www.home-assistant.io/connectivity/bluetooth/#unsupported-adapters)
reports active connection failures for the UB500. A
[Linux Bluetooth report](https://lore-kernel.gnuweeb.org/linux-bluetooth/CAMon-aSJKq--_0YtT3%2BahOfcoLXzeqgZrdPL4VKq6Gk0a8qHoQ%40mail.gmail.com/T/)
reports dropouts with the same firmware and a different peripheral.
The next hardware test requires a second connectable adapter or proxy
to distinguish the H60A6 path from the existing adapter.

An approved USB adapter power cycle restored one complete status read.
Home Assistant then lost Bluetooth connectivity again during the powered-on
read. In a separate trial, the H60A6 confirmed power-on over LAN while
Home Assistant still timed out on Bluetooth. After power-off, a fresh
LAN query confirmed the original off state, red color and 15% brightness.
No segment colors or brightness values were written in either trial.
The live ring write and release acceptance are still open.

A later read-only comparison held a direct BlueZ connection while Home
Assistant queried the fixture. Home Assistant received an incomplete or
invalid status burst. In an isolated repeat without a Home Assistant
query, BlueZ showed the GATT services resolved at the four- and
eight-second samples, then showed the device disconnected at twelve
seconds. No light or adapter settings were changed. A subsequent
candidate retries incomplete diagnostic reads before requesting another
scan, and checks all ring colors after a selected-segment edit.
An independent BlueZ check also read the standard Device Name
characteristic five times before the sixth read lost the connection.
That check did not use the Govee packet parser or change the light.
The retry and segment changes passed
[GitHub tests, Hassfest and HACS](https://github.com/berkkayhan34-sys/Govee-Ultimate/actions/runs/49181534154).

The same tested revision `7f3e705` passed the live configuration check
and was loaded with one restart. In a 16-second Bluetooth test, Ultimate
read an off H60A6 with all twelve ring segments and the center, powered
it on, changed and restored the color of logical segment 3, and changed
and restored that segment's brightness. The full ring was read back by
each write action. A final Bluetooth snapshot matched initial power,
global brightness, every segment's color and brightness, and center
power and color. Physical segment order, long-run radio stability
and device coverage beyond this H60A6 remain unverified.

The native-scene encoder accepted all 86 entries in the installed H60A6
catalogue in a read-only audit. It framed 15 as A3 uploads, 60 as A4
uploads and 11 as built-in activations. The audit checked each
activation code against the catalogue and made no device writes.
Action tests cover powered-off devices, an interrupted Bluetooth write,
and a wrong or correct scene code in the reply. Optical playback
and other regional catalogues remain unverified.

## H612F streams and scenes

On 2026-12-17 the owner watched the H612F while
streams were sent from the Mac (no Home Assistant involved). 25
pictures a second of one fading colour looked smooth. A moving rainbow
of 10 colours looked smoother with blending on and the strip's own
fade off, but never smooth. 50 a second looked worse. With blending
off and HSV colours each colour flashed to a primary first. The owner
kept 10 unblended constant-sum blocks as the Rainbow without calling it
smooth. Offline
tests cover the picture encoding against the vectors the strip took,
that a newer command waits for the stream to hand the light back, the
end on a reported power-off and on close, and the effect through the
light entity. The streamed Rainbow in Home Assistant itself has not been
watched yet. Speed and colour calibration of the strip's 78 scenes is
still open.

On 2026-12-18 the owner watched the strip's scenes. 11 played cleanly and are
offered. The other 67 dropped frames, with the strip's Gradient switch on or
off, and are no longer offered.

## Home Control pages and the ring painter

On 2026-12-18 the frontend suite was rewritten for the current menu.
`tests/frontend/home_control.test.cjs` runs `menu.js` against a fake of
Home Control's plugin API 1 and records every service call. It checks the
API version and administrator gates, the light list and light pages, that
a light another integration owns gets no page or painter, deleting a saved
effect after confirmation, and the cloud scenes' 2 s request gap. For the
painter it checks that only the H60A6's whole light gets it, that it draws
the read ring and centre, and that a one-colour centre is sent as segment
colours. It also checks that a centre of several colours is sent as a still
drawing and kept in the browser, and that a refused command changes nothing.
`tests/frontend/ring_painter.test.cjs` checks that the canvas has each of
the 133 cells once and that every centre cell lies within the wedge
`drawing.py` lines it up with. Four mutations of `menu.js` (painter on
the ring part, never a drawing, success on a refused call, a centre cell
missed by "Select the centre") each failed the suite.

The same day a drawing with a multi-colour centre showed on Berk's H60A6.
Berk tried the painter the same evening: the centre painting worked, but
a downward drag closed the popup and a selected cell's outline was cut
off. The tests now also check the canvas's `touch` class (Home Control's
popup leaves drags inside it alone), that the outlines are drawn above all
cells, the colour from Home Control's picker, the selection kept across
the colour wheel, and undo, including an undo the light refuses. Five
mutations of these behaviours each failed the suite.

Later that evening Berk asked for painting without an Apply button: a
colour picked on the wheel paints the selected cells on the light at once,
and the painter comes back with nothing selected. The suite runs it
against a fake light that keeps what it is sent. It checks one upload at a
time with only the newest colour waiting, no read of the light while a
picture is on its way, one undo per visit to the wheel, and a refused
colour. Six mutations of this flow each failed the suite.
