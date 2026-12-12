// SPDX-License-Identifier: GPL-3.0-or-later
const { expect } = require("@playwright/test");

/* Every uncaught error, console error and dialog of the page, to check at the end of a test. */
function watch(page) {
  const errors = [];
  page.on("pageerror", e => errors.push(`pageerror: ${e.message}\n${(e.stack || "").split("\n").slice(1, 4).join("\n")}`));
  page.on("console", m => { if (m.type() === "error" && !/MIDI|requestMIDIAccess|Permissions policy/i.test(m.text())) errors.push(`console: ${m.text()}`); });
  page.on("dialog", d => { errors.push(`dialog: ${d.message()}`); d.dismiss().catch(() => {}); });
  return errors;
}

/* The app opens on the gallery: open the example project. */
async function openApp(page) {
  const errors = watch(page);
  await page.goto("/");
  await page.locator(".gal-item:not(.folder) .gal-tile").first().click();
  await expect(page.locator("#gallery")).toBeHidden();
  await page.waitForTimeout(300);
  return errors;
}

/* A stroke dragged with the mouse across an element (fractions of its box). */
async function drag(page, selector, from, to, steps = 12) {
  const r = await page.locator(selector).boundingBox();
  const at = ([fx, fy]) => [r.x + r.width * fx, r.y + r.height * fy];
  const [x0, y0] = at(from), [x1, y1] = at(to);
  await page.mouse.move(x0, y0);
  await page.mouse.down();
  for (let k = 1; k <= steps; k++) await page.mouse.move(x0 + (x1 - x0) * k / steps, y0 + (y1 - y0) * k / steps);
  await page.mouse.up();
  await page.waitForTimeout(150);
}

/* What must always hold, whatever the user did: returns the broken rules. */
function invariants(page) {
  return page.evaluate(() => {
    const out = [];
    const ids = new Set(state.layers.map(l => l.id));
    if (!ids.has(state.active)) out.push("the active layer does not exist");
    if (ids.size !== state.layers.length) out.push("two layers with the same id");
    if (new Set(state.strokes.map(s => s.id)).size !== state.strokes.length) out.push("two strokes with the same id");
    for (const st of state.strokes) {
      if (!ids.has(st.layer)) { out.push(`stroke ${st.id} on a missing layer`); break; }
      if (!st.pts.length || st.pts.some(q => !q.slice(0, 3).every(Number.isFinite))) { out.push(`stroke ${st.id} has bad points`); break; }
    }
    if (!Number.isFinite(state.bpm) || !Number.isFinite(state.bars)) out.push("tempo or length is not a number");
    const shown = Object.entries(VIEWS).filter(([, s]) => { const el = document.querySelector(s); return !el.hidden && !el.classList.contains("leave"); }).map(([k]) => k);  // the section left fades out for 0.2 s
    if (shown.length !== 1 || shown[0] !== ui.view) out.push(`sections shown: ${shown} (ui.view ${ui.view})`);
    const tabs = [...document.querySelectorAll(".tab[aria-selected=true]")].map(e => e.id);
    if (tabs.length !== 1 || tabs[0] !== TAB[tabOf(ui.view)].slice(1)) out.push(`selected tab ${tabs} (ui.view ${ui.view})`);
    for (const el of document.querySelectorAll(".popover")) {
      if (el.hidden || el.closest("[hidden]")) continue;
      const r = el.getBoundingClientRect();
      if (r.width && (r.left < -2 || r.top < -2 || r.right > innerWidth + 2 || r.bottom > innerHeight + 2)) out.push(`#${el.id} out of the screen`);
    }
    try {
      const s2 = sanitize(JSON.parse(JSON.stringify(state)));
      if (s2.strokes.length !== state.strokes.length || s2.layers.length !== state.layers.length) out.push("saving and loading loses strokes or layers");
    } catch (e) { out.push("sanitize throws: " + e.message); }
    return out;
  });
}

module.exports = { watch, openApp, drag, invariants };
