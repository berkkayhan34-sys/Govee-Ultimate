# SPDX-License-Identifier: GPL-3.0-or-later
"""Home Assistant lifecycle and discovery for one Govee LAN hub."""

import asyncio
import json
import logging
import random
from collections.abc import Awaitable, Callable, Sequence
from enum import StrEnum
from ipaddress import IPv4Address
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .ble import BLE_PRIMARY_SKUS, BleHub, BleLight, ble_mac_for_lan_id
from .cloud_actions import CloudActions
from .core.lan_protocol import MAX_KELVIN, MIN_KELVIN, RGB, Discovery
from .core.session import LightSession
from .effects import EffectStore
from .lan_scenes import LanScene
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
        lan_scenes: dict[str, dict[str, LanScene]],
    ) -> None:
        self.entry_id = entry.entry_id
        self.hub = LanHub(interfaces, self._discover)
        self.ble = BleHub(
            hass,
            lambda coro, name: entry.async_create_background_task(
                hass, coro, name=name
            ),
            self._announce_ble,
        )
        self._ble_listeners: set[Callable[[BleLight], None]] = set()
        self.effects = EffectStore(hass)
        self.lan_listener = LanListener.NO_IPV4
        self.devices: dict[str, LightSession] = {}
        # The Wi-Fi lights' streamed effects in chosen colours (set_effect), by
        # device id: (effect name, colours or None, speed or None).
        self.flow_players: dict[
            str,
            Callable[[str, Sequence[RGB] | None, float | None], Awaitable[None]],
        ] = {}
        self.cloud = CloudActions(hass, entry, self.devices)
        self._addresses: dict[IPv4Address, str] = {}
        self._announced: set[str] = set()
        self._listeners: set[Callable[[LightSession], None]] = set()
        self._ranges = ranges
        self._lan_scenes = lan_scenes
        self._poll_task: asyncio.Task | None = None
        # Set while the platforms are unloaded: an entity added then would
        # stay behind and block the same entity of the next setup.
        self.unloading = False
        self._scan_failed = False

    @property
    def lan_bound(self) -> bool:
        """Whether this entry owns the LAN listener."""
        return self.lan_listener is LanListener.BOUND

    def temperature_range(self, sku: str) -> tuple[int, int]:
        """Use the published LAN range unless the SKU has a narrower range."""
        return self._ranges.get(sku, (MIN_KELVIN, MAX_KELVIN))

    def lan_scenes(self, sku: str) -> dict[str, LanScene]:
        """The bundled Govee scenes a Wi-Fi light of this model plays itself (may be none)."""
        return self._lan_scenes.get(sku, {})

    def known_model(self, sku: str) -> bool:
        """Whether the bundled catalogue has an entry for this model."""
        return sku in self._ranges

    def listen(self, listener: Callable[[LightSession], None]) -> Callable[[], None]:
        """Subscribe to verified new lights and replay existing lights."""
        self._listeners.add(listener)
        for identity in sorted(self._announced):
            listener(self.devices[identity])
        return lambda: self._listeners.discard(listener)

    def listen_ble(self, listener: Callable[[BleLight], None]) -> Callable[[], None]:
        """Subscribe to BLE-primary lights and replay existing ones."""
        self._ble_listeners.add(listener)
        for light in tuple(self.ble.lights.values()):
            listener(light)
        return lambda: self._ble_listeners.discard(listener)

    def _announce_ble(self, light: BleLight) -> None:
        if self.unloading:
            return
        for listener in tuple(self._ble_listeners):
            listener(light)

    def lan_for(self, light: BleLight) -> LightSession | None:
        """The LAN session of the same physical light, if discovered."""
        for session in self.devices.values():
            if (
                session.discovery.sku == light.sku
                and ble_mac_for_lan_id(session.discovery.device_id) == light.address
            ):
                return session
        return None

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
        if device.discovery.sku in BLE_PRIMARY_SKUS:
            # One physical light, one set of entities: the BLE session owns
            # them and uses this LAN session only as a fallback.
            self.ble.ensure(ble_mac_for_lan_id(identity), device.discovery.sku)
            return
        if (
            device.state is not None
            and identity not in self._announced
            and not self.unloading
        ):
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
        """Stop polls, BLE sessions and release the UDP listener."""
        await self.ble.close()
        for device in self.devices.values():
            await device.close()
        self.hub.close()
        if self._poll_task is not None:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
