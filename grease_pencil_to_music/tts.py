# SPDX-License-Identifier: GPL-3.0-or-later
"""Text to speech with the voices of the operating system (optional).

Nothing is installed with the add-on: Windows has its voices (System.Speech, through
PowerShell), macOS has ``say``, Linux has ``espeak-ng`` / ``espeak`` when installed.
The voice is written to a WAV (or AIFF) file, which the add-on then loads as the sound
of a "Campione" instrument.

The text never goes on a command line: it is written to a file (or an environment
variable on Windows), so quotes and other characters cannot change the command.

Pure Python: no ``bpy`` import.
"""

import os
import shutil
import subprocess
import sys
import tempfile

TIMEOUT = 60  # seconds
MAX_CHARS = 2000

_WINDOWS_SCRIPT = (
    "$ErrorActionPreference='Stop';"
    "Add-Type -AssemblyName System.Speech;"
    "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
    "$lang=$env:GP2M_TTS_LANG;"
    "$v=$s.GetInstalledVoices()|Where-Object{$_.Enabled -and "
    "$_.VoiceInfo.Culture.Name -like ($lang+'*')}|Select-Object -First 1;"
    "if($v){$s.SelectVoice($v.VoiceInfo.Name)};"
    "$s.Rate=[int]$env:GP2M_TTS_RATE;"
    "$s.SetOutputToWaveFile($env:GP2M_TTS_PATH);"
    "$s.Speak([IO.File]::ReadAllText($env:GP2M_TTS_TEXT,[Text.Encoding]::UTF8));"
    "$s.Dispose()"
)

# A voice per language for macOS ``say`` (used when installed; otherwise the default one).
MAC_VOICES = {"it": "Alice", "en": "Samantha", "fr": "Thomas", "de": "Anna", "es": "Monica"}


def engine(platform=None, which=shutil.which):
    """Name of the speech engine of this system, or None."""
    platform = platform or sys.platform
    if platform.startswith("win"):
        return "windows" if which("powershell") or which("powershell.exe") else None
    if platform == "darwin":
        return "say" if which("say") else None
    for name in ("espeak-ng", "espeak"):
        if which(name):
            return name
    return None


def output_suffix(name):
    return ".aiff" if name == "say" else ".wav"


def command(name, text_file, out_path, language="it", speed=1.0):
    """``(argv, extra environment)`` that speaks the text of ``text_file`` into
    ``out_path`` with the engine ``name``. ``speed``: 1 = normal, 0.5 .. 2."""
    speed = max(0.5, min(2.0, float(speed)))
    if name == "windows":
        rate = round((speed - 1.0) * 10) if speed >= 1.0 else round((speed - 1.0) * 20)
        env = {"GP2M_TTS_TEXT": text_file, "GP2M_TTS_PATH": out_path,
               "GP2M_TTS_LANG": language, "GP2M_TTS_RATE": str(max(-10, min(10, rate)))}
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_SCRIPT], env
    if name == "say":
        argv = ["say", "-r", str(round(175 * speed)), "-o", out_path, "-f", text_file]
        voice = MAC_VOICES.get(language)
        if voice:
            argv[1:1] = ["-v", voice]
        return argv, {}
    return [name, "-v", language, "-s", str(round(165 * speed)), "-w", out_path,
            "-f", text_file], {}


class SpeechError(RuntimeError):
    pass


def speak(text, out_dir, stem="voce", language="it", speed=1.0, name=None, run=subprocess.run):
    """Speak ``text`` into a new file in ``out_dir``; returns its path."""
    text = (text or "").strip()[:MAX_CHARS]
    if not text:
        raise SpeechError("Scrivi qualcosa da dire")
    name = name or engine()
    if name is None:
        raise SpeechError("Nessuna sintesi vocale sul computer (su Linux installa espeak-ng)")
    os.makedirs(out_dir, exist_ok=True)
    out_path = _free_path(out_dir, stem, output_suffix(name))
    handle, text_file = tempfile.mkstemp(suffix=".txt", prefix="gp2m_tts_")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
        argv, extra = command(name, text_file, out_path, language, speed)
        env = dict(os.environ, **extra)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            result = run(argv, env=env, capture_output=True, timeout=TIMEOUT,
                         creationflags=flags)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise SpeechError(f"La sintesi vocale non è partita: {error}") from error
        if result.returncode != 0 or not os.path.exists(out_path) or \
                os.path.getsize(out_path) == 0:
            detail = (result.stderr or b"").decode("utf-8", "replace").strip()[-300:]
            raise SpeechError(f"La sintesi vocale non ha funzionato. {detail}".strip())
    finally:
        try:
            os.remove(text_file)
        except OSError:
            pass
    return out_path


def _free_path(folder, stem, suffix):
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in stem)[:40] or "voce"
    path = os.path.join(folder, safe + suffix)
    number = 1
    while os.path.exists(path):
        number += 1
        path = os.path.join(folder, f"{safe}_{number}{suffix}")
    return path
