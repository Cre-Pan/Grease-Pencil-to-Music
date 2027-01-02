# SPDX-License-Identifier: GPL-3.0-or-later
"""Doodle Music.

Draw on a musical board with Grease Pencil and hear it: X is time, Z is pitch,
the material is the instrument; thickness, opacity and vertex color shape the
sound. Inspired by the drawn sound of Norman McLaren and Daphne Oram.
"""

import bpy

from . import (better_splash, copy_select, dj_pad, draw_sound, fonttext, handlers, help, icons,  # noqa: F401
               key_lights, keyboard, live, midi_control, midi_import, midi_input, music_file, node_tree, operators, perform, pilot, prefs, props, rig, samples,
               seqsync, table,
               theme, timeline, ui, updater, voice, web_io)

_classes = (props.classes + prefs.classes + help.classes + operators.classes + midi_import.classes
            + keyboard.classes + timeline.classes + rig.classes + table.classes + ui.classes
            + web_io.classes + perform.classes + dj_pad.classes + midi_control.classes
             + node_tree.classes + pilot.classes + music_file.classes + live.classes
             + updater.classes)


def register():
    icons.load()  # first: the instrument lists show them
    props.build_instrument_items()
    for cls in _classes:
        bpy.utils.register_class(cls)
    samples.register()
    props.register_properties()
    ui.register()
    table.register()
    midi_import.register()
    web_io.register()
    node_tree.register()
    pilot.register()
    handlers.register()
    timeline.register()
    draw_sound.register()
    theme.register()
    rig.register_keymap()
    copy_select.register()
    midi_control.register()
    fonttext.schedule_warm_up()  # the playhead gizmo draws digits: lay them out now
    live.register()
    key_lights.register()
    better_splash.register()  # the welcome splash of Frame By Plane and the Better add-ons
    updater.register()


def unregister():
    updater.unregister()
    better_splash.unregister()
    key_lights.unregister()
    live.unregister()
    voice.shutdown()
    midi_control.unregister()
    fonttext.unregister()
    copy_select.unregister()
    dj_pad.unregister()
    rig.unregister_keymap()
    theme.unregister()
    draw_sound.unregister()
    timeline.unregister()
    seqsync.unregister()
    handlers.unregister()
    pilot.unregister()
    node_tree.unregister()
    web_io.unregister()
    midi_import.unregister()
    table.unregister()
    ui.unregister()
    props.unregister_properties()
    samples.unregister()
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
    icons.free()
