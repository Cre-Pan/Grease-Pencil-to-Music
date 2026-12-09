# SPDX-License-Identifier: GPL-3.0-or-later
"""Ambienti: generated textures (coloured noise, rain, wind, sea, fire, vinyl, riser).

They are instruments like the others: a stroke is a texture that lasts as long as the
stroke. The row sets how bright it is (higher = more treble), the thickness how loud.
Everything is computed here, from noise: no recording, so no licence to carry.

Pure Python + NumPy: no ``bpy`` import.
"""

import numpy as np

from . import music


# (ident, label, description, colour, General MIDI program 0-based)
AMBIENTS = (
    ("AMB_WHITE", "Rumore bianco", "Fruscio pieno, tutte le frequenze: più in alto = più "
     "brillante", (0.92, 0.92, 0.95, 1.0), 122),
    ("AMB_PINK", "Rumore rosa", "Fruscio morbido, come una cascata lontana",
     (1.0, 0.7, 0.8, 1.0), 122),
    ("AMB_BROWN", "Rumore marrone", "Rombo profondo, come il mare sentito da dentro casa",
     (0.6, 0.45, 0.32, 1.0), 122),
    ("AMB_RAIN", "Pioggia", "Gocce sul tetto e scroscio: più in alto = gocce più fitte e "
     "brillanti", (0.45, 0.65, 0.95, 1.0), 122),
    ("AMB_WIND", "Vento", "Raffiche che salgono e scendono: la riga è il fischio del vento",
     (0.75, 0.88, 0.95, 1.0), 121),
    ("AMB_SEA", "Onde del mare", "Onde che arrivano e si ritirano, lente",
     (0.2, 0.55, 0.75, 1.0), 122),
    ("AMB_FIRE", "Fuoco", "Un caminetto: rombo basso e scoppiettii", (1.0, 0.45, 0.15, 1.0),
     122),
    ("AMB_VINYL", "Vinile", "Fruscio e crepitii di un disco: sotto a tutto, fa lo-fi",
     (0.3, 0.3, 0.32, 1.0), 122),
    ("AMB_RISER", "Riser", "Rumore che sale per tutta la durata del tratto, come prima di "
     "un drop", (0.95, 0.85, 0.3, 1.0), 122),
)
IDENTS = tuple(a[0] for a in AMBIENTS)
LEVEL = 0.25  # RMS of every texture, like the noise band


def _spectral_noise(n, rate, rng, gain):
    """White noise shaped by ``gain(freqs)`` with one FFT (never silent: the gain of
    the loudest bin is at least a whisper)."""
    size = music.fast_length(max(n, 2))  # noise is noise: a longer one, cut, is as good
    spectrum = np.fft.rfft(rng.standard_normal(size))
    spectrum *= gain(np.maximum(np.fft.rfftfreq(size, 1.0 / rate), 1.0))
    return np.fft.irfft(spectrum, size)[:n]


def _normalize(signal, level=LEVEL):
    rms = float(np.sqrt(np.mean(signal ** 2))) if len(signal) else 0.0
    return signal * (level / rms) if rms > 1e-12 else signal


def _peak(signal, level):
    """Sparse events (crackles, drops) by their loudest one: their RMS says little."""
    top = float(np.max(np.abs(signal))) if len(signal) else 0.0
    return signal * (level / top) if top > 1e-12 else signal


def _brightness(freq, rate, times=12.0):
    """Cut-off of a texture from the row: middle C (262 Hz) gives ~3 kHz."""
    return float(np.clip(np.median(freq) * times, 250.0, 0.45 * rate))


def _lowpass(cutoff, order=2):
    return lambda f: 1.0 / np.sqrt(1.0 + (f / cutoff) ** (2 * order))


def _colored(n, rate, rng, slope, cutoff):
    """Noise whose power falls as 1/f^slope (0 white, 1 pink, 2 brown), low-passed."""
    low = _lowpass(cutoff)
    return _spectral_noise(n, rate, rng, lambda f: f ** (-slope / 2.0) * low(f)
                           * (f / (f + 20.0)))  # and no DC


def _smooth_random(n, rate, rng, hz, floor=0.0):
    """A slow random curve 0..1 (control points every 1/hz s, smoothly joined)."""
    points = max(int(n / rate * hz) + 3, 3)
    values = rng.uniform(floor, 1.0, points)
    x = np.arange(n) / rate * hz
    i = np.minimum(x.astype(int), points - 2)
    f = x - i
    f = f * f * (3 - 2 * f)
    return values[i] * (1 - f) + values[i + 1] * f


def _impulses(n, rate, rng, per_second, shape):
    """Sum of short events (drops, crackles) at random times: ``shape(rng)`` gives one
    (mono array) per event."""
    out = np.zeros(n)
    count = min(int(rng.poisson(max(per_second, 0.0) * n / rate)), 6000)
    for start in rng.integers(0, max(n, 1), count):
        event = shape(rng)
        end = min(n, start + len(event))
        out[start:end] += event[:end - start]
    return out


def _drop(rate):
    def shape(rng):
        f0 = rng.uniform(1200.0, 4200.0)  # a bubble: its pitch rises as it shrinks
        length = int(rng.uniform(0.006, 0.02) * rate)
        t = np.arange(length) / rate
        rise = f0 * (1.0 + 0.75 * t / max(length / rate, 1e-6))
        return rng.exponential(0.6) * np.sin(2 * np.pi * np.cumsum(rise) / rate) * \
            np.exp(-t / (length / rate / 3.0 + 1e-6))
    return shape


def _crackle(rate, loud=1.0, longest=0.004):
    def shape(rng):
        length = max(int(rng.uniform(0.0003, longest) * rate), 2)
        click = rng.standard_normal(length) * np.exp(-np.arange(length) / (length / 3.0))
        return loud * rng.exponential(0.7) * np.diff(click, prepend=0.0)  # high-passed
    return shape


def render(ident, n, rate, freq, duration, rng):
    """Mono texture of ``n`` samples. ``freq``: per-sample frequency of the row (Hz),
    ``duration``: seconds of the stroke (the riser rises over it)."""
    if n <= 0:
        return np.zeros(0)
    t = np.arange(n) / rate
    cutoff = _brightness(freq, rate)
    if ident == "AMB_WHITE":
        out = _colored(n, rate, rng, 0.0, cutoff)
    elif ident == "AMB_PINK":
        out = _colored(n, rate, rng, 1.0, cutoff * 1.5)
    elif ident == "AMB_BROWN":
        out = _colored(n, rate, rng, 2.0, cutoff * 0.3)
    elif ident == "AMB_RAIN":
        bed = _colored(n, rate, rng, 0.6, cutoff * 1.6)
        density = 25.0 + 60.0 * min(cutoff / 4000.0, 2.0)
        drops = _impulses(n, rate, rng, density, _drop(rate))
        out = _normalize(bed, 0.6) + _peak(drops, 0.9)
    elif ident == "AMB_WIND":
        gusts = _smooth_random(n, rate, rng, 0.35, 0.15)
        whistle = float(np.median(freq)) * (0.8 + 0.5 * _smooth_random(n, rate, rng, 0.25))
        from .synth import _noise_band  # frame-by-frame band of noise
        band = _noise_band(n, rate, whistle / 1.5, whistle * 1.5, rng)
        body = _colored(n, rate, rng, 1.6, cutoff * 0.4)
        out = (_normalize(band, 0.5) + _normalize(body, 0.8)) * (0.25 + gusts)
    elif ident == "AMB_SEA":
        period = rng.uniform(6.0, 9.0)
        swell = 0.5 - 0.5 * np.cos(2 * np.pi * t / period + rng.uniform(0, 2 * np.pi))
        swell = swell ** 2 * (0.6 + 0.4 * _smooth_random(n, rate, rng, 1.0 / period))
        dark = _colored(n, rate, rng, 1.5, cutoff * 0.25)
        foam = _colored(n, rate, rng, 0.5, cutoff * 1.5)
        out = _normalize(dark, 1.0) * (0.15 + swell) + _normalize(foam, 0.6) * swell ** 2
    elif ident == "AMB_FIRE":
        rumble = _colored(n, rate, rng, 2.0, 400.0) * (0.6 + 0.4 * _smooth_random(
            n, rate, rng, 2.0))
        pops = _impulses(n, rate, rng, 6.0 + cutoff / 600.0, _crackle(rate, 1.0, 0.006))
        hiss = _colored(n, rate, rng, 0.3, cutoff * 2.0)
        out = (_normalize(rumble, 0.6) + _peak(pops, 0.9)
               + _normalize(hiss, 0.05))
    elif ident == "AMB_VINYL":
        hiss = _colored(n, rate, rng, 0.4, cutoff * 2.0)
        dust = _impulses(n, rate, rng, 18.0, _crackle(rate, 1.0, 0.001))
        rumble = np.sin(2 * np.pi * 0.55 * t) * _colored(n, rate, rng, 2.0, 60.0)
        out = (_normalize(hiss, 0.25) + _peak(dust, 0.7)
               + _normalize(rumble, 0.2))
    elif ident == "AMB_RISER":
        rise = np.clip(t / max(duration, 1e-3), 0.0, 1.0)
        low = max(float(np.median(freq)), 40.0)
        centre = low * 2.0 ** (5.0 * rise)  # five octaves up over the stroke
        from .synth import _noise_band
        band = _noise_band(n, rate, centre / 1.6, np.minimum(centre * 1.6, 0.45 * rate), rng)
        out = band * (0.2 + 0.8 * rise ** 1.5)
        return out * (LEVEL / max(float(np.sqrt(np.mean(band ** 2))), 1e-12))
    else:
        out = _colored(n, rate, rng, 1.0, cutoff)
    return _normalize(out)
