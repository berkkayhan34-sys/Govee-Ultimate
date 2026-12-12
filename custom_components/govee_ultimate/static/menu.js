/* SPDX-License-Identifier: GPL-3.0-or-later */
(function () {
  const HC = window.HomeControl;
  if (!HC || HC.version !== 1 || !HC.isAdmin) return;

  const domain = "govee_ultimate";
  const mainPage = "gv-home";
  const devicePage = "gv-device";
  const scenePage = "gv-scenes";
  const diyPage = "gv-diy";
  const categories = new Map([
    ["Natural", "gv_natural"], ["Festival", "gv_festival"],
    ["Soothing", "gv_soothing"], ["Life", "gv_life"],
  ]);
  HC.addStrings({
    gv_title: "Govee Ultimate",
    gv_device: "Light",
    gv_brightness: "Brightness",
    gv_scenes: "Scenes",
    gv_diy: "DIY scenes",
    gv_natural: "Natural",
    gv_festival: "Festival",
    gv_soothing: "Soothing",
    gv_life: "Life",
    gv_other: "Other",
    gv_ocean: "Ocean",
    gv_categories: "Scene categories",
    gv_loading_diy: "Loading DIY scenes…",
    gv_empty_diy: "This light has no saved DIY scenes.",
    gv_diy_error: "Could not load DIY scenes. Check the Govee Platform API key in Home Assistant.",
    gv_diy_confirm: "Play this DIY scene on the selected light?",
    gv_preview: "Preview moving point",
    gv_preview_confirm: "Run a three-second preview on this light?",
    gv_empty: "No supported lights found.",
    gv_empty_scenes: "This light has no scene catalogue.",
    gv_categories_unavailable: "Scene categories are unavailable.",
    gv_unavailable: "Unavailable",
    gv_on: "On",
    gv_off: "Off",
  });
  HC.addStrings({
    gv_title: "Govee Ultimate",
    gv_device: "Işık",
    gv_brightness: "Parlaklık",
    gv_scenes: "Sahneler",
    gv_diy: "DIY sahneleri",
    gv_natural: "Doğal",
    gv_festival: "Festival",
    gv_soothing: "Yatıştırıcı",
    gv_life: "Hayat",
    gv_other: "Diğer",
    gv_ocean: "Okyanus",
    gv_categories: "Sahne kategorileri",
    gv_loading_diy: "DIY sahneleri yükleniyor…",
    gv_empty_diy: "Bu ışıkta kayıtlı DIY sahnesi yok.",
    gv_diy_error: "DIY sahneleri yüklenemedi. Home Assistant'taki Govee Platform API anahtarını kontrol et.",
    gv_diy_confirm: "DIY sahnesi seçili ışıkta oynatılsın mı?",
    gv_preview: "Hareketli noktayı önizle",
    gv_preview_confirm: "Bu ışıkta üç saniyelik önizleme başlatılsın mı?",
    gv_empty: "Desteklenen ışık bulunamadı.",
    gv_empty_scenes: "Bu ışığın sahne kataloğu yok.",
    gv_categories_unavailable: "Sahne kategorileri yüklenemedi.",
    gv_unavailable: "Erişilemiyor",
    gv_on: "Açık",
    gv_off: "Kapalı",
  }, "tr");

  HC.addStyles(`
    .gv-scene-filters { display: flex; flex-wrap: wrap; gap: .5rem; margin-block: .75rem; }
    .gv-scene-filters button {
      padding: .4rem .75rem; min-height: 44px; border-radius: .5rem;
      border: 1px solid currentColor; color: inherit; background: transparent; cursor: pointer;
    }
    .gv-scene-filters button[aria-pressed="true"] { font-weight: bold; box-shadow: inset 0 -3px currentColor; }
    .gv-scene-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 10rem), 1fr)); gap: .5rem; }
  `);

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

  function hasService(name) {
    return !!HC.hass().services?.[domain]?.[name];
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

  function sceneRow(id, effect, name) {
    return actionRow(name, {
      tap: () => {
        if (owns(id) && scenes(id).includes(effect)) {
          HC.call("light", "turn_on", { entity_id: id, effect });
        }
      },
    });
  }

  function renderCategories(body, id, effects, entries) {
    if (!Array.isArray(entries) || entries.length === 0) return;
    const metadata = new Map(entries.filter((item) =>
      typeof item?.effect === "string" && typeof item.name === "string" &&
      typeof item.category === "string" && item.category.length > 0
    ).map((item) => [item.effect, item]));
    const groups = new Map();
    for (const effect of effects) {
      const item = metadata.get(effect);
      const category = item?.category ?? "";
      const name = effect === "Scene: Ocean" ? HC.t("gv_ocean") : item?.name ?? effect.slice(7);
      if (!groups.has(category)) groups.set(category, []);
      groups.get(category).push([effect, name]);
    }
    const keys = [...new Set([...categories.keys(), ...groups.keys()])].filter((key) => groups.has(key));
    const filters = document.createElement("div");
    filters.className = "gv-scene-filters";
    filters.setAttribute("role", "group");
    filters.setAttribute("aria-label", HC.t("gv_categories"));
    const grid = document.createElement("div");
    grid.className = "gv-scene-grid";
    const buttons = new Map();
    function select(key) {
      for (const [category, button] of buttons) {
        button.setAttribute("aria-pressed", String(category === key));
      }
      grid.replaceChildren(...groups.get(key).map(([effect, name]) => sceneRow(id, effect, name)));
    }
    for (const key of keys) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = categories.has(key) ? HC.t(categories.get(key)) : key || HC.t("gv_other");
      button.addEventListener("click", () => select(key));
      buttons.set(key, button);
      filters.appendChild(button);
    }
    select(keys[0]);
    body.replaceChildren(filters, grid);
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
    if (hasService("list_diy_scenes") && hasService("play_diy_scene")) {
      body.appendChild(actionRow(HC.t("gv_diy"), {
        tap: () => HC.open(diyPage + ":" + id, true),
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
    if (availableScenes.length && isH60A6Main(id) && hasService("list_local_scenes")) {
      const library = document.createElement("div");
      for (const effect of availableScenes) library.appendChild(sceneRow(id, effect, effect));
      body.appendChild(library);
      HC.serviceResponse(domain, "list_local_scenes", { entity_id: id }).then((result) => {
        if (library.isConnected) renderCategories(library, id, availableScenes, result?.scenes);
      }).catch(() => {
        if (library.isConnected) addText(library, HC.t("gv_categories_unavailable"));
      });
    } else {
      for (const effect of availableScenes) body.appendChild(sceneRow(id, effect, effect));
    }
    if (isH60A6Main(id) && HC.isOn(id) && hasService("play_effect")) {
      body.appendChild(actionRow(HC.t("gv_preview"), {
        tap: () => HC.confirm(HC.t("gv_preview_confirm"), () =>
          HC.call(domain, "play_effect", {
            entity_id: id, confirm: true, frames_per_second: 5,
            arm_delay_ms: 250, duration: 3,
          })),
      }));
    }
  });

  HC.registerPage(diyPage, "gv_diy", "lights", (body, id) => {
    if (typeof id !== "string" || !owns(id) || !hasService("list_diy_scenes")) {
      addText(body, HC.t("gv_empty"));
      return;
    }
    const results = document.createElement("div");
    results.setAttribute("aria-live", "polite");
    addText(results, HC.t("gv_loading_diy"));
    body.appendChild(results);
    HC.serviceResponse(domain, "list_diy_scenes", { entity_id: id }).then((response) => {
      if (!results.isConnected) return;
      if (!Array.isArray(response?.scenes)) throw new Error("Invalid DIY scene list");
      results.replaceChildren();
      const names = new Set(response.scenes.filter((name) =>
        typeof name === "string" && name.length >= 1 && name.length <= 256
      ));
      if (!names.size) addText(results, HC.t("gv_empty_diy"));
      for (const scene of names) {
        results.appendChild(actionRow(scene, {
          tap: () => HC.confirm(HC.t("gv_diy_confirm"), () => {
            if (owns(id) && hasService("play_diy_scene")) {
              HC.call(domain, "play_diy_scene", { entity_id: id, scene, confirm: true });
            }
          }),
        }));
      }
    }).catch(() => {
      if (!results.isConnected) return;
      results.replaceChildren();
      addText(results, HC.t("gv_diy_error"));
    });
  });

  HC.registerSettings({
    id: domain, title: "gv_title", icon: "lights", page: mainPage,
    visible: () => HC.isAdmin,
  });
})();
