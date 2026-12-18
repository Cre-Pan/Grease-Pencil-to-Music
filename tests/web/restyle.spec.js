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

test("File and Menu look like every other menu: icons in front, names lined up, no row lines", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.click("#btnActions");
  const rows = await page.evaluate(() => [...document.querySelectorAll("#popActions .item-btn:not([hidden])")].map(r => ({ ico: !!r.querySelector(".mi-ico svg"), x: r.querySelector(".mi-ico + span").getBoundingClientRect().left, line: getComputedStyle(r).borderTopWidth })));
  expect(rows.filter(r => r.ico).length).toBeGreaterThanOrEqual(6);
  expect(new Set(rows.map(r => Math.round(r.x))).size).toBe(1);
  expect(rows.every(r => r.line === "0px")).toBe(true);
  expect(errors).toEqual([]);
});

test("resizing the window lets the islands glide, then stops", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.setViewportSize({ width: 900, height: 800 });
  await expect.poll(() => page.evaluate(() => $("#app").classList.contains("resizing"))).toBe(true);
  await expect.poll(() => page.evaluate(() => $("#app").classList.contains("resizing"))).toBe(false);
  expect(errors).toEqual([]);
});

test("the logo goes back to the library; the library's logo shows who made the app", async ({ page }) => {
  const errors = await openApp(page, true);
  await expect(page.locator("#btnGallery")).toHaveCount(0);
  await page.click("#btnBrand");
  await expect(page.locator("#gallery")).toBeVisible();
  await page.click("#galLogo");
  await expect(page.locator("#popAbout")).toBeVisible();
  // over the library, not under it
  expect(await page.evaluate(() => +getComputedStyle($("#popAbout")).zIndex > +getComputedStyle($("#gallery")).zIndex)).toBe(true);
  await page.click("#galLogo");
  await expect(page.locator("#popAbout")).toBeHidden();
  expect(errors).toEqual([]);
});

test("Now Playing shows the project's name and an artwork, not the web address", async ({ page }) => {
  const errors = await openApp(page, true);
  const md = await page.evaluate(() => navigator.mediaSession && navigator.mediaSession.metadata && { title: navigator.mediaSession.metadata.title, artist: navigator.mediaSession.metadata.artist, art: navigator.mediaSession.metadata.artwork.length });
  test.skip(!md, "no Media Session here");
  expect(md.title).toBe(await page.evaluate(() => state.name));
  expect(md.artist).toBe("Doodle Music");
  expect(md.art).toBeGreaterThan(0);
  await page.evaluate(() => { state.name = "Prova"; syncChrome(); });
  expect(await page.evaluate(() => navigator.mediaSession.metadata.title)).toBe("Prova");
  expect(errors).toEqual([]);
});

test("iPhone: File in the menu, tempo and length behind the position, the tools folded into the current one", async ({ page }) => {
  await page.setViewportSize({ width: 932, height: 430 });
  const errors = await openApp(page, true);
  expect(await page.evaluate(() => isPhone())).toBe(true);
  await expect(page.locator("#btnActions")).toBeHidden();
  await expect(page.locator("#timeCap")).toBeHidden();
  // the position: a tap shows tempo and length, another hides them
  await page.click("#btnClock");
  await expect(page.locator("#timeCap")).toBeVisible();
  await page.click("#btnClock");
  await expect(page.locator("#timeCap")).toBeHidden();
  // the desk tools: only the current one, a tap shows them all, another tool picks it and folds them
  const shown = () => page.evaluate(() => [...document.querySelectorAll("#deskCap [data-dtool]")].filter(b => b.offsetParent).map(b => b.dataset.dtool));
  expect(await shown()).toEqual(["select"]);
  await page.click("#deskCap [data-dtool=select]");
  expect((await shown()).length).toBeGreaterThan(3);
  await page.click("#deskCap [data-dtool=cut]");
  expect(await page.evaluate(() => ui.deskTool)).toBe("cut");
  expect(await shown()).toEqual(["cut"]);
  // File from the menu
  await page.click("#btnMenu");
  await page.click("#actFile");
  await expect(page.locator("#popActions")).toBeVisible();
  // the path in the middle of the top
  await page.keyboard.press("Escape");
  const mid = await page.evaluate(() => { const r = $(".cap-sections").getBoundingClientRect(); return Math.abs(r.left + r.width / 2 - innerWidth / 2); });
  expect(mid).toBeLessThan(4);
  expect(errors).toEqual([]);
});

test("a colour is a type of data: nodes wear the type they give, wires the type they carry", async ({ page }) => {
  const errors = await openApp(page, true);
  const c = await page.evaluate(() => {
    deskAdd("inst", [6000, 6000]); deskAdd("lfo", [6400, 6000]); renderDesk();
    const nc = id => deskNode(id).el.style.getPropertyValue("--nc").toUpperCase(), x = k => state.desk.extra.find(e => e.kind === k).id;
    return { track: nc(state.layers[0].id), mixer: nc("mixer"), speaker: nc("speaker"), inst: nc(x("inst")), lfo: nc(x("lfo")),
      notes: typeColor("notes").toUpperCase(), audio: typeColor("audio").toUpperCase(), instC: typeColor("inst").toUpperCase(), value: typeColor("value").toUpperCase(),
      dot: !!deskNode(state.layers[0].id).el.querySelector(".dn-head .dn-tdot") };
  });
  expect(c.track).toBe(c.notes);
  expect(c.mixer).toBe(c.audio); expect(c.speaker).toBe(c.audio);
  expect(c.inst).toBe(c.instC); expect(c.lfo).toBe(c.value);
  expect(c.dot).toBe(true);  // the track's own colour stays, as a dot
  expect(errors).toEqual([]);
});
