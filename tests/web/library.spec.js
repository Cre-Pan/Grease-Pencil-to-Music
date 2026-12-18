// SPDX-License-Identifier: GPL-3.0-or-later
// The library and the .doodle file: the + card, one tap lights a card up and plays it, a double
// tap opens it, a .doodle keeps everything (sounds, audio tracks, pictures, the cover) and opens
// again, and files dropped on the library or on the desk come in.
const { test, expect } = require("@playwright/test");
const { watch, openApp } = require("./helpers");

async function library(page) {
  const errors = watch(page);
  await page.goto("/");
  await expect(page.locator("#gallery")).toBeVisible();
  await expect(page.locator("#splash")).toBeHidden({ timeout: 5000 });
  return errors;
}

/* Drops files (name, type, bytes as an array or a string) on an element, as from the Files app. */
async function dropFiles(page, selector, files) {
  await page.evaluate(({ selector, files }) => {
    const dt = new DataTransfer();
    for (const f of files) dt.items.add(new File([typeof f.data === "string" ? f.data : new Uint8Array(f.data)], f.name, { type: f.type || "" }));
    const el = document.querySelector(selector), r = el.getBoundingClientRect(), at = { clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
    el.dispatchEvent(new DragEvent("dragover", { dataTransfer: dt, bubbles: true, cancelable: true, ...at }));
    el.dispatchEvent(new DragEvent("drop", { dataTransfer: dt, bubbles: true, cancelable: true, ...at }));
  }, { selector, files });
}

const PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";

test("the library: logo, + first, Seleziona and Importa at the top right, Preferenze at the bottom right", async ({ page }) => {
  const errors = await library(page);
  await expect(page.locator("#galLogo .logo-mark")).toBeVisible();
  await expect(page.locator("#galGrid > :first-child")).toHaveClass(/gal-add/);
  await expect(page.locator("#galActions .chip")).toHaveCount(2);
  await page.locator("#galPrefs").click();
  await expect(page.locator("#popBoard")).toBeVisible();
  await expect(page.locator("#popBoard")).toHaveClass(/floating/);
  expect(errors).toEqual([]);
});

test("the + card makes a new composition and opens it", async ({ page }) => {
  const errors = await library(page);
  const before = await page.evaluate(() => lib.size);
  await page.locator(".gal-add .gal-tile").click();
  await expect(page.locator("#gallery")).toBeHidden();
  expect(await page.evaluate(() => lib.size)).toBe(before + 1);
  expect(errors).toEqual([]);
});

test("one tap lights a card and plays it, a double tap opens it", async ({ page }) => {
  const errors = await library(page);
  const card = page.locator(".gal-item:not(.folder)").first();
  await card.locator(".gal-tile").click();
  await expect(card).toHaveClass(/hot/);
  await expect(page.locator("#gallery")).toBeVisible();
  await expect.poll(() => page.evaluate(() => ui.playing), { timeout: 8000 }).toBe(true);
  await page.locator(".gal-item.hot .gal-tile").dblclick();
  await expect(page.locator("#gallery")).toBeHidden();
  expect(errors).toEqual([]);
});

test("a .doodle keeps sounds, audio, pictures and cover, and opens again", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(async png => {
    const smp = new Float32Array(4410).map((_, i) => Math.sin(i / 10) * 0.5);
    state.samples.push({ id: "SMP:test1", name: "Prova", root: 60, color: "blue" });
    sampleBuffers.set("SMP:test1", bufferFrom(smp)); await sampleStore.set("SMP:test1", toInt16(smp).buffer);
    const ab = new AudioBuffer({ length: 8820, numberOfChannels: 2, sampleRate: SR });
    ab.getChannelData(0).fill(0.25); ab.getChannelData(1).fill(-0.25);
    state.audio = [{ id: "AUD:t1", name: "Clip", muted: false, volume: 0.9, pan: 0, color: "blue", clips: [{ id: "c1", at: 0, off: 0, len: 0.2 }] }];
    setAudioBuffer("AUD:t1", ab); await sampleStore.set("AUD:t1", audioPack(ab));
    const d = deskGraph(); d.extra.push({ id: "i1", kind: "image", src: png }); d.nodes.i1 = { x: 0, y: 0 };
    save();
    const before = JSON.stringify(sanitize(JSON.parse(JSON.stringify(state))));
    const blob = await doodleBlob(await projectParts(null));
    const names = (await unzip(blob)).map(e => e.name);
    const pkg = await readProject(new File([blob], "x.doodle"));
    const n = lib.size;
    await libImport([new File([blob], "x.doodle")], false, null);
    const added = [...lib.values()].sort((a, b) => b.created - a.created)[0];
    return { names, same: before === JSON.stringify(pkg.s), sound: new Int16Array(pkg.sounds.get("SMP:test1")).length,
      right: new Int16Array(pkg.audio.get("AUD:t1").R)[3], cover: !!pkg.cover, img: pkg.s.desk.extra.find(x => x.id === "i1").src === png,
      grew: lib.size - n, hasCover: !!added.cover };
  }, PNG);
  expect(r.names.slice(0, 3)).toEqual(["cover.jpg", "doodle.json", "project.json"]);
  expect(r.names).toEqual(expect.arrayContaining(["images/i1.png", "sounds/SMP-test1.wav", "audio/AUD-t1.wav"]));
  expect(r.same).toBe(true);
  expect(r.sound).toBe(4410);
  expect(r.right).toBe(-8191);
  expect(r.cover && r.img && r.hasCover).toBe(true);
  expect(r.grew).toBe(1);
  expect(errors).toEqual([]);
});

test("the old .json projects still open", async ({ page }) => {
  const errors = await openApp(page, true);
  const name = await page.evaluate(async () => {
    const json = projectJson(), n = lib.size;
    await libImport([new File([json], "vecchio.json", { type: "application/json" })], false, null);
    return lib.size - n;
  });
  expect(name).toBe(1);
  expect(errors).toEqual([]);
});

test("files dropped on the library: a .doodle comes in, a picture makes a composition with it on the desk", async ({ page }) => {
  const errors = await library(page);
  const doodle = await page.evaluate(async () => [...new Uint8Array(await (await doodleBlob(await projectParts(null))).arrayBuffer())]);
  const n = await page.evaluate(() => lib.size);
  await dropFiles(page, "#galScroll", [{ name: "canzone.doodle", data: doodle }]);
  await expect.poll(() => page.evaluate(() => lib.size)).toBe(n + 1);
  const png = await page.evaluate(png => [...dataUrlBytes(png)], PNG);
  await dropFiles(page, "#galScroll", [{ name: "foto.png", type: "image/png", data: png }]);
  await expect(page.locator("#gallery")).toBeHidden();
  await expect.poll(() => page.evaluate(() => (state.desk.extra || []).filter(x => x.kind === "image" && x.src).length)).toBe(1);
  expect(await page.evaluate(() => state.name)).toBe("foto");
  expect(errors).toEqual([]);
});

test("a zip of pictures dropped on the desk opens up into Immagine nodes", async ({ page }) => {
  const errors = await openApp(page, true);
  const zip = await page.evaluate(async png => {
    const b = dataUrlBytes(png);
    return [...new Uint8Array(await zipBlob([{ name: "foto/a.png", data: b }, { name: "foto/b.png", data: b }]).arrayBuffer())];
  }, PNG);
  const before = await page.evaluate(() => (state.desk.extra || []).filter(x => x.kind === "image").length);
  await dropFiles(page, "#viewDesk", [{ name: "foto.zip", type: "application/zip", data: zip }]);
  await expect.poll(() => page.evaluate(() => (state.desk.extra || []).filter(x => x.kind === "image" && x.src).length)).toBe(before + 2);
  expect(errors).toEqual([]);
});
