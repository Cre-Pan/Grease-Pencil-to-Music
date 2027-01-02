"""Collect the Italian interface strings of web/app.html into web/i18n/source.json.

Markup: text nodes and title / aria-label / placeholder attributes.
Script: string literals that read like interface text; in template literals every
${...} becomes {0}, {1}, ... (the same placeholders the runtime matches).
"""
import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "web" / "app.html").read_text(encoding="utf-8")
script_at = SRC.index("<script>")
MARKUP, SCRIPT = SRC[:script_at], SRC[script_at:]
SCRIPT = SCRIPT[: SCRIPT.find("// I18N:BEGIN")] + SCRIPT[SCRIPT.find("// I18N:END"):] if "// I18N:BEGIN" in SCRIPT else SCRIPT

found = []
def add(s):
    s = " ".join(s.split())
    if s and s not in found and re.search(r"[A-Za-zÀ-ÿ]{2}", s):
        found.append(s)

class P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in ("style", "svg"):
            self.skip += 1
        for k, v in attrs:
            if k in ("title", "aria-label", "placeholder") and v:
                add(v)
    def handle_endtag(self, tag):
        if tag in ("style", "svg"):
            self.skip -= 1
    def handle_data(self, data):
        if not self.skip and data.strip():
            add(data)

body = MARKUP[MARKUP.index("</style>") + 8:]
P().feed(body)

CODEY = re.compile(r"^(#|\.|[a-z]+[A-Z]|[a-z-]+$|[a-z]+:|<|M[\d ]|\d|var\(|rgba|https?:|data-|aria-|image/|audio/|video/|application/|[A-Z_]+$|[a-z]+\.[a-z]+)")
ITALIAN = re.compile(r"[a-zàèéìòù]{3,}", re.I)
def literal_ok(s):
    if not ITALIAN.search(s) or CODEY.search(s):
        return False
    if "<" in s or "=>" in s or "function" in s or "px" in s.split()[:1]:
        return False
    return " " in s.strip() or s[:1].isupper()

for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`((?:[^`\\]|\\.)*)`', SCRIPT):
    s = m.group(1) if m.group(1) is not None else m.group(2) if m.group(2) is not None else m.group(3)
    if s is None:
        continue
    if m.group(3) is not None:
        if "<" in s:
            continue
        n = iter(range(20))
        s = re.sub(r"\$\{[^}]*\}", lambda _: "{%d}" % next(n), s)
    s = s.encode().decode("unicode_escape").encode("latin-1").decode("utf-8") if "\\" in s else s
    if literal_ok(s):
        add(s)

# whatever goes straight into t("...") is text, even when it looks like code ("solo: ...")
for m in re.finditer(r'(?<![\w$.])t\(\s*(?:"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`)\s*\)', SCRIPT):
    s2 = m.group(1) if m.group(1) is not None else m.group(2)
    if m.group(2) is not None:
        n = iter(range(20))
        s2 = re.sub(r"\$\{[^}]*\}", lambda _: "{%d}" % next(n), s2)
    if s2 and ITALIAN.search(s2):
        add(s2)

out = ROOT / "web" / "i18n" / "source.json"
print(len(found), "strings found")

# ---- curation: code that looks like text, and the composite phrases built with "+" ----
DROP = {"Rhodes:", "jRhodes3", "by Jeff Learman,", "CC BY 4.0", ", edited.", "All the recordings", "use strict", ').join(", ")})', ')}") 5 4, default', "transform 0.22s var(--spring)", "transform 0.2s, opacity 0.2s", "translate({0}px, {1}px) scale(1.05)", "live-pad add-pad", "input, button", ":scope > .mod", "mini-btn mods-all", "SMP:", "WAV:", "WebSocket", "Nota saltata:", "Render non riuscito:", "MThd", "MTrk", ").trim() ||",
        "(prefers-color-scheme: dark)", "top left", "top right", "bottom center", "ctx-menu glass", "ArrowUp",
        "ArrowDown", 'width="16" height="16" viewBox', "swatch sample", "chip wave-chip", "Enter", "Escape",
        "input, select, textarea", "Space", "XxxxXxxxXxxxXxxx", "Sol", "Sol♯", "AbortError", "Pronto:", "Salvato:",
        "Ora suonano:", "» è nascosto: rendilo visibile per disegnare.", "è fuori dalla tavola: cambia la nota più bassa in Tavola.",
        "Tastiera MIDI:", "MIDI non leggibile:", "Progetto aperto:", "Progetto non leggibile:", "Come funziona:",
        "· due dita per annullare", "· vuoto", "Fai suonare", "(tieni premuto: solo questo)", "s · tocca per fermare",
        "· {0} tratti ora suonano Piano elettrico", "Strumento:", "Registrazione", "Nascondi", "Mostra", "Silenzia",
        "Spazio · B · E · S · L", "input, textarea, [contenteditable]", "Do Re Mi", "Italiano", "English", "Français", "Español", "script, style, [data-notr]", "Livelli eliminati · due dita per annullare",
        "CHORD_7", "item key-row", "item midi-learn-row",
        "Voce:", "tracce/{0} {1}", "mods voice-panel", "mods fx-panel", "mini-range wide",
        "inset 0 0 0 0 transparent", "input[type=checkbox], a", "live focus", "item col", "no IndexedDB", "Audio fermo dopo", "): motore nuovo",
        "Tab", "Backspace", "Home", "NumpadDecimal", "Delete", "bottom left", "cap glass", "AUD:…", "AUD:", "trk-head trk-", "video encoder", "in note", "in empty", "dnode k-",
        "(hover: hover) and (pointer: fine)", "InvalidStateError", "UnknownError", "Mediabunny", "Progetti in File", "Nome 2", "not here yet:", "no doodle.json", ").slice(0, 80).trim().replace(/^inbox$/i,"}
ADD = ["ritardo audio", "con cuffie o casse col filo è più basso", "Pronto: {0}", "Salvato: {0}", "Ora suonano: {0}", "«{0}» è nascosto: rendilo visibile per disegnare.",
       "{0} è fuori dalla tavola: cambia la nota più bassa in Tavola.", "Tastiera MIDI: {0}", "MIDI non leggibile: {0}",
       "Progetto aperto: {0}", "Progetto non leggibile: {0}", "Come funziona: {0}", "due dita per annullare",
       "tocca con due dita per annullare", "Tela nuova", "Eliminato", "vuoto", "Fai suonare {0} (tieni premuto: solo questo)",
       "Silenzia {0} (tieni premuto: solo questo)", "Nascondi {0} (tieni premuto: solo questo)",
       "Mostra {0} (tieni premuto: solo questo)", "Silenzia {0}", "tocca per fermare", "{0} tratti ora suonano Piano elettrico",
       "Strumento: {0}", "Battuta {0}", "Battute {0}", "{0}: pausa", "{0}: pattern {1}", "Registrazione {0}", "Onda {0}",
       "Livello {0}", "{0} battute", "{0} battuta", "1 tratto", "1 livello", "rilevata", "leggera", "decisa", "media",
       "pausa", "spessore", "Registrazione", "Spazio", "nessuna nota chiara: {0}", "{0} ottave", "{0} ottava", "secondi", "battuta", "battute",
       "maggiore", "minore", "dorica", "cromatica", "penta", "semitoni", "can.", "Porta MIDI chiusa"]
# code the scan takes for text: class lists ("dn-prev dn-tex"), CSS values, selectors, shaders,
# and the pieces of comments cut at an apostrophe ("s touch: ...")
TAG = r"(?:button|input|textarea|select|canvas|img|video|a|span|div|script|style)"
JUNK = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*(?: [a-z0-9]+(?:-[a-z0-9]+)*)*$|^s [(A-Za-z]|uniform |cubic-bezier\(|translate\(|calc\(|"
                  r"(?:(?:Key[A-Z]?|Digit|(?:Control|Shift|Alt)(?:Left|Right)|Home|Delete|Backspace|Comma|Numpad[A-Za-z]*|Quote|Backslash|BracketRight|Semicolon)(?: |$))+$|"
                  r"^(?:Escape F1|CapsLock:)|" r"linear-gradient\(|hsla?\(|:scope|^\((?:max|min|prefers)-|^EXT_|^WebGL|^" + TAG + r"(?:, ?(?:" + TAG + r"\b|[.\[])[^,]*)+$|\{\d\}px ")
def junk(s):
    if s in ADD or not JUNK.search(s):
        return False
    plain = re.fullmatch(r"[a-z0-9 ]+", s)
    return not plain or "-" in s or s.startswith("s ")  # plain lowercase words may be text ("1 battito")
def pattern(s):
    """The steps of a rhythm (GROOVES) and the ids of the kits."""
    return re.fullmatch(r"[xX.]+|E[89]_[A-Z_]+|[A-Z]+808", s) is not None


found = [s for s in found if s not in DROP and not pattern(s) and not junk(s) and not s.startswith(("il lo la i gli", "degli delle al", "nei negli nelle", "ne me te ce"))]
# keep the strings added by hand earlier (labels built in code the scan cannot see)
prev = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
for s in ADD:
    if s not in found:
        found.append(s)
for s in prev:
    if s not in found and s not in DROP and not pattern(s) and not junk(s) and not s.startswith(("il lo la i gli", "degli delle al", "nei negli nelle", "ne me te ce")):
        found.append(s)
out.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(found), "after curation")
