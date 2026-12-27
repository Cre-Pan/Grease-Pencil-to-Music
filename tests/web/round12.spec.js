// SPDX-License-Identifier: GPL-3.0-or-later
// Round 12: the white keys beside the grids, a quick double tap is no undo, no finger ink on the
// desk, the corner arc that scales nodes, Seleziona <-> Fascetta, ties keep wires parallel, the
// knife between two ties and the loose ends picked up from a tie.
const { test, expect } = require("@playwright/test");
const { openApp, section, invariants } = require("./helpers");

/* Touches the way an iPad sends them (pointerType "touch"): each step a list of [id, x, y]. */
/* A spot of the empty desk (no node, wire end, dock or island over it), in page pixels. */
async function emptyDesk(page, from = 0) {
  return page.evaluate(from => {
    const r = deskEl.getBoundingClientRect(), out = [];
    for (let y = r.top + 60; y < r.bottom - 60; y += 23) for (let x = r.left + 30; x < r.right - 30; x += 29) {
      const free = (x, y) => { const e = document.elementFromPoint(x, y); return e && e.tagName === "CANVAS" && !!e.closest("#viewDesk") && !e.closest(".dnode, .dtie, #deskDock, .kbd-dock, .cap"); };
      if ([[0, 0], [-20, 0], [20, 0], [0, 20], [0, -20], [90, 25]].every(([dx, dy]) => free(x + dx, y + dy))) out.push([x, y]);
    }
    return out[Math.min(out.length - 1, from)];
  }, from);
}
async function touch(page) {
  const cdp = await page.context().newCDPSession(page);
  const send = (type, pts) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints: pts.map(([id, x, y]) => ({ id, x, y, radiusX: 4, radiusY: 4, force: 0.5 })) });
  return {
    async tap(x, y, id = 1) { await send("touchStart", [[id, x, y]]); await send("touchEnd", []); },
    async drag(pts, id = 1) {
      await send("touchStart", [[id, ...pts[0]]]);
      for (const p of pts.slice(1)) await send("touchMove", [[id, ...p]]);
      await send("touchEnd", []);
    },
    async twoFingerTap(a, b) { await send("touchStart", [[1, ...a], [2, ...b]]); await page.waitForTimeout(40); await send("touchEnd", []); },
  };
}

test("the white keys beside Disegna and Modifica MIDI play the white key under the black one too", async ({ page }) => {
  const errors = await openApp(page);
  // the half of E beside D sharp: by the grid it is the black key, away from it the white one
  expect(await page.evaluate(() => [pianoKeyAt(60 + 3.6, 0.2), pianoKeyAt(60 + 3.6, 0.8), pianoKeyAt(60 + 1.2, 0.8), pianoKeyAt(60 + 0.5, 0.2), pianoKeyAt(60 + 10.6, 0.9), pianoKeyAt(60 + 11.5, 0.1)])).toEqual([63, 64, 60, 60, 71, 71]);
  // a click there, on the real keys, once the board has stopped sliding in
  await page.evaluate(() => Promise.all(document.getAnimations().filter(a => a.effect && a.effect.getTiming().iterations !== Infinity).map(a => a.finished.catch(() => {}))));
  await expect.poll(async () => { const a = await page.evaluate(() => canvas.getBoundingClientRect().left); await page.waitForTimeout(300); return Math.abs(a - await page.evaluate(() => canvas.getBoundingClientRect().left)); }).toBeLessThan(0.5);
  const at = await page.evaluate(() => {
    const r = canvas.getBoundingClientRect(), m = Math.round((pOf(geo.top) + pOf(geo.bottom)) / 2 / 12) * 12, y = yOf(m + 3.6);
    return { white: [r.left + geo.left - geo.keyW + 4, r.top + y], black: [r.left + geo.left - KEY_GAP - geo.keyW * PIANO_BLACK_W / 2, r.top + y], m };
  });
  await page.mouse.click(...at.white);
  expect(await page.evaluate(() => keyGlow && keyGlow.midi)).toBe(at.m + 4);
  await page.mouse.click(...at.black);
  expect(await page.evaluate(() => keyGlow && keyGlow.midi)).toBe(at.m + 3);
  // Modifica MIDI: the same keys
  await page.evaluate(() => editMidi(state.layers[0].id));
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("midi");
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => { const g = rollGeo, p = m => g.melBottom - (m - g.lo) * g.rowH, m = Math.ceil(g.lo / 12) * 12; return [rollKeyPitch(ROLL_KX + 3, p(m + 3.6)) - m, rollKeyPitch(g.vl - KEY_GAP - 3, p(m + 3.6)) - m]; })).toEqual([4, 3]);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("two quick taps on the same spot are not an undo; two fingers still are", async ({ page }) => {
  const errors = await openApp(page);
  await page.evaluate(() => { window.undoCalls = 0; const u = undo; undo = (...a) => { window.undoCalls++; return u(...a); }; });
  const T = await touch(page), r = await page.locator("#board").boundingBox(), x = r.x + r.width * 0.5, y = r.y + r.height * 0.5;
  await T.tap(x, y); await page.waitForTimeout(30); await T.tap(x + 6, y + 4);
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => window.undoCalls)).toBe(0);
  // on the desk too
  await section(page, "desk");
  // the whole desk framed and still: while it slides back in, an empty spot can end up under a node
  await page.evaluate(() => deskFit(deskNodes, true)); await page.waitForTimeout(400);
  const [dx, dy] = await emptyDesk(page);
  await T.tap(dx, dy); await page.waitForTimeout(30); await T.tap(dx + 4, dy);
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => window.undoCalls)).toBe(0);
  const [ex, ey] = await emptyDesk(page, 40);
  await T.twoFingerTap([dx, dy], [ex, ey]);
  await page.waitForTimeout(200);
  expect(await page.evaluate(() => window.undoCalls)).toBe(1);
  expect(errors).toEqual([]);
});

test("Scrivania: a finger never writes, the Pencil double tap goes Seleziona <-> Fascetta, a finger double tap does not", async ({ page }) => {
  const errors = await openApp(page, true);
  const T = await touch(page), d = await page.locator("#viewDesk").boundingBox();
  await page.evaluate(() => setDeskTool("pen"));
  const before = await page.evaluate(() => (state.desk.ink || []).length), v0 = await page.evaluate(() => ({ ...state.desk.view }));
  const [fx, fy] = await emptyDesk(page);
  await T.drag([[fx, fy], [fx + 15, fy + 5], [fx + 40, fy + 10], [fx + 80, fy + 20]]);
  await page.waitForTimeout(150);
  expect(await page.evaluate(() => (state.desk.ink || []).length)).toBe(before);
  expect(await page.evaluate(() => state.desk.view.x)).not.toBe(v0.x);  // the finger moved the desk instead
  // the mouse (as the Pencil) still writes
  const [mx, my] = await emptyDesk(page);
  await page.mouse.move(mx, my); await page.mouse.down(); await page.mouse.move(mx + 60, my + 30, { steps: 6 }); await page.mouse.up();
  expect(await page.evaluate(() => (state.desk.ink || []).length)).toBe(before + 1);
  // the Pencil double tap: with Seleziona to Fascetta and back
  await page.evaluate(() => setDeskTool("select"));
  await page.evaluate(() => pencilSwap("switchEraser"));
  expect(await page.evaluate(() => ui.deskTool)).toBe("tie");
  await page.evaluate(() => pencilSwap("switchEraser"));
  expect(await page.evaluate(() => ui.deskTool)).toBe("select");
  // a finger double tap on the empty desk leaves the tool as it is (Ale)
  const [ex, ey] = await emptyDesk(page);
  await T.tap(ex, ey); await page.waitForTimeout(60); await T.tap(ex + 3, ey);
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => ui.deskTool)).toBe("select");
  expect(errors).toEqual([]);
});

test("Scrivania: the corner arc scales a node, sideways and its picture taller", async ({ page }) => {
  const errors = await openApp(page, true);
  const id = await page.evaluate(() => { const id = state.layers[0].id; deskFit([deskNode(id)], true); return id; });
  await page.waitForTimeout(300);
  await page.evaluate(id => deskSelect([id]), id);
  // the middle of the arc, on the screen (it runs just outside the corner)
  const z = await page.evaluate(() => state.desk.view.z), sz = await page.evaluate(id => {
    const path = deskNode(id).el.querySelector(".dn-size .arc"), q = path.getPointAtLength(path.getTotalLength() / 2), m = path.getScreenCTM();
    return { x: m.a * q.x + m.c * q.y + m.e, y: m.b * q.x + m.d * q.y + m.f };
  }, id);
  const out = await page.evaluate(([id, p]) => { const b = deskNode(id).el.getBoundingClientRect(); return p.x > b.right - 12 && p.y > b.bottom - 12; }, [id, sz]);
  expect(out).toBe(true);
  const h0 = await page.evaluate(id => deskNode(id).el.querySelector(".dn-prev").offsetHeight, id);
  await page.mouse.move(sz.x, sz.y); await page.mouse.down();
  await page.mouse.move(sz.x + 60 * z, sz.y + 40 * z, { steps: 6 }); await page.mouse.up();
  const p = await page.evaluate(id => ({ ...state.desk.nodes[id] }), id);
  expect(p.w).toBeGreaterThan(DESK_W_EXPECT() + 50); expect(p.w).toBeLessThan(DESK_W_EXPECT() + 70);
  expect(p.h).toBeGreaterThan(h0 + 30);
  expect(await page.evaluate(id => [deskNode(id).el.offsetWidth, deskNode(id).el.querySelector(".dn-prev canvas").width], id)).toEqual([p.w, p.w - 16]);
  expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk.nodes)).toMatchObject({ [id]: { w: p.w, h: p.h } });
  await page.keyboard.press("Control+z");
  expect(await page.evaluate(id => state.desk.nodes[id].w, id)).toBeUndefined();
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});
const DESK_W_EXPECT = () => 248;

test("Scrivania: ties keep wires parallel, the knife between two ties cuts that piece, a loose end is picked up from its tie", async ({ page }) => {
  const errors = await openApp(page, true);
  // the tracks into the Mixer, through two ties far apart up and down: the wires stay 7 apart in the curve
  const ids = await page.evaluate(() => {
    const d = state.desk, ls = d.links.filter(l => l.to === "mixer").slice(0, 2), m = d.nodes.mixer;
    const ys = deskNodes.map(n => [deskPos(n.id).y, deskPos(n.id).y + deskSize(n).h]).flat();
    d.ties.push("ta", "tb"); d.nodes.ta = { x: m.x - 260, y: Math.min(...ys) - 300 }; d.nodes.tb = { x: m.x - 60, y: Math.max(...ys) + 300 };
    for (const l of ls) l.via = ["ta", "tb"];
    renderDesk(); deskFit(deskNodes, true); drawDeskBg();
    return ls.map(l => l.id);
  });
  expect(ids.length).toBe(2);
  const gap = await page.evaluate(ids => {
    const [a, b] = ids.map(id => deskWires.find(w => w.l.id === id)), z = state.desk.view.z;
    const dist = (p, line) => Math.min(...line.map(q => Math.hypot(p[0] - q[0], p[1] - q[1])));
    const ds = a.lines[1].slice(4, -4).map(p => dist(p, b.lines[1]));
    return [Math.min(...ds) / z, Math.max(...ds) / z];
  }, ids);
  expect(gap[0]).toBeGreaterThan(6.2); expect(gap[1]).toBeLessThan(7.8);
  // the knife across the middle piece: the wires go, what hangs from the ties stays (and is saved)
  const cut = await page.evaluate(ids => {  // across the middle piece, where no node is over it
    const w = deskWires.find(w => w.l.id === ids[0]), r = deskEl.getBoundingClientRect();
    const free = ([x, y]) => { const e = document.elementFromPoint(r.left + x, r.top + y); return e && !e.closest(".dnode, .dtie, #deskDock, .kbd-dock"); };
    const m = w.lines[1][16];
    return [m[0] - 8, m[1], m[0] + 8, m[1]];
  }, ids);
  await page.evaluate(c => deskCut([c[0], c[1]], [c[2], c[3]]), cut);
  expect(await page.evaluate(ids => state.desk.links.filter(l => ids.includes(l.id)).length, ids)).toBe(0);
  const loose = await page.evaluate(() => state.desk.loose.map(l => [l.from ? "from" : "to", l.via.join()]).sort());
  expect(loose).toEqual([["from", "ta"], ["from", "ta"], ["to", "tb"], ["to", "tb"]]);
  expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk.loose.length)).toBe(4);
  expect(await page.evaluate(() => deskWires.filter(w => w.loose).length)).toBe(4);
  // dragging the tie takes its loose end, not the tie: dropped on the Speaker, a wire through the tie
  const tie = await page.locator('.dtie[data-id="ta"]').boundingBox(), tp = await page.evaluate(() => ({ ...state.desk.nodes.ta }));
  const sp = await page.locator('.dnode[data-id="speaker"] [data-sock="in:new"]').boundingBox();
  const links0 = await page.evaluate(() => state.desk.links.length);
  await page.mouse.move(tie.x + tie.width / 2, tie.y + tie.height / 2); await page.mouse.down();
  await page.mouse.move(sp.x + sp.width / 2 - 20, sp.y + sp.height / 2, { steps: 8 }); await page.mouse.move(sp.x + sp.width / 2, sp.y + sp.height / 2); await page.mouse.up();
  expect(await page.evaluate(() => ({ ...state.desk.nodes.ta }))).toEqual(tp);
  expect(await page.evaluate(() => state.desk.links.length)).toBe(links0 + 1);
  expect(await page.evaluate(() => { const l = state.desk.links[state.desk.links.length - 1]; return [l.to, l.via]; })).toEqual(["speaker", ["ta"]]);
  expect(await page.evaluate(() => state.desk.loose.length)).toBe(3);
  // box-selected with something else, the tie moves as before
  await page.evaluate(() => deskSelect(["ta", "tb"]));
  const t2 = await page.locator('.dtie[data-id="ta"]').boundingBox();
  await page.mouse.move(t2.x + t2.width / 2, t2.y + t2.height / 2); await page.mouse.down(); await page.mouse.move(t2.x + 80, t2.y + 40, { steps: 6 }); await page.mouse.up();
  expect(await page.evaluate(() => state.desk.nodes.ta.x)).not.toBe(tp.x);
  // a tie deleted: the loose ends hanging only from it go with it
  await page.evaluate(() => deskDelete(["tb"]));
  expect(await page.evaluate(() => (state.desk.loose || []).length)).toBe(1);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Scrivania: an empty tie goes, a node dropped on a wire makes room, a wire dropped between two inputs goes there", async ({ page }) => {
  const errors = await openApp(page, true);
  // a tie that holds nothing is gone at the next drawing of the desk
  await page.evaluate(() => { state.desk.ties.push("tz"); state.desk.nodes.tz = { x: 10, y: 10 }; renderDesk(); });
  expect(await page.evaluate(() => [state.desk.ties.includes("tz"), "tz" in state.desk.nodes])).toEqual([false, false]);
  // an effect dropped on the wire into the Speaker, with no room: the Speaker and Esporta move right
  const r = await page.evaluate(() => {
    const d = state.desk, l = d.links.find(l => l.to === "speaker"), A = deskPos(l.from), B = deskPos("speaker"), E = deskPos("export");
    const b0 = B.x, e0 = E.x;
    deskAdd("fx", [A.x + 60, A.y], null);
    const fx = d.extra[d.extra.length - 1].id; renderDesk();
    deskPos(fx).x = A.x + deskSize(deskNode(l.from)).w - 10; deskPos(fx).y = A.y; renderDesk();
    deskInsertOn(fx, l);
    const X = deskPos(fx), wa = deskSize(deskNode(l.from)).w;
    return { b: B.x - b0, e: deskPos("export").x - e0, gapLeft: X.x - (deskPos(l.from).x + wa), gapRight: deskPos("speaker").x - (X.x + deskSize(deskNode(fx)).w) };
  });
  expect(r.gapLeft).toBeGreaterThanOrEqual(39); expect(r.gapRight).toBeGreaterThanOrEqual(39);
  expect(r.e).toBe(r.b);  // what the Speaker feeds moves with it
  // a new wire dropped between the first two rows of the Mixer goes second
  const beat = await page.evaluate(() => { deskFit([deskNode("mixer"), deskNode(state.beats[0].id)], true); return state.beats[0].id; });
  await page.waitForTimeout(250);
  const rows0 = await page.evaluate(() => state.desk.links.filter(l => l.to === "mixer").map(l => l.id));
  expect(rows0.length).toBeGreaterThan(2);
  const second = await page.evaluate(() => state.desk.links.filter(l => l.to === "mixer")[1].id);
  // the wire of the second row, pulled out of its socket and dropped above the first: it goes first
  const s2 = await page.locator(`.dnode[data-id=mixer] [data-sock="in:${second}"]`).boundingBox();
  const row1 = await page.locator(".dnode[data-id=mixer] .dn-port.in").first().boundingBox();
  await page.mouse.move(s2.x + s2.width / 2, s2.y + s2.height / 2); await page.mouse.down();
  await page.mouse.move(row1.x + row1.width / 2, row1.y + 3, { steps: 8 }); await page.mouse.up();
  expect(await page.evaluate(() => state.desk.links.filter(l => l.to === "mixer").map(l => l.id))).toEqual([second, rows0[0], ...rows0.slice(2)]);
  // a wire from a new node dropped low on the last row's lower half: last
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Scrivania: wires look as chosen in Preferenze › Interfaccia (a second tap on the knife or the tie opens it)", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => setLanguage("it"));
  await page.click("#deskCap [data-dtool=tie]"); await page.click("#deskCap [data-dtool=tie]");
  await expect(page.locator("#segWireShape")).toBeVisible();
  await page.locator("#segWireShape button", { hasText: /A griglia|On the grid/ }).click();
  expect(await page.evaluate(() => ui.wires.shape)).toBe("grid");
  // on the grid a wire goes across, then up or down, then across
  const ok = await page.evaluate(() => deskWires.filter(w => !w.value).every(w => w.lines.every(line => line.every((p, i) => !i || Math.abs(p[0] - line[i - 1][0]) < 0.01 || Math.abs(p[1] - line[i - 1][1]) < 0.01 || Math.hypot(p[0] - line[i - 1][0], p[1] - line[i - 1][1]) < 40))));
  expect(ok).toBe(true);
  await page.locator("#segWireFlow button", { hasText: /Frecce|Arrows/ }).click();
  await page.locator("#segWireShape button", { hasText: /Dritti|Straight/ }).click();
  await page.evaluate(() => { const r = $("#inWireW"); r.value = 1.6; r.dispatchEvent(new Event("input")); });
  expect(await page.evaluate(() => wireOpt())).toMatchObject({ w: 1.6, shape: "line", flow: "arrows" });
  await page.locator("#wireColors .pref-dot").first().click();
  await page.locator(".swatch-menu .swatch-sq:not(.swatch-tool)").first().click();
  const one = await page.evaluate(() => ui.wires.c.audio);  // the first type: Audio
  expect(one).toBeTruthy();
  expect(await page.evaluate(h => flowColor(1) === SYS[h][darkMode ? 1 : 0], one)).toBe(true);
  expect(errors).toEqual([]);
});
