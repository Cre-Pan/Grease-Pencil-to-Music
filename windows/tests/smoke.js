// SPDX-License-Identifier: GPL-3.0-or-later
// Doodle.exe tried for real on Windows: started, used through WebView2's debugging port, closed and
// started again. It works in a folder of its own (DOODLE_TEST_DIR) and never opens a dialog.
//   node windows/tests/smoke.js windows/build/Doodle.exe windows/build/test
const { chromium } = require("playwright-core");
const { spawn, spawnSync, execFileSync } = require("child_process");
const crypto = require("crypto"), http = require("http");
const fs = require("fs"), path = require("path"), assert = require("assert");

const built = path.resolve(process.argv[2]), dir = path.resolve(process.argv[3]);
const exe = path.join(dir, "app", "Doodle.exe");  // a copy: it updates itself
const PORT = 9333, SITE = "https://cre-pan.github.io/Grease-Pencil-to-Music/app/";
const env = { ...process.env, DOODLE_TEST_DIR: dir, DOODLE_TEST_PORT: String(PORT) };
const projects = path.join(dir, "documents", "Doodle Music");
const sleep = ms => new Promise(ok => setTimeout(ok, ms));
const until = async (what, fn, ms = 30000) => {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(100)) { const v = await fn(); if (v) return v; }
  throw new Error("never happened: " + what);
};
const files = d => (fs.existsSync(d) ? fs.readdirSync(d, { recursive: true }).map(String) : []);
const errors = [];
/* A keyboard on paper (PaperKeyboard, src/lights.h): the profile it keeps, and what it was told. */
const profile = path.join(dir, "profile.bin"), told = path.join(dir, "lights.txt");
const mine = Buffer.alloc(960);  // two effects of its owner: a colour on two keys, a wave on all
mine.set([7, 0xCC, 0, 3, 3, 1, 1, /**/ 1, 6, 1, 11, 2, 0, 3, 0, 4, 0, 5, 2, 6, 0, 1, 255, 0, 128, 2, 0x6D, 0, 0x6E, 0, /**/ 2, 6, 1, 4, 2, 2, 3, 0, 4, 1, 5, 1, 6, 0, 0, 1, 0x65, 0]);
const itsOwn = () => fs.readFileSync(profile).subarray(4).equals(mine.subarray(4)), follows = () => fs.readFileSync(profile)[10] === 13;
const lights = () => { const l = files(dir).includes("lights.txt") ? fs.readFileSync(told, "utf8").trim().split("\n").filter(x => x.startsWith("a1")).pop() || "" : ""; return Object.fromEntries(l.split(" ").slice(1).map(x => x.split(":"))); };
const activate = what => spawnSync("powershell", ["-NoProfile", "-Command", `(New-Object -ComObject WScript.Shell).AppActivate(${what})`], { stdio: "inherit" });

/* What is on the screen, and the processes. */
function look(name) {
  spawnSync("powershell", ["-NoProfile", "-Command", `Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[Windows.Forms.Screen]::PrimaryScreen.Bounds; $i=New-Object Drawing.Bitmap $b.Width,$b.Height; [Drawing.Graphics]::FromImage($i).CopyFromScreen(0,0,0,0,$i.Size); $i.Save('${path.join(dir, name)}'); Get-Process Doodle,msedgewebview2 -ErrorAction SilentlyContinue | Format-Table Name,Id,MainWindowTitle,@{n='MB';e={[int]($_.PrivateMemorySize64/1MB)}} | Out-String -Width 200`], { stdio: "inherit" });
}
async function start(...args) {
  const t = Date.now(), app = spawn(exe, args, { env, stdio: "ignore" });
  app.gone = new Promise(ok => app.on("exit", code => ok(code)));
  const browser = await until("WebView2 answers", () => chromium.connectOverCDP(`http://127.0.0.1:${PORT}`).catch(() => null));
  const page = await until("the page", () => browser.contexts()[0].pages().find(p => p.url().startsWith(SITE)));
  // Playwright takes the downloads for itself: they go back to the app
  await (await browser.newBrowserCDPSession()).send("Browser.setDownloadBehavior", { behavior: "default" });
  page.on("pageerror", e => errors.push(String(e.stack || e)));
  await page.waitForFunction(() => window.__gp2mWin && document.readyState === "complete" && typeof libReady !== "undefined" && !!libReady);
  await page.evaluate(() => libReady);
  const [asked, paint] = await page.evaluate(() => { const p = performance.getEntriesByName("first-contentful-paint")[0]; return [performance.timeOrigin, performance.timeOrigin + (p ? p.startTime : NaN)].map(Math.round); });
  console.log("from the launch: page asked after", asked - t, "ms, painted after", paint - t, "ms");
  return { app, browser, page };
}
async function close({ app, browser }) {
  const t = Date.now();
  await browser.close().catch(() => {});
  execFileSync("taskkill", ["/pid", String(app.pid)]);  // as the X of the window: WM_CLOSE
  const code = await Promise.race([app.gone, sleep(20000).then(() => "still open")]);
  assert.strictEqual(code, 0, "closing: " + code);
  console.log("closed in", Date.now() - t, "ms");
  await sleep(1500);  // the engine's own processes
}

(async () => {
  fs.rmSync(dir, { recursive: true, force: true });
  fs.mkdirSync(path.join(dir, "documents"), { recursive: true });
  fs.mkdirSync(path.dirname(exe));
  fs.copyFileSync(built, exe);
  fs.writeFileSync(profile, mine);
  let run = await start(), { page } = run;

  console.log("- sounds, Voce and scripts come from the .exe; MIDI is allowed");
  const names = ["samples/AC_KICK/0.mp3", "rooms/church.mp3", "chimera/chimera.wasm", "lame.min.js"];
  const served = await page.evaluate(async names => {
    const out = [];
    for (const f of names) { const r = await fetch(f); out.push([r.status, (await r.arrayBuffer()).byteLength, r.headers.get("server")]); }
    await wantZone("CELLO");
    return { out, cello: zoneBufs.has("CELLO"), sw: (await fetch("sw.js")).status, memory: __gp2mWin.memory,
      midi: await navigator.requestMIDIAccess({ sysex: true }).then(() => "ok", e => String(e)) };
  }, names);
  console.log(JSON.stringify(served));
  names.forEach((f, i) => assert.deepStrictEqual(served.out[i], [200, fs.statSync(path.join(__dirname, "../../docs/app", f)).size, null], f));
  assert(served.cello && served.sw === 404);
  assert.strictEqual(served.midi, "ok");

  console.log("- a composition becomes a file of the folder");
  await page.locator(".gal-item:not(.folder) .gal-tile").first().dblclick();
  await page.waitForFunction(() => ui.view === "desk" && $("#gallery").hidden);
  await page.evaluate(async () => { remember(); state.name = "Prova Windows è"; changed({ ink: true }); save(); await __gp2mFolder.flush(); });
  const file = path.join(projects, "Prova Windows è.doodle");
  await until("the .doodle", () => fs.existsSync(file));
  assert.strictEqual(fs.readFileSync(file).subarray(0, 2).toString(), "PK");
  assert(!files(projects).some(f => f.endsWith(".tmp")), "a .tmp was left");

  console.log("- it plays");
  await page.evaluate(() => { togglePlay(); });
  const plays = await page.waitForFunction(() => ui.playing && live && live.state === "running" && live.currentTime > 0.3, null, { timeout: 15000 }).then(() => true, () => false);
  console.log(JSON.stringify(await page.evaluate(() => ({ playing: ui.playing, state: live && live.state, rate: live && live.sampleRate, base: live && live.baseLatency, out: live && live.outputLatency, hint: lowLatency(), broken: live && live.playbackStats && live.playbackStats.underrunEvents }))));
  assert(plays, "no sound");
  console.log("blocks of the system's mixer, ms:", JSON.stringify(await page.evaluate(async () => {
    const out = {};
    for (const h of ["interactive", 0]) { const c = new AudioContext({ latencyHint: h }); await c.resume(); await new Promise(r => setTimeout(r, 400)); out[h] = [c.baseLatency, c.outputLatency].map(v => +(v * 1000).toFixed(2)); await c.close(); }
    return out;
  })));
  await page.evaluate(() => { togglePlay(); });

  console.log("- exports are saved, also over an older one");
  for (const n of [7000001, 1234]) {
    const saved = page.evaluate(n => saveFile("esporta è.bin", new Uint8Array(n).map((_, i) => i * 7)), n);
    assert.strictEqual(await Promise.race([saved, sleep(15000).then(() => "no answer")]), true);
    const got = fs.readFileSync(path.join(dir, "esporta è.bin"));
    assert.strictEqual(got.length, n);
    assert(got.every((b, i) => b === (i * 7 & 255)));
  }

  console.log("- the keyboard lights the keys to use; its own lights come back when another window is in front");
  activate(run.app.pid);
  await page.evaluate(() => { if (!$("#gallery").hidden) closeGallery(); if (document.activeElement) document.activeElement.blur(); setPcKeys(true); });
  try { await until("the lights of the notes", () => follows() && lights()["1a"] === "00c8ff", 10000); }
  catch (e) { console.log(await page.evaluate(() => [document.hasFocus(), document.hidden, !$("#kbLights").hidden, [...lightKeys()].join(" ")])); if (fs.existsSync(told)) console.log(fs.readFileSync(told, "utf8").slice(-3000)); throw e; }
  assert.match(lights()["45"], /^[1-9a-f].0000$/);                  // R: REC
  for (const k of ["6d", "5f", "4d", "a8"]) assert(!["0c0c0c", undefined].includes(lights()[k]), k);  // A, à, + and ù: notes
  assert.strictEqual(lights()["55"], "0c0c0c");                     // Bloc Maiusc: nothing
  assert.strictEqual(Object.keys(lights()).length, 180);
  const pad = spawn("notepad.exe", { stdio: "ignore" });
  await sleep(1500); activate(pad.pid);
  await until("its own lights", itsOwn, 15000);
  spawnSync("taskkill", ["/f", "/im", "notepad.exe"], { stdio: "ignore" });
  activate(run.app.pid);
  await until("the lights again", follows, 10000);

  {
  console.log("- the Blender add-on takes the lights when it is in front, and gives them back to Doodle.exe");
  const blender = spawn("python", [path.join(__dirname, "blender_lights.py")], { env, stdio: "inherit" });
  const gone = new Promise(ok => blender.on("exit", ok)), changes = () => fs.readFileSync(told, "utf8").split("\n").filter(x => x.startsWith("cb")).length;
  await until("its window", () => files(dir).includes("blender.txt"), 15000);
  const red = () => lights()["83"] === "ff0000" && lights()["6d"] === "000000", notes = () => lights()["1a"] === "00c8ff";
  const written = changes();
  for (let i = 0; i < 2; i++) {
    activate(blender.pid);
    await until("the lights of Blender", red, 10000);
    await sleep(3500);
    assert(red() && follows(), "Doodle.exe took them back");
    activate(run.app.pid);
    await until("the lights of Doodle.exe", notes, 10000);
    await sleep(3500);
    assert(notes() && follows(), "Blender took them back");
  }
  assert.strictEqual(changes(), written, "the profile was written again");
  activate(blender.pid);
  await until("the lights of Blender", red, 10000);
  execFileSync("taskkill", ["/pid", String(blender.pid)]);
  assert.strictEqual(await gone, 0);
  await until("its own lights, or Doodle.exe's", () => itsOwn() || notes(), 10000);
  activate(run.app.pid);
  await until("the lights again", () => follows() && notes(), 10000);
  }

  {
  console.log("- it finds Blender on this computer");
  const blender = http.createServer(), said = [], sockets = [];  // (only the handshake of grease_pencil_to_music/live_server.py)
  blender.on("upgrade", (req, socket) => {
    said.push(req.headers.origin); sockets.push(socket);
    socket.on("error", () => {});
    socket.write("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: "
      + crypto.createHash("sha1").update(req.headers["sec-websocket-key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest("base64") + "\r\n\r\n");
  });
  await new Promise(ok => blender.listen(47821, "127.0.0.1", ok));
  await page.evaluate(() => setLive(true));
  await until("the link with Blender", () => page.evaluate(() => blOpenNow()), 15000);
  assert.strictEqual(said[0], new URL(SITE).origin);
  await page.evaluate(() => setLive(false));
  for (const s of sockets) s.destroy();
  blender.close();
  }

  await page.screenshot({ path: path.join(dir, "page.png") });
  look("screen.png");

  console.log("- other pages do not open in the window");
  await page.evaluate(() => { location.href = "https://example.com/"; });
  await sleep(1000);
  assert(page.url().startsWith(SITE));

  console.log("- the last change is written on closing");
  await page.evaluate(() => { remember(); state.name = "Cambiata alla fine"; changed({ ink: true }); save(); });
  await close(run);
  const renamed = path.join(projects, "Cambiata alla fine.doodle");
  assert(fs.existsSync(renamed), files(projects).join());
  assert(itsOwn(), "the keyboard did not get its lights back");
  const other = path.join(dir, "Da fuori.doodle");
  fs.copyFileSync(renamed, other);

  console.log("- opened again, the library is there; a second launch hands its file to the same window");
  run = await start(); page = run.page;
  assert(await page.evaluate(() => [...lib.values()].some(r => r.name === "Cambiata alla fine")), "the library is empty");
  const before = await page.evaluate(() => lib.size);
  const second = spawn(exe, [other], { env, stdio: "ignore" });
  assert.strictEqual(await new Promise(ok => second.on("exit", ok)), 0);
  await page.waitForFunction(n => lib.size === n + 1 && $("#gallery").hidden, before);
  await page.evaluate(() => __gp2mFolder.flush());

  console.log("- paths outside the folder are refused, changed files are not overwritten, deleted ones go");
  const refused = await page.evaluate(async () => {
    const out = [], put = (path, was) => __gp2mWin.folder.postMessage({ do: "write", path, at: 0, data: "AAAA", last: true, was }).then(() => "written", e => e.message);
    for (const p of ["../x.doodle", "a/../../x.doodle", "C:/x.doodle", "x.exe", "..\\x.doodle", "/x.doodle", "x.doodle:y.doodle"]) out.push(await put(p, null));
    out.push(await put("Cambiata alla fine.doodle", [1, 1]));
    return out;
  });
  assert.deepStrictEqual(refused, [...Array(7).fill("path"), "changed"]);
  await page.evaluate(() => __gp2mWin.folder.postMessage({ do: "move", path: "Cambiata alla fine.doodle", to: "Una cartella/Spostata.doodle" }));
  assert(fs.existsSync(path.join(projects, "Una cartella", "Spostata.doodle")));
  await page.evaluate(() => __gp2mWin.folder.postMessage({ do: "trash", path: "Una cartella/Spostata.doodle" }));
  assert(!fs.existsSync(path.join(projects, "Una cartella")));

  await close(run);

  console.log("- a new page and a new .exe are taken from the site and from the release");
  const next = Buffer.concat([fs.readFileSync(built), Buffer.from("a newer one")]);  // still a good .exe
  const page2 = fs.readFileSync(path.join(__dirname, "../../docs/app/index.html"), "utf8").replace("</html>", "<!-- newer --></html>");
  const feed = { sum: "0".repeat(64), asked: 0 };
  const server = http.createServer((q, a) => {
    if (q.url === "/app/") return a.writeHead(200, { "Last-Modified": new Date().toUTCString(), ETag: '"two"' }).end(page2);
    if (q.url === "/Doodle.version") return a.end(`${Math.floor(Date.now() / 1000)} ${feed.sum} ${next.length}\n`);
    if (q.url === "/Doodle.exe") { feed.asked++; return a.end(next); }
    a.writeHead(404).end();
  });
  await new Promise(ok => server.listen(0, "127.0.0.1", ok));
  env.DOODLE_TEST_FEED = `http://127.0.0.1:${server.address().port}`;
  const size = () => (fs.existsSync(exe) ? fs.statSync(exe).size : 0);
  run = await start();
  await until("the .exe is asked", () => feed.asked === 1);
  await sleep(1500);
  assert.strictEqual(size(), fs.statSync(built).size, "an .exe with the wrong sum was taken");
  await run.page.waitForFunction(() => updateWaiting);
  await close(run);
  feed.sum = crypto.createHash("sha256").update(next).digest("hex");
  run = await start();
  assert(await run.page.evaluate(() => document.documentElement.outerHTML.includes("<!-- newer -->")), "the old page opened");
  await until("the new .exe", () => size() === next.length);
  await run.page.evaluate(() => __gp2mFolder.flush());  // the window goes on with the old one
  await close(run);
  delete env.DOODLE_TEST_FEED;
  run = await start();
  assert.deepStrictEqual(fs.readdirSync(path.dirname(exe)), ["Doodle.exe"]);
  await close(run);
  server.close();

  console.log("- stopped by force, the keyboard gets its lights back the next time");
  run = await start(); activate(run.app.pid);
  await until("the lights", follows, 10000);
  await run.browser.close().catch(() => {});
  spawnSync("taskkill", ["/f", "/t", "/pid", String(run.app.pid)]);
  await sleep(2000);
  assert(follows());
  run = await start();
  await close(run);
  assert(itsOwn(), "the lights were lost");

  console.log("- downloaded and opened, it puts itself in its place, with its icons; and it can be removed");
  env.DOODLE_TEST_INSTALL = "1";
  const home = path.join(dir, "programs", "Doodle Music", "Doodle.exe"), icons = ["desktop", "menu"].map(d => path.join(dir, d, "Doodle Music.lnk"));
  const first = spawn(exe, [other], { env, stdio: "ignore" });
  assert.strictEqual(await new Promise(ok => first.on("exit", ok)), 0);
  const moved = await until("WebView2 answers", () => chromium.connectOverCDP(`http://127.0.0.1:${PORT}`).catch(() => null));
  const at = await until("the page", () => moved.contexts()[0].pages().find(p => p.url().startsWith(SITE)));
  await at.waitForFunction(() => window.__gp2mWin && typeof lib !== "undefined" && $("#gallery").hidden);  // with the file it was opened with
  const target = f => spawnSync("powershell", ["-NoProfile", "-Command", `(New-Object -ComObject WScript.Shell).CreateShortcut('${f}').TargetPath`]).stdout.toString().trim();
  const where = spawnSync("powershell", ["-NoProfile", "-Command", "(Get-Process Doodle).Path"]).stdout.toString().trim();
  const same = (a, b) => assert.strictEqual(fs.realpathSync.native(a).toLowerCase(), fs.realpathSync.native(b).toLowerCase());
  same(where, home); for (const f of icons) same(target(f), home);
  assert.strictEqual(fs.statSync(home).size, fs.statSync(exe).size);
  await moved.close().catch(() => {});
  assert.strictEqual(spawnSync(home, ["--uninstall"], { env }).status, 0);
  assert.deepStrictEqual([home, path.dirname(home), ...icons].filter(f => fs.existsSync(f)), []);
  assert(files(projects).length > 0, "the projects went away");
  assert.deepStrictEqual(errors, []);
  console.log("all good");
  process.exit(0);
})().catch(e => {
  console.error(e, errors, files(projects));
  look("failed.png");
  spawnSync("powershell", ["-NoProfile", "-Command", "Get-CimInstance Win32_Process -Filter \"name='msedgewebview2.exe'\" | Select-Object -First 1 -ExpandProperty CommandLine"], { stdio: "inherit" });
  console.error(files(path.join(dir, "data")).slice(0, 20));
  spawnSync("taskkill", ["/f", "/im", "Doodle.exe"]);
  process.exit(1);
});
