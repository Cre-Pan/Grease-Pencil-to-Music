# SPDX-License-Identifier: GPL-3.0-or-later
"""The web app's project file (.json) ↔ plain data for a composition.

Pure module (no ``bpy``): ``web_io.py`` turns the result into Grease Pencil strokes
and back. The web app stores the board in musical units: x in beats, y in MIDI
pitch (the row of note ``m`` spans ``[m, m + 1)``), width in rows; every point is
``[beat, pitch, width, ms since the stroke began]``. The add-on board is in
seconds × ``seconds_width`` and rows × ``row_height``.
"""

import base64
import json
import math
from dataclasses import dataclass, field, replace

import numpy as np

from . import desk_sounds, web_instruments, web_sections

APP_ID = "grease-pencil-to-music-web"
VERSION = 3
AUDIO_SECONDS = 180  # the longest audio track of the app (AUDIO_MAX_SEC)
SAMPLE_RATE = 44100  # rate of the web app's recorded sounds (mono int16)

# Web instrument → add-on instrument. Missing add-on instruments fall back to the
# second choice (the add-on may not have every web sound yet).
WEB_TO_ADDON = {
    "EPIANO": ("EPIANO", "BELL"),
    "FLUTE": ("SINE",),
    "MARIMBA": ("MARIMBA", "BELL"),
    "BELL": ("BELL",),
    "GUITAR": ("PLUCK",),
    "STRINGS": ("STRINGS",),
    "PAD": ("PAD", "STRINGS"),
    "SAW": ("SAW",),
    "SQUARE": ("SQUARE",),
    "BASS": ("BASS", "PLUCK"),
    "KICK": ("KICK",),
    "SNARE": ("SNARE",),
    "CLAP": ("CLAP",),
    "HAT": ("HIHAT",),
    "OHAT": ("OPENHAT", "CRASH"),
    "TOM": ("TOM",),
    "RIM": ("RIM", "COWBELL"),
    "SHAKER": ("SHAKER", "HIHAT"),
    "ORGAN": ("SINE",),
    "BRASS": ("SAW",),
    "CHOIR": ("PAD", "STRINGS"),
    "VIBES": ("BELL",),
    "OCARINA": ("TRIANGLE", "SINE"),
    "CRASH": ("CRASH", "OPENHAT"),
    "COWBELL": ("COWBELL", "RIM"),
    "CONGA": ("TOM",),
    "PIANO": ("EPIANO", "BELL"),
    "TRUMPET": ("SAW",),
    "TROMBONE": ("SAW",),
    "HORN": ("STRINGS", "SAW"),
    "SAX": ("SAW",),
    "CLARINET": ("SQUARE",),
    "OBOE": ("SQUARE",),
    "BASSOON": ("SAW",),
    "TUBA": ("BASS", "SAW"),
    "VIOLIN": ("STRINGS",),
    "CELLO": ("STRINGS",),
    "HARP": ("PLUCK",),
    "GLOCK": ("BELL",),
    "STRINGS_TREM": ("STRINGS",),
    "STRINGS_PIZZ": ("PLUCK",),
    "VIOLIN_STAC": ("STRINGS",),
    "VIOLIN_PIZZ": ("PLUCK",),
    "CELLO_STAC": ("STRINGS",),
    "CELLO_PIZZ": ("PLUCK",),
    "GRAND": ("EPIANO", "BELL"),
    "HARPSI": ("PLUCK",),
    "PIPEORGAN": ("SINE",),
    "XYLO": ("MARIMBA", "BELL"),
    "TUBULAR": ("BELL",),
    "KALIMBA": ("MARIMBA", "PLUCK"),
    "RECORDER": ("SINE",),
    "HARMONICA": ("SQUARE",),
}
# Recorded percussion of the web app → the add-on drum of its synth stand-in.
WEB_TO_ADDON.update({
    "GRANCASSA": WEB_TO_ADDON["KICK"],
    "SNARE_ORCH": WEB_TO_ADDON["SNARE"],
    "TAIKO": WEB_TO_ADDON["TOM"],
    "FRAME": WEB_TO_ADDON["TOM"],
    "BONGO": WEB_TO_ADDON["CONGA"],
    "TUMBA": WEB_TO_ADDON["CONGA"],
    "GONG": WEB_TO_ADDON["CRASH"],
    "SUSCYMB": WEB_TO_ADDON["CRASH"],
    "CLASH": WEB_TO_ADDON["CRASH"],
    "TRIANGLE": WEB_TO_ADDON["COWBELL"],
    "NEPAL": WEB_TO_ADDON["COWBELL"],
    "SLEIGH": WEB_TO_ADDON["SHAKER"],
    "AGOGO": WEB_TO_ADDON["COWBELL"],
    "BRAKE": WEB_TO_ADDON["COWBELL"],
    "BELLTREE": WEB_TO_ADDON["SHAKER"],
    "CLAVES": WEB_TO_ADDON["RIM"],
    "TEMPLE": WEB_TO_ADDON["RIM"],
    "LOGDRUM": WEB_TO_ADDON["RIM"],
    "MARACAS": WEB_TO_ADDON["SHAKER"],
    "CABASA": WEB_TO_ADDON["SHAKER"],
    "TAMB": WEB_TO_ADDON["SHAKER"],
    "TAMBROLL": WEB_TO_ADDON["SHAKER"],
    "GUIRO": WEB_TO_ADDON["SHAKER"],
    "RATCHET": WEB_TO_ADDON["SHAKER"],
    "RUB": WEB_TO_ADDON["SHAKER"],
    "BOW": WEB_TO_ADDON["CRASH"],
    "GONGSCRAPE": WEB_TO_ADDON["CRASH"],
    "ANVIL": WEB_TO_ADDON["COWBELL"],
    "METAL": WEB_TO_ADDON["COWBELL"],
    "SPOONS": WEB_TO_ADDON["RIM"],
    "CHAIN": WEB_TO_ADDON["SHAKER"],
    "BRICK": WEB_TO_ADDON["SHAKER"],
    "BUBBLES": WEB_TO_ADDON["SHAKER"],
    "GLASS": WEB_TO_ADDON["CRASH"],
    "DARBUKA": WEB_TO_ADDON["CONGA"],
    "CAJON": WEB_TO_ADDON["SNARE"],
    # The acoustic drum kit (0.0.58): its synth stand-ins.
    "AC_KICK": WEB_TO_ADDON["KICK"], "AC_SNARE": WEB_TO_ADDON["SNARE"],
    "AC_RIM": WEB_TO_ADDON["RIM"], "AC_STICK": WEB_TO_ADDON["RIM"],
    "AC_HAT": WEB_TO_ADDON["HAT"], "AC_OHAT": WEB_TO_ADDON["OHAT"],
    "AC_PEDAL": WEB_TO_ADDON["HAT"], "AC_TOM_HI": WEB_TO_ADDON["TOM"],
    "AC_TOM_LO": WEB_TO_ADDON["TOM"], "AC_RIDE": WEB_TO_ADDON["CRASH"],
    "AC_BELL": WEB_TO_ADDON["COWBELL"], "AC_CRASH": WEB_TO_ADDON["CRASH"],
    "BR_SNARE": WEB_TO_ADDON["SNARE"], "BR_STIR": WEB_TO_ADDON["SHAKER"],
    "BR_HAT": WEB_TO_ADDON["HAT"], "BR_OHAT": WEB_TO_ADDON["OHAT"],
    "BR_RIDE": WEB_TO_ADDON["CRASH"], "BR_TOM": WEB_TO_ADDON["TOM"],
})
# 0.3.0: the synth stand-ins of the new recordings (an add-on without them).
WEB_TO_ADDON.update({
    **{web: ("STRINGS",) for web in ("VIOLINS", "VIOLIN_TREM", "VIOLA", "VIOLA_STAC",
                                     "CONTRABASS", "PSALTERY_BOW")},
    **{web: ("PLUCK",) for web in ("VIOLA_PIZZ", "PSALTERY", "FOLKHARP", "DULCIMER",
                                   "DANTRANH", "DANTRANH_TREM", "GUITAR_AC", "GUITAR_EL",
                                   "GUITAR_JAZZ", "LYRE", "BANJO")},
    "CONTRABASS_PIZZ": ("BASS", "PLUCK"),
    **{web: ("BRASS", "SAW") for web in ("TRUMPET_MUTE", "TRUMPET_STAC", "HORN_MUTE",
                                         "TROMBONE_STAC", "BRASS_ENS")},
    **{web: ("SINE",) for web in ("RECORDER_SOP", "RECORDER_TEN", "RECORDER_BASS")},
    "RENORGAN": ("ORGAN", "SINE"),
    "HANDCHIMES": ("BELL",), "BALAFON": ("MARIMBA",), "MBIRA": ("MARIMBA", "PLUCK"),
    "TIMPANI": ("TOM",),
    "CLAPS": ("CLAP",), "WOODBLOCK": ("RIM",), "SLAPSTICK": ("RIM",),
    "VIBRASLAP": ("SHAKER",), "FLEXATONE": ("COWBELL",), "FINGERCYMB": ("COWBELL",),
    "MARKTREE": ("SHAKER",), "COWBELL_AC": ("COWBELL",), "ROPESNARE": ("SNARE",),
    "OCEAN": ("SHAKER",),
})
# The add-on's synths of 0.3.0, in the web app too.
WEB_TO_ADDON.update({"GHIRONDA": ("GHIRONDA", "STRINGS"), "CORNAMUSA": ("CORNAMUSA", "SAW"),
                     "BOMBARDA": ("BOMBARDA", "SAW"), "BOOM": ("BOOM", "KICK"),
                     "SNAP": ("SNAP", "CLAP")})
# The web app's own synths that the add-on now has too (0.0.11).
WEB_TO_ADDON.update({"ORGAN": ("ORGAN", "SINE"), "CHOIR": ("CHOIR", "PAD", "STRINGS"),
                     "BRASS": ("BRASS", "SAW")})
# The add-on's synths that were written with the name of a recording (the Flauto (synth) came
# back as the recorded Flauto), its Percussioni and its Ambienti: the web app has them too.
AMBIENTS = ("AMB_WHITE", "AMB_PINK", "AMB_BROWN", "AMB_RAIN", "AMB_WIND", "AMB_SEA",
            "AMB_FIRE", "AMB_VINYL", "AMB_RISER")
WEB_TO_ADDON.update({"SY_FLUTE": ("SINE",), "SY_OCARINA": ("TRIANGLE", "SINE"),
                     "SY_STRINGS": ("STRINGS",), "SY_MARIMBA": ("MARIMBA", "BELL"),
                     "DRUM": ("DRUM", "SNARE"), **{a: (a,) for a in AMBIENTS}})
WEB_TO_ADDON["VOICE"] = ("VOICE", "CHOIR", "PAD")  # the Voce (Chimera), in both
# Recorded instruments: the add-on has the same recordings ("S_<id>"); the synth stand-ins
# above stay as the second choice.
RECORDED = ('PIANO', 'GRAND', 'HARPSI', 'PIPEORGAN', 'MARIMBA', 'VIBES', 'XYLO', 'TUBULAR',
            'KALIMBA', 'GLOCK', 'STRINGS', 'STRINGS_TREM', 'STRINGS_PIZZ', 'VIOLIN',
            'VIOLIN_STAC', 'VIOLIN_PIZZ', 'CELLO', 'CELLO_STAC', 'CELLO_PIZZ', 'HARP', 'FLUTE',
            'OCARINA', 'RECORDER', 'CLARINET', 'OBOE', 'BASSOON', 'SAX', 'HARMONICA', 'TRUMPET',
            'TROMBONE', 'HORN', 'TUBA', 'CONGA', 'GRANCASSA', 'SNARE_ORCH', 'TAIKO', 'FRAME',
            'BONGO', 'TUMBA', 'DARBUKA', 'CAJON', 'GONG', 'SUSCYMB', 'CLASH', 'TRIANGLE', 'NEPAL',
            'SLEIGH', 'AGOGO', 'BRAKE', 'BELLTREE', 'CLAVES', 'TEMPLE', 'LOGDRUM', 'MARACAS',
            'CABASA', 'TAMB', 'TAMBROLL', 'GUIRO', 'RATCHET', 'RUB', 'BOW', 'GONGSCRAPE', 'ANVIL',
            'METAL', 'SPOONS', 'CHAIN', 'BRICK', 'BUBBLES', 'GLASS',
            'AC_KICK', 'AC_SNARE', 'AC_RIM', 'AC_STICK', 'AC_HAT', 'AC_OHAT', 'AC_PEDAL',
            'AC_TOM_HI', 'AC_TOM_LO', 'AC_RIDE', 'AC_BELL', 'AC_CRASH',
            'BR_SNARE', 'BR_STIR', 'BR_HAT', 'BR_OHAT', 'BR_RIDE', 'BR_TOM',
            # 0.3.0
            'VIOLINS', 'VIOLIN_TREM', 'VIOLA', 'VIOLA_STAC', 'VIOLA_PIZZ', 'CONTRABASS',
            'CONTRABASS_PIZZ', 'TRUMPET_MUTE', 'TRUMPET_STAC', 'HORN_MUTE', 'TROMBONE_STAC',
            'BRASS_ENS', 'PSALTERY', 'PSALTERY_BOW', 'RENORGAN', 'RECORDER_SOP',
            'RECORDER_TEN', 'RECORDER_BASS', 'FOLKHARP', 'DULCIMER', 'DANTRANH',
            'DANTRANH_TREM', 'GUITAR_AC', 'GUITAR_EL', 'GUITAR_JAZZ', 'LYRE', 'BANJO',
            'HANDCHIMES', 'BALAFON', 'MBIRA', 'TIMPANI', 'CLAPS', 'WOODBLOCK', 'SLAPSTICK',
            'VIBRASLAP', 'FLEXATONE', 'FINGERCYMB', 'MARKTREE', 'COWBELL_AC', 'ROPESNARE',
            'OCEAN',
            # January 2027
            'JZ_KICK', 'JZ_SNARE', 'JZ_STICK', 'JZ_HAT', 'JZ_OHAT', 'JZ_PEDAL', 'JZ_RIDE',
            'JZ_BELL', 'JZ_CRASH', 'JZ_TOM_HI', 'JZ_TOM_LO', 'RK_KICK', 'RK_SNARE', 'RK_RIM',
            'RK_HAT', 'RK_OHAT', 'RK_RIDE', 'RK_CRASH', 'RK_CHINA', 'RK_TOM_HI', 'RK_TOM_MID',
            'RK_TOM_LO', 'FK_KICK', 'FK_SNARE', 'FK_STICK', 'FK_HAT', 'FK_OHAT', 'FK_RIDE',
            'FK_CRASH', 'FK_TOM_HI', 'FK_TOM_LO', 'FK_BELL', 'LF_KICK', 'LF_SNARE',
            'LF_STICK', 'LF_HAT', 'LF_OHAT', 'LF_RIDE', 'LF_TOM', 'E8_KICK', 'E8_SNARE',
            'E8_CLAP', 'E8_HAT', 'E8_OHAT', 'E8_CRASH', 'E8_BELL', 'E8_TOM_HI', 'E8_TOM_LO',
            'E8_RIM', 'E8_SHAKER', 'E9_KICK', 'E9_SNARE', 'E9_CLAP', 'E9_RIM', 'E9_TOM_HI',
            'E9_TOM_LO', 'E9_HAT', 'E9_OHAT', 'E9_RIDE', 'E9_CRASH', 'CN_TAIKO', 'CN_KICK',
            'CN_TOMS', 'CN_STICKS', 'CN_METAL', 'CN_IMPACT', 'CN_HIT', 'CN_SUB', 'CN_WHOOSH',
            'CN_REVERSE', 'CN_SWELL', 'CN_HEART', 'CN_TICK', 'CN_PULSE', 'CN_RUSTLE',
            'CN_SWISH', 'CN_ACCENT', 'CN_STING', 'CN_GLITCH', 'RHODES', 'STEELDRUM', 'EBASS',
            'JBASS', 'ERHU', 'CELLO_SOLO', 'SAX_SOP', 'ORGAN_FULL', 'SCARYPIANO', 'GLASSES',
            'VIBES_BOW', 'TIMPANI_ROLL', 'GUITAR_DIST', 'GUITAR_MUTE', 'GUITAR_POWER',
            'GUITAR_LEAD', 'BASS_DIST', 'ORGAN_ROCK', 'BRAAM', 'CINEPAD', 'DRONE', 'CSBRASS',
            'SOLINA', 'ABASS', 'SUBBASS', 'CRYSTAL', 'SYNPLUCK', 'LEAD', 'ETHER')
# Their synth stand-ins (``fb`` and ``kind`` of the web app), for files opened without the
# recordings.
_STAND_INS = {
    "JZ_KICK": "KICK", "JZ_SNARE": "SNARE", "JZ_STICK": "RIM", "JZ_HAT": "HAT",
    "JZ_OHAT": "OHAT", "JZ_PEDAL": "HAT", "JZ_RIDE": "CRASH", "JZ_BELL": "COWBELL",
    "JZ_CRASH": "CRASH", "JZ_TOM_HI": "TOM", "JZ_TOM_LO": "TOM", "RK_KICK": "KICK",
    "RK_SNARE": "SNARE", "RK_RIM": "RIM", "RK_HAT": "HAT", "RK_OHAT": "OHAT",
    "RK_RIDE": "CRASH", "RK_CRASH": "CRASH", "RK_CHINA": "CRASH", "RK_TOM_HI": "TOM",
    "RK_TOM_MID": "TOM", "RK_TOM_LO": "TOM", "FK_KICK": "KICK", "FK_SNARE": "SNARE",
    "FK_STICK": "RIM", "FK_HAT": "HAT", "FK_OHAT": "OHAT", "FK_RIDE": "CRASH",
    "FK_CRASH": "CRASH", "FK_TOM_HI": "TOM", "FK_TOM_LO": "TOM", "FK_BELL": "COWBELL",
    "LF_KICK": "KICK", "LF_SNARE": "SNARE", "LF_STICK": "RIM", "LF_HAT": "HAT",
    "LF_OHAT": "OHAT", "LF_RIDE": "CRASH", "LF_TOM": "TOM", "E8_KICK": "BOOM",
    "E8_SNARE": "SNARE", "E8_CLAP": "CLAP", "E8_HAT": "HAT", "E8_OHAT": "OHAT",
    "E8_CRASH": "CRASH", "E8_BELL": "COWBELL", "E8_TOM_HI": "TOM", "E8_TOM_LO": "TOM",
    "E8_RIM": "RIM", "E8_SHAKER": "SHAKER", "E9_KICK": "KICK", "E9_SNARE": "SNARE",
    "E9_CLAP": "CLAP", "E9_RIM": "RIM", "E9_TOM_HI": "TOM", "E9_TOM_LO": "TOM",
    "E9_HAT": "HAT", "E9_OHAT": "OHAT", "E9_RIDE": "CRASH", "E9_CRASH": "CRASH",
    "CN_TAIKO": "TOM", "CN_KICK": "BOOM", "CN_TOMS": "TOM", "CN_STICKS": "RIM",
    "CN_METAL": "COWBELL", "CN_IMPACT": "BOOM", "CN_HIT": "SNARE", "CN_SUB": "BOOM",
    "CN_WHOOSH": "SHAKER", "CN_REVERSE": "SHAKER", "CN_SWELL": "CRASH", "CN_HEART": "KICK",
    "CN_TICK": "RIM", "CN_PULSE": "KICK", "CN_RUSTLE": "SHAKER", "CN_SWISH": "SHAKER",
    "CN_ACCENT": "CRASH", "CN_STING": "CRASH", "CN_GLITCH": "RIM",
}
WEB_TO_ADDON.update({i: WEB_TO_ADDON[f] for i, f in _STAND_INS.items()})
_KIND_STAND_INS = {"epiano": "EPIANO", "piano": "EPIANO", "marimba": "MARIMBA", "bass": "BASS",
                   "strings": "STRINGS", "sax": "SAW", "organ": "ORGAN", "sine": "SINE",
                   "saw": "SAW", "pluck": "PLUCK", "brass": "BRASS", "pad": "PAD", "bell": "BELL",
                   "choir": "CHOIR"}
WEB_TO_ADDON.update({row["id"]: (_KIND_STAND_INS[row["kind"]],)
                     for row in web_instruments.INSTRUMENTS
                     if row["id"] in RECORDED and row["id"] not in WEB_TO_ADDON
                     and row["kind"] in _KIND_STAND_INS})
for _web in RECORDED:
    WEB_TO_ADDON[_web] = ("S_" + _web,) + WEB_TO_ADDON.get(_web, ())
ADDON_TO_WEB = {
    "SINE": "SY_FLUTE", "TRIANGLE": "SY_OCARINA", "SQUARE": "SQUARE", "SAW": "SAW",
    "STRINGS": "SY_STRINGS", "PLUCK": "GUITAR", "BELL": "BELL", "EPIANO": "EPIANO",
    "MARIMBA": "SY_MARIMBA", "PAD": "PAD", "BASS": "BASS",
    "DRUM": "DRUM", "KICK": "KICK", "SNARE": "SNARE", "HIHAT": "HAT", "OPENHAT": "OHAT",
    "CRASH": "CRASH", "CLAP": "CLAP", "TOM": "TOM", "COWBELL": "COWBELL", "RIM": "RIM",
    "SHAKER": "SHAKER", "ORGAN": "ORGAN", "CHOIR": "CHOIR", "BRASS": "BRASS",
    "VOICE": "VOICE",  # sung by Chimera in the web app too
    # 0.3.0: the web app has them too
    "GHIRONDA": "GHIRONDA", "CORNAMUSA": "CORNAMUSA", "BOMBARDA": "BOMBARDA", "BOOM": "BOOM",
    "SNAP": "SNAP",
}
ADDON_TO_WEB.update({"S_" + web: web for web in RECORDED})
ADDON_TO_WEB.update({ident: ident for ident in AMBIENTS})
ROOMS = {"hall": "HALL", "room": "ROOM", "concert": "CONCERT", "church": "CHURCH"}
WEB_DRUMS = ("KICK", "SNARE", "CLAP", "HAT", "OHAT", "TOM", "RIM", "SHAKER")
WEB_DRUM_NOTES = {"KICK": 36, "SNARE": 38, "CLAP": 39, "HAT": 42, "OHAT": 46, "TOM": 45,
                  "RIM": 37, "SHAKER": 70}
WEB_DRUM_NOTES.update({row["id"]: row["drum"] for row in web_instruments.INSTRUMENTS
                       if row["drum"] and row["id"] not in WEB_DRUM_NOTES})
# The percussions recorded strong and soft: a light step is drawn with a light stroke.
WEB_SOFT_DRUMS = {row["id"] for row in web_instruments.INSTRUMENTS
                  if row["drum"] and len(row["zones"]) >= 4}
WEB_MODES = ("QUANTIZED", "LEGATO", "OPTICAL", "OPTICAL_LEGATO", "GESTURE")
_CHORDS = {"CHORD_MAJOR": "CHORD_MAJOR", "CHORD_MINOR": "CHORD_MINOR", "CHORD_7": "CHORD_7"}
SCALE_TO_ADDON = {"CHROMATIC": "CHROMATIC", "MAJOR": "MAJOR", "MINOR": "MINOR",
                  "DORIAN": "DORIAN", "PENTA": "PENTA_MAJOR", "BLUES": "BLUES", **_CHORDS}
SCALE_TO_WEB = {"CHROMATIC": "CHROMATIC", "MAJOR": "MAJOR", "MINOR": "MINOR",
                "DORIAN": "DORIAN", "PENTA_MAJOR": "PENTA", "PENTA_MINOR": "PENTA",
                "BLUES": "BLUES", **_CHORDS}
KEY_CHANGES_MAX = 64
# (beats per grid step, add-on time grid)
GRIDS = ((0.0, "OFF"), (1.0, "1_4"), (0.5, "1_8"), (1 / 3, "1_8T"), (0.25, "1_16"),
         (1 / 6, "1_16T"), (0.125, "1_32"))
HARMONIES = ("OFF", "THIRD", "SIXTH", "TRIAD", "FIFTH", "OCTAVE")
BEAT_REVERB = 0.07  # the reverb send of the beats of the web app
LEVEL_MAX = 1.5  # the loudest a level of a web track gets
SWING_MAX = 0.5  # part of a grid step, as GP2M_CompositionSettings.swing
# What only Blender has, kept as it is in the file ("blender" of the project, of a layer and
# of a stroke): the web app does not read it but gives it back, so the composition returns
# whole. Only these names are read back.
BLENDER_ONLY = ("master_volume", "use_master", "min_note", "loop", "sample_rate",
                "row_height", "seconds_width")
BLENDER_LAYER_ONLY = ("fill_mode", "glide", "legato_gap", "legato_strength", "reverb_size",
                      "vinyl_mode", "noise_scale")
BLENDER_FX = ("use_echo", "delay_mix", "delay_beats", "delay_feedback", "use_reverb",
              "reverb_mix", "reverb_size", "use_lofi", "lofi")
ADDON_MIN_ROW_WIDTH = 0.002  # thinnest width (rows) written to the web file


class ProjectError(ValueError):
    pass


@dataclass
class Board:
    """The add-on board a project is converted to / from."""

    bpm: float = 100.0
    length: float = 9.6  # seconds
    low_note: int = 48
    octaves: int = 3
    row_height: float = 0.12
    seconds_width: float = 1.0

    @property
    def seconds_per_beat(self):
        return 60.0 / self.bpm


@dataclass
class Stroke:
    """One stroke in add-on board space (object local X and Z)."""

    x: np.ndarray
    z: np.ndarray
    radius: np.ndarray
    opacity: float = 1.0
    times: np.ndarray = None  # seconds since the stroke began
    instrument: str = "SINE"  # add-on instrument id, or "SMP:<id>" for a web sound
    filled: bool = False
    softness: float = 0.0
    opacities: np.ndarray = None  # per point, when they are not all ``opacity``
    cyclic: bool = False  # a closed outline: heard back to its first point
    material: int = -1  # its instrument in Layer.materials, -1 = the plain one
    free: bool = False  # off the grid (Aggancio "Libero")
    exact: bool = False  # the key that was played, whatever the scale
    cell: int = -1  # the part of the piece it belongs to, when not the one where it begins


@dataclass
class Layer:
    name: str
    mode: str = "QUANTIZED"
    visible: bool = True
    muted: bool = False
    volume: float = 0.85
    beat: bool = False  # a Beat section of the app (its Modificatore nodes leave it alone)
    pan: float = 0.0  # written to the web file only (an import has it on the Mixer's wire)
    reverb: float = 0.0
    harmony: str = "OFF"
    strokes: list = field(default_factory=list)
    mods: dict = field(default_factory=dict)  # layer settings of the modifiers (mods_to_settings)
    filter: dict = None  # DJ filter: {"type", "cutoff", "res", "mix"} (read_filter), None = off
    fx: dict = field(default_factory=dict)  # effects of the layer: the add-on's settings (read_fx)
    voice: dict = field(default_factory=dict)  # the Voce: the add-on's voice_* settings (read_voice)
    repeat: dict = field(default_factory=dict)  # "Ripeti nota": note_repeat* settings (read_repeat)
    ident: str = ""  # the id of the track in the web app (layer or beat), kept by a round trip
    # A track that follows "only through a Strumento": {"levels": [{id, inst, color}], "off": [...]}
    # as the web app wrote them (written back as they came); None for the others.
    plugs: dict = None
    # The volume of its instruments, by Stroke.instrument ("Volume" of the instrument in the
    # add-on, vol of the level in the web app); the ones that are not here play at 1.
    gains: dict = field(default_factory=dict)
    # Only Blender has these (see BLENDER_LAYER_ONLY): settings of the layer, and its
    # instruments [{"inst": Stroke.instrument, "level", "volume", "hidden", "name", "fx",
    # "library", "preset"}].
    blender: dict = field(default_factory=dict)
    materials: list = field(default_factory=list)
    material_names: list = field(default_factory=list)  # in Blender, of ``materials`` (live.py)
    clip: dict = None  # the volume and pan of its clip in the Sequencer (see _own_clip)
    # The reverb is the one its instruments had in common, not the layer's own.
    instrument_reverb: bool = False
    # Every drawing of the layer, [(seconds from the start, [Stroke])] by time; None when there
    # is only ``strokes`` (the one at the start). See web_sections.
    takes: list = None
    # The numbers and switches of its effects moved by keyframes, {setting of the layer: points
    # (place in the loop 0..1, value)} (web app: layer.fxAuto).
    auto: dict = field(default_factory=dict)


@dataclass
class Sound:
    """A sound recorded or imported in the web app."""

    ident: str
    name: str
    root: int
    data: np.ndarray = None  # mono float32 in [-1, 1] at SAMPLE_RATE, or None
    loop: tuple = None  # (start, end) seconds repeated while the note lasts; (0, 0) = all of it


@dataclass
class Project:
    name: str
    board: Board
    scale: str = "MAJOR"
    root: int = 0
    grid: str = "1_16"
    swing: float = 0.0  # part of a grid step the off-beats are late by (0..SWING_MAX)
    quantize: float = 1.0  # how far the notes move to the grid
    ambience: float = 0.0  # the shared room of the whole mix
    blender: dict = field(default_factory=dict)  # settings only Blender has (BLENDER_ONLY)
    layers: list = field(default_factory=list)
    sounds: list = field(default_factory=list)
    skipped: list = field(default_factory=list)  # web instruments with no match (waves)
    room: str = "HALL"  # add-on room (effects.ROOMS) of every reverb
    # Key changes: [(bar from 1, add-on scale, root 0-11)], heard when use_key_changes is on
    key_changes: list = field(default_factory=list)
    use_key_changes: bool = False
    desk: dict = None  # the web app's desk (state.desk): nodes and wires, see desk_graph
    sections: web_sections.Sections = None  # each drawing a section (board.length: all of them)
    # The app plays its synths as the add-on's; False for a project born in the app.
    blender_synths: bool = True
    audio: list = field(default_factory=list)  # [AudioTrack] of the app
    left_out: int = 0  # silent drawings too heavy for the file

    def automation(self, ident):
        """``(volume, pan)`` of a track written along the loop: arrays of ``(place in the
        loop, value)`` or None each (``desk.auto`` of the web app)."""
        auto = self.desk.get("auto") if isinstance(self.desk, dict) else None
        out = []
        for key, low in (("v", 0.0), ("p", -1.0)):
            points = auto.get(f"{key}:{ident}") if isinstance(auto, dict) and ident else None
            points = sorted((_clamp(_num(q[0], 0.0), 0.0, 1.0), _clamp(_num(q[1], 0.0), low, 1.0))
                            for q in _list(points)[:AUTO_MAX]
                            if isinstance(q, (list, tuple)) and len(q) >= 2)
            out.append(np.asarray(points, dtype=np.float64) if points else None)
        return tuple(out)

    def automate(self, ident, volume, pan):
        """Write them (None: the track has none)."""
        if not isinstance(self.desk, dict) or not ident:
            return
        auto = self.desk.get("auto")
        auto = dict(auto) if isinstance(auto, dict) else {}
        for key, points in (("v", volume), ("p", pan)):
            auto.pop(f"{key}:{ident}", None)
            if points is not None:
                auto[f"{key}:{ident}"] = [[round(float(f), 7), round(float(v), 5)]
                                          for f, v in points]
        self.desk.pop("auto", None)
        if auto:
            self.desk["auto"] = auto


@dataclass
class AudioTrack:
    """An audio track of the app: a recording or a file, cut in clips."""

    ident: str
    name: str
    clips: list  # desk_sounds.read_clips
    muted: bool = False
    volume: float = 0.9
    pan: float = 0.0
    color: str = ""
    data: np.ndarray = None  # (n, 2) float32 at SAMPLE_RATE
    file: dict = None  # the File audio node it is in Blender (web_io.restore_file)


def _decode_stereo(pair):
    """The two channels of a recording (base64, 16 bit) as ``(n, 2)`` floats, or None."""
    try:
        sides = [_decode_sound(text) for text in (pair[0], pair[-1])]
    except (TypeError, IndexError, KeyError):
        return None
    if any(side is None for side in sides):
        return None
    n = min(len(side) for side in sides)
    return np.stack([side[:n] for side in sides], axis=1) if n else None


def _levels(raw):
    """The levels of a web track ({instrument: gain}): one per instrument, 0 when muted."""
    out = {}
    for v in _list(raw.get("levels")):
        if isinstance(v, dict) and isinstance(v.get("inst"), str):
            out[v["inst"]] = 0.0 if v.get("muted") else _clamp(_num(v.get("vol"), 1.0), 0.0, LEVEL_MAX)
    return out


def _clamp(value, low, high):
    return max(low, min(high, value))


def _num(value, default):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    return value if math.isfinite(value) else default


def _list(value):
    """``value`` when it is a list, else an empty one (a damaged or foreign file)."""
    return value if isinstance(value, list) else []


def _ident(value):
    """An id of the file (a layer's, a stroke's layer) usable as a key, else None."""
    return value if isinstance(value, (str, int, float)) and not isinstance(value, bool) \
        else None


def addon_instrument(web_id, available):
    """Add-on instrument for a web instrument id (``available``: add-on ids)."""
    for ident in WEB_TO_ADDON.get(web_id, ()):
        if ident in available:
            return ident
    return None


def web_key(scale, root):
    """``(web scale, root)`` with the same notes. The web app has one pentatonic: the minor
    one is the major one that starts three semitones above."""
    return (SCALE_TO_WEB.get(scale, "MAJOR"),
            (int(root) + (3 if scale == "PENTA_MINOR" else 0)) % 12)


def _own(raw):
    """The "blender" block of a project, a layer or a stroke, {} without one."""
    block = raw.get("blender") if isinstance(raw, dict) else None
    return block if isinstance(block, dict) else {}


def _same(a, b, tolerance=1e-3):
    return abs(_num(a, math.nan) - _num(b, math.nan)) <= tolerance


def _simple(values, names):
    """The plain values of ``values`` with one of ``names``."""
    return {k: values[k] for k in names if isinstance(values, dict)
            and isinstance(values.get(k), (bool, int, float, str))
            and values[k] == values[k]}


def _curve_points(raw):
    """Points ``(place in the loop 0..1, value)`` of a curve of the file, or None."""
    points = sorted((_clamp(_num(q[0], 0.0), 0.0, 1.0), _num(q[1], 0.0))
                    for q in _list(raw)[:AUTO_MAX] if isinstance(q, (list, tuple)) and len(q) >= 2)
    return np.asarray(points, dtype=np.float64) if points else None


def _materials(raw):
    out = []
    for m in _list(_own(raw).get("materials"))[:256]:
        if not isinstance(m, dict) or not isinstance(m.get("inst"), str):
            m = {"inst": ""}  # kept: the strokes count on their places
        library = m.get("library")
        out.append({"inst": m["inst"], "level": _num(m.get("level"), 1.0),
                    "volume": _clamp(_num(m.get("volume"), 1.0), 0.0, 2.0),
                    "name": str(m.get("name") or "")[:60],
                    "fx": _simple(m.get("fx"), BLENDER_FX),
                    "auto": {k: v for k, v in (
                        (str(k), _curve_points(p)) for k, p in (
                            m["auto"].items() if isinstance(m.get("auto"), dict) else ()))
                        if v is not None},
                    "hidden": bool(m.get("hidden")),
                    "library": library if isinstance(library, str) else "",
                    "preset": str(m.get("preset") or "0")[:12]})
    return out


def _own_clip(clip, raw, state):
    """The volume and pan of a layer's clip in Blender, written on the wires of its track or,
    without them, in its own volume: ``{"volume", "pan", "wires": {id: (vol, pan)}}`` or
    ``{"volume", "pan", "layer": its volume alone}``. None when the web app changed them."""
    if not isinstance(clip, dict):
        return None
    out = {"volume": _clamp(_num(clip.get("volume"), 1.0), 0.0, 100.0),
           "pan": _clamp(_num(clip.get("pan"), 0.0), -1.0, 1.0),
           "louder": _clamp(_num(clip.get("louder"), 1.0), 1.0, 100.0)}
    if clip.get("moves") == "opacity":
        out["moves"] = "opacity"
    if "layer" in clip:
        if not (_same(clip.get("vol"), raw.get("volume")) and _same(clip.get("p"), raw.get("pan"))):
            return None
        out["layer"] = _clamp(_num(clip["layer"], 1.0), 0.0, 1.0)
        return out
    desk = state.get("desk") if isinstance(state.get("desk"), dict) else {}
    links = {w["id"]: w for w in _list(desk.get("links"))
             if isinstance(w, dict) and isinstance(w.get("id"), str)}
    wires = {}
    for wire in _list(clip.get("wires")):
        link = links.get(wire[0]) if isinstance(wire, list) and len(wire) == 5 \
            and isinstance(wire[0], str) else None
        if link is None or not (_same(wire[3], link.get("vol", 1.0))
                                and _same(wire[4], link.get("pan", 0.0))):
            return None
        wires[wire[0]] = (_num(wire[1], 1.0), _num(wire[2], 0.0))
    out["wires"] = wires
    return out if wires else None


def _own_board(state, bpm, bars):
    """``(bpm, length)`` as they were in Blender, None each when the web app changed them
    (it has whole bars and 40-220 BPM)."""
    own = _own(state)
    real = _num(own.get("bpm"), 0.0)
    if not 20.0 <= real <= 300.0 or not _same(_clamp(real, 40.0, 220.0), bpm):
        return None, None
    length = _num(own.get("length"), 0.0)
    if not 0.5 <= length <= 600.0 or whole_bars(length, 60.0 / real) != bars:
        return real, None
    return real, length


AUTO_MAX = 4000  # points of an automation (the web app keeps no more)


def whole_bars(length, seconds_per_beat):
    """Every bar begun: the end of a composition that stops inside a bar is not cut."""
    return int(_clamp(math.ceil(length / seconds_per_beat / 4 - 0.01), 1, 32))


def _own_key(own, scale, root):
    """The add-on's scale and root of a web key, ``own`` (its own ones) when they are the same."""
    if isinstance(own, (list, tuple)) and len(own) == 2 and own[0] in SCALE_TO_WEB \
            and isinstance(own[1], int) and web_key(*own) == (scale, int(_num(root, 0)) % 12):
        return own[0], own[1] % 12
    return SCALE_TO_ADDON.get(scale, "MAJOR"), int(_num(root, 0)) % 12


def grid_ident(beats):
    beats = _num(beats, 0.25)
    return min(GRIDS, key=lambda g: abs(g[0] - beats))[1]


def grid_beats(ident):
    return next((b for b, i in GRIDS if i == ident), 0.25)


# --- Web → add-on -----------------------------------------------------------------------

_FILTER_CURVES = {"filter_cutoff": "cutoff", "filter_resonance": "res", "filter_mix": "mix"}
AUTO_SWITCHES = ("use_echo", "use_reverb", "use_lofi", "use_filter")


def _auto_base(entry, name):
    """The value of a setting in a layer of the web app, to know if it was changed there (as
    fxCurveBase of the app). None: the app has no such setting."""
    filt = read_filter(entry.get("filter"))
    if name == "use_filter":
        return filt is not None
    if name in _FILTER_CURVES:
        return filt[_FILTER_CURVES[name]] if filt else None
    reverb = _num(entry.get("reverb"), 0.25)
    if name in ("reverb_mix", "use_reverb"):
        return reverb > 0 if name == "use_reverb" else reverb
    if name == "reverb_size":
        return 0
    fx = entry.get("fx") if isinstance(entry.get("fx"), dict) else {}
    return fx.get(name, False if name in FX_SWITCHES else FX_NUMBERS.get(name, (None,))[0])


def write_auto(entry, auto):
    return {name: {"v": _auto_base(entry, name),
                   "p": [[round(float(f), 7), round(float(v), 6)] for f, v in points]}
            for name, points in auto.items()}


def read_auto(entry):
    """The curves of the effects of a web layer that still count: ``{setting: points}``."""
    out = {}
    raw = entry.get("fxAuto")
    for name, curve in raw.items() if isinstance(raw, dict) else ():
        if not isinstance(curve, dict):
            continue
        now, then = _auto_base(entry, name), curve.get("v")
        if now != then and not (type(now) in (int, float) and _same(now, then, 1e-4)):
            continue  # set by hand in the web app
        points = _curve_points(curve.get("p"))
        if points is not None:
            out[name] = points
    return out


def heard_take(takes):
    """``(seconds, strokes)`` of the drawing heard without sections: the one at the start."""
    before = [take for take in takes if take[0] <= 1e-6]
    return before[-1] if before else takes[0]


def _stroke_from_web(st, board, instrument):
    pts = [q for q in _list(st.get("pts")) if isinstance(q, (list, tuple)) and len(q) >= 3]
    pts = [q for q in pts if all(math.isfinite(_num(v, math.nan)) for v in q[:3])]
    if not pts:
        return None
    arr = np.array([[float(q[0]), float(q[1]), float(q[2]),
                     _num(q[3], math.nan) if len(q) > 3 else math.nan] for q in pts])
    spb = board.seconds_per_beat
    x = arr[:, 0] * spb * board.seconds_width
    z = (arr[:, 1] - board.low_note) * board.row_height
    radius = np.maximum(arr[:, 2], ADDON_MIN_ROW_WIDTH) * board.row_height / 2
    ms = arr[:, 3]
    times = None
    if np.all(np.isfinite(ms)) and len(ms) > 1 and ms[-1] > ms[0]:
        times = np.maximum.accumulate((ms - ms[0]) / 1000.0)
    brush = st.get("brush") or "smooth"
    opacity = _clamp(_num(st.get("op"), 1.0), 0.05, 1.0)
    if brush == "pencil":  # graphite: a darker sound, like the web app
        opacity *= 0.65
    filled = brush == "fill" and len(x) >= 3
    own = _own(st)
    softness = _clamp(_num(own.get("soft"), 0.0), 0.0, 1.0)
    if (softness >= 0.5) != (brush == "air"):  # (changed in the web app)
        softness = 0.8 if brush == "air" else 0.0
    out = Stroke(x=x, z=z, radius=radius, opacity=opacity, times=times,
                 instrument=instrument, filled=filled, softness=softness,
                 free=st.get("free") is True, exact=st.get("exact") is True)
    if isinstance(own.get("m"), int):
        out.material = own["m"]
    tag = own.get("cell")
    if isinstance(tag, list) and len(tag) == 2 and isinstance(tag[0], int) \
            and _same(tag[1], arr[0, 0], 1e-4):  # (moved in the web app: where it is now)
        out.cell = tag[0]
    ops = _list(own.get("op"))
    if len(ops) == len(x):  # as many points as then: the opacity of each one
        ops = np.array([_clamp(_num(v, 1.0), 0.0, 1.0) for v in ops])
        mean = max(float(np.mean(ops)), 0.05)
        out.opacities = ops if _same(mean, opacity) else np.clip(ops * opacity / mean, 0, 1)
    if own.get("cyc") and not filled:
        closed = own["cyc"] == 1  # written with its first point again at the end
        if not closed:
            out.cyclic = True
        elif len(x) > 3 and x[0] == x[-1] and z[0] == z[-1]:
            out.cyclic = True
            for name in ("x", "z", "radius", "times", "opacities"):
                values = getattr(out, name)
                setattr(out, name, None if values is None else values[:-1])
    return out


def beat_hits(beat, bars):
    """``[(beat position, web drum id, velocity 0..1)]`` of :func:`_beat_steps`."""
    return [(pos, ident, vel) for pos, ident, vel, _soft in _beat_steps(beat, bars)]


def _beat_steps(beat, bars):
    """``[(beat position, web drum id, velocity 0..1, soft)]`` of the web Beat section.

    ``steps`` is the loop's length: 16 or 32 in older projects (with patterns A and B in a
    chain), any number of bars since the long grid, where each track may have its own swing.
    """
    if not isinstance(beat, dict) or not beat.get("on", True):
        return []
    tracks = beat.get("tracks") if isinstance(beat.get("tracks"), dict) else {}
    steps = int(_clamp(_num(beat.get("steps"), 16), 1, 32 * 16))
    swing = _clamp(_num(beat.get("swing"), 0.0), 0.0, 1.0)
    ab = bool(beat.get("ab"))
    chain = _list(beat.get("chain"))
    order = [i for i in _list(beat.get("order")) if isinstance(i, str) and i in WEB_DRUM_NOTES] \
        or WEB_DRUMS  # with the percussions added to the eight of a new beat
    hits = []
    for s in range(int(bars) * 16):
        i = s % steps
        which = (chain[(s // steps) % 32] if (s // steps) % 32 < len(chain) else "A") if ab else "A"
        if which == "-":
            continue
        for ident in order:
            tr = tracks.get(ident)
            if not isinstance(tr, dict) or tr.get("mute"):
                continue
            pattern = _list(tr.get("pB" if which == "B" else "p"))
            v = int(_num(pattern[i], 0)) if i < len(pattern) else 0
            if not v:
                continue
            own = _clamp(_num(tr.get("swing"), swing), 0.0, 1.0)
            pos = s * 0.25 + (own * 0.125 if s % 2 else 0.0)
            vel = (1.0 if v == 2 else 0.7) * _clamp(_num(tr.get("vol"), 1.0), 0.0, 1.0)
            hits.append((pos, ident, vel, v == 1))
    return hits


def _beats(state):
    """The web beats: ``state["beats"]`` (one per beat track) or, in older files, ``state["beat"]``."""
    beats = state.get("beats")
    if isinstance(beats, list):
        return [b for b in beats if isinstance(b, dict)]
    return [state.get("beat")] if isinstance(state.get("beat"), dict) else []


def _beat_layer(beat, board, available, name):
    hits = _beat_steps(beat, round(board.length / board.seconds_per_beat / 4))
    if not hits:
        return None
    volume = _clamp(_num(beat.get("volume"), 0.8), 0.0, 1.0)
    # Optical: the hits keep their exact (swung) place instead of snapping to the grid.
    layer = Layer(name=name, mode="OPTICAL", volume=volume,
                  reverb=BEAT_REVERB)  # as the web app sends it
    spb, h = board.seconds_per_beat, board.row_height
    for pos, ident, vel, soft in hits:
        inst = addon_instrument(ident, available)
        if inst is None:
            continue
        pitch = _clamp(WEB_DRUM_NOTES[ident], board.low_note,
                       board.low_note + board.octaves * 12 - 1)
        x0 = pos * spb * board.seconds_width
        x = np.array([x0, x0 + 0.05 * spb * board.seconds_width])
        z = np.full(2, (pitch - board.low_note + 0.5) * h)
        radius = np.full(2, (0.35 + 0.45 * vel) * h / 2)
        layer.strokes.append(Stroke(x=x, z=z, radius=radius, instrument=inst,
                                    opacity=0.5 if soft and ident in WEB_SOFT_DRUMS else 1.0))
    return layer


def _loop(raw):
    """The part of a sound that repeats, ``(start, end)`` in seconds, or None."""
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    start, end = max(_num(raw[0], 0.0), 0.0), max(_num(raw[1], 0.0), 0.0)
    return (start, end) if end > start else (0.0, 0.0)


def _decode_sound(b64):
    try:
        raw = base64.b64decode(b64, validate=False)
    except (ValueError, TypeError):
        return None
    data = np.frombuffer(raw[: len(raw) // 2 * 2], dtype="<i2")
    return (data.astype(np.float32) / 32767.0) if len(data) else None


def parse(text, available, row_height=0.12, seconds_width=1.0, beat_layer_name="Beat",
          keep_unplugged=False):
    """Read a web project (.json text) into a :class:`Project`.

    ``available``: instrument ids the add-on knows (``synth.INSTRUMENT_BY_ID``);
    ``row_height`` and ``seconds_width``: size of the board the strokes are placed on.
    """
    try:
        data = json.loads(text)
    except (ValueError, TypeError) as error:
        raise ProjectError(f"non è un file JSON ({error})") from None
    state = data.get("state", data) if isinstance(data, dict) else None
    if not isinstance(state, dict) or not isinstance(state.get("layers"), list) \
            or not state["layers"]:
        raise ProjectError("non è un progetto della web app")
    bpm = _clamp(_num(state.get("bpm"), 100.0), 20.0, 300.0)
    bars = int(_clamp(round(_num(state.get("bars"), 4)), 1, 32))
    if data.get("version", VERSION) == 1 and "length" in state:  # oldest saves: seconds
        bars = int(_clamp(round(_num(state["length"], 8) / (60 / bpm) / 4), 1, 32))
    own = _own(state)
    real_bpm, real_length = _own_board(state, bpm, bars)
    bpm = real_bpm or bpm
    board = Board(bpm=bpm, length=real_length or _clamp(bars * 4 * 60.0 / bpm, 1.0, 300.0),
                  low_note=int(_clamp(round(_num(state.get("low"), 48)), 9, 96)),
                  octaves=int(_clamp(round(_num(state.get("octaves"), 3)), 1, 8)),
                  row_height=row_height, seconds_width=seconds_width)
    scale, root = _own_key(own.get("key"), state.get("scale"), state.get("root"))
    project = Project(
        name=str(state.get("name") or "Composizione")[:60], board=board,
        scale=scale, root=root, grid=grid_ident(state.get("grid", 0.25)),
        room=ROOMS.get(state.get("room"), "HALL"),
        swing=_clamp(_num(state.get("swing"), 0.0), 0.0, SWING_MAX),
        quantize=_clamp(_num(state.get("quant"), 1.0), 0.0, 1.0),
        ambience=_clamp(_num(state.get("ambience"), 0.0), 0.0, 1.0),
        blender=_simple(own, BLENDER_ONLY),
        blender_synths=state.get("synth") == "blender",
    )
    found = web_sections.read(state.get("sections"), own.get("sections"),
                              board.seconds_per_beat, bars * 4 * board.seconds_per_beat)
    project.key_changes = read_key_changes(state.get("keys"), own.get("keys"))
    project.use_key_changes = bool(state.get("keysOn")) and bool(project.key_changes)
    sounds = data.get("sounds") if isinstance(data.get("sounds"), dict) else {}
    for meta in _list(state.get("samples")):
        if isinstance(meta, dict) and str(meta.get("id", "")).startswith("SMP:"):
            project.sounds.append(Sound(
                ident=meta["id"], name=str(meta.get("name") or "Suono")[:60],
                root=int(_clamp(round(_num(meta.get("root"), 60)), 0, 127)),
                data=_decode_sound(sounds[meta["id"]]) if meta["id"] in sounds else None,
                loop=_loop(meta.get("loop"))))
    sound_ids = {s.ident for s in project.sounds if s.data is not None}

    by_id, levels, plugged = {}, {}, set()
    for raw in state["layers"]:
        if not isinstance(raw, dict):
            continue
        harmony = raw.get("harmony", "OFF")
        layer = Layer(
            name=str(raw.get("name") or "Livello")[:60],
            mode=raw.get("mode") if raw.get("mode") in WEB_MODES else "QUANTIZED",
            visible=raw.get("visible", True) is not False,
            muted=bool(raw.get("muted", raw.get("visible") is False)),
            volume=_clamp(_num(raw.get("volume"), 0.85), 0.0, 1.0),
            reverb=_clamp(_num(raw.get("reverb"), 0.0), 0.0, 1.0),
            harmony=harmony if harmony in HARMONIES else "OFF",
            filter=read_filter(raw.get("filter")),
            fx=read_fx(raw.get("fx")),
            voice=read_voice(raw.get("voice")),
            repeat=read_repeat(raw.get("repeat")),
            mods=mods_to_settings((raw.get("mods") if isinstance(raw.get("mods"), list) else [])
                                  + (state.get("mods") if isinstance(state.get("mods"), list)
                                     else []), board.low_note, board.octaves),
        )
        layer.ident = str(_ident(raw.get("id")) or "")
        layer.auto = read_auto(raw)
        mine = _own(raw)
        layer.blender = _simple(mine, BLENDER_LAYER_ONLY)
        layer.materials = _materials(raw)
        layer.instrument_reverb = "instReverb" in mine and _same(mine["instReverb"], layer.reverb)
        layer.clip = _own_clip(mine.get("clip"), raw, state)
        if layer.clip is None and isinstance(mine.get("clip"), dict):  # changed in the web app
            louder = max(_num(mine["clip"].get("louder"), 1.0), 1.0)
            for m in layer.materials:
                m["volume"] = min(m["volume"] * louder, 2.0)
        project.layers.append(layer)
        by_id[_ident(raw.get("id"))] = layer
        levels[_ident(raw.get("id"))] = _levels(raw)
        if isinstance(raw.get("off"), list) and not raw.get("sing"):
            plugged.add(_ident(raw.get("id")))  # follows the rule: no Strumento, no sound
            layer.plugs = {"off": [str(i) for i in raw["off"] if isinstance(i, str)][:64],
                           "levels": [{k: v[k] for k in ("id", "inst", "color") if k in v}
                                      for v in _list(raw.get("levels"))
                                      if isinstance(v, dict) and isinstance(v.get("inst"), str)
                                      and isinstance(v.get("id"), str)][:64]}

    def read_stroke(st, lid):
        """A stroke of the file as one of the layer ``lid``, None when it is not heard."""
        if not isinstance(st, dict):
            return None
        level = levels[lid].get(str(st.get("inst") or "EPIANO"))
        if level is None and lid in plugged and not keep_unplugged:
            return None  # its instrument is not plugged into the track (layer.off): silent
        # (kept, the Scrivania silences them: plugging an instrument back brings them in)
        if level is not None and level <= 0 and not keep_unplugged:
            return None  # the track's level of this instrument is muted (kept: at volume 0)
        web_inst = str(st.get("inst") or "EPIANO")
        if web_inst in sound_ids:
            inst = web_inst
        else:
            inst = addon_instrument(web_inst, available)
            if inst is None:
                if web_inst not in project.skipped:
                    project.skipped.append(web_inst)
                inst = addon_instrument("EPIANO", available) or "SINE"
        stroke = _stroke_from_web(st, board, inst)
        if stroke is not None and level is not None and level != 1.0:
            by_id[lid].gains[stroke.instrument] = level
        return stroke

    def read_strokes(raw, lid):
        return [st for st in (read_stroke(v, lid) for v in _list(raw)) if st is not None]

    for st in _list(state.get("strokes")):
        lid = _ident(st.get("layer")) if isinstance(st, dict) else None
        if lid not in by_id:
            continue
        stroke = read_stroke(st, lid)
        if stroke is not None:
            by_id[lid].strokes.append(stroke)
    silent = {}  # layer -> the strokes of each section that are not on the board
    for raw in state["layers"]:
        lid = _ident(raw.get("id")) if isinstance(raw, dict) else None
        if lid not in by_id:
            continue
        mine, layer = _own(raw), by_id[lid]
        if found is not None:
            rest = {}
            for item in _list(mine.get("rest")):
                if isinstance(item, list) and len(item) == 3 and isinstance(item[0], int) \
                        and isinstance(item[1], list) and len(item[1]) == len(_list(item[2])):
                    rest[item[0]] = [(int(_num(n, 0)), st) for n, st in zip(
                        item[1], (read_stroke(v, lid) for v in item[2])) if st is not None]
            silent[id(layer)] = (rest, {k for k in _list(mine.get("keys")) if isinstance(k, int)})
        elif state.get("sections") is None and "at" in mine:
            others = [(_num(item[0], 0.0), read_strokes(item[1], lid))
                      for item in _list(mine.get("drawings"))
                      if isinstance(item, list) and len(item) == 2]
            layer.takes = sorted([(_num(mine["at"], 0.0), layer.strokes), *others],
                                 key=lambda take: take[0])
    beats = _beats(state)
    for i, b in enumerate(beats):
        own = b.get("name") if isinstance(b.get("name"), str) and b.get("name").strip() else ""
        label = beat_layer_name if len(beats) == 1 else own or f"{beat_layer_name} {i + 1}"
        layer = _beat_layer(b, board, available, label)
        if layer is not None:
            layer.ident = str(_ident(b.get("id")) or "")
            layer.beat = True
            project.layers.append(layer)
    if found is not None:  # one drawing for each section
        project.sections, takes = web_sections.roll(
            [(layer.strokes, *silent.get(id(layer), ({}, set()))) for layer in project.layers],
            *found, board)
        for layer, mine in zip(project.layers, takes):
            layer.takes, layer.strokes = mine, mine[0][1]
    if isinstance(state.get("desk"), dict):
        project.desk = state["desk"]
    recordings = data.get("audio") if isinstance(data.get("audio"), dict) else {}
    files = state["blender"].get("files") if isinstance(state.get("blender"), dict) else None
    for raw in _list(state.get("audio")):
        if not isinstance(raw, dict) or not str(raw.get("id", "")).startswith("AUD:"):
            continue
        ident = raw["id"]
        track = AudioTrack(
            ident=ident, name=str(raw.get("name") or "Audio")[:60], muted=bool(raw.get("muted")),
            volume=_clamp(_num(raw.get("volume"), 0.9), 0.0, 1.5),
            pan=_clamp(_num(raw.get("pan"), 0.0), -1.0, 1.0),
            color=raw.get("color") if isinstance(raw.get("color"), str) else "",
            clips=desk_sounds.read_clips(raw.get("clips")),
            data=_decode_stereo(recordings.get(ident)),
            file=files.get(ident) if isinstance(files, dict)
            and isinstance(files.get(ident), dict) else None)
        project.audio.append(track)
    return project


# --- Add-on → web -----------------------------------------------------------------------

# --- Modifiers (the web app's stack ↔ the add-on's fixed panels) ------------------------

_UNITS = {"scale": "SCALE", "semi": "SEMITONES"}
_FADE_DIRS = {"in": "IN", "out": "OUT", "both": "BOTH"}
_FADE_SCOPES = {"stroke": "STROKE", "song": "SONG"}


def _key(table, value, default):
    return table.get(value, default)


FILTER_TYPES = ("LOWPASS", "HIGHPASS", "BANDPASS")  # effects.FILTER_TYPES


def read_filter(raw):
    """The DJ filter of a layer of the web app, checked: ``{"type": LOWPASS | HIGHPASS |
    BANDPASS, "cutoff": 0..1, "res": 0..1, "mix": 0..1}``, or None when it is off."""
    if not isinstance(raw, dict):
        return None
    mix = _clamp(_num(raw.get("mix"), 0.0), 0.0, 1.0)
    if mix <= 0 or raw.get("on") is False:
        return None
    kind = raw.get("type") if raw.get("type") in FILTER_TYPES else "LOWPASS"
    return {"type": kind, "cutoff": round(_clamp(_num(raw.get("cutoff"), 1.0), 0.0, 1.0), 4),
            "res": round(_clamp(_num(raw.get("res"), 0.0), 0.0, 1.0), 4),
            "mix": round(mix, 4)}


# The effects of a layer: the web app keeps the add-on's own names (props.GP2M_LayerSettings),
# name -> (default, low, high) for numbers, or the choices. A switch (use_*) and its settings.
FX_NUMBERS = {
    "delay_mix": (0.3, 0.0, 1.0), "delay_beats": (0.75, 0.125, 4.0), "delay_feedback": (0.35, 0.0, 0.9),
    "lofi": (0.4, 0.0, 1.0), "varispeed": (0.0, -36.0, 24.0),
    "vinyl_amount": (1.0, 0.0, 1.0), "vinyl_beats": (1.0, 0.125, 8.0), "vinyl_every": (4.0, 0.25, 64.0),
    "repeat_mix": (1.0, 0.0, 1.0), "repeat_beats": (0.25, 1 / 32, 4.0), "repeat_every": (4.0, 0.25, 64.0),
    "gate_depth": (1.0, 0.0, 1.0), "gate_beats": (0.25, 1 / 16, 4.0),
    "distortion": (0.5, 0.0, 1.0), "distortion_tone": (0.6, 0.0, 1.0),
    "mod_mix": (0.5, 0.0, 1.0), "mod_rate": (0.6, 0.02, 10.0), "mod_depth": (0.6, 0.0, 1.0),
    "mod_feedback": (0.4, -0.9, 0.9),
    "vocal_mix": (1.0, 0.0, 1.0), "vocal_rate": (1.0, 0.05, 8.0), "vocal_shift": (0.0, -12.0, 12.0),
    "pitch_shift": (12.0, -24.0, 24.0), "pitch_mix": (1.0, 0.0, 1.0),
    "grain_mix": (0.5, 0.0, 1.0), "grain_beats": (0.5, 0.0625, 8.0), "grain_size": (0.08, 0.01, 0.5),
    "grain_pitch": (0.0, -24.0, 24.0), "grain_spray": (0.3, 0.0, 1.0), "grain_feedback": (0.3, 0.0, 0.9),
    "freeze_mix": (1.0, 0.0, 1.0), "freeze_beats": (4.0, 0.25, 32.0), "freeze_smear": (0.3, 0.0, 1.0),
    "canon_voices": (2, 1, 4), "canon_delay": (4.0, 0.25, 32.0), "canon_transpose": (0, -24, 24),
    "eq_low": (0.0, -15.0, 15.0), "eq_mid": (0.0, -15.0, 15.0), "eq_high": (0.0, -15.0, 15.0),
    "eq_mid_hz": (1000.0, 200.0, 5000.0),
    "comp_threshold": (-18.0, -48.0, 0.0), "comp_ratio": (4.0, 1.0, 20.0),
    "comp_attack": (10.0, 0.5, 100.0), "comp_release": (150.0, 20.0, 1000.0),
    "comp_mix": (1.0, 0.0, 1.0),
    "stereo_width": (1.5, 0.0, 2.0), "stereo_pan": (0.0, 0.0, 1.0),
    "stereo_pan_beats": (2.0, 0.0625, 4.0),
}
FX_INTS = ("canon_voices", "canon_transpose")
FX_CHOICES = {
    "gate_shape": ("SQUARE", "SINE", "PUMP"), "distortion_kind": ("TAPE", "OVERDRIVE", "FUZZ", "FOLD"),
    "mod_kind": ("CHORUS", "FLANGER", "PHASER"),
    "vocal_kind": ("A", "E", "I", "O", "U", "TALK", "UNDERWATER"),
}
# Each switch and the settings it turns on (the web app has no Riverbero switch: its reverb is the
# layer's send, "reverb"; nor Dal vivo, the add-on's live recording of the effects).
FX_SWITCHES = {
    "use_echo": ("delay_mix", "delay_beats", "delay_feedback"), "use_lofi": ("lofi",),
    "use_varispeed": ("varispeed",), "use_vinyl": ("vinyl_amount", "vinyl_beats", "vinyl_every"),
    "use_repeat": ("repeat_mix", "repeat_beats", "repeat_every"),
    "use_gate": ("gate_depth", "gate_beats", "gate_shape"),
    "use_distortion": ("distortion", "distortion_kind", "distortion_tone"),
    "use_modulation": ("mod_kind", "mod_mix", "mod_rate", "mod_depth", "mod_feedback"),
    "use_vocal": ("vocal_kind", "vocal_mix", "vocal_rate", "vocal_shift"),
    "use_pitch": ("pitch_shift", "pitch_mix"),
    "use_grain": ("grain_mix", "grain_beats", "grain_size", "grain_pitch", "grain_spray",
                  "grain_feedback"),
    "use_freeze": ("freeze_mix", "freeze_beats", "freeze_smear"),
    "use_canon": ("canon_voices", "canon_delay", "canon_transpose"),
    "use_eq": ("eq_low", "eq_mid", "eq_high", "eq_mid_hz"),
    "use_comp": ("comp_threshold", "comp_ratio", "comp_attack", "comp_release", "comp_mix"),
    "use_stereo": ("stereo_width", "stereo_pan", "stereo_pan_beats"),
}
# An effect switched on with its amount at zero would be silent: it starts from the default
# (as props._switch_on).
FX_AMOUNTS = {"use_echo": "delay_mix", "use_lofi": "lofi", "use_vinyl": "vinyl_amount",
              "use_repeat": "repeat_mix", "use_gate": "gate_depth", "use_canon": "canon_voices",
              "use_comp": "comp_mix"}


def _fx_value(name, value):
    if name in FX_CHOICES:
        return value if value in FX_CHOICES[name] else FX_CHOICES[name][0]
    default, low, high = FX_NUMBERS[name]
    number = _clamp(_num(value, default), low, high)
    return int(round(number)) if name in FX_INTS else round(float(number), 4)


def read_fx(raw):
    """The effects of a layer of the web app, checked: the add-on's layer settings (``use_echo``,
    ``delay_mix``...) of the effects that are on, with their settings. Off ones are left out."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for switch, names in FX_SWITCHES.items():
        if raw.get(switch) is not True:
            continue
        out[switch] = True
        for name in names:
            out[name] = _fx_value(name, raw.get(name))
        amount = FX_AMOUNTS.get(switch)
        if amount and out[amount] <= (1 if amount == "canon_voices" else 0):
            out[amount] = FX_NUMBERS[amount][0]
    return out


def write_fx(values):
    """The web app's ``fx`` of layer settings (a dict with the add-on's names): the effects that
    are on, with their settings."""
    out = {}
    get = (values or {}).get
    for switch, names in FX_SWITCHES.items():
        if not get(switch):
            continue
        out[switch] = True
        for name in names:
            out[name] = _fx_value(name, get(name, FX_CHOICES.get(name, FX_NUMBERS.get(name))[0]))
    return out


VOICE_MODES = ("SING", "SPEAK")
VOICE_LANGUAGES = ("IT", "EN", "TR", "FI", "IPA")
VOICE_TEXT_MAX = 2000


def read_voice(raw):
    """The Voce of a layer of the web app (``{"text", "mode", "lang", "female", "child",
    "vibrato"}``) as the add-on's settings (``voice_text``...), or {} when it has none."""
    if not isinstance(raw, dict):
        return {}
    return {"voice_text": str(raw.get("text") or "")[:VOICE_TEXT_MAX],
            "voice_mode": raw.get("mode") if raw.get("mode") in VOICE_MODES else "SING",
            "voice_language": raw.get("lang") if raw.get("lang") in VOICE_LANGUAGES else "IT",
            "voice_female": round(_clamp(_num(raw.get("female"), 0.0), 0.0, 1.0), 4),
            "voice_child": round(_clamp(_num(raw.get("child"), 0.0), 0.0, 1.0), 4),
            "voice_vibrato": round(_clamp(_num(raw.get("vibrato"), 35.0), 0.0, 150.0), 3)}


def write_voice(values):
    """The web app's ``voice`` of layer settings, or None when the voice is all defaults."""
    get = (values or {}).get
    voice = read_voice({"text": get("voice_text", ""), "mode": get("voice_mode", "SING"),
                        "lang": get("voice_language", "IT"), "female": get("voice_female", 0.0),
                        "child": get("voice_child", 0.0), "vibrato": get("voice_vibrato", 35.0)})
    if voice == read_voice({}):
        return None
    return {"text": voice["voice_text"], "mode": voice["voice_mode"],
            "lang": voice["voice_language"], "female": voice["voice_female"],
            "child": voice["voice_child"], "vibrato": voice["voice_vibrato"]}


def read_key_changes(raw, own=None):
    """The key changes of a web project, checked: ``[(bar, add-on scale, root)]``. The web
    app writes ``{"bar": 2.5, "scale": "CHORD_MINOR", "root": 9}`` (bar 1 = the start).
    ``own``: the ``[scale, root]`` of each one in Blender, taken where they are the same key."""
    out = []
    own = _list(own)
    for i, item in enumerate(_list(raw)[:KEY_CHANGES_MAX]):
        if not isinstance(item, dict):
            continue
        out.append((round(_clamp(_num(item.get("bar"), 1.0), 1.0, 999.0), 2),
                    *_own_key(own[i] if i < len(own) else None, item.get("scale"),
                              item.get("root"))))
    return out


def write_key_changes(changes):
    """``[(bar, add-on scale, root)]`` as the web app's ``keys`` list."""
    out = []
    for bar, scale, root in list(changes)[:KEY_CHANGES_MAX]:
        web_scale, web_root = web_key(scale, root)
        out.append({"bar": round(float(bar), 2), "scale": web_scale, "root": web_root})
    return out


REPEAT_BEATS = ("0.125", "0.25", "0.5", "1", "2")


def read_repeat(raw):
    """The web layer's "Ripeti nota" ({on, every, fade}) as the add-on's settings, or {}
    (off, the default in both)."""
    if not isinstance(raw, dict) or not raw.get("on"):
        return {}
    every = _num(raw.get("every"), 0.5)
    beats = min(REPEAT_BEATS, key=lambda b: abs(float(b) - every))
    return {"note_repeat": True, "note_repeat_beats": beats,
            "note_repeat_fade": _clamp(_num(raw.get("fade"), 0.0), 0.0, 1.0)}


def write_repeat(values):
    """The add-on's note_repeat* settings (a dict) as the web layer's "repeat", or None."""
    if not values or not values.get("note_repeat"):
        return None
    return {"on": True, "every": float(values.get("note_repeat_beats", "0.5")),
            "fade": round(_clamp(_num(values.get("note_repeat_fade"), 0.0), 0.0, 1.0), 3)}


def mods_to_settings(mods, low_note=48, octaves=3):
    """Layer settings (``use_array``, ``array_count``...) of a list of web modifiers.

    The add-on has one modifier of each kind, in a fixed order: the first of each
    kind in the list wins."""
    out = {}
    rows = max(octaves * 12, 1)
    for m in mods if isinstance(mods, list) else ():
        if not isinstance(m, dict):
            continue
        kind, on = m.get("type"), m.get("on", True) is not False
        if kind == "fade" and "use_fade" not in out:
            out.update(use_fade=on, fade_direction=_key(_FADE_DIRS, m.get("dir"), "IN"),
                       fade_scope=_key(_FADE_SCOPES, m.get("scope"), "STROKE"),
                       fade_length=_clamp(_num(m.get("len"), 0.5), 0.02, 1.0),
                       fade_minimum=_clamp(_num(m.get("min"), 0.05), 0.0, 1.0))
        elif kind == "array" and "use_array" not in out:
            out.update(use_array=on, array_count=int(_clamp(round(_num(m.get("count"), 4)), 1, 64)),
                       array_fill=bool(m.get("fill")),
                       array_beats=_clamp(_num(m.get("beats"), 1.0), -64.0, 64.0),
                       array_pitch=int(_clamp(round(_num(m.get("pitch"), 0)), -24, 24)),
                       array_unit=_key(_UNITS, m.get("unit"), "SCALE"),
                       array_decay=_clamp(_num(m.get("decay"), 0.0), 0.0, 0.95))
        elif kind == "mirror" and "use_mirror" not in out:
            p_at = m.get("pAt")
            center = 0.5 if p_at is None else _clamp((_num(p_at, 0) - low_note) / rows, 0, 1)
            out.update(use_mirror=on, mirror_time=m.get("time", True) is not False,
                       mirror_pitch=bool(m.get("pitch")), mirror_keep=m.get("keep", True) is not False,
                       mirror_time_center=_clamp(_num(m.get("tAt"), 0.5), 0.0, 1.0),
                       mirror_pitch_center=center)
        elif kind == "transpose" and "use_transpose" not in out:
            out.update(use_transpose=on,
                       transpose_steps=int(_clamp(round(_num(m.get("steps"), 2)), -36, 36)),
                       transpose_unit=_key(_UNITS, m.get("unit"), "SCALE"))
        elif kind == "jitter" and "use_noise" not in out:
            out.update(use_noise=on, noise_time=_clamp(_num(m.get("time"), 0.04), 0.0, 1.0),
                       noise_pitch=_clamp(_num(m.get("pitch"), 0.15), 0.0, 12.0),
                       noise_width=_clamp(_num(m.get("width"), 0.25), 0.0, 1.0),
                       noise_seed=int(_clamp(round(_num(m.get("seed"), 1)), 0, 9999)))
    return out


def settings_to_mods(values, low_note=48, octaves=3):
    """Web modifiers (in the add-on's order) of layer settings, the ones that are on
    and the ones that are off but changed from their defaults alike."""
    v = values
    get = v.get
    rows = max(octaves * 12, 1)
    unit = {"SCALE": "scale", "SEMITONES": "semi"}
    mods = []

    def add(kind, on, **fields):
        mods.append({"id": f"m{len(mods):x}gp2m", "type": kind, "on": bool(on), "open": False,
                     **fields})

    if get("use_array"):
        add("array", True, count=int(get("array_count", 4)), fill=bool(get("array_fill")),
            beats=round(float(get("array_beats", 1.0)), 4), pitch=int(get("array_pitch", 0)),
            unit=unit.get(get("array_unit"), "scale"), decay=round(float(get("array_decay", 0)), 3))
    if get("use_mirror"):
        add("mirror", True, time=bool(get("mirror_time", True)), pitch=bool(get("mirror_pitch")),
            keep=bool(get("mirror_keep", True)),
            tAt=round(float(get("mirror_time_center", 0.5)), 4),
            pAt=round(low_note + float(get("mirror_pitch_center", 0.5)) * rows, 3))
    if get("use_transpose"):
        add("transpose", True, steps=int(get("transpose_steps", 2)),
            unit=unit.get(get("transpose_unit"), "scale"))
    if get("use_fade"):
        add("fade", True, dir=str(get("fade_direction", "IN")).lower(),
            scope=str(get("fade_scope", "STROKE")).lower(),
            len=round(float(get("fade_length", 0.5)), 3), min=round(float(get("fade_minimum", 0.05)), 3))
    if get("use_noise"):
        add("jitter", True, time=round(float(get("noise_time", 0.04)), 3),
            pitch=round(float(get("noise_pitch", 0.15)), 3),
            width=round(float(get("noise_width", 0.25)), 3), seed=int(get("noise_seed", 1)))
    return mods


def _new_id(prefix, index):
    return f"{prefix}{index:x}gp2m"


def _web_points(stroke, board):
    spb = board.seconds_per_beat
    beats = np.asarray(stroke.x) / board.seconds_width / spb
    pitch = np.asarray(stroke.z) / board.row_height + board.low_note
    width = np.maximum(np.asarray(stroke.radius) * 2 / board.row_height, ADDON_MIN_ROW_WIDTH)
    if stroke.times is not None and len(stroke.times) == len(beats):
        ms = np.round((np.asarray(stroke.times) - stroke.times[0]) * 1000.0, 2)
    else:  # drawn at the tempo of the music, like the web app's examples
        ms = np.round(np.abs(beats - beats[0]) * spb * 1000.0)  # (no time of their own)
    ms = np.maximum.accumulate(ms)
    return [[round(float(b), 6), round(float(p), 6), round(float(w), 5),
             int(m) if m == int(m) else round(float(m), 2)]
            for b, p, w, m in zip(beats, pitch, width, ms)]


def _stroke_block(stroke):
    """What a stroke has only in Blender (see _stroke_from_web), {} for a plain one."""
    out = {}
    if stroke.material >= 0:
        out["m"] = stroke.material
    if stroke.opacities is not None:
        out["op"] = [round(float(v), 4) for v in stroke.opacities]
    if stroke.softness > 0.0:
        out["soft"] = round(float(stroke.softness), 4)
    return out


def _closed(stroke, mode):
    """A closed outline sounds back to its first point: written with that point again. Not
    when the rhythm is the hand's (the add-on does not close it there)."""
    timed = stroke.times is not None and len(stroke.times) > 1 \
        and stroke.times[-1] - stroke.times[0] > 1e-3
    if mode == "GESTURE" and timed or len(stroke.x) < 3:
        return stroke, 2

    def again(values):
        return None if values is None else np.append(values, values[0])
    times = None if stroke.times is None else np.append(stroke.times, stroke.times[-1])
    return replace(stroke, x=again(stroke.x), z=again(stroke.z), radius=again(stroke.radius),
                   times=times, opacities=again(stroke.opacities)), 1


def _blank_beat(on=False):
    return {"on": on, "steps": 16, "swing": 0, "volume": 0.8, "preset": "EMPTY", "ab": False,
            "edit": "A", "chain": ["A"] * 32,
            "tracks": {i: {"mute": False, "p": [0] * 32, "pB": [0] * 32} for i in WEB_DRUMS}}


def _web_stroke(stroke, layer, board, sound_ids, ident, layer_id):
    inst = sound_ids.get(stroke.instrument) or ADDON_TO_WEB.get(stroke.instrument, "EPIANO")
    brush = "fill" if stroke.filled else "air" if stroke.softness >= 0.5 else "smooth"
    own = {}
    if stroke.cyclic and not stroke.filled:
        stroke, own["cyc"] = _closed(stroke, layer.mode)
    own.update(_stroke_block(stroke))
    out = {"id": ident, "layer": layer_id, "inst": inst,
           "op": round(_clamp(stroke.opacity, 0.05, 1.0), 5), "brush": brush,
           "pts": _web_points(stroke, board)}
    if stroke.cell >= 0:
        own["cell"] = [stroke.cell, out["pts"][0][0]]
    if own:
        out["blender"] = own
    if stroke.free:
        out["free"] = True
    if stroke.exact:
        out["exact"] = True
    return out


def _silent(takes, layer, board, sound_ids, room):
    """Drawings that are not heard, for the ``blender`` block of a layer: ``[[number,
    [strokes]]]``, and how many did not fit in ``room`` points."""
    out, left = [], 0
    for number, strokes in takes:
        points = sum(len(st.x) for st in strokes)
        if points > room[0]:
            left += 1
            continue
        room[0] -= points
        out.append([number, [{k: v for k, v in
                              _web_stroke(st, layer, board, sound_ids, "", "").items()
                              if k not in ("id", "layer")} for st in strokes if len(st.x)]])
    return out, left


def dump(project, sounds_too=True):
    """A web project (.json text) from a :class:`Project`. ``sounds_too``: False leaves the
    recordings out (only their names stay)."""
    board = project.board
    bars = whole_bars(board.length, board.seconds_per_beat)
    layers, strokes, samples, sounds = [], [], [], {}
    sound_ids = {}
    for index, sound in enumerate(project.sounds):
        if sound.data is None or not len(sound.data):
            continue
        ident = sound.ident if sound.ident.startswith("SMP:") else _new_id("SMP:x", index)
        sound_ids[sound.ident] = ident
        samples.append({"id": ident, "name": sound.name, "root": int(_clamp(sound.root, 0, 127))})
        if sound.loop:
            samples[-1]["loop"] = [round(float(v), 6) for v in sound.loop]
        if not sounds_too:
            continue
        pcm = (np.clip(np.asarray(sound.data, dtype=np.float32), -1, 1) * 32767).astype("<i2")
        sounds[ident] = base64.b64encode(pcm.tobytes()).decode("ascii")
    stroke_index = 0
    room, project.left_out = [web_sections.SILENT_POINTS], 0
    for li, layer in enumerate(project.layers):
        lid = layer.ident or _new_id("l", li)
        entry = {"id": lid, "name": layer.name, "mode": layer.mode if layer.mode in WEB_MODES
                 else "QUANTIZED", "visible": layer.visible, "muted": layer.muted,
                 "volume": round(_clamp(layer.volume, 0, 1), 5),
                 "pan": round(_clamp(layer.pan, -1, 1), 5),
                 "reverb": round(_clamp(layer.reverb, 0, 1), 5)}
        block = _simple(layer.blender, BLENDER_LAYER_ONLY)
        if layer.materials:
            block["materials"] = [{**m, "inst": sound_ids.get(m["inst"], m["inst"])}
                                  for m in layer.materials]
        if isinstance(layer.clip, dict):
            block["clip"] = layer.clip
        if layer.instrument_reverb:
            block["instReverb"] = entry["reverb"]
        if project.sections is not None and layer.takes:
            drawn, rest, keys = web_sections.unroll(layer.takes, project.sections, board)
            layer = replace(layer, strokes=drawn)
            block["keys"] = keys
            saved, left = _silent([(i, [st for _n, st in part]) for i, part in rest], layer,
                                  board, sound_ids, room)
            places = {i: [n for n, _st in part] for i, part in rest}
            if saved:
                block["rest"] = [[i, places[i], strokes_] for i, strokes_ in saved]
            project.left_out += left
        elif layer.takes and (len(layer.takes) > 1 or abs(layer.takes[0][0]) > 1e-6):
            at, heard = heard_take(layer.takes)
            block["at"] = round(at, 7)
            saved, left = _silent([(round(t, 7), sts) for t, sts in layer.takes
                                   if sts is not heard], layer, board, sound_ids, room)
            if saved:
                block["drawings"] = saved
            project.left_out += left
        if block:
            entry["blender"] = block
        if layer.harmony in HARMONIES and layer.harmony != "OFF":
            entry["harmony"] = layer.harmony
        mods = settings_to_mods(layer.mods, board.low_note, board.octaves)
        if mods:
            entry["mods"] = mods
        if read_filter(layer.filter):
            entry["filter"] = read_filter(layer.filter)
        fx = write_fx(layer.fx or layer.mods)
        if fx:
            entry["fx"] = fx
        voice = write_voice(layer.voice or layer.mods)
        if voice:
            entry["voice"] = voice
        repeat = write_repeat(layer.repeat or layer.mods)
        if repeat:
            entry["repeat"] = repeat
        if layer.auto:
            entry["fxAuto"] = write_auto(entry, layer.auto)
        if isinstance(layer.plugs, dict):  # its Strumenti, so that an unplugged one stays off
            entry["levels"] = [dict(v) for v in layer.plugs.get("levels") or []]
            entry["off"] = list(layer.plugs.get("off") or [])
        web_inst = {i: sound_ids.get(i) or ADDON_TO_WEB.get(i, "EPIANO")
                    for i in dict.fromkeys(st.instrument for st in layer.strokes)}
        if any(abs(layer.gains.get(i, 1.0) - 1.0) > 1e-4 for i in web_inst):
            have = {v.get("inst") for v in entry.get("levels") or []}
            if not isinstance(layer.plugs, dict):
                entry["levels"] = [{"id": f"v{n:x}{lid}"[:39], "inst": inst} for n, inst
                                   in enumerate(dict.fromkeys(web_inst.values())) if inst not in have]
            vols = {inst: round(_clamp(layer.gains.get(i, 1.0), 0, LEVEL_MAX), 4)
                    for i, inst in web_inst.items()}
            for level in entry["levels"]:
                if vols.get(level.get("inst"), 1.0) != 1.0:
                    level["vol"] = vols[level["inst"]]
        layers.append(entry)
        for stroke in layer.strokes:
            if len(stroke.x) == 0:
                continue
            strokes.append(_web_stroke(stroke, layer, board, sound_ids,
                                       _new_id("s", stroke_index), lid))
            stroke_index += 1
    if not layers:
        layers.append({"id": "l0gp2m", "name": "Livello 1", "mode": "QUANTIZED",
                       "visible": True, "muted": False, "volume": 0.85, "pan": 0,
                       "reverb": 0.25})
    bpm = round(float(_clamp(board.bpm, 40, 220)), 3)
    scale, root = web_key(project.scale, project.root)
    state = {
        "name": project.name, "example": False, "bpm": int(bpm) if bpm == int(bpm) else bpm,
        "bars": bars, "low": int(board.low_note), "octaves": int(_clamp(board.octaves, 1, 8)),
        "scale": scale, "root": root,
        "grid": grid_beats(project.grid), "layers": layers, "active": layers[-1]["id"],
        "strokes": strokes, "beat": _blank_beat(), "samples": samples, "waves": [],
    }
    if project.blender_synths:
        state["synth"] = "blender"
    if project.sections is not None:
        state["sections"] = web_sections.web_block(project.sections, board.seconds_per_beat)
    if project.swing > 0.0:
        state["swing"] = round(_clamp(project.swing, 0.0, SWING_MAX), 5)
    if project.quantize < 1.0:
        state["quant"] = round(_clamp(project.quantize, 0.0, 1.0), 5)
    if project.ambience > 0.0:
        state["ambience"] = round(_clamp(project.ambience, 0.0, 1.0), 5)
    state["blender"] = {**_simple(project.blender, BLENDER_ONLY), "bpm": float(board.bpm),
                        "length": float(board.length),
                        "key": [project.scale, int(project.root) % 12]}
    if project.sections is not None:
        state["blender"]["sections"] = web_sections.blender_block(project.sections)
    if project.key_changes:
        state["blender"]["keys"] = [[k_scale, int(k_root) % 12] for _bar, k_scale, k_root
                                    in project.key_changes[:KEY_CHANGES_MAX]]
        state["keys"] = write_key_changes(project.key_changes)
        state["keysOn"] = bool(project.use_key_changes)
    if isinstance(project.desk, dict):
        state["desk"] = project.desk
    recordings, files = {}, {}
    for track in project.audio:
        state.setdefault("audio", []).append({
            "id": track.ident, "name": track.name, "muted": track.muted,
            "volume": round(_clamp(track.volume, 0.0, 1.5), 4),
            "pan": round(_clamp(track.pan, -1.0, 1.0), 4), "color": track.color or "teal",
            "clips": track.clips})
        if sounds_too and track.data is not None and len(track.data):
            recordings[track.ident] = [base64.b64encode(
                (np.clip(track.data[:, c], -1, 1) * 32767).astype("<i2").tobytes()).decode("ascii")
                for c in (0, 1)]
        if track.file:
            files[track.ident] = track.file
    if files:
        state["blender"]["files"] = files
    room = next((web for web, ident in ROOMS.items() if ident == project.room), "hall")
    if room != "hall":  # the web app leaves out its default room
        state["room"] = room
    return json.dumps({"app": APP_ID, "version": VERSION, "state": state, "sounds": sounds,
                       **({"audio": recordings} if recordings else {})},
                      ensure_ascii=False, separators=(",", ":"))
