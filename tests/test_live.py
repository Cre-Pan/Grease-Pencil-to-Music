# SPDX-License-Identifier: GPL-3.0-or-later
"""Doodle dal vivo without Blender: the merge of the changes and the door on this computer."""

import base64
import copy
import json
import os
import socket
import struct
import time

import pytest

from grease_pencil_to_music import live_merge, live_server


def _state():
    return {"bpm": 100, "layers": [{"id": "a", "name": "A", "volume": 0.5},
                                   {"id": "b", "name": "B", "volume": 0.5}],
            "strokes": [{"id": f"s{i}", "layer": "ab"[i % 2], "pts": [[i, 60.5, 0.5, 0]]}
                        for i in range(6)],
            "beats": [{"id": "k", "name": "Beat", "volume": 0.8, "swing": 0,
                       "tracks": {"KICK": {"mute": False, "p": [1] + [0] * 15}}}],
            "desk": {"extra": [{"id": "m", "kind": "mixer"}], "links": [], "nodes": {}}}


def test_merge_keeps_what_each_side_changed():
    old, app, other = _state(), _state(), _state()
    other["desk"]["extra"].append({"id": "p", "kind": "pilot"})  # only Blender knows it
    other["layers"][0]["blender"] = {"glide": 0.2}
    app["layers"][0]["volume"] = 0.9
    app["strokes"][2]["pts"][0][1] = 64.5
    del app["strokes"][1]
    app["strokes"].append({"id": "new", "layer": "a", "pts": [[9, 60.5, 0.5, 0]]})
    out = live_merge.merge(old, app, other)
    assert out["layers"][0] == {"id": "a", "name": "A", "volume": 0.9, "blender": {"glide": 0.2}}
    assert [x["id"] for x in out["desk"]["extra"]] == ["m", "p"]
    assert [s["id"] for s in out["strokes"]] == ["s0", "s2", "s3", "s4", "s5", "new"]
    assert out["strokes"][1]["pts"][0][1] == 64.5


def test_merge_moves_layers_and_removes_keys():
    old, new, other = _state(), _state(), _state()
    other["layers"].append({"id": "c", "name": "C"})
    new["layers"].reverse()
    del new["bpm"]
    out = live_merge.merge(old, new, other)
    assert [v["id"] for v in out["layers"]] == ["b", "c", "a"] and "bpm" not in out


def test_rounding_is_not_a_change():
    a, b = _state(), _state()
    b["strokes"][0]["pts"][0][1] += 1e-6
    assert live_merge.same(a, b)
    b["strokes"][0]["pts"][0][1] += 1e-2
    assert not live_merge.same(a, b)


def test_strokes_keep_their_ids():
    before, after = _state(), _state()
    for i, stroke in enumerate(after["strokes"]):
        stroke["id"] = f"place{i}"
    after["strokes"][2]["pts"][0][0] = 2.25  # moved
    after["strokes"].append({"id": "x", "layer": "b", "pts": [[8, 61.5, 0.5, 0]]})
    live_merge.adopt(after, before, lambda: "fresh")
    assert [s["id"] for s in after["strokes"]] == ["s0", "s1", "s2", "s3", "s4", "s5", "fresh"]


def test_wires_keep_their_ids():
    before = {"desk": {"links": [{"id": "w1", "from": "a", "to": "fx"},
                                 {"id": "w2", "from": "fx", "out": "o", "to": "m", "port": "q"},
                                 {"id": "w3", "from": "l", "to": "fx", "param": "f"}]}}
    after = {"desk": {"links": [{"id": "x1", "from": "fx", "out": "o", "to": "m"},
                                {"id": "w3", "from": "l", "out": "o", "to": "fx", "param": "f"},
                                {"id": "x2", "from": "a", "out": "o", "to": "fx"},
                                {"id": "x3", "from": "b", "out": "o", "to": "fx"}]}}
    live_merge.adopt_wires(after, before)
    assert [w["id"] for w in after["desk"]["links"]] == ["w2", "w3", "w1", "x3"]


def _as_layer(state):
    """Blender's side: the beat is a layer of hits."""
    out = copy.deepcopy(state)
    beat = out.pop("beats")[0]
    out["layers"].append({"id": "k", "name": "Beat", "volume": 0.8, "muted": False})
    out["strokes"] += [{"id": f"h{i}", "layer": "k", "inst": "KICK",
                        "pts": [[i / 4, 36.5, 0.66, 0], [i / 4 + 0.05, 36.5, 0.66, 0]]}
                       for i, v in enumerate(beat["tracks"]["KICK"]["p"]) if v]
    return out


def test_a_beat_stays_a_beat():
    app, here = _state(), _as_layer(_state())
    new = copy.deepcopy(here)
    new["strokes"].append({"id": "h9", "layer": "k", "inst": "KICK",
                           "pts": [[1.0, 36.5, 0.8, 0], [1.05, 36.5, 0.8, 0]]})
    new["layers"][-1]["volume"] = 0.4
    out = live_merge.to_app(here, new, app)
    assert out["beats"][0]["tracks"]["KICK"]["p"] == [1, 0, 0, 0, 2] + [0] * 11
    assert out["beats"][0]["volume"] == 0.4
    assert [v["id"] for v in out["layers"]] == ["a", "b"] and len(out["strokes"]) == 6


def test_a_beat_played_freely_becomes_a_track():
    app, here = _state(), _as_layer(_state())
    new = copy.deepcopy(here)
    new["strokes"][-1]["pts"] = [[0.1, 36.5, 0.8, 0], [0.15, 36.5, 0.8, 0]]
    out = live_merge.to_app(here, new, app)
    assert out["beats"] == [] and [v["id"] for v in out["layers"]] == ["a", "b", "k"]
    assert sum(s["layer"] == "k" for s in out["strokes"]) == 1


def test_a_swung_beat_comes_back():
    app = _state()
    app["beats"][0].update(swing=0.6, tracks={"KICK": {"p": [1, 1, 0, 1] + [0] * 12}})
    hits = [{"inst": "KICK", "pts": [[(n + (0.3 if n % 2 else 0)) / 4, 36.5, 0.66, 0]]} for n in (0, 1, 3)]
    got = live_merge._hits_grid(hits, app["beats"][0])
    assert got["tracks"]["KICK"]["p"] == app["beats"][0]["tracks"]["KICK"]["p"]


def test_a_changed_beat_goes_to_blender_whole():
    old, new = _state(), _state()
    here = _as_layer(old)
    assert live_merge.to_blender(old, new, here)["beats"] == []
    new["beats"][0]["tracks"]["KICK"]["p"][4] = 1
    out = live_merge.to_blender(old, new, here)
    assert [b["id"] for b in out["beats"]] == ["k"]
    assert [v["id"] for v in out["layers"]] == ["a", "b"] and len(out["strokes"]) == 6


# --- The door ------------------------------------------------------------------------------

@pytest.fixture
def server():
    server = live_server.Server(ports=(0,), allowed=("https://good.example",))
    assert server.start()
    yield server
    server.stop()


def _ask(server, origin="https://good.example", host=None):
    sock = socket.create_connection(("127.0.0.1", server.port), 5)
    sock.sendall((f"GET / HTTP/1.1\r\nHost: {host or f'127.0.0.1:{server.port}'}\r\n"
                  "Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                  f"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nOrigin: {origin}\r\n\r\n").encode())
    head = b""
    while b"\r\n\r\n" not in head:
        more = sock.recv(1)
        if not more:
            break
        head += more
    return sock, head.decode()


def _say(sock, text, first=0x81):
    data, mask = text.encode(), os.urandom(4)
    n = len(data)
    size = bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 \
        else b"\xff" + struct.pack(">Q", n)
    sock.sendall(bytes([first]) + size + mask + live_server.unmask(data, mask))


def _wait(server, count):
    got, end = [], time.monotonic() + 5
    while len(got) < count and time.monotonic() < end:
        got += server.received()
        time.sleep(0.005)
    return got


def test_messages_go_both_ways(server):
    sock, head = _ask(server)
    assert "101" in head and "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=" in head  # the example of RFC 6455
    big = "è" * 200_000
    _say(sock, json.dumps({"t": "state", "x": big}, ensure_ascii=False))
    _say(sock, '{"t":', first=0x01)  # in two pieces
    _say(sock, '"two"}', first=0x80)
    got = _wait(server, 3)
    client = got[0][0]
    assert got == [(client, True), (client, {"t": "state", "x": big}), (client, {"t": "two"})]
    server.send(client, {"t": "ok", "x": big})
    want = live_server.frame(json.dumps({"t": "ok", "x": big}, ensure_ascii=False,
                                        separators=(",", ":")).encode())
    data = b""
    while len(data) < len(want):
        data += sock.recv(1 << 16)
    assert data == want
    sock.close()
    assert _wait(server, 1) == [(client, None)]


def test_other_pages_are_turned_away(server):
    for args in ({"origin": "https://evil.example"}, {"host": "evil.example"}):
        sock, head = _ask(server, **args)
        assert "403" in head
        sock.close()
    sock, _head = _ask(server)
    client = _wait(server, 1)[0][0]
    _say(sock, "not json")
    assert _wait(server, 1) == [(client, None)]
    sock.close()


def test_only_this_computer(server):
    assert server._listener.getsockname()[0] == "127.0.0.1"
    assert base64.b64encode(live_server.unmask(b"abcde", b"\0\0\0\0")) == b"YWJjZGU="
