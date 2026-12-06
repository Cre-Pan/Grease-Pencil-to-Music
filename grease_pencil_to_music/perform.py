# SPDX-License-Identifier: GPL-3.0-or-later
"""Play the performance effects live, like the DJ pad of GarageBand.

While the composition plays, holding a key turns an effect on and letting it go
turns it off; every move becomes keyframes of the active layer, which can then be
retouched in the Graph Editor. The sound is not real time (it is computed per
layer): the take is heard once the playback stops.

    1  Ripetitore (held)          2  Gate (held)
    3  Stop disco (held: the record slows down, let go it restarts on the beat)
    4  Varispeed (held: move the mouse left / right, let go it goes back to 0)
    Esc, right click, Invio: end
"""

import bpy

from . import animix, handlers, props

# key -> (effect switch, amount, value while held)
HOLD_KEYS = {
    "ONE": ("use_repeat", "repeat_mix", 1.0),
    "TWO": ("use_gate", "gate_depth", 1.0),
    "THREE": ("use_vinyl", "vinyl_amount", 1.0),
}
NUMPAD = {"NUMPAD_1": "ONE", "NUMPAD_2": "TWO", "NUMPAD_3": "THREE", "NUMPAD_4": "FOUR"}
VARISPEED_KEY = "FOUR"
PIXELS_PER_SEMITONE = 24.0
VARISPEED_LIMIT = 24.0
HEADER = ("Effetti dal vivo: tieni premuto 1 Ripetitore · 2 Gate · 3 Stop disco · "
          "4 Varispeed (muovi il mouse) — Esc per finire")


def _fcurve(item, prop):
    path = item.path_from_id(prop)
    return animix.fcurves(item.id_data).get(path)


def key(item, prop, value, frame, constant=False):
    """``item.prop = value`` keyed at ``frame`` (CONSTANT: an on/off step)."""
    item[prop] = value  # no update: the sound waits for the end of the take
    item.keyframe_insert(prop, frame=frame)
    curve = _fcurve(item, prop)
    if curve is None:
        return
    for point in curve.keyframe_points:
        if abs(point.co.x - frame) < 0.5:
            point.co.y = value
            if constant:
                point.interpolation = "CONSTANT"
    curve.update()


def _start_off(item, prop, frame_start, constant=True):
    """A property keyed for the first time starts at 0 at the start of the scene: a
    single key would hold the effect on everywhere, also before the press."""
    if _fcurve(item, prop) is None:
        key(item, prop, 0.0, frame_start, constant)


def switch_on(item, toggle):
    if not getattr(item, toggle):
        item[toggle] = True  # no update: its amount is keyed now


class GP2M_OT_perform_fx(bpy.types.Operator):
    """Suona gli effetti del livello attivo dal vivo mentre la composizione suona: tieni premuti 1-4, i movimenti diventano keyframe"""

    bl_idname = "gp2m.perform_fx"
    bl_label = "Effetti dal vivo"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        from .operators import _active_settings
        if _active_settings(context)[1] is None:
            cls.poll_message_set("Seleziona un livello di una composizione")
            return False
        return True

    def invoke(self, context, event):
        from .operators import _active_settings
        comp, item = _active_settings(context)
        self.comp_name = comp.name  # by name: the object may be deleted while it runs
        self.layer = item.name
        self.held = set()
        self.mouse_x = self.pending = event.mouse_x
        self.last_frame = None
        self.keyed = False
        if item.vinyl_mode != "CURVE":
            item["vinyl_mode"] = 1  # the live stop follows the key, not the bar
        if not handlers.is_playing():
            bpy.ops.screen.animation_play()
        handlers.start_recording()
        wm = context.window_manager
        self.timer = wm.event_timer_add(1.0 / 30.0, window=context.window)
        wm.modal_handler_add(self)
        if context.area is not None:
            context.area.header_text_set(HEADER)
        context.workspace.status_text_set(HEADER)
        return {"RUNNING_MODAL"}

    def _comp(self):
        comp = bpy.data.objects.get(self.comp_name)
        return comp if comp is not None and comp.data is not None else None

    def _item(self):
        comp = self._comp()
        return props.find_layer_settings(comp.data, self.layer) if comp is not None else None

    def modal(self, context, event):
        item = self._item()
        if item is None:
            return self._finish(context, cancelled=True)
        scene = context.scene
        frame = scene.frame_current
        name = NUMPAD.get(event.type, event.type)
        if event.type in {"ESC", "RIGHTMOUSE", "RET"} and event.value == "PRESS":
            return self._finish(context)
        if name in HOLD_KEYS and event.value in {"PRESS", "RELEASE"}:
            toggle, prop, value = HOLD_KEYS[name]
            if event.value == "PRESS" and name not in self.held:
                self.held.add(name)
                switch_on(item, toggle)
                _start_off(item, prop, scene.frame_start)
                key(item, prop, value, frame, constant=True)
                self.keyed = True
            elif event.value == "RELEASE" and name in self.held:
                self.held.discard(name)
                key(item, prop, 0.0, frame, constant=True)
            return {"RUNNING_MODAL"}
        if name == VARISPEED_KEY and event.value in {"PRESS", "RELEASE"}:
            if event.value == "PRESS" and name not in self.held:
                self.held.add(name)
                self.mouse_x = self.pending = event.mouse_x
                switch_on(item, "use_varispeed")
                _start_off(item, "varispeed", scene.frame_start, constant=False)
                key(item, "varispeed", 0.0, frame)
                self.last_frame = frame
                self.keyed = True
            elif event.value == "RELEASE" and name in self.held:
                self.held.discard(name)
                key(item, "varispeed", 0.0, frame)
            return {"RUNNING_MODAL"}
        if event.type == "MOUSEMOVE" and VARISPEED_KEY in self.held:
            self.pending = event.mouse_x
            return {"RUNNING_MODAL"}
        if event.type == "TIMER" and VARISPEED_KEY in self.held and frame != self.last_frame:
            semitones = max(-VARISPEED_LIMIT, min(VARISPEED_LIMIT, (self.pending - self.mouse_x)
                                                  / PIXELS_PER_SEMITONE))
            key(item, "varispeed", round(semitones, 2), frame)
            self.last_frame = frame
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    def cancel(self, context):
        """Blender stops the operator (a file loaded, the window closed): the timer and
        the header text go away (the keys already made stay)."""
        if getattr(self, "timer", None) is not None:
            context.window_manager.event_timer_remove(self.timer)
            self.timer = None
        if context.area is not None:
            context.area.header_text_set(None)
        if context.workspace is not None:
            context.workspace.status_text_set(None)

    def _finish(self, context, cancelled=False):
        item = self._item()
        frame = context.scene.frame_current
        if item is not None:
            for name in list(self.held):  # keys still down: they go off here
                if name == VARISPEED_KEY:
                    key(item, "varispeed", 0.0, frame)
                else:
                    key(item, HOLD_KEYS[name][1], 0.0, frame, constant=True)
        self.held.clear()
        if self.timer is not None:
            context.window_manager.event_timer_remove(self.timer)
            self.timer = None
        if context.area is not None:
            context.area.header_text_set(None)
        context.workspace.status_text_set(None)
        if handlers.is_playing():
            bpy.ops.screen.animation_cancel(restore_frame=False)
        comp = self._comp()
        if comp is not None:
            handlers.mark_dirty(comp)
        if self.keyed:
            self.report({"INFO"}, "Effetti registrati: ritoccali nel Graph Editor")
        return {"CANCELLED"} if cancelled else {"FINISHED"}


classes = (GP2M_OT_perform_fx,)
