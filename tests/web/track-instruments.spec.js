// SPDX-License-Identifier: GPL-3.0-or-later
// A Traccia sounds only through the Strumento nodes wired into it: one level for each wire and one
// wire for each level, both ways; a project of before gets its Strumento nodes when it opens.
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

/* The first track with two piano notes and one of flute, alone in a corner of the desk. */
async function setup(page) {
  const id = await page.evaluate(() => {
    const l = state.layers[0]; l.mode = "QUANTIZED";  // (no legato: a voice for each stroke)
    state.strokes = state.strokes.filter(s => s.layer !== l.id); changed();
    for (const [inst, m] of [["PIANO", 60], ["FLUTE", 67], ["PIANO", 64]]) state.strokes.push(makeStroke(l.id, inst, [[0.5, m + 0.5, 0.5, 0], [1.5, m + 0.5, 0.5, 100]], 0.6, 1, state.bpm));
    changed({ ink: true });
    Object.assign(deskPos(l.id), { x: 6000, y: 6000 });
    renderDesk(); deskFit([deskNode(l.id), ...state.desk.extra.filter(x => x.kind === "inst" && state.desk.links.some(k => k.from === x.id && k.to === l.id)).map(x => deskNode(x.id))], true);
    window.heard = id => { const v = []; interpretLayer(state.layers.find(l => l.id === id), v, []); return v.map(q => q.inst).sort(); };
    /* level -> its instrument and how many wires it has; every "i" wire ends on a level */
    window.pairs = id => {
      const l = state.layers.find(y => y.id === id), ws = state.desk.links.filter(k => k.out === "i" && k.to === id);
      return { levels: l.levels.map(v => [v.inst, ws.filter(k => k.port === v.id).map(k => state.desk.extra.find(x => x.id === k.from).inst).join()]), loose: ws.filter(k => !l.levels.some(v => v.id === k.port)).length };
    };
    return l.id;
  });
  await page.waitForTimeout(300);
  return id;
}
const sockAt = (page, node, key) => page.evaluate(([node, key]) => { const r = document.querySelector(`.dnode[data-id="${node}"] .dn-sock[data-sock="${key}"]`).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }, [node, key]);
async function dragMouse(page, a, b) {
  await page.mouse.move(...a); await page.mouse.down();
  await page.mouse.move(...b, { steps: 10 });
  await page.mouse.up(); await page.waitForTimeout(200);
}
const heard = (page, id) => page.evaluate(id => window.heard(id), id);
const pairs = (page, id) => page.evaluate(id => window.pairs(id), id);
const levelId = (page, id, inst) => page.evaluate(([id, inst]) => state.layers.find(l => l.id === id).levels.find(v => v.inst === inst).id, [id, inst]);
const energy = (page, id) => page.evaluate(async id => { const p = (await collectParts(false)).find(q => q.id === id); if (!p) return 0; const d = p.buf.getChannelData(0); let e = 0; for (let i = 0; i < d.length; i++) e += d[i] * d[i]; return e; }, id);

test("strokes bring their level with its Strumento wired; pulling the wires out silences the track", async ({ page }) => {
  const errors = await openApp(page, true), id = await setup(page);
  expect(await pairs(page, id)).toEqual({ levels: [["PIANO", "PIANO"], ["FLUTE", "FLUTE"]], loose: 0 });
  expect(await heard(page, id)).toEqual(["FLUTE", "PIANO", "PIANO"]);
  expect(await energy(page, id)).toBeGreaterThan(0);
  // the wire of the piano pulled out by hand, let go on the empty desk
  const a = await sockAt(page, id, "in:lv:" + await levelId(page, id, "PIANO"));
  await dragMouse(page, a, [a[0] - 20, a[1] - 90]);
  expect(await pairs(page, id)).toEqual({ levels: [["FLUTE", "FLUTE"]], loose: 0 });
  expect(await heard(page, id)).toEqual(["FLUTE"]);
  await expect(page.locator(`.dnode[data-id="${id}"] .dn-silent`)).toBeVisible();
  // the other Strumento deleted: nothing plays, the strokes are still there
  await page.evaluate(id => deskDelete([state.desk.links.find(l => l.out === "i" && l.to === id).from]), id);
  expect(await pairs(page, id)).toEqual({ levels: [], loose: 0 });
  expect(await heard(page, id)).toEqual([]);
  expect(await energy(page, id)).toBe(0);
  expect(await page.evaluate(id => [state.strokes.filter(s => s.layer === id).length, deskMidiNotes(id).length, layerInst(state.layers.find(l => l.id === id))], id)).toEqual([3, 3, null]);
  // still silent once saved and opened
  await page.evaluate(() => { Object.assign(state, sanitize(JSON.parse(JSON.stringify(state)))); syncLevels(); changed(); });
  expect(await heard(page, id)).toEqual([]);
  // undo brings the wire and the level back
  await page.evaluate(() => undo());
  expect(await heard(page, id)).toEqual(["FLUTE"]);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("a Strumento wired into a silent track makes its level and plays its strokes, one instrument at a time", async ({ page }) => {
  const errors = await openApp(page, true), id = await setup(page);
  await page.evaluate(id => deskDelete(state.desk.links.filter(l => l.out === "i" && l.to === id).map(l => l.from)), id);
  expect(await heard(page, id)).toEqual([]);
  const x = await page.evaluate(id => {
    ui.inst = "CLARINET"; const p = deskPos(id);
    deskAdd("inst", [p.x - 180, p.y + 60]); const x = state.desk.extra[state.desk.extra.length - 1];
    deskFit([deskNode(id), deskNode(x.id)], true); return x.id;
  }, id);
  await page.waitForTimeout(300);
  await dragMouse(page, await sockAt(page, x, "out:i"), await sockAt(page, id, "in:lv"));
  expect(await pairs(page, id)).toEqual({ levels: [["CLARINET", "CLARINET"]], loose: 0 });
  expect(await heard(page, id)).toEqual(["CLARINET", "CLARINET"]);  // the piano notes; the flute waits for its own
  // from the free socket of the track into the empty: a Strumento for what is still silent
  const s = await sockAt(page, id, "in:lv");
  await dragMouse(page, s, [s[0] - 60, s[1] + 140]);
  expect(await heard(page, id)).toEqual(["CLARINET", "CLARINET", "FLUTE"]);
  // the node made the instrument of another level: one level, one wire
  await page.evaluate(i => { const x = state.desk.extra.find(e => e.id === i); x.inst = "FLUTE"; instNodeApply(x); changed(); renderDesk(); }, x);
  expect(await pairs(page, id)).toEqual({ levels: [["FLUTE", "FLUTE"]], loose: 0 });
  // switched off (M): silent too
  await page.evaluate(i => deskMute([i]), x);
  expect(await heard(page, id)).toEqual([]);
  expect(errors).toEqual([]);
});

test("drawing brings the level and its Strumento, erasing takes them away; copies and deletions keep them in step", async ({ page }) => {
  const errors = await openApp(page, true), id = await setup(page);
  const count = () => page.evaluate(() => state.desk.extra.filter(x => x.kind === "inst").length);
  const n = await count();
  await page.evaluate(id => commitStroke(Object.assign(makeStroke(id, "VIOLIN", [[2, 70.5], [3, 70.5]], 0.6, 1, state.bpm), { brush: "smooth" })), id);
  expect((await pairs(page, id)).levels).toContainEqual(["VIOLIN", "VIOLIN"]);
  expect(await count()).toBe(n + 1);
  await page.evaluate(id => { state.strokes = state.strokes.filter(s => s.layer !== id || s.inst !== "VIOLIN"); changed(); renderDesk(); }, id);
  expect(await count()).toBe(n);
  // unplugged, then drawn with again: plugged in again
  await page.evaluate(id => { deskDelete([state.desk.links.find(l => l.out === "i" && l.to === id).from]); }, id);
  expect(await heard(page, id)).toEqual(["FLUTE"]);
  await page.evaluate(id => commitStroke(Object.assign(makeStroke(id, "PIANO", [[2, 70.5], [3, 70.5]], 0.6, 1, state.bpm), { brush: "smooth" })), id);
  expect(await heard(page, id)).toEqual(["FLUTE", "PIANO", "PIANO", "PIANO"]);
  // a copy sounds as the track; the Strumento nodes go only with the last track they play in
  const copy = await page.evaluate(id => deskDuplicate([id])[0], id);
  expect(await heard(page, copy)).toEqual(await heard(page, id));
  const m = await count();
  await page.evaluate(id => deskDelete([id]), id);
  expect(await count()).toBe(m);
  await page.evaluate(id => deskDelete([id]), copy);
  expect(await count()).toBe(m - 2);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("a project of before sounds the same: each instrument gets its Strumento, laid out clear of the rest", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(() => {
    const old = JSON.parse(JSON.stringify(state)), a = old.layers[0];
    old.desk.extra = old.desk.extra.filter(x => x.kind !== "inst"); old.desk.links = old.desk.links.filter(l => l.out !== "i");
    for (const l of old.layers) { delete l.off; delete l.levels; }
    a.levels = [{ id: "vold", inst: old.strokes.find(s => s.layer === a.id).inst, vol: 0.5, color: "red" }];
    // a track with no strokes that played, with the piano, the notes of another
    old.layers.push({ ...JSON.parse(JSON.stringify(old.layers[1])), id: "fed", name: "Fed" });
    old.desk.links.push({ id: "wfed", from: a.id, out: "n", to: "fed" });
    const s = sanitize(old), bare = s.layers.every(l => !l.off);
    Object.assign(state, s); syncLevels(); afterBigChange(); renderDesk();
    const wires = state.desk.links.filter(l => l.out === "i").length;
    syncLevels(); syncLevels();
    const rects = state.desk.extra.filter(x => x.kind === "inst").map(x => deskNode(x.id)).concat(deskNodes.filter(n => n.row)).map(n => { const p = deskPos(n.id), z = deskSize(n); return [p.x, p.y, p.x + z.w, p.y + z.h]; });
    let over = 0; rects.forEach((p, i) => rects.forEach((q, j) => { if (j > i && p[0] < q[2] && q[0] < p[2] && p[1] < q[3] && q[1] < p[3]) over++; }));
    return { bare, wires, again: state.desk.links.filter(l => l.out === "i").length, over,
      a: state.layers[0].levels, colour: state.desk.extra.find(x => x.kind === "inst" && x.color === "red") !== undefined,
      silent: state.layers.filter(l => (l.off || []).length).length, fed: layerInst(state.layers.find(l => l.id === "fed")),
      all: state.layers.slice(0, 3).map(l => { const v = []; interpretLayer(l, v, []); return v.length > 0; }) };
  });
  expect(r.bare).toBe(true);
  expect(r.wires).toBe(4);
  expect(r.again).toBe(4);
  expect(r.over).toBe(0);
  expect(r.a).toEqual([expect.objectContaining({ id: "vold", vol: 0.5, color: "red" })]);
  expect(r.colour).toBe(true);
  expect(r.silent).toBe(0);
  expect(r.fed).toBe("EPIANO");
  expect(r.all).toEqual([true, true, true]);
  expect(errors).toEqual([]);
});
