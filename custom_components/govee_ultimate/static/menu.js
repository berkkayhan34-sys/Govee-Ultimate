/* SPDX-License-Identifier: GPL-3.0-or-later */
(function () {
  const HC = window.HomeControl;
  if (!HC || HC.version !== 1 || !HC.isAdmin) return;

  const domain = "govee_ultimate";
  const mainPage = "gv-home";
  const devicePage = "gv-device";
  const scenePage = "gv-scenes";
  HC.addStrings({
    gv_title: "Govee Ultimate",
    gv_device: "Light",
    gv_brightness: "Brightness",
    gv_scenes: "Scenes",
    gv_preview: "Preview moving point",
    gv_preview_confirm: "Run a three-second preview on this light?",
    gv_empty: "No supported lights found.",
    gv_empty_scenes: "This light has no scene catalogue.",
    gv_unavailable: "Unavailable",
    gv_on: "On",
    gv_off: "Off",
  });
  HC.addStrings({
    gv_title: "Govee Ultimate",
    gv_device: "Işık",
    gv_brightness: "Parlaklık",
    gv_scenes: "Sahneler",
    gv_preview: "Hareketli noktayı önizle",
    gv_preview_confirm: "Bu ışıkta üç saniyelik önizleme başlatılsın mı?",
    gv_empty: "Desteklenen ışık bulunamadı.",
    gv_empty_scenes: "Bu ışığın sahne kataloğu yok.",
    gv_unavailable: "Erişilemiyor",
    gv_on: "Açık",
    gv_off: "Kapalı",
  }, "tr");

  function isH60A6Main(id) {
    const entry = HC.registry(id);
    return entry?.platform === "govee_h60a6_local" && entry.unique_id?.endsWith("_main");
  }

  function owns(id) {
    return id.startsWith("light.") &&
      (HC.registry(id)?.platform === domain || isH60A6Main(id));
  }

  function scenes(id) {
    const effects = HC.attrs(id)?.effect_list;
    return Array.isArray(effects)
      ? effects.filter((name) => typeof name === "string" && name.startsWith("Scene: "))
      : [];
  }

  function addText(body, text) {
    const paragraph = document.createElement("p");
    paragraph.textContent = text;
    body.appendChild(paragraph);
  }

  function actionRow(name, options) {
    const row = HC.row("lights", name, options);
    row.tabIndex = 0;
    row.setAttribute("role", "button");
    row.addEventListener("keydown", (event) => {
      if (event.target === row && !event.repeat && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        options.tap();
      }
    });
    return row;
  }

  function brightnessPercent(id) {
    const brightness = HC.attrs(id)?.brightness;
    return Number.isInteger(brightness) && brightness >= 1 && brightness <= 255
      ? Math.max(1, Math.round(brightness * 100 / 255))
      : null;
  }

  function brightnessRow(id) {
    const name = HC.t("gv_brightness");
    const canAdjust = () => owns(id) && HC.isOn(id) && brightnessPercent(id) !== null;
    function get() {
      const value = brightnessPercent(id) ?? 1;
      row.setAttribute("aria-valuenow", value);
      return value;
    }
    function inert() {
      const disabled = !canAdjust();
      row.tabIndex = disabled ? -1 : 0;
      row.setAttribute("aria-disabled", String(disabled));
      return disabled;
    }
    function commit(value) {
      if (!canAdjust() || !Number.isInteger(value) || value < 1 || value > 100) return;
      row.setAttribute("aria-valuenow", value);
      HC.call("light", "turn_on", { entity_id: id, brightness_pct: value });
    }
    const row = HC.ui.sliderRow({
      icon: "bright", name, min: 1, max: 100, step: 1,
      get, fmt: (value) => value + "%", on: canAdjust, inert, commit,
    });
    row.setAttribute("role", "slider");
    row.setAttribute("aria-label", name);
    row.setAttribute("aria-valuemin", "1");
    row.setAttribute("aria-valuemax", "100");
    row.addEventListener("keydown", (event) => {
      if (!canAdjust()) return;
      const current = Number(row.getAttribute("aria-valuenow"));
      const values = {
        ArrowUp: current + 1, ArrowRight: current + 1,
        ArrowDown: current - 1, ArrowLeft: current - 1,
        Home: 1, End: 100,
      };
      if (!Object.hasOwn(values, event.key)) return;
      event.preventDefault();
      commit(Math.max(1, Math.min(100, values[event.key])));
    });
    row.refresh();
    return row;
  }

  HC.registerPage(mainPage, "gv_title", "lights", (body) => {
    const lights = Object.keys(HC.hass().states).filter(owns).sort();
    if (!lights.length) addText(body, HC.t("gv_empty"));
    for (const id of lights) {
      const name = HC.attrs(id)?.friendly_name || id;
      const state = HC.state(id);
      const stateKey = state === "on" ? "gv_on" : state === "off" ? "gv_off" : "gv_unavailable";
      body.appendChild(actionRow(name, {
        sub: () => HC.t(stateKey),
        tap: () => HC.open(devicePage + ":" + id, true),
      }));
    }
  });

  HC.registerPage(devicePage, "gv_device", "lights", (body, id) => {
    if (typeof id !== "string" || !owns(id)) {
      addText(body, HC.t("gv_empty"));
      return;
    }
    addText(body, HC.attrs(id)?.friendly_name || id);
    if (HC.ui?.sliderRow && HC.isOn(id) && brightnessPercent(id) !== null) {
      body.appendChild(brightnessRow(id));
    }
    body.appendChild(actionRow(HC.t("gv_scenes"), {
      tap: () => HC.open(scenePage + ":" + id, true),
    }));
  });

  HC.registerPage(scenePage, "gv_scenes", "lights", (body, id) => {
    if (typeof id !== "string" || !owns(id)) {
      addText(body, HC.t("gv_empty"));
      return;
    }
    const availableScenes = scenes(id);
    if (!availableScenes.length) addText(body, HC.t("gv_empty_scenes"));
    for (const effect of availableScenes) {
      body.appendChild(actionRow(effect, {
        tap: () => HC.call("light", "turn_on", { entity_id: id, effect }),
      }));
    }
    if (isH60A6Main(id) && HC.isOn(id) && HC.hass().services?.[domain]?.play_effect) {
      body.appendChild(actionRow(HC.t("gv_preview"), {
        tap: () => HC.confirm(HC.t("gv_preview_confirm"), () =>
          HC.call(domain, "play_effect", {
            entity_id: id, confirm: true, frames_per_second: 5,
            arm_delay_ms: 250, duration: 3,
          })),
      }));
    }
  });

  HC.registerSettings({
    id: domain, title: "gv_title", icon: "lights", page: mainPage,
    visible: () => HC.isAdmin,
  });
})();
