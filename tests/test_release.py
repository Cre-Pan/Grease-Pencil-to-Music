# SPDX-License-Identifier: GPL-3.0-or-later
"""Release packaging: one zip per platform, each accepted by Blender's own validator
(the same checks extensions.blender.org runs on upload)."""

import pathlib
import subprocess
import sys
import tomllib
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_zip  # noqa: E402

PLATFORMS = {"windows-x64", "windows-arm64", "macos-x64", "macos-arm64", "linux-x64"}


def manifest():
    return tomllib.loads((build_zip.PACKAGE / build_zip.MANIFEST).read_text(encoding="utf-8"))


def test_manifest_fits_extensions_platform():
    data = manifest()
    assert data["platforms"] and set(data["platforms"]) <= PLATFORMS
    assert len(data["tagline"]) <= 64 and data["tagline"][-1] not in ".!?"
    for reason in data.get("permissions", {}).values():
        assert len(reason) <= 64 and reason[-1] not in ".!?"


@pytest.fixture(scope="module")
def zips(tmp_path_factory):
    out = tmp_path_factory.mktemp("dist")
    return {p: build_zip.build(out, p) for p in manifest()["platforms"]}


def test_every_platform_has_its_wheels(zips):
    for platform, path in zips.items():
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            text = archive.read("blender_manifest.toml").decode("utf-8")
        built = tomllib.loads(text)
        assert built["platforms"] == [platform]
        wheels = [n for n in names if n.startswith("wheels/")]
        assert {pathlib.Path(w).name.split("-")[0] for w in wheels} == {"rtmidi2", "wasmtime"}
        assert sorted(built["wheels"]) == sorted("./" + w for w in wheels)
        assert path.name.endswith(platform.replace("-", "_") + ".zip")
        assert not any("__pycache__" in n or n.endswith(".pyc") for n in names)
        assert "LICENSE" in names


def test_blender_validator_accepts_every_zip(zips):
    bpy = pytest.importorskip("bpy")
    script = pathlib.Path(bpy.utils.system_resource("SCRIPTS")) / "addons_core" / "bl_pkg" / \
        "cli" / "blender_ext.py"
    if not script.exists():
        pytest.skip("blender_ext.py not found")
    for path in zips.values():
        result = subprocess.run([sys.executable, str(script), "validate", str(path)],
                                capture_output=True, text=True)
        assert result.returncode == 0 and "Error" not in result.stdout + result.stderr, \
            result.stdout + result.stderr
