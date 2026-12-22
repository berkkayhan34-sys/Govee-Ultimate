// SPDX-License-Identifier: GPL-3.0-or-later
// Govee Ultimate's pages in Home Control (static/menu.js), run against a fake of Home Control's plugin API 1 and of the few DOM
// calls the pages make. Every light command is recorded, so each test also checks what was not sent.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const script = readFileSync(path.join(__dirname, "../../custom_components/govee_ultimate/static/menu.js"), "utf8");
const DOMAIN = "govee_ultimate";
const CEILING = "light.room_ceiling";
const RING = "light.room_ceiling_ambient_ring";
const STRIP = "light.room_strip";
const FOREIGN = "light.room_lamp";

class El {
  constructor(tag, className = "") {
    this.tag = tag;
    this.className = className;
    this.children = [];
    this.parent = null;
    this.attrs = {};
    this.listeners = {};
    this.style = {};
    this.textContent = "";
    this.root = false;
    const classes = new Set(className.split(" ").filter(Boolean));
    this.classes = classes;
    this.classList = {
      add: (c) => classes.add(c),
      contains: (c) => classes.has(c),
      toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)),
    };
  }
  get isConnected() {
    let el = this;
    while (el.parent) el = el.parent;
    return el.root;
  }
  appendChild(child) {
    child.parent = this;
    this.children.push(child);
    return child;
  }
  remove() {
    if (!this.parent) return;
    this.parent.children.splice(this.parent.children.indexOf(this), 1);
    this.parent = null;
  }
  setAttribute(key, value) {
    this.attrs[key] = String(value);
  }
  getAttribute(key) {
    return key in this.attrs ? this.attrs[key] : null;
  }
  addEventListener(type, fn) {
    (this.listeners[type] ||= []).push(fn);
  }
  fire(type, event = {}) {
    (this.listeners[type] || []).forEach((fn) => fn(event));
  }
  all() {
    return this.children.flatMap((c) => [c, ...c.all()]);
  }
  querySelectorAll(selector) {
    assert.match(selector, /^\.[\w-]+$/, "the fake answers class selectors only");
    return this.all().filter((el) => el.classes.has(selector.slice(1)));
  }
}

const flush = () => new Promise((resolve) => setImmediate(resolve));

/* Home Assistant as the pages see it: a Bluetooth H60A6 (its whole light, and its ring as a light of its own), a LAN strip and a light
   another integration owns. */
function homeAssistant({ services = {} } = {}) {
  return {
    states: {
      [CEILING]: { friendly_name: "Ceiling", effect_list: ["Rainbow"], entity_id: ["light.room_ceiling_main_center", RING] },
      [RING]: { friendly_name: "Ring", zone_colors: [] },
      [STRIP]: { friendly_name: "Shelf strip", effect_list: ["Rainbow"] },
      [FOREIGN]: { friendly_name: "Lamp", effect_list: ["Rainbow"] },
    },
    entities: {
      [CEILING]: { platform: DOMAIN, device_id: "ceiling" },
      [RING]: { platform: DOMAIN, device_id: "ceiling" },
      [STRIP]: { platform: DOMAIN, device_id: "strip" },
      [FOREIGN]: { platform: "hue", device_id: "lamp" },
    },
    devices: { ceiling: { model: "H60A6" }, strip: { model: "H612F" }, lamp: { model: "H60A6" } },
    services: {
      [DOMAIN]: Object.fromEntries(
        ["list_lights", "list_effects", "delete_effect", "paint_ring", "read_ring", "play_effect", "list_diy_scenes", "play_diy_scene", "cloud_capabilities", "play_cloud_snapshot"]
          .filter((s) => services[s] !== false)
          .map((s) => [s, {}])
      ),
    },
  };
}

const LIGHTS = [
  { entity_id: STRIP, sku: "H612F", transport: "lan", kind: "lan" },
  { entity_id: CEILING, sku: "H60A6", transport: "ble", kind: "ble", ring: true, address: "AA:BB:CC:DD:EE:FF" },
];

/* Loads menu.js into a fresh page. answers: what each answering service returns (a function of its data, or a value); a thrown Error is a
   failed call. failSend: services whose plain calls fail. */
function load({ version = 1, isAdmin = true, services, answers = {}, failSend = [], storage = new Map(), colourPicker = true, holdSend = false, onSend = null } = {}) {
  const hass = homeAssistant({ services });
  const pages = {};
  const styles = [];
  const settings = [];
  const sent = [];
  const asked = [];
  const toasts = [];
  const opened = [];
  const confirms = [];
  const timers = [];
  const shapes = [];
  const pickers = [];
  const held = [];
  const HC = {
    version,
    isAdmin,
    hass: () => hass,
    attrs: (id) => hass.states[id],
    isOn: () => true,
    t: (key) => key,
    addStrings() {},
    addStyles() {},
    registerIcons() {},
    icon: (name) => `<svg data-icon="${name}"></svg>`,
    el: (tag, className) => new El(tag, className),
    row(icon, name, options) {
      const row = new El("hc-row");
      Object.assign(row, { icon, name, options });
      return row;
    },
    ui: {
      sep: (text, icon) => Object.assign(new El("hc-sep"), { text, icon }),
      ...(colourPicker && {
        colorButton(label, get, set) {
          pickers.push({ label, get, set });
          return Object.assign(new El("hc-row"), { name: label, colour: { get, set } });
        },
      }),
    },
    registerPage(key, title, icon, build) {
      pages[key] = { title, build };
    },
    registerSettings: (entry) => settings.push(entry),
    registerLightStyle: (style) => styles.push(style),
    open: (key, push) => opened.push([key, push]),
    toast: (message) => toasts.push(message),
    confirm(text, yes, label) {
      confirms.push([text, label]);
      yes();
    },
    callRaw(domain, service, data) {
      sent.push([domain, service, JSON.parse(JSON.stringify(data))]);
      if (holdSend) return new Promise((resolve, reject) => held.push({ resolve, reject }));
      if (failSend.includes(service)) return Promise.reject(new Error("refused"));
      if (onSend) onSend(service, data);
      return Promise.resolve({});
    },
    serviceResponse(domain, service, data) {
      asked.push([domain, service, JSON.parse(JSON.stringify(data))]);
      const answer = answers[service];
      try {
        return Promise.resolve(typeof answer === "function" ? answer(data) : answer);
      } catch (err) {
        return Promise.reject(err);
      }
    },
  };
  const localStorage = {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
  };
  const document = {
    createElementNS(ns, tag) {
      const el = new El(tag);
      shapes.push(el);
      return el;
    },
    /* The tests point at a cell by its number. */
    elementFromPoint: (x) => shapes.find((el) => el.isConnected && el.getAttribute("data-cell") === String(x)) || null,
  };
  vm.runInNewContext(script, {
    window: { HomeControl: HC, localStorage },
    document,
    setTimeout: (fn, ms) => timers.push({ fn, ms }),
  });
  function open(key, id) {
    const body = new El("body");
    body.root = true;
    pages[key].build(body, id);
    return body;
  }
  function popup(id) {
    const body = new El("body");
    body.root = true;
    styles[0].popup(body, id);
    return body;
  }
  return { pages, styles, settings, sent, asked, toasts, opened, confirms, timers, storage, pickers, held, open, popup };
}

const rows = (body) => body.all().filter((el) => el.tag === "hc-row");
const row = (body, name) => rows(body).find((r) => r.name === name);
const notes = (body) => body.all().filter((el) => el.classes.has("gvu-note")).map((el) => el.textContent);

test("nothing is registered unless Home Control speaks plugin API 1", () => {
  const page = load({ version: 2 });
  assert.deepEqual(page.pages, {});
  assert.deepEqual(page.styles, []);
  assert.deepEqual(page.settings, []);
});

test("the Govee settings entry shows to administrators while Govee Ultimate offers list_lights", () => {
  assert.equal(load().settings[0].visible(), true);
  assert.equal(load({ isAdmin: false }).settings[0].visible(), false);
  assert.equal(load({ services: { list_lights: false } }).settings[0].visible(), false);
  assert.equal(load().settings[0].page, "gvu-home");
});

test("the Govee page lists Govee Ultimate's lights by name and opens the chosen one", async () => {
  const page = load({ answers: { list_lights: { lights: LIGHTS } } });
  const body = page.open("gvu-home");
  await flush();
  assert.deepEqual(rows(body).map((r) => r.name), ["Ceiling", "Shelf strip"]);
  assert.deepEqual(rows(body).map((r) => r.options.sub()), ["H60A6 · gvu_ble", "H612F · gvu_lan"]);
  assert.deepEqual(rows(body).map((r) => r.icon), ["ceiling", "strip"]);
  row(body, "Ceiling").options.tap();
  assert.deepEqual(page.opened, [["gvu-light:" + CEILING, true]]);
  assert.deepEqual(page.sent, []);
});

test("a failed list shows Home Assistant's reason, and an empty one says there are no lights", async () => {
  const failed = load({ answers: { list_lights: () => { throw new Error("Govee Ultimate is not loaded"); } } });
  const body = failed.open("gvu-home");
  await flush();
  assert.deepEqual(notes(body), ["Govee Ultimate is not loaded"]);
  const empty = load({ answers: { list_lights: { lights: [] } } }).open("gvu-home");
  await flush();
  assert.deepEqual(notes(empty), ["gvu_none"]);
});

test("a light's page refuses a light Govee Ultimate does not own and asks nothing", () => {
  const page = load();
  assert.deepEqual(notes(page.open("gvu-light", FOREIGN)), ["gvu_failed"]);
  assert.deepEqual(notes(page.open("gvu-light", undefined)), ["gvu_failed"]);
  assert.deepEqual(page.asked, []);
});

test("a Bluetooth light's page shows its status and saved effects; deleting one asks first and deletes only it", async () => {
  const page = load({ answers: { list_lights: { lights: LIGHTS }, list_effects: { effects: { Aurora: {}, Fire: {} } } } });
  const body = page.open("gvu-light", CEILING);
  await flush();
  await flush();
  assert.equal(page.pages["gvu-light"].title(CEILING), "Ceiling");
  assert.deepEqual(
    rows(body).map((r) => r.name),
    ["gvu_cloud", "gvu_model", "gvu_connection", "gvu_address", "Aurora", "Fire"]
  );
  assert.equal(row(body, "gvu_address").options.sub(), "AA:BB:CC:DD:EE:FF");
  row(body, "gvu_cloud").options.tap();
  assert.deepEqual(page.opened, [["gvu-cloud:" + CEILING, true]]);

  row(body, "Fire").options.action.fn();
  await flush();
  assert.deepEqual(page.confirms, [["gvu_delete_effect", "gvu_delete"]]);
  assert.deepEqual(page.sent, [[DOMAIN, "delete_effect", { name: "Fire" }]]);
  assert.equal(row(body, "Fire"), undefined);
  assert.ok(row(body, "Aurora"));
  assert.deepEqual(page.toasts, ["gvu_deleted"]);
});

test("a LAN light's page has no Bluetooth address or saved effects, and no cloud link without the cloud's services", async () => {
  const page = load({ services: { list_diy_scenes: false }, answers: { list_lights: { lights: LIGHTS } } });
  const body = page.open("gvu-light", STRIP);
  await flush();
  assert.deepEqual(rows(body).map((r) => r.name), ["gvu_model", "gvu_connection"]);
  assert.deepEqual(page.asked.map((a) => a[1]), ["list_lights"]);
});

test("the ring painter is the style button of an H60A6's whole light only", () => {
  const applies = (options) => load(options).styles[0].applies;
  assert.equal(applies()(CEILING), true);
  assert.equal(applies()(RING), false, "the ring lists no effects: it is a part of the light");
  assert.equal(applies()(STRIP), false, "not an H60A6");
  assert.equal(applies()(FOREIGN), false, "an H60A6 another integration owns");
  assert.equal(applies({ services: { paint_ring: false } })(CEILING), false);
  assert.equal(load().styles[0].blends(), false);
});

/* The light as read_ring reports it: wedges red, the centre (segment 12) green. */
const RED = [255, 0, 0],
  GREEN = [0, 255, 0],
  BLUE = [0, 0, 255];
function ring(extra = {}) {
  return {
    on: true,
    scene: null,
    segments: [...Array.from({ length: 12 }, (_, i) => ({ index: i, rgb: RED, brightness: 100 })), { index: 12, rgb: GREEN, brightness: 100 }],
    ...extra,
  };
}
/* A light that keeps what it is sent, as read_ring then reports it: plain colours on its segments, a drawing as a scene. */
function fakeLight(options = {}) {
  let now = ring();
  return {
    ...options,
    answers: { read_ring: () => JSON.parse(JSON.stringify(now)) },
    onSend(service, data) {
      if (service === "play_effect") now = { ...now, on: true, scene: "drawing" };
      if (service !== "paint_ring") return;
      const segments = now.segments.map((s) => ({ ...s }));
      data.colours.forEach((c) => c.segments.forEach((i) => (segments[i].rgb = c.rgb)));
      now = { ...now, on: true, scene: null, segments };
    },
  };
}
const cell = (body, n) => body.all().find((el) => el.getAttribute("data-cell") === String(n));
const fill = (body, n) => cell(body, n).getAttribute("fill");
const selectedCells = (body) =>
  body.all().filter((el) => el.getAttribute("aria-checked") === "true").map((el) => Number(el.getAttribute("data-cell")));
/* The colour wheel: Home Control opens it in the place of the painter (which is gone meanwhile), gives each colour when the finger leaves the
   marker, and builds the painter again on the way back. */
function wheel(page, body, ...colours) {
  body.root = false;
  const picker = row(body, "gvu_colour").colour;
  colours.forEach((hex) => picker.set(hex));
}
const back = (page) => page.popup(CEILING);
const svgOf = (body) => body.all().find((el) => el.tag === "svg");
const outlined = (body) =>
  body.all().filter((el) => el.tag !== "g" && el.getAttribute("visibility") === "visible").length;

test("opening the painter reads the ring and draws its 12 wedges and all 121 centre cells", async () => {
  const page = load({ answers: { read_ring: ring({ on: false }) } });
  const body = page.popup(CEILING);
  await flush();
  assert.deepEqual(page.asked, [[DOMAIN, "read_ring", { entity_id: CEILING }]]);
  const cells = body.all().filter((el) => el.getAttribute("data-cell") !== null);
  assert.equal(cells.length, 133);
  for (let n = 0; n < 12; n++) assert.equal(fill(body, n), "rgb(255,0,0)");
  for (let n = 12; n < 133; n++) assert.equal(fill(body, n), "rgb(0,255,0)");
  assert.ok(notes(body).includes("gvu_ring_off"));
  assert.deepEqual(page.sent, []);
});

test("the painter refuses a light Govee Ultimate does not own", () => {
  const page = load();
  assert.deepEqual(notes(page.popup(FOREIGN)), ["gvu_failed"]);
  assert.deepEqual(page.asked, []);
});

test("the Govee app scenes play on this light only, the snapshots asked for after the cloud's 2 s gap", async () => {
  const page = load({ answers: { list_diy_scenes: { scenes: ["Party"] }, cloud_capabilities: { snapshots: ["Evening"] } } });
  const body = page.open("gvu-cloud", CEILING);
  await flush();
  assert.deepEqual(page.asked.map((a) => a[1]), ["list_diy_scenes"]);
  assert.equal(page.timers.length, 1);
  assert.ok(page.timers[0].ms > 2000);
  page.timers[0].fn();
  await flush();
  assert.deepEqual(page.asked.map((a) => a[2]), [{ entity_id: CEILING }, { entity_id: CEILING }]);
  row(body, "Party").options.tap();
  row(body, "Evening").options.tap();
  assert.deepEqual(page.sent, [
    [DOMAIN, "play_diy_scene", { entity_id: CEILING, scene: "Party", confirm: true }],
    [DOMAIN, "play_cloud_snapshot", { entity_id: CEILING, scene: "Evening", confirm: true }],
  ]);
});

test("a closed cloud page asks for nothing more", async () => {
  const page = load({ answers: { list_diy_scenes: { scenes: [] } } });
  const body = page.open("gvu-cloud", CEILING);
  await flush();
  body.root = false;
  page.timers[0].fn();
  await flush();
  assert.deepEqual(page.asked.map((a) => a[1]), ["list_diy_scenes"]);
});

test("a drag on the canvas is not taken by the popup as a swipe to close it", async () => {
  const body = load({ answers: { read_ring: ring() } }).popup(CEILING);
  // Home Control's popup skips a drag that starts inside an element of the class "touch" (popups.js, sheetDrag).
  assert.ok(svgOf(body).getAttribute("class").split(" ").includes("touch"));
});

test("a selected cell's outline is drawn above all the cells, and only the selected ones are outlined", async () => {
  const body = load({ answers: { read_ring: ring() } }).popup(CEILING);
  await flush();
  const [cells, lines] = svgOf(body).children;
  assert.equal(cells.children.length, 133);
  assert.equal(lines.getAttribute("class"), "gvu-outline");
  assert.equal(lines.getAttribute("aria-hidden"), "true");
  assert.ok(lines.children.every((el) => el.getAttribute("data-cell") === null), "the outlines cannot be pressed");
  svgOf(body).fire("pointerdown", { clientX: 40 });
  svgOf(body).fire("pointerup", {});
  const shown = lines.children.filter((el) => el.getAttribute("visibility") === "visible");
  assert.equal(shown.length, 1);
  assert.equal(shown[0].getAttribute("d"), cell(body, 40).getAttribute("d"));
});

const CENTRE_BLUE = [{ segments: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], rgb: RED }, { segments: [12], rgb: BLUE }];

test("there is no Apply: a colour picked on the wheel paints the selected cells on the light at once", async () => {
  const page = load({ answers: { read_ring: ring() } });
  const body = page.popup(CEILING);
  await flush();
  assert.equal(row(body, "gvu_apply"), undefined);
  row(body, "gvu_select_centre").options.tap();
  wheel(page, body, "#0000ff");
  await flush();
  assert.deepEqual(page.sent, [[DOMAIN, "paint_ring", { entity_id: CEILING, colours: CENTRE_BLUE }]]);
});

test("back from the wheel nothing is selected, the light's new colours are shown, and the next area takes the next colour", async () => {
  const storage = new Map();
  const page = load(fakeLight({ storage }));
  let body = page.popup(CEILING);
  await flush();
  row(body, "gvu_select_centre").options.tap();
  wheel(page, body, "#0000ff");
  await flush();
  body = back(page);
  await flush();
  assert.deepEqual(selectedCells(body), []);
  assert.equal(outlined(body), 0);
  assert.equal(fill(body, 60), "rgb(0,0,255)");

  // a second area: three cells of the centre, by a drag
  const svg = svgOf(body);
  svg.fire("pointerdown", { clientX: 132, pointerId: 1 });
  svg.fire("pointermove", { clientX: 131 });
  svg.fire("pointermove", { clientX: 130 });
  svg.fire("pointerup", {});
  svg.fire("pointermove", { clientX: 5 });
  // a press on a selected cell starts unselecting
  svg.fire("pointerdown", { clientX: 131, pointerId: 1 });
  svg.fire("pointerup", {});
  assert.deepEqual(selectedCells(body), [130, 132]);
  wheel(page, body, "#ffffff");
  await flush();
  const [, service, data] = page.sent.at(-1);
  assert.equal(service, "play_effect");
  assert.deepEqual(data, {
    entity_id: CEILING,
    definition: { type: "drawing", layers: [{ motion: "static", cells: { "0-11": RED, "12-129": BLUE, 130: [255, 255, 255], 131: BLUE, 132: [255, 255, 255] } }] },
  });
  assert.equal(JSON.parse(storage.get("gvu_picture:" + CEILING))[132].join(), "255,255,255");

  // Reopened while the light plays the picture (read_ring reports a scene), the kept picture is shown, not the plain segments.
  const again = load({ answers: { read_ring: ring({ scene: "drawing" }) }, storage }).popup(CEILING);
  await flush();
  assert.equal(fill(again, 130), "rgb(255,255,255)");
  assert.equal(fill(again, 131), "rgb(0,0,255)");
  assert.ok(!notes(again).includes("gvu_ring_effect"));
});

test("colours picked again on one visit send only the newest one waiting, and the picture of the visit is one undo", async () => {
  const page = load({ answers: { read_ring: ring() }, holdSend: true });
  let body = page.popup(CEILING);
  await flush();
  row(body, "gvu_select_all").options.tap();
  wheel(page, body, "#0000ff", "#00ff00", "#ffffff");
  assert.equal(page.sent.length, 1, "one upload at a time");
  page.held.shift().resolve({});
  await flush();
  assert.equal(page.sent.length, 2, "then only the newest colour");
  assert.deepEqual(page.sent[1][2].colours, [{ segments: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], rgb: [255, 255, 255] }]);
  // back while it is on its way: the painter shows it, and does not read the light, which would show the one before
  body = back(page);
  await flush();
  assert.equal(fill(body, 0), "rgb(255,255,255)");
  assert.equal(page.asked.filter((a) => a[1] === "read_ring").length, 1);
  page.held.shift().resolve({});
  await flush();
  const undo = row(body, "gvu_undo");
  assert.equal(undo.style.display, "");
  undo.options.tap();
  page.held.shift().resolve({});
  await flush();
  assert.deepEqual(page.sent.at(-1)[2].colours, [{ segments: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], rgb: RED }, { segments: [12], rgb: GREEN }]);
  assert.equal(fill(body, 0), "rgb(255,0,0)");
  assert.equal(undo.style.display, "none", "the three colours were one visit: one undo");
});

test("a colour picked with nothing selected paints nothing", async () => {
  const page = load({ answers: { read_ring: ring() } });
  const body = page.popup(CEILING);
  await flush();
  wheel(page, body, "#0000ff");
  assert.deepEqual(page.sent, []);
  assert.deepEqual(page.toasts, ["gvu_nothing_selected"]);
});

test("a refused colour leaves the picture, and the selection stays for another try", async () => {
  const storage = new Map();
  const page = load({ answers: { read_ring: ring() }, failSend: ["paint_ring"], storage });
  let body = page.popup(CEILING);
  await flush();
  row(body, "gvu_select_all").options.tap();
  wheel(page, body, "#0000ff");
  await flush();
  assert.equal(page.sent[0][1], "paint_ring");
  body = back(page);
  await flush();
  assert.equal(fill(body, 0), "rgb(255,0,0)");
  assert.equal(row(body, "gvu_undo").style.display, "none");
  assert.equal(storage.size, 0);
});

test("the colour comes from the dashboard's colour picker; its default colour paints nothing", async () => {
  const page = load({ answers: { read_ring: ring() } });
  const body = page.popup(CEILING);
  await flush();
  assert.equal(page.pickers.length, 1);
  assert.equal(page.pickers[0].get(), "#ff0000");
  row(body, "gvu_select_all").options.tap();
  wheel(page, body, "#123456");
  await flush();
  page.sent.length = 0;
  wheel(page, body, "");
  assert.equal(page.pickers[0].get(), "#123456");
  assert.deepEqual(page.sent, []);
  assert.equal(body.all().filter((el) => el.tag === "input" || el.tag === "button").length, 0, "no colours of its own");
  const old = load({ colourPicker: false, answers: { read_ring: ring() } }).popup(CEILING);
  assert.ok(notes(old).includes("gvu_needs_hc"));
});

test("a selection survives the painter being built again when the wheel painted nothing", async () => {
  const page = load({ answers: { read_ring: ring() } });
  let body = page.popup(CEILING);
  await flush();
  row(body, "gvu_select_centre").options.tap();
  body.root = false;
  body = back(page);
  await flush();
  assert.equal(selectedCells(body).length, 121);
  assert.equal(outlined(body), 121);
  row(body, "gvu_select_none").options.tap();
  assert.deepEqual(selectedCells(body), []);
  assert.equal(outlined(body), 0);
});

test("undo goes back one visit to the wheel at a time, newest first, and hides when there is nothing to undo", async () => {
  const storage = new Map();
  const page = load(fakeLight({ storage }));
  let body = page.popup(CEILING);
  await flush();
  assert.equal(row(body, "gvu_undo").style.display, "none");
  row(body, "gvu_select_centre").options.tap();
  wheel(page, body, "#0000ff");
  await flush();
  body = back(page);
  await flush();
  svgOf(body).fire("pointerdown", { clientX: 132 });
  svgOf(body).fire("pointerup", {});
  wheel(page, body, "#ffffff");
  await flush();
  body = back(page);
  await flush();
  const undo = row(body, "gvu_undo");
  assert.equal(undo.style.display, "");
  assert.ok(storage.has("gvu_picture:" + CEILING));
  undo.options.tap();
  await flush();
  assert.deepEqual(page.sent.at(-1), [DOMAIN, "paint_ring", { entity_id: CEILING, colours: CENTRE_BLUE }]);
  assert.equal(fill(body, 132), "rgb(0,0,255)");
  assert.equal(storage.has("gvu_picture:" + CEILING), false, "the light no longer plays the drawing");
  undo.options.tap();
  await flush();
  assert.deepEqual(page.sent.at(-1)[2].colours.at(-1), { segments: [12], rgb: GREEN });
  assert.equal(fill(body, 60), "rgb(0,255,0)");
  assert.equal(undo.style.display, "none");
  assert.deepEqual(page.toasts, ["gvu_undone", "gvu_undone"]);
  undo.options.tap();
  assert.equal(page.sent.length, 4, "nothing left to undo sends nothing");
});

test("an undo the light refuses keeps it to undo again", async () => {
  const failSend = [];
  const page = load(fakeLight({ failSend }));
  let body = page.popup(CEILING);
  await flush();
  row(body, "gvu_select_all").options.tap();
  wheel(page, body, "#0000ff");
  await flush();
  body = back(page);
  await flush();
  const undo = row(body, "gvu_undo");
  failSend.push("paint_ring");
  undo.options.tap();
  await flush();
  assert.equal(page.sent.length, 2);
  assert.equal(fill(body, 0), "rgb(0,0,255)");
  assert.equal(undo.style.display, "");
  failSend.length = 0;
  undo.options.tap();
  await flush();
  assert.equal(fill(body, 0), "rgb(255,0,0)");
  assert.equal(undo.style.display, "none");
});

test("colours the light took one by one on one visit to the wheel are still one undo", async () => {
  const page = load(fakeLight());
  let body = page.popup(CEILING);
  await flush();
  row(body, "gvu_select_all").options.tap();
  wheel(page, body, "#0000ff");
  await flush();
  wheel(page, body, "#ffffff");
  await flush();
  body = back(page);
  await flush();
  const undo = row(body, "gvu_undo");
  undo.options.tap();
  await flush();
  assert.equal(fill(body, 0), "rgb(255,0,0)", "back to before the visit, not to the blue picked on the way");
  assert.equal(undo.style.display, "none");
});
