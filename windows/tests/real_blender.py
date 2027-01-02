# SPDX-License-Identifier: GPL-3.0-or-later
"""The lights of the shortcuts in a real Blender on Windows, with a keyboard on paper:
    blender --factory-startup --python windows/tests/real_blender.py   (DOODLE_TEST_DIR, GP2M_ZIP)
Result in DOODLE_TEST_DIR/result.txt; Blender closes by itself."""
import ctypes
import importlib
import os
import pathlib
import sys
import time
import traceback

import bpy

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from paper import DIR, Paper  # noqa: E402

MODULE = "bl_ext.user_default.grease_pencil_to_music"
OWN = bytearray(960)
OWN[:31] = bytes((7, 0xCC, 0, 3, 3, 1, 1, 1, 6, 1, 11, 2, 0, 3, 0, 4, 0, 5, 2, 6, 0, 1, 255, 0, 128, 2,
                  0x6D, 0, 0x6E, 0, 0))
log = open(DIR / "result.txt", "w", encoding="utf-8", buffering=1)


def say(*what):
    print(*what, file=log)


def colors():
    lines = [x for x in (DIR / "lights.txt").read_text().splitlines() if x.startswith("a1")] \
        if (DIR / "lights.txt").exists() else []
    return dict(x.split(":") for x in lines[-1].split()[1:]) if lines else {}


def view():
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    return window, area, next(r for r in area.regions if r.type == "WINDOW")


def until(what, test, seconds=15):
    end = time.monotonic() + seconds
    while not test():
        if time.monotonic() > end:
            raise AssertionError("never happened: " + what)
        yield


def steps():
    bpy.context.preferences.view.show_splash = False
    bpy.ops.extensions.package_install_files(filepath=os.environ["GP2M_ZIP"], repo="user_default",
                                             enable_on_install=True)
    lights = importlib.import_module(MODULE + ".key_lights")
    legion = importlib.import_module(MODULE + ".legion_keyboard")
    assert lights.possible() and lights._lights[0] is not None
    yield from until("the search", lambda: lights._lights[0].status == "MISSING")
    say("no keyboard here:", lights.details())
    (DIR / "profile.bin").write_bytes(OWN)
    legion.Windows.open = lambda self: Paper()
    bpy.ops.gp2m.key_lights_search()
    user = ctypes.WinDLL("user32")
    window, area, region = view()
    user.keybd_event(0x12, 0, 0, 0)  # Windows lets a program that has just had a key come to the front
    user.keybd_event(0x12, 0, 2, 0)
    handle = user.FindWindowW("GHOST_WindowClass", None)
    user.SetForegroundWindow(handle)
    corner = (ctypes.c_long * 2)(region.x + region.width // 2,
                                 window.height - region.y - region.height // 2)
    user.ClientToScreen(handle, corner)
    user.SetCursorPos(corner[0], corner[1])
    yield from until("the lights", lambda: colors().get("5a") == "ff5400")  # G
    say(lights.details())
    say("mouse:", lights._lights[0].system.mouse(), "window:", window.width, window.height, window.x)
    assert colors()["83"] == "ff0000" and colors()["82"] == "0040ff", colors()  # X deletes, Z: view
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.transform.translate("INVOKE_DEFAULT")
    yield from until("the axes", lambda: (colors()["83"], colors()["47"], colors()["82"]) == (
        "ff0000", "00ff00", "0028ff"))
    say("X, Y, Z are red, green, blue")
    bpy.ops.screen.userpref_show()
    bpy.ops.preferences.addon_disable(module=MODULE)
    assert (DIR / "profile.bin").read_bytes()[4:] == OWN[4:], "its own lights did not come back"
    say("GOOD")


running = steps()


def drive():
    try:
        next(running)
        return 0.1
    except StopIteration:
        pass
    except Exception:  # noqa: BLE001
        say(traceback.format_exc())
        try:
            say(sys.modules[MODULE + ".key_lights"].details())
            say(colors())
        except Exception:  # noqa: BLE001
            pass
    log.close()
    os._exit(0)


bpy.app.timers.register(drive, first_interval=1.0, persistent=True)
