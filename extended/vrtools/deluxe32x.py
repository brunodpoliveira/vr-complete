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
    its colour). A study function: the builder does not convert a 32X course yet."""
    _, grid, pal = next(c for c in COURSES if c[0] == name)
    colours = palette(data, pal)
    out = []
    for cell in struct.unpack_from(">1024I", data, grid):
        if cell == EMPTY_CELL:
            continue
        points, records = _records(data, cell - ROM_AT)
        out += [(tuple(points[i] for i in corners), colours[entry]) for corners, entry in _faces(records)]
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
