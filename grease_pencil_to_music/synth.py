# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthesized instruments, rendered with NumPy.

Every instrument receives a :class:`interpret.Voice` (pitch, volume, vibrato,
brightness and pan curves) and returns a stereo float32 buffer.

Pure Python + NumPy: no ``bpy`` import.
"""

from dataclasses import dataclass

import numpy as np

from . import ambient, music, web_instruments
from .interpret import CONTROL_RATE, NOISE_BAND


@dataclass(frozen=True)
class Instrument:
    ident: str
    label: str
    description: str
    color: tuple  # RGBA used for the Grease Pencil material
    gm_program: int  # General MIDI program (0-based); -1 = drum channel
    release: float  # seconds of fade after the stroke ends
    gain: float
    percussive: bool = False  # one hit with its own decay, whatever the stroke length
    length: float = 0.0  # seconds of a percussive hit
    drum_note: int = 0  # General MIDI drum note; 0 = the row pitch


INSTRUMENTS = (
    Instrument("SINE", "Flauto (synth)", "Sinusoide morbida con un filo di armoniche",
               (0.45, 0.78, 1.0, 1.0), 73, 0.06, 0.55),
    Instrument("TRIANGLE", "Ocarina (synth)", "Onda triangolare, dolce e rotonda",
               (0.35, 1.0, 0.8, 1.0), 79, 0.06, 0.55),
    Instrument("SQUARE", "8-bit", "Onda quadra da console anni '80",
               (0.4, 1.0, 0.3, 1.0), 80, 0.03, 0.22),
    Instrument("SAW", "Synth", "Dente di sega brillante",
               (1.0, 0.55, 0.15, 1.0), 81, 0.08, 0.3),
    Instrument("STRINGS", "Archi (synth)", "Tre seghe leggermente stonate, attacco lento e vibrato",
               (1.0, 0.3, 0.4, 1.0), 48, 0.2, 0.32),
    Instrument("PLUCK", "Chitarra", "Corda pizzicata (Karplus-Strong)",
               (1.0, 0.85, 0.25, 1.0), 24, 0.25, 0.8),
    Instrument("BELL", "Campana", "Sintesi FM inarmonica",
               (0.72, 0.5, 1.0, 1.0), 14, 1.2, 0.45),
    Instrument("EPIANO", "Piano elettrico", "Piano elettrico (FM): attacco morbido, coda "
               "che si spegne piano", (0.3, 0.55, 1.0, 1.0), 4, 0.35, 0.75),
    Instrument("MARIMBA", "Marimba (synth)", "Barre di legno percosse, suono caldo e breve",
               (1.0, 0.62, 0.2, 1.0), 12, 0.25, 0.8),
    Instrument("PAD", "Pad", "Tappeto morbido: tre seghe stonate, filtrate, attacco lento",
               (0.42, 0.4, 0.95, 1.0), 89, 1.0, 0.3),
    Instrument("BASS", "Basso", "Basso synth rotondo e un po' saturato",
               (0.64, 0.5, 0.36, 1.0), 38, 0.1, 0.6),
    Instrument("DRUM", "Percussioni", "Rumore filtrato: grave = cassa, acuto = charleston",
               (0.85, 0.85, 0.85, 1.0), -1, 0.0, 0.7, True, 0.5),
    Instrument("KICK", "Cassa", "Cassa: colpo grave con discesa di altezza",
               (0.62, 0.38, 0.32, 1.0), -1, 0.0, 0.9, True, 0.5, 36),
    Instrument("SNARE", "Rullante", "Rullante: corpo + cordiera di rumore",
               (0.95, 0.93, 0.78, 1.0), -1, 0.0, 0.6, True, 0.35, 38),
    Instrument("HIHAT", "Charleston", "Charleston chiuso: rumore acuto e corto",
               (0.92, 0.86, 0.5, 1.0), -1, 0.0, 0.35, True, 0.15, 42),
    Instrument("OPENHAT", "Charleston aperto", "Charleston aperto: rumore acuto che "
               "suona più a lungo", (0.6, 0.85, 0.95, 1.0), -1, 0.0, 0.3, True, 0.45, 46),
    Instrument("CRASH", "Piatto", "Piatto crash: rumore brillante che si spegne lentamente",
               (1.0, 0.96, 0.45, 1.0), -1, 0.0, 0.3, True, 1.6, 49),
    Instrument("CLAP", "Battimani", "Battimani: tre schiocchi ravvicinati",
               (1.0, 0.6, 0.75, 1.0), -1, 0.0, 0.55, True, 0.35, 39),
    Instrument("TOM", "Tom", "Tom intonato sulla riga (più in alto = più acuto)",
               (0.78, 0.52, 0.35, 1.0), -1, 0.0, 0.8, True, 0.6, -1),
    Instrument("COWBELL", "Campanaccio", "Campanaccio metallico",
               (0.86, 0.7, 0.22, 1.0), -1, 0.0, 0.35, True, 0.4, 56),
    Instrument("RIM", "Rimshot", "Colpo secco sul bordo del rullante",
               (0.4, 0.75, 0.75, 1.0), -1, 0.0, 0.45, True, 0.12, 37),
    Instrument("SHAKER", "Shaker", "Shaker: fruscio corto con un piccolo attacco",
               (0.45, 0.8, 0.45, 1.0), -1, 0.0, 0.3, True, 0.14, 70),
    Instrument("SAMPLE", "Campione", "Un suono di Blender (importato o del Sequencer), "
               "intonato sulle righe", (0.55, 0.9, 0.95, 1.0), 0, 0.08, 0.8),
    Instrument("LIBRARY", "Libreria", "Strumento campionato da un SoundFont (.sf2) o .sfz: "
               "pianoforti, archi, chitarre…", (0.95, 0.75, 0.55, 1.0), 0, 0.15, 0.9),
    # The web app's other synths (0.0.11).
    Instrument("ORGAN", "Organo", "Organo elettrico: armoniche sinusoidali, un click sul tasto "
               "e un lento effetto rotary", (1.0, 0.18, 0.33, 1.0), 16, 0.08, 0.6),
    Instrument("CHOIR", "Coro", "Voci: seghe stonate attraverso le formanti di una \"a\" aperta",
               (0.0, 0.78, 0.7, 1.0), 52, 0.5, 0.75),
    Instrument("BRASS", "Ottoni", "Sezione di ottoni: il filtro si apre col fiato e la nota "
               "scivola dentro", (0.49, 0.71, 0.11, 1.0), 61, 0.18, 0.75),
)

# The web app's recorded instruments (VS Chamber Orchestra CE and Versilian Community Sample
# Library, CC0): identifier "S_<web id>". Their sounds are in the add-on (sounds/samples) and
# are read the first time they play (SAMPLE_LOADER, set by samples.py).
SAMPLED_PREFIX = "S_"
SAMPLED_GAIN = 1.6  # the recordings are quieter than the synths (RMS 0.16)
SAMPLED_DRUM_GAIN = 1.0


@dataclass(frozen=True)
class Recording:
    web_id: str
    zones: tuple  # MIDI notes recorded; (0,) = one hit
    sustained: bool  # loops its middle when the note outlasts the recording
    hold: bool  # a hit (scrape, roll) that lasts as long as the line
    kind: str  # the web app's synth kind (piano, pluck, …)
    repeat: bool = False  # plucked again on every eighth note while the line lasts


# Where the recordings come from (the description of the instrument); the rest are from
# VS Chamber Orchestra CE and the Versilian Community Sample Library.
SOURCES = {"AC_": "Big Rusty Drums, Karoryfer", "BR_": "Big Rusty Drums, Karoryfer",
           "GUITAR_AC": "Shinyguitar, Karoryfer", "GUITAR_EL": "Shinyguitar, Karoryfer",
           "GUITAR_JAZZ": "Emilyguitar, Karoryfer", "LYRE": "Cithara Barbarica",
           "BANJO": "ganjo, itsclipping",
           # January 2027 (tools/build_kits.py)
           "JZ_": "Virtuosity Drums", "RK_": "Swirly Drums, Karoryfer",
           "FK_": "Gogodze Phu Vol II, Karoryfer", "LF_": "batterie Karoryfer",
           "E8_": "sintesi", "E9_": "sintesi", "CN_": "registrazioni e sintesi",
           "RHODES": "jRhodes3c, Jeff Learman, CC BY 4.0",
           **dict.fromkeys(("BRAAM", "CINEPAD", "DRONE", "CSBRASS", "SOLINA", "ABASS", "SUBBASS",
                            "CRYSTAL", "SYNPLUCK", "LEAD", "ETHER"), "sintesi"),
           **dict.fromkeys(("STEELDRUM", "EBASS", "JBASS", "ERHU", "CELLO_SOLO", "SAX_SOP",
                            "ORGAN_FULL", "SCARYPIANO", "GLASSES", "VIBES_BOW", "TIMPANI_ROLL",
                            "GUITAR_DIST", "GUITAR_MUTE", "GUITAR_POWER", "GUITAR_LEAD",
                            "BASS_DIST", "ORGAN_ROCK"), "librerie libere, CC0")}


def _source(web_id):
    for key, source in SOURCES.items():
        if web_id == key or (key.endswith("_") and web_id.startswith(key)):
            return source
    return "VSCO 2 CE / VCSL, CC0"


RECORDINGS = {}


def _recorded_instruments():
    out = []
    for row in web_instruments.INSTRUMENTS:
        if not row["zones"]:
            continue
        ident = SAMPLED_PREFIX + row["id"]
        hit = bool(row["drum"])
        RECORDINGS[ident] = Recording(row["id"], tuple(row["zones"]), row["sus"], row["hold"],
                                      row["kind"], bool(row.get("rep")))
        what = "colpo registrato" if hit else "strumento registrato"
        out.append(Instrument(
            ident, row["name"], f"{row['name']}: {what} ({_source(row['id'])})",
            tuple(row["color"]), -1 if hit else int(row["gm"]),
            0.0 if hit else float(row["rel"]), SAMPLED_DRUM_GAIN if hit else SAMPLED_GAIN,
            hit, float(row["length"]) if hit else 0.0, int(row["drum"]) if hit else 0))
    return tuple(out)


SAMPLED_INSTRUMENTS = _recorded_instruments()

# Ambienti (0.0.53): generated textures (ambient.py). They come after the recorded
# instruments but have numbers of their own (ENUM_NUMBERS), so recordings added later
# do not move them in saved files.
AMBIENT_INSTRUMENTS = tuple(
    Instrument(ident, label, description, color, program, 0.35, 0.7)
    for ident, label, description, color, program in ambient.AMBIENTS)
AMBIENT_ENUM_BASE = 1000

# The Voce (0.0.54): sung by Chimera, a physically modelled voice (voice.py): the text of
# the layer, one syllable per note. Without the engine (and in the live preview) the choir
# sings. A number of its own too.
VOICE_INSTRUMENTS = (
    Instrument("VOICE", "Voce", "Voce umana a modello fisico (Chimera): canta o dice il testo "
               "del livello, una sillaba per nota", (0.98, 0.45, 0.62, 1.0), 53, 0.3, 1.1),
)
VOICE_ENUM_BASE = 2000

# Synths of 0.3.0: medieval winds and strings, two more electronic drums.
LATER_SYNTHS = (
    Instrument("GHIRONDA", "Ghironda (synth)", "Ghironda: corda strofinata da una ruota, "
               "con i bordoni all'ottava e alla quinta sotto", (0.62, 0.42, 0.22, 1.0), 110,
               0.2, 0.45),
    Instrument("CORNAMUSA", "Cornamusa (synth)", "Cornamusa: canna nasale e bordone continuo",
               (0.5, 0.6, 0.3, 1.0), 109, 0.08, 0.4),
    Instrument("BOMBARDA", "Bombarda (synth)", "Bombarda (ciaramella): ancia doppia, "
               "forte e ronzante", (0.75, 0.45, 0.2, 1.0), 111, 0.08, 0.4),
    Instrument("BOOM", "Cassa 808", "Cassa lunga e profonda da drum machine",
               (0.5, 0.25, 0.35, 1.0), -1, 0.0, 0.95, True, 1.4, 35),
    Instrument("SNAP", "Schiocco di dita", "Schiocco di dita, secco e brillante",
               (0.95, 0.8, 0.6, 1.0), -1, 0.0, 0.5, True, 0.18, 39),
)

INSTRUMENTS = (INSTRUMENTS + SAMPLED_INSTRUMENTS + AMBIENT_INSTRUMENTS + VOICE_INSTRUMENTS
               + LATER_SYNTHS)
# The acoustic drum kit (0.0.58, Big Rusty Drums): recordings with numbers of their own
# too, so the instruments listed after them keep theirs.
KIT_PREFIXES = (SAMPLED_PREFIX + "AC_", SAMPLED_PREFIX + "BR_")
KIT_ENUM_BASE = 3000


def is_drum_kit(ident):
    return ident.startswith(KIT_PREFIXES)


# The instruments added from 0.3.0 on have numbers of their own too, in the order they were
# added: append new ones at the end, never in the middle, and never remove one.
LATER_ENUM_BASE = 4000
LATER = (
    # 0.3.0
    "S_VIOLINS", "S_VIOLIN_TREM", "S_VIOLA", "S_VIOLA_STAC", "S_VIOLA_PIZZ",
    "S_CONTRABASS", "S_CONTRABASS_PIZZ", "S_TRUMPET_MUTE", "S_TRUMPET_STAC",
    "S_HORN_MUTE", "S_TROMBONE_STAC", "S_BRASS_ENS", "S_PSALTERY", "S_PSALTERY_BOW",
    "S_RENORGAN", "S_RECORDER_SOP", "S_RECORDER_TEN", "S_RECORDER_BASS", "S_FOLKHARP",
    "S_DULCIMER", "S_DANTRANH", "S_DANTRANH_TREM", "S_GUITAR_AC", "S_GUITAR_EL",
    "S_GUITAR_JAZZ", "S_LYRE", "S_BANJO", "S_HANDCHIMES", "S_BALAFON", "S_MBIRA",
    "S_TIMPANI", "S_CLAPS", "S_WOODBLOCK", "S_SLAPSTICK", "S_VIBRASLAP",
    "S_FLEXATONE", "S_FINGERCYMB", "S_MARKTREE", "S_COWBELL_AC", "S_ROPESNARE",
    "S_OCEAN", "GHIRONDA", "CORNAMUSA", "BOMBARDA", "BOOM", "SNAP",
    # January 2027: drum kits, film hits, rock, electronic
    "S_JZ_KICK", "S_JZ_SNARE", "S_JZ_STICK", "S_JZ_HAT", "S_JZ_OHAT", "S_JZ_PEDAL",
    "S_JZ_RIDE", "S_JZ_BELL", "S_JZ_CRASH", "S_JZ_TOM_HI", "S_JZ_TOM_LO", "S_RK_KICK",
    "S_RK_SNARE", "S_RK_RIM", "S_RK_HAT", "S_RK_OHAT", "S_RK_RIDE", "S_RK_CRASH",
    "S_RK_CHINA", "S_RK_TOM_HI", "S_RK_TOM_MID", "S_RK_TOM_LO", "S_FK_KICK", "S_FK_SNARE",
    "S_FK_STICK", "S_FK_HAT", "S_FK_OHAT", "S_FK_RIDE", "S_FK_CRASH", "S_FK_TOM_HI",
    "S_FK_TOM_LO", "S_FK_BELL", "S_LF_KICK", "S_LF_SNARE", "S_LF_STICK", "S_LF_HAT",
    "S_LF_OHAT", "S_LF_RIDE", "S_LF_TOM", "S_E8_KICK", "S_E8_SNARE", "S_E8_CLAP", "S_E8_HAT",
    "S_E8_OHAT", "S_E8_CRASH", "S_E8_BELL", "S_E8_TOM_HI", "S_E8_TOM_LO", "S_E8_RIM",
    "S_E8_SHAKER", "S_E9_KICK", "S_E9_SNARE", "S_E9_CLAP", "S_E9_RIM", "S_E9_TOM_HI",
    "S_E9_TOM_LO", "S_E9_HAT", "S_E9_OHAT", "S_E9_RIDE", "S_E9_CRASH", "S_CN_TAIKO",
    "S_CN_KICK", "S_CN_TOMS", "S_CN_STICKS", "S_CN_METAL", "S_CN_IMPACT", "S_CN_HIT",
    "S_CN_SUB", "S_CN_WHOOSH", "S_CN_REVERSE", "S_CN_SWELL", "S_CN_HEART", "S_CN_TICK",
    "S_CN_PULSE", "S_CN_RUSTLE", "S_CN_SWISH", "S_CN_ACCENT", "S_CN_STING", "S_CN_GLITCH",
    "S_RHODES", "S_STEELDRUM", "S_EBASS", "S_JBASS", "S_ERHU", "S_CELLO_SOLO", "S_SAX_SOP",
    "S_ORGAN_FULL", "S_SCARYPIANO", "S_GLASSES", "S_VIBES_BOW", "S_TIMPANI_ROLL",
    "S_GUITAR_DIST", "S_GUITAR_MUTE", "S_GUITAR_POWER", "S_GUITAR_LEAD", "S_BASS_DIST",
    "S_ORGAN_ROCK", "S_BRAAM", "S_CINEPAD", "S_DRONE", "S_CSBRASS", "S_SOLINA", "S_ABASS",
    "S_SUBBASS", "S_CRYSTAL", "S_SYNPLUCK", "S_LEAD", "S_ETHER",
)


def _numbered_in_order(inst):
    return not is_drum_kit(inst.ident) and inst.ident not in LATER


# Number of each instrument in Blender's enum (the one saved in .blend files).
ENUM_NUMBERS = {inst.ident: index for index, inst in
                enumerate(i for i in INSTRUMENTS if _numbered_in_order(i))}
ENUM_NUMBERS.update({inst.ident: KIT_ENUM_BASE + index for index, inst in
                     enumerate(i for i in INSTRUMENTS if is_drum_kit(i.ident))})
ENUM_NUMBERS.update({inst.ident: AMBIENT_ENUM_BASE + index
                     for index, inst in enumerate(AMBIENT_INSTRUMENTS)})
ENUM_NUMBERS.update({inst.ident: VOICE_ENUM_BASE + index
                     for index, inst in enumerate(VOICE_INSTRUMENTS)})
ENUM_NUMBERS.update({ident: LATER_ENUM_BASE + index for index, ident in enumerate(LATER)})
INSTRUMENT_BY_ID = {inst.ident: inst for inst in INSTRUMENTS}
SYNTH_INSTRUMENTS = tuple(i for i in INSTRUMENTS if not i.ident.startswith(SAMPLED_PREFIX)
                          and i.ident not in ("SAMPLE", "LIBRARY")
                          and i.ident not in ambient.IDENTS)


def is_sampled(ident):
    return ident in RECORDINGS
DEFAULT_INSTRUMENT = "SINE"
NOISE_INSTRUMENT = Instrument(NOISE_BAND, "Banda di rumore", "Cluster di rumore",
                              (0.8, 0.8, 0.8, 1.0), -1, 0.06, 0.5)
TOM_NOTES = (41, 43, 45, 47, 48, 50)


SAMPLE_PREFIX = "SAMPLE:"
LIBRARY_PREFIX = "LIBRARY:"
SAMPLES = {}  # key -> list of Zone


@dataclass
class Zone:
    """One sample of a (multi)sampled instrument."""

    data: np.ndarray  # mono float32
    rate: float
    root: float  # MIDI pitch at which the sample plays unchanged
    lo: int = 0  # key range
    hi: int = 127
    loop: bool = False
    loop_start: int = 0  # samples, inside data
    loop_end: int = 0
    gain: float = 1.0
    offset: int = 0  # where the sound starts (MP3 decoders add a little silence)
    source: object = None  # () -> (data, rate, offset): the recording, read when first played
    rise: int = -1  # samples from ``offset`` to half the loudness of the attack (-1: not yet)


def zone_ready(zone):
    """The zone with its audio: a recorded note is decoded the first time it plays, so an
    instrument costs only the notes that are drawn (time and memory)."""
    if zone.source is not None:
        # A note that cannot be read raises: the voice is skipped and counted as an
        # error, so the silent result is not cached and the note is read again at the
        # next render (a file locked for a moment does not stay silent for the session).
        zone.data, zone.rate, zone.offset = zone.source()
        zone.loop_end = len(zone.data)
        zone.source = None
    return zone


def onset(data, rate):
    """Where the sound starts in ``data`` (samples): MP3 decoders and many recordings
    have a little silence before it."""
    peak = float(np.max(np.abs(data))) if len(data) else 0.0
    if peak <= 0:
        return 0
    first = int(np.argmax(np.abs(data) > peak * 0.02))
    return max(0, first - int(0.004 * rate))


RISE_WINDOW = 0.005  # seconds of the loudness (RMS) envelope used to measure an attack
RISE_SPAN = 1.5  # seconds after the onset where the attack is looked for


def attack_rise(data, rate, start=0):
    """Samples from ``start`` until the sound is half as loud as its loudest moment
    (within :data:`RISE_SPAN`): when we hear the note begin. A bowed or blown note
    takes 0.1-0.2 s to get there, a struck one a few milliseconds."""
    part = np.asarray(data[start:start + int(RISE_SPAN * rate)], dtype=np.float64)
    if len(part) < 2:
        return 0
    window = max(1, int(RISE_WINDOW * rate))
    env = np.sqrt(np.convolve(part * part, np.ones(window) / window, mode="same"))
    peak = float(env.max())
    if peak <= 0:
        return 0
    return int(np.argmax(env >= 0.5 * peak))


def zone_rise(zone):
    """:func:`attack_rise` of a zone (measured once)."""
    if zone.rise < 0:
        zone.rise = attack_rise(zone.data, zone.rate, zone.offset) if len(zone.data) else 0
    return zone.rise


def register_sample(key, data, rate, root, loop):
    """A single sound over the whole keyboard (the "Campione" instrument)."""
    data = np.asarray(data, dtype=np.float32)
    SAMPLES[key] = [Zone(data, float(rate), float(root), 0, 127, bool(loop), 0, len(data),
                         offset=onset(data, rate))]


def register_zones(key, zones):
    """A multisampled instrument (the "Libreria" instrument: SF2 / SFZ)."""
    SAMPLES[key] = list(zones)


SAMPLE_LOADER = None  # ident -> list of Zone, for the recorded instruments (samples.py)


def recorded_zones(ident):
    """Zones of a recorded instrument, read the first time they are asked for."""
    zones = SAMPLES.get(ident)
    if zones is None and SAMPLE_LOADER is not None and ident in RECORDINGS:
        # A missing file raises (see zone_ready): nothing is kept, it is tried again.
        zones = list(SAMPLE_LOADER(ident) or [])
        if zones:
            SAMPLES[ident] = zones
    return zones or []


def pick_zone(zones, pitch):
    inside = [z for z in zones if z.lo <= pitch <= z.hi]
    pool = inside or zones
    return min(pool, key=lambda z: abs(z.root - pitch))


SOFT_INK = 0.6  # a stroke lighter than this plays the soft recording


def pick_hit(zones, start, brightness=1.0):
    """Which recording of a percussion plays (``hitZone`` of the web app): one, two takes, or
    two strong and two soft ones. The take follows the place in the song (the Thue-Morse
    sequence on the sixteenths of a second): it changes from hit to hit, and a loop always
    sounds the same, here and in the app."""
    take = bin(int(max(float(start), 0.0) * 16 + 0.25)).count("1") % 2
    if len(zones) >= 4:
        return zones[take + (2 if brightness < SOFT_INK else 0)]
    return zones[take] if len(zones) >= 2 else zones[0]


def get_instrument(ident):
    if ident == NOISE_BAND:
        return NOISE_INSTRUMENT
    if ident.startswith(SAMPLE_PREFIX):
        return INSTRUMENT_BY_ID["SAMPLE"]
    if ident.startswith(LIBRARY_PREFIX):
        return INSTRUMENT_BY_ID["LIBRARY"]
    return INSTRUMENT_BY_ID.get(ident, INSTRUMENT_BY_ID[DEFAULT_INSTRUMENT])


def midi_drum_note(ident, pitch):
    """General MIDI note for a percussion hit (row pitch for generic drums)."""
    inst = get_instrument(ident)
    if inst.drum_note > 0:
        return inst.drum_note
    if inst.drum_note < 0:  # toms: low rows = floor tom, high rows = high tom
        return TOM_NOTES[int(min(max((pitch - 36) // 8, 0), len(TOM_NOTES) - 1))]
    return int(pitch)


# --- Building blocks ---------------------------------------------------------

def _rng(voice):
    seed = int(abs(voice.start) * 1000.0) * 131 + int(abs(float(voice.pitch[0])) * 97)
    return np.random.default_rng(seed)


def _lowpass(signal, sample_rate, cutoff):
    """Gentle (4th order magnitude) lowpass in the frequency domain."""
    if cutoff >= sample_rate / 2:
        return signal
    n = len(signal)
    size = music.fast_length(n)  # padded with silence: a fast FFT length
    spectrum = np.fft.rfft(signal, size)
    freqs = np.fft.rfftfreq(size, 1.0 / sample_rate)
    spectrum *= 1.0 / (1.0 + (freqs / max(cutoff, 1.0)) ** 4)
    return np.fft.irfft(spectrum, n=size)[:n]


def _poly_blep(t, dt):
    """Band-limited step correction for naive sawtooth/square waves."""
    out = np.zeros_like(t)
    low = t < dt
    x = t[low] / dt[low]
    out[low] = x + x - x * x - 1.0
    high = t > 1.0 - dt
    x = (t[high] - 1.0) / dt[high]
    out[high] = x * x + x + x + 1.0
    return out


def _saw(phase, freq, sample_rate):
    t = (phase / (2 * np.pi)) % 1.0
    dt = np.clip(freq / sample_rate, 1e-6, 0.5)
    return 2.0 * t - 1.0 - _poly_blep(t, dt)


def _karplus_strong(n, sample_rate, freq, brightness, rng):
    period = max(2, int(round(sample_rate / max(freq, 20.0))))
    noise = rng.uniform(-1.0, 1.0, period)
    soft = np.convolve(noise, np.ones(4) / 4, mode="same")
    noise = brightness * noise + (1.0 - brightness) * soft
    # A triangular "pluck" shape keeps the fundamental strong; noise adds the attack.
    shape = 1.0 - 2.0 * np.abs(2.0 * np.arange(period) / period - 1.0)
    excitation = 0.8 * shape + 0.5 * noise
    out = np.zeros(n)
    out[:min(period, n)] = excitation[:min(period, n)]
    decay = 0.996
    # y[i] = decay * (y[i-P] + y[i-P-1]) / 2, computed one period at a time:
    # every sample of a block only depends on samples of earlier blocks.
    for k in range(period, n, period):
        m = min(period, n - k)
        a = out[k - period:k - period + m]
        start_b = k - period - 1
        if start_b < 0:
            b = np.concatenate(([0.0], out[0:m - 1]))
        else:
            b = out[start_b:start_b + m]
        out[k:k + m] = decay * 0.5 * (a + b)
    return out


def _drum(n, sample_rate, pitch, rng):
    t = np.arange(n) / sample_rate
    center = float(music.midi_to_freq(pitch)) * 2.0
    noise = rng.uniform(-1.0, 1.0, n)
    size = music.fast_length(n)
    spectrum = np.fft.rfft(noise, size)
    freqs = np.maximum(np.fft.rfftfreq(size, 1.0 / sample_rate), 1.0)
    spectrum *= np.exp(-(np.log2(freqs / center) ** 2) / 2.0)
    shaped = np.fft.irfft(spectrum, n=size)[:n]
    shaped /= max(np.max(np.abs(shaped)), 1e-9)
    tau = 0.04 + 0.16 * np.clip((84 - pitch) / 48.0, 0.0, 1.0)
    body = shaped * np.exp(-t / tau)
    # Low notes get a pitched "kick" thump.
    kick_weight = float(np.clip((60 - pitch) / 24.0, 0.0, 1.0))
    if kick_weight > 0:
        f0 = float(music.midi_to_freq(pitch))
        kick_freq = f0 * (1.0 + 2.0 * np.exp(-t / 0.03))
        kick = np.sin(2 * np.pi * np.cumsum(kick_freq) / sample_rate) * np.exp(-t / 0.18)
        body = body * (1.0 - 0.5 * kick_weight) + kick * kick_weight
    return body


def _shape(signal, sample_rate, gain_fn):
    """Multiply the spectrum by ``gain_fn(frequencies)``."""
    n = len(signal)
    size = music.fast_length(n)  # padded with silence: a fast FFT length
    spectrum = np.fft.rfft(signal, size)
    freqs = np.maximum(np.fft.rfftfreq(size, 1.0 / sample_rate), 1.0)
    return np.fft.irfft(spectrum * gain_fn(freqs), n=size)[:n]


def _highpass(signal, sample_rate, cutoff):
    return _shape(signal, sample_rate, lambda f: (f / cutoff) ** 4 / (1.0 + (f / cutoff) ** 4))


def _bandpass(signal, sample_rate, center, octaves=1.0):
    return _shape(signal, sample_rate,
                  lambda f: np.exp(-(np.log2(f / center) ** 2) / (2.0 * octaves ** 2)))


def _normalize(signal):
    return signal / max(float(np.max(np.abs(signal))), 1e-9)


# The six square waves of the classic drum machines' cymbals and hi-hats (Hz).
METAL_FREQS = (205.3, 304.4, 369.6, 522.7, 540.0, 800.0)


def _metal(t, sample_rate, tune, spread):
    """The drum machine's metallic noise: six detuned square waves (``spread`` times the
    classic frequencies)."""
    out = np.zeros(len(t))
    for f in METAL_FREQS:
        out += np.sign(np.sin(2 * np.pi * f * spread * tune * t + f))
    return out


def _decay(t, tau, start=0.0):
    return np.exp(-np.maximum(t - start, 0.0) / tau) * (t >= start)


def _percussion(ident, n, sample_rate, pitch, rng):
    """The electronic kit, modelled on the analogue drum machines (0.3.0): every drum is
    a tone that bends and a band of noise, each with its own decay."""
    t = np.arange(n) / sample_rate
    tune = 2.0 ** ((pitch - 60.0) / 24.0)  # higher rows = slightly higher drums
    noise = rng.uniform(-1.0, 1.0, n)
    if ident in ("KICK", "BOOM"):
        long = ident == "BOOM"
        base = (48.0 if long else 52.0) * tune
        freq = base * (1.0 + (1.6 if long else 2.2) * np.exp(-t / (0.03 if long else 0.04)))
        body = np.sin(2 * np.pi * np.cumsum(freq) / sample_rate)
        body *= _decay(t, 0.75 if long else 0.32) * np.clip(t / 0.0015, 0.0, 1.0)
        click = _normalize(_bandpass(noise, sample_rate, 3500.0, 1.0)) * _decay(t, 0.004)
        drive = 2.2 if long else 1.6
        return _normalize(np.tanh(drive * (body + 0.25 * click)))
    if ident == "SNARE":
        tone = (np.sin(2 * np.pi * np.cumsum(185.0 * tune * (1 + 0.25 * np.exp(-t / 0.01)))
                       / sample_rate) * _decay(t, 0.07)
                + 0.5 * np.sin(2 * np.pi * 330.0 * tune * t) * _decay(t, 0.045))
        wires = _normalize(_bandpass(noise, sample_rate, 4200.0 * tune, 1.3)) * _decay(t, 0.16)
        snap = _normalize(_highpass(noise, sample_rate, 7000.0)) * _decay(t, 0.012)
        return _normalize(0.55 * tone + 0.8 * wires + 0.35 * snap)
    if ident == "CLAP":
        # Several hands, not quite together, then the room: band-passed noise in
        # four quick bursts with a diffuse tail.
        band = _normalize(_bandpass(noise, sample_rate, 1250.0 * tune, 0.55))
        hits = (0.0, 0.0085 + 0.002 * rng.random(), 0.019 + 0.002 * rng.random(),
                0.031 + 0.002 * rng.random())
        envelope = np.zeros(n)
        for k, hit in enumerate(hits):
            envelope += (0.75 + 0.25 * k / 3) * _decay(t, 0.0045, hit)
        tail = _normalize(_bandpass(rng.uniform(-1.0, 1.0, n), sample_rate, 1500.0 * tune, 0.8))
        body = band * envelope + 0.55 * tail * _decay(t, 0.13, hits[-1]) * (t >= hits[-1])
        return _normalize(_highpass(body, sample_rate, 400.0))
    if ident == "SNAP":
        crack = _normalize(_bandpass(noise, sample_rate, 2600.0 * tune, 0.5)) * _decay(t, 0.012)
        ring = np.sin(2 * np.pi * 1850.0 * tune * t) * _decay(t, 0.02)
        return _normalize(crack + 0.4 * ring)
    if ident in ("HIHAT", "OPENHAT"):
        decay = 0.045 if ident == "HIHAT" else 0.32
        metal = _bandpass(_metal(t, sample_rate, tune, 1.55), sample_rate, 10000.0, 0.7)
        metal = _normalize(_highpass(metal, sample_rate, 7000.0))
        air = _normalize(_highpass(noise, sample_rate, 8000.0))
        envelope = _decay(t, decay) * np.clip(t / 0.0008, 0.0, 1.0)
        return _normalize((metal + 0.35 * air) * envelope)
    if ident == "RIM":
        click = np.sin(2 * np.pi * 1700.0 * tune * t) * _decay(t, 0.011)
        body = _bandpass(np.sign(np.sin(2 * np.pi * 480.0 * tune * t)), sample_rate,
                         900.0 * tune, 0.6) * _decay(t, 0.018)
        tick = _normalize(_highpass(noise, sample_rate, 5000.0)) * _decay(t, 0.002)
        return _normalize(0.55 * click + _normalize(body) + 0.25 * tick)
    if ident == "SHAKER":
        grains = np.clip(t / 0.014, 0.0, 1.0) * _decay(t, 0.035, 0.014)
        grains += 0.35 * _decay(t, 0.02, 0.05)  # the beads landing
        return _normalize(_bandpass(_highpass(noise, sample_rate, 4500.0 * tune), sample_rate,
                                    7500.0 * tune, 1.0)) * grains
    if ident == "CRASH":
        metal = _normalize(_highpass(_metal(t, sample_rate, tune, 1.12), sample_rate, 3200.0))
        wash = _normalize(_highpass(noise, sample_rate, 4500.0 * tune))
        hit = _normalize(_bandpass(noise, sample_rate, 7500.0, 1.0)) * _decay(t, 0.1)
        return _normalize((0.45 * metal + wash) * _decay(t, 0.9) + 0.6 * hit)
    if ident == "TOM":
        freq = float(music.midi_to_freq(pitch - 12)) * (1.0 + 0.6 * np.exp(-t / 0.04))
        phase = 2 * np.pi * np.cumsum(freq) / sample_rate
        body = (np.sin(phase) + 0.2 * np.sin(1.5 * phase) * _decay(t, 0.08)) * _decay(t, 0.32)
        stick = _normalize(_bandpass(noise, sample_rate, 2000.0, 1.0)) * _decay(t, 0.008)
        return _normalize(np.tanh(1.3 * (body + 0.2 * stick)))
    if ident == "COWBELL":
        phase = 2 * np.pi * t
        metal = np.sign(np.sin(phase * 540.0 * tune)) + np.sign(np.sin(phase * 800.0 * tune))
        metal = _bandpass(metal, sample_rate, 800.0 * tune, 0.8)
        envelope = 0.6 * np.exp(-t / 0.25) + 0.4 * np.exp(-t / 0.02)
        return _normalize(metal) * envelope
    return _drum(n, sample_rate, pitch, rng)


def _noise_band(n, sample_rate, low_hz, high_hz, rng, frame=2048, hop=512):
    """Noise whose spectrum is limited, frame by frame, to [low_hz, high_hz]
    (both arrays of length ``n``). Overlap-add of random-phase frames."""
    count = n // hop + 2
    centers = np.minimum(np.arange(count) * hop, n - 1)
    low = low_hz[centers][:, None]
    high = high_hz[centers][:, None]
    freqs = np.fft.rfftfreq(frame, 1.0 / sample_rate)[None, :]
    band = ((freqs >= low) & (freqs <= high)).astype(np.float64)
    bins = np.maximum(band.sum(axis=1, keepdims=True), 1.0)
    spectrum = band / np.sqrt(bins) * np.exp(1j * rng.uniform(0, 2 * np.pi, band.shape))
    frames = np.fft.irfft(spectrum, n=frame, axis=1) * np.hanning(frame)[None, :]
    out = np.zeros(count * hop + frame)
    for k in range(count):
        out[k * hop:k * hop + frame] += frames[k]
    out = out[frame // 2:frame // 2 + n]
    return out / max(float(np.sqrt(np.mean(out ** 2))), 1e-9) * 0.25


def _sample_zone(voice):
    """The registered zone that plays ``voice`` (Campione, Libreria), or None."""
    ident = voice.instrument
    key = ident.split(":", 1)[1] if ":" in ident else ident
    zones = SAMPLES.get(key)
    if not zones:
        return None
    return pick_zone(zones, float(np.median(voice.pitch)) if len(voice.pitch) else 60.0)


def _sample(voice, freq, sample_rate):
    """Play the registered zone closest to the pitch, following ``freq`` (resampling),
    from where its sound starts (the silence before it would be heard as a delay)."""
    zone = _sample_zone(voice)
    if zone is None:
        return np.zeros(len(freq))
    data = zone.data
    if len(data) < 2:
        return np.zeros(len(freq))
    ratio = freq / float(music.midi_to_freq(zone.root)) * (zone.rate / sample_rate)
    position = zone.offset + np.concatenate(([0.0], np.cumsum(ratio[:-1])))
    if zone.loop and zone.loop_end - zone.loop_start > 2:
        span = zone.loop_end - zone.loop_start
        past = position >= zone.loop_end
        position = np.where(past, zone.loop_start + (position - zone.loop_start) % span, position)
    inside = position < len(data) - 1
    return np.interp(position, np.arange(len(data)), data) * inside * zone.gain


HOLD_MIN = 0.15  # seconds: shortest scrape / roll
HOLD_FADE = 0.12  # seconds of fade when a held hit is cut at the end of the line
SUSTAIN_FADE = 0.25  # seconds of crossfade between two passes of a sustained loop


def _sustain(data, position, rate, offset):
    """Read ``data`` at ``position`` (samples); past the end the middle of the recording
    repeats with crossfades, as in the web app (a sustained note outlasts the recording)."""
    count = len(data)
    if position[-1] <= count - 1 - 0.3 * rate:
        return np.interp(position, np.arange(count), data) * (position < count - 1)
    fade = SUSTAIN_FADE * rate
    end = count - 1 - 0.45 * rate  # the loop leaves out the release of the recording
    begin = offset + (count - offset) * 0.35
    if end - begin < max(0.6 * rate, 2.5 * fade):
        begin = max(float(offset), end - max(0.6 * rate, 2.5 * fade))
    period = (end - begin) - fade
    if period <= fade or begin < 0:  # too short to loop: play it once
        return np.interp(position, np.arange(count), data) * (position < count - 1)
    grid = np.arange(count)
    out = np.interp(position, grid, data)
    looped = position >= end - fade
    local = np.mod(position[looped] - (end - fade), period)
    fade_in = np.clip(local / fade, 0.0, 1.0)
    current = np.interp(begin + local, grid, data) * fade_in
    previous = np.interp(end - fade + local, grid, data) * (1.0 - fade_in) * (local < fade)
    out[looped] = current + previous
    return out


def _recorded_zone(voice, inst):
    """The recorded note (or hit) that plays ``voice``, decoded; None without one."""
    zones = recorded_zones(inst.ident)
    if not zones:
        return None
    if inst.percussive:
        return zone_ready(pick_hit(zones, voice.start, float(np.mean(voice.brightness))))
    return zone_ready(pick_zone(zones, float(voice.pitch[0])))


REPEAT_MIN = 1.5  # pulses: shorter notes are plucked once
REPEAT_DAMP = 0.03  # seconds: the string is damped under the next pluck
REPEAT_UP = 0.8  # the up strokes are a little softer than the down strokes


def repeat_pulse(bpm, beats=None):
    """Seconds between two plucks of a held note. Without ``beats``: an eighth note, within
    reason (the old default). With ``beats`` (the layer's "Ripeti nota" choice, 1/32 to 1/2
    of a beat... as in the web app): that many beats, at least 0.06 s."""
    if beats is not None:
        return float(max(60.0 / max(float(bpm), 1e-6) * float(beats), 0.06))
    return float(min(max(30.0 / max(float(bpm), 1e-6), 0.12), 0.5))


def _replucked(zone, ratio, ts, sample_rate, lead, duration, pulse, fade=0.0):
    """A held note plucked again on every ``pulse`` (from the start of the voice, so on
    the beat when the note is), each pluck damping the one before. ``fade`` (0..1): each
    pluck a little softer, toward silence at the end of the note."""
    data = zone.data
    grid = np.arange(len(data))
    travelled = np.concatenate(([0.0], np.cumsum(ratio[:-1])))
    out = np.zeros(len(ts))
    damp = max(1, int(REPEAT_DAMP * sample_rate))
    end = lead + duration - 0.05
    times = [0.0] + [lead + k * pulse for k in range(1, int((end - lead) / pulse) + 1)
                     if lead + k * pulse < end]
    for k, start in enumerate(times):
        i0 = int(round(start * sample_rate))
        if i0 >= len(ts):
            break
        last = k == len(times) - 1
        i1 = len(ts) if last else min(len(ts), int(round(times[k + 1] * sample_rate)) + damp)
        position = zone.offset + travelled[i0:i1] - travelled[i0]
        part = np.interp(position, grid, data) * (position < len(data) - 1)
        if not last:
            m = min(damp, len(part))
            part[len(part) - m:] *= np.linspace(1.0, 0.0, m)
        out[i0:i1] += part * (REPEAT_UP if k % 2 else 1.0) * (1.0 - fade * k / len(times))
    return out


def _recorded(voice, inst, freq, ts, sample_rate, brightness, lead=0.0, pulse=None, fade=0.0):
    """A recorded instrument: the nearest recorded note retuned to follow the line, or one
    recorded hit (as long as the line for scrapes and rolls). ``ts`` starts with the
    sound, ``lead`` seconds before the voice (see :func:`attack_lead`)."""
    rec = RECORDINGS[inst.ident]
    zones = recorded_zones(inst.ident)
    if not zones:
        return np.zeros(len(ts))
    if inst.percussive:
        zone = zone_ready(pick_hit(zones, voice.start, float(np.mean(brightness))))
        if len(zone.data) < 2:
            return np.zeros(len(ts))
        position = zone.offset + np.arange(len(ts)) * (zone.rate / sample_rate)
        hit = np.interp(position, np.arange(len(zone.data)), zone.data)
        hit *= position < len(zone.data) - 1
        if rec.hold:
            cut = max(voice.duration, HOLD_MIN) + lead
            hit *= np.clip(1.0 - (ts - cut) / HOLD_FADE, 0.0, 1.0)
        return hit * (0.6 + 0.4 * float(np.mean(brightness))) * zone.gain
    zone = zone_ready(pick_zone(zones, float(voice.pitch[0])))
    if len(zone.data) < 2:
        return np.zeros(len(ts))
    ratio = freq / float(music.midi_to_freq(zone.root)) * (zone.rate / sample_rate)
    if pulse and voice.duration > REPEAT_MIN * pulse:  # "Ripeti nota" on its layer
        signal = _replucked(zone, ratio, ts, sample_rate, lead, voice.duration, pulse, fade)
        signal = _lowpass(signal, sample_rate, 1500.0 + float(np.mean(brightness)) * 16000.0)
        return signal * zone.gain
    position = zone.offset + np.concatenate(([0.0], np.cumsum(ratio[:-1])))
    if rec.sustained:
        signal = _sustain(zone.data, position, zone.rate, zone.offset)
    else:
        signal = np.interp(position, np.arange(len(zone.data)), zone.data)
        signal *= position < len(zone.data) - 1
    signal = _lowpass(signal, sample_rate, 1500.0 + float(np.mean(brightness)) * 16000.0)
    return signal * zone.gain


def _vibrato_cents(ts, depth, delay, rate=5.2):
    """The web app's delayed vibrato, in cents."""
    return depth * np.clip(ts / max(delay, 1e-3), 0.0, 1.0) * np.sin(2 * np.pi * rate * ts)


def _detuned_phase(freq, cents, sample_rate):
    return 2 * np.pi * np.cumsum(freq * 2.0 ** (cents / 1200.0)) / sample_rate


def _biquad_gain(f, center, q, kind):
    """Magnitude of a biquad (bandpass with 0 dB peak, or lowpass) at ``f``."""
    x = f / center
    if kind == "band":
        return (x / q) / np.sqrt((1.0 - x * x) ** 2 + (x / q) ** 2)
    return 1.0 / np.sqrt((1.0 - x * x) ** 2 + (x / q) ** 2)


def _organ(freq, ts, sample_rate, brightness, rng):
    """Drawbar organ: sine partials, a key click and a slow rotary wobble."""
    b = float(np.mean(brightness))
    vib = 4.0 * np.sin(2 * np.pi * 6.4 * ts)
    phase = _detuned_phase(freq, vib, sample_rate)
    signal = np.zeros(len(ts))
    for mul, level in ((0.5, 0.5), (1, 0.75), (2, 0.45), (3, 0.2 + 0.25 * b),
                       (4, 0.12 + 0.3 * b), (6, 0.18 * b)):
        if level > 0 and float(np.median(freq)) * mul < sample_rate * 0.45:
            signal += 0.5 * level * np.sin(mul * phase)
    signal *= 0.88 + 0.12 * np.sin(2 * np.pi * 6.4 * ts)
    click = _normalize(_highpass(rng.uniform(-1.0, 1.0, len(ts)), sample_rate, 2500.0))
    return signal + (0.3 + 0.5 * b) * click * np.exp(-ts / 0.004)


def _brass(freq, ts, sample_rate, brightness, attack=0.04, low=700.0, top=4200.0, scoop=35.0,
           det=6.0):
    """Saws through a filter that opens with the breath; the pitch scoops in."""
    b = float(np.mean(brightness))
    vib = _vibrato_cents(ts, 10.0, 0.45)
    bend = -scoop * np.clip(1.0 - ts / 0.06, 0.0, 1.0)
    raw = np.zeros(len(ts))
    for d in (-det, det):
        cents = d + bend + vib
        raw += 0.5 * _saw(_detuned_phase(freq, cents, sample_rate),
                          freq * 2.0 ** (cents / 1200.0), sample_rate)
    peak = low + b * top
    open_ = _lowpass(raw, sample_rate, peak)
    closed = _lowpass(raw, sample_rate, 250.0)
    rise = attack + 0.03
    weight = np.clip(ts / rise, 0.0, 1.0) * (0.6 + 0.4 * np.exp(-np.maximum(ts - rise, 0.0) / 0.25))
    return closed + weight * (open_ - closed)


CHOIR_FORMANTS = ((730.0, 7.0, 1.0), (1090.0, 8.0, 0.6), (2440.0, 10.0, 0.25), (3400.0, 12.0, 0.0))


def _choir(freq, ts, sample_rate, brightness):
    """Detuned saws through the formants of an open "a", with a little chest under it."""
    b = float(np.mean(brightness))
    vib = _vibrato_cents(ts, 14.0, 0.3)
    mix = np.zeros(len(ts))
    for d in (-11.0, 0.0, 11.0):
        cents = d + vib
        mix += 0.4 * _saw(_detuned_phase(freq, cents, sample_rate),
                          freq * 2.0 ** (cents / 1200.0), sample_rate)
    levels = (1.0, 0.6, 0.25 + 0.3 * b, 0.1 * b)

    def vowel(f):
        gain = 0.35 * _biquad_gain(f, 400.0, 0.7, "low")
        for (center, q, _), level in zip(CHOIR_FORMANTS, levels):
            gain = gain + 2.4 * level * _biquad_gain(f, center, q, "band")
        return gain

    return _shape(mix, sample_rate, vowel)


def _formants(signal, sample_rate, peaks, floor=0.25):
    """``signal`` through resonances: ``peaks`` = ((Hz, Q, level), ...)."""
    def gain(f):
        g = floor * _biquad_gain(f, 350.0, 0.7, "low")
        for center, q, level in peaks:
            g = g + level * _biquad_gain(f, center, q, "band")
        return g
    return _shape(signal, sample_rate, gain)


def _pulse(phase, freq, sample_rate, duty):
    """Band-limited pulse wave (two saws), ``duty`` the fraction of the period it is up."""
    return _saw(phase, freq, sample_rate) - _saw(phase + 2 * np.pi * duty, freq, sample_rate)


def _ghironda(freq, ts, sample_rate, brightness):
    """Hurdy-gurdy: a string rubbed by a rosined wheel (a bright saw with a rough,
    uneven grain) through a small wooden body, over drones an octave and a fifth below
    (the parallel fifths of medieval organum)."""
    b = float(np.mean(brightness))
    grain = 1.0 + 0.06 * np.sin(2 * np.pi * 9.0 * ts) + 0.04 * np.sin(2 * np.pi * 13.7 * ts)
    melody = _saw(_detuned_phase(freq, _vibrato_cents(ts, 6.0, 0.5), sample_rate), freq,
                  sample_rate) * grain
    drones = (0.5 * _saw(2 * np.pi * np.cumsum(freq / 2.0) / sample_rate, freq / 2.0,
                         sample_rate)
              + 0.35 * _saw(2 * np.pi * np.cumsum(freq * 2.0 / 3.0) / sample_rate,
                            freq * 2.0 / 3.0, sample_rate))
    body = ((480.0, 3.0, 1.2), (1150.0, 4.0, 0.9), (2600.0, 5.0, 0.35 + 0.5 * b))
    return _formants(melody + 0.55 * drones, sample_rate, body)


def _cornamusa(freq, ts, sample_rate, brightness):
    """Bagpipe: a narrow, nasal reed (thin pulse through a strong formant) that never
    changes its loudness, and a drone two octaves below."""
    b = float(np.mean(brightness))
    chanter = _pulse(2 * np.pi * np.cumsum(freq) / sample_rate, freq, sample_rate, 0.22)
    drone = _saw(2 * np.pi * np.cumsum(freq / 4.0) / sample_rate, freq / 4.0, sample_rate)
    peaks = ((1300.0, 3.0, 1.4), (2400.0, 4.0, 0.6 + 0.6 * b), (650.0, 2.0, 0.5))
    return _formants(chanter + 0.45 * drone, sample_rate, peaks, floor=0.15)


def _bombarda(freq, ts, sample_rate, brightness):
    """Shawm: a loud double reed, buzzy and bright, with a quick breath at the start."""
    b = float(np.mean(brightness))
    cents = _vibrato_cents(ts, 8.0, 0.4) - 25.0 * np.clip(1.0 - ts / 0.04, 0.0, 1.0)
    reed = _pulse(_detuned_phase(freq, cents, sample_rate), freq * 2 ** (cents / 1200.0),
                  sample_rate, 0.35)
    peaks = ((900.0, 2.5, 1.3), (1700.0, 3.5, 0.9), (2900.0, 5.0, 0.4 + 0.6 * b))
    return np.tanh(1.4 * _formants(reed, sample_rate, peaks, floor=0.2))


# Instruments that use the brightness themselves (no extra dulling lowpass).
SELF_BRIGHT = ("BELL", "SINE", "SAMPLE", "LIBRARY", NOISE_BAND, "EPIANO", "MARIMBA", "PAD",
               "BASS", "ORGAN", "CHOIR", "BRASS", "VOICE") + ambient.IDENTS
SLOW_ATTACK = {"STRINGS": 0.12, "PAD": 0.4, "CHOIR": 0.22, "VOICE": 0.12, "GHIRONDA": 0.05}
AMBIENT_ATTACK = 0.08  # seconds: a texture fades in (no click), on time


# --- Voice rendering ---------------------------------------------------------

MAX_LEAD = 0.2  # seconds: the longest attack started before its note


def attack_lead(voice, sample_rate=44100):
    """Seconds by which ``voice`` starts sounding before its own start, so that the
    note is heard (half its loudness) exactly when the playhead reaches the stroke.

    A recorded violin, flute or organ takes 0.1-0.2 s to speak, a slow synth (strings,
    pad, choir) has its own slow attack: started on time they are heard late, as if
    the sound lagged behind the drawing. Like players, and like the "negative delay" of
    orchestral sample libraries, the attack starts a little earlier (at most
    :data:`MAX_LEAD`). The attack drawn with the stroke softness is not anticipated:
    it is a slow swell chosen by hand."""
    inst = get_instrument(voice.instrument)
    if inst.ident in SLOW_ATTACK:
        return min(0.5 * SLOW_ATTACK[inst.ident], MAX_LEAD)  # half way up its ramp
    if inst.percussive:  # a hit is heard with its first transient, already on time
        return 0.0
    # A recording that cannot be read raises here, as it would while rendering.
    if inst.ident in RECORDINGS:
        zone = _recorded_zone(voice, inst)
    elif inst.ident in ("SAMPLE", "LIBRARY"):
        zone = _sample_zone(voice)
    else:
        return 0.0
    if zone is None or len(zone.data) < 2:
        return 0.0
    return min(zone_rise(zone) / zone.rate, MAX_LEAD)


# Struck / plucked: the sound dies before the line ends.
GLIDE_HOLD = ("PLUCK", "BELL", "EPIANO", "MARIMBA") + tuple(
    ident for ident, rec in RECORDINGS.items()
    if rec.kind in ("piano", "pluck", "marimba", "vibes", "bell"))
GLIDE_HOLD_MIN = 0.2  # seconds: shorter voices are just notes


def _glide_hold(phase, ts, sample_rate, brightness):
    """A soft sustained tone under a plucked or struck sound read optically (or
    legato): it rises after the attack and carries the glide on, so the pitch
    keeps moving with the line after the pluck has faded."""
    tone = (2.0 / np.pi) * np.arcsin(np.sin(phase)) + 0.25 * np.sin(2.0 * phase)
    tone = _lowpass(tone, sample_rate, 500.0 + brightness * 2600.0)
    return 0.3 * tone * np.clip(ts / 0.14, 0.0, 1.0)


def voice_length(voice, sample_rate):
    inst = get_instrument(voice.instrument)
    rec = RECORDINGS.get(inst.ident)
    if rec is not None and inst.percussive and rec.hold:
        return int(min(inst.length, max(voice.duration, HOLD_MIN) + HOLD_FADE) * sample_rate)
    if inst.percussive:
        return int(inst.length * sample_rate)
    return max(1, int(round(voice.duration * sample_rate))) + int(inst.release * sample_rate)


def render_voice(voice, sample_rate=44100, vibrato_rate=5.5, on_time=True, pulse=None,
                 fade=0.0):
    """Return ``(offset_in_samples, stereo_float32_buffer)``.

    With ``on_time`` slow attacks start before the voice (:func:`attack_lead`): the
    offset is earlier, and the note is heard at ``voice.start``. ``pulse``: seconds between
    two plucks of a held note of a recorded instrument ("Ripeti nota" on its layer, off by
    default: None), ``fade`` how much they die away over the note."""
    inst = get_instrument(voice.instrument)
    lead = attack_lead(voice, sample_rate) if on_time else 0.0
    pre = int(round(lead * sample_rate))
    lead = pre / sample_rate
    n = voice_length(voice, sample_rate) + pre
    ts = np.arange(n) / sample_rate  # since the sound starts
    vt = ts - lead  # since the voice starts (negative while the attack is anticipated)
    ctrl_t = np.arange(len(voice.pitch)) / CONTROL_RATE

    def ctrl(curve):
        return np.interp(vt, ctrl_t, curve)

    rng = _rng(voice)
    pitch = ctrl(voice.pitch)
    vibrato = ctrl(voice.vibrato)
    if inst.ident == "STRINGS":
        vibrato = vibrato + 0.12 * np.clip((ts - 0.25) / 0.4, 0.0, 1.0)
    lfo = np.sin(2 * np.pi * vibrato_rate * ts)
    freq = np.clip(music.midi_to_freq(pitch + vibrato * lfo), 20.0, sample_rate * 0.45)
    phase = 2 * np.pi * np.cumsum(freq) / sample_rate
    f0 = float(np.median(freq))
    brightness = ctrl(voice.brightness)

    if inst.ident == "SINE":
        signal = np.sin(phase) + 0.12 * np.sin(2 * phase) + 0.04 * np.sin(3 * phase)
    elif inst.ident == "TRIANGLE":
        signal = (2.0 / np.pi) * np.arcsin(np.sin(phase))
    elif inst.ident == "SQUARE":
        signal = np.where(np.sin(phase) >= 0.0, 1.0, -1.0)
    elif inst.ident == "SAW":
        signal = _saw(phase, freq, sample_rate)
    elif inst.ident == "STRINGS":
        detune = 2.0 ** (7.0 / 1200.0)
        signal = (_saw(phase, freq, sample_rate)
                  + _saw(phase * detune, freq * detune, sample_rate)
                  + _saw(phase / detune, freq / detune, sample_rate)) / 3.0
    elif inst.ident == "PLUCK":
        signal = _karplus_strong(n, sample_rate, float(freq[0]), float(np.mean(brightness)), rng)
    elif inst.ident == "BELL":
        index = 3.0 * np.exp(-ts / 0.6)
        signal = np.sin(phase + index * np.sin(3.5 * phase)) * np.exp(-ts / 1.4)
    elif inst.ident == "EPIANO":
        # FM as in the web app: the modulation (and the "tine" bell) fade fast,
        # what is left is an almost pure, slowly decaying tone.
        b = float(np.mean(brightness))
        index = 0.12 + (0.78 + 1.4 * b) * np.exp(-ts / 0.3)
        tine = (0.5 * b / 14.0) * np.exp(-ts / 0.025) * np.sin(14.0 * phase)
        signal = np.sin(phase + index * np.sin(phase) + tine) + 0.12 * np.sin(0.5 * phase)
        signal *= 0.32 + 0.68 * np.exp(-ts / 0.7)
    elif inst.ident == "MARIMBA":
        b = float(np.mean(brightness))
        signal = (np.sin(phase)
                  + (0.3 + 0.2 * b) * np.exp(-ts / 0.07) * np.sin(3.99 * phase)
                  + 0.12 * b * np.exp(-ts / 0.012) * np.sin(10.2 * phase))
        signal *= np.exp(-ts / 0.24)
    elif inst.ident == "PAD":
        detune = 2.0 ** (13.0 / 1200.0)
        signal = (_saw(phase, freq, sample_rate)
                  + _saw(phase * detune, freq * detune, sample_rate)
                  + _saw(phase / detune, freq / detune, sample_rate)) / 3.0
        signal = _lowpass(signal, sample_rate, 500.0 + float(np.mean(brightness)) * 2200.0)
        signal *= 1.0 + 0.15 * np.sin(2 * np.pi * 0.23 * ts)  # slow breathing
    elif inst.ident == "BASS":
        b = float(np.mean(brightness))
        growl = _lowpass(_saw(phase, freq, sample_rate), sample_rate, 180.0 + b * 450.0)
        signal = np.tanh(1.6 * (0.55 * np.sin(phase) + 0.3 * growl)) / np.tanh(1.6)
    elif inst.ident in ("SAMPLE", "LIBRARY"):
        signal = _sample(voice, freq, sample_rate)
    elif inst.ident in RECORDINGS:
        signal = _recorded(voice, inst, freq, ts, sample_rate, brightness, lead, pulse, fade)
    elif inst.ident == "ORGAN":
        signal = _organ(freq, ts, sample_rate, brightness, rng)
    elif inst.ident in ("CHOIR", "VOICE"):
        signal = _choir(freq, ts, sample_rate, brightness)
    elif inst.ident == "BRASS":
        signal = _brass(freq, ts, sample_rate, brightness)
    elif inst.ident == "GHIRONDA":
        signal = _ghironda(freq, ts, sample_rate, brightness)
    elif inst.ident == "CORNAMUSA":
        signal = _cornamusa(freq, ts, sample_rate, brightness)
    elif inst.ident == "BOMBARDA":
        signal = _bombarda(freq, ts, sample_rate, brightness)
    elif inst.ident in ambient.IDENTS:
        signal = ambient.render(inst.ident, n, sample_rate, freq, voice.duration, rng)
    elif inst.ident == NOISE_BAND:
        low = music.midi_to_freq(ctrl(voice.band_low))
        high = music.midi_to_freq(ctrl(voice.band_high))
        signal = _noise_band(n, sample_rate, low, high, rng)
    else:  # percussion
        signal = _percussion(inst.ident, n, sample_rate, float(voice.pitch[0]), rng)

    if not inst.percussive and inst.ident not in SELF_BRIGHT and inst.ident not in RECORDINGS:
        dull = _lowpass(signal, sample_rate, 2.5 * f0)
        signal = brightness * signal + (1.0 - brightness) * dull

    if voice.glide and inst.ident in GLIDE_HOLD and voice.duration > GLIDE_HOLD_MIN:
        signal = signal + _glide_hold(phase, ts, sample_rate, float(np.mean(brightness)))

    attack = max(voice.attack, SLOW_ATTACK.get(inst.ident, 0.0),
                 AMBIENT_ATTACK if inst.ident in ambient.IDENTS else 0.0)
    envelope = ctrl(voice.amp) * np.clip(ts / max(attack, 1e-4), 0.0, 1.0)
    if not inst.percussive:
        if inst.release > 0:
            envelope *= np.clip(1.0 - (vt - voice.duration) / inst.release, 0.0, 1.0)
        else:
            envelope *= vt <= voice.duration
    mono = signal * envelope * inst.gain
    pan = ctrl(voice.pan)
    angle = (np.clip(pan, -1.0, 1.0) + 1.0) * np.pi / 4.0
    stereo = np.stack((mono * np.cos(angle), mono * np.sin(angle)), axis=1)
    offset = int(round(voice.start * sample_rate)) - pre
    return offset, stereo.astype(np.float32)


# --- General MIDI -> instruments (MIDI import) ------------------------------------

_GM_DRUMS = {35: "KICK", 36: "KICK", 37: "RIM", 38: "SNARE", 40: "SNARE", 39: "CLAP",
             42: "HIHAT", 44: "HIHAT", 46: "OPENHAT", 69: "SHAKER", 70: "SHAKER",
             49: "CRASH", 51: "CRASH", 52: "CRASH",
             55: "CRASH", 57: "CRASH", 59: "CRASH", 41: "TOM", 43: "TOM", 45: "TOM",
             47: "TOM", 48: "TOM", 50: "TOM", 56: "COWBELL"}


def _recorded_by_program():
    melodic, drums = {}, {}
    for ident in RECORDINGS:
        inst = INSTRUMENT_BY_ID[ident]
        if inst.percussive:
            drums.setdefault(inst.drum_note, ident)
        else:
            melodic.setdefault(inst.gm_program, ident)
    return melodic, drums


_RECORDED_PROGRAMS, _RECORDED_DRUMS = _recorded_by_program()


def instrument_for_program(program, pitch=60, recorded=True):
    """Closest instrument for a General MIDI program (-1 = drums): the recorded one with the
    same program (or drum note) when there is one, else the closest synth."""
    if program < 0:
        if int(pitch) in _GM_DRUMS:
            return _GM_DRUMS[int(pitch)]
        if recorded and int(pitch) in _RECORDED_DRUMS:
            return _RECORDED_DRUMS[int(pitch)]
        return "DRUM"
    if recorded and program in _RECORDED_PROGRAMS:
        return _RECORDED_PROGRAMS[program]
    family = program // 8
    return {
        0: "EPIANO",     # pianos
        1: "MARIMBA" if program in (12, 13) else "BELL",  # chromatic percussion
        2: "SINE",       # organs
        3: "PLUCK",      # guitars
        4: "BASS",       # basses
        5: "STRINGS",    # strings
        6: "STRINGS",    # ensembles
        7: "SAW",        # brass
        8: "SAW",        # reeds
        9: "SINE",       # pipes
        10: "SQUARE" if program == 80 else "SAW",  # synth leads
        11: "PAD",       # synth pads
        12: "TRIANGLE",  # synth effects
        13: "PLUCK",     # ethnic
        14: "DRUM",      # percussive
        15: "TRIANGLE",  # sound effects
    }.get(family, "SINE")
