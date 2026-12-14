<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Protocol evidence

Before implementing a packet, record
its transport, direction, device family or SKU, verified format, provenance,
and an independent example suitable for testing. For captures, record model,
firmware and date. Keep personal addresses and credentials out of fixtures.

Label source evidence and hardware results separately. If a fact is missing,
record the limitation without adding the wire format to production code.

## LAN discovery and basic control

The official browser-rendered [Govee LAN API guide](https://app-h5.govee.com/user-manual/wlan-guide)
was read on 2026-12-11. Its “How to use the LAN API” section documents:

| Operation | Command and fields | Transport |
| --- | --- | --- |
| Discover | `scan` with `account_topic` set to `reserve` | UDP multicast `239.255.255.250:4001` |
| Discovery response | `scan` with `ip`, `device`, `sku` and optional firmware metadata | UDP client port `4002` |
| Power | `turn` with integer `value` of `0` or `1` | Unicast UDP device port `4003` |
| Brightness | `brightness` with integer `value` from 1 to 100 | Unicast UDP device port `4003` |
| RGB or white | `colorwc` with `color.r`, `color.g`, `color.b` and `colorTemInKelvin`. Zero kelvin selects RGB; nonzero selects white. The guide gives 2000–9000 K. | Unicast UDP device port `4003` |
| Read status | `devStatus` with an empty object; reply contains `onOff`, `brightness`, `color` and `colorTemInKelvin`. | Query on UDP port `4003`; reply on client port `4002` |

Each message wraps `cmd` and `data` inside a top-level `msg` object. Use
the guide's examples as independent test vectors, comparing JSON values.
The guide gives the protocol range, not the supported range of every model.

The [Govee Lights ++ LAN implementation](https://github.com/Jaano/govee_lights/blob/master/custom_components/govee_lights/govee_lan.py)
uses a shared socket hub and per-device pacing, and verifies state before
retrying. Its controller is a separate dependency. The official JSON commands
above can be implemented with the Python standard library.

The [Govee Local API device table](https://github.com/Galorhallen/govee-local-api/blob/develop/SUPPORTED_DEVICES.md)
provides model-specific white ranges for H60A6, H80A4 and H612F.
The [H60A6 firmware reports](https://github.com/lasswellt/govee-homeassistant/issues/308)
describe a reboot and unexpected power-on after LAN power-off on Wi-Fi
firmware 1.00.48. Several owners confirmed normal power-off from 1.00.49.
Read `wifiVersionSoft` from the scan reply and suppress LAN power-off below
that version or when the version cannot be parsed.

Hardware behavior remains to be measured per SKU. The guide does not document
`ptReal`, frame streaming, segments, BLE or scene transfer.

## H60A6 Bluetooth candidate

The [Govee Lights ++ BLE guide](https://github.com/Jaano/govee_lights/blob/master/GOVEE_BLE.md)
describes 20-byte command frames with an XOR of bytes 0–18. The
[H60A6 protocol notes and implementation](https://github.com/steku/govee-h60a6-local/blob/main/custom_components/govee_h60a6_local/protocol.py)
describe plaintext `33 05 15 01`, RGB at offsets 4–6, and a 16-bit
little-endian segment mask at 12–13. The ring is `0x0FFF` and the
center is `0x1000`. Remaining bytes before the checksum are zero.
These vectors exercise plaintext framing. See [testing](testing.md)
for the separate session negotiation, fixture writes and readback checks.

The static ring design reuses this RGB segment command via the existing
H60A6 Local provider. It groups only changed ring indices with the same
RGB value under a shared mask and confirms all twelve colors by device
readback. The design action leaves the center outside every write mask.

The status reader consumes plaintext frames from H60A6 Local's
`transport.py::async_query_status`. The
[govee-ble-local 1.10.0 source archive](https://pypi.org/project/govee-ble-local/1.10.0/)
documents the response in `wire/reassemble.py`, `_generated/govee_status_stream.py`
and `devices/_fold.py`. Each status frame starts with `AC`. Index zero
carries a little-endian frame count at bytes 2–3, the final data length at
byte 4, command and subcommand `03 00` at bytes 5–6 and data at bytes 7–18.
The following frames carry bytes 2–18 in sequence. The final index can be
`FF` or the declared last index. Only the declared final data bytes are used.
The combined data is a stream of tag, length and value. Tags `01`, `04`
and `05` carry power, brightness and mode. Mode `15 01 00 00` identifies
RGB with the colors reported in the groups. Tag `30` carries the center and
ring power flags in bit zero of the first and second bytes. Tag `A5` groups
1–3 each report four brightness/RGB records, and group 4 reports the center.
Use the group number to place each group and require every ring group from
one complete response before verifying or changing a static ring design.

For recovery, subscribe to the fixture's individual advertisements using
Home Assistant's [Bluetooth API](https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/bluetooth/api.py).
The discovery callback can suppress repeated payloads. A fresh connectable
advertisement with the same contents is enough to retry the status query.
An advertisement alone never supplies fixture power, segment, or color state.

The [H60A6 Local protocol reference](https://github.com/steku/govee-h60a6-local/blob/main/custom_components/govee_h60a6_local/protocol.py)
documents the separate brightness frame. It starts with `33 05 15 02`,
followed by one percentage byte at offset 4 and a little-endian mask at
offsets 5–6. Offsets 7–18 are zero and byte 19 is the XOR. Ultimate's ring
action accepts 1–100%, uses only ring bits, and requires static RGB. It
compares the full ring before and after, including colors and unselected
brightness values. A [live segment test](testing.md) confirmed the changed
value and restored the original ring.

For legacy length-tagged A3 blobs, the same source describes the first
frame as `A3 00 01 <count>` plus 15 bytes. Continuations use `A3 <sequence>`
plus 17 bytes, with `FF` for the final continuation. A source header
`50` is rewritten to `58`. Activation is `33 05 04` with a 16-bit
little-endian scene code. The encoder requires the legacy length field
to agree with the blob length. The design and the H60A6 notes specify
15 ms between parameter frames and 220 ms before activation. The uploader
stops on a write failure. The A4 and live Bluetooth write paths remain
unqualified. No app or third-party code was copied.

## Platform API catalogue

Govee's [device discovery reference](https://developer.govee.com/reference/get-you-devices)
documents `GET /router/api/v1/user/devices`, the `Govee-API-Key` header,
the device identity fields and the account limit of 30 discovery requests
per minute. The [dynamic scene reference](https://developer.govee.com/reference/get-light-scene)
documents `POST /router/api/v1/device/diy-scenes` with `requestId` and
a payload containing `sku` and `device`. The response example exposes
`diyScene` options with names and integer IDs. These IDs provide no
local scene data or Bluetooth payload. A local DIY playback path remains
unverified. The published table gives no separate DIY quota. The reader
uses a single request at a time with at least two seconds following
completion across both routes and at least 60 seconds after a 429.

## DreamView/Razer LAN frame candidate

The [Govee Toolkit LAN protocol notes](https://github.com/damient/govee-toolkit/blob/main/docs/protocol/lan.md)
describe port 4003 and the `razer` command with Base64 in `data.pt`.
The binary frame starts with `BB`, a big-endian 16-bit payload length,
then the command, payload and XOR of all earlier bytes. `B1` has one
enable byte. `B0` has a gradient flag, an unsigned color count and RGB
triples. The [Razer protocol reference](https://github.com/bochelork/govee_razer_led/blob/main/PROTOCOL.md)
gives the arming vector `BB 00 01 B1 01 0A`. Per-model stream support,
arming delay, frame rate, physical zone order and post-disarm state
still require measurement. The fixture renderer uses a logical ring
plus center layout. That layout does not establish the LAN wire order.

DIY activation uses the documented Platform API device-control endpoint
with dynamic scene capability, instance `diyScene`, and the integer value
from that target's returned catalogue. Sources are the
[Govee device discovery](https://developer.govee.com/reference/get-you-devices)
and [device control](https://developer.govee.com/reference/control-you-devices)
references. The actuator response is correlated by request ID and is not
treated as optical evidence.

The Platform device catalogue also publishes `snapshot` as a dynamic
scene and `musicMode` as a music capability with typed fields. Ultimate
accepts only device-advertised snapshot names, music modes and field
values. Activation uses the same paced control endpoint as DIY.
See [Govee's device capability reference](https://developer.govee.com/reference/get-you-devices).

The cloud segment control uses `devices.capabilities.segment_color_setting`
with instance `segmentedColorRgb` or `segmentedBrightness`. The request
value contains zero-based `segment` IDs and either a packed `rgb` integer
or `brightness`. IDs, selection size and value limits come from the exact
device's advertised parameters. Light switch values 0 and 1 are accepted
only for the named on/off enum advertised by that device.
See [Govee's control reference](https://developer.govee.com/reference/control-you-devices).

A read-only account query on 2026-12-13 advertised 10 color and brightness
segments for H612F and 11 each for two H80A4 units. The H612F advertised
`gradientToggle`. H60A6 reported `mainLightToggle` and
`backgroundLightToggle` and offered no cloud segment controls. The
12-zone local RGB ring and independent center come from the local
Bluetooth format above. No mapping to the finer in-app drawing grid has
been verified.

Factory playback reads `POST /router/api/v1/device/scenes` for the
selected device and uses its exact named `lightScene` option. The
control value contains `id` and `paramId` from that option. The
integration supplies no frame rate, RGB overrides or tempo values.
The optional Home Control action uses the same account pacing and
requires explicit confirmation. See [Govee's dynamic scene reference](https://developer.govee.com/reference/get-light-scene).

An inspection of the unauthenticated H60A6 app catalogue using the
request described by the [H60A6 Local fetch utility](https://github.com/steku/govee-h60a6-local/blob/main/tools/fetch_h60a6_scenes.py)
returned 86 scene entries. Nine report `speedInfo.supSpeed: true`.
Rainbow returns a JSON speed table with `defSpeedIndex` and `speeds`.
Ocean reports speed unsupported in that catalogue and returns an empty
configuration. This does not establish how the H60A6 applies the tables
or where the app gets Rainbow's palettes. There is no runtime dependency
on that endpoint. Original factory playback submits the advertised
preset IDs without edits.

For H60A6 multi-layer A4 scenes, the first frame starts with
`A4 00 00 01`, a little-endian 16-bit total packet count, and at most
237 bytes of scene data. Continuation frames contain `A4`, a
little-endian 16-bit index, up to 240 bytes of data and an XOR checksum.
The last index is `FFFF`. A scene that fits in the first frame still
gets the empty `A4 FF FF A4` terminator. The scene code follows in the
existing `33 05 04` activation frame. The design specification
section 9.3 and the [H60A6 transport reference](https://github.com/steku/govee-h60a6-local)
describe the framing and pacing. The provider owns Bluetooth pairing,
encryption and the locked write batch. The scene action reads power
over Bluetooth before sending the batch. It accepts completion when
the reply reports power on and the requested code in mode tag `05`,
submode `04`, with a little-endian scene code. The action sends one
batch and retries only the status reads.

An explicitly empty parameter field is valid for a built-in preset
and sends only the `33 05 04` activation frame. This follows
H60A6 Local's `protocol.py::build_ble_multipacket_scene_packets`.
An unavailable catalogue entry or malformed nonempty parameter is
rejected.
