// SPDX-License-Identifier: GPL-3.0-or-later
// Browser tests of the built web app (docs/app). Build first: python tools/build_web.py
//   cd tests/web && npm ci && npx playwright install chromium && npx playwright test
const { defineConfig, devices } = require("@playwright/test");
const path = require("path");

const PORT = 8766;
const ipad = devices["iPad Pro 11"];  // touch, iPad user agent

module.exports = defineConfig({
  testDir: ".",
  timeout: 90_000,
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: `http://127.0.0.1:${PORT}/`, trace: "off", deviceScaleFactor: 1 },
  webServer: {
    command: `python3 -m http.server ${PORT} --bind 127.0.0.1`,
    cwd: path.join(__dirname, "..", "..", "docs", "app"),
    url: `http://127.0.0.1:${PORT}/`,
    reuseExistingServer: !process.env.CI,
  },
  projects: [
    // Ale's iPad Air 11" in Chrome: landscape and portrait (Chrome's bars take some height)
    { name: "ipad-landscape", use: { ...ipad, browserName: "chromium", deviceScaleFactor: 1, viewport: { width: 1180, height: 820 } } },
    { name: "ipad-portrait", use: { ...ipad, browserName: "chromium", deviceScaleFactor: 1, viewport: { width: 820, height: 1110 } } },
  ],
});
