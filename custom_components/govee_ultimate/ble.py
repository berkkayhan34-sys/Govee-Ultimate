# SPDX-License-Identifier: GPL-3.0-or-later
"""Held Bluetooth sessions for Govee lights whose full feature set is BLE-only.

The H60A6 accepts one BLE connection at a time and stops advertising while a
phone or another integration holds it. Ultimate therefore keeps the link up
(``idle_disconnect=0``) instead of connecting per command, so commands land in
tens of milliseconds and nothing else can grab the light between commands.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from bleak.backends.device import BLEDevice
from govee_ble_local import (
    Device,
    DeviceState,
    GoveeBleConnectionError,
    GoveeBleError,
    GoveeBleHandshakeError,
    GoveeBleTimeout,
    create_device,
)
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant, callback

_LOGGER = logging.getLogger(__name__)

# Models whose control goes over BLE first. Others stay LAN-only: their LAN
# protocol already covers what they can do, and each held BLE link uses one of
# the adapter's few connection slots.
BLE_PRIMARY_SKUS = frozenset({"H60A6"})

POLL_INTERVAL = 30.0
POLL_CONNECT_TIMEOUT = 20.0
# A light that has not answered for this long is reported unavailable.
STALE_AFTER = 95.0
# Upper bound for one user command, retries included. The library's own
# per-operation bound is 45 s, far longer than an automation should wait.
COMMAND_TIMEOUT = 25.0
# Failures caused by the link, not by the command: worth one retry on a fresh
# connection. Rejections and invalid values are not retried.
TRANSIENT_ERRORS = (GoveeBleConnectionError, GoveeBleTimeout, GoveeBleHandshakeError)


def ble_mac_for_lan_id(device_id: str) -> str:
    """Derive the BLE address from a LAN device id.

    Govee LAN ids end with the Wi-Fi MAC; the BLE MAC is that address plus one
    (H60A6 ``…:EE:01`` advertises as ``…:EE:02``, H80A4 ``…:EE:03`` as
    ``GVH80A4EE04``).
    """
    octets = device_id.upper().split(":")[-6:]
    value = (int("".join(octets), 16) + 1) & 0xFFFFFFFFFFFF
    raw = f"{value:012X}"
    return ":".join(raw[i : i + 2] for i in range(0, 12, 2))


def sku_from_local_name(name: str | None) -> str | None:
    """Return the model from a ``GVH60A6EE02``-style advertised name."""
    if not name:
        return None
    for prefix in ("GVH", "Govee_H", "ihoment_H"):
        if name.startswith(prefix):
            rest = name[len(prefix) :]
            sku = "H" + rest[:4]
            return sku.upper() if len(sku) == 5 else None
    return None


class BleLight:
    """One held BLE session and the state the entities read."""

    def __init__(self, hass: HomeAssistant, address: str, sku: str) -> None:
        self.hass = hass
        self.address = address.upper()
        self.sku = sku
        self.device: Device | None = None
        self.listeners: set[Callable[[], None]] = set()
        self.last_ok: float | None = None
        self.last_error: str | None = None
        self.transport = "offline"
        # Name of the custom effect last started, shown while it plays.
        self.custom_effect: str | None = None
        self._unregister_state: Callable[[], None] | None = None
        self._task: asyncio.Task | None = None
        self._wake = asyncio.Event()
        self._closed = False

    # -- lifecycle -----------------------------------------------------

    @property
    def state(self) -> DeviceState | None:
        return self.device.state if self.device else None

    @property
    def available(self) -> bool:
        if self.device is None or self.last_ok is None:
            return False
        return self.hass.loop.time() - self.last_ok < STALE_AFTER

    def start(self, create_task: Callable[..., asyncio.Task]) -> None:
        self._task = create_task(self._run(), f"govee_ultimate BLE {self.address}")

    @callback
    def update_ble_device(self, ble_device: BLEDevice) -> None:
        """Called from the Bluetooth stack with a fresher route to the light."""
        if self.device is None:
            try:
                # Built without the advertisement on purpose: newer H60A6
                # firmware advertises pact (1, 4), which govee-ble-local
                # 1.10.0 does not list; the default H60A6 profile is right.
                self.device = create_device(ble_device, self.sku, idle_disconnect=0)
            except GoveeBleError as err:
                _LOGGER.error(
                    "%s: govee-ble-local cannot drive this %s: %s",
                    self.address,
                    self.sku,
                    err,
                )
                return
            self._unregister_state = self.device.register_callback(self._on_state)
            self._wake.set()
        else:
            self.device.update_ble_device(ble_device)
            if not self.available:
                self._wake.set()

    @callback
    def refresh_route(self) -> None:
        """Take Home Assistant's current route to the light (e.g. after BlueZ restarted)."""
        if ble_device := bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        ):
            self.update_ble_device(ble_device)

    @callback
    def _on_state(self, _state: DeviceState) -> None:
        self._notify()

    @callback
    def _notify(self) -> None:
        for listener in tuple(self.listeners):
            listener()

    async def _run(self) -> None:
        while not self._closed:
            if self.device is not None:
                await self.poll()
            self._wake.clear()
            try:
                async with asyncio.timeout(POLL_INTERVAL):
                    await self._wake.wait()
            except TimeoutError:
                pass

    async def poll(self) -> None:
        assert self.device is not None
        if not self.available:
            self.refresh_route()
        try:
            await self.device.update(connect_timeout=POLL_CONNECT_TIMEOUT)
        except GoveeBleError as err:
            self._failed(err)
        except Exception:  # library defect must not kill the poll loop
            _LOGGER.exception("%s: unexpected error polling the light", self.address)
            self._failed(None)
        else:
            self._succeeded()

    def _succeeded(self) -> None:
        was = self.available
        self.last_ok = self.hass.loop.time()
        self.last_error = None
        self.transport = "ble"
        if not was:
            _LOGGER.info("%s (%s) is reachable over Bluetooth", self.address, self.sku)
        self._notify()

    def _failed(self, err: BaseException | None) -> None:
        self.last_error = type(err).__name__ if err else "internal_error"
        _LOGGER.debug("%s: Bluetooth operation failed: %s", self.address, err)
        if not self.available:
            self.transport = "offline"
        self._notify()

    async def run(self, operation: Callable[[Device], Any]) -> None:
        """Run one command, retrying once on a fresh link; raise its last error.

        Light commands set absolute values (power, colour, scene), so sending
        one again after a dropped link cannot double an effect.
        """
        if self.device is None:
            self.refresh_route()
        if self.device is None:
            raise GoveeBleConnectionError(
                f"{self.address} has not been seen over Bluetooth yet"
            )
        try:
            async with asyncio.timeout(COMMAND_TIMEOUT):
                try:
                    await operation(self.device)
                except TRANSIENT_ERRORS as err:
                    _LOGGER.debug("%s: retrying after %s", self.address, err)
                    self.refresh_route()
                    await operation(self.device)
        except TimeoutError:
            err = GoveeBleTimeout(
                f"{self.address}: no answer within {COMMAND_TIMEOUT:.0f} s"
            )
            self._failed(err)
            raise err from None
        except GoveeBleError as err:
            self._failed(err)
            raise
        self._succeeded()

    async def close(self) -> None:
        self._closed = True
        self._wake.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._unregister_state is not None:
            self._unregister_state()
        if self.device is not None:
            await self.device.stop()


class BleHub:
    """Find BLE-primary lights through Home Assistant's Bluetooth stack."""

    def __init__(
        self,
        hass: HomeAssistant,
        create_task: Callable[..., asyncio.Task],
        announce: Callable[[BleLight], None],
    ) -> None:
        self.hass = hass
        self.lights: dict[str, BleLight] = {}
        self._create_task = create_task
        self._announce = announce
        self._cancel: list[Callable[[], None]] = []

    def start(self) -> None:
        for sku in BLE_PRIMARY_SKUS:
            self._cancel.append(
                bluetooth.async_register_callback(
                    self.hass,
                    self._on_advertisement,
                    bluetooth.BluetoothCallbackMatcher(
                        local_name=f"GV{sku}*", connectable=True
                    ),
                    bluetooth.BluetoothScanningMode.ACTIVE,
                )
            )
        for info in bluetooth.async_discovered_service_info(
            self.hass, connectable=True
        ):
            self._on_advertisement(info, bluetooth.BluetoothChange.ADVERTISEMENT)

    @callback
    def _on_advertisement(
        self,
        info: bluetooth.BluetoothServiceInfoBleak,
        _change: bluetooth.BluetoothChange,
    ) -> None:
        sku = sku_from_local_name(info.name)
        if sku not in BLE_PRIMARY_SKUS:
            return
        light = self.ensure(info.address, sku)
        light.update_ble_device(info.device)

    def ensure(self, address: str, sku: str) -> BleLight:
        """Return the session for ``address``, creating and announcing it once."""
        address = address.upper()
        if (light := self.lights.get(address)) is None:
            light = self.lights[address] = BleLight(self.hass, address, sku)
            light.start(self._create_task)
            if ble_device := bluetooth.async_ble_device_from_address(
                self.hass, address, connectable=True
            ):
                light.update_ble_device(ble_device)
            self._announce(light)
        return light

    async def close(self) -> None:
        for cancel in self._cancel:
            cancel()
        self._cancel.clear()
        for light in self.lights.values():
            await light.close()
