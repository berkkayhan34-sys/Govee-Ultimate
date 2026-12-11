<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Protocol evidence

Phase 0 has no protocol implementation. Before implementing a packet, record
its transport, direction, device family or SKU, verified format, provenance,
and an independent example suitable for testing. For captures, record model,
firmware and date. Keep personal addresses and credentials out of fixtures.

Label source evidence and hardware results separately. If a fact is missing,
record the limitation without adding the wire format to production code.

## LAN reference for Phase 1

- [Govee LAN API guide](https://app-h5.govee.com/user-manual/wlan-guide)
- [Govee Lights ++ LAN implementation](https://github.com/Jaano/govee_lights/blob/master/custom_components/govee_lights/govee_lan.py)

The complete official LAN document has yet to be reviewed. Reference links are
starting points for investigation, not validated packet evidence.
