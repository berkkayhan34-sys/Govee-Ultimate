# SPDX-License-Identifier: GPL-3.0-or-later
"""Effects streamed to a Wi-Fi light picture by picture, for movement its own scenes lack.

The light's own Rainbow turns the whole strip one colour at a time. This one
flows from the strip's start to its end, like an RGB computer fan. Settled
with the owner on an H612F on 2026-12-17: 10 unblended colour blocks at 25
pictures a second. With HSV colours each block flashed to a primary before
it settled; the constant-sum wheel below does not. The same flow plays in
chosen colours (a scene's, through set_effect; the owner, 2026-12-18).
"""

from collections.abc import Callable, Mapping, Sequence

from .core.lan_protocol import RAZER_MAX_COLOURS, RGB
from .core.session import Painter

RAINBOW_PASSES_PER_SECOND = 0.2
# A flow in chosen colours takes as many as Home Control's markers give
# (recolour.MAX_COLOURS); speed 0 to 1 sets how many times a second the
# colours pass along the strip.
MAX_FLOW_COLOURS = 5
SLOWEST_PASSES, FASTEST_PASSES = 0.05, 0.5

# A streamed effect: its painter, in the effect's own colours (None) or in
# chosen ones, at its own speed (None) or a chosen one.
type Flow = Callable[[Sequence[RGB] | None, float | None], Painter]


def _wheel(hue: float) -> RGB:
    # Red to green to blue and back, the channels always summing to full, so
    # no point of the wheel is brighter than another.
    third = int(hue * 3) % 3
    fraction = hue * 3 - int(hue * 3)
    red, green, blue = (
        (1 - fraction, fraction, 0.0),
        (0.0, 1 - fraction, fraction),
        (fraction, 0.0, 1 - fraction),
    )[third]
    return round(red * 255), round(green * 255), round(blue * 255)


def rainbow(seconds: float) -> tuple[RGB, ...]:
    """The whole colour wheel along the strip, moving from its start to its end."""
    phase = seconds * RAINBOW_PASSES_PER_SECOND
    return tuple(
        _wheel((block / RAZER_MAX_COLOURS - phase) % 1.0)
        for block in range(RAZER_MAX_COLOURS)
    )


def palette_flow(colours: Sequence[RGB], passes_per_second: float) -> Painter:
    """The colours along the strip, each blending into the next and the last into the first, moving from its start to its end."""
    if not 1 <= len(colours) <= MAX_FLOW_COLOURS:
        raise ValueError(f"A flow takes 1 to {MAX_FLOW_COLOURS} colours")
    count = len(colours)

    def paint(seconds: float) -> tuple[RGB, ...]:
        phase = seconds * passes_per_second
        picture = []
        for block in range(RAZER_MAX_COLOURS):
            place = ((block / RAZER_MAX_COLOURS - phase) % 1.0) * count
            first = int(place) % count
            share = place - int(place)
            start, end = colours[first], colours[(first + 1) % count]
            picture.append(
                tuple(
                    round(a + (b - a) * share) for a, b in zip(start, end, strict=True)
                )
            )
        return tuple(picture)

    return paint


def _passes(speed: float | None) -> float:
    if speed is None:
        return RAINBOW_PASSES_PER_SECOND
    if not 0 <= speed <= 1:
        raise ValueError("Speed is from 0 to 1")
    return SLOWEST_PASSES + (FASTEST_PASSES - SLOWEST_PASSES) * speed


def rainbow_flow(colours: Sequence[RGB] | None, speed: float | None) -> Painter:
    """The rainbow as settled, or the same flow in chosen colours and speed."""
    passes = _passes(speed)
    if colours:
        return palette_flow(colours, passes)
    if speed is None:
        return rainbow
    return lambda seconds: rainbow(seconds * passes / RAINBOW_PASSES_PER_SECOND)


# Fade: the whole strip one colour, cross-fading to the next and from the last
# back to the first (Berk's choice for his strip, 2026-12-19). Its own
# colours are the rainbow's.
FADE_SECONDS_PER_COLOUR = 4.0
SLOWEST_FADE, FASTEST_FADE = 10.0, 1.0
FADE_COLOURS: tuple[RGB, ...] = (
    (255, 0, 0),
    (255, 208, 0),
    (0, 255, 0),
    (0, 128, 255),
    (140, 0, 255),
)


def fade(colours: Sequence[RGB], seconds_per_colour: float) -> Painter:
    """The whole strip one colour at a time, each cross-fading into the next."""
    if not 1 <= len(colours) <= MAX_FLOW_COLOURS:
        raise ValueError(f"A fade takes 1 to {MAX_FLOW_COLOURS} colours")
    count = len(colours)

    def paint(seconds: float) -> tuple[RGB, ...]:
        place = (seconds / seconds_per_colour) % count
        first = int(place) % count
        share = place - int(place)
        start, end = colours[first], colours[(first + 1) % count]
        colour = tuple(
            round(a + (b - a) * share) for a, b in zip(start, end, strict=True)
        )
        return (colour,) * RAZER_MAX_COLOURS

    return paint


def fade_flow(colours: Sequence[RGB] | None, speed: float | None) -> Painter:
    """The fade in its own colours or chosen ones, at its own speed or a chosen one."""
    if speed is None:
        seconds = FADE_SECONDS_PER_COLOUR
    elif 0 <= speed <= 1:
        seconds = SLOWEST_FADE + (FASTEST_FADE - SLOWEST_FADE) * speed
    else:
        raise ValueError("Speed is from 0 to 1")
    return fade(colours or FADE_COLOURS, seconds)


# The colours of the streamed effects that are no scene of the light's, for
# their catalogue entries (scripts/generate_home_control.py).
OWN_COLOURS: Mapping[str, tuple[RGB, ...]] = {"Fade": FADE_COLOURS}

# Only models the owner watched take the stream.
FLOWS: Mapping[str, Mapping[str, Flow]] = {
    "H612F": {"Rainbow": rainbow_flow, "Fade": fade_flow}
}


def flows_for(sku: str) -> Mapping[str, Flow]:
    """The streamed effects of a model, by effect name (may be none)."""
    return FLOWS.get(sku, {})
