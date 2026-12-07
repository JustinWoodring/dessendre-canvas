"""Compile opaque, rigid glTF 2.0 models to Canvas's compact mesh/pose format."""
from bisect import bisect_right
import json
import math
import struct

HZ = 60
IDENTITY = (1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0)
CHANNELS = {"translation": (0, (0, 0, 0)), "rotation": (1, (0, 0, 0, 1)), "scale": (2, (1, 1, 1))}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def vector(v, n):
    check(isinstance(v, (list, tuple)) and len(v) == n and
          all(type(x) in (float, int) and abs(x) <= 10000 for x in v), "invalid numeric glTF vector")
    return v


def index(values, i):
    check(type(i) is int and 0 <= i < len(values), "glTF index out of bounds")
    return values[i]


def normalize(q):
    length = math.hypot(*q)
    check(length > 1e-8, "zero-length glTF rotation")
    return tuple(x / length for x in q)


def rotation(a, b, t):
    dot = sum(x * y for x, y in zip(a, b))
    if dot < 0:
        b, dot = tuple(-x for x in b), -dot
    if dot > .9995:
        return normalize(tuple(x + t * (y - x) for x, y in zip(a, b)))
    angle = math.acos(dot)
    scale = math.sin(angle)
    u, v = math.sin((1 - t) * angle) / scale, math.sin(t * angle) / scale
    return tuple(u * x + v * y for x, y in zip(a, b))


def transform(t, q, s):
    x, y, z, w = q
    a, b, c = s
    return ((1-2*(y*y+z*z))*a, 2*(x*y+z*w)*a, 2*(x*z-y*w)*a,
            2*(x*y-z*w)*b, (1-2*(x*x+z*z))*b, 2*(y*z+x*w)*b,
            2*(x*z+y*w)*c, 2*(y*z-x*w)*c, (1-2*(x*x+y*y))*c, *t)


def apply(m, p, point=True):
    return tuple(sum(m[3*j+i]*p[j] for j in range(3)) + (m[9+i] if point else 0) for i in range(3))


def multiply(parent, local):
    return tuple(x for i in range(0, 12, 3) for x in apply(parent, local[i:i+3], i == 9))


class Model:
    def __init__(self, path):
        with path.open('rb') as stream:
            data = stream.read(8 * 1024**2 + 1)
        check(28 <= len(data) <= 8 * 1024**2 and struct.unpack_from('<4sII', data) ==
              (b'glTF', 2, len(data)), "expected a glTF 2.0 GLB of at most 8 MiB")
        size, kind = struct.unpack_from('<I4s', data, 12)
        end = 20 + size
        check(kind == b'JSON' and end + 8 <= len(data), "missing GLB JSON chunk")
        length, kind = struct.unpack_from('<I4s', data, end)
        check(kind == b'BIN\0' and end + 8 + length == len(data), "expected one embedded GLB buffer")
        self.root = json.loads(data[20:end])
        check(not self.root.get('images') and not self.root.get('textures'), "GLB textures are not supported")
        self.data = memoryview(data)[end+8:]
        buffers = self.root['buffers']
        check(len(buffers) == 1 and 'uri' not in buffers[0] and not self.root.get('extensionsRequired'),
              "GLB must be self-contained without required extensions")
        check(not self.root.get('skins'), "skinned GLB models are not supported")
        self.nodes = self.root['nodes']
        check(0 < len(self.nodes) <= 128, "expected 1–128 glTF nodes")
        self.order = []
        self.parents = {}
        self.base = {}
        self.geometry = {}
        self.tracks = {}
        self.vertices = 0
        scene = index(self.root['scenes'], self.root.get('scene', 0))
        for node in scene['nodes']:
            self.visit(node, None)
        check(self.geometry, "GLB scene has no mesh primitives")
        self.duration = 0
        clips = self.root.get('animations', [])
        if clips:
            self.load_clip(clips[0])

    def accessor(self, i, width, indices=False):
        a = index(self.root['accessors'], i)
        view = index(self.root['bufferViews'], a['bufferView'])
        check('sparse' not in a and not a.get('normalized') and view['buffer'] == 0,
              "unsupported glTF accessor")
        check(a['type'] == {1: 'SCALAR', 3: 'VEC3', 4: 'VEC4'}[width], "glTF accessor has wrong type")
        components = {5121: 'B', 5123: 'H', 5125: 'I'} if indices else {5126: 'f'}
        check(a['componentType'] in components, "glTF accessor has wrong component type")
        codec = struct.Struct('<' + components[a['componentType']] * width)
        offset = view.get('byteOffset', 0)
        start = a.get('byteOffset', 0)
        stride = view.get('byteStride', codec.size)
        count = a['count']
        check(0 < count <= 120000 and offset >= 0 and start >= 0 and stride >= codec.size and
              start + (count-1)*stride + codec.size <= view['byteLength'] <= len(self.data)-offset,
              "glTF accessor is outside the embedded buffer")
        return [codec.unpack_from(self.data, offset + start + k*stride) for k in range(count)]

    def visit(self, i, parent):
        node = index(self.nodes, i)
        check(i not in self.parents, "glTF scene must be a tree")
        check('matrix' not in node and 'skin' not in node and 'weights' not in node,
              "use glTF node translation, rotation and scale, without skins or morph targets")
        self.order.append(i)
        self.parents[i] = parent
        self.base[i] = [vector(node.get(name, default), len(default)) for name, (_, default) in CHANNELS.items()]
        self.base[i][1] = normalize(self.base[i][1])
        if 'mesh' in node:
            mesh = index(self.root['meshes'], node['mesh'])
            primitives = mesh['primitives']
            check(0 < len(primitives) <= 32, "expected 1–32 glTF primitives per mesh")
            self.geometry[i] = [self.primitive(p) for p in primitives]
        for child in node.get('children', []):
            self.visit(child, i)

    def primitive(self, p):
        check(p.get('mode', 4) == 4 and not p.get('targets') and not p.get('extensions'),
              "use ordinary triangle primitives without morph targets or compression")
        attrs = p['attributes']
        coords = self.accessor(attrs['POSITION'], 3)
        normals = self.accessor(attrs['NORMAL'], 3)
        check(len(coords) == len(normals), "POSITION and NORMAL counts differ")
        for v in coords + normals:
            vector(v, 3)
        indices = [i for (i,) in self.accessor(p['indices'], 1, True)] if 'indices' in p else range(len(coords))
        self.vertices += len(indices)
        check(self.vertices <= 120000 and len(indices) % 3 == 0, "GLB exceeds the 40,000-triangle limit or is not triangles")
        mat = index(self.root['materials'], p['material']) if 'material' in p else {}
        pbr = mat.get('pbrMetallicRoughness', {})
        check(mat.get('alphaMode', 'OPAQUE') == 'OPAQUE' and
              not any(k.endswith('Texture') for k in (*mat, *pbr)), "use opaque, untextured glTF materials")
        rgba = vector(pbr.get('baseColorFactor', (1, 1, 1, 1)), 4)
        emissive = vector(mat.get('emissiveFactor', (0, 0, 0)), 3)
        values = (*rgba[:3], pbr.get('roughnessFactor', 1), pbr.get('metallicFactor', 1), *emissive)
        check(all(type(v) in (int, float) and 0 <= v <= 1 for v in values), "glTF material factors must be in [0, 1]")
        blob = bytearray(struct.pack('<8fI', *values, len(indices)))
        point = struct.Struct('<6f')
        used = set()
        for i in indices:
            blob.extend(point.pack(*index(coords, i), *normals[i]))
            used.add(i)
        return blob, [coords[i] for i in used]

    def load_clip(self, clip):
        for ch in clip['channels']:
            target = ch['target']
            node, channel = target['node'], target['path']
            check(node in self.base and channel in CHANNELS, "animation must target scene node TRS")
            c, default = CHANNELS[channel]
            key = (node, c)
            sampler = index(clip['samplers'], ch['sampler'])
            check(key not in self.tracks and sampler.get('interpolation', 'LINEAR') == 'LINEAR',
                  "animation channels must be unique and use LINEAR interpolation")
            times = [t for (t,) in self.accessor(sampler['input'], 1)]
            keys = self.accessor(sampler['output'], len(default))
            check(len(times) == len(keys) <= 3600 and 0 <= times[0] <= times[-1] <= 30 and
                  all(a < b for a, b in zip(times, times[1:])), "invalid key times (maximum clip length is 30 seconds)")
            keys = [vector(v, len(default)) for v in keys]
            self.tracks[key] = times, [normalize(q) for q in keys] if c == 1 else keys
            self.duration = max(self.duration, times[-1])

    def pose(self, time):
        poses = {}
        for i in self.order:
            values = self.base[i].copy()
            if time is not None:
                for c in range(3):
                    track = self.tracks.get((i, c))
                    if track is None:
                        continue
                    times, keys = track
                    next_key = bisect_right(times, time)
                    if next_key == 0 or next_key == len(times):
                        values[c] = keys[0 if next_key == 0 else -1]
                    else:
                        j = next_key - 1
                        t = (time - times[j]) / (times[j+1] - times[j])
                        a, b = keys[j], keys[j+1]
                        values[c] = rotation(a, b, t) if c == 1 else tuple(x + t*(y-x) for x, y in zip(a, b))
            m = multiply(poses.get(self.parents[i], IDENTITY), transform(*values))
            check(all(abs(x) <= 1e6 for x in m), "glTF node transform exceeds supported bounds")
            poses[i] = m
        return poses

    def write(self, file):
        rest = self.pose(None)
        lo, hi = [math.inf]*3, [-math.inf]*3
        for node, primitives in self.geometry.items():
            for _, coords in primitives:
                for p in coords:
                    for i, value in enumerate(apply(rest[node], p)):
                        lo[i], hi[i] = min(lo[i], value), max(hi[i], value)
        extent = [b-a for a, b in zip(lo, hi)]
        check(max(extent) > 1e-6, "GLB mesh has zero size")
        # A planar asset keeps its local plane on the missing axis; other axes still fit the authored box.
        inv = [1/d if d > 1e-6 else 1/max(extent) for d in extent]
        fit = transform(tuple(-(a+b)*s*.5 for a,b,s in zip(lo,hi,inv)), (0,0,0,1), inv)
        count = math.ceil(self.duration*HZ) + 1
        frames = {i: bytearray() for i in self.geometry}
        frame = struct.Struct('<12f')
        for k in range(count):
            pose = self.pose(self.duration*k/(count-1)) if count > 1 else rest
            for i, samples in frames.items():
                samples.extend(frame.pack(*multiply(fit, pose[i])))
        file.write(struct.pack('<IIf', len(frames), count, self.duration))
        for node, samples in frames.items():
            primitives = self.geometry[node]
            file.write(struct.pack('<I', len(primitives)))
            file.write(samples)
            for geometry, _ in primitives:
                file.write(geometry)


def compile_model(source, target):
    try:
        model = Model(source)
        with target.open('wb') as file:
            model.write(file)
    except (KeyError, TypeError, OverflowError, struct.error, RecursionError, OSError, ValueError) as error:
        raise ValueError(f"{source.name}: {error}") from None
