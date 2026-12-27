# SPDX-License-Identifier: GPL-3.0-or-later
"""The numbers of a Blender file that a node of the Scrivania can move.

A node of :data:`KINDS` has something to look into (an object, a light, a material, the
compositor), an ``item`` of it (a modifier, an effect, a node) and a ``prop`` (its number),
both chosen by name. :func:`items` and :func:`choices` list them, :func:`resolve` turns the
choice into a :class:`Target`: who carries the animation, and the path of the number.
"""

from typing import NamedTuple

import bpy

# kind -> (name, icon)
KINDS = {"light": ("Luce", "LIGHT"), "material": ("Materiale", "MATERIAL"),
         "geonodes": ("Geometry Nodes", "GEOMETRY_NODES"),
         "modifier": ("Modificatore", "MODIFIER"),
         "gpfx": ("Effetto Grease Pencil", "SHADERFX"),
         "compositor": ("Compositor", "NODE_COMPOSITING"),
         "object": ("Oggetto", "OBJECT_DATA"),
         "prop": ("Proprietà", "RNA")}
ON_OBJECT = ("geonodes", "modifier", "gpfx", "object")
HAS_ITEMS = ("material", "geonodes", "modifier", "gpfx", "compositor")
NUMBERS = ("FLOAT", "INT", "BOOLEAN")
# Switches of the interface, not of the picture.
SKIP = {"show_expanded", "show_in_editmode", "show_on_cage", "is_active", "use_pin_to_last",
        "is_override_data", "use_apply_on_spline", "execution_time", "persistent_uid",
        "show_group_selector", "show_manage_panel", "use_nodes"}
OBJECT_PROPS = ("location", "rotation_euler", "scale", "hide_viewport", "hide_render", "color")
AXES, COLOURS = "XYZW", "RGBA"


class Target(NamedTuple):
    owner: object  # the datablock (a Material, not its node tree)
    embedded: bool  # the animation is on ``owner.node_tree``
    path: str
    indexes: tuple  # items of an array the curve goes on, () for a single number
    type: str  # FLOAT, INT or BOOLEAN

    @property
    def animated(self):
        return self.owner.node_tree if self.embedded else self.owner


def _parts(label, rna):
    """``[(label, indexes)]`` of a property: itself, and for an array each of its numbers."""
    if not getattr(rna, "is_array", False) or rna.array_length == 0:
        return [(label, ())]
    size = rna.array_length
    colour = rna.subtype in ("COLOR", "COLOR_GAMMA")
    letters = COLOURS if colour else AXES
    whole = tuple(range(3 if colour else size))  # all of a colour leaves its alpha alone
    out = [(label, whole)]
    if size <= 4:
        out += [(f"{label} {letters[i]}", (i,)) for i in range(size)]
    return out


def _add(out, label, owner, embedded, holder, prop):
    """Put the number ``holder.prop`` in ``out`` (``{label: Target}``)."""
    rna = holder.bl_rna.properties.get(prop)
    if rna is None or rna.type not in NUMBERS or not rna.is_animatable or rna.is_readonly:
        return
    try:
        path = holder.path_from_id(prop)
    except (ValueError, AttributeError):
        return
    for name, indexes in _parts(label, rna):
        unique, n = name, 2
        while unique in out:  # two inputs with the same name (Gain: a factor and a colour)
            unique, n = f"{name} ({n})", n + 1
        out[unique] = Target(owner, embedded, path, indexes, rna.type)


def _settings(out, owner, holder, names=None):
    for rna in holder.bl_rna.properties:
        if rna.identifier in SKIP or rna.is_hidden or rna.identifier.startswith("bl_"):
            continue
        if names is None or rna.identifier in names:
            _add(out, rna.name or rna.identifier, owner, False, holder, rna.identifier)


def _sockets(out, owner, embedded, node):
    """The numbers of a node: its inputs with no wire, and the ones of Value and RGB."""
    for sock in node.inputs:
        if sock.enabled and not sock.is_linked and hasattr(sock, "default_value"):
            _add(out, sock.name, owner, embedded, sock, "default_value")
    if node.bl_idname in ("ShaderNodeValue", "ShaderNodeRGB", "CompositorNodeRGB"):
        _add(out, node.outputs[0].name, owner, embedded, node.outputs[0], "default_value")


def _group_inputs(out, owner, group, holder, old_style=False):
    """The inputs of a node group on a modifier or on a compositor effect."""
    table = getattr(getattr(holder, "properties", None), "inputs", None)
    for item in group.interface.items_tree:
        if getattr(item, "in_out", "") != "INPUT":
            continue
        slot = getattr(table, item.identifier, None) if table is not None else None
        if slot is not None and hasattr(slot, "value"):
            _add(out, item.name, owner, False, slot, "value")
        elif old_style and table is None and item.identifier in holder.keys():  # Blender 5.2: mod["Socket_1"]
            value = holder[item.identifier]
            if isinstance(value, (bool, int, float)):
                kind = "BOOLEAN" if isinstance(value, bool) else \
                    "INT" if isinstance(value, int) else "FLOAT"
                path = f'{holder.path_from_id()}["{item.identifier}"]'
                out.setdefault(item.name, Target(owner, False, path, (), kind))


def _tree_nodes(tree):
    return [n for n in tree.nodes if n.bl_idname not in ("NodeFrame", "NodeReroute")]


def _node_name(node):
    return node.label or node.name


def _compositor_groups(scene):
    """``[(name, effect or None, node group)]`` of the compositor of the scene."""
    effects = getattr(scene, "compositor_effects", None)  # Blender 5.3
    if effects is not None:
        return [(e.name, e, e.node_group) for e in effects if e.node_group is not None]
    group = getattr(scene, "compositing_node_group", None)
    return [(group.name, None, group)] if group is not None else []


def _things(node, scene):
    """``{item name: function that fills {label: Target}}``."""
    kind, out = node.kind, {}
    if kind in ON_OBJECT and node.object is None:
        return out
    if kind == "geonodes":
        for mod in node.object.modifiers:
            if mod.type == "NODES" and mod.node_group is not None:
                out[mod.name] = lambda found, m=mod: _group_inputs(found, node.object, m.node_group,
                                                                   m, True)
    elif kind == "modifier":
        for mod in node.object.modifiers:
            out[mod.name] = lambda found, m=mod: _settings(found, node.object, m)
    elif kind == "gpfx":
        for fx in node.object.shader_effects:
            out[fx.name] = lambda found, f=fx: _settings(found, node.object, f)
    elif kind == "object":
        out[""] = lambda found: _settings(found, node.object, node.object, OBJECT_PROPS)
    elif kind == "light" and node.light is not None:
        out[""] = lambda found: _settings(found, node.light.data, node.light.data)
    elif kind == "material" and node.material is not None \
            and node.material.node_tree is not None:
        for n in _tree_nodes(node.material.node_tree):
            out[_node_name(n)] = lambda found, x=n: _sockets(found, node.material, True, x)
    elif kind == "compositor" and scene is not None:
        for name, effect, group in _compositor_groups(scene):
            if effect is not None:
                out[name] = lambda found, e=effect, g=group: _group_inputs(found, scene, g, e)
            if group.library is not None or not group.is_editable:
                continue  # an effect of an asset library: only what it shows
            for n in _tree_nodes(group):
                out[f"{name} › {_node_name(n)}"] = \
                    lambda found, g=group, x=n: _sockets(found, g, False, x)
    return out


def choices(node, scene, item=None):
    """``{label: Target}`` of the numbers of the item the node has chosen."""
    found = {}
    fill = _things(node, scene).get(node.item if item is None else item)
    if fill is not None:
        fill(found)
    return found


def items(node, scene):
    """The names of the items that have a number to move."""
    return [name for name in _things(node, scene) if choices(node, scene, name)]


def current(target):
    """The values the target has now, one for each index (one alone for a single number)."""
    value = target.animated.path_resolve(target.path)
    if target.indexes:
        return [float(value[i]) for i in target.indexes]
    return [float(value)]


def assign(target, values):
    animated = target.animated
    if target.path.endswith('"]'):  # a custom property
        head, _sep, key = target.path.rpartition("[")
        holder = animated.path_resolve(head) if head else animated
        key = key[1:-2]
        if target.indexes:
            for i, v in zip(target.indexes, values):
                holder[key][i] = v
        else:
            holder[key] = type(holder[key])(values[0])
        return
    head, _sep, prop = target.path.rpartition(".")
    holder = animated.path_resolve(head) if head else animated
    if target.indexes:
        array = getattr(holder, prop)
        for i, v in zip(target.indexes, values):
            array[i] = v
    else:
        setattr(holder, prop, {"BOOLEAN": lambda v: v >= 0.5, "INT": round}
                .get(target.type, float)(values[0]))


def owner_of(id_data):
    """``(datablock, embedded)`` of what an interface button belongs to: the node tree of a
    material is not a datablock of its own."""
    if isinstance(id_data, bpy.types.NodeTree) and id_data.is_embedded_data:
        for group in (bpy.data.materials, bpy.data.worlds, bpy.data.lights):
            for owner in group:
                if owner.node_tree == id_data:
                    return owner, True
        return None, False
    return id_data, False
