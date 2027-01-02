// SPDX-License-Identifier: GPL-3.0-or-later
// Blender dal vivo on a computer: Blender's side (live.py) is played by a stand-in socket.
// The real one is tried by tests/test_blender.py and, on Windows, by windows/tests/smoke.js.
const { test, expect } = require("@playwright/test");
const { openApp, invariants } = require("./helpers");

const DESKTOP = { userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36", locale: "it-IT", hasTouch: false, isMobile: false };

/* A Blender that listens on the first port: what it hears is in `heard`, `say` answers. */
async function blender(page, comps = []) {
  const b = { heard: [], say: m => b.ws.send(JSON.stringify(m)), states: () => b.heard.filter(m => m.t === "state") };
  await page.routeWebSocket(/127\.0\.0\.1:4782\d/, ws => {
    if (!ws.url().includes(":47821")) { ws.close(); return; }
    b.ws = ws;
    ws.onMessage(text => { const m = JSON.parse(text); b.heard.push(m); if (m.t === "state") b.say(m.link || b.linked ? { t: "ok", id: m.id, rev: m.rev } : { t: "absent", id: m.id }); if (m.link || m.adopt) b.linked = true; });
    b.say({ t: "hello", v: 1, file: "prova.blend" }); b.say({ t: "comps", comps });
  });
  return b;
}
const turnOn = async page => { await page.evaluate(() => $("#actLive").click()); await page.locator("#swLive").click(); await expect.poll(() => page.evaluate(() => blOpenNow())).toBe(true); };

test.describe("on a computer", () => {
  test.use(DESKTOP);

  test("a change goes to Blender by itself, one of Blender comes here with its undo step", async ({ page }) => {
    const b = await blender(page), errors = await openApp(page, true);
    await turnOn(page);
    await expect(page.locator("#liveState")).toHaveText("Blender è aperto");
    await page.locator("#liveBring").click();
    await expect(page.locator("#liveState")).toHaveText("Collegato");
    await page.evaluate(() => { closePopovers(); remember(); state.layers[1].volume = 0.41; changed({}); });
    await expect.poll(() => b.states().at(-1).state.layers[1].volume).toBe(0.41);
    await page.waitForTimeout(400);
    const last = b.states().at(-1), count = b.states().length, steps = await page.evaluate(() => history.length);
    last.state.layers[1].volume = 0.77; last.state.strokes.pop();
    b.say({ t: "state", id: last.id, rev: 1, base: last.rev, state: last.state });
    await expect.poll(() => page.evaluate(() => state.layers[1].volume)).toBe(0.77);
    await page.waitForTimeout(500);
    expect(b.states().length).toBe(count + 1);  // only the answer: nothing bounces
    expect(b.states().at(-1).echo).toBe(1);
    expect(await page.evaluate(() => history.length)).toBe(steps + 1);
    await page.evaluate(() => undo());
    await expect.poll(() => b.states().at(-1).state.layers[1].volume).toBe(0.41);
    expect(await invariants(page)).toEqual([]);
    expect(errors).toEqual([]);
  });

  test("what comes from Blender waits for the hand and never covers a newer change", async ({ page }) => {
    const b = await blender(page), errors = await openApp(page, true);
    await turnOn(page); await page.locator("#liveBring").click();
    await expect(page.locator("#liveState")).toHaveText("Collegato");
    await page.evaluate(() => closePopovers());
    const last = b.states().at(-1), say = (v, base) => b.say({ t: "state", id: last.id, rev: 1, base, state: { ...last.state, bpm: v } });
    const bpm = () => page.evaluate(() => state.bpm), was = await bpm();
    say(was + 7, last.rev - 1);
    await page.waitForTimeout(200); expect(await bpm()).toBe(was);
    await page.mouse.move(600, 500); await page.mouse.down();
    say(was + 9, last.rev);
    await page.waitForTimeout(200); expect(await bpm()).toBe(was);
    await page.mouse.up();
    await expect.poll(bpm).toBe(was + 9);
    expect(errors).toEqual([]);
  });

  test("a composition of Blender opens as a project, a project Blender does not have stays here", async ({ page }) => {
    const b = await blender(page, [{ key: "Da Blender", name: "Da Blender", id: "" }]), errors = await openApp(page, true);
    await turnOn(page);
    await page.evaluate(() => { remember(); state.bpm = 133; changed({}); });
    await page.waitForTimeout(400);
    expect(b.states().length).toBe(1);  // asked once, and it is not there
    const s = b.states()[0].state;
    await page.locator("#liveList button").click();
    await expect.poll(() => b.heard.find(m => m.t === "open")).toEqual({ t: "open", key: "Da Blender" });
    b.say({ t: "project", key: "Da Blender", name: "Da Blender", project: { app: "gp2m-draw", version: 2, state: s } });
    await expect.poll(() => page.evaluate(() => state.name)).toBe("Da Blender");
    await expect.poll(() => b.states().at(-1).adopt).toBe("Da Blender");
    await expect.poll(() => page.evaluate(() => bl.linked === ui.projectId)).toBe(true);
    expect(errors).toEqual([]);
  });
});

test("the iPad has no Blender to look for", async ({ page }) => {
  const errors = await openApp(page, true);
  expect(await page.evaluate(() => [canLive, $("#liveSet").hidden, $("#actLive").hidden])).toEqual([false, true, true]);
  expect(errors).toEqual([]);
});
