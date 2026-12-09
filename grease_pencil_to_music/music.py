# SPDX-License-Identifier: GPL-3.0-or-later
"""Music theory helpers: note names, frequencies, scales and time grids.

Pure Python + NumPy: no ``bpy`` import, so it can be unit tested outside Blender.
"""

import numpy as np

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
NOTE_NAMES_IT = ("Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si")
NAMING_STYLES = {"EN": NOTE_NAMES, "IT": NOTE_NAMES_IT}
BLACK_PITCH_CLASSES = frozenset((1, 3, 6, 8, 10))

# (identifier, label, intervals from the root)
SCALES = (
    ("CHROMATIC", "Cromatica", (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11)),
    ("MAJOR", "Maggiore", (0, 2, 4, 5, 7, 9, 11)),
    ("MINOR", "Minore naturale", (0, 2, 3, 5, 7, 8, 10)),
    ("PENTA_MAJOR", "Pentatonica maggiore", (0, 2, 4, 7, 9)),
    ("PENTA_MINOR", "Pentatonica minore", (0, 3, 5, 7, 10)),
    ("BLUES", "Blues", (0, 3, 5, 6, 7, 10)),
    ("DORIAN", "Dorica", (0, 2, 3, 5, 7, 9, 10)),
    # Chords as scales: the drawing falls only on the notes of the chord (arpeggios),
    # mostly used by the key changes of a progression.
    ("CHORD_MAJOR", "Accordo maggiore", (0, 4, 7)),
    ("CHORD_MINOR", "Accordo minore", (0, 3, 7)),
    ("CHORD_7", "Accordo di settima", (0, 4, 7, 10)),
)
SCALE_INTERVALS = {ident: intervals for ident, _label, intervals in SCALES}

# (identifier, label, subdivisions per beat; 0 = no quantization)
TIME_GRIDS = (
    ("OFF", "Libero", 0),
    ("1_4", "1/4", 1),
    ("1_8", "1/8", 2),
    ("1_8T", "1/8 terzina", 3),
    ("1_16", "1/16", 4),
    ("1_16T", "1/16 terzina", 6),
    ("1_32", "1/32", 8),
)
TIME_GRID_DIVISIONS = {ident: div for ident, _label, div in TIME_GRIDS}


def _scale_tip(ident, intervals):
    if ident == "CHROMATIC":
        return "Tutte le righe suonano: ogni semitono"
    notes = " ".join(NOTE_NAMES_IT[i] for i in intervals)
    what = "Accordo" if ident.startswith("CHORD_") else "Scala"
    return f"{what} con tonica Do: {notes}. Le righe fuori vanno sulla nota più vicina"


# Enum items (identifier, label, tooltip) of the scales and of the rhythmic grids.
SCALE_ITEMS = tuple((ident, label, _scale_tip(ident, intervals))
                    for ident, label, intervals in SCALES)
TIME_GRID_ITEMS = tuple(
    (ident, label, "Le note restano dove le hai disegnate" if div == 0 else
     f"Inizio e fine delle note cadono sulla griglia da {label.split()[0]}"
     + (", in terzine" if ident.endswith("T") else ""))
    for ident, label, div in TIME_GRIDS)


def note_name(midi, style="EN"):
    """Scientific pitch notation: 60 -> 'C4' (or 'Do4' with style 'IT')."""
    midi = int(midi)
    names = NAMING_STYLES.get(style, NOTE_NAMES)
    return f"{names[midi % 12]}{midi // 12 - 1}"


def is_black(midi):
    return int(midi) % 12 in BLACK_PITCH_CLASSES


def midi_to_freq(midi):
    """Works on scalars and NumPy arrays; accepts fractional MIDI pitches."""
    return 440.0 * np.power(2.0, (np.asarray(midi, dtype=np.float64) - 69.0) / 12.0)


def scale_lookup(scale="CHROMATIC", root=0):
    """Table mapping every MIDI note 0..127 to the nearest note of the scale.

    Ties are resolved downwards, so a note exactly between two scale notes
    falls on the lower one.
    """
    intervals = SCALE_INTERVALS.get(scale, SCALE_INTERVALS["CHROMATIC"])
    allowed_pcs = {(int(root) + i) % 12 for i in intervals}
    allowed = np.array([m for m in range(-12, 140) if m % 12 in allowed_pcs])
    notes = np.arange(128)
    dist = np.abs(notes[:, None] - allowed[None, :])
    # argmin returns the first (lowest) candidate on ties.
    return allowed[np.argmin(dist, axis=1)]


def key_segments(scale, root, changes):
    """``[(start seconds, scale, root)]`` from the start of the loop: the key of the
    board, then every key change (``(seconds, scale, root)``, any order). A change at
    0 replaces the board's key; of two changes at the same moment the last one wins."""
    segments = [(0.0, scale, int(root))]
    for start, sc, rt in sorted(changes or (), key=lambda c: float(c[0])):
        start = max(float(start), 0.0)
        if start <= segments[-1][0] + 1e-9:
            segments[-1] = (segments[-1][0], sc, int(rt))
        else:
            segments.append((start, sc, int(rt)))
    return segments


def key_at(scale, root, changes, seconds):
    """``(scale, root)`` heard at ``seconds`` from the loop start."""
    current = (scale, int(root))
    for start, sc, rt in key_segments(scale, root, changes):
        if seconds + 1e-9 >= start:
            current = (sc, rt)
    return current


def _segment_index(segments, times):
    starts = np.array([start for start, _sc, _rt in segments], dtype=np.float64)
    t = np.asarray(times, dtype=np.float64)
    return np.clip(np.searchsorted(starts, t + 1e-9, side="right") - 1, 0, len(segments) - 1)


def snap_in_time(midi, times, scale="CHROMATIC", root=0, changes=()):
    """Like :func:`snap_to_scale`, each note in the key heard at its time."""
    idx = np.clip(np.asarray(midi, dtype=np.int64), 0, 127)
    segments = key_segments(scale, root, changes)
    if len(segments) == 1:
        return scale_lookup(segments[0][1], segments[0][2])[idx]
    which = np.broadcast_to(_segment_index(segments, times), idx.shape)
    out = np.empty(idx.shape, dtype=np.int64)
    for k, (_start, sc, rt) in enumerate(segments):
        mask = which == k
        if np.any(mask):
            out[mask] = scale_lookup(sc, rt)[idx[mask]]
    return out


def in_key(midi, times, scale="CHROMATIC", root=0, changes=()):
    """Boolean array: the note ``midi`` belongs to the key heard at each of ``times``."""
    t = np.asarray(times, dtype=np.float64)
    return snap_in_time(np.full(t.shape, int(midi)), t, scale, root, changes) == int(midi)


def shift_in_time(pitch, times, steps, scale="MAJOR", root=0, changes=()):
    """:func:`diatonic_shift` in the key heard at each of ``times``."""
    segments = key_segments(scale, root, changes)
    p = np.asarray(pitch, dtype=np.float64)
    if len(segments) == 1:
        return diatonic_shift(p, steps, segments[0][1], segments[0][2])
    which = np.broadcast_to(_segment_index(segments, times), p.shape)
    out = np.empty(p.shape, dtype=np.float64)
    for k, (_start, sc, rt) in enumerate(segments):
        mask = which == k
        if np.any(mask):
            out[mask] = diatonic_shift(p[mask], steps, sc, rt)
    return out


BEATS_PER_BAR = 4  # the board has no meter: bars of 4/4 (as the rig's length steps)


def bar_seconds(bar, bpm):
    """Seconds from the loop start of ``bar`` (1 = the start)."""
    return (float(bar) - 1.0) * BEATS_PER_BAR * 60.0 / max(float(bpm), 1e-6)


_KEY_SUFFIX = {"CHORD_MAJOR": "", "CHORD_MINOR": "m", "CHORD_7": "7", "MAJOR": " maggiore",
               "MINOR": " minore", "PENTA_MAJOR": " penta", "PENTA_MINOR": "m penta",
               "BLUES": " blues", "DORIAN": " dorica", "CHROMATIC": " cromatica"}


def key_label(scale, root, style="EN"):
    """Short name of a key change written on the board: 'Am', 'G7', 'D dorica'."""
    names = NAMING_STYLES.get(style, NOTE_NAMES)
    return names[int(root) % 12] + _KEY_SUFFIX.get(scale, "")


# --- Chord progressions ----------------------------------------------------------------

# (identifier, label, description, chords: (semitones from the tonic, chord scale))
PROGRESSIONS = (
    ("POP", "Pop (I–V–vi–IV)", "La progressione di tante canzoni pop",
     ((0, "CHORD_MAJOR"), (7, "CHORD_MAJOR"), (9, "CHORD_MINOR"), (5, "CHORD_MAJOR"))),
    ("CANON", "Canone (I–V–vi–iii–IV–I–IV–V)", "Il giro del Canone di Pachelbel",
     ((0, "CHORD_MAJOR"), (7, "CHORD_MAJOR"), (9, "CHORD_MINOR"), (4, "CHORD_MINOR"),
      (5, "CHORD_MAJOR"), (0, "CHORD_MAJOR"), (5, "CHORD_MAJOR"), (7, "CHORD_MAJOR"))),
    ("JAZZ", "Jazz (ii–V–I)", "Il giro più comune del jazz, con la tonica che dura due battute",
     ((2, "CHORD_MINOR"), (7, "CHORD_7"), (0, "CHORD_MAJOR"), (0, "CHORD_MAJOR"))),
    ("BLUES", "Blues in 12 battute", "Il blues classico, con accordi di settima",
     tuple((step, "CHORD_7") for step in (0, 0, 0, 0, 5, 5, 0, 0, 7, 5, 0, 7))),
    ("ANDALUSIAN", "Cadenza andalusa (i–VII–VI–V)", "Scende dalla tonica minore, come nel "
     "flamenco", ((0, "CHORD_MINOR"), (10, "CHORD_MAJOR"), (8, "CHORD_MAJOR"),
                  (7, "CHORD_MAJOR"))),
    ("FIFTHS", "Modulazioni per quinte (scale)", "La scala della tavola che sale di una "
     "quinta a ogni cambio: la melodia cambia tonalità", ((0, None), (7, None), (2, None),
                                                         (9, None))),
)
PROGRESSION_CHORDS = {ident: chords for ident, _l, _d, chords in PROGRESSIONS}


def progression_changes(ident, root, scale, beats_per_change, seconds_per_beat, length):
    """``[(seconds, scale, root)]`` of a progression on the tonic ``root``, a chord every
    ``beats_per_change`` beats, inside a loop of ``length`` seconds. A chord scale of
    None keeps the board's ``scale``."""
    chords = PROGRESSION_CHORDS.get(ident, ())
    step = max(float(beats_per_change), 1e-6) * max(float(seconds_per_beat), 1e-6)
    out = []
    for k, (semitones, chord) in enumerate(chords):
        start = k * step
        if start >= length - 1e-9:
            break
        out.append((start, chord or scale, (int(root) + semitones) % 12))
    return out


def snap_to_scale(midi, scale="CHROMATIC", root=0):
    table = scale_lookup(scale, root)
    idx = np.clip(np.asarray(midi, dtype=np.int64), 0, 127)
    return table[idx]


def grid_step_seconds(bpm, grid):
    """Length in seconds of one cell of the rhythmic grid, or 0 when free."""
    div = TIME_GRID_DIVISIONS.get(grid, 0)
    if div <= 0 or bpm <= 0:
        return 0.0
    return 60.0 / bpm / div


# --- Harmony -------------------------------------------------------------------------

# (identifier, label, description, voices added: scale steps, or ("ST", semitones))
HARMONIES = (
    ("OFF", "Nessuna", "Solo le note disegnate", ()),
    ("THIRD", "Terza sopra", "Una seconda voce una terza sopra, sempre dentro la scala",
     (2,)),
    ("SIXTH", "Sesta sotto", "Una seconda voce sotto (una sesta), più morbida della terza",
     (-5,)),
    ("TRIAD", "Accordo", "Terza e quinta sopra: ogni nota diventa un accordo della scala",
     (2, 4)),
    ("FIFTH", "Quinta (power)", "Una quinta giusta sopra, come un power chord",
     (("ST", 7),)),
    ("OCTAVE", "Ottava sotto", "La stessa melodia un'ottava sotto, più piena",
     (("ST", -12),)),
)
HARMONY_STEPS = {ident: steps for ident, _l, _d, steps in HARMONIES}


def _scale_notes(scale, root):
    """Every MIDI note (-24..151) of the scale; the chromatic scale harmonizes in major."""
    if scale == "CHROMATIC":
        scale = "MAJOR"
    intervals = SCALE_INTERVALS.get(scale, SCALE_INTERVALS["MAJOR"])
    pcs = {(int(root) + i) % 12 for i in intervals}
    return np.array([m for m in range(-24, 152) if m % 12 in pcs], dtype=np.float64)


def diatonic_shift(pitch, steps, scale="MAJOR", root=0):
    """Move (fractional) MIDI pitches by ``steps`` degrees of the scale.

    Each pitch is taken to its nearest scale note, moved along the scale, and
    keeps its fractional part, so glides and vibrato survive the shift.
    """
    notes = _scale_notes(scale, root)
    p = np.asarray(pitch, dtype=np.float64)
    base = np.round(p)
    index = np.searchsorted(notes, base)
    index = np.clip(index, 1, len(notes) - 1)
    below, above = notes[index - 1], notes[index]
    index = np.where(np.abs(base - below) <= np.abs(above - base), index - 1, index)
    moved = notes[np.clip(index + int(steps), 0, len(notes) - 1)]
    return moved + (p - base)


def harmony_pitches(pitch, harmony, scale="MAJOR", root=0, changes=(), times=0.0):
    """Pitch curves of the voices that ``harmony`` adds to ``pitch``. With key
    ``changes`` each value is harmonized in the key heard at its time (``times``)."""
    out = []
    for step in HARMONY_STEPS.get(harmony, ()):
        if isinstance(step, tuple):
            out.append(np.asarray(pitch, dtype=np.float64) + step[1])
        else:
            out.append(shift_in_time(pitch, times, step, scale, root, changes))
    return out


def _fast_lengths(limit=1 << 27):
    """Every length up to ``limit`` with only 2, 3, 5 and 7 as prime factors, sorted."""
    out = [1]
    for prime in (2, 3, 5, 7):
        out = [n * prime ** k for n in out for k in range(64) if n * prime ** k <= limit]
    return np.array(sorted(set(out)), dtype=np.int64)


_FAST = []


def fast_length(n):
    """The smallest length >= ``n`` that NumPy's FFT does quickly (only 2, 3, 5 and 7 as
    prime factors). A note lasts any number of samples, and an FFT of a length with a
    large prime factor is several times slower: the filters of the synths pad to this."""
    if not _FAST:
        _FAST.append(_fast_lengths())
    table = _FAST[0]
    n = max(int(n), 1)
    if n > table[-1]:
        return n
    return int(table[np.searchsorted(table, n)])
