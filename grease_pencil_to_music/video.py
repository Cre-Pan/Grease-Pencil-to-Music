# SPDX-License-Identifier: GPL-3.0-or-later
"""Video export: the board with the playhead running over the drawing, and the music.

Blender renders it itself (FFmpeg, H.264 + AAC, see :class:`VideoJob`) from a
temporary orthographic camera in front of the board: the playhead is a layer of the composition moved by
a driver, so it runs in the render exactly as in the viewport. The frames go from
the start to the end of the composition's clip in the Sequencer (one loop, every
section, or up to the scene End when it follows the scene); the audio is the
scene's, what Play makes heard.

Every render setting touched is put back when the render ends (or is cancelled),
and the camera is removed. The camera only sees a thin slice around the board
(clip start / end), so other objects of the scene stay out of the picture.
"""

import math
import os
import shutil
import tempfile

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from mathutils import Euler, Matrix, Vector

from . import board, engine

ASPECTS = (
    ("BOARD", "Tavola", "Il riquadro della tavola, senza bordi in più"),
    ("16:9", "16:9", "Orizzontale, per YouTube e lo schermo"),
    ("1:1", "1:1", "Quadrato, per i post"),
    ("9:16", "9:16", "Verticale, per storie e reel"),
)
RATIOS = {"16:9": 16 / 9, "1:1": 1.0, "9:16": 9 / 16}
RESOLUTIONS = (
    ("720", "720p", "Il lato corto è di 720 pixel: file più piccolo, si fa prima"),
    ("1080", "1080p", "Il lato corto è di 1080 pixel (Full HD)"),
)
MARGIN = 0.04  # space around the board, as a share of its larger side
CAMERA_DISTANCE = 10.0  # in front of the board (local -Y), in board units
SLICE = 0.25  # what the camera sees in front of and behind the board

_job = None  # the VideoJob started from the interface (renders run on their own)


def content_box(comp):
    """``(x0, x1, z0, z1)`` of the board, the drawing and the playhead box, in board
    coordinates (the evaluated objects: modifiers and the playhead included)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    to_board = board.board_matrix(comp).inverted()
    xs, zs = [], []
    for obj in (comp, board.grid_object(comp)):
        if obj is None:
            continue
        evaluated = obj.evaluated_get(depsgraph)
        for corner in evaluated.bound_box:
            point = to_board @ (obj.matrix_world @ Vector(corner))
            xs.append(point.x)
            zs.append(point.z)
    if not xs:
        _rows, width, top = board.dimensions(comp.gp2m)
        return -board.key_width(comp.gp2m), width, 0.0, top
    return min(xs), max(xs), min(zs), max(zs)


def frame_size(box, aspect, short_side):
    """Pixels ``(width, height)``, both even (H.264 wants them so)."""
    x0, x1, z0, z1 = box
    pad = MARGIN * max(x1 - x0, z1 - z0)
    width, height = (x1 - x0) + 2 * pad, (z1 - z0) + 2 * pad
    ratio = RATIOS.get(aspect, width / max(height, 1e-6))
    if ratio >= 1.0:
        size = (short_side * ratio, short_side)
    else:
        size = (short_side, short_side / ratio)
    return tuple(max(2, int(round(value / 2.0)) * 2) for value in size)


def ortho_scale(box, pixels):
    """The camera's ortho scale that shows the whole box (and its margin) in a frame
    of ``pixels``: Blender spreads the scale over the longer side of the frame."""
    x0, x1, z0, z1 = box
    pad = MARGIN * max(x1 - x0, z1 - z0)
    width, height = (x1 - x0) + 2 * pad, (z1 - z0) + 2 * pad
    ratio = pixels[0] / pixels[1]
    return max(width, height * ratio) if ratio >= 1.0 else max(height, width / ratio)


def frame_range(comp, scene):
    """First and last frame (both included) of the composition's clip."""
    strip = engine.top_strip(scene, comp) if scene.sequence_editor is not None else None
    if strip is not None and strip.right_handle > strip.left_handle:
        return int(strip.left_handle), int(strip.right_handle) - 1
    if comp.gp2m.use_sections or engine.follows_scene(comp, scene):
        return scene.frame_start, scene.frame_end
    fps = scene.render.fps / scene.render.fps_base
    return scene.frame_start, scene.frame_start + max(1, round(comp.gp2m.length * fps)) - 1


def add_camera(comp, scene, box, pixels):
    """A temporary orthographic camera in front of the board, framing ``box``."""
    location, rotation, scale = board.board_matrix(comp).decompose()
    size = max(abs(scale.x), 1e-6)
    x0, x1, z0, z1 = box
    center = board.board_matrix(comp) @ Vector(((x0 + x1) / 2, -CAMERA_DISTANCE, (z0 + z1) / 2))
    data = bpy.data.cameras.new("Doodle Music · Video")
    data.type = "ORTHO"
    data.ortho_scale = ortho_scale(box, pixels) * size
    data.clip_start = (CAMERA_DISTANCE - SLICE) * size
    data.clip_end = (CAMERA_DISTANCE + SLICE) * size
    data.sensor_fit = "AUTO"
    camera = bpy.data.objects.new("Doodle Music · Video", data)
    camera.matrix_world = (Matrix.Translation(center) @ rotation.to_matrix().to_4x4()
                           @ Euler((math.pi / 2, 0.0, 0.0)).to_matrix().to_4x4())
    camera.hide_select = True
    scene.collection.objects.link(camera)
    return camera


class _Settings:
    """Settings changed for the video, put back by :meth:`restore`."""

    def __init__(self):
        self.saved = []

    def set(self, owner, attr, value):
        try:
            current = getattr(owner, attr)
        except AttributeError:
            return
        if current == value:
            return
        self.saved.append((owner, attr, current))
        setattr(owner, attr, value)

    def restore(self):
        for owner, attr, value in reversed(self.saved):
            try:
                setattr(owner, attr, value)
            except (AttributeError, TypeError, ValueError, ReferenceError):
                pass
        self.saved.clear()


class VideoJob:
    """The two renders of a video.

    1. The frames, from the composition's scene through the temporary camera, as PNG
       files in a temporary folder. The scene must not render its Sequencer (the
       composition's clips would make Blender render it instead of the camera), and
       without the Sequencer Blender writes no sound: hence
    2. a temporary scene whose Sequencer holds those frames and the scene's sound
       (mixed down to a WAV, what Play makes heard), rendered to the MP4.
       (A Scene strip would do it in one go, but the playhead's driver reads the
       scene's current frame, which a Scene strip does not move.)
    """

    def __init__(self, comp, scene, path, aspect="16:9", resolution="1080", audio=True):
        self.scene_name, self.path, self.audio = scene.name, path, audio
        self.comp_name = comp.name
        self.folder = tempfile.mkdtemp(prefix="gp2m_video_")
        self.settings = _Settings()
        self.camera = None
        self.previous_camera = scene.camera
        self.video_scene = None
        self.stage = 0
        box = content_box(comp)
        self.pixels = frame_size(box, aspect, int(resolution))
        self.start, self.end = frame_range(comp, scene)
        self.box = box

    @property
    def frames(self):
        return self.end - self.start + 1

    # --- 1. the frames ---------------------------------------------------------------

    def setup_frames(self):
        scene = bpy.data.scenes[self.scene_name]
        comp = bpy.data.objects[self.comp_name]
        job, render = self.settings, scene.render
        self.camera = add_camera(comp, scene, self.box, self.pixels)
        scene.camera = self.camera
        job.set(scene, "frame_start", self.start)
        job.set(scene, "frame_end", self.end)
        job.set(scene, "frame_step", 1)
        job.set(render, "resolution_x", self.pixels[0])
        job.set(render, "resolution_y", self.pixels[1])
        job.set(render, "resolution_percentage", 100)
        job.set(render, "pixel_aspect_x", 1.0)
        job.set(render, "pixel_aspect_y", 1.0)
        job.set(render, "use_border", False)
        job.set(render, "use_sequencer", False)
        job.set(render, "use_compositing", False)
        job.set(render, "film_transparent", False)
        # The board is flat: Workbench draws the same Grease Pencil as EEVEE, in a
        # fraction of the time (EEVEE renders 64 samples of every frame).
        job.set(render, "engine", "BLENDER_WORKBENCH")
        job.set(render, "use_file_extension", True)
        job.set(render, "filepath", os.path.join(self.folder, "f_"))
        settings = render.image_settings
        job.set(settings, "media_type", "IMAGE")
        job.set(settings, "file_format", "PNG")
        job.set(settings, "color_mode", "RGB")
        job.set(settings, "color_depth", "8")
        job.set(settings, "compression", 15)
        return scene

    def frame_files(self):
        return sorted(name for name in os.listdir(self.folder)
                      if name.startswith("f_") and name.endswith(".png"))

    def mixdown(self):
        """The scene's sound from the first to the last frame, as a WAV (or None)."""
        if not self.audio:
            return None
        scene = bpy.data.scenes[self.scene_name]
        path = os.path.join(self.folder, "audio.wav")
        override = {"scene": scene}
        window = bpy.context.window or next(iter(bpy.context.window_manager.windows), None)
        if window is not None:
            override["window"] = window
        with bpy.context.temp_override(**override):
            bpy.ops.sound.mixdown(filepath=path, check_existing=False, container="WAV",
                                  codec="PCM", format="S16", accuracy=1024,
                                  mixrate=int(bpy.data.objects[self.comp_name].gp2m.sample_rate))
        return path if os.path.exists(path) else None

    def end_frames(self):
        """Put the scene back as it was (the frames are on disk)."""
        audio = self.mixdown()
        self.settings.restore()
        scene = bpy.data.scenes.get(self.scene_name)
        if scene is not None:
            try:
                scene.camera = self.previous_camera
            except ReferenceError:
                scene.camera = None
        self._remove_camera()
        return audio

    # --- 2. the MP4 ----------------------------------------------------------------------

    def setup_video(self, audio):
        source = bpy.data.scenes[self.scene_name]
        files = self.frame_files()
        if not files:
            raise RuntimeError("il render non ha prodotto fotogrammi")
        scene = bpy.data.scenes.new("Doodle Music · Video")
        self.video_scene = scene.name
        render = scene.render
        render.fps, render.fps_base = source.render.fps, source.render.fps_base
        render.resolution_x, render.resolution_y = self.pixels
        render.resolution_percentage = 100
        scene.view_settings.view_transform = "Standard"  # the frames are already final
        scene.frame_start, scene.frame_end = 1, len(files)
        editor = scene.sequence_editor_create()
        strip = editor.strips.new_image("Fotogrammi", os.path.join(self.folder, files[0]), 1, 1)
        for name in files[1:]:
            strip.elements.append(name)
        if audio is not None:
            sound = editor.strips.new_sound("Audio", audio, 2, 1)
            sound.show_waveform = False
        render.use_sequencer = True
        render.use_file_extension = False
        render.filepath = self.path
        settings = render.image_settings
        settings.media_type = "VIDEO"
        settings.file_format = "FFMPEG"
        ffmpeg = render.ffmpeg
        ffmpeg.format = "MPEG4"
        ffmpeg.codec = "H264"
        ffmpeg.constant_rate_factor = "HIGH"
        ffmpeg.ffmpeg_preset = "GOOD"
        ffmpeg.audio_codec = "AAC" if audio is not None else "NONE"
        ffmpeg.audio_channels = "STEREO"
        ffmpeg.audio_bitrate = 192
        rate = int(bpy.data.objects[self.comp_name].gp2m.sample_rate)
        if rate in (44100, 48000, 96000):
            ffmpeg.audio_mixrate = rate
        return scene

    # --- cleaning up ---------------------------------------------------------------------

    def _remove_camera(self):
        if self.camera is None:
            return
        try:
            data = self.camera.data
            bpy.data.objects.remove(self.camera, do_unlink=True)
            if data is not None and data.users == 0:
                bpy.data.cameras.remove(data)
        except ReferenceError:
            pass
        self.camera = None

    def cleanup(self):
        if self.settings.saved or self.camera is not None:
            self.settings.restore()
            scene = bpy.data.scenes.get(self.scene_name)
            if scene is not None:
                try:
                    scene.camera = self.previous_camera
                except ReferenceError:
                    scene.camera = None
            self._remove_camera()
        scene = bpy.data.scenes.get(self.video_scene) if self.video_scene else None
        if scene is not None:
            sounds = [strip.sound for strip in scene.sequence_editor.strips_all
                      if strip.type == "SOUND"] if scene.sequence_editor else []
            window = bpy.context.window
            if window is not None and window.scene == scene:
                window.scene = bpy.data.scenes.get(self.scene_name) or window.scene
            bpy.data.scenes.remove(scene)
            for sound in sounds:
                if sound is not None and sound.users == 0:
                    bpy.data.sounds.remove(sound)
        self.video_scene = None
        shutil.rmtree(self.folder, ignore_errors=True)

    # --- running -------------------------------------------------------------------------

    def run_blocking(self):
        try:
            scene = self.setup_frames()
            bpy.ops.render.render(animation=True, scene=scene.name)
            audio = self.end_frames()
            scene = self.setup_video(audio)
            bpy.ops.render.render(animation=True, scene=scene.name)
        finally:
            self.cleanup()

    def start(self):
        """From the interface: the render window shows the frames, then the MP4."""
        self.stage = 1
        scene = self.setup_frames()
        _invoke_render(scene)

    def next_stage(self):
        if self.stage == 1:
            self.stage = 2
            scene = self.setup_video(self.end_frames())
            _invoke_render(scene)
            return False
        self.cleanup()
        return True


def _window():
    window = bpy.context.window
    if window is None:
        window = next(iter(bpy.context.window_manager.windows), None)
    return window


def _invoke_render(scene):
    window = _window()
    override = {"scene": scene}
    if window is not None:
        override["window"] = window
    with bpy.context.temp_override(**override):
        result = bpy.ops.render.render("INVOKE_DEFAULT", animation=True, scene=scene.name)
    if "CANCELLED" in result:
        raise RuntimeError("Blender non ha avviato il render")


def _add_handlers():
    for handlers, fn in ((bpy.app.handlers.render_complete, _on_complete),
                         (bpy.app.handlers.render_cancel, _on_cancel)):
        if fn not in handlers:
            handlers.append(fn)


def _remove_handlers():
    for handlers, fn in ((bpy.app.handlers.render_complete, _on_complete),
                         (bpy.app.handlers.render_cancel, _on_cancel)):
        if fn in handlers:
            handlers.remove(fn)


def _on_complete(*_args):
    # Out of the render's own handler: changing scenes here is not allowed.
    bpy.app.timers.register(_advance, first_interval=0.2)


def _on_cancel(*_args):
    bpy.app.timers.register(_abort, first_interval=0.2)


def _advance():
    global _job
    job = _job
    if job is None:
        return None
    try:
        done = job.next_stage()
    except Exception as error:
        print(f"[Doodle Music] video failed: {error!r}")
        done = True
        job.cleanup()
    if done:
        _job = None
        _remove_handlers()
        if os.path.exists(job.path):
            print(f"[Doodle Music] video: {job.path}")
    return None


def _abort():
    global _job
    job, _job = _job, None
    _remove_handlers()
    if job is not None:
        job.cleanup()
    return None


def render(comp, scene, path, aspect="16:9", resolution="1080", audio=True, wait=None):
    """Render the video. ``wait``: block until it is done (default: in background
    mode only; from the interface the render window shows the progress)."""
    global _job
    if _job is not None:
        raise RuntimeError("Un video è già in preparazione")
    if wait is None:
        wait = bpy.app.background
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    engine.wait_background()  # the Sequencer must play the latest sound
    job = VideoJob(comp, scene, path, aspect, resolution, audio)
    if wait:
        job.run_blocking()
        return job
    _job = job
    _add_handlers()
    try:
        job.start()
    except Exception:
        _abort()
        raise
    return job


class GP2M_OT_export_video(bpy.types.Operator):
    """Esporta un video della tavola: la testina scorre sul disegno e si sente la musica"""

    bl_idname = "gp2m.export_video"
    bl_label = "Esporta video"

    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.mp4", options={"HIDDEN"})
    aspect: EnumProperty(name="Formato", items=ASPECTS, default="16:9",
                         description="La forma del video")
    resolution: EnumProperty(name="Risoluzione", items=RESOLUTIONS, default="1080",
                             description="Quanti pixel ha il lato corto del video")
    audio: BoolProperty(name="Con l'audio", default=True,
                        description="Il suono della scena, quello che senti premendo Play "
                        "(la composizione e le altre clip del Sequencer)")

    @classmethod
    def poll(cls, context):
        from .operators import active_composition
        return active_composition(context) is not None and _job is None

    def check(self, _context):
        root, ext = os.path.splitext(self.filepath)
        if ext.lower() != ".mp4":
            self.filepath = root + ".mp4"
            return True
        return False

    def draw(self, _context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "aspect")
        layout.prop(self, "resolution")
        layout.prop(self, "audio")

    def invoke(self, context, _event):
        from .operators import active_composition
        comp = active_composition(context)
        folder = os.path.dirname(bpy.data.filepath) if bpy.data.filepath else os.path.expanduser("~")
        self.filepath = os.path.join(folder, engine._safe(comp.name) + ".mp4")
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        from .operators import active_composition
        comp = active_composition(context)
        root, ext = os.path.splitext(bpy.path.abspath(self.filepath))
        path = root + ".mp4"
        try:
            render(comp, context.scene, path, self.aspect, self.resolution, self.audio)
        except Exception as error:
            self.report({"ERROR"}, f"Video non riuscito: {error}")
            return {"CANCELLED"}
        if bpy.app.background:
            self.report({"INFO"}, f"Esportato {os.path.basename(path)}")
        else:
            self.report({"INFO"}, f"Video in preparazione: {os.path.basename(path)}")
        return {"FINISHED"}


classes = (GP2M_OT_export_video,)
