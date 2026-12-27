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


def _mono(audio):
    audio = np.asarray(audio, dtype=np.float32)
    if audio.ndim == 2:
        return audio.mean(axis=1)
    return audio


def frame_count(seconds, fps):
    return max(1, int(math.ceil(max(float(seconds), 0.0) * float(fps))))


def volume(audio, sample_rate, fps, count):
    mono = _mono(audio)
    hop = sample_rate / fps
    out = np.zeros(count)
    for i in range(count):
        a, b = int(i * hop), int((i + 1) * hop)
        chunk = mono[a:b]
        if len(chunk):
            out[i] = math.sqrt(float(np.mean(chunk.astype(np.float64) ** 2)))
    top = out.max()
    return out / top if top > 0 else out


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


def spectrum(audio, sample_rate, fps, count, bands):
    """``(count, bands)``: the loudness of each band at every frame."""
    mono = _mono(audio)
    bands = int(min(max(bands, 1), 32))
    out = np.zeros((count, bands))
    if not len(mono):
        return out
    window = np.hanning(WINDOW).astype(np.float32)
    freqs = np.fft.rfftfreq(WINDOW, 1.0 / sample_rate)
    edges = band_edges(bands, sample_rate)
    which = np.digitize(freqs, edges) - 1  # band of every bin, -1 / bands outside
    padded = np.concatenate([np.zeros(WINDOW // 2, np.float32), mono,
                             np.zeros(WINDOW, np.float32)])
    hop = sample_rate / fps
    # A sound shorter than the composition: silence after its end.
    starts = np.minimum((np.arange(count) * hop).astype(int), len(padded) - WINDOW)
    frames = np.stack([padded[s:s + WINDOW] for s in starts]) * window
    mags = np.abs(np.fft.rfft(frames, axis=1))
    for j in range(bands):
        cols = which == j
        if cols.any():
            out[:, j] = mags[:, cols].mean(axis=1)
    top = out.max(axis=0)
    top[top <= 0] = 1.0
    return out / top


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
    mono = _mono(audio)
    lo, hi = RANGES[name]
    out = np.zeros(count)
    if not len(mono):
        return out
    window = np.hanning(WINDOW).astype(np.float32)
    freqs = np.fft.rfftfreq(WINDOW, 1.0 / sample_rate)
    cols = (freqs >= lo) & (freqs < hi)
    padded = np.concatenate([np.zeros(WINDOW // 2, np.float32), mono,
                             np.zeros(WINDOW, np.float32)])
    starts = np.minimum((np.arange(count) * sample_rate / fps).astype(int),
                        len(padded) - WINDOW)
    for a in range(0, count, 1024):  # a long song: a piece at a time
        frames = padded[starts[a:a + 1024, None] + np.arange(WINDOW)] * window
        mags = np.abs(np.fft.rfft(frames, axis=1))[:, cols]
        out[a:a + 1024] = np.sqrt((mags ** 2).sum(axis=1))
    top = out.max()
    return out / top if top > 0 else out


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
