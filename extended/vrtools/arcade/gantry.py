"""Phase 26 stage 2 (Task 11): the converted courses' own copy of the arcade's start gantry, its lettering readable from behind.

The arcade's start gantry (spawn-list handler 0xffb07f; `docs/formats/model1-course-tables.md` §12) waves: each time it is
drawn (boot 0xffb0dc..0xffb25f) it hands `0xff84a2` frame `counter & 31` (entity +0x1c, incremented after each draw) of its
object list, 32 pointers (boot 0xfdc033) to records `(poly, tex, size)` each followed by a zero word (`0xff84a2` reads triples
until poly is 0; `size` only adds to the frame's record count at 0x5011a0, the renderer reads to the end marker). Each frame is
a polygon-ROM object of 141 records (117 quads): two posts, a white banner of narrow strips that swings 2.4 units fore and aft
over the cycle, and 23 red letter quads ("START") whose corners stand 0.52-1.18 units in front of its surface, every record two-sided. Seen from behind, the
letters are farther than the banner and its strips cover them in the painter's sort: a blank striped banner (the owner's
report on reverse Alpine and Diablo Canyon). The originals and the attract mode draw the same list.

Here (option B, the owner's choice), at build time: each frame read from the ROM, its records copied unchanged, followed by its
letters mirrored left to right about the banner's centre and standing as far behind that frame's banner as they stand in front
(`gates.mirror_behind`, Task 9's copy, following the banner's strips under each corner), one-sided and facing backwards; the 32
objects in free polygon ROM; a new list with its records and one colour run (the frames' entries, the same in every frame, then
the copies' entry) in a reserved block (`tencourse.start_gantry_address`); the converted courses' start-gantry entity names the
new list. Nothing of the arcade's own is written."""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass

from vrtools.arcade.colours import TABLE_BASE, colour_table
from vrtools.arcade.patch import Allocator, PatchError, poly_free_runs, write_colour_entries, write_polygons, write_program_blob
from vrtools.arcade.polyrom import Quad, _one_sided_corners, _pack_record, decode_object, quads
from vrtools.arcade.romset import V60_PROGRAM, RomSet
from vrtools.convert.gates import mirror_behind

START_GANTRY_OBJECTS = 0xFDC033   # boot ROM: the start gantry's object list in all three originals' spawn lists
FRAMES = 32                       # the handler takes frame (counter & 0x1f)
RECORD_BYTES = 16                 # (poly, tex, size) and the zero word that ends 0xff84a2's walk
LIST_BYTES = FRAMES * (4 + RECORD_BYTES)   # the 32 pointers, then the 32 records
BLOCK_BYTES = 1024                # the reserved block: the list (640 bytes), then the colour run (2 bytes an entry: 286 bytes)
BANNER_MIN_HEIGHT = 3.0           # arcade units: a banner strip is 3.8 tall (y 8.7-12.5); the tallest letter 2.5
MOVE_EPS = 0.01                   # a quad that moves more than this over the frames waves with the banner (the posts stand still)
LETTER_DEPTH = (0.25, 2.0)        # a letter stands this far in front of the banner at every corner (measured 0.52-1.18: each
                                  # corner's distance in front of the banner's surface under it, over the 32 frames)
_EPS = 0.05                       # the letters lie inside the banner's x and y span within this
_UPRIGHT = 0.75                   # |stored normal y| below this: upright (the S's lower bar leans to 0.51; the posts' caps are 1)


class GantryError(PatchError):
    pass


def frame_records(rs: RomSet, objects: int = START_GANTRY_OBJECTS) -> list[tuple[int, int, int]]:
    """The (poly word, tex, size) of each of the 32 frames of the object list at `objects`."""
    out = []
    for k in range(FRAMES):
        rec = struct.unpack("<I", rs.read_v60(objects + 4 * k, 4))[0]
        poly, tex, size, end = struct.unpack("<4I", rs.read_v60(rec, RECORD_BYTES))
        if end or not poly or not size or poly & 0x800000:
            raise GantryError(f"frame {k}: record {rec:#x} is not one (poly, tex, size) then 0: {poly:#x} {tex:#x} {size} {end:#x}")
        out.append((poly, tex, size))
    return out


def frame_quads(rs: RomSet, rec: tuple[int, int, int]) -> list[Quad]:
    poly, tex, size = rec
    return quads(decode_object(rs.polygons, poly, size), tex)


def _height(q: Quad) -> float:
    ys = [p[1] for p in q.p]
    return max(ys) - min(ys)


class Surface:
    """The banner's surface z(x, y) over its strips: each banner quad split into two triangles in the (x, y) plane, z
    interpolated over the triangle holding (x, y) (or, outside every triangle, extrapolated over the nearest)."""

    def __init__(self, qs: list[Quad]):
        self.tris = []
        for q in qs:
            for a, b, c in ((q.p[0], q.p[1], q.p[2]), (q.p[0], q.p[2], q.p[3])):
                det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
                if abs(det) > 1e-9:
                    self.tris.append((a, b, c, det))
        if not self.tris:
            raise GantryError("the banner has no surface")
        xs = [p[0] for q in qs for p in q.p]
        ys = [p[1] for q in qs for p in q.p]
        self.x0, self.x1, self.y0, self.y1 = min(xs), max(xs), min(ys), max(ys)

    def __call__(self, x: float, y: float) -> float:
        best = None
        for a, b, c, det in self.tris:
            u = ((b[0] - x) * (c[1] - y) - (c[0] - x) * (b[1] - y)) / det
            v = ((c[0] - x) * (a[1] - y) - (a[0] - x) * (c[1] - y)) / det
            w = 1.0 - u - v
            worst = min(u, v, w)
            if best is None or worst > best[0]:
                best = (worst, u * a[2] + v * b[2] + w * c[2])
            if worst >= -1e-9:
                break
        return best[1]


def _moving(frames: list[list[Quad]]) -> list[bool]:
    """Per quad index: it moves more than MOVE_EPS over the frames."""
    return [max(math.dist(a, b) for f in frames for a, b in zip(frames[0][i].p, f[i].p)) > MOVE_EPS for i in range(len(frames[0]))]


@dataclass(frozen=True)
class Parts:
    banner: tuple[int, ...]       # quad indices (as `quads` lists them) of the banner's strips
    letters: tuple[int, ...]      # of the lettering
    front: int                    # -1: the letters stand on the banner's -z side (the side they read from), +1: on its +z side


def gantry_parts(frames: list[list[Quad]], depth: tuple[float, float] = LETTER_DEPTH) -> Parts:
    """The banner (the upright quads at least BANNER_MIN_HEIGHT tall that move over the frames: the posts stand still) and the
    lettering (the other moving upright quads inside the banner's x and y span, standing LETTER_DEPTH in front of it at every
    corner, all on one side), the same quads in every frame. GantryError when the frames differ in shape or a frame has no
    banner, no lettering or lettering on both sides. `depth` (Phase 33 stage 2): the range a letter's corners stand in front of
    the banner (the checkpoint gantries' come as near as 0.19: CHECKPOINT_DEPTH)."""
    n = len(frames[0])
    if any(len(f) != n for f in frames):
        raise GantryError("the frames differ in their number of quads")
    moving = _moving(frames)
    upright = [all(abs(f[i].normal[1]) < _UPRIGHT for f in frames) for i in range(n)]
    banner = tuple(i for i in range(n) if moving[i] and upright[i] and min(_height(f[i]) for f in frames) >= BANNER_MIN_HEIGHT)
    if not banner:
        raise GantryError("no banner: no tall upright quad moves")
    found = set()
    for f in frames:
        zb = Surface([f[i] for i in banner])
        letters, sides = [], set()
        for i in range(n):
            if i in banner or not (moving[i] and upright[i]):
                continue
            pts = f[i].p
            if any(not (zb.x0 - _EPS <= x <= zb.x1 + _EPS and zb.y0 - _EPS <= y <= zb.y1 + _EPS) for x, y, _ in pts):
                continue
            d = [zb(x, y) - z for x, y, z in pts]                  # > 0: on the banner's -z side
            lo, hi = depth
            if all(lo <= v <= hi for v in d):
                sides.add(-1)
            elif all(lo <= -v <= hi for v in d):
                sides.add(1)
            else:
                continue
            letters.append(i)
        if not letters or len(sides) != 1:
            raise GantryError(f"a frame has {len(letters)} lettering quads on {len(sides)} sides")
        found.add((tuple(letters), sides.pop()))
    if len(found) != 1:
        raise GantryError("the lettering is not the same quads in every frame")
    letters, front = found.pop()
    return Parts(banner, letters, front)


def check_lettering(frames: list[list[Quad]], parts: Parts, colour) -> int:
    """The lettering found is all of it: every quad that moves with the banner and has a letter's colour word (`colour(tex)`)
    is among `parts.letters` in every frame (a letter outside LETTER_DEPTH would otherwise be left out without a copy).
    Returns the letters' one colour word; GantryError naming the frame and the quads otherwise."""
    words = {colour(f[i].tex_adr) for f in frames for i in parts.letters}
    if len(words) != 1:
        raise GantryError(f"the lettering reads {len(words)} colour words")
    word = words.pop()
    moving = _moving(frames)
    for k, f in enumerate(frames):
        missed = [i for i in range(len(f)) if moving[i] and i not in parts.letters and colour(f[i].tex_adr) == word]
        if missed:
            raise GantryError(f"frame {k}: quads {missed} move with the banner in the lettering's colour but are not lettering "
                              f"(outside {LETTER_DEPTH} in front of the banner or its span)")
    return word


def mirrored_letters(qs: list[Quad], parts: Parts, tex: int) -> list[Quad]:
    """One frame's letters mirrored left to right about the banner's centre and standing as far behind its banner as they stand
    in front (`gates.mirror_behind`, each corner over the strip under it), one-sided, on colour entry `tex`. The corner order is
    kept (the face turned half round: readable from behind, its first three corners' right-hand normal turned with it, so it is
    drawn from behind only) and the stored normal is the letter's turned half round, (-nx, ny, -nz): away from the side it is
    seen from, the originals' convention (the letter's own points away from the front)."""
    zb = Surface([qs[i] for i in parts.banner])
    centre = (zb.x0 + zb.x1) / 2
    out = []
    for i in parts.letters:
        q = qs[i]
        nx, ny, nz = q.normal
        out.append(Quad(mirror_behind(q.p, centre, zb), (-nx, ny, -nz), q.flags & ~0x4000, tex, one_sided=True))
    return out


_KEEP = ~(0x4000 | 0x1000 | 0x300 | 0x3)   # a copy's records keep the letter's other flag bits (z mode, light): sorted and lit as it


def copy_records(copies: list[Quad], advance: bool = True) -> bytes:
    """The copies as records appended to a frame: each a chain of its own, a link-0 record setting the old edge (its corners 1,
    0) and a link-2 record drawing (0, 1, 2, 3), back-face tested (bit 14 clear); `polyrom._one_sided_corners` makes the first
    three corners distinct. With `advance` the first record moves to the next colour entry (the copies' one entry)."""
    out = b""
    for k, q in enumerate(copies):
        if q.tex_adr != copies[0].tex_adr:
            raise GantryError("the copies read more than one colour entry")
        d = _one_sided_corners(tuple(q.p))
        base = q.flags & _KEEP
        out += _pack_record(base | 0x1 | (0x1000 if advance and k == 0 else 0), q.normal, d[1], d[0])
        out += _pack_record(base | 0x1 | (2 << 8), q.normal, d[2], d[3])
    return out


END_MARKER = _pack_record(0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))


def frame_object(rs: RomSet, rec: tuple[int, int, int], copies: list[Quad]) -> tuple[bytes, int]:
    """A frame's new object: its seed and records copied unchanged from the ROM, the copies' records, an end marker; and its
    record count (the record's size)."""
    poly, _, size = rec
    body = rs.polygons[4 * poly:4 * (poly + 6 + 10 * size)]
    if struct.unpack_from("<I", rs.polygons, 4 * (poly + 6 + 10 * size))[0] & 3:
        raise GantryError(f"the frame at {poly:#x} does not end after its {size} records")
    return body + copy_records(copies) + END_MARKER, size + 2 * len(copies)


@dataclass(frozen=True)
class Installed:
    address: int                  # program ROM: the list (32 pointers, then the 32 records), then the colour run
    objects: tuple[int, ...]      # polygon-ROM word address of each frame's new object
    object_bytes: int
    tex: int                      # the colour run's base entry (every frame's tex; never read, left erased)
    entries: int                  # entries written from tex + 1: the frames' (141), then the copies' (1)
    size: int                     # records in each new object (the frame's and the copies')
    letters: int                  # lettering quads copied per frame


def install_start_gantry(rs: RomSet, address: int, objects: int = START_GANTRY_OBJECTS) -> Installed:
    """Write the gantry's new frames into free polygon ROM (first fit over `patch.poly_free_runs`), their list and records at
    program-ROM `address` and the colour run right after them (`rs` is written in place; every target must be erased).
    GantryError when the frames do not share one colour pattern or the copies more than one colour."""
    recs = frame_records(rs, objects)
    frames = [frame_quads(rs, r) for r in recs]
    parts = gantry_parts(frames)
    table = colour_table(rs)
    objs = [decode_object(rs.polygons, p, s) for p, _, s in recs]
    if not all(o.records[0].tex_advance for o in objs):
        raise GantryError("a frame's first record reads its tex base entry")
    advances = {sum(r.tex_advance for r in o.records) for o in objs}
    if len(advances) != 1:
        raise GantryError(f"the frames read different numbers of colour entries: {sorted(advances)}")
    n = advances.pop()
    runs = {tuple(table.entry(t + i) for i in range(1, n + 1)) for _, t, _ in recs}     # the entries a frame reads: tex+1..tex+n
    if len(runs) != 1:
        raise GantryError(f"{len(runs)} colour patterns over the frames")
    words = list(runs.pop()) + [check_lettering(frames, parts, table.entry)]
    if LIST_BYTES + 2 * (1 + len(words)) > BLOCK_BYTES or address % 16:
        raise GantryError(f"the list and {len(words)} colour entries do not fit the {BLOCK_BYTES}-byte block at {address:#x}")
    tex = TABLE_BASE + (address + LIST_BYTES - V60_PROGRAM) // 2     # the run's base entry: never read (each frame's first record
                                                                     # advances), left erased; the frames' entries from tex + 1
    alloc = Allocator(poly_free_runs(rs))
    placed, total, size = [], 0, None
    for r, qs in zip(recs, frames):
        blob, size = frame_object(rs, r, mirrored_letters(qs, parts, tex + n + 1))
        placed.append(write_polygons(rs, blob, alloc.alloc(len(blob), align=4, unit="bytes")))
        total += len(blob)
    first = address + 4 * FRAMES
    lst = struct.pack(f"<{FRAMES}I", *(first + RECORD_BYTES * k for k in range(FRAMES)))
    lst += b"".join(struct.pack("<4I", w, tex, size, 0) for w in placed)
    write_program_blob(rs, address, lst)
    write_colour_entries(rs, {tex + 1 + i: w for i, w in enumerate(words)})
    return Installed(address, tuple(placed), total, tex, len(words), size, len(parts.letters))


# --- Phase 33 stage 2: the arcade's checkpoint gantries, their "C.P." readable from behind (the originals in reverse) ---
# Pascal, 16 Nov, after driving the stage 1 set: "some checkpoint flags are white without the C.P.". The four checkpoint gantries
# (spawn handlers 0xffb08a / 95 / a0 / ab; object lists 0xfdc0b3 and 0xfdc1b3 on Big Forest and Bay Bridge, 0xfdc133 and 0xfdc233
# on Acropolis) are drawn by the start gantry's routine (0xffb0dc): frame (counter & 31) of the list, a record of (poly, tex,
# size) triples ended by a zero word. Each frame is 132 two-sided records, 23 of them the letters, 0.19-1.41 units in front of
# the banner; from behind the banner's strips cover them. A whole copy of the frames, as the start gantry's, is 229 888 bytes a
# list (four lists: 919 552 against 360 936 usable). Here each frame keeps the ARCADE'S OWN OBJECT and gets a second, small
# object after it in its record: the 23 letters mirrored behind the banner (`mirrored_letters`), 46 records, one-sided, on the
# colour entry the arcade's own letters read (no new colour entry). 60 928 bytes of polygon ROM a list.
CHECKPOINT_OBJECTS = (0xFDC0B3, 0xFDC133, 0xFDC1B3, 0xFDC233)
CHECKPOINT_DEPTH = (0.15, 2.0)
CHECKPOINT_RECORD_BYTES = 28                                   # two triples and the zero word
CHECKPOINT_LIST_BYTES = FRAMES * (4 + CHECKPOINT_RECORD_BYTES)  # 1 024: the 32 pointers, then the 32 records


@dataclass(frozen=True)
class Lettered:
    address: int                  # program ROM: the new list (32 pointers, then 32 records of two triples)
    objects: int                  # the arcade's list it stands in for
    letters: tuple[int, ...]      # polygon-ROM word address of each frame's lettering object
    object_bytes: int
    tex: int                      # the lettering objects' tex: the entry before the arcade's own letters' entry
    size: int                     # records in a lettering object (2 a letter)


def install_checkpoint_lettering(rs: RomSet, address: int, objects: int, depth: tuple[float, float] = CHECKPOINT_DEPTH,
                                 exclude=()) -> Lettered:
    """The checkpoint gantry list `objects` with its lettering readable from behind: 32 lettering objects in free polygon ROM
    (first fit) and, at program-ROM `address` (16-aligned, CHECKPOINT_LIST_BYTES, erased), a list whose frame k is the arcade's
    frame k followed by its lettering object. `rs` is written in place. Nothing of the arcade's is written: its list, its frames
    and its colour entries stay, and the lettering reads the entry the arcade's letters read. GantryError when the frames'
    letters are not one colour word or the lettering is not found. Issue 7: never in the (start, size) spans of `exclude`."""
    recs = frame_records(rs, objects)
    frames = [frame_quads(rs, r) for r in recs]
    parts = gantry_parts(frames, depth)
    table = colour_table(rs)
    check_lettering(frames, parts, table.entry)
    if address % 16:
        raise GantryError(f"the checkpoint list at {address:#x} is not 16-aligned")
    alloc = Allocator(poly_free_runs(rs, exclude=exclude))
    placed, total, records = [], 0, b""
    first = address + 4 * FRAMES
    for (poly, tex, size), qs in zip(recs, frames):
        ltex = min(qs[i].tex_adr for i in parts.letters) - 1    # every record of the arcade's frame reads its own entry; the
                                                                # letters' all hold one word (`check_lettering`): the first of them,
                                                                # which the first lettering record advances to
        copies = mirrored_letters(qs, parts, ltex)
        blob = bytes(24) + copy_records(copies) + END_MARKER    # the seed is not read: every copy starts its own chain
        at = write_polygons(rs, blob, alloc.alloc(len(blob), align=4, unit="bytes"))
        placed.append(at)
        total += len(blob)
        records += struct.pack("<7I", poly, tex, size, at, ltex, 2 * len(copies), 0)
    lst = struct.pack(f"<{FRAMES}I", *(first + CHECKPOINT_RECORD_BYTES * k for k in range(FRAMES))) + records
    assert len(lst) == CHECKPOINT_LIST_BYTES
    write_program_blob(rs, address, lst)
    return Lettered(address, objects, tuple(placed), total, ltex, 2 * len(parts.letters))


# --- Phase 90 (pack 2): the start gantry stored once ---
# Pack 1 copies the start gantry's 32 frames whole (241 408 bytes) to add the letters behind the banner. Pack 2 needs that room for
# the PS2 courses: there each frame keeps the ARCADE'S OWN OBJECT and gets a small lettering object after it in its record, as the
# checkpoint gantries above (the room study's "start gantry stored once": 32 x 1 904 = 60 928 bytes, about 180 KB less). The same
# letters, mirrored behind the same banner; the frames are the arcade's, which the converted copy reproduced record for record.


def install_start_lettering(rs: RomSet, address: int) -> Lettered:
    """The start gantry's list for the converted courses at program-ROM `address` (the block `install_start_gantry` would take):
    frame k is the arcade's frame k followed by its letters mirrored behind the banner (`install_checkpoint_lettering` on the start
    gantry's list, at its own letter depth)."""
    return install_checkpoint_lettering(rs, address, START_GANTRY_OBJECTS, depth=LETTER_DEPTH)


# --- vr-complete (GitHub issue 12): a wider start gantry for the 32X courses ---
# The posts of the arcade's start gantry stand 16.5 units from its middle. The start of a 32X course is wider than that, so the posts
# stood on the road. The 32X game has its posts outside the road (measured in a picture of Sand Park: 3.1 units outside it). Each 32X
# course gets a copy of the converted courses' frames with the posts moved out. The banner and its letters keep their width: only the
# strips between the banner and the posts get longer. The 32X gate is higher too. In the same picture its posts are 19.4 units high, and
# the lower edge of its banner is 13.4 units above the road at the posts. The arcade's numbers are 12.5 and 8.7, so each height of the
# copy is WIDE_TALL times the arcade's.
# The faces of the posts are one-sided in the copy. A face sorts at its nearest corner, and the top of a post piece slants a little. So
# the front face can have the same depth as the hidden side face beside it, and then the hidden one, which is dark, drew over the
# front. A post is a closed box, so no hidden face has to draw. The letters stand WIDE_LETTERS units farther from the banner. The higher
# banner leans more, and from a high camera a strip of it had a corner nearer than a letter in front of it, so it drew over the letter
# (up to 26 % of the letters). The two SOLID posts come from the handler. It puts their distance from the
# middle in R0 and goes on at WIDE_COMMON, as the arcade's five gantry handlers do (0xffb07f to 0xffb0ab). So a course gets a handler
# of its own too.
ARCADE_POST = 16.5                # the distance of the start gantry's posts from its middle (the number in the handler 0xffb07f)
WIDE_COMMON = 0xFFB0B3            # boot ROM: where the gantry handlers go on, with that distance in R0
WIDE_TALL = 19.4 / 12.5           # each height of the wide gate, the arcade's = 1
WIDE_LETTERS = 1.5                # the letters of the wide gate stand this much farther from the banner, on its two sides
WIDE_FROM, WIDE_TO = 11.6, 16.25  # model units: the banner ends inside the first, and the posts begin at the second
WIDE_BLOCK = (0x32F800, 0x330000) # program ROM, second megabyte: the end of the room of `propframes.PROP_FRAMES`
WIDE_SLOT = LIST_BYTES + 16       # for each course: its list (32 pointers, 32 records), then its handler
WIDE_SLOTS = 2                    # the two 32X courses. After them, in the same block:
SOLID_LIST = WIDE_BLOCK[0] + WIDE_SLOTS * WIDE_SLOT     # the list of the C.P. gantry with one-sided posts (install_solid_checkpoint)
SOLID_OBJECTS = 0xFDC0B3          # the arcade's list that it stands in for: every C.P. gate of Highland and Sand Park has it


def wide_start_addresses(slot: int) -> tuple[int, int]:
    """(object list, handler) of the wide start gantry `slot` (0, 1, ...) in the program ROM."""
    at = WIDE_BLOCK[0] + slot * WIDE_SLOT
    if not 0 <= slot < WIDE_SLOTS:
        raise GantryError(f"no room for the wide start gantry {slot}")
    return at, at + LIST_BYTES


def wide_x(x: float, post: float) -> float:
    """The model x of a point of the start gantry when its posts stand `post` units from the middle, not ARCADE_POST."""
    more, a = post - ARCADE_POST, abs(x)
    a += more if a >= WIDE_TO else more * (a - WIDE_FROM) / (WIDE_TO - WIDE_FROM) if a > WIDE_FROM else 0.0
    return math.copysign(a, x)


def post_records(rs: RomSet, poly: int, size: int) -> list[int]:
    """The records of a gantry's frame (`size` records at polygon word `poly`) that draw a face of a post. The posts stand ARCADE_POST
    units from the middle."""
    out, old0, old1 = [], *(struct.unpack_from("<3f", rs.polygons, 4 * poly + 12 * k) for k in range(2))
    for r in range(size):
        flags, *_, x0, y0, z0, x1, y1, z1 = struct.unpack_from("<I9f", rs.polygons, 4 * (poly + 6 + 10 * r))
        p0, link = (x0, y0, z0), (flags >> 8) & 3
        p1 = p0 if flags & 3 == 2 else (x1, y1, z1)
        if link and min(abs(p[0]) for p in (old0, old1, p0, p1)) >= WIDE_TO:
            out.append(r)
        old0, old1 = (p0, p1) if link in (0, 2) else (old0, p0) if link == 1 else (p1, old1)
    return out


def letter_shifts(rs: RomSet, start: Installed) -> list[dict[tuple, float]]:
    """For each frame of `start`: how far each corner of a letter goes along z, away from the banner: {corner: WIDE_LETTERS or its
    negative}. The last `start.letters` quads of a frame are the copies behind the banner (`install_start_gantry`)."""
    frames = [quads(decode_object(rs.polygons, at, start.size), start.tex) for at in start.objects]
    parts = gantry_parts([f[:-start.letters] for f in frames])
    out = []
    for f in frames:
        shift = {p: parts.front * WIDE_LETTERS for i in parts.letters for p in f[i].p}
        shift.update({p: -parts.front * WIDE_LETTERS for q in f[-start.letters:] for p in q.p})
        out.append(shift)
    return out


def wide_handler(post: float) -> bytes:
    from vrtools.arcade.v60asm import asm
    return asm("movf.s imm,reg", float(post), "r0") + asm("jmp abs", WIDE_COMMON)


def install_wide_start_gantry(rs: RomSet, start: Installed, slot: int, post: float) -> tuple[int, ...]:
    """The wide start gantry `slot`, its posts `post` units from the middle, WIDE_TALL times as high: a copy of each frame of `start` (it reads the same colour
    run) in free polygon ROM, its list and its handler at `wide_start_addresses`. `rs` is written in place. Returns the polygon-ROM
    word addresses of the frames."""
    if post < ARCADE_POST:
        raise GantryError(f"a wide start gantry with its posts at {post}: the arcade's stand at {ARCADE_POST}")
    address, handler = wide_start_addresses(slot)
    alloc, placed = Allocator(poly_free_runs(rs)), []
    count = 6 + 10 * (start.size + 1)                              # words of a frame: two points, the records, the end marker
    posts, shifts = post_records(rs, start.objects[0], start.size), letter_shifts(rs, start)
    points = [0, 3] + [6 + 10 * r + k for r in range(start.size) for k in (4, 7)]        # the x of each point
    for at, shift in zip(start.objects, shifts):
        words = list(struct.unpack_from(f"<{count}I", rs.polygons, 4 * at))
        for w in points:
            corner = struct.unpack("<3f", struct.pack("<3I", *words[w:w + 3]))
            words[w + 2] = struct.unpack("<I", struct.pack("<f", corner[2] + shift.get(corner, 0.0)))[0]
            x = struct.unpack("<f", struct.pack("<I", words[w]))[0]
            words[w] = struct.unpack("<I", struct.pack("<f", wide_x(x, post)))[0]
            y = struct.unpack("<f", struct.pack("<I", words[w + 1]))[0]
            words[w + 1] = struct.unpack("<I", struct.pack("<f", y * WIDE_TALL))[0]
        for r in posts:
            words[6 + 10 * r] &= ~0x4000
        for r in range(start.size):                                # the normals of a surface that is WIDE_TALL times as high
            at_n = 6 + 10 * r + 1
            nx, ny, nz = struct.unpack("<3f", struct.pack("<3I", *words[at_n:at_n + 3]))
            size, long = math.sqrt(nx * nx + ny * ny + nz * nz), math.sqrt(nx * nx + (ny / WIDE_TALL) ** 2 + nz * nz)
            if long > 0:
                words[at_n:at_n + 3] = struct.unpack("<3I", struct.pack("<3f", *(c * size / long for c in (nx, ny / WIDE_TALL, nz))))
        blob = struct.pack(f"<{count}I", *words)
        placed.append(write_polygons(rs, blob, alloc.alloc(len(blob), align=4, unit="bytes")))
    first = address + 4 * FRAMES
    lst = struct.pack(f"<{FRAMES}I", *(first + RECORD_BYTES * k for k in range(FRAMES)))
    lst += b"".join(struct.pack("<4I", w, start.tex, start.size, 0) for w in placed)
    write_program_blob(rs, address, lst)
    write_program_blob(rs, handler, wide_handler(post))
    return tuple(placed)


def install_solid_checkpoint(rs: RomSet) -> tuple[int, ...]:
    """GitHub issue 12: the C.P. gantry SOLID_OBJECTS for the 32X courses, with one-sided posts, as the wide START gate has them. The
    arcade's posts are two-sided, and a hidden dark side drew over the front of its post. Each frame is a copy of the arcade's in free
    polygon ROM, and it reads the arcade's colours. The list goes to SOLID_LIST. The arcade's frames, which its own courses draw,
    do not change. `rs` is written in place. Returns the polygon-ROM word addresses of the frames."""
    recs, alloc, placed = frame_records(rs, SOLID_OBJECTS), Allocator(poly_free_runs(rs)), []
    for poly, _, size in recs:
        body = bytearray(frame_object(rs, (poly, 0, size), [])[0])
        for r in post_records(rs, poly, size):
            flags, = struct.unpack_from("<I", body, 4 * (6 + 10 * r))
            struct.pack_into("<I", body, 4 * (6 + 10 * r), flags & ~0x4000)
        placed.append(write_polygons(rs, bytes(body), alloc.alloc(len(body), align=4, unit="bytes")))
    first = SOLID_LIST + 4 * FRAMES
    lst = struct.pack(f"<{FRAMES}I", *(first + RECORD_BYTES * k for k in range(FRAMES)))
    lst += b"".join(struct.pack("<4I", w, tex, size, 0) for w, (_, tex, size) in zip(placed, recs))
    write_program_blob(rs, SOLID_LIST, lst)
    return tuple(placed)
