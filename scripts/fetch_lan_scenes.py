# SPDX-License-Identifier: GPL-3.0-or-later
"""Fetch Govee's scene library for the Wi-Fi lights and bundle it (catalogue/lan_scenes.json).

The library is what the Govee app lists under Scenes: each scene's name,
category, activation code and, for most, the effect data the light plays
itself. It is read once here and shipped with the integration, so playing a
scene needs no cloud: the light gets the scene's Bluetooth-format frames over
the LAN pass-through (lan_scenes.frames). Only the model number is sent.

Needs govee-ble-local (the version manifest.json pins), which checks that each
scene's data can be uploaded:

    python scripts/fetch_lan_scenes.py
"""

import base64
import json
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from govee_ble_local.scenes import Scene, scene_upload_frames

INTEGRATION = (
    Path(__file__).resolve().parents[1] / "custom_components" / "govee_ultimate"
)
TARGET = INTEGRATION / "catalogue" / "lan_scenes.json"
LIBRARY = "https://app2.govee.com/appsku/v1/light-effect-libraries?sku={sku}"
# The Wi-Fi lights whose scenes are bundled.
SKUS = ("H612F",)
# The scene versions the bundled scenes are uploaded at (lan_scenes.VERSIONS).
VERSIONS = frozenset({1, 2})
MAX_BYTES = 4 * 1024 * 1024
TIMEOUT = 20


def _fetch(sku: str) -> dict:
    request = urllib.request.Request(
        LIBRARY.format(sku=sku),
        headers={"AppVersion": "6.5.0", "User-Agent": "GoveeHome/6.5.0"},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310 - fixed https URL
        body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise SystemExit(f"{sku}: the library is larger than {MAX_BYTES} bytes")
    reply = json.loads(body)
    if reply.get("status") != 200 or not isinstance(reply.get("data"), dict):
        raise SystemExit(f"{sku}: Govee answered {reply.get('status')!r}")
    return reply["data"]


def _scenes(sku: str, data: dict) -> list[dict]:
    """The library's scenes in the app's order, checked; one entry per name."""
    out: list[dict] = []
    names: set[str] = set()
    for category in data.get("categories") or ():
        for scene in category.get("scenes") or ():
            effects = scene.get("lightEffects") or ()
            if len(effects) != 1:
                # The app picks among several by the light's firmware; none of the
                # bundled lights has such a scene, so a new one needs a look first.
                raise SystemExit(
                    f"{sku}: {scene.get('sceneName')!r} has {len(effects)} effects"
                )
            effect = effects[0]
            entry = {
                "name": scene["sceneName"],
                "category": category["categoryName"],
                "code": effect["sceneCode"],
                "param": effect.get("scenceParam") or None,
                "scene_type": effect.get("sceneType"),
                "cmd_version": effect.get("cmdVersion"),
            }
            if not isinstance(entry["name"], str) or entry["name"] in names:
                raise SystemExit(
                    f"{sku}: a missing or repeated scene name {entry['name']!r}"
                )
            if not isinstance(entry["code"], int) or not 0 <= entry["code"] <= 0xFFFF:
                raise SystemExit(
                    f"{sku}: {entry['name']!r} has the code {entry['code']!r}"
                )
            if entry["param"] is not None:
                base64.b64decode(entry["param"], validate=True)
            planned = scene_upload_frames(
                Scene(
                    name=entry["name"],
                    code=entry["code"],
                    param=entry["param"],
                    scene_type=entry["scene_type"],
                    cmd_version=entry["cmd_version"],
                ),
                None,
                VERSIONS,
            )
            if entry["param"] is not None and planned is None:
                raise SystemExit(
                    f"{sku}: {entry['name']!r} carries data the light would not take"
                )
            names.add(entry["name"])
            out.append(entry)
    if not out:
        raise SystemExit(f"{sku}: the library lists no scenes")
    return out


def main() -> int:
    bundle = {
        "source": LIBRARY.split("?", 1)[0],
        "fetched": datetime.now(UTC).date().isoformat(),
        "skus": {sku: _scenes(sku, _fetch(sku)) for sku in SKUS},
    }
    TARGET.write_text(
        json.dumps(bundle, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    for sku, scenes in bundle["skus"].items():
        print(f"{sku}: {len(scenes)} scenes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
