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
# ---- The road data of the game logic (docs/ROADMAP.md, M13 step 6) ----
# The 68000 program has its own ground for the cars, apart from the models that the SH2 processors draw: for each course a
# grid of 64 by 64 words and a block of cells. A cell is 512 world units, and it holds convex polygons of 28 bytes. The
# program finds the polygon under a point with four edge tests, takes the height from a plane, and reads the surface type,
# the timing line, the road direction and the road section from the polygon. Where no polygon is, the car cannot go.
# The tables are the same in the USA ROM and the Japan ROM: the pointer table is at 0x7692 here. Found with the public
# disassembly of the USA ROM (its routines at 0x73E8, 0x748C and 0x75C8), and read from the ROM itself.
ROAD_GRIDS = ((0x14C000, 0x170000), (0x14E000, 0x188000), (0x150000, 0x1A0000), (0x154000, 0x1B8000), (0x158000, 0x1D0000))
ROAD_LAYER_TWO = {3: (0x156000, 0x1C4110)}      # Highland: the road over its bridge
ROAD_CELL = 512                                 # world units
ROAD_POLYGON_BYTES = 28
SURFACE_ROAD = frozenset({1, 4, 13})            # (4 and 13: a few polygons each. 13 is in the pit lanes)
SURFACE_SLOW = frozenset({2, 3, 8})             # grass, and sand on Sand Park: they slow the car
TIMING_START, TIMING_SPLIT_ONE, TIMING_SPLIT_TWO = 1, 2, 3


@dataclass(frozen=True)
class RoadPolygon:
    """A polygon of the game's own ground. `corners`: (x, height, z) in world units, in the frame of the game logic (its z
    goes the other way than the z of the models). `surface`: the type (SURFACE_ROAD, SURFACE_SLOW). `timing`: 0, or a
    timing line. `flags`: bit 0 the second layer is under or over it, bits 1 and 2 a pit lane or a fork. `direction`: the
    road direction there, 256 for a turn. `section`: the road section number."""
    corners: tuple
    surface: int
    timing: int
    flags: int
    direction: int
    section: int
    layer: int


def _clip(points: list, a: float, b: float, c: float) -> list:
    """The part of the polygon `points` (x, z pairs) where a x + b z + c >= 0."""
    out = []
    for k, p in enumerate(points):
        q = points[(k + 1) % len(points)]
        dp, dq = a * p[0] + b * p[1] + c, a * q[0] + b * q[1] + c
        if dp >= 0:
            out.append(p)
        if (dp >= 0) != (dq >= 0):
            t = dp / (dp - dq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def road_polygons(data: bytes, name: str) -> list[RoadPolygon]:
    """The polygons of the game's own ground for the course `name`. A point of a cell has the local places
    lx = 2 (x mod 512) and lz = 2 (z mod 512), and each of the four edges is a test on them (the bits of the first word,
    three for an edge): lz against a line of lx, lx against a number, lx against a line of lz, or lz against a number."""
    course = next(k for k, c in enumerate(COURSES) if c[0] == name)
    out = []
    layers = [ROAD_GRIDS[course]] + ([ROAD_LAYER_TWO[course]] if course in ROAD_LAYER_TWO else [])
    for layer, (grid, block) in enumerate(layers):
        seen = set()
        for row in range(64):
            for col in range(64):
                cell = block + 2 * struct.unpack_from(">H", data, grid + 2 * (row * 64 + col))[0]
                count = struct.unpack_from(">h", data, cell)[0]
                if count < 0 or (layer and cell in seen):
                    continue
                seen.add(cell)
                for k in range(count + 1):
                    at = cell + 2 + ROAD_POLYGON_BYTES * k
                    select = struct.unpack_from(">H", data, at)[0]
                    shape = [(0.0, 0.0), (1024.0, 0.0), (1024.0, 1024.0), (0.0, 1024.0)]
                    for edge in range(4):
                        bits = (select >> (13 - 3 * edge)) & 7
                        coef, const = struct.unpack_from(">hh", data, at + 2 + 4 * edge)
                        kind, side = bits >> 1, bits & 1
                        if kind == 0:                    # lz >= lx coef / 512 + const, when the side bit is 0
                            a, b, c, keep = -coef / 512.0, 1.0, -float(const), side == 0
                        elif kind == 1:                  # lx >= coef (a number), when the side bit is 1
                            a, b, c, keep = 1.0, 0.0, -float(coef), side == 1
                        elif kind == 2:                  # lx >= lz coef / 512 + const, when the side bit is 1
                            a, b, c, keep = 1.0, -coef / 512.0, -float(const), side == 1
                        else:                            # lz >= coef (a number), when the side bit is 0
                            a, b, c, keep = 0.0, 1.0, -float(coef), side == 0
                        shape = _clip(shape, a, b, c) if keep else _clip(shape, -a, -b, -c)
                        if len(shape) < 3:
                            break
                    if len(shape) < 3:
                        continue
                    pa, pb, pc = struct.unpack_from(">hhh", data, at + 0x12)
                    kind_byte, flags, direction, section = data[at + 0x18], data[at + 0x19], data[at + 0x1A], data[at + 0x1B]
                    shift = 32.0 if flags & 0x80 else 64.0       # (a steep polygon has a plane of twice the slope)
                    x0, z0 = col * ROAD_CELL - 16384, row * ROAD_CELL - 16384
                    corners = tuple((x0 + lx / 2.0, (pa * lx + pb * lz + pc * 32.0) / shift, z0 + lz / 2.0) for lx, lz in shape)
                    out.append(RoadPolygon(corners, kind_byte & 15, kind_byte >> 6, flags, direction, section, layer))
    return out


COURSE_UNITS = 32.0        # model units for one unit of the arcade game
LOGIC_UNITS = 16.0         # world units of the game logic for one unit of the arcade game (a model unit is half of one)
LOGIC_HEIGHTS = 256.0      # height units of a road polygon for one unit of the arcade game
LINE_TABLES = 0x19A04      # for each course five pointers: the section centres, the section map, a table that is not read
                           # here, the line of the other route, and the lines of the computer drivers
START_GRIDS = 0x1402BA     # for each car a table of pointers, one for each course: 16 records of x, height, z, heading
LINE_STEP = 3.0            # the step of the course line that the builder gets, in arcade units
LINE_ROUND = 26            # the length of line that makes one point of the rounded line, in arcade units
WALL_STEP = 2.0            # the wall finder looks at the edge of a road polygon in pieces of this length
WALL_HEIGHT = 4.0


def _rom(address: int) -> int:
    """The ROM offset of an address of the 68000 program (0x88xxxx: the first megabyte. 0x9xxxxx: the second)."""
    address &= 0xFFFFFF
    return address - 0x900000 + 0x100000 if address >= 0x900000 else address - 0x880000


def course_sections(data: bytes, name: str) -> tuple[list[tuple[float, float]], list[int]]:
    """The road sections of the course `name`: the centre of each one (x, z in world units of the game logic), and for
    each one the section of the main route that it belongs to. A section of a pit lane or of the other route of a fork
    has the number of a main section there, and a main section has its own number."""
    course = next(k for k, c in enumerate(COURSES) if c[0] == name)
    centres, owner = (_rom(struct.unpack_from(">L", data, LINE_TABLES + 20 * course + 4 * k)[0]) for k in range(2))
    count = max(p.section for p in road_polygons(data, name)) + 1
    return ([tuple(float(v) for v in struct.unpack_from(">hh", data, centres + 4 * k)) for k in range(count)],
            list(data[owner:owner + count]))


def start_grid(data: bytes, name: str) -> list[tuple[int, int, int, int]]:
    """The start places of the course `name` for the first car type: 16 records (x, height, z, heading) in the units of
    the game logic. The first record is the player, at the back. A heading of 0 is along +z."""
    course = next(k for k, c in enumerate(COURSES) if c[0] == name)
    table = _rom(struct.unpack_from(">L", data, START_GRIDS)[0])
    at = _rom(struct.unpack_from(">L", data, table + 4 * course)[0])
    return [struct.unpack_from(">hhhH", data, at + 8 * k) for k in range(16)]


def racing_line(data: bytes, name: str) -> list[tuple[int, int, int]]:
    """The first line of the computer drivers on the course `name`, the racing line on the main route: one record
    (x, z, speed) for each main section, from the start and finish line. A speed of 0 is full speed, and a negative
    number is a corner. The ROM has more lines after it (on Sand Park one of them takes the other route of the fork)."""
    course = next(k for k, c in enumerate(COURSES) if c[0] == name)
    block = _rom(struct.unpack_from(">L", data, LINE_TABLES + 20 * course + 16)[0])
    centres, owner = course_sections(data, name)
    return [struct.unpack_from(">hhh", data, block + 6 * k) for k in range(sum(1 for k in range(len(centres)) if owner[k] == k))]


def _closed_curve(points, step: float):
    """A smooth closed line through `points` (a Catmull-Rom curve), as points about `step` apart."""
    import numpy as np
    p = np.asarray(points, dtype=float)
    out = []
    for k in range(len(p)):
        a, b, c, d = p[k - 1], p[k], p[(k + 1) % len(p)], p[(k + 2) % len(p)]
        for t in np.arange(0.0, 1.0, 1.0 / max(1, int(round(float(np.hypot(*(c - b))) / step)))):
            out.append(0.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out)


def _road_walls(tris, index):
    """The edges of the road ground `tris` (triangles in arcade units) where no other road triangle goes on, at about the
    same height: there the car of the 32X game cannot go, so a wall stands there. Wall triangles, two for each piece."""
    import numpy as np
    walls = []

    def ground_at(x: float, z: float, h: float) -> bool:
        return any(abs(y - h) < 3.0 for _, y in index.at(x, z))
    for t in tris:
        area = (t[1][0] - t[0][0]) * (t[2][2] - t[0][2]) - (t[2][0] - t[0][0]) * (t[1][2] - t[0][2])
        for k in range(3):
            a, b = t[k], t[(k + 1) % 3]
            length = float(np.hypot(b[0] - a[0], b[2] - a[2]))
            if length < 1e-6:
                continue
            ex, ez = (b[0] - a[0]) / length, (b[2] - a[2]) / length
            nx, nz = (ez, -ex) if area > 0 else (-ez, ex)          # away from the triangle
            pieces = max(1, int(round(length / WALL_STEP)))
            run = None
            for i in range(pieces + 1):
                free = False
                if i < pieces:
                    m = a + (b - a) * ((i + 0.5) / pieces)
                    # (two places beyond the edge: a small gap between two polygons is not an edge of the road)
                    free = not ground_at(m[0] + 0.15 * nx, m[2] + 0.15 * nz, m[1]) and not ground_at(m[0] + 0.6 * nx, m[2] + 0.6 * nz, m[1])
                if free and run is None:
                    run = i
                if not free and run is not None:
                    p, q = a + (b - a) * (run / pieces), a + (b - a) * (i / pieces)
                    top = np.array([0.0, WALL_HEIGHT, 0.0])
                    walls += [(p, q, q + top), (p, q + top, p + top)]
                    run = None
    return np.array(walls, dtype=float).reshape(-1, 3, 3)


def course_source(data: bytes, name: str):
    """The course `name` (a name of COURSES) in the shape of a `ps2.course.Ps2Course`, for `convert.ps2course.convert` and
    `arcade.ps2entry.convert_ps2_course`. Its points are in the PS2 frame's sense: the start at the origin, the arcade
    point = the frame's translation - the point.

    What the cars see is the game's own road data (docs/ROADMAP.md, M13 step 6): the ground is the road polygons of the
    main route with their heights and surface types, a wall stands at each edge of that ground, the line is the racing
    line of the game from the start and finish line, and the two checkpoints are the two split lines of the game. The
    pit lanes and the other route of a fork are not a part of the ground: the arcade game has one road. What the player
    sees is the ground models, as before."""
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
    # the ground of the cars: the road polygons of the main route
    scale = np.array([1 / LOGIC_UNITS, 1 / LOGIC_HEIGHTS, 1 / LOGIC_UNITS])
    every = road_polygons(data, name)

    def triangles(polygons):
        out, kind, section = [], [], []
        for p in polygons:
            c = np.array(p.corners) * scale
            for k in range(1, len(c) - 1):
                if abs(float(np.cross((c[k] - c[0])[[0, 2]], (c[k + 1] - c[0])[[0, 2]]))) > 1e-6:
                    out.append((c[0], c[k], c[k + 1]))
                    kind.append(vcp.KIND_TARMAC if p.surface in SURFACE_ROAD else vcp.KINDS_VERGE[0])
                    section.append(p.section)
        return np.array(out), np.array(kind, dtype=np.uint32), np.array(section)
    # The line: the racing line of the game, from the start and finish line, along +z there. (The centres of the road
    # sections are not a line to drive: where a pit lane joins, a centre is in the middle of the two roads.) The line of
    # the ROM has one point for each section, about 25 units apart. A curve through them turns very fast in a tight
    # corner, and a driver of the arcade game that follows it turns about its own axis. So the curve is made round:
    # each point is the mean of the curve over LINE_ROUND units.
    centres, owner = course_sections(data, name)
    main = [k for k in range(len(centres)) if owner[k] == k]
    racing = np.array([(x, z) for x, z, _ in racing_line(data, name)]) / LOGIC_UNITS
    fine = _closed_curve(racing, 1.0)
    half = LINE_ROUND // 2
    wide = np.concatenate([fine[-half:], fine, fine[:half]])
    fine = np.stack([np.convolve(wide[:, j], np.ones(2 * half + 1) / (2 * half + 1), mode="valid") for j in range(2)], 1)
    line = fine[::int(LINE_STEP)]
    # The ground: the polygons of the main route, and a second route (a flag of the polygon) only where the racing line
    # goes over it. Highland has such a lane beside its long straight. A pit lane and the other route of a fork stay out.
    all_tris, _, all_sections = triangles(every)
    all_index = _TriIndex(all_tris)
    used = {int(all_sections[i]) for x, z in fine for i, _ in all_index.at(float(x), float(z))}
    polygons = [p for p in every if not p.flags & 6 or p.section in used]
    ground, kinds, _ = triangles(polygons)
    index = _TriIndex(ground)
    heights = []
    for x, z in line:
        hits = [y for _, y in index.at(float(x), float(z))]
        if not hits:
            heights.append(heights[-1] if heights else 0.0)
        elif not heights:
            heights.append(start_grid(data, name)[0][1] / LOGIC_HEIGHTS if len(hits) > 1 else hits[0])
        else:
            heights.append(min(hits, key=lambda y: abs(y - heights[-1])))       # (under a bridge: the road it is on)
    off_road = sum(1 for x, z in line if not index.at(float(x), float(z)))
    tarmac_index = _TriIndex(ground[kinds == vcp.KIND_TARMAC])
    off_tarmac = sum(1 for x, z in line if not tarmac_index.at(float(x), float(z)))
    step = np.roll(line, -1, axis=0) - line
    heading = np.arctan2(step[:, 0], step[:, 1])
    turn = np.degrees(np.abs((np.roll(heading, -1) - heading + np.pi) % (2 * np.pi) - np.pi)) / LINE_STEP
    origin = np.array([line[0][0], heights[0], line[0][1]])
    road = vcp.CollisionSet((0, 0, 0, 0), 6.0, (-(ground - origin)).astype(np.float32), kinds, 0)
    wall_tris = _road_walls(ground, index)
    walls = vcp.CollisionSet((0, 0, 0, 0), 6.0, (-(wall_tris - origin)).astype(np.float32), np.zeros(len(wall_tris), np.uint32), 0)
    path = -(np.stack([line[:, 0], np.array(heights), line[:, 1]], 1) - origin)
    q = -(tris - origin)                                 # the scenery, in the PS2 frame's sense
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
    # The checkpoints: the two split lines of the game (a gate is two triangles whose middle is on the line). A split
    # line of the other route of a fork is not on the line.
    splits = [sorted({owner[p.section] for p in polygons if p.timing == t and owner[p.section] == p.section}) for t in (TIMING_SPLIT_ONE, TIMING_SPLIT_TWO)]
    if not all(splits):
        raise DeluxeError(f"{name}: a split line of the game is not on the main route")
    gate_points, gate_sections = [], [found[0] for found in splits]
    for section in gate_sections:
        target = np.array(centres[section]) / LOGIC_UNITS
        c = path[int(np.argmin(np.hypot(line[:, 0] - target[0], line[:, 1] - target[1])))]
        gate_points += [c + (-5, 0, 0), c + (5, 0, 0), c + (5, -4, 0), c + (-5, 0, 0), c + (5, -4, 0), c + (-5, -4, 0)]
    gates = np.array(gate_points, dtype=np.float32)
    gate_mesh = model.Mesh(0, 0, gates, np.zeros((len(gates), 3), np.float32), np.zeros((len(gates), 2), np.float32),
                           np.full((len(gates), 4), 128, np.uint8), 0, "cous00")
    course = DeluxeCourse(index=0, road=[road], walls=[walls], paths={"NORMAL": path}, checkpoints=gate_mesh, sections=[mesh], props=[],
                          tunnels=[], shadows=[], split_sections=[mesh], split_props=[], atlases={"cous00": atlas},
                          skies={"sky0a": sky, "sky0b": sky})
    course.deluxe_report = {"triangles": len(tris), "road_polygons": len(polygons), "road_triangles": len(ground),
                            "tarmac_triangles": int((kinds == vcp.KIND_TARMAC).sum()), "wall_pieces": len(wall_tris) // 2,
                            "sections": len(main), "split_sections": gate_sections, "line_points": len(line),
                            "line_points_off_the_road": off_road, "line_points_off_the_tarmac": off_tarmac,
                            "largest_turn_degrees_for_a_unit": round(float(turn.max()), 1),
                            "lap_units": round(float(np.hypot(*np.diff(np.vstack([line, line[:1]]), axis=0).T).sum()), 1),
                            "start_32x": tuple(round(float(v) * COURSE_UNITS) for v in origin),
                            "ground_size": tuple(round(float(v), 1) for v in high - low)}
    return course
