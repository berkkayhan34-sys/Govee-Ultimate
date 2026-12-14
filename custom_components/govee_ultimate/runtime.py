# SPDX-License-Identifier: GPL-3.0-or-later
"""Home Assistant lifecycle and discovery for one Govee LAN hub."""

import asyncio
import json
import logging
import random
from collections.abc import Callable
from enum import StrEnum
from ipaddress import IPv4Address
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .cloud_actions import CloudActions
from .coexistence import CoexistenceActions
from .core.lan_protocol import MAX_KELVIN, MIN_KELVIN, Discovery
from .core.session import LightSession
from .transports.lan import SCAN_RESPONSE_WINDOW, LanHub

_LOGGER = logging.getLogger(__name__)
MAX_DEVICES = 128
CATALOGUE = Path(__file__).with_name("catalogue") / "skus.json"

type GoveeConfigEntry = ConfigEntry[Runtime]


class LanListener(StrEnum):
    BOUND = "bound"
    OCCUPIED = "occupied"
    NO_IPV4 = "no_ipv4"


def load_temperature_ranges() -> dict[str, tuple[int, int]]:
    """Read the bundled model-specific LAN temperature range."""
    models = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    return {
        sku: (features["min_kelvin"], features["max_kelvin"])
        for sku, features in models.items()
    }


class Runtime:
    """Own the listener, address assignments and confirmed devices."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        interfaces: tuple[IPv4Address, ...],
        ranges: dict[str, tuple[int, int]],
    ) -> None:
        self.hub = LanHub(interfaces, self._discover)
        self.actions = CoexistenceActions(hass)
        self.lan_listener = LanListener.NO_IPV4
        self.devices: dict[str, LightSession] = {}
        self.cloud = CloudActions(hass, entry, self.devices)
        self._addresses: dict[IPv4Address, str] = {}
        self._announced: set[str] = set()
        self._listeners: set[Callable[[LightSession], None]] = set()
        self._ranges = ranges
        self._poll_task: asyncio.Task | None = None
        self._scan_failed = False

    @property
    def lan_bound(self) -> bool:
        """Whether this entry owns the LAN listener."""
        return self.lan_listener is LanListener.BOUND

    def temperature_range(self, sku: str) -> tuple[int, int]:
        """Use the published LAN range unless the SKU has a narrower range."""
        return self._ranges.get(sku, (MIN_KELVIN, MAX_KELVIN))

    def known_model(self, sku: str) -> bool:
        """Whether the bundled catalogue has an entry for this model."""
        return sku in self._ranges

    def listen(self, listener: Callable[[LightSession], None]) -> Callable[[], None]:
        """Subscribe to verified new lights and replay existing lights."""
        self._listeners.add(listener)
        for identity in sorted(self._announced):
            listener(self.devices[identity])
        return lambda: self._listeners.discard(listener)

    def _discover(self, discovery: Discovery) -> None:
        identity = discovery.device_id
        session = self.devices.get(identity)
        if session is None and len(self.devices) >= MAX_DEVICES:
            return
        if session is not None and session.discovery.sku != discovery.sku:
            return

        if (previous_owner := self._addresses.get(discovery.host)) not in (
            None,
            identity,
        ):
            self.devices[previous_owner].disconnect()

        if session is None:
            self.devices[identity] = LightSession(discovery, self.hub)
        else:
            previous = session.discovery.host
            if previous != discovery.host and self._addresses.get(previous) == identity:
                del self._addresses[previous]
            session.update_discovery(discovery)

        self._addresses[discovery.host] = identity

    async def poll(self) -> None:
        """Read all discovered lights without writing any light state."""
        try:
            self.hub.scan()
        except OSError:
            if not self._scan_failed:
                _LOGGER.warning("Govee LAN discovery could not send a scan")
            self._scan_failed = True
        else:
            self._scan_failed = False
            await asyncio.sleep(SCAN_RESPONSE_WINDOW)
        async with asyncio.TaskGroup() as group:
            for device in tuple(self.devices.values()):
                group.create_task(self._refresh(device))

    async def _refresh(self, device: LightSession) -> None:
        await device.refresh()
        identity = device.discovery.device_id
        if device.state is not None and identity not in self._announced:
            self._announced.add(identity)
            for listener in tuple(self._listeners):
                listener(device)

    async def run(self) -> None:
        """Run staggered status polls while the integration is active."""
        loop = asyncio.get_running_loop()
        while True:
            started = loop.time()
            await self.poll()
            await asyncio.sleep(max(0, started + random.uniform(10, 15) - loop.time()))

    def start(self, entry: GoveeConfigEntry, hass: HomeAssistant) -> None:
        """Start polling after platform subscriptions are registered."""
        self._poll_task = entry.async_create_background_task(
            hass, self.run(), name="govee_ultimate LAN polling"
        )

    async def close(self) -> None:
        """Stop polls and release the UDP listener."""
        for device in self.devices.values():
            device.disconnect()
        self.hub.close()
        if self._poll_task is not None:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
