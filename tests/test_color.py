# SPDX-License-Identifier: GPL-3.0-or-later
"""Colour effects (color_fx), Ambienti (ambient) and text to speech (tts): no Blender
needed beyond the package import."""

import os

import numpy as np
import pytest

from grease_pencil_to_music import ambient, color_fx, effects, interpret, mixer, synth, tts

SR = 44100


def tone(freq=440.0, seconds=2.0, level=0.3):
    t = np.arange(int(SR * seconds)) / SR
    mono = level * np.sin(2 * np.pi * freq * t)
    return np.stack([mono, mono], axis=1).astype(np.float32)


def noise(seconds=2.0, seed=0):
    return np.random.default_rng(seed).normal(0.0, 0.2, (int(SR * seconds), 2)).astype(np.float32)


def peak_freq(buffer):
    middle = buffer[len(buffer) // 4:3 * len(buffer) // 4, 0]
    spectrum = np.abs(np.fft.rfft(middle * np.hanning(len(middle))))
    return np.argmax(spectrum) * SR / len(middle)


def rms(x):
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))


def band(buffer, low, high):
    spectrum = np.abs(np.fft.rfft(buffer[:, 0]))
    freqs = np.fft.rfftfreq(len(buffer), 1.0 / SR)
    return float(np.mean(spectrum[(freqs >= low) & (freqs < high)]))


# --- Off is off ------------------------------------------------------------------------

def test_every_effect_is_off_at_zero():
    buf = tone()
    assert color_fx.apply(buf, SR, mixer.LayerFx()) is buf
    assert color_fx.apply(buf, SR, object()) is buf  # settings without the new fields


@pytest.mark.parametrize("semitones", [12, 7, -5, -12])
def test_pitch_shift_keeps_duration_and_level(semitones):
    buf = tone(440.0)
    out = color_fx.pitch_shift(buf, SR, semitones)
    assert out.shape == buf.shape
    assert peak_freq(out) == pytest.approx(440.0 * 2 ** (semitones / 12), rel=0.01)
    assert rms(out) == pytest.approx(rms(buf), rel=0.1)


def test_pitch_shift_mix_keeps_the_original():
    out = color_fx.pitch_shift(tone(440.0), SR, 12, mix=0.5)
    assert band(out, 430, 450) > 0.2 * band(out, 870, 890)
    assert band(out, 870, 890) > 0.2 * band(out, 430, 450)


@pytest.mark.parametrize("kind", [k for k, _l, _d in color_fx.DISTORTIONS])
def test_distortion_adds_harmonics_at_the_same_loudness(kind):
    buf = tone(220.0)
    out = color_fx.distortion(buf, SR, 0.7, kind, tone=1.0)
    assert out.shape == buf.shape and np.isfinite(out).all()
    assert rms(out) == pytest.approx(rms(buf), rel=0.05)
    assert band(out, 600, 5000) > 20 * band(buf, 600, 5000)


@pytest.mark.parametrize("kind", [k for k, _l, _d in color_fx.MODULATIONS])
def test_modulation_moves_over_time(kind):
    buf = noise(3.0)
    out = color_fx.modulation(buf, SR, kind, 1.0, hz=1.0, depth=1.0, feedback=0.5)
    assert out.shape == buf.shape and np.isfinite(out).all()
    assert rms(out) == pytest.approx(rms(buf), rel=0.25)
    assert not np.allclose(out, buf, atol=1e-3)
    # The two sides move differently: the sound gets wide.
    assert not np.allclose(out[:, 0], out[:, 1], atol=1e-3)


def test_vowels_have_their_formants():
    buf = noise(2.0)
    a = color_fx.vocal(buf, SR, "A", 1.0)
    i = color_fx.vocal(buf, SR, "I", 1.0)
    # "a" has its first formant high (700 Hz), "i" low (300 Hz) and the second very high.
    assert band(a, 600, 800) > band(i, 600, 800)
    assert band(i, 2100, 2300) > band(a, 2100, 2300)
    assert rms(a) == pytest.approx(rms(buf), rel=0.05)


def test_underwater_is_muffled():
    buf = noise(2.0)
    out = color_fx.vocal(buf, SR, "UNDERWATER", 1.0)
    assert band(out, 3000, 8000) < 0.02 * band(out, 100, 600)


def test_talk_changes_over_time():
    out = color_fx.vocal(noise(2.0), SR, "TALK", 1.0, hz=2.0)
    first, later = out[:SR // 4], out[SR // 4 + SR // 8:SR // 2 + SR // 8]
    assert abs(band(first, 2000, 2400) / band(first, 600, 800)
               - band(later, 2000, 2400) / band(later, 600, 800)) > 0.1


def test_stft_filter_of_one_is_identity():
    x = noise(1.3)[:, 0].astype(np.float64)
    out = color_fx.stft_filter(x, SR, lambda t, f: np.ones((len(t), len(f))))
    assert np.allclose(out, x, atol=1e-9)


def test_layer_chain_runs_the_colour_effects_first():
    fx = mixer.LayerFx(distortion=0.6, mod_mix=0.5, vocal_mix=0.5, pitch_shift=3.0)
    out = effects.apply_chain(tone(), SR, fx, 120.0)
    assert out.shape == tone().shape and np.isfinite(out).all()


# --- Ambienti --------------------------------------------------------------------------

def test_ambients_are_instruments_with_stable_numbers():
    for index, ident in enumerate(ambient.IDENTS):
        assert ident in synth.INSTRUMENT_BY_ID
        assert synth.ENUM_NUMBERS[ident] == synth.AMBIENT_ENUM_BASE + index
    numbers = list(synth.ENUM_NUMBERS.values())
    assert len(numbers) == len(set(numbers))
    assert not set(ambient.IDENTS) & {i.ident for i in synth.SYNTH_INSTRUMENTS}


def _voice(ident, pitch=60.0, seconds=3.0):
    n = int(seconds * interpret.CONTROL_RATE)
    return interpret.Voice(start=0.0, duration=seconds, pitch=np.full(n, pitch),
                           amp=np.full(n, 0.8), vibrato=np.zeros(n),
                           brightness=np.full(n, 1.0), pan=np.zeros(n), instrument=ident)


@pytest.mark.parametrize("ident", ambient.IDENTS)
def test_every_ambient_sounds(ident):
    offset, buf = synth.render_voice(_voice(ident), SR)
    assert offset == 0 and np.isfinite(buf).all()
    assert 0.03 < rms(buf) < 0.5
    assert np.abs(buf).max() < 4.0


def test_higher_rows_are_brighter():
    low = synth.render_voice(_voice("AMB_PINK", 40.0), SR)[1]
    high = synth.render_voice(_voice("AMB_PINK", 84.0), SR)[1]
    ratio = lambda b: band(b, 4000, 10000) / band(b, 100, 1000)  # noqa: E731
    assert ratio(high) > 4 * ratio(low)


def test_riser_rises():
    buf = synth.render_voice(_voice("AMB_RISER", 48.0, 4.0), SR)[1]
    start, end = buf[:SR], buf[int(2.8 * SR):int(3.8 * SR)]
    assert rms(end) > 2 * rms(start)
    centroid = lambda b: (band(b, 2000, 12000) / band(b, 50, 2000))  # noqa: E731
    assert centroid(end) > 3 * centroid(start)


def test_ambients_are_deterministic():
    a = synth.render_voice(_voice("AMB_RAIN"), SR)[1]
    b = synth.render_voice(_voice("AMB_RAIN"), SR)[1]
    assert np.array_equal(a, b)


# --- Text to speech --------------------------------------------------------------------

def test_tts_engines_per_system():
    assert tts.engine("win32", lambda n: "C:/ps.exe" if n.startswith("powershell") else None) \
        == "windows"
    assert tts.engine("darwin", lambda n: "/usr/bin/say" if n == "say" else None) == "say"
    assert tts.engine("linux", lambda n: "/usr/bin/espeak" if n == "espeak" else None) == "espeak"
    assert tts.engine("linux", lambda n: None) is None


def test_tts_text_never_on_the_command_line(tmp_path):
    secret = "Ciao; rm -rf / \"$(x)\""
    for name in ("windows", "say", "espeak-ng"):
        argv, env = tts.command(name, "/tmp/t.txt", "/tmp/o.wav")
        assert all(secret not in part for part in argv)
        assert "/tmp/t.txt" in argv or env.get("GP2M_TTS_TEXT") == "/tmp/t.txt"


def test_tts_speak_with_a_fake_engine(tmp_path):
    seen = {}

    def run(argv, env, **_kw):
        seen["text"] = open(argv[argv.index("-f") + 1], encoding="utf-8").read()
        with open(argv[argv.index("-w") + 1], "wb") as out:
            out.write(b"RIFF")

        class Result:
            returncode = 0
            stderr = b""
        return Result()

    path = tts.speak("Ciao mondo", str(tmp_path), stem="ciao mondo", name="espeak-ng", run=run)
    assert os.path.basename(path) == "ciao_mondo.wav" and seen["text"] == "Ciao mondo"
    second = tts.speak("Ciao", str(tmp_path), stem="ciao mondo", name="espeak-ng", run=run)
    assert second != path
    with pytest.raises(tts.SpeechError):
        tts.speak("   ", str(tmp_path), name="espeak-ng", run=run)


def test_tts_a_language_without_voice_says_so(tmp_path):
    """0.0.60: Windows without a voice of the language used to speak with its default
    voice (the language seemed ignored): now it says which voices there are."""
    def run(argv, env, **_kw):
        assert env["GP2M_TTS_LANG"] == "en" and "AllVoices" in argv[-1]  # OneCore voices too

        class Result:
            returncode = tts.NO_VOICE_EXIT
            stderr = b"GP2M_NO_VOICE:it-IT,it-IT"
        return Result()
    with pytest.raises(tts.SpeechError, match="voce inglese.*italiana"):
        tts.speak("Hello", str(tmp_path), language="en", name="windows", run=run)


def test_tts_macos_picks_an_installed_voice_of_the_language():
    listing = ("Alice               it_IT    # Ciao! Mi chiamo Alice.\n"
               "Luca                it_IT    # Ciao! Mi chiamo Luca.\n"
               "Daniel              en_GB    # Hello! My name is Daniel.\n"
               "Eddy (Italiano (Italia)) it_IT    # Ciao!\n").encode()

    def run(argv, **_kw):
        class Result:
            stdout = listing
        return Result()
    assert tts.mac_voice_for("it", run) == "Alice"
    assert tts.mac_voice_for("en", run) == "Daniel"  # Samantha is not installed
    assert tts.mac_voice_for("de", run) is None
    argv, _env = tts.command("say", "/tmp/t.txt", "/tmp/o.aiff", "en", mac_voice="Daniel")
    assert argv[argv.index("-v") + 1] == "Daniel"


@pytest.mark.skipif(tts.engine() is None, reason="no speech engine on this computer")
def test_tts_speaks_for_real(tmp_path):
    path = tts.speak("Ciao", str(tmp_path))
    assert os.path.getsize(path) > 1000


# --- Keyframes (effects.Automation) ----------------------------------------------------

def _ramp(start, end, seconds, rate=100.0):
    return effects.Automation(rate, np.linspace(start, end, int(seconds * rate) + 1))


def test_animated_pitch_glides():
    buf = tone(440.0, 3.0)
    out = color_fx.pitch_shift(buf, SR, _ramp(0.0, 12.0, 3.0))
    assert out.shape == buf.shape and np.isfinite(out).all()
    early, late = out[int(0.2 * SR):int(0.6 * SR)], out[int(2.4 * SR):int(2.8 * SR)]
    assert peak_freq(early) < 520 and peak_freq(late) > 750


def test_animated_amounts_start_from_the_dry_sound():
    buf = noise(2.0)
    for out in (color_fx.distortion(buf, SR, _ramp(0.0, 1.0, 2.0)),
                color_fx.modulation(buf, SR, "PHASER", _ramp(0.0, 1.0, 2.0)),
                color_fx.vocal(buf, SR, "UNDERWATER", _ramp(0.0, 1.0, 2.0))):
        assert out.shape == buf.shape and np.isfinite(out).all()
        assert np.allclose(out[:10], buf[:10], atol=2e-3)
        assert not np.allclose(out[-SR // 4:], buf[-SR // 4:], atol=1e-2)


def test_animated_rates_and_shifts_run():
    buf = noise(2.0)
    fx = mixer.LayerFx(mod_mix=0.5, mod_rate=_ramp(0.2, 4.0, 2.0), vocal_mix=1.0,
                       vocal_kind="TALK", vocal_rate=_ramp(0.5, 3.0, 2.0),
                       vocal_shift=_ramp(-6.0, 6.0, 2.0), distortion=0.4,
                       distortion_tone=_ramp(0.0, 1.0, 2.0))
    out = color_fx.apply(buf, SR, fx, offset=0.0)
    assert out.shape == buf.shape and np.isfinite(out).all()
    assert effects.is_animated(fx)
