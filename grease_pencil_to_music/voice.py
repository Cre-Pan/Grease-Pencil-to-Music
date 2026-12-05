# SPDX-License-Identifier: GPL-3.0-or-later
"""The Voce instrument: a human voice from Chimera, a physically modelled voice synthesizer.

`Chimera <https://github.com/jamesondh/chimera-vocal-synth>`_ (MIT) simulates the airway
(lungs, vocal folds, throat, mouth and nose) and turns syllables into the movements of the
tongue, lips and jaw that sing or say them. Its engine is Rust compiled to WebAssembly
(``chimera/chimera.wasm``, built by tools/build_chimera.py); the add-on runs that same file
with the ``wasmtime`` wheel, so it sounds the same on every platform and in the web app.

A layer sings (or says) its text: the strokes of the Voce instrument are read as notes like
any other instrument's, one syllable per note from left to right. A voice is one throat, so
the notes of a layer follow one another (one starting cuts the one before it). Notes that
follow closely are one phrase, planned whole: the consonants come before the beat and the
vowels flow into each other.

Pure Python and NumPy: no ``bpy`` (the wasm engine is optional: without ``wasmtime`` the
Voce strokes are sung by the choir synth instead, see synth.py).
"""

import atexit
import gzip
import json
import pathlib
import re
import struct
import threading
from dataclasses import dataclass

import numpy as np

from . import italian

IDENT = "VOICE"  # the instrument (synth.INSTRUMENTS)
FOLDER = pathlib.Path(__file__).resolve().parent / "chimera"
WASM = FOLDER / "chimera.wasm"
DICTIONARY = FOLDER / "cmudict.txt.gz"

ENGINE_RATE = 48000  # Chimera's own output rate (its tests and calibration)
LEAD = 0.6  # s before a phrase's first beat: its consonants and breath come earlier
TAIL = 0.6  # s after a phrase's end: the breath out
PHRASE_GAP = 0.35  # s of silence that separate two phrases
MIN_NOTE = 0.05  # s: a note cut shorter by the next one is dropped
DEFAULT_LYRICS = "la"

MODES = (
    ("SING", "Canto", "Canta il testo: una sillaba per nota, da sinistra a destra"),
    ("SPEAK", "Parlato", "Dice il testo: ogni tratto dice la frase successiva, alla sua "
     "altezza e nella sua durata"),
)
LANGUAGES = (
    ("IT", "Italiano", "Testo letto con le regole dell'italiano (lettore dell'add-on)"),
    ("EN", "Inglese", "Testo letto come inglese (dizionario CMU)"),
    ("TR", "Turco", "Testo letto come turco"),
    ("FI", "Finlandese", "Testo letto come finlandese"),
    ("IPA", "IPA", "Il testo è in alfabeto fonetico (IPA): ˈtʃa.o"),
)
# Korean (Hangul), Japanese (kana), Russian (Cyrillic) and Mandarin (pinyin with tones) are
# recognized by their script whatever the language: Chimera routes them itself.

KEYS = ("jaw", "tbX", "tbY", "ttX", "ttY", "ttCurl", "root", "lipAp", "lipProt", "lipWidth",
        "labiodental", "velum", "larynx", "epilarynx", "ventricular", "lateral", "dorsum",
        "abduction", "closure", "breath", "f0", "vibrato")
RECORD = 272  # bytes of a gesture record (Chimera's wasm layout 1)
LAYOUT_VERSION = 1
MAX_RENDER = 4096
MAX_SCHEDULE = 4000
NAN = float("nan")


@dataclass(frozen=True)
class VoiceSettings:
    """How a layer's voice sings: hashable, part of the render's cache key."""

    text: str = ""
    mode: str = "SING"
    language: str = "IT"
    female: float = 0.0  # 0 = male, 1 = female
    child: float = 0.0  # 0 = adult, 1 = child
    vibrato: float = 35.0  # cents on held notes


class ChimeraError(RuntimeError):
    pass


class Engine:
    """Chimera's wasm module: its JSON calls (planning, text) and its voice (audio)."""

    def __init__(self, path=WASM):
        import wasmtime
        self._engine = wasmtime.Engine()
        self._store = wasmtime.Store(self._engine)
        module = wasmtime.Module.from_file(self._engine, str(path))
        if module.imports:
            raise ChimeraError("chimera.wasm must not have imports")
        self._exports = wasmtime.Instance(self._store, module, []).exports(self._store)
        self._memory = self._exports["memory"]
        if self._fn("chimera_layout_version") != LAYOUT_VERSION:
            raise ChimeraError("chimera.wasm: unknown record layout")
        self.dictionary = False

    def _fn(self, name, *args):
        return self._exports[name](self._store, *args)

    def _read(self, pointer, size):
        return self._memory.read(self._store, pointer, pointer + size)

    def call(self, fn, **args):
        """One of Chimera's JSON calls (crates/chimera-wasm/src/api.rs)."""
        data = json.dumps({"fn": fn, **args}, ensure_ascii=False).encode("utf-8")
        pointer = self._fn("chimera_alloc", len(data))
        try:
            self._memory.write(self._store, data, pointer)
            status = self._fn("chimera_call", pointer, len(data))
        finally:
            self._fn("chimera_free", pointer, len(data))
        result = json.loads(self._read(self._fn("chimera_result_ptr"),
                                       self._fn("chimera_result_len")).decode("utf-8"))
        if status != 0:
            raise ChimeraError(f"{fn}: {result.get('error')}")
        return result

    def load_dictionary(self):
        """The English pronouncing dictionary (letter-to-sound rules until it is loaded)."""
        if not self.dictionary and DICTIONARY.exists():
            with gzip.open(DICTIONARY, "rt", encoding="utf-8") as file:
                self.call("g2pLoad", text=file.read())
            self.dictionary = True

    def render(self, plans, seconds, sample_rate, female=0.0, child=0.0):
        """Sing ``plans`` (lists of gestures, times in seconds from the start) on one voice:
        ``seconds`` of mono float32 audio at ``sample_rate``."""
        handle = self._fn("engine_new", float(sample_rate))
        try:
            if female or child:
                self._fn("engine_set_body", handle, float(female), float(child))
            records = self._fn("engine_records", handle)
            for gestures in plans:
                for begin in range(0, len(gestures), MAX_SCHEDULE):
                    part = gestures[begin:begin + MAX_SCHEDULE]
                    self._memory.write(self._store, encode_gestures(part), records)
                    self._fn("engine_schedule", handle, len(part), 0.0, 0)
            count = max(0, int(round(seconds * sample_rate)))
            out = np.empty(count, dtype=np.float32)
            done = 0
            while done < count:
                n = min(MAX_RENDER, count - done)
                pointer = self._fn("engine_render", handle, n)
                out[done:done + n] = np.frombuffer(self._read(pointer, n * 4), dtype="<f4")
                done += n
            return out
        finally:
            self._fn("engine_free", handle)


def _number(value):
    return NAN if value is None else float(value)


def encode_gestures(gestures):
    """Chimera's binary gesture records (layout 1, little-endian, 272 bytes each)."""
    data = bytearray(RECORD * len(gestures))
    for index, gesture in enumerate(gestures):
        at = index * RECORD
        struct.pack_into("<8d", data, at, gesture["t0"], gesture["t1"], gesture["rampIn"],
                         gesture["rampOut"], gesture["strength"],
                         _number(gesture.get("speed")), _number(gesture.get("releaseHold")),
                         _number(gesture.get("tag")))
        targets = gesture.get("targets") or {}
        struct.pack_into("<22d", data, at + 64, *[_number(targets.get(k)) for k in KEYS])
        label = gesture.get("label")
        if label is None:
            data[at + 240] = 255
        else:
            raw = label.encode("utf-8")[:24]
            while raw:
                try:
                    raw.decode("utf-8")
                    break
                except UnicodeDecodeError:  # cut inside a character
                    raw = raw[:-1]
            data[at + 240] = len(raw)
            data[at + 241:at + 241 + len(raw)] = raw
    return bytes(data)


_engine = None
_engine_error = None
_lock = threading.Lock()  # one wasm instance: one call at a time


def engine():
    """The shared :class:`Engine`, or None when it cannot run (no ``wasmtime``, no wasm).
    Made once, under the lock: the render thread and Blender's thread never make two."""
    global _engine, _engine_error
    if _engine is None and _engine_error is None:
        with _lock:
            if _engine is None and _engine_error is None:
                try:
                    _engine = Engine()
                except Exception as error:  # noqa: BLE001 - the choir synth sings instead
                    _engine_error = error
    return _engine


def shutdown():
    """Let the wasm instance go now (add-on disabled), not when Python is torn down."""
    global _engine, _engine_error
    with _lock:
        _engine, _engine_error = None, None


atexit.register(shutdown)


def available():
    return engine() is not None


def unavailable_reason():
    engine()
    return "" if _engine is not None else str(_engine_error or "")


def problem():
    """Why the voice cannot sing, without starting the engine ("" = it can, or it has not
    been tried yet). For the interface: its panels never start the wasm engine while
    they are drawn."""
    if _engine_error is not None:
        return str(_engine_error) or type(_engine_error).__name__
    if _engine is not None:
        return ""
    import importlib.util
    if importlib.util.find_spec("wasmtime") is None:
        return "wasmtime non installato"
    if not pathlib.Path(WASM).exists():
        return "chimera.wasm mancante"
    return ""


# ------------------------------------------------------------------ text

def _chimera_lang(language):
    return {"TR": "tr", "FI": "fi"}.get(language, "en")


def syllables(text, language="IT"):
    """The text as Chimera's syllables, one per sung note."""
    text = (text or "").strip()
    if not text:
        return []
    if language == "IT":
        return italian.syllables(text)
    eng = engine()
    with _lock:
        if language == "IPA":
            segments = eng.call("tokenizeIpa", text=text)
            return _ipa_syllables(segments)
        if language == "EN":
            eng.load_dictionary()
        return eng.call("lyricsToSyllables", text=text, lang=_chimera_lang(language))


def _ipa_syllables(segments):
    """IPA segments → one syllable per vowel (consonants before a vowel are its onset)."""
    out, onset = [], []
    for seg in segments:
        if _is_vowel(seg["ipa"]):
            out.append({"text": seg["ipa"], "onset": onset, "nucleus": seg, "coda": [],
                        "wordEnd": bool(seg.get("wordEnd")), "phraseEnd": False})
            onset = []
        else:
            onset.append(seg)
            if seg.get("wordEnd") and out:
                out[-1]["coda"].extend(onset)
                out[-1]["wordEnd"] = True
                onset = []
    if onset and out:
        out[-1]["coda"].extend(onset)
    return out


_IPA_VOWELS = set("aeiouyæɑɒɐəɘɛɜɞɤɨɪʉʊʌɔøœɯɵɶʏ")


def _is_vowel(ipa):
    return bool(ipa) and ipa[0] in _IPA_VOWELS


def phrases(text, language="IT"):
    """The text as Chimera's spoken phrases."""
    text = (text or "").strip()
    if not text:
        return []
    if language == "IT":
        return italian.phrases(text)
    eng = engine()
    with _lock:
        if language == "IPA":
            return [{"segments": eng.call("tokenizeIpa", text=part), "intonation": "statement",
                     "pause": 0.3, "text": part.strip()}
                    for part in text.replace("|", "/").split("/") if part.strip()]
        if language == "TR":
            found = eng.call("trPhrases", text=text)
        elif language == "FI":
            found = eng.call("fiPhrases", text=text)
        else:
            eng.load_dictionary()
            found = eng.call("g2pPhrases", text=text)
    return [{"segments": p["segments"], "intonation": p.get("intonation", "statement"),
             "pause": p.get("pause", 0.3), "text": " ".join(p.get("words") or ())}
            for p in found]


def _melisma_of(syllable):
    return {"text": "~", "onset": [], "nucleus": dict(syllable["nucleus"]), "coda": [],
            "melisma": True, "wordEnd": syllable.get("wordEnd", True),
            "phraseEnd": syllable.get("phraseEnd", False)}


# ------------------------------------------------------------------ notes

@dataclass
class SungNote:
    start: float
    end: float
    pitch: float
    velocity: int = 100
    stroke: int = 0  # notes of one stroke after its first one carry its syllable on


def monophonic(notes):
    """One throat: sorted by start, each note cut where the next begins."""
    notes = sorted(notes, key=lambda n: (n.start, -n.pitch))
    out = []
    for index, note in enumerate(notes):
        end = note.end
        if index + 1 < len(notes):
            end = min(end, notes[index + 1].start)
        if end - note.start >= MIN_NOTE:
            out.append(SungNote(note.start, end, note.pitch, note.velocity, note.stroke))
    return out


def group_phrases(notes, gap=PHRASE_GAP):
    """Notes split where they leave ``gap`` seconds of silence; inside a phrase each note
    lasts until the next begins (Chimera sings a phrase as notes back to back)."""
    groups = []
    for note in notes:
        if groups and note.start - groups[-1][-1].end < gap:
            groups[-1][-1].end = note.start
            groups[-1].append(note)
        else:
            groups.append([note])
    return groups


def assign_syllables(notes, syllables_list, fallback):
    """One syllable per note, from left to right. The notes of one stroke after its first
    continue its syllable (a melisma). Notes beyond the text sing ``fallback``."""
    out, index, previous_stroke = [], 0, None
    for note in notes:
        if out and note.stroke == previous_stroke:
            out.append(_melisma_of(out[-1]))
            continue
        previous_stroke = note.stroke
        if index < len(syllables_list):
            out.append(syllables_list[index])
            index += 1
        else:
            out.append(fallback[len(out) % len(fallback)] if fallback else None)
    return out, index


def plan_song(notes, settings, bpm):
    """``(plans, end)``: Chimera's gestures for each phrase of ``notes`` (times in seconds
    from LEAD before the composition's start) and the time the last one ends."""
    eng = engine()
    notes = monophonic(notes)
    if not notes:
        return [], 0.0
    lyrics = syllables(settings.text, settings.language)
    fallback = syllables(DEFAULT_LYRICS, "IT")
    syls, _used = assign_syllables(notes, lyrics, fallback)
    for note, syl in zip(notes, syls):
        note.syl = syl
    beat = 60.0 / max(bpm, 1e-6)
    body = {"female": float(settings.female), "child": float(settings.child)}
    plans, end = [], 0.0
    for group in group_phrases(notes):
        sung = [{"midi": float(n.pitch), "beats": max(n.end - n.start, MIN_NOTE) / beat,
                 "syl": n.syl} for n in group]
        if sung[0]["syl"].get("melisma"):
            sung[0]["syl"] = dict(sung[0]["syl"], melisma=False)
        with _lock:
            plan = eng.call("planSong", notes=sung, options={
                "body": body, "bpm": float(bpm), "t0": group[0].start + LEAD,
                "vibrato": float(settings.vibrato)})
        plans.append(plan["gestures"])
        end = max(end, plan["end"])
    return plans, end


def plan_speech(windows, settings):
    """``(plans, end)`` of speech: each window ``(start, end, pitch)`` says the next phrase
    of the text, from its start, at the pitch of its first note, fitted into its length."""
    eng = engine()
    said = phrases(settings.text, settings.language)
    if not said:
        return [], 0.0
    body = {"female": float(settings.female), "child": float(settings.child)}
    english = settings.language in ("EN", "IPA")
    windows = sorted(windows)
    plans, end = [], 0.0
    for index, (start, stop, pitch) in enumerate(windows):
        if index + 1 < len(windows):
            stop = min(stop, windows[index + 1][0])
        phrase = said[index % len(said)]
        options = {"body": body, "t0": start + LEAD, "f0": 440.0 * 2.0 ** ((pitch - 69) / 12.0),
                   "englishSpeech": english}
        entry = {"segments": phrase["segments"], "intonation": phrase.get("intonation",
                                                                          "statement")}
        with _lock:
            natural = eng.call("planPhrases", phrases=[entry], options=options)
            length = natural["end"] - (start + LEAD)
            wanted = max(stop - start, 0.2)
            rate = min(2.0, max(0.5, length / wanted)) if length > 0 else 1.0
            plan = natural if abs(rate - 1.0) < 0.02 else eng.call(
                "planPhrases", phrases=[entry], options=dict(options, rate=rate))
        plans.append(plan["gestures"])
        end = max(end, plan["end"])
    return plans, end


# ------------------------------------------------------------------ lyrics on the timeline

def syllable_label(syllable):
    """How a sung syllable is written on its block: ``can-`` ``ta-`` ``re`` (a hyphen
    where the word goes on)."""
    text = (syllable.get("text") or "").strip()
    if not text:
        text = (syllable.get("nucleus") or {}).get("ipa", "")
    return text if syllable.get("wordEnd", True) else text + "-"


def _plain_words(text):
    """The words of ``text`` without the engine (languages Chimera reads, when it can't)."""
    return [{"text": word, "wordEnd": True} for word in (text or "").split()
            if word not in MELISMA_MARKS] or []


MELISMA_MARKS = ("-", "~")


def lyric_blocks(notes, windows, settings):
    """The words the voice sings, where it sings them: ``[(start, end, text)]`` in
    seconds, for the timeline (subtitles above the notes).

    Singing: one block per syllable, on the note that sings it (the notes that hold a
    syllable on, a melisma, lengthen its block). Speech: one block per window with the
    phrase it says. Never raises: without the engine the words are split at the spaces."""
    if settings.mode == "SPEAK":
        windows = sorted(windows)
        if not windows:
            return []
        try:
            said = [p.get("text", "") for p in phrases(settings.text, settings.language)]
        except Exception:  # noqa: BLE001 - only the subtitles
            said = []
        if not said:
            said = [part.strip() for part in re.split(r"[.!?;:,]+", settings.text or "")
                    if part.strip()]
        if not said:
            return []
        out = []
        for index, (start, stop, _pitch) in enumerate(windows):
            if index + 1 < len(windows):
                stop = min(stop, windows[index + 1][0])
            if stop > start:
                out.append((float(start), float(stop), said[index % len(said)]))
        return out
    sung = monophonic(notes)
    if not sung:
        return []
    try:
        lyrics = syllables(settings.text, settings.language)
    except Exception:  # noqa: BLE001 - only the subtitles
        lyrics = _plain_words(settings.text)
    syls, _used = assign_syllables(sung, lyrics, italian.syllables(DEFAULT_LYRICS))
    out = []
    for note, syl in zip(sung, syls):
        if syl is None:
            continue
        if syl.get("melisma") and out:
            start, _end, text = out[-1]
            out[-1] = (start, float(note.end), text)
            continue
        out.append((float(note.start), float(note.end), syllable_label(syl)))
    return out


def render(plans, end, settings, sample_rate):
    """The voice of ``plans`` as mono float32 at ``sample_rate``; sample 0 is the start of the
    composition (the LEAD before it is returned as ``pre``): ``(pre, audio)``."""
    eng = engine()
    seconds = end + TAIL
    with _lock:
        audio = eng.render(plans, seconds, ENGINE_RATE, settings.female, settings.child)
    if sample_rate != ENGINE_RATE:
        audio = _resample(audio, ENGINE_RATE, sample_rate)
    lead = int(round(LEAD * sample_rate))
    return audio[:lead], audio[lead:]


def _resample(audio, rate_in, rate_out):
    """Band-limited resampling (FFT): Chimera renders at 48 kHz."""
    if not len(audio):
        return audio
    n_out = int(round(len(audio) * rate_out / rate_in))
    spectrum = np.fft.rfft(audio)
    keep = n_out // 2 + 1
    if keep <= len(spectrum):
        spectrum = spectrum[:keep]
    else:
        spectrum = np.concatenate([spectrum, np.zeros(keep - len(spectrum), spectrum.dtype)])
    return (np.fft.irfft(spectrum, n_out) * (n_out / len(audio))).astype(np.float32)


def velocity_gain(notes, sample_rate, count):
    """A smooth volume curve from the notes' velocities (thickness of the stroke): the voice
    is planned at full breath, the drawing still makes it louder or softer."""
    gain = np.ones(count, dtype=np.float32)
    if not notes:
        return gain
    level = np.full(count, np.nan, dtype=np.float32)
    for note in monophonic(notes):
        a = max(0, int(note.start * sample_rate))
        b = min(count, int(note.end * sample_rate))
        level[a:b] = (0.35 + 0.65 * note.velocity / 127.0)
    known = ~np.isnan(level)
    if not known.any():
        return gain
    index = np.arange(count)
    level = np.interp(index, index[known], level[known]).astype(np.float32)
    window = max(1, int(0.03 * sample_rate))
    kernel = np.ones(window, dtype=np.float32) / window
    return np.convolve(level, kernel, mode="same").astype(np.float32)
