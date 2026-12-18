// SPDX-License-Identifier: GPL-3.0-or-later
// iPadOS 27 restyle: Liquid Glass tint (Preferenze › Interfaccia › Vetro), Reduce Transparency, scroll edge.
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

const glassA = page => page.evaluate(() => +getComputedStyle(document.documentElement).getPropertyValue("--glass-a"));

test("Vetro: the glass goes from clear to tinted while the slider moves, and is kept", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => { setLanguage("it"); openPopover("btnBoard"); showSetCat("ui"); });
  const r = page.locator("#inGlass");
  await expect(r).toBeVisible();
  await r.evaluate(el => { el.value = 0; el.dispatchEvent(new Event("input")); });
  const clear = await glassA(page);
  await r.evaluate(el => { el.value = 1; el.dispatchEvent(new Event("input")); });
  const tinted = await glassA(page);
  expect(clear).toBeLessThan(0.4);
  expect(tinted).toBeGreaterThan(0.9);
  expect(await page.locator("#valGlass").textContent()).toBe("colorato");
  // the islands follow at once
  const bg = await page.evaluate(() => getComputedStyle(document.querySelector(".cap.glass, .glass")).backgroundColor);
  expect(bg).toMatch(/0\.9|, 1\)|^rgb\(\d+, \d+, \d+\)$/);
  await page.evaluate(() => save());
  await page.reload();
  await expect.poll(() => glassA(page)).toBeGreaterThan(0.9);
  expect(errors).toEqual([]);
});

test("Reduce Transparency (from the iPad app) makes the glass solid", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => document.documentElement.classList.add("reduce-glass"));
  expect(await glassA(page)).toBeGreaterThan(0.95);
  expect(await page.evaluate(() => getComputedStyle(document.querySelector(".glass")).backdropFilter)).toBe("none");
  expect(errors).toEqual([]);
});
