# extensions.blender.org listing

Text and images to paste on the extension's page when it is submitted. The manifest
(`grease_pencil_to_music/blender_manifest.toml`) already carries id, name, tagline,
maintainer, licences, tags, platforms and permissions; the site reads them from the zip.

## Upload

1. Sign in at <https://extensions.blender.org> with a Blender ID, then *Upload Extension*.
2. Upload `grease_pencil_to_music-<version>-windows_x64.zip` first, then add the other three
   zips (`macos_arm64`, `macos_x64`, `linux_x64`) to the **same version**: the site keeps one
   file per platform.
3. Fill in the page with the text below, add the images, submit for review. The moderators
   may ask for changes; the add-on is published once approved.

## Name and tagline (from the manifest)

- **Name:** Doodle Music
- **Tagline:** Draw music with Grease Pencil, like McLaren's drawn sound
- **Tags:** Grease Pencil, Sequencer
- **Blender:** 5.3 and later

## Description

Doodle Music turns Grease Pencil drawings into music, in the spirit of Norman McLaren's and
Daphne Oram's *drawn sound*.

Add a *Musical Composition* (Shift+A → Doodle Music) and draw on its board:

- **Left to right is time**, bottom to top is pitch (one row per semitone, a keyboard on the
  side).
- **The material is the instrument**: recorded instruments (public domain, CC0), synths,
  acoustic and electronic drum kits, and a voice that sings or speaks the words you type.
- **Thickness, opacity, vertex colour and softness** shape volume, timbre and vibrato; filled
  shapes become chords or noise bands.
- **Hear strokes while you draw them**, play and record with a MIDI keyboard, use layers and
  groups with solo and mute, per-layer effects (space, colour, filter, clouds, rhythm, canon)
  and Blender modifiers.
- **Sound in the Timeline and Sequencer**: the composition plays with the scene, and the
  playhead follows the frame.
- **Export** WAV, MP3 and MIDI, import MIDI files as drawings, and exchange projects with the
  companion web app for iPad and browsers.

Everything is bundled: no internet access, no extra installs. The interface is in Italian for
now.

Source, manual and issues: <https://github.com/Cre-Pan/Grease-Pencil-to-Music>

## Images

- `docs/img/demo-web.gif` — drawing three strokes with three instruments, then playback (web
  app, same engine and instruments). The site accepts images and short videos; a 10–20 s
  screen recording of drawing on the board inside Blender would make the best first image.
- `docs/tavola.png` — the board in Blender.

The site also wants a square icon (at least 256×256): `docs/app/icon-512.png` works.

## Permissions (from the manifest)

- **Files:** Export audio, MIDI and web app projects, read bundled sounds

## Licences (from the manifest)

GPL-3.0-or-later for the code; CC0-1.0 for the recorded instruments; CC-BY-SA-4.0 for the
reverb rooms; MIT for the Chimera voice engine. Bundled wheels: `rtmidi2` (MIT) and
`wasmtime` (Apache-2.0).
