// SPDX-License-Identifier: GPL-3.0-or-later
// Mixing: a track wired to more than one way is heard on all of them; volume and pan sliders
// played live while the loop plays; Ripeti nota off by default; the metronome's own settings.
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

test("a track sent dry and through an effect is heard on both ways", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(async () => {
    const d = deskGraph(), layer = state.layers[0], mix = d.extra.find(x => x.kind === "mixer");
    const fx = { id: "fxtest", kind: "fx", effect: "use_echo", set: {} };
    d.extra.push(fx);
    d.links.push({ id: "wfx1", from: layer.id, out: "o", to: fx.id }, { id: "wfx2", from: fx.id, out: "o", to: mix.id });
    const ways = deskRoutes(null).get(layer.id).ways.map(w => w.fx.join() || "dry").sort();
    const parts = (await collectParts(true)).filter(p => p.id === layer.id).length;
    return { ways, parts };
  });
  expect(got.ways).toEqual(["dry", "fxtest"]);
  expect(got.parts).toBe(2);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("a mixer slider moved while playing is heard at once, then rendered", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.mouse.click(5, 5);
  const got = await page.evaluate(async () => {
    await play();
    for (let i = 0; i < 50 && !loop.parts; i++) await new Promise(r => setTimeout(r, 100));
    const l = state.desk.links.find(x => x.from === state.layers[0].id);
    const f = liveFocusStart("lv:" + l.id);
    if (!f) return { ok: false };
    f.set(0.3);
    const extra = player.extra.length;
    liveFocusEnd(); l.vol = 0.3; changed();
    await ensureLoop();
    for (let i = 0; i < 30 && player.extra; i++) await new Promise(r => setTimeout(r, 100));
    return { ok: true, extra, after: !player.extra };
  });
  expect(got).toEqual({ ok: true, extra: 1, after: true });
  expect(errors).toEqual([]);
});

test("Ripeti nota is off by default and set in the track node", async ({ page }) => {
  const errors = await openApp(page, true);
  expect(await page.evaluate(() => repeatOf({ layer: state.layers[0].id }))).toBe(null);
  const on = await page.evaluate(() => { state.layers[0].repeat = { on: true, every: 0.25, fade: 0.5 }; return repeatOf({ layer: state.layers[0].id }); });
  expect(on).toEqual({ every: 0.25, fade: 0.5 });
  expect(errors).toEqual([]);
});

test("the metronome button opens its volume and sound", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.click("#btnMetro");
  await expect(page.locator(".ctx-menu.metro-set")).toBeVisible();
  await page.locator('.metro-set [data-v="on"]').click();
  await page.locator('.metro-sounds [data-v="cowbell"]').click();
  expect(await page.evaluate(() => [ui.metronome, metroSound(), document.querySelector("#btnMetro").getAttribute("aria-pressed")])).toEqual([true, "cowbell", "true"]);
  expect(errors).toEqual([]);
});
