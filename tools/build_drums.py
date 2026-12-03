# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the acoustic drum kit (jazz brushes and sticks) from Karoryfer's Big Rusty Drums
(CC0 1.0, public domain: https://github.com/sfzinstruments/karoryfer.big-rusty-drums).

    git clone https://github.com/sfzinstruments/karoryfer.big-rusty-drums
    python tools/build_drums.py --list path/to/karoryfer.big-rusty-drums   # the files it reads
    python tools/build_drums.py path/to/karoryfer.big-rusty-drums          # -> docs/app/samples/

One hit per instrument: one velocity layer (a medium one, brushes softer), the first round
robin, the close and overhead microphones mixed to mono, trimmed to the hit, cut with a
fade, levelled by its peak times its own level (the brushes stay soft). The zone list of
web/app.html (between the SAMPLES markers) gets each one as a single hit; then run
tools/build_addon_instruments.py for the add-on.
"""

import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_samples import APP, OUT, SR, cut, fresh, load, mp3, onset  # noqa: E402

# id: (folder under Samples/, file name, [(microphone folder, gain)], longest s, fade s, level)
KIT = {
    # Jazz: brushes
    "BR_SNARE": ("snare_14/brush", "sn_b_vl5_rr1.flac", [("top", 1.0), ("oh", 0.8)], 1.2, 0.3, 0.55),
    "BR_STIR": ("snare_14/bstir", "sn_stir_dl3_rr1.wav", [("top", 1.0), ("oh", 0.8)], 3.0, 0.6, 0.45),
    "BR_HAT": ("hihat_14/cl_brush", "ht_cl_b_vl3_rr1.flac", [("cl", 1.0), ("oh", 0.7)], 0.8, 0.2, 0.5),
    "BR_OHAT": ("hihat_14/open_brush", "ht_open_b_vl3_rr1.flac", [("cl", 1.0), ("oh", 0.7)], 2.5, 0.8, 0.5),
    "BR_RIDE": ("ride_22/brush", "rd_b_vl3_rr1.flac", [("cl", 1.0), ("oh", 0.8)], 4.0, 1.5, 0.5),
    "BR_TOM": ("tom_15/brush", "t15_b_vl4_rr1.flac", [("cl", 1.0), ("oh", 0.7)], 1.5, 0.4, 0.55),
    # Rock and jazz: sticks
    "AC_KICK": ("kick_24/kick", "k_vl10_rr1.flac", [("kick", 1.0), ("oh", 0.6)], 1.2, 0.3, 0.9),
    "AC_SNARE": ("snare_14/center", "sn_center_vl7_rr1.flac", [("top", 1.0), ("btm", 0.4), ("oh", 0.7)], 1.5, 0.4, 0.9),
    "AC_RIM": ("snare_14/rimshot", "sn_rims_vl4_rr1.flac", [("top", 1.0), ("btm", 0.4), ("oh", 0.7)], 1.5, 0.4, 0.9),
    "AC_STICK": ("snare_14/sidestick", "sn_ss_vl3_rr1.flac", [("top", 1.0), ("oh", 0.7)], 0.6, 0.2, 0.75),
    "AC_HAT": ("hihat_14/cl", "ht_cl_vl4_rr1.flac", [("cl", 1.0), ("oh", 0.7)], 0.6, 0.2, 0.7),
    "AC_OHAT": ("hihat_14/open", "ht_open_vl4_rr1.flac", [("cl", 1.0), ("oh", 0.7)], 2.5, 0.8, 0.7),
    "AC_PEDAL": ("hihat_14/chik", "ht_chik_vl3_rr1.flac", [("cl", 1.0), ("oh", 0.7)], 0.5, 0.15, 0.6),
    "AC_TOM_HI": ("tom_14/center", "t14_vl4_rr1.flac", [("cl", 1.0), ("oh", 0.7)], 2.0, 0.5, 0.85),
    "AC_TOM_LO": ("tom_18/center", "t18_vl5_rr1.flac", [("cl", 1.0), ("oh", 0.7)], 2.5, 0.6, 0.85),
    "AC_RIDE": ("ride_22/rd", "rd_vl6_rr1.flac", [("cl", 1.0), ("oh", 0.8)], 4.0, 1.5, 0.65),
    "AC_BELL": ("ride_22/bl", "rd_bl_vl3_rr1.flac", [("cl", 1.0), ("oh", 0.8)], 3.0, 1.0, 0.65),
    "AC_CRASH": ("crash_17/cr", "cr_vl4_rr1.flac", [("cl", 1.0), ("oh", 0.8)], 4.0, 1.5, 0.75),
}


def paths(root):
    root = Path(root)
    return {ident: [(root / "Samples" / folder / mic / name, gain) for mic, gain in mics]
            for ident, (folder, name, mics, *_rest) in KIT.items()}


def main(root, only=None):
    html = APP.read_text(encoding="utf-8")
    zones = json.loads(re.search(r"const SAMPLE_ZONES = (.*?);\n// SAMPLES:END", html,
                                 flags=re.S).group(1))
    for ident, files in paths(root).items():
        if only and ident not in only:
            continue
        _folder, _name, _mics, longest, fade, level = KIT[ident]
        parts = [load(path) * gain for path, gain in files]
        n = max(len(p) for p in parts)
        x = np.zeros(n, dtype=np.float32)
        for p in parts:
            x[:len(p)] += p
        x = cut(x[onset(x):], longest, fade)
        fresh(ident)
        mp3(x * (level / (np.max(np.abs(x)) or 1)), OUT / ident / "0.mp3")
        zones[ident] = [0]
        print(ident, f"{len(x) / SR:.2f} s")
    html = re.sub(r"const SAMPLE_ZONES = .*?;\n// SAMPLES:END",
                  lambda _m: f"const SAMPLE_ZONES = {json.dumps(zones, separators=(',', ':'))};\n"
                             "// SAMPLES:END", html, flags=re.S)
    APP.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "--list":
        for files in paths(sys.argv[2]).values():
            for path, _gain in files:
                print(path.relative_to(Path(sys.argv[2])))
    else:
        main(sys.argv[1], set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None)
