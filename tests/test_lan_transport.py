# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the UDP status round trip on loopback only."""

import asyncio
from ipaddress import IPv4Address

from custom_components.govee_ultimate.core.lan_protocol import LightState
from custom_components.govee_ultimate.transports import lan

RESPONSE = (
    b'{"msg":{"cmd":"devStatus","data":{"onOff":1,"brightness":100,'
    b'"color":{"r":255,"g":0,"b":0},"colorTemInKelvin":7200}}}'
)


class SimulatedFixture(asyncio.DatagramProtocol):
    """A Govee fixture that answers a status request."""

    def connection_made(self, transport):
        self.transport = transport
        self.query = None

    def datagram_received(self, packet, addr):
        self.query = packet
        self.transport.sendto(RESPONSE, addr)


async def test_reads_status_over_loopback(monkeypatch, socket_enabled):
    """Send a real UDP query and resolve the pending read with the reply."""
    loop = asyncio.get_running_loop()
    transport, fixture = await loop.create_datagram_endpoint(
        SimulatedFixture, local_addr=("127.0.0.1", 0)
    )
    loopback = IPv4Address("127.0.0.1")
    hub = lan.LanHub((loopback,), lambda discovery: None)
    try:
        monkeypatch.setattr(lan, "DEVICE_PORT", transport.get_extra_info("sockname")[1])
        await loop.create_datagram_endpoint(lambda: hub, local_addr=("127.0.0.1", 0))
        assert await hub.read(loopback) == LightState(True, 100, (255, 0, 0), 7200)
        assert fixture.query == b'{"msg":{"cmd":"devStatus","data":{}}}'
    finally:
        hub.close()
        transport.close()
