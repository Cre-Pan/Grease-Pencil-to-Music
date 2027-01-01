// SPDX-License-Identifier: GPL-3.0-or-later
/* What a composition must keep when it is opened again, undo while a name is typed, and closing:
   windows and menus fade away, but for the app they are closed at once. */
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

const again = `JSON.parse(JSON.stringify(sanitize(JSON.parse(JSON.stringify(state)))))`;

test("opening again keeps every note of the pen, every beat and long texts", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(again => {
    const d = desk();
    d.ink = Array.from({ length: 900 }, (_, i) => ({ id: "k" + i, d: [i, 0, i + 5, 5], r: [1, 1] }));
    d.ink.push({ id: "long", d: Array.from({ length: 9000 }, (_, i) => i % 700), r: Array(4500).fill(2) });
    while (state.beats.length < 20) newBeat();
    deskAdd("text", [0, 0]); d.extra.find(x => x.kind === "text").text = "parola ".repeat(3000);
    const s = eval(again), long = s.desk.ink.find(k => k.id === "long");
    return { ink: s.desk.ink.length, long: long.d.length, pressure: !!long.r, beats: s.beats.length, text: s.desk.extra.find(x => x.kind === "text").text.length };
  }, again);
  expect(r).toEqual({ ink: 901, long: 9000, pressure: true, beats: 20, text: 21000 });
  expect(errors).toEqual([]);
});

test("the automation of a node keeps its own unit, not the 0..1.5 of a volume", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(again => {
    deskAdd("pfilter", [0, 0]); deskAdd("lfo", [400, 0]); deskAdd("shift", [800, 0]);
    const id = k => state.desk.extra.find(x => x.kind === k).id, keys = [`f:${id("pfilter")}:lo`, `f:${id("lfo")}:rate`, `f:${id("shift")}:delay`];
    for (const k of keys) { const [lo, hi] = paramRange(k); autoCurve(k, [[0, lo], [0.5, hi]]); }
    autoCurve("v:" + state.layers[0].id, [[0, 0.2], [1, 9]]);
    const a = eval(again).desk.auto;
    return { same: keys.every(k => JSON.stringify(a[k]) === JSON.stringify(state.desk.auto[k])), vol: a["v:" + state.layers[0].id][1][1] };
  }, again);
  expect(r).toEqual({ same: true, vol: 1.5 });
  expect(errors).toEqual([]);
});

test("a cable tie holds a wire of notes too: drawn through it, kept, cut whole", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(again => {
    deskAdd("arp", [0, -600]);
    const arp = state.desk.extra.find(x => x.kind === "arp").id, from = state.layers[0].id;
    state.desk.links.push({ id: "wnotes", from, out: "n", to: arp }); changed(); renderDesk();
    const wire = () => deskWires.find(w => w.l.id === "wnotes"), cross = k => { const m = wire().lines[0][k]; return [[m[0] - 8, m[1] - 8], [m[0] + 8, m[1] + 8]]; };
    deskTie(...cross(16));
    const tie = wire().l.via[0], pts = wire().pts.length, kept = (eval(again).desk.links.find(l => l.id === "wnotes") || {}).via;
    deskCut(...cross(8));
    return { pts, kept: kept && kept[0] === tie, gone: !state.desk.links.some(l => l.id === "wnotes"), loose: (state.desk.loose || []).length };
  }, again);
  expect(r).toEqual({ pts: 3, kept: true, gone: true, loose: 0 });
  expect(errors).toEqual([]);
});

test("undo while the name of a Cornice is typed: the name is a step, redo still works", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => { deskAdd("frame", [0, 0]); deskRenameInline(state.desk.extra.find(x => x.kind === "frame").id); });
  await page.keyboard.type("Strofa");
  const name = () => page.evaluate(() => (state.desk.extra.find(x => x.kind === "frame") || {}).name);
  await page.evaluate(() => undo());
  expect(await name()).toBeUndefined();
  await page.evaluate(() => redo());
  expect(await name()).toBe("Strofa");
  await expect(page.locator(".dn-name-edit")).toHaveCount(0);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("windows, menus and deleted nodes fade away, closed at once for the app", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(async () => {
    const wait = ms => new Promise(f => setTimeout(f, ms)), out = {};
    openPopover("btnMenu"); await wait(450); closePopovers(); await wait(50);
    const pop = document.querySelector("#popMenu"), cs = getComputedStyle(pop);
    out.pop = [pop.hidden, cs.display !== "none", +cs.opacity > 0 && +cs.opacity < 1, cs.pointerEvents];
    await wait(300); out.popGone = getComputedStyle(pop).display;
    contextMenu(document.querySelector("#btnMenu"), "A", [{ label: "uno", fn() {} }]); await wait(300); closeContextMenu();
    out.menu = document.querySelectorAll(".ctx-menu").length; await wait(250); out.menuGone = document.querySelectorAll(".ctx-menu").length;
    contextMenu(document.querySelector("#btnMenu"), "A", [{ label: "uno", fn() {} }]); closeContextMenu(); contextMenu(document.querySelector("#btnMenu"), "B", [{ label: "due", fn() {} }]);
    out.swap = [...document.querySelectorAll(".ctx-menu .ctx-title")].map(e => e.textContent); closeContextMenu();
    deskAdd("num", [0, 0]); const id = state.desk.extra.find(x => x.kind === "num").id; await wait(300);
    deskDelete([id]); out.ghost = [!!deskNode(id), document.querySelectorAll(".dnode.gone").length, document.querySelectorAll(`.dnode[data-id="${id}"]`).length];
    await wait(300); out.ghostGone = document.querySelectorAll(".dnode.gone").length;
    return out;
  });
  expect(r).toEqual({ pop: [true, true, true, "none"], popGone: "none", menu: 1, menuGone: 0, swap: ["B"], ghost: [false, 1, 0], ghostGone: 0 });
  expect(errors).toEqual([]);
});
