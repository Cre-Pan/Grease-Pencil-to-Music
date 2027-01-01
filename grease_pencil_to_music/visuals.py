# SPDX-License-Identifier: GPL-3.0-or-later
"""The visualizers of the Scrivania in Geometry Nodes: the music as a picture in the scene.

After every render each Sabbia or Trama node hears the tracks wired into it and writes
what it draws, one row per frame (:mod:`vis_data`), on a small data mesh (one vertex per
frame, one attribute per number). Its object ("Sabbia · <name>", "Trama · <name>") has a
Geometry Nodes modifier that reads the row of the frame it shows, so the picture is in
the viewport, in the render and in any Geometry Nodes tree that wants it, and everything
in it can be changed in the modifier and in the groups.

* **Sabbia**: a square plate. Its grains are a simulation (a Simulation zone) that does
  what ``sandStep`` of the web app does: a grain jumps as far as the plate moves under it
  and slides towards where it stands still, so the sand gathers on the Chladni lines of the
  notes that sound. One sand (one colour) for every input, as in the web app. The
  simulation runs while the frames go by in order (Play, a render of the animation); to
  scrub freely, bake it (Physics › Simulation Nodes › Bake).
* **Trama**: a 16:9 print, after the web app: *Nebbia* (soft clouds of colour, one per
  register, and the line of the loudness), *Nastro* (a ribbon that wanders with the
  music, cut in the colours of the registers), *Tessuto* (a weave: a warp strip for every
  step of the loop, a weft for each register). It is computed at every frame: nothing to bake.
* **Visualizzatore**, **Spettro**, **Fase**: the level of the two sides, the frequencies and the
  stereo image, as in the web app: the same numbers, one row per frame, nothing to bake.
"""

import math
from functools import partial

import bpy
import numpy as np
from mathutils import Vector

from . import desk_graph, pilot_data, vis_data

GROUP_VERSION = 1
SAND_GROUP = "Doodle Music · Sabbia"
WEAVE_GROUPS = {"fog": "Doodle Music · Trama · Nebbia", "ribbon": "Doodle Music · Trama · Nastro",
                "weave": "Doodle Music · Trama · Tessuto"}
WEAVE_W, WEAVE_H = 16.0 / 9.0, 1.0  # the print is 16:9 (times Dimensione)
SAND_COLORS = ("#f0d8ab", "#0088ff", "#ff2d55", "#00c8b3")  # sabbia, blu, rosa, menta
SAND_BG = {"black": "#12110f", "white": "#f6f4ef", "night": "#0e162c", "paper": "#ecE2cc",
           "sand": "#f0d8ab"}
WEAVE_INK = ("#2b3a8f", "#e2552c", "#f2b8c6", "#7b3fa0", "#f4c430", "#2f9fd6")
WEAVE_BG = {"paper": ("#efe8d8", "#1d1b18"), "black": ("#141311", "#f1ece1")}
APP_COLORS = {  # SYS of the web app (light), for a colour chosen there
    "blue": "#0088FF", "indigo": "#6155F5", "purple": "#CB30E0", "pink": "#FF2D55",
    "red": "#FF383C", "orange": "#FF8D28", "yellow": "#F2B700", "green": "#34C759",
    "mint": "#00C8B3", "teal": "#00C3D0", "cyan": "#00C0E8", "brown": "#AC7F5E",
    "gray": "#8E8E93", "lime": "#7DB51C", "steel": "#5F7FA6", "coral": "#E8684A",
    "graphite": "#3A3A3C", "gold": "#C99A06", "bronze": "#B0662A", "olive": "#848A2A",
    "plum": "#8E3B76", "navy": "#2E4C8F", "rose": "#D0607F", "sienna": "#8B4A2B",
    "slate": "#55606E", "crimson": "#B0263B", "wine": "#7A2638", "sky": "#3D9BD6",
    "lilac": "#A68BD6", "sand": "#F0D8AB"}


def srgb(hex_colour, alpha=1.0):
    """``#rrggbb`` as a linear RGBA colour (what Blender's colour sockets take)."""
    h = hex_colour.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, alpha)


def colour_of(value, default):
    """A colour the web app keeps (``#rrggbb`` or the name of a colour of the app)."""
    if isinstance(value, str):
        if len(value) == 7 and value.startswith("#"):
            try:
                int(value[1:], 16)
                return value
            except ValueError:
                pass
        if value in APP_COLORS:
            return APP_COLORS[value]
    return default


# --- A little builder of Geometry Nodes trees ------------------------------------------------

class _Builder:
    def __init__(self, group):
        self.group = group
        self.nodes = group.nodes
        self.links = group.links
        self.count = 0
        self._inputs = None

    def new(self, idname, *ins, **props):
        node = self.nodes.new(idname)
        node.location = ((self.count // 24) * 220.0, -(self.count % 24) * 110.0)
        self.count += 1
        for key, value in props.items():
            setattr(node, key, value)
        sockets = [s for s in node.inputs if s.enabled and s.bl_idname != "NodeSocketVirtual"]
        for sock, value in zip(sockets, ins):
            if value is not None:
                self.put(value, sock)
        return node

    def put(self, value, sock):
        if isinstance(value, bpy.types.NodeSocket):
            self.links.new(value, sock)
        else:
            sock.default_value = value

    def inp(self, node, name):
        return next(s for s in node.inputs if s.enabled and (s.name == name or s.identifier == name))

    def out(self, node, name=None):
        outs = [s for s in node.outputs if s.enabled]
        return outs[0] if name is None else next(s for s in outs if s.name == name)

    @property
    def gi(self):
        if self._inputs is None:
            self._inputs = self.new("NodeGroupInput")
        return self._inputs

    def arg(self, name):
        return self.gi.outputs[name]

    # numbers
    def m(self, op, a, b=0.0, c=0.0):
        return self.out(self.new("ShaderNodeMath", a, b, c, operation=op))

    def add(self, a, b):
        return self.m("ADD", a, b)

    def sub(self, a, b):
        return self.m("SUBTRACT", a, b)

    def mul(self, a, b):
        return self.m("MULTIPLY", a, b)

    def div(self, a, b):
        return self.m("DIVIDE", a, b)

    def madd(self, a, b, c):
        return self.m("MULTIPLY_ADD", a, b, c)

    def sum(self, *values):
        total = values[0]
        for v in values[1:]:
            total = self.add(total, v)
        return total

    def xyz(self, x, y, z=0.0):
        return self.out(self.new("ShaderNodeCombineXYZ", x, y, z))

    def sep(self, v):
        node = self.new("ShaderNodeSeparateXYZ", v)
        return node.outputs["X"], node.outputs["Y"], node.outputs["Z"]

    def rand(self, lo, hi, ident, seed):
        return self.out(self.new("FunctionNodeRandomValue", lo, hi, ident, seed))

    def index(self):
        return self.out(self.new("GeometryNodeInputIndex"))

    def sample(self, geometry, name, index):
        attr = self.out(self.new("GeometryNodeInputNamedAttribute", name, data_type="FLOAT"),
                        "Attribute")
        return self.out(self.new("GeometryNodeSampleIndex", geometry, attr, index,
                                 data_type="FLOAT", domain="POINT"))

    def switch(self, index, values, data_type="FLOAT"):
        node = self.new("GeometryNodeIndexSwitch", data_type=data_type)
        while len(node.index_switch_items) < len(values):
            node.index_switch_items.new()
        self.put(index, node.inputs["Index"])
        for i, value in enumerate(values):
            self.put(value, node.inputs[i + 1])
        return node.outputs[0]

    def colour_switch(self, index, colours):
        return self.switch(index, colours, "RGBA")

    def store(self, geometry, name, value, data_type="FLOAT", domain="POINT"):
        node = self.new("GeometryNodeStoreNamedAttribute", data_type=data_type, domain=domain)
        self.put(geometry, node.inputs["Geometry"])
        node.inputs["Name"].default_value = name
        self.put(value, self.inp(node, "Value"))
        return node.outputs[0]

    def join(self, *geometries):
        node = self.new("GeometryNodeJoinGeometry")
        for g in reversed(geometries):
            self.links.new(g, node.inputs[0])
        return node.outputs[0]


def _interface(group, inputs, outputs=(("Geometry", "NodeSocketGeometry"),)):
    iface = group.interface
    iface.clear()
    for name, kind in outputs:
        iface.new_socket(name, in_out="OUTPUT", socket_type=kind)
    for spec in inputs:
        name, kind = spec[0], spec[1]
        sock = iface.new_socket(name, in_out="INPUT", socket_type=kind)
        if len(spec) > 2 and spec[2] is not None:
            sock.default_value = spec[2]
        if len(spec) > 4:
            sock.min_value, sock.max_value = spec[3], spec[4]
        if len(spec) > 5:
            sock.description = spec[5]


def _fresh(name):
    group = bpy.data.node_groups.get(name)
    if group is not None and group.bl_idname == "GeometryNodeTree" \
            and group.get("gp2m_version") == GROUP_VERSION:
        return group, False
    if group is None or group.bl_idname != "GeometryNodeTree":
        group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    group.nodes.clear()
    group["gp2m_version"] = GROUP_VERSION
    return group, True


def _frame_of(b, data):
    """``(row, inside)``: the row of the data mesh for the frame shown, and 1 when the frame is
    inside the composition (0 before it starts and after it ends)."""
    size = b.out(b.new("GeometryNodeAttributeDomainSize", data), "Point Count")
    frame = b.out(b.new("GeometryNodeInputSceneTime"), "Frame")
    rel = b.m("FLOOR", b.add(b.sub(frame, b.arg("Inizio")), 1e-4))
    inside = b.mul(b.m("GREATER_THAN", rel, -0.5), b.m("LESS_THAN", rel, b.sub(size, 0.5)))
    row = b.m("MINIMUM", b.m("MAXIMUM", rel, 0.0), b.sub(size, 1.0))
    return row, inside, rel


def _data_geometry(b, name="Dati"):
    return b.out(b.new("GeometryNodeObjectInfo", b.arg(name), transform_space="ORIGINAL"),
                 "Geometry")


def _rect(b, x, y, w, h):
    """A unit quad instance placed at ``(x, y)`` (its centre), ``w`` by ``h``."""
    return b.xyz(x, y, 0.0), b.xyz(w, h, 1.0)


def _instances(b, count, position, scale, mesh, colour, alpha, z, material, selection=True):
    """``count`` copies of ``mesh`` at the fields ``position`` / ``scale`` (of the point index),
    each with its colour and alpha, realized, at height ``z``; only where ``selection``."""
    points = b.out(b.new("GeometryNodePoints", count, b.xyz(0.0, 0.0, 0.0)))
    points = b.out(b.new("GeometryNodeSetPosition", points, True, position))
    points = b.store(points, "gp2m_colore", colour, "FLOAT_COLOR")  # instances take them
    points = b.store(points, "gp2m_peso", alpha)
    keep = True if selection is True else b.m("GREATER_THAN", selection, 0.5)
    node = b.new("GeometryNodeInstanceOnPoints", points, keep, mesh)
    b.put(scale, b.inp(node, "Scale"))
    geo = b.out(b.new("GeometryNodeRealizeInstances", node.outputs[0]))
    geo = b.out(b.new("GeometryNodeTransform", geo, None, b.xyz(0.0, 0.0, z)))
    return b.out(b.new("GeometryNodeSetMaterial", geo, True, material))


def _radius(b):
    """The radius of the curve, as the scale of its profile (Curve to Mesh scales by 1)."""
    return b.out(b.new("GeometryNodeInputRadius"))


def _quad(b):
    mesh = b.out(b.new("GeometryNodeMeshGrid", 1.0, 1.0, 2, 2), "Mesh")
    return b.store(mesh, "gp2m_alfa", 1.0)


def _disc(b):
    """A disc of radius 1, opaque in the middle and clear at the rim (a soft cloud)."""
    node = b.new("GeometryNodeMeshCircle", 48, 1.0, fill_type="TRIANGLE_FAN")
    pos = b.out(b.new("GeometryNodeInputPosition"))
    fall = b.m("MAXIMUM", b.sub(1.0, b.out(b.new("ShaderNodeVectorMath", pos,
                                                   operation="LENGTH"), "Value")), 0.0)
    return b.store(node.outputs[0], "gp2m_alfa", fall)


# --- Sabbia ----------------------------------------------------------------------------------

def sand_group():
    """The Geometry Nodes group of one sand (one input of Sabbia)."""
    group, fresh = _fresh(SAND_GROUP)
    if not fresh:
        return group
    _interface(group, [
        ("Geometry", "NodeSocketGeometry"),
        ("Dati", "NodeSocketObject", None),
        ("Inizio", "NodeSocketInt", 1, -1048574, 1048574, "Il frame dove parte la composizione"),
        ("Granelli", "NodeSocketInt", 12000, 100, 200000, "Quanti granelli ha questa sabbia"),
        ("Agitazione", "NodeSocketFloat", 0.5, 0.0, 1.0, "Quanto saltano i granelli"),
        ("Zoom", "NodeSocketFloat", 1.0, 1.0, 4.0, "Guarda più da vicino il centro della piastra"),
        ("Dimensione", "NodeSocketFloat", 2.0, 0.01, 1000.0, "Il lato della piastra"),
        ("Raggio", "NodeSocketFloat", 0.0012, 0.0, 0.1, "Un granello, rispetto al lato"),
        ("Passi", "NodeSocketInt", 3, 1, 12, "Passi della simulazione per frame"),
        ("Seme", "NodeSocketInt", 0, 0, 100000),
        ("Colore", "NodeSocketColor", srgb(SAND_COLORS[0])),
        ("Materiale", "NodeSocketMaterial", None),
    ])
    b = _Builder(group)
    data = _data_geometry(b)
    row, inside, _rel = _frame_of(b, data)
    rows = {}
    for c in "pqwk":
        for i in range(1, vis_data.SAND_SLOTS + 1):
            rows[f"{c}{i}"] = b.sample(data, f"{c}{i}", row)
    energy = b.mul(b.sample(data, "energia", row), inside)
    seed = b.arg("Seme")
    start = b.out(b.new("GeometryNodePoints", b.arg("Granelli"),
                        b.xyz(b.rand(0.0, 1.0, None, seed),
                              b.rand(0.0, 1.0, None, b.add(seed, 1.0)), 0.0)))
    sim_in = b.new("GeometryNodeSimulationInput")
    sim_out = b.new("GeometryNodeSimulationOutput")
    sim_in.pair_with_output(sim_out)
    b.links.new(start, sim_in.inputs["Geometry"])
    rep_in = b.new("GeometryNodeRepeatInput")
    rep_out = b.new("GeometryNodeRepeatOutput")
    rep_in.pair_with_output(rep_out)
    b.links.new(b.arg("Passi"), rep_in.inputs["Iterations"])
    b.links.new(sim_in.outputs["Geometry"], rep_in.inputs["Geometry"])
    # one step of the plate (sandStep of the web app), on every grain
    x, y, _z = b.sep(b.out(b.new("GeometryNodeInputPosition")))
    a = gx = gy = 0.0
    norm = 0.0
    for i in range(1, vis_data.SAND_SLOTS + 1):
        p, q, w, k = rows[f"p{i}"], rows[f"q{i}"], rows[f"w{i}"], rows[f"k{i}"]
        cpx, cqy = b.m("COSINE", b.mul(p, x)), b.m("COSINE", b.mul(q, y))
        cqx, cpy = b.m("COSINE", b.mul(q, x)), b.m("COSINE", b.mul(p, y))
        spx, sqy = b.m("SINE", b.mul(p, x)), b.m("SINE", b.mul(q, y))
        sqx, spy = b.m("SINE", b.mul(q, x)), b.m("SINE", b.mul(p, y))
        term = b.add(b.mul(cpx, cqy), b.mul(k, b.mul(cqx, cpy)))
        dx = b.add(b.mul(b.mul(p, spx), cqy), b.mul(k, b.mul(b.mul(q, sqx), cpy)))
        dy = b.add(b.mul(b.mul(q, cpx), sqy), b.mul(k, b.mul(b.mul(p, cqx), spy)))
        a = b.madd(w, term, a)
        gx = b.sub(gx, b.mul(w, dx))
        gy = b.sub(gy, b.mul(w, dy))
        norm = b.add(norm, w)
    has = b.m("GREATER_THAN", norm, 1e-6)
    inv = b.div(has, b.m("MAXIMUM", norm, 1e-6))
    dt = sim_in.outputs["Delta Time"]
    t = b.m("MINIMUM", b.div(b.mul(dt, 60.0), b.m("MAXIMUM", b.arg("Passi"), 1.0)), 2.0)
    et = b.mul(b.mul(energy, t), inv)
    kick = b.mul(b.madd(b.arg("Agitazione"), 0.04, 0.003), et)
    slide = b.mul(0.0009, et)
    absa = b.m("ABSOLUTE", a)
    jump = b.mul(b.add(absa, 0.06), kick)
    g = b.m("MAXIMUM", b.m("SQRT", b.add(b.mul(gx, gx), b.mul(gy, gy))), 1e-6)
    d = b.mul(b.div(b.m("MINIMUM", 0.01, b.mul(b.mul(slide, absa), 15.0)), g), b.m("SIGN", a))
    frame = b.out(b.new("GeometryNodeInputSceneTime"), "Frame")
    step_seed = b.add(b.mul(frame, 31.0), b.mul(rep_in.outputs["Iteration"], 7.0))
    ident = b.index()
    rx = b.rand(-0.5, 0.5, ident, b.add(step_seed, seed))
    ry = b.rand(-0.5, 0.5, ident, b.add(b.add(step_seed, seed), 3.0))
    nx = b.m("PINGPONG", b.sub(b.madd(rx, jump, x), b.mul(gx, d)), 1.0)
    ny = b.m("PINGPONG", b.sub(b.madd(ry, jump, y), b.mul(gy, d)), 1.0)
    moved = b.out(b.new("GeometryNodeSetPosition", rep_in.outputs["Geometry"], True,
                        b.xyz(nx, ny, 0.0)))
    b.links.new(moved, rep_out.inputs["Geometry"])
    b.links.new(rep_out.outputs["Geometry"], sim_out.inputs["Geometry"])
    # the grains on the plate: Zoom looks closer at the middle, a grain is a small dot
    grains = sim_out.outputs["Geometry"]
    zoom, size = b.arg("Zoom"), b.arg("Dimensione")
    px, py, _pz = b.sep(b.out(b.new("GeometryNodeInputPosition")))
    u, v = b.mul(b.sub(px, 0.5), zoom), b.mul(b.sub(py, 0.5), zoom)
    out_of = b.m("MAXIMUM", b.m("GREATER_THAN", b.m("ABSOLUTE", u), 0.5),
                 b.m("GREATER_THAN", b.m("ABSOLUTE", v), 0.5))
    grains = b.out(b.new("GeometryNodeDeleteGeometry", grains, out_of, domain="POINT"))
    grains = b.out(b.new("GeometryNodeSetPosition", grains, True,
                         b.xyz(b.mul(u, size), b.mul(v, size), b.mul(size, 0.002))))
    grains = b.out(b.new("GeometryNodeSetPointRadius", grains, True,
                         b.mul(b.arg("Raggio"), size)))
    grains = b.store(grains, "gp2m_colore", b.arg("Colore"), "FLOAT_COLOR")
    grains = b.store(grains, "gp2m_alfa", 1.0)
    grains = b.store(grains, "gp2m_peso", 1.0)
    grains = b.out(b.new("GeometryNodeSetMaterial", grains, True, b.arg("Materiale")))
    out = b.new("NodeGroupOutput")
    b.links.new(b.join(b.arg("Geometry"), grains), out.inputs["Geometry"])
    return group


# --- Trama -----------------------------------------------------------------------------------

_WEAVE_INPUTS = [
    ("Geometry", "NodeSocketGeometry"),
    ("Dati", "NodeSocketObject", None),
    ("Inizio", "NodeSocketInt", 1, -1048574, 1048574, "Il frame dove parte la composizione"),
    ("FPS", "NodeSocketFloat", 24.0, 1.0, 1000.0),
    ("Dimensione", "NodeSocketFloat", 2.0, 0.01, 1000.0, "L'altezza della stampa (16:9)"),
] + [(f"Inchiostro {i + 1}", "NodeSocketColor", srgb(c)) for i, c in enumerate(WEAVE_INK)] + [
    ("Penna", "NodeSocketColor", srgb(WEAVE_BG["paper"][1])),
    ("Materiale", "NodeSocketMaterial", None),
]


def _inks(b):
    return [b.arg(f"Inchiostro {i + 1}") for i in range(len(WEAVE_INK))]


def _place(b, fx, fy):
    """From a fraction of the print (x right, y down, as the web app) to the plane."""
    size = b.arg("Dimensione")
    return (b.mul(b.sub(fx, 0.5), b.mul(size, WEAVE_W)),
            b.mul(b.sub(0.5, fy), b.mul(size, WEAVE_H)))


def _finish(b, *geometries):
    out = b.new("NodeGroupOutput")
    b.links.new(b.join(b.arg("Geometry"), *geometries), out.inputs["Geometry"])


def fog_group():
    group, fresh = _fresh(WEAVE_GROUPS["fog"])
    if not fresh:
        return group
    _interface(group, list(_WEAVE_INPUTS))
    b = _Builder(group)
    data = _data_geometry(b)
    row, inside, _rel = _frame_of(b, data)
    bands = [b.mul(b.sample(data, name, row), inside) for name in ("basso", "medio", "alto")]
    seconds = b.div(row, b.arg("FPS"))
    size = b.arg("Dimensione")
    width, height = b.mul(size, WEAVE_W), b.mul(size, WEAVE_H)
    # six clouds: one per register (j), each with a second colour a little aside (k)
    i = b.index()
    j = b.m("FLOORED_MODULO", i, 3.0)
    k = b.m("FLOOR", b.div(i, 3.0))
    e = b.switch(j, bands)
    cx = b.add(b.madd(j, 0.28, 0.22), b.mul(0.06, b.m("SINE", b.add(b.mul(seconds, b.madd(j, 0.17, 0.3)), j))))
    cy = b.add(0.5, b.mul(0.12, b.m("COSINE", b.add(b.mul(seconds, b.madd(j, 0.11, 0.23)), b.mul(j, 2.0)))))
    r = b.madd(e, 0.32, 0.12)  # of the width
    fx = b.add(cx, b.mul(b.mul(k, r), 0.35))
    fy = b.sub(cy, b.mul(b.mul(b.mul(k, r), 0.2), WEAVE_W / WEAVE_H))
    radius = b.mul(b.mul(r, b.madd(k, -0.35, 1.25)), width)
    x, y = _place(b, fx, fy)
    clouds = _instances(b, 6, b.xyz(x, y, b.mul(i, b.mul(size, 0.0004))),
                        b.xyz(radius, radius, 1.0), _disc(b),
                        b.colour_switch(i, _inks(b)), b.mul(b.madd(e, 0.75, 0.25), 0.9),
                        b.mul(size, 0.001), b.arg("Materiale"))
    # the loudness that just went by: a thin pen line, and a dot where it is now
    hist = vis_data.HISTORY
    n = b.index()
    back = b.add(b.sub(row, hist - 1), n)
    level = b.sample(data, "livello", b.m("MAXIMUM", back, 0.0))
    valid = b.mul(b.m("GREATER_THAN", back, -0.5), inside)
    lx, ly = _place(b, b.madd(n, 0.92 / (hist - 1), 0.04), b.sub(0.78, b.mul(level, 0.5)))
    points = b.out(b.new("GeometryNodePoints", hist, b.xyz(lx, ly, b.mul(size, 0.004))))
    points = b.out(b.new("GeometryNodeDeleteGeometry", points, b.m("LESS_THAN", valid, 0.5),
                         domain="POINT"))
    curve = b.out(b.new("GeometryNodePointsToCurves", points))
    curve = b.out(b.new("GeometryNodeSetCurveRadius", curve, True, b.mul(height, 0.003)))
    profile = b.out(b.new("GeometryNodeCurvePrimitiveCircle", 6, mode="RADIUS"), "Curve")
    line = b.out(b.new("GeometryNodeCurveToMesh", curve, profile, _radius(b)))
    line = b.store(line, "gp2m_colore", b.arg("Penna"), "FLOAT_COLOR")
    line = b.store(line, "gp2m_alfa", 1.0)
    line = b.store(line, "gp2m_peso", 0.8)
    line = b.out(b.new("GeometryNodeSetMaterial", line, True, b.arg("Materiale")))
    dx, dy = _place(b, 0.04 + 0.92, b.sub(0.78, b.mul(b.mul(b.sample(data, "livello", row), inside), 0.5)))
    dot = _instances(b, 1, b.xyz(dx, dy, b.mul(size, 0.005)),
                     b.xyz(b.mul(height, 0.0145), b.mul(height, 0.0145), 1.0),
                     _quad_disc(b), b.arg("Penna"), inside, 0.0, b.arg("Materiale"))
    _finish(b, clouds, line, dot)
    return group


def _quad_disc(b):
    node = b.new("GeometryNodeMeshCircle", 24, 1.0, fill_type="NGON")
    return b.store(node.outputs[0], "gp2m_alfa", 1.0)


def ribbon_group():
    group, fresh = _fresh(WEAVE_GROUPS["ribbon"])
    if not fresh:
        return group
    _interface(group, list(_WEAVE_INPUTS) + [("Percorso", "NodeSocketObject", None)])
    b = _Builder(group)
    data = _data_geometry(b)
    path = _data_geometry(b, "Percorso")
    row, inside, _rel = _frame_of(b, data)
    size = b.arg("Dimensione")
    height = b.mul(size, WEAVE_H)
    have = b.mul(b.sample(data, "nastro", row), inside)  # pieces so far
    shown = b.m("MINIMUM", have, float(vis_data.RIBBON))
    i = b.index()
    piece = b.add(b.sub(have, float(vis_data.RIBBON)), i)
    keep = b.m("GREATER_THAN", piece, -0.5)
    own = b.sub(i, b.sub(float(vis_data.RIBBON), shown))  # 0 = the oldest piece shown
    at = b.m("MAXIMUM", piece, 0.0)
    fx, fy = b.sample(path, "x", at), b.sample(path, "y", at)
    lead, thick = b.sample(path, "guida", at), b.sample(path, "spessore", at)
    x, y = _place(b, fx, fy)
    points = b.out(b.new("GeometryNodePoints", vis_data.RIBBON,
                         b.xyz(x, y, b.mul(b.mul(own, size), 0.00001))))
    colour = b.colour_switch(b.m("FLOORED_MODULO", b.add(lead, b.m("FLOOR", b.div(own, 18.0))), 6.0),
                             _inks(b))
    points = b.store(points, "gp2m_colore", colour, "FLOAT_COLOR")
    points = b.store(points, "gp2m_peso",
                     b.madd(b.div(own, b.m("MAXIMUM", shown, 1.0)), 0.65, 0.35))
    points = b.store(points, "gp2m_alfa", 1.0)
    points = b.out(b.new("GeometryNodeDeleteGeometry", points, b.m("LESS_THAN", keep, 0.5),
                         domain="POINT"))
    curve = b.out(b.new("GeometryNodePointsToCurves", points))
    curve = b.out(b.new("GeometryNodeSetCurveRadius", curve, True,
                        b.mul(b.mul(height, 0.0375), thick)))
    normal = b.new("GeometryNodeSetCurveNormal", curve)
    b.inp(normal, "Mode").default_value = "Z Up"
    profile = b.out(b.new("GeometryNodeCurvePrimitiveLine", b.xyz(-1.0, 0.0, 0.0),
                          b.xyz(1.0, 0.0, 0.0)))
    ribbon = b.out(b.new("GeometryNodeCurveToMesh", normal.outputs[0], profile, _radius(b)))
    ribbon = b.out(b.new("GeometryNodeSetMaterial", ribbon, True, b.arg("Materiale")))
    last = b.m("MAXIMUM", b.sub(have, 1.0), 0.0)
    hx, hy = _place(b, b.sample(path, "x", last), b.sample(path, "y", last))
    head = _instances(b, 1, b.xyz(hx, hy, b.mul(size, 0.004)),
                      b.xyz(b.mul(height, 0.0167), b.mul(height, 0.0167), 1.0), _quad_disc(b),
                      b.arg("Penna"), b.m("GREATER_THAN", have, 0.5), 0.0, b.arg("Materiale"))
    _finish(b, ribbon, head)
    return group


def weave_group():
    group, fresh = _fresh(WEAVE_GROUPS["weave"])
    if not fresh:
        return group
    _interface(group, list(_WEAVE_INPUTS) + [
        ("Giro", "NodeSocketInt", 96, 1, 1048574, "I frame di un giro del loop")])
    b = _Builder(group)
    data = _data_geometry(b)
    row, inside, rel = _frame_of(b, data)
    size = b.arg("Dimensione")
    steps = float(vis_data.WEAVE_STEPS)
    loop = b.m("MAXIMUM", b.arg("Giro"), 1.0)
    turn = b.m("FLOOR", b.div(rel, loop))
    now = b.m("FLOOR", b.div(b.mul(b.sub(rel, b.mul(turn, loop)), steps), loop))
    pen = b.arg("Penna")

    def cell(s):
        """``weave_cell_frame``: the frame whose sound the warp strip ``s`` shows (-1: none)."""
        last = b.sub(b.m("CEIL", b.div(b.mul(b.add(s, 1.0), loop), steps)), 1.0)
        before = b.add(b.mul(turn, loop), last)
        earlier = b.add(b.mul(b.sub(turn, 1.0), loop), last)
        past = b.m("LESS_THAN", s, b.sub(now, 0.5))
        same = b.m("COMPARE", s, now, 0.5)
        later = b.sub(1.0, b.m("MAXIMUM", past, same))
        has_earlier = b.m("GREATER_THAN", turn, 0.5)
        frame = b.sum(b.mul(past, before), b.mul(same, rel),
                      b.mul(later, b.sub(b.mul(has_earlier, b.add(earlier, 1.0)), 1.0)))
        alive = b.m("GREATER_THAN", rel, -0.5)
        return b.sub(b.mul(alive, b.add(frame, 1.0)), 1.0)

    margin = 6.0 / 180.0  # of the height, as the 6 px of the web app
    width_f = 1.0 - 2.0 * margin / WEAVE_W
    cw = width_f / steps  # of the width
    # warp: one strip a step, the register that led it in colour
    s = b.index()
    at = cell(s)
    got = b.m("GREATER_THAN", at, -0.5)
    lead = b.sample(data, "guida", b.m("MAXIMUM", at, 0.0))
    fx = b.add(margin / WEAVE_W + cw * 0.5, b.mul(s, cw))
    x, y = _place(b, fx, 0.5)
    lead_colour = b.colour_switch(lead, _inks(b)[:3])
    colour = b.out(b.new("GeometryNodeSwitch", got, pen, lead_colour, input_type="RGBA"))
    warp = _instances(b, int(steps), b.xyz(x, y, 0.0),
                      b.xyz(b.mul(size, cw * 0.64 * WEAVE_W), b.mul(size, (1 - 2 * margin) * WEAVE_H), 1.0),
                      _quad(b), colour, b.madd(got, 0.73, 0.12), b.mul(size, 0.001),
                      b.arg("Materiale"))
    # weft: over every other warp strip, as wide as that register was loud
    w = b.index()
    s2 = b.m("FLOORED_MODULO", w, steps)
    r = b.m("FLOOR", b.div(w, steps))
    at2 = cell(s2)
    got2 = b.m("GREATER_THAN", at2, -0.5)
    names = [b.sample(data, n, b.m("MAXIMUM", at2, 0.0)) for n in ("basso", "medio", "alto")]
    e = b.mul(b.switch(r, names), got2)
    even = b.m("LESS_THAN", b.m("FLOORED_MODULO", b.add(s2, r), 2.0), 0.5)
    show = b.mul(even, b.m("GREATER_THAN", e, 0.05))
    rh = (1.0 - 2.0 * margin) / 3.0
    hh = b.mul(b.madd(e, 0.6, 0.25), rh)
    fx2 = b.add(margin / WEAVE_W + cw * 0.5, b.mul(s2, cw))
    fy2 = b.add(margin + rh * 0.5, b.mul(r, rh))
    x2, y2 = _place(b, fx2, fy2)
    weft = _instances(b, int(steps) * 3, b.xyz(x2, y2, 0.0),
                      b.xyz(b.mul(size, cw * WEAVE_W), b.mul(hh, b.mul(size, WEAVE_H)), 1.0),
                      _quad(b), b.colour_switch(b.add(r, 3.0), _inks(b)), 0.9,
                      b.mul(size, 0.002), b.arg("Materiale"), selection=show)
    # the playhead
    loop_f = b.div(b.sub(rel, b.mul(turn, loop)), loop)
    hx, hy = _place(b, b.add(margin / WEAVE_W, b.mul(loop_f, width_f)), 0.5)
    head = _instances(b, 1, b.xyz(hx, hy, 0.0),
                      b.xyz(b.mul(size, 0.003), b.mul(size, (1 - 2 * margin) * WEAVE_H), 1.0),
                      _quad(b), pen, b.mul(inside, 0.6), b.mul(size, 0.003), b.arg("Materiale"))
    _finish(b, warp, weft, head)
    return group


GROUP_MAKERS = {"fog": fog_group, "ribbon": ribbon_group, "weave": weave_group}


# --- Visualizzatore, Spettro, Fase -----------------------------------------------------------

METER_GROUPS = {"meter": "Doodle Music · Visualizzatore", "spectrum": "Doodle Music · Spettro",
                "scope": "Doodle Music · Fase"}
# Each is drawn on a plate of this size (the pixels of the web app), then scaled.
METER_PLATES = {"meter": (220.0, 40.0), "spectrum": (220.0, 70.0), "scope": (150.0, 120.0)}
METER_COLORS = {"meter": "#34C759", "spectrum": "#00C8B3", "scope": "#00C8B3"}  # green, mint


def plate_size(kind):
    """``(width, height)`` of a visualizer, times Dimensione."""
    if kind in METER_PLATES:
        w, h = METER_PLATES[kind]
        k = 1.0 / 120.0 if kind == "scope" else WEAVE_W / w
        return w * k, h * k
    return (1.0, 1.0) if kind == "sand" else (WEAVE_W, WEAVE_H)


_METER_INPUTS = [
    ("Geometry", "NodeSocketGeometry"),
    ("Dati", "NodeSocketObject", None),
    ("Inizio", "NodeSocketInt", 1, -1048574, 1048574, "Il frame dove parte la composizione"),
    ("Dimensione", "NodeSocketFloat", 2.0, 0.01, 1000.0),
    ("Colore", "NodeSocketColor", srgb("#34C759")),
    ("Forte", "NodeSocketColor", srgb(APP_COLORS["yellow"])),
    ("Troppo", "NodeSocketColor", srgb(APP_COLORS["red"])),
    ("Penna", "NodeSocketColor", srgb("#f1ece1")),
    ("Materiale", "NodeSocketMaterial", None),
]


class _Plate:
    """The plate of a visualizer in the pixels of the web app: x right, y down."""

    def __init__(self, b, kind):
        self.b, (self.w, self.h) = b, METER_PLATES[kind]
        self.scale = plate_size(kind)[0] / self.w
        self.parts = []

    def at(self, x, y):
        b = self.b
        return b.xyz(b.sub(x, self.w / 2), b.sub(self.h / 2, y), 0.0)

    def boxes(self, count, x, y, w, h, colour, alpha, z=0.3, mesh=None):
        """``count`` boxes with their centre at ``(x, y)``: fields of the index."""
        b = self.b
        self.parts.append(_instances(b, count, self.at(x, y), b.xyz(w, h, 1.0),
                                     mesh or _quad(b), colour, alpha, z, b.arg("Materiale")))

    def line(self, x0, y0, x1, y1, width, alpha):
        b = self.b
        mesh = b.out(b.new("GeometryNodeTransform", _quad(b), None, None,
                           (0.0, 0.0, math.atan2(y0 - y1, x1 - x0)),
                           (math.hypot(x1 - x0, y1 - y0), width, 1.0)))
        self.boxes(1, (x0 + x1) / 2, (y0 + y1) / 2, 1.0, 1.0, b.arg("Penna"), alpha, 0.2, mesh)

    def label(self, text, x, y, size):
        b = self.b
        node = b.new("GeometryNodeStringToCurves")
        node.inputs["String"].default_value = text
        node.inputs["Size"].default_value = size
        for name, value in (("align_x", "CENTER"), ("align_y", "MIDDLE")):
            if hasattr(node, name):
                setattr(node, name, value)
            else:
                node.inputs[name.replace("_", " ").title()].default_value = value.title()
        curves = b.out(b.new("GeometryNodeRealizeInstances", node.outputs[0]))
        self.boxes(1, x, y, 1.0, 1.0, b.arg("Penna"), 0.7, 0.3,
                   b.store(b.out(b.new("GeometryNodeFillCurve", curves)), "gp2m_alfa", 1.0))

    def finish(self):
        b = self.b
        size = b.mul(b.arg("Dimensione"), self.scale)
        whole = b.out(b.new("GeometryNodeTransform", b.join(*self.parts), None, None, None,
                            b.xyz(size, size, size)))
        out = b.new("NodeGroupOutput")
        b.links.new(b.join(b.arg("Geometry"), whole), out.inputs["Geometry"])


def _level_colour(b, warm, hot):
    """Forte where ``warm``, Troppo where ``hot``, else Colore."""
    return b.colour_switch(b.add(warm, hot), [b.arg("Colore"), b.arg("Forte"), b.arg("Troppo")])


def meter_group():
    """Two bars, left and right, of thin ticks: 2 dB each, with the peak held for a second."""
    group, fresh = _fresh(METER_GROUPS["meter"])
    if not fresh:
        return group
    _interface(group, list(_METER_INPUTS))
    b = _Builder(group)
    plate = _Plate(b, "meter")
    data = _data_geometry(b)
    row, inside, _rel = _frame_of(b, data)
    ticks = vis_data.METER_TICKS
    i = b.index()
    k, side = b.m("FLOORED_MODULO", i, float(ticks)), b.m("FLOOR", b.div(i, float(ticks)))
    level = b.switch(side, [b.sample(data, n, row) for n in ("sinistra", "destra")])
    held = b.switch(side, [b.sample(data, n, row) for n in ("tieni_s", "tieni_d")])
    lit = b.mul(inside, b.m("MAXIMUM", b.m("LESS_THAN", k, level), b.m("COMPARE", k, held, 0.5)))

    def over(db):
        return b.m("GREATER_THAN", k, (db - vis_data.METER_LO) / vis_data.METER_STEP - 0.5)
    colour = b.out(b.new("GeometryNodeSwitch", b.m("GREATER_THAN", lit, 0.5), b.arg("Penna"),
                         _level_colour(b, over(-6.0), over(0.0)), input_type="RGBA"))
    pad, step = 10.0, (plate.w - 20.0) / ticks
    plate.boxes(2 * ticks, b.madd(k, step, pad + step / 2 - 1.0), b.madd(side, 9.0, 11.5),
                step - 2.0, 5.0, colour, b.madd(lit, 0.9, 0.1))
    for db in (-36, -18, -6, 0):
        plate.label(str(db).replace("-", "−"), pad + (db - vis_data.METER_LO)
                    / (vis_data.METER_HI - vis_data.METER_LO) * (plate.w - 2 * pad), 33.0, 9.0)
    plate.finish()
    return group


def spectrum_group():
    """The bands at the frame shown, from 40 Hz to 16 kHz, in lit segments with their peaks."""
    group, fresh = _fresh(METER_GROUPS["spectrum"])
    if not fresh:
        return group
    _interface(group, list(_METER_INPUTS) + [("Bande", "NodeSocketObject", None)])
    b = _Builder(group)
    plate = _Plate(b, "spectrum")
    row, inside, _rel = _frame_of(b, _data_geometry(b))
    bands = _data_geometry(b, "Bande")
    segs, count = 14, vis_data.SPEC_BANDS
    i = b.index()
    k, band = b.m("FLOORED_MODULO", i, float(segs)), b.m("FLOOR", b.div(i, float(segs)))
    at = b.add(b.mul(row, float(count)), band)
    on = b.m("ROUND", b.mul(b.sample(bands, "valore", at), float(segs)))
    peak = b.sub(b.m("ROUND", b.mul(b.sample(bands, "picco", at), float(segs))), 1.0)
    lit = b.mul(inside, b.m("MAXIMUM", b.m("LESS_THAN", k, b.sub(on, 0.5)),
                            b.m("COMPARE", k, peak, 0.5)))
    pad, top, bottom = 6.0, 6.0, plate.h - 14.0
    bw, sh = (plate.w - 2 * pad) / count, (bottom - top) / segs
    colour = _level_colour(b, b.m("GREATER_THAN", k, segs - 5.5), b.m("GREATER_THAN", k, segs - 2.5))
    plate.boxes(count * segs, b.madd(band, bw, pad + bw / 2 - 1.0),
                b.sub(bottom + 1.0 - sh / 2 - 0.25, b.mul(k, sh)), bw - 2.0, sh - 1.5,
                colour, b.madd(lit, 0.9, 0.1))
    for hz, text in ((100, "100"), (1000, "1k"), (10000, "10k")):
        plate.label(text, pad + math.log(hz / vis_data.SPEC_LO) / math.log(vis_data.SPEC_RATIO)
                    * (plate.w - 2 * pad), plate.h - 6.0, 9.5)
    plate.finish()
    return group


def scope_group():
    """The stereo image as the goniometer of a mixing desk, and under it the correlation: on
    the right mono, in the middle wide, on the left (red) it vanishes in mono."""
    group, fresh = _fresh(METER_GROUPS["scope"])
    if not fresh:
        return group
    _interface(group, list(_METER_INPUTS) + [
        ("Campioni", "NodeSocketObject", None),
        ("Punti", "NodeSocketInt", vis_data.SCOPE_DOTS, 1, 4096, "I punti di un frame")])
    b = _Builder(group)
    plate = _Plate(b, "scope")
    data = _data_geometry(b)
    row, inside, _rel = _frame_of(b, data)
    dots = _data_geometry(b, "Campioni")
    bar = 12.0
    cx, cy = plate.w / 2, (plate.h - bar) / 2
    r = cy - 6.0
    for x0, y0, x1, y1 in ((-r, r, r, -r), (r, r, -r, -r), (0.0, -r, 0.0, r)):
        plate.line(cx + x0, cy + y0, cx + x1, cy + y1, 0.7, 0.25)
    at = b.add(b.mul(row, b.arg("Punti")), b.index())
    plate.boxes(b.arg("Punti"), b.madd(b.sample(dots, "x", at), r, cx),
                b.sub(cy, b.mul(b.sample(dots, "y", at), r)), 1.5, 1.5, b.arg("Colore"),
                b.mul(inside, 0.75), 0.4)
    y, wide = plate.h - bar / 2, plate.w - 20.0
    plate.boxes(1, cx, y, wide, 3.0, b.arg("Penna"), 0.18, 0.2)
    corr = b.sample(data, "correlazione", row)
    colour = _level_colour(b, b.m("LESS_THAN", corr, 0.3), b.m("LESS_THAN", corr, 0.0))
    plate.boxes(1, b.madd(b.mul(corr, inside), wide / 2, cx), y, 3.5, 3.5, colour,
                b.madd(inside, 0.7, 0.3), 0.5, _quad_disc(b))
    plate.finish()
    return group


METER_MAKERS = {"meter": meter_group, "spectrum": spectrum_group, "scope": scope_group}
TITLES = {"sand": "Sabbia", "weave": "Trama", "meter": "Visualizzatore", "spectrum": "Spettro",
          "scope": "Fase"}


# --- Materials -------------------------------------------------------------------------------

def material(name, ground=False):
    """Flat ink: the colour of ``gp2m_colore`` (or the object's ``gp2m_sfondo`` for the
    ground), clear by ``gp2m_alfa`` × ``gp2m_peso``, glowing by the object's ``gp2m_luce``,
    under the film grain of the object's ``gp2m_grana``."""
    mat = bpy.data.materials.get(name)
    if mat is not None and mat.get("gp2m_version") == GROUP_VERSION:
        return mat
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat["gp2m_version"] = GROUP_VERSION
    if mat.node_tree is None:
        mat.use_nodes = True
    for attr, value in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND"),
                        ("use_backface_culling", False)):
        try:
            setattr(mat, attr, value)
        except (AttributeError, TypeError):
            pass
    nt = mat.node_tree
    nt.nodes.clear()
    n, link = nt.nodes, nt.links.new

    def attr(name, kind="GEOMETRY", x=-900, y=0):
        node = n.new("ShaderNodeAttribute")
        node.attribute_type, node.attribute_name = kind, name
        node.location = (x, y)
        return node

    colour = attr("gp2m_sfondo", "OBJECT", y=200) if ground else attr("gp2m_colore", y=200)
    grain = attr("gp2m_grana", "OBJECT", y=-100)
    glow = attr("gp2m_luce", "OBJECT", y=-300)
    coord = n.new("ShaderNodeTexCoord")
    coord.location = (-1100, -500)
    noise = n.new("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    noise.location = (-900, -500)
    noise.inputs["Scale"].default_value = 140.0
    noise.inputs["Detail"].default_value = 0.0
    link(coord.outputs["Object"], noise.inputs["Vector"])
    curve = noise.inputs["W"].driver_add("default_value")
    curve.driver.type = "SCRIPTED"
    curve.driver.expression = "frame * 0.37"  # the grain moves every frame, as film
    amount = n.new("ShaderNodeMath")
    amount.operation = "MULTIPLY"
    amount.inputs[1].default_value = 0.55
    amount.location = (-700, -100)
    link(grain.outputs["Fac"], amount.inputs[0])
    mix = n.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "OVERLAY"
    mix.location = (-500, 100)
    link(amount.outputs[0], mix.inputs["Factor"])
    link(colour.outputs["Color"], mix.inputs[6])
    link(noise.outputs["Color"], mix.inputs[7])
    strength = n.new("ShaderNodeMath")
    strength.operation = "MULTIPLY_ADD"
    strength.inputs[1].default_value = 2.0
    strength.inputs[2].default_value = 1.0
    strength.location = (-500, -300)
    link(glow.outputs["Fac"], strength.inputs[0])
    emit = n.new("ShaderNodeEmission")
    emit.location = (-250, 100)
    link(mix.outputs[2], emit.inputs["Color"])
    link(strength.outputs[0], emit.inputs["Strength"])
    clear = n.new("ShaderNodeBsdfTransparent")
    clear.location = (-250, -100)
    mix_shader = n.new("ShaderNodeMixShader")
    mix_shader.location = (0, 0)
    if ground:
        mix_shader.inputs["Fac"].default_value = 1.0
    else:
        alpha = attr("gp2m_alfa", y=400)
        weight = attr("gp2m_peso", y=550)
        a2 = n.new("ShaderNodeMath")
        a2.operation = "MULTIPLY"
        a2.location = (-500, 450)
        link(alpha.outputs["Fac"], a2.inputs[0])
        link(weight.outputs["Fac"], a2.inputs[1])
        link(a2.outputs[0], mix_shader.inputs["Fac"])
    link(clear.outputs[0], mix_shader.inputs[1])
    link(emit.outputs[0], mix_shader.inputs[2])
    out = n.new("ShaderNodeOutputMaterial")
    out.location = (220, 0)
    link(mix_shader.outputs[0], out.inputs["Surface"])
    return mat


# --- The objects -----------------------------------------------------------------------------

def _plane(name, w, h):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)],
                     [], [(0, 1, 2, 3)])
    return mesh


def ensure_object(node, comp):
    """The object that shows ``node`` (made next to the composition, standing up, facing the
    front view)."""
    obj = node.target
    w, h = plate_size(node.kind)
    size = float(node.size)
    if obj is None or obj.name not in bpy.data.objects or obj.type != "MESH":
        title = TITLES.get(node.kind, "Sabbia")
        name = f"{title} · {node.label}" if node.label else title
        obj = bpy.data.objects.new(name, _plane(name, w * size, h * size))
        collections = list(comp.users_collection) or [bpy.context.scene.collection]
        collections[0].objects.link(obj)
        obj.location = comp.location + Vector((size * w * 0.5 + 1.0, 0.0, 0.0))
        obj.rotation_euler = (math.pi / 2, 0.0, 0.0)
        obj["gp2m_plate"] = [round(w * size, 5), round(h * size, 5)]
        node.target = obj
    _plate(obj, node)
    return obj


def _holds(mesh, rows, count):
    if len(mesh.vertices) != count:
        return False
    now = np.empty(count, np.float32)
    for key, values in rows.items():
        attr = mesh.attributes.get(key)
        if attr is None or attr.data_type != "FLOAT" or len(attr.data) != count:
            return False
        attr.data.foreach_get("value", now)
        if not np.array_equal(now, np.asarray(values, np.float32)):
            return False
    return True


def data_object(owner, suffix, rows):
    """The data mesh ``rows`` (``{name: array}``, all the same length): one vertex per row.
    Its object is not in the scene: the modifier reads it. Left alone when it already holds
    these rows (a new mesh throws away the frames of the simulation already computed)."""
    name = f"{owner.name} · {suffix}"
    count = max([len(v) for v in rows.values()], default=0)
    obj = bpy.data.objects.get(name)
    if obj is not None and obj.type == "MESH" and _holds(obj.data, rows, count):
        return obj
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(count)
    co = np.zeros(3 * count, np.float32)
    co[0::3] = np.arange(count) * 0.01
    mesh.vertices.foreach_set("co", co)
    for key, values in rows.items():
        attr = mesh.attributes.new(key, "FLOAT", "POINT")
        attr.data.foreach_set("value", np.asarray(values, np.float32))
    if obj is None or obj.type != "MESH":
        obj = bpy.data.objects.new(name, mesh)
    else:
        old = obj.data
        obj.data = mesh
        if old.users == 0:
            bpy.data.meshes.remove(old)
    mesh.update()
    return obj


def _ident(group, name):
    return next(i.identifier for i in group.interface.items_tree
                if getattr(i, "in_out", "") == "INPUT" and i.name == name)


def set_inputs(mod, values):
    """Inputs of a Geometry Nodes modifier by their names (in Blender 5.3 they are
    ``mod.properties.inputs.<identifier>.value``, before that ``mod[identifier]``)."""
    group = mod.node_group
    table = getattr(getattr(mod, "properties", None), "inputs", None)
    for name, value in values.items():
        try:
            ident = _ident(group, name)
        except StopIteration:
            continue
        if table is not None and hasattr(table, ident):
            getattr(table, ident).value = value
        else:
            mod[ident] = value


def get_input(mod, name):
    ident = _ident(mod.node_group, name)
    table = getattr(getattr(mod, "properties", None), "inputs", None)
    return getattr(table, ident).value if table is not None and hasattr(table, ident) \
        else mod[ident]


def _modifier(obj, name, group):
    mod = obj.modifiers.get(name)
    if mod is None or mod.type != "NODES":
        mod = obj.modifiers.new(name, "NODES")
    if mod.node_group != group:
        mod.node_group = group
    return mod


def _plate(obj, node):
    w, h = plate_size(node.kind)
    size = float(node.size)
    want = [round(w * size, 5), round(h * size, 5)]
    if [round(v, 5) for v in obj.get("gp2m_plate", ())] != want:  # a new size, or Sabbia > Trama
        old = obj.data
        obj.data = _plane(obj.name, *want)
        obj["gp2m_plate"] = want
        if old is not None and old.users == 0:
            bpy.data.meshes.remove(old)
    ground = material("Doodle Music · Fondo", ground=True)
    if ground.name not in [m.name for m in obj.data.materials if m]:
        obj.data.materials.append(ground)


def apply_settings(node):
    """The settings of ``node`` on its object, with what the last render wrote (no new render)."""
    obj = node.target
    if obj is None or obj.name not in bpy.data.objects or obj.type != "MESH":
        return
    _plate(obj, node)
    data = [bpy.data.objects.get(n) for n in str(obj.get("gp2m_dati", "")).split(",") if n]
    start, fps = int(obj.get("gp2m_inizio", 1)), float(obj.get("gp2m_fps", 24.0))
    if node.kind == "sand":
        obj["gp2m_sfondo"] = srgb(SAND_BG.get(node.sand_bg, SAND_BG["black"]))[:3]
        obj["gp2m_luce"] = float(node.glow)
        obj["gp2m_grana"] = 0.0
        group, ink = sand_group(), material("Doodle Music · Sabbia")
        colours = node.sand_colours(len(data))
        keep = set()
        for i, source in enumerate(data):
            if source is None:
                continue
            mod = _modifier(obj, f"Sabbia {i + 1}", group)
            set_inputs(mod, {"Dati": source, "Inizio": start, "Materiale": ink,
                             "Agitazione": float(node.shake), "Zoom": float(node.zoom),
                             "Granelli": int(grains_of(node.grains, len(data))),
                             "Dimensione": float(node.size),
                             "Colore": srgb(colours[i]), "Seme": i * 17})
            keep.add(mod.name)
        for mod in [m for m in obj.modifiers if m.name.startswith("Sabbia ") and m.name not in keep]:
            obj.modifiers.remove(mod)
    elif node.kind in METER_MAKERS:
        ground = node.meter_colour("bg")
        dark = sum(srgb(ground)[:3]) < 0.6
        obj["gp2m_sfondo"] = srgb(ground)[:3]
        obj["gp2m_luce"] = obj["gp2m_grana"] = 0.0
        if data and data[0] is not None:
            mod = _modifier(obj, TITLES[node.kind], METER_MAKERS[node.kind]())
            more = data[1] if len(data) > 1 else None
            set_inputs(mod, {"Dati": data[0], "Bande": more, "Campioni": more,
                             "Punti": int(obj.get("gp2m_punti", vis_data.SCOPE_DOTS)),
                             "Inizio": start, "Dimensione": float(node.size),
                             "Colore": srgb(node.meter_colour("bar")),
                             "Forte": srgb(node.meter_colour("warm")),
                             "Troppo": srgb(node.meter_colour("hot")),
                             "Penna": srgb("#f1ece1" if dark else "#1d1b18"),
                             "Materiale": material("Doodle Music · Trama")})
    else:
        ground, pen = WEAVE_BG.get(node.weave_bg, WEAVE_BG["paper"])
        obj["gp2m_sfondo"] = srgb(ground)[:3]
        obj["gp2m_luce"] = 0.0
        obj["gp2m_grana"] = float(node.grain)
        if data and data[0] is not None:
            mod = _modifier(obj, "Trama", GROUP_MAKERS.get(node.style, fog_group)())
            set_inputs(mod, {"Dati": data[0], "Percorso": data[1] if len(data) > 1 else None,
                             "Inizio": start, "FPS": fps, "Giro": int(obj.get("gp2m_giro", 96)),
                             "Dimensione": float(node.size), "Penna": srgb(pen),
                             "Materiale": material("Doodle Music · Trama")})
    obj.update_tag()


def grains_of(grains, groups):
    """Grains of one sand: 12000 in all (times Granelli), shared by the sands."""
    return round(12000 * min(max(float(grains), 0.25), 2.0) / max(1, groups))


_shown = {}  # node id -> (its object, the meshes it reads), as this session left them


def new_file():
    _shown.clear()


# --- After a render --------------------------------------------------------------------------

def _sand(src, layers, sample_rate, fps, count):
    from . import music_file
    notes = [n for n in src.notes if n.layer in set(layers)]
    # ``clamp(rms * 7, 0, 1)`` of the web app.
    loud = np.minimum(7.0 * pilot_data.loudness(src.mono(layers), sample_rate, fps, count), 1.0)
    return vis_data.sand_frames(notes, loud, fps, count, music_file.is_drum)


def _weave(src, layers, sample_rate, fps, count):
    rows = vis_data.weave_frames(src.mono(layers), sample_rate, fps, count)
    path = vis_data.ribbon_path(rows)
    return rows, {"x": path[:, 0], "y": path[:, 1], "guida": path[:, 2], "spessore": path[:, 3]}


def _stereo(src, layers):
    audio = np.zeros((max((len(src.sounds[name]) for name in layers), default=0), 2), np.float32)
    for name in layers:
        sound = np.asarray(src.sounds[name], np.float32)
        audio[:len(sound)] += sound if sound.ndim == 2 else sound[:, None]
    return audio


def _meter(kind, src, layers, sample_rate, fps, count):
    """``(rows of every frame, rows of every band or dot or None, peak or dots)``."""
    if kind == "meter":
        rows, peak = vis_data.meter_frames(_stereo(src, layers), sample_rate, fps, count)
        return rows, None, peak
    if kind == "spectrum":
        return {"frame": np.arange(count)}, vis_data.spectrum_frames(
            src.mono(layers), sample_rate, fps, count), 0
    return vis_data.scope_frames(_stereo(src, layers), sample_rate, fps, count)


def inputs_of(node, desk, tracks, names):
    """The layers heard by each input wire of ``node``: ``[[layer name]]`` (one sand each)."""
    from . import node_tree
    groups = []
    for link in node.id_data.links:
        if link.to_node != node or link.is_muted or link.from_node.mute:
            continue
        a = link.from_node
        if a.bl_idname in (node_tree.TRACK, node_tree.FILE, *node_tree.SOURCES):
            ids = [a.web_id]
        else:
            ids = list(desk_graph.routes(desk, tracks, target=a.web_id))
        layers = [names[t] for t in ids if t in names]
        if layers:
            groups.append(sorted(set(layers)))
    return groups


def follow(obj, scene, result, src=None):
    """Every Sabbia and Trama of the composition hears this render and draws it."""
    from . import engine, music_file, node_tree
    tree = node_tree.tree_of(obj.data)
    if tree is None or result is None or scene is None:
        return []
    nodes = [n for n in tree.nodes if n.bl_idname == node_tree.VIS and not n.mute]
    if not nodes:
        return []
    src = src or music_file.sources(obj, result, tree)
    sounds, names, desk, tracks = src.sounds, src.names, src.desk, src.tracks
    fps = scene.render.fps / scene.render.fps_base
    start = engine.composition_start_frame(obj, scene)
    made = []
    for node in nodes:
        groups = inputs_of(node, desk, tracks, names)
        if not groups or any(name not in sounds for g in groups for name in g):
            continue
        length = max(len(sounds[name]) for g in groups for name in g)
        seconds = max(length / result.sample_rate, float(obj.gp2m.length))
        count = int(math.ceil(seconds * fps))
        target = ensure_object(node, obj)
        if node.kind == "sand":
            data = []
            for i, layers in enumerate(groups[:8]):
                rows = music_file.remember(
                    src.key(layers, "sand", fps, count),
                    partial(_sand, src, layers, result.sample_rate, fps, count))
                data.append(data_object(target, f"dati {i + 1}", rows))
        elif node.kind in METER_MAKERS:
            layers = sorted({name for g in groups for name in g})
            rows, more, number = music_file.remember(
                src.key(layers, node.kind, fps, count),
                partial(_meter, node.kind, src, layers, result.sample_rate, fps, count))
            data = [data_object(target, "dati", rows)]
            if more is not None:
                data.append(data_object(target, "punti", more))
            target["gp2m_picco" if node.kind == "meter" else "gp2m_punti"] = number
        else:
            layers = sorted({name for g in groups for name in g})
            rows, ribbon = music_file.remember(
                src.key(layers, "weave", fps, count),
                partial(_weave, src, layers, result.sample_rate, fps, count))
            data = [data_object(target, "dati", rows), data_object(target, "nastro", ribbon)]
        shown = {"gp2m_dati": ",".join(d.name for d in data), "gp2m_inizio": int(start),
                 "gp2m_fps": float(fps),
                 "gp2m_giro": max(1, int(round(float(obj.gp2m.length) * fps)))}
        same = (_shown.get(node.web_id) == (target.name, [d.data.name for d in data])
                and all(target.get(key) == value for key, value in shown.items()))
        if not same:  # else the picture is the one of this sound: its simulation goes on
            for key, value in shown.items():
                target[key] = value
            apply_settings(node)
            _shown[node.web_id] = (target.name, [d.data.name for d in data])
        made.append(target)
    return made
