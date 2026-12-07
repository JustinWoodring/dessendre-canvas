#!/usr/bin/env python3
"""Regenerate the walkthrough's original kinetic Wayfinder GLB (standard library only)."""
import json
import math
import struct
from pathlib import Path


class Glb:
    def __init__(self):
        self.data = bytearray()
        self.root = {"asset": {"version": "2.0", "generator": Path(__file__).name},
                     "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [], "meshes": [],
                     "materials": [], "accessors": [], "bufferViews": []}

    def append(self, key, value):
        items = self.root[key]
        items.append(value)
        return len(items) - 1

    def accessor(self, values, width, index=False):
        rows = list(values)
        self.data.extend(bytes(-len(self.data) % 4))
        start = len(self.data)
        codec = struct.Struct("<" + ("H" if index else "f") * width)
        for row in rows:
            self.data.extend(codec.pack(*row))
        view = self.append("bufferViews", {"buffer": 0, "byteOffset": start,
                                           "byteLength": len(self.data) - start})
        return self.append("accessors", {"bufferView": view, "count": len(rows),
                                         "type": {1: "SCALAR", 3: "VEC3", 4: "VEC4"}[width],
                                         "componentType": 5123 if index else 5126,
                                         "min": list(map(min, zip(*rows))),
                                         "max": list(map(max, zip(*rows)))})

    def material(self, name, rgb, roughness, metallic, glow=0):
        linear = [(v / 255 / 12.92 if v <= 10 else ((v / 255 + .055) / 1.055) ** 2.4)
                  for v in bytes.fromhex(rgb)]
        return self.append("materials", {"name": name, "pbrMetallicRoughness": {
            "baseColorFactor": [*linear, 1], "metallicFactor": metallic, "roughnessFactor": roughness},
            "emissiveFactor": [v * glow for v in linear]})

    def mesh(self, name, surfaces):
        primitives = []
        for surface, material in surfaces:
            primitives.append({"attributes": {"POSITION": self.accessor(surface.points, 3),
                                               "NORMAL": self.accessor(surface.normals, 3)},
                               "indices": self.accessor(surface.indices, 1, index=True),
                               "material": material})
        return self.append("nodes", {"name": name, "mesh": self.append("meshes", {
            "name": name, "primitives": primitives})})

    def write(self, path):
        self.data.extend(bytes(-len(self.data) % 4))
        self.root["buffers"] = [{"byteLength": len(self.data)}]
        layout = json.dumps(self.root, separators=(",", ":")).encode()
        layout += b" " * (-len(layout) % 4)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as file:
            file.write(struct.pack("<4sII", b"glTF", 2, 28 + len(layout) + len(self.data)))
            file.write(struct.pack("<I4s", len(layout), b"JSON"))
            file.write(layout)
            file.write(struct.pack("<I4s", len(self.data), b"BIN\0"))
            file.write(self.data)


def subtract(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y * w - z * v, z * u - x * w, x * v - y * u


def unit(v):
    return tuple(x / math.hypot(*v) for x in v)


class Surface:
    def __init__(self):
        self.points, self.normals, self.indices = [], [], []

    def face(self, points, normals=None):
        if normals is None:
            a, b, c = points[:3]
            normals = [unit(cross(subtract(b, a), subtract(c, a)))] * len(points)
        start = len(self.points)
        self.points.extend(points)
        self.normals.extend(normals)
        self.indices.extend((i,) for j in range(1, len(points) - 1)
                            for i in (start, start + j, start + j + 1))


def band(outer, inner, depth, bevel, segments=64):
    """An octagonal ring cross-section swept around the local z axis."""
    h = depth / 2
    profile = [(outer, -h + bevel), (outer, h - bevel), (outer - bevel, h), (inner + bevel, h),
               (inner, h - bevel), (inner, -h + bevel), (inner + bevel, -h), (outer - bevel, -h)]
    surface = Surface()
    for i, (r, z) in enumerate(profile):
        s, w = profile[(i + 1) % len(profile)]
        radial, front = unit((w - z, r - s))
        for j in range(segments):
            a, b = math.tau * j / segments, math.tau * (j + 1) / segments
            c, d, e, f = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
            surface.face([(r * c, r * d, z), (r * e, r * f, z), (s * e, s * f, w), (s * c, s * d, w)],
                         [(radial * c, radial * d, front), (radial * e, radial * f, front),
                          (radial * e, radial * f, front), (radial * c, radial * d, front)])
    return surface


def engraved_ticks(surface, radius, depth, count):
    for i in range(count):
        a = i * math.tau / count
        c, s = math.cos(a), math.sin(a)
        width = .013 if i % 4 == 0 else .006
        reach = .064 if i % 4 == 0 else .031
        for z in (depth / 2 + .001, -depth / 2 - .001):
            points = [(c * r - s * t, s * r + c * t, z)
                      for r, t in ((radius, -width), (radius, width), (radius - reach, width),
                                   (radius - reach, -width))]
            surface.face(points if z > 0 else points[::-1])


def compass(long, short, inside, height):
    light, shadow = Surface(), Surface()
    outline = [(short, 0, 0), (inside, inside, 0), (0, long, 0), (-inside, inside, 0),
               (-short, 0, 0), (-inside, -inside, 0), (0, -long * .69, 0), (inside, -inside, 0)]
    for i, p in enumerate(outline):
        q = outline[(i + 1) % len(outline)]
        (shadow if i % 2 else light).face([(0, 0, height), p, q])
        (light if i % 2 else shadow).face([(0, 0, -height), q, p])
    return light, shadow


def turn(axis, angle):
    return [*(math.sin(angle / 2) * value for value in axis), math.cos(angle / 2)]


def main():
    glb = Glb()
    bronze = glb.material("Satin bronze", "BB794A", .32, .44, .14)
    pale = glb.material("Ivory enamel", "FFE8B1", .46, .08, .28)
    jade = glb.material("Verdigris enamel", "318378", .32, .26, .17)
    coral = glb.material("Vermilion pointer", "ED7045", .38, .12, .20)
    dark = glb.material("Burnished copper", "A64936", .45, .22, .14)
    x, y, z = (1, 0, 0), (0, 1, 0), (0, 0, 1)

    root = glb.append("nodes", {"name": "Wayfinder", "rotation": turn(y, -.20)})
    fixed = glb.mesh("Graduated horizon", [(band(1.05, .89, .14, .026), bronze),
                                           (band(1.07, 1.035, .045, .009), jade)])
    ticks = Surface()
    engraved_ticks(ticks, 1.017, .14, 32)
    graduations = glb.mesh("Ivory graduations", [(ticks, pale)])
    glb.root["nodes"][fixed]["children"] = [graduations]
    glb.root["nodes"][fixed]["rotation"] = turn(x, .24)

    outer = glb.mesh("Rolling gimbal", [(band(.815, .713, .112, .021), jade)])
    inner_ticks = Surface()
    engraved_ticks(inner_ticks, .61, .102, 16)
    inner = glb.mesh("Pitch ring", [(band(.65, .525, .102, .02), pale), (inner_ticks, bronze)])
    lit, shade = compass(.48, .34, .089, .14)
    pointer = glb.mesh("Compass rose", [(lit, coral), (shade, dark)])
    glb.root["nodes"][root]["children"] = [fixed, outer]
    glb.root["nodes"][outer]["children"] = [inner]
    glb.root["nodes"][inner]["children"] = [pointer]

    # Stagger the initial angles so each ring reads clearly with reduced motion enabled.
    axes = [(outer, y, 1.02, 1), (inner, x, -.77, -1), (pointer, z, -.34, 1)]
    times = glb.accessor([(i * 1.25,) for i in range(9)], 1)
    clip = {"name": "Ten-second cycle", "channels": [], "samplers": []}
    for node, axis, start, direction in axes:
        glb.root["nodes"][node]["rotation"] = turn(axis, start)
        track = glb.accessor([turn(axis, start + direction * math.tau * i / 8) for i in range(9)], 4)
        clip["channels"].append({"sampler": len(clip["samplers"]),
                                 "target": {"node": node, "path": "rotation"}})
        clip["samplers"].append({"input": times, "output": track, "interpolation": "LINEAR"})
    glb.root["animations"] = [clip]
    glb.write(Path(__file__).resolve().parents[1] / "assets/walkthrough/wayfinder.glb")


if __name__ == "__main__":
    main()
