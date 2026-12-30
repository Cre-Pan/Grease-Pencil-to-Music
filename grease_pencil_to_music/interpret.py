# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn Grease Pencil strokes into musical voices.

The board lives in the object's local X-Z plane:

* X is time: ``seconds = x / seconds_width`` (x = 0 is the loop start).
* Z is pitch: each row of height ``row_height`` is one semitone, the bottom
  row (``0 <= z < row_height``) is ``low_note``.

Five reading modes exist per layer (letters as shown in the interface):

* ``QUANTIZED`` (Q): the stroke is split into notes every time it crosses a
  row; pitches snap to the chosen scale, start/end snap to the rhythmic grid.
* ``LEGATO`` (QL): the same notes joined by glides, without a new attack.
* ``OPTICAL`` (O): McLaren style; the pitch follows the line continuously.
* ``OPTICAL_LEGATO`` (OL): optical, and strokes closer than a beat join.
* ``GESTURE`` (G): the rhythm of the hand that drew the stroke.

In the two legato modes nearby strokes of the same instrument become one
voice (:func:`legato_join`), gliding through the gap between them.

Pure Python + NumPy: no ``bpy`` import.
"""

from dataclasses import dataclass, field, replace

import numpy as np

from . import music

CONTROL_RATE = 200.0  # control curves are sampled at this rate (Hz)

# Thickness is an absolute volume, as in the web app: a stroke 0.8 rows wide
# (radius 0.4 rows) plays at full volume, thinner strokes are softer. It never
# depends on the other strokes, so a thick stroke does not turn the rest down.
FULL_VOLUME_RADIUS = 0.4  # rows
THICKNESS_FLOOR = 0.06  # the thinnest stroke is still heard
THICKNESS_CURVE = 0.9


# "Volume + vibrato premendo": where the stroke swells above its own usual
# thickness (the pen pressed harder) the note gets vibrato, like a singer or a
# violinist leaning into it. Relative to the stroke, so any brush size works.
PRESS_START = 1.12  # thickness / median thickness where the vibrato begins
PRESS_FULL = 1.6  # ... and where it is at full depth


def press_vibrato(radius_slow):
    """Vibrato amount (0..1) per point from how much the stroke swells."""
    radius_slow = np.asarray(radius_slow, dtype=np.float64)
    median = float(np.median(radius_slow)) if len(radius_slow) else 0.0
    if median <= 1e-9:
        return np.zeros(len(radius_slow))
    swell = radius_slow / median
    return np.clip((swell - PRESS_START) / (PRESS_FULL - PRESS_START), 0.0, 1.0)


# "Colore -> strumento": a stroke painted with a vertex color plays the
# instrument of its layer whose color is the nearest (the material keeps the
# look). Strokes without paint (alpha under PAINTED) keep their material.
PAINTED = 0.5


def stroke_paint(color):
    """Average linear RGB of the paint on a stroke, or None when it is unpainted.

    ``color``: (N, 4) linear RGBA vertex colors; the alpha is how much of the
    vertex color covers the material color."""
    if color is None or len(color) == 0:
        return None
    color = np.asarray(color, dtype=np.float64)
    alpha = np.clip(color[:, 3], 0.0, 1.0)
    if float(np.mean(alpha)) < PAINTED:
        return None
    return tuple(float(c) for c in (color[:, :3] * alpha[:, None]).sum(0) / alpha.sum())


def _oklab(rgb):
    """Linear sRGB -> OKLab (Björn Ottosson), for distances that match the eye."""
    r, g, b = (max(float(c), 0.0) for c in rgb[:3])
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = np.cbrt(l), np.cbrt(m), np.cbrt(s)
    return np.array([0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
                     1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
                     0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s])


def nearest_color(rgb, palette):
    """Index of the color of ``palette`` (linear RGB tuples) nearest to ``rgb``,
    or None when the palette is empty. Hue and saturation count more than
    lightness, so a darker red is still the red instrument."""
    if not palette:
        return None
    target = _oklab(rgb)
    weights = np.array([0.5, 1.0, 1.0])
    distances = [float(np.sum(weights * (_oklab(c) - target) ** 2)) for c in palette]
    return int(np.argmin(distances))


def full_radius(row_height):
    """Radius (board units) of a stroke at full volume."""
    return FULL_VOLUME_RADIUS * max(float(row_height), 1e-9)


VOLUME_THICKNESS = ("VOLUME", "VOLUME_VIBRATO", "VOLUME_PRESS")  # thickness = volume


def thickness_level(radius, ref):
    """Volume (0..1) of a radius, with ``ref`` the radius at full volume."""
    ratio = np.asarray(radius, dtype=np.float64) / max(float(ref), 1e-9)
    return np.clip(np.maximum(ratio, 0.0) ** THICKNESS_CURVE, THICKNESS_FLOOR, 1.0)


@dataclass
class StrokeData:
    """Raw per-point data of one stroke, in board (object local) space."""

    x: np.ndarray
    z: np.ndarray
    radius: np.ndarray
    opacity: np.ndarray
    color: np.ndarray = None  # (N, 4) linear RGBA vertex color, optional
    softness: float = 0.0
    instrument: str = "SINE"
    layer: str = ""
    gain: float = 1.0  # instrument (material) volume
    filled: bool = False  # filled shape: read as a cluster
    fx: tuple = None  # instrument effects (mixer.LayerFx fields) or None
    cyclic: bool = False  # closed outline (not filled)
    times: np.ndarray = None  # seconds since the stroke began, per point (drawing speed)
    free: bool = False  # played or written off the grid (Aggancio "Libero" of the web app)
    exact: bool = False  # played on a keyboard: its own key, whatever the scale


@dataclass
class BoardSpec:
    low_note: int = 48
    row_height: float = 0.12
    seconds_width: float = 1.0
    length: float = 8.0
    bpm: float = 120.0
    scale: str = "CHROMATIC"
    root: int = 0
    time_grid: str = "OFF"
    min_note: float = 0.06
    swing: float = 0.0
    quantize: float = 1.0  # strength: 1 = on the grid, 0.5 = half way, 0 = as drawn
    changes: tuple = ()  # key changes: ((seconds, scale, root), ...) from the loop start


@dataclass
class Mapping:
    """How stroke attributes become sound (set in the add-on preferences)."""

    # VOLUME, VOLUME_VIBRATO, VOLUME_PRESS (pressing harder adds vibrato), VIBRATO,
    # BRIGHTNESS, NONE
    thickness: str = "VOLUME"
    opacity: str = "BRIGHTNESS"  # VOLUME, BRIGHTNESS, NONE
    vertex_color: str = "NONE"  # PAN, BRIGHTNESS, INSTRUMENT (read by reader.py), NONE
    softness: str = "ATTACK"  # ATTACK, NONE
    vibrato_depth: float = 0.6  # semitones at full jitter
    vibrato_rate: float = 5.5  # Hz
    on_time: bool = True  # slow attacks start early, the note is heard on the stroke


@dataclass
class Voice:
    """One sounding event. Curves are sampled at CONTROL_RATE from ``start``."""

    start: float
    duration: float
    pitch: np.ndarray
    amp: np.ndarray
    vibrato: np.ndarray
    brightness: np.ndarray
    pan: np.ndarray
    attack: float = 0.005
    instrument: str = "SINE"
    band_low: np.ndarray = None  # noise band edges (MIDI pitch), NOISE clusters only
    band_high: np.ndarray = None
    glide: bool = False  # the pitch moves freely: struck sounds keep a sustained tone
    joints: tuple = ()  # seconds: where a new note starts inside the voice, with no attack


LEGATO_MODES = ("LEGATO", "OPTICAL_LEGATO")


NOISE_BAND = "NOISE_BAND"  # internal instrument of noise clusters


@dataclass
class MidiNote:
    start: float
    end: float
    pitch: int
    velocity: int
    instrument: str = "SINE"
    layer: str = ""


@dataclass
class Interpretation:
    voices: list = field(default_factory=list)
    notes: list = field(default_factory=list)


DEFAULT_BRIGHTNESS = 0.7
SHORT_NOTE = 0.15  # duration of a dot / vertical tap when no grid is set


def _moving_average(values, window):
    window = int(max(1, min(window, len(values))))
    if window % 2 == 0:
        window -= 1
    if window <= 1:
        return values.astype(np.float64)
    pad = window // 2
    padded = np.pad(values.astype(np.float64), pad, mode="edge")
    return np.convolve(padded, np.ones(window) / window, mode="valid")


def _monotonic(x, arrays):
    """Keep the stroke readable left to right.

    Strokes drawn right to left are reversed; points that go back in time
    (loops, scribbles) are dropped, like a reader head that only moves forward.
    """
    if len(x) > 1 and x[-1] < x[0]:
        x = x[::-1]
        arrays = [None if a is None else a[::-1] for a in arrays]
    running_max = np.maximum.accumulate(x)
    keep = np.ones(len(x), dtype=bool)
    keep[1:] = x[1:] > running_max[:-1]
    return x[keep], [None if a is None else a[keep] for a in arrays]


def _point_channels(stroke, x_keep, arrays, mapping, radius_ref):
    """Compute per-point control channels from the stroke attributes."""
    _z, radius, opacity, color = arrays
    n = len(x_keep)
    window = 9 if n >= 9 else max(1, n | 1)

    radius_slow = _moving_average(radius, window)
    radius_fast = radius - radius_slow
    mean_radius = max(float(np.mean(radius_slow)), 1e-9)
    jitter = _moving_average(np.abs(radius_fast), window) / mean_radius
    ref = radius_ref if radius_ref > 0 else max(float(np.max(radius)), 1e-9)

    amp = np.ones(n)
    vibrato = np.zeros(n)
    brightness = None
    pan = np.zeros(n)

    def add_brightness(value):
        nonlocal brightness
        brightness = value if brightness is None else brightness * value

    if mapping.thickness == "VOLUME_VIBRATO":
        amp *= thickness_level(radius_slow, ref)
        vibrato = jitter
    elif mapping.thickness == "VOLUME_PRESS":
        amp *= thickness_level(radius, ref)
    elif mapping.thickness == "VOLUME":
        amp *= thickness_level(radius, ref)
    elif mapping.thickness == "VIBRATO":
        vibrato = jitter
    elif mapping.thickness == "BRIGHTNESS":
        add_brightness(np.clip(radius_slow / ref, 0.0, 1.0))

    if mapping.opacity == "VOLUME":
        amp *= opacity
    elif mapping.opacity == "BRIGHTNESS":
        add_brightness(opacity)

    if color is not None and mapping.vertex_color != "NONE":
        alpha = color[:, 3]
        if mapping.vertex_color == "PAN":
            # Red pushes left, blue pushes right, weighted by vertex color alpha.
            pan = np.clip((color[:, 2] - color[:, 0]) * alpha, -1.0, 1.0)
        elif mapping.vertex_color == "BRIGHTNESS":
            luminance = color[:, :3] @ np.array([0.2126, 0.7152, 0.0722])
            base = DEFAULT_BRIGHTNESS if brightness is None else brightness
            brightness = base * (1.0 - alpha) + luminance * alpha

    if brightness is None:
        brightness = np.full(n, DEFAULT_BRIGHTNESS)

    # Clean strokes have a tiny jitter from tablet noise: ignore it.
    vibrato_amount = np.clip((vibrato - 0.03) * 2.2, 0.0, 1.0) * mapping.vibrato_depth
    if mapping.thickness == "VOLUME_PRESS":
        vibrato_amount = press_vibrato(radius_slow) * mapping.vibrato_depth

    amp = amp * float(stroke.gain)
    return {
        "amp": np.clip(amp, 0.0, 3.0),
        "vibrato": vibrato_amount,
        "brightness": np.clip(brightness, 0.0, 1.0),
        "pan": pan,
    }


def _segments(pitches, min_len):
    """Split a pitch curve into constant-pitch runs; absorb runs shorter than
    ``min_len`` samples so that wobbling on a row boundary does not stutter."""
    n = len(pitches)
    change = np.flatnonzero(np.diff(pitches) != 0) + 1
    bounds = np.concatenate(([0], change, [n]))
    raw = [(int(bounds[i]), int(bounds[i + 1]), int(pitches[bounds[i]]))
           for i in range(len(bounds) - 1)]

    merged = []
    carry_start = None
    for start, end, pitch in raw:
        if carry_start is not None:
            start, carry_start = carry_start, None
        if end - start < min_len and len(raw) > 1:
            if merged:
                prev = merged[-1]
                merged[-1] = (prev[0], end, prev[2])
            else:
                carry_start = start
            continue
        if merged and merged[-1][2] == pitch:
            merged[-1] = (merged[-1][0], end, pitch)
        else:
            merged.append((start, end, pitch))
    if carry_start is not None:
        if merged:
            prev = merged[-1]
            merged[-1] = (prev[0], n, prev[2])
        else:
            merged.append((carry_start, n, int(pitches[carry_start])))
    return merged


def _resample(curve, count):
    if len(curve) == count:
        return curve.astype(np.float64)
    if len(curve) == 1:
        return np.full(count, float(curve[0]))
    src = np.linspace(0.0, 1.0, len(curve))
    dst = np.linspace(0.0, 1.0, count)
    return np.interp(dst, src, curve)


def _make_voice(start, duration, pitch, channels, i0, i1, attack, instrument):
    count = max(2, int(round(duration * CONTROL_RATE)) + 1)
    curves = {k: _resample(v[i0:i1], count) for k, v in channels.items()}
    if np.isscalar(pitch):
        pitch_curve = np.full(count, float(pitch))
    else:
        pitch_curve = _resample(pitch[i0:i1], count)
    return Voice(
        start=float(start),
        duration=float(duration),
        pitch=pitch_curve,
        amp=curves["amp"],
        vibrato=curves["vibrato"],
        brightness=curves["brightness"],
        pan=curves["pan"],
        attack=attack,
        instrument=instrument,
    )


def _snap(seconds, step, swing, strength=1.0):
    """Snap to the rhythmic grid; odd grid steps are delayed by the swing. With a
    ``strength`` below 1 the time moves only that part of the way to the grid (as the
    quantize strength of a sequencer): the hand's timing is kept a little."""
    if not step:
        return float(seconds)
    k = int(round(seconds / step))
    grid = k * step + (swing * step if k % 2 else 0.0)
    strength = min(max(float(strength), 0.0), 1.0)
    return float(seconds) + (grid - float(seconds)) * strength


def _velocity(amp):
    return int(np.clip(round(float(np.mean(amp)) * 127), 1, 127))


def _fill_bounds(x, z, tc):
    """Lower and upper edge (z) of a closed shape at each time in ``tc``."""
    x0, z0 = x, z
    x1, z1 = np.roll(x, -1), np.roll(z, -1)
    t = tc[:, None]
    inside = ((x0[None, :] <= t) & (t < x1[None, :])) | ((x1[None, :] <= t) & (t < x0[None, :]))
    dx = np.where(np.abs(x1 - x0) < 1e-12, 1e-12, x1 - x0)
    zt = z0[None, :] + (t - x0[None, :]) * ((z1 - z0) / dx)[None, :]
    low = np.where(inside, zt, np.inf).min(axis=1)
    high = np.where(inside, zt, -np.inf).max(axis=1)
    return low, high


def _interpret_fill(stroke, spec, mapping, fill_mode, radius_ref):
    """A filled shape is a cluster: every note it covers (TONAL) or a band of
    noise between its lower and upper edge (NOISE), like the ANS synthesizer."""
    result = Interpretation()
    sw = max(spec.seconds_width, 1e-9)
    h = max(spec.row_height, 1e-9)
    t = np.asarray(stroke.x, dtype=np.float64) / sw
    rows = np.asarray(stroke.z, dtype=np.float64) / h
    t0, t1 = max(float(t.min()), 0.0), min(float(t.max()), spec.length)
    if t1 - t0 < 1.0 / CONTROL_RATE:
        return result
    count = max(2, int(np.ceil((t1 - t0) * CONTROL_RATE)) + 1)
    tc = np.linspace(t0, t1, count)
    low, high = _fill_bounds(t, rows, tc)
    active = np.isfinite(low) & np.isfinite(high) & (high > low)
    if not np.any(active):
        return result

    ref = radius_ref if radius_ref > 0 else max(float(np.max(stroke.radius)), 1e-9)
    level = float(stroke.gain)
    if mapping.thickness in VOLUME_THICKNESS:
        level *= float(thickness_level(np.mean(stroke.radius), ref))
    if mapping.opacity == "VOLUME":
        level *= float(np.mean(stroke.opacity))
    attack = 0.005 + float(stroke.softness) * 0.4 if mapping.softness == "ATTACK" else 0.005
    min_len = max(1, int(round(spec.min_note * CONTROL_RATE)))

    if fill_mode == "NOISE":
        fill_low = np.where(active, low, 0.0)
        fill_high = np.where(active, high, 0.0)
        amp = np.where(active, level, 0.0)
        n = count
        zeros = np.zeros(n)
        result.voices.append(Voice(
            start=t0, duration=t1 - t0,
            pitch=spec.low_note + (fill_low + fill_high) / 2.0 - 0.5,
            amp=amp, vibrato=zeros, brightness=np.full(n, DEFAULT_BRIGHTNESS), pan=zeros,
            attack=attack, instrument=NOISE_BAND,
            band_low=spec.low_note + fill_low - 0.5,
            band_high=spec.low_note + fill_high - 0.5))
        return result

    step = music.grid_step_seconds(spec.bpm, spec.time_grid)
    first = int(np.floor(np.min(low[active])))
    last = int(np.ceil(np.max(high[active])))
    masks = {}
    for r in range(first, last + 1):
        p = spec.low_note + r
        if not 0 <= p <= 127:
            continue
        # The rows of the scale heard at each moment (key changes move them).
        mask = (active & (low <= r + 0.5) & (r + 0.5 <= high)
                & music.in_key(p, tc, spec.scale, spec.root, spec.changes))
        if np.any(mask):
            masks[p] = mask
        if len(masks) >= 48:
            break
    voices_at_once = max(1, int(np.max(np.sum([m for m in masks.values()], axis=0)))
                         if masks else 1)
    note_level = level / np.sqrt(voices_at_once)
    zeros = np.zeros(count)
    channels = {"amp": np.full(count, note_level), "vibrato": zeros,
                "brightness": np.full(count, DEFAULT_BRIGHTNESS), "pan": zeros}
    for pitch, mask in masks.items():
        for i0, i1, on in _segments(mask.astype(np.int64), min_len):
            if not on:
                continue
            start = _snap(float(tc[i0]), step, spec.swing, spec.quantize)
            end = _snap(float(tc[i1]) if i1 < count else t1, step, spec.swing,
                        spec.quantize)
            if end <= start or start >= spec.length:
                continue
            voice = _make_voice(start, end - start, pitch, channels, i0, max(i1, i0 + 1),
                                attack, stroke.instrument)
            result.voices.append(voice)
            result.notes.append(MidiNote(start, end, pitch, _velocity(voice.amp),
                                         stroke.instrument, stroke.layer))
    return result


def interpret_stroke(stroke, spec, mapping, mode="QUANTIZED", radius_ref=0.0,
                     fill_mode="TONAL", glide=0.12):
    """Return an :class:`Interpretation` (voices to synthesize + MIDI notes)."""
    result = Interpretation()
    if len(stroke.x) == 0:
        return result
    if stroke.filled:
        return _interpret_fill(stroke, spec, mapping, fill_mode, radius_ref)

    if mode == "GESTURE":
        return _interpret_gesture(stroke, spec, mapping, radius_ref)
    if mode == "OPTICAL_LEGATO":  # strokes are joined later, by legato_join
        mode = "OPTICAL"
    x = np.asarray(stroke.x, dtype=np.float64)
    arrays = [np.asarray(stroke.z, dtype=np.float64),
              np.asarray(stroke.radius, dtype=np.float64),
              np.asarray(stroke.opacity, dtype=np.float64),
              None if stroke.color is None else np.asarray(stroke.color, dtype=np.float64)]
    if stroke.cyclic and len(x) > 2:  # a closed outline: back to the first point
        x = np.append(x, x[0])
        arrays = [None if a is None else np.concatenate((a, a[:1])) for a in arrays]
    # Like an optical reader: every part of the line under the playhead sounds.
    # A stroke that turns back in time (semicircle, circle, zigzag) is split
    # into runs, each read left to right as its own voice.
    tolerance = 0.02 * max(spec.seconds_width, 1e-9)
    for start, end in split_runs(x, tolerance):
        part = _interpret_run(stroke, x[start:end],
                              [None if a is None else a[start:end] for a in arrays],
                              spec, mapping, mode, radius_ref, glide)
        result.voices.extend(part.voices)
        result.notes.extend(part.notes)
    return result


def gesture_times(stroke):
    """Seconds since the stroke began for each point, or None when the stroke
    has no usable drawing time (made by a script, imported, all zero)."""
    times = stroke.times
    if times is None or len(times) != len(stroke.x) or len(times) < 2:
        return None
    times = np.maximum.accumulate(np.asarray(times, dtype=np.float64) - float(times[0]))
    return times if times[-1] > 1e-3 else None


def _interpret_gesture(stroke, spec, mapping, radius_ref):
    """The rhythm of the hand: the stroke starts where its first point is and each
    point sounds when it was drawn. Notes follow the rows (scale), without grid.
    Strokes without drawing time are read as "Quantizzata"."""
    times = gesture_times(stroke)
    if times is None:
        return interpret_stroke(stroke, spec, mapping, "QUANTIZED", radius_ref)
    x = float(stroke.x[0]) + times * spec.seconds_width
    arrays = [np.asarray(a, dtype=np.float64) if a is not None else None
              for a in (stroke.z, stroke.radius, stroke.opacity, stroke.color)]
    return _interpret_run(stroke, x, arrays, replace(spec, time_grid="OFF"), mapping,
                          "QUANTIZED", radius_ref)


def _arriving_glide(stepped, glide):
    """Linear slides of ``glide`` seconds between the steps of ``stepped`` that end on
    each step: the new note is reached when the playhead reaches its row, as it is
    drawn (a slide centred on the step reached it half a glide late)."""
    window = max(1, int(round(glide * CONTROL_RATE))) | 1
    half = window // 2
    if half == 0 or len(stepped) < 2:
        return stepped.astype(np.float64)
    padded = np.concatenate((stepped, np.full(half, stepped[-1])))
    return _moving_average(padded, window)[half:]


def _legato(stroke, result, pitches, tc, count, t1c, channels, spec, step, attack, min_len,
            glide):
    """Scale notes joined by glides: one voice that slides from note to note
    without a new attack (a musical "morphing" between the notes)."""
    notes = []
    for i0, i1, pitch in _segments(pitches, min_len):
        start = float(tc[i0])
        end = float(tc[i1]) if i1 < count else t1c
        if step:
            start = _snap(start, step, spec.swing, spec.quantize)
            end = _snap(end, step, spec.swing, spec.quantize)
        if end <= start or start >= spec.length:
            continue
        notes.append((start, min(end, spec.length), pitch))
    if not notes:
        return result
    v_start, v_end = notes[0][0], notes[-1][1]
    n = max(2, int(round((v_end - v_start) * CONTROL_RATE)) + 1)
    times = v_start + np.arange(n) / CONTROL_RATE
    stepped = np.full(n, float(notes[0][2]))
    for start, _end, pitch in notes:
        stepped[times >= start] = pitch
    pitch_curve = _arriving_glide(stepped, glide)
    curves = {key: np.interp(times, tc, values) for key, values in channels.items()}
    voice = Voice(start=v_start, duration=v_end - v_start, pitch=pitch_curve, amp=curves["amp"],
                  vibrato=curves["vibrato"], brightness=curves["brightness"], pan=curves["pan"],
                  attack=attack, instrument=stroke.instrument, glide=True,
                  joints=tuple(start for start, _end, _pitch in notes[1:]))
    result.voices.append(voice)
    for start, end, pitch in notes:
        mask = (times >= start) & (times <= end)
        amp = curves["amp"][mask] if np.any(mask) else curves["amp"]
        result.notes.append(MidiNote(start, end, pitch, _velocity(amp), stroke.instrument,
                                     stroke.layer))
    return result


def split_runs(x, tolerance):
    """Index ranges ``(start, end)`` of the parts of a stroke that move in one
    direction along X. A turn counts only when the stroke goes back by more
    than ``tolerance`` (hand jitter is ignored). Neighbouring runs share their
    turning point."""
    n = len(x)
    if n < 3:
        return [(0, n)]
    bounds = [0]
    direction = 0
    extreme = 0
    for i in range(1, n):
        if direction == 0:
            if abs(x[i] - x[0]) > tolerance:
                direction = 1 if x[i] > x[0] else -1
                extreme = i
            elif (x[i] - x[extreme]) * (x[i] - x[0]) >= 0:
                extreme = i
            continue
        if (x[i] - x[extreme]) * direction >= 0:
            extreme = i
        elif abs(x[i] - x[extreme]) > tolerance:
            bounds.append(extreme)
            direction = -direction
            extreme = i
    return [(bounds[k], (bounds[k + 1] + 1) if k + 1 < len(bounds) else n)
            for k in range(len(bounds))]


def _interpret_run(stroke, x, arrays, spec, mapping, mode, radius_ref, glide=0.12):
    """Interpret one run of a stroke (it moves one way along X)."""
    result = Interpretation()
    if stroke.free:  # it keeps the time of the hand
        spec = replace(spec, time_grid="OFF")
    if stroke.exact:  # it keeps the key that was played
        spec = replace(spec, scale="CHROMATIC", changes=())
    x, arrays = _monotonic(x, arrays)
    z = arrays[0]
    channels_pts = _point_channels(stroke, x, arrays, mapping, radius_ref)
    attack = 0.005 + float(stroke.softness) * 0.4 if mapping.softness == "ATTACK" else 0.005

    t = x / max(spec.seconds_width, 1e-9)
    row = z / max(spec.row_height, 1e-9)
    midi_cont = spec.low_note + row - 0.5
    midi_row = spec.low_note + np.floor(row)
    step = music.grid_step_seconds(spec.bpm, spec.time_grid)

    def snapped(values, times):
        """Rows to scale notes, in the key heard at ``times`` (key changes)."""
        return music.snap_in_time(values, times, spec.scale, spec.root, spec.changes)

    t0, t1 = float(t[0]), float(t[-1])
    if t1 < 0.0 or t0 >= spec.length:
        return result

    # A dot or a vertical tap: one short note at the median height.
    if t1 - t0 < max(spec.min_note, 1.0 / CONTROL_RATE):
        start = _snap(max(t0, 0.0), step, spec.swing, spec.quantize)
        if start >= spec.length:
            return result
        duration = step if step else SHORT_NOTE
        if mode == "OPTICAL":
            pitch = float(np.median(midi_cont))
        else:
            pitch = int(snapped(np.array([np.median(midi_row)]), np.array([start]))[0])
        channels = {k: np.array([float(np.mean(v))]) for k, v in channels_pts.items()}
        voice = _make_voice(start, duration, pitch, channels, 0, 1, attack, stroke.instrument)
        result.voices.append(voice)
        result.notes.append(MidiNote(start, start + duration, int(round(pitch)),
                                     _velocity(voice.amp), stroke.instrument, stroke.layer))
        return result

    # Sample every channel on a regular control grid inside the loop.
    t0c, t1c = max(t0, 0.0), min(t1, spec.length)
    count = max(2, int(np.ceil((t1c - t0c) * CONTROL_RATE)) + 1)
    tc = np.linspace(t0c, t1c, count)
    channels = {k: np.interp(tc, t, v) for k, v in channels_pts.items()}
    cont = np.interp(tc, t, midi_cont)
    rows = spec.low_note + np.floor(np.interp(tc, t, row))
    min_len = max(1, int(round(spec.min_note * CONTROL_RATE)))

    def note_end(i1):
        return float(tc[i1]) if i1 < count else t1c

    if mode == "OPTICAL":
        result.voices.append(replace(
            _make_voice(t0c, t1c - t0c, cont, channels, 0, count, attack, stroke.instrument),
            glide=True))
        for i0, i1, pitch in _segments(np.round(cont).astype(np.int64), min_len):
            amp = channels["amp"][i0:i1]
            result.notes.append(MidiNote(float(tc[i0]), note_end(i1), pitch, _velocity(amp),
                                         stroke.instrument, stroke.layer))
        return result

    pitches = snapped(rows, tc)
    if mode == "LEGATO":
        return _legato(stroke, result, pitches, tc, count, t1c, channels, spec, step, attack,
                       min_len, glide)
    for i0, i1, pitch in _segments(pitches, min_len):
        start, end = float(tc[i0]), note_end(i1)
        if step:
            start = _snap(start, step, spec.swing, spec.quantize)
            end = _snap(end, step, spec.swing, spec.quantize)
            if end <= start:
                continue
        if start >= spec.length:
            continue
        voice = _make_voice(start, end - start, pitch, channels, i0, max(i1, i0 + 1),
                            attack, stroke.instrument)
        result.voices.append(voice)
        result.notes.append(MidiNote(start, end, pitch, _velocity(voice.amp),
                                     stroke.instrument, stroke.layer))
    # Grid snapping may have swallowed every note of a very short stroke.
    if step and not result.voices:
        pitch = int(pitches[0])
        start = _snap(t0c, step, spec.swing, spec.quantize)
        if start < spec.length:
            voice = _make_voice(start, step, pitch, channels, 0, count, attack,
                                stroke.instrument)
            result.voices.append(voice)
            result.notes.append(MidiNote(start, start + step, pitch, _velocity(voice.amp),
                                         stroke.instrument, stroke.layer))
    return result


# --- Legato across strokes ---------------------------------------------------------

_CURVES = ("pitch", "amp", "vibrato", "brightness", "pan")


LEGATO_OVERLAP = 0.05  # seconds: a stroke that overlaps the previous one less still joins it


def legato_groups(voices, gap):
    """Indices of ``voices`` (one instrument) grouped for legato: a voice that
    starts less than ``gap`` seconds after the previous ones have ended joins
    them. Groups are sorted by start.

    A joined group is one voice, so it plays one pitch at a time: a voice that
    overlaps the ones of a group (by more than :data:`LEGATO_OVERLAP`) does not
    join it, it starts or continues another group and sounds together with it
    (a high and a low stroke drawn over each other are both heard). When it could
    continue more than one group it takes the one whose last pitch is closest."""
    order = sorted(range(len(voices)), key=lambda i: voices[i].start)
    groups, ends, lasts = [], [], []
    for i in order:
        voice = voices[i]
        first = float(voice.pitch[0]) if len(voice.pitch) else 0.0
        free = [k for k in range(len(groups))
                if ends[k] - LEGATO_OVERLAP <= voice.start <= ends[k] + gap]
        if free:
            k = min(free, key=lambda k: (abs(lasts[k] - first), -ends[k]))
        else:
            k = len(groups)
            groups.append([])
            ends.append(-np.inf)
            lasts.append(first)
        groups[k].append(i)
        if voice.start + voice.duration >= ends[k]:
            ends[k] = voice.start + voice.duration
            lasts[k] = float(voice.pitch[-1]) if len(voice.pitch) else first
    return groups


def _hold_then_glide(curve, known, glide_samples):
    """In each gap of ``curve`` (where ``known`` is False, between two known parts) the
    value of before is held, and only the last ``glide_samples`` slide to the next one.
    At the ends the nearest value is kept."""
    n = len(curve)
    i = 0
    while i < n:
        if known[i]:
            i += 1
            continue
        j = i
        while j < n and not known[j]:
            j += 1
        if 0 < i and j < n:
            before, after = curve[i - 1], curve[j]
            length = j - i
            ramp = min(glide_samples, length)
            curve[i:j] = before
            if ramp > 0:
                curve[j - ramp:j] = before + (after - before) * (
                    np.arange(1, ramp + 1) / (ramp + 1))
        elif 0 < i:  # after the end: a last step cut short by a note off the grid
            curve[i:] = curve[i - 1]
        elif j < n:
            curve[:j] = curve[j]
        i = j
    return curve


def join_voices(voices, glide=None):
    """One voice out of several (sorted by start): where they overlap the one
    that started last sounds; across a gap pitch and loudness glide in a
    straight line from the end of one to the start of the next.

    With ``glide`` (seconds, Quantizzata legata) the pitch stays on the note of
    before in the gap and slides to the next note only in its last ``glide``
    seconds, so it stays on the scale instead of sliding through it."""
    if len(voices) == 1:
        return voices[0]
    start = voices[0].start
    end = max(v.start + v.duration for v in voices)
    n = max(2, int(round((end - start) * CONTROL_RATE)) + 1)
    times = start + np.arange(n) / CONTROL_RATE
    curves = {name: np.full(n, np.nan) for name in _CURVES}
    for voice in voices:
        own = voice.start + np.arange(len(voice.pitch)) / CONTROL_RATE
        inside = (times >= voice.start - 1e-9) & (times <= voice.start + voice.duration + 1e-9)
        if not np.any(inside):
            continue
        for name in _CURVES:
            values = np.asarray(getattr(voice, name), dtype=np.float64)
            if len(values) != len(own):
                values = _resample(values, len(own))
            curves[name][inside] = np.interp(times[inside], own, values)
    known = ~np.isnan(curves["pitch"])
    for name in _CURVES:
        curve = curves[name]
        if glide is not None and name == "pitch":
            curve[:] = _hold_then_glide(curve, known, int(round(glide * CONTROL_RATE)))
            continue
        curve[~known] = np.interp(times[~known], times[known], curve[known])
    first = voices[0]
    joints = sorted({float(t) for voice in voices for t in voice.joints}
                    | {float(voice.start) for voice in voices[1:]})
    return Voice(start=float(start), duration=float(end - start), pitch=curves["pitch"],
                 amp=curves["amp"], vibrato=curves["vibrato"],
                 brightness=curves["brightness"], pan=curves["pan"], attack=first.attack,
                 instrument=first.instrument, glide=True, joints=tuple(joints))


ARTICULATION_DIP = 0.06  # seconds of fade before a new note when the legato is not full
ARTICULATION_RISE = 0.03  # seconds of its new attack


def articulate(voice, strength):
    """The "Forza del legato": at 1 the notes of a legato voice follow one another with
    no new attack; lower, the sound dips before each new note and attacks it again
    (at 0 it fades out completely, like a new note). The pitch still glides."""
    strength = min(max(float(strength), 0.0), 1.0)
    if strength >= 1.0 or not voice.joints or len(voice.amp) < 2:
        return voice
    times = voice.start + np.arange(len(voice.amp)) / CONTROL_RATE
    dip = np.zeros(len(times))
    for joint in voice.joints:
        before = np.clip(1.0 - (joint - times) / ARTICULATION_DIP, 0.0, 1.0) * (times <= joint)
        after = np.clip(1.0 - (times - joint) / ARTICULATION_RISE, 0.0, 1.0) * (times > joint)
        dip = np.maximum(dip, before + after)
    gain = 1.0 - (1.0 - strength) * dip
    return replace(voice, amp=np.asarray(voice.amp, dtype=np.float64) * gain)


def legato_join(voices, gap, joinable=lambda voice: True, glide=None):
    """Join the voices of the same instrument closer than ``gap`` seconds (``glide``:
    see :func:`join_voices`).

    Returns ``[(indices, voice)]``: the indices of the original voices each
    resulting voice is made of (voices that cannot join stay alone)."""
    out, by_instrument = [], {}
    for i, voice in enumerate(voices):
        if voice.instrument == NOISE_BAND or not joinable(voice):
            out.append(([i], voice))
        else:
            by_instrument.setdefault(voice.instrument, []).append(i)
    for indices in by_instrument.values():
        members = [voices[i] for i in indices]
        for group in legato_groups(members, gap):
            out.append(([indices[k] for k in group],
                        join_voices([members[k] for k in group], glide)))
    out.sort(key=lambda item: item[1].start)
    return out
