# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the installable extension zip.

    python tools/build_zip.py                    # one zip per manifest platform in dist/:
                                                 # grease_pencil_to_music-<version>-<platform>.zip
    python tools/build_zip.py --platform linux-x64 --out <dir>   # one platform (local tests)

Install in Blender: Edit > Preferences > Get Extensions > ▾ > Install from Disk.

Python wheels for the target platform (``wheels/<platform>/*.whl``, e.g. rtmidi2 for
MIDI keyboards) are bundled and listed in the manifest's ``wheels`` field.

The web app's recordings go in ``sounds/``: the recorded instruments (docs/app/samples,
CC0) and the reverb rooms (docs/app/rooms, CC BY-SA 4.0), with their licences.

``build.json`` in the zip (the date of the commit) lets the add-on update itself
(grease_pencil_to_music/updater.py); ``--store`` leaves it out, for extensions.blender.org.
``--feed`` also writes ``addon.json``, which the installed add-ons look for in the release.
"""

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "grease_pencil_to_music"
MANIFEST = "blender_manifest.toml"
WHEELS = ROOT / "wheels"
SOUNDS = {"samples": ROOT / "docs" / "app" / "samples", "rooms": ROOT / "docs" / "app" / "rooms"}


def read_manifest():
    text = (PACKAGE / MANIFEST).read_text(encoding="utf-8")
    version = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M).group(1)
    ident = re.search(r'^id\s*=\s*"([^"]+)"', text, re.M).group(1)
    platforms = re.search(r'^platforms\s*=\s*\[([^\]]*)\]', text, re.M).group(1)
    return text, ident, version, [p.strip().strip('"') for p in platforms.split(",") if p.strip()]


def commit_date():
    """When this version was committed, in seconds: a newer one replaces it."""
    out = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%ct"],
                         capture_output=True, text=True)
    return int(out.stdout) if out.returncode == 0 else int(time.time())


def write_feed(zips, out_dir, date):
    """addon.json: what the release has, for updater.fetch."""
    text, _ident, version, _platforms = read_manifest()
    blender = re.search(r'^blender_version_min\s*=\s*"([^"]+)"', text, re.M).group(1)
    files = {platform: {"name": path.name, "size": path.stat().st_size,
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
             for platform, path in zips.items()}
    target = out_dir / "addon.json"
    target.write_text(json.dumps({"date": date, "version": version, "files": files,
                                  "blender_min": [int(n) for n in blender.split(".")]},
                                 indent=1), encoding="utf-8")
    return target


def build(out_dir, platform=None, date=None):
    """``date``: that of the commit when None, 0 for a zip that does not update itself."""
    date = commit_date() if date is None else date
    text, ident, version, platforms = read_manifest()
    if platform:
        text = re.sub(r'^platforms\s*=\s*\[[^\]]*\]', f'platforms = ["{platform}"]', text,
                      flags=re.M)
        platforms = [platform]
    suffix = "-".join(p.replace("-", "_") for p in platforms)
    wheels = sorted(w for p in platforms for w in (WHEELS / p).glob("*.whl"))
    if wheels:
        listed = ", ".join(f'"./wheels/{w.name}"' for w in wheels)
        text = re.sub(r'^(platforms\s*=.*)$', rf'\1\n\nwheels = [{listed}]', text, count=1,
                      flags=re.M)
    if date:
        text = re.sub(r"^network = .*$",
                      'network = "New versions from GitHub, live link with Doodle on this PC"', text,
                      count=1, flags=re.M)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{ident}-{version}-{suffix}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(PACKAGE.rglob("*")):
            if path.is_dir() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            name = path.relative_to(PACKAGE).as_posix()
            if name == MANIFEST:
                archive.writestr(name, text)
            else:
                archive.write(path, name, compresslevel=9)
        if date:
            archive.writestr("build.json", json.dumps({"date": date}))
        for folder, source in SOUNDS.items():
            seen, aliases = {}, []
            for path in sorted(source.rglob("*")):
                if path.is_file() and path.suffix in (".mp3", ".txt"):
                    name = path.relative_to(source).as_posix()
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    if path.suffix == ".mp3" and digest in seen:
                        # The same recording under two instruments (cello and strings):
                        # stored once, samples.py reads the copy from its twin.
                        aliases.append(f"{name} {seen[digest]}")
                        continue
                    seen.setdefault(digest, name)
                    # Deflated too: the MP3 frames still shrink by about 5%.
                    archive.write(path, f"sounds/{folder}/{name}", zipfile.ZIP_DEFLATED, 9)
            if aliases:
                archive.writestr(f"sounds/{folder}/aliases.txt", "\n".join(aliases) + "\n",
                                 zipfile.ZIP_DEFLATED, 9)
        for wheel in wheels:
            archive.write(wheel, f"wheels/{wheel.name}")
        archive.write(ROOT / "LICENSE", "LICENSE")
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", help="build only this platform (e.g. linux-x64)")
    parser.add_argument("--out", type=pathlib.Path, default=ROOT / "dist")
    parser.add_argument("--store", action="store_true",
                        help="for extensions.blender.org: it does not update itself")
    parser.add_argument("--feed", action="store_true", help="also write addon.json")
    args = parser.parse_args(argv)
    date = 0 if args.store else commit_date()
    zips = {}
    # Blender Extensions takes one upload per platform: each zip carries only its own wheels.
    for platform in [args.platform] if args.platform else read_manifest()[3]:
        zips[platform] = build(args.out, platform, date)
        print(zips[platform])
    if args.feed:
        print(write_feed(zips, args.out, date))


if __name__ == "__main__":
    sys.exit(main())
