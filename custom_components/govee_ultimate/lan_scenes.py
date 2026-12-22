# SPDX-License-Identifier: GPL-3.0-or-later
"""Govee's own scenes for Wi-Fi lights, played by the light itself.

The scene list and each scene's effect data come from Govee's scene library,
bundled by scripts/fetch_lan_scenes.py (catalogue/lan_scenes.json), so nothing
here reaches the cloud. A scene goes to the light as the Bluetooth frames the
Govee app would write, the effect data (0xA3 upload) and then the activation
(33 05 04 <code>), carried over Wi-Fi by the LAN pass-through (ptReal). The
light animates the scene itself, as smoothly as its firmware draws it.

The lights' scene versions are not readable over LAN; VERSIONS are those of the
bundled scene types (1 rgb, 2 rgbic). Uploads of type 2 were seen to play on an
H612F (firmware 1.06.24); type 1 is two scenes of that light and was not watched.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from govee_ble_local.scenes import Scene, scene_upload_frames
from govee_ble_local.wire import build

BUNDLE = Path(__file__).with_name("catalogue") / "lan_scenes.json"
VERSIONS = frozenset({1, 2})

# The scenes offered for a model, where not all of the bundle is: the H612F's
# that the owner watched on the strip on 2026-12-18. The other 67 drop frames on
# it (checked with the strip's Gradient switch on and off), so they are never
# offered (the owner, 2026-12-18: "don't ever use" them).
OFFERED = {
    "H612F": frozenset(
        {
            "Sunrise",
            "Sunset",
            "Rainbow",
            "Candlelight",
            "Romantic",
            "Movie",
            "Energetic",
            "Twinkle",
            "Breathe",
            "Halloween",
            "Sweet",
        }
    ),
}


@dataclass(frozen=True, slots=True)
class LanScene:
    """One bundled scene of a Wi-Fi light."""

    name: str
    category: str
    code: int
    param: str | None
    scene_type: int | None
    cmd_version: int | None

    def frames(self) -> tuple[bytes, ...]:
        """The Bluetooth frames that play this scene: its upload, if it has one, then its activation."""
        scene = Scene(
            name=self.name,
            code=self.code,
            param=self.param,
            scene_type=self.scene_type,
            cmd_version=self.cmd_version,
        )
        upload = scene_upload_frames(scene, None, VERSIONS) or []
        return (*upload, build.scene_activate(self.code))


def load_lan_scenes() -> dict[str, dict[str, LanScene]]:
    """{sku: {name: scene}} in the Govee app's order (reads a file: call it in an executor)."""
    bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))
    return {
        sku: {
            entry["name"]: LanScene(
                name=entry["name"],
                category=entry["category"],
                code=entry["code"],
                param=entry["param"],
                scene_type=entry["scene_type"],
                cmd_version=entry["cmd_version"],
            )
            for entry in entries
        }
        for sku, entries in bundle["skus"].items()
    }


def offered(scenes: dict[str, dict[str, LanScene]]) -> dict[str, dict[str, LanScene]]:
    """The bundled scenes without the ones a model is not offered (OFFERED), in the same order."""
    return {
        sku: {
            name: scene
            for name, scene in by_name.items()
            if sku not in OFFERED or name in OFFERED[sku]
        }
        for sku, by_name in scenes.items()
    }
