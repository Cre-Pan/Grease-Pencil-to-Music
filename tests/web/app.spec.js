// SPDX-License-Identifier: GPL-3.0-or-later
const { test, expect } = require("@playwright/test");
const { openApp, section, drag, invariants } = require("./helpers");

test("opens and every section shows without errors", async ({ page }) => {
  const errors = await openApp(page);
  for (const view of ["beat", "tracks", "export", "draw", "desk"]) {
    await section(page, view);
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
  for (const view of ["draw", "beat", "tracks", "desk"]) {
    await section(page, view);
    await page.click("#btnPlay");
    await expect.poll(() => page.evaluate(() => ui.playing)).toBe(true);
    await page.waitForTimeout(600);
    await page.click("#btnPlay");
    await expect.poll(() => page.evaluate(() => ui.playing)).toBe(false);
  }
  // switching section while playing keeps playing, and the state stays whole
  await page.click("#btnPlay");
  await section(page, "beat"); await section(page, "draw");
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
  await page.locator(".gal-item:not(.folder) .gal-tile").first().dblclick();
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("desk");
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
  await section(page, "tracks");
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
  await section(page, "tracks");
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
    await section(page, "export");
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

test("Scrivania: nodes move, open, mute, collapse, duplicate and delete with Blender's keys", async ({ page }) => {
  const errors = await openApp(page, true);
  const ids = await page.evaluate(() => deskNodes.map(n => n.id));
  expect(ids).toContain("mixer"); expect(ids).toContain("export");
  expect(ids.length).toBe(await page.evaluate(() => state.layers.length * 2 + state.beats.length + state.audio.length + 3));  // each track with its Strumento, + Mixer, Speaker, Esporta
  // drag a node by its head: it moves, and Ctrl+Z puts it back
  const id = await page.evaluate(() => state.layers[0].id), head = page.locator(`.dnode[data-id="${id}"] .dn-head`);
  const p0 = await page.evaluate(id => ({ ...state.desk.nodes[id] }), id), b = await head.boundingBox();
  await page.mouse.move(b.x + 30, b.y + 12); await page.mouse.down(); await page.mouse.move(b.x + 90, b.y + 52, { steps: 6 }); await page.mouse.up();
  const p1 = await page.evaluate(id => ({ ...state.desk.nodes[id] }), id);
  expect(p1.x).toBeGreaterThan(p0.x + 20);
  await page.keyboard.press("Control+z");
  expect(await page.evaluate(id => state.desk.nodes[id].x, id)).toBe(p0.x);
  // M mutes the selected track, H collapses it, Shift+D duplicates it (G follows the mouse, a click puts it down), X deletes the copy
  await head.click();
  await page.keyboard.press("m");
  expect(await page.evaluate(id => state.layers.find(l => l.id === id).muted, id)).toBe(true);
  await page.keyboard.press("h");
  expect(await page.evaluate(id => !!state.desk.nodes[id].c, id)).toBe(true);
  const n = await page.evaluate(() => state.layers.length);
  await page.keyboard.press("Shift+d"); await page.mouse.move(700, 500); await page.mouse.click(700, 500);
  expect(await page.evaluate(() => state.layers.length)).toBe(n + 1);
  await page.keyboard.press("x");
  expect(await page.evaluate(() => state.layers.length)).toBe(n);
  // A selects all, a box on the desk selects what it touches, Home frames everything
  await page.keyboard.press("a");
  expect(await page.evaluate(() => deskSel.size)).toBe(ids.length);
  await page.keyboard.press("Alt+a");
  expect(await page.evaluate(() => deskSel.size)).toBe(0);
  // Tab opens the active node, Tab again comes back to the desk
  await page.waitForTimeout(400);  // not a double click with the click above
  await head.click(); await page.keyboard.press("Tab");
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("draw");
  await page.keyboard.press("Tab");
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("desk");
  // the wheel zooms, Space held with the mouse pans
  const z0 = await page.evaluate(() => state.desk.view.z);
  await page.mouse.move(600, 400); await page.mouse.wheel(0, -400);
  expect(await page.evaluate(() => state.desk.view.z)).toBeGreaterThan(z0);
  const x0 = await page.evaluate(() => state.desk.view.x);
  await page.keyboard.down("Space"); await page.mouse.move(700, 420, { steps: 4 }); await page.keyboard.up("Space");
  expect(await page.evaluate(() => state.desk.view.x)).toBeCloseTo(x0 + 100, 0);
  expect(await page.evaluate(() => ui.playing)).toBe(false);  // a held Space pans, a tap plays
  expect(await invariants(page)).toEqual([]);
  // the places are saved with the project
  const s = await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk.nodes);
  expect(Object.keys(s)).toEqual(expect.arrayContaining(ids));
  expect(errors).toEqual([]);
});

test("Scrivania wires: Speakers are heard, Esporta exports what reaches it, sliders, cut and tie", async ({ page }) => {
  const errors = await openApp(page, true);
  const tracks = await page.evaluate(() => trackRows().map(r => r.id));
  expect(await page.evaluate(() => [...deskRoutes(null).keys()].sort())).toEqual([...tracks].sort());
  // a muted Speaker: nothing is heard, and what it fed (Esporta) gets nothing either
  await page.click(".dnode[data-id=speaker] .dn-head .dn-mute");
  expect(await page.evaluate(() => deskRoutes(null).size)).toBe(0);
  expect(await page.evaluate(() => deskRoutes(deskExportTarget()).size)).toBe(0);
  expect(await page.locator(".dnode[data-id=export].dead").count()).toBe(1);
  await page.click(".dnode[data-id=speaker] .dn-head .dn-mute");
  expect(await page.evaluate(() => deskRoutes(null).size)).toBe(tracks.length);
  // a second Esporta, and the beat wired into it from its socket: it exports the beat alone
  const beat = await page.evaluate(() => state.beats[0].id);
  const ex2 = await page.evaluate(() => { deskAdd("export", [1400, 700]); deskFit(deskNodes, true); return state.desk.extra[state.desk.extra.length - 1].id; });
  const mid = async sel => { const r = await page.locator(sel).boundingBox(); return [r.x + r.width / 2, r.y + r.height / 2]; };
  const a = await mid(`.dnode[data-id="${beat}"] [data-sock="out:o"]`), t = await mid(`.dnode[data-id="${ex2}"] [data-sock="in:new"]`);
  await page.mouse.move(...a); await page.mouse.down(); await page.mouse.move(t[0] - 20, t[1], { steps: 8 }); await page.mouse.move(...t); await page.mouse.up();
  expect(await page.evaluate(id => [...deskRoutes(id).keys()], ex2)).toEqual([beat]);
  expect(await page.evaluate(id => { state.desk.last = id; return deskExportTarget(); }, ex2)).toBe(ex2);
  expect(await page.evaluate(id => allNotes(true, deskRoutes(id)).every(n => n.layer === state.beats[0].id), ex2)).toBe(true);
  // a Mixer row: its volume dragged as in Blender, its pan typed on the keypad
  const row = await page.evaluate(() => state.desk.links.find(l => l.to === "mixer").id);
  await page.locator(".dnode[data-id=mixer] .dn-port.in .dn-chev").first().click();
  const sl = await page.locator(".dnode[data-id=mixer] .num").first().boundingBox();
  await page.mouse.move(sl.x + sl.width - 10, sl.y + 10); await page.mouse.down(); await page.mouse.move(sl.x + sl.width / 2, sl.y + 10, { steps: 6 }); await page.mouse.up();
  const vol = await page.evaluate(id => state.desk.links.find(l => l.id === id).vol, row);
  expect(vol).toBeGreaterThan(0.15); expect(vol).toBeLessThan(0.6);  // half the slider: half of 0..150%
  await page.locator(".dnode[data-id=mixer] .num").nth(1).click();
  await expect(page.locator(".num-pad")).toBeVisible();
  await page.keyboard.type("-25"); await page.keyboard.press("Enter");
  expect(await page.evaluate(id => state.desk.links.find(l => l.id === id).pan, row)).toBeCloseTo(-0.25, 5);
  // Ctrl + right drag cuts the wire into the Speaker; Ctrl+Z puts it back
  const sp = await mid(".dnode[data-id=speaker] .dn-port.in:not(.empty)"), sx = (await page.locator(".dnode[data-id=speaker]").boundingBox()).x - 18;
  await page.keyboard.down("Control");
  await page.mouse.move(sx, sp[1] - 20); await page.mouse.down({ button: "right" }); await page.mouse.move(sx, sp[1] + 20, { steps: 6 }); await page.mouse.up({ button: "right" });
  await page.keyboard.up("Control");
  expect(await page.evaluate(() => state.desk.links.filter(l => l.to === "speaker").length)).toBe(0);
  expect(await page.evaluate(() => deskRoutes(null).size)).toBe(0);
  await page.keyboard.press("Control+z");
  expect(await page.evaluate(() => state.desk.links.filter(l => l.to === "speaker").length)).toBe(1);
  // the tie tool: a line across the wires into the Mixer gathers them
  await page.click("#deskCap [data-dtool=tie]");
  const mx = await page.locator(".dnode[data-id=mixer]").boundingBox(), rows = page.locator(".dnode[data-id=mixer] .dn-port.in:not(.empty)");
  const y0 = (await rows.first().boundingBox()).y - 6, y1 = (await rows.last().boundingBox()).y + 30;
  await page.mouse.move(mx.x - 16, y0); await page.mouse.down(); await page.mouse.move(mx.x - 16, y1, { steps: 8 }); await page.mouse.up();
  await page.click("#deskCap [data-dtool=select]");
  expect(await page.evaluate(() => state.desk.ties.length)).toBe(1);
  expect(await page.evaluate(() => state.desk.links.filter(l => (l.via || []).length).length)).toBeGreaterThan(1);
  expect(await page.evaluate(() => deskRoutes(null).size)).toBe(tracks.length);  // a tie changes nothing you hear
  // all of it is saved with the project
  const saved = await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk);
  expect(saved.links.length).toBe(await page.evaluate(() => state.desk.links.length));
  expect(saved.ties.length).toBe(1);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Scrivania: effect nodes, signal colours, Rec writes volume moves into the loop", async ({ page }) => {
  const errors = await openApp(page, true);
  // an Eco between the Mixer and the Speaker: every track goes through it; wires say what they carry
  const fx = await page.evaluate(() => {
    const d = deskGraph(), l = d.links.find(x => x.from === "mixer" && x.to === "speaker");
    deskAdd("fx:use_echo", [d.nodes.speaker.x, d.nodes.speaker.y - 260]);
    const id = d.extra[d.extra.length - 1].id;
    l.to = id; d.links.push({ id: "wfx", from: id, out: "o", to: "speaker" });
    changed(); renderDesk(); deskFit(deskNodes, true);
    return id;
  });
  expect(await page.evaluate(id => [...deskRoutes(null).values()].every(r => r.fx.join() === id), fx)).toBe(true);
  const colors = await page.evaluate(() => { const idx = deskIndex(); return { one: wireColor(idx, idx.links.find(l => l.to === "mixer")), mix: wireColor(idx, idx.links.find(l => l.from === "mixer")) }; });
  expect(colors.one).not.toBe(colors.mix);  // several tracks: the same green, darker
  expect(await page.evaluate(() => flowColor(2) === shade(typeColor("audio"), darkMode ? 0.25 : 0.38))).toBe(true);
  expect(await page.locator(`.dnode[data-id="${fx}"] .num`).count()).toBeGreaterThan(1);
  expect(await page.evaluate(async () => (await collectParts(true)).every(p => p.buf && p.buf.length > 0))).toBe(true);
  // Rec while playing: a Mixer row volume moved is written along the loop
  const row = await page.evaluate(() => state.desk.links.find(l => l.to === "mixer").id);
  await page.locator(".dnode[data-id=mixer] .dn-port.in .dn-chev").first().click();
  await page.evaluate(() => { play(); setRecording(true); });
  expect(await page.evaluate(() => ui.recording)).toBe(true);
  const sl = await page.locator(".dnode[data-id=mixer] .num").first().boundingBox();
  await page.mouse.move(sl.x + sl.width - 10, sl.y + 10); await page.mouse.down();
  for (let k = 1; k <= 10; k++) { await page.mouse.move(sl.x + sl.width - 10 - k * 12, sl.y + 10); await page.waitForTimeout(60); }
  await page.mouse.up();
  await page.evaluate(() => { setRecording(false); stop(); });
  const pts = await page.evaluate(id => (state.desk.auto || {})["lv:" + id] || [], row);
  expect(pts.length).toBeGreaterThan(3);
  expect(await page.locator(".dnode[data-id=mixer] .num.auto").count()).toBe(1);
  // the sound is baked with the curve, and the curve is saved with the project
  const baked = await page.evaluate(async () => (await collectParts(true)).find(p => p.id === state.desk.links.find(l => l.to === "mixer").from));
  expect(baked.vol).toBe(1);
  expect(await page.evaluate(id => sanitize(JSON.parse(JSON.stringify(state))).desk.auto["lv:" + id].length, row)).toBe(pts.length);
  await page.keyboard.press("Control+z");
  expect(await page.evaluate(id => !(state.desk.auto || {})["lv:" + id], row)).toBe(true);  // one take, one undo
  // the Filtro: its frequency recorded the same way, and drawn inside the number
  const flt = await page.evaluate(() => { const d = deskGraph(); deskAdd("fx:filter", [d.nodes.mixer.x, d.nodes.mixer.y + 420]); const id = d.extra[d.extra.length - 1].id; d.links.push({ id: "wflt", from: state.beats[0].id, out: "o", to: id }); d.links.push({ id: "wflt2", from: id, out: "o", to: "speaker" }); d.links = d.links.filter(l => !(l.from === state.beats[0].id && l.to === "mixer")); changed(); renderDesk(); deskFit(deskNodes, true); return id; });
  await page.evaluate(() => { play(); setRecording(true); });
  const fs = await page.locator(`.dnode[data-id="${flt}"] .dn-pad`).boundingBox();
  await page.mouse.move(fs.x + fs.width / 2, fs.y + fs.height / 2); await page.mouse.down();
  for (let k = 1; k <= 10; k++) { await page.mouse.move(fs.x + fs.width / 2 - k * 8, fs.y + fs.height / 2 - k * 2); await page.waitForTimeout(60); }
  await page.mouse.up();
  await page.evaluate(() => { setRecording(false); stop(); });
  expect(await page.evaluate(id => ((state.desk.auto || {})["f:" + id + ":cutoff"] || []).length, flt)).toBeGreaterThan(3);
  expect(await page.evaluate(id => ((state.desk.auto || {})["f:" + id + ":res"] || []).length, flt)).toBeGreaterThan(3);
  expect(await page.locator(`.dnode[data-id="${flt}"] .dn-pad.auto`).count()).toBe(1);
  expect(await page.evaluate(async () => (await collectParts(true)).find(p => p.id === state.beats[0].id).buf.length > 0)).toBe(true);
  expect(await page.evaluate(id => Object.keys(sanitize(JSON.parse(JSON.stringify(state))).desk.auto).includes("f:" + id + ":cutoff"), flt)).toBe(true);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Scrivania: Oscillatore and Numero drive numbers, Teletrasporto carries wires, Visualizzatore", async ({ page }) => {
  const errors = await openApp(page, true);
  // a Numero wired to the pan of a track by its grey socket: the pan follows the Numero
  const ids = await page.evaluate(() => {
    const d = deskGraph(), l = state.layers[0].id;
    d.nodes[l].o = ["o"];
    deskAdd("num", [d.nodes[l].x - 320, d.nodes[l].y]);
    const num = d.extra[d.extra.length - 1].id;
    renderDesk(); deskFit(deskNodes, true);
    return { l, num };
  });
  const mid = async sel => { const r = await page.locator(sel).boundingBox(); return [r.x + r.width / 2, r.y + r.height / 2]; };
  const a = await mid(`.dnode[data-id="${ids.num}"] [data-sock="out:o"]`), b = await mid(`.dnode[data-id="${ids.l}"] [data-sock="pin:p:${ids.l}"]`);
  await page.mouse.move(...a); await page.mouse.down(); await page.mouse.move(b[0] + 20, b[1], { steps: 8 }); await page.mouse.move(...b); await page.mouse.up();
  expect(await page.evaluate(ids => state.desk.links.filter(l => l.param === "p:" + ids.l && l.from === ids.num).length, ids)).toBe(1);
  expect(await page.evaluate(ids => { state.desk.extra.find(x => x.id === ids.num).set.value = 1; return paramFn("p:" + ids.l, 0)(0.3); }, ids)).toBeCloseTo(1, 5);
  expect(await page.locator(`.dnode[data-id="${ids.l}"] .num.driven`).count()).toBe(1);
  expect(await page.evaluate(ids => deskRoutes(null).has(ids.l), ids)).toBe(true);  // a value is no sound: it changes no route
  // an Oscillatore on the same pan: it swings around it
  const swing = await page.evaluate(ids => {
    const d = deskGraph(); deskAdd("lfo", [0, 0]); const lfo = d.extra[d.extra.length - 1].id;
    d.links = d.links.filter(l => l.from !== ids.num); d.links.push({ id: "wlfo", from: lfo, out: "o", to: ids.l, param: "p:" + ids.l });
    const fn = paramFn("p:" + ids.l, 0), vals = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7].map(fn);
    return [Math.min(...vals), Math.max(...vals)];
  }, ids);
  expect(swing[0]).toBeLessThan(-0.2); expect(swing[1]).toBeGreaterThan(0.2);
  expect(await page.evaluate(async ids => (await collectParts(true)).find(p => p.id === ids.l).vol, ids)).toBe(1);  // baked with the swing
  // Teletrasporto: what enters a slot of one comes out of that slot of the other on the same channel; a Visualizzatore after it
  const tele = await page.evaluate(() => {
    const d = deskGraph(), l = d.links.find(x => x.from === "speaker" && x.to === "export");
    deskAdd("tele", [0, 900]); const t1 = d.extra[d.extra.length - 1].id;
    deskAdd("tele", [900, 900]); const t2 = d.extra[d.extra.length - 1].id;
    deskAdd("meter", [1300, 900]); const m = d.extra[d.extra.length - 1].id;
    l.to = t1; l.port = "t1"; d.links.push({ id: "wt2", from: t2, out: "t1", to: "export" }, { id: "wt3", from: t2, out: "t1", to: m });  // into slot 1, out of slot 1
    changed(); renderDesk();
    const exp = deskRoutes("export").size, meter = deskRoutes(m).size;
    d.extra.find(x => x.id === t2).ch = 2;
    return { exp, meter, apart: deskRoutes("export").size, m };
  });
  expect(tele.exp).toBe(await page.evaluate(() => trackRows().length));
  expect(tele.meter).toBe(tele.exp);
  expect(tele.apart).toBe(0);  // another channel: nothing comes through
  expect(await page.locator(`.dnode[data-id="${tele.m}"] canvas`).count()).toBe(1);
  // Esporta has no mute
  expect(await page.locator(".dnode[data-id=export] .dn-head .dn-mute").count()).toBe(0);
  const saved = await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk);
  expect(saved.links.some(l => l.param)).toBe(true);
  expect(saved.extra.filter(x => x.kind === "tele").map(x => x.ch).sort()).toEqual([1, 2]);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Scrivania: Cornice, Mix A/B, Inviluppo and Spettro", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => { ui.kbH = -1; applyKbH(); });  // the keyboard down: the whole Scrivania free
  // Mix A/B: the first track on A, the second on B, Fattore 0.25 = 75% A and 25% B
  const mix = await page.evaluate(() => {
    const d = deskGraph(), rows = trackRows(), mixer = d.extra.find(x => x.kind === "mixer").id, [a, b] = [rows[0].id, rows[1].id];
    deskAdd("mix", [0, -400]); const mx = d.extra[d.extra.length - 1].id;
    d.links = d.links.filter(l => !(l.to === mixer && (l.from === a || l.from === b)));
    d.links.push({ id: "wa", from: a, out: "o", to: mx }, { id: "wb", from: b, out: "o", to: mx, port: "b" }, { id: "wm", from: mx, out: "o", to: mixer });
    d.extra.find(x => x.id === mx).set.fac = 0.25;
    changed(); renderDesk();
    const r = deskRoutes(null);
    return { a: r.get(a).vol, b: r.get(b).vol, mx };
  });
  expect(mix.a).toBeCloseTo(0.75, 5); expect(mix.b).toBeCloseTo(0.25, 5);
  expect(await page.locator(`.dnode[data-id="${mix.mx}"] .dn-ab`).count()).toBe(2);
  // Ctrl+J: a Cornice around the Mixer; a tie let go near its edge clings to it, and moves with it
  await page.evaluate(() => { renderDesk(); deskFit(deskNodes, true); deskSelect(["mixer"]); });
  await page.locator("#viewDesk").hover({ position: { x: 600, y: 300 } });
  await page.keyboard.press("Control+j");
  const fr = await page.evaluate(() => {
    const d = deskGraph(), fr = d.extra.find(x => x.kind === "frame").id, q = deskPos(fr), l = d.links.find(x => x.from === "mixer");
    d.ties.push("tz1"); d.nodes.tz1 = { x: q.x + d.extra.find(x => x.id === fr).w + 6, y: q.y + 120 }; l.via = ["tz1"];
    renderDesk(); deskSnapTies(["tz1"]);
    return { fr, framed: deskFramed(fr), at: deskPos("tz1").at, dx: deskPos("tz1").x - q.x - d.extra.find(x => x.id === fr).w };
  });
  expect(fr.framed.sort()).toEqual(["mixer", "tz1"]);
  expect(fr.at).toEqual([fr.fr, "r"]); expect(fr.dx).toBe(0);
  expect(await page.locator(`.dnode[data-id="${fr.fr}"] .dn-sock`).count()).toBe(0);  // no sockets on a Cornice
  // moving the Cornice by its title moves the Mixer and the tie
  const before = await page.evaluate(() => [deskPos("mixer").x, deskPos("tz1").x]);
  const head = await page.locator(`.dnode[data-id="${fr.fr}"] .dn-head`).boundingBox();
  await page.mouse.move(head.x + 40, head.y + 15); await page.mouse.down(); await page.mouse.move(head.x + 140, head.y + 15, { steps: 6 }); await page.mouse.up();
  const after = await page.evaluate(() => [deskPos("mixer").x, deskPos("tz1").x]);
  expect(after[0]).toBeGreaterThan(before[0] + 30); expect(after[1] - before[1]).toBe(after[0] - before[0]);
  // Inviluppo: the Beat into it, it ducks the volume of a track; Spettro after the Mixer
  const env = await page.evaluate(() => {
    const d = deskGraph(), rows = trackRows(), beat = rows.find(r => r.kind === "beat").id, l = rows.find(r => r.kind === "layer").id;
    deskAdd("env", [0, 900]); const env = d.extra[d.extra.length - 1].id;
    deskAdd("spectrum", [400, 900]); const sp = d.extra[d.extra.length - 1].id;
    d.links.push({ id: "we", from: beat, out: "o", to: env }, { id: "wv", from: env, out: "o", to: l, param: "v:" + l }, { id: "ws", from: "mixer", out: "o", to: sp });
    changed(); renderDesk();
    return { env, sp, l, into: deskRoutes(env).size, spec: deskRoutes(sp).size };
  });
  expect(env.into).toBe(1);
  expect(env.spec).toBeGreaterThan(0);
  await page.evaluate(() => play());
  await expect.poll(() => page.evaluate(id => (deskEnvData.get(id) || []).length, env.env), { timeout: 15000 }).toBeGreaterThan(10);
  const duck = await page.evaluate(ids => { const fn = paramFn("v:" + ids.l, 0.85), v = Array.from({ length: 64 }, (_, i) => fn(i / 64)); return [Math.min(...v), Math.max(...v)]; }, env);
  expect(duck[0]).toBeLessThan(0.6); expect(duck[1]).toBeLessThanOrEqual(0.85 + 1e-6);
  await page.evaluate(() => stop());
  const saved = await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk);
  expect(saved.extra.map(x => x.kind)).toEqual(expect.arrayContaining(["mix", "frame", "env", "spectrum"]));
  expect(saved.nodes.tz1.at).toEqual([fr.fr, "r"]);
  expect(saved.links.find(l => l.id === "wb").port).toBe("b");
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Scrivania: timeline dock draws curves and moves the cursor; notes go from track to track", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.click("#deskTimeBtn");  // the timeline takes the place of the keyboard, the islands rise above it
  expect(await page.evaluate(() => [keysFolded(), ui.deskTimeline])).toEqual([true, true]);
  const l = await page.evaluate(() => { const l = state.layers[0].id; deskSelect([l]); return l; });
  await expect.poll(async () => (await page.locator("#transport").boundingBox()).y + 60).toBeLessThan((await page.locator("#deskDock").boundingBox()).y + 4);
  await expect.poll(async () => (await page.locator("#deskDock").boundingBox()).height).toBeGreaterThan(80);
  await page.evaluate(() => Promise.all(document.getAnimations().filter(a => a.effect && a.effect.getTiming().iterations !== Infinity).map(a => a.finished.catch(() => {}))));  // the dock done sliding up
  const dock = await page.locator("#deskDock").boundingBox();  // the ruler and the Volume and Pan lanes of the chosen track
  // a finger across the Volume lane writes a curve
  const y = dock.y + 28 + 4 + 12;
  await page.mouse.move(dock.x + 140, y); await page.mouse.down();
  for (let i = 1; i <= 12; i++) await page.mouse.move(dock.x + 140 + i * 50, y + (i % 2 ? 8 : -8));
  await page.mouse.up();
  expect(await page.evaluate(l => (autoCurve("v:" + l) || []).length, l)).toBeGreaterThan(5);
  expect(await page.evaluate(l => !!paramFn("v:" + l, 0.85), l)).toBe(true);
  // a tap on the ruler moves the time cursor there
  await page.mouse.click(dock.x + 104 + (dock.width - 118) * 0.5, dock.y + 12);
  expect(await page.evaluate(() => ui.startFrac)).toBeCloseTo(0.5, 1);
  // notes: a track's Note socket into Accordi, Accordi into a new track that plays them
  const ids = await page.evaluate(() => {
    const d = deskGraph(), a = state.layers[0].id;
    deskAdd("chord", [d.nodes[a].x + 400, d.nodes[a].y - 300]); const ch = d.extra.at(-1).id;
    deskAdd("layer", [d.nodes[a].x + 750, d.nodes[a].y - 300]); const b = state.layers.at(-1).id;
    deskAdd("inst", [d.nodes[a].x + 750, d.nodes[a].y - 600], { dir: "in", node: b, level: "new" });  // a track plays only through a Strumento
    renderDesk(); deskFit(deskNodes, true); deskSelect([]);
    return { a, ch, b };
  });
  const mid = async sel => { const r = await page.locator(sel).first().boundingBox(); return [r.x + r.width / 2, r.y + r.height / 2]; };
  const drag = async (a, b) => { await page.mouse.move(...a); await page.mouse.down(); await page.mouse.move(b[0] + 15, b[1], { steps: 8 }); await page.mouse.move(...b); await page.mouse.up(); };
  await drag(await mid(`.dnode[data-id="${ids.a}"] [data-sock="out:n"]`), await mid(`.dnode[data-id="${ids.ch}"] [data-sock="in:new"]`));
  await drag(await mid(`.dnode[data-id="${ids.ch}"] [data-sock="out:n"]`), await mid(`.dnode[data-id="${ids.b}"] [data-sock="in:n"]`));
  const got = await page.evaluate(async ids => {
    const own = []; interpretLayer(state.layers.find(x => x.id === ids.a), [], own);
    const parts = await collectParts(false);
    return { own: own.filter(n => !isDrum(n.inst)).length, into: notesInto(ids.b, true).length, part: !!parts.find(q => q.id === ids.b),
      saved: sanitize(JSON.parse(JSON.stringify(state))).desk.links.filter(l => l.out === "n").length };
  }, ids);
  expect(got.into).toBeGreaterThanOrEqual(got.own * 3);  // a chord of three on each note
  expect(got.part).toBe(true);
  expect(got.saved).toBe(2);
  expect(await page.locator(`.dnode[data-id="${ids.b}"] [data-sock="in:lv"]`).count()).toBe(1);  // a socket for its Strumento
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Scrivania: every node wired to every other renders, saves and comes back", async ({ page }) => {
  test.setTimeout(240000);
  const errors = await openApp(page, true);
  const out = await page.evaluate(async () => {
    const kinds = ["mixer", "speaker", "export", "fx:filter", "fx:reverb", "fx:use_echo", "lfo", "num", "tele", "meter", "frame", "mix", "spectrum", "sand", "env", "arp", "chord", "quant"];
    const d = deskGraph(), made = {};
    for (const k of kinds) { deskAdd(k, [Math.random() * 2000, Math.random() * 2000]); made[k] = d.extra.at(-1).id; }
    const track = state.layers[0].id, beat = (state.beats[0] || {}).id;
    const audioFrom = [track, beat, ...["mixer", "fx:filter", "fx:use_echo", "tele", "mix", "arp", "chord", "quant", "frame", "speaker"].map(k => made[k])].filter(Boolean);
    const audioTo = ["mixer", "speaker", "export", "fx:filter", "fx:reverb", "fx:use_echo", "tele", "meter", "mix", "spectrum", "sand", "env", "arp", "chord", "quant"].map(k => made[k]);
    const problems = [];
    let n = 0;
    for (const from of audioFrom) for (const to of audioTo) {
      if (from === to) continue;
      d.links.push({ id: "w" + n++, from, out: "o", to, ...(n % 2 ? { port: "b" } : {}) });
    }
    for (const v of [made.lfo, made.num, made.env]) for (const key of ["v:" + track, "p:" + track, "f:" + made["fx:filter"] + ":cutoff", "f:" + made.mix + ":fac", "f:" + made.num + ":value"])
      d.links.push({ id: "w" + n++, from: v, out: "o", to: key.startsWith("f:") ? key.split(":")[1] : track, param: key });
    d.links.push({ id: "n1", from: track, out: "n", to: made.arp }, { id: "n2", from: made.arp, out: "n", to: made.chord }, { id: "n3", from: made.chord, out: "n", to: state.layers[1].id }, { id: "n4", from: state.layers[1].id, out: "n", to: track });  // a loop of notes too
    changed();
    try { renderDesk(); } catch (e) { problems.push("render " + e.message); }
    for (const target of [null, made.export, made.meter, made.spectrum, made.sand, made.env, made.tele]) {
      try { deskRoutes(target); } catch (e) { problems.push("routes " + e.message); }
    }
    try { await collectParts(true); await collectParts(true, made.export); } catch (e) { problems.push("parts " + e.message); }
    try { allNotes(true, deskRoutes(made.export)); } catch (e) { problems.push("notes " + e.message); }
    try { deskLiveSet(); deskWirePaths(); deskDockLayout(); } catch (e) { problems.push("draw " + e.message); }
    const saved = sanitize(JSON.parse(JSON.stringify(state)));
    const kept = saved.desk.extra.length;
    state = saved; renderDesk();
    // each kind alone, deleted, undone
    for (const k of Object.keys(made)) { deskDelete([made[k]]); undo(); }
    return { problems, kept, links: saved.desk.links.length };
  });
  expect(out.problems).toEqual([]);
  expect(out.kept).toBeGreaterThanOrEqual(17);
  expect(out.links).toBeGreaterThan(50);
  expect(errors).toEqual([]);
});

test("Scrivania round 8: Tab pie, sectioned Aggiungi, pen and eraser, Voce node, keys do not pan", async ({ page }) => {
  const errors = await openApp(page, true);
  const lid = await page.evaluate(() => state.layers[0].id);
  await page.evaluate(id => deskSelect([id]), lid);
  // Tab held: the pie opens, the rest of the screen steps away; released over Disegna it opens there
  await page.mouse.move(600, 380);
  await page.keyboard.down("Tab"); await page.waitForTimeout(400);
  await expect(page.locator(".tab-pie .pie-item")).not.toHaveCount(0);
  expect(await page.evaluate(() => $("#app").classList.contains("pie-hold"))).toBe(true);
  await page.mouse.move(480, 382); await page.keyboard.up("Tab");
  expect(await page.evaluate(() => [ui.view, $("#app").classList.contains("pie-hold")])).toEqual(["draw", false]);
  await page.keyboard.press("Tab");  // a tap: back out
  expect(await page.evaluate(() => ui.view)).toBe("desk");
  // Aggiungi in sections: hovering a section opens its menu
  await page.mouse.move(600, 300); await page.keyboard.press("Shift+A");
  await page.locator(".ctx-menu .menu-item.has-sub").nth(2).hover();
  await expect(page.locator(".ctx-sub")).toHaveCount(1);
  await page.keyboard.press("Escape"); await page.mouse.click(1100, 700);
  // the pen writes over the desk, the eraser rubs it out, Ctrl+Z brings it back
  await page.keyboard.press("d");
  await page.mouse.move(700, 160); await page.mouse.down(); await page.mouse.move(800, 200, { steps: 8 }); await page.mouse.up();
  expect(await page.evaluate(() => (state.desk.ink || []).length)).toBe(1);
  await page.keyboard.press("e");
  await page.mouse.move(700, 160); await page.mouse.down(); await page.mouse.move(800, 200, { steps: 8 }); await page.mouse.up();
  expect(await page.evaluate(() => (state.desk.ink || []).length)).toBe(0);
  await page.keyboard.press("Control+z");
  expect(await page.evaluate(() => (state.desk.ink || []).length)).toBe(1);
  await page.keyboard.press("v");
  // the Voce: a node of its own, its strokes sing
  const vid = await page.evaluate(() => { deskAdd("voice", [900, 500]); return state.active; });
  expect(await page.evaluate(id => [state.layers.find(x => x.id === id).sing, strokeInst(id)], vid)).toEqual([true, "VOICE"]);
  await expect(page.locator(`.dnode[data-id="${vid}"] .dn-chip`)).not.toHaveCount(0);
  // playing and dragging over the desk's keys leaves the view where it was
  if (await page.evaluate(() => keysFolded())) { await page.click("#kbdCall"); await page.waitForTimeout(500); }
  const v0 = await page.evaluate(() => JSON.stringify(state.desk.view)), k = await page.locator("#kbdDock .key").nth(8).boundingBox();
  await page.mouse.move(k.x + 10, k.y + k.height - 12); await page.mouse.down(); await page.mouse.move(k.x + 160, k.y + k.height - 40, { steps: 8 }); await page.mouse.up();
  expect(await page.evaluate(() => JSON.stringify(state.desk.view))).toBe(v0);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 9: Blender keys in Disegna, drawing past the loop makes it longer", async ({ page }) => {
  const errors = await openApp(page, true);
  if (!(await page.evaluate(() => keysFolded()))) { await page.click("#kbdCall"); await page.waitForTimeout(500); }
  await page.evaluate(() => enterNode(state.layers[0].id)); await page.waitForTimeout(600);
  // Space held + mouse pans, a tap of Space plays, Home frames it all
  await page.mouse.move(600, 400); await page.mouse.wheel(0, -300);
  const bx0 = await page.evaluate(() => view.bx);
  await page.keyboard.down("Space"); await page.mouse.move(520, 400, { steps: 5 }); await page.keyboard.up("Space");
  expect(await page.evaluate(() => view.bx)).toBeGreaterThan(bx0);
  await page.keyboard.press("Home");
  expect(await page.evaluate(() => [view.zx, view.bx])).toEqual([1, 0]);
  await page.keyboard.press("a");
  expect(await page.evaluate(() => sel ? sel.ids.size : 0)).toBeGreaterThan(0);
  await page.keyboard.press("Alt+a");
  expect(await page.evaluate(() => sel)).toBeNull();
  // past the end of the loop: the board goes on, a stroke there makes the loop longer
  const bars = await page.evaluate(() => state.bars);
  await page.evaluate(() => { view.bx = loopBeats() / 2; viewChanged(); });
  const [x0, x1, y] = await page.evaluate(() => [xOf(loopBeats() + 1), xOf(loopBeats() + 3), yOf(state.low + 12)]);
  await page.mouse.move(x0, y); await page.mouse.down(); await page.mouse.move(x1, y, { steps: 10 }); await page.mouse.up();
  expect(await page.evaluate(() => state.bars)).toBe(bars + 1);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 9: desk notes with the brushes of Disegna, point eraser, Note node", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.click("#deskCap [data-dtool=pen]");
  await page.evaluate(() => { ui.brush = "marker"; });
  await page.mouse.move(640, 160); await page.mouse.down(); await page.mouse.move(900, 160, { steps: 12 }); await page.mouse.up();
  expect(await page.evaluate(() => state.desk.ink.map(k => [k.brush, k.r.length > 2]))).toEqual([["marker", true]]);
  await page.click("#deskCap [data-dtool=pen]");  // again: the brushes
  await expect(page.locator(".ctx-menu .menu-item")).toHaveCount(10);
  await page.click("#deskCap [data-dtool=inkErase]");  // a tap elsewhere closes the menu
  await expect(page.locator(".ctx-menu")).toHaveCount(0);
  await page.evaluate(() => { ui.eraser = "point"; });
  await page.mouse.move(770, 130); await page.mouse.down(); await page.mouse.move(770, 190, { steps: 4 }); await page.mouse.up();
  expect(await page.evaluate(() => state.desk.ink.length)).toBe(2);  // the middle went, the two ends stay
  const id = await page.evaluate(() => { deskAdd("text", [300, 300]); return state.desk.extra.find(x => x.kind === "text").id; });
  const ta = page.locator(`.dnode[data-id="${id}"] textarea`);
  await ta.fill("Ritornello alla battuta 9"); await ta.blur();
  expect(await page.evaluate(id => state.desk.extra.find(x => x.id === id).text, id)).toBe("Ritornello alla battuta 9");
  expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk.extra.some(x => x.kind === "text" && x.text))).toBe(true);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 9: note colours, pie with nothing selected hides and deletes notes", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.click("#deskCap [data-dtool=pen]");
  await page.click("#deskCap [data-dtool=pen]");
  await expect(page.locator(".ctx-swatch")).toHaveCount(7);
  await page.locator(".ctx-swatch").nth(1).click();
  expect(await page.evaluate(() => ui.deskInkColor)).toBe("blue");
  if (await page.locator(".ctx-menu").count()) await page.keyboard.press("Escape");
  await page.mouse.move(640, 160); await page.mouse.down(); await page.mouse.move(900, 160, { steps: 12 }); await page.mouse.up();
  expect(await page.evaluate(() => state.desk.ink.map(k => k.c))).toEqual(["blue"]);
  await page.evaluate(() => deskSelect([]));
  await page.mouse.move(640, 420);
  await page.keyboard.down("Tab");
  await expect(page.locator(".tab-pie .pie-item")).toHaveCount(7);  // with Riordina
  await page.locator(".tab-pie .pie-item.danger").click();
  await page.keyboard.up("Tab");
  await expect.poll(() => page.evaluate(() => (state.desk.ink || []).length)).toBe(0);
  await page.evaluate(() => deskSelect([state.layers[0].id]));
  await page.keyboard.down("Tab");
  await expect(page.locator(".tab-pie .pie-item")).toHaveCount(3);  // Disegna, Modifica MIDI, Tracce
  await page.keyboard.up("Tab");
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 10: Trasponi, Umanizza and Scala change the notes of a track", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(() => {
    const L = state.layers.find(l => l.name === "Melody"), base = []; interpretLayer(L, base, []);
    const node = (kind, set) => ({ id: "t" + kind, kind, set });
    const p = evs => evs.map(e => Math.round(evPitch(e)));
    const up = p(noteChain(base, [node("transpose", { semi: 2, octs: -1 })]));
    const inScale = p(noteChain(base, [node("transpose", { semi: 1 }), node("scale", { scale: "MAJOR" })])).every(m => [0, 2, 4, 5, 7, 9, 11].includes(((m - state.root) % 12 + 12) % 12));
    const hu = noteChain(base, [node("human", { time: 1, vel: 1 })]), hu2 = noteChain(base, [node("human", { time: 1, vel: 1 })]);
    return { up: up.map((m, i) => m - p(base)[i]), inScale, moved: hu.some((e, i) => Math.abs(e.start - base[i].start) > 1e-4), same: JSON.stringify(hu.map(e => e.start)) === JSON.stringify(hu2.map(e => e.start)) };
  });
  expect(new Set(r.up)).toEqual(new Set([-10]));
  expect(r.inScale).toBe(true);
  expect(r.moved).toBe(true);
  expect(r.same).toBe(true);  // the same small mistakes every time it plays
  const ids = await page.evaluate(() => { const L = state.layers.find(l => l.name === "Melody"); for (const k of ["transpose", "human", "scale"]) deskAdd(k, [900, 300], { dir: "out", node: L.id, key: "n" }); return state.desk.extra.filter(x => ["transpose", "human", "scale"].includes(x.kind)).map(x => x.id); });
  expect(ids.length).toBe(3);
  for (const id of ids) await expect(page.locator(`.dnode[data-id="${id}"] .dn-vals`)).toHaveCount(1);
  expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk.links.filter(l => l.out === "n").length)).toBe(3);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 10: Passi draws a row of values that moves a number", async ({ page }) => {
  const errors = await openApp(page, true);
  const id = await page.evaluate(() => { deskAdd("steps", [900, 200]); return state.desk.extra.find(x => x.kind === "steps").id; });
  await page.evaluate(id => deskFit([deskNode(id)], true), id);
  await page.waitForTimeout(300);
  const cv = await page.locator(`.dnode[data-id="${id}"] .dn-steps canvas`).boundingBox();
  const before = await page.evaluate(() => history.length);
  await page.mouse.move(cv.x + 4, cv.y + cv.height - 3); await page.mouse.down();
  await page.mouse.move(cv.x + cv.width - 4, cv.y + 3, { steps: 16 }); await page.mouse.up();
  const v = await page.evaluate(id => state.desk.extra.find(x => x.id === id).set.v, id);
  expect(v.slice(0, 1)).toBe("0");
  expect(v.slice(7, 8)).toBe("f");
  expect(await page.evaluate(() => history.length)).toBe(before + 1);  // one stroke, one undo step
  const r = await page.evaluate(id => {
    const L = state.layers[0], x = state.desk.extra.find(e => e.id === id);
    state.desk.links.push({ id: "wsteps", from: id, out: "o", to: L.id, param: "v:" + L.id });
    const s = sanitize(JSON.parse(JSON.stringify(state)));
    const fn = paramFn("v:" + L.id, 0.5), len = stepsValue(x, "len") / loopBeats();
    return { kept: s.desk.links.some(l => l.id === "wsteps"), a: fn(0.1 * len), b: fn(7.5 * len) };
  }, id);
  expect(r.kept).toBe(true);
  expect(r.a).toBeLessThan(0.05);
  expect(r.b).toBeGreaterThan(0.95);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 10: Ingresso MIDI plays and records into the tracks it is wired to", async ({ page }) => {
  const errors = await openApp(page, true);
  const [id, bass] = await page.evaluate(() => { deskAdd("midiin", [-400, 300]); return [state.desk.extra.find(x => x.kind === "midiin").id, state.layers.find(l => l.name === "Bass").id]; });
  await page.evaluate(() => deskFit(deskNodes, true));
  await page.waitForTimeout(300);
  const a = await page.locator(`.dnode[data-id="${id}"] [data-sock="out:n"]`).boundingBox();
  const b = await page.locator(`.dnode[data-id="${bass}"] [data-sock="in:n"]`).boundingBox();
  await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2); await page.mouse.down();
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 10 }); await page.mouse.up();
  expect(await page.evaluate(id => state.desk.links.filter(l => l.from === id).map(l => l.to), id)).toEqual([bass]);
  const r = await page.evaluate(bass => {
    midiMessage({ data: [0x90, 48, 100] }, "Piano");
    const held = [...heldNotes.values()].map(h => [h.layer, h.inst]);
    midiMessage({ data: [0x80, 48, 0] }, "Piano");
    const n0 = state.strokes.filter(s => s.layer === bass).length;
    ui.recording = ui.playing = true;  // a take: the note goes into Bass, not the active track
    heldNotes.set("m48@" + bass, { handle: { stop() {} }, midi: 48, inst: "BASS", vel: 0.8, beat: 0, layer: bass });
    noteOff("m48@" + bass);
    ui.recording = ui.playing = false;
    return { held, rec: state.strokes.filter(s => s.layer === bass).length - n0, none: midiInTargets("Piano", 3) !== null };
  }, bass);
  expect(r.held).toEqual([[bass, "BASS"]]);
  expect(r.rec).toBe(1);
  await page.evaluate(id => { state.desk.extra.find(x => x.id === id).ch = 2; }, id);
  expect(await page.evaluate(() => midiInTargets("Piano", 0))).toBeNull();  // channel 1 is not its channel: the active track plays it
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 10: Immagine from Aggiungi, one undo step takes it away", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.click("#crumbAdd");
  await page.locator(".ctx-menu .menu-item").filter({ hasText: /^(Ingressi|Inputs?)/ }).first().hover();
  const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
  const [fc] = await Promise.all([page.waitForEvent("filechooser"), page.locator(".ctx-menu .menu-item").filter({ hasText: /^(Picture|Immagine)/ }).last().click()]);
  await fc.setFiles({ name: "schizzo.png", mimeType: "image/png", buffer: png });
  await expect.poll(() => page.evaluate(() => state.desk.extra.filter(x => x.kind === "image" && x.src).length)).toBe(1);
  expect(await page.evaluate(() => state.desk.extra.find(x => x.kind === "image").name)).toBe("schizzo");
  await expect(page.locator(".dnode.k-image img")).toHaveCount(1);
  expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk.extra.some(x => x.kind === "image" && x.src.startsWith("data:image/jpeg")))).toBe(true);
  await page.evaluate(() => undo());
  expect(await page.evaluate(() => state.desk.extra.filter(x => x.kind === "image").length)).toBe(0);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 10: on a phone the desk tools stay under the top bar and Inquadra avoids the islands", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 664 });
  const errors = await openApp(page, true);
  const r = await page.evaluate(() => {
    deskFit(deskNodes, true);
    const top = document.querySelector("#topLeft").getBoundingClientRect(), cap = document.querySelector("#deskCap").getBoundingClientRect();
    const nodes = deskNodes.map(n => n.el.getBoundingClientRect());
    // on a phone the tools are a row at the bottom left: no node under them
    return { gap: cap.top - top.bottom, under: nodes.filter(b => b.left < cap.right && b.right > cap.left && b.bottom > cap.top && b.top < cap.bottom).length };
  });
  expect(r.gap).toBeGreaterThan(0);
  expect(r.under).toBe(0);
  expect(errors).toEqual([]);
});

test("Scrivania with fingers: pan, pinch, double tap opens a node", async ({ page, browserName }) => {
  test.skip(browserName !== "chromium", "touches are sent through Chrome's DevTools protocol");
  const errors = await openApp(page, true);
  const cdp = await page.context().newCDPSession(page);
  const touch = (type, pts) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints: pts.map(([x, y], id) => ({ x, y, id, radiusX: 5, radiusY: 5, force: 1 })) });
  const W = page.viewportSize().width;
  const v0 = await page.evaluate(() => ({ ...state.desk.view }));
  await touch("touchStart", [[W - 60, 140]]);
  for (let k = 1; k <= 6; k++) await touch("touchMove", [[W - 60 - k * 15, 140 + k * 10]]);
  await touch("touchEnd", []);
  const v1 = await page.evaluate(() => ({ ...state.desk.view }));
  expect(v1.x - v0.x).toBeCloseTo(-90, 0);
  await touch("touchStart", [[W / 2 - 50, 120], [W / 2 + 50, 120]]);  // over the nodes: a finger on a socket pulls a wire
  for (let k = 1; k <= 6; k++) await touch("touchMove", [[W / 2 - 50 - k * 8, 120], [W / 2 + 50 + k * 8, 120]]);
  await touch("touchEnd", []);
  expect(await page.evaluate(() => state.desk.view.z)).toBeGreaterThan(v1.z * 1.5);
  await page.evaluate(() => deskFit(deskNodes, true));
  const b = await page.locator(".dnode[data-id=export] .dn-body").boundingBox();
  for (let k = 0; k < 2; k++) { await touch("touchStart", [[b.x + 30, b.y + 20]]); await touch("touchEnd", []); await page.waitForTimeout(80); }
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("export");
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 11: a Modificatore dropped on a wire goes in between and changes the strokes of that track", async ({ page }) => {
  const errors = await openApp(page, true);
  const s = await page.evaluate(() => {
    const L = state.layers.find(l => l.name === "Melody"), mix = state.desk.extra.find(x => x.kind === "mixer").id;
    const wire = state.desk.links.find(l => l.from === L.id && l.to === mix);
    deskAdd("mod:array", [deskPos(mix).x - 60, deskPos(mix).y - 420]);
    const id = state.desk.extra.find(x => x.kind === "mod").id;
    deskFit([deskNode(L.id), deskNode(mix), deskNode(id)], true);
    return { L: L.id, mix, wire: wire.id, id, n0: layerStrokes(L).length, before: history.length };
  });
  await page.waitForTimeout(300);
  // the middle of the wire Melody > Mixer, and the head of the new node
  const mid = await page.evaluate(w => { drawDeskBg(); const p = deskWires.find(x => x.l.id === w).pts, r = deskEl.getBoundingClientRect(), [x, y] = bez(...p[0], ...p[p.length - 1], 0.5); return [x + r.left, y + r.top]; }, s.wire);
  const head = await page.locator(`.dnode[data-id="${s.id}"] .dn-head`).boundingBox();
  await page.mouse.move(head.x + 20, head.y + head.height / 2); await page.mouse.down();
  await page.mouse.move(mid[0], mid[1], { steps: 14 });
  expect(await page.evaluate(() => deskInsertWire)).toBe(s.wire);  // the wire lights up under the node
  await page.mouse.up();
  const r = await page.evaluate(s => {
    const L = state.layers.find(l => l.id === s.L), ls = state.desk.links;
    return { into: ls.filter(l => l.to === s.id).map(l => l.from), out: ls.find(l => l.from === s.id), n: layerStrokes(L).length, steps: history.length - s.before };
  }, s);
  expect(r.into).toEqual([s.L]);
  expect(r.out.to).toBe(s.mix);
  expect(r.out.id).toBe(s.wire);  // the Mixer keeps its row
  expect(r.n).toBe(s.n0 * 4);  // Array: four copies of each stroke
  expect(r.steps).toBe(1);  // moving and putting it in: one undo step
  // M switches it off (the strokes pass as they are), sanitize keeps it
  await page.evaluate(id => { deskSelect([id]); }, s.id);
  await page.keyboard.press("m");
  expect(await page.evaluate(s => layerStrokes(state.layers.find(l => l.id === s.L)).length, s)).toBe(s.n0);
  await page.keyboard.press("m");
  expect(await page.evaluate(() => sanitize(JSON.parse(JSON.stringify(state))).desk.extra.find(x => x.kind === "mod").m.count)).toBe(4);
  await page.evaluate(() => { undo(); undo(); undo(); });  // M, M, then the move that put it in
  expect(await page.evaluate(s => state.desk.links.find(l => l.id === s.wire).from, s)).toBe(s.L);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 11: a Modificatore after the Mixer works on every track, Casuale moves a number, F frames", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(() => {
    const mix = state.desk.extra.find(x => x.kind === "mixer").id, spk = state.desk.extra.find(x => x.kind === "speaker").id;
    const wire = state.desk.links.find(l => l.from === mix && l.to === spk);
    deskAdd("mod:mirror", [0, 0]);
    const id = state.desk.extra.find(x => x.kind === "mod").id;
    deskInsertOn(id, wire);
    const all = state.layers.map(l => modsOf(l).some(m => m.type === "mirror"));
    deskAdd("rand", [0, 400]);
    const x = state.desk.extra.find(e => e.kind === "rand"), L = state.layers[0];
    state.desk.links.push({ id: "wrand", from: x.id, out: "o", to: L.id, param: "v:" + L.id });
    const fn = paramFn("v:" + L.id, 0.5), vals = [0.05, 0.3, 0.55, 0.8].map(fn), again = [0.05, 0.3, 0.55, 0.8].map(paramFn("v:" + L.id, 0.5));
    return { all, vals, again, rand: x.id, kept: sanitize(JSON.parse(JSON.stringify(state))).desk.links.some(l => l.id === "wrand") };
  });
  expect(r.all.every(Boolean)).toBe(true);
  expect(new Set(r.vals.map(v => v.toFixed(3))).size).toBeGreaterThan(2);
  expect(r.again).toEqual(r.vals);  // the same every loop
  expect(r.kept).toBe(true);
  await page.evaluate(id => deskFit([deskNode(id)], true), r.rand);
  await page.waitForTimeout(250);
  await page.locator(`.dnode[data-id="${r.rand}"] .dn-seed`).click();
  expect(await page.evaluate(id => state.desk.extra.find(x => x.id === id).set.seed, r.rand)).toBe(2);
  // F: the selected node in the middle of the screen
  const bass = await page.evaluate(() => { deskFit(deskNodes, true); const id = state.layers.find(l => l.name === "Bass").id; deskSelect([id]); return id; });
  await page.mouse.move(400, 300);
  await page.keyboard.press("f");
  await page.waitForTimeout(600);
  const b = await page.locator(`.dnode[data-id="${bass}"]`).boundingBox(), W = page.viewportSize().width;
  expect(Math.abs(b.x + b.width / 2 - W / 2)).toBeLessThan(W * 0.2);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Round 11: a Traccia from a note wire plays those notes with the instrument of its Strumento", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(() => {
    const L = state.layers.find(l => l.name === "Melody"), n0 = state.layers.length;
    deskAdd("track", [900, 300], { dir: "out", node: L.id, key: "n" });
    const T = state.layers[state.layers.length - 1], mix = state.desk.extra.find(x => x.kind === "mixer").id;
    deskAdd("inst", [600, 300], { dir: "in", node: T.id, level: "new" });
    const I = state.desk.extra.at(-1);
    return { made: state.layers.length - n0, id: T.id, inst: I.id, kind: I.kind, notes: state.desk.links.some(l => l.out === "n" && l.from === L.id && l.to === T.id), mixed: state.desk.links.some(l => l.from === T.id && l.to === mix), wired: state.desk.links.some(l => l.out === "i" && l.from === I.id && l.to === T.id) };
  });
  expect(r.made).toBe(1);
  expect(r.kind).toBe("inst");
  expect(r.notes).toBe(true);
  expect(r.mixed).toBe(true);
  expect(r.wired).toBe(true);
  await expect(page.locator(`.dnode[data-id="${r.inst}"] select.dn-select`)).toHaveCount(1);
  await page.locator(`.dnode[data-id="${r.inst}"] select.dn-select`).selectOption("FLUTE");
  expect(await page.evaluate(id => layerInst(state.layers.find(l => l.id === id)), r.id)).toBe("FLUTE");
  expect(await page.evaluate(id => sanitize(JSON.parse(JSON.stringify(state))).layers.find(l => l.id === id).levels.map(v => v.inst), r.id)).toContain("FLUTE");
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Sabbia: the music shakes the sand into figures, exports a video, full screen opens and closes", async ({ page }) => {
  test.setTimeout(180000);
  const errors = await openApp(page, true);
  const id = await page.evaluate(() => {
    const mix = deskGraph().extra.find(x => x.kind === "mixer");
    deskAdd("sand", [6000, 6000], { dir: "out", node: mix.id, key: "o" });
    const id = deskGraph().extra.at(-1).id; deskFit([deskNode(id)], true); return id;
  });
  expect(await page.evaluate(id => state.desk.links.some(l => l.to === id), id)).toBe(true);
  const before = await page.evaluate(id => Array.from(sandSims.get(id).groups[0].x.slice(0, 50)), id);
  await page.evaluate(() => togglePlay());
  await expect.poll(() => page.evaluate(id => sandSims.get(id).groups.reduce((a, g) => a + g.modes.size, 0), id), { timeout: 15000 }).toBeGreaterThan(0);
  await page.waitForTimeout(800);
  const after = await page.evaluate(id => Array.from(sandSims.get(id).groups[0].x.slice(0, 50)), id);
  expect(after.some((v, i) => Math.abs(v - before[i]) > 1e-4)).toBe(true);
  expect(after.every(v => v >= 0 && v <= 1)).toBe(true);
  await page.locator(`.dnode[data-id="${id}"] .dn-preset`).last().click();
  await expect(page.locator(".sand-big")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.evaluate(() => { window.__saved = null; saveFile = async (name, blob) => { window.__saved = { name, size: blob.size }; }; });
  await page.locator(`.dnode[data-id="${id}"] .dn-preset`).nth(1).click();  // Esporta video
  await expect.poll(() => page.evaluate(() => window.__saved), { timeout: 120000 }).toMatchObject({ name: expect.stringMatching(/\.(mp4|webm)$/) });
  expect(await page.evaluate(() => window.__saved.size)).toBeGreaterThan(10000);
  await expect(page.locator("#vidProgress")).toBeHidden();
  await page.locator(`.dnode[data-id="${id}"] .dn-preset`).last().click();
  await expect(page.locator(".sand-big")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(".sand-big")).toHaveCount(0);
  await page.evaluate(() => togglePlay());
  const saved = await page.evaluate(id => { const x = state.desk.extra.find(e => e.id === id); x.set.shake = 0.8; return sanitize(JSON.parse(JSON.stringify(state))).desk.extra.find(e => e.id === id); }, id);
  expect(saved).toMatchObject({ kind: "sand", set: { shake: 0.8 } });
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

/* The iPad app: the page as the app shows it (a WKWebView with its message handlers). */
const asNativeApp = page => page.addInitScript(() => {
  const h = { postMessage() {} };
  window.webkit = { messageHandlers: { gripRect: h, save: h } };
});

test("Apple Pencil in the app: double tap swaps the tool, held squeeze opens the pie, triple tap adds a node", async ({ page }) => {
  await asNativeApp(page);
  const errors = await openApp(page);
  const P = (call, ...a) => page.evaluate(([c, a]) => window.__gp2mPencil[c](...a), [call, a]);
  expect(await page.evaluate(() => ui.tool)).toBe("brush");
  await P("swap", "eraser");
  expect(await page.evaluate(() => ui.tool)).toBe("eraser");
  await P("swap", "eraser");
  expect(await page.evaluate(() => ui.tool)).toBe("brush");
  await page.evaluate(() => setTool("lasso"));
  await P("swap", "previous");
  expect(await page.evaluate(() => ui.tool)).toBe("brush");
  await P("swap", "previous");
  expect(await page.evaluate(() => ui.tool)).toBe("lasso");
  // squeeze held: the pie under the Pencil; aiming west and letting go picks Disegna's slice
  await P("pie", 500, 400);
  await expect(page.locator(".tab-pie .pie-item").first()).toBeVisible();
  const c = await page.evaluate(() => tabPie.c);
  await P("aim", c[0] + 120, c[1]);
  await P("release");
  await expect(page.locator(".tab-pie")).toHaveCount(0);
  expect(await page.evaluate(() => ui.view)).toBe("midi");
  // nothing aimed: letting go closes it, nothing done (Ale, round 13)
  await P("pie", null, null);
  await expect(page.locator(".tab-pie .pie-item").first()).toBeVisible();
  await P("release");
  await expect(page.locator(".tab-pie .pie-item")).toHaveCount(0);
  expect(await page.evaluate(() => ui.view)).toBe("midi");
  // the squeeze cancelled by the system: the pie goes too
  await P("pie", null, null);
  await P("cancel");
  await expect(page.locator(".tab-pie .pie-item")).toHaveCount(0);
  await page.click("#crumbDesk");
  await expect.poll(() => page.evaluate(() => ui.view)).toBe("desk");
  // triple tap: Shift+A, the Add menu
  await P("add", 400, 300);
  await expect(page.locator(".ctx-menu, .context-menu").first()).toBeVisible();
  await page.keyboard.press("Escape");
  // the desk's tools: with Seleziona the double tap goes to Fascetta and back; with the pen, its eraser
  await P("swap", "eraser");
  expect(await page.evaluate(() => ui.deskTool)).toBe("tie");
  await P("swap", "eraser");
  expect(await page.evaluate(() => ui.deskTool)).toBe("select");
  await page.evaluate(() => setDeskTool("pen"));
  await P("swap", "eraser");
  expect(await page.evaluate(() => ui.deskTool)).toBe("inkErase");
  await P("playPause");
  await expect.poll(() => page.evaluate(() => !!ui.playing)).toBe(true);
  await P("playPause");
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("Three fingers on the timelines scale time sideways and the content up and down, as in Procreate Dreams", async ({ page, browserName }) => {
  test.skip(browserName !== "chromium", "touches are sent through Chrome's DevTools protocol");
  const errors = await openApp(page);
  const cdp = await page.context().newCDPSession(page);
  const touch = (type, pts) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints: pts.map(([x, y], id) => ({ x, y, id, radiusX: 5, radiusY: 5, force: 1 })) });
  const three = async (sel, dx, dy) => {
    const r = await page.locator(sel).boundingBox(), x = r.x + r.width / 2, y = r.y + r.height / 2;
    const at = k => [[x - 60 + dx * k, y + dy * k], [x + dx * k, y - 30 + dy * k], [x + 60 + dx * k, y + dy * k]];
    await touch("touchStart", at(0));
    for (let k = 1; k <= 10; k++) await touch("touchMove", at(k / 10));
    await touch("touchEnd", []);
    await page.waitForTimeout(120);
  };
  // Disegna
  await three("#board", 150, 0);
  let v = await page.evaluate(() => ({ ...view }));
  expect(v.zx).toBeGreaterThan(1.8);
  expect(v.zy).toBe(1);
  await three("#board", 0, -120);
  v = await page.evaluate(() => ({ ...view }));
  expect(v.zy).toBeGreaterThan(1.6);
  await three("#board", -150, 0);
  expect(await page.evaluate(() => view.zx)).toBeLessThan(v.zx);
  expect(await page.evaluate(() => ui.view)).toBe("draw");  // not Tab
  await expect(page.locator(".tab-pie")).toHaveCount(0);
  // Modifica MIDI
  await page.evaluate(() => editMidi(state.layers[0].id));
  await page.waitForTimeout(300);
  const r0 = await page.evaluate(() => ({ ...rollView() }));
  await three("#roll", 150, 0);
  expect(await page.evaluate(() => rollView().zx)).toBeGreaterThan(r0.zx * 1.8);
  // Beat
  await section(page, "beat");
  const cw0 = await page.evaluate(() => ui.beatCell || BEAT_CELL[1]);
  await three("#beatGridCard", 100, 0);
  expect(await page.evaluate(() => ui.beatCell)).toBeGreaterThan(cw0);
  await three("#beatGridCard", 0, -80);
  expect(await page.evaluate(() => ui.beatRow)).toBeGreaterThan(34);
  // Tracce: wider lanes that scroll, taller rows
  await section(page, "tracks");
  const w0 = await page.evaluate(() => trkGeo.w);
  await three("#trkLanes", 150, 0);
  expect(await page.evaluate(() => trkGeo.w)).toBeGreaterThan(w0 * 1.8);
  await three("#trkLanes", 0, -80);
  expect(await page.evaluate(() => TRK_ROW)).toBeGreaterThan(66);
  expect(await page.evaluate(() => document.querySelector(".trk-head").getBoundingClientRect().height)).toBeGreaterThan(66);
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});
