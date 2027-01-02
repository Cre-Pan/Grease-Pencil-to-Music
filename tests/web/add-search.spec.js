// SPDX-License-Identifier: GPL-3.0-or-later
// Maiusc+A, then typing: the search of the Add menu (Ale, 2 Jan 2027).
const { test, expect } = require("@playwright/test");
const helpers = require("./helpers");
const openApp = async page => { const errors = await helpers.openApp(page, true); await page.evaluate(() => setLanguage("it")); return errors; };
const names = page => page.evaluate(() => [...document.querySelectorAll(".ctx-found .menu-item span:not(.mi-ico)")].map(e => e.textContent));
const extras = page => page.evaluate(() => state.desk.extra.map(x => x.effect || x.kind));

test("Maiusc+A and typing finds a node and adds it where the mouse is", async ({ page }) => {
  const errors = await openApp(page);
  const before = await page.evaluate(() => [state.desk.extra.length, state.layers.length, Object.keys(state.desk.nodes).length, ui.deskTool]);
  await page.mouse.move(600, 300);
  await page.keyboard.down("Shift"); await page.keyboard.down("A"); await page.keyboard.down("A");  // kept down a moment: no A in the search
  await page.keyboard.up("A"); await page.keyboard.up("Shift");
  await expect(page.locator(".ctx-find input")).toBeFocused();
  await expect(page.locator(".ctx-find input")).toHaveValue("");
  expect(await page.evaluate(() => ctxMenu.scrollWidth - ctxMenu.clientWidth)).toBe(0);  // nothing wider than the menu
  // the letters of desk shortcuts (a, d, e, x, k, m, h) only search
  await page.keyboard.type("adexkmh");
  expect(await names(page)).toEqual([]);
  await expect(page.locator(".ctx-none")).toBeVisible();
  for (let i = 0; i < 7; i++) await page.keyboard.press("Backspace");
  expect(await page.evaluate(() => [state.desk.extra.length, state.layers.length, Object.keys(state.desk.nodes).length, ui.deskTool])).toEqual(before);
  await expect(page.locator(".ctx-menu > .menu-item").first()).toBeVisible();  // empty again: the sections are back
  await page.keyboard.type("river");
  expect((await names(page))[0]).toBe("Riverbero");
  await page.keyboard.press("Enter");
  expect(await page.evaluate(() => !!ctxMenu)).toBe(false);
  expect((await extras(page)).slice(-1)).toEqual(["reverb"]);
  const at = await page.evaluate(() => { const n = state.desk.nodes[[...deskSel][0]], m = deskToWorld(600, 300); return [n.x + DESK_X_W / 2 - m[0], n.y + DESK_HEAD / 2 - m[1]]; });
  for (const d of at) expect(Math.abs(d)).toBeLessThan(2);
  expect(errors).toEqual([]);
});

test("accents, arrows, Esc, and the computer keyboard playing notes", async ({ page }) => {
  const errors = await openApp(page);
  await page.evaluate(() => { ui.pcKeys = true; window.played = 0; const f = noteOn; noteOn = (...a) => { window.played++; return f(...a); }; });
  await page.mouse.move(600, 300); await page.keyboard.press("Shift+A");
  await page.keyboard.type("probabilita");
  expect(await names(page)).toEqual(["Probabilità"]);
  await page.keyboard.press("Escape");
  expect(await page.evaluate(() => !!ctxMenu)).toBe(false);
  // from the button: no focus by itself (the iPad would raise its keyboard), the first letter goes there
  await page.evaluate(() => atPoint(500, 300, a => deskAddMenu(a, [0, 0])));
  await expect(page.locator(".ctx-menu:not(.gone) .ctx-find input")).not.toBeFocused();
  await page.keyboard.type("mix");
  const list = await names(page);
  expect(list.slice(0, 2)).toEqual(["Mixer", "Mix A/B"]);
  await page.keyboard.press("ArrowDown"); await page.keyboard.press("Enter");
  expect((await extras(page)).slice(-1)).toEqual(["mix"]);
  expect(await page.evaluate(() => window.played)).toBe(0);
  expect(await helpers.invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});
