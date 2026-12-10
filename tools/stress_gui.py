# SPDX-License-Identifier: GPL-3.0-or-later
"""Stress test of large files in Blender with its interface (not part of the test suite).

    BLENDER_USER_RESOURCES=$(mktemp -d) xvfb-run -a -s "-screen 0 1600x1000x24" \
        blender --factory-startup --python tools/stress_gui.py

The interface matters: only there Blender keeps a real Undo stack, the add-on's timers
run and the sound is computed in the background thread. The script installs the
extension, builds large compositions (many layers and strokes, a Voce every fourth
layer), then does what a user does (new layer, effects, hide, strokes, Voce text, length,
move, Shift+D, delete, Draw Mode...), each with its Undo step, waits for the sound after
each one, undoes and redoes everything, plays while undoing, saves and reopens. After
each step it checks that every composition has its clips, its files and no error. The
log (``GP2M_LOG``, default /tmp/gp2m_stress.log) has the times and the peak memory;
Blender quits at the end (a crash leaves the log without DONE).

Environment: ``GP2M_COMPS`` (2), ``GP2M_LAYERS`` (16), ``GP2M_STROKES`` per composition
(1500), ``GP2M_SECONDS`` of each composition (30), ``GP2M_ROUNDS`` of edits and undos (3).
"""
import os
import random
import resource
import sys
import time
import traceback

import bpy

REPO = os.environ.get("GP2M_REPO") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = open(os.environ.get("GP2M_LOG", "/tmp/gp2m_stress.log"), "w", buffering=1)
LAYERS = int(os.environ.get("GP2M_LAYERS", "16"))
STROKES = int(os.environ.get("GP2M_STROKES", "1500"))
COMPS = int(os.environ.get("GP2M_COMPS", "2"))
SECONDS = float(os.environ.get("GP2M_SECONDS", "30"))
ROUNDS = int(os.environ.get("GP2M_ROUNDS", "3"))
MODULE = "bl_ext.user_default.grease_pencil_to_music"
T0 = time.perf_counter()


def log(*args):
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    LOG.write(f"[{time.perf_counter() - T0:7.1f}s {rss:6.0f}MB] " + " ".join(map(str, args)) + "\n")


def sub(name):
    return sys.modules[f"{MODULE}.{name}"]


def ctx():
    wm = bpy.context.window_manager
    window = wm.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    return dict(window=window, screen=window.screen, area=area, region=region)


def op(name, **kw):
    mod, fn = name.split(".")
    with bpy.context.temp_override(**ctx()):
        began = time.perf_counter()
        result = getattr(getattr(bpy.ops, mod), fn)(**kw)
        return result, time.perf_counter() - began


def comps():
    return [o for o in bpy.data.objects if o.type == "GREASEPENCIL" and o.gp2m.is_composition]


def settle(timeout=120.0):
    """Wait (yielding to Blender) until no sound is pending; returns the seconds."""
    handlers, engine = sub("handlers"), sub("engine")
    began = time.perf_counter()
    while time.perf_counter() - began < timeout:
        yield 0.05
        busy = (handlers._dirty or handlers._full or engine._pending
                or bpy.app.timers.is_registered(handlers._tick)
                or bpy.app.timers.is_registered(engine._apply_tick))
        if not busy:
            # a little more: timers started by the apply may follow
            yield 0.3
            if not (handlers._dirty or engine._pending
                    or bpy.app.timers.is_registered(handlers._tick)):
                break
    yield 0.0
    return time.perf_counter() - began


def check(label):
    """The state the user would see: every composition with sound, no error, files ok."""
    engine = sub("engine")
    problems = []
    for obj in comps():
        scene = engine.scene_of(obj)
        st = engine._state.get(obj.name, {})
        if st.get("error"):
            problems.append(f"{obj.name}: error {st['error']}")
        if not engine.sound_files_ok(obj, scene):
            paths = st.get("layer_paths") or {}
            silent = engine.silent_layers(obj)
            bad = []
            for strip in engine.composition_strips(scene, obj):
                layer = strip.get(engine.LAYER_KEY)
                path = st.get("path") if layer is None else paths.get(layer)
                if not engine._strip_file_ok(strip) or not engine._same_file(strip, path):
                    bad.append(f"{layer} exists={engine._strip_file_ok(strip)} "
                               f"same={engine._same_file(strip, path)} mute={strip.mute} "
                               f"silent={layer in silent}")
            problems.append(f"{obj.name}: sound files missing: " + ", ".join(bad))
        if not engine.composition_strips(scene, obj):
            problems.append(f"{obj.name}: no strips")
        if sub("board").grid_object(obj) is None:
            problems.append(f"{obj.name}: no grid")
    log(f"CHECK {label}: " + ("OK" if not problems else "PROBLEMS " + "; ".join(problems)))
    return problems


_seen = {}


def renders():
    """Which compositions were rendered since the last call, how long it took, and how
    full the renderer's caches are."""
    engine, mixer = sub("engine"), sub("mixer")
    out = []
    for obj in comps():
        stats = engine._state.get(obj.name, {}).get("stats")
        if stats and _seen.get(obj.name) is not stats:
            _seen[obj.name] = stats
            out.append(f"{obj.name[-1]}:{stats['seconds']:.1f}s"
                       f"{'(attivo)' if stats.get('only_active') else ''}")
    caches = " ".join(f"{name}={len(c.data)}/{c.bytes >> 20}MB" for name, c in (
        ("tratti", mixer._stroke_cache), ("livelli", mixer._layer_cache),
        ("stanza", mixer._linear_cache), ("voce", mixer._voice_cache)))
    return f"calcoli [{' '.join(out) or '-'}] cache {caches}"


def build():
    rng = random.Random(1)
    p = bpy.context.preferences.addons[MODULE].preferences
    p.new_layers = min(LAYERS, 16)
    p.new_instruments = "ALL"
    voice = sub("voice").IDENT
    board = sub("board")
    for c in range(COMPS):
        r, t = op("gp2m.add_composition")
        log("add_composition", r, f"{t:.2f}s")
        obj = bpy.context.view_layer.objects.active
        obj.location.x += c * 40
        obj.gp2m.length = SECONDS
        for _ in range(LAYERS - len(board.user_layers(obj.data))):
            op("gp2m.add_layer")
        layers = board.user_layers(obj.data)
        # a Voce on every fourth layer, with words
        for i, layer in enumerate(layers):
            if i % 4 == 1:
                obj.data.layers.active = layer
                op("gp2m.add_instrument", instrument=voice, layer=layer.name)
                s = sub("props").find_layer_settings(obj.data, layer.name)
                s.voice_text = "la luna splende sopra il mare e canta piano la sera"
        slots = [i for i, slot in enumerate(obj.material_slots)
                 if not board.is_board_material(slot.material)]
        layer_slots = {}
        for i in slots:
            layer_slots.setdefault(obj.material_slots[i].material.gp2m_layer, []).append(i)
        s = obj.gp2m
        width = s.seconds_width
        ox, oz = board.local_offset(s)
        for k in range(STROKES):
            li = k % len(layers)
            layer = layers[li]
            mats = layer_slots.get(layer.name) or slots
            drawing = layer.frames[0].drawing
            n = rng.randint(12, 40)
            drawing.add_strokes([n])
            stroke = drawing.strokes[len(drawing.strokes) - 1]
            stroke.material_index = mats[k % len(mats)]
            x0 = rng.uniform(0, SECONDS - 1) * width
            x1 = x0 + rng.uniform(0.1, 0.9) * width
            midi = rng.randint(52, 79)
            z = (midi - s.low_note + 0.5) * s.row_height
            for j, point in enumerate(stroke.points):
                x = x0 + (x1 - x0) * j / (n - 1)
                point.position = (x + ox, 0.0, z + oz + rng.uniform(-0.02, 0.02))
                point.radius = rng.uniform(0.01, 0.04)
                point.opacity = 1.0
            drawing.tag_positions_changed()
        obj.data.update_tag()
        log(f"built {obj.name}: {len(layers)} layers, {STROKES} strokes")
    op("ed.undo_push", message="stress build")


def select_only(obj):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def actions():
    """(label, fn) edits a user does; each gets its own Undo step."""
    board, props = sub("board"), sub("props")

    def first():
        return comps()[0]

    def add_layer():
        select_only(first())
        return op("gp2m.add_layer")

    def remove_layer():
        select_only(first())
        layers = board.user_layers(first().data)
        first().data.layers.active = layers[len(layers) // 2]
        return op("gp2m.remove_layer")

    def volume():
        gp = first().data
        item = gp.gp2m_layers[3]
        item.delay_mix = 0.3 if item.delay_mix < 0.1 else 0.0
        return None

    def mute_layer():
        gp = first().data
        layer = board.user_layers(gp)[2]
        layer.hide = not layer.hide
        return None

    def strokes():
        obj = first()
        layer = board.user_layers(obj.data)[0]
        drawing = layer.frames[0].drawing
        drawing.add_strokes([20] * 30)
        ox, oz = board.local_offset(obj.gp2m)
        for k in range(30):
            st = drawing.strokes[len(drawing.strokes) - 30 + k]
            for j, pt in enumerate(st.points):
                pt.position = (ox + k * 0.3 + j * 0.02, 0.0, oz + 1.0 + k * 0.05)
                pt.radius = 0.02
                pt.opacity = 1.0
        drawing.tag_positions_changed()
        obj.data.update_tag()
        return None

    def delete_strokes():
        obj = first()
        layer = board.user_layers(obj.data)[1]
        drawing = layer.frames[0].drawing
        n = len(drawing.strokes)
        if n > 10:
            drawing.remove_strokes(indices=list(range(n - 10, n)))
        obj.data.update_tag()
        return None

    def duplicate():
        # Shift+D without the move that follows the mouse (a modal transform waits for a
        # click that a script never gives: the add-on rightly waits for it to end).
        select_only(first())
        result = op("object.duplicate")
        bpy.context.view_layer.objects.active.location.z += 30.0
        return result

    def delete_last():
        objs = comps()
        if len(objs) <= COMPS:
            return None
        select_only(objs[-1])
        return op("object.delete")

    def voice_text():
        obj = first()
        layer = board.user_layers(obj.data)[1]
        s = props.find_layer_settings(obj.data, layer.name)
        s.voice_text = "fra martino campanaro dormi tu" if "luna" in s.voice_text else \
            "la luna splende sopra il mare e canta piano la sera"
        return None

    def length():
        obj = first()
        obj.gp2m.length = SECONDS + 4 if obj.gp2m.length == SECONDS else SECONDS
        return None

    def move():
        obj = first()
        obj.location.x += 1.0
        return None

    def draw_mode_roundtrip():
        select_only(first())
        r1 = op("object.mode_set", mode="PAINT_GREASE_PENCIL")
        r2 = op("object.mode_set", mode="OBJECT")
        return (r1[0], r2[0]), r1[1] + r2[1]

    return [("nuovo livello", add_layer), ("eco livello", volume),
            ("nascondi livello", mute_layer), ("30 tratti", strokes),
            ("testo Voce", voice_text), ("elimina 10 tratti", delete_strokes),
            ("durata", length), ("sposta", move), ("Shift+D", duplicate),
            ("elimina livello", remove_layer), ("Draw e ritorno", draw_mode_roundtrip),
            ("elimina copia", delete_last)]


def run():
    try:
        log("blender", bpy.app.version_string)
        sys.path.insert(0, os.path.join(REPO, "tools"))
        import build_zip
        import tempfile
        zip_path = build_zip.build(__import__("pathlib").Path(tempfile.mkdtemp()), "linux-x64")
        result = bpy.ops.extensions.package_install_files(
            filepath=str(zip_path), repo="user_default", enable_on_install=True)
        log("install", result)
        yield 0.5
        began = time.perf_counter()
        build()
        log(f"build {time.perf_counter() - began:.2f}s")
        t = yield from settle(300)
        log(f"first sound {t:.2f}s")
        check("after build")
        acts = actions()
        for rnd in range(ROUNDS):
            log(f"--- round {rnd}")
            done = 0
            for label, fn in acts:
                began = time.perf_counter()
                res = fn()
                op("ed.undo_push", message=f"stress {label}")
                t_op = time.perf_counter() - began
                yield 0.05
                t = yield from settle()
                log(f"{label}: op {t_op:.2f}s sound {t:.2f}s res={res[0] if res else ''}")
                log("    " + renders())
                done += 1
                if rnd == ROUNDS - 1 or label in ("Shift+D", "nuovo livello"):
                    check(label)
            # undo everything, then redo everything, then undo half
            for direction, count in (("undo", done), ("redo", done), ("undo", done // 2)):
                times = []
                for _ in range(count):
                    r, t = op(f"ed.{direction}")
                    times.append(t)
                    yield 0.02
                t = yield from settle()
                log(f"{direction} x{count}: max {max(times):.2f}s avg "
                    f"{sum(times) / len(times):.2f}s, sound after {t:.2f}s")
                check(f"{direction} round {rnd}")
            # a new edit after undo (drops the redo steps)
            acts[3][1]()
            op("ed.undo_push", message="after undo")
            yield from settle()
            check(f"edit after undo round {rnd}")
        # playback while editing and undoing
        op("screen.animation_play")
        for _ in range(5):
            acts[1][1]()
            op("ed.undo_push", message="volume while playing")
            yield 0.3
            op("ed.undo")
            yield 0.3
        op("screen.animation_cancel", restore_frame=False)
        yield from settle()
        check("playback + undo")
        # save, reload, undo after reload
        path = os.path.join(tempfile.mkdtemp(), "stress.blend")
        began = time.perf_counter()
        bpy.ops.wm.save_as_mainfile(filepath=path)
        log(f"save {time.perf_counter() - began:.2f}s, {os.path.getsize(path) / 1e6:.1f} MB")
        began = time.perf_counter()
        with bpy.context.temp_override(**ctx()):
            bpy.ops.wm.open_mainfile(filepath=path)
        log(f"open {time.perf_counter() - began:.2f}s")
        yield 0.2
        t = yield from settle(300)
        log(f"sound after open {t:.2f}s")
        check("after reopen")
        acts = actions()
        for label, fn in acts[:4]:
            fn()
            op("ed.undo_push", message=f"after open {label}")
            yield from settle()
        for _ in range(4):
            op("ed.undo")
            yield 0.02
        yield from settle()
        check("undo after reopen")
        log("DONE")
    except Exception:
        log("EXCEPTION\n" + traceback.format_exc())
    finally:
        LOG.flush()
        os._exit(0)


_gen = run()


def _step():
    try:
        return next(_gen)
    except StopIteration:
        return None


bpy.app.timers.register(_step, first_interval=1.0, persistent=True)
