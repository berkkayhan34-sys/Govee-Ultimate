# SPDX-License-Identifier: GPL-3.0-or-later
"""Test fixtures for loading the custom integration."""

import pytest


@pytest.fixture(autouse=True)
def load_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom-component loading for the test Home Assistant instance."""
