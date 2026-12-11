<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Verification

Use Python 3.14 through uv. The test harness pins Home Assistant 2026.10.4.
Home Assistant tests run on Linux (including GitHub Actions).

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/generate_services.py --check
uv run --locked pytest
```

Phase 0 tests verify hub creation, duplicate setup rejection, deletion and
creation again, and generated translation freshness. The three GitHub jobs
must pass. Follow the README's installation instructions on a test instance.
Confirm the integration is loaded and the second setup is rejected.

## Device tests for later phases

Use real captures or trustworthy independent reference vectors for packets.
Use simulated failures at transport boundaries and test each scenario in
specification §10.3. Run hardware acceptance per SKU and record the firmware,
transport, expected behavior and observation. Ask the owner for the exact
device and time window before any test that changes a light. Obtain separate
authorization for a live restart.
