# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the instruments added in 0.3.0 (new strings, brass, medieval and plucked
instruments, guitars, more percussion), all from CC0 1.0 (public domain) libraries:

    git clone https://github.com/sgossner/VSCO-2-CE                       # vsco
    git clone https://github.com/sgossner/VCSL                            # vcsl
    git clone https://github.com/sfzinstruments/karoryfer.shinyguitar     # shiny
    git clone https://github.com/sfzinstruments/karoryfer.emilyguitar     # emily
    git clone https://github.com/sfzinstruments/cithara-barbarica         # cithara
    git clone https://github.com/sfzinstruments/ganjo                     # ganjo

    python tools/build_more_samples.py --list                            # the folders it reads
    python tools/build_more_samples.py vsco=path vcsl=path shiny=path emily=path \\
        cithara=path ganjo=path [ID,ID,...]                              # -> docs/app/samples/

Same treatment as tools/build_samples.py (one velocity layer, a few notes per octave,
mono MP3, trimmed, levelled, named after the measured MIDI note), plus:

* note names in any case and with flats ("db2", "eb4": the Karoryfer libraries);
* instruments named by drum, not by note (timpani): the pitch is measured;
* layered sections ("Ottoni" section): every note mixes the nearest recording of each
  instrument whose range covers it, retuned to the note.

The zone list of web/app.html (between the SAMPLES markers) gets the new instruments;
then run tools/build_addon_instruments.py for the add-on.
"""

import json
import math
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_samples import (APP, OUT, SR, cut, detect_midi, fresh, load, mp3,  # noqa: E402
                           onset)

NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# id: (source, folder, file pattern (group 1 = note, group 2 = layer), preferred layers,
#      longest seconds, fade seconds, at least this many semitones between two notes)
# Every note is then retuned to its exact pitch (some folk instruments are a little sharp).
SETS = {
    # Strings (VSCO 2 CE)
    "VIOLINS": ("vsco", "Strings/Violin Section/susVib", r"_([A-G]#?\d)_v(\d)\.wav", ("2", "1"), 4.0, 0.3, 3),
    "VIOLIN_TREM": ("vsco", "Strings/Solo Violin/Trem", r"_([A-G]#?\d)_v(\d)_rr1\.wav", ("2", "1"), 4.0, 0.3, 3),
    "VIOLA": ("vsco", "Strings/Viola Section/susvib", r"_([A-G]#?\d)_v(\d)_1\.wav", ("2", "1"), 4.0, 0.3, 3),
    "VIOLA_STAC": ("vsco", "Strings/Viola Section/spic", r"_([A-G]#?\d)_v(\d)_rr1\.wav", ("2", "1"), 1.2, 0.15, 3),
    "VIOLA_PIZZ": ("vsco", "Strings/Viola Section/pizz", r"_([A-G]#?\d)_v(\d)_rr1\.wav", ("2", "1"), 2.0, 0.3, 3),
    "CONTRABASS": ("vsco", "Strings/Solo Contrabass/SusVib", r"_([A-G]#?\d)_v(\d)_rr1\.wav", ("3", "1"), 4.0, 0.3, 3),
    "CONTRABASS_PIZZ": ("vsco", "Strings/Solo Contrabass/Pizz", r"_([A-G]#?\d)_v(\d)_rr1\.wav", ("3", "1"), 2.5, 0.4, 3),
    # Brass (VSCO 2 CE)
    "TRUMPET_MUTE": ("vsco", "Brass/Trumpet/straightM-sus", r"_([A-G]#?\d)_v(\d)_rr1\.wav", ("3", "1"), 4.0, 0.3, 3),
    "TRUMPET_STAC": ("vsco", "Brass/Trumpet/stac", r"_([A-G]#?\d)_v(\d)_rr1\.wav", ("2", "3", "1"), 1.0, 0.15, 3),
    "HORN_MUTE": ("vsco", "Brass/F Horn/mute", r"_([A-G]#?\d)_v(\d)_1\.wav", ("2", "3", "1"), 4.0, 0.3, 3),
    "TROMBONE_STAC": ("vsco", "Brass/Tenor Trombone/stac", r"_([A-G]#?\d)_v(\d)_rr1\.wav", ("3", "2", "4", "1"), 1.0, 0.15, 3),
    # Medieval and early (VCSL)
    "PSALTERY": ("vcsl", "Chordophones/Zithers/Psaltery, Bowed and Plucked/Pluck", r"_([A-G]#?\d)_Main_Pluck_rr(\d)\.wav", ("1", "2", "3"), 4.0, 0.8, 2),
    "PSALTERY_BOW": ("vcsl", "Chordophones/Zithers/Psaltery, Bowed and Plucked/LongBow", r"_([A-G]#?\d)_Main_LongBow_rr(\d)\.wav", ("1", "2"), 5.0, 0.4, 2),
    "RENORGAN": ("vcsl", "Aerophones/Edge-blown Aerophones/Renaissance Organ/8'", r"_Room_([A-G]#?\d)_rr1\.wav", (), 5.0, 0.4, 3),
    "RECORDER_SOP": ("vcsl", "Aerophones/Edge-blown Aerophones/Baroque Soprano Recorder/Sustain", r"_Sus_([A-G]#?\d)_rr1_Main\.wav", (), 4.0, 0.3, 2),
    "RECORDER_TEN": ("vcsl", "Aerophones/Edge-blown Aerophones/Baroque Tenor Recorder/Sustain", r"_Sus_([A-G]#?\d)_rr1_Main\.wav", (), 4.0, 0.3, 2),
    "RECORDER_BASS": ("vcsl", "Aerophones/Edge-blown Aerophones/Baroque Bass Recorder/Sustain", r"_Sus_([A-G]#?\d)_rr1_Main\.wav", (), 4.0, 0.3, 2),
    # Plucked
    "FOLKHARP": ("vcsl", "Chordophones/Composite Chordophones/Folk Harp", r"_Normal_([A-G]#?\d)_v(\d)_RR1\.wav", ("3", "2"), 4.0, 0.8, 3),
    "DULCIMER": ("vcsl", "Chordophones/Composite Chordophones/Strumstick/Finger", r"_Main_([A-G]#?\d)_vl(\d)_rr\d\.wav", ("2", "3", "1"), 4.0, 0.8, 3),
    "DANTRANH": ("vcsl", "Chordophones/Zithers/Dan Tranh/Normal", r"^([A-G]#?\d)_(f|mf|ff)_1\.wav", ("f", "mf", "ff"), 4.0, 0.8, 3),
    "DANTRANH_TREM": ("vcsl", "Chordophones/Zithers/Dan Tranh/Tremolo", r"^([A-G]#?\d)_Trem_1\.wav", (), 4.0, 0.4, 3),
    "GUITAR_AC": ("shiny", "Samples/acoustic", r"^([a-g]b?\d)_vl(\d)_rr1_1\.wav", ("3", "2", "4"), 4.0, 0.8, 4),
    "GUITAR_EL": ("shiny", "Samples/electric", r"^([a-g]b?\d)_vl(\d)_rr1_2\.wav", ("3", "2", "4"), 4.0, 0.8, 4),
    "GUITAR_JAZZ": ("emily", "notes", r"^([a-g]b?\d)_(mf|f|mp)_rr1\.wav", ("mf", "f", "mp"), 4.0, 0.8, 4),
    "LYRE": ("cithara", "Samples/finger", r"cithara_([a-g]b?\d)_finger_rr1\.wav", (), 4.0, 0.8, 2),
    "BANJO": ("ganjo", "Common", r"Banjo_Common - ([A-G]#?\d)\.wav", (), 3.0, 0.6, 3),
    # Tuned percussion (VCSL)
    "HANDCHIMES": ("vcsl", "Idiophones/Struck Idiophones/Hand Chimes", r"sus_([A-G]#?\d)_r01_main\.wav", (), 4.0, 1.2, 3),
    "BALAFON": ("vcsl", "Idiophones/Struck Idiophones/Balafon/Hard Mallet", r"_hardM_([A-G]#?\d)_vl(\d)_rr1_Mid\.wav", ("2", "3", "1"), 2.0, 0.4, 2),
    "MBIRA": ("vcsl", "Idiophones/Plucked Idiophones/Mbira dzaVadzimu Nyamaropa, Zimbabwe, Low B", r"_Main_([A-G]#?\d)_\d+_50_100_rr\d\.wav", (), 3.0, 0.5, 2),
    # named by drum: the pitch is measured
    "TIMPANI": ("vcsl", "Membranophones/Struck Membranophones/Timpani 2/Hit", r"Timpani(\d[A-Z])_hit_v3_rr1_main\.wav", ("detect",), 3.5, 1.0, 2),
}
# Notes left out (MIDI range kept): a string of the lyre and a key of the mbira are out of
# tune, a timpano measured too high
RANGE = {"LYRE": (0, 81), "MBIRA": (49, 127), "TIMPANI": (38, 64)}
# Sections: each note mixes the instruments that reach it (source, folder, pattern,
# layers, lowest, highest MIDI note of the instrument, weight)
LAYERED = {
    "BRASS_ENS": ([("vsco", "Brass/Trumpet/susvib", r"_([A-G]#?\d)_v(\d)_rr1\.wav", ("2", "1"), 58, 84, 0.8),
                   ("vsco", "Brass/F Horn/sus", r"_([A-G]#?\d)_v(\d)_1\.wav", ("3", "2", "1"), 41, 77, 1.0),
                   ("vsco", "Brass/Tenor Trombone/sus", r"_([A-G]#?\d)_v(\d)_1\.wav", ("3", "2", "1"), 36, 65, 0.9),
                   ("vsco", "Brass/Tuba/sus", r"_([A-G]#?\d)_v(\d)_rr1_Mid\.wav", ("3", "2", "1"), 26, 50, 0.8)],
                  range(36, 85, 3), 4.0, 0.3),
}
# Hits: one recording each (source, file, longest seconds, fade seconds)
PERC = {
    "CLAPS": ("vcsl", "Idiophones/Struck Idiophones/Claps/Clap_rr1.wav", 0.8, 0.2),
    "WOODBLOCK": ("vcsl", "Idiophones/Struck Idiophones/Woodblock/wood_click_f_rr1.wav", 0.5, 0.1),
    "SLAPSTICK": ("vcsl", "Idiophones/Struck Idiophones/Slapstick/slapstick_rr1.wav", 0.8, 0.2),
    "VIBRASLAP": ("vcsl", "Idiophones/Struck Idiophones/Vibraslap/Legacy/vibraslap_rr1.wav", 2.0, 0.4),
    "FLEXATONE": ("vcsl", "Idiophones/Struck Idiophones/Flexatone/flexatone_long.wav", 3.0, 0.5),
    "FINGERCYMB": ("vcsl", "Idiophones/Struck Idiophones/Finger Cymbals/Fing_Cymb.wav", 3.0, 0.8),
    "MARKTREE": ("vcsl", "Idiophones/Struck Idiophones/Mark Trees/Legacy/windchimes_asc1.wav", 3.5, 1.0),
    "COWBELL_AC": ("vcsl", "Idiophones/Struck Idiophones/Cowbells/Cowbell1_Normal_v3_rr1_Mid.wav", 1.0, 0.25),
    "ROPESNARE": ("vcsl", "Membranophones/Struck Membranophones/Snare Drum, Rope Tension/Hi/RopeSnare_hi_sn_Main_vl3_rr1.wav", 1.2, 0.3),
    "OCEAN": ("vcsl", "Membranophones/Other Membranophones/Ocean Drum/OceanDrum_Sus_1_Mid.wav", 4.0, 0.8),
}
LICENSE = (
    "Samples from VS Chamber Orchestra: Community Edition (https://github.com/sgossner/VSCO-2-CE),\n"
    "recorded by Sam Gossner and Simon Dalzell (upright piano: Simon Dalzell, Ivy Audio),\n"
    "and from the Versilian Community Sample Library (https://github.com/sgossner/VCSL),\n"
    "Versilian Studios. Guitars from Karoryfer Samples' Shinyguitar and Emilyguitar\n"
    "(https://github.com/sfzinstruments/karoryfer.shinyguitar, .../karoryfer.emilyguitar),\n"
    "the medieval lyre from Cithara Barbarica (https://github.com/sfzinstruments/cithara-barbarica)\n"
    "and the guitar banjo from ganjo by itsclipping (https://github.com/sfzinstruments/ganjo).\n"
    "All released under CC0 1.0 Universal (public domain). Converted to mono MP3 by\n"
    "tools/build_samples.py and tools/build_more_samples.py.\n")


def name_midi(name):
    """MIDI note of "C#4", "db2", "Eb3"... (the library's own octave numbers)."""
    m = re.fullmatch(r"([A-Ga-g])([#b]?)(-?\d)", name)
    semis = NOTE[m.group(1).upper()] + {"#": 1, "b": -1, "": 0}[m.group(2)]
    return 12 * (int(m.group(3)) + 1) + semis


def files(root, folder, pattern, layers):
    """{named MIDI note (or drum name): file} with the preferred layer of each note."""
    picked = {}
    for f in sorted((root / folder).glob("*.wav")):
        m = re.search(pattern, f.name)
        if not m:
            continue
        detect = layers == ("detect",)
        key = m.group(1) if detect else name_midi(m.group(1))
        layer = m.group(2) if not detect and m.lastindex and m.lastindex >= 2 else ""
        if layers and not detect and layer not in layers:
            continue
        rank = layers.index(layer) if layers and not detect else 0
        if key not in picked or rank < picked[key][0]:
            picked[key] = (rank, f)
    return {k: f for k, (_, f) in picked.items()}


def measured(root, folder, pattern, layers):
    """[(MIDI note, sound)] of a set: the names shifted by whole octaves to the measured
    pitches (the libraries number octaves differently), or measured (drums)."""
    sounds = []
    for key, f in sorted(files(root, folder, pattern, layers).items()):
        x = load(f)
        x = x[onset(x):]
        sounds.append((key, x, detect_midi(x), f.name))
    if layers == ("detect",):
        out = {}
        for _key, x, _heard, _name in sounds:
            heard = timpani_midi(x)
            if heard is not None:
                note = int(round(heard))
                old = out.get(note)
                if old is None or abs(heard - note) < old[0]:
                    out[note] = (abs(heard - note), retune(x, note - heard))
        return sorted((note, x) for note, (_err, x) in out.items())
    gaps = [12 * round((heard - named) / 12) for named, _, heard, _ in sounds]
    shift = max(set(gaps), key=gaps.count) if gaps else 0
    out = []
    for named, x, heard, fname in sounds:
        midi = named + shift
        if abs(midi - heard) > 0.6:
            print(f"  {fname}: {midi}, measured {heard:.2f} (pitch detection disagrees)")
        out.append((midi, x))
    return out


def timpani_midi(x):
    """Pitch of a timpano: its principal mode, the strongest partial between 60 and 400 Hz
    once the stroke has gone, unless a strong partial sits a fifth below it (then the
    strongest one is the second mode, at 1.5 times the principal). None when unclear."""
    seg = x[int(0.15 * SR):int(1.4 * SR)]
    n = len(seg)
    spec = np.abs(np.fft.rfft(seg * np.hanning(n), 4 * n))
    freqs = np.fft.rfftfreq(4 * n, 1 / SR)
    spec = np.where((freqs > 60) & (freqs < 400), spec, 0.0)
    top = int(np.argmax(spec))
    midi = 69 + 12 * math.log2(freqs[top] / 440)
    below = (freqs > freqs[top] / 1.55) & (freqs < freqs[top] / 1.43)
    if np.max(spec[below], initial=0.0) > 0.3 * spec[top]:
        return None
    return midi


def fine_offset(x, midi):
    """Semitones by which ``x`` is off ``midi``: the strongest of its first partials
    measured within 0.7 semitone of where it should be."""
    seg = x[int(0.1 * SR):int(0.1 * SR) + 32768]
    n = len(seg)
    if n < 4096:
        return 0.0
    spec = np.abs(np.fft.rfft(seg * np.hanning(n), 4 * n))
    freqs = np.fft.rfftfreq(4 * n, 1 / SR)
    best = (0.0, 0.0)
    for k in (1, 2, 3):
        f0 = 440 * 2 ** ((midi - 69) / 12) * k
        near = (freqs > f0 * 2 ** (-0.7 / 12)) & (freqs < f0 * 2 ** (0.7 / 12))
        if not near.any():
            continue
        i = int(np.argmax(np.where(near, spec, 0.0)))
        best = max(best, (float(spec[i]), 12 * math.log2(freqs[i] / f0)))
    return best[1]


def in_tune(midi, x):
    off = fine_offset(x, midi)
    return retune(x, -off) if abs(off) > 0.08 else x


def thin(notes, gap):
    kept = []
    for n in notes:
        if not kept or n[0] - kept[-1][0] >= gap:
            kept.append(n)
    return kept


def retune(x, semitones):
    """``x`` played ``semitones`` higher (resampled)."""
    if abs(semitones) < 1e-3:
        return x
    ratio = 2.0 ** (semitones / 12.0)
    pos = np.arange(0, len(x) - 1, ratio)
    return np.interp(pos, np.arange(len(x)), x).astype(np.float32)


def level(x):
    head = x[: int(SR * 1.5)]
    return x * min(0.16 / (np.sqrt(np.mean(head ** 2)) or 1), 0.95 / (np.max(np.abs(x)) or 1))


def save_notes(ident, notes):
    fresh(ident)
    for midi, x in notes:
        mp3(level(x), OUT / ident / f"{midi}.mp3")
    size = sum(p.stat().st_size for p in (OUT / ident).iterdir())
    print(f"{ident}: {len(notes)} notes {notes[0][0]}-{notes[-1][0]}, {size / 1e6:.2f} MB")
    return [m for m, _ in notes]


def build_layered(roots, spec):
    parts, grid, longest, fade = spec
    sets = []
    for source, folder, pattern, layers, lo, hi, weight in parts:
        sets.append((measured(roots[source], folder, pattern, layers), lo, hi, weight))
    notes = []
    for target in grid:
        mix = None
        for recorded, lo, hi, weight in sets:
            if not lo <= target <= hi or not recorded:
                continue
            midi, x = min(recorded, key=lambda n: abs(n[0] - target))
            if abs(midi - target) > 4:
                continue
            x = retune(x, target - midi)[: int(SR * longest)]
            x = x / (np.sqrt(np.mean(x[: int(SR * 1.5)] ** 2)) or 1) * weight
            if mix is None:
                mix = x.copy()
            else:
                n = max(len(mix), len(x))
                mix = np.pad(mix, (0, n - len(mix))) + np.pad(x, (0, n - len(x)))
        if mix is not None:
            notes.append((target, cut(mix, longest, fade)))
    return notes


def folders():
    """{source: folders the build reads} (``--list``: what to check out)."""
    out = {}
    for source, folder, *_ in SETS.values():
        out.setdefault(source, set()).add(folder)
    for parts, *_ in LAYERED.values():
        for source, folder, *_ in parts:
            out.setdefault(source, set()).add(folder)
    for source, path, *_ in PERC.values():
        out.setdefault(source, set()).add(str(Path(path).parent))
    return {k: sorted(v) for k, v in out.items()}


def main(roots, only=None):
    html = APP.read_text(encoding="utf-8")
    zones = json.loads(re.search(r"const SAMPLE_ZONES = (.*?);\n// SAMPLES:END", html,
                                 flags=re.S).group(1))
    for ident, (source, folder, pattern, layers, longest, fade, gap) in SETS.items():
        if only and ident not in only:
            continue
        lo, hi = RANGE.get(ident, (0, 127))
        notes = [(m, cut(in_tune(m, x), longest, fade))
                 for m, x in measured(roots[source], folder, pattern, layers) if lo <= m <= hi]
        zones[ident] = save_notes(ident, thin(sorted(notes, key=lambda n: n[0]), gap))
    for ident, spec in LAYERED.items():
        if only and ident not in only:
            continue
        zones[ident] = save_notes(ident, build_layered(roots, spec))
    for ident, (source, path, longest, fade) in PERC.items():
        if only and ident not in only:
            continue
        x = load(roots[source] / path)
        x = cut(x[onset(x):], longest, fade)
        fresh(ident)
        mp3(x * (0.9 / (np.max(np.abs(x)) or 1)), OUT / ident / "0.mp3")
        zones[ident] = [0]
        print(f"{ident}: {len(x) / SR:.1f} s")
    (OUT / "LICENSE.txt").write_text(LICENSE, encoding="utf-8")
    html = re.sub(r"const SAMPLE_ZONES = .*?;\n// SAMPLES:END",
                  lambda _m: f"const SAMPLE_ZONES = {json.dumps(zones, separators=(',', ':'))};\n"
                             "// SAMPLES:END", html, flags=re.S)
    APP.write_text(html, encoding="utf-8")


def _args(argv):
    roots, only = {}, None
    for arg in argv:
        if "=" in arg:
            key, path = arg.split("=", 1)
            roots[key] = Path(path)
        else:
            only = set(arg.split(","))
    return roots, only


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if sys.argv[1] == "--list":
        for source, paths in folders().items():
            for folder in paths:
                print(f"{source}\t{folder}")
    else:
        main(*_args(sys.argv[1:]))
