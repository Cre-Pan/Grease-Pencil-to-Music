# SPDX-License-Identifier: GPL-3.0-or-later
"""The Voce instrument: the Italian front end, the notes it sings and Chimera's engine
(through the wasmtime wheel; those tests are skipped without it)."""

import numpy as np
import pytest

from grease_pencil_to_music import interpret, italian, mixer, music, synth, voice

SR = 44100
H = 0.12

needs_engine = pytest.mark.skipif(not voice.available(), reason=voice.unavailable_reason())


def stroke(xs, row, instrument=voice.IDENT, n=60):
    x = np.linspace(xs[0], xs[1], n)
    z = np.full(n, (row + 0.5) * H)
    return interpret.StrokeData(x, z, np.full(n, 0.02), np.ones(n), instrument=instrument,
                                layer="L1")


def spoken(text):
    """Syllables as compact strings: onset + ˈ + nucleus + coda (ː: a long onset)."""
    out = []
    for s in italian.syllables(text):
        long = "ː" if any("dur" in o for o in s["onset"]) else ""
        out.append("".join(o["ipa"] for o in s["onset"]) + long
                   + ("ˈ" if s["nucleus"]["stress"] else "") + s["nucleus"]["ipa"]
                   + "".join(c["ipa"] for c in s["coda"]))
    return " ".join(out)


# --- Italian ----------------------------------------------------------------------

def test_italian_spelling_rules():
    assert spoken("ciao") == "tʃˈa o"
    assert spoken("gatto") == "gˈa t̪ːo"
    assert spoken("famiglia") == "fa mˈi ʎːa"
    assert spoken("gnocchi") == "ɲˈo kːi"
    assert spoken("scienza") == "ʃˈen tsa"
    assert spoken("chiesa") == "kjˈe za"
    assert spoken("piano") == "pjˈa no"
    assert spoken("mai") == "mˈaj"
    # 0.0.60: n takes the place of the next consonant, the r is rolled, the t dental
    assert spoken("anche") == "ˈaŋ ke"
    assert spoken("campo") == "kˈam po"
    assert spoken("inverno") == "iɱ vˈer no"
    assert spoken("panna") == "pˈa nːa"  # a double n stays n
    assert spoken("caro") == "kˈa ro"


def test_italian_keeps_the_last_vowel_of_ci_gi_sci_gli():
    # Past the end of a word there is no vowel: "baci" kept only "ba", "ci" and "gli" were silent
    # and the last s of "autobus" was voiced (0.2.1)
    assert spoken("baci") == "bˈa tʃi"
    assert spoken("ci") == "tʃi"  # a clitic: no stress of its own
    assert spoken("gli") == "ʎi"  # an article: no stress of its own
    assert spoken("sci") == "ʃˈi"
    assert spoken("valigia") == "va lˈi dʒa"  # the i before a vowel still only softens the g
    assert spoken("autobus") == "aw t̪o bˈus"


def test_italian_stress_and_accents():
    assert spoken("perché") == "per kˈe"
    assert spoken("città") == "tʃi t̪ːˈa"
    assert spoken("caffè") == "ka fːˈɛ"
    assert spoken("il gatto") == "il gˈa t̪ːo"  # the article has no stress of its own


def test_italian_melisma_and_phrases():
    syls = italian.syllables("ca - sa, sì!")
    assert [s["text"] for s in syls] == ["ca", "~", "sa", "sì"]
    assert syls[1]["melisma"] and syls[1]["nucleus"]["ipa"] == "a"
    assert syls[2]["phraseEnd"] and syls[3]["phraseEnd"]
    assert spoken("can-ta-re") == spoken("cantare") == "kan t̪ˈa re"
    said = italian.phrases("Ciao, come stai?")
    assert len(said) == 2 and said[1]["intonation"] == "question"
    assert said[0]["segments"][-1]["wordEnd"]


def test_italian_unaspirated_stops():
    syls = italian.syllables("pa")
    assert syls[0]["onset"][0]["vot"] == italian.STOP_VOT


# --- notes ------------------------------------------------------------------------

def test_one_throat_cuts_overlapping_notes():
    notes = [voice.SungNote(0.0, 1.0, 60), voice.SungNote(0.5, 1.5, 64),
             voice.SungNote(0.5, 0.52, 67)]
    out = voice.monophonic(notes)
    assert [(n.start, n.end, n.pitch) for n in out] == [(0.0, 0.5, 60), (0.5, 1.5, 64)]


def test_phrases_and_melismas():
    notes = [voice.SungNote(0.0, 0.4, 60, stroke=0), voice.SungNote(0.5, 1.0, 62, stroke=1),
             voice.SungNote(1.0, 1.4, 64, stroke=1), voice.SungNote(3.0, 3.5, 65, stroke=2)]
    groups = voice.group_phrases(voice.monophonic(notes))
    assert [len(g) for g in groups] == [3, 1]
    assert groups[0][0].end == 0.5  # back to back inside a phrase
    a, b, la = italian.syllables("a bi la")
    syls, used = voice.assign_syllables(voice.monophonic(notes), [a, b], [la])
    assert [s["text"] for s in syls] == ["a", "bi", "~", "la"]
    assert syls[2]["melisma"] and used == 2


def test_voice_has_a_number_of_its_own():
    """New instruments go after it (0.3.0: the later synths): the enum numbers of saved
    files do not move."""
    assert synth.INSTRUMENTS.index(synth.INSTRUMENT_BY_ID[voice.IDENT]) == (
        len(synth.INSTRUMENTS) - len(synth.LATER_SYNTHS) - 1)
    # Its own enum number: the numbers of saved files do not move.
    assert synth.ENUM_NUMBERS[voice.IDENT] == synth.VOICE_ENUM_BASE


# --- engine -----------------------------------------------------------------------

def _pitch(audio, sample_rate, start, length=4096):
    part = audio[int(start * sample_rate):int(start * sample_rate) + length].astype(float)
    part = part - part.mean()
    corr = np.correlate(part, part, "full")[length - 1:]
    lo, hi = int(sample_rate / 1000), int(sample_rate / 70)
    return sample_rate / (lo + int(np.argmax(corr[lo:hi])))


@needs_engine
def test_engine_sings_the_notes():
    settings = voice.VoiceSettings(text="la la", language="IT", female=1.0)
    notes = [voice.SungNote(0.0, 1.0, 69, stroke=0), voice.SungNote(1.0, 2.0, 76, stroke=1)]
    plans, end = voice.plan_song(notes, settings, 120.0)
    pre, audio = voice.render(plans, end, settings, SR)
    assert len(pre) == int(round(voice.LEAD * SR))
    assert np.abs(audio).max() > 0.05
    assert abs(_pitch(audio, SR, 0.5) / 440.0 - 1.0) < 0.04
    assert abs(_pitch(audio, SR, 1.5) / 659.26 - 1.0) < 0.04


def _gesture(t0, t1):
    return {"t0": t0, "t1": t1, "rampIn": 0.05, "rampOut": 0.05, "strength": 1.0,
            "targets": {}, "label": None}


def test_phrases_far_apart_are_separate_takes():
    plans = [[_gesture(1.0, 2.0)], [_gesture(2.2, 3.0)], [_gesture(8.0, 9.0)], []]
    found = voice.takes(plans, 20.0)
    # The first two overlap once the breath out and the rest before are counted.
    assert [indices for _a, _b, indices in found] == [[0, 1], [2]]
    assert found[0][0] == pytest.approx(1.0 - voice.PRE_ROLL)
    assert found[1][1] == pytest.approx(9.0 + voice.TAIL)
    assert voice.takes(plans, 3.0) == [(1.0 - voice.PRE_ROLL, 3.0, [0, 1])]  # never past the end


@needs_engine
def test_takes_are_sung_once_and_follow_the_phrase():
    """Two phrases far apart: silent in between, and a phrase moved in time is the same
    take (not sung again), placed where it now is."""
    settings = voice.VoiceSettings(text="la", language="IT")

    def sing(second):
        notes = [voice.SungNote(0.0, 0.6, 64, stroke=0),
                 voice.SungNote(second, second + 0.6, 64, stroke=1)]
        plans, end = voice.plan_song(notes, settings, 120.0)
        return voice.render(plans, end, settings, SR)[1]

    voice._takes.clear()
    first = sing(4.0)
    assert len(voice._takes) == 2
    assert np.abs(first[int(1.8 * SR):int(3.0 * SR)]).max() < 1e-3  # at rest in between
    moved = sing(5.0)
    assert len(voice._takes) == 2  # the same two takes
    at = lambda audio, t: audio[int(t * SR):int((t + 0.6) * SR)]  # noqa: E731
    assert np.allclose(at(first, 4.0), at(moved, 5.0), atol=1e-4)
    assert np.allclose(first[:SR], moved[:SR], atol=1e-4)


@needs_engine
def test_engine_texts():
    english = voice.syllables("hello world", "EN")
    assert [s["text"].lower() for s in english][:2] == ["hel", "lo"]
    assert voice.syllables("ʃa", "IPA")[0]["onset"][0]["ipa"] == "ʃ"
    assert voice.phrases("Hello there.", "EN")


@needs_engine
def test_mixer_sings_voice_strokes():
    spec = interpret.BoardSpec(time_grid="OFF", length=4.0, bpm=120.0)
    layer = mixer.LayerInput("L1", [stroke((0.0, 0.9), 21), stroke((1.0, 1.9), 24)],
                             voice=voice.VoiceSettings(text="ciao a te"))
    result = mixer.render([layer], spec, interpret.Mapping(), SR, loop=False)
    assert result.errors == 0
    assert len(result.notes) == 2  # the MIDI notes are the drawn ones
    assert np.abs(result.audio).max() > 0.02
    again = mixer.render([layer], spec, interpret.Mapping(), SR, loop=False)
    assert again.key == result.key  # cached
    other = mixer.LayerInput("L1", layer.strokes, voice=voice.VoiceSettings(text="no"))
    assert mixer.render([other], spec, interpret.Mapping(), SR, loop=False).key != result.key


@needs_engine
def test_sung_phrases_are_kept_mono():
    """The Voce is centred: its phrases are kept in the cache once, not as a stereo copy
    (twice the memory: two large compositions pushed each other out of the cache)."""
    mixer.clear_cache()
    spec = interpret.BoardSpec(time_grid="OFF", length=4.0, bpm=120.0)
    layer = mixer.LayerInput("L1", [stroke((0.0, 0.9), 21), stroke((1.0, 1.9), 24)],
                             voice=voice.VoiceSettings(text="ciao a te"))
    result = mixer.render([layer], spec, interpret.Mapping(), SR, loop=False)
    sung = [value for value, _weight in mixer._voice_cache.data.values()]
    assert sung and all(buf.ndim == 1 for rendered, _lyrics in sung for _o, buf in rendered)
    left, right = result.audio[:, 0], result.audio[:, 1]
    assert np.abs(left).max() > 0.02 and np.array_equal(left, right)  # on both channels


@needs_engine
def test_mixer_speaks():
    spec = interpret.BoardSpec(time_grid="OFF", length=4.0)
    layer = mixer.LayerInput("L1", [stroke((0.0, 2.0), 12)],
                             voice=voice.VoiceSettings(text="Buongiorno a tutti.", mode="SPEAK"))
    result = mixer.render([layer], spec, interpret.Mapping(), SR, loop=False)
    assert result.errors == 0 and np.abs(result.audio).max() > 0.02


def test_without_engine_the_choir_sings(monkeypatch):
    monkeypatch.setattr(voice, "available", lambda: False)
    mixer.clear_cache()
    spec = interpret.BoardSpec(time_grid="OFF", length=2.0)
    layer = mixer.LayerInput("L1", [stroke((0.0, 0.9), 21)])
    result = mixer.render([layer], spec, interpret.Mapping(), SR, loop=False)
    assert result.errors == 0 and np.abs(result.audio).max() > 0.02
    mixer.clear_cache()


# --- The words on the timeline (0.0.60) ---------------------------------------------

def test_lyric_blocks_one_syllable_per_note():
    notes = [voice.SungNote(0.0, 0.5, 60, 100, 0), voice.SungNote(0.5, 1.0, 62, 100, 1),
             voice.SungNote(1.0, 1.5, 64, 100, 1),  # the same stroke: holds "ta" (melisma)
             voice.SungNote(1.5, 2.0, 65, 100, 2), voice.SungNote(2.0, 2.5, 67, 100, 3)]
    blocks = voice.lyric_blocks(notes, [], voice.VoiceSettings(text="can-ta-re"))
    assert blocks == [(0.0, 0.5, "can-"), (0.5, 1.5, "ta-"), (1.5, 2.0, "re"),
                      (2.0, 2.5, "la")]  # a note beyond the text sings "la"
    sung = voice.lyric_blocks(notes[:2], [], voice.VoiceSettings(text="ciao amore"))
    assert [text for _a, _b, text in sung] == ["cia-", "o"]


def test_lyric_blocks_of_speech_are_phrases():
    settings = voice.VoiceSettings(text="Ciao, come stai? Bene.", mode="SPEAK")
    blocks = voice.lyric_blocks([], [(0.0, 2.0, 60), (1.5, 3.0, 60), (4.0, 5.0, 60),
                                     (6.0, 7.0, 60)], settings)
    assert blocks == [(0.0, 1.5, "Ciao"), (1.5, 3.0, "come stai"), (4.0, 5.0, "Bene"),
                      (6.0, 7.0, "Ciao")]  # cut where the next begins; the text starts again


def test_lyric_blocks_never_fail_without_the_engine(monkeypatch):
    def broken(*_args, **_kwargs):
        raise voice.ChimeraError("no engine")
    monkeypatch.setattr(voice, "engine", broken)
    notes = [voice.SungNote(0.0, 0.5, 60, 100, 0), voice.SungNote(0.5, 1.0, 62, 100, 1)]
    blocks = voice.lyric_blocks(notes, [], voice.VoiceSettings(text="hello world",
                                                                language="EN"))
    assert [text for _a, _b, text in blocks] == ["hello", "world"]


def test_velocity_curve_is_a_moving_average():
    rng = np.random.default_rng(3)
    for count, window in ((1000, 7), (1000, 8), (5, 3), (44100, 1323)):
        signal = rng.random(count)
        expected = np.convolve(signal, np.ones(window) / window, mode="same")
        assert np.allclose(voice.moving_average(signal, window), expected, atol=1e-6)


def test_takes_have_fast_fft_lengths():
    for seconds in (0.37, 1.0, 2.71828, 13.1):
        longer = voice._take_seconds(seconds, SR)
        assert seconds <= longer < seconds * 1.04 + 0.01  # a little rest more
        n_in = round(longer * voice.ENGINE_RATE)
        n_out = n_in * SR // voice.ENGINE_RATE
        assert n_out * voice.ENGINE_RATE == n_in * SR  # the resampling is exact
        assert music.fast_length(n_in) == n_in and music.fast_length(n_out) == n_out
    assert voice._take_seconds(1.234, voice.ENGINE_RATE) == 1.234


@needs_engine
def test_layers_sing_at_the_same_time_as_one_by_one(monkeypatch):
    """The Voce of every layer is started before the other strokes (on other threads):
    the same sound as singing each layer in turn, and a broken layer stays its own."""
    spec = interpret.BoardSpec(time_grid="OFF", length=4.0, bpm=120.0)
    layers = [mixer.LayerInput(name, [stroke((0.0, 0.9), row), stroke((1.0, 1.9), row + 3),
                                      stroke((0.2, 1.5), row, instrument="SINE")],
                               voice=voice.VoiceSettings(text=text))
              for name, row, text in (("L1", 21, "ciao a te"), ("L2", 15, "la la"))]
    mixer.clear_cache()
    voice._takes.clear()
    together = mixer.render(layers, spec, interpret.Mapping(), SR, loop=False)
    assert together.errors == 0 and len(together.lyrics) == 4
    mixer.clear_cache()
    monkeypatch.setattr(mixer, "_voice_ahead", lambda *_args: {})  # each in turn, here
    alone = [mixer.render([layer], spec, interpret.Mapping(), SR, loop=False)
             for layer in layers]  # the takes are cached: the same voices
    for sound, single in zip(together.layers, alone):
        assert np.allclose(sound.audio, single.layers[0].audio, atol=1e-5)
