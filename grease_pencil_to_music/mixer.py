# SPDX-License-Identifier: GPL-3.0-or-later
"""Render layers of strokes into one stereo loop, with per-stroke caching.

Pure Python + NumPy: no ``bpy`` import.
"""

import concurrent.futures
import hashlib
from collections import OrderedDict
from dataclasses import astuple, dataclass, field, replace

import numpy as np

from . import desk_sounds, effects, interpret, layer_mods, music, synth, voice


@dataclass
class LayerFx:
    """Effects of a layer or of an instrument. Every field is a number or an
    :class:`effects.Automation` (the parameter changes in time: keyframes and F-Curve
    modifiers in the Graph Editor); ``repr`` and ``astuple`` keep the curve's digest."""

    delay_mix: float = 0.0
    delay_beats: float = 0.75
    delay_feedback: float = 0.35
    reverb_mix: float = 0.0
    reverb_size: float = 0.5
    lofi: float = 0.0
    # Performance effects (effects.apply_performance): amounts may be effects.Curve.
    varispeed: float = 0.0  # semitones
    vinyl_amount: float = 0.0
    vinyl_beats: float = 1.0
    vinyl_every: float = 4.0
    vinyl_mode: str = "CYCLE"  # effects.VINYL_MODES
    repeat_mix: float = 0.0
    repeat_beats: float = 0.25
    repeat_every: float = 4.0
    gate_depth: float = 0.0
    gate_beats: float = 0.25
    gate_shape: str = "SQUARE"
    # Colour effects (color_fx.py); an amount at zero is off.
    distortion: float = 0.0
    distortion_kind: str = "TAPE"
    distortion_tone: float = 0.6
    mod_kind: str = "CHORUS"
    mod_mix: float = 0.0
    mod_rate: float = 0.6
    mod_depth: float = 0.6
    mod_feedback: float = 0.4
    vocal_kind: str = "A"
    vocal_mix: float = 0.0
    vocal_rate: float = 1.0
    vocal_shift: float = 0.0
    pitch_shift: float = 0.0
    pitch_mix: float = 1.0
    filter_type: str = "LOWPASS"  # effects.FILTER_TYPES
    filter_cutoff: float = 1.0  # 0..1 (effects.filter_hz)
    filter_resonance: float = 0.0  # 0..1 (effects.filter_q)
    filter_mix: float = 0.0  # 0 = no filter
    # Clouds and frozen sounds (grain_fx.py); a mix at zero is off.
    freeze_mix: float = 0.0
    freeze_beats: float = 4.0
    freeze_smear: float = 0.3
    grain_mix: float = 0.0
    grain_beats: float = 0.5
    grain_size: float = 0.08
    grain_pitch: float = 0.0
    grain_spray: float = 0.3
    grain_feedback: float = 0.3
    # Dinamica e Stereo (effects.eq / compressor / stereo): gains at 0 dB, a mix at zero and a
    # width of 1 with no autopan are off.
    eq_low: float = 0.0
    eq_mid: float = 0.0
    eq_high: float = 0.0
    eq_mid_hz: float = 1000.0
    comp_threshold: float = -18.0
    comp_ratio: float = 4.0
    comp_attack: float = 10.0
    comp_release: float = 150.0
    comp_mix: float = 0.0
    stereo_width: float = 1.0
    stereo_pan: float = 0.0
    stereo_pan_beats: float = 2.0


@dataclass
class MasterFx:
    """The master bus of a composition (effects.master)."""

    enabled: bool = True  # room, glue compressor, saturation and limiter
    ambience: float = 0.25  # how much of the shared hall is heard
    room: str = "HALL"  # effects.ROOMS: the response of every reverb of the composition


def _finish(master, sample_rate, settings, loop):
    """Master bus, or (without it) just a peak guard."""
    return finish_stems([master], sample_rate, settings, loop)[0]


def finish_stems(stems, sample_rate, settings, loop, want_stems=False, keys=None):
    """``(mix, processed stems)`` of a list of layer buffers.

    The master bus (or the peak guard) is computed on their sum and the same
    processing reaches every stem, so the processed stems add up to the mix.
    ``keys`` (one per stem, or None) cache the linear part of each stem: a key, or
    ``(key, scale)`` when the stem is a sound that only its volume ``scale`` tells
    apart (the linear part of the same sound at another volume is reused, scaled)."""
    length = max((len(stem) for stem in stems), default=0)
    stems = [_pad(stem, length) for stem in stems]
    if settings is not None and settings.enabled:
        if not want_stems:
            total = _total(stems, length)
            linear = effects.master_linear(total, sample_rate, settings.ambience, loop,
                                           settings.room)
            return effects.master_dynamics([linear], sample_rate, loop)[0], None
        linears = []
        for index, stem in enumerate(stems):
            entry = None if keys is None else keys[index]
            base, scale = entry if isinstance(entry, tuple) else (entry, None)
            key = None if base is None else (
                base, length, settings.ambience, settings.room, loop, sample_rate)
            cached = _linear_cache.get(key) if key is not None else None
            linear = None
            if cached is not None:
                linear, cached_scale = cached
                if scale is not None and scale != cached_scale:
                    # Linear: the same sound louder or softer has its room louder
                    # or softer (volume, opacity, master volume: no room again).
                    linear = (linear * (scale / cached_scale) if cached_scale
                              else None)
            if linear is None:
                # Kept in float32 like every other buffer: in float64 a layer of 30 s took
                # 20 MB and the cache held 12 layers, fewer than one large composition.
                linear = effects.master_linear(stem, sample_rate, settings.ambience, loop,
                                               settings.room).astype(np.float32)
                if key is not None and (cached is None or scale):
                    _linear_cache.put(key, (linear, scale))
            linears.append(linear)
        return effects.master_dynamics(linears, sample_rate, loop, want_stems=True)
    total = _total(stems, length)
    peak = float(np.max(np.abs(total))) if len(total) else 0.0
    scale = 0.98 / peak if peak > 0.98 else 1.0
    outs = [(stem * scale).astype(np.float32) for stem in stems] if want_stems else None
    return (total * scale).astype(np.float32), outs


def _pad(buffer, length):
    if len(buffer) >= length:
        return buffer
    return np.concatenate((buffer, np.zeros((length - len(buffer), 2), dtype=buffer.dtype)))


def _total(stems, length):
    total = np.zeros((length, 2), dtype=np.float32)
    for stem in stems:
        total[:len(stem)] += stem
    return total


def _master_key(settings):
    return None if settings is None else astuple(settings)


@dataclass(repr=False)
class Envelope:
    """Volume and pan of a layer that change in time (keyframes, F-Curve modifiers
    such as Noise or a Generator wave on the layer's volume or pan), sampled ``rate``
    times per second from the start of the sound. ``volume`` multiplies the sound,
    ``pan`` (-1 left .. 1 right) is added to the static pan; either may be None.
    Its ``repr`` is a digest, so render keys and signatures change with it."""

    rate: float
    volume: object = None  # np.ndarray or None
    pan: object = None
    digest: str = ""

    def __post_init__(self):
        if not self.digest:
            h = hashlib.blake2b(digest_size=12)
            h.update(repr(round(float(self.rate), 6)).encode())
            for values in (self.volume, self.pan):
                if values is None:
                    h.update(b"-")
                else:
                    h.update(np.ascontiguousarray(values, dtype=np.float32).tobytes())
            self.digest = h.hexdigest()

    def __repr__(self):
        return f"Envelope({self.digest})"

    def __bool__(self):
        return self.volume is not None or self.pan is not None


def apply_envelope(audio, sample_rate, envelope, offset=0.0):
    """``audio`` (n, 2) with the volume and pan of ``envelope``; ``offset``: seconds of
    the envelope at the first sample. Past its ends the envelope keeps its last value."""
    if not envelope or not len(audio):
        return audio
    rate = float(envelope.rate)
    position = (offset + np.arange(len(audio), dtype=np.float64) / sample_rate) * rate
    out = np.asarray(audio, dtype=np.float32)
    if envelope.volume is not None and len(envelope.volume):
        values = np.asarray(envelope.volume, dtype=np.float64)
        gain = np.interp(position, np.arange(len(values)), values).astype(np.float32)
        out = out * gain[:, None]
    if envelope.pan is not None and len(envelope.pan) and out.ndim == 2 and out.shape[1] == 2:
        values = np.clip(np.asarray(envelope.pan, dtype=np.float64), -1.0, 1.0)
        pan = np.interp(position, np.arange(len(values)), values)
        out = out * np.stack((np.minimum(1.0, 1.0 - pan),
                              np.minimum(1.0, 1.0 + pan)), axis=1).astype(np.float32)
    return out


@dataclass
class LayerInput:
    name: str
    strokes: list  # list of interpret.StrokeData
    mode: str = "QUANTIZED"
    fill_mode: str = "TONAL"
    glide: float = 0.12
    gain: float = 1.0
    fx: LayerFx = field(default_factory=LayerFx)
    canon_voices: int = 1  # the layer repeated by later voices (a round)
    canon_delay: float = 2.0  # seconds between two entries
    canon_transpose: int = 0  # semitones from one voice to the next
    legato_gap: float = 1.0  # beats: in the legato modes closer strokes become one voice
    legato_strength: float = 1.0  # 1 = no new attack between legato notes, 0 = every note
    harmony: str = "OFF"  # music.HARMONIES: voices added in the scale
    note_repeat: tuple = None  # (beats, fade): a held note plucked again ("Ripeti nota"), None = off
    mods: layer_mods.Stack = field(default_factory=layer_mods.Stack)  # modifiers that are on
    rows: int = 36  # semitones on the board (the centre of Simmetria in pitch)
    envelope: Envelope = None  # volume / pan animated in time (applied to the layer's sound)
    voice: "voice.VoiceSettings" = None  # how its Voce strokes sing (None: the defaults)
    desk_fx: tuple = ()  # LayerFx of the effect nodes on its wire (Scrivania), after its own
    desk_mods: tuple = ()  # layer_mods.Stack of the Modificatore nodes on its wire, in order
    source: object = None  # a sound of its own instead of strokes (desk_sounds)
    pan: float = 0.0  # of a source: the layers have theirs on their clip
    note_fx: tuple = ()  # Note nodes on its wire (Scrivania): dicts {id, kind, set}, in order


def mods_board(spec, rows):
    """The :class:`layer_mods.Board` of a :class:`interpret.BoardSpec`."""
    return layer_mods.Board(low_note=spec.low_note, row_height=spec.row_height,
                            seconds_width=spec.seconds_width, length=spec.length,
                            bpm=spec.bpm, rows=rows, scale=spec.scale, root=spec.root)


def with_modifiers(layer, spec):
    """The layer with its strokes passed through its modifiers."""
    for stack in (layer.mods, *layer.desk_mods):
        if stack:
            layer = replace(layer, strokes=layer_mods.apply(layer.strokes, stack,
                                                            mods_board(spec, layer.rows)))
    return layer


@dataclass
class RenderResult:
    audio: np.ndarray  # (n, 2) float32
    sample_rate: int
    notes: list  # interpret.MidiNote, all layers
    key: str  # changes whenever the audio would change
    voice_count: int = 0
    curves: list = field(default_factory=list)  # (start, pitch curve, instrument, layer) glides
    duration: float = 0.0  # seconds of music (without tails); 0 = one loop
    sections: tuple = ()  # start seconds of the keyframe sections (empty = one loop)
    errors: int = 0  # strokes / voices skipped because they could not be rendered
    stems: list = field(default_factory=list)  # [(layer name, audio)] when asked: they add up to audio
    layers: list = field(default_factory=list)  # [LayerSound] before the master bus
    lyrics: list = field(default_factory=list)  # (start, end, text, layer): the words sung


@dataclass
class LayerSound:
    """One layer rendered before the master bus (layer and master volume included)."""

    name: str
    audio: np.ndarray  # (n, 2) float32: one loop with folded tails, or the whole piece
    key: str  # changes whenever this audio would change
    notes: list = field(default_factory=list)
    curves: list = field(default_factory=list)
    voices: int = 0
    errors: int = 0
    base_key: str = ""  # like key, without the volume: the same sound at any volume
    scale: float = 1.0  # the volume of this sound (layer and master volume)
    lyrics: list = field(default_factory=list)  # (start, end, text, layer) of its Voce


def _nbytes(value):
    """Rough memory held by a cached value (the audio buffers inside it)."""
    if isinstance(value, np.ndarray):
        return value.nbytes
    if isinstance(value, (list, tuple)):
        return sum(_nbytes(v) for v in value)
    return 0


class _LRU:
    """Least recently used cache, limited in entries and in bytes of audio."""

    def __init__(self, size, max_bytes=None):
        self.size = size
        self.max_bytes = max_bytes
        self.bytes = 0
        self.data = OrderedDict()

    def get(self, key):
        if key in self.data:
            self.data.move_to_end(key)
            return self.data[key][0]
        return None

    def put(self, key, value):
        if key in self.data:
            self.bytes -= self.data.pop(key)[1]
        weight = _nbytes(value)
        self.data[key] = (value, weight)
        self.bytes += weight
        while len(self.data) > 1 and (len(self.data) > self.size or (
                self.max_bytes is not None and self.bytes > self.max_bytes)):
            self.bytes -= self.data.popitem(last=False)[1][1]

    def clear(self):
        self.data.clear()
        self.bytes = 0


MB = 1024 * 1024
# The limits in entries are for many small values; the limits in bytes are the ones that
# count. Entries alone (2048 strokes, 64 layers) were reached by two compositions of 1500
# strokes and 16 layers: each render pushed the other composition out, and every change
# rendered all its strokes again although the memory was far from full.
_interp_cache = _LRU(32768)
_stroke_cache = _LRU(16384, 512 * MB)
_layer_cache = _LRU(512, 384 * MB)
_linear_cache = _LRU(512, 384 * MB)  # layers through the room of the master bus
_mix_cache = _LRU(4, 128 * MB)  # finished mixes (and stems) of the last renders
_voice_cache = _LRU(1024, 256 * MB)  # sung phrases of the Voce strokes (Chimera), mono


def clear_cache():
    _interp_cache.clear()
    _stroke_cache.clear()
    _layer_cache.clear()
    _linear_cache.clear()
    _mix_cache.clear()
    _voice_cache.clear()


class _Errors:
    """Counts what could not be rendered; the first error of a render is printed
    (``quiet``: kept for :meth:`merge` instead)."""

    def __init__(self, quiet=False):
        self.count = 0
        self.quiet = quiet
        self.first = None

    def add(self, error, what):
        if not self.count:
            self.first = (error, what)
            if not self.quiet:
                print(f"[Doodle Music] {what} skipped: {error!r}")
        self.count += 1

    def merge(self, other):
        """Count the errors of ``other`` (a quiet one) here."""
        if other.count and not self.count:
            self.add(*other.first)
            self.count += other.count - 1
        else:
            self.count += other.count


def _render_voices(voices, sample_rate, mapping, errors, bpm=120.0, repeat=None):
    """Render each voice on its own: one broken voice does not silence the rest.
    ``repeat``: the layer's (beats, fade) "Ripeti nota", or None."""
    out = []
    pulse = synth.repeat_pulse(bpm, repeat[0]) if repeat else None
    fade = float(repeat[1]) if repeat else 0.0
    for voice in voices:
        try:
            out.append(synth.render_voice(voice, sample_rate, mapping.vibrato_rate,
                                          mapping.on_time, pulse, fade))
        except Exception as error:  # noqa: BLE001 - keep the other voices
            errors.add(error, "voice")
    return out


def _curves_of(voices):
    return [(v.start, v.pitch[::4].astype(np.float32), v.instrument) for v in voices
            if len(v.pitch) > 1 and float(np.ptp(v.pitch)) > 0.05]


def _stroke_key(stroke, context_key):
    h = hashlib.blake2b(digest_size=16)
    for arr in (stroke.x, stroke.z, stroke.radius, stroke.opacity, stroke.color, stroke.times):
        if arr is None:
            h.update(b"-")
        else:
            h.update(np.ascontiguousarray(arr, dtype=np.float32).tobytes())
    h.update(repr((stroke.softness, stroke.instrument, round(stroke.gain, 4), stroke.filled,
                   stroke.fx, stroke.cyclic, stroke.free, stroke.exact, context_key)).encode())
    return h.hexdigest()


HARMONY_GAIN = 0.55  # added voices sit under the drawn one
HARMONY_PAN = 0.3


def harmonize(interp, harmony, spec):
    """Add the voices of ``harmony`` (music.HARMONIES) to an interpretation, in the scale
    of the board. Percussion and noise bands are left alone."""
    if not music.HARMONY_STEPS.get(harmony):
        return interp
    voices, notes = list(interp.voices), list(interp.notes)
    for voice in interp.voices:
        if voice.instrument == interpret.NOISE_BAND or synth.get_instrument(
                voice.instrument).percussive:
            continue
        times = voice.start + np.arange(len(voice.pitch)) / interpret.CONTROL_RATE
        shifted = music.harmony_pitches(voice.pitch, harmony, spec.scale, spec.root,
                                        spec.changes, times)
        for k, pitch in enumerate(shifted):
            side = HARMONY_PAN if k % 2 == 0 else -HARMONY_PAN
            voices.append(replace(voice, pitch=pitch, amp=voice.amp * HARMONY_GAIN,
                                  pan=np.clip(voice.pan + side, -1.0, 1.0)))
    for note in interp.notes:
        if synth.get_instrument(note.instrument).percussive:
            continue
        for pitch in music.harmony_pitches([note.pitch], harmony, spec.scale, spec.root,
                                           spec.changes, [note.start]):
            notes.append(replace(note, pitch=int(min(max(round(float(pitch[0])), 0), 127)),
                                 velocity=max(1, int(note.velocity * 0.75))))
    return interpret.Interpretation(voices, notes)


def _interpret_stroke(stroke, spec, mapping, mode, fill_mode, radius_ref, context_key,
                      glide=0.12, transpose=0, errors=None, harmony="OFF", cache=None):
    """``(key, Interpretation)`` of a stroke, cached (in ``cache``, default the
    renderer's)."""
    cache = _interp_cache if cache is None else cache
    key = _stroke_key(stroke, (context_key, mode, fill_mode, round(glide, 4), transpose,
                               harmony))
    interp = cache.get(key)
    if interp is not None:
        return key, interp
    try:
        interp = interpret.interpret_stroke(stroke, spec, mapping, mode, radius_ref,
                                            fill_mode, glide)
    except Exception as error:  # noqa: BLE001 - a broken stroke stays silent
        (errors or _Errors()).add(error, "stroke")
        return key, interpret.Interpretation()  # not cached: retried at the next render
    if transpose:
        interp.voices = [replace(v, pitch=v.pitch + transpose) for v in interp.voices]
        interp.notes = [replace(n, pitch=min(max(n.pitch + transpose, 0), 127))
                        for n in interp.notes]
    if not stroke.filled:  # a filled shape is already a chord
        interp = harmonize(interp, harmony, spec)
    cache.put(key, interp)
    return key, interp


_preview_cache = _LRU(4096)  # Blender's thread only (a render may run meanwhile)


def preview(layers, spec, mapping, loop=True):
    """``(notes, curves)`` of a render without its sound: the strokes are only read
    (milliseconds, the synthesis takes much longer), so the Timeline can show the
    notes of what was just drawn while the sound is computed.

    The same notes and pitch curves :func:`render` gives (canon voices, harmony,
    legato joins, layer modifiers included). It has its own cache: it runs in
    Blender's thread while a render may be using the renderer's caches."""
    radius_ref = interpret.full_radius(spec.row_height)
    ctx_key = ("preview", astuple(spec), astuple(mapping))
    notes, curves = [], []
    for layer in layers:
        layer = with_modifiers(layer, spec)
        legato = layer.mode in interpret.LEGATO_MODES
        gap = layer.legato_gap * 60.0 / max(spec.bpm, 1e-6)
        hold = layer.glide if layer.mode == "LEGATO" else None
        layer_curves = []
        for k in range(max(1, layer.canon_voices)):
            transpose, shift = k * layer.canon_transpose, k * layer.canon_delay
            args = (spec, mapping, layer.mode, layer.fill_mode, radius_ref, ctx_key,
                    layer.glide, transpose, None)
            part_notes, part_curves, by_fx, items = [], [], {}, []
            for stroke in layer.strokes:
                if legato:
                    _key, interp = _interpret_stroke(stroke, *args, cache=_preview_cache)
                    harmony = "OFF" if stroke.filled else layer.harmony
                    part_notes.extend(harmonize(interpret.Interpretation([], interp.notes),
                                                harmony, spec).notes)
                else:
                    _key, interp = _interpret_stroke(stroke, *args, layer.harmony,
                                                     cache=_preview_cache)
                    part_notes.extend(interp.notes)
                items.extend((stroke.fx, v) for v in interp.voices)
            if layer.note_fx:  # the Note nodes on its wire, as the render does
                from . import note_nodes
                items, part_notes = note_nodes.chain(items, part_notes, layer.note_fx, spec)
                part_notes = [n if n.layer else replace(n, layer=layer.name)
                              for n in part_notes]
            for fx, voice in items:
                if legato:
                    by_fx.setdefault(fx, []).append(voice)
                else:
                    part_curves.extend(_curves_of([voice]))
            for voices in by_fx.values():
                for _members, voice in interpret.legato_join(voices, gap, _joinable, hold):
                    part_curves.extend(_curves_of([voice]))
            if shift:
                part_notes = _shift_notes(part_notes, shift, spec.length, loop)
                part_curves = [(start + shift, pitch, ident)
                               for start, pitch, ident in part_curves]
            notes.extend(part_notes)
            layer_curves.extend(part_curves)
        curves.extend((start, pitch, ident, layer.name)
                      for start, pitch, ident in layer_curves)
    return notes, curves


AMP_CEILING = 3.0  # interpret clips the amplitude of a voice here


def _unit_gain(stroke, args):
    """The instrument volume (``stroke.gain``) only scales the amplitude of the voices,
    and the voices are linear in it, unless the amplitude reaches the ceiling where
    interpret clips it. ``(key, interpretation)`` of the stroke at volume 1 when its
    sound times the volume is the stroke's own sound, else None.

    ``args``: the arguments of :func:`_interpret_stroke` after the stroke."""
    gain = float(stroke.gain)
    if gain == 1.0 or not gain > 0.0:
        return None
    key, interp = _interpret_stroke(replace(stroke, gain=1.0), *args)
    peak = max((float(np.max(voice.amp)) for voice in interp.voices if len(voice.amp)),
               default=0.0)
    if peak * max(gain, 1.0) >= AMP_CEILING:
        return None
    return key, interp


def _scaled(rendered, gain):
    gain = np.float32(gain)
    return [(offset, buffer * gain) for offset, buffer in rendered]


def _render_stroke(stroke, spec, mapping, mode, fill_mode, radius_ref, sample_rate,
                   context_key, glide=0.12, transpose=0, errors=None, harmony="OFF",
                   repeat=None):
    errors = errors or _Errors()
    if repeat:  # another sound for the same stroke: another key
        context_key = (context_key, "repeat", tuple(round(float(x), 4) for x in repeat))
    args = (spec, mapping, mode, fill_mode, radius_ref, context_key, glide, transpose,
            errors, harmony)
    key, interp = _interpret_stroke(stroke, *args)
    cached = _stroke_cache.get(key)
    if cached is not None:
        return key, cached
    unit = _unit_gain(stroke, args)
    if unit is not None:
        # Another instrument volume: the voices at volume 1, scaled (no synthesis
        # again while the volume slider moves). The notes keep their velocity.
        unit_key, unit_interp = unit
        rendered = _stroke_cache.get(unit_key)
        if rendered is None:
            before = errors.count
            voices = _render_voices(unit_interp.voices, sample_rate, mapping,
                                    errors, spec.bpm, repeat)
            rendered = (voices, unit_interp.notes, _curves_of(unit_interp.voices))
            if errors.count == before:
                _stroke_cache.put(unit_key, rendered)
        return key, (_scaled(rendered[0], stroke.gain), interp.notes,
                     _curves_of(interp.voices))
    before = errors.count
    rendered = _render_voices(interp.voices, sample_rate, mapping, errors, spec.bpm, repeat)
    value = (rendered, interp.notes, _curves_of(interp.voices))
    if errors.count == before:
        _stroke_cache.put(key, value)
    return key, value


def _joinable(voice):
    return not synth.get_instrument(voice.instrument).percussive


def _render_legato(layer, spec, mapping, radius_ref, sample_rate, context_key, transpose,
                   errors):
    """The strokes of a legato layer: voices of the same instrument (and effects)
    closer than ``layer.legato_gap`` beats join into one gliding voice.

    Returns ``(stroke keys, [(fx, rendered voices)], notes, curves, voice count)``."""
    gap = layer.legato_gap * 60.0 / max(spec.bpm, 1e-6)
    keys, notes, by_fx, filled = [], [], {}, set()
    args = (spec, mapping, layer.mode, layer.fill_mode, radius_ref, context_key, layer.glide,
            transpose, errors)
    # The instrument volume of a chain of effects: when every stroke of it has the same
    # one and the voices are linear in it (see _unit_gain), the voices are joined and
    # rendered at volume 1, then scaled.
    gains = {}
    for stroke in layer.strokes:
        gains.setdefault(stroke.fx, set()).add(float(stroke.gain))
    unit_fx = {fx for fx, values in gains.items()
               if len(values) == 1 and next(iter(values)) != 1.0
               and all(_unit_gain(stroke, args) is not None
                       for stroke in layer.strokes if stroke.fx == fx)}
    items = []  # ((fx, stroke key, voice index), voice): through the Note nodes, then joined
    for stroke in layer.strokes:
        # Harmony is added after the join: the added voices must not be joined
        # with the melody they accompany.
        key, interp = _interpret_stroke(stroke, *args)
        keys.append(key)
        harmony = "OFF" if stroke.filled else layer.harmony
        notes.extend(harmonize(interpret.Interpretation([], interp.notes), harmony,
                               spec).notes)
        if stroke.fx in unit_fx:
            key, interp = _unit_gain(stroke, args)
        items.extend(((stroke.fx, key, index), voice) for index, voice in enumerate(interp.voices))
        if stroke.filled:
            filled.add(key)
    fx_key = None
    if layer.note_fx:  # Note nodes on the wire: the notes change before they are joined
        from . import note_nodes
        items, notes = note_nodes.chain(items, notes, layer.note_fx, spec)
        notes = [n if n.layer else replace(n, layer=layer.name) for n in notes]
        fx_key = hashlib.blake2b(repr((layer.note_fx, spec.bpm, spec.scale, spec.root,
                                       spec.changes)).encode(), digest_size=16).hexdigest()
    for (fx, key, index), voice in items:
        tags, voices = by_fx.setdefault(fx, ([], []))
        tags.append((key, index))
        voices.append(voice)
    parts, curves, count = [], [], 0
    for fx, (tags, voices) in by_fx.items():
        scale = next(iter(gains[fx])) if fx in unit_fx else None
        rendered = []
        # Quantizzata legata stays on the scale in the pauses (it slides only into the
        # next note); Ottica legata draws a straight line through them.
        hold = layer.glide if layer.mode == "LEGATO" else None
        strength = round(float(layer.legato_strength), 4)
        for members, voice in interpret.legato_join(voices, gap, _joinable, hold):
            voice = interpret.articulate(voice, strength)
            vkey = hashlib.blake2b(repr(([tags[i] for i in members], round(gap, 6),
                                         layer.harmony, hold, strength,
                                         layer.note_repeat, fx_key,
                                         members if fx_key else None)).encode(),
                                   digest_size=16).hexdigest()
            value = _stroke_cache.get(vkey)
            if value is None:
                before = errors.count
                drawn = any(tags[i][0] not in filled for i in members)
                with_harmony = harmonize(interpret.Interpretation([voice], []),
                                         layer.harmony if drawn else "OFF", spec).voices
                value = _render_voices(with_harmony, sample_rate, mapping, errors, spec.bpm,
                                       layer.note_repeat)
                if errors.count == before:
                    _stroke_cache.put(vkey, value)
            rendered.extend(value if scale is None else _scaled(value, scale))
            curves.extend(_curves_of([voice]))
            count += len(value)
        parts.append((fx, rendered))
    return keys, parts, notes, curves, count


def _render_note_fx(layer, spec, mapping, radius_ref, sample_rate, context_key, transpose,
                    errors):
    """The strokes of a layer through the Note nodes on its wire (:mod:`note_nodes`): every
    voice of the layer together (an Arpeggiatore needs the notes that sound at once), then
    rendered per instrument effect chain.

    Returns ``(keys, [(fx, rendered voices)], notes, curves)``."""
    from . import note_nodes
    args = (spec, mapping, layer.mode, layer.fill_mode, radius_ref, context_key, layer.glide,
            transpose, errors, layer.harmony)
    keys, items, notes = [], [], []
    for stroke in layer.strokes:
        key, interp = _interpret_stroke(stroke, *args)
        keys.append(key)
        items.extend((stroke.fx, v) for v in interp.voices)
        notes.extend(interp.notes)
    items, notes = note_nodes.chain(items, notes, layer.note_fx, spec)
    notes = [n if n.layer else replace(n, layer=layer.name) for n in notes]
    nkey = hashlib.blake2b(repr((keys, layer.note_fx, layer.note_repeat, spec.bpm,
                                 spec.scale, spec.root, spec.changes)).encode(),
                           digest_size=16).hexdigest()
    keys.append(nkey)
    parts = _stroke_cache.get(nkey)
    if parts is None:
        by_fx = {}
        for tag, v in items:
            by_fx.setdefault(tag, []).append(v)
        before = errors.count
        parts = [(fx, _render_voices(voices, sample_rate, mapping, errors, spec.bpm,
                                     layer.note_repeat)) for fx, voices in by_fx.items()]
        if errors.count == before:
            _stroke_cache.put(nkey, parts)
    return keys, parts, notes, _curves_of([v for _tag, v in items])


def _shift_notes(notes, seconds, length, loop):
    """Notes of a later canon voice; in a loop they wrap around like its sound."""
    out = []
    for note in notes:
        start, end = note.start + seconds, note.end + seconds
        if loop and length > 0:
            turns = int(start // length)
            start, end = start - turns * length, end - turns * length
        out.append(replace(note, start=start, end=end))
    return out


def _sum(rendered, length, loop=False):
    """Mix rendered voices. A voice that starts before 0 (an attack anticipated at the
    start, see synth.attack_lead) has that part at the end of the loop with ``loop``,
    where it is heard before the loop starts again; without it is cut."""
    end = max([offset + len(buf) for offset, buf in rendered], default=0)
    out = np.zeros((max(end, length), 2), dtype=np.float32)
    for offset, buf in rendered:
        if buf.ndim == 1:  # mono (the Voce): the same on both channels
            buf = buf[:, None]
        start = max(offset, 0)
        clip = buf[start - offset:]
        out[start:start + len(clip)] += clip
        if offset < 0 and loop and length > 0:
            head = buf[:min(-offset, len(buf))][-length:]
            out[length - len(head):length] += head
    return out


def _add(a, b):
    if len(b) > len(a):
        a, b = b, a
    a = a.copy()
    a[:len(b)] += b
    return a


def context_key(spec, mapping, sample_rate):
    """What every stroke of a render depends on besides its own data."""
    return (astuple(spec), astuple(mapping), sample_rate)


def fx_animated(layer):
    """True when an effect of the layer, or of one of its instruments, changes in time."""
    return effects.is_animated(layer.fx) or any(
        effects.is_animated(stroke.fx) for stroke in layer.strokes)


def is_voice_stroke(stroke):
    """A stroke of the Voce instrument (filled shapes stay chords of the choir synth)."""
    return stroke.instrument == voice.IDENT and not stroke.filled


def _voice_mode(mode):
    """How a Voce stroke is read into notes: the layer's reading, without the joins."""
    return "OPTICAL" if mode in ("OPTICAL", "OPTICAL_LEGATO") else "QUANTIZED"


def _sing(notes, windows, settings, spec, sample_rate, gain):
    """The Voce strokes of one instrument sung by Chimera: ``[(offset, stereo buffer)]``,
    the offset negative where breath and consonants come before the first note."""
    if settings.mode == "SPEAK":
        plans, end = voice.plan_speech(windows, settings)
    else:
        plans, end = voice.plan_song(notes, settings, spec.bpm)
    if not plans:
        return []
    pre, audio = voice.render(plans, end, settings, sample_rate)
    if settings.mode != "SPEAK":
        curve = voice.velocity_gain(notes, sample_rate, len(audio))
        audio = audio * curve
        pre = pre * (curve[0] if len(curve) else 1.0)
    level = np.float32(gain * synth.get_instrument(voice.IDENT).gain)
    mono = np.concatenate([pre, audio]).astype(np.float32) * level
    # Mono (centred): :func:`_sum` spreads it on both channels. A stereo copy took twice
    # the memory in the cache of the sung phrases, which then held half as many: with
    # several large compositions the Voce was sung again at every change.
    return [(-len(pre), mono)]


def _prepare_voice(strokes, settings, spec, mapping, radius_ref, sample_rate, context_key,
                   mode, transpose, errors):
    """The Voce strokes of a layer read into notes, one singer per instrument (chain of
    effects): ``(stroke keys, notes, [(fx, cache key, sung notes, windows, gain)])``.
    Reads the renderer's caches: Blender's thread only (the singing can go elsewhere)."""
    keys, notes, groups = [], [], {}
    for index, stroke in enumerate(strokes):
        key, interp = _interpret_stroke(stroke, spec, mapping, _voice_mode(mode), "TONAL",
                                        radius_ref, context_key, 0.12, transpose, errors)
        keys.append(key)
        notes.extend(interp.notes)
        groups.setdefault(stroke.fx, []).append((index, key, stroke, interp))
    singers = []
    for fx, members in groups.items():
        sung = [voice.SungNote(n.start, n.end, n.pitch, n.velocity, index)
                for index, _key, _stroke, interp in members for n in interp.notes]
        windows = [(min(n.start for n in interp.notes), max(n.end for n in interp.notes),
                    interp.notes[0].pitch)
                   for _index, _key, _stroke, interp in members if interp.notes]
        gain = float(members[0][2].gain)
        vkey = hashlib.blake2b(repr(([key for _i, key, _s, _n in members], settings,
                                     round(spec.bpm, 6), sample_rate,
                                     round(gain, 4))).encode(), digest_size=16).hexdigest()
        singers.append((fx, vkey, sung, windows, gain))
    return keys, notes, singers


def _sing_singer(singer, settings, spec, sample_rate):
    """``(value, error)``: one singer sung, ``value`` = ``(rendered, lyrics)``. Touches
    no cache of the renderer: it can run on any thread."""
    _fx, _vkey, sung, windows, gain = singer
    try:
        return (_sing(sung, windows, settings, spec, sample_rate, gain),
                voice.lyric_blocks(sung, windows, settings)), None
    except Exception as error:  # noqa: BLE001 - the other strokes still play
        return ([], voice.lyric_blocks(sung, windows, settings)), error


def _start_singing(singers, settings, spec, sample_rate, pool):
    """Each singer not in the cache handed to ``pool`` (or sung now without one):
    ``[(fx, vkey, cached value or Future or (value, error))]``."""
    out = []
    for singer in singers:
        fx, vkey = singer[0], singer[1]
        value = _voice_cache.get(vkey)
        if value is not None:
            out.append((fx, vkey, value, None))
        elif pool is not None:
            out.append((fx, vkey, None, pool.submit(_sing_singer, singer, settings, spec,
                                                    sample_rate)))
        else:
            out.append((fx, vkey, None, _sing_singer(singer, settings, spec, sample_rate)))
    return out


def _finish_singing(started, errors):
    """``([(fx, rendered)], lyrics)`` of :func:`_start_singing`, waiting for the singers
    still singing; the complete ones go in the cache."""
    parts, lyrics = [], []
    for fx, vkey, value, job in started:
        if value is None:
            value, error = job.result() if hasattr(job, "result") else job
            if error is None:
                _voice_cache.put(vkey, value)
            else:
                errors.add(error, "voice")
        parts.append((fx, value[0]))
        lyrics.extend(value[1])
    return parts, lyrics


def _render_voice(strokes, settings, spec, mapping, radius_ref, sample_rate, context_key,
                  mode, transpose, errors):
    """The Voce strokes of a layer. Each instrument (chain of effects) is one singer.

    Returns ``(stroke keys, [(fx, rendered)], notes, lyrics)``: ``lyrics`` the
    ``(start, end, text)`` each singer sings (see :func:`voice.lyric_blocks`)."""
    keys, notes, singers = _prepare_voice(strokes, settings, spec, mapping, radius_ref,
                                          sample_rate, context_key, mode, transpose, errors)
    started = _start_singing(singers, settings, spec, sample_rate, None)
    parts, lyrics = _finish_singing(started, errors)
    return keys, parts, notes, lyrics


def _voice_ahead(layers, spec, mapping, radius_ref, sample_rate, context_key, pool):
    """The Voce of every layer started at once, before any other stroke is synthesized:
    Chimera sings on other threads (outside the GIL) while Blender's thread renders the
    other instruments, and the voices of different layers sing at the same time.

    ``{(layer index, copy): (keys, notes, started, errors)}`` for :func:`render_layers`."""
    ahead = {}
    for index, layer in enumerate(layers):
        strokes = [s for s in layer.strokes if is_voice_stroke(s)]
        if not strokes:
            continue
        settings = layer.voice or voice.VoiceSettings()
        for copy in range(max(1, layer.canon_voices)):
            errors = _Errors(quiet=True)
            keys, notes, singers = _prepare_voice(
                strokes, settings, spec, mapping, radius_ref, sample_rate, context_key,
                layer.mode, copy * layer.canon_transpose, errors)
            ahead[index, copy] = (keys, notes,
                                  _start_singing(singers, settings, spec, sample_rate, pool),
                                  errors)
    return ahead


def render_layers(layers, spec, mapping, sample_rate=44100, loop=True, master_volume=0.8,
                  room="HALL", time_offset=0.0):
    """Render each :class:`LayerInput` on its own: a list of :class:`LayerSound`.

    A layer never depends on the others (thickness is an absolute volume), so
    one layer can be rendered again while the others keep their sound.
    ``time_offset``: seconds of the composition's sound where this render starts (a
    keyframe section, or one repetition of it): the effects that change in time
    read their curves from there."""
    loop_n = max(1, int(round(spec.length * sample_rate)))
    radius_ref = interpret.full_radius(spec.row_height)
    ctx_key = context_key(spec, mapping, sample_rate)
    errors = _Errors()
    layers = [with_modifiers(layer, spec) for layer in layers]
    singing = voice.available() and any(is_voice_stroke(s) for layer in layers
                                        for s in layer.strokes)
    pool = (concurrent.futures.ThreadPoolExecutor(voice.WORKERS, "Doodle Music voice")
            if singing else None)
    try:
        ahead = (_voice_ahead(layers, spec, mapping, radius_ref, sample_rate, ctx_key, pool)
                 if singing else {})
        return _render_layers(layers, spec, mapping, sample_rate, loop, master_volume, room,
                              time_offset, loop_n, radius_ref, ctx_key, errors, ahead)
    finally:
        if pool is not None:
            pool.shutdown(wait=True, cancel_futures=True)


def _render_layers(layers, spec, mapping, sample_rate, loop, master_volume, room, time_offset,
                   loop_n, radius_ref, ctx_key, errors, ahead):
    sounds = []
    for layer_index, layer in enumerate(layers):
        # The Voce strokes are sung by Chimera, together (a phrase), not one by one.
        voice_strokes = ([s for s in layer.strokes if is_voice_stroke(s)]
                         if voice.available() else [])
        if voice_strokes:
            layer = replace(layer, strokes=[s for s in layer.strokes
                                            if not is_voice_stroke(s)])
        voice_settings = layer.voice or voice.VoiceSettings()
        stroke_keys = []
        stroke_results = []  # (instrument fx, rendered voices)
        notes, curves, voice_count, lyrics = [], [], 0, []
        copies = [(k * layer.canon_transpose, int(round(k * layer.canon_delay * sample_rate)))
                  for k in range(max(1, layer.canon_voices))]
        legato = layer.mode in interpret.LEGATO_MODES
        errors_before = errors.count

        def add(fx, rendered, part_notes, part_curves, shift):
            nonlocal voice_count
            if shift:
                rendered = [(offset + shift, buf) for offset, buf in rendered]
                part_notes = _shift_notes(part_notes, shift / sample_rate, spec.length, loop)
                part_curves = [(curve[0] + shift / sample_rate,) + tuple(curve[1:])
                               for curve in part_curves]
            stroke_results.append((fx, rendered))
            notes.extend(part_notes)
            curves.extend(part_curves)
            voice_count += len(rendered)

        for copy, (transpose, shift) in enumerate(copies):
            if voice_strokes:
                if (layer_index, copy) in ahead:  # started by _voice_ahead
                    keys, part_notes, started, early = ahead[layer_index, copy]
                    errors.merge(early)
                    parts, sung = _finish_singing(started, errors)
                else:
                    keys, parts, part_notes, sung = _render_voice(
                        voice_strokes, voice_settings, spec, mapping, radius_ref,
                        sample_rate, ctx_key, layer.mode, transpose, errors)
                if not shift:  # the words of the voice (a canon repeats them: not shown)
                    lyrics.extend((start, end, text, layer.name) for start, end, text in sung)
                stroke_keys.extend((key, shift) for key in keys)
                for index, (fx, rendered) in enumerate(parts):
                    add(fx, rendered, part_notes if index == 0 else [], [], shift)
            if legato:
                keys, parts, part_notes, part_curves, _count = _render_legato(
                    layer, spec, mapping, radius_ref, sample_rate, ctx_key, transpose,
                    errors)
                stroke_keys.extend((key, shift) for key in keys)
                for index, (fx, rendered) in enumerate(parts):
                    add(fx, rendered, part_notes if index == 0 else [],
                        part_curves if index == 0 else [], shift)
                if not parts:
                    add(None, [], part_notes, part_curves, shift)
                continue
            if layer.note_fx:  # Note nodes: the notes of the whole layer, then the sound
                keys, parts, part_notes, part_curves = _render_note_fx(
                    layer, spec, mapping, radius_ref, sample_rate, ctx_key, transpose, errors)
                stroke_keys.extend((key, shift) for key in keys)
                for index, (fx, rendered) in enumerate(parts):
                    add(fx, rendered, part_notes if index == 0 else [],
                        part_curves if index == 0 else [], shift)
                if not parts:
                    add(None, [], part_notes, part_curves, shift)
                continue
            for stroke in layer.strokes:
                key, (rendered, stroke_notes, stroke_curves) = _render_stroke(
                    stroke, spec, mapping, layer.mode, layer.fill_mode, radius_ref,
                    sample_rate, ctx_key, layer.glide, transpose, errors, layer.harmony,
                    layer.note_repeat)
                stroke_keys.append((key, shift))
                add(stroke.fx, rendered, stroke_notes, stroke_curves, shift)

        fx_offset = round(float(time_offset), 6) if fx_animated(layer) else None
        layer_key = hashlib.blake2b(
            repr((stroke_keys, astuple(layer.fx), tuple(astuple(f) for f in layer.desk_fx),
                  spec.bpm, sample_rate, room, fx_offset,
                  (round(layer.legato_gap, 4), round(layer.legato_strength, 4)) if legato
                  else None, layer.harmony,
                  voice_settings if voice_strokes else None,
                  (repr(layer.source), round(layer.pan, 4), loop_n) if layer.source is not None
                  else None)).encode(),
            digest_size=16).hexdigest()
        buffer = _layer_cache.get(layer_key)
        if buffer is None:
            # Strokes are summed per instrument effect chain first...
            groups = {}
            for fx, rendered in stroke_results:
                groups.setdefault(fx, []).extend(rendered)
            buffer = np.zeros((loop_n, 2), dtype=np.float32)
            for fx, rendered in groups.items():
                part = _sum(rendered, loop_n, loop)
                if fx is not None:
                    part = effects.apply_chain(part, sample_rate, LayerFx(*fx), spec.bpm, room,
                                               offset=time_offset)
                buffer = _add(buffer, part)
            if layer.source is not None:
                buffer = _add(buffer, desk_sounds.loop_of(layer.source, spec.length, spec.bpm,
                                                          sample_rate))
            # ...then the layer effects.
            buffer = effects.apply_chain(buffer, sample_rate, layer.fx, spec.bpm, room,
                                         offset=time_offset)
            for fx in layer.desk_fx:  # ...and those of the effect nodes on its wire
                buffer = effects.apply_chain(buffer, sample_rate, fx, spec.bpm, room,
                                             offset=time_offset)
            if layer.pan:
                buffer = desk_sounds.panned(buffer, layer.pan)
            if errors.count == errors_before:  # incomplete layers are rendered again
                _layer_cache.put(layer_key, buffer)

        scale = np.float32(layer.gain * master_volume)
        scaled = buffer * scale
        if layer.envelope:  # animated volume / pan: before the tails are folded
            scaled = apply_envelope(scaled, sample_rate, layer.envelope)
        if loop:
            # Fold echo/reverb/release tails back onto the start of the loop.
            audio = np.zeros((loop_n, 2), dtype=np.float32)
            for begin in range(0, len(scaled), loop_n):
                chunk = scaled[begin:begin + loop_n]
                audio[:len(chunk)] += chunk
        else:
            audio = scaled.astype(np.float32)
        envelope = repr(layer.envelope) if layer.envelope else None
        sound_key = hashlib.blake2b(
            repr((layer_key, round(layer.gain, 4), round(master_volume, 4), loop,
                  layer.name, envelope)).encode(), digest_size=16).hexdigest()
        base_key = hashlib.blake2b(repr((layer_key, loop, layer.name, envelope)).encode(),
                                   digest_size=16).hexdigest()
        curves = [(start, pitch, ident, layer.name) for start, pitch, ident, *_rest in curves]
        sounds.append(LayerSound(layer.name, audio, sound_key, notes, curves, voice_count,
                                 errors.count - errors_before, base_key, float(scale),
                                 sorted(lyrics)))
    return sounds


def mix_layers(sounds, spec, mapping, sample_rate=44100, loop=True, master_fx=None,
               stems=False):
    """Mix :class:`LayerSound` (from :func:`render_layers`) into a :class:`RenderResult`.

    With ``stems`` the result also has every layer after the master bus
    (``result.stems``): played together they are the mix."""
    loop_n = max(1, int(round(spec.length * sample_rate)))
    key = hashlib.blake2b(
        repr(([sound.key for sound in sounds], loop, context_key(spec, mapping, sample_rate),
              _master_key(master_fx))).encode(),
        digest_size=16).hexdigest()
    cached = _mix_cache.get((key, bool(stems)))
    if cached is not None:  # nothing changed (or undo): no master bus again
        mix, outs = cached
    else:
        buffers = [sound.audio for sound in sounds] or [np.zeros((loop_n, 2), np.float32)]
        buffers = [_pad(buffer, loop_n) for buffer in buffers]
        keys = ([(sound.base_key or sound.key, sound.scale if sound.base_key else None)
                 for sound in sounds] if sounds else None)
        mix, outs = finish_stems(buffers, sample_rate, master_fx, loop, stems, keys)
        mix = mix.astype(np.float32, copy=False)
        if not any(sound.errors for sound in sounds):  # incomplete mixes are rendered again
            for array in [mix] + list(outs or []):
                array.flags.writeable = False  # shared with the next renders
            _mix_cache.put((key, bool(stems)), (mix, outs))
    notes = [note for sound in sounds for note in sound.notes]
    curves = [curve for sound in sounds for curve in sound.curves]
    return RenderResult(
        mix, sample_rate, notes, key,
        sum(sound.voices for sound in sounds), curves,
        errors=sum(sound.errors for sound in sounds),
        stems=[(sound.name, out) for sound, out in zip(sounds, outs)] if stems else [],
        layers=list(sounds),
        lyrics=sorted(item for sound in sounds for item in sound.lyrics))


def render(layers, spec, mapping, sample_rate=44100, loop=True, master_volume=0.8,
           master_fx=None, stems=False, room=None, time_offset=0.0):
    """Render a list of :class:`LayerInput` into a :class:`RenderResult`.

    ``master_fx``: :class:`MasterFx` of the finished mix, or None (peak guard only).
    ``stems``: also return each layer after the master bus (``result.stems``).
    ``room``: the room of the layer reverbs (default: the master bus's, or the hall).
    ``time_offset``: see :func:`render_layers`."""
    if room is None:
        room = master_fx.room if master_fx is not None else "HALL"
    sounds = render_layers(layers, spec, mapping, sample_rate, loop, master_volume, room,
                           time_offset)
    return mix_layers(sounds, spec, mapping, sample_rate, loop, master_fx, stems)


SECTION_FADE = 0.01  # seconds of fade where a section cuts a repetition short


def sequence(parts, length, sample_rate, loop=True, master_fx=None, stems=False,
             envelopes=None):
    """Join keyframe sections into one piece.

    ``parts``: ``[(start, end, RenderResult)]`` sorted by start, each rendered
    with ``loop=False`` (one loop of ``length`` seconds plus its tails). Every
    section repeats its loop from ``start`` until ``end``; a repetition cut by
    the next section fades out quickly, a whole one keeps its tail.

    With ``stems`` the parts must have been rendered with ``stems=True``: every
    layer is joined on its own track and goes through the master bus as a stem.
    ``envelopes``: ``{layer name: Envelope}`` of the whole piece (animated volume and
    pan); the parts must then have been rendered with ``stems=True`` too.
    """
    envelopes = {name: env for name, env in (envelopes or {}).items() if env}
    by_layer = stems or bool(envelopes)
    loop_n = max(1, int(round(length * sample_rate)))
    total = max((end for _start, end, _r in parts), default=length)
    total_n = max(1, int(round(total * sample_rate)))
    tracks = {}  # layer name (None = the mix) -> audio
    notes, curves, keys, voices, errors, lyrics = [], [], [], 0, 0, []
    fade_n = max(1, int(SECTION_FADE * sample_rate))

    def place(name, offset, chunk):
        track = tracks.get(name)
        if track is None:
            track = tracks[name] = np.zeros((total_n, 2), dtype=np.float32)
        if offset + len(chunk) > len(track):
            track = tracks[name] = np.concatenate(
                (track, np.zeros((offset + len(chunk) - len(track), 2), np.float32)))
        track[offset:offset + len(chunk)] += chunk

    for start, end, result in parts:
        keys.append((round(start, 6), round(end, 6), result.key))
        voices += result.voice_count
        errors += result.errors
        begin, stop = int(round(start * sample_rate)), int(round(end * sample_rate))
        span = end - start
        repeats = max(1, int(np.ceil(span / length - 1e-9)))
        sources = result.stems if by_layer else [(None, result.audio)]
        for k in range(repeats):
            offset = begin + k * loop_n
            for name, audio in sources:
                chunk = audio
                # Cut short by the next section (a repetition that ends on it, give or
                # take the rounding of one sample, keeps its tail).
                if offset + loop_n > stop + 1:
                    chunk = chunk[:max(stop - offset, 0)].copy()
                    ramp = min(fade_n, len(chunk))
                    if ramp:
                        chunk[-ramp:] *= np.linspace(1.0, 0.0, ramp, dtype=np.float32)[:, None]
                place(name, offset, chunk)
            shift, limit = start + k * length, end
            for note in result.notes:
                if shift + note.start < limit:
                    notes.append(replace(note, start=shift + note.start,
                                         end=min(shift + note.end, limit)))
            for curve in result.curves:
                if shift + curve[0] < limit:
                    curves.append((shift + curve[0],) + tuple(curve[1:]))
            for begin_at, end_at, text, layer in result.lyrics:
                if shift + begin_at < limit:
                    lyrics.append((shift + begin_at, min(shift + end_at, limit), text, layer))
    if not tracks:
        tracks[None] = np.zeros((total_n, 2), dtype=np.float32)
    for name, envelope in envelopes.items():
        if name in tracks:
            tracks[name] = apply_envelope(tracks[name], sample_rate, envelope)
    for name, track in list(tracks.items()):
        if loop and len(track) > total_n:
            tail, track = track[total_n:], track[:total_n].copy()
            for begin in range(0, len(tail), total_n):
                chunk = tail[begin:begin + total_n]
                track[:len(chunk)] += chunk
            tracks[name] = track
    names = list(tracks)
    master, outs = finish_stems([tracks[name] for name in names], sample_rate, master_fx,
                                loop, stems)
    key = hashlib.blake2b(repr((keys, round(length, 6), loop, sample_rate,
                                _master_key(master_fx),
                                sorted((name, repr(env)) for name, env in envelopes.items())
                                )).encode(),
                          digest_size=16).hexdigest()
    notes.sort(key=lambda n: (n.start, n.pitch))
    layers = [LayerSound(name, tracks[name], f"{key}:{name}", errors=errors)
              for name in names if name is not None]
    return RenderResult(master, sample_rate, notes, key, voices, curves, duration=total,
                        sections=tuple(start for start, _end, _r in parts), errors=errors,
                        stems=[(name, out) for name, out in zip(names, outs)
                               if name is not None] if stems else [],
                        layers=layers, lyrics=sorted(lyrics))
