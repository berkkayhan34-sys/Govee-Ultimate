// SPDX-License-Identifier: GPL-3.0-or-later
// The ring painter's canvas and what it sends: the 133 cells of the light's drawing canvas, lined up with the
// ring's wedges, and a picture sent as plain segment colours while the centre is one colour, as a drawing otherwise.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const menu = readFileSync(path.join(__dirname, "../../custom_components/govee_ultimate/static/menu.js"), "utf8");
function piece(start, end) {
  const at = menu.indexOf(start);
  assert.ok(at >= 0, `${start} is in menu.js`);
  return menu.slice(at, menu.indexOf(end, at) + end.length);
}
const fn = (name) => piece(`  function ${name}(`, "\n  }\n");
const painter = vm.createContext({ Math, String, Array, Object });
vm.runInContext(
  piece("  var CELLS = 133,", "    ];\n") + ["sectorPath", "canvasCells", "sameRgb", "ringPlan"].map(fn).join("\n"),
  painter
);
const { CELLS, MIDDLE, WEDGES, PANEL } = vm.runInContext("({ CELLS, MIDDLE, WEDGES, PANEL })", painter);

// drawing.py: wedge w lines up with cells 4w-1..4w+2 of the 48-ring, 3w-1..3w+1 of the 36-ring, 2w-1..2w of the
// 24-ring and cell w of the 12-ring, indices wrapping within a ring.
function wedgeCells(w) {
  const span = (first, n, from, to) => Array.from({ length: to - from + 1 }, (_, i) => first + (((from + i) % n) + n) % n);
  return [...span(12, 48, 4 * w - 1, 4 * w + 2), ...span(60, 36, 3 * w - 1, 3 * w + 1), ...span(96, 24, 2 * w - 1, 2 * w), 120 + w];
}

test("the canvas has every cell once: 12 wedges, 121 cells of the centre panel, the middle one a circle", () => {
  const cells = painter.canvasCells().map((c) => c[0]);
  assert.equal(cells.length, CELLS - 1);
  assert.deepEqual([...cells].sort((a, b) => a - b), Array.from({ length: CELLS - 1 }, (_, i) => i));
  assert.equal(MIDDLE, 132);
});

test("each cell of the centre sits inside the wedge it lines up with on the light", () => {
  const ring = (cell) => [WEDGES, ...PANEL].find((r) => cell >= r.first && cell < r.first + r.n);
  for (let w = 0; w < 12; w++) {
    for (const cell of wedgeCells(w)) {
      const r = ring(cell),
        step = 360 / r.n,
        a0 = r.start + (cell - r.first) * step;
      // the cell's middle, as an angle from wedge w's middle, within the wedge's 30 degrees
      const off = ((((a0 + step / 2 - 30 * w) % 360) + 540) % 360) - 180;
      assert.ok(Math.abs(off) < 15, `cell ${cell} is ${off} degrees from wedge ${w}`);
    }
  }
});

const RED = [255, 0, 0],
  BLUE = [0, 0, 255],
  WHITE = [255, 255, 255];
const picture = (centre) => [...Array(12).fill(RED), ...Array(121).fill(centre)];

test("with the centre one colour the picture goes as segment colours, the light staying in its colour mode", () => {
  const plan = painter.ringPlan(picture(BLUE));
  assert.equal(plan.drawing, undefined);
  assert.deepEqual(JSON.parse(JSON.stringify(plan.segments)), [
    { segments: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], rgb: RED },
    { segments: [12], rgb: BLUE },
  ]);
});

test("a centre of more than one colour goes as a still drawing of every cell, unknown cells off", () => {
  const p = picture(BLUE);
  p[132] = WHITE;
  p[5] = null;
  const plan = painter.ringPlan(p);
  assert.equal(plan.segments, undefined);
  const layer = plan.drawing.layers[0];
  assert.equal(plan.drawing.type, "drawing");
  assert.equal(layer.motion, "static");
  const covered = [];
  for (const [key, rgb] of Object.entries(layer.cells)) {
    const [from, to] = key.split("-").map(Number);
    for (let c = from; c <= (to ?? from); c++) covered[c] = rgb;
  }
  assert.equal(covered.length, CELLS);
  assert.deepEqual(JSON.parse(JSON.stringify(covered)), [
    ...Array(5).fill(RED), [0, 0, 0], ...Array(6).fill(RED), ...Array(120).fill(BLUE), WHITE,
  ]);
});
