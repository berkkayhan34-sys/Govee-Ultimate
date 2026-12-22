<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Notices

Govee Ultimate is an unofficial integration. It is not affiliated with or
endorsed by Govee. Govee and the names of its scenes belong to their owners.

The integration's code and icon are original. It uses or includes the following
third-party material:

- **govee-ble-local 1.10.0**, MIT License,
  <https://github.com/Brady-Woods/govee-ble-local>. Home Assistant installs it as
  a separate package. Govee Ultimate uses it for the H60A6's Bluetooth
  connection and scene data.
- **Govee scene data.** `catalogue/lan_scenes.json` holds scene names,
  categories and effect data from Govee's public scene library, fetched by
  `scripts/fetch_lan_scenes.py`. The names, colours and pictures in
  `home_control.json` are generated from it and from the scenes bundled with
  govee-ble-local.

Record any other copied or adapted material here, with its original copyright
and license, before it enters the repository.
