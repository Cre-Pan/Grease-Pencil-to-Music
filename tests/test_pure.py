# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests of the bpy-independent modules (music, interpret, synth,
effects, mixer, midi)."""

import math
import json
import struct
from dataclasses import replace

import numpy as np
import pytest

from grease_pencil_to_music import (desk_graph, doodle_file, effects, interpret, midi, mixer, music,
                                    note_nodes,
                                    synth, web_project)

# The recorded instruments and rooms are read with Blender's audio module (aud), as in the
# add-on (samples.register does this when the add-on is enabled).
from grease_pencil_to_music import samples  # noqa: E402

synth.SAMPLE_LOADER = samples.load_recorded
effects.ROOM_LOADER = samples.load_room

SR = 44100
H = 0.12  # row height of the default board
C4_ROW = 12  # low note C3 (48) + 12 = C4 (60)


def stroke(xs, rows, radius=0.02, opacity=1.0, instrument="SINE", color=None, n=200):
    """A straight-ish stroke from (x0, row0) to (x1, row1); rows are row centres."""
    x = np.linspace(xs[0], xs[1], n)
    z = (np.linspace(rows[0], rows[1], n) + 0.5) * H
    r = np.full(n, radius) if np.isscalar(radius) else np.asarray(radius)
    o = np.full(n, opacity)
    c = None if color is None else np.tile(np.asarray(color, float), (n, 1))
    return interpret.StrokeData(x, z, r, o, color=c, instrument=instrument, layer="L1")


def free_spec(**kw):
    return interpret.BoardSpec(time_grid="OFF", **kw)


# --- music ---------------------------------------------------------------------

def test_note_names_and_frequencies():
    assert music.note_name(60) == "C4"
    assert music.note_name(48) == "C3"
    assert music.note_name(61) == "C#4"
    assert music.is_black(61) and not music.is_black(60)
    assert music.midi_to_freq(69) == pytest.approx(440.0)
    assert music.midi_to_freq(81) == pytest.approx(880.0)


def test_scale_snapping_resolves_ties_downwards():
    assert music.snap_to_scale(61, "MAJOR", 0) == 60  # C# -> C
    assert music.snap_to_scale(66, "MAJOR", 0) == 65  # F# -> F
    assert music.snap_to_scale(64, "MAJOR", 0) == 64
    assert music.snap_to_scale(61, "CHROMATIC", 0) == 61
    # D major: C (60) is not in the scale, C# (61) is.
    assert music.snap_to_scale(60, "MAJOR", 2) == 59


def test_grid_step():
    assert music.grid_step_seconds(120, "1_16") == pytest.approx(0.125)
    assert music.grid_step_seconds(120, "1_4") == pytest.approx(0.5)
    assert music.grid_step_seconds(120, "OFF") == 0.0


# --- interpret -----------------------------------------------------------------

def test_horizontal_line_is_one_note():
    res = interpret.interpret_stroke(stroke((1.0, 2.0), (C4_ROW, C4_ROW)), free_spec(),
                                     interpret.Mapping())
    assert len(res.notes) == 1
    note = res.notes[0]
    assert note.pitch == 60
    assert note.start == pytest.approx(1.0, abs=0.01)
    assert note.end == pytest.approx(2.0, abs=0.01)


def test_rising_line_plays_ascending_notes():
    res = interpret.interpret_stroke(stroke((0.0, 2.0), (C4_ROW, C4_ROW + 4)), free_spec(),
                                     interpret.Mapping())
    pitches = [n.pitch for n in res.notes]
    assert pitches == sorted(pitches)
    assert pitches[0] == 60 and pitches[-1] == 64


def test_direction_does_not_matter():
    spec, mapping = free_spec(), interpret.Mapping()
    forward = interpret.interpret_stroke(stroke((0.5, 1.5), (C4_ROW, C4_ROW + 2)), spec, mapping)
    backward = interpret.interpret_stroke(stroke((1.5, 0.5), (C4_ROW + 2, C4_ROW)), spec, mapping)
    assert [n.pitch for n in forward.notes] == [n.pitch for n in backward.notes]


def test_zigzag_in_time_sounds_every_part():
    # 0 -> 1 -> 0.5 -> 2: like an optical reader, each part under the playhead sounds.
    x = np.concatenate((np.linspace(0, 1, 50), np.linspace(1, 0.5, 20), np.linspace(0.5, 2, 50)))
    z = np.full(len(x), (C4_ROW + 0.5) * H)
    s = interpret.StrokeData(x, z, np.full(len(x), 0.02), np.ones(len(x)))
    res = interpret.interpret_stroke(s, free_spec(), interpret.Mapping())
    spans = sorted((round(n.start, 2), round(n.end, 2)) for n in res.notes)
    assert spans == [(0.0, 1.0), (0.5, 1.0), (0.5, 2.0)]


def semicircle(n=200):
    """Like the drawing: from top-left, round on the right, back to bottom-left."""
    angle = np.linspace(np.pi / 2, -np.pi / 2, n)
    x = 0.5 + 2.0 * np.cos(angle)
    z = (C4_ROW + 0.5) * H + 0.9 * np.sin(angle)
    return interpret.StrokeData(x, z, np.full(n, 0.02), np.ones(n))


def test_semicircle_plays_two_voices():
    optical = interpret.interpret_stroke(semicircle(), free_spec(), interpret.Mapping(),
                                         mode="OPTICAL")
    assert len(optical.voices) == 2
    upper, lower = sorted(optical.voices, key=lambda v: -float(np.mean(v.pitch)))
    assert np.mean(upper.pitch) > 60 > np.mean(lower.pitch)
    assert upper.start == pytest.approx(lower.start, abs=0.05)  # they sound together
    quantized = interpret.interpret_stroke(semicircle(), free_spec(), interpret.Mapping())
    assert min(n.pitch for n in quantized.notes) < 60 < max(n.pitch for n in quantized.notes)


def test_closed_circle_is_read_all_around():
    angle = np.linspace(0, 2 * np.pi, 240, endpoint=False)
    x = 2.0 + 1.0 * np.cos(angle)
    z = (C4_ROW + 0.5) * H + 0.6 * np.sin(angle)
    circle = interpret.StrokeData(x, z, np.full(240, 0.02), np.ones(240), cyclic=True)
    res = interpret.interpret_stroke(circle, free_spec(), interpret.Mapping(), mode="OPTICAL")
    covered = sorted((v.start, v.start + v.duration) for v in res.voices)
    assert covered[0][0] == pytest.approx(1.0, abs=0.02)
    assert max(end for _s, end in covered) == pytest.approx(3.0, abs=0.02)
    assert len(res.voices) >= 2


def test_split_runs_ignores_hand_jitter():
    x = np.linspace(0, 2, 100) + np.random.default_rng(3).normal(0, 0.002, 100)
    assert interpret.split_runs(x, 0.02) == [(0, 100)]


def test_dot_is_a_short_note():
    s = interpret.StrokeData(np.array([3.0]), np.array([(C4_ROW + 0.5) * H]),
                             np.array([0.02]), np.array([1.0]))
    res = interpret.interpret_stroke(s, free_spec(), interpret.Mapping())
    assert len(res.notes) == 1 and res.notes[0].pitch == 60
    assert res.notes[0].end - res.notes[0].start == pytest.approx(interpret.SHORT_NOTE)


def test_time_grid_quantizes_note_edges():
    spec = interpret.BoardSpec(time_grid="1_4", bpm=120)  # 0.5 s grid
    res = interpret.interpret_stroke(stroke((1.1, 2.4), (C4_ROW, C4_ROW)), spec,
                                     interpret.Mapping())
    assert [(n.start, n.end) for n in res.notes] == [(1.0, 2.5)]


def test_scale_snapping_in_quantized_mode():
    spec = free_spec(scale="MAJOR")
    res = interpret.interpret_stroke(stroke((0, 1), (C4_ROW + 1, C4_ROW + 1)), spec,
                                     interpret.Mapping())
    assert res.notes[0].pitch == 60  # C#4 row snaps to C4


def test_optical_mode_follows_the_line_continuously():
    res = interpret.interpret_stroke(stroke((0, 2), (C4_ROW, C4_ROW + 4)), free_spec(),
                                     interpret.Mapping(), mode="OPTICAL")
    assert len(res.voices) == 1
    pitch = res.voices[0].pitch
    assert pitch[0] == pytest.approx(60, abs=0.05) and pitch[-1] == pytest.approx(64, abs=0.05)
    assert np.any(np.abs(pitch - np.round(pitch)) > 0.2)  # glides between notes


def test_strokes_outside_the_loop_are_silent():
    spec = free_spec(length=4.0)
    assert not interpret.interpret_stroke(stroke((-2, -1), (5, 5)), spec,
                                          interpret.Mapping()).notes
    assert not interpret.interpret_stroke(stroke((5, 6), (5, 5)), spec,
                                          interpret.Mapping()).notes


def test_thickness_is_volume():
    spec, mapping = free_spec(), interpret.Mapping(thickness="VOLUME")
    thin = interpret.interpret_stroke(stroke((0, 1), (5, 5), radius=0.005), spec, mapping, radius_ref=0.02)
    thick = interpret.interpret_stroke(stroke((0, 1), (5, 5), radius=0.02), spec, mapping, radius_ref=0.02)
    assert thin.notes[0].velocity < thick.notes[0].velocity


def test_thickness_jitter_becomes_vibrato():
    rng = np.random.default_rng(1)
    jittery = 0.02 * (1 + 0.4 * rng.uniform(-1, 1, 200))
    mapping = interpret.Mapping(thickness="VOLUME_VIBRATO")
    wobbly = interpret.interpret_stroke(stroke((0, 1), (5, 5), radius=jittery), free_spec(), mapping)
    clean = interpret.interpret_stroke(stroke((0, 1), (5, 5), radius=0.02), free_spec(), mapping)
    assert np.mean(wobbly.voices[0].vibrato) > 0.1
    assert np.max(clean.voices[0].vibrato) == 0.0


def test_vertex_color_pan():
    mapping = interpret.Mapping(vertex_color="PAN")
    red = interpret.interpret_stroke(stroke((0, 1), (5, 5), color=(1, 0, 0, 1)), free_spec(), mapping)
    blue = interpret.interpret_stroke(stroke((0, 1), (5, 5), color=(0, 0, 1, 1)), free_spec(), mapping)
    assert np.mean(red.voices[0].pan) < -0.5 < 0.5 < np.mean(blue.voices[0].pan)


def test_pressing_harder_adds_vibrato():
    """Volume + vibrato premendo: the swelling end of a stroke vibrates, the even part
    does not, and the thickness is still the volume."""
    radius = np.concatenate([np.full(120, 0.02), np.linspace(0.02, 0.04, 80)])
    mapping = interpret.Mapping(thickness="VOLUME_PRESS")
    pressed = interpret.interpret_stroke(stroke((0, 1), (5, 5), radius=radius), free_spec(),
                                         mapping).voices[0]
    even = interpret.interpret_stroke(stroke((0, 1), (5, 5), radius=0.02), free_spec(),
                                      mapping).voices[0]
    n = len(pressed.vibrato)
    assert np.max(pressed.vibrato[: n // 3]) == 0.0
    assert pressed.vibrato[-5] == pytest.approx(mapping.vibrato_depth, abs=0.05)
    assert np.max(even.vibrato) == 0.0
    assert pressed.amp[-5] > pressed.amp[5] * 1.5  # thicker = louder
    # A shaky hand at an even pressure is not vibrato in this mode.
    rng = np.random.default_rng(1)
    shaky = 0.02 * (1 + 0.08 * rng.uniform(-1, 1, 200))
    calm = interpret.interpret_stroke(stroke((0, 1), (5, 5), radius=shaky), free_spec(),
                                      mapping).voices[0]
    assert np.max(calm.vibrato) < 0.05


def test_stroke_paint_and_nearest_color():
    assert interpret.stroke_paint(None) is None
    unpainted = np.tile([1.0, 0.0, 0.0, 0.0], (10, 1))  # a color with no alpha: the material
    assert interpret.stroke_paint(unpainted) is None
    half = np.vstack([np.tile([1.0, 0.0, 0.0, 1.0], (6, 1)), np.tile([0, 0, 1.0, 0.0], (4, 1))])
    assert interpret.stroke_paint(half) == pytest.approx((1.0, 0.0, 0.0))
    palette = [(0.8, 0.05, 0.05), (0.05, 0.2, 0.9), (0.9, 0.8, 0.05), (0.05, 0.6, 0.1)]
    assert interpret.nearest_color((0.25, 0.0, 0.0), palette) == 0  # dark red is still red
    assert interpret.nearest_color((0.3, 0.5, 1.0), palette) == 1  # light blue
    assert interpret.nearest_color((1.0, 0.6, 0.0), palette) == 2  # orange -> yellow
    assert interpret.nearest_color((0.0, 0.3, 0.05), palette) == 3
    assert interpret.nearest_color((1, 1, 1), []) is None


# --- synth ---------------------------------------------------------------------

def dominant_frequency(mono):
    spectrum = np.abs(np.fft.rfft(mono * np.hanning(len(mono))))
    return np.fft.rfftfreq(len(mono), 1 / SR)[np.argmax(spectrum)]


def voice(instrument, midi_pitch=69, duration=1.0):
    n = int(duration * interpret.CONTROL_RATE) + 1
    return interpret.Voice(0.0, duration, np.full(n, float(midi_pitch)), np.ones(n),
                           np.zeros(n), np.full(n, 0.7), np.zeros(n), instrument=instrument)


@pytest.mark.parametrize("ident", [i.ident for i in synth.INSTRUMENTS
                                   if i.ident not in ("SAMPLE", "LIBRARY")])
def test_every_instrument_renders(ident):
    offset, buf = synth.render_voice(voice(ident), SR)
    # A slow attack starts before the voice (synth.attack_lead), never more than MAX_LEAD.
    lead = synth.attack_lead(voice(ident), SR)
    assert 0.0 <= lead <= synth.MAX_LEAD
    assert offset == -int(round(lead * SR)) and buf.shape[1] == 2
    assert np.all(np.isfinite(buf))
    assert np.max(np.abs(buf)) > 0.05


@pytest.mark.parametrize("ident", ["SINE", "TRIANGLE", "SQUARE", "SAW", "PLUCK"])
def test_instruments_play_the_right_pitch(ident):
    _offset, buf = synth.render_voice(voice(ident, 69), SR)
    assert dominant_frequency(buf[: SR // 2, 0]) == pytest.approx(440.0, rel=0.02)


# --- effects -------------------------------------------------------------------

def test_effects_shapes():
    buf = np.zeros((SR, 2), dtype=np.float32)
    buf[0] = 1.0
    echoed = effects.delay(buf, SR, 0.25, 0.5, 0.5)
    assert len(echoed) > len(buf)
    assert echoed[int(0.25 * SR), 0] != 0 or echoed[int(0.25 * SR), 1] != 0
    assert len(effects.reverb(buf, SR, 0.5, 0.5)) > len(buf)
    assert effects.lofi(buf, SR, 0.5).shape == buf.shape
    assert effects.delay(buf, SR, 0.25, 0.5, 0.0) is buf


# --- performance effects (Ripetitore, Gate, Stop disco, Varispeed) --------------

def _ramp(seconds=2.0):
    """A stereo ramp: every sample tells where it was read from."""
    n = int(seconds * SR)
    x = (np.arange(n, dtype=np.float32) / n)
    return np.stack((x, -x), axis=1)


def test_performance_effects_off_return_the_buffer():
    buf = _ramp()
    settings = mixer.LayerFx()
    assert effects.apply_performance(buf, SR, settings, 120) is buf
    assert effects.varispeed(buf, SR, effects.Automation(10, [0.0, 0.0])) is buf
    assert effects.gate(buf, SR, effects.Automation(10, [0.0] * 5), 120) is buf


def test_performance_curves_are_read_from_the_offset():
    """An Automation is read from where the buffer starts in the piece; the bars of the
    rhythm are counted from the start of the buffer (a loop, a section)."""
    bpm = 120
    buf = np.ones((2 * SR, 2), dtype=np.float32)
    depth = effects.Automation(100, [0.0] * 200 + [1.0] * 400)  # on from 2 s
    early = effects.gate(buf, SR, depth, bpm, beats=0.5)
    late = effects.gate(buf, SR, depth, bpm, beats=0.5, offset=2.0)
    steady = effects.gate(buf, SR, 1.0, bpm, beats=0.5)
    assert np.allclose(early[:SR], 1.0)
    assert np.allclose(late, steady, atol=1e-5)


def test_varispeed_octave_reads_twice_as_fast():
    buf = _ramp()
    up = effects.varispeed(buf, SR, 12.0)
    assert up.shape == buf.shape
    assert up[1000, 0] == pytest.approx(buf[2000, 0], abs=1e-5)
    # The loop is read again from its start (a turntable spinning faster).
    half = len(buf) // 2
    assert up[half + 10, 0] == pytest.approx(buf[20, 0], abs=1e-4)
    down = effects.varispeed(buf, SR, -12.0)
    assert down[2000, 0] == pytest.approx(buf[1000, 0], abs=1e-5)


def test_varispeed_curve_glides():
    buf = _ramp()
    glide = effects.varispeed(buf, SR, effects.Automation(1, [0.0, 0.0, 12.0]))
    assert np.allclose(glide[:SR // 2], buf[:SR // 2], atol=1e-4)  # untouched at first
    late = int(1.8 * SR)
    step = np.diff(glide[late:late + 100, 0]).mean()
    assert step > np.diff(buf[late:late + 100, 0]).mean() * 1.5  # then faster


def test_vinyl_stop_brakes_at_the_end_of_each_cycle():
    bpm = 120  # half a second per beat: one bar = 2 s
    buf = _ramp(4.0)
    out = effects.vinyl_stop(buf, SR, 1.0, bpm, beats=1.0, every=4.0)
    assert out.shape == buf.shape
    bar = 2 * SR
    assert np.allclose(out[:int(1.5 * SR)], buf[:int(1.5 * SR)], atol=1e-5)
    # In the brake the record falls behind, slows down and its level fades out...
    behind = int(1.9 * SR)
    assert abs(out[behind, 0]) < buf[behind, 0]
    assert abs(out[bar - 10, 0]) < 0.05
    assert np.diff(out[bar - 2000:bar - 1000, 0]).max() < np.diff(buf[:1000, 0]).mean()
    # ...and the next bar starts again on the beat.
    assert out[bar + 100, 0] == pytest.approx(buf[bar + 100, 0], abs=1e-5)


def _steps(*spans):
    """A keyed on/off Automation at the control rate: ``(seconds, value)`` spans."""
    rate = interpret.CONTROL_RATE
    return effects.Automation(rate, [v for seconds, v in spans for _ in range(int(seconds * rate))])


def test_vinyl_stop_follows_its_curve_and_restarts_on_the_beat():
    buf = _ramp(3.0)
    # Off for 1 s, then the brake engages for 1 s, then it is let go.
    curve = _steps((1.0, 0.0), (1.0, 1.0), (1.0, 0.0))
    out = effects.vinyl_stop(buf, SR, curve, 120, mode="CURVE")
    assert np.allclose(out[:int(0.99 * SR)], buf[:int(0.99 * SR)], atol=1e-5)
    assert abs(out[int(1.8 * SR), 0]) < 0.05  # stopped
    late = int(2.6 * SR)
    assert out[late, 0] == pytest.approx(buf[late, 0], abs=1e-5)  # back in time


def test_gate_shapes_follow_the_beat():
    bpm = 120
    buf = np.ones((2 * SR, 2), dtype=np.float32)
    sixteenth = int(0.125 * SR)  # 0.25 beats at 120 BPM
    square = effects.gate(buf, SR, 1.0, bpm, beats=0.25)
    assert square[sixteenth // 4, 0] == pytest.approx(1.0)
    assert square[3 * sixteenth // 4, 0] == pytest.approx(0.0)
    assert np.abs(np.diff(square[:, 0])).max() < 0.02  # short ramps, no clicks
    sine = effects.gate(buf, SR, 0.5, bpm, beats=0.25, shape="SINE")
    assert sine[0, 0] == pytest.approx(1.0) and sine[sixteenth // 2, 0] == pytest.approx(0.5)
    pump = effects.gate(buf, SR, 1.0, bpm, beats=1.0, shape="PUMP")
    assert pump[0, 0] == pytest.approx(0.0) and pump[int(0.4 * SR), 0] == pytest.approx(1.0)
    half = effects.gate(buf, SR, effects.Automation(1, [0.0, 0.0, 1.0]), bpm)
    assert half[3 * sixteenth // 4, 0] == pytest.approx(1.0)  # depth 0 at the start


def test_repeater_holds_the_slice_under_the_playhead():
    bpm = 120
    buf = _ramp(4.0)
    sixteenth = int(round(0.125 * SR))
    out = effects.repeater(buf, SR, 1.0, bpm, beats=0.25, every=4.0)
    # The first sixteenth of every bar plays again and again.
    middle = 5 * sixteenth + sixteenth // 2
    assert out[middle, 0] == pytest.approx(buf[sixteenth // 2, 0], abs=1e-6)
    bar = 2 * SR
    assert out[bar + middle, 0] == pytest.approx(buf[bar + sixteenth // 2, 0], abs=1e-6)
    assert effects.snap_beats(0.3) == 0.25 and effects.snap_beats(0.7) == 0.5
    assert effects.snap_beats(100) == 4.0


def test_repeater_keyed_on_catches_the_slice_where_it_starts():
    bpm = 120
    buf = _ramp(4.0)
    sixteenth = int(round(0.125 * SR))
    # Off until 1 s, on until 2 s.
    curve = _steps((1.0, 0.0), (1.0, 1.0), (2.0, 0.0))
    out = effects.repeater(buf, SR, curve, bpm, beats=0.25)
    assert np.allclose(out[:int(0.99 * SR)], buf[:int(0.99 * SR)])
    catch = SR  # 1 s is on the sixteenth grid at 120 BPM
    probe = catch + 3 * sixteenth + sixteenth // 2
    assert out[probe, 0] == pytest.approx(buf[catch + sixteenth // 2, 0], abs=1e-6)
    assert np.allclose(out[int(2.01 * SR):], buf[int(2.01 * SR):])


def test_layer_fx_with_performance_renders():
    bpm = 120
    buf = _ramp(2.0)
    settings = mixer.LayerFx(repeat_mix=1.0, gate_depth=0.5, vinyl_amount=1.0, varispeed=-5.0)
    out = effects.apply_chain(buf, SR, settings, bpm)
    assert out.shape == buf.shape and np.isfinite(out).all()


# --- mixer ---------------------------------------------------------------------

def test_mix_has_exact_loop_length_and_is_cached():
    spec = interpret.BoardSpec(length=4.0)
    layer = mixer.LayerInput("L1", [stroke((3.5, 4.0), (5, 5), instrument="BELL")],
                             fx=mixer.LayerFx(reverb_mix=0.5))
    first = mixer.render([layer], spec, interpret.Mapping(), SR)
    assert first.audio.shape == (4 * SR, 2)
    # The bell rings past the loop end and wraps to the beginning.
    assert np.max(np.abs(first.audio[: SR // 4])) > 0.001
    again = mixer.render([layer], spec, interpret.Mapping(), SR)
    assert again.key == first.key
    moved = mixer.LayerInput("L1", [stroke((3.0, 3.5), (5, 5), instrument="BELL")],
                             fx=layer.fx)
    assert mixer.render([moved], spec, interpret.Mapping(), SR).key != first.key


def test_empty_composition_is_silence():
    out = mixer.render([mixer.LayerInput("L1", [])], interpret.BoardSpec(length=2.0),
                       interpret.Mapping(), SR)
    assert out.audio.shape == (2 * SR, 2) and not np.any(out.audio)


# --- midi ----------------------------------------------------------------------

def parse_midi(data):
    assert data[:4] == b"MThd"
    _fmt, ntracks, ppq = struct.unpack(">HHH", data[8:14])
    pos, note_ons = 14, 0
    for _ in range(ntracks):
        assert data[pos:pos + 4] == b"MTrk"
        length = struct.unpack(">I", data[pos + 4:pos + 8])[0]
        track = data[pos + 8:pos + 8 + length]
        note_ons += sum(1 for i in range(len(track) - 2)
                        if track[i] & 0xF0 == 0x90 and track[i + 2] > 0)
        assert track[-3:] == b"\xff\x2f\x00"
        pos += 8 + length
    return ntracks, ppq, note_ons


def test_midi_file_structure():
    notes = [interpret.MidiNote(0.0, 0.5, 60, 100), interpret.MidiNote(0.5, 1.0, 64, 90)]
    data = midi.build_midi([{"name": "L1", "program": 0, "notes": notes},
                            {"name": "Drums", "program": -1, "notes": notes[:1]}], 120)
    ntracks, ppq, note_ons = parse_midi(data)
    assert (ntracks, ppq, note_ons) == (3, midi.PPQ, 3)


# --- 0.0.2 ---------------------------------------------------------------------

from grease_pencil_to_music import timeline  # noqa: E402


def test_italian_note_names():
    assert music.note_name(60, "IT") == "Do4"
    assert music.note_name(67, "IT") == "Sol4"
    assert music.note_name(70, "IT") == "La#4"


@pytest.mark.parametrize("ident", ["KICK", "SNARE", "HIHAT", "CRASH", "CLAP", "TOM", "COWBELL"])
def test_percussion_is_a_single_hit(ident):
    inst = synth.get_instrument(ident)
    assert inst.percussive and inst.gm_program == -1
    short = voice(ident, 50, duration=0.1)
    long = voice(ident, 50, duration=3.0)
    _o, a = synth.render_voice(short, SR)
    _o, b = synth.render_voice(long, SR)
    assert len(a) == len(b) == int(inst.length * SR)  # the stroke length does not matter
    assert np.max(np.abs(a)) > 0.05 and np.all(np.isfinite(a))


def test_drum_notes_follow_general_midi():
    assert synth.midi_drum_note("KICK", 70) == 36
    assert synth.midi_drum_note("HIHAT", 40) == 42
    assert synth.midi_drum_note("TOM", 36) < synth.midi_drum_note("TOM", 80)
    assert synth.midi_drum_note("DRUM", 55) == 55


def test_swing_delays_offbeats():
    spec = interpret.BoardSpec(time_grid="1_8", bpm=120, swing=0.5)  # 0.25 s grid
    on = interpret.interpret_stroke(stroke((1.0, 1.0), (5, 5)), spec, interpret.Mapping())
    off = interpret.interpret_stroke(stroke((1.25, 1.25), (5, 5)), spec, interpret.Mapping())
    assert on.notes[0].start == pytest.approx(1.0)
    assert off.notes[0].start == pytest.approx(1.25 + 0.125)


def filled(xs, rows_low, rows_high):
    x0, x1 = xs
    z0, z1 = (rows_low + 0.1) * H, (rows_high + 0.9) * H
    x = np.array([x0, x1, x1, x0], dtype=float)
    z = np.array([z0, z0, z1, z1], dtype=float)
    return interpret.StrokeData(x, z, np.full(4, 0.02), np.ones(4), filled=True)


def test_tonal_cluster_plays_the_covered_scale_notes():
    res = interpret.interpret_stroke(filled((1, 2), C4_ROW, C4_ROW + 4),
                                     free_spec(scale="MAJOR"), interpret.Mapping())
    assert sorted(n.pitch for n in res.notes) == [60, 62, 64]  # C D E


def test_noise_cluster_follows_the_shape():
    res = interpret.interpret_stroke(filled((1, 2), C4_ROW, C4_ROW + 12), free_spec(),
                                     interpret.Mapping(), fill_mode="NOISE")
    assert len(res.voices) == 1 and not res.notes
    v = res.voices[0]
    assert v.instrument == interpret.NOISE_BAND
    assert np.median(v.band_low) == pytest.approx(60, abs=0.6)
    assert np.median(v.band_high) == pytest.approx(72, abs=0.6)
    _o, buf = synth.render_voice(v, SR)
    spectrum = np.abs(np.fft.rfft(buf[:, 0]))
    freqs = np.fft.rfftfreq(len(buf), 1 / SR)
    inside = spectrum[(freqs > 280) & (freqs < 500)].mean()
    outside = spectrum[(freqs > 2000) & (freqs < 4000)].mean()
    assert inside > 10 * outside


def test_timeline_wave_sums_sources():
    seg = {"start": 1.0, "peaks": np.full(800, 0.4, dtype=np.float32), "rate": 100,
           "frame_from": 1.0, "frame_to": 193.0}
    frames, amp = timeline.build_wave([seg], 0.0, 200.0, 24.0)
    assert amp[(frames > 10) & (frames < 150)].min() == pytest.approx(0.4, abs=1e-6)
    assert amp[frames > 195].max() == 0.0
    _f, both = timeline.build_wave([seg, dict(seg)], 0.0, 200.0, 24.0)
    assert both.max() == pytest.approx(0.8, abs=1e-6)  # the mix adds up


@pytest.mark.parametrize("style,primitives", [("PEAKS", ["LINES"]), ("FILLED", ["TRIS"]),
                                              ("OUTLINE", ["LINES"]),
                                              ("RMS", ["TRIS", "LINES"]), ("NONE", [])])
def test_timeline_wave_styles(style, primitives):
    x = np.linspace(0, 100, 50)
    amp = np.abs(np.sin(x))
    parts = timeline.wave_geometry(x, amp, 0.0, 40.0, style)
    assert [p[0] for p in parts] == primitives
    for _primitive, vertices, _weight in parts:
        assert vertices[:, 1].min() >= -1e-4 and vertices[:, 1].max() <= 40.0 + 1e-4


def test_timeline_notes_and_optical_curves():
    data = {"notes": [(1.0, 2.0, 60, (1, 0, 0, 1))], "low": 48, "high": 84,
            "curves": [(0.0, np.linspace(60, 64, 20), (0, 0, 1, 1))], "curve_rate": 10.0}
    def to_x(frames):
        return np.asarray(frames) * 10.0
    parts = timeline.note_geometry(data, 0.0, 24.0, to_x, 2000, 0.0, 74.0)
    red = np.concatenate([v for p, v, rgb, _w, _lw in parts if p == "TRIS" and rgb == (1, 0, 0)])
    assert red[:, 0].min() == pytest.approx(240.0) and red[:, 0].max() == pytest.approx(480.0)
    blue = next(v for p, v, rgb, _w, _lw in parts if p == "LINES" and rgb == (0, 0, 1))
    assert blue[:, 1].min() < blue[:, 1].max()  # the glide rises
    assert not timeline.note_geometry(data, 0.0, 24.0, to_x, 2000, 0.0, 74.0,
                                      show_notes=False, show_curves=False)


def test_timeline_notes_take_the_layer_color_and_velocity():
    data = {"notes": [(0.0, 1.0, 60, (1, 0, 0, 1), "Basso", 127),
                      (1.0, 2.0, 62, (1, 0, 0, 1), "Basso", 20),
                      (2.0, 3.0, 64, (1, 0, 0, 1), "Senza colore", 127)],
            "curves": [(0.0, np.linspace(60, 64, 20), (1, 0, 0, 1), "Basso")],
            "low": 48, "high": 84, "curve_rate": 10.0}
    colors = {"Basso": (0.0, 0.5, 1.0)}
    parts = timeline.note_geometry(data, 0.0, 24.0, lambda f: np.asarray(f) * 10.0, 2000,
                                   0.0, 370.0, color_of=colors.get)
    bodies = [(rgb, weight) for p, _v, rgb, weight, _lw in parts if p == "TRIS"]
    blue = sorted(w for rgb, w in bodies if rgb == (0.0, 0.5, 1.0))
    assert len(blue) == 2 and blue[0] < blue[1]  # the soft note is paler
    assert any(rgb == (1, 0, 0) for rgb, _w in bodies)  # no layer color: the instrument's
    assert any(p == "LINES" and rgb == (0.0, 0.5, 1.0) for p, _v, rgb, _w, _lw in parts)
    marks = [rgb for rgb, w in bodies if w == 1.0 and rgb not in ((0.0, 0.5, 1.0), (1, 0, 0))]
    assert marks  # the light mark where each note starts


def test_timeline_fits_the_drum_rows():
    data = {"notes": [(0.0, 0.2, 36, (1, 1, 1)), (0.5, 0.7, 38, (1, 1, 1))],
            "low": 0, "high": 127, "fit": True}
    assert timeline.pitch_range(data) == (35, 39)
    data["fit"] = False
    data["low"], data["high"] = 37, 60
    assert timeline.pitch_range(data) == (36, 60)  # a note below the board stays visible


def test_timeline_percussion_get_their_own_row_at_the_bottom():
    """Percussion hits go to a row of their own under the notes, one lane per sound
    (kick at the bottom), and do not stretch the rows of the melody."""
    kick, hat = (36, "KICK"), (42, "HIHAT")
    data = {"notes": [(0.0, 1.0, 60, (1, 0, 0), "Piano", 100, None),
                      (1.0, 2.0, 64, (1, 0, 0), "Piano", 100, None),
                      (0.0, 0.05, 20, (0, 1, 0), "Batteria", 100, kick),
                      (0.5, 0.55, 90, (0, 0, 1), "Batteria", 100, hat)],
            "low": 60, "high": 72}
    assert timeline.pitch_range(data) == (20, 90)  # without the row: everything mixed
    assert timeline.pitch_range(data, skip_drums=True) == (60, 72)
    lanes = timeline.drum_lanes([data, {"notes": [(0.0, 1.0, 60, (1, 0, 0))]}])
    assert lanes == {kick: 0, hat: 1}
    (ny0, ny1), strip = timeline.split_band(0.0, 100.0, len(lanes))
    assert strip[0] == 0.0 and strip[1] < ny0 and ny1 == 100.0
    assert timeline.split_band(0.0, 100.0, 0) == ((0.0, 100.0), None)
    parts = timeline.note_geometry(data, 0.0, 24.0, lambda f: np.asarray(f) * 10.0, 2000,
                                   ny0, ny1, drums=(strip[0], strip[1], lanes))

    def ys(rgb):
        found = [v for p, v, c, _w, _lw in parts if p == "TRIS" and c == rgb]
        return np.concatenate(found)[:, 1]
    melody, kicks, hats = ys((1, 0, 0)), ys((0, 1, 0)), ys((0, 0, 1))
    assert melody.min() >= ny0 - 1e-4 and melody.max() <= ny1 + 1e-4
    assert kicks.min() >= strip[0] - 1e-4 and kicks.max() <= strip[1] + 1e-4
    assert hats.min() >= kicks.max() - 1e-4 and hats.max() <= strip[1] + 1e-4  # kick lowest
    widths = [np.ptp(v[:, 0]) for p, v, c, _w, _lw in parts if c == (0, 1, 0)]
    assert min(widths) >= timeline.DRUM_HIT_PIXELS - 1e-4  # a short hit stays visible
    background = timeline.drum_row_geometry(strip, 2000, (1.0, 1.0, 1.0), 1.0)
    assert [p for p, _v, _c in background] == ["TRIS", "LINES"]


def test_timeline_lyrics_get_a_row_at_the_top():
    """0.0.60: the words of the Voce are subtitles in a row at the top of the overlay,
    one block per syllable over its note; a text too long for its block is cut."""
    (ny0, ny1), row = timeline.split_lyrics(0.0, 100.0, True)
    assert row[1] == 100.0 and row[0] > ny1 and ny0 == 0.0
    assert timeline.split_lyrics(0.0, 100.0, False) == ((0.0, 100.0), None)
    assert timeline.split_lyrics(0.0, 30.0, True) == ((0.0, 30.0), None)  # no room
    # with the percussion row too: words on top, drums at the bottom, notes between
    (my0, my1), strip = timeline.split_band(ny0, ny1, 3)
    assert strip[0] == 0.0 and strip[1] < my0 and my1 == ny1 < row[0]

    def measure(text):
        return 6.0 * len(text)
    assert timeline.fit_text("can-", 100, measure) == "can-"
    assert timeline.fit_text("buongiorno", 40, measure) == "buong" + timeline.ELLIPSIS
    assert timeline.fit_text("buongiorno", 5, measure) == ""
    lyrics = [(0.0, 0.5, "can-", (1, 0, 0), "Voce"), (0.5, 1.0, "ta-", (1, 0, 0), "Voce"),
              (1.0, 3.0, "re", (1, 0, 0), "Voce"), (50.0, 51.0, "fuori", (1, 0, 0), "Voce")]
    blocks, labels = timeline.lyric_geometry(lyrics, 0.0, 24.0, lambda f: np.asarray(f) * 4.0,
                                             500, row[0], row[1], measure)
    assert [text for _x, _y, text in labels] == ["can-", "ta-", "re"]  # 51 s is off screen
    vertices = np.concatenate([v for v, _rgb in blocks])
    assert vertices[:, 1].min() >= row[0] - 1e-4 and vertices[:, 1].max() <= row[1] + 1e-4
    assert all(row[0] < y < row[1] for _x, y, _t in labels)
    xs = [x for x, _y, _t in labels]
    assert xs == sorted(xs) and xs[1] >= 0.5 * 24 * 4  # each word over its own note
    green = timeline.lyric_geometry(lyrics[:1], 0.0, 24.0, lambda f: np.asarray(f) * 4.0,
                                    500, row[0], row[1], measure, lambda layer: (0, 1, 0))[0]
    assert green[0][1] == (0.0, 1.0, 0.0)  # the layer's colour


def test_timeline_notes_many_are_fast():
    import time
    notes = [(i * 0.01, i * 0.01 + 0.2, 40 + i % 40, (1, 0, 0), f"L{i % 5}", i % 127)
             for i in range(20000)]
    data = {"notes": notes, "low": 36, "high": 84}
    began = time.perf_counter()
    parts = timeline.note_geometry(data, 0.0, 24.0, lambda f: np.asarray(f) * 2.0, 10 ** 6,
                                   0.0, 74.0)
    assert time.perf_counter() - began < 1.0
    assert sum(len(v) for p, v, *_ in parts if p == "TRIS") >= 20000 * 6


def test_envelope_applies_volume_and_pan():
    audio = np.ones((44100, 2), dtype=np.float32)
    env = mixer.Envelope(rate=10.0, volume=np.linspace(0.0, 1.0, 11), pan=np.full(11, -1.0))
    out = mixer.apply_envelope(audio, 44100, env)
    assert out[0, 0] == pytest.approx(0.0, abs=1e-3)
    assert out[-1, 0] == pytest.approx(1.0, abs=1e-3)
    assert np.all(out[:, 1] == 0.0)  # all to the left
    assert repr(env) == repr(mixer.Envelope(rate=10.0, volume=np.linspace(0.0, 1.0, 11),
                                            pan=np.full(11, -1.0)))
    assert not mixer.Envelope(rate=10.0)


def _stroke_line(x0, x1, z, layer="L"):
    x = np.linspace(x0, x1, 30)
    return interpret.StrokeData(x=x, z=np.full(30, z), radius=np.full(30, 0.05),
                                opacity=np.ones(30), color=np.zeros((30, 4)),
                                softness=0.0, instrument="SINE", layer=layer)


def test_render_with_an_envelope_follows_it():
    spec = interpret.BoardSpec()
    mapping = interpret.Mapping()
    layer = mixer.LayerInput(name="L", strokes=[_stroke_line(0.0, spec.length * spec.seconds_width
                                                             * 0.99, 1.0)])
    plain = mixer.render([layer], spec, mapping, 22050, master_fx=None)
    rate = 10.0
    count = int(spec.length * rate) + 2
    half = np.where(np.arange(count) / rate < spec.length / 2, 1.0, 0.0)
    faded = mixer.render([replace(layer, envelope=mixer.Envelope(rate=rate, volume=half))],
                         spec, mapping, 22050, master_fx=None)
    assert faded.key != plain.key
    n = len(faded.audio)
    first = np.abs(faded.audio[: n // 2 - 2205]).max()
    second = np.abs(faded.audio[n // 2 + 2205: n - 4410]).max()
    assert first > 0.01 and second < first * 0.05


def _auto(fn, seconds=4.0, rate=50.0):
    t = np.arange(int(seconds * rate) + 2) / rate
    return effects.Automation(rate, fn(t))


def _rms(audio, start, stop, rate=SR):
    part = np.asarray(audio[int(start * rate):int(stop * rate)], dtype=np.float64)
    return float(np.sqrt(np.mean(part ** 2))) if len(part) else 0.0


def test_automation_is_a_hashable_curve():
    a = _auto(lambda t: t / 4.0)
    b = _auto(lambda t: t / 4.0)
    assert a == b and hash(a) == hash(b) and repr(a) == repr(b)
    assert a != _auto(lambda t: t / 8.0)
    assert round(a, 4) is a  # the keys that round numbers keep the curve
    assert a.low == 0.0 and a.high > 1.0
    # One value per sample, linear between the curve's samples, last value past the end.
    values = a.sample(4, 50.0, offset=1.0)
    assert values == pytest.approx([0.25, 0.255, 0.26, 0.265])
    assert a.sample(1, 50.0, offset=100.0)[0] == pytest.approx(a.values[-1])
    fx = mixer.LayerFx(lofi=a)
    assert effects.is_animated(fx) and not effects.is_animated(mixer.LayerFx())
    assert effects.is_animated((0.0, 0.75, 0.35, 0.0, 0.5, a))
    assert repr(a) in repr(fx)
    from dataclasses import astuple
    assert astuple(fx)[5] is a  # not copied (lofi: the sixth field)


def test_flat_automation_sounds_like_the_number():
    rng = np.random.default_rng(3)
    dry = (rng.normal(0.0, 0.2, (SR, 2))).astype(np.float32)
    flat = lambda v: _auto(lambda t: np.full(len(t), v), seconds=3.0)  # noqa: E731
    plain = effects.delay(dry, SR, 0.25, 0.4, 0.5)
    curve = effects.delay(dry, SR, flat(0.25), flat(0.4), flat(0.5))
    assert len(curve) >= len(plain)
    assert np.abs(curve[:len(plain)] - plain).max() < 1e-3
    plain = effects.reverb(dry, SR, 0.5, 0.5)
    curve = effects.reverb(dry, SR, flat(0.5), flat(0.5))
    assert len(curve) == len(plain)
    assert np.abs(curve - plain).max() < 1e-4
    plain = effects.lofi(dry, SR, 0.6)
    curve = effects.lofi(dry, SR, flat(0.6))
    assert np.abs(curve - plain).max() < 1e-4


def test_automated_mix_is_heard_only_where_it_is_up():
    """Echo and reverb are sends: what enters while the mix is 0 has no echo."""
    tone = np.zeros((3 * SR, 2), dtype=np.float32)
    for start in (0.2, 1.7):  # two clicks, one with the mix down, one with it up
        tone[int(start * SR):int(start * SR) + 200] = 0.8
    up_late = _auto(lambda t: np.where(t < 1.5, 0.0, 1.0))
    out = effects.delay(tone, SR, 0.3, 0.0, up_late)
    assert _rms(out, 0.45, 0.6) < 1e-6  # the first click: no echo
    assert _rms(out, 1.95, 2.1) > 0.01  # the second: its echo 0.3 s later
    out = effects.reverb(tone, SR, up_late, 0.3)
    assert _rms(out, 0.25, 1.4) < 1e-6
    assert _rms(out, 1.75, 2.5) > 1e-3


def test_automated_lofi_leaves_the_sound_alone_where_it_is_zero():
    t = np.arange(2 * SR) / SR
    dry = np.stack([0.3 * np.sin(2 * np.pi * 440 * t)] * 2, axis=1).astype(np.float32)
    amount = _auto(lambda t: np.where(t < 1.0, 0.0, 1.0), seconds=2.0)
    out = effects.lofi(dry, SR, amount)
    assert np.array_equal(out[:int(0.98 * SR)], dry[:int(0.98 * SR)])
    assert np.abs(out[int(1.1 * SR):] - dry[int(1.1 * SR):]).max() > 0.01
    # The offset moves the curve: from second 1 it is crushed from the first sample.
    shifted = effects.lofi(dry, SR, amount, offset=1.0)
    assert np.abs(shifted[:SR // 2] - dry[:SR // 2]).max() > 0.01


def test_automated_delay_time_bends_the_echo():
    t = np.arange(2 * SR) / SR
    dry = np.stack([0.3 * np.sin(2 * np.pi * 440 * t)] * 2, axis=1).astype(np.float32)
    dry[SR:] = 0.0
    sweep = _auto(lambda t: 0.2 + 0.2 * t, seconds=4.0)  # the echo gets later and later
    out = effects.delay(dry, SR, sweep, 0.0, 1.0, ping_pong=False)
    # The echo of a tone read by a moving head is lower: count its zero crossings.
    echo = out[int(1.25 * SR):int(1.35 * SR), 0]
    crossings = np.count_nonzero(np.diff(np.signbit(echo)))
    assert 0 < crossings < 0.1 * 2 * 440 * 0.9


def test_automated_reverb_size_blends_the_rooms():
    tone = np.zeros((2 * SR, 2), dtype=np.float32)
    tone[:200] = 0.8
    tone[SR:SR + 200] = 0.8
    second = tone.copy()
    second[:SR] = 0.0
    small, big = effects.reverb(tone, SR, 1.0, 0.0), effects.reverb(second, SR, 1.0, 1.0)
    grows = _auto(lambda t: np.where(t < 0.9, 0.0, 1.0), seconds=2.0)
    out = effects.reverb(tone, SR, 1.0, grows)
    # The first click rings like the small room, the second like the big one.
    assert np.abs(out[:int(0.9 * SR)] - small[:int(0.9 * SR)]).max() < 1e-4
    assert _rms(out, 1.6, 2.5) == pytest.approx(_rms(big, 1.6, 2.5), rel=0.1)


def test_render_with_an_animated_effect_follows_it():
    spec = interpret.BoardSpec()
    mapping = interpret.Mapping()
    layer = mixer.LayerInput(name="L", strokes=[_stroke_line(0.0, spec.length * spec.seconds_width
                                                             * 0.99, 1.0)])
    plain = mixer.render([layer], spec, mapping, 22050, master_fx=None)
    crushed = _auto(lambda t: np.where(t < spec.length / 2, 0.0, 1.0), seconds=spec.length)
    fx = mixer.LayerFx(lofi=crushed)
    animated = mixer.render([replace(layer, fx=fx)], spec, mapping, 22050, master_fx=None)
    assert animated.key != plain.key
    n = len(plain.audio)
    first = slice(2205, n // 2 - 2205)
    second = slice(n // 2 + 2205, n - 4410)
    assert np.abs(animated.audio[first] - plain.audio[first]).max() < 1e-4
    assert np.abs(animated.audio[second] - plain.audio[second]).max() > 0.01
    # Another moment of the curve is another sound (a repetition of a section).
    later = mixer.render([replace(layer, fx=fx)], spec, mapping, 22050, master_fx=None,
                         time_offset=spec.length / 2)
    assert later.key != animated.key
    # A plain layer ignores the moment: same key, the cache is shared.
    assert mixer.render([layer], spec, mapping, 22050, master_fx=None,
                        time_offset=3.0).key == plain.key
    # Instrument effects (on the strokes) follow their curve too.
    stroke = replace(layer.strokes[0], fx=astuple_fx(fx))
    inst = mixer.render([replace(layer, strokes=[stroke])], spec, mapping, 22050,
                        master_fx=None)
    assert np.abs(inst.audio[first] - plain.audio[first]).max() < 1e-4
    assert np.abs(inst.audio[second] - plain.audio[second]).max() > 0.01


def astuple_fx(fx):
    from dataclasses import astuple
    return astuple(fx)


def test_preview_gives_the_notes_of_the_render():
    spec = interpret.BoardSpec()
    mapping = interpret.Mapping()
    strokes = [_stroke_line(0.1, 1.0, 1.0), _stroke_line(1.2, 2.0, 1.6)]
    for mode in ("QUANTIZED", "LEGATO"):
        layer = mixer.LayerInput(name="L", strokes=strokes, mode=mode, canon_voices=2,
                                 canon_delay=0.5, canon_transpose=5)
        result = mixer.render([layer], spec, mapping, 22050)
        notes, curves = mixer.preview([layer], spec, mapping)
        key = lambda n: (round(n.start, 3), n.pitch)  # noqa: E731
        assert sorted(map(key, notes)) == sorted(map(key, result.notes))
        assert len(curves) == len(result.curves)
        assert all(curve[3] == "L" for curve in curves + result.curves)


# --- 0.0.4 ---------------------------------------------------------------------

def test_midi_roundtrip():
    notes = [interpret.MidiNote(0.0, 0.5, 60, 100), interpret.MidiNote(0.5, 1.5, 64, 80)]
    drums = [interpret.MidiNote(1.0, 1.1, 36, 120)]
    data = midi.build_midi([{"name": "Melodia", "program": 48, "notes": notes},
                            {"name": "Batteria", "program": -1, "notes": drums}], 90)
    tracks, bpm = midi.parse_midi(data)
    assert bpm == pytest.approx(90.0, abs=0.01)
    melody = next(t for t in tracks if t["name"] == "Melodia")
    assert melody["program"] == 48
    assert [(round(a, 3), round(b, 3), p, v) for a, b, p, v in melody["notes"]] == [
        (0.0, 0.5, 60, 100), (0.5, 1.5, 64, 80)]
    assert next(t for t in tracks if t["name"] == "Batteria")["program"] == -1


def test_midi_parser_rejects_garbage():
    with pytest.raises(midi.MidiError):
        midi.parse_midi(b"not a midi file")


def test_general_midi_mapping():
    assert synth.instrument_for_program(40, recorded=False) == "STRINGS"
    assert synth.instrument_for_program(80, recorded=False) == "SQUARE"
    assert synth.instrument_for_program(-1, 36) == "KICK"
    assert synth.instrument_for_program(-1, 42) == "HIHAT"
    assert synth.instrument_for_program(-1, 81, recorded=False) == "DRUM"


def test_sample_instrument_follows_the_pitch():
    rate = 22050
    tone = np.sin(2 * np.pi * 440 * np.arange(rate) / rate).astype(np.float32)  # A4
    synth.register_sample("test-a4", tone, rate, 69, True)
    up = voice(synth.SAMPLE_PREFIX + "test-a4", 81)  # one octave up
    _o, buf = synth.render_voice(up, SR)
    assert dominant_frequency(buf[: SR // 2, 0]) == pytest.approx(880.0, rel=0.02)
    missing = voice(synth.SAMPLE_PREFIX + "nothing", 69)
    assert not np.any(synth.render_voice(missing, SR)[1])


def test_instrument_effects_change_only_their_strokes():
    spec = interpret.BoardSpec(length=4.0)
    dry = stroke((1.0, 1.2), (5, 5))
    wet = stroke((1.0, 1.2), (5, 5))
    wet.fx = (0.0, 0.75, 0.35, 0.8, 0.9, 0.0)  # big reverb
    a = mixer.render([mixer.LayerInput("L", [dry])], spec, interpret.Mapping(), SR)
    b = mixer.render([mixer.LayerInput("L", [wet])], spec, interpret.Mapping(), SR)
    assert a.key != b.key
    tail = slice(int(2.0 * SR), int(3.0 * SR))
    assert np.abs(b.audio[tail]).max() > 10 * max(np.abs(a.audio[tail]).max(), 1e-6)


def test_legato_is_one_voice_that_slides_between_scale_notes():
    rising = stroke((0.0, 2.0), (C4_ROW, C4_ROW + 4))
    res = interpret.interpret_stroke(rising, free_spec(scale="MAJOR"), interpret.Mapping(),
                                     mode="LEGATO", glide=0.2)
    assert len(res.voices) == 1  # no new attack between notes
    pitch = res.voices[0].pitch
    assert pitch[0] == pytest.approx(60, abs=0.01) and pitch[-1] == pytest.approx(64, abs=0.01)
    assert np.all(np.diff(pitch) >= -1e-9)  # it only slides upwards
    assert np.any(np.abs(pitch - np.round(pitch)) > 0.2)  # glides between the notes
    assert [n.pitch for n in res.notes] == [60, 62, 64]  # but the notes are the scale's
    quick = interpret.interpret_stroke(rising, free_spec(scale="MAJOR"), interpret.Mapping(),
                                       mode="LEGATO", glide=0.01)
    held = lambda v: np.mean(np.abs(v.pitch - np.round(v.pitch)) < 0.05)
    assert held(quick.voices[0]) > held(res.voices[0])  # shorter glide = longer held notes


# --- 0.0.5: instrument libraries -------------------------------------------------------

import sf2_fixture  # noqa: E402
from grease_pencil_to_music import libraries  # noqa: E402


def test_sf2_presets_and_zones(tmp_path):
    path = tmp_path / "test.sf2"
    sf2_fixture.write_sf2(path)
    font = libraries.read_sf2(path)
    assert font.preset_list() == [(0, 0, 5, "Sine Test")]
    zones = font.zones(0)
    assert len(zones) == 1
    zone = zones[0]
    assert (zone.lo, zone.hi, zone.root, zone.loop) == (0, 127, 69.0, True)
    assert 0 < zone.loop_start < zone.loop_end <= len(zone.data)


def test_sf2_instrument_plays_in_tune_and_loops(tmp_path):
    path = tmp_path / "test.sf2"
    sf2_fixture.write_sf2(path)
    synth.register_zones("test-sf2", libraries.read_sf2(path).zones(0))
    long_note = voice(synth.LIBRARY_PREFIX + "test-sf2", 81, duration=3.0)
    _o, buf = synth.render_voice(long_note, SR)
    assert dominant_frequency(buf[: SR // 2, 0]) == pytest.approx(880.0, rel=0.02)
    # The sample lasts < 1 s at this pitch: the loop keeps the note sounding.
    assert np.abs(buf[int(2.5 * SR):int(2.8 * SR)]).max() > 0.1


def test_sf2_rejects_other_files(tmp_path):
    path = tmp_path / "bad.sf2"
    path.write_bytes(b"RIFF\0\0\0\0WAVE")
    with pytest.raises(libraries.LibraryError):
        libraries.read_sf2(path)
    # A SoundFont missing one of its tables: a clear error, not a KeyError.
    good = tmp_path / "good.sf2"
    sf2_fixture.write_sf2(good)
    path.write_bytes(good.read_bytes().replace(b"igen", b"junk"))
    with pytest.raises(libraries.LibraryError):
        libraries.read_sf2(path)


def test_sfz_regions_inheritance_and_note_names(tmp_path):
    assert libraries.sfz_key("c4") == 60 and libraries.sfz_key("a#3") == 58
    assert libraries.sfz_key("db4") == 61 and libraries.sfz_key("72") == 72
    regions = libraries.parse_sfz("<group> loop_mode=no_loop <region> sample=x y.wav key=60")
    assert regions == [{"loop_mode": "no_loop", "sample": "x y.wav", "key": "60"}]
    zones = libraries.sfz_zones(str(sf2_fixture.write_sfz(tmp_path)), sf2_fixture.read_wav)
    assert [(z.lo, z.hi, z.root) for z in zones] == [(36, 59, 57.0), (60, 127, 69.0)]
    synth.register_zones("test-sfz", zones)
    _o, low = synth.render_voice(voice(synth.LIBRARY_PREFIX + "test-sfz", 57), SR)
    _o, high = synth.render_voice(voice(synth.LIBRARY_PREFIX + "test-sfz", 76), SR)
    assert dominant_frequency(low[: SR // 2, 0]) == pytest.approx(220.0, rel=0.02)
    assert dominant_frequency(high[: SR // 2, 0]) == pytest.approx(659.3, rel=0.02)


def test_midi_input_decoding():
    from grease_pencil_to_music import midi_input
    assert midi_input.decode([0x90, 60, 100]) == ("on", 60, 100)
    assert midi_input.decode([0x93, 61, 1]) == ("on", 61, 1)  # any channel
    assert midi_input.decode([0x90, 60, 0]) == ("off", 60, 0)  # note on, velocity 0
    assert midi_input.decode([0x80, 60, 64]) == ("off", 60, 0)
    assert midi_input.decode([0xB0, 64, 127]) == ("sustain", 0, 127)
    assert midi_input.decode([0xB0, 7, 127]) is None  # other controllers ignored
    assert midi_input.decode([0xF8]) is None  # clock
    assert midi_input.decode(None) is None


def test_midi_input_raw_messages():
    from grease_pencil_to_music import midi_input
    assert midi_input.raw([0xB3, 74, 100]) == (0xB0, 3, 74, 100)  # CC on channel 4
    assert midi_input.raw([0x99, 36, 0]) == (0x80, 9, 36, 0)  # velocity 0 = off
    assert midi_input.raw([0xC0, 5]) == (0xC0, 0, 5, 0)  # program change: two bytes
    assert midi_input.raw([0xF8]) is None and midi_input.raw([]) is None


def test_midi_transport_buttons():
    """Play, stop, record: MIDI Machine Control or the real-time Start / Stop bytes."""
    from grease_pencil_to_music import midi_input
    assert midi_input.transport([0xF0, 0x7F, 0x7F, 0x06, 0x02, 0xF7]) == midi_input.MMC_PLAY
    assert midi_input.transport([0xF0, 0x7F, 0x00, 0x06, 0x01, 0xF7]) == midi_input.MMC_STOP
    assert midi_input.transport([0xF0, 0x7F, 0x7F, 0x06, 0x09, 0xF7]) == midi_input.MMC_PAUSE
    assert midi_input.transport([0xFA]) == midi_input.MMC_PLAY
    assert midi_input.transport([0xFC]) == midi_input.MMC_STOP
    assert midi_input.transport([0xF8]) is None and midi_input.transport([0xB0, 7, 1]) is None
    assert midi_input.transport([0xF0, 0x43, 0x10, 0x4C, 0x00, 0xF7]) is None  # other SysEx


def test_midi_sibling_ports_of_one_device():
    """The transport often comes on the device's second port: it is opened too."""
    from grease_pencil_to_music import midi_input
    for name in ("Launchkey Mini MK3 MIDI Port", "Launchkey Mini MK3 DAW Port",
                 "MIDIIN2 (Launchkey Mini MK3)",
                 "Launchkey Mini MK3:Launchkey Mini MK3 DAW 20:1"):
        assert midi_input.device_stem(name) == "Launchkey Mini MK3"
    ports = ["Launchkey Mini MK3", "MIDIIN2 (Launchkey Mini MK3)", "nanoKONTROL2"]
    assert midi_input.sibling_ports("Launchkey Mini MK3", ports) == \
        ["MIDIIN2 (Launchkey Mini MK3)"]
    assert midi_input.sibling_ports("nanoKONTROL2", ports) == []


def test_midi_port_shared_between_readers(monkeypatch):
    """The keyboard mode and the controller read the same open port, each its own
    queue; the last one to leave closes it (Windows opens a port only once)."""
    from grease_pencil_to_music import midi_input
    opened = []

    class FakeMidi:
        def __init__(self):
            self.queue = []

        def get_message(self):
            return self.queue.pop(0) if self.queue else None

    class FakeInput:
        def __init__(self, pattern=""):
            self.midi, self.name, self.closed = FakeMidi(), pattern or "Pad", False
            opened.append(self)

        def close(self):
            self.closed = True

    monkeypatch.setattr(midi_input, "Input", FakeInput)
    monkeypatch.setattr(midi_input, "_shared", {"input": None, "pattern": None, "queues": {}})
    first = midi_input.acquire("controller")
    assert midi_input.acquire("keyboard") is first and len(opened) == 1
    first.midi.queue += [[0xB0, 74, 1], [0x90, 60, 90]]
    assert midi_input.messages("controller") == [(0xB0, 74, 1), (0x90, 60, 90)]
    assert midi_input.messages("controller") == []
    assert midi_input.messages("keyboard") == [(0xB0, 74, 1), (0x90, 60, 90)]
    midi_input.release("keyboard")
    assert not first.closed and midi_input.owners() == {"controller"}
    second = midi_input.acquire("controller", "Altro")  # alone: it may change port
    assert first.closed and second is not first and midi_input.shared_name() == "Altro"
    midi_input.release("controller")
    assert second.closed and midi_input.shared_name() == ""


def test_sections_repeat_each_loop_until_the_next_one():
    def part(pitch):
        return mixer.render([mixer.LayerInput("L", [stroke((0.5, 1.0), (pitch, pitch))])],
                            free_spec(length=2.0), interpret.Mapping(), SR, loop=False)

    first, second = part(C4_ROW), part(C4_ROW + 4)
    joined = mixer.sequence([(0.0, 5.0, first), (5.0, 7.0, second)], 2.0, SR)
    assert joined.duration == 7.0 and joined.sections == (0.0, 5.0)
    assert len(joined.audio) == 7 * SR
    assert [(n.pitch, n.start) for n in joined.notes] == [
        (60, 0.5), (60, 2.5), (60, 4.5), (64, 5.5)]
    rms = [float(np.sqrt(np.mean(joined.audio[int(t * SR):int((t + 0.3) * SR)] ** 2)))
           for t in (0.6, 1.6, 2.6, 4.6, 5.1, 5.6)]
    assert rms[0] > 0.01 and rms[2] > 0.01 and rms[3] > 0.01 and rms[5] > 0.01
    assert rms[1] < rms[0] * 0.2 and rms[4] < rms[0] * 0.2
    # A section shorter than a loop cuts its repetition (fading) and its notes.
    short = mixer.sequence([(0.0, 0.75, first), (0.75, 2.75, second)], 2.0, SR)
    assert [(n.pitch, n.start, n.end) for n in short.notes][0] == (60, 0.5, 0.75)
    assert mixer.sequence([(0.0, 5.0, first)], 2.0, SR).key != joined.key


def test_canon_repeats_the_layer_in_later_transposed_voices():
    line = stroke((0.5, 1.0), (C4_ROW, C4_ROW))
    spec, mapping = free_spec(length=2.0), interpret.Mapping()
    plain = mixer.render([mixer.LayerInput("L", [line])], spec, mapping, SR)
    canon = mixer.render([mixer.LayerInput("L", [line], canon_voices=3, canon_delay=1.0,
                                           canon_transpose=12)], spec, mapping, SR)
    # Third voice enters at 2.5 s: in a 2 s loop it wraps to 0.5 s.
    assert sorted((n.pitch, n.start) for n in canon.notes) == [(60, 0.5), (72, 1.5),
                                                               (84, 0.5)]
    assert canon.key != plain.key and canon.voice_count == 3 * plain.voice_count
    window = slice(int(1.6 * SR), int(1.9 * SR))
    assert np.abs(plain.audio[window]).max() < 0.01 < np.abs(canon.audio[window]).max()
    flat = mixer.render([mixer.LayerInput("L", [line], canon_voices=2, canon_delay=1.0)],
                        spec, mapping, SR, loop=False)
    assert [(n.pitch, n.start) for n in flat.notes] == [(60, 0.5), (60, 1.5)]


def test_gesture_mode_follows_the_drawing_speed():
    # A vertical stroke (C4 up to G4) drawn in one second: a rising scale run.
    n = 100
    rising = interpret.StrokeData(
        x=np.full(n, 1.0), z=(np.linspace(C4_ROW, C4_ROW + 7, n) + 0.5) * H,
        radius=np.full(n, 0.02), opacity=np.ones(n), instrument="SINE", layer="L1",
        times=np.linspace(0.0, 1.0, n))
    spec, mapping = interpret.BoardSpec(time_grid="1_16", min_note=0.05), interpret.Mapping()
    result = interpret.interpret_stroke(rising, spec, mapping, "GESTURE")
    assert [n.pitch for n in result.notes] == list(range(60, 68))
    assert result.notes[0].start == pytest.approx(1.0, abs=0.01)
    assert result.notes[-1].end == pytest.approx(2.0, abs=0.02)
    # The same horizontal stroke drawn slowly lasts longer than drawn fast.
    flat = stroke((1.0, 1.5), (C4_ROW, C4_ROW), n=n)
    flat.times = np.linspace(0.0, 2.0, n)
    note = interpret.interpret_stroke(flat, spec, mapping, "GESTURE").notes[0]
    assert (note.start, round(note.end, 2)) == (1.0, 3.0)
    # Without drawing time (script, MIDI import): read as "Quantizzata".
    flat.times = np.zeros(n)
    assert interpret.interpret_stroke(flat, spec, mapping, "GESTURE").notes == \
        interpret.interpret_stroke(flat, spec, mapping, "QUANTIZED").notes


# --- 0.0.6: five readings, legato across strokes, robust rendering ---------------------

def test_optical_legato_reads_each_stroke_like_optical():
    line = stroke((1.0, 2.0), (C4_ROW, C4_ROW + 3))
    optical = interpret.interpret_stroke(line, free_spec(), interpret.Mapping(), "OPTICAL")
    joined = interpret.interpret_stroke(line, free_spec(), interpret.Mapping(), "OPTICAL_LEGATO")
    assert len(joined.voices) == 1 and joined.voices[0].glide
    assert np.allclose(joined.voices[0].pitch, optical.voices[0].pitch)


def test_legato_join_glides_through_the_gap():
    spec, mapping = free_spec(), interpret.Mapping()
    first = interpret.interpret_stroke(stroke((1.0, 1.5), (C4_ROW, C4_ROW)), spec, mapping,
                                       "OPTICAL").voices[0]
    second = interpret.interpret_stroke(stroke((1.8, 2.3), (C4_ROW + 4, C4_ROW + 4)), spec,
                                        mapping, "OPTICAL").voices[0]
    far = interpret.interpret_stroke(stroke((5.0, 5.5), (C4_ROW, C4_ROW)), spec, mapping,
                                     "OPTICAL").voices[0]
    joined = interpret.legato_join([second, far, first], gap=0.5)
    assert [sorted(m) for m, _v in joined] == [[0, 2], [1]]  # the far one stays alone
    voice = joined[0][1]
    assert voice.start == pytest.approx(1.0) and voice.duration == pytest.approx(1.3, abs=0.01)
    times = voice.start + np.arange(len(voice.pitch)) / interpret.CONTROL_RATE
    gap = (times > 1.55) & (times < 1.75)
    assert voice.pitch[0] == pytest.approx(60, abs=0.05)
    assert voice.pitch[-1] == pytest.approx(64, abs=0.05)
    assert np.all(np.diff(voice.pitch[gap]) > 0)  # slides up through the pause
    assert np.all(voice.amp[gap] > 0)  # and keeps sounding
    # Different instruments and percussion never join.
    drum = replace(second, instrument="KICK")
    melodic = lambda v: not synth.get_instrument(v.instrument).percussive  # noqa: E731
    assert len(interpret.legato_join([first, drum], 1.0, melodic)) == 2
    assert len(interpret.legato_join([first, replace(second, instrument="SAW")], 1.0)) == 2


def test_legato_layers_join_strokes_in_the_mix():
    spec = free_spec(length=4.0, bpm=120.0)
    strokes = [stroke((0.5, 1.0), (C4_ROW, C4_ROW)), stroke((1.2, 1.7), (C4_ROW + 2, C4_ROW + 2))]
    loose = mixer.render([mixer.LayerInput("L", strokes, mode="OPTICAL")], spec,
                         interpret.Mapping(), SR)
    joined = mixer.render([mixer.LayerInput("L", strokes, mode="OPTICAL_LEGATO")], spec,
                          interpret.Mapping(), SR)
    apart = mixer.render([mixer.LayerInput("L", strokes, mode="OPTICAL_LEGATO",
                                           legato_gap=0.2)], spec, interpret.Mapping(), SR)
    assert loose.voice_count == 2 and joined.voice_count == 1 and apart.voice_count == 2
    assert len(joined.notes) == len(loose.notes)  # MIDI keeps every note
    pause = slice(int(1.08 * SR), int(1.12 * SR))  # between the strokes (after the release)
    assert np.abs(joined.audio[pause]).max() > 5 * max(np.abs(loose.audio[pause]).max(), 1e-4)
    assert joined.key != loose.key != apart.key
    quantized = mixer.render([mixer.LayerInput("L", strokes, mode="LEGATO")], spec,
                             interpret.Mapping(), SR)
    assert quantized.voice_count == 1


def _energy_at(audio, midi_pitch, t0, t1):
    """Spectral energy around ``midi_pitch`` between ``t0`` and ``t1`` seconds."""
    seg = audio[int(t0 * SR):int(t1 * SR)].mean(axis=1)
    spectrum = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    freqs = np.fft.rfftfreq(len(seg), 1.0 / SR)
    f = music.midi_to_freq(midi_pitch)
    return float(spectrum[(freqs > f * 0.94) & (freqs < f * 1.06)].sum())


@pytest.mark.parametrize("mode", ["QUANTIZED", "LEGATO", "OPTICAL", "OPTICAL_LEGATO",
                                  "GESTURE"])
@pytest.mark.parametrize("instrument", ["SINE", "STRINGS"])
def test_overlapping_strokes_sound_together(mode, instrument):
    # 0.0.39: a low stroke and a high one drawn over each other (same layer, same
    # instrument) are both heard. In the legato readings the high one used to cut the low.
    spec = free_spec(length=4.0, bpm=120.0)
    low = stroke((0.5, 2.5), (0, 0), instrument=instrument)  # C3, long
    high = stroke((1.0, 2.0), (33, 33), instrument=instrument)  # A5, over it
    alone = mixer.render([mixer.LayerInput("L", [low], mode=mode)], spec,
                         interpret.Mapping(), SR, loop=False)
    both = mixer.render([mixer.LayerInput("L", [low, high], mode=mode)], spec,
                        interpret.Mapping(), SR, loop=False)
    assert both.voice_count == 2
    assert _energy_at(both.audio, 48, 1.2, 1.8) == pytest.approx(
        _energy_at(alone.audio, 48, 1.2, 1.8), rel=0.05)
    assert _energy_at(both.audio, 81, 1.2, 1.8) > 0.1 * _energy_at(both.audio, 48, 1.2, 1.8)


def test_legato_groups_keep_overlapping_lines_apart():
    spec, mapping = free_spec(), interpret.Mapping()

    def voice(xs, row):
        return interpret.interpret_stroke(stroke(xs, (row, row)), spec, mapping,
                                          "OPTICAL").voices[0]

    # Two lines drawn as pieces: a low one (C4) and a high one (C5) at the same time.
    low1, low2 = voice((0.0, 1.0), C4_ROW), voice((1.2, 2.0), C4_ROW + 2)
    high1, high2 = voice((0.1, 0.9), C4_ROW + 12), voice((1.1, 2.1), C4_ROW + 14)
    groups = interpret.legato_groups([low1, high1, low2, high2], gap=0.5)
    assert sorted(sorted(g) for g in groups) == [[0, 2], [1, 3]]  # each line glides on
    joined = interpret.legato_join([low1, high1, low2, high2], gap=0.5)
    assert len(joined) == 2 and all(v.glide for _m, v in joined)
    # Strokes one after the other still become one voice, even overlapping a tiny bit.
    touching = voice((0.97, 1.5), C4_ROW + 4)
    assert interpret.legato_groups([low1, touching], gap=0.5) == [[0, 1]]
    overlapping = voice((0.5, 1.5), C4_ROW + 4)
    assert len(interpret.legato_groups([low1, overlapping], gap=0.5)) == 2


def test_plucked_sounds_hold_the_optical_glide():
    rising = stroke((0.0, 2.0), (C4_ROW, C4_ROW + 12))
    res = interpret.interpret_stroke(rising, free_spec(), interpret.Mapping(), "OPTICAL")
    voice = replace(res.voices[0], instrument="PLUCK")
    _o, held = synth.render_voice(voice, SR)
    _o, plain = synth.render_voice(replace(voice, glide=False), SR)
    late = slice(int(1.6 * SR), int(1.9 * SR))
    assert np.abs(held[late]).max() > 3 * np.abs(plain[late]).max()
    # The held tone follows the line: an octave higher at the end than at the start.
    early = held[int(0.2 * SR):int(0.45 * SR), 0]
    end = held[int(1.6 * SR):int(1.85 * SR), 0]
    assert dominant_frequency(end) > 1.6 * dominant_frequency(early)


def test_one_broken_voice_does_not_silence_the_mix(monkeypatch):
    mixer.clear_cache()
    spec = free_spec(length=4.0)
    good = stroke((0.5, 1.0), (C4_ROW, C4_ROW))
    bad = stroke((2.0, 2.5), (C4_ROW, C4_ROW), instrument="SAW")
    real = synth.render_voice

    def flaky(voice, *args):
        if voice.instrument == "SAW":
            raise ValueError("broken")
        return real(voice, *args)

    monkeypatch.setattr(synth, "render_voice", flaky)
    result = mixer.render([mixer.LayerInput("L", [good, bad])], spec, interpret.Mapping(), SR)
    assert result.errors == 1 and result.voice_count == 1
    assert np.abs(result.audio[int(0.6 * SR):int(0.9 * SR)]).max() > 0.01
    monkeypatch.setattr(synth, "render_voice", real)  # fixed: rendered again, not cached
    again = mixer.render([mixer.LayerInput("L", [good, bad])], spec, interpret.Mapping(), SR)
    assert again.errors == 0 and again.voice_count == 2


def test_cache_is_limited_in_memory():
    cache = mixer._LRU(100, max_bytes=1000)
    for i in range(5):
        cache.put(i, np.zeros(100, dtype=np.float32))  # 400 bytes each
    assert len(cache.data) == 2 and cache.bytes == 800
    assert cache.get(4) is not None and cache.get(0) is None
    cache.put(4, np.zeros(10, dtype=np.float32))
    assert cache.bytes == 440



def test_mono_buffers_are_summed_on_both_channels():
    mono = np.array([1.0, 2.0, 3.0], dtype=np.float32)
    out = mixer._sum([(-1, mono), (2, np.ones((2, 2), np.float32))], 4, loop=True)
    assert out.tolist() == [[2.0, 2.0], [3.0, 3.0], [1.0, 1.0], [2.0, 2.0]]


def test_caches_are_limited_by_memory_not_by_a_few_entries():
    """Two compositions of 1500 strokes and 16 layers each: the entries must not run out
    before the memory does, or each render pushes the other composition out."""
    assert mixer._stroke_cache.size >= 2 * 1500 and mixer._interp_cache.size >= 2 * 1500
    for cache in (mixer._layer_cache, mixer._linear_cache):
        assert cache.size >= 2 * 16


def test_master_room_of_a_stem_is_cached_in_float32():
    mixer.clear_cache()
    settings = mixer.MasterFx(enabled=True, ambience=0.25, room="HALL")
    stem = np.random.default_rng(0).normal(0, 0.1, (4096, 2)).astype(np.float32)
    mixer.finish_stems([stem, stem * 0.5], SR, settings, True, want_stems=True,
                       keys=["a", "b"])
    assert mixer._linear_cache.data
    assert all(value[0].dtype == np.float32 for value, _w in mixer._linear_cache.data.values())

# --- sound while drawing (draw_sound, pure part) -----------------------------------

def test_draw_sound_tracker_follows_the_growing_stroke():
    from grease_pencil_to_music import draw_sound
    t = draw_sound.Tracker()
    k = ("comp", "L1", 1)
    assert t.update(k, 3, 10, 0.0) is None  # first look: nothing is heard
    assert t.update(k, 4, 1, 0.01) == "start"  # the pen touches the board
    assert t.update(k, 4, 5, 0.02) == "move"
    assert t.update(k, 4, 5, 0.1) is None  # held still for a moment
    assert t.update(k, 4, 9, 0.2) == "move"
    assert t.update(k, 4, 9, 0.2 + draw_sound.SILENCE_AFTER + 0.01) == "stop"
    assert t.update(k, 4, 9, 2.0) is None
    # undo or eraser: silence, never a note
    assert t.update(k, 5, 2, 3.0) == "start"
    assert t.update(k, 4, 9, 3.01) == "stop"
    assert t.update(k, 2, 9, 3.02) is None
    # another drawing: only look
    assert t.update(("comp", "L2", 2), 3, 4, 3.03) is None
    assert t.update(("comp", "L2", 2), 3, 6, 3.04) == "start"
    assert t.update(None, 0, 0, 3.05) == "stop"


def test_draw_sound_tip_pitch_follows_rows_scale_and_reading():
    from grease_pencil_to_music import draw_sound
    spec = interpret.BoardSpec(low_note=48, row_height=H, scale="MAJOR", root=0)
    rows = 36
    assert draw_sound.tip_pitch((12 + 0.5) * H, spec, "QUANTIZED", rows) == 60
    # C#4 snaps to the C major scale (ties go down)
    assert draw_sound.tip_pitch((13 + 0.5) * H, spec, "QUANTIZED", rows) == 60
    assert draw_sound.tip_pitch((14 + 0.5) * H, spec, "GESTURE", rows) == 62
    # optical: continuous, centred on the row
    assert draw_sound.tip_pitch((13 + 0.75) * H, spec, "OPTICAL", rows) == pytest.approx(61.25)
    assert draw_sound.tip_pitch(-0.01, spec, "QUANTIZED", rows) is None
    assert draw_sound.tip_pitch((rows + 0.5) * H, spec, "OPTICAL", rows) is None


def test_draw_sound_tip_volume_uses_thickness_only_when_mapped():
    from grease_pencil_to_music import draw_sound
    loud = draw_sound.tip_volume(0.04, 0.04, interpret.Mapping(thickness="VOLUME"))
    soft = draw_sound.tip_volume(0.01, 0.04, interpret.Mapping(thickness="VOLUME"))
    assert loud > soft > 0
    assert draw_sound.tip_volume(0.0, 0.04, interpret.Mapping(thickness="VOLUME")) > 0
    assert draw_sound.tip_volume(0.01, 0.04, interpret.Mapping(thickness="NONE")) == loud


# --- New instruments, harmony and master bus -----------------------------------------

@pytest.mark.parametrize("ident", ["EPIANO", "MARIMBA", "PAD", "BASS", "OPENHAT", "RIM",
                                   "SHAKER"])
def test_new_instruments_render(ident):
    interp = interpret.interpret_stroke(stroke((1.0, 2.0), (C4_ROW, C4_ROW), instrument=ident),
                                        free_spec(), interpret.Mapping())
    offset, buf = synth.render_voice(interp.voices[0], SR)
    assert buf.shape[1] == 2 and np.all(np.isfinite(buf))
    assert 0.05 < float(np.max(np.abs(buf))) < 2.0


def test_new_instruments_in_midi_import():
    assert synth.instrument_for_program(0, recorded=False) == "EPIANO"
    assert synth.instrument_for_program(12, recorded=False) == "MARIMBA"
    assert synth.instrument_for_program(33, recorded=False) == "BASS"
    assert synth.instrument_for_program(89, recorded=False) == "PAD"
    assert synth.instrument_for_program(-1, 46) == "OPENHAT"
    assert synth.midi_drum_note("SHAKER", 60) == 70


def test_diatonic_shift_stays_in_scale():
    # C major: a third above C is E, above B is D, a sixth below E is G.
    assert music.diatonic_shift([60, 71], 2, "MAJOR", 0).tolist() == [64, 74]
    assert music.diatonic_shift([64], -5, "MAJOR", 0).tolist() == [55]
    # The fractional part (a glide) is kept.
    assert music.diatonic_shift([60.3], 2, "MAJOR", 0)[0] == pytest.approx(64.3)
    # A minor pentatonic: one step above A is C.
    assert music.diatonic_shift([57], 1, "PENTA_MINOR", 9).tolist() == [60]
    # The chromatic scale harmonizes in major.
    assert music.diatonic_shift([62], 2, "CHROMATIC", 0).tolist() == [65]


def test_harmony_adds_voices_and_notes():
    spec = free_spec(scale="MAJOR")
    layer = mixer.LayerInput("L1", [stroke((1.0, 2.0), (C4_ROW, C4_ROW))], harmony="TRIAD")
    result = mixer.render([layer], spec, interpret.Mapping(), SR)
    assert sorted(n.pitch for n in result.notes) == [60, 64, 67]
    assert result.voice_count == 3
    drums = mixer.LayerInput("L1", [stroke((1.0, 1.1), (C4_ROW, C4_ROW), instrument="KICK")],
                             harmony="TRIAD")
    assert len(mixer.render([drums], spec, interpret.Mapping(), SR).notes) == 1


def test_harmony_in_legato_keeps_voices_apart():
    spec = free_spec(scale="MAJOR")
    layer = mixer.LayerInput("L1", [stroke((1.0, 2.0), (C4_ROW, C4_ROW + 2))],
                             mode="LEGATO", harmony="THIRD")
    result = mixer.render([layer], spec, interpret.Mapping(), SR)
    assert result.voice_count == 2


def test_master_never_clips_and_loops_seamlessly():
    rng = np.random.default_rng(1)
    loud = (rng.uniform(-3.0, 3.0, (SR * 2, 2))).astype(np.float32)
    out = effects.master(loud, SR, ambience=0.3, loop=True)
    assert out.shape == loud.shape and np.all(np.isfinite(out))
    assert float(np.max(np.abs(out))) <= 10 ** (-1.0 / 20) + 1e-6
    # Quiet material passes almost untouched (no pumping below the threshold).
    t = np.arange(SR) / SR
    quiet = np.stack([0.05 * np.sin(2 * np.pi * 440 * t)] * 2, axis=1).astype(np.float32)
    calm = effects.master(quiet, SR, ambience=0.0, loop=True)
    assert np.max(np.abs(calm)) == pytest.approx(0.05 * effects.MASTER_MAKEUP, rel=0.1)


def test_master_on_render_and_key():
    spec = free_spec()
    strokes = [stroke((0.5 + 0.1 * k, 3.0), (C4_ROW + k, C4_ROW + k), radius=0.2)
               for k in range(12)]
    layer = mixer.LayerInput("L1", strokes)
    raw = mixer.render([layer], spec, interpret.Mapping(), SR, master_volume=2.0)
    done = mixer.render([layer], spec, interpret.Mapping(), SR, master_volume=2.0,
                        master_fx=mixer.MasterFx())
    assert raw.key != done.key
    assert float(np.max(np.abs(done.audio))) <= 0.9
    assert len(done.audio) == len(raw.audio)


# --- Web app project (.json) ----------------------------------------------------------------

def _web(**state):
    import json
    base = {"name": "T", "bpm": 120, "bars": 1, "low": 48, "octaves": 3, "scale": "MAJOR",
            "root": 0, "grid": 0.25, "strokes": [],
            "layers": [{"id": "a", "name": "A", "mode": "QUANTIZED"}]}
    base.update(state)
    return json.dumps({"app": web_project.APP_ID, "version": 3, "state": base})


def test_web_beat_follows_swing_and_the_ab_chain():
    tracks = {"KICK": {"p": [2] + [0] * 31, "pB": [0] * 32},
              "SNARE": {"p": [0] * 32, "pB": [0, 1] + [0] * 30}}
    beat = {"on": True, "steps": 16, "swing": 0.5, "ab": True,
            "chain": ["A", "B", "-"] + ["A"] * 29, "tracks": tracks}
    hits = web_project.beat_hits(beat, bars=4)
    # Bar 1 = A (kick), bar 2 = B (snare on the swung second 16th), bar 3 rests, bar 4 = A.
    assert hits == [(0.0, "KICK", 1.0), (4.25 + 0.0625, "SNARE", 0.7), (12.0, "KICK", 1.0)]
    assert web_project.beat_hits({**beat, "on": False}, bars=4) == []



def test_web_beat_long_loop_and_track_swing():
    # The long grid: a 2-bar loop over 4 bars, the hi-hat with its own swing.
    kick = [2] + [0] * 31
    hat = [0, 1] + [0] * 30
    beat = {"on": True, "steps": 32, "swing": 0.0, "ab": False,
            "tracks": {"KICK": {"p": kick}, "HAT": {"p": hat, "swing": 0.5}}}
    hits = web_project.beat_hits(beat, bars=4)
    assert [h for h in hits if h[1] == "KICK"] == [(0.0, "KICK", 1.0), (8.0, "KICK", 1.0)]
    assert [h[0] for h in hits if h[1] == "HAT"] == [0.25 + 0.0625, 8.25 + 0.0625]
    # longer than 32 steps: a 3-bar loop is read whole
    beat = {"on": True, "steps": 48, "tracks": {"KICK": {"p": [0] * 40 + [1]}}}
    assert web_project.beat_hits(beat, bars=3) == [(10.0, "KICK", 0.7)]


def test_web_several_beats_become_several_layers():
    available = set(synth.INSTRUMENT_BY_ID)
    one = {"on": True, "steps": 16, "tracks": {"KICK": {"p": [2] + [0] * 15}}, "name": "Groove"}
    two = {"on": True, "steps": 16, "tracks": {"SNARE": {"p": [0, 0, 0, 0, 1] + [0] * 11}}, "name": "Fill"}
    off = {"on": False, "steps": 16, "tracks": {"KICK": {"p": [1] * 16}}, "name": "Spento"}
    project = web_project.parse(_web(beats=[one, two, off]), available)
    names = [layer.name for layer in project.layers]
    assert "Groove" in names and "Fill" in names and "Spento" not in names

def test_web_key_changes_go_both_ways():
    import json
    available = set(synth.INSTRUMENT_BY_ID)
    keys = [{"bar": 1, "scale": "CHORD_MAJOR", "root": 0}, {"bar": 2.5, "scale": "CHORD_MINOR", "root": 9},
            {"bar": 3, "scale": "PENTA", "root": 7}, {"bar": "x", "scale": "NOPE", "root": 14}, "junk"]
    project = web_project.parse(_web(keys=keys, keysOn=True), available)
    assert project.use_key_changes
    assert project.key_changes == [(1.0, "CHORD_MAJOR", 0), (2.5, "CHORD_MINOR", 9),
                                   (3.0, "PENTA_MAJOR", 7), (1.0, "MAJOR", 2)]
    state = json.loads(web_project.dump(project))["state"]
    assert state["keysOn"] is True
    assert state["keys"][1] == {"bar": 2.5, "scale": "CHORD_MINOR", "root": 9}
    assert state["keys"][2]["scale"] == "PENTA"
    # off in the file, or no changes: off in the add-on, and nothing written back
    assert not web_project.parse(_web(keys=keys, keysOn=False), available).use_key_changes
    plain = web_project.parse(_web(), available)
    assert plain.key_changes == [] and not plain.use_key_changes
    assert "keys" not in json.loads(web_project.dump(plain))["state"]


def test_web_instruments_fall_back_when_the_addon_lacks_them():
    available = set(synth.INSTRUMENT_BY_ID)
    assert web_project.addon_instrument("GUITAR", available) == "PLUCK"
    assert web_project.addon_instrument("HAT", available) == "HIHAT"
    assert web_project.addon_instrument("PAD", {"STRINGS"}) == "STRINGS"
    assert web_project.addon_instrument("WAV:x", available) is None
    project = web_project.parse(_web(strokes=[
        {"id": "s", "layer": "a", "inst": "WAV:x", "pts": [[0, 60.5, 0.5, 0]]}]), available)
    assert project.skipped == ["WAV:x"] and len(project.layers[0].strokes) == 1


def test_new_web_instruments_round_trip_to_addon_sounds():
    available = set(synth.INSTRUMENT_BY_ID)
    for web_id in ("ORGAN", "BRASS", "CHOIR", "VIBES", "OCARINA", "CRASH", "COWBELL", "CONGA",
                   "PIANO", "TRUMPET", "TROMBONE", "HORN", "SAX", "CLARINET", "OBOE",
                   "BASSOON", "TUBA", "VIOLIN", "CELLO", "HARP", "GLOCK", "STRINGS_PIZZ",
                   "VIOLIN_STAC", "CELLO_PIZZ", "GONG", "TEMPLE", "GUIRO", "GLASS",
                   "GRAND", "HARPSI", "PIPEORGAN", "XYLO", "TUBULAR", "KALIMBA", "RECORDER",
                   "HARMONICA", "DARBUKA", "CAJON"):
        assert web_project.addon_instrument(web_id, available) in available
    assert web_project.ADDON_TO_WEB["TRIANGLE"] == "SY_OCARINA"  # the synth, not the recording
    assert web_project.ADDON_TO_WEB["CRASH"] == "CRASH"
    assert web_project.ADDON_TO_WEB["COWBELL"] == "COWBELL"


def test_every_addon_sound_comes_back_from_the_web_as_itself():
    from grease_pencil_to_music import web_instruments
    available, known = set(synth.INSTRUMENT_BY_ID), {r["id"] for r in web_instruments.INSTRUMENTS}
    for ident in available - {"SAMPLE", "LIBRARY"}:  # (these two go in the file as sounds)
        web = ident[2:] if ident.startswith("S_") else web_project.ADDON_TO_WEB.get(ident, ident)
        assert web in known, ident
        assert web_project.addon_instrument(web, available) == ident


def _full_project(**changes):
    board = web_project.Board(bpm=93.217, length=7.1, low_note=48, octaves=3)
    layer = web_project.Layer(name="Uno", volume=0.7, ident="l1", strokes=[web_project.Stroke(
        x=np.linspace(0.1, 2.0, 20), z=np.full(20, 1.5), radius=np.full(20, 0.02),
        instrument="SINE", softness=0.3, opacities=np.linspace(0.2, 1.0, 20), opacity=0.6)])
    return web_project.Project(name="Prova", board=board, scale="PENTA_MINOR", root=9,
                               swing=0.31, quantize=0.6, ambience=0.505, layers=[layer], **changes)


def test_free_note_keeps_its_time_and_exact_note_its_key():
    from dataclasses import replace
    spec = interpret.BoardSpec(time_grid="1_16", bpm=120, scale="MAJOR", swing=0.3)
    drawn = stroke((0.17, 0.70), (13, 13))  # C#4, out of C major and off the grid

    def note(st, mode="QUANTIZED"):
        return interpret.interpret_stroke(st, spec, interpret.Mapping(), mode).notes[0]
    plain, free = note(drawn), note(replace(drawn, free=True))
    assert plain.pitch == free.pitch == 60
    assert plain.start == pytest.approx(0.1625)  # the grid, with swing
    assert free.start == pytest.approx(0.17) and free.end == pytest.approx(0.70)
    exact = note(replace(drawn, exact=True))
    assert exact.pitch == 61 and (exact.start, exact.end) == (plain.start, plain.end)
    assert note(replace(drawn, free=True), "LEGATO").start == pytest.approx(0.17)
    dot = note(replace(stroke((0.17, 0.17), (13, 13)), free=True, exact=True))
    assert (dot.start, dot.pitch) == (pytest.approx(0.17), 61)
    assert dot.end - dot.start == pytest.approx(interpret.SHORT_NOTE)  # as in the web app


def test_legato_of_notes_off_the_grid_has_no_holes():
    def note(start, duration, midi):
        n = max(2, int(round(duration * interpret.CONTROL_RATE)) + 1)
        flat = np.ones(n)
        return interpret.Voice(start=start, duration=duration, pitch=flat * midi, amp=flat,
                               vibrato=flat * 0, brightness=flat, pan=flat * 0,
                               instrument="SINE")
    for part in np.linspace(0.0, 1.0, 9) / interpret.CONTROL_RATE:  # ends between two steps
        voice = interpret.join_voices([note(0.1, 0.2, 60), note(0.35, 0.2 + part, 64)], 0.06)
        assert np.all(np.isfinite(voice.pitch))
        assert voice.pitch[0] == 60 and voice.pitch[-1] == 64


def test_doodle_carries_free_and_exact_notes():
    project = _full_project()
    first = project.layers[0].strokes[0]
    first.free = first.exact = True
    project.layers[0].strokes.append(web_project.Stroke(x=first.x, z=first.z, radius=first.radius))
    text = web_project.dump(project)
    one, two = json.loads(text)["state"]["strokes"]
    assert one["free"] is True and one["exact"] is True
    assert "free" not in two and "exact" not in two
    back = web_project.parse(text, set(synth.INSTRUMENT_BY_ID)).layers[0].strokes
    assert [(st.free, st.exact) for st in back] == [(True, True), (False, False)]


def test_doodle_carries_swing_ambience_tempo_length_and_scale():
    text = web_project.dump(_full_project(blender={"master_volume": 0.8, "min_note": 0.1}))
    state = json.loads(text)["state"]
    assert (state["swing"], state["quant"], state["ambience"]) == (0.31, 0.6, 0.505)
    assert state["bpm"] == 93.217 and state["bars"] == 3  # whole bars there
    back = web_project.parse(text, set(synth.INSTRUMENT_BY_ID))
    assert back.board.length == pytest.approx(7.1) and back.board.bpm == pytest.approx(93.217)
    assert (back.scale, back.root) == ("PENTA_MINOR", 9)
    assert (back.swing, back.quantize, back.ambience) == (0.31, 0.6, 0.505)
    assert back.blender["master_volume"] == 0.8 and back.blender["min_note"] == 0.1
    stroke_back = back.layers[0].strokes[0]
    assert stroke_back.instrument == "SINE" and stroke_back.softness == pytest.approx(0.3)
    assert np.allclose(stroke_back.opacities, np.linspace(0.2, 1.0, 20), atol=1e-3)


def test_what_the_app_changes_wins_over_what_blender_had():
    data = json.loads(web_project.dump(_full_project()))
    data["state"].update(bpm=120, bars=2, scale="MAJOR", root=2)
    back = web_project.parse(json.dumps(data), set(synth.INSTRUMENT_BY_ID))
    assert back.board.bpm == 120 and back.board.length == pytest.approx(4.0)
    assert (back.scale, back.root) == ("MAJOR", 2)
    del data["state"]["swing"], data["state"]["quant"], data["state"]["ambience"]  # an old file
    back = web_project.parse(json.dumps(data), set(synth.INSTRUMENT_BY_ID))
    assert (back.swing, back.quantize, back.ambience) == (0.0, 1.0, 0.0)


def test_automation_of_a_track_is_read_with_care():
    project = _full_project(desk={"auto": {"v:l1": [[0.5, 9], [0, 0.2], ["x"], None], "p:l1": "no"}})
    volume, pan = project.automation("l1")
    assert volume.tolist() == [[0.0, 0.2], [0.5, 1.0]] and pan is None
    project.automate("l1", None, np.array([[0.0, -1.0], [1.0, 1.0]]))
    assert project.desk["auto"] == {"p:l1": [[0.0, -1.0], [1.0, 1.0]]}
    project.automate("l1", None, None)
    assert "auto" not in project.desk


def test_web_grid_and_scale_mapping():
    assert web_project.grid_ident(0.25) == "1_16" and web_project.grid_ident(1 / 3) == "1_8T"
    assert web_project.grid_beats("1_8") == 0.5
    project = web_project.parse(_web(scale="PENTA", root=14, grid=0), set())
    assert (project.scale, project.root, project.grid) == ("PENTA_MAJOR", 2, "OFF")


def test_web_project_round_trip_keeps_the_drawing():
    available = set(synth.INSTRUMENT_BY_ID)
    text = _web(bpm=90, bars=2, layers=[
        {"id": "a", "name": "Melodia", "mode": "OPTICAL", "volume": 0.5, "reverb": 0.3}],
        strokes=[{"id": "s", "layer": "a", "inst": "STRINGS", "op": 0.8, "brush": "air",
                  "pts": [[0.5, 64.5, 0.4, 0], [2.5, 67.5, 0.6, 900]]}])
    project = web_project.parse(text, available, row_height=0.2, seconds_width=2.0)
    st = project.layers[0].strokes[0]
    assert st.x.tolist() == pytest.approx([0.5 * 2 / 3 * 2, 2.5 * 2 / 3 * 2])  # beats → s → x
    assert st.z.tolist() == pytest.approx([16.5 * 0.2, 19.5 * 0.2])
    assert st.times.tolist() == pytest.approx([0.0, 0.9]) and st.softness == 0.8
    again = web_project.parse(web_project.dump(project), available, 0.2, 2.0)
    st2 = again.layers[0].strokes[0]
    assert st2.x.tolist() == pytest.approx(st.x.tolist(), abs=1e-3)
    assert st2.z.tolist() == pytest.approx(st.z.tolist(), abs=1e-3)
    assert st2.radius.tolist() == pytest.approx(st.radius.tolist(), abs=1e-3)
    assert st2.instrument == "S_STRINGS" and st2.softness == 0.8 and st2.opacity == 0.8
    layer = again.layers[0]
    assert (layer.mode, layer.volume, layer.reverb) == ("OPTICAL", 0.5, 0.3)
    assert again.board.bpm == 90 and again.board.length == pytest.approx(2 * 4 * 60 / 90)


def test_web_project_rejects_other_json():
    with pytest.raises(web_project.ProjectError):
        web_project.parse('{"layers": []}', set())
    with pytest.raises(web_project.ProjectError):
        web_project.parse("not json", set())


# --- 0.0.10: robustness and speed --------------------------------------------------

@pytest.mark.parametrize("height", [0, 1, 5, 11])
def test_timeline_collapsed_to_a_bar_draws_nothing(height):
    assert timeline.wave_band(height, 0.6) is None


@pytest.mark.parametrize("height", [12, 20, 40, 79, 80, 300, 1200])
@pytest.mark.parametrize("fraction", [0.05, 0.6, 1.0])
def test_timeline_wave_stays_inside_the_region(height, fraction):
    y0, y1 = timeline.wave_band(height, fraction)
    assert 0.0 <= y0 < y1 <= height


def _exact_low_cut(buffer, rate, cutoff=30.0):
    spectrum = np.fft.rfft(buffer, axis=0)
    f = np.maximum(np.fft.rfftfreq(len(buffer), 1.0 / rate), 1e-3)
    spectrum *= ((f / cutoff) ** 4 / (1.0 + (f / cutoff) ** 4))[:, None]
    return np.fft.irfft(spectrum, n=len(buffer), axis=0)


@pytest.mark.parametrize("n", [3000, 44100 * 3 + 1, 48000 * 4 + 3, 44100 * 8])
def test_low_cut_matches_the_exact_circular_filter(n):
    """Long loops use the short-kernel convolution: same result as one FFT as
    long as the loop (any length, prime factors included), DC removed."""
    rng = np.random.default_rng(3)
    buffer = rng.standard_normal((n, 2)) * 0.3 + 0.2
    out = effects.low_cut(buffer, 48000)
    assert out.shape == buffer.shape
    assert np.max(np.abs(out - _exact_low_cut(buffer, 48000))) < 1e-9
    assert np.max(np.abs(out.mean(axis=0))) < 1e-9


def test_reverb_impulse_is_computed_once():
    ir, key = effects.reverb_ir(SR, 0.55)
    again, key_again = effects.reverb_ir(SR, 0.55)
    assert again is ir and key == key_again and not ir.flags.writeable
    assert ir.shape == (int((0.3 + 0.55 * 2.7) * SR), 2)
    assert np.sum(ir[:, 0] ** 2) == pytest.approx(1.0)


# --- the web app's instruments (0.0.11) -------------------------------------------------

def test_every_web_instrument_has_its_own_addon_instrument():
    from grease_pencil_to_music import web_instruments
    available = set(synth.INSTRUMENT_BY_ID)
    assert len(web_instruments.INSTRUMENTS) == 276  # 108 of January 2027 + 89 + the drum kit of 0.0.58 + 41 + Voce + 5 (0.3.0) + 14 synths of the add-on
    for row in web_instruments.INSTRUMENTS:
        ident = web_project.addon_instrument(row["id"], available)
        if row["zones"]:  # recorded: the same recordings, not a synth stand-in
            assert ident == "S_" + row["id"]
            assert synth.INSTRUMENT_BY_ID[ident].label == row["name"]
        assert web_project.ADDON_TO_WEB[ident] == row["id"]  # and back to the same one
    assert {"ORGAN", "CHOIR", "BRASS"} <= available
    # Without the recordings (an older add-on) the synth stand-ins are still there.
    assert web_project.addon_instrument("CELLO", available - {"S_CELLO"}) == "STRINGS"


def test_recorded_zones_are_the_bundled_files():
    synth.SAMPLES.pop("S_CELLO", None)
    zones = synth.recorded_zones("S_CELLO")
    assert [z.root for z in zones] == list(synth.RECORDINGS["S_CELLO"].zones)
    assert all(z.data is None for z in zones)  # read when they first play
    assert all(z.rate == 44100 and len(synth.zone_ready(z).data) > z.offset for z in zones)
    assert len(synth.recorded_zones("S_GONG")) == 1


def test_unreadable_recordings_are_not_kept_silent(monkeypatch):
    """A recording that cannot be read (a file locked for a moment) is skipped as an
    error, so neither the instrument nor the render caches keep it silent."""
    loader = synth.SAMPLE_LOADER
    calls = []

    def broken(ident):
        calls.append(ident)
        raise OSError("locked")

    synth.SAMPLES.pop("S_FLUTE", None)
    mixer.clear_cache()
    monkeypatch.setattr(synth, "SAMPLE_LOADER", broken)
    with pytest.raises(OSError):
        synth.render_voice(voice("S_FLUTE", 69, 0.5), SR)
    assert "S_FLUTE" not in synth.SAMPLES
    zone = synth.Zone(None, 44100.0, 69.0, source=lambda: (_ for _ in ()).throw(OSError("x")))
    with pytest.raises(OSError):
        synth.zone_ready(zone)
    assert zone.source is not None  # read again next time
    monkeypatch.setattr(synth, "SAMPLE_LOADER", loader)
    _offset, buf = synth.render_voice(voice("S_FLUTE", 69, 0.5), SR)
    assert float(np.max(np.abs(buf))) > 0.01 and calls == ["S_FLUTE"]


@pytest.mark.parametrize("ident,note", [("S_FLUTE", 69), ("S_PIANO", 69), ("S_CELLO", 57),
                                        ("S_TRUMPET", 70)])
def test_recorded_instruments_play_the_right_pitch(ident, note):
    _offset, buf = synth.render_voice(voice(ident, note, 1.5), SR)
    f0 = float(music.midi_to_freq(note))
    found = dominant_frequency(buf[SR // 10: SR, 0])
    # The strongest partial: the fundamental or one of the first harmonics.
    assert min(abs(found / (k * f0) - 1) for k in (1, 2, 3)) < 0.03


def test_sustained_recordings_loop_past_their_end():
    _offset, buf = synth.render_voice(voice("S_CELLO", 48, 12.0), SR)
    rms = [float(np.sqrt(np.mean(buf[k * SR:(k + 1) * SR, 0] ** 2))) for k in range(12)]
    assert min(rms[1:]) > 0.4 * rms[0]  # still playing after the recording (about 4 s)
    _offset, short = synth.render_voice(voice("S_VIOLIN_PIZZ", 60, 12.0), SR)
    assert float(np.max(np.abs(short[8 * SR:]))) < 0.01  # a pizzicato dies away


def test_recorded_hits_and_held_scrapes():
    gong = synth.INSTRUMENT_BY_ID["S_GONG"]
    assert gong.percussive and gong.drum_note == 52 and gong.length > 3
    _offset, buf = synth.render_voice(voice("S_TAIKO", 60, 0.2), SR)
    assert len(buf) == int(synth.INSTRUMENT_BY_ID["S_TAIKO"].length * SR)
    assert np.max(np.abs(buf)) > 0.2
    short = synth.render_voice(voice("S_GUIRO", 60, 0.3), SR)[1]
    long_ = synth.render_voice(voice("S_GUIRO", 60, 1.2), SR)[1]
    assert len(short) == int((0.3 + synth.HOLD_FADE) * SR) and len(long_) > len(short)
    assert synth.midi_drum_note("S_CONGA", 60) == 63


def test_new_synths_sound_and_hold_their_pitch():
    for ident in ("ORGAN", "CHOIR", "BRASS"):
        _offset, buf = synth.render_voice(voice(ident, 57, 1.0), SR)
        assert np.all(np.isfinite(buf)) and np.max(np.abs(buf)) > 0.1
        found = dominant_frequency(buf[SR // 4: SR, 0])
        f0 = float(music.midi_to_freq(57))
        assert min(abs(found / (k * f0) - 1) for k in (0.5, 1, 2, 3, 4)) < 0.03, ident


def test_midi_programs_pick_the_recorded_instrument():
    assert synth.instrument_for_program(42) == "S_CELLO"
    assert synth.instrument_for_program(0) == "S_PIANO"
    assert synth.instrument_for_program(38) == "S_ABASS"
    assert synth.instrument_for_program(-1, 36) == "KICK"
    assert synth.instrument_for_program(-1, 63) == "S_CONGA"


def test_recorded_rooms():
    impulse = np.zeros((SR // 2, 2), dtype=np.float32)
    impulse[0] = 1.0
    tails = {room: effects.reverb(impulse, SR, 1.0, 0.5, room=room) for room in effects.ROOMS}
    assert len(tails["CHURCH"]) > len(tails["CONCERT"]) > len(tails["ROOM"])
    ir, _key = effects.room_ir("CHURCH", SR)
    assert np.sum(ir ** 2, axis=0) == pytest.approx([1.0, 1.0])
    assert effects.room_ir("HALL", SR) is None
    assert effects.room_ir("CONCERT", 48000)[0].shape[1] == 2
    project = web_project.parse(_web(room="church"), set())
    assert project.room == "CHURCH"
    assert json.loads(web_project.dump(project))["state"]["room"] == "church"
    project.room = "HALL"
    assert "room" not in json.loads(web_project.dump(project))["state"]


# --- Absolute thickness, stems --------------------------------------------------------

def test_thickness_is_an_absolute_volume():
    ref = interpret.full_radius(0.12)
    assert interpret.thickness_level(ref, ref) == pytest.approx(1.0)
    assert interpret.thickness_level(ref * 3, ref) == pytest.approx(1.0)
    assert 0.06 <= interpret.thickness_level(ref / 100, ref) < 0.1
    spec = interpret.BoardSpec(length=4.0)
    thin = mixer.LayerInput("A", [stroke((0.2, 1.5), (5, 5), radius=0.01)])
    thick = mixer.LayerInput("B", [stroke((2.0, 3.5), (9, 9), radius=0.3)])
    alone = mixer.render([thin], spec, interpret.Mapping(), SR)
    both = mixer.render([thin, thick], spec, interpret.Mapping(), SR, stems=True)
    window = slice(int(0.5 * SR), int(1.2 * SR))
    assert np.abs(both.stems[0][1][window]).max() == pytest.approx(
        np.abs(alone.audio[window]).max(), rel=1e-4)


def test_stems_add_up_to_the_mix_through_the_master_bus():
    spec = interpret.BoardSpec(length=2.0)
    layers = [mixer.LayerInput("A", [stroke((0.1, 1.0), (5, 5), radius=0.05)]),
              mixer.LayerInput("B", [stroke((0.5, 1.8), (9, 9), radius=0.3)],
                               fx=mixer.LayerFx(reverb_mix=0.4))]
    for fx in (None, mixer.MasterFx()):
        result = mixer.render(layers, spec, interpret.Mapping(), SR, master_fx=fx, stems=True)
        assert [name for name, _a in result.stems] == ["A", "B"]
        total = sum(audio for _name, audio in result.stems)
        assert np.abs(total - result.audio).max() < 1e-4
        plain = mixer.render(layers, spec, interpret.Mapping(), SR, master_fx=fx)
        assert np.abs(plain.audio - result.audio).max() < 1e-5
        assert plain.key == result.key


def test_one_layer_mixed_again_with_the_others_sound():
    spec, mapping = interpret.BoardSpec(length=2.0), interpret.Mapping()
    a = mixer.LayerInput("A", [stroke((0.1, 1.0), (5, 5))])
    b = mixer.LayerInput("B", [stroke((0.5, 1.8), (9, 9))])
    b2 = mixer.LayerInput("B", [stroke((0.5, 1.8), (12, 12))])
    first = mixer.render_layers([a, b], spec, mapping, SR)
    fresh = mixer.render_layers([b2], spec, mapping, SR)
    partial = mixer.mix_layers([first[0], fresh[0]], spec, mapping, SR,
                               master_fx=mixer.MasterFx(), stems=True)
    full = mixer.render([a, b2], spec, mapping, SR, master_fx=mixer.MasterFx(), stems=True)
    assert partial.key == full.key
    assert np.abs(partial.audio - full.audio).max() < 1e-6


def test_sections_keep_one_stem_per_layer():
    spec = interpret.BoardSpec(length=2.0)
    a = mixer.LayerInput("A", [stroke((0.1, 1.0), (5, 5))])
    b = mixer.LayerInput("B", [stroke((0.5, 1.8), (9, 9))])
    parts = [(0.0, 4.0, mixer.render([a, b], spec, interpret.Mapping(), SR, loop=False,
                                     stems=True)),
             (4.0, 6.0, mixer.render([a], spec, interpret.Mapping(), SR, loop=False,
                                     stems=True))]
    joined = mixer.sequence(parts, 2.0, SR, master_fx=mixer.MasterFx(), stems=True)
    assert sorted(name for name, _a in joined.stems) == ["A", "B"]
    total = sum(audio for _name, audio in joined.stems)
    assert np.abs(total - joined.audio).max() < 1e-4


# --- layer modifiers (0.0.15) -----------------------------------------------------------

from grease_pencil_to_music import layer_mods  # noqa: E402

MB = layer_mods.Board(low_note=48, row_height=H, seconds_width=1.0, length=8.0, bpm=120.0,
                      rows=37, scale="MAJOR", root=0)


def test_mods_off_keep_the_strokes():
    s = stroke((1.0, 2.0), (C4_ROW, C4_ROW))
    out = layer_mods.apply([s], layer_mods.Stack(), MB)
    assert out == [s] and not layer_mods.Stack()


def test_array_repeats_every_beats_and_climbs_the_scale():
    s = stroke((0.0, 0.4), (C4_ROW, C4_ROW))  # C4 = degree 0 of C major
    stack = layer_mods.Stack(array=layer_mods.Array(count=3, beats=2.0, pitch=1, decay=0.5))
    out = layer_mods.apply([s], stack, MB)
    assert len(out) == 3
    beat = 0.5  # 120 BPM, one second per board unit
    assert np.allclose([o.x[0] for o in out], [0.0, 2 * beat, 4 * beat])
    notes = [round(48 + o.z[0] / H - 0.5) for o in out]
    assert notes == [60, 62, 64]  # C, D, E
    assert np.allclose([o.radius[0] for o in out], [0.02, 0.01, 0.005])
    fill = layer_mods.Stack(array=layer_mods.Array(fill=True, beats=4.0))  # 2 s apart, 8 s loop
    assert len(layer_mods.apply([s], fill, MB)) == 4
    assert s.x[0] == 0.0  # the input is untouched


def test_mirror_in_time_and_pitch():
    s = stroke((1.0, 2.0), (C4_ROW, C4_ROW + 4))
    stack = layer_mods.Stack(mirror=layer_mods.Mirror(time=True, pitch=True, keep=False))
    out = layer_mods.apply([s], stack, MB)
    assert len(out) == 3  # time, pitch, both
    t = out[0]
    assert np.all(np.diff(t.x) >= 0)  # still runs forward in time
    assert np.isclose(t.x[0], 8.0 - 2.0) and np.isclose(t.z[0], s.z[-1])
    centre = 0.5 * 37 * H
    assert np.allclose(out[1].z, 2 * centre - s.z)


def test_transpose_fade_and_noise():
    s = stroke((0.0, 2.0), (C4_ROW, C4_ROW))
    semis = layer_mods.Stack(transpose=layer_mods.Transpose(steps=-3, unit="SEMITONES"))
    assert np.allclose(layer_mods.apply([s], semis, MB)[0].z, s.z - 3 * H)
    fade = layer_mods.Stack(fade=layer_mods.Fade(direction="BOTH", length=0.5, minimum=0.0))
    r = layer_mods.apply([s], fade, MB)[0].radius
    assert r[0] == 0 and r[-1] == 0 and np.isclose(r[len(r) // 2], 0.02, rtol=1e-3)
    song = layer_mods.Stack(fade=layer_mods.Fade(direction="OUT", scope="SONG", length=1.0))
    late = layer_mods.apply([stroke((6.0, 7.0), (C4_ROW, C4_ROW))], song, MB)[0]
    assert late.radius.max() < 0.02 * 0.3
    noisy = layer_mods.Stack(noise=layer_mods.Noise(pitch=0.5, width=0.5, time=0.1))
    a = layer_mods.apply([s], noisy, MB)[0]
    b = layer_mods.apply([stroke((5.0, 6.0), (2, 2)), s], noisy, MB)[1]
    assert not np.allclose(a.z, s.z) and np.allclose(a.z, b.z)  # same stroke, same noise


def test_layer_modifiers_change_the_sound():
    spec = free_spec()
    mapping = interpret.Mapping()
    s = stroke((0.5, 1.0), (C4_ROW, C4_ROW))
    plain = mixer.render_layers([mixer.LayerInput("L1", [s])], spec, mapping, SR)[0]
    array = mixer.LayerInput("L1", [s], mods=layer_mods.Stack(
        array=layer_mods.Array(count=3, beats=2.0)))
    copied = mixer.render_layers([array], spec, mapping, SR)[0]
    assert len(copied.notes) == 3 * len(plain.notes)
    assert copied.key != plain.key


def test_web_modifiers_round_trip():
    web = [{"type": "array", "on": True, "count": 3, "beats": 2, "pitch": 1, "unit": "semi"},
           {"type": "jitter", "on": False, "pitch": 0.3},
           {"type": "fade", "dir": "both", "scope": "song", "len": 0.3, "min": 0.1},
           {"type": "array", "count": 9}]  # only one Array in the add-on
    values = web_project.mods_to_settings(web)
    assert values["use_array"] and values["array_count"] == 3
    assert values["array_unit"] == "SEMITONES" and values["use_noise"] is False
    assert values["fade_direction"] == "BOTH" and values["fade_scope"] == "SONG"
    back = web_project.settings_to_mods(values)
    assert [m["type"] for m in back] == ["array", "fade"]
    assert back[0]["unit"] == "semi" and back[1]["dir"] == "both"


def test_web_modifier_nodes_on_the_wire_reach_the_addon():
    desk = {"extra": [{"id": "mixer", "kind": "mixer"}, {"id": "speaker", "kind": "speaker"},
                      {"id": "q1", "kind": "mod", "m": {"type": "array", "on": True, "count": 5}},
                      {"id": "q2", "kind": "mod", "m": {"type": "fade", "on": True, "dir": "out"}}],
            "links": [{"id": "w1", "from": "a", "out": "o", "to": "q1"},
                      {"id": "w2", "from": "q1", "out": "o", "to": "mixer"},
                      {"id": "w3", "from": "b", "out": "o", "to": "mixer"},
                      {"id": "w4", "from": "mixer", "out": "o", "to": "q2"},
                      {"id": "w5", "from": "q2", "out": "o", "to": "speaker"}]}
    layers = [{"id": "a", "name": "A", "mode": "QUANTIZED"}, {"id": "b", "name": "B", "mode": "QUANTIZED"}]
    project = web_project.parse(_web(layers=layers, desk=desk), set(synth.INSTRUMENT_BY_ID))
    ways = desk_graph.routes(project.desk, [("a", "layer"), ("b", "layer")])
    mods = {t: ways[t]["ways"][0]["mods"] for t in "ab"}
    assert mods == {"a": ["q1", "q2"], "b": ["q2"]}  # after the Mixer: every track
    # They are nodes of the Scrivania: not written in the layers too.
    assert not any("use_array" in layer.mods or "use_fade" in layer.mods for layer in project.layers)


def test_every_instrument_is_in_one_family_with_an_icon():
    import collections
    import pathlib

    from grease_pencil_to_music import families
    listed = [i for f in families.ALL for i in families.idents(f)]
    assert [i for i, n in collections.Counter(listed).items() if n > 1] == []
    assert sorted(listed) == sorted(i.ident for i in synth.INSTRUMENTS)
    folder = pathlib.Path(families.__file__).parent / "icons"
    for name in families.icon_names():
        assert (folder / f"inst_{name}.png").is_file(), name
    for ident in listed:
        assert families.icon_name(ident) or ident in families.BUILTIN_ICONS, ident
    # The recorded instrument comes before the synth of the same kind.
    flutes = families.idents(families.family_of("SINE"))
    assert flutes.index("S_FLUTE") < flutes.index("SINE")


# --- 0.3.0: new instruments, in groups ------------------------------------------------

# The enum numbers of 0.2.0 (saved .blend files): a few of each kind.
NUMBERS_0_2 = {"SINE": 0, "BRASS": 26, "S_PIANO": 27, "S_GLASS": 95, "S_AC_KICK": 3000, "VOICE": 2000}


def test_new_instruments_keep_the_old_numbers():
    numbers = synth.ENUM_NUMBERS
    for ident, number in NUMBERS_0_2.items():
        if number is not None:
            assert numbers[ident] == number, ident
    assert [numbers[i] for i in synth.LATER] == [
        synth.LATER_ENUM_BASE + k for k in range(len(synth.LATER))]
    assert len(set(numbers.values())) == len(numbers) == len(synth.INSTRUMENTS)
    assert set(synth.LATER) <= set(synth.INSTRUMENT_BY_ID)  # all bundled


def test_families_put_similar_instruments_in_groups():
    from grease_pencil_to_music import families
    strings = dict(families.groups(families.family_of("S_VIOLA")))
    assert strings["Viola"] == ("S_VIOLA", "S_VIOLA_STAC", "S_VIOLA_PIZZ")
    assert "S_CONTRABASS_PIZZ" in strings["Contrabbasso"]
    medieval = families.family_of("S_LYRE")
    assert medieval is families.family_of("GHIRONDA") is families.family_of("S_RECORDER_SOP")
    assert families.family_of("S_GUITAR_AC") is families.family_of("PLUCK")
    assert families.family_of("BOOM") is families.family_of("CLAP")
    # The timpani play in the rhythm board too, in the middle of their range.
    from grease_pencil_to_music import beat
    assert beat.can_play("S_TIMPANI") and beat.lane_pitch("S_TIMPANI") == 48
    for family in families.ALL:
        for heading, members in families.groups(family):
            assert heading and members


def _onsets(buf, rate, window=0.01):
    """Times where the loudness jumps (a new pluck)."""
    mono = np.abs(buf[:, 0])
    step = int(window * rate)
    env = np.array([mono[k:k + step].max() for k in range(0, len(mono) - step, step)])
    jumps = np.flatnonzero(env[1:] > 1.8 * np.maximum(env[:-1], 1e-4)) + 1
    return [k * window for k in jumps]


def test_held_guitar_notes_are_plucked_again_in_time():
    assert synth.RECORDINGS["S_GUITAR_AC"].repeat and not synth.RECORDINGS["S_HARP"].repeat
    pulse = synth.repeat_pulse(120.0)
    assert pulse == pytest.approx(0.25)
    _offset, held = synth.render_voice(voice("S_GUITAR_AC", 52, 2.0), SR, pulse=pulse)
    plucks = _onsets(held, SR)
    for k in range(1, 7):  # one on every eighth note
        assert any(abs(t - k * pulse) < 0.03 for t in plucks), (k, plucks)
    # A short note is plucked once, as before.
    _offset, short = synth.render_voice(voice("S_GUITAR_AC", 52, 0.3), SR, pulse=pulse)
    assert all(t < 0.05 for t in _onsets(short, SR))
    # Faster tempo, faster plucks; never faster than a tremolo.
    assert synth.repeat_pulse(60.0) == 0.5 and synth.repeat_pulse(400.0) == 0.12
    # "Ripeti nota" is off by default: a held note rings once, as recorded.
    _offset, plain = synth.render_voice(voice("S_GUITAR_AC", 52, 2.0), SR)
    assert all(t < 0.05 for t in _onsets(plain, SR))
    # On, with its own rate (a quarter note at 120 BPM) and Sfuma: softer plucks toward the end.
    assert synth.repeat_pulse(120.0, 1) == pytest.approx(0.5)
    _offset, faded = synth.render_voice(voice("S_GUITAR_AC", 52, 2.0), SR, pulse=0.5, fade=0.9)
    first = np.abs(faded[: int(0.4 * SR), 0]).max()
    late = np.abs(faded[int(1.5 * SR): int(1.9 * SR), 0]).max()
    assert late < 0.6 * first


def test_web_note_repeat_round_trips():
    assert web_project.read_repeat(None) == {} and web_project.read_repeat({"on": False}) == {}
    got = web_project.read_repeat({"on": True, "every": 0.25, "fade": 0.4})
    assert got == {"note_repeat": True, "note_repeat_beats": "0.25", "note_repeat_fade": 0.4}
    assert web_project.write_repeat(got) == {"on": True, "every": 0.25, "fade": 0.4}
    assert web_project.write_repeat({}) is None


@pytest.mark.parametrize("ident", ["S_GUITAR_AC", "S_LYRE", "S_BANJO", "S_VIOLA",
                                   "S_CONTRABASS", "S_TIMPANI", "S_BRASS_ENS"])
def test_new_recordings_play_the_right_pitch(ident):
    note = {"S_CONTRABASS": 45, "S_TIMPANI": 48, "S_LYRE": 69, "S_BANJO": 57,
            "S_GUITAR_AC": 57}.get(ident, 60)
    _offset, buf = synth.render_voice(voice(ident, note, 1.5), SR, pulse=10.0)
    f0 = float(music.midi_to_freq(note))
    found = dominant_frequency(buf[SR // 10: SR, 0])
    assert min(abs(found / (k * f0) - 1) for k in (1, 2, 3, 4)) < 0.03


def test_electronic_clap_is_several_hands():
    _offset, buf = synth.render_voice(voice("CLAP", 60, 0.3), SR)
    early = np.abs(buf[: int(0.045 * SR), 0])
    env = np.array([early[k:k + 44].max() for k in range(0, len(early) - 44, 44)])
    peaks = np.flatnonzero((env[1:-1] > env[:-2]) & (env[1:-1] >= env[2:])
                           & (env[1:-1] > 0.3 * env.max()))
    assert len(peaks) >= 3  # the bursts, then the tail
    assert np.abs(buf[int(0.1 * SR):int(0.12 * SR), 0]).max() > 0.02


@pytest.mark.parametrize("ident", ["GHIRONDA", "CORNAMUSA", "BOMBARDA"])
def test_medieval_synths_play_the_right_note(ident):
    _offset, buf = synth.render_voice(voice(ident, 69, 1.0), SR)
    found = dominant_frequency(buf[SR // 10: SR, 0])
    # the note or one of its partials; the drones sound an octave, a fifth or two below
    assert min(abs(found / (k * 440.0) - 1) for k in (0.25, 0.5, 2 / 3, 1, 2, 3, 4)) < 0.03


# --- 0.0.28: faster master bus, same sound ---------------------------------------------

def _master_linear_reference(buffer, rate, ambience, room="HALL"):
    """The linear part of the master bus as it was computed before 0.0.28 (room
    convolution folded onto the loop, then the low cut)."""
    out = np.asarray(buffer, dtype=np.float64)
    n = len(out)
    if ambience > 0:
        dry = out
        wet = effects.reverb(out.astype(np.float32), rate, 1.0, effects.MASTER_ROOM_SIZE,
                             room=room).astype(np.float64)
        wet[:n] -= dry
        wet *= 0.35 * ambience
        out = dry + effects._fold(wet, n)
    return effects.low_cut(out, rate)


@pytest.mark.parametrize("room", ["HALL", "ROOM"])
@pytest.mark.parametrize("ambience", [0.0, 0.25, 1.0])
def test_master_linear_in_one_product_is_the_same_filter(ambience, room):
    n = SR * 4  # a fast FFT length: the one-product path
    assert effects._fast_fft_length(n)
    x = np.random.default_rng(3).normal(0.0, 0.2, (n, 2)).astype(np.float32)
    fast = effects.master_linear(x, SR, ambience, True, room)
    reference = _master_linear_reference(x, SR, ambience, room)
    assert fast.shape == reference.shape
    # Far below one step of a 16-bit file (3e-5).
    assert np.max(np.abs(fast - reference)) < 1e-6


def test_master_linear_odd_lengths_and_short_loops_keep_the_old_path():
    rng = np.random.default_rng(4)
    for n in (SR * 4 + 1, SR // 2):  # large prime factors; shorter than the room
        x = rng.normal(0.0, 0.2, (n, 2)).astype(np.float32)
        out = effects.master_linear(x, SR, 0.25, True)
        assert np.array_equal(out, _master_linear_reference(x, SR, 0.25))


def test_block_gain_interpolation_is_np_interp():
    rng = np.random.default_rng(5)
    for count, n in ((1, 10), (2, 64), (2, 100), (37, 37 * 64), (37, 37 * 64 - 5), (5, 1000)):
        gain = rng.uniform(0.2, 1.0, count)
        centers = (np.arange(count) + 0.5) * effects.MASTER_BLOCK
        expected = np.interp(np.arange(n), centers, gain)
        assert np.allclose(effects._block_gain_to_samples(gain, n), expected, rtol=0,
                           atol=1e-15)


def test_volume_changes_reuse_the_room_of_the_master_bus(monkeypatch):
    """Layer volume and master volume scale the cached room of a layer instead of
    computing it again; the sound is the one of a fresh render."""
    spec = free_spec(length=2.0)
    mapping = interpret.Mapping()
    fx = mixer.MasterFx(ambience=0.4)

    def layers(gain):
        return [mixer.LayerInput("A", [stroke((0.1, 0.9), (12, 12))], gain=gain),
                mixer.LayerInput("B", [stroke((0.5, 1.5), (16, 19), instrument="SAW")])]
    mixer.clear_cache()
    mixer.render(layers(1.0), spec, mapping, SR, master_volume=0.8, master_fx=fx, stems=True)
    calls = []
    original = effects.master_linear
    monkeypatch.setattr(effects, "master_linear",
                        lambda *a, **k: calls.append(1) or original(*a, **k))
    for gain, volume in ((0.5, 0.8), (0.5, 0.6), (0.9, 0.3)):
        cached = mixer.render(layers(gain), spec, mapping, SR, master_volume=volume,
                              master_fx=fx, stems=True)
        assert not calls  # no room computed again
        mixer.clear_cache()
        fresh = mixer.render(layers(gain), spec, mapping, SR, master_volume=volume,
                             master_fx=fx, stems=True)
        calls.clear()
        assert np.max(np.abs(cached.audio - fresh.audio)) < 1e-5
        for (_n1, a), (_n2, b) in zip(cached.stems, fresh.stems):
            assert np.max(np.abs(a - b)) < 1e-5
        mixer.clear_cache()
        mixer.render(layers(1.0), spec, mapping, SR, master_volume=0.8, master_fx=fx,
                     stems=True)
        calls.clear()


def test_sections_use_the_room_of_the_composition():
    """Keyframe sections render the layer reverbs in the composition's room too."""
    spec = free_spec(length=1.0)
    mapping = interpret.Mapping()
    layer = mixer.LayerInput("A", [stroke((0.1, 0.5), (12, 12))],
                             fx=mixer.LayerFx(reverb_mix=0.6))
    hall = mixer.render([layer], spec, mapping, SR, loop=False, room="HALL")
    church = mixer.render([layer], spec, mapping, SR, loop=False, room="CHURCH")
    count = min(len(hall.audio), len(church.audio))
    assert len(hall.audio) != len(church.audio) or not np.allclose(
        hall.audio[:count], church.audio[:count])


@pytest.mark.parametrize("mode", ["QUANTIZED", "LEGATO"])
@pytest.mark.parametrize("instrument", ["SAW", "S_PIANO", "PLUCK"])
def test_instrument_volume_scales_the_voices_without_synthesis(monkeypatch, mode, instrument):
    """Changing an instrument's volume reuses the voices rendered at volume 1: same
    sound (and MIDI velocities) as synthesizing them again, no synthesis."""
    spec = free_spec(length=2.0)
    mapping = interpret.Mapping()

    def layer(gain):
        strokes = [replace(stroke((0.1, 0.6), (12, 14), instrument=instrument), gain=gain),
                   replace(stroke((0.7, 1.2), (16, 16), instrument=instrument), gain=gain),
                   replace(filled((1.3, 1.8), 10, 14), instrument=instrument, gain=gain)]
        return [mixer.LayerInput("A", strokes, mode=mode, fx=mixer.LayerFx(reverb_mix=0.3))]
    mixer.clear_cache()
    mixer.render(layer(1.0), spec, mapping, SR, master_fx=mixer.MasterFx())
    calls = []
    original = mixer._render_voices
    monkeypatch.setattr(mixer, "_render_voices",
                        lambda *a, **k: calls.append(1) or original(*a, **k))
    for gain in (0.4, 1.7, 0.9):
        cached = mixer.render(layer(gain), spec, mapping, SR, master_fx=mixer.MasterFx())
        assert not calls
        monkeypatch.setattr(mixer, "_unit_gain", lambda *a: None)  # synthesized again
        mixer.clear_cache()
        fresh = mixer.render(layer(gain), spec, mapping, SR, master_fx=mixer.MasterFx())
        monkeypatch.undo()
        monkeypatch.setattr(mixer, "_render_voices",
                            lambda *a, **k: calls.append(1) or original(*a, **k))
        assert np.max(np.abs(cached.audio - fresh.audio)) < 1e-5
        assert [(n.pitch, n.velocity) for n in cached.notes] == \
            [(n.pitch, n.velocity) for n in fresh.notes]
        mixer.clear_cache()
        mixer.render(layer(1.0), spec, mapping, SR, master_fx=mixer.MasterFx())
        calls.clear()


def test_loud_strokes_are_synthesized_again_at_the_ceiling():
    """Where the volume would push a voice past the amplitude ceiling (interpret clips
    it), the stroke is synthesized at its own volume, as before."""
    spec = free_spec(length=1.0)
    mapping = interpret.Mapping()
    loud = replace(stroke((0.1, 0.8), (12, 12), radius=0.2), gain=2.0)
    args = (spec, mapping, "QUANTIZED", "TONAL", interpret.full_radius(H), (), 0.12, 0,
            None, "OFF")
    unit = mixer._unit_gain(loud, args)
    peak = max(float(np.max(v.amp)) for v in mixer._interpret_stroke(
        replace(loud, gain=1.0), *args)[1].voices)
    assert (unit is None) == (peak * 2.0 >= mixer.AMP_CEILING)


# --- Composizione Bit ----------------------------------------------------------------

def test_bit_reads_each_stroke_on_its_lane_drum():
    from types import SimpleNamespace

    from grease_pencil_to_music import beat
    from grease_pencil_to_music.interpret import StrokeData
    lanes = [SimpleNamespace(drum=d) for d in ("KICK", "SNARE", "TOM")]
    s = SimpleNamespace(kind="BEAT", lanes=3, lane_drums=lanes, row_height=0.1)
    h = beat.lane_height(s)
    assert h == pytest.approx(0.45)
    assert beat.lane_at(s, 0.0) == 0 and beat.lane_at(s, 3 * h - 1e-6) == 2
    assert beat.lane_at(s, -0.01) is None and beat.lane_at(s, 3 * h) is None

    def stroke(z0, z1):
        return StrokeData(x=np.array([0.0, 1.0]), z=np.array([z0, z1]),
                          radius=np.full(2, 0.02), opacity=np.ones(2), instrument="PIANO")
    low, high, slanted, tom, above = beat.read_strokes(s, [
        stroke(0.05, 0.06), stroke(0.4, 0.41), stroke(0.46, 0.85),
        stroke(1.0, 1.1), stroke(5.0, 5.0)])
    assert low.instrument == high.instrument == "KICK"
    assert np.allclose(low.z, high.z) and np.ptp(low.z) == 0  # flat, same height
    assert slanted.instrument == "SNARE" and np.ptp(slanted.z) == 0
    assert tom.instrument == "TOM" and above.instrument == "TOM"  # clamped to the board
    assert round(tom.z[0] / 0.1 - 0.5) == beat.LANE_PITCH["TOM"]
    assert all(beat.classic_drum(0, used=beat.DEFAULT_DRUMS[:i]) == beat.DEFAULT_DRUMS[i]
               for i in range(len(beat.DEFAULT_DRUMS)))
    # New lanes start empty ("Vuota"): their strokes are not heard.
    assert beat.default_drum(3) == beat.EMPTY
    lanes.append(SimpleNamespace(drum=beat.EMPTY))
    s.lanes = 4
    assert beat.first_empty_lane(s) == 3
    assert beat.read_strokes(s, [stroke(3.5 * h, 3.5 * h)]) == []
    assert beat.lane_label(beat.EMPTY) == "Vuota" and beat.lane_label("KICK") != "Vuota"


# --- Layer modifiers on the strokes (stroke_mods: the formulas of the nodes) ---------------

from grease_pencil_to_music import stroke_mods  # noqa: E402


def _node_shift(pitch, steps, scale, root):
    """The diatonic shift as the node group computes it, from the tables."""
    degrees, intervals, n = stroke_mods.degree_tables(scale, root)
    base = np.round(pitch)
    rel = base - root
    pc = np.mod(rel, 12)
    octave = (rel - pc) / 12
    d = np.array([degrees[int(c)] for c in pc]) + steps
    q = np.floor(d / n)
    r = (d - q * n).astype(int)
    note = root + 12 * (octave + q) + np.array([intervals[i] for i in r])
    return pitch + (note - base)


@pytest.mark.parametrize("scale", [ident for ident, _l, _i in music.SCALES])
def test_stroke_mods_tables_match_the_diatonic_shift(scale):
    pitch = np.arange(30.0, 90.0, 0.25)
    for root in range(12):
        for steps in (-9, -3, -1, 1, 2, 5, 11):
            expected = music.diatonic_shift(pitch, steps, scale, root)
            assert np.allclose(_node_shift(pitch, steps, scale, root), expected), \
                (scale, root, steps)


def test_stroke_mods_inputs_of_a_stack():
    off = stroke_mods.node_inputs(layer_mods.Stack(), MB)
    assert off["Array Count"] == 1 and off["Mirror Count"] == 1 and off["Mirror 0"] == 0
    assert off["Transpose"] == 0 and not off["Fade"] and not off["Noise"]
    stack = layer_mods.Stack(
        array=layer_mods.Array(count=3, beats=2.0, decay=0.2),
        mirror=layer_mods.Mirror(time=True, pitch=True, keep=False),
        fade=layer_mods.Fade(direction="OUT"))
    values = stroke_mods.node_inputs(stack, MB)
    assert values["Array Count"] == 3 and values["Array Step"] == pytest.approx(2 * MB.beat)
    assert values["Array Decay"] == pytest.approx(0.8)
    assert values["Mirror Count"] == 3
    assert [values[f"Mirror {i}"] for i in range(3)] == [1, 2, 3]
    assert values["Fade"] and values["Fade Out"] and not values["Fade In"]
    names = {name for name, _kind in stroke_mods.INPUTS}
    assert set(values) == names


def test_array_and_transpose_keep_the_shape_of_a_glide():
    """0.0.36: in the scale a stroke moves whole (its first point by degrees, the rest
    by as many semitones): a glide stays a glide, no zigzags."""
    x = np.linspace(0.5, 2.0, 80)
    z = (61.0 - MB.low_note + 0.5) * H + np.linspace(0, 7 * H, 80)  # C#4 up to G#4
    glide = interpret.StrokeData(x=x, z=z, radius=np.full(80, 0.03), opacity=np.ones(80))
    board = replace(MB, scale="MAJOR", root=0)
    for stack in (layer_mods.Stack(array=layer_mods.Array(count=4, pitch=2)),
                  layer_mods.Stack(transpose=layer_mods.Transpose(steps=3))):
        for out in layer_mods.apply([glide], stack, board):
            moved = out.z - glide.z
            assert np.allclose(moved, moved[0])  # one shift for the whole stroke
            semis = moved[0] / H
            assert semis == pytest.approx(round(semis))
    # The first point lands on the degree: C#4 is read as C4, two degrees up is E4.
    copy = layer_mods.apply([glide], layer_mods.Stack(array=layer_mods.Array(count=2, pitch=2)),
                            board)[1]
    assert (copy.z[0] - glide.z[0]) / H == pytest.approx(3.0)  # C#4 -> E4 + its 0 cents


# --- 0.0.43: the sound on time with the drawing ------------------------------------------

def _heard_at(buf, offset):
    """Seconds (on the voice's clock) when ``buf``, placed at ``offset`` samples, gets
    to half its loudest (5 ms RMS), as synth.attack_rise measures an attack."""
    mono = buf.mean(axis=1).astype(np.float64)
    window = int(0.005 * SR)
    env = np.sqrt(np.convolve(mono * mono, np.ones(window) / window, mode="same"))
    span = env[:int(1.5 * SR)]
    return (offset + int(np.argmax(span >= 0.5 * span.max()))) / SR


@pytest.mark.parametrize("ident", ["S_VIOLIN", "S_FLUTE", "S_CLARINET", "S_PIPEORGAN",
                                   "S_CELLO", "S_HORN"])
def test_slow_attacks_are_heard_on_the_stroke(ident):
    """A bowed or blown note is heard (half its loudness) where its stroke begins: its
    attack starts a little earlier, as players do. Before 0.0.43 a recorded violin or
    clarinet was heard 0.1-0.2 s after the playhead had reached the stroke."""
    note = replace(voice(ident, 69, 1.5), start=1.0)
    late = _heard_at(*synth.render_voice(note, SR, on_time=False)[::-1]) - note.start
    offset, buf = synth.render_voice(note, SR)
    on_time = _heard_at(buf, offset) - note.start
    assert offset < note.start * SR
    assert abs(on_time) < max(0.02, late - synth.MAX_LEAD + 0.02)
    assert abs(on_time) < late


@pytest.mark.parametrize("ident", ["STRINGS", "PAD", "CHOIR"])
def test_slow_synths_start_their_ramp_early(ident):
    """A slow synth is half way up its attack ramp when the playhead reaches the stroke."""
    note = replace(voice(ident, 60, 1.5), start=1.0)
    lead = synth.attack_lead(note, SR)
    assert lead == pytest.approx(min(0.5 * synth.SLOW_ATTACK[ident], synth.MAX_LEAD))
    offset, buf = synth.render_voice(note, SR)
    assert offset == int(round(note.start * SR)) - int(round(lead * SR))
    _o, late = synth.render_voice(note, SR, on_time=False)
    pre = int(round(lead * SR))
    rms = lambda b: float(np.sqrt(np.mean(b ** 2)))  # noqa: E731
    assert rms(buf[pre + int(0.5 * SR):pre + int(1.0 * SR)]) == pytest.approx(
        rms(late[int(0.5 * SR):int(1.0 * SR)]), rel=0.15)  # the same note after the attack


def test_struck_sounds_and_drums_are_not_anticipated():
    for ident in ("SINE", "PLUCK", "KICK", "S_SNARE_ORCH", "S_TAIKO"):
        assert synth.attack_lead(voice(ident), SR) == 0.0
    assert synth.attack_lead(voice("S_PIANO"), SR) < 0.02  # a few ms: already on time


def test_a_sample_plays_from_where_its_sound_starts():
    """A sound with silence before it (a recording, a Campione) is not heard late."""
    rate = 22050
    tone = np.sin(2 * np.pi * 440 * np.arange(rate) / rate).astype(np.float32)
    padded = np.concatenate((np.zeros(rate // 5, np.float32), tone))  # 0.2 s of silence
    synth.register_sample("test-silence", padded, rate, 69, False)
    assert synth.SAMPLES["test-silence"][0].offset == pytest.approx(rate // 5, abs=0.005 * rate)
    note = voice(synth.SAMPLE_PREFIX + "test-silence", 69, 0.8)
    offset, buf = synth.render_voice(note, SR)
    assert abs(_heard_at(buf, offset)) < 0.01


def test_libraries_skip_the_silence_before_a_sample():
    data = np.concatenate((np.zeros(4410, np.float32), np.ones(4410, np.float32)))
    assert libraries._onset(data, 44100, len(data)) == pytest.approx(4410 - 176, abs=2)
    assert libraries._onset(data, 44100, 1000) == 999  # never past the loop start


def test_an_anticipated_attack_at_the_loop_start_comes_from_the_loop_end():
    spec = free_spec(length=2.0)
    line = stroke((0.0, 0.8), (C4_ROW, C4_ROW), instrument="S_VIOLIN")
    looped = mixer.render([mixer.LayerInput("L", [line])], spec, interpret.Mapping(), SR,
                          master_fx=None)
    tail = looped.audio[-int(0.05 * SR):]
    assert np.abs(tail).max() > 1e-4  # the bow starts before the loop comes round
    once = mixer.render([mixer.LayerInput("L", [line])], spec,
                        interpret.Mapping(on_time=False), SR, master_fx=None)
    assert np.abs(once.audio[-int(0.05 * SR):]).max() < np.abs(tail).max()


def test_quantized_legato_reaches_each_note_on_its_row():
    """The slide into a note ends where the line crosses into its row (it used to be
    centred there, so the note was reached half a glide late)."""
    rising = stroke((0.0, 2.0), (C4_ROW, C4_ROW + 1))  # C4 to C#4 at t = 1
    res = interpret.interpret_stroke(rising, free_spec(), interpret.Mapping(), mode="LEGATO",
                                     glide=0.2)
    v = res.voices[0]
    times = v.start + np.arange(len(v.pitch)) / interpret.CONTROL_RATE
    boundary = res.notes[1].start
    assert np.interp(boundary, times, v.pitch) == pytest.approx(61, abs=0.03)
    assert np.interp(boundary - 0.2, times, v.pitch) == pytest.approx(60, abs=0.03)
    assert np.interp(boundary - 0.1, times, v.pitch) == pytest.approx(60.5, abs=0.1)


def test_quantized_legato_stays_on_the_scale_in_a_pause():
    """Between two joined strokes Quantizzata legata holds the note and slides into the
    next only at the end of the pause; Ottica legata draws a line through the pause."""
    spec, mapping = free_spec(), interpret.Mapping()
    first = interpret.interpret_stroke(stroke((1.0, 1.5), (C4_ROW, C4_ROW)), spec, mapping,
                                       "LEGATO").voices[0]
    second = interpret.interpret_stroke(stroke((2.0, 2.5), (C4_ROW + 4, C4_ROW + 4)), spec,
                                        mapping, "LEGATO").voices[0]
    held = interpret.legato_join([first, second], gap=1.0, glide=0.1)[0][1]
    line = interpret.legato_join([first, second], gap=1.0)[0][1]
    times = held.start + np.arange(len(held.pitch)) / interpret.CONTROL_RATE
    early = (times > 1.55) & (times < 1.85)
    assert np.allclose(held.pitch[early], 60, atol=0.01)  # still the C
    assert np.interp(2.0, times, held.pitch) == pytest.approx(64, abs=0.05)
    assert np.interp(1.95, times, held.pitch) == pytest.approx(62, abs=0.5)
    assert np.all(np.abs(line.pitch[early] - 60) > 0.2)  # the optical line slides
    assert np.all(held.amp[early] > 0)  # and both keep sounding


def test_quantized_legato_layers_hold_in_the_pause():
    spec = free_spec(length=4.0, bpm=120.0)
    strokes = [stroke((0.5, 1.0), (C4_ROW, C4_ROW)), stroke((1.4, 1.9), (C4_ROW + 7, C4_ROW + 7))]
    res = mixer.render([mixer.LayerInput("L", strokes, mode="LEGATO", glide=0.05)], spec,
                       interpret.Mapping(), SR, loop=False)
    assert res.voice_count == 1
    assert _energy_at(res.audio, 60, 1.05, 1.3) > 5 * _energy_at(res.audio, 64, 1.05, 1.3)


# --- 0.0.44: quantize strength and legato strength --------------------------------------

def test_quantize_strength_moves_notes_part_of_the_way():
    spec = interpret.BoardSpec(bpm=120.0, time_grid="1_4")  # a grid step of 0.5 s
    line = stroke((1.2, 1.8), (C4_ROW, C4_ROW))
    starts = {}
    for strength in (1.0, 0.5, 0.0):
        res = interpret.interpret_stroke(line, replace(spec, quantize=strength),
                                         interpret.Mapping(), "QUANTIZED")
        starts[strength] = res.notes[0].start
    assert starts[1.0] == pytest.approx(1.0)  # on the grid
    assert starts[0.0] == pytest.approx(1.2, abs=0.01)  # as drawn
    assert starts[0.5] == pytest.approx(1.1, abs=0.01)  # half way
    assert interpret._snap(1.2, 0.5, 0.0) == pytest.approx(1.0)  # default: full strength


def test_quantize_strength_reaches_the_legato_notes():
    spec = interpret.BoardSpec(bpm=120.0, time_grid="1_4")
    rising = stroke((0.1, 2.1), (C4_ROW, C4_ROW + 1))  # into C#4 at t = 1.1
    full = interpret.interpret_stroke(rising, spec, interpret.Mapping(), "LEGATO")
    half = interpret.interpret_stroke(rising, replace(spec, quantize=0.5), interpret.Mapping(),
                                      "LEGATO")
    assert full.notes[1].start == pytest.approx(1.0)
    assert half.notes[1].start == pytest.approx(1.05, abs=0.01)


def test_legato_voices_know_where_their_notes_start():
    rising = stroke((0.0, 2.0), (C4_ROW, C4_ROW + 2))  # C, C#, D
    res = interpret.interpret_stroke(rising, free_spec(), interpret.Mapping(), "LEGATO")
    v = res.voices[0]
    assert v.joints == pytest.approx(tuple(n.start for n in res.notes[1:]))
    spec, mapping = free_spec(), interpret.Mapping()
    a = interpret.interpret_stroke(stroke((1.0, 1.5), (C4_ROW, C4_ROW)), spec, mapping,
                                   "LEGATO").voices[0]
    b = interpret.interpret_stroke(stroke((1.7, 2.2), (C4_ROW + 4, C4_ROW + 4)), spec, mapping,
                                   "LEGATO").voices[0]
    joined = interpret.legato_join([a, b], gap=1.0)[0][1]
    assert joined.joints == pytest.approx((b.start,))


def test_legato_strength_reattacks_each_note():
    rising = stroke((0.0, 2.0), (C4_ROW, C4_ROW + 1))
    v = interpret.interpret_stroke(rising, free_spec(), interpret.Mapping(), "LEGATO").voices[0]
    joint = v.joints[0]
    times = v.start + np.arange(len(v.amp)) / interpret.CONTROL_RATE
    at = lambda voice, t: float(np.interp(t, times, voice.amp))  # noqa: E731
    assert interpret.articulate(v, 1.0) is v  # full legato: unchanged
    half, none = interpret.articulate(v, 0.5), interpret.articulate(v, 0.0)
    assert at(none, joint) == pytest.approx(0.0, abs=1e-6)  # a new attack
    assert at(half, joint) == pytest.approx(0.5 * at(v, joint), rel=0.02)
    for voice in (half, none):  # away from the joint nothing changes
        assert at(voice, joint - 0.3) == pytest.approx(at(v, joint - 0.3))
        assert at(voice, joint + 0.3) == pytest.approx(at(v, joint + 0.3))
    assert np.allclose(none.pitch, v.pitch)  # the pitch still glides


def test_legato_strength_in_the_mix():
    spec = free_spec(length=4.0, bpm=120.0)
    strokes = [stroke((0.5, 1.0), (C4_ROW, C4_ROW)), stroke((1.0, 1.5), (C4_ROW + 4, C4_ROW + 4))]
    def render(strength):
        return mixer.render([mixer.LayerInput("L", strokes, mode="LEGATO",
                                              legato_strength=strength)], spec,
                            interpret.Mapping(), SR, loop=False, master_fx=None)
    tied, detached = render(1.0), render(0.0)
    assert tied.voice_count == detached.voice_count == 1 and tied.key != detached.key
    rms = lambda a, t: float(np.sqrt(np.mean(a[int((t - 0.01) * SR):int((t + 0.01) * SR)] ** 2)))  # noqa: E731
    assert rms(detached.audio, 1.0) < 0.3 * rms(tied.audio, 1.0)
    assert rms(detached.audio, 1.25) == pytest.approx(rms(tied.audio, 1.25), rel=0.1)


@pytest.mark.parametrize("mode", ["LEGATO", "OPTICAL_LEGATO"])
def test_a_stroke_fading_in_over_another_does_not_silence_it(mode):
    """Ale's case: a low stroke is playing, a high one starts over it with Fade In (it
    begins silent). The low one goes on as if it were alone."""
    spec = free_spec(length=4.0, bpm=120.0)
    stack = layer_mods.Stack(fade=layer_mods.Fade(direction="IN"))
    low = stroke((0.3, 2.8), (C4_ROW, C4_ROW), instrument="S_VIOLIN")
    high = stroke((1.0, 2.5), (C4_ROW + 7, C4_ROW + 7), instrument="S_VIOLIN")
    def render(strokes):
        return mixer.render([mixer.LayerInput("L", strokes, mode=mode, mods=stack)], spec,
                            interpret.Mapping(), SR, loop=False, master_fx=None)
    alone, both = render([low]), render([low, high])
    assert both.voice_count == 2
    for t0 in (1.1, 1.6, 2.1):
        assert _energy_at(both.audio, 60, t0, t0 + 0.3) == pytest.approx(
            _energy_at(alone.audio, 60, t0, t0 + 0.3), rel=0.05)


# --- DJ filter ------------------------------------------------------------------------------

def _tone(freq, seconds=1.0):
    t = np.arange(int(seconds * SR)) / SR
    s = np.sin(2 * np.pi * freq * t)
    return np.stack([s, s], axis=1).astype(np.float32)


def _gain_db(out, ref):
    n = len(ref)
    mid = slice(n // 4, 3 * n // 4)
    return 20 * np.log10(np.sqrt(np.mean(out[mid] ** 2)) / np.sqrt(np.mean(ref[mid] ** 2)))


def test_filter_scales_are_logarithmic_and_invert():
    assert effects.filter_hz(0.0) == pytest.approx(20.0)
    assert effects.filter_hz(1.0) == pytest.approx(20000.0)
    assert effects.filter_cutoff(effects.filter_hz(0.37)) == pytest.approx(0.37)
    assert effects.filter_q(0.0) == pytest.approx(0.5) and effects.filter_q(1.0) == pytest.approx(18)


def test_filter_types_cut_what_they_should():
    """At the cutoff (Q 0.5) low and high pass are 6 dB down; far from it they cut a lot."""
    cutoff = float(effects.filter_cutoff(1000.0))
    low = [_gain_db(effects.dj_filter(_tone(f), SR, "LOWPASS", cutoff, 0.0), _tone(f))
           for f in (100, 1000, 8000)]
    high = [_gain_db(effects.dj_filter(_tone(f), SR, "HIGHPASS", cutoff, 0.0), _tone(f))
            for f in (100, 1000, 8000)]
    band = [_gain_db(effects.dj_filter(_tone(f), SR, "BANDPASS", cutoff, 0.0), _tone(f))
            for f in (100, 1000, 8000)]
    assert low[0] > -0.5 and low[1] == pytest.approx(-6.0, abs=0.2) and low[2] < -30
    assert high[0] < -30 and high[1] == pytest.approx(-6.0, abs=0.2) and high[2] > -0.5
    assert band[1] == pytest.approx(0.0, abs=0.2) and band[0] < -10 and band[2] < -10


def test_filter_is_the_biquad_of_the_web_app():
    """The same output as the recursive biquad (Audio EQ Cookbook) of BiquadFilterNode."""
    rng = np.random.default_rng(3)
    x = rng.normal(size=(4000, 2)).astype(np.float32)
    hz, q = float(effects.filter_hz(0.6)), float(effects.filter_q(0.5))
    w0 = 2 * np.pi * hz / SR
    cos, alpha = np.cos(w0), np.sin(w0) / (2 * q)
    b = np.array([(1 - cos) / 2, 1 - cos, (1 - cos) / 2])
    a = np.array([1 + alpha, -2 * cos, 1 - alpha])
    ref = np.zeros(len(x))
    x1 = x2 = y1 = y2 = 0.0
    for i, v in enumerate(x[:, 0].astype(np.float64)):
        y = (b[0] * v + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2) / a[0]
        x2, x1, y2, y1 = x1, v, y1, y
        ref[i] = y
    out = effects.dj_filter(x, SR, "LOWPASS", 0.6, 0.5, 1.0)
    assert np.max(np.abs(out[:len(x), 0] - ref)) < 1e-5


def test_filter_mix_and_off():
    x = _tone(5000, 0.5)
    assert effects.dj_filter(x, SR, "LOWPASS", 0.2, 0.0, 0.0) is x  # mix 0: untouched
    half = effects.dj_filter(x, SR, "LOWPASS", 0.2, 0.0, 0.5)
    assert _gain_db(half, x) == pytest.approx(-6.0, abs=0.3)  # dry half + almost nothing


def test_filter_automation_follows_the_values_in_time():
    """Arrays (one value per sample) go in blocks: constant arrays sound as the numbers,
    a sweep opens the filter while it plays."""
    rng = np.random.default_rng(5)
    x = (rng.normal(size=(2 * SR, 2)) * 0.1).astype(np.float32)
    n = len(x)
    static = effects.dj_filter(x, SR, "LOWPASS", 0.5, 0.4, 1.0)
    blocks = effects.dj_filter(x, SR, "LOWPASS", np.full(n, 0.5), np.full(n, 0.4), 1.0)
    m = min(len(static), len(blocks))
    assert np.max(np.abs(static[:m] - blocks[:m])) < 1e-4
    sweep = effects.dj_filter(x, SR, "LOWPASS", np.linspace(0.1, 1.0, n), 0.2, 1.0)
    early, late = sweep[:n // 4], sweep[3 * n // 4:n]
    assert np.sqrt(np.mean(late ** 2)) > 3 * np.sqrt(np.mean(early ** 2))
    fading = effects.dj_filter(x, SR, "LOWPASS", 0.1, 0.2, np.linspace(1.0, 0.0, n))
    assert np.allclose(fading[n - 10:n], x[n - 10:n], atol=1e-3)  # mix 0 at the end: dry


def test_filter_in_the_layer_chain():
    x = _tone(6000, 0.5)
    fx = mixer.LayerFx(filter_type="LOWPASS", filter_cutoff=0.3, filter_mix=1.0)
    out = effects.apply_chain(x, SR, fx, 120)
    assert _gain_db(out, x) < -30
    assert effects.apply_chain(x, SR, mixer.LayerFx(), 120) is x


def test_web_filter_round_trip():
    available = set(synth.INSTRUMENT_BY_ID)
    text = _web(layers=[{"id": "a", "name": "A", "filter": {
        "on": True, "type": "HIGHPASS", "cutoff": 0.4, "res": 0.7, "mix": 0.8}},
        {"id": "b", "name": "B", "filter": {"on": False, "type": "LOWPASS", "mix": 1}},
        {"id": "c", "name": "C", "filter": {"type": "NOPE", "cutoff": 9, "mix": 1}}])
    project = web_project.parse(text, available)
    a, b, c = project.layers
    assert a.filter == {"type": "HIGHPASS", "cutoff": 0.4, "res": 0.7, "mix": 0.8}
    assert b.filter is None
    assert c.filter == {"type": "LOWPASS", "cutoff": 1.0, "res": 0.0, "mix": 1.0}
    again = web_project.parse(web_project.dump(project), available)
    assert [layer.filter for layer in again.layers] == [a.filter, None, c.filter]


def test_web_effects_and_voice_round_trip():
    import json
    available = set(synth.INSTRUMENT_BY_ID)
    fx = {"use_echo": True, "delay_beats": 0.5, "use_pitch": True, "pitch_shift": 99,
          "use_modulation": True, "mod_kind": "NOPE", "use_canon": True, "canon_voices": 0,
          "use_lofi": False, "lofi": 0.9, "use_grain": "yes"}
    voice = {"text": "Fra Martino", "mode": "SPEAK", "lang": "EN", "female": 2, "vibrato": "x"}
    text = _web(layers=[{"id": "a", "name": "A", "fx": fx, "voice": voice}, {"id": "b", "name": "B"}],
                strokes=[{"id": "s", "layer": "a", "inst": "VOICE", "pts": [[0, 60, 1, 0], [1, 60, 1, 9]]}])
    project = web_project.parse(text, available)
    a, b = project.layers
    assert a.fx == {"use_echo": True, "delay_mix": 0.3, "delay_beats": 0.5, "delay_feedback": 0.35,
                    "use_modulation": True, "mod_kind": "CHORUS", "mod_mix": 0.5, "mod_rate": 0.6,
                    "mod_depth": 0.6, "mod_feedback": 0.4, "use_pitch": True,
                    "pitch_shift": 24.0, "pitch_mix": 1.0, "use_canon": True,
                    "canon_voices": 2, "canon_delay": 4.0, "canon_transpose": 0}
    assert a.voice == {"voice_text": "Fra Martino", "voice_mode": "SPEAK", "voice_language": "EN",
                       "voice_female": 1.0, "voice_child": 0.0, "voice_vibrato": 35.0}
    assert b.fx == {} and b.voice == {}
    assert a.strokes[0].instrument == "VOICE"  # the Voce is sung by Chimera on both sides
    state = json.loads(web_project.dump(project))["state"]
    assert state["layers"][0]["fx"] == a.fx
    assert state["layers"][0]["voice"] == {"text": "Fra Martino", "mode": "SPEAK", "lang": "EN",
                                           "female": 1.0, "child": 0.0, "vibrato": 35.0}
    assert "fx" not in state["layers"][1] and "voice" not in state["layers"][1]
    assert state["strokes"][0]["inst"] == "VOICE"
    # from the add-on's own settings (all of them, as props.layer_values gives them)
    settings = {**{k: v[0] for k, v in web_project.FX_NUMBERS.items()},
                **{k: v[0] for k, v in web_project.FX_CHOICES.items()},
                **{k: False for k in web_project.FX_SWITCHES}, "use_gate": True,
                "gate_shape": "PUMP", "voice_text": "", "voice_mode": "SING"}
    assert web_project.write_fx(settings) == {"use_gate": True, "gate_depth": 1.0,
                                              "gate_beats": 0.25, "gate_shape": "PUMP"}
    assert web_project.write_voice(settings) is None  # a voice left as it is: nothing written


# --- Key changes and chord progressions -----------------------------------------------

def test_key_segments_and_key_at():
    changes = ((4.0, "CHORD_MINOR", 9), (0.0, "MAJOR", 7), (2.0, "BLUES", 2))
    assert music.key_segments("CHROMATIC", 0, changes) == [
        (0.0, "MAJOR", 7), (2.0, "BLUES", 2), (4.0, "CHORD_MINOR", 9)]
    assert music.key_at("MAJOR", 0, (), 3.0) == ("MAJOR", 0)
    assert music.key_at("MAJOR", 0, ((2.0, "MINOR", 9),), 1.99) == ("MAJOR", 0)
    assert music.key_at("MAJOR", 0, ((2.0, "MINOR", 9),), 2.0) == ("MINOR", 9)


def test_snap_in_time_uses_the_key_heard_at_each_moment():
    changes = ((2.0, "CHORD_MINOR", 9),)  # A minor chord from 2 s
    snapped = music.snap_in_time([61, 61, 66], [0.5, 2.5, 3.0], "MAJOR", 0, changes)
    assert list(snapped) == [60, 60, 64]  # C#: C in C major, C in Am; F#: E (A C E)
    assert list(music.snap_in_time([61], [0.0], "MAJOR", 0, ())) == [60]
    assert list(music.in_key(64, [1.0, 3.0], "PENTA_MINOR", 0, changes)) == [False, True]


def test_quantized_stroke_follows_key_changes():
    # A long stroke on the C#4 row: C in C major, then E in E major (C# is in it).
    spec = free_spec(scale="MAJOR", changes=((2.0, "MAJOR", 4),))
    res = interpret.interpret_stroke(stroke((0.5, 3.5), (C4_ROW + 1, C4_ROW + 1)), spec,
                                     interpret.Mapping())
    assert [(n.pitch, round(n.start, 2)) for n in res.notes] == [(60, 0.5), (61, 2.0)]
    legato = interpret.interpret_stroke(stroke((0.5, 3.5), (C4_ROW + 1, C4_ROW + 1)), spec,
                                        interpret.Mapping(), mode="LEGATO")
    assert [n.pitch for n in legato.notes] == [60, 61]
    # Optical reading is continuous: key changes leave it alone.
    optical = interpret.interpret_stroke(stroke((0.5, 3.5), (C4_ROW + 1, C4_ROW + 1)), spec,
                                         interpret.Mapping(), mode="OPTICAL")
    assert np.allclose(optical.voices[0].pitch, 61, atol=0.05)


def test_tonal_cluster_follows_key_changes():
    spec = free_spec(scale="MAJOR", changes=((2.0, "CHORD_MINOR", 9),))
    res = interpret.interpret_stroke(filled((1, 3), C4_ROW, C4_ROW + 4), spec,
                                     interpret.Mapping())
    # C D E, then the A minor chord: C and E go on, D stops where the key changes.
    spans = sorted((n.pitch, round(n.start, 2), round(n.end, 2)) for n in res.notes)
    assert spans == [(60, 1.0, 3.0), (62, 1.0, 2.0), (64, 1.0, 3.0)]


def test_harmony_follows_key_changes():
    spec = free_spec(scale="MAJOR", changes=((2.0, "MINOR", 0),))
    layer = mixer.LayerInput("L1", [stroke((2.5, 3.0), (C4_ROW, C4_ROW))], harmony="THIRD")
    result = mixer.render([layer], spec, interpret.Mapping(), SR)
    assert sorted(n.pitch for n in result.notes) == [60, 63]  # minor third in C minor


def test_draw_sound_tip_pitch_follows_key_changes():
    from grease_pencil_to_music import draw_sound
    spec = interpret.BoardSpec(low_note=48, row_height=H, scale="MAJOR", root=0,
                               changes=((2.0, "MAJOR", 4),))
    assert draw_sound.tip_pitch((13 + 0.5) * H, spec, "QUANTIZED", 36, 1.0) == 60
    assert draw_sound.tip_pitch((13 + 0.5) * H, spec, "QUANTIZED", 36, 2.5) == 61


def test_progressions_and_key_labels():
    pop = music.progression_changes("POP", 2, "MAJOR", 4, 0.5, 8.0)  # D, 120 BPM, 4 bars
    assert pop == [(0.0, "CHORD_MAJOR", 2), (2.0, "CHORD_MAJOR", 9), (4.0, "CHORD_MINOR", 11),
                   (6.0, "CHORD_MAJOR", 7)]
    blues = music.progression_changes("BLUES", 0, "MAJOR", 4, 0.5, 8.0)
    assert len(blues) == 4  # only 4 bars fit in the loop
    fifths = music.progression_changes("FIFTHS", 0, "DORIAN", 2, 0.5, 8.0)
    assert [c[1:] for c in fifths] == [("DORIAN", 0), ("DORIAN", 7), ("DORIAN", 2),
                                       ("DORIAN", 9)]
    assert music.key_label("CHORD_MINOR", 9) == "Am"
    assert music.key_label("CHORD_7", 7, "IT") == "Sol7"
    assert music.key_label("DORIAN", 2) == "D dorica"
    assert music.bar_seconds(3, 120) == pytest.approx(4.0)


# --- Grani and Freeze (grain_fx) ------------------------------------------------------

from grease_pencil_to_music import grain_fx  # noqa: E402


def _held(seconds, start, end, hz=440.0):
    t = np.arange(int(seconds * SR)) / SR
    x = np.zeros((len(t), 2), dtype=np.float32)
    x[:, 0] = x[:, 1] = 0.3 * np.sin(2 * np.pi * hz * t) * ((t >= start) & (t < end))
    return x


def _rms_at(x, a, b):
    return float(np.sqrt(np.mean(np.square(x[int(a * SR):int(b * SR)]))))


def test_effects_off_leave_the_buffer_alone():
    x = _held(1.0, 0.1, 0.5)
    assert grain_fx.grain_delay(x, SR, 0.0, 120) is x
    assert grain_fx.spectral_freeze(x, SR, 0.0, 120) is x
    assert grain_fx.apply(x, SR, mixer.LayerFx(), 120) is x


def test_grain_delay_comes_later_and_keeps_going():
    x = _held(2.0, 0.0, 0.3)
    y = grain_fx.grain_delay(x, SR, 1.0, 120, beats=1.0, size=0.08, spray=0.0, feedback=0.5)
    assert len(y) > len(x)  # the cloud's tail
    assert _rms_at(y, 0.0, 0.25) < 0.02  # fully wet: nothing before the delay (half a second)
    assert _rms_at(y, 0.6, 0.75) > 0.05  # the grains, one beat later
    assert _rms_at(y, 1.1, 1.25) > 0.01  # the feedback goes round again


def test_grain_pitch_moves_the_grains():
    y = grain_fx.grain_delay(_held(2.0, 0.0, 2.0), SR, 1.0, 120, beats=0.25, size=0.1,
                             pitch=12.0, spray=0.0, feedback=0.0)
    part = y[int(0.5 * SR):int(1.5 * SR), 0]
    freqs = np.fft.rfftfreq(len(part), 1 / SR)
    assert freqs[np.argmax(np.abs(np.fft.rfft(part)))] == pytest.approx(880.0, abs=5.0)


def test_grain_delay_follows_automation_and_spray_is_wide():
    curve = effects.Automation(100, np.linspace(0.0, 1.0, 300))
    x = _held(3.0, 0.0, 3.0)
    y = grain_fx.grain_delay(x, SR, curve, 120, size=curve.mapped(lambda v: 0.02 + 0.2 * v),
                             spray=1.0, feedback=0.2)
    assert _rms_at(y, 2.5, 2.9) > 0.05
    assert not np.allclose(y[int(SR):int(2 * SR), 0], y[int(SR):int(2 * SR), 1])


def test_spectral_freeze_holds_the_sound_until_the_next_period():
    x = _held(4.0, 0.5, 1.0)  # a note from 0.5 to 1 s; a period lasts 4 beats = 2 s
    z = grain_fx.spectral_freeze(x, SR, 1.0, 120, every=4.0, smear=0.3)
    assert len(z) == len(x)
    assert _rms_at(z, 0.1, 0.4) < 1e-6  # before the note: nothing to hold
    assert _rms_at(z, 1.2, 1.9) > 0.1  # the note goes on after it ended
    assert _rms_at(z, 2.2, 3.5) < 1e-3  # next period: a new (silent) photograph
    part = z[int(1.2 * SR):int(1.9 * SR), 0]
    freqs = np.fft.rfftfreq(len(part), 1 / SR)
    assert freqs[np.argmax(np.abs(np.fft.rfft(part)))] == pytest.approx(440.0, abs=3.0)


def test_freeze_and_grains_in_the_layer_chain():
    x = _held(2.0, 0.0, 0.3)
    fx = mixer.LayerFx(grain_mix=1.0, grain_beats=1.0, grain_spray=0.0, grain_feedback=0.0)
    y = effects.apply_chain(x, SR, fx, 120)
    assert _rms_at(y, 0.6, 0.75) > 0.05 and _rms_at(y, 0.0, 0.25) < 0.02

# --- 0.0.59: damaged files ------------------------------------------------------------

def _midi_file(count=20):
    notes = [interpret.MidiNote(0.1 * i, 0.1 * i + 0.3, 60 + i % 12, 90) for i in range(count)]
    return midi.build_midi([{"name": "Melodia", "program": 0, "notes": notes}], 120)


def test_midi_parser_reports_damaged_files_as_midi_errors():
    """A cut or damaged .mid is either read (what can be read of it) or refused with
    MidiError: never IndexError / struct.error, which the import did not catch."""
    import random
    good = _midi_file()
    rng = random.Random(3)
    for i in range(1500):
        data = bytearray(good)
        if i % 3 == 0:
            data = data[:rng.randrange(len(data))]
        else:
            for _ in range(rng.randrange(1, 6)):
                data[rng.randrange(len(data))] = rng.randrange(256)
        try:
            midi.parse_midi(bytes(data))
        except midi.MidiError:
            pass
    # A file cut in the middle of its notes keeps the notes before the cut.
    tracks, _bpm = midi.parse_midi(good[:len(good) * 2 // 3])
    assert 0 < len(tracks[0]["notes"]) < 20
    with pytest.raises(midi.MidiError):
        midi.parse_midi(b"MThd")  # only the start of a header


def test_midi_tempo_changes_and_a_zero_tempo():
    """Tempo changes are found by bisection (files with thousands of them), and a tempo
    of 0 (damaged) is skipped instead of dividing by zero."""
    def vlq(value):
        return midi._vlq(value)
    track = bytearray()
    for i in range(400):  # a tempo change every beat, from 120 to 60 BPM
        tempo = int(500000 + i * 1250)
        track += vlq(0 if i == 0 else midi.PPQ) + b"\xff\x51\x03" + tempo.to_bytes(3, "big")
    track += vlq(0) + b"\xff\x51\x03\x00\x00\x00"  # tempo 0
    track += vlq(0) + bytes((0x90, 60, 100)) + vlq(midi.PPQ) + bytes((0x80, 60, 0))
    track += vlq(0) + b"\xff\x2f\x00"
    data = (b"MThd" + struct.pack(">IHHH", 6, 0, 1, midi.PPQ)
            + b"MTrk" + struct.pack(">I", len(track)) + bytes(track))
    tracks, bpm = midi.parse_midi(data)
    assert bpm == pytest.approx(120.0)
    start, end, pitch, _velocity = tracks[0]["notes"][0]
    expected = sum((500000 + i * 1250) / 1e6 for i in range(399))  # 399 beats before it
    assert start == pytest.approx(expected) and pitch == 60
    assert end - start == pytest.approx((500000 + 399 * 1250) / 1e6)


def test_web_project_with_wrong_types_is_refused_or_read():
    """A project from another program (or damaged) with a list where a dict should be, a
    number where a list should be...: ProjectError or a project, nothing else."""
    import copy
    base = {"version": 2, "state": {
        "bpm": 100, "bars": 4, "layers": [{"id": "L1", "name": "x"}],
        "strokes": [{"layer": "L1", "inst": "EPIANO", "pts": [[0, 60, 1, 0], [1, 61, 1, 100]]}],
        "beat": {"on": True, "steps": 16, "tracks": {"KICK": {"p": [1, 0, 0, 0]}}}}}
    weird = [None, 1, "x", [], {}, [1], [[1]], {"a": 1}, -1, True]

    def paths(node, path=()):
        yield path
        if isinstance(node, dict):
            for key, value in node.items():
                yield from paths(value, path + (key,))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                yield from paths(value, path + (index,))

    available = {"EPIANO", "SINE", "KICK"}
    for path in list(paths(base))[1:]:
        for value in weird:
            data = copy.deepcopy(base)
            node = data
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            try:
                web_project.parse(json.dumps(data), available)
            except web_project.ProjectError:
                pass
    project = web_project.parse(json.dumps(base), available)
    assert len(project.layers[0].strokes) == 1


def test_fast_fft_lengths():
    def smooth(n):  # only 2, 3, 5 and 7 as prime factors
        for prime in (2, 3, 5, 7):
            while n % prime == 0:
                n //= prime
        return n == 1

    for n in (1, 2, 13, 97, 1009, 44101, 100003, 2646001):
        size = music.fast_length(n)
        assert size >= n and smooth(size)
        assert not any(smooth(k) for k in range(n, size))  # the smallest
    # The filters of the synths pad to it and give back as many samples.
    signal = np.random.default_rng(0).standard_normal(1009)
    assert len(synth._lowpass(signal, SR, 2000.0)) == 1009
    assert len(synth._highpass(signal, SR, 200.0)) == 1009


def test_web_track_levels_mute_and_scale_their_strokes():
    available = set(synth.INSTRUMENT_BY_ID)
    text = _web(octaves=8, low=21, layers=[
        {"id": "a", "name": "Traccia", "levels": [
            {"id": "v1", "inst": "STRINGS", "vol": 0.5}, {"id": "v2", "inst": "FLUTE", "muted": True}]}],
        strokes=[{"id": "s", "layer": "a", "inst": "STRINGS", "op": 0.8, "pts": [[0, 64.5, 0.5, 0]]},
                 {"id": "t", "layer": "a", "inst": "FLUTE", "pts": [[1, 66.5, 0.5, 0]]},
                 {"id": "u", "layer": "a", "inst": "EPIANO", "pts": [[2, 67.5, 0.5, 0]]}])
    project = web_project.parse(text, available)
    assert (project.board.octaves, project.board.low_note) == (8, 21)
    strokes = project.layers[0].strokes
    assert len(strokes) == 2  # the muted Flute level is left out
    # The opacity is the brightness of the sound: the volume of the level stays on its own.
    assert strokes[0].opacity == pytest.approx(0.8)
    assert project.layers[0].gains == {strokes[0].instrument: 0.5}
    level = json.loads(web_project.dump(project))["state"]["layers"][0]["levels"][0]
    assert (level["inst"], level["vol"]) == ("STRINGS", 0.5)
    assert json.loads(web_project.dump(project))["state"]["octaves"] == 8
    # A track that follows the rule ("off", even empty): only its plugged instruments sound.
    ruled = json.loads(text)
    ruled["state"]["layers"][0]["off"] = ["EPIANO"]
    strokes = web_project.parse(json.dumps(ruled), available).layers[0].strokes
    assert len(strokes) == 1  # Strings; Flute is muted, the Epiano is unplugged
    back = json.loads(web_project.dump(web_project.parse(json.dumps(ruled), available)))
    assert back["state"]["layers"][0]["off"] == ["EPIANO"]  # stays unplugged in the web app
    assert [v["inst"] for v in back["state"]["layers"][0]["levels"]] == ["STRINGS", "FLUTE"]
    assert "off" not in json.loads(web_project.dump(project))["state"]["layers"][0]
    ruled["state"]["layers"][0]["levels"] = []
    assert web_project.parse(json.dumps(ruled), available).layers[0].strokes == []


def test_web_file_keeps_the_last_bar_begun():
    def bars(length):
        board = web_project.Board(bpm=120, length=length)
        return json.loads(web_project.dump(web_project.Project(name="P", board=board)))["state"]["bars"]
    assert [bars(n) for n in (2.0, 20.0, 34.6667, 35.2917)] == [1, 10, 18, 18]


# --- .doodle ---------------------------------------------------------------------------------

def _doodle_json():
    tone = (np.sin(np.arange(4410) / 7) * 12000).astype("<i2")
    left, right = np.full(300, 1000, "<i2"), np.full(300, -1000, "<i2")
    b64 = lambda a: __import__("base64").b64encode(a.tobytes()).decode()  # noqa: E731
    state = {"name": "Prova", "bpm": 100, "bars": 2, "low": 48, "octaves": 3,
             "layers": [{"id": "l1", "name": "Uno"}],
             "strokes": [{"id": "s1", "layer": "l1", "inst": "SMP:a", "pts": [[0, 60, 1, 0], [2, 64, 1, 500]]}],
             "samples": [{"id": "SMP:a", "name": "Campione", "root": 60}],
             "audio": [{"id": "AUD:b", "name": "Clip", "clips": []}]}
    return json.dumps({"app": "grease-pencil-to-music-web", "version": 3, "state": state,
                       "sounds": {"SMP:a": b64(tone)}, "audio": {"AUD:b": [b64(left), b64(right)]}}), tone


def test_doodle_round_trip_keeps_sounds_and_audio(tmp_path):
    import zipfile
    text, tone = _doodle_json()
    path = tmp_path / "prova.doodle"
    manifest = doodle_file.write(str(path), text)
    assert {a["kind"] for a in manifest["assets"]} == {"sound", "audio"}
    with zipfile.ZipFile(path) as zf:
        assert zf.namelist()[0] == "cover.png"
        assert zf.read("cover.png")[:8] == b"\x89PNG\r\n\x1a\n"
        assert "sounds/SMP-a.wav" in zf.namelist() and "audio/AUD-b.wav" in zf.namelist()
        assert "sounds" not in json.loads(zf.read("project.json"))
    back, read_manifest = doodle_file.read(str(path))
    data = json.loads(back)
    assert read_manifest["name"] == "Prova"
    sound = np.frombuffer(__import__("base64").b64decode(data["sounds"]["SMP:a"]), "<i2")
    assert np.array_equal(sound, tone)
    right = np.frombuffer(__import__("base64").b64decode(data["audio"]["AUD:b"][1]), "<i2")
    assert right[0] == -1000 and len(right) == 300
    project = web_project.parse(back, set(synth.INSTRUMENT_BY_ID))
    assert project.sounds[0].data is not None and len(project.layers[0].strokes) == 1
    cover, ext = doodle_file.read_cover(str(path))
    assert ext == "png" and cover[:4] == b"\x89PNG"


def test_doodle_reads_wav_of_other_rates_and_widths():
    import io
    import wave
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(3)
        handle.setframerate(22050)
        handle.writeframes(b"".join(int(v).to_bytes(3, "little", signed=True) for v in [0, 4194304, -4194304, 0] * 50))
    (mono,) = doodle_file.read_wav(out.getvalue())
    assert len(mono) == 400  # 22.05 kHz -> 44.1 kHz
    assert abs(int(mono.max()) - 16383) < 200


def test_doodle_rejects_other_zips(tmp_path):
    import zipfile
    path = tmp_path / "altro.doodle"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ciao.txt", "ciao")
    with pytest.raises(doodle_file.DoodleError):
        doodle_file.read(str(path))


# --- Scrivania (desk graph shared with the web app) ---------------------------------------

def _desk(*links, extra=(), nodes=None):
    return {"nodes": nodes or {}, "extra": list(extra),
            "links": [dict(zip(("id", "from", "to"), link[:3]), out=link[3] if len(link) > 3
                           else "o", **(link[4] if len(link) > 4 else {})) for link in links]}


def test_desk_old_project_gets_mixer_speaker_export():
    desk = desk_graph.wired(None, [("a", "layer"), ("b", "beat")])
    kinds = [x["kind"] for x in desk["extra"]]
    assert kinds == ["mixer", "speaker", "export"] and desk["seen"] == ["a", "b"]
    routes = desk_graph.routes(None, [("a", "layer"), ("b", "beat")])
    assert set(routes) == {"a", "b"} and routes["a"]["vol"] == 1.0


def test_desk_routes_follow_the_wires():
    extra = [{"id": "m", "kind": "mixer"}, {"id": "s", "kind": "speaker"},
             {"id": "e", "kind": "export"}, {"id": "f", "kind": "fx"}]
    desk = _desk(("w1", "a", "m", "o", {"vol": 0.5, "pan": -0.4}), ("w2", "b", "m", "o", {"mute": True}),
                 ("w3", "m", "s"), ("w4", "c", "f"), ("w5", "f", "s", "o", {"vol": 0.8}),
                 ("w6", "d", "e"), extra=extra)
    desk["seen"] = ["a", "b", "c", "d"]
    tracks = [("a", "layer"), ("b", "layer"), ("c", "layer"), ("d", "layer")]
    heard = desk_graph.routes(desk, tracks)
    assert set(heard) == {"a", "c"}  # b: muted wire; d: only to Esporta
    assert heard["a"]["vol"] == pytest.approx(0.5) and heard["a"]["pan"] == pytest.approx(-0.4)
    assert heard["c"]["ways"][0]["fx"] == ["f"] and heard["c"]["vol"] == pytest.approx(0.8)
    assert set(desk_graph.routes(desk, tracks, target="e")) == {"d"}
    desk["nodes"]["m"] = {"x": 0, "y": 0, "m": True}  # a muted Mixer
    assert set(desk_graph.routes(desk, tracks)) == {"c"}
    assert set(desk_graph.routes(desk, tracks, muted=["c"])) == set()


def test_desk_two_ways_sum_and_mix_ab():
    extra = [{"id": "s", "kind": "speaker"}, {"id": "x", "kind": "mix", "set": {"fac": 0.25}}]
    desk = _desk(("w1", "a", "s", "o", {"vol": 0.5}), ("w2", "a", "x"),
                 ("w3", "b", "x", "o", {"port": "b"}), ("w4", "x", "s"), extra=extra)
    desk["seen"] = ["a", "b"]
    heard = desk_graph.routes(desk, [("a", "layer"), ("b", "layer")])
    assert len(heard["a"]["ways"]) == 2 and heard["a"]["vol"] == pytest.approx(0.5 + 0.75)
    assert heard["b"]["vol"] == pytest.approx(0.25)


def test_desk_mixer_row_outputs_and_teleport():
    extra = [{"id": "m", "kind": "mixer"}, {"id": "s", "kind": "speaker"},
             {"id": "t1", "kind": "tele", "ch": 2}, {"id": "t2", "kind": "tele", "ch": 2}]
    desk = _desk(("w1", "a", "m"), ("w2", "b", "m"), ("w3", "m", "t1", "o:w1"),
                 ("w4", "t2", "s"), extra=extra)
    desk["seen"] = ["a", "b"]
    assert set(desk_graph.routes(desk, [("a", "layer"), ("b", "layer")])) == {"a"}


def test_desk_new_track_joins_the_first_mixer_and_layout_places_it():
    desk = desk_graph.wired(None, [("a", "layer")])
    desk = desk_graph.layout(desk, [("a", "layer"), ("n", "layer")])
    assert "n" in desk["seen"] and any(l["from"] == "n" and l["to"] == "mixer"
                                       for l in desk["links"])
    xs = {i: desk["nodes"][i]["x"] for i in ("a", "mixer", "speaker", "export")}
    assert xs["a"] < xs["mixer"] < xs["speaker"] < xs["export"]
    assert desk["nodes"]["a"]["y"] != desk["nodes"]["n"]["y"]


def test_web_project_keeps_track_ids_and_the_desk():
    available = set(synth.INSTRUMENT_BY_ID)
    desk = {"nodes": {"l1": {"x": 10, "y": 20}}, "extra": [{"id": "s", "kind": "speaker"}],
            "links": [{"id": "w", "from": "l1", "out": "o", "to": "s"}], "seen": ["l1"]}
    text = _web(layers=[{"id": "l1", "name": "Uno"}], strokes=[], desk=desk)
    project = web_project.parse(text, available)
    assert project.layers[0].ident == "l1" and project.desk == desk
    state = json.loads(web_project.dump(project))["state"]
    assert state["layers"][0]["id"] == "l1" and state["desk"] == desk


# --- Dinamica e Stereo: EQ, Compressore, Stereo (the web app's LayerFX eq / compressor / stereo)

def test_eq_bands_boost_and_cut():
    low, high = _tone(80, 0.5), _tone(9000, 0.5)
    assert _gain_db(effects.eq(low, SR, low=12.0), low) > 9
    assert abs(_gain_db(effects.eq(high, SR, low=12.0), high)) < 1
    assert _gain_db(effects.eq(high, SR, high=-12.0), high) < -10
    mid = _tone(1000, 0.5)
    assert _gain_db(effects.eq(mid, SR, mid=6.0, mid_hz=1000.0), mid) == pytest.approx(6.0, abs=0.5)
    assert effects.eq(mid, SR) is mid  # every band at 0 dB: off


def test_compressor_evens_out_the_level():
    loud, soft = _tone(440, 0.5) * 0.9, _tone(440, 0.5) * 0.05
    x = np.concatenate((loud, soft)).astype(np.float32)
    out = effects.compressor(x, SR, threshold_db=-24.0, ratio=8.0, attack_ms=2.0, release_ms=50.0)
    rms = lambda y: float(np.sqrt(np.mean(y ** 2)))  # noqa: E731
    n = len(loud)
    before = rms(x[:n]) / rms(x[n:])
    after = rms(out[n // 2:n]) / rms(out[n + n // 2:])
    assert after < before / 4
    assert effects.compressor(x, SR, mix=0.0) is x


def test_stereo_width_and_autopan():
    x = np.stack((_tone(440, 0.5)[:, 0], _tone(660, 0.5)[:, 0]), axis=1).astype(np.float32)
    mono = effects.stereo(x, SR, width=0.0)
    assert np.allclose(mono[:, 0], mono[:, 1])
    assert effects.stereo(x, SR, width=1.0) is x
    centre = np.ones((SR, 2), dtype=np.float32) * 0.5
    panned = effects.stereo(centre, SR, width=1.0, pan=1.0, bpm=120.0, pan_beats=2.0)
    quarter = SR // 4  # a quarter of the 1 s cycle: all on one side
    assert panned[quarter, 0] == pytest.approx(0.0, abs=1e-3)
    assert panned[quarter, 1] == pytest.approx(np.sqrt(2.0) * 0.5, abs=1e-3)


def test_new_effects_in_the_layer_chain_and_web_round_trip():
    x = _tone(80, 0.4)
    out = effects.apply_chain(x, SR, mixer.LayerFx(eq_low=12.0, stereo_width=0.0), 120)
    assert _gain_db(out, x) > 9
    assert np.allclose(out[:, 0], out[:, 1], atol=1e-5)
    squeezed = effects.apply_chain(x * 0.1, SR, mixer.LayerFx(comp_mix=1.0, comp_threshold=-40.0), 120)
    assert _gain_db(squeezed, x * 0.1) != pytest.approx(0.0, abs=0.5)
    raw = {"use_eq": True, "eq_low": 40, "eq_mid_hz": 1200, "use_comp": True, "comp_mix": 0,
           "use_stereo": True, "stereo_pan": 0.5}
    read = web_project.read_fx(raw)
    assert read["eq_low"] == 15.0 and read["eq_mid_hz"] == 1200.0
    assert read["comp_mix"] == 1.0  # switched on at zero: from its default
    assert read["stereo_width"] == 1.5 and read["stereo_pan"] == 0.5
    assert web_project.write_fx(read) == read


# --- Note nodes of the Scrivania (noteChain of the web app) --------------------------------

def _nvoice(start, dur, pitch, inst="EPIANO"):
    n = int(dur * interpret.CONTROL_RATE) + 1
    return interpret.Voice(start=start, duration=dur, pitch=np.full(n, float(pitch)),
                           amp=np.full(n, 0.8), vibrato=np.zeros(n), brightness=np.full(n, 0.7),
                           pan=np.zeros(n), instrument=inst)


def _nspec():
    from types import SimpleNamespace
    return SimpleNamespace(bpm=120.0, scale="MAJOR", root=0, changes=())


def _run(kind, items, **values):
    notes = [interpret.MidiNote(v.start, v.start + v.duration, int(v.pitch[0]), 100,
                                v.instrument) for _t, v in items]
    return note_nodes.chain(items, notes, [{"id": "n1", "kind": kind, "set": values}], _nspec())


def test_note_nodes_hash_rand_is_the_web_apps():
    # the numbers of hashRand in the web app (node) for the same ids
    assert note_nodes.hash_rand("hx1", 0) == pytest.approx(0.3486439739353955)
    assert note_nodes.hash_rand("abcdef", 123) == pytest.approx(-0.6450925096869469)


def test_note_nodes_transpose_scale_and_drums_pass():
    items = [("a", _nvoice(0, 0.5, 61)), ("a", _nvoice(0.5, 0.5, 36, "KICK"))]
    out, notes = _run("transpose", items, semi=2, octs=1)
    assert [float(v.pitch[0]) for _t, v in out] == [36, 61 + 14]  # drums first, untouched
    assert sorted(n.pitch for n in notes) == [36, 75]
    out, _notes = _run("scale", [("a", _nvoice(0, 0.5, 61))])
    assert float(out[0][1].pitch[0]) == 60  # C# to C (below first, as the web app)
    out, _notes = _run("scale", [("a", _nvoice(0, 0.5, 63))], scale="MINOR")
    assert float(out[0][1].pitch[0]) == 63


def test_note_nodes_quantize_chord_and_human():
    out, notes = _run("quant", [("a", _nvoice(0.2, 0.5, 60))], grid=0.5, amount=1)
    assert out[0][1].start == pytest.approx(0.25) and notes[0].start == pytest.approx(0.25)
    out, notes = _run("chord", [("a", _nvoice(0, 1, 62))])  # D in C major: D F A
    assert sorted(float(v.pitch[0]) for _t, v in out) == [62, 65, 69]
    out, _notes = _run("chord", [("a", _nvoice(0, 1, 60))], chord="min")
    assert sorted(float(v.pitch[0]) for _t, v in out) == [60, 63, 67]
    out, _notes = _run("human", [("a", _nvoice(1.0, 0.5, 60))], time=1, vel=1)
    dt = note_nodes.hash_rand("n1", 0) * 0.04
    assert out[0][1].start == pytest.approx(1.0 + dt)


def test_note_nodes_arpeggiator_plays_held_notes_one_at_a_time():
    items = [("a", _nvoice(0, 1.0, 60)), ("b", _nvoice(0, 1.0, 64)), ("a", _nvoice(0, 1.0, 67))]
    out, notes = _run("arp", items, step=0.25, order="up", oct=1, gate=0.5)
    # 120 BPM: a sixteenth is 0.125 s, 8 steps in the second the chord is held
    assert [float(v.pitch[0]) for _t, v in out] == [60, 64, 67] * 2 + [60, 64]
    assert out[1][0] == "b" and out[0][1].duration == pytest.approx(0.0625)
    assert [n.start for n in notes][:3] == pytest.approx([0, 0.125, 0.25])
    out, _notes = _run("arp", items, step=0.25, order="updown")
    assert [float(v.pitch[0]) for _t, v in out][:5] == [60, 64, 67, 64, 60]


def test_value_nodes_like_the_web_app():
    from grease_pencil_to_music import value_nodes
    desk = {"extra": [{"id": "o", "kind": "lfo", "set": {"rate": 1, "depth": 1}},
                      {"id": "n", "kind": "num", "set": {"value": 0.25}},
                      {"id": "i", "kind": "inv", "set": {"amount": 1}},
                      {"id": "f", "kind": "fx"}],
            "links": [{"id": "a", "from": "o", "to": "f", "param": "f:f:mix"},
                      {"id": "b", "from": "n", "to": "i", "param": "f:i:in"},
                      {"id": "c", "from": "i", "to": "f", "param": "f:f:res"},
                      {"id": "d", "from": "n", "to": "f", "param": "f:f:gone", "mute": True}]}
    g = value_nodes.Graph(desk, 4)
    mix = g.param_fn("f:f:mix", 0.5)
    assert mix(0.0) == 0.0 and abs(mix(0.5) - 1.0) < 1e-9  # -cos: low at 0, high at half
    assert abs(g.param_fn("f:f:res", 0.1)(0.3) - 0.75) < 1e-9  # Numero 0.25, inverted
    assert g.param_fn("f:f:gone", 0.4) is None  # a muted wire moves nothing
    assert g.curve("f:f:mix", 0.5, 8).shape == (8,)
    assert 0 <= value_nodes.rand_step(1, 0) < 1


def test_note_nodes_progressione_like_the_web_app():
    from types import SimpleNamespace
    spec = SimpleNamespace(bpm=120.0, scale="MAJOR", root=2, changes=(), length=8.0)
    got, prev = [], None
    for m, v in ((62, "triad"), (66, "seventh"), (69, "ninth"), (71, "triad")):
        c = note_nodes.prog_scale_chord(m, 0, v, spec)
        prev = note_nodes.prog_voice(c, 62, prev)
        got.append([c, prev])
    # progScaleChord / progVoice of the web app (node) on the same notes, in D major
    assert got == [[[62, 66, 69], [57, 62, 66]], [[66, 69, 73, 76], [57, 61, 64, 66]],
                   [[69, 73, 76, 79, 83], [57, 61, 64, 67, 71]], [[71, 74, 78], [59, 62, 66]]]
    assert note_nodes.prog_chord(50, "m7", "triad") == [50, 53, 57, 60]
    assert note_nodes.prog_chord(48, "m", "seventh") == [48, 51, 55, 58]
    # A note coming in: its chord of the scale, plus the bass; nothing coming: the Giro.
    spec0 = SimpleNamespace(bpm=120.0, scale="MAJOR", root=0, changes=(), length=8.0)
    items = [("a", _nvoice(0, 2.0, 60))]
    out, notes = note_nodes.chain(items, [], [{"id": "p", "kind": "prog", "set": {}}], spec0)
    assert sorted({n.pitch % 12 for n in notes}) == [0, 4, 7] and len(out) == 4
    out, notes = note_nodes.chain([("a", _nvoice(0, 0.1, 36, "KICK"))], [],
                                  [{"id": "p", "kind": "prog", "set": {"every": 4}}], spec0)
    assert len({n.start for n in notes}) == 4  # 8 s at 120 bpm, a chord every 4 beats


def test_value_nodes_inviluppo_follows_the_loudness():
    import numpy as np
    from grease_pencil_to_music import value_nodes
    sr = 1000
    audio = np.zeros((sr, 2), np.float32)
    audio[:100] = 0.5  # loud at the start, then silence
    env = value_nodes.loudness(audio, sr, 0.0)
    assert len(env) == 100 and env[0] == pytest.approx(1.0) and env[-1] < 0.05
    g = value_nodes.Graph({"extra": [{"id": "e", "kind": "env", "set": {"amount": -1}},
                                     {"id": "f", "kind": "fx"}],
                           "links": [{"id": "a", "from": "e", "to": "f", "param": "f:f:mix"}]}, 4)
    g.env_data = {"e": env}
    fn = g.param_fn("f:f:mix", 1.0)
    assert fn(0.0) == pytest.approx(0.5) and fn(0.9) > 0.95  # ducked while it is loud


def test_pilot_data_channels():
    import numpy as np
    from types import SimpleNamespace
    from grease_pencil_to_music import pilot_data
    sr, fps = 8000, 25
    t = np.arange(sr * 2) / sr
    tone = (np.sin(2 * np.pi * 220 * t) * (t < 1.0)).astype(np.float32)
    audio = np.stack([tone, tone], axis=1)
    notes = [SimpleNamespace(start=0.0, end=1.0, pitch=57, velocity=100),
             SimpleNamespace(start=0.5, end=1.0, pitch=64, velocity=64)]
    data = pilot_data.analyse(audio, sr, fps, notes, 2.0, bands=6, tail=0.2)
    assert len(data["volume"]) == 50 and data["volume"].max() == pytest.approx(1.0)
    assert data["volume"][10] > 0.9 and data["volume"][40] == 0.0  # loud, then silence
    assert data["colpo"][0] == pytest.approx(1.0) and data["colpo"][13] > 0.7  # 0.52 s
    assert data["colpo"][12] < 0.01  # fell in its tail before the second note (0.5 s)
    assert data["nota"][5] == pytest.approx(57 / 127) and data["nota"][15] == pytest.approx(64 / 127)
    assert data["nota"][40] == 0.0 and data["forza"][15] == pytest.approx(64 / 127)
    bands = data["bande"]
    assert bands.shape == (50, 6)
    loud = int(np.argmax(bands[10]))
    lo, hi = pilot_data.band_edges(6, sr)[loud:loud + 2]
    assert lo <= 220 <= hi  # the 220 Hz tone is in its own band


def test_note_nodes_workflow_kinds_like_the_web_app():
    # 120 BPM: a beat is 0.5 s; the same numbers as tests/web/workflow.spec.js
    items = [("a", _nvoice(0, 0.5, 60)), ("a", _nvoice(0.5, 0.5, 64)), ("a", _nvoice(1.0, 0.5, 67)),
             ("a", _nvoice(1.5, 0.5, 84))]
    assert len(_run("chance", items, prob=1)[0]) == 4 and len(_run("chance", items, prob=0)[0]) == 0
    assert [p.start for _t, p in _run("chance", items, prob=0.5)[0]] == \
        [p.start for _t, p in _run("chance", items, prob=0.5)[0]]
    out, notes = _run("pfilter", items, lo=60, hi=70)
    assert [float(v.pitch[0]) for _t, v in out] == [60, 64, 67] and len(notes) == 3
    assert [n.pitch for n in _run("pfilter", items, lo=60, hi=70, keep="out")[1]] == [84]
    out, notes = _run("echo", items, reps=2, fb=0.5, etime=0.5, esemi=12)
    assert len(out) == 12 and len(notes) == 12
    first = next(v for _t, v in out if 0 < v.start < 0.3 and v.pitch[0] == 72)
    assert first.amp[0] == pytest.approx(0.4)  # 0.8 * 0.5
    assert next(n for n in notes if 0 < n.start < 0.3).velocity == 50
    out, notes = _run("len", items, lmode="fixed", lfix=0.25)
    assert [v.duration for _t, v in out] == pytest.approx([0.125] * 4)
    assert len(out[0][1].pitch) == int(math.ceil(0.125 * interpret.CONTROL_RATE)) + 1
    assert [n.end - n.start for n in notes] == pytest.approx([0.125] * 4)
    out, _notes = _run("len", items, lmode="legato")
    assert [v.duration for _t, v in out] == pytest.approx([0.5] * 4)
    out, _notes = _run("len", items, lfac=2)
    assert [v.duration for _t, v in out] == pytest.approx([1.0] * 4)
    out, notes = _run("vel", items, gain=2)
    assert out[0][1].amp[0] == 1.0 and notes[0].velocity == 127


def test_value_nodes_map_and_smooth_like_the_web_app():
    from grease_pencil_to_music import value_nodes
    desk = {"extra": [{"id": "n", "kind": "num", "set": {"value": 0.5}},
                      {"id": "m", "kind": "map", "set": {"lo": 0.2, "hi": 0.6}},
                      {"id": "m2", "kind": "map", "set": {"steps": 3}},
                      {"id": "s", "kind": "steps", "set": {"n": 2, "len": 2, "v": "0f"}},
                      {"id": "sm", "kind": "smooth", "set": {"time": 2}}],
            "links": [{"id": "a", "from": "n", "to": "m", "param": "f:m:in"},
                      {"id": "b", "from": "n", "to": "m2", "param": "f:m2:in"},
                      {"id": "c", "from": "s", "to": "sm", "param": "f:sm:in"}]}
    g = value_nodes.Graph(desk, 4)
    x = {e["id"]: e for e in desk["extra"]}
    assert g.sig(x["m"], 0.3) == (True, pytest.approx(0.4))
    assert g.sig(x["m2"], 0.1)[1] == pytest.approx(0.5)
    start, late = g.sig(x["sm"], 0.5 + 1e-4)[1], g.sig(x["sm"], 3.99 / 4)[1]
    assert 0.05 < start < 0.3 and late > 0.9


def test_pilot_data_single_outputs_per_note_and_drum():
    from types import SimpleNamespace
    from grease_pencil_to_music import pilot_data
    notes = [SimpleNamespace(start=0.0, end=0.5, pitch=60, velocity=127, instrument="PIANO"),
             SimpleNamespace(start=1.0, end=1.04, pitch=36, velocity=64, instrument="KICK"),
             SimpleNamespace(start=0.5, end=1.0, pitch=64, velocity=64, instrument="PIANO")]

    def is_drum(instrument):
        return instrument == "KICK"
    out = pilot_data.singles(notes, 10, 20, is_drum)
    assert list(out) == ["ritmo_kick", "nota_C4", "nota_E4"]  # drums first, then low to high
    assert out["nota_C4"][:5].tolist() == [1.0] * 5 and out["nota_C4"][5] == 0.0
    assert out["ritmo_kick"][10] == 1.0 and out["ritmo_kick"].sum() == 1.0  # a short hit: one frame
    vel = pilot_data.singles(notes, 10, 20, is_drum, "VELOCITY")
    assert vel["nota_E4"][6] == pytest.approx(64 / 127)
    hit = pilot_data.singles(notes, 10, 20, is_drum, "HIT", tail=0.3)
    assert hit["nota_C4"][0] == pytest.approx(1.0) and hit["nota_C4"][4] < 0.05
    assert pilot_data.note_name(61) == "C#4"


from grease_pencil_to_music import vis_data  # noqa: E402


def test_vis_data_sabbia_rings_in_the_mode_of_each_note():
    # SAND_MODES of the web app: pairs (n, m), n < m, by n² + m², 73 of them (MIDI 28..100)
    assert vis_data.MODES[:4] == [(1, 2), (1, 3), (2, 3), (1, 4)]
    assert len(vis_data.MODES) == 73 and vis_data.mode_of(10) == 0 and vis_data.mode_of(127) == 72
    note = lambda s, e, p, v=100, inst="piano": type("N", (), dict(  # noqa: E731
        start=s, end=e, pitch=p, velocity=v, instrument=inst))()
    fps, count = 24, 96
    notes = [note(0.0, 2.0, 60), note(2.0, 4.0, 72), note(1.0, 3.0, 36, 127, "kick")]
    rows = vis_data.sand_frames(notes, np.full(count, 0.8), fps, count,
                                is_drum=lambda inst: inst == "kick")
    n, m = vis_data.MODES[60 - vis_data.SAND_LO]
    assert rows["p1"][30] == pytest.approx(n * np.pi) and rows["q1"][30] == pytest.approx(m * np.pi)
    assert rows["w1"][30] == pytest.approx(1.0, abs=0.01) and rows["w2"][30] == 0.0  # the kick only shakes
    assert rows["k1"][30] == vis_data.mix_of(60 - vis_data.SAND_LO)
    n2, m2 = vis_data.MODES[72 - vis_data.SAND_LO]
    assert rows["p1"][90] == pytest.approx(n2 * np.pi)  # E5 leads after its start...
    assert rows["w1"][49] > rows["w2"][49] > 0  # ...C4 dies away while it rings up
    assert 0.5 < rows["energia"][40] <= 0.8
    # the sand rests where the plate stands still
    row = {k: v[30] for k, v in rows.items()}
    assert abs(vis_data.sand_field(row, 0.37, 0.61)) <= sum(row[f"w{i}"] for i in (1, 2, 3)) * 2


def test_vis_data_trama_bands_ribbon_and_weave():
    sr, fps = 22050, 24
    t = np.arange(sr * 2) / sr
    audio = np.zeros((len(t), 2), np.float32)
    audio[:sr, 0] = audio[:sr, 1] = 0.5 * np.sin(2 * np.pi * 110 * t[:sr])  # bassi, then silence
    rows = vis_data.weave_frames(audio, sr, fps, 48)
    assert rows["basso"][20] > 0.6 and rows["alto"][20] < 0.3 and rows["guida"][20] == 0
    assert rows["suona"][20] == 1 and rows["suona"][40] == 0
    assert rows["basso"][47] < rows["basso"][23]  # it dies away in the silence
    path = vis_data.ribbon_path(rows)
    assert len(path) == rows["nastro"][-1] == int(rows["suona"].sum())
    assert np.all((path[:, 0] >= 0.1) & (path[:, 0] <= 0.9) & (path[:, 1] >= 0.12) & (path[:, 1] <= 0.88))
    # the weave: a strip shows the last time the playhead was in its step
    loop = 64  # 32 steps of 2 frames
    assert vis_data.weave_cell_frame(10, 5, loop) == 10  # step 5 is now
    assert vis_data.weave_cell_frame(10, 2, loop) == 5  # its last frame in this turn
    assert vis_data.weave_cell_frame(10, 9, loop) == -1  # not painted yet
    assert vis_data.weave_cell_frame(64 + 10, 9, loop) == 19  # painted in the turn before
    assert vis_data.weave_cell_frame(-1, 0, loop) == -1


# --- Imported sounds (sound_data) --------------------------------------------------------

from grease_pencil_to_music import pilot_data, sound_data  # noqa: E402


def _song(rate=44100, seconds=8.0):
    """A kick on every beat (120 BPM), a hi-hat on the off-beats, A4 then C5 over them."""
    n = int(rate * seconds)
    t = np.arange(n) / rate
    rng = np.random.default_rng(3)
    out = 0.12 * np.sin(2 * np.pi * np.where(t < seconds / 2, 440.0, 523.25) * t)
    kicks, hats = np.arange(0.5, seconds - 0.3, 0.5), np.arange(0.75, seconds - 0.3, 0.5)
    for at in kicks:
        i = int(at * rate)
        u = np.arange(int(0.18 * rate)) / rate
        out[i:i + len(u)] += 0.7 * np.sin(2 * np.pi * (55 * u + 3 * (1 - np.exp(-u * 40)))) \
            * np.exp(-u * 22)
    for at in hats:
        i = int(at * rate)
        noise = np.diff(rng.uniform(-1, 1, int(0.05 * rate) + 2), 2)
        out[i:i + len(noise)] += 0.12 * noise * np.exp(-np.arange(len(noise)) / rate * 90)
    return np.repeat(out[:, None], 2, axis=1).astype(np.float32), kicks, hats


def test_imported_sound_hits_and_notes():
    audio, kicks, hats = _song()
    found = sound_data.hits(audio, 44100)
    lows = [n.start for n in found if n.instrument == "BASSI"]
    highs = [n.start for n in found if n.instrument == "ACUTI"]
    assert len(lows) == len(kicks) and np.abs(np.array(lows) - kicks).max() < 0.03
    assert len(highs) == len(hats) and np.abs(np.array(highs) - hats).max() < 0.03
    assert all(n.end > n.start and 1 <= n.velocity <= 127 for n in found)
    tones = sound_data.tones(audio, 44100)
    at = lambda s: next((n.pitch for n in tones if n.start <= s < n.end), None)  # noqa: E731
    assert at(1.4) == 69 and at(6.4) == 72
    assert sound_data.hits(np.zeros((44100, 2)), 44100) == []
    assert sound_data.tones(np.zeros((0, 2)), 44100) == []


def test_bands_and_release():
    audio, kicks, _hats = _song()
    fps, count = 24, 24 * 10  # longer than the sound: silence after it
    low = pilot_data.band(audio, 44100, fps, count, "BASS")
    assert low.max() == 1.0 and low[-20:].max() == 0.0
    assert low[int(1.0 * fps) + 1] > 0.5 > 0.1 > low[int(1.4 * fps)]
    assert pilot_data.spectrum(audio, 44100, fps, count, 8).shape == (count, 8)
    soft = pilot_data.released(np.array([0, 1.0, 0, 0, 0, 0]), 4, 1.0)
    assert list(soft) == [0, 1.0, 0.75, 0.5, 0.25, 0]


# --- Sections, silent drawings and keyframed effects in a .doodle ------------------------

def _web_tone(start, end, row=1.5, **values):
    return web_project.Stroke(x=np.linspace(start, end, 8), z=np.full(8, row),
                              radius=np.full(8, 0.02), instrument="SINE", **values)


def _sections_project(times=(0.0, 5.0), length=2.0, end=7.0):
    from grease_pencil_to_music import web_sections
    layer = web_project.Layer(name="Uno", ident="l1", takes=[
        (0.0, [_web_tone(0.1, 0.6), _web_tone(1.2, 1.9, 2.5)]), (5.0, [_web_tone(0.0, 1.5, 3.5)])])
    layer.strokes = layer.takes[0][1]
    held = web_project.Layer(name="Due", ident="l2", takes=[(0.0, [_web_tone(0.3, 1.8)])])
    held.strokes = held.takes[0][1]
    return web_project.Project(
        name="Prova", board=web_project.Board(bpm=120, length=end, low_note=48, octaves=3),
        layers=[layer, held], sections=web_sections.Sections(
            times=list(times), length=length, end=end))


def _shape(project):
    return [[(round(t, 3), [(round(float(st.x[0]), 3), round(float(st.z[0]), 2))
                            for st in strokes]) for t, strokes in layer.takes]
            for layer in project.layers]


def test_sections_become_one_long_loop_and_come_back():
    project, known = _sections_project(), set(synth.INSTRUMENT_BY_ID)
    text = web_project.dump(project)
    state = json.loads(text)["state"]
    assert state["synth"] == "blender"
    # 0, 2 and 4 seconds (the last one cut at 5), then the second section
    assert state["sections"] == {"len": 4.0, "at": [0.0, 4.0, 8.0, 10.0], "end": 14.0}
    assert state["bars"] == 4
    first = sorted(st["pts"][0][0] for st in state["strokes"] if st["layer"] == "l1")
    assert first == pytest.approx([0.2, 2.4, 4.2, 6.4, 8.2, 10.0])  # no second note in the cut one
    back = web_project.parse(text, known)
    assert back.sections == project.sections
    assert _shape(back) == _shape(project)
    assert web_project.dump(back) == text


def test_a_repetition_changed_in_the_app_becomes_a_keyframe():
    data = json.loads(web_project.dump(_sections_project()))
    known, strokes = set(synth.INSTRUMENT_BY_ID), data["state"]["strokes"]
    moved = next(st for st in strokes if st["layer"] == "l1" and st["pts"][0][0] == 4.2)
    for q in moved["pts"]:
        q[1] += 2
    back = web_project.parse(json.dumps(data), known)
    assert back.sections.times == pytest.approx([0.0, 2.0, 4.0, 5.0])
    one, two = _shape(back)
    assert [t for t, _s in one] == [0.0, 2.0, 4.0, 5.0]
    assert one[1][1][0][1] != one[0][1][0][1]
    assert [t for t, _s in two] == [0.0]  # the other layer goes on as it was
    # drawn after the end: one section more; deleted: an empty drawing
    data = json.loads(web_project.dump(_sections_project()))
    late = dict(strokes[0], id="new", pts=[[14.5, 60.5, 0.5, 0], [15.0, 60.5, 0.5, 200]])
    late.pop("blender", None)
    data["state"]["strokes"] = [st for st in data["state"]["strokes"]
                                if not (st["layer"] == "l1" and st["pts"][0][0] >= 10)] + [late]
    one = _shape(web_project.parse(json.dumps(data), known))[0]
    assert [(t, len(s)) for t, s in one] == [(0.0, 2), (5.0, 0), (7.0, 1)]


def test_sections_longer_than_the_app_or_off_there():
    project, known = _sections_project(times=(0.0, 70.0), end=72.0), set(synth.INSTRUMENT_BY_ID)
    project.layers[0].takes[1] = (70.0, project.layers[0].takes[1][1])
    text = web_project.dump(project)
    state = json.loads(text)["state"]
    assert state["bars"] == 32 and max(state["sections"]["at"]) < 128
    back = web_project.parse(text, known)  # what did not fit was kept aside
    assert back.sections == project.sections and _shape(back) == _shape(project)
    state["sections"]["off"] = True
    assert web_project.parse(json.dumps({"state": state}), known).sections is None


def test_drawings_that_are_not_heard_travel_with_the_layer():
    takes = [(-0.5, [_web_tone(0.0, 1.0)]), (2.0, [_web_tone(0.5, 1.0, 4.5)]), (3.0, [])]
    project = _full_project()
    project.layers[0].takes, project.layers[0].strokes = takes, takes[0][1]
    text = web_project.dump(project)
    state = json.loads(text)["state"]
    assert len(state["strokes"]) == 1 and "sections" not in state
    back = web_project.parse(text, set(synth.INSTRUMENT_BY_ID))
    assert back.sections is None and _shape(back) == _shape(project)
    assert len(back.layers[0].strokes) == 1


def test_curves_of_the_effects_wait_when_the_app_sets_them():
    project = _full_project()
    layer = project.layers[0]
    layer.mods = {"use_echo": True, "delay_mix": 0.8}
    layer.filter = {"type": "LOWPASS", "cutoff": 0.4, "res": 0.1, "mix": 1.0}
    layer.auto = {"delay_mix": np.array([[0.0, 0.0], [1.0, 0.8]]),
                  "use_echo": np.array([[0.0, 1.0], [0.5, 0.0]]),
                  "filter_cutoff": np.array([[0.0, 0.4], [1.0, 0.9]])}
    data, known = json.loads(web_project.dump(project)), set(synth.INSTRUMENT_BY_ID)
    raw = data["state"]["layers"][0]
    assert raw["fxAuto"]["delay_mix"] == {"v": 0.8, "p": [[0.0, 0.0], [1.0, 0.8]]}
    back = web_project.parse(json.dumps(data), known).layers[0].auto
    assert set(back) == set(layer.auto)
    assert np.allclose(back["filter_cutoff"], layer.auto["filter_cutoff"])
    raw["fx"]["delay_mix"] = 0.3  # a slider moved, and the filter switched off
    raw["filter"]["on"] = False
    assert set(web_project.parse(json.dumps(data), known).layers[0].auto) == {"use_echo"}


def test_a_project_of_the_app_keeps_its_own_synths():
    project = web_project.parse(_web(), set(synth.INSTRUMENT_BY_ID))
    assert not project.blender_synths
    assert "synth" not in json.loads(web_project.dump(project))["state"]


# --- Sounds of the desk nobody draws, and the slots of the Teletrasporto ------------------

from grease_pencil_to_music import desk_sounds, vis_data as vis  # noqa: E402


def _tele_desk():
    return {"extra": [{"id": "s", "kind": "speaker"}, {"id": "m", "kind": "mixer"},
                      {"id": "t1", "kind": "tele", "ch": 3}, {"id": "t2", "kind": "tele", "ch": 3}],
            "links": [{"id": "1", "from": "a", "out": "o", "to": "t1", "port": "t1"},
                      {"id": "2", "from": "b", "out": "o", "to": "t1", "port": "t2"},
                      {"id": "3", "from": "t2", "out": "t2", "to": "m", "vol": 0.5},
                      {"id": "4", "from": "m", "out": "o", "to": "s"}]}


def test_what_enters_a_slot_of_a_teletrasporto_comes_out_of_that_slot():
    desk = _tele_desk()
    tracks = [("a", "layer"), ("b", "layer")]
    found = desk_graph.routes({**desk, "seen": ["a", "b"]}, tracks)
    assert set(found) == {"b"} and found["b"]["vol"] == pytest.approx(0.5)  # nobody takes "a" out
    real = {(w["from"], w["to"]) for w in desk_graph.through(desk) if w["to"] == "m"}
    assert real == {("b", "m")}
    # An older project, with no slots: each wire gets one of its own.
    for link in desk["links"]:
        link.pop("port", None)
    assert [w.get("port") for w in desk_graph.slotted(desk)][:2] == ["t1", "t2"]


def test_generators_loop_and_follow_their_curves():
    for kind, _name, _text in desk_sounds.GEN_TYPES:
        audio = desk_sounds.Generator("g", {"type": kind}).render(2.0, 120.0, 22050)
        assert audio.shape == (44100, 2) and np.isfinite(audio).all()
        assert 0.005 < np.abs(audio).max() <= 1.5, kind
        if kind in ("wave", "hum"):  # no click where the loop starts again
            steps = np.abs(np.diff(audio[:, 0])).max()
            assert abs(audio[0, 0] - audio[-1, 0]) <= steps * 1.5 + 1e-3, kind
    quiet = desk_sounds.Generator("g", {"type": "wave"}, {"level": np.linspace(0.0, 1.0, 64)})
    audio = quiet.render(2.0, 120.0, 22050)
    assert np.abs(audio[:2000]).max() < 0.2 * np.abs(audio[-4000:]).max()
    assert repr(quiet) != repr(desk_sounds.Generator("g", {"type": "wave"}))


def test_clips_of_an_audio_track_fall_on_their_beats():
    sound = np.ones((1000, 2), np.float32)
    clips = desk_sounds.read_clips([{"id": "c", "at": 1, "off": 0.5, "len": 9},
                                    {"at": 0, "len": 1}, {"at": 0, "off": 0, "len": -1}, None])
    assert len(clips) == 1
    out = desk_sounds.Clips(sound, clips, "k").render(4.0, 60.0, 1000)
    assert np.flatnonzero(out[:, 0]).min() >= 1000 and np.flatnonzero(out[:, 0]).max() < 1500
    assert out[1250, 1] == 1.0


def test_audio_tracks_of_the_app_are_read_and_written():
    import base64
    pcm = base64.b64encode((np.sin(np.arange(500) * 0.1) * 9000).astype("<i2").tobytes()).decode()
    data = json.loads(_web())
    data["state"]["audio"] = [{"id": "AUD:1", "name": "Voce", "muted": True, "volume": 1.4, "pan": -2,
                               "color": "pink", "clips": [{"id": "c", "at": 1, "off": 0, "len": 2}]},
                              {"id": "no"}]
    data["audio"] = {"AUD:1": [pcm, pcm]}
    project = web_project.parse(json.dumps(data), set(synth.INSTRUMENT_BY_ID))
    track, = project.audio
    assert (track.volume, track.pan, track.muted) == (1.4, -1.0, True) and track.data.shape == (500, 2)
    again = json.loads(web_project.dump(project))
    assert again["audio"]["AUD:1"] == [pcm, pcm]
    assert again["state"]["audio"][0]["clips"] == [{"id": "c", "at": 1.0, "off": 0.0, "len": 2.0}]


def test_meter_spectrum_and_phase_read_what_sounds():
    rate, t = 44100, np.arange(44100) / 44100
    tone = np.sin(2 * np.pi * 1000 * t)
    both = np.column_stack([tone, 0.1 * tone])
    rows, peak = vis.meter_frames(both, rate, 24, 48)
    assert peak == pytest.approx(1.0, abs=1e-3)
    assert rows["sinistra"][12] == pytest.approx(24.0, abs=0.05)  # 0 dB
    assert rows["destra"][12] == pytest.approx(14.0, abs=0.05)  # -20 dB
    assert rows["sinistra"][12] > rows["sinistra"][36] > rows["sinistra"][47]  # comes down
    bands = vis.spectrum_frames(tone, rate, 24, 48)["valore"].reshape(48, vis.SPEC_BANDS)
    assert abs(int(np.argmax(bands[12])) - int(28 * np.log(25) / np.log(400))) <= 1
    assert bands[40].max() < bands[12].max()
    for side, corr in ((tone, 1.0), (-tone, -1.0)):
        rows, dots, count = vis.scope_frames(np.column_stack([tone, side]), rate, 24, 24)
        assert rows["correlazione"][-1] == pytest.approx(corr, abs=0.01)
        assert len(dots["x"]) == 24 * count
        flat = dots["x"] if corr > 0 else dots["y"]
        assert np.abs(flat).max() < 1e-9  # mono: a vertical line; out of phase: it lies flat
    assert vis.scope_frames(tone, rate, 24, 24)[0]["correlazione"][-1] == pytest.approx(1.0, abs=0.01)


# --- January 2027: drum kits, rhythms by genre ---------------------------------------------

def test_kits_and_rhythms_use_percussions_the_addon_has():
    from grease_pencil_to_music import beat, web_instruments
    drums = {r["id"] for r in web_instruments.INSTRUMENTS if r["drum"]}
    for kit in web_instruments.KITS:
        assert set(kit["parts"].values()) <= drums, kit["id"]
        assert set(kit["parts"]) <= set(beat.PART_ORDER)
    for name, groove in beat.GROOVES.items():
        parts = beat.KITS[groove["kit"]][1]
        for rows in (groove["rows"], groove["first"], groove["fill"]):
            assert set(rows) <= set(groove["rows"]) and set(rows) <= set(parts), name
            assert all(set(row) <= set("xX.") for row in rows.values())
        assert all(len(r) in (16, 32) for r in groove["rows"].values())
        assert len(beat.groove_drums(name)) <= 8 and beat.groove_hits(name, 16)
    # the rhythm starts again after four bars
    rock = beat.groove_hits("ROCK", 32)
    assert [(p + 16, *h) for p, *h in rock[:len(rock) // 2]] == rock[len(rock) // 2:]


def test_a_kit_moves_every_part_and_leaves_the_rest():
    from grease_pencil_to_music import beat
    lanes = ["S_RK_KICK", "S_RK_CHINA", "S_BONGO", "NONE", "S_RK_CRASH"]
    assert beat.kit_lanes(lanes, "E909") == ["S_E9_KICK", "S_RK_CHINA", "S_BONGO", "NONE",
                                             "S_E9_CRASH"]


def test_percussions_have_more_takes_strong_and_soft():
    zones = [0, 1, 2, 3]
    takes = [synth.pick_hit(zones, k / 16) for k in range(8)]
    assert takes == [0, 1, 1, 0, 1, 0, 0, 1]  # as hitZone of the web app
    assert [synth.pick_hit(zones, k / 16, 0.4) for k in range(4)] == [2, 3, 3, 2]
    assert synth.pick_hit([0, 1], 1 / 16, 0.4) == 1 and synth.pick_hit([0], 3.0) == 0


def test_web_beat_brings_the_percussions_added_to_it():
    beat = {"on": True, "steps": 16, "volume": 1, "order": ["RK_SNARE", "BONGO"],
            "tracks": {"RK_SNARE": {"p": [1] + [0] * 7 + [2] + [0] * 7},
                       "BONGO": {"p": [0, 0, 0, 0, 1] + [0] * 11}, "KICK": {"p": [1] * 16}}}
    assert web_project.beat_hits(beat, 1) == [(0.0, "RK_SNARE", 0.7), (1.0, "BONGO", 0.7),
                                              (2.0, "RK_SNARE", 1.0)]
