# SPDX-License-Identifier: GPL-3.0-or-later
"""A window that lights the keyboard as the Blender add-on does (legion_keyboard.py), for smoke.js:
the real Windows calls, the keyboard on paper of DOODLE_TEST_DIR (PaperKeyboard in src/lights.h)."""
import importlib.util
import os
import pathlib
import tkinter

HERE, DIR = pathlib.Path(__file__).resolve(), pathlib.Path(os.environ["DOODLE_TEST_DIR"])
spec = importlib.util.spec_from_file_location(
    "legion_keyboard", HERE.parents[2] / "grease_pencil_to_music" / "legion_keyboard.py")
legion = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legion)


class Paper:
    def set(self, p):
        op, answer = p[1], bytearray(p)
        line = f"{op:02x} {p[4]} {p[5]}"
        if op == 0xA1:
            line = "a1" + "".join(f" {p[i]:02x}:{p[i + 2]:02x}{p[i + 3]:02x}{p[i + 4]:02x}"
                                  for i in range(4, len(p) - 4, 5) if p[i])
        elif op == 0xCB:
            (DIR / "profile.bin").write_bytes(p)
        elif op == 0xCA:
            answer[4] = 3
        elif op == 0xCC:
            answer = bytearray((DIR / "profile.bin").read_bytes())
        elif op == 0xC4:
            answer[5:7] = 9, 20
        elif op == 0xC5:
            for x in range(20):
                answer[7 + x * 3:9 + x * 3] = bytes((1 + p[5] * 20 + x if p[4] == 7 else 0, 0))
        if op not in (0xCA, 0xCC):
            with open(DIR / "lights.txt", "a", newline="\n") as f:
                f.write(line + "\n")
        self.answer = answer
        return True

    def get(self):
        return self.answer

    def close(self):
        pass


class System(legion.Windows):
    def open(self):
        return Paper()


system = System()
every = system.paths("hid")
print("HID devices:", every, "of the lights:", system.paths(), flush=True)
real = legion.Windows()
assert real.open() is None and real.paths() == []  # no such keyboard on this computer
for path in every:
    handle = real.kernel.CreateFileW(path, 0, 3, None, 3, 0, None)
    if handle not in (None, real.w.HANDLE(-1).value):
        keyboard = legion.HidKeyboard(real, handle)
        assert not keyboard.fits()
        keyboard.close()
layout = system.layout()
print("layout:", layout, flush=True)
assert layout["G"] == "KeyG" and layout["ONE"] == "Digit1" and len(layout) >= 46

root = tkinter.Tk()
root.title("Blender")
root.geometry("400x300+100+100")
lights = legion.Lights(system)
lights.start()
lights.show({"KeyX": (255, 0, 0), "KeyY": (0, 255, 0), "KeyZ": (0, 40, 255)})


def close():
    lights.finish()
    root.destroy()


def look():
    mouse = system.mouse()
    if mouse and not look.said:
        look.said = True
        print("mouse, width, height, left:", mouse, "held:", system.held(), flush=True)
        assert mouse[2:4] == (root.winfo_width(), root.winfo_height()), "not the size of the window"
    root.after(50, look)


look.said = False
root.protocol("WM_DELETE_WINDOW", close)
root.report_callback_exception = lambda *e: (print(*e, flush=True), os._exit(1))
root.after(50, look)
root.after(300, lambda: (DIR / "blender.txt").write_text("here"))
root.mainloop()
