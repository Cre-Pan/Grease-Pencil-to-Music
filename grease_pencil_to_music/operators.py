# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators: create a composition, regenerate, export, small UI helpers."""

import math
import os
import tempfile

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from mathutils import Euler, Vector

from . import beat, board, engine, music, props, synth


def active_composition(context):
    obj = context.active_object
    if obj is None:
        return None
    if obj.type == "GREASEPENCIL" and obj.gp2m.is_composition:
        return obj
    parent = obj.parent  # the grid (or a legacy child) of a composition
    if parent is not None and parent.type == "GREASEPENCIL" and parent.gp2m.is_composition:
        return parent
    return None


def _next_name(base="Composizione Musicale"):
    index = 1
    while bpy.data.objects.get(f"{base} {index}") is not None:
        index += 1
    return f"{base} {index}"


def frame_view(context, comp):
    """Front orthographic view centred on the board, in every 3D viewport."""
    screen = context.screen
    if screen is None:
        return
    s = comp.gp2m
    _rows, width, top = board.dimensions(s)
    kw = board.key_width(s)
    center = board.board_matrix(comp) @ Vector(((width - kw) / 2.0, 0.0, top / 2.0))
    for area in screen.areas:
        if area.type != "VIEW_3D":
            continue
        space = area.spaces.active
        region_3d = getattr(space, "region_3d", None)
        if region_3d is None:
            continue
        region_3d.view_perspective = "ORTHO"
        region_3d.view_rotation = Euler((math.pi / 2.0, 0.0, 0.0)).to_quaternion()
        region_3d.view_location = center
        region_3d.view_distance = max(width + kw, top) * 0.85
        shading = space.shading
        shading.type = "SOLID"
        shading.color_type = "TEXTURE"  # flat material colors: the board reads well
        area.tag_redraw()


class GP2M_OT_add_composition(bpy.types.Operator):
    """Crea una tavola musicale con pianoforte e un oggetto Grease Pencil su cui disegnare"""

    bl_idname = "gp2m.add_composition"
    bl_label = "Composizione Musicale"
    bl_options = {"REGISTER", "UNDO"}

    kind: EnumProperty(name="Tipo", items=beat.KIND_ITEMS, default=beat.NOTES,
                       description="Note: la tavola con la tastiera. Ritmica: una percussione "
                       "per corsia")
    voice: BoolProperty(name="Voce", default=False,
                        description="La tavola delle note con lo strumento Voce: canta il "
                        "testo del livello")

    @classmethod
    def description(cls, _context, properties):
        if properties.voice:
            return ("Crea una tavola per la voce: ogni tratto è una nota cantata, il testo "
                    "del livello dà una sillaba per nota (voce a modello fisico, Chimera)")
        if properties.kind == beat.BEAT:
            return ("Crea una tavola del ritmo: otto corsie vuote. Ogni percussione che "
                    "aggiungi prende una corsia; un tratto in una corsia suona la sua "
                    "percussione, a qualunque altezza")
        return cls.__doc__

    def execute(self, context):
        if context.mode != "OBJECT" and context.active_object is not None:
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except RuntimeError:
                pass
        scene = context.scene
        bit = self.kind == beat.BEAT and not self.voice
        name = _next_name("Composizione Ritmica" if bit else
                          "Composizione Voce" if self.voice else "Composizione Musicale")
        gp = bpy.data.grease_pencils.new(name)
        obj = bpy.data.objects.new(name, gp)
        collection = getattr(context, "collection", None) or scene.collection
        collection.objects.link(obj)
        obj.show_in_front = True
        obj.gp2m.is_composition = True

        from . import prefs
        p = prefs.get_prefs()
        s = obj.gp2m
        for attr in ("bpm", "length", "low_note", "octaves", "row_height", "seconds_width",
                     "scale", "time_grid", "key_labels", "sample_rate"):
            setattr(s, attr, getattr(p, "new_" + attr))
        s.origin_version = board.ORIGIN_VERSION  # the origin on the dot of C4
        if not bit:
            board._fit_anchor(s)
        if bit:
            s.kind = beat.BEAT
            s.lanes = beat.DEFAULT_LANES
            props.ensure_lanes(s)
        first_frame = min(1, scene.frame_start)
        for i in range(1, p.new_layers + 1):
            layer = gp.layers.new(f"Livello {i}")
            layer.use_lights = False  # instrument colors stay readable
            layer.frames.new(first_frame)
        gp.layers.active = gp.layers[0]
        # The starting instruments live in the first layer.
        # Bit: one pen; the lane, not the pen, chooses the percussion.
        idents = ("DRUM",) if bit else ("VOICE",) if self.voice else prefs.new_instrument_idents()
        for material in board.instrument_materials(idents):
            material.gp2m_layer = gp.layers[0].name
            gp.materials.append(material)
        props.ensure_layer_settings(gp)
        s.follow_scene = p.new_follow_scene  # In/Out of the scene (or the scene takes its length)
        # A new level of the timeline: above the other compositions and any clip.
        s.channel = engine.new_composition_channel(
            scene, len(board.user_layers(gp)) if s.layer_channels else 1)
        from . import table
        table.place_new(obj, scene)  # on the table, above the other compositions

        board.rebuild(obj, scene)
        for other in context.selected_objects:
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        obj.active_material_index = 0

        scene.sync_mode = "AUDIO_SYNC"
        tool_settings = scene.tool_settings
        tool_settings.gpencil_stroke_placement_view3d = "ORIGIN"
        tool_settings.gpencil_sculpt.lock_axis = "AXIS_Y"  # draw on the X-Z wall
        engine.regenerate_safe(obj, scene, force=True)
        frame_view(context, obj)
        if p.enter_draw_mode:  # by default you stay in Object Mode
            try:
                bpy.ops.object.mode_set(mode="PAINT_GREASE_PENCIL")
            except RuntimeError:
                pass  # e.g. no 3D viewport (background mode)
        return {"FINISHED"}


def _key_changes_edited(obj):
    from . import handlers
    board.request_rebuild(obj)
    handlers.mark_dirty(obj)


def _composition_arg(context, name):
    obj = bpy.data.objects.get(name) if name else active_composition(context)
    return obj if obj is not None and obj.gp2m.is_composition else None


def _poll_notes_board(context):
    """Key changes belong to the boards with a keyboard (not to Ritmica)."""
    comp = active_composition(context)
    return comp is not None and not beat.is_beat(comp.gp2m)


class GP2M_OT_key_change_add(bpy.types.Operator):
    """Aggiungi un cambio di tonalità una battuta dopo l'ultimo: da lì il disegno cade
    su un'altra scala o su un accordo"""

    bl_idname = "gp2m.key_change_add"
    bl_label = "Aggiungi cambio di tonalità"
    bl_options = {"REGISTER", "UNDO"}

    name: StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return _poll_notes_board(context)

    def execute(self, context):
        obj = _composition_arg(context, self.name)
        if obj is None or beat.is_beat(obj.gp2m):
            return {"CANCELLED"}
        s = obj.gp2m
        changes = s.key_changes
        last = max(changes, key=lambda c: c.bar, default=None)
        item = changes.add()
        if last is None:
            item.bar, item.scale, item.root = 1.0, s.scale, s.root
            if item.scale == "CHROMATIC":
                item.scale = "MAJOR"
        else:
            item.bar, item.scale, item.root = last.bar + 1.0, last.scale, last.root
        s.key_change_index = len(changes) - 1
        s.use_key_changes = True
        _key_changes_edited(obj)
        return {"FINISHED"}


class GP2M_OT_key_change_remove(bpy.types.Operator):
    """Togli il cambio di tonalità selezionato"""

    bl_idname = "gp2m.key_change_remove"
    bl_label = "Togli cambio di tonalità"
    bl_options = {"REGISTER", "UNDO"}

    name: StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return _poll_notes_board(context)

    def execute(self, context):
        obj = _composition_arg(context, self.name)
        if obj is None or not obj.gp2m.key_changes:
            return {"CANCELLED"}
        s = obj.gp2m
        index = min(max(s.key_change_index, 0), len(s.key_changes) - 1)
        s.key_changes.remove(index)
        s.key_change_index = max(0, min(index, len(s.key_changes) - 1))
        _key_changes_edited(obj)
        return {"FINISHED"}


PROGRESSION_ITEMS = [(ident, label, desc) for ident, label, desc, _c in music.PROGRESSIONS]
CHORD_LENGTH_ITEMS = (("2", "Mezza battuta", "Un accordo ogni 2 battiti"),
                      ("4", "Una battuta", "Un accordo ogni battuta (4 battiti)"),
                      ("8", "Due battute", "Un accordo ogni 2 battute"))


class GP2M_OT_key_progression(bpy.types.Operator):
    """Sostituisci i cambi di tonalità con un giro di accordi sulla tonica della
    composizione: le note disegnate cadono sugli accordi del giro"""

    bl_idname = "gp2m.key_progression"
    bl_label = "Giro di accordi"
    bl_options = {"REGISTER", "UNDO"}
    bl_property = "progression"

    progression: EnumProperty(name="Giro", items=PROGRESSION_ITEMS, default="POP",
                              description="Il giro di accordi, sulla tonica della "
                              "composizione")
    every: EnumProperty(name="Un accordo ogni", items=CHORD_LENGTH_ITEMS, default="4",
                        description="Quanto dura ogni accordo del giro")
    name: StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return _poll_notes_board(context)

    def execute(self, context):
        obj = _composition_arg(context, self.name)
        if obj is None or beat.is_beat(obj.gp2m):
            return {"CANCELLED"}
        s = obj.gp2m
        beats = float(self.every)
        changes = music.progression_changes(
            self.progression, music.NOTE_NAMES.index(s.root), s.scale, beats, 60.0 / s.bpm,
            s.length)
        s.key_changes.clear()
        for k, (_start, scale, root) in enumerate(changes):
            item = s.key_changes.add()
            item.bar = 1.0 + k * beats / music.BEATS_PER_BAR
            item.scale, item.root = scale, music.NOTE_NAMES[root]
        s.key_change_index = 0
        s.use_key_changes = True
        _key_changes_edited(obj)
        total = len(music.PROGRESSION_CHORDS.get(self.progression, ()))
        if len(changes) < total:
            self.report({"INFO"}, f"Nel loop ci stanno {len(changes)} accordi su {total}: "
                        "allunga la Durata per sentirli tutti")
        return {"FINISHED"}


class GP2M_OT_board_octaves(bpy.types.Operator):
    """Mostra o nascondi un'ottava in cima o in fondo alla tavola, senza spostare il
    disegno: i tratti restano dove sono e suonano le stesse note"""

    bl_idname = "gp2m.board_octaves"
    bl_label = "Ottave della tavola"
    bl_options = {"REGISTER", "UNDO"}

    edge: EnumProperty(items=(("TOP", "In cima", ""), ("BOTTOM", "In fondo", "")))
    delta: IntProperty(default=1, min=-6, max=6)
    name: StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, _context, properties):
        where = "in cima" if properties.edge == "TOP" else "in fondo"
        verb = "Mostra" if properties.delta > 0 else "Nascondi"
        comp = active_composition(_context)
        if comp is not None and beat.is_beat(comp.gp2m):
            verb = "Aggiungi" if properties.delta > 0 else "Togli"
            return f"{verb} una corsia {where} alla tavola (il disegno non si sposta)"
        return f"{verb} un'ottava {where} alla tavola (il disegno non si sposta)"

    def execute(self, context):
        obj = bpy.data.objects.get(self.name) if self.name else context.active_object
        if obj is None or not obj.gp2m.is_composition:
            return {"CANCELLED"}
        if not board.shift_octaves(obj, self.edge, self.delta):
            return {"CANCELLED"}
        return {"FINISHED"}


class GP2M_OT_regenerate(bpy.types.Operator):
    """Rigenera subito il suono della composizione"""

    bl_idname = "gp2m.regenerate"
    bl_label = "Genera suono"

    @classmethod
    def poll(cls, context):
        return active_composition(context) is not None

    def execute(self, context):
        comp = active_composition(context)
        result = engine.regenerate_safe(comp, context.scene, force=True)
        if result is None:
            self.report({"ERROR"}, engine.state(comp).get("error") or "Errore")
            return {"CANCELLED"}
        self.report({"INFO"}, f"{len(result.notes)} note generate")
        return {"FINISHED"}


class GP2M_OT_rebuild_board(bpy.types.Operator):
    """Ricrea tavola, pianoforte, etichette e testina"""

    bl_idname = "gp2m.rebuild_board"
    bl_label = "Ricostruisci tavola"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return active_composition(context) is not None

    def execute(self, context):
        comp = active_composition(context)
        board.rebuild(comp, context.scene)
        frame_view(context, comp)
        return {"FINISHED"}


EXPORT_FORMATS = (
    ("WAV", "WAV", "Audio non compresso"),
    ("MP3", "MP3", "Audio compresso"),
    ("MIDI", "MIDI", "Note per DAW e notazione (una traccia per livello e strumento)"),
)
EXTENSIONS = {"WAV": ".wav", "MP3": ".mp3", "MIDI": ".mid"}


class GP2M_OT_export(bpy.types.Operator):
    """Esporta la composizione (livelli e materiali nascosti sono esclusi)"""

    bl_idname = "gp2m.export"
    bl_label = "Esporta"

    format: EnumProperty(name="Formato", items=EXPORT_FORMATS, default="WAV",
                         description="Il tipo di file da esportare")
    stems: BoolProperty(name="Tracce separate", default=False,
                        description="Un file per livello (stem) in una cartella, da mettere "
                        "nella DAW: suonati insieme sono la composizione intera")
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.wav;*.mp3;*.mid", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return active_composition(context) is not None

    @classmethod
    def description(cls, _context, properties):
        if properties.stems:
            kind = "MIDI" if properties.format == "MIDI" else properties.format
            return (f"Un file {kind} per livello, in una cartella: le tracce separate (stem) da "
                    "mettere nella DAW, tutte lunghe quanto il brano")
        return None

    def _with_extension(self, path):
        root, current = os.path.splitext(path)
        if self.stems:  # a folder: no extension
            return root if current.lower() in EXTENSIONS.values() else path
        ext = EXTENSIONS[self.format]
        return path if current.lower() == ext else root + ext

    def check(self, _context):
        fixed = self._with_extension(self.filepath)
        if fixed != self.filepath:
            self.filepath = fixed
            return True
        return False

    def invoke(self, context, _event):
        comp = active_composition(context)
        folder = os.path.dirname(bpy.data.filepath) if bpy.data.filepath else os.path.expanduser("~")
        name = engine._safe(comp.name)
        self.filepath = os.path.join(folder, f"{name} stem" if self.stems
                                     else name + EXTENSIONS[self.format])
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        comp = active_composition(context)
        path = self._with_extension(bpy.path.abspath(self.filepath))
        try:
            if self.stems:
                paths = engine.export_stems(comp, context.scene, path, self.format)
            else:
                result = engine.export(comp, context.scene, path, self.format)
        except Exception as error:
            self.report({"ERROR"}, f"Esportazione non riuscita: {error}")
            return {"CANCELLED"}
        if self.stems:
            if not paths:
                self.report({"WARNING"}, "Nessun livello da esportare (tutti nascosti o vuoti)")
                return {"CANCELLED"}
            self.report({"INFO"}, f"Esportate {len(paths)} tracce in {os.path.basename(path)}")
        else:
            self.report({"INFO"}, f"Esportato {os.path.basename(path)} ({len(result.notes)} note)")
        return {"FINISHED"}


def _target_strip(context):
    """The active clip of the Sequencer, when it is not one of the composition's."""
    from . import engine
    scene = context.scene
    editor = scene.sequence_editor if scene is not None else None
    strip = editor.active_strip if editor is not None else None
    if strip is None or strip.get(engine.OWNER_KEY) is not None:
        return None
    return strip


LOW_LATENCY_BUFFER = "SAMPLES_512"  # about 11 ms at 48 kHz


def audio_latency(context):
    """Seconds of sound Blender mixes ahead (Preferences > System > Sound > Mixing
    Buffer): the sound is heard that much after the picture."""
    system = context.preferences.system
    try:
        samples = int(system.audio_mixing_buffer.split("_")[1])
        rate = int(system.audio_sample_rate.split("_")[1])
    except (AttributeError, IndexError, ValueError):
        return 0.0
    return samples / max(rate, 1)


class GP2M_OT_low_latency(bpy.types.Operator):
    """Il suono arriva prima dopo l'immagine: Blender mescola l'audio a blocchi più
    piccoli (Preferenze > Sistema > Suono > Mixing Buffer: 512) e la riproduzione segue
    l'audio (Sync: Sync to Audio). Se l'audio gracchia, rimetti un buffer più grande"""

    bl_idname = "gp2m.low_latency"
    bl_label = "Riduci il ritardo dell'audio"
    bl_options = {"REGISTER"}

    def execute(self, context):
        system = context.preferences.system
        before = audio_latency(context)
        try:
            buffers = system.bl_rna.properties["audio_mixing_buffer"].enum_items.keys()
            if LOW_LATENCY_BUFFER in buffers and before > 512 / 44100 + 1e-6:
                system.audio_mixing_buffer = LOW_LATENCY_BUFFER
        except (KeyError, TypeError, AttributeError):
            pass
        context.scene.sync_mode = "AUDIO_SYNC"
        context.preferences.is_dirty = True
        self.report({"INFO"}, f"Ritardo dell'audio: {before * 1000:.0f} ms -> "
                    f"{audio_latency(context) * 1000:.0f} ms")
        return {"FINISHED"}


class GP2M_OT_fit_to_strip(bpy.types.Operator):
    """La composizione prende In e Out della clip attiva del Sequencer (un video, un
    suono...): parte con lei e dura quanto lei"""

    bl_idname = "gp2m.fit_to_strip"
    bl_label = "Allinea alla clip attiva"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return active_composition(context) is not None and _target_strip(context) is not None

    def execute(self, context):
        comp = active_composition(context)
        strip = _target_strip(context)
        start, end = int(strip.left_handle), int(strip.right_handle) - 1
        s = comp.gp2m
        if start < context.scene.frame_start:
            self.report({"WARNING"}, "La clip inizia prima della scena: la composizione "
                        "parte dall'inizio della scena")
        s.frame_in = start
        engine.arrange(context.scene)
        if not s.use_sections:
            s.frame_out = end
        return {"FINISHED"}


def _composition_poll(context):
    return active_composition(context) is not None


def _move_material_slot(comp, src, dst):
    """Move a material slot keeping every stroke on its material."""
    gp = comp.data
    if src == dst:
        return
    materials = list(gp.materials)
    order = list(range(len(materials)))
    order.insert(dst, order.pop(src))
    remap = {old: new for new, old in enumerate(order)}
    for layer in gp.layers:
        for frame in layer.frames:
            for stroke in frame.drawing.strokes:
                stroke.material_index = remap.get(stroke.material_index, stroke.material_index)
    for index, old in enumerate(order):
        gp.materials[index] = materials[old]


def append_instrument(comp, material):
    """Add a material slot before the board materials; returns its index."""
    gp = comp.data
    gp.materials.append(material)
    index = len(gp.materials) - 1
    first_board = next((i for i, m in enumerate(gp.materials) if board.is_board_material(m)),
                       None)
    if first_board is not None and first_board < index:
        _move_material_slot(comp, index, first_board)
        index = first_board
    return index


class object_mode:
    """``with object_mode(comp):`` the composition is in Object Mode inside the block, and
    back in its mode after it. Taking an instrument (a material) or a layer away from the
    drawing while it is in Edit, Draw, Sculpt... Mode leaves that mode's caches pointing at
    what is gone: Blender 5.3 crashed a moment later, while drawing."""

    def __init__(self, comp):
        self.comp = comp
        self.mode = getattr(comp, "mode", "OBJECT")

    def _set(self, mode):
        with bpy.context.temp_override(object=self.comp, active_object=self.comp,
                                       selected_objects=[self.comp],
                                       selected_editable_objects=[self.comp]):
            bpy.ops.object.mode_set(mode=mode)

    def __enter__(self):
        if self.mode != "OBJECT":
            try:
                self._set("OBJECT")
            except (RuntimeError, TypeError):
                self.mode = "OBJECT"  # nothing to restore
        return self

    def __exit__(self, *_exc):
        if self.mode != "OBJECT" and self.comp.mode == "OBJECT":
            try:
                self._set(self.mode)
            except (RuntimeError, TypeError) as error:
                print(f"[Doodle Music] mode not restored: {error!r}")
        return False


def remove_material_slot(comp, index):
    """Remove a slot; its strokes go to the first instrument of the composition.
    Call it in Object Mode (see :class:`object_mode`)."""
    gp = comp.data
    for layer in gp.layers:
        for frame in layer.frames:
            for stroke in frame.drawing.strokes:
                if stroke.material_index == index:
                    stroke.material_index = 0
    # Blender shifts the strokes of the following slots down by itself: shifting them
    # here too moved them onto the wrong instrument (two slots down).
    gp.materials.pop(index=index)


def use_instrument(comp, layer_name, index=None):
    """Draw on ``layer_name`` with the instrument at slot ``index`` (or its first one)."""
    gp = comp.data
    layer = gp.layers.get(layer_name)
    if layer is not None and not board.is_board_layer(layer):
        gp.layers.active = layer
    if index is None:
        own = board.layer_instruments(comp, layer_name)
        index = own[0][0] if own else None
    if index is not None and 0 <= index < len(comp.material_slots):
        comp.active_material_index = index
        from . import reader
        if reader.paints_instruments():  # the brush takes the instrument's color
            paint = bpy.context.scene.tool_settings.gpencil_paint
            if paint is not None and paint.color_mode == "VERTEXCOLOR":
                _brush_color(paint, reader.material_color(comp.material_slots[index].material))


PAINT_PALETTE = "Doodle Music · Strumenti"


def _brush_color(paint, rgb):
    brush = paint.brush
    if brush is None:
        return
    try:
        brush.color = rgb
        settings = brush.gpencil_settings
        if settings is not None:
            settings.vertex_color_factor = 1.0
            if settings.vertex_mode == "FILL":
                settings.vertex_mode = "BOTH"
    except (AttributeError, TypeError):  # brush assets can be read-only
        pass


def paint_instruments(context, comp, layer_name):
    """Set up "Colore -> strumento": the vertex color picks the instrument, the brush
    paints with vertex colors and a palette holds the layer's instrument colors."""
    from . import prefs, reader
    p = prefs.get_prefs()
    if getattr(p, "map_vertex_color", "INSTRUMENT") != "INSTRUMENT" and hasattr(p, "bl_rna"):
        p.map_vertex_color = "INSTRUMENT"
    colors = [rgb for rgb, _slot in reader.paint_palette(comp, layer_name)]
    palette = bpy.data.palettes.get(PAINT_PALETTE) or bpy.data.palettes.new(PAINT_PALETTE)
    palette.colors.clear()
    for rgb in colors:
        palette.colors.new().color = rgb
    paint = context.scene.tool_settings.gpencil_paint
    if paint is None:
        return palette
    paint.palette = palette
    paint.color_mode = "VERTEXCOLOR"
    index = comp.active_material_index
    slots = [slot for _rgb, slot in reader.paint_palette(comp, layer_name)]
    if colors:
        rgb = colors[slots.index(index)] if index in slots else colors[0]
        _brush_color(paint, rgb)
    return palette


class GP2M_OT_paint_instruments(bpy.types.Operator):
    """Il colore del tratto sceglie lo strumento: in Draw Mode dipingi col vertex color e
    scegli il colore dalla palette con i colori degli strumenti del livello"""

    bl_idname = "gp2m.paint_instruments"
    bl_label = "Colore → strumento"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _composition_poll(context)

    def execute(self, context):
        comp = active_composition(context)
        layer = comp.data.layers.active
        if layer is None or board.is_board_layer(layer):
            self.report({"WARNING"}, "Scegli un livello")
            return {"CANCELLED"}
        palette = paint_instruments(context, comp, layer.name)
        if not len(palette.colors):
            self.report({"WARNING"}, "Il livello non ha strumenti")
            return {"CANCELLED"}
        self.report({"INFO"}, f"{len(palette.colors)} colori in palette: ogni colore suona "
                    "il suo strumento")
        return {"FINISHED"}


def _preview(ident):
    """Hear the instrument under the mouse in the instrument menus."""
    try:
        from . import keyboard, prefs
        if prefs.get_preview():
            keyboard.preview(ident)
    except Exception as error:  # noqa: BLE001 - a tooltip must never fail
        print(f"[Doodle Music] anteprima non suonata: {error!r}")


class GP2M_OT_add_instrument(bpy.types.Operator):
    """Aggiungi uno strumento al livello"""

    bl_idname = "gp2m.add_instrument"
    bl_label = "Aggiungi strumento"
    bl_options = {"REGISTER", "UNDO"}

    instrument: EnumProperty(name="Strumento", items=props.INSTRUMENT_ITEMS,
                             description="Lo strumento")
    layer: StringProperty(name="Livello", description="Vuoto = livello attivo")

    @classmethod
    def description(cls, _context, properties):
        _preview(properties.instrument)
        inst = synth.INSTRUMENT_BY_ID.get(properties.instrument)
        return (inst.description if inst is not None and inst.description else None) \
            or cls.__doc__

    @classmethod
    def poll(cls, context):
        return _composition_poll(context)

    def execute(self, context):
        comp = active_composition(context)
        if beat.is_beat(comp.gp2m):
            return self._to_lane(comp)
        gp = comp.data
        layer_name = self.layer
        if not layer_name or gp.layers.get(layer_name) is None:
            active = gp.layers.active
            layers = board.user_layers(gp)
            layer_name = (active.name if active is not None and not board.is_board_layer(active)
                          else (layers[-1].name if layers else ""))
        material = board.instrument_material(synth.get_instrument(self.instrument))
        material.gp2m_layer = layer_name
        index = append_instrument(comp, material)
        use_instrument(comp, layer_name, index)
        return {"FINISHED"}


    def _to_lane(self, comp):
        """Rhythm board: the percussion goes in the first empty lane from the top (a new
        lane on top when every lane has one); the board writes its name on the lane."""
        s = comp.gp2m
        inst = synth.INSTRUMENT_BY_ID.get(self.instrument)
        if inst is None or not beat.can_play(inst.ident):
            self.report({"WARNING"}, "Nella tavola del ritmo vanno solo le percussioni")
            return {"CANCELLED"}
        props.ensure_lanes(s)
        lane = beat.first_empty_lane(s)
        if lane is None:
            if beat.lane_count(s) >= beat.MAX_LANES or \
                    not board.shift_keys(comp, "TOP", 1):
                self.report({"WARNING"}, f"Le {beat.MAX_LANES} corsie sono tutte occupate")
                return {"CANCELLED"}
            lane = beat.lane_count(s) - 1
        s.lane_drums[lane].drum = inst.ident
        return {"FINISHED"}


class GP2M_OT_lane_drum(bpy.types.Operator):
    """Svuota la corsia: i suoi tratti restano, ma non suonano finché non le dai una
    percussione"""

    bl_idname = "gp2m.lane_drum"
    bl_label = "Svuota corsia"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    lane: IntProperty(default=0, min=0)

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        return comp is not None and beat.is_beat(comp.gp2m)

    def execute(self, context):
        s = active_composition(context).gp2m
        props.ensure_lanes(s)
        if not 0 <= self.lane < len(s.lane_drums):
            return {"CANCELLED"}
        s.lane_drums[self.lane].drum = beat.EMPTY
        return {"FINISHED"}


class GP2M_OT_beat_kit(bpy.types.Operator):
    """Cambia batteria: il ritmo resta, ogni corsia passa allo strumento corrispondente"""

    bl_idname = "gp2m.beat_kit"
    bl_label = "Cambia batteria"
    bl_options = {"REGISTER", "UNDO"}

    kit: EnumProperty(name="Batteria", items=[(k, name, "") for k, (name, _p) in
                                              beat.KITS.items()])

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        return comp is not None and beat.is_beat(comp.gp2m)

    def execute(self, context):
        s = active_composition(context).gp2m
        props.ensure_lanes(s)
        props.set_lanes(s, beat.kit_lanes(beat.lane_drums(s), self.kit))
        return {"FINISHED"}


class GP2M_OT_beat_groove(bpy.types.Operator):
    """Disegna un ritmo già pronto, con la sua batteria, su un livello suo: i tuoi tratti
    restano. Un altro ritmo prende il posto del precedente"""

    bl_idname = "gp2m.beat_groove"
    bl_label = "Ritmo pronto"
    bl_options = {"REGISTER", "UNDO"}

    groove: EnumProperty(name="Ritmo", items=[(k, g["name"], "") for k, g in
                                              beat.GROOVES.items()])

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        return comp is not None and beat.is_beat(comp.gp2m)

    def _lanes(self, comp, drums):
        """ident -> lane: the lanes that have it, then the free ones, then new ones on top."""
        s = comp.gp2m
        props.ensure_lanes(s)
        have = beat.lane_drums(s)
        free = [i for i, d in enumerate(have) if beat.is_empty(d)]
        missing = [d for d in drums if d not in have]
        extra = len(missing) - len(free)
        if extra > 0:
            if beat.lane_count(s) + extra > beat.MAX_LANES:
                return None
            first = beat.lane_count(s)
            board.shift_keys(comp, "TOP", extra)
            props.ensure_lanes(s)
            free += range(first, first + extra)
        have = beat.lane_drums(s)
        for ident, lane in zip(missing, free):
            have[lane] = ident
        props.set_lanes(s, have)
        return {d: i for i, d in reversed(list(enumerate(have)))}

    def execute(self, context):
        from . import web_io, web_project
        comp = active_composition(context)
        s, gp = comp.gp2m, comp.data
        props.ensure_lanes(s)
        old = [layer for layer in board.user_layers(gp)
               if getattr(props.find_layer_settings(gp, layer.name), "groove", "")]
        alone = not any(len(f.drawing.strokes) for layer in board.user_layers(gp)
                        if layer not in old for f in layer.frames)
        if alone:  # only a ready rhythm on the board: its lanes make room for the new one
            props.set_lanes(s, [beat.EMPTY if d in beat.PART_OF else d
                                for d in beat.lane_drums(s)])
        lanes = self._lanes(comp, beat.groove_drums(self.groove))
        if lanes is None:
            self.report({"WARNING"}, f"Servono corsie libere: il massimo è {beat.MAX_LANES}")
            return {"CANCELLED"}
        for layer in old:
            gp.layers.remove(layer)
        name = beat.GROOVES[self.groove]["name"]
        layer = gp.layers.new(web_io._unique_layer(gp, name))
        layer.use_lights = False
        spb, h = 60.0 / s.bpm, beat.lane_height(s)
        strokes = []
        for pos, ident, accent in beat.groove_hits(self.groove, s.length / spb):
            x0 = pos * spb * s.seconds_width
            x = np.array([x0, x0 + 0.05 * spb * s.seconds_width])
            strokes.append(web_project.Stroke(
                x=x, z=np.full(2, (lanes[ident] + 0.5) * h),
                radius=np.full(2, (0.8 if accent else 0.665) * s.row_height / 2),
                opacity=1.0 if accent else 0.5))
        frame = min(1, context.scene.frame_start)
        slot = max(comp.active_material_index, 0)
        web_io._add_strokes(layer.frames.new(frame).drawing, strokes, [slot] * len(strokes),
                            board.local_offset(s))
        gp.layers.active = layer
        board.ensure_order(gp)
        props.ensure_layer_settings(gp)
        settings = props.find_layer_settings(gp, layer.name)
        if settings is not None:
            settings.groove = self.groove
            settings.mode = "OPTICAL"  # the swing stays where it is
        props._board_changed(s, context)
        return {"FINISHED"}


class GP2M_OT_preview_lane(bpy.types.Operator):
    """Ascolta la percussione della corsia (senza disegnare)"""

    bl_idname = "gp2m.preview_lane"
    bl_label = "Ascolta corsia"
    bl_options = {"INTERNAL"}

    lane: IntProperty(default=0, min=0)

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        return comp is not None and beat.is_beat(comp.gp2m)

    def execute(self, context):
        s = active_composition(context).gp2m
        ident = beat.lane_drum(s, self.lane)
        if beat.is_empty(ident):
            return {"CANCELLED"}
        from . import keyboard
        keyboard.preview(ident, int(s.sample_rate), again=True)
        return {"FINISHED"}


class GP2M_OT_set_instrument(bpy.types.Operator):
    """Cambia lo strumento: i tratti restano dove sono e suonano con quello nuovo"""

    bl_idname = "gp2m.set_instrument"
    bl_label = "Cambia strumento"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    instrument: EnumProperty(name="Strumento", items=props.INSTRUMENT_ITEMS,
                             description="Lo strumento")
    index: IntProperty(default=-1, description="Slot dello strumento (-1 = strumento attivo)")

    @classmethod
    def description(cls, _context, properties):
        _preview(properties.instrument)
        inst = synth.INSTRUMENT_BY_ID.get(properties.instrument)
        return (inst.description if inst is not None and inst.description else None) \
            or cls.__doc__

    @classmethod
    def poll(cls, context):
        return _composition_poll(context)

    def execute(self, context):
        comp = active_composition(context)
        index = comp.active_material_index if self.index < 0 else self.index
        if not 0 <= index < len(comp.material_slots):
            return {"CANCELLED"}
        material = comp.material_slots[index].material
        if material is None or board.is_board_material(material) or material.grease_pencil is None:
            return {"CANCELLED"}
        board.change_instrument(material, synth.get_instrument(self.instrument))
        return {"FINISHED"}


class GP2M_OT_use_instrument(bpy.types.Operator):
    """Disegna su questo livello con questo strumento"""

    bl_idname = "gp2m.use_instrument"
    bl_label = "Usa strumento"
    bl_options = {"INTERNAL", "UNDO"}

    layer: StringProperty()
    index: IntProperty(default=-1)

    @classmethod
    def poll(cls, context):
        return _composition_poll(context)

    def execute(self, context):
        use_instrument(active_composition(context), self.layer,
                       None if self.index < 0 else self.index)
        return {"FINISHED"}


class GP2M_OT_load_sample(bpy.types.Operator):
    """Carica un file audio come campione dello strumento attivo"""

    bl_idname = "gp2m.load_sample"
    bl_label = "Carica suono…"
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.wav;*.mp3;*.ogg;*.flac;*.aif;*.aiff",
                                options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        material = getattr(context, "material", None) or _active_material(context)
        return material is not None and not board.is_board_material(material)

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        material = getattr(context, "material", None) or _active_material(context)
        try:
            sound = bpy.data.sounds.load(self.filepath, check_existing=True)
        except RuntimeError as error:
            self.report({"ERROR"}, f"Suono non caricato: {error}")
            return {"CANCELLED"}
        material.gp2m_instrument = "SAMPLE"
        material.gp2m_sample = sound
        return {"FINISHED"}


class GP2M_OT_speak(bpy.types.Operator):
    """Scrivi una frase: la voce del computer la dice e diventa il suono dello strumento
    attivo (un Campione, intonato sulle righe)"""

    bl_idname = "gp2m.speak"
    bl_label = "Voce dal testo…"
    bl_options = {"REGISTER", "UNDO"}

    text: StringProperty(name="Testo", default="Ciao, sono una voce disegnata",
                         description="Cosa dice la voce")
    language: EnumProperty(name="Lingua", default="it", items=(
        ("it", "Italiano", ""), ("en", "Inglese", ""), ("fr", "Francese", ""),
        ("de", "Tedesco", ""), ("es", "Spagnolo", "")),
        description="Si usa una voce di questa lingua, se il computer ne ha una")
    speed: FloatProperty(name="Velocità", default=1.0, min=0.5, max=2.0, subtype="FACTOR",
                         description="Velocità della voce: sotto 1 più lenta, sopra più "
                         "veloce")

    @classmethod
    def poll(cls, context):
        from . import tts
        if tts.engine() is None:
            cls.poll_message_set("Nessuna sintesi vocale sul computer "
                                 "(su Linux installa espeak-ng)")
            return False
        material = getattr(context, "material", None) or _active_material(context)
        return material is not None and not board.is_board_material(material)

    def invoke(self, context, _event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def execute(self, context):
        from . import tts
        material = getattr(context, "material", None) or _active_material(context)
        folder = (os.path.join(os.path.dirname(bpy.data.filepath), "voci") if bpy.data.filepath
                  else os.path.join(bpy.app.tempdir or tempfile.gettempdir(), "gp2m_voci"))
        try:
            path = tts.speak(self.text, folder, stem=self.text[:24], language=self.language,
                             speed=self.speed)
            sound = bpy.data.sounds.load(path, check_existing=False)
        except (tts.SpeechError, RuntimeError) as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        sound.name = "Voce: " + self.text[:40]
        try:
            sound.pack()  # the .blend carries the voice (also when it was not saved yet)
        except RuntimeError:
            pass
        material.gp2m_instrument = "SAMPLE"
        material.gp2m_sample = sound
        material.gp2m_sample_loop = False
        return {"FINISHED"}


def _active_material(context):
    comp = active_composition(context)
    if comp is None or not comp.material_slots:
        return None
    return comp.material_slots[comp.active_material_index].material


def _instrument_count(comp):
    return sum(not board.is_board_material(slot.material) for slot in comp.material_slots)


class GP2M_OT_remove_instrument(bpy.types.Operator):
    """Togli lo strumento (i suoi tratti passano al primo strumento della composizione)"""

    bl_idname = "gp2m.remove_instrument"
    bl_label = "Togli strumento"
    bl_options = {"REGISTER", "UNDO"}

    index: IntProperty(default=-1, description="Slot da togliere (-1 = strumento attivo)")

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        if comp is None or not comp.material_slots:
            return False
        material = comp.material_slots[comp.active_material_index].material
        return not board.is_board_material(material) and _instrument_count(comp) > 1

    def execute(self, context):
        comp = active_composition(context)
        index = comp.active_material_index if self.index < 0 else self.index
        if not 0 <= index < len(comp.material_slots) or board.is_board_material(
                comp.material_slots[index].material) or _instrument_count(comp) < 2:
            return {"CANCELLED"}  # the last one stays: its strokes would go to the board
        with object_mode(comp):
            remove_material_slot(comp, index)
        comp.active_material_index = max(0, min(index, len(comp.material_slots) - 1) - 1)
        return {"FINISHED"}


class GP2M_OT_add_layer(bpy.types.Operator):
    """Aggiungi un nuovo livello (poi aggiungi i suoi strumenti con "+ Strumento")"""

    bl_idname = "gp2m.add_layer"
    bl_label = "Nuovo livello"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _composition_poll(context)

    def execute(self, context):
        gp = active_composition(context).data
        index = len(board.user_layers(gp)) + 1
        while gp.layers.get(f"Livello {index}") is not None:
            index += 1
        layer = gp.layers.new(f"Livello {index}")
        layer.use_lights = False
        layer.frames.new(min(1, context.scene.frame_start))
        board.ensure_order(gp)  # new layers start on top: keep the playhead above them
        gp.layers.active = layer
        props.ensure_layer_settings(gp)
        return {"FINISHED"}


def delete_layer(comp, name):
    """Take a layer away with its strokes, its settings and its instruments."""
    gp = comp.data
    with object_mode(comp):
        gp.layers.remove(gp.layers.get(name))
        for index, item in enumerate(gp.gp2m_layers):
            if item.name == name:
                gp.gp2m_layers.remove(index)
                break
        # Its instruments go too, unless strokes of other layers still use them.
        used = {stroke.material_index for other in board.user_layers(gp)
                for frame in other.frames if frame.drawing is not None
                for stroke in frame.drawing.strokes}
        for index, material in sorted(board.layer_instruments(comp, name),
                                      reverse=True):
            if index in used:
                material.gp2m_layer = ""
            else:
                remove_material_slot(comp, index)


class GP2M_OT_remove_layer(bpy.types.Operator):
    """Elimina il livello attivo con i suoi tratti e i suoi strumenti"""

    bl_idname = "gp2m.remove_layer"
    bl_label = "Elimina livello"
    bl_options = {"REGISTER", "UNDO"}

    name: StringProperty(description="Vuoto = livello attivo")

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        return comp is not None and len(board.user_layers(comp.data)) > 1

    def execute(self, context):
        comp = active_composition(context)
        gp = comp.data
        layer = gp.layers.get(self.name) if self.name else gp.layers.active
        if layer is None or board.is_board_layer(layer):
            return {"CANCELLED"}
        name = layer.name
        layers = board.user_layers(gp)
        position = [l.name for l in layers].index(name)
        delete_layer(comp, name)
        props.apply_solo(gp)  # the layer in Solo is gone: the others light up again
        layers = board.user_layers(gp)
        use_instrument(comp, layers[max(0, position - 1)].name)
        return {"FINISHED"}


def _siblings(gp, node):
    """The nodes next to ``node`` in its group (or at the root), bottom first."""
    parent = node.parent_group
    return list(parent.children) if parent is not None else list(gp.root_nodes)


def _sibling_index(gp, node):
    return [n.name for n in _siblings(gp, node)].index(node.name)


def _move_node(gp, node, direction):
    if board.is_group(node):
        gp.layer_groups.move(node, direction)
    else:
        gp.layers.move(node, direction)


def _place_next_to(gp, node, target, above=True):
    """Move ``node`` right above (or below) ``target``, a node of the same group."""
    for _ in range(len(gp.layers) + len(gp.layer_groups) + 2):
        names = [n.name for n in _siblings(gp, node)]
        if target.name not in names:
            return
        index = names.index(node.name)
        wanted = names.index(target.name) + (1 if above else -1)
        if index == wanted:
            return
        _move_node(gp, node, "DOWN" if index > wanted else "UP")
        if [n.name for n in _siblings(gp, node)] == names:
            return  # could not move further


def _move_out_of_group(gp, layer, above):
    """Take ``layer`` out of its group, right above or below the group."""
    group = layer.parent_group
    gp.layers.move_to_layer_group(layer, group.parent_group)
    _place_next_to(gp, layer, group, above=above)


def _unique_node_name(gp, base):
    index = 1
    while (gp.layers.get(f"{base} {index}") is not None
           or gp.layer_groups.get(f"{base} {index}") is not None):
        index += 1
    return f"{base} {index}"


def _after_tree_change(comp):
    gp = comp.data
    board.ensure_order(gp)
    props.ensure_layer_settings(gp)


class GP2M_OT_move_layer(bpy.types.Operator):
    """Sposta il livello attivo sopra o sotto (entra ed esce dai gruppi)"""

    bl_idname = "gp2m.move_layer"
    bl_label = "Sposta livello"
    bl_options = {"REGISTER", "UNDO"}

    direction: EnumProperty(items=(("UP", "Su", ""), ("DOWN", "Giù", "")))

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        return (comp is not None and comp.data.layers.active is not None
                and not board.is_board_layer(comp.data.layers.active))

    def execute(self, context):
        comp = active_composition(context)
        gp = comp.data
        layer = gp.layers.active
        up = self.direction == "UP"
        siblings = _siblings(gp, layer)
        index = _sibling_index(gp, layer)
        neighbour_index = index + (1 if up else -1)
        if not 0 <= neighbour_index < len(siblings):
            if layer.parent_group is None:
                return {"CANCELLED"}
            _move_out_of_group(gp, layer, above=up)  # past the edge of its group
        else:
            neighbour = siblings[neighbour_index]
            if board.is_group(neighbour):
                # Never cross the board (below) or the playhead (above).
                if neighbour.name in board.BOARD_GROUPS:
                    return {"CANCELLED"}
                # Into the group, at its bottom going up and at its top going down.
                gp.layers.move_to_layer_group(layer, neighbour)
                if up:
                    gp.layers.move_bottom(layer)
            else:
                gp.layers.move(layer, self.direction)
        gp.layers.active = layer
        _after_tree_change(comp)
        return {"FINISHED"}


class GP2M_OT_duplicate_layer(bpy.types.Operator):
    """Duplica il livello attivo con i suoi tratti, le sue impostazioni e i suoi strumenti
    (copiati: puoi cambiarli senza toccare l'originale)"""

    bl_idname = "gp2m.duplicate_layer"
    bl_label = "Duplica livello"
    bl_options = {"REGISTER", "UNDO"}

    empty_keyframes: BoolProperty(name="Keyframe vuoti", default=False,
                                  description="Copia i keyframe senza i tratti")

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        return (comp is not None and comp.data.layers.active is not None
                and not board.is_board_layer(comp.data.layers.active))

    def execute(self, context):
        comp = active_composition(context)
        gp = comp.data
        with context.temp_override(active_object=comp, object=comp):
            result = bpy.ops.grease_pencil.layer_duplicate(empty_keyframes=self.empty_keyframes)
        if result != {"FINISHED"}:
            return {"CANCELLED"}
        _after_tree_change(comp)
        if gp.layers.active is not None:
            use_instrument(comp, gp.layers.active.name)
        return {"FINISHED"}


class GP2M_OT_add_group(bpy.types.Operator):
    """Metti il livello attivo in un nuovo gruppo. Un gruppo si può silenziare, mettere in
    Solo e nascondere tutto insieme"""

    bl_idname = "gp2m.add_group"
    bl_label = "Nuovo gruppo"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return GP2M_OT_duplicate_layer.poll(context)

    def execute(self, context):
        comp = active_composition(context)
        gp = comp.data
        layer = gp.layers.active
        group = gp.layer_groups.new(_unique_node_name(gp, "Gruppo"),
                                    parent_group=layer.parent_group)
        group.is_expanded = True
        _place_next_to(gp, group, layer, above=True)
        gp.layers.move_to_layer_group(layer, group)
        gp.layers.active = layer
        _after_tree_change(comp)
        return {"FINISHED"}


class GP2M_OT_move_to_group(bpy.types.Operator):
    """Sposta il livello attivo in un gruppo (in cima), o fuori dal suo gruppo"""

    bl_idname = "gp2m.move_to_group"
    bl_label = "Sposta nel gruppo"
    bl_options = {"REGISTER", "UNDO"}

    group: StringProperty(name="Gruppo", description="Vuoto = fuori dal gruppo")

    @classmethod
    def poll(cls, context):
        return GP2M_OT_duplicate_layer.poll(context)

    def execute(self, context):
        comp = active_composition(context)
        gp = comp.data
        layer = gp.layers.active
        if not self.group:
            if layer.parent_group is None:
                return {"CANCELLED"}
            _move_out_of_group(gp, layer, above=True)
        else:
            group = gp.layer_groups.get(self.group)
            if group is None or board.is_board_group(group):
                return {"CANCELLED"}
            gp.layers.move_to_layer_group(layer, group)
            group.is_expanded = True
        gp.layers.active = layer
        _after_tree_change(comp)
        return {"FINISHED"}


class GP2M_OT_ungroup(bpy.types.Operator):
    """Sciogli il gruppo del livello attivo: i suoi livelli restano al loro posto"""

    bl_idname = "gp2m.ungroup"
    bl_label = "Sciogli gruppo"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        return comp is not None and _target_group(comp.data) is not None

    def execute(self, context):
        comp = active_composition(context)
        gp = comp.data
        group = _target_group(gp)
        if group is None:
            return {"CANCELLED"}
        layer = gp.layers.active
        name = group.name
        gp.layer_groups.remove(group, keep_children=True)
        for index, item in enumerate(gp.gp2m_layers):
            if item.name == name and item.is_group:
                gp.gp2m_layers.remove(index)
                break
        if layer is not None:
            gp.layers.active = layer
        _after_tree_change(comp)
        props.apply_solo(gp)  # a Solo of the group no longer holds
        return {"FINISHED"}


class GP2M_OT_layers_reveal(bpy.types.Operator):
    """Mostra tutti i livelli e i gruppi (la tavola non cambia)"""

    bl_idname = "gp2m.layers_reveal"
    bl_label = "Mostra tutti"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _composition_poll(context)

    def execute(self, context):
        gp = active_composition(context).data
        for node, _depth in board.user_tree(gp):
            if node.hide:
                node.hide = False
        return {"FINISHED"}


class GP2M_OT_layers_hide_others(bpy.types.Operator):
    """Nascondi tutti i livelli tranne quello attivo (la tavola non cambia)"""

    bl_idname = "gp2m.layers_hide_others"
    bl_label = "Nascondi gli altri"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return GP2M_OT_duplicate_layer.poll(context)

    def execute(self, context):
        gp = active_composition(context).data
        active = gp.layers.active
        keep = {active.name} | {group.name for group in board.ancestors(active)}
        for node, _depth in board.user_tree(gp):
            if board.is_group(node):
                if node.name in keep and node.hide:
                    node.hide = False
                continue
            hide = node.name not in keep
            if node.hide != hide:
                node.hide = hide
        return {"FINISHED"}


class GP2M_OT_layers_lock(bpy.types.Operator):
    """Blocca o sblocca tutti i livelli (la tavola resta bloccata)"""

    bl_idname = "gp2m.layers_lock"
    bl_label = "Blocca tutti"
    bl_options = {"REGISTER", "UNDO"}

    lock: BoolProperty(name="Blocca", default=True,
                       description="Blocca (o sblocca) tutti i livelli")

    @classmethod
    def poll(cls, context):
        return _composition_poll(context)

    def execute(self, context):
        gp = active_composition(context).data
        for node, _depth in board.user_tree(gp):
            if node.lock != self.lock:
                node.lock = self.lock
        return {"FINISHED"}


def _layer_below(gp, layer):
    layers = list(gp.layers)
    index = [l.name for l in layers].index(layer.name)
    return layers[index - 1] if index > 0 else None


class GP2M_OT_merge_layer(bpy.types.Operator):
    """Unisci il livello attivo a quello sotto, o tutti i livelli di un gruppo in uno.
    Gli strumenti dei livelli uniti passano al livello che resta"""

    bl_idname = "gp2m.merge_layer"
    bl_label = "Unisci"
    bl_options = {"REGISTER", "UNDO"}

    mode: EnumProperty(items=(("ACTIVE", "Unisci sotto", ""), ("GROUP", "Unisci gruppo", "")))

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        if comp is None:
            return False
        gp = comp.data
        if _target_group(gp) is not None:
            return True
        layer = gp.layers.active
        if layer is None or board.is_board_layer(layer):
            return False
        below = _layer_below(gp, layer)
        return below is not None and not board.is_board_layer(below)

    def execute(self, context):
        comp = active_composition(context)
        gp = comp.data
        before = {layer.name for layer in board.user_layers(gp)}
        if self.mode == "GROUP":
            group = _target_group(gp)
            if group is None:
                return {"CANCELLED"}
            gp.layer_groups.active = group
        else:
            layer = gp.layers.active
            below = _layer_below(gp, layer) if layer is not None else None
            if below is None or board.is_board_layer(below):
                return {"CANCELLED"}
        with context.temp_override(active_object=comp, object=comp):
            result = bpy.ops.grease_pencil.layer_merge(mode=self.mode)
        if result != {"FINISHED"} or gp.layers.active is None:
            return {"CANCELLED"}
        merged = gp.layers.active.name
        gone = before - {layer.name for layer in board.user_layers(gp)}
        for material in gp.materials:
            if material is not None and getattr(material, "gp2m_layer", "") in gone:
                material.gp2m_layer = merged
        for index in reversed(range(len(gp.gp2m_layers))):
            item = gp.gp2m_layers[index]
            if item.name in gone and not item.is_group:
                gp.gp2m_layers.remove(index)
        _after_tree_change(comp)
        props.apply_solo(gp)  # a Solo of a merged layer or group no longer holds
        use_instrument(comp, merged)
        return {"FINISHED"}


# Settings copied with "Copia impostazioni" (kept for the session, like Blender's
# own copy of modifiers between objects).
_clipboard = {}


def _active_settings(context):
    comp = active_composition(context)
    if comp is None:
        return None, None
    layer = comp.data.layers.active
    if layer is None or board.is_board_layer(layer):
        return comp, None
    return comp, props.find_layer_settings(comp.data, layer.name)


class GP2M_OT_copy_layer_settings(bpy.types.Operator):
    """Copia lettura, armonia, modificatori ed effetti del livello attivo"""

    bl_idname = "gp2m.copy_layer_settings"
    bl_label = "Copia impostazioni del livello"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return _active_settings(context)[1] is not None

    def execute(self, context):
        _comp, settings = _active_settings(context)
        _clipboard.clear()
        _clipboard.update(props.layer_values(settings))
        self.report({"INFO"}, f"Impostazioni di {settings.name} copiate")
        return {"FINISHED"}


class GP2M_OT_paste_layer_settings(bpy.types.Operator):
    """Incolla le impostazioni copiate nel livello attivo, o in tutti i livelli"""

    bl_idname = "gp2m.paste_layer_settings"
    bl_label = "Incolla impostazioni del livello"
    bl_options = {"REGISTER", "UNDO"}

    every: BoolProperty(name="In tutti i livelli", default=False,
                        description="Incolla in tutti i livelli della composizione")

    @classmethod
    def poll(cls, context):
        if not _clipboard:
            cls.poll_message_set("Prima copia le impostazioni di un livello")
            return False
        return _active_settings(context)[1] is not None

    def execute(self, context):
        comp, settings = _active_settings(context)
        gp = comp.data
        targets = ([props.find_layer_settings(gp, layer.name) for layer in board.user_layers(gp)]
                   if self.every else [settings])
        targets = [item for item in targets if item is not None]
        for item in targets:
            props.set_layer_values(item, _clipboard)
        engine.state(comp).pop("layers", None)  # every layer may have changed
        self.report({"INFO"}, f"Impostazioni incollate in {len(targets)} livell"
                    + ("o" if len(targets) == 1 else "i"))
        return {"FINISHED"}


# --- Copia, Incolla, Applica of one modifier of a layer (Array, Simmetria...) ---------------

MOD_KINDS = (("ARRAY", "Array", ""), ("MIRROR", "Simmetria", ""),
             ("TRANSPOSE", "Trasponi", ""), ("FADE", "Fade", ""), ("NOISE", "Noise", ""))
_MOD_LABELS = {ident: label for ident, label, _d in MOD_KINDS}

# {kind: {setting: value}}: one copied modifier per kind, kept for the session.
_mod_clipboard = {}


def mod_values(settings, kind):
    """The settings of one modifier of a layer (without its switch), as a dict."""
    from .stroke_mods import KINDS
    _field, _toggle, prefix = KINDS[kind]
    return {prop.identifier: getattr(settings, prop.identifier)
            for prop in settings.bl_rna.properties
            if prop.identifier.startswith(prefix) and not prop.is_readonly}


def set_mod_values(settings, kind, values):
    """Write ``mod_values`` into a layer and switch the modifier on."""
    from .stroke_mods import KINDS
    for key, value in values.items():
        if getattr(settings, key) != value:
            setattr(settings, key, value)
    toggle = KINDS[kind][1]
    if not getattr(settings, toggle):
        setattr(settings, toggle, True)


class GP2M_OT_mod_copy(bpy.types.Operator):
    """Copia le impostazioni di questo modificatore, per incollarle in un altro livello
    o in un'altra composizione"""

    bl_idname = "gp2m.mod_copy"
    bl_label = "Copia modificatore"
    bl_options = {"REGISTER"}

    kind: EnumProperty(name="Modificatore", items=MOD_KINDS)

    @classmethod
    def poll(cls, context):
        return _active_settings(context)[1] is not None

    def execute(self, context):
        _comp, settings = _active_settings(context)
        _mod_clipboard[self.kind] = mod_values(settings, self.kind)
        self.report({"INFO"}, f"{_MOD_LABELS[self.kind]} di {settings.name} copiato")
        return {"FINISHED"}


class GP2M_OT_mod_paste(bpy.types.Operator):
    """Incolla le impostazioni copiate in questo modificatore (e lo accende)"""

    bl_idname = "gp2m.mod_paste"
    bl_label = "Incolla modificatore"
    bl_options = {"REGISTER", "UNDO"}

    kind: EnumProperty(name="Modificatore", items=MOD_KINDS)
    every: BoolProperty(name="In tutti i livelli", default=False,
                        description="Incolla in tutti i livelli della composizione")

    @classmethod
    def description(cls, _context, properties):
        if properties.kind not in _mod_clipboard:
            return (f"Prima copia un modificatore {_MOD_LABELS[properties.kind]} "
                    "(anche di un altro livello o di un'altra composizione)")
        return "Incolla le impostazioni copiate in questo modificatore (e lo accende)"

    @classmethod
    def poll(cls, context):
        if not _mod_clipboard:
            cls.poll_message_set("Prima copia un modificatore")
            return False
        return _active_settings(context)[1] is not None

    def execute(self, context):
        values = _mod_clipboard.get(self.kind)
        if values is None:
            self.report({"WARNING"}, f"Prima copia un modificatore {_MOD_LABELS[self.kind]}")
            return {"CANCELLED"}
        comp, settings = _active_settings(context)
        gp = comp.data
        targets = ([props.find_layer_settings(gp, layer.name) for layer in board.user_layers(gp)]
                   if self.every else [settings])
        targets = [item for item in targets if item is not None]
        for item in targets:
            set_mod_values(item, self.kind, values)
        engine.state(comp).pop("layers", None)
        self.report({"INFO"}, f"{_MOD_LABELS[self.kind]} incollato in {len(targets)} livell"
                    + ("o" if len(targets) == 1 else "i"))
        return {"FINISHED"}


class GP2M_OT_mod_apply(bpy.types.Operator):
    """Applica il modificatore ai tratti del livello, per sempre, e lo spegne: le copie
    di Array diventano tratti veri, Fade cambia lo spessore dei punti... (come Applica
    dei modificatori di Blender)"""

    bl_idname = "gp2m.mod_apply"
    bl_label = "Applica modificatore"
    bl_options = {"REGISTER", "UNDO"}

    kind: EnumProperty(name="Modificatore", items=MOD_KINDS)

    @classmethod
    def poll(cls, context):
        comp, settings = _active_settings(context)
        if settings is None:
            return False
        if comp.library is not None or comp.data.library is not None:
            cls.poll_message_set("La composizione viene da un altro file")
            return False
        return True

    def execute(self, context):
        from . import stroke_mods
        comp, settings = _active_settings(context)
        field, toggle, _prefix = stroke_mods.KINDS[self.kind]
        label = _MOD_LABELS[self.kind]
        if not getattr(settings, toggle):
            self.report({"WARNING"}, f"{label} è spento: accendilo per applicarlo")
            return {"CANCELLED"}
        stack = engine.layer_mods(settings)
        # As in Blender: the modifier is applied to the strokes as drawn. The modifiers
        # before it (in the order of the panels) then run after it.
        order = list(stroke_mods.KINDS)
        before = [stroke_mods.KINDS[k][0] for k in order[:order.index(self.kind)]]
        if any(getattr(stack, f) is not None for f in before):
            self.report({"WARNING"}, f"{label} non era il primo modificatore acceso: "
                        "il risultato può cambiare")
        layer = comp.data.layers.get(settings.name)
        was_locked = layer is not None and layer.lock
        if was_locked:
            layer.lock = False
        try:
            done = stroke_mods.bake(comp, settings.name, stroke_mods.only(stack, self.kind),
                                    context)
        finally:
            if was_locked:
                layer.lock = True
        if not done:
            self.report({"ERROR"}, f"{label} non è stato applicato")
            return {"CANCELLED"}
        setattr(settings, toggle, False)  # the strokes now carry it
        engine.state(comp).pop("layers", None)
        engine.regenerate_safe(comp, context.scene, force=True)
        self.report({"INFO"}, f"{label} applicato ai tratti di {settings.name}")
        return {"FINISHED"}


def _target_group(gp):
    """The active group, or the group of the active layer."""
    group = gp.layer_groups.active
    if group is None and gp.layers.active is not None:
        group = gp.layers.active.parent_group
    if group is None or board.is_board_group(group):
        return None
    return group


classes = (
    GP2M_OT_low_latency,
    GP2M_OT_add_composition,
    GP2M_OT_fit_to_strip,
    GP2M_OT_board_octaves,
    GP2M_OT_key_change_add,
    GP2M_OT_key_change_remove,
    GP2M_OT_key_progression,
    GP2M_OT_regenerate,
    GP2M_OT_rebuild_board,
    GP2M_OT_export,
    GP2M_OT_add_instrument,
    GP2M_OT_lane_drum,
    GP2M_OT_beat_kit,
    GP2M_OT_beat_groove,
    GP2M_OT_preview_lane,
    GP2M_OT_set_instrument,
    GP2M_OT_use_instrument,
    GP2M_OT_paint_instruments,
    GP2M_OT_load_sample,
    GP2M_OT_speak,
    GP2M_OT_remove_instrument,
    GP2M_OT_add_layer,
    GP2M_OT_remove_layer,
    GP2M_OT_move_layer,
    GP2M_OT_duplicate_layer,
    GP2M_OT_add_group,
    GP2M_OT_move_to_group,
    GP2M_OT_ungroup,
    GP2M_OT_layers_reveal,
    GP2M_OT_layers_hide_others,
    GP2M_OT_layers_lock,
    GP2M_OT_merge_layer,
    GP2M_OT_copy_layer_settings,
    GP2M_OT_paste_layer_settings,
    GP2M_OT_mod_copy,
    GP2M_OT_mod_paste,
    GP2M_OT_mod_apply,
)
