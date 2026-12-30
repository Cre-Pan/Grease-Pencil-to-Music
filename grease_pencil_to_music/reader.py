# SPDX-License-Identifier: GPL-3.0-or-later
"""Read Grease Pencil v3 strokes into NumPy arrays.

Hidden layers and hidden materials are muted: they are not read at all.
Modifiers and shader effects are ignored (the original data is read).
"""

from dataclasses import dataclass, field

import bpy
import numpy as np

from .board import is_board_layer, is_hidden, layer_instruments
from .props import layer_silent, layer_volume
from .interpret import StrokeData, nearest_color, stroke_paint
from . import synth

FREE, EXACT = "gp2m_free", "gp2m_exact"  # per stroke: off the grid, its own key (StrokeData)

_DTYPES = {"INT": np.int32, "BOOLEAN": bool, "INT8": np.int8}


@dataclass
class LayerRead:
    name: str
    opacity: float
    strokes: list = field(default_factory=list)
    keyframes: int = 0


def _attribute(drawing, name, count, width=1, default=0.0):
    attr = drawing.attributes.get(name)
    shape = (count, width) if width > 1 else (count,)
    if attr is None or count == 0:
        return np.full(shape, default, dtype=np.float32)
    dtype = _DTYPES.get(attr.data_type, np.float32)
    data_field = {"FLOAT_VECTOR": "vector", "FLOAT_COLOR": "color"}.get(attr.data_type, "value")
    out = np.empty(count * width, dtype=dtype)
    attr.data.foreach_get(data_field, out)
    return out.reshape(shape)


def drawing_at(layer, frame_number):
    """The drawing shown at ``frame_number`` (or the first one before any key)."""
    frames = list(layer.frames)
    if not frames:
        return None
    before = [f for f in frames if f.frame_number <= frame_number]
    frame = (max(before, key=lambda f: f.frame_number) if before
             else min(frames, key=lambda f: f.frame_number))
    return frame.drawing


def material_instrument(material):
    if material is None:
        return synth.DEFAULT_INSTRUMENT
    ident = getattr(material, "gp2m_instrument", synth.DEFAULT_INSTRUMENT)
    if ident == "SAMPLE":
        from . import samples
        return samples.instrument_key(material)
    if ident == "LIBRARY":
        from . import samples
        return samples.library_key(material)
    return ident


def material_gain(material):
    return float(getattr(material, "gp2m_volume", 1.0)) if material is not None else 1.0


FX_FIELDS = ("delay_mix", "delay_beats", "delay_feedback", "reverb_mix", "reverb_size", "lofi")


def material_fx(material, timing=None):
    """Instrument effects as a tuple, or None when they are all off.

    With ``timing`` (``(first frame, seconds, fps)``, see engine.fx_timing) the
    parameters with keyframes or F-Curve modifiers are an :class:`effects.Automation`
    (their value for every moment of the sound) instead of a number."""
    fx = getattr(material, "gp2m_fx", None) if material is not None else None
    if fx is None:
        return None
    if timing is not None:
        key = (material.as_pointer(), tuple(timing))
        if key not in _fx_memo:  # read once per read_composition (every drawing uses it)
            _fx_memo[key] = _animated_material_fx(fx, timing)
        found = _fx_memo[key]
        if found is not False:
            return found
    off = {amount for amount, gate in _GATES if not getattr(fx, gate, True)}
    values = {name: 0.0 if name in off else round(float(getattr(fx, name)), 4)
              for name in FX_FIELDS}
    if values["delay_mix"] <= 0 and values["reverb_mix"] <= 0 and values["lofi"] <= 0:
        return None
    return tuple(values[name] for name in FX_FIELDS)


# The checkbox of each instrument effect (props.INSTRUMENT_FX_GATES): off, it is silent.
_GATES = (("delay_mix", "use_echo"), ("reverb_mix", "use_reverb"), ("lofi", "use_lofi"))


_fx_memo = {}  # (material pointer, timing) -> tuple, None, or False (not animated)


def _animated_material_fx(fx, timing):
    """:func:`material_fx` of effects with F-Curves, or False when none has one."""
    from . import animix, effects
    if not animix.fx_animated(fx):
        return False
    values = animix.fx_values(fx, timing, gates=True)
    if all(effects.peak(values[name]) <= 0 for name in ("delay_mix", "reverb_mix", "lofi")):
        return None
    return tuple(values[name] if effects.is_automated(values[name])
                 else round(values[name], 4) for name in FX_FIELDS)


def material_color(material):
    """Linear RGB of a material's stroke color (the swatch beside the instrument)."""
    style = getattr(material, "grease_pencil", None) if material is not None else None
    if style is None:
        return (1.0, 1.0, 1.0)
    return tuple(float(c) for c in style.color[:3])


def paint_palette(obj, layer_name):
    """``[(linear RGB, material slot)]`` of a layer's instruments, for "Colore ->
    strumento" (Preferences > Vertex color > Strumento)."""
    return [(material_color(material), index)
            for index, material in layer_instruments(obj, layer_name)]


def paints_instruments():
    from .prefs import get_prefs
    return getattr(get_prefs(), "map_vertex_color", "NONE") == "INSTRUMENT"


def material_muted(material):
    return bool(material is not None and material.grease_pencil is not None
                and material.grease_pencil.hide)


def read_drawing(drawing, materials, layer_name, matrix=None, radius_divisors=None,
                 fx_timing=None, palette=None):
    """Return the audible strokes of one drawing as :class:`StrokeData`.

    ``fx_timing``: see :func:`material_fx` (animated instrument effects).
    ``palette``: :func:`paint_palette` of the layer when the vertex color picks the
    instrument: a painted stroke plays the instrument with the nearest color."""
    curves = len(drawing.strokes)
    if curves == 0:
        return []  # an empty drawing reports one offset but cannot read it
    offsets = np.empty(curves + 1, dtype=np.int32)
    drawing.curve_offsets.foreach_get("value", offsets)
    points = int(offsets[-1])
    if points == 0:
        return []

    position = _attribute(drawing, "position", points, 3)
    if matrix is not None:
        m = np.asarray(matrix, dtype=np.float64)
        if not np.allclose(m, np.eye(4)):
            position = position @ m[:3, :3].T + m[:3, 3]
    radius = _attribute(drawing, "radius", points, default=0.01)
    if radius_divisors:  # undo the "volume visible" Thickness modifiers
        index_of_point = np.repeat(
            _attribute(drawing, "material_index", curves, default=0).astype(np.int64),
            np.diff(offsets))
        for slot, factor in radius_divisors.items():
            radius = np.where(index_of_point == slot, radius / factor, radius)
    opacity = _attribute(drawing, "opacity", points, default=1.0)
    has_color = drawing.attributes.get("vertex_color") is not None
    color = _attribute(drawing, "vertex_color", points, 4) if has_color else None
    material_index = _attribute(drawing, "material_index", curves, default=0).astype(np.int64)
    softness = _attribute(drawing, "softness", curves, default=0.0)
    fill_id = _attribute(drawing, "fill_id", curves, default=0).astype(np.int64)
    cyclic = _attribute(drawing, "cyclic", curves, default=0).astype(bool)
    free = _attribute(drawing, FREE, curves, default=0).astype(bool)
    exact = _attribute(drawing, EXACT, curves, default=0).astype(bool)
    has_time = drawing.attributes.get("delta_time") is not None  # drawing speed
    times = _attribute(drawing, "delta_time", points) if has_time else None

    strokes = []
    per_material = {}  # material slot -> (instrument, gain, fx), or None when muted
    for i in range(curves):
        a, b = int(offsets[i]), int(offsets[i + 1])
        if b <= a:
            continue
        idx = int(material_index[i])
        if palette and color is not None:
            paint = stroke_paint(color[a:b])
            if paint is not None:
                idx = palette[nearest_color(paint, [rgb for rgb, _slot in palette])][1]
        if idx not in per_material:
            material = materials[idx] if 0 <= idx < len(materials) else None
            per_material[idx] = None if material_muted(material) else (
                material_instrument(material), material_gain(material),
                material_fx(material, fx_timing))
        found = per_material[idx]
        if found is None:
            continue
        instrument, gain, fx = found
        strokes.append(StrokeData(
            x=position[a:b, 0].astype(np.float64),
            z=position[a:b, 2].astype(np.float64),
            radius=radius[a:b].astype(np.float64),
            opacity=opacity[a:b].astype(np.float64),
            color=None if color is None else color[a:b].astype(np.float64),
            softness=float(softness[i]),
            instrument=instrument,
            layer=layer_name,
            gain=gain,
            fx=fx,
            filled=bool(fill_id[i] != 0) and b - a >= 3,
            cyclic=bool(cyclic[i]),
            times=None if times is None else times[a:b].astype(np.float64),
            free=bool(free[i]),
            exact=bool(exact[i]),
        ))
    return strokes


def audible_layers(gp):
    """The user layers that are heard: visible, not muted, not silenced by a Solo."""
    return [layer for layer in gp.layers
            if not (is_hidden(layer) or is_board_layer(layer) or layer_silent(gp, layer.name))]


def read_composition(obj, frame_number, use_modifiers=False, depsgraph=None, only=None,
                     fx_timing=None):
    """Read every visible user layer of a composition object.

    With ``use_modifiers`` the evaluated strokes (after modifiers such as
    Noise or Array) of the current frame are read instead of the originals.
    ``only``: a set of layer names to read (the others are skipped).
    ``fx_timing``: read the instrument effects that change in time (:func:`material_fx`).
    """
    materials = [slot.material for slot in obj.material_slots]
    _fx_memo.clear()
    gp = obj.data
    divisors = None
    if use_modifiers:
        depsgraph = depsgraph or bpy.context.evaluated_depsgraph_get()
        gp = obj.evaluated_get(depsgraph).data
        from .feedback import radius_divisors
        divisors = radius_divisors(obj)
    result = []
    paint = paints_instruments()
    for layer in gp.layers:
        if is_hidden(layer) or is_board_layer(layer) or layer_silent(obj.data, layer.name):
            continue
        if only is not None and layer.name not in only:
            continue
        read = LayerRead(name=layer.name, opacity=layer_volume(obj.data, layer),
                         keyframes=len(layer.frames))
        if use_modifiers:
            frame = layer.current_frame()
            drawing = frame.drawing if frame is not None else None
        else:
            drawing = drawing_at(layer, frame_number)
        if drawing is not None:
            read.strokes = read_drawing(drawing, materials, layer.name,
                                        _board_space(obj, layer.matrix_local), divisors,
                                        fx_timing,
                                        paint_palette(obj, layer.name) if paint else None)
        result.append(read)
    return result


def _board_space(obj, matrix_local):
    """The layer's matrix followed by object local -> board coordinates (the origin
    of the object is on the dot of C4, the board starts at its corner)."""
    from .board import origin
    ox, oz = origin(obj.gp2m)
    if abs(ox) < 1e-12 and abs(oz) < 1e-12:
        return matrix_local
    import mathutils
    return mathutils.Matrix.Translation((ox, 0.0, oz)) @ matrix_local


def has_unsupported_stack(obj):
    """True when user modifiers or shader effects are present (not heard by default)."""
    from .feedback import user_modifiers
    return bool(user_modifiers(obj) or len(getattr(obj, "shader_effects", ())))


_FINGERPRINT_ATTRIBUTES = ("position", "radius", "opacity", "vertex_color", "material_index",
                           "softness", "fill_id", "cyclic", "delta_time", FREE, EXACT)


def drawing_fingerprint(drawing, matrix=None):
    """A short digest of everything :func:`read_drawing` reads from a drawing (points,
    thickness, colours, materials...), without building the strokes: cheap enough to
    tell, before a partial render, whether a layer was edited."""
    import hashlib
    h = hashlib.blake2b(digest_size=16)
    if matrix is not None:
        h.update(np.asarray(matrix, dtype=np.float32).tobytes())
    if drawing is None:
        return h.hexdigest()
    curves = len(drawing.strokes)
    h.update(str(curves).encode())
    if curves == 0:
        return h.hexdigest()
    offsets = np.empty(curves + 1, dtype=np.int32)
    drawing.curve_offsets.foreach_get("value", offsets)
    h.update(offsets.tobytes())
    points = int(offsets[-1])
    for name in _FINGERPRINT_ATTRIBUTES:
        attr = drawing.attributes.get(name)
        if attr is None:
            h.update(b"-")
            continue
        count = points if attr.domain == "POINT" else curves
        width = {"FLOAT_VECTOR": 3, "FLOAT_COLOR": 4}.get(attr.data_type, 1)
        h.update(name.encode())
        h.update(_attribute(drawing, name, count, width).tobytes())
    return h.hexdigest()


def layer_fingerprints(obj, frame_number, use_modifiers=False, depsgraph=None):
    """``{layer name: fingerprint}`` of the audible layers, read as
    :func:`read_composition` would read them."""
    gp = obj.data
    if use_modifiers:
        depsgraph = depsgraph or bpy.context.evaluated_depsgraph_get()
        gp = obj.evaluated_get(depsgraph).data
    out = {}
    for layer in gp.layers:
        if is_hidden(layer) or is_board_layer(layer) or layer_silent(obj.data, layer.name):
            continue
        if use_modifiers:
            frame = layer.current_frame()
            drawing = frame.drawing if frame is not None else None
        else:
            drawing = drawing_at(layer, frame_number)
        out[layer.name] = drawing_fingerprint(drawing, layer.matrix_local)
    return out
