# SPDX-License-Identifier: GPL-3.0-or-later
"""What changes between the Blender versions the add-on runs on.

Blender 5.3 added ``UILayout.label_multiline`` and ``UILayout.label_markdown``; on 5.2 LTS
the same text is drawn as one label per (wrapped) line, without the formatting.
"""

import re
import textwrap

import bpy

_UI = bpy.types.UILayout.bl_rna.functions
HAS_MULTILINE = "label_multiline" in _UI
HAS_MARKDOWN = "label_markdown" in _UI

WRAP = 70  # characters per line in the fallback labels


def _labels(layout, lines, icon="NONE"):
    col = layout.column(align=False)
    for i, line in enumerate(lines):
        col.label(text=line, icon=icon if i == 0 else "NONE")


def label_multiline(layout, text, max_lines=0, icon="NONE"):
    """``layout.label_multiline`` on Blender 5.3, wrapped labels before."""
    if HAS_MULTILINE:
        if max_lines:
            layout.label_multiline(text=text, max_lines=max_lines, icon=icon)
        else:
            layout.label_multiline(text=text, icon=icon)
        return
    lines = textwrap.wrap(text, WRAP) or [""]
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [lines[max_lines - 1].rstrip() + " …"]
    _labels(layout, lines, icon)


_INLINE = re.compile(r"\*\*|__|(?<![\w*])\*(?!\s)|(?<!\s)\*(?![\w*])|`")


def markdown_lines(text):
    """The Markdown ``text`` as plain lines: headings, bullets and paragraphs kept apart,
    bold, italics and code marks removed, long lines wrapped."""
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        items = []  # each item: (first-line prefix, continuation prefix, text)
        for raw in block.splitlines():
            line = raw.strip()
            heading = re.match(r"#+\s+(.*)", line)
            bullet = re.match(r"(?:[-*+]|\d+\.)\s+(.*)", line)
            if heading:
                items.append(("", "", heading.group(1).upper()))
            elif bullet:
                items.append(("• ", "   ", bullet.group(1)))
            elif items:
                first, rest, words = items[-1]
                items[-1] = (first, rest, f"{words} {line}")
            else:
                items.append(("", "", line))
        for first, rest, words in items:
            words = _INLINE.sub("", words)
            out += textwrap.wrap(words, WRAP, initial_indent=first,
                                 subsequent_indent=rest) or [""]
        out.append("")
    return out[:-1]


def label_markdown(layout, text):
    """``layout.label_markdown`` on Blender 5.3, plain wrapped labels before."""
    if HAS_MARKDOWN:
        layout.label_markdown(text=text)
    else:
        _labels(layout, markdown_lines(text))
