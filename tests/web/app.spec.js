// SPDX-License-Identifier: GPL-3.0-or-later
const { test, expect } = require("@playwright/test");
const { openApp, drag, invariants } = require("./helpers");

test("opens and every section shows without errors", async ({ page }) => {
  const errors = await openApp(page);
  for (const [tab, view] of [["#tabBeat", "beat"], ["#tabTracks", "tracks"], ["#tabExport", "export"], ["#tabDraw", "draw"]]) {
    await page.click(tab);
    await expect.poll(() => page.evaluate(() => ui.view)).toBe(view);
    await page.waitForTimeout(400);
    expect(await invariants(page)).toEqual([]);
  }
  await page.evaluate(() => editMidi(state.layers[0].id));  // Modifica MIDI, a page of Tracce
  await expect(page.locator("#viewMidi")).toBeVisible();
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("drawing, undo and redo", async ({ page }) => {
  const errors = await openApp(page);
  const count = () => page.evaluate(() => state.strokes.length);
  const n = await count();
  await drag(page, "#board", [0.25, 0.55], [0.45, 0.6]);
  await drag(page, "#board", [0.5, 0.65], [0.7, 0.62]);
  expect(await count()).toBe(n + 2);
  await page.keyboard.press("Meta+z");
  expect(await count()).toBe(n + 1);
  await page.keyboard.press("Meta+Shift+z");
  expect(await count()).toBe(n + 2);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("play and stop in every section", async ({ page }) => {
  const errors = await openApp(page);
  for (const tab of ["#tabDraw", "#tabBeat", "#tabTracks"]) {
    await page.click(tab);
    await page.click("#btnPlay");
    await expect.poll(() => page.evaluate(() => ui.playing)).toBe(true);
    await page.waitForTimeout(600);
    await page.click("#btnPlay");
    await expect.poll(() => page.evaluate(() => ui.playing)).toBe(false);
  }
  // switching section while playing keeps playing, and the state stays whole
  await page.click("#btnPlay");
  await page.click("#tabBeat"); await page.click("#tabDraw");
  expect(await page.evaluate(() => ui.playing)).toBe(true);
  await page.click("#btnPlay");
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("a long busy loop: a new stroke renders only itself", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = await openApp(page);
  const renders = await page.evaluate(async () => {
    // 16 bars and 10 layers: their loop-long buffers did not fit the cache, and each change rendered every layer again
    state.bars = 16;
    for (let L = 0; L < 7; L++) state.layers.push(newLayer("L" + L));
    let seed = 3; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (const l of state.layers.slice(3)) for (let k = 0; k < 6; k++) {
      const b0 = rnd() * 60, p0 = 50 + rnd() * 30;
      state.strokes.push(makeStroke(l.id, "EPIANO", [[b0, p0], [b0 + 1, p0 + 2]], 0.5, 0.8, state.bpm));
    }
    audio(); loop.dirty = true; await ensureLoop();
    let n = 0;
    const Real = window.OfflineAudioContext;
    window.OfflineAudioContext = class extends Real { constructor(...a) { super(...a); n++; } };
    const l = state.layers[5];
    state.strokes.push(makeStroke(l.id, "EPIANO", [[2, 60], [3, 62]], 0.5, 0.8, state.bpm));
    loop.dirty = true; await ensureLoop();
    window.OfflineAudioContext = Real;
    return n;
  });
  expect(renders).toBe(1);  // the new stroke, and nothing else
  expect(errors).toEqual([]);
});

test("the composition and the settings survive a reload", async ({ page }) => {
  await openApp(page);
  await drag(page, "#board", [0.3, 0.5], [0.5, 0.5]);
  const before = await page.evaluate(() => { ui.trkSnap = 0.25; ui.rollSnap = 0.5; save(); return state.strokes.map(s => s.id); });
  await page.reload();
  await page.locator(".gal-item:not(.folder) .gal-tile").first().click();
  const after = await page.evaluate(() => ({ ids: state.strokes.map(s => s.id), trkSnap: ui.trkSnap, rollSnap: ui.rollSnap }));
  expect(after.ids).toEqual(before);
  expect(after.trkSnap).toBe(0.25);
  expect(after.rollSnap).toBe(0.5);
});

test("Modifica MIDI: a deleted track does not swallow new notes", async ({ page }) => {
  const errors = await openApp(page);
  await page.evaluate(() => editMidi(state.layers[0].id));
  await page.evaluate(() => deleteLayers([ui.editLayer]));
  await page.evaluate(() => { ui.rollTool = "brush"; syncRollTool(); });
  await drag(page, "#roll", [0.5, 0.4], [0.6, 0.4], 8);
  expect(await invariants(page)).toEqual([]);
  // and the same after an undo removed the track
  await page.evaluate(() => { addTrack(); });
  await page.waitForTimeout(200);
  await page.evaluate(() => editMidi(state.layers[state.layers.length - 1].id));
  await page.keyboard.press("Meta+z");
  await drag(page, "#roll", [0.3, 0.5], [0.4, 0.5], 8);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("broken project files are refused or repaired, never crash", async ({ page }) => {
  await openApp(page);
  const res = await page.evaluate(() => {
    const cases = [null, {}, { layers: [] }, { layers: "x" }, { layers: [null] }, { layers: [null, { id: "a" }] }, { layers: [{}] },
      { layers: [{ id: "x" }], strokes: [null, { layer: "x", pts: [[1, 2]] }, { layer: "x", pts: "abc" }, { layer: "x", pts: [null, [0, 60, 1]] }] },
      { layers: [{ id: "x" }], beats: [null, { tracks: null }, { tracks: { KICK: { p: "zz" } } }] },
      { layers: [{ id: "x" }], beat: { tracks: {}, order: "x" } },
      { layers: [{ id: "x", mods: "bad" }], mods: [1, 2], audio: [{}, null, { clips: "x" }], samples: [null, { id: 5 }], waves: [{ id: "WAV:1", strokes: [{ pts: [[0, 0]] }] }], keys: [null, { bar: "a" }], trackOrder: [1, "a"] },
      { layers: [{ id: "x" }], bpm: "fast", bars: -3, octaves: 99, root: NaN, scale: "nope" }];
    return cases.map((c, i) => {
      try {
        const s = sanitize(c);
        if (!s) return "refused";
        // saving and loading again keeps every layer and stroke, and settles (a first pass may fill in defaults)
        const once = sanitize(JSON.parse(JSON.stringify(s))), twice = sanitize(JSON.parse(JSON.stringify(once)));
        if (once.layers.length !== s.layers.length || once.strokes.length !== s.strokes.length) return `case ${i}: loses data`;
        return JSON.stringify(once) === JSON.stringify(twice) ? "ok" : `case ${i}: not stable`;
      } catch (e) { return `case ${i}: ${e.message}`; }
    });
  });
  for (const r of res) expect(r).toMatch(/^(ok|refused)$/);
  expect(res[5]).toBe("ok");  // a null layer among good ones is dropped, not the whole file
});

test("finger gestures: draw, two fingers undo, three redo, pinch zooms time", async ({ page, browserName }) => {
  test.skip(browserName !== "chromium", "touches are sent through Chrome's DevTools protocol");
  const errors = await openApp(page);
  const cdp = await page.context().newCDPSession(page);
  const touch = (type, pts) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints: pts.map(([x, y], id) => ({ x, y, id, radiusX: 5, radiusY: 5, force: 1 })) });
  const r = await page.locator("#board").boundingBox();
  const X = f => r.x + r.width * f, Y = f => r.y + r.height * f;
  const count = () => page.evaluate(() => state.strokes.length);
  const n = await count();
  await touch("touchStart", [[X(0.3), Y(0.6)]]);
  for (let k = 1; k <= 10; k++) await touch("touchMove", [[X(0.3 + k * 0.015), Y(0.6)]]);
  await touch("touchEnd", []);
  await expect.poll(count).toBe(n + 1);
  await touch("touchStart", [[X(0.4), Y(0.4)], [X(0.5), Y(0.4)]]); await page.waitForTimeout(60); await touch("touchEnd", []);
  await expect.poll(count).toBe(n);
  await touch("touchStart", [[X(0.4), Y(0.4)], [X(0.5), Y(0.4)], [X(0.6), Y(0.4)]]); await page.waitForTimeout(60); await touch("touchEnd", []);
  await expect.poll(count).toBe(n + 1);
  await touch("touchStart", [[X(0.45), Y(0.4)], [X(0.55), Y(0.4)]]);
  for (let k = 1; k <= 10; k++) await touch("touchMove", [[X(0.45 - k * 0.01), Y(0.4)], [X(0.55 + k * 0.01), Y(0.4)]]);
  await touch("touchEnd", []);
  expect(await page.evaluate(() => view.zx)).toBeGreaterThan(1.5);
  expect(await count()).toBe(n + 1);  // a pinch draws nothing
  expect(errors).toEqual([]);
});

test("recording from the keyboard in Tracce", async ({ page }) => {
  const errors = await openApp(page);
  await page.click("#tabTracks");
  const n = await page.evaluate(() => state.strokes.length);
  await page.click("#btnRollRec");
  await page.click("#btnPlay");
  await expect.poll(() => page.evaluate(() => ui.recording), { timeout: 8000 }).toBe(true);  // after the count-in
  const key = await page.locator("#keys .key").nth(5).boundingBox();
  for (let k = 0; k < 3; k++) {
    await page.mouse.move(key.x + key.width / 2, key.y + key.height * 0.8);
    await page.mouse.down(); await page.waitForTimeout(250); await page.mouse.up(); await page.waitForTimeout(150);
  }
  await page.click("#btnPlay");
  await expect.poll(() => page.evaluate(() => ui.playing)).toBe(false);
  expect(await page.evaluate(() => state.strokes.length)).toBe(n + 3);
  expect(await page.evaluate(() => ui.recording)).toBe(false);
  // the whole take is one undo step, and redo puts it all back
  await page.keyboard.press("Meta+z");
  expect(await page.evaluate(() => state.strokes.length)).toBe(n);
  await page.keyboard.press("Meta+Shift+z");
  expect(await page.evaluate(() => state.strokes.length)).toBe(n + 3);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("the keyboard grip: never out of the window, one track always left above", async ({ page }) => {
  const errors = await openApp(page);
  await page.click("#tabTracks");
  await page.waitForTimeout(500);
  const g = await page.locator("#kbGrip").boundingBox();
  await page.mouse.move(g.x + g.width / 2, g.y + g.height / 2);
  await page.mouse.down();
  for (let y = g.y; y > -300; y -= 30) await page.mouse.move(g.x + g.width / 2, y);
  await page.mouse.up();
  const check = () => page.evaluate(() => {
    const dock = document.querySelector("#kbdDock").getBoundingClientRect(), card = document.querySelector(".tracks-card").getBoundingClientRect();
    return { inside: dock.top >= 0 && dock.bottom <= innerHeight, room: card.height };
  });
  let r = await check();
  expect(r.inside).toBe(true);
  expect(r.room).toBeGreaterThanOrEqual(96);  // the ruler and one track
  const vp = page.viewportSize();
  await page.setViewportSize({ width: vp.width, height: Math.round(vp.height * 0.7) });  // a smaller window: the keys shrink with it
  await page.waitForTimeout(300);
  r = await check();
  expect(r.inside).toBe(true);
  expect(r.room).toBeGreaterThanOrEqual(96);
  expect(errors).toEqual([]);
});

for (const [kind, ext] of [["audio", ".wav"], ["png", ".png"], ["video", ".mp4"]]) {
  test(`export ${kind}`, async ({ page }) => {
    test.setTimeout(120_000);
    const errors = await openApp(page);
    await page.click("#tabExport");
    await page.click(`#segExKind button[data-v=${kind}]`);
    if (kind === "audio") await page.click("#segAudioFmt button[data-v=wav]").catch(() => {});
    const download = page.waitForEvent("download", { timeout: 90_000 });
    await page.click("#exGo");
    const d = await download;
    expect(d.suggestedFilename()).toMatch(new RegExp(ext.replace(".", "\\.") + "$"));
    const head = require("fs").readFileSync(await d.path()).subarray(0, 12);
    if (ext === ".wav") expect(head.toString("latin1", 0, 4) + head.toString("latin1", 8, 12)).toBe("RIFFWAVE");
    if (ext === ".png") expect(head.toString("latin1", 1, 4)).toBe("PNG");
    if (ext === ".mp4") expect(head.toString("latin1", 4, 8)).toBe("ftyp");
    expect(errors).toEqual([]);
  });
}
