# SPDX-License-Identifier: GPL-3.0-or-later
"""The nodes of the Scrivania that move something in Blender: Luce, Materiale, Geometry
Nodes, Modificatore, Effetto Grease Pencil, Compositor, Oggetto and Proprietà.

After every render each of them hears what is wired into it (drawn tracks and File audio)
and writes keyframes, one per frame, on the number it drives (:mod:`drive_targets`); a Luce
or a Materiale with nothing chosen makes its own and moves the Power, the Emission Strength.
What moves it (:data:`SOURCES`): the loudness of all the sound or of its lows, mids, highs,
a hit on every note, the notes while they sound (on / off) or their strength; ``Solo`` keeps
only one note (``C4``) or one drum (``kick``; ``bassi``, ``medi``, ``acuti`` for the hits of an
imported sound), as the single outputs of the Pilota. Minimo is the value in silence, Massimo
the value at full.

A node never writes over an animation it did not make: it says so on itself
(``gp2m_problem``) and leaves it alone. When it moves on to another number, the one before
gets back the value it had.

They are nodes of the add-on (the web app has no lights): a .doodle saved from Blender
keeps them, the web app leaves them out.
"""

import json
import math

import bpy
import numpy as np
from mathutils import Vector

from . import desk_graph, drive_targets, pilot_data

SOURCES = ("GATE", "VELOCITY", "HIT", "VOLUME", "BASS", "MID", "HIGH")  # the items of DoodleDriveNode.source
EMISSION = "Emission Strength"


def values(source, notes, audio, sample_rate, fps, count, only, is_drum, tail):
    """0..1 per frame of ``source`` (``only``: a note name or a drum, empty = every note)."""
    if source == "VOLUME":
        return pilot_data.volume(audio, sample_rate, fps, count)
    if source in pilot_data.RANGES:
        return pilot_data.band(audio, sample_rate, fps, count, source)
    if only:
        notes = [n for n in notes
                 if pilot_data.key_of(n, is_drum).split("_", 1)[1].lower() == only.lower()]
    else:
        notes = pilot_data.attacks(notes)
    if source == "HIT":
        return pilot_data.hits(notes, fps, count, tail)
    out = np.zeros(count)
    for n in notes:
        a = max(0, int(math.floor(float(n.start) * fps)))
        b = min(count, max(a + 1, int(math.ceil(float(n.end) * fps))))
        level = min(max(int(n.velocity), 0), 127) / 127.0 if source == "VELOCITY" else 1.0
        out[a:b] = np.maximum(out[a:b], level)
    return out


def heard_names(notes, is_drum):
    """The notes and drums of a render, as ``Solo`` takes them (``kick``, ``C4``...)."""
    keys = pilot_data.singles(notes, 1, 1, is_drum)
    return [k.split("_", 1)[1] for k in keys]


# --- What it drives ----------------------------------------------------------------------------

def ensure_light(node, comp):
    obj = node.light
    if obj is not None and obj.name in bpy.data.objects and obj.type == "LIGHT":
        return obj
    name = f"Luce · {node.label}" if node.label else "Luce"
    data = bpy.data.lights.new(name, "POINT")
    data.energy = node.high
    obj = bpy.data.objects.new(name, data)
    collections = list(comp.users_collection) or [bpy.context.scene.collection]
    collections[0].objects.link(obj)
    obj.location = comp.location + Vector((0.0, -2.0, 2.0))
    node.light = obj
    return obj


def emission_socket(mat):
    """The number that makes ``mat`` glow: the Emission Strength of its Principled BSDF, or
    the Strength of an Emission shader (one is added when it has neither)."""
    if mat.node_tree is None:
        mat.use_nodes = True
    nodes = mat.node_tree.nodes
    for n in nodes:
        if n.bl_idname == "ShaderNodeBsdfPrincipled" and EMISSION in n.inputs:
            sock = n.inputs[EMISSION]
            colour = n.inputs.get("Emission Color")
            if colour is not None and not colour.is_linked and max(colour.default_value[:3]) < 1e-3:
                colour.default_value = (1.0, 1.0, 1.0, 1.0)
            return sock
    for n in nodes:
        if n.bl_idname == "ShaderNodeEmission":
            return n.inputs["Strength"]
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Emission Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    out = next((n for n in nodes if n.bl_idname == "ShaderNodeOutputMaterial"), None) \
        or nodes.new("ShaderNodeOutputMaterial")
    if not out.inputs["Surface"].is_linked:
        mat.node_tree.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return bsdf.inputs[EMISSION]


def ensure_material(node):
    mat = node.material
    if mat is None or mat.name not in bpy.data.materials:
        mat = bpy.data.materials.new(f"Materiale · {node.label}" if node.label else "Luminoso")
        mat.use_fake_user = True  # until it is on an object
        node.material = mat
    return mat


# --- Keyframes --------------------------------------------------------------------------------

LINEAR, CONSTANT = 1, 0  # the numbers of the interpolations of a keyframe


def _bag(data):
    """The F-curves of an animated datablock."""
    if data is None or data.action is None:
        return None
    try:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
        return bag.fcurves if bag is not None else None
    except Exception:  # noqa: BLE001 - older API
        return getattr(data.action, "fcurves", None)


def _curve(animated, path, index):
    curves = _bag(animated.animation_data)
    return next((c for c in curves or () if c.data_path == path and c.array_index == index), None)


def _driven(animated, path, index):
    data = animated.animation_data
    return data is not None and any(d.data_path == path and d.array_index == index
                                    for d in data.drivers)


def write(target, values, start):
    """One keyframe per frame on every index of ``target``. Writes nothing when they are the
    ones that are there: a material of the composition would ask for a new render."""
    animated = target.animated
    steps = target.type in ("BOOLEAN", "INT")
    if steps:
        values = np.floor(np.asarray(values) + 0.5)
    n = len(values)
    co = np.empty(2 * n, dtype=np.float32)
    co[0::2] = start + np.arange(n)
    co[1::2] = values
    for index in target.indexes or (0,):
        curve = _curve(animated, target.path, index)
        if curve is None:
            args = {"index": index} if target.indexes else {}
            animated.keyframe_insert(target.path, frame=start, **args)
            curve = _curve(animated, target.path, index)
            if curve is None:
                raise RuntimeError(f"{target.path}: nessuna curva")
        points = curve.keyframe_points
        if len(points) == n:
            now = np.empty(2 * n, dtype=np.float32)
            points.foreach_get("co", now)
            if np.array_equal(now, co):
                continue
        points.clear()
        points.add(n)
        points.foreach_set("co", co)
        points.foreach_set("interpolation", [CONSTANT if steps else LINEAR] * n)
        curve.update()


# --- What a node wrote ------------------------------------------------------------------------

OWNER_KEY, RECORD_KEY, PROBLEM_KEY = "gp2m_owner", "gp2m_driven", "gp2m_problem"
VERSION_KEY = "gp2m_drive_version"  # on the nodes that keep a record of what they animate


def record_of(node):
    """``(Target, values it had)`` of the number this node animated, or None."""
    owner, text = node.get(OWNER_KEY), node.get(RECORD_KEY)
    if owner is None or not text:
        return None
    data = json.loads(text)
    return (drive_targets.Target(owner, data["embedded"], data["path"], tuple(data["indexes"]),
                                 data["type"]), data["rest"])


def forget(node):
    for key in (OWNER_KEY, RECORD_KEY, PROBLEM_KEY, "gp2m_heard"):
        if key in node.keys():
            del node[key]


def release(node):
    """Take the curves of this node away and give the number the value it had."""
    record = record_of(node)
    if record is not None:
        target, rest = record
        try:
            curves = _bag(target.animated.animation_data)
            for index in target.indexes or (0,):
                curve = _curve(target.animated, target.path, index)
                if curve is not None:
                    curves.remove(curve)
            drive_targets.assign(target, rest)
        except (AttributeError, ReferenceError, KeyError, ValueError, TypeError):
            pass  # what it moved is not there any more
    for key in (OWNER_KEY, RECORD_KEY):
        if key in node.keys():
            del node[key]


def same_place(a, b):
    return (a.owner, a.embedded, a.path, a.indexes) == (b.owner, b.embedded, b.path, b.indexes)


def take(node, target):
    """Make ``target`` the number of this node: the one before is released. Returns what is
    wrong when it is already animated by something else, else None."""
    record = record_of(node)
    if record is not None:
        if same_place(record[0], target):
            return None
        release(node)
    animated = target.animated
    # A Luce or a Materiale of before gp2m_driven: the curves on what it drives are its own.
    legacy = "gp2m_heard" in node.keys() and VERSION_KEY not in node.keys()
    for index in target.indexes or (0,):
        if _driven(animated, target.path, index):
            return "Ha già un driver: toglilo per guidarla da qui"
        if _curve(animated, target.path, index) is not None and not legacy:
            return "Ha già un'animazione: toglila per guidarla da qui"
    node[OWNER_KEY] = target.owner
    node[RECORD_KEY] = json.dumps({"embedded": target.embedded, "path": target.path,
                                   "indexes": list(target.indexes), "type": target.type,
                                   "rest": drive_targets.current(target)})
    return None


def target_of(node, comp, scene):
    """``(Target, None)``, or ``(None, what is missing)``."""
    kind = node.kind
    if kind == "prop":
        owner, path = node.get("gp2m_prop_owner"), node.prop
        if owner is None or not path:
            return None, "Tasto destro su un valore › Segui la musica"
        target = drive_targets.Target(owner, bool(node.get("gp2m_prop_embedded")), path,
                                      tuple(node.get("gp2m_prop_indexes") or ()),
                                      node.get("gp2m_prop_type", "FLOAT"))
        try:
            drive_targets.current(target)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            return None, "La proprietà non c'è più"
        return target, None
    if kind == "light":
        lamp = ensure_light(node, comp)
        if not node.prop:
            return drive_targets.Target(lamp.data, False, "energy", (), "FLOAT"), None
    elif kind == "material":
        mat = ensure_material(node)
        if not node.prop and not node.item:
            path = emission_socket(mat).path_from_id("default_value")
            return drive_targets.Target(mat, True, path, (), "FLOAT"), None
    elif kind in drive_targets.ON_OBJECT and node.object is None:
        return None, "Scegli un oggetto"
    if kind in drive_targets.HAS_ITEMS:
        if not node.item:
            return None, "Scegli " + {"material": "un nodo", "compositor": "un effetto o un nodo",
                                      "gpfx": "un effetto"}.get(kind, "un modificatore")
        if node.item not in drive_targets.items(node, scene):
            return None, f"\"{node.item}\" non c'è"
    if not node.prop:
        return None, "Scegli una proprietà"
    target = drive_targets.choices(node, scene).get(node.prop)
    return (target, None) if target is not None else (None, f"\"{node.prop}\" non c'è")


# --- After a render ----------------------------------------------------------------------------

def _tell(node, problem):
    if problem:
        if node.get(PROBLEM_KEY) != problem:
            node[PROBLEM_KEY] = problem
    elif PROBLEM_KEY in node.keys():
        del node[PROBLEM_KEY]


def follow(obj, scene, result):
    """Every node of the composition that drives something hears this render and moves it."""
    from . import engine, music_file, node_tree
    tree = node_tree.tree_of(obj.data)
    if tree is None or result is None or scene is None:
        return []
    nodes = [n for n in tree.nodes if n.bl_idname == node_tree.DRIVE and not n.mute]
    if not nodes:
        return []
    src = music_file.sources(obj, result, tree)
    fps = scene.render.fps / scene.render.fps_base
    start = engine.composition_start_frame(obj, scene)
    tail = 60.0 / max(obj.gp2m.bpm, 1e-6)
    done = []
    for node in nodes:
        reach = desk_graph.routes(src.desk, src.tracks, target=node.web_id)
        layers = [src.names[t] for t in reach if t in src.names]
        if not layers or any(name not in src.sounds for name in layers):
            continue
        length = max(len(src.sounds[name]) for name in layers)
        notes = [n for n in src.notes if n.layer in layers]
        try:
            target, problem = target_of(node, obj, scene)
            problem = problem or take(node, target)
            _tell(node, problem)
            node[VERSION_KEY] = 1
            node["gp2m_heard"] = ",".join(heard_names(notes, music_file.is_drum))
            if problem:
                continue
            seconds = max(length / result.sample_rate, float(obj.gp2m.length))
            count = pilot_data.frame_count(seconds, fps)
            only, fade = node.only.strip(), node.tail * tail

            def level():
                heard = values(node.source, notes, music_file.mixed(src.sounds, layers),
                               result.sample_rate, fps, count, only, music_file.is_drum, fade)
                return pilot_data.released(heard, fps, node.release)
            level = music_file.remember(
                src.key(layers, "drive", node.source, only, fade, node.release, fps, count), level)
            write(target, node.low + (node.high - node.low) * level, start)
        except Exception as error:  # noqa: BLE001 - one broken node must not stop the others
            print(f"[Doodle Music] {node.name}: {error!r}")
            _tell(node, "Questo valore non si può animare")
            continue
        done.append(target.owner)
    return done
