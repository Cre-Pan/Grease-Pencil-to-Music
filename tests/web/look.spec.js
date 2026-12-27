// SPDX-License-Identifier: GPL-3.0-or-later
// Colori, sfumature e texture: Colore (as Blender's picker), Gradiente (Color Ramp), Texture and
// Immagine make pictures on pink wires; visualizers take them into their colours, their Sfondo and
// their Texture inputs, and give their own picture out as a Video (into Esporta or another node).
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

const setup = () => {
  const d = deskGraph(), mk = (kind, at) => { deskAdd(kind, at); return d.extra[d.extra.length - 1]; };
  const col = mk("color", [6000, 6000]), ramp = mk("ramp", [6000, 6400]), tex = mk("tex", [6000, 6800]), w = mk("weave", [6400, 6200]), sc = mk("scope", [6800, 6200]);
  d.links.push({ id: "wtr", from: "mixer", out: "o", to: w.id }, { id: "wsc", from: "mixer", out: "o", to: sc.id });
  col.set = { h: 0, s: 1, v: 1, a: 1 };  // pure red
  ramp.stops = [{ p: 0, c: "#0000ff" }, { p: 1, c: "#00ff00" }];
  lookLink(d, col.id, "c", w.id, "low");
  lookLink(d, ramp.id, "c", w.id, "bg");
  lookLink(d, tex.id, "c", w.id, "tex");
  lookLink(d, w.id, "v", sc.id, "bg");  // Trama's picture as the ground of Fase
  changed(); renderDesk(); deskFit([deskNode(w.id)], true);
  return { col: col.id, ramp: ramp.id, tex: tex.id, w: w.id, sc: sc.id };
};

test("Colore, Gradiente and Texture feed the inputs of a visualizer", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(setup);
  const got = await page.evaluate(ids => {
    const x = id => deskGraph().extra.find(e => e.id === id), f = 0.3;
    return {
      low: visCol(x(ids.w), "low", "#000000", f),
      mid: visCol(x(ids.w), "mid", "#123456", f),
      rampMid: rampAt(x(ids.ramp), 0.5, f).map(Math.round),
      texIn: lookSlots(x(ids.w)).map(s => s[0]),
      looks: deskIndex().looks.length,
      vid: !!document.querySelector(`.dnode[data-id="${ids.w}"] [data-sock="out:v"]`),
      kept: sanitize(JSON.parse(JSON.stringify(state))).desk.links.filter(l => l.port && l.out !== "i").map(l => l.port).sort(),
    };
  }, ids);
  expect(got.low.slice(0, 3)).toEqual([255, 0, 0]);
  expect(got.mid.slice(0, 3)).toEqual([0x12, 0x34, 0x56]);
  expect(got.rampMid.slice(0, 3)).toEqual([0, 128, 128]);
  expect(got.texIn).toEqual(expect.arrayContaining(["bg", "ink", "low", "tex"]));
  expect(got.looks).toBe(4);
  expect(got.vid).toBe(true);
  expect(got.kept).toEqual(["bg", "bg", "low", "tex"]);
  // the ground of Trama is the gradient: blue on one side, green on the other
  const px = await page.evaluate(id => {
    const n = deskNode(id); weaveDraw(n);
    const c = n.weave.cv.getContext("2d"), W = n.weave.cv.width, H = n.weave.cv.height;
    return [c.getImageData(2, H / 2, 1, 1).data, c.getImageData(W - 3, H / 2, 1, 1).data].map(d => [...d]);
  }, ids.w);
  expect(px[0][2]).toBeGreaterThan(px[0][1]);  // left: blue
  expect(px[1][1]).toBeGreaterThan(px[1][2]);  // right: green
  // every number is animatable: an Oscillatore on the hue turns the colour along the loop
  const hues = await page.evaluate(ids => {
    const d = deskGraph(); deskAdd("lfo", [5600, 6000]); const lfo = d.extra[d.extra.length - 1];
    d.links.push({ id: "wlh", from: lfo.id, out: "o", to: ids.col, param: "f:" + ids.col + ":h" });
    const x = d.extra.find(e => e.id === ids.col);
    return [0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07].map(f => rgbHex(colorAt(x, f)));
  }, ids);
  expect(new Set(hues).size).toBeGreaterThan(2);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Colore takes a colour from its square and hue bar; a Gradiente stop goes with its wire", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(setup);
  await page.evaluate(id => { deskFit([deskNode(id)], true); }, ids.col);
  const sq = page.locator(`.dnode[data-id="${ids.col}"] .dn-sv`);
  await expect(sq).toBeVisible();
  const box = await sq.boundingBox();
  await page.mouse.click(box.x + box.width * 0.5, box.y + box.height * 0.75);
  const sv = await page.evaluate(id => { const s = deskGraph().extra.find(e => e.id === id).set; return [s.s, s.v]; }, ids.col);
  expect(sv[0]).toBeGreaterThan(0.4); expect(sv[0]).toBeLessThan(0.6);
  expect(sv[1]).toBeGreaterThan(0.15); expect(sv[1]).toBeLessThan(0.35);
  const after = await page.evaluate(ids => {
    const d = deskGraph(), ramp = d.extra.find(e => e.id === ids.ramp);
    ramp.stops.push({ p: 0.5, c: "#ff0000" });
    lookLink(d, ids.col, "c", ids.ramp, "s2");
    rampRemoveStop(ramp, 0);
    return { stops: ramp.stops.length, port: d.links.find(l => l.from === ids.col && l.to === ids.ramp).port };
  }, ids);
  expect(after).toEqual({ stops: 2, port: "s1" });
  expect(errors).toEqual([]);
});

test("a visualizer's video is drawn off screen for Esporta, with the pictures that go into it", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(setup);
  const got = await page.evaluate(async ids => {
    const parts = await collectParts(true), rig = visRigMake(ids.sc, parts, 640, 360);
    visRig = rig.map;
    try {
      for (let i = 0; i < 20; i++) rig.step(i / 40, 1 / 30);
      const c = rig.main.cv.getContext("2d"), d = c.getImageData(0, 0, rig.main.cv.width, rig.main.cv.height).data;
      let lit = 0; for (let i = 0; i < d.length; i += 16) if (d[i + 3] > 0) lit++;
      return { nodes: rig.map.size, w: rig.main.cv.width, lit };
    } finally { visRig = null; rig.dispose(); }
  }, ids);
  expect(got.nodes).toBe(2);  // Fase, and Trama for its ground
  expect(got.w).toBe(640);
  expect(got.lit).toBeGreaterThan(1000);
  expect(errors).toEqual([]);
});

test("Texture takes a picture (tiled or once) and Gradiente shows only its chosen stop", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(setup);
  const got = await page.evaluate(async ids => {
    const d = deskGraph(), cv = Object.assign(document.createElement("canvas"), { width: 8, height: 8 }), g = cv.getContext("2d");
    g.fillStyle = "#ff0000"; g.fillRect(0, 0, 8, 8); g.fillStyle = "#0000ff"; g.fillRect(0, 0, 4, 4);
    deskAdd("image", [5600, 6800]); const img = d.extra[d.extra.length - 1]; img.src = cv.toDataURL();
    const tex = d.extra.find(e => e.id === ids.tex);
    lookLink(d, img.id, "c", tex.id, lookFirstSlot(tex, "image"));
    changed(); renderDesk();
    await new Promise(r => setTimeout(r, 200)); lookImg(img); await new Promise(r => setTimeout(r, 200));
    const out = Object.assign(document.createElement("canvas"), { width: 64, height: 64 }), c = out.getContext("2d");
    texFill(c, tex, 64, 64, 0);
    const tiled = [...c.getImageData(0, 0, 64, 64).data].filter((v, i) => i % 4 === 2 && v > 200).length;
    tex.set.repeat = "off"; c.clearRect(0, 0, 64, 64); texFill(c, tex, 64, 64, 0);
    const once = [...c.getImageData(0, 0, 64, 64).data].filter((v, i) => i % 4 === 3 && v > 0).length;
    const ramp = deskNode(ids.ramp).el;
    return { type: tex.set.type, slots: lookSlots(tex).map(s => s[0]), tiled, once, rows: ramp.querySelectorAll(".look-row").length, pos: ramp.querySelectorAll(".num").length };
  }, ids);
  expect(got.type).toBe("image");
  expect(got.slots).toEqual(["img", "paper"]);
  expect(got.tiled).toBeGreaterThan(50);
  expect(got.once).toBeGreaterThan(1000); expect(got.once).toBeLessThan(64 * 64);  // laid once: the edges are not repeated
  expect(got.rows).toBe(1);  // the chosen stop only
  expect(got.pos).toBe(3);  // its Posizione, Angolo, Scorri
  expect(errors).toEqual([]);
});
