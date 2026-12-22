# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify that the checked-in metadata matches its source."""

import json
import re
import subprocess
import sys
from pathlib import Path


def test_generated_files_are_current() -> None:
    """Check the same repository files that the installer will use."""
    root = Path(__file__).resolve().parents[1]
    subprocess.run(
        [sys.executable, "scripts/generate_services.py", "--check"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )


def test_the_catalogue_keeps_home_controls_limits() -> None:
    """Home Control ignores the whole catalogue when one entry breaks a limit of
    its effects syntax (docs/effects-file.md there): it happened with Ribbon's
    seven colours."""
    root = Path(__file__).resolve().parents[1]
    declaration = json.loads(
        (root / "custom_components/govee_ultimate/home_control.json").read_text()
    )
    effects = declaration["catalogue"]["effects"]
    assert len(effects) <= 256
    assert 2 <= declaration["set_effect_colors"] <= 5
    for effect in effects:
        palette = effect.get("palette", [])
        assert 1 <= len(palette) <= 5, (effect["id"], palette)
        assert all(re.fullmatch(r"#[0-9a-f]{6}", c) for c in palette), effect["id"]
        assert len(effect.get("variants", [])) <= 8, effect["id"]
