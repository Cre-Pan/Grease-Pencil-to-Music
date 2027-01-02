# SPDX-License-Identifier: GPL-3.0-or-later
"""What changed in a composition, carried from one program to the other (see ``live.py``).

Pure module (no ``bpy``). The same composition is kept twice, and the two never have quite
the same text: the app's state has nodes Blender does not know, Blender's export has layers
where the app has beats, and numbers are rounded on the way. So a whole state is never
written over the other one: :func:`merge` takes what changed between two states of one side
and makes the same change in the state of the other. What nobody touched stays as it is.

Things are known by their ``id`` (layers, strokes, nodes, wires, beats...). Blender's strokes
have no id of their own: :func:`adopt` gives them the ones of the state they come from.
"""

import copy
import json

# Not of the composition: what is open or selected in the app, and where its camera is.
IGNORED = ("active", "beatActive", "example", "beat")
IGNORED_DESK = ("view", "last", "spread")
STEPS = 4  # of a beat in the grid of the Beat section
STEPS_MAX = 32 * 16
MISSING = object()


def clean(state):
    """A state with only what the two programs tell each other."""
    out = {k: v for k, v in state.items() if k not in IGNORED}
    if isinstance(out.get("desk"), dict):
        out["desk"] = {k: v for k, v in out["desk"].items() if k not in IGNORED_DESK}
    return out


def same(a, b):
    """Equal, but for the rounding of numbers."""
    if a is b:
        return True
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b or a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(v, b[k]) for k, v in a.items())
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same, a, b))
    return a == b


def _known(items):
    """A list of things with an id each (and no two the same)."""
    if not isinstance(items, list):
        return False
    ids = [v.get("id") if isinstance(v, dict) else None for v in items]
    return all(isinstance(i, str) and i for i in ids) and len(set(ids)) == len(ids)


def _by_id(items):
    return {v["id"]: v for v in items}


def _merge_order(old, new, other, have):
    """The ids of a merged list: as in ``other``, unless the order itself changed."""
    common = set(old) & set(new)
    moved = [i for i in old if i in common] != [i for i in new if i in common]
    first, second = (new, other) if moved else (other, new)
    out = [i for i in first if i in have]
    done = set(out)
    for n, ident in enumerate(second):  # the others, each after the one it followed
        if ident in done or ident not in have:
            continue
        at = next((out.index(p) + 1 for p in reversed(second[:n]) if p in done), 0)
        out.insert(at, ident)
        done.add(ident)
    return out


def _merge_items(old, new, other):
    was, now, have = _by_id(old), _by_id(new), _by_id(other)
    out = dict(have)
    for ident in was.keys() - now.keys():
        out.pop(ident, None)
    for ident, item in now.items():
        if ident not in was:
            out[ident] = item
        elif not same(was[ident], item) and ident in have:
            out[ident] = _merge(was[ident], item, have[ident])
        elif not same(was[ident], item):
            out[ident] = item
    return [out[i] for i in _merge_order(list(was), list(now), list(have), out)]


def _merge(old, new, other):
    """``other`` with what changed from ``old`` to ``new`` (:data:`MISSING`: not there)."""
    if new is MISSING or old is MISSING and not isinstance(new, dict):
        return new
    if isinstance(new, dict) and isinstance(other, dict) and (old is MISSING or isinstance(old, dict)):
        old = {} if old is MISSING else old
        out = dict(other)
        for key in {**old, **new}:
            a, b = old.get(key, MISSING), new.get(key, MISSING)
            if a is not MISSING and b is not MISSING and same(a, b):
                continue
            value = _merge(a, b, other.get(key, MISSING))
            if value is MISSING:
                out.pop(key, None)
            else:
                out[key] = value
        return out
    if _known(old) and _known(new) and _known(other) and (old or new):
        return _merge_items(old, new, other)
    return new


def _strokes(state):
    """Layer id -> its strokes."""
    out = {}
    for stroke in state.get("strokes") or []:
        out.setdefault(stroke.get("layer"), []).append(stroke)
    return out


def merge(old, new, other, unpaired=()):
    """``other`` with what changed from ``old`` to ``new``. ``unpaired``: layers whose strokes
    are not one for one the same on the two sides (they change all together)."""
    old, new, other = clean(old), clean(new), clean(other)
    rest = [{k: v for k, v in s.items() if k != "strokes"} for s in (old, new, other)]
    out = _merge(*rest)
    was, now, have = _strokes(old), _strokes(new), _strokes(other)
    done = {}
    for layer in [v["id"] for v in [*(out.get("layers") or []), *(out.get("beats") or [])]]:
        a, b, c = (s.get(layer, []) for s in (was, now, have))
        if same(a, b):
            done[layer] = c
        elif layer in unpaired or not (_known(a) and _known(b) and _known(c)):
            done[layer] = b
        else:
            done[layer] = _merge_items(a, b, c)
    # in the order of ``other``, a new one before the next of its layer, or at the end
    left = {layer: iter(strokes) for layer, strokes in done.items()}
    todo = {layer: {v.get("id") for v in strokes} for layer, strokes in done.items()}
    strokes = []
    for stroke in other.get("strokes") or []:
        layer, ident = stroke.get("layer"), stroke.get("id")
        while ident in todo.get(layer, ()):
            strokes.append(next(left[layer]))
            todo[layer].discard(strokes[-1].get("id"))
    strokes += [stroke for rest_ in left.values() for stroke in rest_]
    out["strokes"] = strokes
    return out


# --- Strokes that keep their id ------------------------------------------------------------

def _content(stroke):
    return json.dumps({k: v for k, v in stroke.items() if k != "id"}, sort_keys=True)


def adopt(state, before, fresh):
    """Give the strokes of ``state`` (an export: ids by their place) the ids they had in
    ``before``: the equal ones first, then the changed ones when as many are missing.
    ``fresh()`` makes the id of a new one."""
    was = _strokes(before)
    for layer, strokes in _strokes(state).items():
        olds = was.get(layer, [])
        places = {}
        for i, stroke in enumerate(olds):
            places.setdefault(_content(stroke), []).append(i)
        left, taken = [], set()
        for stroke in strokes:
            same_ones = places.get(_content(stroke))
            if same_ones:
                i = same_ones.pop(0)
                taken.add(i)
                stroke["id"] = olds[i]["id"]
            else:
                left.append(stroke)
        gone = [v["id"] for i, v in enumerate(olds) if i not in taken]
        changed = len(gone) == len(left)
        for n, stroke in enumerate(left):
            stroke["id"] = gone[n] if changed else fresh()


def adopt_wires(state, before):
    """Give the wires of ``state`` the ids they had in ``before``: Blender keeps the id only of
    some, the others (into an effect) get a new one. The same ends and socket, or the only one
    left between the same two nodes."""
    def wires(of):
        desk = of.get("desk")
        found = desk.get("links") if isinstance(desk, dict) else None
        return [w for w in found or [] if isinstance(w, dict) and w.get("id")]
    links, olds = wires(state), wires(before)
    here, were = {w["id"] for w in links}, {w["id"] for w in olds}
    links = [w for w in links if w["id"] not in were]
    olds = [w for w in olds if w["id"] not in here]
    ends = ("from", "out", "to")
    for keys in ((*ends, "port", "param"), ends):
        def name(wire, keys=keys):
            return tuple(wire.get(k) or ("o" if k == "out" else "") for k in keys)
        places, count = {}, {}
        for wire in olds:
            places.setdefault(name(wire), []).append(wire)
        for wire in links:
            count[name(wire)] = count.get(name(wire), 0) + 1
        left = []
        for wire in links:
            same_ones = places.get(name(wire)) or []
            if same_ones and (keys is not ends or len(same_ones) == count[name(wire)] == 1):
                old = same_ones.pop(0)
                wire["id"] = old["id"]
                olds = [w for w in olds if w is not old]
            else:
                left.append(wire)
        links = left


def pair(state, source):
    """The first time: the strokes of ``state`` (Blender's export of ``source``, just opened)
    take the ids of the app's. Returns the layers where they are not as many."""
    was, unpaired = _strokes(source), set()
    for layer, strokes in _strokes(state).items():
        olds = was.get(layer, [])
        if len(olds) != len(strokes):
            unpaired.add(layer)
            continue
        for stroke, old in zip(strokes, olds):
            stroke["id"] = old["id"]
    return unpaired


# --- Beats: a grid in the app, a layer of drum hits in Blender -----------------------------

def _hits_grid(strokes, beat):
    """The tracks of ``beat`` with the hits of ``strokes``, or None when they do not fall on
    its grid (or are not drums of it)."""
    tracks = copy.deepcopy(beat.get("tracks") or {})
    found = {}
    last = 0
    for stroke in strokes:
        track = tracks.get(stroke.get("inst"))
        pts = stroke.get("pts") or []
        if not isinstance(track, dict) or not pts:
            return None
        swing = track.get("swing", beat.get("swing", 0)) or 0
        step = min(p[0] for p in pts) * STEPS
        n = next((n for n in range(max(0, int(step) - 1), min(STEPS_MAX, int(step) + 2))
                  if abs(step - (n + swing * 0.5 if n % 2 else n)) <= 0.1), None)
        if n is None:
            return None
        loud = (max(p[2] for p in pts) - 0.35) / 0.45 / max(track.get("vol", 1) or 1, 1e-3)
        found.setdefault(stroke["inst"], {})[n] = 2 if loud > 0.85 else 1
        last = max(last, n)
    steps = max(16, (last // 16 + 1) * 16)
    for ident, track in tracks.items():
        if isinstance(track, dict) and not track.get("mute"):
            row = found.get(ident, {})
            track["p"] = [row.get(i, 0) for i in range(steps)]
    return {"tracks": tracks, "steps": steps}


def to_app(old, new, app, unpaired=()):
    """:func:`merge` of a change made in Blender into the app's state: a layer that is a beat
    there goes back to its grid; when it cannot, it becomes a track."""
    old, new, app = clean(old), clean(new), clean(app)
    beats = {b["id"]: b for b in app.get("beats") or [] if isinstance(b, dict) and b.get("id")}
    held = {v["id"]: v for v in old.get("layers") or []} if beats else {}
    now = {v["id"]: v for v in new.get("layers") or []} if beats else {}
    was_s, now_s = _strokes(old), _strokes(new)
    keep_out = set()  # layers of Blender that stay beats in the app
    for ident in [i for i in beats if i in held or i in now]:
        if ident not in now:  # removed in Blender
            beats.pop(ident)
            continue
        beat, entry, before = dict(beats[ident]), now[ident], held.get(ident, {})
        if not same(before.get("volume"), entry.get("volume")):
            beat["volume"] = entry.get("volume", 0.8)
        if not same(before.get("pan"), entry.get("pan")):
            beat["pan"] = entry.get("pan", 0)
        if before.get("name") != entry.get("name"):
            beat["name"] = entry.get("name") or beat.get("name")
        if before.get("muted") != entry.get("muted"):
            beat["on"] = not entry.get("muted")
        if not same(was_s.get(ident, []), now_s.get(ident, [])):
            grid = _hits_grid(now_s.get(ident, []), beat)
            if grid is None:  # played freely: a track from now on
                beats.pop(ident)
                continue
            beat.update(grid)
        beats[ident] = beat
        keep_out.add(ident)
    turned = {b["id"] for b in app.get("beats") or [] if b.get("id") not in beats} & now.keys()

    def without(state, drop):
        return {**state, "layers": [v for v in state.get("layers") or [] if v["id"] not in drop],
                "strokes": [s for s in state.get("strokes") or [] if s.get("layer") not in drop]}
    out = merge(without(old, keep_out | turned), without(new, keep_out), app, unpaired)
    if "beats" in app:
        out["beats"] = [beats[b["id"]] for b in app["beats"] if b.get("id") in beats]
    return out


def to_blender(old, new, blender, unpaired=()):
    """:func:`merge` of a change made in the app into Blender's export. Its ``beats`` are only
    the ones that changed (``web_project.parse`` turns them into layers)."""
    old, new, blender = clean(old), clean(new), clean(blender)
    was = {b["id"]: b for b in old.pop("beats", None) or []}
    now = {b["id"]: b for b in new.pop("beats", None) or []}
    drop = {i for i in was if i not in now}
    fresh = [b for i, b in now.items() if i not in was or not same(was[i], b)]
    drop |= {b["id"] for b in fresh}
    drop -= {v["id"] for v in new.get("layers") or []}  # a beat that became a track
    blender.pop("beats", None)
    if drop:
        blender["layers"] = [v for v in blender.get("layers") or [] if v["id"] not in drop]
        blender["strokes"] = [s for s in blender.get("strokes") or [] if s.get("layer") not in drop]
    out = merge(old, new, blender, unpaired)
    out["beats"] = fresh
    return out

