# SPDX-License-Identifier: GPL-3.0-or-later
"""The Pilota nodes of the Scrivania: the music drives the animation.

After every render, each Pilota hears the tracks wired into it (:mod:`pilot_data`) and
writes its channels as keyframes, one per frame, on custom properties of an Empty of its
own ("Pilota · <name>": ``["volume"]``, ``["colpo"]``, ``["nota"]``, ``["forza"]``,
``["banda_1"]``...). A driver brings them anywhere (the opacity of a plane, a Wiggle, a
light); the Geometry Nodes group "Doodle Music · Leggi · <name>" gives them inside any
Geometry Nodes tree. The keyframes are on the Empty, not on the composition, so writing
them never asks the composition to sound again.

During Play the Pilota also speaks on the event bus the Better add-ons share
(``bpy.app.driver_namespace["better_addons_events"]``): ``doodle.nota``, ``doodle.colpo``,
``doodle.battuta``, and ``doodle.render_finito`` after every render. A listener gets one
argument with ``scene``, ``composition``, ``pilot`` and, for a note, ``pitch`` and
``velocity``.
"""

import math
from types import SimpleNamespace

import bpy
import numpy as np

from . import desk_graph, pilot_data, sound_data

EVENTS_KEY = "better_addons_events"  # shared/events.py of Frame By Plane and the Better
GN_PREFIX = "Doodle Music · Leggi · "
_hits = {}  # composition name -> [{"pilot", "start", "fps", "notes": [(t, pitch, vel)], "bpm"}]
_last_frame = {}


# --- Event bus ------------------------------------------------------------------------------

def emit(event, **values):
    """Call the listeners of ``event`` on the shared bus (nothing when nobody listens)."""
    table = bpy.app.driver_namespace.get(EVENTS_KEY)
    if not isinstance(table, dict):
        return 0
    payload = SimpleNamespace(**values)
    called = 0
    for owner, callback in tuple(table.get(event, {}).items()):
        try:
            callback(payload)
            called += 1
        except Exception as error:  # noqa: BLE001 - another add-on's listener
            print(f"[Doodle Music] {event}: {owner} failed: {error!r}")
    return called


# --- Where the channels go ------------------------------------------------------------------

CHANNELS_KEY = "gp2m_channels"  # on the Empty: its channels, comma separated (and its mark)
SINGLE_PREFIXES = ("nota_", "ritmo_")


def channel_names(node):
    names = [name for name in pilot_data.CHANNELS if getattr(node, "use_" + name)]
    if node.use_bande:
        names += [f"banda_{i + 1}" for i in range(node.bands)]
    return names


def pilots():
    """``[(Empty, [channel])]`` of the Pilota Empties of the file."""
    out = []
    for obj in bpy.data.objects:
        names = obj.get(CHANNELS_KEY)
        if isinstance(names, str) and names:
            out.append((obj, names.split(",")))
    return out


def _forget(target, keep):
    """Channels of an earlier render that this one did not write: their curve and value go."""
    data = target.animation_data
    for key in [k for k in target.keys() if k.startswith(SINGLE_PREFIXES) and k not in keep]:
        if data is not None and data.action is not None:
            curve = _find(data, f'["{key}"]')
            if curve is not None:
                try:
                    from bpy_extras import anim_utils
                    bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
                    bag.fcurves.remove(curve)
                except Exception:  # noqa: BLE001 - older API
                    data.action.fcurves.remove(curve)
        del target[key]


def ensure_target(node, comp):
    """The Empty that carries the channels of ``node`` (made next to the composition)."""
    target = node.target
    if target is not None and target.name in bpy.data.objects:
        return target
    target = bpy.data.objects.new(f"Pilota · {node.label or node.name}", None)
    target.empty_display_type = "SPHERE"
    target.empty_display_size = 0.15
    collections = list(comp.users_collection) or [bpy.context.scene.collection]
    collections[0].objects.link(target)
    target.location = comp.location
    node.target = target
    return target


def _fcurve(target, name):
    path = f'["{name}"]'
    if name not in target.keys():
        target[name] = 0.0
    data = target.animation_data or target.animation_data_create()
    curve = None
    if data.action is not None:
        curve = _find(data, path)
    if curve is None:
        target.keyframe_insert(data_path=path, frame=0)
        curve = _find(target.animation_data, path)
    return curve


def _find(data, path):
    try:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
        curves = bag.fcurves if bag is not None else ()
    except Exception:  # noqa: BLE001 - older API
        curves = getattr(data.action, "fcurves", ())
    return next((c for c in curves if c.data_path == path), None)


def write_curve(target, name, values, start_frame):
    """One keyframe per frame from ``start_frame``, linear between them."""
    curve = _fcurve(target, name)
    if curve is None:
        return None
    points = curve.keyframe_points
    points.clear()
    n = len(values)
    points.add(n)
    co = np.empty(2 * n, dtype=np.float32)
    co[0::2] = start_frame + np.arange(n)
    co[1::2] = values
    points.foreach_set("co", co)
    try:
        points.foreach_set("interpolation", [1] * n)  # LINEAR
    except (TypeError, AttributeError):
        for point in points:
            point.interpolation = "LINEAR"
    curve.update()
    return curve


def gn_group(node, target, names=None):
    """The Geometry Nodes group that reads the channels of ``node`` (made or brought up to
    date): one float output per channel, each a Value with a driver on the Empty."""
    name = GN_PREFIX + (node.label or node.name)
    group = bpy.data.node_groups.get(name)
    if group is None or group.bl_idname != "GeometryNodeTree":
        group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    names = channel_names(node) if names is None else names
    iface = group.interface
    have = {item.name: item for item in iface.items_tree
            if getattr(item, "in_out", "") == "OUTPUT"}
    for key, item in list(have.items()):
        if key not in names:
            iface.remove(item)
    for key in names:
        if key not in have:
            iface.new_socket(key, in_out="OUTPUT", socket_type="NodeSocketFloat")
    nodes = group.nodes
    out = next((n for n in nodes if n.bl_idname == "NodeGroupOutput"), None) \
        or nodes.new("NodeGroupOutput")
    out.location = (300, 0)
    for n in [n for n in nodes if n.bl_idname == "ShaderNodeValue"]:
        nodes.remove(n)
    order = {key: i for i, key in enumerate(names)}
    for item in [i for i in iface.items_tree if getattr(i, "in_out", "") == "OUTPUT"]:
        iface.move(item, order.get(item.name, len(names)))
    for i, key in enumerate(names):
        value = nodes.new("ShaderNodeValue")
        value.label = key
        value.location = (0, -i * 90)
        fcurve = value.outputs[0].driver_add("default_value")
        driver = fcurve.driver
        driver.type = "AVERAGE"
        var = driver.variables.new()
        var.name = "v"
        var.type = "SINGLE_PROP"
        var.targets[0].id_type = "OBJECT"
        var.targets[0].id = target
        var.targets[0].data_path = f'["{key}"]'
        group.links.new(value.outputs[0], out.inputs[key])
    return group


# --- After a render -------------------------------------------------------------------------

def follow(obj, scene, result):
    """Every Pilota of the composition hears this render and writes its channels."""
    from . import engine, music_file, node_tree
    gp = obj.data
    tree = node_tree.tree_of(gp)
    if tree is None or result is None or scene is None:
        return []
    pilots = [n for n in tree.nodes if n.bl_idname == node_tree.PILOT and not n.mute]
    if not pilots:
        _hits.pop(obj.name, None)
        return []
    src = music_file.sources(obj, result, tree)
    sounds, layer_of = src.sounds, src.names
    fps = scene.render.fps / scene.render.fps_base
    start = engine.composition_start_frame(obj, scene)
    written, heard = [], []
    for node in pilots:
        reach = desk_graph.routes(src.desk, src.tracks, target=node.web_id)
        layers = [layer_of[t] for t in reach if t in layer_of]
        if any(name not in sounds for name in layers):
            continue  # this render did not make them all (only the active layer)
        length = max([len(sounds[name]) for name in layers], default=0)
        notes = [n for n in src.notes if n.layer in layers]
        seconds = max(length / result.sample_rate, float(obj.gp2m.length))
        tail = node.tail * 60.0 / max(obj.gp2m.bpm, 1e-6)
        data = music_file.remember(
            src.key(layers, "pilot", node.bands, tail, fps, seconds),
            lambda: pilot_data.analyse(music_file.mixed(sounds, layers), result.sample_rate, fps,
                                       notes, seconds, node.bands, tail))
        target = ensure_target(node, obj)
        names = channel_names(node)
        for key in names:
            if key.startswith("banda_"):
                values = data["bande"][:, int(key[6:]) - 1]
            else:
                values = data[key]
            write_curve(target, key, values, start)
        if node.use_singles:  # one output per note and per drum: a light, an emission...
            singles = pilot_data.singles(notes, fps, len(data["volume"]), music_file.is_drum,
                                         node.singles_mode, tail)
            for key, values in singles.items():
                write_curve(target, key, values, start)
            names = names + list(singles)
        _forget(target, set(names))
        target[CHANNELS_KEY] = ",".join(names)
        gn_group(node, target, names)
        heard.append({"pilot": node.label or node.name, "start": start, "fps": fps,
                      "bpm": float(obj.gp2m.bpm), "seconds": seconds,
                      "notes": sorted((float(n.start), int(n.pitch), int(n.velocity))
                                      for n in notes if n.instrument != sound_data.TONE)})
        written.append(target)
    _hits[obj.name] = heard
    return written


# --- Segui la musica: any property follows a channel -------------------------------------------

def follow_property(id_data, path, index, target, channel, low=0.0, high=1.0):
    """Drive the property ``path`` of ``id_data`` (item ``index``, -1 = all of it) with a
    channel of a Pilota: ``low`` when the channel is 0, ``high`` when it is 1. Returns the
    driver curves. The expression is a simple one, so it runs without Python scripts."""
    curves = id_data.driver_add(path, index) if index >= 0 else id_data.driver_add(path)
    curves = curves if isinstance(curves, list) else [curves]
    for curve in curves:
        for modifier in list(curve.modifiers):
            curve.modifiers.remove(modifier)
        driver = curve.driver
        driver.type = "SCRIPTED"
        for var in list(driver.variables):
            driver.variables.remove(var)
        var = driver.variables.new()
        var.name = "v"
        var.type = "SINGLE_PROP"
        var.targets[0].id_type = "OBJECT"
        var.targets[0].id = target
        var.targets[0].data_path = f'["{channel}"]'
        span = float(high) - float(low)
        driver.expression = f"{float(low):.6g} + {span:.6g} * v" if span != 1 or low else "v"
    return curves


_last_button = [None]  # the button the context menu opened on: its submenus do not see it


def _button(context):
    """``(ID, data path from the ID, index, current value)`` of the button under the mouse
    (or of the one whose context menu is open)."""
    found = getattr(context, "property", None)
    if not found:
        last = _last_button[0]
        try:
            return last if last is not None and last[0].name is not None else None
        except ReferenceError:
            return None
    data, prop, index = found
    try:
        id_data = data.id_data
        rna = data.bl_rna.properties[prop]
        if rna.type not in ("FLOAT", "INT", "BOOLEAN") or not rna.is_animatable:
            return None
        path = data.path_from_id(prop)
        value = getattr(data, prop)
        if getattr(rna, "is_array", False):
            value = value[index] if index >= 0 else value[0]
        return id_data, path, index, float(value)
    except (AttributeError, KeyError, TypeError, ValueError, IndexError):
        return None


class GP2M_OT_follow_music(bpy.types.Operator):
    """Questa proprietà segue la musica: un canale di un Pilota (volume, un colpo, una nota)
    la porta dal valore Minimo al Massimo"""

    bl_idname = "gp2m.follow_music"
    bl_label = "Segui la musica"
    bl_options = {"REGISTER", "UNDO"}

    target: bpy.props.StringProperty(name="Pilota", options={"HIDDEN"})
    channel: bpy.props.StringProperty(name="Canale", options={"HIDDEN"})
    low: bpy.props.FloatProperty(name="Minimo", default=0.0,
                                 description="Il valore quando il canale è 0 (silenzio)")
    high: bpy.props.FloatProperty(name="Massimo", default=1.0,
                                  description="Il valore quando il canale è 1 (al massimo)")

    @classmethod
    def poll(cls, context):
        return _button(context) is not None

    def invoke(self, context, _event):
        self._button = _button(context)
        if self._button is None:
            return {"CANCELLED"}
        current = self._button[3]
        self.low, self.high = 0.0, current if current else 1.0
        return context.window_manager.invoke_props_dialog(self, title=f"Segui {self.channel}")

    def draw(self, _context):
        col = self.layout.column(align=False)
        col.prop(self, "low")
        col.prop(self, "high")

    def execute(self, context):
        button = getattr(self, "_button", None) or _button(context)
        target = bpy.data.objects.get(self.target)
        if button is None or target is None:
            self.report({"WARNING"}, "Nessuna proprietà o nessun Pilota")
            return {"CANCELLED"}
        id_data, path, index, _value = button
        follow_property(id_data, path, index, target, self.channel, self.low, self.high)
        _last_button[0] = None
        return {"FINISHED"}


class GP2M_OT_follow_node(bpy.types.Operator):
    """Aggiunge alla Scrivania un nodo che guida questa proprietà: collegagli una traccia o un
    File audio"""

    bl_idname = "gp2m.follow_node"
    bl_label = "Nuovo nodo sulla Scrivania"
    bl_options = {"REGISTER", "UNDO"}

    tree: bpy.props.StringProperty(options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return _button(context) is not None

    def execute(self, context):
        button = _button(context)
        tree = bpy.data.node_groups.get(self.tree)
        node = property_node(tree, *button) if button is not None and tree is not None else None
        _last_button[0] = None
        if node is None:
            self.report({"WARNING"}, "Questa proprietà non si può guidare da un nodo")
            return {"CANCELLED"}
        self.report({"INFO"}, "Nodo aggiunto alla Scrivania: collegagli la musica")
        return {"FINISHED"}


def property_node(tree, id_data, path, index, value):
    """A Proprietà node that moves ``path`` of ``id_data`` (item ``index``, -1 = all of it)."""
    from . import drive_targets, node_tree
    owner, embedded = drive_targets.owner_of(id_data)
    if owner is None:
        return None
    now = id_data.path_resolve(path)
    size = len(now) if hasattr(now, "__len__") else 0
    kind = "BOOLEAN" if isinstance(now, bool) else "INT" if isinstance(now, int) else "FLOAT"
    node = tree.nodes.new(node_tree.DRIVE)
    node.kind = "prop"
    node["gp2m_prop_owner"] = owner
    node["gp2m_prop_embedded"] = embedded
    node["gp2m_prop_type"] = kind
    if size:
        node["gp2m_prop_indexes"] = [index] if index >= 0 else list(range(size))
    node.prop = path
    node.low = 0.0
    node.high = 1.0 if kind == "BOOLEAN" or abs(value) < 1e-6 else value
    xs = [n.location.x + n.width for n in tree.nodes if n != node]
    node.location = (max(xs, default=0.0) + 60.0,
                     min((n.location.y for n in tree.nodes if n != node
                          and n.bl_idname == node_tree.DRIVE), default=200.0) - 200.0)
    return node


class GP2M_MT_follow_music(bpy.types.Menu):
    bl_idname = "GP2M_MT_follow_music"
    bl_label = "Segui la musica"

    def draw(self, context):
        layout = self.layout
        from . import node_tree
        for tree in bpy.data.node_groups:
            if tree.bl_idname == node_tree.TREE and tree.composition is not None:
                layout.operator(GP2M_OT_follow_node.bl_idname, icon="NODETREE",
                                text=f"Nuovo nodo in {tree.name}").tree = tree.name
        found = pilots()
        if not found:
            layout.label(text="Nessun Pilota: aggiungine uno sulla Scrivania", icon="INFO")
            return
        layout.separator()
        row = layout.row()
        for target, names in found:
            col = row.column()
            col.label(text=target.name, icon="DRIVER")
            for key in names:
                op = col.operator(GP2M_OT_follow_music.bl_idname, text=key)
                op.target, op.channel = target.name, key


def _button_menu(self, context):
    _last_button[0] = None
    found = _button(context)
    _last_button[0] = found
    if found is None:
        return
    self.layout.separator()
    self.layout.menu(GP2M_MT_follow_music.bl_idname, icon="SOUND")


classes = (GP2M_OT_follow_music, GP2M_OT_follow_node, GP2M_MT_follow_music)


# --- During Play ----------------------------------------------------------------------------

def _playing():
    return any(screen.is_animation_playing for screen in bpy.data.screens)


def on_frame_change(scene, _depsgraph=None):
    frame = scene.frame_current
    last = _last_frame.get(scene.name)
    _last_frame[scene.name] = frame
    if last is None or frame <= last or frame - last > 10 or not _hits or not _playing():
        return
    for comp_name, heard in list(_hits.items()):
        comp = bpy.data.objects.get(comp_name)
        if comp is None:
            _hits.pop(comp_name, None)
            continue
        for h in heard:
            t0 = (last - h["start"]) / h["fps"]
            t1 = (frame - h["start"]) / h["fps"]
            if t1 < 0 or t0 > h["seconds"]:
                continue
            new = [n for n in h["notes"] if t0 < n[0] <= t1]
            for start, pitch, vel in new:
                emit("doodle.nota", scene=scene, composition=comp, pilot=h["pilot"],
                     pitch=pitch, velocity=vel, seconds=start)
            if new:
                emit("doodle.colpo", scene=scene, composition=comp, pilot=h["pilot"])
            bar = 4 * 60.0 / max(h["bpm"], 1e-6)
            if math.floor(t1 / bar) != math.floor(t0 / bar):
                emit("doodle.battuta", scene=scene, composition=comp, pilot=h["pilot"],
                     bar=int(math.floor(t1 / bar)) + 1)


def register():
    if on_frame_change not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(on_frame_change)
    menu = getattr(bpy.types, "UI_MT_button_context_menu", None)
    if menu is not None:
        menu.append(_button_menu)


def unregister():
    menu = getattr(bpy.types, "UI_MT_button_context_menu", None)
    if menu is not None:
        menu.remove(_button_menu)
    if on_frame_change in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(on_frame_change)
    _hits.clear()
    _last_frame.clear()
