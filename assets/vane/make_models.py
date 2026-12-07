#!/usr/bin/env python3
"""Regenerate the original Vane T1 meshes (Python standard library only)."""

import json
import math
from pathlib import Path
import struct

TAU = math.tau
HERE = Path(__file__).resolve().parent
FINISH = {
    "graphite": (0x263B40, 0.76, 0.10),
    "edge": (0x4B6267, 0.48, 0.20),
    "olive": (0x5C7470, 0.58, 0.14),
    "enamel": (0xAAB7A3, 0.53, 0.09),
    "nickel": (0xDBD9BA, 0.39, 0.30),
    "brass": (0xC8804A, 0.39, 0.27),
    "orange": (0xEF8247, 0.44, 0.13),
    "aqua": (0x67BCAF, 0.48, 0.11),
    "gasket": (0x131E23, 0.83, 0.02),
}


def cross(a, b):
    return a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]


def unit(v):
    length = math.sqrt(sum(x*x for x in v))
    return tuple(x / length for x in v)


class Surface:
    def __init__(self):
        self.positions = []
        self.normals = []
        self.indices = []

    def patch(self, points, normals=None):
        if normals is None:
            u = tuple(b - a for a, b in zip(points[0], points[1]))
            v = tuple(b - a for a, b in zip(points[0], points[2]))
            normals = [unit(cross(u, v))] * len(points)
        start = len(self.positions)
        self.positions.extend(points)
        self.normals.extend(normals)
        for i in range(2, len(points)):
            self.indices.extend((start, start + i - 1, start + i))


class Part:
    def __init__(self, name):
        self.name = name
        self.surfaces = {}

    def surface(self, finish):
        if finish not in self.surfaces:
            self.surfaces[finish] = Surface()
        return self.surfaces[finish]

    def prism(self, finish, points, low, high):
        """Extrude a counterclockwise x/y outline along the z axis."""
        shape = self.surface(finish)
        front = [(x, y, high) for x, y in points]
        back = [(x, y, low) for x, y in points]
        shape.patch(front)
        shape.patch(back[::-1])
        for i in range(len(points)):
            j = (i + 1) % len(points)
            shape.patch([back[i], back[j], front[j], front[i]])

    def block(self, finish, x, y, z, w, h, depth, chamfer=0.04):
        a, b, c, d = x-w/2, x+w/2, y-h/2, y+h/2
        q = chamfer
        self.prism(finish, [(a+q,c), (b-q,c), (b,c+q), (b,d-q), (b-q,d), (a+q,d), (a,d-q), (a,c+q)],
                   z-depth/2, z+depth/2)

    def lathe(self, finish, x, y, z, profile, *, steps=32, arc=TAU, phase=0, vertical=False):
        """Sweep a clockwise (radius, axial distance) closed contour; omit its axis edge."""
        shape = self.surface(finish)

        def basis(theta):
            return math.cos(theta), math.sin(theta)

        def point(theta, radius, axial):
            c, s = basis(theta)
            return (x + radius*c, y + axial, z - radius*s) if vertical else (x + radius*c, y + radius*s, z + axial)

        def normal(theta, dr, dz):
            c, s = basis(theta)
            return unit((dz*c, -dr, -dz*s) if vertical else (dz*c, dz*s, -dr))

        angles = [phase + arc*i/steps for i in range(steps+1)]
        for (a, b), (c, d) in zip(profile, profile[1:] + profile[:1]):
            if a == c == 0:
                continue
            for lo, hi in zip(angles, angles[1:]):
                nlo = normal(lo, c-a, d-b)
                nhi = normal(hi, c-a, d-b)
                if not a:
                    shape.patch([point(lo, a, b), point(hi, c, d), point(lo, c, d)], [nlo, nhi, nlo])
                elif not c:
                    shape.patch([point(lo, a, b), point(hi, a, b), point(lo, c, d)], [nlo, nhi, nlo])
                else:
                    shape.patch([point(lo, a, b), point(hi, a, b), point(hi, c, d), point(lo, c, d)],
                                [nlo, nhi, nhi, nlo])
        if arc != TAU:
            for end, winding in [(phase, 1), (phase + arc, -1)]:
                shape.patch([point(end, r, a) for r, a in profile[::winding]])

    def disk(self, finish, x, y, z, radius, depth, *, steps=24, vertical=False):
        self.lathe(finish, x, y, z, [(0,-depth/2), (radius,-depth/2), (radius,depth/2), (0,depth/2)],
                   steps=steps, vertical=vertical)


def cabinet():
    body = Part("T1 insulated chassis")
    # Cast skid and ribs: bounds are 3.20 × 2.48 × 1.44, centered at the origin.
    body.block("graphite", 0, -1.10, 0, 3.20, .28, 1.44, .10)
    body.block("edge", 0, -.925, 0, 3.06, .105, 1.40, .04)
    body.block("olive", 0, -.04, -.26, 3.00, 1.69, .87, .13)
    body.block("graphite", .57, -.03, .15, 1.88, 1.68, .30, .16)
    for x in [-1.27, -.47, 1.30]:
        body.block("gasket", x, -1.235, .38, .27, .01, .42, .002)
    # Powder-coated electronics and a set of finned air slots below the badge.
    body.block("edge", -.90, -.01, .24, 1.25, 1.63, .73, .13)
    body.block("enamel", -.91, -.06, .59, 1.10, 1.42, .16, .105)
    body.block("graphite", -.91, .06, .674, .85, .68, .022, .07)
    body.block("gasket", -.90, -.43, .679, .80, .24, .014, .055)
    for i in range(8):
        body.block("edge", -1.225 + i*.092, -.43, .693, .031, .135, .018, .006)
    for x in [-1.33, -.49]:
        for y in [-.65, .53]:
            body.disk("nickel", x, y, .677, .027, .025, steps=8)
    for i in range(3):
        body.disk("aqua" if i==0 else "edge", -1.17+i*.085, -.172, .695, .024, .022, steps=12)
    # Heat exchanger fins along the top and through the right-hand service grille.
    for i in range(10):
        body.block("edge", -.14 + i*.161, .861, -.36, .065, .21, .45, .018)
    for i in range(5):
        body.block("edge", 1.50, -.66+i*.225, -.22, .033, .095, .67, .012)
    for x, finish in [(-.96, "aqua"), (1.03, "orange")]:
        body.disk("gasket", x, .835, -.16, .275, .12, vertical=True)
        body.disk("brass", x, 1.012, -.16, .17, .34, vertical=True)
        body.disk(finish, x, 1.16, -.16, .217, .12, vertical=True)
        body.lathe("nickel", x, 1.209, -.16, [(.132, -.026), (.218, -.026), (.218,.031), (.132,.031)],
                   steps=24, vertical=True)
        body.disk("gasket", x, 1.196, -.16, .133, .01, vertical=True)
    # Fixed scroll: inboard depth visibly remains on the skid as the cartridge pulls out.
    body.disk("gasket", .57, -.03, .31, .814, .28, steps=40)
    body.lathe("edge", .57, -.03, .40, [(.687,-.14), (.832,-.14), (.866,.04), (.80,.11), (.735,.11), (.687,.045)], steps=40)
    body.lathe("nickel", .57, -.03, .48, [(.782,-.02), (.839,-.02), (.845,.031), (.8,.047), (.782,.039)], steps=40)
    for step in range(8):
        angle = step*TAU/8
        body.disk("nickel", .57 + .814*math.cos(angle), -.03 + .814*math.sin(angle), .536, .026, .033, steps=8)
    return body


def rotor():
    wheel = Part("Direct-drive backward-curved impeller")
    # Symmetric 1.32 × 1.32 × .42 bounds; the front faces +z.
    wheel.lathe("edge", 0, 0, 0, [(0,-.21),(.32,-.21),(.40,-.132),(.57,-.115),(.66,-.075),(.66,-.027),(0,-.027)], steps=40)
    wheel.lathe("nickel", 0, 0, 0, [(.58,-.029),(.647,-.029),(.66,.018),(.637,.05),(.60,.05)], steps=40)
    wheel.lathe("nickel", 0, 0, 0, [(0,-.10),(.20,-.10),(.22,-.045),(.192,.123),(.141,.196),(.107,.21),(0,.21)], steps=32)
    wheel.disk("gasket", 0, 0, .209, .082, .002, steps=8)
    for i in range(11):
        # A ruled metal vane has an airfoil-like plan and a shallower trailing tip.
        angle = TAU*i/11
        left = []
        right = []
        for j in range(7):
            t = j / 6
            radius = .181 + t*.45
            sweep = angle - .72*t + .25*t*t
            spread = .13 + .073*math.sin(math.pi*t) - .10*t
            left.append((math.cos(sweep)*radius, math.sin(sweep)*radius, .115-.055*t))
            right.append((math.cos(sweep+spread)*radius, math.sin(sweep+spread)*radius, .115-.055*t))

        def down(point):
            return point[0], point[1], -.034

        for j in range(6):
            a, b = left[j:j+2]
            c, d = right[j:j+2]
            wheel.surface("orange" if i%3 else "brass").patch([a,b,d,c])
            wheel.surface("brass").patch([down(a),down(b),b,a])
            wheel.surface("orange").patch([down(d),down(c),c,d])
        wheel.surface("orange").patch([down(b),down(d),d,b])
    return wheel


def guard():
    ring = Part("Removable instrumented guard ring")
    # Symmetric 1.66 × 1.66 × .18; the open centre makes rotor movement visible.
    ring.lathe("olive", 0, 0, 0, [(.714,-.09),(.803,-.09),(.832,-.051),(.832,.045),(.800,.07),(.723,.07),(.707,.025)], steps=40)
    for i in range(4):
        ring.lathe("nickel", 0, 0, 0, [(.762,.069),(.786,.069),(.788,.08),(.762,.08)],
                   steps=9, arc=TAU*.208, phase=i*TAU/4 + .135)
    for i in range(8):
        angle = i*TAU/8 + TAU/16
        ring.disk("gasket", .775*math.cos(angle), .775*math.sin(angle), .082, .025, .016, steps=8)
    for i in range(3):
        angle = (.142 + .046*i)*TAU
        ring.lathe("aqua" if i==0 else "orange", 0, 0, 0, [(.717,.040),(.749,.040),(.752,.077),(.72,.077)],
                   steps=2, arc=.085, phase=angle)
    return ring


def write_model(part, filename, transforms=()):
    blob = bytearray()
    views, accessors, materials, primitives = [], [], [], []

    def accessor(rows, code, kind, component, target=None):
        blob.extend(b"\0" * (-len(blob) % 4))
        start = len(blob)
        row = struct.Struct("<" + code)
        encoded = b"".join(row.pack(*values) for values in rows)
        blob.extend(encoded)
        view = {"buffer": 0, "byteOffset": start, "byteLength": len(blob)-start}
        if target is not None:
            view["target"] = target
        views.append(view)
        columns = list(zip(*row.iter_unpack(encoded)))
        accessors.append({"bufferView": len(views)-1, "componentType": component, "type": kind,
                          "count": len(rows), "min": [min(c) for c in columns], "max": [max(c) for c in columns]})
        return len(accessors)-1

    for name, mesh in part.surfaces.items():
        rgb, roughness, metallic = FINISH[name]
        def linear(value):
            value /= 255
            return ((value + .055) / 1.055)**2.4 if value > .04045 else value / 12.92
        color = [linear((rgb >> shift) & 255) for shift in (16, 8, 0)] + [1]
        materials.append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": color,
                          "roughnessFactor": roughness, "metallicFactor": metallic}})
        primitives.append({"material": len(materials)-1, "indices": accessor([(i,) for i in mesh.indices], "H", "SCALAR", 5123, 34963),
                           "attributes": {"POSITION": accessor(mesh.positions, "fff", "VEC3", 5126, 34962),
                                          "NORMAL": accessor(mesh.normals, "fff", "VEC3", 5126, 34962)}})
    doc = {"asset": {"version": "2.0", "generator": "Vane T1 / parametric studio model"}, "scene": 0,
           "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": part.name}],
           "meshes": [{"primitives": primitives}], "materials": materials, "bufferViews": views, "accessors": accessors}
    if transforms:
        channels, samplers = [], []
        for name, times, poses in transforms:
            channels.append({"sampler": len(samplers), "target": {"node": 0, "path": name}})
            samplers.append({"input": accessor([(t,) for t in times], "f", "SCALAR", 5126),
                             "output": accessor(poses, "ffff" if name == "rotation" else "fff",
                                                "VEC4" if name == "rotation" else "VEC3", 5126),
                             "interpolation": "LINEAR"})
        doc["animations"] = [{"name": "Operating cycle", "channels": channels, "samplers": samplers}]
    blob.extend(b"\0" * (-len(blob) % 4))
    doc["buffers"] = [{"byteLength": len(blob)}]
    metadata = json.dumps(doc, separators=(",", ":")).encode()
    metadata += b" " * (-len(metadata) % 4)
    (HERE / filename).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(metadata) + len(blob))
                                  + struct.pack("<I4s", len(metadata), b"JSON") + metadata
                                  + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


if __name__ == "__main__":
    write_model(cabinet(), "t1-chassis.glb")
    write_model(guard(), "t1-guard.glb")
    # Quaternion keys break the revolution into quarter-turns. A one-turn seam has the same pose.
    write_model(rotor(), "t1-impeller.glb", [
        ("rotation", [0, .63, 1.26, 1.89, 2.52], [(0, 0, math.sin(i*TAU/8), math.cos(i*TAU/8)) for i in range(5)]),
    ])
