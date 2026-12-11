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
