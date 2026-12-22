# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate the integration's checked-in configuration text."""

import argparse
import json
from pathlib import Path
from runpy import run_path

INTEGRATION = (
    Path(__file__).resolve().parents[1] / "custom_components" / "govee_ultimate"
)


def main() -> int:
    """Write the metadata or report files that need regeneration."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check

    metadata = run_path(str(INTEGRATION / "spec.py"))
    labels = run_path(str(INTEGRATION / "presets.py"))["LABELS"]
    languages = {"en": 0, "tr": 1}
    source = metadata["CONFIG_TEXT"]
    stale = []
    for language, (title, description, duplicate) in source.items():
        transport, result = metadata["DEVICE_TEXT"][language]
        cloud = metadata["CLOUD_TEXT"][language]
        lights = metadata["LIGHT_TEXT"][language]
        strings = {
            "config": {
                "step": {"user": {"title": title, "description": description}},
                "abort": {"already_configured": duplicate},
            },
            "options": {
                "step": {
                    "init": {
                        "title": cloud["title"],
                        "description": cloud["description"],
                        "data": {
                            "api_key": cloud["key"],
                            "remove_key": cloud["remove"],
                        },
                    }
                },
                "error": {
                    "invalid_key": cloud["invalid"],
                    "cloud_unavailable": cloud["unavailable"],
                },
            },
            "issues": {
                "missing_api_key": {
                    "title": cloud["missing_title"],
                    "description": cloud["missing_description"],
                },
                "invalid_api_key": {
                    "title": cloud["issue_title"],
                    "description": cloud["issue_description"],
                },
            },
            "entity": {
                "sensor": {
                    "active_transport": {"name": transport},
                    "last_command_result": {"name": result},
                },
                "light": {
                    **{key: {"name": name} for key, name in lights.items()},
                    "main": {
                        "state_attributes": {
                            "effect": {
                                "state": {
                                    key: names[languages[language]]
                                    for key, names in labels.items()
                                }
                            }
                        }
                    },
                },
            },
        }
        contents = json.dumps(strings, ensure_ascii=False, indent=2) + "\n"
        paths = [INTEGRATION / "translations" / f"{language}.json"]
        if language == "en":
            paths.append(INTEGRATION / "strings.json")
        for path in paths:
            if check:
                if not path.is_file() or path.read_text(encoding="utf-8") != contents:
                    stale.append(path.name)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(contents, encoding="utf-8", newline="\n")

    if stale:
        parser.exit(1, f"Regenerate metadata: {', '.join(stale)}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
