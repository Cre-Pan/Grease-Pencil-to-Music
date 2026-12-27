# SPDX-License-Identifier: GPL-3.0-or-later
"""What a render reads from Blender, read once.

Planning a render asks the same things many times (the wires of the Scrivania for every
layer, the settings of the layers for the sound and again for the check of what changed).
Inside ``with reading():`` nothing changes in the file, so :func:`once` keeps every answer
until the end of the block; outside it asks again every time. Blender's thread only.
"""

from contextlib import contextmanager

_kept = [None]


@contextmanager
def reading():
    if _kept[0] is not None:  # already inside
        yield
        return
    _kept[0] = {}
    try:
        yield
    finally:
        _kept[0] = None


def once(key, make, *args):
    """``make(*args)``, or what it gave the first time in this :func:`reading`."""
    kept = _kept[0]
    if kept is None:
        return make(*args)
    if key not in kept:
        kept[key] = make(*args)
    return kept[key]
