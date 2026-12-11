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

Run the LAN protocol and state tests with only Python:

```powershell
$env:PYTHONPATH = "custom_components/govee_ultimate"
python -m unittest discover -s tests/core -v
```

The Home Assistant test drives discovery and the normal `light.turn_on`
and `light.turn_off` service paths against an isolated LAN transport.

2026-12-11 LAN read-only check: discovery and status replied from one H60A6
(Wi-Fi firmware 1.00.49) and two H80A4 fixtures (1.00.29). H612F did not
reply in that check. This establishes status communication only. Physical
control, H612F reachability and the 24-hour observation are still open.

## Device tests for later phases

Use real captures or trustworthy independent reference vectors for packets.
Use simulated failures at transport boundaries and test each scenario in
specification §10.3. Run hardware acceptance per SKU and record the firmware,
transport, expected behavior and observation. Ask the owner for the exact
device and time window before any test that changes a light. Obtain separate
authorization for a live restart.
