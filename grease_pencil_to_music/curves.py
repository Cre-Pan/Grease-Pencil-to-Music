# SPDX-License-Identifier: GPL-3.0-or-later
"""F-Curves of an animated datablock: finding them, and writing one keyframe per frame."""

import numpy as np

CONSTANT, LINEAR = 0, 1  # the numbers of the interpolations of a keyframe


def of(id_data):
    """The F-Curves of the action that animates ``id_data`` (its slot), None without one."""
    data = getattr(id_data, "animation_data", None)
    action = getattr(data, "action", None) if data is not None else None
    if action is None:
        return None
    try:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(action, data.action_slot)
        return bag.fcurves if bag is not None else None
    except Exception:  # noqa: BLE001 - older API: every curve of the action
        return getattr(action, "fcurves", None)


def find(id_data, path, index=0):
    return next((c for c in of(id_data) or ()
                 if c.data_path == path and c.array_index == index), None)


def remove(id_data, path, index=0):
    curve = find(id_data, path, index)
    if curve is not None:
        of(id_data).remove(curve)


def ensure(id_data, path, frame, index=None):
    """The curve of ``path`` (item ``index`` of an array), made with a first keyframe at
    ``frame`` when missing."""
    curve = find(id_data, path, index or 0)
    if curve is None:
        args = {} if index is None else {"index": index}
        id_data.keyframe_insert(path, frame=frame, **args)
        curve = find(id_data, path, index or 0)
        if curve is None:
            raise RuntimeError(f"{path}: nessuna curva")
    return curve


def write(curve, values, start, interpolation=LINEAR):
    """One keyframe per frame from ``start``. Writes nothing when they are the ones that are
    there (a write wakes up Blender and the handlers): returns whether it wrote."""
    n = len(values)
    co = np.empty(2 * n, dtype=np.float32)
    co[0::2] = start + np.arange(n)
    co[1::2] = values
    points = curve.keyframe_points
    if len(points) == n:
        now = np.empty(2 * n, dtype=np.float32)
        points.foreach_get("co", now)
        if np.array_equal(now, co):
            return False
    points.clear()
    points.add(n)
    points.foreach_set("co", co)
    points.foreach_set("interpolation", [interpolation] * n)
    curve.update()
    return True
