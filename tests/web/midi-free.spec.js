// SPDX-License-Identifier: GPL-3.0-or-later
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

const roll = page => page.evaluate(() => { editMidi(state.layers[0].id); clearSelection(); });
/* A take recorded off the grid; how the drawing reads it afterwards (beats, from the start of the loop). */
const take = (page, at, len) => page.evaluate(([at, len]) => {
  state.strokes = state.strokes.filter(st => st.layer !== state.layers[0].id);
  const real = window.fraction, L = loopBeats();
  for (const [i, b] of at.entries()) {
    const n = { midi: 60 + i, inst: state.layers[0].levels?.[0]?.inst || ui.inst, vel: 0.8, beat: b, layer: state.layers[0].id };
    ui.startFrac = (b + len) / L; recordNote(n);
  }
  return allNotes(false).filter(n => n.layer === state.layers[0].id).map(n => +(n.start / spb()).toFixed(2)).sort((a, b) => a - b);
}, [at, len]);

test("Libero keeps the time of the hand, a snap puts the notes on the grid", async ({ page }) => {
  const errors = await openApp(page);
  await roll(page);
  const at = [0.09, 0.2, 0.33, 0.46];
  expect(await page.evaluate(() => [rollStep(), document.querySelector("#rollSnapVal").textContent])).toEqual([0, "Free"]);  // as it starts
  expect(await take(page, at, 0.1)).toEqual(at);
  // chosen with the notes selected: they go to the grid, and back to the hand
  const read = () => page.evaluate(() => allNotes(false).filter(n => n.layer === state.layers[0].id).map(n => +(n.start / spb()).toFixed(2)).sort((a, b) => a - b));
  await page.evaluate(() => { selectNotes(new Set(rollNotes().map(n => n.sid))); ui.rollSnap = 0.25; freeSelection(); });
  expect((await read()).every(b => Math.abs(b * 4 - Math.round(b * 4)) < 0.01)).toBe(true);
  await page.evaluate(() => { ui.rollSnap = 0; freeSelection(); });
  expect(await read()).toEqual(at);
  // saved and opened again
  expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).strokes.filter(st => st.free).length)).toBe(4);
  expect(errors).toEqual([]);
});

test("X deletes the notes picked, the computer keys play when they are on", async ({ page }) => {
  const errors = await openApp(page);
  await page.evaluate(() => { const id = state.layers.find(l => state.strokes.filter(s => s.layer === l.id).length > 2).id; editMidi(id); clearSelection(); });
  await page.evaluate(() => { ui.kbH = 0; applyKbH(); buildKeys(); });  // the keyboard on the glass up
  const count = () => page.evaluate(() => state.strokes.length), held = () => page.evaluate(() => [...heldNotes.keys()]);
  const btn = page.locator("#btnPcKeys");
  if (await btn.isHidden()) await page.keyboard.press("Shift");
  await expect(btn).toBeVisible();
  const pick = () => page.evaluate(() => selectNotes(new Set([state.strokes.find(st => st.layer === ui.editLayer).id])));
  for (const on of [false, true]) {
    if (on) await btn.click();
    await expect(btn).toHaveAttribute("aria-pressed", String(on));
    const n = await count(); await pick(); await page.keyboard.press("x");
    expect(await count()).toBe(n - 1);
  }
  await page.keyboard.down("s"); expect(await held()).toEqual(["kKeyS"]); await page.keyboard.up("s"); expect(await held()).toEqual([]);
  const base = await page.evaluate(() => ui.kbBase);
  await page.keyboard.press("x"); expect(await page.evaluate(() => ui.kbBase)).toBe(base + 12);
  // on the Scrivania too, with the keyboard on the glass away
  await page.evaluate(() => { ui.kbH = -1; showView("desk"); }); await page.waitForTimeout(400);
  await page.keyboard.down("g"); expect(await held()).toEqual(["kKeyG"]); expect(await page.evaluate(() => !!deskGrab)).toBe(false);
  await page.keyboard.up("g");
  await btn.click();  // off: the shortcuts of the Scrivania again
  await page.keyboard.press("a"); expect(await held()).toEqual([]); expect(await page.evaluate(() => deskSel.size)).toBeGreaterThan(0);
  expect(errors).toEqual([]);
});

test("the computer keys on: letters on the keys, Space sustains, numbers pick the octave", async ({ page }) => {
  const errors = await openApp(page);
  await page.evaluate(() => { ui.kbBase = 84; ui.kbH = 0; editMidi(state.layers[0].id); });
  await page.waitForTimeout(600);
  const held = () => page.evaluate(() => [...heldNotes.values()].map(h => h.midi));
  const labels = () => page.evaluate(() => [...document.querySelectorAll("#keys .pc-key")].map(i => i.textContent + i.parentElement.dataset.m));
  expect(await labels()).toEqual([]);
  await page.evaluate(() => setPcKeys(true));
  expect(await page.evaluate(() => ui.kbBase)).toBe(60);
  expect(await labels()).toEqual(expect.arrayContaining(["A60", "W61", "S62"]));
  await page.keyboard.press("5"); expect(await labels()).toContain("A72");
  expect(await page.evaluate(() => ui.view)).toBe("midi");
  await page.keyboard.press("4");
  await page.keyboard.down("Space"); await page.keyboard.press("a"); await page.keyboard.press("d");
  expect(await held()).toEqual([60, 64]);  // let go, they ring on
  await page.keyboard.up("Space");
  expect(await held()).toEqual([]);
  expect(await page.evaluate(() => ui.playing)).toBe(false);
  await page.evaluate(() => showView("desk")); await page.waitForTimeout(400);  // the same on the Scrivania
  await page.keyboard.down("Space"); await page.keyboard.press("a"); expect(await held()).toEqual([60]);
  await page.evaluate(() => setPcKeys(false)); expect(await held()).toEqual([]);
  await page.keyboard.up("Space"); expect(await labels()).toEqual([]);
  expect(errors).toEqual([]);
});
