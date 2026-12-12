<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Architecture

One installation gets one stable hub entry. A repeat flow is aborted by
the config-entry system. Each entry owns a UDP listener, a read-only
discovery and status poll task, and the entity platforms. Unloading stops
polls and releases the socket.

The LAN transport dispatches responses only from a discovered address
or to an outstanding status request. One session serializes each light's
commands. The session verifies requested fields after sending, retries
at most once, and drops old polls and retries when a newer command or
changed endpoint supersedes them. UDP status has no request identifier.
The integration reports timeouts and confirmation failures without
inventing device state.

## Planned boundaries

- `core/` owns packet encoding and decoding, state ordering, capability
  rules and effects. It uses no Home Assistant imports.
- `transports/` owns LAN, Home Assistant Bluetooth and optional Platform API
  I/O. Transport selection happens per device and capability.
- The Home Assistant layer owns config entries, registry and entity lifecycle,
  actions and authorization. It adapts core behavior to Home Assistant.
- Govee Ultimate owns Home Control assets and uses documented plugin API v1.

Device identity is independent of transport. The newest explicit command
wins over stale observations. Retry of an idempotent command is bounded, and
a superseded power command cannot be replayed.

The Razer LAN encoder and legacy A3 scene encoder remain isolated
building blocks. The live H60A6 preview uses the configured provider's
Bluetooth status and write operations. The optional Platform API client
uses bounded HTTPS and a shared account pace for catalogue reads and
explicitly confirmed DIY activations.

## Coexistence with existing Govee integrations

Known LAN integrations initialize before Govee Ultimate when configured.
If UDP 4002 is already bound, Ultimate loads its actions without starting
LAN discovery or polling. The current listener keeps device state. A
reload can retry the native LAN bind after the other owner is removed.

H60A6 actions resolve the main light through the entity registry. The
Bluetooth action calls Home Assistant `light.turn_on` on the provider zone and
requires its Bluetooth configuration. The preview uses that connection
for writes and readback. It accepts only a powered-on static RGB ring,
stops on a main-light state change and verifies the restored segment
values when the light was not changed externally. It does not send power
commands. The provider still owns the light state.

## Home Control v1

Home Control discovers Govee Ultimate through its declarative
`home_control.json` file. Ultimate serves one menu script. The script uses
the dashboard's documented API to list supported lights and the named
scenes they report, and to offer an explicitly confirmed short preview
on an already-on H60A6. The preview action is intentionally absent from
the declaration's color-effect actions because it has a different input
contract. The two integrations do not import one another.
The script reads entity metadata from the v1 Home Assistant facade.
The public menu file is identical for all callers. The bootstrap URL
is fixed and sends `Cache-Control: no-store` so that intermediary caches
do not pair a stale menu with newly registered actions.

The H60A6 moving-point preset is in `catalogue/h60a6_moving_point.json`.
Version 1 defines the pattern, a palette of one to five RGB triples,
the default frames per second, and the rotation direction. Runtime
validation rejects unsupported versions, unknown fields and invalid
bounds. The catalogue's verified Bluetooth preview rate of 5 fps is
the requested rate from the fixture test. It is not a maximum rating.
