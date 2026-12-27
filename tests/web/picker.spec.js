// SPDX-License-Identifier: GPL-3.0-or-later
// Colours and alignment (Ale, 19 Dec): the colour boxes show no code, the picker opens with the
// wheel (any colour, in the same rounded menu, also on iPad), has the eyedropper, Automatico, white,
// grey and black in two rows with no scrolling; the Desk pill has the same margin all round; the
// drop-downs of a node start at the same place.
const { test, expect } = require("@playwright/test");
const helpers = require("./helpers");
const { invariants } = helpers;
const openApp = async (page, desk) => { const errors = await helpers.openApp(page, desk); await page.evaluate(() => setLanguage("it")); return errors; };

test("colour picker: wheel, eyedropper, neutrals, any colour on a track", async ({ page }) => {
  const errors = await openApp(page, true);
  const lid = await page.evaluate(() => state.layers[0].id);
  await page.evaluate(id => { const a = deskNode(id).el.querySelector(".dn-head"); colorPicker(a, () => state.layers[0].color, setLayerColor(state.layers[0])); }, lid);
  const menu = page.locator(".ctx-menu.swatch-menu");
  await expect(menu).toBeVisible();
  // the tools first: wheel, eyedropper, Automatico; then the colours with white, grey and black
  await expect(menu.locator(".swatch-sq").nth(0)).toHaveClass(/swatch-wheel/);
  await expect(menu.locator(".swatch-sq").nth(1)).toHaveClass(/swatch-drop/);
  await expect(menu.locator(".swatch-sq").nth(2)).toHaveClass(/swatch-auto/);
  for (const name of ["Bianco", "Grigio", "Nero"]) await expect(menu.locator(`.swatch-sq[aria-label="${name}"]`)).toHaveCount(1);
  // two rows, nothing to scroll
  const box = await menu.evaluate(m => { const tops = new Set([...m.querySelectorAll(".swatch-sq")].map(b => Math.round(b.getBoundingClientRect().top))); return { rows: tops.size, sx: m.scrollWidth - m.clientWidth, sy: m.scrollHeight - m.clientHeight }; });
  expect(box).toEqual({ rows: 2, sx: 0, sy: 0 });
  // the wheel opens the picker in the same menu; a code typed is the colour of the track
  await menu.locator(".swatch-wheel").click();
  await expect(page.locator(".ctx-menu.color-panel .cp-sv")).toBeVisible();
  await page.locator(".cp-hex").fill("#3366ff");
  expect(await page.evaluate(() => [state.layers[0].color, layerColor(state.layers[0])])).toEqual(["#3366ff", "#3366ff"]);
  // dragging in the square changes it (a pointer, as a finger on iPad)
  const sv = await page.locator(".cp-sv").boundingBox();
  await page.mouse.move(sv.x + sv.width * 0.9, sv.y + sv.height * 0.1); await page.mouse.down();
  await page.mouse.move(sv.x + sv.width * 0.2, sv.y + sv.height * 0.3, { steps: 4 }); await page.mouse.up();
  const c = await page.evaluate(() => state.layers[0].color);
  expect(c).toMatch(/^#[0-9a-f]{6}$/);
  expect(c).not.toBe("#3366ff");
  // kept through a save and an open (sanitize takes any #rrggbb)
  expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).layers[0].color)).toBe(c);
  // back to the colours: black is a colour of the app
  await page.locator(".cp-back").click();
  await page.locator('.swatch-menu .swatch-sq[aria-label="Nero"]').click();
  expect(await page.evaluate(() => state.layers[0].color)).toBe("black");
  // the eyedropper without the browser's own: the next tap takes the colour under it
  await page.evaluate(() => { delete window.EyeDropper; window._picked = null; eyeDropper(v => { window._picked = v; }); });
  await expect(page.locator(".eye-veil")).toHaveCount(1);
  const pill = await page.locator("#crumbDesk").boundingBox();
  await page.mouse.click(pill.x + pill.width / 2, pill.y + 3);
  await expect(page.locator(".eye-veil")).toHaveCount(0);
  expect(await page.evaluate(() => window._picked)).toMatch(/^#[0-9a-f]{6}$/);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("colour boxes without codes; Desk pill and drop-downs aligned", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(() => {
    const d = deskGraph();
    deskAdd("color", [6000, 6000]); const col = d.extra[d.extra.length - 1].id;
    deskAdd("midiin", [6400, 6000]); const mi = d.extra[d.extra.length - 1].id;
    deskAdd("fx:filter", [6800, 6000]); const fl = d.extra[d.extra.length - 1].id;
    renderDesk(); deskFit([deskNode(col), deskNode(mi), deskNode(fl)], true);
    return { col, mi, fl };
  });
  // no #code on any colour bar
  const texts = await page.locator(".look-bar").allTextContents();
  expect(texts.length).toBeGreaterThan(0);
  for (const s of texts) expect(s).not.toMatch(/#?[0-9A-F]{6}/i);
  // the same margin around the Desk pill inside its island
  const m = await page.evaluate(() => { const p = $("#crumbDesk").getBoundingClientRect(), c = $("#crumbDesk").closest(".cap").getBoundingClientRect(); return [p.left - c.left, c.right - p.right, p.top - c.top, c.bottom - p.bottom].map(v => Math.round(v)); });
  if (await page.evaluate(() => $("#crumbSubs").children.length === 0 && getComputedStyle($("#crumbSep")).display === "none")) expect(new Set(m).size).toBe(1);
  // the drop-downs start at the same x in a node, and in the other node too
  const xs = await page.evaluate(ids => [ids.mi, ids.fl].map(id => [...deskNode(id).el.querySelectorAll(".dn-opt .dn-select")].map(s => Math.round(s.getBoundingClientRect().left - deskNode(id).el.getBoundingClientRect().left))), ids);
  expect(new Set(xs[0]).size).toBe(1);
  expect(new Set(xs[1]).size).toBe(1);
  const h = await page.evaluate(id => [...deskNode(id).el.querySelectorAll(".dn-opt .dn-select")].map(s => s.offsetHeight), ids.mi);
  expect(h.every(v => v === 28)).toBe(true);
  expect(errors).toEqual([]);
});
