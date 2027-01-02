# SPDX-License-Identifier: GPL-3.0-or-later
"""The add-on updates itself from the "blender-addon" release on GitHub, as Doodle.exe does.

Beside the zips the release has ``addon.json``: when it was committed, and the SHA-256 and the
size of the zip of each system (written by tools/build_zip.py). A newer one is downloaded in the
background, checked and kept in the extension's user folder; the next time Blender opens (or with
"Aggiorna ora") Blender's own "Install from Disk" puts it in place, so preferences, wheels and
open files are handled as in an update by hand.

Only zips with ``build.json`` inside do it: those for extensions.blender.org are built without
(that site updates its extensions itself). Nothing is asked to the network when Blender's
"Allow Online Access" is off.
"""

import hashlib
import json
import os
import pathlib
import platform
import sys
import threading
import time
import urllib.request

import bpy

from . import prefs

FEED = "https://github.com/Cre-Pan/Grease-Pencil-to-Music/releases/download/blender-addon"
FIRST_CHECK = 5.0  # seconds after Blender opens
EVERY = 6 * 3600.0
POLL = 0.5  # while a check runs
MAX_SIZE = 256 << 20
MAX_TRIES = 3  # installs of the same version that failed before giving up on it
STAGED = "update.json"

_job = {}  # the check in progress or the last one: state, error


def feed():
    return os.environ.get("DOODLE_ADDON_FEED") or FEED


def _read(path):
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def build_date():
    """When the running version was committed (seconds), 0 for one that does not update itself."""
    global _build
    if _build is None:
        _build = int(_read(pathlib.Path(__file__).with_name("build.json")).get("date", 0))
    return _build


_build = None


def enabled():
    return build_date() > 0 and __package__.startswith("bl_ext.")


def system():
    machine = platform.machine().lower()
    cpu = "arm64" if machine in ("arm64", "aarch64") else "x64"
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux") + "-" + cpu


def date_text(date):
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(date))


def _folder():
    return pathlib.Path(bpy.utils.extension_path_user(__package__, path="", create=True))


def drop_staged(folder):
    for path in (*folder.glob("update-*"), folder / STAGED):
        path.unlink(missing_ok=True)


def staged(folder=None):
    """The downloaded update waiting to be installed, or {}."""
    folder = folder or _folder()
    data = _read(folder / STAGED)
    if data and (folder / data.get("file", "?")).is_file() and data["date"] > build_date():
        return data
    return {}


# --- Download (its own thread: no bpy here) --------------------------------------------------

def _get(url, limit):
    request = urllib.request.Request(url, headers={"User-Agent": "Doodle-Music-addon"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        data = answer.read(limit + 1)
    if len(data) > limit:
        raise ValueError("file troppo grande")
    return data


def fetch(source, folder, mine, blender, target):
    """Download the release of ``source`` if newer than ``mine``. Returns READY, CURRENT or
    BLENDER (it needs a newer Blender)."""
    info = json.loads(_get(source + "/addon.json", 65536))
    date, entry = int(info["date"]), info["files"].get(target)
    have = _read(folder / STAGED)
    if date <= mine or entry is None:
        return "CURRENT"
    if tuple(info["blender_min"]) > blender:
        return "BLENDER"
    if have.get("date") == date and (folder / have["file"]).is_file():
        return "READY"
    size = int(entry["size"])
    if size > MAX_SIZE:
        raise ValueError("file troppo grande")
    data = _get(f"{source}/{entry['name']}", size)
    if len(data) != size or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("il file scaricato non è completo")
    drop_staged(folder)
    name = f"update-{date}.zip"
    (folder / name).write_bytes(data)
    # Last, in one go: what it names is complete.
    partial = folder / "update-json.tmp"
    partial.write_text(json.dumps({"date": date, "version": str(info["version"]), "file": name,
                                   "sha256": entry["sha256"], "tries": 0}), encoding="utf-8")
    partial.replace(folder / STAGED)
    return "READY"


def _work(job, *args):
    try:
        job["state"] = fetch(*args)
    except Exception as exc:  # no network, a release being written: again at the next check
        job.update(state="ERROR", error=str(exc))


def busy():
    return _job.get("state") == "BUSY"


def check():
    """Look for an update in the background. False when it cannot."""
    global _job
    if not enabled() or not bpy.app.online_access or busy():
        return False
    _job = {"state": "BUSY"}
    threading.Thread(target=_work, name="doodle-update", daemon=True,
                     args=(_job, feed(), _folder(), build_date(), tuple(bpy.app.version),
                           system())).start()
    if not bpy.app.timers.is_registered(_poll):
        bpy.app.timers.register(_poll, first_interval=POLL, persistent=True)
    return True


def _poll():
    if busy():
        return POLL
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {"PREFERENCES", "VIEW_3D", "PROPERTIES"}:
                area.tag_redraw()
    return None


# --- Install ---------------------------------------------------------------------------------

def install():
    """Put the downloaded update in place of this version. This module is unloaded meanwhile:
    everything needed afterwards is read before. Returns an error, or "" when done."""
    folder, data = _folder(), staged()
    if not data:
        return "Nessun aggiornamento da installare"
    path = folder / data["file"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != data["sha256"]:
        drop_staged(folder)
        return "Il file scaricato è rovinato: si scarica di nuovo"
    data["tries"] += 1  # before: a version that closes Blender is not tried forever
    (folder / STAGED).write_text(json.dumps(data), encoding="utf-8")
    build = pathlib.Path(__file__).with_name("build.json")
    repo = __package__.split(".")[1]
    windows = bpy.context.window_manager.windows
    override = {} if bpy.context.window or not windows else {"window": windows[0]}
    error = ""
    try:
        with bpy.context.temp_override(**override):
            bpy.ops.extensions.package_install_files("EXEC_DEFAULT", filepath=str(path), repo=repo,
                                                     enable_on_install=True)
    except RuntimeError as exc:  # an error reported by the operator
        error = str(exc).strip()
    if _read(build).get("date") == data["date"]:
        drop_staged(folder)
        print(f"Doodle Music: aggiornato alla versione del {date_text(data['date'])}")
        return ""
    print(f"Doodle Music: aggiornamento non riuscito: {error}")
    return error or "Blender non ha installato l'aggiornamento"


def _startup():
    """An update downloaded the last time goes in now, before the work starts."""
    data = staged()
    if data and automatic() and data["tries"] < MAX_TRIES:
        install()
    return None


def _install_now():
    global _job
    error = install()
    if error:
        _job = {"state": "ERROR", "error": error}
    return None


def automatic():
    return bool(getattr(prefs.get_prefs(), "auto_update", True))


def _regular():
    if automatic():
        check()
    return EVERY


# --- Interface -------------------------------------------------------------------------------

class GP2M_OT_update_check(bpy.types.Operator):
    """Cerca una versione più nuova dell'add-on e la scarica"""

    bl_idname = "gp2m.update_check"
    bl_label = "Cerca aggiornamenti"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls, _context):
        return bpy.app.online_access and not busy()

    def execute(self, _context):
        return {"FINISHED"} if check() else {"CANCELLED"}


class GP2M_OT_update_now(bpy.types.Operator):
    """Installa subito la versione scaricata. Il file aperto resta com'è"""

    bl_idname = "gp2m.update_now"
    bl_label = "Aggiorna ora"
    bl_options = {"INTERNAL"}

    def execute(self, _context):
        # Not from here: this operator's own class is about to be unregistered.
        if not bpy.app.timers.is_registered(_install_now):
            bpy.app.timers.register(_install_now, first_interval=0.05)
        return {"FINISHED"}


def draw_notice(layout):
    """One button in the Musica panel, only when there is something to do."""
    if not enabled():
        return
    if staged_cached():
        layout.operator("gp2m.update_now", icon="IMPORT")
    elif automatic() and not bpy.app.online_access:
        layout.operator("extensions.userpref_allow_online", text="Consenti aggiornamenti",
                        icon="INTERNET_OFFLINE")


def staged_cached():
    """``staged`` for the interface: the disk is read again only after a check."""
    if "staged" not in _job or busy():
        _job["staged"] = staged()
    return _job["staged"]


def draw_preferences(col, settings):
    col.prop(settings, "auto_update")
    col.label(text=f"Questa versione: {date_text(build_date())}")
    ready, state = staged_cached(), _job.get("state")
    if not bpy.app.online_access:
        row = col.row(align=False)
        row.label(text="Internet è spento in Blender", icon="INTERNET_OFFLINE")
        row.operator("extensions.userpref_allow_online", text="Consenti")
    elif state == "BUSY":
        col.label(text="Cerco e scarico…", icon="SORTTIME")
    elif state == "ERROR":
        col.label(text=f"Non riuscito: {_job['error']}", icon="ERROR")
    elif state == "BLENDER":
        col.label(text="La versione nuova vuole un Blender più recente", icon="INFO")
    elif state == "CURRENT" and not ready:
        col.label(text="È l'ultima versione", icon="CHECKMARK")
    if ready:
        col.label(text=f"Pronta quella del {date_text(ready['date'])}: si installa quando "
                  "riapri Blender", icon="IMPORT")
        col.operator("gp2m.update_now")
    elif bpy.app.online_access:
        col.operator("gp2m.update_check")


classes = (GP2M_OT_update_check, GP2M_OT_update_now)
_TIMERS = (_startup, _regular, _poll, _install_now)


def register():
    if bpy.app.background or not enabled():
        return
    folder = _folder()
    if not staged(folder):
        drop_staged(folder)  # the one just installed, or older than this
    bpy.app.timers.register(_startup, first_interval=0.1, persistent=True)
    bpy.app.timers.register(_regular, first_interval=FIRST_CHECK, persistent=True)


def unregister():
    for timer in _TIMERS:
        if bpy.app.timers.is_registered(timer):
            bpy.app.timers.unregister(timer)
