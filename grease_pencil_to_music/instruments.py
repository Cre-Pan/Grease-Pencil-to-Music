# SPDX-License-Identifier: GPL-3.0-or-later
"""Strumento nodes of the Scrivania: a track sounds only through the instruments wired in.

The rule of the web app ("a Traccia without a Strumento is silent", ``layer.levels`` and
``layer.off`` of a .doodle) in Blender. A level of a web track is an instrument of the
layer here (one of its materials): wiring a Strumento into a Traccia plays the strokes of
that instrument, and gives the layer that instrument when it has none (taking over the
strokes of an instrument that was unplugged, as the web app does); unplugging it silences
those strokes and writes the instrument in ``off``. Drawing with an instrument the track
has no Strumento for wires one in (a node marked ``auto``).

A layer follows the rule once its settings have ``off`` (``GP2M_LayerSettings.web_plugs``):
the first time the Scrivania meets a layer from before the rule, it wires a Strumento for
every instrument its strokes use, so it sounds as it did. Without a Scrivania nothing
changes. Sample instruments (recorded or imported sounds) are outside the rule.
"""

import json

import bpy
import numpy as np

from . import board, props, synth, web_project


OUTSIDE = ("SAMPLE", "LIBRARY", "VOICE")  # sounds of their own, and Voce: always heard


def ruled(ident):
    """Whether strokes of instrument ``ident`` follow the rule."""
    return ident in synth.INSTRUMENT_BY_ID and ident not in OUTSIDE


def web_name(ident):
    """The web app's name of an add-on instrument."""
    return web_project.ADDON_TO_WEB.get(ident, ident)


def addon_name(web):
    """The add-on instrument of a web app's instrument name (None: unknown)."""
    back = _BACK.get(web)  # first: the web app's TRIANGLE (Triangolo) is not the add-on's
    if back is not None:
        return back
    if web in synth.INSTRUMENT_BY_ID:
        return web
    return web_project.addon_instrument(web, set(synth.INSTRUMENT_BY_ID))


_BACK = {}
for _ident, _web in web_project.ADDON_TO_WEB.items():
    _BACK.setdefault(_web, _ident)


# Until the web app had them too, these synths were written with the name of a recording: in
# an ``off`` list of then ("v" missing) that name may stand for the synth.
_OLD_NAMES = {"SINE": "FLUTE", "TRIANGLE": "OCARINA", "STRINGS": "STRINGS",
              "MARIMBA": "MARIMBA", "DRUM": "SNARE"}
NAMES_VERSION = 2


def _new_names(plugs, strokes):
    """``plugs`` with the ``off`` list of an older file in today's names."""
    if plugs.get("v") == NAMES_VERSION:
        return plugs
    off = [w for w in plugs["off"] if isinstance(w, str)]
    off += [web_name(ident) for ident, old in _OLD_NAMES.items()
            if old in off and ident in strokes and web_name(ident) not in off]
    return {**plugs, "off": off, "v": NAMES_VERSION}


def plugs_of(settings):
    """``{"off": [web names], "on": [add-on ids], ...}`` of a layer, None before the rule."""
    if settings is None or not settings.web_plugs:
        return None
    try:
        plugs = json.loads(settings.web_plugs)
    except ValueError:
        return None
    return plugs if isinstance(plugs, dict) and isinstance(plugs.get("off"), list) else None


def save_plugs(settings, plugs):
    text = json.dumps(plugs, separators=(",", ":"))
    if settings.web_plugs != text:
        settings.web_plugs = text


def track_node(tree, layer_name):
    from .node_tree import TRACK
    return next((n for n in tree.nodes if n.bl_idname == TRACK and n.layer == layer_name), None)


def wired(track):
    """The Strumento nodes wired into a Traccia: ``[(node, link)]``."""
    from .node_tree import INST
    sock = track.inputs.get("Strumenti") if track is not None else None
    if sock is None:
        return []
    return [(link.from_node, link) for link in sock.links
            if link.from_node.bl_idname == INST and not link.is_muted and not link.from_node.mute]


def plugged(gp_data, layer_name):
    """The add-on instruments a layer may sound (None: every one, it is not under the rule)."""
    from .node_tree import tree_of
    tree = tree_of(gp_data)
    if tree is None:
        return None
    settings = props.find_layer_settings(gp_data, layer_name)
    if plugs_of(settings) is None:
        return None
    track = track_node(tree, layer_name)
    if track is None:
        return None
    return {n.instrument for n, _link in wired(track)}


def silent(stroke_instrument, allowed):
    """Whether a stroke of ``stroke_instrument`` is silent under ``allowed`` (see plugged)."""
    return allowed is not None and ruled(stroke_instrument) and stroke_instrument not in allowed


def used(comp, layer_name):
    """The add-on instruments the strokes of a layer use (every keyframe), in slot order."""
    from .reader import material_instrument
    layer = comp.data.layers.get(layer_name)
    if layer is None:
        return []
    materials = list(comp.data.materials)
    slots = set()
    for frame in layer.frames:
        drawing = frame.drawing
        if drawing is None or not len(drawing.strokes):
            continue
        attr = drawing.attributes.get("material_index")
        if attr is None:
            slots.add(0)
            continue
        values = np.zeros(len(attr.data), np.int32)
        attr.data.foreach_get("value", values)
        slots.update(int(v) for v in np.unique(values))
    out = []
    for slot in sorted(slots):
        material = materials[slot] if 0 <= slot < len(materials) else None
        ident = material_instrument(material)
        if ruled(ident) and ident not in out:
            out.append(ident)
    return out


def _slot_of(comp, layer_name, ident, make=False):
    """The material slot of the layer's instrument ``ident`` (made with ``make``), or None."""
    slot = next((i for i, m in board.layer_instruments(comp, layer_name)
                 if m.gp2m_instrument == ident), None)
    if slot is None and make and ruled(ident):
        from .operators import append_instrument
        material = board.instrument_material(synth.INSTRUMENT_BY_ID[ident])
        material.gp2m_layer = layer_name
        slot = append_instrument(comp, material)
    return slot


def move_strokes(comp, layer_name, old, new):
    """The strokes of a layer drawn with instrument ``old`` take ``new`` (every keyframe).
    Returns how many moved."""
    from .reader import material_instrument
    layer = comp.data.layers.get(layer_name)
    if layer is None or old == new:
        return 0
    materials = list(comp.data.materials)
    olds = [i for i, m in enumerate(materials) if material_instrument(m) == old]
    target = None
    moved = 0
    for frame in layer.frames:
        drawing = frame.drawing
        if drawing is None or not len(drawing.strokes):
            continue
        attr = drawing.attributes.get("material_index")
        if attr is None:
            if 0 not in olds:
                continue
            attr = drawing.attributes.new("material_index", "INT", "CURVE")
        values = np.zeros(len(attr.data), np.int32)
        attr.data.foreach_get("value", values)
        hit = np.isin(values, olds)
        if not hit.any():
            continue
        if target is None:
            target = _slot_of(comp, layer_name, new, make=True)
            if target is None:
                return 0
            attr = drawing.attributes.get("material_index")  # the slots moved: read again
            attr.data.foreach_get("value", values)
            olds = [i for i, m in enumerate(comp.data.materials) if material_instrument(m) == old]
            hit = np.isin(values, olds)
        values[hit] = target
        attr.data.foreach_set("value", values)
        drawing.tag_positions_changed()
        moved += int(hit.sum())
    return moved


def _give(comp, layer_name, ident, off):
    """A new instrument plugged into the track takes over the strokes of the first
    unplugged one (as on the web), and the layer has it."""
    for name in list(off):
        old = addon_name(name)
        if old is not None and old != ident and move_strokes(comp, layer_name, old, ident):
            off.remove(name)
            break
    _slot_of(comp, layer_name, ident, make=True)


def retarget(tree, node, old, new):
    """A Strumento changed instrument: the strokes of the tracks it plays come along."""
    comp = tree.composition
    if comp is None:
        return
    for _n, track in [(n, t) for t in tree.nodes if t.bl_idname == node_tree_track()
                      for n, _l in wired(t) if n == node]:
        move_strokes(comp, track.layer, old, new)
        settings = props.find_layer_settings(comp.data, track.layer)
        plugs = plugs_of(settings)
        if plugs is not None and isinstance(plugs.get("on"), list):
            on = [new if i == old else i for i in plugs["on"]]
            save_plugs(settings, {**plugs, "on": sorted(set(on))})


def node_tree_track():
    from .node_tree import TRACK
    return TRACK


def new_strumento(tree, track, ident, auto=True, web_id=None):
    """A Strumento node for ``ident`` wired into ``track``."""
    from .node_tree import INST
    node = tree.nodes.new(INST)
    node.instrument = ident
    node.auto = auto
    if web_id:
        node.web_id = web_id
    n = len(track.inputs["Strumenti"].links)
    x, y = track.location.x - 260.0, track.location.y - 40.0 - 120.0 * n
    beside = sorted((other.location.y for other in tree.nodes if other.bl_idname == INST
                     and other != node and abs(other.location.x - x) < 200.0), reverse=True)
    for there in beside:  # below the ones already in that column, never over them
        if abs(there - y) < 100.0:
            y = there - 120.0
    node.location = (x, y)
    tree.links.new(node.outputs[0], track.inputs["Strumenti"])
    return node


def sync(comp):
    """Bring the Strumenti of every Traccia up to date (see the module). Returns whether
    something changed."""
    from .node_tree import is_shared, tree_of
    gp = comp.data
    tree = tree_of(gp)
    from . import beat
    if tree is None or beat.is_beat(comp.gp2m) or is_shared(comp):
        return False
    changed = False
    for layer in board.user_layers(gp):
        settings = props.find_layer_settings(gp, layer.name)
        track = track_node(tree, layer.name)
        if settings is None or track is None or track.inputs.get("Strumenti") is None:
            continue
        plugs = plugs_of(settings)
        strokes = used(comp, layer.name)
        if plugs is None:  # a layer from before the rule: it keeps sounding as it did
            have = {n.instrument for n, _l in wired(track)}
            for ident in strokes:
                if ident not in have:
                    new_strumento(tree, track, ident)
            plugs = {"v": NAMES_VERSION, "off": [], "on": sorted({n.instrument for n, _l in wired(track)})}
            save_plugs(settings, plugs)
            changed = True
            continue
        plugs = _new_names(plugs, strokes)
        now = {n.instrument for n, _l in wired(track)}
        off = [w for w in plugs.get("off") if isinstance(w, str)]
        before = plugs.get("on")
        gone = {n.instrument for n, _l in wired(track)
                if n.auto and n.instrument not in strokes and len(n.outputs[0].links) == 1}
        if isinstance(before, list):
            before = [i for i in before if i not in gone]
            for ident in set(before) - now:  # unplugged: its strokes are silent
                if web_name(ident) not in off:
                    off.append(web_name(ident))
            for ident in now - set(before):  # plugged in: the layer has it, it is not off
                _give(comp, layer.name, ident, off)
                if web_name(ident) in off:
                    off.remove(web_name(ident))
            strokes = used(comp, layer.name)
        for node, _link in wired(track):  # an automatic Strumento goes with its last stroke
            if node.auto and node.instrument not in strokes and len(node.outputs[0].links) == 1:
                now.discard(node.instrument)
                tree.nodes.remove(node)
        off_idents = {addon_name(w) for w in off}
        for ident in strokes:  # drawn with an instrument it has no Strumento for
            if ident not in now and ident not in off_idents:
                new_strumento(tree, track, ident)
                now.add(ident)
        new = {**plugs, "off": off, "on": sorted(now)}
        if new != plugs:
            save_plugs(settings, new)
            changed = True
    return changed


def levels(tree, layer_name):
    """``layer.levels`` of the web app for a layer: one per Strumento wired in."""
    track = track_node(tree, layer_name)
    return [{"id": node.level_of(track), "inst": node.web_inst_name()}
            for node, _link in wired(track)]


def web_gaps(project):
    """Sounds of their own (Campione, Libreria...) are outside the rule here, not in the web
    app: each one a ruled track draws with gets its level, Strumento and wire in the .doodle
    (made again the same, ids from the track and the sound)."""
    desk = project.desk
    if not isinstance(desk, dict):
        return
    for layer in project.layers:
        plugs = layer.plugs
        if not isinstance(plugs, dict) or not layer.ident:
            continue
        have = {v.get("inst") for v in plugs.get("levels") or []} | set(plugs.get("off") or [])
        for inst in dict.fromkeys(st.instrument for st in layer.strokes):
            if inst in have or addon_name(inst) is not None and ruled(addon_name(inst)):
                continue
            tag = "".join(c for c in f"{layer.ident}{inst}" if c.isalnum())[-24:]
            node, level = f"x{tag}", f"v{tag}"
            plugs.setdefault("levels", []).append({"id": level, "inst": inst})
            extra, links = desk.setdefault("extra", []), desk.setdefault("links", [])
            if not any(x.get("id") == node for x in extra):  # (kept from the last import)
                extra.append({"id": node, "kind": "inst", "inst": inst, "auto": True})
            if not any(w.get("from") == node and w.get("to") == layer.ident for w in links):
                links.append({"id": f"w{tag}", "from": node, "out": "i", "to": layer.ident,
                              "port": level})
            have.add(inst)


def schedule(comp_name):
    """Sync after the tree changed (not inside its update)."""
    def tick():
        comp = bpy.data.objects.get(comp_name)
        if comp is not None and getattr(comp, "gp2m", None) is not None:
            try:
                if sync(comp):
                    from . import handlers
                    handlers.mark_data_dirty(comp.data)
            except Exception as error:  # noqa: BLE001 - never stop the editing
                print(f"[Doodle Music] Strumenti: {error!r}")
        return None
    bpy.app.timers.register(tick, first_interval=0.05)
