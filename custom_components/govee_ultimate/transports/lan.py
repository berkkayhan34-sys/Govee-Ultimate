# SPDX-License-Identifier: GPL-3.0-or-later
"""One UDP listener for discovery and status replies."""

import asyncio
import socket
from collections.abc import Callable
from ipaddress import IPv4Address

from ..core.lan_protocol import (
    CLIENT_PORT,
    DEVICE_PORT,
    DISCOVERY_TARGET,
    SCAN,
    STATUS,
    Discovery,
    LightState,
    decode_response,
)

READ_TIMEOUT = 1.0
SCAN_RESPONSE_WINDOW = 3.0


class LanHub(asyncio.DatagramProtocol):
    """Dispatch LAN replies from one configured IPv4 interface."""

    def __init__(
        self, interfaces: tuple[IPv4Address, ...], discover: Callable[[Discovery], None]
    ) -> None:
        self._interfaces = interfaces
        self._discover = discover
        self._pending: dict[IPv4Address, asyncio.Future[LightState]] = {}
        self._transport: asyncio.DatagramTransport | None = None
        self._socket: socket.socket | None = None
        self._scan_until = 0.0

    async def open(self) -> None:
        """Bind exclusively so concurrent listeners cannot consume our replies."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
            for interface in self._interfaces:
                sock.setsockopt(
                    socket.IPPROTO_IP,
                    socket.IP_ADD_MEMBERSHIP,
                    socket.inet_aton(DISCOVERY_TARGET[0]) + interface.packed,
                )
            sock.bind(("", CLIENT_PORT))
            sock.setblocking(False)
            await asyncio.get_running_loop().create_datagram_endpoint(
                lambda: self, sock=sock
            )
            self._socket = sock
        except BaseException:
            sock.close()
            raise

    def connection_made(self, transport: asyncio.DatagramTransport) -> None:
        self._transport = transport

    def connection_lost(self, exc: Exception | None) -> None:
        self._transport = None
        self._socket = None
        for future in self._pending.values():
            if not future.done():
                future.cancel()

    def close(self) -> None:
        """Stop listening and release outstanding reads."""
        if self._transport is not None:
            self._transport.close()

    def scan(self) -> None:
        """Request discovery without changing any device state."""
        if self._socket is None:
            raise OSError("Govee LAN socket is closed")
        self._scan_until = asyncio.get_running_loop().time() + SCAN_RESPONSE_WINDOW
        for interface in self._interfaces:
            self._socket.setsockopt(
                socket.IPPROTO_IP, socket.IP_MULTICAST_IF, interface.packed
            )
            self._send(SCAN, DISCOVERY_TARGET)

    def send(self, host: IPv4Address, packet: bytes) -> None:
        """Send a control packet to a previously discovered device."""
        self._send(packet, (str(host), DEVICE_PORT))

    def _send(self, packet: bytes, target: tuple[str, int]) -> None:
        if self._transport is None or self._transport.is_closing():
            raise OSError("Govee LAN socket is closed")
        self._transport.sendto(packet, target)

    async def read(self, host: IPv4Address) -> LightState | None:
        """Solicit one status packet for this address."""
        if host in self._pending:
            return None
        future = asyncio.get_running_loop().create_future()
        self._pending[host] = future
        try:
            self.send(host, STATUS)
            return await asyncio.wait_for(future, timeout=READ_TIMEOUT)
        except OSError, TimeoutError:
            return None
        finally:
            self._pending.pop(host)
            if not future.done():
                future.cancel()

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        """Use the UDP sender to bind responses to discovery or a pending read."""
        if not isinstance(reply := decode_response(data), (Discovery, LightState)):
            return
        source = IPv4Address(addr[0])
        if isinstance(reply, Discovery):
            if (
                reply.host == source
                and asyncio.get_running_loop().time() <= self._scan_until
            ):
                self._discover(reply)
        elif (future := self._pending.get(source)) is not None and not future.done():
            future.set_result(reply)
