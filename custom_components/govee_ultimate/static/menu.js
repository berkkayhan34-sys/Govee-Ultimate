/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Govee Ultimate's pages in Home Control (plugin API version 1, docs/plugin-api.md in Home Control).
 Home Control loads this for administrators only and it uses the dashboard only through window.HomeControl. The effects and Govee's scenes
 are not here: they are in each light's own popup (and a lights master's), from the catalogue in home_control.json. This adds the ring
 painting as the popup's style button, and a short Settings page per light: the Govee account's scenes, its status and the saved
 effects. Everything shown is read from Home Assistant and Govee Ultimate's own services; a page that needs a service the integration
 does not offer (the cloud ones without an API key) is not linked. */
(function () {
  "use strict";
  var HC = window.HomeControl;
  if (!HC || HC.version !== 1) return;

  var DOMAIN = "govee_ultimate";
  var P = { home: "gvu-home", light: "gvu-light", cloud: "gvu-cloud" };

  /* ---- texts: English, and Turkish (the light's owner reads Turkish) ---- */
  HC.addStrings({
    gvu_title: "Govee",
    gvu_sub: "Govee Ultimate lights, saved effects and Govee app scenes",
    gvu_delete: "Delete",
    gvu_loading: "Loading…",
    gvu_failed: "Could not read this from Govee Ultimate.",
    gvu_none: "No Govee Ultimate lights yet.",
    gvu_light: "Light",
    gvu_status: "Status",
    gvu_model: "Model",
    gvu_connection: "Connection",
    gvu_ble: "Bluetooth",
    gvu_lan: "Wi-Fi (LAN)",
    gvu_offline: "Offline",
    gvu_address: "Bluetooth address",
    gvu_last_error: "Last error",
    gvu_yours: "Saved effects",
    gvu_yours_none: "No saved effects. They are made with the save_effect action and play from the light's popup.",
    gvu_delete_effect: "Delete this effect?",
    gvu_deleted: "Deleted",
    gvu_ring: "Ring and centre",
    gvu_ring_help: "Tap or drag over the ring's wedges and the centre's cells to select them, then pick a colour: the light shows it there at once. A centre in more than one colour is sent to the light as a picture.",
    gvu_select_all: "Select all",
    gvu_select_centre: "Select the centre",
    gvu_centre_cell: "Centre",
    gvu_select_none: "Select none",
    gvu_nothing_selected: "Select a wedge or a cell of the centre first.",
    gvu_colour: "Colour",
    gvu_undo: "Undo",
    gvu_undone: "Undone",
    gvu_needs_hc: "The colour picker needs Home Control 0.53.0 or later.",
    gvu_ring_off: "The light is off; picking a colour turns it on.",
    gvu_ring_effect: "The light is playing an effect; the colours shown are the last ones it reported.",
    gvu_cloud: "Govee app scenes",
    gvu_cloud_sub: "DIY scenes and snapshots saved in the Govee app (played through the Govee cloud)",
    gvu_diy: "DIY scenes",
    gvu_snapshots: "Snapshots",
    gvu_cloud_none: "No scenes in the Govee account for this light.",
    gvu_started: "Started",
  });
  HC.addStrings(
    {
      gvu_title: "Govee",
      gvu_sub: "Govee Ultimate ışıkları, kayıtlı efektler ve Govee uygulaması sahneleri",
      gvu_delete: "Sil",
      gvu_loading: "Yükleniyor…",
      gvu_failed: "Govee Ultimate'tan okunamadı.",
      gvu_none: "Henüz Govee Ultimate ışığı yok.",
      gvu_light: "Işık",
      gvu_status: "Durum",
      gvu_model: "Model",
      gvu_connection: "Bağlantı",
      gvu_ble: "Bluetooth",
      gvu_lan: "Wi-Fi (yerel ağ)",
      gvu_offline: "Çevrimdışı",
      gvu_address: "Bluetooth adresi",
      gvu_last_error: "Son hata",
      gvu_yours: "Kayıtlı efektler",
      gvu_yours_none: "Kayıtlı efekt yok. save_effect eylemiyle yapılır ve ışığın penceresinden oynatılır.",
      gvu_delete_effect: "Bu efekt silinsin mi?",
      gvu_deleted: "Silindi",
      gvu_ring: "Halka ve orta panel",
      gvu_ring_help: "Halkanın dilimlerine ve ortanın hücrelerine dokunarak ya da sürükleyerek seç, sonra bir renk seç: ışık onu hemen orada gösterir. Birden çok renkli bir orta ışığa resim olarak gönderilir.",
      gvu_select_all: "Tümünü seç",
      gvu_select_centre: "Ortayı seç",
      gvu_centre_cell: "Orta",
      gvu_select_none: "Seçimi kaldır",
      gvu_nothing_selected: "Önce bir dilim ya da ortadan bir hücre seç.",
      gvu_colour: "Renk",
      gvu_undo: "Geri al",
      gvu_undone: "Geri alındı",
      gvu_needs_hc: "Renk seçici Home Control 0.53.0 ya da sonrasını gerektirir.",
      gvu_ring_off: "Işık kapalı; bir renk seçmek onu açar.",
      gvu_ring_effect: "Işık bir efekt oynatıyor; gösterilen renkler en son bildirdiği renkler.",
      gvu_cloud: "Govee uygulaması sahneleri",
      gvu_cloud_sub: "Govee uygulamasında kayıtlı DIY sahneleri ve anlık görüntüler (Govee bulutu üzerinden)",
      gvu_diy: "DIY sahneleri",
      gvu_snapshots: "Anlık görüntüler",
      gvu_cloud_none: "Govee hesabında bu ışık için sahne yok.",
      gvu_started: "Başlatıldı",
    },
    "tr"
  );

  HC.registerIcons({
    gvu_ring:
      "<circle cx='12' cy='12' r='9' fill='none' stroke='currentColor' stroke-width='1.6'/><circle cx='12' cy='12' r='4.5' fill='none' stroke='currentColor' stroke-width='1.6'/>",
    gvu_sparkle:
      "<path d='M12 3.5l1.9 5.1 5.1 1.9-5.1 1.9-1.9 5.1-1.9-5.1-5.1-1.9 5.1-1.9z' fill='none' stroke='currentColor' stroke-width='1.6' stroke-linejoin='round'/>",
    gvu_cloud:
      "<path d='M7 18h10a4 4 0 0 0 .6-7.95A6 6 0 0 0 6.2 9.1 4.5 4.5 0 0 0 7 18z' fill='none' stroke='currentColor' stroke-width='1.6' stroke-linejoin='round'/>",
  });

  HC.addStyles(
    ".gvu-note{color:var(--ink2);margin:6px 2px 12px;line-height:1.4}" +
      ".gvu-ring{display:block;width:min(86vw,340px);height:auto;margin:8px auto 14px;touch-action:none}" +
      ".gvu-ring path,.gvu-ring circle{stroke:rgba(255,255,255,.18);stroke-width:.8;cursor:pointer;transition:stroke .15s}" +
      ".gvu-ring .gvu-outline{pointer-events:none}" +
      ".gvu-ring .gvu-outline path,.gvu-ring .gvu-outline circle{fill:none;stroke:#fff;stroke-width:2.2;stroke-linejoin:round}"
  );

  /* ---- reading Home Assistant ---- */
  function hass() {
    return HC.hass() || {};
  }
  function has(service) {
    var s = hass().services;
    return !!(s && s[DOMAIN] && s[DOMAIN][service]);
  }
  /* A service call whose answer the page waits for; callRaw shows a failure itself and gives nothing while the dashboard is offline. */
  function send(service, data, done) {
    var p = HC.callRaw(DOMAIN, service, data);
    if (p && p.then) p.then(done, function () {});
  }
  function name(id) {
    var a = HC.attrs(id) || {};
    return a.friendly_name || id;
  }
  function owned(id) {
    /* hass().entities, not HC.registry(): in Home Control 0.52.2 registry() is wired to the live-update registrar and returns nothing. */
    var e = ((HC.hass() || {}).entities || {})[id];
    return !!(e && e.platform === DOMAIN && id.indexOf("light.") === 0);
  }
  function note(body, text) {
    body.appendChild(HC.el("div", "gvu-note")).textContent = text;
  }
  function section(body, text, icon) {
    body.appendChild(HC.ui.sep(text, icon));
  }
  function grid(body) {
    return body.appendChild(HC.el("div", "ap-grid"));
  }
  /* A list from a service that answers, drawn when it arrives (a page may be closed by then). */
  function load(body, service, data, draw) {
    var wait = HC.el("div", "gvu-note");
    wait.textContent = HC.t("gvu_loading");
    body.appendChild(wait);
    HC.serviceResponse(DOMAIN, service, data || {}).then(
      function (result) {
        if (!body.isConnected) return;
        wait.remove();
        draw(result || {});
      },
      function (err) {
        /* Home Assistant's message says why (for example the cloud's request budget); fall back to ours. */
        if (body.isConnected) wait.textContent = (err && typeof err.message === "string" && err.message) || HC.t("gvu_failed");
      }
    );
  }
  function connection(info) {
    return HC.t(info.transport === "ble" ? "gvu_ble" : info.transport === "lan" ? "gvu_lan" : "gvu_offline");
  }
  function icon(info) {
    return info.ring ? "ceiling" : "strip";
  }

  /* The lights Govee Ultimate has, from list_lights; kept for the pages opened from the list. */
  var LIGHTS = {};

  /* ---- Settings → Govee: every light ---- */
  HC.registerPage(P.home, "gvu_title", "ceiling", function (body) {
    load(body, "list_lights", {}, function (result) {
      var lights = (result.lights || []).slice().sort(function (a, b) {
        return name(a.entity_id).localeCompare(name(b.entity_id));
      });
      if (!lights.length) return note(body, HC.t("gvu_none"));
      lights.forEach(function (info) {
        LIGHTS[info.entity_id] = info;
        body.appendChild(
          HC.row(icon(info), name(info.entity_id), {
            on: function () {
              return HC.isOn(info.entity_id);
            },
            sub: function () {
              return info.sku + " · " + connection(info);
            },
            tap: function () {
              HC.open(P.light + ":" + info.entity_id, true);
            },
          })
        );
      });
    });
  });
  HC.registerSettings({
    id: "govee_ultimate",
    title: "gvu_title",
    icon: "ceiling",
    page: P.home,
    keywords: "govee ultimate h60a6 effects ring",
    sub: function () {
      return HC.t("gvu_sub");
    },
    visible: function () {
      return HC.isAdmin && has("list_lights");
    },
  });

  /* ---- one light ---- */
  HC.registerPage(
    P.light,
    function (id) {
      return id ? name(id) : HC.t("gvu_light");
    },
    "ceiling",
    function (body, id) {
      if (!id || !owned(id)) return note(body, HC.t("gvu_failed"));
      function draw(info) {
        if (has("list_diy_scenes"))
          grid(body).appendChild(
            HC.row("gvu_cloud", HC.t("gvu_cloud"), {
              sub: function () {
                return HC.t("gvu_cloud_sub");
              },
              tap: function () {
                HC.open(P.cloud + ":" + id, true);
              },
            })
          );
        section(body, HC.t("gvu_status"), "info");
        var status = grid(body);
        status.appendChild(HC.row("info", HC.t("gvu_model"), { sub: function () { return info.sku; } }));
        status.appendChild(HC.row("syncring", HC.t("gvu_connection"), { sub: function () { return connection(info); } }));
        if (info.kind === "ble") status.appendChild(HC.row("info", HC.t("gvu_address"), { sub: function () { return info.address; } }));
        if (info.last_error) status.appendChild(HC.row("alert", HC.t("gvu_last_error"), { sub: function () { return info.last_error; } }));
        if (info.kind === "ble" && has("list_effects")) savedEffects(body);
      }
      if (LIGHTS[id]) return draw(LIGHTS[id]);
      load(body, "list_lights", {}, function (result) {
        var info = (result.lights || []).filter(function (l) {
          return l.entity_id === id;
        })[0];
        if (!info) return note(body, HC.t("gvu_failed"));
        LIGHTS[id] = info;
        draw(info);
      });
    }
  );

  /* ---- the saved effects (shared by every H60A6): they play from the light's popup, here they can be deleted ---- */
  function savedEffects(body) {
    section(body, HC.t("gvu_yours"), "edit");
    load(body, "list_effects", {}, function (fx) {
      var mine = Object.keys(fx.effects || {});
      if (!mine.length) return note(body, HC.t("gvu_yours_none"));
      var g = grid(body);
      mine.forEach(function (k) {
        var row = HC.row("gvu_sparkle", k, {
          action: {
            icon: function () {
              return "trash";
            },
            show: function () {
              return true;
            },
            label: HC.t("gvu_delete_effect"),
            fn: function () {
              HC.confirm(
                HC.t("gvu_delete_effect"),
                function () {
                  send("delete_effect", { name: k }, function () {
                    row.remove();
                    HC.toast(HC.t("gvu_deleted"));
                  });
                },
                HC.t("gvu_delete")
              );
            },
          },
        });
        g.appendChild(row);
      });
    });
  }

  /* ---- ring and centre of an H60A6 ---- */
  function hexRgb(hex) {
    return [1, 3, 5].map(function (i) {
      return parseInt(hex.slice(i, i + 2), 16);
    });
  }
  function rgbCss(rgb) {
    return rgb ? "rgb(" + rgb.join(",") + ")" : "#333";
  }
  /* The light's drawing canvas (drawing.py): cells 0-11 are the ring's wedges, 12-132 the centre panel as rings of 48, 36, 24 and 12
     cells around cell 132. Angles are degrees clockwise from the top; wedge w spans 30w-15 to 30w+15, and each panel ring's cells line up
     with the wedges: cell k of a ring of n cells starts at start + k * 360 / n (wedge w covers cells 4w-1..4w+2 of the 48-ring, 3w-1..3w+1 of
     the 36-ring, 2w-1..2w of the 24-ring and w of the 12-ring). Over Bluetooth the centre is one segment (12): a centre of several colours
     can only be shown as a picture. */
  var CELLS = 133,
    MIDDLE = 132,
    WEDGES = { first: 0, n: 12, outer: 100, inner: 86, start: -15 },
    PANEL = [
      { first: 12, n: 48, outer: 82, inner: 66, start: -7.5 },
      { first: 60, n: 36, outer: 66, inner: 50, start: -5 },
      { first: 96, n: 24, outer: 50, inner: 34, start: 0 },
      { first: 120, n: 12, outer: 34, inner: 18, start: -15 },
    ];
  function sectorPath(outer, inner, a0, a1) {
    function pt(rad, deg) {
      var a = ((deg - 90) * Math.PI) / 180;
      return (110 + rad * Math.cos(a)).toFixed(2) + " " + (110 + rad * Math.sin(a)).toFixed(2);
    }
    return "M" + pt(outer, a0) + "A" + outer + " " + outer + " 0 0 1 " + pt(outer, a1) + "L" + pt(inner, a1) + "A" + inner + " " + inner + " 0 0 0 " + pt(inner, a0) + "Z";
  }
  /* Every cell but the middle one as [cell, path]. */
  function canvasCells() {
    var out = [];
    [WEDGES].concat(PANEL).forEach(function (ring) {
      var step = 360 / ring.n;
      for (var k = 0; k < ring.n; k++) {
        var a0 = ring.start + k * step;
        out.push([ring.first + k, sectorPath(ring.outer, ring.inner, a0, a0 + step)]);
      }
    });
    return out;
  }
  function sameRgb(a, b) {
    return !!a && !!b && a[0] === b[0] && a[1] === b[1] && a[2] === b[2];
  }
  /* How to show a picture of the 133 cells: with the whole centre one colour, the plain segment colours (wedges 0-11 and the centre, 12),
     which leave the light in its colour mode; otherwise a still drawing of every cell, unknown cells off. */
  function ringPlan(picture) {
    var centre = picture[12],
      plain = true;
    for (var c = 12; c < CELLS; c++) if (!sameRgb(picture[c], centre)) plain = false;
    var groups = [];
    function add(cell, rgb, key) {
      var g = groups.filter(function (x) {
        return sameRgb(x.rgb, rgb);
      })[0];
      if (!g) groups.push((g = { rgb: rgb, cells: [] }));
      g.cells.push(key === undefined ? cell : key);
    }
    if (plain) {
      for (var w = 0; w < 12; w++) if (picture[w]) add(w, picture[w]);
      if (centre) add(12, centre);
      return {
        segments: groups.map(function (g) {
          return { segments: g.cells, rgb: g.rgb.slice() };
        }),
      };
    }
    var cells = {};
    for (var i = 0; i < CELLS; ) {
      var rgb = picture[i] || [0, 0, 0],
        j = i;
      while (j + 1 < CELLS && sameRgb(picture[j + 1] || [0, 0, 0], rgb)) j++;
      cells[i === j ? String(i) : i + "-" + j] = rgb.slice();
      i = j + 1;
    }
    return { drawing: { type: "drawing", layers: [{ cells: cells, motion: "static" }] } };
  }
  /* The ring painter belongs to the whole light (the one that lists the scenes), not to its centre or ring. */
  function hasRing(id) {
    var h = HC.hass() || {},
      e = (h.entities || {})[id],
      d = e && e.device_id ? (h.devices || {})[e.device_id] : null;
    return owned(id) && has("paint_ring") && !!d && /^H60A6/i.test(String(d.model || "")) && Array.isArray((HC.attrs(id) || {}).effect_list);
  }
  /* The light popup's style button of an H60A6 (a group of its centre panel and its ring, the ring a light made of a zone per wedge). */
  HC.registerLightStyle({
    applies: hasRing,
    icon: function () {
      return HC.icon("gvu_ring");
    },
    popup: ringPage,
    /* The ring's wedges are each a colour of their own, not points of one blended line. */
    blends: function () {
      return false;
    },
  });

  /* The last picture sent to a light, kept in this browser: a drawing cannot be read back from the light. */
  function savedPicture(id, picture) {
    var key = "gvu_picture:" + id;
    try {
      if (picture === undefined) {
        var raw = JSON.parse(window.localStorage.getItem(key) || "null");
        return Array.isArray(raw) && raw.length === CELLS ? raw : null;
      }
      if (picture) window.localStorage.setItem(key, JSON.stringify(picture));
      else window.localStorage.removeItem(key);
    } catch (err) {
      return null;
    }
    return null;
  }

  /* What the painter keeps for each light while the dashboard is open. The colour wheel replaces the painter's page while it is open and the
     painter is built again on the way back, so the painting happens here: `picture` is what the light shows, `target` the picture last sent,
     `undo` the pictures from before each visit to the wheel that painted (the last 20), `painted` that the visit under way painted. */
  var PAINTERS = {};
  var UNDO_LIMIT = 20;
  function painter(id) {
    if (!PAINTERS[id]) {
      var blank = [];
      for (var c = 0; c < CELLS; c++) blank.push(null);
      PAINTERS[id] = { selected: {}, colour: "#ff0000", undo: [], picture: blank, target: null, base: null, painted: false, sending: false, next: null, view: null };
    }
    return PAINTERS[id];
  }

  /* Shows a picture on the light: one upload at a time, and of the pictures asked for meanwhile only the newest (a colour picked again before
     the light took the last one). `done` runs once the light took it; a picture the light refused, or one that was never sent (the dashboard
     offline), leaves `picture` as it was. */
  function showOn(id, kept, next, done) {
    kept.target = next;
    kept.next = { picture: next, done: done };
    if (kept.sending) return;
    kept.sending = true;
    (function run() {
      var job = kept.next;
      kept.next = null;
      if (!job) {
        kept.sending = false;
        kept.target = null;
        return;
      }
      var plan = ringPlan(job.picture),
        p = plan.drawing
          ? HC.callRaw(DOMAIN, "play_effect", { entity_id: id, definition: plan.drawing })
          : HC.callRaw(DOMAIN, "paint_ring", { entity_id: id, colours: plan.segments });
      if (!p || !p.then) return run();
      /* Settled: with nothing newer waiting, the page shows what the light has, not what was on its way. */
      function settled() {
        if (!kept.next) kept.target = null;
        if (kept.view) kept.view();
      }
      p.then(
        function () {
          kept.picture = job.picture;
          savedPicture(id, plan.drawing ? job.picture : null);
          job.done();
          settled();
        },
        settled
      ).then(run);
    })();
  }

  /* A colour picked on the wheel: the selected cells take it on the light at once. The first one the light takes on a visit to the wheel makes
     the picture from before that visit the one Undo goes back to. */
  function paintSelected(id, kept, hex) {
    var cells = Object.keys(kept.selected).map(Number);
    if (!cells.length) return HC.toast(HC.t("gvu_nothing_selected"));
    var rgb = hexRgb(hex),
      next = (kept.target || kept.picture).slice();
    cells.forEach(function (c) {
      next[c] = rgb;
    });
    if (!kept.painted) {
      kept.painted = true;
      kept.base = kept.picture;
    }
    showOn(id, kept, next, function () {
      /* A picture the light never reported (its read failed) cannot be gone back to. */
      if (kept.base && kept.base.some(Boolean)) kept.undo.push(kept.base);
      if (kept.undo.length > UNDO_LIMIT) kept.undo.shift();
      kept.base = null;
    });
  }

  function ringPage(body, id) {
    if (!id || !owned(id)) return note(body, HC.t("gvu_failed"));
    section(body, HC.t("gvu_ring"), "gvu_ring");
    note(body, HC.t("gvu_ring_help"));
    var NS = "http://www.w3.org/2000/svg",
      kept = painter(id),
      selected = kept.selected,
      svg = document.createElementNS(NS, "svg"),
      cellLayer = document.createElementNS(NS, "g"),
      outlineLayer = document.createElementNS(NS, "g"),
      parts = {},
      outlines = {},
      picture = kept.target || kept.picture;
    /* Back from the wheel after painting: the next area starts from nothing selected. */
    if (kept.painted) {
      kept.painted = false;
      Object.keys(selected).forEach(function (c) {
        delete selected[c];
      });
    }
    svg.setAttribute("viewBox", "0 0 220 220");
    /* "touch": Home Control's popup does not take a drag that starts on the canvas as a swipe to close it. */
    svg.setAttribute("class", "gvu-ring touch");
    svg.setAttribute("role", "group");
    /* A selected cell's outline is drawn above every cell, so the cells drawn after it do not cover part of it. */
    outlineLayer.setAttribute("class", "gvu-outline");
    outlineLayer.setAttribute("aria-hidden", "true");
    svg.appendChild(cellLayer);
    svg.appendChild(outlineLayer);
    function part(cell, tag, shape) {
      var el = document.createElementNS(NS, tag),
        line = document.createElementNS(NS, tag);
      Object.keys(shape).forEach(function (k) {
        el.setAttribute(k, shape[k]);
        line.setAttribute(k, shape[k]);
      });
      el.setAttribute("fill", "#333");
      el.setAttribute("data-cell", String(cell));
      el.setAttribute("role", "checkbox");
      el.setAttribute("aria-checked", "false");
      el.setAttribute("aria-label", cell < 12 ? HC.t("gvu_ring") + " " + (cell + 1) : HC.t("gvu_centre_cell") + " " + (cell - 11));
      line.setAttribute("visibility", "hidden");
      cellLayer.appendChild(el);
      outlineLayer.appendChild(line);
      parts[cell] = el;
      outlines[cell] = line;
    }
    canvasCells().forEach(function (c) {
      part(c[0], "path", { d: c[1] });
    });
    part(MIDDLE, "circle", { cx: "110", cy: "110", r: "18" });
    function paintSelection() {
      Object.keys(parts).forEach(function (k) {
        outlines[k].setAttribute("visibility", selected[k] ? "visible" : "hidden");
        parts[k].setAttribute("aria-checked", selected[k] ? "true" : "false");
      });
    }
    function paintPicture() {
      Object.keys(parts).forEach(function (k) {
        parts[k].setAttribute("fill", rgbCss(picture[k]));
      });
    }
    function select(from, on) {
      for (var c = from; c < CELLS; c++) {
        if (on) selected[c] = true;
        else delete selected[c];
      }
      paintSelection();
    }
    /* A press selects (or, on a selected cell, unselects) the cell under it, and dragging does the same to every cell it passes. */
    var dragging = null;
    function cellAt(e) {
      var el = document.elementFromPoint(e.clientX, e.clientY),
        cell = el && el.getAttribute ? el.getAttribute("data-cell") : null;
      return cell !== null && parts[cell] === el ? cell : null;
    }
    svg.addEventListener("pointerdown", function (e) {
      var cell = cellAt(e);
      if (cell === null) return;
      dragging = !selected[cell];
      if (dragging) selected[cell] = true;
      else delete selected[cell];
      paintSelection();
      if (svg.setPointerCapture) svg.setPointerCapture(e.pointerId);
    });
    svg.addEventListener("pointermove", function (e) {
      if (dragging === null) return;
      var cell = cellAt(e);
      if (cell === null || !!selected[cell] === dragging) return;
      if (dragging) selected[cell] = true;
      else delete selected[cell];
      paintSelection();
    });
    ["pointerup", "pointercancel"].forEach(function (type) {
      svg.addEventListener(type, function () {
        dragging = null;
      });
    });
    body.appendChild(svg);
    paintSelection();
    var state = HC.el("div", "gvu-note");
    body.appendChild(state);

    /* The dashboard's one colour picker. The colour it gives, when the finger leaves the wheel's marker or the brightness, is painted on the
       selected cells; its "default colour" has no meaning here and paints nothing. */
    if (HC.ui && typeof HC.ui.colorButton === "function")
      body.appendChild(
        HC.ui.colorButton(
          HC.t("gvu_colour"),
          function () {
            return kept.colour;
          },
          function (hex) {
            if (!hex) return;
            kept.colour = hex;
            paintSelected(id, kept, hex);
          }
        )
      );
    else note(body, HC.t("gvu_needs_hc"));

    var actions = grid(body);
    actions.appendChild(
      HC.row("check", HC.t("gvu_select_all"), {
        tap: function () {
          select(0, true);
        },
      })
    );
    actions.appendChild(
      HC.row("check", HC.t("gvu_select_centre"), {
        tap: function () {
          select(12, true);
        },
      })
    );
    actions.appendChild(
      HC.row("close", HC.t("gvu_select_none"), {
        tap: function () {
          select(0, false);
        },
      })
    );
    var undoRow = HC.row("undo", HC.t("gvu_undo"), {
      tap: function () {
        if (!kept.undo.length) return;
        showOn(id, kept, kept.undo[kept.undo.length - 1], function () {
          kept.undo.pop();
          HC.toast(HC.t("gvu_undone"));
        });
      },
    });
    function showUndo() {
      undoRow.style.display = kept.undo.length ? "" : "none";
    }
    showUndo();
    actions.appendChild(undoRow);
    /* This page shows what the light takes from now on (the page built last: an earlier one is gone). */
    kept.view = function () {
      if (!body.isConnected) return;
      picture = kept.target || kept.picture;
      paintPicture();
      showUndo();
    };
    paintPicture();

    /* While a picture is on its way the light is not read: it would show the one before. */
    if (kept.sending) return;
    HC.serviceResponse(DOMAIN, "read_ring", { entity_id: id }).then(
      function (ring) {
        if (!body.isConnected || !ring || kept.sending) return;
        var saved = ring.scene ? savedPicture(id) : null,
          read = [];
        for (var c = 0; c < CELLS; c++) read.push(null);
        if (saved) read = saved;
        else
          (ring.segments || []).forEach(function (s) {
            if (!s.rgb) return;
            if (s.index < 12) read[s.index] = s.rgb;
            else if (s.index === 12) for (var k = 12; k < CELLS; k++) read[k] = s.rgb;
          });
        kept.picture = picture = read;
        paintPicture();
        state.textContent = !ring.on ? HC.t("gvu_ring_off") : ring.scene && !saved ? HC.t("gvu_ring_effect") : "";
      },
      function () {
        if (body.isConnected) state.textContent = HC.t("gvu_failed");
      }
    );
  }

  /* ---- the Govee account's scenes for a light (cloud, needs the API key) ---- */
  HC.registerPage(P.cloud, "gvu_cloud", "gvu_cloud", function (body, id) {
    if (!id || !owned(id)) return note(body, HC.t("gvu_failed"));
    function rows(title, list, service) {
      if (!list || !list.length) return 0;
      section(body, HC.t(title), "gvu_cloud");
      var g = grid(body);
      list.forEach(function (scene) {
        g.appendChild(
          HC.row("gvu_sparkle", scene, {
            tap: function () {
              send(service, { entity_id: id, scene: scene, confirm: true }, function () {
                HC.toast(HC.t("gvu_started"));
              });
            },
          })
        );
      });
      return list.length;
    }
    load(body, "list_diy_scenes", { entity_id: id }, function (diy) {
      /* Govee's own scenes are not listed: they play over Bluetooth from the light's popup. */
      var shown = rows("gvu_diy", diy.scenes, "play_diy_scene");
      if (!has("cloud_capabilities")) {
        if (!shown) note(body, HC.t("gvu_cloud_none"));
        return;
      }
      /* Govee Ultimate refuses a second cloud request within 2 s of the last one (its request budget), so the second list waits. */
      setTimeout(function () {
        if (!body.isConnected) return;
        load(body, "cloud_capabilities", { entity_id: id }, function (caps) {
          shown += rows("gvu_snapshots", caps.snapshots, "play_cloud_snapshot");
          if (!shown) note(body, HC.t("gvu_cloud_none"));
        });
      }, 2500);
    });
  });
})();
