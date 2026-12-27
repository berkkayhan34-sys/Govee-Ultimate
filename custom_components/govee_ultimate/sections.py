# SPDX-License-Identifier: GPL-3.0-or-later
"""Still colours for the parts of a Wi-Fi strip, which the strip holds itself.

The colours go out as the Bluetooth frames the Govee app writes (33 05 15 01, a
colour and the segments it is for), carried over Wi-Fi by the LAN pass-through
(ptReal). Nothing is streamed.
"""

from govee_ble_local.wire import build

from .core.lan_protocol import RGB

# How many segments these frames can address on a model. An H612F takes 5, as
# watched on the strip on 2026-12-28; Govee's cloud numbers 10 on it. A mask with
# only bits past the last segment colours the whole strip.
SEGMENTS = {"H612F": 5}


def sections_of(sku: str) -> int:
    """How many sections a light of this model has; 0 when it is one colour."""
    return SEGMENTS.get(sku, 0)


def section_frames(sku: str, colours: tuple[RGB, ...]) -> tuple[bytes, ...]:
    """The frames that colour the sections, one for each colour used."""
    masks: dict[RGB, int] = {}
    for segment, colour in enumerate(colours):
        masks[colour] = masks.get(colour, 0) | 1 << segment
    # "h60a6" is the library's name for this frame's layout. A colour is sent as
    # it is, without the conversion of whites that needs a temperature range.
    return tuple(
        build.segment_rgb(mask, *colour, "h60a6", SEGMENTS[sku])
        for colour, mask in masks.items()
    )
