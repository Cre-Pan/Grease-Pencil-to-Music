"""Every drawing of a layer in a web project, not only the first (no bpy here).

A composition with "Sezioni da keyframe" is written in the web app as one long loop: each
section, and each repetition of its loop, is drawn at its place, and ``state.sections`` says
where each one begins so that it starts over there (its grid, key changes and effects), as in
the add-on. ``state.blender.sections`` keeps the frames they came from.

Reading back, each part is compared with the drawing it repeats: the same strokes are that
drawing, changed ones (in the web app) a new keyframe. Without sections the other drawings are
not heard: they travel in the layer's ``blender`` block and come back as they were.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

MAX_BEATS = 128.0  # the longest loop of the web app
MAX_PARTS = 512
NEAR = 1e-6
SILENT_POINTS = 250000  # points of drawings that are not heard written in a file


@dataclass
class Sections:
    """``times``: where each section begins, ``length``: its loop, ``end`` of the last one,
    all in seconds. ``follow``: the last one goes on to the scene End."""

    times: list = field(default_factory=lambda: [0.0])
    length: float = 8.0
    end: float = 8.0
    follow: bool = False

    def parts(self):
        """``[(section, start, end)]`` of every repetition, in seconds."""
        out = []
        for i, begin in enumerate(self.times):
            stop = self.times[i + 1] if i + 1 < len(self.times) else self.end
            count = 0
            while begin + count * self.length < stop - NEAR and len(out) < MAX_PARTS:
                start = begin + count * self.length
                out.append((i, start, min(start + self.length, stop)))
                count += 1
        return out


def held(takes, seconds):
    """The strokes seen at ``seconds``: ``takes`` = ``[(seconds, strokes)]``, sorted."""
    current = takes[0][1] if takes else []
    for at, strokes in takes:
        if at <= seconds + NEAR:
            current = strokes
    return current


def sounding(stroke, limit, width):
    """True when some of it is heard between 0 and ``limit`` seconds."""
    return float(np.max(stroke.x)) / width >= 0.0 and float(np.min(stroke.x)) / width < limit - NEAR


def moved(stroke, seconds, width):
    return replace(stroke, x=np.asarray(stroke.x, dtype=np.float64) + seconds * width)


def _index(starts, value):
    """The part ``value`` (beats) falls in, as the web app's cellOf."""
    return int(max(np.searchsorted(np.asarray(starts) - NEAR, value, side="right") - 1, 0))


def unroll(takes, sections, board):
    """The strokes of a layer all along the piece: ``(strokes, rest, keys)``. ``rest``:
    ``[(section, [(place in the drawing, stroke)])]`` that are not heard there (after the cut,
    past the longest loop);
    ``keys``: the sections that have a drawing of this layer."""
    spb, width = board.seconds_per_beat, board.seconds_width
    parts = [p for p in sections.parts() if p[1] / spb < MAX_BEATS - NEAR]
    starts = [round(start / spb, 6) for _i, start, _end in parts]
    out, placed = [], {}
    for index, (section, start, end) in enumerate(parts):
        first = section not in placed
        kept = placed.setdefault(section, set())
        for number, stroke in enumerate(held(takes, sections.times[section])):
            if len(stroke.x) == 0 or not sounding(stroke, end - start, width):
                continue
            if first:
                kept.add(number)
            copy = moved(stroke, start, width)
            begin = float(copy.x[0]) / width / spb
            if _index(starts, begin) != index:
                copy.cell = index
            out.append(copy)
    rest = []
    for section, begin in enumerate(sections.times):
        silent = [(n, st) for n, st in enumerate(held(takes, begin)) 
                  if n not in placed.get(section, ()) and len(st.x)]
        if silent:
            rest.append((section, silent))
    own = [at for at, _strokes in takes]
    keys = [i for i, t in enumerate(sections.times) if any(abs(max(at, 0.0) - t) < 1e-4 for at in own)]
    return out, rest, keys


def web_block(sections, spb):
    """``state.sections`` of the web app."""
    parts = [start / spb for _i, start, _end in sections.parts() if start / spb < MAX_BEATS - NEAR]
    return {"len": round(sections.length / spb, 6), "at": [round(v, 6) for v in parts],
            "end": round(min(sections.end / spb, MAX_BEATS), 6)}


def blender_block(sections):
    return {"times": [round(t, 7) for t in sections.times], "length": float(sections.length),
            "end": round(float(sections.end), 7), "follow": bool(sections.follow)}


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value \
        and abs(value) < 1e9


def read(raw, own, spb, total):
    """``(Sections, parts)`` of a web project, or None. ``raw``: ``state.sections``, ``own``: the
    ``blender`` one, ``total``: seconds of the loop of the web app. ``parts``: ``[(section,
    start, end)]``, with section None for what was added after the end."""
    if not isinstance(raw, dict) or raw.get("off") or not isinstance(raw.get("at"), list) \
            or not _number(raw.get("len")) or raw["len"] < 0.25:
        return None
    starts = sorted(float(v) * spb for v in raw["at"][:MAX_PARTS] if _number(v) and v >= 0)
    if not starts or starts[0] > 1e-3:
        return None
    own = own if isinstance(own, dict) else {}
    times = [float(t) for t in own.get("times") or [] if _number(t)] \
        if isinstance(own.get("times"), list) else []
    limit = MAX_BEATS * spb

    def exact(value, options):  # as it was in Blender, when it is still that
        near = min(options, key=lambda t: abs(t - value), default=None)
        return near if near is not None and abs(near - value) < 1e-3 else value
    length = exact(raw["len"] * spb, [own["length"]] if _number(own.get("length")) else [])
    known = bool(times) and all(any(abs(t - s) < 1e-3 for s in starts)
                                for t in times if t < limit - NEAR)
    if not known:  # another tempo: every part is one
        times = starts
    end = raw["end"] * spb if _number(raw.get("end")) else starts[-1] + length
    end = max(exact(end, [own["end"]] if known and _number(own.get("end")) else []),
              starts[-1] + 1e-3)
    stop = end
    if known and _number(own.get("end")) and own["end"] > limit - NEAR and end > limit - 1e-3:
        stop = float(own["end"])  # longer than the web app's loop
    result = Sections(times=sorted(times), length=length, end=stop,
                      follow=bool(own.get("follow")) and known)
    parts, section = [], 0
    for i, start in enumerate(starts):
        start = exact(start, times)
        while section + 1 < len(result.times) and result.times[section + 1] <= start + 1e-3:
            section += 1
        until = starts[i + 1] if i + 1 < len(starts) else end
        parts.append((section, start, min(start + length, until)))
    begin = end
    while begin < total - 1e-3 and len(parts) < 2 * MAX_PARTS:
        parts.append((None, begin, min(begin + length, total)))
        begin += length
    return result, parts


def same(a, b, board):
    """Two drawings with the same strokes."""
    if len(a) != len(b):
        return False
    for p, q in zip(a, b):
        if (p.instrument, p.filled, p.cyclic, p.free, p.exact, p.material, len(p.x)) != \
                (q.instrument, q.filled, q.cyclic, q.free, q.exact, q.material, len(q.x)) \
                or abs(p.opacity - q.opacity) > 1e-3 or abs(p.softness - q.softness) > 1e-3:
            return False
        if not (np.allclose(p.x, q.x, atol=2e-5 * board.seconds_width, rtol=0)
                and np.allclose(p.z, q.z, atol=2e-5 * board.row_height, rtol=0)
                and np.allclose(p.radius, q.radius, atol=2e-5 * board.row_height, rtol=0)):
            return False
    return True


def _whole(strokes, rest):
    out = list(strokes)
    for place, stroke in sorted(rest, key=lambda item: item[0]):
        out.insert(place, stroke)
    return out


def roll(layers, sections, parts, board):
    """The keyframes of every layer from its strokes along the piece: ``(Sections, [takes of
    each layer])``. ``layers``: ``[(strokes, rest {section: [(place, stroke)]}, keys)]``."""
    width = board.seconds_width
    starts = [start / board.seconds_per_beat for _s, start, _e in parts]
    cells = []
    for strokes, _rest, _keys in layers:
        mine = [[] for _ in parts]
        for st in strokes:
            index = st.cell if 0 <= st.cell < len(parts) else \
                _index(starts, float(st.x[0]) / width / board.seconds_per_beat)
            back = moved(st, -parts[index][1], width)
            back.cell = -1
            mine[index].append(back)
        cells.append(mine)
    last = max((i for mine in cells for i, c in enumerate(mine) if c), default=0)
    times, origin, drawings = [], [], [[] for _ in layers]  # origin: which section it was
    seen = set()
    for index, (section, start, end) in enumerate(parts):
        if section is None and index > last:
            break  # nothing was drawn after the end
        fresh = section is not None and section not in seen
        if fresh:
            seen.add(section)
            now = [_whole(mine[index], rest.get(section, ())) for mine, (_s, rest, _k)
                   in zip(cells, layers)]
        elif all(same(mine[index], [st for st in done[-1] if sounding(st, end - start, width)],
                      board) for mine, done in zip(cells, drawings)):
            continue  # a repetition of the drawing before
        else:
            now = [mine[index] for mine in cells]
        times.append(start)
        origin.append(section if fresh else None)
        for done, strokes in zip(drawings, now):
            done.append(strokes)
    for section, start in enumerate(sections.times):  # past the longest loop of the web app
        if section not in seen and start > max(times, default=0.0):
            times.append(start)
            origin.append(section)
            for done, (_s, rest, _k) in zip(drawings, layers):
                done.append(_whole([], rest.get(section, ())))
    takes = []
    for done, (_strokes, _rest, keys) in zip(drawings, layers):
        mine = []
        for i, strokes in enumerate(done):
            if i == 0 or origin[i] in keys and origin[i] is not None \
                    or not same(strokes, done[i - 1], board):
                mine.append((times[i], strokes))
        takes.append(mine)
    end = sections.end
    if parts[min(last, len(parts) - 1)][0] is None:
        end = max(end, parts[last][2])
    return replace(sections, times=times, end=end), takes
