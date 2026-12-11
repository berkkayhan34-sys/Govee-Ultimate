# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify that the checked-in metadata matches its source."""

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
