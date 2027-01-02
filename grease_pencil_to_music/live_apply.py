# SPDX-License-Identifier: GPL-3.0-or-later
"""A composition changes in place to what Doodle has now (see ``live.py``).

``before`` is the composition as it is (its export), ``after`` how it must be. Only what
differs is written: the objects, the instruments with their materials, the strokes nobody
touched and what Blender alone knows of them (colours, modifiers, keyframes) stay.
"""

import json

import bpy
import numpy as np

from . import (beat, board, curves, desk_graph, engine, instruments, live_merge, node_tree, props,
               synth, web_io, web_project)
from .operators import delete_layer

# What the strokes' place on the board depends on: when it changes they are all drawn again.
PLACE = ("bpm", "bars", "low", "octaves", "sections")
SONG = PLACE + ("name", "scale", "root", "grid", "room", "swing", "quant", "ambience", "keys",
                "keysOn", "synth")
POINTS_KEYS = ("pts", "op", "inst")  # all that may differ in a stroke that is moved in place


def _differ(before, after, keys):
    return [k for k in keys if not live_merge.same(before.get(k), after.get(k))]


def _items(values):
    return {v["id"]: v for v in values or []}


def apply(context, comp, before, after, sounds, names, audio=None):
    """Write ``after`` on ``comp``. ``sounds``, ``audio``: recordings by id, in base64; ``names``: layer id
    -> the materials its ``blender.materials`` are (web_project.Layer.material_names).
    Returns what could not be written, as sentences for the user."""
    s, gp, scene = comp.gp2m, comp.data, engine.scene_of(comp) or context.scene
    song = _differ(before, after, SONG)
    place = any(k in PLACE for k in song)
    text = json.dumps({"state": after, "sounds": sounds, "audio": audio or {}}, ensure_ascii=False)
    available = set(synth.INSTRUMENT_BY_ID)
    notes = []
    if song:
        _song(comp, scene, web_project.parse(text, available, keep_unplugged=True), song)
    project = web_project.parse(text, available, s.row_height, s.seconds_width,
                                keep_unplugged=True)
    b = project.board
    ox, oz = board.local_offset(s)
    offset = (ox, oz + (b.low_note - s.low_note) * s.row_height)
    old = {layer.ident: layer for layer in web_project.parse(
        json.dumps({"state": before}), available, s.row_height, s.seconds_width,
        keep_unplugged=True).layers} if before.get("layers") else {}

    node_tree.ensure_ids(gp)
    here = {item.web_id: item.name for item in gp.gp2m_layers if not item.is_group}
    was, now = _items(before.get("layers")), _items(after.get("layers"))
    was_s, now_s = live_merge._strokes(before), live_merge._strokes(after)
    wanted = [layer.ident for layer in project.layers]
    for ident in was:
        if ident not in wanted and ident in here and len(board.user_layers(gp)) > 1:
            delete_layer(comp, here.pop(ident))

    made = {snd.ident: snd for snd in project.sounds if snd.data is not None}
    loaded = _Sounds(made)
    for layer in project.layers:
        ident = layer.ident
        gp_layer = gp.layers.get(here.get(ident, ""))
        new = gp_layer is None
        if new:
            gp_layer = gp.layers.new(web_io._unique_layer(gp, layer.name))
            gp_layer.use_lights = False
            props.ensure_layer_settings(gp)
        entry, entry_was = now.get(ident), was.get(ident)
        settings = props.find_layer_settings(gp, gp_layer.name)
        changed = new or entry is None or not live_merge.same(entry, entry_was)
        drawn = new or entry is None or place or not live_merge.same(
            now_s.get(ident, []), was_s.get(ident, []))
        if changed:
            _reset(settings, old.get(ident), layer)
            if new or entry is None or not live_merge.same(
                    entry.get("volume"), (entry_was or {}).get("volume")):
                gp_layer.opacity = layer.volume
            web_io._layer_settings(gp_layer, settings, layer)
            _levels(comp, gp_layer, layer, entry_was, entry)
            if not new and entry is not None and entry.get("name") != (entry_was or {}).get("name"):
                _rename(gp, gp_layer, settings, layer.name)
        if drawn:
            if beat.is_beat(s):
                notes.append("rhythm")
                continue
            cache = _slots(comp, gp_layer.name, layer, names.get(ident) or [])
            if not _some_strokes(gp_layer, layer, was_s.get(ident, []), now_s.get(ident, []),
                                 comp, loaded, cache, offset, place or entry is None or new,
                                 project.sections is not None, scene):
                _all_strokes(gp_layer, layer, comp, loaded, cache, offset, scene, project)
    _order(comp, project, wanted)
    board.ensure_order(gp)
    _automation(comp, scene, project, old, before, after)
    _desk(comp, before, after, project)
    if "name" in song and comp.name != project.name:
        comp.name = project.name
    if place:
        board.request_rebuild(comp)
    props.apply_solo(gp)
    return sorted(set(notes))


def _song(comp, scene, project, song):
    s = comp.gp2m
    follows, length = engine.follows_scene(comp, scene), s.length
    web_io._song_settings(comp, project)
    if "sections" in song and project.sections is not None:
        web_io._fit_sections(comp, scene, project.sections)
    elif follows and abs(s.length - length) > 1e-6:
        # its length is the scene's: the scene follows, unless others play in it
        if any(obj != comp and getattr(obj, "gp2m", None) and obj.gp2m.is_composition
               for obj in scene.objects):
            s.follow_scene = False
        else:
            length = s.length
            scene.frame_end = max(scene.frame_start + int(round(
                length * web_io._scene_fps(scene))) - 1, scene.frame_start)
            s.length = length


def _reset(settings, old, new):
    """What the layer had and has no more goes back to its default."""
    if settings is None or old is None:
        return

    def values(layer):
        return {**layer.mods, **layer.fx, **layer.voice, **layer.repeat, **layer.blender}
    kept = values(new)
    for key in values(old):
        prop = settings.bl_rna.properties.get(key)
        if key not in kept and prop is not None and not prop.is_readonly:
            setattr(settings, key, prop.default)
    if old.filter and not new.filter:
        settings.use_filter = False
    if old.harmony != "OFF" and new.harmony == "OFF" and hasattr(settings, "harmony"):
        settings.harmony = "OFF"


def _rename(gp, gp_layer, settings, name):
    old, new = gp_layer.name, web_io._unique_layer(gp, name)
    for material in gp.materials:
        if material is not None and material.gp2m_layer == old:
            material.gp2m_layer = new
    gp_layer.name = new
    settings.name = new
    tree = node_tree.tree_of(gp)
    for node in tree.nodes if tree is not None else ():
        if node.bl_idname == node_tree.TRACK and node.layer == old:
            node.layer = new


# --- Instruments ---------------------------------------------------------------------------

class _Sounds(dict):
    """The recordings of the project, loaded in Blender when something plays them."""

    def __init__(self, found):
        super().__init__(found)

    def __getitem__(self, ident):
        sound = super().__getitem__(ident)
        for material in bpy.data.materials:  # it is here already
            kept = material.get(web_io.WEB_SOUND)
            if kept is not None and len(kept) == 2 and kept[0] == ident \
                    and material.gp2m_sample is not None and material.gp2m_sample.name == kept[1]:
                return material.gp2m_sample, sound.root, sound.loop is not None
        return web_io._load_sound(sound), sound.root, sound.loop is not None


def _key_of(material):
    """The instrument of a material as ``Stroke.instrument`` has it."""
    if material.gp2m_instrument in ("SAMPLE", "LIBRARY"):
        kept = material.get(web_io.WEB_SOUND)
        return kept[0] if kept is not None and len(kept) == 2 else ""
    return material.gp2m_instrument


def _slots(comp, name, layer, names):
    """The instruments the layer has, as the cache of ``web_io._slot_for``."""
    cache = {}
    for index, material in board.layer_instruments(comp, name):
        cache.setdefault((name, _key_of(material), -1), index)
    places = {m.name: i for i, m in enumerate(comp.data.materials) if m is not None}
    for number, (block, material) in enumerate(zip(layer.materials, names)):
        if material in places:
            cache[(name, block["inst"], number)] = places[material]
    return cache


def _levels(comp, gp_layer, layer, before, after):
    """The volumes of its instruments that changed in the app."""
    if before is None or after is None:
        return

    def read(entry):
        return {v.get("inst"): 0.0 if v.get("muted") else v.get("vol", 1.0)
                for v in entry.get("levels") or [] if isinstance(v, dict)}
    was, now = read(before), read(after)
    for index, material in board.layer_instruments(comp, gp_layer.name):
        key = _key_of(material)
        web = web_project.ADDON_TO_WEB.get(key, key)
        if web in now and not live_merge.same(was.get(web, 1.0), now[web]):
            material.gp2m_volume = now[web]


# --- Strokes -------------------------------------------------------------------------------

def _heard_frame(gp_layer, layer, scene):
    """The keyframe with the strokes of ``layer.strokes``."""
    frames = [f for f in gp_layer.frames if f.drawing is not None]
    if len(frames) == 1:
        return frames[0]
    seconds = next((t for t, strokes in layer.takes or [] if strokes is layer.strokes), 0.0)
    number = scene.frame_start + int(round(seconds * web_io._scene_fps(scene)))
    return next((f for f in frames if f.frame_number == number), None)


def _some_strokes(gp_layer, layer, was, now, comp, sounds, cache, offset, everything, sections,
                  scene):
    """Only the strokes that changed, in the drawing that is there. False when it cannot be
    told which ones they are."""
    if everything or sections or len(layer.strokes) != len(now):
        return False
    frame = _heard_frame(gp_layer, layer, scene)
    if frame is None or len(frame.drawing.strokes) != len(was):
        return False
    drawing = frame.drawing
    places = {stroke["id"]: i for i, stroke in enumerate(was)}
    moved, fresh, kept = [], [], set()
    for raw, stroke in zip(now, layer.strokes):
        index = places.get(raw["id"])
        if index is None:
            fresh.append(stroke)
            continue
        old = was[index]
        kept.add(index)
        if live_merge.same(old, raw):
            continue
        plain = not stroke.filled and not stroke.cyclic and all(
            live_merge.same(old.get(k), raw.get(k)) for k in old.keys() | raw.keys()
            if k not in POINTS_KEYS)
        if plain and len(drawing.strokes[index].points) == len(stroke.x):
            moved.append((index, stroke))
        else:
            kept.discard(index)
            fresh.append(stroke)

    def slot(stroke):
        return web_io._slot_for(comp, gp_layer.name, stroke.instrument, sounds, cache, layer,
                                stroke.material)
    slots = [(index, stroke, slot(stroke)) for index, stroke in moved]
    more = [slot(stroke) for stroke in fresh]
    frame = _heard_frame(gp_layer, layer, scene)  # (the slots may have moved the data)
    drawing = frame.drawing
    if slots:
        _move(drawing, slots, offset)
    gone = [i for i in range(len(was)) if i not in kept]
    if gone:
        if len(gone) == len(was):
            drawing.remove_strokes()
        else:
            drawing.remove_strokes(indices=gone)
    web_io._add_strokes(drawing, fresh, more, offset)
    drawing.tag_positions_changed()
    return True


def _move(drawing, changed, offset):
    """New points, width, opacity and instrument for strokes with as many points as before."""
    attrs, count = drawing.attributes, len(drawing.strokes)
    offsets = np.empty(count + 1, np.int32)
    drawing.curve_offsets.foreach_get("value", offsets)
    points = int(offsets[-1])

    def change(name, width, key, value_of, per_stroke=False, kind=np.float32):
        attr = attrs.get(name)
        if attr is None:
            return
        data = np.empty((count if per_stroke else points) * width, kind)
        attr.data.foreach_get(key, data)
        table = data.reshape(-1, width)
        for index, stroke, slot in changed:
            value = value_of(stroke, slot)
            if value is not None:
                where = index if per_stroke else slice(offsets[index], offsets[index + 1])
                table[where] = np.asarray(value).reshape(-1, width)
        attr.data.foreach_set(key, data)

    def position(stroke, _slot):
        return np.column_stack([np.asarray(stroke.x) + offset[0], np.zeros(len(stroke.x)),
                                np.asarray(stroke.z) + offset[1]])

    def opacity(stroke, _slot):
        return stroke.opacities if stroke.opacities is not None \
            else np.full(len(stroke.x), stroke.opacity)
    change("position", 3, "vector", position)
    change("radius", 1, "value", lambda st, _slot: st.radius)
    change("opacity", 1, "value", opacity)
    change("delta_time", 1, "value", lambda st, _slot: st.times)
    change("material_index", 1, "value", lambda _st, slot: slot, True, np.int32)


def _all_strokes(gp_layer, layer, comp, sounds, cache, offset, scene, project):
    """Every stroke of the layer again. Its silent drawings stay, without sections."""
    first = min((f.frame_number for f in gp_layer.frames), default=min(1, scene.frame_start))
    drawings = web_io._keyframes(layer, first, scene)
    if project.sections is None and len(drawings) > 1:
        drawings = [(n, strokes) for n, strokes in drawings if strokes is layer.strokes]
    for number, strokes in drawings:
        slots = [web_io._slot_for(comp, gp_layer.name, st.instrument, sounds, cache, layer,
                                  st.material) for st in strokes]
        frame = next((f for f in gp_layer.frames if f.frame_number == number), None)
        drawing = (frame or gp_layer.frames.new(number)).drawing
        if len(drawing.strokes):
            drawing.remove_strokes()
        web_io._add_strokes(drawing, strokes, slots, offset)
        drawing.tag_positions_changed()


def _order(comp, project, wanted):
    """The layers in the order of the app (not when they are in groups of their own)."""
    gp = comp.data
    layers = board.user_layers(gp)
    if any(board.ancestors(layer) for layer in layers):
        return
    ids = {item.name: item.web_id for item in gp.gp2m_layers if not item.is_group}
    names = {ids.get(layer.name): layer.name for layer in layers}
    order = [names[i] for i in wanted if i in names]
    if [layer.name for layer in layers if layer.name in order] == order:
        return
    for name in order:  # bottom to top: each one over the ones before
        gp.layers.move_top(gp.layers[name])


# --- Automation and Scrivania --------------------------------------------------------------

def _automation(comp, scene, project, old, before, after):
    """The volumes, the pans and the effects that move in time."""
    gp = comp.data
    was, now = ((state.get("desk") or {}).get("auto") or {} for state in (before, after))
    layers_was, layers_now = _items(before.get("layers")), _items(after.get("layers"))
    names = {item.web_id: item.name for item in gp.gp2m_layers if not item.is_group}
    todo = []
    for layer in project.layers:
        ident = layer.ident
        keys = (f"v:{ident}", f"p:{ident}")
        effects = [(states.get(ident) or {}).get("fxAuto") for states in (layers_was, layers_now)]
        same = all(live_merge.same(was.get(k), now.get(k)) for k in keys)
        if (same and live_merge.same(*effects)) or ident not in names:
            continue
        settings = props.find_layer_settings(gp, names[ident])
        gp_layer = gp.layers.get(names[ident])
        if settings is None or gp_layer is None:
            continue
        volume, pan = project.automation(ident)
        if volume is None and keys[0] in was:
            curves.remove(gp, gp_layer.path_from_id("opacity"))
            curves.remove(gp, settings.path_from_id("clip_volume"))
            gp_layer.opacity = layer.volume
        if pan is None and keys[1] in was:
            curves.remove(gp, settings.path_from_id("clip_pan"))
        for name in (old[ident].auto if ident in old else {}):
            if name not in layer.auto:
                curves.remove(gp, settings.path_from_id(name))
        layer.materials = []  # the instruments keep theirs
        todo.append((gp_layer, layer))
    if todo:
        web_io._restore_automation(comp, scene, project, todo)


def _desk(comp, before, after, project):
    gp = comp.data
    tree = node_tree.tree_of(gp)
    was, now = before.get("desk"), after.get("desk")
    audio = live_merge.same(before.get("audio") or [], after.get("audio") or [])
    if tree is None and (isinstance(now, dict) or project.audio):
        web_io._audio_in(project, node_tree.track_ids(gp))
        node_tree.ensure_tree(comp, project.desk)
        return
    if isinstance(now, dict) and not (audio and live_merge.same(was, now)) \
            and not (audio and _same_graph(tree, was or {}, now)):
        web_io._audio_in(project, node_tree.track_ids(gp), audio_sounds(tree))
        node_tree.from_desk(tree, project.desk, gp)
    if tree is not None:
        node_tree.sync_tracks(gp)
        instruments.sync(comp)


def audio_sounds(tree):
    """The sounds of the Traccia audio and File audio nodes, by their track in the app."""
    out = {}
    for node in tree.nodes if tree is not None else ():
        sound = getattr(node, "sound", None)
        ident = getattr(node, "web_id", "")
        if ident and isinstance(sound, bpy.types.Sound):
            out[ident if ident.startswith("AUD:") else "AUD:" + ident] = sound
    return out


def _same_graph(tree, before, after):
    """Nodes moved, numbers turned, wires louder: written on the nodes that are there. False
    when the graph itself changed (it is made again)."""
    rest = ("nodes", "extra", "links")
    if not live_merge.same({k: v for k, v in before.items() if k not in rest},
                           {k: v for k, v in after.items() if k not in rest}):
        return False
    if after.get("ties") and not live_merge.same(before.get("nodes"), after.get("nodes")):
        return False  # the cable ties are kept with the places around them (desk_graph.untied)
    was, now = _items(before.get("extra")), _items(after.get("extra"))
    links_was, links_now = _items(before.get("links")), _items(after.get("links"))
    if was.keys() != now.keys() or links_was.keys() != links_now.keys():
        return False
    made = {n.web_id: n for n in tree.nodes if node_tree._ours(n) and n.web_id}
    made.update({node_tree._frame_id(n): n for n in tree.nodes if node_tree._frame_id(n)})
    turned, louder = [], []
    simple = (node_tree.NOTE, node_tree.VAL, node_tree.VIS)
    for ident, x in now.items():
        if live_merge.same(was[ident], x):
            continue
        node = made.get(ident)
        if node is None or node.bl_idname not in (node_tree.FX, *simple) or not live_merge.same(
                {k: v for k, v in was[ident].items() if k != "set"},
                {k: v for k, v in x.items() if k != "set"}):
            return False
        turned.append((node, x))
    rows = {s.link_id: s for n in tree.nodes if n.bl_idname == node_tree.MIXER
            for s in n.inputs if getattr(s, "link_id", "")}
    for ident, link in links_now.items():
        if live_merge.same(links_was[ident], link):
            continue
        mix = ("vol", "pan", "mute")
        if ident not in rows or not live_merge.same(
                {k: v for k, v in links_was[ident].items() if k not in mix},
                {k: v for k, v in link.items() if k not in mix}):
            return False
        louder.append((rows[ident], link))
    for node, x in turned:
        if node.bl_idname == node_tree.FX:
            node_tree._fx_load(node, x["effect"], x.get("set"))
        else:
            node.load_set(x.get("set"))
    for row, link in louder:
        row.vol, row.pan = float(link.get("vol", 1.0)), float(link.get("pan", 0.0))
        row.mute = bool(link.get("mute"))
    places = before.get("nodes") or {}
    for ident, pos in (after.get("nodes") or {}).items():
        node = made.get(ident)
        if node is not None and not live_merge.same(places.get(ident), pos):
            node.location = (float(pos.get("x", 0)), -float(pos.get("y", 0)))
            if node.bl_idname not in (node_tree.TRACK, "NodeFrame"):
                node.mute = bool(pos.get("m"))
    return True
