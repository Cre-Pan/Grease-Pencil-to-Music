# SPDX-License-Identifier: GPL-3.0-or-later
"""Italian for the Chimera voice: spelling rules to sounds, syllables and phrases.

Chimera (voice.py) has no Italian front end, but it sings and says whatever syllables of IPA
segments it is given (docs/language-front-ends.md in Chimera). This module is that front end,
in pure Python: the regular Italian spelling becomes phonemes, the phonemes syllables, and
the syllables the JSON Chimera reads (``Syllable`` for singing, ``PhraseInput`` for speech).

What it knows: c/g before e and i, ch/gh, gn, gli, sc, qu, the silent h and i (ciao, giallo,
scienza), double consonants, intervocalic s, the semivowels (piano, uomo, mai), accented
vowels (città, perché, però). Stress: the accent mark if written, else the second to last
syllable (words ending in a consonant: the last one). Open and closed e/o are told apart only
when accented (è/é, ò/ó). z is [ts], at the start of a word [dz].

Pure Python: no ``bpy``.
"""

import re
import unicodedata

VOWELS = "aeiou"
ACCENTED = {"à": ("a", "a"), "á": ("a", "a"), "è": ("e", "ɛ"), "é": ("e", "e"),
            "ì": ("i", "i"), "í": ("i", "i"), "ò": ("o", "ɔ"), "ó": ("o", "o"),
            "ù": ("u", "u"), "ú": ("u", "u")}
# Words said without stress of their own (articles, prepositions, clitics, conjunctions).
UNSTRESSED = frozenset(
    "il lo la i gli le l un uno una un' di a da in con su per tra fra del dello della dei "
    "degli delle al allo alla ai agli alle dal dallo dalla dai dagli dalle nel nello nella "
    "nei negli nelle sul sullo sulla sui sugli sulle col e ed o od ma se che mi ti si ci vi "
    "ne me te ce ve non".split())
VOICED = set("bdgvlmnrjw") | {"dʒ", "ɲ", "ʎ", "dz"}
STOPS = {"p", "t", "k"}
STOP_VOT = 0.012  # unaspirated stops, as Chimera's Finnish (no English [tʰ])
SUNG_GEMINATE = 0.155  # s: a double consonant sung as one long onset (Chimera's Finnish)
SPOKEN_GEMINATE = 2.2  # duration multiplier of a spoken double consonant
LIQUIDS = {"l", "r", "ɾ"}
MELISMA = ("-", "~")
PHRASE_PUNCT = ".!?;:"


def _letters(word):
    """``[(letter, accent quality or None, written)]``: accents taken off the vowels."""
    out = []
    for ch in unicodedata.normalize("NFC", word.lower()):
        if ch in ACCENTED:
            base, quality = ACCENTED[ch]
            out.append((base, quality, ch))
        elif ch.isalpha() or ch == "'":
            out.append((ch, None, ch))
    return out


def word_phones(word):
    """The phonemes of one word: ``(phones, stressed_vowel_index_or_None, groups)``.

    ``phones``: list of dicts ``{"ipa", "vowel", "long", "accent", "text"}`` where ``long``
    marks a double consonant and ``text`` the letters it was written with. The stressed
    vowel is only set when the word has an accent mark."""
    letters = _letters(word)
    n = len(letters)
    phones = []
    stressed = None
    i = 0

    def at(k):
        return letters[k][0] if 0 <= k < n else ""

    def front(k):  # e or i next
        return at(k) in ("e", "i")

    def vowel(k):  # a vowel there (past the end of the word there is none: "" is in VOWELS)
        return at(k) != "" and at(k) in VOWELS

    def add(ipa, text, vowel=False, accent=None):
        if not vowel and phones and not phones[-1]["vowel"] and phones[-1]["ipa"] == ipa:
            phones[-1]["long"] = True  # a double consonant
            phones[-1]["text"] += text
            return
        phones.append({"ipa": ipa, "vowel": vowel, "long": False, "accent": accent,
                       "text": text})

    while i < n:
        ch, quality, written = letters[i]
        nxt = at(i + 1)
        if ch == "'":
            i += 1
            continue
        if ch in VOWELS:
            if quality is not None:
                stressed = len([p for p in phones if p["vowel"]])
                add(quality, written, vowel=True, accent=quality)
            else:
                add(ch, written, vowel=True)
            i += 1
            continue
        if ch == "h":
            i += 1  # silent
            continue
        if ch == "c":
            if nxt == "c" and front(i + 2):  # "cci": [ttʃ]
                add("tʃ", "c")
                i += 1
                continue
            if nxt == "h":
                add("k", "ch")
                i += 2
                continue
            if front(i + 1):
                add("tʃ", "c")
                # "ci" + vowel: the i only softens the c (ciao, cielo)
                if at(i + 1) == "i" and vowel(i + 2) and letters[i + 1][1] is None:
                    phones[-1]["text"] += "i"
                    i += 2
                else:
                    i += 1
                continue
            add("k", "c")
            i += 1
            continue
        if ch == "g":
            if nxt == "g" and front(i + 2):  # "ggi": [ddʒ]
                add("dʒ", "g")
                i += 1
                continue
            if nxt == "h":
                add("g", "gh")
                i += 2
                continue
            if nxt == "n":  # [ɲ], always long between vowels
                add("ɲ", "gn")
                if phones and i > 0:
                    phones[-1]["long"] = True
                i += 2
                continue
            if nxt == "l" and at(i + 2) == "i":  # "gli": [ʎ]
                add("ʎ", "gl")
                if i > 0:
                    phones[-1]["long"] = True
                if vowel(i + 3) and letters[i + 2][1] is None:
                    phones[-1]["text"] += "i"
                    i += 3
                else:
                    i += 2  # "gli" alone: the i is the vowel
                continue
            if front(i + 1):
                add("dʒ", "g")
                if at(i + 1) == "i" and vowel(i + 2) and letters[i + 1][1] is None:
                    phones[-1]["text"] += "i"
                    i += 2
                else:
                    i += 1
                continue
            add("g", "g")
            i += 1
            continue
        if ch == "s" and nxt == "c" and front(i + 2):  # "sce", "sci": [ʃ]
            add("ʃ", "sc")
            if i > 0:
                phones[-1]["long"] = True
            if at(i + 2) == "i" and vowel(i + 3) and letters[i + 2][1] is None:
                phones[-1]["text"] += "i"
                i += 3
            else:
                i += 2
            continue
        if ch == "q":
            add("k", "q")
            i += 1
            continue
        if ch == "s":
            between = i > 0 and vowel(i - 1) and vowel(i + 1)
            add("z" if between or nxt in VOICED else "s", "s")
            i += 1
            continue
        if ch == "z":
            add("dz" if i == 0 else "ts", "z")
            i += 1
            continue
        if ch == "x":
            add("k", "x")
            add("s", "")
            i += 1
            continue
        if ch == "r":
            # Rolled: a single r is a tap in speech, but Chimera's tap is heard as t or d
            # (campanaro → "campanato"); its trill is heard as r, sung and said (0.0.60).
            add("r", "r")
            i += 1
            continue
        simple = {"b": "b", "d": "d", "f": "f", "k": "k", "l": "l", "m": "m", "n": "n",
                  "p": "p", "t": "t", "v": "v", "j": "j", "w": "w", "y": "i"}
        if ch in simple:
            add(simple[ch], ch, vowel=ch == "y")
        i += 1
    _semivowels(phones)
    _assimilate_nasals(phones)
    return phones, stressed


NASAL_PLACE = {"k": "ŋ", "g": "ŋ", "p": "m", "b": "m", "m": "m", "f": "ɱ", "v": "ɱ"}


def _assimilate_nasals(phones):
    """n takes the place of the consonant after it: anche [ŋk], campo/un po' [mp],
    inverno [ɱv] (0.0.60)."""
    for k in range(len(phones) - 1):
        if phones[k]["ipa"] == "n" and not phones[k]["long"]:
            phones[k]["ipa"] = NASAL_PLACE.get(phones[k + 1]["ipa"], "n")


def _semivowels(phones):
    """Unstressed i and u next to another vowel become [j] and [w] (piano, uomo, mai)."""
    for k, p in enumerate(phones):
        if not p["vowel"] or p["accent"] is not None or p["ipa"] not in ("i", "u"):
            continue
        before = phones[k - 1] if k > 0 else None
        after = phones[k + 1] if k + 1 < len(phones) else None
        if after is not None and after["vowel"]:
            # before a vowel: an onset glide (pia-no, uo-mo, qua-dro)
            p["ipa"] = "j" if p["ipa"] == "i" else "w"
            p["vowel"] = False
        elif before is not None and before["vowel"] and before["ipa"] not in ("i", "u") \
                and (after is None or not after["vowel"]):
            # after a vowel, closing it: a coda glide (mai, poi, auto)
            p["ipa"] = "j" if p["ipa"] == "i" else "w"
            p["vowel"] = False
            p["coda_glide"] = True


def _valid_onset(cluster):
    """Whether consonants can all start a syllable (Italian: s + anything, stop or f +
    l/r, a glide after any of these)."""
    ipas = [c["ipa"] for c in cluster if c["ipa"] not in ("j", "w")]
    if not ipas:
        return True
    if len(ipas) == 1:
        return True
    if ipas[0] in ("s", "z"):
        return _valid_onset([{"ipa": x} for x in ipas[1:]])
    return len(ipas) == 2 and ipas[0] in ("p", "b", "t", "d", "k", "g", "f", "v") \
        and ipas[1] in LIQUIDS


def syllabify(phones):
    """Split phonemes into syllables: ``[(onset, nucleus, coda)]`` of phone dicts."""
    nuclei = [k for k, p in enumerate(phones) if p["vowel"]]
    if not nuclei:
        return []
    syllables = []
    start = 0
    for index, v in enumerate(nuclei):
        onset = phones[start:v]
        if index + 1 < len(nuclei):
            between = phones[v + 1:nuclei[index + 1]]
            glides = [p for p in between if p.get("coda_glide")]
            rest = [p for p in between if not p.get("coda_glide")]
            # a double consonant closes this syllable and opens the next (pas-ta, gat-to):
            # here it stays whole in the next onset, sung long
            split = 0
            while split < len(rest) and not _valid_onset(rest[split:]):
                split += 1
            coda = glides + rest[:split]
            start = v + 1 + len(glides) + split
        else:
            coda = phones[v + 1:]
        syllables.append((onset, phones[v], coda))
    return syllables


def _stress(syllables, stressed, word):
    """Index of the stressed syllable (None: an unstressed little word)."""
    if stressed is not None:
        return stressed
    if word in UNSTRESSED:
        return None
    if len(syllables) == 1:
        return 0
    if syllables[-1][2] and not syllables[-1][2][-1].get("coda_glide"):
        return len(syllables) - 1  # ends in a consonant: tram, sport, autobus → last
    return len(syllables) - 2


DENTAL = {"t": "t̪"}  # Italian t is dental: heard better than the alveolar [t] (0.0.60)


def _consonant(phone, sung, first_onset):
    seg = {"ipa": DENTAL.get(phone["ipa"], phone["ipa"])}
    if phone["ipa"] in STOPS:
        seg.update(aspirated=True, vot=STOP_VOT, shortRamp=True)
    if phone["long"] and first_onset:
        if sung:
            seg["dur"] = SUNG_GEMINATE
        else:
            seg["length"] = SPOKEN_GEMINATE
    return seg


def _vowel(phone, stress):
    return {"ipa": phone["ipa"], "stress": stress}


def _words(text):
    """``[(word, phrase_end, melisma)]`` of a line: melisma marks are their own items."""
    out = []
    # A hyphen inside a word only marks its syllables (can-ta-re): the word is read whole.
    text = re.sub(r"(?<=\w)[-~](?=\w)", "", text)
    for token in re.findall(r"[\w'’]+|[-~]|[" + re.escape(PHRASE_PUNCT + ",") + "]", text):
        if token in MELISMA:
            out.append((token, False, True))
        elif token in PHRASE_PUNCT or token == ",":
            if out:
                word, _end, melisma = out[-1]
                out[-1] = (word, True, melisma)
        else:
            out.append((token.replace("’", "'"), False, False))
    return out


def _split_elision(word):
    """``l'amore`` → ``["l'", "amore"]`` (the article is sung with the next vowel)."""
    if "'" in word.strip("'"):
        head, tail = word.split("'", 1)
        return [head, tail]
    return [word]


def syllables(text):
    """Italian lyrics → Chimera ``Syllable`` dicts, one per sung note.

    ``-`` or ``~`` alone after a word carries its vowel onto another note (a melisma)."""
    out = []
    pending = []  # consonants of an elided word (l', d') waiting for the next vowel
    for word, phrase_end, melisma in _words(text):
        if melisma:
            if out:
                last = out[-1]
                out.append({"text": "~", "onset": [], "nucleus": dict(last["nucleus"]),
                            "coda": [], "melisma": True, "wordEnd": True,
                            "phraseEnd": phrase_end})
            continue
        for part in _split_elision(word):
            phones, stressed = word_phones(part)
            syls = syllabify(phones)
            if not syls:  # l', d': no vowel of its own
                pending.extend(p for p in phones if not p["vowel"])
                continue
            stress_at = _stress(syls, stressed, part.lower())
            for k, (onset, nucleus, coda) in enumerate(syls):
                onset = pending + list(onset)
                pending = []
                text_of = "".join(p["text"] for p in onset) + nucleus["text"] + \
                    "".join(p["text"] for p in coda)
                out.append({
                    "text": text_of,
                    "onset": [_consonant(p, True, i == 0 and k > 0)
                              for i, p in enumerate(onset)],
                    "nucleus": _vowel(nucleus, 1 if k == stress_at else 0),
                    "coda": [_consonant(p, True, False) for p in coda],
                    "wordEnd": k == len(syls) - 1,
                    "phraseEnd": False,
                })
        if phrase_end and out:
            out[-1]["phraseEnd"] = True
    return out


def phrases(text):
    """Italian text → Chimera ``PhraseInput`` dicts (speech), one per sentence or clause."""
    result = []
    for chunk in re.split(r"([.!?;:,]+)", text):
        if not chunk.strip() or re.fullmatch(r"[.!?;:,]+", chunk):
            if result and chunk.strip():
                if "?" in chunk:
                    result[-1]["intonation"] = "question"
                if "," in chunk and not any(c in chunk for c in ".!?;:"):
                    result[-1]["pause"] = 0.15
            continue
        segments, words = [], []
        pending = []
        for word, _end, melisma in _words(chunk):
            if melisma:
                continue
            for part in _split_elision(word):
                phones, stressed = word_phones(part)
                syls = syllabify(phones)
                if not syls:
                    pending.extend(p for p in phones if not p["vowel"])
                    continue
                words.append(part)
                stress_at = _stress(syls, stressed, part.lower())
                for k, (onset, nucleus, coda) in enumerate(syls):
                    for i, p in enumerate(pending + list(onset)):
                        segments.append(_consonant(p, False, i == 0 and k > 0))
                    pending = []
                    segments.append(_vowel(nucleus, 1 if k == stress_at else 0))
                    for p in coda:
                        segments.append(_consonant(p, False, False))
                if segments:
                    segments[-1]["wordEnd"] = True
        if segments:
            result.append({"segments": segments, "intonation": "statement", "pause": 0.3,
                           "text": chunk.strip()})
    return result
