// SPDX-License-Identifier: GPL-3.0-or-later
// The page inside Doodle.exe (windows/): the app's side is played by a stand-in for window.__gp2mWin.
// The real one is tried on Windows by windows/tests/smoke.js.
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const calls = window.calls = { look: [], saved: [] };
    const folder = { postMessage: async m => (m.do === "where" ? { id: "app", kind: "app", path: ["Documenti", "Doodle Music"], ok: true } : m.do === "list" ? [] : m.do === "write" ? (m.last ? [1, 1] : true) : true) };
    window.answer = "prova.bin";
    window.__gp2mWin = {
      memory: 16, file: folder, folder,
      look: (c, dark) => calls.look.push([c, dark]),
      saved: async url => { calls.saved.push((await (await fetch(url)).arrayBuffer()).byteLength); return window.answer; },
    };
  });
});

test("the page knows it is in the Windows app", async ({ page }) => {
  const errors = await openApp(page, true);
  const r = await page.evaluate(async () => {
    await showFolderSet(); $("#popBoard").hidden = false; syncFolderSet();
    const shown = [...document.querySelectorAll("#folderSet [data-host]")].filter(e => !e.hidden).map(e => e.dataset.host);
    return { where: $("#folderWhere").textContent, shown: [...new Set(shown)], warn: $("#folderWarn").hidden, scale: memScale(), look: calls.look.length > 0 && /^#[0-9a-f]{6}$/.test(calls.look[0][0]), worker: !!(await navigator.serviceWorker.getRegistration()), squeeze: $("#squeezeItem").hidden };
  });
  expect(r).toEqual({ where: "Documenti › Doodle Music", shown: ["win"], warn: true, scale: 8, look: true, worker: false, squeeze: true });
  expect(errors).toEqual([]);
});

test("exports go to Save as, and a cancelled one says so", async ({ page }) => {
  await openApp(page, true);
  const r = await page.evaluate(async () => {
    const first = await saveFile("prova.bin", new Uint8Array(5000));
    window.answer = null;
    return [first, await saveFile("prova.bin", new Uint8Array(10)), calls.saved];
  });
  expect(r).toEqual([true, false, [5000, 10]]);
});

test("the keyboard lights show the keys that do something now", async ({ page }) => {
  await page.addInitScript(() => { window.frames_ = []; window.__gp2mWin.lights = { ask: async () => true, show: f => frames_.push(f) }; });
  const errors = await openApp(page, true);
  const lit = () => page.evaluate(() => Object.fromEntries([...lightKeys()]));
  // the piano on the keys of the computer
  await page.evaluate(() => { showView("midi", true); ui.pcKeys = false; setPcKeys(true); });
  let k = await lit();
  expect(k.KeyA).toBe(await page.evaluate(() => ledColor(colorOf(ui.inst))));
  expect(k.KeyW).not.toBe(k.KeyA);          // a black key: lower
  expect(k.KeyR).toMatch(/^[1-9a-f][0-9a-f]0000$/);
  expect(k.Digit4).toBe("00c8ff");          // the octave it starts from
  expect(k.Digit5).not.toBe(k.Digit4);
  expect(k.Digit5).toMatch(/^00/);
  await page.keyboard.down("a");
  expect((await lit()).KeyA).toBe("ffffff");
  await page.keyboard.up("a");
  await page.keyboard.press("5");
  expect((await lit()).Digit5).toBe("00c8ff");
  // à + ù go on with the piano, after ò
  for (const [code, d] of [["Semicolon", 16], ["Quote", 17], ["BracketRight", 18], ["Backslash", 19]]) {
    await page.keyboard.down(code);
    expect(await page.evaluate(() => [...heldNotes.values()].map(n => n.midi - ui.kbBase))).toEqual([d]);
    expect((await lit())[code]).toBe("ffffff");
    await page.keyboard.up(code);
  }
  expect(await page.evaluate(() => heldNotes.size)).toBe(0);
  // Beat: the numeric keypad is the pads, in their colours; the numbers in the row are still the sections
  for (const mode of ["grid", "pads"]) {
    const hits = await page.evaluate(mode => {
      showView("beat", true); ui.beatMode = mode; ensureBeat(); const was = hitPad, out = []; hitPad = id => out.push(id);
      for (const [code, key] of [["Numpad1", "1"], ["Numpad7", "Home"], ["Numpad8", "ArrowUp"], ["Numpad9", "9"]]) document.body.dispatchEvent(new KeyboardEvent("keydown", { code, key, bubbles: true, cancelable: true }));
      hitPad = was; return { out, want: [0, 6, 7].map(i => beatIds()[i]), view: ui.view };
    }, mode);
    expect(hits.out).toEqual(hits.want); expect(hits.view).toBe("beat");
  }
  k = await lit();
  expect(k.Numpad1).toBe(await page.evaluate(() => ledColor(colorOf(beatIds()[0]))));
  expect([k.Numpad9, k.KeyA]).toEqual([undefined, undefined]);
  // without it the letters are shortcuts, each section its own
  await page.evaluate(() => { setPcKeys(false); showView("draw", true); setTool("eraser"); });
  k = await lit();
  expect([k.KeyE, k.KeyB, k.Digit1, k.Digit2, k.KeyW]).toEqual(["ff6000", "4d1d00", "0040ff", "00134d", undefined]);
  await page.keyboard.down("Control");
  expect(Object.keys(await lit()).sort()).toEqual(["Comma", "ControlLeft", "ControlRight", "KeyZ"]);
  await page.keyboard.up("Control");
  // what is written in a field is not a shortcut
  expect(await page.evaluate(() => { const i = document.createElement("input"); document.body.append(i); i.focus(); const n = lightKeys().size; i.remove(); return n; })).toBe(0);
  // sent to the app, and off from Preferenze
  await expect.poll(() => page.evaluate(() => frames_.at(-1) || "")).toMatch(/^\*:0c0c0c .*KeyE:ff6000/);
  expect(await page.evaluate(() => { const s = $("#swKbLights"), shown = !$("#kbLights").hidden; s.checked = false; s.onchange({ target: s }); return [shown, frames_.at(-1), $("#kbLightsRest").hidden]; })).toEqual([true, "", false]);  // (the other keys still matter to a Tastiera node)
  expect(errors).toEqual([]);
});

test("a Tastiera node plays the lights in every section, REC keeps the time, Maiusc+Spazio holds the sustain", async ({ page }) => {
  await page.addInitScript(() => { window.frames_ = []; window.__gp2mWin.lights = { ask: async () => true, show: f => frames_.push(f) }; });
  const errors = await openApp(page, true);
  await page.evaluate(() => { showView("desk", true); deskAdd("keys", [300, 400]); if (document.activeElement) document.activeElement.blur(); play(); });
  await page.waitForFunction(() => ui.playing && player && live.currentTime > player.t0 + 0.2);
  for (const fx of ["pulse", "bars", "wave", "notes", "spark"]) {
    await page.evaluate(fx => { kbdNode().set.fx = fx; }, fx);
    await expect.poll(() => page.evaluate(() => Math.max(...[...genState(kbdNode().id).lit.values()].flat())), { message: fx }).toBeGreaterThan(0.3);
  }
  await page.evaluate(() => { showView("export", true); frames_.length = 0; });
  await expect.poll(() => page.evaluate(() => new Set(frames_).size)).toBeGreaterThan(5);  // away from the desk too
  await page.evaluate(() => { deskPos(kbdNode().id).m = true; stop(); });
  expect(await page.evaluate(() => kbdNode())).toBeUndefined();
  // armed: on for half of each beat; recording: brightest on the beat
  const rec = await page.evaluate(() => {
    const real = performance.now.bind(performance), at = b => { performance.now = () => b * spb() * 1000; const v = recLight(); performance.now = real; return +v.toFixed(2); };
    ui.armed = true; const a = [at(8.1), at(8.6), at(9.1)]; ui.recording = true; const r = [at(8.01), at(8.9)]; ui.armed = ui.recording = false; return [a, r[0] > 0.9, r[1] < 0.5];
  });
  expect(rec).toEqual([[1, 0.12, 1], true, true]);
  await page.evaluate(() => { showView("tracks", true); setPcKeys(true); });
  await page.keyboard.press("Shift+Space");
  await page.keyboard.press("a");
  expect(await page.evaluate(() => [ui.sustainLatch, heldNotes.size, ui.playing])).toEqual([true, 1, false]);
  await page.keyboard.press("Shift+Space");
  expect(await page.evaluate(() => [ui.sustainLatch, heldNotes.size, ui.playing])).toEqual([false, 0, false]);
  // Esporta: the wave stays in its card when the window gets smaller
  await page.evaluate(() => showView("export", true));
  await page.setViewportSize({ width: 800, height: 700 });
  await expect.poll(() => page.evaluate(() => $("#wave").getBoundingClientRect().right < $(".ex-summary").getBoundingClientRect().right && $("#wave").getBoundingClientRect().width > 300)).toBe(true);
  expect(errors).toEqual([]);
});
