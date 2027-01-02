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
import math

import numpy as np

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty, StringProperty

from . import animix, board, desk_graph, desk_sounds, drive_targets, props, value_nodes, web_project
from .once import once

TREE = "DoodleMusicTree"
AUDIO = "DoodleSocketAudio"
VALUE = "DoodleSocketValue"
INST_SOCKET = "DoodleSocketInst"
INST = "DoodleInstNode"
TRACK, MIXER, SPEAKER, EXPORT, WEB = ("DoodleTrackNode", "DoodleMixerNode", "DoodleSpeakerNode",
                                       "DoodleExportNode", "DoodleWebNode")
FX, MIX, NOTE, VAL = "DoodleFxNode", "DoodleMixNode", "DoodleNoteNode", "DoodleValueNode"
PILOT = "DoodlePilotNode"
VIS = "DoodleVisualNode"
VIS_NAMES = {"meter": ("Visualizzatore", "EVENT_V"), "spectrum": ("Spettro", "SEQ_HISTOGRAM"),
             "scope": ("Fase", "STICKY_UVS_DISABLE"), "sand": ("Sabbia", "PARTICLES"),
             "weave": ("Trama", "TEXTURE")}
METERS = ("meter", "spectrum", "scope")
# The looks of a Trama that Blender draws: each one a visualizer of its own, as in the app.
WEAVE_NAMES = {"fog": "Nuvole", "ribbon": "Nastro", "weave": "Tessuto"}
APP_WEAVES = {"grad": "Sfumature", "lines": "Linee", "checks": "Scacchi", "cuts": "Ritagli"}  # only the app draws them
VIS_KINDS = tuple(VIS_NAMES)  # drawn in Geometry Nodes (visuals.py)
DRIVE = "DoodleDriveNode"
DRIVE_KINDS = tuple(drive_targets.KINDS)  # Luce, Materiale...: only of the add-on (drive.py)
FILE = "DoodleMusicFileNode"  # an imported .wav or .mp3 (music_file.py)
GEN = "DoodleGenNode"  # Generatore: a sound made here (desk_sounds.Generator)
CLIPS = "DoodleAudioNode"  # an audio track of the app (desk_sounds.Clips)
TELE = "DoodleTeleNode"
MOD = "DoodleModNode"
SOURCES = (GEN, CLIPS)  # they sound in the render as a drawn track does
KIND_OF = {GEN: "gen", CLIPS: "audio", TELE: "tele", MOD: "mod", MIXER: "mixer", SPEAKER: "speaker", EXPORT: "export", FX: "fx", MIX: "mix",
           PILOT: "pilot", FILE: "musicfile", INST: "inst"}
OURS = (TRACK, MIXER, SPEAKER, EXPORT, WEB, FX, MIX, NOTE, VAL, PILOT, VIS, DRIVE, FILE,
        INST, GEN, CLIPS, TELE, MOD)
VALUE_NAMES = {"lfo": "Oscillatore", "num": "Numero", "steps": "Passi", "rand": "Casuale",
               "inv": "Inverti", "shift": "Trasla", "env": "Inviluppo", "map": "Mappa",
               "smooth": "Liscia"}
# The numbers of each value node a grey wire can move (deskValueControls of the web app),
# and the ones it only shows.
VALUE_PARAMS = {"lfo": ("rate", "depth", "shape", "rand"), "num": ("value",),
                "steps": ("glide",), "rand": ("glide",), "inv": ("amount",),
                "shift": ("delay", "offset"), "env": ("amount",), "map": ("lo", "hi", "curve", "steps"),
                "smooth": ("time",)}
VALUE_FIXED = {"steps": ("n", "len"), "rand": ("len", "seed"), "env": ("release",)}
# The Note node numbers a grey wire can move.
NOTE_DRIVEN = ("semi", "octs", "time", "vel", "amount", "oct", "gate", "center", "prob", "lo", "hi",
               "reps", "fb", "esemi", "lfac", "gain", "vrand")
NOTE_NAMES = {"transpose": "Trasponi", "human": "Umanizza", "scale": "Scala",
              "quant": "Quantizza", "chord": "Accordi", "arp": "Arpeggiatore",
              "prog": "Progressione", "chance": "Probabilità", "pfilter": "Filtro note",
              "echo": "Eco note", "len": "Lunghezza", "vel": "Forza"}
# What each Note node shows (the web app's deskNoteControls).
NOTE_PARAMS = {"transpose": ("semi", "octs"), "human": ("time", "vel"), "scale": ("scale",),
               "quant": ("grid", "amount"), "chord": ("chord",),
               "arp": ("order", "step", "oct", "gate"),
               "prog": ("giro", "every", "voicing", "rhythm", "bass", "center"), "chance": ("prob",),
               "pfilter": ("keep", "lo", "hi"), "echo": ("etime", "reps", "fb", "esemi"),
               "len": ("lmode", "lfix", "lfac"), "vel": ("gain", "vrand")}
NOTE_GRIDS = ("grid", "step", "etime", "lfix")  # menus of note lengths: their value is in beats
NOTE_INTS = ("semi", "octs", "oct", "center", "lo", "hi", "reps", "esemi")
GRIDS = (("1", "1/4", "", 1.0), ("0.5", "1/8", "", 0.5), ("0.3333", "1/8 terzina", "", 1 / 3),
         ("0.25", "1/16", "", 0.25), ("0.125", "1/32", "", 0.125))
GRID_BEATS = {"2": 2.0, **{g[0]: g[3] for g in GRIDS}}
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
# The modifiers a node can be (the web app's names) and the layer settings of each.
MOD_NAMES = {"fade": "Fade", "array": "Array", "mirror": "Simmetria", "transpose": "Trasponi",
             "jitter": "Umanizza"}
MOD_SWITCH = {"fade": "use_fade", "array": "use_array", "mirror": "use_mirror",
              "transpose": "use_transpose", "jitter": "use_noise"}
MOD_PARAMS = {"fade": ("fade_direction", "fade_scope", "fade_length", "fade_minimum"),
              "array": ("array_count", "array_fill", "array_beats", "array_pitch", "array_unit",
                        "array_decay"),
              "mirror": ("mirror_time", "mirror_pitch", "mirror_keep", "mirror_time_center",
                         "mirror_pitch_center"),
              "transpose": ("transpose_steps", "transpose_unit"),
              "jitter": ("noise_time", "noise_pitch", "noise_width", "noise_scale", "noise_seed")}
NODE_OF = {kind: idname for idname, kind in KIND_OF.items()}

# The colours of the web app (SYS, one colour per type of data): audio green (a darker green
# for the audio of several tracks, after a Mixer), notes indigo, instruments orange, values
# grey, pictures pink; Esporta, which gives a file, slate.
GREEN = (0.204, 0.780, 0.349, 1.0)
DARK_GREEN = (0.12, 0.52, 0.24, 1.0)
GREY = (0.557, 0.557, 0.576, 1.0)
TYPE_COLORS = {"audio": GREEN[:3], "notes": (0.380, 0.333, 0.961), "inst": (1.0, 0.553, 0.157),
               "value": GREY[:3], "visual": (1.0, 0.176, 0.333), "export": (0.333, 0.376, 0.431)}
VISUAL_KINDS = ("meter", "spectrum", "scope", "weave", "sand", "color", "ramp", "tex", "image",
                "video")
NODE_SHADE = (0.16, 0.16, 0.16)  # the colour of a node is its type over this dark grey
NODE_TINT = 0.32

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


def is_shared(comp):
    """True while a copy of a composition (Shift+D...) still shows the Scrivania of the
    original (see :func:`own_tree`)."""
    tree = tree_of(comp.data)
    owner = tree.composition if tree is not None else None
    return owner is not None and owner != comp and owner.name in bpy.data.objects \
        and owner.type == "GREASEPENCIL" and tree_of(owner.data) == tree


def own_tree(comp):
    """Give a copied composition its own Scrivania: with one for two, each took the Strumenti
    of the other away and moved its strokes to other instruments. True when one was made."""
    tree = tree_of(comp.data)
    if tree is None or tree.composition == comp:
        return False
    if not is_shared(comp):  # the original is not there any more
        tree.composition = comp
        return False
    new = tree.copy()
    new.name = f"Scrivania · {comp.name}"
    new.composition = comp
    comp.data.gp2m_tree = new
    for old in tree.nodes:  # Node.copy() gave new ids: here the layers, the wires and the
        node = new.nodes[old.name]  # rest of the desk go by the ones of the original
        if old.bl_idname == TRACK:
            node.layer = old.layer
        if _ours(old) and old.bl_idname != FILE:  # a song has a clip of its own
            node.web_id = old.web_id
        if old.bl_idname == "NodeFrame" and old.text is not None:
            node.text = old.text.copy()
    return True


def own_songs(tree):
    """A desk opened from a file: its songs have clips of their own, also when the desk they
    come from is in this file too."""
    others = {n.web_id for other in bpy.data.node_groups
              if other.bl_idname == TREE and other != tree for n in other.nodes
              if n.bl_idname == FILE}
    for node in tree.nodes:
        if node.bl_idname == FILE and node.web_id in others:
            node.web_id = desk_graph.new_id("x")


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
    held = base.pop("held", None)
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
                x["text"] = node.text.as_string()[:200000]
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
        x["kind"] = node.kind if node.bl_idname in (WEB, NOTE, VAL, VIS, DRIVE) \
            else KIND_OF[node.bl_idname]
        if node.bl_idname in (NOTE, VAL, VIS, DRIVE):
            x["set"] = {**(x.get("set") if isinstance(x.get("set"), dict) else {}),
                        **node.web_set()}
        if node.bl_idname == FX:
            x["effect"], x["set"] = node.effect, _fx_set(node)
        elif node.bl_idname == MIX:
            x["set"] = {**(x.get("set") if isinstance(x.get("set"), dict) else {}),
                        "fac": round(node.fac, 4)}
        elif node.bl_idname in (PILOT, FILE, CLIPS):
            x["set"] = node.web_set()
        elif node.bl_idname == GEN:
            x["set"] = {**(x.get("set") if isinstance(x.get("set"), dict) else {}),
                        **node.web_set()}
        elif node.bl_idname == TELE:
            x["ch"] = node.channel
        elif node.bl_idname == MOD:
            x["m"] = node.web_mod()
            pos.pop("m", None)  # (its switch is its own: off, the strokes pass as they are)
        elif node.bl_idname == WEB and node.kind == "mod" and isinstance(x.get("m"), dict) \
                and x["m"].get("type") in MOD_NAMES:
            # An older add-on gave these strokes to the layers themselves: not twice.
            x["m"] = {**x["m"], "on": False}
        elif node.bl_idname == INST:
            x["kind"], x["inst"] = "inst", node.web_inst_name()
            if node.auto:
                x["auto"] = True
            else:
                x.pop("auto", None)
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
        if a.bl_idname == INST or sock.bl_idname == INST_SOCKET:  # a Strumento into a Traccia
            if a.bl_idname == INST and b.bl_idname == TRACK and sock.bl_idname == INST_SOCKET:
                entry = {"id": a.link_id_of(b) or _link_id(link, a.web_id, b.web_id),
                         "from": a.web_id, "out": "i", "to": b.web_id, "port": a.level_of(b)}
                if link.is_muted:
                    entry["mute"] = True
                links.append(entry)
            continue
        if (link.from_socket.bl_idname == VALUE) != (sock.bl_idname == VALUE):
            continue  # a number into a sound, or a sound into a number: nothing
        if sock.bl_idname == VALUE:  # a grey wire: a value node moves a number
            try:
                ids = json.loads(sock.link_ids or "{}")
            except ValueError:
                ids = {}
            entry = {"id": ids.get(a.web_id) or _link_id(link, a.web_id, b.web_id),
                     "from": a.web_id, "out": "o", "to": b.web_id,
                     "param": param_key(b, sock)}
            if link.is_muted:
                entry["mute"] = True
            links.append(entry)
            continue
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
        if b.bl_idname == TELE:
            entry["port"] = sock.slot
        if a.bl_idname == TELE:
            entry["out"] = link.from_socket.slot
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
    desk_graph.retied(desk, held if isinstance(held, dict) else {})
    return desk


def from_desk(tree, desk, gp_data):
    """Fill ``tree`` with the graph ``desk`` (the web app's ``state.desk``, or None for a
    new one: Mixer > Speaker > Esporta, every layer in the Mixer)."""
    tracks = track_ids(gp_data)
    desk = desk_graph.layout(desk_graph.wired(desk, [(t, "layer") for t, _n in tracks]),
                             [(t, "layer") for t, _n in tracks])
    desk["links"] = desk_graph.slotted(desk)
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
        idname = INST if x["kind"] == "inst" and _inst_known(x.get("inst")) else NOTE if x["kind"] in NOTE_NAMES \
            else VAL if x["kind"] in VALUE_NAMES \
            else VIS if x["kind"] in VIS_KINDS else DRIVE if x["kind"] in DRIVE_KINDS \
            else NODE_OF.get(x["kind"], WEB)
        if idname == FX and x.get("effect") not in FX_PARAMS:
            idname = WEB  # an effect this add-on does not know: kept as it is
        if idname == MOD and (not isinstance(x.get("m"), dict)
                              or x["m"].get("type") not in MOD_NAMES):
            idname = WEB
        node = tree.nodes.new(idname)
        node.web_id = x["id"]
        if idname == WEB:
            node.kind = x["kind"]
            node.setup()
        elif idname == FX:
            _fx_load(node, x["effect"], x.get("set"))
        elif idname in (NOTE, VAL, VIS, DRIVE):
            node.kind = x["kind"]
            node.load_set(x.get("set"))
        elif idname in (PILOT, FILE, GEN, CLIPS):
            node.load_set(x.get("set"))
        elif idname == TELE:
            node.channel = desk_graph.channel(x)
        elif idname == MOD:
            node.load_mod(x["m"])
        elif idname == INST:
            node.load_web(x)
        elif idname == MIX:
            fac = (x.get("set") or {}).get("fac") if isinstance(x.get("set"), dict) else None
            node.fac = float(fac) if isinstance(fac, (int, float)) else 0.5
        data = {k: v for k, v in x.items()
                if k not in ("id", "kind", "name") and not (idname == FX and k in ("effect", "set"))
                and not (idname == INST and k in ("inst", "auto"))}
        node.data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if isinstance(x.get("name"), str):
            node.label = x["name"]
        made[x["id"]] = node
    for ident, node in made.items():
        pos = desk["nodes"].get(ident) or {}
        node.location = (float(pos.get("x", 0)), -float(pos.get("y", 0)))
        if node.bl_idname == MOD:
            node.mute = not node.is_on()
        elif node.bl_idname != TRACK:
            node.mute = bool(pos.get("m"))
    kept = []
    sounding = {id(link) for link, real in _slot_sounds(desk) if real}
    for link in desk["links"]:
        a, b = made.get(link["from"]), made.get(link["to"])
        out = link.get("out") or "o"
        if out == "i" and a is not None and b is not None and a.bl_idname == INST \
                and b.bl_idname == TRACK and b.inputs.get("Strumenti") is not None:
            new = tree.links.new(a.outputs[0], b.inputs["Strumenti"])
            a.remember(b, link["id"], link.get("port") if isinstance(link.get("port"), str)
                       else None)
            if link.get("mute"):
                new.is_muted = True
            continue
        if link.get("param"):
            sock = _param_socket(b, link["param"]) if a is not None and b is not None else None
            if sock is None or out != "o" or not len(a.outputs) \
                    or a.outputs[0].bl_idname != VALUE:
                kept.append(link)
                continue
            new = tree.links.new(a.outputs[0], sock)
            ids = json.loads(sock.link_ids or "{}")
            ids[link["from"]] = link["id"]
            sock.link_ids = json.dumps(ids)
            if link.get("mute"):
                new.is_muted = True
            continue
        tele = [n for n in (a, b) if n is not None and n.bl_idname == TELE]
        if tele:  # into a slot, or out of one
            if a is None or b is None or id(link) not in sounding:
                kept.append(link)  # values, notes, pictures: they stay in the file
                continue
            start = a.slot_socket(a.outputs, out) if a.bl_idname == TELE else \
                a.outputs[0] if out == "o" and len(a.outputs) else None
            if start is None or start.bl_idname != AUDIO:
                kept.append(link)
                continue
        else:
            start = a.outputs[0] if a is not None and len(a.outputs) and out == "o" else None
            if start is not None:
                out = "o"
        if b is not None and b.bl_idname == TELE:
            sock = b.slot_socket(b.inputs, link["port"])
            sock.link_id = link["id"]
            new = tree.links.new(start, sock)
            if link.get("mute"):
                new.is_muted = True
            continue
        if tele:
            out = "o"
        audio_in = [s for s in b.inputs if s.bl_idname == AUDIO] if b is not None else []
        if a is None or b is None or out != "o" or not len(a.outputs) or not audio_in \
                or a.outputs[0].bl_idname != AUDIO:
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
            new = tree.links.new(start, sock)
            b.update_rows()
        else:
            sock = b.inputs.get("B") if link.get("port") == "b" and b.inputs.get("B") \
                else audio_in[0]
            new = tree.links.new(start, sock)
            if link.get("mute"):
                new.is_muted = True
    for ident, frame in frames.items():
        pos = desk["nodes"].get(ident) or {}
        frame.location = (float(pos.get("x", 0)), -float(pos.get("y", 0)))
    base = {k: v for k, v in desk.items() if k not in ("extra", "links", "nodes")}
    base["nodes"] = {k: v for k, v in desk["nodes"].items() if k not in made and k not in frames}
    base["kept"] = kept
    if desk["ties"]:
        base["held"] = desk_graph.untied(desk)
    tree.desk_json = json.dumps(base, ensure_ascii=False, separators=(",", ":"))
    sync_teles(tree)
    refresh(tree)


def _slot_sounds(desk):
    """``[(link, whether it carries sound)]`` of the wires in and out of the Teletrasporti."""
    kind = {x["id"]: x["kind"] for x in desk["extra"]}
    out = []
    for link in desk["links"]:
        if "tele" not in (kind.get(link["from"]), kind.get(link["to"])) or link.get("param"):
            continue
        real = next(iter(desk_graph.through({"extra": desk["extra"], "links": [
            *(w for w in desk["links"] if w is not link), dict(link, id="\0")]})[-1:]), None)
        real = real if real is not None and real["id"] == "\0" else None
        if real is None and kind.get(link["from"]) == "tele":
            out.append((link, True))  # nothing comes in yet: as a new one
            continue
        source = kind.get(real["from"])
        out.append((link, (real.get("out") or "o") in ("o", "r") and source not in
                    desk_graph.VALUES and source not in ("inst", "midiin")))
    return out


def sync_teles(tree):
    """Every Teletrasporto shows an input for each wire it takes, with a free one at the end,
    and an output for each slot of its channel, whichever Teletrasporto it comes in from."""
    channels = {}
    for node in tree.nodes:
        if node.bl_idname == TELE:
            channels.setdefault(node.channel, []).append(node)
    if not channels:
        return
    kept = {}  # the slots taken by what Blender does not show (values, notes, pictures)
    for link in _base(tree).get("kept") or []:
        for node_id, slot in ((link.get("to"), link.get("port")), (link.get("from"), link.get("out"))):
            if desk_graph.is_slot(slot):
                kept.setdefault(node_id, set()).add(slot)
    for nodes in channels.values():
        taken = set().union(*(kept.get(n.web_id, set()) for n in nodes))
        used = {}
        for node in nodes:
            for sock in list(node.inputs)[:-1]:
                if not sock.is_linked:
                    node.inputs.remove(sock)
            for sock in node.inputs:
                if not sock.is_linked:
                    continue
                if not sock.link_id:
                    sock.link_id = desk_graph.new_id("w")
                if not sock.slot or sock.slot in used or sock.slot in taken:
                    sock.slot = ""
                else:
                    used[sock.slot] = sock
        busy = {int(s[1:]) for s in (*used, *taken)} \
            | {int(s.slot[1:]) for n in nodes for s in n.outputs if s.is_linked and s.slot}
        for node in nodes:
            for sock in node.inputs:
                if sock.is_linked and not sock.slot:
                    number = max(busy, default=0) + 1
                    busy.add(number)
                    sock.slot = f"t{number}"
                    used[sock.slot] = sock
            if not len(node.inputs) or node.inputs[-1].is_linked:
                node.inputs.new(AUDIO, "Ingresso")
        for node in nodes:
            for sock in list(node.outputs):
                if sock.slot not in used and not sock.is_linked:
                    node.outputs.remove(sock)
            for slot in sorted(used, key=lambda s: int(s[1:])):
                node.slot_socket(node.outputs, slot)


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


def _known_now(node):
    """Whether a node kept as it came from the app is one this version has."""
    if node.kind == "inst":
        return _inst_known(_data(node).get("inst"))
    if node.kind == "mod":
        m = _data(node).get("m")
        return isinstance(m, dict) and m.get("type") in MOD_NAMES
    return node.kind in ("gen", "tele", *VIS_KINDS)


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
    if any(n.bl_idname == TRACK and n.inputs.get("Strumenti") is None for n in tree.nodes):
        refresh(tree)  # a tree of an earlier version: the Tracce get their Strumenti
    if any(n.bl_idname == WEB and _known_now(n) for n in tree.nodes):
        from_desk(tree, to_desk(tree), gp)  # nodes an earlier version only kept for the app
    from . import instruments
    instruments.sync(comp)
    return tree


def sync_tracks(gp_data):
    """New layers get their id, a Traccia node and a wire into the first Mixer (as on the
    web desk); Traccia nodes follow the names of their layers."""
    ensure_ids(gp_data)
    tree = tree_of(gp_data)
    if tree is None:
        return
    if any(n.bl_idname == TRACK and _param_socket(n, f"v:{n.web_id}") is None
           for n in tree.nodes):
        refresh(tree)  # a tree of an earlier version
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
                   tuple(sorted(n.web_set().items())) if n.bl_idname in (NOTE, VAL) else (),
                   tuple((s.identifier, s.vol, s.pan, s.mute) for s in n.inputs
                         if s.bl_idname == AUDIO))
                  for n in tree.nodes if _ours(n))
    links = tuple((link.from_node.name, link.to_node.name, link.to_socket.identifier,
                   link.is_muted) for link in tree.links)
    return nodes, links, tuple(tracks), tree.desk_json


def routes(gp_data):
    """``{layer web id: route}`` of the layers that reach a Speaker, or None without tree."""
    tree = tree_of(gp_data)
    return once(("routes", tree.name), _find_routes, gp_data, tree) if tree is not None else None


def _find_routes(gp_data, tree):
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


def source_names(gp_data):
    """``{node id: name}`` of the nodes that sound in the render as a track does (Generatore,
    Traccia audio), names no layer has."""
    tree = tree_of(gp_data)
    if tree is None:
        return {}
    used = {layer.name for layer in gp_data.layers}
    out = {}
    for node in tree.nodes:
        if node.bl_idname not in SOURCES or not node.web_id:
            continue
        base = name = _title(node)
        k = 2
        while name in used:
            name, k = f"{base} {k}", k + 1
        used.add(name)
        out[node.web_id] = name
    return out


def sources(gp_data):
    """``[(node, name, route)]`` of the :func:`source_names` nodes that reach a Speaker."""
    tree = tree_of(gp_data)
    return once(("sources", tree.name), _find_sources, gp_data, tree) if tree is not None else []


def _find_sources(gp_data, tree):
    names = source_names(gp_data)
    if not names:
        return []
    nodes = [n for n in tree.nodes if n.bl_idname in SOURCES and n.web_id in names
             and not n.mute and n.ready()]
    desk = to_desk(tree)
    desk["seen"] = [*(desk.get("seen") or []), *names]  # wired by hand only
    found = desk_graph.routes(desk, [(n.web_id, KIND_OF[n.bl_idname]) for n in nodes])
    return [(n, names[n.web_id], found[n.web_id]) for n in nodes if n.web_id in found]


def source_input(gp_data, node, route, sample_rate):
    """``(source, volume, pan, volume along the loop or None, loop seconds)`` of a node of
    :func:`sources`."""
    found = value_graph(gp_data)
    volume, moving = node.part_volume(), None
    if found is not None:
        count = max(LOOP_SAMPLES, int(found[1] * SAMPLES_PER_SECOND))
        moving = _mix_volume(gp_data, route, count)
    return (node.sound_source(found, sample_rate), volume * (route["vol"] if moving is None else 1.0),
            min(max(node.part_pan() + route["pan"], -1.0), 1.0), moving,
            found[1] if found is not None else 0.0)


def route_mods(gp_data, layer_name):
    """The :class:`layer_mods.Stack` of each Modificatore on the wire of a layer, in order."""
    tree = tree_of(gp_data)
    item = props.find_layer_settings(gp_data, layer_name) if tree is not None else None
    if item is None or not item.web_id or item.get("gp2m_beat"):
        return ()
    nodes = {n.web_id: n for n in tree.nodes if n.bl_idname == MOD and not n.mute}
    try:
        route = (routes(gp_data) or {}).get(item.web_id) if nodes else None
    except Exception:
        return ()
    from . import engine
    return tuple(engine.layer_mods(nodes[i].layer_settings())
                 for i in (route["ways"][0]["mods"] if route else ()) if i in nodes)


def route_effects(gp_data, layer_name):
    """``[{setting: value}]``: what the effect nodes on the wire of a layer do (its first way
    to a Speaker, in order), as layer settings: ``use_echo``, ``delay_mix``..."""
    if tree_of(gp_data) is None:
        return []
    item = props.find_layer_settings(gp_data, layer_name)
    try:
        found = routes(gp_data) if item is not None and item.web_id else None
    except Exception:
        return []
    return effects_on(gp_data, found.get(item.web_id) if found else None)


def effects_on(gp_data, route):
    """:func:`route_effects` of a route."""
    tree = tree_of(gp_data)
    if not route or not route["ways"][0]["fx"]:
        return []
    nodes = {n.web_id: n for n in tree.nodes if n.bl_idname == FX}
    found = value_graph(gp_data)
    out = []
    for ident in route["ways"][0]["fx"]:
        node = nodes.get(ident)
        if node is None:
            continue
        values = {name: getattr(node.fx, name) for name in FX_PARAMS[node.effect]}
        moving = {}
        for name, web in fx_moving(node.effect) if found else ():
            count = max(LOOP_SAMPLES, int(found[1] * SAMPLES_PER_SECOND))
            curve = _loop_curve(found, f"f:{ident}:{web}", values[name], count)
            if curve is not None:
                moving[name] = curve
        if moving:
            values["_curves"] = (moving, found[1])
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
    found = value_graph(gp_data)
    out = []
    for i in route["ways"][0]["notes"]:
        if i not in nodes:
            continue
        x = {"id": i, "kind": nodes[i].kind, "set": nodes[i].web_set()}
        curves = {}
        for key in NOTE_PARAMS[x["kind"]] if found else ():
            if key in NOTE_DRIVEN:
                curve = _loop_curve(found, f"f:{i}:{key}", x["set"][key], LOOP_SAMPLES)
                if curve is not None:
                    curves[key] = tuple(round(float(v), 5) for v in curve)
        if curves:
            x["curves"] = curves
        out.append(x)
    return tuple(out)


def route_envelope(gp_data, layer_name):
    """``(volume, pan, loop seconds)``: the Volume and Pan of a Traccia along one loop when
    grey wires move them (each an array or None), or None."""
    found = value_graph(gp_data)
    item = props.find_layer_settings(gp_data, layer_name) if found else None
    layer = gp_data.layers.get(layer_name) if item is not None else None
    if layer is None or not item.web_id:
        return None
    count = max(LOOP_SAMPLES, int(found[1] * SAMPLES_PER_SECOND))
    volume = _loop_curve(found, f"v:{item.web_id}", float(layer.opacity), count)
    pan = _loop_curve(found, f"p:{item.web_id}", float(item.clip_pan), count)
    try:
        route = (routes(gp_data) or {}).get(item.web_id)
    except Exception:
        route = None
    mixed = _mix_volume(gp_data, route, count)
    if mixed is not None:  # the Fattore of a Mix A/B moves: the volume of the wires too
        volume = mixed * (volume if volume is not None else float(layer.opacity))
    if volume is None and pan is None:
        return None
    return volume, pan, found[1]


# --- Values (the grey wires) ----------------------------------------------------------------

_graphs = {}
LOOP_SAMPLES = 256  # samples of a number along one loop (Note nodes)
SAMPLES_PER_SECOND = 200  # of the numbers the sound follows (effects, volume, pan)


def _range_of(tree, key):
    """The limits a number has in Blender (soft ones first), for ``value_nodes.Graph``."""
    parts = key.split(":")
    if parts[0] == "v":
        return 0.0, 1.0
    if len(parts) != 3 or parts[0] != "f":
        return None
    node = next((n for n in tree.nodes if _ours(n) and n.web_id == parts[1]), None)
    if node is None or node.bl_idname == VAL:
        return None
    sock = _param_socket(node, key)
    owner, attr = _owner(node, sock.prop) if sock is not None and sock.prop else (None, "")
    rna = owner.bl_rna.properties.get(attr) if owner is not None else None
    if rna is None or rna.type not in ("FLOAT", "INT"):
        return None
    return float(rna.soft_min), float(rna.soft_max)


def value_graph(gp_data):
    """``(value_nodes.Graph, loop seconds)`` of the composition, or None when no grey wire
    moves a number."""
    tree = tree_of(gp_data)
    return once(("values", tree.name), _find_values, tree) if tree is not None else None


_recorded = {}


def recorded(tree):
    """The keys of the numbers of the nodes with a curve recorded in the app."""
    text = tree.desk_json
    hit = _recorded.get(tree.name)
    if hit is None or hit[0] != text:
        auto = _base(tree).get("auto") if '"auto"' in text else None
        hit = _recorded[tree.name] = (text, frozenset(
            k for k in auto if k.startswith("f:") or k[2:].startswith("AUD:"))
            if isinstance(auto, dict) else frozenset())
    return hit[1]


def _find_values(tree):
    if not any(link.to_socket.bl_idname == VALUE for link in tree.links) \
            and not recorded(tree):
        return None
    comp = tree.composition
    settings = getattr(comp, "gp2m", None) if comp is not None else None
    seconds = float(settings.length) if settings is not None else 8.0
    bpm = float(settings.bpm) if settings is not None else 120.0
    desk = to_desk(tree)
    env = _env_data.get(tree.name, {})
    key = (json.dumps(desk, sort_keys=True), seconds, bpm, env.get("_version", 0))
    hit = _graphs.get(tree.name)
    if hit is not None and hit[0] == key:
        return hit[1]
    ranges = {}

    def range_of(k):
        if k not in ranges:
            ranges[k] = _range_of(tree, k)
        return ranges[k]
    graph = value_nodes.Graph(desk, seconds * bpm / 60.0, range_of)
    graph.env_data = {k: v for k, v in env.items() if k != "_version"}
    _graphs[tree.name] = (key, (graph, seconds))
    return graph, seconds


_env_data = {}  # tree name -> {Inviluppo id: loudness along the loop, "_version": n}
_env_rounds = {}
MAX_ENV_ROUNDS = 3


def follow_envelopes(obj, result):
    """After a render: the loudness of what reaches each Inviluppo (from the layers of
    ``result``). True when it changed, so what the Inviluppi move must sound again (at most
    a few rounds in a row, as on the web desk)."""
    gp = obj.data
    tree = tree_of(gp)
    if tree is None or result is None or obj.gp2m.use_sections:
        return False
    envs = [n for n in tree.nodes if n.bl_idname == VAL and n.kind == "env" and not n.mute]
    store = _env_data.setdefault(tree.name, {})
    if not envs:
        _env_rounds.pop(tree.name, None)
        return False
    sounds = {sound.name: sound.audio for sound in getattr(result, "layers", ()) or ()}
    names = {**dict(track_ids(gp)), **source_names(gp)}
    desk = to_desk(tree)
    desk["seen"] = [*(desk.get("seen") or []), *names]
    tracks = [(t, "layer") for t in names]
    loop = int(round(float(obj.gp2m.length) * result.sample_rate))
    changed = False
    for node in envs:
        reach = desk_graph.routes(desk, tracks, target=node.web_id)
        layers = [names[t] for t in reach if t in names]
        if any(name not in sounds for name in layers):
            continue  # this render did not make all of them (only the active layer)
        if layers:
            mix = sum(np.asarray(sounds[name][:loop], dtype=np.float32) for name in layers)
            env = value_nodes.loudness(mix, result.sample_rate, node.release)
        else:
            env = None
        old = store.get(node.web_id)
        same = (old is None) == (env is None) and (
            env is None or (len(old) == len(env) and np.max(np.abs(old - env)) <= 0.02))
        if not same:
            if env is None:
                store.pop(node.web_id, None)
            else:
                store[node.web_id] = env
            changed = True
    if not changed:
        _env_rounds.pop(tree.name, None)
        return False
    store["_version"] = store.get("_version", 0) + 1
    rounds = _env_rounds.get(tree.name, 0) + 1
    _env_rounds[tree.name] = rounds
    return rounds <= MAX_ENV_ROUNDS


def new_file():
    """What was heard belongs to the trees of the previous file."""
    for kept in (_routes, _graphs, _env_data, _env_rounds, _recorded):
        kept.clear()


def _loop_curve(found, key, base, count):
    if found is None:
        return None
    return found[0].curve(key, base, count)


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
    if route and _moving_mix(gp_data, route):
        return 1.0, route["pan"]  # the volume changes in time: in the envelope
    return (route["vol"], route["pan"]) if route else (1.0, 0.0)


def _moving_mix(gp_data, route):
    """True when a value node moves the Fattore of a Mix A/B on the route."""
    found = value_graph(gp_data)
    return bool(found) and any(found[0].driven(f"f:{m}:fac")
                               for way in route["ways"] for m, _b in way.get("mixes", ()))


def _mix_volume(gp_data, route, count):
    """The volume of a route along one loop when Fattori of Mix A/B move (None if none)."""
    if not route or not _moving_mix(gp_data, route):
        return None
    graph = value_graph(gp_data)[0]
    tree = tree_of(gp_data)
    facs = {n.web_id: n.fac for n in tree.nodes if n.bl_idname == MIX}
    curves = {}
    total = np.zeros(count)
    for way in route["ways"]:
        g = np.full(count, float(way.get("base", way["vol"])))
        for mix, through_b in way.get("mixes", ()):
            if mix not in curves:
                c = graph.curve(f"f:{mix}:fac", facs.get(mix, 0.5), count)
                curves[mix] = np.full(count, facs.get(mix, 0.5)) if c is None else c
            g = g * (curves[mix] if through_b else 1.0 - curves[mix])
        total += g
    return total


# --- Data types ------------------------------------------------------------------------

def _changed(self, _context):
    tree = self.id_data
    gp = _gp_of(tree) if tree is not None else None
    if gp is not None and hasattr(bpy.types.Object, "gp2m"):  # not while the add-on goes away
        from . import handlers
        handlers.mark_data_dirty(gp)


def _sockets_changed(self, context):
    self.value_sockets()
    _changed(self, context)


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
        sync_teles(self)
        _changed(self, None)
        if self.composition is not None:
            from . import instruments
            instruments.schedule(self.composition.name)


class DoodleSocketAudio(bpy.types.NodeSocket):
    """Suono: di una traccia (verde), di più tracce dopo un Mixer (verde scuro)"""

    bl_idname = AUDIO
    bl_label = "Audio"

    link_id: StringProperty(options={"HIDDEN"})
    slot: StringProperty(options={"HIDDEN"})  # of a Teletrasporto: "t1", "t2"...
    vol: FloatProperty(name="Volume", default=1.0, min=0.0, max=1.5, update=_changed,
                       description="Il volume di questo ingresso del Mixer")
    pan: FloatProperty(name="Pan", default=0.0, min=-1.0, max=1.0, update=_changed,
                       description="Sinistra o destra, per questo ingresso del Mixer")
    mute: BoolProperty(name="Muto", default=False, update=_changed,
                       description="Silenzia questo ingresso del Mixer")

    def draw(self, _context, layout, node, text):
        if node.bl_idname == TELE:
            source = node.source_of(self)
            layout.label(text=_title(source) if source is not None else
                         "Nuovo ingresso" if not self.is_output else "Niente in arrivo")
            return
        if self.is_output or node.bl_idname != MIXER:
            layout.label(text=text)
            return
        if not self.is_linked:
            layout.label(text="Nuovo ingresso")
            return
        source = self.links[0].from_node if self.links else None
        row = layout.row(align=False)
        row.prop(self, "mute", text="", icon="MUTE_IPO_ON" if self.mute else "MUTE_IPO_OFF",
                 emboss=False)
        row.label(text=_title(source) if source is not None else text)
        row.prop(self, "vol", text="", slider=True)
        row.prop(self, "pan", text="", slider=True)

    def draw_color(self, context, node):
        if not self.is_output and self.is_linked:  # an input wears what comes in
            link = self.links[0] if self.links else None
            src = link.from_socket if link is not None else None
            if src is not None and src.bl_idname in (AUDIO, VALUE) and src.node != node:
                return src.draw_color(context, src.node)
        if node.bl_idname == TRACK:
            return GREEN
        if node.bl_idname == WEB and node.kind in desk_graph.VALUES and self.is_output:
            return GREY
        if node.bl_idname in (FX, MIX, NOTE, FILE, GEN, CLIPS, MOD):
            return GREEN
        if node.bl_idname == TELE and self.is_output:
            source = node.source_of(self)
            if source is not None:
                return DARK_GREEN if source.bl_idname in (MIXER, SPEAKER) else GREEN
        return GREEN if node.bl_idname == MIXER and not self.is_output else DARK_GREEN


def _owner(node, path):
    """``(owner, attribute)`` of the number a value socket stands for: ``fx:name`` (the
    settings of an effect node), ``layer:name`` (the Grease Pencil layer of a Traccia),
    ``item:name`` (its Doodle Music settings), else a property of the node."""
    where, _sep, attr = path.rpartition(":")
    if where == "fx":
        return node.fx, attr
    if where in ("layer", "item"):
        gp = _gp_of(node.id_data)
        if gp is None or not getattr(node, "layer", ""):
            return None, attr
        owner = gp.layers.get(node.layer) if where == "layer" \
            else props.find_layer_settings(gp, node.layer)
        return owner, attr
    return node, attr


class DoodleSocketValue(bpy.types.NodeSocket):
    """Un numero (grigio): un Valore lo muove lungo il loop, come i cavi grigi della web app"""

    bl_idname = VALUE
    bl_label = "Valore"

    key: StringProperty(options={"HIDDEN"})  # the web app's name of the number
    prop: StringProperty(options={"HIDDEN"})  # where the number is (see _owner)
    link_ids: StringProperty(options={"HIDDEN"})  # {from node: web link id}

    def draw(self, _context, layout, node, text):
        if self.is_output or self.is_linked or not self.prop:
            layout.label(text=text)
            return
        owner, attr = _owner(node, self.prop)
        if owner is None or not hasattr(owner, attr):
            layout.label(text=text)
            return
        key = param_key(node, self)
        if key in recorded(node.id_data):
            layout.label(text=f"{text}: curva dell'app", icon="FCURVE")
            op = layout.operator("gp2m.desk_forget_curve", text="", icon="X")
            op.tree, op.key = node.id_data.name, key
            return
        layout.prop(owner, attr, text=text, slider=True)

    def draw_color(self, _context, _node):
        return GREY


def param_key(node, sock):
    """The web app's key of the number of a value socket (``v:<track>``, ``f:<node>:<name>``)."""
    if node.bl_idname in (TRACK, CLIPS):
        return f"{sock.key}:{node.web_id}"
    return f"f:{node.web_id}:{sock.key}"


def _param_socket(node, key):
    for sock in node.inputs:
        if sock.bl_idname == VALUE and param_key(node, sock) == key:
            return sock
    return None


def _value_inputs(node, specs):
    """Value sockets ``[(key, prop, label, multi)]`` on ``node``, after its audio inputs:
    the ones it has keep their wires, the others go away."""
    want = {spec[0]: spec for spec in specs}
    for sock in list(node.inputs):
        if sock.bl_idname == VALUE and sock.key not in want:
            node.inputs.remove(sock)
    have = {sock.key for sock in node.inputs if sock.bl_idname == VALUE}
    for key, prop, label, multi in specs:
        if key in have:
            continue
        sock = node.inputs.new(VALUE, label, identifier="v_" + key, use_multi_input=multi)
        sock.key, sock.prop = key, prop


def node_type(node):
    """The type of data a node gives (``nodeType`` of the web app): its colour."""
    idname = node.bl_idname
    if idname in (TRACK, NOTE, MOD):
        return "notes"  # a drawn track is notes (the sound is its instrument's)
    if idname in (MIXER, FX, MIX, SPEAKER, FILE, GEN, CLIPS, TELE):
        return "audio"
    if idname in (EXPORT, PILOT, DRIVE):
        return "export"
    if idname == VAL:
        return "value"
    if idname == VIS:
        return "visual"
    if idname == INST:
        return "inst"
    if idname == WEB:
        kind = node.kind
        if kind in desk_graph.VALUES:
            return "value"
        if kind in VISUAL_KINDS:
            return "visual"
        if kind == "inst":
            return "inst"
        if kind in ("mod", "midiin") or kind in desk_graph.NOTE_FX:
            return "notes"
        if kind in ("mixer", "mix", "fx", "tele", "speaker", "audio", "gen", "voice"):
            return "audio"
    return None


def tint(kind):
    rgb = TYPE_COLORS[kind]
    return tuple(NODE_SHADE[i] + (rgb[i] - NODE_SHADE[i]) * NODE_TINT for i in range(3))


def paint(node):
    """Node bodies stay grey, as Blender's own nodes: the header of a node made in Python is
    always the theme's red and can't be set, so the type of data shows on sockets and wires.
    A body tinted by an earlier version goes back to grey; a colour given by hand stays."""
    mine = node.get("gp2m_paint")
    if mine is None:
        return
    if node.use_custom_color and mine in TYPE_COLORS \
            and all(abs(a - b) <= 2e-3 for a, b in zip(node.color, tint(mine))):
        node.use_custom_color = False
    del node["gp2m_paint"]


def refresh(tree):
    """Trees made by an earlier version: the value sockets of the Tracce, the colours."""
    for node in tree.nodes:
        if node.bl_idname in (TRACK, MIX) and not any(x.bl_idname == VALUE for x in node.inputs):
            node.value_sockets()
        if node.bl_idname == TRACK and node.inputs.get("Strumenti") is None:
            node.inst_socket()
        if _ours(node):
            paint(node)


def _title(node):
    if node.label:
        return node.label
    if node.bl_idname == TRACK:
        return node.layer or "Traccia"
    if node.bl_idname in (WEB, VIS):
        return WEB_NAMES.get(node.kind, node.kind)
    if node.bl_idname == DRIVE:
        return drive_targets.KINDS.get(node.kind, ("Luce",))[0]
    if node.bl_idname == FILE:
        return node.sound.name if node.sound is not None else "File audio"
    if node.bl_idname == INST:
        inst = synth_label(node.instrument)
        return inst or "Strumento"
    if node.bl_idname == CLIPS:
        return node.sound.name if node.sound is not None else "Traccia audio"
    if node.bl_idname == TELE:
        return f"Teletrasporto {node.channel}"
    if node.bl_idname == MOD:
        return MOD_NAMES.get(node.kind, "Modificatore")
    if node.bl_idname == NOTE:
        return NOTE_NAMES.get(node.kind, "Note")
    if node.bl_idname == FX:
        return FX_NAMES.get(node.effect, "Effetto")
    if node.bl_idname == VAL:
        return VALUE_NAMES.get(node.kind, "Valore")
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
        paint(self)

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
        self.inst_socket()
        self.value_sockets()
        paint(self)

    def inst_socket(self):
        """Strumenti: the instruments the track sounds through (one wire each)."""
        sock = self.inputs.new(INST_SOCKET, "Strumenti", identifier="inst", use_multi_input=True)
        self.inputs.move(len(self.inputs) - 1, 0)
        return sock

    def value_sockets(self):
        _value_inputs(self, [("v", "layer:opacity", "Volume", False),
                             ("p", "item:clip_pan", "Pan", False)])

    def copy(self, _node):
        self.web_id, self.layer = "", ""

    def draw_buttons(self, _context, layout):
        row = layout.row(align=False)
        gp = _gp_of(self.id_data)
        item = props.find_layer_settings(gp, self.layer) if gp is not None else None
        if item is not None:
            row.prop(item, "mute", text="", icon="MUTE_IPO_ON" if item.mute else "MUTE_IPO_OFF")
        row.prop(self, "layer", text="", icon="OUTLINER_DATA_GP_LAYER")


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
        row = layout.row(align=False)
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
            self.outputs.new(VALUE, "Valore")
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


# The effect settings the sound can follow in time (animix: keyframes, value nodes).
FX_MOVING = set(animix.FX_PROPS) | set(animix.PERFORMANCE_PROPS) | set(animix.COLOR_PROPS)
WEB_FX_NAME = {name: web for web, name in WEB_FILTER.items()}
WEB_FX_NAME["reverb_mix"] = "amount"


def fx_moving(effect):
    """``[(setting, web name)]`` of an effect that a grey wire can move."""
    out = []
    for name in FX_PARAMS.get(effect, ()):
        rna = GP2M_DeskFx.bl_rna.properties.get(name)
        if name in FX_MOVING and rna is not None and rna.type in ("FLOAT", "INT"):
            out.append((name, WEB_FX_NAME.get(name, name)))
    return out


def _effect_changed(self, context):
    if self.effect == "reverb" and self.fx.reverb_mix <= 0:
        self.fx.reverb_mix = 0.5
    self.value_sockets()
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
        self.value_sockets()

    def value_sockets(self):
        rna = GP2M_DeskFx.bl_rna.properties
        _value_inputs(self, [(web, "fx:" + name, rna[name].name, False)
                             for name, web in fx_moving(self.effect)])

    def draw_buttons(self, _context, layout):
        layout.prop(self, "effect", text="")
        moving = {name for name, _web in fx_moving(self.effect)}
        col = layout.column(align=False)
        for name in FX_PARAMS[self.effect]:
            if hasattr(self.fx, name) and name not in moving:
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
        self.value_sockets()

    def value_sockets(self):
        _value_inputs(self, [("fac", "fac", "Fattore", False)])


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
                       default="transpose", update=_sockets_changed)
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
    giro: EnumProperty(name="Giro", update=_changed, items=[
        ("pop", "Pop (I–V–vi–IV)", ""), ("canon", "Canone (I–V–vi–iii–IV–I–IV–V)", ""),
        ("jazz", "Jazz (ii–V–I)", ""), ("blues", "Blues in 12 battute", ""),
        ("minor", "Minore (i–VI–III–VII)", ""), ("andal", "Cadenza andalusa (i–VII–VI–V)", ""),
        ("drone", "Pedale (I sempre)", "")],
        description="Gli accordi che suona quando non entrano note")
    every: EnumProperty(name="Accordo ogni", default="4", update=_changed, items=[
        ("1", "1 battito", ""), ("2", "2 battiti", ""), ("4", "4 battiti", ""),
        ("8", "8 battiti", "")])
    voicing: EnumProperty(name="Accordi", update=_changed, items=[
        ("triad", "Triadi", ""), ("seventh", "Settime", ""), ("ninth", "None", "")])
    rhythm: EnumProperty(name="Ritmo", update=_changed, items=[
        ("hold", "Tenuto", ""), ("beat", "Ogni battito", ""), ("half", "Ogni mezzo battito", ""),
        ("push", "Sincopato", "")])
    bass: EnumProperty(name="Basso", update=_changed, items=[("on", "Sì", ""), ("off", "No", "")])
    center: bpy.props.IntProperty(name="Registro", default=62, min=48, max=76, update=_changed,
                                  description="Attorno a quale nota stanno gli accordi")
    prob: FloatProperty(name="Probabilità", default=0.75, min=0.0, max=1.0, subtype="FACTOR",
                        update=_changed)
    keep: EnumProperty(name="Tieni", items=[("in", "Dentro", ""), ("out", "Fuori", "")],
                       update=_changed)
    lo: bpy.props.IntProperty(name="Min", default=36, min=21, max=108, update=_changed)
    hi: bpy.props.IntProperty(name="Max", default=84, min=21, max=108, update=_changed)
    etime: EnumProperty(name="Tempo", items=[g[:3] for g in GRIDS], default="0.5",
                        update=_changed)
    reps: bpy.props.IntProperty(name="Ripetizioni", default=3, min=1, max=8, update=_changed)
    fb: FloatProperty(name="Coda", default=0.6, min=0.0, max=1.0, subtype="FACTOR",
                      update=_changed)
    esemi: bpy.props.IntProperty(name="Semitoni", default=0, min=-12, max=12, update=_changed)
    lmode: EnumProperty(name="Modo", items=[("scale", "Fattore", ""), ("fixed", "Fissa", ""),
                                            ("legato", "Legato", "")], update=_changed)
    lfix: EnumProperty(name="Durata", items=[("2", "1/2", "")] + [g[:3] for g in GRIDS],
                       default="0.5", update=_changed)
    lfac: FloatProperty(name="Fattore", default=1.0, min=0.1, max=4.0, update=_changed)
    gain: FloatProperty(name="Guadagno", default=1.0, min=0.0, max=2.0, update=_changed)
    vrand: FloatProperty(name="Caso", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                         update=_changed)

    def setup(self):
        self.inputs.new(AUDIO, "Audio", use_multi_input=True)
        self.outputs.new(AUDIO, "Audio")
        self.value_sockets()

    def value_sockets(self):
        rna = self.bl_rna.properties
        _value_inputs(self, [(key, key, rna[key].name, False) for key in NOTE_PARAMS[self.kind]
                             if key in NOTE_DRIVEN])

    def web_set(self):
        out = {}
        for key in NOTE_PARAMS[self.kind]:
            v = getattr(self, key)
            if key in NOTE_GRIDS:
                v = GRID_BEATS[v]
            elif key == "every":
                v = int(v)
            out[key] = round(v, 4) if isinstance(v, float) else v
        return out

    def load_set(self, values):
        values = values if isinstance(values, dict) else {}
        for key in NOTE_PARAMS.get(self.kind, ()):
            v = values.get(key)
            if v is None:
                continue
            try:
                if key in NOTE_GRIDS:
                    names = [it.identifier for it in self.bl_rna.properties[key].enum_items]
                    v = min(names, key=lambda g: abs(float(g) - float(v)))
                elif key in NOTE_INTS:
                    v = int(round(float(v)))
                elif key == "every":
                    v = min(("1", "2", "4", "8"), key=lambda e: abs(int(e) - float(v)))
                elif key in NOTE_DRIVEN:
                    v = float(v)
                setattr(self, key, v)
            except (TypeError, ValueError):
                pass

    def draw_buttons(self, _context, layout):
        layout.prop(self, "kind", text="")
        col = layout.column(align=False)
        for key in NOTE_PARAMS[self.kind]:
            if key not in NOTE_DRIVEN and not (key == "lfix" and self.lmode != "fixed"):
                col.prop(self, key)

    def draw_label(self):
        return self.label or NOTE_NAMES.get(self.kind, "Note")


def _value_kind_changed(self, context):
    for key, v in value_nodes.DEFAULTS.get(self.kind, {}).items():
        if key != "v" and hasattr(self, key):
            setattr(self, key, v)
    self.value_sockets()
    _changed(self, context)


class DoodleValueNode(DoodleNode, bpy.types.Node):
    """Un numero che si muove lungo il loop: col cavo grigio muove un numero di un altro nodo
    (il volume di una traccia, un effetto, una nota), come i Valori della web app"""

    bl_idname = VAL
    bl_label = "Valore"
    bl_icon = "FCURVE"
    bl_width_default = 200

    kind: EnumProperty(name="Valore", items=[(k, v, "") for k, v in VALUE_NAMES.items()],
                       default="lfo", update=_value_kind_changed)
    rate: FloatProperty(name="Velocità", default=1.0, min=0.25, max=16.0, update=_changed,
                        description="Giri per battuta (4 battiti)")
    depth: FloatProperty(name="Quanto", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                         update=_changed, description="Quanto muove il numero attorno al suo "
                         "valore")
    shape: FloatProperty(name="Forma", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                         update=_changed, description="0 = onda morbida, 1 = triangolo")
    rand: FloatProperty(name="Caso", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                        update=_changed, description="Quanto l'onda va a caso")
    value: FloatProperty(name="Valore", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                         update=_changed, description="Il numero, dentro il suo intervallo")
    n: bpy.props.IntProperty(name="Passi", default=8, min=2, max=16, update=_changed)
    len: FloatProperty(name="Durata", default=1.0, min=0.125, max=4.0, update=_changed,
                       description="Battiti di ogni passo")
    glide: FloatProperty(name="Scivola", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                         update=_changed, description="Quanto scivola da un passo al "
                         "successivo")
    seed: bpy.props.IntProperty(name="Seme", default=1, min=0, max=9999, update=_changed,
                                description="Un altro seme, altri numeri a caso")
    amount: FloatProperty(name="Quanto", default=1.0, min=-1.0, max=1.0, update=_changed,
                          description="Inverti: 1 = capovolto, 0 = com'è. Inviluppo: sotto "
                          "lo 0 abbassa il numero quando il suono è forte (sidechain)")
    release: FloatProperty(name="Rilascio", default=0.3, min=0.0, max=1.0, subtype="FACTOR",
                           update=_changed, description="Quanto lentamente scende quando il "
                           "suono cala")
    delay: FloatProperty(name="Ritardo", default=1.0, min=-16.0, max=16.0, update=_changed,
                         description="Battiti di ritardo (meno = in anticipo)")
    offset: FloatProperty(name="Sposta", default=0.0, min=-1.0, max=1.0, update=_changed,
                          description="Più su o più giù")
    lo: FloatProperty(name="Min", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                      update=_changed)
    hi: FloatProperty(name="Max", default=1.0, min=0.0, max=1.0, subtype="FACTOR",
                      update=_changed)
    curve: FloatProperty(name="Curva", default=0.0, min=-1.0, max=1.0, update=_changed)
    steps: bpy.props.IntProperty(name="Gradini", default=0, min=0, max=16, update=_changed,
                                 description="0 = nessun gradino")
    time: FloatProperty(name="Tempo", default=0.5, min=0.0, max=4.0, update=_changed,
                        description="Battiti su cui fa la media")

    def setup(self):
        self.outputs.new(VALUE, "Valore")
        self.value_sockets()

    def value_sockets(self):
        audio = [x for x in self.inputs if x.bl_idname == AUDIO]
        if self.kind == "env" and not audio:  # the sound it follows
            self.inputs.new(AUDIO, "Audio", use_multi_input=True)
            self.inputs.move(len(self.inputs) - 1, 0)
        elif self.kind != "env":
            for sock in audio:
                self.inputs.remove(sock)
        rna = self.bl_rna.properties
        specs = [("in", "", "Valore", True)] if self.kind in value_nodes.MATH else []
        specs += [(key, key, rna[key].name, False) for key in VALUE_PARAMS[self.kind]]
        _value_inputs(self, specs)

    def web_set(self):
        out = {}
        for key in VALUE_PARAMS[self.kind] + VALUE_FIXED.get(self.kind, ()):
            v = getattr(self, key)
            out[key] = round(v, 4) if isinstance(v, float) else v
        return out

    def load_set(self, values):
        values = values if isinstance(values, dict) else {}
        defaults = value_nodes.DEFAULTS.get(self.kind, {})
        for key in VALUE_PARAMS.get(self.kind, ()) + VALUE_FIXED.get(self.kind, ()):
            v = values.get(key, defaults.get(key))
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                try:
                    setattr(self, key, int(round(v)) if key in ("n", "seed", "steps") else float(v))
                except (TypeError, ValueError):
                    pass

    def draw_buttons(self, _context, layout):
        layout.prop(self, "kind", text="")
        col = layout.column(align=False)
        for key in VALUE_FIXED.get(self.kind, ()):
            col.prop(self, key)

    def draw_label(self):
        return self.label or VALUE_NAMES.get(self.kind, "Valore")


class DoodlePilotNode(DoodleNode, bpy.types.Node):
    """La musica che arriva qui muove l'animazione: volume, colpi, note e bande dello spettro
    diventano keyframe su un Empty, da leggere con un driver o nei Geometry Nodes"""

    bl_idname = PILOT
    bl_label = "Pilota"
    bl_icon = "DRIVER"
    bl_width_default = 220

    use_volume: BoolProperty(name="Volume", default=True, update=_changed,
                             description="Quanto è forte il suono, da 0 a 1")
    use_colpo: BoolProperty(name="Colpo", default=True, update=_changed,
                            description="1 a ogni nota che parte, poi scende a 0")
    use_nota: BoolProperty(name="Nota", default=True, update=_changed,
                           description="L'altezza della nota che suona (0..1 = MIDI 0..127)")
    use_forza: BoolProperty(name="Forza", default=False, update=_changed,
                            description="La forza della nota che suona")
    use_bande: BoolProperty(name="Bande", default=False, update=_changed,
                            description="Le bande dello spettro, dai bassi agli acuti")
    bands: bpy.props.IntProperty(name="Bande", default=8, min=3, max=16, update=_changed)
    use_singles: BoolProperty(name="Note e ritmo singoli", default=False, update=_changed,
                              description="Un'uscita per ogni nota (nota_C4…) e per ogni "
                              "strumento del ritmo (ritmo_kick…): per accendere una luce o "
                              "un'emissione quando suona proprio quella")
    singles_mode: EnumProperty(name="Uscite singole", update=_changed, items=[
        ("GATE", "Acceso / spento", "1 mentre suona, 0 quando tace"),
        ("VELOCITY", "Forza", "La forza della nota mentre suona"),
        ("HIT", "Colpo", "1 quando parte, poi scende a 0 in Coda battiti")])
    tail: FloatProperty(name="Coda", default=0.5, min=0.05, max=8.0, update=_changed,
                        description="In quanti battiti un Colpo torna a 0")
    target: PointerProperty(type=bpy.types.Object, name="Empty",
                            description="L'Empty che porta i valori (si crea da solo)")

    def setup(self):
        self.inputs.new(AUDIO, "Audio", use_multi_input=True)

    def draw_buttons(self, _context, layout):
        col = layout.column(align=False)
        row = col.row(align=False)
        row.prop(self, "use_volume", toggle=True)
        row.prop(self, "use_colpo", toggle=True)
        row = col.row(align=False)
        row.prop(self, "use_nota", toggle=True)
        row.prop(self, "use_forza", toggle=True)
        row = col.row(align=False)
        row.prop(self, "use_bande", toggle=True)
        sub = row.row(align=False)
        sub.active = self.use_bande
        sub.prop(self, "bands", text="")
        row = layout.row(align=False)
        row.prop(self, "use_singles", toggle=True)
        sub = row.row(align=False)
        sub.active = self.use_singles
        sub.prop(self, "singles_mode", text="")
        if self.use_colpo or (self.use_singles and self.singles_mode == "HIT"):
            layout.prop(self, "tail")
        layout.prop(self, "target", text="", icon="EMPTY_AXIS")

    def copy(self, node):
        super().copy(node)
        self.target = None  # the Empty of the first one stays its own

    def web_set(self):
        return {"volume": self.use_volume, "colpo": self.use_colpo, "nota": self.use_nota,
                "forza": self.use_forza, "bande": self.use_bande, "bands": self.bands,
                "tail": round(self.tail, 4), "singles": self.use_singles,
                "singles_mode": self.singles_mode}

    def load_set(self, values):
        values = values if isinstance(values, dict) else {}
        for key in ("volume", "colpo", "nota", "forza", "bande"):
            if isinstance(values.get(key), bool):
                setattr(self, "use_" + key, values[key])
        if isinstance(values.get("bands"), (int, float)):
            self.bands = int(min(max(values["bands"], 3), 16))
        if isinstance(values.get("tail"), (int, float)):
            self.tail = float(min(max(values["tail"], 0.05), 8.0))
        if isinstance(values.get("singles"), bool):
            self.use_singles = values["singles"]
        if values.get("singles_mode") in ("GATE", "VELOCITY", "HIT"):
            self.singles_mode = values["singles_mode"]



def _style_changed(self, context):
    """A look chosen here takes the place of the one of the app that Blender cannot draw."""
    self.app_style = ""
    _weave_name(self)
    _vis_changed(self, context)


def _vis_changed(self, _context):
    """A setting of Sabbia or Trama: on its object at once, without a new render."""
    from . import visuals
    try:
        visuals.apply_settings(self)
    except Exception:  # noqa: BLE001 - the picture must never stop the editing
        import traceback
        traceback.print_exc()


def _weave_name(node):
    """A Trama without a name of its own is called as its look is."""
    if node.kind == "weave" and node.name.split(".")[0] in {*WEAVE_NAMES.values(), *APP_WEAVES.values(), "Trama"}:
        node.name = APP_WEAVES.get(node.app_style) or WEAVE_NAMES.get(node.style, "Trama")


def _vis_kind(self, _context):
    if self.name.split(".")[0] in {name for name, _icon in VIS_NAMES.values()}:
        self.name = VIS_NAMES.get(self.kind, ("Sabbia",))[0]  # the name Blender gave it: its own
    _weave_name(self)
    if self.kind in METERS:
        from .visuals import METER_COLORS
        h = METER_COLORS[self.kind]
        self.bar = [int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]


def _vis_colour(name, default, text):
    return bpy.props.FloatVectorProperty(
        name=name, subtype="COLOR_GAMMA", size=3, min=0.0, max=1.0, description=text,
        default=[int(default[i:i + 2], 16) / 255.0 for i in (1, 3, 5)], update=_vis_changed)


class DoodleVisualNode(DoodleNode, bpy.types.Node):
    """La musica che arriva qui diventa un'immagine nella scena, in Geometry Nodes: il volume
    (Visualizzatore), le frequenze (Spettro), lo stereo (Fase), Sabbia (la piastra di Chladni)
    o Trama (nebbia, nastro, tessuto)"""

    bl_idname = VIS
    bl_label = "Sabbia"
    bl_icon = "GEOMETRY_NODES"
    bl_width_default = 220

    kind: StringProperty(options={"HIDDEN"}, default="sand", update=_vis_kind)
    shake: FloatProperty(name="Agitazione", default=0.5, min=0.0, max=1.0, update=_vis_changed,
                         description="Quanto saltano i granelli quando la piastra vibra")
    zoom: FloatProperty(name="Zoom", default=1.0, min=1.0, max=4.0, update=_vis_changed,
                        description="Guarda più da vicino il centro della piastra")
    grains: FloatProperty(name="Granelli", default=1.0, min=0.25, max=2.0, update=_vis_changed,
                          description="Quanta sabbia (1 = 12000 granelli)")
    glow: FloatProperty(name="Luce", default=0.5, min=0.0, max=1.0, update=_vis_changed,
                        description="Quanto brilla la sabbia")
    sand_bg: EnumProperty(name="Sfondo", update=_vis_changed, items=[
        ("black", "Nero", ""), ("night", "Notte", ""), ("white", "Bianco", ""),
        ("paper", "Carta", ""), ("sand", "Sabbia", "")])
    app_style: StringProperty(options={"HIDDEN"})  # a look only the app draws (Linee, Scacchi...)
    style: EnumProperty(name="Stile", update=_style_changed, items=[
        ("fog", "Nuvole", "Nuvole di colore, una per registro, e la linea del volume"),
        ("ribbon", "Nastro", "Un nastro che gira con la musica, nei colori dei registri"),
        ("weave", "Tessuto", "Un intreccio: una striscia per passo del loop, una trama per "
                             "registro")])
    weave_bg: EnumProperty(name="Sfondo", update=_vis_changed, items=[
        ("paper", "Carta", ""), ("black", "Nero", "")])
    grain: FloatProperty(name="Grana", default=0.6, min=0.0, max=1.0, update=_vis_changed,
                         description="Il rumore della stampa sopra l'immagine")
    bar: _vis_colour("Colore", "#34C759", "Le tacche e i punti")
    warm: _vis_colour("Forte", "#F2B700", "Dove il suono è forte")
    hot: _vis_colour("Troppo", "#FF383C", "Dove satura, o sparisce in mono")
    ground: _vis_colour("Sfondo", "#141311", "Il fondo dietro il disegno")
    size: FloatProperty(name="Dimensione", default=2.0, min=0.05, max=1000.0, unit="LENGTH",
                        update=_vis_changed, description="Quanto è grande nella scena")
    target: PointerProperty(type=bpy.types.Object, name="Oggetto",
                            description="L'oggetto che la mostra (si crea da solo al primo "
                            "render)")

    def setup(self):
        self.inputs.new(AUDIO, "Audio", use_multi_input=True)

    def draw_buttons(self, _context, layout):
        col = layout.column(align=False)
        if self.kind == "sand":
            col.prop(self, "shake", slider=True)
            col.prop(self, "zoom")
            col.prop(self, "grains")
            col.prop(self, "glow", slider=True)
            layout.prop(self, "sand_bg")
        elif self.kind in METERS:
            row = layout.row(align=False)
            for name in ("bar", "warm", "hot", "ground"):
                row.prop(self, name, text="")
            peak = self.target.get("gp2m_picco") if self.kind == "meter" \
                and self.target is not None else None
            if peak:
                decibel = 20 * math.log10(peak)
                layout.label(text=f"Picco {decibel:.1f} dB".replace("-", "−")
                             + (" · satura" if peak > 1.0 else ""),
                             icon="ERROR" if peak > 1.0 else "NONE")
        else:
            if self.app_style:
                layout.label(text=f"Solo nell'app: qui la vedi come {WEAVE_NAMES[self.style]}", icon="INFO")
            row = layout.row(align=True)  # one control: its choices stay together
            row.prop(self, "weave_bg", expand=True)
            layout.prop(self, "grain", slider=True)
        layout.prop(self, "size")
        layout.prop(self, "target", text="", icon="OBJECT_DATA")

    def copy(self, node):
        super().copy(node)
        self.target = None  # what shows the first one stays its own

    def sand_colours(self, count):
        """``#rrggbb`` of every sand: ``set.col_a``, ``col_b``... of the web app, else its own."""
        from .visuals import SAND_COLORS, colour_of
        try:
            values = json.loads(self.data_json or "{}").get("set") or {}
        except ValueError:
            values = {}
        values = values if isinstance(values, dict) else {}
        return [colour_of(values.get("col_" + "abcdefgh"[i % 8]), SAND_COLORS[i % len(SAND_COLORS)])
                for i in range(max(count, 1))]

    def meter_colour(self, slot):
        """A colour of Visualizzatore, Spettro or Fase as ``#rrggbb``."""
        value = self.ground if slot == "bg" else getattr(self, slot)
        return "#" + "".join(f"{round(min(max(c, 0.0), 1.0) * 255):02x}" for c in value)

    def _meter_slots(self):
        """``{key of the web app: (our name for it, its colour when nobody chose one)}``."""
        from .visuals import METER_COLORS
        first = {"col_dot" if self.kind == "scope" else "col_bar": ("bar", METER_COLORS[self.kind])}
        return {**first, "col_warm": ("warm", "#F2B700"), "col_hot": ("hot", "#FF383C"),
                "col_bg": ("bg", "#141311")}

    def web_set(self):
        if self.kind in METERS:  # only the colours changed here: the app keeps its names
            from .visuals import colour_of
            try:
                old = json.loads(self.data_json or "{}").get("set") or {}
            except ValueError:
                old = {}
            out = {"blender_size": round(self.size, 4)}
            for key, (slot, default) in self._meter_slots().items():
                mine = self.meter_colour(slot)
                if mine != colour_of(old.get(key), default).lower():
                    out[key] = mine
            return out
        if self.kind == "sand":
            return {"shake": round(self.shake, 4), "zoom": round(self.zoom, 4),
                    "grains": round(self.grains, 4), "glow": round(self.glow, 4),
                    "bg": self.sand_bg, "blender_size": round(self.size, 4)}
        return {"style": self.app_style or self.style, "bg": self.weave_bg, "grain": round(self.grain, 4),
                "blender_size": round(self.size, 4)}

    def load_set(self, values):
        values = values if isinstance(values, dict) else {}
        num = lambda k, lo, hi: float(min(max(values[k], lo), hi)) \
            if isinstance(values.get(k), (int, float)) and not isinstance(values.get(k), bool) else None
        for key, lo, hi in (("shake", 0, 1), ("zoom", 1, 4), ("grains", 0.25, 2), ("glow", 0, 1),
                            ("grain", 0, 1), ("blender_size", 0.05, 1000)):
            v = num(key, lo, hi)
            if v is not None:
                setattr(self, "size" if key == "blender_size" else key, v)
        if self.kind in METERS:
            from .visuals import colour_of
            for key, (slot, default) in self._meter_slots().items():
                h = colour_of(values.get(key), default)
                setattr(self, "ground" if slot == "bg" else slot,
                        [int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)])
        if self.kind == "sand" and values.get("bg") in ("black", "night", "white", "paper", "sand"):
            self.sand_bg = values["bg"]
        if self.kind == "weave":
            if values.get("bg") in ("paper", "black"):
                self.weave_bg = values["bg"]
            if values.get("style") in ("fog", "ribbon", "weave"):
                self.style = values["style"]
            elif isinstance(values.get("style"), str):
                self.app_style = values["style"][:20]  # kept: the app finds it again
            _weave_name(self)



class DoodleMusicFileNode(DoodleNode, bpy.types.Node):
    """Una musica importata (.wav, .mp3): collegata allo Speaker si sente nel Sequencer,
    collegata a Pilota, Luce, Materiale, Geometry Nodes... li guida come una traccia"""

    bl_idname = FILE
    bl_label = "File audio"
    bl_icon = "FILE_SOUND"
    bl_width_default = 220

    sound: PointerProperty(type=bpy.types.Sound, name="Musica", update=_changed,
                           description="Il suono di questo nodo")
    start: FloatProperty(name="Inizio", default=0.0, min=0.0, soft_max=60.0, unit="TIME_ABSOLUTE",
                         update=_changed,
                         description="Dopo quanti secondi dall'inizio della composizione parte")
    volume: FloatProperty(name="Volume", default=1.0, min=0.0, max=2.0, update=_changed,
                          description="Quanto è forte")

    def setup(self):
        self.outputs.new(AUDIO, "Audio")

    def draw_buttons(self, _context, layout):
        row = layout.row(align=False)
        if self.sound is not None or len(bpy.data.sounds):
            row.prop(self, "sound", text="")
        op = row.operator("gp2m.import_music", text="" if self.sound is not None else "Apri…",
                          icon="FILEBROWSER")
        op.tree, op.node = self.id_data.name, self.name
        col = layout.column(align=False)
        col.prop(self, "start")
        col.prop(self, "volume", slider=True)

    def web_set(self):
        return {"sound": self.sound.name if self.sound is not None else "",
                "start": round(self.start, 4), "volume": round(self.volume, 4)}

    def load_set(self, values):
        values = values if isinstance(values, dict) else {}
        if isinstance(values.get("sound"), str):
            self.sound = bpy.data.sounds.get(values["sound"])
        for key, hi in (("start", 36000.0), ("volume", 2.0)):
            v = values.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                setattr(self, key, float(min(max(v, 0.0), hi)))


class _SourceNode(DoodleNode):
    """A node that sounds in the render as a drawn track: :func:`sources`."""

    def setup(self):
        self.outputs.new(AUDIO, "Audio")
        self.value_sockets()

    def value_sockets(self):
        pass

    def ready(self):
        return True

    def part_volume(self):
        return 1.0

    def part_pan(self):
        return 0.0


def _gen_changed(self, context):
    """Another type: the numbers nobody changed take the values that suit it."""
    usual = {k: v for kind in desk_sounds.GEN_TYPE_DEFAULT.values() for k, v in kind.items()}
    mine = desk_sounds.GEN_TYPE_DEFAULT.get(self.kind, {})
    for k in usual:
        name = self.PROPS.get(k, k)
        known = {desk_sounds.GEN_DEFAULT[k]} | {
            kind[k] for kind in desk_sounds.GEN_TYPE_DEFAULT.values() if k in kind}
        want = mine.get(k, desk_sounds.GEN_DEFAULT[k])
        if getattr(self, name) in known and getattr(self, name) != want:
            setattr(self, name, want)
    self.value_sockets()
    _changed(self, context)


class DoodleGenNode(_SourceNode, bpy.types.Node):
    """Un suono che nessuno suona, fatto qui e in loop con il brano: onda, woosh, salita, pale,
    ronzio, vento, motore, fruscio, accento. Come il Generatore dell'app, con lo stesso suono"""

    bl_idname = GEN
    bl_label = "Generatore"
    bl_icon = "RNDCURVE"
    bl_width_default = 220

    kind: EnumProperty(name="Tipo", items=list(desk_sounds.GEN_TYPES), update=_gen_changed)
    shape: EnumProperty(name="Forma", items=[(k, v, "") for k, v in desk_sounds.GEN_SHAPES],
                        update=_changed)
    engine: EnumProperty(name="Motore", items=[(k, v[0], "") for k, v in
                                               desk_sounds.GEN_ENGINES.items()], update=_changed)
    rpm: FloatProperty(name="Giri", default=1800.0, min=300.0, max=9000.0, step=10000, precision=0,
                       update=_changed, description="Giri al minuto: falli salire per accelerare")
    load: FloatProperty(name="Gas", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                        update=_changed, description="Quanto spinge il motore")
    note: bpy.props.IntProperty(name="Nota", default=45, min=12, max=96, update=_changed,
                                description="L'altezza, come nota MIDI (60 = Do centrale)")
    rate: FloatProperty(name="Velocità", default=12.0, min=0.5, max=40.0, update=_changed,
                        description="Giri al secondo")
    len: FloatProperty(name="Durata", default=2.0, min=0.25, max=16.0, update=_changed,
                       description="Battiti di ogni passaggio")
    every: FloatProperty(name="Ogni", default=4.0, min=0.5, max=32.0, update=_changed,
                         description="Battiti tra un passaggio e l'altro")
    tone: FloatProperty(name="Tono", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                        update=_changed, description="Da scuro a brillante")
    stereo: FloatProperty(name="Larghezza", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                          update=_changed, description="Quanto è largo tra sinistra e destra")
    PROPS = {"width": "stereo"}  # (a node already has a width of its own)
    level: FloatProperty(name="Volume", default=0.7, min=0.0, max=1.0, subtype="FACTOR",
                         update=_changed)

    def numbers(self):
        return [k for k, (_lo, _hi, kinds) in desk_sounds.GEN_NUMS.items()
                if kinds is None or self.kind in kinds]

    def value_sockets(self):
        rna = self.bl_rna.properties
        _value_inputs(self, [(k, self.PROPS.get(k, k), rna[self.PROPS.get(k, k)].name, False)
                             for k in self.numbers()])

    def draw_buttons(self, _context, layout):
        layout.prop(self, "kind", text="")
        if self.kind == "wave":
            layout.prop(self, "shape", text="")
        elif self.kind == "engine":
            layout.prop(self, "engine", text="")

    def draw_label(self):
        return self.label or next(name for k, name, _d in desk_sounds.GEN_TYPES if k == self.kind)

    def web_set(self):
        out = {"type": self.kind, "shape": self.shape, "engine": self.engine}
        for k in desk_sounds.GEN_NUMS:
            v = getattr(self, self.PROPS.get(k, k))
            out[k] = round(v, 4) if isinstance(v, float) else v
        return out

    def load_set(self, values):
        values = values if isinstance(values, dict) else {}
        if values.get("type") in {k for k, _n, _d in desk_sounds.GEN_TYPES}:
            self.kind = values["type"]
        if values.get("shape") in dict(desk_sounds.GEN_SHAPES):
            self.shape = values["shape"]
        if values.get("engine") in desk_sounds.GEN_ENGINES:
            self.engine = values["engine"]
        for k in desk_sounds.GEN_NUMS:
            v = values.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                setattr(self, self.PROPS.get(k, k), int(round(v)) if k == "note" else float(v))

    def part_volume(self):
        return desk_sounds.GEN_VOLUME

    def sound_source(self, graph, _sample_rate):
        curves = {}
        for k in self.numbers() if graph is not None else ():
            curve = _loop_curve(graph, f"f:{self.web_id}:{k}",
                                getattr(self, self.PROPS.get(k, k)), 1024)
            if curve is not None:
                curves[k] = curve
        return desk_sounds.Generator(self.web_id, self.web_set(), curves)


class DoodleAudioNode(_SourceNode, bpy.types.Node):
    """Una traccia audio dell'app: una registrazione o un file, tagliato in clip sul loop. Gli
    Effetti della Scrivania valgono anche per lei"""

    bl_idname = CLIPS
    bl_label = "Traccia audio"
    bl_icon = "SOUND"
    bl_width_default = 220

    sound: PointerProperty(type=bpy.types.Sound, name="Suono", update=_changed)
    volume: FloatProperty(name="Volume", default=0.9, min=0.0, max=1.5, subtype="FACTOR",
                          update=_changed)
    pan: FloatProperty(name="Pan", default=0.0, min=-1.0, max=1.0, update=_changed,
                       description="Sinistra o destra")
    clips_json: StringProperty(options={"HIDDEN"}, update=_changed)  # desk_sounds.read_clips

    def value_sockets(self):
        _value_inputs(self, [("v", "volume", "Volume", False), ("p", "pan", "Pan", False)])

    def draw_buttons(self, _context, layout):
        layout.prop(self, "sound", text="")
        count = len(self.clips())
        layout.label(text="Una clip" if count == 1 else f"{count} clip")

    def clips(self):
        try:
            return desk_sounds.read_clips(json.loads(self.clips_json or "[]"))
        except ValueError:
            return []

    def ready(self):
        from . import music_file
        return music_file.readable(self.sound) and bool(self.clips())

    def web_set(self):
        return {"sound": self.sound.name if self.sound is not None else "",
                "volume": round(self.volume, 4), "pan": round(self.pan, 4),
                "clips": self.clips()}

    def load_set(self, values):
        values = values if isinstance(values, dict) else {}
        if isinstance(values.get("sound"), str):
            self.sound = bpy.data.sounds.get(values["sound"])
        for key, lo, hi in (("volume", 0.0, 1.5), ("pan", -1.0, 1.0)):
            v = values.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                setattr(self, key, float(min(max(v, lo), hi)))
        self.clips_json = json.dumps(desk_sounds.read_clips(values.get("clips")))

    def part_volume(self):
        return self.volume

    def part_pan(self):
        return self.pan

    def sound_source(self, _graph, sample_rate):
        from . import music_file
        audio, key = music_file.samples_of(self.sound, sample_rate)
        return desk_sounds.Clips(audio, self.clips(), key)


def _channel_changed(self, context):
    for sock in self.inputs:  # other slots, those of the new channel
        sock.slot = ""
    for sock in list(self.outputs):
        if not sock.is_linked:
            self.outputs.remove(sock)
    sync_teles(self.id_data)
    _changed(self, context)


class DoodleTeleNode(DoodleNode, bpy.types.Node):
    """Un cavo che non si vede: quello che entra in un Teletrasporto esce da tutti quelli con
    lo stesso numero, ogni cavo dalla sua uscita"""

    bl_idname = TELE
    bl_label = "Teletrasporto"
    bl_icon = "UV_SYNC_SELECT"
    bl_width_default = 180

    channel: bpy.props.IntProperty(name="Canale", default=1, min=1, max=desk_graph.CHANNELS,
                                   update=_channel_changed,
                                   description="Quelli con lo stesso numero sono collegati")

    def setup(self):
        self.inputs.new(AUDIO, "Ingresso")
        sync_teles(self.id_data)

    def copy(self, node):
        super().copy(node)
        for sock in self.inputs:
            sock.link_id = sock.slot = ""

    def draw_buttons(self, _context, layout):
        layout.prop(self, "channel")

    def slot_socket(self, sockets, slot):
        """The socket of ``slot`` among the inputs or the outputs (made when missing)."""
        sock = next((s for s in sockets if s.slot == slot), None)
        if sock is None and sockets == self.inputs and len(sockets) \
                and not sockets[-1].is_linked and not sockets[-1].slot:
            sock = sockets[-1]
        if sock is None:
            sock = sockets.new(AUDIO, "Ingresso" if sockets == self.inputs else "Uscita")
        sock.slot = slot
        return sock

    def source_of(self, sock):
        """The node whose sound goes through ``sock``, seen through other Teletrasporti."""
        for _depth in range(8):
            if sock.is_output:
                sock = next((s for n in self.id_data.nodes if n.bl_idname == TELE
                             and n.channel == sock.node.channel for s in n.inputs
                             if s.is_linked and s.slot == sock.slot), None)
            link = sock.links[0] if sock is not None and sock.links else None
            if link is None:
                return None
            if link.from_node.bl_idname != TELE:
                return link.from_node
            sock = link.from_socket
        return None


def _mod_group():
    """The settings of a Modificatore: those of the layers, same names, limits and texts."""
    annotations = {}
    for cls in reversed(props.GP2M_LayerSettings.__mro__):
        annotations.update(getattr(cls, "__annotations__", {}))
    out = {}
    for name in (n for names in MOD_PARAMS.values() for n in names):
        keywords = {k: v for k, v in annotations[name].keywords.items()
                    if k not in ("update", "get", "set")}
        out[name] = annotations[name].function(**keywords, update=_changed)
    return type("GP2M_DeskMod", (bpy.types.PropertyGroup,), {"__annotations__": out,
                                                              "__module__": __name__})


GP2M_DeskMod = _mod_group()


class DoodleModNode(DoodleNode, bpy.types.Node):
    """Un modificatore sul cavo di una traccia disegnata: cambia i suoi tratti prima che suonino,
    dopo i modificatori del livello. Dopo un Mixer vale per tutte le tracce che ci passano"""

    bl_idname = MOD
    bl_label = "Modificatore"
    bl_icon = "MODIFIER"
    bl_width_default = 220

    kind: EnumProperty(name="Modificatore", items=[(k, v, "") for k, v in MOD_NAMES.items()],
                       update=_changed)
    mod: PointerProperty(type=GP2M_DeskMod)

    def setup(self):
        self.inputs.new(AUDIO, "Audio", use_multi_input=True)
        self.outputs.new(AUDIO, "Audio")

    def draw_buttons(self, _context, layout):
        layout.prop(self, "kind", text="")
        col = layout.column(align=False)
        for name in MOD_PARAMS[self.kind]:
            col.prop(self.mod, name)

    def draw_label(self):
        return self.label or MOD_NAMES[self.kind]

    def layer_settings(self):
        """Its settings as those of a layer with this modifier alone."""
        from .engine import _Defaults
        return _Defaults(**{MOD_SWITCH[self.kind]: True},
                         **{name: getattr(self.mod, name) for name in MOD_PARAMS[self.kind]})

    def _board(self):
        comp = self.id_data.composition
        s = getattr(comp, "gp2m", None) if comp is not None else None
        return (s.low_note, board.dimensions(s)[0]) if s is not None else (48, 36)

    def _data(self):
        try:
            m = json.loads(self.data_json or "{}").get("m")
        except ValueError:
            m = None
        return m if isinstance(m, dict) else {}

    def is_on(self):
        return self._data().get("on", True) is not False

    def web_mod(self):
        low, rows = self._board()
        made = web_project.settings_to_mods({MOD_SWITCH[self.kind]: True, **{
            name: getattr(self.mod, name) for name in MOD_PARAMS[self.kind]}}, low, rows / 12)[0]
        old = self._data()
        made.update(id=old["id"] if isinstance(old.get("id"), str) else "m" + self.web_id,
                    on=not self.mute, open=False)
        return made

    def load_mod(self, m):
        self.kind = m["type"]
        low, rows = self._board()
        for name, value in web_project.mods_to_settings([m], low, rows / 12).items():
            if name in MOD_PARAMS[self.kind]:
                setattr(self.mod, name, value)


def _drive_kind(self, _context):
    if self.kind != "light" and self.high == 1000.0:
        self.high = 10.0 if self.kind == "material" else 1.0  # not Watt
    if self.name.split(".")[0] in {name for name, _icon in drive_targets.KINDS.values()}:
        self.name = drive_targets.KINDS.get(self.kind, ("Luce",))[0]


def _heard(self, _context, edit_text):
    names = [n for n in str(self.get("gp2m_heard", "")).split(",") if n]
    return [n for n in names if edit_text.lower() in n.lower()] or names


def _light_poll(_self, obj):
    return obj.type == "LIGHT"


def _drive_scene(node, context=None):
    from . import engine
    comp = node.id_data.composition
    if comp is not None:
        return engine.scene_of(comp)
    return getattr(context, "scene", None)


def _matching(names, text):
    return [n for n in names if n and text.lower() in n.lower()]


def _drive_items(self, context, edit_text):
    return _matching(drive_targets.items(self, _drive_scene(self, context)), edit_text)


def _drive_props(self, context, edit_text):
    return _matching(drive_targets.choices(self, _drive_scene(self, context)), edit_text)


def _drive_object(self, context):
    """Another object: its only modifier (or effect) is the one, a choice it lacks goes."""
    names = drive_targets.items(self, _drive_scene(self, context))
    if self.item not in names:
        self.item = names[0] if len(names) == 1 else ""
    _changed(self, context)


def _drive_item(self, context):
    if self.prop and self.kind != "prop" \
            and self.prop not in drive_targets.choices(self, _drive_scene(self, context)):
        self.prop = ""
    _changed(self, context)


def _drive_prop(self, context):
    """A number just chosen: it goes from 0 to the value it has now (or to 1)."""
    if self.prop and self.kind != "prop":
        from . import drive
        target = drive_targets.choices(self, _drive_scene(self, context)).get(self.prop)
        record = drive.record_of(self)
        if target is not None and not (record and drive.same_place(record[0], target)):
            now = 0.0 if target.type == "BOOLEAN" else drive_targets.current(target)[0]
            self.low, self.high = 0.0, now if abs(now) > 1e-6 else 1.0
    _changed(self, context)


class DoodleDriveNode(DoodleNode, bpy.types.Node):
    """La musica che arriva qui muove un valore di Blender: a ogni render diventa keyframe,
    dal Minimo (silenzio) al Massimo"""

    bl_idname = DRIVE
    bl_label = "Luce"
    bl_icon = "LIGHT"
    bl_width_default = 240

    kind: StringProperty(options={"HIDDEN"}, default="light", update=_drive_kind)
    source: EnumProperty(name="Segue", update=_changed, items=[
        ("GATE", "Note", "1 mentre una nota suona, 0 quando tace"),
        ("VELOCITY", "Forza", "La forza della nota mentre suona"),
        ("HIT", "Colpo", "1 quando parte una nota, poi scende a 0 in Coda battiti"),
        ("VOLUME", "Volume", "Quanto è forte il suono"),
        ("BASS", "Bassi", "Quanto sono forti i bassi del suono"),
        ("MID", "Medi", "Quanto sono forti i medi del suono"),
        ("HIGH", "Acuti", "Quanto sono forti gli acuti del suono")])
    only: StringProperty(name="Solo", update=_changed, search=_heard,
                         description="Solo una nota (C4), uno strumento del ritmo (kick) o, di "
                         "un file audio, i colpi di bassi, medi o acuti; vuoto: tutte")
    low: FloatProperty(name="Minimo", default=0.0, soft_min=0.0, soft_max=10000.0,
                       update=_changed, description="Il valore quando tace")
    high: FloatProperty(name="Massimo", default=1000.0, soft_min=0.0, soft_max=10000.0,
                        update=_changed, description="Il valore quando suona forte")
    tail: FloatProperty(name="Coda", default=0.5, min=0.05, max=8.0, update=_changed,
                        description="In quanti battiti un Colpo torna a 0")
    release: FloatProperty(name="Morbidezza", default=0.0, min=0.0, soft_max=2.0, max=30.0,
                           unit="TIME_ABSOLUTE", update=_changed,
                           description="In quanti secondi il valore scende dopo che il suono "
                           "cala: 0 segue il suono fotogramma per fotogramma")
    object: PointerProperty(type=bpy.types.Object, name="Oggetto", update=_drive_object,
                            description="L'oggetto da muovere")
    light: PointerProperty(type=bpy.types.Object, name="Luce", poll=_light_poll, update=_changed,
                           description="La luce da accendere (si crea da sola al primo render)")
    material: PointerProperty(type=bpy.types.Material, name="Materiale", update=_changed,
                              description="Il materiale che si illumina (si crea da solo al "
                              "primo render)")
    item: StringProperty(name="Dove", update=_drive_item, search=_drive_items,
                         description="Il modificatore, l'effetto o il nodo che ha il valore")
    prop: StringProperty(name="Proprietà", update=_drive_prop, search=_drive_props,
                         description="Il valore che segue la musica")

    def setup(self):
        self.inputs.new(AUDIO, "Audio", use_multi_input=True)

    def copy(self, node):
        super().copy(node)
        from . import drive
        drive.forget(self)  # what the first one animates stays its own

    def draw_buttons(self, _context, layout):
        kind = self.kind
        col = layout.column(align=False)
        if kind == "light":
            col.prop(self, "light", text="", icon="LIGHT")
        elif kind == "material":
            col.prop(self, "material", text="", icon="MATERIAL")
        elif kind in drive_targets.ON_OBJECT:
            col.prop(self, "object", text="", icon="OBJECT_DATA")
        if kind == "prop":
            owner = self.get("gp2m_prop_owner")
            col.label(text=owner.name if owner is not None else "Nessuna proprietà", icon="RNA")
            if self.prop:
                col.label(text=self.prop)
        else:
            if kind in drive_targets.HAS_ITEMS:
                col.prop(self, "item", text="", icon="NODE" if kind in ("material", "compositor")
                         else drive_targets.KINDS[kind][1],
                         placeholder="Emissione" if kind == "material" else "Quale?")
            col.prop(self, "prop", text="", icon="RNA", placeholder={
                "light": "Potenza", "material": "Emission Strength"}.get(kind, "Quale valore?"))
        problem = self.get("gp2m_problem")
        if problem:
            layout.label(text=str(problem), icon="ERROR")
        layout.prop(self, "source", text="")
        if self.source in ("GATE", "VELOCITY", "HIT"):
            layout.prop(self, "only", icon="VIEWZOOM")
        col = layout.column(align=False)
        col.prop(self, "low")
        col.prop(self, "high")
        if self.source == "HIT":
            layout.prop(self, "tail")
        else:
            layout.prop(self, "release")

    def web_set(self):
        return {"source": self.source, "only": self.only, "low": round(self.low, 4),
                "high": round(self.high, 4), "tail": round(self.tail, 4),
                "release": round(self.release, 4), "item": self.item, "prop": self.prop}

    def load_set(self, values):
        values = values if isinstance(values, dict) else {}
        for key in ("item", "prop"):
            if isinstance(values.get(key), str) and self.kind != "prop":
                setattr(self, key, values[key][:128])
        if values.get("source") in ("GATE", "VELOCITY", "HIT", "VOLUME", "BASS", "MID", "HIGH"):
            self.source = values["source"]
        if isinstance(values.get("only"), str):
            self.only = values["only"][:32]
        for key, lo, hi in (("low", -1e6, 1e6), ("high", -1e6, 1e6), ("tail", 0.05, 8.0),
                            ("release", 0.0, 30.0)):
            v = values.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                setattr(self, key, float(min(max(v, lo), hi)))



def _inst_known(web):
    """A web Strumento this add-on plays as a node (else kept as data: a sound of its own)."""
    from .instruments import addon_name, ruled
    ident = addon_name(web) if isinstance(web, str) else None
    return ident is not None and ruled(ident)


def synth_label(ident):
    from . import synth
    inst = synth.INSTRUMENT_BY_ID.get(ident)
    return inst.label if inst is not None else ""


def _inst_items(_self, _context):
    return props.INSTRUMENT_ITEMS


def _inst_changed(self, context):
    """Another instrument in a Strumento: the strokes of the tracks it plays come along."""
    old = self.get("gp2m_was")
    self["gp2m_was"] = self.instrument
    self.auto = False
    if old and old != self.instrument:
        from . import instruments
        instruments.retarget(self.id_data, self, old, self.instrument)
    _changed(self, context)


class DoodleSocketInst(bpy.types.NodeSocket):
    """Strumento: il suono con cui una traccia suona le sue note (arancione)"""

    bl_idname = INST_SOCKET
    bl_label = "Strumento"

    def draw(self, _context, layout, _node, text):
        layout.label(text=text)

    def draw_color(self, _context, _node):
        return (*TYPE_COLORS["inst"], 1.0)


class DoodleInstNode(DoodleNode, bpy.types.Node):
    """Uno strumento: collegato a una Traccia ne fa suonare i tratti con questo suono;
    staccato, quei tratti tacciono"""

    bl_idname = INST
    bl_label = "Strumento"
    bl_icon = "OUTLINER_OB_SPEAKER"
    bl_width_default = 200

    instrument: EnumProperty(name="Strumento", items=_inst_items, update=_inst_changed)
    auto: BoolProperty(name="Automatico", default=False, options={"HIDDEN"},
                       description="Creato da solo disegnando: se ne va con l'ultimo tratto")
    levels_json: StringProperty(options={"HIDDEN"},
                                description="Per ogni traccia: l'id del cavo e del livello")

    def setup(self):
        self.outputs.new(INST_SOCKET, "Strumento")

    def draw_buttons(self, _context, layout):
        layout.prop(self, "instrument", text="")

    def _levels(self):
        try:
            data = json.loads(self.levels_json or "{}")
        except ValueError:
            data = {}
        return data if isinstance(data, dict) else {}

    def remember(self, track, link_id, level_id=None):
        data = self._levels()
        data[track.web_id] = [link_id, level_id or desk_graph.new_id("v")]
        self.levels_json = json.dumps(data, separators=(",", ":"))

    def level_of(self, track):
        entry = self._levels().get(track.web_id)
        if not entry:
            self.remember(track, desk_graph.new_id("w"))
            entry = self._levels()[track.web_id]
        return entry[1]

    def link_id_of(self, track):
        entry = self._levels().get(track.web_id)
        return entry[0] if entry else None

    def web_inst_name(self):
        from .instruments import web_name
        return web_name(self.instrument)  # as the strokes of this instrument are written

    def load_web(self, x):
        from .instruments import addon_name
        ident = addon_name(x.get("inst")) if isinstance(x.get("inst"), str) else None
        if ident is not None:
            self.instrument = ident
            self["gp2m_was"] = ident
        self.auto = bool(x.get("auto"))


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


class GP2M_OT_desk_forget_curve(bpy.types.Operator):
    """Togli la curva registrata nell'app: il numero torna quello dello slider"""

    bl_idname = "gp2m.desk_forget_curve"
    bl_label = "Togli la curva"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    tree: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    key: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, _context):
        tree = bpy.data.node_groups.get(self.tree)
        if tree is None or tree.bl_idname != TREE:
            return {"CANCELLED"}
        base = _base(tree)
        if not isinstance(base.get("auto"), dict) or self.key not in base["auto"]:
            return {"CANCELLED"}
        del base["auto"][self.key]
        tree.desk_json = json.dumps(base, ensure_ascii=False, separators=(",", ":"))
        gp = _gp_of(tree)
        if gp is not None:
            from . import handlers
            handlers.mark_data_dirty(gp)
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


class GP2M_OT_add_desk_node(bpy.types.Operator):
    """Aggiungi questo nodo alla Scrivania"""

    bl_idname = "gp2m.add_desk_node"
    bl_label = "Aggiungi nodo"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    type: StringProperty(options={"HIDDEN"})
    what: StringProperty(options={"HIDDEN"})  # the property that says which one...
    value: StringProperty(options={"HIDDEN"})  # ...and its value

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return getattr(space, "tree_type", "") == TREE and space.edit_tree is not None

    def invoke(self, context, event):
        space = context.space_data
        space.cursor_location_from_region(event.mouse_region_x, event.mouse_region_y)
        self.execute(context)
        return bpy.ops.node.translate_attach_remove_on_cancel("INVOKE_DEFAULT")

    def execute(self, context):
        space = context.space_data
        for node in space.edit_tree.nodes:
            node.select = False
        node = space.edit_tree.nodes.new(self.type)
        if self.what:  # its update makes the sockets of that kind
            value, _sep, style = self.value.partition(":")
            setattr(node, self.what, value)
            if style:  # "weave:ribbon": the Trama already with that look
                node.style = style
        node.location = space.cursor_location
        node.select = True
        space.edit_tree.nodes.active = node
        return {"FINISHED"}


def _entry(layout, idname, label, icon="NONE", what="", value=""):
    op = layout.operator("gp2m.add_desk_node", text=label, icon=icon)
    op.type, op.what, op.value = idname, what, value


def _kind_menu(name, label, idname, what, entries):
    """A menu of :func:`_add_menu`: one entry for every kind of a node, as in the app."""
    def draw(self, _context):
        for value, text, icon in entries:
            _entry(self.layout, idname, text, icon, what, value)
    return type(name, (bpy.types.Menu,), {"bl_idname": name, "bl_label": label, "draw": draw,
                                          "__module__": __name__})


GP2M_MT_add_fx = _kind_menu("GP2M_MT_add_fx", "Effetti", FX, "effect",
                            [(k, v, "NONE") for k, v in FX_NAMES.items()])
GP2M_MT_add_notes = _kind_menu("GP2M_MT_add_notes", "Note", NOTE, "kind",
                               [(k, v, "NONE") for k, v in NOTE_NAMES.items()])
GP2M_MT_add_values = _kind_menu("GP2M_MT_add_values", "Valori", VAL, "kind",
                                [(k, v, "NONE") for k, v in VALUE_NAMES.items()])
GP2M_MT_add_mods = _kind_menu("GP2M_MT_add_mods", "Modificatori", MOD, "kind",
                              [(k, v, "NONE") for k, v in MOD_NAMES.items()])
GP2M_MT_add_gens = _kind_menu("GP2M_MT_add_gens", "Generatori", GEN, "kind",
                              [(k, v, "NONE") for k, v, _d in desk_sounds.GEN_TYPES])
GP2M_MT_add_visuals = _kind_menu("GP2M_MT_add_visuals", "Visualizzatori", VIS, "kind",
                                 [e for k, v in VIS_NAMES.items() for e in (
                                     [("weave:" + s, name, v[1]) for s, name in WEAVE_NAMES.items()]
                                     if k == "weave" else [(k, *v)])])
GP2M_MT_add_drives = _kind_menu("GP2M_MT_add_drives", "La musica muove", DRIVE, "kind",
                                [(k, *drive_targets.KINDS[k]) for k in DRIVE_KINDS if k != "prop"])


def _add_menu(self, context):
    space = context.space_data
    if getattr(space, "tree_type", "") != TREE:
        return
    layout = self.layout
    layout.operator_context = "INVOKE_REGION_WIN"
    for idname, label, icon in ((TRACK, "Traccia", "OUTLINER_DATA_GP_LAYER"),
                                (INST, "Strumento", "OUTLINER_OB_SPEAKER"),
                                (FILE, "File audio", "FILE_SOUND")):
        _entry(layout, idname, label, icon)
    layout.menu("GP2M_MT_add_gens", icon="RNDCURVE")
    layout.separator()
    for idname, label, icon in ((MIXER, "Mixer", "SOUND"), (MIX, "Mix A/B", "MOD_MASK"),
                                (TELE, "Teletrasporto", "UV_SYNC_SELECT")):
        _entry(layout, idname, label, icon)
    layout.menu("GP2M_MT_add_fx", icon="SHADERFX")
    layout.menu("GP2M_MT_add_notes", icon="SEQUENCE")
    layout.menu("GP2M_MT_add_mods", icon="MODIFIER")
    layout.menu("GP2M_MT_add_values", icon="FCURVE")
    layout.separator()
    for idname, label, icon in ((SPEAKER, "Speaker", "SPEAKER"), (EXPORT, "Esporta", "EXPORT"),
                                (PILOT, "Pilota", "DRIVER")):
        _entry(layout, idname, label, icon)
    layout.menu("GP2M_MT_add_visuals", icon="GEOMETRY_NODES")
    layout.menu("GP2M_MT_add_drives", icon="LIGHT")
    layout.separator()
    _entry(layout, "NodeFrame", "Cornice", "NODE")


classes = (GP2M_DeskFx, DoodleMusicTree, DoodleSocketAudio, DoodleSocketValue, DoodleSocketInst,
           DoodleInstNode, DoodleTrackNode,
           DoodleMixerNode, DoodleSpeakerNode, DoodleExportNode, DoodleWebNode, DoodleFxNode,
           DoodleMixNode, DoodleNoteNode, DoodleValueNode, DoodlePilotNode, DoodleVisualNode,
           DoodleDriveNode, DoodleMusicFileNode,
           GP2M_DeskMod, DoodleGenNode, DoodleAudioNode, DoodleTeleNode, DoodleModNode,
           GP2M_OT_desk_open, GP2M_OT_desk_forget_curve, GP2M_OT_desk_reset, GP2M_OT_add_desk_node,
           GP2M_MT_add_fx, GP2M_MT_add_notes, GP2M_MT_add_values, GP2M_MT_add_mods,
           GP2M_MT_add_gens, GP2M_MT_add_visuals, GP2M_MT_add_drives)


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
    _graphs.clear()
    _env_data.clear()
    _env_rounds.clear()
