// SPDX-License-Identifier: GPL-3.0-or-later
// Trama's looks, and every picture of the desk as a video.
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

/* Picture id, drawn off screen as its video is, 20 frames in: [colours seen, share of the picture not its first pixel]. */
const shot = (page, id) => page.evaluate(async id => {
  await zonesReady();
  const parts = await collectParts(false), W = 320, H = 180, rig = visRigMake(id, parts, W, H), cv = Object.assign(document.createElement("canvas"), { width: W, height: H }), c = cv.getContext("2d");
  visRig = rig.map;
  try {
    let t = 0; for (let i = 0; i < 20; i++) { t += 1 / 30; rig.step(t / loopSec(), 1 / 30); }
    if (id === "fl") renderDesk();  // the desk drawn again in the middle does not forget what the video hears
    for (let i = 0; i < 10; i++) { t += 1 / 30; rig.step(t / loopSec(), 1 / 30); }
    rig.paint(c, t / loopSec());
    const d = c.getImageData(0, 0, W, H).data, seen = new Set(); let off = 0;
    for (let i = 0; i < d.length; i += 4) { seen.add((d[i] >> 5) * 64 + (d[i + 1] >> 5) * 8 + (d[i + 2] >> 5)); if (Math.abs(d[i] - d[0]) + Math.abs(d[i + 1] - d[1]) + Math.abs(d[i + 2] - d[2]) > 60) off++; }
    const gen = rig.main && rig.main.gen;
    return { seen: seen.size, off: off / (W * H), bands: gen ? gen.bands.slice() : null, cuts: rig.main && rig.main.weave ? rig.main.weave.cutN : 0 };
  } finally { visRig = null; rig.dispose(); }
}, id);

test("Trama: Sfumature, Linee, Scacchi, Ritagli draw, with a Dimensione, and are kept", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => { const d = deskGraph(); d.extra.push({ id: "wv", kind: "weave", set: {} }); d.nodes.wv = { x: 6000, y: 6000 }; d.links.push({ id: "w1", from: "mixer", out: "o", to: "wv" }); changed(); renderDesk(); deskFit([deskNode("wv")], true); });
  const node = page.locator('.dnode[data-id="wv"]'), style = node.locator("select").first();
  await expect(node.getByText("Size", { exact: true })).toHaveCount(0);
  for (const s of ["grad", "lines", "checks", "cuts"]) {
    await style.selectOption(s);
    await expect(node.getByText("Size", { exact: true })).toHaveCount(1);
    const r = await shot(page, "wv");
    expect(r.seen, s).toBeGreaterThan(5);
    expect(r.off, s).toBeGreaterThan(0.05);
    expect(r.cuts, s).toBeGreaterThan(0);
    expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk.extra.find(x => x.id === "wv").set.style)).toBe(s);
  }
  expect(await page.evaluate(() => paramRange("f:wv:size"))).toEqual([0.5, 2]);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Nebbia, Fluido, Tastiera, an effect and a Mix go into Esporta, and hear what is wired", async ({ page }) => {
  const errors = await openApp(page, true);
  const exp = await page.evaluate(() => {
    const d = deskGraph(), add = (id, kind, set = {}) => { d.extra.push({ id, kind, set }); d.nodes[id] = { x: 6000 + d.extra.length * 300, y: 6000 }; };
    add("wv", "weave", { style: "cuts" }); add("fg", "fog"); add("fl", "fluid"); add("ky", "keys", { fx: "bars" }); add("dt", "dither"); add("mx", "mix");
    for (const id of ["wv", "fg", "fl", "ky"]) d.links.push({ id: "a" + id, from: "mixer", out: "o", to: id });
    d.links.push({ id: "b1", from: "wv", out: "v", to: "dt", port: "img" }, { id: "b2", from: "wv", out: "v", to: "mx", port: "pa" }, { id: "b3", from: "fg", out: "v", to: "mx", port: "pb" });
    changed(); renderDesk();
    return deskExportTarget();
  });
  for (const [id, out] of [["fg", "v"], ["fl", "v"], ["ky", "v"], ["dt", "c"], ["mx", "c"]]) {
    // the wire, dropped on Esporta by its socket
    const r = await page.evaluate(([id, out, exp]) => {
      const ex = deskNode(exp), b = (deskFit([ex], true), ex.el.getBoundingClientRect());
      deskLinkDrop({ kind: "link", dir: "out", node: id, key: out }, b.left + b.width / 2, b.top + b.height / 2);
      const wires = s => s.desk.links.filter(l => l.to === exp && !l.port && (l.out === "v" || l.out === "c")).map(l => [l.from, l.out]);
      return { vis: exportVis(), wires: wires(state), kept: wires(sanitize(JSON.parse(JSON.stringify(state)))), sock: !!deskSock(deskNode(id), "out:" + out) };
    }, [id, out, exp]);
    expect(r).toEqual({ vis: id, wires: [[id, out]], kept: [[id, out]], sock: true });
    const s = await shot(page, id);
    expect(s.seen, id).toBeGreaterThan(1);
    expect(s.off, id).toBeGreaterThan(0.01);
    if (s.bands) expect(Math.max(...s.bands), id).toBeGreaterThan(0.3);
  }
  // and the file: the Mix, as the button of Esporta makes it
  const file = await page.evaluate(async () => {
    state.bars = 1; ui.vidRes = 360; ui.repeats = 1; let got = null; saveFile = async (name, blob) => { got = { name, size: blob.size }; };
    await visExportVideo("mx");
    return { got, left: [...genStates.keys(), ...deskMeterData.keys()].filter(k => k[0] === "~"), rig: visRig, at: rigAt };
  });
  expect(file.got.name).toMatch(/\.(mp4|webm)$/);
  expect(file.got.size).toBeGreaterThan(5000);
  expect([file.left, file.rig, file.at]).toEqual([[], null, null]);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});
