<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Threat model

## Phase 0

The Home Assistant configuration UI is the only setup entry point. The hub
stores an empty config entry. It collects no credentials, exposes no network
endpoint, controls no devices and requires no external runtime package.

The installation trust boundary is the GitHub source distributed into Home
Assistant. Review workflow and dependency changes in pull requests. CI uses
read-only repository access and pinned action revisions. Verify generated
outputs before installation.

## Later phases

Treat UDP, Bluetooth, cloud replies and catalogue content as untrusted. Bound
input size, time and concurrency at transport boundaries. Keep credentials in
Home Assistant configuration and out of logs, errors, diagnostics, URLs,
frontend responses and test data. Enforce Home Assistant authorization and
explicit confirmation for privileged or destructive actions. Keep secrets,
household identifiers and live telemetry out of the public GitHub repository.

## LAN boundary

Discovery is limited to enabled Home Assistant IPv4 interfaces and uses
one exclusive socket on UDP port 4002. Discovery replies must be timely,
bounded, structured and report the same address as their UDP sender.
Status must match a pending query for that source address. Those checks
bound processing and catch malformed or unsolicited replies. The Govee
LAN protocol is unauthenticated; a hostile host on the same network can
still impersonate a fixture. Avoid exposing port 4002 to untrusted networks.
