// SPDX-License-Identifier: GPL-3.0-or-later
/* A few hundred random taps, holds, strokes and keys with a fixed seed: no errors, and the
   invariants hold after each step. A failure names the step (what was tapped). */
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

const SKIP = /Elimina|Delete|Importa|Apri|Open|Carica|galDel/i;  // file pickers and deleting projects

for (const seed of [1, 2]) {
  test(`random use, seed ${seed}`, async ({ page }) => {
    test.setTimeout(240_000);
    let r = seed * 7919;
    const rnd = () => (r = (r * 16807) % 2147483647) / 2147483647;
    const errors = await openApp(page);
    const W = page.viewportSize().width, H = page.viewportSize().height;
    let step = "";
    for (let i = 0; i < 250; i++) {
      const x = rnd();
      try {
        if (x < 0.55) {
          const targets = await page.evaluate(() => [...document.querySelectorAll("button, [role=button], input[type=checkbox], input[type=range]")]
            .filter(e => { const b = e.getBoundingClientRect(); if (!b.width || e.closest("[hidden]")) return false; const t = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); return t && (t === e || e.contains(t)); })
            .map(e => { const b = e.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2, `${e.id || e.className || e.tagName} "${(e.getAttribute("aria-label") || e.textContent || "").trim().slice(0, 24)}"`]; }));
          const ok = targets.filter(t => !SKIP.test(t[2]));
          if (!ok.length) continue;
          const [tx, ty, name] = ok[Math.floor(rnd() * ok.length)];
          if (rnd() < 0.15) { step = "hold " + name; await page.mouse.move(tx, ty); await page.mouse.down(); await page.waitForTimeout(700); await page.mouse.up(); }
          else { step = "tap " + name; await page.mouse.click(tx, ty); }
        } else if (x < 0.85) {
          const x0 = W * (0.07 + rnd() * 0.85), y0 = H * (0.11 + rnd() * 0.78), n = 3 + Math.floor(rnd() * 15);
          step = `stroke at ${x0 | 0},${y0 | 0}`;
          await page.mouse.move(x0, y0); await page.mouse.down();
          for (let k = 0; k < n; k++) await page.mouse.move(x0 + k * 12 * (rnd() - 0.3), y0 + k * 8 * (rnd() - 0.5));
          await page.mouse.up();
        } else if (x < 0.93) {
          const key = ["Space", "Escape", "Meta+z", "Meta+Shift+z", "Delete", "ArrowLeft", "ArrowRight", "1", "2", "3"][Math.floor(rnd() * 10)];
          step = "key " + key; await page.keyboard.press(key);
        } else {
          // back to the Scrivania, and maybe into one of its nodes
          step = "Scrivania"; if (await page.evaluate(() => ui.view) !== "desk") await page.click("#crumbDesk", { timeout: 1000 });
          const k = Math.floor(rnd() * 8);
          if (k < 6) { step = "open node " + k; await page.locator(".dnode .dn-head").nth(k).dblclick({ timeout: 1000 }); }
        }
      } catch (e) { /* the target moved or was covered: go on */ }
      await page.waitForTimeout(40 + rnd() * 100);
      const broken = await invariants(page);
      expect(broken, `after step ${i}: ${step}`).toEqual([]);
      expect(errors, `after step ${i}: ${step}`).toEqual([]);
    }
  });
}
