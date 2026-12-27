// SPDX-License-Identifier: GPL-3.0-or-later
// The page inside the iPad app (ios/): the app's side is played by a stand-in for its message handlers.
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const asked = window.asked = [], opened = window.opened = {}, written = window.written = [];
    const none = { postMessage: () => {} };
    const b64 = u8 => { let s = ""; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s); };
    const real = window.fetch.bind(window);
    window.fetch = (url, o) => { (window.fetched = window.fetched || []).push(String(url)); return real(url, o); };
    const file = { postMessage: async m => {
      asked.push(m.do + ":" + (m.path || m.at || 0));
      if (m.do === "asset") { const r = await real(m.path); if (!r.ok) throw new Error("file"); return b64(new Uint8Array(await r.arrayBuffer())); }
      if (m.do === "read") return b64(opened[m.token].subarray(m.at, m.at + m.size));
      if (m.do === "write") { written.push(m); return true; }
      return true;
    } };
    window.webkit = { messageHandlers: { gripRect: none, save: none, midi: none, pencil: none, ready: none, appIcon: none, file } };
  });
});

test("sounds and scripts are asked to the app, not to the network", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(async () => { await wantZone("PIANO"); await loadLame(); await loadMediabunny(); });
  expect(await page.evaluate(() => [zoneBufs.has("PIANO"), !!window.lamejs, !!window.Mediabunny])).toEqual([true, true, true]);
  expect(await page.evaluate(() => (window.fetched || []).filter(u => /samples|rooms|chimera|\.min\.js/.test(u)))).toEqual([]);
  expect(errors).toEqual([]);
});

test("a long export goes to the app in pieces, whole", async ({ page }) => {
  await openApp(page, true);
  const r = await page.evaluate(async () => {
    const all = new Uint8Array(7000001).map((_, i) => i * 7);
    const ok = await saveFile("prova.bin", all);
    const back = written.map(m => new Uint8Array(fromBase64(m.data)));
    let at = 0, same = true;
    for (const p of back) { for (let i = 0; i < p.length; i += 997) if (p[i] !== all[at + i]) same = false; at += p.length; }
    return { ok, pieces: written.map(m => [m.at, m.last]), size: at, same };
  });
  expect(r).toEqual({ ok: true, pieces: [[0, false], [3145728, false], [6291456, true]], size: 7000001, same: true });
});

test("a composition opened with the app is read in pieces and opens", async ({ page }) => {
  const errors = await openApp(page, true);
  const name = await page.evaluate(async () => {
    state.name = "Dal Files"; state.audio = state.audio || [];
    const blob = await doodleBlob(await projectParts(null));
    opened[4] = new Uint8Array(await blob.arrayBuffer());
    state.name = "Un'altra";
    await window.__gp2mOpenPieces("Dal Files.doodle", 4, opened[4].length);
    return state.name;
  });
  expect(name).toBe("Dal Files");
  expect(await page.evaluate(() => asked.filter(a => a.startsWith("close")).length)).toBe(1);
  expect(errors).toEqual([]);
});

test("the app says there is a new version: the bar is in reach, over the library too", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("#galLogo")).toBeVisible();
  await page.waitForTimeout(1200);
  await page.evaluate(() => window.__gp2mUpdate());
  await expect(page.locator("#updateBar")).toBeVisible();
  await page.locator("#updateNow").click({ timeout: 3000 });
  await page.waitForLoadState("load");
  await expect(page.locator("#updateBar")).toBeHidden();
});

test("playing, the desk keeps its wires as a picture until something moves", async ({ page }) => {
  await openApp(page, true);
  await page.evaluate(() => togglePlay());
  await expect.poll(() => page.evaluate(() => ui.playing && !!player), { timeout: 20000 }).toBe(true);
  const draws = ms => page.evaluate(ms => new Promise(ok => { const real = deskWirePaths; let n = 0; deskWirePaths = (...a) => { n++; return real(...a); }; setTimeout(() => { deskWirePaths = real; ok(n); }, ms); }), ms);
  await page.waitForTimeout(500);
  expect(await draws(600)).toBeLessThanOrEqual(2);
  // panned: the picture is taken again, and the canvas shows the wires where they are now
  const same = await page.evaluate(() => { const v = desk().view; v.x += 40; deskApply(); return deskBgKept; });
  expect(same).toBe(false);
  await expect.poll(() => page.evaluate(() => deskBgKept)).toBe(true);
});
