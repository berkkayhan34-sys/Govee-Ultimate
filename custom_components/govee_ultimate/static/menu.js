/* SPDX-License-Identifier: GPL-3.0-or-later */
(function () {
  const HC = window.HomeControl;
  if (!HC || HC.version !== 1 || !HC.isAdmin) return;

  const domain = "govee_ultimate";
  const mainPage = "gv-home";
  const scenePage = "gv-scenes";
  HC.addStrings({
    gv_title: "Govee Ultimate",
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


  HC.registerPage(mainPage, "gv_title", "lights", (body) => {
    const lights = Object.keys(HC.hass().states).filter(owns).sort();
    if (!lights.length) addText(body, HC.t("gv_empty"));
    for (const id of lights) {
      const name = HC.attrs(id)?.friendly_name || id;
      const state = HC.state(id);
      const stateKey = state === "on" ? "gv_on" : state === "off" ? "gv_off" : "gv_unavailable";
      body.appendChild(actionRow(name, {
        sub: () => HC.t(stateKey),
        tap: () => HC.open(scenePage + ":" + id, true),
      }));
    }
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
