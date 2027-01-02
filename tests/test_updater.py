# SPDX-License-Identifier: GPL-3.0-or-later
"""The add-on that updates itself: a release served here, downloaded, checked and installed by
Blender over the running version, with its preferences and the open composition."""

import functools
import hashlib
import http.server
import json
import pathlib
import sys
import threading
import time

import pytest

bpy = pytest.importorskip("bpy")
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_zip  # noqa: E402

MODULE = "bl_ext.user_default.grease_pencil_to_music"
OLD, NEW = 1000, 2000
NEWER_BLENDER = (99, 0, 0)


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def updater():
    return sys.modules[MODULE + ".updater"]


@pytest.fixture(scope="module")
def release(tmp_path_factory):
    """The old version installed, and the address and folder of a release with the new one."""
    bpy.ops.wm.read_factory_settings(use_empty=False)
    from platform import machine
    cpu = "arm64" if machine().lower() in ("arm64", "aarch64") else "x64"
    target = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux") + "-" + cpu
    old = build_zip.build(tmp_path_factory.mktemp("old"), target, OLD)
    folder = tmp_path_factory.mktemp("release")
    build_zip.write_feed({target: build_zip.build(folder, target, NEW)}, folder, NEW)
    bpy.ops.extensions.package_install_files(filepath=str(old), repo="user_default",
                                             enable_on_install=True)
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    assert updater().system() == target
    yield f"http://127.0.0.1:{server.server_port}", folder, target
    server.shutdown()
    bpy.ops.preferences.addon_disable(module=MODULE)


def fetch(source, folder, mine=OLD, blender=None, target=None):
    return updater().fetch(source, folder, mine, blender or tuple(bpy.app.version),
                           target or updater().system())


def test_what_is_not_downloaded(release, tmp_path):
    source, folder, _target = release
    assert fetch(source, tmp_path, mine=NEW) == "CURRENT"
    assert fetch(source, tmp_path, target="amiga-x64") == "CURRENT"
    info = json.loads((folder / "addon.json").read_text())
    try:
        (folder / "addon.json").write_text(json.dumps({**info, "blender_min": NEWER_BLENDER}))
        assert fetch(source, tmp_path) == "BLENDER"
        # A release being written: the zip is not the one addon.json speaks of.
        broken = json.loads(json.dumps(info))
        broken["files"][updater().system()]["sha256"] = "0" * 64
        (folder / "addon.json").write_text(json.dumps(broken))
        with pytest.raises(ValueError):
            fetch(source, tmp_path)
    finally:
        (folder / "addon.json").write_text(json.dumps(info))
    assert list(tmp_path.iterdir()) == []


def test_offline_and_store_never_ask(release, monkeypatch):
    if not bpy.app.online_access:
        assert updater().check() is False
    monkeypatch.setattr(updater(), "_build", 0)  # no build.json: the zip of the store
    assert not updater().enabled() and updater().check() is False


def test_a_spoiled_download_is_not_installed(release):
    module = updater()
    folder = module._folder()
    assert fetch(release[0], folder) == "READY"
    (folder / module.staged()["file"]).write_bytes(b"not a zip")
    assert module.install()
    assert not module.staged() and updater() is module and module.build_date() == OLD


def test_update_keeps_preferences_and_the_open_file(release):
    module = updater()
    folder = module._folder()
    bpy.ops.gp2m.add_composition()
    obj = bpy.context.object
    obj.gp2m.bpm = 97.0
    bpy.context.preferences.addons[MODULE].preferences.mp3_bitrate = 256

    job = {"state": "BUSY"}
    thread = threading.Thread(target=module._work, args=(
        job, release[0], folder, OLD, tuple(bpy.app.version), release[2]))
    thread.start()
    thread.join(60)
    assert job == {"state": "READY"}
    assert module.staged()["date"] == NEW
    assert fetch(release[0], folder) == "READY"  # not downloaded twice

    start = time.time()
    module._startup()
    print(f"installed in {time.time() - start:.1f} s")
    assert updater() is not module and updater().build_date() == NEW
    assert not updater().staged() and not (folder / module.STAGED).exists()
    assert bpy.context.preferences.addons[MODULE].preferences.mp3_bitrate == 256
    obj = bpy.context.object
    assert obj.gp2m.bpm == pytest.approx(97.0)
    assert MODULE + ".engine" in sys.modules
    assert fetch(release[0], folder, mine=updater().build_date()) == "CURRENT"


def test_a_version_that_does_not_install_is_left_alone(release):
    module = updater()
    folder = module._folder()
    bad = folder / "update-3000.zip"
    bad.write_bytes(b"not a zip")
    (folder / module.STAGED).write_text(json.dumps({
        "date": 3000, "version": "9", "file": bad.name, "tries": 0,
        "sha256": hashlib.sha256(b"not a zip").hexdigest()}))
    for _ in range(module.MAX_TRIES + 2):
        updater()._startup()
    now = updater()
    assert now.staged()["tries"] == now.MAX_TRIES
    assert now.build_date() == NEW and hasattr(bpy.types.Object, "gp2m")  # still working
    now.drop_staged(folder)
