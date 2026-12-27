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

KINDS = ("transpose", "human", "scale", "quant", "chord", "arp", "chance", "pfilter", "echo", "len",
         "vel")
# NOTE_DEFAULT of the web app.
DEFAULTS = {"grid": 0.25, "amount": 1.0, "chord": "scale", "order": "up", "step": 0.25,
            "oct": 1, "gate": 0.8, "semi": 0, "octs": 0, "time": 0.3, "vel": 0.3,
            "scale": "song", "prob": 0.75, "lo": 36, "hi": 84, "keep": "in", "reps": 3,
            "etime": 0.5, "fb": 0.6, "esemi": 0, "lmode": "scale", "lfac": 1.0, "lfix": 0.5,
            "gain": 1.0, "vrand": 0.0}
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
