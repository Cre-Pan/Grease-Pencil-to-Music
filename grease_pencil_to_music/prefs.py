# SPDX-License-Identifier: GPL-3.0-or-later
"""Add-on preferences: how each Grease Pencil attribute becomes sound."""

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty, StringProperty)

from . import music
from .board import KEY_LABEL_ITEMS
from .interpret import VOLUME_THICKNESS, Mapping

THICKNESS_ITEMS = (
    ("VOLUME", "Volume", "Lo spessore è il volume (il jitter diventa tremolo)"),
    ("VOLUME_VIBRATO", "Volume + Vibrato",
     "L'andamento lento dello spessore è il volume, la sua irregolarità (jitter) è il vibrato"),
    ("VOLUME_PRESS", "Volume + vibrato premendo",
     "Lo spessore è il volume; dove il tratto si allarga (premi di più la penna) la nota "
     "prende vibrato, come un violinista che si appoggia sull'arco"),
    ("VIBRATO", "Vibrato", "L'irregolarità dello spessore è il vibrato"),
    ("BRIGHTNESS", "Brillantezza", "Tratto spesso = suono brillante, tratto fine = suono scuro"),
    ("NONE", "Nessuno", "Lo spessore non influisce sul suono"),
)
OPACITY_ITEMS = (
    ("BRIGHTNESS", "Brillantezza", "Tratto opaco = suono brillante, trasparente = suono scuro"),
    ("VOLUME", "Volume", "L'opacità è il volume"),
    ("NONE", "Nessuno", "L'opacità non influisce sul suono"),
)
VERTEX_COLOR_ITEMS = (
    ("NONE", "Nessuno", "Il vertex color non influisce sul suono"),
    ("PAN", "Pan stereo", "Rosso = sinistra, blu = destra (pesato dall'alpha del vertex color)"),
    ("BRIGHTNESS", "Brillantezza", "Colori chiari = suono brillante"),
    ("INSTRUMENT", "Strumento",
     "Un tratto dipinto col vertex color suona lo strumento del suo livello col colore più "
     "vicino (scegli il colore nella palette Strumenti in Draw Mode)"),
)
SOFTNESS_ITEMS = (
    ("ATTACK", "Attacco", "Tratto morbido (softness) = attacco lento"),
    ("NONE", "Nessuno", "La morbidezza non influisce sul suono"),
)

MAPPING_PRESETS = {
    "CLASSIC": ("Classico", "Spessore = volume, opacità = brillantezza, morbidezza = attacco",
                dict(map_thickness="VOLUME", map_opacity="BRIGHTNESS", map_vertex_color="NONE",
                     map_softness="ATTACK", vibrato_depth=0.6, vibrato_rate=5.5)),
    "EXPRESSIVE": ("Espressivo", "Il jitter dello spessore è vibrato, il colore sposta il "
                   "suono a destra/sinistra",
                   dict(map_thickness="VOLUME_VIBRATO", map_opacity="BRIGHTNESS",
                        map_vertex_color="PAN", map_softness="ATTACK", vibrato_depth=0.9,
                        vibrato_rate=5.5)),
    "MCLAREN": ("McLaren", "Come il suono ottico disegnato: quantità di inchiostro "
                "(spessore e opacità) = volume, colore chiaro = suono brillante",
                dict(map_thickness="VOLUME", map_opacity="VOLUME",
                     map_vertex_color="BRIGHTNESS", map_softness="NONE", vibrato_depth=0.3,
                     vibrato_rate=6.0)),
    "PAINTER": ("Pittore", "Il colore del tratto sceglie lo strumento del livello, "
                "premere di più la penna aggiunge vibrato",
                dict(map_thickness="VOLUME_PRESS", map_opacity="BRIGHTNESS",
                     map_vertex_color="INSTRUMENT", map_softness="ATTACK", vibrato_depth=0.6,
                     vibrato_rate=5.5)),
    "CLEAN": ("Pulito", "Ogni tratto suona uguale: conta solo dove lo disegni (utile per "
              "MIDI e spartiti)",
              dict(map_thickness="NONE", map_opacity="NONE", map_vertex_color="NONE",
                   map_softness="NONE", vibrato_depth=0.6, vibrato_rate=5.5)),
}


NAMING_ITEMS = (
    ("EN", "C D E F G A B", "Nomi inglesi (C4 = Do centrale)"),
    ("IT", "Do Re Mi Fa Sol La Si", "Nomi italiani (Do4 = Do centrale)"),
)

# The colours of the lit shortcuts (key_lights.py): few and far apart, they are read from
# light-emitting keys. (ident, name, default)
LIGHT_FAMILIES = (
    ("MOVE", "Sposta, ruota, scala", (1.0, 0.33, 0.0)),
    ("SELECT", "Seleziona", (0.0, 0.8, 1.0)),
    ("ADD", "Aggiungi, duplica, estrudi", (0.0, 1.0, 0.1)),
    ("DELETE", "Elimina", (1.0, 0.0, 0.0)),
    ("TIME", "Play, frame e keyframe", (1.0, 0.75, 0.0)),
    ("VIEW", "Vista e nascondi", (0.0, 0.25, 1.0)),
    ("MODE", "Modalità e strumenti", (0.55, 0.0, 1.0)),
    ("MUSIC", "Doodle Music", (1.0, 0.0, 0.5)),
    ("OTHER", "Tutto il resto", (0.45, 0.45, 0.45)),
)


def _changed(_self, _context):
    from . import handlers
    handlers.mark_all_dirty()


def _naming_changed(_self, _context):
    from . import board, handlers
    for obj in handlers.compositions():
        board.request_rebuild(obj)


INSTRUMENT_SET_ITEMS = (
    ("ONE", "Uno (Flauto)", "Si parte con un solo strumento; gli altri si aggiungono nel livello"),
    ("NONE", "Nessuno", "Livello vuoto: gli strumenti si aggiungono con '+ Strumento'"),
    ("ALL", "Tutti i synth", "Tutti gli strumenti sintetizzati (i registrati, Campione e "
     "Libreria si aggiungono con +)"),
    ("ESSENTIAL", "Essenziali", "Flauto, 8-bit, Synth, Archi, Chitarra, Cassa, Rullante, "
     "Charleston"),
    ("MELODIC", "Solo melodici", "Gli strumenti intonati, senza percussioni"),
)
INSTRUMENT_SETS = {
    "ONE": ("SINE",),
    "NONE": (),
    "ESSENTIAL": ("SINE", "SQUARE", "SAW", "STRINGS", "PLUCK", "KICK", "SNARE", "HIHAT"),
    "MELODIC": ("EPIANO", "SINE", "MARIMBA", "BELL", "PLUCK", "STRINGS", "PAD", "SAW",
                "SQUARE", "TRIANGLE", "BASS"),
}
FEEDBACK_ITEMS = (
    ("AUTO", "Automatico", "Spessore se lo spessore è il volume, altrimenti trasparenza"),
    ("THICKNESS", "Spessore", "Il volume dello strumento rende i tratti più fini o più spessi "
     "(modificatore Thickness, solo visivo)"),
    ("OPACITY", "Trasparenza", "Il volume dello strumento rende i tratti più trasparenti"),
    ("NONE", "Niente", "Il volume non cambia l'aspetto dei tratti"),
)


def _feedback_changed(_self, _context):
    from . import feedback, handlers
    for obj in handlers.compositions():
        feedback.sync(obj)


class GP2M_MidiBinding(bpy.types.PropertyGroup):
    """A control of the MIDI controller learned for a command (midi_control.TARGETS)."""

    target: StringProperty(name="Comando")
    kind: StringProperty(name="Tipo", default="CC", description="CC o NOTE")
    channel: IntProperty(name="Canale", default=-1, min=-1, max=15,
                         description="Canale MIDI da 0 a 15 (-1 = tutti)")
    number: IntProperty(name="Numero", default=0, min=0, max=127,
                        description="Numero del controllo (CC) o della nota")


def _sustain_changed(self, _context):
    if not self.sustain_latch:
        from . import midi_control
        midi_control.release_sustained()  # the keyboard mode lets its own go at its next event


def _controller_changed(_self, _context):
    from . import midi_control
    midi_control.sync()


def _live_changed(_self, _context):
    from . import live
    live.follow_prefs()


def _port_changed(_self, _context):
    from . import midi_control
    if midi_control.connected():  # reopen on the new port
        midi_control.stop()
        midi_control.sync()


class GP2M_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    note_naming: EnumProperty(name="Nomi delle note", items=NAMING_ITEMS, default="EN",
                              update=_naming_changed,
                              description="Nomi delle note su tavola, tastiera e Timeline: C "
                              "D E o Do Re Mi")
    resume_after_undo: BoolProperty(name="Riprendi il play dopo Ctrl+Z", default=True,
                                    description="Se Ctrl+Z ferma la riproduzione, la fa "
                                    "ripartire subito")
    draw_sound: BoolProperty(name="Suona mentre disegni", default=True,
                             description="In Draw Mode senti la punta del tratto mentre "
                             "disegni, con lo strumento e la lettura del livello")
    preview_instruments: BoolProperty(
        name="Anteprima degli strumenti", default=True,
        description="Nei menu degli strumenti senti una nota dello strumento quando ti "
        "fermi con il mouse su una voce")
    map_thickness: EnumProperty(name="Spessore", items=THICKNESS_ITEMS,
                                default="VOLUME", update=_changed,
                                description="Cosa cambia lo spessore del tratto nel suono")
    map_opacity: EnumProperty(name="Opacità", items=OPACITY_ITEMS, default="BRIGHTNESS",
                              update=_changed,
                              description="Cosa cambia l'opacità del tratto nel suono")
    map_vertex_color: EnumProperty(name="Vertex color", items=VERTEX_COLOR_ITEMS,
                                   default="NONE", update=_changed,
                                   description="Cosa cambia il colore dei vertici del tratto "
                                   "nel suono")
    map_softness: EnumProperty(name="Morbidezza", items=SOFTNESS_ITEMS, default="ATTACK",
                               update=_changed,
                               description="Cosa cambia la morbidezza del pennello nel suono")
    volume_feedback: EnumProperty(name="Volume visibile sui tratti", items=FEEDBACK_ITEMS,
                                  default="AUTO", update=_feedback_changed,
                                  description="Come il volume di uno strumento si vede sui "
                                  "suoi tratti")
    vibrato_depth: FloatProperty(name="Profondità vibrato", default=0.6, min=0.0, max=2.0,
                                 subtype="FACTOR", description="Semitoni di vibrato con il "
                                 "massimo jitter dello spessore", update=_changed)
    vibrato_rate: FloatProperty(name="Velocità vibrato (Hz)", default=5.5, min=1.0, max=12.0,
                                unit="NONE", description="Oscillazioni al secondo (Hz)",
                                update=_changed)
    attack_on_time: BoolProperty(
        name="Attacco a tempo", default=True, update=_changed,
        description="Archi, fiati, organo e gli strumenti con l'attacco lento cominciano "
        "un attimo prima (fino a 0,2 s), così la nota si sente quando la testina arriva "
        "al tratto e non dopo. Spento: ogni suono parte esattamente dove inizia il tratto")
    debounce: FloatProperty(name="Ritardo aggiornamento", default=0.35, min=0.05, max=3.0,
                            description="Secondi di pausa dopo una modifica prima di "
                            "rigenerare il suono")
    background_render: BoolProperty(
        name="Calcola il suono in sottofondo", default=True,
        description="L'aggiornamento automatico calcola il suono fuori dal thread di "
        "Blender: disegno, Edit e Sculpt non si fermano mentre il mix viene calcolato "
        "(il suono è lo stesso)")
    mp3_bitrate: IntProperty(name="Bitrate MP3 (kbps)", default=192, min=64, max=320,
                             description="Qualità dei file MP3 esportati: più alta, file più "
                             "grandi")

    auto_update: BoolProperty(
        name="Aggiorna da solo", default=True,
        description="Scarica in sottofondo le versioni nuove dell'add-on e le installa quando "
        "riapri Blender")

    # Defaults for new compositions (each composition keeps its own copy).
    new_bpm: FloatProperty(name="BPM", default=120.0, min=20.0, max=300.0,
                           description="BPM delle nuove composizioni")
    new_length: FloatProperty(name="Durata (s)", default=8.0, min=1.0, max=300.0,
                              description="Durata del loop delle nuove composizioni, in "
                              "secondi")
    new_follow_scene: BoolProperty(
        name="Segui In/Out della scena", default=True,
        description="Le nuove composizioni durano da Start a End della scena (la prima "
        "porta la scena alla sua Durata)")
    new_low_note: IntProperty(name="Nota più bassa", default=48, min=12, max=96,
                              description="Nota della riga più bassa delle nuove composizioni "
                              "(48 = C3)")
    new_octaves: IntProperty(name="Ottave", default=3, min=1, max=7,
                             description="Ottave delle nuove composizioni")
    new_row_height: FloatProperty(name="Altezza riga", default=0.12, min=0.02, max=1.0,
                                  description="Altezza di un semitono sulla tavola delle "
                                  "nuove composizioni")
    new_seconds_width: FloatProperty(name="Larghezza secondo", default=1.0, min=0.1, max=10.0,
                                     description="Larghezza di un secondo sulla tavola delle "
                                     "nuove composizioni")
    new_scale: EnumProperty(name="Scala", items=music.SCALE_ITEMS,
                            default="MAJOR",
                            description="Scala delle nuove composizioni")
    new_time_grid: EnumProperty(name="Quantizzazione",
                                items=music.TIME_GRID_ITEMS,
                                default="1_16",
                                description="Quantizzazione ritmica delle nuove composizioni")
    new_key_labels: EnumProperty(name="Etichette tasti", items=KEY_LABEL_ITEMS, default="C",
                                 description="Etichette della tastiera delle nuove "
                                 "composizioni")
    new_layers: IntProperty(name="Livelli", default=1, min=1, max=16,
                            description="Quanti livelli ha una composizione appena creata")
    enter_draw_mode: BoolProperty(name="Entra in Draw Mode", default=False,
                                  description="Dopo aver creato una composizione passa subito "
                                  "al Draw Mode (altrimenti resta in Object Mode)")
    new_instruments: EnumProperty(name="Strumenti", items=INSTRUMENT_SET_ITEMS, default="ONE",
                                  description="Quali strumenti ha una composizione appena "
                                  "creata")
    new_sample_rate: EnumProperty(name="Frequenza audio",
                                  items=(("44100", "44.1 kHz", ""), ("48000", "48 kHz", "")),
                                  default="44100",
                                  description="Frequenza audio delle nuove composizioni")
    record_thickness: FloatProperty(name="Spessore registrazione", default=0.25, min=0.05,
                                    max=1.0, subtype="FACTOR",
                                    description="Spessore dei tratti registrati con la "
                                    "tastiera, rispetto all'altezza della riga")
    record_free: BoolProperty(name="Registra senza aggancio", default=True,
                              description="Le note registrate restano dove le suoni, anche nei "
                              "livelli agganciati alla griglia (Aggancio Libero dell'app)")
    count_in: BoolProperty(name="Conta prima di registrare", default=True,
                           description="Una battuta di metronomo prima che parta la "
                           "registrazione, e il metronomo mentre registri")
    metronome: BoolProperty(name="Metronomo", default=False,
                            description="Nella modalità 'Suona con la tastiera' batte il tempo "
                            "mentre il brano suona (M)")
    use_midi_input: BoolProperty(name="Usa una tastiera MIDI", default=True,
                                 description="Nella modalità 'Suona con la tastiera' ascolta "
                                 "anche una tastiera MIDI collegata")
    midi_port: StringProperty(name="Porta MIDI", default="",
                              search=lambda _self, _context, _text: _midi_ports(),
                              update=_port_changed,
                              description="Nome della porta MIDI (vuoto = la prima trovata; "
                              "accetta * come jolly)")
    use_midi_controller: BoolProperty(
        name="Ascolta il controller", default=False, update=_controller_changed,
        description="Ascolta sempre il controller MIDI: manopole, fader e pad imparati suonano "
        "il filtro, gli effetti dal vivo e il trasporto del livello attivo")
    midi_controller_notes: BoolProperty(
        name="Le note suonano", default=True,
        description="I tasti e i pad non imparati suonano lo strumento del livello attivo "
        "(su una tavola ritmica le corsie, da C2)")
    sustain_latch: BoolProperty(
        name="Sostenuto sempre", default=False, update=_sustain_changed,
        description="Le note continuano anche dopo aver lasciato il tasto, come col pedale "
        "premuto: per suonare senza pedale. Spento, le note che suonano si fermano")
    midi_bindings: CollectionProperty(type=GP2M_MidiBinding)
    live_link: BoolProperty(
        name="Doodle dal vivo", default=False, update=_live_changed,
        description="Quello che cambi in Doodle su questo computer si aggiorna subito in "
        "Blender, e viceversa. Blender ascolta solo questo computer, mai la rete")

    key_lights: BoolProperty(
        name="Illumina le scorciatoie", default=True,
        description="I tasti che fanno qualcosa nell'editor sotto il mouse si accendono del "
        "colore di ciò che fanno, con le scorciatoie di Blender, degli add-on e le tue. Con "
        "Ctrl, Shift o Alt premuti si vedono le loro. Mentre sposti, ruoti o scali X è rosso, Y "
        "verde e Z blu")
    key_lights_rest: EnumProperty(
        name="Altri tasti", default="OFF",
        items=(("OFF", "Spenti", ""), ("LOW", "Appena accesi", "")),
        description="Le luci dei tasti che ora non fanno niente")

    def draw(self, _context):
        # The same layout as the panels: labels on the left, values on the right.
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        from . import updater
        if updater.enabled():
            updater.draw_preferences(self._section(layout, "Aggiornamenti", "FILE_REFRESH"), self)

        col = self._section(layout, "Tavola e riproduzione", "SEQ_PREVIEW")
        col.prop(self, "note_naming")
        col.prop(self, "volume_feedback")
        sub = col.column(heading="Suoni")
        sub.prop(self, "draw_sound")
        sub.prop(self, "preview_instruments")
        sub.prop(self, "resume_after_undo")

        col = self._section(layout, "Cosa suona nel tratto", "SOUND")
        current = applied_preset(self)
        split = col.split(factor=0.4, align=False)
        label = split.row()
        label.alignment = "RIGHT"
        label.label(text="Preset")
        row = split.row(align=False)
        for ident, (label, _description, _values) in MAPPING_PRESETS.items():
            row.operator("gp2m.mapping_preset", text=label,
                         depress=ident == current).preset = ident
        sub = col.column()
        for attr in ("map_thickness", "map_opacity", "map_vertex_color", "map_softness"):
            sub.prop(self, attr)
        sub = col.column()
        sub.prop(self, "vibrato_depth")
        sub.prop(self, "vibrato_rate")
        col.prop(self, "attack_on_time")

        col = self._section(layout, "Nuove composizioni", "OUTLINER_OB_GREASEPENCIL")
        for group in (("new_bpm", "new_length", "new_follow_scene"),
                      ("new_low_note", "new_octaves"),
                      ("new_row_height", "new_seconds_width", "new_key_labels"),
                      ("new_scale", "new_time_grid"),
                      ("new_layers", "new_instruments", "new_sample_rate"),
                      ("enter_draw_mode",)):
            sub = col.column()
            for attr in group:
                sub.prop(self, attr)

        col = self._section(layout, "Tastiera MIDI", "EVENT_M")
        col.prop(self, "use_midi_input")
        sub = col.column()
        sub.active = self.use_midi_input
        sub.prop(self, "midi_port")
        col.prop(self, "sustain_latch")
        col.prop(self, "record_thickness", slider=True)
        col.prop(self, "record_free")
        col.prop(self, "count_in")
        col.prop(self, "metronome")

        col = self._section(layout, "Controller MIDI", "EVENT_M")
        col.use_property_split = False
        from . import midi_control
        midi_control.draw_controller(col)

        from . import key_lights
        if key_lights.possible():
            key_lights.draw(self._section(layout, "Luci della tastiera", "LIGHT"), self)

        col = self._section(layout, "Doodle dal vivo", "LINKED")
        col.prop(self, "live_link")

        col = self._section(layout, "Avanzate", "PREFERENCES")
        col.prop(self, "debounce")
        col.prop(self, "background_render")
        col.prop(self, "mp3_bitrate")

    @staticmethod
    def _section(layout, title, icon):
        box = layout.box()
        box.label(text=title, icon=icon)
        return box.column()


def _midi_ports():
    from . import midi_input
    return midi_input.port_names()


GP2M_Preferences.__annotations__.update({
    "light_" + _ident.lower(): FloatVectorProperty(
        name=_label, subtype="COLOR_GAMMA", size=3, min=0.0, max=1.0, default=_color,
        description="Colore dei tasti di questo tipo")
    for _ident, _label, _color in LIGHT_FAMILIES})


class _Defaults:
    note_naming = "EN"
    resume_after_undo = True
    draw_sound = True
    preview_instruments = True
    map_thickness = "VOLUME"
    map_opacity = "BRIGHTNESS"
    map_vertex_color = "NONE"
    map_softness = "ATTACK"
    volume_feedback = "AUTO"
    vibrato_depth = 0.6
    vibrato_rate = 5.5
    attack_on_time = True
    debounce = 0.35
    background_render = True
    mp3_bitrate = 192
    auto_update = True
    new_bpm = 120.0
    new_length = 8.0
    new_follow_scene = True
    new_low_note = 48
    new_octaves = 3
    new_row_height = 0.12
    new_seconds_width = 1.0
    new_scale = "MAJOR"
    new_time_grid = "1_16"
    new_key_labels = "C"
    new_layers = 1
    enter_draw_mode = False
    new_instruments = "ONE"
    new_sample_rate = "44100"
    record_thickness = 0.25
    record_free = True
    count_in = True
    metronome = False
    use_midi_input = True
    midi_port = ""
    use_midi_controller = False
    midi_controller_notes = True
    sustain_latch = False
    midi_bindings = ()
    key_lights = True
    key_lights_rest = "OFF"


def new_instrument_idents():
    p = get_prefs()
    if p.new_instruments in INSTRUMENT_SETS:
        return INSTRUMENT_SETS[p.new_instruments]
    from . import synth
    return tuple(i.ident for i in synth.SYNTH_INSTRUMENTS)


def feedback_mode():
    """The effective 'volume visible' mode."""
    p = get_prefs()
    if p.volume_feedback != "AUTO":
        return p.volume_feedback
    if p.map_thickness in VOLUME_THICKNESS:
        return "THICKNESS"
    return "OPACITY"


def get_prefs():
    addon = bpy.context.preferences.addons.get(__package__)
    if addon is None or addon.preferences is None:
        return _Defaults
    return addon.preferences


def get_preview():
    return bool(getattr(get_prefs(), "preview_instruments", True))


def get_mapping():
    p = get_prefs()
    return Mapping(thickness=p.map_thickness, opacity=p.map_opacity,
                   vertex_color=p.map_vertex_color, softness=p.map_softness,
                   vibrato_depth=p.vibrato_depth, vibrato_rate=p.vibrato_rate,
                   on_time=bool(getattr(p, "attack_on_time", True)))


def applied_preset(p=None):
    """The preset matching the current mapping, or None."""
    p = p or get_prefs()
    for ident, (_label, _description, values) in MAPPING_PRESETS.items():
        if all(abs(getattr(p, k) - v) < 1e-6 if isinstance(v, float) else getattr(p, k) == v
               for k, v in values.items()):
            return ident
    return None


class GP2M_OT_mapping_preset(bpy.types.Operator):
    """Imposta come spessore, opacità, colore e morbidezza diventano suono"""

    bl_idname = "gp2m.mapping_preset"
    bl_label = "Preset di mappatura"
    bl_options = {"INTERNAL"}

    preset: EnumProperty(items=[(k, v[0], v[1]) for k, v in MAPPING_PRESETS.items()])

    @classmethod
    def description(cls, _context, properties):
        return MAPPING_PRESETS[properties.preset][1]

    def execute(self, _context):
        p = get_prefs()
        if p is _Defaults:
            return {"CANCELLED"}
        for key, value in MAPPING_PRESETS[self.preset][2].items():
            setattr(p, key, value)
        return {"FINISHED"}


classes = (GP2M_MidiBinding, GP2M_Preferences, GP2M_OT_mapping_preset)
