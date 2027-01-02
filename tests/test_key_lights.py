# SPDX-License-Identifier: GPL-3.0-or-later
"""The lights of the keyboard: the messages and who drives them (legion_keyboard.py), what each
shortcut is (key_lights.py). The key maps themselves exist only in a Blender with windows."""

import pytest

from grease_pencil_to_music import legion_keyboard as legion

OWN = bytearray(legion.SIZE)  # two effects of its owner, as in windows/tests/smoke.js
OWN[:49] = bytes((7, 0xCC, 0, 3, 3, 1, 1,
                  1, 6, 1, 11, 2, 0, 3, 0, 4, 0, 5, 2, 6, 0, 1, 255, 0, 128, 2, 0x6D, 0, 0x6E, 0,
                  2, 6, 1, 4, 2, 2, 3, 0, 4, 1, 5, 1, 6, 0, 0, 1, 0x65, 0, 0))


class Paper:
    """A keyboard on paper: the profile it keeps, the colours it was told."""

    def __init__(self):
        self.profile, self.colors, self.answer, self.follows = bytearray(OWN), {}, None, False
        self.writes = 0

    def set(self, p):
        p = bytearray(p)
        assert len(p) == legion.SIZE and p[0] == 7
        op, self.answer = p[1], bytearray(p)
        if op == 0xCB:
            self.profile, self.writes = p, self.writes + 1
        elif op == 0xCA:
            self.answer[4] = 3
        elif op == 0xCC:
            self.answer = bytearray(self.profile)
        elif op == 0xD0:
            self.follows = p[4] == 1
        elif op == 0xC4:
            self.answer[5:7] = 9, 20
        elif op == 0xC5:
            for x in range(20):
                code = 1 + p[5] * 20 + x if p[4] == 7 else 0
                self.answer[6 + x * 3:9 + x * 3] = bytes((x, code, 0))
        elif op == 0xA1:
            self.colors = {p[i]: tuple(p[i + 2:i + 5]) for i in range(4, legion.SIZE - 4, 5)
                           if p[i]}
        return True

    def get(self):
        return bytearray(self.answer)

    def close(self):
        pass

    def own(self):
        return self.profile[4:] == OWN[4:]


class Computer:
    """The mutex, the event and the registry, shared by two programs."""
    holder = event = kept = None


class System:
    def __init__(self, computer, paper):
        self.computer, self.paper, self.in_front = computer, paper, False

    def open(self):
        return self.paper

    def front(self):
        return self.in_front

    def take_mutex(self, ask):
        c = self.computer
        if c.holder in (None, self):
            c.holder = self
            c.event = None if ask else c.event
            return True
        c.event = True if ask else c.event
        return False

    def release_mutex(self):
        assert self.computer.holder is self
        self.computer.holder = None

    def wanted(self):
        was, self.computer.event = self.computer.event, None
        return bool(was)

    def load(self):
        return self.computer.kept

    def store(self, p):
        self.computer.kept = p
        return True

    def forget(self):
        self.computer.kept = None


@pytest.fixture
def desk():
    now = [100.0]
    computer, paper = Computer(), Paper()

    def program():
        system = System(computer, paper)
        return system, legion.Lights(system, clock=lambda: now[0])
    return now, computer, paper, program


def test_lights_follow_blender_and_go_back(desk):
    now, computer, paper, program = desk
    system, lights = program()
    lights.show({"KeyX": (255, 0, 0), "nothing": (1, 1, 1)}, (3, 3, 3))
    lights.step()
    assert paper.own() and not paper.writes  # not in front: not touched
    system.in_front = True
    lights.step()
    assert legion.ours(paper.profile) and paper.follows and computer.kept
    assert paper.colors[legion.CODES["KeyX"]] == (255, 0, 0)
    assert paper.colors[legion.CODES["KeyA"]] == (3, 3, 3)
    system.in_front = False
    now[0] += 2
    lights.step()
    assert legion.ours(paper.profile)  # a quick look elsewhere writes nothing
    now[0] += 2
    lights.step()
    assert paper.own() and not paper.follows and computer.kept is None and computer.holder is None
    assert paper.writes == 2


def test_two_programs_take_turns(desk):
    now, computer, paper, program = desk
    (blender, a), (doodle, b) = program(), program()
    a.show({"KeyG": (255, 80, 0)})
    b.show({"KeyG": (0, 0, 255)})
    blender.in_front = True
    a.step()
    b.step()
    blender.in_front, doodle.in_front = False, True
    b.step()  # asks
    assert paper.colors[legion.CODES["KeyG"]] == (255, 80, 0)
    a.step()  # lets go at once
    b.step()
    assert paper.colors[legion.CODES["KeyG"]] == (0, 0, 255) and computer.holder is doodle
    for _ in range(80):
        now[0] += 0.1
        a.step()
        b.step()
    assert paper.follows and paper.writes == 1  # the one in the background touches nothing
    a.finish()
    a._over = True
    a.step()
    assert legion.ours(paper.profile)  # nor when it closes
    doodle.in_front = False
    now[0] += 4
    b.step()
    assert paper.own() and computer.kept is None


def test_a_killed_program_leaves_nothing(desk):
    _now, computer, paper, program = desk
    system, lights = program()
    lights.show({})
    system.in_front = True
    lights.step()
    computer.holder = None  # killed: Windows frees the mutex
    _system, other = program()
    other.step()
    assert paper.own() and computer.kept is None


def test_other_programs_and_sleep(desk):
    now, _computer, paper, program = desk
    system, lights = program()
    lights.show({"KeyA": (9, 9, 9)})
    system.in_front = True
    lights.step()
    paper.set(OWN[:1] + b"\xcb" + OWN[2:])  # an old Doodle.exe puts the owner's lights back
    now[0] += 2.5
    lights.step()
    assert legion.ours(paper.profile) and paper.follows
    paper.follows = False
    now[0] += 60  # asleep
    lights.step()
    assert paper.follows


def test_unknown_profile_is_not_touched(desk):
    _now, computer, paper, program = desk
    paper.profile[7:] = b"\xff" * (legion.SIZE - 7)
    system, lights = program()
    lights.show({})
    system.in_front = True
    lights.step()
    assert not paper.writes and computer.kept is None


def test_italian_layout():
    """The signs are where Windows' Italian layout has them, named as Blender does."""
    italian = {"Semicolon": 0xC0, "Quote": 0xDE, "BracketLeft": 0xBA, "BracketRight": 0xBB,
               "Backslash": 0xBF, "Minus": 0xDB, "Equal": 0xDD, "Backquote": 0xDC,
               "IntlBackslash": 0xE2, "Comma": 0xBC, "Period": 0xBE, "Slash": 0xBD}
    place = {scan: name for name, scan in legion.SCAN.items()}

    def virtual_key(scan):
        name = place[scan]
        return italian.get(name) or ord(name[-1])
    layout = legion.layout(virtual_key)
    assert layout["ACCENT_GRAVE"] == "Semicolon" and layout["MINUS"] == "Slash"
    assert layout["G"] == "KeyG" and layout["ZERO"] == "Digit0" and layout["SLASH"] == "Backslash"
    assert set(layout.values()) == set(legion.SCAN) <= set(legion.CODES)
    assert legion.SCAN["KeyZ"] == 0x2C and legion.SCAN["Backquote"] == 0x29


def test_families_and_modal_axes():
    pytest.importorskip("bpy")
    from grease_pencil_to_music import key_lights as k
    for idname, about, wanted in (
            ("transform.translate", "", "MOVE"), ("object.location_clear", "", "MOVE"),
            ("wm.context_toggle", "tool_settings.use_proportional_edit_objects", "MOVE"),
            ("object.select_all", "", "SELECT"), ("view3d.view_selected", "", "VIEW"),
            ("mesh.select_mode", "", "MODE"), ("wm.tool_set_by_id", "builtin.select", "MODE"),
            ("wm.call_menu", "VIEW3D_MT_add", "ADD"), ("mesh.duplicate_move", "", "ADD"),
            ("wm.call_menu", "VIEW3D_MT_edit_mesh_delete", "DELETE"),
            ("object.hide_view_clear", "", "VIEW"), ("screen.animation_play", "", "TIME"),
            ("anim.keyframe_insert", "", "TIME"), ("gp2m.select_copies", "", "MUSIC"),
            ("ed.undo", "", "OTHER"), ("object.delete", "", "DELETE")):
        assert k.family(idname, about) == wanted, (idname, about)
    assert [k.axis(v) for v in ("AXIS_X", "PLANE_Y", "Z_AXIS", "RESIZE", "CONFIRM")] == \
        ["X", "Y", "Z", None, None]
    assert k.running(["OBJECT_OT_duplicate_move", "TRANSFORM_OT_translate"]) == \
        "Transform Modal Map"
    assert k.running(["SOMEBODY_OT_always_running"]) is None
    assert "3D View" not in k.key_maps("VIEW_3D", "HEADER", "OBJECT")
    assert k.key_maps(None, None, "OBJECT") == ("Screen", "Window")
    assert k.frame({"X": k.AXES["X"], "G": "MOVE", "F19": "MOVE"}, {"X": "KeyX", "G": "KeyG"}) == \
        {"KeyX": (255, 0, 0), "KeyG": (255, 84, 0)}


def test_play_keys_are_where_they_write():
    pytest.importorskip("bpy")
    from grease_pencil_to_music import key_lights as k
    pink = (255, 0, 128)
    italian = {"SEMI_COLON": "BracketLeft", "ACCENT_GRAVE": "Semicolon", "A": "KeyA", "W": "KeyW",
               "ONE": "Digit1", "M": "KeyM"}
    lit = k.frame(k.play_keys(pink, False, True, False), italian)
    assert lit["KeyA"] == lit["Semicolon"] == lit["Quote"] == pink and "BracketLeft" not in lit
    assert lit["KeyW"] == lit["BracketRight"] == k.dim(pink) and lit["KeyM"] == k.WHITE
    assert "Digit1" in lit
    lit = k.frame(k.play_keys(pink, False, False, True), italian)
    assert lit["Numpad1"] == lit["NumpadAdd"] == pink and "Digit1" not in lit


def test_it_says_what_is_wrong(desk):
    now, computer, paper, program = desk
    system, lights = program()
    system.profile = ""
    lights.show({})
    system.in_front = True
    computer.holder = "Doodle.exe"
    lights.step()
    assert lights.status == "TURN"
    computer.holder = None
    good, paper.profile = paper.profile, bytearray(b"\xff" * legion.SIZE)
    paper.profile[0] = 7
    lights.step()
    assert lights.status == "UNKNOWN" and system.profile
    paper.profile = good
    now[0] += legion.Lights.RETRY + 1
    lights.step()
    assert lights.status == "OK"


def test_it_looks_for_the_keyboard_more_than_once(desk):
    _now, _computer, paper, program = desk
    system, lights = program()
    lights.SEARCHES = (0.0, 0.01, 0.01)
    answers = [None, None, paper]
    system.open = lambda: answers.pop(0)
    lights._search()
    assert lights.there and lights.status == "IDLE"
    system.open = lambda: None
    lights._search()
    assert lights.there is False and lights.status == "MISSING"
