// SPDX-License-Identifier: GPL-3.0-or-later
// The page inside Doodle.exe (windows/): the app's side is played by a stand-in for window.__gp2mWin.
// The real one is tried on Windows by windows/tests/smoke.js.
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const calls = window.calls = { look: [], saved: [] };
    const folder = { postMessage: async m => (m.do === "where" ? { id: "app", kind: "app", path: ["Documenti", "Doodle Music"], ok: true } : m.do === "list" ? [] : m.do === "write" ? (m.last ? [1, 1] : true) : true) };
    window.answer = "prova.bin";
    window.__gp2mWin = {
      memory: 16, file: folder, folder,
      look: (c, dark) => calls.look.push([c, dark]),
      saved: async url => { calls.saved.push((await (await fetch(url)).arrayBuffer()).byteLength); return window.answer; },
    };
  });
});

test("the page knows it is in the Windows app", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(async () => {
    await showFolderSet(); $("#popBoard").hidden = false; syncFolderSet();
    const shown = [...document.querySelectorAll("#folderSet [data-host]")].filter(e => !e.hidden).map(e => e.dataset.host);
    return { where: $("#folderWhere").textContent, shown: [...new Set(shown)], warn: $("#folderWarn").hidden, scale: memScale(), look: calls.look.length > 0 && /^#[0-9a-f]{6}$/.test(calls.look[0][0]), worker: !!(await navigator.serviceWorker.getRegistration()), squeeze: $("#squeezeItem").hidden };
  });
  expect(r).toEqual({ where: "Documenti › Doodle Music", shown: ["win"], warn: true, scale: 8, look: true, worker: false, squeeze: true });
  expect(errors).toEqual([]);
});

test("exports go to Save as, and a cancelled one says so", async ({ page }) => {
  await openApp(page, true);
  const r = await page.evaluate(async () => {
    const first = await saveFile("prova.bin", new Uint8Array(5000));
    window.answer = null;
    return [first, await saveFile("prova.bin", new Uint8Array(10)), calls.saved];
  });
  expect(r).toEqual([true, false, [5000, 10]]);
});
