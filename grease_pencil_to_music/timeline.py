# SPDX-License-Identifier: GPL-3.0-or-later
"""Sound drawn in the Timeline / Dope Sheet, with a header button (music note,
next to Overlays) that chooses what to show.

Sources: everything (every sound of the Sequencer, on any channel, the
Speakers and the compositions with their notes), the active composition, all
compositions, one composition, the mix of the Video Sequencer, one Sequencer
channel, Speaker objects. Plain audio and compositions get their own colors. Layers:
waveform (peaks, filled, outline, RMS), note blocks (MIDI) and pitch curves
of optical strokes.

Approach inspired by "Timeline Audio Visualizer" (OwOpq, GPL-3.0): a
``POST_PIXEL`` draw handler on the Dope Sheet window region that converts
frames to pixels through ``region.view2d``.
"""

import os

import bpy
import numpy as np
from bpy.app.handlers import persistent

_handles = []
_reported = [False]
_file_cache = {}  # (path, mtime, size) -> (peaks, rate), or None if unreadable
PEAK_RATE = 100  # peaks per second for sound files


# --- Pure geometry (unit tested) ---------------------------------------------------

def build_wave(segments, frame_min, frame_max, fps, bins_per_frame=4):
    """Sum the amplitude of several sounds on a common frame grid.

    ``segments``: dicts with ``start`` (timeline frame of the sound start),
    ``peaks`` (amplitudes 0..1), ``rate`` (peaks per second), ``frame_from``,
    ``frame_to`` (visible part) and ``gain``. Returns ``(frames, amplitude)``.
    """
    if frame_max <= frame_min or not segments:
        return np.zeros(0), np.zeros(0)
    count = int(min(max((frame_max - frame_min) * bins_per_frame, 2), 20000))
    frames = np.linspace(frame_min, frame_max, count)
    total = np.zeros(count)
    for seg in segments:
        peaks = seg["peaks"]
        if not len(peaks):
            continue
        t = (frames - seg["start"]) / fps * seg["rate"]
        inside = (frames >= seg["frame_from"]) & (frames <= seg["frame_to"]) & (t >= 0) & (
            t <= len(peaks) - 1)
        if np.any(inside):
            total[inside] += np.interp(t[inside], np.arange(len(peaks)), peaks) * seg.get(
                "gain", 1.0)
    return frames, np.clip(total, 0.0, 1.0)


def wave_geometry(x, amplitude, y0, y1, style):
    """Return ``(primitive, vertices)`` lists to draw the waveform."""
    if len(x) < 2 or style == "NONE":
        return []
    center = (y0 + y1) / 2.0
    if style == "RMS":
        window = 9
        squared = np.convolve(amplitude ** 2, np.ones(window) / window, mode="same")
        amplitude = np.sqrt(squared)
    half = (y1 - y0) / 2.0 * amplitude
    top = np.stack((x, center + half), axis=1)
    bottom = np.stack((x, center - half), axis=1)
    if style == "PEAKS":
        lines = np.empty((len(x) * 2, 2))
        lines[0::2], lines[1::2] = bottom, top
        return [("LINES", lines.astype(np.float32), 1.0)]
    quads = []
    if style in ("FILLED", "RMS"):
        a, b, c, d = bottom[:-1], top[:-1], top[1:], bottom[1:]
        tris = np.stack((a, b, c, a, c, d), axis=1).reshape(-1, 2)
        quads.append(("TRIS", tris.astype(np.float32), 0.45 if style == "RMS" else 1.0))
    if style in ("OUTLINE", "RMS"):
        def segments(poly):
            out = np.empty(((len(poly) - 1) * 2, 2))
            out[0::2], out[1::2] = poly[:-1], poly[1:]
            return out
        lines = np.concatenate((segments(top), segments(bottom)))
        quads.append(("LINES", lines.astype(np.float32), 1.0))
    return quads


def _rects(xa, ya, xb, yb):
    """Two triangles per rectangle: ``(6 * n, 2)`` float32 vertices."""
    corners = np.stack((np.stack((xa, ya), 1), np.stack((xb, ya), 1), np.stack((xb, yb), 1),
                        np.stack((xa, ya), 1), np.stack((xb, yb), 1), np.stack((xa, yb), 1)),
                       axis=1)
    return corners.reshape(-1, 2).astype(np.float32)


VELOCITY_LEVELS = 4  # note blocks get 4 strengths of color: soft notes are paler
ATTACK_PIXELS = 3.0  # the bright mark where a note starts (repeated notes stay apart)


def _rgb(color):
    return tuple(round(float(c), 3) for c in tuple(color)[:3])


def _lighter(rgb, amount=0.45):
    return tuple(round(c + (1.0 - c) * amount, 3) for c in rgb)


def is_drum(note):
    """True for a hit of an unpitched percussion: its 7th field is its lane key."""
    return len(note) > 6 and note[6] is not None


def pitch_range(data, skip_drums=False):
    """``(low, high)`` rows of the overlay: the board's (widened to the notes outside
    it), or with ``fit`` (beat: drums on any MIDI note) only the rows of the notes that
    are there, so that the blocks are not thin lines. ``skip_drums``: the percussion
    hits have their own row (:func:`split_band`) and do not count."""
    low, high = data["low"], data["high"]
    pitches = [note[2] for note in data.get("notes") or ()
               if not (skip_drums and is_drum(note))]
    if pitches and data.get("fit"):
        low, high = max(min(pitches) - 1, 0), min(max(pitches) + 1, 127)
    elif pitches:  # notes moved off the board (canon, harmony, Trasponi) stay visible
        low, high = min(low, min(pitches)), max(high, max(pitches))
    return low, max(high, low + 1)


# --- The percussion row (0.0.59) ------------------------------------------------------
# Percussion hits get a row of their own at the bottom of the overlay, one thin lane per
# sound (kick at the bottom, cymbals at the top, in General MIDI order), so that a drum
# part does not get mixed with the melody nor stretch its rows.
DRUM_GAP = 3.0  # pixels between the percussion row and the notes above it
DRUM_LANE = 7.0  # pixels per lane when there is room
DRUM_MIN = 10.0  # the row is never thinner than this...
DRUM_SHARE = 0.4  # ...nor taller than this share of the overlay
DRUM_HIT_PIXELS = 3.0  # a short hit is still a visible block


def drum_lanes(datas):
    """``{lane key: index}`` (0 = bottom) of the percussion hits of several
    compositions, so that they share the lanes of one row."""
    keys = set()
    for data in datas:
        keys.update(tuple(note[6]) for note in data.get("notes") or () if is_drum(note))
    return {key: index for index, key in enumerate(sorted(keys))}


def split_band(y0, y1, lane_count):
    """``((y0, y1) of the notes, (y0, y1) of the percussion row or None)``: the row
    takes the bottom of the overlay band."""
    if not lane_count:
        return (y0, y1), None
    height = y1 - y0
    strip = min(max(lane_count * DRUM_LANE, DRUM_MIN), height * DRUM_SHARE)
    gap = min(DRUM_GAP, height * 0.05)
    return (y0 + strip + gap, y1), (y0, y0 + strip)


def note_geometry(data, start_frame, fps, to_x, width, y0, y1, show_notes=True,
                  show_curves=True, color_of=None, drums=None):
    """Note blocks and pitch curves of one composition (vectorized).

    ``data["notes"]``: ``(start, end, pitch, color[, layer[, velocity[, lane]]])`` in
    seconds (``lane``: the key of a percussion hit, None for a note);
    ``data["curves"]``: ``(start, pitch curve, color[, layer])``. ``color_of(layer)``
    gives the RGB of a layer (its color in the Sequencer) or None to keep the
    instrument's color. ``drums``: ``(y0, y1, {lane key: index})`` of the percussion
    row (:func:`split_band`, :func:`drum_lanes`); without it the hits stay on the rows
    of their pitch. Returns ``[(primitive, vertices, rgb, weight, line width)]``:
    the blocks (``TRIS``, paler for soft notes), a light mark where each note starts
    and the curves (``LINES``)."""
    out = []
    low, high = pitch_range(data, skip_drums=drums is not None)
    span = max(high - low + 1, 1)
    row = (y1 - y0) / span
    thickness = max(row * 0.82 if row >= 5.0 else row, 2.0)
    colors = {}

    def color(default, layer):
        key = (layer, tuple(default)[:3])
        found = colors.get(key)
        if found is None:
            custom = color_of(layer) if color_of is not None and layer else None
            found = colors[key] = _rgb(custom if custom is not None else default)
        return found

    notes = data.get("notes") or ()
    if show_notes and len(notes):
        count = len(notes)
        starts = np.fromiter((n[0] for n in notes), np.float64, count)
        ends = np.fromiter((n[1] for n in notes), np.float64, count)
        pitches = np.fromiter((n[2] for n in notes), np.float64, count)
        velocity = np.fromiter((n[5] if len(n) > 5 else 100 for n in notes), np.float64,
                               count)
        rgbs = [color(n[3], n[4] if len(n) > 4 else "") for n in notes]
        xa = np.asarray(to_x(start_frame + starts * fps), dtype=np.float64)
        xb = np.asarray(to_x(start_frame + ends * fps), dtype=np.float64)
        visible = (xb >= 0) & (xa <= width)
        xb = np.maximum(xb, xa + 2.0)
        ya = y0 + (pitches - low) * row + (row - thickness) / 2.0
        yb = ya + thickness
        tall = np.full(count, thickness)
        drum = np.zeros(count, dtype=bool)
        if drums is not None:
            dy0, dy1, lanes = drums
            drum = np.fromiter((is_drum(n) for n in notes), bool, count)
            if np.any(drum):
                lane = np.fromiter((lanes.get(tuple(n[6]), 0) if is_drum(n) else 0
                                    for n in notes), np.float64, count)
                lane_row = (dy1 - dy0) / max(len(lanes), 1)
                lane_thick = max(lane_row * 0.8 if lane_row >= 5.0 else lane_row, 2.0)
                ya = np.where(drum, dy0 + lane * lane_row + (lane_row - lane_thick) / 2.0, ya)
                yb = np.where(drum, ya + lane_thick, yb)
                tall = np.where(drum, lane_thick, tall)
                xb = np.where(drum, np.maximum(xb, xa + DRUM_HIT_PIXELS), xb)
        visible &= drum | ((pitches >= low) & (pitches <= high))
        level = np.clip(np.ceil(velocity / 127.0 * VELOCITY_LEVELS), 1, VELOCITY_LEVELS)
        palette = sorted(set(rgbs))
        position = {rgb: k for k, rgb in enumerate(palette)}
        index = np.fromiter((position[c] for c in rgbs), np.int64, len(rgbs))
        mark = np.minimum(xa + ATTACK_PIXELS, xb)
        for k, rgb in enumerate(palette):
            for lv in range(1, VELOCITY_LEVELS + 1):
                pick = visible & (index == k) & (level == lv)
                if np.any(pick):
                    out.append(("TRIS", _rects(xa[pick], ya[pick], xb[pick], yb[pick]), rgb,
                                0.45 + 0.55 * lv / VELOCITY_LEVELS, 1.0))
            pick = visible & (index == k) & (xb - xa >= 6.0) & (tall >= 3.0)
            if np.any(pick):
                out.append(("TRIS", _rects(xa[pick], ya[pick], mark[pick], yb[pick]),
                            _lighter(rgb), 1.0, 1.0))
    if show_curves:
        rate = data.get("curve_rate", 50.0)
        lines = {}
        for curve in data.get("curves", ()):
            start, pitch = curve[0], np.asarray(curve[1], dtype=np.float64)
            if len(pitch) < 2:
                continue
            xs = np.asarray(to_x(start_frame + (start + np.arange(len(pitch)) / rate) * fps))
            if xs[-1] < 0 or xs[0] > width:
                continue
            ys = y0 + (pitch - low + 0.5) * row
            poly = np.stack((xs, ys), axis=1)
            seg = np.empty(((len(poly) - 1) * 2, 2))
            seg[0::2], seg[1::2] = poly[:-1], poly[1:]
            rgb = color(curve[2], curve[3] if len(curve) > 3 else "")
            lines.setdefault(rgb, []).append(seg)
        for rgb, segments in lines.items():
            out.append(("LINES", np.concatenate(segments).astype(np.float32), rgb, 1.0, 2.0))
    return out


def drum_row_geometry(strip, width, rgb, alpha):
    """The percussion row's band: a faint background and a line above it, so that it
    reads as a row of its own. ``[(primitive, vertices, rgba)]``."""
    dy0, dy1 = strip
    top = dy1 + 1.0
    background = _rects(np.array([0.0]), np.array([dy0]), np.array([float(width)]),
                        np.array([dy1]))
    line = np.array([[0.0, top], [float(width), top]], dtype=np.float32)
    rgb = tuple(rgb)[:3]
    return [("TRIS", background, (*rgb, 0.08 * alpha)), ("LINES", line, (*rgb, 0.45 * alpha))]


# --- The lyrics row (0.0.60) -------------------------------------------------------------
# The words of the Voce get a row of their own at the top of the overlay, like subtitles:
# a block per sung syllable (or spoken phrase), over the notes that sing it.
LYRIC_ROW = 17.0  # pixels (at UI scale 1)
LYRIC_GAP = 3.0  # pixels between the row and the notes under it
LYRIC_MIN_BAND = 44.0  # a shorter overlay has no room for words
LYRIC_FONT = 11.0  # points (at UI scale 1)
LYRIC_PAD = 3.0  # pixels of block around its text
ELLIPSIS = "…"


def split_lyrics(y0, y1, has_lyrics, scale=1.0):
    """``((y0, y1) of the notes, (y0, y1) of the lyrics row or None)``: the row takes the
    top of the overlay band (the percussion row the bottom, :func:`split_band`)."""
    if not has_lyrics or y1 - y0 < LYRIC_MIN_BAND * scale:
        return (y0, y1), None
    row = LYRIC_ROW * scale
    return (y0, y1 - row - LYRIC_GAP * scale), (y1 - row, y1)


def fit_text(text, room, measure):
    """``text`` cut (with an ellipsis) to ``room`` pixels wide; "" when not even its first
    letter fits. ``measure(text)`` gives the width of a text in pixels."""
    if room <= 0 or not text:
        return ""
    if measure(text) <= room:
        return text
    low, high = 0, len(text)  # longest prefix that fits with the ellipsis
    while low < high:
        middle = (low + high + 1) // 2
        if measure(text[:middle] + ELLIPSIS) <= room:
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip() + ELLIPSIS if low else ""


def lyric_geometry(lyrics, start_frame, fps, to_x, width, ly0, ly1, measure, color_of=None):
    """Blocks and labels of the words of one composition.

    ``lyrics``: ``(start, end, text, color[, layer])`` in seconds (engine.timeline_lyrics).
    Returns ``(blocks, labels)``: ``[(TRIS vertices, rgb)]`` and ``[(x, y, text)]`` of the
    texts that fit their block (cut with an ellipsis when they don't all fit)."""
    blocks, labels = [], []
    if not lyrics:
        return blocks, labels
    by_color = {}
    pad = LYRIC_PAD
    for item in lyrics:
        start, end, text, rgb = item[0], item[1], item[2], item[3]
        layer = item[4] if len(item) > 4 else ""
        xa = float(to_x(start_frame + start * fps))
        xb = float(to_x(start_frame + end * fps))
        if xb < 0 or xa > width:
            continue
        xb = max(xb - 1.0, xa + 2.0)  # a pixel apart: one block per syllable
        custom = color_of(layer) if color_of is not None and layer else None
        rgb = _rgb(custom if custom is not None else rgb)
        by_color.setdefault(rgb, []).append((xa, xb))
        # the text stays inside the visible part of its block (a long block scrolled in)
        left, right = max(xa, 0.0) + pad, min(xb, float(width)) - pad
        shown = fit_text(text, right - left, measure)
        if shown:
            labels.append((left, ly0 + (ly1 - ly0) * 0.28, shown))
    for rgb, spans in by_color.items():
        xs = np.array(spans, dtype=np.float64)
        blocks.append((_rects(xs[:, 0], np.full(len(xs), ly0), xs[:, 1], np.full(len(xs), ly1)),
                       rgb))
    return blocks, labels


# --- Sources -----------------------------------------------------------------------

def _peaks_of(sound):
    """``(peaks, rate)`` of an ``aud.Sound`` (loudest channel)."""
    rate = int(sound.specs[0])
    data = np.abs(sound.data())
    mono = data.max(axis=1) if data.ndim == 2 else data
    hop = max(1, rate // PEAK_RATE)
    usable = len(mono) // hop * hop
    peaks = mono[:usable].reshape(-1, hop).max(axis=1) if usable else np.zeros(0)
    return peaks.astype(np.float32), PEAK_RATE


def _remember(key, value):
    if len(_file_cache) > 64:
        _file_cache.clear()
    _file_cache[key] = value
    return value


def file_peaks(path):
    """Peaks (0..1, PEAK_RATE per second) of a sound file, cached.

    Unreadable files are cached too, so a broken path is not decoded again
    at every redraw."""
    try:
        stat = os.stat(path)
    except OSError:
        return None
    key = (path, stat.st_mtime, stat.st_size)
    if key in _file_cache:
        return _file_cache[key]
    import aud
    try:
        found = _peaks_of(aud.Sound(path))
    except Exception:
        found = None
    return _remember(key, found)


def sound_peaks(sound):
    """Peaks of a Blender sound datablock: from its file, or from memory when
    it is packed in the .blend (or the file is missing)."""
    if sound is None:
        return None
    if sound.packed_file is None:
        path = bpy.path.abspath(sound.filepath, library=sound.library)
        found = file_peaks(path)
        if found is not None:
            return found
        if os.path.exists(path):
            return None  # the file exists but cannot be decoded
    key = ("packed", sound.name_full,
           sound.packed_file.size if sound.packed_file is not None else 0)
    if key in _file_cache:
        return _file_cache[key]
    found = None
    try:
        if sound.packed_file is not None:
            found = _packed_peaks(sound)
        elif sound.factory is not None:
            found = _peaks_of(sound.factory)
    except Exception:
        found = None
    return _remember(key, found)


def _packed_peaks(sound):
    """aud reads files only: decode the packed bytes from a temporary copy."""
    import tempfile
    import aud
    ext = os.path.splitext(sound.filepath)[1] or ".wav"
    handle, path = tempfile.mkstemp(suffix=ext, prefix="gp2m_peaks_")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(sound.packed_file.data)
        return _peaks_of(aud.Sound(path))
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _is_composition_strip(strip):
    from .engine import STRIP_PREFIX
    return strip.name.startswith(STRIP_PREFIX)


def _strip_segments(scene, channel=None, skip_compositions=False):
    """Every audible sound strip of the Sequencer (on any channel, or one)."""
    editor = scene.sequence_editor
    if editor is None:
        return []
    segments = []
    for strip in editor.strips_all:
        if strip.type != "SOUND" or strip.mute or strip.sound is None:
            continue
        # Inside a meta-clip: the meta's channel and mute count (a composition's layers).
        top, hidden = strip, False
        while top.parent_meta() is not None:
            top = top.parent_meta()
            hidden = hidden or top.mute
        if hidden:
            continue
        if channel is not None and top.channel != channel:
            continue
        if skip_compositions and _is_composition_strip(strip):
            continue
        channel_data = editor.channels[top.channel] if top.channel < len(
            editor.channels) else None
        if channel_data is not None and channel_data.mute:
            continue
        found = sound_peaks(strip.sound)
        if found is None:
            continue
        peaks, rate = found
        segments.append({"start": strip.content_start, "peaks": peaks, "rate": rate,
                         "frame_from": strip.left_handle, "frame_to": strip.right_handle,
                         "gain": float(strip.volume)})
    return segments


def _speaker_segments(scene):
    segments = []
    for obj in scene.objects:
        if obj.type != "SPEAKER" or obj.data.muted or obj.animation_data is None:
            continue
        for track in obj.animation_data.nla_tracks:
            if track.mute:
                continue
            for strip in track.strips:
                if strip.type != "SOUND" or strip.mute:
                    continue
                found = sound_peaks(obj.data.sound)
                if found is None:
                    continue
                peaks, rate = found
                segments.append({"start": strip.frame_start, "peaks": peaks, "rate": rate,
                                 "frame_from": strip.frame_start, "frame_to": strip.frame_end,
                                 "gain": float(obj.data.volume)})
    return segments


def _composition_items(context, settings):
    from . import engine
    from .operators import active_composition
    scene = context.scene
    if settings.source == "PICK":
        candidates = [settings.composition] if settings.composition else []
    elif settings.source == "ACTIVE" and active_composition(context) is not None:
        candidates = [active_composition(context)]
    else:
        candidates = engine.scene_compositions(scene)
    items = []
    fps = scene.render.fps / scene.render.fps_base
    for obj in candidates:
        st = engine.state(obj)
        data = st.get("timeline")
        if not data or obj.gp2m.mute:
            continue
        start = scene.frame_start + st.get("offset_frames", 0)
        items.append((data, start, start + data["length"] * fps, obj))
    return items


def _composition_segments(items):
    return [{"start": start, "peaks": data["peaks"], "rate": data["rate"],
             "frame_from": start, "frame_to": end} for data, start, end, _obj in items
            if data.get("peaks") is not None]


def strip_rgb(tag):
    """RGB of a Sequencer color tag (``COLOR_01``...) in the current theme, or None."""
    if not tag or tag == "NONE":
        return None
    try:
        index = int(tag.rsplit("_", 1)[1]) - 1
        theme = bpy.context.preferences.themes[0]
        return tuple(theme.strip_color[index].color)
    except (ValueError, IndexError, AttributeError):
        return None


def layer_colors(obj):
    """``color_of(layer name)`` for :func:`note_geometry`: the color of the layer (the
    one of its clip in the Sequencer), or of its nearest group with one; None when
    neither has a color (the instrument's color stays)."""
    from . import props
    gp = obj.data
    cache = {}

    def color_of(name):
        if name in cache:
            return cache[name]
        found = None
        node = gp.layers.get(name)
        while node is not None and found is None:
            item = props.find_layer_settings(gp, node.name)
            found = strip_rgb(item.color) if item is not None else None
            node = getattr(node, "parent_group", None)
        cache[name] = found
        return found
    return color_of


def collect(context, settings):
    """``(audio segments, composition segments, composition items)`` for the
    chosen source. Audio is every other sound (Sequencer, Speakers)."""
    scene = context.scene
    source = settings.source
    if source == "EVERYTHING":
        items = _composition_items(context, settings)
        audio = _strip_segments(scene, skip_compositions=True) + _speaker_segments(scene)
        return audio, _composition_segments(items), items
    if source == "VSE_MIX":
        return _strip_segments(scene), [], []
    if source == "VSE_CHANNEL":
        return _strip_segments(scene, settings.channel), [], []
    if source == "SPEAKERS":
        return _speaker_segments(scene), [], []
    items = _composition_items(context, settings)
    return [], _composition_segments(items), items


# --- Drawing -----------------------------------------------------------------------

# The overlay is redrawn at every frame of the playback, by every Timeline and
# Dope Sheet. Collecting the sounds (one ``os.stat`` per strip) and rebuilding
# the GPU batches each time is wasted work: the sounds are collected again only
# when something changed (``_version``), and the batches only when the view or
# the settings changed too.
_version = [0]
_collected = {}  # (version, scene, settings) -> collect() result
_batches = {}  # region pointer -> (key, [(primitive, batch, rgba, line width)])
_shaders = {}
MIN_WIDTH = 16  # pixels: narrower regions (a Timeline squeezed sideways) draw nothing
MIN_HEIGHT = 12  # pixels: a Timeline collapsed to its header has no room for a wave
_CACHE_SIZE = 16


def invalidate(*_args):
    """Something that the overlay shows may have changed: collect it again."""
    _version[0] += 1
    _collected.clear()


def wave_band(height, fraction):
    """``(y0, y1)`` of the overlay in a region ``height`` pixels tall, or None
    when the region is too short to show anything (collapsed Timeline).

    The band leaves room for the frame numbers at the top of tall regions and
    always stays inside the region, also when the Timeline is only a few rows
    high."""
    if height < MIN_HEIGHT:
        return None
    margin = 32.0 if height >= 80 else height * 0.25
    y0 = min(6.0, height * 0.1)
    usable = max(height - margin - y0, 2.0)
    return y0, y0 + max(usable * fraction, min(8.0, usable))


def _settings_key(settings):
    composition = settings.composition.name_full if settings.composition else ""
    return (settings.source, composition, settings.channel, settings.wave_style,
            tuple(settings.audio_color), tuple(settings.wave_color), settings.show_notes,
            settings.show_optical, round(settings.height, 4), round(settings.opacity, 4),
            settings.color_by_layer, getattr(settings, "show_lyrics", True))


def _collect_cached(context, scene, settings, skey):
    active = getattr(context, "active_object", None)
    key = (_version[0], scene.as_pointer(), skey,
           active.name_full if active is not None and settings.source == "ACTIVE" else "")
    found = _collected.get(key)
    if found is None:
        if len(_collected) > _CACHE_SIZE:
            _collected.clear()
        found = _collected[key] = collect(context, settings)
    return found


def _shader(name):
    import gpu
    shader = _shaders.get(name)
    if shader is None:
        shader = _shaders[name] = gpu.shader.from_builtin(name)
    return shader


def _build(context, scene, settings, skey, region, view):
    """Batches to draw: ``[(primitive, batch, rgba, line width)]``, primitive
    "TRIS" or "LINES"."""
    from gpu_extras.batch import batch_for_shader
    audio, composed, items = _collect_cached(context, scene, settings, skey)
    if not audio and not composed and not items:
        return []
    fps, x0, ppf, frame_min, frame_max, y0, y1 = view
    alpha = settings.opacity
    fill = _shader("UNIFORM_COLOR")
    poly = _shader("POLYLINE_UNIFORM_COLOR")
    out = []

    def to_x(frames):
        return x0 + np.asarray(frames) * ppf

    def add(primitive, vertices, rgba, width=1.0):
        if not len(vertices):
            return
        shader = fill if primitive == "TRIS" else poly
        out.append((primitive, batch_for_shader(shader, primitive, {"pos": vertices}),
                    rgba, width))

    # The words of the Voce take the top of the band (the wave and the notes go under).
    show_lyrics = getattr(settings, "show_lyrics", True)
    scale = _ui_scale(context)
    (y0, y1), row = split_lyrics(y0, y1, show_lyrics and any(
        data.get("lyrics") for data, *_rest in items), scale)
    bins = max(1.0, min(4.0, ppf))
    for segments, color in ((audio, settings.audio_color), (composed, settings.wave_color)):
        if not segments:
            continue
        frames, amplitude = build_wave(segments, frame_min, frame_max, fps, bins_per_frame=bins)
        for primitive, vertices, weight in wave_geometry(
                to_x(frames), amplitude, y0, y1, settings.wave_style):
            add(primitive, vertices, (*color, 0.35 * alpha * weight))

    if row is not None:
        measure = _measure(LYRIC_FONT * scale)
        for data, start, _end, obj in items:
            color_of = layer_colors(obj) if settings.color_by_layer else None
            blocks, labels = lyric_geometry(data.get("lyrics"), start, fps, to_x,
                                            region.width, row[0], row[1], measure, color_of)
            for vertices, rgb in blocks:
                add("TRIS", vertices, (*rgb, 0.55 * alpha))
            for x, y, text in labels:
                out.append(("TEXT", (x, y, text, LYRIC_FONT * scale), (1.0, 1.0, 1.0, alpha),
                            1.0))
    lanes = drum_lanes(data for data, *_rest in items) if settings.show_notes else {}
    (ny0, ny1), strip = split_band(y0, y1, len(lanes))
    drums = None
    if strip is not None:
        drums = (strip[0], strip[1], lanes)
        for primitive, vertices, rgba in drum_row_geometry(strip, region.width,
                                                           settings.wave_color, alpha):
            add(primitive, vertices, rgba)
    for data, start, _end, obj in items:
        color_of = layer_colors(obj) if settings.color_by_layer else None
        for primitive, vertices, rgb, weight, width in note_geometry(
                data, start, fps, to_x, region.width, ny0, ny1, settings.show_notes,
                settings.show_optical, color_of, drums):
            add(primitive, vertices, (*rgb, alpha * weight), width)
    return out


def _ui_scale(context):
    try:
        return float(context.preferences.system.ui_scale)
    except AttributeError:
        return 1.0


def _measure(size):
    """``measure(text)``: its width in pixels in the overlay's font at ``size``."""
    import blf
    widths = {}

    def measure(text):
        found = widths.get(text)
        if found is None:
            blf.size(0, size)
            found = widths[text] = blf.dimensions(0, text)[0]
        return found
    return measure


def _draw_text(item, rgba):
    import blf
    x, y, text, size = item
    blf.size(0, size)
    blf.color(0, *rgba)
    blf.position(0, x, y, 0)
    blf.draw(0, text)


def _draw():
    draw_overlay(bpy.context)


def draw_overlay(context):
    """Draw handler body. Returns what was done, for the tests: None (nothing
    to draw: no region, a region squeezed to a thin bar, overlay off...) or the
    number of batches drawn."""
    try:
        scene = context.scene
        if scene is None:
            return
        settings = getattr(scene, "gp2m_timeline", None)
        if settings is None or not settings.enabled:
            return
        region = context.region
        if region is None or region.type != "WINDOW" or region.view2d is None:
            return
        width, height = region.width, region.height
        if width < MIN_WIDTH:
            return
        band = wave_band(height, settings.height)
        if band is None:
            return  # collapsed to a thin bar: nothing would be visible
        y0, y1 = band

        fps = scene.render.fps / scene.render.fps_base
        view2d = region.view2d
        x0 = view2d.view_to_region(0.0, 0.0, clip=False)[0]
        x100 = view2d.view_to_region(100.0, 0.0, clip=False)[0]
        ppf = (x100 - x0) / 100.0
        if ppf <= 0 or fps <= 0:
            return
        frame_min = view2d.region_to_view(0, 0)[0]
        frame_max = view2d.region_to_view(width, 0)[0]
        if frame_max <= frame_min:
            return

        skey = _settings_key(settings)
        view = (fps, x0, ppf, frame_min, frame_max, y0, y1)
        key = (_version[0], scene.as_pointer(), skey, width, height,
               round(x0, 2), round(ppf, 6))
        pointer = region.as_pointer()
        cached = _batches.get(pointer)
        if cached is None or cached[0] != key:
            if len(_batches) > _CACHE_SIZE:
                _batches.clear()
            cached = _batches[pointer] = (key, _build(context, scene, settings, skey,
                                                      region, view))
        draws = cached[1]
        if not draws:
            return 0

        import gpu
        gpu.state.blend_set("ALPHA")
        try:
            viewport = (float(width), float(height))
            for primitive, batch, rgba, line_width in draws:
                if primitive == "TEXT":  # a word of the Voce (blf: not a batch)
                    _draw_text(batch, rgba)
                    continue
                if primitive == "TRIS":
                    shader = _shader("UNIFORM_COLOR")
                else:  # wide lines also on Vulkan and Metal, where line_width_set is ignored
                    shader = _shader("POLYLINE_UNIFORM_COLOR")
                    shader.uniform_float("viewportSize", viewport)
                    shader.uniform_float("lineWidth", line_width)
                shader.uniform_float("color", rgba)
                batch.draw(shader)
        finally:
            gpu.state.blend_set("NONE")
        return len(draws)
    except Exception as error:  # never break Blender's drawing
        if not _reported[0]:
            _reported[0] = True
            print(f"[Doodle Music] timeline draw failed: {error!r}")


def tag_redraw():
    """Collect the sounds again and redraw every Timeline / Dope Sheet (if any)."""
    invalidate()
    wm = getattr(bpy.context, "window_manager", None)
    if wm is None:
        return
    for window in wm.windows:
        screen = window.screen
        if screen is None:
            continue
        for area in screen.areas:
            if area.type == "DOPESHEET_EDITOR":
                area.tag_redraw()


# --- Header button and popover ----------------------------------------------------------

class GP2M_PT_timeline(bpy.types.Panel):
    bl_space_type = "DOPESHEET_EDITOR"
    bl_region_type = "HEADER"
    bl_label = "Suono nella Timeline"
    bl_ui_units_x = 12

    def draw(self, context):
        settings = context.scene.gp2m_timeline
        layout = self.layout
        layout.label(text="Suono nella Timeline", icon="FILE_SOUND")
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column()
        col.active = settings.enabled
        col.prop(settings, "source")
        if settings.source == "PICK":
            col.prop(settings, "composition")
        elif settings.source == "VSE_CHANNEL":
            col.prop(settings, "channel")
        col.separator()
        col.prop(settings, "wave_style")
        if settings.source in ("EVERYTHING", "VSE_MIX", "VSE_CHANNEL", "SPEAKERS"):
            col.prop(settings, "audio_color")
        if settings.source not in ("VSE_MIX", "VSE_CHANNEL", "SPEAKERS"):
            col.prop(settings, "wave_color")
        sub = col.column(heading="Mostra")
        sub.active = settings.source in ("EVERYTHING", "ACTIVE", "ALL", "PICK")
        sub.prop(settings, "show_notes")
        sub.prop(settings, "show_optical")
        sub.prop(settings, "show_lyrics")
        sub.prop(settings, "color_by_layer")
        col.separator()
        col.prop(settings, "height", slider=True)
        col.prop(settings, "opacity", slider=True)


def draw_header_button(self, context):
    scene = context.scene
    if scene is None or not hasattr(scene, "gp2m_timeline"):
        return
    row = self.layout.row(align=False)
    row.prop(scene.gp2m_timeline, "enabled", text="", icon="FILE_SOUND")
    row.popover(panel="GP2M_PT_timeline", text="")


classes = (GP2M_PT_timeline,)


@persistent
def _on_change(*_args):
    invalidate()


_HANDLERS = (
    bpy.app.handlers.depsgraph_update_post,  # strips moved, muted, sounds loaded...
    bpy.app.handlers.load_post,
    bpy.app.handlers.undo_post,
    bpy.app.handlers.redo_post,
)


def _clear_caches():
    invalidate()
    _batches.clear()
    _shaders.clear()


def register():
    if not _handles:
        _handles.append(bpy.types.SpaceDopeSheetEditor.draw_handler_add(
            _draw, (), "WINDOW", "POST_PIXEL"))
    for handler_list in _HANDLERS:
        if _on_change not in handler_list:
            handler_list.append(_on_change)
    bpy.types.DOPESHEET_HT_header.append(draw_header_button)


def unregister():
    bpy.types.DOPESHEET_HT_header.remove(draw_header_button)
    for handler_list in _HANDLERS:
        if _on_change in handler_list:
            handler_list.remove(_on_change)
    while _handles:
        bpy.types.SpaceDopeSheetEditor.draw_handler_remove(_handles.pop(), "WINDOW")
    _clear_caches()
