// SPDX-License-Identifier: GPL-3.0-or-later
// Keys held for a long time, and previews that take each other's place.
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

/* The level of a held key, every half second, in decibels. */
const levels = (page, id, midi, seconds) => page.evaluate(async ([id, midi, seconds]) => {
  if (INST[id].smp) { const p = wantZone(id); if (p) await p; }
  const x = new OfflineAudioContext(2, seconds * SR, SR), nodes = [], held = { track: nodes };
  scheduleVoice(x, x.destination, { inst: id, start: 0, dur: HELD, held, midi, amp: Float32Array.of(0.7, 0.7), bright: 0.8 }, 0, nodes);
  const d = (await x.startRendering()).getChannelData(0), out = [], n = SR / 2;
  held.over = true;
  for (let i = 0; i + n <= d.length; i += n) { let e = 0; for (let k = i; k < i + n; k++) e += d[k] * d[k]; out.push(10 * Math.log10(e / n + 1e-12)); }
  return out;
}, [id, midi, seconds]);

for (const [id, midi] of [["STRINGS_TREM", 67], ["VIOLIN_TREM", 76], ["VIOLIN", 69], ["CONTRABASS", 36], ["TROMBONE", 34], ["FLUTE", 72], ["EPIANO", 60], ["PAD", 60], ["AMB_SEA", 60]]) {
  test(`${id}: a key held sounds for as long as it is down`, async ({ page }) => {
    await openApp(page, true);
    const l = await levels(page, id, midi, 40), body = l.slice(4, 20).reduce((a, b) => a + b) / 16, late = l.slice(40);
    expect(body).toBeGreaterThan(-60);
    const room = id === "AMB_SEA" ? 25 : 6;  // waves come and go
    expect(Math.min(...late)).toBeGreaterThan(body - room);
    expect(Math.max(...late)).toBeLessThan(body + room);
  });
}

test("the key let go stops, and a struck sound still dies away", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(async () => {
    await wantZone("STRINGS_TREM"); audio();
    const a = live.createAnalyser(); liveOut.connect(a);
    const top = () => { const d = new Float32Array(a.fftSize); a.getFloatTimeDomainData(d); return Math.max(...d.map(Math.abs)); };
    const wait = ms => new Promise(ok => setTimeout(ok, ms));
    ui.inst = "STRINGS_TREM"; noteOn("t", 67, 0.8); await wait(900); const on = top();
    noteOff("t"); await wait(1500); return { on, off: top(), held: heldNotes.size };
  });
  expect(got.on).toBeGreaterThan(0.005); expect(got.off).toBeLessThan(got.on / 50); expect(got.held).toBe(0);
  const l = await levels(page, "MARIMBA", 60, 12);
  expect(l[22]).toBeLessThan(l[0] - 40);
  expect(errors).toEqual([]);
});

test("Ripeti nota goes on while the key is down, and stops with it", async ({ page }) => {
  await openApp(page, true);
  const got = await page.evaluate(async () => {
    await wantZone("GUITAR_AC"); audio();
    state.layers.find(l => l.id === (ui.editLayer || state.active)).repeat = { on: true, every: 0.125, fade: 0 };
    let n = 0; const make = live.createBufferSource.bind(live); live.createBufferSource = () => { n++; return make(); };
    const h = liveNote("GUITAR_AC", 60, 0.8), first = n, wait = ms => new Promise(ok => setTimeout(ok, ms));
    await wait(1600); const later = n; h.stop(); await wait(700); const stopped = n; await wait(800);
    return { first, later, stopped, end: n };
  });
  expect(got.first).toBeGreaterThan(10); expect(got.later).toBeGreaterThan(got.first);
  expect(got.end).toBe(got.stopped);
});

test("a preview takes the place of the one before; drawn notes leave it alone", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(async () => {
    await Promise.all(["GONG", "AC_RIDE"].map(wantZone));
    const wait = ms => new Promise(ok => setTimeout(ok, ms)), ids = ["GONG", "AC_RIDE"];
    const box = document.createElement("div"); document.body.append(box);
    const [a, b] = ids.map(id => { const e = document.createElement("button"); hoverHear(e, () => previewPick(id, 60, 0.7, 1), 60); box.append(e); return e; });
    const over = (e, x) => e.dispatchEvent(new PointerEvent("pointerenter", { pointerType: "mouse", clientX: x, clientY: 10 }));
    over(a, 10); await wait(150); const first = previewBus; await wait(200); const loud = first.gain.value;
    a.dispatchEvent(new PointerEvent("pointerleave")); previewNote("PAD", 60, 0.5, 1); const kept = previewBus === first;
    over(b, 30); await wait(40); const between = previewBus; await wait(160);
    const second = previewBus, quiet = first.gain.value;
    b.dispatchEvent(new PointerEvent("pointerdown", { clientX: 30, clientY: 10 })); previewPick("GONG", 60, 0.7, 1); const tapped = previewBus;
    over(a, 31); await wait(120); const still = previewBus === tapped;  // the list rebuilt under a still pointer
    box.remove();
    return { loud, kept, between: between === null, other: !!second && second !== first, quiet, still };
  });
  expect(got).toMatchObject({ loud: 1, kept: true, between: true, other: true, still: true });
  expect(got.quiet).toBeLessThan(0.05);
  expect(errors).toEqual([]);
});
