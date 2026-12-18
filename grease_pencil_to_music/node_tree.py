# SPDX-License-Identifier: GPL-3.0-or-later
"""The Scrivania in Blender: a node tree of its own, the same graph as the web app's desk.

Every composition can have one ``DoodleMusicTree`` (``GreasePencil.gp2m_tree``). Its nodes
are views: a Traccia shows a layer of the composition (its settings stay where they are,
in ``gp2m_layers``), Mixer, Speaker and Esporta are the nodes of the web desk. Nodes the
add-on does not have yet (effects, notes, values...) come in as "web" nodes that keep
their data, so a project opened from the web and saved again loses nothing.

The tree is read as the web app's ``state.desk`` (:func:`to_desk`) and walked by
:func:`desk_graph.routes`: a layer that does not reach a Speaker is silent
(``props.layer_silent``), the others get the gain and pan of their wires
(``engine.layer_bus``).
"""

import hashlib
import json

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty, StringProperty

from . import board, desk_graph, props, web_project

TREE = "DoodleMusicTree"
AUDIO = "DoodleSocketAudio"
TRACK, MIXER, SPEAKER, EXPORT, WEB = ("DoodleTrackNode", "DoodleMixerNode", "DoodleSpeakerNode",
                                       "DoodleExportNode", "DoodleWebNode")
FX, MIX, NOTE = "DoodleFxNode", "DoodleMixNode", "DoodleNoteNode"
KIND_OF = {MIXER: "mixer", SPEAKER: "speaker", EXPORT: "export", FX: "fx", MIX: "mix"}
OURS = (TRACK, MIXER, SPEAKER, EXPORT, WEB, FX, MIX, NOTE)
NOTE_NAMES = {"transpose": "Trasponi", "human": "Umanizza", "scale": "Scala",
              "quant": "Quantizza", "chord": "Accordi", "arp": "Arpeggiatore"}
# What each Note node shows (the web app's deskNoteControls).
NOTE_PARAMS = {"transpose": ("semi", "octs"), "human": ("time", "vel"), "scale": ("scale",),
               "quant": ("grid", "amount"), "chord": ("chord",),
               "arp": ("order", "step", "oct", "gate")}
GRIDS = (("1", "1/4", "", 1.0), ("0.5", "1/8", "", 0.5), ("0.3333", "1/8 terzina", "", 1 / 3),
         ("0.25", "1/16", "", 0.25), ("0.125", "1/32", "", 0.125))
FRAME_KINDS = ("frame", "text")  # Cornice and Appunti: Blender's own Frame node

# The effects a node can be (deskFxDefs of the web app): the DJ filter, a reverb send, and the
# effects of a layer (not the canon, read from the notes), each with the layer settings it uses.
FX_NAMES = {"filter": "Filtro", "reverb": "Riverbero", "use_echo": "Eco", "use_lofi": "Lo-fi",
            "use_varispeed": "Varispeed", "use_vinyl": "Stop disco", "use_repeat": "Ripetitore",
            "use_gate": "Gate / Tremolo", "use_distortion": "Distorsione",
            "use_modulation": "Modulazione", "use_vocal": "Voce", "use_pitch": "Intonazione",
            "use_grain": "Grani", "use_freeze": "Freeze", "use_eq": "EQ",
            "use_comp": "Compressore", "use_stereo": "Stereo"}
FX_PARAMS = {"filter": ("filter_type", "filter_cutoff", "filter_resonance", "filter_mix"),
             "reverb": ("reverb_mix",),
             **{k: v for k, v in web_project.FX_SWITCHES.items() if k != "use_canon"}}
WEB_FILTER = {"type": "filter_type", "cutoff": "filter_cutoff", "res": "filter_resonance",
              "mix": "filter_mix"}
FX_WEB_DEFAULTS = {"filter_type": "LOWPASS", "filter_cutoff": 0.5, "filter_resonance": 0.2,
                   "filter_mix": 1.0, "reverb_mix": 0.5}  # DESK_FX_DEFAULT of the web app
NODE_OF = {kind: idname for idname, kind in KIND_OF.items()}

# The colours of the web app's wires (one colour per type of data): audio green, the audio
# of several tracks (after a Mixer) a darker green, values grey.
GREEN = (0.20, 0.78, 0.35, 1.0)
DARK_GREEN = (0.12, 0.52, 0.24, 1.0)
GREY = (0.56, 0.56, 0.58, 1.0)

# Names of the web nodes the add-on keeps but does not play yet (web app's DESK_KIND).
WEB_NAMES = {
    "fx": "Effetto", "mod": "Modificatore", "mix": "Mix A/B", "meter": "Visualizzatore",
    "spectrum": "Spettro", "sand": "Sabbia", "scope": "Fase", "weave": "Trama",
    "lfo": "Oscillatore", "num": "Numero", "steps": "Passi", "rand": "Casuale",
    "inv": "Inverti", "shift": "Trasla", "env": "Inviluppo", "tele": "Teletrasporto",
    "arp": "Arpeggiatore", "chord": "Accordi", "quant": "Quantizza", "transpose": "Trasponi",
    "human": "Umanizza", "scale": "Scala", "prog": "Progressione", "gen": "Generatore",
    "inst": "Strumento", "midiin": "Ingresso MIDI", "text": "Appunti", "frame": "Cornice",
    "image": "Immagine", "voice": "Voce", "video": "Video",
}


# Web nodes with no sound wires (their wires carry notes, instruments or nothing).
SILENT = ("text", "image", "frame", "inst", "midiin", "video")


# --- Which tree, which layers ---------------------------------------------------------

def tree_of(gp_data):
    tree = getattr(gp_data, "gp2m_tree", None)
    return tree if tree is not None and tree.bl_idname == TREE else None


def _gp_of(tree):
    comp = tree.composition
    return comp.data if comp is not None and comp.type == "GREASEPENCIL" else None


def track_ids(gp_data):
    """``[(web id, layer name)]`` of the user layers, top to bottom (Traccia nodes)."""
    out = []
    for layer in reversed(board.user_layers(gp_data)):
        item = props.find_layer_settings(gp_data, layer.name)
        if item is not None and item.web_id:
            out.append((item.web_id, layer.name))
    return out


def layer_name(gp_data, web_id):
    for item in gp_data.gp2m_layers:
        if item.web_id == web_id and not item.is_group:
            return item.name
    return None


def ensure_ids(gp_data):
    """Give every layer an id of its own (new layers, and the copy of a duplicated one)."""
    used = set()
    for item in gp_data.gp2m_layers:
        if item.is_group:
            continue
        if not item.web_id or item.web_id in used:
            item.web_id = desk_graph.new_id("l")
        used.add(item.web_id)


# --- Tree <-> desk -----------------------------------------------------------------------

def _base(tree):
    try:
        base = json.loads(tree.desk_json or "{}")
    except ValueError:
        base = {}
    return base if isinstance(base, dict) else {}


def _data(node):
    try:
        data = json.loads(node.data_json or "{}")
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def _link_id(link, a, b):
    digest = hashlib.sha1(f"{a}>{b}:{link.to_socket.identifier}".encode()).hexdigest()
    return "w" + digest[:10]


def _ours(node):
    return getattr(node, "web_id", None) is not None and node.bl_idname in OURS


def _frame_id(node):
    return node.get("gp2m_web") if node.bl_idname == "NodeFrame" else None


def _fx_set(node):
    """The web app's ``set`` of an effect node."""
    fx, effect = node.fx, node.effect
    if effect == "filter":
        return {web: (getattr(fx, name) if name == "filter_type"
                      else round(float(getattr(fx, name)), 4))
                for web, name in WEB_FILTER.items()}
    if effect == "reverb":
        return {"amount": round(float(fx.reverb_mix), 4)}
    out = {}
    for name in FX_PARAMS[effect]:
        value = getattr(fx, name)
        out[name] = value if isinstance(value, str) else round(float(value), 4) \
            if isinstance(value, float) else value
    return out


def _fx_load(node, effect, values):
    """Set an effect node from the web app's ``effect`` and ``set``."""
    node.effect = effect
    fx = node.fx
    values = values if isinstance(values, dict) else {}
    if effect == "filter":
        for web, name in WEB_FILTER.items():
            value = values.get(web, FX_WEB_DEFAULTS[name])
            try:
                setattr(fx, name, value if name == "filter_type" else float(value))
            except (TypeError, ValueError):
                pass
        return
    if effect == "reverb":
        amount = values.get("amount", FX_WEB_DEFAULTS["reverb_mix"])
        fx.reverb_mix = min(max(float(amount), 0.0), 1.0) \
            if isinstance(amount, (int, float)) else 0.5
        return
    checked = web_project.read_fx({**values, effect: True})
    for name in FX_PARAMS[effect]:
        if name in checked:
            try:
                setattr(fx, name, checked[name])
            except (TypeError, ValueError):
                pass


def to_desk(tree):
    """The tree as the web app's ``state.desk``."""
    base = _base(tree)
    kept = [link for link in base.pop("kept", []) if isinstance(link, dict)]
    nodes = {k: v for k, v in (base.get("nodes") or {}).items() if isinstance(v, dict)}
    extra, links, here = [], [], set()
    for node in tree.nodes:
        ident = _frame_id(node)
        if ident:  # a Cornice or Appunti: Blender's Frame
            here.add(ident)
            pos = dict(nodes.get(ident) or {})
            pos["x"], pos["y"] = round(node.location.x), round(-node.location.y)
            nodes[ident] = pos
            try:
                x = json.loads(node.get("gp2m_data") or "{}")
            except ValueError:
                x = {}
            kind = node.get("gp2m_kind") or "frame"
            x.update(id=ident, kind=kind)
            if node.label:
                x["name"] = node.label
            if kind == "frame":
                x["w"], x["h"] = round(node.width), round(node.height)
            elif node.text is not None:
                x["text"] = node.text.as_string()[:8000]
            extra.append(x)
            continue
        if not _ours(node) or not node.web_id:
            continue
        here.add(node.web_id)
        pos = dict(nodes.get(node.web_id) or {})
        pos["x"], pos["y"] = round(node.location.x), round(-node.location.y)
        if node.mute and node.bl_idname != TRACK:
            pos["m"] = True
        else:
            pos.pop("m", None)
        nodes[node.web_id] = pos
        if node.bl_idname == TRACK:
            continue
        x = _data(node)
        x["id"] = node.web_id
        x["kind"] = node.kind if node.bl_idname in (WEB, NOTE) else KIND_OF[node.bl_idname]
        if node.bl_idname == NOTE:
            x["set"] = {**(x.get("set") if isinstance(x.get("set"), dict) else {}),
                        **node.web_set()}
        if node.bl_idname == FX:
            x["effect"], x["set"] = node.effect, _fx_set(node)
        elif node.bl_idname == MIX:
            x["set"] = {**(x.get("set") if isinstance(x.get("set"), dict) else {}),
                        "fac": round(node.fac, 4)}
        if node.label:
            x["name"] = node.label
        else:
            x.pop("name", None)
        extra.append(x)
    for link in tree.links:
        a, b = link.from_node, link.to_node
        if not (_ours(a) and _ours(b) and a.web_id and b.web_id):
            continue
        sock = link.to_socket
        entry = {"id": getattr(sock, "link_id", "") or _link_id(link, a.web_id, b.web_id),
                 "from": a.web_id, "out": "o", "to": b.web_id}
        if b.bl_idname == MIXER and sock.bl_idname == AUDIO:
            if abs(sock.vol - 1.0) > 1e-4:
                entry["vol"] = round(sock.vol, 4)
            if abs(sock.pan) > 1e-4:
                entry["pan"] = round(sock.pan, 4)
            if sock.mute:
                entry["mute"] = True
        if link.is_muted:
            entry["mute"] = True
        if sock.identifier == "B":
            entry["port"] = "b"
        links.append(entry)
    gp = _gp_of(tree)
    tracks = {t for t, _n in track_ids(gp)} if gp is not None else set()
    alive = here | tracks
    links += [link for link in kept if link.get("from") in alive and link.get("to") in alive]
    seen = list(dict.fromkeys([t for t in base.get("seen") or [] if isinstance(t, str)]
                              + [n.web_id for n in tree.nodes
                                 if getattr(n, "bl_idname", "") == TRACK and n.web_id]))
    desk = {**base, "nodes": {k: v for k, v in nodes.items()
                              if k in alive or k in (base.get("ties") or [])},
            "extra": extra, "links": links, "seen": seen}
    return desk


def from_desk(tree, desk, gp_data):
    """Fill ``tree`` with the graph ``desk`` (the web app's ``state.desk``, or None for a
    new one: Mixer > Speaker > Esporta, every layer in the Mixer)."""
    tracks = track_ids(gp_data)
    desk = desk_graph.layout(desk_graph.wired(desk, [(t, "layer") for t, _n in tracks]),
                             [(t, "layer") for t, _n in tracks])
    tree.nodes.clear()
    made = {}
    names = dict(tracks)
    for ident in desk["seen"]:
        if ident in names:
            node = tree.nodes.new(TRACK)
            node.web_id = ident
            node.layer = names[ident]
            made[ident] = node
    frames = {}
    for x in desk["extra"]:
        if x["kind"] in FRAME_KINDS:
            frames[x["id"]] = _frame_from(tree, x)
            continue
        idname = NOTE if x["kind"] in NOTE_NAMES else NODE_OF.get(x["kind"], WEB)
        if idname == FX and x.get("effect") not in FX_PARAMS:
            idname = WEB  # an effect this add-on does not know: kept as it is
        node = tree.nodes.new(idname)
        node.web_id = x["id"]
        if idname == WEB:
            node.kind = x["kind"]
            node.setup()
        elif idname == FX:
            _fx_load(node, x["effect"], x.get("set"))
        elif idname == NOTE:
            node.kind = x["kind"]
            node.load_set(x.get("set"))
        elif idname == MIX:
            fac = (x.get("set") or {}).get("fac") if isinstance(x.get("set"), dict) else None
            node.fac = float(fac) if isinstance(fac, (int, float)) else 0.5
        data = {k: v for k, v in x.items()
                if k not in ("id", "kind", "name") and not (idname == FX and k in ("effect", "set"))}
        node.data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if isinstance(x.get("name"), str):
            node.label = x["name"]
        made[x["id"]] = node
    for ident, node in made.items():
        pos = desk["nodes"].get(ident) or {}
        node.location = (float(pos.get("x", 0)), -float(pos.get("y", 0)))
        if node.bl_idname != TRACK:
            node.mute = bool(pos.get("m"))
    kept = []
    for link in desk["links"]:
        a, b = made.get(link["from"]), made.get(link["to"])
        out = link.get("out") or "o"
        if a is None or b is None or out != "o" or link.get("param") or not len(a.outputs) \
                or not len(b.inputs):
            kept.append(link)
            continue
        if b.bl_idname == MIXER:
            sock = b.inputs[-1]
            sock.link_id = link["id"]
            sock.vol = float(link.get("vol", 1.0)) if isinstance(link.get("vol"), (int, float)) \
                else 1.0
            sock.pan = float(link.get("pan", 0.0)) if isinstance(link.get("pan"), (int, float)) \
                else 0.0
            sock.mute = bool(link.get("mute"))
            new = tree.links.new(a.outputs[0], sock)
            b.update_rows()
        else:
            sock = b.inputs.get("B") if link.get("port") == "b" and b.inputs.get("B") \
                else b.inputs[0]
            new = tree.links.new(a.outputs[0], sock)
            if link.get("mute"):
                new.is_muted = True
    for ident, frame in frames.items():
        pos = desk["nodes"].get(ident) or {}
        frame.location = (float(pos.get("x", 0)), -float(pos.get("y", 0)))
    base = {k: v for k, v in desk.items() if k not in ("extra", "links", "nodes")}
    base["nodes"] = {k: v for k, v in desk["nodes"].items() if k not in made and k not in frames}
    base["kept"] = kept
    tree.desk_json = json.dumps(base, ensure_ascii=False, separators=(",", ":"))


def _frame_from(tree, x):
    """A Cornice (a box around nodes) or Appunti (a note) of the web desk as a Frame."""
    frame = tree.nodes.new("NodeFrame")
    frame["gp2m_web"], frame["gp2m_kind"] = x["id"], x["kind"]
    data = {k: v for k, v in x.items() if k not in ("id", "kind", "name", "w", "h", "text")}
    frame["gp2m_data"] = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if isinstance(x.get("name"), str):
        frame.label = x["name"]
    frame.shrink = False
    if x["kind"] == "frame":
        frame.width = float(x.get("w") or 480)
        frame.height = float(x.get("h") or 300)
    else:
        frame.width, frame.height = 320.0, 200.0
        text = bpy.data.texts.new(x.get("name") or "Appunti")
        text.write(x.get("text") if isinstance(x.get("text"), str) else "")
        frame.text = text
        frame.label = frame.label or "Appunti"
    return frame


def ensure_tree(comp, desk=None):
    """The composition's tree, made now (from ``desk``, or the default wiring) if missing."""
    gp = comp.data
    tree = tree_of(gp)
    if tree is None:
        props.ensure_layer_settings(gp)
        ensure_ids(gp)
        tree = bpy.data.node_groups.new(f"Scrivania · {comp.name}", TREE)
        tree.composition = comp
        tree.use_fake_user = False
        gp.gp2m_tree = tree
        from_desk(tree, desk, gp)
    return tree


def sync_tracks(gp_data):
    """New layers get their id, a Traccia node and a wire into the first Mixer (as on the
    web desk); Traccia nodes follow the names of their layers."""
    ensure_ids(gp_data)
    tree = tree_of(gp_data)
    if tree is None:
        return
    base = _base(tree)
    seen = set(base.get("seen") or [])
    have = {n.web_id: n for n in tree.nodes if n.bl_idname == TRACK}
    fresh = []
    for ident, name in track_ids(gp_data):
        node = have.get(ident)
        if node is not None:
            if node.layer != name:
                node.layer = name
        elif ident not in seen:
            fresh.append((ident, name))
    if not fresh:
        return
    mixer = next((n for n in tree.nodes if n.bl_idname == MIXER), None)
    tracks = [n for n in tree.nodes if n.bl_idname == TRACK]
    x = min((n.location.x for n in tracks), default=0.0)
    y = min((n.location.y for n in tracks), default=0.0)
    for ident, name in fresh:
        y -= desk_graph.ROW_H + desk_graph.GAP_Y
        node = tree.nodes.new(TRACK)
        node.web_id, node.layer, node.location = ident, name, (x, y)
        if mixer is not None:
            tree.links.new(node.outputs[0], mixer.inputs[-1])
            mixer.update_rows()
        seen.add(ident)
    base["seen"] = list(dict.fromkeys(list(base.get("seen") or []) + [i for i, _n in fresh]))
    tree.desk_json = json.dumps(base, ensure_ascii=False, separators=(",", ":"))


# --- Routes (cached by a signature of the tree) -----------------------------------------

_routes = {}


def _signature(tree, tracks):
    nodes = tuple((n.web_id, n.bl_idname, n.mute, getattr(n, "kind", ""),
                   getattr(n, "data_json", ""), getattr(n, "effect", ""), getattr(n, "fac", 0.0),
                   tuple(sorted(n.web_set().items())) if n.bl_idname == NOTE else (),
                   tuple((s.identifier, s.vol, s.pan, s.mute) for s in n.inputs
                         if s.bl_idname == AUDIO))
                  for n in tree.nodes if _ours(n))
    links = tuple((link.from_node.name, link.to_node.name, link.to_socket.identifier,
                   link.is_muted) for link in tree.links)
    return nodes, links, tuple(tracks), tree.desk_json


def routes(gp_data):
    """``{layer web id: route}`` of the layers that reach a Speaker, or None without tree."""
    tree = tree_of(gp_data)
    if tree is None:
        return None
    tracks = [t for t, _n in track_ids(gp_data)]
    key = _signature(tree, tracks)
    hit = _routes.get(tree.name)
    if hit is not None and hit[0] == key:
        return hit[1]
    result = desk_graph.routes(to_desk(tree), [(t, "layer") for t in tracks])
    _routes[tree.name] = (key, result)
    return result


def routed_off(gp_data, layer_name):
    """True when the composition has a Scrivania and no wire takes the layer to a Speaker."""
    if tree_of(gp_data) is None:
        return False
    item = props.find_layer_settings(gp_data, layer_name)
    if item is None or not item.web_id:
        return False
    try:
        found = routes(gp_data)
    except Exception as error:  # a broken graph must never silence the composition
        print(f"[Doodle Music] Scrivania: {error!r}")
        return False
    return found is not None and item.web_id not in found


def route_effects(gp_data, layer_name):
    """``[{setting: value}]``: what the effect nodes on the wire of a layer do (its first way
    to a Speaker, in order), as layer settings: ``use_echo``, ``delay_mix``..."""
    tree = tree_of(gp_data)
    if tree is None:
        return []
    item = props.find_layer_settings(gp_data, layer_name)
    try:
        found = routes(gp_data) if item is not None and item.web_id else None
    except Exception:
        return []
    route = found.get(item.web_id) if found else None
    if not route or not route["ways"][0]["fx"]:
        return []
    nodes = {n.web_id: n for n in tree.nodes if n.bl_idname == FX}
    out = []
    for ident in route["ways"][0]["fx"]:
        node = nodes.get(ident)
        if node is None:
            continue
        values = {name: getattr(node.fx, name) for name in FX_PARAMS[node.effect]}
        if node.effect == "filter":
            values["use_filter"] = True
        elif node.effect == "reverb":
            values["use_reverb"] = True
        else:
            values[node.effect] = True
        out.append(values)
    return out


def route_notes(gp_data, layer_name):
    """The Note nodes on the wire of a layer (its first way to a Speaker), in order, as the
    web desk has them: ``({"id", "kind", "set"}, ...)``."""
    tree = tree_of(gp_data)
    item = props.find_layer_settings(gp_data, layer_name) if tree is not None else None
    try:
        found = routes(gp_data) if item is not None and item.web_id else None
    except Exception:
        return ()
    route = found.get(item.web_id) if found else None
    if not route:
        return ()
    nodes = {n.web_id: n for n in tree.nodes if n.bl_idname == NOTE}
    return tuple({"id": i, "kind": nodes[i].kind, "set": nodes[i].web_set()}
                 for i in route["ways"][0]["notes"] if i in nodes)


def route_gain(gp_data, layer_name):
    """``(volume, pan)`` the wires of the Scrivania give a layer (1, 0 without tree)."""
    if tree_of(gp_data) is None:
        return 1.0, 0.0
    item = props.find_layer_settings(gp_data, layer_name)
    try:
        found = routes(gp_data) if item is not None and item.web_id else None
    except Exception:
        return 1.0, 0.0
    route = found.get(item.web_id) if found else None
    return (route["vol"], route["pan"]) if route else (1.0, 0.0)


# --- Data types ------------------------------------------------------------------------

def _changed(self, _context):
    tree = self.id_data
    gp = _gp_of(tree) if tree is not None else None
    if gp is not None and hasattr(bpy.types.Object, "gp2m"):  # not while the add-on goes away
        from . import handlers
        handlers.mark_data_dirty(gp)


class DoodleMusicTree(bpy.types.NodeTree):
    """La Scrivania di Doodle Music: tracce, Mixer, Speaker ed Esporta collegati da cavi, come
    nella web app"""

    bl_idname = TREE
    bl_label = "Doodle Music"
    bl_icon = "SOUND"

    composition: PointerProperty(type=bpy.types.Object, name="Composizione",
                                 description="La composizione di cui è la Scrivania")
    desk_json: StringProperty(options={"HIDDEN"},
                              description="Il resto della Scrivania della web app (cavi e "
                              "nodi che qui non si vedono ancora)")

    def update(self):
        _changed(self, None)


class DoodleSocketAudio(bpy.types.NodeSocket):
    """Suono: di una traccia (verde), di più tracce dopo un Mixer (verde scuro)"""

    bl_idname = AUDIO
    bl_label = "Audio"

    link_id: StringProperty(options={"HIDDEN"})
    vol: FloatProperty(name="Volume", default=1.0, min=0.0, max=1.5, update=_changed,
                       description="Il volume di questo ingresso del Mixer")
    pan: FloatProperty(name="Pan", default=0.0, min=-1.0, max=1.0, update=_changed,
                       description="Sinistra o destra, per questo ingresso del Mixer")
    mute: BoolProperty(name="Muto", default=False, update=_changed,
                       description="Silenzia questo ingresso del Mixer")

    def draw(self, _context, layout, node, text):
        if self.is_output or node.bl_idname != MIXER:
            layout.label(text=text)
            return
        if not self.is_linked:
            layout.label(text="Nuovo ingresso")
            return
        source = self.links[0].from_node if self.links else None
        row = layout.row(align=True)
        row.prop(self, "mute", text="", icon="MUTE_IPO_ON" if self.mute else "MUTE_IPO_OFF",
                 emboss=False)
        row.label(text=_title(source) if source is not None else text)
        row.prop(self, "vol", text="", slider=True)
        row.prop(self, "pan", text="", slider=True)

    def draw_color(self, _context, node):
        if node.bl_idname == TRACK:
            return GREEN
        if node.bl_idname == WEB and node.kind in desk_graph.VALUES and self.is_output:
            return GREY
        if node.bl_idname in (FX, MIX, NOTE):
            return GREEN
        return GREEN if node.bl_idname == MIXER and not self.is_output else DARK_GREEN


def _title(node):
    if node.label:
        return node.label
    if node.bl_idname == TRACK:
        return node.layer or "Traccia"
    if node.bl_idname == WEB:
        return WEB_NAMES.get(node.kind, node.kind)
    if node.bl_idname == NOTE:
        return NOTE_NAMES.get(node.kind, "Note")
    if node.bl_idname == FX:
        return FX_NAMES.get(node.effect, "Effetto")
    return node.bl_label


class DoodleNode:
    web_id: StringProperty(options={"HIDDEN"})
    data_json: StringProperty(options={"HIDDEN"})

    @classmethod
    def poll(cls, tree):
        return tree.bl_idname == TREE

    def init(self, _context):
        self.web_id = desk_graph.new_id("x")
        self.setup()

    def copy(self, _node):
        self.web_id = desk_graph.new_id("x")

    def setup(self):
        pass

    def draw_label(self):
        return _title(self)


def _layers_search(self, context, edit_text):
    gp = _gp_of(self.id_data)
    if gp is None:
        return []
    return [layer.name for layer in reversed(board.user_layers(gp))
            if edit_text.lower() in layer.name.lower()]


def _layer_picked(self, _context):
    gp = _gp_of(self.id_data)
    if gp is None:
        return
    item = props.find_layer_settings(gp, self.layer)
    if item is not None and not item.is_group:
        if not item.web_id:
            ensure_ids(gp)
        if self.web_id != item.web_id:
            self.web_id = item.web_id
    _changed(self, None)


class DoodleTrackNode(DoodleNode, bpy.types.Node):
    """Una traccia: un livello della composizione, con il suo volume e il suo Muto"""

    bl_idname = TRACK
    bl_label = "Traccia"
    bl_icon = "OUTLINER_DATA_GP_LAYER"
    bl_width_default = 220

    layer: StringProperty(name="Livello", search=_layers_search, update=_layer_picked,
                          description="Il livello Grease Pencil che questa traccia suona")

    def init(self, _context):
        self.web_id = ""
        self.outputs.new(AUDIO, "Audio")

    def copy(self, _node):
        self.web_id, self.layer = "", ""

    def draw_buttons(self, _context, layout):
        layout.prop(self, "layer", text="", icon="OUTLINER_DATA_GP_LAYER")
        gp = _gp_of(self.id_data)
        item = props.find_layer_settings(gp, self.layer) if gp is not None else None
        gp_layer = gp.layers.get(self.layer) if gp is not None else None
        if item is None or gp_layer is None:
            return
        row = layout.row(align=True)
        row.prop(item, "mute", text="", icon="MUTE_IPO_ON" if item.mute else "MUTE_IPO_OFF")
        row.prop(gp_layer, "opacity", text="Volume", slider=True)


class DoodleMixerNode(DoodleNode, bpy.types.Node):
    """Volume, pan e muto per ogni ingresso; dal Mix escono tutte le tracce insieme"""

    bl_idname = MIXER
    bl_label = "Mixer"
    bl_icon = "SOUND"
    bl_width_default = 300

    def setup(self):
        self.outputs.new(AUDIO, "Mix")
        self.inputs.new(AUDIO, "Ingresso")

    def update(self):
        self.update_rows()

    def update_rows(self):
        """One free input at the bottom, always; free inputs elsewhere go away."""
        inputs = self.inputs
        for sock in list(inputs)[:-1]:
            if not sock.is_linked:
                inputs.remove(sock)
        if not len(inputs) or inputs[-1].is_linked:
            inputs.new(AUDIO, "Ingresso")
        for sock in inputs:
            if sock.is_linked and not sock.link_id:
                sock.link_id = desk_graph.new_id("w")


class DoodleSpeakerNode(DoodleNode, bpy.types.Node):
    """Quello che arriva qui si sente (Play di Blender, Sequencer)"""

    bl_idname = SPEAKER
    bl_label = "Speaker"
    bl_icon = "SPEAKER"

    def setup(self):
        self.inputs.new(AUDIO, "Audio", use_multi_input=True)
        self.outputs.new(AUDIO, "Audio")


class DoodleExportNode(DoodleNode, bpy.types.Node):
    """Esporta quello che senti: WAV, MP3, MIDI o un file per traccia"""

    bl_idname = EXPORT
    bl_label = "Esporta"
    bl_icon = "EXPORT"
    bl_width_default = 200

    def setup(self):
        self.inputs.new(AUDIO, "Audio", use_multi_input=True)

    def draw_buttons(self, _context, layout):
        row = layout.row(align=True)
        for fmt in ("WAV", "MP3", "MIDI"):
            op = row.operator("gp2m.export", text=fmt)
            op.format = fmt
        layout.operator("gp2m.export", text="Tracce separate", icon="NLA").stems = True


class DoodleWebNode(DoodleNode, bpy.types.Node):
    """Un nodo della web app che in Blender non suona ancora: i suoi dati restano nel file,
    il suono gli passa attraverso"""

    bl_idname = WEB
    bl_label = "Nodo della web app"
    bl_icon = "URL"

    kind: StringProperty(options={"HIDDEN"})

    def setup(self):
        if not self.kind or len(self.inputs) or len(self.outputs) or self.kind in SILENT:
            return
        if self.kind in desk_graph.VALUES:
            self.outputs.new(AUDIO, "Valore")
            if self.kind == "env":
                self.inputs.new(AUDIO, "Audio", use_multi_input=True)
            return
        self.inputs.new(AUDIO, "A" if self.kind == "mix" else "Audio",
                        use_multi_input=self.kind != "mix")
        if self.kind == "mix":
            self.inputs.new(AUDIO, "B")
        if self.kind not in desk_graph.ENDS:
            self.outputs.new(AUDIO, "Audio")

    def draw_buttons(self, _context, layout):
        layout.label(text="Si modifica nella web app", icon="INFO")


def _fx_group():
    """The settings an effect node can have: the layer settings of the effects (same names,
    limits and texts), each with an update that plays the composition again."""
    annotations = {}
    for cls in reversed(props.GP2M_LayerSettings.__mro__):
        annotations.update(getattr(cls, "__annotations__", {}))
    wanted = {name for names in FX_PARAMS.values() for name in names}
    out = {}
    for name in sorted(wanted):
        deferred = annotations.get(name)
        if deferred is None or not hasattr(deferred, "keywords"):
            continue
        keywords = {k: v for k, v in deferred.keywords.items() if k not in ("update", "get", "set")}
        if name in FX_WEB_DEFAULTS:
            keywords["default"] = FX_WEB_DEFAULTS[name]
        out[name] = deferred.function(**keywords, update=_changed)
    return type("GP2M_DeskFx", (bpy.types.PropertyGroup,), {"__annotations__": out,
                                                             "__module__": __name__})


GP2M_DeskFx = _fx_group()


def _effect_changed(self, context):
    if self.effect == "reverb" and self.fx.reverb_mix <= 0:
        self.fx.reverb_mix = 0.5
    _changed(self, context)


class DoodleFxNode(DoodleNode, bpy.types.Node):
    """Un effetto sul cavo: tutto il suono che passa di qui (una traccia o un Mixer intero)"""

    bl_idname = FX
    bl_label = "Effetto"
    bl_icon = "SHADERFX"
    bl_width_default = 220

    effect: EnumProperty(name="Effetto", items=[(k, v, "") for k, v in FX_NAMES.items()],
                         default="filter", update=_effect_changed,
                         description="Quale effetto fa questo nodo")
    fx: PointerProperty(type=GP2M_DeskFx)

    def setup(self):
        self.inputs.new(AUDIO, "Audio", use_multi_input=True)
        self.outputs.new(AUDIO, "Audio")

    def draw_buttons(self, _context, layout):
        layout.prop(self, "effect", text="")
        col = layout.column(align=True)
        for name in FX_PARAMS[self.effect]:
            if hasattr(self.fx, name):
                col.prop(self.fx, name)

    def draw_label(self):
        return self.label or FX_NAMES.get(self.effect, "Effetto")


class DoodleMixNode(DoodleNode, bpy.types.Node):
    """Sfuma tra due ingressi, come il nodo Mix di Blender: Fattore 0 = tutto A, 1 = tutto B"""

    bl_idname = MIX
    bl_label = "Mix A/B"
    bl_icon = "MOD_MASK"

    fac: FloatProperty(name="Fattore", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                       update=_changed, description="0 = solo A, 1 = solo B")

    def setup(self):
        self.inputs.new(AUDIO, "A")
        self.inputs.new(AUDIO, "B")
        self.outputs.new(AUDIO, "Audio")

    def draw_buttons(self, _context, layout):
        layout.prop(self, "fac", slider=True)


NOTE_SCALES = [("song", "Del brano", "La scala del brano (anche i suoi cambi di tonalità)"),
               ("MAJOR", "Maggiore", ""), ("MINOR", "Minore", ""), ("DORIAN", "Dorica", ""),
               ("PENTA", "Pentatonica", ""), ("BLUES", "Blues", "")]


class DoodleNoteNode(DoodleNode, bpy.types.Node):
    """Cambia le note delle tracce disegnate prima che suonino (percussioni escluse)"""

    bl_idname = NOTE
    bl_label = "Note"
    bl_icon = "SEQUENCE"
    bl_width_default = 200

    kind: EnumProperty(name="Nodo", items=[(k, v, "") for k, v in NOTE_NAMES.items()],
                       default="transpose", update=_changed)
    semi: bpy.props.IntProperty(name="Semitoni", default=0, min=-24, max=24, update=_changed)
    octs: bpy.props.IntProperty(name="Ottave", default=0, min=-3, max=3, update=_changed)
    time: FloatProperty(name="Tempo", default=0.3, min=0.0, max=1.0, subtype="FACTOR",
                        update=_changed, description="Quanto in anticipo o in ritardo")
    vel: FloatProperty(name="Forza", default=0.3, min=0.0, max=1.0, subtype="FACTOR",
                       update=_changed, description="Quanto più forte o più piano")
    scale: EnumProperty(name="Scala", items=NOTE_SCALES, update=_changed)
    grid: EnumProperty(name="Griglia", items=[g[:3] for g in GRIDS], default="0.25",
                       update=_changed)
    amount: FloatProperty(name="Forza", default=1.0, min=0.0, max=1.0, subtype="FACTOR",
                          update=_changed, description="Quanto le note vanno sulla griglia")
    chord: EnumProperty(name="Accordo", items=[
        ("scale", "Nella scala", ""), ("maj", "Maggiore", ""), ("min", "Minore", ""),
        ("sus", "Sospeso", ""), ("seventh", "Settima", ""), ("fifth", "Quinta", ""),
        ("octave", "Ottava", "")], update=_changed)
    order: EnumProperty(name="Ordine", items=[("up", "Su", ""), ("down", "Giù", ""),
                                               ("updown", "Su e giù", ""), ("random", "Caso", "")],
                        update=_changed)
    step: EnumProperty(name="Passo", items=[g[:3] for g in GRIDS], default="0.25",
                       update=_changed)
    oct: bpy.props.IntProperty(name="Ottave", default=1, min=1, max=4, update=_changed)
    gate: FloatProperty(name="Durata", default=0.8, min=0.05, max=1.0, subtype="FACTOR",
                        update=_changed)

    def setup(self):
        self.inputs.new(AUDIO, "Audio", use_multi_input=True)
        self.outputs.new(AUDIO, "Audio")

    def web_set(self):
        out = {}
        for key in NOTE_PARAMS[self.kind]:
            v = getattr(self, key)
            if key in ("grid", "step"):
                v = next(g[3] for g in GRIDS if g[0] == v)
            out[key] = round(v, 4) if isinstance(v, float) else v
        return out

    def load_set(self, values):
        values = values if isinstance(values, dict) else {}
        for key in NOTE_PARAMS.get(self.kind, ()):
            v = values.get(key)
            if v is None:
                continue
            try:
                if key in ("grid", "step"):
                    v = min(GRIDS, key=lambda g: abs(g[3] - float(v)))[0]
                elif key in ("semi", "octs", "oct"):
                    v = int(round(float(v)))
                elif key in ("time", "vel", "amount", "gate"):
                    v = float(v)
                setattr(self, key, v)
            except (TypeError, ValueError):
                pass

    def draw_buttons(self, _context, layout):
        layout.prop(self, "kind", text="")
        col = layout.column(align=True)
        for key in NOTE_PARAMS[self.kind]:
            col.prop(self, key)

    def draw_label(self):
        return self.label or NOTE_NAMES.get(self.kind, "Note")


# --- Operators and menus ---------------------------------------------------------------

def _composition(context):
    from .operators import active_composition
    return active_composition(context)


class GP2M_OT_desk_open(bpy.types.Operator):
    """Apri la Scrivania della composizione: le tracce e i cavi verso Mixer, Speaker ed
    Esporta, come nella web app"""

    bl_idname = "gp2m.desk_open"
    bl_label = "Apri la Scrivania"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _composition(context) is not None

    def execute(self, context):
        comp = _composition(context)
        tree = ensure_tree(comp)
        sync_tracks(comp.data)
        area = next((a for a in context.screen.areas if a.type == "NODE_EDITOR"
                     and a.ui_type == TREE), None)
        if area is None:
            area = next((a for a in context.screen.areas if a.type == "NODE_EDITOR"), None)
        new_window = area is None
        if area is None:
            bpy.ops.wm.window_new()
            window = context.window_manager.windows[-1]
            area = window.screen.areas[0]
            area.type = "NODE_EDITOR"
        area.ui_type = TREE
        space = area.spaces.active
        space.node_tree = tree
        if new_window:  # the Scrivania alone, without the sidebar of node groups
            space.show_region_ui = False
        return {"FINISHED"}


class GP2M_OT_desk_reset(bpy.types.Operator):
    """Rifai la Scrivania da capo: ogni livello nel Mixer, poi Speaker ed Esporta"""

    bl_idname = "gp2m.desk_reset"
    bl_label = "Rifai la Scrivania"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _composition(context) is not None

    def execute(self, context):
        comp = _composition(context)
        tree = ensure_tree(comp)
        from_desk(tree, None, comp.data)
        from . import handlers
        handlers.mark_data_dirty(comp.data)
        return {"FINISHED"}


def _add_menu(self, context):
    space = context.space_data
    if getattr(space, "tree_type", "") != TREE:
        return
    layout = self.layout
    for idname, label, icon in ((TRACK, "Traccia", "OUTLINER_DATA_GP_LAYER"),
                                (MIXER, "Mixer", "SOUND"), (MIX, "Mix A/B", "MOD_MASK"),
                                (FX, "Effetto", "SHADERFX"), (NOTE, "Note", "SEQUENCE"),
                                (SPEAKER, "Speaker", "SPEAKER"),
                                (EXPORT, "Esporta", "EXPORT")):
        op = layout.operator("node.add_node", text=label, icon=icon)
        op.type = idname
        op.use_transform = True
    layout.separator()
    op = layout.operator("node.add_node", text="Cornice", icon="NODE")
    op.type, op.use_transform = "NodeFrame", True


classes = (GP2M_DeskFx, DoodleMusicTree, DoodleSocketAudio, DoodleTrackNode, DoodleMixerNode,
           DoodleSpeakerNode, DoodleExportNode, DoodleWebNode, DoodleFxNode, DoodleMixNode,
           DoodleNoteNode,
           GP2M_OT_desk_open, GP2M_OT_desk_reset)


def _tree_poll(_self, tree):
    return tree.bl_idname == TREE


def register():
    bpy.types.GreasePencil.gp2m_tree = PointerProperty(
        type=bpy.types.NodeTree, poll=_tree_poll, name="Scrivania",
        description="La Scrivania (albero a nodi Doodle Music) della composizione")
    bpy.types.NODE_MT_add.append(_add_menu)


def unregister():
    bpy.types.NODE_MT_add.remove(_add_menu)
    del bpy.types.GreasePencil.gp2m_tree
    _routes.clear()
