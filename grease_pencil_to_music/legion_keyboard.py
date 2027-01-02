# SPDX-License-Identifier: GPL-3.0-or-later
"""The lights of a Lenovo Legion keyboard (2022-2024, a light under every key), key by key.

The same messages as ``windows/src/lights.h`` of Doodle.exe (ITE controller, USB
048D:C9xx): Lenovo does not document them, they come from Lenovo Legion Toolkit (Bartosz
Cichecki, GPL-3.0) and OpenRGB (GPL-2.0-or-later).

A keyboard shows what a program sends only while its profile holds the "follow the program"
effect. So the profile in use is read and put aside in the registry first, and written back
when Blender is no longer in front, when it closes or, had it been killed, at the next start
(of Blender or of Doodle.exe: they share the place).

One program at a time drives the lights: it holds the mutex ``MUTEX``. Who is in front and
finds it taken sets the event ``WANTED``, and the other, no longer in front, lets go.

Everything that touches the keyboard happens in one thread: a keyboard that does not answer
never holds Blender. Pure Python, no ``bpy``: :class:`Windows` is all that needs Windows.
"""

import threading
import time

SIZE = 960
REPORT, FOLLOW, ALL_KEYS = 7, 13, 0x65
MUTEX = "Local\\DoodleMusicKeyboardLights"
WANTED = "Local\\DoodleMusicKeyboardLightsWanted"
APP_KEY, KEPT = "Software\\Doodle Music", "KeyboardProfile"  # as Doodle.exe

# The number each key has in the controller, by the place it has on the keyboard
# (KeyboardEvent.code, the names lights.h uses too).
CODES = {
    "Escape": 0x01, "Insert": 0x0E, "PrintScreen": 0x0F, "Delete": 0x10, "Home": 0x11,
    "End": 0x12, "PageUp": 0x13, "PageDown": 0x14, "Backquote": 0x16, "Minus": 0x21,
    "Equal": 0x22, "Backspace": 0x38, "Tab": 0x40, "BracketLeft": 0x4C, "BracketRight": 0x4D,
    "CapsLock": 0x55, "Semicolon": 0x5D, "Quote": 0x5F, "Backslash": 0xA8, "Enter": 0x77,
    "ShiftLeft": 0x6A, "IntlBackslash": 0x4E, "Comma": 0x74, "Period": 0x75, "Slash": 0x76,
    "ShiftRight": 0x8D, "ControlLeft": 0x7F, "MetaLeft": 0x96, "AltLeft": 0x97, "Space": 0x98,
    "AltRight": 0x9A, "ControlRight": 0x9B, "ArrowLeft": 0x9C, "ArrowUp": 0x9D,
    "ArrowDown": 0x9F, "ArrowRight": 0xA1, "NumLock": 0x26, "NumpadDivide": 0x27,
    "NumpadMultiply": 0x28, "NumpadSubtract": 0x29, "NumpadAdd": 0x68, "NumpadEnter": 0xA7,
    "NumpadDecimal": 0xA5}
for _letters, _codes in (
        ("QWERTYUIOP", (0x42, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4A, 0x4B)),
        ("ASDFGHJKL", (0x6D, 0x6E, 0x58, 0x59, 0x5A, 0x71, 0x72, 0x5B, 0x5C)),
        ("ZXCVBNM", (0x82, 0x83, 0x6F, 0x70, 0x87, 0x88, 0x73))):
    CODES.update(("Key" + c, code) for c, code in zip(_letters, _codes))
for _i, _code in enumerate((0xA3, 0x8E, 0x90, 0x92, 0x79, 0x7B, 0x7C, 0x4F, 0x50, 0x51)):
    CODES[f"Digit{_i}"] = 0x16 + _i if _i else 0x20
    CODES[f"Numpad{_i}"] = _code
CODES.update((f"F{_i}", 1 + _i) for _i in range(1, 13))


# --- The packets ---------------------------------------------------------------------------

def packet(op, a=0, b=0):
    p = bytearray(SIZE)
    p[:6] = bytes((REPORT, op, 0xC0, 3, a, b))
    return p


def length(p):
    """How long the description of a profile is; 0 if it is not one."""
    i = 7
    if len(p) != SIZE or p[0] != REPORT or not 1 <= p[4] <= 6:
        return 0
    while i < SIZE and p[i]:
        i += 1
        for size in (2, 3, 2):  # the settings of an effect, its colours, its keys
            i += 1 + size * (p[i] if i < SIZE else SIZE)
        if i > SIZE:
            return 0
    return i


def following(profile):
    effect = bytes((1, 1, 6, 1, FOLLOW, 2, 0, 3, 0, 4, 0, 5, 0, 6, 0, 0, 1, ALL_KEYS, 0))
    p = packet(0xCB, profile, 1)
    p[6:6 + len(effect)] = effect
    p[2] = 6 + len(effect)
    return p


def ours(p):
    """Is this profile the "follow the program" one?"""
    return bool(length(p) and p[7] and p[8] == 6 and p[9] == 1 and p[10] == FOLLOW)


def painted(keys, colors, rest):
    """The colours of all the ``keys`` (controller numbers): ``colors`` by key name, the
    others ``rest``. A colour is (r, g, b), 0-255."""
    by_code = {CODES[name]: color for name, color in colors.items() if name in CODES}
    p = packet(0xA1)
    i = 4
    for code in keys:
        if i + 5 > SIZE:
            break
        p[i:i + 5] = bytes((code & 255, code >> 8, *by_code.get(code, rest)))
        i += 5
    return p


# --- The thread ----------------------------------------------------------------------------

class Lights:
    """Shows the last colours given to :meth:`show` while Blender is in front."""

    TICK, AWAY, RETRY, POLL = 2.0, 3.0, 20.0, 0.1
    SEARCHES = (0.0, 2.0, 10.0, 30.0)  # seconds before each look for the keyboard: at the start of
    # the computer, or while another program is talking to it, it may not open at once

    def __init__(self, system, clock=time.monotonic):
        self.system, self.clock = system, clock
        self.there = None  # is there such a keyboard? None: not known yet
        # what is happening, for the Preferences: SEARCH, MISSING, IDLE, OK, TURN (Doodle.exe has
        # the lights), SILENT (it does not answer), OFF (its lights are off), UNKNOWN (its
        # profile is not as expected), SAVE (the registry does not take the profile)
        self.status = "SEARCH"
        self._wake = threading.Condition()
        self._frame, self._over = None, False
        # of the thread
        self._keyboard, self._keys = None, []
        self._on = 0  # the profile that follows Blender
        self._mine = False  # the mutex
        self._shown, self._check = None, 0.0
        self._seen = self._last = clock()
        self._yielded = self._was_front = False
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="Doodle Music lights", daemon=True)
        self._thread.start()

    def show(self, colors, rest=(0, 0, 0)):
        """``colors``: {key name: (r, g, b)}; None gives the keyboard back."""
        frame = None if colors is None else (dict(colors), tuple(rest))
        if frame != self._frame:
            with self._wake:
                self._frame = frame
                self._wake.notify()

    def finish(self, timeout=3.0):
        with self._wake:
            self._over = True
            self._wake.notify()
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self):
        self._search()
        while self.there:
            try:
                self.step()
            except Exception as error:  # noqa: BLE001
                print(f"[Doodle Music] keyboard lights: {error!r}")
                self._lost(self.clock())
            with self._wake:
                if self._over:
                    break
                # nothing to show and nothing to give back: until there is something new
                self._wake.wait(self.POLL if self._frame or self._mine else None)
        if self._keyboard is not None:
            self._release()
            self._keyboard.close()
            self._keyboard = None

    def _search(self):
        for wait in self.SEARCHES:
            with self._wake:
                if self._over or (wait and self._wake.wait_for(lambda: self._over, wait)):
                    break
            try:
                self._keyboard = self.system.open()
            except Exception as error:  # noqa: BLE001 - whatever happens here Blender goes on
                self.system.found = [repr(error)]
                print(f"[Doodle Music] keyboard lights: {error!r}")
            if self._keyboard is not None:
                self.status = "IDLE"
                break
            self.status = "MISSING"  # said at once: it goes on looking
        self.there = self._keyboard is not None

    def step(self):
        """One look at the situation (the thread; the tests call it themselves)."""
        now, frame, over = self.clock(), self._frame, self._over
        if now - self._last > 15 and self._on:  # it was asleep: the controller has forgotten
            self._on = self._check = 0
        self._last = now
        front = self.system.front()
        if front:
            self._seen = now
            if not self._was_front:
                self._yielded, self._check = False, 0.0  # back: no waiting
        self._was_front = front
        want = not over and frame is not None and not self._yielded and (
            front or (self._on and now < self._seen + self.AWAY))
        if want and not front and self.system.wanted():
            # Doodle.exe is in front and waits: it goes on from here, the profile put aside
            # stays aside.
            self._on, self._shown, self._yielded = 0, None, True
            self._release()
        elif want:
            if self._own(True):
                self._light(frame, now)
            else:
                self.status = "TURN"
        elif (self._on or not self._yielded or over) and (self._on or self.system.load()):
            if self._own(False):
                self._yielded = not self._give_back()  # not now: when Blender is back, or closes
                self._release()
        elif self._mine:
            self._release()

    # The mutex

    def _own(self, ask):
        if not self._mine:
            self._mine = self.system.take_mutex(ask)
            if self._mine:
                self._shown = None
        return self._mine

    def _release(self):
        if self._mine:
            self.system.release_mutex()
            self._mine = False

    # Talking to the keyboard

    def _tell(self, p):
        return self._keyboard is not None and self._keyboard.set(p)

    def _read(self, p):
        return self._keyboard.get() if self._tell(p) else None

    def _hello(self):
        if self._keyboard is None:
            self._keyboard = self.system.open()
        if self._keyboard is None:
            return False
        if not self._keys:
            p = self._read(packet(0xC4, 7))
            if not p:
                return False
            rows, wide = min(p[5], 16), min(p[6], 32)
            for row in range(rows + 1):  # the last: the lights that are not keys
                p = self._read(packet(0xC5, 7, row) if row < rows else packet(0xC5, 8))
                for x in range(wide if p else 0):
                    code = p[7 + x * 3] | p[8 + x * 3] << 8
                    if code and code not in self._keys:
                        self._keys.append(code)
        return bool(self._keys)

    def _take(self):
        self.status = "SILENT"  # until it answers
        if not self._hello():
            return False
        p = self._read(packet(0xCA))
        profile = p[4] if p else 0
        if not 1 <= profile <= 6:
            self.status = "OFF" if p else "SILENT"
            return False  # its lights are off: they stay off
        old = self.system.load()
        if old and old[4] != profile and not self._give_back():
            return False
        p = self._read(packet(0xCC, profile))
        if not p:
            return False
        p[4] = profile
        if not length(p):
            self.status, self.system.profile = "UNKNOWN", bytes(p[:64]).hex()
            return False  # not as expected: better not to touch it
        if not ours(p):
            if not self.system.store(bytes(p)):
                self.status = "SAVE"
                return False
            if not self._tell(following(profile)):
                return False
            time.sleep(0.03)
        if not self._tell(packet(0xD0, 1, profile)):
            return False
        self._on, self.status = profile, "OK"
        return True

    def _give_back(self):
        if not self._hello():
            return False
        old = self.system.load()
        profile = old[4] if old else self._on
        done = self._tell(packet(0xD0, 2, profile))
        self._on, self._shown = 0, None
        if not old:
            return done
        size = length(old)
        done = False
        for _try in range(3):
            p = self._read(packet(0xCC, profile))
            if p:
                p[4] = profile
                if not ours(p):  # it is back (or somebody chose new lights meanwhile)
                    done = True
                    break
            p = bytearray(old[:size]) + bytearray(SIZE - size)
            p[1:4] = bytes((0xCB, size & 255, 3))
            self._tell(p)
            time.sleep(0.03)
        if done:
            self.system.forget()
        return done

    def _light(self, frame, now):
        if self._on and now >= self._check:
            p = self._read(packet(0xCA))
            if not p:
                return self._lost(now)
            if p[4] != self._on:  # Fn+Space changes the profile: the lights follow
                self._give_back()
                self._check = 0.0
            else:
                p = self._read(packet(0xCC, self._on))
                if p:
                    p[4] = self._on
                if p and not ours(p):  # somebody else wrote it
                    self._on, self._check = 0, 0.0
                else:
                    self._check, self._shown = now + self.TICK, None
        if not self._on:
            if now < self._check:
                return
            self._check = now + self.RETRY
            if not self._take():
                return
            self._check, self._shown = now + self.TICK, None
        if frame != self._shown:
            if self._tell(painted(self._keys, *frame)):
                self._shown = frame
            else:
                self._lost(now)

    def _lost(self, now):
        if self._keyboard is not None:
            self._keyboard.close()
        self._keyboard = None
        self._on, self._shown, self._check, self.status = 0, None, now + self.RETRY, "SILENT"


# --- Windows -------------------------------------------------------------------------------

# The place of a key on the keyboard -> its scan code: the letters and signs, which are not
# in the same place in every country.
SCAN = {name: code for names, first in (
    ("Digit1 Digit2 Digit3 Digit4 Digit5 Digit6 Digit7 Digit8 Digit9 Digit0 Minus Equal", 0x02),
    ("KeyQ KeyW KeyE KeyR KeyT KeyY KeyU KeyI KeyO KeyP BracketLeft BracketRight", 0x10),
    ("KeyA KeyS KeyD KeyF KeyG KeyH KeyJ KeyK KeyL Semicolon Quote Backquote", 0x1E),
    ("Backslash KeyZ KeyX KeyC KeyV KeyB KeyN KeyM Comma Period Slash", 0x2B),
    ("IntlBackslash", 0x56)) for code, name in enumerate(names.split(), first)}
# Windows' virtual keys -> Blender's names (GHOST_SystemWin32::convertKey).
SIGNS = {0xBA: "SEMI_COLON", 0xBB: "EQUAL", 0xBC: "COMMA", 0xBD: "MINUS", 0xBE: "PERIOD",
         0xBF: "SLASH", 0xC0: "ACCENT_GRAVE", 0xDB: "LEFT_BRACKET", 0xDC: "BACK_SLASH",
         0xDD: "RIGHT_BRACKET", 0xDE: "QUOTE", 0xE2: "GRLESS"}
DIGITS = ("ZERO", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE")


def layout(virtual_key):
    """{Blender's name: place} of letters, digits and signs, ``virtual_key(scan code)``
    being the layout of the computer."""
    out = {}
    for place, scan in SCAN.items():
        vk = virtual_key(scan)
        if 0x30 <= vk <= 0x39:
            name = DIGITS[vk - 0x30]
        elif 0x41 <= vk <= 0x5A:
            name = chr(vk)
        else:
            name = SIGNS.get(vk)
        if name:
            out.setdefault(name, place)
    return out


class Windows:
    """What of Windows the lights need, through ctypes: nothing to install."""

    def __init__(self):
        import ctypes
        import os
        from ctypes import wintypes as w
        self.ct, self.w, self.pid = ctypes, w, os.getpid()
        self.user = ctypes.WinDLL("user32")
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        k, u, handle = self.kernel, self.user, w.HANDLE
        k.CreateMutexW.argtypes, k.CreateMutexW.restype = (w.LPVOID, w.BOOL, w.LPCWSTR), handle
        k.CreateEventW.argtypes = (w.LPVOID, w.BOOL, w.BOOL, w.LPCWSTR)
        k.CreateEventW.restype = handle
        k.CreateFileW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, handle)
        k.CreateFileW.restype = handle
        k.WaitForSingleObject.argtypes = (handle, w.DWORD)
        k.WaitForSingleObject.restype = w.DWORD
        for name in ("ReleaseMutex", "SetEvent", "ResetEvent", "CloseHandle"):
            getattr(k, name).argtypes = (handle,)
        u.GetForegroundWindow.restype = w.HWND
        u.GetWindowThreadProcessId.argtypes = (w.HWND, w.LPDWORD)
        u.GetClientRect.argtypes = (w.HWND, w.LPRECT)
        u.ScreenToClient.argtypes = u.ClientToScreen.argtypes = (w.HWND, w.LPPOINT)
        u.GetCursorPos.argtypes = (w.LPPOINT,)
        u.GetAsyncKeyState.restype = ctypes.c_short
        u.GetKeyboardLayout.restype = w.HKL
        u.MapVirtualKeyExW.argtypes = (w.UINT, w.UINT, w.HKL)
        self.mutex = k.CreateMutexW(None, False, MUTEX)
        self.event = k.CreateEventW(None, False, False, WANTED)
        self._layout = (None, {})
        self.found = []  # what open() saw: a line for each part of a light controller
        self.profile = ""  # the start of a profile that is not as expected

    # The window, the mouse, the keys held (from Blender's thread)

    def _window(self):
        """Blender's window in front, or None."""
        hwnd, pid = self.user.GetForegroundWindow(), self.w.DWORD()
        if hwnd:
            self.user.GetWindowThreadProcessId(hwnd, self.ct.byref(pid))
        return hwnd if pid.value == self.pid else None

    def front(self):
        return self._window() is not None

    def mouse(self):
        """(x, y, width, height, left) of the mouse in the window in front, y from the
        bottom as in Blender; None if no window of Blender is in front."""
        hwnd = self._window()
        if hwnd is None:
            return None
        rect, at, corner = self.w.RECT(), self.w.POINT(), self.w.POINT()
        self.user.GetClientRect(hwnd, self.ct.byref(rect))
        self.user.GetCursorPos(self.ct.byref(at))
        self.user.ScreenToClient(hwnd, self.ct.byref(at))
        self.user.ClientToScreen(hwnd, self.ct.byref(corner))
        return at.x, rect.bottom - 1 - at.y, rect.right, rect.bottom, corner.x

    def held(self):
        """The modifiers held now: (ctrl, shift, alt)."""
        return tuple(self.user.GetAsyncKeyState(vk) < 0 for vk in (0x11, 0x10, 0x12))

    def layout(self):
        """{Blender's key name: place} for the keyboard layout in use."""
        now = self.user.GetKeyboardLayout(0)
        if now != self._layout[0]:
            self._layout = now, layout(lambda scan: self.user.MapVirtualKeyExW(scan, 1, now))
        return self._layout[1]

    # Who drives the lights

    def take_mutex(self, ask):
        """``ask``: tell who holds it that it is wanted."""
        if self.kernel.WaitForSingleObject(self.mutex, 0) in (0, 0x80):  # 0x80: it was killed
            if ask:
                self.kernel.ResetEvent(self.event)
            return True
        if ask:
            self.kernel.SetEvent(self.event)
        return False

    def release_mutex(self):
        self.kernel.ReleaseMutex(self.mutex)

    def wanted(self):
        return self.kernel.WaitForSingleObject(self.event, 0) == 0

    # The profile put aside

    def load(self):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APP_KEY) as key:
                value, kind = winreg.QueryValueEx(key, KEPT)
        except OSError:
            return None
        return value if kind == winreg.REG_BINARY and value and length(value) else None

    def store(self, profile):
        import winreg
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, APP_KEY) as key:
                winreg.SetValueEx(key, KEPT, 0, winreg.REG_BINARY, profile)
        except OSError:
            return False
        return True

    def forget(self):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APP_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, KEPT)
        except OSError:
            pass

    # The keyboard

    def paths(self, name="vid_048d&pid_c9"):
        """The paths of the ITE light controllers: nobody else's device is opened."""
        ct, w = self.ct, self.w

        class Interface(ct.Structure):
            _fields_ = [("size", w.DWORD), ("kind", ct.c_byte * 16), ("flags", w.DWORD),
                        ("reserved", ct.c_size_t)]
        setup, hid = ct.WinDLL("setupapi"), ct.WinDLL("hid")
        kind = (ct.c_byte * 16)()
        hid.HidD_GetHidGuid(ct.byref(kind))
        setup.SetupDiGetClassDevsW.argtypes = (w.LPVOID, w.LPCWSTR, w.HWND, w.DWORD)
        setup.SetupDiGetClassDevsW.restype = w.HANDLE
        setup.SetupDiEnumDeviceInterfaces.argtypes = (w.HANDLE, w.LPVOID, w.LPVOID, w.DWORD,
                                                      w.LPVOID)
        setup.SetupDiGetDeviceInterfaceDetailW.argtypes = (w.HANDLE, w.LPVOID, w.LPVOID, w.DWORD,
                                                           w.LPVOID, w.LPVOID)
        setup.SetupDiDestroyDeviceInfoList.argtypes = (w.HANDLE,)
        every = setup.SetupDiGetClassDevsW(kind, None, None, 0x12)  # present, interfaces
        if every == w.HANDLE(-1).value:
            return []
        found, i = [], 0
        one = Interface(size=ct.sizeof(Interface))
        while setup.SetupDiEnumDeviceInterfaces(every, None, kind, i, ct.byref(one)):
            i += 1
            size = w.DWORD()
            setup.SetupDiGetDeviceInterfaceDetailW(every, ct.byref(one), None, 0,
                                                   ct.byref(size), None)
            if size.value < 8:
                continue
            room = ct.create_string_buffer(size.value + 2)
            # the size of SP_DEVICE_INTERFACE_DETAIL_DATA_W, padding included
            ct.cast(room, w.LPDWORD)[0] = 8 if ct.sizeof(w.LPVOID) == 8 else 6
            if setup.SetupDiGetDeviceInterfaceDetailW(every, ct.byref(one), room, size, None,
                                                      None):
                path = ct.wstring_at(ct.addressof(room) + 4)
                if name in path.lower():
                    found.append(path)
        setup.SetupDiDestroyDeviceInfoList(every)
        return found

    def open(self):
        self.found = found = []
        for path in self.paths():
            handle = self.kernel.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)
            if handle in (None, self.w.HANDLE(-1).value):
                found.append(f"{path} error {self.ct.get_last_error()}")
                continue
            keyboard = HidKeyboard(self, handle)
            sizes = keyboard.sizes()
            found.append(f"{path} sizes {sizes}")
            if sizes and sizes[4] == SIZE:
                return keyboard
            keyboard.close()
        return None


class HidKeyboard:
    def __init__(self, system, handle):
        ct, w = system.ct, system.w
        self.ct, self.handle, self.kernel = ct, handle, system.kernel
        self.hid = ct.WinDLL("hid")
        for name in ("HidD_SetFeature", "HidD_GetFeature"):
            call = getattr(self.hid, name)
            call.argtypes, call.restype = (w.HANDLE, w.LPVOID, w.ULONG), ct.c_ubyte
        self.hid.HidD_GetPreparsedData.argtypes = (w.HANDLE, w.LPVOID)
        self.hid.HidD_GetPreparsedData.restype = ct.c_ubyte
        self.hid.HidD_FreePreparsedData.argtypes = (w.LPVOID,)
        self.hid.HidP_GetCaps.argtypes = (w.LPVOID, w.LPVOID)
        self.hid.HidP_GetCaps.restype = ct.c_ulong

    def sizes(self):
        """(usage, usage page, input, output, feature report length), or None. The part of the
        controller that takes the lights has feature reports of SIZE bytes."""
        about = self.ct.c_void_p()
        if not self.hid.HidD_GetPreparsedData(self.handle, self.ct.byref(about)):
            return None
        caps = (self.ct.c_ushort * 32)()  # HIDP_CAPS
        good = self.hid.HidP_GetCaps(about, caps) == 0x110000
        self.hid.HidD_FreePreparsedData(about)
        return tuple(caps[:5]) if good else None

    def set(self, p):
        return bool(self.hid.HidD_SetFeature(self.handle, bytes(p), SIZE))

    def get(self):
        p = self.ct.create_string_buffer(SIZE)
        p[0] = REPORT
        return bytearray(p.raw) if self.hid.HidD_GetFeature(self.handle, p, SIZE) else None

    def close(self):
        self.kernel.CloseHandle(self.handle)
