# SPDX-License-Identifier: GPL-3.0-or-later
"""The Pilota nodes of the Scrivania: the music drives the animation.

After every render, each Pilota hears the tracks wired into it (:mod:`pilot_data`) and
writes its channels as keyframes, one per frame, on custom properties of an Empty of its
own ("Pilota · <name>": ``["volume"]``, ``["colpo"]``, ``["nota"]``, ``["forza"]``,
``["banda_1"]``...). A driver brings them anywhere (the opacity of a plane, a Wiggle, a
light); the Geometry Nodes group "Doodle Music · Leggi · <name>" gives them inside any
Geometry Nodes tree. The keyframes are on the Empty, not on the composition, so writing
them never asks the composition to sound again.

During Play the Pilota also speaks on the event bus the Better add-ons share
(``bpy.app.driver_namespace["better_addons_events"]``): ``doodle.nota``, ``doodle.colpo``,
``doodle.battuta``, and ``doodle.render_finito`` after every render. A listener gets one
argument with ``scene``, ``composition``, ``pilot`` and, for a note, ``pitch`` and
``velocity``.
"""

import math
from types import SimpleNamespace

import bpy
import numpy as np

from . import desk_graph, pilot_data

EVENTS_KEY = "better_addons_events"  # shared/events.py of Frame By Plane and the Better
GN_PREFIX = "Doodle Music · Leggi · "
_hits = {}  # composition name -> [{"pilot", "start", "fps", "notes": [(t, pitch, vel)], "bpm"}]
_last_frame = {}


# --- Event bus ------------------------------------------------------------------------------

def emit(event, **values):
    """Call the listeners of ``event`` on the shared bus (nothing when nobody listens)."""
    table = bpy.app.driver_namespace.get(EVENTS_KEY)
    if not isinstance(table, dict):
        return 0
    payload = SimpleNamespace(**values)
    called = 0
    for owner, callback in tuple(table.get(event, {}).items()):
        try:
            callback(payload)
            called += 1
        except Exception as error:  # noqa: BLE001 - another add-on's listener
            print(f"[Doodle Music] {event}: {owner} failed: {error!r}")
    return called


# --- Where the channels go ------------------------------------------------------------------

def channel_names(node):
    names = [name for name in pilot_data.CHANNELS if getattr(node, "use_" + name)]
    if node.use_bande:
        names += [f"banda_{i + 1}" for i in range(node.bands)]
    return names


def ensure_target(node, comp):
    """The Empty that carries the channels of ``node`` (made next to the composition)."""
    target = node.target
    if target is not None and target.name in bpy.data.objects:
        return target
    target = bpy.data.objects.new(f"Pilota · {node.label or node.name}", None)
    target.empty_display_type = "SPHERE"
    target.empty_display_size = 0.15
    collections = list(comp.users_collection) or [bpy.context.scene.collection]
    collections[0].objects.link(target)
    target.location = comp.location
    node.target = target
    return target


def _fcurve(target, name):
    path = f'["{name}"]'
    if name not in target.keys():
        target[name] = 0.0
    data = target.animation_data or target.animation_data_create()
    curve = None
    if data.action is not None:
        curve = _find(data, path)
    if curve is None:
        target.keyframe_insert(data_path=path, frame=0)
        curve = _find(target.animation_data, path)
    return curve


def _find(data, path):
    try:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
        curves = bag.fcurves if bag is not None else ()
    except Exception:  # noqa: BLE001 - older API
        curves = getattr(data.action, "fcurves", ())
    return next((c for c in curves if c.data_path == path), None)


def write_curve(target, name, values, start_frame):
    """One keyframe per frame from ``start_frame``, linear between them."""
    curve = _fcurve(target, name)
    if curve is None:
        return None
    points = curve.keyframe_points
    points.clear()
    n = len(values)
    points.add(n)
    co = np.empty(2 * n, dtype=np.float32)
    co[0::2] = start_frame + np.arange(n)
    co[1::2] = values
    points.foreach_set("co", co)
    try:
        points.foreach_set("interpolation", [1] * n)  # LINEAR
    except (TypeError, AttributeError):
        for point in points:
            point.interpolation = "LINEAR"
    curve.update()
    return curve


def gn_group(node, target):
    """The Geometry Nodes group that reads the channels of ``node`` (made or brought up to
    date): one float output per channel, each a Value with a driver on the Empty."""
    name = GN_PREFIX + (node.label or node.name)
    group = bpy.data.node_groups.get(name)
    if group is None or group.bl_idname != "GeometryNodeTree":
        group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    names = channel_names(node)
    iface = group.interface
    have = {item.name: item for item in iface.items_tree
            if getattr(item, "in_out", "") == "OUTPUT"}
    for key, item in list(have.items()):
        if key not in names:
            iface.remove(item)
    for key in names:
        if key not in have:
            iface.new_socket(key, in_out="OUTPUT", socket_type="NodeSocketFloat")
    nodes = group.nodes
    out = next((n for n in nodes if n.bl_idname == "NodeGroupOutput"), None) \
        or nodes.new("NodeGroupOutput")
    out.location = (300, 0)
    for n in [n for n in nodes if n.bl_idname == "ShaderNodeValue"]:
        nodes.remove(n)
    for i, key in enumerate(names):
        value = nodes.new("ShaderNodeValue")
        value.label = key
        value.location = (0, -i * 90)
        fcurve = value.outputs[0].driver_add("default_value")
        driver = fcurve.driver
        driver.type = "AVERAGE"
        var = driver.variables.new()
        var.name = "v"
        var.type = "SINGLE_PROP"
        var.targets[0].id_type = "OBJECT"
        var.targets[0].id = target
        var.targets[0].data_path = f'["{key}"]'
        group.links.new(value.outputs[0], out.inputs[key])
    return group


# --- After a render -------------------------------------------------------------------------

def follow(obj, scene, result):
    """Every Pilota of the composition hears this render and writes its channels."""
    from . import engine, node_tree
    gp = obj.data
    tree = node_tree.tree_of(gp)
    if tree is None or result is None or scene is None:
        return []
    pilots = [n for n in tree.nodes if n.bl_idname == node_tree.PILOT and not n.mute]
    if not pilots:
        _hits.pop(obj.name, None)
        return []
    sounds = {sound.name: sound.audio for sound in getattr(result, "layers", ()) or ()}
    names = dict(node_tree.track_ids(gp))
    desk = node_tree.to_desk(tree)
    tracks = [(t, "layer") for t in names]
    fps = scene.render.fps / scene.render.fps_base
    start = engine.composition_start_frame(obj, scene)
    written, heard = [], []
    for node in pilots:
        reach = desk_graph.routes(desk, tracks, target=node.web_id)
        layers = [names[t] for t in reach if t in names]
        if any(name not in sounds for name in layers):
            continue  # this render did not make them all (only the active layer)
        length = max([len(sounds[name]) for name in layers], default=0)
        audio = np.zeros((length, 2), np.float32)
        for name in layers:
            audio[:len(sounds[name])] += sounds[name]
        notes = [n for n in result.notes if n.layer in layers]
        seconds = max(length / result.sample_rate, float(obj.gp2m.length))
        data = pilot_data.analyse(audio, result.sample_rate, fps, notes, seconds,
                                  node.bands, node.tail * 60.0 / max(obj.gp2m.bpm, 1e-6))
        target = ensure_target(node, obj)
        for key in channel_names(node):
            if key.startswith("banda_"):
                values = data["bande"][:, int(key[6:]) - 1]
            else:
                values = data[key]
            write_curve(target, key, values, start)
        gn_group(node, target)
        heard.append({"pilot": node.label or node.name, "start": start, "fps": fps,
                      "bpm": float(obj.gp2m.bpm), "seconds": seconds,
                      "notes": sorted((float(n.start), int(n.pitch), int(n.velocity))
                                      for n in notes)})
        written.append(target)
    _hits[obj.name] = heard
    return written


# --- During Play ----------------------------------------------------------------------------

def _playing():
    return any(screen.is_animation_playing for screen in bpy.data.screens)


def on_frame_change(scene, _depsgraph=None):
    frame = scene.frame_current
    last = _last_frame.get(scene.name)
    _last_frame[scene.name] = frame
    if last is None or frame <= last or frame - last > 10 or not _hits or not _playing():
        return
    for comp_name, heard in list(_hits.items()):
        comp = bpy.data.objects.get(comp_name)
        if comp is None:
            _hits.pop(comp_name, None)
            continue
        for h in heard:
            t0 = (last - h["start"]) / h["fps"]
            t1 = (frame - h["start"]) / h["fps"]
            if t1 < 0 or t0 > h["seconds"]:
                continue
            new = [n for n in h["notes"] if t0 < n[0] <= t1]
            for start, pitch, vel in new:
                emit("doodle.nota", scene=scene, composition=comp, pilot=h["pilot"],
                     pitch=pitch, velocity=vel, seconds=start)
            if new:
                emit("doodle.colpo", scene=scene, composition=comp, pilot=h["pilot"])
            bar = 4 * 60.0 / max(h["bpm"], 1e-6)
            if math.floor(t1 / bar) != math.floor(t0 / bar):
                emit("doodle.battuta", scene=scene, composition=comp, pilot=h["pilot"],
                     bar=int(math.floor(t1 / bar)) + 1)


def register():
    if on_frame_change not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(on_frame_change)


def unregister():
    if on_frame_change in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(on_frame_change)
    _hits.clear()
    _last_frame.clear()
