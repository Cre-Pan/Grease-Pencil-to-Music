# SPDX-License-Identifier: GPL-3.0-or-later
"""Test setup.

Tests run with the ``bpy`` module from PyPI (Blender as a Python module), which
matches the targeted Blender version:

    python -m venv .venv && .venv/bin/pip install bpy==5.3.0 pytest
    .venv/bin/python -m pytest

Blender's user folders are redirected to a temporary directory so that
installing the extension never touches a real Blender configuration.
"""

import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
if "bpy" in sys.modules:
    # Inside a real Blender (``tools/blender_tests.py``): its user
    # folders were fixed at startup, so changing the variable now would install the
    # extension where Blender no longer looks. The runner sets it before launching.
    _USER_DIR = os.environ.get("BLENDER_USER_RESOURCES")
    if not _USER_DIR:
        raise RuntimeError("Run the tests in Blender with tools/blender_tests.py: it "
                           "points BLENDER_USER_RESOURCES to a temporary folder")
else:
    _USER_DIR = tempfile.mkdtemp(prefix="gp2m_blender_user_")
    os.environ["BLENDER_USER_RESOURCES"] = _USER_DIR

for folder in (ROOT, ROOT / "tests"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
