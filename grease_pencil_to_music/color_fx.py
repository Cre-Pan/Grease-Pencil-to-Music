# SPDX-License-Identifier: GPL-3.0-or-later
"""Colour effects of a layer: distortion, chorus / flanger / phaser, the vocal (formant)
filter and the pitch shift that keeps the duration.

Every effect takes and returns a stereo float buffer of shape (n, 2) of the same length,
and is off (the buffer comes back untouched) when its amount is zero. The time-varying
ones are vectorized: delay lines read with ``np.interp``, filters applied frame by frame
on a short-time Fourier transform. Long buffers are processed in chunks of frames, so
memory stays bounded.

Pure Python + NumPy: no ``bpy`` import.
"""

import numpy as np


# --- Helpers ---------------------------------------------------------------------------

def _fast_size(n):
    from .effects import _fast_size as size
    return size(n)


def _rms(x):
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64)))) if len(x) else 0.0


def _match_level(out, reference, limit=4.0):
    """``out`` at the loudness (RMS) of ``reference``: an effect changes the colour of
    the sound, not how loud it is. The gain is bounded (a near-silent result stays so)."""
    a, b = _rms(out), _rms(reference)
    if a <= 1e-9 or b <= 1e-9:
        return out
    return out * min(b / a, limit)


def _fft_filter(x, rate, gain):
    """Zero-phase filter of the columns of ``x`` by ``gain(freqs)``, with padding (no
    wrap-around)."""
    n = len(x)
    size = _fast_size(n + 4096)
    spectrum = np.fft.rfft(np.ascontiguousarray(np.asarray(x, dtype=np.float64).T), size,
                           axis=-1)
    spectrum *= gain(np.fft.rfftfreq(size, 1.0 / rate))[None, :]
    return np.fft.irfft(spectrum, size, axis=-1)[:, :n].T


def _read_delayed(x, delay):
    """``x(t - delay(t))`` for a mono ``x`` and a per-sample ``delay`` (in samples)."""
    idx = np.arange(len(x), dtype=np.float64)
    return np.interp(idx - delay, idx, x, left=0.0, right=0.0)


# STFT: Hann analysis and synthesis windows, hop of a quarter frame (their squares add
# up to 1.5 everywhere).
FRAME = 2048
HOP = FRAME // 4
CHUNK = 256  # frames processed at once
_WINDOW = np.hanning(FRAME + 1)[:-1]
_OLA_GAIN = 1.5


def _frames_at(xp, numbers):
    """The windowed frames ``numbers`` of the padded signal ``xp``."""
    idx = np.arange(FRAME)[None, :] + HOP * np.asarray(numbers)[:, None]
    return xp[np.minimum(idx, len(xp) - 1)] * _WINDOW


def _frames(xp, first, count):
    """``count`` windowed frames of the padded signal ``xp``, from frame ``first``."""
    return _frames_at(xp, first + np.arange(count))


def stft_filter(x, rate, gains):
    """Frame-by-frame filter of a mono signal: ``gains(times, freqs)`` returns the
    (frames, bins) gains (real or complex) of the frames centred at ``times`` seconds."""
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    if n == 0:
        return x.copy()
    xp = np.concatenate((np.zeros(FRAME), x, np.zeros(2 * FRAME)))
    count = (n + FRAME) // HOP + 1
    out = np.zeros(HOP * (count + 4) + FRAME)
    freqs = np.fft.rfftfreq(FRAME, 1.0 / rate)
    for first in range(0, count, CHUNK):
        k = min(CHUNK, count - first)
        spectrum = np.fft.rfft(_frames(xp, first, k), axis=1)
        times = (HOP * (first + np.arange(k)) + FRAME // 2 - FRAME) / rate
        spectrum *= gains(times, freqs)
        frames = np.fft.irfft(spectrum, FRAME, axis=1) * _WINDOW
        _overlap_add(out, frames, first)
    return out[FRAME:FRAME + n] / _OLA_GAIN


def _overlap_add(out, frames, first):
    """Adds the frames (hop HOP) to ``out`` from frame ``first``, without a loop over
    frames: one slice per quarter of a frame."""
    count = len(frames)
    parts = FRAME // HOP
    for q in range(parts):
        piece = frames[:, q * HOP:(q + 1) * HOP]
        start = (first + q) * HOP
        out[start:start + count * HOP] += piece.reshape(-1)


def _stereo(fn, buffer, *args):
    """``fn(channel, channel_index, *args)`` on both channels."""
    return np.stack([fn(np.asarray(buffer[:, ch], dtype=np.float64), ch, *args)
                     for ch in range(2)], axis=1)


def _mix(dry, wet, mix):
    mix = mix[:, None] if np.ndim(mix) == 1 else mix
    return ((1.0 - mix) * np.asarray(dry, dtype=np.float64) + mix * wet).astype(np.float32)


# --- Parameters that change in time ------------------------------------------------------
#
# Every number of these effects may also be an ``effects.Automation`` (keyframes and the
# Graph Editor): then it is read once per sample (or once per STFT frame) from
# ``offset`` seconds, where the buffer starts in the composition's sound. A plain
# number keeps the code it had before.

def _automated(value):
    from .effects import Automation
    return isinstance(value, Automation)


def _curve(value, n, rate, offset, low=None, high=None):
    """A parameter as a float, or (automated) as ``n`` values per sample."""
    if _automated(value):
        values = value.sample(n, rate, offset)
    else:
        values = float(value)
    if low is not None or high is not None:
        values = np.clip(values, low, high)
    return values


def _peak(value):
    from .effects import peak
    return peak(value)


def _low(value):
    return value.low if _automated(value) else float(value)


def _phase(hz, n, rate):
    """Phase (radians) of an LFO of ``hz`` (a number or per-sample values) per sample."""
    if np.ndim(hz) == 0:
        return 2.0 * np.pi * float(hz) * np.arange(n) / rate
    return 2.0 * np.pi * np.concatenate(([0.0], np.cumsum(hz[:-1]))) / rate


def _at(values, times, rate):
    """Per-sample ``values`` (or a number) at frame ``times`` (seconds): (frames,)."""
    if np.ndim(values) == 0:
        return np.full(len(times), float(values))
    index = np.clip(np.round(np.asarray(times) * rate).astype(np.int64), 0, len(values) - 1)
    return np.asarray(values)[index]


def _match_level_moving(out, reference, block=2048, limit=4.0):
    """:func:`_match_level` block by block (an amount that changes changes the level)."""
    n = len(out)
    if n < 2 * block:
        return _match_level(out, reference, limit)
    count = (n + block - 1) // block
    pad = count * block - n

    def levels(x):
        x = np.concatenate((np.asarray(x, dtype=np.float64), np.zeros((pad,) + x.shape[1:])))
        return np.sqrt(np.mean(x.reshape(count, -1) ** 2, axis=1))
    a, b = levels(out), levels(reference)
    gain = np.where((a > 1e-9) & (b > 1e-9), np.minimum(b / np.maximum(a, 1e-12), limit), 1.0)
    centres = (np.arange(count) + 0.5) * block
    return out * np.interp(np.arange(n), centres, gain)[:, None]


# --- Distortion ------------------------------------------------------------------------

DISTORTIONS = (
    ("TAPE", "Saturazione", "Calda e morbida, come un nastro spinto"),
    ("OVERDRIVE", "Overdrive", "Un amplificatore che si rompe: asimmetrica, più armoniche"),
    ("FUZZ", "Fuzz", "Squadrata e ronzante, come un pedale fuzz"),
    ("FOLD", "Wavefolder", "L'onda si ripiega su sé stessa: metallica, da synth modulare"),
)


def _shape(x, kind, drive):
    """``drive``: a number or (n, 1) values."""
    g = 10.0 ** (drive * 36.0 / 20.0)  # up to +36 dB into the shaper
    if kind == "OVERDRIVE":
        bias = 0.35 * drive
        return np.tanh(g * x + bias) - np.tanh(bias)
    if kind == "FUZZ":
        y = np.clip(g * 2.0 * x, -1.0, 1.0)
        return 0.7 * y + 0.3 * np.sign(x) * (np.abs(x) > 1e-4)
    if kind == "FOLD":
        return np.sin(0.5 * np.pi * (1.0 + 3.0 * drive) * g ** 0.5 * x)
    return np.tanh(g * x) / np.tanh(g)  # TAPE


def _tone_cutoff(tone):
    return 700.0 * 2.0 ** (np.clip(tone, 0.0, 1.0) * 4.6)  # 700 Hz .. 17 kHz


def distortion(buffer, rate, drive, kind="TAPE", tone=0.6, offset=0.0):
    """Drive 0..1 (0 = off). ``tone`` 0..1 darkens (0) or opens (1) the filter after the
    shaper, which also tames the aliasing of the new harmonics."""
    n = len(buffer)
    if _peak(drive) <= 0.0 or n == 0:
        return buffer
    x = np.asarray(buffer, dtype=np.float64)
    d = _curve(drive, n, rate, offset, 0.0, 1.0)
    shaped = _shape(x, kind, d[:, None] if np.ndim(d) else d)
    if _automated(tone):
        t = _curve(tone, n, rate, offset, 0.0, 1.0)

        def gains(times, freqs):
            cutoff = _tone_cutoff(_at(t, times, rate))[:, None]
            return 1.0 / np.sqrt(1.0 + (freqs[None, :] / cutoff) ** 4)
        shaped = _stereo(lambda c, _ch: stft_filter(c, rate, gains), shaped)
    else:
        cutoff = _tone_cutoff(float(tone))
        shaped = _fft_filter(shaped, rate, lambda f: 1.0 / np.sqrt(1.0 + (f / cutoff) ** 4))
    if np.ndim(d) == 0:
        return _match_level(shaped, x).astype(np.float32)
    # Animated: the level follows the moments, and where the drive is 0 it is the dry
    # sound (a short fade in, so it comes in without a click).
    return _mix(x, _match_level_moving(shaped, x), np.clip(d / 0.05, 0.0, 1.0))


# --- Modulation: chorus, flanger, phaser -----------------------------------------------

MODULATIONS = (
    ("CHORUS", "Chorus", "Più voci leggermente stonate: largo e brillante"),
    ("FLANGER", "Flanger", "Un aereo che passa: un pettine di frequenze che sale e scende"),
    ("PHASER", "Phaser", "Buchi nello spettro che girano lenti, come negli anni '70"),
)


def _lfo(n, rate, hz, phase):
    return np.sin(_phase(hz, n, rate) + phase)


def _chorus_channel(x, ch, rate, phase, depth):
    one = _read_delayed(x, rate * (0.020 + 0.008 * depth * np.sin(phase + np.pi * ch)))
    two = _read_delayed(x, rate * (0.031 + 0.006 * depth * np.sin(0.73 * phase
                                                                   + np.pi * (0.5 + ch))))
    return 0.5 * (one + two)


def _flanger_channel(x, ch, rate, phase, depth, feedback):
    delay = rate * (0.0025 + 0.002 * depth * np.sin(phase + 0.5 * np.pi * ch))
    # Feedback y = x + fb * y(t - d): every pass adds one more echo of the comb.
    strongest = float(np.max(np.abs(feedback)))
    passes = 0 if strongest < 0.01 else min(
        16, int(np.ceil(np.log(0.01) / np.log(strongest))))
    y = x
    for _ in range(passes):
        y = x + feedback * _read_delayed(y, delay)
    return _read_delayed(y, delay)


PHASER_STAGES = 4


def _phaser_channel(x, ch, rate, phase, depth, feedback):
    def gains(times, freqs):
        sweep = np.sin(_at(phase, times, rate) + 0.5 * np.pi * ch)
        fc = 700.0 * 4.0 ** (_at(depth, times, rate) * sweep)  # ~4 octaves at depth 1
        allpass = np.exp(1j * -2.0 * PHASER_STAGES * np.arctan(freqs[None, :] / fc[:, None]))
        return allpass / (1.0 - _at(feedback, times, rate)[:, None] * allpass)
    wet = stft_filter(x, rate, gains)
    return 0.5 * (x + wet)


def modulation(buffer, rate, kind, mix, hz=0.6, depth=0.6, feedback=0.3, offset=0.0):
    """Chorus / flanger / phaser. ``mix`` 0..1 (0 = off), ``hz`` speed of the sweep,
    ``depth`` 0..1 how far it goes, ``feedback`` 0..0.9 (flanger and phaser)."""
    n = len(buffer)
    if _peak(mix) <= 0.0 or n == 0:
        return buffer
    mix = _curve(mix, n, rate, offset, 0.0, 1.0)
    phase = _phase(_curve(hz, n, rate, offset, 0.01, None), n, rate)
    depth = _curve(depth, n, rate, offset, 0.0, 1.0)
    feedback = _curve(feedback, n, rate, offset, -0.9, 0.9)
    level = _match_level_moving if np.ndim(mix) else _match_level
    if kind == "FLANGER":
        wet = level(_stereo(_flanger_channel, buffer, rate, phase, depth, feedback), buffer)
    elif kind == "PHASER":
        wet = level(_stereo(_phaser_channel, buffer, rate, phase, depth, feedback), buffer)
    else:
        wet = level(_stereo(_chorus_channel, buffer, rate, phase, depth), buffer)
    return _mix(buffer, wet, mix)


# --- Vocal filter (formants) -----------------------------------------------------------

# (F1, F2, F3) Hz, their levels (dB) and widths (Hz): an average adult voice.
VOWELS = {
    "A": ((700.0, 1150.0, 2700.0), (0.0, -6.0, -9.0)),
    "E": ((440.0, 1800.0, 2600.0), (0.0, -10.0, -12.0)),
    "I": ((300.0, 2200.0, 3000.0), (0.0, -12.0, -14.0)),
    "O": ((450.0, 820.0, 2600.0), (0.0, -8.0, -16.0)),
    "U": ((330.0, 650.0, 2500.0), (0.0, -14.0, -20.0)),
}
VOWEL_ORDER = ("A", "E", "I", "O", "U")
FORMANT_WIDTHS = (110.0, 140.0, 200.0)

VOCALS = (
    ("A", "A", "Il suono dice \"a\""),
    ("E", "E", "Il suono dice \"e\""),
    ("I", "I", "Il suono dice \"i\""),
    ("O", "O", "Il suono dice \"o\""),
    ("U", "U", "Il suono dice \"u\""),
    ("TALK", "Parla", "Le vocali si susseguono (a, e, i, o, u) alla velocità scelta: "
     "un talkbox"),
    ("UNDERWATER", "Sott'acqua", "Ovattato e ondeggiante, come sentito da sott'acqua"),
)


def _vowel_curves(position):
    """Formant frequencies (frames, 3) and linear levels (frames, 3) at ``position``
    (0..5, cycling a e i o u), log-interpolated between neighbouring vowels."""
    position = np.mod(position, len(VOWEL_ORDER))
    low = np.floor(position).astype(int) % len(VOWEL_ORDER)
    high = (low + 1) % len(VOWEL_ORDER)
    frac = (position - np.floor(position))[:, None]
    f = np.array([VOWELS[v][0] for v in VOWEL_ORDER])
    a = np.array([VOWELS[v][1] for v in VOWEL_ORDER])
    freqs = np.exp(np.log(f[low]) * (1 - frac) + np.log(f[high]) * frac)
    levels = 10.0 ** ((a[low] * (1 - frac) + a[high] * frac) / 20.0)
    return freqs, levels


def _formant_gains(freqs, formants, levels, shift):
    """(frames, bins) gain of three resonances plus a little of the dry sound."""
    g = np.full((len(formants), len(freqs)), 0.04)
    for i, width in enumerate(FORMANT_WIDTHS):
        centre = formants[:, i:i + 1] * shift  # shift: a number or (frames, 1)
        g += levels[:, i:i + 1] / (1.0 + ((freqs[None, :] - centre) / (width * shift)) ** 2)
    return g * 2.5


def vocal(buffer, rate, kind, mix, hz=1.0, shift=0.0, offset=0.0):
    """The sound speaks a vowel (or talks, or goes under water). ``mix`` 0..1 (0 = off),
    ``hz`` vowels per second (Parla) or speed of the waves (Sott'acqua), ``shift``
    semitones by which the formants move (+ = smaller head, - = bigger)."""
    n = len(buffer)
    if _peak(mix) <= 0.0 or n == 0:
        return buffer
    mix = _curve(mix, n, rate, offset, 0.0, 1.0)
    phase = _phase(_curve(hz, n, rate, offset, 0.01, None), n, rate)  # 2 pi per vowel
    shift = _curve(shift, n, rate, offset, -24.0, 24.0)

    def scale_at(times):
        return 2.0 ** (_at(shift, times, rate) / 12.0)[:, None]

    if kind == "UNDERWATER":
        def gains(times, freqs):
            wave = np.sin(0.35 * _at(phase, times, rate))[:, None]
            fc = (420.0 + 160.0 * wave) * scale_at(times)
            ratio = freqs[None, :] / fc
            body = 1.0 / np.sqrt(1.0 + ratio ** 6)
            bump = 0.6 / (1.0 + ((freqs[None, :] - 0.8 * fc) / (0.3 * fc)) ** 2)
            return body + bump * body

        def channel(x, ch):
            # A slow wobble of pitch, as if the water moved: a gently modulated delay.
            wobble = rate * (0.006 + 0.0025 * np.sin(0.5 * phase + np.pi * 0.5 * ch))
            return stft_filter(_read_delayed(x, wobble), rate, gains)
    else:
        def gains(times, freqs):
            if kind == "TALK":
                position = _at(phase, times, rate) / (2.0 * np.pi)
            else:
                position = np.full(len(times), float(VOWEL_ORDER.index(kind)
                                                     if kind in VOWEL_ORDER else 0))
            formants, levels = _vowel_curves(position)
            return _formant_gains(freqs, formants, levels, scale_at(times))

        def channel(x, _ch):
            return stft_filter(x, rate, gains)

    level = _match_level_moving if np.ndim(mix) or np.ndim(shift) else _match_level
    wet = level(_stereo(channel, buffer), buffer)
    return _mix(buffer, wet, mix)


# --- Pitch shift (same duration) -------------------------------------------------------

def _princarg(phase):
    return phase - 2.0 * np.pi * np.round(phase / (2.0 * np.pi))


def _nearest_peaks(magnitude):
    """For every bin of every frame, the bin of the nearest spectral peak."""
    frames, bins = magnitude.shape
    peak = np.zeros_like(magnitude, dtype=bool)
    peak[:, 1:-1] = (magnitude[:, 1:-1] > magnitude[:, :-2]) & (magnitude[:, 1:-1] >= magnitude[:, 2:])
    peak[:, 0] = ~peak[:, 1:].any(axis=1)  # a frame without peaks: one region
    column = np.arange(bins)[None, :]
    before = np.maximum.accumulate(np.where(peak, column, -1), axis=1)
    after = np.minimum.accumulate(np.where(peak, column, 2 * bins)[:, ::-1], axis=1)[:, ::-1]
    use_after = (before < 0) | ((after < bins) & (after - column < column - before))
    return np.where(use_after, after, before)


def _lock_phases(accumulated, frames, magnitude):
    """Identity phase locking (Laroche and Dolson): the bins around a peak keep their
    phase relative to the peak, as in the input, so a partial stays one coherent
    sinusoid and does not smear (no "phasiness", no loss of level)."""
    peaks = _nearest_peaks(magnitude)
    rows = np.arange(len(frames))[:, None]
    phase = np.angle(frames)
    return accumulated[rows, peaks] + phase - phase[rows, peaks]


def _time_stretch(x, factor):
    """Phase vocoder: ``x`` stretched in time, same pitch. ``factor``: how many times
    longer, a number or one value per sample of ``x`` (then each moment is stretched by
    its own). Returns ``(stretched, where)``: ``where[i]`` is the position in the
    stretched sound of input sample ``i``."""
    n = len(x)
    if np.ndim(factor) == 0:
        where = np.arange(n + 1, dtype=np.float64) * float(factor)

        def input_time(centre):
            return centre / float(factor)
    else:
        where = np.concatenate(([0.0], np.cumsum(factor)))
        samples = np.arange(n + 1, dtype=np.float64)

        def input_time(centre):
            return np.interp(centre, where, samples)
    xp = np.concatenate((np.zeros(FRAME), x, np.zeros(2 * FRAME)))
    analysis = (n + FRAME) // HOP + 1  # frames of the input
    lead = FRAME // (2 * HOP)
    # The centre of output frame m is at (m - lead) * HOP in the stretched sound, which
    # is input_time of that in the input: analysis frame lead + input_time / HOP.
    total = int(np.ceil(where[-1] / HOP)) + 2 * lead + 2  # frames of the output
    omega = 2.0 * np.pi * np.arange(FRAME // 2 + 1) * HOP / FRAME  # expected advance
    out = np.zeros(HOP * (total + 4) + FRAME)
    start = None  # phase of the next output frame
    for first in range(0, total, CHUNK):
        k = min(CHUNK, total - first)
        centre = (first + np.arange(k) - lead) * HOP
        position = np.maximum(lead + input_time(centre.astype(np.float64)) / HOP, 0.0)
        low = np.minimum(np.floor(position).astype(int), analysis - 2)
        frac = np.clip(position - low, 0.0, 1.0)[:, None]
        lo = np.fft.rfft(_frames_at(xp, low), axis=1)
        hi = np.fft.rfft(_frames_at(xp, low + 1), axis=1)
        magnitude = (1.0 - frac) * np.abs(lo) + frac * np.abs(hi)
        advance = omega + _princarg(np.angle(hi) - np.angle(lo) - omega)
        if start is None:
            start = np.angle(lo[0])
        phases = start + np.concatenate((np.zeros((1, advance.shape[1])),
                                         np.cumsum(advance[:-1], axis=0)))
        start = phases[-1] + advance[-1]
        nearest = np.where(frac < 0.5, lo, hi)
        frames = np.fft.irfft(magnitude * np.exp(1j * _lock_phases(phases, nearest, magnitude)),
                              FRAME, axis=1) * _WINDOW
        _overlap_add(out, frames, first)
    length = int(round(where[-1]))
    return out[FRAME:FRAME + length] / _OLA_GAIN, where


def _antialias(x, rate, cutoff):
    return _fft_filter(x[:, None], rate, lambda f: 1.0 / (1.0 + (f / cutoff) ** 8))[:, 0]


def pitch_shift(buffer, rate, semitones, mix=1.0, offset=0.0):
    """Higher or lower by ``semitones`` (0 = off), the duration stays the same: the sound
    is stretched in time (phase vocoder) and then read faster or slower. Animated
    semitones glide (each moment is stretched by its own amount)."""
    n = len(buffer)
    if n == 0 or (_peak(semitones) < 1e-3 and _low(semitones) > -1e-3) or _peak(mix) <= 0.0:
        return buffer
    st = _curve(semitones, n, rate, offset, -36.0, 36.0)
    factor = 2.0 ** (np.asarray(st, dtype=np.float64) / 12.0)
    factor = float(factor) if np.ndim(factor) == 0 else factor
    highest = float(np.max(factor))

    def channel(x, _ch):
        stretched, where = _time_stretch(x, factor)
        if highest > 1.0:  # read faster: what would fold over Nyquist goes first
            stretched = _antialias(stretched, rate, 0.45 * rate / highest)
        idx = np.arange(len(stretched), dtype=np.float64)
        return np.interp(where[:n], idx, stretched, right=0.0)

    wet = _stereo(channel, buffer)
    return _mix(buffer, wet, _curve(mix, n, rate, offset, 0.0, 1.0))


# --- The chain -------------------------------------------------------------------------

def apply(buffer, rate, settings, offset=0.0):
    """The colour effects of ``settings`` (an object with the fields of
    ``mixer.LayerFx``; missing fields are off), in this order: pitch, distortion, vocal,
    modulation. Any number may be an ``effects.Automation`` read from ``offset``
    seconds."""
    get = lambda name, default=0.0: getattr(settings, name, default)  # noqa: E731
    out = pitch_shift(buffer, rate, get("pitch_shift"), get("pitch_mix", 1.0), offset)
    out = distortion(out, rate, get("distortion"), get("distortion_kind", "TAPE"),
                     get("distortion_tone", 0.6), offset)
    out = vocal(out, rate, get("vocal_kind", "A"), get("vocal_mix"), get("vocal_rate", 1.0),
                get("vocal_shift"), offset)
    out = modulation(out, rate, get("mod_kind", "CHORUS"), get("mod_mix"),
                     get("mod_rate", 0.6), get("mod_depth", 0.6), get("mod_feedback", 0.3),
                     offset)
    return out
