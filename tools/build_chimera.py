# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the Chimera voice engine for the Voce instrument.

    python tools/build_chimera.py [commit]

Clones https://github.com/jamesondh/chimera-vocal-synth at ``commit`` (default: the one in
grease_pencil_to_music/chimera/README.txt), builds its ``chimera-wasm`` crate for
``wasm32-unknown-unknown`` (needs Rust and ``rustup target add wasm32-unknown-unknown``)
and copies ``chimera.wasm``, the English dictionary and the licences into
grease_pencil_to_music/chimera/. The engine is not modified: voice.py talks to its C ABI.
"""

import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGET = ROOT / "grease_pencil_to_music" / "chimera"
REPO = "https://github.com/jamesondh/chimera-vocal-synth"


def pinned():
    text = (TARGET / "README.txt").read_text(encoding="utf-8")
    return re.search(r"Commit ([0-9a-f]{40})", text).group(1)


def main():
    commit = sys.argv[1] if len(sys.argv) > 1 else pinned()
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp) / "chimera"
        subprocess.run(["git", "clone", "--quiet", REPO, str(src)], check=True)
        subprocess.run(["git", "-C", str(src), "checkout", "--quiet", commit], check=True)
        subprocess.run(["cargo", "build", "-p", "chimera-wasm", "--release", "--target",
                        "wasm32-unknown-unknown"], cwd=src, check=True)
        built = src / "target" / "wasm32-unknown-unknown" / "release" / "chimera_wasm.wasm"
        shutil.copy(built, TARGET / "chimera.wasm")
        shutil.copy(src / "public" / "data" / "cmudict.txt.gz", TARGET / "cmudict.txt.gz")
        shutil.copy(src / "LICENSE", TARGET / "LICENSE-chimera.txt")
        shutil.copy(src / "public" / "data" / "CMUDICT-LICENSE.txt",
                    TARGET / "LICENSE-cmudict.txt")
    readme = TARGET / "README.txt"
    readme.write_text(re.sub(r"Commit [0-9a-f]{40}", f"Commit {commit}",
                             readme.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"chimera.wasm built from {commit}")


if __name__ == "__main__":
    main()
