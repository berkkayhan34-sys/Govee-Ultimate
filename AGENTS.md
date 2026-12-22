<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Govee Ultimate

- Domain: `govee_ultimate`. Unofficial. Use original brand assets.
- Work order and acceptance: `docs/roadmap.md`. Decisions: `docs/decisions.md`.
- Source layout: `docs/architecture.md`. Protocol facts: `docs/protocol.md`.
- Keep `core/` independent of Home Assistant. Use independent golden packet vectors.
- Never expose credentials. Admin-only and destructive actions require `confirm: true`.
- Get explicit approval for each live restart or hardware test that changes a light.
- Use a work branch and pull request for changes to `main`.
- Follow `docs/testing.md`. Regenerate translation files via `scripts/generate_services.py`
  and `home_control.json` via `scripts/generate_home_control.py`.
- License: GPL-3.0-or-later. Preserve third-party notices where applicable.
