# SPDX-License-Identifier: GPL-3.0-or-later
"""The computer keyboard shows Blender's shortcuts: each key that does something now is lit,
in the colour of what it does (Lenovo Legion keyboards on Windows, see legion_keyboard.py).

Nothing is written by hand here: the shortcuts are read from the key configuration in use
(Blender's, those of the add-ons and the user's changes), for the editor under the mouse, its
mode and the Ctrl/Shift/Alt held, leaving out those whose command cannot run now. While G, R
or S move something, the keys are those of the transform: X red, Y green, Z blue.
"""

import re
import sys

import bpy

from . import keyboard, legion_keyboard, prefs
from .prefs import LIGHT_FAMILIES as FAMILIES

FAST, SLOW = 0.05, 0.3  # seconds between two looks, with Blender in front and not
REFRESH = 0.5  # the same situation is read again this often: a selection changes what can run

AXES = {"X": (255, 0, 0), "Y": (0, 255, 0), "Z": (0, 40, 255)}
WHITE = (255, 255, 255)
LOW = (12, 12, 12)  # the other keys, when they are not off

# What a command does, by its name (with the name of the menu it opens, or of the property it
# switches): the first that fits.
RULES = [(family, re.compile(pattern)) for family, pattern in (
    ("MUSIC", r"^gp2m\."),
    ("OTHER", r"^(ed\.|wm\.(save|open|quit|read|search|doc|batch|toolbar)|screen\.(repeat|redo|"
              r"userpref|space_type))|copy|paste|context_menu"),
    ("MODE", r"mode_set|_mode_pie|transfer_mode|select_mode|selection_mode|tool_set_by|"
             r"group_edit|meta_toggle|workspace|space_context|tool_settings\.mesh_select"),
    ("MOVE", r"^(transform|marker\.move|node\.translate|sequencer\.slip)|[._](location|rotation|"
             r"scale)_clear|(location|rotation|scale)_apply|snap|proportional|pivot|orientation|"
             r"mirror|origin|_move$(?<!extrude_move)(?<!duplicate_move)(?<!rip_move)"),
    ("SELECT", r"(?<!view_)select|cursor3d"),
    ("VIEW", r"^view[23]d\.(view|zoom|dolly|local|navigate|toggle|clip|object_as_camera|"
             r"camera)|[._]view_|view_pie|shading|overlay|hide|reveal|localview|screen_full|"
             r"quadview|show_|space_data\.|backimage|expand|collapse|isolate|^render\."),
    ("DELETE", r"delete|remove|dissolve|erase|unlink|(?<!parent)_clear"),
    ("TIME", r"keyframe|keying|^anim\.|^marker\.|frame_(offset|jump)|time_jump|animation_|"
             r"^action\.|^graph\.|^nla\.|blank_frame|interpolat|strip_jump"),
    ("ADD", r"_add$|_add_|add_|_mt_add|duplicate|extrude|insert|_new|create|primitive|^mesh\.fill|"
            r"edge_face|link_make|subdivision_set|loopcut|inset|bevel|knife|_make|split|separate|rip_|connect"),
)]


def family(idname, about=""):
    text = f"{idname} {about}".lower()
    return next((name for name, rule in RULES if rule.search(text)), "OTHER")


# --- Which key maps -------------------------------------------------------------------------

MODES_3D = {
    "OBJECT": ("Object Mode",), "EDIT_MESH": ("Mesh",), "EDIT_CURVE": ("Curve",),
    "EDIT_SURFACE": ("Curve",), "EDIT_CURVES": ("Curves",), "EDIT_ARMATURE": ("Armature",),
    "EDIT_METABALL": ("Metaball",), "EDIT_LATTICE": ("Lattice",), "EDIT_TEXT": ("Font",),
    "EDIT_POINTCLOUD": ("Point Cloud",), "POSE": ("Pose",), "PARTICLE": ("Particle",),
    "SCULPT": ("Sculpt",), "SCULPT_CURVES": ("Sculpt Curves",),
    "PAINT_VERTEX": ("Paint Vertex Selection (Weight, Vertex)", "Vertex Paint"),
    "PAINT_WEIGHT": ("Paint Vertex Selection (Weight, Vertex)", "Weight Paint"),
    "PAINT_TEXTURE": ("Image Paint",),
    "EDIT_GREASE_PENCIL": ("Grease Pencil Edit Mode", "Grease Pencil Selection"),
    "PAINT_GREASE_PENCIL": ("Grease Pencil Draw Mode", "Grease Pencil Brush Stroke"),
    "SCULPT_GREASE_PENCIL": ("Grease Pencil Sculpt Mode", "Grease Pencil Selection"),
    "WEIGHT_GREASE_PENCIL": ("Grease Pencil Weight Paint",),
    "VERTEX_GREASE_PENCIL": ("Grease Pencil Vertex Paint", "Grease Pencil Selection"),
}
# (in the main region, in its list of channels, in the whole editor)
EDITORS = {
    "DOPESHEET_EDITOR": (("Dopesheet", "Animation"), ("Animation Channels",),
                         ("Dopesheet Generic",)),
    "GRAPH_EDITOR": (("Graph Editor", "Animation"), ("Animation Channels",),
                     ("Graph Editor Generic",)),
    "NLA_EDITOR": (("NLA Editor", "Animation"), ("NLA Tracks", "Animation Channels"),
                   ("NLA Generic",)),
    "SEQUENCE_EDITOR": (("Sequencer", "Animation"), ("Sequencer Channels",),
                        ("Video Sequence Editor",)),
    "NODE_EDITOR": (("Node Editor",), (), ("Node Generic",)),
    "IMAGE_EDITOR": (("Image",), (), ("Image Generic",)),
    "OUTLINER": (("Outliner",), (), ()),
    "PROPERTIES": (("Property Editor", "User Interface"), (), ()),
    "FILE_BROWSER": (("File Browser Main",), (), ("File Browser",)),
    "CLIP_EDITOR": (("Clip Editor",), (), ("Clip",)),
    "TEXT_EDITOR": (("Text",), (), ("Text Generic",)),
    "CONSOLE": (("Console",), (), ()),
    "INFO": (("Info",), (), ()),
    "SPREADSHEET": (("Spreadsheet Generic",), (), ()),
    "PREFERENCES": (("Preferences", "User Interface"), (), ()),
}


def key_maps(space, region, mode, kind=""):
    """The names of the key maps that count there, the first ones first. ``space`` and
    ``region`` are None outside every editor, ``kind`` is the image editor's mode or "UV"."""
    everywhere = ("Screen", "Window")
    if space is None:
        return everywhere
    main = region in ("WINDOW", "TOOLS")  # the toolbar is a few buttons over the drawing
    if space == "VIEW_3D":
        names = MODES_3D.get(mode, ()) + ("Object Non-modal",) if main else ("User Interface",)
        names += ("3D View Generic",) + (("3D View",) if main else ())
    elif space in EDITORS:
        body, channels, whole = EDITORS[space]
        if region == "PREVIEW" and space == "SEQUENCE_EDITOR":
            names = ("Preview",)
        elif main or region == "PREVIEW":
            names = body
        else:
            names = channels if region == "CHANNELS" else ("User Interface",)
        if main and space == "IMAGE_EDITOR":
            names = {"UV": ("UV Editor",), "PAINT": ("Image Paint",),
                     "MASK": ("Mask Editing",)}.get(kind, ()) + names
        names += whole
    else:
        names = ()
    return names + (("Frames",) if space != "TEXT_EDITOR" else ()) + everywhere


# --- Which keys -----------------------------------------------------------------------------

# Blender's names -> the place on the keyboard, for the keys that are the same everywhere (the
# others come from the layout in use: legion_keyboard.layout).
PLACES = {
    "ESC": "Escape", "TAB": "Tab", "RET": "Enter", "SPACE": "Space", "BACK_SPACE": "Backspace",
    "DEL": "Delete", "INSERT": "Insert", "HOME": "Home", "END": "End", "PAGE_UP": "PageUp",
    "PAGE_DOWN": "PageDown", "LEFT_ARROW": "ArrowLeft", "RIGHT_ARROW": "ArrowRight",
    "UP_ARROW": "ArrowUp", "DOWN_ARROW": "ArrowDown", "LEFT_CTRL": "ControlLeft",
    "RIGHT_CTRL": "ControlRight", "LEFT_SHIFT": "ShiftLeft", "RIGHT_SHIFT": "ShiftRight",
    "LEFT_ALT": "AltLeft", "RIGHT_ALT": "AltRight", "OSKEY": "MetaLeft",
    "NUMPAD_PERIOD": "NumpadDecimal", "NUMPAD_SLASH": "NumpadDivide",
    "NUMPAD_ASTERIX": "NumpadMultiply", "NUMPAD_MINUS": "NumpadSubtract",
    "NUMPAD_PLUS": "NumpadAdd", "NUMPAD_ENTER": "NumpadEnter",
    **{f"NUMPAD_{i}": f"Numpad{i}" for i in range(10)}, **{f"F{i}": f"F{i}" for i in range(1, 13)},
}
CTRL, SHIFT, ALT = ("LEFT_CTRL", "RIGHT_CTRL"), ("LEFT_SHIFT", "RIGHT_SHIFT"), ("LEFT_ALT",)
MODIFIERS = {*CTRL, *SHIFT, *ALT, "RIGHT_ALT", "OSKEY"}
# Keys that write, where one is writing.
WRITING = {"SPACE", "SEMI_COLON", "EQUAL", "COMMA", "MINUS", "PERIOD", "SLASH", "ACCENT_GRAVE",
           "LEFT_BRACKET", "BACK_SLASH", "RIGHT_BRACKET", "QUOTE", "GRLESS", "PLUS",
           *legion_keyboard.DIGITS, *"ABCDEFGHIJKLMNOPQRSTUVWXYZ",
           *(k for k in PLACES if k.startswith("NUMPAD_") and k != "NUMPAD_ENTER")}


def _items(names):
    maps = bpy.context.window_manager.keyconfigs.user.keymaps
    for name in names:
        km = maps.get(name)
        if km is not None:
            yield from ((km, item) for item in km.keymap_items
                        if item.active and item.map_type == "KEYBOARD"
                        and item.key_modifier == "NONE")


def _fits(item, held):
    """Does the shortcut answer with these (ctrl, shift, alt) held?"""
    if item.any:
        return True
    if item.oskey > 0 or getattr(item, "hyper", 0) > 0:
        return False
    return all(wanted < 0 or bool(wanted) == now
               for wanted, now in zip((item.ctrl, item.shift, item.alt), held))


def _runs(idname):
    """Can the command run now? (Its add-on may be broken: then the key stays lit.)"""
    module, _dot, name = idname.partition(".")
    try:
        return getattr(getattr(bpy.ops, module), name).poll()
    except Exception:  # noqa: BLE001
        return True


def _about(item):
    """The menu a shortcut opens, the property it switches, the tool it takes."""
    p = item.properties
    if p is None or not item.idname.startswith("wm."):
        return ""
    return " ".join(str(getattr(p, key, "")) for key in ("name", "data_path", "data_path_primary"))


def shortcuts(names, held, writing=False):
    """{Blender's key: family} of the shortcuts of these key maps that answer now. The
    modifiers that would lead to others are there too."""
    out, more = {}, set()
    polls = {}
    for _km, item in _items(names):
        key = item.type
        if key == "NONE" or item.value in ("NOTHING", "RELEASE") or not item.idname:
            continue
        if writing and key in WRITING and not (item.ctrl > 0 or item.alt > 0):
            continue
        fits = _fits(item, held)
        if fits and key in out:
            continue
        if item.idname not in polls:
            polls[item.idname] = _runs(item.idname)
        if not polls[item.idname]:
            continue
        if fits:
            out[key] = family(item.idname, _about(item))
        else:
            more.update(keys for keys, wanted, now in zip(
                (CTRL, SHIFT, ALT), (item.ctrl, item.shift, item.alt), held) if wanted > 0 and not now)
    return out, more


# --- While a command is running ---------------------------------------------------------------

MODAL_MAPS = (
    (r"^TRANSFORM_OT_", "Transform Modal Map"),
    (r"^MESH_OT_knife_tool$", "Knife Tool Modal Map"),
    (r"^MESH_OT_bevel$", "Bevel Modal Map"),
    (r"^VIEW3D_OT_walk$", "View3D Walk Modal"),
    (r"^VIEW3D_OT_fly$", "View3D Fly Modal"),
    (r"^VIEW3D_OT_select_circle$", "View3D Gesture Circle"),
    (r"^GREASE_PENCIL_OT_primitive_", "Primitive Tool Modal Map"),
    (r"^GREASE_PENCIL_OT_interpolate$", "Interpolate Tool Modal Map"),
    (r"^SCULPT_OT_expand$", "Sculpt Expand Modal"),
)
MODAL_RULES = [(family, re.compile(pattern)) for family, pattern in (
    ("OTHER", r"^(CONFIRM|APPLY|CANCEL|SELECT|DESELECT|NOP)$"),
    ("MOVE", r"TRANSLATE|ROTATE|RESIZE|TRACKBALL|SLIDE|FORWARD|BACKWARD|LEFT|RIGHT|UP$|DOWN$|"
             r"MOVE|JUMP|TELEPORT|OFFSET"),
    ("SELECT", r"SNAP|CONS|PLANE|PRECISION|MIDPOINT|FAST|SLOW|ANGLE"),
)]
# Of the transform, what counts in one editor only.
ONLY_IN = (("STRIP_", "SEQUENCE_EDITOR"), ("NODE_", "NODE_EDITOR"), ("INSERTOFS", "NODE_EDITOR"),
           ("AXIS_Z", "VIEW_3D"), ("PLANE_", "VIEW_3D"))


def running(names):
    """What is running, of what has keys of its own: "keyboard", "perform", "grab", the
    name of a modal key map, or None. ``names``: the operators, macros opened."""
    for name in names:
        if name.startswith("GP2M_OT_"):
            mine = {"GP2M_OT_play_keyboard": "keyboard", "GP2M_OT_perform_fx": "perform",
                    "GP2M_OT_rig_grab": "grab", "GP2M_OT_rig_drag": "grab"}.get(name)
            if mine:
                return mine
        for pattern, modal in MODAL_MAPS:
            if re.search(pattern, name):
                return modal
    return None


def axis(value):
    """The axis of a modal shortcut (AXIS_X, PLANE_X, X_AXIS), or None."""
    found = re.search(r"(?:^|_)([XYZ])(?:_|$)", value)
    return found.group(1) if found else None


def modal_keys(name, space, held):
    """{Blender's key: family, or a colour} of a running command."""
    out = {}
    for _km, item in _items((name,)):
        value = item.propvalue
        if item.type in out or item.value == "RELEASE" or not value or not _fits(item, held) or any(
                value.startswith(start) and space != only for start, only in ONLY_IN):
            continue
        letter = axis(value)
        out[item.type] = AXES[letter] if letter else next(
            (f for f, rule in MODAL_RULES if rule.search(value)), "MODE")
    if name == "Transform Modal Map" and not (held[0] or held[2]):  # how much, in numbers
        for key in (*legion_keyboard.DIGITS, "MINUS", "PERIOD", "NUMPAD_PERIOD", "NUMPAD_MINUS",
                    "BACK_SPACE", *(f"NUMPAD_{i}" for i in range(10))):
            out.setdefault(key, "OTHER")
    return out


def dim(color, amount=0.2):
    return tuple(round(c * amount) for c in color)


# The keys after L, where they are: "Suona con la tastiera" reads what they write, and their
# names change with the layout (keyboard.key_of).
AFTER_L = {"SEMI_COLON": "Semicolon", "QUOTE": "Quote", "RIGHT_BRACKET": "BracketRight",
           "BACK_SLASH": "Backslash"}


def play_keys(color, sustain, metronome, rhythm):
    """The computer keyboard as an instrument: as on a piano, the black keys low."""
    out = {"SPACE": "TIME", "ESC": "OTHER", "TAB": WHITE if sustain else "OTHER",
           "M": WHITE if metronome else "OTHER", "R": "DELETE", "Z": "SELECT", "X": "SELECT"}
    if rhythm:
        notes = dict.fromkeys((*keyboard.LANE_KEYS, *keyboard.LANE_PAD), color)
    else:
        out.update(dict.fromkeys(keyboard.OCTAVES, "SELECT"))
        notes = {key: dim(color) if note % 12 in (1, 3, 6, 8, 10) else color
                 for key, note in keyboard.KEYMAP.items()}
    out.update((AFTER_L.get(key, key), what) for key, what in notes.items())
    return out


# --- The situation ----------------------------------------------------------------------------

def _window(windows, width, height, left):
    """Blender does not say which of its windows is in front: the one of that size, there."""
    return min(windows, key=lambda w: abs(w.width - width) + abs(w.height - height)
               + abs(w.x - left))


def under(window, x, y):
    """(area, region) at a point of the window; the main region counts last, the others
    are drawn over it."""
    def holds(part):
        return part.width > 1 and part.height > 1 and \
            part.x <= x < part.x + part.width and part.y <= y < part.y + part.height
    for area in (*getattr(window, "global_areas", ()), *window.screen.areas):
        if holds(area):
            regions = [r for r in area.regions if holds(r)]
            regions.sort(key=lambda r: r.type == "WINDOW")
            return area, (regions[0] if regions else None)
    return None, None


def situation(window, x, y):
    """(area, region, names of the running operators)."""
    area, region = under(window, x, y)
    names = []
    for op in window.modal_operators:
        names.append(op.bl_idname)
        names.extend(part.bl_idname for part in op.macros)
    return area, region, names


def keys_now(window, area, region, names, held):
    """{Blender's key: family or colour} for this situation."""
    context = bpy.context
    override = {"window": window}
    if area is not None and region is not None:
        override.update(area=area, region=region)
    with context.temp_override(**override):
        space = area.type if area is not None else None
        what = running(names)
        if what == "keyboard":
            return _play_keys_now(context)
        if what == "perform":
            from . import perform
            return {**dict.fromkeys((*perform.NUMPAD, *perform.NUMPAD.values()), "MUSIC"),
                    "ESC": "OTHER", "RET": "OTHER", "SPACE": "TIME"}
        if what == "grab":
            return dict.fromkeys(("ESC", "RET", "NUMPAD_ENTER", *CTRL), "OTHER")
        if what is not None:
            return modal_keys(what, space, held)
        mode, kind, writing = context.mode, "", False
        data = area.spaces.active if area is not None else None
        if space == "IMAGE_EDITOR":
            kind = "UV" if area.ui_type == "UV" and mode == "EDIT_MESH" else data.ui_mode
        elif space == "TEXT_EDITOR":
            writing = data.text is not None
        elif space == "CONSOLE" or (space == "VIEW_3D" and mode == "EDIT_TEXT"):
            writing = True
        maps = key_maps(space, region.type if region is not None else None, mode, kind)
        out, more = shortcuts(maps, held, writing)
        for keys in more:  # held down they lead to other shortcuts
            for key in keys:
                out.setdefault(key, dim(color_of("OTHER"), 0.5))
        for keys, now in zip((CTRL, SHIFT, ALT), held):
            if now:
                out.update(dict.fromkeys(keys, WHITE))
        return out


def _play_keys_now(context):
    from . import beat
    from .operators import active_composition
    comp = active_composition(context)
    p = prefs.get_prefs()
    return play_keys(color_of("MUSIC"), bool(getattr(p, "sustain_latch", False)),
                     bool(getattr(p, "metronome", False)), comp is not None and beat.is_beat(comp.gp2m))


def color_of(name):
    value = getattr(prefs.get_prefs(), "light_" + name.lower(), None)
    if value is None:
        value = next(color for ident, _label, color in FAMILIES if ident == name)
    return tuple(min(max(round(c * 255), 0), 255) for c in value)


def frame(keys, layout):
    """{place on the keyboard: (r, g, b)} for :meth:`legion_keyboard.Lights.show`."""
    out, colors = {}, {}
    for key, what in keys.items():
        place = key if key in legion_keyboard.CODES else PLACES.get(key) or layout.get(key)
        if place is None:
            continue
        if isinstance(what, str):
            if what not in colors:
                colors[what] = color_of(what)
            what = colors[what]
        out[place] = what
    return out


# --- The timer --------------------------------------------------------------------------------

_lights = [None]
_last = {"key": None, "time": 0.0, "error": None}


def possible():
    """Has this computer keyboards that the add-on could light?"""
    return sys.platform == "win32"


STATUS = {
    "SEARCH": ("Cerco la tastiera…", "TIME"),
    "MISSING": ("Nessuna tastiera Lenovo Legion con una luce per tasto", "ERROR"),
    "IDLE": ("Tastiera trovata", "CHECKMARK"),
    "OK": ("Tastiera trovata, luci accese", "CHECKMARK"),
    "TURN": ("Le luci le sta usando Doodle.exe", "ERROR"),
    "SILENT": ("La tastiera non risponde: riprovo tra poco", "ERROR"),
    "OFF": ("Le luci della tastiera sono spente: accendile con Fn + Spazio", "ERROR"),
    "UNKNOWN": ("Il profilo di luci in uso non è riconosciuto: cambialo con Fn + Spazio", "ERROR"),
    "SAVE": ("Windows non lascia salvare il profilo di luci di adesso", "ERROR"),
}


def status():
    """(what is happening, icon), for the Preferences."""
    if _last["error"]:
        return "Qualcosa non ha funzionato: copia i dettagli", "ERROR"
    return STATUS[_lights[0].status if _lights[0] is not None else "SEARCH"]


def details():
    """What to send to find out why the keyboard stays as it is."""
    import platform
    lights = _lights[0]
    lines = [f"Doodle Music, luci della tastiera: {status()[0]}",
             f"Blender {bpy.app.version_string}, {platform.platform()}",
             f"errore: {_last['error']}"]
    if lights is not None:
        system = lights.system
        lines += [f"stato: {lights.status}, trovata: {lights.there}, profilo: {lights._on}, "
                  f"tasti: {len(lights._keys)}, in primo piano: {system.front()}",
                  *(system.found or ["nessun controller 048D:C9xx"])]
        if system.profile:
            lines.append(f"profilo letto: {system.profile}")
    return "\n".join(lines)


def _look(lights):
    p = prefs.get_prefs()
    if not getattr(p, "key_lights", True):
        lights.show(None)
        return 1.0
    system = lights.system
    mouse = system.mouse()
    windows = bpy.context.window_manager.windows
    if mouse is None or not windows:
        _last["key"] = None
        return SLOW  # legion_keyboard gives the keyboard back by itself
    x, y, *where = mouse
    window = _window(windows, *where)
    area, region, names = situation(window, x, y)
    held = system.held()
    key = (window.as_pointer(), area and area.as_pointer(), region and region.type, tuple(names), held)
    now = lights.clock()
    if key == _last["key"] and now - _last["time"] < REFRESH:
        return FAST
    _last.update(key=key, time=now)
    rest = LOW if getattr(p, "key_lights_rest", "OFF") == "LOW" else (0, 0, 0)
    lights.show(frame(keys_now(window, area, region, names, held), system.layout()), rest)
    return FAST


def _tick():
    lights = _lights[0]
    if lights is None or lights.there is False:
        return None
    if lights.there is None:
        return SLOW
    try:
        wait = _look(lights)
        _last["error"] = None
        return wait
    except Exception as error:  # noqa: BLE001 - never stop the timer, say it once
        if repr(error) != _last["error"]:
            _last["error"] = repr(error)
            print(f"[Doodle Music] key lights failed: {error!r}")
        return 1.0


def register():
    bpy.utils.register_class(GP2M_OT_key_lights_search)
    bpy.utils.register_class(GP2M_OT_key_lights_details)
    _start()


def _start():
    if not possible() or bpy.app.background:
        return
    _last.update(key=None, error=None)
    try:
        lights = legion_keyboard.Lights(legion_keyboard.Windows())
    except Exception as error:  # noqa: BLE001 - the add-on works without
        _last["error"] = repr(error)
        print(f"[Doodle Music] key lights: {error!r}")
        return
    _lights[0] = lights
    lights.start()
    bpy.app.timers.register(_tick, first_interval=SLOW, persistent=True)


def unregister():
    _stop()
    bpy.utils.unregister_class(GP2M_OT_key_lights_details)
    bpy.utils.unregister_class(GP2M_OT_key_lights_search)


def _stop():
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    lights, _lights[0] = _lights[0], None
    if lights is not None:
        lights.finish()  # the keyboard gets its own lights back


class GP2M_OT_key_lights_search(bpy.types.Operator):
    """Cerca di nuovo la tastiera e ricomincia ad accenderla"""

    bl_idname = "gp2m.key_lights_search"
    bl_label = "Cerca di nuovo"
    bl_options = {"INTERNAL"}

    def execute(self, _context):
        _stop()
        _start()
        return {"FINISHED"}


class GP2M_OT_key_lights_details(bpy.types.Operator):
    """Copia negli appunti che cosa vede l'add-on della tastiera, da mandare a chi ti aiuta"""

    bl_idname = "gp2m.key_lights_details"
    bl_label = "Copia i dettagli"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        context.window_manager.clipboard = details()
        self.report({"INFO"}, "Dettagli copiati")
        return {"FINISHED"}


def draw(layout, p):
    """The section of the Preferences: the colours are the legend too."""
    text, icon = status()
    layout.label(text=text, icon=icon)
    row = layout.row()
    row.operator("gp2m.key_lights_search", icon="FILE_REFRESH")
    row.operator("gp2m.key_lights_details", icon="COPYDOWN")
    layout.prop(p, "key_lights")
    col = layout.column()
    col.active = p.key_lights
    col.prop(p, "key_lights_rest")
    for ident, _label, _color in FAMILIES:
        col.prop(p, "light_" + ident.lower())
