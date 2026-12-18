// SPDX-License-Identifier: GPL-3.0-or-later
// The engine pass: EQ, Compressore and Stereo in the layer effects and as desk nodes, the Fase
// visualizer, the Voce kept on the device, and what the iPad app tells the page (audio woken
// after a call, memory warnings).
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

test("EQ, Compressore and Stereo change the sound and are offered as effects", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(async () => {
    const n = SR, L = new Float32Array(n), R = new Float32Array(n);
    for (let i = 0; i < n; i++) { L[i] = 0.5 * Math.sin(2 * Math.PI * 80 * i / SR); R[i] = 0.3 * Math.sin(2 * Math.PI * 3000 * i / SR); }
    const rms = x => Math.sqrt(x.reduce((a, v) => a + v * v, 0) / x.length);
    const [eL] = await LayerFX.apply(L, R, SR, { use_eq: true, eq_low: 12 }, 120);
    const [mL, mR] = await LayerFX.apply(L, R, SR, { use_stereo: true, stereo_width: 0 }, 120);
    const loudSoft = new Float32Array(n); for (let i = 0; i < n; i++) loudSoft[i] = (i < n / 2 ? 0.9 : 0.05) * Math.sin(2 * Math.PI * 440 * i / SR);
    const [cL] = await LayerFX.apply(loudSoft, loudSoft, SR, { use_comp: true, comp_threshold: -30, comp_ratio: 10, comp_attack: 2, comp_release: 50 }, 120);
    const before = rms(loudSoft.slice(0, n / 2)) / rms(loudSoft.slice(n / 2)), after = rms(cL.slice(n / 4, n / 2)) / rms(cL.slice(3 * n / 4));
    const ids = deskFxDefs().map(d => d.id);
    return { eq: rms(eL) / rms(L), mono: Math.max(...mL.map((v, i) => Math.abs(v - mR[i]))), before, after, ids, on: LayerFX.active({ use_stereo: true }) };
  });
  expect(got.eq).toBeGreaterThan(2.5);
  expect(got.mono).toBeLessThan(1e-6);
  expect(got.after).toBeLessThan(got.before / 4);
  expect(got.ids).toEqual(expect.arrayContaining(["use_eq", "use_comp", "use_stereo"]));
  expect(got.on).toBe(true);
  // an EQ node between a track and the Mixer: the track is heard through it
  const way = await page.evaluate(async () => {
    const d = deskGraph(), layer = state.layers[0], mix = d.extra.find(x => x.kind === "mixer");
    d.extra.push({ id: "fxeq", kind: "fx", effect: "use_eq", set: { eq_high: -12 } });
    d.links = d.links.filter(l => l.from !== layer.id);
    d.links.push({ id: "weq1", from: layer.id, out: "o", to: "fxeq" }, { id: "weq2", from: "fxeq", out: "o", to: mix.id });
    changed(); renderDesk();
    const ways = deskRoutes(null).get(layer.id).ways.map(w => w.fx.join());
    const parts = (await collectParts(true)).filter(p => p.id === layer.id).length;
    return { ways, parts };
  });
  expect(way.ways).toEqual(["fxeq"]);
  expect(way.parts).toBe(1);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Fase shows the stereo image at the playhead", async ({ page }) => {
  const errors = await openApp(page, true);
  const id = await page.evaluate(() => {
    const d = deskGraph();
    deskAdd("scope", [6000, 6000]); const sc = d.extra[d.extra.length - 1].id;
    d.links.push({ id: "wsc", from: "mixer", out: "o", to: sc });
    changed(); renderDesk(); deskFit([deskNode(sc)], true);
    return sc;
  });
  await expect(page.locator(`.dnode[data-id="${id}"] canvas`)).toBeVisible();
  await page.evaluate(() => play());
  await expect.poll(() => page.evaluate(id => { const n = deskNode(id); return n && n.scope && n.scope.pts ? n.scope.pts.length : 0; }, id), { timeout: 20000 }).toBeGreaterThan(0);
  const corr = await page.evaluate(id => deskNode(id).scope.corr, id);
  expect(corr).toBeGreaterThanOrEqual(-1); expect(corr).toBeLessThanOrEqual(1);
  await page.evaluate(() => stop());
  expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk.extra.some(x => x.kind === "scope"))).toBe(true);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("the Voce sung once is kept on the device", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(async () => {
    const a = new Float32Array([0.1, -0.2, 0.3]);
    voiceDisk.put("vtest-key", { audio: a, lead: 5, words: [[0, 1, "ciao", 0]] }, a.byteLength);
    await new Promise(r => setTimeout(r, 200));
    const back = await voiceDisk.get("vtest-key"), none = await voiceDisk.get("vtest-other");
    return { audio: back && Array.from(back.audio), lead: back && back.lead, none };
  });
  expect(got.audio.map(v => +v.toFixed(3))).toEqual([0.1, -0.2, 0.3]);
  expect(got.lead).toBe(5);
  expect(got.none).toBe(null);
  expect(errors).toEqual([]);
});

test("the iPad app can wake the audio and free memory", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(async () => {
    audio(); await ensureLoop();
    await live.suspend();
    window.__gp2mAudio.wake("test");
    await new Promise(r => setTimeout(r, 1200));
    const running = live.state;
    takeCache.set("x", Promise.resolve(new Float32Array(4)));
    window.__gp2mAudio.memory();
    return { running, takes: takeCache.size, tight: memScale(), loop: !!loop.buffer };
  });
  expect(got.running).toBe("running");
  expect(got.takes).toBe(0);
  expect(got.loop).toBe(true);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});
