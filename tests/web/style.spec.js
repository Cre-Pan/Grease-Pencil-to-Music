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

/* Sfondo della scrivania: each animated background shows on the desk only, and the choices survive a reload. */
test("animated desk background: Nebbia, Fluido, Sabbia, kept after reload", async ({ page }) => {
  const errors = await openApp(page, true);
  for (const kind of ["fog", "fluid", "sand"]) {
    await page.evaluate(k => { ui.bgViz = k; bgvWake(); }, kind);
    await page.waitForTimeout(400);
    const vis = await page.evaluate(() => ({ gl: !$("#deskViz").hidden, sand: !$("#deskVizSand").hidden, on: $("#viewDesk").classList.contains("viz-on") }));
    expect(vis.on).toBe(true);
    expect(vis.gl || vis.sand).toBe(true);  // WebGL 2 draws all three (with effects); without it, only the sand, on its own canvas
  }
  await page.evaluate(() => { ui.style = "depero"; ui.palette = "notturno"; ui.bgViz = "fog"; ui.bgVizAmt = 0.3; save(); });
  await page.reload();
  await page.locator(".gal-item:not(.folder) .gal-tile").first().dblclick();
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("desk");
  expect(await page.evaluate(() => [ui.style, ui.palette, ui.bgViz, ui.bgVizAmt, document.documentElement.dataset.style])).toEqual(["depero", "notturno", "fog", 0.3, "depero"]);
  await page.evaluate(() => { ui.bgViz = "off"; bgvWake(); });
  await page.waitForTimeout(200);
  expect(await page.evaluate(() => $("#deskViz").hidden && $("#deskVizSand").hidden)).toBe(true);
  expect(errors).toEqual([]);
});

/* The Sfondo node: it takes over the background, with its own look and effects, and keeps its wires to sound. */
test("Sfondo node: drives the background, settings and effects", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => {
    const d = desk(); d.extra.push({ id: "bgt", kind: "bg", set: { style: "fog", pix: 8, dither: "bayer", noise: 0.3, cols: "custom", col_a: "red", col_b: "navy" } });
    d.nodes.bgt = { x: 6000, y: 6000 }; ui.bgViz = "off"; changed(); renderDesk();
  });
  await page.waitForTimeout(400);
  const got = await page.evaluate(() => { const c = bgvConfig(); return { node: c.node && c.node.id, style: c.style, pix: c.fx.pix, mode: c.fx.mode, shown: !$("#deskViz").hidden || !$("#deskVizSand").hidden, cols: bgvPalette(c).length }; });
  expect(got).toEqual({ node: "bgt", style: "fog", pix: 8, mode: 1, shown: true, cols: 3 });  // two chosen, a third added (at least three)
  await expect(page.locator('.dnode[data-id="bgt"] .dn-vswitch button[data-v="fog"]')).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator('.dnode[data-id="bgt"] .dn-bgprev canvas')).toBeAttached();
  // muted: back to Preferenze (off)
  await page.evaluate(() => { deskPos("bgt").m = true; renderDesk(); });
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => bgvConfig().node)).toBe(null);
  expect(errors).toEqual([]);
});
