# SPDX-License-Identifier: GPL-3.0-or-later
"""What the Sabbia and Trama nodes draw, without bpy: one row of numbers per frame.

The Geometry Nodes of :mod:`visuals` read these rows (one vertex per frame of a data mesh,
one attribute per number) at the frame they show, so the picture is the same at every
playback and at render, and moving the cursor back shows what was there.

* :func:`sand_frames` is ``sandFeed`` of the web app: the plate of Sabbia rings in the
  Chladni mode ``(n, m)`` of each note that sounds (low notes simple figures, high notes
  finer ones). The web app finds the notes in the spectrum; here they are the notes of the
  render, so a chord gives the figure of its two strongest notes, and the drums only shake.
* :func:`weave_frames` is ``weaveLive``: the loudness of bassi, medi, alti, the loudness and
  the brightness of the sound, the head of the ribbon (Nastro) and the warp of the weave
  (Tessuto).
"""

import math

import numpy as np

from . import pilot_data

# --- Sabbia ---------------------------------------------------------------------------------

SAND_LO, SAND_HI = 28, 100
SAND_SLOTS = 3  # modes that ring together at most (two notes, one dying away)
SAND_MIX = (1.0, -1.0, 0.55, -0.55)


def sand_modes():
    """``SAND_MODES`` of the web app: the pairs ``(n, m)`` by how high they ring."""
    out = [(n, m) for n in range(1, 17) for m in range(n + 1, 17)]
    out.sort(key=lambda a: (a[0] * a[0] + a[1] * a[1], a[0]))
    return out[:SAND_HI - SAND_LO + 1]


MODES = sand_modes()


def mode_of(pitch):
    """The index in :data:`MODES` of a MIDI pitch."""
    return min(max(int(round(pitch)) - SAND_LO, 0), len(MODES) - 1)


def mix_of(k):
    a, b = MODES[k]
    return SAND_MIX[(a * 7 + b * 3) % 4]


def sand_frames(notes, loud, fps, count, is_drum=None):
    """``{name: array(count)}``: ``p1..p3`` / ``q1..q3`` (n·π, m·π of each mode that rings),
    ``w1..w3`` (how strongly), ``k1..k3`` (the mix of its two ways) and ``energia`` (how hard
    the plate shakes, from ``loud``: the loudness 0..1 of every frame). ``is_drum(instrument)``:
    the drums shake the plate but draw no figure."""
    count = int(count)
    out = {f"{c}{i + 1}": np.zeros(count) for c in "pqwk" for i in range(SAND_SLOTS)}
    out["energia"] = np.zeros(count)
    dt = 1.0 / float(fps)
    melodic = [n for n in notes if not (is_drum and is_drum(n.instrument))]
    starts = np.array([float(n.start) for n in melodic])
    ends = np.array([float(n.end) for n in melodic])
    loud = np.asarray(loud, dtype=float)
    modes, energy = {}, 0.0
    for f in range(count):
        t = f * dt
        on = np.nonzero((starts <= t + 1e-9) & (ends > t))[0] if len(melodic) else ()
        peaks = []
        for i in sorted(on, key=lambda i: (-int(melodic[i].velocity), -float(melodic[i].start))):
            pitch = int(melodic[i].pitch)
            if len(peaks) < 2 and not any(abs(p - pitch) < 1 for p, _w in peaks):
                peaks.append((pitch, max(int(melodic[i].velocity), 1) / 127.0))
        target = {}
        total = sum(w * w for _p, w in peaks) or 1.0
        for pitch, w in peaks:  # the strongest note leads the figure
            k = mode_of(pitch)
            target[k] = target.get(k, 0.0) + w * w / total
        for k in target:
            modes.setdefault(k, 0.0)
        for k in list(modes):  # a new note rings up, an old one dies away, in a tenth of a second
            to, w = target.get(k, 0.0), modes[k]
            nw = w + (to - w) * min(1.0, dt * (7.0 if to > w else 12.0))
            if nw < 0.04 and not to:
                del modes[k]
            else:
                modes[k] = nw
        level = float(loud[f]) if f < len(loud) else 0.0
        energy += (level - energy) * min(1.0, dt * (12.0 if level > energy else 3.0))
        out["energia"][f] = energy if modes else 0.0
        for slot, (k, w) in enumerate(sorted(modes.items(), key=lambda kw: -kw[1])[:SAND_SLOTS]):
            a, b = MODES[k]
            out[f"p{slot + 1}"][f] = a * math.pi
            out[f"q{slot + 1}"][f] = b * math.pi
            out[f"w{slot + 1}"][f] = w
            out[f"k{slot + 1}"][f] = mix_of(k)
    return out


def sand_field(row, x, y):
    """The plate at ``(x, y)`` (0..1) for one frame ``row`` (``{name: value}``), as
    ``sandField``: where it is 0 the plate stands still and the sand gathers."""
    a = 0.0
    for i in range(1, SAND_SLOTS + 1):
        p, q, w, k = row[f"p{i}"], row[f"q{i}"], row[f"w{i}"], row[f"k{i}"]
        a += w * (math.cos(p * x) * math.cos(q * y) + k * math.cos(q * x) * math.cos(p * y))
    return a


# --- Trama ----------------------------------------------------------------------------------

WEAVE_BANDS = ((40.0, 250.0), (250.0, 2000.0), (2000.0, 10000.0))
WEAVE_STEPS = 32
RIBBON = 260  # pieces of the ribbon (w.path of the web app)
HISTORY = 160  # frames of the loudness line of Nebbia
SPEC_N = 2048


def _db(x):
    return 20.0 * math.log10(max(x, 1e-9))


def _weave_levels(mono, hop, count, window, bins, freqs, size=512):
    """What :func:`weave_frames` hears in the last ``SPEC_N`` samples before the end of every
    frame, as lists: whether there is sound, the loudness of each register, of the whole, and
    the two sums of the centre of the spectrum. ``size`` frames at a time."""
    ends = np.minimum(((np.arange(count) + 1) * hop).astype(int), len(mono))
    begins = np.maximum(((np.arange(count) + 1) * hop).astype(int) - SPEC_N, 0)
    length = np.maximum(ends - begins, 0)  # shorter at the start and after the end
    padded = np.concatenate([np.zeros(SPEC_N, mono.dtype), mono])
    windows = np.lib.stride_tricks.sliding_window_view(padded, SPEC_N)
    octaves = np.log2(np.maximum(freqs, 1.0))
    out = [[], [], [], [], []]
    for a in range(0, count, size):
        part = windows[ends[a:a + size]].astype(np.float64)
        n = length[a:a + size]
        part[np.arange(SPEC_N) < (SPEC_N - n)[:, None]] = 0.0  # what is before the chunk
        square = (part * part).sum(axis=1)
        mag = np.abs(np.fft.rfft(part * window, axis=1)) * 2.0 / SPEC_N * 2.0
        levels, num, den = [], 0.0, 0.0
        for i0, i1 in bins:
            band = mag[:, i0:i1]
            levels.append(np.sqrt((band * band).sum(axis=1)))
            num = num + band @ octaves[i0:i0 + band.shape[1]]
            den = den + band.sum(axis=1)
        for values, more in zip(out, (np.sqrt(square / np.maximum(n, 1)) > 1e-5,
                                      np.stack(levels, axis=1), np.sqrt(square / SPEC_N),
                                      num, den)):
            values.extend(more.tolist())
    return out


def weave_frames(audio, sample_rate, fps, count):
    """``{name: array(count)}``: ``basso``, ``medio``, ``alto`` (0..1), ``livello``, ``centro``
    (how bright, 0..1), ``guida`` (the register that leads: 0, 1, 2), ``suona`` (1 while
    there is sound), ``nastro_x`` / ``nastro_y`` (the head of the ribbon, 0..1), ``nastro``
    (how many pieces the ribbon has so far, the pieces are :func:`ribbon_path`)."""
    mono = pilot_data.mono(audio)
    count = int(count)
    dt = 1.0 / float(fps)
    names = ("basso", "medio", "alto", "livello", "centro", "guida", "suona",
             "nastro_x", "nastro_y", "nastro")
    out = {k: np.zeros(count) for k in names}
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(SPEC_N) / (SPEC_N - 1))
    freqs = np.arange(SPEC_N // 2 + 1) * sample_rate / SPEC_N
    bins = [(max(1, int(math.floor(a / sample_rate * SPEC_N))),
             int(math.ceil(b / sample_rate * SPEC_N))) for a, b in WEAVE_BANDS]
    heard = _weave_levels(mono, sample_rate / float(fps), count, window, bins, freqs)
    bands, level, cent = [0.0, 0.0, 0.0], 0.0, 0.5
    ang, pos, t = 0.0, [0.5, 0.5], 0.0
    pieces = 0
    for f in range(count):
        loud, now, power, num, den = (v[f] for v in heard)
        if loud:
            for j, e in enumerate(now):
                v = min(max((_db(e) + 54.0) / 54.0, 0.0), 1.0)
                bands[j] += (v - bands[j]) * min(1.0, dt * (14.0 if v > bands[j] else 4.0))
            lv = min(max((_db(power) + 48.0) / 48.0, 0.0), 1.0)
            level += (lv - level) * min(1.0, dt * 10.0)
            if den > 0:
                cent += (min(max((num / den - 6.0) / 7.0, 0.0), 1.0) - cent) * min(1.0, dt * 6.0)
        else:
            bands = [b * max(0.0, 1.0 - dt * 2.0) for b in bands]
            level *= max(0.0, 1.0 - dt * 2.0)
        t += dt
        speed = 0.05 + level * 0.5  # the head of the ribbon: faster when loud, turning with the pitch
        ang += (cent - 0.5) * dt * 7.0 + math.sin(t * 0.9) * dt * 1.3
        px, py = pos[0] + math.cos(ang) * speed * dt, pos[1] + math.sin(ang) * speed * dt
        if px < 0.1 or px > 0.9:
            ang = math.pi - ang
            px = min(max(px, 0.1), 0.9)
        if py < 0.12 or py > 0.88:
            ang = -ang
            py = min(max(py, 0.12), 0.88)
        pos = [px, py]
        if loud:
            pieces += 1
        out["basso"][f], out["medio"][f], out["alto"][f] = bands
        out["livello"][f], out["centro"][f] = level, cent
        out["guida"][f] = int(np.argmax(bands))
        out["suona"][f] = 1.0 if loud else 0.0
        out["nastro_x"][f], out["nastro_y"][f] = px, py
        out["nastro"][f] = pieces
    return out


def ribbon_path(rows):
    """The pieces of the ribbon: ``(x, y, guida, spessore)`` for every frame with sound, in
    order (piece ``i`` is drawn while ``nastro`` > ``i``, at most :data:`RIBBON` at once)."""
    on = np.nonzero(rows["suona"] > 0)[0]
    return np.stack([rows["nastro_x"][on], rows["nastro_y"][on], rows["guida"][on],
                     0.5 + rows["livello"][on]], axis=1) if len(on) else np.zeros((0, 4))


def weave_cell_frame(frame, step, loop, steps=WEAVE_STEPS):
    """The frame whose sound the warp strip ``step`` shows at ``frame`` (0 = start of the
    composition), or -1: the last time the playhead was in that step of the loop of
    ``loop`` frames (as the loop paints the weave while it plays)."""
    loop = max(int(loop), 1)
    if frame < 0:
        return -1
    turn, rel = divmod(int(frame), loop)
    now = rel * steps // loop
    last = ((step + 1) * loop + steps - 1) // steps - 1  # the last frame of the step
    if step < now:
        return turn * loop + last
    if step == now:
        return int(frame)
    return (turn - 1) * loop + last if turn else -1


# --- Visualizzatore, Spettro, Fase (deskMeterLive, deskSpecLive, deskScopeLive of the web app) ---

METER_LO, METER_HI, METER_STEP = -48.0, 6.0, 2.0  # dB: one tick every METER_STEP
METER_TICKS = int((METER_HI - METER_LO) / METER_STEP)
SPEC_BANDS = 28  # from 40 Hz to 16 kHz
SPEC_LO, SPEC_RATIO = 40.0, 400.0
SCOPE_N = 1024  # samples the phase is read on
SCOPE_DOTS = 256  # of those, the ones drawn (fewer in a long piece: SCOPE_ROWS in all)
SCOPE_ROWS = 600000


def _stereo(audio):
    audio = np.asarray(audio, dtype=np.float64)
    return np.column_stack([audio, audio]) if audio.ndim == 1 else audio[:, :2]


def meter_frames(audio, sample_rate, fps, count):
    """``{name: array(count)}``: ``sinistra`` and ``destra`` (how many ticks are lit, with
    decimals), ``tieni_s`` and ``tieni_d`` (the tick of the peak held for a second, -1: none),
    and the peak of the whole. Fast up, 20 dB a second down."""
    audio, count, dt = np.abs(_stereo(audio)), int(count), 1.0 / float(fps)
    hop = sample_rate / float(fps)
    out, top = {}, 0.0
    for c, (level, held) in enumerate((("sinistra", "tieni_s"), ("destra", "tieni_d"))):
        side = audio[:, c]
        top = max(top, float(side.max()) if len(side) else 0.0)
        out[level], out[held] = np.zeros(count), np.full(count, -1.0)
        now = hold = 0.0
        since = 0.0
        fall = 10.0 ** (-dt)
        for f in range(count):
            part = side[int(f * hop):max(int((f + 1) * hop), int(f * hop) + 1)]
            now = max(float(part.max()) if len(part) else 0.0, now * fall)
            since += dt
            if now >= hold or since > 1.0:
                hold, since = now, 0.0
            out[level][f] = max((_db(now) - METER_LO) / METER_STEP, 0.0)
            out[held][f] = max(math.floor((_db(hold) - METER_LO) / METER_STEP), -1)
    return out, top


def spectrum_frames(mono, sample_rate, fps, count, size=512):
    """``{"valore", "picco"}``: the bands of every frame, one frame after the other (``count *
    SPEC_BANDS`` numbers from 0 to 1): what sounds and the peaks that come down slowly."""
    mono, count, dt = np.asarray(mono, np.float64), int(count), 1.0 / float(fps)
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(SPEC_N) / (SPEC_N - 1))
    edges = SPEC_LO * SPEC_RATIO ** (np.arange(SPEC_BANDS + 1) / SPEC_BANDS) / sample_rate * SPEC_N
    lows = np.maximum(np.floor(edges[:-1]).astype(int), 1)
    highs = np.maximum(np.ceil(edges[1:]).astype(int), lows + 1)
    ends = np.minimum(((np.arange(count) + 1) * sample_rate / float(fps)).astype(int), len(mono))
    windows = np.lib.stride_tricks.sliding_window_view(
        np.concatenate([np.zeros(SPEC_N), mono]), SPEC_N)
    now = np.zeros((count, SPEC_BANDS))
    for a in range(0, count, size):
        mag = np.abs(np.fft.rfft(windows[ends[a:a + size]] * window, axis=1)) / (SPEC_N / 4)
        for b in range(SPEC_BANDS):
            part = mag[:, lows[b]:min(highs[b], SPEC_N // 2)]
            if part.shape[1]:
                now[a:a + size, b] = part.max(axis=1)
    now = np.clip((20.0 * np.log10(np.maximum(now, 1e-9)) + 60.0) / 60.0, 0.0, 1.0)
    value, hold = np.zeros(SPEC_BANDS), np.zeros(SPEC_BANDS)
    held = np.zeros_like(now)
    for f in range(count):
        value = now[f] = np.maximum(now[f], value - dt * 1.4)
        hold = held[f] = np.maximum(value, hold - dt * 0.35)
    return {"valore": now.ravel(), "picco": held.ravel()}


def scope_frames(audio, sample_rate, fps, count):
    """The stereo image: ``({"correlazione", "larghezza"}, {"x", "y"}, dots)``. The first has a
    number for each frame, the second ``dots`` points a frame, from -1 to 1: ``x`` is left
    minus right, ``y`` left plus right, made larger when it is quiet."""
    audio, count, dt = _stereo(audio), int(count), 1.0 / float(fps)
    dots = int(min(max(SCOPE_ROWS // max(count, 1), 32), SCOPE_DOTS))
    pick = np.linspace(0, SCOPE_N - 1, dots).astype(int)
    padded = np.concatenate([np.zeros((SCOPE_N, 2)), audio])
    corr = width = 0.0
    rows = {"correlazione": np.zeros(count), "larghezza": np.zeros(count)}
    xs, ys = np.zeros((count, dots)), np.zeros((count, dots))
    for f in range(count):
        end = min(int((f + 1) * sample_rate / float(fps)), len(audio))
        left, right = padded[end:end + SCOPE_N].T
        side, mid = (left - right) * math.sqrt(0.5), (left + right) * math.sqrt(0.5)
        ll, rr = float(left @ left), float(right @ right)
        mm, ss = float(mid @ mid), float(side @ side)
        now = float(left @ right) / math.sqrt(ll * rr) if ll > 1e-9 and rr > 1e-9 else 1.0
        wide = math.sqrt(ss / mm) if mm > 1e-9 else 0.0
        corr += (now - corr) * min(1.0, dt * 8.0)
        width += (wide - width) * min(1.0, dt * 8.0)
        scale = max(0.25, 1.05 * max(np.abs(side).max(), np.abs(mid).max()))
        xs[f], ys[f] = side[pick] / scale, mid[pick] / scale
        rows["correlazione"][f], rows["larghezza"][f] = corr, width
    return rows, {"x": xs.ravel(), "y": ys.ravel()}, dots
