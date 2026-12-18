// SPDX-License-Identifier: GPL-3.0-or-later
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

/* Preferenze › Interfaccia › Stile: Giocoso paints the palette, Vetro brings everything back. */
test("Giocoso style: palette tokens, system colours, back to glass", async ({ page }) => {
  const errors = await openApp(page, true);
  const before = await page.evaluate(() => ({ green: SYS.green[0], ground: getComputedStyle(document.documentElement).getPropertyValue("--ground").trim() }));
  for (const pal of Object.keys(await page.evaluate(() => PALETTES))) {
    for (const theme of ["light", "dark"]) {
      const got = await page.evaluate(([pal, theme]) => { applyTheme(theme); setStyle("depero", pal); const p = PALETTES[pal];
        return { style: document.documentElement.dataset.style, ground: getComputedStyle(document.documentElement).getPropertyValue("--ground").trim().toLowerCase(),
          want: (theme === "dark" ? p.night : p.paper).toLowerCase(), wires: ["one", "many", "notes"].map(k => wireTint(k)), filter: getComputedStyle(document.querySelector(".cap.glass")).backdropFilter }; }, [pal, theme]);
      expect(got.style).toBe("depero");
      expect(got.ground).toBe(got.want);
      expect(got.filter).toBe("none");
      expect(new Set(got.wires).size, `${pal} ${theme}: the wires keep apart`).toBe(3);
    }
  }
  await page.evaluate(() => { applyTheme("light"); setStyle("glass"); });
  const after = await page.evaluate(() => ({ green: SYS.green[0], ground: getComputedStyle(document.documentElement).getPropertyValue("--ground").trim(), style: document.documentElement.dataset.style }));
  expect(after).toEqual({ ...before, style: undefined });
  expect(errors).toEqual([]);
});

test("Giocoso style: the pickers in Preferenze", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => openPopover("btnBoard"));
  await page.locator('#popBoard [data-cat="ui"]').first().click();
  await expect(page.locator("#paletteItem")).toBeHidden();
  await page.locator('#segStyle button[data-v="depero"]').click();
  await expect(page.locator("#paletteItem")).toBeVisible();
  await expect(page.locator("#glassItem")).toBeHidden();
  await page.locator("#palRow .pal").nth(2).click();
  expect(await page.evaluate(() => [ui.style, ui.palette])).toEqual(["depero", "balli"]);
  await expect(page.locator("#palRow .pal").nth(2)).toHaveAttribute("aria-pressed", "true");
  expect(errors).toEqual([]);
});
