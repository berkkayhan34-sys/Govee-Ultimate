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
    children: [], isConnected: true,
    appendChild(item) { this.children.push(item); },
    replaceChildren(...items) { this.children = items; },
    setAttribute(key, value) { this[key] = value; },
    addEventListener(type, listener) { this[type] = listener; },
  };
}

function load({ version = 1, isAdmin = true, isOn = true, catalogue, diy } = {}) {
  const pages = {};
  const calls = [];
  const opened = [];
  const secondId = "light.second";
  const fixtureStates = { ...states, [secondId]: { friendly_name: "Second", brightness: 180 } };
  const services = { play_effect: {} };
  const requests = [];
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
  const on = new Map([[mainId, isOn]]);
  const HC = {
    version, isAdmin,
    hass: () => ({ states: fixtureStates, services: { govee_ultimate: services } }),
    attrs: (id) => fixtureStates[id],
    registry: (id) => fixtureRegistry[id],
    state: (id) => (on.get(id) ?? true) ? "on" : "off",
    isOn: (id) => on.get(id) ?? true,
    t: (key) => key,
    addStrings() {},
    addStyles() {},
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
      return { scenes: action === "list_local_scenes" ? catalogue : diy };
    },
    call: (domain, action, data) => calls.push([domain, action, JSON.parse(JSON.stringify(data))]),
  };
  vm.runInNewContext(script, {
    window: { HomeControl: HC },
    document: { createElement: element },
  });
  return { pages, calls, opened, on, requests };
}

function render(page, id) {
  const children = [];
  page({ appendChild: (item) => children.push(item) }, id);
  return children;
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
  rows[0].keydown({ target: rows[0], key: "Enter", preventDefault() {} });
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

test("scene and preview call only the selected fixture", () => {
  const { pages, calls } = load();
  const rows = render(pages["gv-scenes"], mainId);
  assert.deepEqual(rows.map(({ name }) => name), ["Scene: Ocean", "gv_preview"]);
  rows.forEach(({ options }) => options.tap());
  assert.deepEqual(calls, [
    ["light", "turn_on", { entity_id: mainId, effect: "Scene: Ocean" }],
    ["govee_ultimate", "play_effect", {
      entity_id: mainId, confirm: true, frames_per_second: 5,
      arm_delay_ms: 250, duration: 3,
    }],
  ]);
});

test("off and foreign lights cannot receive the preview", () => {
  const { pages, calls } = load({ isOn: false });
  assert.equal(render(pages["gv-scenes"], mainId).length, 1);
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
  assert.deepEqual(filters.children.map((button) => button.textContent), ["gv_natural", "gv_festival", "gv_other"]);
  assert.equal(grid.children[0].name, "gv_ocean");
  const [natural, festival, other] = filters.children;
  assert.equal(natural["aria-pressed"], "true");
  festival.click();
  assert.equal(natural["aria-pressed"], "false");
  assert.equal(festival["aria-pressed"], "true");
  grid.children[0].options.tap();
  other.click();
  assert.equal(grid.children[0].name, "Fallback");
  assert.deepEqual(requests, [["govee_ultimate", "list_local_scenes", mainId]]);
  assert.deepEqual(calls, [["light", "turn_on", { entity_id: mainId, effect: "Scene: Halloween" }]]);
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
