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

from . import (beat, board, doodle_file, engine, instruments, music, node_tree, props, reader,
               synth, web_project)
from .operators import active_composition, append_instrument


# --- Web → Blender ----------------------------------------------------------------------

def _write_wav(path, data, rate):
    pcm = (np.clip(data, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(path, "wb") as handle:
        handle.setnchannels(1)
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


def _slot_for(comp, layer_name, key, sounds, cache):
    """Material slot of ``key`` (instrument id or web sound id) for a layer."""
    if (layer_name, key) in cache:
        return cache[(layer_name, key)]
    if key in sounds:
        material = board.instrument_material(synth.get_instrument("SAMPLE"))
        sound, root = sounds[key]
        material.name = material[board.LABEL_KEY] = sound.name
        material.gp2m_sample = sound
        material.gp2m_sample_root = root
    else:
        material = board.instrument_material(synth.get_instrument(key))
    material.gp2m_layer = layer_name
    cache[(layer_name, key)] = index = append_instrument(comp, material)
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
    opacity = np.concatenate([np.full(n, s.opacity, np.float32) for s, n in zip(strokes, counts)])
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
    if any(s.filled for s in strokes):
        fill = np.array([first_curve + i + 1 if s.filled else 0 for i, s in enumerate(strokes)],
                        np.int32)
        board.write_attribute(attrs, "fill_id", "INT", "CURVE", "value", first_curve, fill, 0)
        for i, s in enumerate(strokes):
            if s.filled:
                drawing.strokes[first_curve + i].cyclic = True
    drawing.tag_positions_changed()


def _unique_layer(gp, name):
    base, index = name[:56] or "Livello", 2
    while gp.layers.get(name) is not None:
        name = f"{base} {index}"
        index += 1
    return name


def import_project(context, path):
    """Open a project (.doodle or .json) as a new composition; returns (object, project)."""
    text, _manifest = doodle_file.read(path)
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
    s.bpm, s.length = b.bpm, b.length
    board.fit_range(s, b.low_note, b.octaves * 12)  # C4 to C5 stays on the board
    s.scale = project.scale
    s.root = music.NOTE_NAMES[project.root]
    s.time_grid = project.grid
    s.room = project.room
    s.key_changes.clear()
    for bar, scale, root in project.key_changes:
        item = s.key_changes.add()
        item.bar, item.scale, item.root = bar, scale, music.NOTE_NAMES[root]
    s.use_key_changes = project.use_key_changes
    # Place the strokes on the board of this composition (its row height and width).
    project = web_project.parse(text, available, s.row_height, s.seconds_width,
                                keep_unplugged=True)

    sounds = {snd.ident: (_load_sound(snd), snd.root)
              for snd in project.sounds if snd.data is not None}
    gp = comp.data
    frame = min(1, context.scene.frame_start)
    cache = {}
    created = []
    # The strokes come on the web board (its lowest note); the board here may start lower.
    ox, oz = board.local_offset(s)
    offset = (ox, oz + (b.low_note - s.low_note) * s.row_height)
    for layer in project.layers:
        gp_layer = gp.layers.new(_unique_layer(gp, layer.name))
        gp_layer.use_lights = False
        gp_layer.opacity = layer.volume
        drawing = gp_layer.frames.new(frame).drawing
        slots = [_slot_for(comp, gp_layer.name, st.instrument, sounds, cache)
                 for st in layer.strokes]
        for st, slot in zip(layer.strokes, slots):  # "Volume" of the instrument
            if st.instrument in layer.gains and 0 <= slot < len(gp.materials):
                gp.materials[slot].gp2m_volume = layer.gains[st.instrument]
        _add_strokes(drawing, layer.strokes, slots, offset)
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
            # modifiers, then the effects and the Voce (the add-on's own names)
            for key, value in {**layer.mods, **layer.fx, **layer.voice, **layer.repeat}.items():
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
            settings.web_id = layer.ident  # the Traccia of the web desk is this layer
            settings.web_plugs = json.dumps(layer.plugs, separators=(",", ":")) \
                if isinstance(layer.plugs, dict) else ""
    layers = board.user_layers(gp)
    if layers:
        gp.layers.active = layers[-1]
    comp.name = project.name
    node_tree.ensure_ids(gp)
    if project.desk is not None:  # the desk of the web app: the Scrivania of the composition
        node_tree.own_songs(node_tree.ensure_tree(comp, project.desk))
    board.rebuild(comp, context.scene)
    engine.regenerate_safe(comp, context.scene, force=True)
    return comp, project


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
    return (mono / peak).astype(np.float32) if peak > 1.0 else mono.astype(np.float32)


WIRE_VOLUME_MAX = 1.5  # the loudest a wire of the web app's Mixer gets


def _clip_mix(gp, layer):
    """``(volume, pan)`` of the clip of a layer and of the groups around it, the ones that
    the Sequencer adds to the layer's own volume (the web app has no groups and no clips).
    A keyframed value counts as it is now."""
    volume, pan = 1.0, 0.0
    for node in [layer, *board.ancestors(layer)]:
        item = props.find_layer_settings(gp, node.name)
        if item is not None:
            volume *= float(item.clip_volume)
            pan += float(item.clip_pan)
    return volume, min(max(pan, -1.0), 1.0)


def _to_wires(desk, ident, volume, pan):
    """Put a volume and a pan on the wires that take a track to its Mixers. False when the
    track also goes elsewhere (or nowhere): there the wire has no volume of its own."""
    mixers = {x.get("id") for x in desk.get("extra") or [] if x.get("kind") == "mixer"}
    wires = [link for link in desk.get("links") or []
             if link.get("from") == ident and not link.get("param")]
    if not wires or any(link.get("to") not in mixers for link in wires):
        return False
    if any(link.get("vol", 1.0) * volume > WIRE_VOLUME_MAX for link in wires):
        return False
    for link in wires:
        link["vol"] = round(link.get("vol", 1.0) * volume, 4)
        link["pan"] = round(min(max(link.get("pan", 0.0) + pan, -1.0), 1.0), 4)
    return True


def _instrument_reverb(materials):
    """The reverb that all the instruments of a layer have in common (the web app has one
    for each track), or 0."""
    amounts = {round(float(m.gp2m_fx.reverb_mix), 3) if m.gp2m_fx.use_reverb else 0.0
               for m in materials}
    return amounts.pop() if len(amounts) == 1 else 0.0


def collect_project(comp, scene):
    """The composition as a :class:`web_project.Project` (keyframe at the scene start)."""
    s = comp.gp2m
    origin_x, origin_z = board.origin(s)  # object local -> board coordinates
    bit = beat.is_beat(s)
    octaves = s.octaves if bit else min(8, math.ceil(board.span(s) / 12))
    b = web_project.Board(bpm=s.bpm, length=s.length, low_note=s.low_note, octaves=octaves,
                          row_height=s.row_height, seconds_width=s.seconds_width)
    project = web_project.Project(name=comp.name, board=b, scale=s.scale,
                                  root=music.NOTE_NAMES.index(s.root),
                                  # Forza 0: the notes stay where they were drawn
                                  grid=s.time_grid if s.quantize_strength > 0.0 else "OFF",
                                  room=s.room,
                                  key_changes=[(c.bar, c.scale, music.NOTE_NAMES.index(c.root))
                                               for c in s.key_changes],
                                  use_key_changes=bool(s.use_key_changes))
    gp = comp.data
    materials = list(gp.materials)
    sound_keys = {}
    tree = node_tree.tree_of(gp)
    if tree is not None:  # the Scrivania goes with the project, as the desk of the web app
        project.desk = node_tree.to_desk(tree)
    for layer in board.user_layers(gp):
        settings = props.find_layer_settings(gp, layer.name)
        out = web_project.Layer(
            name=layer.name, mode=settings.mode if settings else "QUANTIZED",
            visible=not board.is_hidden(layer),
            muted=board.is_hidden(layer) or props.layer_silent(gp, layer.name, wires=False),
            volume=props.layer_volume(gp, layer),
            reverb=float(settings.reverb_mix) if settings and settings.use_reverb else 0.0,
            harmony=getattr(settings, "harmony", "OFF") if settings else "OFF",
            filter={"type": settings.filter_type, "cutoff": settings.filter_cutoff,
                    "res": settings.filter_resonance, "mix": settings.filter_mix}
            if settings and settings.use_filter else None,
            mods=props.layer_values(settings) if settings else {},
            repeat={"note_repeat": True, "note_repeat_beats": settings.note_repeat_beats,
                    "note_repeat_fade": float(settings.note_repeat_fade)}
            if settings and settings.note_repeat else {})
        out.ident = settings.web_id if settings is not None else ""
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
        clip_volume, clip_pan = _clip_mix(gp, layer)
        louder = 1.0  # what the volume of a web track (at most 1) cannot hold
        if abs(clip_volume - 1.0) > 1e-4 or abs(clip_pan) > 1e-4:
            if project.desk is None or not _to_wires(project.desk, out.ident, clip_volume,
                                                     clip_pan):
                total = out.volume * clip_volume
                out.volume, out.pan = min(total, 1.0), clip_pan
                louder = max(total, 1.0)
        used, gains = {}, {}
        drawing = reader.drawing_at(layer, scene.frame_start)
        curves = len(drawing.strokes) if drawing is not None else 0
        if not curves:
            continue
        offsets = np.empty(curves + 1, dtype=np.int32)
        drawing.curve_offsets.foreach_get("value", offsets)
        points = int(offsets[-1])
        position = reader._attribute(drawing, "position", points, 3)
        radius = reader._attribute(drawing, "radius", points, default=0.01)
        opacity = reader._attribute(drawing, "opacity", points, default=1.0)
        mat_index = reader._attribute(drawing, "material_index", curves, default=0).astype(int)
        fill_id = reader._attribute(drawing, "fill_id", curves, default=0).astype(int)
        softness = reader._attribute(drawing, "softness", curves, default=0.0)
        has_time = drawing.attributes.get("delta_time") is not None
        times = reader._attribute(drawing, "delta_time", points) if has_time else None
        for i in range(curves):
            a, c = int(offsets[i]), int(offsets[i + 1])
            if c <= a:
                continue
            material = materials[mat_index[i]] if 0 <= mat_index[i] < len(materials) else None
            if material is None:
                continue  # (a board material on a layer of the user plays, as in the render)
            z = position[a:c, 2].astype(np.float64) + origin_z
            ident = getattr(material, "gp2m_instrument", synth.DEFAULT_INSTRUMENT)
            if bit:  # Ritmica: the lane says which drum, on the row where it sounds as it is
                ident = beat.lane_drum(s, beat.stroke_lane(s, z))
                if beat.is_empty(ident):
                    continue
                z = np.full(c - a, (beat.lane_pitch(ident) + 0.5 - s.low_note) * s.row_height)
            used[material.name] = material
            if ident == "SAMPLE" and material.gp2m_sample is not None:
                key = sound_keys.get(material.name)
                if key is None:
                    data = _sound_data(material)
                    if data is not None:
                        key = f"SMP:{len(project.sounds):x}gp2m"
                        sound_keys[material.name] = key
                        project.sounds.append(web_project.Sound(
                            ident=key, name=material.get(board.LABEL_KEY, material.name),
                            root=material.gp2m_sample_root, data=data))
                ident = key or "EPIANO"
            gains.setdefault(ident, 0.0 if reader.material_muted(material)
                             else reader.material_gain(material))  # hidden: not heard
            out.strokes.append(web_project.Stroke(
                x=position[a:c, 0].astype(np.float64) + origin_x,
                z=z,
                radius=radius[a:c].astype(np.float64),
                opacity=float(np.mean(opacity[a:c])),
                times=None if times is None else times[a:c].astype(np.float64),
                instrument=ident, filled=not bit and bool(fill_id[i]) and c - a >= 3,
                softness=float(softness[i])))
        out.gains = {ident: gain * louder for ident, gain in gains.items()}
        if out.reverb <= 0.0:
            out.reverb = _instrument_reverb(used.values())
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
        try:
            doodle_file.write(self.filepath, web_project.dump(project))
        except OSError as error:
            self.report({"ERROR"}, f"Salvataggio non riuscito: {error}")
            return {"CANCELLED"}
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
