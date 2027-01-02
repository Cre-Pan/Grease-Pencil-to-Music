# SPDX-License-Identifier: GPL-3.0-or-later
"""The door Doodle knocks on: a WebSocket on this computer only (see ``live.py``).

Pure module (no ``bpy``): one thread with the sockets, two queues for Blender's thread. It
listens on 127.0.0.1, so nothing outside the computer reaches it, and it answers only to the
pages of Doodle Music: a browser says which page is asking (``Origin``), and a page of
another site is turned away. One text message is one JSON object.
"""

import base64
import hashlib
import json
import os
import queue
import selectors
import socket
import struct
import threading
import time

import numpy as np

PORTS = (47821, 47822, 47823, 47824)  # the first free one (two Blender open): also in web/app.html
ORIGINS = ("https://cre-pan.github.io",)
MAX_MESSAGE = 256 * 1024 * 1024  # a composition with long recordings in it
MAX_HEAD = 16 * 1024
MAX_CLIENTS = 8
PING = 20.0
_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def origins():
    """The pages that may speak (``DOODLE_LIVE_ORIGIN``: one more, for the tests)."""
    extra = os.environ.get("DOODLE_LIVE_ORIGIN")
    return (*ORIGINS, extra) if extra else ORIGINS


def frame(data, kind=1):
    """A WebSocket frame from the server."""
    n = len(data)
    head = bytes([0x80 | kind])
    if n < 126:
        return head + bytes([n]) + data
    if n < 65536:
        return head + b"\x7e" + struct.pack(">H", n) + data
    return head + b"\x7f" + struct.pack(">Q", n) + data


def unmask(data, mask):
    n = len(data)
    key = np.frombuffer(mask * (n // 4 + 1), np.uint8)[:n]
    return (np.frombuffer(data, np.uint8) ^ key).tobytes()


def handshake(head, allowed, port):
    """The answer to the first request: ``(bytes, accepted)``."""
    lines = head.decode("latin-1").split("\r\n")
    fields = {}
    for line in lines[1:]:
        name, _sep, value = line.partition(":")
        fields[name.strip().lower()] = value.strip()
    key = fields.get("sec-websocket-key", "")
    good = (lines[0].startswith("GET ") and key
            and fields.get("upgrade", "").lower() == "websocket"
            and fields.get("host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")
            and fields.get("origin") in allowed)
    if not good:
        return b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n", False
    accept = base64.b64encode(hashlib.sha1(key.encode("latin-1") + _GUID).digest()).decode()
    return (f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode(), True


class Client:
    def __init__(self, sock, number):
        self.sock, self.number = sock, number
        self.open = False  # the handshake is done
        self.inbox, self.outbox = bytearray(), bytearray()
        self.parts, self.size = [], 0
        self.heard = time.monotonic()
        self.pinged = False

    def read(self):
        """The messages that are whole; raises ``ValueError`` when it does not speak well."""
        out = []
        while len(self.inbox) >= 2:
            first, second = self.inbox[0], self.inbox[1]
            size, at = second & 127, 2
            if size == 126:
                if len(self.inbox) < 4:
                    break
                size, at = struct.unpack_from(">H", self.inbox, 2)[0], 4
            elif size == 127:
                if len(self.inbox) < 10:
                    break
                size, at = struct.unpack_from(">Q", self.inbox, 2)[0], 10
            if not second & 128 or first & 0x70 or size + self.size > MAX_MESSAGE:
                raise ValueError("frame")
            if len(self.inbox) < at + 4 + size:
                break
            data = unmask(bytes(self.inbox[at + 4:at + 4 + size]), bytes(self.inbox[at:at + 4]))
            del self.inbox[:at + 4 + size]
            kind = first & 15
            if kind == 8:
                raise ValueError("bye")
            if kind == 9:
                self.outbox += frame(data, 10)
            elif kind in (0, 1, 2):
                self.parts.append(data)
                self.size += size
                if first & 128:
                    out.append(b"".join(self.parts))
                    self.parts, self.size = [], 0
        return out


class Server:
    """``start()``, then ``received()`` and ``send()`` from Blender's thread."""

    def __init__(self, ports=PORTS, allowed=None):
        self.ports, self.allowed = ports, allowed if allowed is not None else origins()
        self.port = 0
        self._in, self._out = queue.Queue(), queue.Queue()
        self._clients = {}
        self._listener = self._wake = self._woken = self._thread = None
        self._stop = False

    def start(self):
        """Listen; False when every port is taken."""
        for port in self.ports:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: nobody else on this port
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(("127.0.0.1", port))
                sock.listen(4)
            except OSError:
                sock.close()
                continue
            sock.setblocking(False)
            self._listener, self.port = sock, sock.getsockname()[1]
            self._wake, self._woken = socket.socketpair()
            self._woken.setblocking(False)
            self._thread = threading.Thread(target=self._run, name="DoodleLive", daemon=True)
            self._thread.start()
            return True
        return False

    def stop(self):
        self._stop = True
        self._nudge()
        if self._thread is not None:
            self._thread.join(2.0)

    def received(self):
        """``[(client, message)]`` since the last time; a message None: it went away, True:
        it is here now."""
        out = []
        while True:
            try:
                out.append(self._in.get_nowait())
            except queue.Empty:
                return out

    def send(self, client, message):
        text = message if isinstance(message, str) else \
            json.dumps(message, ensure_ascii=False, separators=(",", ":"))
        self._out.put((client, text.encode("utf-8", "replace")))
        self._nudge()

    def _nudge(self):
        try:
            self._wake.send(b".")
        except (OSError, AttributeError):
            pass

    def _drop(self, selector, client):
        try:
            selector.unregister(client.sock)
        except (KeyError, ValueError):
            pass
        client.sock.close()
        self._clients.pop(client.number, None)
        if client.open:
            self._in.put((client.number, None))

    def _run(self):
        selector = selectors.DefaultSelector()
        selector.register(self._listener, selectors.EVENT_READ, "door")
        selector.register(self._woken, selectors.EVENT_READ, "wake")
        number = 0
        while not self._stop:
            for key, events in selector.select(5.0):
                if key.data == "door":
                    try:
                        sock, _address = self._listener.accept()
                    except OSError:
                        continue
                    if len(self._clients) >= MAX_CLIENTS:
                        sock.close()
                        continue
                    sock.setblocking(False)
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    number += 1
                    self._clients[number] = Client(sock, number)
                    selector.register(sock, selectors.EVENT_READ, self._clients[number])
                elif key.data == "wake":
                    try:
                        self._woken.recv(4096)
                    except OSError:
                        pass
                else:
                    self._serve(selector, key.data, events)
            while True:  # what Blender has to say
                try:
                    number_, data = self._out.get_nowait()
                except queue.Empty:
                    break
                client = self._clients.get(number_)
                if client is not None:
                    client.outbox += frame(data)
            now = time.monotonic()
            for client in list(self._clients.values()):
                if now - client.heard > PING * 2 or not client.open and now - client.heard > 5.0:
                    self._drop(selector, client)
                    continue
                if client.open and now - client.heard > PING and not client.pinged:
                    client.outbox += frame(b"", 9)
                    client.pinged = True
                self._write(selector, client)
        for client in list(self._clients.values()):
            self._drop(selector, client)
        selector.close()
        for sock in (self._listener, self._wake, self._woken):
            sock.close()

    def _serve(self, selector, client, events):
        if not events & selectors.EVENT_READ or client.number not in self._clients:
            return
        try:
            data = client.sock.recv(1 << 20)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self._drop(selector, client)
            return
        client.heard, client.pinged = time.monotonic(), False
        client.inbox += data
        if not client.open:
            end = client.inbox.find(b"\r\n\r\n")
            if end < 0:
                if len(client.inbox) > MAX_HEAD:
                    self._drop(selector, client)
                return
            answer, good = handshake(bytes(client.inbox[:end]), self.allowed, self.port)
            del client.inbox[:end + 4]
            if not good:
                try:
                    client.sock.send(answer)
                except OSError:
                    pass
                self._drop(selector, client)
                return
            client.outbox += answer
            client.open = True
            self._in.put((client.number, True))
        try:
            for text in client.read():
                message = json.loads(text)
                if isinstance(message, dict):
                    self._in.put((client.number, message))
        except (ValueError, RecursionError):
            self._drop(selector, client)

    def _write(self, selector, client):
        if client.outbox:
            try:
                sent = client.sock.send(memoryview(client.outbox)[:1 << 20])
                del client.outbox[:sent]
            except BlockingIOError:
                pass
            except OSError:
                self._drop(selector, client)
                return
        want = selectors.EVENT_READ | (selectors.EVENT_WRITE if client.outbox else 0)
        if selector.get_key(client.sock).events != want:
            selector.modify(client.sock, want, client)
