// Batterie and rhythms by genre in the Beat, and the recordings of a hit (takes, strong and soft).
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

test("Batteria changes the kit under the same rhythm", async ({ page }) => {
  const errors = await openApp(page, true);
  await page.evaluate(() => { const b = ensureBeat(); applyPreset(b, "ROCK"); b.order.push("BONGO"); b.tracks.BONGO = { mute: false, p: [1, 0, 0, 2] }; b.tracks.RK_KICK.vol = 0.5; showView("beat"); });
  const before = await page.evaluate(() => beatHits().map(h => [PART_OF[h.id] || h.id, h.t, h.vel]));
  await page.click("#btnBeatMods");
  await expect(page.locator("#inKit")).toHaveValue("ROCK");
  await page.selectOption("#inKit", "E909");
  await expect(page.locator("#inKit")).toHaveValue("E909");
  const got = await page.evaluate(() => ({ order: beatIds(), hits: beatHits().map(h => [PART_OF[h.id] || h.id, h.t, h.vel]) }));
  expect(got.order).toEqual(["E9_KICK", "E9_SNARE", "E9_HAT", "E9_CRASH", "E9_TOM_HI", "E9_TOM_LO", "BONGO"]);
  expect(got.hits).toEqual(before);
  await page.evaluate(() => undo());
  expect(await page.evaluate(() => beatIds()[0])).toBe("RK_KICK");
  expect(await invariants(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("every rhythm brings its kit, and the first templates still work after it", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(() => {
    const b = ensureBeat(), bad = [];
    for (const g of GROOVES) {
      applyPreset(b, g.id);
      const parts = Object.keys(g.rows).map(p => KIT[g.kit].parts[p]);
      if (beatIds(b).join() !== parts.join() || parts.some(id => !id || !isDrum(id) || !SAMPLE_ZONES[id] && INST[id].smp)) bad.push(g.id);
      if (beatLen(b) !== 64 || !beatHits(true, b).length) bad.push(g.id + " length");
      const again = sanitize(JSON.parse(JSON.stringify(state))).beats[0];
      if (JSON.stringify(again.tracks[parts[0]].p) !== JSON.stringify(b.tracks[parts[0]].p) || again.order.join() !== b.order.join()) bad.push(g.id + " file");
    }
    applyPreset(b, "HIPHOP");
    return { bad, order: beatIds(b).join(), all: BEAT_TRACKS.join(), kick: b.tracks.KICK.p.slice(0, 16).join("") };
  });
  expect(got.bad).toEqual([]);
  expect(got.order).toBe(got.all);
  expect(got.kick).toBe("2000001000200100");
  expect(errors).toEqual([]);
});

test("a hit takes turns between its recordings, the same in every render", async ({ page }) => {
  const errors = await openApp(page, true);
  const got = await page.evaluate(async () => {
    const four = new Map([0, 1, 2, 3].map(k => [k, k])), two = new Map([[0, 0], [1, 1]]), at = [0, 1, 2, 3, 4, 5, 6, 7].map(k => k / 16);
    await wantZone("RK_SNARE");
    const r = async (soft, t) => { const b = await renderParts([], [{ id: "RK_SNARE", t, vel: 1, soft, tune: 0 }]); return b.getChannelData(0).slice(Math.round(t * SR), Math.round(t * SR) + 4000); };
    const diff = (a, b) => a.reduce((m, v, i) => Math.max(m, Math.abs(v - b[i])), 0);
    const a = await r(false, 0);
    return { hard: at.map(t => hitZone(four, t, false)), soft: at.map(t => hitZone(four, t, true)), two: hitZone(two, 1 / 16, true), one: hitZone(new Map([[0, 0]]), 3, true),
      same: diff(a, await r(false, 0)), soften: diff(a, await r(true, 0)) };
  });
  expect(got.hard).toEqual([0, 1, 1, 0, 1, 0, 0, 1]);  // as synth.pick_hit in the add-on
  expect(got.soft).toEqual([2, 3, 3, 2, 3, 2, 2, 3]);
  expect([got.two, got.one]).toEqual([1, 0]);
  expect(got.same).toBeLessThan(1e-6);
  expect(got.soften).toBeGreaterThan(0.05);
  expect(errors).toEqual([]);
});
