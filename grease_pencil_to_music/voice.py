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
import collections
import concurrent.futures
import contextlib
import gzip
import hashlib
import json
import math
import os
import pathlib
import re
import struct
import threading
from dataclasses import dataclass

import numpy as np

from . import italian, music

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

    def __init__(self, path=WASM, compiled=None):
        import wasmtime
        if compiled is None:
            wasm_engine = wasmtime.Engine()
            compiled = (wasm_engine, wasmtime.Module.from_file(wasm_engine, str(path)))
        self._compiled = compiled
        self._engine, module = compiled
        self._store = wasmtime.Store(self._engine)
        if module.imports:
            raise ChimeraError("chimera.wasm must not have imports")
        self._exports = wasmtime.Instance(self._store, module, []).exports(self._store)
        self._memory = self._exports["memory"]
        if self._fn("chimera_layout_version") != LAYOUT_VERSION:
            raise ChimeraError("chimera.wasm: unknown record layout")
        self.dictionary = False

    def sibling(self):
        """Another instance of the same module (compiled once): its own memory and voices,
        so two threads can sing at the same time."""
        return Engine(compiled=self._compiled)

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

    def render(self, plans, seconds, sample_rate, female=0.0, child=0.0, start=0.0):
        """Sing ``plans`` (lists of gestures, times in seconds) on one voice: ``seconds`` of
        mono float32 audio at ``sample_rate``, from the time ``start`` of the plans."""
        handle = self._fn("engine_new", float(sample_rate))
        try:
            if female or child:
                self._fn("engine_set_body", handle, float(female), float(child))
            records = self._fn("engine_records", handle)
            for gestures in plans:
                for begin in range(0, len(gestures), MAX_SCHEDULE):
                    part = gestures[begin:begin + MAX_SCHEDULE]
                    self._memory.write(self._store, encode_gestures(part), records)
                    self._fn("engine_schedule", handle, len(part), -float(start), 0)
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


_spares = []  # more instances of the engine, for singing several phrases at once
_spares_lock = threading.Lock()


@contextlib.contextmanager
def _borrowed():
    """An instance of the engine for one thread alone (made from the shared one once)."""
    with _spares_lock:
        eng = _spares.pop() if _spares else None
    if eng is None:
        eng = engine().sibling()
    try:
        yield eng
    finally:
        with _spares_lock:
            _spares.append(eng)


def shutdown():
    """Let the wasm instances go now (add-on disabled), not when Python is torn down."""
    global _engine, _engine_error
    with _lock:
        _engine, _engine_error = None, None
    with _spares_lock:
        _spares.clear()
        pools = list(_pool)
        _pool.clear()
    for pool in pools:
        pool.shutdown(wait=False, cancel_futures=True)
    _takes.clear()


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


PRE_ROLL = 0.25  # s of rest before a take's first gesture (the throat starts from rest)
WORKERS = min(4, max(1, (os.cpu_count() or 2) - 1))  # takes sung at the same time
# Samples of takes kept (about 184 MB): 240 s were less than the Voce of two large
# compositions (8 layers of 30 s), so a change sang everything again.
TAKES_MAX = ENGINE_RATE * 960
_takes = collections.OrderedDict()  # key -> float32 audio at ENGINE_RATE (least recent first)
_takes_size = [0]


def takes(plans, seconds):
    """The phrases grouped in takes: ``[(start, stop, [plan index])]`` in seconds. Between two
    takes the voice is at rest (it is silent, -100 dB, a moment after a phrase ends), so
    each take is sung on its own: the silence in between costs nothing and a stroke drawn
    or moved sings its take again, not the whole layer."""
    spans = sorted((min(g["t0"] for g in plan) - PRE_ROLL, max(g["t1"] for g in plan) + TAIL,
                    index) for index, plan in enumerate(plans) if plan)
    out = []
    for start, stop, index in spans:
        stop = min(stop, seconds)
        if out and start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], stop)
            out[-1][2].append(index)
        elif start < seconds:
            out.append([max(start, 0.0), stop, [index]])
    return [tuple(take) for take in out]


def _shifted(plans, start):
    return [[dict(g, t0=g["t0"] - start, t1=g["t1"] - start) for g in plan] for plan in plans]


def _sing_take(plans, seconds, female, child, sample_rate=ENGINE_RATE):
    """One take, its times from 0, at ``sample_rate``: cached by what it sings, not by
    where (a phrase moved in time is not sung again, nor resampled)."""
    digest = hashlib.blake2b(digest_size=16)
    for plan in plans:
        digest.update(encode_gestures(plan))
    key = (digest.hexdigest(), round(seconds, 6), float(female), float(child), sample_rate)
    with _spares_lock:
        found = _takes.get(key)
        if found is not None:
            _takes.move_to_end(key)
            return found
    with _borrowed() as eng:
        audio = eng.render(plans, _take_seconds(seconds, sample_rate), ENGINE_RATE, female,
                           child)
    if sample_rate != ENGINE_RATE:
        # Each take alone: it starts and ends at rest, and a short FFT is much cheaper
        # than one over the whole layer (which also had to be done again for every change).
        audio = _resample(audio, ENGINE_RATE, sample_rate)
    with _spares_lock:
        _takes[key] = audio
        _takes_size[0] += len(audio)
        while _takes_size[0] > TAKES_MAX and len(_takes) > 1:
            _takes_size[0] -= len(_takes.popitem(last=False)[1])
    return audio


def _take_seconds(seconds, sample_rate):
    """``seconds``, a little longer (the voice is at rest by then) so that the take and
    its resampling to ``sample_rate`` both have a fast FFT length: an FFT as long as a
    take with a large prime factor took longer than singing it."""
    if sample_rate == ENGINE_RATE:
        return seconds
    common = math.gcd(ENGINE_RATE, int(sample_rate))
    step_in, step_out = ENGINE_RATE // common, int(sample_rate) // common
    m = max(1, math.ceil(round(seconds * ENGINE_RATE) / step_in))
    for _ in range(4096):
        if music.fast_length(m * step_in) == m * step_in \
                and music.fast_length(m * step_out) == m * step_out:
            return m * step_in / ENGINE_RATE
        m += 1
    return seconds


_pool = []  # the threads that sing the takes, shared by every layer singing at once


def _take_pool():
    """WORKERS threads for the takes, whoever asks (several layers can sing at the same
    time: they share these threads, so there are never more than WORKERS wasm voices)."""
    with _spares_lock:
        if not _pool:
            _pool.append(concurrent.futures.ThreadPoolExecutor(WORKERS, "Doodle Music take"))
        return _pool[0]


def render(plans, end, settings, sample_rate):
    """The voice of ``plans`` as mono float32 at ``sample_rate``; sample 0 is the start of the
    composition (the LEAD before it is returned as ``pre``): ``(pre, audio)``.

    Each take (see :func:`takes`) is sung by its own voice, several at once: the same
    singing as one voice for the whole layer, only the small random variations of the
    throat (the vibrato's jitter, the breath noise) are a different take."""
    seconds = end + TAIL
    engine()  # made once, before the threads
    count = max(0, int(round(seconds * sample_rate)))
    audio = np.zeros(count, dtype=np.float32)
    parts = [(start, _shifted([plans[i] for i in indices], start), stop - start)
             for start, stop, indices in takes(plans, seconds)]
    sing = lambda part: _sing_take(part[1], part[2], settings.female, settings.child,  # noqa
                                   sample_rate)
    if len(parts) > 1 and WORKERS > 1:
        sung = list(_take_pool().map(sing, parts))
    else:
        sung = [sing(part) for part in parts]
    for (start, _plans, _length), take in zip(parts, sung):
        at = int(round(start * sample_rate))
        length = min(len(take), count - at)
        if length > 0:
            audio[at:at + length] += take[:length]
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
    level = np.interp(index, index[known], level[known])
    return moving_average(level, max(1, int(0.03 * sample_rate)))


def moving_average(signal, window):
    """``np.convolve(signal, np.ones(window) / window, mode="same")`` as a running sum:
    the same curve, in a time that does not grow with the window."""
    count = len(signal)
    if window <= 1 or not count:
        return np.asarray(signal, dtype=np.float32)
    total = np.concatenate(([0.0], np.cumsum(signal, dtype=np.float64)))
    half = (window - 1) // 2  # "same" keeps the middle of the full convolution
    upper = np.minimum(np.arange(count) + half + 1, count)
    lower = np.maximum(np.arange(count) + half + 1 - window, 0)
    return ((total[upper] - total[lower]) / window).astype(np.float32)
