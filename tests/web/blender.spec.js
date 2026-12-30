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

test("sections of Blender start over at their place, each with its own grid and key changes", async ({ page }) => {
  const errors = await openApp(page);
  // a loop of 3.3 beats twice, the second one cut at 5, then another section
  const at = [0, 3.3, 5], over = { bars: 2, sections: { len: 3.3, at, end: 8.3 }, keysOn: true, keys: [{ bar: 1.5, scale: "MAJOR", root: 0 }],
    strokes: at.flatMap((a, i) => [[0.27, 0.9, 61.5], [2.02, 2.6, 61.5]].filter(q => i !== 1 || q[0] < 1.7).map(([x0, x1, m], k) => ({ id: "s" + i + k, layer: "a", inst: "SY_FLUTE", op: 1, pts: [[a + x0, m, 0.5, 0], [a + x1, m, 0.5, 300]] }))) };
  await load(page, song(over));
  const notes = () => page.evaluate(() => allNotes(false).map(n => [+(n.start / spb()).toFixed(3), n.midi]));
  expect(await notes()).toEqual([[0.25, 61], [2, 60], [3.55, 61], [5.25, 61], [7, 60]]);
  // off: one straight drawing, on the grid of the whole piece
  await page.evaluate(() => { state.sections = { ...state.sections, off: true }; });
  expect((await notes()).map(n => n[0])).toEqual([0.25, 2, 3.5, 5.25, 7]);
  // the sound: silent after a cut, and the effects start over
  const loud = await page.evaluate(async () => {
    const { off, ...S } = state.sections; state.sections = S;
    state.strokes = [{ id: "x", layer: "a", inst: "SY_FLUTE", op: 1, pts: [[3.4, 60.5, 0.5, 0], [6.5, 60.5, 0.5, 900]] }];
    const out = [];
    for (const fx of [undefined, { use_gate: true, gate_depth: 1, gate_beats: 1 }]) {
      state.layers[0].fx = fx;
      const { dry } = sumParts(await collectParts(true)), d = dry.getChannelData(0), k = spb() * SR;
      const rms = (a, b) => Math.sqrt(d.slice(a * k, b * k).reduce((s, x) => s + x * x, 0) / ((b - a) * k));
      out.push([rms(3.5, 3.75), rms(3.85, 4.25), rms(5.1, 7)]);
    }
    return out;
  });
  expect(loud[0][0]).toBeGreaterThan(0.01); expect(loud[0][1]).toBeGreaterThan(0.01); expect(loud[0][2]).toBeLessThan(1e-4);
  expect(loud[1][0]).toBeGreaterThan(0.01); expect(loud[1][1]).toBeLessThan(0.003);
  // an undo gives them back, a new composition has none
  expect(await page.evaluate(() => { rememberSong("sections"); state.sections = undefined; undo(); return [state.sections.at.length, !!blankState().sections]; })).toEqual([3, false]);
  expect(errors).toEqual([]);
});

test("effects keyframed in Blender move here, until their slider does", async ({ page }) => {
  const errors = await openApp(page);
  const curve = (v, p) => ({ v, p });
  await load(page, song({ layers: [{ id: "a", name: "Uno", mode: "QUANTIZED", volume: 1, reverb: 0.5, fx: { use_echo: true, delay_mix: 0.8, delay_beats: 1, delay_feedback: 0 }, filter: { type: "LOWPASS", cutoff: 0.2, res: 0, mix: 1 },
    fxAuto: { delay_mix: curve(0.8, [[0, 0], [0.5, 0], [0.5001, 0.8], [1, 0.8]]), filter_cutoff: curve(0.2, [[0, 0.2], [1, 1]]), reverb_mix: curve(0.5, [[0, 0], [1, 1]]), nope: curve(1, [[0, 1]]), lofi: "no" } }] }));
  const r = await page.evaluate(async () => {
    const l = state.layers[0], n = SR * 2, one = () => { const b = new AudioBuffer({ length: n, numberOfChannels: 2, sampleRate: SR }); for (const c of [0, 1]) { const d = b.getChannelData(c), k = spb() * SR; for (const at of [0.25, 2.25]) d[Math.round(at * k)] = 1; } return b; };
    const at = (b, beat) => { const i = Math.round(beat * spb() * SR); return Math.max(...b.getChannelData(0).slice(i - 3, i + 4).map(Math.abs)) > 0.1; };
    const keys = Object.keys(l.fxAuto), moved = await fxBuffer(one(), l), names = fxCurveNames(l), send = [0, 0.5, 1].map(sendAlong({ id: "a", send: 0.5 }));
    l.fx.delay_mix = 0.5;
    const still = await fxBuffer(one(), l);
    return { keys, moved: [at(moved, 1.25), at(moved, 3.25)], still: [at(still, 1.25), at(still, 3.25)], names, after: fxCurveNames(l), send, base: ambienceSend() };
  });
  expect(r.keys.sort()).toEqual(["delay_mix", "filter_cutoff", "reverb_mix"]);
  expect(r.moved).toEqual([false, true]);  // the echo only where the curve is up
  expect(r.still).toEqual([true, true]);
  expect(r.names).toHaveLength(3); expect(r.after).toHaveLength(2);
  expect(r.send.map(v => +(v - r.base).toFixed(3))).toEqual([0, 0.5, 1]);
  expect(errors).toEqual([]);
});

test("Come in Blender: the synths of the add-on, only where asked", async ({ page }) => {
  const errors = await openApp(page);
  const out = await page.evaluate(async () => {
    const level = async inst => {
      const ctx = new OfflineAudioContext(2, SR * 2, SR);
      if (isDrum(inst)) scheduleDrum(ctx, ctx.destination, inst, 0.1, 0.8, null, 0);
      else scheduleVoice(ctx, ctx.destination, { inst, start: 0.1, dur: 1, midi: 57, amp: Float32Array.of(0.7, 0.7), bright: 0.8 }, 0);
      const d = (await ctx.startRendering()).getChannelData(0);
      return d.every(Number.isFinite) ? Math.sqrt(d.reduce((s, x) => s + x * x, 0) / d.length) : NaN;
    };
    const ids = ["EPIANO", "SAW", "SQUARE", "BELL", "GUITAR", "PAD", "BASS", "ORGAN", "CHOIR", "BRASS", "GHIRONDA", "CORNAMUSA", "BOMBARDA", "KICK", "SNARE", "HAT", "COWBELL"], r = {};
    for (const id of ids) { state.synth = undefined; const app = await level(id); state.synth = "blender"; r[id] = [app, await level(id)]; }
    return { r, kept: [sanitize({ ...state, synth: "blender" }).synth, sanitize({ ...state, synth: "x" }).synth] };
  });
  for (const [id, [a, b]] of Object.entries(out.r)) { expect(a, id).toBeGreaterThan(0.0005); expect(b, id).toBeGreaterThan(0.0005); }
  expect(Math.abs(out.r.SAW[0] / out.r.SAW[1] - 1)).toBeGreaterThan(0.02);
  expect(out.kept).toEqual(["blender", undefined]);
  expect(errors).toEqual([]);
});
