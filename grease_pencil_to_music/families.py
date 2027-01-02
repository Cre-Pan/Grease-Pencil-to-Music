# SPDX-License-Identifier: GPL-3.0-or-later
"""The instruments in families, with their icons.

Every instrument of the add-on sits in exactly one family, and inside it in a group of
similar instruments (0.3.0): the menus draw each group under its own heading, with a line
between two groups ("Violino", "Viola", "Violoncello"... in the strings). Inside a group the
recorded ones come first, then the synthesized ones of the same kind, so "Flauto" and
"Flauto (synth)" are next to each other. Families are grouped in sections (melodic,
percussion, own sounds), one column each in the instrument menus.

Icons are ``icons/inst_<name>.png`` (drawn by tools/build_icons.py); ``icon_name`` gives
the one of an instrument (its family's).

Pure Python: no ``bpy`` import.
"""

from dataclasses import dataclass

from . import ambient, synth

R = synth.SAMPLED_PREFIX  # a recorded instrument: "S_" + the web app's id


def _rec(*ids):
    return tuple(R + i for i in ids)


@dataclass(frozen=True)
class Family:
    key: str
    title: str
    icon: str
    groups: tuple  # ((heading, add-on idents), ...): similar instruments together


MELODIC = (
    Family("KEYS", "Tastiere", "keys", (
        ("Pianoforti", _rec("PIANO", "GRAND", "SCARYPIANO")),
        ("Piani elettrici", _rec("RHODES") + ("EPIANO",)),
        ("Organi", _rec("PIPEORGAN", "ORGAN_FULL") + ("ORGAN",)),
        ("Clavicembalo", _rec("HARPSI")),
    )),
    Family("MALLETS", "Percussioni intonate", "mallets", (
        ("Legni", _rec("MARIMBA", "XYLO", "BALAFON") + ("MARIMBA",)),
        ("Metalli", _rec("VIBES", "GLOCK", "TUBULAR", "HANDCHIMES", "STEELDRUM",
                         "VIBES_BOW") + ("BELL",)),
        ("Vetro", _rec("GLASSES")),
        ("Lamelle", _rec("KALIMBA", "MBIRA")),
        ("Timpani", _rec("TIMPANI", "TIMPANI_ROLL")),
    )),
    Family("STRINGS", "Archi", "violin", (
        ("Orchestra d'archi", _rec("STRINGS", "STRINGS_TREM", "STRINGS_PIZZ") + ("STRINGS",)),
        ("Violino", _rec("VIOLINS", "VIOLIN", "VIOLIN_TREM", "VIOLIN_STAC", "VIOLIN_PIZZ")),
        ("Viola", _rec("VIOLA", "VIOLA_STAC", "VIOLA_PIZZ")),
        ("Violoncello", _rec("CELLO", "CELLO_SOLO", "CELLO_STAC", "CELLO_PIZZ")),
        ("Contrabbasso", _rec("CONTRABASS", "CONTRABASS_PIZZ")),
        ("Erhu", _rec("ERHU")),
    )),
    Family("PLUCKED", "Chitarre e corde pizzicate", "guitar", (
        ("Chitarre", _rec("GUITAR_AC", "GUITAR_EL", "GUITAR_JAZZ") + ("PLUCK",)),
        ("Banjo e dulcimer", _rec("BANJO", "DULCIMER")),
        ("Arpe", _rec("HARP", "FOLKHARP")),
        ("Cetre", _rec("DANTRANH", "DANTRANH_TREM")),
        ("Basso", _rec("EBASS", "JBASS") + ("BASS",)),
    )),
    Family("ROCK", "Rock", "guitar", (
        ("Chitarre", _rec("GUITAR_DIST", "GUITAR_POWER", "GUITAR_MUTE", "GUITAR_LEAD")),
        ("Basso", _rec("BASS_DIST")),
        ("Organo", _rec("ORGAN_ROCK")),
    )),
    Family("WOODWINDS", "Legni", "wind", (
        ("Flauti", _rec("FLUTE") + ("SINE",) + _rec("OCARINA") + ("TRIANGLE",)),
        ("Ance", _rec("CLARINET", "OBOE", "BASSOON")),
        ("Armonica", _rec("HARMONICA")),
    )),
    Family("BRASS", "Ottoni", "trumpet", (
        ("Sezione", _rec("BRASS_ENS") + ("BRASS",)),
        ("Tromba", _rec("TRUMPET", "TRUMPET_MUTE", "TRUMPET_STAC")),
        ("Corno", _rec("HORN", "HORN_MUTE")),
        ("Trombone e tuba", _rec("TROMBONE", "TROMBONE_STAC", "TUBA")),
        ("Sassofono", _rec("SAX", "SAX_SOP")),  # with the brass, as before
    )),
    Family("MEDIEVAL", "Medievali e antichi", "harp", (
        ("Corde", _rec("LYRE", "PSALTERY", "PSALTERY_BOW") + ("GHIRONDA",)),
        ("Flauti dolci", _rec("RECORDER_SOP", "RECORDER", "RECORDER_TEN", "RECORDER_BASS")),
        ("Ance e cornamuse", ("BOMBARDA", "CORNAMUSA")),
        ("Organo", _rec("RENORGAN")),
    )),
    Family("VOICES", "Voci e pad", "choir", (
        ("Voci", ("VOICE", "CHOIR")),
        ("Pad", ("PAD",)),
    )),
    Family("SYNTH", "Synth", "saw", (
        ("Synth", ("SAW", "SQUARE")),
        ("Solista e pizzicato", _rec("LEAD", "SYNPLUCK", "CRYSTAL")),
        ("Bassi", _rec("ABASS", "SUBBASS")),
    )),
    Family("CINEMA", "Cinema", "choir", (
        ("Tensione", _rec("BRAAM", "DRONE")),
        ("Atmosfere", _rec("CINEPAD", "ETHER")),
        ("Analogici", _rec("CSBRASS", "SOLINA")),
    )),
)

PERCUSSION = (
    Family("KIT", "Batteria acustica", "snare", (
        ("Cassa e rullante", _rec("AC_KICK", "AC_SNARE", "AC_RIM", "AC_STICK")),
        ("Hi-hat", _rec("AC_HAT", "AC_OHAT", "AC_PEDAL")),
        ("Tom", _rec("AC_TOM_HI", "AC_TOM_LO")),
        ("Piatti", _rec("AC_RIDE", "AC_BELL", "AC_CRASH")),
    )),
    Family("JAZZKIT", "Batteria jazz", "snare", (
        ("Cassa e rullante", _rec("JZ_KICK", "JZ_SNARE", "JZ_STICK")),
        ("Hi-hat", _rec("JZ_HAT", "JZ_OHAT", "JZ_PEDAL")),
        ("Tom", _rec("JZ_TOM_HI", "JZ_TOM_LO")),
        ("Piatti", _rec("JZ_RIDE", "JZ_BELL", "JZ_CRASH")),
    )),
    Family("BRUSHES", "Batteria jazz (spazzole)", "cymbal", (
        ("Rullante", _rec("BR_SNARE", "BR_STIR")),
        ("Hi-hat", _rec("BR_HAT", "BR_OHAT")),
        ("Ride e tom", _rec("BR_RIDE", "BR_TOM")),
    )),
    Family("ROCKKIT", "Batteria rock", "snare", (
        ("Cassa e rullante", _rec("RK_KICK", "RK_SNARE", "RK_RIM")),
        ("Hi-hat", _rec("RK_HAT", "RK_OHAT")),
        ("Tom", _rec("RK_TOM_HI", "RK_TOM_MID", "RK_TOM_LO")),
        ("Piatti", _rec("RK_RIDE", "RK_CRASH", "RK_CHINA")),
    )),
    Family("FUNKKIT", "Batteria funk", "snare", (
        ("Cassa e rullante", _rec("FK_KICK", "FK_SNARE", "FK_STICK")),
        ("Hi-hat", _rec("FK_HAT", "FK_OHAT")),
        ("Tom", _rec("FK_TOM_HI", "FK_TOM_LO")),
        ("Piatti", _rec("FK_RIDE", "FK_CRASH", "FK_BELL")),
    )),
    Family("LOFIKIT", "Batteria lo-fi", "snare", (
        ("Cassa e rullante", _rec("LF_KICK", "LF_SNARE", "LF_STICK")),
        ("Hi-hat", _rec("LF_HAT", "LF_OHAT")),
        ("Ride e tom", _rec("LF_RIDE", "LF_TOM")),
    )),
    Family("KIT808", "Batteria 808", "saw", (
        ("Cassa e rullante", _rec("E8_KICK", "E8_SNARE", "E8_RIM")),
        ("Battimani", _rec("E8_CLAP")),
        ("Hi-hat e piatti", _rec("E8_HAT", "E8_OHAT", "E8_CRASH")),
        ("Tom e altri", _rec("E8_TOM_HI", "E8_TOM_LO", "E8_BELL", "E8_SHAKER")),
    )),
    Family("KIT909", "Batteria 909", "saw", (
        ("Cassa e rullante", _rec("E9_KICK", "E9_SNARE", "E9_RIM")),
        ("Battimani", _rec("E9_CLAP")),
        ("Hi-hat e piatti", _rec("E9_HAT", "E9_OHAT", "E9_RIDE", "E9_CRASH")),
        ("Tom", _rec("E9_TOM_HI", "E9_TOM_LO")),
    )),
    Family("ELECTRO", "Batteria elettronica", "saw", (
        ("Cassa e rullante", ("KICK", "BOOM", "SNARE", "RIM")),
        ("Battimani", ("CLAP", "SNAP")),
        ("Hi-hat e piatti", ("HIHAT", "OPENHAT", "CRASH")),
        ("Tom e altri", ("TOM", "COWBELL", "DRUM")),
    )),
    Family("FILM", "Colpi da cinema", "found", (
        ("Tamburi", _rec("CN_KICK", "CN_TAIKO", "CN_TOMS", "CN_STICKS")),
        ("Accenti", _rec("CN_IMPACT", "CN_HIT", "CN_ACCENT", "CN_METAL", "CN_STING")),
        ("Bassi", _rec("CN_SUB", "CN_HEART", "CN_PULSE")),
        ("Passaggi", _rec("CN_WHOOSH", "CN_REVERSE", "CN_SWELL")),
        ("Fruscii", _rec("CN_RUSTLE", "CN_SWISH")),
        ("Dettagli", _rec("CN_TICK", "CN_GLITCH")),
    )),
    Family("DRUMS", "Tamburi", "snare", (
        ("Orchestra", _rec("GRANCASSA", "SNARE_ORCH")),
        ("A mano", _rec("BONGO", "CONGA", "TUMBA", "DARBUKA", "CAJON")),
        ("Antichi e grandi", _rec("FRAME", "ROPESNARE", "TAIKO")),
    )),
    Family("CYMBALS", "Piatti e metalli", "cymbal", (
        ("Piatti e gong", _rec("SUSCYMB", "CLASH", "FINGERCYMB", "GONG")),
        ("Campanelli", _rec("TRIANGLE", "AGOGO", "COWBELL_AC", "NEPAL", "SLEIGH", "BELLTREE",
                            "MARKTREE")),
        ("Metalli", _rec("BRAKE", "FLEXATONE")),
        ("Strisciati", _rec("BOW", "GONGSCRAPE")),
    )),
    Family("SHAKERS", "Legni, fruscii e sfregamenti", "found", (
        ("Legni", _rec("CLAVES", "TEMPLE", "WOODBLOCK", "LOGDRUM", "SLAPSTICK")),
        ("Mani", _rec("CLAPS")),
        ("Da scuotere", _rec("MARACAS", "CABASA", "TAMB", "TAMBROLL", "VIBRASLAP")
         + ("SHAKER",)),
        ("Da raschiare", _rec("GUIRO", "RATCHET", "RUB", "OCEAN")),
    )),
    Family("FOUND", "Strumenti concreti", "found", (
        ("Concreti", _rec("ANVIL", "METAL", "SPOONS", "CHAIN", "BRICK", "BUBBLES", "GLASS")),
    )),
)

AMBIENT = (
    Family("AMBIENT", "Ambienti", "ambient", (("Ambienti", ambient.IDENTS),)),
)

OWN = (
    Family("OWN", "Suoni tuoi", "", (("Suoni tuoi", ("SAMPLE", "LIBRARY")),)),
)

SECTIONS = (
    ("Melodici", MELODIC),
    ("Percussioni", PERCUSSION),
    ("Ambienti", AMBIENT),
    ("Suoni tuoi", OWN),
)

ALL = MELODIC + PERCUSSION + AMBIENT + OWN

# In the column of a section a line comes before these families: keys and tuned
# percussion | strings and plucked | winds | medieval | voices and synths; the drum kits |
# the other percussions.
LINE_BEFORE = {"STRINGS", "WOODWINDS", "MEDIEVAL", "VOICES", "FILM", "DRUMS"}

# The window of the percussions (the rhythm board's lanes, its "Aggiungi strumento"): every
# family that is struck, the tuned ones included, side by side.
MALLETS = next(f for f in MELODIC if f.key == "MALLETS")
_KITS = next(i for i, f in enumerate(PERCUSSION) if f.key == "DRUMS")
RHYTHM = PERCUSSION[:_KITS] + (MALLETS,) + PERCUSSION[_KITS:]


def rhythm_idents():
    """Every instrument a lane of the rhythm board can play, family by family."""
    return [(family, idents(family)) for family in RHYTHM]

# Blender's own icons for the instruments that are not an instrument.
BUILTIN_ICONS = {"SAMPLE": "FILE_SOUND", "LIBRARY": "ASSET_MANAGER"}


def _available(ident):
    if ident.startswith(R) and synth.is_sampled(ident):
        return True  # a recording that is bundled
    return not ident.startswith(R) and ident in synth.INSTRUMENT_BY_ID


def groups(family):
    """``[(heading, idents)]`` of a family: the groups that have an instrument."""
    out = []
    for heading, members in family.groups:
        present = tuple(i for i in members if _available(i))
        if present:
            out.append((heading, present))
    return out


def idents(family):
    """Add-on idents of a family, group by group."""
    return tuple(i for _heading, members in groups(family) for i in members)


def family_of(ident):
    for family in ALL:
        if ident in idents(family):
            return family
    return None


def icon_name(ident):
    """Name of the add-on icon of an instrument: its category's ('' for Blender's own
    icons). The instruments themselves have no icon of their own."""
    if ident in BUILTIN_ICONS:
        return ""
    family = family_of(ident)
    return family.icon if family is not None else ""


def icon_names():
    """Every instrument icon name used (one PNG each)."""
    names = {f.icon for f in ALL if f.icon}
    return tuple(sorted(names))
