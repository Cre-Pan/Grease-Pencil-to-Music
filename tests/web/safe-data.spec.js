// SPDX-License-Identifier: GPL-3.0-or-later
// What must never be lost: big compositions, the database connection, undo, node settings, held keys.
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

const pictures = n => { for (let i = 0; i < n; i++) desk().extra.push({ id: newId("i"), kind: "image", src: "data:image/png;base64," + "A".repeat(1100000) }); };

test("a composition too big for localStorage opens again as it was left", async ({ page, context }) => {
  await openApp(page, true);
  await page.evaluate(() => { state.bpm = 101; save(); });
  await page.evaluate(`(${pictures})(6); state.bpm = 133; save()`);
  await expect.poll(() => page.evaluate(async () => JSON.parse(await projStore.get("~" + ui.projectId)).bpm)).toBe(133);
  const lang = await page.evaluate(() => ui.naming);
  await page.close();
  const again = await context.newPage();
  await again.goto("/");
  await again.evaluate(() => libReady);
  expect(await again.evaluate(() => [state.bpm, desk().extra.filter(x => x.kind === "image").length, ui.naming])).toEqual([133, 6, lang]);
  await again.evaluate(() => save());
  expect(await again.evaluate(async () => JSON.parse(await projStore.get("~" + ui.projectId)).bpm)).toBe(133);
});

test("an old copy left in localStorage by an earlier version does not win over a big composition", async ({ page, context }) => {
  await openApp(page, true);
  await page.evaluate(`(${pictures})(3); state.bpm = 133; save()`);
  await expect.poll(() => page.evaluate(async () => JSON.parse(await projStore.get("~" + ui.projectId)).bpm)).toBe(133);
  await page.evaluate(() => {
    const old = JSON.parse(localStorage.getItem(STORE_KEY));
    old.state = { ...JSON.parse(JSON.stringify(state)), bpm: 101 }; old.state.desk.extra = old.state.desk.extra.filter(x => x.kind !== "image"); delete old.at;
    stateWaiting = true;  // this page saves no more
    localStorage.setItem(STORE_KEY, JSON.stringify(old));
  });
  await page.close();
  const again = await context.newPage();
  await again.goto("/");
  await again.evaluate(() => libReady);
  expect(await again.evaluate(() => [state.bpm, desk().extra.filter(x => x.kind === "image").length])).toEqual([133, 3]);
});

test("the database connection lost in the background is opened again", async ({ page }) => {
  await openApp(page, true);
  const bpm = await page.evaluate(async () => { (await idbOpen()).close(); state.bpm = 87; save(); await new Promise(ok => setTimeout(ok, 400)); return JSON.parse(await projStore.get("~" + ui.projectId)).bpm; });
  expect(bpm).toBe(87);
});

test("undo steps share the pictures of the desk and bring them back", async ({ page }) => {
  await openApp(page, true);
  await page.evaluate(`(${pictures})(2)`);
  const r = await page.evaluate(() => {
    const src = desk().extra.find(x => x.kind === "image").src;
    remember();
    const size = history[history.length - 1].json.length;
    desk().extra = desk().extra.filter(x => x.kind !== "image");
    undo();
    return [size < 200000, desk().extra.filter(x => x.kind === "image" && x.src === src).length];
  });
  expect(r).toEqual([true, 2]);
});

test("the equaliser node keeps its frequency when the project opens again", async ({ page }) => {
  await openApp(page, true);
  expect(await page.evaluate(() => { deskAdd("fx:use_eq"); const x = desk().extra[desk().extra.length - 1]; x.set.eq_mid_hz = 3200; return sanitize(JSON.parse(JSON.stringify(state))).desk.extra.find(y => y.id === x.id).set.eq_mid_hz; })).toBe(3200);
});

test("a MIDI keyboard unplugged with a key down stops sounding", async ({ page }) => {
  await page.addInitScript(() => {
    const access = window.fakeMidi = { inputs: new Map([["1", { id: "1", name: "Tastiera", state: "connected" }]]), outputs: new Map() };
    navigator.requestMIDIAccess = async () => access;
  });
  await openApp(page, true);
  await page.evaluate(() => connectMidi());
  await expect.poll(() => page.evaluate(() => midiNames.length)).toBe(1);
  await page.evaluate(() => { fakeMidi.inputs.get("1").onmidimessage({ data: new Uint8Array([0x90, 60, 100]) }); });
  expect(await page.evaluate(() => heldNotes.size)).toBeGreaterThan(0);
  await page.evaluate(() => { fakeMidi.inputs.clear(); fakeMidi.onstatechange(); });
  expect(await page.evaluate(() => heldNotes.size)).toBe(0);
});
