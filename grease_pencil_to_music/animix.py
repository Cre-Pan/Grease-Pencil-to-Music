# SPDX-License-Identifier: GPL-3.0-or-later
"""Volume and pan of the layers animated in time.

A layer's volume (its opacity, and the *Volume clip* of the layer and of its
groups) and its pan can have keyframes, and F-Curve modifiers on them in the
Graph Editor (Noise, a Generator or Built-in Function wave, Cycles...). Blender
only writes the value of the current frame into those properties: the sound is
computed once for the whole loop, so a value that changes in time must be read
for every moment of the sound and applied to it (:class:`mixer.Envelope`).

The animated properties then leave the static values out (a clip's volume and pan
in the Sequencer, the gain of the render): they are in the sound itself, which
the Sequencer, the exports and the Timeline all get.
"""

import math

import numpy as np

from . import mixer, props

SAMPLES_PER_FRAME = 2  # F-Curves are read twice per frame (a fast Noise stays smooth)
VOLUME_PROPS = ("clip_volume",)
PAN_PROPS = ("clip_pan", "pan_percent")


def fcurves(id_data):
    """``{data path: F-Curve}`` of the action that animates ``id_data`` (its slot).

    Muted curves and curves Blender cannot resolve are left out."""
    data = getattr(id_data, "animation_data", None)
    action = getattr(data, "action", None) if data is not None else None
    if action is None:
        return {}
    curves = []
    try:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(action, data.action_slot)
        curves = list(bag.fcurves) if bag is not None else []
    except Exception:  # noqa: BLE001 - older API: every curve of the action
        curves = list(getattr(action, "fcurves", ()))
    out = {}
    for curve in curves:
        if curve.mute or not getattr(curve, "is_valid", True):
            continue
        if not len(curve.keyframe_points) and not len(curve.modifiers):
            continue
        out.setdefault(curve.data_path, curve)
    return out


def _path(owner, prop):
    try:
        return owner.path_from_id(prop)
    except (ValueError, TypeError, AttributeError):
        return None


def is_animated(owner, prop, curves=None):
    """True when ``owner.prop`` has an F-Curve (keyframes or modifiers)."""
    curves = fcurves(owner.id_data) if curves is None else curves
    if not curves:
        return False
    path = _path(owner, prop)
    return path is not None and path in curves


def pan_animated(item, curves=None):
    curves = fcurves(item.id_data) if curves is None else curves
    return any(is_animated(item, prop, curves) for prop in PAN_PROPS)


def static_volume(item, curves=None):
    """The layer's (or group's) *Volume clip* when it does not change in time, else 1
    (it is in the sound)."""
    if item is None:
        return 1.0
    return 1.0 if is_animated(item, "clip_volume", curves) else float(item.clip_volume)


def static_pan(item, curves=None):
    """The layer's (or group's) pan when it does not change in time, else 0."""
    if item is None:
        return 0.0
    return 0.0 if pan_animated(item, curves) else float(item.clip_pan)


def opacity_animated(gp_data, layer_name, curves=None):
    layer = gp_data.layers.get(layer_name)
    if layer is None:
        return False
    item = props.find_layer_settings(gp_data, layer_name)
    if item is not None and item.solo_saved_opacity >= 0.0:
        return False  # dimmed by a Solo: silent anyway, the saved volume is the one
    return is_animated(layer, "opacity", curves)


def _chain(gp_data, layer_name):
    """The layer and its groups, innermost first."""
    node = gp_data.layers.get(layer_name)
    if node is None:
        node = gp_data.layer_groups.get(layer_name)
    while node is not None:
        yield node
        node = getattr(node, "parent_group", None)


def has_animation(gp_data):
    """True when any volume or pan of the layers may change in time (cheap)."""
    curves = fcurves(gp_data)
    if not curves:
        return False
    return any(path.endswith((".opacity",) + tuple("." + p for p in VOLUME_PROPS + PAN_PROPS))
               for path in curves)


def envelope(gp_data, layer_name, start_frame, seconds, fps, curves=None):
    """The :class:`mixer.Envelope` of a layer from ``start_frame`` (the scene frame of
    the start of its sound) for ``seconds``, or None when nothing changes in time.

    Volume: the layer's opacity and the *Volume clip* of the layer and of its groups
    that have F-Curves; pan: the sum of the animated pans."""
    curves = fcurves(gp_data) if curves is None else curves
    if not curves or fps <= 0:
        return None
    sources = []  # (kind, curve, convert)
    layer = gp_data.layers.get(layer_name)
    if layer is not None and opacity_animated(gp_data, layer_name, curves):
        sources.append(("volume", curves[_path(layer, "opacity")], _unit))
    for node in _chain(gp_data, layer_name):
        item = props.find_layer_settings(gp_data, node.name)
        if item is None:
            continue
        path = _path(item, "clip_volume")
        if path in curves:
            sources.append(("volume", curves[path], _clip_volume))
        path = _path(item, "clip_pan")
        if path in curves:
            sources.append(("pan", curves[path], _pan))
        else:
            path = _path(item, "pan_percent")
            if path in curves:
                sources.append(("pan", curves[path], _pan_percent))
    if not sources:
        return None
    rate = fps * SAMPLES_PER_FRAME
    count = int(math.ceil(max(seconds, 0.0) * rate)) + 2
    frames = start_frame + np.arange(count, dtype=np.float64) / SAMPLES_PER_FRAME
    volume = pan = None
    for kind, curve, convert in sources:
        values = convert(np.fromiter((curve.evaluate(float(f)) for f in frames),
                                     dtype=np.float64, count=count))
        if kind == "volume":
            volume = values if volume is None else volume * values
        else:
            pan = values if pan is None else pan + values
    if pan is not None:
        pan = np.clip(pan, -1.0, 1.0)
    return mixer.Envelope(rate=rate, volume=volume, pan=pan)


def _unit(values):
    return np.clip(values, 0.0, 1.0)


def _clip_volume(values):
    return np.clip(values, 0.0, 10.0)


def _pan(values):
    return np.clip(values, -1.0, 1.0)


def _pan_percent(values):
    return np.clip(values / 50.0 - 1.0, -1.0, 1.0)


# --- Effect parameters animated in time ------------------------------------------------
#
# The parameters of the layer effects (Eco, Riverbero, Lo-fi on the layer settings)
# and of the instrument effects (``Material.gp2m_fx``) can have keyframes and F-Curve
# modifiers too. Each one that changes in time becomes an :class:`effects.Automation`,
# its value for every moment of the sound, read inside the effects.

FX_PROPS = ("delay_mix", "delay_beats", "delay_feedback", "reverb_mix", "reverb_size", "lofi",
            "filter_cutoff", "filter_resonance", "filter_mix")  # the filter: layers only
FX_GATES = {"delay_mix": "use_echo", "reverb_mix": "use_reverb", "lofi": "use_lofi",
            "filter_mix": "use_filter"}


def sample_curve(curve, start_frame, seconds, fps):
    """``(rate, values)`` of an F-Curve from ``start_frame`` for ``seconds``."""
    rate = fps * SAMPLES_PER_FRAME
    count = int(math.ceil(max(seconds, 0.0) * rate)) + 2
    frames = start_frame + np.arange(count, dtype=np.float64) / SAMPLES_PER_FRAME
    values = np.fromiter((curve.evaluate(float(f)) for f in frames), dtype=np.float64,
                         count=count)
    return rate, values


def automation(owner, prop, timing, curves=None, low=None, high=None):
    """The :class:`effects.Automation` of ``owner.prop`` over ``timing`` (``(first frame,
    seconds, fps)``), its value when its curve is flat, or None when it has no F-Curve.
    Values are kept between ``low`` and ``high`` (the property's own limits)."""
    from . import effects
    if timing is None or timing[2] <= 0:
        return None
    curves = fcurves(owner.id_data) if curves is None else curves
    if not curves:
        return None
    path = _path(owner, prop)
    curve = curves.get(path) if path is not None else None
    if curve is None:
        return None
    rate, values = sample_curve(curve, *timing)
    if low is not None or high is not None:
        values = np.clip(values, low, high)
    if len(values) and np.ptp(values) < 1e-6:
        return float(values[0])  # flat: a plain number keeps the faster code
    return effects.Automation(rate, values)


def _limits(owner, prop):
    try:
        rna = owner.bl_rna.properties[prop]
        return float(rna.hard_min), float(rna.hard_max)
    except (KeyError, AttributeError, TypeError):
        return None, None


def fx_values(owner, timing, curves=None, gates=False):
    """``{parameter: number or Automation}`` of an effect chain (FX_PROPS of ``owner``).

    With ``gates`` the mix of an effect whose checkbox (FX_GATES) is off is 0; a
    checkbox with keyframes switches the effect on and off in time."""
    from . import effects
    curves = fcurves(owner.id_data) if curves is None and timing is not None else curves
    out = {}
    for prop in FX_PROPS:
        if not hasattr(owner, prop):  # an instrument has no filter
            continue
        found = automation(owner, prop, timing, curves, *_limits(owner, prop)) \
            if curves else None
        out[prop] = float(getattr(owner, prop)) if found is None else found
    if hasattr(owner, "filter_type"):
        out["filter_type"] = owner.filter_type
    if not gates:
        return out
    for prop, gate in FX_GATES.items():
        if prop not in out:
            continue
        switch = automation(owner, gate, timing, curves) if curves else None
        if switch is None:
            switch = bool(getattr(owner, gate))
        value = out[prop]
        if isinstance(switch, effects.Automation):
            on = switch.values > 0.5
            if isinstance(value, effects.Automation):
                out[prop] = effects.Automation(value.rate, value.values * on)
            else:
                out[prop] = effects.Automation(switch.rate, on * float(value))
        elif not switch:
            out[prop] = 0.0
    return out


def fx_animated(owner, curves=None):
    """True when any effect parameter of ``owner`` (or its checkbox) has an F-Curve."""
    curves = fcurves(owner.id_data) if curves is None else curves
    if not curves:
        return False
    names = FX_PROPS + tuple(FX_GATES.values())  # checkboxes of layers and instruments
    return any(is_animated(owner, prop, curves) for prop in names if hasattr(owner, prop))


# The amounts of the performance effects (Ripetitore, Gate, Stop disco, Varispeed) of a
# layer, read in time like FX_PROPS; each one is heard only with its checkbox on.
PERFORMANCE_PROPS = {"varispeed": "use_varispeed", "vinyl_amount": "use_vinyl",
                     "repeat_mix": "use_repeat", "gate_depth": "use_gate",
                     "gate_beats": "use_gate"}


def performance_values(item, timing, curves=None):
    """``{amount: number or Automation}`` of the animated performance amounts of a
    layer's settings ``item`` whose effect is on (the others keep their static value)."""
    if timing is None:
        return {}
    curves = fcurves(item.id_data) if curves is None else curves
    if not curves:
        return {}
    out = {}
    for prop, gate in PERFORMANCE_PROPS.items():
        if not getattr(item, gate):
            continue
        found = automation(item, prop, timing, curves, *_limits(item, prop))
        if found is not None:
            out[prop] = found
    return out


# The colour effects (Intonazione, Distorsione, Voce, Modulazione, color_fx.py): every
# number of an effect whose checkbox is on can have keyframes too.
COLOR_PROPS = {"distortion": "use_distortion", "distortion_tone": "use_distortion",
               "mod_mix": "use_modulation", "mod_rate": "use_modulation",
               "mod_depth": "use_modulation", "mod_feedback": "use_modulation",
               "vocal_mix": "use_vocal", "vocal_rate": "use_vocal", "vocal_shift": "use_vocal",
               "pitch_shift": "use_pitch", "pitch_mix": "use_pitch",
               "freeze_mix": "use_freeze",
               "grain_mix": "use_grain", "grain_beats": "use_grain", "grain_size": "use_grain",
               "grain_pitch": "use_grain", "grain_spray": "use_grain",
               "grain_feedback": "use_grain"}


def color_values(item, timing, curves=None):
    """``{parameter: number or Automation}`` of the animated colour parameters of a
    layer's settings ``item`` whose effect is on (the others keep their static value)."""
    if timing is None:
        return {}
    curves = fcurves(item.id_data) if curves is None else curves
    if not curves:
        return {}
    out = {}
    for prop, gate in COLOR_PROPS.items():
        if not getattr(item, gate, False):
            continue
        found = automation(item, prop, timing, curves, *_limits(item, prop))
        if found is not None:
            out[prop] = found
    return out
