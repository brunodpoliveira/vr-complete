"""vr-complete (docs/ROADMAP.md, M13): a reader for the car models of the 32X version, Virtua Racing Deluxe.

The 32X ROM has the three cars of that version as models with their wheels: the Formula, the Stock car and the Prototype.
The Stock car is in no other version. The format, read from the ROM on 2026-11-30 (tools/vr/study/model32x.py draws a model):

- a model starts with the count of its points, two times (16-bit words, big endian), then the points: x, y, z as signed
  16-bit numbers. A unit is 1 mm, y is up, and the front of a car is at -z;
- then the faces as records, to the end word 0C00. A record has a flag word, a colour word and 1 to 4 point references
  (the point's number times 16). The high byte of the flags is the link: 0 a new face with all its points, 2, 4 or 6 a
  face that starts from an edge of the face before (EDGE). Bit 0 of the flags: a triangle. Bit 5: three more words follow,
  a normal for a light (no face of a course has it). Bit 4: the face is drawn from its front only. Bits 1 to 3: how the
  32X sorts the face (`sort_of`). These meanings are from the renderer of VirtuaRacingDeluxeEnhanced (`src/hle.c`,
  `draw_model`, `emit`, `sort_depth`), read for GitHub issue 8, report 5;
- the high byte of the colour word is an entry of a palette of 256 colour words (bit 15 the priority, then 5 bits of
  blue, of green and of red). The models have their shades in the entries: there is no light at run time.

The courses (read on 2026-11-30, not converted yet): the ROM has a grid of 32 by 32 pointers for each of its five courses, at
COURSE_GRIDS. A cell that is not EMPTY_CELL points at one model in the same format, with its points in world coordinates:
the ground and the road of that cell. All cells of a grid together are the whole course.

The offsets are those of the Japanese ROM (3 MB, CRC32 0908E888). The USA ROM (CRC32 7896B62E) has most tables at the same
places: SHIFTS has the tables that are at other places in it (found 2026-12-01 by a search of the Japan tables in it).
Another ROM is refused unless each car model reads to its end word."""
from __future__ import annotations

import math
import struct
import zlib
from dataclasses import dataclass

from vrtools.convert.geometry import WorldQuad

ROM_BYTES = 0x300000
ROM_CRC = 0x0908E888
ROM_CRCS = {0x0908E888: "JAPAN", 0x7896B62E: "USA"}
SERIALS = {b"GM GX5001": "JAPAN", b"GM MK-84601": "USA"}   # the serial at 0x180 of the header
# For each version that is not the Japan one: the change of the ROM offset of each table that is at another place.
# The course grids, their palettes, the road grids and the road cells are at the same places in the USA ROM.
# The data in them is not all the same: the USA ROM has its own road and start places on some courses.
SHIFTS = {"USA": {"CARS": 4, "LINE_TABLES": -0x1000, "START_GRIDS": -0x8000}}
CARS = {"FORMULA": 0x2BDAE2, "STOCK": 0x2BEA72, "PROTOTYPE": 0x2BF70C}
# The cockpit models: what the game draws in its cockpit view, in place of the body (the hood, the dashboard, the front of
# the roof and the inside), in the frame of the car. Each car has a block of models in the ROM (its body for another
# driver, its wheels, its shadow, this model), which the SH2 processors copy to 0x0603C000. The car tables of the 68000
# program (from 0x16C36) point at the models in that copy. Found 2026-12-04, after his pictures of the 32X cockpit views.
# The models of a block have the front of the car at +z, and the large models of CARS at -z: a block is in the arcade car's
# frame with no turn, and only a move along z. Each value: the offset of the cockpit model in the Japan ROM, its point
# count (cockpit() checks it), and the offset of the block's body, whose front gives the move.
COCKPITS = {"FORMULA": (0x281BA6, 68, 0x280000), "STOCK": (0x285524, 77, 0x283D96), "PROTOTYPE": (0x288738, 43, 0x286EE2)}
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
    if zlib.crc32(data) & 0xFFFFFFFF not in ROM_CRCS:
        for name in CARS:                 # another version: its models must read to their end words
            try:
                _records(data, _car_at(data, name))
            except DeluxeError as e:
                raise DeluxeError(f"{path} is another version of Virtua Racing Deluxe than the known one, and its {name} model "
                                  f"is not where this reader expects it: {e}") from None
    return data


def version(data: bytes) -> str:
    """JAPAN or USA, from the serial in the header. Another version is read with the addresses of the Japan ROM."""
    return next((v for serial, v in SERIALS.items() if data[0x180:0x180 + len(serial)] == serial), "JAPAN")


def _shift(data: bytes, table: str) -> int:
    return SHIFTS.get(version(data), {}).get(table, 0)


def _car_at(data: bytes, name: str) -> int:
    return CARS[name] + _shift(data, "CARS")


def _records(data: bytes, base: int, headers: list | None = None):
    """(points, records) of the model at `base`. With `headers`, the flag word of each record goes into that list too."""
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
        if headers is not None:
            headers.append(flags)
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


# vr-complete (docs/STUDY-PROPS.md, section 9): the objects that the 32X game turns, apart from the ground models. The 68000
# code at 0x3948 (0x37B6 in the USA ROM) picks a handler by the course number at 0xC8A0. The handler of course 3 (0x3C3C)
# copies the record at 0x3C2E (the place) and an angle that grows by 0x3C each frame (0x2000 is one turn) for the SH2
# processors. Highland: the winged horse on its bar, on top of the pole of a junction (the pole is a part of the ground).
# Each entry: the model (Japan ROM), x and z in units of the game logic, and the height in its height units. The axis of
# the turn is not read (the SH2 code draws it): here the vertical axis, as a turning sign. The handlers of courses 0 and 1
# (the Ferris wheel, the pirate ship and the windmill) are for Big Forest and Bay Bridge, which our packs take from the
# arcade.
TURNING_PROPS = {"HIGHLAND": ((0x2A2504, -3359, 1587, 10889),)}
PROP_UNIT = 1000.0          # model units of an object (millimetres, as a car model) for one unit of the arcade game
PROP_STEPS = 32             # frames of one turn
PROP_TICKS = 8              # video frames for each frame: one turn in 256 video frames, about 4 seconds


def turning_props(data: bytes, name: str, steps: int = PROP_STEPS) -> list:
    """The turning objects of the course `name` (TURNING_PROPS): for each one (frames, ticks), where each of the `steps`
    frames is a list of (the corners of a face in the units of `course_source`, its colour). Frame k is turned by k/steps
    of a turn about the vertical axis through the object's place."""
    import math
    _, _, pal = next(c for c in COURSES if c[0] == name)
    colours = palette(data, pal)
    out = []
    for model, x, h, z in TURNING_PROPS.get(name, ()):
        points, records = _records(data, model + _shift(data, "CARS"))      # (the USA ROM has its models 4 bytes later)
        faces = [(corners, colours[entry]) for corners, entry in _faces(records) if len(corners) >= 3]
        px, py, pz = x / LOGIC_UNITS, h / LOGIC_HEIGHTS, z / LOGIC_UNITS
        frames = []
        for k in range(steps):
            c, s = math.cos(2 * math.pi * k / steps), math.sin(2 * math.pi * k / steps)
            at = [(px + (p[0] * c + p[2] * s) / PROP_UNIT, py + p[1] / PROP_UNIT, pz + (p[2] * c - p[0] * s) / PROP_UNIT)
                  for p in points]
            frames.append([(tuple(at[i] for i in corners), colour) for corners, colour in faces])
        out.append((tuple(frames), PROP_TICKS))
    return out


def car(data: bytes, name: str) -> Car:
    """The car `name` (a key of CARS) in the arcade car's frame: x and z change their signs (the 32X front is at -z)."""
    points, records = _records(data, _car_at(data, name))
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


def cockpit(data: bytes, name: str) -> list[WorldQuad] | None:
    """The cockpit model of the car `name` (a key of COCKPITS) in the arcade car's frame, as car() gives the body. None when
    the ROM has no such model at that place (a version that is not the Japan ROM)."""
    base, count, block = COCKPITS[name]
    try:
        points, records = _records(data, base)
        block_points, _ = _records(data, block)
    except DeluxeError:
        return None
    if len(points) != count:
        return None
    colours = palette(data)
    front = max(p[2] for q in car(data, name).whole for p in q.p)
    move = front - max(z for _, _, z in block_points) * UNIT
    at = [(x * UNIT, y * UNIT, z * UNIT + move) for x, y, z in points]
    quads = []
    for corners, entry in _faces(records):
        if len(set(corners)) < 3:
            continue
        p = [at[v] for v in corners]
        if len(p) == 3:
            p.append(p[2])
        quads.append(WorldQuad(tuple(p), colours[entry]))
    return quads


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
# - the sky: plane B of the Mega Drive VDP, read by `deluxe32x_sky` (docs/STUDY-32X-SKY.md), with its dither blended.
# - the checkpoints: two gates at one third and at two thirds of the lap (the ROM's own are not read yet).
# ---- The road data of the game logic (docs/ROADMAP.md, M13 step 6) ----
# The 68000 program has its own ground for the cars, apart from the models that the SH2 processors draw: for each course a
# grid of 64 by 64 words and a block of cells. A cell is 512 world units, and it holds convex polygons of 28 bytes. The
# program finds the polygon under a point with four edge tests, takes the height from a plane, and reads the surface type,
# the timing line, the road direction and the road section from the polygon. Where no polygon is, the car cannot go.
# The road tables are at the same places in the USA ROM and the Japan ROM: the pointer table is at 0x7692 here (0x742C in the
# USA ROM). Found with the public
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


def _rom(address: int) -> int:
    """The ROM offset of an address of the 68000 program (0x88xxxx: the first megabyte. 0x9xxxxx: the second)."""
    address &= 0xFFFFFF
    return address - 0x900000 + 0x100000 if address >= 0x900000 else address - 0x880000


def course_sections(data: bytes, name: str) -> tuple[list[tuple[float, float]], list[int]]:
    """The road sections of the course `name`: the centre of each one (x, z in world units of the game logic), and for
    each one the section of the main route that it belongs to. A section of a pit lane or of the other route of a fork
    has the number of a main section there, and a main section has its own number."""
    course = next(k for k, c in enumerate(COURSES) if c[0] == name)
    centres, owner = (_rom(struct.unpack_from(">L", data, LINE_TABLES + _shift(data, "LINE_TABLES") + 20 * course + 4 * k)[0]) for k in range(2))
    count = max(p.section for p in road_polygons(data, name)) + 1
    return ([tuple(float(v) for v in struct.unpack_from(">hh", data, centres + 4 * k)) for k in range(count)],
            list(data[owner:owner + count]))


def start_grid(data: bytes, name: str) -> list[tuple[int, int, int, int]]:
    """The start places of the course `name` for the first car type: 16 records (x, height, z, heading) in the units of
    the game logic. The first record is the player, at the back. A heading of 0 is along +z."""
    course = next(k for k, c in enumerate(COURSES) if c[0] == name)
    table = _rom(struct.unpack_from(">L", data, START_GRIDS + _shift(data, "START_GRIDS"))[0])
    at = _rom(struct.unpack_from(">L", data, table + 4 * course)[0])
    return [struct.unpack_from(">hhhH", data, at + 8 * k) for k in range(16)]


def racing_line(data: bytes, name: str) -> list[tuple[int, int, int]]:
    """The first line of the computer drivers on the course `name`, the racing line on the main route: one record
    (x, z, speed) for each main section, from the start and finish line. A speed of 0 is full speed, and a negative
    number is a corner. The ROM has more lines after it (on Sand Park one of them takes the other route of the fork)."""
    course = next(k for k, c in enumerate(COURSES) if c[0] == name)
    block = _rom(struct.unpack_from(">L", data, LINE_TABLES + _shift(data, "LINE_TABLES") + 20 * course + 16)[0])
    centres, owner = course_sections(data, name)
    return [struct.unpack_from(">hhh", data, block + 6 * k) for k in range(sum(1 for k in range(len(centres)) if owner[k] == k))]


# (arcade units) the player starts at point 0 of the line that the builder makes (`convert.lap.centreline`), and that point is the
# middle of the first 10 units of its road: 4.1 units past the start of the line of the course on Highland, 6.6 on Sand Park.
START_LEAD = 5.5
LANE_NEAR = 60.0      # (arcade units, about metres) a left-out lane whose each polygon is this near the racing line joins the ground
# The splits of a course (his report of 2026-12-08): where the road goes on both sides of an island, the sections of the
# flagged branch (flag 2 of a polygon, with a main section for each), first and last. The builder makes one road band along
# the racing line, and the branch that the line does not take was a verge. That branch is a fork now, as the forks of a
# custom track (report 24): the player can drive both branches on road. On Highland: the island after the river bend
# (sections 211 to 216 beside the main sections 95 to 100: the line takes the main sections) and the island and the
# divider before the bridge (217 to 225 beside 108 to 116: the line takes the flagged sections). The two ROMs have the
# same sections on Highland.
SPLIT_SECTIONS = {"HIGHLAND": ((211, 216), (217, 225))}
# On Sand Park (GitHub issue 8, report 3): the shortcut across the middle, from the second split line of the game to the
# main section 172 of the Japan ROM. It is 884 units long, and the main route there is 1,018 (the line takes the main
# sections). Before, it was not ground, and a wall stood where it leaves the road. The two ROMs number its sections in
# different ways (Japan: 198 to 235 beside 135 to 172, USA: 191 to 225 beside 131 to 165). In both, the shortcut is the
# flagged sections whose main sections are the second split line and after it.
SHORTCUTS = frozenset({"SAND PARK"})
# The pit lane of Sand Park (GitHub issue 8, report 5): a road beside the main sections 3 to 6, after the start line, with an
# island under the building between it and the main road (Japan: sections 236 to 239, USA: 226 to 229). The 32X has no pit
# stop on it, but a car can drive on it. As a lane (`_near_lanes`) it was ground, but the scans of the builder stop at the
# island: no collision quad covered it, and a wall stood across each of its ends. Now it is a fork. In both ROMs it is the
# flagged sections whose main sections come before the second split line.
PIT_LANE_FORKS = frozenset({"SAND PARK"})
# The pit lane of Highland (GitHub issue 11): a road beside the start straight, sections 203 to 210 in both ROMs. It goes across
# the start line: its main sections are the last two and the first six.
START_LANES = {"HIGHLAND": (203, 210)}


def split_sections(data: bytes, name: str) -> tuple:
    """The splits of the course `name`: (first, last) for each one, the flagged sections of its other branch
    (SPLIT_SECTIONS, the pit lane of a course of PIT_LANE_FORKS, and the shortcut of a course of SHORTCUTS)."""
    out = SPLIT_SECTIONS.get(name, ()) + ((START_LANES[name],) if name in START_LANES else ())
    if name in SHORTCUTS or name in PIT_LANE_FORKS:
        _, owner = course_sections(data, name)
        second = min(p.section for p in road_polygons(data, name) if p.timing == TIMING_SPLIT_TWO and owner[p.section] == p.section)
        runs = (("pit lane", PIT_LANE_FORKS, lambda m: m < second), ("shortcut", SHORTCUTS, lambda m: m >= second))
        for what, courses, wanted in runs:            # (in the order of the lap: the pit lane, then the shortcut)
            if name not in courses:
                continue
            branch = [k for k in range(len(owner)) if owner[k] != k and wanted(owner[k])]
            if not branch or branch != list(range(branch[0], branch[-1] + 1)):
                raise DeluxeError(f"{name}: the sections of the {what} ({branch}) are not one run")
            out += ((branch[0], branch[-1]),)
    return out


FORK_END_TRIES = 3          # (`_split_branches`: the ends of a fork line go out by up to 2 more main sections)


def _split_branches(name: str, splits: tuple, centres: list, owner: list, used: set, line, index) -> list:
    """For each split `splits` of the course `name` (`split_sections`): (the fork (`custom.fork_line`: line, split point, join point),
    the sections of the branch that the racing line does not take). That branch is the flagged sections or their main
    sections, the one with fewer sections under the line (`used`). The line of the fork is the centres of its sections in
    the order of their main sections, from the point of `line` at the main section before the branch to the point at the
    main section after it. `index`: a `_TriIndex` of the ground."""
    import numpy as np
    from vrtools import custom
    out = []
    for first, last in splits:
        over_start = START_LANES.get(name) == (first, last)      # (its main sections go on from the last one to section 0)
        laps = sum(owner[k] == k for k in range(len(owner)))
        flagged = sorted(range(first, last + 1), key=lambda k: owner[k] - laps * (over_start and owner[k] > laps // 2))
        mains = [owner[k] for k in flagged]
        if any(owner[k] == k for k in flagged) or mains != [(mains[0] + k) % laps for k in range(len(mains))]:
            raise DeluxeError(f"{name}: the sections {first} to {last} are not one branch beside the main route")
        branch = flagged if len(used & set(flagged)) < len(used & set(mains)) else mains
        # The ends: the line at the main section before the branch and at the one after it. GitHub issue 8, report 5: from
        # there, the line of the Sand Park pit lane cut the tips of the island beside it (points off the ground). Then the
        # ends go one main section farther out, up to FORK_END_TRIES times, and the line comes in at a smaller angle.
        for more in range(FORK_END_TRIES):
            ends = [np.array(centres[m]) / LOGIC_UNITS for m in ((mains[0] - 1 - more) % laps, (mains[-1] + 1 + more) % laps)]
            ends = [line[int(np.argmin(np.hypot(line[:, 0] - e[0], line[:, 1] - e[1])))] for e in ends]
            pts = [ends[0]] + [np.array(centres[k]) / LOGIC_UNITS for k in branch] + [ends[1]]
            try:
                fork = custom.fork_line(np.array(pts), index, line, f"{name}, the split of sections {first} to {last}",
                                        over_start=over_start)
                break
            except custom.CustomError as e:
                error = e
        else:
            raise DeluxeError(str(error)) from None
        out.append((fork, frozenset(branch)))
    return out


def _near_lanes(left_out: list, fine) -> list:
    """The polygons of `left_out` (a second route that the racing line does not go over) that join the ground: each group
    of connected polygons whose each polygon is within LANE_NEAR of the racing line `fine`. This is a lane beside the
    route, as the pit lane of Highland and the grass between it and the road (report D6 of docs/ROADMAP.md: without
    it a wall stood at each edge of that grass). A route that goes away from the line stays out, unless it is a split
    (`split_sections`: the shortcut of Sand Park). The road of such a lane joins as a verge (`course_source`)."""
    import numpy as np
    parent = list(range(len(left_out)))

    def root(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    owner = {}
    for k, p in enumerate(left_out):
        for corner in p.corners:
            key = (round(corner[0]), round(corner[2]))
            if key in owner:
                parent[root(k)] = root(owner[key])
            else:
                owner[key] = k
    near = []
    for p in left_out:
        centre = np.array(p.corners, dtype=float)[:, [0, 2]].mean(0) / LOGIC_UNITS
        near.append(float(np.min(np.hypot(fine[:, 0] - centre[0], fine[:, 1] - centre[1]))) <= LANE_NEAR)
    far_groups = {root(k) for k in range(len(left_out)) if not near[k]}
    return [p for k, p in enumerate(left_out) if root(k) not in far_groups]


# vr-complete (GitHub issue 8, report 5: lines that flicker, and fences that the sand covers). The 32X sorts each face by a mode
# of its header (bits 1 to 3): 0 the average depth of its corners, 2 the nearest, 4 the farthest, 6, 8 and 10 the farthest
# plus 24, 16 and 36 arcade units. The road and the sand have the last three modes, so a line, a window or a fence comes after
# the ground near it. The arcade has no such modes. The builder writes the mode into the colour word of the face
# (`WorldQuad.sort`, 1 to 6 for these six modes), and the program sorts the face as the 32X does (model1_video.cpp).
# (Before, 0.10.0 cut each line on its road faces and sorted each face by its farthest corner. A comparison with a depth
# buffer at 480 x 270, over 62 views of Sand Park and 58 of Highland: 0.62 and 0.90 percent of wrong pixels then, 0.54 and 0.50
# now. The pixels of ground lines that their own ground hides: 85 and 81 for each view then, 3 now.)
SORT_MODES = 0x0E
# The header bit of a face that the 32X draws only when it faces the camera (GitHub issue 8, report 6). About half of the faces
# have it. Before, the builder made each face one-sided: the windows of far walls, trees and the high road from below went away.
ONE_SIDED = 0x10
SPLIT_JOIN = 0.5      # (arcade units) corners of two road sections this near are one corner (`split_line`)


def sort_of(flags: int) -> int:
    """The `WorldQuad.sort` of a face with the header `flags`."""
    mode = (flags & SORT_MODES) >> 1
    return mode + 1 if mode < 6 else 3            # (12 and 14: no face has them. The 32X takes the farthest corner)


# A face that lies on another face, both with the farthest corner as their sort depth: a line on its road face, a window on its
# wall (GitHub issue 11). When the view is square to the edge where the two end, the two depths are equal but for the rounding
# of the corners, and the program, which sorts by the exact depth, drew the road over its line. The 32X puts the faces in steps
# of 1/8 unit and draws the faces of one step in the order of its data, the road first. So such a face has a rule of its own,
# and the program sorts it 1/8 unit nearer.
SORT_FARTHEST = 3
SORT_ON_FACE = 7
ON_FACE_PLANE = 0.2   # (arcade units) the corners of the face are this near the plane of the face under it (a road face with a
                      # twist: two lines of Highland are 0.15 off its plane)
ON_FACE_EDGE = 0.1    # and not farther than this past its edges (the corners in the ROM are in steps of 1/32)


def faces_on_faces(faces: list) -> set[int]:
    """The numbers of the faces of `faces`, (corners, sort rule, piece of the ground) in the order of the ROM, that lie on a
    larger face with the same rule SORT_FARTHEST. In one piece, the face under it comes first in the ROM."""
    import numpy as np
    known = []
    for k, (corners, rule, piece) in enumerate(faces):
        if rule != SORT_FARTHEST:
            continue
        p = np.array(corners, dtype=float)
        normal = sum((np.cross(p[i] - p[0], p[i + 1] - p[0]) for i in range(1, len(p) - 1)), np.zeros(3))
        size = float(np.linalg.norm(normal))
        if size > 1e-6:
            known.append((k, piece, p, normal / size, size))
    if not known:
        return set()
    low, high = np.array([p.min(0) for _, _, p, _, _ in known]), np.array([p.max(0) for _, _, p, _, _ in known])
    sizes, reach = np.array([size for *_, size in known]), ON_FACE_PLANE + ON_FACE_EDGE
    out = set()
    for k, piece, p, _, size in known:
        under = (low <= p.min(0) + reach).all(1) & (high >= p.max(0) - reach).all(1) & (sizes > size)
        for j in np.flatnonzero(under):
            other, home, q, normal, _ = known[j]
            if (home == piece and other > k) or np.abs((p - q[0]) @ normal).max() > ON_FACE_PLANE:
                continue
            edges = np.roll(q, -1, axis=0) - q
            inward = np.cross(normal, edges) / np.maximum(np.linalg.norm(edges, axis=1), 1e-9)[:, None]
            if all(((p - corner) @ way).min() >= -ON_FACE_EDGE for corner, way in zip(q, inward)):
                out.add(k)
                break
    return out


# A long face of a road with the average depth of its corners as its sort depth (GitHub issue 11, numbers 15 and 19): the road
# on the far side of the arrow signs of Highland (58 to 153 units long). Nearly all other road faces have the farthest corner
# plus 16 units. From the driving direction of the 32X the average is far enough. In reverse, or from the high camera of a
# replay, it was nearer than an arrow sign in front of the road, and the road covered the sign. So such a face takes the rule
# of the road next to it.
SORT_AVERAGE = 1
SORT_ROAD = 5
LONG_FACE = 50.0      # (arcade units) the longest edge of such a face is longer
LEVEL_FACE = 0.85     # the vertical part of its normal is larger
SHARED_EDGE = 0.3     # (arcade units) two edges this near each other, for more than one unit of their length, are one edge


def _share_an_edge(p, q) -> bool:
    import numpy as np
    for a, b in zip(np.roll(p, 1, axis=0), p):
        length = float(np.linalg.norm(b - a))
        if length < 1:
            continue
        way = (b - a) / length
        for c, d in zip(np.roll(q, 1, axis=0) - a, q - a):
            s, t = float(c @ way), float(d @ way)
            if (np.linalg.norm(c - s * way) < SHARED_EDGE and np.linalg.norm(d - t * way) < SHARED_EDGE
                    and min(max(s, t), length) - max(min(s, t), 0) > 1):
                return True
    return False


def long_road_faces(faces: list) -> set[int]:
    """The numbers of the faces of `faces`, (corners, sort rule), that are a long part of a road with the rule SORT_AVERAGE: long
    and level, with an edge on a level face of the rule SORT_ROAD, or on another long face of this kind."""
    import numpy as np
    points = [np.array(corners, dtype=float) for corners, _ in faces]

    def level(p):
        normal = sum((np.cross(p[i] - p[0], p[i + 1] - p[0]) for i in range(1, len(p) - 1)), np.zeros(3))
        return abs(normal[1]) > LEVEL_FACE * max(float(np.linalg.norm(normal)), 1e-9)
    left = {k for k, p in enumerate(points) if faces[k][1] == SORT_AVERAGE
            and np.linalg.norm(p - np.roll(p, 1, axis=0), axis=1).max() > LONG_FACE and level(p)}
    known, out = [k for k, p in enumerate(points) if faces[k][1] == SORT_ROAD and level(p)] if left else [], set()
    while known:
        low, high = np.array([points[k].min(0) for k in known]), np.array([points[k].max(0) for k in known])
        found = set()
        for k in left:
            p = points[k]
            near = (low <= p.max(0) + SHARED_EDGE).all(1) & (high >= p.min(0) - SHARED_EDGE).all(1)
            if any(_share_an_edge(p, points[known[j]]) for j in np.flatnonzero(near)):
                found.add(k)
        out, left, known = out | found, left - found, sorted(found)
    return out


def split_line(polygons, section: int, timing: int, before: int | None = None) -> tuple[tuple[float, float], tuple[float, float]]:
    """The two ends (x, z in arcade units) of the split line `timing` of the game on the main route (GitHub issue 8, report 6):
    the edge between the road of `section`, the section with this timing number, and the road of the section before it. The game
    paints its yellow line along this edge, and a car crosses the split there. (Before, a C.P. gantry stood at the centre of
    the section, 7 to 14 units past the line, and up to 19 degrees off it.) `before`: the section before it (None: the number before)."""
    road = [p for p in polygons if p.surface in SURFACE_ROAD and p.layer == 0]
    here = [p for p in road if p.section == section and p.timing == timing]
    last = section - 1 if before is None else before
    ends = [(c[0], c[2]) for p in road if p.section == last for c in p.corners]
    shared = sorted({(c[0], c[2]) for p in here for c in p.corners
                     if any(math.dist((c[0], c[2]), b) < SPLIT_JOIN * LOGIC_UNITS for b in ends)})
    pairs = [(a, b) for k, a in enumerate(shared) for b in shared[k + 1:]]
    if not pairs:
        raise DeluxeError(f"the road of section {section} does not meet the road of the section before it")
    return tuple((x / LOGIC_UNITS, z / LOGIC_UNITS) for x, z in max(pairs, key=lambda ab: math.dist(*ab)))


def course_source(data: bytes, name: str):
    """The course `name` (a name of COURSES) in the shape of a `ps2.course.Ps2Course`, for `convert.ps2course.convert` and
    `arcade.ps2entry.convert_ps2_course` (`coursekit.make_course` makes it).

    What the cars see is the game's own road data (docs/ROADMAP.md, M13 step 6): the ground is the road polygons of the
    main route with their heights and surface types, a wall stands at each edge of that ground, the line is the racing
    line of the game from the start and finish line, and the two checkpoints are the two split lines of the game. The
    pit lanes are a part of the ground only near the line (`_near_lanes`). The other branch of a split (`split_sections`: an
    island of Highland, the pit lane and the shortcut of Sand Park) is a fork of the course, as a fork of a custom track. What the player
    sees is the ground models, as before."""
    import numpy as np
    from vrtools import coursekit
    from vrtools.convert.ps2course import _TriIndex
    _, grid, pal = next(c for c in COURSES if c[0] == name)
    faces, pieces = [], []
    for cell in struct.unpack_from(">1024I", data, grid):
        if cell == EMPTY_CELL:
            continue
        headers = []
        points, records = _records(data, cell - ROM_AT, headers)
        for (corners, entry), flags in zip(_faces(records), headers):
            p = [tuple(c / COURSE_UNITS for c in points[i]) for i in corners]
            p = [v for k, v in enumerate(p) if v != p[k - 1]]               # (a corner given two times)
            if len(p) >= 3:
                faces.append((p, entry, sort_of(flags), bool(flags & ONE_SIDED)))
                pieces.append(cell)
    on_faces = faces_on_faces([(p, sort, piece) for (p, _, sort, _), piece in zip(faces, pieces)])
    long_road = long_road_faces([(p, sort) for p, _, sort, _ in faces])
    faces = [(p, entry, SORT_ON_FACE if k in on_faces else SORT_ROAD if k in long_road else sort, sided)
             for k, (p, entry, sort, sided) in enumerate(faces)]
    tris, entries = [], []
    for p, entry, _, _ in faces:
        # A fan. The corners go the other way (GitHub issue 8): with `one_sided` the arcade draws a face from one side only,
        # as the 32X does for a face with ONE_SIDED. Drawn from both sides, such a face seen from its back came in front of
        # nearer faces (the arcade has no depth buffer): dark bands over the high road of Highland, and pieces of it that
        # went away. `whole_faces` below says which faces have two sides.
        for k in range(1, len(p) - 1):
            if len({p[0], p[k], p[k + 1]}) == 3:
                tris.append((p[0], p[k + 1], p[k]))
                entries.append(entry)
    tris, entries = np.array(tris, dtype=float), np.array(entries)
    # the ground of the cars: the road polygons
    scale = np.array([1 / LOGIC_UNITS, 1 / LOGIC_HEIGHTS, 1 / LOGIC_UNITS])
    every = road_polygons(data, name)

    def triangles(polygons, verge=frozenset()):
        out, road, section = [], [], []
        for p in polygons:
            c = np.array(p.corners) * scale
            for k in range(1, len(c) - 1):
                # (the area in the ground plane, by hand: numpy 2.5 has no cross product of 2-dimensional vectors)
                u, v = c[k] - c[0], c[k + 1] - c[0]
                if abs(float(u[0] * v[2] - u[2] * v[0])) > 1e-6:
                    out.append((c[0], c[k], c[k + 1]))
                    road.append(p.surface in SURFACE_ROAD and id(p) not in verge)
                    section.append(p.section)
        return np.array(out), np.array(road, dtype=bool), np.array(section)
    # The line: the racing line of the game, from the start and finish line, along +z there. (The centres of the road
    # sections are not a line to drive: where a pit lane joins, a centre is in the middle of the two roads.)
    centres, owner = course_sections(data, name)
    main = [k for k in range(len(centres)) if owner[k] == k]
    # Our player starts at the place of the 32X player (GitHub issue 12), on the yellow lines of the start: the first point of the
    # line is START_LEAD before that place. Before, it was the first point of the racing line, and the race started 16 units past
    # the place of the 32X player on Sand Park and 10 on Highland.
    _, fine = coursekit.round_line(np.array([(x, z) for x, z, _ in racing_line(data, name)]) / LOGIC_UNITS)
    x, _, z, _ = start_grid(data, name)[0]
    at = int(np.argmin(np.hypot(fine[:, 0] - x / LOGIC_UNITS, fine[:, 1] - z / LOGIC_UNITS)))      # (`fine`: one point for each unit)
    fine = np.roll(fine, -round(at - START_LEAD), axis=0)
    line = fine[::int(coursekit.LINE_STEP)]
    # The ground: the polygons of the main route, and a second route (a flag of the polygon) only where the racing line
    # goes over it. Highland has such a lane beside its long straight. A pit lane joins only near the line (`_near_lanes`),
    # and the other route of a fork only as a split (`split_sections`).
    all_tris, _, all_sections = triangles(every)
    all_index = _TriIndex(all_tris)
    used = {int(all_sections[i]) for x, z in fine for i, _ in all_index.at(float(x), float(z))}
    # The other branch of a split (`split_sections`) is a part of the ground, with its road as road: it is a fork.
    splits = split_sections(data, name)
    split = {k for first, last in splits for k in range(first, last + 1)}
    polygons = [p for p in every if not p.flags & 6 or p.section in used or p.section in split]
    lane = _near_lanes([p for p in every if p.flags & 6 and p.section not in used and p.section not in split], fine)
    # The road of such a lane is a verge (it slows the car, as grass does), not road: as road it joined the road band of
    # the builder, and the lines of the other drivers spread over the grass to it (Highland: 1,500 frames of fast turns,
    # not 107). With no lane road in the ground, a wall stood where the grass meets it, and a car that slid over the grass
    # crashed there (report D6, his drive of 2026-12-01). Now the grass and the lane are one ground with no wall between.
    lane_road = {id(p) for p in lane if p.surface in SURFACE_ROAD}
    polygons += lane
    ground, tarmac, sections = triangles(polygons, lane_road)
    # The road of a fork: the road of the branch that the line does not take, nearer to the line of the fork than to the
    # racing line (the road where the two branches meet stays the road of the course).
    split_branches = _split_branches(name, splits, centres, owner, used, line, _TriIndex(ground))
    forks = [fork for fork, _ in split_branches]
    fork_ground = np.zeros(len(ground), dtype=bool)
    middle = ground[:, :, [0, 2]].mean(1)
    for (f, a, b), branch in split_branches:
        near = lambda pts: np.min(np.hypot(middle[:, None, 0] - pts[None, :, 0], middle[:, None, 1] - pts[None, :, 1]), axis=1)
        beside = line[a:b + 1] if a < b else np.concatenate([line[a:], line[:b + 1]])      # (`START_LANES`)
        fork_ground |= tarmac & np.isin(sections, list(branch)) & (near(f) < near(beside))
    # The checkpoints: the two split lines of the game. A split line of the other route of a fork is not on the line.
    splits = [sorted({p.section for p in polygons if p.timing == t and owner[p.section] == p.section}) for t in (TIMING_SPLIT_ONE, TIMING_SPLIT_TWO)]
    if not all(splits):
        raise DeluxeError(f"{name}: a split line of the game is not on the main route")
    gate_sections = [found[0] for found in splits]
    gate_lines = [split_line(every, s, t) for s, t in zip(gate_sections, (TIMING_SPLIT_ONE, TIMING_SPLIT_TWO))]
    try:
        course = coursekit.make_course(name, tris, entries, palette(data, pal), ground, tarmac, line,
                                       [np.mean(ends, axis=0) for ends in gate_lines],
                                       start_height=start_grid(data, name)[0][1] / LOGIC_HEIGHTS,
                                       forks=[f for f, _, _ in forks], fork_ground=fork_ground, one_sided=True)
    except coursekit.CourseError as e:
        raise DeluxeError(str(e)) from None
    course.flat_scenery = True           # (convert.ps2course.scenery: unlit, and no faces thinned. GitHub issue 8, report 5)
    # The faces as the 32X has them, with the corners the other way as above: (corners, colour, sort, one-sided) (`scenery` takes
    # them, not the triangles: the sort depth of a face needs all its corners).
    colours = palette(data, pal)
    course.whole_faces = [(-(np.array([p[0], *p[:0:-1]]) - course.kit_origin), colours[entry], sort, sided) for p, entry, sort, sided in faces]
    # The two ends of each split line in the same frame: the C.P. gantries stand on them (`arcade.ps2entry.gantry_places`).
    course.gate_lines = [-(np.array([(x, course.kit_origin[1], z) for x, z in ends]) - course.kit_origin) for ends in gate_lines]
    # The yellow lines of the start begin at the edge between the last main section and section 0 (`arcade.ps2entry.start_place`).
    start = split_line(every, 0, TIMING_START, before=main[-1])
    course.start_line = -(np.array([(x, course.kit_origin[1], z) for x, z in start]) - course.kit_origin)
    course.steady_middle = True          # (convert.ps2course.build_lap: the line of the builder is the racing line of the game)
    course.deluxe_props = turning_props(data, name)     # (arcade.ps2entry: frame objects, or the first frame in the cells)
    from vrtools import deluxe32x_sky
    course.deluxe_sky = deluxe32x_sky.undither(deluxe32x_sky.plane(data, version(data), name))   # (convert.ps2course.panorama)
    course.deluxe_report = {**course.source_report, "road_polygons": len(polygons), "sections": len(main), "split_sections": gate_sections,
                            "forks": [(len(f), a, b) for f, a, b in forks], "fork_road_triangles": int(fork_ground.sum()),
                            "faces": len(faces), "faces_on_faces": len(on_faces), "long_road_faces": len(long_road)}
    return course
