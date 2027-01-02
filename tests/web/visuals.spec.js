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

test("every look of a Trama is a visualizer of its own, and older projects keep theirs", async ({ page }) => {
  const errors = await openApp(page, true);
  const looks = [["fog", "Clouds"], ["ribbon", "Ribbon"], ["weave", "Weave"], ["grad", "Gradients"], ["lines", "Lines"], ["checks", "Checks"], ["cuts", "Cut-outs"]];
  for (const [s, name] of looks) {
    const r = await page.evaluate(s => {
      deskAdd("weave:" + s, [6000, 6000]); const id = [...deskSel][0], d = deskGraph();
      d.links.push({ id: "l" + s, from: "mixer", out: "o", to: id }); changed(); renderDesk();
      const n = deskNode(id), kept = sanitize(JSON.parse(JSON.stringify(state))).desk.extra.find(x => x.id === id);
      return { id, name: deskName(n), head: n.el.querySelector(".dn-name").textContent, icon: !!n.el.querySelector(".dn-head svg"), kept: [kept.kind, kept.set.style] };
    }, s);
    expect(r).toEqual({ id: r.id, name, head: name, icon: true, kept: ["weave", s] });
    if (["grad", "lines", "checks", "cuts"].includes(s)) {
      const p = await shot(page, r.id);
      expect(p.seen, s).toBeGreaterThan(5); expect(p.off, s).toBeGreaterThan(0.05); expect(p.cuts, s).toBeGreaterThan(0);
    }
  }
  // a project of before: a Trama with its Stile and Dimensione (and a second of the same look)
  const old = await page.evaluate(() => {
    const d = deskGraph(); for (const [id, set] of [["o1", { style: "lines", size: 2 }], ["o2", {}]]) { d.extra.push({ id, kind: "weave", set }); d.nodes[id] = { x: 7000, y: 6000 }; }
    renderDesk(); const labels = id => [...deskNode(id).el.querySelectorAll(".num span")].map(e => e.textContent);
    return { a: deskName(deskNode("o1")), b: deskName(deskNode("o2")), la: labels("o1"), lb: labels("o2") };
  });
  expect(old).toEqual({ a: "Lines 2", b: "Clouds 2", la: ["Scale", "Grain", "Size"], lb: ["Scale", "Grain"] });
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Scala: on every visualizer, and it changes the picture", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(() => {
    const d = deskGraph(); return ["meter", "spectrum", "scope", "sand", "fog", "fluid", "keys", "weave:fog", "weave:ribbon", "weave:weave", "weave:lines"].map(k => {
      deskAdd(k, [6000, 6000]); const id = [...deskSel][0]; d.links.push({ id: "l" + id, from: "mixer", out: "o", to: id }); changed(); renderDesk(); return id; });
  });
  for (const id of ids) {
    const r = await page.evaluate(async id => {
      await zonesReady();
      const x = deskGraph().extra.find(e => e.id === id), parts = await collectParts(false), W = 320, H = 180, out = [];
      for (const scale of [1, 0.4]) {
        x.set.scale = scale; const rig = visRigMake(id, parts, W, H), cv = Object.assign(document.createElement("canvas"), { width: W, height: H }); visRig = rig.map;
        try { for (let i = 1; i < 12; i++) rig.step(i / 30 / loopSec(), 1 / 30); rig.paint(cv.getContext("2d"), 0.1); out.push(cv.getContext("2d").getImageData(0, 0, W, H).data); } finally { visRig = null; rig.dispose(); }
      }
      let diff = 0; for (let i = 0; i < out[0].length; i += 4) if (Math.abs(out[0][i] - out[1][i]) + Math.abs(out[0][i + 1] - out[1][i + 1]) + Math.abs(out[0][i + 2] - out[1][i + 2]) > 24) diff++;
      renderDesk();
      return { kind: x.kind, diff: diff / (W * H), range: paramRange("f:" + id + ":scale"), slider: [...deskNode(id).el.querySelectorAll(".num")].some(e => e.textContent.startsWith("Scale") && e.textContent.includes("0.40")), kept: sanitize(JSON.parse(JSON.stringify(state))).desk.extra.find(e => e.id === id).set.scale };
    }, id);
    expect(r.diff, r.kind).toBeGreaterThan(0.002);
    expect(r).toEqual({ ...r, range: [0.2, 3], slider: true, kept: 0.4 });
  }
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("the Sfondo shows a visualizer with the pixels of the screen", async ({ page }) => {
  const errors = await openApp(page, true);
  for (const k of ["weave:lines", "sand", "fog"]) {
    const r = await page.evaluate(async k => {
      const d = deskGraph(); d.extra = d.extra.filter(x => x.kind !== "bg"); deskAdd(k, [6000, 6000]); const id = [...deskSel][0];
      d.extra.push({ id: "bb" + id, kind: "bg", set: {} }); d.nodes["bb" + id] = { x: 6400, y: 6000 };
      d.links.push({ id: "q" + id, from: "mixer", out: "o", to: id }, { id: "r" + id, from: id, out: "v", to: "bb" + id, port: "img" });
      changed(); renderDesk(); bgvWake();
      await new Promise(r => setTimeout(r, 700));
      const box = bgv.cv.getBoundingClientRect(), dpr = Math.min(devicePixelRatio, 3840 / Math.max(box.width, box.height)) * bgv.ease, src = k === "fog" ? genStates.get(id).out : visBigs.get(id).cv;
      return { want: Math.round(box.width * dpr), bg: bgv.cv.width, src: src.width };
    }, k);
    expect(r.bg, k).toBe(r.want); expect(Math.abs(r.src - r.want), k).toBeLessThan(2);
  }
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
