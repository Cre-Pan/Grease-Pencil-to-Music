# SPDX-License-Identifier: GPL-3.0-or-later
"""MIDI keyboards (input) through the bundled ``rtmidi2`` wheel.

The port is polled from the main thread (a window timer in the keyboard
operator, an app timer for the controller): no callback thread ever touches
Blender data.

On Windows a MIDI port can be opened by one program at a time, and only once:
the keyboard mode and the controller (:mod:`midi_control`) share the same open
port through :func:`acquire` / :func:`messages`, each with its own queue.
"""

from collections import deque

NOTE_OFF, NOTE_ON, CONTROL = 0x80, 0x90, 0xB0
SUSTAIN = 64

# Transport buttons (play, stop, record...) of many keyboards and controllers send no CC
# and no note: they send MIDI Machine Control (a SysEx, F0 7F <device> 06 <command> F7)
# or the real-time Start / Continue / Stop bytes. Both become one MMC command.
MMC_STOP, MMC_PLAY, MMC_DEFERRED_PLAY, MMC_FORWARD, MMC_REWIND = 0x01, 0x02, 0x03, 0x04, 0x05
MMC_RECORD, MMC_RECORD_EXIT, MMC_PAUSE = 0x06, 0x07, 0x09
REALTIME_START, REALTIME_CONTINUE, REALTIME_STOP = 0xFA, 0xFB, 0xFC
_REALTIME_MMC = {REALTIME_START: MMC_PLAY, REALTIME_CONTINUE: MMC_DEFERRED_PLAY,
                 REALTIME_STOP: MMC_STOP}

_module = [None]


class MidiInputError(RuntimeError):
    pass


def rtmidi():
    """The ``rtmidi2`` module, or None when the wheel is not installed."""
    if _module[0] is None:
        try:
            import rtmidi2
            _module[0] = rtmidi2
        except Exception:
            _module[0] = False
    return _module[0] or None


def port_names():
    module = rtmidi()
    if module is None:
        return []
    try:
        return [str(name) for name in module.get_in_ports()]
    except Exception:  # no MIDI backend (e.g. no ALSA sequencer)
        return []


def raw(message):
    """``(kind, channel, data1, data2)`` of a channel message (kind = status & 0xF0,
    note on with velocity 0 is a note off), or None for system messages."""
    if not message or len(message) < 2:
        return None
    status = int(message[0])
    if status >= 0xF0 or status < 0x80:
        return None
    kind, channel = status & 0xF0, status & 0x0F
    data1 = int(message[1])
    data2 = int(message[2]) if len(message) > 2 else 0
    if kind == NOTE_ON and data2 == 0:
        kind = NOTE_OFF
    return kind, channel, data1, data2


def transport(message):
    """The MMC command (MMC_PLAY, MMC_STOP...) of a transport button's message, or None."""
    if not message:
        return None
    status = int(message[0])
    if status in _REALTIME_MMC and len(message) == 1:
        return _REALTIME_MMC[status]
    data = [int(b) for b in message]
    # F0 7F <device id> 06 <command> ... F7 (a few send more bytes before F7)
    if status == 0xF0 and len(data) >= 6 and data[1] == 0x7F and data[3] == 0x06:
        return data[4] or None
    return None


def decode(message):
    """``("on", note, velocity)``, ``("off", note, 0)``, ``("sustain", 0, value)`` or None."""
    if not message or len(message) < 3:
        return None
    kind, data1, data2 = message[0] & 0xF0, int(message[1]), int(message[2])
    if kind == NOTE_ON and data2 > 0:
        return ("on", data1, data2)
    if kind == NOTE_OFF or kind == NOTE_ON:
        return ("off", data1, 0)
    if kind == CONTROL and data1 == SUSTAIN:
        return ("sustain", 0, data2)
    return None


class Input:
    """An open MIDI input port."""

    def __init__(self, pattern=""):
        module = rtmidi()
        if module is None:
            raise MidiInputError("modulo rtmidi2 non disponibile")
        try:
            self.midi = module.MidiIn()
        except Exception as error:
            raise MidiInputError(f"MIDI non disponibile: {error}") from error
        ports = [str(name) for name in self.midi.ports]
        if not ports:
            raise MidiInputError("nessun dispositivo MIDI collegato")
        try:
            self.midi.open_port(pattern.strip() or 0)
        except Exception as error:
            raise MidiInputError(f"porta MIDI «{pattern}» non trovata") from error
        _listen_to_transport(self.midi)
        matches = [p for p in ports if pattern.strip() and p.startswith(pattern.strip())]
        self.name = matches[0] if matches else ports[0] if not pattern.strip() else pattern
        # The other ports of the same device: many keyboards send the transport buttons
        # on a second port ("DAW", "MIDIIN2 (...)", "MIDI 2").
        self.extra = []
        for name in sibling_ports(self.name, ports):
            try:
                midi = module.MidiIn()
                midi.open_port(name)
                _listen_to_transport(midi)
                self.extra.append(midi)
            except Exception:
                pass

    def events(self, limit=256):
        """Decoded events waiting in the queue (non-blocking)."""
        out = []
        for _ in range(limit):
            try:
                message = self.midi.get_message()
            except Exception:
                break
            if message is None:
                break
            event = decode(message)
            if event is not None:
                out.append(event)
        return out

    def readers(self):
        return [self.midi] + list(getattr(self, "extra", ()))

    def close(self):
        for midi in self.readers():
            try:
                midi.close_port()
            except Exception:
                pass


def _listen_to_transport(midi):
    """rtmidi drops SysEx by default: MMC transport buttons need it (clock and active
    sensing stay out)."""
    try:
        midi.ignore_types(midi_sysex=False, midi_time=True, midi_sense=True)
    except Exception:
        pass


def device_stem(name):
    """The device part of a port name: ``Launchkey Mini MK3`` of
    ``Launchkey Mini MK3 MIDI Port``, ``MIDIIN2 (Launchkey Mini MK3)`` or
    ``Launchkey Mini MK3:Launchkey Mini MK3 MIDI 1 20:0``."""
    import re
    stem = name.strip()
    found = re.match(r"^MIDIIN\d*\s*\((.*)\)$", stem, re.IGNORECASE)
    if found:
        stem = found.group(1)
    stem = stem.split(":")[0]  # Linux (ALSA): "client:port N:M"
    stem = re.sub(r"\s+\d+$", "", stem)  # Windows: "Name 2"
    stem = re.sub(r"\s+(MIDI|DAW|MIDI\s*\d+|Port\s*\d*|MIDI Port|DAW Port|"
                  r"InControl|Out|In)(\s+Port)?$", "", stem, flags=re.IGNORECASE)
    return stem.strip()


def sibling_ports(opened, ports):
    """The other ports of the device whose port ``opened`` is open."""
    stem = device_stem(opened).lower()
    if len(stem) < 3:
        return []
    return [p for p in ports if p != opened and device_stem(p).lower() == stem]


# --- One open port, many readers ----------------------------------------------------

QUEUE_SIZE = 2048
_shared = {"input": None, "pattern": None, "queues": {}}


def acquire(owner, pattern=""):
    """Open the port (or share the one already open) for ``owner``; returns the
    :class:`Input`. Raises :class:`MidiInputError` when it cannot be opened."""
    current = _shared["input"]
    if current is not None and _shared["pattern"] != pattern.strip() \
            and not _shared["queues"].keys() - {owner}:
        _close_shared()  # only this owner used it: reopen on the new port
        current = None
    if current is None:
        current = Input(pattern)
        _shared["input"], _shared["pattern"] = current, pattern.strip()
    _shared["queues"].setdefault(owner, deque(maxlen=QUEUE_SIZE))
    return current


def release(owner):
    """``owner`` stops reading; the last one closes the port."""
    _shared["queues"].pop(owner, None)
    if not _shared["queues"]:
        _close_shared()


def owners():
    return set(_shared["queues"])


def shared_name():
    current = _shared["input"]
    return current.name if current is not None else ""


def _close_shared():
    current = _shared["input"]
    _shared["input"], _shared["pattern"] = None, None
    if current is not None:
        current.close()


def _pump(limit=512):
    current = _shared["input"]
    if current is None:
        return
    readers = current.readers() if hasattr(current, "readers") else [current.midi]
    for midi in readers:
        for _ in range(limit):
            try:
                message = midi.get_message()
            except Exception:
                break
            if message is None:
                break
            for queue in _shared["queues"].values():
                queue.append(tuple(message))


def messages(owner):
    """The raw messages that arrived for ``owner`` since its last call."""
    _pump()
    queue = _shared["queues"].get(owner)
    if not queue:
        return []
    out = list(queue)
    queue.clear()
    return out
