# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-layer audio effects on stereo float buffers of shape (n, 2).

Effects may return a longer buffer (echo and reverb tails).

Pure Python + NumPy: no ``bpy`` import.
"""

import numpy as np


_SPECTRA = {}  # (kernel key, fft size) -> spectrum of the kernel(s), most recent last
_SPECTRA_MAX_BYTES = 96 * 1024 * 1024
SINGLE_FFT_MAX = 1 << 22  # longer convolutions go in blocks (memory stays bounded)


def _fft_size(kernel_length):
    # Blocks four times the kernel: fewer, larger FFTs (the loop runs in Python).
    return 1 << int(np.ceil(np.log2(max(4 * kernel_length, 1024))))


_FAST_STEPS = (8, 9, 10, 12, 14, 15, 16)  # eighths of a power of two: factors 2, 3, 5, 7


def _fast_size(n):
    """A fast FFT length >= ``n``: a power of two times 1, 9/8, 5/4, 3/2, 7/4 or 15/8.

    Few lengths (at most 1/7 longer than needed), so the spectrum of a reverb is
    reused while the length of what it plays changes a little."""
    n = max(int(n), 1)
    if n <= 16:
        return n
    shift = max((n - 1).bit_length() - 4, 0)
    for step in _FAST_STEPS:
        if step << shift >= n:
            return step << shift
    return 16 << shift


def _kernel_spectrum(kernel, size, key):
    cache_key = None if key is None else (key, size)
    spectrum = _SPECTRA.get(cache_key) if cache_key is not None else None
    if spectrum is None:
        spectrum = np.fft.rfft(kernel, size, axis=-1)
        if cache_key is not None:
            _SPECTRA[cache_key] = spectrum
            while len(_SPECTRA) > 1 and sum(v.nbytes for v in _SPECTRA.values()) > \
                    _SPECTRA_MAX_BYTES:
                del _SPECTRA[next(iter(_SPECTRA))]
    else:
        _SPECTRA[cache_key] = _SPECTRA.pop(cache_key)  # most recently used
    return spectrum


def _fft_convolve(signal, kernel, key=None):
    """FFT convolution: one FFT of a fast length, or (very long signals) overlap-add
    blocks, so memory stays bounded.

    ``signal``: (n,) or (n, channels); ``kernel``: (m,) or (m, channels), one
    kernel per channel. ``key`` names a kernel that does not change (the reverb
    impulse responses): its spectrum is computed once and reused."""
    signal = np.asarray(signal, dtype=np.float64)
    kernel = np.asarray(kernel, dtype=np.float64)
    m = len(kernel)
    n = len(signal) + m - 1
    # Channels first: the FFTs run over contiguous rows.
    sig = np.ascontiguousarray(signal.T)
    ker = np.ascontiguousarray(kernel.T)
    if kernel.ndim == 1 and signal.ndim == 2:  # the same kernel on every channel
        ker = ker[None, :]
    if n <= SINGLE_FFT_MAX:
        size = _fast_size(n)
        spectrum = _kernel_spectrum(ker, size, key)
        out = np.fft.irfft(np.fft.rfft(sig, size, axis=-1) * spectrum, size, axis=-1)[..., :n]
        return out.T
    size = _fft_size(m)
    block = size - m + 1
    spectrum = _kernel_spectrum(ker, size, key)
    out = np.zeros(sig.shape[:-1] + (n + size,))
    for start in range(0, sig.shape[-1], block):
        chunk = sig[..., start:start + block]
        out[..., start:start + size] += np.fft.irfft(
            np.fft.rfft(chunk, size, axis=-1) * spectrum, size, axis=-1)
    return out[..., :n].T


_IRS = {}  # (length, decay, seed) -> (length, 2) impulse responses, unit energy


def reverb_ir(sample_rate, size=0.5, seed=7):
    """The synthetic stereo impulse response of :func:`reverb` (cached)."""
    decay = 0.3 + float(np.clip(size, 0.0, 1.0)) * 2.7  # ~RT60 in seconds
    length = int(decay * sample_rate)
    key = (length, round(decay, 9), int(sample_rate), seed)
    found = _IRS.get(key)
    if found is None:
        t = np.arange(length) / sample_rate
        rng = np.random.default_rng(seed)
        envelope = np.exp(-t * 6.9 / decay)
        channels = []
        for _ch in range(2):
            ir = rng.uniform(-1.0, 1.0, length) * envelope
            ir /= max(np.sqrt(np.sum(ir ** 2)), 1e-9)
            channels.append(ir)
        found = np.stack(channels, axis=1)
        found.flags.writeable = False
        if len(_IRS) > 8:
            _IRS.clear()
        _IRS[key] = found
    return found, key


ROOMS = ("HALL", "ROOM", "CONCERT", "CHURCH")  # HALL: the synthetic response above
ROOM_LOADER = None  # (room, rate) -> (n, 2) recorded response (samples.py, needs bpy)
_ROOM_FAILED = set()  # rooms whose recording could not be read
_ROOM_IRS = {}  # ("room", room, rate) -> recorded response


def room_ir(room, sample_rate):
    """The recorded response of ``room`` at unit energy per channel, or None (synthetic
    hall, or the recording cannot be read)."""
    if room in (None, "", "HALL") or ROOM_LOADER is None:
        return None
    key = ("room", room, int(sample_rate))
    if key in _ROOM_FAILED:
        return None
    found = _ROOM_IRS.get(key)
    if found is None:
        try:
            found = np.asarray(ROOM_LOADER(room, sample_rate), dtype=np.float64)
        except Exception as error:  # noqa: BLE001 - the synthetic hall plays instead
            print(f"[Doodle Music] ambiente {room} non letto: {error!r}")
            _ROOM_FAILED.add(key)  # not read again at every render (nor in a thread)
            return None
        found = found / np.maximum(np.sqrt(np.sum(found ** 2, axis=0)), 1e-9)
        found.flags.writeable = False
        _ROOM_IRS[key] = found  # a few rooms at most: kept (never read in a thread)
    return found, key


# --- Parameters that change in time ------------------------------------------------
#
# Any effect parameter may be a plain number or an :class:`Automation`: its value
# for every moment of the sound (keyframes and F-Curve modifiers of the Graph
# Editor, read by animix). The effects read a parameter with :func:`param`, which
# gives one value per sample; a plain number keeps the exact code it had before.


class Automation:
    """A parameter that changes in time: ``values`` sampled ``rate`` times per second
    from second 0 of the render (the start of the composition's sound). Past its ends
    the value is the first or last one.

    Hashable and compared by a digest of its values (render keys and caches change
    with the curve), and its ``repr`` is that digest."""

    __slots__ = ("rate", "values", "digest")

    def __init__(self, rate, values, digest=None):
        import hashlib
        self.rate = float(rate)
        values = np.array(values, dtype=np.float64)
        values.flags.writeable = False
        self.values = values
        if digest is None:
            h = hashlib.blake2b(digest_size=12)
            h.update(repr(round(self.rate, 6)).encode())
            h.update(np.ascontiguousarray(values, dtype=np.float32).tobytes())
            digest = h.hexdigest()
        self.digest = digest

    def __repr__(self):
        return f"Automation({self.digest})"

    def __hash__(self):
        return hash(self.digest)

    def __eq__(self, other):
        return isinstance(other, Automation) and other.digest == self.digest

    def __float__(self):
        """The mean value: for code that needs one number (labels, old callers)."""
        return float(np.mean(self.values)) if len(self.values) else 0.0

    def __round__(self, digits=None):
        return self  # round(x, 4) of a number in a key keeps the curve

    def __copy__(self):
        return self  # never changed: dataclasses.astuple need not copy the values

    def __deepcopy__(self, _memo):
        return self

    @property
    def low(self):
        return float(np.min(self.values)) if len(self.values) else 0.0

    @property
    def high(self):
        return float(np.max(self.values)) if len(self.values) else 0.0

    def mapped(self, fn):
        """A new curve with ``fn`` applied to every value (NumPy in, NumPy out)."""
        return Automation(self.rate, fn(np.asarray(self.values, dtype=np.float64)))

    def sample(self, n, sample_rate, offset=0.0):
        """``n`` values, one per sample from ``offset`` seconds (linear in between)."""
        if not len(self.values):
            return np.zeros(int(n))
        position = (offset + np.arange(int(n), dtype=np.float64) / sample_rate) * self.rate
        return np.interp(position, np.arange(len(self.values), dtype=np.float64), self.values)


def is_automated(value):
    return isinstance(value, Automation)


def param(value, n, sample_rate, offset=0.0):
    """A parameter as ``n`` values per sample from ``offset`` seconds (an Automation),
    or the number itself (a plain parameter)."""
    if isinstance(value, Automation):
        return value.sample(n, sample_rate, offset)
    return float(value)


def peak(value):
    """The highest value a parameter reaches (is an effect ever heard?)."""
    return value.high if isinstance(value, Automation) else float(value)


def delay(buffer, sample_rate, time_seconds, feedback, mix, ping_pong=True, max_tail=4.0,
          offset=0.0):
    """Echo repeats; with ``ping_pong`` they bounce between left and right.

    Each parameter may be an :class:`Automation` (``offset``: seconds of the curves at
    the first sample). The mix and the repeats are a send: they are taken when the
    sound enters the echo, so its repeats die away after the mix goes to 0. A time
    that changes reads the echo like a tape whose head moves (the pitch bends)."""
    if any(isinstance(v, Automation) for v in (time_seconds, feedback, mix)):
        return _delay_automated(buffer, sample_rate, time_seconds, feedback, mix, ping_pong,
                                max_tail, offset)
    step = int(round(time_seconds * sample_rate))
    if mix <= 0.0 or step <= 0 or len(buffer) == 0:
        return buffer
    feedback = float(np.clip(feedback, 0.0, 0.95))
    repeats = 1
    while (repeats < 16 and feedback ** repeats >= 0.01
           and (repeats + 1) * step <= max_tail * sample_rate):
        repeats += 1
    out = np.zeros((len(buffer) + repeats * step, 2), dtype=np.float32)
    out[:len(buffer)] += buffer
    for k in range(1, repeats + 1):
        echo = buffer[:, ::-1] if (ping_pong and k % 2 == 1) else buffer
        out[k * step:k * step + len(buffer)] += echo * (mix * feedback ** (k - 1))
    return out


def _delay_automated(buffer, sample_rate, time_seconds, feedback, mix, ping_pong, max_tail,
                     offset):
    n = len(buffer)
    if peak(mix) <= 0.0 or n == 0:
        return buffer
    longest = max(peak(time_seconds), 0.0)
    shortest = time_seconds.low if isinstance(time_seconds, Automation) else longest
    step_max = int(round(longest * sample_rate))
    if step_max <= 0:
        return buffer
    fb_max = float(np.clip(peak(feedback), 0.0, 0.95))
    repeats = 1
    while (repeats < 16 and fb_max ** repeats >= 0.01
           and (repeats + 1) * max(shortest, 1e-3) <= max_tail):
        repeats += 1
    total = n + repeats * step_max
    out = np.zeros((total, 2), dtype=np.float32)
    out[:n] += buffer
    t = np.arange(total, dtype=np.float64)
    delay_n = np.maximum(np.broadcast_to(param(time_seconds, total, sample_rate, offset),
                                         (total,)) * sample_rate, 1.0)
    source = np.arange(n, dtype=np.float64)
    gain_curve = np.broadcast_to(param(mix, n, sample_rate, offset), (n,))
    fb_curve = np.clip(np.broadcast_to(param(feedback, n, sample_rate, offset), (n,)),
                       0.0, 0.95)
    for k in range(1, repeats + 1):
        position = t - k * delay_n  # where in the input this repeat reads
        inside = (position >= 0.0) & (position <= n - 1)
        if not inside.any():
            continue
        lo, hi = np.argmax(inside), total - np.argmax(inside[::-1])
        pos = position[lo:hi]
        # Send: the gain of the moment the sound entered the echo.
        gain = np.interp(pos, source, gain_curve * fb_curve ** (k - 1), left=0.0, right=0.0)
        for ch in range(2):
            src = 1 - ch if (ping_pong and k % 2 == 1) else ch
            values = np.interp(pos, source, buffer[:, src], left=0.0, right=0.0)
            out[lo:hi, ch] += (values * gain).astype(np.float32)
    return out


REVERB_SIZE_STEPS = 8  # an animated room size blends the responses of 9 sizes


def reverb(buffer, sample_rate, mix, size=0.5, seed=7, room="HALL", offset=0.0):
    """Convolution with a synthetic, exponentially decaying noise tail, or (``room``) with
    the recorded response of a room: then ``size`` is the room's own.

    ``mix`` and ``size`` may be an :class:`Automation`: the mix is a send (the tail of
    what already went in keeps ringing), a size that changes blends the responses of
    the nearest sizes."""
    if peak(mix) <= 0.0 or len(buffer) == 0:
        return buffer
    recorded = room_ir(room, sample_rate)
    if not isinstance(mix, Automation) and (recorded is not None
                                            or not isinstance(size, Automation)):
        ir, key = recorded if recorded is not None else reverb_ir(sample_rate, size, seed)
        length = len(ir)
        predelay = 0 if recorded is not None else int(0.015 * sample_rate)
        out = np.zeros((len(buffer) + length + predelay - 1, 2), dtype=np.float32)
        out[:len(buffer)] += buffer
        wet = _fft_convolve(np.asarray(buffer[:, :2], dtype=np.float64), ir, key=key)
        out[predelay:predelay + len(wet)] += (wet * mix).astype(np.float32)
        return out
    n = len(buffer)
    dry = np.asarray(buffer[:, :2], dtype=np.float64)
    send = dry * np.broadcast_to(param(mix, n, sample_rate, offset), (n,))[:, None]
    parts = []  # (response, its key, the sound that goes into it)
    if recorded is not None or not isinstance(size, Automation):
        ir, key = recorded if recorded is not None else reverb_ir(sample_rate, size, seed)
        parts.append((ir, key, send))
    else:
        where = np.clip(size.sample(n, sample_rate, offset), 0.0, 1.0) * REVERB_SIZE_STEPS
        below = np.floor(where).astype(np.int64)
        part = where - below
        for step in range(REVERB_SIZE_STEPS + 1):
            weight = np.where(below == step, 1.0 - part, 0.0) + np.where(below + 1 == step,
                                                                         part, 0.0)
            if not weight.any():
                continue
            ir, key = reverb_ir(sample_rate, step / REVERB_SIZE_STEPS, seed)
            parts.append((ir, key, send * weight[:, None]))
    predelay = 0 if recorded is not None else int(0.015 * sample_rate)
    length = max(len(ir) for ir, _key, _send in parts)
    out = np.zeros((n + length + predelay - 1, 2), dtype=np.float32)
    out[:n] += buffer
    for ir, key, signal in parts:
        wet = _fft_convolve(signal, ir, key=key)
        out[predelay:predelay + len(wet)] += wet.astype(np.float32)
    return out


def lofi(buffer, sample_rate, amount, seed=11, offset=0.0):
    """Sample-rate and bit-depth reduction, tape wobble and a little hiss.

    ``amount`` may be an :class:`Automation`: where it is 0 the sound is untouched."""
    if isinstance(amount, Automation):
        return _lofi_automated(buffer, sample_rate, amount, seed, offset)
    amount = float(np.clip(amount, 0.0, 1.0))
    if amount <= 0.0 or len(buffer) == 0:
        return buffer
    n = len(buffer)
    idx = np.arange(n, dtype=np.float64)
    # Wow: slow pitch wobble as a time warp.
    wobble = amount * 0.003 * sample_rate * np.sin(2 * np.pi * 0.5 * idx / sample_rate)
    warped = np.stack([np.interp(idx + wobble, idx, buffer[:, ch]) for ch in range(2)], axis=1)
    hold = 1 + int(amount * 7)
    held = warped[(np.arange(n) // hold) * hold]
    levels = 2.0 ** (15.0 - amount * 11.0)
    crushed = np.round(held * levels) / levels
    rng = np.random.default_rng(seed)
    hiss = rng.normal(0.0, 0.004 * amount, (n, 2))
    return (crushed + hiss).astype(np.float32)


def _lofi_automated(buffer, sample_rate, amount, seed, offset):
    n = len(buffer)
    if amount.high <= 0.0 or n == 0:
        return buffer
    a = np.clip(amount.sample(n, sample_rate, offset), 0.0, 1.0)
    idx = np.arange(n, dtype=np.float64)
    wobble = a * 0.003 * sample_rate * np.sin(2 * np.pi * 0.5 * idx / sample_rate)
    warped = np.stack([np.interp(idx + wobble, idx, buffer[:, ch]) for ch in range(2)], axis=1)
    hold = 1 + (a * 7).astype(np.int64)
    held = warped[(np.arange(n) // hold) * hold]
    levels = (2.0 ** (15.0 - a * 11.0))[:, None]
    crushed = np.round(held * levels) / levels
    rng = np.random.default_rng(seed)
    hiss = rng.normal(0.0, 1.0, (n, 2)) * (0.004 * a)[:, None]
    out = crushed + hiss
    off = a <= 0.0
    out[off] = buffer[off]  # where the amount is 0 the sound is exactly the same
    return out.astype(np.float32)


# --- Performance effects (the DJ pad of GarageBand, Beat Repeat of Ableton) ---------
#
# Every amount may be a number or an :class:`Automation` (keyframes and the Graph
# Editor); ``offset`` is where the buffer starts in the composition's sound (where its
# curves are read from). The rhythmic ones follow the BPM, with their bars counted from
# the start of the buffer: every render starts a loop (a section, or a repetition).

def _silent(value):
    """True when an amount is zero everywhere (the effect does nothing)."""
    if np.ndim(value) == 0:
        return float(value) <= 0.0
    return not np.any(np.asarray(value) > 0.0)


def _flat(value):
    """A per-sample array that never changes becomes its number (the fast path)."""
    if np.ndim(value) and len(value) and np.all(value == value[0]):
        return float(value[0])
    return value


def _read(buffer, position, wrap=False):
    """``buffer`` read at fractional sample ``position`` (linear interpolation);
    outside the buffer: silence, or the buffer again with ``wrap``."""
    n = len(buffer)
    if wrap:
        position = np.mod(position, n)
    base = np.floor(position).astype(np.int64)
    frac = (position - base).astype(np.float32)[:, None]
    inside = (base >= 0) & (base < n)
    lo = np.clip(base, 0, n - 1)
    hi = np.mod(lo + 1, n) if wrap else np.clip(lo + 1, 0, n - 1)
    out = buffer[lo] * (1.0 - frac) + buffer[hi] * frac
    if not wrap:
        out[~inside] = 0.0
    return out.astype(np.float32, copy=False)


def varispeed(buffer, sample_rate, semitones, offset=0.0):
    """Tape / turntable speed: +12 = twice as fast and an octave higher.

    The pitch and the tempo change together (no time stretching). The buffer is
    a loop, so a faster speed reads it again from the start."""
    n = len(buffer)
    st = _flat(param(semitones, n, sample_rate, offset)) if n else 0.0
    if n == 0 or (np.ndim(st) == 0 and st == 0.0):
        return buffer
    speed = np.power(2.0, np.asarray(st, dtype=np.float64) / 12.0)
    if np.ndim(speed) == 0:
        position = np.arange(n, dtype=np.float64) * float(speed)
    else:
        position = np.concatenate(([0.0], np.cumsum(speed[:-1])))
    return _read(np.asarray(buffer, dtype=np.float32), position, wrap=True)


VINYL_MODES = ("CYCLE", "CURVE")


def vinyl_stop(buffer, sample_rate, amount, bpm, beats=1.0, every=4.0, mode="CYCLE",
               offset=0.0):
    """Disc stop.

    ``CYCLE``: in the last ``beats`` of every ``every`` beats the record slows down
    (``amount`` 1 = to a stop), then the next cycle starts again at full speed.
    ``CURVE``: the speed is ``1 - amount`` at every moment (keyframes, or the live
    pad); where ``amount`` goes back to 0 the record is let go, back on the beat."""
    n = len(buffer)
    if n == 0 or peak(amount) <= 0.0:
        return buffer
    amt = param(amount, n, sample_rate, offset)
    index = np.arange(n, dtype=np.int64)
    if mode == "CURVE":
        slow = np.clip(np.broadcast_to(amt, (n,)), 0.0, 1.0)
        braking = slow > 0.0
        starts = braking & ~np.concatenate(([False], braking[:-1]))
        start = np.maximum.accumulate(np.where(starts, index, 0))
        start = np.where(braking, start, index)
    else:
        beat = 60.0 / bpm if bpm > 0 else 0.5
        period = max(1, int(round(every * beat * sample_rate)))
        brake = max(1, min(period, int(round(beats * beat * sample_rate))))
        phase = index % period
        into = (phase - (period - brake)).astype(np.float64) / brake  # 0..1 in the brake
        slow = np.clip(amt, 0.0, 1.0) * np.clip(into, 0.0, 1.0)
        start = index - phase
    speed = 1.0 - slow
    played = np.concatenate(([0.0], np.cumsum(speed[:-1])))  # samples read before i
    position = start + played - played[start]
    out = _read(np.asarray(buffer, dtype=np.float32), position)
    # A real deck also loses level as it stops (the slowest bit is a low rumble).
    out *= np.clip(speed * 1.5, 0.0, 1.0).astype(np.float32)[:, None]
    return out


GATE_SHAPES = ("SQUARE", "SINE", "PUMP")  # gate, tremolo, sidechain "pump"
GATE_EDGE = 0.003  # seconds of the gate's edges (no clicks)


def gate(buffer, sample_rate, depth, bpm, beats=0.25, shape="SQUARE", offset=0.0):
    """Rhythmic volume: open and closed every ``beats`` (Gate), a smooth wave
    (Tremolo) or a duck at every pulse that swells back (Pompa, like a sidechain).
    ``depth`` 1 = down to silence; ``beats`` may also change in time."""
    n = len(buffer)
    if n == 0 or peak(depth) <= 0.0:
        return buffer
    dep = _flat(param(depth, n, sample_rate, offset))
    beat = 60.0 / bpm if bpm > 0 else 0.5
    period = np.maximum(np.asarray(_flat(param(beats, n, sample_rate, offset)),
                                   dtype=np.float64), 1.0 / 64.0) * beat * sample_rate
    if np.ndim(period) == 0:
        phase = np.mod(np.arange(n, dtype=np.float64) / float(period), 1.0)
    else:
        phase = np.mod(np.concatenate(([0.0], np.cumsum(1.0 / period[:-1]))), 1.0)
    if shape == "SINE":
        lfo = 0.5 + 0.5 * np.cos(2.0 * np.pi * phase)
    elif shape == "PUMP":
        lfo = np.sin(0.5 * np.pi * np.minimum(phase / 0.6, 1.0)) ** 2
    else:  # open in the first half of each cycle, with short ramps
        edge = np.maximum(GATE_EDGE * sample_rate / period, 1e-6)
        signed = np.where(phase < 0.5, np.minimum(phase, 0.5 - phase),
                          -np.minimum(phase - 0.5, 1.0 - phase))
        lfo = np.clip(0.5 + signed / edge, 0.0, 1.0)
    gain = 1.0 - np.clip(dep, 0.0, 1.0) * (1.0 - lfo)
    return (np.asarray(buffer, dtype=np.float32) * gain.astype(np.float32)[:, None])


REPEAT_FADE = 0.002  # seconds faded at both ends of each repeated slice


def snap_beats(beats):
    """The grid of the Repeater: the nearest power of two of a beat (2, 1, 1/2...)."""
    beats = min(max(float(beats), 1.0 / 32.0), 4.0)
    return float(2.0 ** round(np.log2(beats)))


def repeater(buffer, sample_rate, mix, bpm, beats=0.25, every=4.0, offset=0.0):
    """Beat repeat: where ``mix`` is above zero, the slice of ``beats`` under the
    playhead is held and repeated (a stutter), and caught again every ``every`` beats.

    Keyed on and off, the slice is the one at the moment it was switched on
    (snapped to the grid, as the pad of GarageBand does)."""
    n = len(buffer)
    if n == 0 or peak(mix) <= 0.0:
        return buffer
    m = _flat(param(mix, n, sample_rate, offset))
    beat = 60.0 / bpm if bpm > 0 else 0.5
    length = max(8, int(round(snap_beats(beats) * beat * sample_rate)))
    interval = max(length, int(round(max(every, 0.0) * beat * sample_rate)) or n)
    index = np.arange(n, dtype=np.int64)
    bar = (index // interval) * interval
    if np.ndim(m) == 0:
        catch = bar
    else:
        active = m > 0.0
        starts = active & ~np.concatenate(([False], active[:-1]))
        run_start = np.maximum.accumulate(np.where(starts, index, 0))
        # Snapped to the nearest line of the grid (a sampled step starts a hair early).
        snapped = ((run_start + length // 2) // length) * length
        catch = np.maximum(snapped, bar)
    into = (index - catch) % length
    source = np.minimum(catch + into, n - 1)
    fade = max(1.0, REPEAT_FADE * sample_rate)
    window = np.minimum(1.0, np.minimum(into + 1.0, length - into) / fade)
    x = np.asarray(buffer, dtype=np.float32)
    held = x[source] * window.astype(np.float32)[:, None]
    m = np.clip(m, 0.0, 1.0)
    if np.ndim(m) == 0:
        return x * np.float32(1.0 - m) + held * np.float32(m)
    m = m.astype(np.float32)[:, None]
    return x * (1.0 - m) + held * m


def apply_performance(buffer, sample_rate, settings, bpm, offset=0.0):
    """Varispeed, Stop disco, Ripetitore and Gate of ``settings`` (each left out when
    its amount is zero; settings without them, as the instrument's, change nothing)."""
    out = varispeed(buffer, sample_rate, getattr(settings, "varispeed", 0.0), offset)
    out = vinyl_stop(out, sample_rate, getattr(settings, "vinyl_amount", 0.0), bpm,
                     getattr(settings, "vinyl_beats", 1.0), getattr(settings, "vinyl_every", 4.0),
                     getattr(settings, "vinyl_mode", "CYCLE"), offset)
    out = repeater(out, sample_rate, getattr(settings, "repeat_mix", 0.0), bpm,
                   getattr(settings, "repeat_beats", 0.25),
                   getattr(settings, "repeat_every", 4.0), offset)
    out = gate(out, sample_rate, getattr(settings, "gate_depth", 0.0), bpm,
               getattr(settings, "gate_beats", 0.25), getattr(settings, "gate_shape", "SQUARE"),
               offset)
    return out


# --- Filter (DJ filter, as GarageBand's Live Loops FX) ------------------------------------
#
# A low pass, high pass or band pass with cutoff and resonance, like Web Audio's
# BiquadFilterNode (the web app uses one): the response is that of the same biquad
# (Audio EQ Cookbook), applied in the frequency domain, so only NumPy is needed.
# Constant settings: one FFT over the whole buffer. Settings that change in time
# (arrays, one value per sample: automation) go in short overlapping blocks (STFT),
# each with the response of the settings at its centre.

FILTER_TYPES = ("LOWPASS", "HIGHPASS", "BANDPASS")
FILTER_MIN_HZ = 20.0
FILTER_MAX_HZ = 20000.0
FILTER_Q_MIN = 0.5  # resonance 0: no peak at all
FILTER_Q_MAX = 18.0  # resonance 1: a sharp, whistling peak
FILTER_TAIL_MAX = 2.0  # seconds of ringing kept after the buffer (resonant low cutoffs)
STFT_FRAME = 2048  # samples of one block of the time-varying filter
STFT_HOP = STFT_FRAME // 4  # Hann blocks overlapping by 3/4 add up to a constant (2)
STFT_FFT = 4 * STFT_FRAME  # zero padding: the ringing of a block does not wrap around
STFT_CHUNK = 128  # blocks transformed together (memory stays bounded)

# Presets: (name, type, cutoff 0..1, resonance 0..1, mix)
FILTER_PRESETS = (
    ("UNDERWATER", "Sott'acqua", "LOWPASS", 0.32, 0.35, 1.0),
    ("PHONE", "Telefono", "BANDPASS", 0.6, 0.3, 1.0),
    ("RADIO", "Radio lontana", "HIGHPASS", 0.45, 0.2, 1.0),
    ("SWEEP", "Fischio", "LOWPASS", 0.55, 0.85, 1.0),
)


def filter_hz(cutoff):
    """Cutoff 0..1 (the X of the pad) to Hz: logarithmic, 20 Hz .. 20 kHz."""
    x = np.clip(cutoff, 0.0, 1.0)
    return FILTER_MIN_HZ * (FILTER_MAX_HZ / FILTER_MIN_HZ) ** x


def filter_cutoff(hz):
    """Inverse of :func:`filter_hz`."""
    hz = np.clip(hz, FILTER_MIN_HZ, FILTER_MAX_HZ)
    return np.log(hz / FILTER_MIN_HZ) / np.log(FILTER_MAX_HZ / FILTER_MIN_HZ)


def filter_q(resonance):
    """Resonance 0..1 (the Y of the pad) to the Q of the biquad: logarithmic."""
    r = np.clip(resonance, 0.0, 1.0)
    return FILTER_Q_MIN * (FILTER_Q_MAX / FILTER_Q_MIN) ** r


def biquad_response(kind, freqs, rate, hz, q):
    """Complex response at ``freqs`` (Hz) of the biquad of BiquadFilterNode.

    ``hz`` and ``q`` may be arrays of shape (frames, 1): one response per row.
    ``q`` is the linear Q (Web Audio takes it in dB for the low and high pass:
    20 * log10(q))."""
    w0 = 2.0 * np.pi * np.clip(hz, 1.0, 0.49 * rate) / rate
    cos, sin = np.cos(w0), np.sin(w0)
    alpha = sin / (2.0 * np.maximum(q, 1e-3))
    if kind == "HIGHPASS":
        b0, b1, b2 = (1 + cos) / 2, -(1 + cos), (1 + cos) / 2
    elif kind == "BANDPASS":  # constant 0 dB peak gain (Web Audio's band pass)
        b0, b1, b2 = alpha, 0.0 * cos, -alpha
    else:
        b0, b1, b2 = (1 - cos) / 2, 1 - cos, (1 - cos) / 2
    a0, a1, a2 = 1 + alpha, -2 * cos, 1 - alpha
    z1 = np.exp(-2j * np.pi * np.asarray(freqs) / rate)
    z2 = z1 * z1
    return (b0 + b1 * z1 + b2 * z2) / (a0 + a1 * z1 + a2 * z2)


def _filter_tail(hz, q, rate):
    """Samples of ringing kept after the buffer: the poles decay as exp(-pi f t / Q)."""
    seconds = 7.0 * float(np.max(q)) / (np.pi * max(float(np.min(hz)), 1.0)) + 0.005
    return int(min(seconds, FILTER_TAIL_MAX) * rate)


def _filter_static(x, rate, kind, hz, q):
    n = len(x)
    out_n = n + _filter_tail(hz, q, rate)
    size = _fast_size(out_n)
    spectrum = np.fft.rfft(np.ascontiguousarray(x.T), size, axis=-1)
    spectrum *= biquad_response(kind, np.fft.rfftfreq(size, 1.0 / rate), rate, hz, q)
    return np.fft.irfft(spectrum, size, axis=-1)[:, :out_n].T


def _filter_blocks(x, rate, kind, hz, q):
    """Time-varying filter: Hann blocks, each filtered with the settings at its centre."""
    n = len(x)
    tail = STFT_FFT - STFT_FRAME
    frames = (n + STFT_FRAME) // STFT_HOP + 1
    padded = np.zeros((STFT_FRAME + frames * STFT_HOP + STFT_FFT, x.shape[1]))
    padded[STFT_FRAME:STFT_FRAME + n] = x  # starts one frame early: the first samples
    out = np.zeros_like(padded)            # get the full overlap too
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(STFT_FRAME) / STFT_FRAME)
    freqs = np.fft.rfftfreq(STFT_FFT, 1.0 / rate)
    centres = np.arange(frames) * STFT_HOP + STFT_FRAME // 2 - STFT_FRAME
    at = np.clip(centres, 0, n - 1)
    hz_f = np.broadcast_to(hz, (n,))[at][:, None]
    q_f = np.broadcast_to(q, (n,))[at][:, None]
    starts = np.arange(frames) * STFT_HOP
    for first in range(0, frames, STFT_CHUNK):
        rows = starts[first:first + STFT_CHUNK]
        idx = rows[:, None] + np.arange(STFT_FRAME)[None, :]
        blocks = padded[idx] * window[None, :, None]  # (blocks, frame, channels)
        spectrum = np.fft.rfft(blocks, STFT_FFT, axis=1)
        spectrum *= biquad_response(kind, freqs, rate, hz_f[first:first + STFT_CHUNK],
                                    q_f[first:first + STFT_CHUNK])[:, :, None]
        wet = np.fft.irfft(spectrum, STFT_FFT, axis=1)
        for k, start in enumerate(rows):
            out[start:start + STFT_FFT] += wet[k]
    out *= STFT_HOP / window.sum()  # the overlapping windows add up to 2
    end = min(STFT_FRAME + n + min(tail, _filter_tail(hz, q, rate)), len(out))
    return out[STFT_FRAME:end]


def dj_filter(buffer, sample_rate, kind="LOWPASS", cutoff=1.0, resonance=0.0, mix=1.0,
              offset=0.0):
    """DJ filter. ``cutoff`` and ``resonance`` are 0..1 (the X and Y of the pad,
    :func:`filter_hz` and :func:`filter_q`), ``mix`` the share of filtered sound.
    Each may be a number, an array with one value per sample or an :class:`Automation`
    (``offset``: seconds of the curves at the first sample of ``buffer``).

    The result is longer than ``buffer`` by the ringing of the filter."""
    if len(buffer) == 0:
        return buffer
    n = len(buffer)
    cutoff, resonance, mix = (param(v, n, sample_rate, offset) if isinstance(v, Automation)
                              else v for v in (cutoff, resonance, mix))
    mix = np.clip(np.asarray(mix, dtype=np.float64), 0.0, 1.0)
    if not np.any(mix > 0.0):
        return buffer
    x = np.asarray(buffer, dtype=np.float64)
    hz = filter_hz(np.asarray(cutoff, dtype=np.float64))
    q = filter_q(np.asarray(resonance, dtype=np.float64))
    if hz.ndim == 0 and q.ndim == 0:
        wet = _filter_static(x, sample_rate, kind, float(hz), float(q))
    else:
        wet = _filter_blocks(x, sample_rate, kind, hz, q)
    if mix.ndim:  # the dry part follows the mix sample by sample; after the end, the last
        mix = np.concatenate((mix, np.full(len(wet) - n, mix[-1])))[:, None]
    out = wet * mix
    out[:n] += x * (1.0 - mix[:n] if np.ndim(mix) else 1.0 - mix)
    return out.astype(np.float32)


# --- Dinamica e Stereo: EQ, Compressore, Stereo (the web app's LayerFX eq / compressor / stereo)

EQ_LOW_HZ = 200.0
EQ_HIGH_HZ = 5000.0
EQ_MID_Q = 0.9


def eq_coefficients(kind, rate, hz, q, db):
    """``(b0, b1, b2, a1, a2)`` of a shelf or a peak of the Audio EQ Cookbook (R.
    Bristow-Johnson), normalised by a0: LOWSHELF / HIGHSHELF (slope 1) or PEAKING."""
    w0 = 2.0 * np.pi * min(max(hz, 1.0), 0.49 * rate) / rate
    cos, sin, a = np.cos(w0), np.sin(w0), 10.0 ** (db / 40.0)
    if kind == "PEAKING":
        alpha = sin / (2.0 * q)
        b = (1 + alpha * a, -2 * cos, 1 - alpha * a)
        den = (1 + alpha / a, -2 * cos, 1 - alpha / a)
    else:
        sq = 2.0 * np.sqrt(a) * (sin / 2.0 * np.sqrt(2.0))
        if kind == "LOWSHELF":
            b = (a * ((a + 1) - (a - 1) * cos + sq), 2 * a * ((a - 1) - (a + 1) * cos),
                 a * ((a + 1) - (a - 1) * cos - sq))
            den = ((a + 1) + (a - 1) * cos + sq, -2 * ((a - 1) + (a + 1) * cos),
                   (a + 1) + (a - 1) * cos - sq)
        else:
            b = (a * ((a + 1) + (a - 1) * cos + sq), -2 * a * ((a - 1) + (a + 1) * cos),
                 a * ((a + 1) + (a - 1) * cos - sq))
            den = ((a + 1) - (a - 1) * cos + sq, 2 * ((a - 1) - (a + 1) * cos),
                   (a + 1) - (a - 1) * cos - sq)
    return (b[0] / den[0], b[1] / den[0], b[2] / den[0], den[1] / den[0], den[2] / den[0])


def eq(buffer, sample_rate, low=0.0, mid=0.0, high=0.0, mid_hz=1000.0):
    """Three bands in dB: a low shelf at 200 Hz, a peak at ``mid_hz`` and a high shelf at
    5 kHz. The biquads' own (causal) response, applied in one FFT: the same sound as the
    web app, which runs them sample by sample. Same length as ``buffer``."""
    bands = [(k, hz, float(db)) for k, hz, db in (("LOWSHELF", EQ_LOW_HZ, low),
                                                 ("PEAKING", mid_hz, mid),
                                                 ("HIGHSHELF", EQ_HIGH_HZ, high))
             if abs(float(db)) > 0.01]
    x = np.asarray(buffer)
    if not bands or len(x) == 0:
        return buffer
    n = len(x)
    size = _fast_size(n + int(0.25 * sample_rate))
    spectrum = np.fft.rfft(np.ascontiguousarray(np.asarray(x, dtype=np.float64).T), size, axis=-1)
    z1 = np.exp(-2j * np.pi * np.fft.rfftfreq(size, 1.0 / sample_rate) / sample_rate)
    z2 = z1 * z1
    for kind, hz, db in bands:
        b0, b1, b2, a1, a2 = eq_coefficients(kind, sample_rate, float(hz), EQ_MID_Q, db)
        spectrum *= ((b0 + b1 * z1 + b2 * z2) / (1.0 + a1 * z1 + a2 * z2))[None, :]
    return np.fft.irfft(spectrum, size, axis=-1)[:, :n].T.astype(np.float32)


COMP_KNEE_DB = 6.0


def compressor(buffer, sample_rate, threshold_db=-18.0, ratio=4.0, attack_ms=10.0,
               release_ms=150.0, mix=1.0):
    """The Compressore of a layer: :func:`compress_gain` with its settings, then a make-up
    gain for half of what it takes at the threshold; ``mix`` below 1 is parallel
    compression."""
    x = np.asarray(buffer)
    mix = float(mix)
    if mix <= 0.0 or ratio <= 1.0 or len(x) == 0:
        return buffer
    gain = compress_gain(x, sample_rate, threshold_db, ratio, COMP_KNEE_DB,
                         attack_ms / 1000.0, release_ms / 1000.0)
    makeup = 10.0 ** (-threshold_db * (1.0 - 1.0 / ratio) * 0.5 / 20.0)
    k = 1.0 - mix + mix * gain * makeup
    return (x * k[:, None]).astype(np.float32)


def stereo(buffer, sample_rate, width=1.0, pan=0.0, bpm=120.0, pan_beats=2.0):
    """Larghezza (mid/side: 0 mono, 1 as it is, 2 twice as wide) and Autopan (from one side
    to the other and back every ``pan_beats``, equal power)."""
    x = np.asarray(buffer)
    width = min(max(float(width), 0.0), 2.0)
    pan = min(max(float(pan), 0.0), 1.0)
    if (abs(width - 1.0) < 1e-3 and pan <= 0.0) or len(x) == 0:
        return buffer
    mid = (x[:, 0] + x[:, 1]) * 0.5
    side = (x[:, 0] - x[:, 1]) * 0.5 * width
    left, right = mid + side, mid - side
    if pan > 0.0:
        beat = 60.0 / bpm if bpm > 0 else 0.5
        period = max(float(pan_beats), 1.0 / 16.0) * beat * sample_rate
        angle = (pan * np.sin(2.0 * np.pi * np.arange(len(x)) / period) + 1.0) * np.pi / 4.0
        left = left * np.cos(angle) * np.sqrt(2.0)
        right = right * np.sin(angle) * np.sqrt(2.0)
    return np.stack((left, right), axis=1).astype(np.float32)


def _plain(value, default):
    """A number for the effects that take no curves (an Automation: its loudest value)."""
    if isinstance(value, Automation):
        return float(peak(value))
    return default if value is None else float(value)


def apply_chain(buffer, sample_rate, settings, bpm, room="HALL", offset=0.0):
    """``settings``: object with delay_mix, delay_beats, delay_feedback,
    reverb_mix, reverb_size and lofi attributes (and optionally the performance
    effects of :func:`apply_performance` and the colour effects of ``color_fx.apply``,
    in this order, before them, Freeze and Grani of ``grain_fx.apply`` after the lo-fi,
    and filter_type, filter_cutoff, filter_resonance,
    filter_mix, after them); ``room``: the composition's room.

    Any of them may be an :class:`Automation`; ``offset``: seconds of the curves at the
    first sample of ``buffer`` (where it starts in the composition's sound)."""
    from . import color_fx
    out = apply_performance(buffer, sample_rate, settings, bpm, offset)
    out = color_fx.apply(out, sample_rate, settings, offset)
    out = lofi(out, sample_rate, settings.lofi, offset=offset)
    get = lambda name, default: _plain(getattr(settings, name, default), default)  # noqa: E731
    out = eq(out, sample_rate, get("eq_low", 0.0), get("eq_mid", 0.0), get("eq_high", 0.0),
             get("eq_mid_hz", 1000.0))
    out = compressor(out, sample_rate, get("comp_threshold", -18.0), get("comp_ratio", 4.0),
                     get("comp_attack", 10.0), get("comp_release", 150.0),
                     get("comp_mix", 0.0))
    from . import grain_fx
    out = grain_fx.apply(out, sample_rate, settings, bpm, offset)  # Freeze, Grani
    beat = 60.0 / bpm if bpm > 0 else 0.5
    beats = settings.delay_beats
    seconds = beats.mapped(lambda v: v * beat) if isinstance(beats, Automation) else beats * beat
    out = delay(out, sample_rate, seconds, settings.delay_feedback, settings.delay_mix,
                offset=offset)
    out = stereo(out, sample_rate, get("stereo_width", 1.0), get("stereo_pan", 0.0), bpm,
                 get("stereo_pan_beats", 2.0))
    out = reverb(out, sample_rate, settings.reverb_mix, settings.reverb_size, room=room,
                 offset=offset)
    filter_mix = getattr(settings, "filter_mix", 0.0)
    if peak(filter_mix) > 0.0:  # last: the filter acts on the echoes and the room too
        out = dj_filter(out, sample_rate, settings.filter_type, settings.filter_cutoff,
                        settings.filter_resonance, filter_mix, offset=offset)
    return out


def is_animated(settings):
    """True when any parameter of an effect chain changes in time."""
    if settings is None:
        return False
    values = settings if isinstance(settings, tuple) else vars(settings).values()
    return any(isinstance(v, Automation) for v in values)


# --- Master bus: the "finished sound" -----------------------------------------------
#
# The same chain as the web app (masterChain): a hall send, a gentle "glue"
# compressor, a soft saturator and a brickwall limiter, plus a low cut that
# removes rumble and DC. Whatever is drawn, the mix stays full, round and never
# clips. Gains are computed on short blocks and smoothed with attack/release, so
# only the block loop runs in Python.

MASTER_BLOCK = 64  # samples per gain step of the dynamics
MASTER_MAKEUP = 1.25  # gain after the glue compressor (the limiter catches the peaks)


def _db(x):
    return 20.0 * np.log10(np.maximum(x, 1e-9))


def _smooth(target, rate, attack, release):
    """Attack/release smoothing of a per-block gain (lower gain = attack)."""
    a = np.exp(-MASTER_BLOCK / (max(attack, 1e-5) * rate))
    r = np.exp(-MASTER_BLOCK / (max(release, 1e-5) * rate))
    out = np.empty_like(target)
    g = 1.0
    for i, t in enumerate(target.tolist()):
        coef = a if t < g else r
        g = t + coef * (g - t)
        out[i] = g
    return out


def _block_gain_to_samples(gain, n):
    """Linear interpolation of a per-block gain between the block centres (as
    ``np.interp`` would, without searching: the centres are evenly spaced)."""
    gain = np.asarray(gain, dtype=np.float64)
    count = len(gain)
    half = MASTER_BLOCK // 2
    if count < 2 or MASTER_BLOCK % 2:
        centers = (np.arange(count) + 0.5) * MASTER_BLOCK
        return np.interp(np.arange(n), centers, gain)
    out = np.empty(n)
    head = min(half, n)
    out[:head] = gain[0]
    steps = np.arange(MASTER_BLOCK, dtype=np.float64)
    slope = (gain[1:] - gain[:-1]) / float(MASTER_BLOCK)
    ramp = (slope[:, None] * steps[None, :] + gain[:-1, None]).ravel()
    body = min(len(ramp), max(n - half, 0))
    out[half:half + body] = ramp[:body]
    out[half + body:] = gain[-1]
    return out


def _blocks(buffer, stat):
    """``stat`` of every block of MASTER_BLOCK samples (the last one padded with
    silence). The whole blocks are read in place: no padded copy of the buffer."""
    buffer = np.asarray(buffer, dtype=np.float64)
    n = len(buffer)
    whole = n // MASTER_BLOCK
    parts = []
    if whole:
        parts.append(stat(np.ascontiguousarray(buffer[:whole * MASTER_BLOCK]).reshape(
            whole, MASTER_BLOCK, 2)))
    if n > whole * MASTER_BLOCK:
        tail = np.zeros((1, MASTER_BLOCK, 2), dtype=np.float64)
        tail[0, :n - whole * MASTER_BLOCK] = buffer[whole * MASTER_BLOCK:]
        parts.append(stat(tail))
    return parts[0] if len(parts) == 1 else np.concatenate(parts)


def _block_peaks(frames):
    """Loudest sample of each block (max of |x| without an |x| copy)."""
    return np.maximum(frames.max(axis=(1, 2)), -frames.min(axis=(1, 2)))


def compress_gain(buffer, rate, threshold_db=-16.0, ratio=2.5, knee_db=8.0, attack=0.012,
                  release=0.25):
    """Per-sample gain of a soft-knee RMS compressor (both channels linked)."""
    if len(buffer) == 0:
        return np.ones(0)
    level = _db(_blocks(buffer, lambda f: np.sqrt(np.mean(f ** 2, axis=(1, 2)) * 2.0)))
    over = level - threshold_db
    slope = 1.0 - 1.0 / ratio
    reduction = np.where(over <= -knee_db / 2, 0.0,
                         np.where(over >= knee_db / 2, slope * over,
                                  slope * (over + knee_db / 2) ** 2 / (2 * knee_db)))
    gain = _smooth(10.0 ** (-reduction / 20.0), rate, attack, release)
    return _block_gain_to_samples(gain, len(buffer))


SOFT_CLIP_KNEE = 0.6


def soft_clip(buffer, knee=SOFT_CLIP_KNEE):
    """Linear below ``knee``, then a tanh shoulder that never reaches 1 (web: softClip)."""
    buffer = np.asarray(buffer)
    out = buffer.copy() if buffer.dtype.kind == "f" else buffer.astype(np.float64)
    over = np.abs(out) >= knee
    if over.any():  # the shoulder only where it is reached (tanh is slow)
        loud = out[over]
        a = np.abs(loud)
        out[over] = np.sign(loud) * (knee + (1.0 - knee) * np.tanh((a - knee) / (1.0 - knee)))
    return out


def _soft_clip_inplace(buffer, over, knee=SOFT_CLIP_KNEE):
    """:func:`soft_clip` written into ``buffer`` itself (a float array); ``over``: where
    ``|buffer| >= knee``."""
    if over.any():
        loud = buffer[over]
        a = np.abs(loud)
        buffer[over] = np.sign(loud) * (knee + (1.0 - knee) * np.tanh((a - knee) / (1.0 - knee)))
    return buffer


LIMIT_CEILING_DB = -1.0


def limit(buffer, rate, ceiling_db=LIMIT_CEILING_DB, lookahead=0.004, release=0.08):
    """Brickwall limiter with lookahead: peaks above the ceiling are turned down
    smoothly before they arrive."""
    if len(buffer) == 0:
        return buffer
    ceiling = 10.0 ** (ceiling_db / 20.0)
    out = buffer * limit_gain(buffer, rate, ceiling_db, lookahead, release)[:, None]
    return np.clip(out, -ceiling, ceiling)


def limit_gain(buffer, rate, ceiling_db=LIMIT_CEILING_DB, lookahead=0.004, release=0.08):
    """Per-sample gain of :func:`limit` (before its final clip)."""
    if len(buffer) == 0:
        return np.ones(0)
    ceiling = 10.0 ** (ceiling_db / 20.0)
    peak = _blocks(buffer, _block_peaks)
    need = np.minimum(1.0, ceiling / np.maximum(peak, 1e-9))
    ahead = max(1, int(np.ceil(lookahead * rate / MASTER_BLOCK)))
    for k in range(1, ahead + 1):  # start turning down a few blocks early
        need[:-k] = np.minimum(need[:-k], need[k:])
    need = np.minimum(need, np.concatenate((need[1:], need[-1:])))
    gain = _smooth(need, rate, 1e-5, release)
    gain = np.minimum(gain, np.concatenate((gain[1:], gain[-1:])))  # interpolation safety
    return _block_gain_to_samples(gain, len(buffer))


def _lowpass_kernel(rate, cutoff):
    """Sampled impulse response of the zero-phase low pass 1 / (1 + (f/cutoff)^4).

    Its inverse Fourier transform is known in closed form; it decays as
    exp(-b|t|), so it is cut where it is below 1e-13 of its peak."""
    a = 2.0 * np.pi * cutoff
    b = a / np.sqrt(2.0)
    half = int(np.ceil(30.0 / b * rate))
    t = np.arange(-half, half + 1) / rate
    kernel = (a / (2.0 * np.sqrt(2.0)) * np.exp(-b * np.abs(t))
              * (np.cos(b * t) + np.sin(b * np.abs(t)))) / rate
    return kernel, half


def _fast_fft_length(n):
    """True when ``n`` has only small prime factors (a fast FFT length)."""
    for factor in (2, 3, 5, 7, 11):
        while n % factor == 0:
            n //= factor
    return n == 1


def low_cut(buffer, rate, cutoff=30.0):
    """Removes rumble and DC offset (circular: a loop stays seamless).

    The filter is 1 - 1 / (1 + (f/cutoff)^4). A single FFT as long as the loop
    is very slow when that length has large prime factors (most loop lengths
    in samples): those loops subtract the low pass, computed as a circular
    convolution with its short kernel, in power-of-two blocks instead."""
    n = len(buffer)
    if n < 4:
        return buffer
    kernel, half = _lowpass_kernel(rate, cutoff)
    if n < 2 * len(kernel) or _fast_fft_length(n):  # the exact FFT is fast
        # Channels first: the FFTs run over contiguous rows.
        spectrum = np.fft.rfft(np.ascontiguousarray(np.asarray(buffer).T), axis=-1)
        f = np.maximum(np.fft.rfftfreq(n, 1.0 / rate), 1e-3)
        spectrum *= (f / cutoff) ** 4 / (1.0 + (f / cutoff) ** 4)
        return np.fft.irfft(spectrum, n=n, axis=-1).T
    x = np.asarray(buffer, dtype=np.float64)
    wrapped = np.concatenate((x[-half:], x, x[:half]))  # the loop continues on both sides
    low = _fft_convolve(wrapped, kernel, key=("low_cut", rate, cutoff))
    return x - low[2 * half:2 * half + n]


def _fold(buffer, length):
    out = np.array(buffer[:length], dtype=np.float64)
    for begin in range(length, len(buffer), length):
        chunk = buffer[begin:begin + length]
        out[:len(chunk)] += chunk
    return out


def master(buffer, rate, ambience=0.25, loop=True, wrap=2.0, room="HALL"):
    """The finished sound of a whole mix: room, glue, saturation, limiter.

    With ``loop`` the buffer is one loop: reverb tails fold back onto the start
    and the dynamics see the end of the loop before its start, so the joint
    stays seamless.
    """
    if len(buffer) == 0:
        return buffer
    linear = master_linear(buffer, rate, ambience, loop, room)
    return master_dynamics([linear], rate, loop, wrap)[0]


MASTER_ROOM_SIZE = 0.55
_MASTER_SPECTRA = {}  # (n, rate, ambience, room) -> response of the whole linear part
_MASTER_SPECTRA_MAX = 4


def _master_spectrum(n, rate, ambience, room):
    """Frequency response, over one loop of ``n`` samples, of the room folded onto
    the loop followed by the low cut: (channels, n // 2 + 1), or None when the
    room's response is longer than the loop (it would fold more than once)."""
    key = (n, int(rate), round(float(ambience), 9), room)
    found = _MASTER_SPECTRA.get(key)
    if found is not None:
        _MASTER_SPECTRA[key] = _MASTER_SPECTRA.pop(key)  # most recently used
        return found
    f = np.maximum(np.fft.rfftfreq(n, 1.0 / rate), 1e-3)
    response = ((f / 30.0) ** 4 / (1.0 + (f / 30.0) ** 4))[None, :]
    if ambience > 0:
        recorded = room_ir(room, rate)
        ir, _key = recorded if recorded is not None else reverb_ir(rate, MASTER_ROOM_SIZE)
        ir = np.asarray(ir, dtype=np.float64)
        ir = ir[:, None] if ir.ndim == 1 else ir
        predelay = 0 if recorded is not None else int(0.015 * rate)
        if predelay + len(ir) > n:
            return None
        kernel = np.zeros((ir.shape[1], n))
        kernel[:, predelay:predelay + len(ir)] = ir.T
        wet = 0.35 * float(np.clip(ambience, 0.0, 1.0))
        response = response * (1.0 + wet * np.fft.rfft(kernel, axis=-1))
    found = np.ascontiguousarray(response)
    found.flags.writeable = False
    _MASTER_SPECTRA[key] = found
    while len(_MASTER_SPECTRA) > _MASTER_SPECTRA_MAX:
        del _MASTER_SPECTRA[next(iter(_MASTER_SPECTRA))]
    return found


def master_linear(buffer, rate, ambience=0.25, loop=True, room="HALL"):
    """The linear part of the master bus: the shared room and the low cut.

    Being linear, it can be applied to each layer on its own: the layers then
    add up to the same mix. Without ``loop`` the result is longer (room tail)."""
    out = np.asarray(buffer, dtype=np.float64)
    n = len(out)
    if n == 0:
        return out
    if loop and n >= 4 and _fast_fft_length(n):
        # One loop of a fast FFT length: the room folded onto the loop and the low
        # cut are both circular, so they are one product in the frequency domain
        # (the same filters as below, two FFTs instead of four).
        response = _master_spectrum(n, rate, ambience, room)
        if response is not None:
            spectrum = np.fft.rfft(np.ascontiguousarray(out.T), axis=-1)
            spectrum *= response
            return np.fft.irfft(spectrum, n=n, axis=-1).T
    if ambience > 0:
        dry = out
        wet = reverb(out.astype(np.float32), rate, 1.0, MASTER_ROOM_SIZE, room=room).astype(np.float64)
        wet[:n] -= dry  # reverb() returns dry + wet
        wet *= 0.35 * float(np.clip(ambience, 0.0, 1.0))
        if loop:
            out = dry + _fold(wet, n)
        else:
            out = np.concatenate((dry, np.zeros((len(wet) - n, 2)))) + wet
    return low_cut(out, rate)


def master_dynamics(stems, rate, loop=True, wrap=2.0, want_stems=False):
    """Glue compressor, soft saturation and limiter of the sum of ``stems``
    (arrays of the same length, after :func:`master_linear`).

    Returns ``(mix, stems)``. The dynamics are computed once on the sum, then
    the same gain is applied to every stem, like a master bus: the processed
    stems still add up to the mix (they are None unless ``want_stems``)."""
    total = np.zeros((max((len(s) for s in stems), default=0), 2), dtype=np.float64)
    for stem in stems:
        total[:len(stem)] += stem
    n = len(total)
    if n == 0:
        return total.astype(np.float32), ([] if want_stems else None)
    pre = min(int(wrap * rate), n) if loop else 0
    x = np.concatenate((total[-pre:], total)) if pre else total
    glue = compress_gain(x, rate)[:, None] * MASTER_MAKEUP
    # In place (x and total are ours): the same numbers, fewer passes over the song.
    # What the stems need of the steps before (the samples above the knee) is kept.
    driven = np.multiply(x, glue, out=x)
    over = np.abs(driven) >= SOFT_CLIP_KNEE
    if want_stems:
        rows, cols = np.nonzero(over[pre:])
        before = driven[pre:][rows, cols]
    saturated = _soft_clip_inplace(driven, over)
    final = limit_gain(saturated, rate)[:, None]
    ceiling = 10.0 ** (LIMIT_CEILING_DB / 20.0)
    # Only the loop itself from here (the wrap was there for the dynamics).
    saturated, glue, final = saturated[pre:], glue[pre:], final[pre:]
    if want_stems:
        after = saturated[rows, cols]
    mix = np.multiply(saturated, final, out=saturated)
    np.clip(mix, -ceiling, ceiling, out=mix)
    # gain = glue * (saturated / driven) * final; the ratio is exactly 1 below the knee,
    # where soft_clip is the identity, so it is computed only above it.
    outs = None
    if want_stems:
        gain = glue * final  # one gain per sample, both channels...
        if len(rows):  # ...but each channel above the knee has its own
            gain = np.repeat(gain, 2, axis=1)
            gain[rows, cols] = glue[rows, 0] * (after / before) * final[rows, 0]
        outs = []
        for stem in stems:
            if len(stem) < n:
                stem = np.concatenate((np.asarray(stem, dtype=np.float64),
                                       np.zeros((n - len(stem), 2))))
            out = np.empty((n, 2), dtype=np.float32)  # computed in float64, stored once
            np.multiply(stem, gain, out=out, dtype=np.float64, casting="same_kind")
            outs.append(out)
    return mix.astype(np.float32), outs
