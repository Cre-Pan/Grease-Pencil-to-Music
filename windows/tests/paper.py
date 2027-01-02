# SPDX-License-Identifier: GPL-3.0-or-later
"""The keyboard on paper of DOODLE_TEST_DIR, as PaperKeyboard in src/lights.h: the profile it
keeps (profile.bin) and what it was told (lights.txt)."""
import os
import pathlib

DIR = pathlib.Path(os.environ["DOODLE_TEST_DIR"])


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
