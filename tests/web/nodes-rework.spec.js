// SPDX-License-Identifier: GPL-3.0-or-later
// Traccia with its levels and the Strumento node, the math nodes Inverti and Trasla, Sabbia (its
// inputs, colours, Video out, its buttons under a finger), Voce (Canto/Parlato first, its word
// blocks), the MIDI pen that stretches one note, Esporta without its menu and the picture of the
// nodes, no tool change on a double tap of the empty desk.
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

async function touch(page) {
  const cdp = await page.context().newCDPSession(page);
  const send = (type, pts) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints: pts.map(([id, x, y]) => ({ id, x, y, radiusX: 4, radiusY: 4, force: 0.5 })) });
  return { async tap(x, y, id = 1) { await send("touchStart", [[id, x, y]]); await send("touchEnd", []); } };
}
const sockAt = (page, node, key) => page.evaluate(([node, key]) => { const s = document.querySelector(`.dnode[data-id="${node}"] .dn-sock[data-sock="${key}"]`); const r = s.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }, [node, key]);
async function dragMouse(page, a, b) {
  await page.mouse.move(...a); await page.mouse.down();
  for (let k = 1; k <= 10; k++) await page.mouse.move(a[0] + (b[0] - a[0]) * k / 10, a[1] + (b[1] - a[1]) * k / 10);
  await page.mouse.up(); await page.waitForTimeout(150);
}

test("Traccia: one level per instrument; a Strumento wired in changes its instrument and colour", async ({ page }) => {
  const errors = await openApp(page, true);
  const id = await page.evaluate(() => {
    const l = state.layers[0];
    state.strokes = state.strokes.filter(s => s.layer !== l.id);
    for (const [inst, m] of [["PIANO", 60], ["FLUTE", 67], ["PIANO", 64]]) state.strokes.push(makeStroke(l.id, inst, [[0.5, m + 0.5, 0.5, 0], [1.5, m + 0.5, 0.5, 100]], 0.6, 1, state.bpm));
    Object.assign(deskPos(l.id), { x: 6000, y: 6000 });  // away from the others (their nodes are wider now)
    changed({ ink: true }); renderDesk(); deskFit([deskNode(l.id)], true);
    return l.id;
  });
  await page.waitForTimeout(300);
  expect(await page.evaluate(id => trackLevels(state.layers.find(l => l.id === id)).map(v => v.inst), id)).toEqual(["PIANO", "FLUTE"]);
  await expect(page.locator(`.dnode[data-id="${id}"] .dn-level`)).toHaveCount(2);
  // a Strumento: drag from the empty Strumento socket of a level into the empty desk makes one, wired
  const lv = await page.evaluate(id => state.layers.find(l => l.id === id).levels[1].id, id);
  const a = await sockAt(page, id, "in:lv:" + lv);
  await dragMouse(page, a, [a[0] - 260, a[1] + 40]);
  const inst = await page.evaluate(() => state.desk.extra.find(x => x.kind === "inst"));
  expect(inst.inst).toBe("FLUTE");
  expect(await page.evaluate(([i, id, lv]) => state.desk.links.some(l => l.out === "i" && l.from === i && l.to === id && l.port === lv), [inst.id, id, lv])).toBe(true);
  // its instrument and colour go to the level and its strokes
  await page.evaluate(i => { const x = state.desk.extra.find(e => e.id === i); x.inst = "CLARINET"; x.color = "red"; instNodeApply(x); changed({ ink: true }); renderDesk(); }, inst.id);
  expect(await page.evaluate(id => state.strokes.filter(s => s.layer === id).map(s => s.inst).sort(), id)).toEqual(["CLARINET", "PIANO", "PIANO"]);
  expect(await page.evaluate(id => strokeTint(state.strokes.find(s => s.layer === id && s.inst === "CLARINET")), id)).toBe(await page.evaluate(() => SYS.red[darkMode ? 1 : 0]));
  // a muted level is not heard, the others are
  await page.evaluate(id => { const l = state.layers.find(y => y.id === id); l.levels.find(v => v.inst === "PIANO").muted = true; }, id);
  const voices = await page.evaluate(id => { const v = []; interpretLayer(state.layers.find(l => l.id === id), v, []); return v.map(q => q.inst); }, id);
  expect(voices.every(i => i === "CLARINET")).toBe(true);
  // the picture: Disegno / MIDI
  await page.locator(`.dnode[data-id="${id}"] .dn-vswitch button[data-v="midi"]`).click();
  expect(await page.evaluate(id => deskPos(id).v, id)).toBe("midi");
  // saved and loaded, the levels and the wire stay
  const again = await page.evaluate(() => { const s = sanitize(JSON.parse(JSON.stringify(state))); return [s.layers[0].levels.length, s.desk.links.filter(l => l.out === "i").length]; });
  expect(again).toEqual([2, 1]);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Inverti turns an Oscillatore upside down, Trasla moves it later; both drive a number", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(() => {
    deskAdd("lfo", [0, 0]); const lfo = state.desk.extra[state.desk.extra.length - 1];
    lfo.set = { rate: 1, depth: 1, shape: 0, rand: 0 };
    deskAdd("inv", [300, 0]); const inv = state.desk.extra[state.desk.extra.length - 1];
    deskAdd("shift", [300, 200]); const sh = state.desk.extra[state.desk.extra.length - 1];
    sh.set = { delay: 1, offset: 0 };
    const d = deskGraph();
    d.links.push({ id: newId("w"), from: lfo.id, out: "o", to: inv.id, param: "f:" + inv.id + ":in" });
    d.links.push({ id: newId("w"), from: lfo.id, out: "o", to: sh.id, param: "f:" + sh.id + ":in" });
    const tr = state.layers[0].id;
    d.links.push({ id: newId("w"), from: inv.id, out: "o", to: tr, param: "v:" + tr });
    changed(); renderDesk();
    const fs = [0.1, 0.3, 0.6];
    return {
      inv: fs.map(f => valueSig(inv, f)[1] + lfoAt(lfo, f)),
      shift: fs.map(f => valueSig(sh, f)[1] - lfoAt(lfo, f - 1 / loopBeats())),
      vol: paramFn("v:" + tr, 0.5)(0.25), lfoAt: lfoAt(lfo, 0.25),
      kinds: sanitize(JSON.parse(JSON.stringify(state))).desk.extra.map(x => x.kind),
    };
  });
  for (const v of r.inv) expect(Math.abs(v)).toBeLessThan(1e-9);
  for (const v of r.shift) expect(Math.abs(v)).toBeLessThan(1e-9);
  expect(r.vol).toBeCloseTo(Math.min(1, Math.max(0, 0.5 - r.lfoAt / 2)), 5);
  expect(r.kinds).toEqual(expect.arrayContaining(["inv", "shift", "lfo"]));
  // an Oscillatore can drive the numbers of another value node (its socket)
  const shapeDriven = await page.evaluate(() => { const lfo = state.desk.extra.find(x => x.kind === "lfo"), sh = state.desk.extra.find(x => x.kind === "shift"); deskGraph().links.push({ id: newId("w"), from: lfo.id, out: "o", to: sh.id, param: "f:" + sh.id + ":offset" }); changed(); renderDesk(); return !!document.querySelector(`.dnode[data-id="${sh.id}"] .dn-sock[data-sock="pin:f:${sh.id}:offset"]`) && paramMaybe(sh.id); });
  expect(shapeDriven).toBe(true);
  expect(errors).toEqual([]);
});

test("Sabbia: its buttons work under a finger, a colour for each input, Video into Esporta", async ({ page }) => {
  const errors = await openApp(page, true);
  const id = await page.evaluate(() => {
    deskAdd("sand", [6000, 6000]); const x = state.desk.extra[state.desk.extra.length - 1];
    const d = deskGraph(), mix = d.extra.find(e => e.kind === "mixer");
    d.links.push({ id: newId("w"), from: state.layers[0].id, out: "o", to: x.id });
    if (mix) d.links.push({ id: newId("w"), from: mix.id, out: "o", to: x.id });
    changed(); renderDesk(); deskFit([deskNode(x.id)], true);
    return x.id;
  });
  await page.waitForTimeout(400);
  await expect(page.locator(`.dnode[data-id="${id}"] .dn-sandbar .dn-swatch`)).toHaveCount(2);
  await page.evaluate(() => { window.scatters = 0; const o = sandScatter; sandScatter = s => { window.scatters++; return o(s); }; });
  const T = await touch(page), b = await page.locator(`.dnode[data-id="${id}"] .dn-preset`).first().boundingBox();
  await T.tap(b.x + b.width / 2, b.y + b.height / 2);
  await expect.poll(() => page.evaluate(() => window.scatters)).toBeGreaterThan(0);
  // the full screen button too
  const f = await page.locator(`.dnode[data-id="${id}"] .dn-preset`).nth(2).boundingBox();
  await page.waitForTimeout(500);
  await T.tap(f.x + f.width / 2, f.y + f.height / 2);
  await expect(page.locator(".sand-big")).toBeVisible();
  await page.keyboard.press("Escape");
  // its Video into Esporta: the export page records the sand
  const ok = await page.evaluate(id => { const exp = deskExportTarget(); deskGraph().links.push({ id: newId("w"), from: id, out: "v", to: exp }); changed(); renderDesk(); return [exportSand() === id, sanitize(JSON.parse(JSON.stringify(state))).desk.links.some(l => l.out === "v")]; }, id);
  expect(ok).toEqual([true, true]);
  expect(await page.evaluate(id => sandSim(id, 2).groups.length, id)).toBe(2);
  expect(errors).toEqual([]);
});

test("Voce: Canto/Parlato comes first, its words are blocks to write in, Parlato has no vibrato", async ({ page }) => {
  const errors = await openApp(page, true);
  const id = await page.evaluate(() => { deskAdd("voice", [6000, 6000]); const l = state.layers[state.layers.length - 1]; deskFit([deskNode(l.id)], true); return l.id; });
  await page.waitForTimeout(400);
  const node = page.locator(`.dnode[data-id="${id}"]`);
  // the switch sits above the picture
  const order = await page.evaluate(id => { const el = document.querySelector(`.dnode[data-id="${id}"]`); const a = el.querySelector(".dn-voice-mode").getBoundingClientRect().top, b = el.querySelector(".dn-prev").getBoundingClientRect().top; return a < b; }, id);
  expect(order).toBe(true);
  await expect(node.locator("textarea")).toHaveCount(0);
  const chip = node.locator(".dn-chip").first();
  await chip.click(); await chip.fill("ciao mondo"); await chip.press("Enter");
  expect(await page.evaluate(id => voiceOf(state.layers.find(l => l.id === id)).text, id)).toBe("ciao mondo");
  await node.locator('.dn-voice-mode button[data-v="SPEAK"]').click();
  await page.locator(`.dnode[data-id="${id}"] .dn-fold-head`).first().click();
  await expect(page.locator(`.dnode[data-id="${id}"] .num`).filter({ hasText: "Vibrato" })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("the MIDI pen: a drag makes the note it began on longer, on its row, however the finger moves", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => { const l = state.layers[0]; state.strokes = state.strokes.filter(s => s.layer !== l.id); changed({ ink: true }); editMidi(l.id); ui.rollTool = "brush"; ui.rollSnap = 0.25; });
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("midi");
  await page.waitForTimeout(400);
  const [a, bb, c] = await page.evaluate(() => { const r = roll.getBoundingClientRect(), g = rollGeo, x = b => r.left + g.left + b * (g.right - g.left) / loopBeats(), y = m => r.top + g.melBottom - (m - g.lo + 0.5) * g.rowH; const m = Math.round(g.lo + 6); return [[x(1.05), y(m)], [x(2.2), y(m + 3)], [x(3.1), y(m - 2)]]; });
  await page.mouse.move(...a); await page.mouse.down();
  for (const p of [bb, c]) await page.mouse.move(...p, { steps: 6 });
  await page.mouse.up(); await page.waitForTimeout(200);
  const notes = await page.evaluate(() => state.strokes.filter(s => s.layer === state.layers[0].id).map(s => [s.pts[0][0], s.pts[s.pts.length - 1][0], s.pts[0][1]]));
  expect(notes.length).toBe(1);
  expect(notes[0][1] - notes[0][0]).toBeGreaterThan(1.5);
  expect(errors).toEqual([]);
});

test("Esporta has no menu of its own; Nodi saves the node tree as a picture", async ({ page }) => {
  const errors = await openApp(page, true);
  const exp = await page.evaluate(() => deskExportTarget());
  await expect(page.locator(`.dnode[data-id="${exp}"] select`)).toHaveCount(0);
  const size = await page.evaluate(async () => { const shot = await deskShot(1); const out = document.createElement("canvas"); out.width = shot.w; out.height = shot.h; nodesFrame(out.getContext("2d"), shot, 0.5, 0.5); const px = out.getContext("2d").getImageData(0, 0, out.width, out.height).data; let ink = 0; for (let i = 3; i < px.length; i += 400) if (px[i] > 0) ink++; return [out.width, out.height, ink]; });
  expect(size[0]).toBeGreaterThan(300); expect(size[1]).toBeGreaterThan(200); expect(size[2]).toBeGreaterThan(100);
  // transparent: the corners stay empty
  const clear = await page.evaluate(async () => { ui.nodesBg = "clear"; const shot = await deskShot(1); const out = document.createElement("canvas"); out.width = shot.w; out.height = shot.h; nodesFrame(out.getContext("2d"), shot, -1, null); return out.getContext("2d").getImageData(2, 2, 1, 1).data[3]; });
  expect(clear).toBe(0);
  await page.evaluate(id => enterNode(id), exp);
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("export");
  await page.locator('#segExKind button[data-v="nodes"]').click();
  await expect(page.locator("#exPanelNodes")).toBeVisible();
  expect(errors).toEqual([]);
});

test("a note played past the board widens it, up to the keys of a piano", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(() => {
    const lo = state.low, hi = state.low + state.octaves * 12;
    ui.playing = true; ui.recording = true;
    recordNote({ midi: hi + 5, inst: "PIANO", vel: 0.7, beat: 0.5, layer: state.layers[0].id });
    recordNote({ midi: lo - 7, inst: "PIANO", vel: 0.7, beat: 1.5, layer: state.layers[0].id });
    const ok = state.low <= lo - 7 && state.low + state.octaves * 12 >= hi + 5;
    const before = state.strokes.length;
    recordNote({ midi: 120, inst: "PIANO", vel: 0.7, beat: 2, layer: state.layers[0].id });  // past the piano: not written
    ui.playing = false; ui.recording = false;
    return [ok, state.strokes.length === before];
  });
  expect(r).toEqual([true, true]);
  expect(errors).toEqual([]);
});
