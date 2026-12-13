// SPDX-License-Identifier: GPL-3.0-or-later
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const script = readFileSync(
  path.join(__dirname, "../../custom_components/govee_ultimate/static/menu.js"), "utf8"
);
const mainId = "light.ceiling";
const states = {
  [mainId]: { friendly_name: "Ceiling", brightness: 125, effect_list: ["Scene: Ocean", "Ocean Wave"] },
  "light.ring": { friendly_name: "Ring", effect_list: [] },
  "light.other": { friendly_name: "Other", effect_list: [] },
};
const registry = {
  [mainId]: { platform: "govee_h60a6_local", unique_id: "fixture_main" },
  "light.ring": { platform: "govee_h60a6_local", unique_id: "fixture_ring" },
  "light.other": { platform: "other", unique_id: "other" },
};

function element() {
  return {
    children: [], isConnected: true, dataset: {},
    style: { setProperty(key, value) { this[key] = value; }, removeProperty(key) { delete this[key]; } },
    classList: { add() {} },
    appendChild(item) { this.children.push(item); },
    append(...items) { this.children.push(...items); },
    replaceChildren(...items) { this.children = items; },
    setAttribute(key, value) { this[key] = value; },
    removeAttribute(key) { delete this[key]; },
    addEventListener(type, listener) { this[type] = listener; },
    reportValidity() { return Number.isInteger(Number(this.value)) &&
      String(this.value) !== "" && Number(this.value) >= this.min && Number(this.value) <= this.max; },
  };
}

function load({ version = 1, isAdmin = true, isOn = true, catalogue, diy, segments, segmentState, music, cloudControls, factory = false, ringDesign = false, stopEffect = false, segmentBrightness = false } = {}) {
  const pages = {};
  const calls = [];
  const opened = [];
  const secondId = "light.second";
  const fixtureStates = {
    ...states, [secondId]: { friendly_name: "Second", brightness: 180, effect_list: ["Scene: Ocean"] },
  };
  const services = { play_effect: {} };
  let preset = null;
  if (factory) services.play_factory_scene = {};
  if (stopEffect) services.stop_effect = {};
  const requests = [];
  const preferences = new Map();
  const messages = [];
  if (catalogue) {
    services.list_local_scenes = {};
    fixtureStates[mainId] = {
      ...states[mainId], effect_list: ["Scene: Ocean", "Scene: Halloween", "Scene: Fallback"],
    };
  }
  if (diy) {
    services.list_diy_scenes = {};
    services.play_diy_scene = {};
  }
  const fixtureRegistry = { ...registry, [secondId]: { platform: "govee_ultimate" } };
  if (segments) services.set_segments = {};
  if (segmentBrightness) services.set_segment_brightness = {};
  if (segmentState) {
    services.get_segment_state = {};
    services.set_segment_color = {};
  }
  if (ringDesign) {
    services.apply_ring_design = {};
    services.save_ring_design = {};
    services.load_ring_design = {};
  }
  if (music) {
    services.cloud_capabilities = {};
    services.play_cloud_music = {};
    fixtureRegistry[secondId] = { platform: "govee_lights", unique_id: "test-lan-light" };
  }
  if (cloudControls) {
    services.cloud_capabilities = {};
    services.set_cloud_segments = {};
    services.set_cloud_toggle = {};
  }
  const on = new Map([[mainId, isOn]]);
  const HC = {
    version, isAdmin,
    hass: () => ({ states: fixtureStates, entities: fixtureRegistry, services: { govee_ultimate: services } }),
    attrs: (id) => fixtureStates[id],
    registry() { throw new Error("Home Control 0.49.1 binds this to an unrelated function"); },
    state: (id) => (on.get(id) ?? true) ? "on" : "off",
    isOn: (id) => on.get(id) ?? true,
    t: (key) => key,
    addStrings() {},
    addStyles() {},
    toast: (message) => messages.push(message),
    registerSettings() {},
    registerPage(key, title, icon, build) { pages[key] = build; },
    row(icon, name, options) {
      return {
        name, options,
        setAttribute(key, value) { this[key] = value; },
        addEventListener(type, listener) { this[type] = listener; },
      };
    },
    open: (key) => opened.push(key),
    ui: {
      deviceGet: (key, fallback) => preferences.get(key) ?? fallback,
      deviceSet: (key, value) => preferences.set(key, value),
      sliderRow(options) {
        const row = HC.row(options.icon, options.name, options);
        row.refresh = () => { options.inert(); options.get(); };
        row.getAttribute = (key) => row[key];
        return row;
      },
    },
    confirm: (_, doCall) => doCall(),
    async serviceResponse(domain, action, data) {
      requests.push([domain, action, data.entity_id]);
      if (action === "get_segment_state") return segmentState;
      if (action === "load_ring_design") return { colors: preset };
      if (action === "save_ring_design") {
        preset = JSON.parse(JSON.stringify(data.colors));
        return { saved: true };
      }
      if (action === "apply_ring_design") {
        calls.push([domain, action, JSON.parse(JSON.stringify(data))]);
        return { updated_segments: 3 };
      }
      if (action === "stop_effect") {
        calls.push([domain, action, JSON.parse(JSON.stringify(data))]);
        return { stopped: true, ring_restored: true };
      }
      if (action === "set_segment_brightness") {
        calls.push([domain, action, JSON.parse(JSON.stringify(data))]);
        return { updated_segments: 1 };
      }
      if (action === "cloud_capabilities") return cloudControls ?? music;
      return { scenes: action === "list_local_scenes" ? catalogue : diy };
    },
    call: (domain, action, data) => calls.push([domain, action, JSON.parse(JSON.stringify(data))]),
    async callRaw(domain, action, data) { HC.call(domain, action, data); },
  };
  vm.runInNewContext(script, {
    window: { HomeControl: HC },
    document: { createElement: element },
  });
  return { pages, calls, opened, on, requests, messages };
}

test("cloud controls preserve advertised segment IDs and disable writes after power off", async () => {
  const { pages, calls, on } = load({ cloudControls: {
    light_toggles: ["gradientToggle", "unrecognizedToggle"],
    segment_controls: {
      brightness: {
        segments: [0, 4, 10], min_selected: 1, max_selected: 2, min_value: 0, max_value: 100,
      },
    },
  } });
  const [results] = render(pages["gv-cloud-controls"], mainId);
  await Promise.resolve();
  const [gradient, brightness] = results.children;
  assert.equal(results.children.length, 2);
  const [, choices, inputRow, apply] = brightness.children;
  assert.deepEqual(choices.children.map(button => button.textContent), ["1", "5", "11"]);
  choices.children[0].click();
  choices.children[2].click();
  inputRow.children[0].value = 50;
  assert.equal(apply.disabled, false);
  apply.click();
  on.set(mainId, false);
  apply.click();
  gradient.children[1].click();
  assert.deepEqual(calls, [
    ["govee_ultimate", "set_cloud_segments", {
      entity_id: mainId, control: "brightness", segments: [0, 10], value: 50, confirm: true,
    }],
    ["govee_ultimate", "set_cloud_toggle", {
      entity_id: mainId, toggle: "gradientToggle", enabled: true, confirm: true,
    }],
  ]);
});

function render(page, id) {
  const body = element();
  page(body, id);
  return body.children;
}

test("registers only for v1 administrators", () => {
  assert.deepEqual(Object.keys(load({ version: 2 }).pages), []);
  assert.deepEqual(Object.keys(load({ isAdmin: false }).pages), []);
});

test("main page lists the H60A6 fixture once and supports keyboard navigation", () => {
  const { pages, opened } = load();
  const rows = render(pages["gv-home"]);
  assert.deepEqual(rows.map(({ name }) => name), ["Ceiling", "Second"]);
  assert.equal(rows[0].name, "Ceiling");
  assert.equal(rows[0].role, "button");
  let stopped = 0;
  const activation = { target: rows[0], key: "Enter", preventDefault() {},
    stopPropagation() { stopped += 1; } };
  rows[0].keydown(activation);
  rows[0].keydown({ ...activation, repeat: true });
  assert.equal(stopped, 2);
  assert.deepEqual(opened, ["gv-device:" + mainId]);
});

test("brightness commits and keyboard changes only address the selected light", () => {
  const { pages, calls, opened } = load();
  const [, slider, scenes] = render(pages["gv-device"], mainId);
  assert.equal(slider.role, "slider");
  assert.equal(slider.options.get(), 49);
  assert.equal(slider.options.live, undefined);
  slider.options.commit(64);
  slider.keydown({ key: "ArrowRight", preventDefault() {} });
  scenes.options.tap();
  assert.deepEqual(opened, ["gv-scenes:" + mainId]);
  assert.deepEqual(calls, [
    ["light", "turn_on", { entity_id: mainId, brightness_pct: 64 }],
    ["light", "turn_on", { entity_id: mainId, brightness_pct: 65 }],
  ]);
});

test("the brightness slider cannot wake a light that goes off after opening", () => {
  const { pages, calls, on } = load();
  const [, slider] = render(pages["gv-device"], mainId);
  slider.options.commit(0);
  slider.options.commit(101);
  on.set(mainId, false);
  slider.refresh();
  assert.equal(slider["aria-disabled"], "true");
  assert.equal(slider.tabIndex, -1);
  slider.options.commit(50);
  assert.equal(render(pages["gv-device"], mainId).length, 2);
  assert.equal(render(pages["gv-device"], "light.other")[0].textContent, "gv_empty");
  assert.deepEqual(calls, []);
});

test("native scene menus keep the software preview out of the scene path", () => {
  const { pages, calls, opened } = load({ factory: true });
  const [, grid] = render(pages["gv-scenes"], mainId);
  const [item] = grid.children;
  assert.equal(item.children[0].name, "gv_ocean");
  item.children[0].options.tap();
  item.children[1].click();
  const key = mainId + "~Scene%3A%20Ocean";
  assert.deepEqual(opened, ["gv-scene-detail:" + key]);
  const detail = render(pages["gv-scene-detail"], key);
  assert.deepEqual(detail.slice(1).map(({ name }) => name), ["gv_play_native", "gv_factory_scene"]);
  detail[2].options.tap();
  assert.deepEqual(calls, [
    ["light", "turn_on", { entity_id: mainId, effect: "Scene: Ocean" }],
    ["govee_ultimate", "play_factory_scene", { entity_id: mainId, scene: "Ocean", confirm: true }],
  ]);
  assert.equal(render(pages["gv-scene-detail"], mainId + "~%ZZ")[0].textContent, "gv_empty_scenes");
  assert.equal(render(pages["gv-scene-detail"], mainId + "~Scene%3A%20Unknown")[0].textContent, "gv_empty_scenes");
});

test("off and foreign lights cannot receive the preview", () => {
  const { pages, calls } = load({ isOn: false });
  assert.equal(render(pages["gv-effects"], mainId)[0].textContent, "gv_unavailable");
  assert.equal(render(pages["gv-scenes"], "light.other")[0].textContent, "gv_empty");
  assert.deepEqual(calls, []);
});

test("category filters use advertised scene keys and leave unknown scenes reachable", async () => {
  const { pages, calls, requests } = load({ catalogue: [
    { effect: "Scene: Halloween", name: "Halloween", category: "Festival" },
    { effect: "Scene: Ocean", name: "Ocean", category: "Natural" },
    { effect: "Scene: Missing", name: "Missing", category: "Life" },
  ] });
  const [library] = render(pages["gv-scenes"], mainId);
  await Promise.resolve();
  const [filters, grid] = library.children;
  assert.deepEqual(filters.children.map((button) => button.textContent), ["gv_natural", "gv_festival", "gv_other", "gv_favorites"]);
  assert.equal(grid.children[0].children[0].name, "gv_ocean");
  const [natural, festival, other] = filters.children;
  assert.equal(natural["aria-pressed"], "true");
  festival.click();
  assert.equal(natural["aria-pressed"], "false");
  assert.equal(festival["aria-pressed"], "true");
  grid.children[0].children[0].options.tap();
  other.click();
  assert.equal(grid.children[0].children[0].name, "Fallback");
  assert.deepEqual(requests, [["govee_ultimate", "list_local_scenes", mainId]]);
  assert.deepEqual(calls, [["light", "turn_on", { entity_id: mainId, effect: "Scene: Halloween" }]]);
});

test("favorites persist by selected fixture and never call a light service", () => {
  const { pages, calls } = load();
  const path = "~Scene%3A%20Ocean";
  const [heading] = render(pages["gv-scene-detail"], mainId + path);
  const star = heading.children[1];
  assert.equal(star["aria-pressed"], "false");
  star.click();
  assert.equal(star["aria-pressed"], "true");
  assert.equal(render(pages["gv-scene-detail"], mainId + path)[0].children[1]["aria-pressed"], "true");

  const [filters, grid] = render(pages["gv-scenes"], mainId);
  filters.children.find((tab) => tab.textContent === "gv_favorites").click();
  assert.deepEqual(grid.children.map((row) => row.children[0].name), ["gv_ocean"]);
  const [otherFilters, otherGrid] = render(pages["gv-scenes"], "light.second");
  otherFilters.children.find((tab) => tab.textContent === "gv_favorites").click();
  assert.equal(otherGrid.children[0].textContent, "gv_no_favorites");

  star.click();
  assert.equal(star["aria-pressed"], "false");
  filters.children.find((tab) => tab.textContent === "gv_favorites").click();
  assert.equal(grid.children[0].textContent, "gv_no_favorites");
  assert.deepEqual(calls, []);
});

test("an arriving scene catalogue keeps the chosen favorites filter", async () => {
  const { pages } = load({
    catalogue: [{ effect: "Scene: Ocean", name: "Ocean", category: "Natural" }],
  });
  const [library] = render(pages["gv-scenes"], mainId);
  library.children[0].children.find((tab) => tab.textContent === "gv_favorites").click();
  await Promise.resolve();
  const [filters, grid] = library.children;
  const selected = filters.children.filter((tab) => tab["aria-pressed"] === "true");
  assert.deepEqual(selected.map((tab) => tab.textContent), ["gv_favorites"]);
  assert.equal(grid.children[0].textContent, "gv_no_favorites");
});

test("saved DIY scene names are loaded and played explicitly on the selected device", async () => {
  const { pages, calls, requests } = load({ diy: ["GTA VI", "GTA VI", null] });
  const [results] = render(pages["gv-diy"], mainId);
  await Promise.resolve();
  assert.deepEqual(results.children.map(({ name }) => name), ["GTA VI"]);
  results.children[0].options.tap();
  assert.deepEqual(requests, [["govee_ultimate", "list_diy_scenes", mainId]]);
  assert.deepEqual(calls, [["govee_ultimate", "play_diy_scene", {
    entity_id: mainId, scene: "GTA VI", confirm: true,
  }]]);
});

test("the ring editor applies one color to exactly the selected H60A6 segments", () => {
  const { pages, calls, on } = load({ segments: true });
  const [, ring, colorLabel, apply] = render(pages["gv-segments"], mainId);
  assert.equal(ring.children.length, 12);
  assert.equal(apply.disabled, true);
  ring.children[10].click();
  ring.children[0].click();
  colorLabel.children[0].value = "#083014";
  apply.click();
  on.set(mainId, false);
  apply.click();
  assert.deepEqual(calls, [["govee_ultimate", "set_segments", {
    entity_id: mainId, segments: [1, 11], rgb_color: [8, 48, 20], confirm: true,
  }]]);
});

test("the segment page reads the ring and sends a center-only color command", async () => {
  const snapshot = {
    ring: Array.from({ length: 12 }, () => ({ brightness: 45, rgb: [8, 48, 20] })),
    center: { on: true, rgb: [8, 16, 28] },
  };
  const { pages, calls, requests } = load({ segments: true, segmentState: snapshot });
  const [, ring, color, apply] = render(pages["gv-segments"], mainId);
  assert.equal(apply.disabled, true);
  await new Promise(setImmediate);
  assert.equal(ring.children[0]["data-color"], "#083014");
  assert.match(ring.children[0]["aria-label"], /45%/);
  const center = ring.children[12];
  assert.equal(center["data-color"], "#08101c");
  assert.equal(center.hidden, false);
  ring.children[0].click();
  center.click();
  assert.equal(ring.children[0]["aria-pressed"], "false");
  color.children[0].value = "#0040ff";
  apply.click();
  await new Promise(setImmediate);
  assert.deepEqual(calls, [["govee_ultimate", "set_segment_color", {
    entity_id: mainId, segment: "center", rgb_color: [0, 64, 255], confirm: true,
  }]]);
  assert.deepEqual(requests, [
    ["govee_ultimate", "get_segment_state", mainId],
    ["govee_ultimate", "get_segment_state", mainId],
  ]);
});

test("segment brightness requires a reported ring, a selection, and confirmation", async () => {
  const segmentState = { ring: Array.from({ length: 12 }, () => ({ brightness: 40, rgb: [1, 2, 3] })) };
  const { pages, calls } = load({ segments: true, segmentState, segmentBrightness: true });
  const children = render(pages["gv-segments"], mainId);
  const action = children.find(control => control.textContent === "gv_apply_segment_brightness");
  const input = children.find(control => control.textContent === "gv_segment_brightness").children[0];
  assert.equal(action.disabled, true);
  await new Promise(setImmediate);
  assert.equal(action.disabled, true);
  children.find(control => control.className === "gv-ring").children[4].click();
  input.value = 65;
  action.click();
  await new Promise(setImmediate);
  assert.deepEqual(calls, [["govee_ultimate", "set_segment_brightness", {
    entity_id: mainId, segments: [5], brightness_pct: 65, confirm: true,
  }]]);
});

test("ring edits and saved designs do not change the fixture until confirmed apply", async () => {
  const ring = Array.from({ length: 12 }, () => ({ brightness: 75, rgb: [0, 0, 0] }));
  const { pages, calls } = load({ segments: true, segmentState: { ring }, ringDesign: true });
  const [, ringView, start, end, , toolbar] = render(pages["gv-ring-design"], mainId);
  const controls = Object.fromEntries(toolbar.children.map((button) => [button.textContent, button]));
  await new Promise(setImmediate);
  controls.gv_ring_select_mode.click();
  ringView.children[0].click();
  ringView.children[2].click();
  ringView.children[4].click();
  start.children[0].value = "#f00000";
  end.children[0].value = "#0020f0";
  controls.gv_ring_gradient.click();
  assert.equal(ringView.children[2]["data-color"], "#781078");
  controls.gv_ring_mirror.click();
  assert.equal(ringView.children[10]["data-color"], "#781078");
  assert.equal(ringView.children[2]["data-color"], "#000000");
  controls.gv_ring_save.click();
  await new Promise(setImmediate);

  const [, restored, , , , restoredTools] = render(pages["gv-ring-design"], mainId);
  await new Promise(setImmediate);
  restoredTools.children.find((button) => button.textContent === "gv_ring_load").click();
  await new Promise(setImmediate);
  assert.equal(restored.children[10]["data-color"], "#781078");
  assert.deepEqual(calls, []);
  restoredTools.children.find((button) => button.textContent === "gv_ring_apply").click();
  await new Promise(setImmediate);
  const [[domain, action, data]] = calls;
  assert.equal(domain, "govee_ultimate");
  assert.equal(action, "apply_ring_design");
  assert.equal(data.entity_id, mainId);
  assert.equal(data.confirm, true);
  assert.deepEqual(data.baseline, Array(12).fill([0, 0, 0]));
  assert.deepEqual(data.colors[10], [120, 16, 120]);
});

test("the ring designer is visible and can start an offline draft without reading or waking the light", () => {
  const { pages, calls, opened, requests } = load({ isOn: false, segmentState: {}, ringDesign: true });
  const rows = render(pages["gv-device"], mainId);
  rows.find(row => row.name === "gv_ring_design").options.tap();
  assert.deepEqual(opened, ["gv-ring-design:" + mainId]);
  const designer = render(pages["gv-ring-design"], mainId);
  const toolbar = designer.find(element =>
    element.children.some(child => child.textContent === "gv_ring_new")
  );
  const button = key => toolbar.children.find(element => element.textContent === key);
  const ring = designer.find(element => element.className === "gv-ring-canvas");
  assert.equal(button("gv_read_segments").disabled, false);
  assert.equal(button("gv_ring_apply").disabled, true);
  const slices = ring.children.filter(element => element.className === "gv-sector");
  assert.equal(slices.length, 12);
  assert.equal(new Set(slices.map(element => element.style.clipPath)).size, 12);
  slices[2].click();
  assert.equal(slices[0]["data-color"], "#000000");
  assert.equal(slices[2]["data-color"], "#ffffff");
  assert.equal(slices[2]["aria-pressed"], undefined);
  assert.equal(button("gv_ring_save").disabled, false);
  assert.equal(button("gv_ring_apply").disabled, true);
  assert.deepEqual(requests, []);
  assert.deepEqual(calls, []);
});

test("effects limit previews to the qualified rate and selected light", () => {
  const { pages, calls, messages } = load();
  const [rate, duration, direction, first, second, play, save] = render(pages["gv-effects"], mainId);
  rate.children[0].value = 12;
  play.click();
  assert.deepEqual(calls, []);
  rate.children[0].value = 4;
  duration.children[0].value = 6;
  direction.children[0].value = 0;
  first.children[0].value = "#102030";
  second.children[0].value = "#405060";
  save.click();
  assert.deepEqual(messages, ["gv_preset_saved"]);
  assert.deepEqual(calls, []);
  const restored = render(pages["gv-effects"], mainId);
  assert.deepEqual(restored.slice(0, 5).map((label) => label.children[0].value),
    [4, 6, 0, "#102030", "#405060"]);
  play.click();
  assert.deepEqual(calls, [["govee_ultimate", "play_effect", {
    entity_id: mainId, confirm: true, frames_per_second: 4, arm_delay_ms: 250, duration: 6,
    clockwise: false, palette: [[16, 32, 48], [64, 80, 96]],
  }]]);
});

test("the preview stop button addresses only the selected light and reports restoration", async () => {
  const { pages, calls, messages } = load({ stopEffect: true });
  const editor = render(pages["gv-effects"], mainId);
  editor.find(control => control.textContent === "gv_stop_preview").click();
  await new Promise(setImmediate);
  assert.deepEqual(calls, [["govee_ultimate", "stop_effect", {
    entity_id: mainId, confirm: true,
  }]]);
  assert.deepEqual(messages, ["gv_stop_restored"]);
});

test("music respects the selected legacy light's advertised controls", async () => {
  const { pages, calls, requests } = load({ music: {
    music_modes: [{ id: 7, name: "Rhythm" }],
    music_controls: { sensitivity: { min: 10, max: 40 }, auto_color: [0], rgb: true },
  } });
  const target = "light.second";
  const [results] = render(pages["gv-music"], target);
  await Promise.resolve();
  const [mode, sensitivity, auto, color, play] = results.children;
  assert.equal(mode.children[0].value, 7);
  assert.equal(sensitivity.children[0].min, 10);
  assert.equal(auto.children[0].children.length, 1);
  sensitivity.children[0].value = 41;
  play.click();
  assert.deepEqual(calls, []);
  sensitivity.children[0].value = 20;
  color.children[0].value = "#0000ff";
  play.click();
  assert.deepEqual(requests, [["govee_ultimate", "cloud_capabilities", target]]);
  assert.deepEqual(calls, [["govee_ultimate", "play_cloud_music", {
    entity_id: target, mode: 7, sensitivity: 20, auto_color: false, rgb: 255, confirm: true,
  }]]);
});
