# Web app tests

Browser tests of the built web app (`docs/app`), with Playwright and Chromium at the size of an
iPad 11" in Chrome, landscape (1180×820) and portrait (820×1110).

    python tools/build_web.py          # from the repository root
    cd tests/web
    npm ci
    npx playwright install chromium    # once
    npx playwright test                # all; -g "export" for some; --project ipad-landscape for one size

- `app.spec.js`: sections, drawing, undo/redo, finger gestures, play, recording, save and reload,
  broken project files, exports.
- `monkey.spec.js`: a few hundred random taps, holds, strokes and keys (fixed seeds); after each
  step `helpers.js` checks the invariants (layers, strokes, the section shown, popovers inside the
  screen, save and load keep everything) and that the page had no error.

GitHub runs them on every pull request that touches the web app (`.github/workflows/web-tests.yml`).
