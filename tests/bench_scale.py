# SPDX-License-Identifier: GPL-3.0-or-later
"""Large-scene benchmark (not part of the test suite).

    python -m pytest tests/bench_scale.py -s -q
    python tools/blender_tests.py /path/to/blender tests/bench_scale.py -s -q

Grows the scene step by step (more strokes, more compositions, a longer piece) and
times what the user waits for at each size: a forced render, one stroke drawn with
Auto on, a burst of depsgraph updates, a scene frame change, the panels' draw, and
saving and reopening the .blend. Prints one table, so a slowdown that grows faster
than the scene shows up as a column that jumps. ``GP2M_PROFILE=1`` prints the top
functions of the largest case.
"""

import cProfile
import os
import pstats
import sys
import tempfile
import time

import bpy
import numpy as np
from bench_perf import _Depsgraph, _draw_panels, _Update
from test_blender import MODULE, add_stroke, addon, line, sub  # noqa: F401  (fixture)

VOICE = bool(os.environ.get("GP2M_VOICE"))
# (compositions, strokes per composition, seconds per composition)
SIZES = ((1, 45, 8.0), (1, 300, 30.0), (1, 1200, 60.0), (6, 300, 30.0), (12, 100, 30.0))


def _timed(fn, repeat=3):
    times = []
    for _ in range(repeat):
        began = time.perf_counter()
        fn()
        times.append(time.perf_counter() - began)
    return float(np.median(times))


def _build(count, strokes, seconds, seed):
    rng = np.random.default_rng(seed)
    comps = []
    for _ in range(count):
        assert bpy.ops.gp2m.add_composition() == {"FINISHED"}
        obj = bpy.context.view_layer.objects.active
        obj.gp2m.auto_update = False
        obj.gp2m.length = seconds
        layers = len(sub("board").user_layers(obj.data))
        # The Voce sings through a vocal tract model (several times slower than the
        # synths): GP2M_VOICE=1 keeps it among the instruments the strokes cycle through.
        slots = [i for i, slot in enumerate(obj.material_slots)
                 if not sub("board").is_board_material(slot.material)
                 and (VOICE or slot.material.gp2m_instrument != sub("voice").IDENT)]
        width = obj.gp2m.seconds_width
        for k in range(strokes):
            x0 = float(rng.uniform(0.0, seconds - 1.0)) * width
            x1 = x0 + float(rng.uniform(0.1, 0.9)) * width
            add_stroke(obj, k % layers, line(obj, x0, x1, int(rng.integers(52, 80)), 24),
                       radius=float(rng.uniform(0.01, 0.04)),
                       material_index=slots[k % len(slots)])
        obj.gp2m.auto_update = True
        comps.append(obj)
    return comps


def _measure(comps, profile):
    handlers, engine = sub("handlers"), sub("engine")
    scene = bpy.context.scene
    comp = comps[0]
    row = {}
    began = time.perf_counter()
    for obj in comps:
        engine.regenerate(obj, scene, force=True)
    row["primo calcolo s"] = time.perf_counter() - began
    row["rigenera forzato s"] = _timed(lambda: engine.regenerate(comp, scene, force=True))

    counter = iter(range(10_000))
    width = comp.gp2m.seconds_width

    def draw_one_stroke():
        k = next(counter)
        x0 = (k % 20) * width
        add_stroke(comp, 0, line(comp, x0, x0 + 0.5 * width, 60 + k % 12, 24))
        handlers.mark_dirty(comp, strokes_only=True)
        handlers.flush()
    row["un tratto (Auto) s"] = _timed(draw_one_stroke)

    updates = _Depsgraph([_Update(comp.data), _Update(comp, geometry=True)])
    scene_updates = _Depsgraph([_Update(scene)])

    def depsgraph_burst():
        for _ in range(100):
            handlers.on_depsgraph_update(scene, updates)
            handlers.on_depsgraph_update(scene, scene_updates)
            handlers._layer_sync_tick()
    row["100 depsgraph ms"] = 1000 * _timed(depsgraph_burst)
    handlers._dirty.clear()
    handlers._full.clear()

    def frames():
        for frame in range(scene.frame_start, scene.frame_start + 50):
            scene.frame_set(frame)
    row["50 frame ms"] = 1000 * _timed(frames)

    bpy.context.view_layer.objects.active = comp
    row["pannelli ms"] = 1000 * _timed(_draw_panels)

    path = os.path.join(tempfile.mkdtemp(), "scale.blend")

    def save_and_open():
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
        bpy.ops.wm.open_mainfile(filepath=path)
    row["salva+apri s"] = _timed(save_and_open, 1)

    if profile:
        prof = cProfile.Profile()
        scene = bpy.context.scene  # the .blend was reopened: fetch everything again
        comp = next(o for o in scene.objects if o.gp2m.is_composition)
        prof.enable()
        for _ in range(2):
            engine.regenerate(comp, scene, force=True)
        scene_updates = _Depsgraph([_Update(scene), _Update(comp.data), _Update(comp, True)])
        for _ in range(100):
            handlers.on_depsgraph_update(scene, scene_updates)
            handlers._layer_sync_tick()
        for frame in range(scene.frame_start, scene.frame_start + 50):
            scene.frame_set(frame)
        _draw_panels()
        prof.disable()
        pstats.Stats(prof).sort_stats(os.environ.get("GP2M_SORT", "cumulative")).print_stats(40)
    return row


def test_scale(addon):  # noqa: F811
    profile = bool(os.environ.get("GP2M_PROFILE"))
    table = []
    for i, (count, strokes, seconds) in enumerate(SIZES):
        bpy.ops.wm.read_homefile(use_empty=False)
        assert MODULE in bpy.context.preferences.addons
        sub("engine")._state.clear()
        comps = _build(count, strokes, seconds, seed=i)
        label = f"{count}×{strokes} tratti, {seconds:.0f} s"
        table.append((label, _measure(comps, profile and i == len(SIZES) - 1)))
    columns = list(table[0][1])
    print()
    print(f"{'scena':28s}" + "".join(f"{c:>20s}" for c in columns))
    for label, row in table:
        print(f"{label:28s}" + "".join(f"{row[c]:20.3f}" for c in columns))
    print(f"python {sys.version.split()[0]}, blender {bpy.app.version_string}")
