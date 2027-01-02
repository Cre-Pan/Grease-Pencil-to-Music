# SPDX-License-Identifier: GPL-3.0-or-later
"""Properties stored in the .blend file."""

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty, PointerProperty, StringProperty)

from . import color_fx, music, synth, voice
from .beat import KIND_ITEMS
from .board import KEY_LABEL_ITEMS


def _sound_changed(self, _context):
    from . import handlers
    owner = self.id_data
    if isinstance(owner, bpy.types.Object):
        handlers.mark_dirty(owner)
    elif isinstance(owner, bpy.types.Material):
        handlers.mark_material_dirty(owner)
    else:
        handlers.mark_data_dirty(owner)


def _mods_changed(self, context):
    """A layer modifier changed: the sound, and at once the strokes that show it."""
    _sound_changed(self, context)
    from . import handlers, stroke_mods
    owner = self.id_data
    for obj in handlers.compositions():
        if obj == owner or obj.data == owner:
            try:
                stroke_mods.sync(obj)
            except Exception as error:
                print(f"[Doodle Music] stroke modifiers update failed: {error!r}")


def _board_changed(self, _context):
    from . import board, handlers
    obj = self.id_data
    if isinstance(obj, bpy.types.Object) and obj.gp2m.is_composition:
        board.request_rebuild(obj)
        handlers.mark_dirty(obj)


def _instrument_changed(self, _context):
    from . import feedback, handlers
    handlers.mark_material_dirty(self)
    feedback.sync_material(self)


def _fit_range_changed(self, context):
    from . import engine
    scene = self.id_data if isinstance(self.id_data, bpy.types.Scene) else context.scene
    if scene is not None:
        engine.forget_fitted_range(scene)  # switched on: the End fits at once
        engine.arrange_safe(scene)


def _arrangement_changed(self, context):
    from . import engine
    scene = self.id_data if isinstance(self.id_data, bpy.types.Scene) else context.scene
    if scene is not None:
        engine.arrange_safe(scene)


def _clip_scene(settings):
    """``(composition, scene)`` of a composition's settings (scene None without one)."""
    from . import engine
    obj = settings.id_data
    if not isinstance(obj, bpy.types.Object):
        return obj, None
    return obj, engine.scene_of(obj)


def _get_frame_in(self):
    """First frame of the composition's clip in the Video Sequencer (its In)."""
    from . import engine
    obj, scene = _clip_scene(self)
    if scene is None:
        return 1
    st = engine.state(obj)
    offset = st.get("offset_frames")
    if offset is None:
        offset = engine.delay_frames(obj, scene)
    return int(scene.frame_start + offset)


def _set_frame_in(self, value):
    """Moving the In moves the whole clip (as dragging it in the Sequencer): only
    'Parte dopo' changes, the sound is not made again."""
    from . import engine
    obj, scene = _clip_scene(self)
    if scene is None:
        return
    st = engine.state(obj)
    base = st.get("offset_frames", 0) - st.get("delay_frames", 0)  # 'Una dopo l'altra'
    fps = scene.render.fps / scene.render.fps_base
    self.start_delay = round(max(0.0, (int(value) - scene.frame_start - base) / fps), 4)


def _get_frame_out(self):
    """Last frame of the composition's clip (its Out)."""
    from . import engine
    obj, scene = _clip_scene(self)
    if scene is None:
        return 1
    fps = scene.render.fps / scene.render.fps_base
    seconds = engine.duration(obj) if self.use_sections else self.length  # sound may lag
    return _get_frame_in(self) + max(1, int(round(seconds * fps))) - 1


def _set_frame_out(self, value):
    """Moving the Out makes the composition longer or shorter (as dragging the end of
    its clip); following the scene it moves the scene End, with sections it stays."""
    from . import engine
    obj, scene = _clip_scene(self)
    if scene is None or self.use_sections:
        return
    if engine.follows_scene(obj, scene):
        scene.frame_end = max(scene.frame_start + 1, int(value))
        return
    fps = scene.render.fps / scene.render.fps_base
    frames = max(1, int(value) - _get_frame_in(self) + 1)
    length = round(min(max(frames / fps, 1.0), 300.0), 4)
    if abs(length - self.length) > 1e-6:
        self.length = length


def _follow_changed(self, _context):
    from . import engine
    obj = self.id_data
    if not isinstance(obj, bpy.types.Object) or not obj.gp2m.is_composition:
        return
    scene = engine.scene_of(obj)
    if scene is None:
        return
    if self.follow_scene:
        engine.link_composition(obj, scene)
    if obj.gp2m.use_sections:
        from . import handlers
        handlers.mark_dirty(obj)  # the last section ends at the scene End, or not
    engine.arrange_safe(scene)


def _timeline_changed(_self, _context):
    from . import timeline
    timeline.tag_redraw()


# The nine colors of the Sequencer strips: a layer and its strip share one of them.
LAYER_COLOR_ITEMS = (
    ("NONE", "Nessuno", "Nessun colore", "RADIOBUT_OFF", 0),
    ("COLOR_01", "Rosso", "", "STRIP_COLOR_01", 1),
    ("COLOR_02", "Arancione", "", "STRIP_COLOR_02", 2),
    ("COLOR_03", "Giallo", "", "STRIP_COLOR_03", 3),
    ("COLOR_04", "Verde", "", "STRIP_COLOR_04", 4),
    ("COLOR_05", "Blu", "", "STRIP_COLOR_05", 5),
    ("COLOR_06", "Viola", "", "STRIP_COLOR_06", 6),
    ("COLOR_07", "Rosa", "", "STRIP_COLOR_07", 7),
    ("COLOR_08", "Marrone", "", "STRIP_COLOR_08", 8),
    ("COLOR_09", "Grigio", "", "STRIP_COLOR_09", 9),
)
AUTO_COLORS = ("COLOR_05", "COLOR_01", "COLOR_04", "COLOR_03", "COLOR_06", "COLOR_02",
               "COLOR_07", "COLOR_08")  # gray only by hand
# Colors a Grease Pencil group has (its icon in the lists): the first eight of the
# Sequencer, in the same order; gray has none.
GROUP_ICON_COLORS = ("COLOR_01", "COLOR_02", "COLOR_03", "COLOR_04", "COLOR_05",
                     "COLOR_06", "COLOR_07", "COLOR_08")


def group_color_tag(color):
    """Sequencer color -> color tag of a Grease Pencil group (COLOR_05 -> COLOR5)."""
    return "COLOR" + color[-1] if color in GROUP_ICON_COLORS else "NONE"


def apply_group_color(gp_data, item):
    """A group of layers: its Grease Pencil group and its clip in the Sequencer take
    its color."""
    from . import engine
    group = gp_data.layer_groups.get(item.name)
    if group is not None:
        tag = group_color_tag(item.color)
        if group.color_tag != tag:
            group.color_tag = tag
    for obj in bpy.data.objects:
        if obj.type != "GREASEPENCIL" or obj.data != gp_data or not obj.gp2m.is_composition:
            continue
        for scene in obj.users_scene:
            meta = engine.meta_strip(scene, obj) if scene.sequence_editor else None
            clip = engine.layer_group_metas(meta).get(item.name) if meta is not None else None
            if clip is not None and clip.color_tag != item.color:
                clip.color_tag = item.color


def apply_layer_color(gp_data, item):
    """The Sequencer strips of the layer take its color (Grease Pencil layers have no
    writable channel color in Blender 5: the color is shown in the layer list)."""
    if item.is_group:
        apply_group_color(gp_data, item)
        return
    from . import engine
    for obj in bpy.data.objects:
        if obj.type != "GREASEPENCIL" or obj.data != gp_data or not obj.gp2m.is_composition:
            continue
        for scene in obj.users_scene:
            strip = engine.layer_strips(scene, obj).get(item.name)
            if strip is not None and strip.color_tag != item.color:
                strip.color_tag = item.color


def apply_layer_mix(gp_data, item):
    """The Sequencer clip of the layer takes its volume and pan right away (of a
    group: the clips of every layer in it)."""
    from . import engine
    for obj in bpy.data.objects:
        if obj.type != "GREASEPENCIL" or obj.data != gp_data or not obj.gp2m.is_composition:
            continue
        for scene in obj.users_scene:
            for name, strip in engine.layer_strips(scene, obj).items():
                if name == item.name or item.is_group:
                    engine.dress_strip(obj, strip, name)


def _color_changed(self, _context):
    self.color_assigned = True
    apply_layer_color(self.id_data, self)


def assign_layer_colors(gp_data):
    """Layers without a color yet (new, or from files before 0.0.20) get the least
    used one, so that every layer has its own color."""
    pending = [item for item in gp_data.gp2m_layers if not item.color_assigned]
    if not pending:
        return
    order = {layer.name: index for index, layer in enumerate(gp_data.layers)}
    order.update({group.name: len(order) + index
                  for index, group in enumerate(gp_data.layer_groups)})
    pending.sort(key=lambda item: order.get(item.name, len(order)))
    used = [item.color for item in gp_data.gp2m_layers if item.color_assigned]
    for item in pending:
        group = gp_data.layer_groups.get(item.name) if item.is_group else None
        if group is not None and group.color_tag != "NONE":  # colored in Blender's list
            color = "COLOR_0" + group.color_tag[-1]
        else:
            color = min(AUTO_COLORS, key=lambda tag: (used.count(tag),
                                                      AUTO_COLORS.index(tag)))
        item["color"] = int(color[-2:])
        item.color_assigned = True
        used.append(color)
        apply_layer_color(gp_data, item)


def _composition_poll(_self, obj):
    return obj.type == "GREASEPENCIL" and obj.gp2m.is_composition


# Explicit numbers keep the values saved in older .blend files (enums are stored
# by number); the letters are the ones of the web app, like Procreate's blend modes.
LAYER_MODES = (
    ("QUANTIZED", "Q · Quantizzata",
     "Il tratto diventa note: cambia nota ogni volta che attraversa una riga, agganciata "
     "alla scala e alla griglia; ogni nota attacca da capo", "IPO_CONSTANT", 0),
    ("LEGATO", "QL · Quantizzata legata",
     "Le note della scala unite da glissandi, senza riattacco: anche da un tratto al "
     "successivo dello stesso strumento, se sono vicini", "IPO_LINEAR", 2),
    ("OPTICAL", "O · Ottica",
     "Stile McLaren: l'altezza segue la linea in modo continuo, con glissandi. Chitarra e "
     "campana tengono il suono e scivolano", "IPO_SINE", 1),
    ("OPTICAL_LEGATO", "OL · Ottica legata",
     "Come Ottica, ma i tratti vicini dello stesso strumento diventano una sola voce: la "
     "linea continua anche nelle pause, senza riattacco", "IPO_BEZIER", 4),
    ("GESTURE", "G · Gesto",
     "Il ritmo è quello della mano: il tratto parte dove inizia e dura quanto hai impiegato "
     "a disegnarlo (una linea verticale veloce diventa una scala rapida)", "HAND", 3),
)


FILL_MODES = (
    ("TONAL", "Cluster tonale",
     "Una forma piena suona tutte le note della scala che copre"),
    ("NOISE", "Banda di rumore",
     "Una forma piena è rumore filtrato tra il suo bordo inferiore e superiore (alla ANS)"),
)


SOLO_OPACITY = 0.1  # opacity of the other layers while a layer is in Solo


def _sync_clip_mutes(gp_data):
    """Mute or unmute the layers' clips in the Sequencer right away."""
    from . import engine
    for obj in bpy.data.objects:
        if obj.type == "GREASEPENCIL" and obj.data == gp_data and obj.gp2m.is_composition:
            scene = engine.scene_of(obj)
            if scene is None:
                continue
            try:
                engine.sync_layer_mutes(scene, obj)
            except Exception as error:  # the new sound fixes it anyway
                print(f"[Doodle Music] clip mute failed: {error!r}")


def _mute_changed(self, _context):
    """Muting a layer only mutes its clip: the others keep their sound, nothing is
    rendered (with 'Un canale per livello'). Unmuting renders it again, as its strokes
    may have changed meanwhile."""
    _sync_clip_mutes(self.id_data)
    gp_data = self.id_data
    per_layer = all(obj.gp2m.layer_channels for obj in bpy.data.objects
                    if obj.type == "GREASEPENCIL" and obj.data == gp_data
                    and obj.gp2m.is_composition)
    if self.mute and per_layer:
        return
    _sound_changed(self, _context)


_solo_syncing = False


def _sync_group_solo(gp_data, item):
    """Solo of a group and of what is inside it go together: a group in Solo puts all
    its layers (and sub-groups) in Solo, and back; a group is in Solo when all of its
    layers are."""
    from .board import ancestors, is_group, user_tree
    node = _node(gp_data, item.name)
    if node is None:
        return
    by_name = {s.name: s for s in gp_data.gp2m_layers}
    tree = [n for n, _depth in user_tree(gp_data)]
    if item.is_group:
        for inner in tree:
            other = by_name.get(inner.name)
            if other is not None and node in ancestors(inner) and other.solo != item.solo:
                other.solo = item.solo
    for group in ancestors(node):
        settings = by_name.get(group.name)
        if settings is None:
            continue
        inside = [by_name[n.name] for n in tree
                  if not is_group(n) and group in ancestors(n) and n.name in by_name]
        value = bool(inside) and all(s.solo for s in inside)
        if settings.solo != value:
            settings.solo = value


def _solo_changed(self, _context):
    global _solo_syncing
    if _solo_syncing:
        return  # the group, or a layer inside it, follows: one update at the end
    _solo_syncing = True
    try:
        _sync_group_solo(self.id_data, self)
    finally:
        _solo_syncing = False
    apply_solo(self.id_data)
    _sync_clip_mutes(self.id_data)
    _sound_changed(self, _context)


def _get_hidden(self):
    node = _node(self.id_data, self.name)
    return bool(node is not None and node.hide)


def _set_hidden(self, value):
    """The eye of a group and of what is inside it go together, like Solo: hiding
    a group hides all its layers (and sub-groups), and back; a group is hidden when
    all of its layers are, so showing one layer shows its groups again."""
    node = _node(self.id_data, self.name)
    if node is None:
        return
    node.hide = bool(value)
    sync_group_hide(self.id_data, node)


def sync_group_hide(gp_data, node):
    """After ``node``'s eye changed: its inner nodes follow (for a group), then its
    groups are hidden when all of their layers are."""
    from .board import ancestors, is_group, user_tree
    tree = [n for n, _depth in user_tree(gp_data)]
    if is_group(node):
        for inner in tree:
            if node in ancestors(inner) and inner.hide != node.hide:
                inner.hide = node.hide
    for group in ancestors(node):
        inside = [n for n in tree if not is_group(n) and group in ancestors(n)]
        value = bool(inside) and all(n.hide for n in inside)
        if group.hide != value:
            group.hide = value


def _live_settings(gp_data):
    """Settings of the layers and groups that still exist."""
    return [item for item in gp_data.gp2m_layers
            if (gp_data.layer_groups.get(item.name) if item.is_group
                else gp_data.layers.get(item.name)) is not None]


def _chain(gp_data, node):
    """Settings of ``node`` and of the groups that contain it (missing ones skipped)."""
    from .board import ancestors
    names = [node.name] + [group.name for group in ancestors(node)]
    by_name = {item.name: item for item in gp_data.gp2m_layers}
    return [by_name[name] for name in names if name in by_name]


def _node(gp_data, name):
    node = gp_data.layers.get(name)
    return node if node is not None else gp_data.layer_groups.get(name)


def apply_solo(gp_data):
    """Dim the layers that are not in Solo to 10% opacity, restore them after.

    A group in Solo puts every layer inside it in Solo. The opacity a layer had
    is kept in its settings: the volume of the layer is still that one (a dimmed
    layer is silent anyway, and exports read the saved value). If the opacity
    was changed by hand while dimmed, that value wins.
    """
    any_solo = any(item.solo for item in _live_settings(gp_data))
    soloed = {}
    for layer in gp_data.layers:
        soloed[layer.name] = any(item.solo for item in _chain(gp_data, layer))
    for item in list(gp_data.gp2m_layers):
        if item.is_group:
            continue
        layer = gp_data.layers.get(item.name)
        if layer is None:
            continue
        dim = any_solo and not soloed.get(item.name, False)
        if dim and item.solo_saved_opacity < 0.0:
            item.solo_saved_opacity = layer.opacity
            layer.opacity = SOLO_OPACITY
        elif not dim and item.solo_saved_opacity >= 0.0:
            if abs(layer.opacity - SOLO_OPACITY) < 1e-4:
                layer.opacity = item.solo_saved_opacity
            item.solo_saved_opacity = -1.0


def layer_volume(gp_data, layer):
    """The volume of a layer: its opacity, or the one it had before a Solo dimmed it."""
    item = find_layer_settings(gp_data, layer.name)
    if item is not None and item.solo_saved_opacity >= 0.0:
        return float(item.solo_saved_opacity)
    return float(layer.opacity)


def layer_silent(gp_data, layer_name, wires=True):
    """Muted (itself or one of its groups), or something else is in Solo.

    A group in Solo makes its layers play; a group is not silent while one of
    its layers is in Solo. ``wires=False``: whatever the Scrivania does (the web file
    has the wires too)."""
    from .board import ancestors
    node = _node(gp_data, layer_name)
    if node is None:
        return False
    chain = _chain(gp_data, node)
    if any(item.mute for item in chain):
        return True
    if wires and getattr(node, "children", None) is None:  # a layer that no wire of the Scrivania hears
        from .node_tree import routed_off
        if routed_off(gp_data, layer_name):
            return True
    live = _live_settings(gp_data)
    if not any(item.solo for item in live) or any(item.solo for item in chain):
        return False
    if getattr(node, "children", None) is not None:  # a group
        return not any(item.solo and not item.is_group
                       and node in ancestors(gp_data.layers[item.name]) for item in live)
    return True


def _switch_on(prop, amount, value):
    """Update of a checkbox that turns an effect on: an effect switched on with its
    amount at zero would stay silent, so it starts from ``value``."""
    def update(self, context):
        if getattr(self, prop) and getattr(self, amount) <= (1 if amount == "canon_voices" else 0):
            setattr(self, amount, value)  # its own update marks the sound dirty
        else:
            _sound_changed(self, context)
    return update


def autokey(owner, prop, context=None):
    """Auto-keying for the effects: with the record button of the Timeline on, a
    change of ``owner.prop`` becomes a keyframe at the current frame (Blender itself
    keys only what is already animated). During playback the sound waits for the
    end of the take (handlers.recording)."""
    context = context or bpy.context
    scene = getattr(context, "scene", None)
    tool = getattr(scene, "tool_settings", None)
    if tool is None or not tool.use_keyframe_insert_auto:
        return False
    try:
        owner.keyframe_insert(prop, frame=scene.frame_current)
    except (TypeError, RuntimeError) as error:
        print(f"[Doodle Music] keyframe of {prop} failed: {error!r}")
        return False
    from . import handlers
    if handlers.is_playing():
        handlers.start_recording()
    return True


def _performance_changed(prop):
    """Update of an amount of the performance effects: auto-keyed, then the sound."""
    def update(self, context):
        autokey(self, prop, context)
        _sound_changed(self, context)
    return update


VINYL_MODES = (
    ("CYCLE", "A ogni ciclo", "Frena alla fine di ogni ciclo di battiti e riparte"),
    ("CURVE", "Segue la Frenata", "La velocità è quella della Frenata in ogni momento: "
     "animala, o suonala dal vivo; tornata a 0 il disco riparte a tempo"),
)
GATE_SHAPES = (
    ("SQUARE", "Gate", "Aperto e chiuso a tempo, con fronti brevi"),
    ("SINE", "Tremolo", "Il volume ondeggia morbido"),
    ("PUMP", "Pompa", "Si abbassa a ogni impulso e risale, come un sidechain"),
)


PITCH_UNITS = (
    ("SCALE", "Gradi della scala", "Si muove sulle note della scala della composizione"),
    ("SEMITONES", "Semitoni", "Si muove a semitoni, anche fuori scala"),
)
FADE_DIRECTIONS = (
    ("IN", "Entrata", "Parte sottile e cresce (crescendo)"),
    ("OUT", "Uscita", "Finisce sottile (diminuendo)"),
    ("BOTH", "Entrambi", "Cresce e poi cala"),
)
FADE_SCOPES = (
    ("STROKE", "Ogni tratto", "Ogni tratto ha il suo fade"),
    ("SONG", "Tutto il loop", "Un solo fade lungo tutto il loop"),
)
SETTINGS_VERSION = 1  # 1: effects and canon have a checkbox (0.0.15)


def migrate_layer_settings(item):
    """Settings saved before 0.0.15: the effects in use get their checkbox on."""
    if item.settings_version >= SETTINGS_VERSION:
        return
    item["use_echo"] = item.delay_mix > 0
    item["use_reverb"] = item.reverb_mix > 0
    item["use_lofi"] = item.lofi > 0
    item["use_canon"] = item.canon_voices > 1
    item.settings_version = SETTINGS_VERSION


FILTER_TYPE_ITEMS = (
    ("LOWPASS", "Passa basso", "Toglie gli acuti: suono cupo, ovattato (sott'acqua)"),
    ("HIGHPASS", "Passa alto", "Toglie i bassi: suono sottile, lontano"),
    ("BANDPASS", "Passa banda", "Tiene solo una banda attorno al Cutoff (telefono, radio)"),
)


def _get_filter_hz(self):
    from . import effects
    return float(effects.filter_hz(self.filter_cutoff))


def _set_filter_hz(self, value):
    from . import effects
    self.filter_cutoff = float(effects.filter_cutoff(value))


def _get_pan_percent(self):
    return (self.clip_pan + 1.0) * 50.0


def _set_pan_percent(self, value):
    self.clip_pan = max(-1.0, min(1.0, value / 50.0 - 1.0))


def _grid_opacity_changed(self, _context):
    from . import board
    obj = self.id_data
    if isinstance(obj, bpy.types.Object) and obj.gp2m.is_composition:
        board.apply_grid_opacity(obj)


class GP2M_LayerSettings(bpy.types.PropertyGroup):
    """Settings of one Grease Pencil layer, matched by layer name."""

    name: StringProperty()
    web_id: StringProperty(options={"HIDDEN"},
                           description="L'id della traccia nella web app e sulla Scrivania "
                           "(nodo Traccia): resta lo stesso se il livello cambia nome")
    web_plugs: StringProperty(options={"HIDDEN"},
                              description="Gli Strumenti collegati alla traccia nella web app "
                              "(livelli e strumenti staccati), riscritti uguali nel .doodle")
    groove: StringProperty(options={"HIDDEN"},
                           description="Il ritmo pronto disegnato su questo livello")
    is_group: BoolProperty(default=False, options={"HIDDEN"},
                           description="Impostazioni di un gruppo di livelli")
    mute: BoolProperty(name="Muto", default=False, update=_mute_changed,
                       description="Il livello resta visibile ma non suona (anche negli "
                       "export); anche la sua clip nel Sequencer è muta, e mutando la clip "
                       "si muta il livello")
    solo: BoolProperty(name="Solo", default=False, update=_solo_changed,
                       description="Ascolta solo questo livello: gli altri tacciono e scendono "
                       "al 10% di opacità (anche negli export)")
    hidden: BoolProperty(name="Nascosto", get=_get_hidden, set=_set_hidden,
                         description="Mostra o nascondi il livello; l'occhio di un gruppo "
                         "e quelli dei suoi livelli vanno insieme, come il Solo")
    solo_saved_opacity: FloatProperty(default=-1.0, options={"HIDDEN"},
                                      description="Opacità del livello prima del Solo "
                                      "(-1 = non attenuato)")
    expanded: BoolProperty(name="Mostra strumenti", default=True,
                           description="Mostra o nascondi la lista degli strumenti del "
                           "livello")
    show_fx: BoolProperty(name="Mostra volume ed effetti", default=False,
                          description="Mostra volume ed effetti dello strumento")
    mode: EnumProperty(name="Lettura", items=LAYER_MODES, default="QUANTIZED",
                       update=_sound_changed,
                       description="Come il tratto diventa note: quantizzato sulla scala e "
                       "sulla griglia, legato, ottico (segue la linea) o col ritmo della mano")
    fill_mode: EnumProperty(name="Forme piene", items=FILL_MODES, default="TONAL",
                            update=_sound_changed,
                            description="Come suonano le forme piene: tutte le note della "
                            "scala che coprono, o rumore tra il bordo sotto e quello sopra")
    glide: FloatProperty(name="Tempo di legato", default=0.12, min=0.01, max=1.0,
                         subtype="TIME_ABSOLUTE", unit="TIME_ABSOLUTE",
                         description="Durata dello scivolamento da una nota all'altra",
                         update=_sound_changed)
    legato_gap: FloatProperty(name="Unisci tratti entro (battiti)", default=1.0, min=0.0,
                              max=8.0, step=25,
                              description="Nelle letture legate, i tratti dello stesso "
                              "strumento più vicini di così diventano una sola voce che "
                              "scivola nella pausa (0 = solo quelli che si toccano)",
                              update=_sound_changed)
    legato_strength: FloatProperty(
        name="Forza del legato", default=1.0, min=0.0, max=1.0, subtype="FACTOR",
        update=_sound_changed,
        description="100% = le note si legano senza riattacco; più basso, il suono cala "
        "prima di ogni nota nuova e la riattacca (0% = ogni nota staccata), mentre "
        "l'altezza continua a scivolare")
    delay_mix: FloatProperty(name="Eco", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                             update=_sound_changed,
                             description="Quanto si sente l'eco: le ripetizioni del suono a "
                             "tempo")
    delay_beats: FloatProperty(name="Tempo eco (battiti)", default=0.75, min=0.125, max=4.0,
                               step=12.5, update=_sound_changed,
                               description="Distanza tra due ripetizioni dell'eco, in battiti")
    delay_feedback: FloatProperty(name="Ripetizioni", default=0.35, min=0.0, max=0.9,
                                  subtype="FACTOR", update=_sound_changed,
                                  description="Quanto a lungo l'eco continua a ripetersi")
    reverb_mix: FloatProperty(name="Riverbero", default=0.0, min=0.0, max=1.0,
                              subtype="FACTOR", update=_sound_changed,
                              description="Quanto si sente la stanza intorno al suono")
    reverb_size: FloatProperty(name="Ampiezza stanza", default=0.5, min=0.0, max=1.0,
                               subtype="FACTOR", update=_sound_changed,
                               description="Grandezza della stanza: piccola e asciutta o "
                               "grande e lunga")
    lofi: FloatProperty(name="Lo-fi", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                        update=_sound_changed,
                        description="Suono rovinato come un vecchio campionatore o una radio: "
                        "meno bit, meno acuti e un po' di fruscio")
    # Performance effects (effects.apply_performance): their amounts can be keyed.
    varispeed: FloatProperty(
        name="Velocità (semitoni)", default=0.0, min=-36.0, max=24.0, soft_min=-24.0,
        soft_max=12.0, update=_performance_changed("varispeed"),
        description="Come un giradischi o un nastro: altezza e tempo cambiano insieme "
        "(+12 = il doppio più veloce e un'ottava sopra). Con i keyframe fa glissandi")
    vinyl_amount: FloatProperty(
        name="Frenata", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
        update=_performance_changed("vinyl_amount"),
        description="Quanto rallenta il disco (100% = si ferma). Animalo da 0 a 100% "
                    "dove vuoi lo stop")
    vinyl_mode: EnumProperty(name="Quando", items=VINYL_MODES, default="CYCLE",
                             update=_sound_changed,
                             description="Quando il disco frena: alla fine di ogni battuta, o "
                             "seguendo la curva della Quantità")
    vinyl_beats: FloatProperty(name="Durata (battiti)", default=1.0, min=0.125, max=8.0,
                               step=25, update=_sound_changed,
                               description="Quanto dura la frenata, alla fine del ciclo")
    vinyl_every: FloatProperty(name="Ogni (battiti)", default=4.0, min=0.25, max=64.0,
                               step=25, update=_sound_changed,
                               description="Il disco frena alla fine di ogni ciclo di "
                               "tanti battiti (4 = ogni battuta) e riparte col successivo")
    repeat_mix: FloatProperty(
        name="Ripetitore", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
        update=_performance_changed("repeat_mix"),
        description="Quanto si sente il frammento ripetuto. Con i keyframe: dove sale da "
                    "0 il frammento sotto la testina viene catturato e ripetuto")
    repeat_beats: FloatProperty(
        name="Frammento (battiti)", default=0.25, min=1.0 / 32.0, max=4.0, step=5,
        update=_performance_changed("repeat_beats"),
        description="Lunghezza del frammento ripetuto, a scatti di potenze di due: "
                    "1 = un quarto, 0.5 = un ottavo, 0.25 = un sedicesimo...")
    repeat_every: FloatProperty(name="Cattura ogni (battiti)", default=4.0, min=0.25,
                                max=64.0, step=25, update=_sound_changed,
                                description="Ogni quanti battiti si cattura un frammento "
                                "nuovo mentre il Ripetitore resta acceso")
    gate_depth: FloatProperty(
        name="Profondità", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
        update=_performance_changed("gate_depth"),
        description="Quanto scende il volume (100% = fino al silenzio)")
    gate_beats: FloatProperty(
        name="Ciclo (battiti)", default=0.25, min=1.0 / 16.0, max=4.0, step=5,
        update=_performance_changed("gate_beats"),
        description="Durata di un ciclo: 0.25 = sedicesimi, 0.5 = ottavi, 1 = quarti")
    gate_shape: EnumProperty(name="Forma", items=GATE_SHAPES, default="SQUARE",
                             update=_sound_changed,
                             description="Gate: si apre e si chiude di colpo. Tremolo: onda "
                             "morbida. Pompa: come un sidechain sulla cassa")
    # Colour effects (0.0.53, color_fx.py): on with their checkbox (use_*).
    distortion: FloatProperty(name="Spinta", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                              update=_sound_changed,
                              description="Quanto il suono è spinto dentro la distorsione")
    distortion_kind: EnumProperty(name="Tipo", items=color_fx.DISTORTIONS, default="TAPE",
                                  update=_sound_changed,
                                  description="Il carattere della distorsione, dal nastro "
                                  "caldo al fuzz sporco")
    distortion_tone: FloatProperty(name="Tono", default=0.6, min=0.0, max=1.0,
                                   subtype="FACTOR", update=_sound_changed,
                                   description="Scuro (0) o brillante (1)")
    mod_kind: EnumProperty(name="Tipo", items=color_fx.MODULATIONS, default="CHORUS",
                           update=_sound_changed,
                           description="Chorus allarga e raddoppia, Flanger fa un fruscio di "
                           "jet, Phaser un'onda che gira")
    mod_mix: FloatProperty(name="Quantità", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                           update=_sound_changed,
                           description="Quanto suono modulato si sente")
    mod_rate: FloatProperty(name="Velocità (Hz)", default=0.6, min=0.02, max=10.0,
                            soft_max=4.0, update=_sound_changed,
                            description="Quante volte al secondo l'effetto va e torna")
    mod_depth: FloatProperty(name="Profondità", default=0.6, min=0.0, max=1.0,
                             subtype="FACTOR", update=_sound_changed,
                             description="Quanto lontano va la modulazione")
    mod_feedback: FloatProperty(name="Risonanza", default=0.4, min=-0.9, max=0.9,
                                update=_sound_changed,
                                description="Flanger e phaser: quanto il suono rientra "
                                "nell'effetto (più metallico)")
    vocal_kind: EnumProperty(name="Vocale", items=color_fx.VOCALS, default="A",
                             update=_sound_changed,
                             description="La vocale che il suono dice, oppure Parla (le "
                             "vocali si susseguono) o Sott'acqua")
    vocal_mix: FloatProperty(name="Quantità", default=1.0, min=0.0, max=1.0,
                             subtype="FACTOR", update=_sound_changed,
                             description="Quanto suono filtrato dalla vocale si sente")
    vocal_rate: FloatProperty(name="Velocità (Hz)", default=1.0, min=0.05, max=8.0,
                              update=_sound_changed,
                              description="Parla: vocali al secondo. Sott'acqua: velocità "
                              "delle onde")
    vocal_shift: FloatProperty(name="Gola (semitoni)", default=0.0, min=-12.0, max=12.0,
                               update=_sound_changed,
                               description="Sposta le formanti: in su una gola piccola "
                               "(cartone animato), in giù una gola grande (orco)")
    pitch_shift: FloatProperty(name="Semitoni", default=12.0, min=-24.0, max=24.0,
                               step=100, update=_sound_changed,
                               description="Alza o abbassa il livello senza cambiarne "
                               "la durata (12 = un'ottava)")
    pitch_mix: FloatProperty(name="Quantità", default=1.0, min=0.0, max=1.0,
                             subtype="FACTOR", update=_sound_changed,
                             description="100% = solo il suono spostato; meno, si sente "
                             "anche l'originale (armonizzatore)")
    # Clouds and frozen sounds (0.0.63, grain_fx.py): on with their checkbox (use_*).
    grain_mix: FloatProperty(name="Quantità", default=0.5, min=0.0, max=1.0, subtype="FACTOR",
                             update=_sound_changed,
                             description="Quanta nuvola di grani si sente al posto del suono")
    grain_beats: FloatProperty(name="Ritardo (battiti)", default=0.5, min=0.0625, max=8.0,
                               step=25, update=_sound_changed,
                               description="Quanto dopo il suono arrivano i grani, in battiti")
    grain_size: FloatProperty(name="Grano (s)", default=0.08, min=0.01, max=0.5,
                              step=1, precision=3, update=_sound_changed,
                              description="Durata di un grano: corti fanno un ronzio "
                              "granuloso, lunghi una nuvola morbida")
    grain_pitch: FloatProperty(name="Intonazione (semitoni)", default=0.0, min=-24.0,
                               max=24.0, step=100, update=_sound_changed,
                               description="I grani più acuti o più gravi; con il Feedback "
                               "salgono o scendono a ogni giro, come una scala infinita")
    grain_spray: FloatProperty(name="Spray", default=0.3, min=0.0, max=1.0, subtype="FACTOR",
                               update=_sound_changed,
                               description="Quanto i grani sono sparpagliati nel tempo "
                               "(fino a un quarto di secondo): destra e sinistra diverse")
    grain_feedback: FloatProperty(name="Feedback", default=0.3, min=0.0, max=0.9,
                                  subtype="FACTOR", update=_sound_changed,
                                  description="Quanta nuvola rientra nei grani: più è alto, "
                                  "più la nuvola dura dopo le note")
    freeze_mix: FloatProperty(name="Quantità", default=1.0, min=0.0, max=1.0,
                              subtype="FACTOR", update=_sound_changed,
                              description="Quanto suono congelato si sente. Animala per "
                              "congelare solo alcuni momenti")
    freeze_beats: FloatProperty(name="Ogni (battiti)", default=4.0, min=0.25, max=32.0,
                                step=25, update=_sound_changed,
                                description="Ogni quanti battiti si fa una nuova foto del "
                                "suono: in ogni periodo il suono è fotografato appena "
                                "comincia e tenuto fino al periodo dopo")
    freeze_smear: FloatProperty(name="Morbidezza", default=0.3, min=0.0, max=1.0,
                                subtype="FACTOR", update=_sound_changed,
                                description="Fonde nella foto anche l'istante prima: un "
                                "suono tenuto più morbido e meno ronzante")
    # Dinamica e Stereo (effects.eq, effects.compressor, effects.stereo), as in the web app.
    eq_low: FloatProperty(name="Bassi", default=0.0, min=-15.0, max=15.0, step=50, precision=1,
                          update=_sound_changed,
                          description="Più o meno bassi (dB): uno scaffale sotto i 200 Hz")
    eq_mid: FloatProperty(name="Medi", default=0.0, min=-15.0, max=15.0, step=50, precision=1,
                          update=_sound_changed,
                          description="Più o meno medi (dB), attorno alla Frequenza dei medi")
    eq_mid_hz: FloatProperty(name="Frequenza dei medi", default=1000.0, min=200.0, max=5000.0,
                             step=5000, precision=0, update=_sound_changed,
                             description="Dove agiscono i Medi, in Hz")
    eq_high: FloatProperty(name="Alti", default=0.0, min=-15.0, max=15.0, step=50, precision=1,
                           update=_sound_changed,
                           description="Più o meno alti (dB): uno scaffale sopra i 5 kHz")
    comp_threshold: FloatProperty(name="Soglia", default=-18.0, min=-48.0, max=0.0, step=50,
                                  precision=1, update=_sound_changed,
                                  description="Sopra questo livello (dB) il suono viene abbassato")
    comp_ratio: FloatProperty(name="Rapporto", default=4.0, min=1.0, max=20.0, step=10,
                              precision=1, update=_sound_changed,
                              description="Quanto viene abbassato: 4 = per 4 dB sopra la soglia "
                              "ne esce 1")
    comp_attack: FloatProperty(name="Attacco (ms)", default=10.0, min=0.5, max=100.0,
                               precision=1, update=_sound_changed,
                               description="Quanto in fretta interviene")
    comp_release: FloatProperty(name="Rilascio (ms)", default=150.0, min=20.0, max=1000.0,
                                precision=0, update=_sound_changed,
                                description="Quanto in fretta lascia andare")
    comp_mix: FloatProperty(name="Quantità", default=1.0, min=0.0, max=1.0, subtype="FACTOR",
                            update=_sound_changed,
                            description="Quanto suono compresso si sente (sotto il 100%: "
                            "compressione parallela)")
    stereo_width: FloatProperty(name="Larghezza", default=1.5, min=0.0, max=2.0,
                                subtype="FACTOR", update=_sound_changed,
                                description="0 = mono, 1 = com'è, 2 = due volte più largo")
    stereo_pan: FloatProperty(name="Autopan", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                              update=_sound_changed,
                              description="Il suono va da un lato all'altro e torna, a tempo")
    stereo_pan_beats: FloatProperty(name="Giro (battiti)", default=2.0, min=0.0625, max=4.0,
                                    update=_sound_changed,
                                    description="Ogni quanti battiti l'autopan fa un giro")
    harmony: EnumProperty(name="Armonia", items=[(i, l, d) for i, l, d, _ in music.HARMONIES],
                          default="OFF", update=_sound_changed,
                          description="Aggiunge voci che accompagnano le note disegnate, "
                          "sempre dentro la scala della composizione")
    note_repeat: BoolProperty(name="Ripeti nota", default=False, update=_sound_changed,
                              description="Una nota tenuta di uno strumento registrato (chitarre, "
                              "arpe...) viene pizzicata di nuovo a tempo, come nella web app. "
                              "Spento: suona una volta sola, come è stata registrata")
    note_repeat_beats: EnumProperty(name="Ogni", default="0.5", update=_sound_changed,
                                    items=[("0.125", "1/32", "Un trentaduesimo di battuta"),
                                           ("0.25", "1/16", "Un sedicesimo di battuta"),
                                           ("0.5", "1/8", "Un ottavo di battuta"),
                                           ("1", "1/4", "Un battito"),
                                           ("2", "1/2", "Due battiti")],
                                    description="Ogni quanto la nota tenuta si ripete")
    note_repeat_fade: FloatProperty(name="Sfuma", default=0.0, min=0.0, max=1.0,
                                    subtype="FACTOR", update=_sound_changed,
                                    description="Ogni ripetizione un po' più piano, fino al "
                                    "silenzio alla fine della nota")
    canon_voices: IntProperty(name="Voci del canone", default=1, min=1, max=4,
                              description="Il livello si ripete in altre voci che entrano una "
                              "dopo l'altra (1 = nessun canone)", update=_sound_changed)
    canon_delay: FloatProperty(name="Entrata (battiti)", default=4.0, min=0.25, max=32.0,
                               step=25, description="Battiti tra l'entrata di una voce e "
                               "la successiva", update=_sound_changed)
    canon_transpose: IntProperty(name="Trasposizione (semitoni)", default=0, min=-24, max=24,
                                 description="Ogni voce è trasposta rispetto alla precedente "
                                 "(12 = un'ottava sopra, -5 = una quarta sotto…)",
                                 update=_sound_changed)
    settings_version: IntProperty(default=0, options={"HIDDEN"})
    clip_volume: FloatProperty(
        name="Volume clip", default=1.0, min=0.0, max=10.0, soft_max=2.0,
        update=lambda self, context: apply_layer_mix(self.id_data, self),
        description="Volume della clip del livello nel Video Sequencer (lo stesso valore: "
        "cambiandolo nel Sequencer cambia qui). Vale anche negli export")
    clip_pan: FloatProperty(
        name="Pan", default=0.0, min=-1.0, max=1.0,
        update=lambda self, context: apply_layer_mix(self.id_data, self),
        description="Bilanciamento sinistra/destra della clip del livello nel Video "
        "Sequencer (lo stesso valore). Vale anche negli export")
    pan_percent: FloatProperty(
        name="Pan", min=0.0, max=100.0, precision=0, get=_get_pan_percent,
        set=_set_pan_percent,
        description="Sinistra / destra: 0 = tutto a sinistra, 50 = al centro, 100 = tutto "
        "a destra (è il Pan della clip del livello nel Video Sequencer)")
    color: EnumProperty(name="Colore", items=LAYER_COLOR_ITEMS, default="NONE",
                        update=_color_changed,
                        description="Colore del livello: la sua strip nel Video Sequencer "
                        "prende lo stesso colore")
    color_assigned: BoolProperty(default=False, options={"HIDDEN"},
                                 description="Il colore è già stato scelto (a mano o in "
                                 "automatico)")

    # Effects switched on and off by the checkbox in their panel header.
    use_echo: BoolProperty(name="Eco", default=False,
                           update=_switch_on("use_echo", "delay_mix", 0.3),
                           description="Ripete il suono del livello a tempo")
    use_reverb: BoolProperty(name="Riverbero", default=False,
                             update=_switch_on("use_reverb", "reverb_mix", 0.3),
                             description="Il livello suona in una stanza (l'ambiente si "
                             "sceglie nel pannello Mix)")
    use_lofi: BoolProperty(name="Lo-fi", default=False,
                           update=_switch_on("use_lofi", "lofi", 0.4),
                           description="Suono sporco, come un vecchio campionatore")
    use_varispeed: BoolProperty(name="Varispeed", default=False, update=_sound_changed,
                                description="Cambia la velocità del livello come un "
                                "giradischi: altezza e tempo insieme")
    use_vinyl: BoolProperty(name="Stop disco", default=False,
                            update=_switch_on("use_vinyl", "vinyl_amount", 1.0),
                            description="Il disco rallenta fino a fermarsi alla fine di "
                            "ogni battuta, o dove lo animi")
    use_repeat: BoolProperty(name="Ripetitore", default=False,
                             update=_switch_on("use_repeat", "repeat_mix", 1.0),
                             description="Ripete a tempo un frammento (stutter), come "
                             "Beat Repeat o il pad DJ di GarageBand")
    use_gate: BoolProperty(name="Gate / Tremolo", default=False,
                           update=_switch_on("use_gate", "gate_depth", 1.0),
                           description="Il volume si apre e si chiude a tempo")
    use_distortion: BoolProperty(name="Distorsione", default=False, update=_sound_changed,
                                 description="Saturazione, overdrive, fuzz o wavefolder")
    use_modulation: BoolProperty(name="Modulazione", default=False, update=_sound_changed,
                                 description="Chorus, flanger o phaser")
    use_vocal: BoolProperty(name="Voce", default=False, update=_sound_changed,
                            description="Il suono dice una vocale, parla o va sott'acqua")
    use_pitch: BoolProperty(name="Intonazione", default=False, update=_sound_changed,
                            description="Più acuto o più grave senza cambiare la durata")
    use_grain: BoolProperty(name="Grani", default=False, update=_sound_changed,
                            description="Grain delay: il suono si sbriciola in grani che "
                            "arrivano dopo, sparpagliati, e diventano una nuvola")
    use_freeze: BoolProperty(name="Freeze", default=False, update=_sound_changed,
                             description="Congela lo spettro del suono e lo tiene sospeso, "
                             "con una nuova foto ogni tot battiti")
    use_eq: BoolProperty(name="EQ", default=False, update=_sound_changed,
                         description="Equalizzatore a tre bande: più o meno bassi, medi e alti")
    use_comp: BoolProperty(name="Compressore", default=False,
                           update=_switch_on("use_comp", "comp_mix", 1.0),
                           description="Avvicina i suoni forti e quelli piano: più presente e "
                           "più uniforme")
    use_stereo: BoolProperty(name="Stereo", default=False, update=_sound_changed,
                             description="Più largo o più stretto, e l'autopan a tempo")
    use_canon: BoolProperty(name="Canone", default=False,
                            update=_switch_on("use_canon", "canon_voices", 2),
                            description="Il livello si ripete in altre voci che entrano una "
                            "dopo l'altra")

    # DJ filter (effects.dj_filter): its cutoff and resonance are the X and Y of the pad.
    use_filter: BoolProperty(name="Filtro", default=False,
                             update=_switch_on("use_filter", "filter_mix", 1.0),
                             description="Filtro da DJ: taglia gli acuti (passa basso), i "
                             "bassi (passa alto) o tutto tranne una banda; Cutoff e Risonanza "
                             "si animano con i keyframe o si suonano sul pad XY")
    filter_type: EnumProperty(name="Tipo", items=FILTER_TYPE_ITEMS, default="LOWPASS",
                              update=_sound_changed,
                              description="Passa basso taglia gli acuti, passa alto i bassi, "
                              "passa banda tiene solo il centro")
    filter_cutoff: FloatProperty(
        name="Cutoff", default=0.5, min=0.0, max=1.0, subtype="FACTOR", update=_sound_changed,
        description="Frequenza di taglio, da 20 Hz (0) a 20 kHz (1) in scala logaritmica: "
        "è la X del pad")
    filter_hz: FloatProperty(
        name="Cutoff (Hz)", min=20.0, max=20000.0, precision=0, get=_get_filter_hz,
        set=_set_filter_hz, description="La frequenza di taglio in Hz (è lo stesso Cutoff)")
    filter_resonance: FloatProperty(
        name="Risonanza", default=0.2, min=0.0, max=1.0, subtype="FACTOR",
        update=_sound_changed,
        description="Quanto suona la frequenza di taglio: alta, il filtro fischia (la Y "
        "del pad)")
    filter_mix: FloatProperty(name="Mix", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                              update=_sound_changed,
                              description="Quanto suono filtrato (il resto passa com'è)")

    # Non-destructive modifiers, as in the web app (layer_mods.py).
    use_array: BoolProperty(name="Array", default=False, update=_mods_changed,
                            description="Ripete il tratto ogni tot battiti, anche salendo "
                            "di grado")
    array_count: IntProperty(name="Copie", default=4, min=1, max=64, soft_max=16,
                             update=_mods_changed, description="Quante volte c'è il tratto "
                             "(1 = solo l'originale)")
    array_fill: BoolProperty(name="Riempi il loop", default=False, update=_mods_changed,
                             description="Tante copie quante ne stanno fino alla fine del loop")
    array_beats: FloatProperty(name="Ogni (battiti)", default=1.0, min=-64.0, max=64.0,
                               soft_min=0.0, soft_max=16.0, step=25, update=_mods_changed,
                               description="Battiti tra una copia e la successiva")
    array_pitch: IntProperty(name="Sali di", default=0, min=-24, max=24,
                             update=_mods_changed,
                             description="Ogni copia sale (o scende) di tanto rispetto "
                             "alla precedente")
    array_unit: EnumProperty(name="Unità", items=PITCH_UNITS, default="SCALE",
                             update=_mods_changed,
                             description="Altezza in gradi della scala della composizione o "
                             "in semitoni")
    array_decay: FloatProperty(name="Smorza", default=0.0, min=0.0, max=0.95,
                               subtype="FACTOR", update=_mods_changed,
                               description="Ogni copia è più piano della precedente (eco "
                               "disegnato)")

    use_mirror: BoolProperty(name="Simmetria", default=False, update=_mods_changed,
                             description="Specchia nel tempo (retrogrado) o in altezza "
                             "(inversione)")
    mirror_time: BoolProperty(name="Nel tempo", default=True, update=_mods_changed,
                              description="Retrogrado: il tratto suona al contrario")
    mirror_pitch: BoolProperty(name="In altezza", default=False, update=_mods_changed,
                               description="Inversione: le note acute diventano gravi")
    mirror_keep: BoolProperty(name="Tieni l'originale", default=True, update=_mods_changed,
                              description="Suona anche il tratto non specchiato")
    mirror_time_center: FloatProperty(name="Centro nel tempo", default=0.5, min=0.0, max=1.0,
                                      subtype="FACTOR", update=_mods_changed,
                                      description="Dove sta lo specchio, dall'inizio "
                                      "(0) alla fine (1) del loop")
    mirror_pitch_center: FloatProperty(name="Centro in altezza", default=0.5, min=0.0,
                                       max=1.0, subtype="FACTOR", update=_mods_changed,
                                       description="Dove sta lo specchio, dal fondo (0) "
                                       "alla cima (1) della tavola")

    use_transpose: BoolProperty(name="Trasponi", default=False, update=_mods_changed,
                                description="Sposta tutto in alto o in basso")
    transpose_steps: IntProperty(name="Di", default=2, min=-36, max=36, update=_mods_changed,
                                 description="Di quanto spostare in alto (positivo) o in "
                                 "basso (negativo)")
    transpose_unit: EnumProperty(name="Unità", items=PITCH_UNITS, default="SCALE",
                                 update=_mods_changed,
                                 description="Spostamento in gradi della scala della "
                                 "composizione o in semitoni")

    use_fade: BoolProperty(name="Fade", default=False, update=_mods_changed,
                           description="Il tratto parte o finisce sottile: il volume "
                           "cresce o cala")
    fade_direction: EnumProperty(name="Direzione", items=FADE_DIRECTIONS, default="IN",
                                 update=_mods_changed,
                                 description="Il volume cresce (In), cala (Out) o cresce e "
                                 "poi cala")
    fade_scope: EnumProperty(name="Su", items=FADE_SCOPES, default="STROKE",
                             update=_mods_changed,
                             description="Ogni tratto ha il suo fade, o un fade solo su tutto "
                             "il livello")
    fade_length: FloatProperty(name="Lunghezza", default=0.5, min=0.02, max=1.0,
                               subtype="FACTOR", update=_mods_changed,
                               description="Quanta parte del tratto (o del loop) dura il fade")
    fade_minimum: FloatProperty(name="Volume minimo", default=0.05, min=0.0, max=1.0,
                                subtype="FACTOR", update=_mods_changed,
                                description="Il volume più basso del fade (0 = silenzio)")

    use_noise: BoolProperty(name="Noise", default=False, update=_mods_changed,
                            description="Piccole imperfezioni casuali di altezza, volume e "
                            "tempo, come il modificatore Noise di Blender")
    noise_pitch: FloatProperty(name="Altezza (semitoni)", default=0.15, min=0.0, max=12.0,
                               soft_max=2.0, update=_mods_changed,
                               description="Quanto l'altezza delle note trema a caso, in "
                               "semitoni")
    noise_width: FloatProperty(name="Volume", default=0.25, min=0.0, max=1.0,
                               subtype="FACTOR", update=_mods_changed,
                               description="Quanto cambia lo spessore (il volume)")
    noise_time: FloatProperty(name="Tempo (battiti)", default=0.04, min=0.0, max=1.0,
                              step=1, update=_mods_changed,
                              description="Ogni tratto anticipa o ritarda al massimo di tanto")
    noise_scale: FloatProperty(name="Frequenza", default=6.0, min=0.1, max=32.0,
                               update=_mods_changed,
                               description="Oscillazioni per battito: più alta = più fitta")
    noise_seed: IntProperty(name="Seme", default=1, min=0, max=9999, update=_mods_changed,
                            description="Un altro seme dà altre imperfezioni")

    # The Voce instrument (voice.py): what the layer's voice sings or says, and how.
    voice_text: StringProperty(
        name="Testo", default="", update=_sound_changed,
        description="Le parole della voce: una sillaba per nota, da sinistra a destra (le note "
        "in più cantano \"la\"). Un trattino da solo (-) tiene la vocale su un'altra nota. "
        "Nel Parlato ogni tratto dice la frase successiva")
    voice_mode: EnumProperty(name="Voce", items=voice.MODES, default="SING",
                             update=_sound_changed,
                             description="Canto: una sillaba per nota. Parlato: ogni tratto "
                             "dice una frase")
    voice_language: EnumProperty(
        name="Lingua", items=voice.LANGUAGES, default="IT", update=_sound_changed,
        description="Come leggere il testo. Coreano, giapponese (kana) e russo si riconoscono "
        "dalla scrittura, in qualunque lingua")
    voice_female: FloatProperty(name="Donna", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                                update=_sound_changed,
                                description="Da voce maschile (0) a femminile (1)")
    voice_child: FloatProperty(name="Bambino", default=0.0, min=0.0, max=1.0,
                               subtype="FACTOR", update=_sound_changed,
                               description="Da voce adulta (0) a voce di bambino (1)")
    voice_vibrato: FloatProperty(name="Vibrato (cent)", default=35.0, min=0.0, max=150.0,
                                 update=_sound_changed,
                                 description="Vibrato sulle note tenute, in centesimi di "
                                 "semitono")


LAYER_MOD_PROPS = ("use_array", "use_mirror", "use_transpose", "use_fade", "use_noise")


class GP2M_Effects(bpy.types.PropertyGroup):
    """Effects of one instrument (material), applied before the layer effects."""

    delay_mix: FloatProperty(name="Eco", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                             update=_sound_changed,
                             description="Quanto si sente l'eco: le ripetizioni del suono a "
                             "tempo")
    delay_beats: FloatProperty(name="Tempo eco (battiti)", default=0.75, min=0.125, max=4.0,
                               step=12.5, update=_sound_changed,
                               description="Distanza tra due ripetizioni dell'eco, in battiti")
    delay_feedback: FloatProperty(name="Ripetizioni", default=0.35, min=0.0, max=0.9,
                                  subtype="FACTOR", update=_sound_changed,
                                  description="Quanto a lungo l'eco continua a ripetersi")
    reverb_mix: FloatProperty(name="Riverbero", default=0.0, min=0.0, max=1.0,
                              subtype="FACTOR", update=_sound_changed,
                              description="Quanto si sente la stanza intorno al suono")
    reverb_size: FloatProperty(name="Ampiezza stanza", default=0.5, min=0.0, max=1.0,
                               subtype="FACTOR", update=_sound_changed,
                               description="Grandezza della stanza: piccola e asciutta o "
                               "grande e lunga")
    lofi: FloatProperty(name="Lo-fi", default=0.0, min=0.0, max=1.0, subtype="FACTOR",
                        update=_sound_changed,
                        description="Suono rovinato come un vecchio campionatore o una radio: "
                        "meno bit, meno acuti e un po' di fruscio")
    # The checkboxes in the headers, as for the layer effects (animix.FX_GATES): an
    # effect is heard only when it is on. Files saved before 0.0.60 had none: an amount
    # above zero meant on (see migrate_instrument_fx).
    use_echo: BoolProperty(name="Eco", default=False, update=_sound_changed,
                           description="Ripete il suono dello strumento a tempo")
    use_reverb: BoolProperty(name="Riverbero", default=False, update=_sound_changed,
                             description="Lo strumento suona in una stanza (l'ambiente si "
                             "sceglie in Mix)")
    use_lofi: BoolProperty(name="Lo-fi", default=False, update=_sound_changed,
                           description="Suono sporco, come un vecchio campionatore")


INSTRUMENT_FX_GATES = (("delay_mix", "use_echo"), ("reverb_mix", "use_reverb"),
                       ("lofi", "use_lofi"))


def migrate_instrument_fx(material):
    """Instrument effects saved before their checkboxes: an amount above zero whose
    checkbox was never set turns it on, so the file sounds as it did."""
    fx = getattr(material, "gp2m_fx", None)
    if fx is None:
        return
    for amount, gate in INSTRUMENT_FX_GATES:
        if getattr(fx, amount) > 0 and not fx.is_property_set(gate):
            setattr(fx, gate, True)


SCOPE_ITEMS = (
    ("INSTRUMENT", "Strumento", "Lo strumento attivo del livello: suono, volume ed effetti",
     "SPEAKER", 0),
    ("LAYER", "Livello", "Il livello attivo: lettura, voce, modificatori ed effetti",
     "OUTLINER_DATA_GP_LAYER", 1),
    ("MIXER", "Mixer", "Volume e pan del livello attivo e del suo gruppo, Solo e muto",
     "OPTIONS", 2),
)


SAMPLE_RATES = (("44100", "44.1 kHz", ""), ("48000", "48 kHz", ""))


ROOM_ITEMS = (
    ("HALL", "Sala", "Il riverbero sintetico (la sua grandezza si regola)"),
    ("ROOM", "Stanza", "Un soggiorno registrato (HybridReverb2, CC BY-SA 4.0)"),
    ("CONCERT", "Auditorium", "Una grande sala da concerto registrata (HybridReverb2)"),
    ("CHURCH", "Chiesa", "Una chiesa registrata, coda lunga (HybridReverb2)"),
)


def _drum_items():
    from . import beat
    number = synth.ENUM_NUMBERS
    return [(ident, label, description) if not ident else
            (ident, label, description, "NONE",
             EMPTY_LANE_NUMBER if ident == beat.EMPTY else number[ident])
            for ident, label, description in beat.drum_items()]


EMPTY_LANE_NUMBER = 99999  # "Vuota": a number no instrument will take


DRUM_ITEMS = _drum_items()  # kept here: Blender keeps no copy of the items


def _range_changed(self, context):
    """Lowest note and octaves: C4 to C5 (the origin's octave) always stays."""
    from . import beat, board
    if self.origin_version >= board.ORIGIN_VERSION and not beat.is_beat(self):
        board._fit_anchor(self)
    _board_changed(self, context)


def _lanes_changed(self, _context):
    from . import beat
    if self.kind == beat.BEAT:
        ensure_lanes(self)
    _board_changed(self, _context)


def ensure_lanes(settings):
    """One item of ``lane_drums`` per lane (new lanes start empty, "Vuota")."""
    from . import beat
    items = settings.lane_drums
    count = beat.lane_count(settings)
    while len(items) < count:
        used = {item.drum for item in items}
        items.add().drum = beat.default_drum(len(items), used)


_quiet_lanes = False  # several lanes change together (set_lanes): none is heard


def set_lanes(settings, drums):
    """Give every lane its percussion, without playing them one by one."""
    global _quiet_lanes
    _quiet_lanes = True
    try:
        for item, drum in zip(settings.lane_drums, drums):
            if item.drum != drum:
                item.drum = drum
    finally:
        _quiet_lanes = False


def _lane_drum_changed(self, context):
    """A percussion chosen for a lane is heard at once (as in the instrument menus)."""
    _board_changed(self, context)
    from . import beat
    if _quiet_lanes or bpy.app.background or beat.is_empty(self.drum):
        return
    try:
        from . import keyboard
        keyboard.preview(self.drum, again=True)
    except Exception as error:  # noqa: BLE001 - choosing must never fail
        print(f"[Doodle Music] anteprima non suonata: {error!r}")


class GP2M_Lane(bpy.types.PropertyGroup):
    """One lane of a Bit composition: the percussion it plays."""

    drum: EnumProperty(name="Percussione", items=DRUM_ITEMS, default="KICK",
                       update=_lane_drum_changed,
                       description="La percussione di questa corsia: ogni tratto nella corsia "
                       "la suona, a qualunque altezza")


class GP2M_KeyChange(bpy.types.PropertyGroup):
    """A key change of a composition: from its bar on, the drawing snaps to another
    scale and tonic (a chord of a progression, or a modulation)."""

    bar: FloatProperty(name="Battuta", default=1.0, min=1.0, max=999.0, step=25, precision=2,
                       update=_board_changed,
                       description="Da quale battuta vale (1 = l'inizio del loop; battute "
                       "di 4 battiti al BPM della composizione). 2,5 = a metà della "
                       "seconda battuta")
    scale: EnumProperty(name="Scala", items=music.SCALE_ITEMS,
                        default="MAJOR", update=_board_changed,
                        description="La scala, o l'accordo, su cui cadono le note da qui")
    root: EnumProperty(name="Tonica", items=[(n, n, "") for n in music.NOTE_NAMES],
                       default="C", update=_board_changed,
                       description="La nota da cui parte la scala")


class GP2M_CompositionSettings(bpy.types.PropertyGroup):
    is_composition: BoolProperty(default=False)
    channel: IntProperty(name="Canale Sequencer", default=0, min=0, max=128,
                         description="Canale del Video Sequencer della composizione: la sua "
                         "strip audio, o la meta-clip con dentro i livelli "
                         "(0 = scegli automaticamente il primo libero)",
                         update=_arrangement_changed)
    start_delay: FloatProperty(
        name="Parte dopo (s)", default=0.0, min=0.0, max=3600.0, subtype="TIME_ABSOLUTE",
        unit="TIME_ABSOLUTE", update=_arrangement_changed,
        description="La composizione parte dopo questi secondi (anche spostando la sua "
        "clip nel Video Sequencer): testina e suono la seguono")
    frame_in: IntProperty(
        name="In", get=_get_frame_in, set=_set_frame_in, options={"SKIP_SAVE"},
        description="Primo fotogramma della composizione nel Video Sequencer: cambiandolo "
        "(o trascinando la sua clip) la composizione si sposta nel tempo, libera come una "
        "clip, senza rifare il suono. Non va prima dell'inizio della scena")
    frame_out: IntProperty(
        name="Out", get=_get_frame_out, set=_set_frame_out, options={"SKIP_SAVE"},
        description="Ultimo fotogramma della composizione: cambiandolo (o trascinando la "
        "fine della clip) la composizione si allunga o si accorcia")
    order: IntProperty(name="Ordine", default=0, min=0, max=999,
                       description="Posizione nella riproduzione 'Una dopo l'altra'",
                       update=_arrangement_changed)
    mute: BoolProperty(name="Muto", default=False,
                       description="Silenzia questa composizione (la tavola resta visibile)",
                       update=_sound_changed)

    bpm: FloatProperty(name="BPM", default=120.0, min=20.0, max=300.0,
                       description="Battiti al minuto: griglia ritmica, quantizzazione ed eco",
                       update=_board_changed)
    length: FloatProperty(name="Durata (s)", default=8.0, min=1.0, max=300.0,
                          description="Durata del loop in secondi", update=_board_changed)
    grid: PointerProperty(type=bpy.types.Object, options={"HIDDEN"},
                          name="Tavola", description="L'oggetto con la griglia della tavola")
    follow_scene: BoolProperty(
        name="Segui In/Out della scena", default=False, update=_follow_changed,
        description="La composizione dura da Start a End della scena: cambiando In e Out "
        "la tavola e il suono si adattano, e cambiando la Durata si sposta l'End della "
        "scena. Con le sezioni da keyframe l'ultima sezione arriva fino all'End. "
        "Ascoltando 'Una dopo l'altra' ogni composizione tiene la sua durata")
    low_note: IntProperty(name="Nota più bassa", default=48, min=12, max=96,
                          description="Nota MIDI della riga più bassa (48 = C3). L'ottava "
                          "del Do centrale (C4), dove sta l'origine, resta sempre: cambiando "
                          "la nota più bassa la tavola cresce o cala in basso e il disegno "
                          "suona le stesse note", update=_range_changed)
    octaves: IntProperty(name="Ottave", default=3, min=1, max=7, update=_range_changed,
                         description="Quante ottave mostra la tavola")
    extra_keys: IntProperty(name="Tasti in più", default=0, min=0, max=11,
                            description="Semitoni sopra le ottave intere (le maniglie delle "
                            "ottave si fermano su ogni tasto)", update=_range_changed)
    origin_version: IntProperty(default=0, options={"HIDDEN"},
                                description="1: l'origine è sul pallino del Do centrale")
    grid_opacity: FloatProperty(name="Opacità griglia", default=1.0, min=0.0, max=1.0,
                                subtype="FACTOR", update=_grid_opacity_changed,
                                description="Opacità della tavola: sfondo, righe, tastiera "
                                "ed etichette (il disegno resta pieno)")
    row_height: FloatProperty(name="Altezza riga", default=0.12, min=0.02, max=1.0,
                              description="Altezza di un semitono sulla tavola",
                              update=_board_changed)
    seconds_width: FloatProperty(name="Larghezza secondo", default=1.0, min=0.1, max=10.0,
                                 description="Larghezza di un secondo sulla tavola",
                                 update=_board_changed)
    show_beats: BoolProperty(name="Mostra battiti", default=True, update=_board_changed,
                             description="Linee dei battiti sulla tavola")
    key_labels: EnumProperty(name="Etichette tasti", items=KEY_LABEL_ITEMS, default="C",
                             update=_board_changed,
                             description="Cosa scrivere sulla tastiera della tavola: niente, "
                             "un pallino su ogni Do, i tasti bianchi o tutte le note")
    kind: EnumProperty(name="Tipo", items=KIND_ITEMS, default="NOTES", update=_lanes_changed,
                       description="Note: la tavola con la tastiera. Ritmica: la tavola del ritmo, "
                       "una percussione per corsia")
    lanes: IntProperty(name="Corsie", default=8, min=1, max=16, update=_lanes_changed,
                       description="Corsie della composizione Bit, una percussione ciascuna "
                       "(le maniglie sopra e sotto ne aggiungono o tolgono una alla volta)")
    lane_drums: CollectionProperty(type=GP2M_Lane, options={"HIDDEN"})
    lane_anchor: IntProperty(default=0, min=0, max=15, options={"HIDDEN"},
                             description="La corsia dell'origine (non si può togliere)")

    scale: EnumProperty(name="Scala", items=music.SCALE_ITEMS,
                        default="CHROMATIC", update=_sound_changed,
                        description="Le note su cui cade il disegno: le righe fuori dalla "
                        "scala vanno sulla nota più vicina")
    root: EnumProperty(name="Tonica", items=[(n, n, "") for n in music.NOTE_NAMES],
                       default="C", update=_sound_changed,
                       description="La nota da cui parte la scala")
    use_key_changes: BoolProperty(
        name="Cambi di tonalità", default=False, update=_board_changed,
        description="Da certe battute il disegno cade su un'altra scala o su un accordo: "
        "una melodia segue un giro di accordi o cambia tonalità. I cambi sono scritti "
        "sopra la tavola")
    key_changes: CollectionProperty(type=GP2M_KeyChange)
    key_change_index: IntProperty(name="Cambio attivo", default=0, min=0)
    time_grid: EnumProperty(name="Quantizzazione ritmica",
                            items=music.TIME_GRID_ITEMS,
                            default="1_16", update=_sound_changed,
                            description="La griglia su cui cadono inizio e fine delle note "
                            "(Libero = dove le hai disegnate)")
    swing: FloatProperty(name="Swing", default=0.0, min=0.0, max=0.5, subtype="FACTOR",
                         description="Ritarda le note sui contrattempi della griglia ritmica",
                         update=_sound_changed)
    quantize_strength: FloatProperty(
        name="Forza quantizzazione", default=1.0, min=0.0, max=1.0, subtype="FACTOR",
        update=_sound_changed,
        description="Quanto le note si spostano verso la griglia ritmica: 100% = sulla "
        "griglia, 50% = a metà strada, 0% = dove le hai disegnate (resta il tuo tempo)")
    show_layer_mods: BoolProperty(name="Mostra sul tratto", default=True,
                                  update=_mods_changed,
                                  description="I modificatori dei livelli (Array, Simmetria, "
                                  "Trasponi, Fade, Noise) cambiano anche il disegno, non solo "
                                  "il suono. I tratti restano come disegnati")
    use_modifiers: BoolProperty(name="Modificatori di Blender", default=False,
                                description="Legge i tratti dopo modificatori come Noise o "
                                "Array (dati valutati) invece dei tratti originali",
                                update=_sound_changed)
    min_note: FloatProperty(name="Nota minima (s)", default=0.06, min=0.0, max=1.0,
                            description="Pezzi di tratto più corti vengono assorbiti dalla "
                            "nota vicina", update=_sound_changed)
    master_volume: FloatProperty(name="Volume", default=0.9, min=0.0, max=2.0,
                                 subtype="FACTOR", update=_sound_changed,
                                 description="Volume di tutta la composizione")
    use_master: BoolProperty(name="Suono finito", default=True,
                             description="Ambiente, compressore, saturazione morbida e "
                             "limiter sul mix: il suono resta pieno, rotondo e non distorce "
                             "mai, qualunque cosa disegni", update=_sound_changed)
    ambience: FloatProperty(name="Ambiente", default=0.25, min=0.0, max=1.0,
                            subtype="FACTOR", description="Quanto si sente la sala comune "
                            "(un riverbero che lega tutti i livelli)", update=_sound_changed)
    room: EnumProperty(name="Ambiente del riverbero", items=ROOM_ITEMS, default="HALL",
                       description="La sala di tutti i riverberi della composizione (livelli, "
                       "strumenti e ambiente comune), come nella web app",
                       update=_sound_changed)
    loop: BoolProperty(name="Loop", default=True,
                       description="Le code (eco, riverbero, note lunghe) rientrano "
                       "dall'inizio del loop",
                       update=_sound_changed)
    use_sections: BoolProperty(name="Sezioni da keyframe", default=False,
                               description="Ogni keyframe del Grease Pencil apre una sezione: "
                               "il suo disegno si ripete in loop fino al keyframe successivo "
                               "(strofa, ritornello…). L'ultima sezione suona un loop",
                               update=_sound_changed)
    auto_update: BoolProperty(name="Aggiornamento automatico", default=True,
                              description="Rigenera il suono a ogni modifica dei tratti")
    auto_active_layer: BoolProperty(
        name="Solo livello attivo", default=False,
        description="L'aggiornamento automatico rigenera solo il livello attivo (quello "
        "che stai disegnando o modificando in Edit / Sculpt Mode): gli altri livelli "
        "tengono il loro suono. Cambi di livelli, strumenti ed effetti rigenerano tutto; "
        "Rigenera aggiorna sempre tutti i livelli. Serve 'Un canale per livello'")
    layer_channels: BoolProperty(
        name="Un canale per livello", default=True,
        description="Ogni livello suona su una sua strip nel Video Sequencer, dentro la "
        "meta-clip della composizione (un solo canale, 'Canale'; Tab per entrarci), con i "
        "suoi effetti: puoi alzarlo, abbassarlo o silenziarlo. Insieme suonano come il mix",
        update=_sound_changed)
    sample_rate: EnumProperty(name="Frequenza", items=SAMPLE_RATES, default="44100",
                              update=_sound_changed,
                              description="Frequenza di campionamento del suono calcolato")


def _instrument_items():
    """Every instrument, by family (see families.py). The numbers are the
    instruments' places in ``synth.INSTRUMENTS``, so .blend files saved by older versions
    (where the list was shorter or in another order) keep their instruments. Built when the
    add-on is registered, after the icons are loaded."""
    from . import families
    number = synth.ENUM_NUMBERS
    items, listed = [], set()

    def item(ident):
        inst = synth.INSTRUMENT_BY_ID[ident]
        listed.add(ident)  # no icon: only the categories have one
        return (ident, inst.label, inst.description, "NONE", number[ident])

    for family in families.ALL:
        items.append(("", family.title, ""))
        items += [item(ident) for ident in families.idents(family)]
    rest = [i.ident for i in synth.INSTRUMENTS if i.ident not in listed]
    if rest:
        items.append(("", "Altri", ""))
        items += [item(ident) for ident in rest]
    return items


INSTRUMENT_ITEMS = []  # filled by build_instrument_items; Blender keeps no copy of them


def build_instrument_items():
    """Fill INSTRUMENT_ITEMS (with the icons): before any class that lists instruments is
    registered."""
    INSTRUMENT_ITEMS[:] = _instrument_items()


def _get_active_layer(gp_data):
    """Index of the active layer, so a UIList can show and set it."""
    active = gp_data.layers.active
    if active is None:
        return -1
    for index, layer in enumerate(gp_data.layers):
        if layer.name == active.name:
            return index
    return -1


def _set_active_layer(gp_data, index):
    layers = gp_data.layers
    if 0 <= index < len(layers):
        from .board import is_board_layer
        if not is_board_layer(layers[index]):
            layers.active = layers[index]

PLAY_MODES = (
    ("TOGETHER", "Tutte insieme", "Tutte le composizioni suonano contemporaneamente"),
    ("SOLO", "Solo l'attiva",
     "Suona solo la composizione attiva (quella su cui stai disegnando)"),
    ("SEQUENCE", "Una dopo l'altra",
     "Le composizioni suonano in fila, nell'ordine indicato da 'Ordine'"),
)


class GP2M_PlaySettings(bpy.types.PropertyGroup):
    """How the compositions of a scene are heard together."""

    mode: EnumProperty(name="Ascolto", items=PLAY_MODES, default="TOGETHER",
                       update=_arrangement_changed,
                       description="Le composizioni della scena suonano insieme o una dopo "
                       "l'altra")
    fit_range: BoolProperty(name="Adatta l'intervallo della scena", default=True,
                            description="Quando le composizioni si allungano o si accorciano la fine "
                            "della scena le segue (così il play va in loop). Start ed End "
                            "cambiati a mano, per esempio nella Timeline, restano come li "
                            "hai messi. Non serve quando le composizioni seguono In/Out "
                            "della scena", update=_fit_range_changed)


TIMELINE_SOURCES = (
    ("EVERYTHING", "Tutto (audio + composizioni)",
     "Ogni suono della scena: le strip audio del Sequencer su qualsiasi canale, gli "
     "Speaker e le composizioni con le loro note"),
    ("ACTIVE", "Composizione attiva", "La composizione attiva (o tutte, se nessuna è attiva)"),
    ("ALL", "Tutte le composizioni", "Tutte le composizioni della scena, al loro posto"),
    ("PICK", "Una composizione", "Solo la composizione scelta qui sotto"),
    ("VSE_MIX", "Mix del Sequencer", "Somma di tutte le strip audio udibili del Sequencer"),
    ("VSE_CHANNEL", "Canale del Sequencer", "Solo le strip audio di un canale"),
    ("SPEAKERS", "Speaker", "I suoni degli oggetti Speaker (strip NLA)"),
)
WAVE_STYLES = (
    ("PEAKS", "Picchi", "Una barra verticale per ogni istante"),
    ("FILLED", "Pieno", "Forma d'onda piena e simmetrica"),
    ("OUTLINE", "Contorno", "Solo il bordo della forma d'onda"),
    ("RMS", "Inviluppo RMS", "Volume medio, più morbido dei picchi"),
    ("NONE", "Nessuna", "Nessuna forma d'onda"),
)


class GP2M_TimelineSettings(bpy.types.PropertyGroup):
    """What is drawn in the Timeline / Dope Sheet."""

    enabled: BoolProperty(name="Mostra suono nella Timeline", default=True,
                          update=_timeline_changed,
                          description="Disegna la forma d'onda dell'audio nella Timeline")
    source: EnumProperty(name="Sorgente", items=TIMELINE_SOURCES, default="EVERYTHING",
                         update=_timeline_changed,
                         description="Quale audio mostrare nella Timeline")
    composition: PointerProperty(name="Composizione", type=bpy.types.Object,
                                 poll=_composition_poll, update=_timeline_changed)
    channel: IntProperty(name="Canale", default=1, min=1, max=128, update=_timeline_changed,
                         description="Il canale del Sequencer da mostrare")
    wave_style: EnumProperty(name="Forma d'onda", items=WAVE_STYLES, default="PEAKS",
                             update=_timeline_changed,
                             description="Come disegnare la forma d'onda")
    show_notes: BoolProperty(name="Note (MIDI)", default=True, update=_timeline_changed,
                             description="Blocchetti delle note, come un piano roll")
    show_optical: BoolProperty(name="Flusso ottico", default=True, update=_timeline_changed,
                               description="Curve di altezza dei tratti in lettura ottica")
    show_lyrics: BoolProperty(name="Testi della Voce", default=True,
                              update=_timeline_changed,
                              description="Le parole cantate (o dette) dalla Voce, come "
                              "sottotitoli in una riga in alto, ognuna sopra la sua nota")
    color_by_layer: BoolProperty(name="Colore del livello", default=True,
                                 update=_timeline_changed,
                                 description="Note e curve prendono il colore del livello "
                                 "(lo stesso della sua strip nel Video Sequencer); spento, "
                                 "o per i livelli senza colore, quello dello strumento")
    height: FloatProperty(name="Altezza", default=1.0, min=0.1, max=1.0, subtype="FACTOR",
                          update=_timeline_changed,
                          description="Quanta altezza della Timeline occupa la forma d'onda")
    opacity: FloatProperty(name="Opacità", default=0.8, min=0.05, max=1.0, subtype="FACTOR",
                           update=_timeline_changed,
                           description="Opacità della forma d'onda nella Timeline")
    audio_color: FloatVectorProperty(name="Colore audio", subtype="COLOR", size=3, min=0.0,
                                     max=1.0, default=(1.0, 0.72, 0.38),
                                     update=_timeline_changed,
                                     description="Forma d'onda dell'audio che non è una "
                                     "composizione (Sequencer, Speaker)")
    wave_color: FloatVectorProperty(name="Colore composizioni", subtype="COLOR", size=3, min=0.0,
                                    max=1.0, default=(0.85, 0.9, 1.0),
                                    update=_timeline_changed,
                                    description="Colore della forma d'onda delle composizioni")


classes = (GP2M_LayerSettings, GP2M_Effects, GP2M_Lane, GP2M_KeyChange,
           GP2M_CompositionSettings,
           GP2M_PlaySettings, GP2M_TimelineSettings)


def register_properties():
    bpy.types.Object.gp2m = PointerProperty(type=GP2M_CompositionSettings)
    bpy.types.Scene.gp2m_play = PointerProperty(type=GP2M_PlaySettings)
    bpy.types.Scene.gp2m_timeline = PointerProperty(type=GP2M_TimelineSettings)
    bpy.types.GreasePencil.gp2m_layers = CollectionProperty(type=GP2M_LayerSettings)
    bpy.types.GreasePencil.gp2m_layer_index = IntProperty(
        name="Livello attivo", get=_get_layer_index, set=_set_layer_index,
        options={"SKIP_SAVE"})
    bpy.types.Material.gp2m_instrument = EnumProperty(
        name="Strumento", items=INSTRUMENT_ITEMS, default=synth.DEFAULT_INSTRUMENT,
        update=_instrument_changed)
    bpy.types.Material.gp2m_fx = PointerProperty(type=GP2M_Effects)
    bpy.types.Material.gp2m_layer = StringProperty(
        name="Livello", description="Livello della composizione a cui appartiene lo strumento")
    bpy.types.Material.gp2m_sample = PointerProperty(
        name="Suono", type=bpy.types.Sound, update=_instrument_changed,
        description="Suono del campione (importato o già usato nel Sequencer)")
    bpy.types.Material.gp2m_sample_root = IntProperty(
        name="Nota del campione", default=60, min=0, max=127, update=_instrument_changed,
        description="Nota MIDI a cui il suono suona alla sua altezza originale (60 = C4)")
    bpy.types.Material.gp2m_sample_loop = BoolProperty(
        name="Loop", default=False, update=_instrument_changed,
        description="Ripete il suono finché dura il tratto")
    from . import samples
    bpy.types.Material.gp2m_library_path = StringProperty(
        name="File libreria", subtype="FILE_PATH", update=_instrument_changed,
        description="SoundFont (.sf2) o strumento SFZ (.sfz)")
    bpy.types.Material.gp2m_library_preset = EnumProperty(
        name="Preset", items=samples.preset_items, update=_instrument_changed,
        description="Strumento del SoundFont (banco:programma)")
    bpy.types.Material.gp2m_volume = FloatProperty(
        name="Volume", default=1.0, min=0.0, max=2.0, subtype="FACTOR",
        description="Volume di questo strumento", update=_instrument_changed)
    bpy.types.GreasePencil.gp2m_active_layer = IntProperty(
        name="Livello attivo", get=_get_active_layer, set=_set_active_layer)
    # Which settings the panels under the layer list show (the same in every editor).
    bpy.types.WindowManager.gp2m_scope = EnumProperty(
        name="Mostra", items=SCOPE_ITEMS, default="INSTRUMENT",
        description="Le impostazioni mostrate sotto la lista dei livelli")
    # Kept in the file for Ctrl+Z (see handlers.tick_undo, engine.save_sync_state and
    # engine._follow_scene); registered only so that they stay out of the Custom
    # Properties panels. Written and read as custom properties (no update).
    for id_type in _TICK_TYPES:
        id_type.gp2m_undo_tick = IntProperty(options={"HIDDEN"})
    bpy.types.Object.gp2m_sync = StringProperty(options={"HIDDEN"})
    bpy.types.Object.gp2m_linked_frames = IntProperty(options={"HIDDEN"})
    bpy.types.Scene.gp2m_linked_range = FloatVectorProperty(size=3, options={"HIDDEN"})


_TICK_TYPES = (bpy.types.Scene, bpy.types.Object, bpy.types.GreasePencil,
               bpy.types.Collection)


def unregister_properties():
    del bpy.types.Scene.gp2m_linked_range
    del bpy.types.Object.gp2m_linked_frames
    del bpy.types.Object.gp2m_sync
    for id_type in _TICK_TYPES:
        del id_type.gp2m_undo_tick
    del bpy.types.WindowManager.gp2m_scope
    del bpy.types.GreasePencil.gp2m_active_layer
    del bpy.types.Material.gp2m_volume
    del bpy.types.Material.gp2m_library_preset
    del bpy.types.Material.gp2m_library_path
    del bpy.types.Material.gp2m_sample_loop
    del bpy.types.Material.gp2m_sample_root
    del bpy.types.Material.gp2m_sample
    del bpy.types.Material.gp2m_fx
    del bpy.types.Material.gp2m_layer
    del bpy.types.Material.gp2m_instrument
    del bpy.types.GreasePencil.gp2m_layer_index
    del bpy.types.GreasePencil.gp2m_layers
    del bpy.types.Scene.gp2m_timeline
    del bpy.types.Scene.gp2m_play
    del bpy.types.Object.gp2m


def _get_layer_index(self):
    """Index in ``gp2m_layers`` of the active layer, or of the active group (for the UI list)."""
    active = self.layers.active
    if active is None:
        active = self.layer_groups.active
    if active is None:
        return -1
    for index, item in enumerate(self.gp2m_layers):
        if item.name == active.name:
            return index
    return -1


def _set_layer_index(self, value):
    if not 0 <= value < len(self.gp2m_layers):
        return
    from . import board, operators
    item = self.gp2m_layers[value]
    if item.is_group:
        # A group is not drawn on: its top layer becomes the active one.
        group = self.layer_groups.get(item.name)
        layers = [node for node, _depth in board.user_tree(self)
                  if not board.is_group(node) and group in board.ancestors(node)]
        if not layers:
            return
        layer = layers[0]
    else:
        layer = self.layers.get(item.name)
    if layer is None or board.is_board_layer(layer):
        return
    for obj in bpy.data.objects:
        if obj.data == self and obj.gp2m.is_composition:
            operators.use_instrument(obj, layer.name)
            return
    self.layers.active = layer


def find_layer_settings(gp_data, layer_name):
    for item in gp_data.gp2m_layers:
        if item.name == layer_name:
            return item
    return None


_COPY_SKIP = {"rna_type", "name", "is_group", "solo", "hidden", "color", "color_assigned",
              "filter_hz", "web_id"}


# What "Copia impostazioni" carries from a layer to another: reading, modifiers,
# effects... but not its name, its audio switches or what the interface shows.
_PASTE_SKIP = _COPY_SKIP | {"mute", "solo_saved_opacity", "expanded", "show_fx",
                            "settings_version"}


def layer_values(item):
    """The settings of a layer that can be copied to another, as a dict."""
    return {prop.identifier: getattr(item, prop.identifier)
            for prop in item.bl_rna.properties
            if prop.identifier not in _PASTE_SKIP and not prop.is_readonly}


def set_layer_values(item, values):
    """Write ``layer_values`` into a layer's settings (the sound is rebuilt once)."""
    for key, value in values.items():
        if key in _PASTE_SKIP:
            continue
        try:
            item[key] = value if not isinstance(value, str) else _enum_index(item, key, value)
        except (AttributeError, TypeError, ValueError, KeyError):
            pass
    item.settings_version = SETTINGS_VERSION
    _sound_changed(item, None)


def _enum_index(item, key, value):
    """Enums are stored as their number (ID properties do not take identifiers)."""
    prop = item.bl_rna.properties[key]
    for enum in prop.enum_items:
        if enum.identifier == value:
            return enum.value
    raise ValueError(value)


def _base_name(name):
    """``"Basso.002"`` -> ``"Basso"`` (Blender's suffix for duplicated names)."""
    head, dot, tail = name.rpartition(".")
    return head if dot and tail.isdigit() and len(tail) >= 3 else name


def _duplicate_source(gp_data, layer, known):
    """The layer that ``layer`` was duplicated from, or None.

    Blender puts a duplicated layer right above its source and gives it the same
    name with a ``.001`` suffix."""
    source = layer.prev_node
    if (source is None or getattr(source, "frames", None) is None
            or source.name not in known or _base_name(source.name) != _base_name(layer.name)):
        return None
    return source


def _copy_instruments(gp_data, source_name, layer):
    """Give a duplicated layer its own copies of the source's instruments, so
    changing an instrument of one does not change the other."""
    from .board import is_board_material
    remap = {}
    for index, material in enumerate(list(gp_data.materials)):
        if (material is None or is_board_material(material)
                or getattr(material, "gp2m_layer", "") != source_name):
            continue
        copy = material.copy()
        copy.gp2m_layer = layer.name
        gp_data.materials.append(copy)
        remap[index] = len(gp_data.materials) - 1
    if not remap:
        return
    done = set()
    for frame in layer.frames:
        drawing = frame.drawing
        if drawing is None or drawing.as_pointer() in done:
            continue
        done.add(drawing.as_pointer())
        for stroke in drawing.strokes:
            new_index = remap.get(stroke.material_index)
            if new_index is not None:
                stroke.material_index = new_index


def ensure_layer_settings(gp_data):
    """Add settings for new layers and groups (writes only when something is missing).

    A layer duplicated in Blender's own layer list gets a copy of the settings
    (reading mode, effects...) and of the instruments of the layer it comes from."""
    from .board import user_groups, user_layers
    for item in gp_data.gp2m_layers:
        if item.settings_version < SETTINGS_VERSION:
            migrate_layer_settings(item)
    layers = user_layers(gp_data)
    layer_names = [layer.name for layer in layers]
    group_names = [group.name for group in user_groups(gp_data)]
    known = {item.name for item in gp_data.gp2m_layers}
    for item in gp_data.gp2m_layers:  # a name can pass from a layer to a group
        should_be_group = item.name in group_names
        if (should_be_group or item.name in layer_names) and item.is_group != should_be_group:
            item.is_group = should_be_group
    missing = [layer for layer in layers if layer.name not in known]
    missing_groups = [name for name in group_names if name not in known]
    if not missing and not missing_groups:
        # A layer in Solo deleted with Blender's own list: light the others up again.
        live_items = _live_settings(gp_data)
        if (any(item.solo_saved_opacity >= 0.0 for item in live_items)
                and not any(item.solo for item in live_items)):
            apply_solo(gp_data)
        assign_layer_colors(gp_data)
        return
    live = set(layer_names) | set(group_names)
    # Duplicates first: read the source settings now, before the collection grows
    # (adding to a collection can move its items in memory).
    duplicates = {}
    for layer in missing:
        source = _duplicate_source(gp_data, layer, known)
        if source is not None:
            item = find_layer_settings(gp_data, source.name)
            values = {prop.identifier: getattr(item, prop.identifier)
                      for prop in item.bl_rna.properties
                      if prop.identifier not in _COPY_SKIP and not prop.is_readonly}
            duplicates[layer.name] = (source.name, values)
    fresh = [layer.name for layer in missing if layer.name not in duplicates]
    orphans = [item for item in gp_data.gp2m_layers
               if not item.is_group and item.name not in live]
    if len(fresh) == 1 and len(orphans) == 1:
        # Most likely a renamed layer: keep its settings and its instruments.
        old = orphans[0].name
        orphans[0].name = fresh[0]
        for material in gp_data.materials:
            if material is not None and getattr(material, "gp2m_layer", "") == old:
                material.gp2m_layer = fresh[0]
        fresh = []
    group_orphans = [item for item in gp_data.gp2m_layers
                     if item.is_group and item.name not in live]
    if len(missing_groups) == 1 and len(group_orphans) == 1:
        group_orphans[0].name = missing_groups[0]  # a renamed group
        missing_groups = []
    for layer in missing:
        name = layer.name
        if name in duplicates:
            source_name, values = duplicates[name]
            item = gp_data.gp2m_layers.add()
            item.name = name
            item.settings_version = SETTINGS_VERSION
            for key, value in values.items():
                try:
                    setattr(item, key, value)
                except (AttributeError, TypeError, ValueError):
                    pass
            _copy_instruments(gp_data, source_name, layer)
        elif name in fresh:
            item = gp_data.gp2m_layers.add()
            item.name = name
            item.settings_version = SETTINGS_VERSION  # new, nothing to migrate
    for name in missing_groups:
        item = gp_data.gp2m_layers.add()
        item.name = name
        item.settings_version = SETTINGS_VERSION
        item.is_group = True
    if any(item.solo for item in gp_data.gp2m_layers):
        apply_solo(gp_data)  # a new layer joins the dimmed ones
    assign_layer_colors(gp_data)
