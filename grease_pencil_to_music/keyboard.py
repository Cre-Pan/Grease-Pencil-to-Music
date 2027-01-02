# SPDX-License-Identifier: GPL-3.0-or-later
"""Play the active instrument with the computer keyboard (or a MIDI keyboard), and record it.

Layout (like a piano on a QWERTY keyboard)::

     W E   T Y U   O P   ]
    A S D F G H J K L ; '  \\     Z / X = octave down / up, 1-7 = that octave,
                                 R = record, M = metronome, Esc = exit

as in the app: on an Italian keyboard the keys after L are ò à + ù. On the rhythm board the
numeric keypad plays the lanes too (1 is the first one, 0 the tenth, then + - * / and the
point). Recording starts after a bar of count-in (Preferences).

While recording and while the scene plays, every held key becomes a stroke on
the active layer, at the row of its note, from press to release.

A connected MIDI keyboard plays too (velocity = volume, sustain pedal held notes);
see :mod:`midi_input`.
"""

import time
from collections import OrderedDict

import bpy
import numpy as np

from . import board, engine, interpret, reader, synth
from .operators import active_composition

KEYMAP = {"A": 0, "W": 1, "S": 2, "E": 3, "D": 4, "F": 5, "T": 6, "G": 7, "Y": 8, "H": 9,
          "U": 10, "J": 11, "K": 12, "O": 13, "L": 14, "P": 15, "SEMI_COLON": 16,
          "QUOTE": 17, "RIGHT_BRACKET": 18, "BACK_SLASH": 19}
# The keys after L by what they write: Blender names them after the American layout, and on
# others the same name is another key (Italian Windows: ò is ACCENT_GRAVE, è is SEMI_COLON).
BY_CHARACTER = {"ò": "SEMI_COLON", "à": "QUOTE", "+": "RIGHT_BRACKET", "ù": "BACK_SLASH"}
AMERICAN = {"SEMI_COLON": ";:", "QUOTE": "'\"", "RIGHT_BRACKET": "]}", "BACK_SLASH": "\\|"}
OCTAVES = {name: (number + 1) * 12 for number, name in enumerate(
    ("ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN"), 1)}
# Rhythm board: one key per lane, from the top (Corsia 1 = A).
LANE_KEYS = ("A", "S", "D", "F", "G", "H", "J", "K", "L", "SEMI_COLON",
             "W", "E", "T", "Y", "U", "O")
LANE_KEY_NAMES = "A S D F G H J K L ò W E T Y U O"
# and the numeric keypad, as the pads of the app (PAD_NUM of the web app).
LANE_PAD = tuple(f"NUMPAD_{n}" for n in "1234567890") + (
    "NUMPAD_PLUS", "NUMPAD_MINUS", "NUMPAD_ASTERIX", "NUMPAD_SLASH", "NUMPAD_PERIOD")
MIDI_FIRST_LANE = 36  # a MIDI keyboard on the rhythm board: C2 plays Corsia 1, C#2 the next...
NOTE_SECONDS = 4.0  # of a note: one that is held goes round its middle from here on (held_parts)

_device = [None]
_sounds = OrderedDict()


def key_of(event):
    """The key of :data:`KEYMAP` an event is, whatever the layout; None for the others."""
    kind = event.type
    if kind.startswith("NUMPAD"):
        return None
    text = (getattr(event, "unicode", "") or "").lower()
    if text in BY_CHARACTER:
        return BY_CHARACTER[text]
    if kind in AMERICAN and text and text not in AMERICAN[kind]:
        return None  # the è of an Italian keyboard, and the like
    return kind if kind in KEYMAP else None


def device():
    if _device[0] is None:
        try:
            import aud
            _device[0] = aud.Device()
        except Exception:
            _device[0] = False  # no audio output (e.g. background mode)
    return _device[0] or None


def note_buffer(instrument, pitch, sample_rate=44100, seconds=NOTE_SECONDS):
    """Stereo float32 buffer of one note (cached)."""
    key = (instrument, int(pitch), sample_rate, seconds)
    if key in _sounds:
        _sounds.move_to_end(key)
        return _sounds[key]
    count = int(seconds * interpret.CONTROL_RATE) + 1
    voice = interpret.Voice(
        start=0.0, duration=seconds, pitch=np.full(count, float(pitch)),
        amp=np.full(count, 0.8), vibrato=np.zeros(count),
        brightness=np.full(count, interpret.DEFAULT_BRIGHTNESS), pan=np.zeros(count),
        attack=0.005, instrument=instrument)
    try:
        _offset, buffer = synth.render_voice(voice, sample_rate, on_time=False)
    except Exception as error:  # noqa: BLE001 - e.g. a recording that cannot be read
        print(f"[Doodle Music] nota non suonata: {error!r}")
        return np.zeros((1, 2), dtype=np.float32)  # not cached: tried again next time
    _sounds[key] = buffer
    while len(_sounds) > 128:
        _sounds.popitem(last=False)
    return buffer


DECAYING = {"PLUCK", "BELL", "MARIMBA", "AMB_RISER"}  # synths that end by themselves


def endless(instrument):
    """Whether an instrument sounds for as long as it is held (a bow, a breath, a synth)
    instead of dying away by itself (strings that are plucked or struck, percussions)."""
    inst = synth.get_instrument(instrument)
    if inst.percussive or instrument in DECAYING:
        return False
    recording = synth.RECORDINGS.get(inst.ident)
    if recording is not None:
        return recording.sustained
    if inst.ident in ("SAMPLE", "LIBRARY"):
        zones = synth.SAMPLES.get(instrument)
        return bool(zones) and all(zone.loop for zone in zones)
    return True


HELD_FROM, HELD_FADE = 1.5, 0.25  # seconds: where the loop of a held note starts, its crossfade


def held_parts(instrument, pitch, sample_rate=44100):
    """``(start, loop)``: the buffers of a note held for as long as one likes. The loop goes
    round with no joint: its end turns into what comes before its start, where the two waves
    agree best (as in the web app, heldLoop). Cached."""
    key = (instrument, int(pitch), sample_rate, "held")
    if key in _sounds:
        _sounds.move_to_end(key)
        return _sounds[key]
    seconds = 12.0 if instrument.startswith("AMB_") else NOTE_SECONDS  # waves and gusts are slow
    note = note_buffer(instrument, pitch, sample_rate, seconds)
    end, fade = int((seconds - 0.05) * sample_rate), int(HELD_FADE * sample_rate)
    if len(note) <= end:
        return note, None  # not played (see note_buffer)
    first = int(HELD_FROM * sample_rate)
    mono = note.mean(axis=1)
    # a few players stopped early (the low trombone): the end is where the note is still there
    blocks = mono[:end // fade * fade].reshape(-1, fade)
    loud = np.sum(blocks.astype(np.float64) ** 2, axis=1)
    last = int(np.flatnonzero(loud >= 0.06 * loud.max())[-1]) + 1
    if last < len(loud) and seconds == NOTE_SECONDS:
        end = max(last * fade - int(0.1 * sample_rate), first + 3 * fade)
    tail = mono[end - fade:end]
    around = mono[first - fade:first + int(0.03 * sample_rate)]
    power = np.cumsum(np.concatenate(([0.0], around.astype(np.float64) ** 2)))
    norm = np.sqrt((power[fade:] - power[:-fade]) * float(np.sum(tail.astype(np.float64) ** 2)))
    size = 1 << int(np.ceil(np.log2(len(around) + fade)))
    match = np.fft.irfft(np.fft.rfft(around, size) * np.conj(np.fft.rfft(tail, size)), size)
    match = match[:len(norm)] / np.maximum(norm, 1e-9)
    best = int(np.argmax(match))
    begin, alike = first + best, float(np.clip(match[best], 0.0, 1.0))
    up = (np.arange(fade) / fade)[:, None]
    down = 1.0 - up
    start = note[:end].copy()
    start[end - fade:] = ((note[end - fade:end] * down + note[begin - fade:begin] * up)
                          / np.sqrt(up ** 2 + down ** 2 + 2.0 * alike * up * down))
    _sounds[key] = (start, start[begin:end].copy())
    return _sounds[key]


def note_on(instrument, pitch, sample_rate=44100, volume=1.0, held=False):
    """Play a note; ``held``: it sounds until :func:`note_off` (the others end by themselves)."""
    out = device()
    if out is None:
        return None
    import aud
    loop = None
    if held and endless(instrument):
        note, loop = held_parts(instrument, pitch, sample_rate)
    else:
        note = note_buffer(instrument, pitch, sample_rate)
    sound = aud.Sound.buffer(note, float(sample_rate))
    if loop is not None:
        sound = sound.join(aud.Sound.buffer(loop, float(sample_rate)).loop(-1))
    if volume != 1.0:
        sound = sound.volume(float(volume))
    return out.play(sound)


def note_off(handle):
    """Short fade instead of a click."""
    if handle is None:
        return
    steps = [0.5, 0.2, 0.0]

    def fade():
        try:
            if not steps:
                handle.stop()
                return None
            handle.volume = steps.pop(0)
            return 0.012
        except Exception:
            return None
    bpy.app.timers.register(fade, first_interval=0.0)


PREVIEW_PITCH = 60  # middle C
PREVIEW_SECONDS = 0.9
_preview = {"handle": None, "ident": None, "time": -10.0}


def preview(ident, sample_rate=44100, again=False):
    """A short note of an instrument: played when the mouse rests on it in the instrument
    menus (Blender asks for its tooltip; there is no hover event for menu entries).
    ``again``: also right after the same one (a button pressed twice)."""
    if ident in ("SAMPLE", "LIBRARY") or ident not in synth.INSTRUMENT_BY_ID:
        return
    now = time.monotonic()
    if not again and ident == _preview["ident"] and now - _preview["time"] < PREVIEW_SECONDS:
        return
    note_off(_preview["handle"])
    seconds = PREVIEW_SECONDS
    if synth.get_instrument(ident).percussive:  # a hit: heard 2-3 times in a row
        out = device()
        handle = None
        if out is not None:
            import aud
            buffer, seconds = hits_buffer(ident, sample_rate)
            handle = out.play(aud.Sound.buffer(buffer, float(sample_rate)).volume(0.7))
    else:
        handle = note_on(ident, PREVIEW_PITCH, sample_rate, 0.7)
    _preview.update(handle=handle, ident=ident, time=now)
    if handle is not None:
        def stop():
            if _preview["handle"] is handle:
                note_off(handle)
                _preview["handle"] = None
            return None
        bpy.app.timers.register(stop, first_interval=seconds)


def preview_hits(length):
    """(hits, seconds between them) of a percussion's preview: short hits three times,
    long ones twice, a very long one (gong, cymbal) once."""
    if length <= 0.6:
        return 3, max(length, 0.3)
    if length <= 2.0:
        return 2, length
    return 1, min(length, 3.0)


def hits_buffer(ident, sample_rate=44100):
    """The preview of a percussion: its hit repeated (see :func:`preview_hits`).
    Returns (stereo buffer, seconds)."""
    hit = note_buffer(ident, PREVIEW_PITCH, sample_rate)
    count, every = preview_hits(synth.get_instrument(ident).length)
    step = int(every * sample_rate)
    total = step * (count - 1) + len(hit)
    out = np.zeros((total, 2), dtype=np.float32)
    for i in range(count):
        out[i * step:i * step + len(hit)] += hit
    return out, total / sample_rate


BEATS = 4  # of a bar, as everywhere


def clicks(bpm, sample_rate=44100):
    """One bar of metronome, mono: the first click higher."""
    beat = 60.0 / max(float(bpm), 1e-6)
    out = np.zeros(int(round(beat * BEATS * sample_rate)), np.float32)
    t = np.arange(int(0.05 * sample_rate)) / sample_rate
    for i in range(BEATS):
        at = int(round(i * beat * sample_rate))
        click = np.sin(2 * np.pi * (1760.0 if i == 0 else 1174.7) * t) * np.exp(-t * 90.0)
        part = out[at:at + len(t)]
        part += (0.45 if i == 0 else 0.3) * click[:len(part)]
    return out


class Metronome:
    """The clicks under the music that plays: started where the music is, and again when it
    jumps (the end of the loop, a click on the timeline)."""

    LATE = 0.09  # seconds out of step before it starts again

    def __init__(self):
        self.handle = None
        self.origin = 0.0  # the clock when the music was at 0
        self.bpm = None

    def stop(self):
        if self.handle is not None:
            try:
                self.handle.stop()
            except Exception:  # noqa: BLE001 - it ended by itself
                pass
        self.handle = self.bpm = None

    def start(self, bpm, seconds, now, loop=True):
        self.stop()
        self.bpm, self.origin = bpm, now - seconds
        out = device()
        if out is None:
            return
        import aud
        bar = clicks(bpm)
        skip = int(round(seconds * 44100)) % len(bar)
        sound = aud.Sound.buffer(np.roll(bar, -skip)[:, None], 44100.0)
        self.handle = out.play(sound.loop(-1) if loop else sound)

    def follow(self, bpm, seconds, now):
        """While the music plays, at ``seconds``."""
        if self.bpm != bpm or abs(now - self.origin - seconds) > self.LATE:
            self.start(bpm, seconds, now)


def velocity_volume(velocity):
    """MIDI velocity (1-127) to playback volume, with a gentle curve."""
    return 0.15 + 0.85 * (max(min(velocity, 127), 1) / 127.0) ** 1.5


def instrument_of(comp):
    slots = comp.material_slots
    index = comp.active_material_index
    material = slots[index].material if 0 <= index < len(slots) else None
    if material is None or board.is_board_material(material):
        return synth.DEFAULT_INSTRUMENT, 0
    return reader.material_instrument(material), index


def composition_seconds(comp, scene, frame):
    """Time inside the composition for a scene frame (its own start included)."""
    fps = scene.render.fps / scene.render.fps_base
    offset = engine.state(comp).get("offset_frames", 0)
    return (frame - scene.frame_start - offset) / fps


def record_stroke(comp, scene, pitch, t0, t1, material_index, lane=None):
    """Add a recorded note as a stroke on the active layer. Returns the stroke count.

    ``t0``/``t1`` are composition seconds; with keyframe sections the note goes
    into the drawing of the section being played, at its place inside the loop.
    ``lane``: on the rhythm board, the lane the hit goes in (``pitch`` is not read).
    """
    s = comp.gp2m
    if lane is not None:
        from . import beat
        if not 0 <= lane < beat.lane_count(s):
            return 0
        pitch = s.low_note  # the range check below; the height comes from the lane
    section, local = engine.locate(comp, max(t0, 0.0))
    span = s.length if t1 < t0 else t1 - t0  # wrapped around the end of the scene
    t0, t1 = local, min(local + span, s.length)
    if t1 - t0 < 0.02:
        t1 = min(t0 + 0.08, s.length)
    if not s.low_note <= pitch <= s.low_note + board.span(s) or t1 <= t0:
        return 0
    gp = comp.data
    layer = gp.layers.active
    if layer is None or board.is_board_layer(layer):
        layers = board.user_layers(gp)
        if not layers:
            return 0
        layer = layers[-1]
    fps = scene.render.fps / scene.render.fps_base
    frame = scene.frame_start + int(round(section * fps))
    drawing = reader.drawing_at(layer, frame)
    if drawing is None:
        drawing = layer.frames.new(frame).drawing
    from . import prefs
    count = max(2, int((t1 - t0) * 20) + 1)
    x = np.linspace(t0 * s.seconds_width, t1 * s.seconds_width, count)
    if lane is not None:
        from . import beat
        z = np.full(count, (lane + 0.5) * beat.lane_height(s))
    else:
        z = np.full(count, (pitch - s.low_note + 0.5) * s.row_height)
    radius = np.full(count, s.row_height * prefs.get_prefs().record_thickness)
    first = len(drawing.strokes)
    board.add_strokes_bulk(drawing, [(x, z, radius, material_index)], board.local_offset(s))
    if lane is None and prefs.get_prefs().record_free:  # where it was played, as in the app
        board.write_attribute(drawing.attributes, reader.FREE, "INT", "CURVE", "value", first,
                              np.ones(1, np.int32), 0)
    return 1


def _rhythm(comp):
    from . import beat
    return beat.is_beat(comp.gp2m)


def _lane_pitch(comp, from_top):
    """The key of the ``from_top``-th lane (0 = Corsia 1) as the negative number the
    player keeps instead of a pitch (-1 - lane index from the bottom); None outside."""
    from . import beat
    count = beat.lane_count(comp.gp2m)
    if not 0 <= from_top < count:
        return None
    return -1 - (count - 1 - from_top)


def _sustain_latch():
    """*Sostenuto sempre*: released keys keep ringing, as with the pedal down."""
    from . import prefs
    return bool(getattr(prefs.get_prefs(), "sustain_latch", False))


class GP2M_OT_play_keyboard(bpy.types.Operator):
    """Suona lo strumento attivo con la tastiera del PC o una tastiera MIDI (R registra)"""

    bl_idname = "gp2m.play_keyboard"
    bl_label = "Suona con la tastiera"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return active_composition(context) is not None

    def _header(self, context):
        from . import music, prefs
        style = prefs.get_prefs().note_naming
        state = "● REGISTRA" if self.recording else "R = registra"
        if getattr(self, "counting", None) is not None:
            state = f"● Si parte tra {self.counting[1]}"
        state += " · M = metronomo " + (
            "●" if getattr(prefs.get_prefs(), "metronome", False) else "spento")
        latch = getattr(prefs.get_prefs(), "sustain_latch", False)
        state += " · Tab = sostenuto " + ("●" if latch else "spento")
        midi = f" · MIDI: {self.midi.name}" if self.midi is not None else ""
        comp = bpy.data.objects.get(getattr(self, "comp_name", ""))
        if comp is not None and _rhythm(comp):
            text = (f"Corsie: {LANE_KEY_NAMES}, o il tastierino 1 2 3… = Corsia 1, 2, 3… · {state} "
                    f"· Spazio = play · Esc = esci{midi}")
        else:
            text = (f"Tastiera: da A a ù = {music.note_name(self.base, style)}… "
                    f"· 1-7 e Z/X ottava · {state} · Spazio = play · Esc = esci{midi}")
        area = self._area(context)
        if area is not None:
            area.header_text_set(text)
        elif context.workspace is not None:  # started without an editor: the status bar
            context.workspace.status_text_set(text)

    def _area(self, context):
        """The editor the operator started in, still open (None if it was closed).

        During a modal operator ``context.area`` may be another editor, or None
        when the operator was started from a collapsed one."""
        screen = context.screen
        pointer = getattr(self, "area_pointer", 0)
        if screen is None or not pointer:
            return None
        return next((a for a in screen.areas if a.as_pointer() == pointer), None)

    def _open_midi(self):
        from . import midi_input, prefs
        p = prefs.get_prefs()
        if not p.use_midi_input or midi_input.rtmidi() is None:
            return None
        try:
            return midi_input.acquire("keyboard", p.midi_port)
        except midi_input.MidiInputError as error:
            if p.midi_port.strip():  # only complain when a port was asked for
                self.report({"WARNING"}, str(error))
            return None

    def invoke(self, context, _event):
        comp = active_composition(context)
        self.comp_name = comp.name
        self.area_pointer = context.area.as_pointer() if context.area is not None else 0
        self.base = min(max((comp.gp2m.low_note // 12 + 1) * 12, 12), 108)
        self.recording = False
        self.sustain = False
        self.held = {}  # key -> (handle, pitch, start seconds)
        self.sustained = {}  # MIDI keys released while the pedal is down
        self.midi = self._open_midi()
        self.counting = None  # [when it started, beats left]: the count-in before recording
        self.metronome = Metronome()
        self.timer = context.window_manager.event_timer_add(0.01, window=context.window)
        context.window_manager.modal_handler_add(self)
        self._header(context)
        return {"RUNNING_MODAL"}

    def _finish(self, context):
        for handle, _pitch, _start in list(self.held.values()) + list(self.sustained.values()):
            note_off(handle)
        self.held.clear()
        self.sustained.clear()
        self.metronome.stop()
        if self.timer is not None:
            context.window_manager.event_timer_remove(self.timer)
            self.timer = None
        if self.midi is not None:
            from . import midi_input
            midi_input.release("keyboard")  # the controller may still be reading it
            self.midi = None
        area = self._area(context)
        if area is not None:
            area.header_text_set(None)
        if context.workspace is not None:
            context.workspace.status_text_set(None)

    def cancel(self, context):
        """Blender stops the operator (file loaded, window closed): free port and timer."""
        self._finish(context)

    def _press(self, context, comp, key, pitch, volume=1.0):
        if key in self.held:
            self._release(context, comp, key)
        if key in self.sustained:
            self._end_note(context, comp, *self.sustained.pop(key))
        scene = context.scene
        if pitch < 0:  # rhythm board: -1 - lane (see _lane_pitch)
            from . import beat
            instrument = beat.lane_drum(comp.gp2m, -1 - pitch)
            if beat.is_empty(instrument):
                return  # an empty lane: nothing to hear
            handle = note_on(instrument, beat.lane_pitch(instrument),
                             int(comp.gp2m.sample_rate), volume)
            start = composition_seconds(comp, scene, scene.frame_current)
            self.held[key] = (handle, pitch, start)
            return
        instrument, _index = instrument_of(comp)
        handle = note_on(instrument, pitch, int(comp.gp2m.sample_rate), volume, held=True)
        start = composition_seconds(comp, scene, scene.frame_current)
        self.held[key] = (handle, pitch, start)

    def _release(self, context, comp, key):
        note = self.held.pop(key, None)
        if note is None:
            return
        if (self.sustain and isinstance(key, int)) or _sustain_latch():
            self.sustained[key] = note
            while len(self.sustained) > 32:  # the oldest stop: no endless pile of voices
                self._end_note(context, comp, *self.sustained.pop(next(iter(self.sustained))))
            return
        self._end_note(context, comp, *note)

    def _release_sustained(self, context, comp, computer_only=False):
        for key in list(self.sustained):
            if computer_only and isinstance(key, int):
                continue
            self._end_note(context, comp, *self.sustained.pop(key))

    def _end_note(self, context, comp, handle, pitch, start):
        note_off(handle)
        scene = context.scene
        playing = context.screen is not None and context.screen.is_animation_playing
        if self.recording and playing:
            _instrument, index = instrument_of(comp)
            end = composition_seconds(comp, scene, scene.frame_current)
            if pitch < 0:
                record_stroke(comp, scene, 0, start, end, index, lane=-1 - pitch)
            else:
                record_stroke(comp, scene, pitch, start, end, index)

    def _record(self, context, comp, now):
        """R: recording on (after a bar of count-in when nothing plays) or off."""
        from . import prefs
        playing = context.screen is not None and context.screen.is_animation_playing
        if self.recording or self.counting is not None:
            self.recording, self.counting = False, None
            self.metronome.stop()
        elif playing or context.screen is None or not prefs.get_prefs().count_in:
            self.recording = True
            if context.screen is not None and not playing:
                bpy.ops.screen.animation_play()
        else:
            self.counting = [now, BEATS]
            self.metronome.start(comp.gp2m.bpm, 0.0, now, loop=False)
        self._header(context)

    def _tick(self, context, comp, now):
        """The count-in and the metronome, at every timer."""
        from . import prefs
        if self.counting is not None:
            left = BEATS - int((now - self.counting[0]) * comp.gp2m.bpm / 60.0)
            if left > 0:
                if left != self.counting[1]:
                    self.counting[1] = left
                    self._header(context)
                return
            self.counting, self.recording = None, True
            self.metronome.stop()
            bpy.ops.screen.animation_play()
            self._header(context)
        playing = context.screen is not None and context.screen.is_animation_playing
        p = prefs.get_prefs()
        if playing and (p.metronome or self.recording and p.count_in):
            scene = context.scene
            seconds = composition_seconds(comp, scene, scene.frame_current)
            if seconds >= 0.0:
                self.metronome.follow(comp.gp2m.bpm, seconds, now)
        elif self.metronome.bpm is not None:
            self.metronome.stop()

    def _poll_midi(self, context, comp, messages=None):
        """Play the MIDI messages waiting on the shared port (or ``messages``)."""
        from . import midi_control, midi_input
        if messages is None:
            messages = midi_input.messages("keyboard")
        events = []
        for message in messages:
            if midi_control.is_bound(message):
                continue  # a key or pad learned by the controller: it is a command
            event = midi_input.decode(message)
            if event is not None:
                events.append(event)
        for kind, note, value in events:
            if kind == "on":
                if _rhythm(comp):
                    pitch = _lane_pitch(comp, note - MIDI_FIRST_LANE)
                    if pitch is None:
                        continue
                    self._press(context, comp, note, pitch, velocity_volume(value))
                    continue
                self._press(context, comp, note, note, velocity_volume(value))
            elif kind == "off":
                self._release(context, comp, note)
            elif kind == "sustain":
                self.sustain = value >= 64
                if not self.sustain and not _sustain_latch():
                    self._release_sustained(context, comp)

    def modal(self, context, event):
        comp = bpy.data.objects.get(self.comp_name)
        if comp is None or event.type == "ESC":
            self._finish(context)
            return {"FINISHED"}
        if self.sustained and not _sustain_latch():
            # Sostenuto sempre was switched off: the pedal, if down, still holds MIDI keys
            self._release_sustained(context, comp, computer_only=self.sustain)
        if event.type == "TIMER":
            if self.midi is not None:
                self._poll_midi(context, comp)
            self._tick(context, comp, time.monotonic())
            return {"PASS_THROUGH"}
        if event.value == "RELEASE" and event.type in self.held:  # (it writes nothing now)
            self._release(context, comp, event.type)
            return {"RUNNING_MODAL"}
        if any(getattr(event, name, False) for name in ("shift", "ctrl", "alt", "oskey")):
            return {"PASS_THROUGH"}  # a shortcut, not a note: Shift+A adds a node, and so on
        key, pitch = key_of(event), None
        if _rhythm(comp):
            places = LANE_PAD if event.type in LANE_PAD else LANE_KEYS
            place = event.type if places is LANE_PAD else key
            if place in places:
                pitch = _lane_pitch(comp, places.index(place))
                key = place
        elif key is not None:
            pitch = self.base + KEYMAP[key]
        if key is not None:
            if event.value == "PRESS" and not event.is_repeat and pitch is not None:
                self._press(context, comp, event.type, pitch)
            return {"RUNNING_MODAL"}
        if event.value == "PRESS" and event.type in OCTAVES and not _rhythm(comp):
            self.base = OCTAVES[event.type]
            self._header(context)
            return {"RUNNING_MODAL"}
        if event.value == "PRESS" and event.type in ("Z", "X"):
            self.base = min(max(self.base + (12 if event.type == "X" else -12), 12), 108)
            self._header(context)
            return {"RUNNING_MODAL"}
        if event.value == "PRESS" and event.type == "R":
            if not event.is_repeat:
                self._record(context, comp, time.monotonic())
            return {"RUNNING_MODAL"}
        if event.value == "PRESS" and event.type == "M":
            from . import prefs
            p = prefs.get_prefs()
            if not event.is_repeat and hasattr(p, "metronome"):
                p.metronome = not p.metronome
            self._header(context)
            return {"RUNNING_MODAL"}
        if event.value == "PRESS" and event.type == "TAB" and not event.is_repeat:
            from . import prefs
            p = prefs.get_prefs()
            if hasattr(p, "sustain_latch"):
                p.sustain_latch = not p.sustain_latch
                if not p.sustain_latch:
                    self._release_sustained(context, comp, computer_only=self.sustain)
            self._header(context)
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}


classes = (GP2M_OT_play_keyboard,)
