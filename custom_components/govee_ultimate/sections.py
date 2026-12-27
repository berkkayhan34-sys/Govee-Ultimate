# SPDX-License-Identifier: GPL-3.0-or-later
"""Still colours for the parts of a Wi-Fi strip, which the strip holds itself.

The colours go out as the Bluetooth frames the Govee app writes (33 05 15 01, a
colour and the segments it is for), carried over Wi-Fi by the LAN pass-through
(ptReal). Nothing is streamed.
"""

from govee_ble_local.wire import build

from .core.lan_protocol import RGB

SECTIONS = 5
# The segments of the models that have sections. Govee's account data for an
# H612F lists 10 (2026-12-13).
SEGMENTS = {"H612F": 10}


def sections_of(sku: str) -> int:
    """How many sections a light of this model has; 0 when it is one colour."""
    return SECTIONS if sku in SEGMENTS else 0


def section_frames(sku: str, colours: tuple[RGB, ...]) -> tuple[bytes, ...]:
    """The frames that colour the sections, one for each colour used."""
    segments = SEGMENTS[sku]
    masks: dict[RGB, int] = {}
    for segment in range(segments):
        colour = colours[segment * len(colours) // segments]
        masks[colour] = masks.get(colour, 0) | 1 << segment
    # "h60a6" is the library's name for this frame's layout. A colour is sent as
    # it is, without the conversion of whites that needs a temperature range.
    return tuple(
        build.segment_rgb(mask, *colour, "h60a6", segments)
        for colour, mask in masks.items()
    )
