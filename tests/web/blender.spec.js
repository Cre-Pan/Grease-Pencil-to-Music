// SPDX-License-Identifier: GPL-3.0-or-later
// What a .doodle made in Blender needs to sound the same here: swing, grid strength, Ambiente,
// the add-on's own synths and Ambienti, looped sounds, and its own settings given back untouched.
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

const song = (over = {}, inst = "SY_FLUTE") => ({ name: "Da Blender", bpm: 97.123, bars: 1, grid: 0.25, low: 48, octaves: 3, scale: "CHROMATIC", root: 0,
  blender: { master_volume: 0.8 }, desk: { nodes: {} },
  layers: [{ id: "a", name: "Uno", mode: "QUANTIZED", volume: 1, reverb: 0, blender: { glide: 0.3 } }],
  strokes: [[0.27, 0.9], [1.02, 1.6]].map(([x0, x1], i) => ({ id: "s" + i, layer: "a", inst, op: 1, blender: { m: 0 }, pts: [[x0, 60.5, 0.5, 0], [x1, 60.5, 0.5, 300]] })), ...over });
const load = (page, s) => page.evaluate(s => { const q = sanitize(s); state = q; samplesVersion++; deskGraph(); return JSON.parse(JSON.stringify(q)); }, s);

test("swing and grid strength move the notes as the add-on does", async ({ page }) => {
  const errors = await openApp(page);
  const starts = () => page.evaluate(() => allNotes(false).map(n => +(n.start / spb()).toFixed(3)));
  await load(page, song());
  expect(await starts()).toEqual([0.25, 1]);
  await load(page, song({ swing: 0.4 }));
  expect(await starts()).toEqual([0.35, 1]);  // the odd sixteenth is late by 0.4 of a step
  await load(page, song({ swing: 0.4, quant: 0.5 }));
  expect(await starts()).toEqual([0.31, 1.01]);
  await load(page, song({ quant: 0 }));
  expect(await starts()).toEqual([0.27, 1.02]);
  expect(errors).toEqual([]);
});

test("a project keeps Blender's own settings, and odd values are put right", async ({ page }) => {
  await openApp(page);
  const q = await load(page, song({ swing: 9, quant: "x", ambience: -1, samples: [{ id: "SMP:1", name: "a", root: 0, loop: [0.1, 0.2] }, { id: "SMP:2", name: "b", loop: "no" }] }));
  expect([q.bpm, q.swing, q.quant, q.ambience]).toEqual([97.123, 0.5, 1, 0]);
  expect(q.blender).toEqual({ master_volume: 0.8 });
  expect(q.layers[0].blender).toEqual({ glide: 0.3 });
  expect(q.strokes[0].blender).toEqual({ m: 0 });
  expect(q.samples[0].root).toBe(0);
  expect(q.samples[0].loop).toEqual([0.1, 0.2]);
  expect(q.samples[1].loop).toBeUndefined();
  // an undo gives swing and Ambiente back; a new composition starts without them
  const undone = await page.evaluate(() => { state.swing = 0.2; rememberSong("t"); state.swing = 0.4; undo(); return [state.swing, blankState().swing, blankState().blender]; });
  expect(undone).toEqual([0.2, 0, undefined]);
});

test("the add-on's synths and Ambienti play, as long as their stroke", async ({ page }) => {
  const errors = await openApp(page);
  const out = await page.evaluate(async () => {
    const ids = ["SY_FLUTE", "SY_OCARINA", "SY_STRINGS", "SY_MARIMBA", "DRUM", ...INSTRUMENTS.filter(i => i.kind === "ambient").map(i => i.id)], out = {};
    for (const inst of ids) {
      const ctx = new OfflineAudioContext(1, SR * 3, SR);
      scheduleVoice(ctx, ctx.destination, { inst, start: 0, dur: 1.5, midi: 60, amp: Float32Array.of(0.7, 0.7), bright: 0.8 }, 0);
      const d = (await ctx.startRendering()).getChannelData(0), rms = (a, b) => Math.sqrt(d.slice(a * SR, b * SR).reduce((s, x) => s + x * x, 0) / ((b - a) * SR));
      out[inst] = [rms(0, 1.5), rms(2.2, 3), d.every(Number.isFinite)];
    }
    return out;
  });
  expect(Object.keys(out)).toHaveLength(14);
  for (const [inst, [on, after, ok]] of Object.entries(out)) {
    expect(ok, inst).toBe(true);
    expect(on, inst).toBeGreaterThan(0.01);
    expect(after, inst).toBeLessThan(0.002);
  }
  expect(errors).toEqual([]);
});

test("the row makes the Percussioni, a loop holds a sound, Ambiente adds the room", async ({ page }) => {
  const errors = await openApp(page);
  const r = await page.evaluate(async () => {
    const play = async v => { const ctx = new OfflineAudioContext(1, SR * 2, SR); scheduleVoice(ctx, ctx.destination, { start: 0, dur: 1.5, midi: 60, amp: Float32Array.of(0.7, 0.7), bright: 1, ...v }, 0); return (await ctx.startRendering()).getChannelData(0); };
    const crossings = d => { let n = 0; for (let i = 1; i < d.length / 8; i++) if (d[i] * d[i - 1] < 0) n++; return n; };
    const low = crossings(await play({ inst: "DRUM", midi: 40 })), high = crossings(await play({ inst: "DRUM", midi: 84 }));
    const data = Float32Array.from({ length: SR / 10 }, (_, i) => Math.sin(i / 20));
    sampleBuffers.set("SMP:l", bufferFrom(data));
    const tail = async loop => { registerSample({ id: "SMP:l", name: "l", color: "red", root: 60, loop }); const d = await play({ inst: "SMP:l" }); return Math.max(...d.slice(SR, SR + 2000).map(Math.abs)); };
    const once = await tail(undefined), held = await tail([0, 0]);
    const part = { id: "a", buf: bufferFrom(data), vol: 1, pan: 0, send: 0 }, top = b => b.getChannelData(0).reduce((m, x) => Math.max(m, Math.abs(x)), 0);
    state.ambience = 0; const dry = top(sumParts([part]).send);
    state.ambience = 0.8; const wet = top(sumParts([part]).send);
    return { low, high, once, held, dry, wet };
  });
  expect(r.high).toBeGreaterThan(r.low * 4);
  expect(r.once).toBeLessThan(0.001); expect(r.held).toBeGreaterThan(0.1);
  expect(r.dry).toBe(0); expect(r.wet).toBeGreaterThan(0.2);
  expect(errors).toEqual([]);
});

test("Swing, Forza griglia and Ambiente are in the settings", async ({ page }) => {
  const errors = await openApp(page);
  await page.evaluate(() => { for (const [id, v] of [["inGridSwing", 0.3], ["inQuant", 0.5], ["inAmbience", 0.4]]) { const el = document.getElementById(id); el.value = v; el.dispatchEvent(new Event("input")); } });
  expect(await page.evaluate(() => [state.swing, state.quant, state.ambience, $("#valGridSwing").textContent, $("#valQuant").textContent, $("#valAmbience").textContent])).toEqual([0.3, 0.5, 0.4, "30%", "50%", "40%"]);
  expect(errors).toEqual([]);
});
