# SPDX-License-Identifier: GPL-3.0-or-later
"""Colors of the board, the playhead and the rig, taken from the Blender theme.

The board reads like Blender's own timing editors: background, grid and text of the
Dope Sheet, the playhead and the out-of-range shade of the animation theme
(*Preferences → Themes → Common → Animation*), the C lines in the selected keyframe
color. The rig handles follow Frame by Plane: light handles with a dark rim that turn
to the Active Object color under the mouse and while dragged.

Grease Pencil materials are in scene linear color while the theme is sRGB, so theme
colors are converted (they match exactly with the *Standard* view transform).
A slow timer notices a theme change and recolors the board materials in place.
"""

import bpy

# Fallbacks: Blender 5.3's default theme.
DEFAULTS = {
    "back": (0.188, 0.188, 0.188),
    "grid": (0.086, 0.086, 0.086),
    "text": (0.651, 0.651, 0.651),
    "text_hi": (1.0, 1.0, 1.0),
    "playhead": (0.278, 0.447, 0.702),
    "scene_range": (0.0, 0.0, 0.0, 0.502),
    "keyframe_selected": (1.0, 0.745, 0.2),
    "object_active": (1.0, 0.627, 0.157),
}

HANDLE_COLOR = (0.96, 0.96, 0.96)  # Frame by Plane's handle white
HANDLE_RIM = (0.0, 0.0, 0.0, 0.45)
GLYPH_COLOR = (0.13, 0.13, 0.14)


def _get(owner, attr, default):
    try:
        value = tuple(getattr(owner, attr))
    except (AttributeError, TypeError, ReferenceError):
        return default
    return value if len(value) >= 3 else default


def colors(context=None):
    """The theme colors used by the add-on, sRGB, with Blender's defaults as fallback."""
    out = dict(DEFAULTS)
    try:
        theme = (context or bpy.context).preferences.themes[0]
    except (AttributeError, IndexError, TypeError):
        return out
    dope = getattr(theme, "dopesheet_editor", None)
    space = getattr(dope, "space", None)
    anim = getattr(getattr(theme, "common", None), "anim", None)
    out["back"] = _get(space, "back", out["back"])
    out["grid"] = _get(dope, "grid", out["grid"])
    out["text"] = _get(space, "text", out["text"])
    out["text_hi"] = _get(space, "text_hi", out["text_hi"])
    out["playhead"] = _get(anim, "playhead", out["playhead"])
    out["scene_range"] = _get(anim, "scene_strip_range", out["scene_range"])
    out["keyframe_selected"] = _get(anim, "keyframe_selected", out["keyframe_selected"])
    out["object_active"] = _get(getattr(theme, "view_3d", None), "object_active",
                                out["object_active"])
    return out


def to_linear(c):
    def one(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return tuple(one(float(v)) for v in c[:3])


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a[:3], b[:3]))


def rgba(c, alpha=1.0):
    """Linear RGBA of an sRGB theme color."""
    return (*to_linear(c), alpha)


def hex_srgb(code):
    code = code.lstrip("#")
    return tuple(int(code[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


# The board, sRGB: the dark colors of the web app (Disegna and Modifica MIDI), so a
# composition looks the same in Blender and in the browser. The window is the web's
# black ground, keyboard and grid its #1C1C1E cards, the keys those of its keyboard.
# (Earlier versions had the grey colors of the Figma design "Tavola".)
DESIGN = {
    "window": hex_srgb("000000"), "window_rim": hex_srgb("1F1F21"),
    "tab": hex_srgb("000000"),
    "white_key": hex_srgb("363638"), "white_key_rim": hex_srgb("1C1C1E"),
    "black_key": hex_srgb("0C0C0E"), "black_key_rim": hex_srgb("0C0C0E"),
    "dot": hex_srgb("8E8E93"), "key_text": hex_srgb("8E8E93"),
    "white_row": hex_srgb("1C1C1E"), "black_row": hex_srgb("242426"),
    "frame": hex_srgb("2C2C2E"),
    "playhead": hex_srgb("0091FF"),
    "grip_dot": hex_srgb("D9D9D9"),
    # Composizione Bit
    "lane": hex_srgb("242426"), "lane_alt": hex_srgb("1C1C1E"),
    "lane_rim": hex_srgb("2A2A2C"), "panel": hex_srgb("1C1C1E"),
    "mask_rim": hex_srgb("2C2C2E"), "lane_text": hex_srgb("8E8E93"),
}
WHITE = (1.0, 1.0, 1.0)
# The lines of the grid, white over the rows as in the web app (--grid-c, --grid-bar, --grid-beat)
OCTAVE_ALPHA, SECOND_ALPHA, BEAT_ALPHA = 0.12, 0.16, 0.06


def board_palette(context=None):
    """name: (stroke RGBA or None, fill RGBA or None) of the board materials, linear.

    The dark colors of the web app (whatever the Blender theme)."""
    d = DESIGN
    return {
        "GP2M Finestra": (rgba(d["window_rim"]), rgba(d["window"])),
        "GP2M Riga bianca": (None, rgba(d["white_row"])),
        "GP2M Banda tasti neri": (None, rgba(d["black_row"])),
        "GP2M Linea ottava": (rgba(WHITE, OCTAVE_ALPHA), None),
        "GP2M Bordo": (rgba(d["frame"]), None),
        "GP2M Linea secondo": (rgba(WHITE, SECOND_ALPHA), None),
        "GP2M Linea battito": (rgba(WHITE, BEAT_ALPHA), None),
        "GP2M Tasto bianco": (rgba(d["white_key_rim"]), rgba(d["white_key"])),
        "GP2M Tasto nero": (rgba(d["black_key_rim"]), rgba(d["black_key"])),
        "GP2M Pallino Do": (rgba(d["dot"]), rgba(d["dot"])),
        "GP2M Etichetta tasti": (None, rgba(d["key_text"])),
        "GP2M Etichetta tasti neri": (None, rgba(d["key_text"])),
        "GP2M Testina": (rgba(d["playhead"]), None),
        "GP2M Fuori anteprima": (None, (0.0, 0.0, 0.0, 0.65)),
        "GP2M Presa": (None, (0.0, 0.0, 0.0, 0.0)),
        "GP2M Linguetta": (rgba(d["window_rim"]), rgba(d["tab"])),
        "GP2M Puntino grip": (None, rgba(mix(d["tab"], d["grip_dot"], 0.3))),
        # Composizione Bit
        "GP2M Fondo corsie": (rgba(d["mask_rim"]), rgba(d["panel"])),
        "GP2M Corsia": (None, rgba(d["lane"])),
        "GP2M Corsia alterna": (None, rgba(d["lane_alt"])),
        "GP2M Bordo corsia": (rgba(d["lane_rim"]), None),
        "GP2M Etichetta corsia": (None, rgba(d["lane_text"])),
        # Key changes (Cambi di tonalità): a line where the key changes and its name
        "GP2M Linea cambio": (rgba((1.0, 1.0, 1.0), 0.3), None),
        "GP2M Etichetta cambio": (None, rgba((1.0, 1.0, 1.0), 0.6)),
        # Texts and playhead box of the board (filled strokes of the grid object)
        "GP2M Nome composizione": (None, rgba((0.922, 0.922, 0.961), 0.6)),
        "GP2M Cursore": (rgba(d["playhead"]), rgba(d["playhead"])),
        "GP2M Numero cursore": (None, rgba((1.0, 1.0, 1.0), 0.9)),
    }


def handle_colors(context=None):
    """sRGB colors of the rig gizmos (gizmos draw in display space): the tabs of the
    Figma design, the theme's Active Object color on the box under the mouse."""
    t = colors(context)
    accent = t["object_active"][:3]
    d = DESIGN
    return {
        "tab": d["tab"],
        "tab_rim": d["window_rim"],
        "grip_dot": d["grip_dot"],
        "hover_rim": mix((1.0, 1.0, 1.0), accent, 0.7),
        "active": accent,
        "playhead": d["playhead"],
        "text": (1.0, 1.0, 1.0),
    }


# --- Following the theme ----------------------------------------------------------------

_signature = [None]
POLL = 1.0  # seconds


def signature(context=None):
    return tuple(round(v, 4) for c in colors(context).values() for v in c)


def apply_to_materials(force=False):
    """Recolor the board materials if the theme changed. True when something changed."""
    sig = signature()
    if sig == _signature[0] and not force:
        return False
    _signature[0] = sig
    from . import board
    changed = False
    for name, (stroke, fill) in board_palette().items():
        material = bpy.data.materials.get(name)
        if material is None or material.grease_pencil is None:
            continue
        style = material.grease_pencil
        for attr, value in (("color", stroke), ("fill_color", fill)):
            if value is None:
                continue
            if any(abs(a - b) > 1e-5 for a, b in zip(getattr(style, attr), value)):
                setattr(style, attr, value)
                changed = True
    if changed:
        board.tag_redraw_views()
    return changed


def _tick():
    try:
        apply_to_materials()
    except Exception as error:  # never stop the timer
        print(f"[Doodle Music] theme colors failed: {error!r}")
    return POLL


def register():
    _signature[0] = None
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=POLL, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
