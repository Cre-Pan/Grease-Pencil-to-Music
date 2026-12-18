# SPDX-License-Identifier: GPL-3.0-or-later
"""The .doodle file: one composition with everything it uses, shared by the iPad app, the web
app and the add-on.

Pure module (no ``bpy``). A .doodle is a zip:

- ``cover.jpg`` (or ``cover.png``): the picture of the file, first and stored, so that the
  iPad's Files app can read it for the file's icon;
- ``doodle.json``: ``{"format": "doodle", "version": 1, "name", "bpm", "bars", "created",
  "modified", "project", "cover", "assets": [{"kind", "id", "path", ...}]}``;
- ``project.json``: the project as in the web app's .json files, without the sounds in base64;
- the files it uses: ``sounds/`` (your own instruments, mono 16-bit WAV), ``audio/`` (the audio
  tracks, stereo WAV), ``media/`` (pictures and videos of the board) and ``images/`` (the
  pictures of the Immagine nodes, referenced in the project as ``doodle:images/<name>``).

:func:`read` turns a .doodle into the .json text that :func:`web_project.parse` reads, and
:func:`write` writes the text of :func:`web_project.dump` as a .doodle.
"""

import base64
import io
import json
import re
import struct
import wave
import zipfile
import zlib
from datetime import datetime, timezone

import numpy as np

FORMAT = "doodle"
VERSION = 1
EXTENSION = ".doodle"
SAMPLE_RATE = 44100  # the web app's rate for its own sounds and audio tracks
APP = "Doodle Music"


class DoodleError(ValueError):
    """The file is not a .doodle (or a web project) that can be read."""


# --- WAV ---------------------------------------------------------------------------------

def wav_bytes(channels, rate=SAMPLE_RATE):
    """16-bit PCM WAV from a list of int16 arrays (one per channel)."""
    n = min(len(c) for c in channels)
    frames = np.stack([np.asarray(c[:n], dtype="<i2") for c in channels], axis=1)
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setnchannels(len(channels))
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(frames.tobytes())
    return out.getvalue()


def read_wav(data, rate=SAMPLE_RATE):
    """int16 channels of a WAV (8, 16, 24 or 32-bit PCM), at ``rate`` (linear resampling)."""
    try:
        with wave.open(io.BytesIO(data), "rb") as handle:
            nc, width, src_rate = handle.getnchannels(), handle.getsampwidth(), handle.getframerate()
            raw = handle.readframes(handle.getnframes())
    except (wave.Error, EOFError) as error:
        raise DoodleError(f"WAV non leggibile ({error})") from None
    if width == 2 and src_rate == rate:  # the app's own files: as they are
        pcm = np.frombuffer(raw[: len(raw) // (2 * nc) * 2 * nc], dtype="<i2").reshape(-1, nc)
        return [pcm[:, c].copy() for c in range(nc)]
    if width == 1:
        values = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128
    elif width == 2:
        values = np.frombuffer(raw[: len(raw) // 2 * 2], dtype="<i2").astype(np.float32) / 32768
    elif width == 3:
        b = np.frombuffer(raw[: len(raw) // 3 * 3], dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        values = ((b[:, 0] | b[:, 1] << 8 | b[:, 2] << 16) << 8 >> 8).astype(np.float32) / 8388608
    elif width == 4:
        values = np.frombuffer(raw[: len(raw) // 4 * 4], dtype="<i4").astype(np.float32) / 2147483648
    else:
        raise DoodleError("WAV con campioni di dimensione insolita")
    frames = values[: len(values) // nc * nc].reshape(-1, nc)
    if src_rate != rate and len(frames) > 1:
        n = max(1, int(round(len(frames) * rate / src_rate)))
        x = np.linspace(0, len(frames) - 1, n)
        frames = np.stack([np.interp(x, np.arange(len(frames)), frames[:, c]) for c in range(nc)], axis=1)
    return [(np.clip(frames[:, c], -1, 1) * 32767).astype("<i2") for c in range(nc)]


# --- cover -------------------------------------------------------------------------------

def png_bytes(rgb):
    """A PNG from an (h, w, 3) uint8 array."""
    h, w, _ = rgb.shape
    rows = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


# The web app's colours for its instrument families (light theme), by the first letters of the id.
_COLORS = [(0, 122, 255), (255, 149, 0), (52, 199, 89), (175, 82, 222), (255, 45, 85),
           (90, 200, 250), (255, 204, 0), (162, 132, 94)]


def cover_png(project_text, width=640, height=480):
    """The drawing of a web project as a cover: its strokes on the board (light theme)."""
    state = json.loads(project_text).get("state", {})
    img = np.full((height, width, 3), 255, dtype=np.uint8)
    beats = max(1, int(state.get("bars", 4)) * 4)
    low, rows = float(state.get("low", 48)), max(1, int(state.get("octaves", 3)) * 12 + 1)
    px, py = width * 0.05, height * 0.08
    w, h = width - 2 * px, height - 2 * py
    for i in range(1, beats // 4):  # the bars, faintly
        x = int(px + w * i / (beats // 4))
        img[int(py):int(py + h), x] = (232, 232, 237)
    layer_index = {layer.get("id"): i for i, layer in enumerate(state.get("layers", []))
                   if isinstance(layer, dict)}
    yy, xx = np.mgrid[0:height, 0:width]
    for stroke in state.get("strokes", []):
        pts = stroke.get("pts") if isinstance(stroke, dict) else None
        if not pts:
            continue
        color = np.array(_COLORS[layer_index.get(stroke.get("layer"), 0) % len(_COLORS)], dtype=np.float32)
        alpha = float(stroke.get("op", 1)) * 0.9
        pts = np.asarray([p[:3] for p in pts if len(p) >= 3], dtype=np.float32)
        if not len(pts):
            continue
        step = max(1, len(pts) // 60)
        pts = pts[::step]
        xs = px + pts[:, 0] / beats * w
        ys = py + h - (pts[:, 1] - low) / rows * h
        radius = np.maximum(1.4, pts[:, 2] / rows * h / 2)
        x0, x1 = int(max(0, xs.min() - radius.max() - 1)), int(min(width, xs.max() + radius.max() + 2))
        y0, y1 = int(max(0, ys.min() - radius.max() - 1)), int(min(height, ys.max() + radius.max() + 2))
        if x1 <= x0 or y1 <= y0:
            continue
        mask = np.zeros((y1 - y0, x1 - x0), dtype=bool)
        sx, sy = xx[y0:y1, x0:x1], yy[y0:y1, x0:x1]
        for k in range(len(xs)):  # discs along the line, and between them
            a, b = k, min(k + 1, len(xs) - 1)
            for t in np.linspace(0, 1, 4 if a != b else 1):
                cx, cy = xs[a] + (xs[b] - xs[a]) * t, ys[a] + (ys[b] - ys[a]) * t
                mask |= (sx - cx) ** 2 + (sy - cy) ** 2 <= radius[a] ** 2
        region = img[y0:y1, x0:x1].astype(np.float32)
        region[mask] = region[mask] * (1 - alpha) + color * alpha
        img[y0:y1, x0:x1] = region.astype(np.uint8)
    return png_bytes(img)


# --- read and write ----------------------------------------------------------------------

def is_doodle(path):
    return str(path).lower().endswith(EXTENSION) or (zipfile.is_zipfile(path) and _has_manifest(path))


def _has_manifest(path):
    try:
        with zipfile.ZipFile(path) as zf:
            return "doodle.json" in zf.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def read(path):
    """``(json_text, manifest)``: the project as the web app's .json text, its sounds inside in
    base64 (as :func:`web_project.parse` reads them); a .json file is returned as it is."""
    if not zipfile.is_zipfile(path):
        if str(path).lower().endswith(EXTENSION):
            raise DoodleError("non è un file .doodle")
        with open(path, encoding="utf-8") as handle:
            return handle.read(), {}
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if "doodle.json" not in names:
                raise DoodleError("manca doodle.json: non è un progetto Doodle Music")
            manifest = json.loads(zf.read("doodle.json").decode("utf-8"))
            project = manifest.get("project") or "project.json"
            if project not in names:
                raise DoodleError("manca project.json")
            data = json.loads(zf.read(project).decode("utf-8"))
            if not isinstance(data, dict):
                raise DoodleError("project.json non è un progetto")
            sounds = data.setdefault("sounds", {})
            audio = data.setdefault("audio", {})
            for asset in manifest.get("assets") or []:
                if not isinstance(asset, dict) or asset.get("path") not in names:
                    continue
                kind, ident = asset.get("kind"), str(asset.get("id", ""))
                if kind == "sound":
                    channels = read_wav(zf.read(asset["path"]))
                    mono = channels[0] if len(channels) == 1 else \
                        ((channels[0].astype(np.int32) + channels[1]) // 2).astype("<i2")
                    sounds[ident] = base64.b64encode(mono.tobytes()).decode("ascii")
                elif kind == "audio":
                    channels = read_wav(zf.read(asset["path"]))
                    audio[ident] = [base64.b64encode(c.tobytes()).decode("ascii")
                                    for c in (channels[0], channels[-1])]
    except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError, KeyError) as error:
        raise DoodleError(f"file .doodle rovinato ({error})") from None
    return json.dumps(data, ensure_ascii=False), manifest


def read_cover(path):
    """The cover's bytes and its extension ("jpg" or "png"), or ``(None, None)``."""
    try:
        with zipfile.ZipFile(path) as zf:
            manifest = json.loads(zf.read("doodle.json").decode("utf-8"))
            for name in (manifest.get("cover"), "cover.jpg", "cover.png"):
                if name and name in zf.namelist():
                    return zf.read(name), name.rsplit(".", 1)[-1].lower()
    except (OSError, zipfile.BadZipFile, KeyError, ValueError):
        pass
    return None, None


def _safe(ident, used):
    base = re.sub(r"[^A-Za-z0-9_-]+", "-", str(ident)).strip("-") or "file"
    name, k = base, 2
    while name in used:
        name, k = f"{base}-{k}", k + 1
    used.add(name)
    return name


def write(path, project_text, cover=None, created=None):
    """Write a .doodle from the web app's .json text (``web_project.dump``): its sounds and audio
    go out as WAV files. ``cover``: PNG or JPEG bytes (the drawing when ``None``)."""
    data = json.loads(project_text)
    state = data.get("state", data)
    sounds = data.pop("sounds", None) or {}
    audio = data.pop("audio", None) or {}
    data.setdefault("app", "grease-pencil-to-music-web")
    data.setdefault("version", 3)
    if "state" not in data:
        data = {"app": "grease-pencil-to-music-web", "version": 3, "state": state}
    used, files, assets = set(), [], []
    samples = {s.get("id"): s for s in state.get("samples", []) if isinstance(s, dict)}
    for ident, b64 in sounds.items():
        pcm = np.frombuffer(base64.b64decode(b64)[: len(base64.b64decode(b64)) // 2 * 2], dtype="<i2")
        path_in = f"sounds/{_safe(ident, used)}.wav"
        files.append((path_in, wav_bytes([pcm])))
        meta = samples.get(ident, {})
        assets.append({"kind": "sound", "id": ident, "path": path_in, "name": meta.get("name"),
                       "root": meta.get("root")})
    for ident, pair in audio.items():
        chans = [np.frombuffer(base64.b64decode(b)[: len(base64.b64decode(b)) // 2 * 2], dtype="<i2")
                 for b in (pair[0], pair[1] if len(pair) > 1 else pair[0])]
        path_in = f"audio/{_safe(ident, used)}.wav"
        files.append((path_in, wav_bytes(chans)))
        assets.append({"kind": "audio", "id": ident, "path": path_in})
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if cover is None:
        cover = cover_png(body)
    cover_name = "cover.jpg" if cover[:3] == b"\xff\xd8\xff" else "cover.png"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    manifest = {"format": FORMAT, "version": VERSION, "app": APP, "name": state.get("name"),
                "bpm": state.get("bpm"), "bars": state.get("bars"), "created": created or now,
                "modified": now, "project": "project.json", "cover": cover_name, "assets": assets}
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(cover_name, cover, compress_type=zipfile.ZIP_STORED)  # first and stored
        zf.writestr("doodle.json", json.dumps(manifest, ensure_ascii=False, indent=1),
                    compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("project.json", body, compress_type=zipfile.ZIP_DEFLATED)
        for name, blob in files:
            zf.writestr(name, blob, compress_type=zipfile.ZIP_STORED)
    return manifest
