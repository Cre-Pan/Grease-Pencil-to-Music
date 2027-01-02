# SPDX-License-Identifier: GPL-3.0-or-later
"""Play live with an external MIDI controller: knobs, faders, pads and buttons.

Every control of the controller can be learned (MIDI learn: press *Impara* next
to a command, then move the knob or hit the pad) and then drives the active layer
of the active composition:

* knobs and faders: the DJ filter (Cutoff, Risonanza, Mix), Varispeed, volume, echo
  and reverb;
* pads and buttons held down: the performance effects (Ripetitore, Gate, Stop disco),
  exactly like holding 1-3 in *Effetti dal vivo*;
* pads and buttons pressed once: next filter type, Play / Stop, the record button
  of the Timeline, previous / next layer.

The keys and pads that are not learned play the active instrument (on a rhythm
board C2 = Corsia 1, as in *Suona con la tastiera*).

With the record button of the Timeline on (auto keying) and the composition
playing, every move becomes keyframes of the layer, to retouch in the Graph Editor:
the sound of the take is computed when the playback stops, as for the XY pad.

The port is read by an app timer on the main thread (see :mod:`midi_input`).
"""

import time

import bpy
from bpy.props import StringProperty

from . import midi_input

CONTROL_CHANGE = midi_input.CONTROL
NOTE_ON, NOTE_OFF = midi_input.NOTE_ON, midi_input.NOTE_OFF
OWNER = "controller"
POLL = 0.015  # seconds between two reads of the port
RETRY = 2.0  # seconds between two attempts to open a port that is missing
VARISPEED_RANGE = 12.0  # semitones at the ends of the knob (centre = 0)

# (ident, label, group, mode, property)
#   RANGE: a knob or fader sets the value (a pad: its velocity)
#   HOLD: on while held (CC >= 64 or a note down), off when let go
#   TRIGGER: one action at each press
TARGETS = (
    ("FILTER_CUTOFF", "Cutoff", "Filtro", "RANGE", "filter_cutoff"),
    ("FILTER_RESONANCE", "Risonanza", "Filtro", "RANGE", "filter_resonance"),
    ("FILTER_MIX", "Mix", "Filtro", "RANGE", "filter_mix"),
    ("FILTER_TYPE", "Tipo successivo", "Filtro", "TRIGGER", "filter_type"),
    ("REPEAT", "Ripetitore (tieni)", "Effetti dal vivo", "HOLD", "repeat_mix"),
    ("GATE", "Gate (tieni)", "Effetti dal vivo", "HOLD", "gate_depth"),
    ("VINYL", "Stop disco (tieni)", "Effetti dal vivo", "HOLD", "vinyl_amount"),
    ("VARISPEED", "Varispeed", "Effetti dal vivo", "RANGE", "varispeed"),
    ("VOLUME", "Volume", "Livello", "RANGE", "opacity"),
    ("ECHO", "Eco", "Livello", "RANGE", "delay_mix"),
    ("REVERB", "Riverbero", "Livello", "RANGE", "reverb_mix"),
    ("LAYER_PREV", "Livello precedente", "Livello", "TRIGGER", None),
    ("LAYER_NEXT", "Livello successivo", "Livello", "TRIGGER", None),
    ("PLAY", "Play / Stop", "Trasporto", "TRIGGER", None),
    ("RECORD", "Registra keyframe", "Trasporto", "TRIGGER", None),
    ("SUSTAIN", "Sostenuto sempre", "Note", "TRIGGER", None),
)
TARGET = {t[0]: t for t in TARGETS}
GROUPS = tuple(dict.fromkeys(t[2] for t in TARGETS))
DESCRIPTIONS = {
    "FILTER_CUTOFF": "La X del pad del filtro: da 20 Hz a 20 kHz (accende il filtro)",
    "FILTER_RESONANCE": "La Y del pad del filtro (accende il filtro)",
    "FILTER_MIX": "Quanto suono filtrato",
    "FILTER_TYPE": "Passa basso, passa alto, passa banda, a ogni pressione",
    "REPEAT": "Tenuto premuto ripete il frammento sotto la testina",
    "GATE": "Tenuto premuto il volume si apre e si chiude a tempo",
    "VINYL": "Tenuto premuto il disco frena, lasciato riparte a tempo",
    "VARISPEED": "Al centro 0, ai lati da -12 a +12 semitoni (altezza e tempo insieme)",
    "VOLUME": "Il volume del livello (la sua opacità)",
    "ECHO": "Quanto si sente l'eco del livello",
    "REVERB": "Quanto si sente il riverbero del livello",
    "LAYER_PREV": "Il livello sopra diventa attivo: i comandi suonano quello",
    "LAYER_NEXT": "Il livello sotto diventa attivo: i comandi suonano quello",
    "PLAY": "Avvia o ferma la riproduzione",
    "RECORD": "Accende o spegne il pulsante Registra della Timeline: in play ogni movimento "
              "diventa keyframe",
    "SUSTAIN": "Accende o spegne il sostenuto: le note continuano anche dopo aver lasciato "
               "il tasto, come col pedale premuto",
}
# The transport buttons that send MIDI Machine Control (see midi_input.transport) do
# this even when they are not learned.
MMC_NAMES = {midi_input.MMC_STOP: "Stop", midi_input.MMC_PLAY: "Play",
             midi_input.MMC_DEFERRED_PLAY: "Play", midi_input.MMC_FORWARD: "Avanti",
             midi_input.MMC_REWIND: "Indietro", midi_input.MMC_RECORD: "Registra",
             midi_input.MMC_RECORD_EXIT: "Fine registrazione", midi_input.MMC_PAUSE: "Pausa"}
MAX_SUSTAINED = 32  # notes left ringing by the sustain: the oldest stop beyond this
# The checkbox each amount needs to be heard.
SWITCHES = {"filter_cutoff": "use_filter", "filter_resonance": "use_filter",
            "filter_mix": "use_filter", "repeat_mix": "use_repeat", "gate_depth": "use_gate",
            "vinyl_amount": "use_vinyl", "varispeed": "use_varispeed",
            "delay_mix": "use_echo", "reverb_mix": "use_reverb"}
FILTER_TYPES = ("LOWPASS", "HIGHPASS", "BANDPASS")


# --- Pure helpers (tested without Blender) ---------------------------------------------

def event_of(message):
    """``("CC" | "NOTE", channel, number, value)`` of a raw message (a note off has
    value 0), or None for anything else."""
    parsed = midi_input.raw(message)
    if parsed is None:
        command = midi_input.transport(message)
        if command is None:
            return None
        return ("MMC", -1, command, 127)  # a transport button: a press, on no channel
    kind, channel, number, value = parsed
    if kind == CONTROL_CHANGE:
        return ("CC", channel, number, value)
    if kind == NOTE_ON:
        return ("NOTE", channel, number, value)
    if kind == NOTE_OFF:
        return ("NOTE", channel, number, 0)
    return None


def matches(binding, event):
    """Whether a binding (anything with kind, channel, number) is this event's control."""
    kind, channel, number, _value = event
    return (binding.kind == kind and binding.number == number
            and binding.channel in (-1, channel))


def scaled(ident, value):
    """The property value for a MIDI value 0..127 on the command ``ident``."""
    value = max(0, min(127, int(value)))
    if ident == "VARISPEED":
        if abs(value - 64) <= 1:
            return 0.0  # a centre a bit wide: knobs rarely stop exactly on 64
        return round(max(-1.0, min(1.0, (value - 64) / 63.0)) * VARISPEED_RANGE, 2)
    return round(value / 127.0, 4)


def pressed(event):
    """Down or up for a held command: a note while held, a CC at 64 or more (a transport
    button sends only its press)."""
    return event[3] >= 64 if event[0] == "CC" else event[3] > 0


def default_transport(command, playing):
    """The command an unlearned transport button does: PLAY, STOP, RECORD or None."""
    if command in (midi_input.MMC_PLAY, midi_input.MMC_DEFERRED_PLAY):
        return None if playing else "PLAY"
    if command == midi_input.MMC_STOP:
        return "PLAY" if playing else None  # PLAY toggles: playing, it stops
    if command == midi_input.MMC_PAUSE:
        return "PLAY"
    if command == midi_input.MMC_RECORD:
        return "RECORD"
    return None


def describe(binding, naming="EN"):
    """``CC 74 · can. 1`` or ``Nota C3 · can. 10``."""
    if binding is None:
        return "—"
    if binding.kind == "MMC":
        return f"Tasto {MMC_NAMES.get(binding.number, binding.number)}"
    if binding.kind == "NOTE":
        from . import music
        text = f"Nota {music.note_name(binding.number, naming)}"
    else:
        text = f"CC {binding.number}"
    if binding.channel >= 0:
        text += f" · can. {binding.channel + 1}"
    return text


def next_filter_type(current):
    index = FILTER_TYPES.index(current) if current in FILTER_TYPES else -1
    return FILTER_TYPES[(index + 1) % len(FILTER_TYPES)]


# --- State -----------------------------------------------------------------------------

_state = {
    "running": False,  # the timer is registered
    "error": "",
    "next_try": 0.0,
    "learning": None,  # ident of the command waiting for a control
    "held": {},  # ident -> True while a HOLD / TRIGGER control is down
    "notes": {},  # MIDI note -> (handle, pitch) of the notes being played
    "sustained": {},
    "sustain": False,
    "last": "",  # the last control seen, shown in the panel
}


def _prefs():
    from . import prefs
    return prefs.get_prefs()


def bindings():
    return getattr(_prefs(), "midi_bindings", ())


def binding_of(ident):
    return next((b for b in bindings() if b.target == ident), None)


def is_bound(message):
    """A message of a learned control (the keyboard mode leaves it to the controller)."""
    if not _state["running"] or midi_input.shared_name() == "":
        return False
    event = event_of(message)
    return event is not None and any(matches(b, event) for b in bindings())


def connected():
    return _state["running"] and OWNER in midi_input.owners()


def status():
    """One line for the panel."""
    p = _prefs()
    if not getattr(p, "use_midi_controller", False):
        return "Spento", "RADIOBUT_OFF"
    if connected():
        return f"Collegato: {midi_input.shared_name()}", "LINKED"
    return (_state["error"] or "In attesa del controller…"), "ERROR"


# --- Start / stop ----------------------------------------------------------------------

def sync(*_args):
    """Start or stop listening as the preference says."""
    p = _prefs()
    if getattr(p, "use_midi_controller", False) and not bpy.app.background:
        start()
    else:
        stop()


def start():
    _state["error"] = ""
    _state["next_try"] = 0.0
    if not _state["running"]:
        _state["running"] = True
        bpy.app.timers.register(_tick, first_interval=0.0, persistent=True)


def stop():
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    _state["running"] = False
    _state["learning"] = None
    _state["held"].clear()
    _all_notes_off()
    if OWNER in midi_input.owners():
        midi_input.release(OWNER)


def _open():
    """Open the port, at most every RETRY seconds; True once open."""
    if OWNER in midi_input.owners():
        return True
    now = time.monotonic()
    if now < _state["next_try"]:
        return False
    _state["next_try"] = now + RETRY
    if midi_input.rtmidi() is None:
        _state["error"] = "Modulo MIDI (rtmidi2) non disponibile su questo sistema"
        return False
    try:
        midi_input.acquire(OWNER, _prefs().midi_port)
    except midi_input.MidiInputError as error:
        _state["error"] = str(error).capitalize()
        return False
    _state["error"] = ""
    _redraw()
    return True


def _tick():
    if not _state["running"]:
        return None
    try:
        if _open():
            messages = midi_input.messages(OWNER)
            if messages:
                window = _window()
                if window is None:
                    _handle(messages)
                else:
                    # A timer has no window: with one, the active object, the scene and
                    # the operators (Play) are those the user sees.
                    with bpy.context.temp_override(window=window, screen=window.screen):
                        _handle(messages)
    except Exception as error:  # never stop listening because of one bad message
        print(f"[Doodle Music] controller MIDI: {error!r}")
    return POLL


# --- Messages --------------------------------------------------------------------------

def _handle(messages):
    if not messages:
        return
    ranges = {}  # ident -> last value (a knob sends many values: only the last counts)
    changed = False
    for message in messages:
        event = event_of(message)
        if event is None:
            continue
        if event[0] == "NOTE" or event[3] > 0:
            _state["last"] = describe(_Bind(event[0], event[1], event[2]))
        if _state["learning"] is not None and (event[0] == "CC" or event[3] > 0):
            learn(_state["learning"], event)
            changed = True
            continue
        targets = [b.target for b in bindings() if matches(b, event) and b.target in TARGET]
        if not targets:
            if event[0] == "NOTE":
                _play_note(event)
            elif event[0] == "MMC":
                from . import handlers
                ident = default_transport(event[2], handlers.is_playing())
                if ident is not None:
                    changed |= _trigger(ident)
            elif event[2] == midi_input.SUSTAIN:
                _sustain(event[3] >= 64)
            continue
        for ident in targets:
            if event[0] == "MMC":  # only a press arrives: each one is a step
                if TARGET[ident][3] == "TRIGGER":
                    changed |= _trigger(ident)
                continue
            mode = TARGET[ident][3]
            if mode == "RANGE":
                if event[0] == "CC" or event[3] > 0:  # a pad: its velocity, not the release
                    ranges[ident] = event[3]
                continue
            down = pressed(event)
            was = _state["held"].get(ident, False)
            if down == was:
                continue
            _state["held"][ident] = down
            if mode == "HOLD":
                changed |= _hold(ident, down)
            elif down:
                changed |= _trigger(ident)
    for ident, value in ranges.items():
        changed |= _set_range(ident, scaled(ident, value))
    if changed:
        _redraw()


class _Bind:
    """A binding-like object for :func:`describe` and :func:`matches`."""

    def __init__(self, kind, channel, number):
        self.kind, self.channel, self.number = kind, channel, number


def learn(ident, event):
    """Bind the control of ``event`` to the command ``ident`` (one control, one
    command: the control leaves any other command, the command any other control)."""
    p = _prefs()
    _state["learning"] = None
    items = getattr(p, "midi_bindings", None)
    if items is None:
        return
    kind, channel, number, _value = event
    for index in reversed(range(len(items))):
        item = items[index]
        if item.target == ident or matches(item, event):
            items.remove(index)
    item = items.add()
    item.target, item.kind, item.channel, item.number = ident, kind, channel, number
    _state["held"].pop(ident, None)
    _state["last"] = f"{TARGET[ident][1]} ← {describe(item)}"


# --- Actions on the active layer -------------------------------------------------------

def _active():
    """``(composition, layer settings, layer)`` of the active layer, or Nones."""
    from . import board, props
    from .operators import active_composition
    comp = active_composition(bpy.context)
    if comp is None:
        return None, None, None
    layer = comp.data.layers.active
    if layer is None or board.is_board_layer(layer):
        return comp, None, None
    return comp, props.find_layer_settings(comp.data, layer.name), layer


def _recording():
    from . import handlers
    scene = bpy.context.scene
    return (scene is not None and scene.tool_settings.use_keyframe_insert_auto
            and handlers.is_playing())


def _switch_on(item, prop):
    switch = SWITCHES.get(prop)
    if switch is not None and not getattr(item, switch):
        item[switch] = True  # no update: its amount is set right after
    if prop in ("filter_cutoff", "filter_resonance") and item.filter_mix <= 0.0:
        item["filter_mix"] = 1.0
    if prop == "vinyl_amount" and item.vinyl_mode != "CURVE":
        item["vinyl_mode"] = 1  # the stop follows the control, not the bar


def _set_range(ident, value):
    from . import handlers, props
    comp, item, layer = _active()
    if item is None:
        return False
    prop = TARGET[ident][4]
    scene = bpy.context.scene
    if prop == "opacity":
        layer.opacity = value
        if scene.tool_settings.use_keyframe_insert_auto:
            try:
                layer.keyframe_insert("opacity", frame=scene.frame_current)
                if handlers.is_playing():
                    handlers.start_recording()
            except (TypeError, RuntimeError):
                pass
    else:
        _switch_on(item, prop)
        item[prop] = value
        props.autokey(item, prop)
    handlers.mark_dirty(comp)
    return True


def _hold(ident, down):
    """A held command, as the keys 1-3 of *Effetti dal vivo*."""
    from . import handlers, perform
    comp, item, _layer = _active()
    if item is None:
        return False
    prop = TARGET[ident][4]
    scene = bpy.context.scene
    value = 1.0 if down else 0.0
    if down:
        _switch_on(item, prop)
    if _recording():
        perform._start_off(item, prop, scene.frame_start)
        perform.key(item, prop, value, scene.frame_current, constant=True)
        handlers.start_recording()
    else:
        item[prop] = value
    handlers.mark_dirty(comp)
    return True


def _trigger(ident):
    from . import board, handlers
    context = bpy.context
    if ident == "PLAY":
        return _play_stop()
    if ident == "RECORD":
        tool = context.scene.tool_settings
        tool.use_keyframe_insert_auto = not tool.use_keyframe_insert_auto
        return True
    if ident == "SUSTAIN":
        p = _prefs()
        if hasattr(p, "sustain_latch"):
            p.sustain_latch = not p.sustain_latch  # its update lets the notes go
        return True
    comp, item, _layer = _active()
    if ident == "FILTER_TYPE":
        if item is None:
            return False
        _switch_on(item, "filter_cutoff")
        item.filter_type = next_filter_type(item.filter_type)  # its update: the sound
        handlers.mark_dirty(comp)
        return True
    if ident in ("LAYER_PREV", "LAYER_NEXT") and comp is not None:
        layers = list(board.user_layers(comp.data))
        if not layers:
            return False
        active = comp.data.layers.active
        # The list goes bottom to top: "previous" is the layer above in the panel.
        step = 1 if ident == "LAYER_PREV" else -1
        index = layers.index(active) if active in layers else 0
        comp.data.layers.active = layers[(index + step) % len(layers)]
        return True
    return False


def _window():
    """The active window, or the first one with a screen (None in background)."""
    wm = getattr(bpy.context, "window_manager", None)
    if wm is None:
        return None
    window = bpy.context.window
    if window is not None and window.screen is not None:
        return window
    return next((w for w in wm.windows if w.screen is not None), None)


def _play_stop():
    from . import handlers
    window = _window()
    if window is None:
        return False
    with bpy.context.temp_override(window=window, screen=window.screen):
        if handlers.is_playing():
            bpy.ops.screen.animation_cancel(restore_frame=False)
        else:
            bpy.ops.screen.animation_play()
    return True


# --- Notes that are not commands: they play -------------------------------------------

def _play_note(event):
    if not getattr(_prefs(), "midi_controller_notes", True):
        return
    if "keyboard" in midi_input.owners():
        return  # Suona con la tastiera is open: it plays (and records) them
    from . import keyboard
    _kind, _channel, note, velocity = event
    if velocity <= 0:
        held = _state["notes"].pop(note, None)
        if held is None:
            return
        if sustaining():
            _keep_sustained(note, held)
        else:
            keyboard.note_off(held)
        return
    comp, _item, _layer = _active()
    if comp is None:
        from .operators import active_composition
        comp = active_composition(bpy.context)
    if comp is None:
        return
    for pool in (_state["notes"], _state["sustained"]):
        if note in pool:
            keyboard.note_off(pool.pop(note))
    volume = keyboard.velocity_volume(velocity)
    rate = int(comp.gp2m.sample_rate)
    if keyboard._rhythm(comp):
        from . import beat
        lane_key = keyboard._lane_pitch(comp, note - keyboard.MIDI_FIRST_LANE)
        if lane_key is None:
            return
        instrument = beat.lane_drum(comp.gp2m, -1 - lane_key)
        if beat.is_empty(instrument):
            return
        handle = keyboard.note_on(instrument, beat.lane_pitch(instrument), rate, volume)
    else:
        instrument, _index = keyboard.instrument_of(comp)
        handle = keyboard.note_on(instrument, note, rate, volume, held=True)
    if handle is not None:
        _state["notes"][note] = handle


def sustaining():
    """The pedal is down or *Sostenuto sempre* is on."""
    return _state["sustain"] or bool(getattr(_prefs(), "sustain_latch", False))


def _keep_sustained(note, held):
    pool = _state["sustained"]
    pool[note] = held
    while len(pool) > MAX_SUSTAINED:
        from . import keyboard
        keyboard.note_off(pool.pop(next(iter(pool))))


def _sustain(down):
    _state["sustain"] = down
    if not sustaining():
        release_sustained()


def release_sustained():
    """Stop the notes left ringing by the pedal or the sustain toggle."""
    if not _state["sustained"]:
        return
    from . import keyboard
    for note in list(_state["sustained"]):
        keyboard.note_off(_state["sustained"].pop(note))


def _all_notes_off():
    if not (_state["notes"] or _state["sustained"]):
        return
    from . import keyboard
    for pool in (_state["notes"], _state["sustained"]):
        for note in list(pool):
            keyboard.note_off(pool.pop(note))
    _state["sustain"] = False


def _redraw():
    wm = getattr(bpy.context, "window_manager", None)
    if wm is None:
        return
    for window in wm.windows:
        screen = window.screen
        if screen is None:
            continue
        for area in screen.areas:
            if area.type in {"VIEW_3D", "PROPERTIES", "PREFERENCES", "DOPESHEET_EDITOR",
                             "GRAPH_EDITOR", "SEQUENCE_EDITOR"}:
                area.tag_redraw()


# --- Interface -------------------------------------------------------------------------

class GP2M_OT_midi_learn(bpy.types.Operator):
    """Impara: muovi una manopola o premi un pad del controller e farà questo comando
    (premi di nuovo per annullare)"""

    bl_idname = "gp2m.midi_learn"
    bl_label = "Impara dal controller"
    bl_options = {"INTERNAL"}

    target: StringProperty(options={"HIDDEN"})

    @classmethod
    def description(cls, _context, properties):
        entry = TARGET.get(properties.target)
        if entry is None:
            return cls.__doc__
        return (f"{entry[1]}: {DESCRIPTIONS.get(entry[0], '')}. Premi, poi muovi una manopola "
                "o premi un pad del controller")

    def execute(self, _context):
        if self.target not in TARGET:
            return {"CANCELLED"}
        p = _prefs()
        if not hasattr(p, "use_midi_controller"):
            return {"CANCELLED"}
        if _state["learning"] == self.target:
            _state["learning"] = None
            return {"FINISHED"}
        if not p.use_midi_controller:
            p.use_midi_controller = True  # its update starts listening
        _state["learning"] = self.target
        return {"FINISHED"}


class GP2M_OT_midi_unbind(bpy.types.Operator):
    """Dimentica il controllo del controller associato a questo comando"""

    bl_idname = "gp2m.midi_unbind"
    bl_label = "Dimentica il controllo"
    bl_options = {"INTERNAL"}

    target: StringProperty(options={"HIDDEN"})

    def execute(self, _context):
        items = getattr(_prefs(), "midi_bindings", None)
        if items is None:
            return {"CANCELLED"}
        for index in reversed(range(len(items))):
            if items[index].target == self.target:
                items.remove(index)
        _state["held"].pop(self.target, None)
        return {"FINISHED"}


class GP2M_OT_midi_unbind_all(bpy.types.Operator):
    """Dimentica tutti i controlli imparati"""

    bl_idname = "gp2m.midi_unbind_all"
    bl_label = "Dimentica tutti"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, _context):
        items = getattr(_prefs(), "midi_bindings", None)
        if items is None:
            return {"CANCELLED"}
        items.clear()
        _state["held"].clear()
        return {"FINISHED"}


def draw_controller(layout, compact=False):
    """The controller settings and the learned controls (sidebar and preferences)."""
    p = _prefs()
    if not hasattr(p, "use_midi_controller"):
        layout.label(text="Abilita l'add-on per usare un controller", icon="INFO")
        return
    col = layout.column()
    col.prop(p, "use_midi_controller", toggle=True,
             icon="PLAY" if not p.use_midi_controller else "PAUSE",
             text="Ascolta il controller" if not p.use_midi_controller
             else "Smetti di ascoltare")
    text, icon = status()
    row = col.row()
    row.active = connected()
    row.label(text=text, icon=icon)
    if not compact:
        col.prop(p, "midi_port")
    col.prop(p, "midi_controller_notes")
    if hasattr(p, "sustain_latch"):
        col.prop(p, "sustain_latch")
    if _state["last"] and connected():
        row = col.row()
        row.active = False
        row.label(text=f"Ultimo: {_state['last']}", icon="EVENT_M")

    naming = getattr(p, "note_naming", "EN")
    learning = _state["learning"]
    for group in GROUPS:
        box = layout.box()
        box.label(text=group)
        grid = box.column(align=False)
        for ident, label, target_group, _mode, _prop in TARGETS:
            if target_group != group:
                continue
            binding = binding_of(ident)
            row = grid.row(align=False)
            split = row.split(factor=0.5, align=False)
            split.label(text=label)
            waiting = learning == ident
            text = "Muovi un controllo…" if waiting else describe(binding, naming)
            split.operator("gp2m.midi_learn", text=text, depress=waiting,
                           icon="REC" if waiting else "NONE").target = ident
            sub = row.row(align=False)
            sub.enabled = binding is not None
            sub.operator("gp2m.midi_unbind", text="", icon="X").target = ident
    row = layout.row()
    row.enabled = bool(len(bindings()))
    row.operator("gp2m.midi_unbind_all", icon="TRASH")
    hint = layout.column(align=False)
    hint.active = False
    hint.label(text="Premi un comando, poi muovi il controllo.")
    hint.label(text="Con Registra acceso e in play: diventa keyframe.")
    hint.label(text="Le note non imparate suonano lo strumento attivo.")
    hint.label(text="Play, Stop e Registra del controller funzionano anche senza impararli.")


class GP2M_PT_midi_controller(bpy.types.Panel):
    """Suona il filtro, gli effetti dal vivo e il trasporto con un controller MIDI"""

    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Musica"
    bl_label = "Controller MIDI"
    bl_parent_id = "GP2M_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, _context):
        self.layout.label(icon="EVENT_M")

    def draw(self, _context):
        draw_controller(self.layout, compact=True)


classes = (GP2M_OT_midi_learn, GP2M_OT_midi_unbind, GP2M_OT_midi_unbind_all,
           GP2M_PT_midi_controller)


def _sync_later():
    try:
        sync()
    except Exception as error:
        print(f"[Doodle Music] controller MIDI: {error!r}")
    return None


def register():
    if not bpy.app.background:
        # The preferences are read once the add-on is fully enabled.
        bpy.app.timers.register(_sync_later, first_interval=0.5)


def unregister():
    if bpy.app.timers.is_registered(_sync_later):
        bpy.app.timers.unregister(_sync_later)
    stop()
