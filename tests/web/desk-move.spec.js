// SPDX-License-Identifier: GPL-3.0-or-later
// The Scrivania: a desk made in Blender opens with its nodes set apart, a wire carried over a node
// shows the input it would get (the node grows, the other wires stay on their sockets), and with G
// the click that puts the nodes down touches nothing else.
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

const boxes = page => page.evaluate(() => deskNodes.filter(n => n.el && n.kind !== "tie" && n.kind !== "frame").map(n => ({ id: n.id, kind: n.kind, ...deskPos(n.id), w: n.el.offsetWidth, h: n.el.offsetHeight })));
const overlaps = L => L.flatMap((a, i) => L.slice(i + 1).filter(b => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h).map(b => `${a.kind} ${a.id} over ${b.kind} ${b.id}`));

/* The project as the add-on writes it: tracks 190 apart, their Strumenti 260 to the left. */
async function importBlender(page, change) {
  await page.evaluate(async change => {
    const s = JSON.parse(JSON.stringify(state)), d = s.desk;
    s.blender = { bpm: s.bpm }; s.name = "Da Blender"; delete d.view; d.nodes = {};
    s.layers.forEach((l, k) => { d.nodes[l.id] = { x: 0, y: 190 * k }; });
    const n = {};
    for (const l of d.links.filter(l => l.out === "i")) { const t = d.nodes[l.to], k = n[l.to] = (n[l.to] || 0) + 1; d.nodes[l.from] = { x: -260, y: t.y + 40 + 120 * (k - 1) }; }
    d.nodes.mixer = { x: 340, y: 0 }; d.nodes.speaker = { x: 680, y: 0 }; d.nodes.export = { x: 1020, y: 0 };
    if (change) new Function("s", "d", change)(s, d);
    await libImport([new File([JSON.stringify({ app: "grease-pencil-to-music-web", version: 3, state: s })], "Da Blender.json")], true, null);
  }, change);
  await expect.poll(() => page.evaluate(() => state.name)).toBe("Da Blender");
  await expect.poll(() => page.evaluate(() => { if (deskStale) renderDesk(); return !!desk().spread; })).toBe(false);
}

/* Wires that cross each other, or run over a node that is not theirs. */
const tangles = page => page.evaluate(() => {
  const v = desk().view, W = deskWires.map(w => ({ l: w.l, p: w.lines.flat().map(([x, y]) => [(x - v.x) / v.z, (y - v.y) / v.z]) })), out = [];
  const side = (a, b, c) => Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));
  const cross = (a, b, c, d) => side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
  W.forEach((a, i) => W.slice(i + 1).forEach(b => { for (let m = 1; m < a.p.length; m++) for (let n = 1; n < b.p.length; n++) if (cross(a.p[m - 1], a.p[m], b.p[n - 1], b.p[n])) { out.push(`${a.l.from}>${a.l.to} x ${b.l.from}>${b.l.to}`); return; } }));
  for (const w of W) for (const n of deskNodes) { if (n.kind === "frame" || n.id === w.l.from || n.id === w.l.to) continue; const p = deskPos(n.id); if (w.p.some(([x, y]) => x > p.x && x < p.x + n.el.offsetWidth && y > p.y && y < p.y + n.el.offsetHeight)) out.push(`${w.l.from}>${w.l.to} over ${n.id}`); }
  return out;
});
const settle = page => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));

test("a desk from Blender opens like a fan: no node over another, no wires crossed", async ({ page }) => {
  const errors = await openApp(page, true);
  // eight tracks, some with more than one Strumento
  await importBlender(page, `const l0 = s.layers[0]; for (let k = 0; k < 5; k++) { const id = "lx" + k; s.layers.push({ ...JSON.parse(JSON.stringify(l0)), id, name: "T" + k, levels: ["KALIMBA", "TUBA", "SAX"].slice(0, k % 3 + 1).map((inst, i) => ({ id: "v" + k + i, inst })), off: [] }); d.nodes[id] = { x: 0, y: 190 * (s.layers.length - 1) }; d.seen.push(id); d.links.push({ id: "wx" + k, from: id, out: "o", to: "mixer" });
    ["KALIMBA", "TUBA", "SAX"].slice(0, k % 3 + 1).forEach((inst, i) => { d.extra.push({ id: "ix" + k + i, kind: "inst", inst }); d.nodes["ix" + k + i] = { x: -260, y: d.nodes[id].y + 40 + 120 * i }; d.links.push({ id: "wi" + k + i, from: "ix" + k + i, out: "i", to: id, port: "v" + k + i }); }); }`);
  await settle(page);
  const L = await boxes(page), at = Object.fromEntries(L.map(b => [b.id, b]));
  expect(overlaps(L)).toEqual([]);
  expect(await tangles(page)).toEqual([]);
  const layers = await page.evaluate(() => desk().links.filter(l => l.to === "mixer").map(l => l.from));
  expect(layers.length).toBeGreaterThanOrEqual(8);
  for (let k = 1; k < layers.length; k++) expect(at[layers[k]].y).toBeGreaterThan(at[layers[k - 1]].y);  // from the top, as in the Mixer
  const mid = layers[Math.floor(layers.length / 2)];
  expect(at[mid].x).toBeLessThan(at[layers[0]].x); expect(at[mid].x).toBeLessThan(at[layers.at(-1)].x);
  expect(at.speaker.x).toBeGreaterThan(at.mixer.x); expect(at.speaker.y).toBeGreaterThan(at.mixer.y); expect(at.export.x).toBeGreaterThan(at.speaker.x);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("a desk arranged by hand in Blender keeps its arrangement, set apart, its wires in order", async ({ page }) => {
  const errors = await openApp(page, true);
  await importBlender(page, `d.extra.push({ id: "cor", kind: "frame", w: 300, h: 330 }); d.nodes.cor = { x: -20, y: -50 }; d.nodes[s.layers[1].id].x = 12;
    const m = d.links.filter(l => l.to === "mixer"); d.links = [...d.links.filter(l => l.to !== "mixer"), ...m.reverse()];`);
  await settle(page);
  const L = await boxes(page), at = Object.fromEntries(L.map(b => [b.id, b]));
  expect(overlaps(L)).toEqual([]);
  const { layers, wires, order } = await page.evaluate(() => ({ layers: state.layers.map(l => l.id), wires: desk().links.filter(l => l.out === "i").map(l => [l.from, l.to]), order: desk().links.filter(l => l.to === "mixer").map(l => l.from) }));
  for (let k = 1; k < layers.length; k++) expect(at[layers[k]].y).toBeGreaterThan(at[layers[k - 1]].y);
  expect(at[layers[1]].x - at[layers[0]].x).toBe(12);
  for (const [a, b] of wires) { expect(at[b].x - at[a].x).toBeGreaterThan(at[a].w); expect(at[a].y - at[b].y).toBe(40); }  // each Strumento still by its Traccia
  expect(order).toEqual([...order].sort((a, b) => at[a].y - at[b].y));
  // a Cornice still holds its nodes
  const r = await page.evaluate(() => { const f = deskNode("cor"), p = deskPos("cor"); return state.layers.slice(0, 2).map(l => { const q = deskPos(l.id), n = deskNode(l.id); return q.x >= p.x && q.y >= p.y && q.x + n.el.offsetWidth <= p.x + f.x.w && q.y + n.el.offsetHeight <= p.y + f.x.h; }); });
  expect(r).toEqual([true, true]);
  // saved and brought in again: nothing overlaps, so nothing moves
  const before = await page.evaluate(() => JSON.stringify(desk().nodes));
  const after = await page.evaluate(async () => { const s = JSON.parse(JSON.stringify(state)); s.name = "Ancora"; s.blender = { bpm: s.bpm }; await libImport([new File([JSON.stringify({ state: s })], "a.json")], true, null); renderDesk(); return JSON.stringify(desk().nodes); });
  expect(after).toBe(before);
  expect(errors).toEqual([]);
});

test("Riordina, in the Tab pie of the empty desk: every node in the fan, one undo", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => { deskAdd("text", [50, 50]); deskAdd("lfo", [80, 90]); deskNodes.forEach((n, i) => Object.assign(deskPos(n.id), { x: (i * 137) % 500, y: (i * 211) % 400 })); renderDesk(); deskSelect([]); deskActiveId = null; });
  const before = await page.evaluate(() => JSON.stringify(desk().nodes));
  await page.evaluate(() => tabPieItems().se.fn()); await settle(page);
  expect(overlaps(await boxes(page))).toEqual([]);
  expect(await tangles(page)).toEqual([]);
  expect(await wiresOff(page)).toEqual([]);
  await page.evaluate(() => undo());
  expect(await page.evaluate(() => JSON.stringify(desk().nodes))).toBe(before);
  expect(errors).toEqual([]);
});

/* Every wire ends on the middle of its socket, as it is on the screen. */
const wiresOff = page => page.evaluate(() => {
  const r = deskEl.getBoundingClientRect(), out = [];
  for (const w of deskWires) {
    if (!w.l.to || w.l.param || w.l.out === "i") continue;
    const s = document.querySelector(`.dnode[data-id="${w.l.to}"] .dn-sock[data-sock="in:${w.l.id}"]`); if (!s) continue;
    const b = s.getBoundingClientRect(), p = w.pts[w.pts.length - 1], off = Math.hypot(b.left + b.width / 2 - r.left - p[0], b.top + b.height / 2 - r.top - p[1]);
    if (off > 1.5) out.push(`${w.l.to} ${w.l.id} ${off.toFixed(1)}`);
  }
  return out;
});
const centre = async (page, sel) => { const b = await page.locator(sel).first().boundingBox(); return [b.x + b.width / 2, b.y + b.height / 2]; };

test("a wire carried over the Mixer or the Speaker: the node grows with the input to come, and the drop goes there", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => { deskAdd("fx", [deskPos("mixer").x, deskPos("mixer").y + 420], null, { effect: "reverb" }); deskFit(deskNodes, true); });
  await page.waitForTimeout(300);
  const fx = await page.evaluate(() => desk().extra.find(x => x.kind === "fx").id);
  for (const id of ["speaker", "mixer"]) {
    const h0 = await page.evaluate(id => deskNode(id).el.offsetHeight, id);
    const from = await centre(page, `.dnode[data-id="${fx}"] .dn-sock[data-sock^="out:"]`), first = await page.locator(`.dnode[data-id="${id}"] .dn-port.in`).first().boundingBox();
    const n0 = await page.evaluate(id => desk().links.filter(l => l.to === id).length, id);
    await page.mouse.move(...from); await page.mouse.down();
    await page.mouse.move(first.x + first.width / 2, first.y - 2, { steps: 6 });
    const row = page.locator(`.dnode[data-id="${id}"] .slot-new`);
    await expect(row).toHaveCount(1);
    await page.waitForTimeout(300);
    const s = await page.evaluate(id => { const el = deskNode(id).el, b = el.getBoundingClientRect(), last = [...el.querySelectorAll(".dn-port.in")].pop().getBoundingClientRect(); return { h: el.offsetHeight, inside: last.bottom <= b.bottom + 0.5, name: el.querySelector(".slot-new").textContent }; }, id);
    expect(s.h).toBe(h0 + 28); expect(s.inside).toBe(true); expect(s.name).not.toBe("");
    expect(await wiresOff(page)).toEqual([]);
    // away from the node: as before
    await page.mouse.move(first.x + first.width / 2, first.y - 300, { steps: 4 });
    await expect(row).toHaveCount(0);
    expect(await page.evaluate(id => deskNode(id).el.offsetHeight, id)).toBe(h0);
    expect(await wiresOff(page)).toEqual([]);
    await page.mouse.move(first.x + first.width / 2, first.y - 2, { steps: 4 });
    await page.mouse.up(); await page.waitForTimeout(100);
    const links = await page.evaluate(id => desk().links.filter(l => l.to === id).map(l => l.from), id);
    expect(links.length).toBe(n0 + 1); expect(links[0]).toBe(fx);
    expect(await page.evaluate(id => deskNode(id).el.offsetHeight, id)).toBe(h0 + 28);
  }
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("a wire pulled out of an input keeps its row under the hand, and goes back where it was", async ({ page }) => {
  const errors = await openApp(page, true);
  const before = await page.evaluate(() => desk().links.filter(l => l.to === "mixer").map(l => l.id)), h0 = await page.evaluate(() => deskNode("mixer").el.offsetHeight);
  await page.mouse.move(...await centre(page, `.dnode[data-id="mixer"] .dn-sock[data-sock="in:${before[1]}"]`)); await page.mouse.down();
  expect(await page.evaluate(() => deskNode("mixer").el.offsetHeight)).toBe(h0);
  expect(await wiresOff(page)).toEqual([]);
  await page.mouse.up(); await page.waitForTimeout(100);
  expect(await page.evaluate(() => desk().links.filter(l => l.to === "mixer").map(l => l.id))).toEqual(before);
  // carried down onto another input in use: it takes that place, and the one there goes
  await page.mouse.move(...await centre(page, `.dnode[data-id="mixer"] .dn-sock[data-sock="in:${before[1]}"]`)); await page.mouse.down();
  const last = before[before.length - 1], at = await centre(page, `.dnode[data-id="mixer"] .dn-sock[data-sock="in:${last}"]`);
  await page.mouse.move(...at, { steps: 8 });
  expect(await page.evaluate(() => deskNode("mixer").el.offsetHeight)).toBe(h0);
  await page.mouse.up(); await page.waitForTimeout(100);
  const now = await page.evaluate(() => desk().links.filter(l => l.to === "mixer").map(l => l.id));
  expect(now).toContain(before[1]); expect(now).not.toContain(last); expect(now.length).toBe(before.length - 1);
  expect(errors).toEqual([]);
});

test("G: the click that puts the nodes down does not touch what is under it", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => { deskPos("mixer").o = [desk().links.find(l => l.to === "mixer").id]; renderDesk(); deskFit([deskNode("mixer"), deskNode("speaker")], true); });
  await page.waitForTimeout(200);
  const look = () => page.evaluate(() => JSON.stringify([state.desk.links, state.desk.nodes.mixer, state.layers, ui.deskTool, ui.view, !!ctxMenu, ui.open || null, ui.playing]));
  for (const sel of [`.dnode[data-id="mixer"] .dn-mute`, `.dnode[data-id="mixer"] .dn-chev`, `.dnode[data-id="mixer"] .num`, `#deskCap [data-dtool="cut"]`, "#crumbAdd", "#btnPlay"]) {
    if (!await page.locator(sel).count()) continue;
    await page.evaluate(() => deskSelect(["speaker"]));
    const was = await look(), at = await centre(page, sel), p0 = await page.evaluate(() => ({ ...deskPos("speaker") }));
    await page.mouse.move(at[0] - 60, at[1] + 30); await page.keyboard.press("g");
    await page.mouse.move(...at, { steps: 3 });
    await page.mouse.click(...at); await page.waitForTimeout(150);
    expect(await look(), sel).toBe(was);
    expect(await page.evaluate(() => [!!deskGrab, deskSel.has("speaker")]), sel).toEqual([false, true]);
    expect(await page.evaluate(() => deskPos("speaker").x), sel).not.toBe(p0.x);
    // the right button: back where it was, and no menu
    const p1 = await page.evaluate(() => ({ ...deskPos("speaker") }));
    await page.keyboard.press("g"); await page.mouse.move(at[0] - 40, at[1] + 40); await page.mouse.click(at[0] - 40, at[1] + 40, { button: "right" });
    await page.waitForTimeout(120);
    expect(await page.evaluate(() => ({ p: { ...deskPos("speaker") }, m: !!ctxMenu })), sel).toEqual({ p: p1, m: false });
  }
  // and once it is down, the controls work again
  const m = `.dnode[data-id="mixer"] .dn-port .dn-mute`;
  await page.evaluate(() => { deskPos("speaker").x += 900; renderDesk(); });
  await page.locator(m).first().click();
  expect(await page.evaluate(() => desk().links.find(l => l.to === "mixer").mute)).toBe(true);
  expect(errors).toEqual([]);
});
