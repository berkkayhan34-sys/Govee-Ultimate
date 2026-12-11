<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Architecture

Phase 0 implements the Home Assistant config flow and entry lifecycle. One
installation gets one stable hub entry, with empty data. A repeat flow is
aborted by the config-entry system. Setup and unload carry no device or
network side effects.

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
