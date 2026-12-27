# SPDX-License-Identifier: GPL-3.0-or-later
"""The Note nodes of the Scrivania, without bpy: ``noteChain`` of the web app in Python.

They change the notes of a drawn track before its instruments play them: Trasponi,
Umanizza, Scala, Quantizza, Accordi, Arpeggiatore, Probabilità, Filtro note, Eco note,
Lunghezza, Forza (web app's NOTE_FX, same defaults and
same random numbers, so a track sounds the same in both). Here a note is an
:class:`interpret.Voice` (what is heard, with its pitch curve) and an
:class:`interpret.MidiNote` (what a MIDI export writes); percussion goes through.

A node is ``{"id", "kind", "set"}`` as on the web desk. Numbers recorded or driven by a
value node on the web desk are read at their own value here.
"""

import math
from dataclasses import replace

import numpy as np

from . import interpret, music, synth
from .value_nodes import hash_rand  # noqa: F401 - the web app's numbers

KINDS = ("transpose", "human", "scale", "quant", "chord", "arp", "prog", "chance", "pfilter",
         "echo", "len", "vel")
# NOTE_DEFAULT of the web app.
DEFAULTS = {"grid": 0.25, "amount": 1.0, "chord": "scale", "order": "up", "step": 0.25,
            "oct": 1, "gate": 0.8, "semi": 0, "octs": 0, "time": 0.3, "vel": 0.3,
            "scale": "song", "giro": "pop", "every": 4, "voicing": "triad", "rhythm": "hold",
            "bass": "on", "center": 62, "prob": 0.75, "lo": 36, "hi": 84, "keep": "in", "reps": 3,
            "etime": 0.5, "fb": 0.6, "esemi": 0, "lmode": "scale", "lfac": 1.0, "lfix": 0.5,
            "gain": 1.0, "vrand": 0.0}
# Progressione (PROG_GIRI, PROG_Q of the web app): [semitones from the key, quality].
GIRI = {"pop": ((0, "M"), (7, "M"), (9, "m"), (5, "M")),
        "canon": ((0, "M"), (7, "M"), (9, "m"), (4, "m"), (5, "M"), (0, "M"), (5, "M"), (7, "M")),
        "jazz": ((2, "m7"), (7, "d7"), (0, "M7"), (0, "M7")),
        "blues": ((0, "d7"),) * 4 + ((5, "d7"),) * 2 + ((0, "d7"),) * 2
        + ((7, "d7"), (5, "d7"), (0, "d7"), (7, "d7")),
        "minor": ((0, "m"), (8, "M"), (3, "M"), (10, "M")),
        "andal": ((0, "m"), (10, "M"), (8, "M"), (7, "M")),
        "drone": ((0, "M"),)}
QUALITIES = {"M": (0, 4, 7), "m": (0, 3, 7), "d7": (0, 4, 7, 10), "m7": (0, 3, 7, 10),
             "M7": (0, 4, 7, 11)}
CHORDS = {"maj": (0, 4, 7), "min": (0, 3, 7), "sus": (0, 5, 7), "seventh": (0, 4, 7, 10),
          "fifth": (0, 7), "octave": (0, 12)}
WEB_SCALES = {"CHROMATIC": "CHROMATIC", "MAJOR": "MAJOR", "MINOR": "MINOR", "DORIAN": "DORIAN",
              "PENTA": "PENTA_MAJOR", "BLUES": "BLUES"}


def value(node, key):
    got = (node.get("set") or {}).get(key) if isinstance(node.get("set"), dict) else None
    return got if got is not None and not isinstance(got, bool) else DEFAULTS[key]


def value_at(node, key, seconds, spec):
    """A number of the node at a time: its curve along the loop when a value node drives it
    (``node["curves"][key]``, samples over one loop), else its setting (``noteAt``)."""
    curve = (node.get("curves") or {}).get(key)
    if curve:
        length = max(float(getattr(spec, "length", 0.0) or 0.0), 1e-6)
        f = (seconds / length) % 1.0
        return curve[min(len(curve) - 1, int(f * len(curve)))]
    return value(node, key)


def _clamp(v, low, high):
    return min(max(v, low), high)


def _round(v):
    """``Math.round`` of the web app (halves go up)."""
    return int(math.floor(float(v) + 0.5))


def _louder(voice, g):
    return replace(voice, amp=np.minimum(1.0, voice.amp * g))


def _velocity(note, g):
    return replace(note, velocity=int(_clamp(_round(note.velocity * g), 1, 127)))


def _stretch(voice, duration):
    """The voice lasting ``duration``: its curves are spread over the new length, as the web
    app reads them (from its start to its end)."""
    n = max(2, int(math.ceil(duration * interpret.CONTROL_RATE)) + 1)
    m = len(voice.pitch)

    def spread(arr):
        if not isinstance(arr, np.ndarray) or len(arr) != m or m < 1:
            return arr
        return np.interp(np.linspace(0, m - 1, n), np.arange(m), arr).astype(arr.dtype)
    return replace(voice, duration=duration, pitch=spread(voice.pitch), amp=spread(voice.amp),
                   vibrato=spread(voice.vibrato), brightness=spread(voice.brightness),
                   pan=spread(voice.pan), band_low=spread(voice.band_low),
                   band_high=spread(voice.band_high), joints=())




def _drum(instrument):
    try:
        return synth.get_instrument(instrument).percussive
    except Exception:  # noqa: BLE001 - an unknown sound: a tone
        return False


def _steps(spec, seconds, own=None):
    if own:
        return music.SCALE_INTERVALS.get(own) or music.SCALE_INTERVALS["MAJOR"], spec.root
    scale, root = music.key_at(spec.scale, spec.root, spec.changes, seconds)
    steps = music.SCALE_INTERVALS.get(scale) or ()
    return (steps if len(steps) >= 1 else music.SCALE_INTERVALS["MAJOR"]), root


def snap(m, steps, root):
    """The nearest note of the scale (below first on a tie), as the web app's Scala."""
    b = int(round(float(m)))
    for d in range(12):
        for c in (b - d, b + d):
            if (c - root) % 12 in steps:
                return c
    return b


def chord_of(m, kind, spec, seconds):
    if kind in CHORDS:
        return CHORDS[kind]
    scale, root = music.key_at(spec.scale, spec.root, spec.changes, seconds)
    st = music.SCALE_INTERVALS.get(scale) or ()
    st = list(st) if len(st) >= 5 else list(music.SCALE_INTERVALS["MAJOR"])
    n = len(st)
    pc = (int(round(float(m))) - root) % 12
    i = min(range(n), key=lambda k: abs(st[k] - pc))

    def at(j):
        return st[(i + j) % n] + 12 * ((i + j) // n) - st[i]
    return (0, at(2), at(4))


def _shift(voice, up):
    return replace(voice, pitch=voice.pitch + up)


def _constant(voice, start, duration, pitch, amp):
    n = max(2, int(math.ceil(duration * interpret.CONTROL_RATE)) + 1)
    i = int(_clamp((start - voice.start) * interpret.CONTROL_RATE, 0, len(voice.pitch) - 1))

    def held(arr):
        return np.full(n, float(arr[min(i, len(arr) - 1)]) if arr is not None and len(arr) else 0.0)
    return replace(voice, start=start, duration=duration, pitch=np.full(n, float(pitch)),
                   amp=np.full(n, float(amp)), vibrato=held(voice.vibrato),
                   brightness=held(voice.brightness), pan=held(voice.pan), joints=(),
                   glide=False, band_low=None, band_high=None)


def _pitch_at(voice, t):
    i = int(_clamp((t - voice.start) * interpret.CONTROL_RATE, 0, len(voice.pitch) - 1))
    return float(voice.pitch[i])


def chain(items, notes, nodes, spec):
    """``(items, notes)`` through the note nodes, in order.

    ``items``: ``[(tag, Voice)]`` (the tag goes with the voice, and with the voices made
    from it); ``notes``: :class:`interpret.MidiNote` for MIDI."""
    spb = 60.0 / max(spec.bpm, 1e-6)
    for x in nodes:
        kind, ident = x.get("kind"), str(x.get("id", ""))
        keep = [it for it in items if _drum(it[1].instrument)]
        tone = [it for it in items if not _drum(it[1].instrument)]
        nkeep = [n for n in notes if _drum(n.instrument)]
        ntone = [n for n in notes if not _drum(n.instrument)]
        if kind == "transpose":
            def up_at(t):
                return int(_clamp(round(value_at(x, "semi", t, spec)), -24, 24)) \
                    + 12 * int(_clamp(round(value_at(x, "octs", t, spec)), -3, 3))
            tone = [(tag, _shift(v, up_at(v.start)) if up_at(v.start) else v) for tag, v in tone]
            ntone = [replace(n, pitch=int(_clamp(n.pitch + up_at(n.start), 0, 127)))
                     for n in ntone]
        elif kind == "human":
            def moved(i, t):
                tm = _clamp(value_at(x, "time", t, spec), 0, 1) * 0.04
                vl = _clamp(value_at(x, "vel", t, spec), 0, 1) * 0.45
                return hash_rand(ident, i * 2) * tm, max(0.1, 1 + hash_rand(ident, i * 2 + 1) * vl)
            out = []
            for i, (tag, v) in enumerate(tone):
                dt, g = moved(i, v.start)
                out.append((tag, replace(v, start=max(0.0, v.start + dt),
                                         amp=np.minimum(1.0, v.amp * g))))
            tone = out
            ntone = [replace(n, start=max(0.0, n.start + moved(i, n.start)[0]),
                             end=n.end + moved(i, n.start)[0],
                             velocity=int(_clamp(round(n.velocity * moved(i, n.start)[1]), 1, 127)))
                     for i, n in enumerate(ntone)]
        elif kind == "scale":
            name = value(x, "scale")
            own = WEB_SCALES.get(name) if name != "song" else None
            out = []
            for tag, v in tone:
                steps, root = _steps(spec, v.start, own)
                out.append((tag, replace(v, pitch=np.array([snap(p, steps, root) for p in v.pitch],
                                                           dtype=v.pitch.dtype))))
            tone = out
            ntone = [replace(n, pitch=snap(n.pitch, *_steps(spec, n.start, own))) for n in ntone]
        elif kind == "quant":
            g = _clamp(value(x, "grid"), 1 / 16, 4) * spb

            def q(t):
                amount = _clamp(value_at(x, "amount", t, spec), 0, 1)
                return max(0.0, t + (round(t / g) * g - t) * amount)
            tone = [(tag, replace(v, start=q(v.start))) for tag, v in tone]
            ntone = [replace(n, start=q(n.start), end=q(n.start) + (n.end - n.start))
                     for n in ntone]
        elif kind == "chord":
            kind_of = value(x, "chord")
            out = []
            for tag, v in tone:
                for iv in chord_of(v.pitch[0], kind_of, spec, v.start):
                    out.append((tag, _shift(v, iv) if iv else v))
            tone = out
            ntone = [replace(n, pitch=int(_clamp(n.pitch + iv, 0, 127)))
                     for n in ntone for iv in chord_of(n.pitch, kind_of, spec, n.start)]
        elif kind == "arp":
            tone, ntone = _arp(x, ident, tone, spb, spec)
        elif kind == "prog":
            tag = (tone or keep or [(None, None)])[0][0]
            if tag is not None or tone or keep:
                instrument = tone[0][1].instrument if tone else "EPIANO"
                tone, ntone = _prog(x, tone, spb, spec, tag, instrument)
        elif kind == "chance":  # keyed by where a note is, not by its place in the list
            def plays(t, p):
                return (hash_rand(ident, _round(t * 1000) * 131 + _round(p)) + 1) / 2 \
                    < _clamp(value_at(x, "prob", t, spec), 0, 1)
            tone = [it for it in tone if plays(it[1].start, it[1].pitch[0])]
            ntone = [n for n in ntone if plays(n.start, n.pitch)]
        elif kind == "pfilter":
            inside_wanted = value(x, "keep") != "out"

            def inside(t, p):
                lo, hi = value_at(x, "lo", t, spec), value_at(x, "hi", t, spec)
                return (min(lo, hi) - 1e-6 <= p <= max(lo, hi) + 1e-6) == inside_wanted
            tone = [it for it in tone if inside(it[1].start, float(it[1].pitch[0]))]
            ntone = [n for n in ntone if inside(n.start, n.pitch)]
        elif kind == "echo":
            dt = _clamp(value(x, "etime"), 1 / 16, 4) * spb

            def echoes(t):
                n = int(_clamp(_round(value_at(x, "reps", t, spec)), 1, 8))
                fb = _clamp(value_at(x, "fb", t, spec), 0, 1)
                up = _round(value_at(x, "esemi", t, spec))
                k, g = 1, fb
                while k <= n and g > 0.02:
                    yield k, g, up * k
                    k, g = k + 1, g * fb
            tone = tone + [(tag, _louder(replace(v, start=v.start + k * dt, pitch=v.pitch + up), g))
                           for tag, v in tone for k, g, up in echoes(v.start)]
            ntone = ntone + [_velocity(replace(n, start=n.start + k * dt, end=n.end + k * dt,
                                               pitch=int(_clamp(n.pitch + up, 0, 127))), g)
                             for n in ntone for k, g, up in echoes(n.start)]
        elif kind == "len":
            mode = value(x, "lmode")

            def lasting(t, dur, starts):
                if mode == "fixed":
                    return max(0.02, _clamp(value(x, "lfix"), 1 / 16, 8) * spb)
                if mode == "legato":
                    nxt = next((s for s in starts if s > t + 1e-3), None)
                    return max(0.02, nxt - t if nxt is not None else dur)
                return max(0.02, dur * _clamp(value_at(x, "lfac", t, spec), 0.1, 4))
            vs = sorted({round(v.start, 4) for _t, v in tone})
            ns = sorted({round(n.start, 4) for n in ntone})
            tone = [(tag, _stretch(v, lasting(v.start, v.duration, vs))) for tag, v in tone]
            ntone = [replace(n, end=n.start + lasting(n.start, n.end - n.start, ns)) for n in ntone]
        elif kind == "vel":
            def gain(i, t):
                return _clamp(value_at(x, "gain", t, spec), 0, 2) \
                    * (1 + hash_rand(ident, i) * _clamp(value_at(x, "vrand", t, spec), 0, 1) * 0.6)
            tone = [(tag, _louder(v, gain(i, v.start))) for i, (tag, v) in enumerate(tone)]
            ntone = [_velocity(n, gain(i, n.start)) for i, n in enumerate(ntone)]
        items, notes = keep + tone, nkeep + ntone
    return items, notes


def _arp(x, ident, tone, spb, spec):
    r = _clamp(value(x, "step"), 1 / 16, 4) * spb
    order = value(x, "order")
    end = max([v.start + v.duration for _t, v in tone], default=0.0)
    out, notes, k, i = [], [], 0, 0
    while True:
        t = i * r
        if t >= end:
            break
        on = [(tag, v) for tag, v in tone if v.start <= t + 1e-4 < v.start + v.duration]
        if not on:
            k, i = 0, i + 1
            continue
        octs = int(_clamp(round(value_at(x, "oct", t, spec)), 1, 4))
        gate = _clamp(value_at(x, "gate", t, spec), 0.05, 1)
        ps = sorted({int(round(_pitch_at(v, t))) for _tag, v in on})
        every = [p + 12 * o for o in range(octs) for p in ps]
        n = len(every)
        cyc = 2 * n - 2 if order == "updown" and n > 1 else n
        j = k % cyc
        if order == "down":
            pick = every[n - 1 - j]
        elif order == "updown":
            pick = every[j if j < n else cyc - j]
        elif order == "random":
            pick = every[int((hash_rand(ident, i) + 1) / 2 * n) % n]
        else:
            pick = every[j]
        tag, src = next(((tg, v) for tg, v in on if int(round(_pitch_at(v, t))) % 12 == pick % 12),
                        on[0])
        a = float(src.amp[int(_clamp((t - src.start) * interpret.CONTROL_RATE, 0,
                                     len(src.amp) - 1))])
        out.append((tag, _constant(src, t, r * gate, pick, a)))
        notes.append(interpret.MidiNote(t, t + r * gate, int(_clamp(pick, 0, 127)),
                                        int(_clamp(round(a * 127), 1, 127)), src.instrument))
        k, i = k + 1, i + 1
    return out, notes


# --- Progressione --------------------------------------------------------------------------

def prog_chord(root, quality, voicing):
    base = QUALITIES.get(quality, QUALITIES["M"])
    out = list(base[:3])
    if voicing != "triad" or len(base) > 3:
        out.append(base[3] if len(base) > 3 else (10 if quality == "m" else 11))
    if voicing == "ninth":
        out.append(14)
    return [root + iv for iv in out]


def prog_scale_chord(m, seconds, voicing, spec):
    """The chord of the scale on a note (its own degree), as ``progScaleChord``."""
    scale, root = music.key_at(spec.scale, spec.root, spec.changes, seconds)
    st = list(music.SCALE_INTERVALS.get(scale) or ())
    st = st if len(st) >= 5 else list(music.SCALE_INTERVALS["MAJOR"])
    n = len(st)
    m = int(round(float(m)))
    pc = (m - root) % 12
    i = 0
    for j in range(n):
        if abs(st[j] - pc) < abs(st[i] - pc):
            i = j

    def at(j):
        return st[(i + j) % n] + 12 * ((i + j) // n) - st[i]
    ivs = [0, at(2), at(4)]
    if voicing != "triad":
        ivs.append(at(6))
    if voicing == "ninth":
        ivs.append(at(8))
    return [m + iv for iv in ivs]


def prog_voice(chord, center, prev):
    """The inversion and octave nearest the chord before (or the Registro): ``progVoice``."""
    pcs = [p % 12 for p in chord]
    best, cost = None, math.inf
    for inv in range(len(pcs)):
        for o in range(2, 8):
            v, last = [], -math.inf
            for j in range(len(pcs)):
                p = pcs[(inv + j) % len(pcs)] + 12 * o
                while p <= last:
                    p += 12
                v.append(p)
                last = p
            mid = (v[0] + v[-1]) / 2
            if abs(mid - center) > 9:
                continue
            if prev:
                c = sum(abs(p - prev[min(j, len(prev) - 1)]) for j, p in enumerate(v)) \
                    + abs(mid - center) * 0.3
            else:
                c = abs(mid - center)
            if c < cost:
                cost, best = c, v
    return best or list(chord)


def _held(start, duration, pitch, amp, instrument):
    n = max(2, int(math.ceil(duration * interpret.CONTROL_RATE)) + 1)
    return interpret.Voice(start=start, duration=duration, pitch=np.full(n, float(pitch)),
                           amp=np.full(n, float(amp)), vibrato=np.zeros(n),
                           brightness=np.full(n, 0.6), pan=np.zeros(n), instrument=instrument)


def _prog(x, tone, spb, spec, tag, instrument):
    """Chords on the notes that come in (each its chord of the scale, held until the next),
    or the Giro in the song's key when none come: ``progNotes`` of the web app."""
    loop = max(float(spec.length), 1e-6)
    voicing, rhythm = value(x, "voicing"), value(x, "rhythm")
    bass = value(x, "bass") != "off"
    chords = []
    roots = sorted(((v.start, v.start + v.duration, int(round(float(v.pitch[0]))))
                    for _t, v in tone if v.start < loop), key=lambda r: (r[0], r[2]))
    if roots:
        firsts = [r for i, r in enumerate(roots) if not i or r[0] - roots[i - 1][0] > 0.02]
        for i, (t, end, m) in enumerate(firsts):
            nxt = firsts[i + 1][0] if i + 1 < len(firsts) else loop
            chords.append((t, max(nxt, min(end, loop)), prog_scale_chord(m, t, voicing, spec), m))
    else:
        giro = GIRI.get(value(x, "giro"), GIRI["pop"])
        length = _clamp(float(value(x, "every")), 1, 16) * spb
        i, t0 = 0, 0.0
        while t0 < loop - 1e-4:
            semi, q = giro[i % len(giro)]
            _scale, key_root = music.key_at(spec.scale, spec.root, spec.changes, t0)
            root = 48 + (key_root + semi) % 12
            chords.append((t0, min(loop, t0 + length), prog_chord(root, q, voicing), root))
            i += 1
            t0 = i * length
    step = spb if rhythm == "beat" else spb / 2 if rhythm == "half" else 0.0
    out, notes, prev = [], [], None
    for a, b, chord, root in chords:
        center = _clamp(round(value_at(x, "center", a, spec)), 36, 84)
        v = prog_voice(chord, center, prev)
        prev = v
        hits = []
        if rhythm == "push":
            for o, length in ((0, 1.5), (1.5, 1), (2.5, 1.5)):
                s0 = a + o * spb
                if s0 < b - 1e-4:
                    hits.append((s0, min(b, s0 + length * spb), not o))
        elif step:
            s0 = a
            while s0 < b - 1e-4:
                hits.append((s0, min(b, s0 + step), s0 == a))
                s0 += step
        else:
            hits.append((a, b, True))
        for s0, s1, accent in hits:
            dur = max(0.05, (s1 - s0) * (0.85 if step or rhythm == "push" else 0.98))
            amp = 0.78 if accent else 0.62
            pitches = list(v)
            if bass:
                bm = root % 12 + 12 * math.floor((v[0] - 12) / 12)
                if bm > v[0] - 5:
                    bm -= 12
                pitches.append(bm)
            for j, m in enumerate(pitches):
                a_m = amp * 0.9 if bass and j == len(pitches) - 1 else amp
                out.append((tag, _held(s0, dur, m, a_m, instrument)))
                notes.append(interpret.MidiNote(s0, s0 + dur, int(_clamp(m, 0, 127)),
                                                int(round(a_m * 127)), instrument))
    return out, notes
