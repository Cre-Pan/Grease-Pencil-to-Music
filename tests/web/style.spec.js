// SPDX-License-Identifier: GPL-3.0-or-later
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

/* Preferenze › Interfaccia › Stile: Giocoso paints the palette, Vetro brings everything back. */
test("Giocoso style: palette tokens, system colours, back to glass", async ({ page }) => {
  const errors = await openApp(page, true);
  const before = await page.evaluate(() => ({ green: SYS.green[0], ground: getComputedStyle(document.documentElement).getPropertyValue("--ground").trim() }));
  for (const pal of Object.keys(await page.evaluate(() => STYLE_PALETTES))) {
    for (const theme of ["light", "dark"]) {
      const got = await page.evaluate(([pal, theme]) => { applyTheme(theme); setStyle("depero", pal); const p = STYLE_PALETTES[pal];
        return { style: document.documentElement.dataset.style, ground: getComputedStyle(document.documentElement).getPropertyValue("--ground").trim().toLowerCase(),
          want: (theme === "dark" ? p.night : p.paper).toLowerCase(), wires: ["audio", "notes", "visual", "inst"].map(k => wireTint(k)), filter: getComputedStyle(document.querySelector(".cap.glass")).backdropFilter }; }, [pal, theme]);
      expect(got.style).toBe("depero");
      expect(got.ground).toBe(got.want);
      expect(got.filter).toBe("none");
      expect(new Set(got.wires).size, `${pal} ${theme}: the wires keep apart`).toBeGreaterThanOrEqual(3);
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
  expect(await page.evaluate(() => [ui.style, ui.stylePal])).toEqual(["depero", "balli"]);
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
  await page.evaluate(() => { ui.style = "depero"; ui.stylePal = "notturno"; ui.bgViz = "fog"; ui.bgVizAmt = 0.3; save(); });
  await page.reload();
  await page.locator(".gal-item:not(.folder) .gal-tile").first().dblclick();
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("desk");
  expect(await page.evaluate(() => [ui.style, ui.stylePal, ui.bgViz, ui.bgVizAmt, document.documentElement.dataset.style])).toEqual(["depero", "notturno", "fog", 0.3, "depero"]);
  await page.evaluate(() => { ui.bgViz = "off"; bgvWake(); });
  await page.waitForTimeout(200);
  expect(await page.evaluate(() => $("#deskViz").hidden && $("#deskVizSand").hidden)).toBe(true);
  expect(errors).toEqual([]);
});

/* The Sfondo node: it takes over the background, with its own look and effects, and keeps its wires to sound. */
/* Nebbia and Fluido are nodes of their own (a Video out); the Sfondo is an output, as Blender's
   Backdrop: the picture that comes into it is the desk's background. */
test("Nebbia node into the Sfondo output: the desk shows it", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => {
    const d = desk(); d.extra.push({ id: "fg", kind: "fog", set: { col_a: "#ff0000", col_b: "#000080" } }, { id: "bgt", kind: "bg", set: {} });
    d.nodes.fg = { x: 6000, y: 6000 }; d.nodes.bgt = { x: 6400, y: 6000 };
    d.links.push({ id: "w1", from: "fg", out: "v", to: "bgt", port: "img" });
    ui.bgViz = "off"; changed(); renderDesk();
  });
  await page.waitForTimeout(600);
  const got = await page.evaluate(() => {
    const c = bgvConfig(), S = genStates.get("fg"), p = bgvPalette(genConfig(desk().extra.find(e => e.id === "fg")));
    return { node: c.node && c.node.id, style: c.style, src: c.src && c.src.id, shown: !$("#deskViz").hidden || !$("#deskVizSand").hidden, drawn: !!(S && S.out.width), a: rgbHex(p[0].map(v => v * 255)), cols: p.length };
  });
  expect(got).toEqual({ node: "bgt", style: "pic", src: "fg", shown: true, drawn: true, a: "#ff0000", cols: 4 });
  await expect(page.locator('.dnode[data-id="fg"] [data-sock="out:v"]')).toBeAttached();
  await expect(page.locator('.dnode[data-id="bgt"] [data-sock="out:v"], .dnode[data-id="bgt"] [data-sock="out:o"]')).toHaveCount(0);  // an output: nothing goes out
  await expect(page.locator('.dnode[data-id="bgt"] .look-in')).toHaveCount(1);  // Immagine: only an input, no box
  await expect(page.locator('.dnode[data-id="bgt"] .dn-bgprev canvas')).toBeAttached();
  // nothing in: nothing shown; muted: back to Preferenze (off)
  await page.evaluate(() => { desk().links = desk().links.filter(l => l.id !== "w1"); changed(); renderDesk(); });
  await page.waitForTimeout(200);
  expect(await page.evaluate(() => [bgvConfig().style, $("#deskViz").hidden])).toEqual(["off", true]);
  await page.evaluate(() => { deskPos("bgt").m = true; renderDesk(); });
  expect(await page.evaluate(() => bgvConfig().node)).toBe(null);
  expect(errors).toEqual([]);
});

/* Dithering, Pixel, Rumore, Sfocatura a grana: one node each, on the pink wires; in a row into the
   Sfondo they are what the desk shows, on any other picture they make a new one. */
test("image effect nodes: a row into the Sfondo, and on a picture", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => {
    const d = desk();
    d.extra.push({ id: "fg", kind: "fog", set: {} }, { id: "bgt", kind: "bg", set: {} }, { id: "dt", kind: "dither", set: { size: 4 } }, { id: "px", kind: "pixel", set: {} },
      { id: "cl", kind: "color", set: { h: 0, s: 0, v: 0.5 } }, { id: "nz", kind: "noise", set: { amt: 1 } }, { id: "bl", kind: "blurn", set: {} });
    d.nodes.fg = { x: 5600, y: 6000 }; d.nodes.bgt = { x: 7200, y: 6000 }; d.nodes.dt = { x: 6400, y: 6000 }; d.nodes.px = { x: 6800, y: 6000 }; d.nodes.cl = { x: 6000, y: 6600 }; d.nodes.nz = { x: 6400, y: 6600 }; d.nodes.bl = { x: 6800, y: 6600 };
    d.links.push({ id: "w1", from: "fg", out: "v", to: "dt", port: "img" }, { id: "w2", from: "dt", out: "c", to: "px", port: "img" }, { id: "w6", from: "px", out: "c", to: "bgt", port: "img" },
      { id: "w3", from: "cl", out: "c", to: "nz", port: "img" }, { id: "w4", from: "nz", out: "c", to: "bl", port: "img" });
    ui.bgViz = "off"; changed(); renderDesk();
  });
  await page.waitForTimeout(700);
  const got = await page.evaluate(() => {
    const c = bgvConfig(), kept = ["w1", "w2", "w3", "w4"].filter(id => desk().links.some(l => l.id === id));
    return { chain: c.chain.map(x => x.id), src: c.src && c.src.id, kept, slots: lookSlots(desk().extra.find(e => e.id === "dt")).map(s => s[0]) };
  });
  expect(got).toEqual({ chain: ["dt", "px"], src: "fg", kept: ["w1", "w2", "w3", "w4"], slots: ["img", "a", "b", "c", "d"] });
  // the grain over a flat colour: no longer flat
  const spread = await page.evaluate(() => {
    const cv = imgFxCanvas(desk().extra.find(e => e.id === "nz"), 0), d = cv.getContext("2d").getImageData(0, 0, cv.width, cv.height).data;
    let lo = 255, hi = 0; for (let i = 0; i < d.length; i += 4) { lo = Math.min(lo, d[i + 1]); hi = Math.max(hi, d[i + 1]); }
    return hi - lo;
  });
  expect(spread).toBeGreaterThan(60);
  // Dithering: its two colours, and only them
  const two = await page.evaluate(() => {
    const d = desk(); d.extra.push({ id: "dt2", kind: "dither", set: {} }); d.nodes.dt2 = { x: 7200, y: 6600 }; d.links.push({ id: "w5", from: "cl", out: "c", to: "dt2", port: "img" });
    const cv = imgFxCanvas(d.extra.find(e => e.id === "dt2"), 0), px = cv.getContext("2d").getImageData(0, 0, cv.width, cv.height).data, seen = new Set();
    for (let i = 0; i < px.length; i += 4) seen.add(rgbHex([px[i], px[i + 1], px[i + 2]]));
    return [...seen].sort();
  });
  expect(two).toEqual(["#1d1b18", "#efe8d8"]);  // a mid grey: half ink, half paper
  await expect(page.locator('.dnode[data-id="dt"] [data-sock="out:c"]')).toBeAttached();
  await expect(page.locator('.dnode[data-id="dt"] .dn-tex canvas')).toBeAttached();
  // muted: the row lets the picture through
  await page.evaluate(() => { deskPos("dt").m = true; renderDesk(); });
  expect(await page.evaluate(() => bgvConfig().chain.map(x => x.id))).toEqual(["px"]);
  expect(errors).toEqual([]);
});
