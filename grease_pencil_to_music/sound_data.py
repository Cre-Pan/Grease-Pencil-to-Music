# SPDX-License-Identifier: GPL-3.0-or-later
"""What an imported sound (.wav, .mp3) plays, without bpy: its hits and its notes.

A drawn track knows its notes; a recording is only samples. Here it gets the same kind of
list, so that everything that follows the music (Pilota, Luce, Materiale, Sabbia...) hears
both in the same way:

* :func:`hits`: every attack of the lows, the mids and the highs (in a song: more or less
  the kick, the snare or a voice, the hi-hat), as notes of the instruments ``BASSI``,
  ``MEDI``, ``ACUTI``;
* :func:`tones`: the note that stands out most, moment by moment (instrument ``TONO``).

They are estimates: a full mix has more going on than these lists say.
"""

from types import SimpleNamespace

import numpy as np

LOWS, MIDS, HIGHS, TONE = "BASSI", "MEDI", "ACUTI", "TONO"
HITS = (LOWS, MIDS, HIGHS)
BANDS = {LOWS: (30.0, 150.0), MIDS: (200.0, 2500.0), HIGHS: (5000.0, 16000.0)}
PITCHES = {LOWS: 36, MIDS: 38, HIGHS: 42}  # the General MIDI kick, snare and closed hi-hat
MIN_GAP = 0.09  # seconds between two hits of a band
TONE_LOW, TONE_HIGH = 36, 96


def is_hit(instrument):
    return instrument in HITS


def _frames(mono, window, hop, chunk=2048):
    """The magnitudes of a sliding spectrum, ``chunk`` frames at a time (a song is long)."""
    shape = np.hanning(window).astype(np.float32)
    padded = np.concatenate([np.zeros(window // 2, np.float32), mono,
                             np.zeros(window, np.float32)])
    count = len(mono) // hop + 1
    for first in range(0, count, chunk):
        index = np.arange(first, min(first + chunk, count))[:, None] * hop + np.arange(window)
        yield np.abs(np.fft.rfft(padded[index] * shape, axis=1)).astype(np.float32)


def _mono(audio):
    audio = np.asarray(audio, np.float32)
    return audio.mean(axis=1) if audio.ndim == 2 else audio


def _around(values, reach):
    """The mean of ``values`` from ``reach`` frames before to ``reach`` after."""
    total = np.concatenate([[0.0], np.cumsum(values, dtype=np.float64)])
    at = np.arange(len(values))
    a, b = np.maximum(at - reach, 0), np.minimum(at + reach + 1, len(values))
    return (total[b] - total[a]) / (b - a)


def hits(audio, rate):
    """The attacks of every band, in order of time (``start``, ``end``, ``pitch``,
    ``velocity``, ``instrument``)."""
    mono = _mono(audio)
    top = float(np.abs(mono).max()) if len(mono) else 0.0
    if top < 1e-4:
        return []
    window, hop = 1024, 256
    step = hop / rate
    freqs = np.fft.rfftfreq(window, 1.0 / rate)
    columns = {name: (freqs >= lo) & (freqs < hi) for name, (lo, hi) in BANDS.items()}
    level = {name: [] for name in BANDS}
    rise = {name: [] for name in BANDS}
    last = None
    for mags in _frames(mono / top, window, hop):
        bright = np.log1p(20.0 * mags)
        before = np.concatenate([last if last is not None else np.zeros((2, bright.shape[1]),
                                                                        np.float32), bright])
        up = np.maximum(before[2:] - before[:-2], 0.0)
        last = before[-2:]
        for name, cols in columns.items():
            if cols.any():
                level[name].append(np.sqrt((mags[:, cols] ** 2).sum(axis=1)))
                rise[name].append(up[:, cols].mean(axis=1))
    out = []
    near, wide = max(1, round(0.04 / step)), max(1, round(0.4 / step))
    whole = max((float(np.percentile(np.concatenate(v), 98)) for v in level.values() if v),
                default=0.0)
    for name in BANDS:
        if not level[name]:
            continue
        loud, flux = np.concatenate(level[name]), np.concatenate(rise[name])
        full = float(np.percentile(loud, 98))
        if full < 0.004 * whole or full <= 0:  # nothing but the crumbs of the other bands
            continue
        floor = 1.6 * _around(flux, wide) + 0.12 * float(np.percentile(flux, 99.5))
        found = []
        for i in np.flatnonzero(flux > floor):
            if flux[i] < flux[max(0, i - near):i + near + 1].max():
                continue
            peak = float(loud[i:i + 2 * near].max())
            if peak < 0.15 * full or (found and (i - found[-1][0]) * step < MIN_GAP):
                continue
            found.append((int(i), peak))
        for k, (i, peak) in enumerate(found):
            limit = found[k + 1][0] if k + 1 < len(found) else len(loud)
            top_at = i + int(np.argmax(loud[i:i + 2 * near]))
            quiet = np.flatnonzero(loud[top_at:limit] < 0.35 * peak)
            end = top_at + int(quiet[0]) if len(quiet) else limit
            strength = min(1.0, peak / full) ** 0.5
            out.append(SimpleNamespace(start=i * step, end=max(end * step, i * step + 0.06),
                                       pitch=PITCHES[name], instrument=name,
                                       velocity=max(1, round(127 * strength))))
    return sorted(out, key=lambda n: (n.start, n.pitch))


def tones(audio, rate):
    """The note that stands out, as one line of notes (nothing in the silences)."""
    mono = _mono(audio)
    top = float(np.abs(mono).max()) if len(mono) else 0.0
    if top < 1e-4:
        return []
    window = 4096 if rate > 24000 else 2048
    hop = window // 4
    step = hop / rate
    pitches = np.arange(TONE_LOW, TONE_HIGH + 1)
    base = 440.0 * 2.0 ** ((pitches - 69) / 12.0)
    bin_hz = rate / window
    best, power = [], []
    for mags in _frames(mono / top, window, hop):
        score = np.zeros((len(mags), len(pitches)), np.float32)
        for harmonic in (1, 2, 3, 4):  # a note is its fundamental and the ones over it
            at = base * harmonic / bin_hz
            low = np.minimum(at.astype(int), mags.shape[1] - 2)
            part = (at - low).clip(0.0, 1.0).astype(np.float32)
            score += (mags[:, low] * (1 - part) + mags[:, low + 1] * part) / harmonic
        best.append(score.argmax(axis=1))
        power.append(score.max(axis=1))
    best, power = np.concatenate(best), np.concatenate(power)
    full = float(np.percentile(power, 98))
    if full <= 0:
        return []
    line = np.where(power > 0.05 * full, pitches[best], -1)
    out = []
    edges = np.flatnonzero(np.diff(line)) + 1
    for a, b in zip(np.concatenate([[0], edges]), np.concatenate([edges, [len(line)]])):
        if line[a] < 0 or (b - a) * step < 0.08:
            continue
        strength = min(1.0, float(power[a:b].max()) / full) ** 0.5
        if out and out[-1].pitch == line[a] and a * step - out[-1].end < 0.05:
            out[-1].end = b * step
            continue
        out.append(SimpleNamespace(start=a * step, end=b * step, pitch=int(line[a]),
                                   instrument=TONE, velocity=max(1, round(127 * strength))))
    return out
