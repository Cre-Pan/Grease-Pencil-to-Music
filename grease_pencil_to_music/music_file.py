# SPDX-License-Identifier: GPL-3.0-or-later
"""File audio of the Scrivania: an imported .wav or .mp3 as a source of the music.

A File audio node holds a sound of the file. Wired to a Speaker (also through a Mixer) it is
a strip of the Sequencer, from the start of the composition plus ``Inizio``; wired to what
follows the music (Pilota, Luce, Materiale, Geometry Nodes, Sabbia...) it is heard like a
drawn track: :func:`sources` adds it to the layers of a render, with the hits and the notes
:mod:`sound_data` finds in it.

Its sound is the one of the file: the Effects of the Scrivania work on the drawn tracks only.
"""

import os
import traceback
from types import SimpleNamespace

import bpy
import numpy as np

from . import desk_graph, pilot_data, sound_data

STRIP_KEY = "gp2m_music_file"  # on a strip: the File audio node it plays
FRAME_KEY = "gp2m_music_frame"  # and the frame it was put on
EXTENSIONS = (".wav", ".mp3", ".flac", ".ogg", ".aif", ".aiff", ".m4a", ".aac", ".opus")
KEEP = 4  # sounds kept decoded (more only when one Scrivania plays more)
REMEMBER = 64  # curves kept by remember()
_decoded = {}  # (path, mtime, rate) -> (audio, notes)
_heard = {}  # see remember()


def nodes_of(tree):
    from . import node_tree
    return [n for n in tree.nodes if n.bl_idname == node_tree.FILE]


def is_drum(instrument):
    from .note_nodes import _drum
    if instrument == sound_data.TONE:
        return False
    return sound_data.is_hit(instrument) or _drum(instrument)


def remember(key, make):
    """``make()``, kept for the next renders: a song, or a track nobody touched, stays the
    same while another one is drawn. ``key`` None (it may change): made every time."""
    if key is None:
        return make()
    if key in _heard:
        _heard[key] = _heard.pop(key)
    else:
        _heard[key] = make()
        while len(_heard) > REMEMBER:
            del _heard[next(iter(_heard))]
    return _heard[key]


def decode(sound, rate, keep=KEEP):
    """``(stereo audio, notes)`` of a sound at ``rate``, or None when it cannot be read."""
    try:
        path = _path(sound)
        key = (path, os.path.getmtime(path), int(rate))
    except (OSError, TypeError):
        return None
    if key in _decoded:
        _decoded[key] = _decoded.pop(key)  # the last one used goes last
        return _decoded[key]
    audio = _stereo(path, rate)
    if audio is None:
        return None
    notes = sound_data.hits(audio, rate) + sound_data.tones(audio, rate)
    _decoded[key] = (audio, notes)
    while len(_decoded) > max(keep, KEEP):
        del _decoded[next(iter(_decoded))]
    return _decoded[key]


_samples = {}  # (path, mtime, rate) -> audio, of the audio tracks


def samples_of(sound, rate):
    """``(stereo audio, key)`` of the sound of an audio track (silence when it cannot be read)."""
    try:
        path = _path(sound)
        key = (path, os.path.getmtime(path), int(rate))
    except (OSError, TypeError):
        return np.zeros((1, 2), np.float32), None
    if key not in _samples:
        audio = _stereo(path, rate)
        if audio is None:
            return np.zeros((1, 2), np.float32), None
        _samples[key] = audio
        while len(_samples) > 2 * KEEP:
            del _samples[next(iter(_samples))]
    return _samples[key], key


def _stereo(path, rate):
    """The sound of a file at ``rate``, ``(n, 2)``, or None."""
    import aud
    try:
        audio = aud.Sound(path).rechannel(2).resample(float(rate), True).data()
    except Exception as error:  # noqa: BLE001 - aud raises plain exceptions
        print(f"[Doodle Music] {path}: {error!r}")
        return None
    audio = np.asarray(audio, np.float32)
    audio = audio.reshape(len(audio), -1)
    if audio.shape[1] == 1:
        audio = np.repeat(audio, 2, axis=1)
    return audio


def _path(sound):
    from .samples import _source_path
    return _source_path(sound)


def readable(sound):
    try:
        return sound is not None and os.path.exists(_path(sound))
    except (OSError, TypeError):
        return False


# --- What the followers hear ------------------------------------------------------------------

def sources(obj, result, tree):
    """The layers of a render and the File audio nodes, all as layers: a namespace with
    ``names`` (``{node id: layer name}``), ``tracks`` and ``desk`` for
    :func:`desk_graph.routes`, ``sounds`` (``{layer name: audio}``), ``notes``, ``mono`` (some
    layers together, on one channel) and ``key``: what tells apart the sound of some layers,
    for :func:`remember`."""
    from . import node_tree, reader
    extra = node_tree.source_names(obj.data)  # Generatori and audio tracks, as tracks
    names = {**dict(node_tree.track_ids(obj.data)), **extra}
    tracks = [(t, "layer") for t in names]
    made = getattr(result, "layers", ()) or ()
    sounds = {sound.name: sound.audio for sound in made}
    # A muted or hidden layer is not in the render: the others are heard without it.
    audible = {layer.name for layer in reader.audible_layers(obj.data)}
    names = {t: name for t, name in names.items() if name in sounds or name in audible}
    # What tells a sound from another (a layer with errors is rendered again: no key).
    keys = {sound.name: sound.key for sound in made if sound.key and not sound.errors}
    notes = list(result.notes)
    desk = node_tree.to_desk(tree)
    desk["seen"] = [*(desk.get("seen") or []), *extra]
    rate = result.sample_rate
    wired = {link.from_node for link in tree.links}
    files = [node for node in nodes_of(tree)
             if not node.mute and node in wired and readable(node.sound)]
    for node in files:
        found = decode(node.sound, rate, len(files))
        if found is None:
            continue
        audio, heard = found
        layer = f"\0{node.web_id}"  # no layer can be called like this
        before = int(round(node.start * rate))
        keys[layer] = (node.sound.session_uid, os.path.getmtime(_path(node.sound)), before,
                       round(node.volume, 4), rate)
        if before or node.volume != 1.0:
            audio = np.concatenate([np.zeros((before, 2), np.float32), audio * node.volume])
        names[node.web_id], sounds[layer] = layer, audio
        tracks.append((node.web_id, "musicfile"))
        desk["seen"] = list(desk.get("seen") or []) + [node.web_id]  # wires only by hand
        notes.extend(SimpleNamespace(start=n.start + node.start, end=n.end + node.start,
                                     pitch=n.pitch, velocity=n.velocity,
                                     instrument=n.instrument, layer=layer) for n in heard)
    together = {}

    def key(layers, *more):
        if not layers or any(name not in keys for name in layers):
            return None
        return (tuple(sorted((name, keys[name]) for name in layers)), *more)

    def mono(layers):
        layers = tuple(sorted(set(layers)))
        if layers not in together:
            together[layers] = mixed(sounds, layers)
        return together[layers]
    return SimpleNamespace(names=names, tracks=tracks, sounds=sounds, notes=notes, desk=desk,
                           key=key, mono=mono)


def mixed(sounds, layers):
    """The sound of some layers together, on one channel."""
    audio = np.zeros(max((len(sounds[name]) for name in layers), default=0), np.float32)
    for name in layers:
        audio[:len(sounds[name])] += pilot_data.mono(sounds[name])
    return audio


def follow(obj, scene, result):
    """After a render: everything of the Scrivania that follows the music hears it (Pilota,
    Sabbia and Trama, the nodes that drive something), the same :func:`sources` for all."""
    from . import drive, node_tree, pilot, visuals
    tree = node_tree.tree_of(obj.data)
    if tree is None or result is None or scene is None:
        return
    kinds = {n.bl_idname for n in tree.nodes if not n.mute}
    src = sources(obj, result, tree) \
        if kinds & {node_tree.PILOT, node_tree.VIS, node_tree.DRIVE} else None
    for follower in (pilot.follow, visuals.follow, drive.follow):
        try:
            follower(obj, scene, result, src)
        except Exception:  # noqa: BLE001 - the animation must never stop the sound
            traceback.print_exc()


# --- The strips of the Sequencer --------------------------------------------------------------

def _strips(editor):
    if editor is None:
        return {}
    return {strip[STRIP_KEY]: strip for strip in editor.strips
            if strip.type == "SOUND" and strip.get(STRIP_KEY)}


def _set(owner, name, value):
    """Only when it changes: a write wakes up the handlers."""
    now = getattr(owner, name)
    same = abs(now - value) < 1e-5 if isinstance(value, float) else now == value
    if not same:
        setattr(owner, name, value)


def _add_strip(scene, node, start):
    editor = scene.sequence_editor or scene.sequence_editor_create()
    strip = editor.strips.new_sound(node.sound.name, _path(node.sound),
                                    max((s.channel for s in editor.strips), default=0) + 1, start)
    loaded = strip.sound
    if loaded != node.sound:
        strip.sound = node.sound
        if loaded is not None and loaded.users == 0:
            bpy.data.sounds.remove(loaded)
    strip[STRIP_KEY] = node.web_id
    return strip


def clean(scene):
    """Remove the strips of the File audio nodes that are gone, with their composition too
    when that was deleted. Returns the ones that stay, by the id of their node."""
    from . import node_tree
    have = _strips(scene.sequence_editor)
    if not have:
        return have
    alive = set()
    for tree in bpy.data.node_groups:
        comp = tree.composition if tree.bl_idname == node_tree.TREE else None
        if comp is not None and scene in comp.users_scene:
            alive.update(n.web_id for n in nodes_of(tree) if n.sound is not None)
    for ident, strip in list(have.items()):
        if ident not in alive:
            scene.sequence_editor.strips.remove(strip)
            del have[ident]
    return have


def sync(obj, scene, muted=False):
    """One strip for every File audio node that reaches a Speaker, muted when its wire is
    taken away or its composition is not heard (``muted``)."""
    from . import engine, node_tree
    tree = node_tree.tree_of(obj.data)
    nodes = nodes_of(tree) if tree is not None and tree.composition == obj else []
    if not nodes:
        return []
    have = clean(scene)
    desk = node_tree.to_desk(tree)
    desk["seen"] = list(desk.get("seen") or []) + [n.web_id for n in nodes]
    routes = desk_graph.routes(desk, [(n.web_id, "musicfile") for n in nodes])
    fps = scene.render.fps / scene.render.fps_base
    first = engine.composition_start_frame(obj, scene)
    out = []
    for node in nodes:
        if not readable(node.sound):
            continue
        route = routes.get(node.web_id)
        silent = route is None or node.mute or muted or obj.gp2m.mute
        start = int(first + round(node.start * fps))
        strip = have.get(node.web_id)
        if strip is not None and strip.sound != node.sound:  # another song: another length
            scene.sequence_editor.strips.remove(strip)
            strip = None
        if strip is None:
            if silent:
                continue
            strip = _add_strip(scene, node, start)
        else:
            place = "content_start" if hasattr(strip, "content_start") else "frame_start"
            at = float(getattr(strip, place))
            if abs(at - strip.get(FRAME_KEY, at)) > 0.5 and at >= first:
                node.start = (at - first) / fps  # moved by hand in the Sequencer
                start = int(round(at))
            _set(strip, place, float(start))
        if strip.get(FRAME_KEY) != start:
            strip[FRAME_KEY] = start
        _set(strip, "mute", bool(silent))
        if route is not None:
            _set(strip, "volume", float(route["vol"] * node.volume))
            _set(strip, "pan", float(route["pan"]))
        out.append(strip)
    return out


# --- Import -----------------------------------------------------------------------------------

def add_node(tree, sound, location=None):
    """A File audio node with ``sound``, wired to the Speaker (through no Mixer)."""
    from . import node_tree
    node = tree.nodes.new(node_tree.FILE)
    node.sound = sound
    speaker = next((n for n in tree.nodes if n.bl_idname == node_tree.SPEAKER), None)
    if location is None:
        others = [n for n in tree.nodes if n != node and n.bl_idname in
                  (node_tree.TRACK, node_tree.FILE)]
        x = min((n.location.x for n in others), default=0.0)
        y = min((n.location.y for n in others), default=0.0)
        location = (x, y - (desk_graph.ROW_H + desk_graph.GAP_Y if others else 0))
    node.location = location
    if speaker is not None:
        tree.links.new(node.outputs[0], speaker.inputs[0])
    return node


class GP2M_OT_import_music(bpy.types.Operator):
    """Importa una musica (.wav, .mp3, .flac, .ogg) sulla Scrivania: si sente nel Sequencer e
    può guidare luci, materiali, Geometry Nodes, compositor, effetti e modificatori"""

    bl_idname = "gp2m.import_music"
    bl_label = "Importa musica…"
    bl_options = {"REGISTER", "UNDO"}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default=";".join("*" + e for e in EXTENSIONS),
                                          options={"HIDDEN"})
    tree: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    node: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})  # the node to fill

    def invoke(self, context, _event):
        if self.filepath and os.path.isfile(self.filepath) \
                and self.properties.is_property_set("filepath"):
            return self.execute(context)  # dropped on the editor
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        from . import engine, node_tree, operators
        try:
            sound = bpy.data.sounds.load(self.filepath, check_existing=True)
        except RuntimeError as error:
            self.report({"ERROR"}, f"Musica non caricata: {error}")
            return {"CANCELLED"}
        if decode(sound, 48000) is None:
            if sound.users == 0:
                bpy.data.sounds.remove(sound)
            self.report({"ERROR"}, "Blender non riesce a leggere questo file audio")
            return {"CANCELLED"}
        tree = bpy.data.node_groups.get(self.tree) if self.tree else None
        node = tree.nodes.get(self.node) if tree is not None and self.node else None
        if node is not None:
            node.sound = sound
            return {"FINISHED"}
        space = context.space_data
        shown = getattr(space, "node_tree", None) if getattr(space, "type", "") == "NODE_EDITOR" \
            else None
        if shown is not None and shown.bl_idname == node_tree.TREE and shown.composition:
            tree = shown
        else:
            comp = operators.active_composition(context)
            if comp is None:
                comp = next(iter(_compositions(context.scene)), None)
            if comp is None:
                bpy.ops.gp2m.add_composition()
                comp = operators.active_composition(context)
            if comp is None:
                return {"CANCELLED"}
            tree = node_tree.ensure_tree(comp)
        add_node(tree, sound)
        scene = engine.scene_of(tree.composition)
        seconds = len(decode(sound, 48000)[0]) / 48000
        last = engine.composition_start_frame(tree.composition, scene) \
            + int(np.ceil(seconds * scene.render.fps / scene.render.fps_base)) - 1
        if last > scene.frame_end:
            self.report({"INFO"}, f"La musica dura {seconds:.0f} s, più della scena: porta "
                                  f"End a {last} per averla tutta")
        return {"FINISHED"}


def _compositions(scene):
    from . import engine
    return engine.scene_compositions(scene)


class GP2M_FH_music(bpy.types.FileHandler):
    """A song dragged onto the Scrivania becomes a File audio node."""

    bl_idname = "GP2M_FH_music"
    bl_label = "Musica sulla Scrivania"
    bl_import_operator = "gp2m.import_music"
    bl_file_extensions = ";".join(EXTENSIONS)

    @classmethod
    def poll_drop(cls, context):
        from . import node_tree
        space = context.space_data
        return space is not None and space.type == "NODE_EDITOR" \
            and getattr(space, "tree_type", "") == node_tree.TREE


classes = (GP2M_OT_import_music, GP2M_FH_music)
