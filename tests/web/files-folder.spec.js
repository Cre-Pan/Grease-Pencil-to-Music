// SPDX-License-Identifier: GPL-3.0-or-later
// Progetti in File: the library and its folder in the Files app (the app's side, ios/Sources/ProjectFolder.swift,
// is played by a stand-in that keeps the files in the page).
const { test, expect } = require("@playwright/test");
const { watch } = require("./helpers");

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const none = { postMessage: () => {} }, real = window.fetch.bind(window);
    const b64 = u8 => { let s = ""; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s); };
    const bytes = t => Uint8Array.from(atob(t), c => c.charCodeAt(0));
    const disk = window.disk = { id: "app", kind: "app", path: ["Doodle Music"], ok: true, files: new Map(), log: [], lent: {}, clock: 1e12, next: null };
    let token = 0, parts = [];
    const file = { postMessage: async m => {
      if (m.do === "asset") { const r = await real(m.path); if (!r.ok) throw new Error("file"); return b64(new Uint8Array(await r.arrayBuffer())); }
      if (m.do === "read") return b64(disk.lent[m.token].subarray(m.at, m.at + m.size));
      if (m.do === "write") { (window.exported = window.exported || []).push(m); return true; }
      return true;
    } };
    const at = p => { const f = disk.files.get(p); return f ? [f.data.length, f.modified] : null; };
    disk.put = (p, data) => { disk.files.set(p, { data, modified: ++disk.clock }); return at(p); };
    const folder = { postMessage: async m => {
      const where = () => ({ id: disk.id, kind: disk.kind, path: disk.path, ok: disk.ok });
      if (m.do !== "where" && m.do !== "list") disk.log.push(m.do + ":" + (m.path || ""));
      if (m.do === "where") return where();
      if (m.do === "pick") { if (disk.next) Object.assign(disk, disk.next); return disk.next ? where() : null; }
      if (m.do === "own") { Object.assign(disk, { id: "app", kind: "app", path: ["Doodle Music"], ok: true, files: new Map() }); return where(); }
      if (m.do === "inside") return m.file.startsWith("/folder/") ? m.file.slice(8) : null;
      if (m.do === "list") return [...disk.files].map(([path, f]) => ({ path, size: f.data.length, modified: f.modified, away: !!f.away }));
      if (m.do === "open") { if (!disk.files.has(m.path)) throw new Error("no file"); disk.lent[++token] = disk.files.get(m.path).data; return [token, disk.lent[token].length]; }
      if (m.do === "write") {
        if (m.at === 0) parts = [];
        parts.push(bytes(m.data));
        if (!m.last) return true;
        if (JSON.stringify(at(m.path)) !== JSON.stringify(m.was)) throw new Error("changed");
        return disk.put(m.path, new Uint8Array(await new Blob(parts).arrayBuffer()));
      }
      if (m.do === "move") { if (disk.files.has(m.to)) throw new Error("exists"); disk.files.set(m.to, disk.files.get(m.path)); disk.files.delete(m.path); return at(m.to); }
      if (m.do === "trash") { disk.files.delete(m.path); return true; }
      throw new Error("message");
    } };
    window.webkit = { messageHandlers: { gripRect: none, save: none, midi: none, pencil: none, ready: none, appIcon: none, file, folder } };
  });
});

async function library(page) {
  const errors = watch(page);
  await page.goto("/");
  await page.evaluate(async () => { await libReady; await new Promise(ok => setTimeout(ok, 400)); await folderSync(); });
  return errors;
}
const paths = page => page.evaluate(() => [...disk.files.keys()].sort());
const names = page => page.evaluate(() => [...lib.values()].filter(r => !isFolder(r) && r.id !== window.exampleId).map(r => r.name).sort());
const sync = page => page.evaluate(() => folderSync());
/* A composition of your own, made while the library is open; the gallery stays. */
const make = (page, name, bpm = 100, parent = null) => page.evaluate(async ([name, bpm, parent]) => {
  if (!window.exampleId) window.exampleId = ui.projectId;
  const r = libNew(parent); state.name = name; state.bpm = bpm; save(); return r.id;
}, [name, bpm, parent]);
/* The same file, as another device would write it. */
const elsewhere = (page, path, bpm, later = 60000, to = path) => page.evaluate(async ([path, bpm, later, to]) => {
  const pkg = await readProject(new File([disk.files.get(path).data], "x.doodle"));
  pkg.s.bpm = bpm;
  const blob = await doodleBlob({ s: pkg.s, sounds: pkg.sounds, audio: pkg.audio, media: pkg.media, cover: pkg.cover, id: pkg.id, modified: pkg.modified + later });
  disk.put(to, new Uint8Array(await blob.arrayBuffer()));
}, [path, bpm, later, to]);

test("the projects already in the app get their files, in the folders of the library; the untouched example does not", async ({ page }) => {
  const errors = await library(page);
  expect(await paths(page)).toEqual([]);
  const folder = await page.evaluate(() => { const f = libRecord("folder", "Colonna: sonora", null); putMeta(f); return f.id; });
  await make(page, "Valzer"); await make(page, "Valzer"); await make(page, "Tema A/B", 90, folder);
  await sync(page);
  expect(await paths(page)).toEqual(["Colonna- sonora/Tema A-B.doodle", "Valzer 2.doodle", "Valzer.doodle"]);
  const before = await page.evaluate(() => disk.log.length);
  await sync(page);
  expect(await page.evaluate(() => disk.log.length)).toBe(before);  // nothing changed, nothing written
  expect(errors).toEqual([]);
});

test("a change, a new name, a move and a deletion in the app reach the files", async ({ page }) => {
  await library(page);
  const id = await make(page, "Alba"); await make(page, "Altro");
  await sync(page);
  await page.evaluate(async id => { await libOpen(id, true); state.bpm = 133; save(); await folderSync(); }, id);
  expect(await page.evaluate(async () => (await readProject(new File([disk.files.get("Alba.doodle").data], "x.doodle"))).s.bpm)).toBe(133);
  await page.evaluate(async id => { const f = libRecord("folder", "Mattino", null); putMeta(f); await libRename(id, "Aurora"); libMove([id], f.id); await folderSync(); }, id);
  expect(await paths(page)).toEqual(["Altro.doodle", "Mattino/Aurora.doodle"]);
  await page.evaluate(async id => { await libDelete([id]); await folderSync(); }, id);
  expect(await paths(page)).toEqual(["Altro.doodle"]);
  expect(await names(page)).toEqual(["Altro"]);
});

test("the app deleted and installed again: the folder chosen again brings everything back, once", async ({ page }) => {
  await library(page);
  const folder = await page.evaluate(() => { const f = libRecord("folder", "Film", null); putMeta(f); return f.id; });
  const id = await make(page, "Uno", 81); await make(page, "Due", 82, folder);
  await sync(page);
  const again = await page.evaluate(async () => {  // an empty app
    for (const r of [...lib.values()]) { lib.delete(r.id); await projStore.del(r.id); await projStore.del("~" + r.id); }
    await projStore.del("~~files"); folderSt = null; ui.projectId = null; Object.assign(state, exampleState()); await libStart(); window.exampleId = ui.projectId;
    disk.next = { id: "new", kind: "icloud", path: ["Doodle Music"], ok: true };
    await changeFolder("pick"); await folderSync();
    const due = [...lib.values()].find(r => r.name === "Due");
    return { parent: lib.get(due.parent).name, ids: [...lib.keys()] };
  });
  expect(await names(page)).toEqual(["Due", "Uno"]);
  expect(again.parent).toBe("Film");
  expect(again.ids).toContain(id);
  expect(await paths(page)).toEqual(["Film/Due.doodle", "Uno.doodle"]);
  // chosen once more: the same projects, no copies
  await page.evaluate(async () => { disk.next = { id: "other" }; await changeFolder("pick"); await folderSync(); });
  expect(await names(page)).toEqual(["Due", "Uno"]);
  expect(await paths(page)).toEqual(["Film/Due.doodle", "Uno.doodle"]);
});

test("renamed, moved, copied or added in Files: the library follows", async ({ page }) => {
  await library(page);
  const id = await make(page, "Nave"); await make(page, "Porto");
  await sync(page);
  await page.evaluate(async () => {
    disk.files.set("Mare/Barca.doodle", disk.files.get("Nave.doodle")); disk.files.delete("Nave.doodle");
    disk.put("Porto 2.doodle", disk.files.get("Porto.doodle").data);
    await folderSync(); await folderSync();
  });
  expect(await names(page)).toEqual(["Barca", "Porto", "Porto 2"]);
  expect(await page.evaluate(id => [lib.get(id).name, lib.get(lib.get(id).parent).name], id)).toEqual(["Barca", "Mare"]);
  expect(await paths(page)).toEqual(["Mare/Barca.doodle", "Porto 2.doodle", "Porto.doodle"]);
  // the copy has its own id now: renamed too, it is still one project
  await page.evaluate(async () => { disk.files.set("Molo.doodle", disk.files.get("Porto 2.doodle")); disk.files.delete("Porto 2.doodle"); await folderSync(); });
  expect(await names(page)).toEqual(["Barca", "Molo", "Porto"]);
});

test("written by another device: it replaces the project here; changed on both sides, both stay", async ({ page }) => {
  await library(page);
  const id = await make(page, "Duo", 100);
  await sync(page);
  await elsewhere(page, "Duo.doodle", 150);
  await sync(page);
  expect(await page.evaluate(() => [state.bpm, ui.projectId])).toEqual([150, id]);  // the open one too
  expect(await names(page)).toEqual(["Duo"]);
  const log = await page.evaluate(() => disk.log.length);
  await sync(page);
  expect(await page.evaluate(() => disk.log.length)).toBe(log);  // not written back
  await page.evaluate(() => { state.bpm = 70; save(); });
  await elsewhere(page, "Duo.doodle", 200, 90000);
  await sync(page); await sync(page);
  expect(await paths(page)).toEqual(["Duo 2.doodle", "Duo.doodle"]);
  const bpms = await page.evaluate(async () => { const out = []; for (const r of lib.values()) if (r.name === "Duo") out.push(JSON.parse(await projStore.get("~" + r.id)).bpm); return out.sort((a, b) => a - b); });
  expect(bpms).toEqual([70, 200]);
});

test("nothing is lost: a file gone from Files, an empty or missing folder, a broken file", async ({ page }) => {
  await library(page);
  await make(page, "Pietra");
  await sync(page);
  await page.evaluate(async () => { disk.files.clear(); await folderSync(); });
  expect(await paths(page)).toEqual(["Pietra.doodle"]);
  await page.evaluate(async () => { disk.ok = false; state.bpm = 77; save(); await folderSync(); });
  expect(await names(page)).toEqual(["Pietra"]);
  await page.evaluate(async () => { disk.ok = true; await folderSync(); });
  expect(await page.evaluate(async () => (await readProject(new File([disk.files.get("Pietra.doodle").data], "x.doodle"))).s.bpm)).toBe(77);
  await page.evaluate(async () => { disk.put("Pietra.doodle", new Uint8Array([1, 2, 3])); await folderSync(); await folderSync(); });
  expect(await names(page)).toEqual(["Pietra"]);
  expect(await paths(page)).toEqual(["Pietra 2.doodle", "Pietra.doodle"]);
  expect(await page.evaluate(() => disk.files.get("Pietra.doodle").data.length)).toBe(3);
});

test("in a composition files are written, never read; leaving the app writes at once", async ({ page }) => {
  await library(page);
  const id = await make(page, "Vento", 100);
  await sync(page);
  await page.evaluate(id => libOpen(id), id);
  await elsewhere(page, "Vento.doodle", 180);
  await page.evaluate(async () => { state.bpm = 120; await window.__gp2mFolder.flush(); });
  expect(await page.evaluate(() => state.bpm)).toBe(120);
  expect(await page.evaluate(async () => (await readProject(new File([disk.files.get("Vento.doodle").data], "x.doodle"))).s.bpm)).toBe(180);  // not covered
  // renamed in Files while it is open here: no second file under the old name
  await page.evaluate(async () => { await openGallery(); await folderSync(); await folderSync(); });
  const mine = await page.evaluate(() => folderSt.files[ui.projectId].path);
  await page.evaluate(async mine => { closeGallery(); disk.files.set("Brezza.doodle", disk.files.get(mine)); disk.files.delete(mine); state.bpm = 121; await window.__gp2mFolder.flush(); }, mine);
  expect(await page.evaluate(mine => disk.files.has(mine), mine)).toBe(false);
  await page.evaluate(async () => { await openGallery(); await folderSync(); });
  expect(await page.evaluate(() => state.name)).toBe("Brezza");
  expect(await page.evaluate(async () => (await readProject(new File([disk.files.get("Brezza.doodle").data], "x.doodle"))).s.bpm)).toBe(121);
});

test("a file of the folder opened from Files opens its project, not a copy", async ({ page }) => {
  await library(page);
  const id = await make(page, "Eco"); await make(page, "Altra");
  await sync(page);
  await page.evaluate(() => window.__gp2mOpenPieces("Eco.doodle", 99, 1, "/folder/Eco.doodle"));
  expect(await page.evaluate(() => [ui.projectId, galleryOpen()])).toEqual([id, false]);
  expect(await names(page)).toEqual(["Altra", "Eco"]);
});

test("Preferenze › Progetti: the folder, and the whole library in one .zip that imports back", async ({ page }) => {
  const errors = await library(page);
  const folder = await page.evaluate(() => { const f = libRecord("folder", "Set", null); putMeta(f); return f.id; });
  await make(page, "Primo"); await make(page, "Secondo", 100, folder);
  await sync(page);
  await page.locator("#galPrefs").click();
  await page.locator('#setNav [data-cat="files"]').click();
  await expect(page.locator("#folderWhere")).toHaveText("On My iPad › Doodle Music");
  await expect(page.locator("#folderState")).toHaveText("All saved");
  await page.evaluate(() => { disk.next = { id: "c", kind: "icloud", path: ["Doodle Music"], ok: true, files: new Map() }; });
  await page.locator("#folderPick").click();
  await expect(page.locator("#folderWhere")).toHaveText("iCloud Drive › Doodle Music");
  await expect(page.locator("#folderWarn")).toBeHidden();
  await expect.poll(() => paths(page)).toEqual(["Primo.doodle", "Set/Secondo.doodle"]);
  await page.locator("#backupAll").click();
  await expect.poll(() => page.evaluate(() => (window.exported || []).some(m => m.last))).toBe(true);
  const back = await page.evaluate(async () => {
    const f = new File(exported.map(m => fromBase64(m.data)), exported[0].name), had = new Set(lib.keys());
    await libImport([f], false, null);
    return [f.name, [...lib.values()].filter(r => !had.has(r.id) && !isFolder(r)).map(r => r.name).sort()];
  });
  expect(back[0]).toMatch(/^doodle-music-\d{4}-\d\d-\d\d\.zip$/);
  expect(back[1].slice(-2)).toEqual(["Primo", "Secondo"]);
  expect(errors).toEqual([]);
});
