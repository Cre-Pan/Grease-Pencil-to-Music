// SPDX-License-Identifier: GPL-3.0-or-later
// Workflow nodes: Probabilità, Filtro note, Eco note, Lunghezza, Forza (notes) and Mappa,
// Liscia (values); the kinds of nodes kept in one place, so curves of every node survive a reload.
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

test("the new note nodes change the notes as their names say", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(() => {
    const b = spb(), ev = (start, midi, dur = b) => ({ inst: "EPIANO", start, dur, end: start + dur, midi, vel: 100, amp: Float32Array.of(0.5, 0.4) });
    const notes = [ev(0, 60), ev(b, 64), ev(2 * b, 67), ev(3 * b, 84)];
    const run = (kind, set) => noteChain(notes.map(e => ({ ...e })), [{ id: "t" + kind, kind, set }]);
    const always = run("chance", { prob: 1 }).length, never = run("chance", { prob: 0 }).length, half = run("chance", { prob: 0.5 }).length;
    const sameTwice = JSON.stringify(run("chance", { prob: 0.5 }).map(e => e.start)) === JSON.stringify(run("chance", { prob: 0.5 }).map(e => e.start));
    const inside = run("pfilter", { lo: 60, hi: 70 }).map(e => e.midi), outside = run("pfilter", { lo: 60, hi: 70, keep: "out" }).map(e => e.midi);
    const echo = run("echo", { reps: 2, fb: 0.5, etime: 0.5, esemi: 12 });
    const first = echo.filter(e => e.start > 0 && e.start < b * 0.6 && e.midi === 72)[0];
    const fixed = run("len", { lmode: "fixed", lfix: 0.25 }).map(e => +(e.dur / b).toFixed(3));
    const legato = run("len", { lmode: "legato" }).map(e => +(e.dur / b).toFixed(3));
    const twice = run("len", { lfac: 2 }).map(e => +(e.dur / b).toFixed(3));
    const loud = run("vel", { gain: 2 }), soft = run("vel", { gain: 0.5 });
    return { always, never, half, sameTwice, inside, outside, echoN: echo.length, first: first && { amp: first.amp[0], vel: first.vel }, fixed, legato, twice,
      loud: [loud[0].amp[0], loud[0].vel], soft: [soft[0].amp[0], soft[0].vel] };
  });
  expect(got.always).toBe(4);
  expect(got.never).toBe(0);
  expect(got.half).toBeGreaterThanOrEqual(0);
  expect(got.sameTwice).toBe(true);
  expect(got.inside).toEqual([60, 64, 67]);
  expect(got.outside).toEqual([84]);
  expect(got.echoN).toBe(12);  // 4 notes, 2 echoes each
  expect(got.first).toEqual({ amp: 0.25, vel: 50 });
  expect(got.fixed).toEqual([0.25, 0.25, 0.25, 0.25]);
  expect(got.legato).toEqual([1, 1, 1, 1]);
  expect(got.twice).toEqual([2, 2, 2, 2]);
  expect(got.loud).toEqual([1, 127]);
  expect(got.soft).toEqual([0.25, 50]);
  expect(errors).toEqual([]);
});

test("Mappa and Liscia reshape a value, and every node is in the Add menu", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(() => {
    const d = deskGraph();
    d.extra.push({ id: "vnum", kind: "num", set: { value: 0.5 } }, { id: "vmap", kind: "map", set: { lo: 0.2, hi: 0.6 } },
      { id: "vstp", kind: "steps", set: { n: 2, len: 2, v: "0f" } }, { id: "vsm", kind: "smooth", set: { time: 2 } }, { id: "vmap2", kind: "map", set: { steps: 3, curve: 0 } });
    d.links.push({ id: "wv1", from: "vnum", out: "o", to: "vmap", param: "f:vmap:in" }, { id: "wv2", from: "vstp", out: "o", to: "vsm", param: "f:vsm:in" },
      { id: "wv3", from: "vnum", out: "o", to: "vmap2", param: "f:vmap2:in" });
    for (const id of ["vnum", "vmap", "vstp", "vsm", "vmap2"]) d.nodes[id] = { x: 0, y: 0 };
    changed(); renderDesk();
    const x = id => d.extra.find(e => e.id === id);
    const beats = loopBeats(), at = b => b / beats;
    return {
      map: valueSig(x("vmap"), 0.3), stepsMap: valueSig(x("vmap2"), 0.1),
      smoothStart: valueSig(x("vsm"), at(2) + 0.0001)[1], smoothLate: valueSig(x("vsm"), at(3.99))[1],
      shown: ["vmap", "vsm"].every(id => document.querySelector(`.dnode[data-id="${id}"]`)),
    };
  });
  expect(got.map[0]).toBe(true);
  expect(got.map[1]).toBeCloseTo(0.4, 5);
  expect(got.stepsMap[1]).toBeCloseTo(0.5, 5);
  expect(got.smoothStart).toBeGreaterThan(0.05);  // the jump from 0 to 1 becomes a slope
  expect(got.smoothStart).toBeLessThan(0.3);
  expect(got.smoothLate).toBeGreaterThan(0.9);
  expect(got.shown).toBe(true);
  // the Add menu offers them
  await page.keyboard.press("Shift+A");
  const labels = async sec => {
    await page.locator(".ctx-menu button", { hasText: sec }).first().hover();
    await page.waitForTimeout(250);
    return page.locator(".ctx-menu").last().innerText();
  };
  const tr = list => page.evaluate(l => l.map(k => t(k)), list);
  const notes = await labels(await page.evaluate(() => t("Note")));
  for (const k of await tr(["Probabilità", "Filtro note", "Eco note", "Lunghezza", "Forza"])) expect(notes).toContain(k);
  const vals = await labels(await page.evaluate(() => t("Valori")));
  for (const k of await tr(["Mappa", "Liscia"])) expect(vals).toContain(k);
  await page.keyboard.press("Escape");
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("new nodes and the curves of every node survive a reload", async ({ page }) => {
  const errors = await openApp(page, true);
  const kept = await page.evaluate(() => {
    const d = deskGraph();
    for (const kind of ["chance", "pfilter", "echo", "len", "vel", "map", "smooth"]) deskAdd(kind, [0, 0]);
    d.extra.push({ id: "gcurve", kind: "gen", set: { type: "wave" } });
    d.nodes.gcurve = { x: 0, y: 0 };
    d.auto = { ...(d.auto || {}), "f:gcurve:level": [[0, 0.2], [0.5, 0.9]] };
    const back = sanitize(JSON.parse(JSON.stringify(state)));
    return { kinds: back.desk.extra.map(x => x.kind), curve: !!(back.desk.auto || {})["f:gcurve:level"] };
  });
  expect(kept.kinds).toEqual(expect.arrayContaining(["chance", "pfilter", "echo", "len", "vel", "map", "smooth", "gen"]));
  expect(kept.curve).toBe(true);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});
