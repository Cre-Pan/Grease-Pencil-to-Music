# SPDX-License-Identifier: GPL-3.0-or-later
"""The Bit composition: a rhythm board of horizontal lanes, one percussion each.

A stroke plays the drum of the lane it lies in; where it is inside the lane does
not change the sound. Lane 0 is the bottom one. Pure Python (no ``bpy``): the
settings only need ``kind``, ``lanes``, ``lane_drums`` (items with ``drum``) and
``row_height``.
"""

from dataclasses import replace

import numpy as np

from . import synth

NOTES, BEAT = "NOTES", "BEAT"
KIND_ITEMS = (
    (NOTES, "Note", "Tavola con la tastiera: l'altezza del tratto è la nota"),
    (BEAT, "Ritmica", "Tavola del ritmo: una percussione per corsia"),
)

# Figma "Composizione Bit": 8 lanes in the 630 px of the window (3 octaves of the
# note board), so one lane is 630 / 8 = 78.75 design px = 4.5 rows of 17.5 px.
LANE_ROWS = 4.5
MIN_LANES, MAX_LANES, DEFAULT_LANES = 1, 16, 8
# From the bottom up, like a drum machine read from the floor.
DEFAULT_DRUMS = ("KICK", "SNARE", "CLAP", "TOM", "RIM", "HIHAT", "OPENHAT", "CRASH",
                 "SHAKER", "COWBELL", "DRUM")
EMPTY = "NONE"  # a lane with no percussion yet ("Vuota"): its strokes are silent
EMPTY_LABEL = "Vuota"
NEUTRAL_PITCH = 60  # the drums sound as designed (no retuning by the row)
LANE_PITCH = {"TOM": 57,  # a mid tom
              # tuned percussions: a note in the middle of what was recorded
              "S_GLOCK": 84, "S_XYLO": 76, "S_TUBULAR": 67, "S_KALIMBA": 67,
              "S_HANDCHIMES": 72, "S_BALAFON": 72, "S_MBIRA": 66, "S_TIMPANI": 48}


def percussions():
    """What a lane can play, in menu order: every percussion (acoustic, jazz brushes,
    electronic, drums, cymbals...) and the tuned ones (marimba, xylophone...)."""
    from . import families
    return [synth.get_instrument(ident) for _family, idents in families.rhythm_idents()
            for ident in idents]


def can_play(ident):
    return any(inst.ident == ident for inst in percussions())


def drum_items():
    """The choices of a lane: empty first, then every percussion under the title of its
    group (an item with no identifier is a column heading in Blender's menus)."""
    from . import families
    items = [(EMPTY, EMPTY_LABEL, "Corsia vuota: i tratti qui non suonano")]
    for family, idents in families.rhythm_idents():
        items.append(("", family.title, ""))
        items += [(ident, synth.get_instrument(ident).label,
                   synth.get_instrument(ident).description) for ident in idents]
    return items


def is_empty(ident):
    return not ident or ident == EMPTY


def lane_label(ident):
    """The name written on a lane ("Vuota" when it has no percussion)."""
    if is_empty(ident):
        return EMPTY_LABEL
    return synth.get_instrument(ident).label


def first_empty_lane(settings):
    """The empty lane nearest the top (the one read first), or None."""
    drums = lane_drums(settings)
    for lane in reversed(range(len(drums))):
        if is_empty(drums[lane]):
            return lane
    return None


def is_beat(settings):
    return getattr(settings, "kind", NOTES) == BEAT


def lane_height(settings):
    return LANE_ROWS * settings.row_height


def lane_count(settings):
    return max(MIN_LANES, min(MAX_LANES, int(settings.lanes)))


def default_drum(index, used=()):
    """The drum of a new lane: none (the lane starts "Vuota", 0.0.57; the percussions
    come when they are added, one lane each)."""
    return EMPTY


def classic_drum(index, used=()):
    """The drum kit of the Bit compositions up to 0.0.56: the next of
    :data:`DEFAULT_DRUMS` not used yet."""
    for ident in DEFAULT_DRUMS:
        if ident not in used:
            return ident
    return DEFAULT_DRUMS[index % len(DEFAULT_DRUMS)]


def lane_drum(settings, index):
    items = settings.lane_drums
    if 0 <= index < len(items) and items[index].drum:
        return items[index].drum
    return DEFAULT_DRUMS[index % len(DEFAULT_DRUMS)]


def lane_drums(settings):
    return [lane_drum(settings, i) for i in range(lane_count(settings))]


def lane_at(settings, z):
    """Index of the lane at local height ``z`` (None outside the board)."""
    h = lane_height(settings)
    if h <= 0.0 or z < 0.0 or z >= lane_count(settings) * h:
        return None
    return int(z // h)


def lane_pitch(ident):
    """The MIDI pitch a lane plays: fixed, whatever the height of the stroke."""
    return LANE_PITCH.get(ident, NEUTRAL_PITCH)


def stroke_lane(settings, z):
    """The lane of a stroke: where most of it lies (its median height), clamped to
    the board."""
    h = lane_height(settings)
    lane = int(np.floor(float(np.median(z)) / max(h, 1e-9)))
    return max(0, min(lane_count(settings) - 1, lane))


def read_strokes(settings, strokes):
    """The strokes of a Bit composition as the reader of the notes sees them: each one
    takes the drum of its lane and a flat height on the row of that drum's pitch
    (the board spec of a Bit composition starts at MIDI 0, chromatic)."""
    drums = lane_drums(settings)
    h = settings.row_height
    out = []
    for stroke in strokes:
        if not len(stroke.z):
            continue
        ident = drums[stroke_lane(settings, stroke.z)]
        if is_empty(ident):
            continue  # an empty lane plays nothing
        z = np.full(len(stroke.z), (lane_pitch(ident) + 0.5) * h)
        out.append(replace(stroke, z=z, instrument=ident, filled=False, cyclic=False))
    return out
