# SPDX-License-Identifier: GPL-3.0-or-later
"""What a Pilota node hears, without bpy: the channels of a sound, one value per frame.

* ``volume``: the loudness (RMS of each frame), 0..1 of the loudest frame;
* ``colpo``: 1 on every note that starts, falling to 0 in ``tail`` seconds;
* ``nota`` / ``forza``: the pitch (0..1 of MIDI 0..127) and the strength of the newest note
  that sounds, 0 in the silences;
* ``bande``: the loudness of ``bands`` bands of the spectrum (40 Hz..16 kHz, spaced as the
  ear hears them), each 0..1 of its own loudest frame.

The idea of turning a sound into curves that animation reads comes from Sound Nodes Lite
(negdo, GPL-3, https://github.com/negdo/Sound_Nodes); the code is this add-on's own.
"""

import math

import numpy as np

from . import sound_data

CHANNELS = ("volume", "colpo", "nota", "forza")
NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
GATE_MODES = ("GATE", "VELOCITY", "HIT")
LOW_HZ, HIGH_HZ = 40.0, 16000.0
WINDOW = 2048


def mono(audio):
    """The sound on one channel."""
    audio = np.asarray(audio, dtype=np.float32)
    if audio.ndim == 2 and audio.shape[1] == 2:
        return (audio[:, 0] + audio[:, 1]) * np.float32(0.5)  # many times faster than mean()
    return audio.mean(axis=1) if audio.ndim == 2 else audio


def frame_count(seconds, fps):
    return max(1, int(math.ceil(max(float(seconds), 0.0) * float(fps))))


def loudness(audio, sample_rate, fps, count):
    """The RMS of the sound during each frame."""
    sound = mono(audio)
    edges = np.minimum((np.arange(count + 1) * (sample_rate / fps)).astype(int), len(sound))
    size = np.diff(edges)
    power = np.append(np.square(sound), np.float32(0.0))  # one more: a frame may start at the end
    total = np.add.reduceat(power, edges, dtype=np.float64)[:count]
    return np.sqrt(np.where(size > 0, total / np.maximum(size, 1), 0.0))


def volume(audio, sample_rate, fps, count):
    return _full(loudness(audio, sample_rate, fps, count))


def _full(values):
    """``values`` over the loudest of each column (0..1)."""
    top = values.max(axis=0)
    return values / np.where(top > 0, top, 1.0)


def hits(notes, fps, count, tail):
    """``colpo`` from the starts of ``notes`` (anything with ``start``)."""
    out = np.zeros(count)
    starts = sorted({round(float(n.start), 4) for n in notes})
    if not starts:
        return out
    t = np.arange(count) / float(fps)
    k = 3.0 / max(float(tail), 1e-3)  # ~5 % left after the tail
    idx = np.searchsorted(np.array(starts), t + 1e-6, side="right") - 1
    ok = idx >= 0
    last = np.array(starts)[np.maximum(idx, 0)]
    out[ok] = np.exp(-(t[ok] - last[ok]) * k)
    return out


def pitches(notes, fps, count):
    """``(nota, forza)``: the newest note that sounds at every frame."""
    nota, forza = np.zeros(count), np.zeros(count)
    for n in sorted(notes, key=lambda n: (n.start, n.pitch)):
        a = max(0, int(math.floor(float(n.start) * fps)))
        b = min(count, int(math.ceil(float(n.end) * fps)))
        if b > a:
            nota[a:b] = min(max(int(n.pitch), 0), 127) / 127.0
            forza[a:b] = min(max(int(n.velocity), 0), 127) / 127.0
    return nota, forza


def band_edges(bands, sample_rate):
    high = min(HIGH_HZ, sample_rate / 2 * 0.95)
    return np.geomspace(LOW_HZ, high, int(bands) + 1)


def _spectra(audio, sample_rate, fps, count, size=1024):
    """``(first frame, magnitudes)`` of the spectrum around the start of every frame, ``size``
    frames at a time (a song is long). Silence after the end of the sound."""
    sound = mono(audio)
    if not len(sound):
        return
    window = np.hanning(WINDOW).astype(np.float32)
    padded = np.concatenate([np.zeros(WINDOW // 2, np.float32), sound,
                             np.zeros(WINDOW, np.float32)])
    starts = np.minimum((np.arange(count) * sample_rate / fps).astype(int),
                        len(padded) - WINDOW)
    windows = np.lib.stride_tricks.sliding_window_view(padded, WINDOW)
    for a in range(0, count, size):
        yield a, np.abs(np.fft.rfft(windows[starts[a:a + size]] * window, axis=1))


def spectrum(audio, sample_rate, fps, count, bands):
    """``(count, bands)``: the loudness of each band at every frame."""
    bands = int(min(max(bands, 1), 32))
    out = np.zeros((count, bands))
    freqs = np.fft.rfftfreq(WINDOW, 1.0 / sample_rate)
    which = np.digitize(freqs, band_edges(bands, sample_rate)) - 1  # band of every bin
    columns = [(j, which == j) for j in range(bands) if (which == j).any()]
    for a, mags in _spectra(audio, sample_rate, fps, count):
        for j, cols in columns:
            out[a:a + len(mags), j] = mags[:, cols].mean(axis=1)
    return _full(out)


def analyse(audio, sample_rate, fps, notes, seconds, bands=8, tail=0.25):
    """Every channel of a sound for ``seconds``: ``{name: array}``, ``bande`` ``(n, bands)``."""
    count = frame_count(seconds, fps)
    # The hits found in an imported sound have no pitch of their own.
    nota, forza = pitches([n for n in notes if not _found_hit(n)], fps, count)
    return {"volume": volume(audio, sample_rate, fps, count),
            "colpo": hits(attacks(notes), fps, count, tail),
            "nota": nota, "forza": forza,
            "bande": spectrum(audio, sample_rate, fps, count, bands)}


def _found_hit(note):
    return sound_data.is_hit(getattr(note, "instrument", ""))


def attacks(notes):
    """The notes that count as a hit: all but the melody guessed in an imported sound."""
    return [n for n in notes if getattr(n, "instrument", "") != sound_data.TONE]


RANGES = {"BASS": (20.0, 160.0), "MID": (160.0, 2500.0), "HIGH": (2500.0, 18000.0)}


def band(audio, sample_rate, fps, count, name):
    """The loudness of the lows, the mids or the highs, 0..1 of its loudest frame."""
    lo, hi = RANGES[name]
    freqs = np.fft.rfftfreq(WINDOW, 1.0 / sample_rate)
    cols = (freqs >= lo) & (freqs < hi)
    out = np.zeros(count)
    for a, mags in _spectra(audio, sample_rate, fps, count):
        out[a:a + len(mags)] = np.sqrt((mags[:, cols] ** 2).sum(axis=1))
    return _full(out)


def released(values, fps, seconds):
    """``values`` that go up at once and come down in ``seconds`` (softer than the sound)."""
    if seconds <= 0:
        return values
    out = np.array(values, dtype=float)
    down = 1.0 / (float(fps) * seconds)
    for i in range(1, len(out)):
        out[i] = max(out[i], out[i - 1] - down)
    return out


def note_name(pitch):
    pitch = int(pitch)
    return f"{NAMES[pitch % 12]}{pitch // 12 - 1}"


def key_of(note, is_drum):
    """The single output a note goes to: ``ritmo_<instrument>`` for a drum, else
    ``nota_<name>`` (``nota_C4``)."""
    if is_drum(note.instrument):
        return "ritmo_" + str(note.instrument).lower()
    return "nota_" + note_name(note.pitch)


def singles(notes, fps, count, is_drum, mode="GATE", tail=0.25):
    """One output for every note and every drum heard: ``{key: array}``.

    ``mode``: ``GATE`` 1 while it sounds, ``VELOCITY`` its strength while it sounds, ``HIT``
    1 when it starts, falling to 0 in ``tail`` seconds (as ``colpo``)."""
    groups = {}
    for n in notes:
        groups.setdefault(key_of(n, is_drum), []).append(n)
    out = {}
    for key in sorted(groups, key=lambda k: (k.startswith("nota_"), _order(k, groups[k]))):
        group = groups[key]
        if mode == "HIT":
            out[key] = hits(group, fps, count, tail)
            continue
        values = np.zeros(count)
        for n in group:
            a = max(0, int(math.floor(float(n.start) * fps)))
            b = min(count, max(a + 1, int(math.ceil(float(n.end) * fps))))
            level = min(max(int(n.velocity), 0), 127) / 127.0 if mode == "VELOCITY" else 1.0
            values[a:b] = np.maximum(values[a:b], level)
        out[key] = values
    return out


def _order(key, group):
    return (group[0].pitch if key.startswith("nota_") else 0, key)
