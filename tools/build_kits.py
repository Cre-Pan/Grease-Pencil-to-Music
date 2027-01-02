# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the drum kits (jazz, rock, funk, lo-fi, 808, 909, cinema), the later recorded
instruments and the electronic sounds for films.

Recordings, all free to redistribute (CC0 1.0 unless noted):

    git clone https://github.com/sfzinstruments/virtuosity_drums                    # virt
    git clone https://github.com/sfzinstruments/karoryfer.swirly-drums              # swirly
    git clone https://github.com/sfzinstruments/karoryfer.gogodze-phu-vol-ii        # gogodze
    git clone https://github.com/sfzinstruments/karoryfer.growlybass                # growly
    git clone https://github.com/sfzinstruments/karoryfer.sneakybass                # sneaky
    git clone https://github.com/sfzinstruments/karoryfer.black-and-green-guitars   # green
    git clone https://github.com/sfzinstruments/karoryfer-bigcat.cello              # cello
    git clone https://github.com/sfzinstruments/karoryfer.scarypiano                # scary
    git clone https://github.com/sfzinstruments/aliexpress-erhu                     # erhu
    git clone https://github.com/sfzinstruments/jlearman.SteelDrum                  # steel (Unlicense)
    git clone https://github.com/sfzinstruments/jlearman.jRhodes3c                  # rhodes (CC BY 4.0)
    git clone https://github.com/sgossner/VCSL                                      # vcsl
    git clone https://github.com/sgossner/VSCO-2-CE                                 # vsco

    python tools/build_kits.py virt=path swirly=path ... [ID,ID,...]    # -> docs/app/samples/

The electronic sounds (808, 909, the synths, the impacts) are made here from oscillators and
noise: nothing is sampled from a machine or a film library.

A hit may have more than one recording, so that a hi-hat does not repeat the very same sound
(the app and the add-on choose: ``hitZone`` / ``synth.pick_hit``):

    [0]           one recording
    [0, 1]        two takes
    [0, 1, 2, 3]  two takes hit hard, two takes hit softly

Then run tools/build_web.py and tools/build_addon_instruments.py.
"""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_more_samples import in_tune, measured, retune, save_notes, thin, timpani_midi  # noqa: E402
from build_samples import APP, OUT, SR, cut, fresh, load, mp3, onset  # noqa: E402

ROOMS = OUT.parent / "rooms"
ROOTS = {}


# --- Tools ------------------------------------------------------------------------------

def rng(seed):
    return np.random.default_rng(seed)


def times(sec):
    return np.arange(int(sec * SR)) / SR


def noise(sec, seed=1):
    return rng(seed).standard_normal(int(sec * SR)) * 0.3


def mix(*parts):
    """Sum of sounds of any length; (sound, gain[, seconds later])."""
    parts = [p if isinstance(p, tuple) else (p, 1.0) for p in parts]
    shifts = [int((p[2] if len(p) > 2 else 0) * SR) for p in parts]
    out = np.zeros(max(len(p[0]) + s for p, s in zip(parts, shifts)))
    for p, s in zip(parts, shifts):
        out[s:s + len(p[0])] += p[0] * p[1]
    return out


def biquad(x, kind, f, q=0.707, db=0.0, times_=1):
    """The usual biquad (RBJ), applied through its frequency response (causal)."""
    w = 2 * np.pi * min(f, SR * 0.49) / SR
    c, alpha, amp = np.cos(w), np.sin(w) / (2 * q), 10 ** (db / 40)
    if kind == "low":
        b, a = [(1 - c) / 2, 1 - c, (1 - c) / 2], [1 + alpha, -2 * c, 1 - alpha]
    elif kind == "high":
        b, a = [(1 + c) / 2, -1 - c, (1 + c) / 2], [1 + alpha, -2 * c, 1 - alpha]
    elif kind == "band":
        b, a = [alpha, 0, -alpha], [1 + alpha, -2 * c, 1 - alpha]
    elif kind == "peak":
        b, a = [1 + alpha * amp, -2 * c, 1 - alpha * amp], [1 + alpha / amp, -2 * c, 1 - alpha / amp]
    else:  # high shelf
        r = 2 * np.sqrt(amp) * alpha
        b = [amp * ((amp + 1) + (amp - 1) * c + r), -2 * amp * ((amp - 1) + (amp + 1) * c),
             amp * ((amp + 1) + (amp - 1) * c - r)]
        a = [(amp + 1) - (amp - 1) * c + r, 2 * ((amp - 1) - (amp + 1) * c), (amp + 1) - (amp - 1) * c - r]
    n = 1 << int(np.ceil(np.log2(len(x) + SR // 2)))
    z = np.exp(-2j * np.pi * np.arange(n // 2 + 1) / n)
    h = (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)
    return np.fft.irfft(np.fft.rfft(x, n) * h ** times_, n)[:len(x)]


def low(x, f, q=0.707, n=1):
    return biquad(x, "low", f, q, times_=n)


def high(x, f, q=0.707, n=1):
    return biquad(x, "high", f, q, times_=n)


def band(x, f, q=1.0, n=1):
    return biquad(x, "band", f, q, times_=n)


def peak(x, f, db, q=1.0):
    return biquad(x, "peak", f, q, db)


def shelf(x, f, db):
    return biquad(x, "shelf", f, 0.707, db)


def norm(x, level=1.0):
    return x * (level / (np.max(np.abs(x)) or 1))


def envelope(x, seconds=0.1):
    """The level of ``x``, one value for every ``seconds``."""
    w = int(seconds * SR)
    return np.sqrt(np.mean(x[:len(x) // w * w].reshape(-1, w) ** 2, axis=1)) + 1e-9


def steady(x):
    """A held note without its dying end: the app and the add-on repeat it from 35% of its
    length to 0.45 s before its end, and that stretch must not fade."""
    e = envelope(x)
    held = np.nonzero(e > np.median(e[:max(4, len(e) * 2 // 3)]) * 10 ** (-5 / 20))[0]
    return x[:min(len(x), int((held[-1] + 1) * 0.1 * SR + 0.42 * SR))]


def even(x, amount=0.8):
    """Flattens the slow beating of the low notes of a wide synth."""
    e = envelope(x)
    e = np.convolve(np.pad(e, 1, mode="edge"), [0.25, 0.5, 0.25], "valid")
    g = np.interp(np.arange(len(x)), (np.arange(len(e)) + 0.5) * 0.1 * SR, (np.median(e) / np.maximum(e, np.median(e) * 0.2)) ** amount)
    return x * np.where(np.arange(len(x)) < 0.3 * SR, np.minimum(g, 1), g)


def fast(x, factor):
    """``x`` at ``factor`` times its rate, by its spectrum (no aliasing)."""
    n = len(x)
    m = int(n * factor)
    spec = np.fft.rfft(x)
    out = np.zeros(m // 2 + 1, dtype=complex)
    k = min(len(spec), len(out))
    out[:k] = spec[:k]
    return np.fft.irfft(out, m) * (m / n)


def drive(x, amount, bias=0.0):
    """Soft clipping, four times oversampled."""
    y = np.tanh(amount * fast(np.pad(x, (0, 64)), 4) + bias) - np.tanh(bias)
    return fast(y, 0.25)[:len(x)] / np.tanh(amount)


def squash(x, threshold=0.25, ratio=4.0, attack=0.004, release=0.09):
    """A compressor: envelope every millisecond, gain smoothed between."""
    hop = SR // 1000
    n = len(x) // hop + 1
    level = np.max(np.abs(np.pad(x, (0, n * hop - len(x)))).reshape(n, hop), axis=1)
    env, e = np.zeros(n), 0.0
    up, down = np.exp(-0.001 / attack), np.exp(-0.001 / release)
    for i, v in enumerate(level):
        k = up if v > e else down
        e = v + (e - v) * k
        env[i] = e
    gain = np.where(env > threshold, (env / threshold + 1e-9) ** (1 / ratio - 1), 1.0)
    return x * np.interp(np.arange(len(x)) / hop, np.arange(n), gain)


_irs = {}


def room(x, name="room", wet=0.3, longest=None, fade=0.1, dark=None):
    """``x`` in a recorded room (docs/app/rooms, the app's own)."""
    if name not in _irs:
        ir = load(ROOMS / f"{name}.mp3")
        ir = ir[onset(ir):]
        _irs[name] = ir / np.sqrt(np.sum(ir ** 2))
    ir = _irs[name]
    if longest:
        ir = cut(ir, longest, fade)
    if dark:
        ir = low(ir, dark)
    n = len(x) + len(ir)
    size = 1 << int(np.ceil(np.log2(n)))
    tail = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[:n]
    return mix((x, 1.0), (tail, wet))


def decay(sec, tau, attack=0.0):
    t = times(sec)
    e = np.exp(-t / tau)
    return e * np.clip(t / attack, 0, 1) if attack else e


def sweep(sec, start, end, tau, phase=0.0):
    """A sine that falls from ``start`` to ``end`` Hz."""
    f = end + (start - end) * np.exp(-times(sec) / tau)
    return np.sin(2 * np.pi * np.cumsum(f) / SR + phase)


def saw(freq, sec, phase=0.0, pulse=None):
    """A saw (or a pulse of that width) with its corners rounded (PolyBLEP)."""
    f = np.broadcast_to(np.asarray(freq, dtype=float), (int(sec * SR),)) / SR
    p = (phase + np.cumsum(f)) % 1.0

    def ramp(p):
        y = 2 * p - 1
        lo, hi = p < f, p > 1 - f
        a = p[lo] / f[lo]
        y[lo] -= a + a - a * a - 1
        b = (p[hi] - 1) / f[hi]
        y[hi] -= b * b + b + b + 1
        return y
    if pulse is None:
        return ramp(p)
    return ramp(p) - ramp((p + pulse) % 1.0)


def sweep_low(x, cutoff, order=4, res=0.0):
    """A low-pass whose cutoff (Hz, a curve as long as ``x``) moves: frame by frame."""
    size, hop = 2048, 512
    pad = np.pad(x, (size, size))
    win = np.hanning(size + 1)[:size]
    f = np.fft.rfftfreq(size, 1 / SR)
    starts = np.arange(0, len(pad) - size, hop)
    c = np.interp(starts + size / 2 - size, np.arange(len(x)), cutoff)[:, None]
    frames = np.lib.stride_tricks.sliding_window_view(pad, size)[::hop][:len(starts)] * win
    gain = 1 / np.sqrt(1 + (f / c) ** (2 * order)) + res * np.exp(-((f / c - 1) / 0.18) ** 2)
    done = np.fft.irfft(np.fft.rfft(frames, axis=1) * gain, size, axis=1) * win
    out, weight = np.zeros(len(pad)), np.zeros(len(pad))
    for s, frame in zip(starts, done):
        out[s:s + size] += frame
        weight[s:s + size] += win * win
    return (out / np.maximum(weight, 1e-3))[size:size + len(x)]


def players(x, count, seed, spread=0.018, tune=1.2):
    """A section: the same hit by several players, never quite together nor in tune."""
    r = rng(seed)
    return mix(*[(retune(x, r.uniform(-tune, tune)), r.uniform(0.6, 1.0), r.uniform(0, spread) if i else 0)
                 for i in range(count)])


def sound(root, path):
    x = load(ROOTS[root] / path)
    return x.astype(float)


def mics(root, pattern, gains):
    """A hit from its microphones together (kept in time), from its first sound."""
    x = mix(*[(sound(root, pattern.format(mic)), g) for mic, g in gains.items()])
    return x[onset(x):]


# --- Recorded kits -----------------------------------------------------------------------
# id: (root, path with {mic} {v} {r}, {mic: gain}, [(layer, take), ...], longest, fade, level, treatment)

V = "Samples/{{0}}/{0}/{{0}}_{1}.flac"
JAZZ_MICS = {"mid": 1.0, "oh": 0.8}
VR = "vl{v}_rr{r}"


def jazz(folder, name, takes, longest, fade, level, mic=None, after=None):
    return ("virt", V.format(folder, name), mic or JAZZ_MICS, takes, longest, fade, level, after)


def swirl(path, takes, longest, fade, level, mic=None, after=None):
    return ("swirly", "Samples/" + path + ".wav", mic or {"": 1.0}, takes, longest, fade, level, after)


def funk(name, takes, longest, fade, level, mic, after=None):
    return ("gogodze", "Samples/{0}_mic/" + name + "_" + VR + ".wav", mic, takes, longest, fade, level, after)


def four(hard, soft, a=1, b=2):
    return [(hard, a), (hard, b), (soft, a), (soft, b)]


def rock_kick(x):
    x = peak(peak(x, 64, 5, 1.2), 380, -8, 0.9)
    x = mix((x, 1.0), (high(drive(norm(x), 6), 1800), 0.35))
    return room(squash(norm(x), 0.4, 3), "room", 0.1, 0.25)


def rock_snare(x):
    x = shelf(peak(peak(high(x, 90), 312, -9, 3), 190, 4, 1.2), 3500, 9)
    x = squash(norm(x), 0.3, 3, 0.006, 0.12)
    return room(x, "room", 0.35, 0.45, 0.2)


def rock_tom(x):
    """The snare wires rattle under every tom of this kit: less of them, more drum."""
    spec = np.abs(np.fft.rfft(x[:SR // 2]))
    f = np.fft.rfftfreq(min(len(x), SR // 2), 1 / SR)
    body = f[np.argmax(np.where((f > 55) & (f < 220), spec, 0))]
    x = low(peak(peak(shelf(x, 1500, -12), body, 12, 1.2), 600, -5, 0.8), 9000)
    stick = high(x, 2500) * np.exp(-np.arange(len(x)) / SR / 0.03)
    return room(squash(norm(mix((x, 1.0), (stick, 2.5))), 0.35, 3, 0.008, 0.15), "room", 0.3, 0.6, 0.3)


def rock_rim(x):
    return rock_snare(peak(peak(x, 395, -9, 5), 1900, 4, 0.9))


def rock_hat(x):
    return shelf(high(x, 350), 6000, 2)


def funk_dry(x):
    return squash(norm(high(x, 40)), 0.4, 2.5)


def funk_low(x):
    return funk_dry(retune(x.astype(np.float32), -5).astype(float))


def funk_hat(x):
    return shelf(high(x, 500, n=2), 7000, 4)


def crush(x, rate=12000, bits=9):
    """As an old sampler: few samples a second, few bits."""
    k = np.arange(0, len(x), SR / rate).astype(int)
    steps = 2 ** (bits - 1)
    y = np.round(norm(low(x, rate * 0.48, n=2))[k] * steps) / steps
    held = y[np.minimum((np.arange(len(x)) * rate / SR).astype(int), len(y) - 1)]
    return low(held, rate * 0.55)


def lofi(x):
    x = retune(x.astype(np.float32), -1.5).astype(float)
    return high(drive(crush(x), 1.6), 45)


def lofi_bright(x):
    return high(drive(crush(x, 16000, 9), 1.4), 250)


def nine(x):
    """The 909's cymbals were six-bit recordings."""
    return high(crush(high(x, 3000, n=2), 30000, 6), 4000)


RECORDED = {
    # Jazz, with sticks: Virtuosity Drums
    "JZ_KICK": jazz("kick", "kick_snoff_" + VR, four(4, 2), 1.3, 0.5, 0.9, {"mid": 1.0, "kickmic": 0.5, "oh": 0.5}),
    "JZ_SNARE": jazz("snare", "snare_center_vl{v}", [(27, 0), (26, 0), (15, 0), (16, 0)], 1.1, 0.4, 0.85, {"mid": 1, "oh": 0.8, "snaremic": 0.5}),
    "JZ_STICK": jazz("snare", "snare_crossstick_vl{v}", [(12, 0), (13, 0), (7, 0), (8, 0)], 0.8, 0.3, 0.7),
    "JZ_HAT": jazz("hh", "hh_closed_" + VR, four(4, 2), 0.6, 0.2, 0.62, {"mid": 0.7, "oh": 1.0}),
    "JZ_OHAT": jazz("hh", "hh_open_" + VR, [(3, 1), (3, 2)], 2.6, 1.2, 0.62, {"mid": 0.7, "oh": 1.0}),
    "JZ_PEDAL": jazz("hh", "hh_pedal_" + VR, [(3, 1), (3, 2)], 0.6, 0.25, 0.5),
    "JZ_RIDE": jazz("ride", "ride_ride_" + VR, four(3, 2), 3.2, 1.6, 0.6, {"mid": 0.7, "oh": 1.0}),
    "JZ_BELL": jazz("ride", "ride_bell_" + VR, [(3, 1), (3, 2)], 3.0, 1.4, 0.6),
    "JZ_CRASH": jazz("crash", "crash_crash_" + VR, [(3, 1)], 4.5, 2.2, 0.7),
    "JZ_TOM_HI": jazz("htom", "htom_center_vl{v}", [(12, 0), (13, 0), (5, 0), (6, 0)], 1.5, 0.6, 0.8),
    "JZ_TOM_LO": jazz("ltom", "ltom_center_vl{v}", [(12, 0), (13, 0), (5, 0), (6, 0)], 2.0, 0.9, 0.8),
    # Rock: Swirly Drums, compressed and in a room
    "RK_KICK": swirl("marching_kick/marching_kick_" + VR + "_{0}", four(20, 14), 0.9, 0.3, 0.95, {"beater": 1.0, "reso": 0.9}, rock_kick),
    "RK_SNARE": swirl("snare_main/snare_hit_" + VR + "_{0}", four(12, 6), 1.3, 0.5, 0.9, {"top": 0.8, "btm": 1.0}, rock_snare),
    "RK_RIM": swirl("snare_edge/snare_edge_" + VR + "_{0}", [(9, 1), (9, 2)], 1.1, 0.4, 0.85, {"top": 0.8, "btm": 1.0}, rock_rim),
    "RK_HAT": swirl("hat_closed/hh_closed_" + VR, four(11, 5), 0.6, 0.25, 0.65, None, rock_hat),
    "RK_OHAT": swirl("hat_open/hh_open_" + VR, [(11, 1), (11, 2)], 2.4, 1.0, 0.68, None, rock_hat),
    "RK_RIDE": swirl("ride/ride_" + VR, four(13, 8), 2.6, 1.2, 0.6, None, rock_hat),
    "RK_CRASH": swirl("crash/crash_" + VR, [(12, 1), (12, 2)], 4.0, 1.8, 0.75, None, rock_hat),
    "RK_CHINA": swirl("china/china_" + VR, [(12, 1)], 3.5, 1.5, 0.7, None, rock_hat),
    "RK_TOM_HI": swirl("tom_vhi/tom_vhi_" + VR, [(9, 1), (9, 2)], 1.3, 0.5, 0.88, None, rock_tom),
    "RK_TOM_MID": swirl("tom_mhi/tom_mhi_" + VR, [(10, 1), (10, 2)], 1.5, 0.6, 0.88, None, rock_tom),
    "RK_TOM_LO": swirl("tom_floor/tom_floor_" + VR, [(12, 1), (12, 2)], 1.8, 0.8, 0.9, None, rock_tom),
    # Funk of the seventies, dry: Gogodze Phu Vol II (its cymbals from Swirly Drums)
    "FK_KICK": funk("ks", four(6, 3), 0.7, 0.3, 0.92, {"kick": 1.0, "front": 0.35}, funk_dry),
    "FK_SNARE": funk("sc", four(6, 3), 0.8, 0.35, 0.85, {"snare": 1.0, "oh": 0.5}, funk_dry),
    "FK_STICK": funk("ss", [(4, 1), (4, 2)], 0.4, 0.2, 0.7, {"snare": 1.0, "oh": 0.3}, funk_dry),
    "FK_HAT": funk("ht", four(5, 3), 0.35, 0.15, 0.6, {"oh": 1.0, "side": 0.6}, funk_hat),
    "FK_OHAT": funk("hh", [(4, 1), (4, 2)], 1.0, 0.5, 0.6, {"oh": 1.0, "side": 0.6}, funk_hat),
    "FK_RIDE": swirl("ride/ride_" + VR, [(12, 3), (12, 4)], 2.2, 1.2, 0.55),
    "FK_CRASH": swirl("splash/splash_" + VR, [(10, 1), (10, 2)], 2.2, 1.0, 0.65),
    "FK_TOM_HI": funk("th", [(5, 1), (5, 2)], 0.9, 0.4, 0.82, {"front": 0.7, "oh": 0.8}, funk_dry),
    "FK_TOM_LO": funk("tl", [(5, 1), (5, 2)], 1.3, 0.6, 0.85, {"front": 1.0, "oh": 0.5}, funk_low),
    "FK_BELL": swirl("cowbell/cowbell_" + VR, [(7, 1), (7, 2)], 0.6, 0.25, 0.6),
    # Lo-fi: the jazz kit through an old sampler
    "LF_KICK": jazz("kick", "kick_snoff_" + VR, [(4, 3), (4, 4)], 0.6, 0.3, 0.92, {"mid": 0.6, "kickmic": 1.0}, lofi),
    "LF_SNARE": jazz("snare", "snare_center_vl{v}", [(28, 0), (29, 0)], 0.6, 0.3, 0.8, None, lofi),
    "LF_STICK": jazz("snare", "snare_crossstick_vl{v}", [(12, 0), (13, 0)], 0.4, 0.2, 0.7, None, lofi),
    "LF_HAT": jazz("hh", "hh_closed_" + VR, [(3, 3), (3, 4)], 0.3, 0.15, 0.5, {"mid": 0.4, "oh": 1.0}, lofi_bright),
    "LF_OHAT": jazz("hh", "hh_open_" + VR, [(3, 3)], 0.9, 0.5, 0.5, {"mid": 0.4, "oh": 1.0}, lofi_bright),
    "LF_RIDE": jazz("ride", "ride_ride_" + VR, [(2, 3), (2, 4)], 1.5, 0.8, 0.45, {"mid": 0.4, "oh": 1.0}, lofi_bright),
    "LF_TOM": jazz("ltom", "ltom_center_vl{v}", [(12, 0)], 0.9, 0.5, 0.8, None, lofi),
    # the cymbals of the 909
    "E9_HAT": jazz("hh", "hh_closed_" + VR, [(4, 3)], 0.14, 0.09, 0.5, {"oh": 1.0}, nine),
    "E9_OHAT": jazz("hh", "hh_open_" + VR, [(4, 3)], 0.5, 0.3, 0.5, {"oh": 1.0}, nine),
    "E9_RIDE": jazz("ride", "ride_ride_" + VR, [(3, 3)], 1.6, 0.9, 0.5, {"oh": 1.0}, nine),
    "E9_CRASH": swirl("crash/crash_" + VR, [(12, 3)], 2.2, 1.2, 0.6, None, nine),
}


def recorded_hit(spec):
    root, path, gains, takes, longest, fade, level, after = spec
    out = []
    for v, r in takes:
        x = mics(root, path.replace("{v}", str(v)).replace("{r}", str(r)), gains)
        x = cut(x, longest + 1.0, 0.2)
        if after:
            x = after(x)
            x = x[onset(x):]
        out.append(norm(cut(x, longest, fade), level))
    return out


# --- Electronic kits ---------------------------------------------------------------------

def metal(sec, freqs, seed=0):
    r = rng(seed)
    return sum(saw(f, sec, r.uniform(), pulse=0.5) for f in freqs) / len(freqs)


CYMBAL = (205.3, 304.4, 369.6, 522.7, 540.0, 800.0)


def e8_kick():
    x = sweep(1.1, 130, 49, 0.018) * decay(1.1, 0.34)
    return drive(mix((x, 1.0), (low(noise(0.01, 3), 4000) * decay(0.01, 0.002), 0.5)), 1.3)


def e8_snare():
    body = np.sin(2 * np.pi * 180 * times(0.3)) * decay(0.3, 0.05) + 0.6 * np.sin(2 * np.pi * 330 * times(0.3)) * decay(0.3, 0.03)
    return mix((body, 0.7), (high(noise(0.35, 5), 1400) * decay(0.35, 0.075), 1.3))


def clap(seed, tail=0.08, f=1100):
    n = noise(0.5, seed)
    t = times(0.5)
    env = sum(np.where(t >= d, np.exp(-(t - d) / 0.006), 0) for d in (0, 0.010, 0.021)) + np.where(t >= 0.03, 0.8 * np.exp(-(t - 0.03) / tail), 0)
    return high(band(n, f, 1.1), 500) * env


def e8_hat(sec, tau):
    return high(band(metal(sec, [f * 1.35 for f in CYMBAL]), 9800, 0.9), 6500, n=2) * decay(sec, tau)


def e8_cymbal():
    m = metal(2.0, [f * 1.35 for f in CYMBAL])
    return mix((band(m, 3400, 1.5) * decay(2, 0.5), 0.6), (high(band(m, 9000, 0.8), 5000) * decay(2, 0.35), 1.0))


def e8_bell():
    m = saw(540, 0.6, 0.1, 0.5) + saw(800, 0.6, 0.4, 0.5)
    return band(m, 900, 0.9) * (0.5 * decay(0.6, 0.02) + 0.5 * decay(0.6, 0.14))


def tone_drum(sec, start, end, tau, ring, air=0.1, seed=7):
    x = sweep(sec, start, end, tau) * decay(sec, ring)
    return mix((x, 1.0), (low(noise(sec, seed), 2000) * decay(sec, ring * 0.3), air))


def e9_kick():
    x = sweep(0.7, 260, 50, 0.022) * decay(0.7, 0.13)
    click = high(noise(0.02, 11), 1500) * decay(0.02, 0.003)
    return drive(mix((x, 1.1), (click, 0.9)), 2.2)


def e9_snare():
    body = sweep(0.3, 330, 185, 0.02) * decay(0.3, 0.055) + 0.5 * sweep(0.3, 480, 330, 0.01) * decay(0.3, 0.03)
    n = noise(0.45, 13)
    air = low(n, 7500) * decay(0.45, 0.09) * 0.7 + high(n, 2500) * decay(0.45, 0.13)
    return drive(mix((body, 0.8), (air, 1.0)), 1.5)


def e9_rim():
    t = times(0.1)
    x = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((220, 0.5), (500, 1), (1000, 0.9))) * decay(0.1, 0.012)
    return drive(high(x, 200), 2.5)


ELECTRO = {
    "E8_KICK": (e8_kick, 0.75), "E8_SNARE": (e8_snare, 0.8),
    "E8_CLAP": (lambda: clap(17), 0.8),
    "E8_HAT": (lambda: e8_hat(0.16, 0.022), 0.5), "E8_OHAT": (lambda: e8_hat(0.8, 0.19), 0.5),
    "E8_CRASH": (e8_cymbal, 0.55), "E8_BELL": (e8_bell, 0.6),
    "E8_TOM_HI": (lambda: tone_drum(0.5, 210, 165, 0.05, 0.11), 0.8),
    "E8_TOM_LO": (lambda: tone_drum(0.8, 120, 82, 0.06, 0.2), 0.88),
    "E8_RIM": (lambda: band(mix(saw(1667, 0.06, 0, 0.5), (saw(455, 0.06, 0, 0.5), 0.8)), 1800, 0.8) * decay(0.06, 0.008), 0.6),
    "E8_SHAKER": (lambda: high(noise(0.09, 19), 5000, n=2) * decay(0.09, 0.016, 0.008), 0.45),
    "E9_KICK": (e9_kick, 0.72), "E9_SNARE": (e9_snare, 0.85), "E9_CLAP": (lambda: clap(23, 0.11, 1300), 0.85),
    "E9_RIM": (e9_rim, 0.65),
    "E9_TOM_HI": (lambda: tone_drum(0.5, 320, 180, 0.03, 0.13, 0.25), 0.85),
    "E9_TOM_LO": (lambda: tone_drum(0.7, 190, 92, 0.04, 0.2, 0.25), 0.9),
}


# --- Cinema: hits ------------------------------------------------------------------------

GIANT = "VSCO 1 Percussion/drums/other/ethnic/giant/"
TOMS = "Membranophones/Struck Membranophones/"
STRUCK = "Idiophones/Struck Idiophones/"


def start(x):
    return x[onset(x):]


def hall(x, wet=0.5, longest=3.0):
    return room(x, "concert", wet, longest, 1.2)


def taiko(files, seed):
    def one(name, k):
        x = start(sound("vsco", GIANT + name))
        x = retune(x.astype(np.float32), -3).astype(float)
        sub = sweep(0.9, 95, 52, 0.05) * decay(0.9, 0.22)
        x = mix((norm(players(x, 6, seed + k)), 1.0), (sub, 0.25))
        return hall(shelf(peak(x, 70, 4), 1500, 8), 0.55)
    return [one(n, k) for k, n in enumerate(files)]


def epic_kick(files, seed):
    out = []
    for k, name in enumerate(files):
        x = norm(players(start(sound("vcsl", TOMS + "Bass Drum 1/" + name)), 3, seed + k, 0.010, 0.8))
        sub = sweep(1.6, 80, 34, 0.08) * decay(1.6, 0.45)
        out.append(hall(mix((x, 1.0), (sub, 0.45), (band(drive(x, 6), 700, 0.5), 0.5), (high(drive(x, 6), 1800), 0.5)), 0.5))
    return out


def epic_tom(files, seed):
    return [hall(shelf(norm(players(start(sound("vcsl", TOMS + f)), 5, seed + k)), 2000, 5), 0.5)
            for k, f in enumerate(files)]


def epic_sticks():
    return [hall(norm(players(start(sound("vsco", GIANT + f"EthnicLargeStick_rimshot_{k}.wav")), 7, 60 + k, 0.014, 2.0)), 0.45, 2.0)
            for k in (1, 2)]


def metal_hit():
    parts = [(start(sound("vcsl", STRUCK + "Anvil/Anvil_Hit1_v3_rr1_Mid.wav")), -7),
             (start(sound("vcsl", STRUCK + "Brake Drum/BrakeDrum1_Hammer_v3_rr1_Mid.wav")), -12),
             (start(sound("vcsl", STRUCK + "Gong 1/gong_fff.wav"))[:SR * 4], -5)]
    x = mix(*[(norm(retune(p.astype(np.float32), s).astype(float)), g) for (p, s), g in zip(parts, (0.7, 0.9, 0.6))])
    return [hall(drive(norm(x), 1.8), 0.6)]


def impact():
    drum = norm(players(start(sound("vcsl", TOMS + "Bass Drum 1/BDrumNew_hit_v7_rr1_Sum.wav")), 4, 71, 0.01, 2))
    sub = sweep(4.5, 70, 27, 0.5) * decay(4.5, 1.1)
    blast = low(noise(2.5, 73), 1800) * decay(2.5, 0.35) + high(noise(2.5, 74), 3000) * decay(2.5, 0.08) * 0.6
    gong = norm(retune(start(sound("vcsl", STRUCK + "Gong 1/gong_fff.wav"))[:SR * 5].astype(np.float32), -9).astype(float))
    return [room(drive(mix((drum, 1.0), (high(drive(drum, 6), 300), 0.5), (sub, 0.6), (blast, 2.0), (gong, 0.9)), 1.6), "church", 0.6, 4.5, 2)]


def trailer_hit():
    drum = norm(start(sound("vcsl", TOMS + "Bass Drum 1/BDrumNew_hit_v7_rr2_Sum.wav")))
    t = 1.6
    brass = sum(saw(f * d, t, i * 0.17) for i, (f, d) in enumerate([(36.7, 1), (36.7, 1.006), (73.4, 0.995), (73.4, 1.004), (110, 1.002)]))
    brass = sweep_low(brass, 200 + 3500 * decay(t, 0.15)) * decay(t, 0.4)
    clang = high(noise(0.5, 77), 2500) * decay(0.5, 0.05)
    return [hall(drive(mix((drum, 1.0), (norm(brass), 0.9), (clang, 0.8)), 3.0), 0.5, 2.5)]


def sub_drop():
    x = sweep(4.0, 110, 24, 0.9) * decay(4.0, 1.5, 0.01)
    return [drive(mix((x, 1.0), (low(noise(4.0, 79), 300) * decay(4.0, 0.9), 0.4)), 1.6)]


def whoosh():
    sec = 1.8
    t = times(sec)
    shape = np.exp(-((t - 1.0) / 0.28) ** 2)
    x = sweep_low(high(noise(sec, 83), 150), 250 + 6500 * shape ** 1.5, 2)
    return [room(x * (shape + 0.04), "concert", 0.4, 1.5, 0.8)]


def reverse():
    crash = start(sound("swirly", "Samples/crash/crash_vl12_rr4.wav"))
    drum = norm(start(sound("vcsl", TOMS + "Bass Drum 1/BDrumNew_hit_v7_rr1_Sum.wav")))
    x = cut(hall(mix((norm(crash), 1.0), (drum, 0.5)), 0.7), 2.5, 0.8)
    x = x[::-1].copy()
    x[-int(0.02 * SR):] *= np.linspace(1, 0, int(0.02 * SR))
    return [x]


def swell():
    x = start(sound("vcsl", STRUCK + "Suspended Cymbal 2/susCymb2_cresc_4s.wav"))
    return [high(x, 120)]


def heart():
    def beat(f, a):
        return low(sweep(0.35, f * 1.9, f, 0.03) * decay(0.35, 0.07, 0.004), 220) * a
    return [room(mix((beat(46, 1.0), 1.0), (beat(54, 0.7), 1.0, 0.24)), "room", 0.25, 0.6, 0.3)]


def tick():
    def one(f, seed):
        t = times(0.12)
        x = sum(a * np.sin(2 * np.pi * f * k * t) for k, a in ((1, 1), (1.83, 0.7), (2.9, 0.5))) * decay(0.12, 0.006)
        return room(mix((x, 1.0), (high(noise(0.03, seed), 3500) * decay(0.03, 0.002), 1.2)), "room", 0.3, 0.4, 0.2)
    return [one(2350, 89), one(1900, 91)]


def pulse_hit():
    sec = 0.45
    x = saw(55, sec) + saw(55.3, sec, 0.3) + 0.6 * saw(110.2, sec, 0.6, 0.5)
    return [room(drive(sweep_low(x, 120 + 2600 * decay(sec, 0.05), 4, 0.8) * decay(sec, 0.13), 1.6), "room", 0.2, 0.5, 0.3)]


def glitch():
    r = rng(97)
    sec = 0.5
    x = np.zeros(int(sec * SR))
    for at in np.cumsum(r.uniform(0.01, 0.06, 14)):
        n = int(r.uniform(0.004, 0.03) * SR)
        i = int(at * SR)
        if i + n < len(x):
            f = r.choice([180, 420, 950, 2100, 5200])
            x[i:i + n] += np.sign(np.sin(2 * np.pi * f * np.arange(n) / SR)) * r.uniform(0.3, 1) if r.uniform() < 0.6 else r.standard_normal(n) * 0.4
    return [room(high(crush(x, 16000, 6), 150), "room", 0.2, 0.4, 0.2)]


def rustle():
    """Cloth moving: short crackling grains under a slow gesture."""
    out = []
    for seed in (101, 103):
        sec = 0.9
        t = times(sec)
        r = rng(seed)
        grains = np.interp(t * 70, np.arange(80), r.uniform(0, 1, 80) ** 3)
        slow = np.sin(np.pi * t / sec) ** 1.5 * (0.5 + 0.5 * np.interp(t * 6, np.arange(8), r.uniform(0, 1, 8)))
        x = (peak(high(noise(sec, seed), 1100), 3200, 7, 0.8) * (0.15 + grains)) * slow
        out.append(room(low(x, 9000), "room", 0.25, 0.3, 0.2))
    return out


def swish():
    out = []
    for seed, top in ((107, 5200), (109, 4200)):
        sec = 0.5
        t = times(sec)
        shape = np.exp(-((t - 0.2) / 0.07) ** 2)
        x = sweep_low(high(noise(sec, seed), 400), 500 + top * shape, 2) * (shape + 0.01)
        out.append(room(peak(x, 1800, 5, 1.2), "room", 0.3, 0.5, 0.3))
    return out


def own(ident, note, shift=0.0):
    """One of the recordings already in the app."""
    x = load(OUT / ident / f"{note}.mp3")
    return retune(x[onset(x):], shift).astype(float)


def accent():
    """The whole orchestra on one short note (D): strings, brass, timpani and bass drum."""
    def near(ident, want):
        have = sorted(int(p.stem) for p in (OUT / ident).glob("*.mp3"))
        n = min(have, key=lambda k: abs(k - want))
        return norm(own(ident, n, want - n))
    parts = [(near("CELLO_STAC", 38), 0.9), (near("CELLO_STAC", 50), 0.8), (near("VIOLA_STAC", 62), 0.6),
             (near("VIOLIN_STAC", 74), 0.5), (near("TROMBONE_STAC", 50), 0.9), (near("TROMBONE_STAC", 57), 0.6),
             (near("TRUMPET_STAC", 62), 0.5), (near("TIMPANI", 38), 0.9), (norm(own("GRANCASSA", 0)), 0.7)]
    x = mix(*[(p, g, 0.004 * (k % 4)) for k, (p, g) in enumerate(parts)])
    return [hall(squash(norm(x), 0.4, 2.5), 0.6)]


def stinger():
    """A fright: high strings a semitone apart, all at once."""
    sec = 2.6
    t = times(sec)
    r = rng(113)
    x = sum(saw(hz(n + r.uniform(-0.25, 0.25) + 0.3 * np.sin(2 * np.pi * r.uniform(5, 7) * t + k)), sec, r.uniform())
            for k, n in enumerate((74, 75, 79, 80, 81, 85, 86, 87)))
    x = high(low(x, 6500), 500) * (0.25 + 0.75 * np.exp(-t / 0.35)) * rise(sec, 0.006)
    thud = sweep(1.5, 90, 38, 0.06) * decay(1.5, 0.35)
    return [hall(mix((norm(x), 0.9), (thud, 0.3)), 0.7)]


CINEMA = {  # id: (how, longest, fade, level)
    "CN_TAIKO": (lambda: taiko(["mallet/EthnicLargeMallet_hit_ff_1.wav", "mallet/EthnicLargeMallet_hit_ff_2.wav",
                                "sticks/EthnicLargeSticks_hit_mf_1.wav", "sticks/EthnicLargeSticks_hit_mf_2.wav"], 31), 2.4, 1.0, 0.92),
    "CN_KICK": (lambda: epic_kick(["BDrumNew_hit_v7_rr1_Sum.wav", "BDrumNew_hit_v7_rr2_Sum.wav"], 41), 2.8, 1.2, 0.95),
    "CN_TOMS": (lambda: epic_tom(["Tom 2/Mallet/TomL_HitM_v4_rr1_Mid.wav", "Tom 2/Mallet/TomL_HitM_v4_rr2_Mid.wav",
                                  "Tom 2/Mallet/TomL_HitM_v3_rr1_Mid.wav", "Tom 2/Mallet/TomL_HitM_v3_rr2_Mid.wav"], 51), 2.2, 1.0, 0.9),
    "CN_STICKS": (epic_sticks, 1.2, 0.6, 0.75),
    "CN_METAL": (metal_hit, 3.5, 1.5, 0.8),
    "CN_IMPACT": (impact, 5.0, 2.2, 0.95),
    "CN_HIT": (trailer_hit, 2.4, 1.0, 0.92),
    "CN_SUB": (sub_drop, 4.0, 1.2, 0.95),
    "CN_WHOOSH": (whoosh, 2.2, 0.6, 0.7),
    "CN_REVERSE": (reverse, 2.5, 0.01, 0.7),
    "CN_SWELL": (swell, 7.0, 2.0, 0.75),
    "CN_HEART": (heart, 0.9, 0.3, 0.9),
    "CN_TICK": (tick, 0.4, 0.2, 0.6),
    "CN_PULSE": (pulse_hit, 0.7, 0.3, 0.8),
    "CN_RUSTLE": (rustle, 1.0, 0.2, 0.55),
    "CN_SWISH": (swish, 0.7, 0.25, 0.65),
    "CN_ACCENT": (accent, 2.6, 1.2, 0.92),
    "CN_STING": (stinger, 3.2, 1.4, 0.8),
    "CN_GLITCH": (glitch, 0.7, 0.2, 0.55),
}


# --- Recorded instruments ----------------------------------------------------------------
# as SETS of build_more_samples: (source, folder, pattern, layers, longest, fade, gap)
SETS = {
    "EBASS": ("growly", "sustain", r"^([a-g]b?\d)_(f|p)_rr1\.wav", ("f", "p"), 4.5, 1.0, 2),
    "JBASS": ("sneaky", "Samples/finger", r"_([a-g]b?\d)_finger_rr1\.wav", (), 2.4, 0.6, 3),
    "ERHU": ("erhu", "Samples/sus", r"_([a-g]b?\d)_sus_rr1\.wav", (), 3.2, 0.2, 2),
    "CELLO_SOLO": ("cello", "Samples/sus", r"^([A-G]b?\d)_(mf|f)_d\.wav", ("mf", "f"), 4.5, 0.3, 3),
    "SAX_SOP": ("vcsl", "Aerophones/Reed Aerophones/Saxello/Vibrato", r"_([A-G]#?\d)_vl2_rr1\.wav", (), 4.0, 0.3, 2),
    "ORGAN_FULL": ("vcsl", "Aerophones/Edge-blown Aerophones/Pipe Organ/Loud", r"_([A-G]#?\d)\.wav", (), 4.5, 0.4, 5),
    "SCARYPIANO": ("scary", "Samples/horror/piano med", r"^([A-G]b?\d)-49-96", (), 6.0, 1.5, 5),
}


# The pitch is measured one file at a time and a weak fundamental fools it: these octaves were
# read from the partials (the open E of a double bass is 28, not 88)
OCTAVES = {"JBASS": -60, "ORGAN_FULL": 12, "SCARYPIANO": -12}


def late(x, part=0.5):
    """From where a slow sound has reached ``part`` of its level, with a short rise."""
    hop = SR // 50
    e = np.sqrt(np.mean(x[:len(x) // hop * hop].reshape(-1, hop) ** 2, axis=1))
    i = max(0, int(np.argmax(e > part * np.percentile(e, 95))) * hop)
    y = x[i:].copy()
    n = int(0.06 * SR)
    y[:n] *= np.linspace(0, 1, n)
    return y


def slow_set(folder, pattern, lowest=0, shift=None):
    out = []
    for midi, x in measured(ROOTS["vcsl"], folder, pattern, ()):
        if midi >= lowest:
            out.append((midi, cut(late(in_tune(midi, x)), 5.0, 0.4)))
    return out


def timpani_roll():
    out = {}
    for f in sorted((ROOTS["vcsl"] / (TOMS + "Timpani 1/Roll")).glob("*_Roll_v[45]_rr1_Sum.wav")):
        x = load(f)
        x = late(x[onset(x):], 0.6)
        heard = timpani_midi(x)
        if heard is None:
            continue
        note = int(round(heard))
        out[note] = cut(retune(x, note - heard), 5.0, 0.4)
    return sorted(out.items())


def steel():
    picked = {}
    for f in sorted((ROOTS["steel"] / "flac").glob("*.flac")):
        m = re.match(r"(?:SteelDrum|jsdb)_(\d{3})_.*_(\d)a?\.flac$", f.name)
        if m and m.group(2) in "321":
            rank = "321".index(m.group(2))
            if int(m.group(1)) not in picked or rank < picked[int(m.group(1))][0]:
                picked[int(m.group(1))] = (rank, f)
    notes = []
    for midi, (_rank, f) in sorted(picked.items()):
        x = load(f)
        notes.append((midi, cut(x[onset(x):], 2.2, 0.6)))
    return thin(notes, 3)


def rhodes():
    """Each recording ends in a short loop: it goes round while it dies away."""
    folder = ROOTS["rhodes"] / "jRhodes3c-looped-flac-sfz"
    text = (folder / "_jRhodes-mono-looped.sfz").read_text()
    loops = {}
    for block in text.split("<region>")[1:]:
        get = {k: v.strip() for k, v in re.findall(r"^\s*(\w+)=(.+)$", block, re.M)}
        if "sample" in get:
            loops[get["sample"]] = (int(get.get("loop_start", 0)), int(get.get("loop_end", 0)))
    notes = {}
    for name, (a, b) in loops.items():
        midi, ident = int(name[3:6]), name.split("_")[-1].split("-")[0]
        rank = {"2": 0, "1": 1, "4": 2}.get(ident[0], 9)  # 2: medium; the highest keys have others
        if midi not in notes or rank < notes[midi][0]:
            notes[midi] = (rank, name, a, b)
    out = []
    for midi, (_rank, name, a, b) in sorted(notes.items()):
        raw = load(folder / name).astype(float)
        need = int(5.5 * SR)
        if b > a and len(raw) < need:
            x = raw[:b + 1]
            loop = raw[a:b + 1]
            x = np.concatenate([x] + [loop] * ((need - len(x)) // len(loop) + 1))
        else:
            x = raw
        t = np.arange(len(x)) / SR
        x = x * np.where(t < 0.8, 1, np.exp(-(t - 0.8) / (2.6 - midi * 0.014)))
        x = x[onset(x):]
        out.append((midi, cut(x, 5.0, 1.0)))
    return out


def amp(x, gain):
    """A guitar amplifier and its speaker."""
    x = peak(high(norm(x), 110), 800, 5, 0.7)
    x = drive(squash(x, 0.15, 3, 0.003, 0.2), gain, 0.15)
    x = drive(high(x, 90), 2.0)
    x = low(low(peak(peak(x, 2600, 5, 1.0), 420, -4, 0.9), 4600, 0.9), 5200, 0.7, n=2)
    return high(x, 75)


def guitar(folder, pattern, gain, longest, fade, gap):
    return [(m, cut(amp(x[:int(SR * (longest + 0.5))].astype(float), gain), longest, fade))
            for m, x in thin([(m, in_tune(m, x)) for m, x in measured(ROOTS["green"], folder, pattern, ())], gap)]


def power():
    """Power chords: root, fifth and octave through one amplifier, so that they growl together."""
    notes = dict(measured(ROOTS["green"], "Samples/green/ord", r"_([a-g]b?\d)_f_rr1\.wav", ()))
    def near(m):
        n = min(notes, key=lambda k: abs(k - m))
        return norm(retune(in_tune(n, notes[n]), m - n)[:int(SR * 5.5)].astype(float))
    return [(m, cut(amp(mix((near(m), 1.0), (near(m + 7), 0.9, 0.004), (near(m + 12), 0.7, 0.009)), 11), 5.0, 0.8))
            for m in range(40, 65, 4)]


def solo():
    """A lead guitar that keeps singing: very compressed, with a little feedback and echo."""
    out = []
    for m, x in guitar("Samples/green/ord", r"_([a-g]b?\d)_f_rr1\.wav", 40, 5.5, 0.3, 4):
        if m < 52:
            continue
        x = squash(x.astype(float), 0.08, 8, 0.003, 0.3)
        t = np.arange(len(x)) / SR
        rms = np.sqrt(np.mean(x[:SR] ** 2))
        x = x + rms * 0.5 * np.sin(2 * np.pi * hz(m + 12) * t) * np.clip((t - 0.8) / 1.5, 0, 1)
        out.append((m, cut(room(x, "concert", 0.22, 1.8, 0.9), 5.5, 0.3)))
    return out


def rock_bass():
    notes = measured(ROOTS["growly"], "sustain", r"^([a-g]b?\d)_(ff|f)_rr1\.wav", ("ff", "f"))
    out = []
    for m, x in thin([(m, in_tune(m, x)) for m, x in notes], 2):
        x = norm(x.astype(float))
        dirt = low(peak(drive(high(squash(x, 0.2, 4), 180), 9), 1400, 4), 4200, n=2)
        out.append((m, cut(squash(mix((low(x, 250), 1.0), (norm(dirt), 0.55)), 0.3, 3), 4.0, 0.8)))
    return out


def rock_organ(m):
    """A drawbar organ pushed into a rotating speaker."""
    sec = 5.0
    t = times(sec)
    turn = np.sin(2 * np.pi * 6.6 * t)
    vib = np.cumsum(2 * np.pi * hz(m + 0.13 * turn)) / SR
    x = sum(a * np.sin(k * vib) for k, a in ((0.5, 0.8), (1.5, 0.7), (1, 1.0), (2, 0.6), (3, 0.3), (4, 0.25), (8, 0.12)) if hz(m) * k < 14000)
    click = high(noise(0.02, m), 2000) * decay(0.02, 0.004)
    x = drive(norm(mix((x, 1.0), (click, 1.2))), 3.2) * (1 - 0.22 * (0.5 + 0.5 * turn))
    return room(low(x, 5200) * rise(sec, 0.004), "room", 0.25, 0.8, 0.4)


MADE = {
    "GUITAR_POWER": power,
    "GUITAR_LEAD": solo,
    "BASS_DIST": rock_bass,
    "RHODES": rhodes,
    "STEELDRUM": steel,
    "GUITAR_DIST": lambda: guitar("Samples/green/ord", r"_([a-g]b?\d)_f_rr1\.wav", 14, 5.0, 0.8, 4),
    "GUITAR_MUTE": lambda: guitar("Samples/green/stac", r"_([a-g]b?\d)_rr1\.wav", 9, 0.8, 0.2, 4),
    "GLASSES": lambda: slow_set("Idiophones/Friction Idiophones/Wine Glasses/Sustains/Slow", r"_([A-G]#?\d)_Slow"),
    "VIBES_BOW": lambda: slow_set(STRUCK + "Vibraphone/Bowed", r"_([A-G]#?\d)_rr1", 50),
    "TIMPANI_ROLL": timpani_roll,
}


# --- Electronic instruments for films ----------------------------------------------------

def hz(midi):
    return 440 * 2 ** ((midi - 69) / 12)


def wobble(sec, seed, depth, rate=0.4):
    """A slow random drift, in semitones."""
    r = rng(seed)
    n = int(sec * rate) + 3
    return np.interp(times(sec) * rate, np.arange(n), r.uniform(-depth, depth, n))


def stack(midi, sec, cents, seed, drift=0.04, pulse=None):
    r = rng(seed)
    return sum(saw(hz(midi + c / 100 + wobble(sec, seed + 7 * i, drift)), sec, r.uniform(), pulse)
               for i, c in enumerate(cents)) / np.sqrt(len(cents))


def chorus(x, seed=0, depth=0.004, mix_=0.6):
    """Three moving delays: the string machines' ensemble."""
    t = np.arange(len(x))
    out = x.copy()
    for k in range(3):
        d = 0.009 + depth * (0.5 + 0.5 * np.sin(2 * np.pi * (0.6 * t / SR + k / 3))) + 0.0006 * np.sin(2 * np.pi * (5.8 * t / SR + k / 3))
        out += mix_ * np.interp(t - d * SR, t, x, left=0)
    return out / (1 + 2 * mix_)


def rise(sec, attack, power=1.0):
    return np.clip(times(sec) / attack, 0, 1) ** power


def braam(m):
    sec = 5.0
    x = stack(m, sec, (-14, -5, 0, 6, 13), m) + 0.8 * stack(m - 12, sec, (-6, 0, 7), m + 50) + 0.5 * stack(m + 7, sec, (-4, 5), m + 90)
    env = rise(sec, 0.05) * (0.45 + 0.55 * np.exp(-times(sec) / 1.4))
    x = sweep_low(x, 140 + 4200 * rise(sec, 0.16, 2) * np.exp(-times(sec) / 1.3) + 260, 3, 0.4)
    x = drive(norm(x * env), 4.5)
    return room(x, "church", 0.45, 3.0, 1.5)


def cinepad(m):
    sec = 7.0
    x = stack(m, sec, (-11, -4, 3, 10), m, 0.08) + 0.5 * stack(m + 12, sec, (-7, 7), m + 31, 0.08)
    x = sweep_low(x, hz(m) * 2.5 + 900 + 700 * np.sin(2 * np.pi * 0.17 * times(sec) + m), 2)
    return room(chorus(x) * rise(sec, 0.35), "church", 0.7, 3.5, 1.5)


def drone(m):
    sec = 7.0
    t = times(sec)
    beat = 1 + 0.35 * np.sin(2 * np.pi * 0.31 * t + m)
    x = stack(m, sec, (-9, 0, 8), m, 0.06) * 0.8 + np.sin(2 * np.pi * hz(m - 12) * t) * 1.2
    x = sweep_low(x, 220 + 180 * np.sin(2 * np.pi * 0.11 * t) + 0.5 * hz(m), 3, 0.6) * beat
    air = band(noise(sec, m), hz(m) * 6, 9) * 0.9 + low(noise(sec, m + 3), 160) * 0.5
    return room(drive(norm(mix(x, (air, 0.9))), 2.0) * rise(sec, 0.3), "church", 0.6, 3.5, 1.5)


def cs(m):
    """The brass of the big polyphonic synths: the filter opens as a player blows."""
    sec = 6.0
    t = times(sec)
    vib = 0.14 * np.clip((t - 0.7) / 0.9, 0, 1) * np.sin(2 * np.pi * 5.1 * t)
    x = sum(saw(hz(m + c / 100 + vib), sec, i * 0.31) for i, c in enumerate((-7, 0, 6))) + 0.4 * saw(hz(m), sec, 0.2, 0.35)
    bright = 0.35 + 0.65 * np.exp(-np.maximum(t - 0.25, 0) / 0.9)
    x = sweep_low(x, 300 + (1500 + 4.5 * hz(m)) * rise(sec, 0.22, 1.6) * bright, 2, 0.5)
    return room(chorus(x, mix_=0.4) * rise(sec, 0.07), "church", 0.4, 2.8, 1.2)


def solina(m):
    sec = 5.5
    x = saw(hz(m), sec) + 0.8 * saw(hz(m + 12), sec, 0.37)
    x = chorus(high(low(x, 5200), 180), depth=0.005, mix_=0.9)
    return room(x * rise(sec, 0.12), "concert", 0.2, 2.0, 1.0)


def analog_bass(m):
    sec = 3.0
    x = saw(hz(m), sec) + 0.8 * saw(hz(m + 0.06), sec, 0.4, 0.5) + 0.7 * saw(hz(m - 12), sec, 0.2, 0.5)
    x = sweep_low(x, hz(m) * 2 + 3200 * np.exp(-times(sec) / 0.16), 4, 1.2)
    return drive(norm(x * (0.35 + 0.65 * np.exp(-times(sec) / 0.5))), 1.8)


def sub_bass(m):
    sec = 4.0
    t = times(sec)
    return drive(np.sin(2 * np.pi * hz(m) * t) + 0.12 * np.sin(4 * np.pi * hz(m) * t), 1.5) * rise(sec, 0.006)


def crystal(m):
    """Glassy bells with a halo."""
    sec = 5.0
    t = times(sec)
    f = hz(m)
    x = sum(a * np.sin(2 * np.pi * f * k * t + 2.2 * d * np.sin(2 * np.pi * f * k * 3.01 * t) * np.exp(-t / 0.25)) * np.exp(-t / tau)
            for k, a, d, tau in ((1, 1, 0.5, 1.5), (2.003, 0.45, 0.3, 1.0), (4.02, 0.2, 0.2, 0.6), (6.8, 0.1, 0, 0.3)) if f * k < 16000)
    return room(x * rise(sec, 0.002), "church", 0.9, 4.0, 2.0)


def syn_pluck(m):
    sec = 1.8
    x = stack(m, sec, (-8, 0, 8), m, 0.0) + 0.5 * saw(hz(m), sec, 0.1, 0.3)
    x = sweep_low(x, hz(m) * 1.3 + 6500 * np.exp(-times(sec) / 0.07), 3, 0.7) * np.exp(-times(sec) / 0.28)
    return room(x, "concert", 0.35, 1.6, 0.8)


def lead(m):
    sec = 5.0
    t = times(sec)
    vib = 0.18 * np.clip((t - 0.35) / 0.5, 0, 1) * np.sin(2 * np.pi * 5.6 * t)
    x = saw(hz(m + vib), sec) + 0.9 * saw(hz(m + 0.07 + vib), sec, 0.4) + 0.5 * saw(hz(m - 12 + vib), sec, 0.7, 0.5)
    x = drive(norm(sweep_low(x, np.full(len(x), 1500 + 3.2 * hz(m)), 3, 0.9)), 1.7)
    return room(x * rise(sec, 0.012), "concert", 0.18, 1.8, 0.9)


def ether(m):
    """A far choir without words: saws through the mouth of an "ah" that turns into "oh"."""
    sec = 7.0
    t = times(sec)
    r = rng(m)
    src = sum(saw(hz(m + c / 100 + wobble(sec, m + 11 * i, 0.12, 1.5) + 0.12 * np.sin(2 * np.pi * r.uniform(4.6, 5.8) * t + i)), sec, r.uniform())
              for i, c in enumerate((-16, -7, 0, 8, 15))) + noise(sec, m) * 0.8
    ah = sum(band(src, f, q) * a for f, q, a in ((760, 7, 1.0), (1180, 9, 0.7), (2700, 11, 0.35), (3300, 12, 0.25)))
    oh = sum(band(src, f, q) * a for f, q, a in ((430, 7, 1.0), (820, 9, 0.6), (2600, 11, 0.15)))
    turn = 0.5 - 0.5 * np.cos(2 * np.pi * 0.14 * t)
    x = ah * (1 - turn) + oh * turn + low(src, hz(m) * 1.4) * 0.15
    return room(x * rise(sec, 0.3), "church", 0.9, 4.0, 1.8)


SYNTHS = {  # id: (how, notes, longest, fade)
    "ORGAN_ROCK": (rock_organ, range(36, 91, 6), 5.0, 0.3),
    "BRAAM": (braam, range(28, 53, 4), 5.0, 1.2),
    "CINEPAD": (cinepad, range(36, 91, 6), 6.5, 0.4),
    "DRONE": (drone, range(24, 61, 6), 6.5, 0.4),
    "CSBRASS": (cs, range(36, 85, 6), 5.5, 0.4),
    "SOLINA": (solina, range(36, 91, 6), 5.0, 0.4),
    "ABASS": (analog_bass, range(24, 61, 4), 2.8, 0.5),
    "SUBBASS": (sub_bass, range(24, 55, 6), 4.0, 0.3),
    "CRYSTAL": (crystal, range(48, 97, 6), 5.0, 1.5),
    "SYNPLUCK": (syn_pluck, range(36, 97, 6), 2.2, 0.8),
    "LEAD": (lead, range(36, 91, 6), 5.0, 0.3),
    "ETHER": (ether, range(42, 85, 6), 6.5, 0.4),
}

CREDITS = """
Drum kits and later instruments (tools/build_kits.py), CC0 1.0 unless noted, from
https://github.com/sfzinstruments:
Virtuosity Drums (Versilian Studios and Karoryfer Samples, played by Austin McMahon), jazz and
lo-fi kits and the 909's cymbals; Swirly Drums (Karoryfer), rock kit; Gogodze Phu Vol II (Karoryfer), funk kit;
Growlybass, Sneakybass, Black And Green Guitars, Scarypiano (Karoryfer); the cello of Karoryfer
and Bigcat; the erhu of aliexpress-erhu. Steel drum: Jeff Learman (jlearman.SteelDrum, Unlicense).
Electric piano: samples based on jRhodes3c / jRhodes3d by Jeff Learman
(https://github.com/sfzinstruments/jlearman.jRhodes3d), CC BY 4.0, shortened and levelled.
The 808 and 909 style drums, the synths and the film effects are synthesized by
tools/build_kits.py.
"""


def save_hits(ident, hits):
    fresh(ident)
    for k, x in enumerate(hits):
        mp3(x, OUT / ident / f"{k}.mp3")
    size = sum(p.stat().st_size for p in (OUT / ident).iterdir())
    print(f"{ident}: {len(hits)} hits, {len(hits[0]) / SR:.1f} s, {size / 1e3:.0f} kB", flush=True)
    return list(range(len(hits)))


def build(ident):
    if ident in RECORDED:
        return save_hits(ident, recorded_hit(RECORDED[ident]))
    if ident in ELECTRO:
        how, level = ELECTRO[ident]
        x = how()
        return save_hits(ident, [norm(cut(x, len(x) / SR, min(0.03, len(x) / SR / 4)), level)])
    if ident in CINEMA:
        how, longest, fade, level = CINEMA[ident]
        return save_hits(ident, [norm(cut(x, longest, fade), level) for x in how()])
    if ident in SETS:
        source, folder, pattern, layers, longest, fade, gap = SETS[ident]
        notes = measured(ROOTS[source], folder, pattern, layers)
        off = OCTAVES.get(ident, 0)
        notes = [(m + off, high(x, 28) if ident == "JBASS" else x) for m, x in notes if m + off >= 21]
        if ident != "SCARYPIANO":  # out of tune on purpose
            notes = [(m, in_tune(m, x)) for m, x in notes]
        if ident == "ERHU":
            notes = [(m, steady(cut(x, longest, 0.05))) for m, x in notes]
        return save_notes(ident, [(m, cut(x, min(longest, len(x) / SR), fade)) for m, x in thin(notes, gap)])
    if ident == "GUITAR_LEAD":
        return save_notes(ident, [(m, cut(steady(x), len(steady(x)) / SR, 0.3)) for m, x in MADE[ident]()])
    if ident in MADE:
        return save_notes(ident, MADE[ident]())
    how, span, longest, fade = SYNTHS[ident]
    flat = even if ident in ("CSBRASS", "CINEPAD") else (lambda x: x)
    return save_notes(ident, [(m, cut(norm(flat(how(m))), longest, fade)) for m in span])


ALL = (*RECORDED, *ELECTRO, *CINEMA, *SETS, *MADE, *SYNTHS)


def main(argv):
    only = None
    for arg in argv:
        if "=" in arg:
            key, path = arg.split("=", 1)
            ROOTS[key] = Path(path)
        else:
            only = arg.split(",")
    ids = only or ALL
    with ThreadPoolExecutor(4) as pool:
        made = dict(zip(ids, pool.map(build, ids)))
    html = APP.read_text(encoding="utf-8")
    zones = json.loads(re.search(r"const SAMPLE_ZONES = (.*?);\n// SAMPLES:END", html, flags=re.S).group(1))
    zones.update(made)
    html = re.sub(r"const SAMPLE_ZONES = .*?;\n// SAMPLES:END",
                  lambda _m: f"const SAMPLE_ZONES = {json.dumps(zones, separators=(',', ':'))};\n"
                             "// SAMPLES:END", html, flags=re.S)
    APP.write_text(html, encoding="utf-8")
    note = OUT / "LICENSE.txt"
    text = note.read_text(encoding="utf-8").split("\nDrum kits and later instruments")[0]
    note.write_text(text.rstrip("\n") + "\n" + CREDITS, encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
