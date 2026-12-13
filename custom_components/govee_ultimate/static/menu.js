/* SPDX-License-Identifier: GPL-3.0-or-later */
(function () {
  const HC = window.HomeControl;
  if (!HC || HC.version !== 1 || !HC.isAdmin) return;

  const domain = "govee_ultimate";
  const mainPage = "gv-home";
  const devicePage = "gv-device";
  const scenePage = "gv-scenes";
  const sceneDetailPage = "gv-scene-detail";
  const diyPage = "gv-diy";
  const segmentPage = "gv-segments";
  const ringDesignPage = "gv-ring-design";
  const effectPage = "gv-effects";
  const musicPage = "gv-music";
  const cloudControlsPage = "gv-cloud-controls";
  const favoriteCategory = Symbol("favorites");
  const categories = new Map([
    ["Natural", "gv_natural"], ["Festival", "gv_festival"],
    ["Soothing", "gv_soothing"], ["Life", "gv_life"],
  ]);
  HC.addStrings({
    gv_title: "Govee Ultimate",
    gv_device: "Light",
    gv_brightness: "Brightness",
    gv_scenes: "Scenes",
    gv_scene_detail: "Scene details",
    gv_favorites: "Favorites",
    gv_all_scenes: "All scenes",
    gv_no_favorites: "No favorite scenes on this light.",
    gv_favorite_scene: "Favorite this scene",
    gv_favorite_save_failed: "Could not save this favorite in your browser.",
    gv_play_native: "Play scene",
    gv_factory_scene: "Play the original Govee preset",
    gv_factory_confirm: "Apply Govee’s original preset to this light?",
    gv_rainbow: "Rainbow",
    gv_diy: "DIY scenes",
    gv_segments: "Ring segments",
    gv_segment: "Segment",
    gv_segment_help: "Select ring segments and apply one color. The light must be on in static RGB mode.",
    gv_color: "Color",
    gv_apply_color: "Apply color",
    gv_segment_brightness: "Segment brightness (%)",
    gv_apply_segment_brightness: "Apply segment brightness",
    gv_segment_brightness_confirm: "Change the brightness of the selected ring segments?",
    gv_segment_confirm: "Apply this color to the selected segments?",
    gv_center: "Center",
    gv_apply_center: "Apply center color",
    gv_center_confirm: "Apply this color to the center of the selected light?",
    gv_read_segments: "Read current colors",
    gv_reading_segments: "Reading colors over Bluetooth…",
    gv_segment_read_failed: "Could not read colors. Check Bluetooth and switch the light to static RGB.",
    gv_segment_update_failed: "Could not confirm the color change.",
    gv_ring_design: "Ring design",
    gv_ring_new: "New draft",
    gv_ring_off: "You can edit the draft with the light off. Turn on the light in static RGB mode to read or apply colors.",
    gv_ring_paint_mode: "Paint by touch",
    gv_ring_select_mode: "Select segments",
    gv_ring_paint: "Paint selection",
    gv_ring_gradient: "Fill gradient",
    gv_ring_copy: "Copy selected color",
    gv_ring_mirror: "Mirror ring",
    gv_ring_apply: "Apply design",
    gv_ring_apply_confirm: "Apply this ring design to the selected light?",
    gv_ring_apply_failed: "Could not confirm the design. Read the current ring before applying again.",
    gv_ring_applied: "Ring design confirmed.",
    gv_ring_save: "Save design on Home Assistant",
    gv_ring_save_confirm: "Replace this light’s saved ring design?",
    gv_ring_saved: "Ring design saved.",
    gv_ring_save_failed: "The design could not be saved.",
    gv_ring_load: "Load saved design",
    gv_ring_no_saved: "This light has no saved ring design.",
    gv_ring_load_failed: "The saved design could not be loaded.",
    gv_effects: "Effects",
    gv_effect_rate: "Frames per second",
    gv_effect_duration: "Duration (seconds)",
    gv_direction: "Segment order",
    gv_forward: "Ascending",
    gv_reverse: "Descending",
    gv_first_color: "First color",
    gv_second_color: "Second color",
    gv_save_preset: "Save on this browser",
    gv_preset_saved: "Preview settings saved.",
    gv_preset_save_failed: "Preview settings could not be saved.",
    gv_preview_custom_confirm: "Preview the moving point on the selected light?",
    gv_music: "Music",
    gv_cloud_controls: "Govee cloud controls",
    gv_cloud_controls_error: "Could not load this light’s Govee controls.",
    gv_cloud_controls_empty: "Govee does not advertise additional controls for this light.",
    gv_cloud_controls_confirm: "Send this change to the light through Govee?",
    gv_main_light: "Main light",
    gv_background_light: "Background light",
    gv_gradient: "Gradient",
    gv_music_mode: "Mode",
    gv_sensitivity: "Sensitivity",
    gv_auto_color: "Color mode",
    gv_auto: "Automatic",
    gv_manual: "Manual",
    gv_load_music: "Loading music modes…",
    gv_no_music: "This light has no supported music controls.",
    gv_play_music: "Start music mode",
    gv_music_confirm: "Start this music mode on the selected light?",
    gv_music_error: "Could not load music modes. Check the light and Govee Platform API settings.",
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
    gv_stop_preview: "Stop preview",
    gv_stop_confirm: "Stop the preview on this light?",
    gv_stop_done: "Preview stopped.",
    gv_stop_restored: "Preview stopped and original colors restored.",
    gv_stop_idle: "There is no preview running on this light.",
    gv_stop_failed: "The original ring could not be confirmed.",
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
    gv_scene_detail: "Sahne ayrıntıları",
    gv_favorites: "Favoriler",
    gv_all_scenes: "Tüm sahneler",
    gv_no_favorites: "Bu ışığa henüz favori sahne eklenmedi.",
    gv_favorite_scene: "Bu sahneyi favori olarak işaretle",
    gv_favorite_save_failed: "Favori bu tarayıcıya kaydedilemedi.",
    gv_play_native: "Sahneyi oynat",
    gv_factory_scene: "Govee’nin orijinal sahnesini oynat",
    gv_factory_confirm: "Govee’nin orijinal sahnesi bu ışığa uygulansın mı?",
    gv_rainbow: "Gökkuşağı",
    gv_diy: "DIY sahneleri",
    gv_segments: "Halka segmentleri",
    gv_segment: "Segment",
    gv_segment_help: "Halkadan segment seçip tek renk uygula. Işık açık ve sabit RGB modunda olmalı.",
    gv_color: "Renk",
    gv_apply_color: "Rengi uygula",
    gv_segment_brightness: "Segment parlaklığı (%)",
    gv_apply_segment_brightness: "Segment parlaklığını uygula",
    gv_segment_brightness_confirm: "Seçili halka segmentlerinin parlaklığı değişsin mi?",
    gv_segment_confirm: "Bu renk seçilen segmentlere uygulansın mı?",
    gv_center: "Merkez",
    gv_apply_center: "Merkez rengini uygula",
    gv_center_confirm: "Bu renk seçilen ışığın merkezine uygulansın mı?",
    gv_read_segments: "Mevcut renkleri oku",
    gv_reading_segments: "Renkler Bluetooth üzerinden okunuyor…",
    gv_segment_read_failed: "Renkler okunamadı. Bluetooth’u kontrol et ve ışığı sabit RGB moduna al.",
    gv_segment_update_failed: "Renk değişikliği doğrulanamadı.",
    gv_ring_design: "Halka tasarımı",
    gv_ring_new: "Yeni taslak",
    gv_ring_off: "Işık kapalıyken taslağı düzenleyebilirsin. Renkleri okumak veya uygulamak için ışığı sabit RGB modunda aç.",
    gv_ring_paint_mode: "Dokunarak boya",
    gv_ring_select_mode: "Segment seç",
    gv_ring_paint: "Seçimi boya",
    gv_ring_gradient: "Gradyan doldur",
    gv_ring_copy: "Seçili rengi kopyala",
    gv_ring_mirror: "Halkayı aynala",
    gv_ring_apply: "Tasarımı uygula",
    gv_ring_apply_confirm: "Bu halka tasarımı seçili ışığa uygulansın mı?",
    gv_ring_apply_failed: "Tasarım doğrulanamadı. Tekrar uygulamadan önce halkanın mevcut renklerini oku.",
    gv_ring_applied: "Halka tasarımı doğrulandı.",
    gv_ring_save: "Tasarımı Home Assistant’a kaydet",
    gv_ring_save_confirm: "Bu ışığın kayıtlı halka tasarımı değiştirilsin mi?",
    gv_ring_saved: "Halka tasarımı kaydedildi.",
    gv_ring_save_failed: "Tasarım kaydedilemedi.",
    gv_ring_load: "Kayıtlı tasarımı yükle",
    gv_ring_no_saved: "Bu ışığın kayıtlı halka tasarımı yok.",
    gv_ring_load_failed: "Kayıtlı tasarım yüklenemedi.",
    gv_effects: "Efektler",
    gv_effect_rate: "Saniyedeki kare",
    gv_effect_duration: "Süre (saniye)",
    gv_direction: "Segment sırası",
    gv_forward: "Artan",
    gv_reverse: "Azalan",
    gv_first_color: "İlk renk",
    gv_second_color: "İkinci renk",
    gv_save_preset: "Bu tarayıcıya kaydet",
    gv_preset_saved: "Önizleme ayarları kaydedildi.",
    gv_preset_save_failed: "Önizleme ayarları kaydedilemedi.",
    gv_preview_custom_confirm: "Hareketli nokta seçili ışıkta önizlensin mi?",
    gv_music: "Müzik",
    gv_cloud_controls: "Govee bulut kontrolleri",
    gv_cloud_controls_error: "Bu ışığın Govee kontrolleri yüklenemedi.",
    gv_cloud_controls_empty: "Govee bu ışık için ek kontrol bildirmiyor.",
    gv_cloud_controls_confirm: "Bu değişiklik Govee üzerinden ışığa gönderilsin mi?",
    gv_main_light: "Ana ışık",
    gv_background_light: "Arka ışık",
    gv_gradient: "Renk geçişi",
    gv_music_mode: "Mod",
    gv_sensitivity: "Hassasiyet",
    gv_auto_color: "Renk modu",
    gv_auto: "Otomatik",
    gv_manual: "Elle",
    gv_load_music: "Müzik modları yükleniyor…",
    gv_no_music: "Bu ışık için desteklenen müzik kontrolü bulunamadı.",
    gv_play_music: "Müzik modunu başlat",
    gv_music_confirm: "Bu müzik modu seçili ışıkta başlatılsın mı?",
    gv_music_error: "Müzik modları yüklenemedi. Işığı ve Govee Platform API ayarlarını kontrol et.",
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
    gv_stop_preview: "Önizlemeyi durdur",
    gv_stop_confirm: "Seçili ışığın önizlemesi durdurulsun mu?",
    gv_stop_done: "Önizleme durdu.",
    gv_stop_restored: "Önizleme durdu ve önceki renkler geri yüklendi.",
    gv_stop_idle: "Bu ışıkta çalışan önizleme yok.",
    gv_stop_failed: "Halkanın önceki renkleri doğrulanamadı.",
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
    .gv-scene-item { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: .25rem; }
    .gv-scene-item > button { min-width: 2.75rem; }
    .gv-scene-heading { display: flex; align-items: center; justify-content: space-between; gap: .75rem; }
    .gv-scene-heading > button { width: 2.75rem; min-height: 2.75rem; }
    .gv-ring { position: relative; width: min(100%, 19rem); aspect-ratio: 1; margin: .5rem auto 1rem; }
    .gv-ring button {
      position: absolute; transform: translate(-50%, -50%);
      width: min(2.5rem, 15%); aspect-ratio: 1; padding: 0; border-radius: 50%;
      background: transparent; color: inherit; border: 1px solid currentColor; cursor: pointer;
    }
    .gv-ring button[aria-pressed="true"] { border-width: 3px; font-weight: bold; }
    .gv-ring button[data-color] { box-shadow: inset 0 -.35rem var(--gv-color); }
    .gv-ring .gv-center { width: min(6rem, 34%); aspect-ratio: 1; top: 50%; left: 50%; }
    .gv-ring-canvas {
      position: relative; isolation: isolate; width: min(100%, 25rem);
      margin: .75rem auto 1.25rem; aspect-ratio: 1;
    }
    .gv-ring-canvas::before {
      content: ""; position: absolute; inset: 0; border-radius: 50%;
      background: radial-gradient(circle, #30343b 0 22%, #202328 23% 48%, #15171b 49%);
      pointer-events: none;
    }
    .gv-ring-canvas > .gv-sector {
      position: absolute; inset: 0; padding: 0; border: 0;
      background: var(--gv-color, #373b44); color: white;
      font: 600 .8rem/1 system-ui, sans-serif; cursor: pointer; touch-action: manipulation;
    }
    .gv-sector span {
      position: absolute; left: var(--gv-label-x); top: var(--gv-label-y);
      transform: translate(-50%, -50%); padding: .25rem .4rem;
      border-radius: .35rem; background: #17191ee8; opacity: 0; pointer-events: none;
    }
    .gv-ring-canvas > .gv-sector[aria-pressed="true"],
    .gv-ring-canvas > .gv-sector:focus-visible { background: color-mix(in srgb, var(--gv-color, #373b44), white 32%); }
    .gv-sector[aria-pressed="true"] span, .gv-sector:focus-visible span { opacity: 1; }
    .gv-ring-canvas > .gv-sector:disabled { cursor: default; }
    .gv-ring-hub {
      position: absolute; inset: 39%; border-radius: 50%; pointer-events: none;
      background: var(--gv-center-color, #464b55);
      box-shadow: 0 0 0 .35rem #17191e, 0 0 0 .45rem #424751;
    }
    .gv-ring-tools .gv-submit { min-height: 44px; }
    .gv-ring-tools .gv-ring-mode[aria-pressed="true"] {
      background: #28374c; color: #f2f6ff; border-color: #6b9bd8;
    }
    .gv-control { display: flex; align-items: center; flex-wrap: wrap; gap: .75rem; margin-block: .75rem; }
    .gv-control input, .gv-control select, .gv-submit {
      min-height: 2.5rem; background: transparent; color: inherit; border: 1px solid currentColor;
      border-radius: .5rem; padding: .25rem .5rem; font: inherit;
    }
    .gv-control input[type="number"] { width: 6rem; }
    .gv-control select option { color: CanvasText; background: Canvas; }
    .gv-submit:not(:disabled) { cursor: pointer; }
    .gv-submit:disabled { opacity: .6; }
  `);

  function isH60A6Main(id) {
    const entry = HC.hass()?.entities?.[id];
    return entry?.platform === "govee_h60a6_local" && entry.unique_id?.endsWith("_main");
  }

  function owns(id) {
    const entry = HC.hass()?.entities?.[id];
    const lanMain = entry?.platform === "govee_lights" && typeof entry.unique_id === "string" &&
      !/_segment_\d+$/.test(entry.unique_id);
    return id.startsWith("light.") &&
      (entry?.platform === domain || isH60A6Main(id) || lanMain);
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
    return paragraph;
  }

  function hasService(name) {
    return !!HC.hass().services?.[domain]?.[name];
  }

  function addControl(body, key, control) {
    const label = document.createElement("label");
    label.className = "gv-control";
    label.textContent = HC.t(key);
    label.appendChild(control);
    body.appendChild(label);
  }

  function controlButton(key, onClick) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "gv-submit";
    button.textContent = HC.t(key);
    button.addEventListener("click", onClick);
    return button;
  }

  function selectInput(body, key, options) {
    const select = document.createElement("select");
    for (const [value, name] of options) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = name;
      select.appendChild(option);
    }
    select.value = options[0][0];
    addControl(body, key, select);
    return select;
  }

  function colorInput(body, key = "gv_color", value = "#ffffff") {
    const input = document.createElement("input");
    input.type = "color";
    input.value = value;
    addControl(body, key, input);
    return input;
  }

  function colorValue(input) {
    return /^#[\da-f]{6}$/i.test(input.value) ? parseInt(input.value.slice(1), 16) : null;
  }

  function rgbChannels(value) {
    return [value >> 16, (value >> 8) & 255, value & 255];
  }

  function rgbHex(rgb) {
    return Array.isArray(rgb) && rgb.length === 3 &&
      rgb.every((value) => Number.isInteger(value) && value >= 0 && value <= 255)
      ? "#" + rgb.map((value) => value.toString(16).padStart(2, "0")).join("") : null;
  }

  function placeRingPiece(button, index) {
    const angle = (index - 1) * Math.PI / 6 - Math.PI / 2;
    button.style.left = (50 + 40 * Math.cos(angle)) + "%";
    button.style.top = (50 + 40 * Math.sin(angle)) + "%";
  }

  function placeRingSector(button, index) {
    const angle = (index * 30 - 90) * Math.PI / 180;
    const halfSweep = 13.8 * Math.PI / 180;
    const point = (radius, theta) =>
      [50 + radius * Math.cos(theta), 50 + radius * Math.sin(theta)];
    // Two short arcs define the visible shape and its pointer hit area.
    const edge = (radius, from, to) => Array.from({ length: 7 }, (_, step) =>
      point(radius, angle + from + (to - from) * step / 6)
    );
    const points = [...edge(49, -halfSweep, halfSweep), ...edge(32, halfSweep, -halfSweep)];
    button.style.clipPath = "polygon(" + points.map(([x, y]) => x + "% " + y + "%").join(",") + ")";
    const [x, y] = point(40.5, angle);
    button.style.setProperty("--gv-label-x", x + "%");
    button.style.setProperty("--gv-label-y", y + "%");
  }

  function numberInput(body, key, min, max, value) {
    const input = document.createElement("input");
    input.type = "number";
    input.min = min;
    input.max = max;
    input.step = 1;
    input.value = value;
    input.required = true;
    addControl(body, key, input);
    return input;
  }

  function preview(id, rate, duration, message, appearance = {}) {
    HC.confirm(HC.t(message), () => {
      if (isH60A6Main(id) && HC.isOn(id) && hasService("play_effect")) {
        HC.call(domain, "play_effect", {
          entity_id: id, confirm: true, frames_per_second: rate,
          arm_delay_ms: 250, duration, ...appearance,
        });
      }
    });
  }

  function actionRow(name, options) {
    const row = HC.row("lights", name, options);
    row.tabIndex = 0;
    row.setAttribute("role", "button");
    row.addEventListener("keydown", (event) => {
      if (event.target === row && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        // Home Control also synthesizes a click for button-role rows.
        event.stopPropagation();
        if (!event.repeat) options.tap();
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

  function playNativeScene(id, effect) {
    if (owns(id) && scenes(id).includes(effect)) {
      HC.call("light", "turn_on", { entity_id: id, effect });
    }
  }

  function sceneLabel(effect, fallback) {
    if (effect === "Scene: Ocean") return HC.t("gv_ocean");
    if (effect === "Scene: Rainbow") return HC.t("gv_rainbow");
    return fallback;
  }

  function favoriteKey(id) {
    return "gv-scene-favorites-v1:" + id;
  }

  function favoritesAvailable() {
    return typeof HC.ui?.deviceGet === "function" && typeof HC.ui?.deviceSet === "function";
  }

  function favorites(id) {
    const stored = HC.ui.deviceGet(favoriteKey(id), []);
    const allowed = new Set(scenes(id));
    return new Set(Array.isArray(stored) ? stored.filter((effect) => allowed.has(effect)) : []);
  }

  function favoriteButton(id, effect) {
    const key = favoriteKey(id);
    function paint(selected) {
      button.textContent = selected ? "★" : "☆";
      button.setAttribute("aria-pressed", String(selected));
    }
    const button = controlButton("gv_favorite_scene", () => {
      if (!owns(id) || !scenes(id).includes(effect)) return;
      const next = favorites(id);
      if (next.has(effect)) next.delete(effect);
      else next.add(effect);
      HC.ui.deviceSet(key, [...next]);
      const saved = favorites(id).has(effect);
      paint(saved);
      if (saved !== next.has(effect)) HC.toast(HC.t("gv_favorite_save_failed"));
    });
    button.setAttribute("aria-label", HC.t("gv_favorite_scene"));
    paint(favorites(id).has(effect));
    return button;
  }

  function sceneRow(id, effect, name) {
    const item = document.createElement("div");
    item.className = "gv-scene-item";
    item.appendChild(actionRow(name, { tap: () => playNativeScene(id, effect) }));
    const details = controlButton("…", () => {
      if (owns(id) && scenes(id).includes(effect)) {
        HC.open(sceneDetailPage + ":" + id + "~" + encodeURIComponent(effect), true);
      }
    });
    details.setAttribute("aria-label", HC.t("gv_scene_detail") + " · " + name);
    item.appendChild(details);
    return item;
  }

  function renderCategories(body, id, effects, entries = []) {
    const metadata = new Map((Array.isArray(entries) ? entries : []).filter((item) =>
      typeof item?.effect === "string" && typeof item.name === "string" &&
      typeof item.category === "string" && item.category.length > 0
    ).map((item) => [item.effect, item]));
    const groups = new Map();
    for (const effect of effects) {
      const item = metadata.get(effect);
      const category = item?.category ?? "";
      const name = sceneLabel(effect, item?.name ?? effect.slice(7));
      if (!groups.has(category)) groups.set(category, []);
      groups.get(category).push([effect, name]);
    }
    const keys = [...new Set([...categories.keys(), ...groups.keys()])].filter((key) => groups.has(key));
    const canFavorite = favoritesAvailable();
    if (canFavorite) keys.push(favoriteCategory);
    const filters = document.createElement("div");
    filters.className = "gv-scene-filters";
    filters.setAttribute("role", "group");
    filters.setAttribute("aria-label", HC.t("gv_categories"));
    const grid = document.createElement("div");
    grid.className = "gv-scene-grid";
    const buttons = new Map();
    function select(key) {
      body.dataset.gvFavoritesSelected = String(key === favoriteCategory);
      for (const [category, button] of buttons) {
        button.setAttribute("aria-pressed", String(category === key));
      }
      let rows = groups.get(key);
      if (key === favoriteCategory) {
        const starred = favorites(id);
        rows = [...groups.values()].flat().filter(([effect]) => starred.has(effect));
      }
      grid.replaceChildren(...rows.map(([effect, name]) => sceneRow(id, effect, name)));
      if (!rows.length) addText(grid, HC.t("gv_no_favorites"));
    }
    for (const key of keys) {
      const button = document.createElement("button");
      button.type = "button";
      if (key === favoriteCategory) button.textContent = HC.t("gv_favorites");
      else if (categories.has(key)) button.textContent = HC.t(categories.get(key));
      else button.textContent = key || HC.t(metadata.size ? "gv_other" : "gv_all_scenes");
      button.addEventListener("click", () => select(key));
      buttons.set(key, button);
      filters.appendChild(button);
    }
    select(canFavorite && body.dataset.gvFavoritesSelected === "true" ? favoriteCategory : keys[0]);
    body.replaceChildren(filters, grid);
  }

  HC.registerPage(mainPage, "gv_title", "lights", (body) => {
    const lights = Object.keys(HC.hass()?.states ?? {}).filter(owns).sort();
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
    if (hasService("cloud_capabilities") && hasService("play_cloud_music")) {
      body.appendChild(actionRow(HC.t("gv_music"), {
        tap: () => HC.open(musicPage + ":" + id, true),
      }));
    }
    if (hasService("cloud_capabilities") &&
        (hasService("set_cloud_segments") || hasService("set_cloud_toggle"))) {
      body.appendChild(actionRow(HC.t("gv_cloud_controls"), {
        tap: () => HC.open(cloudControlsPage + ":" + id, true),
      }));
    }
    if (canDesignRing(id)) {
      body.appendChild(actionRow(HC.t("gv_ring_design"), {
        tap: () => HC.open(ringDesignPage + ":" + id, true),
      }));
    }
    if (isH60A6Main(id) && HC.isOn(id)) {
      for (const [service, page, title] of [
        ["set_segments", segmentPage, "gv_segments"], ["play_effect", effectPage, "gv_effects"],
      ]) {
        if (hasService(service)) {
          body.appendChild(actionRow(HC.t(title), {
            tap: () => HC.open(page + ":" + id, true),
          }));
        }
      }
    }
  });

  HC.registerPage(scenePage, "gv_scenes", "lights", (body, id) => {
    if (typeof id !== "string" || !owns(id)) {
      addText(body, HC.t("gv_empty"));
      return;
    }
    const availableScenes = scenes(id);
    if (!availableScenes.length) {
      addText(body, HC.t("gv_empty_scenes"));
      return;
    }
    if (isH60A6Main(id) && hasService("list_local_scenes")) {
      const library = document.createElement("div");
      renderCategories(library, id, availableScenes);
      body.appendChild(library);
      HC.serviceResponse(domain, "list_local_scenes", { entity_id: id }).then((result) => {
        if (library.isConnected) renderCategories(library, id, availableScenes, result?.scenes);
      }).catch(() => {
        if (library.isConnected) addText(library, HC.t("gv_categories_unavailable"));
      });
    } else {
      renderCategories(body, id, availableScenes);
    }
  });

  HC.registerPage(sceneDetailPage, "gv_scene_detail", "lights", (body, key) => {
    const separator = typeof key === "string" ? key.indexOf("~") : -1;
    const id = separator > 0 ? key.slice(0, separator) : "";
    if (!id || !owns(id)) {
      addText(body, HC.t("gv_empty_scenes"));
      return;
    }
    let effect;
    try {
      effect = decodeURIComponent(key.slice(separator + 1));
    } catch {
      addText(body, HC.t("gv_empty_scenes"));
      return;
    }
    if (!scenes(id).includes(effect)) {
      addText(body, HC.t("gv_empty_scenes"));
      return;
    }
    const name = effect.slice(7);
    const heading = document.createElement("div");
    heading.className = "gv-scene-heading";
    addText(heading, sceneLabel(effect, name));
    if (favoritesAvailable()) heading.appendChild(favoriteButton(id, effect));
    body.appendChild(heading);
    body.appendChild(actionRow(HC.t("gv_play_native"), {
      tap: () => playNativeScene(id, effect),
    }));
    if (hasService("play_factory_scene")) {
      body.appendChild(actionRow(HC.t("gv_factory_scene"), {
        tap: () => HC.confirm(HC.t("gv_factory_confirm"), () => {
          if (owns(id) && scenes(id).includes(effect) && hasService("play_factory_scene")) {
            HC.call(domain, "play_factory_scene", { entity_id: id, scene: name, confirm: true });
          }
        }),
      }));
    }
  });

  HC.registerPage(segmentPage, "gv_segments", "lights", (body, id) => {
    const available = () => typeof id === "string" && isH60A6Main(id) &&
      HC.isOn(id) && hasService("set_segments");
    if (!available()) {
      addText(body, HC.t("gv_unavailable"));
      return;
    }
    addText(body, HC.t("gv_segment_help"));
    const ring = document.createElement("div");
    ring.className = "gv-ring";
    ring.setAttribute("role", "group");
    ring.setAttribute("aria-label", HC.t("gv_segments"));
    const selected = new Set();
    const pieces = [];
    const supportsRead = hasService("get_segment_state");
    let snapshot = null;
    let busy = false;
    let centerSelected = false;
    let center;
    let color;
    let status;
    let refreshButton;
    let applyBrightness;

    function updateButtons() {
      apply.disabled = busy || !available() || (supportsRead && !snapshot) ||
        (centerSelected ? !snapshot?.center : !selected.size);
      if (refreshButton) refreshButton.disabled = busy || !available();
      if (applyBrightness) {
        applyBrightness.disabled = busy || !available() || !snapshot || centerSelected || !selected.size;
      }
    }

    function swatch(button, hex, label) {
      button.setAttribute("aria-label", label);
      if (hex) {
        button.setAttribute("data-color", hex);
        button.style.setProperty("--gv-color", hex);
      } else {
        button.removeAttribute("data-color");
        button.style.removeProperty("--gv-color");
      }
    }

    async function readColors() {
      snapshot = null;
      updateButtons();
      status.textContent = HC.t("gv_reading_segments");
      try {
        const response = await HC.serviceResponse(domain, "get_segment_state", { entity_id: id });
        if (!ring.isConnected || !available()) return;
        if (!Array.isArray(response?.ring) || response.ring.length !== pieces.length ||
            !response.ring.every((part) => rgbHex(part?.rgb) &&
              Number.isInteger(part.brightness) && part.brightness >= 0 && part.brightness <= 100)) {
          throw new Error("Invalid segment status");
        }
        snapshot = response;
        pieces.forEach((button, index) => {
          const part = snapshot.ring[index];
          const hex = rgbHex(part.rgb);
          swatch(button, hex, HC.t("gv_segment") + " " + (index + 1) + ", " + hex + ", " + part.brightness + "%");
        });
        const centerHex = rgbHex(snapshot.center?.rgb);
        center.hidden = !centerHex || !hasService("set_segment_color");
        if (center.hidden) {
          centerSelected = false;
          center.setAttribute("aria-pressed", "false");
          apply.textContent = HC.t("gv_apply_color");
        } else {
          const centerStatus = HC.t(snapshot.center.on ? "gv_on" : "gv_off");
          swatch(center, centerHex, HC.t("gv_center") + ", " + centerStatus + ", " + centerHex);
        }
        status.textContent = "";
      } catch {
        if (!ring.isConnected) return;
        pieces.forEach((button, index) => swatch(button, null, HC.t("gv_segment") + " " + (index + 1)));
        center.hidden = true;
        status.textContent = HC.t("gv_segment_read_failed");
      }
    }

    async function refreshColors() {
      if (busy || !available()) return;
      busy = true;
      try {
        await readColors();
      } finally {
        busy = false;
        updateButtons();
      }
    }

    const apply = controlButton("gv_apply_color", () => {
      const value = colorValue(color);
      if (!available() || apply.disabled || value === null) return;
      const useCenter = centerSelected;
      const service = useCenter ? "set_segment_color" : "set_segments";
      const target = useCenter
        ? { segment: "center" }
        : { segments: [...selected].sort((a, b) => a - b) };
      const data = { entity_id: id, ...target, rgb_color: rgbChannels(value), confirm: true };
      HC.confirm(HC.t(useCenter ? "gv_center_confirm" : "gv_segment_confirm"), async () => {
        if (!ring.isConnected || !available() || busy || !hasService(service)) return;
        if (!supportsRead) {
          HC.call(domain, service, data);
          return;
        }
        busy = true;
        updateButtons();
        let failed = false;
        try {
          const pending = HC.callRaw(domain, service, data);
          if (!pending) throw new Error("Service is unavailable");
          await pending;
        } catch {
          failed = true;
        } finally {
          try {
            if (ring.isConnected) {
              await readColors();
              if (failed) status.textContent = HC.t("gv_segment_update_failed");
            }
          } finally {
            busy = false;
            updateButtons();
          }
        }
      });
    });
    apply.disabled = true;
    for (let index = 1; index <= 12; index += 1) {
      const piece = controlButton(String(index), () => {
        if (centerSelected) {
          centerSelected = false;
          center.setAttribute("aria-pressed", "false");
          apply.textContent = HC.t("gv_apply_color");
        }
        if (selected.has(index)) selected.delete(index);
        else selected.add(index);
        piece.setAttribute("aria-pressed", String(selected.has(index)));
        updateButtons();
      });
      placeRingPiece(piece, index);
      piece.setAttribute("aria-label", HC.t("gv_segment") + " " + index);
      piece.setAttribute("aria-pressed", "false");
      ring.appendChild(piece);
      pieces.push(piece);
    }
    body.appendChild(ring);
    color = colorInput(body);
    body.appendChild(apply);
    if (supportsRead) {
      center = controlButton("gv_center", () => {
        centerSelected = !centerSelected;
        if (centerSelected) {
          selected.clear();
          for (const piece of pieces) piece.setAttribute("aria-pressed", "false");
        }
        center.setAttribute("aria-pressed", String(centerSelected));
        apply.textContent = HC.t(centerSelected ? "gv_apply_center" : "gv_apply_color");
        updateButtons();
      });
      center.classList.add("gv-center");
      center.hidden = true;
      center.setAttribute("aria-pressed", "false");
      ring.appendChild(center);
      refreshButton = controlButton("gv_read_segments", refreshColors);
      body.appendChild(refreshButton);
      status = addText(body, "");
      status.setAttribute("role", "status");
      if (hasService("set_segment_brightness")) {
        const brightness = numberInput(body, "gv_segment_brightness", 1, 100, 50);
        applyBrightness = controlButton("gv_apply_segment_brightness", () => {
          if (applyBrightness.disabled || !brightness.reportValidity()) return;
          const data = {
            entity_id: id, segments: [...selected].sort((a, b) => a - b),
            brightness_pct: Number(brightness.value), confirm: true,
          };
          HC.confirm(HC.t("gv_segment_brightness_confirm"), async () => {
            if (!ring.isConnected || applyBrightness.disabled || !available()) return;
            busy = true;
            updateButtons();
            try {
              await HC.serviceResponse(domain, "set_segment_brightness", data);
              await readColors();
            } catch {
              snapshot = null;
              status.textContent = HC.t("gv_segment_update_failed");
            } finally {
              busy = false;
              updateButtons();
            }
          });
        });
        body.appendChild(applyBrightness);
      }
      void refreshColors();
    }
  });

  function canDesignRing(id) {
    return typeof id === "string" && isH60A6Main(id) &&
      hasService("get_segment_state") && hasService("apply_ring_design");
  }

  HC.registerPage(ringDesignPage, "gv_ring_design", "lights", (body, id) => {
    const available = () => canDesignRing(id) && HC.isOn(id);
    if (!canDesignRing(id)) {
      addText(body, HC.t("gv_unavailable"));
      return;
    }
    const instructions = addText(body, HC.t("gv_ring_off"));
    instructions.hidden = HC.isOn(id);
    const ring = document.createElement("div");
    ring.className = "gv-ring-canvas";
    ring.setAttribute("role", "group");
    ring.setAttribute("aria-label", HC.t("gv_segments"));
    const selected = new Set();
    const pieces = [];
    let baseline = null;
    let draft = null;
    let busy = false;
    let selecting = false;
    for (let index = 0; index < 12; index += 1) {
      const button = controlButton("", () => {
        if (busy) return;
        if (selecting) {
          if (selected.has(index)) selected.delete(index);
          else selected.add(index);
        } else {
          const color = colorValue(first);
          if (color === null) return;
          draft ??= emptyDraft(0);
          draft[index] = rgbChannels(color);
        }
        update();
      });
      button.className = "gv-sector";
      const number = document.createElement("span");
      number.textContent = String(index + 1);
      number.setAttribute("aria-hidden", "true");
      button.appendChild(number);
      placeRingSector(button, index);
      ring.appendChild(button);
      pieces.push(button);
    }
    const center = document.createElement("div");
    center.className = "gv-ring-hub";
    center.setAttribute("aria-hidden", "true");
    ring.appendChild(center);
    body.appendChild(ring);
    const first = colorInput(body, "gv_first_color", "#ffffff");
    const last = colorInput(body, "gv_second_color", "#0080ff");
    const status = addText(body, "");
    status.setAttribute("role", "status");
    const toolbar = document.createElement("div");
    toolbar.className = "gv-control gv-ring-tools";
    body.appendChild(toolbar);
    const paintMode = controlButton("gv_ring_paint_mode", () => {
      selecting = false;
      selected.clear();
      update();
    });
    const selectionMode = controlButton("gv_ring_select_mode", () => {
      selecting = true;
      update();
    });
    paintMode.classList.add("gv-ring-mode");
    selectionMode.classList.add("gv-ring-mode");
    toolbar.append(paintMode, selectionMode);
    const newDraft = controlButton("gv_ring_new", () => {
      const color = colorValue(first);
      if (draft !== null || color === null) return;
      draft = emptyDraft(color);
      update();
    });
    const paint = controlButton("gv_ring_paint", () => fill(false));
    const gradient = controlButton("gv_ring_gradient", () => fill(true));
    const copy = controlButton("gv_ring_copy", () => {
      if (selected.size === 1 && draft) first.value = rgbHex(draft[[...selected][0]]);
    });
    const mirror = controlButton("gv_ring_mirror", () => {
      if (!draft) return;
      draft = draft.map((_, index) => draft[(draft.length - index) % draft.length]);
      update();
    });
    const refresh = controlButton("gv_read_segments", refreshRing);
    const apply = controlButton("gv_ring_apply", () => {
      if (apply.disabled) return;
      HC.confirm(HC.t("gv_ring_apply_confirm"), () => {
        if (apply.disabled || !ring.isConnected || !available()) return;
        const colors = draft.slice();
        const previous = baseline;
        void run(async () => {
          const response = await HC.serviceResponse(domain, "apply_ring_design", {
            entity_id: id, baseline: previous, colors, confirm: true,
          });
          if (!Number.isInteger(response?.updated_segments)) throw new Error("Invalid ring response");
          baseline = colors;
          status.textContent = HC.t("gv_ring_applied");
        }, "gv_ring_apply_failed", () => { baseline = null; });
      });
    });
    toolbar.append(paint, gradient, copy, mirror, refresh, apply, newDraft);

    let save;
    let load;
    if (hasService("save_ring_design") && hasService("load_ring_design")) {
      save = controlButton("gv_ring_save", () => {
        if (save.disabled) return;
        HC.confirm(HC.t("gv_ring_save_confirm"), () => {
          if (save.disabled || !ring.isConnected || !owns(id)) return;
          const colors = draft.slice();
          void run(async () => {
            const response = await HC.serviceResponse(domain, "save_ring_design", {
              entity_id: id, colors, confirm: true,
            });
            if (response?.saved !== true) throw new Error("Invalid ring save response");
            status.textContent = HC.t("gv_ring_saved");
          }, "gv_ring_save_failed");
        });
      });
      load = controlButton("gv_ring_load", () => {
        if (load.disabled) return;
        void run(async () => {
          const response = await HC.serviceResponse(domain, "load_ring_design", { entity_id: id });
          if (response?.colors === null) {
            status.textContent = HC.t("gv_ring_no_saved");
            return;
          }
          if (!validColors(response?.colors)) throw new Error("Invalid saved design");
          draft = response.colors;
        }, "gv_ring_load_failed");
      });
      toolbar.append(save, load);
    }

    function emptyDraft(color) {
      return Array.from({ length: pieces.length }, () => rgbChannels(color));
    }

    function validColors(colors) {
      return Array.isArray(colors) && colors.length === pieces.length && colors.every(rgbHex);
    }

    function fill(gradientFill) {
      const start = colorValue(first);
      const end = gradientFill ? colorValue(last) : start;
      if (!draft || start === null || end === null) return;
      const from = rgbChannels(start);
      const to = rgbChannels(end);
      const indexes = [...selected].sort((a, b) => a - b);
      indexes.forEach((index, position) => {
        const fraction = position / Math.max(1, indexes.length - 1);
        draft[index] = from.map((channel, c) => Math.round(channel + fraction * (to[c] - channel)));
      });
      update();
    }

    function update() {
      const editing = !busy && draft !== null;
      newDraft.disabled = busy || draft !== null;
      paintMode.disabled = selectionMode.disabled = busy;
      paintMode.setAttribute("aria-pressed", String(!selecting));
      selectionMode.setAttribute("aria-pressed", String(selecting));
      paint.disabled = !editing || selected.size === 0;
      gradient.disabled = !editing || selected.size < 2;
      copy.disabled = !editing || selected.size !== 1;
      mirror.disabled = !editing;
      refresh.disabled = busy || !canDesignRing(id);
      apply.disabled = !editing || !available() || !baseline ||
        draft.every((rgb, index) => rgbHex(rgb) === rgbHex(baseline[index]));
      instructions.hidden = HC.isOn(id);
      if (save) save.disabled = !editing;
      if (load) load.disabled = busy;
      pieces.forEach((piece, index) => {
        const hex = rgbHex(draft?.[index]);
        const label = HC.t("gv_segment") + " " + (index + 1);
        piece.disabled = busy || (selecting && !draft);
        if (selecting) piece.setAttribute("aria-pressed", String(selected.has(index)));
        else piece.removeAttribute("aria-pressed");
        piece.setAttribute("aria-label", hex ? label + ", " + hex : label);
        if (hex) {
          piece.setAttribute("data-color", hex);
          piece.style.setProperty("--gv-color", hex);
        }
      });
    }

    async function run(work, failed, onError = () => {}) {
      if (busy) return;
      busy = true;
      status.textContent = "";
      update();
      try {
        await work();
      } catch {
        onError();
        status.textContent = HC.t(failed);
      } finally {
        busy = false;
        if (ring.isConnected) update();
      }
    }

    function refreshRing() {
      if (!canDesignRing(id)) return;
      void run(async () => {
        const response = await HC.serviceResponse(domain, "get_segment_state", { entity_id: id });
        const colors = Array.isArray(response?.ring) ? response.ring.map((segment) => segment?.rgb) : null;
        if (!validColors(colors)) throw new Error("Invalid ring status");
        baseline = colors;
        const centerColor = rgbHex(response.center?.rgb);
        if (centerColor) center.style.setProperty("--gv-center-color", centerColor);
        else center.style.removeProperty("--gv-center-color");
        if (draft === null) draft = colors.slice();
      }, "gv_segment_read_failed", () => { baseline = null; });
    }

    update();
    if (available()) refreshRing();
  });

  HC.registerPage(effectPage, "gv_effects", "lights", (body, id) => {
    if (typeof id !== "string" || !isH60A6Main(id) || !HC.isOn(id) || !hasService("play_effect")) {
      addText(body, HC.t("gv_unavailable"));
      return;
    }
    const key = "gv-effect-v1:" + id;
    const saved = HC.ui?.deviceGet?.(key, null);
    const rate = numberInput(body, "gv_effect_rate", 1, 5,
      Number.isInteger(saved?.rate) && saved.rate >= 1 && saved.rate <= 5 ? saved.rate : 5);
    const duration = numberInput(body, "gv_effect_duration", 1, 15,
      Number.isInteger(saved?.duration) && saved.duration >= 1 && saved.duration <= 15 ? saved.duration : 3);
    const orders = [[1, HC.t("gv_forward")], [0, HC.t("gv_reverse")]];
    const direction = selectInput(body, "gv_direction", orders);
    if (saved?.clockwise === false) direction.value = 0;
    const first = colorInput(body, "gv_first_color",
      typeof saved?.first === "string" && /^#[\da-f]{6}$/i.test(saved.first) ? saved.first : "#400000");
    const second = colorInput(body, "gv_second_color",
      typeof saved?.second === "string" && /^#[\da-f]{6}$/i.test(saved.second) ? saved.second : "#002040");
    function read() {
      if (!rate.reportValidity() || !duration.reportValidity() ||
          colorValue(first) === null || colorValue(second) === null) return null;
      return { rate: Number(rate.value), duration: Number(duration.value),
        clockwise: Number(direction.value) === 1, first: first.value, second: second.value };
    }
    body.appendChild(controlButton("gv_preview", () => {
      const draft = read();
      if (!draft) return;
      preview(id, draft.rate, draft.duration, "gv_preview_custom_confirm", {
        clockwise: draft.clockwise,
        palette: [colorValue(first), colorValue(second)].map(rgbChannels),
      });
    }));
    if (hasService("stop_effect")) {
      body.appendChild(controlButton("gv_stop_preview", () => {
        HC.confirm(HC.t("gv_stop_confirm"), async () => {
          if (!isH60A6Main(id) || !hasService("stop_effect")) return;
          try {
            const result = await HC.serviceResponse(domain, "stop_effect", {
              entity_id: id, confirm: true,
            });
            const key = result.stopped
              ? (result.ring_restored ? "gv_stop_restored" : "gv_stop_done") : "gv_stop_idle";
            HC.toast(HC.t(key));
          } catch {
            HC.toast(HC.t("gv_stop_failed"));
          }
        });
      }));
    }
    if (HC.ui?.deviceSet && HC.ui?.deviceGet) {
      body.appendChild(controlButton("gv_save_preset", () => {
        const draft = read();
        if (!draft) return;
        HC.ui.deviceSet(key, draft);
        const stored = HC.ui.deviceGet(key, null);
        const matched = stored && Object.keys(draft).every((field) => stored[field] === draft[field]);
        HC.toast(HC.t(matched ? "gv_preset_saved" : "gv_preset_save_failed"));
      }));
    }
  });

  function renderMusicControls(body, id, response) {
    const controls = response?.music_controls;
    const minimum = controls?.sensitivity?.min;
    const maximum = controls?.sensitivity?.max;
    const modes = Array.isArray(response?.music_modes) ? response.music_modes.filter((mode) =>
      Number.isInteger(mode?.id) && mode.id >= 0 && mode.id <= 255 && typeof mode.name === "string"
    ) : [];
    if (!modes.length || !Number.isInteger(minimum) || !Number.isInteger(maximum) ||
        minimum < 0 || maximum > 100 || minimum > maximum) {
      addText(body, HC.t("gv_no_music"));
      return;
    }
    const mode = selectInput(body, "gv_music_mode", modes.map(({ id, name }) => [id, name]));
    const sensitivity = numberInput(body, "gv_sensitivity", minimum, maximum, Math.round((minimum + maximum) / 2));
    const colors = Array.isArray(controls.auto_color)
      ? controls.auto_color.filter((value) => value === 0 || value === 1) : [];
    const auto = colors.length ? selectInput(body, "gv_auto_color", colors.map((value) =>
      [value, HC.t(value ? "gv_auto" : "gv_manual")]
    )) : null;
    const color = controls.rgb === true ? colorInput(body) : null;
    body.appendChild(controlButton("gv_play_music", () => {
      const selected = Number(mode.value);
      if (!modes.some((item) => item.id === selected) || !sensitivity.reportValidity()) return;
      const data = { entity_id: id, mode: selected, sensitivity: Number(sensitivity.value), confirm: true };
      if (auto) data.auto_color = Number(auto.value) === 1;
      if (color) {
        data.rgb = colorValue(color);
        if (data.rgb === null) return;
      }
      HC.confirm(HC.t("gv_music_confirm"), () => {
        if (owns(id) && hasService("play_cloud_music")) HC.call(domain, "play_cloud_music", data);
      });
    }));
  }

  HC.registerPage(musicPage, "gv_music", "lights", (body, id) => {
    if (typeof id !== "string" || !owns(id) || !hasService("cloud_capabilities") || !hasService("play_cloud_music")) {
      addText(body, HC.t("gv_unavailable"));
      return;
    }
    const results = document.createElement("div");
    results.setAttribute("aria-live", "polite");
    addText(results, HC.t("gv_load_music"));
    body.appendChild(results);
    HC.serviceResponse(domain, "cloud_capabilities", { entity_id: id }).then((response) => {
      if (!results.isConnected) return;
      results.replaceChildren();
      renderMusicControls(results, id, response);
    }).catch(() => {
      if (!results.isConnected) return;
      results.replaceChildren();
      addText(results, HC.t("gv_music_error"));
    });
  });

  HC.registerPage(cloudControlsPage, "gv_cloud_controls", "lights", (body, id) => {
    if (typeof id !== "string" || !owns(id) || !hasService("cloud_capabilities")) {
      addText(body, HC.t("gv_unavailable"));
      return;
    }
    const results = document.createElement("div");
    results.setAttribute("aria-live", "polite");
    body.appendChild(results);

    function send(service, data) {
      HC.confirm(HC.t("gv_cloud_controls_confirm"), () => {
        if (results.isConnected && owns(id) && hasService(service) &&
            (service !== "set_cloud_segments" || HC.isOn(id))) {
          HC.call(domain, service, { entity_id: id, ...data, confirm: true });
        }
      });
    }

    function renderSegments(control, advertised) {
      const { segments, min_selected: min, max_selected: max,
        min_value: low, max_value: high } = advertised ?? {};
      if (!Array.isArray(segments) || segments.length > 256 ||
          !segments.every(index => Number.isInteger(index) && index >= 0 && index < 256) ||
          ![min, max, low, high].every(Number.isInteger) ||
          min < 1 || min > max || max > segments.length || low < 0 || low > high ||
          (control === "rgb" ? low !== 0 || high !== 16777215 : high > 100)) return;
      const group = document.createElement("section");
      const label = control === "rgb" ? "gv_color" : "gv_brightness";
      const heading = document.createElement("h3");
      heading.textContent = HC.t(label);
      group.appendChild(heading);
      const selected = new Set();
      const picks = document.createElement("div");
      picks.className = "gv-control gv-ring-tools";
      group.appendChild(picks);
      for (const index of new Set(segments)) {
        const button = controlButton("", () => {
          if (selected.has(index)) selected.delete(index);
          else if (selected.size < max) selected.add(index);
          button.setAttribute("aria-pressed", String(selected.has(index)));
          apply.disabled = selected.size < min || !HC.isOn(id);
        });
        button.textContent = String(index + 1);
        button.setAttribute("aria-label", HC.t("gv_segment") + " " + (index + 1));
        button.setAttribute("aria-pressed", "false");
        picks.appendChild(button);
      }
      const input = control === "rgb" ? colorInput(group, label) :
        numberInput(group, label, low, high, high);
      const apply = controlButton(control === "rgb" ? "gv_apply_color" : "gv_apply_segment_brightness", () => {
        if (apply.disabled || !input.reportValidity()) return;
        const value = control === "rgb" ? colorValue(input) : Number(input.value);
        if (value === null) return;
        send("set_cloud_segments", { control, segments: [...selected].sort((a, b) => a - b), value });
      });
      apply.disabled = true;
      group.appendChild(apply);
      results.appendChild(group);
    }

    HC.serviceResponse(domain, "cloud_capabilities", { entity_id: id }).then((response) => {
      if (!results.isConnected) return;
      if (hasService("set_cloud_toggle") && Array.isArray(response?.light_toggles)) {
        for (const [toggle, key] of Object.entries({
          mainLightToggle: "gv_main_light", backgroundLightToggle: "gv_background_light",
          gradientToggle: "gv_gradient",
        })) {
          if (!response.light_toggles.includes(toggle)) continue;
          const group = document.createElement("section");
          addText(group, HC.t(key));
          group.append(
            controlButton("gv_on", () => send("set_cloud_toggle", { toggle, enabled: true })),
            controlButton("gv_off", () => send("set_cloud_toggle", { toggle, enabled: false })),
          );
          results.appendChild(group);
        }
      }
      if (hasService("set_cloud_segments")) {
        for (const control of ["rgb", "brightness"]) {
          renderSegments(control, response?.segment_controls?.[control]);
        }
      }
      if (!results.children.length) addText(results, HC.t("gv_cloud_controls_empty"));
    }).catch(() => {
      if (!results.isConnected) return;
      results.replaceChildren();
      addText(results, HC.t("gv_cloud_controls_error"));
    });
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
