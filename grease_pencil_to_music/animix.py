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
