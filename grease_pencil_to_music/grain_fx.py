# SPDX-License-Identifier: GPL-3.0-or-later
"""Clouds and frozen sounds: the granular delay (Grani) and the spectral freeze (Freeze)
of a layer, after the Grain Delay and the Spectral Time of Ableton Live.

* :func:`grain_delay` cuts the sound into short grains (a Hann window each), reads them
  a few beats later, a bit scattered in time (*Spray*) and higher or lower (*Pitch*),
  and feeds them back into themselves: the sound turns into a cloud that keeps
  going after the notes end.
* :func:`spectral_freeze` takes a photograph of the spectrum at the start of every
  period of a few beats and holds it until the next one: a chord frozen in the air,
  that moves on in steps.

Both take a stereo float buffer of shape (n, 2). Every number may be an
``effects.Automation`` (keyframes and the Graph Editor), read from ``offset`` seconds.
Pure Python + NumPy: no ``bpy`` import.
"""

import numpy as np

# --- Helpers ---------------------------------------------------------------------------


def _automated(value):
    from .effects import Automation
    return isinstance(value, Automation)


def _peak(value):
    from .effects import peak
    return peak(value)


def _values(value, n, rate, offset, low, high):
    """A parameter as ``n`` values per sample (an Automation) or as a number, clipped."""
    if _automated(value):
        return np.clip(value.sample(n, rate, offset), low, high)
    return float(np.clip(float(value), low, high))


def _at(values, index):
    """``values`` (per sample, or a number) at the sample ``index``."""
    if np.ndim(values) == 0:
        return float(values)
    return float(values[min(max(int(index), 0), len(values) - 1)])


def _extend(values, n):
    """Per-sample ``values`` (or a number) over ``n`` samples: the last value goes on."""
    if np.ndim(values) == 0:
        return values
    if len(values) >= n:
        return values[:n]
    return np.concatenate((values, np.full(n - len(values), values[-1] if len(values) else 0.0)))


# --- Grani: granular delay -------------------------------------------------------------

GRAIN_OVERLAP = 4  # grains sounding at once: Hann windows a quarter apart add up to 2
GRAIN_SPRAY_MAX = 0.25  # seconds a grain can be scattered back in time at Spray 100%
GRAIN_MAX_TAIL = 8.0  # seconds of cloud kept after the end of the buffer
GRAIN_MAX_PASSES = 8  # feedback: the cloud goes round at most this many times
GRAIN_CHUNK = 192  # grains computed together (memory stays bounded)


def _grain_onsets(n_out, rate, size):
    """Output samples where a grain starts: a quarter of the grain apart."""
    if np.ndim(size) == 0:
        hop = max(int(float(size) * rate / GRAIN_OVERLAP), 16)
        return np.arange(0, n_out, hop, dtype=np.int64), GRAIN_OVERLAP * hop
    onsets, t = [], 0
    while t < n_out:
        onsets.append(t)
        t += max(int(_at(size, t) * rate / GRAIN_OVERLAP), 16)
    return np.asarray(onsets, dtype=np.int64), None


def _grains(src, n_out, rate, onsets, lengths, starts, ratios):
    """One channel of grains read from ``src``: grain k starts at output sample
    ``onsets[k]``, lasts ``lengths[k]`` samples and reads ``src`` from ``starts[k]``
    (fractional) at speed ``ratios[k]``."""
    idx = np.arange(len(src), dtype=np.float64)
    hop = int(onsets[1] - onsets[0]) if len(onsets) > 1 else 0
    if hop and np.all(lengths == GRAIN_OVERLAP * hop) and np.all(np.diff(onsets) == hop):
        # Same grains a quarter apart: added a quarter of a grain at a time, no search.
        out = np.zeros((len(onsets) + GRAIN_OVERLAP + 1) * hop)
        length = GRAIN_OVERLAP * hop
        j = np.arange(length, dtype=np.float64)
        window = 0.5 - 0.5 * np.cos(2.0 * np.pi * j / length)
        for first in range(0, len(onsets), GRAIN_CHUNK):
            sl = slice(first, first + GRAIN_CHUNK)
            where = starts[sl][:, None] + ratios[sl][:, None] * j[None, :]
            values = np.interp(where, idx, src, left=0.0, right=0.0) * window
            count = len(values)
            for q in range(GRAIN_OVERLAP):
                at = (first + q) * hop
                out[at:at + count * hop] += values[:, q * hop:(q + 1) * hop].reshape(-1)
        return out[:n_out] * (2.0 / GRAIN_OVERLAP)
    out = np.zeros(n_out)
    for first in range(0, len(onsets), GRAIN_CHUNK):
        sl = slice(first, first + GRAIN_CHUNK)
        length = lengths[sl]
        longest = int(length.max())
        j = np.arange(longest, dtype=np.float64)[None, :]
        inside = j < length[:, None]
        window = np.where(inside, 0.5 - 0.5 * np.cos(2.0 * np.pi * j / length[:, None]), 0.0)
        where = starts[sl][:, None] + ratios[sl][:, None] * j
        values = np.interp(where, idx, src, left=0.0, right=0.0) * window
        target = onsets[sl][:, None] + j.astype(np.int64)
        keep = inside & (target < n_out)
        out += np.bincount(target[keep], weights=values[keep], minlength=n_out)[:n_out]
    return out * (2.0 / GRAIN_OVERLAP)


def grain_delay(buffer, rate, mix, bpm, beats=0.5, size=0.08, pitch=0.0, spray=0.3,
                feedback=0.3, offset=0.0, seed=23):
    """Granular delay. ``mix`` 0..1 (0 = off), ``beats`` how late the grains are read,
    ``size`` seconds of a grain, ``pitch`` semitones of the grains, ``spray`` 0..1 how
    scattered they are in time, ``feedback`` 0..0.9 how much of the cloud goes round
    again. Left and right scatter differently: the cloud is wide.

    The result is longer than ``buffer`` by the tail of the cloud."""
    n = len(buffer)
    if n == 0 or _peak(mix) <= 0.0:
        return buffer
    beat = 60.0 / bpm if bpm > 0 else 0.5
    fb_peak = float(np.clip(_peak(feedback), 0.0, 0.9))
    longest_delay = float(np.clip(_peak(beats), 1 / 16, 8.0)) * beat
    longest_grain = float(np.clip(_peak(size), 0.01, 0.5))
    passes = 1
    while passes < GRAIN_MAX_PASSES and fb_peak ** passes >= 0.06:
        passes += 1
    reach = longest_delay + longest_grain + GRAIN_SPRAY_MAX * float(np.clip(_peak(spray), 0, 1))
    tail = int(min(passes * reach, GRAIN_MAX_TAIL) * rate)
    n_out = n + tail

    beats_v = _values(beats, n_out, rate, offset, 1 / 16, 8.0)
    size_v = _values(size, n_out, rate, offset, 0.01, 0.5)
    pitch_v = _values(pitch, n_out, rate, offset, -24.0, 24.0)
    spray_v = _values(spray, n_out, rate, offset, 0.0, 1.0)
    fb_v = _values(feedback, n_out, rate, offset, 0.0, 0.9)
    mix_v = _values(mix, n_out, rate, offset, 0.0, 1.0)

    onsets, fixed = _grain_onsets(n_out, rate, size_v)
    def at_onsets(values):
        return np.full(len(onsets), float(values)) if np.ndim(values) == 0 else values[onsets]

    lengths = (np.full(len(onsets), fixed, dtype=np.int64) if fixed else
               np.maximum((at_onsets(size_v) * rate).astype(np.int64), 32))
    delays = at_onsets(beats_v) * beat * rate
    ratios = 2.0 ** (at_onsets(pitch_v) / 12.0)
    # A grain read faster than the sound reaches past it: it starts that much earlier.
    ahead = np.maximum(ratios - 1.0, 0.0) * lengths
    sprays = at_onsets(spray_v) * GRAIN_SPRAY_MAX * rate
    fb_at = at_onsets(fb_v)

    dry = np.zeros((n_out, 2))
    dry[:n] = np.asarray(buffer, dtype=np.float64)
    wet = np.zeros((n_out, 2))
    for ch in range(2):
        rng = np.random.default_rng(seed + 101 * ch)
        source = dry[:, ch]
        gain = np.ones(len(onsets))
        for _round in range(passes):
            jitter = rng.random(len(onsets)) * sprays
            starts = onsets - delays - ahead - jitter
            cloud = _grains(source, n_out, rate, onsets, lengths, starts, ratios)
            if _round:
                # The feedback of each grain, as it was when the grain was born.
                wet[:, ch] += cloud * np.interp(np.arange(n_out), onsets, gain)
            else:
                wet[:, ch] += cloud
            gain = gain * fb_at
            if float(np.max(gain)) < 0.06:
                break
            source = cloud
    mix_v = _extend(mix_v, n_out)
    mix_c = mix_v[:, None] if np.ndim(mix_v) else mix_v
    return ((1.0 - mix_c) * dry + mix_c * wet).astype(np.float32)


# --- Freeze: spectral freeze -----------------------------------------------------------

FRAME = 2048
HOP = FRAME // 4
CHUNK = 256
_WINDOW = np.hanning(FRAME + 1)[:-1]
_OLA_GAIN = 1.5  # squared Hann windows a quarter apart add up to 1.5
FREEZE_SMEAR_FRAMES = 24  # frames blended at Morbidezza 100% (about 0.28 s)
FREEZE_AFTER_ONSET = 4  # frames (about 46 ms) after the sound begins: past the attack


def _spectra(xp, numbers):
    idx = np.arange(FRAME)[None, :] + HOP * np.asarray(numbers, dtype=np.int64)[:, None]
    return np.fft.rfft(xp[np.clip(idx, 0, len(xp) - 1)] * _WINDOW, axis=1)


def _freeze_channel(x, rate, period_of, smear):
    """One channel: in every period the spectrum is caught on its first frame with
    sound in it (louder than a tenth of the period's loudest) and held until the
    period ends; before that frame the sound goes through as it is."""
    n = len(x)
    xp = np.concatenate((np.zeros(FRAME), x, np.zeros(2 * FRAME)))
    count = (n + FRAME) // HOP + 1
    times = (HOP * np.arange(count) + FRAME // 2 - FRAME) / rate
    periods = period_of(times)
    # Loudness of every frame, on the plain signal (cheap): where each photograph goes.
    centres = np.clip(HOP * np.arange(count), 0, len(xp) - 1)
    energy = np.add.reduceat(np.square(xp), np.minimum(centres, len(xp) - 1))[:count] \
        if count else np.zeros(0)
    unique, first, inverse = np.unique(periods, return_index=True, return_inverse=True)
    bounds = np.append(first, count)
    capture = np.empty(len(unique), dtype=np.int64)
    for k in range(len(unique)):
        part = energy[bounds[k]:bounds[k + 1]]
        loud = np.flatnonzero(part > 0.1 * part.max()) if part.size and part.max() > 0 \
            else np.array([0])
        capture[k] = bounds[k] + int(loud[0]) + FREEZE_AFTER_ONSET
        capture[k] = min(capture[k], bounds[k + 1] - 1)
    blend = 1 + int(round(smear * (FREEZE_SMEAR_FRAMES - 1)))
    bins = FRAME // 2 + 1
    magnitude = np.zeros((len(unique), bins))
    start_phase = np.zeros((len(unique), bins))
    advance = np.zeros((len(unique), bins))
    for k, frame in enumerate(capture):
        numbers = np.arange(max(frame - blend + 1, 0), frame + 1)
        spectra = _spectra(xp, np.concatenate(([max(frame - 1, 0)], numbers)))
        magnitude[k] = np.mean(np.abs(spectra[1:]), axis=0)
        start_phase[k] = np.angle(spectra[-1])
        # The phase each bin moves by in one hop: the true frequency of its partial.
        advance[k] = np.angle(spectra[-1]) - np.angle(spectra[0])
    out = np.zeros(HOP * (count + 4) + FRAME)
    for start in range(0, count, CHUNK):
        frames_n = np.arange(start, min(start + CHUNK, count))
        rows = inverse[frames_n]
        held = frames_n >= capture[rows]
        steps = (frames_n - capture[rows])[:, None]
        spectrum = magnitude[rows] * np.exp(1j * (start_phase[rows] + steps * advance[rows]))
        if not np.all(held):
            live = _spectra(xp, frames_n[~held])
            spectrum[~held] = live
        frames = np.fft.irfft(spectrum, FRAME, axis=1) * _WINDOW
        for q in range(FRAME // HOP):
            piece = frames[:, q * HOP:(q + 1) * HOP]
            at = (start + q) * HOP
            out[at:at + len(frames_n) * HOP] += piece.reshape(-1)
    return out[FRAME:FRAME + n] / _OLA_GAIN


def spectral_freeze(buffer, rate, mix, bpm, every=4.0, smear=0.3, offset=0.0):
    """Spectral freeze. ``mix`` 0..1 (0 = off; animate it to freeze only some
    moments), ``every`` beats between two photographs of the spectrum (they line up
    with the beats of the composition, from its start), ``smear`` 0..1 how many frames
    before the photograph are blended into it."""
    n = len(buffer)
    if n == 0 or _peak(mix) <= 0.0:
        return buffer
    beat = 60.0 / bpm if bpm > 0 else 0.5
    period = max(float(every), 0.25) * beat
    smear = float(np.clip(float(smear), 0.0, 1.0))

    def period_of(times):
        return np.floor((offset + np.maximum(times, 0.0)) / period + 1e-9).astype(np.int64)

    x = np.asarray(buffer, dtype=np.float64)
    wet = np.stack([_freeze_channel(x[:, ch], rate, period_of, smear) for ch in range(2)],
                   axis=1)
    mix_v = _values(mix, n, rate, offset, 0.0, 1.0)
    mix_c = mix_v[:, None] if np.ndim(mix_v) else mix_v
    return ((1.0 - mix_c) * x + mix_c * wet).astype(np.float32)


def apply(buffer, rate, settings, bpm, offset=0.0):
    """Freeze, then Grani, of ``settings`` (an object with the fields of
    ``mixer.LayerFx``; missing fields are off)."""
    get = lambda name, default=0.0: getattr(settings, name, default)  # noqa: E731
    out = spectral_freeze(buffer, rate, get("freeze_mix"), bpm, get("freeze_beats", 4.0),
                          get("freeze_smear", 0.3), offset)
    out = grain_delay(out, rate, get("grain_mix"), bpm, get("grain_beats", 0.5),
                      get("grain_size", 0.08), get("grain_pitch"), get("grain_spray", 0.3),
                      get("grain_feedback", 0.3), offset)
    return out
