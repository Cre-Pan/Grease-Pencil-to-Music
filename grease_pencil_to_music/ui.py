# SPDX-License-Identifier: GPL-3.0-or-later
"""User interface.

* Properties editor: Object Data (board, reading, layers, instruments),
  Material (instrument, sample, effects), Output (export), Scene (listening).
* File > Import / Export menus.
* 3D View sidebar "Musica": a compact panel for drawing time.
* Shift+A > Doodle Music.
"""

import bpy

from . import (beat, board, compat, engine, families, help, live, music, operators, prefs, props,
               reader, updater, voice)
from .icons import composition_icon, family_icon, icon, icon_kwargs, instrument_icon
from .operators import active_composition


# --- Instruments menus: sections of families, each family a submenu ----------------------

def _instrument_button(layout, context, ident, target, text=None, kwargs=None):
    """Add the instrument to the layer, or (with a target) change the instrument."""
    from . import synth
    inst = synth.INSTRUMENT_BY_ID.get(ident)
    if inst is None:
        return
    given = kwargs
    if target is None:
        kwargs = {}  # only the categories have icons
        material, layer = None, getattr(context, "gp2m_layer", None)
    else:
        _comp, index, material, layer = target
        current = material.gp2m_instrument if material is not None else None
        kwargs = {"icon": "CHECKMARK"} if ident == current else {}
    if given is not None:
        kwargs = given
    text = inst.label if text is None else text
    if material is None:  # adding, or a layer without instruments: add one
        op = layout.operator("gp2m.add_instrument", text=text, **kwargs)
        op.instrument = ident
        op.layer = layer.name if layer is not None else ""
    else:
        op = layout.operator("gp2m.set_instrument", text=text, **kwargs)
        op.instrument = ident
        op.index = index


def _group_buttons(layout, context, family, target):
    """The instruments of a family, group by group: similar instruments together under
    their heading, a line between two groups (one group alone needs neither)."""
    grouped = families.groups(family)
    for index, (heading, idents) in enumerate(grouped):
        if len(grouped) > 1:
            if index:
                layout.separator(type="LINE")
            layout.label(text=heading)
        for ident in idents:
            _instrument_button(layout, context, ident, target)


def _family_buttons(layout, context, family, change):
    """The instruments of a family, in groups (see families.py)."""
    target = None
    if change:
        target = _change_target(context)
        if target[0] is None:
            return
    _group_buttons(layout, context, family, target)


def _family_menu_id(family, change):
    return f"GP2M_MT_{'change' if change else 'add'}_family_{family.key.lower()}"


def _family_menu(family, change):
    def draw(self, context):
        _family_buttons(self.layout.column(), context, family, change)
    menu_id = _family_menu_id(family, change)
    return type(menu_id, (bpy.types.Menu,), {"bl_idname": menu_id, "bl_label": family.title,
                                             "draw": draw})


CHANGE_FAMILY_MENUS = tuple(_family_menu(f, True) for f in families.ALL)


def _draw_sections(layout, context, change):
    """One column per section (melodic, percussion, own sounds), one button per category:
    a category gives its first instrument (or keeps the one in use); the instrument itself
    is chosen in the second dropdown, beside the category."""
    target = None
    current = None
    if change:
        target = _change_target(context)
        if target[0] is None:
            return
        material = target[2]
        current = material.gp2m_instrument if material is not None else None
    mine = families.family_of(current) if current else None
    comp = active_composition(context)
    if not change and comp is not None and beat.is_beat(comp.gp2m):
        _draw_rhythm_window(layout, context)  # the rhythm board: a percussion per lane
        return
    row = layout.row()
    for title, section in families.SECTIONS:
        col = row.column()
        col.label(text=title)
        for family in section:
            idents = families.idents(family)
            if not idents:
                continue
            if family.key in families.LINE_BEFORE:
                col.separator(type="LINE")
            if family is mine:  # keeps its own icon (a check mark read as a "v")
                _instrument_button(col, context, current, target, text=family.title,
                                   kwargs=icon_kwargs(*family_icon(family)))
            else:
                _instrument_button(col, context, idents[0], target, text=family.title,
                                   kwargs=icon_kwargs(*family_icon(family)))


RHYTHM_COLUMNS = 5  # families side by side in the window of the percussions


def _draw_rhythm_window(layout, context):
    """Every percussion in one window, in groups (acoustic kit, jazz brushes, electronic,
    tuned, drums, cymbals...): one column per group, every instrument a button (the mouse
    resting on it plays it)."""
    groups = [(family, idents) for family, idents in families.rhythm_idents() if idents]
    for start in range(0, len(groups), RHYTHM_COLUMNS):
        row = layout.row()
        for family, _idents in groups[start:start + RHYTHM_COLUMNS]:
            col = row.column(align=False)
            col.label(text=family.title, **icon_kwargs(*family_icon(family)))
            for index, (_heading, idents) in enumerate(families.groups(family)):
                if index:  # a thin line between two groups of similar percussions
                    col.separator(type="LINE")
                for ident in idents:
                    _instrument_button(col, context, ident, None)
        if start + RHYTHM_COLUMNS < len(groups):
            layout.separator(type="LINE")


class GP2M_MT_add_instrument(bpy.types.Menu):
    """Aggiungi uno strumento al livello"""

    # The layer comes from the context ("gp2m_layer").

    bl_idname = "GP2M_MT_add_instrument"
    bl_label = "Aggiungi strumento"

    def draw(self, context):
        _draw_sections(self.layout, context, change=False)


class GP2M_MT_change_instrument(bpy.types.Menu):
    """Cambia lo strumento del livello: i tratti restano e suonano con quello nuovo"""

    # The layer (or the instrument slot) comes from the context.

    bl_idname = "GP2M_MT_change_instrument"
    bl_label = "Cambia strumento"

    def draw(self, context):
        _draw_sections(self.layout, context, change=True)


class GP2M_MT_instrument_category(bpy.types.Menu):
    """Scegli la famiglia di strumenti: l'altro menu sceglie lo strumento della famiglia"""

    # Choosing a category gives its first instrument (the one in use if it is already
    # there); the instrument is chosen in the menu beside it.

    bl_idname = "GP2M_MT_instrument_category"
    bl_label = "Categoria"

    def draw(self, context):
        _draw_sections(self.layout, context, change=True)


def draw_instrument_pickers(layout, material, label=True, icon_only=False):
    """Two dropdowns: the category, then the instrument of that category."""
    from . import synth
    ident = material.gp2m_instrument
    family = families.family_of(ident)
    row = layout.row(align=False)
    row.context_pointer_set("gp2m_material", material)
    if icon_only:
        row.menu(GP2M_MT_instrument_category.bl_idname, text="",
                 **icon_kwargs(*instrument_icon(ident)))
    else:
        row.menu(GP2M_MT_instrument_category.bl_idname,
                 text=family.title if family is not None else "Categoria",
                 **icon_kwargs(*(family_icon(family) if family is not None else ("SOUND", 0))))
    inst = synth.INSTRUMENT_BY_ID.get(ident)
    text = board.material_label(material) if label else (inst.label if inst else ident)
    if family is not None:
        row.menu(_family_menu_id(family, True), text=text)
    else:
        row.menu(GP2M_MT_change_instrument.bl_idname, text=text)
    return row


# --- Layer list, like Blender's Grease Pencil layers ---------------------------------------

def layer_instrument_slot(comp, layer_name):
    """Slot of the instrument the note icon changes: the active one if it belongs to
    the layer, otherwise the first instrument of the layer (None if it has none)."""
    own = board.layer_instruments(comp, layer_name)
    if not own:
        return None
    for index, _material in own:
        if index == comp.active_material_index:
            return index
    return own[0][0]


def _change_target(context):
    """(composition, slot index, material, layer) the change-instrument menus act on."""
    comp = active_composition(context)
    if comp is None:
        return None, None, None, None
    chosen = getattr(context, "gp2m_material", None)
    layer = getattr(context, "gp2m_layer", None)
    if chosen is not None:
        index = next((i for i, slot in enumerate(comp.material_slots)
                      if slot.material == chosen), None)
    elif layer is not None:
        index = layer_instrument_slot(comp, layer.name)
    else:
        index = comp.active_material_index
    material = (comp.material_slots[index].material
                if index is not None and 0 <= index < len(comp.material_slots) else None)
    return comp, index, material, layer


class GP2M_MT_layer_specials(bpy.types.Menu):
    """Copia e incolla, duplica, mostra, blocca, unisci e raggruppa i livelli"""

    # Like Blender's layer specials menu (the board layers are never touched).

    bl_idname = "GP2M_MT_layer_specials"
    bl_label = "Livelli e gruppi"

    def draw(self, context):
        layout = self.layout
        comp = active_composition(context)
        layout.operator("gp2m.copy_layer_settings", icon="COPYDOWN")
        layout.operator("gp2m.paste_layer_settings", icon="PASTEDOWN")
        layout.operator("gp2m.paste_layer_settings", text="Incolla in tutti i livelli",
                        icon="PASTEDOWN").every = True
        layout.separator()
        layout.operator("gp2m.duplicate_layer", icon="DUPLICATE")
        layout.operator("gp2m.duplicate_layer",
                        text="Duplica con keyframe vuoti").empty_keyframes = True
        layout.separator()
        layout.operator("gp2m.layers_reveal", icon="HIDE_OFF")
        layout.operator("gp2m.layers_hide_others", icon="HIDE_ON")
        layout.separator()
        layout.operator("gp2m.layers_lock", text="Blocca tutti", icon="LOCKED").lock = True
        layout.operator("gp2m.layers_lock", text="Sblocca tutti", icon="UNLOCKED").lock = False
        if comp is not None:
            layout.separator()
            layout.prop(comp.data, "use_autolock_layers", text="Blocca i livelli inattivi")
            layer = comp.data.layers.active
            if layer is not None and not board.is_board_layer(layer):
                layout.prop(layer, "ignore_locked_materials",
                            text="Ignora il blocco dei materiali")
        layout.separator()
        layout.operator("gp2m.merge_layer", text="Unisci sotto").mode = "ACTIVE"
        layout.operator("gp2m.merge_layer", text="Unisci gruppo").mode = "GROUP"
        layout.separator()
        layout.operator("gp2m.add_group", icon="NEWFOLDER")
        layout.menu("GP2M_MT_move_to_group", icon="FILE_FOLDER")
        layout.operator("gp2m.ungroup", icon="X")


class GP2M_MT_move_to_group(bpy.types.Menu):
    bl_idname = "GP2M_MT_move_to_group"
    bl_label = "Sposta nel gruppo"

    def draw(self, context):
        layout = self.layout
        comp = active_composition(context)
        if comp is None:
            return
        gp = comp.data
        layer = gp.layers.active
        current = layer.parent_group.name if layer is not None and layer.parent_group else ""
        groups = [node for node, _depth in board.user_tree(gp) if board.is_group(node)]
        for group in groups:
            row = layout.row()
            row.enabled = group.name != current
            row.operator("gp2m.move_to_group", text=group.name,
                         icon="FILE_FOLDER").group = group.name
        if groups:
            layout.separator()
        row = layout.row()
        row.enabled = bool(current)
        row.operator("gp2m.move_to_group", text="Fuori dal gruppo",
                     icon="PANEL_CLOSE").group = ""


def _solo_prop(layout, item):
    solo_icon = icon("solo_on" if item.solo else "solo_off")
    if solo_icon:
        layout.prop(item, "solo", text="", emboss=False, icon_value=solo_icon)
    else:
        layout.prop(item, "solo", text="", emboss=False,
                    icon="SOLO_ON" if item.solo else "SOLO_OFF")


def mute_icon(muted):
    """Blender's speaker icons: MUTE_IPO_ON while the sound is on, MUTE_IPO_OFF when muted."""
    return "MUTE_IPO_OFF" if muted else "MUTE_IPO_ON"


def _audio_prop(layout, gp, item):
    """Audio on/off (the inverse of mute): shown off and greyed while another
    layer or group is in Solo."""
    silent = props.layer_silent(gp, item.name)
    sub = layout.row(align=False)
    sub.active = item.mute or not silent
    sub.prop(item, "mute", text="", emboss=False, invert_checkbox=True,
             icon=mute_icon(item.mute or silent))


INDENT_ICONS = 2  # empty icons per level: the rows inside a group make a staircase


def _indent(layout, depth):
    for _ in range(depth * INDENT_ICONS):
        layout.label(text="", icon="BLANK1")


def _eye_and_lock(layout, node, item):
    """First on the left, so they line up on every row whatever the depth. The eye
    goes through the settings: a group and its layers hide together."""
    icons = layout.row(align=False)
    icons.emboss = "NONE"
    icons.prop(item, "hidden", text="", emboss=False,
               icon="HIDE_ON" if node.hide else "HIDE_OFF")
    icons.prop(node, "lock", text="", emboss=False)


def group_icon(item):
    """The Grease Pencil group icon in the group's color (the color of its clip in the
    Sequencer); gray or no color: the plain one."""
    color = item.color if item is not None else "NONE"
    if color in props.GROUP_ICON_COLORS:
        return "LAYERGROUP_" + color
    return "GREASEPENCIL_LAYER_GROUP"


class GP2M_UL_layers(bpy.types.UIList):
    """The layers and groups of the composition, top first, like Blender's own
    layer tree: eye, lock, then (indented) arrow, icon, name, then audio on/off and Solo."""

    bl_idname = "GP2M_UL_layers"

    def draw_item(self, context, layout, data, item, _icon, _active_data, _active_prop,
                  _index=0, _flt_flag=0):
        gp = data
        if item.is_group:
            GP2M_UL_layers._draw_group(layout, gp, item)
            return
        layer = gp.layers.get(item.name)
        if layer is None:
            layout.label(text=item.name, icon="ERROR")
            return
        row = layout.row(align=False)
        _eye_and_lock(row, layer, item)
        _indent(row, len(board.ancestors(layer)))
        row.label(text="", icon="OUTLINER_DATA_GP_LAYER")
        name = row.row(align=False)
        name.active = not board.is_hidden(layer) and not props.layer_silent(gp, item.name)
        name.prop(layer, "name", text="", emboss=False)
        right = row.row(align=False)
        right.prop(item, "color", text="", icon_only=True, emboss=False)
        _audio_prop(right, gp, item)
        _solo_prop(right, item)

    @staticmethod
    def _draw_group(layout, gp, item):
        group = gp.layer_groups.get(item.name)
        if group is None:
            layout.label(text=item.name, icon="ERROR")
            return
        row = layout.row(align=False)
        _eye_and_lock(row, group, item)
        _indent(row, len(board.ancestors(group)))
        row.prop(group, "is_expanded", text="", emboss=False,
                 icon="DOWNARROW_HLT" if group.is_expanded else "RIGHTARROW")
        row.label(text="", icon=group_icon(item))
        name = row.row(align=False)
        name.active = not group.hide and not props.layer_silent(gp, item.name)
        name.prop(group, "name", text="", emboss=False)
        right = row.row(align=False)
        right.prop(item, "color", text="", icon_only=True, emboss=False)
        _audio_prop(right, gp, item)
        _solo_prop(right, item)

    def filter_items(self, _context, data, propname):
        """Tree order, children of closed groups hidden.

        The order is always a permutation of all the items, also while the
        settings lag behind the layers (a layer just duplicated or deleted in
        Blender's own list): an order with gaps makes Blender crash."""
        items = getattr(data, propname)
        rows = board.user_tree(data)
        position = {}
        folded = set()
        for index, (node, _depth) in enumerate(rows):
            position[node.name] = index
            if any(not group.is_expanded for group in board.ancestors(node)):
                folded.add(node.name)
        needle = getattr(self, "filter_name", "").lower().strip("*")
        invert = getattr(self, "use_filter_invert", False)
        flags = []
        keys = []
        for index, item in enumerate(items):
            visible = item.name in position
            if visible and needle:
                visible = (needle in item.name.lower()) != invert
            elif visible:
                visible = item.name not in folded
            flags.append(self.bitflag_filter_item if visible else 0)
            keys.append((position.get(item.name, len(rows)), index))
        order = [0] * len(keys)
        for rank, (_key, index) in enumerate(sorted(keys)):
            order[index] = rank
        return flags, order


def _instrument_row(layout, comp, layer_name, index, material, active):
    row = layout.row(align=False)  # the color box stands apart from the name
    swatch = row.row()
    swatch.ui_units_x = 1.0
    swatch.prop(material.grease_pencil, "color", text="")
    sub = draw_instrument_pickers(row, material, icon_only=True)
    op = sub.operator("gp2m.use_instrument", text="", icon="GREASEPENCIL", depress=active)
    op.layer = layer_name
    op.index = index
    volume = row.row(align=False)
    volume.ui_units_x = 3.5
    volume.prop(material, "gp2m_volume", text="", slider=True)
    icons = row.row(align=False)
    icons.prop(material.grease_pencil, "hide", text="", emboss=False)
    icons.operator("gp2m.remove_instrument", text="", icon="X", emboss=False).index = index


def active_layer(context):
    """``(composition, active user layer, its settings)``; None for what is missing."""
    comp = active_composition(context)
    if comp is None:
        return None, None, None
    layer = comp.data.layers.active
    if layer is None or board.is_board_layer(layer):
        return comp, None, None
    return comp, layer, props.find_layer_settings(comp.data, layer.name)


def draw_layer_list(layout, comp):
    """Layer list like Blender's (top first), then the choice of what the panels under it
    show: the active instrument, the active layer, or the mixer."""
    gp = comp.data
    rows = max(4, min(10, len(gp.gp2m_layers)))
    row = layout.row()
    row.template_list("GP2M_UL_layers", "", gp, "gp2m_layers", gp, "gp2m_layer_index",
                      rows=rows, sort_lock=True)
    col = row.column(align=False)
    col.operator("gp2m.add_layer", text="", icon="ADD")
    col.operator("gp2m.add_group", text="", icon="NEWFOLDER")
    col.operator("gp2m.remove_layer", text="", icon="REMOVE")
    col.separator()
    col.menu("GP2M_MT_layer_specials", text="", icon="DOWNARROW_HLT")
    col.separator()
    col.operator("gp2m.move_layer", text="", icon="TRIA_UP").direction = "UP"
    col.operator("gp2m.move_layer", text="", icon="TRIA_DOWN").direction = "DOWN"

    layer = gp.layers.active
    if layer is None or board.is_board_layer(layer):
        return
    wm = bpy.context.window_manager
    if wm is not None and hasattr(wm, "gp2m_scope"):
        layout.row().prop(wm, "gp2m_scope", expand=True)


def current_scope(context):
    """What the panels under the layer list show: INSTRUMENT, LAYER or MIXER."""
    wm = getattr(context, "window_manager", None)
    return getattr(wm, "gp2m_scope", "INSTRUMENT") if wm is not None else "INSTRUMENT"


def draw_layer_mix(layout, gp, layer, settings):
    """Mixer → Livello: volume, pan, the clip in the Sequencer, Solo and audio."""
    col = _split(layout)
    col.prop(layer, "opacity", text="Volume", slider=True)
    if settings is None:
        return
    col.prop(settings, "pan_percent", slider=True)
    _clip_mix_props(col, settings)
    _listen_row(col, settings)
    if settings.solo_saved_opacity >= 0.0:
        col.label(text="Attenuato dal Solo di un altro livello", icon="INFO")


def _listen_row(col, item):
    """Solo and Muto as two buttons, with the icons of the layer list."""
    row = _labelled(col, "Ascolto")
    solo_icon = icon("solo_on" if item.solo else "solo_off")
    if solo_icon:
        row.prop(item, "solo", toggle=True, icon_value=solo_icon)
    else:
        row.prop(item, "solo", toggle=True, icon="SOLO_ON" if item.solo else "SOLO_OFF")
    row.prop(item, "mute", text="Muto", toggle=True, icon=mute_icon(item.mute))


def layer_group_settings(comp, layer):
    """``(group, its settings)`` of the group the layer is in, or (None, None)."""
    group = getattr(layer, "parent_group", None) if layer is not None else None
    if group is None:
        return None, None
    return group, props.find_layer_settings(comp.data, group.name)


def draw_group_mix(layout, group, settings):
    """Mixer → Gruppo: the same controls for the group, applied to all its layers."""
    layout.label(text=group.name, icon=group_icon(settings))
    col = _split(layout)
    col.prop(settings, "clip_volume", text="Volume", slider=True)
    col.prop(settings, "pan_percent", slider=True)
    _listen_row(col, settings)


def active_instrument(context):
    """``(composition, layer, material)`` of the instrument the Strumento panels show:
    the active instrument if it belongs to the active layer, otherwise the layer's first."""
    comp, layer, _settings = active_layer(context)
    if layer is None:
        return comp, None, None
    index = layer_instrument_slot(comp, layer.name)
    if index is None or not 0 <= index < len(comp.material_slots):
        return comp, layer, None
    return comp, layer, comp.material_slots[index].material


def _clip_mix_props(col, settings):
    """Volume and pan of the layer's clip in the Sequencer (the same values)."""
    if settings is None:
        return
    col.prop(settings, "clip_volume", slider=True)


def draw_lane_instruments(layout, comp, settings):
    """Rhythm board: one row per lane, from the top, with its percussion ("Vuota" until
    one is added)."""
    s = comp.gp2m
    col = layout.column()
    count = beat.lane_count(s)
    for lane in reversed(range(count)):
        if lane >= len(s.lane_drums):
            continue
        item = s.lane_drums[lane]
        empty = beat.is_empty(item.drum)
        row = col.row(align=False)
        split = row.split(factor=0.3, align=False)
        split.label(text=f"Corsia {count - lane}")
        right = split.row(align=False)
        right.active = not empty
        if empty:
            right.prop(item, "drum", text="")
        else:
            right.prop(item, "drum", text="", **icon_kwargs(*instrument_icon(item.drum)))
        sub = right.row(align=False)
        sub.enabled = not empty
        sub.operator("gp2m.preview_lane", text="", icon="PLAY_SOUND").lane = lane
        sub.operator("gp2m.lane_drum", text="", icon="X", emboss=False).lane = lane
    ready = layout.row(align=False)
    kit = beat.kit_of(beat.lane_drums(s))
    ready.operator_menu_enum("gp2m.beat_kit", "kit", icon="FILE_REFRESH",
                             text=beat.KITS[kit][0] if kit else "Batteria")
    ready.operator_menu_enum("gp2m.beat_groove", "groove", text="Ritmi pronti", icon="PRESET")
    add = layout.row(align=False)
    if settings is not None:
        add.context_pointer_set("gp2m_layer", settings)
    add.menu("GP2M_MT_add_instrument", text="Aggiungi strumento", icon="SPEAKER")
    add.operator("gp2m.play_keyboard", text="Suona", icon="KEYTYPE_KEYFRAME_VEC")


def draw_layer_instruments(layout, comp, layer, settings):
    if beat.is_beat(comp.gp2m):
        draw_lane_instruments(layout, comp, settings)
        return
    col = layout.column()
    own = board.layer_instruments(comp, layer.name)
    for index, material in own:
        _instrument_row(col, comp, layer.name, index, material,
                        index == comp.active_material_index)
    if not own:
        col.label(text="Nessuno strumento", icon="INFO")
    add = layout.row(align=False)
    if settings is not None:
        add.context_pointer_set("gp2m_layer", settings)
    add.menu("GP2M_MT_add_instrument", text="Aggiungi strumento", icon="SPEAKER")
    if len(own) > 1:  # the stroke color can choose among them
        painting = prefs.get_prefs().map_vertex_color == "INSTRUMENT"
        add.operator("gp2m.paint_instruments", text="", icon="COLOR", depress=painting)
    loose = board.loose_instruments(comp)
    if loose:
        layout.label(text="Senza livello", icon="MATERIAL")
        col = layout.column()
        for index, material in loose:
            _instrument_row(col, comp, "", index, material,
                            index == comp.active_material_index)


def draw_layers_and_instruments(layout, comp, details=True):
    """The layer list and the active layer's instruments in one column (kept for
    callers outside the panels)."""
    draw_layer_list(layout, comp)
    layer = comp.data.layers.active
    if layer is not None and not board.is_board_layer(layer):
        settings = props.find_layer_settings(comp.data, layer.name)
        draw_layer_instruments(layout, comp, layer, settings)
        if details:
            draw_layer_details(layout, comp.data, layer)


# --- Settings of the active layer (sub-panels under the list) --------------------------------

def _split(layout):
    col = layout.column()
    col.use_property_split = True
    col.use_property_decorate = False
    return col


def draw_layer_reading(layout, s):
    col = _split(layout)
    col.prop(s, "mode")
    sub = col.column()
    if s.mode == "LEGATO":
        sub.prop(s, "glide")
    if s.mode in ("LEGATO", "OPTICAL_LEGATO"):
        sub.prop(s, "legato_gap")
        sub.prop(s, "legato_strength", slider=True)
    col.prop(s, "fill_mode")
    col.prop(s, "harmony")
    col.prop(s, "note_repeat")
    sub = col.column()
    sub.active = s.note_repeat
    sub.prop(s, "note_repeat_beats")
    sub.prop(s, "note_repeat_fade", slider=True)


def _unit_row(col, s, amount, unit, text):
    row = col.row(align=False)
    row.prop(s, amount, text=text)
    row.prop(s, unit, text="")


def draw_mod_array(layout, s):
    col = _split(layout)
    sub = col.column()
    count = sub.row(align=False)
    count.active = not s.array_fill
    count.prop(s, "array_count")
    sub.prop(s, "array_beats")
    col.prop(s, "array_fill")
    _unit_row(col, s, "array_pitch", "array_unit", "Sali di")
    col.prop(s, "array_decay", slider=True)


def draw_mod_mirror(layout, s):
    col = _split(layout)
    sub = col.column(heading="Specchia")
    sub.prop(s, "mirror_time")
    sub.prop(s, "mirror_pitch")
    sub.prop(s, "mirror_keep")
    sub = col.column()
    row = sub.row(align=False)
    row.active = s.mirror_time
    row.prop(s, "mirror_time_center", slider=True)
    row = sub.row(align=False)
    row.active = s.mirror_pitch
    row.prop(s, "mirror_pitch_center", slider=True)


def draw_mod_transpose(layout, s):
    col = _split(layout)
    _unit_row(col, s, "transpose_steps", "transpose_unit", "Di")


def draw_mod_fade(layout, s):
    col = _split(layout)
    col.row().prop(s, "fade_direction", expand=True)
    col.prop(s, "fade_scope")
    sub = col.column()
    sub.prop(s, "fade_length", slider=True)
    sub.prop(s, "fade_minimum", slider=True)


def draw_mod_noise(layout, s):
    col = _split(layout)
    sub = col.column()
    sub.prop(s, "noise_pitch")
    sub.prop(s, "noise_width", slider=True)
    sub.prop(s, "noise_time")
    sub = col.column()
    sub.prop(s, "noise_scale")
    sub.prop(s, "noise_seed")


AMOUNT = "Quantità"  # the first slider of every effect: how much of it is heard


def draw_fx_echo(layout, s):
    """Eco of a layer or of an instrument (the same controls)."""
    col = _split(layout)
    col.prop(s, "delay_mix", text=AMOUNT, slider=True)
    col.prop(s, "delay_beats", text="Tempo (battiti)")
    col.prop(s, "delay_feedback", slider=True)


def draw_fx_reverb(layout, s):
    col = _split(layout)
    col.prop(s, "reverb_mix", text=AMOUNT, slider=True)
    col.prop(s, "reverb_size", slider=True)


def draw_fx_lofi(layout, s):
    _split(layout).prop(s, "lofi", text=AMOUNT, slider=True)


def draw_fx_varispeed(layout, s):
    _split(layout).prop(s, "varispeed", text="Semitoni")


def draw_fx_vinyl(layout, s):
    col = _split(layout)
    col.prop(s, "vinyl_mode")
    sub = col.column()
    sub.prop(s, "vinyl_amount", slider=True)
    if s.vinyl_mode == "CYCLE":
        sub.prop(s, "vinyl_beats")
        sub.prop(s, "vinyl_every")


def draw_fx_repeat(layout, s):
    col = _split(layout).column()
    col.prop(s, "repeat_mix", text=AMOUNT, slider=True)
    col.prop(s, "repeat_beats")
    col.prop(s, "repeat_every")


def draw_fx_gate(layout, s):
    col = _split(layout)
    col.prop(s, "gate_shape")
    sub = col.column()
    sub.prop(s, "gate_depth", slider=True)
    sub.prop(s, "gate_beats")


def draw_fx_stereo(layout, s):
    col = _split(layout)
    col.prop(s, "stereo_width", slider=True)
    col.prop(s, "stereo_pan", slider=True)
    sub = col.column()
    sub.active = s.stereo_pan > 0
    sub.prop(s, "stereo_pan_beats")


def draw_fx_eq(layout, s):
    col = _split(layout)
    col.prop(s, "eq_low")
    col.prop(s, "eq_mid")
    col.prop(s, "eq_mid_hz")
    col.prop(s, "eq_high")


def draw_fx_comp(layout, s):
    col = _split(layout)
    col.prop(s, "comp_mix", text=AMOUNT, slider=True)
    col.prop(s, "comp_threshold")
    col.prop(s, "comp_ratio")
    col.prop(s, "comp_attack")
    col.prop(s, "comp_release")


def draw_fx_perform(layout, _s):
    """The live pad: the performance effects keyed while the composition plays."""
    col = layout.column()
    col.operator("gp2m.perform_fx", icon="REC")
    hint = col.row()
    hint.active = False
    hint.label(text="Tieni premuti 1-4 mentre suona; Esc per finire")


def draw_fx_distortion(layout, s):
    col = _split(layout)
    col.prop(s, "distortion_kind")
    sub = col.column()
    sub.prop(s, "distortion", slider=True)
    sub.prop(s, "distortion_tone", slider=True)


def draw_fx_modulation(layout, s):
    col = _split(layout)
    col.row().prop(s, "mod_kind", expand=True)
    sub = col.column()
    sub.prop(s, "mod_mix", text=AMOUNT, slider=True)
    sub.prop(s, "mod_rate")
    sub.prop(s, "mod_depth", slider=True)
    row = sub.row(align=False)
    row.active = s.mod_kind != "CHORUS"
    row.prop(s, "mod_feedback", slider=True)


def draw_fx_vocal(layout, s):
    col = _split(layout)
    col.prop(s, "vocal_kind")
    sub = col.column()
    sub.prop(s, "vocal_mix", text=AMOUNT, slider=True)
    row = sub.row(align=False)
    row.active = s.vocal_kind in ("TALK", "UNDERWATER")
    row.prop(s, "vocal_rate")
    sub.prop(s, "vocal_shift")


def draw_fx_pitch(layout, s):
    col = _split(layout).column()
    col.prop(s, "pitch_mix", text=AMOUNT, slider=True)
    col.prop(s, "pitch_shift")


def draw_fx_grain(layout, s):
    col = _split(layout).column(align=False)
    col.prop(s, "grain_mix", slider=True)
    col.prop(s, "grain_beats")
    col.prop(s, "grain_size")
    col.prop(s, "grain_pitch")
    col.prop(s, "grain_spray", slider=True)
    col.prop(s, "grain_feedback", slider=True)


def draw_fx_freeze(layout, s):
    col = _split(layout).column(align=False)
    col.prop(s, "freeze_mix", slider=True)
    col.prop(s, "freeze_beats")
    col.prop(s, "freeze_smear", slider=True)


def draw_fx_filter(layout, s):
    col = _split(layout)
    col.row().prop(s, "filter_type", expand=True)
    sub = col.column()
    sub.prop(s, "filter_mix", text=AMOUNT, slider=True)
    sub.prop(s, "filter_cutoff", slider=True)
    sub.prop(s, "filter_hz")
    sub.prop(s, "filter_resonance", slider=True)
    row = col.row(align=False)
    row.operator("gp2m.filter_pad", text="Pad XY", icon="MOUSE_MOVE")
    row.menu("GP2M_MT_filter_presets", text="Preset", icon="PRESET")


def draw_fx_canon(layout, s):
    col = _split(layout).column()
    col.prop(s, "canon_voices", text="Voci")
    col.prop(s, "canon_delay")
    col.prop(s, "canon_transpose")


# (key, label, parent key, draw, checkbox, help) of the sub-panels under the layer list,
# in the order they are shown. The modifiers are applied in this same order.
def layer_has_voice(comp, layer):
    """Whether one of the layer's instruments is the Voce (it then has a text to sing)."""
    return any(material.gp2m_instrument == voice.IDENT
               for _index, material in board.layer_instruments(comp, layer.name))


def draw_layer_voice(layout, s):
    col = _split(layout)
    col.row().prop(s, "voice_mode", expand=True)
    col.prop(s, "voice_text")
    col.prop(s, "voice_language")
    sub = col.column()
    sub.prop(s, "voice_female", slider=True)
    sub.prop(s, "voice_child", slider=True)
    if s.voice_mode == "SING":
        col.prop(s, "voice_vibrato")
    reason = voice.problem()  # never starts the engine while the panel is drawn
    if reason:
        box = layout.box()
        box.alert = True
        box.label(text="Motore della voce non disponibile: canta il Coro", icon="ERROR")
        box.label(text=reason[:120])


LAYER_PANELS = (
    ("instruments", "Strumenti", None, None, None, None),
    ("voice", "Voce", None, draw_layer_voice, None, "VOICE"),
    ("reading", "Lettura e armonia", None, draw_layer_reading, None, "READING"),
    ("mods", "Modificatori", None, None, None, "MODIFIERS"),
    ("mod_array", "Array", "mods", draw_mod_array, "use_array", None),
    ("mod_mirror", "Simmetria", "mods", draw_mod_mirror, "use_mirror", None),
    ("mod_transpose", "Trasponi", "mods", draw_mod_transpose, "use_transpose", None),
    ("mod_fade", "Fade", "mods", draw_mod_fade, "use_fade", None),
    ("mod_noise", "Noise", "mods", draw_mod_noise, "use_noise", None),
    ("fx", "Effetti", None, None, None, "EFFECTS"),
    # The effects in groups (the order is the one of the chain, see effects.apply_chain).
    ("fx_space", "Spazio", "fx", None, None, None),
    ("fx_echo", "Eco", "fx_space", draw_fx_echo, "use_echo", None),
    ("fx_reverb", "Riverbero", "fx_space", draw_fx_reverb, "use_reverb", None),
    ("fx_stereo", "Stereo", "fx_space", draw_fx_stereo, "use_stereo", None),
    ("fx_dynamics", "Dinamica", "fx", None, None, None),
    ("fx_eq", "EQ", "fx_dynamics", draw_fx_eq, "use_eq", None),
    ("fx_comp", "Compressore", "fx_dynamics", draw_fx_comp, "use_comp", None),
    ("fx_colour", "Colore", "fx", None, None, None),
    ("fx_lofi", "Lo-fi", "fx_colour", draw_fx_lofi, "use_lofi", None),
    ("fx_pitch", "Intonazione", "fx_colour", draw_fx_pitch, "use_pitch", None),
    ("fx_distortion", "Distorsione", "fx_colour", draw_fx_distortion, "use_distortion", None),
    ("fx_vocal", "Voce", "fx_colour", draw_fx_vocal, "use_vocal", None),
    ("fx_modulation", "Modulazione", "fx_colour", draw_fx_modulation, "use_modulation", None),
    ("fx_filter", "Filtro", "fx", draw_fx_filter, "use_filter", None),
    ("fx_clouds", "Nuvole", "fx", None, None, None),
    ("fx_grain", "Grani", "fx_clouds", draw_fx_grain, "use_grain", None),
    ("fx_freeze", "Freeze", "fx_clouds", draw_fx_freeze, "use_freeze", None),
    ("fx_rhythm", "Ritmo", "fx", None, None, None),
    ("fx_repeat", "Ripetitore", "fx_rhythm", draw_fx_repeat, "use_repeat", None),
    ("fx_gate", "Gate / Tremolo", "fx_rhythm", draw_fx_gate, "use_gate", None),
    ("fx_vinyl", "Stop disco", "fx_rhythm", draw_fx_vinyl, "use_vinyl", None),
    ("fx_varispeed", "Varispeed", "fx_rhythm", draw_fx_varispeed, "use_varispeed", None),
    ("fx_perform", "Dal vivo", "fx_rhythm", draw_fx_perform, None, None),
    ("fx_canon", "Canone", "fx", draw_fx_canon, "use_canon", None),
)


def _descendants(key):
    """The keys of the panels under ``key``, at any depth."""
    out = []
    for k, _l, parent, _d, _t, _h in LAYER_PANELS:
        if parent == key:
            out.append(k)
            out.extend(_descendants(k))
    return tuple(out)


# The modifier panels and the kind the Copia / Incolla / Applica buttons act on.
MOD_KINDS = {"mod_array": "ARRAY", "mod_mirror": "MIRROR", "mod_transpose": "TRANSPOSE",
             "mod_fade": "FADE", "mod_noise": "NOISE"}


def draw_mod_actions(layout, kind):
    """Copia, Incolla, Applica under the settings of a modifier (as in Blender's menu
    of a modifier)."""
    row = layout.row(align=False)
    row.operator("gp2m.mod_copy", text="Copia", icon="COPYDOWN").kind = kind
    row.operator("gp2m.mod_paste", text="Incolla", icon="PASTEDOWN").kind = kind
    row.operator("gp2m.mod_apply", text="Applica", icon="CHECKMARK").kind = kind


def _group_summary(layout, settings, keys):
    """The body of "Modificatori" / "Effetti": how many are on, or a hint."""
    on = [label for key, label, _p, _d, toggle, _h in LAYER_PANELS
          if key in keys and toggle and getattr(settings, toggle)]
    row = layout.row()
    row.active = bool(on)
    row.label(text=", ".join(on) if on else "Nessuno attivo")


def _layer_panel(base, prefix, layer_parent, key, label, parent, draw, toggle, help_key):
    idname = f"GP2M_PT_{prefix}_layer_{key}"
    parent_id = f"GP2M_PT_{prefix}_layer_{parent}" if parent else layer_parent
    children = tuple(k for k, _l, p, _d, _t, _h in LAYER_PANELS if p == key)

    scope = "INSTRUMENT" if key == "instruments" else "LAYER"

    def poll(cls, context):
        if parent is None and current_scope(context) != scope:
            return False
        comp, layer, settings = active_layer(context)
        if key == "voice" and (layer is None or not layer_has_voice(comp, layer)):
            return False
        return layer is not None and (key == "instruments" or settings is not None)

    def draw_header(self, context):
        _comp, _layer, settings = active_layer(context)
        self.layout.prop(settings, toggle, text="")

    def draw_header_preset(self, _context):
        help.button(self.layout, help_key)

    def draw_panel(self, context):
        comp, layer, settings = active_layer(context)
        if key == "instruments":
            draw_layer_instruments(self.layout, comp, layer, settings)
        elif children:
            _group_summary(self.layout, settings, _descendants(key))
            if key == "mods":
                self.layout.prop(comp.gp2m, "show_layer_mods")
        else:
            body = self.layout.column()
            body.active = getattr(settings, toggle) if toggle else True
            draw(body, settings)
            if key in MOD_KINDS:
                draw_mod_actions(self.layout, MOD_KINDS[key])

    attrs = {"bl_idname": idname, "bl_label": label, "bl_parent_id": parent_id,
             "bl_options": (set() if key in ("instruments", "voice", "reading")
                            else {"DEFAULT_CLOSED"}),
             "poll": classmethod(poll), "draw": draw_panel}
    if toggle:
        attrs["draw_header"] = draw_header
    if help_key:
        attrs["draw_header_preset"] = draw_header_preset
    return type(idname, (base, bpy.types.Panel), attrs)


def _scope_panel(base, prefix, layer_parent, key, label, scope, poll_extra, draw,
                 parent=None, header=None, closed=False):
    """A panel under the layer list for the Strumento or Mixer choice (the Livello ones
    come from LAYER_PANELS)."""
    idname = f"GP2M_PT_{prefix}_layer_{key}"
    parent_id = f"GP2M_PT_{prefix}_layer_{parent}" if parent else layer_parent

    def poll(cls, context):
        if parent is None and current_scope(context) != scope:
            return False
        return poll_extra(context)

    def draw_panel(self, context):
        draw(self.layout, context)

    attrs = {"bl_idname": idname, "bl_label": label, "bl_parent_id": parent_id,
             "bl_options": {"DEFAULT_CLOSED"} if closed else set(),
             "poll": classmethod(poll), "draw": draw_panel}
    if header is not None:
        attrs["draw_header"] = lambda self, context: header(self.layout, context)
    return type(idname, (base, bpy.types.Panel), attrs)


def _has_instrument(context):
    return active_instrument(context)[2] is not None


def _draw_active_instrument(layout, context):
    _comp, _layer, material = active_instrument(context)
    draw_instrument_details(layout, material)


def _draw_active_instrument_fx(layout, context):
    draw_instrument_fx_summary(layout, active_instrument(context)[2].gp2m_fx)


def _instrument_fx_scope_panels(base, prefix, layer_parent):
    panels = []
    for label, draw, _amount, gate in INSTRUMENT_FX:
        def header(layout, context, gate=gate):
            layout.prop(active_instrument(context)[2].gp2m_fx, gate, text="")

        def body(layout, context, draw=draw, gate=gate):
            fx = active_instrument(context)[2].gp2m_fx
            col = layout.column()
            col.active = getattr(fx, gate)
            draw(col, fx)
        panels.append(_scope_panel(base, prefix, layer_parent, f"ifx_{gate}", label,
                                   "INSTRUMENT", _has_instrument, body, parent="ifx",
                                   header=header, closed=True))
    return panels


def _has_layer(context):
    return active_layer(context)[1] is not None


def _draw_layer_mixer(layout, context):
    comp, layer, settings = active_layer(context)
    draw_layer_mix(layout, comp.data, layer, settings)


def _in_group(context):
    comp, layer, _settings = active_layer(context)
    return layer is not None and layer_group_settings(comp, layer)[1] is not None


def _draw_group_mixer(layout, context):
    comp, layer, _settings = active_layer(context)
    draw_group_mix(layout, *layer_group_settings(comp, layer))


def _layer_panels(base, prefix, layer_parent):
    """Every panel under the layer list, in order: Strumento (the instruments of the layer,
    the active one, its effects), Livello (LAYER_PANELS), Mixer (layer, group)."""
    layer = [_layer_panel(base, prefix, layer_parent, *spec) for spec in LAYER_PANELS]
    instrument = [
        _scope_panel(base, prefix, layer_parent, "instrument", "Strumento attivo",
                     "INSTRUMENT", _has_instrument, _draw_active_instrument),
        _scope_panel(base, prefix, layer_parent, "ifx", "Effetti dello strumento",
                     "INSTRUMENT", _has_instrument, _draw_active_instrument_fx, closed=True),
    ] + _instrument_fx_scope_panels(base, prefix, layer_parent)
    mixer = [
        _scope_panel(base, prefix, layer_parent, "mix_layer", "Livello", "MIXER",
                     _has_layer, _draw_layer_mixer),
        _scope_panel(base, prefix, layer_parent, "mix_group", "Gruppo", "MIXER",
                     _in_group, _draw_group_mixer),
    ]
    return tuple(layer[:1] + instrument + layer[1:] + mixer)


# --- Shared drawing ------------------------------------------------------------------------

def draw_status(layout, comp):
    st = engine.state(comp)
    if st.get("error"):
        box = layout.box()
        box.alert = True
        box.label(text="Errore nella generazione", icon="ERROR")
        compat.label_multiline(box, st["error"], max_lines=6)
    stats = st.get("stats")
    if stats:
        parts = [f"{stats['notes']} note", f"{stats['seconds'] * 1000:.0f} ms"]
        if stats.get("sections", 0) > 1:
            parts.append(f"{stats['sections']} sezioni · {engine.duration(comp):.1f} s")
        if stats.get("only_active"):
            parts.append("solo il livello attivo")
        row = layout.row()
        row.active = False
        row.label(text=" · ".join(parts), icon="SOUND")
        if stats.get("skipped"):
            layout.label(text=f"{stats['skipped']} parti saltate (vedi la console)",
                         icon="ERROR")
        if stats["multi_keyframes"]:
            box = layout.box()
            compat.label_multiline(box, "Viene letto solo il keyframe all'inizio della scena: "
                                   + ", ".join(stats["multi_keyframes"]), icon="INFO")
            box.prop(comp.gp2m, "use_sections")
    if reader.has_unsupported_stack(comp) and not comp.gp2m.use_modifiers:
        row = layout.row(align=False)
        row.label(text="I modificatori di Blender non cambiano il suono", icon="ERROR")
        row.prop(comp.gp2m, "use_modifiers", text="", icon="MODIFIER_ON")


def draw_actions(layout, comp):
    row = layout.row(align=False)
    row.prop(comp.gp2m, "auto_update", text="Auto", toggle=True, icon="FILE_REFRESH")
    sub = row.row(align=False)
    sub.active = comp.gp2m.auto_update and comp.gp2m.layer_channels
    sub.prop(comp.gp2m, "auto_active_layer", text="", toggle=True,
             icon="OUTLINER_DATA_GP_LAYER")
    row.operator("gp2m.regenerate", icon="PLAY_SOUND")
    row.prop(comp.gp2m, "mute", text="", icon=mute_icon(comp.gp2m.mute))
    row.separator()
    row.operator("gp2m.play_keyboard", text="", icon="KEYTYPE_KEYFRAME_VEC")
    p = prefs.get_prefs()
    if isinstance(p, bpy.types.AddonPreferences):  # "Suona mentre disegni"
        row.prop(p, "draw_sound", text="", icon="GREASEPENCIL", toggle=True)
    has_desk = getattr(comp.data, "gp2m_tree", None) is not None
    layout.operator("gp2m.desk_open", icon="NODETREE",
                    text="Apri la Scrivania" if has_desk else "Scrivania a nodi")
    layout.operator("gp2m.import_music", icon="FILE_SOUND")


def _split_layout(layout):
    layout.use_property_split = True
    layout.use_property_decorate = False
    return layout


def draw_board_time(layout, s):
    """Tavola e tempo → Tempo: how fast and how long, and what repeats."""
    _split_layout(layout)
    col = layout.column()
    col.prop(s, "bpm")
    col.prop(s, "length")
    col = layout.column()
    col.prop(s, "follow_scene", text="Segui In/Out")
    scene = bpy.context.scene
    if s.follow_scene and scene is not None:
        sub = col.column()
        sub.active = scene.gp2m_play.mode != "SEQUENCE"
        sub.prop(scene, "frame_start", text="In")
        sub.prop(scene, "frame_end", text="Out")
    col = layout.column(heading="Ripeti")
    col.prop(s, "loop")
    col.prop(s, "use_sections")


def draw_board_range(layout, s):
    """Tavola e tempo → Estensione (Corsie in the rhythm composition)."""
    _split_layout(layout)
    if beat.is_beat(s):
        draw_lanes(layout, s)
        return
    style = prefs.get_prefs().note_naming
    col = layout.column()
    low = s.low_note
    col.prop(s, "low_note", text=f"Nota più bassa ({music.note_name(low, style)})")
    col.prop(s, "octaves",
             text=f"Ottave (fino a {music.note_name(low + board.span(s), style)})")
    if s.extra_keys:
        col.prop(s, "extra_keys")
    _octave_buttons(layout, beat_lanes=False)


def draw_board_look(layout, s):
    """Tavola e tempo → Aspetto: how the board is drawn (the sound does not change)."""
    _split_layout(layout)
    if beat.is_beat(s):
        layout.prop(s, "key_labels", text="Nomi delle corsie")
    else:
        layout.prop(s, "key_labels")
    layout.prop(s, "grid_opacity", slider=True)
    col = layout.column()
    col.prop(s, "row_height")
    col.prop(s, "seconds_width")
    layout.prop(s, "show_beats")


def draw_lanes(layout, s):
    """Bit: the lanes from the top, each with its percussion."""
    layout.prop(s, "lanes")
    _octave_buttons(layout, beat_lanes=True)
    col = layout.column()
    for lane in reversed(range(beat.lane_count(s))):
        if lane < len(s.lane_drums):
            col.prop(s.lane_drums[lane], "drum", text=f"Corsia {beat.lane_count(s) - lane}")


def _octave_buttons(layout, beat_lanes=False):
    """Octaves (or lanes) on top / at the bottom: the drawing stays where it is. Two rows
    lined up with the split properties: the label on the left, the buttons on the right."""
    what = "Corsie" if beat_lanes else "Ottave"
    add, remove = ("Aggiungi", "Togli") if beat_lanes else ("Mostra", "Nascondi")
    col = layout.column()
    for edge, where in (("TOP", "in cima"), ("BOTTOM", "in fondo")):
        split = col.split(factor=0.4, align=False)
        left = split.row()
        left.alignment = "RIGHT"
        left.label(text=f"{what} {where}")
        right = split.row(align=False)
        for delta, sign, text in ((1, "ADD", add), (-1, "REMOVE", remove)):
            op = right.operator("gp2m.board_octaves", text=text, icon=sign)
            op.edge, op.delta = edge, delta


def draw_reading(layout, s):
    layout.use_property_split = True
    layout.use_property_decorate = False
    if not beat.is_beat(s):  # Bit: the lanes choose the sound, not the height
        col = layout.column()
        col.prop(s, "scale")
        col.prop(s, "root")
    col = layout.column()
    col.prop(s, "time_grid")
    sub = col.column()
    sub.active = s.time_grid != "OFF"
    sub.prop(s, "swing", slider=True)
    sub.prop(s, "quantize_strength", slider=True)
    col.prop(s, "min_note")
    layout.prop(s, "use_modifiers")


def draw_mix(layout, s):
    layout.use_property_split = True
    layout.use_property_decorate = False
    layout.prop(s, "master_volume", slider=True)
    layout.prop(s, "room")
    layout.prop(s, "sample_rate")


def draw_master(layout, s):
    layout.use_property_split = True
    layout.use_property_decorate = False
    layout.active = s.use_master
    layout.prop(s, "ambience", slider=True)


# (label, draw, amount, checkbox) of the instrument effects: the same controls as the
# layer effects, each with its checkbox in the header (off by default).
INSTRUMENT_FX = (
    ("Eco", draw_fx_echo, "delay_mix", "use_echo"),
    ("Riverbero", draw_fx_reverb, "reverb_mix", "use_reverb"),
    ("Lo-fi", draw_fx_lofi, "lofi", "use_lofi"),
)


def draw_instrument_fx_summary(layout, fx):
    """The body of "Effetti dello strumento": the ones that are on, or a hint."""
    on = [label for label, _draw, _amount, gate in INSTRUMENT_FX if getattr(fx, gate)]
    row = layout.row()
    row.active = bool(on)
    row.label(text=", ".join(on) if on else "Nessuno attivo")


def draw_layer_details(layout, gp, layer):
    """Every setting of a layer in one column (used outside the panels)."""
    settings = props.find_layer_settings(gp, layer.name)
    col = _split(layout)
    col.prop(layer, "opacity", text="Volume", slider=True)
    if settings is not None:
        col.prop(settings, "pan_percent", slider=True)
    _clip_mix_props(col, settings)
    if settings is None:
        col.label(text="Impostazioni in preparazione…")
        return
    draw_layer_reading(layout, settings)
    for _key, label, parent, draw, toggle, _help in LAYER_PANELS:
        if parent and toggle:
            layout.prop(settings, toggle, text=label)
            if getattr(settings, toggle):
                draw(layout, settings)


def draw_instrument_details(layout, material):
    layout.use_property_split = True
    layout.use_property_decorate = False
    col = layout.column()
    draw_instrument_rows(col, material)
    col.prop(material, "gp2m_volume", slider=True)
    if material.gp2m_instrument == "SAMPLE":
        col = layout.column()
        col.template_ID(material, "gp2m_sample", open="sound.open")
        row = col.row()
        row.operator("gp2m.load_sample", icon="FILEBROWSER")
        row.operator("gp2m.speak", icon="OUTLINER_OB_SPEAKER")
        col.prop(material, "gp2m_sample_root")
        col.prop(material, "gp2m_sample_loop")
    if material.gp2m_instrument == "LIBRARY":
        col = layout.column()
        col.prop(material, "gp2m_library_path", text="File")
        col.prop(material, "gp2m_library_preset")


def _labelled(layout, text):
    """A row lined up with the split properties: the label on the left, then the rest."""
    split = layout.split(factor=0.4)
    left = split.row()
    left.alignment = "RIGHT"
    left.label(text=text)
    right = split.row()
    right.use_property_split = False
    return right


def draw_instrument_rows(layout, material):
    """Categoria and Strumento on two rows, each with its label (the layer list keeps the
    compact pair of dropdowns, draw_instrument_pickers)."""
    from . import synth
    ident = material.gp2m_instrument
    family = families.family_of(ident)
    row = _labelled(layout, "Categoria")
    row.context_pointer_set("gp2m_material", material)
    row.menu(GP2M_MT_instrument_category.bl_idname,
             text=family.title if family is not None else "Categoria",
             **icon_kwargs(*(family_icon(family) if family is not None else ("SOUND", 0))))
    row = _labelled(layout, "Strumento")
    row.context_pointer_set("gp2m_material", material)
    inst = synth.INSTRUMENT_BY_ID.get(ident)
    text = inst.label if inst else ident
    if family is not None:
        row.menu(_family_menu_id(family, True), text=text,
                 **icon_kwargs(*instrument_icon(ident)))
    else:
        row.menu(GP2M_MT_change_instrument.bl_idname, text=text)


def draw_listening(layout, scene, comp=None):
    """How the compositions of the scene are played together."""
    play = scene.gp2m_play
    layout.row().prop(play, "mode", expand=True)
    col = _split_layout(layout.column())
    row = col.row()
    row.active = not (comp is not None and engine.follows_scene(comp, scene))
    row.prop(play, "fit_range")
    draw_latency(layout, scene)


LATENCY_WARN = 0.025  # seconds: above this the sound is felt behind the playhead


def draw_latency(layout, scene):
    """How late the sound is after the picture, with the fix when it is felt."""
    latency = operators.audio_latency(bpy.context)
    synced = scene.sync_mode == "AUDIO_SYNC"
    if latency <= LATENCY_WARN and synced:
        return
    col = layout.column()
    if not synced:
        col.label(text="La riproduzione non segue l'audio", icon="ERROR")
    else:
        col.label(text=f"Audio in ritardo di {latency * 1000:.0f} ms", icon="INFO")
    col.operator("gp2m.low_latency", icon="SPEAKER")


def draw_sequencer(layout, scene, comp):
    """Where the composition's clip goes in the Video Sequencer."""
    _split_layout(layout)
    layout.prop(comp.gp2m, "layer_channels")
    col = layout.column()
    col.prop(comp.gp2m, "channel", text="Canale (0 = auto)")
    col = layout.column()
    sub = col.column()
    sub.active = scene.gp2m_play.mode != "SEQUENCE"
    sub.prop(comp.gp2m, "frame_in")
    out = sub.row(align=False)
    out.active = not comp.gp2m.use_sections
    out.prop(comp.gp2m, "frame_out")
    col.operator("gp2m.fit_to_strip", icon="SEQ_STRIP_DUPLICATE")
    col.prop(comp.gp2m, "start_delay")
    row = col.row(align=False)
    row.active = scene.gp2m_play.mode == "SEQUENCE"
    row.prop(comp.gp2m, "order")


def draw_play(layout, scene, comp=None):
    draw_listening(layout, scene, comp)
    if comp is not None:
        draw_sequencer(layout.column(), scene, comp)


def draw_export(layout):
    row = layout.row(align=False)
    for fmt in ("WAV", "MP3", "MIDI"):
        row.operator("gp2m.export", text=fmt, icon="EXPORT").format = fmt
    layout.label(text="Un file per livello (stem)")
    row = layout.row(align=False)
    for fmt in ("WAV", "MP3", "MIDI"):
        op = row.operator("gp2m.export", text=f"{fmt} stem", icon="NLA")
        op.format, op.stems = fmt, True
    layout.operator("gp2m.export_doodle", text="App iPad (.doodle)", icon="URL")
    layout.operator("gp2m.export_web", text="Web app (.json)", icon="URL")


# --- Properties editor ------------------------------------------------------------------------

class _DataPanel:
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "data"

    @classmethod
    def poll(cls, context):
        return active_composition(context) is not None


class GP2M_PT_data(_DataPanel, bpy.types.Panel):
    bl_label = "Musica"

    def draw_header(self, _context):
        self.layout.label(icon="FILE_SOUND")

    def draw_header_preset(self, _context):
        help.button(self.layout, "MAIN")

    def draw(self, context):
        comp = active_composition(context)
        draw_actions(self.layout, comp)
        draw_status(self.layout, comp)


def _copy_paste_header(layout):
    row = layout.row(align=False)
    row.operator("gp2m.copy_layer_settings", text="", icon="COPYDOWN", emboss=False)
    row.operator("gp2m.paste_layer_settings", text="", icon="PASTEDOWN", emboss=False)


class GP2M_PT_data_layers(_DataPanel, bpy.types.Panel):
    bl_label = "Livelli"
    bl_parent_id = "GP2M_PT_data"

    def draw_header_preset(self, _context):
        _copy_paste_header(self.layout)

    def draw(self, context):
        draw_layer_list(self.layout, active_composition(context))


DATA_LAYER_PANELS = _layer_panels(_DataPanel, "data", "GP2M_PT_data_layers")


class GP2M_PT_data_board(_DataPanel, bpy.types.Panel):
    bl_label = "Tavola e tempo"
    bl_parent_id = "GP2M_PT_data"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header_preset(self, _context):
        row = self.layout.row(align=False)
        row.operator("gp2m.rebuild_board", text="", icon="FILE_REFRESH", emboss=False)
        help.button(row, "BOARD")

    def draw(self, _context):
        pass  # everything is in the sub-panels


class GP2M_PT_data_board_time(_DataPanel, bpy.types.Panel):
    bl_label = "Tempo"
    bl_parent_id = "GP2M_PT_data_board"

    def draw(self, context):
        draw_board_time(self.layout, active_composition(context).gp2m)


class GP2M_PT_data_board_range(_DataPanel, bpy.types.Panel):
    bl_label = "Estensione"
    bl_parent_id = "GP2M_PT_data_board"

    def draw(self, context):
        draw_board_range(self.layout, active_composition(context).gp2m)


class GP2M_PT_data_board_look(_DataPanel, bpy.types.Panel):
    bl_label = "Aspetto"
    bl_parent_id = "GP2M_PT_data_board"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        draw_board_look(self.layout, active_composition(context).gp2m)


class GP2M_PT_data_reading(_DataPanel, bpy.types.Panel):
    bl_label = "Scala e ritmo"
    bl_parent_id = "GP2M_PT_data"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header_preset(self, _context):
        help.button(self.layout, "READING")

    def draw(self, context):
        draw_reading(self.layout, active_composition(context).gp2m)


class GP2M_UL_key_changes(bpy.types.UIList):
    """The key changes of the composition: bar, tonic and scale (or chord)."""

    bl_idname = "GP2M_UL_key_changes"

    def draw_item(self, _context, layout, data, item, _icon, _active_data, _active_prop,
                  _index=0, _flt_flag=0):
        row = layout.row(align=False)
        audible = music.bar_seconds(item.bar, data.bpm) < data.length - 1e-9
        row.active = audible
        row.prop(item, "bar", text="", emboss=False)
        row.prop(item, "root", text="")
        row.prop(item, "scale", text="")
        if not audible:
            row.label(text="", icon="ERROR")

    def filter_items(self, _context, data, propname):
        items = getattr(data, propname)
        order = sorted(range(len(items)), key=lambda i: (items[i].bar, i))
        new_order = [0] * len(items)
        for position, index in enumerate(order):
            new_order[index] = position
        return [], new_order


def draw_key_changes(layout, s):
    layout.active = s.use_key_changes
    row = layout.row()
    row.template_list("GP2M_UL_key_changes", "", s, "key_changes", s, "key_change_index",
                      rows=3)
    col = row.column(align=False)
    col.operator("gp2m.key_change_add", text="", icon="ADD")
    col.operator("gp2m.key_change_remove", text="", icon="REMOVE")
    row = layout.row(align=False)
    row.operator_menu_enum("gp2m.key_progression", "progression", text="Giro di accordi",
                           icon="PRESET")
    if not s.key_changes:
        layout.label(text="Prima della prima battuta vale la scala sopra", icon="INFO")


class GP2M_PT_data_key_changes(_DataPanel, bpy.types.Panel):
    bl_label = "Cambi di tonalità"
    bl_parent_id = "GP2M_PT_data_reading"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        comp = active_composition(context)
        return comp is not None and not beat.is_beat(comp.gp2m)

    def draw_header(self, context):
        self.layout.prop(active_composition(context).gp2m, "use_key_changes", text="")

    def draw(self, context):
        draw_key_changes(self.layout, active_composition(context).gp2m)


class GP2M_PT_data_mix(_DataPanel, bpy.types.Panel):
    bl_label = "Mix"
    bl_parent_id = "GP2M_PT_data"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header_preset(self, _context):
        help.button(self.layout, "MIX")

    def draw(self, context):
        draw_mix(self.layout, active_composition(context).gp2m)


class GP2M_PT_data_master(_DataPanel, bpy.types.Panel):
    bl_label = "Suono finito"
    bl_parent_id = "GP2M_PT_data_mix"

    def draw_header(self, context):
        self.layout.prop(active_composition(context).gp2m, "use_master", text="")

    def draw(self, context):
        draw_master(self.layout, active_composition(context).gp2m)


class GP2M_PT_data_play(_DataPanel, bpy.types.Panel):
    bl_label = "Sequencer e ascolto"
    bl_parent_id = "GP2M_PT_data"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header_preset(self, _context):
        help.button(self.layout, "LISTEN")

    def draw(self, _context):
        pass  # everything is in the sub-panels


class GP2M_PT_data_play_listen(_DataPanel, bpy.types.Panel):
    bl_label = "Ascolto"
    bl_parent_id = "GP2M_PT_data_play"

    def draw(self, context):
        draw_listening(self.layout, context.scene, active_composition(context))


class GP2M_PT_data_play_sequencer(_DataPanel, bpy.types.Panel):
    bl_label = "Clip nel Sequencer"
    bl_parent_id = "GP2M_PT_data_play"

    def draw(self, context):
        draw_sequencer(self.layout, context.scene, active_composition(context))


class _MaterialPanel:
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "material"

    @classmethod
    def poll(cls, context):
        material = getattr(context, "material", None)
        return (active_composition(context) is not None and material is not None
                and material.grease_pencil is not None and not board.is_board_material(material))


class GP2M_PT_material(_MaterialPanel, bpy.types.Panel):
    bl_label = "Strumento musicale"

    def draw_header(self, _context):
        self.layout.label(icon="FILE_SOUND")

    def draw_header_preset(self, _context):
        help.button(self.layout, "INSTRUMENT")

    def draw(self, context):
        draw_instrument_details(self.layout, context.material)


class GP2M_PT_material_fx(_MaterialPanel, bpy.types.Panel):
    bl_label = "Effetti dello strumento"
    bl_parent_id = "GP2M_PT_material"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        draw_instrument_fx_summary(self.layout, context.material.gp2m_fx)


def _instrument_fx_panel(index, label, draw, amount, gate):
    idname = f"GP2M_PT_material_fx_{amount}"

    def draw_header(self, context):
        self.layout.prop(context.material.gp2m_fx, gate, text="")

    def draw_panel(self, context):
        fx = context.material.gp2m_fx
        self.layout.active = getattr(fx, gate)
        draw(self.layout, fx)

    return type(idname, (_MaterialPanel, bpy.types.Panel), {
        "bl_idname": idname, "bl_label": label, "bl_parent_id": "GP2M_PT_material_fx",
        "bl_options": {"DEFAULT_CLOSED"}, "bl_order": index, "draw": draw_panel,
        "draw_header": draw_header})


MATERIAL_FX_PANELS = tuple(_instrument_fx_panel(i, *spec) for i, spec in enumerate(INSTRUMENT_FX))


class GP2M_PT_output(bpy.types.Panel):
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "output"
    bl_label = "Musica"

    def draw_header(self, _context):
        self.layout.label(icon="FILE_SOUND")

    def draw_header_preset(self, _context):
        help.button(self.layout, "EXPORT")

    def draw(self, context):
        layout = self.layout
        comp = active_composition(context)
        if comp is None:
            layout.label(text="Nessuna composizione selezionata", icon="INFO")
        else:
            layout.label(text=comp.name, **composition_icon(comp))
            draw_export(layout)
        layout.operator("sound.mixdown", text="Mix di tutta la scena…", icon="SOUND")


class GP2M_PT_scene(bpy.types.Panel):
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "scene"
    bl_label = "Musica"

    @classmethod
    def poll(cls, context):
        return context.scene is not None and bool(engine.scene_compositions(context.scene))

    def draw_header(self, _context):
        self.layout.label(icon="FILE_SOUND")

    def draw_header_preset(self, _context):
        help.button(self.layout, "LISTEN")

    def draw(self, context):
        layout = self.layout
        draw_play(layout, context.scene)
        layout.separator()
        col = layout.column()
        for obj in engine.scene_compositions(context.scene):
            row = col.row(align=False)
            row.label(text=obj.name, **composition_icon(obj))
            sub = row.row(align=False)
            sub.ui_units_x = 4
            sub.prop(obj.gp2m, "channel", text="Canale")
            if context.scene.gp2m_play.mode == "SEQUENCE":
                sub = row.row(align=False)
                sub.ui_units_x = 4
                sub.prop(obj.gp2m, "order", text="Ordine")
            row.prop(obj.gp2m, "mute", text="", icon=mute_icon(obj.gp2m.mute))


# --- 3D View sidebar (compact, for drawing) --------------------------------------------------

class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Musica"


class _CompositionPanel(_Panel):
    bl_parent_id = "GP2M_PT_main"

    @classmethod
    def poll(cls, context):
        return active_composition(context) is not None


class GP2M_PT_main(_Panel, bpy.types.Panel):
    bl_label = "Doodle Music"

    def draw_header(self, _context):
        self.layout.label(icon="FILE_SOUND")

    def draw_header_preset(self, _context):
        help.button(self.layout, "MAIN")

    def draw(self, context):
        layout = self.layout
        updater.draw_notice(layout)
        comp = active_composition(context)
        if comp is None:
            layout.label(text="Nessuna composizione selezionata", icon="INFO")
            col = layout.column()
            col.operator("gp2m.add_composition", icon="ADD")
            col.operator("gp2m.import_midi", text="Importa MIDI…", icon="IMPORT")
            col.operator("gp2m.import_web", text="Apri progetto Doodle Music…", icon="URL")
            live.draw(layout.column(), context)
            return
        draw_actions(layout, comp)
        draw_status(layout, comp)
        layout.row().prop(context.scene.gp2m_play, "mode", expand=True)
        live.draw(layout.column(), context)


class GP2M_PT_layers(_CompositionPanel, bpy.types.Panel):
    bl_label = "Livelli"

    def draw_header_preset(self, _context):
        _copy_paste_header(self.layout)

    def draw(self, context):
        draw_layer_list(self.layout, active_composition(context))


VIEW_LAYER_PANELS = _layer_panels(_Panel, "view", "GP2M_PT_layers")


# --- Menus ---------------------------------------------------------------------------------

class VIEW3D_MT_gp2m_add(bpy.types.Menu):
    bl_idname = "VIEW3D_MT_gp2m_add"
    bl_label = "Doodle Music"

    def draw(self, _context):
        self.layout.operator("gp2m.add_composition", text="Composizione Musicale",
                             **composition_icon())
        self.layout.operator("gp2m.add_composition", text="Composizione Ritmica",
                             **composition_icon(beat=True)).kind = "BEAT"
        self.layout.operator("gp2m.add_composition", text="Composizione Voce",
                             **composition_icon()).voice = True
        self.layout.operator("gp2m.import_midi", text="Composizione da MIDI…", icon="IMPORT")
        self.layout.operator("gp2m.import_web", text="Composizione dall'app (.doodle)…", icon="URL")


def draw_add_menu(self, _context):
    self.layout.separator()
    self.layout.menu(VIEW3D_MT_gp2m_add.bl_idname, icon="SOUND")


def draw_export_menu(self, _context):
    for fmt, label in (("WAV", "Composizione musicale (.wav)"),
                       ("MP3", "Composizione musicale (.mp3)"),
                       ("MIDI", "Composizione musicale (.mid)")):
        self.layout.operator("gp2m.export", text=label, icon="FILE_SOUND").format = fmt
    op = self.layout.operator("gp2m.export", text="Composizione musicale, un file per livello (stem)",
                              icon="NLA")
    op.format, op.stems = "WAV", True


# --- Sequencer sidebar: the groups (Ctrl+G) ------------------------------------------

def _sequencer_group(context):
    """``(strip, composition, settings)`` of the active strip when it is a group: of
    compositions (composition and settings None) or of layers."""
    editor = context.scene.sequence_editor if context.scene else None
    strip = editor.active_strip if editor is not None else None
    if strip is None or strip.type != "META":
        return None
    if engine.is_group_meta(strip):
        return strip, None, None
    name = strip.get(engine.LAYER_GROUP_KEY)
    comp = bpy.data.objects.get(strip.get(engine.OWNER_KEY) or "")
    if name is None or comp is None or comp.type != "GREASEPENCIL":
        return None
    return strip, comp, props.find_layer_settings(comp.data, name)


class GP2M_PT_sequencer_group(bpy.types.Panel):
    """Volume, pan e muto del gruppo: valgono per tutto quello che contiene"""

    bl_space_type = "SEQUENCE_EDITOR"
    bl_region_type = "UI"
    bl_category = "Musica"
    bl_label = "Gruppo"

    @classmethod
    def poll(cls, context):
        return _sequencer_group(context) is not None

    def draw_header(self, _context):
        self.layout.label(icon="FILE_SOUND")

    def draw(self, context):
        strip, comp, settings = _sequencer_group(context)
        layout = self.layout
        if comp is None:
            count = sum(1 for inner in strip.strips if engine._is_composition_strip(inner))
            layout.label(text=f"Composizioni: {count}", icon="SEQ_STRIP_META")
            owner, volume, pan = strip, f'["{engine.BUS_VOLUME}"]', f'["{engine.BUS_PAN}"]'
            has_volume, has_pan = engine.BUS_VOLUME in strip, engine.BUS_PAN in strip
        elif settings is not None:
            layout.label(text=comp.name, **composition_icon(comp))
            owner, volume, pan = settings, "clip_volume", "pan_percent"
            has_volume = has_pan = True
        else:
            return
        col = _split(layout).column()
        if has_volume:
            col.prop(owner, volume, text="Volume", slider=True)
        if has_pan:
            col.prop(owner, pan, text="Pan", slider=True)
        muted = owner.mute
        col.prop(owner, "mute", text="Muto", icon=mute_icon(muted), toggle=True)


classes = CHANGE_FAMILY_MENUS + (
    GP2M_MT_add_instrument,
    GP2M_MT_change_instrument,
    GP2M_MT_instrument_category,
    GP2M_MT_layer_specials,
    GP2M_MT_move_to_group,
    GP2M_UL_layers,
    GP2M_PT_data,
    GP2M_PT_data_layers,
) + DATA_LAYER_PANELS + (
    GP2M_PT_data_board,
    GP2M_PT_data_board_time,
    GP2M_PT_data_board_range,
    GP2M_PT_data_board_look,
    GP2M_PT_data_reading,
    GP2M_UL_key_changes,
    GP2M_PT_data_key_changes,
    GP2M_PT_data_mix,
    GP2M_PT_data_master,
    GP2M_PT_data_play,
    GP2M_PT_data_play_listen,
    GP2M_PT_data_play_sequencer,
    GP2M_PT_material,
    GP2M_PT_material_fx,
) + MATERIAL_FX_PANELS + (
    GP2M_PT_output,
    GP2M_PT_scene,
    GP2M_PT_main,
    GP2M_PT_layers,
) + VIEW_LAYER_PANELS + (
    VIEW3D_MT_gp2m_add,
    GP2M_PT_sequencer_group,
)


def register():
    bpy.types.VIEW3D_MT_add.append(draw_add_menu)
    bpy.types.TOPBAR_MT_file_export.append(draw_export_menu)


def unregister():
    bpy.types.TOPBAR_MT_file_export.remove(draw_export_menu)
    bpy.types.VIEW3D_MT_add.remove(draw_add_menu)
