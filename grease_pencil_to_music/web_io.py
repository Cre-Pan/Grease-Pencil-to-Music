# SPDX-License-Identifier: GPL-3.0-or-later
"""Open and save the app's projects (.doodle, and the older .json) in Blender.

The same drawing moves between the iPad and Blender: layers with their reading
(Q, QL, O, OL, G), volume and reverb, strokes with instrument, width, opacity and
drawing time, filled shapes, the web app's recorded sounds (as "Campione"
instruments) and the Beat section (a "Beat" layer of drum hits).
"""

import json
import math
import os
import tempfile
import wave

import bpy
import numpy as np
from bpy.props import BoolProperty, StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import curves as curves_of
from . import (animix, beat, board, desk_graph, doodle_file, effects, engine, instruments, music,
               music_file, node_tree, props, reader, synth, web_project, web_sections)
from .operators import active_composition, append_instrument


# --- Web → Blender ----------------------------------------------------------------------

def _write_wav(path, data, rate):
    pcm = (np.clip(data, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(path, "wb") as handle:
        handle.setnchannels(1 if pcm.ndim == 1 else pcm.shape[1])
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm.tobytes())


def _load_sound(sound):
    """A packed Blender sound for a web app sound."""
    folder = tempfile.mkdtemp(prefix="gp2m_web_")
    safe = "".join(c if c.isalnum() or c in "-_ " else "_" for c in sound.name).strip() or "suono"
    path = os.path.join(folder, f"{safe}.wav")
    _write_wav(path, sound.data, web_project.SAMPLE_RATE)
    blender_sound = bpy.data.sounds.load(path, check_existing=False)
    blender_sound.name = sound.name
    try:
        blender_sound.pack()
    except RuntimeError:
        pass  # stays linked to the temporary file; still plays in this session
    return blender_sound


def _own_file(track):
    """The sound of a File audio node that went to the app and came back: the one of this
    file, else the song on this computer, else the one in the project."""
    name, path = track.file.get("set", {}).get("sound"), track.file.get("path") or ""
    sound = bpy.data.sounds.get(name) if isinstance(name, str) else None
    if sound is not None and music_file.readable(sound) \
            and os.path.abspath(bpy.path.abspath(sound.filepath)) == path:
        return sound
    if isinstance(path, str) and path.lower().endswith(music_file.EXTENSIONS) \
            and not path.startswith(("//", "\\\\")) and os.path.isfile(path):
        try:
            return bpy.data.sounds.load(path, check_existing=True)
        except RuntimeError:
            pass
    return _load_sound(track) if track.data is not None else None


def _renamed(desk, old, new):
    """The node ``old`` of a desk is called ``new``."""
    for link in (*desk["links"], *(desk.get("loose") or [])):
        for end in ("from", "to"):
            if link.get(end) == old:
                link[end] = new
    if old in desk["nodes"]:
        desk["nodes"][new] = desk["nodes"].pop(old)
    desk["seen"] = [new if t == old else t for t in desk["seen"]]


def _audio_in(project, tracks, here=None):
    """The audio tracks of the app become nodes of the Scrivania: Traccia audio, or the File
    audio they were in Blender when the app left their clip where it was. ``here``: the sounds
    that are already in Blender, by track."""
    here = here or {}
    if not project.audio:
        return
    tracks = [*((t, "layer") for t, _name in tracks), *((a.ident, "audio") for a in project.audio)]
    desk = desk_graph.layout(desk_graph.wired(project.desk, tracks), tracks)
    for track in project.audio:
        pos = desk["nodes"].setdefault(track.ident, {})
        pos.pop("m", None)
        if track.muted:
            pos["m"] = True
        own = track.file
        if own and own.get("clips") == track.clips and not track.pan \
                and isinstance(own.get("set"), dict) and isinstance(own.get("id"), str):
            sound = here.get(track.ident) or _own_file(track)
            values = {**own["set"], "sound": sound.name if sound is not None else ""}
            if abs(own.get("volume", -1.0) - track.volume) > 1e-3:
                values["volume"] = track.volume  # moved in the app
            desk["extra"].append({"id": own["id"], "kind": "musicfile", "set": values})
            _renamed(desk, track.ident, own["id"])
            desk["seen"].remove(own["id"])
            continue
        sound = here.get(track.ident) or (
            _load_sound(track) if track.data is not None else None)
        desk["extra"].append({
            "id": track.ident, "kind": "audio", "name": track.name, "color": track.color,
            "set": {"sound": sound.name if sound is not None else "", "volume": track.volume,
                    "pan": track.pan, "clips": track.clips}})
    project.desk = desk


def _audio_out(project, tree):
    """The Traccia audio and File audio nodes of the Scrivania, as audio tracks of the app."""
    desk, rate, rest = project.desk, web_project.SAMPLE_RATE, []
    for x in desk["extra"]:
        node = next((n for n in tree.nodes if getattr(n, "web_id", "") == x["id"]), None) \
            if x["kind"] in ("audio", "musicfile") else None
        if node is None or (x["kind"] == "musicfile" and not music_file.readable(node.sound)):
            rest.append(x)
            continue
        data = music_file.samples_of(node.sound, rate)[0] \
            if music_file.readable(node.sound) else None
        values = x["set"]
        ident = x["id"] if x["id"].startswith("AUD:") else "AUD:" + x["id"]
        track = web_project.AudioTrack(
            ident=ident, name=x.get("name") or values.get("sound") or "Audio", clips=[],
            volume=min(values["volume"], 1.5), pan=values.get("pan", 0.0),
            color=x.get("color") or "", muted=bool(node.mute))
        if x["kind"] == "audio":
            track.clips = values["clips"]
        else:
            data = data[:web_project.AUDIO_SECONDS * rate]
            track.clips = [{"id": "c" + x["id"], "at": round(
                values["start"] * project.board.bpm / 60.0, 6), "off": 0.0,
                "len": round(len(data) / rate, 6)}]
            track.file = {"id": x["id"], "set": values, "volume": round(track.volume, 4),
                          "clips": track.clips,
                          "path": os.path.abspath(bpy.path.abspath(node.sound.filepath))}
        track.data = data
        if ident != x["id"]:
            _renamed(desk, x["id"], ident)
        if ident not in desk["seen"]:  # its wires are the ones it has here
            desk["seen"].append(ident)
        desk["nodes"].get(ident, {}).pop("m", None)
        project.audio.append(track)
    desk["extra"] = rest


def _library(own):
    """The file of a Libreria instrument when it is on this computer, else None."""
    path = own.get("library") or ""
    if not path.lower().endswith((".sf2", ".sfz")):
        return None
    full = bpy.path.abspath(path)
    if full.startswith(("//", "\\\\")):  # never a network folder named by a file
        return None
    return path if os.path.isfile(full) else None


def _slot_for(comp, layer_name, key, sounds, cache, layer=None, number=-1):
    """Material slot of ``key`` (instrument id or web sound id) for a layer. ``number``: which
    of the instruments the layer had in Blender (``layer.materials``), when it is still that
    instrument: it comes back with its volume and effects."""
    own = layer.materials[number] if layer is not None and 0 <= number < len(layer.materials) \
        and layer.materials[number]["inst"] == key else None
    if own is None:
        number = -1
    if (layer_name, key, number) in cache:
        return cache[(layer_name, key, number)]
    library = _library(own) if own is not None else None
    if library is not None:
        material = board.instrument_material(synth.get_instrument("LIBRARY"))
        material.gp2m_library_path = library
        try:
            material.gp2m_library_preset = own["preset"]
        except TypeError:
            pass  # another version of the file, without that preset
    elif key in sounds:
        material = board.instrument_material(synth.get_instrument("SAMPLE"))
        sound, root, loop = sounds[key]
        material.name = material[board.LABEL_KEY] = sound.name
        material.gp2m_sample = sound
        material.gp2m_sample_root = root
        material.gp2m_sample_loop = loop
        material[WEB_SOUND] = [key, sound.name]
    else:
        material = board.instrument_material(synth.get_instrument(key))
    level = layer.gains.get(key, 1.0) if layer is not None else 1.0
    material.gp2m_volume = level
    if own is not None:
        if abs(own["level"] - level) < 1e-3:  # not touched in the web app: the exact one
            material.gp2m_volume = own["volume"]
            material.grease_pencil.hide = own["hidden"]
        for name, value in own["fx"].items():
            try:
                setattr(material.gp2m_fx, name, value)
            except (AttributeError, TypeError, ValueError):
                pass
        if own["name"]:
            material.name = material[board.LABEL_KEY] = own["name"]
    material.gp2m_layer = layer_name
    cache[(layer_name, key, number)] = index = append_instrument(comp, material)
    if own is not None and own["auto"]:
        own["material"] = material
    return index


def _add_strokes(drawing, strokes, slots, offset=(0.0, 0.0)):
    """Add ``web_project.Stroke`` objects with all their attributes (``offset``: board
    coordinates -> the composition's own)."""
    if not strokes:
        return
    first_curve = len(drawing.strokes)
    first_point = board.point_count(drawing)
    board.add_strokes_bulk(drawing, [(s.x, s.z, s.radius, slot)
                                     for s, slot in zip(strokes, slots)], offset)
    counts = [len(s.x) for s in strokes]
    opacity = np.concatenate([
        np.full(n, s.opacity, np.float32) if s.opacities is None
        else np.asarray(s.opacities, np.float32) for s, n in zip(strokes, counts)])
    attrs = drawing.attributes
    board.write_attribute(attrs, "opacity", "FLOAT", "POINT", "value", first_point, opacity, 1.0)
    if any(s.times is not None for s in strokes):
        times = np.concatenate([
            (s.times if s.times is not None else np.zeros(n)).astype(np.float32)
            for s, n in zip(strokes, counts)])
        board.write_attribute(attrs, "delta_time", "FLOAT", "POINT", "value", first_point,
                              times, 0.0)
    if any(s.softness for s in strokes):
        board.write_attribute(attrs, "softness", "FLOAT", "CURVE", "value", first_curve,
                              np.array([s.softness for s in strokes], np.float32), 0.0)
    for name, values in ((reader.FREE, [s.free for s in strokes]),
                         (reader.EXACT, [s.exact for s in strokes])):
        if any(values):
            board.write_attribute(attrs, name, "INT", "CURVE", "value", first_curve,
                                  np.array(values, np.int32), 0)
    if any(s.filled for s in strokes):
        fill = np.array([first_curve + i + 1 if s.filled else 0 for i, s in enumerate(strokes)],
                        np.int32)
        board.write_attribute(attrs, "fill_id", "INT", "CURVE", "value", first_curve, fill, 0)
        for i, s in enumerate(strokes):
            if s.filled:
                drawing.strokes[first_curve + i].cyclic = True
    for i, s in enumerate(strokes):
        if s.cyclic and not s.filled:
            drawing.strokes[first_curve + i].cyclic = True
    drawing.tag_positions_changed()


def _unique_layer(gp, name):
    base, index = name[:56] or "Livello", 2
    while gp.layers.get(name) is not None:
        name = f"{base} {index}"
        index += 1
    return name


def _layer_settings(gp_layer, settings, layer):
    """Reading, modifiers, effects, mute... of a layer from a project."""
    if settings is not None:
        settings.mode = layer.mode
        settings.reverb_mix = layer.reverb
        settings.use_reverb = layer.reverb > 0
        if layer.filter:
            settings.filter_type = layer.filter["type"]
            settings.filter_cutoff = layer.filter["cutoff"]
            settings.filter_resonance = layer.filter["res"]
            settings.filter_mix = layer.filter["mix"]
            settings.use_filter = True
        if "use_reverb" in layer.auto:
            settings.use_reverb = True
        if layer.clip is not None:
            settings.clip_volume = layer.clip["volume"]
            settings.clip_pan = layer.clip["pan"]
        # modifiers, then the effects and the Voce (the add-on's own names)
        for key, value in {**layer.mods, **layer.fx, **layer.voice, **layer.repeat,
                           **layer.blender}.items():
            try:
                setattr(settings, key, value)
            except (AttributeError, TypeError, ValueError):
                pass
        if layer.harmony != "OFF" and hasattr(settings, "harmony"):
            try:
                settings.harmony = layer.harmony
            except TypeError:
                pass
    # Hidden in Blender = not seen and not heard; muted = seen but not heard.
    gp_layer.hide = not layer.visible
    if settings is not None:
        settings.mute = layer.muted
        if layer.beat:
            settings["gp2m_beat"] = True
        settings.web_id = layer.ident  # the Traccia of the web desk is this layer
        settings.web_plugs = json.dumps({**layer.plugs, "v": instruments.NAMES_VERSION},
                                        separators=(",", ":")) \
            if isinstance(layer.plugs, dict) else ""


def _song_settings(comp, project):
    """Tempo, length, range, scale... of a composition from a project."""
    s = comp.gp2m
    b = project.board
    for name, value in project.blender.items():  # what only Blender has, as it was
        try:
            setattr(s, name, value)
        except (AttributeError, TypeError, ValueError):
            pass
    length = b.length if project.sections is None else project.sections.length
    s.use_sections = project.sections is not None
    s.bpm, s.length = b.bpm, length
    comp[APP_BORN] = not project.blender_synths
    board.fit_range(s, b.low_note, b.octaves * 12)  # C4 to C5 stays on the board
    s.scale = project.scale
    s.root = music.NOTE_NAMES[project.root]
    s.time_grid = project.grid
    s.room = project.room
    s.swing, s.quantize_strength = project.swing, project.quantize
    s.ambience = project.ambience
    s.key_changes.clear()
    for bar, scale, root in project.key_changes:
        item = s.key_changes.add()
        item.bar, item.scale, item.root = bar, scale, music.NOTE_NAMES[root]
    s.use_key_changes = project.use_key_changes


def import_project(context, path):
    """Open a project (.doodle or .json) as a new composition; returns (object, project)."""
    text, _manifest = doodle_file.read(path)
    return open_project(context, text)


def open_project(context, text):
    """Open the text of a project as a new composition; returns (object, project)."""
    available = set(synth.INSTRUMENT_BY_ID)
    # (validates before anything is created)
    project = web_project.parse(text, available, keep_unplugged=True)
    if context.mode != "OBJECT" and context.active_object is not None:
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.gp2m.add_composition()
    comp = active_composition(context)
    defaults = [layer.name for layer in board.user_layers(comp.data)]
    s = comp.gp2m
    b = project.board
    _song_settings(comp, project)
    # Place the strokes on the board of this composition (its row height and width).
    project = web_project.parse(text, available, s.row_height, s.seconds_width,
                                keep_unplugged=True)

    sounds = {snd.ident: (_load_sound(snd), snd.root, snd.loop is not None)
              for snd in project.sounds if snd.data is not None}
    gp = comp.data
    frame = min(1, context.scene.frame_start)
    wires = {}
    for layer in project.layers:  # the clips of the Sequencer take back their volume and pan
        if layer.clip is not None:
            layer.volume = layer.clip.get("layer", layer.volume)
            wires.update(layer.clip.get("wires") or {})
    for link in (project.desk or {}).get("links") or []:
        if isinstance(link, dict) and isinstance(link.get("id"), str) and link["id"] in wires:
            link["vol"], link["pan"] = wires[link["id"]]
    cache = {}
    created = []
    # The strokes come on the web board (its lowest note); the board here may start lower.
    ox, oz = board.local_offset(s)
    offset = (ox, oz + (b.low_note - s.low_note) * s.row_height)
    for layer in project.layers:
        gp_layer = gp.layers.new(_unique_layer(gp, layer.name))
        gp_layer.use_lights = False
        gp_layer.opacity = layer.volume
        for number, strokes in _keyframes(layer, frame, context.scene):
            drawing = gp_layer.frames.new(number).drawing
            slots = [_slot_for(comp, gp_layer.name, st.instrument, sounds, cache, layer,
                               st.material) for st in strokes]
            _add_strokes(drawing, strokes, slots, offset)
        if layer.instrument_reverb:  # it is the instruments' own, they have it back
            layer.reverb = 0.0
        created.append((gp_layer, layer))
    for name in defaults:  # the empty layers of a new composition
        old = gp.layers.get(name)
        if old is not None and not any(len(f.drawing.strokes) for f in old.frames):
            for slot_index in reversed(range(len(gp.materials))):
                material = gp.materials[slot_index]
                if material is not None and getattr(material, "gp2m_layer", "") == name:
                    from .operators import remove_material_slot
                    remove_material_slot(comp, slot_index)
            gp.layers.remove(old)
    board.ensure_order(gp)
    props.ensure_layer_settings(gp)
    for gp_layer, layer in created:
        settings = props.find_layer_settings(gp, gp_layer.name)
        _layer_settings(gp_layer, settings, layer)
    _restore_automation(comp, context.scene, project, created)
    layers = board.user_layers(gp)
    if layers:
        gp.layers.active = layers[-1]
    comp.name = project.name
    node_tree.ensure_ids(gp)
    _audio_in(project, node_tree.track_ids(gp))
    if project.desk is not None:  # the desk of the web app: the Scrivania of the composition
        node_tree.own_songs(node_tree.ensure_tree(comp, project.desk))
    if project.sections is not None:
        _fit_sections(comp, context.scene, project.sections)
    board.rebuild(comp, context.scene)
    engine.regenerate_safe(comp, context.scene, force=True)
    return comp, project


APP_BORN = "gp2m_app_synths"  # on a composition: the app plays it with its own synths


def _scene_fps(scene):
    return scene.render.fps / scene.render.fps_base


def _keyframes(layer, frame, scene):
    """``(scene frame, strokes)`` of the drawings of an imported layer."""
    if not layer.takes or len(layer.takes) == 1 and abs(layer.takes[0][0]) < 1e-6:
        return [(frame, layer.strokes)]
    out = {}
    for seconds, strokes in layer.takes:
        out[scene.frame_start + int(round(seconds * _scene_fps(scene)))] = strokes
    return sorted(out.items())


def _fit_sections(comp, scene, sections):
    """The last section ends where it did: at its own loop, or at the scene End."""
    comp.gp2m.follow_scene = sections.follow
    if not sections.follow:
        return
    end = scene.frame_start + int(round(sections.end * _scene_fps(scene))) - 1
    others = any(getattr(obj, "gp2m", None) and obj.gp2m.is_composition and obj != comp
                 for obj in scene.objects)
    scene.frame_end = max(scene.frame_end, end) if others else max(end, scene.frame_start)


# --- Blender → web ----------------------------------------------------------------------

def _sound_data(material):
    """Mono float samples at the web app's rate, or None."""
    sound = material.gp2m_sample
    if sound is None:
        return None
    try:
        import aud
        from .samples import _source_path
        source = aud.Sound(_source_path(sound)).resample(web_project.SAMPLE_RATE, True)
        data = source.data()
    except Exception:
        return None
    mono = data.mean(axis=1) if data.ndim == 2 else data
    peak = float(np.max(np.abs(mono))) if len(mono) else 0.0
    # (as loud as the add-on plays it: samples.instrument_key)
    return (mono / peak if peak > 0.0 else mono).astype(np.float32)


LIBRARY_SECONDS = 12.0  # the longest note of a library written in a .doodle


def _library_sound(material, pitches, ident):
    """The note of a SoundFont or .sfz nearest to the ones drawn, as a sound of the web app
    (it cannot read libraries), or None."""
    from . import samples
    key = samples.library_key(material)[len(synth.LIBRARY_PREFIX):]
    zones = synth.SAMPLES.get(key)
    if not zones:
        return None
    zone = synth.pick_zone(zones, float(np.median(pitches)))
    root = min(max(int(round(zone.root)), 0), 127)
    step = zone.rate / web_project.SAMPLE_RATE * 2.0 ** ((root - zone.root) / 12.0)
    data = np.asarray(zone.data, dtype=np.float64)[zone.offset:]
    count = int(min((len(data) - 1) / step, LIBRARY_SECONDS * web_project.SAMPLE_RATE))
    if count < 2:
        return None
    data = np.interp(np.arange(count) * step, np.arange(len(data)), data) * zone.gain
    loop = None
    if zone.loop:
        loop = tuple(max(v - zone.offset, 0) / step / web_project.SAMPLE_RATE
                     for v in (zone.loop_start, zone.loop_end))
        if loop[1] > count / web_project.SAMPLE_RATE or loop[1] <= loop[0]:
            loop = None
    return web_project.Sound(ident=ident, name=board.material_label(material), root=root,
                             data=data.astype(np.float32), loop=loop)


def _material_block(material, ident, gain, level, start, loop, fps):
    """What an instrument has only in Blender (web_project.Layer.materials)."""
    fx = material.gp2m_fx
    hidden = reader.material_muted(material)
    block = {"inst": ident, "level": round(level, 5), "volume": round(gain, 5)}
    if any(getattr(fx, name) for name in ("use_echo", "use_reverb", "use_lofi")):
        block["fx"] = {name: getattr(fx, name) for name in web_project.BLENDER_FX}
    auto, _now = _fx_automation(fx, start, loop, fps, animix.fcurves(material))
    if auto:
        block["auto"] = {name: [[round(float(f), 7), round(float(v), 6)] for f, v in points]
                         for name, points in auto.items()}
    if hidden:
        block["hidden"] = True
    label = board.material_label(material)
    if label != synth.get_instrument(material.gp2m_instrument).label:
        block["name"] = label
    if material.gp2m_instrument == "LIBRARY":
        block["library"] = bpy.path.abspath(material.gp2m_library_path)
        block["preset"] = material.gp2m_library_preset
    return block


def _evaluated(comp):
    """``(layers by name, layers whose modifiers are already in the strokes, thickness of the
    volume shown)`` when the composition is read after Blender's modifiers, else None."""
    if not comp.gp2m.use_modifiers:
        return None
    from .feedback import radius_divisors
    data = comp.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    return data.layers, engine._shown_on_strokes(comp), radius_divisors(comp)


def _drawn_strokes(comp, layer, scene, evaluated, palette, take=None):
    """``(slot, points, radius, opacity, times, softness, filled, cyclic, free, exact)`` of the
    strokes of a layer, in board coordinates, as the render reads them. ``take``: one of its
    drawings (None: the one heard at the start)."""
    if take is not None:
        drawing, divisors = take, None
    elif evaluated is None:
        drawing, divisors = reader.drawing_at(layer, scene.frame_start), None
    else:
        source = evaluated[0].get(layer.name)
        frame = source.current_frame() if source is not None else None
        drawing, divisors = frame.drawing if frame is not None else None, evaluated[2]
    curves = len(drawing.strokes) if drawing is not None else 0
    if not curves:
        return
    offsets = np.empty(curves + 1, dtype=np.int32)
    drawing.curve_offsets.foreach_get("value", offsets)
    points = int(offsets[-1])
    matrix = np.asarray(reader._board_space(comp, layer.matrix_local), dtype=np.float64)
    position = reader._attribute(drawing, "position", points, 3).astype(np.float64)
    position = position @ matrix[:3, :3].T + matrix[:3, 3]
    radius = reader._attribute(drawing, "radius", points, default=0.01)
    opacity = reader._attribute(drawing, "opacity", points, default=1.0)
    slots = reader._attribute(drawing, "material_index", curves, default=0).astype(int)
    fill_id = reader._attribute(drawing, "fill_id", curves, default=0).astype(int)
    cyclic = reader._attribute(drawing, "cyclic", curves, default=0).astype(bool)
    softness = reader._attribute(drawing, "softness", curves, default=0.0)
    free = reader._attribute(drawing, reader.FREE, curves, default=0).astype(bool)
    exact = reader._attribute(drawing, reader.EXACT, curves, default=0).astype(bool)
    times = reader._attribute(drawing, "delta_time", points) \
        if drawing.attributes.get("delta_time") is not None else None
    color = reader._attribute(drawing, "vertex_color", points, 4) \
        if palette and drawing.attributes.get("vertex_color") is not None else None
    for i in range(curves):
        a, b = int(offsets[i]), int(offsets[i + 1])
        if b <= a:
            continue
        slot = int(slots[i])
        paint = reader.stroke_paint(color[a:b]) if color is not None else None
        if paint is not None:  # the color picks the instrument
            slot = palette[reader.nearest_color(paint, [rgb for rgb, _slot in palette])][1]
        yield (slot, position[a:b], radius[a:b].astype(np.float64) / (divisors or {}).get(slot, 1.0),
               opacity[a:b].astype(np.float64), None if times is None else times[a:b].astype(np.float64),
               float(softness[i]), bool(fill_id[i]) and b - a >= 3, bool(cyclic[i]),
               bool(free[i]), bool(exact[i]))


WIRE_VOLUME_MAX = 1.5  # the loudest a wire of the web app's Mixer gets


def _clip_mix(gp, layer, curves=None):
    """``(volume, pan)`` of the clip of a layer and of the groups around it, the ones that
    the Sequencer adds to the layer's own volume (the web app has no groups and no clips).
    A keyframed value is not here but in the automation (_automation) when ``curves`` are
    given, else it counts as it is now."""
    volume, pan = 1.0, 0.0
    for node in [layer, *board.ancestors(layer)]:
        item = props.find_layer_settings(gp, node.name)
        if item is not None:
            volume *= animix.static_volume(item, curves or {})
            pan += animix.static_pan(item, curves or {})
    return volume, min(max(pan, -1.0), 1.0)


def _thin(points, tolerance):
    """The points of a line that are needed to draw it (Douglas-Peucker on the values)."""
    keep = np.zeros(len(points), dtype=bool)
    keep[[0, -1]] = True
    todo = [(0, len(points) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        x, y = points[a:b + 1, 0], points[a:b + 1, 1]
        gap = np.abs(y - (y[0] + (y[-1] - y[0]) * (x - x[0]) / (x[-1] - x[0])))
        worst = int(np.argmax(gap))
        if gap[worst] > tolerance:
            keep[a + worst] = True
            todo += [(a, a + worst), (a + worst, b)]
    return points[keep]


def _automation(gp, layer, start, loop, fps, curves):
    """``(volume, pan)`` of a layer moved by keyframes along the first loop, each as points
    ``[[place in the loop, value], ...]`` or None (web app: ``desk.auto``)."""
    env = animix.envelope(gp, layer.name, start, loop, fps, curves)
    if env is None:
        return None, None

    def points(values):
        if values is None:
            return None
        seconds = np.arange(len(values)) / env.rate
        inside = np.append(seconds[seconds < loop - 1e-9], loop)
        out = np.column_stack([inside / loop, np.interp(inside, seconds, values)])
        if float(np.ptp(out[:, 1])) < 1e-6:
            return out[:1]  # a single keyframe: the same all along
        for tolerance in (1e-4, 1e-3, 1e-2, 1.0):
            thin = _thin(out, tolerance)
            if len(thin) <= web_project.AUTO_MAX:
                break
        return thin
    return points(env.volume), points(env.pan)


def _animate(gp, owner, name, points, start, loop, fps, again=True):
    """Keyframes on a number of a layer from ``(place in the loop, value)`` points; ``again``:
    the loop goes round as in the web app."""
    path = owner.path_from_id(name)
    curve = curves_of.ensure(gp, path, start)
    keys = curve.keyframe_points
    keys.clear()
    keys.add(len(points))
    co = np.column_stack([start + points[:, 0] * loop * fps, points[:, 1]])
    keys.foreach_set("co", co.astype(np.float32).ravel())
    keys.foreach_set("interpolation", [
        curves_of.CONSTANT if name.startswith("use_") else curves_of.LINEAR] * len(points))
    curve.update()
    if again and len(points) > 1 and not any(m.type == "CYCLES" for m in curve.modifiers):
        curve.modifiers.new("CYCLES")


def _web_loop(bpm, length):
    """The seconds of the loop of the web app: whole bars."""
    beat_seconds = 60.0 / max(bpm, 1e-6)
    return web_project.whole_bars(length, beat_seconds) * 4 * beat_seconds


def _sections(comp, scene):
    """The keyframe sections of a composition (engine.plan_composition), or None."""
    if not comp.gp2m.use_sections:
        return None
    fps, length = _scene_fps(scene), float(comp.gp2m.length)
    times = [(number - scene.frame_start) / fps for number in engine.section_frames(comp, scene)]
    follow = engine.follows_scene(comp, scene)
    until = engine.scene_seconds(scene) if follow else 0.0
    if len(times) == 1 and not follow:
        return None  # one drawing: the plain loop
    return web_sections.Sections(times=times, length=length, follow=follow,
                                 end=until if until > times[-1] else times[-1] + length)


def _takes(layer, scene, evaluated, sections):
    """``[(seconds, drawing)]`` of the keyframes of a layer to write in the file; the drawing
    is None for the one read after Blender's modifiers (always the one shown now)."""
    if evaluated is not None:
        return [(0.0, None)]
    fps, out = _scene_fps(scene), {}
    for frame in layer.frames:
        if frame.drawing is None:
            continue
        seconds = (frame.frame_number - scene.frame_start) / fps
        out[max(seconds, 0.0) if sections is not None else seconds] = frame.drawing
    if not out:
        return [(0.0, None)]
    return sorted(out.items(), key=lambda item: item[0])


def _restore_automation(comp, scene, project, created):
    """The volume and pan written along the loop in the web app (``desk.auto``) become
    keyframes on the clips of the layers."""
    gp, loop = comp.data, _web_loop(comp.gp2m.bpm, project.board.length)
    fps = scene.render.fps / scene.render.fps_base
    start = engine.composition_start_frame(comp, scene)
    for gp_layer, layer in created:
        volume, pan = project.automation(layer.ident)
        settings = props.find_layer_settings(gp, gp_layer.name)
        if settings is None:
            continue
        for block in layer.materials:  # the effects of its instruments
            material = block.get("material")
            for name, points in block["auto"].items() if material is not None else ():
                if name in material.gp2m_fx.bl_rna.properties:
                    _animate(material, material.gp2m_fx, name, points, start, loop, fps,
                             again=False)
        for name, points in layer.auto.items():
            if name in settings.bl_rna.properties:
                _animate(gp, settings, name, points, start, loop, fps, again=False)
        clip = layer.clip or {}
        if volume is not None:
            factor = clip.get("louder", 1.0) * (clip["volume"] if "wires" in clip else 1.0)
            if clip.get("moves") == "opacity" and clip["volume"] > 1e-4:
                volume[:, 1] = np.clip(volume[:, 1] * factor / clip["volume"], 0.0, 1.0)
                _animate(gp, gp_layer, "opacity", volume, start, loop, fps)
            else:
                if gp_layer.opacity <= 1e-4:
                    gp_layer.opacity = 1.0
                volume[:, 1] *= factor / gp_layer.opacity
                _animate(gp, settings, "clip_volume", volume, start, loop, fps)
        if pan is not None:
            pan[:, 1] = np.clip(pan[:, 1] + (clip["pan"] if "wires" in clip else 0.0), -1.0, 1.0)
            _animate(gp, settings, "clip_pan", pan, start, loop, fps)


FX_MIXES = {**animix.FX_GATES, "vinyl_amount": "use_vinyl", "repeat_mix": "use_repeat",
            "gate_depth": "use_gate", "mod_mix": "use_modulation", "vocal_mix": "use_vocal",
            "distortion": "use_distortion", "freeze_mix": "use_freeze", "grain_mix": "use_grain"}


def _fx_automation(settings, start, loop, fps, curves):
    """The effects of a layer moved by keyframes: ``(curves, values)``. ``curves``: what goes in
    ``web_project.Layer.auto``; ``values``: the settings that stand for them in the web app (an
    effect that is on for a while is on, its amount the highest it gets)."""
    if settings is None or not curves:
        return {}, {}
    gates = {**animix.PERFORMANCE_PROPS, **animix.COLOR_PROPS}
    auto, values = {}, {}
    timing = (start, loop, fps)

    def points(found):
        seconds = np.arange(len(found.values)) / found.rate
        inside = np.append(seconds[seconds < loop - 1e-9], loop)
        out = np.column_stack([inside / loop, np.interp(inside, seconds, found.values)])
        span = float(np.ptp(out[:, 1]))
        for tolerance in (1e-5, 1e-4, 1e-3, 1e-2, 1.0):
            thin = _thin(out, tolerance * max(span, 1e-9))
            if len(thin) <= web_project.AUTO_MAX:
                break
        return thin
    for name in (*animix.FX_GATES.values(), *animix.FX_PROPS, *gates):
        if not hasattr(settings, name) or name in gates and not getattr(settings, gates[name]):
            continue
        found = animix.automation(settings, name, timing, curves, *(
            (None, None) if name in animix.FX_GATES.values() else animix._limits(settings, name)))
        if found is None:
            continue
        if not isinstance(found, effects.Automation):
            values[name] = found > 0.5 if name.startswith("use_") else found
            continue
        if name.startswith("use_"):
            found = found.mapped(lambda v: (v > 0.5).astype(float))
        auto[name] = points(found)
        if name.startswith("use_") or name in FX_MIXES:
            values[name] = True if name.startswith("use_") else found.high
    for mix, gate in animix.FX_GATES.items():  # an effect that is off all along
        if not values.get(gate, getattr(settings, gate, False)):
            for name in (mix, gate, *(("filter_cutoff", "filter_resonance")
                                      if gate == "use_filter" else ())):
                auto.pop(name, None)
    return auto, values


def _to_wires(desk, ident, volume, pan):
    """Put a volume and a pan on the wires that take a track to its Mixers: what they were and
    are, ``[[id, volume, pan, volume now, pan now]]``. None when the
    track also goes elsewhere (or nowhere): there the wire has no volume of its own."""
    mixers = {x.get("id") for x in desk.get("extra") or [] if x.get("kind") == "mixer"}
    wires = [link for link in desk.get("links") or []
             if link.get("from") == ident and not link.get("param")]
    if not wires or any(link.get("to") not in mixers for link in wires):
        return None
    if any(link.get("vol", 1.0) * volume > WIRE_VOLUME_MAX for link in wires):
        return None
    out = []
    for link in wires:
        old = [link.get("vol", 1.0), link.get("pan", 0.0)]
        link["vol"] = round(link.get("vol", 1.0) * volume, 4)
        link["pan"] = round(min(max(link.get("pan", 0.0) + pan, -1.0), 1.0), 4)
        out.append([link.get("id"), *old, link["vol"], link["pan"]])
    return out


def _instrument_reverb(materials):
    """The reverb that all the instruments of a layer have in common (the web app has one
    for each track), or 0."""
    amounts = {round(float(m.gp2m_fx.reverb_mix), 3) if m.gp2m_fx.use_reverb else 0.0
               for m in materials}
    return amounts.pop() if len(amounts) == 1 else 0.0


def _layer_mods(settings, shown):
    """The settings of a layer; ``shown``: its modifiers are already in the strokes."""
    values = props.layer_values(settings) if settings is not None else {}
    return {k: v for k, v in values.items() if not (shown and k in props.LAYER_MOD_PROPS)}


WEB_SOUND = "gp2m_web_sound"  # on a material: the id of its sound in the app, whose sound it is


def _sound_id(project, material):
    """The id of the sound of a material: always the same, the app's for a sound of the app."""
    source = material.gp2m_library_path if material.gp2m_instrument == "LIBRARY" \
        else material.gp2m_sample.name if material.gp2m_sample is not None else ""
    kept = material.get(WEB_SOUND)
    if kept is not None and len(kept) == 2 and kept[1] == source:
        twin = next((sound for sound in project.sounds if sound.ident == kept[0]), None)
        if twin is None or (twin.name, twin.root) == (material.get(
                board.LABEL_KEY, material.name), material.gp2m_sample_root):
            return kept[0]
    key = desk_graph.new_id("SMP:")
    material[WEB_SOUND] = [key, source]
    return key


def _own_sound(project, material, ident, pitches, light=False):
    """Put the sound of a Campione or a Libreria in the project; its id, or None. ``light``:
    without reading it."""
    key = _sound_id(project, material)
    if any(sound.ident == key for sound in project.sounds):
        return key  # another layer plays the same one
    if light:
        there = bool(material.gp2m_library_path) if ident == "LIBRARY" \
            else material.gp2m_sample is not None
        sound = web_project.Sound(
            ident=key, name=material.get(board.LABEL_KEY, material.name),
            root=60 if ident == "LIBRARY" else material.gp2m_sample_root,
            data=np.zeros(1, np.float32),
            loop=(0.0, 0.0) if ident != "LIBRARY" and material.gp2m_sample_loop else None) \
            if there else None
    elif ident == "LIBRARY":
        sound = _library_sound(material, pitches, key)
    else:
        data = _sound_data(material) if material.gp2m_sample is not None else None
        sound = web_project.Sound(
            ident=key, name=material.get(board.LABEL_KEY, material.name),
            root=material.gp2m_sample_root, data=data,
            loop=(0.0, 0.0) if material.gp2m_sample_loop else None) if data is not None else None
    if sound is None:
        return None
    project.sounds.append(sound)
    return key


def collect_project(comp, scene, live=False):
    """The composition as a :class:`web_project.Project` (keyframe at the scene start).
    ``live``: to compare it with itself (``live.py``): the strokes as they are drawn, before
    Blender's modifiers, and the sounds only by name."""
    s = comp.gp2m
    bit = beat.is_beat(s)
    octaves = s.octaves if bit else min(8, math.ceil(board.span(s) / 12))
    sections = _sections(comp, scene)
    b = web_project.Board(bpm=s.bpm, length=s.length if sections is None else sections.end, low_note=s.low_note, octaves=octaves,
                          row_height=s.row_height, seconds_width=s.seconds_width)
    project = web_project.Project(name=comp.name, board=b, scale=s.scale,
                                  root=music.NOTE_NAMES.index(s.root), grid=s.time_grid,
                                  swing=s.swing, quantize=s.quantize_strength,
                                  ambience=s.ambience if s.use_master else 0.0, room=s.room,
                                  key_changes=[(c.bar, c.scale, music.NOTE_NAMES.index(c.root))
                                               for c in s.key_changes],
                                  use_key_changes=bool(s.use_key_changes),
                                  blender={name: getattr(s, name)
                                           for name in web_project.BLENDER_ONLY},
                                  sections=sections, blender_synths=not comp.get(APP_BORN))
    gp = comp.data
    materials = list(gp.materials)
    sound_keys = {}
    tree = node_tree.tree_of(gp)
    if tree is not None:  # the Scrivania goes with the project, as the desk of the web app
        project.desk = node_tree.to_desk(tree)
        _audio_out(project, tree)
    evaluated = None if live else _evaluated(comp)
    curves = animix.fcurves(gp)
    if tree is None and animix.has_animation(gp):  # the web app keeps automation on its desk
        node_tree.ensure_ids(gp)
        project.desk = desk_graph.wired({}, node_tree.track_ids(gp))
    start, loop = engine.composition_start_frame(comp, scene), _web_loop(s.bpm, b.length)
    fps = scene.render.fps / scene.render.fps_base
    for layer in board.user_layers(gp):
        settings = props.find_layer_settings(gp, layer.name)
        moved_fx, now = _fx_automation(settings, start, loop, fps, curves)

        def fx_now(name):
            return now.get(name, getattr(settings, name))
        out = web_project.Layer(
            name=layer.name, mode=settings.mode if settings else "QUANTIZED",
            visible=not board.is_hidden(layer),
            muted=board.is_hidden(layer) or props.layer_silent(gp, layer.name, wires=False),
            volume=props.layer_volume(gp, layer),
            reverb=float(fx_now("reverb_mix")) if settings and fx_now("use_reverb") else 0.0,
            harmony=getattr(settings, "harmony", "OFF") if settings else "OFF",
            filter={"type": settings.filter_type, "cutoff": fx_now("filter_cutoff"),
                    "res": fx_now("filter_resonance"), "mix": fx_now("filter_mix")}
            if settings and fx_now("use_filter") else None,
            mods={**_layer_mods(settings, evaluated is not None and layer.name in evaluated[1]),
                  **now},
            auto=moved_fx,
            repeat={"note_repeat": True, "note_repeat_beats": settings.note_repeat_beats,
                    "note_repeat_fade": float(settings.note_repeat_fade)}
            if settings and settings.note_repeat else {})
        out.ident = settings.web_id if settings is not None else ""
        if settings is not None:
            defaults = settings.bl_rna.properties
            out.blender = {name: getattr(settings, name) for name in web_project.BLENDER_LAYER_ONLY
                           if getattr(settings, name) != defaults[name].default}
        try:
            plugs = json.loads(settings.web_plugs) if settings is not None and settings.web_plugs \
                else None
        except ValueError:
            plugs = None
        out.plugs = plugs if isinstance(plugs, dict) else None
        if out.plugs is not None and tree is not None:  # the levels are the Strumenti wired in
            old = [v for v in out.plugs.get("levels") or [] if isinstance(v, dict)]
            colours = {v.get("id"): v.get("color") for v in old if v.get("color")}
            order = [v.get("id") for v in old]
            fresh = sorted(instruments.levels(tree, layer.name),  # in the order they were
                           key=lambda v: order.index(v["id"]) if v["id"] in order else len(order))
            out.plugs = {"off": list(out.plugs.get("off") or []),
                         "levels": [{**v, "color": colours[v["id"]]} if v["id"] in colours else v
                                    for v in fresh]}
        project.layers.append(out)
        moving = curves if project.desk is not None else None  # (the web has it on its desk)
        moved_volume, moved_pan = _automation(gp, layer, start, loop, fps, moving) \
            if moving else (None, None)
        clip_volume, clip_pan = _clip_mix(gp, layer, moving)
        louder = 1.0  # what the volume of a web track (at most 1) cannot hold
        if moved_volume is not None and animix.opacity_animated(gp, layer.name, curves):
            out.volume = 1.0
        if abs(clip_volume - 1.0) > 1e-4 or abs(clip_pan) > 1e-4 or moved_volume is not None:
            out.clip = {"volume": clip_volume, "pan": clip_pan}
            wires = _to_wires(project.desk, out.ident, clip_volume, clip_pan) \
                if project.desk is not None else None
            if wires:
                out.clip["wires"] = wires
                total = out.volume
            else:
                total = out.volume * clip_volume
                out.clip["layer"] = out.volume
                out.pan = clip_pan
            if moved_volume is not None and not any(
                    animix.is_animated(props.find_layer_settings(gp, node.name), "clip_volume",
                                       curves)
                    for node in [layer, *board.ancestors(layer)]
                    if props.find_layer_settings(gp, node.name) is not None):
                out.clip["moves"] = "opacity"  # the clip stays still, after the limiter
            peak = float(np.max(moved_volume[:, 1])) if moved_volume is not None else 1.0
            louder = max(total * peak, total, 1.0)
            if moved_volume is not None:
                moved_volume[:, 1] *= total / louder
            if louder > 1.0:
                out.clip["louder"] = louder
            if not wires:
                out.volume = min(total / louder if moved_volume is not None else total, 1.0)
                out.clip.update(vol=out.volume, p=clip_pan)
        if moved_pan is not None:
            moved_pan[:, 1] = np.clip(moved_pan[:, 1] + out.pan, -1.0, 1.0)
        project.automate(out.ident, moved_volume, moved_pan)
        used, gains, places, drawn = {}, {}, {}, []
        palette = reader.paint_palette(comp, layer.name) if reader.paints_instruments() else None
        out.takes = []
        for seconds, take in _takes(layer, scene, evaluated, sections):
            out.takes.append((seconds, []))
            for slot, points, radius, opacity, times, softness, filled, cyclic, free, exact in \
                    _drawn_strokes(comp, layer, scene, evaluated, palette, take):
                material = materials[slot] if 0 <= slot < len(materials) else None
                if material is None:
                    continue  # (a board material on a layer of the user plays, as in the render)
                z = points[:, 2]
                ident = getattr(material, "gp2m_instrument", synth.DEFAULT_INSTRUMENT)
                if bit:  # Ritmica: the lane says which drum, on the row where it sounds as it is
                    ident = beat.lane_drum(s, beat.stroke_lane(s, z))
                    if beat.is_empty(ident):
                        continue
                    z = np.full(len(z), (beat.lane_pitch(ident) + 0.5 - s.low_note) * s.row_height)
                stroke = web_project.Stroke(
                    x=points[:, 0], z=z, radius=radius, opacity=float(np.mean(opacity)), times=times,
                    instrument=ident, filled=not bit and filled, softness=softness,
                    cyclic=not bit and cyclic, free=free, exact=exact)
                if float(np.ptp(opacity)) > 1e-3:
                    stroke.opacities = opacity
                drawn.append((stroke, material, out.takes[-1][1]))
        for ident, material in dict.fromkeys(  # the sounds of their own go in the file
                (st.instrument, m) for st, m, _take in drawn
                if st.instrument in ("SAMPLE", "LIBRARY")):
            if material.name not in sound_keys:
                sound_keys[material.name] = _own_sound(project, material, ident, [
                    float(np.median(st.z)) / s.row_height + s.low_note - 0.5
                    for st, m, _take in drawn if m == material], light=live)
        heard = web_project.heard_take(out.takes)[1]
        if sections is None:  # the drawing that is heard decides the levels and the reverb
            drawn.sort(key=lambda item: item[2] is not heard)
        for stroke, material, take in drawn:
            if sections is not None or take is heard:
                used[material.name] = material
            if stroke.instrument in ("SAMPLE", "LIBRARY"):
                stroke.instrument = sound_keys[material.name] or "EPIANO"
            gain = reader.material_gain(material)
            level = gains.setdefault(  # hidden: not heard
                stroke.instrument, 0.0 if reader.material_muted(material) else gain)
            place = (stroke.instrument, material.name)
            if place not in places:
                block = _material_block(material, stroke.instrument, gain, min(
                    level * louder, web_project.LEVEL_MAX), start, loop, fps)
                places[place] = len(out.materials)
                out.materials.append(block)
                out.material_names.append(material.name)
            stroke.material = places[place]
            take.append(stroke)
        out.strokes = heard
        out.gains = {ident: gain * louder for ident, gain in gains.items()}
        if out.reverb <= 0.0:
            out.reverb = _instrument_reverb(used.values())
            out.instrument_reverb = out.reverb > 0.0
    if tree is not None:
        instruments.web_gaps(project)
    return project


# --- Operators --------------------------------------------------------------------------

class GP2M_OT_import_web(bpy.types.Operator, ImportHelper):
    """Apri un progetto di Doodle Music (.doodle, o il vecchio .json) come nuova composizione"""

    bl_idname = "gp2m.import_web"
    bl_label = "Apri progetto Doodle Music"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".doodle"
    filter_glob: StringProperty(default="*.doodle;*.json", options={"HIDDEN"})

    def invoke(self, context, event):
        if self.filepath and os.path.isfile(self.filepath):  # dropped on Blender: open it straight away
            return self.execute(context)
        return super().invoke(context, event)

    def execute(self, context):
        try:
            comp, project = import_project(context, self.filepath)
        except (OSError, UnicodeDecodeError, web_project.ProjectError, doodle_file.DoodleError) as error:
            self.report({"ERROR"}, f"Progetto non leggibile: {error}")
            return {"CANCELLED"}
        count = sum(len(layer.strokes) for layer in project.layers)
        message = f"{comp.name}: {count} tratti in {len(project.layers)} livelli"
        if project.skipped:
            message += " (onde disegnate suonate col piano elettrico)"
        self.report({"INFO"}, message)
        return {"FINISHED"}


class GP2M_OT_export_web(bpy.types.Operator, ExportHelper):
    """Salva la composizione come progetto della web app (.json), da aprire sull'iPad"""

    bl_idname = "gp2m.export_web"
    bl_label = "Salva per la web app"

    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})
    include_sounds: BoolProperty(name="Includi i campioni", default=True,
                                 description="Gli strumenti Campione entrano nel file come "
                                 "suoni della web app")

    @classmethod
    def poll(cls, context):
        return active_composition(context) is not None

    def invoke(self, context, event):
        comp = active_composition(context)
        if comp is not None and not self.filepath:
            self.filepath = bpy.path.clean_name(comp.name) + ".json"
        return super().invoke(context, event)

    def execute(self, context):
        comp = active_composition(context)
        project = collect_project(comp, context.scene)
        if not self.include_sounds:
            project.sounds = []
            for track in project.audio:
                track.data = None
        try:
            with open(self.filepath, "w", encoding="utf-8") as handle:
                handle.write(web_project.dump(project))
        except OSError as error:
            self.report({"ERROR"}, f"Salvataggio non riuscito: {error}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Salvato: {os.path.basename(self.filepath)}")
        return {"FINISHED"}


class GP2M_OT_export_doodle(bpy.types.Operator, ExportHelper):
    """Salva la composizione come progetto Doodle Music (.doodle): si apre nell'app iPad e nella
    web app, con i campioni dentro e il disegno come copertina"""

    bl_idname = "gp2m.export_doodle"
    bl_label = "Salva progetto Doodle Music"

    filename_ext = doodle_file.EXTENSION
    filter_glob: StringProperty(default="*.doodle", options={"HIDDEN"})
    include_sounds: BoolProperty(name="Includi i campioni", default=True,
                                 description="Gli strumenti Campione entrano nel file come "
                                 "suoni dell'app")

    @classmethod
    def poll(cls, context):
        return active_composition(context) is not None

    def invoke(self, context, event):
        comp = active_composition(context)
        if comp is not None and not self.filepath:
            self.filepath = bpy.path.clean_name(comp.name) + doodle_file.EXTENSION
        return super().invoke(context, event)

    def execute(self, context):
        comp = active_composition(context)
        project = collect_project(comp, context.scene)
        if not self.include_sounds:
            project.sounds = []
            for track in project.audio:
                track.data = None
        try:
            doodle_file.write(self.filepath, web_project.dump(project))
        except OSError as error:
            self.report({"ERROR"}, f"Salvataggio non riuscito: {error}")
            return {"CANCELLED"}
        if project.left_out:
            self.report({"WARNING"}, f"{project.left_out} disegni che non si sentono erano troppo "
                        "pesanti: non sono nel file")
        self.report({"INFO"}, f"Salvato: {os.path.basename(self.filepath)}")
        return {"FINISHED"}


class GP2M_FH_doodle(bpy.types.FileHandler):
    """A .doodle dragged onto Blender opens as a new composition."""

    bl_idname = "GP2M_FH_doodle"
    bl_label = "Progetto Doodle Music"
    bl_import_operator = "gp2m.import_web"
    bl_export_operator = "gp2m.export_doodle"
    bl_file_extensions = ".doodle"

    @classmethod
    def poll_drop(cls, context):
        return context.area is not None and context.area.type in {"VIEW_3D", "OUTLINER", "PROPERTIES"}


def menu_import(self, _context):
    self.layout.operator(GP2M_OT_import_web.bl_idname,
                         text="Progetto Doodle Music (.doodle, .json)", icon="URL")


def menu_export(self, _context):
    self.layout.operator(GP2M_OT_export_doodle.bl_idname,
                         text="Progetto Doodle Music (.doodle)", icon="URL")
    self.layout.operator(GP2M_OT_export_web.bl_idname,
                         text="Progetto Doodle Music web (.json)", icon="URL")


classes = (GP2M_OT_import_web, GP2M_OT_export_web, GP2M_OT_export_doodle, GP2M_FH_doodle)


def register():
    bpy.types.TOPBAR_MT_file_import.append(menu_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_export)


def unregister():
    bpy.types.TOPBAR_MT_file_export.remove(menu_export)
    bpy.types.TOPBAR_MT_file_import.remove(menu_import)
