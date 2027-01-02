# SPDX-License-Identifier: GPL-3.0-or-later
"""Hear the stroke while drawing it (like "Suona mentre disegni" in the web app).

In Draw Mode the Grease Pencil v3 brush writes the stroke into the drawing
while the pen moves, so a light timer watches the active drawing of the active
composition: when its last stroke grows, the tip of the stroke is played with
the stroke's instrument.

* Quantized, Legato and Gesture readings: a note every time the tip enters
  another row (snapped to the scale); a straight line is one note.
* Optical readings: one held sound whose pitch follows the tip (theremin).
* Percussion: one hit when the stroke starts.

The thickness gives the volume (like the stroke itself, when the thickness is
mapped to volume); the instrument and layer volumes are applied too.

The decision logic (:class:`Tracker`, :func:`tip_pitch`, :func:`tip_volume`)
does not touch ``bpy`` and is tested on its own.
"""

import time

import numpy as np

from . import board, interpret, music

IDLE_INTERVAL = 0.25  # seconds between checks outside Draw Mode
DRAW_INTERVAL = 0.02  # seconds between checks in Draw Mode
SILENCE_AFTER = 0.3  # the stroke stopped growing for this long: the pen is up
OPTICAL_MODES = ("OPTICAL", "OPTICAL_LEGATO")


# --- pure logic ------------------------------------------------------------------

class Tracker:
    """Follows the stroke and point counts of one drawing between checks.

    :meth:`update` returns ``"start"`` when a new stroke appears, ``"move"`` when
    the last stroke gained points, ``"stop"`` when it stopped growing (or the
    drawing changed in another way), ``None`` otherwise.
    """

    def __init__(self):
        self.key = None
        self.strokes = 0
        self.points = 0
        self.active = False
        self.last_growth = 0.0

    def update(self, key, strokes, points, now):
        previous = (self.key, self.strokes, self.points)
        self.key, self.strokes, self.points = key, strokes, points
        if previous[0] != key:  # another composition, layer or keyframe: just look
            return self._stop()
        grew = False
        if strokes == previous[1] + 1 and points >= 1:
            event = "start"
            grew = True
        elif strokes == previous[1] and strokes > 0 and points > previous[2]:
            event = "move" if self.active else "start"
            grew = True
        elif strokes != previous[1] or points < previous[2]:
            # undo, eraser, a pasted or deleted stroke: no sound for those
            return self._stop()
        else:
            event = None
        if grew:
            self.active = True
            self.last_growth = now
            return event
        if self.active and now - self.last_growth > SILENCE_AFTER:
            return self._stop()
        return None

    def _stop(self):
        was = self.active
        self.active = False
        return "stop" if was else None


def tip_pitch(z, spec, mode, rows=None, seconds=0.0):
    """MIDI pitch of the stroke tip at height ``z`` (None outside the board).

    Optical readings give a continuous pitch, the others the row snapped to
    the scale heard at ``seconds`` (key changes), exactly like :mod:`interpret`.
    ``rows``: rows of the board.
    """
    row = z / max(spec.row_height, 1e-9)
    if row < 0 or (rows is not None and row >= rows):
        return None
    if mode in OPTICAL_MODES:
        return float(spec.low_note + row - 0.5)
    index = int(np.clip(spec.low_note + np.floor(row), 0, 127))
    return int(music.snap_in_time(np.array([index]), np.array([float(seconds)]), spec.scale,
                                  spec.root, spec.changes)[0])


def tip_volume(radius, full_radius, mapping):
    """Playback volume from the thickness at the tip (thickness = volume), on the
    same absolute scale as the rendered sound (``interpret.thickness_level``)."""
    if mapping.thickness not in interpret.VOLUME_THICKNESS or full_radius <= 0:
        return 0.8
    return float(interpret.thickness_level(radius, full_radius)) * 0.8


# --- Blender side ----------------------------------------------------------------

class _Live:
    tracker = Tracker()
    handle = None
    pitch = None  # pitch being heard (quantized) or base pitch of the handle (optical)
    optical = False
    instrument = None


def _silence():
    from . import keyboard
    if _Live.handle is not None:
        keyboard.note_off(_Live.handle)
    _Live.handle = None
    _Live.pitch = None


def _composition(context):
    obj = getattr(context, "active_object", None)
    if obj is None or obj.type != "GREASEPENCIL" or obj.mode != "PAINT_GREASE_PENCIL":
        return None
    return obj if obj.gp2m.is_composition else None


def _tip(obj, scene):
    """(key, strokes, points of last stroke, tip z, tip radius, material, layer, tip x)
    or None."""
    from . import board, reader
    gp = obj.data
    layer = gp.layers.active
    if layer is None or board.is_hidden(layer) or board.is_board_layer(layer):
        return None
    drawing = reader.drawing_at(layer, scene.frame_current)
    if drawing is None:
        return None
    key = (obj.name, layer.name, drawing.as_pointer())
    strokes = len(drawing.strokes)
    if strokes == 0:
        return key, 0, 0, None, None, None, layer, None
    offsets = drawing.curve_offsets
    end = int(offsets[strokes].value)
    start = int(offsets[strokes - 1].value)
    if end <= start:
        return key, strokes, 0, None, None, None, layer, None
    position = drawing.attributes.get("position")
    radius = drawing.attributes.get("radius")
    material = drawing.attributes.get("material_index")
    tip = position.data[end - 1].vector if position is not None else None
    z = float(tip[2]) if tip is not None else None
    x = float(tip[0]) if tip is not None else None
    r = float(radius.data[end - 1].value) if radius is not None else 0.01
    m = int(material.data[strokes - 1].value) if material is not None else 0
    if reader.paints_instruments():  # the paint on the tip may pick another instrument
        m = painted_slot(drawing, end - 1, reader.paint_palette(obj, layer.name), m)
    return key, strokes, end - start, z, r, m, layer, x


def painted_slot(drawing, point, palette, slot):
    """Material slot heard for a stroke whose tip is ``point`` ("Colore -> strumento")."""
    color = drawing.attributes.get("vertex_color")
    if not palette or color is None:
        return slot
    paint = interpret.stroke_paint(np.array([tuple(color.data[point].color)]))
    if paint is None:
        return slot
    return palette[interpret.nearest_color(paint, [rgb for rgb, _slot in palette])][1]


def _play(obj, tip, event):
    from . import engine, keyboard, prefs, props, reader, synth
    _key, _strokes, _points, z, radius, material_index, layer, x = tip
    if z is None:
        return
    s = obj.gp2m
    z += board.origin(s)[1]  # object local -> board (the origin is on C4)
    slots = obj.material_slots
    material = (slots[material_index].material
                if 0 <= material_index < len(slots) else None)
    if reader.material_muted(material):
        _silence()
        return
    settings = props.find_layer_settings(obj.data, layer.name)
    mode = settings.mode if settings is not None else "QUANTIZED"
    from . import beat
    if beat.is_beat(s):  # Bit: the drum of the lane where the stroke begins
        lane = beat.lane_at(s, z)
        ident = beat.lane_drum(s, lane) if lane is not None else beat.EMPTY
        if event == "start" and not beat.is_empty(ident):
            _silence()
            volume = (tip_volume(radius, interpret.full_radius(s.row_height),
                                 prefs.get_mapping())
                      * reader.material_gain(material) * max(layer.opacity, 0.0))
            keyboard.note_on(ident, beat.lane_pitch(ident), int(s.sample_rate), volume)
        return
    seconds = 0.0
    if x is not None:  # the key heard where the tip is (key changes)
        seconds = (x + board.origin(s)[0]) / max(s.seconds_width, 1e-9)
    pitch = tip_pitch(z, engine.board_spec(s), mode, board.dimensions(s)[0], seconds)
    if event == "start":
        _silence()
        _Live.instrument = reader.material_instrument(material)
        _Live.optical = mode in OPTICAL_MODES
    volume = (tip_volume(radius, interpret.full_radius(s.row_height), prefs.get_mapping())
              * reader.material_gain(material) * max(layer.opacity, 0.0))
    rate = int(s.sample_rate)
    if synth.get_instrument(_Live.instrument).percussive:
        if event == "start" and pitch is not None:
            keyboard.note_on(_Live.instrument, round(pitch), rate, volume)  # decays alone
        return
    if pitch is None:  # the tip left the board
        _silence()
        return
    if _Live.optical:
        handle = _Live.handle
        alive = handle is not None and bool(getattr(handle, "status", 0))
        if not alive:
            _Live.pitch = round(pitch)
            _Live.handle = keyboard.note_on(_Live.instrument, _Live.pitch, rate, 1.0, held=True)
            handle = _Live.handle
        if handle is not None:
            try:
                handle.pitch = float(2.0 ** ((pitch - _Live.pitch) / 12.0))
                handle.volume = float(volume)
            except Exception:
                pass
        return
    if pitch == _Live.pitch and _Live.handle is not None:
        try:
            _Live.handle.volume = float(volume)
        except Exception:
            pass
        return
    _silence()  # a new row: a new note
    _Live.pitch = pitch
    _Live.handle = keyboard.note_on(_Live.instrument, pitch, rate, volume, held=True)


def step(obj, scene, now=None):
    """One check of the active drawing of ``obj``; returns the tracker event."""
    now = time.monotonic() if now is None else now
    tip = _tip(obj, scene) if obj is not None and scene is not None else None
    if tip is None:
        event = _Live.tracker.update(None, 0, 0, now)
    else:
        event = _Live.tracker.update(tip[0], tip[1], tip[2], now)
    if event == "stop":
        _silence()
    elif event in ("start", "move"):
        _play(obj, tip, event)
        _preview(obj)
    return event


def _preview(obj):
    """The note being drawn appears in the Timeline while the pen moves."""
    if obj is None or not obj.gp2m.auto_update:
        return
    try:
        from . import handlers
        handlers.request_preview(obj)
    except Exception:  # noqa: BLE001 - only the preview is lost
        pass


def _tick():
    import bpy
    from . import prefs
    try:
        context = bpy.context
        if not getattr(prefs.get_prefs(), "draw_sound", True):
            step(None, None)
            return IDLE_INTERVAL
        obj = _composition(context)
        step(obj, context.scene)
        if obj is None:
            return IDLE_INTERVAL
    except Exception:  # never let the timer die (file loading, data being freed)
        _silence()
    return DRAW_INTERVAL if _Live.tracker.active else DRAW_INTERVAL * 2


def register():
    import bpy
    if not bpy.app.background and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=IDLE_INTERVAL, persistent=True)


def unregister():
    import bpy
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    _silence()
    _Live.tracker = Tracker()
