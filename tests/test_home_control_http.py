# SPDX-License-Identifier: GPL-3.0-or-later
"""Check Home Control can load the current script through a reverse proxy."""

import json
from pathlib import Path
from unittest.mock import Mock

from custom_components.govee_ultimate import MenuView, async_setup


async def test_menu_declaration_uses_uncached_script_route(hass):
    http = Mock()
    hass.http = http
    assert await async_setup(hass, {})
    http.register_view.assert_called_once_with(MenuView)

    root = Path(__file__).resolve().parents[1] / "custom_components" / "govee_ultimate"
    menu = json.loads((root / "home_control.json").read_text(encoding="utf-8"))["menu"]
    assert menu["url"] == MenuView.url
    assert "/govee_ultimate_static/menu.js" in MenuView.extra_urls
    response = await MenuView().get(Mock())
    assert response.headers["Cache-Control"] == "no-store"
    assert response.content_type == "application/javascript"
