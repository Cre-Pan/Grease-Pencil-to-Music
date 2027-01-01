# SPDX-License-Identifier: GPL-3.0-or-later
"""The graph of the web app's desk (``state.desk`` of a .doodle project), without bpy.

The Doodle Music node tree in Blender and the desk of the web app are the same graph:
``{"nodes": {id: {x, y, m, c, ...}}, "extra": [{id, kind, ...}], "links": [{id, from, out,
to, vol, pan, mute, port}], "ties": [...], "seen": [...]}``. Tracks (drawn layers, beats,
audio tracks) are not in ``extra``: their id is the id of the layer.

:func:`routes` walks the wires as ``deskRoutes`` of the web app does: which tracks reach a
Speaker (or one Esporta), with the gain and pan they collect on the way. The Blender tree
is written to this dict and read back from it (:mod:`node_tree`), so the add-on and the
web app hear the same graph.
"""

import random
import re

TRACKS = ("layer", "beat", "audio")
VALUES = ("lfo", "num", "env", "steps", "rand", "inv", "shift", "map", "smooth")
NOTE_FX = ("arp", "chord", "quant", "transpose", "human", "scale", "prog", "chance", "pfilter",
           "echo", "len", "vel")
VIEWERS = ("meter", "spectrum", "scope", "weave", "sand", "bg", "fog", "fluid", "keys")
ENDS = ("export", "env", "pilot", "light", "material", "geonodes", "modifier", "gpfx", "compositor",
        "object", "prop") + VIEWERS  # they hear, nothing comes out (deskLinksOut)
MAX_WAYS = 24  # DESK_MAX_WAYS of the web app
SLOT = re.compile(r"^t\d{1,2}$")  # a slot of a Teletrasporto: TELE_SLOT of the web app
CHANNELS = 8  # of the Teletrasporti

# Size of a node on the web desk (DESK_W) and the gaps of the automatic layout.
NODE_W = 220
GAP_X = 120
GAP_Y = 40
ROW_H = 150


def new_id(prefix):
    """An id in the style of the web app's ``newId`` (prefix + base 36)."""
    return prefix + "".join(random.choice("0123456789abcdefghijklmnopqrstuvwxyz")
                            for _ in range(8))


def _list(value):
    return value if isinstance(value, list) else []


def clean(desk):
    """A copy of ``desk`` with the lists and dicts it needs (missing or wrong ones empty)."""
    desk = dict(desk) if isinstance(desk, dict) else {}
    desk["nodes"] = {k: dict(v) for k, v in (desk.get("nodes") or {}).items()
                     if isinstance(k, str) and isinstance(v, dict)} \
        if isinstance(desk.get("nodes"), dict) else {}
    desk["extra"] = [dict(x) for x in _list(desk.get("extra"))
                     if isinstance(x, dict) and isinstance(x.get("id"), str)
                     and isinstance(x.get("kind"), str)]
    desk["links"] = [dict(link) for link in _list(desk.get("links"))
                     if isinstance(link, dict) and isinstance(link.get("id"), str)
                     and isinstance(link.get("from"), str) and isinstance(link.get("to"), str)] \
        if isinstance(desk.get("links"), list) else None
    desk["ties"] = [t for t in _list(desk.get("ties")) if isinstance(t, str)]
    desk["seen"] = [t for t in _list(desk.get("seen")) if isinstance(t, str)] \
        if isinstance(desk.get("seen"), list) else None
    return desk


def _wire(link):
    """What makes two wires the same one when Blender gave one of them another id."""
    return (link.get("from"), link.get("out") or "o", link.get("to"), link.get("port"),
            link.get("param"))


def untied(desk):
    """What Blender does not draw of the cable ties (Fascette) of ``desk``: ``{"wires": the
    wires that go through one, "was": where the nodes around them are}``, for :func:`retied`."""
    links = desk["links"]
    held = {_wire(link) for link in links if _list(link.get("via"))}
    wires = [{k: link[k] for k in ("id", "from", "out", "to", "port", "param", "via")
              if k in link} for link in links if _wire(link) in held]
    frames = {x["id"]: x for x in desk["extra"] if x["kind"] == "frame"}
    ends = {link.get(end) for link in (*wires, *_loose(desk)) for end in ("from", "to")}
    return {"wires": wires, "was": {
        k: [_num(p.get("x"), 0), _num(p.get("y"), 0),
            *(_num(frames.get(k, {}).get(size), 0) for size in ("w", "h"))]
        for k, p in desk["nodes"].items() if k in ends or k in frames}}


def _loose(desk):
    return [link for link in _list(desk.get("loose")) if isinstance(link, dict)]


def retied(desk, held):
    """Put the cable ties ``held`` by :func:`untied` back in ``desk``, as it is now: on the
    wires that are still there, moved along with the nodes around them. A tie left with no
    wire goes, as in the web app (deskPruneTies)."""
    ties = {t for t in _list(desk.get("ties")) if isinstance(t, str)}
    if not ties:
        return
    links, nodes = desk["links"], desk["nodes"]
    left = [w for w in _list(held.get("wires")) if isinstance(w, dict)]
    found = set()
    for same in (lambda a, b: a["id"] == b.get("id") and a["from"] == b.get("from")
                 and a["to"] == b.get("to"), lambda a, b: _wire(a) == _wire(b)):
        for link in links if left else ():
            wire = next((w for w in left if same(link, w)), None) \
                if id(link) not in found else None
            if wire is not None:
                left.remove(wire)
                found.add(id(link))
                if wire.get("via"):
                    link["via"] = list(wire["via"])
    frames = {x["id"]: x for x in desk["extra"] if x["kind"] == "frame"}
    alive = {x["id"] for x in desk["extra"]} | {k for k in nodes if k not in ties}
    loose = [link for link in _loose(desk) if (link.get("from") or link.get("to")) in alive]
    desk.pop("loose", None)
    if loose:
        desk["loose"] = loose
    was = held.get("was") or {}

    def moved(ident):
        old, now = was.get(ident), nodes.get(ident)
        return (_num(now.get("x"), 0) - old[0], _num(now.get("y"), 0) - old[1]) \
            if old and now else (0, 0)

    shifts = {}
    for link in (*links, *loose):
        via = [t for t in _list(link.get("via")) if t in ties]
        a, b = (moved(link.get(end) or link.get(other))
                for end, other in (("from", "to"), ("to", "from")))
        for i, tie in enumerate(via):  # the nearer end pulls more
            k = (i + 1) / (len(via) + 1)
            shifts.setdefault(tie, []).append([p + (q - p) * k for p, q in zip(a, b)])
    for tie, pulls in shifts.items():
        pos = nodes.get(tie)
        if pos is None:
            continue
        dx, dy = (sum(pull[i] for pull in pulls) / len(pulls) for i in (0, 1))
        at = pos.get("at")
        frame = at[0] if isinstance(at, list) and len(at) == 2 else None
        if frame in frames and frame in was:  # on the edge of a Cornice: it stays there
            dx, dy = moved(frame)
            dx += _num(frames[frame].get("w"), 0) - was[frame][2] if at[1] == "r" else 0
            dy += _num(frames[frame].get("h"), 0) - was[frame][3] if at[1] == "b" else 0
        nodes[tie] = {**pos, "x": round(_num(pos.get("x"), 0) + dx),
                      "y": round(_num(pos.get("y"), 0) + dy)}
    desk["ties"] = [t for t in desk["ties"] if t in shifts]
    for tie in ties - set(shifts):
        nodes.pop(tie, None)


def is_slot(name):
    return isinstance(name, str) and SLOT.match(name) is not None


def channel(x):
    """The channel of a Teletrasporto (1..8)."""
    ch = x.get("ch")
    return min(max(int(ch), 1), CHANNELS) if isinstance(ch, (int, float)) and ch else 1


def slotted(desk):
    """The wires of ``desk`` with every wire into a Teletrasporto on a slot of its own, as
    ``sanitizeDesk`` leaves them: older projects mixed them all into one out, "o"."""
    teles = {x["id"]: channel(x) for x in _list(desk.get("extra")) if x.get("kind") == "tele"}
    links = desk.get("links")
    if not teles or not isinstance(links, list):
        return links
    top = {}
    for link in links:
        if link["to"] in teles and is_slot(link.get("port")):
            ch = teles[link["to"]]
            top[ch] = max(top.get(ch, 0), int(link["port"][1:]))
    out = []
    for link in links:
        link = dict(link)
        if link["to"] in teles and not is_slot(link.get("port")):
            ch = teles[link["to"]]
            top[ch] = top.get(ch, 0) + 1
            link["port"] = f"t{top[ch]}"
        if link["from"] in teles and not is_slot(link.get("out")):
            link["out"] = "t1"
        out.append(link)
    return out


def through(desk):
    """The wires of ``desk`` seen through the Teletrasporti (``wireSrc`` of the web app): a
    wire out of a slot starts where the wire into that slot does. Those with nothing at the
    other end are left out."""
    extra = {x["id"]: x for x in _list(desk.get("extra"))
             if isinstance(x, dict) and isinstance(x.get("id"), str)}
    teles = {i: channel(x) for i, x in extra.items() if x.get("kind") == "tele"}
    links = [link for link in _list(desk.get("links")) if isinstance(link, dict)]
    if not teles:
        return links
    into = {}
    for link in links:
        if link.get("to") in teles and is_slot(link.get("port")):
            into.setdefault((teles[link["to"]], link["port"]), link)
    out = []
    for link in links:
        real, depth = link, 0
        while real is not None and real.get("from") in teles and is_slot(real.get("out")):
            real = into.get((teles[real["from"]], real["out"])) if depth <= 6 else None
            depth += 1
        if real is link:
            out.append(link)
        elif real is not None:
            out.append({**link, "from": real.get("from"), "out": real.get("out") or "o"})
    return out


def wired(desk, tracks):
    """``desk`` with its wires, as ``deskGraph`` of the web app makes them.

    ``tracks``: ``[(id, kind)]`` in desk order. A desk with no wires yet (an old project, or
    one made in Blender) gets Mixer > Speaker > Esporta with every track in the Mixer; a
    track the desk has not seen yet goes into the first Mixer, so that it is heard.
    """
    desk = clean(desk)
    ids = [t for t, _kind in tracks]
    if desk["links"] is None:
        if not desk["extra"]:
            desk["extra"] = [{"id": "mixer", "kind": "mixer"}, {"id": "speaker", "kind": "speaker"},
                             {"id": "export", "kind": "export", "what": "audio"}]
        mix = next((x for x in desk["extra"] if x["kind"] == "mixer"), None)
        spk = next((x for x in desk["extra"] if x["kind"] == "speaker"), None)
        exp = next((x for x in desk["extra"] if x["kind"] == "export"), None)
        desk["links"] = []
        if mix:
            desk["links"] += [{"id": new_id("w"), "from": t, "out": "o", "to": mix["id"]}
                              for t in ids]
        if mix and spk:
            desk["links"].append({"id": new_id("w"), "from": mix["id"], "out": "o",
                                  "to": spk["id"]})
        if spk and exp:
            desk["links"].append({"id": new_id("w"), "from": spk["id"], "out": "o",
                                  "to": exp["id"]})
        desk["seen"] = list(ids)
    if desk["seen"] is None:
        desk["seen"] = []
    seen = set(desk["seen"])
    mix = next((x for x in desk["extra"] if x["kind"] == "mixer"), None)
    for t in ids:
        if t not in seen:
            desk["seen"].append(t)
            if mix:
                desk["links"].append({"id": new_id("w"), "from": t, "out": "o", "to": mix["id"]})
    return desk


def _index(desk, tracks):
    kind = dict(tracks)
    for x in desk["extra"]:
        kind[x["id"]] = x["kind"]
    ids = {link["id"] for link in desk["links"]}

    def sound(link):
        a, b = kind.get(link["from"]), kind.get(link["to"])
        out = link.get("out") or "o"
        return (not link.get("param") and out not in ("n", "i") and a is not None
                and b is not None and a not in ("inst", "export", "frame") and b != "frame"
                and b not in TRACKS and a not in VALUES and not (b in VALUES and b != "env")
                and a not in VIEWERS and (not out.startswith("o:") or out[2:] in ids))

    links = [link for link in desk["links"] if sound(link)]
    channels = {}
    for x in desk["extra"]:
        if x["kind"] == "tele":
            channels.setdefault(channel(x), []).append(x["id"])
    tele = {x["id"]: channels[channel(x)] for x in desk["extra"] if x["kind"] == "tele"}
    return kind, links, tele


def _links_out(kind, links, tele, node, in_link):
    k = kind.get(node)
    if k in ENDS:
        return []
    if k == "tele":
        everyone = set(tele.get(node, [node]))
        slot = in_link.get("port") if in_link is not None else None
        if not is_slot(slot):  # an old project: all the wires in come out together
            return [link for link in links if link["from"] in everyone
                    and not is_slot(link.get("out"))]
        return [link for link in links  # what enters a slot comes out of that slot
                if link["from"] in everyone and link.get("out") == slot]
    out = []
    for link in links:
        if link["from"] != node:
            continue
        o = link.get("out") or "o"
        if o == "o" or (k == "mixer" and in_link is not None and o == "o:" + in_link["id"]):
            out.append(link)
    return out


def _mix_fac(desk, node):
    x = next((e for e in desk["extra"] if e["id"] == node), None)
    fac = (x.get("set") or {}).get("fac") if x else None
    return float(fac) if isinstance(fac, (int, float)) else 0.5


def _num(value, default):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) \
        else default


def routes(desk, tracks, target=None, muted=()):
    """``{track id: {"vol", "pan", "ways": [{"vol", "pan", "fx", ...}]}}`` of the tracks that
    reach a Speaker (``target`` None) or the Esporta ``target``.

    ``tracks``: ``[(id, kind)]``; ``muted``: ids of the tracks that are off (they reach
    nothing). A track with more than one way (dry and through an effect, two Mixers) keeps
    each one in ``ways``; ``vol`` / ``pan`` of the route are those of all its ways together
    (volumes summed, pan weighted by volume), for a mixer that plays a track once. A way
    also has ``base`` (its volume without the Mix A/B it crosses) and ``mixes``
    (``[(mix id, through B)]``), for a Fattore that changes in time.
    """
    desk = wired(desk, tracks)
    kind, links, tele = _index(desk, tracks)
    node_muted = {i for i, p in desk["nodes"].items() if p.get("m")}
    off = set(muted)
    dead = set()
    out = {}

    def walk(node, in_link, gain, pan, fx, stack, ways, base=1.0, mixes=()):
        key = node + "|" + (in_link["id"] if in_link and kind.get(node) in ("mixer", "tele")
                            else "")
        if key in dead:
            return
        before = len(ways)
        for link in _links_out(kind, links, tele, node, in_link):
            if len(ways) >= MAX_WAYS:
                return
            if link.get("mute") or link["id"] in stack:
                continue
            to = link["to"]
            k = kind.get(to)
            if to in node_muted or to in off:
                continue
            g = gain * _num(link.get("vol"), 1.0)
            b, m = base * _num(link.get("vol"), 1.0), mixes
            if k == "mix":
                fac = _mix_fac(desk, to)
                g *= fac if link.get("port") == "b" else 1.0 - fac
                m = mixes + ((to, link.get("port") == "b"),)
            p = pan + _num(link.get("pan"), 0.0)
            if (to == target) if target else (k == "speaker"):
                ways.append({"vol": g, "pan": min(max(p, -1.0), 1.0), "base": b,
                             "mixes": list(m),
                             "fx": [i for i in fx if kind.get(i) == "fx"],
                             "mods": [i for i in fx if kind.get(i) == "mod"],
                             "notes": [i for i in fx if kind.get(i) in NOTE_FX]})
            stack.add(link["id"])
            walk(to, link, g, p, fx + [to] if k == "fx" or k == "mod" or k in NOTE_FX else fx,
                 stack, ways, b, m)
            stack.discard(link["id"])
        if len(ways) == before:
            dead.add(key)

    for track, _kind in tracks:
        if track in off:
            continue
        ways = []
        walk(track, None, 1.0, 0.0, [], set(), ways)
        if ways:
            vol = sum(w["vol"] for w in ways)
            pan = sum(w["vol"] * w["pan"] for w in ways) / vol if vol > 1e-9 else ways[0]["pan"]
            out[track] = {"vol": vol, "pan": min(max(pan, -1.0), 1.0), "ways": ways}
    return out


def layout(desk, tracks):
    """Place the nodes that have no position yet, left to right by depth (tracks first,
    then what they feed), top to bottom in each column. Positions are those of the web
    desk: pixels, y down."""
    desk = wired(desk, tracks)
    kind, _links, _tele = _index(desk, tracks)
    every = [t for t, _k in tracks] + [x["id"] for x in desk["extra"]]
    depth = {t: 0 for t, _k in tracks}
    for _ in range(len(every)):  # longest way from a track, without loops
        changed = False
        for link in desk["links"]:
            a, b = link["from"], link["to"]
            if a in depth and b in kind and kind[b] not in TRACKS:
                d = depth[a] + 1
                if depth.get(b, -1) < d <= len(every):
                    depth[b] = d
                    changed = True
        if not changed:
            break
    columns = {}
    for ident in every:
        columns.setdefault(depth.get(ident, 0 if kind.get(ident) in VALUES else 1), []).append(ident)
    for col, idents in columns.items():
        y = 0
        for ident in idents:
            if ident not in desk["nodes"]:
                desk["nodes"][ident] = {"x": col * (NODE_W + GAP_X), "y": y}
            y = max(y, int(desk["nodes"][ident].get("y", 0))) + ROW_H + GAP_Y
    return desk
