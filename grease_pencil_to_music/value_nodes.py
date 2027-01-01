# SPDX-License-Identifier: GPL-3.0-or-later
"""The Valori of the Scrivania, without bpy: numbers that move along the loop.

Oscillatore, Numero, Passi, Casuale, Inverti, Trasla, Mappa and Liscia of the web app (``lfoAt``,
``stepsAt``, ``randAt``, ``valueSig``, ``paramFn``), with the same defaults and the same
random numbers. A grey wire ``{"from": value node, "param": key}`` drives the number
``key`` of another node: ``f:<node>:<setting>``, ``v:<track>`` (volume), ``p:<track>``
(pan). A value of its own (Numero, Passi, Casuale) sets the number inside its range; a
swing (Oscillatore) moves it around its setting. Times are fractions of the loop (0..1).
"""

import math

import numpy as np

from . import desk_graph

VALUES = ("lfo", "num", "steps", "rand", "inv", "shift", "map", "smooth", "env")
MATH = ("inv", "shift", "map", "smooth")  # they take value nodes into their Valore
DEFAULTS = {
    "lfo": {"rate": 1.0, "depth": 0.5, "shape": 0.0, "rand": 0.0},
    "num": {"value": 0.5},
    "steps": {"n": 8, "len": 0.5, "glide": 0.0, "v": "37bf73b5c84ae6a2"},
    "rand": {"len": 1.0, "glide": 0.0, "seed": 1},
    "inv": {"amount": 1.0},
    "shift": {"delay": 1.0, "offset": 0.0},
    "map": {"lo": 0.0, "hi": 1.0, "curve": 0.0, "steps": 0},
    "smooth": {"time": 0.5},
    "env": {"amount": -0.6, "release": 0.3},
}
RANGES = {"lfo": {"rate": (0.25, 16.0)}, "shift": {"delay": (-16.0, 16.0), "offset": (-1.0, 1.0)},
          "env": {"amount": (-1.0, 1.0)}, "transpose": {"semi": (-24, 24), "octs": (-3, 3)},
          "arp": {"oct": (1, 4), "gate": (0.05, 1.0)}, "map": {"curve": (-1.0, 1.0), "steps": (0, 16)},
          "smooth": {"time": (0.0, 4.0)}, "pfilter": {"lo": (21, 108), "hi": (21, 108)},
          "echo": {"reps": (1, 8), "esemi": (-12, 12)}, "len": {"lfac": (0.1, 4.0)},
          "vel": {"gain": (0.0, 2.0)}}
MAX_DEPTH = 6


def _clamp(v, low, high):
    return min(max(v, low), high)


def _imul(a, b):
    return ((a & 0xFFFFFFFF) * (b & 0xFFFFFFFF)) & 0xFFFFFFFF


def hash_rand(ident, n):
    """``hashRand`` of the web app (-1..1)."""
    h = (2166136261 ^ n) & 0xFFFFFFFF
    for ch in str(ident):
        h = _imul(h ^ ord(ch), 16777619)
    h = _imul(h ^ (h >> 13), 1274126177)
    return h / 4294967296 * 2 - 1


def rand_step(seed, i):
    """``randStep`` of the web app: 0..1 for (seed, step)."""
    h = _imul(int(seed), 0x9E3779B1) ^ _imul(i + 1, 0x85EBCA77)
    h = _imul(h ^ (h >> 16), 0x7FEB352D)
    h = _imul(h ^ (h >> 15), 0x846CA68B)
    h ^= h >> 16
    return (h & 0xFFFFFFFF) / 4294967296


class Graph:
    """The value wires of a desk. ``loop_beats``: beats in the loop; ``ranges``: optional
    ``key -> (low, high)`` for the numbers it knows better (the add-on's limits)."""

    def __init__(self, desk, loop_beats, ranges=None):
        desk = desk if isinstance(desk, dict) else {}
        self.extra = {x["id"]: x for x in desk.get("extra") or []
                      if isinstance(x, dict) and isinstance(x.get("id"), str)}
        muted = {k for k, p in (desk.get("nodes") or {}).items() if isinstance(p, dict) and p.get("m")}
        self.drivers = {}
        for link in desk_graph.through(desk):
            if not isinstance(link, dict) or not link.get("param") or link.get("mute"):
                continue
            x = self.extra.get(link.get("from"))
            if x is not None and x.get("kind") in VALUES and x["id"] not in muted:
                self.drivers.setdefault(link["param"], []).append(x)
        # The curves recorded in the app on the numbers of the nodes (``desk.auto``); those on
        # the volume and pan of a drawn track are keyframes in Blender.
        own = {x["id"] for x in self.extra.values() if x.get("kind") in ("gen", "audio")}
        self.auto = {}
        for key, points in (desk.get("auto") or {}).items() \
                if isinstance(desk.get("auto"), dict) else ():
            if not (key.startswith("f:") or key[:2] in ("v:", "p:") and key[2:] in own):
                continue
            points = sorted((float(p[0]), float(p[1])) for p in points
                            if isinstance(p, (list, tuple)) and len(p) >= 2
                            and all(isinstance(v, (int, float)) for v in p[:2])) \
                if isinstance(points, list) else ()
            if points:
                self.auto[key] = np.asarray(points, dtype=np.float64).T
        self.loop_beats = max(float(loop_beats), 1e-6)
        self.ranges = ranges
        self.env_data = {}  # Inviluppo id -> loudness along the loop (0..1), from the last render
        self.depth = 0

    # -- settings -----------------------------------------------------------------------
    def value(self, x, key):
        got = (x.get("set") or {}).get(key) if isinstance(x.get("set"), dict) else None
        if got is None or isinstance(got, bool):
            got = DEFAULTS.get(x.get("kind"), {}).get(key, 0.0)
        return got

    def range(self, key):
        found = self.ranges(key) if self.ranges else None
        if found:
            return found
        parts = key.split(":")
        if parts[0] in ("p", "lp"):
            return -1.0, 1.0
        if parts[0] == "lv":
            return 0.0, 1.5
        if parts[0] == "f" and len(parts) == 3:
            x = self.extra.get(parts[1])
            if x is not None and parts[2] in RANGES.get(x.get("kind"), {}):
                return RANGES[x["kind"]][parts[2]]
        return 0.0, 1.0

    def param_at(self, x, key, f):
        base = self.value(x, key)
        if self.depth > MAX_DEPTH:
            return base
        self.depth += 1
        try:
            fn = self.param_fn(f"f:{x['id']}:{key}", base)
            return fn(f - math.floor(f)) if fn else base
        finally:
            self.depth -= 1

    # -- the value nodes ------------------------------------------------------------------
    def lfo_at(self, x, f):
        rate = float(self.param_at(x, "rate", f))
        ph = f * (self.loop_beats / 4) * rate
        u = ph - math.floor(ph)
        shape = _clamp(float(self.param_at(x, "shape", f)), 0, 1)
        tri = 4 * u - 1 if u < 0.5 else 3 - 4 * u
        wave = -math.cos(2 * math.pi * u) * (1 - shape) + tri * shape
        k = math.floor(ph)
        a, b = hash_rand(x["id"], k), hash_rand(x["id"], k + 1)
        e = u if shape > 0.5 else (1 - math.cos(math.pi * u)) / 2
        r = _clamp(float(self.param_at(x, "rand", f)), 0, 1)
        depth = _clamp(float(self.param_at(x, "depth", f)), 0, 1)
        return depth * (wave * (1 - r) + (a + (b - a) * e) * r)

    def _step(self, x, i):
        digits = str(self.value(x, "v")).ljust(16, "8")
        try:
            return int(digits[i % 16], 16) / 15
        except ValueError:
            return 0.5

    def steps_at(self, x, f):
        n = int(_clamp(round(float(self.value(x, "n"))), 2, 16))
        length = _clamp(float(self.value(x, "len")), 1 / 8, 4)
        ph = f * self.loop_beats / length
        i = math.floor(ph)
        u = ph - i
        a = self._step(x, i % n)
        g = _clamp(float(self.param_at(x, "glide", f)), 0, 1)
        if not g or u < 1 - g:
            return a
        b = self._step(x, (i + 1) % n)
        k = (u - (1 - g)) / g
        return a + (b - a) * (1 - math.cos(math.pi * k)) / 2

    def rand_at(self, x, f):
        length = _clamp(float(self.value(x, "len")), 1 / 8, 4)
        n = max(1, round(self.loop_beats / length))
        ph = f * n
        i = math.floor(ph) % n
        u = ph - math.floor(ph)
        seed = int(self.value(x, "seed"))
        a = rand_step(seed, i)
        g = _clamp(float(self.param_at(x, "glide", f)), 0, 1)
        if not g or u < 1 - g:
            return a
        b = rand_step(seed, (i + 1) % n)
        k = (u - (1 - g)) / g
        return a + (b - a) * (1 - math.cos(math.pi * k)) / 2

    def sig(self, x, f, seen=None):
        """``(own, value)``: a value of its own (0..1) or a swing (-1..1), as ``valueSig``."""
        kind = x.get("kind")
        if kind == "num":
            return True, float(self.param_at(x, "value", f))
        if kind == "env":  # the loudness of what reaches it, times Quantità (envAt)
            d = self.env_data.get(x["id"])
            if d is None or not len(d):
                return False, 0.0
            amount = _clamp(float(self.param_at(x, "amount", f)), -1, 1)
            return False, amount * float(d[min(len(d) - 1, int(f * len(d)))])
        if kind == "steps":
            return True, self.steps_at(x, f)
        if kind == "rand":
            return True, self.rand_at(x, f)
        if kind in MATH:
            seen = set() if seen is None else seen
            if x["id"] in seen:
                return False, 0.0
            seen.add(x["id"])
            ins = self.drivers.get(f"f:{x['id']}:in", [])
            g = f - float(self.param_at(x, "delay", f)) / self.loop_beats if kind == "shift" else f
            at = g - math.floor(g)

            def total(t):
                own, v = False, 0.0
                for y in ins:
                    a, w = self.sig(y, t, seen)
                    if a:
                        own, v = True, w
                    else:
                        v += w
                return own, v
            if not ins:
                seen.discard(x["id"])
                return False, 0.0
            if kind == "smooth":  # the mean of the last Tempo beats
                w = _clamp(float(self.param_at(x, "time", f)), 0, 4) / self.loop_beats
                own, v = False, 0.0
                for i in range(12):
                    t = at - w * i / 11
                    a, q = total(t - math.floor(t))
                    own, v = own or a, v + q
                seen.discard(x["id"])
                return own, v / 12
            own, v = total(at)
            seen.discard(x["id"])
            if kind == "map":  # from Min to Max, bent by Curva, in Gradini steps
                u = _clamp(v if own else (v + 1) / 2, 0, 1)
                c = _clamp(float(self.param_at(x, "curve", f)), -1, 1)
                n = int(math.floor(_clamp(float(self.param_at(x, "steps", f)), 0, 16) + 0.5))
                if c:
                    u = u ** (2 ** (c * 2))
                if n >= 2:
                    u = math.floor(u * (n - 1) + 0.5) / (n - 1)
                lo = _clamp(float(self.param_at(x, "lo", f)), 0, 1)
                hi = _clamp(float(self.param_at(x, "hi", f)), 0, 1)
                return True, lo + u * (hi - lo)
            if kind == "inv":
                k = _clamp(float(self.param_at(x, "amount", f)), 0, 1)
                return (True, v + (1 - 2 * v) * k) if own else (False, v * (1 - 2 * k))
            o = _clamp(float(self.param_at(x, "offset", f)), -1, 1)
            return (True, _clamp(v + o, 0, 1)) if own else (False, v + o * 2)
        return False, self.lfo_at(x, f)

    # -- a number driven by them -------------------------------------------------------------
    def driven(self, key):
        return bool(self.drivers.get(key)) or key in self.auto

    def param_fn(self, key, base):
        """``f -> number`` of ``key`` along the loop, or None when no wire moves it."""
        drivers, auto = self.drivers.get(key, ()), self.auto.get(key)
        if not drivers and auto is None:
            return None
        low, high = self.range(key)

        def at(f):
            v = float(base) if auto is None else float(np.interp(f, auto[0], auto[1]))
            for x in drivers:
                own, a = self.sig(x, f)
                v = low + a * (high - low) if own else v + a * (high - low) / 2
            return _clamp(v, low, high)
        return at

    def curve(self, key, base, count):
        """``count`` values of ``key`` along one loop (None when nothing moves it)."""
        fn = self.param_fn(key, base)
        if fn is None:
            return None
        return np.array([fn(i / count) for i in range(count)], dtype=np.float64)


def loudness(audio, sample_rate, release):
    """The Inviluppo of a sound (the web app's deskEnvData): peaks every 1/100 s, a quick
    attack and a fall of ``release`` (0..1), twice round the loop so its start knows how its
    end fades, divided by the loudest. ``audio``: ``(n, 2)``."""
    audio = np.asarray(audio, dtype=np.float32)
    block = max(1, int(round(sample_rate / 100)))
    n = len(audio)
    cols = max(1, -(-n // block))
    level = np.zeros(cols * block, dtype=np.float32)
    if n:
        level[:n] = np.abs(audio[:, 0]) + np.abs(audio[:, 1]) if audio.ndim == 2 \
            else np.abs(audio)
    peaks = level.reshape(cols, block).max(axis=1)
    rel = math.exp(-block / sample_rate / (0.02 + _clamp(float(release), 0, 1) * 0.8))
    env = np.zeros(cols)
    lv = 0.0
    for _round in range(2):
        for k in range(cols):
            lv = max(float(peaks[k]), lv * rel)
            env[k] = lv
    top = env.max()
    return env / top if top > 0 else env
