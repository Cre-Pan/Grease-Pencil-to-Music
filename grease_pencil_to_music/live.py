# SPDX-License-Identifier: GPL-3.0-or-later
"""Doodle dal vivo: a composition open in Doodle and in Blender at the same time.

What changes in Doodle (Doodle.exe, or the web app in a browser of this computer) shows up
here a moment later, and the other way round, with no file in between. Doodle finds Blender
by itself on a port of this computer (``live_server.py``).

Each linked composition (:class:`Link`) remembers how it was on the two sides the last time
they agreed: ``app`` (the app's state) and ``here`` (this composition as the app would read
it). What one side changed since then is made on the other one (``live_merge.py``), so two
changes made at the same moment both stay, and what only one of the two knows is not lost.
The two states are saved in the .blend too: changes made while the other was closed arrive
at the next meeting.

Messages (JSON, ``t`` says which):

- to Doodle: ``hello`` / ``comps`` (the compositions of this file), ``absent`` (the project is
  not in this file), ``state`` (``rev``, ``base``: the app's rev it starts from), ``ok``
  (``rev`` is here), ``wait`` (Blender is busy), ``need`` (recordings it has not), ``project``
  (a composition to open there), ``error``;
- from Doodle: ``state`` (``id``, ``rev``, ``state``; ``echo``: the answer to our ``state``;
  ``link``: make the composition if it is not here; ``adopt``: it is this one), ``data``
  (the recordings), ``open`` (send me this composition), ``leave``.
"""

import base64
import json
import time
import traceback
import zlib

import bpy
from bpy.app.handlers import persistent

from . import (board, engine, instruments, live_apply, live_merge, live_server, node_tree,
               prefs, props, web_io, web_project)

VERSION = 1
LIVE_ID = "gp2m_live_id"  # on a composition: the project of Doodle it is
LIVE_STATE = "gp2m_live_state"  # on a composition: the two states at the last agreement
IDLE, AWAKE = 0.5, 0.04  # seconds between two looks at the messages
QUIET = 0.12  # after a change made here, before telling it
LOOK = 0.5  # nodes dragged on the Scrivania tell nobody: looked at this often
UNDO_PAUSE = 1.0
PIC = "live:"  # a picture of the desk, by name: the picture itself goes once


def picture_key(src):
    """The name of a picture (the same in web/app.html, livePic)."""
    n = len(src)
    return f"{PIC}{n}:{src[n // 3:n // 3 + 12]}{src[n // 2:n // 2 + 12]}{src[-16:]}"


class Link:
    """A composition that is open on the two sides."""

    def __init__(self, ident, name):
        self.ident, self.name = ident, name
        self.app = self.here = None  # the last agreement
        self.last = None  # the composition as it was last read, its strokes with their ids
        self.unpaired = set()
        self.names = {}
        self.rev = 0  # of the app's state ``app``
        self.sent = 0  # our last message, and what it said
        self.sent_here = None
        self.touched = 0.0
        self.cost = 0.0
        self.graph = None
        self.looked = 0.0
        self.undo_at = 0.0
        self.waiting = None  # a state that cannot be written now: (client, message)
        self.told_wait = False


class _Session:
    def __init__(self):
        self.server = None
        self.clients = {}  # client -> the project it has open
        self.links = {}  # project id -> Link
        self.comps = None
        self.listed = 0.0
        self.sounds = {}  # recordings that came from the app (base64)
        self.audio = {}  # and the ones of its audio tracks: [left, right]
        self.held = None  # (client, state) waiting for its recordings
        self.missing = set()  # recordings the app does not have either
        self.pictures = {}
        self.applying = False
        self.note = ""


_now = _Session()


# --- On and off ----------------------------------------------------------------------------

def running():
    return _now.server is not None


def connected():
    return bool(_now.clients)


def linked(comp):
    """Whether ``comp`` is the one open in Doodle now."""
    ident = comp.get(LIVE_ID) if comp is not None else None
    return ident is not None and ident in _now.clients.values()


def start():
    if running():
        return True
    server = live_server.Server()
    if not server.start():
        _now.note = "Nessuna porta libera su questo computer: chiudi gli altri Blender aperti"
        return False
    _now.note = ""
    _now.server = server
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=AWAKE, persistent=True)
    return True


def stop():
    if _now.server is not None:
        _now.server.stop()
    _now.server = None
    _now.clients.clear()
    _now.comps = None
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)


def follow_prefs():
    """Start or stop as the preference says."""
    if getattr(prefs.get_prefs(), "live_link", False):
        start()
    else:
        stop()
    _redraw()


def _redraw():
    wm = getattr(bpy.context, "window_manager", None)
    for window in wm.windows if wm is not None else ():
        for area in window.screen.areas:
            if area.type in {"VIEW_3D", "NODE_EDITOR", "PREFERENCES"}:
                area.tag_redraw()


# --- The loop ------------------------------------------------------------------------------

def _tick():
    if _now.server is None:
        return None
    try:
        step()
    except Exception:  # noqa: BLE001 - the link must outlive any surprise
        traceback.print_exc()
    return AWAKE if _now.clients else IDLE


def step():
    """Read what came, write it, tell what changed here."""
    for client, message in _now.server.received():
        try:
            _receive(client, message)
        except Exception as error:  # noqa: BLE001
            traceback.print_exc()
            _send(client, t="error", text=str(error)[:200])
    if not _now.clients:
        return
    now = time.monotonic()
    if now - _now.listed > 1.0:
        _now.listed = now
        _tell_comps()
    for client, ident in list(_now.clients.items()):
        link = _now.links.get(ident)
        if link is None:
            continue
        comp = _comp_of(link)
        if comp is None:
            del _now.links[ident]
            _send(client, t="absent", id=ident)
            continue
        if link.waiting is not None and not _busy(comp):
            (who, message), link.waiting = link.waiting, None
            _state(who, message)
            continue
        _look(link, comp, now)
        if link.touched and now - link.touched > max(QUIET, 3.0 * link.cost) \
                and link.waiting is None and not _hands_on():
            link.touched = 0.0
            tell(client, link, comp)
        if link.undo_at and now > link.undo_at and not _busy(comp):
            link.undo_at = 0.0
            _undo_step()


def _send(client, **message):
    if _now.server is not None:
        _now.server.send(client, message)


def _tell_comps():
    from .handlers import compositions
    comps = [{"key": obj.name, "name": obj.name, "id": obj.get(LIVE_ID) or ""}
             for obj in compositions()]
    if comps != _now.comps:
        _now.comps = comps
        for client in _now.clients:
            _send(client, t="comps", comps=comps)


def _receive(client, message):
    if message is None:
        _now.clients.pop(client, None)
        _redraw()
        return
    if message is True:
        _now.clients[client] = None
        _now.comps = None
        _send(client, t="hello", v=VERSION, file=bpy.path.basename(bpy.data.filepath))
        _tell_comps()
        _redraw()
        return
    kind = message.get("t")
    if kind == "state":
        _state(client, message)
    elif kind == "data":
        _data(message)
    elif kind == "open":
        _open(client, message)
    elif kind == "leave":
        _now.clients[client] = None
        _redraw()


# --- Which composition, and when it can be touched --------------------------------------------

def _comp_of(link):
    from .handlers import compositions
    comps = [obj for obj in compositions() if obj.get(LIVE_ID) == link.ident]
    mine = next((obj for obj in comps if obj.name == link.name), None)
    if mine is None and comps:
        mine = comps[0]  # renamed
    if mine is None:  # Ctrl+Z took the name of the project away
        mine = bpy.data.objects.get(link.name)
        if mine is None or mine.type != "GREASEPENCIL" or not mine.gp2m.is_composition \
                or not mine.users_scene or mine.get(LIVE_ID):
            return None
        mine[LIVE_ID] = link.ident
    for other in comps:  # a copy (Shift+D) is a composition of its own
        if other != mine:
            del other[LIVE_ID]
    link.name = mine.name
    return mine


def _hands_on():
    """A stroke, a G or a slider is still going on."""
    from . import handlers
    return handlers.drawing_held() or handlers.brush_running() or handlers.transform_running()


def _busy(comp):
    return board.structure_busy(comp) or _hands_on() or bpy.app.is_job_running("RENDER")


def touch(comp):
    """Something of ``comp`` may have changed (``handlers.mark_dirty``)."""
    if not _now.clients or _now.applying:
        return
    link = _now.links.get(comp.get(LIVE_ID))
    if link is not None:
        link.touched = time.monotonic()


def _look(link, comp, now):
    if now - link.looked < LOOK:
        return
    link.looked = now
    tree = node_tree.tree_of(comp.data)
    graph = (comp.name, tuple((n.name, tuple(n.location), n.mute, n.label) for n in tree.nodes),
             len(tree.links)) if tree is not None else (comp.name,)
    graph += tuple((item.name, item.mute) for item in comp.data.gp2m_layers)
    if link.graph is not None and graph != link.graph:
        link.touched = now
    link.graph = graph


def _undo_step():
    wm = bpy.context.window_manager
    if bpy.app.background or not wm.windows:
        return
    try:
        with bpy.context.temp_override(window=wm.windows[0]):
            bpy.ops.ed.undo_push(message="Doodle dal vivo")
    except RuntimeError:
        pass


# --- Reading and writing the composition ---------------------------------------------------

def _walk_pictures(state, change):
    """``state`` with the pictures of its desk changed by ``change``."""
    desk = state.get("desk")
    extra = desk.get("extra") if isinstance(desk, dict) else None
    if not extra or not any(isinstance(x.get("src"), str) for x in extra):
        return state
    return {**state, "desk": {**desk, "extra": [
        {**x, "src": change(x["src"])} if isinstance(x.get("src"), str) else x for x in extra]}}


def _name_picture(src):
    if src.startswith(PIC):
        return src
    key = picture_key(src)
    _now.pictures[key] = src
    return key


def read(comp):
    """The composition as the app would read it, and the names of its materials by layer."""
    scene = engine.scene_of(comp) or bpy.context.scene
    # a layer just added or renamed: its settings and its Traccia, before they are read
    props.ensure_layer_settings(comp.data)
    node_tree.sync_tracks(comp.data)
    instruments.sync(comp)
    with engine._reading_strokes():
        project = web_io.collect_project(comp, scene, live=True)
        text = web_project.dump(project, sounds_too=False)
    state = live_merge.clean(_walk_pictures(json.loads(text)["state"], _name_picture))
    return state, {layer.ident: layer.material_names for layer in project.layers}


def _read(link, comp, before):
    """:func:`read`, its strokes and wires with the ids they have in ``before``."""
    began = time.perf_counter()
    state, link.names = read(comp)
    live_merge.adopt(state, before, _fresh)
    live_merge.adopt_wires(state, before)
    link.cost = time.perf_counter() - began
    link.last = state
    return state


def _fresh():
    from .desk_graph import new_id
    return new_id("s")


def _pair(link, app):
    """The composition was just made from ``app`` (or ``app`` from it)."""
    state = link.last
    link.unpaired = live_merge.pair(state, app)
    link.app, link.here = app, state


# --- From Doodle ---------------------------------------------------------------------------

def _state(client, message):
    ident = message.get("id")
    raw = message.get("state")
    if not isinstance(ident, str) or not isinstance(raw, dict):
        return
    if _now.clients.get(client) != ident:
        _now.clients[client] = ident
        _redraw()
    for key, src in (message.get("pics") or {}).items():
        _now.pictures[key] = src
    link = _now.links.get(ident) or _find(ident)
    if link is None and isinstance(message.get("adopt"), str):
        link = _adopt(message["adopt"], ident)
    if link is None and not message.get("link"):
        _send(client, t="absent", id=ident)
        return
    missing = _missing(raw, _comp_of(link) if link is not None else None)
    if missing:
        _now.held = (client, message)
        _send(client, t="need", id=ident, **missing)
        return
    _now.held = None
    app = live_merge.clean(raw)
    rev = int(message.get("rev") or 0)
    if link is None:
        comp = _make(app)
        comp[LIVE_ID] = ident
        link = _now.links[ident] = Link(ident, comp.name)
        _read(link, comp, app)
        _pair(link, app)
        link.rev = rev
        _undo_step()  # at once: undoing the first changes must not take the composition away
        _send(client, t="ok", id=ident, rev=rev)
        _redraw()
        return
    comp = _comp_of(link)
    if comp is None:
        _now.links.pop(ident, None)
        _send(client, t="absent", id=ident)
        return
    if link.app is None:  # two that are the same by word of the user: nothing to write
        _read(link, comp, app)
        _pair(link, app)
        link.rev = rev
        _send(client, t="ok", id=ident, rev=rev)
        return
    echo = message.get("echo")
    if echo:
        if echo == link.sent and link.sent_here is not None:
            link.app, link.here, link.sent_here, link.rev = app, link.sent_here, None, rev
            _send(client, t="ok", id=ident, rev=rev)
        return
    if _busy(comp):
        link.waiting = (client, message)  # the newest is enough
        if not link.told_wait:
            link.told_wait = True
            _send(client, t="wait", id=ident, edit=board.structure_busy(comp))
        return
    link.told_wait = False
    _write(client, link, comp, app, rev)


def _write(client, link, comp, app, rev):
    """A new state of the app: what changed there is made here."""
    now = _read(link, comp, link.last)
    local = not live_merge.same(link.here, now)  # and what changed here in the meantime
    want = live_merge.to_blender(link.app, app, now, link.unpaired)
    beats = want["beats"]
    notes = []
    if beats or not live_merge.same({k: v for k, v in want.items() if k != "beats"}, now):
        _now.applying = True
        try:
            notes = live_apply.apply(bpy.context, comp, now, _walk_pictures(
                want, lambda src: _now.pictures.get(src, src)), _known_sounds(want), link.names,
                _now.audio)
        finally:
            _now.applying = False
        from . import handlers
        handlers.mark_dirty(comp)
        link.undo_at = time.monotonic() + UNDO_PAUSE
    after = _read(link, comp, want)
    if beats or link.unpaired:
        _pair_again(link, after, app)
    if local:
        both = live_merge.to_app(link.here, now, app, link.unpaired)
        link.here = live_merge.merge(now, link.here, after, link.unpaired)
        link.app, link.rev = app, rev
        _say(client, link, comp, both)
    else:
        link.app, link.here, link.rev = app, after, rev
    _send(client, t="ok", id=link.ident, rev=rev, notes=notes)


def _pair_again(link, state, app):
    """The layers that were not one for one and are now."""
    mine, theirs = live_merge._strokes(state), live_merge._strokes(app)
    for layer in list(link.unpaired):
        a, b = mine.get(layer, []), theirs.get(layer, [])
        if len(a) == len(b):
            for stroke, other in zip(a, b):
                stroke["id"] = other["id"]
            link.unpaired.discard(layer)


def _make(app):
    """A new composition from the app's state; the one that was active stays as it is."""
    context = bpy.context
    text = json.dumps({"state": _walk_pictures(app, lambda src: _now.pictures.get(src, src)),
                       "sounds": _known_sounds(app), "audio": _now.audio}, ensure_ascii=False)
    wm = context.window_manager
    _now.applying = True
    try:
        if wm.windows:
            with context.temp_override(window=wm.windows[0]):
                comp, _project = web_io.open_project(bpy.context, text)
        else:
            comp, _project = web_io.open_project(context, text)
    finally:
        _now.applying = False
    return comp


# --- To Doodle -----------------------------------------------------------------------------

def tell(client, link, comp):
    """Send what changed here, if something did."""
    if link.app is None:
        return
    now = _read(link, comp, link.last)
    if live_merge.same(link.sent_here or link.here, now):
        return
    _say(client, link, comp, live_merge.to_app(link.here, now, link.app, link.unpaired))


def _say(client, link, comp, state):
    link.sent += 1
    link.sent_here = link.last
    had = {s.get("id") for key in ("samples", "audio") for s in link.app.get(key) or []}
    new = [s["id"] for key in ("samples", "audio") for s in state.get(key) or []
           if s.get("id") not in had]
    extra = {}
    if new:
        whole = _whole(comp)
        for key in ("sounds", "audio"):
            extra[key] = {k: v for k, v in (whole.get(key) or {}).items() if k in new}
    _send(client, t="state", id=link.ident, rev=link.sent, base=link.rev, state=state, **extra)


def _whole(comp):
    """The project of a composition with its recordings."""
    return json.loads(web_project.dump(web_io.collect_project(
        comp, engine.scene_of(comp) or bpy.context.scene)))


def _open(client, message):
    from .handlers import compositions
    comp = next((obj for obj in compositions() if obj.name == message.get("key")), None)
    if comp is None:
        _send(client, t="error", text="La composizione non c'è più")
        return
    _send(client, t="project", key=comp.name, name=comp.name, project=_whole(comp))


# --- Recordings ----------------------------------------------------------------------------

def _here_sounds():
    """The recordings that are already in this file, by their id in the app."""
    out = set()
    for material in bpy.data.materials:
        kept = material.get(web_io.WEB_SOUND)
        if kept is not None and len(kept) == 2 and (
                material.gp2m_sample is not None and material.gp2m_sample.name == kept[1]
                or material.gp2m_instrument == "LIBRARY"):
            out.add(kept[0])
    return out


def _missing(state, comp):
    """The recordings of a state that are not in Blender: ``{"sounds": [...], "audio": [...]}``,
    or {}."""
    here = _here_sounds() | _now.sounds.keys() | _now.missing
    played = {s.get("inst") for s in state.get("strokes") or []}
    sounds = [s["id"] for s in state.get("samples") or []
              if s.get("id") in played and s["id"] not in here]
    here = _now.audio.keys() | _now.missing
    if comp is not None:
        here |= live_apply.audio_sounds(node_tree.tree_of(comp.data)).keys()
    audio = [t["id"] for t in state.get("audio") or [] if t.get("id") not in here]
    return {"sounds": sounds, "audio": audio} if sounds or audio else {}


def _known_sounds(state):
    silence = base64.b64encode(bytes(8)).decode()  # (it is here: live_apply takes it from there)
    out = {ident: silence for ident in _here_sounds()}
    wanted = {s.get("id") for s in state.get("samples") or []}
    out.update({k: v for k, v in _now.sounds.items() if k in wanted and k not in out})
    return out


def _data(message):
    for key, kept in (("sounds", _now.sounds), ("audio", _now.audio)):
        for ident, data in (message.get(key) or {}).items():
            if data:
                kept[ident] = data
            else:
                _now.missing.add(ident)
    held, _now.held = _now.held, None
    if held is not None:
        _state(*held)


# --- In the .blend -------------------------------------------------------------------------

def _find(ident):
    """The link of a composition of this file that was linked before."""
    from .handlers import compositions
    comp = next((obj for obj in compositions() if obj.get(LIVE_ID) == ident), None)
    if comp is None:
        return None
    link = _now.links[ident] = Link(ident, comp.name)
    try:
        kept = json.loads(zlib.decompress(base64.b64decode(comp[LIVE_STATE])))
        if kept["v"] == VERSION:
            link.app, link.here = kept["app"], kept["here"]
            link.last, link.unpaired = link.here, set(kept["unpaired"])
            link.touched = time.monotonic()
    except (KeyError, ValueError, TypeError, zlib.error):
        pass
    return link


def _adopt(name, ident):
    from .handlers import compositions
    comp = next((obj for obj in compositions() if obj.name == name), None)
    if comp is None:
        return None
    _now.links.pop(comp.get(LIVE_ID), None)
    comp[LIVE_ID] = ident
    link = _now.links[ident] = Link(ident, comp.name)
    return link


@persistent
def on_save(*_args):
    """The last agreement goes in the file with the composition."""
    for link in _now.links.values():
        comp = _comp_of(link)
        if comp is None or link.app is None:
            continue
        text = json.dumps({"v": VERSION, "app": link.app, "here": link.here,
                           "unpaired": sorted(link.unpaired)}, ensure_ascii=False,
                          separators=(",", ":"))
        comp[LIVE_STATE] = base64.b64encode(zlib.compress(text.encode(), 6)).decode()


@persistent
def on_load(*_args):
    _now.links.clear()
    _now.sounds.clear()
    _now.audio.clear()
    _now.missing.clear()
    _now.pictures.clear()
    _now.comps = None
    for client in _now.clients:  # it says again what it has open
        _now.clients[client] = None
        _send(client, t="hello", v=VERSION, file=bpy.path.basename(bpy.data.filepath))


# --- Interface -----------------------------------------------------------------------------

class GP2M_OT_live_link(bpy.types.Operator):
    """Collega Blender a Doodle su questo computer: quello che cambi in uno si aggiorna subito
    nell'altro, senza passare dal file. Resta acceso anche la prossima volta"""

    bl_idname = "gp2m.live_link"
    bl_label = "Doodle dal vivo"

    def execute(self, _context):
        settings = prefs.get_prefs()
        if not hasattr(settings, "bl_rna"):
            return {"CANCELLED"}
        settings.live_link = not settings.live_link
        if settings.live_link and not running():
            self.report({"ERROR"}, _now.note)
            settings.live_link = False
            return {"CANCELLED"}
        bpy.context.preferences.is_dirty = True
        return {"FINISHED"}


def status():
    """``(text, icon)`` of the link, for the panels."""
    if not running():
        return _now.note or "Spento", "UNLINKED"
    if not connected():
        return "In attesa di Doodle: apri un progetto", "SORTTIME"
    ident = next((i for i in _now.clients.values() if i), None)
    link = _now.links.get(ident)
    return (f"Collegata: {link.name}" if link is not None
            else "Doodle è collegato: scegli lì la composizione"), "LINKED"


def draw(layout, _context):
    on = running()
    layout.operator(GP2M_OT_live_link.bl_idname, text="Doodle dal vivo", depress=on,
                    icon="LINKED" if on else "UNLINKED")
    if on or _now.note:
        text, icon = status()
        layout.label(text=text, icon=icon)


classes = (GP2M_OT_live_link,)


def register():
    bpy.app.handlers.save_pre.append(on_save)
    bpy.app.handlers.load_post.append(on_load)
    if not bpy.app.background:
        bpy.app.timers.register(lambda: follow_prefs(), first_interval=0.5)


def unregister():
    stop()
    for handler_list, func in ((bpy.app.handlers.save_pre, on_save),
                               (bpy.app.handlers.load_post, on_load)):
        if func in handler_list:
            handler_list.remove(func)
    _now.links.clear()
