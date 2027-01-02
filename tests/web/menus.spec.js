// SPDX-License-Identifier: GPL-3.0-or-later
// Menus and wires (Ale, 19 Dec): no descriptions in menus, a menu moves by its header, from a
// picture wire Esporta and Sfondo come first, Trama/Sabbia/Nebbia/Fluido are not outputs, a wire
// pulled out of an input goes elsewhere (or away) and a number takes one value only, a picture
// dropped on the desk becomes a node.
const { test, expect } = require("@playwright/test");
const helpers = require("./helpers");
const openApp = async (page, desk) => { const errors = await helpers.openApp(page, desk); await page.evaluate(() => setLanguage("it")); return errors; };
const rows = page => page.evaluate(() => [...document.querySelectorAll(".ctx-menu:not(.ctx-sub) > .menu-item, .ctx-menu:not(.ctx-sub) > .ctx-sep")].map(e => e.classList.contains("ctx-sep") ? "|" : e.querySelector("span:not(.mi-ico)").textContent));

test("menus: names only, moved by the header", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => atPoint(400, 300, a => deskAddMenu(a, [0, 0])));
  await page.locator(".ctx-menu .menu-item", { hasText: "Uscite" }).click();
  expect(await page.evaluate(() => [...document.querySelectorAll(".ctx-sub .menu-item span:not(.mi-ico)")].map(e => e.textContent))).toEqual(["Speaker", "Esporta", "Sfondo", "Visualizzatore", "Spettro", "Fase", "Tastiera"]);
  await page.locator(".ctx-menu .menu-item", { hasText: "Immagini dalla musica" }).click();
  expect(await page.evaluate(() => [...document.querySelectorAll(".ctx-sub .menu-item span:not(.mi-ico)")].map(e => e.textContent))).toEqual(["Nuvole", "Nastro", "Tessuto", "Sfumature", "Linee", "Scacchi", "Ritagli", "Sabbia", "Nebbia", "Fluido"]);
  await page.locator(".ctx-menu .menu-item", { hasText: "Ingressi" }).click();
  expect(await page.locator(".ctx-menu .menu-item small").count()).toBe(0);  // no descriptions
  const h = await page.locator(".ctx-menu:not(.ctx-sub) .ctx-title").boundingBox();
  await page.mouse.move(h.x + 20, h.y + 6); await page.mouse.down();
  await page.mouse.move(h.x + 120, h.y + 86, { steps: 8 }); await page.mouse.up();
  const h2 = await page.locator(".ctx-menu:not(.ctx-sub) .ctx-title").boundingBox();
  expect(Math.round(h2.x - h.x)).toBe(100); expect(Math.round(h2.y - h.y)).toBe(80);
  expect(await page.locator(".ctx-sub:not(.gone)").count()).toBe(0);  // its open section closed
  await page.evaluate(() => closeContextMenu());
  // a node menu keeps its keys
  await page.evaluate(() => { deskAdd("fx:filter", [6000, 6000]); atPoint(400, 300, a => deskNodeMenu(deskNode([...deskSel][0]), a)); });
  expect(await page.locator(".ctx-menu .menu-item small", { hasText: "Maiusc+D" }).count()).toBe(1);
  expect(errors).toEqual([]);
});

test("a picture wire: Esporta and Sfondo first, then the rest", async ({ page }) => {
  const errors = await openApp(page, true);
  const id = await page.evaluate(() => { deskAdd("sand", [6000, 6000]); return [...deskSel][0]; });
  await page.evaluate(id => atPoint(500, 300, a => lookAddMenu(a, [6400, 6000], { dir: "out", node: id, key: "v" })), id);
  const r = await rows(page);
  expect(r.slice(0, 3)).toEqual(["Esporta", "Sfondo", "|"]);
  await page.locator(".ctx-menu .menu-item", { hasText: "Sfondo" }).click();
  expect(await page.evaluate(id => deskGraph().links.some(l => l.from === id && l.out === "v" && deskGraph().extra.find(x => x.id === l.to).kind === "bg"), id)).toBe(true);
  expect(errors).toEqual([]);
});

test("a wire pulled out of a number: moved or gone, never two in one", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(() => {
    deskAdd("pixel", [6400, 6000]); const px = deskGraph().extra.at(-1).id;
    deskAdd("lfo", [6000, 6000]); const lfo = deskGraph().extra.at(-1).id;
    deskAdd("num", [6000, 6300]); const num = deskGraph().extra.at(-1).id;
    deskGraph().links.push({ id: newId("w"), from: lfo, out: "o", to: px, param: "f:" + px + ":size" });
    changed(); renderDesk(); deskFit([deskNode(px), deskNode(lfo), deskNode(num)], true); return { px, lfo, num };
  });
  await page.waitForTimeout(400);
  const pinSel = `.dnode[data-id="${ids.px}"] .dn-sock[data-sock="pin:f:${ids.px}:size"]`;
  const drivers = () => page.evaluate(i => deskGraph().links.filter(l => l.param === "f:" + i.px + ":size").map(l => (l.from === i.lfo ? "lfo" : "num")), ids);
  const carry = async (from, to) => {
    const a = await page.locator(from).boundingBox();
    await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2); await page.mouse.down();
    if (typeof to === "string") { const b = await page.locator(to).boundingBox(); await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 10 }); }
    else await page.mouse.move(a.x + to[0], a.y + to[1], { steps: 10 });
    await page.mouse.up(); await page.waitForTimeout(250);
  };
  // pulled out of the number into the empty: gone, no Aggiungi
  await carry(pinSel, [-220, 160]);
  expect(await drivers()).toEqual([]);
  expect(await page.locator(".ctx-menu:not(.gone)").count()).toBe(0);
  // Numero in, then Oscillatore on the same number: it takes the place
  await carry(`.dnode[data-id="${ids.num}"] .dn-sock[data-sock="out:o"]`, pinSel);
  await carry(`.dnode[data-id="${ids.lfo}"] .dn-sock[data-sock="out:o"]`, pinSel);
  expect(await drivers()).toEqual(["lfo"]);
  // pulled from the number and put back: still one
  await carry(pinSel, pinSel);
  expect(await drivers()).toEqual(["lfo"]);
  expect(errors).toEqual([]);
});

test("a picture dropped on the desk becomes a node", async ({ page }) => {
  const errors = await openApp(page, true);
  const n0 = await page.evaluate(() => deskGraph().extra.length);
  await page.evaluate(async () => {
    const cv = document.createElement("canvas"); cv.width = 40; cv.height = 30; cv.getContext("2d").fillRect(0, 0, 20, 20);
    const blob = await new Promise(r => cv.toBlob(r, "image/png"));
    const dt = new DataTransfer(); dt.items.add(new File([blob], "schizzo.png", { type: "image/png" }));
    const el = document.querySelector("#viewDesk");
    el.dispatchEvent(new DragEvent("dragover", { dataTransfer: dt, clientX: 500, clientY: 400, bubbles: true, cancelable: true }));
    el.dispatchEvent(new DragEvent("drop", { dataTransfer: dt, clientX: 500, clientY: 400, bubbles: true, cancelable: true }));
  });
  await expect.poll(() => page.evaluate(n0 => deskGraph().extra.slice(n0).map(x => x.kind), n0)).toEqual(["image"]);
  expect(errors).toEqual([]);
});
