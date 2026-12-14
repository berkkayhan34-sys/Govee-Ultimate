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

## Bluetooth and cloud boundaries

The Bluetooth encoder accepts only bounded ring colors and masks. The
H60A6 Local provider owns the Bluetooth connection. Preview requires a
complete static RGB baseline and confirms restored colors and brightness
by device readback. It never sends a power command. External state
changes stop rendering and may supersede the original ring snapshot.

Applying a ring design requires administrator confirmation, a current
matching RGB baseline and a powered-on fixture. External control can
still race a multi-packet write. If readback fails, the action reports a
possible partial update and the editor requires a new read before retry.
Brightness-only writes exclude zero and the center mask and require an
explicitly confirmed, powered-on static RGB target. The result is checked
against all original RGB and unselected brightness values.
One validated set of twelve RGB triples is stored privately per H60A6
Local config entry. Loading the saved design has no device side effects.

The Platform client supports only the official HTTPS discovery, scene catalogue
and device control routes. It sends the key in a request header, disables
redirects, bounds response size and duration, and suppresses upstream
exception text. Administrator authorization applies to the actions.
DIY activation and Bluetooth writes require explicit confirmation.

The optional Platform API key stays in the Home Assistant config entry
options and is never prefilled in the options form. Activation resolves
an exact unambiguous DIY name from that target's current catalogue and
rechecks the configured account and entity before sending one write.
Factory playback uses the same checks and sends only the two IDs for one
exact catalogue match. An invalid credential creates a redacted repair issue. The write is not
retried automatically. The read and write share the same account pace.

## WebSocket capability discovery

The authenticated command filters main and zone entity IDs using Home
Assistant read permissions. It reads cached state and metadata only.
Responses omit network addresses, device fingerprints, authentication
material and private cloud catalogue contents. Account configuration
flags are visible only to administrators.

## Migration preview and entity ID handover

Only a Home Assistant administrator can request the report. It reads the
registry, configured LAN identity and visible Ultimate LAN state. The
response contains entity IDs and match outcomes. It excludes device
fingerprints, credentials and addresses and performs no writes.
Duplicate claims and unsupported providers require manual review.
Govee LAN cannot authenticate a physical fixture, so a reported
candidate does not authorize a cutover.

The two handover actions require administrator authorization and explicit
confirmation. Preparation stores one verified legacy identity privately.
Adoption matches the stored model and LAN identity to exactly one online
Ultimate light. It refuses a live legacy registration or an occupied ID
and never deletes registry entries or sends device commands. The operator
verifies the physical identity and retains the full backup before cutover.
