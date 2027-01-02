// SPDX-License-Identifier: GPL-3.0-or-later
// The delay between a key and its sound, and where a recorded note is written.
const { test, expect } = require("@playwright/test");
const { openApp } = require("./helpers");

test("a key's sound leaves at once; the loop's chain is as late as hearLag says", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(async () => {
    const R = 48000;
    const late = async wire => {
      const x = new OfflineAudioContext(2, R, R), s = x.createBufferSource(), b = x.createBuffer(1, R, R);
      b.getChannelData(0)[4800] = 0.5; s.buffer = b; wire(x, s); s.start(0);
      const d = (await x.startRendering()).getChannelData(0); let k = 0;
      for (let i = 0; i < d.length; i++) if (Math.abs(d[i]) > Math.abs(d[k])) k = i;
      return (k - 4800) / R;
    };
    return {
      key: await late((x, s) => quickLimit(x, s, x.destination)),
      loop: await late((x, s) => { const l = x.createDynamicsCompressor(); l.connect(x.destination); s.connect(masterChain(x, l).bus); }),
      said: chainLag(R),
    };
  });
  expect(got.key).toBe(0);
  expect(Math.abs(got.loop - got.said)).toBeLessThan(0.0005);
  expect(errors).toEqual([]);
});

test("one key keeps its level, ten together never clip hard", async ({ page }) => {
  await openApp(page, true);
  const [one, ten] = await page.evaluate(() => Promise.all([[1, 0.4], [10, 0.7]].map(async ([n, a]) => {
    const R = 48000, x = new OfflineAudioContext(2, R, R), h = x.createGain(), c = x.createWaveShaper();
    h.gain.value = 0.5; c.curve = LAST_CLIP; h.connect(c); c.connect(x.destination);
    const g = x.createGain(); quickLimit(x, g, h);
    for (let k = 0; k < n; k++) { const o = x.createOscillator(), v = x.createGain(); o.frequency.value = 220 * 2 ** (k * 3 / 12); v.gain.value = a; o.connect(v); v.connect(g); o.start(0); }
    const d = (await x.startRendering()).getChannelData(0); let top = 0, hard = 0;
    for (let i = R / 2; i < R; i++) { const v = Math.abs(d[i]); top = Math.max(top, v); if (v > 0.99) hard++; }
    return { top, hard: hard / (R / 2) };
  })));
  expect(one.top).toBeCloseTo(0.4, 1);
  expect(ten.top).toBeLessThanOrEqual(1);
  expect(ten.hard).toBeLessThan(0.02);
});

test("the loop changed note by note is the same as summed from scratch, and does not slip", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(async () => {
    await play();
    const t0 = player.t0, out = [];
    const off = () => { const f = sumParts(loop.parts); let m = 0; for (const [a, b] of [[f.dry, loop.buffer], [f.send, loop.send]]) for (const c of [0, 1]) { const u = a.getChannelData(c), v = b.getChannelData(c); for (let i = 0; i < u.length; i++) m = Math.max(m, Math.abs(u[i] - v[i])); } return m; };
    const again = async () => { changed({ ink: true }); await ensureLoop(); const s = (player.t0 - t0) / player.len; out.push([off(), loopSum.rounds, Math.abs(s - Math.round(s)) * player.len]); };
    const l = state.layers[0];
    for (let i = 0; i < 3; i++) { state.strokes.push(makeStroke(l.id, layerInst(l), [[i, 60 + i], [i + 0.5, 60 + i]], 0.5, 0.8, state.bpm)); await again(); }
    state.strokes.pop(); await again();
    l.volume = 0.4; await again();
    state.bars *= 2; changed(); await ensureLoop(); out.push([off(), 0, 0]);
    stop();
    return out;
  });
  for (const [diff, , slip] of got) { expect(diff).toBeLessThan(1e-5); expect(slip).toBeLessThan(0.001); }
  expect(got[2][1]).toBeGreaterThan(0);  // only what changed was summed
  expect(errors).toEqual([]);
});

test("a note played in time with what is heard is written there, whatever the output's delay", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(async () => {
    await play();
    Object.defineProperty(live, "outputLatency", { get: () => 0.25 }); lagRead = -1e9;  // Bluetooth headphones
    ui.recording = true;
    await new Promise(r => setTimeout(r, 900));
    const n0 = state.strokes.length, want = ((live.currentTime - player.t0 - 0.25 - chainLag(live.sampleRate)) / player.len) * loopBeats();
    noteOn("t", 64, 0.8); await new Promise(r => setTimeout(r, 200)); noteOff("t");
    ui.recording = false; const st = state.strokes[n0]; stop();
    return { want, beat: st.pts[0][0], spb: spb() };
  });
  expect(Math.abs(got.beat - got.want) * got.spb).toBeLessThan(0.03);
  expect(errors).toEqual([]);
});

test.describe("Windows", () => {
  test.use({ userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36" });
  test("the smallest blocks are asked for; if the sound breaks up, back to the usual ones for good", async ({ page }) => {
    await page.addInitScript(() => {
      window.hints = []; const A = window.AudioContext;
      window.AudioContext = class extends A { constructor(o) { super(o); window.hints.push(o && o.latencyHint); Object.defineProperty(this, "playbackStats", { value: { get underrunEvents() { return window.breaking ? Math.round(performance.now() / 10) : 0; } } }); } };
    });
    const errors = await openApp(page, true);
    await page.evaluate(() => play());
    expect(await page.evaluate(() => [hints[0], lagSafe])).toEqual([0, false]);
    await page.evaluate(() => { window.breaking = true; });
    await page.waitForFunction(() => lagSafe && ui.playing && player, null, { timeout: 15000 });
    expect(await page.evaluate(() => [hints[hints.length - 1], localStorage.getItem("gp2m-lag")])).toEqual(["interactive", "safe"]);
    expect(errors).toEqual([]);
  });
});
