"""Cars stage 2a: the four converted cars installed in the PS2 Tracks set, the chosen one drawn in every car slot of the player and
of the fifteen opponents (docs/superpowers/plans/2026-11-27-cars-stage-2a-install.md; spec S1, S3, S4). Every block and site is
`layout`'s; the slots are `slots.SLOTS`; the objects are `convert.ps2car.convert_car`'s.

THE INDEX. layout.CAR_BYTE: 0 the F-1, 1..4 the disc's cars (`ps2.car.NAMES` order). `carclear` (every select screen's state 0,
after `dirclear`'s clear of the direction word) writes the build's fixed car (0 without `--car`); `carbank` (bankdemo: the attract's
and linked play's course loads) writes 0. Stage 3a: in a normal build CAR SELECT (cars/screen.py, installed by `install_cars` when no
car is fixed) writes the byte at its lock; a fixed car's build has no screen.

THE COPY. The chosen car's objects lie one after another in polygon RAM from layout.POLY_RAM's start. Hook A (the main loop's
submit, layout's "the list submit call") puts the first `chunk_words` words into the lock pass's list (the pass whose next-mode byte
reads 0x11), as stage 0's loader did; hook B (the load's re-sync submit, "the load's submit call") puts the rest into the re-sync's
list, puts the course's bank back with the game's own bank routine (directory_layout()["bank"]), submits, and waits until the list
control's bit 6 names that list (MAME has then executed its uploads once at least). Both lists are rendered before the race's first
list that holds a car. Index 0: no upload.

THE SLOTS. The car table's fields are copied by the game into each car's entity (0xfe8de9, twice a load); hook A, in the load's last
pass (mode 0x11) with index != 0, writes `+0xac`, `+0x18`, `+0xa2`, `+0xa8` of the sixteen entities from the car's rows (`+0xb0`,
the map dot, stays the game's): an entity whose `+0xac` holds the game's colour-c body record (`human_bodies`: 0xfe8de9 writes it
into each human's entity earlier in that pass, in a linked race only; [V] out/p103check wr_*: never a computer car's) gets the car's
human row c (CAR COLOR c's body and cockpit), every other entity the row of its car number (car 0 the player's, the others their
livery's); in a one-cabinet game (LINK ID 0) hook A skips that search, every entity the row of its car number, at v0.7's cost.
In a linked race each pass then copies the other cabinets' `+0x18`, `+0xac`, `+0xa8` into their humans' entities
(0xfe1aab..0xfe1ac9): every screen draws every human in its colour. A one-cabinet race's player holds the car table's row 0 there
([V] solo): the player row, whatever CAR COLOR says, as on the arcade's own set. Every other slot is read by a boot-ROM
instruction rewritten in place to read a RAM cell (layout.SITES); hook B copies the chosen car's cell block over the cells at every course load, attract included: index 0's block is
the game's own values, read from the set at the build, so with the F-1 every site reads what it read before.

THE COCKPIT (stage 2b, docs/superpowers/plans/2026-11-27-cars-stage-2b-cockpit.md). The cells also hold the view routine's table,
the cockpit body's switch and the interior's placements (layout's stage 2b sites): a car's block moves the interior and the camera's eye (the
F-1's, `f1_eye`) by D, the car's disc steering wheel place less the F-1's, on the centre line (`cockpit_cells`, `row_of_eye`);
index 0's block is the game's own values, so the F-1's camera and interior read what they read before.

THE WHEEL SET (stage 3b, docs/superpowers/plans/2026-11-27-cars-stage-3b-three-cars.md §3). The game draws frames 0, 2, 4, 6 of the
opponents' wheel set only (slots.WHEEL_SET_DRAWN, measured): frames 1, 3, 5, 7 are neither stored nor uploaded, their cells name the
record of frame 0, 2, 4, 6 (ALIAS). Every car's copy then fits the lock pass's list: chunk 2 is empty and hook B neither uploads
nor waits (its path for a car without a second chunk).

THE DRIVING (stage 4, docs/superpowers/plans/2026-11-27-cars-stage-4-driving.md; cars/driving.py). Each car's driving block follows
its slot cell block (index 0's: the game's own driving values), and hook B's one copy takes both (layout.COPY_SIZE); `driving.install`
writes the driving's sites, its ROM block and, with the weather, its patches of the weather's handling (`handling`: the build's
handling tune, the default when None).

THE FIELD, THE CLOCK, THE BEST TIMES (stage 5, docs/superpowers/plans/2026-11-27-cars-stage-5-field.md; cars/field.py, cars/records.py).
Each car's field cells follow its driving block (index 0's: the game's own values), copied by the same copy; hook A's `a_load` ends in
`a_scale` (the opponents' performance and the time record x the car's factors, once a load) and hook A's index != 0 path in the race's
end modes runs `a_mark` (the record's entry gets the car); `field.install` writes the field's sites and "cars field"'s force tables,
`records.install` the ranking row's mark (in "cars field" after the tables). Hook A's and hook B's index-0 instructions are unchanged.

COLOURS. One list per object and scheme in the colour table's erased run (layout "cars colours", then "cars colours 2" when a list does not fit the first): the player's objects in scheme
"player", the opponents' near and far models in the seven liveries (car k's livery is the arcade's: the boot car table's row k),
the shadows and the wheel set in "shared" (the stored frames share one list when their colours agree); the player's body and cockpit also in "colour1".."colour7"
(the arcade's CAR COLOR values, the car's main red recoloured: `recolour`). A record's colour address is
its list's first entry less one (each record advances it before it draws)."""
from __future__ import annotations

import dataclasses
import hashlib
import math
import struct
from collections import Counter
from dataclasses import dataclass

from vrtools.arcade.cars import field, layout, slots
from vrtools.arcade.cars import records as marks
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.v60asm import Block, asm
from vrtools.arcade.weather.carrier import BANKREG, CHUNK, IRQ_OFF, IRQ_ON, LINKED, LIST_PTR

SUBMIT = 0xFF96D0
LIST_CONTROL = 0x680000                 # bit 6: the list MAME renders (latched from the submit's bit 3 at its screen update)
NEXT_MODE, MODE = 0x501139, 0x501138
LOCK_MODE = 0x11                        # next mode in the lock pass; mode in the load's pass
OPERATOR_COURSE = 0x501103              # the game's copy of the operator's COURSE SELECT (0: the player chooses; test_tgp_build)
SELECT_BANK = 0x01                      # bank 0: the select screens' (the bank register's value in every measured lock pass)
UPLOAD = 0x05
LIST_BYTES = 0x10000
GAME_ROOM = 0x800                       # kept for the game's own entries in a list that carries uploads (44 bytes measured)
ROW, RECORD = 12, 16
ENTITY0, ENTITY_STRIDE, ENTITIES = 0x400D00, 0x280, 16      # the sixteen cars' entities ([V] p1: every load)
ENTITY_FIELDS = (0xAC, 0x18, 0xA2, 0xA8)                    # what a car's row gives each entity, in this order
OPERATOR_TABLE = 0xFCD195               # the boot ROM's operator car table: eight rows of 0x20 bytes, the game's colour-body record of each CAR COLOR
CAR_TABLE = 0xFCD395                    # the boot ROM's car table (the originals'): the arcade's livery of each car
LINKED_CAR_TABLE = 0xFCD295             # the boot ROM's linked computer-car table: eight 0x20-byte rows between the two above,
                                        # each first word 0x2e98f0 in the arcade's set, the record every computer car holds at
                                        # a_load in a linked race ([V] out/p103check wr_*, the plan's Spec)
NEAR0, LIVERY_STRIDE = 0x2E0BF0, 0x30   # the first livery's near record; one livery's three records
SAVE = 0x1FFF | (3 << 27)               # R0-R12, R27, R28 (movcu.h leaves R27 / R28 at its ends; the bank routine is the game's)

# the objects of a car in polygon RAM, in this order (every slots.CAPS name)
ORDER = ("body", "body_damaged", "cockpit", "wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr", "shadow", "shadow_small",
         "shadow_damage", "opponent_near", "opponent_far", *(f"opponent_wheels_{k}" for k in range(slots.WHEEL_SET_FRAMES)))
# stage 3b (deferred item 6a): the wheel set's frames the game never draws (slots.WHEEL_SET_DRAWN) are not stored nor uploaded; each
# one's slot names the record of the drawn frame before it (its copy)
ALIAS = {f"opponent_wheels_{k}": f"opponent_wheels_{max(d for d in slots.WHEEL_SET_DRAWN if d <= k)}"
         for k in range(slots.WHEEL_SET_FRAMES) if k not in slots.WHEEL_SET_DRAWN}
STORED = tuple(n for n in ORDER if n not in ALIAS)
PLAYER, SHARED = "player", "shared"
LIVERIES = tuple(f"livery{k}" for k in range(1, 8))
COLOURS = 8                             # the arcade's CAR COLOR values 0..7 (the operator car table's rows)
COLOUR_SCHEMES = (PLAYER,) + tuple(f"colour{c}" for c in range(1, COLOURS))
# the arcade's own colour order (0xfcd195's rows): red, blue, yellow, green, black, pink, light blue, orange; each one the F-1's main
# red (248, 0, 0) in that row; a disc car's main red (its player body's commonest saturated colour) is darker, so recolour scales
COLOUR_TARGETS = ((248, 0, 0), (0, 0, 248), (248, 248, 0), (0, 248, 0), (32, 32, 32), (248, 88, 160), (112, 168, 248), (248, 112, 0))
CARS = 5                                # index 0..4


def chunk_words() -> int:
    """The most words the lock pass's list carries beside the game's entries, the end marker and the uploads' headers."""
    room = LIST_BYTES - GAME_ROOM - 4
    n = room // 4
    while 4 * n + ROW * -(-n // (CHUNK // 2)) > room:
        n -= 1
    return n


def pieces(start_word: int, adr: int, n: int) -> list[tuple[int, int, int]]:
    """(word offset in the car's image, polygon-RAM word address, words) of uploads of at most CHUNK halfwords covering n words."""
    return [(start_word + o, adr + o, min(CHUNK // 2, n - o)) for o in range(0, n, CHUNK // 2)]


@dataclass(frozen=True)
class CarImage:
    """One car's objects as the install places them."""
    index: int
    name: str
    words: bytes                            # every object's words, one after another
    starts: dict[str, int]                  # object -> its polygon-RAM word address (an ALIAS: its drawn frame's copy)
    records: dict[str, int]                 # object -> the records it counts (an ALIAS: its drawn frame's)
    chunk1: list[tuple[int, int, int]]
    chunk2: list[tuple[int, int, int]]


def car_image(car) -> CarImage:
    """`car` (an ArcadeCar) placed: PatchError naming the car and the object when one is missing or over its cap."""
    missing = [n for n in ORDER if n not in car.objects]
    if missing:
        raise PatchError(f"car {car.index} ({car.name}): no object {missing}")
    for n in ORDER:
        if car.objects[n].records > slots.CAPS[n]:
            raise PatchError(f"car {car.index} ({car.name}): {n} has {car.objects[n].records} records, its cap is {slots.CAPS[n]}")
    starts, at, data = {}, layout.POLY_RAM[0], bytearray()
    for n in STORED:
        starts[n] = at
        data += car.objects[n].poly.words
        at += len(car.objects[n].poly.words) // 4
    starts.update({a: starts[d] for a, d in ALIAS.items()})
    total = len(data) // 4
    c1 = min(total, chunk_words())
    chunk1 = pieces(0, layout.POLY_RAM[0], c1)
    chunk2 = pieces(c1, layout.POLY_RAM[0] + c1, total - c1)
    if layout.POLY_RAM[0] + total > layout.POLY_RAM[1]:
        raise PatchError(f"car {car.index} ({car.name}): {total} words reach past polygon RAM's first MB")
    return CarImage(car.index, car.name, bytes(data), starts, {n: car.objects[ALIAS.get(n, n)].records for n in ORDER}, chunk1,
                    chunk2)


# ---- the colour lists -----------------------------------------------------------------------------------------------------------
def player_red(car) -> tuple[int, int, int]:
    """The car's main red: the commonest saturated colour (red > 2 x (green + blue) + 64) of its player body's colour list (all four
    disc cars: (167, 1, 2)). PatchError naming the car when no entry is saturated red."""
    reds = Counter(tuple(int(v) for v in c) for c in car.objects["body"].colours[PLAYER]
                   if c[0] > 2 * (c[1] + c[2]) + 64)
    if not reds:
        raise PatchError(f"car {car.index} ({car.name}): its player body's colour list has no main red")
    return reds.most_common(1)[0][0]


def recolour(cols: tuple, c: int, red: tuple[int, int, int]) -> tuple:
    """`cols` with every entry equal to `red` replaced by colour c's target (COLOUR_TARGETS[c]) scaled by red's brightness
    (red[0] / 248, the F-1's main red being 248), each channel rounded; colour 0 is `cols` itself."""
    if c == 0:
        return cols
    new = tuple(round(v * red[0] / 248) for v in COLOUR_TARGETS[c])
    return tuple(new if tuple(int(v) for v in e) == red else e for e in cols)


def colour_lists(car) -> dict[tuple[str, str], tuple]:
    """{(object, scheme): its colours (one RGB a record)} for every list the car needs; the wheel set's frames as
    ("opponent_wheels", SHARED) when their colours agree. The player's body and cockpit also in the schemes "colour1".."colour7":
    their player lists with the car's main red (`player_red`) recoloured to the arcade's colour c."""
    out = {}
    red = player_red(car)
    for n in ORDER:
        if n.startswith("opponent_wheels_"):
            continue
        obj = car.objects[n]
        schemes = (PLAYER,) if n in ("body", "body_damaged", "cockpit") or n.startswith("wheel_") else \
            LIVERIES if n in ("opponent_near", "opponent_far") else (SHARED,)
        for s in schemes:
            if s not in obj.colours:
                raise PatchError(f"car {car.index} ({car.name}): {n} has no colour list {s!r}")
            out[(n, s)] = obj.colours[s]
        if n in ("body", "cockpit"):
            for c in range(1, COLOURS):
                out[(n, COLOUR_SCHEMES[c])] = recolour(obj.colours[PLAYER], c, red)
    frames = {k: car.objects[f"opponent_wheels_{k}"].colours[SHARED] for k in slots.WHEEL_SET_DRAWN}
    if all(f == frames[0] for f in frames.values()):
        out[("opponent_wheels", SHARED)] = frames[0]
    else:
        for k, f in frames.items():
            out[(f"opponent_wheels_{k}", SHARED)] = f
    return out


def _list_of(lists: dict, n: str, scheme: str) -> tuple[str, str]:
    if n.startswith("opponent_wheels_") and ("opponent_wheels", SHARED) in lists:
        return ("opponent_wheels", SHARED)
    return (n, scheme)


# ---- the game's own values (index 0) -------------------------------------------------------------------------------------------
def _u32(region: bytes, base: int, addr: int) -> int:
    return struct.unpack_from("<I", region, addr - base)[0]


def _site_value(rs: RomSet, s: layout.Site) -> int:
    """What the site's instruction reads now: its immediate, or the address its PC-relative operand names."""
    raw = rs.boot[s.address - V60_BOOT:s.address - V60_BOOT + s.length]
    v = struct.unpack_from("<I", raw, s.am + 1)[0]
    return v if raw[s.am] == layout.AM_IMM else (s.address + v) & 0xFFFFFFFF


def check_sites(rs: RomSet) -> None:
    """PatchError naming the site when a slot site does not hold the game's instruction (its bytes before the operand, the
    operand's mode and, read as layout says, the value or table it names; a site with `expect_entry`: the entry of the table its
    table site names, read from `rs`: stage 3b, no value of the ROM's tables in the source)."""
    by_name = {s.name: s for s in layout.SITES}
    for s in layout.SITES:
        raw = rs.boot[s.address - V60_BOOT:s.address - V60_BOOT + s.length]
        if raw[:s.am] != s.prefix or raw[s.am] != s.mode or raw[s.am + 5:] != s.suffix:
            raise PatchError(f"the cars' slot site {s.name} ({s.address:#x}) holds {raw.hex()}, not the game's instruction")
        if s.expect is not None and _site_value(rs, s) != s.expect:
            raise PatchError(f"the cars' slot site {s.name} ({s.address:#x}) names {_site_value(rs, s):#x}, not {s.expect:#x}")
    for s in layout.SITES:
        if s.expect_entry is None:
            continue
        table, k = by_name[s.expect_entry[0]], s.expect_entry[1]
        want = _u32(rs.boot, V60_BOOT, _site_value(rs, table) + 4 * k)
        if _site_value(rs, s) != want:
            raise PatchError(f"the cars' slot site {s.name} ({s.address:#x}) holds {_site_value(rs, s):#x}, not entry {k} of the "
                             f"table {table.name} names ({want:#x})")


def check_wheel_draw(rs: RomSet, cars) -> None:
    """PatchError unless `rs` draws the wheels (`wheels.read_wheel_draw`: the rear wheels' scale, the wheel set's translation and its
    frames' turn) as `cars` (cars.Cars) were converted against (`Cars.draw`): converted wheels drawn otherwise would stand off their
    hubs (the whole-branch review's M7)."""
    from vrtools.arcade.cars.wheels import read_wheel_draw
    want = getattr(cars, "draw", None)
    if want is None:
        raise PatchError("the cars install needs the wheel draw the cars were converted against (cars.convert_cars' Cars.draw)")
    have = read_wheel_draw(rs)
    differ = [f"{f.name}: {getattr(have, f.name)} in the set, {getattr(want, f.name)} converted for"
              for f in dataclasses.fields(have) if getattr(have, f.name) != getattr(want, f.name)]
    if differ:
        raise PatchError(f"the set draws the wheels otherwise than the cars were converted for ({'; '.join(differ)})")


def f1_cells(rs: RomSet) -> bytes:
    """The cell block of index 0: the values the slot sites read in the game (their immediates, their tables' entries), each cell
    checked against every site that reads it."""
    cells = bytearray(layout.CELLS_SIZE)
    seen: dict[int, int] = {}
    for s in layout.SITES:
        v = _site_value(rs, s)
        if s.table:                                     # a table read through the cell: the table's entries
            for k in range(s.table):
                e = _u32(rs.boot, V60_BOOT, v + 4 * k)
                if seen.setdefault(s.cell + 4 * k, e) != e:
                    raise PatchError(f"the cell {s.cell + 4 * k:#x} is read as {seen[s.cell + 4 * k]:#x} and as {e:#x}")
                struct.pack_into("<I", cells, s.cell + 4 * k, e)
        else:
            if seen.setdefault(s.cell, v) != v:
                raise PatchError(f"the cell {s.cell:#x} ({s.name}) is read as {seen[s.cell]:#x} and as {v:#x}")
            struct.pack_into("<I", cells, s.cell, v)
    if len(seen) * 4 != layout.CELLS_USED:
        raise PatchError(f"the sites fill {len(seen) * 4} bytes of cells, layout says {layout.CELLS_USED}")
    return bytes(cells)


# ---- the cockpit camera (stage 2b, docs/superpowers/plans/2026-11-27-cars-stage-2b-cockpit.md) ----------------------------------
# The camera of the cockpit view sits, after the pitch rotation R (the view routine's pitch target, a turn = 0x10000), at the
# translation t = (0, the row's height + HEIGHT, the row's distance + DISTANCE) from the car's origin (the coprocessor's view of
# the car: the matrix before the cockpit body is R and t, measured); the eye in car space is then -R^T t. The three instructions
# whose immediates this reads, with their forms (prefix, suffix around `#imm32`), are checked in the set at the build.
CAMERA_READS = {"height": (0xFEF176, "2d80", "78"),        # mov.w #f32, [R24]: added to 0x501a04 (mode 2's placement)
                "distance": (0xFEF1C6, "2d80", "78"),      # mov.w #f32, [R24]: added to 0x501a08
                "pitch": (0xFF13DC, "2d2c", "")}           # mov.w #imm, R12: the camera's pitch target (the view routine)
COCKPIT_ROW = 1                                            # the view table's row of the cockpit view (view byte 1, mode 2)


def _camera(rs: RomSet) -> tuple[float, float, float, float]:
    """(HEIGHT, DISTANCE, cos, sin of the pitch) read from the set; PatchError when an instruction is not the game's form."""
    vals = {}
    for name, (adr, pre, post) in CAMERA_READS.items():
        pre, post = bytes.fromhex(pre), bytes.fromhex(post)
        raw = rs.boot[adr - V60_BOOT:adr - V60_BOOT + len(pre) + 5 + len(post)]
        if raw[:len(pre)] != pre or raw[len(pre)] != layout.AM_IMM or raw[len(pre) + 5:] != post:
            raise PatchError(f"the camera's {name} instruction ({adr:#x}) holds {raw.hex()}, not the game's form")
        vals[name] = raw[len(pre) + 1:len(pre) + 5]
    f = lambda raw: struct.unpack("<f", raw)[0]
    a = 2 * math.pi * struct.unpack("<i", vals["pitch"])[0] / 0x10000
    return f(vals["height"]), f(vals["distance"]), math.cos(a), math.sin(a)


def eye_of_row(rs: RomSet, height: float, distance: float) -> tuple[float, float, float]:
    """The eye in car space (x, y, z) of a cockpit row's (height, distance) offsets."""
    h, d, c, s = _camera(rs)
    ty, tz = height + h, distance + d
    return (0.0, -(c * ty - s * tz), -(s * ty + c * tz))


def row_of_eye(rs: RomSet, eye_y: float, eye_z: float) -> tuple[float, float]:
    """The cockpit row's (height, distance) offsets that put the eye at (0, eye_y, eye_z) in car space (eye_of_row's inverse)."""
    h, d, c, s = _camera(rs)
    return -(c * eye_y + s * eye_z) - h, s * eye_y - c * eye_z - d


def f1_eye(rs: RomSet) -> tuple[float, float, float]:
    """The F-1's eye in car space: the game's cockpit row (index 0's cells)."""
    cells = f1_cells(rs)
    return eye_of_row(rs, *struct.unpack_from("<2f", cells, layout.C_VIEWS + 12 * COCKPIT_ROW))


def cockpit_move(wheel, f1_wheel) -> tuple[float, float]:
    """D: a car's cockpit against the F-1's, (height, along the car): the car's disc steering wheel place less the F-1's (the disc
    table stage 1's ArcadeCar calls `eye`: it is the steering wheel's place, stage 2b), x left out (the centre line)."""
    return wheel[1] - f1_wheel[1], wheel[2] - f1_wheel[2]


# The interior's backing and panel (stage 2b, fix round 1, item 3): their draws `mov.w #record, R0` and the pitch each is drawn at
# (`movs.hw #angle, [R24]` just before), read from the set at the build. MAME draws a frame's quads far to near by a key per quad
# (its record's z mode: the nearest or the farthest of its four depths), so a cockpit body face whose key is nearer than the
# panel's covers it where they overlap on the screen, though the panel stands in front of the face's middle.
INTERIOR_DRAWS = {"backing": (0xFF0E80, 0xFF0E7A), "panel": (0xFF0EC7, 0xFF0EC1)}     # (the record's draw, its pitch)
PREMISE_TOL = 0.005                      # the disc's F-1 point within this of the arcade's steering wheel (ruling 1's premise)
PUSH_MARGIN = 0.0005                     # beyond a tie of keys (the sort's order of equal keys is not the game's to keep)
# Stage 3b, fix round 2 (the session lead's ruling, option 3): the arcade's interior stays at the F-1's place relative to the eye
# (the F-1's placements + D); the car's own cockpit body gives way at the build: its vertices move away from the car's eye along
# their own rays (v -> eye + s (v - eye), s >= 1: the picture from the eye unchanged) until every face that covered the backing or
# the panel sorts behind it, the body's own order and its order against the player's wheels kept (a cascade). PUSH_MAX: the most a
# vertex may move (car units): what it protects is the body's place when the camera leaves the nominal eye (a slide, the fly-out):
# a vertex moved by m at a distance r from the eye shifts on the screen by about the camera's offset times m / (r (r + m)) against
# its old place; a car needing more fails the build by name (no silent fallback).
PUSH_MAX = 0.15
SETTLE_MAX = 200                         # rounds of the cascade before it is called unsettled (the build fails)


def _rom_interior(rs: RomSet):
    """{part: (its quads (polyrom), its pitch in radians)} for the backing and the panel, from the set; PatchError on another form."""
    from vrtools.arcade import polyrom
    out = {}
    for part, (draw, pitch) in INTERIOR_DRAWS.items():
        d = rs.boot[draw - V60_BOOT:draw - V60_BOOT + 7]
        a = rs.boot[pitch - V60_BOOT:pitch - V60_BOOT + 6]
        if d[:3] != bytes.fromhex("2d20f4") or a[:3] != bytes.fromhex("1c80f4") or a[5] != 0x78:
            raise PatchError(f"the interior's {part} draw ({draw:#x}, {pitch:#x}) is not the game's form")
        rec = struct.unpack_from("<I", d, 3)[0]
        poly = _u32(rs.program, V60_PROGRAM, rec)
        out[part] = (polyrom.quads(polyrom.decode_object(rs.polygons, poly)),
                     2 * math.pi * struct.unpack_from("<h", a, 3)[0] / 0x10000)
    return out


def cockpit_view(rs: RomSet, wheel, f1_wheel):
    """(the car's eye in car space, the view rotation): the camera's pitch and the eye ruling 1 gives (the F-1's eye + D)."""
    import numpy as np
    h, d, c, s = _camera(rs)
    dy, dz = cockpit_move(wheel, f1_wheel)
    e1 = f1_eye(rs)
    return np.array([0.0, e1[1] + dy, e1[2] + dz]), np.array([[1, 0, 0], [0, c, s], [0, -s, c]])


def _key(zs, flags):
    """MAME's sort key of a quad from its four view depths: z mode 1 the nearest, 2 the farthest (None: mode 0, kept from before)."""
    mode = (flags >> 10) & 3
    return min(zs) if mode == 1 else max(zs) if mode == 2 else None


SLIVER = 0.25 / 400 ** 2                  # screen area (the view plane at depth 1): a quarter pixel at a 400-pixel focal length (the
                                         # 496 x 384 screen's scale): an overlap smaller than that paints no pixel centre to speak of


def _corners(q):
    """A screen face's distinct corners in order: a quad with a repeated corner is a triangle (stage 3b, fix round 3)."""
    import numpy as np
    out = []
    for p in np.asarray(q, dtype=float):
        if not out or np.abs(p - out[-1]).max() > 1e-12:
            out.append(p)
    if len(out) > 1 and np.abs(out[0] - out[-1]).max() <= 1e-12:
        out.pop()
    return np.array(out)


def _overlap(a, b) -> bool:
    """Two screen faces (quads, or triangles: a quad with a repeated corner) overlap with an area (separating axes on their
    distinct corners, a zero-length edge skipped; faces touching along an edge or at a point do not overlap; a face reduced to a
    segment or a point overlaps nothing). The converted faces are convex."""
    import numpy as np
    pa, pb = _corners(a), _corners(b)
    if len(pa) < 3 or len(pb) < 3:
        return False
    for p in (pa, pb):
        for i in range(len(p)):
            e = p[(i + 1) % len(p)] - p[i]
            length = math.hypot(e[0], e[1])
            if length < 1e-15:
                continue
            n = np.array((-e[1], e[0])) / length
            x, y = pa @ n, pb @ n
            if x.max() <= y.min() + 1e-9 or y.max() <= x.min() + 1e-9:
                return False
    return True


def _clip(a, b):
    """The intersection of two convex screen faces (Sutherland-Hodgman), as its corners (empty: none)."""
    import numpy as np
    pa, pb = _corners(a), _corners(b)
    if len(pa) < 3 or len(pb) < 3:
        return np.zeros((0, 2))
    area = lambda p: 0.5 * float(sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p))))
    if area(pb) < 0:
        pb = pb[::-1]
    out = list(pa)
    for i in range(len(pb)):
        c, d = pb[i], pb[(i + 1) % len(pb)]
        side = lambda p: (d[0] - c[0]) * (p[1] - c[1]) - (d[1] - c[1]) * (p[0] - c[0])
        inp, out = out, []
        for j in range(len(inp)):
            p, q = inp[j], inp[(j + 1) % len(inp)]
            sp, sq = side(p), side(q)
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                out.append(p + (q - p) * (sp / (sp - sq)))
        if not out:
            return np.zeros((0, 2))
    return np.array(out)


def _area(p) -> float:
    return 0.0 if len(p) < 3 else abs(0.5 * float(sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1]
                                                      for i in range(len(p)))))


def _depth(v, x, y) -> float:
    """The depth, along the ray through screen point (x, y), of the plane of view-space face `v` (its first three distinct points)."""
    import numpy as np
    pts = []
    for p in v:
        if not pts or all(np.abs(p - t).max() > 1e-12 for t in pts):
            pts.append(p)
    n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
    return float(n @ pts[0]) / float(n @ np.array((x, y, 1.0)))


def _behind_or_crossing(vb, vp, overlap) -> bool:
    """Body face `vb` geometrically behind part quad `vp` at some sample of their screen overlap (its centre, and its corners and
    edge midpoints pulled a tenth towards it): behind at every sample, or behind at some and in front at others (crossing)."""
    import numpy as np
    c = overlap.mean(0)
    samples = [c] + [p + 0.1 * (c - p) for p in overlap] + [(p + q) / 2 + 0.1 * (c - (p + q) / 2)
                                                          for p, q in zip(overlap, np.roll(overlap, -1, 0))]
    return any(_depth(vb, x, y) > _depth(vp, x, y) for x, y in samples)


def _inside(sv, sp) -> bool:
    """The centre of screen quad `sp` inside screen quad `sv` (stage 2b's covering test)."""
    cx, cy = sp.mean(0)
    cr = [(sv[(i + 1) % 4, 0] - sv[i, 0]) * (cy - sv[i, 1]) - (sv[(i + 1) % 4, 1] - sv[i, 1]) * (cx - sv[i, 0]) for i in range(4)]
    return all(x >= 0 for x in cr) or all(x <= 0 for x in cr)


@dataclass(frozen=True)
class Push:
    """A car's cockpit body pushed away from its eye (stage 3b, fix round 2): its new polygon words, the scale of each welded point,
    the faces moved, the most a vertex moved, the cascade's rounds."""
    words: bytes
    scale: dict
    faces: tuple
    most: float
    rounds: int
    exempt: tuple = ()                   # (face, part, part quad, pixels it hides): wholly in front, not over the centre (round 3)


def _faces(words: bytes, eye, m):
    """The cockpit body's drawn faces seen from `eye`: [(quad index, welded point ids, view points (4 x 3), flags)], the welded
    points {id: car point}; faces culled from the eye (MAME's determinant) or reaching behind it left out."""
    import numpy as np
    from vrtools.arcade import polyrom
    pts, out = {}, []
    for i, q in enumerate(polyrom.quads(polyrom.decode_object(words, 0))):
        ids = [pts.setdefault(tuple(float(x) for x in p), len(pts)) for p in q.p]
        v = np.array([m @ (np.asarray(p) - eye) for p in q.p])
        if not (v[:, 2] > 0.01).all():
            continue
        if not q.flags & 0x4000 and float(v[0] @ np.cross(v[1] - v[0], v[2] - v[0])) > 0:
            continue
        out.append((i, ids, v, q.flags))
    return out, {k: v for v, k in pts.items()}


def push_cockpit(rs: RomSet, car, f1_wheel, limit: float | None = None) -> Push:
    """The car's cockpit body pushed away from its eye (the ruling above): every face covering the backing or the panel on the screen
    (stage 2b's rule: the part's quad's centre inside the face) with a key not PUSH_MARGIN beyond the part's goes behind it; then,
    to a fixed point, every pair of the body's drawn faces that overlap on the screen keeps its order (the one behind is pushed), and
    no body face overtakes a face of the player's wheels it was in front of (a wheel cannot be pushed). PatchError naming the car,
    the face and the numbers when a wheel would have to move, the cascade does not settle in SETTLE_MAX rounds, or a vertex would move
    more than `limit` (PUSH_MAX)."""
    import numpy as np
    from vrtools.arcade import polyrom
    limit = PUSH_MAX if limit is None else limit
    eye, m = cockpit_view(rs, car.eye, f1_wheel)
    dy, dz = cockpit_move(car.eye, f1_wheel)
    words = car.objects["cockpit"].poly.words
    faces, points = _faces(words, eye, m)
    z = {pid: float((m @ (np.asarray(p) - eye))[2]) for pid, p in points.items()}
    scr = lambda v: v[:, :2] / v[:, 2:3]
    if any(_key([1, 1, 1, 1], fl) is None for _, _, _, fl in faces):
        raise PatchError(f"car {car.index} ({car.name}): its cockpit body has a face that keeps the previous key (z mode 0)")
    rot = lambda a: np.array([[1, 0, 0], [0, math.cos(a), math.sin(a)], [0, -math.sin(a), math.cos(a)]])
    places = struct.unpack_from("<8f", f1_cells(rs), layout.C_INTERIOR)
    parts = []
    for k_part, (part, (quads, pitch)) in enumerate(_rom_interior(rs).items()):
        place = np.array([0.0, places[2 * k_part] + dy, places[2 * k_part + 1] + dz])
        for q in quads:
            v = np.array([m @ (place + rot(pitch) @ np.asarray(p) - eye) for p in q.p])
            kq = _key(v[:, 2], q.flags)
            if kq is not None:
                parts.append((part, scr(v), kq, v))
    wheels = []
    for k, w in enumerate(("fl", "fr", "rl", "rr")):                 # the player's wheels at their hubs (their spin left out)
        hub = np.array(car.wheel_offsets[k])
        for q in polyrom.quads(polyrom.decode_object(car.objects[f"wheel_{w}"].poly.words, 0)):
            v = np.array([m @ (hub + np.asarray(p) - eye) for p in q.p])
            if (v[:, 2] > 0.01).all():
                wheels.append((w, scr(v), _key(v[:, 2], q.flags)))
    s = {pid: 1.0 for pid in points}
    key = lambda ids, fl: _key([s[p] * z[p] for p in ids], fl)

    def raise_to(ids, target):
        moved = False
        for p in ids:
            if s[p] * z[p] < target:
                s[p] = target / z[p]
                moved = True
        return moved
    sf = [(i, ids, scr(v), fl, _key(v[:, 2], fl)) for i, ids, v, fl in faces]
    # stage 3b, fix round 3 (the lead's rule): each drawn face and each backing or panel quad it overlaps on the screen beyond
    # SLIVER, the face sorting in front of the quad (its key within half the margin): the face covers the quad's centre (stage 2b's
    # rule), or is geometrically behind it or crosses it over their overlap -> it sorts behind the quad (pushed to the whole margin:
    # the words are f32, a pushed body read back finds nothing more to push); otherwise (wholly in front, not over the centre) it is
    # the car's own cowl in front of the interior: it stays and is listed with the pixels it hides (at the 400-pixel focal length)
    vof = {i: v for i, ids, v, fl in faces}
    cover, exempt = [], []
    for i, ids, sv, fl, kb in sf:
        for j, (part, sp, kp, vp) in enumerate(parts):
            if kb >= kp + PUSH_MARGIN / 2 or not _overlap(sv, sp):
                continue
            ov = _clip(sv, sp)
            if _area(ov) < SLIVER:
                continue
            if _inside(sv, sp) or _behind_or_crossing(vof[i], vp, ov):
                cover.append((ids, kp + PUSH_MARGIN))
            else:
                exempt.append((i, ids, fl, part, j, kp, round(_area(ov) * 400 ** 2)))
    order = [(a[1], a[3], b[1], b[3]) for a in sf for b in sf if a is not b and a[4] < b[4] and _overlap(a[2], b[2])]
    front_of_wheels = [(i, ids, fl, w, kw) for i, ids, sv, fl, kb in sf for w, sw, kw in wheels if kb < kw and _overlap(sv, sw)]
    for ids, target in cover:
        raise_to(ids, target)
    rounds = 0
    while True:
        rounds += 1
        moved = False
        for ia, fa, ib, fb in order:
            ka = key(ia, fa)
            if key(ib, fb) <= ka:
                moved |= raise_to(ib, ka + PUSH_MARGIN)
        if not moved:
            break
        if rounds >= SETTLE_MAX:
            raise PatchError(f"car {car.index} ({car.name}): its cockpit body's push does not settle in {SETTLE_MAX} rounds")
    for i, ids, fl, w, kw in front_of_wheels:
        if key(ids, fl) >= kw:
            raise PatchError(f"car {car.index} ({car.name}): its cockpit body's face {i} would go behind its wheel {w} it covers "
                             f"(key {key(ids, fl):.4f} against the wheel's {kw:.4f}); a wheel cannot be pushed")
    move = {p: (s[p] - 1) * float(np.linalg.norm(points[p] - eye)) for p in points}
    worst = max(move, key=move.get)
    if move[worst] > limit:
        face = next(i for i, ids, _, _ in faces if worst in ids)
        raise PatchError(f"car {car.index} ({car.name}): its cockpit body's face {face} must move {move[worst]:.4f} away from the "
                         f"eye for the interior to show in front of it, the limit is {limit}")
    pushed = tuple(sorted({i for i, ids, _, _ in faces if any(s[p] > 1 for p in ids)}))
    # listed: the pairs still in front once the body is pushed (a face moved for another quad may now be behind this one too)
    exempt = [(i, part, j, px) for i, ids, fl, part, j, kp, px in exempt if key(ids, fl) < kp + PUSH_MARGIN / 2]
    return Push(_scaled_words(words, eye, s, points), s, pushed, move[worst], rounds, tuple(exempt))


def _scaled_words(words: bytes, eye, s: dict, points: dict) -> bytes:
    """`words` with every point of the object (its two seed points, each record's two) moved to eye + s (p - eye), s of the welded
    point (1 for the points of faces left out); flags and normals kept as they were (a face whose points move by different s is
    no longer exactly in its old plane: its stored normal, and so its lighting, is deliberately the unpushed face's)."""
    import numpy as np
    ids = {p: k for k, p in points.items()}
    out = bytearray(words)

    def put(word_index):
        p = struct.unpack_from("<3f", out, 4 * word_index)
        k = ids.get(tuple(float(x) for x in p))
        if k is not None and s[k] != 1.0:
            struct.pack_into("<3f", out, 4 * word_index, *(eye + s[k] * (np.asarray(p) - eye)))
    put(0)
    put(3)
    w = 6
    while True:
        flags = struct.unpack_from("<I", out, 4 * w)[0]
        if flags & 3 == 0:
            break
        put(w + 4)
        put(w + 7)
        w += 10
    return bytes(out)


def cockpit_plan(rs: RomSet, cars, limit: float | None = None) -> dict[int, tuple[float, float, Push]]:
    """{car index: (D's height, D's along the car, its cockpit body's push)} for the four cars (`cars`: cars.Cars, with `f1_wheel`).
    PatchError, before anything is written: the disc's F-1 point not at the arcade's own steering wheel within PREMISE_TOL (the
    disc's cars cannot be placed: another release of the disc?); a car whose cockpit body cannot give way (`push_cockpit`), naming
    the car, the face and the numbers (no silent fallback)."""
    f1_wheel = getattr(cars, "f1_wheel", None)                  # cars.Cars: the F-1's disc wheel place (the cockpit's reference)
    if f1_wheel is None:
        raise PatchError("the cars install needs the F-1's steering wheel place from the disc (cars.convert_cars' Cars.f1_wheel)")
    wy, wz = struct.unpack_from("<2f", f1_cells(rs), layout.C_INTERIOR + 24)
    if abs(f1_wheel[0]) > PREMISE_TOL or abs(f1_wheel[1] - wy) > PREMISE_TOL or abs(f1_wheel[2] - wz) > PREMISE_TOL:
        raise PatchError("the disc's cars cannot be placed: the disc's F-1 steering wheel point is not at the arcade's steering wheel "
                         f"(within {PREMISE_TOL}); a different release of the disc?")
    out = {}
    for car in cars:                                            # ArcadeCar.eye (stage 1's name): the disc's steering wheel place
        dy, dz = cockpit_move(car.eye, f1_wheel)
        out[car.index] = (dy, dz, push_cockpit(rs, car, f1_wheel, limit))
    return out


def cockpit_lines(plan: dict, cars) -> list[str]:
    """The build report's line a car: its cockpit's displacement D and its cockpit body's push."""
    names = {c.index: c.name for c in cars}
    return [f"car {k} {names[k]}: cockpit moved {dy:+.3f} up, {dz:+.3f} along the car from the F-1's (the interior and the eye); "
            f"its cockpit body pushed away from the eye on {len(p.faces)} faces, at most {p.most:.4f}"
            + "".join(f"; face {i} left in front of the {part}'s quad {j} (the car's own cowl, {px} pixels at a 400-pixel focal length)"
                      for i, part, j, px in p.exempt)
            for k, (dy, dz, p) in sorted(plan.items())]


def car_digest(car) -> str:
    """The SHA-256 of a converted car (an ArcadeCar, as `cars.convert_cars` gives it, before its cockpit body is pushed): every object's
    words in ORDER, each followed by its colours (one RGB a record, its schemes in name order). The conversion's arithmetic goes
    through numpy and LAPACK, which another machine may round otherwise (the whole-branch review's I3): equal digests are the
    reviewed build's cars."""
    h = hashlib.sha256()
    for n in ORDER:
        o = car.objects[n]
        h.update(n.encode() + b"\0" + o.poly.words)
        for scheme in sorted(o.colours):
            h.update(scheme.encode() + b"\0" + bytes(int(v) for rgb in o.colours[scheme] for v in rgb))
    return h.hexdigest()


def digest_lines(cars) -> list[str]:
    """The build report's line a car: its converted objects' digest (`car_digest`)."""
    return [f"car {c.index} {c.name}: converted objects SHA-256 {car_digest(c)}" for c in sorted(cars, key=lambda c: c.index)]


def pushed_car(car, push: Push):
    """`car` (an ArcadeCar) with its cockpit body's words replaced by the pushed ones (records and colours unchanged)."""
    obj = car.objects["cockpit"]
    return dataclasses.replace(car, objects={**car.objects, "cockpit": dataclasses.replace(obj, poly=dataclasses.replace(obj.poly,
                                                                                                                  words=push.words))})


def cockpit_cells(rs: RomSet, wheel, f1_wheel) -> bytes:
    """A car's cells from C_VIEWS to the interior's end (stage 2b, the session lead's ruling 1): D = `cockpit_move(wheel,
    f1_wheel)`; the interior's four placements (and with the steering wheel the hands, the arms, the yawed part) moved by D; the
    camera's eye at the F-1's eye + D on the centre line (x = 0: the owner's choice), so that the arcade's eye keeps its place
    against the arcade's steering wheel; the pitch and the other rows the game's. (Stage 3b, fix round 2: no pull; the car's cockpit
    body gives way instead, `push_cockpit`.)"""
    f1 = f1_cells(rs)
    out = bytearray(f1[layout.C_VIEWS:layout.C_INTERIOR + 32])
    dy, dz = cockpit_move(wheel, f1_wheel)
    e1 = f1_eye(rs)
    struct.pack_into("<2f", out, 12 * COCKPIT_ROW, *row_of_eye(rs, e1[1] + dy, e1[2] + dz))
    at = layout.C_INTERIOR - layout.C_VIEWS
    vals = struct.unpack_from("<8f", out, at)
    struct.pack_into("<8f", out, at, *(v + (dy if k % 2 == 0 else dz) for k, v in enumerate(vals)))
    return bytes(out)


def liveries(rs: RomSet) -> list[int]:
    """The arcade's livery (0..6) of each opponent (cars 1..15), from the boot car table's rows; car 0 (the player) None."""
    out = [None]
    for k in range(1, ENTITIES):
        rec = _u32(rs.boot, V60_BOOT, CAR_TABLE + 0x20 * k)
        j, r = divmod(rec - NEAR0, LIVERY_STRIDE)
        if r or not 0 <= j < 7:
            raise PatchError(f"the car table's row {k} names {rec:#x}, not one of the seven liveries' near records")
        out.append(j)
    return out


# ---- the code -------------------------------------------------------------------------------------------------------------------
def _copy(b: Block, label: str, rows_reg: str) -> None:
    """Uploads of the piece rows at `rows_reg` (source, polygon-RAM address, words; a zero source ends them) at R1 (the list's
    write pointer), with data bank `layout.BANK` mapped; R1 left at the end. Uses R0, R2, R3."""
    b.label(label)
    b.emit("mov.w [reg],reg", rows_reg, "r0")
    b.emit("cmp.w imm,reg", 0, "r0")
    b.branch("be", label + "_done")
    b.emit("mov.w imm,disp[reg]", UPLOAD, 0, "r1")
    b.emit("mov.w disp[reg],reg", 4, rows_reg, "r2")
    b.emit("mov.w reg,disp[reg]", "r2", 4, "r1")
    b.emit("mov.w disp[reg],reg", 8, rows_reg, "r3")
    b.emit("mov.w reg,disp[reg]", "r3", 8, "r1")
    b.emit("add.w imm,reg", 12, "r1")
    b.emit("shl.w imm,reg", 1, "r3")
    b.emit("movcu.h [reg],reg,[reg],reg", "r0", "r3", "r1", "r3")
    b.emit("mov.w reg,reg", "r27", "r1")
    b.emit("add.w imm,reg", ROW, rows_reg)
    b.branch("br", label)
    b.label(label + "_done")


def _room(b: Block, need: int, out: str, force_fail: bool = False) -> None:
    """R1 = the list's write pointer; to `out` when the list cannot take `need` more bytes and the end marker (never measured: the
    chunks leave GAME_ROOM for the game's own entries, 44 bytes in the lock pass, none before the re-sync's submit). `force_fail`
    (a test build only): the guard always fails."""
    if need + GAME_ROOM + 4 > LIST_BYTES:
        raise PatchError(f"uploads of {need} bytes leave the game less than {GAME_ROOM} bytes of a list")
    b.emit("mov.w abs,reg", LIST_PTR, "r1")
    b.emit("mov.w reg,reg", "r1", "r2")
    b.emit("and.w imm,reg", LIST_BYTES - 1, "r2")
    b.emit("cmp.w imm,reg", -1 if force_fail else LIST_BYTES - 4 - need, "r2")
    b.branch("bgt", out)


def _f1_only(b: Block, zero: str) -> None:
    """To `zero` (which clears the index) when the index names no car, or the game runs linked play or the operator's fixed course
    (fix round 1, item 3: those stay on the F-1 by construction, whatever wrote the byte). Uses no register."""
    b.emit("cmp.b imm,abs", CARS - 1, layout.CAR_BYTE)
    b.branch("bh", zero)
    b.emit("cmp.b imm,abs", 0, LINKED)
    b.branch("bne", zero)
    b.emit("cmp.b imm,abs", 0, OPERATOR_COURSE)
    b.branch("bne", zero)


def _entity_row(b: Block) -> None:
    """a_load: R0 the row's number among the car's rows (R1), R2 the entity: the row's four words into the entity's ENTITY_FIELDS."""
    b.emit("shl.w imm,reg", 4, "r0")
    b.emit("add.w reg,reg", "r1", "r0")
    for k, slot in enumerate(ENTITY_FIELDS):
        b.emit("mov.w disp[reg],reg", 4 * k, "r0", "r4")
        b.emit("mov.w reg,disp[reg]", "r4", slot, "r2")


def _entity_next(b: Block, loop: str) -> None:
    """a_load: the next entity (R2), R3 entities left; back to `loop` while any is left."""
    b.emit("add.w imm,reg", ENTITY_STRIDE, "r2")
    b.emit("sub.w imm,reg", 1, "r3")
    b.branch("bne", loop)


def code(at: int, tabs: dict[str, int], need1: int, need2: int, fixed: int, bank_routine: int,
         force_room_fail: bool = False) -> tuple[bytes, dict[str, int]]:
    """The cars' routines at `at`: "hook_a" (the main loop's submit), "hook_b" (the load's re-sync submit), "carclear", "carbank".
    `tabs`: the addresses of the per-index tables ("chunk1", "chunk2", "rows", "cells": five words each, index 0 first) and of the
    game's eight colour-body records ("human_table", `human_bodies`); each car's human rows follow its sixteen car-number rows.
    Fix round 1: an index no car has, linked play and the operator's fixed course clear the index (`_f1_only`); an upload that
    does not fit its list clears it too ("a_fail", "b_zero"), so that race is the F-1's (the F-1's cells and fields, no pointer to
    a polygon RAM copy that was not made). `force_room_fail`: a test build whose room guards always fail."""
    b = Block(at)
    # ---- hook A
    b.label("hook_a")                                       # index 0: two instructions and the submit (stage 0's count)
    b.emit("cmp.b imm,abs", 0, layout.CAR_BYTE)
    b.branch("bne", "a_car")
    b.label("a_submit")
    b.emit("jmp abs", SUBMIT)
    b.label("a_car")
    _f1_only(b, "a_zero")
    b.emit("cmp.b imm,abs", LOCK_MODE, NEXT_MODE)
    b.branch("be", "a_lock")
    b.emit("cmp.b imm,abs", LOCK_MODE, MODE)
    b.branch("be", "a_load")
    b.emit("cmp.b imm,abs", marks.END_MODES[0], MODE)       # stage 5: the race's end, the record's car (marks.emit_mark)
    b.branch("blt", "a_submit")
    b.emit("cmp.b imm,abs", marks.END_MODES[1], MODE)
    b.branch("bgt", "a_submit")
    field.emit_restore(b)                                   # the time record pointer back to the game's (field.py)
    marks.emit_mark(b, "a_submit")
    b.label("a_zero")
    b.emit("mov.b imm,abs", 0, layout.CAR_BYTE)
    b.emit("jmp abs", SUBMIT)
    b.label("a_lock")                                       # the lock pass: chunk 1 of the chosen car
    b.emit("pushm imm", SAVE)
    _room(b, need1, "a_fail", force_room_fail)
    b.emit("movz.bw abs,reg", layout.CAR_BYTE, "r4")
    b.emit("mov.w abs(reg),reg", tabs["chunk1"], "r4", "r4")
    b.raw(IRQ_OFF)
    b.emit("mov.b imm,abs", (layout.BANK << 4) | 1, BANKREG)
    _copy(b, "a_copy", "r4")
    b.emit("mov.w reg,abs", "r1", LIST_PTR)
    b.emit("mov.b imm,abs", SELECT_BANK, BANKREG)
    b.raw(IRQ_ON)
    b.emit("popm imm", SAVE)
    b.emit("jmp abs", SUBMIT)
    b.label("a_fail")                                       # no room for chunk 1: this race is the F-1's
    b.emit("mov.b imm,abs", 0, layout.CAR_BYTE)
    b.emit("popm imm", SAVE)
    b.emit("jmp abs", SUBMIT)
    b.label("a_load")                                       # the load's last pass: the sixteen entities' model fields
    b.emit("pushm imm", 0x1F)
    b.emit("movz.bw abs,reg", layout.CAR_BYTE, "r1")
    b.emit("mov.w abs(reg),reg", tabs["rows"], "r1", "r1")
    b.emit("mov.w imm,reg", ENTITY0, "r2")
    b.emit("mov.w imm,reg", ENTITIES, "r3")
    # a one-cabinet game (LINK ID 0, the cell the game's own damage code tests at 0xfeb8d6): no human holds a colour record, so the
    # colour search is skipped and every entity takes its car-number row in v0.7's loop, at v0.7's cost (the suite fix: the search
    # cost a one-player load 344 us). A linked cabinet holds LINK ID 1 (master) or 2 (slave) from the boot on ([V] suite fix)
    b.emit("cmp.b imm,abs", 0, LINKED)
    b.branch("bne", "a_entity")
    b.label("a_plain")
    b.emit("movz.bw disp[reg],reg", 4, "r2", "r0")          # the car's number
    b.emit("cmp.w imm,reg", ENTITIES - 1, "r0")
    b.branch("bh", "a_plain_next")
    _entity_row(b)
    b.label("a_plain_next")
    _entity_next(b, "a_plain")
    b.branch("br", "a_rows_done")
    b.label("a_entity")
    # linked car colours: a human's +0xAC holds the game's colour-c body record (0xfe8de9, earlier in this pass): the car's human
    # row c, row ENTITIES + c of its rows (the human rows follow the sixteen car-number rows)
    b.emit("mov.w disp[reg],reg", ENTITY_FIELDS[0], "r2", "r4")
    b.emit("mov.w imm,reg", 0, "r0")
    b.label("a_colour")
    b.emit("cmp.w abs(reg),reg", tabs["human_table"], "r0", "r4")
    b.branch("be", "a_human")
    b.emit("add.w imm,reg", 1, "r0")
    b.emit("cmp.w imm,reg", COLOURS, "r0")
    b.branch("bne", "a_colour")
    b.emit("movz.bw disp[reg],reg", 4, "r2", "r0")          # any other entity: the row of its car number
    b.emit("cmp.w imm,reg", ENTITIES - 1, "r0")
    b.branch("bh", "a_next")
    b.branch("br", "a_row")
    b.label("a_human")
    b.emit("add.w imm,reg", ENTITIES, "r0")
    b.label("a_row")
    _entity_row(b)
    b.label("a_next")
    _entity_next(b, "a_entity")
    b.label("a_rows_done")
    field.emit_scale(b, "a_scaled")                       # stage 5: the field's pace and the clock, once a load
    b.label("a_scaled")
    b.emit("popm imm", 0x1F)
    b.emit("jmp abs", SUBMIT)
    # ---- hook B
    b.label("hook_b")
    b.emit("pushm imm", SAVE)
    b.emit("cmp.b imm,abs", 0, layout.CAR_BYTE)
    b.branch("be", "b_cells")
    _f1_only(b, "b_zero")
    b.emit("movz.bw abs,reg", layout.CAR_BYTE, "r5")
    b.emit("mov.w abs(reg),reg", tabs["chunk2"], "r5", "r4")
    b.emit("cmp.w imm,reg", 0, "r4")
    b.branch("be", "b_cells")
    _room(b, need2, "b_zero", force_room_fail)              # no room for chunk 2: this race is the F-1's
    b.branch("br", "b_cells")
    b.label("b_zero")
    b.emit("mov.b imm,abs", 0, layout.CAR_BYTE)
    b.label("b_cells")                                      # the cells of the index as it now stands (0: the game's own values)
    b.emit("movz.bw abs,reg", layout.CAR_BYTE, "r5")
    b.emit("mov.w abs(reg),reg", tabs["cells"], "r5", "r1")
    b.emit("mov.w imm,reg", layout.CELLS, "r2")
    b.emit("mov.w imm,reg", layout.COPY_SIZE // 2, "r3")          # the slot cells, the driving cells (stage 4), the field cells (5)
    b.emit("movcu.h [reg],reg,[reg],reg", "r1", "r3", "r2", "r3")
    b.emit("cmp.w imm,reg", 0, "r5")
    b.branch("be", "b_plain")
    b.emit("mov.w abs(reg),reg", tabs["chunk2"], "r5", "r4")
    b.emit("cmp.w imm,reg", 0, "r4")
    b.branch("be", "b_plain")
    b.emit("mov.w abs,reg", LIST_PTR, "r1")                 # (the room was checked above)
    b.raw(IRQ_OFF)
    b.emit("mov.b imm,abs", (layout.BANK << 4) | 1, BANKREG)
    _copy(b, "b_copy", "r4")
    b.emit("mov.w reg,abs", "r1", LIST_PTR)
    # The course's own bank back with the game's routine, as the load maps it (main's `bank`, 0x2799d6): it takes no argument in
    # a register (it reads the menu entry 0x501940, 0x501934 and the direction flag 0x502294 through `entry` 0x279814), saves
    # R1 and R8 itself and changes R0 and the flags; R0..R12, R27, R28 are saved here (SAVE) around all of hook B.
    b.emit("jsr abs", bank_routine)
    b.raw(IRQ_ON)
    b.emit("mov.h abs,reg", LIST_CONTROL, "r6")
    b.emit("and.w imm,reg", 0x40, "r6")
    b.emit("jsr abs", SUBMIT)
    b.label("b_wait")                                       # until MAME renders this list (its uploads executed)
    b.emit("mov.h abs,reg", LIST_CONTROL, "r0")
    b.emit("and.w imm,reg", 0x40, "r0")
    b.emit("cmp.w reg,reg", "r6", "r0")
    b.branch("be", "b_wait")
    b.emit("popm imm", SAVE)
    b.emit("rsr")
    b.label("b_plain")
    b.emit("popm imm", SAVE)
    b.emit("jmp abs", SUBMIT)
    # ---- the index's clears
    b.label("carclear")                                     # dirclear's tail: the direction word, then the index
    b.emit("mov.w imm,abs", 0, layout.DIRECTION_WORD)
    # the build's car (0 without one), unconditionally: `dirclear`'s contract writes no register and no condition flag (fix round
    # 2; the code after its call, 0xfe3cd4.., reads none either). On linked play and the operator's fixed course hooks A and B
    # clear the index before anything uses it (`_f1_only`), so those stay on the F-1 by construction
    b.emit("mov.b imm,abs", fixed, layout.CAR_BYTE)
    b.emit("rsr")
    b.label("carbank")                                      # bankdemo's tail: the index, then the game's bank routine
    b.emit("mov.b imm,abs", 0, layout.CAR_BYTE)
    b.emit("jmp abs", bank_routine)
    data, labels = b._layout()
    return data, labels


def human_bodies(rs: RomSet) -> tuple[int, ...]:
    """The eight colour-body record addresses of the game's operator car table (the first word of each of its eight 0x20-byte
    rows, CAR COLOR 0..7). PatchError when two are equal or one is also the first word of a row of the car table (`CAR_TABLE`) or
    of the linked computer-car table (`LINKED_CAR_TABLE`, the record a linked race's computer cars hold at a_load): each must name
    its colour alone, so that a_load never takes a computer car for a human."""
    out = tuple(_u32(rs.boot, V60_BOOT, OPERATOR_TABLE + 0x20 * c) for c in range(COLOURS))
    if len(set(out)) != len(out):
        raise PatchError(f"the operator car table's colour-body records are not eight different ones: {[hex(v) for v in out]}")
    for name, table, rows in (("the car table", CAR_TABLE, 16), ("the linked computer-car table", LINKED_CAR_TABLE, COLOURS)):
        firsts = {_u32(rs.boot, V60_BOOT, table + 0x20 * k) for k in range(rows)}
        clash = [hex(v) for v in out if v in firsts]
        if clash:
            raise PatchError(f"the operator car table's colour-body records {clash} are also rows of {name}")
    return out


# ---- the install ----------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Installed:
    """What `install_cars` placed (the tests read it back with `read_back`)."""
    images: dict[int, CarImage]
    records: dict[int, dict[str, int]]      # car index -> {record name: its program-ROM address}
    cells: dict[int, int]                   # car index (0 the F-1) -> its cell block's address
    rows: dict[int, int]                    # car index -> its sixteen entity rows' address
    colour_entries: int                     # colour entries written
    colour_room: int                        # the run's entries
    labels: dict[str, int]
    sources: dict[int, int]                 # car index (1..4) -> its words' address in the payload (bank 1's window)
    human: dict[int, int] = dataclasses.field(default_factory=dict)     # car index (1..4) -> its eight human rows' address (16 bytes each)
    human_table: int = 0                    # the address of the eight `human_bodies` values (32 bytes)


def record_names(n: str) -> tuple[str, ...]:
    if n in ("opponent_near", "opponent_far"):
        return tuple(f"{n}/{s}" for s in LIVERIES)
    if n in ("body", "cockpit"):
        return (n, *(f"{n}/{s}" for s in COLOUR_SCHEMES[1:]))
    return (n,)


def install_cars(rs: RomSet, cars: list, *, fixed_car: int | None = None, handling=None) -> RomSet:
    """`rs` (a built PS2 Tracks set without the cars) with `cars` (the four ArcadeCars, indices 1..4) installed (the module
    docstring); the index left 0 at every select screen's start, or `fixed_car` (1..4) there. Stage 3a: without a fixed car, the
    CAR SELECT screen (cars/screen.py), the index's only writer; a fixed car (a test aid) skips it: no byte of the screen. PatchError,
    `rs` untouched, when a block is not free, a site holds other bytes, a car or an object is missing or over its cap, or something
    does not fit. Stage 4: each car's driving (`driving`); `handling` the build's weather handling tune (HandlingTune(), the
    default, when None)."""
    out, inst = _install(rs, cars, fixed_car, handling=handling)
    if fixed_car is None:
        from vrtools.arcade.cars import screen
        out = screen.install(out, inst)
    return out


def _install(rs: RomSet, cars: list, fixed_car: int | None, force_room_fail: bool = False,
             handling=None) -> tuple[RomSet, Installed]:
    from vrtools.arcade.cars import driving
    from vrtools.arcade.colours import TABLE_BASE, nearest, palette_from_rom
    from vrtools.arcade.directory import directory_layout
    layout.check(rs)
    check_sites(rs)
    drive = driving.lay_out(rs, tune=handling)                  # stage 4: every driving site and the weather's checked first
    fl = field.lay_out(rs)                                      # stage 5: the field's and the clock's sites checked first
    lay = directory_layout()
    for name, site in layout.PROGRAM_SITES.items():
        have = rs.program[site.start - V60_PROGRAM:site.start - V60_PROGRAM + len(site.old(lay))]
        if have != site.old(lay):
            raise PatchError(f"the cars' program site {name} ({site.start:#x}) holds {have.hex()}, not {site.old(lay).hex()}")
    by_index = {c.index: c for c in cars}
    if sorted(by_index) != list(range(1, CARS)):
        raise PatchError(f"the cars install needs cars 1..{CARS - 1}, got {sorted(by_index)}")
    if fixed_car not in (None, *range(1, CARS)):
        raise PatchError(f"no car {fixed_car} to fix (1..{CARS - 1})")
    for k in range(1, CARS):
        car_image(by_index[k])                                  # every object within its cap (PatchError naming car and object)
    check_wheel_draw(rs, cars)                                  # the set draws the wheels as the cars were converted for
    plan = cockpit_plan(rs, cars)                               # the premise, every car's D and its cockpit body's push (PatchError)
    by_index = {k: pushed_car(c, plan[k][2]) for k, c in by_index.items()}          # fix round 2: the cockpit body given way
    images = {k: car_image(by_index[k]) for k in range(1, CARS)}
    f1_wheel = cars.f1_wheel
    livery = liveries(rs)
    pal = palette_from_rom(rs, 0)
    # colour lists
    blocks = [layout.block("cars colours"), layout.block("cars colours 2")]      # the lists fill the first, then the second
    room = sum(b.size // 2 for b in blocks)
    col_words = [bytearray() for _ in blocks]
    tex_of: dict[int, dict[tuple[str, str], int]] = {}
    cache: dict[int, int] = {}
    for k in range(1, CARS):
        tex_of[k] = {}
        for key, cols in colour_lists(by_index[k]).items():
            words = bytearray()
            for c in cols:
                c = tuple(int(v) for v in c)
                if c not in cache:
                    cache[c] = nearest(pal, c) & 0x3FF
                words += struct.pack("<H", cache[c])
            for b, buf in zip(blocks, col_words):                  # a list never straddles two blocks
                if len(buf) + len(words) <= b.size:
                    tex_of[k][key] = TABLE_BASE + (b.start - V60_PROGRAM) // 2 + len(buf) // 2 - 1     # a record advances before it draws
                    buf += words
                    break
            else:
                raise PatchError(f"the cars' colour lists do not fit the colour table's runs ({room} entries; car {k}, {key})")
    entries = sum(len(buf) for buf in col_words) // 2
    # the program block: tables, records, rows, cell blocks, then the code
    prog = layout.block("cars program")
    payload = layout.block("cars payload")
    blob = bytearray()

    def here() -> int:
        return prog.start + len(blob)

    def align(n: int = 16) -> None:
        blob.extend(b"\xff" * (-len(blob) % n))
    src_of, at = {}, payload.start
    for k in range(1, CARS):
        src_of[k] = at
        at += len(images[k].words)
    if at > payload.start + payload.size:
        raise PatchError(f"the four cars' {at - payload.start} bytes do not fit the payload block ({payload.size})")
    tabs = {"chunk1": [0] * CARS, "chunk2": [0] * CARS, "rows": [0] * CARS, "cells": [0] * CARS,
            "human": [0] * CARS}
    bodies = human_bodies(rs)
    records: dict[int, dict[str, int]] = {}
    for k in range(1, CARS):
        img = images[k]
        for which in ("chunk1", "chunk2"):
            ps = getattr(img, which)
            if ps:
                tabs[which][k] = here()
                for off, adr, n in ps:
                    blob.extend(struct.pack("<3I", src_of[k] + 4 * off, adr, n))
                blob.extend(bytes(ROW))
        align()
        records[k] = {}
        lists = colour_lists(by_index[k])
        for n in STORED:
            for rn in record_names(n):
                scheme = rn.split("/")[1] if "/" in rn else (PLAYER if n in ("body", "body_damaged", "cockpit")
                                                              or n.startswith("wheel_") else SHARED)
                records[k][rn] = here()
                blob.extend(struct.pack("<4I", img.starts[n], tex_of[k][_list_of(lists, n, scheme)], img.records[n], 0))
        records[k].update({a: records[k][d] for a, d in ALIAS.items()})      # an undrawn frame's slot: its drawn frame's record
        rec = records[k]
        tabs["rows"][k] = here()
        for car in range(ENTITIES):
            if car == 0:
                row = (rec["body"], rec["body"], rec["cockpit"], rec["body"])
            else:
                j = LIVERIES[livery[car]]
                row = (rec[f"opponent_near/{j}"], rec[f"opponent_near/{j}"], rec["cockpit"], rec[f"opponent_far/{j}"])
            blob.extend(struct.pack("<4I", *row))
        tabs["human"][k] = here()                               # the human's rows: CAR COLOR c's body and cockpit records, c = 0..7
        row_bytes = 4 * len(ENTITY_FIELDS)
        if tabs["human"][k] != tabs["rows"][k] + row_bytes * ENTITIES:          # a_load reads human row c as row ENTITIES + c
            raise PatchError(f"car {k}'s human rows do not follow its {ENTITIES} car-number rows")
        for c in range(COLOURS):
            b, ck = (rec["body"], rec["cockpit"]) if c == 0 else (rec[f"body/colour{c}"], rec[f"cockpit/colour{c}"])
            blob.extend(struct.pack("<4I", b, b, ck, b))
        at = tabs["rows"][k] - prog.start                       # colour 0's human row is car 0's (the one-cabinet player's) row,
        if blob[at:at + row_bytes] != blob[at + row_bytes * ENTITIES:at + row_bytes * (ENTITIES + 1)]:      # byte for byte
            raise PatchError(f"car {k}'s human row of colour 0 is not its player row")
        tabs["cells"][k] = here()
        # ArcadeCar.eye (stage 1's name) is the disc's steering wheel place (stage 2b)
        blob.extend(cell_block(rec, by_index[k].wheel_offsets, cockpit_cells(rs, by_index[k].eye, f1_wheel)))
        blob.extend(drive.blocks[k])                            # stage 4: its driving block, copied with its cells
        blob.extend(fl.blocks[k])                               # stage 5: its field cells, copied with them
    tabs["cells"][0] = here()
    blob.extend(f1_cells(rs))
    blob.extend(drive.blocks[0])
    blob.extend(fl.blocks[0])
    align()
    human_table = here()
    blob.extend(struct.pack(f"<{COLOURS}I", *bodies))
    tab_at = {"human_table": human_table}
    for name in ("chunk1", "chunk2", "rows", "cells"):
        tab_at[name] = here()
        blob.extend(struct.pack(f"<{CARS}I", *tabs[name]))
    align()
    need = lambda which: max(sum(ROW + 4 * n for _, _, n in getattr(images[k], which)) for k in range(1, CARS))
    code_at = here()
    data, labels = code(code_at, tab_at, need("chunk1"), need("chunk2"), fixed_car or 0, lay["bank"], force_room_fail)
    blob.extend(data)
    if len(blob) > prog.size:
        raise PatchError(f"the cars' program block holds {len(blob)} bytes, {prog.size} at most")
    # write
    program, boot, rdata = bytearray(rs.program), bytearray(rs.boot), bytearray(rs.data)
    program[prog.start - V60_PROGRAM:prog.start - V60_PROGRAM + len(blob)] = blob
    for b, buf in zip(blocks, col_words):
        program[b.start - V60_PROGRAM:b.start - V60_PROGRAM + len(buf)] = buf
    off = layout.BANK * layout.BANK_SIZE + payload.start - layout.WINDOW
    for k in range(1, CARS):
        o = off + src_of[k] - payload.start
        rdata[o:o + len(images[k].words)] = images[k].words
    for s in layout.SITES:
        o = s.address - V60_BOOT + s.am
        boot[o:o + 5] = bytes([s.mode if s.keep_mode else layout.AM_ABS]) + struct.pack("<I", layout.CELLS + s.cell)
    for name, label in (("the list submit call", "hook_a"), ("the load's submit call", "hook_b")):
        site = layout.block(name)
        boot[site.start - V60_BOOT:site.start - V60_BOOT + site.size] = asm("jsr abs", labels[label])
    for name, site in layout.PROGRAM_SITES.items():
        new = asm("jmp abs", labels[site.target])
        new += asm("nop") * (len(site.old(lay)) - len(new))
        program[site.start - V60_PROGRAM:site.start - V60_PROGRAM + len(new)] = new
    out = dataclasses.replace(rs, program=bytes(program), boot=bytes(boot), data=bytes(rdata))
    out = driving.install(out, drive)
    out = field.install(out, fl)                                # stage 5: the field's sites, the stretched force tables
    fblk = layout.block("cars field")                           # the ranking row's mark after the tables
    mark_at = fblk.start + (len(fl.rom) + 15) // 16 * 16
    page, page_labels = marks.page_bytes(mark_at)
    if mark_at + len(page) > fblk.start + fblk.size:
        raise PatchError(f"the ranking mark does not fit the cars' field block ({mark_at + len(page) - fblk.start} bytes)")
    program = bytearray(out.program)
    program[mark_at - V60_PROGRAM:mark_at - V60_PROGRAM + len(page)] = page
    out = marks.install(dataclasses.replace(out, program=bytes(program)), page_labels["mark"])
    labels = {**labels, "mark": page_labels["mark"]}
    return out, Installed(images, records, {k: tabs["cells"][k] for k in range(CARS)}, {k: tabs["rows"][k] for k in range(1, CARS)},
                          entries, room, labels, dict(src_of),
                          {k: tabs["human"][k] for k in range(1, CARS)}, human_table)


def cell_block(rec: dict[str, int], wheel_offsets, cockpit: bytes) -> bytes:
    """A car's cell block (layout's cell offsets): its records in every slot outside the car table, its wheel offsets, its cockpit
    cells (`cockpit_cells`: the view table and the interior's placements)."""
    c = bytearray(layout.CELLS_SIZE)
    put = lambda off, *v: struct.pack_into(f"<{len(v)}I", c, off, *v)
    put(layout.C_SHADOW, rec["shadow"])
    put(layout.C_SHADOWS, rec["shadow"], rec["shadow_small"], *([rec["shadow_damage"]] * 6))
    put(layout.C_DAMAGED, rec["body"], rec["body_damaged"], rec["body_damaged"])
    put(layout.C_COCKPIT_DAMAGED, rec["cockpit"], rec["cockpit"], rec["cockpit"])
    put(layout.C_WHEELS, rec["wheel_fl"], rec["wheel_fr"], rec["wheel_rl"], rec["wheel_rr"])
    put(layout.C_WHEEL_SET, *(rec[f"opponent_wheels_{k}"] for k in range(slots.WHEEL_SET_FRAMES)))
    put(layout.C_DAMAGE_BODIES, *([rec["body"]] * 16))         # visible damage is a non-goal (spec): the intact body
    if len(wheel_offsets) != 4:
        raise PatchError(f"{len(wheel_offsets)} wheel offsets, not 4")
    struct.pack_into("<12f", c, layout.C_OFFSETS, *(float(v) for w in wheel_offsets for v in w))
    if len(cockpit) != layout.C_INTERIOR + 32 - layout.C_VIEWS:
        raise PatchError(f"{len(cockpit)} bytes of cockpit cells, not {layout.C_INTERIOR + 32 - layout.C_VIEWS}")
    c[layout.C_VIEWS:layout.C_INTERIOR + 32] = cockpit
    return bytes(c)
