#!/usr/bin/env python3
"""Generate the three walkthrough exhibit loops (standard library only)."""
import math
from pathlib import Path

from make_walkthrough_asset import Glb, Surface, band, turn, unit


def block(width, height, depth, y=0):
    x, z = width / 2, depth / 2
    lo, hi = y, y + height
    shape = Surface()
    shape.face([(-x, lo, z), (x, lo, z), (x, hi, z), (-x, hi, z)])
    shape.face([(x, lo, -z), (-x, lo, -z), (-x, hi, -z), (x, hi, -z)])
    shape.face([(x, lo, z), (x, lo, -z), (x, hi, -z), (x, hi, z)])
    shape.face([(-x, lo, -z), (-x, lo, z), (-x, hi, z), (-x, hi, -z)])
    shape.face([(-x, hi, z), (x, hi, z), (x, hi, -z), (-x, hi, -z)])
    shape.face([(-x, lo, -z), (x, lo, -z), (x, lo, z), (-x, lo, z)])
    return shape


def place(surface, piece, at):
    start = len(surface.points)
    x, y, z = at
    surface.points.extend((a + x, b + y, c + z) for a, b, c in piece.points)
    surface.normals.extend(piece.normals)
    surface.indices.extend((i + start,) for (i,) in piece.indices)


def disk(radius, depth, bevel, segments=24):
    """A solid, bevel-edged disk on the Z axis."""
    rim = [(radius - bevel, -depth / 2), (radius, -depth / 2 + bevel),
           (radius, depth / 2 - bevel), (radius - bevel, depth / 2)]
    shape = Surface()
    sides = [(math.cos(math.tau * i / segments), math.sin(math.tau * i / segments))
             for i in range(segments)]
    for (r, z), (s, w) in zip(rim, rim[1:]):
        radial, axial = unit((w - z, r - s))
        for (a, b), (c, d) in zip(sides, sides[1:] + sides[:1]):
            shape.face([(r * a, r * b, z), (r * c, r * d, z), (s * c, s * d, w), (s * a, s * b, w)],
                       [(radial * a, radial * b, axial), (radial * c, radial * d, axial),
                        (radial * c, radial * d, axial), (radial * a, radial * b, axial)])
    for r, z in (rim[0], rim[-1]):
        face = [(r * a, r * b, z) for a, b in sides]
        shape.face(face if z > 0 else face[::-1])
    return shape


def arrow(path, width):
    """A diagram arrow in the XY plane; the last point is the tip."""
    shape = Surface()
    for i, ((x, y, z), (a, b, c)) in enumerate(zip(path, path[1:])):
        dx, dy = unit((a - x, b - y))
        cap = i == len(path) - 2
        bx, by = a - 4 * width * dx * cap, b - 4 * width * dy * cap
        nx, ny = -dy * width / 2, dx * width / 2
        shape.face([(x + nx, y + ny, z), (x - nx, y - ny, z),
                    (bx - nx, by - ny, c), (bx + nx, by + ny, c)])
        if cap:
            shape.face([(bx + 3 * nx, by + 3 * ny, c), (bx - 3 * nx, by - 3 * ny, c), (a, b, c)])
    return shape


def oval(rx, ry, rz, rings=5, slices=12):
    shape = Surface()

    def point(lat, lon):
        tilt, yaw = math.pi * lat / rings, math.tau * lon / slices
        return (rx * math.sin(tilt) * math.cos(yaw), ry * math.cos(tilt),
                rz * math.sin(tilt) * math.sin(yaw))

    for i in range(rings):
        for j in range(slices):
            quad = [point(i, j), point(i, j + 1), point(i + 1, j + 1), point(i + 1, j)]
            if i == 0:
                quad.pop(0)
            if i == rings - 1:
                quad.pop(2)
            shape.face(quad, [unit((x / rx**2, y / ry**2, z / rz**2)) for x, y, z in quad])
    return shape


class Exhibit(Glb):
    def __init__(self, name):
        super().__init__()
        self.append('nodes', {'name': name, 'children': []})
        self.clip = {'name': name, 'channels': [], 'samplers': []}
        self.root['animations'] = [self.clip]

    def group(self, name, at=(0, 0, 0)):
        node = self.append('nodes', {'name': name, 'translation': at, 'children': []})
        self.root['nodes'][0]['children'].append(node)
        return node

    def piece(self, name, surface, material, at=(0, 0, 0), rotation=None, parent=0):
        return self.figure(name, [(surface, material)], at, rotation, parent)

    def figure(self, name, surfaces, at=(0, 0, 0), rotation=None, parent=0):
        node = self.mesh(name, surfaces)
        self.root['nodes'][parent]['children'].append(node)
        self.root['nodes'][node]['translation'] = at
        if rotation:
            self.root['nodes'][node]['rotation'] = rotation
        return node

    def track(self, node, path, keys):
        width = len(keys[0][1])
        sampler = len(self.clip['samplers'])
        self.clip['channels'].append({'sampler': sampler, 'target': {'node': node, 'path': path}})
        self.clip['samplers'].append({'input': self.accessor([(t,) for t, _ in keys], 1),
                                      'output': self.accessor([v for _, v in keys], width),
                                      'interpolation': 'LINEAR'})


def chart():
    glb = Exhibit('GitHub stars — illustrative cumulative series')
    grid = glb.material('Plot grid', '54707D', .83, 0, .30)
    axis = glb.material('Axes', 'ADCABE', .71, 0, .42)
    highlight = glb.material('July — 1,000', 'FFD389', .45, .16, .36)
    greens = ('3EA991', '43B296', '4BBD9E', '55C8A4', '65D5AE', '79DFB7')
    plots = Surface()
    for y in (.65, 1.30, 1.95, 2.60):
        place(plots, block(4.82, .018, .025, -.009), (.28, y, 0))
    rails = Surface()
    place(rails, block(4.86, .027, .05, -.0135), (.28, 0, .025))
    place(rails, block(.027, 2.64, .05), (-2.13, 0, .025))
    for tick in range(5):
        place(rails, block(.102, .019, .045, -.0095), (-2.15, .65 * tick, .028))
    glb.figure('Cumulative stars scale and grid', [(plots, grid), (rails, axis)])

    counts = (70, 120, 195, 295, 450, 690, 1000)
    for i, count in enumerate(counts):
        height = 2.60 * count / 1000
        mint = glb.material(f'Month {i+1}', greens[i], .51, .10, .25) if i < 6 else highlight
        bar = glb.piece(f'{count} illustrative stars', block(.44, height, .33), mint,
                        (-1.76 + i * .68, 0, .195))
        low, high = (1, .004, 1), (1, 1, 1)
        start = .48 + .53 * i
        glb.track(bar, 'scale', [(0, low), (start, low), (start + .31, (1, .83, 1)),
                                 (start + .52, high), (7.95, high), (8.20, low), (8.45, low)])
    return glb


# Cross-sections of the watershed from open water to ridge. X, channel Z, channel, front and back Y.
SHORE = [(-2.61, .01, -.01, .015, .008), (-1.90, -.08, -.01, .014, .03),
         (-1.10, -.22, .00, .027, .09), (-.63, .12, .045, .12, .28),
         (-.05, .23, .15, .22, .55), (.53, -.05, .25, .32, .74),
         (1.08, -.13, .37, .45, 1.05), (1.55, .03, .51, .55, 1.20),
         (2.11, -.19, .63, .72, 1.09), (2.58, -.05, .68, .60, .90)]


def watershed():
    soil, rock, grass, lake, stream = (Surface() for _ in range(5))

    def section(x, z, low, front, back):
        return [(x, back, -.83), (x, low + .009, z - .10), (x, low, z),
                (x, low + .009, z + .10), (x, front, .77)]

    slices = [section(*row) for row in SHORE]
    for i, (a, b) in enumerate(zip(slices, slices[1:])):
        for j in range(len(a) - 1):
            grass.face([a[j], a[j+1], b[j+1], b[j]])
        if i >= 2:
            p, q = [(x, y + .014, z) for x, y, z in a[1:4:2]]
            r, s = [(x, y + .014, z) for x, y, z in b[1:4:2]]
            stream.face([p, q, s, r])
        for j in (0, -1):
            p, q = a[j], b[j]
            x, _, z = p
            w, _, d = q
            top, ledge, foot = [p, q], [(x, -.055, z), (w, -.055, d)], [(x, -.24, z), (w, -.24, d)]
            for surface, upper, lower in ((soil, top, ledge), (rock, ledge, foot)):
                face = [*lower, *upper[::-1]]
                surface.face(face if j == -1 else face[::-1])
    for i, section in enumerate((slices[0], slices[-1])):
        for a, b in zip(section, section[1:]):
            face = [(a[0], -.24, a[2]), (b[0], -.24, b[2]), b, a]
            soil.face(face[::-1] if i else face)
    coast = [(-2.61, -.73), (-2.07, -.77), (-1.40, -.68), (-1.12, -.50),
             (-.78, -.30), (-.64, -.04), (-.72, .23), (-.66, .35),
             (-.96, .60), (-1.45, .72), (-2.61, .73)]
    for (a, b), (c, d) in zip(coast, coast[1:] + coast[:1]):
        lake.face([(-1.68, .063, 0), (c, .063, d), (a, .063, b)])
    return soil, rock, grass, lake, stream


def tracer(glb, name, surface, material, route, start, seconds, end, parent=0):
    """Fade in, follow the route, then shrink before returning to its start."""
    small, large = (.004,) * 3, (1,) * 3
    node = glb.piece(name, surface, material, route[0], parent=parent)
    glb.track(node, 'translation', [(start + seconds * i / (len(route) - 1), p)
                                    for i, p in enumerate(route)])
    glb.track(node, 'scale', [(0, small), (start, small), (start + .09, large),
                             (start + seconds - .10, large), (start + seconds, small), (end, small)])


def water():
    glb = Exhibit('Water cycle — lake and watershed')
    materials = [glb.material(name, rgb, rough, .04, glow) for name, rgb, rough, glow in [
        ('Sandstone cut', '918168', .89, .12), ('Slate base', '3E5965', .93, .10),
        ('Watershed', '699679', .88, .13), ('Lake', '2BAEBF', .34, .28),
        ('Runoff channel', '7FE7D1', .40, .44)]]
    glb.figure('Coastal basin and sloping watershed', list(zip(watershed(), materials)))
    sun = glb.material('Solar energy', 'FFD18A', .72, 0, .69)
    cloud = glb.material('Condensed droplets', 'DEE9F1', .87, 0, .21)
    vapor = glb.material('Rising vapor', 'FFBF78', .62, 0, .63)
    rain = glb.material('Precipitation', '8BE2FF', .48, 0, .60)
    glb.figure('Sun', [(disk(.19, .036, .012), sun), (band(.252, .235, .025, .004, 24), sun)],
               (-2.13, 2.66, -.05))
    vapor_path = [(-1.61, .28, .41), (-1.52, .96, .41), (-1.25, 1.61, .39),
                  (-.89, 2.14, .38), (-.53, 2.53, .31)]
    rain_path = [(1.04, 2.38, .36), (1.17, 1.93, .38), (1.26, 1.47, .39),
                 (1.30, 1.01, .40), (1.34, .56, .39)]
    runoff_path = [(x, y + .098, z) for x, z, y, _, _ in SHORE[2:8]][::-1]
    runoff_path.append((-1.58, .10, .15))
    arrows = [(arrow(vapor_path, .027), vapor), (arrow(rain_path, .025), rain),
              (arrow(runoff_path, .035), materials[-1])]
    glb.figure('Evaporation, rain and runoff directions', arrows)

    puffs = Surface()
    for x, y, z, scale in [(-.62, -.04, .04, .66), (-.32, .11, -.05, 1),
                            (.07, .22, -.12, 1.12), (.50, .11, -.06, .92),
                            (.80, -.04, .08, .66), (.10, -.12, .15, 1)]:
        place(puffs, oval(.52 * scale, .34 * scale, .36 * scale), (x, y, z))
    node = glb.piece('Cloud growing as vapor condenses', puffs, cloud, (0, 2.55, -.06))
    glb.track(node, 'scale', [(t, (s, s, s)) for t, s in
                              [(0, .65), (1.25, .65), (2.3, .91), (3.35, 1.08),
                               (4.25, 1.10), (5.6, .93), (7.40, .65), (8.4, .65)]])
    for i in range(5):
        side = (i % 3 - 1) * .09
        route = [(x + side, y, z + .06 + .03 * (i % 2)) for x, y, z in vapor_path]
        tracer(glb, 'Vapor pulse', oval(.042, .070, .044, 3, 7), vapor, route, .34 + i * .32, 1.7, 8.4)
    for i in range(7):
        side = (i % 4 - 1.5) * .095
        route = [(x + side, y, z + .07 + .04 * (i % 2)) for x, y, z in rain_path]
        tracer(glb, 'Rain pulse', oval(.027, .103, .032, 3, 7), rain, route, 3.18 + i * .26, 1.52, 8.4)
    for i in range(4):
        tracer(glb, 'Runoff back to the lake', oval(.065, .035, .052, 3, 8), materials[-1],
               runoff_path, 4.94 + i * .30, 1.60, 8.4)
    for i in range(2):
        ripple = glb.piece('Ripple on collection', band(.52, .49, .018, .004, 24), materials[-1],
                           (-1.58, .084, .15), turn((1, 0, 0), -math.pi / 2))
        start = 6.44 + .35 * i
        glb.track(ripple, 'scale', [(0, (.004,) * 3), (start, (.004,) * 3),
                                    (start + .32, (.6, .6, 1)), (start + .77, (1, 1, 1)),
                                    (start + 1.03, (1.2, 1.2, .004)), (start + 1.06, (.004,) * 3),
                                    (8.4, (.004,) * 3)])
    return glb


def mechanism():
    glb = Exhibit('Butterfly valve — exploded assembly and quarter-turn operation')
    teal = glb.material('Housing', '5A9CB0', .40, .24, .19)
    dark = glb.material('Housing reinforcement and seat', '303E56', .44, .26, .16)
    bronze = glb.material('Butterfly disc and shaft', 'F2B56E', .34, .30, .27)
    silver = glb.material('Retainer', 'C3B6EE', .38, .24, .23)
    socket = glb.material('Fastener recess', '4F4867', .48, .22, .17)
    ink = glb.material('Assembly axis', '626583', .69, 0, .36)
    flow = glb.material('Flow through the bore', '75E8EC', .41, .06, .66)

    house = glb.group('Housing and seat', (0, 0, -2.22))
    rotor = glb.group('Rotor and its shaft', (0, 0, .02))
    cap = glb.group('Retaining ring', (0, 0, 2.32))
    house_shell = band(.86, .704, .76, .045, 32)
    mount = band(.99, .705, .166, .028, 32)
    place(house_shell, mount, (0, 0, -.32))
    place(house_shell, mount, (0, 0, .32))
    seat = band(.742, .689, .114, .016, 32)
    ring = band(.94, .738, .16, .031, 32)
    heads, sockets = Surface(), Surface()
    for i in range(6):
        a = math.tau * (i + .5) / 6
        x, y = .835 * math.cos(a), .835 * math.sin(a)
        place(house_shell, band(.11, .059, .19, .009, 10), (x, y, .34))
        place(heads, disk(.072, .039, .009, 6), (x, y, .083))
        place(sockets, disk(.032, .013, .005, 6), (x, y, .106))
    glb.figure('Flanged body and circular seal', [(house_shell, teal), (seat, dark)], parent=house)
    glb.figure('Machined service ring and recessed fasteners',
               [(ring, silver), (heads, silver), (sockets, socket)], parent=cap)

    glb.piece('Vertical pivot and drive flats', disk(.084, 2.10, .017, 12), bronze,
              rotation=turn((1, 0, 0), -math.pi / 2), parent=rotor)
    blade = disk(.682, .119, .030, 32)
    rib = Surface()
    place(rib, block(.145, 1.14, .042, -.57), (0, 0, .070))
    place(rib, block(.145, 1.14, .042, -.57), (0, 0, -.070))
    glb.figure('Quarter-turn butterfly disc', [(blade, bronze), (rib, socket)], parent=rotor)
    axis = Surface()
    for i in range(19):
        place(axis, block(.018, .018, .156, -.009), (0, 0, -2.68 + .30 * i))
    guide = glb.piece('Dashed exploded assembly axis', axis, ink)

    for node, opened, seated in [(house, -2.22, -.38), (rotor, .02, -.38), (cap, 2.32, .094)]:
        glb.track(node, 'translation', [(t, (0, 0, z)) for t, z in
                                        [(0, opened), (1.50, opened), (2.76, seated),
                                         (7.18, seated), (8.46, opened), (9.25, opened)]])
    glb.track(rotor, 'rotation', [(t, turn((0, 1, 0), a)) for t, a in
                                  [(0, -.20), (1.50, -.20), (2.76, 0), (3.28, 0),
                                   (4.05, math.pi / 2), (5.98, math.pi / 2), (6.77, 0),
                                   (7.18, 0), (8.46, -.20), (9.25, -.20)]])
    glb.root['nodes'][rotor]['rotation'] = turn((0, 1, 0), -.20)
    glb.root['nodes'][0]['rotation'] = turn((0, 1, 0), .96)
    glb.track(0, 'rotation', [(t, turn((0, 1, 0), a)) for t, a in
                              [(0, .96), (1.50, .96), (2.76, .51), (7.18, .51), (8.46, .96), (9.25, .96)]])
    glb.track(guide, 'scale', [(t, (s, s, s)) for t, s in
                               [(0, 1), (1.50, 1), (2.27, .004), (7.65, .004), (8.46, 1), (9.25, 1)]])
    for i in range(8):
        x = (-.28, .28, -.35, .35)[i % 4]
        y = (.18, -.19, -.22, .23)[i % 4]
        tracer(glb, 'Flow only when the disc is open', oval(.041, .041, .144, 3, 8), flow,
               [(x, y, -1.82), (x, y, 1.94)], 4.06 + i * .105, 1.10, 9.25)
    return glb


if __name__ == '__main__':
    output = Path(__file__).resolve().parents[1] / 'assets/walkthrough'
    for filename, model in [('stars.glb', chart()), ('water-cycle.glb', water()), ('valve.glb', mechanism())]:
        model.write(output / filename)
