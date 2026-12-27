# SPDX-License-Identifier: GPL-3.0-or-later
"""Luce and Materiale of the Scrivania: the music switches a light or an emission on.

After every render each Luce / Materiale node hears the tracks wired into it and writes
keyframes, one per frame, on what it drives: the Power of its light, the Emission Strength
of its material. What moves it (:data:`SOURCES`): the loudness, a hit on every note, the
notes while they sound (on / off) or their strength; ``Solo`` keeps only one note
(``C4``) or one drum (``kick``), as the single outputs of the Pilota. Minimo is the value
in silence, Massimo the value at full.

They are nodes of the add-on (the web app has no lights): a .doodle saved from Blender
keeps them, the web app leaves them out.
"""

import math

import bpy
import numpy as np
from mathutils import Vector

from . import desk_graph, pilot, pilot_data

SOURCES = ("GATE", "VELOCITY", "HIT", "VOLUME")  # the items of DoodleDriveNode.source
EMISSION = "Emission Strength"


def values(source, notes, audio, sample_rate, fps, count, only, is_drum, tail):
    """0..1 per frame of ``source`` (``only``: a note name or a drum, empty = every note)."""
    if source == "VOLUME":
        return pilot_data.volume(audio, sample_rate, fps, count)
    if only:
        notes = [n for n in notes
                 if pilot_data.key_of(n, is_drum).split("_", 1)[1].lower() == only.lower()]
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


def write(id_data, owner, prop, curve_values, start):
    """One keyframe per frame on ``owner.prop`` (``owner`` inside ``id_data``)."""
    owner.keyframe_insert(prop, frame=start)
    path = owner.path_from_id(prop) if owner != id_data else prop
    data = id_data.animation_data
    curve = pilot._find(data, path)
    if curve is None:
        return None
    points = curve.keyframe_points
    points.clear()
    n = len(curve_values)
    points.add(n)
    co = np.empty(2 * n, dtype=np.float32)
    co[0::2] = start + np.arange(n)
    co[1::2] = curve_values
    points.foreach_set("co", co)
    try:
        points.foreach_set("interpolation", [1] * n)
    except (TypeError, AttributeError):
        for point in points:
            point.interpolation = "LINEAR"
    curve.update()
    return curve


# --- After a render ----------------------------------------------------------------------------

def follow(obj, scene, result):
    """Every Luce and Materiale of the composition hears this render and moves what it drives."""
    from . import engine, node_tree
    from .note_nodes import _drum
    tree = node_tree.tree_of(obj.data)
    if tree is None or result is None or scene is None:
        return []
    nodes = [n for n in tree.nodes if n.bl_idname == node_tree.DRIVE and not n.mute]
    if not nodes:
        return []
    sounds = {sound.name: sound.audio for sound in getattr(result, "layers", ()) or ()}
    names = dict(node_tree.track_ids(obj.data))
    desk = node_tree.to_desk(tree)
    tracks = [(t, "layer") for t in names]
    fps = scene.render.fps / scene.render.fps_base
    start = engine.composition_start_frame(obj, scene)
    tail = 60.0 / max(obj.gp2m.bpm, 1e-6)
    done = []
    for node in nodes:
        reach = desk_graph.routes(desk, tracks, target=node.web_id)
        layers = [names[t] for t in reach if t in names]
        if not layers or any(name not in sounds for name in layers):
            continue
        length = max(len(sounds[name]) for name in layers)
        audio = np.zeros((length, 2), np.float32)
        for name in layers:
            audio[:len(sounds[name])] += sounds[name]
        notes = [n for n in result.notes if n.layer in layers]
        seconds = max(length / result.sample_rate, float(obj.gp2m.length))
        count = pilot_data.frame_count(seconds, fps)
        level = values(node.source, notes, audio, result.sample_rate, fps, count,
                       node.only.strip(), _drum, node.tail * tail)
        curve = node.low + (node.high - node.low) * level
        node["gp2m_heard"] = ",".join(heard_names(notes, _drum))
        if node.kind == "light":
            lamp = ensure_light(node, obj)
            write(lamp.data, lamp.data, "energy", curve, start)
            done.append(lamp)
        else:
            mat = ensure_material(node)
            sock = emission_socket(mat)
            write(mat.node_tree, sock, "default_value", curve, start)
            done.append(mat)
    return done
