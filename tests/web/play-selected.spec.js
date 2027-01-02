// SPDX-License-Identifier: GPL-3.0-or-later
// What is selected is what the keyboard plays: a track or a Strumento its instrument, a beat its pads.
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

const midC = async page => { await page.evaluate(() => { noteOn("t", 60, 0.8); window.was = heldNotes.get("t").inst; noteOff("t"); }); return page.evaluate(() => window.was); };
/* A track played on the keyboard with the instrument at hand (the electric piano). */
const played = page => page.evaluate(() => {
  deskAdd("layer", [6000, 6000]); ui.inst = "EPIANO";
  const id = state.active, real = ui.startFrac;
  for (const [i, b] of [0, 1, 2].entries()) { ui.startFrac = (b + 0.5) / loopBeats(); recordNote({ midi: 60 + i, inst: ui.inst, vel: 0.8, beat: b }); }
  ui.startFrac = real; renderDesk();
  return id;
});
const sockAt = (page, node, key) => page.evaluate(([node, key]) => { const r = document.querySelector(`.dnode[data-id="${node}"] .dn-sock[data-sock="${key}"]`).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }, [node, key]);

test("a Strumento wired into a track played on the keyboard takes its notes and the keyboard", async ({ page }) => {
  const errors = await openApp(page, true), id = await played(page);
  expect(await midC(page)).toBe("EPIANO");
  const x = await page.evaluate(id => {
    const p = deskPos(id);
    deskAdd("inst", [p.x - 420, p.y + 60]); const x = state.desk.extra[state.desk.extra.length - 1]; x.inst = "FLUTE"; renderDesk();
    deskFit([deskNode(id), deskNode(x.id)], true); ui.inst = "EPIANO"; return x.id;
  }, id);
  await page.waitForTimeout(300);
  const a = await sockAt(page, x, "out:i"), b = await sockAt(page, id, "in:lv");
  await page.mouse.move(...a); await page.mouse.down(); await page.mouse.move(...b, { steps: 10 }); await page.mouse.up(); await page.waitForTimeout(200);
  const r = await page.evaluate(id => ({ levels: state.layers.find(l => l.id === id).levels.map(v => v.inst), insts: [...new Set(state.strokes.filter(s => s.layer === id).map(s => s.inst))], nodes: state.desk.extra.filter(e => e.kind === "inst" && e.inst === "EPIANO" && e.auto && !state.desk.links.some(l => l.from === e.id)).length }), id);
  expect(r).toEqual({ levels: ["FLUTE"], insts: ["FLUTE"], nodes: 0 });
  expect(await midC(page)).toBe("FLUTE");
  // another instrument chosen in the node
  await page.locator(`.dnode[data-id="${x}"] .dn-select`).selectOption("VIOLIN");
  expect(await midC(page)).toBe("VIOLIN");
  await page.evaluate(() => undo());
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("selecting a track or a Strumento changes what the keyboard plays, and where", async ({ page }) => {
  const errors = await openApp(page, true);
  const [a, b, x] = await page.evaluate(() => {
    const [a, b] = state.layers;
    for (const [l, inst] of [[a, "PIANO"], [b, "FLUTE"]]) { state.strokes = state.strokes.filter(s => s.layer !== l.id); changed(); state.strokes.push(makeStroke(l.id, inst, [[0, 60.5], [1, 60.5]], 0.6, 1, state.bpm)); }
    state.strokes.push(makeStroke(b.id, "VIOLIN", [[2, 60.5], [3, 60.5]], 0.6, 1, state.bpm));
    changed({ ink: true }); renderDesk();
    return [a.id, b.id, state.desk.extra.find(e => e.kind === "inst" && e.inst === "VIOLIN").id];
  });
  const pick = async id => { await page.evaluate(id => deskFit([deskNode(id)], true), id); await page.waitForTimeout(200); await page.locator(`.dnode[data-id="${id}"] .dn-head`).click(); await page.waitForTimeout(100); };
  await pick(a); expect(await midC(page)).toBe("PIANO");
  await pick(b); expect(await midC(page)).toBe("FLUTE");
  await pick(a);
  await pick(x); expect(await midC(page)).toBe("VIOLIN"); expect(await page.evaluate(() => state.active)).toBe(b);
  await pick(b); expect(await midC(page)).toBe("VIOLIN");  // already one of its levels: it stays
  await page.evaluate(id => editMidi(id), a); expect(await midC(page)).toBe("PIANO");
  await page.evaluate(() => showView("tracks")); await page.waitForTimeout(500);
  await page.locator(`.trk-head`, { hasText: await page.evaluate(id => state.layers.find(l => l.id === id).name, b) }).first().click({ position: { x: 60, y: 20 } });
  expect(await midC(page)).toBe("FLUTE");
  expect(errors).toEqual([]);
});

test("a beat selected: the keyboard shows its pads, the numeric keypad plays and records them", async ({ page }) => {
  const errors = await openApp(page, true);
  const id = await page.evaluate(() => { ui.kbH = 0; applyKbH(); buildKeys(); window.hits = []; const real = scheduleDrum; window.scheduleDrum = (c, g, i, ...r) => { hits.push(i); return real(c, g, i, ...r); }; deskFit([deskNode(state.beats[0].id)], true); return state.beats[0].id; });
  await page.waitForTimeout(500);
  const pads = page.locator("#keys .live-pad"), ids = await page.evaluate(() => beatIds());
  await expect(pads).toHaveCount(0);
  await page.evaluate(id => deskSelect([id]), id);
  await expect(pads).toHaveCount(ids.length);
  await pads.nth(1).click(); await page.keyboard.press("Numpad3");
  expect(await page.evaluate(() => [hits, ui.view])).toEqual([[ids[1], ids[2]], "desk"]);
  await page.evaluate(() => setPcKeys(true));
  await page.keyboard.press("a"); await page.keyboard.press("Numpad1");
  expect(await page.evaluate(() => hits.slice(2))).toEqual([ids[0], ids[0]]);
  await page.screenshot({ path: "/tmp/pads-desk.png" });
  // recorded while it plays, one undo step
  const count = () => page.evaluate(() => JSON.stringify(beatIds().map(i => activeBeat().tracks[i].p)));
  await page.evaluate(() => { for (const i of beatIds()) activeBeat().tracks[i].p.fill(0); changed(); play(); });
  await expect.poll(() => page.evaluate(() => !!player && ui.playing)).toBe(true);
  const before = await count();
  await page.evaluate(() => beginRec());
  await page.keyboard.press("Numpad2"); await page.waitForTimeout(700); await page.keyboard.press("Numpad4"); await page.waitForTimeout(200);
  expect(await count()).not.toBe(before);
  await page.evaluate(() => { endRec(); stop(); undo(); });
  expect(await count()).toBe(before);
  // a track selected: the keys again
  await page.evaluate(() => deskSelect([state.layers[0].id]));
  await expect(pads).toHaveCount(0); await expect(page.locator("#keys .key").first()).toBeVisible();
  // the same in Tracce, from the beat's header
  await page.evaluate(() => showView("tracks")); await page.waitForTimeout(600);
  await page.locator(".trk-head", { hasText: await page.evaluate(() => state.beats[0].name) }).click({ position: { x: 60, y: 20 } });
  await expect(pads).toHaveCount(ids.length); await page.waitForTimeout(300); await page.screenshot({ path: "/tmp/pads-tracks.png" });
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("REC writes the keypad in the beat from the grid too, each hit in its own bar", async ({ page }) => {
  const errors = await openApp(page);
  await page.evaluate(() => { showView("beat"); setBeatMode("grid"); for (const i of beatIds()) activeBeat().tracks[i].p = []; activeBeat().tracks[beatIds()[0]].p = [1]; changed(); refreshBeat(); });
  const ids = await page.evaluate(() => beatIds()), snap = () => page.evaluate(() => beatHits(true).map(h => h.id + h.t.toFixed(2)).join());
  const before = await snap();
  await page.keyboard.press("r");
  await page.evaluate(() => { window.countReal = countIn; togglePlay(); });  // counts a bar in
  await page.waitForFunction(() => countInRun && countInRun.end - performance.now() < 70, null, { polling: 5 });
  await page.keyboard.press("Numpad2");  // just before the one
  await expect.poll(() => page.evaluate(() => ui.recording && ui.playing && !!player)).toBe(true);
  await page.waitForFunction(() => fraction() * state.bars > 1.3 && fraction() * state.bars < 1.8, null, { polling: 5 });
  await page.keyboard.press("Numpad3"); await page.waitForTimeout(50);
  const r = await page.evaluate(ids => ({ kick: activeBeat().tracks[ids[0]].p.map((v, i) => v ? i : -1).filter(i => i >= 0), snare: activeBeat().tracks[ids[1]].p.findIndex(v => v), clap: activeBeat().tracks[ids[2]].p.findIndex(v => v), shown: !!document.querySelector(`#beatGrid .pad.on[data-track="${ids[2]}"]`), steps: activeBeat().steps }), ids);
  expect(r.kick.slice(0, 2)).toEqual([0, 16]);  // it sounds as before, written out
  expect(r.snare).toBe(0);
  expect(r.clap).toBeGreaterThanOrEqual(16); expect(r.clap).toBeLessThan(32);
  expect(r.shown).toBe(true);
  await page.evaluate(() => { stop(); undo(); });
  expect(await snap()).toBe(before);
  // from Pad, its own button
  await page.evaluate(() => setBeatMode("pads"));
  await page.click("#padRec");
  await expect.poll(() => page.evaluate(() => ui.recording), { timeout: 8000 }).toBe(true);
  await page.keyboard.press("a"); expect(await snap()).not.toBe(before);
  await page.click("#padRec"); expect(await page.evaluate(() => [ui.recording, ui.armed, ui.playing])).toEqual([false, false, true]);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("a beat and a track selected: the keypad plays the pads, the letters the notes; Q turns them on", async ({ page }) => {
  const errors = await openApp(page, true);
  const [l, b] = await page.evaluate(() => { ui.kbH = 0; applyKbH(); buildKeys(); window.hits = []; const real = scheduleDrum; window.scheduleDrum = (c, g, i, ...r) => { hits.push(i); return real(c, g, i, ...r); }; return [state.layers[1].id, state.beats[0].id]; });
  const pads = page.locator("#keys .live-pad"), held = () => page.evaluate(() => [...heldNotes.keys()]), ids = await page.evaluate(() => beatIds());
  const both = async () => {
    await page.evaluate(() => { hits.length = 0; });
    await page.keyboard.down("a"); await page.keyboard.press("Numpad2");
    expect(await held()).toEqual(["kKeyA"]); expect(await page.evaluate(() => hits)).toEqual([ids[1]]);
    expect(await page.evaluate(() => heldNotes.get("kKeyA").inst === layerInst(activeLayer()))).toBe(true);
    await page.keyboard.up("a");
    expect(await page.evaluate(() => { const m = lightKeys(); return ["KeyA", "KeyW", "Numpad1", "Numpad8", "KeyQ"].every(k => m.has(k)); })).toBe(true);
  };
  await page.keyboard.press("q"); expect(await page.evaluate(() => ui.pcKeys)).toBe(true);
  await page.evaluate(([l, b]) => { deskSelect([l]); deskSelect([b], "add"); }, [l, b]);
  await expect(pads).toHaveCount(ids.length); await both();
  await page.evaluate(([l, b]) => { deskSelect([b]); deskSelect([l], "add"); }, [l, b]);
  await expect(pads).toHaveCount(0); await both();
  expect(await page.evaluate(() => state.active)).toBe(l);
  // in Tracce, with Maiusc
  await page.evaluate(() => { deskSelect([]); showView("tracks"); }); await page.waitForTimeout(600);
  await page.locator(".trk-head.trk-layer").first().click({ position: { x: 60, y: 20 } });
  await page.locator(".trk-head.trk-beat").click({ position: { x: 60, y: 20 }, modifiers: ["Shift"] });
  await expect(pads).toHaveCount(ids.length); await expect(page.locator(".trk-head.active")).toHaveCount(2); await both();
  await page.keyboard.press("q"); expect(await page.evaluate(() => ui.pcKeys)).toBe(false);
  await page.keyboard.press("a"); expect(await held()).toEqual([]);
  await page.screenshot({ path: "/tmp/both.png" });
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});
