# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the test suite inside a real Blender, not the ``bpy`` module from PyPI.

    .venv/bin/python tools/blender_tests.py /path/to/blender [pytest arguments]

    # e.g. every supported version, one after the other
    for b in ~/blender-5.2*/blender ~/blender-5.3*/blender; do
        .venv/bin/python tools/blender_tests.py "$b" -q
    done

Blender starts in background mode with factory settings and its user folders in a
temporary directory (so the real configuration is never touched), then pytest runs
inside it. pytest is taken from the Python that launches this script, appended after
Blender's own modules so Blender's ``bpy`` and NumPy win. The exit code is pytest's.
"""

import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent

BOOT = """
import os, sys
sys.path.extend(os.environ["GP2M_TEST_PATHS"].split(os.pathsep))
os.chdir(os.environ["GP2M_TEST_ROOT"])
import pytest
code = pytest.main(["-p", "no:cacheprovider", *sys.argv[sys.argv.index("--") + 1:]])
sys.stdout.flush()
sys.stderr.flush()
os._exit(int(code))
"""


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    import pytest  # noqa: F401 - must be importable here, it is lent to Blender

    blender, args = argv[0], argv[1:]
    paths = [p for p in sys.path if p and pathlib.Path(p).is_dir()]
    with tempfile.TemporaryDirectory(prefix="gp2m_blender_user_") as user_dir:
        env = dict(os.environ, BLENDER_USER_RESOURCES=user_dir,
                   GP2M_TEST_PATHS=os.pathsep.join(paths), GP2M_TEST_ROOT=str(ROOT))
        cmd = [blender, "-b", "--factory-startup", "--python-exit-code", "1",
               "--python-expr", BOOT, "--", *args]
        return subprocess.call(cmd, env=env, cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
