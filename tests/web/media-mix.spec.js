// SPDX-License-Identifier: GPL-3.0-or-later
// Video on the desk, Mix with pictures, Sfondo with Scala and Posizione, Teletrasporto with many
// slots of mixed kinds, a Numero through Inverti moving a slider while stopped.
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

/* a picture of one colour, as a data URL (an Immagine node takes it) */
const solid = col => { const cv = document.createElement("canvas"); cv.width = cv.height = 32; const c = cv.getContext("2d"); c.fillStyle = col; c.fillRect(0, 0, 32, 32); return cv.toDataURL("image/png"); };

test("a Video node into the Sfondo, moved by Scala and Posizione", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(async () => {
    // one second of a red picture as a WebM, made here
    const cv = document.createElement("canvas"); cv.width = 160; cv.height = 90;
    const c = cv.getContext("2d"), rec = new MediaRecorder(cv.captureStream(30), { mimeType: "video/webm" }), parts = [];
    rec.ondataavailable = e => parts.push(e.data);
    const tick = setInterval(() => { c.fillStyle = "#ff0000"; c.fillRect(0, 0, 160, 90); }, 20);
    rec.start(); await new Promise(r => setTimeout(r, 700)); rec.stop(); await new Promise(r => { rec.onstop = r; }); clearInterval(tick);
    const file = new File(parts, "rosso.webm", { type: "video/webm" });
    await deskAddMedia(file, [0, 0]);
    const d = deskGraph(), v = d.extra.find(e => e.kind === "video");
    deskAdd("bg", [500, 0]); const bg = d.extra[d.extra.length - 1];
    lookLink(d, v.id, "c", bg.id, "img"); changed(); renderDesk();
    return { v: v.id, bg: bg.id };
  });
  await expect.poll(() => page.evaluate(id => !!lookVid(deskGraph().extra.find(e => e.id === id)), ids.v), { timeout: 10000 }).toBe(true);
  const px = async () => page.evaluate(async () => { bgvWake(); await new Promise(r => setTimeout(r, 300)); const pc = bgv.picCv, c = pc.getContext("2d"); return [[...c.getImageData(pc.width / 2, pc.height / 2, 1, 1).data], [...c.getImageData(3, 3, 1, 1).data]]; });
  let [mid, corner] = await px();
  expect(mid[0]).toBeGreaterThan(200); expect(mid[1]).toBeLessThan(60);
  expect(corner[0]).toBeGreaterThan(200); expect(corner[1]).toBeLessThan(60);  // it covers the desk
  await page.evaluate(id => { deskGraph().extra.find(e => e.id === id).set = { scale: 0.4, px: 0.5, py: 0 }; }, ids.bg);
  [mid, corner] = await px();
  expect(corner[1]).toBeGreaterThan(120);  // smaller: the corner is the ground again
  const right = await page.evaluate(() => { const pc = bgv.picCv; return [...pc.getContext("2d").getImageData(pc.width * 0.75, pc.height / 2, 1, 1).data]; });
  expect(right[0]).toBeGreaterThan(200); expect(right[1]).toBeLessThan(60);  // moved to the right
  // the node shows the video and the Sfondo has its sliders; saved and read again it stays
  await expect(page.locator(`.dnode[data-id="${ids.v}"] video`)).toHaveCount(1);
  const kept = await page.evaluate(ids => { const s = sanitize(JSON.parse(JSON.stringify(state))); return [!!s.desk.extra.find(e => e.id === ids.v).media, (ui.media || []).some(m => m.place === "node")]; }, ids);
  expect(kept).toEqual([true, true]);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Mix mixes two pictures: Fattore and Fusione", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(solid => {
    const mk = eval(solid), d = deskGraph(), add = (k, at) => { deskAdd(k, at); return d.extra[d.extra.length - 1]; };
    const a = add("image", [0, 0]), b = add("image", [0, 400]), mix = add("mix", [400, 200]), bg = add("bg", [800, 200]);
    a.src = mk("#ff0000"); b.src = mk("#0000ff");
    lookLink(d, a.id, "c", mix.id, "pa"); lookLink(d, b.id, "c", mix.id, "pb"); lookLink(d, mix.id, "c", bg.id, "img");
    changed(); renderDesk();
    return { mix: mix.id, bg: bg.id };
  }, `(${solid})`);
  await page.waitForTimeout(400);
  const at = fac => page.evaluate(([id, fac]) => { const x = deskGraph().extra.find(e => e.id === id); x.set = { ...(x.set || {}), fac }; const cv = lookMixCanvas(x, 0); return [...cv.getContext("2d").getImageData(240, 135, 1, 1).data]; }, [ids.mix, fac]);
  expect((await at(0)).slice(0, 3)).toEqual([255, 0, 0]);
  expect((await at(1)).slice(0, 3)).toEqual([0, 0, 255]);
  const half = await at(0.5);
  expect(Math.abs(half[0] - 128)).toBeLessThan(4); expect(Math.abs(half[2] - 128)).toBeLessThan(4);
  // the node is a picture node now: its Immagine out, A and B in, a preview; the Sfondo shows it
  await expect(page.locator(`.dnode[data-id="${ids.mix}"] [data-sock="out:c"]`)).toHaveCount(1);
  expect(await page.evaluate(id => bgvConfig().src.id === id, ids.mix)).toBe(true);
  const screen = await page.evaluate(id => { const x = deskGraph().extra.find(e => e.id === id); x.set.blend = "multiply"; x.set.fac = 1; return [...lookMixCanvas(x, 0).getContext("2d").getImageData(240, 135, 1, 1).data]; }, ids.mix);
  expect(screen.slice(0, 3)).toEqual([0, 0, 0]);  // red times blue
  expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk.links.filter(l => l.port === "pa" || l.port === "pb" || l.port === "img").length)).toBe(3);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Teletrasporto: as many outs as wires in, each its own kind", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(solid => {
    const mk = eval(solid), d = deskGraph(), add = (k, at) => { deskAdd(k, at); return d.extra[d.extra.length - 1]; };
    const lay = state.layers[0].id, sp = d.extra.find(e => e.kind === "speaker");
    const t1 = add("tele", [0, 0]), t2 = add("tele", [600, 0]), img = add("image", [-400, 200]), lfo = add("lfo", [-400, 500]), bg = add("bg", [1000, 300]);
    img.src = mk("#00ff00");
    d.links = d.links.filter(l => l.from !== lay);  // the track only through the Teletrasporto
    d.links.push({ id: "wa", from: lay, out: "o", to: t1.id, port: "t1" }, { id: "wb", from: img.id, out: "c", to: t1.id, port: "t2" }, { id: "wc", from: lfo.id, out: "o", to: t1.id, port: "t3" });
    d.links.push({ id: "wd", from: t2.id, out: "t1", to: sp.id }, { id: "we", from: t2.id, out: "t2", to: bg.id, port: "img" }, { id: "wf", from: t2.id, out: "t3", to: bg.id, param: "f:" + bg.id + ":amt" });
    changed(); renderDesk();
    const idx = deskIndex(), routes = deskRoutes();
    return {
      slots: teleSlots(1), types: ["t1", "t2", "t3"].map(s => wireType({ from: t2.id, out: s })),
      heard: routes.has(lay) && routes.get(lay).ways.length, pic: (imageAt(bg.id, "img") || {}).kind, driven: !!paramFn("f:" + bg.id + ":amt", 1),
      audioOnly: idx.links.filter(l => l.from === t2.id).map(l => l.id), rows: document.querySelectorAll(`.dnode[data-id="${t2.id}"] .tele-row`).length,
      kept: sanitize(JSON.parse(JSON.stringify(state))).desk.links.filter(l => ["wa", "wb", "wc", "wd", "we", "wf"].includes(l.id)).map(l => l.port || l.out).sort(),
      bg: bgvConfig().src && bgvConfig().src.id === img.id, t1: t1.id, t2: t2.id,
    };
  }, `(${solid})`);
  expect(r.slots).toEqual(["t1", "t2", "t3"]);
  expect(r.types).toEqual(["audio", "visual", "value"]);
  expect(r.heard).toBe(1);
  expect(r.pic).toBe("image");
  expect(r.driven).toBe(true);
  expect(r.audioOnly).toEqual(["wd"]);
  expect(r.rows).toBe(3);
  expect(r.bg).toBe(true);
  expect(r.kept).toEqual(["img", "t1", "t1", "t2", "t3", "t3"]);
  // an older project: its wires in each get a slot, the out the first
  const old = await page.evaluate(ids => {
    const s = JSON.parse(JSON.stringify(state));
    for (const l of s.desk.links) { if (l.to === ids.t1) delete l.port; if (l.id === "wd") l.out = "o"; }
    const q = sanitize(s).desk.links;
    return [q.filter(l => l.to === ids.t1).map(l => l.port).sort(), q.find(l => l.id === "wd").out];
  }, r);
  expect(old).toEqual([["t1", "t2", "t3"], "t1"]);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Numero into Inverti into a slider: it moves at once, stopped", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(() => {
    const d = deskGraph(), add = (k, at) => { deskAdd(k, at); return d.extra[d.extra.length - 1]; };
    const num = add("num", [0, 0]), inv = add("inv", [400, 0]), mix = add("mix", [800, 0]);
    d.links.push({ id: "w1", from: num.id, out: "o", to: inv.id, param: "f:" + inv.id + ":in" }, { id: "w2", from: inv.id, out: "o", to: mix.id, param: "f:" + mix.id + ":fac" });
    changed(); renderDesk(); deskFit([deskNode(num.id), deskNode(mix.id)], true);
    return { num: num.id, mix: mix.id };
  });
  await page.waitForTimeout(300);
  const fac = page.locator(`.dnode[data-id="${ids.mix}"] .num.driven b`).first();
  const before = await fac.textContent();
  const sl = page.locator(`.dnode[data-id="${ids.num}"] .num`).first(), box = await sl.boundingBox();
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height / 2); await page.mouse.down();
  for (let k = 1; k <= 6; k++) await page.mouse.move(box.x + box.width * (0.5 + k * 0.07), box.y + box.height / 2);
  await page.waitForTimeout(100);
  const during = await fac.textContent();  // still holding the slider
  await page.mouse.up();
  expect(during).not.toBe(before);
  expect(await page.evaluate(() => ui.playing)).toBe(false);
  expect(errors).toEqual([]);
});

test("a Teletrasporto slot nobody takes out leaves the others sounding", async ({ page }) => {
  await openApp(page, true);
  const got = await page.evaluate(() => {
    const d = deskGraph(), add = (k, at) => { deskAdd(k, at); return d.extra[d.extra.length - 1]; };
    const [a, b] = trackRows().slice(0, 2).map(r => r.id), t1 = add("tele", [0, 0]), t2 = add("tele", [600, 0]);
    const spk = d.extra.find(x => x.kind === "speaker");
    d.links = d.links.filter(l => ![a, b].includes(l.from) || l.out === "i");
    d.links.push({ id: "wa", from: a, out: "o", to: t1.id, port: "t1" }, { id: "wb", from: b, out: "o", to: t1.id, port: "t2" },
      { id: "wo", from: t2.id, out: "t2", to: spk.id });
    changed(); renderDesk();
    const routes = deskRoutes(null, true), live = deskLiveSet();
    return { a: routes.has(a), b: routes.has(b), wire: live.links.has("wb"), dead: live.links.has("wa") };
  });
  expect(got).toEqual({ a: false, b: true, wire: true, dead: false });
});
