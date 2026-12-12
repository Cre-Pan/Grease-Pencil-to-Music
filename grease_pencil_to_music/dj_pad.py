# SPDX-License-Identifier: GPL-3.0-or-later
"""The DJ filter of a layer: presets and the XY pad (as GarageBand's Live Loops FX).

The pad is drawn over the 3D viewport: X is the cutoff, Y the resonance. Drag on it
to play the filter; with auto keying on (the record button of the Timeline) every
move is a keyframe at the current frame, so dragging while the loop plays records
the movement, to be edited in the Graph Editor.
"""

import math

import bpy
from bpy.props import EnumProperty

from . import effects, props

PAD_MAX_WIDTH = 520  # pixels (before the interface scale)
PAD_ASPECT = 0.5  # height / width, like the pad of GarageBand
PAD_MARGIN = 24
PAD_BOTTOM = 70  # above the bottom of the viewport (the Timeline header, the hints)
GRID = (4, 3)  # cells of the grid drawn on the pad
PAD_RADIUS = 18  # pixels (before the interface scale): the corners of the web app's cards
ACCENT = (0.0, 0.569, 1.0, 1.0)  # the web app's blue (#0091FF)

TYPE_NAMES = {ident: name for ident, name, _d in props.FILTER_TYPE_ITEMS}


def pad_rect(width, height, scale=1.0):
    """``(x, y, w, h)`` of the pad in a region of ``width`` x ``height`` pixels."""
    w = min(PAD_MAX_WIDTH * scale, width - 2 * PAD_MARGIN * scale)
    h = w * PAD_ASPECT
    h = min(h, height - (PAD_BOTTOM + PAD_MARGIN) * scale)
    w = max(w, 1.0)
    h = max(h, 1.0)
    return (width - w) / 2.0, PAD_BOTTOM * scale, w, h


def rounded_outline(x0, y0, x1, y1, radius, steps=6):
    """The points around a rectangle with round corners, counter-clockwise."""
    radius = max(0.0, min(radius, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    points = []
    for cx, cy, a0 in ((x1 - radius, y0 + radius, -0.5 * math.pi), (x1 - radius, y1 - radius, 0.0),
                       (x0 + radius, y1 - radius, 0.5 * math.pi), (x0 + radius, y0 + radius, math.pi)):
        for i in range(steps + 1):
            a = a0 + 0.5 * math.pi * i / steps
            points.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    return points


def pad_value(rect, mx, my):
    """``(cutoff, resonance)`` 0..1 at the region point ``(mx, my)`` (clamped)."""
    x, y, w, h = rect
    return (min(1.0, max(0.0, (mx - x) / w)), min(1.0, max(0.0, (my - y) / h)))


def inside(rect, mx, my, slack=0.0):
    x, y, w, h = rect
    return x - slack <= mx <= x + w + slack and y - slack <= my <= y + h + slack


def set_from_pad(settings, cutoff, resonance, frame=None):
    """Write the pad position into a layer's settings (the filter switches on);
    with ``frame`` they are also keyed there."""
    if not settings.use_filter:
        settings.use_filter = True  # its update gives the mix a value
    if settings.filter_mix <= 0.0:
        settings.filter_mix = 1.0
    settings.filter_cutoff = cutoff
    settings.filter_resonance = resonance
    if frame is not None:
        for name in ("filter_cutoff", "filter_resonance"):
            settings.keyframe_insert(name, frame=frame, group="Filtro")


def apply_preset(settings, ident):
    for key, _name, kind, cutoff, resonance, mix in effects.FILTER_PRESETS:
        if key == ident:
            settings.use_filter = True
            settings.filter_type = kind
            settings.filter_cutoff = cutoff
            settings.filter_resonance = resonance
            settings.filter_mix = mix
            return True
    return False


def describe(settings):
    """One line over the pad: type, cutoff in Hz and Q."""
    hz = float(effects.filter_hz(settings.filter_cutoff))
    q = float(effects.filter_q(settings.filter_resonance))
    hz_text = f"{hz / 1000:.1f} kHz" if hz >= 1000 else f"{hz:.0f} Hz"
    return f"{TYPE_NAMES.get(settings.filter_type, '')} · {hz_text} · Q {q:.1f}"


def _active_settings(context):
    from .operators import active_composition
    comp = active_composition(context)
    if comp is None:
        return None, None
    layer = comp.data.layers.active
    from . import board
    if layer is None or board.is_board_layer(layer):
        return comp, None
    return comp, layer


# --- Presets -----------------------------------------------------------------------------

class GP2M_OT_filter_preset(bpy.types.Operator):
    """Imposta il filtro del livello attivo con un preset"""

    bl_idname = "gp2m.filter_preset"
    bl_label = "Preset del filtro"
    bl_options = {"REGISTER", "UNDO"}

    preset: EnumProperty(
        name="Preset",
        items=[(key, name, TYPE_NAMES.get(kind, "")) for key, name, kind, *_r
               in effects.FILTER_PRESETS],
                         description="Un suono pronto del filtro")

    @classmethod
    def poll(cls, context):
        return _active_settings(context)[1] is not None

    def execute(self, context):
        comp, layer = _active_settings(context)
        settings = props.find_layer_settings(comp.data, layer.name)
        if settings is None or not apply_preset(settings, self.preset):
            return {"CANCELLED"}
        return {"FINISHED"}


class GP2M_MT_filter_presets(bpy.types.Menu):
    bl_idname = "GP2M_MT_filter_presets"
    bl_label = "Preset"

    def draw(self, _context):
        for key, name, *_r in effects.FILTER_PRESETS:
            self.layout.operator("gp2m.filter_preset", text=name).preset = key


# --- XY pad ------------------------------------------------------------------------------

_pad = {}  # the open pad: area pointer, composition and layer names, dragging, keyed
_serial = [0]  # which pad operator owns _pad (opening a new pad ends the old one)


def _scale():
    return bpy.context.preferences.system.ui_scale if bpy.context.preferences else 1.0


def _draw():
    try:
        context = bpy.context
        area = context.area
        if not _pad or area is None or area.as_pointer() != _pad.get("area"):
            return
        region = context.region
        if region is None or region.type != "WINDOW":
            return
        settings = _pad_settings()
        if settings is None:
            return
        draw_pad(region.width, region.height, settings, _pad.get("dragging", False),
                 _pad.get("recording", False))
    except Exception as error:  # never break Blender's drawing
        if not _pad.get("reported"):
            _pad["reported"] = True
            print(f"[Doodle Music] pad del filtro: {error!r}")


def draw_pad(width, height, settings, dragging=False, recording=False):
    import blf
    import gpu
    from gpu_extras.batch import batch_for_shader

    scale = _scale()
    x, y, w, h = pad_rect(width, height, scale)
    fill = gpu.shader.from_builtin("UNIFORM_COLOR")
    gpu.state.blend_set("ALPHA")
    try:
        def rect(x0, y0, x1, y1, rgba):
            batch = batch_for_shader(fill, "TRIS", {"pos": [(x0, y0), (x1, y0), (x1, y1),
                                                             (x0, y0), (x1, y1), (x0, y1)]})
            fill.uniform_float("color", rgba)
            batch.draw(fill)

        def lines(points, rgba):
            batch = batch_for_shader(fill, "LINES", {"pos": points})
            fill.uniform_float("color", rgba)
            batch.draw(fill)

        def rounded(x0, y0, x1, y1, r, rgba, outline=False):
            points = rounded_outline(x0, y0, x1, y1, r)
            if outline:
                batch = batch_for_shader(fill, "LINE_LOOP", {"pos": points})
            else:
                cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
                tris = []
                for a, b in zip(points, points[1:] + points[:1]):
                    tris += [(cx, cy), a, b]
                batch = batch_for_shader(fill, "TRIS", {"pos": tris})
            fill.uniform_float("color", rgba)
            batch.draw(fill)

        # A card of the web app: #1C1C1E, round corners, a faint light rim and a soft shadow;
        # the title in a band of #2C2C2E on top (as its menus).
        header = 28 * scale
        radius = PAD_RADIUS * scale
        top = y + h + header
        for k, alpha in ((6, 0.08), (3, 0.14), (1, 0.22)):
            rounded(x - k * scale, y - k * scale - 2 * scale, x + w + k * scale,
                    top + k * scale - 2 * scale, radius + k * scale, (0.0, 0.0, 0.0, alpha))
        rounded(x, y, x + w, top, radius, (0.173, 0.173, 0.18, 1.0))  # the band (#2C2C2E)
        rounded(x, y, x + w, y + h, radius, (0.11, 0.11, 0.118, 1.0))  # the pad (#1C1C1E)
        rect(x, y + h - radius, x + w, y + h, (0.11, 0.11, 0.118, 1.0))  # square under the band
        rounded(x, y, x + w, top, radius, (1.0, 1.0, 1.0, 0.08), outline=True)
        grid = []
        for i in range(1, GRID[0]):
            gx = x + w * i / GRID[0]
            grid += [(gx, y + 6 * scale), (gx, y + h - 6 * scale)]
        for j in range(1, GRID[1]):
            gy = y + h * j / GRID[1]
            grid += [(x + 6 * scale, gy), (x + w - 6 * scale, gy)]
        lines(grid, (1.0, 1.0, 1.0, 0.09))
        px = x + w * settings.filter_cutoff
        py = y + h * settings.filter_resonance
        on = settings.use_filter and settings.filter_mix > 0
        accent = ACCENT if on else (0.56, 0.56, 0.58, 0.8)
        lines([(px, y), (px, y + h), (x, py), (x + w, py)], (*accent[:3], 0.25))
        dot = (10 if dragging else 7) * scale
        steps = 24
        ring = []
        for k in range(steps):
            a0, a1 = 2 * math.pi * k / steps, 2 * math.pi * (k + 1) / steps
            ring += [(px, py), (px + dot * math.cos(a0), py + dot * math.sin(a0)),
                     (px + dot * math.cos(a1), py + dot * math.sin(a1))]
        batch = batch_for_shader(fill, "TRIS", {"pos": ring})
        fill.uniform_float("color", accent)
        batch.draw(fill)
        if recording:
            rect(x + w - 22 * scale, y + h + 9 * scale, x + w - 12 * scale, y + h + 19 * scale,
                 (1.0, 0.26, 0.27, 1.0))

        font = 0
        blf.size(font, 13 * scale)
        blf.color(font, 0.92, 0.92, 0.92, 1.0)
        title = "Filtro · " + describe(settings)
        tw, _th = blf.dimensions(font, title)
        blf.position(font, x + (w - tw) / 2, y + h + 9 * scale, 0)
        blf.draw(font, title)
        blf.size(font, 11 * scale)
        blf.color(font, 0.6, 0.6, 0.6, 1.0)
        tw, _th = blf.dimensions(font, "Cutoff")
        blf.position(font, x + (w - tw) / 2, y + 6 * scale, 0)
        blf.draw(font, "Cutoff")
        tw, _th = blf.dimensions(font, "Risonanza")
        blf.enable(font, blf.ROTATION)
        blf.rotation(font, math.pi / 2)
        blf.position(font, x + 16 * scale, y + (h - tw) / 2, 0)
        blf.draw(font, "Risonanza")
        blf.disable(font, blf.ROTATION)
        hint = ("Trascina: Cutoff e Risonanza · Tab: tipo · R: apri il filtro · "
                "Esc / Invio: chiudi")
        if recording:
            hint = "Registrazione keyframe attiva · " + hint
        tw, _th = blf.dimensions(font, hint)
        blf.position(font, x + (w - tw) / 2, y - 18 * scale, 0)
        blf.draw(font, hint)
    finally:
        gpu.state.blend_set("NONE")


def _pad_settings():
    comp = bpy.data.objects.get(_pad.get("comp", ""))
    if comp is None or comp.type != "GREASEPENCIL":
        return None
    return props.find_layer_settings(comp.data, _pad.get("layer", ""))


def _target_area(context):
    """The 3D viewport the pad is drawn on: the one under the mouse, or the largest."""
    if context.area is not None and context.area.type == "VIEW_3D":
        return context.area
    screen = context.screen
    views = [a for a in screen.areas if a.type == "VIEW_3D"] if screen else []
    return max(views, key=lambda a: a.width * a.height) if views else None


def _window_region(area):
    for region in area.regions:
        if region.type == "WINDOW":
            return region
    return None


class GP2M_OT_filter_pad(bpy.types.Operator):
    """Suona il filtro su un pad XY (X = Cutoff, Y = Risonanza), come in GarageBand. Con la
    registrazione automatica dei keyframe accesa ogni movimento diventa un keyframe"""

    bl_idname = "gp2m.filter_pad"
    bl_label = "Pad del filtro"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _active_settings(context)[1] is not None

    def invoke(self, context, event):
        comp, layer = _active_settings(context)
        if layer is None or props.find_layer_settings(comp.data, layer.name) is None:
            return {"CANCELLED"}
        area = _target_area(context)
        region = _window_region(area) if area is not None else None
        if region is None:
            self.report({"WARNING"}, "Serve una Vista 3D per mostrare il pad")
            return {"CANCELLED"}
        if _pad.get("handle") is not None:  # one pad at a time
            bpy.types.SpaceView3D.draw_handler_remove(_pad["handle"], "WINDOW")
        _pad.clear()
        _serial[0] += 1
        self.serial = _serial[0]
        _pad.update(area=area.as_pointer(), comp=comp.name, layer=layer.name, dragging=False,
                    changed=False, recording=self._recording(context), serial=self.serial)
        _pad["handle"] = bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW",
                                                                "POST_PIXEL")
        self.area, self.region = area, region
        context.window_manager.modal_handler_add(self)
        area.tag_redraw()
        return {"RUNNING_MODAL"}

    @staticmethod
    def _recording(context):
        return bool(context.scene.tool_settings.use_keyframe_insert_auto)

    def _rect(self):
        return pad_rect(self.region.width, self.region.height, _scale())

    def _local(self, event):
        return event.mouse_x - self.region.x, event.mouse_y - self.region.y

    def _move(self, context, event):
        settings = _pad_settings()
        if settings is None:
            return False
        cutoff, resonance = pad_value(self._rect(), *self._local(event))
        record = self._recording(context)
        _pad["recording"] = record
        set_from_pad(settings, round(cutoff, 4), round(resonance, 4),
                     context.scene.frame_current if record else None)
        _pad["changed"] = True
        return True

    def _close(self, context):
        handle = _pad.pop("handle", None)
        if handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(handle, "WINDOW")
        changed = _pad.get("changed", False)
        _pad.clear()
        try:
            self.area.tag_redraw()
        except ReferenceError:
            pass
        return {"FINISHED"} if changed else {"CANCELLED"}

    def modal(self, context, event):
        if _pad.get("serial") != self.serial:
            # Another pad was opened (one at a time): this one ends without touching it
            # (FINISHED: what it changed before stays in its Undo step).
            return {"FINISHED"}
        try:
            self.region.width  # the area was closed or the screen changed
        except ReferenceError:
            return self._close(context)
        if _pad_settings() is None:
            return self._close(context)
        if event.type in {"ESC", "RET", "NUMPAD_ENTER", "RIGHTMOUSE"} and event.value == "PRESS":
            return self._close(context)
        mx, my = self._local(event)
        in_region = 0 <= mx <= self.region.width and 0 <= my <= self.region.height
        if event.type == "LEFTMOUSE":
            if event.value == "PRESS" and in_region and inside(self._rect(), mx, my, 4):
                _pad["dragging"] = True
                self._move(context, event)
                self.area.tag_redraw()
                return {"RUNNING_MODAL"}
            if event.value == "RELEASE" and _pad.get("dragging"):
                _pad["dragging"] = False
                self.area.tag_redraw()
                return {"RUNNING_MODAL"}
        if event.type in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"} and _pad.get("dragging"):
            self._move(context, event)
            self.area.tag_redraw()
            return {"RUNNING_MODAL"}
        if event.type == "TAB" and event.value == "PRESS":
            settings = _pad_settings()
            kinds = [ident for ident, _n, _d in props.FILTER_TYPE_ITEMS]
            settings.filter_type = kinds[(kinds.index(settings.filter_type) + 1) % len(kinds)]
            _pad["changed"] = True
            self.area.tag_redraw()
            return {"RUNNING_MODAL"}
        if event.type == "R" and event.value == "PRESS" and in_region:
            settings = _pad_settings()
            frame = context.scene.frame_current if self._recording(context) else None
            set_from_pad(settings, 1.0 if settings.filter_type != "HIGHPASS" else 0.0, 0.0,
                         frame)
            _pad["changed"] = True
            self.area.tag_redraw()
            return {"RUNNING_MODAL"}
        if _pad.get("recording") != self._recording(context):
            _pad["recording"] = self._recording(context)
            self.area.tag_redraw()
        return {"PASS_THROUGH"}  # Space plays, the view moves, the panels still work


def unregister():
    handle = _pad.pop("handle", None)
    if handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(handle, "WINDOW")
    _pad.clear()


classes = (GP2M_OT_filter_preset, GP2M_MT_filter_presets, GP2M_OT_filter_pad)
