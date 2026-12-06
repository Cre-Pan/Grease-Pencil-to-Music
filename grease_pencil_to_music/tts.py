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

# Windows has two sets of voices: the desktop ones (System.Speech, SAPI) and the newer
# "OneCore" ones of Settings > Time & language > Speech (Windows.Media.SpeechSynthesis), where
# the voices of the languages added later usually are. A voice of the chosen language is
# looked for in both; when there is none the script fails with NO_VOICE_EXIT and the
# languages it found (it used to speak with the default voice: the language seemed ignored).
NO_VOICE_EXIT = 3
_WINDOWS_SCRIPT = (
    "$ErrorActionPreference='Stop';"
    "$lang=$env:GP2M_TTS_LANG;"
    "$text=[IO.File]::ReadAllText($env:GP2M_TTS_TEXT,[Text.Encoding]::UTF8);"
    "$found=@();"
    "Add-Type -AssemblyName System.Speech;"
    "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
    "$all=$s.GetInstalledVoices()|Where-Object{$_.Enabled};"
    "$found+=$all|ForEach-Object{$_.VoiceInfo.Culture.Name};"
    "$v=$all|Where-Object{$_.VoiceInfo.Culture.Name -like ($lang+'*')}|Select-Object -First 1;"
    "if($v){"
    "$s.SelectVoice($v.VoiceInfo.Name);"
    "$s.Rate=[int]$env:GP2M_TTS_RATE;"
    "$s.SetOutputToWaveFile($env:GP2M_TTS_PATH);"
    "$s.Speak($text);$s.Dispose();exit 0};"
    "$s.Dispose();"
    "try{"
    "Add-Type -AssemblyName System.Runtime.WindowsRuntime;"
    "$null=[Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,"
    "ContentType=WindowsRuntime];"
    "$null=[Windows.Storage.Streams.DataReader,Windows.Storage.Streams,"
    "ContentType=WindowsRuntime];"
    "$voices=[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices;"
    "$found+=$voices|ForEach-Object{$_.Language};"
    "$o=$voices|Where-Object{$_.Language -like ($lang+'*')}|Select-Object -First 1;"
    "if($o){"
    "$asTask=([System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object{"
    "$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and "
    "$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0];"
    "function Wait-Op($op,[Type]$t){$task=$asTask.MakeGenericMethod($t).Invoke($null,@($op));"
    "$null=$task.Wait(-1);$task.Result};"
    "$w=New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer;$w.Voice=$o;"
    "try{$w.Options.SpeakingRate=[double]$env:GP2M_TTS_SPEED}catch{};"
    "$stream=Wait-Op ($w.SynthesizeTextToStreamAsync($text)) "
    "([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]);"
    "$size=[uint32]$stream.Size;"
    "$reader=New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0));"
    "$null=Wait-Op ($reader.LoadAsync($size)) ([uint32]);"
    "$bytes=New-Object byte[] $size;$reader.ReadBytes($bytes);"
    "[IO.File]::WriteAllBytes($env:GP2M_TTS_PATH,$bytes);exit 0}"
    "}catch{[Console]::Error.WriteLine($_.Exception.Message)};"
    "[Console]::Error.WriteLine('GP2M_NO_VOICE:'+(($found|Sort-Object -Unique) -join ','));"
    "exit 3"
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


def command(name, text_file, out_path, language="it", speed=1.0, mac_voice=None):
    """``(argv, extra environment)`` that speaks the text of ``text_file`` into
    ``out_path`` with the engine ``name``. ``speed``: 1 = normal, 0.5 .. 2.
    ``mac_voice``: the macOS voice to use (:func:`mac_voice_for`)."""
    speed = max(0.5, min(2.0, float(speed)))
    if name == "windows":
        rate = round((speed - 1.0) * 10) if speed >= 1.0 else round((speed - 1.0) * 20)
        env = {"GP2M_TTS_TEXT": text_file, "GP2M_TTS_PATH": out_path,
               "GP2M_TTS_LANG": language, "GP2M_TTS_RATE": str(max(-10, min(10, rate))),
               "GP2M_TTS_SPEED": f"{speed:.2f}"}
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_SCRIPT], env
    if name == "say":
        argv = ["say", "-r", str(round(175 * speed)), "-o", out_path, "-f", text_file]
        voice = mac_voice or MAC_VOICES.get(language)
        if voice:
            argv[1:1] = ["-v", voice]
        return argv, {}
    return [name, "-v", language, "-s", str(round(165 * speed)), "-w", out_path,
            "-f", text_file], {}


class SpeechError(RuntimeError):
    pass


LANGUAGE_NAMES = {"it": "italiana", "en": "inglese", "fr": "francese", "de": "tedesca",
                  "es": "spagnola"}


def mac_voice_for(language, run=subprocess.run):
    """The macOS voice that speaks ``language``: the usual one when it is installed,
    else the first installed voice of that language. None: no voice of that language
    (or ``say`` could not list them)."""
    try:
        listed = run(["say", "-v", "?"], capture_output=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return MAC_VOICES.get(language)
    voices = []  # "Alice               it_IT    # Ciao! Mi chiamo Alice."
    for line in (listed.stdout or b"").decode("utf-8", "replace").splitlines():
        head = line.split("#", 1)[0].split()
        if len(head) >= 2 and "_" in head[-1]:
            voices.append((" ".join(head[:-1]), head[-1]))
    if not voices:
        return MAC_VOICES.get(language)
    mine = [name for name, locale in voices if locale.lower().startswith(language + "_")]
    if not mine:
        return None
    preferred = MAC_VOICES.get(language)
    return preferred if preferred in mine else mine[0]


def no_voice_message(language, installed=""):
    """What to tell when the computer has no voice of ``language``."""
    which = LANGUAGE_NAMES.get(language, language)
    found = sorted({part.split("-")[0].split("_")[0].lower()
                    for part in installed.split(",") if part.strip()})
    names = ", ".join(LANGUAGE_NAMES.get(code, code) for code in found)
    have = f" (ci sono voci: {names})" if names else ""
    return (f"Sul computer non c'è una voce {which}{have}. Aggiungila (Windows: Impostazioni > "
            "Ora e lingua > Voce; macOS: Impostazioni > Accessibilità > Contenuti letti) "
            "oppure usa la Composizione Voce, che parla italiano, inglese, turco e "
            "finlandese senza installare nulla.")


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
        mac_voice = None
        if name == "say":
            mac_voice = mac_voice_for(language, run)
            if mac_voice is None:
                raise SpeechError(no_voice_message(language))
        argv, extra = command(name, text_file, out_path, language, speed, mac_voice)
        env = dict(os.environ, **extra)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            result = run(argv, env=env, capture_output=True, timeout=TIMEOUT,
                         creationflags=flags)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise SpeechError(f"La sintesi vocale non è partita: {error}") from error
        stderr = (result.stderr or b"").decode("utf-8", "replace")
        if name == "windows" and result.returncode == NO_VOICE_EXIT:
            marker = stderr.rsplit("GP2M_NO_VOICE:", 1)
            raise SpeechError(no_voice_message(
                language, marker[1].strip() if len(marker) == 2 else ""))
        if result.returncode != 0 or not os.path.exists(out_path) or \
                os.path.getsize(out_path) == 0:
            detail = stderr.strip()[-300:]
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
