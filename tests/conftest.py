# SPDX-License-Identifier: GPL-3.0-or-later
"""Test fixtures for loading the custom integration."""

from ipaddress import IPv4Address
from unittest.mock import AsyncMock, Mock

import pytest


@pytest.fixture(autouse=True)
def load_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom-component loading for the test Home Assistant instance."""


@pytest.fixture
def isolate_govee_network(monkeypatch) -> None:
    """Make Home Assistant integration tests use a simulated LAN boundary."""
    component = "custom_components.govee_ultimate"
    monkeypatch.setattr(
        f"{component}.async_get_enabled_source_ips",
        AsyncMock(return_value=[IPv4Address("192.0.2.1")]),
    )
    monkeypatch.setattr(f"{component}.transports.lan.LanHub.open", AsyncMock())
    monkeypatch.setattr(f"{component}.transports.lan.LanHub.scan", Mock())
    monkeypatch.setattr(f"{component}.transports.lan.LanHub.send", Mock())
    monkeypatch.setattr(f"{component}.runtime.Runtime.start", Mock())
