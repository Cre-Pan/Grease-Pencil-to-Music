# SPDX-License-Identifier: GPL-3.0-or-later
"""Sounds of the Scrivania that nobody draws, without bpy: the Generatore node and the audio
tracks of the app.

* :class:`Generator` is ``genSynth`` of the web app, sample by sample (same noise, same
  filters, same numbers): Onda, Woosh, Salita, Pale, Ronzio, Vento, Motore,
  Fruscio, Accento, looped with the song.
* :class:`Clips` is ``audioTrackBuffer``: a recording cut in clips, laid on the loop.

Both are the ``source`` of a :class:`mixer.LayerInput`: :func:`mixer.render_layers` asks them
for one loop of sound instead of playing strokes, then the layer effects, the effects of the
Scrivania, the volume and the master bus work on it as on a drawn track. Their ``repr`` is a
digest: it changes whenever the sound would.
"""

import hashlib
import json
import math
from collections import OrderedDict

import numpy as np

GEN_TYPES = (("wave", "Onda", "Un'onda continua, all'infinito"),
             ("whoosh", "Woosh", "Aria che passa da un lato all'altro"),
             ("riser", "Salita", "Rumore e tono che salgono"),
             ("rotor", "Pale", "Pale che girano: ventilatore, elicottero"),
             ("hum", "Ronzio", "Corrente, trasformatore, neon"),
             ("wind", "Vento", "Raffiche d'aria"),
             ("engine", "Motore", "Scoppi, scarico e aria: muovi i Giri per accelerare"),
             ("swish", "Fruscio", "Stoffa, foglie, carta che si muovono"),
             ("hit", "Accento", "Un colpo da cinema: botta profonda, aria e metallo"))
GEN_SHAPES = (("sine", "Sinusoide"), ("tri", "Triangolo"), ("saw", "Dente di sega"),
              ("square", "Quadra"))
# Motore (GEN_ENGINES of the web app): cylinders (when each fires in the cycle, how strong,
# which side), how long a burst lasts (ms), two resonances of the exhaust (Hz, Q, gain), how
# rough, propeller.
GEN_ENGINES = {
    "v8": ("V8", ((0, 1, -1), (0.125, 0.7, 1), (0.25, 0.95, -1), (0.375, 0.75, -1), (0.5, 1, 1),
                  (0.625, 0.72, -1), (0.75, 0.9, 1), (0.875, 0.78, 1)),
           5, (85, 1.6, 1), (420, 2.2, 0.7), 0.35, False),
    "sport": ("Auto sportiva", ((0, 1, -0.3), (0.25, 0.92, 0.3), (0.5, 0.97, 0.3), (0.75, 0.9, -0.3)),
              2.2, (170, 2, 1), (950, 2.5, 0.8), 0.3, False),
    "moto": ("Moto", ((0, 1, -0.5), (0.4375, 0.9, 0.5)),
             7, (70, 2, 1), (310, 2.5, 0.8), 0.5, False),
    "diesel": ("Camion", ((0, 1, -0.2), (1 / 6, 0.88, 0.2), (2 / 6, 0.95, -0.2), (0.5, 0.9, 0.2),
                          (4 / 6, 1, -0.2), (5 / 6, 0.86, 0.2)),
               6, (60, 1.5, 1), (1500, 1.2, 0.5), 1.2, False),
    "prop": ("Aereo a elica", tuple((k / 9, 0.85 if k % 2 else 1, 0.6 if k % 2 else -0.6)
                                    for k in range(9)),
             4, (110, 2, 1), (600, 1.5, 0.6), 0.5, True),
    "ship": ("Astronave", ((0, 1, -0.8), (0.5, 0.8, 0.8)),
             14, (55, 3, 1), (240, 4, 1), 3, False),
}
GEN_DEFAULT = {"type": "wave", "shape": "sine", "engine": "v8", "rpm": 1800.0, "load": 0.5,
               "note": 45, "rate": 12.0, "len": 2.0,
               "every": 4.0, "tone": 0.5, "width": 0.5, "level": 0.7}
# What a number nobody changed is worth in some types (GEN_TYPE_DEFAULT of the web app).
GEN_TYPE_DEFAULT = {"hum": {"note": 31}, "swish": {"rate": 28.0, "len": 1.0, "every": 2.0},
                    "hit": {"note": 31, "len": 4.0}}
# The numbers of a Generatore (GEN_NUMS of the web app): limits and the types that use them.
GEN_NUMS = {"note": (12, 96, ("wave", "hum", "riser", "hit")),
            "rpm": (300.0, 9000.0, ("engine",)), "load": (0.0, 1.0, ("engine",)),
            "rate": (0.5, 40.0, ("rotor", "wind", "swish")),
            "len": (0.25, 16.0, ("whoosh", "riser", "swish", "hit")),
            "every": (0.5, 32.0, ("whoosh", "riser", "swish", "hit")),
            "tone": (0.0, 1.0, None), "width": (0.0, 1.0, None), "level": (0.0, 1.0, None)}
GEN_VOLUME = 0.85  # of its part in the mix (collectParts of the web app)
GEN_REVERB = 0.12
CLIP_FADE = 0.004  # seconds, at both ends of a clip
BLOCK = 128  # samples between two readings of the numbers

_M32 = 0xFFFFFFFF


def _digest(*parts):
    return hashlib.blake2b(repr(parts).encode(), digest_size=12).hexdigest()


# --- Noise and filters of the web app ---------------------------------------------------

def _seed(ident):
    seed = 0
    for c in ident:
        seed = ((seed ^ ord(c)) * 2654435761) & _M32
    return seed


def noise(ident, count, start=0):
    """Numbers ``start``... of the ``rnd()`` of the generator ``ident`` (-1..1)."""
    k = np.arange(start + 1, start + count + 1, dtype=np.uint64)
    seed = (np.uint64(_seed(ident)) + k * np.uint64(0x6D2B79F5)) & np.uint64(_M32)

    def imul(a, b):
        return (a * b) & np.uint64(_M32)
    q = imul(seed ^ (seed >> np.uint64(15)), seed | np.uint64(1))
    q = ((q + imul(q ^ (q >> np.uint64(7)), q | np.uint64(61))) & np.uint64(_M32)) ^ q
    return (q ^ (q >> np.uint64(14))).astype(np.float64) / 2147483648.0 - 1.0


def svf(x, cutoff, q, sample_rate):
    """``(low, band)`` of the state variable filter: ``x`` is ``(blocks, BLOCK)``, ``cutoff``
    one frequency per block. The blocks run together, each from silence, then the state
    each one left is carried into the next (the filter is linear inside a block)."""
    blocks, size = x.shape
    g = np.tan(np.pi * np.clip(np.broadcast_to(np.asarray(cutoff, float), (blocks,)), 10.0,
                               sample_rate * 0.45) / sample_rate)
    a1 = 1.0 / (1.0 + g * (g + 1.0 / q))
    a2 = g * a1
    a3 = g * a2

    def run(a, b, inputs):
        low, band = np.empty((blocks, size)), np.empty((blocks, size))
        for i in range(size):
            v3 = (inputs[:, i] if inputs is not None else 0.0) - b
            v1 = a1 * a + a2 * v3
            v2 = b + a2 * a + a3 * v3
            a, b = 2.0 * v1 - a, 2.0 * v2 - b
            band[:, i], low[:, i] = v1, v2
        return low, band, a, b

    zero = np.zeros(blocks)
    low, band, end_a, end_b = run(zero, zero, x)
    # What each block does to the state it receives: a 2x2 matrix.
    _l, _b, aa, ba = run(np.ones(blocks), zero, None)
    _l, _b, ab, bb = run(zero, np.ones(blocks), None)
    first_a, first_b = [0.0] * blocks, [0.0] * blocks
    a = b = 0.0
    for i, (ea, eb, maa, mba, mab, mbb) in enumerate(zip(*(
            v.tolist() for v in (end_a, end_b, aa, ba, ab, bb)))):
        first_a[i], first_b[i] = a, b
        a, b = ea + maa * a + mab * b, eb + mba * a + mbb * b
    low2, band2, _a, _b = run(np.array(first_a), np.array(first_b), None)
    return low + low2, band + band2


def _poly(t, dt):
    """polyBLEP: saws and squares without aliasing."""
    out = np.zeros_like(t)
    up = t < dt
    r = t[up] / dt[up]
    out[up] = r + r - r * r - 1.0
    down = ~up & (t > 1.0 - dt)
    r = (t[down] - 1.0) / dt[down]
    out[down] = r * r + r + r + 1.0
    return out


def _osc(shape, p, dt):
    if shape == "sine":
        return np.sin(2 * np.pi * p)
    if shape == "tri":
        return 1.0 - 4.0 * np.abs(p - 0.5)
    if shape == "square":
        return np.where(p < 0.5, 1.0, -1.0) + _poly(p, dt) - _poly((p + 0.5) % 1.0, dt)
    return 2.0 * p - 1.0 - _poly(p, dt)


def _hz(note):
    return 440.0 * 2.0 ** ((np.clip(note, 0, 127) - 69.0) / 12.0)


def _cosine_6(phase):
    return (0.5 + 0.5 * np.cos(2 * np.pi * phase)) ** 6


def _dice(n):
    """A number 0..1 that depends only on ``n`` (``dice`` of the web app)."""
    v = np.sin(np.asarray(n, dtype=np.float64) * 12.9898) * 43758.5453
    return v - np.floor(v)


def _grain(sec, rate):
    g = sec * np.clip(rate, 0.5, 60)
    i = np.floor(g)
    u = g - i
    v = _dice(i) + (_dice(i + 1) - _dice(i)) * u * u * (3 - 2 * u)
    return v * v


# --- Generatore ---------------------------------------------------------------------------

class Generator:
    """A Generatore: ``values`` (see :data:`GEN_DEFAULT`), ``curves`` ``{number: array along
    the loop}`` of the ones a value node moves."""

    def __init__(self, ident, values, curves=None):
        self.ident = ident
        values = values or {}
        self.values = {**GEN_DEFAULT, **GEN_TYPE_DEFAULT.get(values.get("type"), {}), **values}
        self.curves = {k: np.asarray(v, dtype=np.float64) for k, v in (curves or {}).items()}
        self.digest = _digest(ident, json.dumps(self.values, sort_keys=True),
                              [(k, v.tobytes()) for k, v in sorted(self.curves.items())])

    def __repr__(self):
        return f"Generator({self.digest})"

    def number(self, key, place):
        """The number ``key`` at the places ``place`` (0..1) of the loop."""
        curve = self.curves.get(key)
        if curve is None or not len(curve):
            return np.full(len(place), float(self.values[key]))
        return np.interp(np.asarray(place) * len(curve), np.arange(len(curve) + 1),
                         np.append(curve, curve[0]))

    def render(self, seconds, bpm, sample_rate):
        """One loop, ``(n, 2)`` float32: its end flows into its start."""
        n = max(1, int(round(seconds * sample_rate)))
        before, fade = int(round(0.5 * sample_rate)), min(int(round(0.05 * sample_rate)), n >> 1)
        total = before + n + fade
        blocks = -(-total // BLOCK)
        sec = np.mod((np.arange(blocks * BLOCK) - before) / sample_rate, seconds)
        at = sec[::BLOCK] / seconds
        numbers = {k: self.number(k, at) for k in GEN_NUMS}
        left, right = getattr(self, "_" + self.values["type"], self._wave)(
            numbers, sec.reshape(blocks, BLOCK), seconds, 60.0 / max(bpm, 1e-6), sample_rate)
        whole = np.stack([left.reshape(-1)[:total], right.reshape(-1)[:total]], axis=1)
        out = whole[before:before + n].copy()
        if fade:
            w = (np.arange(fade) / fade)[:, None]
            out[:fade] = out[:fade] * w + whole[before + n:before + n + fade] * (1.0 - w)
        peak = max(float(np.abs(out).max()), 1e-9)
        level = np.clip(self.number("level", np.arange(n) / n), 0.0, 1.0)
        return (out * (level * 0.8 / peak)[:, None]).astype(np.float32)

    def _noises(self, count, start=0, every=2):
        """Two noises for each sample, as the web app draws them (one after the other)."""
        r = noise(self.ident, count * every, start)
        return r[0::2], r[1::2]

    @staticmethod
    def _phase(step):
        """The phase after each sample of ``step`` cycles a sample (one per block)."""
        return np.mod(np.cumsum(np.repeat(step, BLOCK)), 1.0)

    def _wave(self, p, sec, seconds, _beat, rate):
        shape = self.values["shape"]
        tone, width = np.clip(p["tone"], 0, 1), np.repeat(np.clip(p["width"], 0, 1), BLOCK)
        # whole cycles in the loop: no click where it wraps
        hz = np.maximum(1, np.floor(_hz(p["note"]) * seconds + 0.5)) / seconds
        dt = hz / rate
        dt2 = dt * (1 + np.clip(p["width"], 0, 1) * 0.004)
        a = _osc(shape, self._phase(dt), np.repeat(dt, BLOCK))
        b = _osc(shape, self._phase(dt2), np.repeat(dt2, BLOCK))
        r = a * (1 - width * 0.5) + b * width * 0.5
        if shape == "sine":
            return a, r
        cut = 150.0 * 2.0 ** (tone * 7)
        return (svf(a.reshape(sec.shape), cut, 0.7, rate)[0],
                svf(r.reshape(sec.shape), cut, 0.7, rate)[0])

    def _whoosh(self, p, sec, _seconds, beat, rate, rise=False):
        every = np.clip(p["every"], 0.25, 64) * beat
        length = np.minimum(np.clip(p["len"], 0.125, 64) * beat, every)
        u = np.mod(sec, every[:, None]) / length[:, None]
        on = u < 1
        tone, width = (np.clip(p[k], 0, 1)[:, None] for k in ("tone", "width"))
        if rise:
            e = u * u * (1 - np.maximum(0, u - 0.97) / 0.03)
            cut, pan = 200.0 * 2.0 ** (u * (4 + tone * 3)), np.zeros_like(u)
        else:
            e = np.sin(np.pi * np.minimum(u, 1)) ** 2
            cut, pan = 250.0 * 2.0 ** (e * (3 + tone * 3.5)), (u * 2 - 1) * width
        flat = on.reshape(-1)
        n1, n2 = np.zeros(flat.size), np.zeros(flat.size)
        n1[flat], n2[flat] = self._noises(int(flat.sum()))
        n1, n2 = n1.reshape(u.shape), n2.reshape(u.shape)
        n2 = n2 * width + n1 * (1 - width)
        n2[~on] = 0.0
        # The cutoff is read once a block, at the first sample of the passage in it.
        first = np.argmax(on, axis=1)
        some = on.any(axis=1)
        block_cut = np.where(some, cut[np.arange(len(cut)), first], 0.0)
        last = np.maximum.accumulate(np.where(some, np.arange(len(some)), 0))
        block_cut = np.where(block_cut[last] > 0, block_cut[last], 10.0)
        q = 2.0 if rise else 1.4
        a = svf(n1, block_cut, q, rate)[1] * 1.6
        b = svf(n2, block_cut * 1.03, q, rate)[1] * 1.6
        if rise:
            hz = _hz(p["note"])[:, None] * 2.0 ** (u * 2)
            step = np.where(on, hz / rate, 0.0).reshape(-1)
            phase = np.mod(np.cumsum(step), 1.0)
            saw = (2 * phase - 1 - _poly(phase, np.maximum(step, 1e-12))).reshape(u.shape)
            a, b = a + saw * 0.25 * tone, b + saw * 0.25 * tone
        angle = (pan + 1) * np.pi / 4
        gain = np.where(on, e, 0.0) * math.sqrt(2)
        return a * gain * np.cos(angle), b * gain * np.sin(angle)

    def _riser(self, p, sec, seconds, beat, rate):
        return self._whoosh(p, sec, seconds, beat, rate, rise=True)

    def _rotor(self, p, sec, _seconds, _beat, rate):
        phase = self._phase(np.clip(p["rate"], 0.2, 60) / rate).reshape(sec.shape)
        width = np.clip(p["width"], 0, 1)[:, None]
        pulse = _cosine_6(phase)
        n1, n2 = (v.reshape(sec.shape) for v in self._noises(sec.size))
        cut = 300.0 + 3000.0 * np.clip(p["tone"], 0, 1)
        thump = np.sin(2 * np.pi * phase) * pulse * 0.5
        a = svf(n1, cut, 0.8, rate)[0]
        b = svf(n2 * width + n1 * (1 - width), cut, 0.8, rate)[0]
        return (a * (0.25 + 0.75 * pulse) * 1.5 + thump,
                b * (0.25 + 0.75 * _cosine_6(phase - width * 0.08)) * 1.5 + thump)

    def _hum(self, p, sec, seconds, _beat, rate):
        tone, width = np.clip(p["tone"], 0, 1), np.clip(p["width"], 0, 1)
        hz = np.maximum(1, np.floor(_hz(p["note"]) * seconds + 0.5)) / seconds
        phases = [self._phase(step / rate).reshape(sec.shape) for step in
                  (hz, hz * (1 + width * 0.002))]
        buzz = (1 + tone * 4)[:, None]
        sides = []
        for phase, grit in zip(phases, self._noises(sec.size)):
            total = sum((1.0 / k ** (2.2 - tone * 1.6))[:, None] * np.sin(2 * np.pi * k * phase)
                        for k in range(1, 13))
            total = np.tanh(total * buzz) / np.tanh(buzz) + grit.reshape(sec.shape) * 0.01
            sides.append(svf(total, 400.0 + 6000.0 * tone, 0.7, rate)[0])
        width = width[:, None]
        return sides[0], sides[1] * width + sides[0] * (1 - width)

    def _wind(self, p, sec, _seconds, _beat, rate):
        blocks = len(sec)
        turn = 2048 // BLOCK  # every so many blocks the gust aims somewhere else
        turns = -(-blocks // turn)
        r = noise(self.ident, sec.size * 2 + turns)
        mine = np.arange(turns) * (2048 * 2 + 1)  # one number for the gust, then the noises
        aim, r = r[mine], np.delete(r, mine)[:sec.size * 2]
        speed = np.clip(p["rate"], 0.1, 40)
        gusts = np.empty(sec.shape)
        gust = to = 0.0
        steps = np.arange(1, BLOCK + 1)
        for i in range(blocks):
            if i % turn == 0:
                to = min(max(to + aim[i // turn] * 0.5 * speed[i] / 4, 0.0), 1.0)
            keep = (1.0 - 0.00004 * speed[i]) ** steps
            gusts[i] = to + (gust - to) * keep
            gust = gusts[i, -1]
        before = np.concatenate([[0.0], gusts[:-1, -1]])
        width = np.clip(p["width"], 0, 1)[:, None]
        n1, n2 = r[0::2].reshape(sec.shape), r[1::2].reshape(sec.shape)
        n2 = n2 * width + n1 * (1 - width)
        cut = (180.0 + 2200.0 * np.clip(p["tone"], 0, 1)) * (0.5 + before)
        a = svf(n1, cut, 1.2, rate)[0] * 1.4 + svf(n1, 80.0, 0.7, rate)[0] * 0.6
        b = svf(n2, cut * 1.07, 1.2, rate)[0] * 1.4 + svf(n2, 80.0, 0.7, rate)[0] * 0.6
        return a * (0.25 + gusts), b * (0.25 + gusts)


    def _engine(self, p, sec, _seconds, _beat, rate):
        _name, cylinders, burst, pipe, ring, rough, propeller = GEN_ENGINES.get(
            self.values["engine"], GEN_ENGINES["v8"])
        load, width = (np.clip(p[k], 0, 1)[:, None] for k in ("load", "width"))
        f = (np.clip(p["rpm"], 100, 12000) / 120)[:, None]
        tau = np.minimum(burst / 1000, 0.12 / f)
        turn = np.cumsum(np.repeat(f[:, 0] / rate, BLOCK)).reshape(sec.shape)
        a = b = 0.0
        for c, (at, amp, side) in enumerate(cylinders):
            q = turn - at
            k = np.floor(q)
            z = (q - k) / f / tau
            v = amp * z * np.exp(1 - z) * (1 - (0.45 - 0.3 * load) * _dice(k * 16 + c))
            a = a + v * (1 - side * width * 0.5)
            b = b + v * (1 + side * width * 0.5)
        n1, n2 = (v.reshape(sec.shape) for v in self._noises(sec.size))
        n2 = n2 * width + n1 * (1 - width)
        air, push = rough * (0.4 + 0.6 * load), 1 + 3 * load
        chop = 0.35 + 0.65 * (0.5 + 0.5 * np.cos(2 * np.pi * 3 * turn)) ** 3 if propeller else 1.0
        cut = 500.0 * 2.0 ** (np.clip(p["tone"], 0, 1) * 4) * (0.6 + 0.8 * load[:, 0])
        sides = []
        for x, n, low, high in ((a, n1, 1.0, 1.0), (b, n2, 1.03, 1.05)):
            y = (svf(x, pipe[0] * low, pipe[1], rate)[1] * pipe[2]
                 + svf(x + n * x * air, ring[0] * high, ring[1], rate)[1] * ring[2])
            sides.append(svf(np.tanh(y * push) * chop, cut, 0.7, rate)[0])
        return sides

    def _swish(self, p, sec, _seconds, beat, rate):
        every = np.clip(p["every"], 0.25, 64) * beat
        length = np.minimum(np.clip(p["len"], 0.125, 64) * beat, every)
        u = np.mod(sec, every[:, None]) / length[:, None]
        width = np.clip(p["width"], 0, 1)[:, None]
        n1, n2 = (v.reshape(sec.shape) for v in self._noises(sec.size))
        cut = (900.0 * 2.0 ** (np.clip(p["tone"], 0, 1) * 3)
               * (0.7 + 0.6 * _grain(sec[:, 0], p["rate"])))
        a = svf(n1, cut, 0.9, rate)[1]
        b = svf(n2 * width + n1 * (1 - width), cut * 1.06, 0.9, rate)[1]
        e = np.where(u < 1, np.sin(np.pi * np.minimum(u, 1)) ** 2 * 9
                     * (0.15 + _grain(sec, p["rate"][:, None])), 0.0)
        angle = ((u * 2 - 1) * width * 0.6 + 1) * np.pi / 4
        return np.tanh(a * e) * np.cos(angle), np.tanh(b * e) * np.sin(angle)

    def _hit(self, p, sec, _seconds, beat, rate):
        every = (np.clip(p["every"], 0.25, 64) * beat)[:, None]
        length = (np.clip(p["len"], 0.125, 64) * beat)[:, None]
        s = np.mod(sec, every)
        f0 = _hz(p["note"])[:, None]
        tone, width = (np.clip(p[k], 0, 1)[:, None] for k in ("tone", "width"))
        boom = (np.sin(2 * np.pi * f0 * (s + 0.072 * (1 - np.exp(-s / 0.045))))
                * np.exp(-s / (0.35 * length)) * np.minimum(1, s / 0.002))
        ring = sum(np.sin(2 * np.pi * f0 * m * s) * np.exp(-s * k / (0.5 * length))
                   for k, m in ((1, 5.4), (2, 8.9), (3, 13.34)))
        n1, n2 = (v.reshape(sec.shape) for v in self._noises(sec.size))
        n2 = n2 * width + n1 * (1 - width)
        air, crack = 1.2 * np.exp(-s / (0.3 * length)), 0.5 * tone * np.exp(-s / 0.006)
        edge = np.minimum(1, (every - s) / 0.01)
        cut = ((300.0 + 6000.0 * tone) * np.exp(-s[:, :1] / (0.25 * length)) + 120.0)[:, 0]
        return [np.tanh(1.6 * (boom + svf(n, cut, 0.7, rate)[0] * air + n * crack
                               + ring * tone * 0.12)) * edge for n in (n1, n2)]


# --- Audio tracks ---------------------------------------------------------------------------

def read_clips(value):
    """The clips of an audio track ``[{"id", "at" (beats), "off", "len" (seconds)}]``, the
    wrong ones left out (``sanitizeAudio`` of the web app)."""
    out = []
    for c in value if isinstance(value, list) else ():
        if not isinstance(c, dict):
            continue
        try:
            at, off, length = (float(c[k]) for k in ("at", "off", "len"))
        except (KeyError, TypeError, ValueError):
            continue
        if all(map(math.isfinite, (at, off, length))) and length > 0:
            out.append({"id": c["id"] if isinstance(c.get("id"), str) else f"c{len(out)}gp2m",
                        "at": max(at, 0.0), "off": max(off, 0.0), "len": length})
    return out


class Clips:
    """An audio track: ``audio`` ``(n, 2)`` at the rate of the render and its clips. ``key``
    tells one recording from another."""

    def __init__(self, audio, clips, key):
        self.audio, self.clips = audio, clips
        self.digest = _digest(key, [(c["at"], c["off"], c["len"]) for c in clips])

    def __repr__(self):
        return f"Clips({self.digest})"

    def render(self, seconds, bpm, sample_rate):
        n = max(1, int(round(seconds * sample_rate)))
        out = np.zeros((n, 2), dtype=np.float32)
        fade = max(1, int(round(CLIP_FADE * sample_rate)))
        for c in self.clips:
            at = int(round(c["at"] * 60.0 / max(bpm, 1e-6) * sample_rate))
            off = int(round(c["off"] * sample_rate))
            count = min(int(round(c["len"] * sample_rate)), len(self.audio) - off, n - at)
            if count <= 0:
                continue
            i = np.arange(count)
            ramp = np.minimum(1.0, np.minimum(i / fade, (count - 1 - i) / fade))
            out[at:at + count] += self.audio[off:off + count] * ramp[:, None].astype(np.float32)
        return out


def panned(audio, pan):
    """A stereo sound moved to a side as the web app does (``StereoPannerNode``): the side it
    leaves goes into the other one, nothing is lost."""
    angle = (pan if pan > 0 else pan + 1.0) * math.pi / 2
    here, there = np.float32(math.cos(angle)), np.float32(math.sin(angle))
    left, right = audio[:, 0], audio[:, 1]
    sides = (left * here, right + left * there) if pan > 0 else (left + right * here, right * there)
    return np.stack(sides, axis=1)


# --- One loop, kept ---------------------------------------------------------------------------

KEEP = 12
_loops = OrderedDict()


def loop_of(source, seconds, bpm, sample_rate):
    """``source.render`` kept for the next renders (read-only)."""
    key = (repr(source), round(float(seconds), 6), round(float(bpm), 6), int(sample_rate))
    if key in _loops:
        _loops.move_to_end(key)
        return _loops[key]
    audio = source.render(float(seconds), float(bpm), int(sample_rate))
    audio.flags.writeable = False
    _loops[key] = audio
    while len(_loops) > KEEP:
        _loops.popitem(last=False)
    return audio
