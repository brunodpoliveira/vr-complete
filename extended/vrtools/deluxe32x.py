"""vr-complete (docs/ROADMAP.md, M13): a reader for the car models of the 32X version, Virtua Racing Deluxe.

The 32X ROM has the three cars of that version as models with their wheels: the Formula, the Stock car and the Prototype.
The Stock car is in no other version. The format, read from the ROM on 2026-11-30 (tools/vr/study/model32x.py draws a model):

- a model starts with the count of its points, two times (16-bit words, big endian), then the points: x, y, z as signed
  16-bit numbers. A unit is 1 mm, y is up, and the front of a car is at -z;
- then the faces as records, to the end word 0C00. A record has a flag word, a colour word and 1 to 4 point references
  (the point's number times 16). The high byte of the flags is the link: 0 a new face with all its points, 2, 4 or 6 a
  face that starts from an edge of the face before (EDGE). Bit 0 of the flags: a triangle. Bit 5: three more words follow
  (they look like a dither pattern, and this reader does not use them);
- the high byte of the colour word is an entry of a palette of 256 colour words (bit 15 the priority, then 5 bits of
  blue, of green and of red). The models have their shades in the entries: there is no light at run time.

The courses (read on 2026-11-30, not converted yet): the ROM has a grid of 32 by 32 pointers for each of its five courses, at
COURSE_GRIDS. A cell that is not EMPTY_CELL points at one model in the same format, with its points in world coordinates:
the ground and the road of that cell. All cells of a grid together are the whole course.

The offsets are those of the known Japanese ROM (3 MB, CRC32 0908E888). Another ROM is refused unless each car model reads
to its end word."""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

from vrtools.convert.geometry import WorldQuad

ROM_BYTES = 0x300000
ROM_CRC = 0x0908E888
CARS = {"FORMULA": 0x2BDAE2, "STOCK": 0x2BEA72, "PROTOTYPE": 0x2BF70C}
PALETTE = 0x3A020                   # the first palette table: the cars' red and white colours
EDGE = {4: (3, 2), 2: (0, 3), 6: (2, 1)}   # the corners of the face before that a linked face starts from
END_WORD = 0x0C00
TYRE = 7                            # the palette entry of each face of a tyre
# The ground of the five courses: for each, 1024 pointers as the SH2 processors see the ROM (at ROM_AT), and its palette
# table. With its palette, the fourth course is green with a lake and the fifth is sand: Highland and Sand Park.
COURSES = (("BIG FOREST", 0x15C000, 0x3A238), ("BAY BRIDGE", 0x15D000, 0x3A438), ("ACROPOLIS", 0x15E000, 0x3A638),
           ("HIGHLAND", 0x15F000, 0x3A838), ("SAND PARK", 0x161000, 0x3AA38))
COURSE_GRIDS = tuple(grid for _, grid, _ in COURSES)
# The palette entries of the tarmac in each course's palette (dark greys), and of the white paint on it.
TARMAC_ENTRIES = frozenset(range(5, 16))
PAINT_ENTRY = 32
EMPTY_CELL = 0x2207FFFE
ROM_AT = 0x22000000
UNIT = 0.001                        # metres for a unit of the models


class DeluxeError(ValueError):
    pass


@dataclass(frozen=True)
class Wheel:
    inner: float        # the wheel's inner side: |x|
    radius: float
    width: float
    z: float            # the axle's place along the car, in the arcade car's frame (front at +z) before any shift
    left: bool


@dataclass(frozen=True)
class Car:
    body: list          # WorldQuad: the car with no wheels, in the arcade car's frame (y up, front at +z, metres)
    whole: list         # WorldQuad: the car with its wheels
    wheels: tuple       # four Wheel: left front, right front, left rear, right rear (the arcade table's order)


def load(path) -> bytes:
    """The ROM's bytes. DeluxeError when the file is not the 32X ROM of Virtua Racing Deluxe that this reader knows."""
    data = open(path, "rb").read()
    if len(data) != ROM_BYTES or data[0x100:0x108] != b"SEGA 32X" or b"V.R.DX" not in data[0x120:0x160]:
        raise DeluxeError(f"{path} is not a 32X ROM of Virtua Racing Deluxe (3 MB, with the name V.R.DX in its header)")
    if zlib.crc32(data) & 0xFFFFFFFF != ROM_CRC:
        for name, base in CARS.items():                 # another version: its models must read to their end words
            try:
                _records(data, base)
            except DeluxeError as e:
                raise DeluxeError(f"{path} is another version of Virtua Racing Deluxe than the known one, and its {name} model "
                                  f"is not where this reader expects it: {e}") from None
    return data


def _records(data: bytes, base: int):
    count, again = struct.unpack_from(">2H", data, base)
    # (the second word is the point count again in a car model. In a piece of a course it is a smaller number, whose
    # meaning is not known. A piece of a course can have 3 points only.)
    if again > count or not 3 <= count <= 2000:
        raise DeluxeError(f"no model at {base:#x}: its point counts are {count} and {again}")
    points = [struct.unpack_from(">3h", data, base + 4 + 6 * k) for k in range(count)]
    at = base + 4 + 6 * count
    records = []
    while True:
        flags, colour = struct.unpack_from(">2H", data, at)
        if flags == END_WORD:
            break
        link = flags >> 8
        if link not in (0, 2, 4, 6):
            raise DeluxeError(f"the model at {base:#x} has an unknown record at {at:#x} (flags {flags:#06x})")
        n = (4 if link == 0 else 2) - (flags & 1)
        refs = struct.unpack_from(f">{n}H", data, at + 4)
        if any(r % 16 or r // 16 >= count for r in refs):
            raise DeluxeError(f"the model at {base:#x} has a record with a wrong point reference at {at:#x}")
        at += 4 + 2 * n + (6 if flags & 0x20 else 0)
        records.append((link, colour >> 8, tuple(r // 16 for r in refs)))
        if len(records) > 4000:
            raise DeluxeError(f"the model at {base:#x} has no end word")
    return points, records


def _faces(records):
    """(corner point numbers, palette entry) for each record: a linked face starts from an edge of the face before."""
    out, prev = [], None
    for link, entry, refs in records:
        if link == 0:
            face = list(refs)
        elif prev is None:
            raise DeluxeError("a model starts with a linked face")
        else:
            i, j = EDGE[link]
            face = [prev[min(i, len(prev) - 1)], prev[min(j, len(prev) - 1)]] + list(refs)
        out.append((tuple(face), entry))
        prev = face
    return out


def palette(data: bytes, base: int = PALETTE) -> list[tuple[int, int, int]]:
    return [tuple(((w >> shift) & 31) * 255 // 31 for shift in (0, 5, 10)) for w in struct.unpack_from(">256H", data, base)]


def course_ground(data: bytes, name: str) -> list[tuple[tuple, tuple[int, int, int]]]:
    """The ground of the course `name` (a name of COURSES): each face as (its corner points in the ROM's units and frame,
    its colour, its palette entry). A study function: the builder does not convert a 32X course yet."""
    _, grid, pal = next(c for c in COURSES if c[0] == name)
    colours = palette(data, pal)
    out = []
    for cell in struct.unpack_from(">1024I", data, grid):
        if cell == EMPTY_CELL:
            continue
        points, records = _records(data, cell - ROM_AT)
        out += [(tuple(points[i] for i in corners), colours[entry], entry) for corners, entry in _faces(records)]
    return out


def car(data: bytes, name: str) -> Car:
    """The car `name` (a key of CARS) in the arcade car's frame: x and z change their signs (the 32X front is at -z)."""
    points, records = _records(data, CARS[name])
    faces = _faces(records)
    colours = palette(data)
    at = [(-x * UNIT, y * UNIT, -z * UNIT) for x, y, z in points]
    # The parts: faces that share a point. A wheel is a part with tyre faces only. A hub cap is a flat part at one x beside
    # a wheel: it goes with its wheel.
    parent = list(range(len(points)))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for corners, _ in faces:
        for v in corners[1:]:
            parent[find(v)] = find(corners[0])
    parts: dict[int, list[int]] = {}
    for k, (corners, _) in enumerate(faces):
        parts.setdefault(find(corners[0]), []).append(k)

    def box(ks):
        vs = [at[v] for k in ks for v in faces[k][0]]
        return [min(p[i] for p in vs) for i in range(3)], [max(p[i] for p in vs) for i in range(3)]
    tyres = [ks for ks in parts.values() if all(faces[k][1] == TYRE for k in ks) and len(ks) >= 8]
    if len(tyres) != 4:
        raise DeluxeError(f"the {name} model has {len(tyres)} tyre parts, not 4")
    wheel_faces = {k for ks in tyres for k in ks}
    wheels = []
    for ks in tyres:
        lo, hi = box(ks)
        side = 1.0 if lo[0] + hi[0] > 0 else -1.0
        wheels.append(Wheel(inner=min(abs(lo[0]), abs(hi[0])), radius=(hi[1] - lo[1]) / 2, width=hi[0] - lo[0],
                            z=(lo[2] + hi[2]) / 2, left=side < 0))
        outer = max(abs(lo[0]), abs(hi[0])) * side
        for other in parts.values():                    # the hub cap: flat, at the wheel's outer side, inside its ring
            olo, ohi = box(other)
            if other is not ks and ohi[0] - olo[0] < 0.02 and abs(olo[0] - outer) < 0.05 and olo[2] >= lo[2] and ohi[2] <= hi[2]:
                wheel_faces.update(other)
    wheels.sort(key=lambda w: (-w.z, not w.left))       # front pair first, the left wheel first

    def quad(k: int) -> WorldQuad:
        corners, entry = faces[k]
        p = [at[v] for v in corners]
        if len(p) == 3:
            p.append(p[2])
        return WorldQuad(tuple(p), colours[entry])
    usable = [k for k, (corners, _) in enumerate(faces) if len(set(corners)) >= 3]
    return Car(body=[quad(k) for k in usable if k not in wheel_faces], whole=[quad(k) for k in usable], wheels=tuple(wheels))


# ---- a course as a source for the PS2 course path (docs/ROADMAP.md, M13 step 5) -----------------------------------------
# The 32X courses use the arcade's frame with COURSE_UNITS units for one arcade unit (measured: the centre lines of the 32X
# Big Forest and Acropolis fit the arcade's racing lines with a scale of 1/31.98 and 1/32.16, no mirror, and a rotation
# under 1 degree). The start straight heads +z, as the arcade's.
#
# The builder converts a PS2 course from its ground triangles with a surface kind, its racing line, its scenery meshes with
# an atlas, and its sky (`convert.ps2course`). `course_source` gives a 32X course in that shape:
# - the ground: each face of the course's cells, tarmac where its palette entry is one of the tarmac's;
# - the racing line: the ROM has no plain list of points for it, so it is the centre line of the tarmac, found by a
#   follower that goes along the road and stays in the middle of it;
# - the start: the middle of the longest straight that goes along z, heading +z. The ROM's own start places are not read
#   yet, so this is a guess;
# - the scenery: the same faces, with a small atlas that has one pixel for each palette entry;
# - the sky: a plain blue that gets lighter to the horizon (the 32X sky is not read yet).
# - the checkpoints: two gates at one third and at two thirds of the lap (the ROM's own are not read yet).
COURSE_UNITS = 32.0
ROAD_STEP = 3.0            # the follower's step along the road, in arcade units
ROAD_REACH = 60.0          # how far it looks to each side for the road's edge
ROAD_WIDEST = 40.0         # a place wider than this is a crossing, a start area or a pit entry: the line goes straight on
ROAD_LEVEL = 4.0           # a tarmac face this far over or under the follower is another road part (a bridge)


def _centre_line(tarmac) -> "np.ndarray":
    """The closed centre line of the tarmac as (n, 2) points (x, z) in arcade units. `tarmac`: (n, 3, 3) triangles."""
    import math
    import numpy as np
    from vrtools.convert.ps2course import _TriIndex
    index = _TriIndex(np.asarray(tarmac, dtype=float))
    level = [None]                                      # the road's height where the follower is: a road part that crosses

    def height(x: float, z: float):                     # over or under it (a bridge) is not its road
        hits = index.at(x, z)
        if not hits:
            return None
        if level[0] is None:
            return max(h for _, h in hits)
        h = min((h for _, h in hits), key=lambda v: abs(v - level[0]))
        return h if abs(h - level[0]) <= ROAD_LEVEL else None

    def on(x: float, z: float) -> bool:
        return height(x, z) is not None

    def edges(p, n):
        out = []
        for sign in (1.0, -1.0):
            t = 0.0
            while t < ROAD_REACH and on(p[0] + sign * n[0] * (t + 1.0), p[1] + sign * n[1] * (t + 1.0)):
                t += 1.0
            out.append(t)
        return out

    def recentre(p, dirn):
        n = (-dirn[1], dirn[0])
        a, b = edges(p, n)
        return (p[0] + n[0] * (a - b) / 2, p[1] + n[1] * (a - b) / 2), a + b
    # a start on a plain road part: narrow across and long along, in one of eight directions
    centres = np.asarray(tarmac, dtype=float)[:, :, [0, 2]].mean(axis=1)
    rng = np.random.default_rng(1)
    start = dirn = None
    for k in rng.permutation(len(centres))[:3000]:
        c = (float(centres[k][0]), float(centres[k][1]))
        widths = [(sum(edges(c, (math.cos(a), math.sin(a)))), a) for a in np.linspace(0, math.pi, 8, endpoint=False)]
        across, along = min(widths), max(widths)
        if 8.0 <= across[0] <= 34.0 and along[0] >= ROAD_REACH:
            start, dirn = c, (math.cos(along[1]), math.sin(along[1]))
            level[0] = height(*c)
            break
    if start is None:
        raise DeluxeError("no plain road part to start the centre line from")
    p, _ = recentre(start, dirn)
    line = [p]
    for k in range(6000):
        q = (p[0] + dirn[0] * ROAD_STEP, p[1] + dirn[1] * ROAD_STEP)
        if not on(*q):                                  # the road turns more than one step allows: look in a fan
            for da in (0.15, -0.15, 0.3, -0.3, 0.5, -0.5, 0.8, -0.8, 1.1, -1.1, 1.4, -1.4, 1.7, -1.7):
                c, s = math.cos(da), math.sin(da)
                t = (dirn[0] * c - dirn[1] * s, dirn[0] * s + dirn[1] * c)
                if all(on(p[0] + t[0] * m * ROAD_STEP, p[1] + t[1] * m * ROAD_STEP) for m in (1, 2, 4)):
                    dirn = t
                    q = (p[0] + dirn[0] * ROAD_STEP, p[1] + dirn[1] * ROAD_STEP)
                    break
            else:
                e = DeluxeError(f"the centre line left the road after {len(line)} points")
                e.line = np.array(line)
                raise e
        c, width = recentre(q, dirn)
        if width <= ROAD_WIDEST:
            q = c
            new = (q[0] - p[0], q[1] - p[1])
            ln = math.hypot(*new)
            if ln < 1e-6:
                raise DeluxeError(f"the centre line stopped after {len(line)} points")
            dirn = (0.6 * dirn[0] + 0.4 * new[0] / ln, 0.6 * dirn[1] + 0.4 * new[1] / ln)
            ln = math.hypot(*dirn)
            dirn = (dirn[0] / ln, dirn[1] / ln)
        p = q
        line.append(p)
        h = height(*p)
        if h is not None:
            level[0] = h
        if k > 100:                                     # back at the start, in the same direction: the line is closed
            first = np.array(line[:12])
            near = np.hypot(first[:, 0] - p[0], first[:, 1] - p[1])
            j = int(np.argmin(near))
            if near[j] < 8.0 and (line[j + 1][0] - line[j][0]) * dirn[0] + (line[j + 1][1] - line[j][1]) * dirn[1] > 0:
                return np.array(line[j:-1])
    raise DeluxeError("the centre line did not come back to its start")


# A course whose road the follower cannot find by itself has guide points: its route from the start line in the race
# direction, as (x, z) in the ROM's units. The points are read by eye from a picture of the course (study/pictures), so each
# is only near the road's middle: `_guided_line` moves it there. Highland has a pit lane beside its start straight, side
# roads, and a figure-eight shape with a bridge. Its first point is at the yellow line across its start straight.
GUIDES = {
    "HIGHLAND": ((-10453, 1163), (-10453, 3825), (-10453, 6330), (-9670, 7582), (-8887, 8835), (-8887, 10714), (-9670, 11966),
                 (-10610, 13219), (-10610, 14784), (-9670, 16976), (-8574, 19481), (-7792, 21986), (-7009, 23176), (-5287, 23301),
                 (-3721, 22769), (-2625, 21673), (-2531, 19794), (-2093, 17916), (-590, 16663), (1132, 15348), (1665, 13219),
                 (2291, 10714), (3794, 8835), (5360, 8146), (5923, 6800), (5673, 4451), (4420, 2635), (2542, 2259), (350, 2698),
                 (-1059, 2886), (-1592, 2259), (-1529, 1007), (-1529, -872), (-1279, -3064), (-1279, -5569), (-1373, -7447),
                 (-1529, -9952), (-746, -11268), (1915, -12301), (5673, -12927), (8804, -12395), (9900, -10579), (9430, -8387),
                 (7552, -6696), (4420, -5757), (1289, -5569), (-1279, -5819), (-4034, -6445), (-6539, -6821), (-8105, -6195),
                 (-9357, -4316), (-10140, -1811), (-10453, -246)),
}
GUIDE_SHIFT = 14.0         # how far a guide point may move to the road's middle, in arcade units


def _guided_line(tarmac, guide) -> "np.ndarray":
    """The closed line through the guide points (arcade units), each resampled point moved to the middle of the road at
    the road height that the line has there."""
    import numpy as np
    from vrtools.convert.ps2course import _TriIndex
    index = _TriIndex(np.asarray(tarmac, dtype=float))
    g = np.vstack([guide, guide[:1]]).astype(float)
    along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(g, axis=0).T))])
    at = np.arange(0.0, along[-1], ROAD_STEP)
    line = np.stack([np.interp(at, along, g[:, 0]), np.interp(at, along, g[:, 1])], 1)
    n = len(line)
    level = None
    side = 1.0

    def height(x, z):
        hits = index.at(float(x), float(z))
        if not hits:
            return None
        if level is None:
            return max(h for _, h in hits)
        h = min((h for _, h in hits), key=lambda v: abs(v - level))
        return h if abs(h - level) <= ROAD_LEVEL else None
    out = []
    for k in range(n):
        p = line[k]
        t = line[(k + 1) % n] - line[k - 1]
        t = t / (np.hypot(*t) + 1e-9)
        across = np.array([-t[1], t[0]])
        if height(*p) is None:                          # the point is beside the road (or on an island between two lanes):
            for off in [m * side for m in np.arange(1.0, 26.0)] + [-m * side for m in np.arange(1.0, 26.0)]:   # the road on the
                if height(*(p + across * off)) is not None:                                # side that the point before took
                    p = p + across * (off + (2.0 if off > 0 else -2.0))
                    side = 1.0 if off > 0 else -1.0
                    break
        if height(*p) is not None:
            reach = []
            for sign in (1.0, -1.0):
                d = 0.0
                while d < ROAD_REACH and height(*(p + across * sign * (d + 1.0))) is not None:
                    d += 1.0
                reach.append(d)
            if sum(reach) <= ROAD_WIDEST:
                p = p + across * float(np.clip((reach[0] - reach[1]) / 2, -GUIDE_SHIFT, GUIDE_SHIFT))
            level = height(*p) if height(*p) is not None else level
        out.append(p)
    line = np.array(out)
    for _ in range(2):                                  # a smooth line: the mean of each point and its four neighbours
        line = sum(np.roll(line, s, axis=0) for s in (-2, -1, 0, 1, 2)) / 5.0
    return line


def _start_of(line) -> tuple["np.ndarray", int]:
    """The line in the race direction with its start first: the middle of the longest straight along z, heading +z."""
    import numpy as np
    n = len(line)
    step = np.roll(line, -4, axis=0) - line
    unit = step / (np.hypot(step[:, 0], step[:, 1])[:, None] + 1e-9)
    straight = np.abs(unit[:, 0]) < 0.12                 # along z, either way
    best, run, k = (0, 0, 0), 0, 0
    for i in range(2 * n):                              # (two turns: a straight over the line's seam counts whole)
        if straight[i % n]:
            run += 1
            if run > best[0]:
                best = (min(run, n), (i - run + 1) % n, i % n)
        else:
            run = 0
    if best[0] < 8:
        raise DeluxeError("the course has no straight along z for its start")
    middle = (best[1] + best[0] // 2) % n
    if unit[middle][1] < 0:                             # the follower went the other way: the race heads +z at the start
        line = line[::-1]
        middle = n - 1 - middle
    return np.roll(line, -middle, axis=0), best[0]


def course_source(data: bytes, name: str):
    """The course `name` (a name of COURSES) in the shape of a `ps2.course.Ps2Course`, for `convert.ps2course.convert` and
    `arcade.ps2entry.convert_ps2_course`. Its points are in the PS2 frame's sense: the start at the origin, the arcade
    point = the frame's translation - the point."""
    import numpy as np
    from vrtools.convert.ps2course import _TriIndex
    from vrtools.ps2 import model, picture, vcp
    from vrtools.ps2.course import Ps2Course
    _, grid, pal = next(c for c in COURSES if c[0] == name)
    tris, entries = [], []
    for cell in struct.unpack_from(">1024I", data, grid):
        if cell == EMPTY_CELL:
            continue
        points, records = _records(data, cell - ROM_AT)
        for corners, entry in _faces(records):
            p = [tuple(c / COURSE_UNITS for c in points[i]) for i in corners]
            for k in range(1, len(p) - 1):              # a fan
                if len({p[0], p[k], p[k + 1]}) == 3:
                    tris.append((p[0], p[k], p[k + 1]))
                    entries.append(entry)
    tris, entries = np.array(tris, dtype=float), np.array(entries)
    tarmac = np.isin(entries, list(TARMAC_ENTRIES | {PAINT_ENTRY}))
    if name in GUIDES:
        line, straight = _guided_line(tris[tarmac], np.array(GUIDES[name], dtype=float) / COURSE_UNITS), 0
    else:
        line, straight = _start_of(_centre_line(tris[tarmac]))
    index = _TriIndex(tris[tarmac])
    heights = []
    for x, z in line:
        hits = index.at(float(x), float(z))
        heights.append(max(h for _, h in hits) if hits else (heights[-1] if heights else 0.0))
    origin = np.array([line[0][0], heights[0], line[0][1]])
    q = -(tris - origin)                                 # the PS2 frame's sense
    kinds = np.where(tarmac, vcp.KIND_TARMAC, vcp.KINDS_VERGE[0]).astype(np.uint32)
    road = vcp.CollisionSet((0, 0, 0, 0), 6.0, q.astype(np.float32), kinds, 0)
    path = -(np.stack([line[:, 0], np.array(heights), line[:, 1]], 1) - origin)
    # the scenery: one mesh, each triangle with the texture place of its palette entry in a 16 by 16 atlas
    uv = np.stack([((entries % 16) + 0.5) / 16.0, ((entries // 16) + 0.5) / 16.0], 1)
    count = len(tris) * 3
    mesh = model.Mesh(0, 0, q.reshape(-1, 3).astype(np.float32), np.zeros((count, 3), np.float32),
                      np.repeat(uv, 3, axis=0).astype(np.float32), np.full((count, 4), 128, np.uint8), 0, "cous00")
    colours = np.array([(*rgb, 255) for rgb in palette(data, pal)], dtype=np.uint8)
    atlas = picture.Picture(np.arange(256, dtype=np.uint8).reshape(16, 16), colours)
    sky_pal = np.array([(int(70 + 150 * k / 255), int(120 + 110 * k / 255), int(200 + 50 * k / 255), 255) for k in range(256)], dtype=np.uint8)
    sky = picture.Picture(np.repeat(np.arange(256, dtype=np.uint8)[:, None], 256, axis=1), sky_pal)

    low, high = tris[:, :, [0, 2]].reshape(-1, 2).min(0), tris[:, :, [0, 2]].reshape(-1, 2).max(0)
    middle = (low + high) / 2

    class DeluxeCourse(Ps2Course):
        @property
        def name(self) -> str:
            return name

        @property
        def prefix(self) -> str:
            return name[:3]

        def arcade_frame(self, frame):
            """The frame for this course: the host's height, and the middle of the course's ground at the middle of the
            arcade's map. A 32X course is larger than the room around the host's start (the map is 2048 units wide)."""
            return type(frame)(float(origin[0] - middle[0]), frame.ty, float(origin[2] - middle[1]))
    # The checkpoints: the ROM's own are not read yet. Two gates, at one third and at two thirds of the lap (a gate is two
    # triangles whose middle is on the line).
    gate_points = []
    for share in (1 / 3, 2 / 3):
        c = path[int(len(path) * share)]
        gate_points += [c + (-5, 0, 0), c + (5, 0, 0), c + (5, -4, 0), c + (-5, 0, 0), c + (5, -4, 0), c + (-5, -4, 0)]
    gates = np.array(gate_points, dtype=np.float32)
    gate_mesh = model.Mesh(0, 0, gates, np.zeros((len(gates), 3), np.float32), np.zeros((len(gates), 2), np.float32),
                           np.full((len(gates), 4), 128, np.uint8), 0, "cous00")
    course = DeluxeCourse(index=0, road=[road], walls=[], paths={"NORMAL": path}, checkpoints=gate_mesh, sections=[mesh], props=[],
                          tunnels=[], shadows=[], split_sections=[mesh], split_props=[], atlases={"cous00": atlas},
                          skies={"sky0a": sky, "sky0b": sky})
    course.deluxe_report = {"triangles": len(tris), "tarmac": int(tarmac.sum()), "line_points": len(line),
                            "lap_units": round(float(np.hypot(*np.diff(np.vstack([line, line[:1]]), axis=0).T).sum()), 1),
                            "start_straight_points": straight, "start_32x": tuple(round(float(v) * COURSE_UNITS) for v in origin),
                            "ground_size": tuple(round(float(v), 1) for v in high - low)}
    return course
