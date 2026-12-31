# SPDX-License-Identifier: GPL-3.0-or-later
"""What Doodle.exe carries, made from the repository: the site (docs/app) in one file, the icon
and the version.

    python windows/pack.py [folder]      # -> windows/build/{site.bin,app.ico,version.h}

The layout of site.bin is described in windows/src/site.h.
"""
import json
import pathlib
import struct
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = ROOT / "docs" / "app"
# for browsers and iPads only; version.json is always asked to the site
LEFT_OUT = {"sw.js", "version.json", "manifest.webmanifest", "icon-180.png", "icon-192.png", "icon-512.png", "icon-maskable.png"}


def pack(date):
    names = sorted(p.relative_to(APP).as_posix() for p in APP.rglob("*") if p.is_file())
    names = [n for n in names if n not in LEFT_OUT]
    paths = [n.encode("ascii") for n in names]
    at = 8 + 8 + 4 + sum(2 + len(p) + 8 for p in paths)
    head, body = [b"DOODLE1\n", struct.pack("<qI", date, len(names))], []
    for name, path in zip(names, paths):
        data = (APP / name).read_bytes()
        head.append(struct.pack("<H", len(path)) + path + struct.pack("<II", at, len(data)))
        body.append(data)
        at += len(data)
    return b"".join(head + body)


def icon(out):
    """The app's own icon, with the round corners that Windows does not add by itself."""
    from PIL import Image, ImageDraw
    sys.path.insert(0, str(ROOT / "tools"))
    import build_web
    images = []
    for size in (256, 128, 64, 48, 40, 32, 24, 20, 16):
        img = (build_web.icon if size >= 64 else build_web.small_icon)(size).convert("RGBA")
        mask = Image.new("L", (size * 8, size * 8))
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * 8 - 1, size * 8 - 1), size * 8 * 0.22, fill=255)
        img.putalpha(mask.resize((size, size), Image.LANCZOS))
        images.append(img)
    images[0].save(out, sizes=[i.size for i in images], append_images=images[1:])


def main():
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "windows" / "build"
    out.mkdir(parents=True, exist_ok=True)
    git = subprocess.run(["git", "log", "-1", "--format=%ct"], cwd=ROOT, capture_output=True, text=True, check=True)
    (out / "site.bin").write_bytes(pack(int(git.stdout)))
    (out / "date.txt").write_text(git.stdout.strip(), encoding="ascii")  # for Doodle.version (windows/src/update.h)
    icon(out / "app.ico")
    version = json.loads((ROOT / "web" / "version.json").read_text(encoding="utf-8"))["version"]
    numbers = (version.split(".") + ["0"] * 4)[:4]
    (out / "version.h").write_text(f'#define VERSION_NUMBERS {",".join(numbers)}\n#define VERSION_TEXT "{version}"\n', encoding="ascii")
    print(out / "site.bin", (out / "site.bin").stat().st_size, version)


if __name__ == "__main__":
    main()
