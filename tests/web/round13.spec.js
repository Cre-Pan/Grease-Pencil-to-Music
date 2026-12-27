// SPDX-License-Identifier: GPL-3.0-or-later
// Round 13 (desk polish): the clock past 10 s, wires the same at every zoom, Preferenze › Interfaccia
// for the desk (live), the menus with icons and separators, Shift+A, the Cornice tool (box, name,
// colour dot), Appunti in Markdown, the sections sliding out of Scrivania, sliders that keep still
// while the desk moves, the room made for a wire carried over a list of inputs, the squeeze pie.
const { test, expect } = require("@playwright/test");
const helpers = require("./helpers");
const { invariants } = helpers;
const openApp = async (page, desk) => { const errors = await helpers.openApp(page, desk); await page.evaluate(() => setLanguage("it")); return errors; };

async function touch(page) {
  const cdp = await page.context().newCDPSession(page);
  const send = (type, pts) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints: pts.map(([id, x, y]) => ({ id, x, y, radiusX: 4, radiusY: 4, force: 0.5 })) });
  return { send };
}
/* A spot of the empty desk, in page pixels. */
async function emptyDesk(page, from = 0) {
  return page.evaluate(from => {
    const r = deskEl.getBoundingClientRect(), out = [];
    for (let y = r.top + 80; y < r.bottom - 80; y += 23) for (let x = r.left + 30; x < r.right - 30; x += 29) {
      const free = (x, y) => { const e = document.elementFromPoint(x, y); return e && e.tagName === "CANVAS" && !!e.closest("#viewDesk") && !e.closest(".dnode, .dtie, #deskDock, .kbd-dock, .cap"); };
      if ([[0, 0], [-20, 0], [20, 0], [0, 20], [0, -20], [120, 90]].every(([dx, dy]) => free(x + dx, y + dy))) out.push([x, y]);
    }
    return out[Math.min(out.length - 1, from)];
  }, from);
}
const menuItems = page => page.evaluate(() => [...document.querySelectorAll(".ctx-menu:not(.ctx-sub) > .menu-item, .ctx-menu:not(.ctx-sub) > .ctx-sep")].map(e => e.classList.contains("ctx-sep") ? "|" : (e.querySelector(".mi-ico svg") ? "◆" : "") + e.querySelector("span:not(.mi-ico)").textContent));

test("the clock in seconds never shows 0:010.0", async ({ page }) => {
  const errors = await openApp(page, true);
  expect(await page.evaluate(() => [fmtTime(9.97), fmtTime(9.99), fmtTime(10), fmtTime(59.96), fmtTime(61.25), fmtTime(0)])).toEqual(["0:09.9", "0:09.9", "0:10.0", "0:59.9", "1:01.2", "0:00.0"]);
  expect(errors).toEqual([]);
});

test("a wire keeps its shape and its thickness at every zoom", async ({ page }) => {
  const errors = await openApp(page, true);
  const shape = z => page.evaluate(z => {
    desk().view = { ...desk().view, z }; deskApply();
    const v = desk().view, w = deskWirePaths().find(w => !w.value && w.lines[0].length > 10);
    return w.lines[0].map(([x, y]) => [(x - v.x) / v.z, (y - v.y) / v.z]);  // back on the desk
  }, z);
  const near = await shape(1), far = await shape(0.15);
  const worst = Math.max(...near.map((p, i) => Math.hypot(p[0] - far[i][0], p[1] - far[i][1])));
  expect(worst).toBeLessThan(1);
  expect(errors).toEqual([]);
});

test("Preferenze › Interfaccia holds how the desk looks, and the desk changes at once", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.click("#crumbDesk").catch(() => {});
  // a second tap on the knife opens it there
  await page.click('#deskCap [data-dtool="cut"]'); await page.click('#deskCap [data-dtool="cut"]');
  await expect(page.locator("#popBoard")).toBeVisible();
  await expect(page.locator('.set-cat[data-cat="ui"]')).toBeVisible();
  await page.click('#segWireShape [data-v="line"]');
  expect(await page.evaluate(() => wireOpt().shape)).toBe("line");
  const w0 = await page.evaluate(() => deskNode("mixer").el.offsetWidth);
  await page.evaluate(() => { const r = $("#inNodeSize"); r.value = 1.4; r.dispatchEvent(new Event("input")); });
  expect(await page.evaluate(() => deskNode("mixer").el.offsetWidth)).toBeGreaterThan(w0 * 1.3);
  // a palette for the types of data: nodes and wires change with it
  const nc0 = await page.evaluate(() => deskNode("mixer").el.style.getPropertyValue("--nc"));
  await page.click('.pal-btn[data-v="girasole"]');
  expect(await page.evaluate(() => ui.palette)).toBe("girasole");
  const nc1 = await page.evaluate(() => deskNode("mixer").el.style.getPropertyValue("--nc"));
  expect(nc1).not.toBe(nc0);
  expect(nc1.toUpperCase()).toBe(await page.evaluate(() => typeColor("audio").toUpperCase()));
  expect(errors).toEqual([]);
});

test("menus: icons on the main actions, separators between subjects, no Rinomina on a filter", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => { deskAdd("fx:filter"); });
  const id = await page.evaluate(() => [...deskSel][0]);
  await page.evaluate(id => atPoint(400, 300, a => deskNodeMenu(deskNode(id), a)), id);
  const items = await menuItems(page);
  expect(items).toEqual(["◆Muto", "◆Duplica", "|", "Comprimi", "|", "◆Elimina"]);
  await page.keyboard.press("Escape"); await page.evaluate(() => closeContextMenu());
  // Shift+A: Ingressi and Uscite, the families, then Teletrasporto and Appunti; Cornice is a tool now
  await page.evaluate(() => atPoint(400, 300, a => deskAddMenu(a, [0, 0])));
  expect(await menuItems(page)).toEqual(["◆Ingressi", "◆Uscite", "◆Immagini dalla musica", "|", "◆Mixer", "◆Effetti", "◆Modificatori", "◆Note", "◆Generatori", "◆Colori e texture", "◆Effetti immagine", "◆Valori", "|", "◆Teletrasporto", "◆Appunti"]);
  await page.locator(".ctx-menu .menu-item", { hasText: "Ingressi" }).click();
  const sub = await page.evaluate(() => [...document.querySelectorAll(".ctx-sub > .menu-item, .ctx-sub > .ctx-sep")].map(e => e.classList.contains("ctx-sep") ? "|" : e.querySelector("span:not(.mi-ico)").textContent));
  expect(sub).toEqual(["Traccia", "Beat", "Strumento", "|", "Audio…", "Voce", "Importa MIDI…", "|", "Ingresso MIDI", "Immagine…", "Video…"]);
  expect(await page.evaluate(() => document.body.innerText.includes("Cornice"))).toBe(false);
  expect(errors).toEqual([]);
});

test("Cornice: a tool that boxes a frame, a tap on its name renames it, its dot changes the colour", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.click('#deskCap [data-dtool="frame"]');
  const [x, y] = await emptyDesk(page);
  const n0 = await page.evaluate(() => deskGraph().extra.filter(x => x.kind === "frame").length);
  await page.mouse.move(x, y); await page.mouse.down();
  for (let k = 1; k <= 8; k++) await page.mouse.move(x + 15 * k, y + 11 * k);
  await page.mouse.up();
  const f = await page.evaluate(() => deskGraph().extra.filter(x => x.kind === "frame").pop());
  expect(await page.evaluate(() => deskGraph().extra.filter(x => x.kind === "frame").length)).toBe(n0 + 1);
  const z = await page.evaluate(() => desk().view.z);
  expect(Math.abs(f.w - Math.max(160, 120 / z))).toBeLessThan(4);
  // the resize arc outside its corner
  const out = await page.evaluate(id => { const el = deskNode(id).el, a = el.querySelector(".dframe-grip .arc").getBoundingClientRect(), b = el.getBoundingClientRect(); return [a.right > b.right, a.bottom > b.bottom]; }, f.id);
  expect(out).toEqual([true, true]);
  await page.click('#deskCap [data-dtool="select"]');
  await page.locator(`.dnode[data-id="${f.id}"] .dn-name`).click();
  await expect(page.locator(".dn-name-edit")).toBeFocused();
  await page.keyboard.press("Control+A"); await page.keyboard.type("Ritornello"); await page.keyboard.press("Enter");
  expect(await page.evaluate(id => deskGraph().extra.find(x => x.id === id).name, f.id)).toBe("Ritornello");
  await page.locator(`.dnode[data-id="${f.id}"] .dframe-dot`).click();
  await page.locator(".swatch-menu .swatch-sq:not(.swatch-tool)").nth(1).click();
  expect(await page.evaluate(id => !!deskGraph().extra.find(x => x.id === id).color, f.id)).toBe(true);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Appunti: written in Markdown, shown rendered, its tasks tick", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => deskAdd("text"));
  const id = await page.evaluate(() => [...deskSel][0]);
  await expect(page.locator(`.dnode[data-id="${id}"] textarea`)).toBeFocused();
  expect(await page.evaluate(id => deskNode(id).el.querySelector(".dn-name").textContent, id)).toBe("Appunti");
  await page.keyboard.type("# Idee\n**forte** e <b>no</b>\n- [ ] ritornello\n- [x] strofa");
  await page.evaluate(() => document.activeElement.blur());
  const md = page.locator(`.dnode[data-id="${id}"] .dn-md`);
  await expect(md.locator("h1")).toHaveText("Idee");
  await expect(md.locator("strong")).toHaveText("forte");
  expect(await md.locator("b").count()).toBe(0);  // written HTML stays text
  await md.locator("input[type=checkbox]").first().click();
  expect(await page.evaluate(id => deskGraph().extra.find(x => x.id === id).text, id)).toContain("- [x] ritornello");
  // a tap on the chosen note writes in it again
  await page.evaluate(id => deskSelect([id]), id);
  await page.locator(`.dnode[data-id="${id}"] .dn-md h1`).click();
  await expect(page.locator(`.dnode[data-id="${id}"] textarea`)).toBeFocused();
  expect(errors).toEqual([]);
});

test("the sections of the chosen nodes slide out of Scrivania, and a tap goes in", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => deskSelect(["export"]));
  await expect(page.locator("#crumbSubs .crumb-sub")).toHaveCount(1);
  await page.evaluate(() => deskSelect(deskNodes.map(n => n.id)));
  await expect(page.locator("#crumbSubs .crumb-sub:not(.out)")).toHaveCount(await page.evaluate(() => new Set(deskNodes.map(crumbSubOf).filter(Boolean)).size));
  await page.evaluate(() => deskSelect(["export"]));
  await page.waitForTimeout(300);
  await page.locator('#crumbSubs [data-sub="export"]').click();
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("export");
  await expect(page.locator("#crumbSubs .crumb-sub")).toHaveCount(0, { timeout: 2000 });
  expect(errors).toEqual([]);
});

test("sliders keep still far away, and a finger moves only those of a chosen node", async ({ page }) => {
  const errors = await openApp(page, true);
  // a Mixer row opened: its Volume
  const lid = await page.evaluate(() => { const l = deskGraph().links.find(l => l.to === "mixer"); deskPos("mixer").o = [l.id]; Object.assign(deskPos("mixer"), { x: 6000, y: 6000 }); renderDesk(); deskFit([deskNode("mixer")], true); return l.id; });
  const vol = () => page.evaluate(id => deskGraph().links.find(l => l.id === id).vol ?? 1, lid);
  const box = async () => page.locator('.dnode[data-id="mixer"] .dn-fold-body .num').first().boundingBox();
  // a finger on a node not chosen: the node is chosen, the number stays
  await page.evaluate(() => deskSelect([]));
  let b = await box();
  const { send } = await touch(page);
  const y = b.y + b.height / 2;
  await send("touchStart", [[1, b.x + b.width * 0.3, y]]);
  for (let k = 1; k <= 6; k++) await send("touchMove", [[1, b.x + b.width * 0.3 + k * 15, y]]);
  await send("touchEnd", []);
  expect(await vol()).toBe(1);
  // chosen, the same finger moves it
  await page.evaluate(() => deskSelect(["mixer"]));
  b = await box();
  await send("touchStart", [[1, b.x + b.width * 0.3, b.y + b.height / 2]]);
  for (let k = 1; k <= 6; k++) await send("touchMove", [[1, b.x + b.width * 0.3 + k * 15, b.y + b.height / 2]]);
  await send("touchEnd", []);
  expect(await vol()).not.toBe(1);
  const v1 = await vol();
  // a second finger while the first is on it: a pinch, the number goes back
  b = await box();
  const a0 = [b.x + b.width * 0.3, b.y + b.height / 2], far = [b.x - 200, b.y + 200];
  await send("touchStart", [[1, ...a0]]);
  await send("touchMove", [[1, a0[0] + 30, a0[1]]]);
  await send("touchStart", [[1, a0[0] + 30, a0[1]], [2, ...far]]);
  const z0 = await page.evaluate(() => desk().view.z);
  for (let k = 1; k <= 6; k++) await send("touchMove", [[1, a0[0] + 30 + k * 10, a0[1] - k * 6], [2, far[0] - k * 10, far[1] + k * 6]]);
  await send("touchEnd", []);
  expect(await vol()).toBeCloseTo(v1, 5);
  expect(await page.evaluate(() => desk().view.z)).not.toBe(z0);
  // zoomed out: locked, the node chosen or not (a mouse still moves it)
  await page.evaluate(() => { deskFit([deskNode("mixer")], true); const r = deskNode("mixer").el.getBoundingClientRect(); deskZoom(0.3 / desk().view.z, r.left + r.width / 2, r.top + r.height / 2); deskSelect(["mixer"]); });
  b = await box();
  await send("touchStart", [[1, b.x + b.width * 0.3, b.y + b.height / 2]]);
  for (let k = 1; k <= 6; k++) await send("touchMove", [[1, b.x + b.width * 0.3 + k * 8, b.y + b.height / 2]]);
  await send("touchEnd", []);
  expect(await vol()).toBeCloseTo(v1, 5);
  expect(await page.locator("#toast").textContent()).toContain("bloccati");
  b = await box();  // the finger moved the desk instead
  await page.mouse.move(b.x + b.width * 0.8, b.y + b.height / 2); await page.mouse.down();
  await page.mouse.move(b.x + b.width * 0.2, b.y + b.height / 2, { steps: 5 }); await page.mouse.up();
  expect(await vol()).not.toBeCloseTo(v1, 3);
  expect(errors).toEqual([]);
});

test("a wire carried over the Mixer opens a gap where it will go", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => deskAdd("beat"));
  const bid = await page.evaluate(() => {  // a new beat, not wired yet, to the left of the Mixer
    const id = [...deskSel][0], m = deskPos("mixer");
    deskGraph().links = deskGraph().links.filter(l => l.from !== id);
    Object.assign(deskPos(id), { x: m.x - 340, y: m.y });
    renderDesk(); deskFit([deskNode("mixer"), deskNode(id)], true); return id;
  });
  const rows = await page.evaluate(() => [...deskNode("mixer").el.querySelectorAll(".dn-port.in")].filter(r => r.querySelector('[data-sock^="in:"]:not([data-sock="in:new"])')).length);
  test.skip(rows < 2, "the example needs two inputs on the Mixer");
  const out = await page.locator(`.dnode[data-id="${bid}"] [data-sock="out:o"]`).boundingBox();
  const first = await page.locator('.dnode[data-id="mixer"] .dn-port.in').first().boundingBox();
  await page.mouse.move(out.x + out.width / 2, out.y + out.height / 2); await page.mouse.down();
  await page.mouse.move(first.x + first.width * 0.6, first.y + 2, { steps: 8 });
  await page.waitForTimeout(250);
  const moved = await page.evaluate(() => [...deskNode("mixer").el.querySelectorAll(".dn-body > *")].filter(e => e.style.transform).length);
  expect(moved).toBeGreaterThan(1);
  await page.mouse.up();
  const order = await page.evaluate(bid => deskGraph().links.filter(l => l.to === "mixer" && !l.param).map(l => l.from), bid);
  expect(order[0]).toBe(bid);
  expect(await page.evaluate(() => [...deskNode("mixer").el.querySelectorAll(".dn-body > *")].filter(e => e.style.transform).length)).toBe(0);
  expect(errors).toEqual([]);
});

test("the squeeze pie: let go with nothing aimed, it closes", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => pencilPie(500, 400));
  expect(await page.evaluate(() => !!(tabPie && tabPie.el && tabPie.el.isConnected))).toBe(true);
  await page.evaluate(() => pencilPieRelease());
  expect(await page.evaluate(() => !!(tabPie && tabPie.el))).toBe(false);
  expect(errors).toEqual([]);
});

/* A node over another hides that one's sockets (each node paints its own). */
test("appunti sopra il mixer coprono i suoi ingressi", async ({ page }) => {
  await openApp(page, true);
  const id = await page.evaluate(() => { const m = deskPos("mixer"); deskAdd("text", [m.x + 60, m.y + 120]); const id = [...deskSel][0]; document.activeElement.blur(); Object.assign(deskPos(id), { x: m.x - 40, y: m.y + 40 }); renderDesk(); deskFit([deskNode("mixer")], true); return id; });
  const hit = await page.evaluate(id => { const s = [...deskNode("mixer").el.querySelectorAll(".dn-sock")].find(s => { const r = s.getBoundingClientRect(), b = deskNode(id).el.getBoundingClientRect(); return r.left > b.left && r.right < b.right && r.top > b.top + 40 && r.bottom < b.bottom; }); if (!s) return "none"; const r = s.getBoundingClientRect(); return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2).closest(".dnode").dataset.id; }, id);
  expect(hit).toBe(id);
});
