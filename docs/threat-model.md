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

## Phase 2–4 offline components

The Bluetooth and frame encoders accept bounded commands and reject
out-of-range input. Their output has no live dispatch path. Bluetooth
session identity and encryption must be established before enabling
writes. LAN stream support, ownership and recovery must be verified
before binding the frame encoder to a light.

The Platform catalogue adapter accepts only two fixed HTTPS routes.
It sends the key in a single request header, disables redirects,
bounds response size and request duration, and suppresses upstream
exception text. The catalogue checks request correlation for DIY
responses and rejects concurrent calls without queuing or retrying.
A future config-entry owner must create one catalogue per account and
keep the key out of diagnostics, failure details and the UI.

Coexistence actions require a Home Assistant administrator and explicit
confirmation. They resolve a loaded H60A6 provider entry from the main
entity registry, never accept a destination or raw frame through the
action, and reject off-state previews and zone color requests. The preview has bounded pacing and
duration and sends a disarm on exit. It does not issue a power command.

The optional Platform API key stays in the Home Assistant config entry
options and is never prefilled in the options form. Activation resolves
an exact unambiguous DIY name from that target's current catalogue and
rechecks the configured account and entity before sending one write.
An invalid credential creates a redacted repair issue. The write is not
retried automatically. The read and write share the same account pace.
