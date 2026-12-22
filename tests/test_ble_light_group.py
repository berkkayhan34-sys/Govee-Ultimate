# SPDX-License-Identifier: GPL-3.0-or-later
"""The H60A6 shows as a group of its own lights: the centre panel and the ring, a gradient of its wedges."""

from types import SimpleNamespace

from govee_ble_local import Zone
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import color as color_util

from custom_components.govee_ultimate.ble_light import BleMainLight, BleZoneLight
from custom_components.govee_ultimate.const import DOMAIN

ADDRESS = "AA:BB:CC:DD:EE:01"


def ceiling(zones) -> BleMainLight:
    device = SimpleNamespace(zones=[SimpleNamespace(name=z) for z in zones])
    light = SimpleNamespace(address=ADDRESS, sku="H60A6", device=device)
    return BleMainLight(light, lambda: None, None)


async def test_the_ceiling_light_is_a_group_of_its_centre_and_ring(
    hass: HomeAssistant,
) -> None:
    registry = er.async_get(hass)
    for zone in ("main", "background"):
        registry.async_get_or_create(
            "light", DOMAIN, f"{ADDRESS}_zone_{zone}", suggested_object_id=zone
        )
    entity = ceiling(["main", "background"])
    entity.hass = hass
    # Members only: no zone colours, so Home Control shows a group whose
    # lights open out of its tile, not one light drawn as zones.
    assert entity.extra_state_attributes == {
        "entity_id": ["light.main", "light.background"]
    }


async def test_a_light_with_fewer_than_two_parts_is_no_group(
    hass: HomeAssistant,
) -> None:
    er.async_get(hass).async_get_or_create(
        "light", DOMAIN, f"{ADDRESS}_zone_main", suggested_object_id="main"
    )
    entity = ceiling(["main", "background"])  # the ring has no entity
    entity.hass = hass
    assert entity.extra_state_attributes is None


def ring(segments):
    state = SimpleNamespace(
        segments=[
            SimpleNamespace(index=i, rgb=rgb, brightness=100) for i, rgb in segments
        ]
    )
    light = SimpleNamespace(address=ADDRESS, sku="H60A6", device=None, state=state)
    entity = BleZoneLight(light, Zone("background", 1, tuple(range(12))))
    return entity


def wedge_lights(hass, disabled=()):
    registry = er.async_get(hass)
    for index in range(12):
        registry.async_get_or_create(
            "light",
            DOMAIN,
            f"{ADDRESS}_segment_{index}",
            suggested_object_id=f"wedge_{index + 1}",
            disabled_by=er.RegistryEntryDisabler.INTEGRATION
            if index in disabled
            else None,
        )


async def test_the_ring_is_a_gradient_light_of_its_twelve_wedges_clockwise(
    hass: HomeAssistant,
) -> None:
    wedge_lights(hass)
    entity = ring([(0, (255, 0, 0)), (3, (0, 0, 255))])
    entity.hass = hass
    attributes = entity.extra_state_attributes
    assert attributes["entity_id"] == [f"light.wedge_{n}" for n in range(1, 13)]
    colours = attributes["zone_colors"]
    assert len(colours) == 12
    assert colours[0] == [round(v, 4) for v in color_util.color_RGB_to_xy(255, 0, 0)]
    assert colours[3] == [round(v, 4) for v in color_util.color_RGB_to_xy(0, 0, 255)]
    # A wedge with no colour reported takes the ring's (its first wedge's).
    assert colours[1] == colours[0]


async def test_a_ring_with_a_wedge_light_disabled_is_no_gradient(
    hass: HomeAssistant,
) -> None:
    wedge_lights(hass, disabled={5})
    entity = ring([(0, (255, 0, 0))])
    entity.hass = hass
    assert entity.extra_state_attributes is None


async def test_the_centre_is_a_plain_light(hass: HomeAssistant) -> None:
    light = SimpleNamespace(address=ADDRESS, sku="H60A6", device=None, state=None)
    entity = BleZoneLight(light, Zone("main", 0, (12,)))
    entity.hass = hass
    assert entity.extra_state_attributes is None


def zone_of(*, whole_kelvin=None, scene=None, zone_kelvin=None):
    state = SimpleNamespace(
        color_temp_kelvin=whole_kelvin,
        scene_code=scene,
        segments=[SimpleNamespace(index=12, rgb=(255, 185, 105), brightness=100)],
    )
    device = SimpleNamespace(
        state=state, zone_color_temp_kelvin=lambda name: zone_kelvin
    )
    light = SimpleNamespace(address=ADDRESS, sku="H60A6", device=device, state=state)
    return BleZoneLight(light, Zone("main", 0, (12,)))


def test_a_zone_of_a_white_light_is_that_white() -> None:
    # The H60A6 reports no temperature per zone: its segments carry the RGB
    # tint of the white, which Home Control would show as orange.
    zone = zone_of(whole_kelvin=3000)
    assert zone.color_mode == "color_temp"
    assert zone.color_temp_kelvin == 3000


def test_a_zone_shows_its_colour_when_the_light_is_not_white() -> None:
    for zone in (zone_of(), zone_of(whole_kelvin=3000, scene=42)):
        assert zone.color_mode == "rgb"
        assert zone.color_temp_kelvin is None
        assert zone.rgb_color == (255, 185, 105)


def test_a_zone_reporting_its_own_temperature_keeps_it() -> None:
    zone = zone_of(whole_kelvin=3000, zone_kelvin=4500)
    assert zone.color_temp_kelvin == 4500
