# SPDX-License-Identifier: GPL-3.0-or-later
"""Integration tests inside Blender (bpy module).

The extension zip is built, installed and enabled exactly like a user would do
with "Install from Disk", then the whole workflow is exercised in background
mode: add a composition, draw strokes, edit them, mute materials and layers,
export WAV/MP3/MIDI.
"""

import os
import pathlib
import sys
import types
import wave

import numpy as np
import pytest

bpy = pytest.importorskip("bpy")

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
import build_zip  # noqa: E402

MODULE = "bl_ext.user_default.grease_pencil_to_music"
PLATFORM = {"linux": "linux-x64", "win32": "windows-x64", "darwin": "macos-arm64"}[sys.platform]


@pytest.fixture(scope="module")
def addon(tmp_path_factory):
    bpy.ops.wm.read_factory_settings(use_empty=False)
    zip_path = build_zip.build(tmp_path_factory.mktemp("dist"), PLATFORM)
    result = bpy.ops.extensions.package_install_files(
        filepath=str(zip_path), repo="user_default", enable_on_install=True)
    assert result == {"FINISHED"}
    assert MODULE in bpy.context.preferences.addons
    preferences = bpy.context.preferences.addons[MODULE].preferences
    # Most tests want a richer starting point than the default (1 layer, 1 instrument).
    preferences.new_layers = 3
    preferences.new_instruments = "ALL"
    preferences.new_scale = "CHROMATIC"  # the tests read every semitone
    # Each composition keeps its own length (test_follow_scene_* switch it on).
    preferences.new_follow_scene = False
    package = sys.modules[MODULE]
    yield package
    bpy.ops.preferences.addon_disable(module=MODULE)


def sub(name):
    return sys.modules[f"{MODULE}.{name}"]


@pytest.fixture
def comp(addon):
    assert bpy.ops.gp2m.add_composition() == {"FINISHED"}
    obj = bpy.context.view_layer.objects.active
    yield obj
    sub("engine")._state.pop(obj.name, None)


def _grid(comp):
    """Grease Pencil data of the composition's grid object."""
    return sub("board").grid_object(comp).data


def local(obj, x, z):
    """Board coordinates -> the composition's own (its origin is on the C4 dot)."""
    ox, oz = sub("board").local_offset(obj.gp2m)
    return (x + ox, 0.0, z + oz)


def add_stroke(obj, layer_index, points, radius=0.02, material_index=0, frame=None):
    """``points``: (x, z) pairs in board coordinates; ``layer_index`` counts the
    user layers only (0 = "Livello 1"); ``frame``: keyframe number (new if missing)."""
    layer = sub("board").user_layers(obj.data)[layer_index]
    if frame is None:
        drawing = layer.frames[0].drawing
    else:
        key = next((f for f in layer.frames if f.frame_number == frame), None)
        drawing = (key or layer.frames.new(frame)).drawing
    drawing.add_strokes([len(points)])
    stroke = drawing.strokes[len(drawing.strokes) - 1]
    stroke.material_index = material_index
    ox, oz = sub("board").local_offset(obj.gp2m)  # board -> the object's coordinates
    for point, (x, z) in zip(stroke.points, points):
        point.position = (x + ox, 0.0, z + oz)
        point.radius = radius
        point.opacity = 1.0
    drawing.tag_positions_changed()
    return stroke


def row_z(obj, midi):
    s = obj.gp2m
    return (midi - s.low_note + 0.5) * s.row_height


def line(obj, x0, x1, midi, n=40):
    return [(x, row_z(obj, midi)) for x in np.linspace(x0, x1, n)]


def read_wav(path):
    with wave.open(path) as handle:
        frames = handle.readframes(handle.getnframes())
        return handle.getframerate(), np.frombuffer(frames, dtype="<i2").reshape(-1, 2)


def test_menu_and_panels_are_registered(addon):
    assert hasattr(bpy.types, "VIEW3D_MT_gp2m_add")
    assert hasattr(bpy.types, "GP2M_PT_main")
    assert hasattr(bpy.ops.gp2m, "add_composition")


def test_add_composition_has_its_grid_apart(comp):
    board = sub("board")
    s = comp.gp2m
    assert s.is_composition and comp.name.startswith("Composizione Musicale")
    # The grid is its own Grease Pencil object, a child of the composition.
    grid = board.grid_object(comp)
    assert set(comp.children) == {grid} and grid.name == comp.name + board.GRID_SUFFIX
    assert board.is_grid(grid) and not grid.gp2m.is_composition
    assert all(grid.lock_location) and all(grid.lock_scale)
    assert comp.show_in_front and not grid.show_in_front
    assert tuple(grid.matrix_world.translation)[1] > tuple(comp.matrix_world.translation)[1]
    names = [layer.name for layer in comp.data.layers]
    assert [l.name for l in board.user_layers(comp.data)] == ["Livello 1", "Livello 2",
                                                              "Livello 3"]
    # The drawing has only the user layers, the window's catch area and the playhead.
    assert names[-2:] == [board.CATCH_LAYER, board.HEAD_LAYER]
    assert names[:-2] == ["Livello 1", "Livello 2", "Livello 3"]
    assert comp.data.layer_groups.get(board.BOARD_GROUP) is None
    assert all(board.is_board_layer(layer) and layer.lock for layer in grid.data.layers)
    assert comp.data.layers.active.name == "Livello 1"
    board_materials = [m.name for m in comp.data.materials if board.is_board_material(m)]
    assert board_materials == ["GP2M Testina", "GP2M Presa"]
    instruments = [slot.material.gp2m_instrument for slot in comp.material_slots
                   if not board.is_board_material(slot.material)]
    assert len(instruments) == 31  # the synths (0.3.0: + Ghironda, Cornamusa, Bombarda, 808, schiocco)
    assert {"PLUCK", "KICK", "SNARE", "HIHAT", "VOICE"} <= set(instruments)
    labels = board.grid_object(comp).data.layers.get("GP2M Etichette").frames[0].drawing
    assert len(labels.strokes) == 3  # a dot on every whole C (3 octaves)
    # Empty composition: a silent strip already exists and the scene loops 8 s.
    scene = bpy.context.scene
    strip = sub("engine").find_strip(scene, comp)
    assert strip is not None and os.path.exists(bpy.path.abspath(strip.sound.filepath))
    fps = scene.render.fps / scene.render.fps_base
    assert scene.frame_end - scene.frame_start + 1 == round(8 * fps)


def test_playhead_follows_time(comp):
    board = sub("board")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    scene.frame_set(scene.frame_start + int(fps))  # one second later
    evaluated = comp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    head = evaluated.data.layers[board.HEAD_LAYER]
    assert head.translation[0] == pytest.approx(comp.gp2m.seconds_width, abs=1e-4)
    scene.frame_set(scene.frame_start)


def test_key_labels_options(comp):
    board = sub("board")
    def label_strokes():
        return len(_grid(comp).layers.get("GP2M Etichette").frames[0].drawing.strokes)
    counts = {}
    for mode in ("NONE", "C", "WHITE", "ALL"):
        comp.gp2m.key_labels = mode
        board._rebuild_pending()
        counts[mode] = label_strokes()
    assert counts["NONE"] < counts["C"] < counts["WHITE"] < counts["ALL"]
    # Rebuilding keeps the drawing and the active layer.
    assert comp.data.layers.active.name == "Livello 1"


def test_key_changes_and_progression(comp):
    engine, board = sub("engine"), sub("board")
    s = comp.gp2m
    s.scale, s.root, s.bpm = "MAJOR", "C", 120.0
    add_stroke(comp, 0, line(comp, 0.5, 3.5, 61))  # the C#4 row for three seconds
    assert [n.pitch for n in engine.regenerate(comp).notes] == [60]
    board._rebuild_pending()

    def labels():
        return len(_grid(comp).layers.get("GP2M Etichette").frames[0].drawing.strokes)
    before = labels()
    assert bpy.ops.gp2m.key_change_add() == {"FINISHED"}  # bar 1, the composition's key
    assert bpy.ops.gp2m.key_change_add() == {"FINISHED"}  # bar 2 (2 s at 120 BPM)
    s.key_changes[1].root = "E"
    assert s.use_key_changes and engine.board_spec(s).changes == (
        (0.0, "MAJOR", 0), (2.0, "MAJOR", 4))
    result = engine.regenerate(comp)
    assert [(n.pitch, round(n.start, 1)) for n in result.notes] == [(60, 0.5), (61, 2.0)]
    board._rebuild_pending()
    assert labels() > before  # "C maggiore" and "E maggiore" on top of the board
    # A progression replaces the changes, one chord a bar (4 fit in 8 s).
    assert bpy.ops.gp2m.key_progression(progression="POP", every="4") == {"FINISHED"}
    assert [(c.bar, c.root, c.scale) for c in s.key_changes] == [
        (1.0, "C", "CHORD_MAJOR"), (2.0, "G", "CHORD_MAJOR"), (3.0, "A", "CHORD_MINOR"),
        (4.0, "F", "CHORD_MAJOR")]
    s.use_key_changes = False
    assert engine.board_spec(s).changes == ()
    assert bpy.ops.gp2m.key_change_remove() == {"FINISHED"}
    assert len(s.key_changes) == 3


def test_drawing_produces_sound(comp):
    engine = sub("engine")
    add_stroke(comp, 0, line(comp, 1.0, 3.0, 60))  # C4 for two seconds
    add_stroke(comp, 0, line(comp, 4.0, 5.0, 67), material_index=5)  # G4, guitar
    result = engine.regenerate(comp)
    assert sorted(n.pitch for n in result.notes) == [60, 67]
    rate, samples = read_wav(engine.find_strip(bpy.context.scene, comp).sound.filepath)
    assert rate == 44100
    assert np.abs(samples[int(1.5 * rate)]).max() > 500  # sound during the first note
    assert np.abs(samples[int(0.5 * rate)]).max() == 0  # silence before it


def test_edit_mode_changes_update_the_sound(comp):
    engine = sub("engine")
    stroke = add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    first = engine.regenerate(comp)
    # Like moving the stroke up one row in Edit Mode.
    for point in stroke.points:
        x, y, z = point.position
        point.position = (x, y, z + comp.gp2m.row_height)
    second = engine.regenerate(comp)
    assert second.key != first.key
    assert [n.pitch for n in second.notes] == [61]
    # Like the Thickness tool in Sculpt Mode: only volume changes, key too.
    for point in stroke.points:
        point.radius *= 0.3
    assert engine.regenerate(comp).key != second.key


def test_depsgraph_handler_marks_composition_dirty(comp):
    handlers = sub("handlers")
    handlers._dirty.clear()
    add_stroke(comp, 0, line(comp, 0.5, 1.5, 62))
    bpy.context.view_layer.update()
    assert comp.name in handlers._dirty
    handlers.flush()
    stats = sub("engine").state(comp)["stats"]
    assert stats["notes"] == 1


def test_hidden_material_and_layer_are_muted(comp):
    engine = sub("engine")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60), material_index=0)
    add_stroke(comp, 1, line(comp, 3.0, 4.0, 64), material_index=3)
    assert len(engine.regenerate(comp).notes) == 2
    comp.material_slots[3].material.grease_pencil.hide = True
    try:
        assert [n.pitch for n in engine.regenerate(comp).notes] == [60]
    finally:
        comp.material_slots[3].material.grease_pencil.hide = False
    sub("board").user_layers(comp.data)[0].hide = True
    assert [n.pitch for n in engine.regenerate(comp).notes] == [64]


def test_modifiers_are_ignored_unless_requested(comp):
    engine, reader = sub("engine"), sub("reader")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    before = engine.regenerate(comp)
    comp.modifiers.new("Noise", "GREASE_PENCIL_NOISE")
    assert reader.has_unsupported_stack(comp)
    assert engine.regenerate(comp).key == before.key
    # "Usa modificatori": an Array modifier makes the stroke play twice.
    comp.modifiers.clear()
    array = comp.modifiers.new("Array", "GREASE_PENCIL_ARRAY")
    array.count = 2
    array.use_relative_offset = False
    array.use_constant_offset = True
    array.constant_offset = (2.0, 0.0, 0.0)
    comp.gp2m.use_modifiers = True
    bpy.context.view_layer.update()
    starts = sorted(round(n.start, 2) for n in engine.regenerate(comp).notes)
    assert len(starts) == 2 and starts[1] - starts[0] == pytest.approx(2.0, abs=0.05)


def test_layer_modes_and_effects(comp):
    engine, props = sub("engine"), sub("props")
    add_stroke(comp, 0, [(x, row_z(comp, 60) + (x - 1.0) * 0.3) for x in np.linspace(1, 2, 60)])
    quantized = engine.regenerate(comp)
    settings = props.find_layer_settings(comp.data, "Livello 1")
    settings.mode = "OPTICAL"
    settings.reverb_mix = 0.4
    optical = engine.regenerate(comp)
    assert optical.key != quantized.key
    assert optical.voice_count == 1 and quantized.voice_count > 1


def test_five_readings_and_legato_across_strokes(comp):
    engine, props = sub("engine"), sub("props")
    items = props.GP2M_LayerSettings.bl_rna.properties["mode"].enum_items
    assert [i.identifier for i in items] == ["QUANTIZED", "LEGATO", "OPTICAL",
                                             "OPTICAL_LEGATO", "GESTURE"]
    # Saved numbers are those of 0.0.5 (older files keep their reading).
    assert {i.identifier: i.value for i in items} == {
        "QUANTIZED": 0, "OPTICAL": 1, "LEGATO": 2, "GESTURE": 3, "OPTICAL_LEGATO": 4}
    assert [i.name.split(" · ")[0] for i in items] == ["Q", "QL", "O", "OL", "G"]
    add_stroke(comp, 0, line(comp, 1.0, 1.5, 60))
    add_stroke(comp, 0, line(comp, 1.7, 2.2, 64))
    settings = props.find_layer_settings(comp.data, "Livello 1")
    settings.mode = "OPTICAL"
    assert engine.regenerate(comp).voice_count == 2
    settings.mode = "OPTICAL_LEGATO"
    joined = engine.regenerate(comp)
    assert joined.voice_count == 1 and len(joined.notes) == 2
    settings.legato_gap = 0.0
    assert engine.regenerate(comp).voice_count == 2


def test_export_wav_mp3_midi(comp, tmp_path):
    add_stroke(comp, 0, line(comp, 0.5, 1.5, 60))
    add_stroke(comp, 1, line(comp, 2.0, 2.2, 40), material_index=7)  # drums
    add_stroke(comp, 1, line(comp, 3.0, 3.2, 50), material_index=8)  # kick
    for fmt, ext in (("WAV", ".wav"), ("MP3", ".mp3"), ("MIDI", ".mid")):
        path = tmp_path / f"out{ext}"
        assert bpy.ops.gp2m.export(format=fmt, filepath=str(path)) == {"FINISHED"}
        data = path.read_bytes()
        assert len(data) > 100
    assert (tmp_path / "out.wav").read_bytes()[:4] == b"RIFF"
    mp3 = (tmp_path / "out.mp3").read_bytes()
    assert mp3[:3] == b"ID3" or (mp3[0] == 0xFF and mp3[1] & 0xE0 == 0xE0)
    assert (tmp_path / "out.mid").read_bytes()[:4] == b"MThd"


def test_export_stems_add_up_to_the_mix(comp, tmp_path):
    add_stroke(comp, 0, line(comp, 0.5, 1.5, 60))
    add_stroke(comp, 1, line(comp, 2.0, 3.0, 52))
    comp.gp2m.layer_channels = True
    item = sub("props").find_layer_settings(comp.data, "Livello 2")
    item["clip_volume"] = 0.5  # the clip volume is in the stem too
    mix_path = tmp_path / "mix.wav"
    assert bpy.ops.gp2m.export(format="WAV", filepath=str(mix_path)) == {"FINISHED"}
    folder = tmp_path / "stem"
    assert bpy.ops.gp2m.export(format="WAV", stems=True, filepath=str(folder)) == {"FINISHED"}
    names = sorted(os.listdir(folder))
    assert names == ["01 Livello 1.wav", "02 Livello 2.wav"]  # the empty layer 3: no file
    _rate, mix = read_wav(str(mix_path))
    stems = [read_wav(str(folder / name))[1].astype(np.int32) for name in names]
    assert all(len(stem) == len(mix) for stem in stems)  # all as long as the piece
    assert np.abs(sum(stems) - mix).max() <= len(stems)  # 16-bit rounding only
    assert np.abs(stems[0]).max() > 1000 and np.abs(stems[1]).max() > 1000

    midi_folder = tmp_path / "midi"
    assert bpy.ops.gp2m.export(format="MIDI", stems=True,
                               filepath=str(midi_folder)) == {"FINISHED"}
    files = sorted(os.listdir(midi_folder))
    assert files == ["01 Livello 1.mid", "02 Livello 2.mid"]
    assert all((midi_folder / name).read_bytes()[:4] == b"MThd" for name in files)


def test_stem_paths_are_numbered_and_distinct(addon):
    paths = sub("engine").stem_paths("/x", ["Basso", "Basso", "a/b"], ".wav")
    assert [os.path.basename(p) for p in paths] == ["01 Basso.wav", "02 Basso.wav",
                                                     "03 a b.wav"]


def test_board_rebuild_follows_settings(comp):
    board = sub("board")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    keys_before = len(_grid(comp).layers.get("GP2M Tasti").frames[0].drawing.strokes)
    comp.gp2m.length = 4.0
    comp.gp2m.octaves = 2
    board._rebuild_pending()  # normally run by a timer
    keys_after = len(_grid(comp).layers.get("GP2M Tasti").frames[0].drawing.strokes)
    assert keys_after < keys_before
    # The user's drawing survives the rebuild.
    assert len(board.user_layers(comp.data)[0].frames[0].drawing.strokes) == 1
    assert sub("engine").regenerate(comp).audio.shape[0] == 4 * 44100


class MockLayout:
    """Stand-in for ``bpy.types.UILayout`` that validates what panels draw."""

    def __init__(self, log):
        self.log = log

    def __setattr__(self, name, value):
        object.__setattr__(self, name, value)

    def _child(self, *_args, **_kwargs):
        return MockLayout(self.log)

    def column(self, *_args, **_kwargs):
        return MockLayout(self.log)

    row = box = split = grid_flow = _child

    def label(self, text="", **_kwargs):
        self.log.append(("label", text))

    def label_multiline(self, **kwargs):  # Blender 5.3
        assert "label_multiline" in bpy.types.UILayout.bl_rna.functions
        self.log.append(("multiline", kwargs.get("text", "")))

    def label_markdown(self, text, **_kwargs):  # Blender 5.3
        assert "label_markdown" in bpy.types.UILayout.bl_rna.functions
        self.log.append(("markdown", text))

    def separator(self, **_kwargs):
        pass

    def menu(self, menu_id, **_kwargs):
        if menu_id == "GP2M_MT_add_instrument":
            self.log.append(("menu", menu_id))
            return
        assert hasattr(bpy.types, menu_id), menu_id
        self.log.append(("menu", menu_id))

    def prop(self, data, attr, **_kwargs):
        target = getattr(data, "_target", data)
        if attr.startswith('["') and attr.endswith('"]'):  # a custom property
            assert attr[2:-2] in target, f"{type(target).__name__}{attr}"
        else:
            assert attr in target.bl_rna.properties, f"{type(target).__name__}.{attr}"
        self.log.append(("prop", attr))

    def template_list(self, list_id, _list_name, data, propname, active_data, active_prop,
                      **_kwargs):
        ui_list = getattr(bpy.types, list_id)
        assert propname in data.bl_rna.properties, propname
        assert active_prop in active_data.bl_rna.properties, active_prop
        items = list(getattr(data, propname))
        fake = type("FakeList", (), {"bitflag_filter_item": 1 << 30})()
        flags, order = ui_list.filter_items(fake, bpy.context, data, propname)
        assert len(flags) == len(items) and (not order or sorted(order) == list(range(len(items))))
        for item, flag in zip(items, flags):
            if flag:
                ui_list.draw_item(fake, bpy.context, MockLayout(self.log), data, item, 0,
                                  active_data, active_prop)
        self.log.append(("list", list_id))

    def template_ID(self, data, prop, **_kwargs):
        assert prop in data.bl_rna.properties, prop
        self.log.append(("prop", prop))

    def context_pointer_set(self, name, data):
        self.log.append(("context", name))

    def popover(self, panel, **_kwargs):
        assert hasattr(bpy.types, panel), panel
        self.log.append(("popover", panel))

    def operator_menu_enum(self, idname, prop, **_kwargs):
        self.operator(idname)
        module, name = idname.split(".")
        rna = getattr(getattr(bpy.ops, module), name).get_rna_type()
        assert prop in rna.properties, prop

    def operator(self, idname, **_kwargs):
        module, name = idname.split(".")
        assert hasattr(getattr(bpy.ops, module), name), idname
        self.log.append(("operator", idname))
        return type("OperatorProps", (), {})()


class _Drawer:
    def __init__(self, log, target=None):
        self.layout = MockLayout(log)
        self._target = target

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_target"), name)


def test_panels_menus_and_preferences_draw(comp):
    ui = sub("ui")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    sub("engine").regenerate(comp)
    log = []
    settings = sub("props").find_layer_settings(comp.data, comp.data.layers.active.name)
    for toggle in ("use_array", "use_mirror", "use_transpose", "use_fade", "use_noise",
                   "use_echo", "use_reverb", "use_lofi", "use_canon", "use_repeat",
                   "use_gate", "use_vinyl", "use_varispeed", "use_grain", "use_freeze"):
        setattr(settings, toggle, True)  # the "N attivi" summaries
    # The panels under the layer list follow the Strumento / Livello / Mixer choice:
    # every panel shows in one of them (the group mixer only for a layer in a group).
    wm = bpy.context.window_manager
    shown = set()
    for scope in ("INSTRUMENT", "LAYER", "MIXER"):
        wm.gp2m_scope = scope
        for panel in ui.classes:
            is_material = getattr(panel, "bl_context", "") == "material"
            if panel is ui.GP2M_PT_sequencer_group:
                continue  # below, with a group active in the Sequencer
            if issubclass(panel, bpy.types.Panel) and not is_material:
                if hasattr(panel, "poll") and not panel.poll(bpy.context):
                    continue
                shown.add(panel)
                panel.draw(_Drawer(log), bpy.context)
                if hasattr(panel, "draw_header"):
                    panel.draw_header(_Drawer(log), bpy.context)
            if hasattr(panel, "draw_header_preset") and not is_material:
                panel.draw_header_preset(_Drawer(log), bpy.context)
    wm.gp2m_scope = "INSTRUMENT"
    hidden = {panel.__name__ for panel in ui.classes if issubclass(panel, bpy.types.Panel)
              and getattr(panel, "bl_context", "") != "material"
              and panel is not ui.GP2M_PT_sequencer_group and panel not in shown}
    assert all(name.endswith("_layer_mix_group") for name in hidden), hidden
    # The group panel of the Sequencer: a group of compositions, then of layers.
    engine, seqsync = sub("engine"), sub("seqsync")
    editor = bpy.context.scene.sequence_editor
    meta = engine.meta_strip(bpy.context.scene, comp)
    group = editor.strips.new_meta("MetaStrip", engine._block_from(
        1, 1, {s.channel for s in editor.strips}), int(meta.left_handle))
    seqsync.make_group(group)
    layer_group = meta.strips.new_meta("MetaStrip", 9, int(meta.left_handle))
    layer_group[engine.OWNER_KEY] = comp.name
    layer_group[engine.LAYER_GROUP_KEY] = comp.data.layers.active.name
    for strip in (group, layer_group):
        editor.active_strip = strip
        assert ui.GP2M_PT_sequencer_group.poll(bpy.context)
        ui.GP2M_PT_sequencer_group.draw(_Drawer(log), bpy.context)
    for strip in (layer_group, group):
        engine._remove_strip(editor, strip)
    ui.GP2M_PT_material_fx.draw(_Drawer(log), type("C", (), {
        "material": comp.material_slots[0].material})())
    ui.GP2M_PT_material.draw_header_preset(_Drawer(log), bpy.context)
    ui.GP2M_MT_layer_specials.draw(_Drawer(log), bpy.context)
    table = sub("table").GP2M_PT_compositions
    table.draw(_Drawer(log), bpy.context)
    table.draw_header_preset(_Drawer(log), bpy.context)
    for panel in sub("help").classes:
        panel.draw(_Drawer(log), bpy.context)
    # The Material panel needs context.material (Properties editor only).
    material = comp.material_slots[0].material
    for ident in ("SAMPLE", "LIBRARY"):
        material.gp2m_instrument = ident
        ui.draw_instrument_details(MockLayout(log), material)
    material.gp2m_instrument = "SINE"
    settings = sub("props").find_layer_settings(comp.data, "Livello 1")
    settings.show_fx = True
    ui.draw_layers_and_instruments(MockLayout(log), comp)
    settings.show_fx = False
    menu = _Drawer(log)
    ui.GP2M_MT_add_instrument.draw(menu, bpy.context)
    ui.GP2M_MT_change_instrument.draw(_Drawer(log), bpy.context)
    ui.GP2M_MT_instrument_category.draw(_Drawer(log), bpy.context)
    for family in ui.CHANGE_FAMILY_MENUS:  # one submenu per family
        family.draw(_Drawer(log), bpy.context)
    ui.VIEW3D_MT_gp2m_add.draw(_Drawer(log), bpy.context)
    ui.draw_export_menu(_Drawer(log), bpy.context)
    ui.draw_add_menu(_Drawer(log), bpy.context)
    preferences = bpy.context.preferences.addons[MODULE].preferences
    type(preferences).draw(_Drawer(log, preferences), bpy.context)
    sub("midi_control").GP2M_PT_midi_controller.draw(_Drawer(log), bpy.context)
    drawn = {entry[1] for entry in log}
    assert {"GP2M_MT_instrument_category", "gp2m_volume", "mode", "fill_mode", "reverb_mix",
            "map_thickness", "note_naming", "gp2m.export", "gp2m.add_instrument",
            "VIEW3D_MT_gp2m_add", "GP2M_MT_add_instrument", "gp2m.use_instrument",
            "gp2m.add_layer", "gp2m.remove_layer", "hide", "gp2m_library_path",
            "gp2m_sample", "gp2m_sample_root", "gp2m.load_sample", "gp2m.play_keyboard",
            "channel", "new_bpm", "volume_feedback", "gp2m.import_midi", "gp2m.export_web",
            "gp2m.export_doodle",
            "GP2M_PT_help_main", "GP2M_PT_help_reading", "GP2M_PT_help_instrument",
            "GP2M_PT_help_export", "GP2M_UL_layers", "preview_instruments",
            "gp2m.set_instrument", ui.CHANGE_FAMILY_MENUS[0].bl_idname,
            "solo", "mute", "lock", "use_array", "array_count", "mirror_time",
            "transpose_steps", "fade_direction", "noise_pitch", "use_echo", "delay_mix",
            "use_reverb", "use_lofi", "canon_voices", "use_master", "ambience",
            "gp2m.copy_layer_settings", "gp2m.paste_layer_settings",
            "GP2M_PT_help_modifiers", "GP2M_PT_help_table", "GP2M_UL_compositions",
            "gp2m.composition_move", "gp2m.composition_toggle", "gp2m.table_stack",
            "gp2m.board_octaves", "gp2m.mod_copy", "gp2m.mod_paste",
            "gp2m.mod_apply", "use_repeat", "repeat_mix", "gate_shape", "vinyl_amount",
            "varispeed", "gp2m.perform_fx", "use_midi_controller", "midi_controller_notes",
            "gp2m.midi_learn", "gp2m.midi_unbind", "gp2m.midi_unbind_all"} <= drawn
    if sub("compat").HAS_MARKDOWN:
        assert sum(1 for entry in log if entry[0] == "markdown") == len(sub("help").classes)
    else:  # Blender 5.2: the help is drawn as plain labels
        assert "DOODLE MUSIC" in drawn


def test_instrument_pickers_category_then_instrument(comp):
    ui, families = sub("ui"), sub("families")
    material = comp.material_slots[0].material
    material.gp2m_instrument = "S_SAX"
    log = []
    ui.draw_instrument_pickers(MockLayout(log), material)
    drawn = [entry[1] for entry in log]
    brass = next(f for f in families.ALL if f.key == "BRASS")
    assert families.family_of("S_SAX") is brass  # the saxophone is with the brass
    assert "GP2M_MT_instrument_category" in drawn
    assert ui._family_menu_id(brass, True) in drawn  # only the brass in the second menu


def test_hovering_an_instrument_previews_it(addon, monkeypatch):
    keyboard, operators = sub("keyboard"), sub("operators")
    heard = []
    monkeypatch.setattr(keyboard, "note_on", lambda ident, *a, **k: heard.append(ident))
    keyboard._preview.update(handle=None, ident=None, time=-10.0)
    props = type("P", (), {"instrument": "S_VIOLIN"})()
    tip = operators.GP2M_OT_set_instrument.description(bpy.context, props)
    assert tip and heard == ["S_VIOLIN"]
    operators.GP2M_OT_add_instrument.description(bpy.context, props)
    assert heard == ["S_VIOLIN"]  # the same one right after: not again
    props.instrument = "SAMPLE"
    operators.GP2M_OT_set_instrument.description(bpy.context, props)
    assert heard == ["S_VIOLIN"]  # own sounds have nothing to preview


def test_deleting_a_composition_removes_its_sound(addon):
    engine = sub("engine")
    assert bpy.ops.gp2m.add_composition() == {"FINISHED"}
    obj = bpy.context.view_layer.objects.active
    name = obj.name
    scene = bpy.context.scene
    assert engine.find_strip(scene, obj) is not None
    bpy.data.objects.remove(obj, do_unlink=True)
    engine.cleanup_orphans()
    assert scene.sequence_editor.strips.get(engine.STRIP_PREFIX + name) is None


def test_duplicate_is_a_new_work_plane(comp):
    engine, handlers = sub("engine"), sub("handlers")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    engine.regenerate(comp)
    copy = comp.copy()
    copy.data = comp.data.copy()
    bpy.context.collection.objects.link(copy)
    copy.location.z += 10
    handlers._cleanup_needed[0] = True
    handlers._last_change[0] = 0.0
    handlers._tick()
    scene = bpy.context.scene
    first, second = engine.top_strip(scene, comp), engine.top_strip(scene, copy)
    assert first is not None and second is not None and first.channel != second.channel
    assert [n.pitch for n in engine.regenerate(copy).notes] == [60]


def test_same_length_regeneration_keeps_the_strip(comp):
    engine = sub("engine")
    engine.regenerate(comp)
    strip = engine.find_strip(bpy.context.scene, comp)
    name, channel = strip.name, strip.channel
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    engine.regenerate(comp)
    again = engine.find_strip(bpy.context.scene, comp)
    assert again.as_pointer() == strip.as_pointer() and again.channel == channel
    assert again.sound.use_memory_cache


def test_mute_and_instrument_volume(comp):
    engine = sub("engine")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    loud = engine.regenerate(comp)
    comp.material_slots[0].material.gp2m_volume = 0.25
    try:
        quiet = engine.regenerate(comp)
        assert quiet.notes[0].velocity < loud.notes[0].velocity
    finally:
        comp.material_slots[0].material.gp2m_volume = 1.0
    comp.gp2m.mute = True
    engine.regenerate(comp)
    assert engine.top_strip(bpy.context.scene, comp).mute


def test_filled_shape_is_a_cluster(comp):
    engine, props = sub("engine"), sub("props")
    h = comp.gp2m.row_height
    z0, z1 = row_z(comp, 60) - 0.4 * h, row_z(comp, 64) + 0.4 * h  # C4..E4
    stroke = add_stroke(comp, 0, [(1.0, z0), (2.0, z0), (2.0, z1), (1.0, z1)])
    stroke.cyclic = True
    stroke.fill_id = 1
    tonal = engine.regenerate(comp)
    assert sorted(n.pitch for n in tonal.notes) == [60, 61, 62, 63, 64]
    props.find_layer_settings(comp.data, "Livello 1").fill_mode = "NOISE"
    noise = engine.regenerate(comp)
    assert noise.voice_count == 1 and np.abs(noise.audio).max() > 0.01


def test_harmony_and_finished_sound(comp):
    engine, props = sub("engine"), sub("props")
    comp.gp2m.scale = "MAJOR"
    add_stroke(comp, 0, [(1.0, row_z(comp, 60)), (2.0, row_z(comp, 60))], radius=0.3)
    plain = engine.regenerate(comp)
    assert [n.pitch for n in plain.notes] == [60]
    props.find_layer_settings(comp.data, "Livello 1").harmony = "TRIAD"
    chord = engine.regenerate(comp)
    assert sorted(n.pitch for n in chord.notes) == [60, 64, 67]
    assert comp.gp2m.use_master and np.abs(chord.audio).max() <= 0.9
    comp.gp2m.use_master = False
    assert engine.regenerate(comp).key != chord.key


def test_removing_an_instrument_keeps_the_others_on_their_strokes(comp):
    """Blender already shifts the strokes of the following slots when a slot goes."""
    operators = sub("operators")
    mats = comp.data.materials
    later = add_stroke(comp, 0, line(comp, 0.5, 1.0, 60), material_index=3)
    removed = add_stroke(comp, 0, line(comp, 1.5, 2.0, 60), material_index=1)
    instrument = mats[3].gp2m_instrument
    operators.remove_material_slot(comp, 1)
    drawing = sub("board").user_layers(comp.data)[0].frames[0].drawing
    strokes = list(drawing.strokes)
    assert mats[strokes[-2].material_index].gp2m_instrument == instrument
    assert strokes[-1].material_index == 0
    del later, removed


def test_instrument_and_layer_list_operators(comp):
    board = sub("board")
    before = len(comp.material_slots)
    bpy.ops.gp2m.remove_instrument()
    assert len(comp.material_slots) == before - 1
    assert bpy.ops.gp2m.add_instrument(instrument="SINE") == {"FINISHED"}
    assert comp.material_slots[comp.active_material_index].material.gp2m_instrument == "SINE"
    # Instruments stay before the board materials.
    flags = [board.is_board_material(slot.material) for slot in comp.material_slots]
    assert flags == sorted(flags)
    assert bpy.ops.gp2m.add_layer() == {"FINISHED"}
    assert comp.data.layers[-1].name == board.HEAD_LAYER  # playhead stays on top
    assert comp.data.layers.active.name == "Livello 4"
    assert bpy.ops.gp2m.move_layer(direction="UP") == {"CANCELLED"}  # never above the head
    assert bpy.ops.gp2m.move_layer(direction="DOWN") == {"FINISHED"}
    assert bpy.ops.gp2m.remove_layer() == {"FINISHED"}
    assert [l.name for l in board.user_layers(comp.data)] == ["Livello 1", "Livello 2",
                                                              "Livello 3"]


def test_change_instrument_keeps_strokes(comp):
    engine, board = sub("engine"), sub("board")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60), material_index=0)
    material = comp.material_slots[0].material
    before = material.gp2m_instrument
    target = "BELL" if before != "BELL" else "PLUCK"
    first = engine.regenerate(comp)
    assert bpy.ops.gp2m.set_instrument(instrument=target, index=0) == {"FINISHED"}
    assert material.gp2m_instrument == target
    inst = sub("synth").INSTRUMENT_BY_ID[target]
    assert board.material_label(material) == inst.label
    assert tuple(round(c, 3) for c in material.grease_pencil.color[:3]) == \
        tuple(round(c, 3) for c in inst.color[:3])
    second = engine.regenerate(comp)
    assert [n.pitch for n in second.notes] == [n.pitch for n in first.notes] == [60]
    assert second.key != first.key
    # A colour chosen by hand stays.
    material.grease_pencil.color = (0.1, 0.9, 0.1, 1.0)
    bpy.ops.gp2m.set_instrument(instrument="SINE", index=0)
    assert material.gp2m_instrument == "SINE"
    assert round(material.grease_pencil.color[1], 3) == 0.9
    assert sub("ui").layer_instrument_slot(comp, "Livello 1") == 0


def test_layer_list_mute_and_solo(comp):
    engine, props, board = sub("engine"), sub("props"), sub("board")
    gp = comp.data
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60), material_index=0)
    add_stroke(comp, 1, line(comp, 3.0, 4.0, 64), material_index=3)
    assert len(engine.regenerate(comp).notes) == 2
    one, two = (props.find_layer_settings(gp, n) for n in ("Livello 1", "Livello 2"))
    layers = {l.name: l for l in board.user_layers(gp)}
    # Mute: visible, silent.
    one.mute = True
    assert [n.pitch for n in engine.regenerate(comp).notes] == [64]
    assert not layers["Livello 1"].hide
    one.mute = False
    # Solo: the others are silent and dimmed to 10%, then restored.
    layers["Livello 1"].opacity = 0.8
    two.solo = True
    assert [n.pitch for n in engine.regenerate(comp).notes] == [64]
    assert abs(layers["Livello 1"].opacity - props.SOLO_OPACITY) < 1e-6
    assert abs(layers["Livello 2"].opacity - 1.0) < 1e-6
    assert abs(props.layer_volume(gp, layers["Livello 1"]) - 0.8) < 1e-6
    two.solo = False
    assert abs(layers["Livello 1"].opacity - 0.8) < 1e-6
    assert len(engine.regenerate(comp).notes) == 2
    # The list's active index follows the active layer, both ways.
    index = [item.name for item in gp.gp2m_layers].index("Livello 2")
    gp.gp2m_layer_index = index
    assert gp.layers.active.name == "Livello 2"
    assert gp.gp2m_layer_index == index
    # Top layer first, like Blender's list.
    flags, order = sub("ui").GP2M_UL_layers.filter_items(
        type("L", (), {"bitflag_filter_item": 1})(), bpy.context, gp, "gp2m_layers")
    shown = sorted((o, item.name) for o, item, f in zip(order, gp.gp2m_layers, flags) if f)
    assert [name for _o, name in shown] == [l.name for l in reversed(board.user_layers(gp))]


def test_preview_range_darkens_the_grid_only(comp):
    engine, board = sub("engine"), sub("board")
    scene = bpy.context.scene
    add_stroke(comp, 0, line(comp, 0.5, 3.5, 60))
    sound = engine.regenerate(comp).key
    shade = _grid(comp).layers.get(board.SHADE_LAYER)
    assert shade is not None and board.is_board_layer(shade)
    assert len(shade.frames[0].drawing.strokes) == 0
    fps = scene.render.fps / scene.render.fps_base
    s = comp.gp2m
    scene.use_preview_range = True
    scene.frame_preview_start = scene.frame_start + int(round(1.0 * fps))
    scene.frame_preview_end = scene.frame_start + int(round(2.0 * fps)) - 1
    try:
        assert board.update_preview_shade(comp, scene)
        drawing = shade.frames[0].drawing
        assert len(drawing.strokes) == 2
        xs = sorted(round(p.position.x / s.seconds_width, 2)
                    for stroke in drawing.strokes for p in stroke.points)
        assert xs[0] == 0.0 and xs[-1] == round(s.length, 2)
        assert 1.0 in xs and 2.0 in xs
        assert not board.update_preview_shade(comp, scene)  # nothing changed
        assert engine.regenerate(comp).key == sound  # the music is the same
        # A rebuilt board keeps the shading.
        board.rebuild(comp, scene)
        shade = _grid(comp).layers.get(board.SHADE_LAYER)
        assert len(shade.frames[0].drawing.strokes) == 2
        assert board.board_materials_ok(comp)
    finally:
        scene.use_preview_range = False
    assert board.update_preview_shade(comp, scene)
    assert len(_grid(comp).layers.get(board.SHADE_LAYER).frames[0].drawing.strokes) == 0


def test_use_preview_button_darkens_the_board_at_once(comp):
    """Use Preview Range only redraws the Timeline (no depsgraph update): a message bus
    subscription asks for the shade at once."""
    board, handlers = sub("board"), sub("handlers")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    scene.frame_preview_start = scene.frame_start + int(round(1.0 * fps))
    scene.frame_preview_end = scene.frame_start + int(round(2.0 * fps)) - 1
    handlers._on_preview_range()
    handlers._shade_tick()
    scene.use_preview_range = True
    try:
        handlers._on_preview_range()  # what the message bus calls
        assert scene.name in handlers._shade_scenes
        handlers._shade_tick()
        shade = _grid(comp).layers.get(board.SHADE_LAYER)
        assert len(shade.frames[0].drawing.strokes) >= 1
    finally:
        scene.use_preview_range = False
    handlers._on_preview_range()
    handlers._shade_tick()
    assert len(_grid(comp).layers.get(board.SHADE_LAYER).frames[0].drawing.strokes) == 0


def _text_strokes(comp, layer_name, material):
    gp = _grid(comp)
    names = [m.name for m in gp.materials]
    drawing = gp.layers.get(layer_name).frames[0].drawing
    return [stroke for stroke in drawing.strokes
            if names[stroke.material_index] == material]


def test_board_texts_are_filled_strokes_of_the_grid(comp):
    """Name, frame number and key names are part of the board (they show in renders):
    each text is one fill with its holes, in Blender's font."""
    board, handlers = sub("board"), sub("handlers")
    scene = bpy.context.scene
    assert board.has_texts(comp)
    name = _text_strokes(comp, board.NAME_LAYER, "GP2M Nome composizione")
    assert len(name) > len(comp.name.replace(" ", ""))  # o, e... have holes
    assert all(stroke.hide_stroke and stroke.cyclic for stroke in name)
    assert len({stroke.fill_id for stroke in name}) == 1
    # The name sits on its tab, under the window.
    _x0, z0, _x1, _z1 = board.window_box(comp.gp2m)
    zs = [p.position.z for stroke in name for p in stroke.points]
    assert max(zs) < z0 and min(zs) > z0 - board.NAME_TAB_OUT * board.unit(comp.gp2m)
    # Renamed: the board writes the new name.
    old = len(name)
    comp.name = "Ninna nanna"
    assert board.update_name(comp)
    assert _grid(comp).get(board.NAME_KEY) == "Ninna nanna"
    assert len(_text_strokes(comp, board.NAME_LAYER, "GP2M Nome composizione")) != old
    assert not board.update_name(comp)
    # The frame number follows the frame (also while rendering: frame_change_pre).
    assert handlers.on_frame_change in bpy.app.handlers.frame_change_pre
    scene.frame_set(7)
    assert _grid(comp).get(board.CURSOR_KEY) == "7"
    one = len(_text_strokes(comp, board.CURSOR_LAYER, "GP2M Numero cursore"))
    scene.frame_set(1288)
    assert _grid(comp).get(board.CURSOR_KEY) == "1288"
    assert len(_text_strokes(comp, board.CURSOR_LAYER, "GP2M Numero cursore")) > one
    assert board.cursor_half_width("1288") > board.cursor_half_width("7")
    assert not board.update_cursor(comp, scene)  # nothing changed
    # The box moves with the playhead (driver on the layer, like the line).
    data = _grid(comp).animation_data
    assert data.drivers.find(f'layers["{board.CURSOR_LAYER}"].translation', index=0)
    scene.frame_set(scene.frame_start)
    assert board.board_materials_ok(comp)
    # Key names: one fill per name.
    comp.gp2m.key_labels = "ALL"
    board.rebuild(comp, scene)
    labels = _text_strokes(comp, "GP2M Etichette", "GP2M Etichetta tasti")
    assert labels and all(stroke.hide_stroke for stroke in labels)
    assert len({stroke.fill_id for stroke in labels}) == sum(
        1 for midi in range(comp.gp2m.low_note, comp.gp2m.low_note + board.span(comp.gp2m) + 1)
        if not sub("music").is_black(midi))
    comp.gp2m.key_labels = "C"
    board.rebuild(comp, scene)


def test_board_of_0_0_37_gets_its_texts(comp):
    board = sub("board")
    gp = _grid(comp)
    gp.layers.remove(gp.layers.get(board.NAME_LAYER))
    assert not board.has_texts(comp)
    board.rebuild(comp)
    assert board.has_texts(comp)


def test_playhead_width_while_drawing_needs_no_data_block_writes(addon, monkeypatch):
    """Gizmos refresh while Blender draws, where writing to a data-block raises:
    the frame number's width is estimated, then laid out by a timer (0.0.42 filled
    the console with "Writing to ID classes in this context is not allowed")."""
    fonttext, board = sub("fonttext"), sub("board")
    real = fonttext._Helper.contours

    def refused(self, text):
        raise AttributeError("Writing to ID classes in this context is not allowed")

    monkeypatch.setattr(fonttext, "_chars", {})
    monkeypatch.setattr(fonttext, "_metrics", {})
    monkeypatch.setattr(fonttext._Helper, "contours", refused)
    curves = len(bpy.data.curves)
    estimate = 4 * fonttext.FALLBACK_ADVANCE * board.CURSOR_TEXT / 2.0 + 10.0
    assert board.cursor_half_width("1288") == pytest.approx(estimate)
    assert fonttext.metrics() == fonttext.FALLBACK_METRICS
    assert not fonttext._chars and not fonttext._metrics
    assert bpy.app.timers.is_registered(fonttext.warm_up)
    assert len(bpy.data.curves) == curves  # the helper did not stay behind
    # Out of the draw, the timer lays the digits out.
    monkeypatch.setattr(fonttext._Helper, "contours", real)
    assert fonttext.warm_up() is None
    assert set(fonttext.DIGITS) <= set(fonttext._chars) and fonttext._metrics
    assert board.cursor_half_width("1288") > board.cursor_half_width("7")
    fonttext.unregister()
    assert not bpy.app.timers.is_registered(fonttext.warm_up)


def test_layer_list_indents_with_empty_icons(addon):
    ui = sub("ui")
    icons = []

    class Row:
        def label(self, text="", icon="NONE"):
            icons.append(icon)

    ui._indent(Row(), 2)
    assert icons == ["BLANK1"] * (2 * ui.INDENT_ICONS)


def _fresh(addon):
    assert bpy.ops.gp2m.add_composition() == {"FINISHED"}
    return bpy.context.view_layer.objects.active


def test_compositions_have_their_own_instruments(comp):
    board = sub("board")
    other = _fresh(None)
    mine = {slot.material.name for slot in comp.material_slots}
    theirs = {slot.material.name for slot in other.material_slots
              if not board.is_board_material(slot.material)}
    assert not (mine & theirs)  # muting/volume in one never touches the other
    assert board.material_label(other.material_slots[0].material) == "Flauto (synth)"


def test_duplicates_become_independent(comp):
    board = sub("board")
    linked = comp.copy()  # like Alt+D: same data and materials
    bpy.context.collection.objects.link(linked)
    assert linked.data == comp.data
    changed = board.make_independent([comp, linked])
    assert linked in changed and linked.data != comp.data
    mats = lambda o: {s.material.name for s in o.material_slots
                      if not board.is_board_material(s.material)}
    assert not (mats(comp) & mats(linked))


def test_play_modes(comp):
    engine = sub("engine")
    scene = bpy.context.scene
    for obj in engine.scene_compositions(scene):
        if obj != comp:
            bpy.data.objects.remove(obj, do_unlink=True)
    engine.cleanup_orphans()
    second = _fresh(None)
    second.gp2m.length = 4.0
    engine.regenerate(second)
    fps = scene.render.fps / scene.render.fps_base
    play = scene.gp2m_play
    first = engine.scene_compositions(scene)[0]
    other = engine.scene_compositions(scene)[1]

    play.mode = "TOGETHER"
    engine.arrange(scene)
    strips = [engine.find_strip(scene, o) for o in (first, other)]
    assert all(s.content_start == scene.frame_start and not s.mute for s in strips)
    assert scene.frame_end - scene.frame_start + 1 == round(8 * fps)

    play.mode = "SEQUENCE"
    engine.arrange(scene)
    lengths = [round(o.gp2m.length * fps) for o in (first, other)]
    assert engine.find_strip(scene, other).content_start == scene.frame_start + lengths[0]
    assert scene.frame_end - scene.frame_start + 1 == sum(lengths)
    curve = other.data.animation_data.drivers.find(
        f'layers["{sub("board").HEAD_LAYER}"].translation', index=0)
    assert f"- {lengths[0]})" in curve.driver.expression

    play.mode = "SOLO"
    bpy.context.view_layer.objects.active = other
    engine.arrange(scene)
    assert engine.top_strip(scene, first).mute and not engine.top_strip(scene, other).mute
    assert scene.frame_end - scene.frame_start + 1 == round(other.gp2m.length * fps)
    play.mode = "TOGETHER"
    engine.arrange(scene)


def test_object_scale_changes_length_and_octaves(comp):
    handlers, board = sub("handlers"), sub("board")
    stroke = add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    before = [tuple(p.position) for p in stroke.points]
    comp.scale = (2.0, 1.0, 5.0 / 3.0)
    assert handlers.apply_scale(comp)
    assert tuple(comp.scale) == (1.0, 1.0, 1.0)
    assert comp.gp2m.length == pytest.approx(16.0) and comp.gp2m.octaves == 5
    after = [tuple(p.position) for p in board.user_layers(comp.data)[0].frames[0].drawing.strokes[0].points]
    assert after == before  # the strokes are not stretched


def test_timeline_sources(comp):
    engine, timeline = sub("engine"), sub("timeline")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    engine.regenerate(comp)
    settings = bpy.context.scene.gp2m_timeline
    assert settings.source == "EVERYTHING"  # the default
    for source in ("EVERYTHING", "ACTIVE", "ALL", "VSE_MIX", "VSE_CHANNEL"):
        settings.source = source
        settings.channel = engine.top_strip(bpy.context.scene, comp).channel
        audio, composed, items = timeline.collect(bpy.context, settings)
        segments = audio + composed
        assert segments, source
        assert any(len(s["peaks"]) and s["peaks"].max() > 0 for s in segments)
        assert bool(items) == (source in ("EVERYTHING", "ACTIVE", "ALL"))
        # The composition's own strip is not counted twice next to its notes.
        assert not audio if source in ("EVERYTHING", "ACTIVE", "ALL") else not composed
    settings.source = "SPEAKERS"
    assert timeline.collect(bpy.context, settings) == ([], [], [])
    settings.source = "EVERYTHING"


def _tone_file(path, seconds=2.0, rate=22050):
    t = np.arange(int(seconds * rate)) / rate
    data = (np.sin(2 * np.pi * 330 * t) * 0.5 * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(data.tobytes())
    return path


def test_timeline_shows_plain_audio_with_the_compositions(comp, tmp_path):
    """Any sound strip (channel 1 included, not a composition) is drawn next to
    the compositions, even when it is packed in the .blend file."""
    engine, timeline = sub("engine"), sub("timeline")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    engine.regenerate(comp)
    scene = bpy.context.scene
    path = _tone_file(tmp_path / "voice.wav")
    strip = scene.sequence_editor.strips.new_sound("Voce", str(path), 1, scene.frame_start)
    try:
        assert strip.channel == 1
        settings = scene.gp2m_timeline
        settings.source = "EVERYTHING"
        audio, composed, items = timeline.collect(bpy.context, settings)
        assert len(audio) == 1 and audio[0]["peaks"].max() > 0.4
        assert composed and items
        settings.source = "VSE_CHANNEL"
        settings.channel = 1
        on_one = timeline.collect(bpy.context, settings)[0]
        assert any(abs(seg["peaks"].max() - 0.5) < 0.01 for seg in on_one)
        strip.sound.pack()
        os.remove(path)
        settings.source = "EVERYTHING"
        audio, _composed, _items = timeline.collect(bpy.context, settings)
        assert len(audio) == 1 and audio[0]["peaks"].max() > 0.4
        strip.mute = True
        assert timeline.collect(bpy.context, settings)[0] == []
    finally:
        sound = strip.sound
        scene.sequence_editor.strips.remove(strip)
        bpy.data.sounds.remove(sound)
        scene.gp2m_timeline.source = "EVERYTHING"


def test_timeline_header_and_popover_draw(comp):
    timeline = sub("timeline")
    log = []
    timeline.GP2M_PT_timeline.draw(_Drawer(log), bpy.context)
    timeline.draw_header_button(_Drawer(log), bpy.context)
    drawn = {entry[1] for entry in log}
    assert {"source", "wave_style", "show_notes", "show_optical", "enabled",
            "audio_color", "wave_color"} <= drawn



class _FakeView2D:
    def __init__(self, frames_per_pixel=0.5):
        self.fpp = frames_per_pixel

    def view_to_region(self, x, _y, clip=True):
        return (x / self.fpp, 0)

    def region_to_view(self, x, _y):
        return (x * self.fpp, 0.0)


class _FakeRegion:
    type = "WINDOW"

    def __init__(self, width, height):
        self.width, self.height = width, height
        self.view2d = _FakeView2D()

    def as_pointer(self):
        return id(self)


class _FakeContext:
    def __init__(self, region):
        self.scene = bpy.context.scene
        self.region = region
        self.active_object = bpy.context.view_layer.objects.active


@pytest.mark.parametrize("region", [None, _FakeRegion(800, 0), _FakeRegion(800, 6),
                                    _FakeRegion(0, 200), _FakeRegion(4, 200)])
def test_timeline_overlay_without_room_does_no_work(comp, monkeypatch, region):
    """No Timeline region, or a Timeline collapsed to a thin bar (or squeezed
    sideways): the overlay returns at once, without collecting any sound."""
    timeline = sub("timeline")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    sub("engine").regenerate(comp)
    calls = []
    monkeypatch.setattr(timeline, "collect", lambda *a: calls.append(a) or ([], [], []))
    assert timeline.draw_overlay(_FakeContext(region)) is None
    assert not calls
    timeline._draw()  # the real handler, in background (no region): no error


def test_timeline_overlay_collects_once_until_something_changes(comp, monkeypatch):
    timeline = sub("timeline")
    calls = []
    monkeypatch.setattr(timeline, "collect", lambda *a: calls.append(a) or ([], [], []))
    timeline.invalidate()
    region = _FakeRegion(800, 120)
    for _ in range(5):  # every frame of the playback
        assert timeline.draw_overlay(_FakeContext(region)) == 0
    assert len(calls) == 1
    timeline.tag_redraw()  # a new sound (regenerate, arrange, settings)
    timeline.draw_overlay(_FakeContext(region))
    assert len(calls) == 2
    bpy.context.view_layer.update()
    comp.location.x += 1.0
    bpy.context.view_layer.update()  # any depsgraph change (strips, sounds...)
    timeline.draw_overlay(_FakeContext(region))
    assert len(calls) == 3


def test_resume_playback_and_popups_without_windows(comp):
    """Background mode has no window, screen or Timeline: nothing breaks."""
    handlers, operators = sub("handlers"), sub("operators")
    assert handlers._resume_playback() is None
    handlers._popup_queue.append(comp.name)
    handlers._show_popups()
    assert not handlers._popup_queue
    operators.frame_view(bpy.context, comp)  # no screen: nothing to frame
    assert sub("engine").scene_of(comp) == bpy.context.scene
    sub("timeline").tag_redraw()


def test_keyboard_header_without_an_editor(comp):
    """Started with no editor (or from one that was closed meanwhile), the
    keyboard player neither fails nor writes in another editor's header."""
    keyboard = sub("keyboard")

    class Op:
        recording = False
        midi = None
        base = 60
        area_pointer = 0
        _area = keyboard.GP2M_OT_play_keyboard._area

    op = Op()
    assert op._area(bpy.context) is None
    keyboard.GP2M_OT_play_keyboard._header(op, bpy.context)
    op.area_pointer = 12345  # an editor that no longer exists
    assert op._area(bpy.context) is None


def test_array_modifier_leaves_the_board_alone(comp):
    board, handlers = sub("board"), sub("handlers")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    keys = len(_grid(comp).layers.get("GP2M Tasti").frames[0].drawing.strokes)
    array = comp.modifiers.new("Array", "GREASE_PENCIL_ARRAY")
    array.count = 3
    handlers._dirty.add(comp.name)
    handlers.flush()  # what the timer does after a modifier is added
    assert array.use_layer_pass_filter and array.invert_layer_pass_filter
    evaluated = comp.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    assert len(evaluated.layers[board.HEAD_LAYER].current_frame().drawing.strokes) == 1
    assert len(_grid(comp).layers["GP2M Tasti"].frames[0].drawing.strokes) == keys
    user = board.user_layers(evaluated)[0]
    assert len(user.current_frame().drawing.strokes) == 3


def test_sequencer_channels_auto_and_manual(comp):
    engine = sub("engine")
    scene = bpy.context.scene
    other = _fresh(None)
    assert comp.gp2m.channel > 0 and other.gp2m.channel > 0
    assert comp.gp2m.channel != other.gp2m.channel
    used = {strip.channel for strip in scene.sequence_editor.strips_all
            if strip not in engine.composition_strips(scene, other)}
    free = engine._block_from(1, engine._channel_count(scene, other), used)
    other.gp2m.channel = free  # a free block chosen by hand is kept
    engine.arrange(scene)
    assert engine.top_strip(scene, other).channel == free
    copy = other.copy()  # Shift+D copies the channel too
    copy.data = other.data.copy()
    bpy.context.collection.objects.link(copy)
    engine.resolve_channels(scene)
    assert copy.gp2m.channel != other.gp2m.channel


def test_new_composition_goes_above_clips_and_compositions(comp):
    """A new composition is a new level of the timeline: above every composition,
    skipping channels with clips; a clip added later on its channel pushes it up."""
    engine = sub("engine")
    scene = bpy.context.scene
    editor = scene.sequence_editor
    channel = 1  # the other tests leave compositions all over the channels
    for obj in engine.scene_compositions(scene):
        obj.gp2m.channel = channel
        channel += engine._channel_count(scene, obj)
    engine.arrange(scene)
    top = max(o.gp2m.channel + engine._channel_count(scene, o) - 1
              for o in engine.scene_compositions(scene) if o.gp2m.channel)
    clip = editor.strips.new_effect("Clip video", "COLOR", top + 1, frame_start=1,
                                    length=10)
    try:
        other = _fresh(None)
        base = other.gp2m.channel
        assert base == top + 2
        assert engine.top_strip(scene, other).channel == base
        assert clip.channel == top + 1 and clip.channel != base
        # A clip added later on its channel (after the sound, so Blender lets it
        # there): the composition moves up, the clip stays.
        later = editor.strips.new_effect("Clip dopo", "COLOR", base, frame_start=5000,
                                         length=10)
        engine.arrange(scene)
        assert later.channel == base and other.gp2m.channel > base
        channel = engine.top_strip(scene, other).channel
        assert channel == other.gp2m.channel and channel not in (later.channel, clip.channel)
        editor.strips.remove(later)
    finally:
        editor.strips.remove(clip)


def test_new_compositions_use_the_preferences(addon):
    preferences = bpy.context.preferences.addons[MODULE].preferences
    preferences.new_bpm = 90.0
    preferences.new_octaves = 2
    preferences.new_layers = 2
    preferences.new_instruments = "ESSENTIAL"
    try:
        obj = _fresh(None)
        board = sub("board")
        assert obj.gp2m.bpm == 90.0 and obj.gp2m.octaves == 2
        assert len(board.user_layers(obj.data)) == 2
        idents = [s.material.gp2m_instrument for s in obj.material_slots
                  if not board.is_board_material(s.material)]
        assert idents == ["SINE", "SQUARE", "SAW", "STRINGS", "PLUCK", "KICK", "SNARE", "HIHAT"]
    finally:
        preferences.new_bpm = 120.0
        preferences.new_octaves = 3
        preferences.new_layers = 3
        preferences.new_instruments = "ALL"


def test_scale_is_never_compounded(comp):
    handlers = sub("handlers")
    handlers._scale_base[comp.name] = (8.0, 3)
    comp.scale = (2.0, 1.0, 1.0)
    assert handlers.apply_scale(comp)
    assert comp.gp2m.length == pytest.approx(16.0)
    # A second, late update of the same gesture must not double it again.
    handlers._scale_base[comp.name] = (8.0, 3)
    comp.scale = (2.0, 1.0, 1.0)
    handlers.apply_scale(comp)
    assert comp.gp2m.length == pytest.approx(16.0)


def test_scale_waits_until_the_gesture_settles(comp):
    handlers = sub("handlers")
    comp.scale = (1.5, 1.0, 1.0)
    handlers._scaled.add(comp.name)
    assert handlers._scale_pending() is not None  # first sight: wait
    assert handlers._scale_pending() is not None  # still within the settle time
    handlers._scale_seen[comp.name] = (handlers._scale_of(comp), 0.0)  # long ago
    assert handlers._scale_pending() is None
    assert tuple(comp.scale) == (1.0, 1.0, 1.0) and comp.gp2m.length == pytest.approx(12.0)


def test_volume_feedback_thickness(comp):
    feedback, engine = sub("feedback"), sub("engine")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    comp.gp2m.use_modifiers = True
    full = engine.regenerate(comp).notes[0].velocity
    material = comp.material_slots[0].material
    material.gp2m_volume = 0.5  # update callback adds the Thickness modifier
    modifier = comp.modifiers.get(feedback.MODIFIER_PREFIX + material.name)
    assert modifier is not None and modifier.thickness_factor == pytest.approx(0.5)
    bpy.context.view_layer.update()
    half = engine.regenerate(comp).notes[0].velocity
    # The modifier is only visual: volume is counted once, not twice.
    assert half == pytest.approx(full * 0.5, abs=2)
    material.gp2m_volume = 1.0
    assert comp.modifiers.get(feedback.MODIFIER_PREFIX + material.name) is None
    assert not sub("reader").has_unsupported_stack(comp)


def test_midi_import_creates_layers_and_instruments(addon, tmp_path):
    midi = sub("midi")
    notes = [sub("interpret").MidiNote(0.5 * i, 0.5 * i + 0.4, 60 + i, 100) for i in range(8)]
    kicks = [sub("interpret").MidiNote(float(i), float(i) + 0.1, 36, 110) for i in range(4)]
    path = tmp_path / "song.mid"
    midi.write_midi(str(path), [{"name": "Archi", "program": 48, "notes": notes},
                                {"name": "Batteria", "program": -1, "notes": kicks}], 100)
    comp, count = sub("midi_import").import_midi(bpy.context, str(path))
    board = sub("board")
    assert count == 12
    assert [l.name for l in board.user_layers(comp.data)] == ["Archi", "Batteria"]
    assert comp.gp2m.bpm == pytest.approx(100.0, abs=0.01) and comp.gp2m.length == 4.0
    result = sub("engine").regenerate(comp)
    # GM 48 (string ensemble): the recorded strings of the web app.
    assert sorted(n.pitch for n in result.notes if n.instrument == "S_STRINGS") == list(
        range(60, 68))
    assert sum(1 for n in result.notes if n.instrument == "KICK") == 4


def test_keyboard_recording_and_notes(comp):
    keyboard, engine = sub("keyboard"), sub("engine")
    scene = bpy.context.scene
    assert keyboard.record_stroke(comp, scene, 64, 1.0, 1.5, 0) == 1
    result = engine.regenerate(comp)
    assert [(n.pitch, round(n.start, 2)) for n in result.notes] == [(64, 1.0)]
    assert keyboard.KEYMAP["A"] == 0 and keyboard.KEYMAP["K"] == 12
    buffer = keyboard.note_buffer("SINE", 69)
    assert buffer.shape[1] == 2 and np.abs(buffer).max() > 0.1
    assert keyboard.composition_seconds(comp, scene, scene.frame_start) == 0.0


def test_a_held_note_goes_round_for_as_long_as_it_is_held(comp):
    keyboard = sub("keyboard")
    for ident, pitch in (("S_STRINGS_TREM", 67), ("S_VIOLIN", 67), ("S_TROMBONE", 34),
                         ("SAW", 67), ("PAD", 67), ("AMB_PINK", 67)):
        assert keyboard.endless(ident), ident
        start, loop = keyboard.held_parts(ident, pitch)
        sound = np.concatenate([start, loop, loop, loop])[:, 0]
        steps = np.abs(np.diff(sound))
        for k in range(3):  # no click where a round meets the next
            assert steps[len(start) + k * len(loop) - 1] <= steps[len(start) // 2:].max()
        level = [float(np.sqrt(np.mean(part ** 2)))
                 for part in np.array_split(sound[len(start) // 2:], 16)]
        assert min(level) > 0.4 * max(level) > 0.004, (ident, level)
    for ident in ("S_PIANO", "PLUCK", "S_GONG", "KICK", "AMB_RISER"):
        assert not keyboard.endless(ident), ident


def test_blank_keyframe_is_a_silent_section(comp):
    """Blender 5.3 has no frame durations: a pause is a blank keyframe (empty drawing)."""
    engine = sub("engine")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    start = scene.frame_start
    comp.gp2m.length = 2.0
    add_stroke(comp, 0, line(comp, 0.5, 1.0, 60))
    layer = sub("board").user_layers(comp.data)[0]
    layer.frames.new(start + round(4 * fps))  # what "Insert Blank Frame" makes
    add_stroke(comp, 0, line(comp, 0.5, 1.0, 67), frame=start + round(6 * fps))
    comp.gp2m.use_sections = True
    result = engine.regenerate(comp)
    assert result.sections == (0.0, 4.0, 6.0)
    assert [(n.pitch, round(n.start, 2)) for n in result.notes] == [
        (60, 0.5), (60, 2.5), (67, 6.5)]  # nothing between 4 and 6 s


def test_playhead_follows_many_keyframe_sections(comp):
    """Blender keeps 255 characters of a driver's expression: with many sections the
    playhead (and the box over the grid) still restarts at each one."""
    engine, board = sub("engine"), sub("board")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    start = scene.frame_start
    comp.gp2m.length = 2.0
    begins = [0.0, 3.0, 4.0, 6.0, 7.0, 9.0, 10.0, 12.0]
    for index, begin in enumerate(begins):
        add_stroke(comp, 0, line(comp, 0.5, 1.0, 60 + index), frame=start + round(begin * fps))
    comp.gp2m.use_sections = True
    result = engine.regenerate(comp)
    assert result.sections == tuple(begins)
    head = comp.data.animation_data.drivers.find(
        f'layers["{board.HEAD_LAYER}"].translation', index=0)
    assert head.driver.is_valid and len(head.driver.expression) < 256
    grid = board.grid_object(comp)
    width = comp.gp2m.seconds_width
    box_offset = board.local_offset(comp.gp2m)[0]

    def at(seconds):
        scene.frame_set(start + round(seconds * fps))
        depsgraph = bpy.context.evaluated_depsgraph_get()
        x = comp.evaluated_get(depsgraph).data.layers[board.HEAD_LAYER].translation[0]
        box = grid.evaluated_get(depsgraph).data.layers[board.CURSOR_LAYER].translation[0]
        return x / width, (box - box_offset) / width

    for seconds, expected in ((1.0, 1.0), (2.5, 0.5), (3.5, 0.5), (4.5, 0.5), (5.5, 1.5),
                              (6.25, 0.25), (9.5, 0.5), (12.5, 0.5), (15.0, 1.0)):
        assert at(seconds) == pytest.approx((expected, expected), abs=0.05), seconds
    scene.frame_set(start)

    comp.gp2m.use_sections = False  # back to one loop: the extra driver goes away
    engine.regenerate(comp)
    assert board.SECTION_PROP not in comp.data
    assert head.driver.is_valid and "sec" not in head.driver.variables


def test_keyframe_sections(comp):
    """Every keyframe starts a section that loops its drawing until the next one."""
    engine, board, keyboard = sub("engine"), sub("board"), sub("keyboard")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    start = scene.frame_start
    comp.gp2m.length = 2.0
    add_stroke(comp, 0, line(comp, 0.5, 1.0, 60))
    add_stroke(comp, 0, line(comp, 0.5, 1.0, 64), frame=start + round(5 * fps))
    result = engine.regenerate(comp)
    assert [n.pitch for n in result.notes] == [60]  # off: only the first keyframe
    assert engine.state(comp)["stats"]["multi_keyframes"] == ["Livello 1"]

    comp.gp2m.use_sections = True
    result = engine.regenerate(comp)
    assert result.sections == (0.0, 5.0) and result.duration == pytest.approx(7.0)
    assert [(n.pitch, round(n.start, 2)) for n in result.notes] == [
        (60, 0.5), (60, 2.5), (60, 4.5), (64, 5.5)]
    assert len(result.audio) == round(7.0 * result.sample_rate)
    strip = engine.find_strip(scene, comp)
    assert strip.duration == round(7.0 * fps)  # the strip covers the song
    assert engine.duration(comp) == pytest.approx(7.0)

    def head_at(seconds):
        scene.frame_set(start + round(seconds * fps))
        evaluated = comp.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return evaluated.data.layers[board.HEAD_LAYER].translation[0] / comp.gp2m.seconds_width

    assert head_at(1.0) == pytest.approx(1.0, abs=0.05)
    assert head_at(3.0) == pytest.approx(1.0, abs=0.05)  # second loop of section 1
    assert head_at(5.5) == pytest.approx(0.5, abs=0.05)  # section 2 restarts the loop
    scene.frame_set(start)

    # A note played at 6 s is recorded into the drawing of the second section.
    assert keyboard.record_stroke(comp, scene, 67, 6.0, 6.5, 0) == 1
    result = engine.regenerate(comp)
    assert (67, 6.0) in [(n.pitch, round(n.start, 2)) for n in result.notes]
    assert (67, 2.0) not in [(n.pitch, round(n.start, 2)) for n in result.notes]
    comp.gp2m.use_sections = False
    engine.regenerate(comp)
    assert engine.find_strip(scene, comp).duration == round(2.0 * fps)


def test_gesture_mode_reads_drawing_time(comp):
    engine, props = sub("engine"), sub("props")
    add_stroke(comp, 0, line(comp, 1.0, 1.25, 60, n=50))
    drawing = sub("board").user_layers(comp.data)[0].frames[0].drawing
    assert drawing.attributes.get("delta_time") is None
    settings = props.find_layer_settings(comp.data, "Livello 1")
    settings.mode = "GESTURE"
    result = engine.regenerate(comp)  # no drawing time: read like "Quantizzata"
    assert [(round(n.start, 4), round(n.end, 2)) for n in result.notes] == [(1.0, 1.25)]
    attr = drawing.attributes.new("delta_time", "FLOAT", "POINT")
    attr.data.foreach_set("value", np.linspace(0.0, 1.5, 50, dtype=np.float32))
    drawing.tag_positions_changed()
    result = engine.regenerate(comp)  # drawn in 1.5 s: the note lasts 1.5 s
    assert [(round(n.start, 4), round(n.end, 2)) for n in result.notes] == [(1.0, 2.5)]


def test_midi_keyboard_plays_and_records(comp):
    """MIDI notes (velocity, sustain pedal) go through the same path as PC keys."""
    from types import SimpleNamespace
    keyboard, midi_input, engine = sub("keyboard"), sub("midi_input"), sub("engine")
    assert midi_input.rtmidi() is not None, "the bundled rtmidi2 wheel is installed"
    assert isinstance(midi_input.port_names(), list)  # no MIDI backend here: empty
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base

    methods = keyboard.GP2M_OT_play_keyboard.__dict__
    Fake = type("Fake", (), {k: methods[k] for k in
                             ("_press", "_release", "_end_note", "_poll_midi",
                              "_release_sustained")})
    op = Fake()
    op.held, op.sustained, op.sustain, op.recording, op.midi = {}, {}, False, True, None
    context = SimpleNamespace(scene=scene, screen=SimpleNamespace(is_animation_playing=True))

    def at(seconds, *events):
        scene.frame_current = scene.frame_start + round(seconds * fps)
        op._poll_midi(context, comp, [tuple(e) for e in events])

    at(1.0, [0x90, 60, 100])
    at(1.5, [0x80, 60, 0])
    at(2.0, [0x90, 64, 90], [0xB0, 64, 127])
    at(2.5, [0x90, 64, 0])  # released while the pedal is down: keeps sounding
    assert 64 in op.sustained
    at(3.0, [0xB0, 64, 0])
    assert not op.held and not op.sustained
    result = engine.regenerate(comp)
    notes = sorted((n.pitch, round(n.start, 2), round(n.end, 1))
                   for n in result.notes)
    assert notes == [(60, 1.0, 1.5), (64, 2.0, 3.0)]
    # Sostenuto sempre: no pedal, a key let go keeps sounding until it is switched off.
    p = bpy.context.preferences.addons[MODULE].preferences
    p.sustain_latch = True
    at(4.0, [0x90, 67, 90])
    at(4.2, [0x80, 67, 0])
    assert 67 in op.sustained
    p.sustain_latch = False
    op._release_sustained(context, comp)
    assert not op.sustained
    assert keyboard.velocity_volume(127) == pytest.approx(1.0)
    assert 0.15 < keyboard.velocity_volume(1) < keyboard.velocity_volume(64) < 1.0


@pytest.mark.parametrize("rate", ["44100", "48000"])
def test_sound_is_written_at_any_rate_and_length(comp, tmp_path, rate):
    """Blender's FFmpeg WAV writer fails at 48 kHz on some lengths: WAV must not use it."""
    engine = sub("engine")
    comp.gp2m.sample_rate = rate
    comp.gp2m.length = 8.0
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    assert engine.regenerate(comp, force=True) is not None
    for fmt, ext in (("WAV", ".wav"), ("MP3", ".mp3")):
        path = tmp_path / f"out{rate}{ext}"
        engine.export(comp, bpy.context.scene, str(path), fmt)
        assert path.stat().st_size > 1000


def test_new_composition_stays_in_object_mode(addon):
    _fresh(None)
    assert bpy.context.mode == "OBJECT"


def test_legato_layer_mode(comp):
    engine, props = sub("engine"), sub("props")
    add_stroke(comp, 0, [(x, row_z(comp, 60) + (x - 1.0) * 0.4) for x in np.linspace(1, 2, 60)])
    props.find_layer_settings(comp.data, "Livello 1").mode = "LEGATO"
    result = engine.regenerate(comp)
    assert result.voice_count == 1 and len(result.notes) > 1



def test_new_composition_starts_empty(addon):
    preferences = bpy.context.preferences.addons[MODULE].preferences
    preferences.new_layers, preferences.new_instruments = 1, "ONE"
    try:
        obj = _fresh(None)
        board = sub("board")
        assert [l.name for l in board.user_layers(obj.data)] == ["Livello 1"]
        own = board.layer_instruments(obj, "Livello 1")
        assert [m.gp2m_instrument for _i, m in own] == ["SINE"]
        assert not any(len(l.frames[0].drawing.strokes) for l in board.user_layers(obj.data))
    finally:
        preferences.new_layers, preferences.new_instruments = 3, "ALL"


def test_instruments_live_inside_layers(comp):
    board = sub("board")
    assert bpy.ops.gp2m.add_layer() == {"FINISHED"}
    new = comp.data.layers.active.name
    assert board.layer_instruments(comp, new) == []
    assert bpy.ops.gp2m.add_instrument(instrument="PLUCK", layer=new) == {"FINISHED"}
    own = board.layer_instruments(comp, new)
    assert [m.gp2m_instrument for _i, m in own] == ["PLUCK"]
    assert comp.active_material_index == own[0][0]  # ready to draw with it
    # Choosing a layer picks its first instrument.
    assert bpy.ops.gp2m.use_instrument(layer="Livello 1", index=-1) == {"FINISHED"}
    assert comp.data.layers.active.name == "Livello 1"
    assert comp.material_slots[comp.active_material_index].material.gp2m_layer == "Livello 1"
    # Deleting a layer removes its unused instruments.
    slots = len(comp.material_slots)
    assert bpy.ops.gp2m.remove_layer(name=new) == {"FINISHED"}
    assert len(comp.material_slots) == slots - 1


def test_renamed_layer_keeps_its_instruments(comp):
    board, props = sub("board"), sub("props")
    count = len(board.layer_instruments(comp, "Livello 1"))
    comp.data.layers["Livello 1"].name = "Melodia"
    props.ensure_layer_settings(comp.data)
    assert len(board.layer_instruments(comp, "Melodia")) == count


def test_library_instrument_from_soundfont(comp, tmp_path):
    import sf2_fixture
    engine = sub("engine")
    path = tmp_path / "test.sf2"
    sf2_fixture.write_sf2(path)
    assert bpy.ops.gp2m.add_instrument(instrument="LIBRARY", layer="Livello 1") == {"FINISHED"}
    material = comp.material_slots[comp.active_material_index].material
    material.gp2m_library_path = str(path)
    items = sub("samples").preset_items(material, bpy.context)
    assert items[0][1].endswith("Sine Test")
    material.gp2m_library_preset = items[0][0]
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 69), material_index=comp.active_material_index)
    result = engine.regenerate(comp)
    assert [n.pitch for n in result.notes] == [69]
    assert np.abs(result.audio[int(1.4 * 44100):int(1.6 * 44100)]).max() > 0.05


def test_mapping_presets(addon):
    prefs = sub("prefs")
    p = prefs.get_prefs()
    try:
        assert bpy.ops.gp2m.mapping_preset(preset="MCLAREN") == {"FINISHED"}
        assert (p.map_thickness, p.map_opacity, p.map_vertex_color) == (
            "VOLUME", "VOLUME", "BRIGHTNESS")
        assert prefs.applied_preset() == "MCLAREN"
        p.map_softness = "ATTACK"
        assert prefs.applied_preset() is None
        assert prefs.get_mapping().opacity == "VOLUME"
    finally:
        bpy.ops.gp2m.mapping_preset(preset="CLASSIC")
    assert prefs.applied_preset() == "CLASSIC"
    assert p.map_thickness == "VOLUME" and p.map_opacity == "BRIGHTNESS"


def test_stroke_color_picks_the_instrument(comp):
    """Colore -> strumento: a stroke painted with an instrument's color plays that
    instrument; unpainted strokes keep their material; the palette is set up."""
    prefs, reader = sub("prefs"), sub("reader")
    p = prefs.get_prefs()
    own = sub("board").layer_instruments(comp, "Livello 1")
    assert len(own) >= 2
    (slot_a, mat_a), (slot_b, mat_b) = own[0], own[1]
    mat_a.grease_pencil.color = (0.8, 0.05, 0.05, 1.0)
    mat_b.grease_pencil.color = (0.05, 0.2, 0.9, 1.0)
    painted = add_stroke(comp, 0, line(comp, 0.5, 1.0, 60), material_index=slot_a)
    add_stroke(comp, 0, line(comp, 2.0, 2.5, 64), material_index=slot_a)
    for point in painted.points:
        point.vertex_color = (0.1, 0.3, 1.0, 1.0)  # a light blue: the second instrument
    want_a = reader.material_instrument(mat_a)
    want_b = reader.material_instrument(mat_b)
    try:
        p.map_vertex_color = "NONE"
        layer = reader.read_composition(comp, bpy.context.scene.frame_current)[0]
        assert [s.instrument for s in layer.strokes] == [want_a, want_a]
        comp.data.layers.active = sub("board").user_layers(comp.data)[0]
        comp.active_material_index = slot_b
        assert bpy.ops.gp2m.paint_instruments() == {"FINISHED"}
        assert p.map_vertex_color == "INSTRUMENT"
        paint = bpy.context.scene.tool_settings.gpencil_paint
        assert paint.color_mode == "VERTEXCOLOR"
        assert len(paint.palette.colors) == len(own)
        assert tuple(paint.palette.colors[1].color) == pytest.approx((0.05, 0.2, 0.9), abs=1e-4)
        layer = reader.read_composition(comp, bpy.context.scene.frame_current)[0]
        assert [s.instrument for s in layer.strokes] == [want_b, want_a]
        result = sub("engine").regenerate(comp, force=True)
        assert {(n.pitch, n.instrument) for n in result.notes} == {(60, want_b), (64, want_a)}
        mat_b.grease_pencil.hide = True  # a hidden instrument silences its color too
        layer = reader.read_composition(comp, bpy.context.scene.frame_current)[0]
        assert [s.instrument for s in layer.strokes] == [want_a]
    finally:
        mat_b.grease_pencil.hide = False
        bpy.ops.gp2m.mapping_preset(preset="CLASSIC")


def test_pressing_harder_vibrates_in_blender(comp):
    p = sub("prefs").get_prefs()
    try:
        assert bpy.ops.gp2m.mapping_preset(preset="PAINTER") == {"FINISHED"}
        assert sub("prefs").get_mapping().thickness == "VOLUME_PRESS"
        stroke = add_stroke(comp, 0, line(comp, 1.0, 3.0, 69, n=60), radius=0.03)
        for k, point in enumerate(stroke.points):
            point.radius = 0.03 if k < 30 else 0.03 + 0.03 * (k - 30) / 29
        result = sub("engine").regenerate(comp, force=True)
        assert [n.pitch for n in result.notes] == [69]
    finally:
        bpy.ops.gp2m.mapping_preset(preset="CLASSIC")
    assert p.map_vertex_color == "NONE"


def test_scene_start_and_frame_rate_changes_follow(comp):
    """Moving the scene start or changing fps re-places strips and keyframe sections."""
    handlers, engine = sub("handlers"), sub("engine")
    scene = bpy.context.scene
    old_start, old_fps = scene.frame_start, scene.render.fps
    comp.gp2m.length = 2.0
    add_stroke(comp, 0, line(comp, 0.5, 1.0, 60))
    add_stroke(comp, 0, line(comp, 0.5, 1.0, 64), frame=old_start + 48)
    comp.gp2m.use_sections = True
    engine.regenerate(comp)
    handlers._scene_timing.clear()
    bpy.context.view_layer.update()  # remembers the current timing
    try:
        scene.frame_start = old_start + 10
        scene.render.fps = 25
        bpy.context.view_layer.update()
        assert comp.name in handlers._dirty and handlers._cleanup_needed[0]
        handlers._last_change[0] = 0.0
        handlers._tick()
        strip = engine.find_strip(scene, comp)
        assert strip.content_start == scene.frame_start
        result = engine.regenerate(comp)
        # Keyframe at old_start + 48 = 38 frames after the new start, at 25 fps.
        assert result.sections == (0.0, pytest.approx(38 / 25))
    finally:
        scene.frame_start, scene.render.fps = old_start, old_fps
        bpy.context.view_layer.update()
        handlers._last_change[0] = 0.0
        handlers._tick()


def test_undo_in_draw_mode_keeps_the_board_colours(comp):
    """Draw-mode Ctrl+Z restores the drawings but not the material slots: board
    strokes must not stay on the wrong (black) materials."""
    board = sub("board")
    gp = comp.data
    board_layers = [layer for layer in gp.layers if board.is_board_layer(layer)]

    def indices():
        return [[stroke.material_index for stroke in layer.frames[0].drawing.strokes]
                for layer in board_layers]

    before = indices()
    assert board.board_materials_ok(comp)
    assert bpy.ops.gp2m.add_instrument(instrument="SINE") == {"FINISHED"}
    assert board.board_materials_ok(comp)  # adding shifts board slots and strokes
    # What paint-mode undo leaves: old drawings, new material slots.
    for layer, old in zip(board_layers, before):
        for stroke, index in zip(layer.frames[0].drawing.strokes, old):
            stroke.material_index = index
    assert not board.board_materials_ok(comp)
    board._pending.clear()
    sub("handlers").on_undo_redo()
    assert comp.name in board._pending
    board._rebuild_pending()  # normally run by a timer
    assert board.board_materials_ok(comp)


def test_sound_while_drawing_follows_the_stroke_being_drawn(comp, monkeypatch):
    draw_sound, keyboard, props = sub("draw_sound"), sub("keyboard"), sub("props")
    played = []

    class Handle:
        status = 1
        pitch = 1.0
        volume = 1.0

        def stop(self):
            self.status = 0

    def note_on(instrument, pitch, rate=44100, volume=1.0, held=False):
        played.append((instrument, pitch))
        return Handle()

    monkeypatch.setattr(keyboard, "note_on", note_on)
    monkeypatch.setattr(keyboard, "note_off", lambda handle: None)
    scene = bpy.context.scene
    layer = sub("board").user_layers(comp.data)[0]
    comp.data.layers.active = layer
    draw_sound._Live.tracker = draw_sound.Tracker()
    assert draw_sound.step(comp, scene, 0.0) is None  # first look
    # The pen goes down on E4 and moves up to G4: one note per row.
    stroke = add_stroke(comp, 0, [(0.5, row_z(comp, 64))])
    assert draw_sound.step(comp, scene, 0.01) == "start"
    drawing = layer.frames[0].drawing
    index = len(drawing.strokes) - 1
    for i, midi in enumerate((64, 65, 67), start=2):
        drawing.resize_strokes([i], indices=[index])
        stroke = drawing.strokes[index]
        stroke.points[i - 1].position = local(comp, 0.5 + 0.1 * i, row_z(comp, midi))
        stroke.points[i - 1].radius = 0.02
        assert draw_sound.step(comp, scene, 0.01 * (i + 1)) == "move"
    instrument = keyboard.instrument_of(comp)[0]
    assert [p for _i, p in played] == [64, 65, 67]  # the same row is one note
    assert {i for i, _p in played} == {instrument}
    assert draw_sound.step(comp, scene, 5.0) == "stop"
    # Optical reading: one held sound whose pitch follows the tip.
    props.find_layer_settings(comp.data, layer.name).mode = "OPTICAL"
    played.clear()
    add_stroke(comp, 0, [(2.0, row_z(comp, 60))])
    assert draw_sound.step(comp, scene, 6.0) == "start"
    index = len(drawing.strokes) - 1
    drawing.resize_strokes([2], indices=[index])
    drawing.strokes[index].points[1].position = local(comp, 2.2, row_z(comp, 62))
    assert draw_sound.step(comp, scene, 6.01) == "move"
    assert played == [(instrument, 60)]
    assert draw_sound._Live.handle.pitch == pytest.approx(2 ** (2 / 12))
    draw_sound.step(None, None, 7.0)
    assert draw_sound._tick() > 0  # the timer itself never fails (no Draw Mode here)


def test_sound_while_drawing_plays_the_top_row(comp, monkeypatch):
    """The top row of the board (e.g. C5 on one octave from C4) sounds in the render: it
    sounds while drawing too (it was cut off as one row too many)."""
    draw_sound, keyboard, board = sub("draw_sound"), sub("keyboard"), sub("board")
    played = []

    class Handle:
        status = 1
        pitch = 1.0
        volume = 1.0

        def stop(self):
            self.status = 0

    monkeypatch.setattr(keyboard, "note_on",
                        lambda instrument, pitch, rate=44100, volume=1.0, held=False:
                        played.append(pitch) or Handle())
    monkeypatch.setattr(keyboard, "note_off", lambda handle: None)
    scene = bpy.context.scene
    layer = board.user_layers(comp.data)[0]
    comp.data.layers.active = layer
    draw_sound._Live.tracker = draw_sound.Tracker()
    assert draw_sound.step(comp, scene, 0.0) is None
    top = comp.gp2m.low_note + board.span(comp.gp2m)
    add_stroke(comp, 0, [(0.5, row_z(comp, top))])
    assert draw_sound.step(comp, scene, 0.01) == "start"
    assert played == [top]
    draw_sound.step(None, None, 1.0)


def test_the_last_instrument_is_not_removed(comp):
    """Without another instrument its strokes went to a material of the board."""
    operators, board = sub("operators"), sub("board")
    mats = comp.data.materials
    while sum(not board.is_board_material(m) for m in mats) > 1:
        operators.remove_material_slot(comp, 1)
    add_stroke(comp, 0, line(comp, 0.5, 1.0, 60), material_index=0)
    comp.active_material_index = 0
    assert not bpy.ops.gp2m.remove_instrument.poll()
    assert bpy.ops.gp2m.add_instrument(instrument="SINE") == {"FINISHED"}
    assert bpy.ops.gp2m.remove_instrument.poll()


# --- Web app project (.json) ----------------------------------------------------------------

def _web_project_json():
    """A small project as the web app saves it (version 3)."""
    import base64
    import json
    tone = (np.sin(np.arange(4410) * 2 * np.pi * 440 / 44100) * 0.5 * 32767).astype("<i2")
    stroke = lambda sid, layer, inst, pts, **kw: {"id": sid, "layer": layer, "inst": inst,  # noqa: E731
                                                  "op": 1, "pts": pts, **kw}
    melody = [[b / 10, 72.5, 0.6, int(b * 60)] for b in range(0, 21)]  # 2 beats on C5
    state = {
        "name": "Dall'iPad", "bpm": 120, "bars": 2, "low": 48, "octaves": 3, "scale": "MINOR",
        "root": 2, "grid": 0.5,
        "layers": [
            {"id": "la", "name": "Melodia", "mode": "OPTICAL_LEGATO", "visible": True,
             "muted": False, "volume": 0.6, "pan": 0, "reverb": 0.4},
            {"id": "lb", "name": "Voce", "mode": "GESTURE", "visible": False, "muted": True,
             "volume": 0.9, "pan": 0, "reverb": 0},
        ],
        "strokes": [
            stroke("s1", "la", "EPIANO", melody),
            stroke("s2", "la", "GUITAR", [[4, 60.5, 0.5, 0], [5, 64.5, 0.5, 400]], brush="air"),
            stroke("s3", "la", "PAD", [[0, 55, 0.3, 0], [2, 55, 0.3, 50], [2, 58, 0.3, 90],
                                       [0, 58, 0.3, 130]], brush="fill"),
            stroke("s4", "lb", "SMP:xyz", [[1, 67.5, 0.5, 0], [3, 67.5, 0.5, 500]]),
            stroke("s5", "lb", "WAV:w1", [[6, 62.5, 0.5, 0], [7, 62.5, 0.5, 300]]),
        ],
        "beat": {"on": True, "steps": 16, "swing": 0, "volume": 0.7, "ab": False,
                 "tracks": {"KICK": {"mute": False, "p": [2, 0, 0, 0] * 8, "pB": [0] * 32},
                            "HAT": {"mute": False, "p": [0, 0, 1, 0] * 8, "pB": [0] * 32}}},
        "samples": [{"id": "SMP:xyz", "name": "La mia voce", "root": 69}],
        "waves": [{"id": "WAV:w1", "name": "Onda 1", "strokes": []}],
    }
    return json.dumps({"app": "grease-pencil-to-music-web", "version": 3, "state": state,
                       "sounds": {"SMP:xyz": base64.b64encode(tone.tobytes()).decode()}})


def test_web_project_opens_as_composition(addon, tmp_path):
    board, engine = sub("board"), sub("engine")
    path = tmp_path / "progetto.json"
    path.write_text(_web_project_json(), encoding="utf-8")
    assert bpy.ops.gp2m.import_web(filepath=str(path)) == {"FINISHED"}
    comp = bpy.context.view_layer.objects.active
    try:
        s = comp.gp2m
        assert comp.name.startswith("Dall'iPad")
        assert s.bpm == 120 and s.length == pytest.approx(4.0)  # 2 bars of 4/4 at 120
        assert (s.scale, s.root, s.time_grid) == ("MINOR", "D", "1_8")
        gp = comp.data
        names = [layer.name for layer in board.user_layers(gp)]
        assert names == ["Melodia", "Voce", "Beat"]  # the empty default layers are gone
        melodia, voce, beat = (gp.layers[n] for n in names)
        assert melodia.opacity == pytest.approx(0.6) and not melodia.hide
        assert voce.hide  # muted in the web app = hidden (not heard) in Blender
        settings = sub("props").find_layer_settings
        assert settings(gp, "Melodia").mode == "OPTICAL_LEGATO"
        assert settings(gp, "Melodia").reverb_mix == pytest.approx(0.4)
        assert settings(gp, "Voce").mode == "GESTURE"
        drawing = melodia.frames[0].drawing
        assert len(drawing.strokes) == 3
        first = drawing.strokes[0]
        # Beat 0..2 at 120 BPM = 0..1 s; pitch 72.5 = the middle of the C5 row.
        ox, oz = board.origin(s)  # the composition's coordinates -> the board's
        xs = [p.position.x + ox for p in first.points]
        assert xs[0] == pytest.approx(0.0, abs=1e-5)
        assert xs[-1] == pytest.approx(1.0 * s.seconds_width)
        assert first.points[0].position.z + oz == pytest.approx(row_z(comp, 72))
        assert first.points[0].radius == pytest.approx(0.3 * s.row_height)
        assert drawing.attributes["delta_time"].data[20].value == pytest.approx(1.2)
        mats = gp.materials
        assert mats[first.material_index].gp2m_instrument in ("EPIANO", "BELL")
        assert mats[drawing.strokes[1].material_index].gp2m_instrument == "PLUCK"
        assert drawing.strokes[1].softness == pytest.approx(0.8)  # airbrush: slow attack
        fill = drawing.strokes[2]
        assert fill.fill_id != 0 and fill.cyclic
        sample_mat = mats[voce.frames[0].drawing.strokes[0].material_index]
        assert sample_mat.gp2m_instrument == "SAMPLE"
        assert sample_mat.gp2m_sample is not None and sample_mat.gp2m_sample_root == 69
        assert sample_mat.gp2m_sample.packed_file is not None
        assert all(mats[st.material_index].gp2m_layer == "Beat"
                   for st in beat.frames[0].drawing.strokes)
        assert len(beat.frames[0].drawing.strokes) == 8 + 8  # kicks and hats on every beat, 2 bars
        assert settings(gp, "Beat").mode == "OPTICAL"
        result = engine.regenerate(comp, force=True)
        assert len(result.notes) > 20
    finally:
        engine._state.pop(comp.name, None)


def test_composition_saves_for_the_web_app(addon, tmp_path):
    import json
    web_project = sub("web_project")
    source = tmp_path / "in.json"
    source.write_text(_web_project_json(), encoding="utf-8")
    bpy.ops.gp2m.import_web(filepath=str(source))
    comp = bpy.context.view_layer.objects.active
    out = tmp_path / "out.json"
    try:
        assert bpy.ops.gp2m.export_web(filepath=str(out)) == {"FINISHED"}
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["app"] == web_project.APP_ID and data["version"] == 3
        state = data["state"]
        assert (state["bpm"], state["bars"], state["scale"], state["root"], state["grid"]) \
            == (120, 2, "MINOR", 2, 0.5)
        assert [layer["name"] for layer in state["layers"]] == ["Melodia", "Voce", "Beat"]
        assert state["layers"][0]["mode"] == "OPTICAL_LEGATO"
        assert state["layers"][1]["muted"] is True
        melody = next(st for st in state["strokes"] if st["layer"] == state["layers"][0]["id"])
        assert melody["inst"] in ("EPIANO", "BELL")
        assert melody["pts"][0][:3] == pytest.approx([0.0, 72.5, 0.6], abs=1e-3)
        assert melody["pts"][-1][0] == pytest.approx(2.0, abs=1e-3)
        assert melody["pts"][-1][3] == 1200
        brushes = {st["brush"] for st in state["strokes"]}
        assert {"fill", "air", "smooth"} <= brushes
        # The recorded sound goes back into the file.
        assert len(state["samples"]) == 1 and state["samples"][0]["root"] == 69
        sid = state["samples"][0]["id"]
        assert sid in data["sounds"] and any(st["inst"] == sid for st in state["strokes"])
        # And the file opens again.
        project = web_project.parse(out.read_text(encoding="utf-8"),
                                    set(sub("synth").INSTRUMENT_BY_ID))
        assert len(project.layers) == 3 and len(project.sounds) == 1
    finally:
        sub("engine")._state.pop(comp.name, None)


def test_composition_goes_to_and_from_a_doodle_file(addon, tmp_path):
    import zipfile
    doodle_file = sub("doodle_file")
    source = tmp_path / "in.json"
    source.write_text(_web_project_json(), encoding="utf-8")
    # the iPad's .doodle: the same project, its sound as a WAV file
    text, _ = doodle_file.read(str(source))
    ipad = tmp_path / "ipad.doodle"
    doodle_file.write(str(ipad), text)
    assert bpy.ops.gp2m.import_web(filepath=str(ipad)) == {"FINISHED"}
    comp = bpy.context.view_layer.objects.active
    out = tmp_path / "out.doodle"
    try:
        gp = comp.data
        voce = gp.layers["Voce"]
        sample_mat = gp.materials[voce.frames[0].drawing.strokes[0].material_index]
        assert sample_mat.gp2m_instrument == "SAMPLE" and sample_mat.gp2m_sample is not None
        assert bpy.ops.gp2m.export_doodle(filepath=str(out)) == {"FINISHED"}
        with zipfile.ZipFile(out) as zf:
            names = zf.namelist()
            assert names[:3] == ["cover.png", "doodle.json", "project.json"]
            assert zf.getinfo("cover.png").compress_type == zipfile.ZIP_STORED
            assert any(n.startswith("sounds/") and n.endswith(".wav") for n in names)
        text, manifest = doodle_file.read(str(out))
        assert manifest["format"] == "doodle" and manifest["bpm"] == 120
        project = sub("web_project").parse(text, set(sub("synth").INSTRUMENT_BY_ID))
        assert [layer.name for layer in project.layers] == ["Melodia", "Voce", "Beat"]
        assert len(project.sounds) == 1 and project.sounds[0].data is not None
    finally:
        sub("engine")._state.pop(comp.name, None)


def _saved_state(path):
    import json
    assert bpy.ops.gp2m.export_web(filepath=str(path)) == {"FINISHED"}
    return json.loads(path.read_text(encoding="utf-8"))["state"]


@pytest.mark.parametrize("desk", [False, True])
def test_web_file_keeps_volumes_groups_and_clips(addon, comp, tmp_path, desk):
    """What the web app has no place for in the add-on's way (groups of layers, clips, the
    volume of an instrument) is written where it has one."""
    gp = comp.data

    def settings(name):
        return sub("props").find_layer_settings(gp, name)

    layers = sub("board").user_layers(gp)
    loud, quiet = layers[0], layers[1]
    for i in (0, 1):
        add_stroke(comp, i, [(0.0, 1.0), (0.5, 1.0)], material_index=i)
        gp.materials[i].gp2m_volume = 0.4
    group = gp.layer_groups.new("Gruppo")
    gp.layers.move_to_layer_group(quiet, group)
    sub("props").ensure_layer_settings(gp)
    settings("Gruppo").mute = True
    loud.opacity = 0.5
    settings(loud.name).clip_volume = 1.4
    settings(loud.name).clip_pan = 0.75
    if desk:
        sub("node_tree").ensure_tree(comp)
    state = _saved_state(tmp_path / "out.json")
    saved = {layer["name"]: layer for layer in state["layers"]}
    assert saved[quiet.name]["muted"] and not saved[loud.name]["muted"]
    out = saved[loud.name]
    if desk:
        wire = next(w for w in state["desk"]["links"] if w["from"] == out["id"])
        assert (out["volume"], out["pan"]) == (0.5, 0)
        assert (wire["vol"], wire["pan"]) == (pytest.approx(1.4), pytest.approx(0.75))
    else:
        assert (out["volume"], out["pan"]) == (pytest.approx(0.7), pytest.approx(0.75))
    inst = next(st["inst"] for st in state["strokes"] if st["layer"] == out["id"])
    level = next(v for v in out["levels"] if v["inst"] == inst)
    assert level["vol"] == pytest.approx(0.4)


def test_ritmica_saves_the_drum_of_each_lane(addon, comp, tmp_path):
    beat = sub("beat")
    s = comp.gp2m
    s.kind = "BEAT"
    for i, drum in enumerate(("KICK", "SNARE")):
        while len(s.lane_drums) <= i:
            s.lane_drums.add()
        s.lane_drums[i].drum = drum
    h = beat.lane_height(s)
    for lane in (0, 1):
        z = (lane + 0.5) * h
        add_stroke(comp, 0, [(0.5 * lane, z), (0.5 * lane + 0.1, z)])
    state = _saved_state(tmp_path / "out.json")
    assert [st["inst"] for st in state["strokes"]] == ["KICK", "SNARE"]
    assert {q[1] for st in state["strokes"] for q in st["pts"]} == {60.5}


def test_doodle_file_handler_takes_dropped_files(addon):
    handler = sub("web_io").GP2M_FH_doodle
    assert handler.bl_file_extensions == ".doodle"
    assert handler.bl_import_operator == "gp2m.import_web"


def test_web_project_rejects_other_files(addon, tmp_path):
    path = tmp_path / "altro.json"
    path.write_text('{"hello": 1}', encoding="utf-8")
    with pytest.raises(RuntimeError):
        bpy.ops.gp2m.import_web(filepath=str(path))


def test_installed_addon_plays_the_web_app_recordings(comp):
    """The zip carries the recordings and the rooms; old .blend values keep their instrument."""
    import os
    samples, synth, props, engine = sub("samples"), sub("synth"), sub("props"), sub("engine")
    sounds = samples.sounds_dir()
    assert sounds.endswith("sounds") and os.path.isfile(os.path.join(sounds, "rooms", "church.mp3"))
    assert len([d for d in os.listdir(os.path.join(sounds, "samples"))
                if os.path.isdir(os.path.join(sounds, "samples", d))]) == 69 + 18 + 41 + 108
    # Recordings shared by two instruments are in the zip once (sounds/samples/aliases.txt),
    # and every note is decoded only when it first plays.
    assert not os.path.exists(os.path.join(sounds, "samples", "STRINGS", "53.mp3"))
    synth.SAMPLES.pop("S_STRINGS", None)
    zones = synth.recorded_zones("S_STRINGS")
    assert len(zones) == len(synth.RECORDINGS["S_STRINGS"].zones)
    assert all(zone.data is None for zone in zones)
    assert all(len(synth.zone_ready(zone).data) > 1000 for zone in zones)
    items = bpy.types.Material.bl_rna.properties["gp2m_instrument"].enum_items
    values = {item.identifier: item.value for item in items}
    old = ("SINE", "TRIANGLE", "SQUARE", "SAW", "STRINGS", "PLUCK", "BELL", "EPIANO", "MARIMBA",
           "PAD", "BASS", "DRUM", "KICK", "SNARE", "HIHAT", "OPENHAT", "CRASH", "CLAP", "TOM",
           "COWBELL", "RIM", "SHAKER", "SAMPLE", "LIBRARY")  # the 0.0.10 list, in its order
    assert [values[ident] for ident in old] == list(range(len(old)))
    assert len(values) == len(synth.INSTRUMENTS) == (96 + 18 + len(synth.AMBIENT_INSTRUMENTS) + 1
                                                     + 41 + 5  # 0.3.0
                                                     + 108)  # January 2027
    assert values["VOICE"] == synth.VOICE_ENUM_BASE  # a number of its own (0.0.54)
    material = sub("board").instrument_material(synth.get_instrument("S_HARP"))
    assert material.gp2m_instrument == "S_HARP" and material.name.startswith("Arpa")
    sub("operators").append_instrument(comp, material)
    material.gp2m_layer = "Livello 1"
    index = list(comp.data.materials).index(material)
    add_stroke(comp, 0, line(comp, 0.5, 1.5, 62), material_index=index)
    comp.gp2m.room = "CHURCH"
    result = engine.regenerate(comp)
    assert any(n.instrument == "S_HARP" for n in result.notes)
    assert np.max(np.abs(result.audio)) > 0.05


def test_auto_update_waits_for_a_running_transform(comp, monkeypatch):
    """Regenerating while G/R/S or Alt+S is still dragging crashed Blender 5.3
    (the transform holds pointers into the drawings): the timer waits for it."""
    engine, handlers = sub("engine"), sub("handlers")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    engine.state(comp).pop("key", None)
    handlers.mark_dirty(comp)
    handlers._last_change[0] = 0.0
    monkeypatch.setattr(handlers, "transform_running", lambda: True)
    assert handlers._tick() == handlers.TRANSFORM_POLL
    assert comp.name in handlers._dirty  # still pending
    assert engine.state(comp).get("key") is None  # nothing regenerated yet
    monkeypatch.setattr(handlers, "transform_running", lambda: False)
    assert handlers._tick() is None
    assert engine.state(comp).get("key") is not None  # regenerated once it ended


def _list_order(gp):
    """(flags, order) of the layer list, checked like Blender does."""
    fake = type("FakeList", (), {"bitflag_filter_item": 1 << 30})()
    flags, order = sub("ui").GP2M_UL_layers.filter_items(fake, bpy.context, gp, "gp2m_layers")
    assert sorted(order) == list(range(len(gp.gp2m_layers)))  # a gap crashes Blender
    return flags, order


def _shown(gp):
    flags, order = _list_order(gp)
    return [name for _o, name in sorted((o, item.name) for o, item, f
                                         in zip(order, gp.gp2m_layers, flags) if f)]


def test_layer_list_order_stays_valid_while_settings_lag(comp):
    gp = comp.data
    gp.layers.active = gp.layers["Livello 2"]
    # Blender's own Duplicate: the new layer has no settings yet when the list redraws.
    with bpy.context.temp_override(active_object=comp, object=comp):
        assert bpy.ops.grease_pencil.layer_duplicate(empty_keyframes=False) == {"FINISHED"}
    assert sub("props").find_layer_settings(gp, "Livello 2.001") is None
    _list_order(gp)
    # And a layer deleted in Blender's list leaves settings without a layer.
    gp.layers.remove(gp.layers["Livello 3"])
    _list_order(gp)
    ui_log = []
    sub("ui").draw_layers_and_instruments(MockLayout(ui_log), comp)
    # The automatic sync gives the duplicate its settings, even with Auto off.
    comp.gp2m.auto_update = False
    sub("handlers").request_layer_sync(gp)
    sub("handlers")._layer_sync_tick()
    assert sub("props").find_layer_settings(gp, "Livello 2.001") is not None
    assert "Livello 2.001" in _shown(gp)


def test_duplicated_layer_gets_its_own_settings_and_instruments(comp):
    engine, props, board = sub("engine"), sub("props"), sub("board")
    gp = comp.data
    source = props.find_layer_settings(gp, "Livello 1")
    source.mode = "LEGATO"
    source.reverb_mix = 0.4
    own = board.layer_instruments(comp, "Livello 1")
    index, material = own[0]
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60), material_index=index)
    before = len(engine.regenerate(comp).notes)
    gp.layers.active = gp.layers["Livello 1"]
    assert bpy.ops.gp2m.duplicate_layer() == {"FINISHED"}
    copy = gp.layers.active
    assert copy.name == "Livello 1.001"
    settings = props.find_layer_settings(gp, copy.name)
    assert settings.mode == "LEGATO" and abs(settings.reverb_mix - 0.4) < 1e-6
    # Its instruments are copies: changing one does not change the original.
    copies = board.layer_instruments(comp, copy.name)
    assert [m.gp2m_instrument for _i, m in copies] == [m.gp2m_instrument for _i, m in own]
    assert all(m != material for _i, m in copies)
    stroke = copy.frames[0].drawing.strokes[0]
    assert stroke.material_index == copies[0][0]
    copies[0][1].gp2m_instrument = "PLUCK"
    assert material.gp2m_instrument != "PLUCK"
    assert len(engine.regenerate(comp).notes) == 2 * before
    # The playhead stays on top.
    assert list(gp.root_nodes)[-1].name == board.HEAD_GROUP


def test_layer_groups(comp):
    engine, props, board = sub("engine"), sub("props"), sub("board")
    gp = comp.data
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60), material_index=0)
    add_stroke(comp, 1, line(comp, 3.0, 4.0, 64), material_index=0)
    add_stroke(comp, 2, line(comp, 5.0, 6.0, 67), material_index=0)
    pitches = lambda: sorted(n.pitch for n in engine.regenerate(comp).notes)  # noqa: E731
    assert pitches() == [60, 64, 67]
    # New group around "Livello 2", in its place.
    gp.layers.active = gp.layers["Livello 2"]
    assert bpy.ops.gp2m.add_group() == {"FINISHED"}
    group = gp.layers["Livello 2"].parent_group
    assert group is not None and group.name == "Gruppo 1"
    assert gp.layers.active.name == "Livello 2"
    assert _shown(gp) == ["Livello 3", "Gruppo 1", "Livello 2", "Livello 1"]
    settings = props.find_layer_settings(gp, "Gruppo 1")
    assert settings is not None and settings.is_group
    # Moving into and out of the group.
    gp.layers.active = gp.layers["Livello 1"]
    assert bpy.ops.gp2m.move_layer(direction="UP") == {"FINISHED"}
    assert gp.layers["Livello 1"].parent_group.name == "Gruppo 1"
    assert _shown(gp) == ["Livello 3", "Gruppo 1", "Livello 2", "Livello 1"]
    assert bpy.ops.gp2m.move_layer(direction="DOWN") == {"FINISHED"}
    assert gp.layers["Livello 1"].parent_group is None
    assert bpy.ops.gp2m.move_layer(direction="DOWN") == {"CANCELLED"}  # the board is below
    assert bpy.ops.gp2m.move_to_group(group="Gruppo 1") == {"FINISHED"}
    assert [c.name for c in group.children] == ["Livello 2", "Livello 1"]
    # Mute, Solo and hide of the whole group.
    settings = props.find_layer_settings(gp, "Gruppo 1")
    settings.mute = True
    assert pitches() == [67]
    settings.mute = False
    settings.solo = True
    assert pitches() == [60, 64]
    assert abs(gp.layers["Livello 3"].opacity - props.SOLO_OPACITY) < 1e-6
    # The headphones of the group and of its layers light up together.
    inner = [props.find_layer_settings(gp, n) for n in ("Livello 1", "Livello 2")]
    assert all(s.solo for s in inner)
    inner[0].solo = False  # one layer out: the group is no longer all in Solo
    assert not settings.solo and inner[1].solo
    assert pitches() == [64]
    inner[0].solo = True  # all its layers in Solo: the group too
    assert settings.solo
    settings.solo = False
    assert not any(s.solo for s in inner)
    assert abs(gp.layers["Livello 3"].opacity - 1.0) < 1e-6
    group.hide = True
    assert pitches() == [67]
    group.hide = False
    # A closed group hides its layers in the list.
    group.is_expanded = False
    assert _shown(gp) == ["Livello 3", "Gruppo 1"]
    group.is_expanded = True
    # Clicking the group row picks its top layer.
    gp.gp2m_layer_index = [i.name for i in gp.gp2m_layers].index("Gruppo 1")
    assert gp.layers.active.name == "Livello 1"
    # The panel draws groups too.
    log = []
    sub("ui").draw_layers_and_instruments(MockLayout(log), comp)
    # Mixer → Gruppo: the group of the active layer, with its volume, pan, Solo, muto.
    found, group_settings = sub("ui").layer_group_settings(comp, gp.layers.active)
    assert found.name == "Gruppo 1" and group_settings is not None
    sub("ui").draw_group_mix(MockLayout(log), found, group_settings)
    sub("ui").GP2M_MT_layer_specials.draw(_Drawer(log), bpy.context)
    sub("ui").GP2M_MT_move_to_group.draw(_Drawer(log), bpy.context)
    drawn = {entry[1] for entry in log}
    assert {"is_expanded", "gp2m.duplicate_layer", "gp2m.add_group", "gp2m.move_to_group",
            "clip_volume", "pan_percent",
            "gp2m.ungroup", "GP2M_MT_layer_specials"} <= drawn
    # Ungroup: the layers stay, the playhead stays on top.
    assert bpy.ops.gp2m.ungroup() == {"FINISHED"}
    assert gp.layer_groups.get("Gruppo 1") is None
    assert props.find_layer_settings(gp, "Gruppo 1") is None
    assert _shown(gp) == ["Livello 3", "Livello 1", "Livello 2"]
    assert list(gp.root_nodes)[-1].name == board.HEAD_GROUP
    assert pitches() == [60, 64, 67]


def test_group_made_in_blenders_list_keeps_the_playhead_on_top(comp):
    board, props = sub("board"), sub("props")
    gp = comp.data
    group = gp.layer_groups.new("Archi")  # Blender's own "+ group": on top of everything
    gp.layers.move_to_layer_group(gp.layers["Livello 3"], group)
    board.ensure_order(gp)
    props.ensure_layer_settings(gp)
    roots = [n.name for n in gp.root_nodes]
    assert roots[-1] == board.HEAD_GROUP and board.BOARD_GROUP not in roots
    assert props.find_layer_settings(gp, "Archi").is_group
    group.is_expanded = True
    assert _shown(gp)[:2] == ["Archi", "Livello 3"]
    group.is_expanded = False  # a closed group shows only its own row
    assert _shown(gp)[:2] == ["Archi", "Livello 2"]


def test_layer_specials_like_blender(comp):
    board, props, engine = sub("board"), sub("props"), sub("engine")
    gp = comp.data
    gp.layers.active = gp.layers["Livello 2"]
    # Hide others / show all / lock: never the board.
    assert bpy.ops.gp2m.layers_hide_others() == {"FINISHED"}
    assert [l.hide for l in board.user_layers(gp)] == [True, False, True]
    assert not any(l.hide for l in gp.layers if board.is_board_layer(l)
                   and l.name != board.SHADE_LAYER)
    assert bpy.ops.gp2m.layers_reveal() == {"FINISHED"}
    assert not any(l.hide for l in board.user_layers(gp))
    assert bpy.ops.gp2m.layers_lock(lock=True) == {"FINISHED"}
    assert all(l.lock for l in board.user_layers(gp))
    assert bpy.ops.gp2m.layers_lock(lock=False) == {"FINISHED"}
    assert not any(l.lock for l in board.user_layers(gp))
    assert all(l.lock for l in gp.layers if board.is_board_layer(l))
    # Merge down: the instruments of the merged layer move to the one that stays.
    add_stroke(comp, 1, line(comp, 1.0, 2.0, 64), material_index=0)
    count = len(board.layer_instruments(comp, "Livello 1"))
    moved = len(board.layer_instruments(comp, "Livello 2"))
    assert bpy.ops.gp2m.merge_layer(mode="ACTIVE") == {"FINISHED"}
    assert gp.layers.get("Livello 2") is None and gp.layers.active.name == "Livello 1"
    assert len(board.layer_instruments(comp, "Livello 1")) == count + moved
    assert props.find_layer_settings(gp, "Livello 2") is None
    assert list(gp.root_nodes)[-1].name == board.HEAD_GROUP
    assert [n.pitch for n in engine.regenerate(comp).notes] == [64]
    # Merging the bottom layer would cross the board.
    gp.layers.active = board.user_layers(gp)[0]
    assert not bpy.ops.gp2m.merge_layer.poll()
    # Duplicate with empty keyframes.
    assert bpy.ops.gp2m.duplicate_layer(empty_keyframes=True) == {"FINISHED"}
    assert len(gp.layers.active.frames[0].drawing.strokes) == 0


def test_grid_inside_the_composition_moves_out(comp):
    """Files up to 0.0.20 had the grid inside the composition (group renamed in 0.0.12)."""
    board, operators = sub("board"), sub("operators")
    gp = comp.data
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60), material_index=1)
    instrument = gp.materials[1].name
    # Rebuild what an old file looks like: board group and materials inside.
    old_grid = board.grid_object(comp)
    bpy.data.objects.remove(old_grid, do_unlink=True)
    group = gp.layer_groups.new(board.LEGACY_BOARD_GROUP)
    gp.layer_groups.move_bottom(group)
    index = board._ensure_materials(gp)
    keys = gp.layers.new("GP2M Tasti", set_active=False, layer_group=group)
    board._add_strokes(keys.frames.new(1).drawing,
                       [([(0, 0), (1, 0)], 0.01, index["GP2M Tasto nero"], "line")])
    operators.append_instrument(comp, board.instrument_materials(["SINE"])[0])
    assert not board.has_board(comp)
    board.rebuild(comp)
    assert board.has_board(comp)
    assert gp.layer_groups.get(board.LEGACY_BOARD_GROUP) is None
    assert gp.layer_groups.get(board.BOARD_GROUP) is None
    assert [m.name for m in gp.materials if board.is_board_material(m)] == ["GP2M Testina",
                                                                            "GP2M Presa"]
    stroke = board.user_layers(gp)[0].frames[0].drawing.strokes[0]
    assert gp.materials[stroke.material_index].name == instrument  # same instrument
    assert board.board_materials_ok(comp)
    assert len(_grid(comp).layers["GP2M Tasti"].frames[0].drawing.strokes) > 10


def test_clicking_the_grid_selects_the_composition(comp):
    board, handlers = sub("board"), sub("handlers")
    view_layer = bpy.context.view_layer
    grid = board.grid_object(comp)
    comp.select_set(False)
    grid.select_set(True)
    view_layer.objects.active = grid
    assert handlers.select_composition_of_grid(view_layer) == comp
    assert view_layer.objects.active == comp and comp.select_get()
    assert not grid.select_get()


def test_duplicate_and_delete_take_care_of_the_grid(comp):
    board, engine, handlers = sub("board"), sub("engine"), sub("handlers")
    copy = comp.copy()
    bpy.context.scene.collection.objects.link(copy)
    assert copy.gp2m.grid == comp.gp2m.grid and board.grid_object(copy) is None
    assert not board.has_board(copy)
    board.make_independent(handlers.compositions())
    board.rebuild(copy)
    assert board.grid_object(copy) not in (None, board.grid_object(comp))
    grid_name = board.grid_object(copy).name
    bpy.data.objects.remove(copy, do_unlink=True)
    engine.cleanup_orphans()
    assert bpy.data.objects.get(grid_name) is None
    assert board.grid_object(comp) is not None


def test_copy_gets_its_grid_at_once_without_touching_the_drawing(comp):
    """Shift+D: the copy gets its own board right away (it follows the copy while it
    is still being moved); its drawing is left alone until the move ends."""
    board, handlers = sub("board"), sub("handlers")
    copy = comp.copy()
    copy.data = comp.data.copy()
    bpy.context.scene.collection.objects.link(copy)
    try:
        layers = [layer.name for layer in copy.data.layers]
        assert board.grid_object(copy) is None
        assert handlers._new_grids_tick() is None
        grid = board.grid_object(copy)
        assert grid is not None and grid != board.grid_object(comp)
        assert grid.parent == copy and grid.data.users == 1
        assert board.grid_object(comp).parent == comp
        assert [layer.name for layer in copy.data.layers] == layers
        copy.location.x += 3.0
        bpy.context.view_layer.update()
        assert abs(grid.matrix_world.translation.x - copy.matrix_world.translation.x) < 1e-5
    finally:
        grid = board.grid_object(copy)
        bpy.data.objects.remove(copy, do_unlink=True)
        if grid is not None:
            bpy.data.objects.remove(grid, do_unlink=True)


def test_transform_running_sees_the_move_of_shift_d(addon, monkeypatch):
    handlers = sub("handlers")

    class Step:
        def __init__(self, name):
            self.bl_idname = name

    class Macro(Step):
        macros = (Step("OBJECT_OT_duplicate"), Step("TRANSFORM_OT_translate"))

    class Window:
        modal_operators = (Macro("OBJECT_OT_duplicate_move"),)

    class Manager:
        windows = (Window(),)

    class Context:
        window_manager = Manager()

    monkeypatch.setattr(handlers, "bpy", types.SimpleNamespace(context=Context()))
    assert handlers.transform_running()
    Window.modal_operators = (Step("OBJECT_OT_select_box"),)
    assert not handlers.transform_running()


# --- One channel per layer, absolute volumes, Auto on the active layer only -----------

def _two_layers(comp):
    """Strokes on the first two layers of a new composition (it has three)."""
    names = [layer.name for layer in sub("board").user_layers(comp.data)]
    assert len(names) >= 2
    add_stroke(comp, 0, line(comp, 0.5, 2.5, 60), radius=0.02)
    add_stroke(comp, 1, line(comp, 3.0, 5.0, 67), radius=0.3)
    return names


def test_one_strip_per_layer_adds_up_to_the_mix(comp):
    engine = sub("engine")
    scene = bpy.context.scene
    names = _two_layers(comp)
    assert comp.gp2m.layer_channels
    result = engine.regenerate(comp)
    strips = engine.layer_strips(scene, comp)
    assert set(strips) == set(names)
    # One meta-clip on the composition's channel, the layers inside from channel 1.
    meta = engine.meta_strip(scene, comp)
    assert meta is not None and meta.channel == comp.gp2m.channel
    assert all(strip.parent_meta() == meta for strip in strips.values())
    channels = sorted(strip.channel for strip in strips.values())
    assert channels == list(range(1, 1 + len(names)))
    assert meta.left_handle <= min(s.left_handle for s in strips.values())
    assert meta.right_handle >= max(s.right_handle for s in strips.values())
    order = [strips[name].channel for name in names]
    assert order == sorted(order)  # the layers' order, bottom layer lowest
    total = None
    for name, strip in strips.items():
        rate, samples = read_wav(strip.sound.filepath)
        total = samples.astype(np.int64) if total is None else total + samples
    mix = np.clip(result.audio, -1, 1) * 32767
    assert np.abs(total - mix).max() < 8  # rounding of the 16-bit files only
    # The first layer is heard only in its own strip.
    _rate, first = read_wav(strips[names[0]].sound.filepath)
    _rate, second = read_wav(strips[names[1]].sound.filepath)
    assert np.abs(first[int(1.5 * rate)]).max() > 300
    assert np.abs(second[int(1.5 * rate)]).max() < 30


def test_mix_strip_when_layer_channels_are_off(comp):
    engine = sub("engine")
    scene = bpy.context.scene
    _two_layers(comp)
    engine.regenerate(comp)
    comp.gp2m.layer_channels = False
    engine.regenerate(comp)
    assert not engine.layer_strips(scene, comp)
    assert len(engine.composition_strips(scene, comp)) == 1
    comp.gp2m.layer_channels = True
    engine.regenerate(comp)
    layers = len(sub("board").user_layers(comp.data))
    assert len(engine.layer_strips(scene, comp)) == layers
    assert len(engine.composition_strips(scene, comp)) == layers


def test_sequencer_volume_of_a_layer_strip_is_kept(comp):
    engine = sub("engine")
    scene = bpy.context.scene
    names = _two_layers(comp)
    engine.regenerate(comp)
    engine.layer_strips(scene, comp)[names[0]].volume = 0.3
    sub("seqsync").sync_scene(scene)  # what the depsgraph handler does after the change
    assert sub("props").find_layer_settings(comp.data, names[0]).clip_volume == \
        pytest.approx(0.3)
    add_stroke(comp, 0, line(comp, 6.0, 7.5, 64))  # longer sound: strips may be recreated
    engine.regenerate(comp)
    assert engine.layer_strips(scene, comp)[names[0]].volume == pytest.approx(0.3)


def test_a_thick_stroke_does_not_turn_the_others_down(comp):
    engine = sub("engine")
    add_stroke(comp, 0, line(comp, 0.5, 2.5, 60), radius=0.02)
    alone = engine.regenerate(comp)
    add_stroke(comp, 0, line(comp, 4.0, 6.0, 72), radius=0.5)  # very thick, elsewhere
    both = engine.regenerate(comp)
    rate = alone.sample_rate
    window = slice(int(1.0 * rate), int(2.0 * rate))
    a = float(np.abs(alone.audio[window]).max())
    b = float(np.abs(both.audio[window]).max())
    assert b == pytest.approx(a, rel=0.25)  # the glue compressor may move it a little


def test_auto_on_the_active_layer_only(comp):
    engine = sub("engine")
    scene = bpy.context.scene
    names = _two_layers(comp)
    engine.regenerate(comp)
    comp.gp2m.auto_active_layer = True
    comp.data.layers.active = comp.data.layers[names[1]]
    add_stroke(comp, 1, line(comp, 6.0, 7.0, 69))
    result = engine.regenerate(comp, only_active=True)
    assert engine.state(comp)["stats"]["only_active"]
    assert sorted(n.pitch for n in result.notes) == [60, 67, 69]
    full = engine.regenerate(comp, force=True)
    assert full.key == result.key  # same sound as rendering everything
    # A layer muted meanwhile cannot keep its old sound: everything is rendered.
    sub("props").find_layer_settings(comp.data, names[0]).mute = True
    result = engine.regenerate(comp, only_active=True)
    assert not engine.state(comp)["stats"]["only_active"]
    strips = engine.layer_strips(scene, comp)  # the muted layer keeps its clip, muted
    assert {name for name, strip in strips.items() if not strip.mute} == set(names[1:])
    assert strips[names[0]].mute


def test_layer_modifiers_effects_and_copy_paste(comp):
    """0.0.15: modifiers and effects per layer with their checkbox, copy and paste."""
    props, engine = sub("props"), sub("engine")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    notes = lambda: engine.render_composition(comp, bpy.context.scene)[0].notes  # noqa: E731
    plain = len(notes())
    assert plain > 0
    first = sub("board").user_layers(comp.data)[0].name
    settings = props.find_layer_settings(comp.data, first)
    settings.use_array = True
    settings.array_count = 3
    assert len(notes()) == 3 * plain
    settings.use_array = False
    assert len(notes()) == plain

    # Effects are off until their checkbox is on; switching on gives an audible amount.
    assert engine._layer_fx(settings).reverb_mix == 0
    settings.use_reverb = True
    assert settings.reverb_mix > 0 and engine._layer_fx(settings).reverb_mix > 0
    settings.use_canon = True
    assert settings.canon_voices == 2
    assert len(notes()) == 2 * plain

    # Files saved before 0.0.15: an effect in use keeps sounding.
    old = props.find_layer_settings(comp.data, sub("board").user_layers(comp.data)[1].name)
    old.delay_mix = 0.4
    old.settings_version = 0
    props.migrate_layer_settings(old)
    assert old.use_echo and not old.use_reverb and old.settings_version == 1

    # Copy and paste to every layer.
    settings.use_fade = True
    settings.fade_direction = "BOTH"
    settings.mode = "OPTICAL"
    comp.data.layers.active = comp.data.layers[first]
    assert bpy.ops.gp2m.copy_layer_settings() == {"FINISHED"}
    assert bpy.ops.gp2m.paste_layer_settings(every=True) == {"FINISHED"}
    for layer in sub("board").user_layers(comp.data):
        item = props.find_layer_settings(comp.data, layer.name)
        assert item.use_fade and item.fade_direction == "BOTH" and item.mode == "OPTICAL"
        assert item.use_canon and item.name == layer.name


def _evaluated_strokes(comp, layer_name):
    """(x, z, radius) of the strokes Blender shows on a layer (after the modifiers), in
    board coordinates."""
    bpy.context.view_layer.update()
    gp = comp.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    drawing = gp.layers[layer_name].current_frame().drawing
    ox, oz = sub("board").origin(comp.gp2m)
    out = []
    for stroke in drawing.strokes:
        out.append((np.array([p.position[0] + ox for p in stroke.points]),
                    np.array([p.position[2] + oz for p in stroke.points]),
                    np.array([p.radius for p in stroke.points])))
    return out


def test_layer_modifiers_show_on_the_strokes(comp):
    """0.0.34: the layer modifiers change the drawing too, as they change the sound."""
    props, engine, reader, lm = sub("props"), sub("engine"), sub("reader"), sub("layer_mods")
    stroke_mods, feedback, mixer = sub("stroke_mods"), sub("feedback"), sub("mixer")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60), radius=0.03)
    first, second = [layer.name for layer in sub("board").user_layers(comp.data)[:2]]
    add_stroke(comp, 1, line(comp, 0.5, 1.5, 64), radius=0.03)
    settings = props.find_layer_settings(comp.data, first)
    notes = lambda: engine.render_composition(comp, bpy.context.scene)[0].notes  # noqa: E731
    plain = len(notes())

    # Fade in: the start of the stroke is thin, the end as drawn; the stroke stays as is.
    settings.use_fade = True
    name = stroke_mods.MODIFIER_PREFIX + first
    modifier = comp.modifiers.get(name)
    assert modifier is not None and modifier.type == "NODES"
    assert not feedback.user_modifiers(comp) and not reader.has_unsupported_stack(comp)
    (x, z, r), = _evaluated_strokes(comp, first)
    assert r[0] == pytest.approx(0.03 * settings.fade_minimum, rel=1e-3)
    assert r[-1] == pytest.approx(0.03, rel=1e-3)
    original = sub("board").user_layers(comp.data)[0].frames[0].drawing.strokes[0]
    assert all(p.radius == pytest.approx(0.03) for p in original.points)
    (x2, z2, r2), = _evaluated_strokes(comp, second)
    assert np.allclose(r2, 0.03)  # the other layer is left alone
    settings.fade_direction = "OUT"
    (x, z, r), = _evaluated_strokes(comp, first)
    assert r[0] == pytest.approx(0.03, rel=1e-3) and r[-1] < 0.01

    # Everything on: the drawing is what the sound reads, stroke by stroke.
    settings.use_array = True
    settings.array_count = 3
    settings.array_pitch = 2
    settings.use_mirror = True
    settings.mirror_pitch = True
    settings.use_transpose = True
    read = reader.read_composition(comp, bpy.context.scene.frame_start)
    read = next(item for item in read if item.name == first)
    spec = engine.board_spec(comp.gp2m)
    expected = lm.apply(read.strokes, engine.layer_mods(settings),
                        mixer.mods_board(spec, sub("board").dimensions(comp.gp2m)[0]))
    shown = _evaluated_strokes(comp, first)
    assert len(shown) == len(expected) == 3 * 4  # time, pitch, both and the original
    key = lambda s: (round(float(s[0][0]), 4), round(float(s[1][0]), 4))  # noqa: E731
    for got, want in zip(sorted(shown, key=key),
                         sorted([(e.x, e.z, e.radius) for e in expected], key=key)):
        for a, b in zip(got, want):
            assert np.allclose(a, b, atol=1e-4)

    # Reading the evaluated strokes ("Usa modificatori") does not apply them twice.
    heard = len(notes())
    assert heard > plain
    comp.gp2m.use_modifiers = True
    assert len(notes()) == heard
    comp.gp2m.use_modifiers = False

    # "Mostra sul tratto" off: only the sound changes; on again: shown again.
    comp.gp2m.show_layer_mods = False
    assert comp.modifiers.get(name) is None
    assert len(_evaluated_strokes(comp, first)) == 1
    assert len(notes()) == heard
    comp.gp2m.show_layer_mods = True
    assert comp.modifiers.get(name) is not None

    # Every modifier off: no node modifier left.
    for prop in props.LAYER_MOD_PROPS:
        setattr(settings, prop, False)
    assert comp.modifiers.get(name) is None
    assert len(_evaluated_strokes(comp, first)) == 1


def test_modifier_copy_paste_and_apply(comp):
    """Copia, Incolla and Applica of one modifier of a layer."""
    props, engine, stroke_mods = sub("props"), sub("engine"), sub("stroke_mods")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60), radius=0.03)
    add_stroke(comp, 1, line(comp, 0.5, 1.5, 64), radius=0.03)
    first, second = [layer.name for layer in sub("board").user_layers(comp.data)[:2]]
    a = props.find_layer_settings(comp.data, first)
    b = props.find_layer_settings(comp.data, second)
    notes = lambda: engine.render_composition(comp, bpy.context.scene)[0].notes  # noqa: E731

    # Copia on one layer, Incolla on another: the settings, and the modifier is on.
    a.use_array = True
    a.array_count = 3
    a.array_beats = 2.0
    a.array_unit = "SEMITONES"
    a.array_pitch = 3
    comp.data.layers.active = comp.data.layers[first]
    assert bpy.ops.gp2m.mod_copy(kind="ARRAY") == {"FINISHED"}
    assert bpy.ops.gp2m.mod_paste(kind="FADE") == {"CANCELLED"}  # no Fade copied
    comp.data.layers.active = comp.data.layers[second]
    assert bpy.ops.gp2m.mod_paste(kind="ARRAY") == {"FINISHED"}
    assert b.use_array and b.array_count == 3 and b.array_beats == pytest.approx(2.0)
    assert b.array_unit == "SEMITONES" and b.array_pitch == 3
    assert not b.use_fade

    # Applica: the copies become strokes, the modifier goes off, the sound stays.
    comp.data.layers.active = comp.data.layers[first]
    a.use_fade = True
    a.fade_direction = "OUT"
    heard = sorted((round(n.start, 3), n.pitch) for n in notes())
    assert bpy.ops.gp2m.mod_apply(kind="ARRAY") == {"FINISHED"}
    assert not a.use_array and a.use_fade
    drawing = comp.data.layers[first].frames[0].drawing
    assert len(drawing.strokes) == 3
    assert comp.modifiers.get(stroke_mods.BAKE_NAME) is None
    assert drawing.attributes.get(stroke_mods.SOURCE_ATTRIBUTE) is None  # evaluated only
    assert sorted((round(n.start, 3), n.pitch) for n in notes()) == heard
    # Fade too: the radius of the points is thin at the end; nothing left on the layer.
    assert bpy.ops.gp2m.mod_apply(kind="FADE") == {"FINISHED"}
    assert not a.use_fade
    assert comp.modifiers.get(stroke_mods.MODIFIER_PREFIX + first) is None
    for stroke in comp.data.layers[first].frames[0].drawing.strokes:
        radii = [p.radius for p in stroke.points]
        assert radii[0] == pytest.approx(0.03, rel=1e-3) and radii[-1] < 0.01
    assert len(comp.data.layers[second].frames[0].drawing.strokes) == 1  # left alone
    # A modifier that is off is not applied.
    assert bpy.ops.gp2m.mod_apply(kind="NOISE") == {"CANCELLED"}
    # Also from Edit Mode, which stays on.
    comp.data.layers.active = comp.data.layers[second]
    bpy.ops.object.mode_set(mode="EDIT")
    assert bpy.ops.gp2m.mod_apply(kind="ARRAY") == {"FINISHED"}
    assert comp.mode == "EDIT" and not b.use_array
    bpy.ops.object.mode_set(mode="OBJECT")
    assert len(comp.data.layers[second].frames[0].drawing.strokes) == 3


def test_layer_modifiers_keep_edit_mode_selection(comp):
    """Box select in Edit Mode finds the strokes with a layer modifier on.

    Blender selects the points where they are when the first node that adds points
    runs (the "edit hints"): the copies must be made on the strokes as drawn, before
    they are moved to the board coordinates (that moved them off by the origin)."""
    props, stroke_mods = sub("props"), sub("stroke_mods")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    first = sub("board").user_layers(comp.data)[0].name
    props.find_layer_settings(comp.data, first).use_array = True
    tree = comp.modifiers[stroke_mods.MODIFIER_PREFIX + first].node_group
    # The strokes as drawn go into the copies (Duplicate Elements) and nowhere else: only
    # through the node that stores the index of each point (it moves nothing).
    readers = [link.to_node for link in tree.links
               if link.from_node.bl_idname == "NodeGroupInput"
               and link.from_socket.name == "Geometry"]
    assert [node.bl_idname for node in readers] == ["GeometryNodeStoreNamedAttribute"]
    after = [link.to_node.bl_idname for link in tree.links if link.from_node == readers[0]]
    assert after == ["GeometryNodeDuplicateElements"]


def test_array_copies_know_their_stroke(comp):
    """Every evaluated point (the copies of Array and Simmetria too) carries the index of
    the point of the drawing it comes from: a box / click on a copy selects that one."""
    props, stroke_mods = sub("props"), sub("stroke_mods")
    add_stroke(comp, 0, line(comp, 0.5, 1.0, 60, n=5))
    add_stroke(comp, 0, line(comp, 1.0, 1.5, 64, n=7))
    first = sub("board").user_layers(comp.data)[0].name
    settings = props.find_layer_settings(comp.data, first)
    settings.use_array = True
    settings.array_count = 3
    settings.use_mirror = True
    bpy.context.view_layer.update()
    gp = comp.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    drawing = gp.layers[first].current_frame().drawing
    source = drawing.attributes[stroke_mods.SOURCE_ATTRIBUTE]
    original = comp.data.layers[first].frames[0].drawing
    drawn = [tuple(round(c, 4) for c in p.position) for s in original.strokes for p in s.points]
    assert len(drawing.strokes) > len(original.strokes)  # copies were made
    offsets = [item.value for item in drawing.curve_offsets]
    for start, end in zip(offsets, offsets[1:]):
        indices = {source.data[i].value for i in range(start, end)}
        assert len(indices) == end - start
        # all of them in one stroke of the drawing
        assert indices in ({0, 1, 2, 3, 4}, {5, 6, 7, 8, 9, 10, 11})
    assert len(drawn) == 12


def test_copy_select_hits():
    """The screen tests of the selection of the copies (box, lasso, circle, click)."""
    cs = sub("copy_select")
    points = [(10, 10), (50, 50), None, (100, 20)]
    assert cs.hits(points, "BOX", {"xmin": 0, "xmax": 60, "ymin": 0, "ymax": 60}) == [0, 1]
    square = [(40, 40), (120, 40), (120, 0), (40, 0)]
    assert cs.hits(points, "LASSO", {"path": square}) == [3]
    assert cs.hits(points, "CIRCLE", {"x": 12, "y": 12, "radius": 5}) == [0]
    assert cs.hits(points, "CLICK", {"location": (55, 52)}) == [1]
    assert cs.hits(points, "CLICK", {"location": (300, 300)}) == []
    # Stroke mode: the whole stroke of each point found.
    assert cs.stroke_points([0, 3, 7], [4]) == {3, 4, 5, 6}
    assert cs.stroke_points([0, 3, 7], [0, 6]) == {0, 1, 2, 3, 4, 5, 6}


def test_copy_select_projects_like_blender_and_selects_the_source(comp):
    """The points are put on screen all at once (NumPy), exactly where Blender's
    location_3d_to_region_2d puts them (None behind the view); a box around a copy of
    Array selects the stroke it comes from."""
    from bpy_extras import view3d_utils
    from mathutils import Matrix, Vector
    cs, props = sub("copy_select"), sub("props")

    class Region:
        width, height = 800, 600

    f, near, far = 2.0, 0.1, 100.0  # a perspective view, as OpenGL's

    class View:
        perspective_matrix = Matrix(((f * 0.75, 0, 0, 0), (0, f, 0, 0),
                                     (0, 0, (far + near) / (near - far),
                                      2 * far * near / (near - far)),
                                     (0, 0, -1, 0))) @ Matrix.Translation((-1.0, 0.5, -6.0))

    region, rv3d = Region(), View()
    world = Matrix.Rotation(0.3, 4, "X") @ Matrix.Translation((0.2, 0.0, 0.1))
    rng = np.random.default_rng(3)
    co = rng.uniform(-10.0, 10.0, (200, 3))
    got = cs.project_points(region, rv3d, world, co)
    for point, screen in zip(co, got):
        expected = view3d_utils.location_3d_to_region_2d(region, rv3d,
                                                         world @ Vector(point))
        if expected is None:
            assert np.isnan(screen).all()
        else:
            assert screen == pytest.approx((expected.x, expected.y), rel=1e-5, abs=1e-3)  # float32
    # Points behind the view never match a box or a click.
    behind = [None, (5.0, 5.0)]
    assert cs.hits(behind, "BOX", {"xmin": 0, "xmax": 10, "ymin": 0, "ymax": 10}) == [1]
    assert cs.hits(np.array([[np.nan, np.nan]]), "CLICK", {"location": (0, 0)}) == []

    add_stroke(comp, 0, line(comp, 0.5, 1.0, 60, n=5))
    add_stroke(comp, 0, line(comp, 1.0, 1.5, 64, n=7))
    first = sub("board").user_layers(comp.data)[0].name
    settings = props.find_layer_settings(comp.data, first)
    settings.use_array = True
    settings.array_count = 3
    bpy.context.view_layer.objects.active = comp
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        drawing = comp.data.layers[first].current_frame().drawing
        selection = cs._selection(drawing).data
        for item in selection:
            item.value = False
        bpy.context.view_layer.update()
        # An orthographic view from the front: screen x, y follow the world x, z.
        View.perspective_matrix = Matrix(((1 / 4.0, 0, 0, 0), (0, 0, 1 / 3.0, 0),
                                          (0, -0.01, 0, 0), (0, 0, 0, 1)))
        ev = comp.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        ev_drawing = ev.layers[first].current_frame().drawing
        n = len(ev_drawing.attributes["position"].data)
        assert n > 12  # the copies are there
        world_ev = comp.matrix_world @ comp.data.layers[first].matrix_local
        screen = cs.project_points(region, rv3d, world_ev, cs._read(
            ev_drawing.attributes["position"].data, "vector", n * 3, np.float32))
        source = cs._read(ev_drawing.attributes[sub("stroke_mods").SOURCE_ATTRIBUTE].data,
                          "value", n, np.int32)
        # A box around the last evaluated point only: a copy, far from the drawn strokes.
        x, y = screen[-1]
        box = {"xmin": x - 0.01, "xmax": x + 0.01, "ymin": y - 0.01, "ymax": y + 0.01}
        assert cs.hits(screen, "BOX", box) == [n - 1]
        bpy.context.scene.tool_settings.gpencil_selectmode_edit = "STROKE"
        changed = cs.apply(bpy.context, ("BOX", box, True), region, rv3d)
        offsets = [item.value for item in drawing.curve_offsets]
        stroke = cs.stroke_points(offsets, {int(source[-1])})
        assert changed == len(stroke)
        assert {i for i, item in enumerate(selection) if item.value} == stroke
        # Again: nothing more to change; then the same box deselects them.
        assert cs.apply(bpy.context, ("BOX", box, True), region, rv3d) == 0
        assert cs.apply(bpy.context, ("BOX", box, False), region, rv3d) == len(stroke)
        assert not any(item.value for item in selection)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def test_instrument_icons_are_loaded(addon):
    icons, families = sub("icons"), sub("families")
    for name in families.icon_names():  # (icon ids stay 0 without a GPU, as here)
        assert "inst_" + name in icons._previews, name
    assert icons.instrument_icon("SAMPLE") == ("FILE_SOUND", 0)
    assert icons.instrument_icon("S_VIOLIN") in (("", icons.icon("inst_violin")), ("DOT", 0))
    # The instrument list keeps the old numbers (saved files) and is in family order.
    items = bpy.types.Material.bl_rna.properties["gp2m_instrument"].enum_items
    numbers = {i.identifier: i.value for i in items}
    synth = sub("synth")
    assert numbers == synth.ENUM_NUMBERS
    regular = [inst for inst in synth.INSTRUMENTS if inst not in synth.AMBIENT_INSTRUMENTS
               and inst not in synth.VOICE_INSTRUMENTS and not synth.is_drum_kit(inst.ident)
               and inst.ident not in synth.LATER]
    assert all(numbers[inst.ident] == n for n, inst in enumerate(regular))
    assert numbers["AMB_WHITE"] == synth.AMBIENT_ENUM_BASE
    assert numbers["S_AC_KICK"] == synth.KIT_ENUM_BASE  # the drum kit of 0.0.58
    assert numbers["S_VIOLINS"] == synth.LATER_ENUM_BASE  # the instruments of 0.3.0
    order = [i.identifier for i in items]
    assert order.index("S_FLUTE") < order.index("SINE") < order.index("S_TRUMPET")


def test_auto_active_layer_hears_edits_of_the_other_layers(comp):
    """Edit and Sculpt Mode change the strokes of every layer: a partial render of the
    active layer must not keep the old sound of a layer that was edited."""
    engine = sub("engine")
    scene = bpy.context.scene
    comp.gp2m.layer_channels = True
    comp.gp2m.auto_active_layer = True
    add_stroke(comp, 0, line(comp, 0.5, 2.0, 60))
    other = add_stroke(comp, 1, line(comp, 3.0, 4.0, 64))
    comp.data.layers.active = comp.data.layers["Livello 1"]
    before = {name: audio.copy() for name, audio in engine.regenerate(comp, scene, force=True).stems}
    # Nothing changed: only the active layer is rendered again.
    engine.regenerate(comp, scene, only_active=True)
    assert engine.state(comp)["stats"]["only_active"]
    for point in other.points:
        x, y, z = point.position
        point.position = (x, y, z + comp.gp2m.row_height * 5)
    sub("board").user_layers(comp.data)[1].frames[0].drawing.tag_positions_changed()
    after = dict(engine.regenerate(comp, scene, only_active=True).stems)
    assert not engine.state(comp)["stats"]["only_active"]
    assert not np.array_equal(before["Livello 2"], after["Livello 2"])


def test_removing_the_layer_in_solo_lights_up_the_others(comp):
    props = sub("props")
    gp = comp.data
    props.find_layer_settings(gp, "Livello 2").solo = True
    assert gp.layers["Livello 1"].opacity == pytest.approx(props.SOLO_OPACITY)
    gp.layers.active = gp.layers["Livello 2"]
    assert bpy.ops.gp2m.remove_layer() == {"FINISHED"}
    assert all(layer.opacity == pytest.approx(1.0) for layer in sub("board").user_layers(gp))
    # Also when deleted with Blender's own layer list.
    props.find_layer_settings(gp, "Livello 3").solo = True
    assert gp.layers["Livello 1"].opacity == pytest.approx(props.SOLO_OPACITY)
    gp.layers.remove(gp.layers["Livello 3"])
    props.ensure_layer_settings(gp)
    assert all(layer.opacity == pytest.approx(1.0) for layer in sub("board").user_layers(gp))


@pytest.mark.parametrize("per_layer", [False, True])
def test_strips_given_back_an_older_file_are_written_again(comp, tmp_path, per_layer):
    """Undo gives the strips back the files of an earlier sound (deleted, or still on
    disk on Windows): the sound is written again, also with automatic updates off."""
    engine, handlers = sub("engine"), sub("handlers")
    scene = bpy.context.scene
    comp.gp2m.layer_channels = per_layer
    add_stroke(comp, 0, line(comp, 0.5, 2.0, 60))
    engine.regenerate(comp, scene, force=True)
    assert engine.sound_files_ok(comp, scene)
    stale = str(tmp_path / "older.wav")
    engine.write_audio(stale, np.zeros((100, 2), np.float32), 44100)
    strip = engine.find_strip(scene, comp)
    strip.sound.filepath = stale  # what undo does
    assert not engine.sound_files_ok(comp, scene)
    comp.gp2m.auto_update = False
    handlers.on_undo_redo()
    handlers._last_change[0] = 0.0
    handlers._tick()
    assert engine.sound_files_ok(comp, scene)
    assert bpy.path.abspath(engine.find_strip(scene, comp).sound.filepath) != stale
    comp.gp2m.auto_update = True



def test_hidden_layer_keeps_the_file_undo_gives_back(comp, tmp_path):
    """A hidden layer keeps its clip, muted, with the file of its last sound. After a few
    Ctrl+Z / Ctrl+Shift+Z it is the file of that step, not the last one written, or a
    file already deleted: muted, it plays nothing either way, and it is rendered again
    when the layer is heard."""
    engine, board = sub("engine"), sub("board")
    scene = bpy.context.scene
    comp.gp2m.layer_channels = True
    add_stroke(comp, 0, line(comp, 0.5, 2.0, 60))
    add_stroke(comp, 1, line(comp, 0.5, 2.0, 64))
    engine.regenerate(comp, scene, force=True)
    hidden = board.user_layers(comp.data)[1]
    hidden.hide = True
    engine.regenerate(comp, scene)
    assert hidden.name in engine.silent_layers(comp)
    strip = engine.layer_strips(scene, comp)[hidden.name]
    older = str(tmp_path / "older.wav")
    engine.write_audio(older, np.zeros((100, 2), np.float32), 44100)
    strip.sound.filepath = older  # what undo / redo does
    assert engine.sound_files_ok(comp, scene)
    os.remove(older)  # deleted (the oldest files go)
    assert engine.sound_files_ok(comp, scene)
    hidden.hide = False  # heard again: it gets its sound
    assert not engine.sound_files_ok(comp, scene)
    engine.regenerate(comp, scene)
    assert engine.sound_files_ok(comp, scene)
    strip = engine.layer_strips(scene, comp)[hidden.name]
    assert not strip.mute and engine._strip_file_ok(strip)


def test_a_composition_that_did_not_change_is_not_rendered_again(comp):
    """Blender reports every drawing as changed when it rebuilds its relations (a layer
    added to another composition, Shift+D, a mode change): a composition whose strokes
    and settings are those of its sound is not rendered again."""
    engine, handlers = sub("engine"), sub("handlers")
    scene = bpy.context.scene
    add_stroke(comp, 0, line(comp, 0.5, 2.0, 60))
    handlers.mark_dirty(comp)
    handlers.flush()
    stats = engine.state(comp)["stats"]
    assert engine.unchanged(comp, scene)
    handlers.mark_dirty(comp, strokes_only=True)  # what a relations update looks like
    handlers.flush()
    assert engine.state(comp)["stats"] is stats  # not rendered
    add_stroke(comp, 1, line(comp, 1.0, 2.5, 64))  # a real change
    assert not engine.unchanged(comp, scene)
    handlers.mark_dirty(comp, strokes_only=True)
    handlers.flush()
    assert engine.state(comp)["stats"] is not stats
    stats = engine.state(comp)["stats"]
    comp.material_slots[1].material.gp2m_volume = 0.5  # an instrument of the strokes
    assert not engine.unchanged(comp, scene)
    comp.material_slots[1].material.gp2m_volume = 1.0
    assert engine.unchanged(comp, scene)
    sub("board").user_layers(comp.data)[2].hide = True  # a layer silenced
    assert not engine.unchanged(comp, scene)
    sub("board").user_layers(comp.data)[2].hide = False
    handlers.mark_dirty(comp)  # any other change renders, whatever it is
    handlers.flush()
    assert engine.state(comp)["stats"] is not stats

def _only(comp):
    engine = sub("engine")
    for obj in engine.scene_compositions(bpy.context.scene):
        if obj != comp:
            bpy.data.objects.remove(obj, do_unlink=True)
    engine.cleanup_orphans()


def test_follow_scene_in_and_out(comp):
    """The composition lasts from the scene Start to its End, both ways."""
    engine = sub("engine")
    _only(comp)
    scene = bpy.context.scene
    scene.gp2m_play.mode = "TOGETHER"
    fps = scene.render.fps / scene.render.fps_base
    comp.gp2m.length = 8.0
    scene.frame_end = scene.frame_start + 400
    comp.gp2m.follow_scene = True  # the only one: the scene takes its length
    assert scene.frame_end - scene.frame_start + 1 == round(8 * fps)
    assert comp.gp2m.length == pytest.approx(8.0)

    scene.frame_end = scene.frame_start + round(10 * fps) - 1  # new Out
    engine.arrange(scene)
    assert comp.gp2m.length == pytest.approx(10.0)
    engine.regenerate(comp)
    assert engine.find_strip(scene, comp).duration == round(10 * fps)

    comp.gp2m.length = 6.0  # Durata (or scaling the board) moves the Out
    engine.arrange(scene)
    assert scene.frame_end - scene.frame_start + 1 == round(6 * fps)

    other = _fresh(None)  # a second composition follows the scene
    other.gp2m.follow_scene = True
    engine.arrange(scene)
    assert other.gp2m.length == pytest.approx(6.0)
    assert scene.frame_end - scene.frame_start + 1 == round(6 * fps)

    scene.frame_start += 24  # new In: the strips move, the length stays
    engine.arrange(scene)
    assert engine.find_strip(scene, comp).left_handle == scene.frame_start
    scene.frame_start -= 24
    comp.gp2m.follow_scene = other.gp2m.follow_scene = False
    bpy.data.objects.remove(other, do_unlink=True)


def test_start_and_end_changed_by_hand_stay(comp):
    """'Adatta l'intervallo della scena' moves the End only when the compositions get
    longer or shorter: a Start or End set in the Timeline is not put back."""
    engine = sub("engine")
    _only(comp)
    scene = bpy.context.scene
    scene.gp2m_play.mode = "TOGETHER"
    assert scene.gp2m_play.fit_range and not comp.gp2m.follow_scene
    fps = scene.render.fps / scene.render.fps_base
    start = scene.frame_start
    comp.gp2m.length = 8.0
    engine.arrange(scene)
    assert scene.frame_end == start + round(8 * fps) - 1
    try:
        scene.frame_end = start + 300  # new Out in the Timeline
        engine.arrange(scene)
        assert scene.frame_end == start + 300
        scene.frame_start = start + 20  # new In
        engine.arrange(scene)
        assert (scene.frame_start, scene.frame_end) == (start + 20, start + 300)
        comp.gp2m.length = 6.0  # the composition got shorter: the End follows it
        engine.regenerate(comp)
        engine.arrange(scene)
        assert scene.frame_end == scene.frame_start + round(6 * fps) - 1
        scene.frame_end = start + 400
        scene.gp2m_play.fit_range = False
        scene.gp2m_play.fit_range = True  # switched on: the End fits at once
        assert scene.frame_end == scene.frame_start + round(6 * fps) - 1
    finally:
        scene.frame_start = start
        comp.gp2m.length = 8.0
        engine.regenerate(comp)
        engine.arrange(scene)


def test_follow_scene_with_sections(comp):
    """With keyframe sections the loop keeps its length and the last one reaches Out."""
    engine = sub("engine")
    _only(comp)
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    start = scene.frame_start
    comp.gp2m.length = 2.0
    add_stroke(comp, 0, line(comp, 0.5, 1.0, 60))
    add_stroke(comp, 0, line(comp, 0.5, 1.0, 64), frame=start + round(4 * fps))
    comp.gp2m.use_sections = True
    comp.gp2m.follow_scene = True
    scene.frame_end = start + round(9 * fps) - 1
    engine.arrange(scene)
    result = engine.regenerate(comp)
    assert comp.gp2m.length == pytest.approx(2.0)
    assert result.sections == (0.0, 4.0) and result.duration == pytest.approx(9.0)
    scene.frame_end = start + round(3 * fps) - 1  # the second section is after Out
    result = engine.regenerate(comp)
    assert {n.pitch for n in result.notes} == {60}
    assert result.duration == pytest.approx(3.0)
    comp.gp2m.follow_scene = False
    comp.gp2m.use_sections = False


def test_layers_have_their_own_colors_on_strips(comp):
    engine, props = sub("engine"), sub("props")
    scene = bpy.context.scene
    comp.gp2m.layer_channels = True
    for index in range(3):
        add_stroke(comp, index, line(comp, 0.5, 1.0, 60 + index))
    engine.regenerate(comp, force=True)
    items = [props.find_layer_settings(comp.data, layer.name)
             for layer in sub("board").user_layers(comp.data)]
    colors = [item.color for item in items]
    assert "NONE" not in colors and len(set(colors)) == len(colors)
    strips = engine.layer_strips(scene, comp)
    assert all(strips[item.name].color_tag == item.color for item in items)
    items[0].color = "COLOR_09"  # by hand: the strip follows at once
    assert strips[items[0].name].color_tag == "COLOR_09"
    comp.data.layers.new("Nuovo")
    props.ensure_layer_settings(comp.data)
    fresh = props.find_layer_settings(comp.data, "Nuovo")
    assert fresh.color not in ("NONE", "COLOR_09")


# --- Compositions as layers on the table ------------------------------------------------

def test_new_composition_is_stacked_on_the_table(comp):
    table = sub("table")
    board = sub("board")
    other = _fresh(None)
    below = max((o for o in table.compositions(bpy.context.scene) if o != other),
                key=lambda o: table._top_point(o).z)
    z0, _z1 = board.vertical_extent(other.gp2m)
    bottom = (other.matrix_world @ __import__("mathutils").Vector((0, 0, z0))).z
    assert bottom >= table._top_point(below).z - 1e-4
    assert abs(other.matrix_world.translation.x - below.matrix_world.translation.x) < 1e-4


def test_composition_list_follows_the_channels(comp):
    table = sub("table")
    engine = sub("engine")
    scene = bpy.context.scene
    other = _fresh(None)
    ordered = table.by_channel(scene)
    assert ordered[-1] == other  # the newest is the highest level
    # The list shows the highest channel on top.
    flags, order = sub("table").GP2M_UL_compositions.filter_items(
        type("L", (), {"bitflag_filter_item": 1})(), bpy.context, scene, "objects")
    shown = sorted((order[i], obj) for i, obj in enumerate(scene.objects) if flags[i])
    assert [obj for _rank, obj in shown][0] == other
    # Moving it down swaps the channel blocks with the one below.
    below = ordered[-2]
    before = (below.gp2m.channel, other.gp2m.channel)
    bpy.context.view_layer.objects.active = other
    assert bpy.ops.gp2m.composition_move(direction="DOWN") == {"FINISHED"}
    assert other.gp2m.channel == before[0] and below.gp2m.channel > other.gp2m.channel
    assert table.by_channel(scene).index(other) == len(ordered) - 2
    for obj in (other, below):
        first, last = table.channel_span(scene, obj)
        assert first == last == engine.top_strip(scene, obj).channel
    # Picking a row selects the composition.
    index = list(scene.objects).index(below)
    scene.gp2m_composition_index = index
    assert bpy.context.view_layer.objects.active == below


def test_hide_lock_duplicate_remove_and_stack(comp):
    table = sub("table")
    board = sub("board")
    engine = sub("engine")
    scene = bpy.context.scene
    grid = board.grid_object(comp)
    assert bpy.ops.gp2m.composition_toggle(name=comp.name, what="HIDE") == {"FINISHED"}
    assert comp.hide_get() and grid.hide_get()
    bpy.ops.gp2m.composition_toggle(name=comp.name, what="HIDE")
    assert not comp.hide_get() and not grid.hide_get()
    bpy.ops.gp2m.composition_toggle(name=comp.name, what="LOCK")
    assert comp.hide_select and grid.hide_select
    bpy.ops.gp2m.composition_toggle(name=comp.name, what="LOCK")
    assert not comp.hide_select
    table.select_only(bpy.context, comp)
    assert bpy.ops.gp2m.composition_duplicate() == {"FINISHED"}
    copy = bpy.context.view_layer.objects.active
    assert copy != comp and copy.gp2m.is_composition and board.has_board(copy)
    assert board.grid_object(copy) not in (None, grid)
    assert table.by_channel(scene)[-1] == copy
    assert bpy.ops.gp2m.table_stack() == {"FINISHED"}
    ordered = table.by_channel(scene)
    for low, high in zip(ordered, ordered[1:]):
        assert high.matrix_world.translation.z > low.matrix_world.translation.z
    name = copy.name
    grid_name = board.grid_object(copy).name
    assert bpy.ops.gp2m.composition_remove() == {"FINISHED"}
    assert bpy.data.objects.get(name) is None and bpy.data.objects.get(grid_name) is None
    assert not [s for s in scene.sequence_editor.strips_all if s.get(engine.OWNER_KEY) == name]


def test_octaves_below_and_above_keep_the_drawing(comp):
    board = sub("board")
    engine = sub("engine")
    from mathutils import Vector
    s = comp.gp2m
    s.low_note, s.octaves = 48, 2
    board.rebuild(comp)
    add_stroke(comp, 0, line(comp, 0.5, 2.0, 60))
    layer = board.user_layers(comp.data)[0]
    world = lambda: [tuple(comp.matrix_world @ Vector(p.position))
                     for p in layer.frames[0].drawing.strokes[-1].points]
    before = world()
    notes = sorted({round(n.pitch) for n in engine.regenerate(comp).notes})
    assert bpy.ops.gp2m.board_octaves(edge="BOTTOM", delta=1, name=comp.name) == {"FINISHED"}
    assert (s.low_note, s.octaves) == (36, 3)
    assert np.allclose(world(), before, atol=1e-4)  # the drawing has not moved
    board.rebuild(comp)
    assert sorted({round(n.pitch) for n in engine.regenerate(comp).notes}) == notes
    assert bpy.ops.gp2m.board_octaves(edge="TOP", delta=1, name=comp.name) == {"FINISHED"}
    assert (s.low_note, s.octaves) == (36, 4)
    assert bpy.ops.gp2m.board_octaves(edge="BOTTOM", delta=-1, name=comp.name) == {"FINISHED"}
    assert (s.low_note, s.octaves) == (48, 3)
    assert np.allclose(world(), before, atol=1e-4)
    s.low_note = 12
    assert board.octave_steps(s, "BOTTOM", 1) == 0  # no room below C0


# --- Rig (Object Mode handles, gizmos) -------------------------------------------------

def test_rig_handles_are_gizmos_with_the_design_colors(comp):
    rig = sub("rig")
    assert rig.rig_object(comp) is None  # no object: the handles are gizmos
    assert "bl_rna" in rig.GP2M_GGT_rig.__dict__
    assert "bl_rna" in rig.GP2M_GT_handle.__dict__
    for handle in rig.HANDLE_NAMES:
        body, rim, glyphs = rig.handle_geometry(handle)
        assert len(body) % 3 == 0 and len(rim) % 3 == 0 and len(glyphs) % 3 == 0
        # Grips stick out of the window edge (a hair under it), the box sits above.
        xs = [p[0] for p in rim]
        zs = [p[2] for p in rim]
        if handle == rig.LENGTH:
            assert min(xs) >= -3.0 and max(xs) > 30
        elif handle in (rig.OCT_TOP, rig.HEAD):
            assert min(zs) >= -3.0
        else:
            assert max(zs) <= 3.0
        if handle != rig.HEAD:
            assert len(glyphs) == 8 * 8 * 3  # eight dots
    colors = sub("theme").handle_colors(bpy.context)
    active = tuple(bpy.context.preferences.themes[0].view_3d.object_active)
    assert np.allclose(colors["active"], active)
    assert np.allclose(colors["playhead"], sub("theme").hex_srgb("407FB7"))


def test_rig_of_0_0_22_is_removed(comp):
    rig = sub("rig")
    data = bpy.data.grease_pencils.new(comp.name + rig.RIG_SUFFIX)
    old = bpy.data.objects.new(data.name, data)
    old[rig.RIG_ROLE] = True
    bpy.context.scene.collection.objects.link(old)
    old.parent = comp
    name = old.name
    assert not sub("board").has_board(comp)
    sub("board").rebuild(comp)
    assert rig.rig_object(comp) is None and bpy.data.objects.get(name) is None
    assert sub("board").has_board(comp)


def test_board_has_the_colors_of_the_design(comp):
    theme, board = sub("theme"), sub("board")
    def fill(name):
        return tuple(bpy.data.materials[name].grease_pencil.fill_color)[:3]
    for name, code in (("GP2M Finestra", "181818"), ("GP2M Riga bianca", "2D2D2D"),
                       ("GP2M Banda tasti neri", "262626"), ("GP2M Tasto bianco", "DBDBDB"),
                       ("GP2M Tasto nero", "1B1B1B")):
        assert np.allclose(fill(name), theme.to_linear(theme.hex_srgb(code)), atol=1e-4)
    head = bpy.data.materials["GP2M Testina"].grease_pencil
    assert np.allclose(tuple(head.color)[:3], theme.to_linear(theme.hex_srgb("407FB7")),
                       atol=1e-4)
    # The window wraps keyboard and grid with the margins of the design.
    s = comp.gp2m
    u = board.unit(s)
    x0, z0, x1, z1 = board.window_box(s)
    rows, width, top = board.dimensions(s)
    assert abs(x1 - (width + 21 * u)) < 1e-6 and abs(z1 - (top + 20 * u)) < 1e-6
    assert abs(board.keyboard_box(s)[2] + 16 * u) < 1e-6
    # A colour changed by hand comes back (the theme timer keeps the design).
    material = bpy.data.materials["GP2M Testina"].grease_pencil
    material.color = (1.0, 0.0, 0.0, 1.0)
    assert theme.apply_to_materials(force=True)
    assert np.allclose(tuple(material.color)[:3], theme.to_linear(theme.hex_srgb("407FB7")),
                       atol=1e-4)


def test_rig_handles_change_length_playhead_and_octaves(comp):
    rig = sub("rig")
    s = comp.gp2m
    s.bpm, s.show_beats = 120.0, True
    assert rig.length_value(s, 6.21, 24) == round(149 / 24, 4)  # free, to the frame
    assert rig.length_value(s, 6.2, 24, bars=True) == 6.0  # Ctrl: bars of 2 s at 120 BPM
    assert rig.length_value(s, 0.1, 24) == 1.0
    assert rig.apply(comp, rig.LENGTH, 6.0) and s.length == 6.0
    assert not rig.apply(comp, rig.LENGTH, 6.0)
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    frame = rig.frame_at(scene, comp, 2.0 * s.seconds_width)
    assert frame == round(scene.frame_start + sub("engine").state(comp).get(
        "offset_frames", 0) + 2.0 * fps)
    s.low_note, s.octaves = 48, 2
    assert rig.apply(comp, rig.OCT_BOTTOM, 12) and (s.low_note, s.octaves) == (36, 3)
    assert rig.apply(comp, rig.OCT_TOP, 12) and s.octaves == 4
    # One key at a time: the lowest note goes down a semitone, the top gains one key.
    assert rig.apply(comp, rig.OCT_BOTTOM, 1) and s.low_note == 35
    assert rig.apply(comp, rig.OCT_TOP, 2) and (s.octaves, s.extra_keys) == (4, 3)
    assert sub("board").dimensions(s)[0] == 4 * 12 + 3 + 1
    assert rig.apply(comp, rig.OCT_TOP, -3) and (s.octaves, s.extra_keys) == (4, 0)
    # The grips stick out of the window: right edge, above and below the keyboard.
    rows, width, top = sub("board").dimensions(s)
    x0, z0, x1, z1 = sub("board").window_box(s)
    kx0, _kz0, kx1, _kz1 = sub("board").keyboard_box(s)
    assert rig.handle_point(comp, rig.LENGTH) == (x1, (z0 + z1) / 2.0)
    assert rig.handle_point(comp, rig.OCT_TOP) == ((kx0 + kx1) / 2.0, z1)
    assert rig.handle_point(comp, rig.OCT_BOTTOM) == ((kx0 + kx1) / 2.0, z0)
    assert rig.handle_point(comp, rig.HEAD, 1.5) == (1.5, top + rig.head_lift(s))
    assert rig.handle_point(comp, rig.NAME) == (width / 2.0, z0)


def test_rig_gizmos_only_in_object_mode(comp):
    rig = sub("rig")
    assert rig.GP2M_GGT_rig.poll(bpy.context)
    bpy.context.view_layer.objects.active = comp
    bpy.ops.object.mode_set(mode="PAINT_GREASE_PENCIL")
    try:
        assert not rig.GP2M_GGT_rig.poll(bpy.context)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    # A deleted composition leaves no handles behind (old rigs included).
    other = _fresh(None)
    bpy.data.objects.remove(other, do_unlink=True)
    sub("engine").cleanup_orphans()
    assert not any(rig.is_rig(obj) for obj in bpy.data.objects)


def test_layers_live_in_one_meta_clip(comp):
    """A composition is one clip in the Sequencer: a meta-clip with a strip per layer
    inside. Muting the composition mutes the meta; strips of 0.0.21 (one channel per
    layer at the top) move inside, keeping their volume."""
    engine = sub("engine")
    scene = bpy.context.scene
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    engine.regenerate(comp)
    meta = engine.meta_strip(scene, comp)
    assert meta.type == "META" and engine.top_strip(scene, comp) == meta
    assert [s for s in scene.sequence_editor.strips if engine._owned(s, comp)] == [meta]
    # A 0.0.21 file: the layer strip sits at the top, with its own volume.
    strip = engine.layer_strips(scene, comp)["Livello 1"]
    path = strip.sound.filepath
    engine._remove_strip(scene.sequence_editor, meta)
    legacy = scene.sequence_editor.strips.new_sound(
        engine.strip_name(comp, "Livello 1"), path, 30, scene.frame_start)
    legacy[engine.OWNER_KEY], legacy[engine.LAYER_KEY] = comp.name, "Livello 1"
    legacy.volume = 0.4
    engine.regenerate(comp, force=True)
    meta = engine.meta_strip(scene, comp)
    inside = engine.layer_strips(scene, comp)["Livello 1"]
    assert inside.parent_meta() == meta and abs(inside.volume - 0.4) < 1e-6
    assert [s for s in scene.sequence_editor.strips if engine._owned(s, comp)] == [meta]
    comp.gp2m.mute = True
    engine.arrange(scene)
    assert meta.mute and not inside.mute
    comp.gp2m.mute = False
    engine.arrange(scene)
    assert not meta.mute
    # Back to one mix strip: the meta-clip goes away.
    comp.gp2m.layer_channels = False
    engine.regenerate(comp, force=True)
    assert engine.meta_strip(scene, comp) is None
    assert engine.top_strip(scene, comp).type == "SOUND"
    comp.gp2m.layer_channels = True


def test_rig_handle_selection_and_g(comp):
    rig = sub("rig")
    assert rig.selected() is None
    rig.select(comp.name, rig.LENGTH)
    assert rig.selected() == (comp.name, rig.LENGTH)
    assert "bl_rna" in rig.GP2M_OT_rig_grab.__dict__
    # G is bound in Object Mode (before Blender's Move), so with no handle it moves objects.
    items = [item for km, item in rig._keymaps if item.idname == "gp2m.rig_grab"]
    assert items and items[0].type == "G"
    # Grips: dark tabs with light dots.
    colors = sub("theme").handle_colors(bpy.context)
    assert sum(colors["tab"]) < sum(colors["grip_dot"])
    rig.select(None, None)
    assert rig.selected() is None


# --- The Sequencer as a view of the layers ------------------------------------------------

def test_layer_mute_and_clip_mute_follow_each_other(comp):
    engine, seqsync, props = sub("engine"), sub("seqsync"), sub("props")
    scene = bpy.context.scene
    names = _two_layers(comp)
    engine.regenerate(comp)
    first = props.find_layer_settings(comp.data, names[0])
    # Muting the layer mutes its clip at once, and the clip stays after the new sound.
    first.mute = True
    assert engine.layer_strips(scene, comp)[names[0]].mute
    engine.regenerate(comp)
    strips = engine.layer_strips(scene, comp)
    assert names[0] in strips and strips[names[0]].mute and not strips[names[1]].mute
    assert not engine.regenerate(comp) is None
    # Unmuting the clip in the Sequencer unmutes the layer.
    strips[names[0]].mute = False
    assert seqsync.sync_scene(scene)
    assert not first.mute
    engine.regenerate(comp)
    assert not engine.layer_strips(scene, comp)[names[0]].mute
    # Muting the clip in the Sequencer mutes the layer.
    engine.layer_strips(scene, comp)[names[1]].mute = True
    seqsync.sync_scene(scene)
    assert props.find_layer_settings(comp.data, names[1]).mute
    props.find_layer_settings(comp.data, names[1]).mute = False


def test_moving_clips_reorders_layers_and_compositions(comp):
    engine, seqsync, board = sub("engine"), sub("seqsync"), sub("board")
    scene = bpy.context.scene
    names = _two_layers(comp)
    engine.regenerate(comp)
    strips = engine.layer_strips(scene, comp)
    low, high = strips[names[0]], strips[names[1]]
    assert low.channel < high.channel
    # Swap the two clips inside the meta-clip (park one on a free channel first).
    a, b = low.channel, high.channel
    low.channel = 20
    high.channel = a
    low.channel = b
    assert seqsync.sync_scene(scene)
    order = [layer.name for layer in board.user_layers(comp.data)]
    assert order.index(names[1]) < order.index(names[0])
    assert comp.data.layers[-1].name == board.HEAD_LAYER  # the playhead stays on top
    strips = engine.layer_strips(scene, comp)
    assert strips[names[1]].channel < strips[names[0]].channel
    assert not seqsync.sync_scene(scene)  # nothing more to do
    # The meta-clip moved to another channel: the composition takes it.
    meta = engine.meta_strip(scene, comp)
    used = {s.channel for s in scene.sequence_editor.strips}
    free = engine._block_from(1, 1, used)
    meta.channel = free
    seqsync.sync_scene(scene)
    assert comp.gp2m.channel == free and meta.channel == free


def test_clip_volume_pan_color_and_time_follow_the_sequencer(comp, tmp_path):
    engine, seqsync, props = sub("engine"), sub("seqsync"), sub("props")
    scene = bpy.context.scene
    names = _two_layers(comp)
    engine.regenerate(comp)
    item = props.find_layer_settings(comp.data, names[0])
    strip = engine.layer_strips(scene, comp)[names[0]]
    # From the layer to the clip, at once.
    item.clip_volume, item.clip_pan = 0.5, -0.4
    assert abs(strip.volume - 0.5) < 1e-5 and abs(strip.pan + 0.4) < 1e-5
    # From the clip (changed in the Sequencer) to the layer.
    strip.volume, strip.pan, strip.color_tag = 0.8, 0.3, "COLOR_07"
    assert seqsync.sync_scene(scene)
    assert abs(item.clip_volume - 0.8) < 1e-5 and abs(item.clip_pan - 0.3) < 1e-5
    assert item.color == "COLOR_07"
    # The export plays the layers as the Sequencer does.
    path = str(tmp_path / "mix.wav")
    item.clip_volume, item.clip_pan = 0.0, 0.0
    engine.export(comp, scene, path, "WAV")
    _rate, quiet = read_wav(path)
    item.clip_volume = 1.0
    engine.export(comp, scene, path, "WAV")
    _rate, loud = read_wav(path)
    assert np.abs(loud.astype(np.int64)).sum() > np.abs(quiet.astype(np.int64)).sum() > 0
    # Moving the meta-clip later: the composition starts later.
    engine.arrange(scene)
    meta = engine.meta_strip(scene, comp)
    fps = scene.render.fps / scene.render.fps_base
    meta.content_start = meta.content_start + round(2 * fps)
    assert seqsync.sync_scene(scene)
    assert abs(comp.gp2m.start_delay - 2.0) < 0.05
    inner = engine.layer_strips(scene, comp)[names[0]]
    assert inner.content_start == scene.frame_start + engine.state(comp)["offset_frames"]
    comp.gp2m.start_delay = 0.0
    assert min(s.content_start for s in engine.layer_strips(scene, comp).values()) \
        == scene.frame_start + engine.state(comp)["offset_frames"]


def test_grid_opacity_and_layer_pan(comp):
    board = sub("board")
    s = comp.gp2m
    s.grid_opacity = 0.4
    grid = board.grid_object(comp)
    assert all(abs(layer.opacity - (1.0 if layer.name == board.CURSOR_LAYER else 0.4)) < 1e-6
               for layer in grid.data.layers)
    board.rebuild(comp)
    assert all(abs(layer.opacity - (1.0 if layer.name == board.CURSOR_LAYER else 0.4)) < 1e-6
               for layer in board.grid_object(comp).data.layers)
    # The drawing is not touched.
    assert all(layer.opacity == 1.0 for layer in board.user_layers(comp.data))
    item = sub("props").find_layer_settings(comp.data, "Livello 1")
    item.pan_percent = 0.0
    assert abs(item.clip_pan + 1.0) < 1e-6
    item.pan_percent = 100.0
    assert abs(item.clip_pan - 1.0) < 1e-6
    item.pan_percent = 50.0
    assert abs(item.clip_pan) < 1e-6


def test_meta_clip_end_changes_the_length(comp):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    engine.regenerate(comp)
    meta = engine.meta_strip(scene, comp)
    assert meta is not None and engine.state(comp).get("meta_span")
    fps = scene.render.fps / scene.render.fps_base
    before = comp.gp2m.length
    meta.right_handle = meta.right_handle + int(2 * fps)
    assert seqsync.sync_scene(scene)
    assert abs(comp.gp2m.length - (before + 2.0)) < 1e-3


def test_board_follows_the_clip_end_while_it_is_dragged(comp):
    """Dragging the end of the clip in the Sequencer: the board follows at once; let
    go the length is counted once; Esc puts it back."""
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    comp.gp2m.follow_scene = False
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    engine.regenerate(comp)
    meta = engine.meta_strip(scene, comp)
    fps = scene.render.fps / scene.render.fps_base
    before = comp.gp2m.length
    meta.right_handle = meta.right_handle + int(fps)
    seqsync._preview_lengths()  # while dragging
    assert abs(comp.gp2m.length - (before + 1.0)) < 1e-3
    meta.right_handle = meta.right_handle + int(fps)
    seqsync._preview_lengths()
    assert abs(comp.gp2m.length - (before + 2.0)) < 1e-3
    assert seqsync.sync_scene(scene)  # let go
    assert abs(comp.gp2m.length - (before + 2.0)) < 1e-3
    # Esc: the clip is back where it was, so is the board.
    engine.arrange(scene)
    meta = engine.meta_strip(scene, comp)
    longer = comp.gp2m.length
    span = tuple(engine.state(comp)["meta_span"])
    meta.right_handle = meta.right_handle - int(fps)
    seqsync._preview_lengths()
    assert abs(comp.gp2m.length - (longer - 1.0)) < 1e-3
    meta.right_handle = span[1]
    seqsync.sync_scene(scene)
    assert abs(comp.gp2m.length - longer) < 1e-3


# --- Cases in the Sequencer (cut, duplicate, rename, delete, trim, move) -------------------

def _meta_ready(comp):
    engine = sub("engine")
    names = _two_layers(comp)
    engine.regenerate(comp)
    engine.arrange(bpy.context.scene)
    return names, engine.meta_strip(bpy.context.scene, comp)


def test_cutting_a_composition_clip_is_undone(comp):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    names, meta = _meta_ready(comp)
    span = (meta.left_handle, meta.right_handle)
    meta.split(frame=int(meta.left_handle + 48), split_method="SOFT")
    seqsync.sync_scene(scene)
    metas = [s for s in scene.sequence_editor.strips if engine._owned(s, comp)]
    assert len(metas) == 1 and metas[0].type == "META"
    assert (metas[0].left_handle, metas[0].right_handle) == span
    assert sorted(engine.layer_strips(scene, comp)) == sorted(
        n for n in names if n in engine.layer_strips(scene, comp))
    inner = [s for s in metas[0].strips if s.type == "SOUND"]
    assert len({s[engine.LAYER_KEY] for s in inner}) == len(inner)
    assert "non si tagliano" in seqsync.MESSAGES[-1]


def test_duplicating_a_composition_clip_makes_a_new_composition(comp):
    engine, seqsync, table = sub("engine"), sub("seqsync"), sub("table")
    scene = bpy.context.scene
    names, meta = _meta_ready(comp)
    before = set(table.compositions(scene))
    # What Shift+D leaves in the Sequencer: a copy of the meta-clip, elsewhere.
    editor = scene.sequence_editor
    used = {s.channel for s in editor.strips}
    channel = engine._block_from(meta.channel + 1, 1, used)
    copy = editor.strips.new_meta(meta.name + ".001", channel, int(meta.content_start))
    copy[engine.OWNER_KEY] = comp.name
    seqsync.sync_scene(scene)
    new = set(table.compositions(scene)) - before
    assert len(new) == 1
    twin = new.pop()
    assert twin.gp2m.channel == channel and engine.top_strip(scene, twin).channel == channel
    assert [s for s in editor.strips if engine._owned(s, comp)] == [meta]
    assert len(board_layers := sub("board").user_layers(twin.data)) == len(
        sub("board").user_layers(comp.data)) and board_layers


def test_renaming_the_clip_renames_the_composition(comp):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    _names, meta = _meta_ready(comp)
    meta.name = "Melodia del mare"
    seqsync.sync_scene(scene)
    assert comp.name == "Melodia del mare"
    assert meta.name == engine.strip_name(comp) and meta[engine.OWNER_KEY] == comp.name
    assert all(s[engine.OWNER_KEY] == comp.name for s in engine.layer_strips(scene, comp).values())
    owned = [s for s in scene.sequence_editor.strips if engine._owned(s, comp)]
    assert owned == [meta]  # no second clip, no double sound
    engine.regenerate(comp)
    assert [s for s in scene.sequence_editor.strips if engine._owned(s, comp)] == [meta]


def test_deleting_the_clip_mutes_the_composition(comp):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    _names, meta = _meta_ready(comp)
    engine._remove_strip(scene.sequence_editor, meta)
    seqsync.sync_scene(scene)
    assert comp.gp2m.mute
    assert engine.regenerate(comp) is None or engine.meta_strip(scene, comp) is not None
    comp.gp2m.mute = False
    engine.regenerate(comp)
    assert engine.meta_strip(scene, comp) is not None


def test_muted_layer_and_composition_are_not_rendered(comp):
    engine, props = sub("engine"), sub("props")
    scene = bpy.context.scene
    names, _meta = _meta_ready(comp)
    sub("handlers")._dirty.clear()
    props.find_layer_settings(comp.data, names[0]).mute = True
    assert comp.name not in sub("handlers")._dirty  # nothing to render again
    assert engine.layer_strips(scene, comp)[names[0]].mute
    props.find_layer_settings(comp.data, names[0]).mute = False
    comp.gp2m.mute = True
    assert engine.regenerate(comp) is None and engine.meta_strip(scene, comp).mute
    comp.gp2m.mute = False
    assert engine.regenerate(comp) is not None


def test_trimming_the_clip(comp):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    _names, meta = _meta_ready(comp)
    # The start cannot be trimmed.
    left = meta.left_handle
    meta.left_handle = left + 24
    seqsync.sync_scene(scene)
    assert meta.left_handle == left
    # Following the scene, the end moves the scene's End.
    comp.gp2m.follow_scene = True
    engine.arrange(scene)
    end = scene.frame_end
    meta.right_handle = meta.right_handle - 24
    seqsync.sync_scene(scene)
    assert scene.frame_end == end - 24
    comp.gp2m.follow_scene = False


def test_moving_a_layer_clip_in_time_moves_its_strokes(comp):
    engine, seqsync, board = sub("engine"), sub("seqsync"), sub("board")
    scene = bpy.context.scene
    names, _meta = _meta_ready(comp)
    layer = comp.data.layers[names[1]]
    xs = lambda: [p.position[0] for p in layer.frames[0].drawing.strokes[0].points]  # noqa
    before = xs()
    strip = engine.layer_strips(scene, comp)[names[1]]
    fps = scene.render.fps / scene.render.fps_base
    strip.content_start = strip.content_start + round(fps)  # one second later
    assert seqsync.sync_scene(scene)
    assert np.allclose(np.array(xs()) - np.array(before), comp.gp2m.seconds_width, atol=1e-3)
    other = engine.layer_strips(scene, comp)[names[0]]
    assert strip.content_start == other.content_start  # the clip is back in line
    assert board.user_layers(comp.data)  # still there


def test_a_layer_clip_pasted_in_another_composition_moves_the_layer(comp):
    engine, seqsync, board = sub("engine"), sub("seqsync"), sub("board")
    scene = bpy.context.scene
    names, _meta = _meta_ready(comp)
    other = _fresh(None)
    add_stroke(other, 0, line(other, 1.0, 2.0, 62))
    engine.regenerate(other)
    engine.arrange(scene)
    strokes = len(comp.data.layers[names[1]].frames[0].drawing.strokes)
    theirs = {l.name for l in board.user_layers(other.data)}
    source = engine.layer_strips(scene, comp)[names[1]]
    target = engine.meta_strip(scene, other)
    pasted = target.strips.new_sound(source.name + ".001", source.sound.filepath, 5,
                                     int(source.content_start))
    pasted[engine.OWNER_KEY], pasted[engine.LAYER_KEY] = comp.name, names[1]
    pasted_name = pasted.name  # the sync removes the strip: never read it afterwards
    seqsync.sync_scene(scene)
    assert comp.data.layers.get(names[1]) is None
    moved = [l for l in board.user_layers(other.data) if l.name not in theirs]
    assert len(moved) == 1 and len(moved[0].frames[0].drawing.strokes) == strokes
    assert pasted_name not in [s.name for s in target.strips]
    result = engine.regenerate(other)
    assert 67 in {round(n.pitch) for n in result.notes}  # it still plays its note


def test_a_locked_clip_is_left_alone(comp):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    _names, meta = _meta_ready(comp)
    meta.lock = True
    channel = meta.channel
    comp.gp2m.start_delay = 1.0
    engine.arrange(scene)
    assert meta.channel == channel
    meta.name = "Bloccata"
    assert not seqsync.sync_scene(scene)
    assert comp.name != "Bloccata"
    meta.lock = False
    meta.name = engine.strip_name(comp)
    comp.gp2m.start_delay = 0.0


def test_undo_brings_back_clip_and_layer_together(addon):
    engine, seqsync, props = sub("engine"), sub("seqsync"), sub("props")
    scene = bpy.context.scene
    comp = _fresh(None)
    name = comp.name
    names, _meta = _meta_ready(comp)
    bpy.ops.ed.undo_push(message="prima")
    engine.layer_strips(scene, comp)[names[0]].volume = 0.5
    seqsync.sync_scene(scene)
    assert props.find_layer_settings(comp.data, names[0]).clip_volume == pytest.approx(0.5)
    bpy.ops.ed.undo_push(message="volume nel Sequencer")
    assert bpy.ops.ed.undo() == {"FINISHED"}
    scene = bpy.context.scene
    comp = bpy.data.objects[name]
    strip = engine.layer_strips(scene, comp)[names[0]]
    item = props.find_layer_settings(comp.data, names[0])
    assert strip.volume == pytest.approx(1.0) and item.clip_volume == pytest.approx(1.0)
    seqsync.sync_scene(scene)
    assert item.clip_volume == pytest.approx(1.0)


def _grouped(comp):
    """Two compositions with their meta-clips grouped as Ctrl+G does."""
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    _names, meta = _meta_ready(comp)
    other = _fresh(None)
    add_stroke(other, 0, line(other, 0.5, 2.0, 64), radius=0.05)
    engine.regenerate(other)
    engine.arrange(scene)
    editor = scene.sequence_editor
    used = {s.channel for s in editor.strips}
    group = editor.strips.new_meta("MetaStrip", engine._block_from(1, 1, used),
                                   int(meta.left_handle))
    meta.move_to_meta(group)
    engine.meta_strip(scene, other).move_to_meta(group)
    seqsync.sync_scene(scene)
    return other, group


def test_grouping_compositions_in_the_sequencer(comp):
    engine, board = sub("engine"), sub("board")
    scene = bpy.context.scene
    other, group = _grouped(comp)
    assert engine.is_group_meta(group) and group.name.startswith("Gruppo")
    key = group[engine.GROUP_KEY]
    assert comp[engine.GROUP_KEY] == key and other[engine.GROUP_KEY] == key
    # Apart on the table: two compositions with their own layers.
    assert comp.data != other.data and board.user_layers(comp.data)
    # A new sound stays in the group, the group spans its clips.
    engine.regenerate(comp, force=True)
    engine.regenerate(other, force=True)
    metas = [engine.meta_strip(scene, comp), engine.meta_strip(scene, other)]
    assert all(m.parent_meta() == group for m in metas)
    assert group.left_handle <= min(m.left_handle for m in metas)
    assert group.right_handle >= max(m.right_handle for m in metas)
    assert not [s for s in scene.sequence_editor.strips if engine._owned(s, comp)]


def test_a_group_is_a_bus(comp):
    engine, seqsync, props = sub("engine"), sub("seqsync"), sub("props")
    scene = bpy.context.scene
    other, group = _grouped(comp)
    group[engine.BUS_VOLUME] = 0.5
    group[engine.BUS_PAN] = 0.4
    seqsync.sync_scene(scene)
    for obj in (comp, other):
        for name, strip in engine.layer_strips(scene, obj).items():
            item = props.find_layer_settings(obj.data, name)
            assert item.clip_volume == pytest.approx(1.0)  # the layer keeps its own
            assert strip.volume == pytest.approx(0.5)
            assert strip.pan == pytest.approx(min(1.0, item.clip_pan + 0.4))
    # The volume set on the meta-clip itself becomes the group's.
    group.volume = 0.5
    seqsync.sync_scene(scene)
    assert group.volume == 1.0 and group[engine.BUS_VOLUME] == pytest.approx(0.25)
    strip = next(iter(engine.layer_strips(scene, comp).values()))
    assert strip.volume == pytest.approx(0.25)
    # Exports too.
    result, _reads = engine.render_composition(comp, scene, stems=True)
    loud = np.abs(engine._clip_mix(comp, result)).max()
    quiet = np.abs(engine._clip_mix(comp, result, scene)).max()
    assert quiet < loud * 0.5
    # A muted group: its compositions are not rendered until it is heard again.
    group.mute = True
    assert engine.regenerate(comp) is None and engine.state(comp).get("muted_stale")
    group.mute = False
    seqsync.sync_scene(scene)
    assert not engine.state(comp).get("muted_stale")


def test_separating_groups(comp):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    other, group = _grouped(comp)
    editor = scene.sequence_editor
    # A group in a group; Alt+G on the inner one takes its compositions out.
    used = {s.channel for s in editor.strips}
    outer = editor.strips.new_meta("MetaStrip", engine._block_from(1, 1, used),
                                   int(group.left_handle))
    group.move_to_meta(outer)
    seqsync.sync_scene(scene)
    assert engine.is_group_meta(outer)
    for obj in (comp, other):
        engine.meta_strip(scene, obj).move_to_meta(outer)
    outer.strips.remove(group)
    seqsync.sync_scene(scene)
    assert comp[engine.GROUP_KEY] == outer[engine.GROUP_KEY] == other[engine.GROUP_KEY]
    # Alt+G on a composition's own clip is undone: its layers stay inside it.
    meta = engine.meta_strip(scene, comp)
    for strip in list(meta.strips):
        strip.move_to_meta(outer)
    outer.strips.remove(meta)
    seqsync.sync_scene(scene)
    meta = engine.meta_strip(scene, comp)
    assert meta is not None and meta.parent_meta() == outer
    assert all(s.parent_meta() == meta for s in engine.layer_strips(scene, comp).values())
    assert "non si separa" in seqsync.MESSAGES[-1]


def _layer_group(comp):
    """Ctrl+G on the clips of the first two layers, inside the composition's clip."""
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    names, meta = _meta_ready(comp)
    strips = engine.layer_strips(scene, comp)
    group_meta = meta.strips.new_meta("MetaStrip", 9, int(meta.left_handle))
    for name in names[:2]:
        strips[name].move_to_meta(group_meta)
    seqsync.sync_scene(scene)
    return names, meta, group_meta


def test_grouping_layer_clips_makes_a_group_of_layers(comp):
    engine, board = sub("engine"), sub("board")
    scene = bpy.context.scene
    names, meta, group_meta = _layer_group(comp)
    gp = comp.data
    name = group_meta[engine.LAYER_GROUP_KEY]
    group = gp.layer_groups.get(name)
    assert group is not None and not board.is_board_group(group)
    assert sorted(child.name for child in group.children) == sorted(names[:2])
    assert engine.meta_strip(scene, comp) == meta  # still one composition
    strips = engine.layer_strips(scene, comp)
    assert all(strips[n].parent_meta().name == group_meta.name for n in names[:2])
    assert group_meta.parent_meta().name == meta.name
    # A new sound keeps the group's clip, with its layers inside.
    engine.regenerate(comp, force=True)
    metas = engine.layer_group_metas(engine.meta_strip(scene, comp))
    assert list(metas) == [name]
    strips = engine.layer_strips(scene, comp)
    assert all(strips[n].parent_meta().name == metas[name].name for n in names[:2])
    # A group made on the board is a meta-clip too.
    assert len(engine.meta_sounds(engine.meta_strip(scene, comp))) == len(strips)


def test_a_group_of_layers_is_a_bus(comp):
    engine, seqsync, props = sub("engine"), sub("seqsync"), sub("props")
    scene = bpy.context.scene
    names, meta, group_meta = _layer_group(comp)
    engine.arrange(scene)
    name = group_meta[engine.LAYER_GROUP_KEY]
    item = props.find_layer_settings(comp.data, name)
    item.clip_volume = 0.5
    strips = engine.layer_strips(scene, comp)
    for n in names[:2]:
        own = props.find_layer_settings(comp.data, n).clip_volume
        assert strips[n].volume == pytest.approx(own * 0.5)
    seqsync.sync_scene(scene)  # not read back as a change of the layers
    assert props.find_layer_settings(comp.data, names[0]).clip_volume == pytest.approx(1.0)
    # The volume set on the group's clip becomes the group's.
    group_meta = engine.layer_group_metas(engine.meta_strip(scene, comp))[name]
    group_meta.volume = 0.5
    seqsync.sync_scene(scene)
    assert item.clip_volume == pytest.approx(0.25) and group_meta.volume == 1.0
    # Muting the group's clip mutes the group (and the other way round).
    group_meta.mute = True
    seqsync.sync_scene(scene)
    assert item.mute
    item.mute = False
    group_meta = engine.layer_group_metas(engine.meta_strip(scene, comp))[name]
    assert not group_meta.mute


def test_separating_a_group_of_layers(comp):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    names, meta, group_meta = _layer_group(comp)
    engine.arrange(scene)
    name = group_meta[engine.LAYER_GROUP_KEY]
    meta = engine.meta_strip(scene, comp)
    group_meta = engine.layer_group_metas(meta)[name]
    # Alt+G: the layers' clips come out, the group's clip is gone.
    for strip in list(group_meta.strips):
        strip.move_to_meta(meta)
    meta.strips.remove(group_meta)
    seqsync.sync_scene(scene)
    gp = comp.data
    assert gp.layer_groups.get(name) is None
    assert all(gp.layers[n].parent_group is None for n in names[:2])
    assert "sciolto" in seqsync.MESSAGES[-1]


def test_deleting_a_group_clip_mutes_the_group(comp):
    engine, seqsync, props = sub("engine"), sub("seqsync"), sub("props")
    scene = bpy.context.scene
    names, meta, group_meta = _layer_group(comp)
    engine.arrange(scene)
    name = group_meta[engine.LAYER_GROUP_KEY]
    meta = engine.meta_strip(scene, comp)
    engine._remove_strip(scene.sequence_editor, engine.layer_group_metas(meta)[name])
    seqsync.sync_scene(scene)
    item = props.find_layer_settings(comp.data, name)
    assert item.mute and comp.data.layer_groups.get(name) is not None
    item.mute = False
    engine.regenerate(comp)
    assert name in engine.layer_group_metas(engine.meta_strip(scene, comp))


def test_eye_of_a_group_and_of_its_layers_go_together(comp):
    props, board = sub("props"), sub("board")
    gp = comp.data
    gp.layers.active = gp.layers["Livello 2"]
    assert bpy.ops.gp2m.add_group() == {"FINISHED"}
    gp.layers.active = gp.layers["Livello 1"]
    assert bpy.ops.gp2m.move_to_group(group="Gruppo 1") == {"FINISHED"}
    group = gp.layer_groups["Gruppo 1"]
    settings = props.find_layer_settings(gp, "Gruppo 1")
    inner = [props.find_layer_settings(gp, n) for n in ("Livello 1", "Livello 2")]
    # The group's eye closes the eyes of its layers, and opens them again.
    settings.hidden = True
    assert group.hide and all(gp.layers[n].hide for n in ("Livello 1", "Livello 2"))
    assert all(s.hidden for s in inner) and not gp.layers["Livello 3"].hide
    settings.hidden = False
    assert not group.hide and not any(s.hidden for s in inner)
    # All its layers hidden: the group too; one shown again: the group is shown.
    inner[0].hidden = True
    assert not group.hide
    inner[1].hidden = True
    assert group.hide and settings.hidden
    inner[0].hidden = False
    assert not group.hide and gp.layers["Livello 2"].hide
    assert not board.is_hidden(gp.layers["Livello 1"])
    # Copying a layer's settings does not carry its eye.
    assert "hidden" in props._COPY_SKIP


def test_layer_list_eye_and_lock_come_first(comp):
    props = sub("props")
    gp = comp.data
    gp.layers.active = gp.layers["Livello 2"]
    assert bpy.ops.gp2m.add_group() == {"FINISHED"}
    props.ensure_layer_settings(gp)
    ui_list = bpy.types.GP2M_UL_layers
    for name in ("Gruppo 1", "Livello 2", "Livello 1"):
        log = []
        item = props.find_layer_settings(gp, name)
        ui_list.draw_item(None, bpy.context, MockLayout(log), gp, item, 0, gp,
                          "gp2m_layer_index")
        assert [entry[1] for entry in log[:2]] == ["hidden", "lock"], name


def test_group_icon_and_clip_share_the_color(comp):
    engine, seqsync, props, ui = sub("engine"), sub("seqsync"), sub("props"), sub("ui")
    scene = bpy.context.scene
    names, meta, group_meta = _layer_group(comp)
    engine.arrange(scene)
    name = group_meta[engine.LAYER_GROUP_KEY]
    item = props.find_layer_settings(comp.data, name)
    group = comp.data.layer_groups[name]
    icons = bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items.keys()
    assert item.color_assigned and item.color != "NONE"  # a group gets a color too
    # The group's color: its Grease Pencil group, its clip and its icon.
    item.color = "COLOR_03"
    clip = engine.layer_group_metas(engine.meta_strip(scene, comp))[name]
    assert group.color_tag == "COLOR3" and clip.color_tag == "COLOR_03"
    assert ui.group_icon(item) == "LAYERGROUP_COLOR_03" and ui.group_icon(item) in icons
    # Colored in the Sequencer: the group takes it.
    clip.color_tag = "COLOR_05"
    seqsync.sync_scene(scene)
    assert item.color == "COLOR_05" and group.color_tag == "COLOR5"
    # Gray has no group color: the plain icon.
    item.color = "COLOR_09"
    assert group.color_tag == "NONE" and ui.group_icon(item) == "GREASEPENCIL_LAYER_GROUP"
    assert "GREASEPENCIL_LAYER_GROUP" in icons
    # A new sound keeps the clip's color.
    engine.regenerate(comp, force=True)
    engine.arrange(scene)
    assert engine.layer_group_metas(engine.meta_strip(scene, comp))[name].color_tag == "COLOR_09"


def test_composition_in_and_out(comp):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60), material_index=0)
    engine.regenerate(comp, force=True)
    engine.arrange(scene)
    s = comp.gp2m
    fps = scene.render.fps / scene.render.fps_base
    assert s.frame_in == scene.frame_start
    assert s.frame_out == scene.frame_start + round(s.length * fps) - 1
    key = engine.state(comp).get("key")
    # In: the clip moves, the sound stays.
    s.frame_in = scene.frame_start + 48
    assert s.start_delay == pytest.approx(48 / fps)
    start = min(st.content_start for st in engine.composition_strips(scene, comp))
    assert start == scene.frame_start + 48 and s.frame_in == start
    assert engine.state(comp).get("key") == key
    # Out: longer.
    s.frame_out = s.frame_in + round(10 * fps) - 1
    assert s.length == pytest.approx(10.0)
    # Dragging the clip in the Sequencer moves the In.
    meta = engine.meta_strip(scene, comp) or engine.top_strip(scene, comp)
    meta.content_start = meta.content_start + 24
    seqsync.sync_scene(scene)
    assert s.frame_in == scene.frame_start + 72
    # Aligned to a video clip (here a color strip) of the Sequencer.
    video = scene.sequence_editor.strips.new_effect("Video", "COLOR", 20,
                                                    frame_start=200, length=96)
    scene.sequence_editor.active_strip = video
    bpy.context.view_layer.objects.active = comp
    assert bpy.ops.gp2m.fit_to_strip() == {"FINISHED"}
    assert s.frame_in == 200 and s.frame_out == 295
    assert s.length == pytest.approx(96 / fps)
    scene.sequence_editor.strips.remove(video)


def test_reordering_clips_inside_a_group_of_layers(comp):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    names, meta, group_meta = _layer_group(comp)
    engine.arrange(scene)
    name = group_meta[engine.LAYER_GROUP_KEY]
    group = comp.data.layer_groups[name]
    before = [child.name for child in group.children]
    strips = engine.layer_strips(scene, comp)
    low, high = strips[before[0]], strips[before[1]]
    low.channel, high.channel = 5, 6
    high.channel = 1
    low.channel = 2
    seqsync.sync_scene(scene)
    assert [child.name for child in group.children] == before[::-1]


def test_undo_brings_back_a_group(addon):
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    comp = _fresh(addon)
    bpy.ops.ed.undo_push(message="before")
    other, group = _grouped(comp)
    key = group[engine.GROUP_KEY]
    name = comp.name
    bpy.ops.ed.undo_push(message="grouped")
    bpy.ops.ed.undo()
    comp = bpy.data.objects[name]
    scene = bpy.context.scene
    assert comp.get(engine.GROUP_KEY) is None
    assert engine.find_group(scene.sequence_editor, key) is None
    bpy.ops.ed.redo()
    comp = bpy.data.objects[name]
    scene = bpy.context.scene
    seqsync.sync_scene(scene)
    assert comp.get(engine.GROUP_KEY) == key
    assert engine.meta_strip(scene, comp).parent_meta()[engine.GROUP_KEY] == key


# --- 0.0.28: less lag while drawing --------------------------------------------------

def _stems_of(engine, scene, comp):
    return {name: read_wav(bpy.path.abspath(strip.sound.filepath))[1]
            for name, strip in engine.layer_strips(scene, comp).items()}


def test_background_render_makes_the_same_sound(comp):
    engine = sub("engine")
    scene = bpy.context.scene
    add_stroke(comp, 0, line(comp, 0.5, 2.5, 60))
    add_stroke(comp, 1, line(comp, 1.0, 3.0, 67), material_index=1)
    engine.regenerate(comp, force=True)
    expected = _stems_of(engine, scene, comp)
    key = engine.state(comp)["key"]
    add_stroke(comp, 2, line(comp, 3.0, 4.0, 64), material_index=2)  # then taken away
    engine.regenerate(comp)
    layer = sub("board").user_layers(comp.data)[2]
    drawing = layer.frames[0].drawing
    drawing.remove_strokes(indices=[len(drawing.strokes) - 1])
    engine.regenerate_background(comp)
    assert engine.wait_background()
    if bpy.app.timers.is_registered(engine._apply_tick):
        bpy.app.timers.unregister(engine._apply_tick)
    assert engine.state(comp)["key"] == key
    got = _stems_of(engine, scene, comp)
    assert set(got) == set(expected)
    for name, audio in expected.items():
        assert np.array_equal(got[name], audio)


def test_an_older_background_render_is_dropped(comp):
    engine = sub("engine")
    add_stroke(comp, 0, line(comp, 0.5, 2.5, 60))
    engine.regenerate_background(comp)
    old = engine._pending[-1]
    add_stroke(comp, 0, line(comp, 3.0, 4.0, 72))
    engine.regenerate(comp)  # a newer render (e.g. Rigenera) wins
    key = engine.state(comp)["key"]
    assert not old.current()
    assert engine.wait_background()
    if bpy.app.timers.is_registered(engine._apply_tick):
        bpy.app.timers.unregister(engine._apply_tick)
    assert engine.state(comp)["key"] == key
    assert engine.state(comp)["stats"]["notes"] == 2


def test_drawing_does_not_check_the_layers_again(comp, monkeypatch):
    """Strokes drawn or sculpted do not run the layer settings check (only layers
    added, renamed, moved or removed do)."""
    handlers = sub("handlers")
    bpy.context.view_layer.update()
    calls = []
    monkeypatch.setattr(handlers, "request_layer_sync", lambda data: calls.append(data.name))
    handlers.layers_changed(comp.data)  # what was seen last
    add_stroke(comp, 0, line(comp, 0.5, 1.5, 62))
    bpy.context.view_layer.update()
    assert calls == []
    layer = sub("board").user_layers(comp.data)[1]
    layer.name = "Rinominato"
    comp.data.update_tag()
    bpy.context.view_layer.update()
    assert calls == [comp.data.name]
    assert not handlers.brush_running()


@pytest.mark.parametrize("setup", ["sections", "one_strip", "only_active"])
def test_background_render_in_every_mode(comp, setup):
    engine = sub("engine")
    add_stroke(comp, 0, line(comp, 0.5, 2.5, 60))
    add_stroke(comp, 1, line(comp, 1.0, 3.0, 67), material_index=1)
    if setup == "sections":
        add_stroke(comp, 0, line(comp, 0.5, 1.5, 72), frame=bpy.context.scene.frame_start + 48)
        comp.gp2m.use_sections = True
    elif setup == "one_strip":
        comp.gp2m.layer_channels = False
    else:
        comp.gp2m.auto_active_layer = True
    engine.regenerate(comp, force=True)
    add_stroke(comp, 0, line(comp, 3.0, 3.5, 64))
    engine.regenerate_background(comp, only_active=setup == "only_active")
    assert engine.wait_background()
    if bpy.app.timers.is_registered(engine._apply_tick):
        bpy.app.timers.unregister(engine._apply_tick)
    st = engine.state(comp)
    assert st["error"] is None
    key = st["key"]
    assert st["stats"]["only_active"] == (setup == "only_active")
    engine.regenerate(comp)  # the same strokes, computed here: the same sound
    assert engine.state(comp)["key"] == key


# --- Ctrl+Z / Ctrl+Shift+Z ---------------------------------------------------------
#
# Blender's undo gives back the data of an Undo step all together (in background mode
# there is no undo stack, so the tests put back what the step holds by hand and call
# the undo handler). The steps are saved right after the action, before the add-on
# follows it: the Python side then remembers the moment left, the file the step.


def _undo_to(values):
    """Put back custom properties and settings as an Undo step would, then run the
    add-on's undo handler."""
    for (owner, attr), value in values.items():
        if attr.startswith("["):
            owner[attr[2:-2]] = value
        else:
            setattr(owner, attr, value)
    sub("handlers").on_undo_redo()


def test_undo_of_a_longer_composition_does_not_shorten_it_again(comp):
    """Rig 'durata' dragged, Ctrl+Z: the meta-clip given back is not read as a clip
    trimmed in the Sequencer (it came back 8 - 1.29 s long, Ctrl+Shift+Z 9.29 + 1.29)."""
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    comp.gp2m.follow_scene = False
    _names, meta = _meta_ready(comp)
    step = {(comp, '["gp2m_sync"]'): comp["gp2m_sync"], (comp.gp2m, "length"): comp.gp2m.length}
    end = meta.right_handle
    comp.gp2m.length = 10.0
    engine.regenerate(comp)
    engine.arrange(scene)
    assert engine.meta_strip(scene, comp).right_handle > end
    engine.meta_strip(scene, comp).right_handle = end  # the clip of the step
    _undo_to(step)
    assert comp.gp2m.length == pytest.approx(8.0)
    assert not seqsync.sync_scene(scene)
    engine.regenerate(comp)
    assert comp.gp2m.length == pytest.approx(8.0)
    assert engine.meta_strip(scene, comp).right_handle == end


def test_redo_of_a_clip_moved_in_the_sequencer_keeps_the_move(comp):
    """G on the composition's clip, Ctrl+Z, Ctrl+Shift+Z: the step holds the moved clip
    with "Parte dopo" not yet read back; it is read back again (the clip went back)."""
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    _names, meta = _meta_ready(comp)
    before = comp["gp2m_sync"]
    meta.channel = meta.channel  # (the clip as it is)
    meta.content_start = meta.content_start + 12
    step = {(comp, '["gp2m_sync"]'): before, (comp.gp2m, "start_delay"): 0.0}
    assert seqsync.sync_scene(scene)
    fps = scene.render.fps / scene.render.fps_base
    assert comp.gp2m.start_delay == pytest.approx(12 / fps, abs=1e-3)
    moved = engine.meta_strip(scene, comp).content_start
    _undo_to(step)  # Ctrl+Shift+Z: the moved clip, "Parte dopo" 0, the place of before
    # (setting "Parte dopo" from Python placed the clip again: Undo gives it back moved)
    engine.meta_strip(scene, comp).content_start = moved
    sub("handlers").on_undo_redo()
    assert comp.gp2m.start_delay == pytest.approx(12 / fps, abs=1e-3)
    assert engine.meta_sounds(engine.meta_strip(scene, comp))[0].content_start \
        == scene.frame_start + 12


def test_composition_clip_mute_follows_the_sequencer(comp):
    """H / Alt+H on the composition's clip mutes / unmutes the composition (the clip
    was unmuted again by the add-on)."""
    engine, seqsync = sub("engine"), sub("seqsync")
    scene = bpy.context.scene
    _names, meta = _meta_ready(comp)
    meta.mute = True
    assert seqsync.sync_scene(scene)
    assert comp.gp2m.mute and engine.meta_strip(scene, comp).mute
    engine.regenerate(comp)
    assert engine.meta_strip(scene, comp).mute
    engine.meta_strip(scene, comp).mute = False
    assert seqsync.sync_scene(scene)
    assert not comp.gp2m.mute


def test_undo_of_durata_with_follow_scene(comp):
    """'Segui In/Out della scena': the step of a new Durata holds the scene End of
    before (it follows a moment later). Ctrl+Z / Ctrl+Shift+Z to it must read "the
    Durata changed", not "the End changed" (Ctrl+Z went back two steps)."""
    engine = sub("engine")
    scene = bpy.context.scene
    comp.gp2m.follow_scene = True
    engine.link_composition(comp, scene)
    engine.regenerate(comp)
    engine.arrange(scene)
    end = scene.frame_end
    step = {(scene, '["gp2m_linked_range"]'): list(scene["gp2m_linked_range"]),
            (comp, '["gp2m_linked_frames"]'): comp["gp2m_linked_frames"],
            (scene, "frame_end"): end, (comp.gp2m, "length"): 12.0}
    comp.gp2m.length = 12.0
    engine.arrange(scene)
    assert scene.frame_end > end
    comp.gp2m.length = 4.0  # another step, then back to the one of "Durata 12"
    engine.arrange(scene)
    _undo_to(step)
    assert comp.gp2m.length == pytest.approx(12.0)
    fps = scene.render.fps / scene.render.fps_base
    assert scene.frame_end == scene.frame_start + round(12.0 * fps) - 1
    comp.gp2m.follow_scene = False


def test_undo_gives_back_the_grid_of_the_settings(comp):
    """A step saved before the grid followed new settings (it waits a moment): after
    Ctrl+Z / Ctrl+Shift+Z the grid is built again for the settings given back."""
    board = sub("board")
    assert board.board_current(comp)
    comp.gp2m.octaves = comp.gp2m.octaves + 1  # the rebuild waits (a timer)
    assert not board.board_current(comp)
    sub("handlers").on_undo_redo()
    board._rebuild_pending()
    assert board.board_current(comp)


def test_sound_files_stay_for_undo(comp, tmp_path):
    """Files no strip plays any more stay on disk for a while: Ctrl+Z gives back
    strips that play them (a muted layer is not rendered again: 'missing file')."""
    engine = sub("engine")
    engine._trash.clear()
    paths = []
    for i in range(5):
        path = tmp_path / f"s{i}.wav"
        path.write_bytes(b"x" * 10)
        paths.append(str(path))
    user = bpy.context.scene.sequence_editor_create().strips.new_sound(
        "keep", paths[0], 30, 1)
    for path in paths:
        engine._forget_file(path)
    assert all(os.path.exists(path) for path in paths)
    engine._empty_trash(files=2)  # the oldest go, never one a strip plays
    assert [os.path.exists(path) for path in paths] == [True, False, False, False, True]
    engine._remove_strip(bpy.context.scene.sequence_editor, user)
    engine._trash.clear()


def test_undo_tick_changes_every_step(comp):
    """Data the add-on changes after a step was saved must never be kept by Ctrl+Z as
    'equal in both steps' (Blender crashed): a counter keeps them different."""
    handlers, board = sub("handlers"), sub("board")
    handlers._tick_names[0] = 0.0
    ids = [bpy.context.scene, comp, comp.data, board.grid_object(comp)]
    before = [id_block.get("gp2m_undo_tick", 0) for id_block in ids]
    handlers.tick_undo()
    after = [id_block.get("gp2m_undo_tick", 0) for id_block in ids]
    assert all(a != b for a, b in zip(before, after))
    assert "gp2m_undo_tick" in comp.bl_rna.properties  # out of Custom Properties


def test_redo_of_a_layer_moved_on_the_board_keeps_the_move(comp):
    """"Sposta livello giù", Ctrl+Z, Ctrl+Shift+Z: the step can hold the moved layers
    with their clips not placed again yet; those clips are not read as clips moved back
    in the Sequencer (the layers went back to the order of before)."""
    engine = sub("engine")
    scene = bpy.context.scene
    names, _meta = _meta_ready(comp)
    sync = comp["gp2m_sync"]
    gp = comp.data
    gp.layers.move(gp.layers[names[0]], "UP")  # the layers of the step, clips as before
    moved = [layer.name for layer in sub("board").user_layers(gp)]
    assert moved != list(names)
    before = engine.clip_order(comp)[""]
    _undo_to({(comp, '["gp2m_sync"]'): sync})
    assert [layer.name for layer in sub("board").user_layers(gp)] == moved
    assert engine.clip_order(comp)[""] != before  # the clips followed the layers


# --- Composizione Bit ----------------------------------------------------------------

@pytest.fixture
def bit(addon):
    assert bpy.ops.gp2m.add_composition(kind="BEAT") == {"FINISHED"}
    obj = bpy.context.view_layer.objects.active
    yield obj
    sub("engine")._state.pop(obj.name, None)


def _lane_z(obj, lane, where=0.5):
    return (lane + where) * sub("beat").lane_height(obj.gp2m)


def test_bit_composition_has_eight_lanes_of_percussion(bit):
    beat, board = sub("beat"), sub("board")
    s = bit.gp2m
    assert bit.name.startswith("Composizione Ritmica")
    assert s.kind == "BEAT" and s.lanes == 8 and len(s.lane_drums) == 8
    # The lanes start empty ("Vuota"): the percussions come when they are added.
    assert beat.lane_drums(s) == [beat.EMPTY] * 8
    assert beat.lane_label(beat.EMPTY) == "Vuota"
    # As tall as the three octaves of a note board (630 design px).
    assert board.dimensions(s)[2] == pytest.approx(36 * s.row_height)
    gp = _grid(bit)
    names = {m.name for m in gp.materials}
    assert {"GP2M Corsia", "GP2M Corsia alterna", "GP2M Bordo corsia",
            "GP2M Fondo corsie"} <= names
    assert len(gp.layers["GP2M Tasti"].frames[0].drawing.strokes) == 0  # no piano
    # 7 borders between the 8 lanes, on the left panel and on the grid, + 2 outlines.
    assert len(gp.layers["GP2M Righe"].frames[0].drawing.strokes) == 2 * 7 + 2
    assert len(gp.layers["GP2M Etichette"].frames[0].drawing.strokes) > 8  # the names
    assert board.board_materials_ok(bit)


def test_bit_lane_chooses_the_drum_whatever_the_height(bit):
    engine, beat = sub("engine"), sub("beat")
    s = bit.gp2m
    s.time_grid = "OFF"
    s.lane_drums[0].drum, s.lane_drums[1].drum = "KICK", "SNARE"
    # Kick at the bottom of its lane, then at the top: the same hit.
    add_stroke(bit, 0, [(0.5 * s.seconds_width, _lane_z(bit, 0, 0.1)),
                        (0.6 * s.seconds_width, _lane_z(bit, 0, 0.2))])
    add_stroke(bit, 0, [(1.5 * s.seconds_width, _lane_z(bit, 0, 0.9)),
                        (1.6 * s.seconds_width, _lane_z(bit, 0, 0.8))])
    # A slanted stroke in the snare lane is one snare hit.
    add_stroke(bit, 0, [(2.5 * s.seconds_width, _lane_z(bit, 1, 0.05)),
                        (3.5 * s.seconds_width, _lane_z(bit, 1, 0.95))])
    result = engine.regenerate(bit)
    hits = sorted((round(n.start, 1), n.instrument, n.pitch) for n in result.notes)
    assert [h[1] for h in hits] == ["KICK", "KICK", "SNARE"]
    assert hits[0][2] == hits[1][2]  # the height inside the lane changes nothing
    # The pen's instrument does not matter: the lane does.
    s.lane_drums[0].drum = "CLAP"
    result = engine.regenerate(bit)
    assert sorted(n.instrument for n in result.notes) == ["CLAP", "CLAP", "SNARE"]
    assert beat.lane_drums(s)[0] == "CLAP"


def test_bit_kits_and_ready_rhythms(bit):
    beat, engine = sub("beat"), sub("engine")
    s = bit.gp2m
    # On an empty board a kit fills the lanes, kick on the floor; another one swaps the parts.
    assert bpy.ops.gp2m.beat_kit(kit="ROCK") == {"FINISHED"}
    assert beat.lane_drums(s)[:2] == ["S_RK_KICK", "S_RK_SNARE"]
    s.lane_drums[7].drum = "S_BONGO"
    assert bpy.ops.gp2m.beat_kit(kit="JAZZ") == {"FINISHED"}
    assert beat.lane_drums(s)[:2] == ["S_JZ_KICK", "S_JZ_SNARE"]
    assert beat.lane_drums(s)[7] == "S_BONGO" and beat.kit_of(beat.lane_drums(s)) == "JAZZ"
    # Every rhythm plays all its hits with its own kit, and takes the place of the one before.
    add_stroke(bit, 0, [(0.5 * s.seconds_width, _lane_z(bit, 7)),
                        (0.6 * s.seconds_width, _lane_z(bit, 7))])
    assert bpy.ops.gp2m.beat_groove(groove="JAZZ") == {"FINISHED"}
    for groove in ("EPIC", "ROCK"):
        s.lane_drums[7].drum = "S_BONGO"
        assert bpy.ops.gp2m.beat_kit(kit=beat.GROOVES[groove]["kit"]) == {"FINISHED"}
        assert bpy.ops.gp2m.beat_groove(groove=groove) == {"FINISHED"}
        notes = [n for n in engine.regenerate(bit).notes if n.instrument != "S_BONGO"]
        expected = beat.groove_hits(groove, s.length * s.bpm / 60)
        assert sorted(n.instrument for n in notes) == sorted(h[1] for h in expected)
        starts = sorted(n.start for n in notes)
        assert np.allclose(starts, sorted(h[0] * 60 / s.bpm for h in expected), atol=0.01)
    names = [layer.name for layer in bit.data.layers]
    assert "Rock" in names and "Cinema epico" not in names
    assert [i.groove for i in bit.data.gp2m_layers if i.groove] == ["ROCK"]


def test_bit_empty_lanes_are_silent_and_added_percussions_fill_them(bit):
    engine, beat, board = sub("engine"), sub("beat"), sub("board")
    s = bit.gp2m
    s.time_grid = "OFF"
    add_stroke(bit, 0, [(0.5 * s.seconds_width, _lane_z(bit, 7)),
                        (0.6 * s.seconds_width, _lane_z(bit, 7))])
    assert engine.regenerate(bit).notes == []  # every lane is "Vuota"
    slots = len(bit.material_slots)
    # Added percussions go in the empty lanes from the top, no new pen.
    assert bpy.ops.gp2m.add_instrument(instrument="KICK") == {"FINISHED"}
    assert bpy.ops.gp2m.add_instrument(instrument="HIHAT") == {"FINISHED"}
    assert beat.lane_drums(s)[::-1][:3] == ["KICK", "HIHAT", beat.EMPTY]
    assert len(bit.material_slots) == slots
    assert [n.instrument for n in engine.regenerate(bit).notes] == ["KICK"]
    # A melodic instrument has no place on the rhythm board.
    assert bpy.ops.gp2m.add_instrument(instrument="EPIANO") == {"CANCELLED"}
    # The names on the board follow.
    board.rebuild(bit)
    signature = _grid(bit)[board.BOARD_KEY]
    assert "KICK,HIHAT" in ",".join(beat.lane_drums(s)[::-1]) and "HIHAT" in signature
    # Emptied again: silent, the stroke stays.
    assert bpy.ops.gp2m.lane_drum(lane=7) == {"FINISHED"}
    assert beat.lane_drums(s)[7] == beat.EMPTY
    assert engine.regenerate(bit).notes == []
    # Every lane taken: the next one goes on a new lane on top.
    for lane in range(8):
        s.lane_drums[lane].drum = "CLAP"
    assert bpy.ops.gp2m.add_instrument(instrument="RIM") == {"FINISHED"}
    assert s.lanes == 9 and beat.lane_drums(s)[8] == "RIM"


def test_rhythm_window_groups_the_percussions_and_plays_them_before_drawing(bit):
    beat, families, keyboard = sub("beat"), sub("families"), sub("keyboard")
    s = bit.gp2m
    titles = [f.title for f in families.RHYTHM]
    assert titles[:3] == ["Batteria acustica", "Batteria jazz", "Batteria jazz (spazzole)"]
    assert titles[titles.index("Colpi da cinema") + 1] == "Percussioni intonate"
    # The lane menu: "Vuota", then one heading per group with its instruments.
    items = s.lane_drums[0].bl_rna.properties["drum"].enum_items
    names = [i.identifier for i in items]
    assert names[0] == beat.EMPTY and {"S_AC_KICK", "S_BR_STIR", "KICK", "S_MARIMBA"} <= set(names)
    # Acoustic kit, brushes and tuned percussions go in the lanes too.
    for ident in ("S_AC_KICK", "S_BR_SNARE", "S_MARIMBA"):
        assert bpy.ops.gp2m.add_instrument(instrument=ident) == {"FINISHED"}
    assert beat.lane_drums(s)[::-1][:3] == ["S_AC_KICK", "S_BR_SNARE", "S_MARIMBA"]
    s.time_grid = "OFF"
    add_stroke(bit, 0, [(0.5 * s.seconds_width, _lane_z(bit, 7)),
                        (0.6 * s.seconds_width, _lane_z(bit, 7))])
    assert [n.instrument for n in sub("engine").regenerate(bit).notes] == ["S_AC_KICK"]
    # Heard without drawing: the lane's play button, and the computer keyboard (A = Corsia 1).
    assert bpy.ops.gp2m.preview_lane(lane=7) == {"FINISHED"}
    assert bpy.ops.gp2m.preview_lane(lane=0) == {"CANCELLED"}  # an empty lane
    assert keyboard._lane_pitch(bit, 0) == -1 - 7
    assert keyboard._lane_pitch(bit, 8) is None
    # A hit recorded from the keyboard goes in its lane.
    scene = bpy.context.scene
    assert keyboard.record_stroke(bit, scene, 0, 1.0, 1.2, 0, lane=7) == 1
    assert sorted(n.instrument for n in sub("engine").regenerate(bit).notes) == \
        ["S_AC_KICK", "S_AC_KICK"]


def test_preview_under_a_transform_leaves_the_drawing_arrays_alone(bit):
    """Alt+S (and G, R, S) in Edit Mode write into the arrays of the drawing: the notes
    previewed meanwhile must come from the evaluated strokes, because reading the
    drawn ones from Python gives the drawing new arrays (copy-on-write) and the
    transform went on writing into freed memory (Blender crashed)."""
    engine = sub("engine")
    s = bit.gp2m
    s.lane_drums[0].drum = "KICK"
    bpy.context.scene.gp2m_timeline.enabled = True
    add_stroke(bit, 0, [(0.5 * s.seconds_width, _lane_z(bit, 0)),
                        (0.6 * s.seconds_width, _lane_z(bit, 0))])
    drawing = bit.data.layers["Livello 1"].frames[0].drawing

    def shared_then_pointer():
        drawing.tag_positions_changed()
        bit.data.update_tag()
        bpy.context.evaluated_depsgraph_get().update()  # the evaluated copy shares them

    shared_then_pointer()
    before = drawing.attributes["radius"].data[0].as_pointer()
    shared_then_pointer()
    assert engine.evaluated_preview_ok(bit)
    assert engine.preview_timeline(bit, evaluated=True)
    assert drawing.attributes["radius"].data[0].as_pointer() == before
    assert len(engine.state(bit)["timeline"]["notes"]) == 1


def test_bit_lanes_grow_and_shrink_without_moving_the_drawing(bit):
    board, beat = sub("board"), sub("beat")
    s = bit.gp2m
    for lane, drum in enumerate(("KICK", "SNARE", "CLAP", "TOM", "RIM", "HIHAT", "OPENHAT",
                                 "CRASH")):
        s.lane_drums[lane].drum = drum
    add_stroke(bit, 0, [(1.0, _lane_z(bit, 0)), (1.2, _lane_z(bit, 0))])
    point = bit.data.layers["Livello 1"].frames[0].drawing.strokes[0].points[0]
    world = bit.matrix_world @ point.position
    drums = beat.lane_drums(s)
    assert board.shift_keys(bit, "BOTTOM", 2) == 2  # two lanes below
    assert s.lanes == 10
    after = bit.matrix_world @ bit.data.layers["Livello 1"].frames[0].drawing.strokes[0] \
        .points[0].position
    assert (after - world).length < 1e-3  # float32 positions
    assert beat.lane_drums(s)[2:] == drums  # every lane kept its drum
    assert board.shift_keys(bit, "BOTTOM", -2) == -2
    assert beat.lane_drums(s) == drums
    assert board.shift_keys(bit, "TOP", -3) == -3 and s.lanes == 5
    assert board.shift_keys(bit, "TOP", 3) == 3
    assert beat.lane_drums(s) == drums  # hidden lanes come back with their drum
    assert board.key_steps(s, "TOP", 20) == beat.MAX_LANES - s.lanes
    assert board.shift_octaves(bit, "TOP", 1) == 1 and s.lanes == 9  # the + button


# --- Origin on the C4 dot, tabs behind the window --------------------------------------

def test_origin_is_on_the_c4_dot_and_keys_below_do_not_move_anything(comp):
    from mathutils import Vector
    board, engine = sub("board"), sub("engine")
    s = comp.gp2m
    assert s.origin_version == board.ORIGIN_VERSION
    u = board.unit(s)
    kx0 = board.keyboard_box(s)[0]
    dot = [(z0 + z1) / 2.0 for z0, z1, midi in board.white_keys(s) if midi == 60][0]
    assert board.origin(s) == pytest.approx((kx0 + board.DOT_X * u, dot))
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 64))
    stroke = board.user_layers(comp.data)[0].frames[0].drawing.strokes[0]
    before_world = comp.matrix_world.copy()
    before = [tuple(p.position) for p in stroke.points]
    assert board.shift_keys(comp, "BOTTOM", 5) == 5  # the board grows downwards only
    assert comp.matrix_world == before_world
    assert [tuple(p.position) for p in stroke.points] == before
    assert [n.pitch for n in engine.regenerate(comp).notes] == [64]
    # The octave of C4 cannot be hidden, from below or from above.
    assert board.shift_keys(comp, "BOTTOM", -100) == -(60 - 43)
    assert s.low_note == 60
    assert board.shift_keys(comp, "TOP", -100) <= 0 and s.low_note + board.span(s) >= 72
    s.low_note = 72  # the slider too: back to C4
    assert s.low_note == 60
    ox, oz = board.origin(s)
    assert (board.board_matrix(comp) @ Vector((ox, 0.0, oz))
            - comp.matrix_world.translation).length < 1e-5


def test_reading_follows_the_composition_wherever_it_is(comp):
    engine = sub("engine")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 67))
    notes = [(round(n.start, 3), n.pitch) for n in engine.regenerate(comp).notes]
    comp.location = (12.0, -3.0, 40.0)
    comp.rotation_euler = (0.4, 0.3, 1.2)
    bpy.context.view_layer.update()
    assert [(round(n.start, 3), n.pitch) for n in engine.regenerate(comp).notes] == notes


def test_old_composition_takes_the_new_origin_without_moving(comp):
    board, engine = sub("board"), sub("engine")
    s = comp.gp2m
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 62))
    notes = [n.pitch for n in engine.regenerate(comp).notes]
    # As a file of 0.0.33: origin on the board's corner.
    ox, oz = board.origin(s)
    board._move_drawing(comp, ox, oz)
    s.origin_version = 0
    bpy.context.view_layer.update()
    point = board.user_layers(comp.data)[0].frames[0].drawing.strokes[0].points[0]
    world = comp.matrix_world @ point.position
    assert [n.pitch for n in engine.regenerate(comp).notes] == notes
    board.rebuild(comp)
    bpy.context.view_layer.update()
    assert s.origin_version == board.ORIGIN_VERSION
    assert (comp.matrix_world @ point.position - world).length < 1e-3
    assert [n.pitch for n in engine.regenerate(comp).notes] == notes


def test_tabs_are_drawn_behind_the_window_and_the_board_lets_clicks_through(comp):
    board = sub("board")
    grid = board.grid_object(comp)
    assert grid.hide_select  # a click picks the composition (its catch area)
    names = [layer.name for layer in grid.data.layers]
    assert names.index("GP2M Linguette") < names.index("GP2M Sfondo")  # under the window
    tabs = grid.data.layers["GP2M Linguette"].frames[0].drawing
    assert len(tabs.strokes) == 4 + 3 * 8  # 3 grips with 8 dots, the name's tab
    catch = comp.data.layers[board.CATCH_LAYER].frames[0].drawing
    assert len(catch.strokes) == 1


def test_percussion_preview_repeats_the_hit(addon):
    keyboard, synth = sub("keyboard"), sub("synth")
    assert keyboard.preview_hits(0.3) == (3, 0.3) and keyboard.preview_hits(1.2)[0] == 2
    assert keyboard.preview_hits(6.0)[0] == 1
    buffer, seconds = keyboard.hits_buffer("KICK")
    count, every = keyboard.preview_hits(synth.get_instrument("KICK").length)
    assert count == 3 and seconds == pytest.approx(len(buffer) / 44100)
    step = int(every * 44100)
    for i in range(count):  # a hit at the start of every step
        assert np.abs(buffer[i * step:i * step + 2000]).max() > 0.1


def test_audio_latency_shown_and_reduced(comp):
    """0.0.43: Blender mixes the sound ahead in blocks (Mixing Buffer): with a large
    buffer the sound is heard after the picture. The Ascolto panel says so and one
    button makes it small (and playback follow the audio)."""
    ui, operators = sub("ui"), sub("operators")
    system = bpy.context.preferences.system
    scene = bpy.context.scene
    before = (system.audio_mixing_buffer, scene.sync_mode)
    try:
        system.audio_mixing_buffer = "SAMPLES_4096"
        scene.sync_mode = "NONE"
        assert operators.audio_latency(bpy.context) > 0.08
        log = []
        ui.draw_latency(MockLayout(log), scene)
        assert ("operator", "gp2m.low_latency") in log
        assert bpy.ops.gp2m.low_latency() == {"FINISHED"}
        assert system.audio_mixing_buffer == operators.LOW_LATENCY_BUFFER
        assert scene.sync_mode == "AUDIO_SYNC"
        assert operators.audio_latency(bpy.context) < 0.015
        log = []
        ui.draw_latency(MockLayout(log), scene)
        assert not log  # nothing to say any more
    finally:
        system.audio_mixing_buffer, scene.sync_mode = before


def test_attack_on_time_preference_reaches_the_sound(addon):
    preferences = bpy.context.preferences.addons[MODULE].preferences
    prefs = sub("prefs")
    assert preferences.attack_on_time and prefs.get_mapping().on_time
    preferences.attack_on_time = False
    try:
        assert not prefs.get_mapping().on_time
    finally:
        preferences.attack_on_time = True



def test_quantize_and_legato_strength_reach_the_sound(comp):
    """0.0.44: Forza quantizzazione (composition) and Forza del legato (layer)."""
    engine, props = sub("engine"), sub("props")
    add_stroke(comp, 0, line(comp, 1.0, 1.5, 60))
    add_stroke(comp, 0, line(comp, 1.5, 2.0, 64))
    settings = props.find_layer_settings(comp.data, "Livello 1")
    settings.mode = "LEGATO"
    assert engine.board_spec(comp.gp2m).quantize == 1.0
    tied = engine.regenerate(comp)
    comp.gp2m.quantize_strength = 0.5
    assert engine.board_spec(comp.gp2m).quantize == 0.5
    settings.legato_strength = 0.0
    detached = engine.regenerate(comp)
    assert detached.key != tied.key and detached.voice_count == tied.voice_count == 1
    log = []
    sub("ui").draw_layer_reading(MockLayout(log), settings)
    assert ("prop", "legato_strength") in log



# --- 0.0.47 ----------------------------------------------------------------------

def _rms_windows(audio, rate, seconds, width=0.25):
    """RMS of ``audio`` (n, 2) in windows of ``width`` seconds centred on ``seconds``."""
    out = []
    for t in seconds:
        a, b = int((t - width / 2) * rate), int((t + width / 2) * rate)
        out.append(float(np.sqrt(np.mean(np.asarray(audio[a:b], np.float64) ** 2))))
    return out


def _wave(curve, fps, period=4.0):
    """A Built-in Function modifier: 0.5 + 0.5 sin, one cycle every ``period`` s."""
    mod = curve.modifiers.new("FNGENERATOR")
    mod.function_type = "SIN"
    mod.amplitude, mod.value_offset = 0.5, 0.5
    mod.phase_multiplier = 2 * np.pi / (fps * period)
    mod.phase_offset = 0.0
    return mod


def _curve(id_data, path):
    return sub("animix").fcurves(id_data)[path]


def _steady_stroke(comp):
    """One long stroke (a steady tone) over the whole loop of the first layer."""
    s = comp.gp2m
    add_stroke(comp, 0, line(comp, 0.05, s.length * s.seconds_width - 0.05, 60, n=200))
    return sub("board").user_layers(comp.data)[0]


def test_wave_on_the_layer_volume_reaches_the_sound(comp, tmp_path):
    """A Graph Editor modifier (a wave) on the layer's volume is heard: before 0.0.47
    the sound kept the value of the frame where it was computed."""
    engine, animix = sub("engine"), sub("animix")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    comp.gp2m.length = 8.0
    layer = _steady_stroke(comp)
    flat, _ = engine.render_composition(comp, scene, stems=True)
    layer.keyframe_insert("opacity", frame=scene.frame_start)
    _wave(_curve(comp.data, layer.path_from_id("opacity")), fps)
    assert animix.opacity_animated(comp.data, layer.name)
    result = engine.regenerate(comp)
    assert result.key != flat.key
    rate = result.sample_rate
    # sin peaks at 1 s and 5 s (loud), troughs at 3 s and 7 s (silent).
    loud, soft = _rms_windows(result.audio, rate, (1.0, 3.0))
    assert loud > 0.01 and soft < loud * 0.15
    # The flat render keeps the same loudness there.
    a, b = _rms_windows(flat.audio, rate, (1.0, 3.0))
    assert abs(a - b) < 0.2 * max(a, b)
    # The layer's clip plays the animated sound; the exported WAV too.
    strip = engine.layer_strips(scene, comp)[layer.name]
    _r, data = read_wav(bpy.path.abspath(strip.sound.filepath))
    loud, soft = _rms_windows(data / 32768.0, _r, (1.0, 3.0))
    assert soft < loud * 0.15
    path = str(tmp_path / "wave.wav")
    engine.export(comp, scene, path, "WAV")
    _r, data = read_wav(path)
    loud, soft = _rms_windows(data / 32768.0, _r, (1.0, 3.0))
    assert soft < loud * 0.15


def test_wave_on_the_layer_pan_and_clip_volume(comp):
    """Pan and Volume clip keyframed on the layer (with a wave) move the sound in time;
    the clip in the Sequencer keeps only the static part and is never read back."""
    engine, props, seqsync = sub("engine"), sub("props"), sub("seqsync")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    comp.gp2m.length = 8.0
    layer = _steady_stroke(comp)
    item = props.find_layer_settings(comp.data, layer.name)
    item.keyframe_insert("pan_percent", frame=scene.frame_start)
    pan = _curve(comp.data, item.path_from_id("pan_percent"))
    mod = _wave(pan, fps)
    mod.amplitude, mod.value_offset = 50.0, 50.0  # 0 (left) .. 100 (right)
    item.keyframe_insert("clip_volume", frame=scene.frame_start)
    result = engine.regenerate(comp)
    rate = result.sample_rate
    left = result.audio[:, 0]
    right = result.audio[:, 1]
    r1, l1 = _rms_windows(right[:, None], rate, (1.0,))[0], _rms_windows(left[:, None], rate,
                                                                         (1.0,))[0]
    r3, l3 = _rms_windows(right[:, None], rate, (3.0,))[0], _rms_windows(left[:, None], rate,
                                                                         (3.0,))[0]
    assert r1 > l1 * 3 and l3 > r3 * 3  # right at 1 s, left at 3 s
    strip = engine.layer_strips(scene, comp)[layer.name]
    assert strip.pan == pytest.approx(0.0) and strip.volume == pytest.approx(1.0)
    # Animation wrote this frame's values into the settings: not taken from the clip.
    item["clip_volume"], item["clip_pan"] = 0.3, 0.7
    seqsync.sync_scene(scene)
    assert strip.pan == pytest.approx(0.0) and strip.volume == pytest.approx(1.0)


def test_wave_on_the_clip_in_the_sequencer_is_exported(comp, tmp_path):
    """Volume keyframed on the layer's clip in the Sequencer (with a wave): Blender plays
    it, the add-on leaves it alone and the export follows it."""
    engine = sub("engine")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    comp.gp2m.length = 8.0
    layer = _steady_stroke(comp)
    engine.regenerate(comp)
    strip = engine.layer_strips(scene, comp)[layer.name]
    strip.keyframe_insert("volume", frame=scene.frame_start)
    _wave(_curve(scene, strip.path_from_id("volume")), fps)
    assert engine.is_animated(scene, strip, "volume")
    path = str(tmp_path / "clip.wav")
    engine.export(comp, scene, path, "WAV")
    rate, data = read_wav(path)
    loud, soft = _rms_windows(data / 32768.0, rate, (1.0, 3.0))
    assert soft < loud * 0.15
    scene.animation_data_clear()


def test_editing_the_curves_updates_the_sound(comp):
    handlers = sub("handlers")
    layer = _steady_stroke(comp)
    sub("engine").regenerate(comp)
    layer.keyframe_insert("opacity", frame=1)
    bpy.context.view_layer.update()
    handlers._dirty.clear()
    curve = _curve(comp.data, layer.path_from_id("opacity"))
    curve.keyframe_points[0].co.y = 0.5
    curve.update()
    comp.data.animation_data.action.update_tag()
    bpy.context.view_layer.update()
    assert comp.name in handlers._dirty
    handlers._dirty.clear()
    handlers._full.clear()


def _step(owner, prop, frames_values):
    """Keyframes of ``owner.prop`` that jump (constant interpolation)."""
    for frame, value in frames_values:
        setattr(owner, prop, value)
        owner.keyframe_insert(prop, frame=frame)
    curve = _curve(owner.id_data, owner.path_from_id(prop))
    for point in curve.keyframe_points:
        point.interpolation = "CONSTANT"
    curve.update()
    return curve


def _difference(a, b, rate, start, stop):
    n = min(len(a), len(b))
    lo, hi = int(start * rate), min(int(stop * rate), n)
    return float(np.sqrt(np.mean((np.asarray(a[lo:hi], np.float64)
                                  - np.asarray(b[lo:hi], np.float64)) ** 2)))


def test_layer_effect_with_keyframes_changes_in_time(comp):
    """Lo-fi keyframed on the layer (0, then 1 from 4 s): the sound is crushed only from
    there, and editing the curve renders again."""
    engine, props, handlers = sub("engine"), sub("props"), sub("handlers")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    comp.gp2m.length = 8.0
    layer = _steady_stroke(comp)
    clean = engine.regenerate(comp)
    item = props.find_layer_settings(comp.data, layer.name)
    item.use_lofi = True
    curve = _step(item, "lofi", [(scene.frame_start, 0.0),
                                 (scene.frame_start + round(4 * fps), 1.0)])
    scene.frame_set(scene.frame_start + round(5 * fps))  # the value of this frame: 1
    result = engine.regenerate(comp)
    rate = result.sample_rate
    before = _difference(result.audio, clean.audio, rate, 0.5, 3.5)
    after = _difference(result.audio, clean.audio, rate, 4.5, 7.5)
    assert after > 0.01 and before < after * 0.1
    # The same sound from any frame: the curve is read, not this frame's value.
    scene.frame_set(scene.frame_start)
    assert engine.regenerate(comp).key == result.key
    # Editing the curve in the Graph Editor marks the composition for a new render.
    bpy.context.view_layer.update()
    handlers._dirty.clear()
    curve.keyframe_points[1].co.x = scene.frame_start + round(2 * fps)
    curve.update()
    comp.data.animation_data.action.update_tag()
    bpy.context.view_layer.update()
    assert comp.name in handlers._dirty
    handlers._dirty.clear()
    handlers._full.clear()
    moved = engine.regenerate(comp)
    assert _difference(moved.audio, clean.audio, rate, 2.5, 3.5) > 0.01


def test_effect_checkbox_with_keyframes_switches_it(comp):
    engine, props = sub("engine"), sub("props")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    comp.gp2m.length = 8.0
    layer = _steady_stroke(comp)
    clean = engine.regenerate(comp)
    item = props.find_layer_settings(comp.data, layer.name)
    item.lofi = 1.0
    _step(item, "use_lofi", [(scene.frame_start, False),
                             (scene.frame_start + round(4 * fps), True)])
    result = engine.regenerate(comp)
    rate = result.sample_rate
    before = _difference(result.audio, clean.audio, rate, 0.5, 3.5)
    after = _difference(result.audio, clean.audio, rate, 4.5, 7.5)
    assert after > 0.01 and before < after * 0.1


def test_instrument_effect_with_keyframes_changes_in_time(comp):
    """The instrument's (material's) effects follow their keyframes too, and an edit of
    the material's curves renders again."""
    engine, handlers = sub("engine"), sub("handlers")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    comp.gp2m.length = 8.0
    _steady_stroke(comp)
    clean = engine.regenerate(comp)
    material = comp.material_slots[0].material
    material.gp2m_fx.use_lofi = True  # the checkbox in its header
    curve = _step(material.gp2m_fx, "lofi", [(scene.frame_start, 0.0),
                                             (scene.frame_start + round(4 * fps), 1.0)])
    scene.frame_set(scene.frame_start)  # the value of this frame: 0 (it used to be off)
    result = engine.regenerate(comp)
    rate = result.sample_rate
    before = _difference(result.audio, clean.audio, rate, 0.5, 3.5)
    after = _difference(result.audio, clean.audio, rate, 4.5, 7.5)
    assert after > 0.01 and before < after * 0.1
    bpy.context.view_layer.update()
    handlers._dirty.clear()
    curve.keyframe_points[1].co.y = 0.0
    curve.update()
    material.animation_data.action.update_tag()
    bpy.context.view_layer.update()
    assert comp.name in handlers._dirty
    handlers._dirty.clear()
    handlers._full.clear()
    material.animation_data_clear()
    material.gp2m_fx.lofi = 0.0
    material.gp2m_fx.use_lofi = False


def test_instrument_effects_have_checkboxes(comp):
    """0.0.60: an instrument effect is heard only with its checkbox on (off by default);
    files saved before, with only the amount, are switched on when they load."""
    engine, reader, props = sub("engine"), sub("reader"), sub("props")
    material = comp.material_slots[0].material
    fx = material.gp2m_fx
    assert not (fx.use_echo or fx.use_reverb or fx.use_lofi)
    fx.lofi = 0.8
    assert reader.material_fx(material) is None  # an amount alone: still off
    fx.use_lofi = True
    assert reader.material_fx(material)[FX_LOFI] == 0.8
    # A material from an old file: amount set, checkbox never written.
    old = bpy.data.materials.new("Vecchio")
    bpy.data.materials.create_gpencil_data(old)
    old.gp2m_fx.reverb_mix = 0.5
    props.migrate_instrument_fx(old)
    assert old.gp2m_fx.use_reverb and not old.gp2m_fx.use_echo
    # One switched off on purpose stays off.
    fx.use_lofi = False
    props.migrate_instrument_fx(material)
    assert not fx.use_lofi
    fx.lofi = 0.0
    bpy.data.materials.remove(old)


FX_LOFI = 5  # position of lofi in reader.FX_FIELDS


def test_animated_effect_in_sections_changes_every_repetition(comp):
    """With keyframe sections every repetition of a loop reads the curve at its own
    moment: lo-fi from 3 s crushes the second half of the second repetition on."""
    engine, props = sub("engine"), sub("props")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    start = scene.frame_start
    comp.gp2m.length = 2.0
    layer = _steady_stroke(comp)
    add_stroke(comp, 0, line(comp, 0.05, 1.95, 64, n=200), frame=start + round(6 * fps))
    comp.gp2m.use_sections = True
    clean = engine.regenerate(comp)
    assert clean.sections == (0.0, 6.0)
    item = props.find_layer_settings(comp.data, layer.name)
    item.use_lofi = True
    _step(item, "lofi", [(start, 0.0), (start + round(3 * fps), 1.0)])
    result = engine.regenerate(comp)
    rate = result.sample_rate
    assert _difference(result.audio, clean.audio, rate, 0.3, 2.7) < 1e-3
    assert _difference(result.audio, clean.audio, rate, 3.3, 3.8) > 0.01
    assert _difference(result.audio, clean.audio, rate, 4.3, 5.7) > 0.01
    comp.gp2m.use_sections = False


def test_timeline_notes_preview_and_layer_colors(comp):
    """The Timeline shows the notes of the strokes before their sound is computed,
    colored like the layer's clip in the Sequencer."""
    engine, timeline, props = sub("engine"), sub("timeline"), sub("props")
    scene = bpy.context.scene
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    engine.regenerate(comp)
    before = engine.state(comp)["timeline"]
    add_stroke(comp, 1, line(comp, 3.0, 4.0, 64))
    assert engine.preview_timeline(comp, scene)
    data = engine.state(comp)["timeline"]
    assert len(data["notes"]) == len(before["notes"]) + 1
    assert data["peaks"] is before["peaks"]  # the waveform waits for the sound
    names = [l.name for l in sub("board").user_layers(comp.data)]
    assert {note[4] for note in data["notes"]} == {names[0], names[1]}
    item = props.find_layer_settings(comp.data, names[1])
    item.color = "COLOR_04"
    color_of = timeline.layer_colors(comp)
    theme = bpy.context.preferences.themes[0].strip_color[3].color
    assert color_of(names[1]) == pytest.approx(tuple(theme))
    item.color = "NONE"
    assert timeline.layer_colors(comp)(names[1]) is None
    result = engine.regenerate(comp)
    data = engine.state(comp)["timeline"]
    assert data["peaks"] is not None and len(data["notes"]) == len(result.notes) == 2


def test_timeline_percussion_lanes(comp):
    """The Timeline puts percussion hits in their own row: each carries its lane key."""
    engine = sub("engine")
    assert engine.drum_lane("SINE", 60) is None
    assert engine.drum_lane("KICK", 50) == (36, "KICK")
    assert engine.drum_lane("DRUM", 42) == (42, "DRUM")  # generic drums: by row
    material = comp.material_slots[0].material
    material.gp2m_instrument = "KICK"
    add_stroke(comp, 0, line(comp, 1.0, 1.2, 60))
    engine.regenerate(comp)
    notes = engine.state(comp)["timeline"]["notes"]
    assert notes and all(note[6] == (36, "KICK") for note in notes)


def test_performance_effects_render_and_autokey(comp):
    """Ripetitore, Gate, Stop disco and Varispeed reach the layer's sound; with the
    record button on, changing their amount keys it at the current frame."""
    engine, props = sub("engine"), sub("props")
    scene = bpy.context.scene
    add_stroke(comp, 0, line(comp, 1.0, 3.0, 60))
    plain = engine.regenerate(comp)
    item = props.find_layer_settings(comp.data, comp.data.layers.active.name)
    scene.tool_settings.use_keyframe_insert_auto = False
    for toggle, amount in (("use_repeat", "repeat_mix"), ("use_gate", "gate_depth"),
                           ("use_vinyl", "vinyl_amount")):
        setattr(item, toggle, True)
        assert getattr(item, amount) == pytest.approx(1.0)  # switched on, it sounds
    item.use_varispeed = True
    item.varispeed = -5.0
    fx = engine._layer_fx(item)
    assert fx.repeat_mix == 1.0 and fx.varispeed == -5.0 and fx.gate_shape == "SQUARE"
    played = engine.regenerate(comp)
    assert played.key != plain.key
    assert not sub("animix").fcurves(comp.data)  # nothing keyed without auto-keying
    try:
        scene.tool_settings.use_keyframe_insert_auto = True
        scene.frame_set(scene.frame_start + 12)
        item.gate_depth = 0.4
        curves = sub("animix").fcurves(comp.data)
        curve = curves[item.path_from_id("gate_depth")]
        assert curve.keyframe_points[0].co.x == pytest.approx(scene.frame_current)
        assert curve.keyframe_points[0].co.y == pytest.approx(0.4)
    finally:
        scene.tool_settings.use_keyframe_insert_auto = False
        scene.frame_set(scene.frame_start)


def test_live_pad_keys_are_steps(comp):
    """The live pad keys an effect on where its key is pressed and off where it is let
    go (CONSTANT steps), starting from 0 at the start of the scene."""
    perform, props, animix = sub("perform"), sub("props"), sub("animix")
    scene = bpy.context.scene
    item = props.find_layer_settings(comp.data, comp.data.layers.active.name)
    perform.switch_on(item, "use_repeat")
    perform._start_off(item, "repeat_mix", scene.frame_start)
    perform.key(item, "repeat_mix", 1.0, 20, constant=True)
    perform.key(item, "repeat_mix", 0.0, 30, constant=True)
    curve = animix.fcurves(comp.data)[item.path_from_id("repeat_mix")]
    points = [(p.co.x, p.co.y, p.interpolation) for p in curve.keyframe_points]
    assert points == [(scene.frame_start, 0.0, "CONSTANT"), (20.0, 1.0, "CONSTANT"),
                      (30.0, 0.0, "CONSTANT")]
    assert item.use_repeat
    assert curve.evaluate(25) == pytest.approx(1.0) and curve.evaluate(19) == 0.0


def test_keyed_effect_amounts_are_read_in_time(comp):
    """Keyframes of a performance amount reach the render as a curve in time."""
    engine, props, perform, effects = sub("engine"), sub("props"), sub("perform"), sub("effects")
    scene = bpy.context.scene
    comp.gp2m.length = 4.0
    add_stroke(comp, 0, line(comp, 0.0, 4.0, 60))
    plain = engine.regenerate(comp).audio.copy()
    item = props.find_layer_settings(comp.data, comp.data.layers.active.name)
    perform.switch_on(item, "use_gate")
    perform._start_off(item, "gate_depth", scene.frame_start)
    fps = scene.render.fps / scene.render.fps_base
    perform.key(item, "gate_depth", 1.0, scene.frame_start + int(2 * fps), constant=True)
    scene.frame_set(scene.frame_start)
    reads = sub("reader").read_composition(comp, scene.frame_start)
    fx = engine._layer_inputs(comp, reads, scene)[0].fx
    assert isinstance(fx.gate_depth, effects.Automation)
    assert fx.gate_depth.values[0] == 0.0 and fx.gate_depth.values[-1] == 1.0
    item.use_gate = False  # switched off, its curve is not read
    assert engine._layer_inputs(comp, reads, scene)[0].fx.gate_depth == 0.0
    item.use_gate = True
    result = engine.regenerate(comp)
    audio, rate = result.audio, result.sample_rate

    def energy(a, t0, t1):
        return float(np.mean(a[int(t0 * rate):int(t1 * rate)] ** 2))
    # Before the key the gate is open (the same sound); after it, it chops it.
    assert energy(audio, 0.8, 1.6) == pytest.approx(energy(plain, 0.8, 1.6), rel=0.25)
    assert energy(audio, 2.4, 3.6) < 0.7 * energy(plain, 2.4, 3.6)


def test_colour_effects_ambients_and_voice(comp):
    """0.0.53: Intonazione, Distorsione, Voce, Modulazione per layer; Ambienti; voice."""
    props, engine, ui = sub("props"), sub("engine"), sub("ui")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 60))
    first = sub("board").user_layers(comp.data)[0].name
    settings = props.find_layer_settings(comp.data, first)
    fx = engine._layer_fx(settings)
    assert fx.distortion == fx.mod_mix == fx.vocal_mix == fx.pitch_shift == 0
    plain = engine.regenerate(comp, force=True).key
    settings.use_distortion = settings.use_modulation = True
    settings.use_vocal = settings.use_pitch = True
    settings.vocal_kind = "UNDERWATER"
    settings.mod_kind = "PHASER"
    fx = engine._layer_fx(settings)
    assert fx.distortion > 0 and fx.mod_mix > 0 and fx.vocal_mix > 0 and fx.pitch_shift == 12
    assert fx.vocal_kind == "UNDERWATER" and fx.mod_kind == "PHASER"
    assert engine.regenerate(comp, force=True).key != plain
    panels = {key for key, *_rest in ui.LAYER_PANELS}
    assert {"fx_pitch", "fx_distortion", "fx_vocal", "fx_modulation"} <= panels

    # Keyframes: an animated parameter is read in time (an effects.Automation).
    scene = bpy.context.scene
    settings.pitch_shift = 0.0
    settings.keyframe_insert("pitch_shift", frame=scene.frame_start)
    settings.pitch_shift = 12.0
    settings.keyframe_insert("pitch_shift", frame=scene.frame_start + 48)
    fx = engine._layer_fx(settings, engine.fx_timing(comp, scene))
    assert isinstance(fx.pitch_shift, sub("effects").Automation)
    assert not isinstance(fx.distortion, sub("effects").Automation)
    assert engine.regenerate(comp, force=True).key

    # An Ambienti instrument plays like any other.
    material = sub("board").instrument_material(sub("synth").get_instrument("AMB_RAIN"))
    assert material.gp2m_instrument == "AMB_RAIN"
    assert sub("families").family_of("AMB_RAIN").key == "AMBIENT"

    # The voice from text: a Campione whose sound is packed in the .blend.
    import importlib
    tts = importlib.import_module(f"{MODULE}.tts")
    if tts.engine() is None:
        return
    slot = comp.active_material_index
    with bpy.context.temp_override(material=comp.material_slots[slot].material):
        assert bpy.ops.gp2m.speak(text="Ciao") == {"FINISHED"}
    spoken = comp.material_slots[slot].material
    assert spoken.gp2m_instrument == "SAMPLE" and spoken.gp2m_sample is not None
    assert spoken.gp2m_sample.packed_file is not None


def test_grains_and_freeze_on_a_layer(comp):
    """0.0.63: Grani (grain delay) and Freeze (spectral freeze) per layer, animatable."""
    props, engine, ui, effects = sub("props"), sub("engine"), sub("ui"), sub("effects")
    add_stroke(comp, 0, line(comp, 1.0, 1.5, 60))
    first = sub("board").user_layers(comp.data)[0].name
    settings = props.find_layer_settings(comp.data, first)
    fx = engine._layer_fx(settings)
    assert fx.grain_mix == fx.freeze_mix == 0
    plain = engine.regenerate(comp, force=True)
    settings.use_grain = True
    settings.grain_feedback = 0.6
    fx = engine._layer_fx(settings)
    assert fx.grain_mix == pytest.approx(0.5) and fx.grain_feedback == pytest.approx(0.6)
    grains = engine.regenerate(comp, force=True)
    assert grains.key != plain.key
    settings.use_freeze = True
    assert engine._layer_fx(settings).freeze_mix == 1.0
    assert engine.regenerate(comp, force=True).key != grains.key
    panels = {key for key, *_rest in ui.LAYER_PANELS}
    assert {"fx_grain", "fx_freeze"} <= panels
    scene = bpy.context.scene
    settings.freeze_mix = 0.0
    settings.keyframe_insert("freeze_mix", frame=scene.frame_start)
    settings.freeze_mix = 1.0
    settings.keyframe_insert("freeze_mix", frame=scene.frame_start + 48)
    fx = engine._layer_fx(settings, engine.fx_timing(comp, scene))
    assert isinstance(fx.freeze_mix, effects.Automation)
    assert not isinstance(fx.grain_mix, effects.Automation)
    assert engine.regenerate(comp, force=True).key


def test_dj_filter_layer_settings_presets_and_pad(comp):
    """The DJ filter of a layer: checkbox, Hz view of the cutoff, presets, the XY pad
    (keys while auto keying is on) and the sound."""
    props, engine, dj_pad = sub("props"), sub("engine"), sub("dj_pad")
    effects = sub("effects")
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 84))
    first = sub("board").user_layers(comp.data)[0].name
    comp.data.layers.active = comp.data.layers[first]
    settings = props.find_layer_settings(comp.data, first)
    assert engine._layer_fx(settings).filter_mix == 0
    settings.use_filter = True
    assert settings.filter_mix == 1.0 and engine._layer_fx(settings).filter_mix == 1.0
    settings.filter_hz = 1000.0
    assert effects.filter_hz(settings.filter_cutoff) == pytest.approx(1000.0, rel=1e-3)
    assert settings.filter_hz == pytest.approx(1000.0, rel=1e-3)

    with bpy.context.temp_override(active_object=comp, object=comp):
        assert bpy.ops.gp2m.filter_preset(preset="UNDERWATER") == {"FINISHED"}
    assert settings.filter_type == "LOWPASS" and settings.filter_cutoff == pytest.approx(0.32)
    assert "Passa basso" in dj_pad.describe(settings)

    # The pad: X = cutoff, Y = resonance, clamped to the pad.
    rect = dj_pad.pad_rect(1000, 600)
    x, y, w, h = rect
    assert w == dj_pad.PAD_MAX_WIDTH and h == pytest.approx(w * dj_pad.PAD_ASPECT)
    assert dj_pad.pad_value(rect, x + w / 4, y + h / 2) == pytest.approx((0.25, 0.5))
    assert dj_pad.pad_value(rect, x - 50, y + 2 * h) == (0.0, 1.0)
    assert dj_pad.inside(rect, x + 1, y + 1) and not dj_pad.inside(rect, x - 10, y)
    small = dj_pad.pad_rect(200, 150)
    assert small[2] <= 200 and small[1] + small[3] <= 150

    settings.use_filter = False
    dj_pad.set_from_pad(settings, 0.25, 0.75)  # touching the pad switches the filter on
    assert settings.use_filter and settings.filter_resonance == pytest.approx(0.75)
    dj_pad.set_from_pad(settings, 0.5, 0.1, frame=10)
    dj_pad.set_from_pad(settings, 0.9, 0.2, frame=20)
    curves = {fc.data_path: fc for fc in comp.data.animation_data.action.fcurves} \
        if hasattr(comp.data.animation_data.action, "fcurves") else None
    if curves is None:  # layered actions (Blender 5): the curves of the slot
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(comp.data.animation_data.action,
                                                        comp.data.animation_data.action_slot)
        curves = {fc.data_path: fc for fc in bag.fcurves}
    path = settings.path_from_id("filter_cutoff")
    assert path in curves and len(curves[path].keyframe_points) == 2
    assert curves[path].evaluate(20) == pytest.approx(0.9)

    # The sound: a high note through a closed low pass is much quieter.
    comp.data.animation_data_clear()
    comp.gp2m.use_master = False  # the limiter would level the two
    settings.use_filter = False
    loud = np.abs(engine.render_composition(comp, bpy.context.scene)[0].audio).max()
    settings.use_filter = True
    settings.filter_type = "LOWPASS"
    settings.filter_cutoff = 0.05
    settings.filter_resonance = 0.0
    settings.filter_mix = 1.0
    quiet = np.abs(engine.render_composition(comp, bpy.context.scene)[0].audio).max()
    assert quiet < 0.3 * loud


def test_filter_with_keyframes_follows_the_curve(comp):
    """Cutoff keyframed (open, then closed from 4 s): a bright stroke is filtered only
    from there, whatever the current frame (the keys of the XY pad sound in time)."""
    engine, props = sub("engine"), sub("props")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    comp.gp2m.length = 8.0
    layer = _steady_stroke(comp)
    clean = engine.regenerate(comp)
    item = props.find_layer_settings(comp.data, layer.name)
    item.use_filter = True
    item.filter_type = "LOWPASS"
    item.filter_resonance = 0.0
    _step(item, "filter_cutoff", [(scene.frame_start, 1.0),
                                  (scene.frame_start + round(4 * fps), 0.05)])
    scene.frame_set(scene.frame_start)  # the value of this frame: open
    result = engine.regenerate(comp)
    rate = result.sample_rate
    before = _difference(result.audio, clean.audio, rate, 0.5, 3.5)
    after = _difference(result.audio, clean.audio, rate, 4.5, 7.5)
    assert after > 0.01 and before < after * 0.2
    scene.frame_set(scene.frame_start + round(6 * fps))
    assert engine.regenerate(comp).key == result.key


# --- Composizione Voce (Chimera) ---------------------------------------------------------

def test_voice_composition_sings_the_layer_text(addon):
    voice = sub("voice")
    assert bpy.ops.gp2m.add_composition(voice=True) == {"FINISHED"}
    obj = bpy.context.view_layer.objects.active
    try:
        assert obj.name.startswith("Composizione Voce")
        assert obj.gp2m.kind == "NOTES"
        layer = sub("board").user_layers(obj.data)[0]
        own = sub("board").layer_instruments(obj, layer.name)
        assert [material.gp2m_instrument for _index, material in own] == ["VOICE"]
        settings = sub("props").find_layer_settings(obj.data, layer.name)
        assert sub("ui").layer_has_voice(obj, layer)
        settings.voice_text = "can-ta-re"
        settings.voice_female = 1.0
        add_stroke(obj, 0, line(obj, 0.5, 1.4, 69))
        add_stroke(obj, 0, line(obj, 1.5, 2.4, 72))
        inputs = sub("engine")._layer_inputs(
            obj, sub("reader").read_composition(obj, bpy.context.scene.frame_start),
            bpy.context.scene)
        assert inputs[0].voice == voice.VoiceSettings(text="can-ta-re", female=1.0)
        result = sub("engine").regenerate(obj)
        assert sorted(n.pitch for n in result.notes) == [69, 72]
        try:
            import wasmtime  # noqa: F401 - the wheel the add-on bundles
        except ImportError:
            pytest.skip("no wasmtime: the choir sings the Voce")
        assert voice.available(), voice.unavailable_reason()
        assert result.errors == 0
        rate, samples = read_wav(sub("engine").find_strip(bpy.context.scene, obj).sound.filepath)
        assert np.abs(samples[int(1.0 * rate):int(1.2 * rate)]).max() > 500
        # 0.0.60: the words sung are in the Timeline overlay, one block per note.
        assert [item[2] for item in result.lyrics] == ["can-", "ta-"]
        lyrics = sub("engine").state(obj)["timeline"]["lyrics"]
        assert [(text, layer_name) for _a, _b, text, _rgb, layer_name in lyrics] == [
            ("can-", layer.name), ("ta-", layer.name)]
        settings.voice_language = "EN"  # the language is read again: a new sound
        english = sub("engine").regenerate(obj)
        assert english.key != result.key
        # The panel draws (the Voce sub-panel only for a layer with the Voce).
        for panel in ("GP2M_PT_data_layer_voice", "GP2M_PT_view_layer_voice"):
            assert hasattr(bpy.types, panel)
    finally:
        sub("engine")._state.pop(obj.name, None)


def test_instrument_removed_in_edit_mode_goes_through_object_mode(addon):
    """0.0.56: taking an instrument away in Edit Mode switches to Object Mode for it (and
    back): Blender 5.3 crashed drawing after a slot went away under Edit Mode."""
    assert bpy.ops.gp2m.add_composition(voice=True) == {"FINISHED"}
    obj = bpy.context.view_layer.objects.active
    try:
        assert bpy.ops.gp2m.add_instrument(instrument="EPIANO", layer="Livello 1") == {
            "FINISHED"}
        index = [slot.material.gp2m_instrument for slot in obj.material_slots].index("EPIANO")
        name = obj.material_slots[index].material.name
        add_stroke(obj, 0, line(obj, 0.5, 1.4, 69))
        add_stroke(obj, 0, line(obj, 1.5, 2.4, 72), material_index=index)
        modes = []
        original = sub("operators").remove_material_slot

        def spy(comp, slot):
            modes.append(comp.mode)
            original(comp, slot)

        sub("operators").remove_material_slot = spy
        try:
            bpy.ops.object.mode_set(mode="EDIT")
            assert bpy.ops.gp2m.remove_instrument(index=index) == {"FINISHED"}
        finally:
            sub("operators").remove_material_slot = original
        assert modes == ["OBJECT"]
        assert obj.mode == "EDIT"  # back where it was
        assert name not in [s.material.name for s in obj.material_slots]
        bpy.ops.object.mode_set(mode="OBJECT")
    finally:
        if obj.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        sub("engine")._state.pop(obj.name, None)


def test_board_layers_wait_for_edit_mode_to_end(addon):
    """0.0.56: the playhead layers are not made again while the composition is in Edit
    Mode (Blender 5.3 crashed drawing it); they are as soon as it leaves."""
    board = sub("board")
    assert bpy.ops.gp2m.add_composition() == {"FINISHED"}
    obj = bpy.context.view_layer.objects.active
    calls = []
    original = board.rebuild
    board.rebuild = lambda comp, scene=None: calls.append(comp.mode) if comp == obj else None
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        assert board.structure_busy(obj)
        board.request_rebuild(obj)
        assert board._rebuild_pending() == board.STRUCTURE_POLL
        assert calls == [] and obj.name in board._pending
        bpy.ops.object.mode_set(mode="PAINT_GREASE_PENCIL")
        assert not board.structure_busy(obj)
        assert board._rebuild_pending() is None
        assert calls == ["PAINT_GREASE_PENCIL"]
    finally:
        board.rebuild = original
        board._pending.discard(obj.name)
        if obj.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        sub("engine")._state.pop(obj.name, None)


def test_midi_controller_learn_knobs_pads_and_buttons(comp):
    """MIDI learn binds a knob, a pad or a button to a command; the knobs set the
    filter and the effects of the active layer, the pads hold the performance
    effects, the buttons step the filter type, the layer and the record button."""
    mc, props = sub("midi_control"), sub("props")
    p = bpy.context.preferences.addons[MODULE].preferences
    p.midi_bindings.clear()
    layers = sub("board").user_layers(comp.data)
    comp.data.layers.active = layers[0]
    settings = props.find_layer_settings(comp.data, layers[0].name)
    scene = bpy.context.scene
    scene.tool_settings.use_keyframe_insert_auto = False
    assert not settings.use_filter

    # Pure helpers.
    assert mc.event_of([0xB1, 74, 5]) == ("CC", 1, 74, 5)
    assert mc.event_of([0x99, 36, 0]) == ("NOTE", 9, 36, 0)
    assert mc.event_of([0xE0, 0, 64]) is None  # pitch bend: not a control
    assert mc.scaled("VARISPEED", 64) == 0.0 and mc.scaled("VARISPEED", 127) == 12.0
    assert mc.scaled("VARISPEED", 0) == -12.0 and mc.scaled("FILTER_MIX", 127) == 1.0
    assert mc.next_filter_type("BANDPASS") == "LOWPASS"

    # Learn: the next control moved is bound.
    assert bpy.ops.gp2m.midi_learn(target="FILTER_CUTOFF") == {"FINISHED"}
    assert mc._state["learning"] == "FILTER_CUTOFF"
    mc._handle([(0xB0, 74, 33)])
    assert mc._state["learning"] is None
    binding = mc.binding_of("FILTER_CUTOFF")
    assert (binding.kind, binding.channel, binding.number) == ("CC", 0, 74)
    assert mc.describe(binding) == "CC 74 · can. 1"
    assert not settings.use_filter  # learning does not move anything

    # A knob: only its last value counts, the filter switches on.
    mc._handle([(0xB0, 74, 10), (0xB0, 74, 127)])
    assert settings.use_filter and settings.filter_mix == 1.0
    assert settings.filter_cutoff == pytest.approx(1.0)
    mc._handle([(0xB1, 74, 0)])  # another channel: not this control
    assert settings.filter_cutoff == pytest.approx(1.0)

    # One control, one command: CC 74 learned again moves to the resonance.
    mc._state["learning"] = "FILTER_RESONANCE"
    mc._handle([(0xB0, 74, 0)])
    assert mc.binding_of("FILTER_CUTOFF") is None
    mc._handle([(0xB0, 74, 127)])
    assert settings.filter_resonance == pytest.approx(1.0)

    # Varispeed on a knob, the volume on a fader.
    for ident, cc in (("VARISPEED", 20), ("VOLUME", 7)):
        mc._state["learning"] = ident
        mc._handle([(0xB0, cc, 1)])
    mc._handle([(0xB0, 20, 127), (0xB0, 7, 64)])
    assert settings.use_varispeed and settings.varispeed == pytest.approx(12.0)
    assert layers[0].opacity == pytest.approx(64 / 127, abs=1e-3)

    # A pad held: the Ripetitore is on while it is down.
    mc._state["learning"] = "REPEAT"
    mc._handle([(0x99, 36, 100)])
    mc._handle([(0x89, 36, 0)])  # its release after learning changes nothing
    assert not settings.use_repeat
    mc._handle([(0x99, 36, 90)])
    assert settings.use_repeat and settings.repeat_mix == 1.0
    mc._handle([(0x99, 36, 0)])
    assert settings.repeat_mix == 0.0

    # Buttons: each press is one step (the release does nothing).
    for ident, cc in (("FILTER_TYPE", 30), ("RECORD", 31), ("LAYER_NEXT", 32)):
        mc._state["learning"] = ident
        mc._handle([(0xB0, cc, 127)])
        mc._handle([(0xB0, cc, 0)])
    kind = settings.filter_type
    mc._handle([(0xB0, 30, 127), (0xB0, 30, 0)])
    assert settings.filter_type == mc.next_filter_type(kind)
    mc._handle([(0xB0, 31, 127), (0xB0, 31, 0)])
    assert scene.tool_settings.use_keyframe_insert_auto
    if len(layers) > 1:
        mc._handle([(0xB0, 32, 127), (0xB0, 32, 0)])
        assert comp.data.layers.active != layers[0]
        comp.data.layers.active = layers[0]

    # With the record button on, a knob leaves keyframes.
    scene.frame_set(12)
    mc._handle([(0xB0, 74, 32)])
    assert settings.filter_resonance == pytest.approx(32 / 127, abs=1e-3)
    path = settings.path_from_id("filter_resonance")
    assert sub("animix").fcurves(comp.data).get(path) is not None
    scene.tool_settings.use_keyframe_insert_auto = False
    comp.data.animation_data_clear()

    # A note that is not learned plays (no audio device here: nothing to hear).
    mc._handle([(0x90, 60, 100), (0x80, 60, 0)])

    # Transport buttons that send MIDI Machine Control: learned like any button...
    mmc_record = (0xF0, 0x7F, 0x7F, 0x06, 0x06, 0xF7)
    assert mc.event_of(mmc_record) == ("MMC", -1, 6, 127)
    mc._state["learning"] = "LAYER_NEXT"
    mc._handle([mmc_record])
    binding = mc.binding_of("LAYER_NEXT")
    assert (binding.kind, binding.channel, binding.number) == ("MMC", -1, 6)
    assert mc.describe(binding) == "Tasto Registra"
    if len(layers) > 1:
        mc._handle([mmc_record])  # a press is a step, with no release
        first = comp.data.layers.active
        assert first != layers[0]
        mc._handle([mmc_record])  # and the next press is another step
        assert comp.data.layers.active != first
        comp.data.layers.active = layers[0]
    # ...and without learning, Registra toggles the record button.
    bpy.ops.gp2m.midi_unbind(target="LAYER_NEXT")
    auto = scene.tool_settings.use_keyframe_insert_auto
    mc._handle([mmc_record])
    assert scene.tool_settings.use_keyframe_insert_auto != auto
    scene.tool_settings.use_keyframe_insert_auto = False
    assert mc.default_transport(2, playing=False) == "PLAY"
    assert mc.default_transport(2, playing=True) is None
    assert mc.default_transport(1, playing=True) == "PLAY"  # stop: PLAY toggles it off
    assert mc.default_transport(1, playing=False) is None

    # Sostenuto sempre: learned on a button, each press switches it.
    assert not p.sustain_latch and not mc.sustaining()
    mc._state["learning"] = "SUSTAIN"
    mc._handle([(0xB0, 33, 127), (0xB0, 33, 0)])
    mc._handle([(0xB0, 33, 127), (0xB0, 33, 0)])
    assert p.sustain_latch and mc.sustaining()
    mc._handle([(0xB0, 33, 127), (0xB0, 33, 0)])
    assert not p.sustain_latch

    # The listening timer reads the shared port (a fake one here).
    midi_input = sub("midi_input")

    class FakeMidi:
        queue = [[0xB0, 74, 0]]

        def get_message(self):
            return self.queue.pop(0) if self.queue else None

    class FakeInput:
        def __init__(self, pattern=""):
            self.midi, self.name = FakeMidi(), "Controller finto"

        def close(self):
            pass

    real_input, real_rtmidi = midi_input.Input, midi_input._module[0]
    midi_input.Input, midi_input._module[0] = FakeInput, object()
    try:
        mc.start()
        assert mc._tick() == mc.POLL and mc.connected()
        assert mc.status()[0] == "Collegato: Controller finto"
        assert settings.filter_resonance == 0.0  # CC 74 at 0 came through the port
        assert mc.is_bound((0xB0, 74, 5)) and not mc.is_bound((0xB0, 75, 5))
        mc.stop()
        assert not mc.connected() and midi_input.owners() == set()
    finally:
        midi_input.Input, midi_input._module[0] = real_input, real_rtmidi

    assert bpy.ops.gp2m.midi_unbind(target="REPEAT") == {"FINISHED"}
    assert mc.binding_of("REPEAT") is None
    assert bpy.ops.gp2m.midi_unbind_all("EXEC_DEFAULT") == {"FINISHED"}
    assert len(p.midi_bindings) == 0
    mc.stop()
    p.use_midi_controller = False


# --- Scrivania (node tree) -----------------------------------------------------------------

def test_scrivania_tree_routes_the_layers(comp):
    node_tree, props, engine = sub("node_tree"), sub("props"), sub("engine")
    gp = comp.data
    names = [layer.name for layer in sub("board").user_layers(gp)]
    assert len(names) == 3
    tree = node_tree.ensure_tree(comp)
    assert gp.gp2m_tree == tree and tree.bl_idname == "DoodleMusicTree"
    kinds = sorted(n.bl_idname for n in tree.nodes)
    assert kinds.count("DoodleTrackNode") == 3
    assert {"DoodleMixerNode", "DoodleSpeakerNode", "DoodleExportNode"} <= set(kinds)
    mixer = next(n for n in tree.nodes if n.bl_idname == "DoodleMixerNode")
    assert len(mixer.inputs) == 4 and not mixer.inputs[-1].is_linked  # 3 rows + a free one
    assert not any(props.layer_silent(gp, n) for n in names)
    # A row of the Mixer at half volume, panned left: the layer's bus.
    first = names[0]
    row = next(s for s in mixer.inputs if s.is_linked and s.links[0].from_node.layer == first)
    row.vol, row.pan = 0.5, -0.5
    assert node_tree.route_gain(gp, first) == pytest.approx((0.5, -0.5))
    assert engine.layer_bus(comp, first) == pytest.approx((0.5, -0.5))
    # Its wire cut: the layer is silent, the others are not.
    tree.links.remove(row.links[0])
    assert props.layer_silent(gp, first) and not props.layer_silent(gp, names[1])
    desk = node_tree.to_desk(tree)
    ident = props.find_layer_settings(gp, first).web_id
    assert ident in desk["seen"] and not any(l["from"] == ident for l in desk["links"])
    # A muted Speaker silences everything.
    speaker = next(n for n in tree.nodes if n.bl_idname == "DoodleSpeakerNode")
    speaker.mute = True
    assert all(props.layer_silent(gp, n) for n in names)
    speaker.mute = False
    # A new layer gets a Traccia wired into the Mixer.
    gp.layers.new("Nuovo")
    props.ensure_layer_settings(gp)
    node_tree.sync_tracks(gp)
    new = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode" and n.layer == "Nuovo")
    assert new.outputs[0].is_linked and not props.layer_silent(gp, "Nuovo")


def test_scrivania_goes_both_ways_with_the_web_desk(addon, tmp_path):
    import json
    data = json.loads(_web_project_json())
    melodia = next(x for x in data["state"]["layers"] if x["id"] == "la")
    melodia["levels"] = [{"id": "v1", "inst": "EPIANO"}, {"id": "v2", "inst": "GUITAR"}]
    melodia["off"] = ["PAD"]  # unplugged: silent, and it must stay so after Blender
    data["state"]["desk"] = {
        "nodes": {"la": {"x": 0, "y": 0}, "m": {"x": 300, "y": 0},
                  "f": {"x": 300, "y": 200}, "s": {"x": 600, "y": 0}},
        "extra": [{"id": "m", "kind": "mixer", "name": "Il mio mixer"},
                  {"id": "f", "kind": "fx", "effect": "filter", "set": {"cutoff": 0.3}},
                  {"id": "s", "kind": "speaker"}, {"id": "e", "kind": "export", "what": "audio"},
                  {"id": "o", "kind": "lfo", "rate": 2},
                  {"id": "c", "kind": "frame", "name": "Idee", "w": 500, "h": 260},
                  {"id": "t", "kind": "text", "text": "# Ritornello\nPiù forte"},
                  {"id": "i1", "kind": "inst", "inst": "EPIANO"},
                  {"id": "i2", "kind": "inst", "inst": "GUITAR", "auto": True}],
        "links": [{"id": "w1", "from": "la", "out": "o", "to": "m", "vol": 0.7},
                  {"id": "w6", "from": "i1", "out": "i", "to": "la", "port": "v1"},
                  {"id": "w7", "from": "i2", "out": "i", "to": "la", "port": "v2"},
                  {"id": "w2", "from": "m", "out": "o", "to": "s"},
                  {"id": "w3", "from": "lb", "out": "o", "to": "f"},
                  {"id": "w4", "from": "f", "out": "o", "to": "e"},
                  {"id": "w5", "from": "o", "to": "f", "param": "f:f:cutoff"}],
        "seen": ["la", "lb"], "auto": {"v:la": [[0, 0.5]]}}
    source = tmp_path / "desk.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    assert bpy.ops.gp2m.import_web(filepath=str(source)) == {"FINISHED"}
    comp = bpy.context.view_layer.objects.active
    node_tree, props = sub("node_tree"), sub("props")
    try:
        gp = comp.data
        tree = node_tree.tree_of(gp)
        assert tree is not None
        assert props.find_layer_settings(gp, "Melodia").web_id == "la"
        by_id = {getattr(n, "web_id", None) or n.get("gp2m_web"): n for n in tree.nodes}
        assert by_id["m"].label == "Il mio mixer"
        assert by_id["f"].bl_idname == "DoodleFxNode" and by_id["f"].effect == "filter"
        assert by_id["f"].fx.filter_cutoff == pytest.approx(0.3)
        assert by_id["o"].bl_idname == "DoodleValueNode" and by_id["o"].kind == "lfo"
        cutoff = next(x for x in by_id["f"].inputs if x.bl_idname == "DoodleSocketValue"
                      and x.key == "cutoff")
        assert cutoff.is_linked and cutoff.links[0].from_node == by_id["o"]
        assert not by_id["f"].use_custom_color
        assert tuple(by_id["m"].location) == (300.0, 0.0)
        assert node_tree.route_gain(gp, "Melodia") == pytest.approx((0.7, 0.0))
        # The Beat is a new track for this desk: it went into the Mixer and is heard.
        assert not props.layer_silent(gp, "Beat")
        # The Strumenti are nodes wired into the Traccia: PAD is unplugged, its strokes silent.
        instruments = sub("instruments")
        assert by_id["i1"].bl_idname == "DoodleInstNode" and by_id["i1"].instrument == "EPIANO"
        assert by_id["i2"].auto and not by_id["i1"].auto
        assert instruments.plugged(gp, "Melodia") == {"EPIANO", "PLUCK"}
        assert "PAD" in instruments.used(comp, "Melodia")
        out = tmp_path / "out.json"
        assert bpy.ops.gp2m.export_web(filepath=str(out)) == {"FINISHED"}
        state = json.loads(out.read_text(encoding="utf-8"))["state"]
        layers = {x["id"]: x for x in state["layers"]}
        assert layers["la"]["off"] == ["PAD"]
        assert layers["la"]["levels"] == melodia["levels"]
        assert layers["lb"]["off"] == []  # a track from before the rule: wired as it sounded
        assert {v["inst"] for v in layers["lb"]["levels"]} == {
            st["inst"] for st in state["strokes"] if st["layer"] == "lb"}
        # The unplugged strokes stay in the project (plugging an instrument brings them back).
        assert {st["inst"] for st in state["strokes"] if st["layer"] == "la"} == {
            "EPIANO", "GUITAR", "PAD"}
        assert {(l["from"], l["port"]) for l in state["desk"]["links"] if l["out"] == "i"
                and l["to"] == "la"} == {("i1", "v1"), ("i2", "v2")}
        # Once more through Blender: the sounds of their own keep one Strumento each.
        assert bpy.ops.gp2m.import_web(filepath=str(out)) == {"FINISHED"}
        again_comp = bpy.context.view_layer.objects.active
        again = tmp_path / "again.json"
        assert bpy.ops.gp2m.export_web(filepath=str(again)) == {"FINISHED"}
        twice = json.loads(again.read_text(encoding="utf-8"))["state"]
        sub("engine")._state.pop(again_comp.name, None)
        assert [x["id"] for x in twice["desk"]["extra"] if x["kind"] == "inst"] == [
            x["id"] for x in state["desk"]["extra"] if x["kind"] == "inst"]
        assert sorted(l["id"] for l in twice["desk"]["links"] if l["out"] == "i") == sorted(
            l["id"] for l in state["desk"]["links"] if l["out"] == "i")
        assert {x["id"]: x["levels"] for x in twice["layers"] if "levels" in x} == {
            x["id"]: x["levels"] for x in state["layers"] if "levels" in x}
        desk = state["desk"]
        extra = {x["id"]: x for x in desk["extra"]}
        assert extra["f"] == {"id": "f", "kind": "fx", "effect": "filter",
                              "set": {"type": "LOWPASS", "cutoff": 0.3, "res": 0.2, "mix": 1.0}}
        assert extra["o"]["rate"] == 2 and extra["m"]["name"] == "Il mio mixer"
        links = {(l["from"], l["to"]): l for l in desk["links"]}
        assert links[("la", "m")]["vol"] == pytest.approx(0.7) and links[("la", "m")]["id"] == "w1"
        assert links[("o", "f")]["param"] == "f:f:cutoff"  # a value wire, kept as it was
        assert ("lb", "f") in links and ("f", "e") in links
        assert desk["auto"] == {"v:la": [[0, 0.5]]} and desk["nodes"]["s"] == {"x": 600, "y": 0}
        assert extra["c"]["name"] == "Idee" and (extra["c"]["w"], extra["c"]["h"]) == (500, 260)
        assert extra["t"]["text"] == "# Ritornello\nPiù forte"
    finally:
        sub("engine")._state.pop(comp.name, None)


def test_scrivania_effect_and_mix_nodes_play(comp):
    node_tree, engine = sub("node_tree"), sub("engine")
    gp = comp.data
    tree = node_tree.ensure_tree(comp)
    names = [layer.name for layer in sub("board").user_layers(gp)]
    mixer = next(n for n in tree.nodes if n.bl_idname == "DoodleMixerNode")
    speaker = next(n for n in tree.nodes if n.bl_idname == "DoodleSpeakerNode")
    tree.links.remove(speaker.inputs[0].links[0])
    echo = tree.nodes.new("DoodleFxNode")
    echo.effect = "use_echo"
    echo.fx.delay_mix = 0.4
    tree.links.new(mixer.outputs[0], echo.inputs[0])
    tree.links.new(echo.outputs[0], speaker.inputs[0])
    found = node_tree.route_effects(gp, names[0])
    assert len(found) == 1 and found[0]["use_echo"] and found[0]["delay_mix"] == pytest.approx(0.4)
    fx = engine.desk_fx(gp, names[0])
    assert len(fx) == 1 and fx[0].delay_mix == pytest.approx(0.4)
    desk = node_tree.to_desk(tree)
    x = next(e for e in desk["extra"] if e["kind"] == "fx")
    assert x["effect"] == "use_echo" and x["set"]["delay_mix"] == pytest.approx(0.4)
    echo.mute = True  # a muted node lets nothing through, as on the web desk
    assert sub("props").layer_silent(gp, names[0])
    echo.mute = False
    mix = tree.nodes.new("DoodleMixNode")
    tree.links.remove(echo.outputs[0].links[0])
    tree.links.new(echo.outputs[0], mix.inputs["B"])
    tree.links.new(mix.outputs[0], speaker.inputs[0])
    mix.fac = 0.25
    assert node_tree.route_gain(gp, names[0])[0] == pytest.approx(0.25)


def test_scrivania_note_nodes_change_what_plays(comp):
    node_tree, engine = sub("node_tree"), sub("engine")
    s = comp.gp2m
    s.scale, s.root, s.bpm = "MAJOR", "C", 120.0
    add_stroke(comp, 0, line(comp, 1.0, 3.0, 60))  # C4 for two seconds
    assert [n.pitch for n in engine.regenerate(comp, force=True).notes] == [60]
    gp = comp.data
    tree = node_tree.ensure_tree(comp)
    name = sub("board").user_layers(gp)[0].name
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode" and n.layer == name)
    mixer = next(n for n in tree.nodes if n.bl_idname == "DoodleMixerNode")
    tree.links.remove(track.outputs[0].links[0])
    chord = tree.nodes.new("DoodleNoteNode")
    chord.kind = "chord"
    chord.chord = "maj"
    up = tree.nodes.new("DoodleNoteNode")
    up.kind, up.octs = "transpose", 1
    tree.links.new(track.outputs[0], chord.inputs[0])
    tree.links.new(chord.outputs[0], up.inputs[0])
    tree.links.new(up.outputs[0], mixer.inputs[-1])
    assert [x["kind"] for x in node_tree.route_notes(gp, name)] == ["chord", "transpose"]
    result = engine.regenerate(comp, force=True)
    assert sorted(n.pitch for n in result.notes) == [72, 76, 79]  # C major, an octave up
    desk = node_tree.to_desk(tree)
    notes = {x["kind"]: x for x in desk["extra"] if x["kind"] in ("chord", "transpose")}
    assert notes["chord"]["set"] == {"chord": "maj"}
    assert notes["transpose"]["set"] == {"semi": 0, "octs": 1}
    node_tree.from_desk(tree, desk, gp)  # and back: the same notes
    again = {n.kind: n for n in tree.nodes if n.bl_idname == "DoodleNoteNode"}
    assert again["chord"].chord == "maj" and again["transpose"].octs == 1
    assert sorted(n.pitch for n in engine.regenerate(comp, force=True).notes) == [72, 76, 79]
    # The Timeline shows them before the sound is ready (the preview of the notes)...
    mixer = sub("mixer")
    reads = sub("reader").read_composition(comp, bpy.context.scene.frame_start)
    inputs = engine._layer_inputs(comp, reads, envelopes={})
    shown, _curves = mixer.preview(inputs, engine.board_spec(s), sub("prefs").get_mapping())
    assert sorted(n.pitch for n in shown) == [72, 76, 79]
    # ...and a legato layer goes through them too.
    sub("props").find_layer_settings(gp, name).mode = "LEGATO"
    result = engine.regenerate(comp, force=True)
    assert sorted(n.pitch for n in result.notes) == [72, 76, 79]
    inputs = engine._layer_inputs(comp, sub("reader").read_composition(
        comp, bpy.context.scene.frame_start), envelopes={})
    assert inputs[0].mode == "LEGATO" and inputs[0].note_fx
    shown, _curves = mixer.preview(inputs, engine.board_spec(s), sub("prefs").get_mapping())
    assert sorted(n.pitch for n in shown) == [72, 76, 79]


def test_scrivania_workflow_note_nodes_round_trip(comp):
    node_tree, engine = sub("node_tree"), sub("engine")
    s = comp.gp2m
    s.scale, s.root, s.bpm = "MAJOR", "C", 120.0
    add_stroke(comp, 0, line(comp, 1.0, 3.0, 60))
    gp = comp.data
    tree = node_tree.ensure_tree(comp)
    name = sub("board").user_layers(gp)[0].name
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode" and n.layer == name)
    mixer = next(n for n in tree.nodes if n.bl_idname == "DoodleMixerNode")
    tree.links.remove(track.outputs[0].links[0])
    echo = tree.nodes.new("DoodleNoteNode")
    echo.kind, echo.reps, echo.etime, echo.esemi = "echo", 2, "1", 12
    keep = tree.nodes.new("DoodleNoteNode")
    keep.kind, keep.lo, keep.hi = "pfilter", 70, 100
    tree.links.new(track.outputs[0], echo.inputs[0])
    tree.links.new(echo.outputs[0], keep.inputs[0])
    tree.links.new(keep.outputs[0], mixer.inputs[-1])
    assert [x["kind"] for x in node_tree.route_notes(gp, name)] == ["echo", "pfilter"]
    assert sorted(n.pitch for n in engine.regenerate(comp, force=True).notes) == [72, 84]
    desk = node_tree.to_desk(tree)
    got = {x["kind"]: x for x in desk["extra"] if x["kind"] in ("echo", "pfilter")}
    assert got["echo"]["set"]["etime"] == 1.0 and got["echo"]["set"]["reps"] == 2
    assert got["pfilter"]["set"] == {"keep": "in", "lo": 70, "hi": 100}
    node_tree.from_desk(tree, desk, gp)
    again = {n.kind: n for n in tree.nodes if n.bl_idname == "DoodleNoteNode"}
    assert again["echo"].etime == "1" and again["pfilter"].lo == 70
    val = tree.nodes.new("DoodleValueNode")
    val.kind = "map"
    assert [i.name for i in val.inputs][0] == "Valore" and val.web_set()["hi"] == 1.0


def test_scrivania_value_nodes_move_the_sound(comp):
    import numpy as np
    node_tree, engine, effects = sub("node_tree"), sub("engine"), sub("effects")
    gp = comp.data
    comp.gp2m.length, comp.gp2m.bpm = 8.0, 120.0  # 16 beats: an Oscillatore at 1 = 4 turns
    tree = node_tree.ensure_tree(comp)
    names = [layer.name for layer in sub("board").user_layers(gp)]
    # Colours by type, as in the web app: tracks are notes (indigo), the Mixer audio (green).
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode" and n.layer == names[0])
    mixer = next(n for n in tree.nodes if n.bl_idname == "DoodleMixerNode")
    assert node_tree.node_type(track) == "notes" and node_tree.node_type(mixer) == "audio"
    # Bodies stay grey (the header of a Python node is always red): sockets carry the type.
    assert not track.use_custom_color and not mixer.use_custom_color
    assert tuple(track.outputs[0].draw_color(bpy.context, track)) == pytest.approx(node_tree.GREEN)
    assert tuple(mixer.outputs[0].draw_color(bpy.context, mixer)) == \
        pytest.approx(node_tree.DARK_GREEN)
    speaker = next(n for n in tree.nodes if n.bl_idname == "DoodleSpeakerNode")
    assert tuple(speaker.inputs[0].draw_color(bpy.context, speaker)) == \
        pytest.approx(node_tree.DARK_GREEN)  # an input wears what comes in
    mixer.use_custom_color, mixer["gp2m_paint"] = True, "audio"
    mixer.color = node_tree.tint("audio")
    node_tree.refresh(tree)  # a body an earlier version tinted goes back to grey
    assert not mixer.use_custom_color
    # An effect node whose cutoff an Oscillatore moves: an Automation around its value.
    speaker = next(n for n in tree.nodes if n.bl_idname == "DoodleSpeakerNode")
    tree.links.remove(speaker.inputs[0].links[0])
    flt = tree.nodes.new("DoodleFxNode")
    flt.fx.filter_cutoff = 0.5
    tree.links.new(mixer.outputs[0], flt.inputs[0])
    tree.links.new(flt.outputs[0], speaker.inputs[0])
    lfo = tree.nodes.new("DoodleValueNode")
    assert lfo.kind == "lfo" and node_tree.node_type(lfo) == "value"
    cutoff = next(x for x in flt.inputs if getattr(x, "key", "") == "cutoff")
    tree.links.new(lfo.outputs[0], cutoff)
    fx = engine.desk_fx(gp, names[0], 8.0)
    assert isinstance(fx[0].filter_cutoff, effects.Automation)
    values = fx[0].filter_cutoff.values
    assert values.min() == pytest.approx(0.25, abs=0.02) and values.max() == pytest.approx(0.75, abs=0.02)
    desk = node_tree.to_desk(tree)
    wire = next(l for l in desk["links"] if l.get("param"))
    assert wire == {"id": wire["id"], "from": lfo.web_id, "out": "o", "to": flt.web_id,
                    "param": f"f:{flt.web_id}:cutoff"}
    # A Numero on the volume of a Traccia: the layer plays at that volume.
    num = tree.nodes.new("DoodleValueNode")
    num.kind, num.value = "num", 0.25
    vol = next(x for x in track.inputs if getattr(x, "key", "") == "v")
    tree.links.new(num.outputs[0], vol)
    env, moved = engine.desk_envelope(gp, names[0], None, 8.0)
    assert moved and np.allclose(env.volume, 0.25)
    # A value into a sound socket is no wire for the desk.
    tree.links.new(num.outputs[0], mixer.inputs[-1])
    assert not any(l["from"] == num.web_id and not l.get("param")
                   for l in node_tree.to_desk(tree)["links"])
    # And back from the desk: the same grey wires (the old nodes are gone: keep their ids).
    num_id, flt_id = num.web_id, flt.web_id
    node_tree.from_desk(tree, node_tree.to_desk(tree), gp)
    again = {n.web_id: n for n in tree.nodes if getattr(n, "web_id", "")}
    assert again[num_id].kind == "num" and again[num_id].value == pytest.approx(0.25)
    assert any(x.is_linked for x in again[flt_id].inputs if getattr(x, "key", "") == "cutoff")
    result = engine.regenerate(comp, force=True)
    assert result is not None


def test_scrivania_value_moves_a_note_node(comp):
    node_tree, engine = sub("node_tree"), sub("engine")
    s = comp.gp2m
    s.scale, s.root, s.bpm, s.length = "MAJOR", "C", 120.0, 8.0
    add_stroke(comp, 0, line(comp, 1.0, 3.0, 60))
    gp = comp.data
    tree = node_tree.ensure_tree(comp)
    name = sub("board").user_layers(gp)[0].name
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode" and n.layer == name)
    mixer = next(n for n in tree.nodes if n.bl_idname == "DoodleMixerNode")
    tree.links.remove(track.outputs[0].links[0])
    up = tree.nodes.new("DoodleNoteNode")
    up.kind = "transpose"
    tree.links.new(track.outputs[0], up.inputs[0])
    tree.links.new(up.outputs[0], mixer.inputs[-1])
    num = tree.nodes.new("DoodleValueNode")
    num.kind, num.value = "num", 0.75  # semitones -24..24: +12
    semi = next(x for x in up.inputs if getattr(x, "key", "") == "semi")
    tree.links.new(num.outputs[0], semi)
    found = node_tree.route_notes(gp, name)
    assert found[0]["curves"]["semi"][0] == pytest.approx(12.0)
    assert [n.pitch for n in engine.regenerate(comp, force=True).notes] == [72]


def test_scrivania_mix_fac_inviluppo_and_progressione(comp):
    import numpy as np
    node_tree, engine = sub("node_tree"), sub("engine")
    s = comp.gp2m
    s.scale, s.root, s.bpm, s.length = "MAJOR", "C", 120.0, 8.0
    add_stroke(comp, 0, line(comp, 1.0, 3.0, 60))
    gp = comp.data
    tree = node_tree.ensure_tree(comp)
    names = [layer.name for layer in sub("board").user_layers(gp)]
    mixer = next(n for n in tree.nodes if n.bl_idname == "DoodleMixerNode")
    speaker = next(n for n in tree.nodes if n.bl_idname == "DoodleSpeakerNode")
    tree.links.remove(speaker.inputs[0].links[0])
    # The Fattore of a Mix A/B moved by a Numero: the volume of the wire goes in the envelope.
    mix = tree.nodes.new("DoodleMixNode")
    tree.links.new(mixer.outputs[0], mix.inputs["B"])
    tree.links.new(mix.outputs[0], speaker.inputs[0])
    num = tree.nodes.new("DoodleValueNode")
    num.kind, num.value = "num", 0.2
    tree.links.new(num.outputs[0], next(x for x in mix.inputs if getattr(x, "key", "") == "fac"))
    assert node_tree.route_gain(gp, names[0])[0] == pytest.approx(1.0)
    env, moved = engine.desk_envelope(gp, names[0], None, 8.0)
    layer = gp.layers[names[0]]
    assert moved and np.allclose(env.volume, 0.2 * layer.opacity)
    # An Inviluppo hearing the first layer ducks the Fattore: it learns after a render.
    inv = tree.nodes.new("DoodleValueNode")
    inv.kind = "env"
    assert inv.inputs[0].bl_idname == "DoodleSocketAudio" and inv.amount == pytest.approx(-0.6)
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode" and n.layer == names[0])
    tree.links.new(track.outputs[0], inv.inputs[0])
    tree.links.remove(num.outputs[0].links[0])
    tree.links.new(inv.outputs[0], next(x for x in mix.inputs if getattr(x, "key", "") == "fac"))
    result = engine.regenerate(comp, force=True)
    assert result is not None
    data = node_tree._env_data[tree.name]
    assert inv.web_id in data and data[inv.web_id].max() == pytest.approx(1.0)
    desk = node_tree.to_desk(tree)
    assert any(l["to"] == inv.web_id and not l.get("param") for l in desk["links"])
    # A Progressione on the wire: the drawn C becomes C major with its bass.
    for link in list(track.outputs[0].links):
        tree.links.remove(link)
    prog = tree.nodes.new("DoodleNoteNode")
    prog.kind = "prog"
    tree.links.new(track.outputs[0], prog.inputs[0])
    tree.links.new(prog.outputs[0], mixer.inputs[-1])
    notes = engine.regenerate(comp, force=True).notes
    assert sorted({n.pitch % 12 for n in notes}) == [0, 4, 7] and len(notes) == 4
    x = next(e for e in node_tree.to_desk(tree)["extra"] if e["kind"] == "prog")
    assert x["set"] == {"giro": "pop", "every": 4, "voicing": "triad", "rhythm": "hold",
                        "bass": "on", "center": 62}


def test_scrivania_pilota_writes_the_music_as_keyframes(comp):
    node_tree, engine, pilot = sub("node_tree"), sub("engine"), sub("pilot")
    s = comp.gp2m
    s.bpm, s.length = 120.0, 4.0
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    add_stroke(comp, 0, line(comp, 2.0, 3.0, 64))
    gp = comp.data
    tree = node_tree.ensure_tree(comp)
    name = sub("board").user_layers(gp)[0].name
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode" and n.layer == name)
    p = tree.nodes.new("DoodlePilotNode")
    p.label = "Battito"
    p.use_bande, p.bands = True, 4
    assert node_tree.node_type(p) == "export"
    tree.links.new(track.outputs[0], p.inputs[0])
    heard = []
    table = bpy.app.driver_namespace.setdefault("better_addons_events", {})
    table.setdefault("doodle.render_finito", {})["test"] = lambda c: heard.append(c.composition)
    try:
        engine.regenerate(comp, force=True)
    finally:
        table["doodle.render_finito"].pop("test", None)
    assert heard and heard[-1] == comp
    target = p.target
    assert target is not None and target.name == "Pilota · Battito"
    assert {"volume", "colpo", "nota", "banda_1", "banda_4"} <= set(target.keys())
    curves = sub("animix").fcurves(target)
    scene = bpy.context.scene
    start = engine.composition_start_frame(comp, scene)
    fps = scene.render.fps / scene.render.fps_base
    colpo = curves['["colpo"]']
    assert colpo.evaluate(start) == pytest.approx(1.0, abs=1e-3)
    assert colpo.evaluate(start + 2.0 * fps) == pytest.approx(1.0, abs=1e-3)
    nota = curves['["nota"]']
    assert nota.evaluate(start + 0.5 * fps) == pytest.approx(60 / 127, abs=1e-3)
    assert nota.evaluate(start + 2.5 * fps) == pytest.approx(64 / 127, abs=1e-3)
    assert curves['["volume"]'].evaluate(start + 1.5 * fps) < 0.2
    group = bpy.data.node_groups["Doodle Music · Leggi · Battito"]
    outs = [i.name for i in group.interface.items_tree if getattr(i, "in_out", "") == "OUTPUT"]
    assert outs == ["volume", "colpo", "nota", "banda_1", "banda_2", "banda_3", "banda_4"]
    x = next(e for e in node_tree.to_desk(tree)["extra"] if e["kind"] == "pilot")
    assert x["set"]["bands"] == 4 and x["set"]["bande"] is True
    # Notes during Play: doodle.nota on the shared bus
    got = []
    table.setdefault("doodle.nota", {})["test"] = lambda c: got.append(c.pitch)
    try:
        pilot._last_frame[scene.name] = start + int(1.9 * fps)
        playing = pilot._playing
        pilot._playing = lambda: True
        scene.frame_current = start + int(2.1 * fps)
        pilot.on_frame_change(scene)
    finally:
        pilot._playing = playing
        table["doodle.nota"].pop("test", None)
    assert got == [64]
    # One output per note: a light that switches on with C4 and off with E4.
    p.use_singles = True
    engine.regenerate(comp, force=True)
    assert {"nota_C4", "nota_E4"} <= set(target.keys())
    assert set(target["gp2m_channels"].split(",")) >= {"volume", "nota_C4", "nota_E4"}
    assert [t for t, _n in pilot.pilots()] == [target]
    light = bpy.data.lights.new("Lampada", "POINT")
    lamp = bpy.data.objects.new("Lampada", light)
    scene.collection.objects.link(lamp)

    def energy():
        return lamp.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.energy
    try:
        pilot.follow_property(light, "energy", -1, target, "nota_C4", 0.0, 500.0)
        curves = sub("animix").fcurves(target)
        c4 = curves['["nota_C4"]']
        assert c4.evaluate(start + 0.5 * fps) == pytest.approx(1.0)
        assert c4.evaluate(start + 2.5 * fps) == pytest.approx(0.0)
        driver = light.animation_data.drivers[0].driver
        assert driver.expression == "0 + 500 * v" and driver.variables[0].targets[0].id == target
        scene.frame_set(int(start + 0.5 * fps))
        assert energy() == pytest.approx(500.0, abs=1e-3)  # a simple expression: no scripts
        scene.frame_set(int(start + 2.5 * fps))
        assert energy() == pytest.approx(0.0, abs=1e-3)
    finally:
        bpy.data.objects.remove(lamp)
        bpy.data.lights.remove(light)
    p.use_singles = False
    engine.regenerate(comp, force=True)
    assert "nota_C4" not in target.keys()  # outputs of an earlier render go away


def _grains(obj):
    """Positions of the points (the grains) of the evaluated object, in its own space."""
    geometry = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    cloud = geometry.pointcloud
    if cloud is None:
        return np.zeros((0, 3))
    co = np.zeros(len(cloud.points) * 3, np.float32)
    cloud.attributes["position"].data.foreach_get("vector", co)
    return co.reshape(-1, 3)


def test_scrivania_sabbia_e_trama_in_geometry_nodes(comp):
    node_tree, engine, visuals, vis_data = sub("node_tree"), sub("engine"), sub("visuals"), \
        sub("vis_data")
    s = comp.gp2m
    s.bpm, s.length = 120.0, 4.0
    add_stroke(comp, 0, line(comp, 0.0, 2.0, 60))
    add_stroke(comp, 0, line(comp, 2.0, 4.0, 72))
    gp = comp.data
    tree = node_tree.ensure_tree(comp)
    name = sub("board").user_layers(gp)[0].name
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode" and n.layer == name)
    sand = tree.nodes.new("DoodleVisualNode")
    sand.kind, sand.label = "sand", "Piastra"
    weave = tree.nodes.new("DoodleVisualNode")
    weave.kind, weave.label, weave.style = "weave", "Stampa", "weave"
    assert node_tree.node_type(sand) == "visual" and sand.draw_label() == "Piastra"
    tree.links.new(track.outputs[0], sand.inputs[0])
    tree.links.new(track.outputs[0], weave.inputs[0])
    engine.regenerate(comp, force=True)
    obj = sand.target
    assert obj is not None and obj.name == "Sabbia · Piastra"
    mod = obj.modifiers["Sabbia 1"]
    assert mod.node_group.name == "Doodle Music · Sabbia"
    assert visuals.get_input(mod, "Dati").name == obj["gp2m_dati"].split(",")[0]
    data = bpy.data.objects[obj["gp2m_dati"].split(",")[0]]
    scene = bpy.context.scene
    start = engine.composition_start_frame(comp, scene)
    fps = scene.render.fps / scene.render.fps_base
    row = int(1.5 * fps)
    rows = {a.name: a.data[row].value for a in data.data.attributes
            if a.name[:1] in "pqwk" and a.name[1:].isdigit() or a.name == "energia"}
    n, m = vis_data.MODES[60 - vis_data.SAND_LO]
    assert rows["p1"] == pytest.approx(n * np.pi, abs=1e-4)
    assert rows["q1"] == pytest.approx(m * np.pi, abs=1e-4)
    assert rows["energia"] > 0.1
    # The grains gather on the lines that stand still: far less plate under them than at random.
    first = None
    for f in range(scene.frame_start, start + row + 1):
        scene.frame_set(f)
        if first is None:
            first = _grains(obj).copy()
    grains = _grains(obj)
    assert np.abs(grains - first).mean() > 0.01 * sand.size
    assert len(grains) == 12000
    size = sand.size
    xy = grains[:, :2] / size + 0.5
    still = np.mean([abs(vis_data.sand_field(rows, x, y)) for x, y in xy[:3000]])
    rng = np.random.default_rng(1)
    loose = np.mean([abs(vis_data.sand_field(rows, x, y)) for x, y in rng.random((3000, 2))])
    assert still < loose * 0.6, (still, loose)
    # Trama: the weave of the loop, woven as it plays
    print_obj = weave.target
    assert print_obj.name == "Trama · Stampa"
    assert print_obj.modifiers["Trama"].node_group.name == "Doodle Music · Trama · Tessuto"
    mesh = print_obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    assert len(mesh.polygons) > 1 + 32  # the paper, the warp, some weft
    weave.style = "ribbon"  # another style at once, without a new render
    assert print_obj.modifiers["Trama"].node_group.name == "Doodle Music · Trama · Nastro"
    mesh = print_obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    assert len(mesh.polygons) > 20
    weave.style = "fog"
    mesh = print_obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    assert len(mesh.polygons) > 6 * 40
    # the same graph as the web app
    desk = node_tree.to_desk(tree)
    x = next(e for e in desk["extra"] if e["kind"] == "sand")
    assert x["set"]["shake"] == 0.5 and x["set"]["bg"] == "black"
    y = next(e for e in desk["extra"] if e["kind"] == "weave")
    assert y["set"]["style"] == "fog"
    weave.load_set({"style": "cuts"})  # a look only the app has: drawn as before, kept for the app
    assert weave.style == "fog" and weave.web_set()["style"] == "cuts"
    plain = tree.nodes.new("DoodleVisualNode")  # every look is a visualizer of its own, called as it is
    plain.kind, plain.style = "weave", "ribbon"
    assert plain.name == "Nastro"
    plain.load_set({"style": "checks", "scale": 0.5})
    assert plain.name == "Scacchi" and plain.web_set()["style"] == "checks"
    tree.nodes.remove(plain)
    weave.style = "ribbon"
    assert weave.web_set()["style"] == "ribbon"
    assert {(link["from"], link["to"]) for link in desk["links"]} >= {
        (track.web_id, sand.web_id), (track.web_id, weave.web_id)}


def test_scrivania_luce_e_materiale_seguono_la_musica(comp):
    node_tree, engine = sub("node_tree"), sub("engine")
    s = comp.gp2m
    s.bpm, s.length = 120.0, 4.0
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    add_stroke(comp, 0, line(comp, 2.0, 3.0, 64))
    tree = node_tree.ensure_tree(comp)
    name = sub("board").user_layers(comp.data)[0].name
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode" and n.layer == name)
    lamp = tree.nodes.new("DoodleDriveNode")
    lamp.label, lamp.only = "Palco", "C4"
    glow = tree.nodes.new("DoodleDriveNode")
    glow.kind, glow.label, glow.source = "material", "Neon", "GATE"
    assert glow.high == 10.0 and glow.draw_label() == "Neon"
    assert node_tree.node_type(lamp) == "export"
    tree.links.new(track.outputs[0], lamp.inputs[0])
    tree.links.new(track.outputs[0], glow.inputs[0])
    engine.regenerate(comp, force=True)
    scene = bpy.context.scene
    start = engine.composition_start_frame(comp, scene)
    fps = scene.render.fps / scene.render.fps_base
    light = lamp.light
    assert light is not None and light.type == "LIGHT" and light.name == "Luce · Palco"
    assert set(lamp["gp2m_heard"].split(",")) >= {"C4", "E4"}
    mat = glow.material
    assert mat is not None and mat.name == "Materiale · Neon"
    sign = bpy.data.objects.new("Insegna", bpy.data.meshes.new("Insegna"))
    sign.data.materials.append(mat)
    scene.collection.objects.link(sign)

    def at(t):
        scene.frame_set(int(start + t * fps))
        deps = bpy.context.evaluated_depsgraph_get()
        energy = light.evaluated_get(deps).data.energy
        nodes = mat.evaluated_get(deps).node_tree.nodes
        bsdf = next(n for n in nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
        return energy, bsdf.inputs["Emission Strength"].default_value
    assert at(0.5) == pytest.approx((1000.0, 10.0), abs=1e-3)
    assert at(2.5) == pytest.approx((0.0, 10.0), abs=1e-3)  # E4: only the neon, the light wants C4
    assert at(1.5) == pytest.approx((0.0, 0.0), abs=1e-3)  # silence
    desk = node_tree.to_desk(tree)
    x = next(e for e in desk["extra"] if e["kind"] == "light")
    assert x["set"]["only"] == "C4" and x["set"]["high"] == 1000.0
    assert any(e["kind"] == "material" for e in desk["extra"])


# --- File audio, and every number of Blender that follows the music -------------------------

def _beats(path, fmt="WAV", seconds=4.0, rate=44100):
    """A kick at every second and a high tone under it from 2 s, as a file."""
    n = int(seconds * rate)
    t = np.arange(n) / rate
    out = np.where(t >= 2.0, 0.05, 0.0) * np.sin(2 * np.pi * 9000 * t)
    for at in np.arange(0.0, seconds, 1.0) + 0.25:
        i = int(at * rate)
        u = np.arange(int(0.2 * rate)) / rate
        out[i:i + len(u)] += 0.8 * np.sin(2 * np.pi * 60 * u) * np.exp(-u * 20)
    sub("engine").write_audio(str(path), np.repeat(out[:, None], 2, 1).astype(np.float32), rate, fmt)
    return str(path)


def _drive(tree, source_node, kind, **values):
    node = tree.nodes.new("DoodleDriveNode")
    node.kind = kind
    for key, value in values.items():
        setattr(node, key, value)
    tree.links.new(source_node.outputs[0], node.inputs[0])
    return node


def _music_strips(scene):
    return [s for s in scene.sequence_editor.strips if s.get("gp2m_music_file")]


@pytest.fixture
def cube(comp):
    obj = bpy.data.objects.new("Cubo", bpy.data.meshes.new("Cubo"))
    bpy.context.scene.collection.objects.link(obj)
    yield obj
    bpy.data.objects.remove(obj)


@pytest.mark.parametrize("fmt", ["WAV", "MP3"])
def test_file_audio_plays_and_drives(comp, cube, tmp_path, fmt):
    engine = sub("engine")
    comp.gp2m.length = 2.0
    path = _beats(tmp_path / f"brano.{fmt.lower()}", fmt)
    assert bpy.ops.gp2m.import_music("EXEC_DEFAULT", filepath=path) == {"FINISHED"}
    tree = comp.data.gp2m_tree  # made by the import
    node = next(n for n in tree.nodes if n.bl_idname == "DoodleMusicFileNode")
    assert node.outputs[0].links[0].to_node.bl_idname == "DoodleSpeakerNode"
    size = _drive(tree, node, "object", object=cube, prop="Scale", source="BASS")
    assert (size.low, size.high) == (0.0, 1.0)
    size.low = 1.0
    size.high = 3.0
    kick = _drive(tree, node, "object", object=cube, prop="Location Z", source="HIT", only="bassi")
    high = _drive(tree, node, "object", object=cube, prop="Location X", source="HIGH")
    engine.regenerate(comp, force=True)
    assert not any(n.get("gp2m_problem") for n in (size, kick, high))
    assert "bassi" in kick["gp2m_heard"]
    scene = bpy.context.scene
    start, fps = engine.composition_start_frame(comp, scene), scene.render.fps / scene.render.fps_base

    def at(t):
        scene.frame_set(int(round(start + t * fps)))
        return tuple(cube.scale), cube.location.x, cube.location.z
    scale, _x, z = at(1.3)
    assert min(scale) > 2.0 and scale[0] == scale[2] and z > 0.5
    scale, x, z = at(1.95)
    assert max(scale) < 1.1 and x < 0.1 and z < 0.05
    assert at(3.6)[1] > 0.8  # past the end of the composition: the song goes on
    # its strip
    strip, = _music_strips(scene)
    assert strip.sound == node.sound and not strip.mute
    assert strip.content_start == start
    node.start, node.volume = 1.0, 0.5
    engine.regenerate(comp, force=True)
    strip, = _music_strips(scene)
    assert strip.content_start == round(start + fps) and strip.volume == pytest.approx(0.5)
    assert at(2.3)[2] > 0.5 and at(0.3)[2] < 0.05  # the keyframes moved with it
    strip.content_start += 2 * fps  # by hand in the Sequencer: the node follows
    engine.regenerate(comp, force=True)
    assert node.start == pytest.approx(3.0, abs=0.05) and at(3.3)[2] > 0.5
    tree.links.remove(node.outputs[0].links[0])  # no wire to the Speaker: silent, still drives
    engine.regenerate(comp, force=True)
    assert _music_strips(scene)[0].mute and at(3.3)[2] > 0.5
    tree.nodes.remove(node)
    engine.regenerate(comp, force=True)
    assert _music_strips(scene) == []


def test_file_audio_in_the_desk_dict(comp, tmp_path):
    node_tree = sub("node_tree")
    bpy.ops.gp2m.import_music("EXEC_DEFAULT", filepath=_beats(tmp_path / "a.wav"))
    tree = comp.data.gp2m_tree
    node = next(n for n in tree.nodes if n.bl_idname == "DoodleMusicFileNode")
    node.start = 1.5
    drive = _drive(tree, node, "modifier", item="Build", source="MID", release=0.5, low=-2.0)
    tree.links.new(node.outputs[0], next(
        n for n in tree.nodes if n.bl_idname == "DoodleMixerNode").inputs[-1])
    desk = node_tree.to_desk(tree)
    node_tree.from_desk(tree, desk, comp.data)
    again = node_tree.to_desk(tree)
    pick = lambda d: sorted((x["id"], x["kind"], str(x.get("set"))) for x in d["extra"])  # noqa: E731
    assert pick(again) == pick(desk)
    assert {(a["from"], a["to"]) for a in again["links"]} == \
        {(a["from"], a["to"]) for a in desk["links"]}
    back = next(n for n in tree.nodes if n.bl_idname == "DoodleMusicFileNode")
    assert back.sound is not None and back.start == 1.5 and drive is not None


def _amount_group():
    group = bpy.data.node_groups.new("Onda", "GeometryNodeTree")
    group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    amount = group.interface.new_socket("Quanto", in_out="INPUT", socket_type="NodeSocketFloat")
    amount.default_value = 0.4
    group.interface.new_socket("Quanti", in_out="INPUT", socket_type="NodeSocketInt")
    group.interface.new_socket("Verso", in_out="INPUT", socket_type="NodeSocketVector")
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    a, b = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
    group.links.new(a.outputs[0], b.inputs[0])
    return group


def test_drawn_track_drives_every_part_of_blender(comp, cube):
    """Geometry Nodes, a modifier, a Grease Pencil effect, the compositor, a light, a material."""
    node_tree, engine, targets = sub("node_tree"), sub("engine"), sub("drive_targets")
    s = comp.gp2m
    s.bpm, s.length = 120.0, 4.0
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    tree = node_tree.ensure_tree(comp)
    name = sub("board").user_layers(comp.data)[0].name
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode" and n.layer == name)
    scene = bpy.context.scene

    mod = cube.modifiers.new("Onda", "NODES")
    mod.node_group = _amount_group()
    cube.modifiers.new("Array", "ARRAY")
    gp = bpy.data.objects.new("Disegno", bpy.data.grease_pencils.new("Disegno"))
    scene.collection.objects.link(gp)
    blur = gp.shader_effects.new("Sfoca", "FX_BLUR")
    comp_group = bpy.data.node_groups.new("Bagliore", "CompositorNodeTree")
    comp_group.interface.new_socket("Image", in_out="INPUT", socket_type="NodeSocketColor")
    comp_group.interface.new_socket("Forza", in_out="INPUT", socket_type="NodeSocketFloat")
    comp_group.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    glare = comp_group.nodes.new("CompositorNodeGlare")
    effect = None
    if hasattr(scene, "compositor_effects"):
        effect = scene.compositor_effects.new("Bagliore")
        effect.node_group = comp_group
    else:  # Blender 5.2: one group, with no inputs of its own
        scene.compositing_node_group = comp_group
    lamp = bpy.data.objects.new("Faro", bpy.data.lights.new("Faro", "POINT"))
    scene.collection.objects.link(lamp)
    mat = bpy.data.materials.new("Pelle")
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    bpy.context.view_layer.update()

    geo = _drive(tree, track, "geonodes", object=cube)
    assert geo.item == "Onda"  # the only one: chosen by itself
    scene_choices = targets.choices(geo, scene)
    assert {"Quanto", "Quanti", "Verso", "Verso X"} <= set(scene_choices)
    geo.prop = "Quanto"
    assert (geo.low, geo.high) == pytest.approx((0.0, 0.4))
    count = _drive(tree, track, "geonodes", object=cube, prop="Quanti", high=5.0)
    array = _drive(tree, track, "modifier", object=cube, item="Array", prop="Count", low=1, high=4)
    show = _drive(tree, track, "modifier", object=cube, item="Array", prop="Realtime")
    fx = _drive(tree, track, "gpfx", object=gp, item="Sfoca", prop="Size X", high=80.0)
    listed = targets.items(_drive(tree, track, "compositor"), scene)
    assert "Bagliore › Glare" in listed and ("Bagliore" in listed) == (effect is not None)
    out = _drive(tree, track, "compositor", item="Bagliore", prop="Forza", high=0.7)
    inner = _drive(tree, track, "compositor", item="Bagliore › Glare", prop="Strength", high=0.9)
    radius = _drive(tree, track, "light", light=lamp, prop="Color G")
    rough = _drive(tree, track, "material", material=mat, item=bsdf.name, prop="Roughness", high=0.8)
    engine.regenerate(comp, force=True)
    nodes = (geo, count, array, show, fx, out, inner, radius, rough)
    assert [n.get("gp2m_problem") for n in nodes if n != out or effect] \
        == [None] * (len(nodes) - (effect is None))
    start, fps = engine.composition_start_frame(comp, scene), scene.render.fps / scene.render.fps_base

    def at(t):
        scene.frame_set(int(start + t * fps))
        forza = 0.7 * (t < 1.0) if effect is None else next(
            getattr(effect.properties.inputs, i.identifier).value
            for i in comp_group.interface.items_tree if i.name == "Forza")
        return [sub("visuals").get_input(mod, "Quanto"), sub("visuals").get_input(mod, "Quanti"),
                cube.modifiers["Array"].count, cube.modifiers["Array"].show_viewport,
                blur.size[0], forza, glare.inputs["Strength"].default_value,
                lamp.data.color[1], bsdf.inputs["Roughness"].default_value]
    assert at(0.5) == pytest.approx([0.4, 5, 4, True, 80, 0.7, 0.9, 1.0, 0.8])
    assert at(2.5) == pytest.approx([0.0, 0, 1, False, 0, 0.0, 0.0, 0.0, 0.0])

    # Another number: the first one gets its value back.
    radius.prop = "Color B"
    engine.regenerate(comp, force=True)
    scene.frame_set(int(start + 2.5 * fps))
    assert tuple(lamp.data.color) == pytest.approx((1.0, 1.0, 0.0))
    # A second render of the same music writes nothing.
    write = []
    action = lamp.data.animation_data.action
    handler = lambda _s, d: write.extend(u.id.name for u in d.updates  # noqa: E731
                                         if isinstance(u.id, bpy.types.Action))
    bpy.context.view_layer.update()
    bpy.app.handlers.depsgraph_update_post.append(handler)
    try:
        engine.regenerate(comp, force=True)
        bpy.context.view_layer.update()
    finally:
        bpy.app.handlers.depsgraph_update_post.remove(handler)
    assert action.name not in write


def test_drive_never_writes_over_another_animation(comp, cube):
    node_tree, engine = sub("node_tree"), sub("engine")
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    tree = node_tree.ensure_tree(comp)
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode")
    for n in tree.nodes:
        if n.bl_idname == "DoodleTrackNode" and n.layer == sub("board").user_layers(comp.data)[0].name:
            track = n
    cube.location.x = 7.0
    cube.keyframe_insert("location", index=0, frame=1)
    mine = _drive(tree, track, "object", object=cube, prop="Location X")
    for _ in range(2):  # not at the second render either
        engine.regenerate(comp, force=True)
        assert "animazione" in mine["gp2m_problem"]
        curves = sub("curves").of(cube)
        assert [len(c.keyframe_points) for c in curves] == [1] and cube.location.x == 7.0
    cube.driver_add("location", 1)
    mine.prop = "Location Y"
    engine.regenerate(comp, force=True)
    assert "driver" in mine["gp2m_problem"]
    mine.prop = "Location Z"
    engine.regenerate(comp, force=True)
    assert mine.get("gp2m_problem") is None
    # A copy of the node does not take what the first one moves.
    copy = tree.nodes.new("DoodleDriveNode")
    copy.kind = "object"
    copy.object, copy.prop = cube, "Location Z"
    for key in ("gp2m_owner", "gp2m_driven", "gp2m_heard", "gp2m_drive_version"):
        copy[key] = mine[key]  # as Shift+D leaves them, before copy()
    copy.copy(mine)
    assert "gp2m_driven" not in copy.keys() and "gp2m_driven" in mine.keys()
    tree.links.new(track.outputs[0], copy.inputs[0])
    engine.regenerate(comp, force=True)
    assert "animazione" in copy["gp2m_problem"] and mine.get("gp2m_problem") is None


def test_right_click_makes_a_node(comp, cube):
    node_tree, engine, pilot = sub("node_tree"), sub("engine"), sub("pilot")
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    tree = node_tree.ensure_tree(comp)
    track = next(n for n in tree.nodes if n.bl_idname == "DoodleTrackNode"
                 and n.layer == sub("board").user_layers(comp.data)[0].name)
    mat = bpy.data.materials.new("Vetro")
    if mat.node_tree is None:
        mat.use_nodes = True
    sock = next(n for n in mat.node_tree.nodes
                if n.bl_idname == "ShaderNodeBsdfPrincipled").inputs["Metallic"]
    cube["forza"] = 2.0
    a = pilot.property_node(tree, mat.node_tree, sock.path_from_id("default_value"), -1, 0.0)
    b = pilot.property_node(tree, cube, '["forza"]', -1, 2.0)
    c = pilot.property_node(tree, cube, "rotation_euler", 2, 0.0)
    for node in (a, b, c):
        tree.links.new(track.outputs[0], node.inputs[0])
    engine.regenerate(comp, force=True)
    assert [n.get("gp2m_problem") for n in (a, b, c)] == [None] * 3
    scene = bpy.context.scene
    start = engine.composition_start_frame(comp, scene)
    scene.frame_set(int(start + 0.5 * scene.render.fps))
    assert (sock.default_value, cube["forza"], cube.rotation_euler.z) == pytest.approx((1, 2, 1))
    assert cube.rotation_euler.x == 0.0


def test_scrivania_strumenti_fanno_suonare_le_tracce(comp):
    node_tree, board, ops, instruments = (sub("node_tree"), sub("board"), sub("operators"),
                                          sub("instruments"))
    name = board.user_layers(comp.data)[0].name
    first = board.layer_instruments(comp, name)[0][1]
    first_ident = first.gp2m_instrument
    other = board.instrument_materials(["BELL" if first_ident != "BELL" else "PLUCK"])[0]
    other.gp2m_layer = name
    slot = ops.append_instrument(comp, other)
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 64), material_index=slot)
    settings = sub("props").find_layer_settings(comp.data, name)
    assert settings.web_plugs == ""
    # An old layer: opening the Scrivania wires a Strumento for every instrument it uses.
    tree = node_tree.ensure_tree(comp)
    track = instruments.track_node(tree, name)
    wired = {n.instrument for n, _l in instruments.wired(track)}
    assert wired == {first_ident, other.gp2m_instrument}
    assert all(n.auto for n, _l in instruments.wired(track))
    assert instruments.plugs_of(settings)["off"] == []
    assert node_tree.node_type(next(n for n, _l in instruments.wired(track))) == "inst"
    assert instruments.plugged(comp.data, name) == wired
    reads = sub("reader").read_composition(comp, bpy.context.scene.frame_current)
    layer = sub("engine")._layer_inputs(comp, reads, bpy.context.scene)[0]
    assert len(layer.strokes) == 2
    # Unplugged: its strokes are silent, the instrument goes into off.
    bell = next((n, l) for n, l in instruments.wired(track)
                if n.instrument == other.gp2m_instrument)
    tree.links.remove(bell[1])
    instruments.sync(comp)
    assert instruments.plugs_of(settings)["off"] == [instruments.web_name(other.gp2m_instrument)]
    layer = sub("engine")._layer_inputs(comp, reads, bpy.context.scene)[0]
    assert [s.instrument for s in layer.strokes] == [first_ident]
    # The unplugged node is not wired in again by the render's sync.
    instruments.sync(comp)
    assert other.gp2m_instrument not in {n.instrument for n, _l in instruments.wired(track)}
    # A new instrument plugged in takes over the strokes of the unplugged one.
    marimba = tree.nodes.new("DoodleInstNode")
    marimba.instrument = "MARIMBA"
    tree.links.new(marimba.outputs[0], track.inputs["Strumenti"])
    instruments.sync(comp)
    assert instruments.plugs_of(settings)["off"] == []

    def heard():
        reads = sub("reader").read_composition(comp, bpy.context.scene.frame_current)
        return sorted(s.instrument for s in
                      sub("engine")._layer_inputs(comp, reads, bpy.context.scene)[0].strokes)
    assert heard() == sorted([first_ident, "MARIMBA"])
    assert [i for i in instruments.used(comp, name)] == sorted(
        [first_ident, "MARIMBA"], key=[m.gp2m_instrument for m in comp.data.materials].index)
    # Another instrument in the node: its strokes come along, nothing goes off.
    marimba.instrument = "BELL"
    assert not marimba.auto
    instruments.sync(comp)
    assert heard() == sorted([first_ident, "BELL"])
    assert instruments.plugs_of(settings)["off"] == []
    # No Strumento at all: the track is silent.
    for link in list(track.inputs["Strumenti"].links):
        tree.links.remove(link)
    instruments.sync(comp)
    layer = sub("engine")._layer_inputs(comp, sub("reader").read_composition(
        comp, bpy.context.scene.frame_current), bpy.context.scene)[0]
    assert layer.strokes == []
    # The desk keeps the Strumenti and their wires (with the level ids).
    tree.links.new(marimba.outputs[0], track.inputs["Strumenti"])
    instruments.sync(comp)
    desk = node_tree.to_desk(tree)
    inst = [x for x in desk["extra"] if x["kind"] == "inst"]
    assert {x["inst"] for x in inst} >= {"BELL"}
    wires = [w for w in desk["links"] if w["out"] == "i"]
    assert len(wires) == 1 and wires[0]["to"] == track.web_id and wires[0]["port"]
    levels = instruments.levels(tree, name)
    assert levels == [{"id": wires[0]["port"], "inst": "BELL"}]
    node_tree.from_desk(tree, desk, comp.data)
    again = node_tree.to_desk(tree)
    assert [w for w in again["links"] if w["out"] == "i"] == wires
    assert instruments.levels(tree, name) == levels


def test_scrivania_strumento_nuovo_disegnando(comp):
    node_tree, board, ops, instruments = (sub("node_tree"), sub("board"), sub("operators"),
                                          sub("instruments"))
    name = board.user_layers(comp.data)[0].name
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    tree = node_tree.ensure_tree(comp)
    track = instruments.track_node(tree, name)
    assert len(instruments.wired(track)) == 1
    other = board.instrument_materials(["PAD"])[0]
    other.gp2m_layer = name
    slot = ops.append_instrument(comp, other)
    add_stroke(comp, 0, line(comp, 1.0, 2.0, 64), material_index=slot)
    sub("engine").prepare(comp, bpy.context.scene, force=True)  # the render wires it in
    assert "PAD" in {n.instrument for n, _l in instruments.wired(track)}


def test_a_new_instrument_is_heard_when_only_the_active_layer_is_rendered(comp):
    """Its Strumento is wired into the Traccia also when the other layers keep their sound."""
    node_tree, board, ops, engine = sub("node_tree"), sub("board"), sub("operators"), sub("engine")
    comp.gp2m.auto_update = False
    first = board.user_layers(comp.data)[0]
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    add_stroke(comp, 1, line(comp, 0.0, 1.0, 55))
    node_tree.ensure_tree(comp)
    comp.data.layers.active = first
    engine.regenerate(comp)
    other = board.instrument_materials(["PAD"])[0]
    other.gp2m_layer = first.name
    slot = ops.append_instrument(comp, other)
    add_stroke(comp, 0, line(comp, 2.0, 3.0, 64), material_index=slot)
    result = engine.regenerate(comp, only_active=True, skip_unchanged=True)
    assert [n.pitch for n in result.notes if n.instrument == "PAD"] == [64]


def test_a_muted_layer_does_not_stop_what_follows_the_others(comp):
    node_tree, engine, board, props = (sub("node_tree"), sub("engine"), sub("board"),
                                       sub("props"))
    comp.gp2m.auto_update = False
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    add_stroke(comp, 1, line(comp, 0.0, 1.0, 72))
    tree = node_tree.ensure_tree(comp)
    names = [layer.name for layer in board.user_layers(comp.data)[:2]]
    node = tree.nodes.new(node_tree.PILOT)
    node.use_singles = True
    for track in [n for n in tree.nodes if n.bl_idname == node_tree.TRACK and n.layer in names]:
        tree.links.new(track.outputs[0], node.inputs[0])
    props.find_layer_settings(comp.data, names[1]).mute = True
    engine.regenerate(comp, force=True)
    assert node.target["gp2m_channels"].split(",")[-1] == "nota_C4"


def test_work_asked_during_an_update_is_not_forgotten(comp, monkeypatch):
    """Asked while the timer's own function runs, a new render waited for the next edit."""
    handlers = sub("handlers")
    handlers._dirty.clear()
    handlers._full.clear()
    asked = []

    def flush(background=False):
        handlers._dirty.clear()
        handlers._full.clear()
        if not asked:
            asked.append(handlers.mark_dirty(comp))
    monkeypatch.setattr(handlers, "flush", flush)
    handlers._last_change[0] = 0.0
    assert handlers._tick() is not None
    handlers._last_change[0] = 0.0
    assert handlers._tick() is None


def test_reading_the_evaluated_strokes_is_not_an_edit(comp):
    """Opening a file with "Modificatori di Blender" on, the render was dropped by the very
    evaluation it reads: the composition had no sound until the next edit."""
    engine, handlers = sub("engine"), sub("handlers")
    comp.gp2m.auto_update = False
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    comp.gp2m.use_modifiers = True
    comp.gp2m.auto_update = True
    comp.data.update_tag()  # still to be evaluated, as after opening a file
    handlers._dirty.clear()
    handlers._full.clear()
    engine.regenerate_background(comp)
    comp.data.update_tag()
    engine.regenerate_background(comp)  # with the one before still running
    assert engine._pending[-1].current()
    assert comp.name not in handlers._dirty
    assert engine.wait_background() and engine.state(comp)["stats"]["notes"] == 1


def _keyed(target):
    return {c.data_path: [tuple(p.co) for p in c.keyframe_points] for c in sub("curves").of(target)}


def test_followers_write_only_what_changed(comp):
    """The same sound again: no keyframe, node group or data mesh is made again (Blender would
    compute again everything that reads them, and Sabbia would start from the beginning)."""
    node_tree, engine, board = sub("node_tree"), sub("engine"), sub("board")
    comp.gp2m.auto_update = False
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    tree = node_tree.ensure_tree(comp)
    name = board.user_layers(comp.data)[0].name
    track = next(n for n in tree.nodes if n.bl_idname == node_tree.TRACK and n.layer == name)
    nodes = [tree.nodes.new(k) for k in (node_tree.PILOT, node_tree.VIS, node_tree.VIS)]
    nodes[0].use_bande = nodes[0].use_singles = True
    nodes[2].kind = "weave"
    for node in nodes:
        tree.links.new(track.outputs[0], node.inputs[0])
    engine.regenerate(comp, force=True)
    pilot = nodes[0].target
    group = next(g for g in bpy.data.node_groups if g.name.startswith(sub("pilot").GN_PREFIX)
                 and sub("pilot")._heard_by(g) == pilot)
    meshes = [bpy.data.objects[n].data for v in nodes[1:] for n in v.target["gp2m_dati"].split(",")]
    values = [n.as_pointer() for n in group.nodes]
    before = _keyed(pilot)
    wrote = []
    curves = sub("curves")
    real, curves.write = curves.write, lambda *a: wrote.append(real(*a))
    try:
        engine.regenerate(comp, force=True)
        assert wrote and not any(wrote)
        assert _keyed(pilot) == before and [n.as_pointer() for n in group.nodes] == values
        assert meshes == [bpy.data.objects[n].data for v in nodes[1:]
                          for n in v.target["gp2m_dati"].split(",")]
        add_stroke(comp, 0, line(comp, 2.0, 3.0, 72))  # and another sound is written
        engine.regenerate(comp, force=True)
    finally:
        curves.write = real
    assert any(wrote) and _keyed(pilot) != before and '["nota_C5"]' in _keyed(pilot)
    assert {i.name for i in group.interface.items_tree} >= {"nota_C4", "nota_C5"}


def test_pilot_follows_the_keyframe_sections(comp):
    """With "Sezioni a keyframe" the Pilota was left without a sound to hear."""
    node_tree, engine, board = sub("node_tree"), sub("engine"), sub("board")
    comp.gp2m.auto_update = False
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    second = scene.frame_start + int(round(comp.gp2m.length * fps))
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 72), frame=second)
    comp.gp2m.use_sections = True
    tree = node_tree.ensure_tree(comp)
    name = board.user_layers(comp.data)[0].name
    track = next(n for n in tree.nodes if n.bl_idname == node_tree.TRACK and n.layer == name)
    node = tree.nodes.new(node_tree.PILOT)
    node.use_singles = True
    tree.links.new(track.outputs[0], node.inputs[0])
    engine.regenerate(comp, force=True)
    keyed = _keyed(node.target)
    high = [x for x, y in keyed['["nota_C5"]'] if y > 0]
    assert high and min(high) >= second - 1
    assert max(y for x, y in keyed['["volume"]'] if x >= second) > 0.1


def test_scrivania_di_prima_prende_gli_strumenti(comp):
    node_tree, instruments, props = sub("node_tree"), sub("instruments"), sub("props")
    name = sub("board").user_layers(comp.data)[0].name
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    tree = node_tree.ensure_tree(comp)
    track = instruments.track_node(tree, name)
    # As an earlier version left it: no Strumenti socket, a web Strumento kept as data.
    for node, _l in instruments.wired(track):
        tree.nodes.remove(node)
    track.inputs.remove(track.inputs["Strumenti"])
    props.find_layer_settings(comp.data, name).web_plugs = ""
    web = tree.nodes.new("DoodleWebNode")
    web.kind, web.web_id, web.data_json = "inst", "i9", '{"inst": "MARIMBA"}'
    assert node_tree.ensure_tree(comp) == tree
    track = instruments.track_node(tree, name)
    assert track.inputs.get("Strumenti") is not None
    assert {n.instrument for n, _l in instruments.wired(track)} == {"SINE"}
    marimba = next(n for n in tree.nodes if getattr(n, "web_id", "") == "i9")
    assert marimba.bl_idname == "DoodleInstNode" and marimba.instrument == "S_MARIMBA"  # the recorded one


def test_a_copied_composition_has_its_own_desk(comp):
    """Two compositions on one Scrivania took each other's Strumenti away: strokes went silent
    or changed instrument."""
    node_tree, board, engine, table, inst = (sub("node_tree"), sub("board"), sub("engine"),
                                             sub("table"), sub("instruments"))
    layer = board.user_layers(comp.data)[0].name
    slots = {m.gp2m_instrument: i for i, m in enumerate(comp.data.materials)}
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60), material_index=slots["SINE"])
    tree = node_tree.ensure_tree(comp)
    pilot = tree.nodes.new(node_tree.PILOT)
    tree.links.new(inst.track_node(tree, layer).outputs[0], pilot.inputs[0])
    engine.regenerate(comp, force=True)
    for make in ("operator", "shift_d"):
        if make == "operator":
            copy = table.duplicate(bpy.context.scene, comp)
        else:
            copy = comp.copy()
            copy.data = comp.data.copy()
            bpy.context.scene.collection.objects.link(copy)
            assert not inst.sync(copy)  # the desk is not its own yet: left alone
            board.make_independent([comp, copy])
        own = node_tree.tree_of(copy.data)
        assert own != tree and own.composition == copy and tree.composition == comp
        assert [n.web_id for n in own.nodes] == [n.web_id for n in tree.nodes]
        assert inst.track_node(own, layer) is not None
        assert own.nodes[pilot.name].target != pilot.target
        add_stroke(copy, 0, line(copy, 2.0, 3.0, 67), material_index=slots["SQUARE"])
        for _ in range(2):
            for obj, heard in ((copy, {"SINE", "SQUARE"}), (comp, {"SINE"})):
                result = engine.regenerate(obj, force=True)
                assert {n.instrument for n in result.notes} == heard
                assert set(inst.used(obj, layer)) == heard
        engine._state.pop(copy.name, None)
        bpy.data.objects.remove(copy)


def _song(comp, tmp_path):
    path = tmp_path / "canzone.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(22050)
        handle.writeframes((np.sin(np.arange(22050) * 0.1) * 9000).astype("<i2").tobytes())
    node_tree = sub("node_tree")
    tree = node_tree.ensure_tree(comp)
    return sub("music_file").add_node(tree, bpy.data.sounds.load(str(path)))


def test_an_imported_song_goes_with_its_composition(addon, tmp_path):
    """It went on playing when the composition was muted, not the Solo one, or deleted."""
    engine, table = sub("engine"), sub("table")
    scene = bpy.context.scene
    assert bpy.ops.gp2m.add_composition() == {"FINISHED"}
    comp = bpy.context.view_layer.objects.active
    ident = _song(comp, tmp_path).web_id

    def muted():
        return [s.mute for s in scene.sequence_editor.strips if s.get("gp2m_music_file") == ident]

    engine.regenerate(comp, force=True)
    assert muted() == [False]
    comp.gp2m.mute = True
    engine.arrange_safe(scene)
    assert muted() == [True]
    comp.gp2m.mute = False
    engine.arrange_safe(scene)
    assert muted() == [False]
    other = table.duplicate(scene, comp)
    scene.gp2m_play.mode = "SOLO"
    try:
        table.select_only(bpy.context, other)
        engine.arrange_safe(scene)
        assert muted() == [True]
        table.select_only(bpy.context, comp)
        engine.arrange_safe(scene)
        assert muted() == [False]
        table.select_only(bpy.context, comp)
        assert bpy.ops.gp2m.composition_remove() == {"FINISHED"}
        assert muted() == []
    finally:
        scene.gp2m_play.mode = "TOGETHER"
        table.select_only(bpy.context, other)
        bpy.ops.gp2m.composition_remove()


def test_a_composition_with_a_desk_deleted_with_x_leaves_nothing(addon):
    """The Scrivania and its composition held each other: the board stayed in the scene."""
    assert bpy.ops.gp2m.add_composition() == {"FINISHED"}
    obj = bpy.context.view_layer.objects.active
    sub("node_tree").ensure_tree(obj)
    name, grid = obj.name, sub("board").grid_object(obj).name
    sub("table").select_only(bpy.context, obj)
    handlers = sub("handlers")
    bpy.context.view_layer.update()
    handlers._object_signature[0] = handlers._signature()
    handlers._cleanup_needed[0] = False
    assert bpy.ops.object.delete() == {"FINISHED"}
    bpy.context.view_layer.update()
    assert handlers._cleanup_needed[0]  # seen, also with the object still in the file
    sub("engine").cleanup_orphans()
    assert name not in bpy.data.objects and grid not in bpy.data.objects


def test_doodle_keeps_a_hidden_instrument_silent_and_free_timing(comp):
    web_io = sub("web_io")
    slots = {m.gp2m_instrument: i for i, m in enumerate(comp.data.materials)}
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60), material_index=slots["SQUARE"])
    add_stroke(comp, 0, line(comp, 2.0, 3.0, 64), material_index=slots["BASS"])
    comp.data.materials[slots["BASS"]].grease_pencil.hide = True
    project = web_io.collect_project(comp, bpy.context.scene)
    layer = next(item for item in project.layers if item.strokes)
    assert layer.gains["BASS"] == 0.0 and layer.gains["SQUARE"] == 1.0
    assert project.grid == comp.gp2m.time_grid != "OFF"
    comp.gp2m.quantize_strength = 0.0
    free = web_io.collect_project(comp, bpy.context.scene)  # the grid stays, with no strength
    assert free.grid == comp.gp2m.time_grid and free.quantize == 0.0


def _doodle_trip(comp, path):
    """``(sound of the composition, sound of its .doodle opened again, the new one)``."""
    engine, scene = sub("engine"), bpy.context.scene

    def heard(obj):
        result = engine.regenerate(obj, force=True)
        return engine._clip_mix(obj, result, scene)
    bpy.context.view_layer.objects.active = comp
    before = heard(comp)
    assert bpy.ops.gp2m.export_doodle(filepath=str(path)) == {"FINISHED"}
    assert bpy.ops.gp2m.import_web(filepath=str(path)) == {"FINISHED"}
    back = bpy.context.view_layer.objects.active
    assert back is not comp
    return before, heard(back), back


def _same_sound(a, b, decibels=-80.0):
    assert a.shape == b.shape and float(np.max(np.abs(a))) > 0.01
    rms = np.sqrt(np.mean(np.square(a, dtype=np.float64)))
    assert 20 * np.log10(np.sqrt(np.mean((a.astype(np.float64) - b) ** 2)) / rms + 1e-12) < decibels


@pytest.mark.parametrize("ident", ["SINE", "TRIANGLE", "STRINGS", "MARIMBA", "DRUM", "AMB_RAIN",
                                   "AMB_RISER", "SQUARE"])
def test_doodle_gives_every_synth_back(comp, tmp_path, ident):
    slots = {m.gp2m_instrument: i for i, m in enumerate(comp.data.materials)}
    if ident not in slots:
        material = sub("board").instrument_material(sub("synth").INSTRUMENT_BY_ID[ident])
        material.gp2m_layer = "Livello 1"
        slots[ident] = sub("operators").append_instrument(comp, material)
    for start, midi in ((0.1, 60), (1.1, 57), (2.1, 67)):
        add_stroke(comp, 0, line(comp, start, start + 0.7, midi), material_index=slots[ident])
    before, after, _back = _doodle_trip(comp, tmp_path / "a.doodle")
    _same_sound(before, after)


def test_doodle_keeps_swing_ambience_clips_and_effects(comp, tmp_path):
    s = comp.gp2m
    slots = {m.gp2m_instrument: i for i, m in enumerate(comp.data.materials)}
    for k in range(6):
        add_stroke(comp, k % 2, line(comp, 0.05 + 0.33 * k, 0.3 + 0.33 * k, 60 + k),
                   material_index=slots["SINE"])
    s.swing, s.quantize_strength, s.ambience, s.bpm, s.length = 0.4, 0.7, 0.5, 97.35, 5.3
    s.scale, s.root = "PENTA_MINOR", "D"
    item = sub("props").find_layer_settings(comp.data, "Livello 1")
    item.clip_volume, item.clip_pan, item.mode, item.glide = 1.6, -0.4, "LEGATO", 0.3
    fx = comp.data.materials[slots["SINE"]].gp2m_fx
    fx.use_echo, fx.echo_mix = True, 0.5
    before, after, back = _doodle_trip(comp, tmp_path / "a.doodle")
    _same_sound(before, after)
    assert (back.gp2m.scale, back.gp2m.root) == ("PENTA_MINOR", "D")
    assert back.gp2m.swing == pytest.approx(0.4) and back.gp2m.length == pytest.approx(5.3)


@pytest.mark.parametrize("what", ["clip_volume", "clip_pan", "opacity"])
def test_doodle_keeps_a_volume_or_pan_with_keyframes(comp, tmp_path, what):
    slot = next(i for i, m in enumerate(comp.data.materials) if m.gp2m_instrument == "SAW")
    add_stroke(comp, 0, line(comp, 0.1, 3.5, 60), material_index=slot)
    owner = comp.data.layers["Livello 1"] if what == "opacity" else \
        sub("props").find_layer_settings(comp.data, "Livello 1")
    for frame, value in ((1, 0.2), (40, 1.0), (80, 0.5)):
        setattr(owner, what, value)
        owner.keyframe_insert(what, frame=frame)
    before, after, _back = _doodle_trip(comp, tmp_path / "a.doodle")
    _same_sound(before, after, -70.0)


@pytest.mark.parametrize("modifiers", [False, True])
def test_doodle_notes_off_the_grid_stay_where_they_were_played(comp, tmp_path, modifiers):
    """Aggancio "Libero" of the web app (stroke.free) and the keys played (stroke.exact)."""
    import json
    engine, wp = sub("engine"), sub("web_project")
    comp.gp2m.scale, comp.gp2m.time_grid = "MAJOR", "1_16"
    x = np.linspace(0.17, 0.70, 12)
    rows = [comp.gp2m.row_height * (midi + 0.5 - comp.gp2m.low_note) for midi in (61, 64)]
    strokes = [wp.Stroke(x=x + k, z=np.full(12, z), radius=np.full(12, 0.02), free=on, exact=on)
               for k, on, z in ((0, False, rows[1]), (1, True, rows[0]), (2, False, rows[1]))]
    layer = comp.data.layers["Livello 1"]
    drawing = sub("reader").drawing_at(layer, 1) or layer.frames.new(1).drawing
    slot = next(i for i, m in enumerate(comp.data.materials) if m.gp2m_instrument == "SINE")
    sub("web_io")._add_strokes(drawing, strokes, [slot] * 3, sub("board").local_offset(comp.gp2m))
    if modifiers:  # the evaluated strokes keep them too
        comp.gp2m.use_modifiers = True
        comp.modifiers.new("Noise", "GREASE_PENCIL_NOISE").factor = 0.0
    before, after, back = _doodle_trip(comp, tmp_path / "a.doodle")
    _same_sound(before, after)
    notes = sorted(engine.regenerate(back, force=True).notes, key=lambda n: n.start)
    assert [n.pitch for n in notes] == [64, 61, 64]
    assert notes[1].start == pytest.approx(1.17, abs=2e-3)
    assert notes[1].end == pytest.approx(1.70, abs=2e-3)
    assert notes[0].start == pytest.approx(0.125, abs=2e-3)  # drawn on the grid
    state = json.loads(sub("doodle_file").read(str(tmp_path / "a.doodle"))[0])["state"]
    assert [st.get("free") for st in state["strokes"]] == [None, True, None]
    # turned off, the fingerprint changes: the layer is played again
    read = sub("reader")
    drawing = read.drawing_at(comp.data.layers["Livello 1"], 1)
    was = read.drawing_fingerprint(drawing)
    drawing.attributes[read.FREE].data[1].value = 0
    assert read.drawing_fingerprint(drawing) != was


def test_two_compositions_with_modifiers_do_not_drop_each_other(comp):
    """Reading the evaluated strokes of one, Blender reports the other as changed too."""
    engine, handlers, table = sub("engine"), sub("handlers"), sub("table")
    comp.gp2m.auto_update = False
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    comp.gp2m.use_modifiers = True
    other = table.duplicate(bpy.context.scene, comp)
    try:
        comp.gp2m.auto_update = other.gp2m.auto_update = True
        handlers._dirty.clear()
        handlers._full.clear()
        for obj in (comp, other):
            comp.data.update_tag()
            other.data.update_tag()
            engine.regenerate_background(obj)
        assert not handlers._dirty
        assert all(job.current() for job in engine._pending)
        assert engine.wait_background()
        assert [engine.state(o)["stats"]["notes"] for o in (comp, other)] == [1, 1]
    finally:
        engine._state.pop(other.name, None)
        bpy.data.objects.remove(other)


def test_a_group_inside_a_group_can_go_with_it(comp):
    """The clip of the outer group took the inner one away, which was removed again."""
    engine, board = sub("engine"), sub("board")
    gp, scene = comp.data, bpy.context.scene
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    outer = gp.layer_groups.new("Fuori")
    inner = gp.layer_groups.new("Dentro", parent_group=outer)
    layer = board.user_layers(gp)[0]
    gp.layers.move_to_layer_group(layer, inner)
    engine.regenerate(comp, force=True)
    assert set(engine.layer_group_metas(engine.meta_strip(scene, comp))) == {"Fuori", "Dentro"}
    gp.layers.move_to_layer_group(layer, None)
    engine.arrange(scene)
    assert engine.layer_group_metas(engine.meta_strip(scene, comp)) == {}


def test_a_song_of_an_opened_doodle_has_its_own_clip(comp, tmp_path):
    """The desk opened beside the one it comes from fought with it over one clip."""
    node_tree, handlers = sub("node_tree"), sub("handlers")
    first = _song(comp, tmp_path).web_id
    path = str(tmp_path / "canzone.doodle")
    before = {o.name for o in handlers.compositions()}
    assert bpy.ops.gp2m.export_doodle(filepath=path) == {"FINISHED"}
    assert bpy.ops.gp2m.import_web(filepath=path) == {"FINISHED"}
    other = next(o for o in handlers.compositions() if o.name not in before)
    songs = [n for n in node_tree.tree_of(other.data).nodes if n.bl_idname == node_tree.FILE]
    assert len(songs) == 1 and songs[0].web_id != first and songs[0].sound is not None
    bpy.data.objects.remove(other)


def test_every_pilot_has_its_own_group(comp):
    """Two compositions with a Pilota shared one Geometry Nodes group: the last render won."""
    node_tree, engine, pilot, table = sub("node_tree"), sub("engine"), sub("pilot"), sub("table")
    add_stroke(comp, 0, line(comp, 0.0, 1.0, 60))
    tree = node_tree.ensure_tree(comp)
    node = tree.nodes.new(node_tree.PILOT)
    tree.links.new(next(n for n in tree.nodes if n.bl_idname == node_tree.TRACK).outputs[0],
                   node.inputs[0])
    engine.regenerate(comp, force=True)
    other = table.duplicate(bpy.context.scene, comp)
    second = node_tree.tree_of(other.data).nodes[node.name]
    engine.regenerate(comp, force=True)
    group, own = pilot.gn_group(node, node.target), pilot.gn_group(second, second.target)
    assert group != own and second.target != node.target
    assert pilot._heard_by(group) == node.target and pilot._heard_by(own) == second.target
    engine._state.pop(other.name, None)
    bpy.data.objects.remove(other)


def test_scrivania_gli_strumenti_non_si_coprono(comp):
    """The Strumenti the add-on wires by itself, two for each of two tracks close to each other,
    stand one below the other in their column."""
    node_tree, instruments = sub("node_tree"), sub("instruments")
    tree = node_tree.ensure_tree(comp)
    first = next(n for n in tree.nodes if n.bl_idname == node_tree.TRACK)
    second = tree.nodes.new(node_tree.TRACK)
    second.location = (first.location.x, first.location.y - 190.0)
    for ident in ("BELL", "PLUCK", "MARIMBA"):
        instruments.new_strumento(tree, first, ident)
    for ident in ("BELL", "PLUCK"):
        instruments.new_strumento(tree, second, ident)
    ys = sorted(n.location.y for n in tree.nodes if n.bl_idname == node_tree.INST)
    assert len(ys) >= 5
    assert all(b - a >= 100.0 for a, b in zip(ys, ys[1:]))


def _doodle_keys(comp):
    return [[(f.frame_number, len(f.drawing.strokes)) for f in layer.frames]
            for layer in sub("board").user_layers(comp.data)]


def _draw_at(comp, index, frame, lines):
    layer = sub("board").user_layers(comp.data)[index]
    found = next((f for f in layer.frames if f.frame_number == frame), None) \
        or layer.frames.new(frame)
    slot = next(i for i, m in enumerate(comp.data.materials) if m.gp2m_instrument == "SINE")
    sub("board").add_strokes_bulk(found.drawing, [
        (points[:, 0], points[:, 1], points[:, 2], slot) for points in lines])
    found.drawing.tag_positions_changed()


def _bar(comp, start, end, midi):
    s = comp.gp2m
    x = np.linspace(start, end, 10)
    return np.stack([x, np.full(10, (midi + 0.5 - s.low_note) * s.row_height),
                     np.full(10, 0.05)], axis=1)


@pytest.mark.parametrize("sections, follow", [(False, False), (True, False), (True, True)])
def test_doodle_carries_every_drawing(comp, tmp_path, sections, follow):
    scene, s = bpy.context.scene, comp.gp2m
    end = scene.frame_end
    s.use_sections, s.follow_scene, s.length = sections, follow, 1.7
    if follow:
        scene.frame_end = 130
    try:
        _draw_at(comp, 0, 1, [_bar(comp, 0.1, 0.6, 60), _bar(comp, 1.0, 1.6, 64)])
        _draw_at(comp, 0, 60, [_bar(comp, 0.0, 1.2, 55)])
        _draw_at(comp, 1, 1, [_bar(comp, 0.2, 1.5, 48)])
        _draw_at(comp, 1, 90, [])
        keys = _doodle_keys(comp)
        before, after, again = _doodle_trip(comp, tmp_path / "s.doodle")
        assert _doodle_keys(again) == keys
        assert again.gp2m.use_sections == sections and again.gp2m.length == pytest.approx(1.7)
        assert again.gp2m.follow_scene == follow
        assert len(before) == len(after) and np.allclose(before, after, atol=1e-4)
    finally:
        scene.frame_end = end


def test_doodle_carries_keyframed_effects(comp, tmp_path):
    curves, props = sub("curves"), sub("props")
    comp.gp2m.follow_scene = False
    _draw_at(comp, 0, 1, [_bar(comp, 0.1, 1.6, 60), _bar(comp, 2.0, 3.6, 64)])
    layer = sub("board").user_layers(comp.data)[0].name
    item = props.find_layer_settings(comp.data, layer)
    item.use_echo = item.use_filter = item.use_reverb = True
    material = next(m for m in comp.data.materials if m.gp2m_instrument == "SINE")
    material.gp2m_fx.use_lofi = True

    def move(owner, name, points, data=comp.data):
        curve = curves.ensure(data, owner.path_from_id(name), 1)
        keys = curve.keyframe_points
        keys.clear()
        keys.add(len(points))
        keys.foreach_set("co", np.array(points, np.float32).ravel())
        keys.foreach_set("interpolation", [curves.LINEAR] * len(points))
        curve.update()
    move(item, "delay_mix", [(1, 0.0), (60, 0.8)])
    move(item, "filter_cutoff", [(1, 0.3), (80, 0.9)])
    move(item, "use_reverb", [(1, 0.0), (30, 1.0)])
    move(material.gp2m_fx, "lofi", [(1, 0.1), (70, 0.9)], material)
    before, after, again = _doodle_trip(comp, tmp_path / "k.doodle")
    assert len(before) == len(after) and np.allclose(before, after, atol=2e-3)
    found = sub("animix").fcurves(again.data)
    assert sorted(p.rsplit(".", 1)[1] for p in found) == ["delay_mix", "filter_cutoff",
                                                          "use_reverb"]


def test_a_new_layer_keeps_an_effect_whose_amount_starts_at_zero(comp):
    """Its settings were taken for those of an old file: an effect keyed from 0 went off."""
    props, board = sub("props"), sub("board")
    comp.data.layers.new("Nuovo")
    props.ensure_layer_settings(comp.data)
    item = props.find_layer_settings(comp.data, "Nuovo")
    item.use_echo, item.delay_mix = True, 0.0
    props.ensure_layer_settings(comp.data)
    assert item.use_echo and board.user_layers(comp.data)


# --- The same nodes as the app: Generatore, Traccia audio, Teletrasporto, Modificatore ---------

def _same_nodes_json(seconds=1.0):
    """Two tracks of the app with one note each, a Generatore, an audio track, a Teletrasporto
    with a slot for each track and a Modificatore on the first."""
    import base64
    import json

    def note(ident, layer, z, x):
        return {"id": ident, "layer": layer, "inst": "SINE", "brush": "round", "size": 0.5,
                "opacity": 1, "pts": [[x, z, 0.5, 0], [x + 0.9, z, 0.5, 100]]}
    t = np.arange(int(44100 * seconds)) / 44100
    sides = [(a * 20000 * np.sin(2 * np.pi * f * t)).astype("<i2") for a, f in
             ((1.0, 330), (0.25, 330))]
    extra = [{"id": "m", "kind": "mixer"}, {"id": "s", "kind": "speaker"},
             {"id": "t1", "kind": "tele", "ch": 2}, {"id": "t2", "kind": "tele", "ch": 2},
             {"id": "q", "kind": "mod", "m": {"id": "mq", "type": "array", "on": True, "count": 3,
                                              "beats": 1, "pitch": 0, "unit": "semi"}},
             {"id": "g", "kind": "gen", "name": "Basso", "set": {"type": "wave", "note": 40}},
             {"id": "f", "kind": "fx", "effect": "filter", "set": {"cutoff": 0.5}}]
    links = [{"id": "w1", "from": "a", "out": "o", "to": "q"},
             {"id": "w2", "from": "q", "out": "o", "to": "t1", "port": "t1"},
             {"id": "w3", "from": "b", "out": "o", "to": "t1", "port": "t2"},
             {"id": "w4", "from": "t2", "out": "t1", "to": "m"},
             {"id": "w5", "from": "t2", "out": "t2", "to": "m", "vol": 0.5},
             {"id": "w6", "from": "m", "out": "o", "to": "s"},
             {"id": "w7", "from": "g", "out": "o", "to": "f"},
             {"id": "w8", "from": "f", "out": "o", "to": "s"},
             {"id": "w9", "from": "AUD:x", "out": "o", "to": "m", "vol": 0.8}]
    state = {"name": "Uguale", "bpm": 120, "bars": 2, "low": 48, "octaves": 3, "grid": 0.25,
             "layers": [{"id": "a", "name": "A", "mode": "QUANTIZED", "visible": True, "volume": 0.8},
                        {"id": "b", "name": "B", "mode": "QUANTIZED", "visible": True, "volume": 0.8}],
             "strokes": [note("n1", "a", 60.5, 0), note("n2", "b", 67.5, 4)],
             "audio": [{"id": "AUD:x", "name": "La mia voce", "muted": False, "volume": 0.9,
                        "pan": 0.25, "color": "pink",
                        "clips": [{"id": "c1", "at": 2, "off": 0.25, "len": 0.5},
                                  {"id": "c2", "at": 5, "off": 0, "len": 0.25}]}],
             "desk": {"nodes": {"AUD:x": {"x": 10, "y": 20}}, "extra": extra, "links": links,
                      "seen": ["a", "b", "AUD:x"]}}
    return json.dumps({"app": "grease-pencil-to-music-web", "version": 3, "state": state,
                       "sounds": {}, "audio": {"AUD:x": [
                           base64.b64encode(x.tobytes()).decode() for x in sides]}})


@pytest.fixture
def same(addon, tmp_path):
    path = tmp_path / "uguale.json"
    path.write_text(_same_nodes_json(), encoding="utf-8")
    assert bpy.ops.gp2m.import_web(filepath=str(path)) == {"FINISHED"}
    obj = bpy.context.view_layer.objects.active
    yield obj
    sub("engine")._state.pop(obj.name, None)


def _by_id(tree):
    return {n.web_id: n for n in tree.nodes if getattr(n, "web_id", "")}


def _web_out(path):
    import json
    assert bpy.ops.gp2m.export_web(filepath=str(path)) == {"FINISHED"}
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_nodes_of_the_app_are_real_nodes(same):
    node_tree, props = sub("node_tree"), sub("props")
    tree = node_tree.tree_of(same.data)
    nodes = _by_id(tree)
    assert {i: nodes[i].bl_idname for i in ("g", "t1", "t2", "q", "AUD:x")} == {
        "g": "DoodleGenNode", "t1": "DoodleTeleNode", "t2": "DoodleTeleNode",
        "q": "DoodleModNode", "AUD:x": "DoodleAudioNode"}
    assert nodes["q"].kind == "array" and nodes["q"].mod.array_count == 3
    assert nodes["g"].kind == "wave" and nodes["g"].note == 40 and nodes["g"].label == "Basso"
    audio = nodes["AUD:x"]
    assert len(audio.clips()) == 2 and audio.pan == pytest.approx(0.25) and audio.ready()
    # The slots of the Teletrasporto stay apart: each track has the volume of its own wire.
    assert node_tree.route_gain(same.data, "A") == pytest.approx((1.0, 0.0))
    assert node_tree.route_gain(same.data, "B") == pytest.approx((0.5, 0.0))
    # The Modificatore is on the wire of A only, and not in the layer too.
    item = props.find_layer_settings(same.data, "A")
    assert not item.use_array
    assert len(node_tree.route_mods(same.data, "A")) == 1 and not node_tree.route_mods(same.data, "B")


def test_generator_audio_track_and_modifier_sound(same):
    engine, node_tree = sub("engine"), sub("node_tree")
    scene = bpy.context.scene
    result = engine.render_composition(same, scene, stems=True)[0]
    sounds = {x.name: x.audio for x in result.layers}
    assert set(sounds) == {"A", "B", "Basso", "La mia voce"}
    rate = result.sample_rate
    starts = sorted({round(n.start, 2) for n in result.notes if n.layer == "A"})
    assert starts == [0.0, 0.5, 1.0]  # three times, a beat apart
    voice = sounds["La mia voce"]
    level = np.sqrt((voice[int(1.1 * rate):int(1.4 * rate)] ** 2).mean(axis=0))
    assert level[0] > level[1] > 0.0  # its left channel is the louder one
    assert np.abs(voice[int(1.6 * rate):int(2.4 * rate)]).max() < 1e-4  # between the clips
    hum = sounds["Basso"]
    assert np.sqrt((hum[rate:2 * rate] ** 2).mean()) > 0.005
    # Its volume, and the node muted.
    tree = node_tree.tree_of(same.data)
    nodes = _by_id(tree)
    nodes["AUD:x"].volume = 0.45
    half = {x.name: x.audio for x in engine.render_composition(same, scene, stems=True)[0].layers}
    at = slice(int(1.1 * rate), int(1.4 * rate))
    assert np.abs(half["La mia voce"][at]).max() == pytest.approx(
        np.abs(voice[at]).max() / 2, rel=0.02)
    nodes["g"].mute = True
    nodes["q"].mute = True
    less = engine.render_composition(same, scene, stems=True)[0]
    assert "Basso" not in {x.name for x in less.layers}
    assert sorted({round(n.start, 2) for n in less.notes if n.layer == "A"}) == [0.0]


def test_the_nodes_of_the_app_go_back_as_they_came(same, tmp_path):
    import json
    source = json.loads(_same_nodes_json())
    out = _web_out(tmp_path / "out.json")
    state, desk = out["state"], out["state"]["desk"]
    assert state["audio"] == source["state"]["audio"]
    for a, b in zip(out["audio"]["AUD:x"], source["audio"]["AUD:x"]):
        import base64
        a, b = (np.frombuffer(base64.b64decode(x), "<i2").astype(int) for x in (a, b))
        assert len(a) == len(b) and np.abs(a - b).max() <= 2
    extra = {x["id"]: x for x in desk["extra"]}
    assert "AUD:x" not in extra  # a track, not a node of the desk
    assert desk["nodes"]["AUD:x"] == {"x": 10, "y": 20}
    assert extra["t1"]["ch"] == extra["t2"]["ch"] == 2
    assert extra["q"]["m"]["count"] == 3 and extra["q"]["m"]["on"]
    assert not any(x.get("mods") for x in state["layers"])  # not twice
    assert extra["g"]["set"]["type"] == "wave" and extra["g"]["set"]["note"] == 40
    want = {(w["from"], w["out"], w["to"], w.get("port"), w.get("vol"))
            for w in source["state"]["desk"]["links"]}
    have = {(w["from"], w["out"], w["to"], w.get("port"), w.get("vol"))
            for w in desk["links"] if w["out"] != "i"}
    assert have == want


def test_file_audio_goes_to_the_app_and_comes_back(comp, tmp_path):
    import json
    import wave
    node_tree, music_file = sub("node_tree"), sub("music_file")
    add_stroke(comp, 0, line(comp, 0.5, 1.5, 60))
    song = tmp_path / "canzone.wav"
    with wave.open(str(song), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(44100)
        tone = np.sin(np.arange(44100) * 0.05) * 12000
        handle.writeframes(tone.astype("<i2").tobytes())
    tree = node_tree.ensure_tree(comp)
    node = music_file.add_node(tree, bpy.data.sounds.load(str(song)))
    node.start, node.volume = 0.5, 1.2
    ident = node.web_id
    out = _web_out(tmp_path / "file.json")
    track = out["state"]["audio"][0]
    assert track["volume"] == 1.2 and len(track["clips"]) == 1
    assert track["clips"][0]["at"] == pytest.approx(0.5 * comp.gp2m.bpm / 60, abs=1e-5)
    desk = out["state"]["desk"]
    speaker = next(x["id"] for x in desk["extra"] if x["kind"] == "speaker")
    assert [w["to"] for w in desk["links"] if w["from"] == track["id"]] == [speaker]
    assert track["id"] in desk["seen"] and not any(x["kind"] == "musicfile" for x in desk["extra"])
    # Back: the same File audio node; cut in the app, a Traccia audio with its clips.
    assert bpy.ops.gp2m.import_web(filepath=str(tmp_path / "file.json")) == {"FINISHED"}
    again = bpy.context.view_layer.objects.active
    back = next(n for n in node_tree.tree_of(again.data).nodes if n.bl_idname == node_tree.FILE)
    assert back.start == pytest.approx(0.5) and back.volume == pytest.approx(1.2)
    assert back.sound is not None and back.outputs[0].is_linked and ident
    track["clips"][0]["len"] = 0.25
    (tmp_path / "cut.json").write_text(json.dumps(out), encoding="utf-8")
    assert bpy.ops.gp2m.import_web(filepath=str(tmp_path / "cut.json")) == {"FINISHED"}
    cut = bpy.context.view_layer.objects.active
    found = [n for n in node_tree.tree_of(cut.data).nodes if n.bl_idname == node_tree.CLIPS]
    assert len(found) == 1 and found[0].clips()[0]["len"] == 0.25 and found[0].ready()


def test_every_node_of_the_app_is_in_the_add_menu(comp):
    node_tree = sub("node_tree")
    tree = node_tree.ensure_tree(comp)
    made = {}
    for idname, kinds in ((node_tree.GEN, [k for k, *_ in sub("desk_sounds").GEN_TYPES]),
                          (node_tree.MOD, list(node_tree.MOD_NAMES)),
                          (node_tree.VIS, list(node_tree.VIS_KINDS))):
        for kind in kinds:
            node = tree.nodes.new(idname)
            node.kind = kind
            made[node.web_id] = (idname, kind)
    a, b = tree.nodes.new(node_tree.TELE), tree.nodes.new(node_tree.TELE)
    track = next(n for n in tree.nodes if n.bl_idname == node_tree.TRACK)
    tree.links.new(track.outputs[0], a.inputs[0])
    node_tree.sync_teles(tree)
    assert len(a.inputs) == 2 and not a.inputs[1].is_linked  # always a free one
    assert len(b.outputs) == 1 and b.outputs[0].slot == a.inputs[0].slot
    desk = node_tree.to_desk(tree)
    extra = {x["id"]: x for x in desk["extra"]}
    for ident, (idname, kind) in made.items():
        x = extra[ident]
        assert kind == (x["m"]["type"] if idname == node_tree.MOD else x["set"]["type"]
                        if idname == node_tree.GEN else x["kind"])


def test_meter_spectrum_and_phase_are_drawn_in_the_scene(same):
    node_tree, engine = sub("node_tree"), sub("engine")
    tree = node_tree.tree_of(same.data)
    nodes = _by_id(tree)
    made = {}
    for kind in ("meter", "spectrum", "scope"):
        node = tree.nodes.new(node_tree.VIS)
        node.kind = kind
        tree.links.new(nodes["AUD:x"].outputs[0], node.inputs[0])
        made[kind] = node
    engine.regenerate(same, force=True)
    scene = bpy.context.scene
    scene.frame_set(engine.composition_start_frame(same, scene)
                    + int(1.2 * scene.render.fps / scene.render.fps_base))
    graph = bpy.context.evaluated_depsgraph_get()
    ticks = sub("vis_data").METER_TICKS

    def weights(node):
        mesh = node.target.evaluated_get(graph).data
        assert all(abs(v) <= s / 2 + 1e-3 for i, s in enumerate(node.target["gp2m_plate"])
                   for v in (p.co[i] for p in mesh.vertices))  # all on its plate
        return np.array([x.value for x in mesh.attributes["gp2m_peso"].data]), mesh
    for kind, name in (("meter", "Visualizzatore"), ("spectrum", "Spettro"), ("scope", "Fase")):
        assert made[kind].target.name.startswith(name)
        assert made[kind].target.modifiers[name].node_group.name == f"Doodle Music · {name}"
    peso, _mesh = weights(made["meter"])
    lit = (peso[4:4 + 8 * ticks:4] > 0.9).reshape(2, ticks).sum(axis=1)  # (after the plate)
    assert lit[0] > lit[1] > 0  # the left side is louder
    assert 0.1 < made["meter"].target["gp2m_picco"] < 1.0
    data = bpy.data.objects[made["spectrum"].target["gp2m_dati"].split(",")[1]].data
    values = np.array([x.value for x in data.attributes["valore"].data]).reshape(-1, 28)
    row = values[int(1.2 * scene.render.fps)]
    assert abs(int(np.argmax(row)) - int(28 * np.log(330 / 40) / np.log(400))) <= 1  # its 330 Hz
    _peso, mesh = weights(made["scope"])
    assert len(mesh.polygons) > 256
    # Their colours are those of the app, and one changed here goes back.
    made["scope"].hot = (0.0, 0.0, 1.0)
    extra = {x["kind"]: x for x in node_tree.to_desk(tree)["extra"]}
    assert extra["scope"]["set"]["col_hot"] == "#0000ff"
    assert not any(k.startswith("col_") for k in extra["spectrum"]["set"])


def test_the_computer_keyboard_plays_as_in_the_app(comp, monkeypatch):
    from types import SimpleNamespace
    keyboard, reader, board = sub("keyboard"), sub("reader"), sub("board")
    heard = []
    monkeypatch.setattr(keyboard, "note_on", lambda ident, pitch, *a, **k: heard.append((ident, pitch)))
    monkeypatch.setattr(keyboard, "device", lambda: None)
    scene, p = bpy.context.scene, bpy.context.preferences.addons[MODULE].preferences
    methods = keyboard.GP2M_OT_play_keyboard.__dict__
    Fake = type("Fake", (), {k: v for k, v in methods.items()
                             if k.startswith("_") and callable(v) and not k.startswith("__")
                             or k == "modal"})
    op = Fake()
    op.held, op.sustained, op.sustain, op.recording, op.midi = {}, {}, False, False, None
    op.comp_name, op.base, op.counting, op.metronome = comp.name, 60, None, keyboard.Metronome()
    op.area_pointer = 0
    context = SimpleNamespace(scene=scene, screen=SimpleNamespace(is_animation_playing=False,
                                                                 areas=[]), workspace=None)

    def key(kind, text="", value="PRESS"):
        return op.modal(context, SimpleNamespace(type=kind, unicode=text, value=value,
                                                 is_repeat=False))

    def tap(kind, text=""):
        heard.clear()
        out = key(kind, text)
        key(kind, "", "RELEASE")
        assert not op.held
        return [pitch for _ident, pitch in heard], out
    # An Italian keyboard on Windows, then an American one: the same notes.
    for kind, text, note in (("A", "a", 60), ("ACCENT_GRAVE", "ò", 76), ("QUOTE", "à", 77),
                             ("PLUS", "+", 78), ("SLASH", "ù", 79), ("SEMI_COLON", ";", 76),
                             ("QUOTE", "'", 77), ("RIGHT_BRACKET", "]", 78),
                             ("BACK_SLASH", "\\", 79)):
        assert tap(kind, text) == ([note], {"RUNNING_MODAL"}), (kind, text)
    assert tap("SEMI_COLON", "è") == ([], {"PASS_THROUGH"})
    for name in ("shift", "ctrl", "alt", "oskey"):  # Shift+A adds a node: a shortcut plays nothing
        heard.clear()
        assert op.modal(context, SimpleNamespace(type="A", unicode="A", value="PRESS", is_repeat=False,
                                                 **{name: True})) == {"PASS_THROUGH"}
        assert not heard and not op.held
    assert tap("NUMPAD_PLUS", "+") == ([], {"PASS_THROUGH"})
    tap("THREE", "3")
    assert op.base == 48 and tap("A", "a")[0] == [48]
    tap("M", "m")
    assert p.metronome
    tap("M", "m")
    assert not p.metronome
    # Recorded notes stay where they were played (Aggancio Libero), unless told otherwise.
    for free in (True, False):
        p.record_free = free
        assert keyboard.record_stroke(comp, scene, 64, 1.03, 1.4, 0) == 1
    p.record_free = True
    layer = board.user_layers(comp.data)[-1] if comp.data.layers.active is None \
        or board.is_board_layer(comp.data.layers.active) else comp.data.layers.active
    marks = reader.drawing_at(layer, scene.frame_start).attributes[reader.FREE].data
    assert [x.value for x in marks] == [1, 0]
    # R: a bar of count-in, then the recording starts.
    op._record(context, comp, 10.0)
    assert op.counting == [10.0, 4] and not op.recording
    op._tick(context, comp, 10.0 + 60.0 / comp.gp2m.bpm * 1.5)
    assert op.counting[1] == 3 and not op.recording
    op._record(context, comp, 12.0)
    assert op.counting is None and not op.recording
    bar = keyboard.clicks(120.0)
    assert len(bar) == 88200 and np.abs(bar[:2000]).max() > np.abs(bar[22050:24050]).max() > 0.1


def test_the_numeric_keypad_plays_the_lanes(addon, monkeypatch):
    from types import SimpleNamespace
    keyboard, beat = sub("keyboard"), sub("beat")
    assert bpy.ops.gp2m.add_composition(kind="BEAT") == {"FINISHED"}
    comp = bpy.context.view_layer.objects.active
    key = lambda kind, text="": SimpleNamespace(type=kind, unicode=text)
    assert beat.is_beat(comp.gp2m)
    assert keyboard.LANE_PAD[0] == "NUMPAD_1" and keyboard.LANE_PAD[9] == "NUMPAD_0"
    assert keyboard.key_of(key("NUMPAD_1", "1")) is None
    pressed = []
    op = type("Fake", (), {"modal": keyboard.GP2M_OT_play_keyboard.__dict__["modal"],
                           "_press": lambda self, _c, _o, k, pitch: pressed.append((k, pitch))})()
    op.comp_name, op.held, op.sustained = comp.name, {}, {}
    for kind, text in (("NUMPAD_1", "1"), ("A", "a"), ("NUMPAD_2", ""), ("S", "s")):
        op.modal(bpy.context, SimpleNamespace(type=kind, unicode=text, value="PRESS",
                                              is_repeat=False))
    lanes = [pitch for _key, pitch in pressed]
    assert lanes[0] == lanes[1] == -beat.lane_count(comp.gp2m) and lanes[2] == lanes[3] == lanes[0] + 1


def test_nodes_kept_by_an_older_version_become_real(comp):
    import json
    node_tree = sub("node_tree")
    tree = node_tree.ensure_tree(comp)
    made = {}
    for kind, data in (("gen", {"set": {"type": "wind"}}), ("tele", {"ch": 4}), ("lfo2", {}),
                       ("mod", {"m": {"type": "fade", "on": True, "dir": "out"}})):
        node = tree.nodes.new(node_tree.WEB)
        node.kind, node.data_json = kind, json.dumps(data)
        made[kind] = node.web_id
    nodes = _by_id(node_tree.ensure_tree(comp))
    assert nodes[made["gen"]].bl_idname == node_tree.GEN and nodes[made["gen"]].kind == "wind"
    assert nodes[made["tele"]].channel == 4
    assert nodes[made["lfo2"]].bl_idname == node_tree.WEB  # from a newer app: kept as it is
    mod = nodes[made["mod"]]  # off: that version wrote it in the layers
    assert mod.bl_idname == node_tree.MOD and mod.mute and mod.mod.fade_direction == "OUT"


# --- Doodle dal vivo (live.py) -----------------------------------------------------------------

class _Door:
    """The server's place: what the page says and what it hears."""

    def __init__(self):
        self.inbox, self.out = [(1, True)], []

    def received(self):
        got, self.inbox = self.inbox, []
        return got

    def send(self, _client, text):
        import json
        self.out.append(text if isinstance(text, dict) else json.loads(text))

    def stop(self):
        pass


def _live_state():
    def note(ident, layer, beat, pitch):
        return {"id": ident, "layer": layer, "inst": "EPIANO", "w": 1, "vel": 0.6,
                "pts": [[beat, pitch + 0.5, 0.5, 0], [beat + 1, pitch + 0.5, 0.5, 0]]}
    return {"name": "Dal vivo", "bpm": 120, "bars": 2, "beats": [], "samples": [],
            "layers": [{"id": "a", "name": "Uno", "volume": 0.5, "pan": 0, "color": "#ff5577"},
                       {"id": "b", "name": "Due", "volume": 0.5, "pan": 0, "color": "#55aaff"}],
            "strokes": [note("s1", "a", 0, 60), note("s2", "a", 2, 64), note("s3", "b", 1, 67)]}


@pytest.fixture
def doodle(addon):
    import copy
    live = sub("live")
    live.stop()
    live._now.links.clear()
    door = live._now.server = _Door()

    def tell(state, rev, **more):
        door.inbox.append((1, {"t": "state", "id": "p1", "rev": rev,
                               "state": copy.deepcopy(state), **more}))
        live.step()
        return [m for m in door.out if m["t"] == "ok"][-1:]

    state = _live_state()
    assert tell(state, 1, link=True)
    comp = next(c for c in sub("handlers").compositions() if c.get(live.LIVE_ID) == "p1")
    door.comp, door.tell, door.state = comp, tell, state
    yield door
    live._now.server = None
    live._now.clients.clear()
    live._now.links.clear()
    left = bpy.data.objects.get(door.comp.name)
    if left is not None:
        bpy.data.objects.remove(left)


def _live_look(door):
    """What Blender tells after the user changed something."""
    live = sub("live")
    door.out.clear()
    live.touch(door.comp)
    live._now.links["p1"].touched = 1e-9  # the pause after the last edit is over
    live.step()
    return [m for m in door.out if m["t"] == "state"]


def _live_layer(comp, name):
    return next(v for v in sub("board").user_layers(comp.data) if v.name == name)


def test_live_changes_of_the_app_are_made_in_place(doodle):
    comp, state = doodle.comp, doodle.state
    layer = _live_layer(comp, "Uno")
    strokes = layer.frames[0].drawing.strokes
    assert len(strokes) == 2 and abs(layer.opacity - 0.5) < 1e-6
    other = [tuple(p.position) for p in strokes[1].points]
    state["layers"][0]["volume"] = 0.8
    state["strokes"][0]["pts"][0][1] = state["strokes"][0]["pts"][1][1] = 62.5
    low = strokes[0].points[0].position[2]
    assert doodle.tell(state, 2)[0]["rev"] == 2
    layer = _live_layer(comp, "Uno")
    strokes = layer.frames[0].drawing.strokes
    assert abs(layer.opacity - 0.8) < 1e-6
    assert len(strokes) == 2 and strokes[0].points[0].position[2] > low
    assert [tuple(p.position) for p in strokes[1].points] == other
    assert _live_look(doodle) == []  # what came is not sent back


def test_live_changes_of_blender_go_to_the_app(doodle):
    comp = doodle.comp
    _live_layer(comp, "Due").opacity = 0.25
    _live_layer(comp, "Uno").frames[0].drawing.remove_strokes(indices=[0])
    said, = _live_look(doodle)
    assert said["base"] == 1
    assert [s["id"] for s in said["state"]["strokes"]] == ["s2", "s3"]
    assert abs(said["state"]["layers"][1]["volume"] - 0.25) < 1e-6
    assert said["state"]["layers"][0] == {**said["state"]["layers"][0], **doodle.state["layers"][0]}
    doodle.tell(said["state"], 2, echo=said["rev"])
    assert _live_look(doodle) == []


def test_live_both_at_once(doodle):
    comp, state = doodle.comp, doodle.state
    _live_layer(comp, "Due").opacity = 0.25
    state["layers"][0]["volume"] = 0.8
    doodle.tell(state, 2)
    said = [m for m in doodle.out if m["t"] == "state"][-1]["state"]
    assert [round(v["volume"], 3) for v in said["layers"]] == [0.8, 0.25]
    assert abs(_live_layer(comp, "Due").opacity - 0.25) < 1e-6
    assert abs(_live_layer(comp, "Uno").opacity - 0.8) < 1e-6


def test_live_waits_for_edit_mode(doodle):
    comp, state = doodle.comp, doodle.state
    bpy.context.view_layer.objects.active = comp
    bpy.ops.object.mode_set(mode="EDIT")
    state["layers"][0]["volume"] = 0.8
    doodle.tell(state, 2)
    assert doodle.out[-1] == {"t": "wait", "id": "p1", "edit": True}
    assert abs(_live_layer(comp, "Uno").opacity - 0.5) < 1e-6
    bpy.ops.object.mode_set(mode="OBJECT")
    sub("live").step()
    assert abs(_live_layer(comp, "Uno").opacity - 0.8) < 1e-6


def test_live_meets_again_after_reopening(doodle, tmp_path):
    live = sub("live")
    path = str(tmp_path / "vivo.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    _live_layer(doodle.comp, "Due").opacity = 0.25  # Doodle is closed
    live._now.clients.clear()
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    assert not live._now.links
    doodle.comp = comp = next(c for c in sub("handlers").compositions() if c.get(live.LIVE_ID) == "p1")
    doodle.state["bpm"] = 90
    doodle.inbox.append((1, True))
    doodle.tell(doodle.state, 7)
    assert comp.gp2m.bpm == 90 and abs(_live_layer(comp, "Due").opacity - 0.25) < 1e-6
    said = [m for m in doodle.out if m["t"] == "state"] or _live_look(doodle)
    assert said[-1]["state"]["bpm"] == 90 and abs(said[-1]["state"]["layers"][1]["volume"] - 0.25) < 1e-6


def test_live_is_off_until_asked(addon):
    live = sub("live")
    preferences = bpy.context.preferences.addons[MODULE].preferences
    assert not preferences.live_link and not live.running()
    assert bpy.ops.gp2m.live_link() == {"FINISHED"}
    assert preferences.live_link and live.running()
    assert bpy.ops.gp2m.live_link() == {"FINISHED"}
    assert not preferences.live_link and not live.running()


def _tied_json():
    """:func:`_same_nodes_json` with a cable tie on a wire of every kind."""
    import json
    data = json.loads(_same_nodes_json())
    state = data["state"]
    desk = state["desk"]
    state["layers"][0]["levels"] = [{"id": "lv1", "inst": "SINE"}]
    desk["extra"] += [{"id": "lf", "kind": "lfo", "set": {}},
                      {"id": "st", "kind": "inst", "inst": "SINE"},
                      {"id": "ch", "kind": "chord", "set": {"chord": "maj"}},
                      {"id": "gr", "kind": "ramp"}, {"id": "sp", "kind": "spectrum"},
                      {"id": "ex", "kind": "export", "what": "video"},
                      {"id": "fr", "kind": "frame", "w": 400, "h": 200}]
    desk["links"] += [
        {"id": "v1", "from": "lf", "out": "o", "to": "f", "param": "f:f:cutoff"},
        {"id": "i1", "from": "st", "out": "i", "to": "a", "port": "lv1"},
        {"id": "n1", "from": "b", "out": "n", "to": "ch"},
        {"id": "c1", "from": "gr", "out": "c", "to": "sp", "port": "c"},
        {"id": "p1", "from": "sp", "out": "v", "to": "ex"},
        {"id": "e1", "from": "s", "out": "o", "to": "ex"}]
    via = {"w1": ["k1"], "w2": ["k2"], "w3": ["k2"], "w4": ["k3"], "w5": ["k3", "k4"],
           "w6": ["k5"], "w7": ["k6"], "w8": ["k6"], "w9": ["k4"], "v1": ["k7"], "i1": ["k8"],
           "n1": ["k9"], "c1": ["k10"], "p1": ["k11"], "e1": ["k11"]}
    for link in desk["links"]:
        if link["id"] in via:
            link["via"] = via[link["id"]]
    desk["ties"] = [f"k{i}" for i in range(1, 13)]
    desk["loose"] = [{"id": "z1", "from": "AUD:x", "out": "o", "via": ["k12"]}]
    for i, x in enumerate([{"id": "a"}, {"id": "b"}, *desk["extra"]]):
        desk["nodes"][x["id"]] = {"x": 300 * i, "y": 40 * i}
    for i, tie in enumerate(desk["ties"]):
        desk["nodes"][tie] = {"x": 111 * i, "y": 7 * i}
    desk["nodes"]["k9"]["at"] = ["fr", "r"]
    return json.dumps(data), via


def test_cable_ties_survive_a_trip_through_blender(addon, tmp_path):
    import json
    node_tree = sub("node_tree")
    text, via = _tied_json()
    path = tmp_path / "fascette.json"
    path.write_text(text, encoding="utf-8")
    was = json.loads(text)["state"]["desk"]

    def ends(desk):
        return sorted((w["from"], w.get("out") or "o", w["to"], w["via"])
                      for w in desk["links"] if w.get("via"))
    for _trip in range(2):
        assert bpy.ops.gp2m.import_web(filepath=str(path)) == {"FINISHED"}
        obj = bpy.context.view_layer.objects.active
        desk = _web_out(path)["state"]["desk"]
        assert ends(desk) == ends(was) and len(ends(desk)) == len(via)
        assert sorted(desk["ties"]) == sorted(was["ties"]) and desk["loose"] == was["loose"]
        assert {t: desk["nodes"][t] for t in was["ties"]} == {
            t: was["nodes"][t] for t in was["ties"]}
        assert "held" not in desk

    # The nodes move in Blender: a tie comes along, half way with one end, whole with both.
    tree = node_tree.tree_of(obj.data)
    nodes = _by_id(tree)
    nodes["lf"].location.x += 100  # k7, from the LFO to the filter
    nodes["st"].location.y -= 60  # k8, both ends
    nodes["a"].location.y -= 60
    frame = next(n for n in tree.nodes if n.get("gp2m_web") == "fr")
    frame.location.x += 30  # k9, on its right edge
    frame.width += 20
    desk = node_tree.to_desk(tree)

    def shift(tie):
        now, old = desk["nodes"][tie], was["nodes"][tie]
        return now["x"] - old["x"], now["y"] - old["y"]
    assert shift("k7") == (50, 0) and shift("k8") == (0, 60) and shift("k9") == (50, 0)
    assert shift("k5") == (0, 0)
    assert desk == node_tree.to_desk(tree)  # read again: not moved twice

    # A wire cut in Blender leaves its ties, and one that is left empty goes.
    for link in list(nodes["f"].inputs[0].links) + list(nodes["f"].outputs[0].links):
        tree.links.remove(link)
    other = next(link for link in tree.links if link.to_node == nodes["m"]
                 and link.from_node == nodes["AUD:x"])
    tree.links.remove(other)
    desk = node_tree.to_desk(tree)
    assert "k6" not in desk["ties"] and "k6" not in desk["nodes"]
    assert "k4" in desk["ties"] and ["k3", "k4"] in [w.get("via") for w in desk["links"]]
    # A new wire in their place has no tie of theirs.
    tree.links.new(nodes["AUD:x"].outputs[0], nodes["s"].inputs[0])
    new = next(w for w in node_tree.to_desk(tree)["links"]
               if w["from"] == "AUD:x" and w["to"] == "s")
    assert "via" not in new
    sub("engine")._state.pop(obj.name, None)


def test_live_keeps_the_cable_ties(doodle):
    """A node and a tie moved in the app stay where the app has them (no second shift)."""
    import copy
    state = doodle.state
    state["desk"] = {
        "extra": [{"id": "fx", "kind": "fx", "effect": "filter", "set": {}},
                  {"id": "mix", "kind": "mixer"}],
        "links": [{"id": "w1", "from": "a", "out": "o", "to": "fx", "via": ["k"]},
                  {"id": "w2", "from": "fx", "out": "o", "to": "mix"}],
        "ties": ["k"],
        "nodes": {"a": {"x": 0, "y": 0}, "b": {"x": 0, "y": 300}, "fx": {"x": 400, "y": 0},
                  "mix": {"x": 800, "y": 0}, "k": {"x": 200, "y": 20}}}
    doodle.tell(state, 2)
    moved = copy.deepcopy(state)
    moved["desk"]["nodes"]["fx"]["x"] = 500
    moved["desk"]["nodes"]["k"]["y"] = 90
    doodle.tell(moved, 3)
    desk = sub("node_tree").to_desk(sub("node_tree").tree_of(doodle.comp.data))
    assert desk["nodes"]["k"] == {"x": 200, "y": 90} and desk["nodes"]["fx"]["x"] == 500
    assert [w.get("via") for w in desk["links"] if (w["from"], w["to"]) == ("a", "fx")] == [["k"]]
    moved["desk"]["links"].pop(0)
    moved["desk"]["ties"] = []
    del moved["desk"]["nodes"]["k"]
    doodle.tell(moved, 4)
    desk = sub("node_tree").to_desk(sub("node_tree").tree_of(doodle.comp.data))
    assert not [w for w in desk["links"] if (w["from"], w["to"]) == ("a", "fx")]
    assert _live_look(doodle) == []
