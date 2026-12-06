"""vr-complete (docs/ROADMAP.md, M7): the cars of the PS2 version as models that the player's car can use.

The arcade program draws a car from a model record: a pointer to a row of 16-byte object records in the program ROM (polygon
ROM word address, colour table address, record count, 0). The player's own row is at 0x2e0bc0: the near body two times, a
record of three large quads, the two bodies for a longer distance with that record between them (docs/OPTION-B.md, "Cars and
opponents"). Its wheels and its cockpit parts are objects of their own, which the game's code places for the arcade car.

This module writes, for each PS2 car after the first (the first one is the arcade car itself, to the vertex):

- one polygon ROM object, from the car's body model `carNN.bin` (no wheels, 546 to 819 triangles), with its colours from the
  car's swatch texture and vertex colours, as the PS2 courses' faces get theirs;
- a second object for the cockpit camera: the front part of the body below the eye line (COCKPIT_FRONT, COCKPIT_TOP), as the
  arcade's own nose object is (0.07 to 0.46 high, from 0.2 behind the middle to the front), and a second row of records for
  it, as the row that each arcade car has in the third model pointer (COCKPIT_ROW). A PS2 car has the disc's driver's view
  model `carNN_Dr.bin` as this object instead, and the pack moves the cockpit camera and the arcade's steering wheel to the
  car's own places (COCKPIT_CELLS, docs/STUDY-COCKPITS.md);
- a table of the car's four wheel places, as the arcade's own at 0xfd3856 (left front, right front, left rear, right rear: x, y,
  z), from the places where the car's full model `lodbNN.bin` touches the ground;
- a row of six object records as the player's own, with the new object in each body place;
- an entry in the car directory, a block at CAR_DIRECTORY in the program ROM's second megabyte, which the runtime reads: the
  car's name and the five model pointers of the game's car table (0xfcd395), with the row in the places of the player's.

The game's code takes the wheel places from its table at WHEEL_SITE. This module points that site at a small routine that
takes the table's address from a cell of the runtime's battery RAM (WHEEL_CELL) when the runtime has set one, else the
arcade's own. So the arcade's wheel objects turn and steer at the places of the chosen car, at the car's own wheel sizes. The
runtime sets the cell and the five pointers of the player's car record (src/games/vr/gameplay.cpp).

The same method gives a car its gears and engine force (HANDLING), its grip (GRIP), its race clock (clock_skip) and its
engine pitch (ENGINE): the pack points a place in the game's code at a routine that reads a cell, and the runtime sets the
cell from the car's directory entry. The routines and the wheel tables are in the block CAR_CODE."""
from __future__ import annotations

import dataclasses
import struct

import numpy as np

from vrtools.arcade import colours as C
from vrtools.arcade.codepatch import patch_span
from vrtools.arcade.patch import Allocator, PatchError, poly_free_runs, write_colour_entries, write_polygons
from vrtools.arcade.polyrom import Z_MODE_NEAR, encode_object
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.v60asm import Block
from vrtools.convert.geometry import WorldQuad, assign_colours

CAR_DIRECTORY = 0x322000            # in the program ROM's second megabyte, after the storm's lists (carrier.LISTS_MORE)
CAR_DIRECTORY_BYTES = 0x1000
MAGIC = b"VRXCARS1"
ENTRY_BYTES = 96                    # name[16], five model pointers for the player, the row's address, the wheel table's address,
                                    # five model pointers for another driver's car (0: none), the handling tables' address,
                                    # the grip (16 bits with a sign), the clock's share (16 bits); from +72: the engine
                                    # pitch's factor in 1/64 (16 bits) and its shift (16 bits with a sign), the brake
                                    # force (a float); from +80: the cockpit's move D (y and z, two floats: 0 and 0 for
                                    # a car with no cockpit of its own, which keeps the arcade's dashboard); from +88: the
                                    # needle's pivot (y and z, two floats: 0 and 0 for the arcade's place moved by D)
OLD_ENTRY_BYTES = 72                # (a directory whose header has 0 for the entry size: a pack from before 2026-11-30)

# The handling (M7 step 5). The arcade program keeps the drive train of the player's car in six tables of its boot ROM, which
# its physics code reads by the gear (0 to 6) or by the engine speed / 128:
ARCADE_TABLES = (("torque", 0xFD15FB, 144, "f"),        # the engine's force by engine speed / 128 (automatic gears)
                 ("torque manual", 0xFD183B, 144, "f"),  # the same with the other transmission setting
                 ("gear", 0xFD37BA, 7, "f"),             # engine speed for a unit of road speed, by gear: also the force's factor
                 ("shift down", 0xFD37D6, 7, "i"),       # the engine speed under which the automatic gearbox shifts down
                 ("shift up", 0xFD37F2, 7, "i"),         # ... over which it shifts up (the top gear: never)
                 ("shift factor", 0xFD380E, 7, "f"))     # the engine speed's factor at a shift up: gear[g + 1] / gear[g]
# The code reads each table with `TABLE[PC](Rn)` (the mode byte 0xf2 and a 32-bit displacement). HANDLING_SITES are the eleven
# instructions (their addresses, the table). Each becomes `[CELL](Rn)` (the mode byte 0xfb and the cell's address: the same
# length), so the table's address comes from a cell of the runtime's battery RAM. The runtime sets the six cells on each frame:
# the chosen car's tables, or the arcade's own (src/games/vr/gameplay.cpp).
HANDLING_SITES = ((0xFED073, "torque"), (0xFED092, "torque manual"), (0xFED07C, "gear"), (0xFED09B, "gear"), (0xFED252, "gear"),
                  (0xFEDAE9, "shift up"), (0xFEDAF7, "shift down"),
                  (0xFEDB29, "shift factor"), (0xFEDB95, "shift factor"), (0xFEDC3C, "shift factor"), (0xFEDC84, "shift factor"))
HANDLING_CELLS = 0x411FD0           # six cells, in ARCADE_TABLES' order (the wheel cell is at 0x411ff0)
HANDLING_AT = 0x323000              # the cars' tables, after the car directory's block
HANDLING_BYTES = 0x4000              # (12 cars)
HANDLING_CAR_BYTES = sum(4 * n for _, _, n, _ in ARCADE_TABLES)
SHIFT_UP_AT, NEVER = 15000, 50000   # the arcade's shift up engine speed, and its top gear's
# What each car's tables are made from: its top speed and its engine force against the arcade car's, and its gear ratios (None:
# the arcade's seven). The Saturn cars' ratios are the Saturn program's own (docs/research/cars.md, 6b). The other numbers are
# estimates from the sources of that document, not measured values: the Saturn manual's top speeds, and the traits that the
# PS2 sources give in words. The project owner must drive each car before these numbers stay.
HANDLING = {
    "F-1 70'S": (0.93, 1.15, None), "PROTOTYPE": (1.08, 1.45, None), "COUPE": (0.90, 0.85, None), "CLASSIC": (0.96, 1.00, None),
    "GO KART": (0.45, 0.14, (1.407, 0.703, 0.459)), "F-160": (0.925, 0.95, (3.058, 1.835, 1.099, 0.879, 0.715)),
    "SATURN COUPE": (0.925, 0.90, (1.709, 1.207, 0.947, 0.559, 0.417)), "GTP": (1.15, 1.75, (2.637, 1.867, 1.241, 0.894, 0.713, 0.578)),
    "STOCK": (0.90, 0.82, None),            # (the 32X Stock car: slower than the Formula, as that version's manual says)
    "PROTOTYPE 32X": (1.05, 1.30, None),
}
# The grip (docs/OPTION-B.md, "Grip"). The game makes a car's grip (+164 of its record, 64 to 255) from a base (392 in a
# single race) and the loads on the car. The steering turns the car by the grip's share of what the wheel asks. A car of the
# directory adds GRIP[name] to the base: the wet road of the weather is -16. The pack points the game's code at GRIP_SITE
# (`add.w R18, R20; cmp.w #40, R20`) at a routine, which adds the value of GRIP_CELL for the player's car. The runtime
# sets the cell (src/games/vr/gameplay.cpp). These numbers are estimates too: the project owner must drive each car.
GRIP = {"F-1 70'S": -12, "PROTOTYPE": 8, "COUPE": -16, "CLASSIC": -24, "GO KART": 16, "F-160": -6, "SATURN COUPE": -14, "GTP": 10,
        "STOCK": -10, "PROTOTYPE 32X": 6}
GRIP_SITE = 0xFEB48A
GRIP_SITE_BYTES = bytes.fromhex("845274bc34f440000000")
GRIP_CELL = 0x411FE8                # in the runtime's battery RAM, after the six handling cells: the chosen car's grip change
PLAYER_POINTER = 0x501320           # the player's car record
# The race clock (docs/OPTION-B.md, "Race clock"). The game takes one from the time left (TIME_LEFT) on each of its steps
# in a single race (CLOCK_SITE: `dec.w 50116C[PC]`), and its tables of start time and checkpoint time are made for the F-1.
# A car that is much slower than the F-1 cannot complete a lap in that time. For such a car the pack skips a share of the
# steps: CLOCK_CELL holds the share in 1/256 (the runtime sets it), and CLOCK_SUM in the same RAM is the routine's own sum.
# The share comes from the car's top speed against the arcade car's (HANDLING): none down to CLOCK_FULL of the arcade's.
CLOCK_SITE = 0xFE47C1
CLOCK_SITE_BYTES = bytes.fromhex("d4f2abc951ff")
TIME_LEFT = 0x50116C
CLOCK_CELL = 0x411FEC               # in the runtime's battery RAM: the share of the clock's steps to skip, in 1/256
CLOCK_SUM = 0x411FC8                # the routine's sum of shares: a step is skipped each time it passes 256
CAR_CODE = 0x327000                 # the block of the cars' wheel tables and routines, after the handling tables
CAR_CODE_BYTES = 0x1000
CLOCK_FULL = 0.9


# The engine pitch (docs/OPTION-B.md, "Engine sound"). The game's code at 0xffa390 makes a level of 1 to 127 from the engine
# speed of the player's car and sends it to the sound board as the command 0xc000 + level. For a car of the directory the
# pack changes the level at ENGINE_SITE (`and.h #7F, R0; or.h #C000, R0`) to level * factor / 64 + shift, kept in 1 to 127.
# ENGINE[name] is (factor in 1/64, shift). The runtime sets ENGINE_CELL (the shift in the high half). These numbers are
# estimates by ear of the car types, not measured values: the project owner must hear each car.
ENGINE = {"F-1 70'S": (58, -4), "PROTOTYPE": (54, 0), "COUPE": (48, 0), "CLASSIC": (40, 0),
          "GO KART": (64, 28), "F-160": (64, 8), "SATURN COUPE": (48, 0), "GTP": (54, 0), "STOCK": (44, 0),
          "PROTOTYPE 32X": (54, 0)}
ENGINE_SITE = 0xFFA3E6
ENGINE_SITE_BYTES = bytes.fromhex("a220f47f008a20f400c0")
ENGINE_CELL = 0x411FC4              # in the runtime's battery RAM: the factor (low half) and the shift (high half); 0: none


# The brakes (docs/OPTION-B.md, "Brakes"). The game's code makes the brake force from the pedal (a table of shares) times
# 1820.0, an immediate at BRAKE_SITE (`mov.w #1820.0, [R24]`). The pack changes that instruction to read BRAKE_CELL (the
# same length), which the runtime sets to the car's force, or to the arcade's. The game limits the net force at -1820 and
# locks the wheels there, so a force above the arcade's only locks the wheels sooner: BRAKE[name] is a share of 1820, at
# most 1. These numbers are estimates too.
BRAKE = {"F-1 70'S": 0.90, "PROTOTYPE": 1.0, "COUPE": 0.85, "CLASSIC": 0.75, "GO KART": 0.70, "F-160": 0.95, "SATURN COUPE": 0.85,
         "GTP": 1.0, "STOCK": 0.85, "PROTOTYPE 32X": 1.0}
BRAKE_FORCE = 1820.0
BRAKE_SITE = 0xFED153
BRAKE_SITE_BYTES = bytes.fromhex("2d80f40080e34478")
BRAKE_CELL = 0x411FC0               # in the runtime's battery RAM: the brake force as a float (it must hold one at each moment)
# The game keeps the net force at -1820 or above, and locks the wheels at that limit: `cmpf.s #-1820.0, R11` (BRAKE_LIMIT_TEST)
# and `mov.w #-1820.0, R11` (BRAKE_LIMIT_SITE). With the weather, the test is in the stub of the weather's brake site, so the
# pack looks for it. Each one reads BRAKE_LIMIT_CELL instead (the same length): the car's force with a minus sign.
BRAKE_LIMIT_TEST = bytes.fromhex("5ca0f40080e3c46b")
BRAKE_LIMIT_SITE = 0xFED183
BRAKE_LIMIT_SITE_BYTES = bytes.fromhex("2d2bf40080e3c4")
BRAKE_LIMIT_CELL = 0x411FBC


# The cockpits (docs/STUDY-COCKPITS.md, steps 1 and 2, the project owner's answers of 2026-12-03). The game puts the camera
# of the cockpit view, the arcade's dashboard and the steering wheel at fixed places for the F-1. A PS2 car has its own
# driver's view model (`carNN_Dr.bin`), and the PS2 program has the place of each car's steering wheel (ps2.car.EYE: the F-1's
# is at the arcade's steering wheel, 0.39 high and 0.90 to the front). So the cockpit of a PS2 car is the F-1's moved by D, its
# steering wheel's place less the F-1's (y and z). The driver of the Coupe and of the Classic sits to one side: the builder
# moves that car's driver's view model by the steering wheel's x, so that the camera on the centre line is at the seat.
# The pack changes the game's code so that it reads these places from cells of the runtime's battery RAM (each instruction
# keeps its length: an immediate becomes an absolute address). The runtime fills the cells on each frame with the arcade's
# values, or with those of the chosen car moved by D (src/games/vr/gameplay.cpp). The cells:
COCKPIT_CELLS = 0x411E00            # the view table (4 rows: height and distance offsets, f32, and the camera mode: 48 bytes),
VIEW_CELLS = COCKPIT_CELLS          # then the four places of the dashboard (y and z, f32: 32 bytes), then the three
INTERIOR_CELLS = COCKPIT_CELLS + 48  # damaged cockpit records (12 bytes). (The rankings' battery RAM ends at 0x410d48.)
DAMAGED_CELLS = COCKPIT_CELLS + 80
# `add.w #FF15C6, R0`: the view table's address (the cells' address is the new immediate: the mode stays)
VIEW_SITE, VIEW_SITE_BYTES = 0xFF150F, bytes.fromhex("8420f4c615ff00")
# `mov.w #-4.89, R11`: the cockpit row's distance, which the game compares with the camera's to draw the cockpit object
SWITCH_SITE, SWITCH_SITE_BYTES = 0xFF0C74, bytes.fromhex("2d2bf4e17a9cc0")
# `mov.w #f32, [R24]`: the y and the z of the dashboard's backing, its panel, its needle and the steering wheel with the hands
INTERIOR_SITES = ((0xFF0E62, "2d80f49643cb3e78"), (0xFF0E6A, "2d80f4ec51783f78"), (0xFF0EA9, "2d80f4f2d2cd3e78"),
                  (0xFF0EB1, "2d80f48fc2753f78"), (0xFF0EFC, "2d80f4cdcccc3e78"), (0xFF0F04, "2d80f43333733f78"),
                  (0xFF0F49, "2d80f414aec73e78"), (0xFF0F51, "2d80f46666663f78"))
# `mov.w #record, R0`: the damaged F-1 cockpit bodies, which the game draws in place of the cockpit object after a crash
DAMAGED_SITES = ((0xFF0CEC, "2d20f470122e00"), (0xFF0CCE, "2d20f480122e00"), (0xFF0CDD, "2d20f490122e00"))
# `mov.w #800, R12`: the camera's pitch (2048 of a turn of 65536). The runtime turns D into the view table's offsets with it.
PITCH_SITE, PITCH_SITE_BYTES = 0xFF13DC, bytes.fromhex("2d2cf400080000")
ARCADE_VIEW_TABLE = 0xFF15C6        # the game's view table (VIEW_SITE): its row 1 is the cockpit view's


def ps2_steering_wheel(disc, car: int) -> tuple[float, float, float]:
    """The steering wheel's place of PS2 car `car` (0: the F-1) in the arcade car's frame (ps2.car.EYE)."""
    from vrtools.ps2 import car as ps2car
    p = ps2car.program_floats(disc.read(ps2car.EXECUTABLE), ps2car.EYE, ps2car.CARS * 4).reshape(ps2car.CARS, 4)[car]
    return (float(p[0]), float(p[1]), float(p[2]))     # (the program's frame is the arcade car's: ps2.car)


# The camera of a closed car (his report of 2026-12-03: the Prototype and the Coupe looked like open cars). The F-1's camera is
# 0.22 above and 0.28 behind its steering wheel. In a closed car that place is just under the top of the windshield, and the
# roof is not in the picture. CAMERA_MOVE[name] (up, back) moves the camera of such a car from there, and the arcade's steering
# wheel with it. CLOSED_CARS get a roof: the body's faces above the eye line, seen from inside in ROOF_RGB. His third report
# of that day: the sky showed above the Prototype's roof, and the roof had no pillars. The top of its canopy is dark like its
# glass, so the roof takes the dark faces too. The canopy has no frame between the windshield and the side windows: for
# PILLAR_CARS, a strip of PILLAR_WIDTH runs along each edge where the two meet and that reaches the eye line (the A-pillars).
# His report of 2026-12-04: the Prototype's roof came down to the horizon, too little view. Its eye was 0.08 up, at the
# height of the canopy's front edge. At the F-1's height the roof covers the top quarter of the picture, and the road shows.
CAMERA_MOVE = {"PROTOTYPE": (0.0, 0.30), "COUPE": (0.0, 0.25), "CLASSIC": (0.0, 0.20)}
CLOSED_CARS = ("PROTOTYPE", "COUPE", "CLASSIC")
ROOF_RGB = (0, 0, 0)                # (black: his word of 2026-12-03, the first grey looked out of place)
GLASS_MAX = 25                      # a body face whose colour channels are all at most this is glass (the windows are black)
PILLAR_CARS = ("PROTOTYPE",)
PILLAR_WIDTH = 0.06
SIDE_GLASS = 0.6                    # a glass face whose normal has an x part above this is a side window
# The dial (his report of 2026-12-03): the marks of a dial (the scale, the yellow and red arcs, the lights) are small faces in
# the plane of a larger face. The game sorts each face by its nearest corner, and the larger face covered them. Each such face
# moves toward the camera along the line of sight (the picture from the camera stays the same) until it sorts in front of the
# faces under it (DECAL_MARGIN). The needle's pivot goes on the line of sight to the dial's middle, NEEDLE_FRONT nearer.
DECAL_MARGIN = 0.002
NEEDLE_FRONT = 0.025


def a_pillars(body: list[WorldQuad], eye: np.ndarray) -> list[WorldQuad]:
    """A strip of PILLAR_WIDTH in ROOF_RGB on the side window along each edge that a side window shares with the windshield,
    for the edges in front of `eye` that reach its eye line (the line of the roof)."""
    def normal(q):
        p = np.array(q.p)
        n = np.cross(p[1] - p[0], p[2] - p[0])
        return n / max(float(np.linalg.norm(n)), 1e-12)

    def corners(q):
        return list(dict.fromkeys(tuple(round(float(v), 4) for v in p) for p in q.p))

    def edges(pts):
        return {frozenset((pts[i], pts[(i + 1) % len(pts)])) for i in range(len(pts))}

    glass = [q for q in body if max(q.rgb) <= GLASS_MAX]
    front = set().union(*(edges(corners(q)) for q in glass if abs(normal(q)[0]) <= SIDE_GLASS))
    out = []
    for q in glass:
        if abs(normal(q)[0]) <= SIDE_GLASS:
            continue
        pts = corners(q)
        middle = np.mean(np.array(pts), axis=0)
        for edge in sorted(edges(pts) & front, key=sorted):
            a, b = (np.array(p) for p in sorted(edge))
            if min(a[2], b[2]) < eye[2] or max(a[1], b[1]) < eye[1] - 0.05:
                continue
            d = b - a
            inward = (middle - a) - d * float((middle - a) @ d) / float(d @ d)
            inward *= PILLAR_WIDTH / float(np.linalg.norm(inward))
            out.append(WorldQuad(tuple(tuple(float(v) for v in p) for p in (a, b, b + inward, a + inward)), ROOF_RGB))
    return out


def cockpit_eye(rs: RomSet, move: tuple[float, float]) -> np.ndarray:
    """The camera of the cockpit view in the car's frame for a cockpit moved by `move` (y, z), and the view's direction."""
    from vrtools.arcade.cars.install import _camera, eye_of_row
    height, distance = struct.unpack_from("<2f", rs.boot, ARCADE_VIEW_TABLE - V60_BOOT + 12)
    eye = np.array(eye_of_row(rs, height, distance)) + [0.0, move[0], move[1]]
    _, _, c, s = _camera(rs)
    return eye, np.array([0.0, -s, c])


def lift_decals(quads: list[WorldQuad], eye: np.ndarray, view: np.ndarray) -> tuple[list[WorldQuad], int]:
    """`quads` with each face that lies on a larger face of another colour moved toward `eye` along the lines of sight, so that
    its nearest corner is nearer than those of the faces under it. Returns the faces and the count of moved faces."""
    pts = [np.array(q.p, dtype=float) for q in quads]
    def plane(p):
        n = np.cross(p[1] - p[0], p[2] - p[0])
        size = np.linalg.norm(n)
        return (n / size, size / 2) if size > 1e-12 else (None, 0.0)
    planes = [plane(p) for p in pts]
    def inside(x, p, n):
        for i in range(3):
            if np.dot(np.cross(p[(i + 1) % 3] - p[i], x - p[i]), n) < -1e-9:
                return False
        return True
    key = lambda p: float(((p - eye) @ view).min())
    out = list(pts)
    moved = set()
    for _ in range(3):                                              # (a mark on a mark: a few rounds)
        for a, pa in enumerate(out):
            na, area = planes[a]
            if na is None:
                continue
            under = []
            for b, pb in enumerate(pts):
                nb, area_b = planes[b]
                if b == a or nb is None or area_b <= area or quads[b].rgb == quads[a].rgb or abs(np.dot(na, nb)) < 0.995:
                    continue
                if np.abs((pts[a] - pb[0]) @ nb).max() > 0.002:
                    continue
                if any(inside(x, pb, nb) for x in list(pts[a]) + [pts[a].mean(axis=0)]):
                    under.append(b)
            if not under:
                continue
            want = min(key(out[b]) for b in under) - DECAL_MARGIN
            now = key(pa)
            if now > want > 0:
                out[a] = eye + (pa - eye) * (want / now)
                moved.add(a)
    faces = [WorldQuad(tuple(tuple(float(v) for v in p) for p in out[k]), q.rgb, q.one_sided, q.palette) for k, q in enumerate(quads)]
    return faces, len(moved)


def ps2_cockpit(disc, car: int, rs: RomSet, name: str = "") -> tuple[list[WorldQuad], float, float, float, float]:
    """The cockpit of PS2 car `car` (its name `name`): its driver's view model, moved along x so that its steering wheel is on
    the centre line, with the dial's marks lifted (lift_decals) and, for a closed
    car, the roof; the move of the camera and the arcade's steering wheel (y, z: the car's steering wheel place less the F-1's,
    and CAMERA_MOVE); the needle's pivot (y, z)."""
    from vrtools.ps2 import car as ps2car
    wheel, f1 = ps2_steering_wheel(disc, car), ps2_steering_wheel(disc, 0)
    up, back = CAMERA_MOVE.get(name, (0.0, 0.0))
    move = (wheel[1] - f1[1] + up, wheel[2] - f1[2] - back)
    eye, view = cockpit_eye(rs, move)
    side = lambda q, rgb=None: WorldQuad(tuple((p[0] - wheel[0], p[1], p[2]) for p in q.p), rgb or q.rgb)
    quads = [side(q) for q in ps2_car_quads(disc, car, f"car{car:02d}_Dr.bin")]
    quads, _ = lift_decals(quads, eye, view)
    if name in CLOSED_CARS:
        body = ps2_car_quads(disc, car)
        quads += [side(q, ROOF_RGB) for q in body if min(p[1] for p in q.p) >= eye[1] - 0.05]
        if name in PILLAR_CARS:
            quads += [side(q) for q in a_pillars(body, eye)]
    look = ps2car.program_floats(disc.read(ps2car.EXECUTABLE), ps2car.LOOK, ps2car.CARS * 4).reshape(ps2car.CARS, 4)[car]
    middle = np.array([0.0, wheel[1], float(look[2])])             # the dial's middle: the steering wheel's y, LOOK's z
    pivot = eye + (middle - eye) * (1 - NEEDLE_FRONT / float((middle - eye) @ view))
    return quads, move[0], move[1], float(pivot[1]), float(pivot[2])


def clock_skip(name: str) -> int:
    """The share of the race clock's steps that car `name` skips, in 1/256: 0 for a car as fast as CLOCK_FULL of the arcade
    car, 128 (a clock at half speed) for a car with half of that top speed."""
    top_speed = HANDLING[name][0] if name in HANDLING else 1.0
    return round(256 * (1 - min(1.0, top_speed / CLOCK_FULL)))


def arcade_tables(rs: RomSet) -> dict[str, tuple]:
    return {name: struct.unpack_from(f"<{n}{kind}", rs.boot, at - V60_BOOT) for name, at, n, kind in ARCADE_TABLES}


def handling_tables(rs: RomSet, top_speed: float, force: float, ratios) -> bytes:
    """The six tables (ARCADE_TABLES' order and sizes) of a car with `top_speed` and engine `force` against the arcade car's
    (1.0: the same) and the gear `ratios` (the first gear first; None: the arcade's seven). The top gear reaches `top_speed`
    times the arcade car's speed at the same engine speed, a gear's factor follows its ratio, and the automatic gearbox
    shifts at the arcade's engine speeds. A car with fewer than seven gears has its top gear in the gears above it."""
    a = arcade_tables(rs)
    rel = [g / a["gear"][6] for g in a["gear"]] if ratios is None else [r / ratios[-1] for r in ratios]
    n = len(rel)
    top = a["gear"][6] / top_speed
    gear = [top * r for r in rel] + [top] * (7 - n)
    up = [SHIFT_UP_AT] * (n - 1) + [NEVER] * (8 - n)
    factor = [gear[g + 1] / gear[g] for g in range(6)] + [1.0]
    down = [a["shift down"][0]] + [int(SHIFT_UP_AT * gear[g] / gear[g - 1] * (2 * g + 1) / (2 * g + 2)) for g in range(1, 7)]
    torque = [[v * force for v in a[name]] for name in ("torque", "torque manual")]
    return (struct.pack("<144f", *torque[0]) + struct.pack("<144f", *torque[1]) + struct.pack("<7f", *gear)
            + struct.pack("<7i", *down) + struct.pack("<7i", *up[:7]) + struct.pack("<7f", *factor))


def handling_offsets() -> list[int]:
    """Each table's offset in a car's handling tables, in ARCADE_TABLES' order."""
    out, at = [], 0
    for _, _, n, _ in ARCADE_TABLES:
        out.append(at)
        at += 4 * n
    return out


def patch_handling_sites(rs: RomSet) -> None:
    """Each of HANDLING_SITES reads its table's address from its cell (in place). PatchError when a site is not the arcade's."""
    boot = bytearray(rs.boot)
    cells = {name: HANDLING_CELLS + 4 * k for k, (name, _, _, _) in enumerate(ARCADE_TABLES)}
    tables = {name: at for name, at, _, _ in ARCADE_TABLES}
    for site, name in HANDLING_SITES:
        off = site - V60_BOOT
        want = b"\xf2" + struct.pack("<i", tables[name] - site)        # the displacement counts from the instruction's start
        k = bytes(boot[off:off + 9]).find(want)
        if k < 2:
            raise PatchError(f"the handling site at {site:#x} does not read the {name} table as the arcade's code does")
        boot[off + k:off + k + 5] = b"\xfb" + struct.pack("<I", cells[name])
    object.__setattr__(rs, "boot", bytes(boot))
RIVAL_ROW = 0x2E0BF0                # the arcade's row for another driver's car: the body at the middle distance (75 quads), a
                                    # record of three large quads, the body far away (42 quads), then the next colour's three
COCKPIT_FRONT, COCKPIT_TOP = -0.2, 0.55    # the cockpit object: the body's faces in front of this z and below this y
WHEEL_SITE = 0xFF10F1               # movea.w FD3856[PC], R10: the wheel places' table for the player's car (7 bytes)
WHEEL_SITE_BYTES = bytes.fromhex("442af26527feff")
WHEEL_TABLE = 0xFD3856              # the arcade's: four places of three floats
WHEEL_CELL = 0x411FF0               # in the runtime's battery RAM (ranking.EXTRA_RAM's region): the table's address, set by the
                                    # runtime on each frame; 0xffffffff (never written) or 0: the arcade's own table
# The wheel sizes (docs/ROADMAP.md, M7). The arcade's wheel objects have the F-1's sizes: (radius, width) of a front and of a
# rear wheel, the rear one with the factor 1.2 that the game's code gives its width. A wheel object starts at its place and
# extends to the car's outer side. A car's table has, after its four places, four scales (x, y, z) for the same wheels: the
# pack points each call of the game's object routine in the wheel code (WHEEL_DRAW_SITES) at a routine, which
# writes the wheel's scale to the TGP before the object when the table is a car's own.
ARCADE_WHEELS = ((0.27, 0.30), (0.324, 0.43))
WHEEL_DRAW = 0xFF84A2               # the game's routine: draw the object record in R0
WHEEL_DRAW_SITES = (0xFF1165, 0xFF11AC, 0xFF1208, 0xFF1264, 0xFF12B8, 0xFF1310, 0xFF135D, 0xFF13AA)   # jsr WHEEL_DRAW[PC]
TGP_SCALE = 0x09800000              # the TGP's scale command: three floats follow (the game's own, for the rear wheels)
PLAYER_ROW = 0x2E0BC0               # the arcade player's row of object records
# The shadow of a car (GitHub issue 4, item 1). The game draws the F-1's shadow (12A822: the outline of the F-1 with its wheels
# seen from above) under each car. After each wheel table the pack writes the outline of its car with its wheels: the magic
# word, the lowest and the highest z, and the half width of each eighth of the car's length, from back to front. The runtime
# moves each corner of the F-1's shadow onto that outline (src/games/vr/gameplay.cpp, car_shadow).
SHADOW_MAGIC = 0x57444853           # "SHDW"
SHADOW_WIDTHS = 8
ROW_RECORDS = 6
COCKPIT_ROW = 0x2E9630              # the third model pointer of each car of the arcade's table: the cockpit camera's nose
PS2_CARS = ((1, "F-1 70'S"), (2, "PROTOTYPE"), (3, "COUPE"), (4, "CLASSIC"))      # (the disc's car number, the name)
MAX_RECORDS = 4000


def shadow_outline(quads, places, sizes) -> tuple[float, float, list[float]]:
    """The outline of a car seen from above, with its wheels: the lowest and the highest z, and SHADOW_WIDTHS half widths
    from back to front (the largest |x| in each eighth of the length). `places` and `sizes` are the car's wheel table: a
    wheel goes from its place to the car's outer side by its width, and its radius to the front and to the back."""
    points = []
    for q in quads:                                          # points along each edge: a large face has no corner in the middle
        c = np.array(q.p, dtype=float)
        for a, b in zip(c, np.roll(c, -1, axis=0)):
            points.extend(a + (b - a) * f for f in np.linspace(0.0, 1.0, 8, endpoint=False))
    xz = np.array(points)[:, [0, 2]]
    wheels = [(p[2] - radius, p[2] + radius, abs(p[0]) + width)
              for p, (radius, width) in zip(places, (sizes[0],) * 2 + (sizes[1],) * 2)]
    low = float(min(xz[:, 1].min(), min(w[0] for w in wheels)))
    high = float(max(xz[:, 1].max(), max(w[1] for w in wheels)))
    edges = np.linspace(low, high, SHADOW_WIDTHS + 1)
    halves = []
    for a, b in zip(edges, edges[1:]):
        inside = np.abs(xz[(xz[:, 1] >= a) & (xz[:, 1] <= b), 0])
        half = float(inside.max()) if len(inside) else 0.0
        halves.append(max([half] + [outer for back, front, outer in wheels if back <= b and front >= a]))
    for i, half in enumerate(halves):                        # (an eighth with no point: the larger of its neighbours)
        if half == 0.0:
            halves[i] = max(halves[max(i - 1, 0)], halves[min(i + 1, len(halves) - 1)])
    return low, high, halves


def _car_files(disc, car: int) -> dict[str, bytes]:
    from vrtools.ps2 import pac
    files = {}
    for archive in (f"CAR{car:02d}", f"DIVCAR{car:02d}"):
        files.update(pac.read_pac(disc.read(f"DATA/CAR/{archive}.PAC")))
    return files


def ps2_wheel_sizes(disc, car: int) -> tuple[tuple[float, float], tuple[float, float]]:
    """The (radius, width) of a front and of a rear wheel of PS2 car `car`, from its wheel models."""
    from vrtools.ps2 import model
    files = _car_files(disc, car)
    out = []
    for part in ("fl", "rl"):
        pts = np.concatenate([m.positions for m in model.meshes(files[f"car{car:02d}_{part}.bin"])])
        out.append((float(np.abs(pts[:, 1]).max()), float(pts[:, 0].max() - pts[:, 0].min())))
    return out[0], out[1]


def ps2_wheel_places(disc, car: int) -> tuple[tuple[float, float, float], ...]:
    """The four wheel places of PS2 car `car` in the arcade car's frame and the arcade table's order: where the full model
    touches the ground on each side, front and rear (the inner end of that line, at the height of the wheel's radius)."""
    from vrtools.ps2 import model
    pts = np.concatenate([m.positions for m in model.meshes(_car_files(disc, car)[f"lodb{car:02d}.bin"])]) * [-1.0, -1.0, -1.0]
    low = pts[pts[:, 1] < 0.02]
    out = []
    sizes = ps2_wheel_sizes(disc, car)
    for front, height in ((True, sizes[0][0]), (False, sizes[1][0])):          # (the axle is at the wheel's radius)
        for side in (-1.0, 1.0):
            s = low[(np.sign(low[:, 0]) == side) & ((low[:, 2] > 0) == front)]
            if len(s) < 2:
                raise PatchError(f"PS2 car {car}: no ground contact found for a wheel ({'front' if front else 'rear'}, side {side:+.0f})")
            # (the arcade's table has the wheel's inner edge: the F-1's contact lines start at 0.74 and 0.68, its table's values)
            out.append((side * float(np.abs(s[:, 0]).min()), height, float((s[:, 2].min() + s[:, 2].max()) / 2)))
    return tuple(out)


def ps2_car_quads(disc, car: int, name: str | None = None) -> list[WorldQuad]:
    """The body model of PS2 car `car` (0 to 4; `name`: another model of its archives) as coloured faces in the arcade car's
    frame: x, y and z mirrored (the models have their left at +x, y down and the front at -z; the arcade car has its left at
    -x, y up and the front at +z; the units are the same). Before 2026-12-03 x was kept, and each PS2 car was a mirror image of
    itself: his report of that day, the red line of the cockpit's dial was on the wrong side."""
    from vrtools.ps2 import course as ps2course, model, picture
    files = _car_files(disc, car)
    data = files[name or f"car{car:02d}.bin"]
    names = model.texture_names(data)
    atlas = None
    if names and names[0] in files:
        raw = files[names[0]]
        for width, bpp in ((64, 8), (32, 8), (32, 4), (16, 4)):       # the swatch textures: 64 x 32 or 32 x 32 with 256 colours,
            try:                                                      # 32 x 32 with 16
                atlas = picture.decode(raw, width, bpp)
                break
            except picture.PictureError:
                continue
    quads = []
    for m in model.meshes(data):
        tri = m.positions.reshape(-1, 3, 3)
        if atlas is not None:
            rgb = ps2course.swatch_colours(m, atlas, shade=True)
        else:
            rgb = np.clip(m.colours[:, :3].reshape(-1, 3, 3).mean(axis=1) * 2, 0, 255).astype(np.uint8)
        for t, c in zip(tri, rgb):                            # (x mirrored as well, so the corners go the other way round)
            a, b, cc = [(float(-p[0]), float(-p[1]), float(-p[2])) for p in t]
            quads.append(WorldQuad((a, cc, b, b), tuple(int(v) for v in c)))
    if not quads:
        raise PatchError(f"PS2 car {car}: its model {name or f'car{car:02d}.bin'} has no faces")
    return quads


# The Saturn version's cars (docs/ROADMAP.md, M7 step 7). A car file of VRSRCDIR/CARS0000 starts with a table of pointers into the
# Saturn's RAM, where the file is loaded at SATURN_CAR_BASE: 16 wheel meshes (four wheels, four levels of detail each), then
# four body meshes (the levels of detail), then pictures. A mesh is as a course file's (`saturn.course._decode_mesh`): a face
# has its own RGB555 colour. The program file VRSRCDIR/VRCODELO has the wheel places of the six cars at SATURN_WHEELS: for
# each car the two rear wheels, then the two front ones (x, y, z as 16.16 fixed point). The front of a Saturn car is at +z, as
# the arcade car's: a first version took it at -z, and each car showed its front to the chase camera.
SATURN_CAR_BASE = 0x06078400
SATURN_BODY_POINTER = 16
SATURN_WHEELS = 0x18EF0
SATURN_SCALE = 11.7                 # arcade units for a Saturn unit, as the courses' (convert.geometry.SCALE)
# (the file, its row in SATURN_WHEELS, the name). The Saturn's Formula 1 is the arcade car again and is left out.
SATURN_CARS = (("GOCART00", 2, "GO KART"), ("FORM160A", 1, "F-160"), ("COUPE000", 3, "SATURN COUPE"), ("GTP00000", 4, "GTP"))
ARCADE_AXLES = (1.40, -1.47)        # the arcade car's front and rear wheel places along z (WHEEL_TABLE)


def _saturn_shift(disc, row: int) -> tuple[float, list[tuple[float, float, float]]]:
    """For the Saturn car of wheel table row `row`: the shift along z that puts the middle of its two axles where the
    arcade car has its own, and its four wheel places in the Saturn's frame, scaled."""
    data = disc.read("VRSRCDIR/VRCODELO")
    raw = struct.unpack_from(">12i", data, SATURN_WHEELS + 48 * row)
    places = [tuple(v / 65536 * SATURN_SCALE for v in raw[3 * k:3 * k + 3]) for k in range(4)]
    middle = (places[0][2] + places[2][2]) / 2
    return sum(ARCADE_AXLES) / 2 - middle, places


def _saturn_wheel_boxes(disc, file: str) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """For the front left and the rear left wheel of a Saturn car, from its most detailed wheel meshes: the radius, the
    width, and how far the wheel extends from its place to the car's middle."""
    from vrtools.saturn.course import _decode_mesh
    data = disc.read(f"VRSRCDIR/CARS0000/{file}")
    out = []
    for wheel in (0, 2):
        pointer = struct.unpack_from(">I", data, 4 * (4 * wheel))[0]
        v = np.array(_decode_mesh(data, 4 * wheel, pointer - SATURN_CAR_BASE, len(data)).vertices) * SATURN_SCALE
        out.append((float(np.abs(v[:, 1]).max()), float(v[:, 0].max() - v[:, 0].min()), float(v[:, 0].max())))
    return out[0], out[1]


def saturn_wheel_sizes(disc, file: str) -> tuple[tuple[float, float], tuple[float, float]]:
    """The (radius, width) of a front and of a rear wheel of a Saturn car."""
    front, rear = _saturn_wheel_boxes(disc, file)
    return front[:2], rear[:2]


def saturn_wheel_places(disc, file: str, row: int) -> tuple[tuple[float, float, float], ...]:
    """The four wheel places of a Saturn car in the arcade car's frame and the arcade table's order: the inner side of each
    wheel (the left wheels are at -x, so a left wheel's mesh reaches the car's middle at its largest x), at the height of the
    wheel's radius."""
    shift, places = _saturn_shift(disc, row)
    rear, front = places[0], places[2]
    fbox, rbox = _saturn_wheel_boxes(disc, file)
    fx, rx = abs(front[0]) - fbox[2], abs(rear[0]) - rbox[2]
    return ((-fx, fbox[0], front[2] + shift), (fx, fbox[0], front[2] + shift),
            (-rx, rbox[0], rear[2] + shift), (rx, rbox[0], rear[2] + shift))


# The Saturn cars with an open frame: their body is made of single plates, not of a closed shell (GitHub issue 4).
SATURN_OPEN_FRAME = ("Saturn GOCART00",)


def open_edge_faces(quads: list[WorldQuad]) -> set[int]:
    """The faces (by index) with an edge that no other face shares: single plates, as a GO KART's bumper and seat back.
    vr-complete, GitHub issue 4: the Saturn draws such a plate from both sides, so the GO KART of the directory draws it
    from both sides too. Drawn from one side only, the bumper and the seat of an opponent's GO KART were gone from behind,
    and the road showed through the car. The faces of a closed part share each edge, and they stay one-sided (report 4).
    Only for the cars in SATURN_OPEN_FRAME: the closed cars (the GTP, the Coupe) have open edges too, and a dark plate of
    theirs drawn from both sides covers the body in the per-face sort, the fault of report 4."""
    key = lambda p: (round(p[0], 3), round(p[1], 3), round(p[2], 3))
    def edges(q):
        ids = list(dict.fromkeys(key(p) for p in q.p))
        return [frozenset((ids[i], ids[(i + 1) % len(ids)])) for i in range(len(ids))] if len(ids) > 2 else []
    count: dict = {}
    for q in quads:
        for e in edges(q):
            count[e] = count.get(e, 0) + 1
    return {n for n, q in enumerate(quads) if any(count[e] == 1 for e in edges(q))}


def saturn_car_quads(disc, file: str, row: int) -> list[WorldQuad]:
    """The body of a Saturn car (its most detailed mesh) as coloured faces in the arcade car's frame."""
    from vrtools.convert.geometry import rgb555
    from vrtools.saturn.course import _decode_mesh
    data = disc.read(f"VRSRCDIR/CARS0000/{file}")
    pointer = struct.unpack_from(">I", data, 4 * SATURN_BODY_POINTER)[0]
    if not SATURN_CAR_BASE <= pointer < SATURN_CAR_BASE + len(data):
        raise PatchError(f"Saturn car {file}: its body pointer {pointer:#x} is not in the file")
    mesh = _decode_mesh(data, SATURN_BODY_POINTER, pointer - SATURN_CAR_BASE, len(data))
    shift, _ = _saturn_shift(disc, row)
    at = lambda v: (v[0] * SATURN_SCALE, v[1] * SATURN_SCALE, v[2] * SATURN_SCALE + shift)
    return [WorldQuad(tuple(at(mesh.vertices[i]) for i in f.vertex_ids), rgb555(f.colour)) for f in mesh.faces]


def saturn_rival_quads(disc, file: str, row: int, lod: int) -> list[WorldQuad]:
    """A Saturn car for another driver: its body at level of detail `lod` (1 to 3) with its four wheels at that level, each
    at its place of the Saturn wheel table. The wheels are part of the object and do not turn."""
    from vrtools.convert.geometry import rgb555
    from vrtools.saturn.course import _decode_mesh
    data = disc.read(f"VRSRCDIR/CARS0000/{file}")
    shift, places = _saturn_shift(disc, row)
    at = lambda v, o=(0.0, 0.0, 0.0): (v[0] * SATURN_SCALE + o[0], v[1] * SATURN_SCALE + o[1], v[2] * SATURN_SCALE + o[2] + shift)

    def faces(index: int, offset=(0.0, 0.0, 0.0)) -> list[WorldQuad]:
        pointer = struct.unpack_from(">I", data, 4 * index)[0]
        mesh = _decode_mesh(data, index, pointer - SATURN_CAR_BASE, len(data))
        return [WorldQuad(tuple(at(mesh.vertices[i], offset) for i in f.vertex_ids), rgb555(f.colour)) for f in mesh.faces]
    quads = faces(SATURN_BODY_POINTER + lod)
    # the file's wheels: front left, front right, rear left, rear right; the table's places: the rear pair, then the front pair
    for wheel, place in ((0, places[2]), (1, places[3]), (2, places[0]), (3, places[1])):
        quads += faces(4 * wheel + lod, place)
    return quads


def decode_directory(rs: RomSet) -> list[dict]:
    """The cars of the set's directory (empty when it has none): name, pointers (five), row."""
    off = CAR_DIRECTORY - V60_PROGRAM
    if len(rs.program) < off + 16 or rs.program[off:off + 8] != MAGIC:
        return []
    count, entry_bytes = struct.unpack_from("<II", rs.program, off + 8)
    out = []
    for k in range(count):
        at = off + 16 + (entry_bytes or OLD_ENTRY_BYTES) * k
        name = rs.program[at:at + 16].split(b"\0")[0].decode("ascii")
        ptrs = struct.unpack_from("<5I", rs.program, at + 16)
        row, wheels = struct.unpack_from("<2I", rs.program, at + 36)
        out.append({"name": name, "pointers": ptrs, "row": row, "wheels": wheels, "rival": struct.unpack_from("<5I", rs.program, at + 44),
                    "handling": struct.unpack_from("<I", rs.program, at + 64)[0]})
    return out


# The cars of the 32X version in the directory: (the reader's key, the name, where from). The 32X Formula is the arcade
# car again and is left out. The PS2 disc has a Prototype too: the 32X one keeps its own name.
DELUXE_CARS = (("STOCK", "STOCK", "32X Stock car"), ("PROTOTYPE", "PROTOTYPE 32X", "32X Prototype"))


def deluxe_car(deluxe: bytes, key: str, name: str, origin: str):
    """A car of the 32X version (`deluxe`: the ROM's bytes, `deluxe32x.load`) as a source for install_cars: its faces with
    no wheels, its wheel places and sizes, and its faces with the wheels for another driver. The car moves along z so
    that the middle of its two axles is where the arcade car has its own."""
    from vrtools import deluxe32x
    stock = deluxe32x.car(deluxe, key)
    front, rear = stock.wheels[0], stock.wheels[2]
    shift = sum(ARCADE_AXLES) / 2 - (front.z + rear.z) / 2
    moved = lambda quads: [WorldQuad(tuple((p[0], p[1], p[2] + shift) for p in q.p), q.rgb) for q in quads]
    places = tuple((-w.inner if w.left else w.inner, w.radius, w.z + shift) for w in stock.wheels)
    sizes = ((front.radius, front.width), (rear.radius, rear.width))
    cockpit, own = deluxe32x.cockpit(deluxe, key), None
    if cockpit is not None and name in DELUXE_EYES:
        y, z = DELUXE_EYES[name]
        own = lambda: (moved(cockpit), y - ARCADE_EYE[0], z + shift - ARCADE_EYE[1])
    return (name, origin, (lambda: moved(stock.body)), (lambda: (places, sizes)), (lambda: (moved(stock.whole), None)), own)


# The cockpits of the Saturn and the 32X cars (docs/STUDY-COCKPITS.md, part 2). D has the meaning of part 1: the move of the
# camera, of the arcade's steering wheel with the hands and of the needle from the F-1's places (y and z). Here it is the car's
# eye less the arcade's, so the arcade's steering wheel and hands keep their F-1 place against the driver's eye.
# - A Saturn car file has its own cockpit model (pointer SATURN_COCKPIT: the hood and the dashboard with dials, as the driver
#   sees them), and the Saturn program has the eye (SATURN_EYES) and the steering wheel place (SATURN_STEERING_WHEELS) of
#   each car, rows as SATURN_WHEELS. The steering wheel of the Coupe and of the GTP is to one side: the builder moves the
#   model by that x, as for the PS2 Coupe, so that the camera on the centre line is at the seat.
# - The 32X ROM has a cockpit model for each car (deluxe32x.COCKPITS, found 2026-12-04 after his pictures of the 32X game):
#   the hood, the dashboard and the front of the roof. The eye (DELUXE_EYES) makes the picture of the arcade camera look as
#   his pictures of the 32X cockpit views. Part 2 first made a cockpit from the body: the hood, the roof and the pillars, and a
#   dark dashboard panel (deluxe_cockpit, DELUXE_SEATS). It stays for a ROM with no cockpit model at the Japan ROM's place.
# - A closed car gets the roof and the pillars of its body in black, as seen from inside (roof_from_body: black, as the
#   project owner said for the PS2 roofs). The glass of a body is a dark face: it is not used, so the driver sees through it.
#   The camera of a closed Saturn car moves back by SATURN_CAMERA_BACK (with the arcade's steering wheel), as for the closed
#   PS2 cars: at the Saturn's own eye the roof is above the picture. His request of 2026-12-03: a roof for these two cars.
ARCADE_STEERING_WHEEL = struct.unpack("<2f", bytes.fromhex(INTERIOR_SITES[6][1])[3:7] + bytes.fromhex(INTERIOR_SITES[7][1])[3:7])
ARCADE_EYE = (0.6106, 0.6210)       # the eye of the arcade's cockpit view (y, z): cars/install.py, eye_of_row, of the view table
SATURN_COCKPIT = 74                 # the car file's pointer to its cockpit model (75 is its steering wheel with the hands)
SATURN_EYES = 0x1D454               # VRCODELO: x, y, z (16.16) for each row of SATURN_WHEELS: the eye of the cockpit view
SATURN_STEERING_WHEELS = 0x1D7D8    # VRCODELO: the same for the steering wheel (75) of the cockpit view
SATURN_CAMERA_BACK = {"SATURN COUPE": 0.30, "GTP": 0.25}    # the closed Saturn cars
# The Saturn bodies have no pillar faces: the windscreen glass goes on into the side glass. A pillar is a black strip
# along the edge between them, on each side. Each car: the points of the strip on the right side (x > 0), from the top
# down, and the move from its inner edge to its outer edge. The points are corners of the body (saturn_car_quads): the
# builder takes the nearest corner of the body for each one (pillar_strips), because a strip 0.004 off the roof showed a
# line of sky beside the eye. The GTP's strip starts at the back of its roof, along the edge of the roof and the side
# glass (the roof rail): one strip from the roof to the hood has no gap at the top of the pillar (his reports of
# 2026-12-03: sky between the roof and the pillar).
PILLAR_SNAP = 0.03                  # a pillar point is at most this far from its corner of the body
SATURN_PILLARS = {"SATURN COUPE": (((0.44, 1.23, -0.01), (0.58, 0.86, 0.56)), (PILLAR_WIDTH, 0.0, 0.0)),
                  "GTP": (((0.14, 0.94, 0.03), (0.14, 0.98, 0.50), (0.14, 0.86, 0.90), (0.25, 0.51, 1.23)),
                          (PILLAR_WIDTH, -0.05, 0.0))}
# The open Saturn cars that get the front wheels of the Saturn's cockpit view (the models 76 and 77, at the place of the
# table SATURN_COCKPIT_WHEELS). The Go Kart's own wheels are beside the driver, out of the picture, but the Saturn draws
# the two models 0.46 farther to the front, where the driver sees them (his question of 2026-12-03). The F-160's models
# are at its own wheels, which the program shows.
SATURN_COCKPIT_WHEELS = 0x1D820     # VRCODELO: x, y, z (16.16) of the left front wheel of the cockpit view, for each row
SATURN_WHEEL_MODELS = {"GO KART": (76, 77)}     # the models at the left (x < 0) and at the right
# The canopy of the GTP is narrow (0.28 wide at its roof): its camera stays on the centre line, as the Saturn's own, and its
# model does not move to the side. (At the seat, 0.13 to the right, the camera was at the edge of the canopy: his report.)
SATURN_ON_CENTRE = ("GTP",)
# His report of 2026-12-04: the GTP showed the road at the bottom of its cockpit. Its cockpit model has no floor between
# the side pods and the dashboard. For these cars a dark wall stands across the car, FOOTWELL_AHEAD in front of the eye, from
# FOOTWELL_LOW up to FOOTWELL_TOP below the eye. All faces of the cockpit are nearer, so they draw over it.
SATURN_FOOTWELL = ("GTP",)
FOOTWELL_AHEAD, FOOTWELL_LOW, FOOTWELL_TOP = 0.85, 0.05, 0.45
ROOF_LINE = 0.05                    # a roof face has each corner above the eye less this (the PS2 roofs' rule)
GLASS = 100                         # a body face whose largest colour channel is below this is glass (the cars' windows)
DASHBOARD_RGB = (26, 26, 30)
# The 32X cars: the eye (y, z) and the foot of the windscreen at the middle (y, z), in the arcade
# car's frame after deluxe_car's shift. From the body (the study): the Stock car's roof is 1.03 high from z -0.8 to 0.1, its
# windscreen goes down to 0.67 at z 0.74. The Prototype's canopy is 0.86 high from z -0.2 to 0.2, its windscreen goes down
# to 0.57 at z 1.10. The eyes are high and near the windscreen, so that the hood and the dashboard are low in the picture
# (his request of 2026-12-03: more road). Each 0.1 to the front or up shows more road. Above these eyes the roof comes
# down into the picture: the Prototype's canopy is 0.84 high at its eye.
DASHBOARD_TOP = 0.10               # the top of the 32X dashboard panel above the arcade steering wheel (moved by D)
# The panel goes this far to each side of the eye. His report of 2026-12-04: in a 16:9 picture the road showed beside the
# Prototype's panel (0.45 to each side). At 1.5 the panel fills the picture's width for any screen shape.
DASHBOARD_HALF = 1.5
# The Prototype's canopy roof has no pillar faces: a strip as the Saturn cars' (SATURN_PILLARS), from the back of the roof
# along its edge and then down the edge of the windscreen and the front side glass (his requests of 2026-12-03). The
# Stock car's body has its own pillar faces.
DELUXE_PILLARS = {"PROTOTYPE 32X": (((0.28, 0.87, -0.14), (0.29, 0.82, 0.61), (0.24, 0.57, 1.10)), (0.05, -0.04, 0.0))}
DELUXE_SEATS = {"STOCK": ((0.96, -0.40), (0.67, 0.74)), "PROTOTYPE 32X": ((0.78, 0.25), (0.57, 1.10))}
# The Stock car is 1.4 wide at its windscreen: from the centre line its pillars are at the corners of the picture or out of
# it (his report of 2026-12-03: no pillar at all). So its seat is at the left, as in a stock car, and its cockpit moves to
# the right by this (as the Saturn Coupe's by its steering wheel). The left pillar then goes from the roof to the hood in
# the picture. The ROM gives no seat place: the value is a choice.
DELUXE_SEAT_X = {"STOCK": -0.30}
# The eye (y, z) in the cockpit model of the ROM, in the car's frame before deluxe_car's move along z. Chosen so that the
# arcade camera's picture matches his pictures of the 32X game: below the black band of the HUD, the Stock car's roof shows
# as a dark band (at 0.90 the band was under the HUD) and its hood is at the middle; the Prototype shows no roof, the grey dashboard and the edges of its hood. Both are on the centre line, as the
# 32X camera (its steering wheel is at the right, but the arcade's steering wheel and hands stay in the middle).
DELUXE_EYES = {"STOCK": (0.95, 0.0), "PROTOTYPE 32X": (0.70, 0.60)}


def roof_from_body(quads: list[WorldQuad], eye_y: float, eye_z: float) -> list[WorldQuad]:
    """The roof and the pillars of a closed body as the driver at (0, eye_y, eye_z) sees them, in black: the faces in front
    of the driver that are not glass and are above the eye line or cross it."""
    return [WorldQuad(q.p, ROOF_RGB) for q in quads
            if max(p[2] for p in q.p) > eye_z and max(q.rgb) >= GLASS
            and (min(p[1] for p in q.p) >= eye_y - ROOF_LINE or max(p[1] for p in q.p) > eye_y)]


def saturn_cockpit(disc, file: str, row: int) -> tuple[list[WorldQuad], float, float]:
    """The cockpit of a Saturn car: its cockpit model, and for a closed car the roof of its body and the pillars, moved along
    x so that its steering wheel is on the centre line (not a car of SATURN_ON_CENTRE), and D (y, z)."""
    from vrtools.convert.geometry import rgb555
    from vrtools.saturn.course import _decode_mesh
    data = disc.read(f"VRSRCDIR/CARS0000/{file}")
    shift, _ = _saturn_shift(disc, row)
    program = disc.read("VRSRCDIR/VRCODELO")
    place = lambda table: [v / 65536 * SATURN_SCALE for v in struct.unpack_from(">3i", program, table + 12 * row)]
    name = next(n for f, _, n in SATURN_CARS if f == file)
    wx, (_, ey, ez) = (0.0 if name in SATURN_ON_CENTRE else place(SATURN_STEERING_WHEELS)[0]), place(SATURN_EYES)
    pointer = struct.unpack_from(">I", data, 4 * SATURN_COCKPIT)[0]
    if not SATURN_CAR_BASE <= pointer < SATURN_CAR_BASE + len(data):
        raise PatchError(f"Saturn car {file}: its cockpit pointer {pointer:#x} is not in the file")
    mesh = _decode_mesh(data, SATURN_COCKPIT, pointer - SATURN_CAR_BASE, len(data))
    at = lambda v: (v[0] * SATURN_SCALE - wx, v[1] * SATURN_SCALE, v[2] * SATURN_SCALE + shift)
    quads = [WorldQuad(tuple(at(mesh.vertices[i]) for i in f.vertex_ids), rgb555(f.colour)) for f in mesh.faces]
    dy, dz = ey - ARCADE_EYE[0], ez + shift - ARCADE_EYE[1] - SATURN_CAMERA_BACK.get(name, 0.0)
    if name in SATURN_CAMERA_BACK:
        body = [WorldQuad(tuple((p[0] - wx, p[1], p[2]) for p in q.p), q.rgb) for q in saturn_car_quads(disc, file, row)]
        quads += roof_from_body(body, ARCADE_EYE[0] + dy, ARCADE_EYE[1] + dz)
        quads += pillar_strips(SATURN_PILLARS[name], body, wx)
    if name in SATURN_FOOTWELL:
        y, z = ARCADE_EYE[0] + dy, ARCADE_EYE[1] + dz + FOOTWELL_AHEAD
        h = DASHBOARD_HALF
        quads.append(WorldQuad(((-h, y - FOOTWELL_TOP, z), (h, y - FOOTWELL_TOP, z), (h, FOOTWELL_LOW, z), (-h, FOOTWELL_LOW, z)),
                               DASHBOARD_RGB))
    if name in SATURN_WHEEL_MODELS:
        x, y, z = place(SATURN_COCKPIT_WHEELS)
        for side, model in zip((1.0, -1.0), SATURN_WHEEL_MODELS[name]):
            wheel = _decode_mesh(data, model, struct.unpack_from(">I", data, 4 * model)[0] - SATURN_CAR_BASE, len(data))
            quads += [WorldQuad(tuple((v[0] * SATURN_SCALE + side * x - wx, v[1] * SATURN_SCALE + y, v[2] * SATURN_SCALE + z + shift)
                                      for v in (wheel.vertices[i] for i in f.vertex_ids)), rgb555(f.colour)) for f in wheel.faces]
    return quads, dy, dz


def pillar_strips(strip, body: list[WorldQuad], wx: float = 0.0) -> list[WorldQuad]:
    """The black pillar strip of `strip` (an entry of SATURN_PILLARS) on the two sides of `body`, whose faces are moved
    by -wx along x. Each point of the strip goes to the nearest corner of the body."""
    points, (ox, oy, oz) = strip
    corners = {p for q in body for p in q.p}
    quads = []
    for side in (1.0, -1.0):
        line = []
        for x, y, z in points:
            want = (side * x - wx, y, z)
            corner = min(corners, key=lambda p: sum((a - b) ** 2 for a, b in zip(p, want)))
            if sum((a - b) ** 2 for a, b in zip(corner, want)) > PILLAR_SNAP ** 2:
                raise PatchError(f"pillar point {want}: no corner of the body within {PILLAR_SNAP}")
            line.append(corner)
        out = lambda p: (p[0] + side * ox, p[1] + oy, p[2] + oz)
        quads += [WorldQuad((a, b, out(b), out(a)), ROOF_RGB) for a, b in zip(line, line[1:])]
    return quads


def deluxe_cockpit(body: list[WorldQuad], name: str) -> tuple[list[WorldQuad], float, float]:
    """The cockpit of a 32X car from its `body` (deluxe_car's faces): the hood in front of the dashboard, the roof and the
    pillars, and a dark dashboard panel in front of the steering wheel, from its back face to the foot of the windscreen,
    all moved along x so that the seat of DELUXE_SEAT_X is on the centre line. And D (y, z): the eye of DELUXE_SEATS less
    the arcade's."""
    (eye_y, eye_z), (foot_y, foot_z) = DELUXE_SEATS[name]
    seat = DELUXE_SEAT_X.get(name, 0.0)
    body = [WorldQuad(tuple((p[0] - seat, p[1], p[2]) for p in q.p), q.rgb) for q in body]
    dy, dz = eye_y - ARCADE_EYE[0], eye_z - ARCADE_EYE[1]
    wheel_y, wheel_z = ARCADE_STEERING_WHEEL[0] + dy, ARCADE_STEERING_WHEEL[1] + dz
    dash_z, dash_top = wheel_z + 0.09, wheel_y + DASHBOARD_TOP     # (the arcade's needle is 0.05 in front of the steering wheel)
    hood = [q for q in body if all(p[1] <= eye_y - 0.1 and p[2] >= dash_z for p in q.p)]
    left, right = -DASHBOARD_HALF, DASHBOARD_HALF
    panel = [WorldQuad(((left, dash_top, dash_z), (right, dash_top, dash_z), (right, wheel_y - 0.3, dash_z),
                        (left, wheel_y - 0.3, dash_z)), DASHBOARD_RGB),
             WorldQuad(((left, foot_y, foot_z), (right, foot_y, foot_z), (right, dash_top, dash_z), (left, dash_top, dash_z)),
                       DASHBOARD_RGB)]
    pillars = pillar_strips(DELUXE_PILLARS[name], body, seat) if name in DELUXE_PILLARS else []
    return hood + roof_from_body(body, eye_y, eye_z) + pillars + panel, dy, dz


def with_deluxe_cockpit(source: tuple) -> tuple:
    """A source of deluxe_car with its own cockpit: the cockpit model of the ROM, else one from the body (deluxe_cockpit)."""
    name, origin, faces_of, places_of, rival_of, own = source
    return (name, origin, faces_of, places_of, rival_of, own or (lambda: deluxe_cockpit(faces_of(), name)))


def install_cars(rs: RomSet, ps2_disc=None, saturn_disc=None, deluxe: bytes | None = None) -> tuple[RomSet, list[str]]:
    """The four other PS2 cars (from `ps2_disc`, a `ps2.disc.Ps2Disc`), the Saturn's cars (from `saturn_disc`, a
    `saturn.iso.Iso2352`) and the two cars of the 32X version (from `deluxe`, the ROM's bytes) into `rs` (a set with the
    program ROM's second megabyte), and the car directory. Returns the set and one report line for each car."""
    # (name, where from, its faces, its wheel places, for another driver's car: the faces at the middle distance and far away,
    # its own cockpit: the faces and D, or None for the arcade's dashboard)
    sources = []
    if ps2_disc is not None:
        # (for another driver: the disc's lightest model with wheels, `lodcNN.bin`, 189 triangles, at each distance)
        sources += [(name, f"PS2 car {car}", (lambda car=car: ps2_car_quads(ps2_disc, car)),
                     (lambda car=car: (ps2_wheel_places(ps2_disc, car), ps2_wheel_sizes(ps2_disc, car))),
                     (lambda car=car: (ps2_car_quads(ps2_disc, car, f"lodc{car:02d}.bin"), None)),
                     (lambda car=car, name=name: ps2_cockpit(ps2_disc, car, rs, name))) for car, name in PS2_CARS]
    if saturn_disc is not None:
        sources += [(name, f"Saturn {file}", (lambda file=file, row=row: saturn_car_quads(saturn_disc, file, row)),
                     (lambda file=file, row=row: (saturn_wheel_places(saturn_disc, file, row), saturn_wheel_sizes(saturn_disc, file))),
                     (lambda file=file, row=row: (saturn_rival_quads(saturn_disc, file, row, 2), saturn_rival_quads(saturn_disc, file, row, 3))),
                     (lambda file=file, row=row: saturn_cockpit(saturn_disc, file, row))) for file, row, name in SATURN_CARS]
    if deluxe is not None:
        sources += [with_deluxe_cockpit(deluxe_car(deluxe, key, name, origin)) for key, name, origin in DELUXE_CARS]
    if not sources:
        return rs, []
    off = CAR_DIRECTORY - V60_PROGRAM
    if len(rs.program) < off + CAR_DIRECTORY_BYTES:
        raise PatchError("the cars need the program ROM's second megabyte (RomSet.with_room(program=True))")
    if HANDLING_AT + HANDLING_BYTES != CAR_CODE or len(rs.program) < CAR_CODE - V60_PROGRAM + CAR_CODE_BYTES:
        raise PatchError("the cars' blocks are not one after the other in the program ROM's second megabyte")
    if any(b != 0xFF for b in rs.program[off:off + CAR_DIRECTORY_BYTES + HANDLING_BYTES + CAR_CODE_BYTES]):
        raise PatchError(f"the cars' blocks from {CAR_DIRECTORY:#x} are not erased")
    if HANDLING_CAR_BYTES * len(sources) > HANDLING_BYTES:
        raise PatchError(f"the handling tables of {len(sources)} cars do not fit their block")
    handling = bytearray()
    out = dataclasses.replace(rs)
    pal = C.palette_from_rom(rs, 0)
    row0 = [struct.unpack_from("<4I", rs.program, PLAYER_ROW - V60_PROGRAM + 16 * k) for k in range(ROW_RECORDS)]
    block = bytearray(MAGIC + struct.pack("<II", len(sources), ENTRY_BYTES))
    rows_at = CAR_DIRECTORY + 16 + ENTRY_BYTES * len(sources)
    wheels_at = CAR_CODE                                              # the wheel tables, then the routines
    rival0 = [struct.unpack_from("<4I", rs.program, RIVAL_ROW - V60_PROGRAM + 16 * k) for k in range(ROW_RECORDS)]
    cockpit0 = [struct.unpack_from("<4I", rs.program, COCKPIT_ROW - V60_PROGRAM + 16 * k) for k in range(ROW_RECORDS)]
    rows, tables = bytearray(), bytearray()
    if rs.boot[WHEEL_SITE - V60_BOOT:WHEEL_SITE - V60_BOOT + len(WHEEL_SITE_BYTES)] != WHEEL_SITE_BYTES:
        raise PatchError(f"the wheel table's site at {WHEEL_SITE:#x} is not the arcade's")
    lines = []
    for k, (name, origin, faces_of, places_of, rival_of, cockpit_of) in enumerate(sources):
        plates = origin in SATURN_OPEN_FRAME                                 # (issue 4: a plate of the GO KART, both sides)

        def write_object(quads, one_sided=True):
            """The faces as one object in free polygon ROM, with their colour entries: its record (word, colours, count, 0)."""
            need = len({q.rgb for q in quads}) + 8
            runs = [r for r in C.free_runs(C.colour_table(out), min_entries=need)]
            if not runs:
                raise PatchError(f"car {name}: no free run of {need} colour table entries")
            tex = max(runs, key=lambda r: r[1])[0] + 4               # (the largest run that is left after the courses)
            # Report 4 of docs/ROADMAP.md: the game sorts the faces of an object one by one, with one depth for each face.
            # Each face of a car is drawn only from its outer side (the source's winding: the same for the PS2, the
            # Saturn and the 32X cars), so a face on the inner side of the body does not paint over the outer faces.
            # And each face sorts at its nearest corner, as the arcade's cars. Before, the wheels and the inner faces
            # painted over large faces, such as the wheel covers of the Prototype.
            two = open_edge_faces(quads) if one_sided and plates else set()
            quads = [dataclasses.replace(q, one_sided=one_sided and n not in two) for n, q in enumerate(quads)]
            coloured, words = assign_colours(quads, pal, tex_start=tex)
            blob, layout = encode_object(coloured, tex_start=tex, no_cull=True, max_records=MAX_RECORDS, z_mode=Z_MODE_NEAR)
            write_colour_entries(out, words)
            alloc = Allocator(poly_free_runs(out))
            word = write_polygons(out, blob, alloc.alloc(len(blob), align=4, unit="bytes"))
            return (word, tex, layout.record_count, 0), len(blob), len(words)
        quads = faces_of()
        body, size, colour_count = write_object(quads)
        word, tex = body[0], body[1]
        move, needle = (0.0, 0.0), (0.0, 0.0)                            # D: none, the arcade's dashboard
        if cockpit_of is not None:                                       # its own cockpit: the driver's view model, drawn
            front, *values = cockpit_of()                                # from both sides (the camera is inside it); D, and
            move, needle = tuple(values[:2]), tuple(values[2:4]) or (0.0, 0.0)   # the needle's pivot (0, 0: the arcade's + D)
            seat, seat_size, _ = write_object(front, one_sided=False)
        else:
            for top in (COCKPIT_TOP, COCKPIT_TOP + 0.15, COCKPIT_TOP + 0.3, COCKPIT_TOP + 0.45):   # (a car with few faces: a
                front = [q for q in quads if all(p[2] >= COCKPIT_FRONT and p[1] <= top for p in q.p)]  # higher line, in steps)
                if len(front) >= 8:
                    break
            else:
                raise PatchError(f"car {name}: its body has no front part for the cockpit camera ({len(front)} faces)")
            seat, seat_size, _ = write_object(front)
        row = rows_at + len(rows)
        for i, rec in enumerate(row0):
            rows += struct.pack("<4I", *(rec if rec[2] <= 8 else body))      # (the records of three large quads stay)
        cockpit = rows_at + len(rows)
        for i, rec in enumerate(cockpit0):                                   # the first record: what the cockpit camera draws
            rows += struct.pack("<4I", *(seat if i == 0 else rec if rec[2] <= 8 else body))
        pointers = (row, row, cockpit, row, row + 0x20)
        rival = (0, 0, 0, 0, 0)
        rival_note = ""
        if rival_of is not None:                                             # the row for another driver's car, as RIVAL_ROW:
            middle, far = rival_of()                                         # middle distance, the large quads, far away
            mid_rec, mid_size, _ = write_object(middle)
            far_rec, far_size = (mid_rec, 0) if far is None else write_object(far)[:2]
            rrow = rows_at + len(rows)
            for i, rec in enumerate(rival0):
                rows += struct.pack("<4I", *(rec if rec[2] <= 8 else mid_rec if i % 3 == 0 else far_rec))
            rival = (rrow, rrow, cockpit, rrow + 0x20, rrow + 0x10)
            rival_note = f", for another driver {mid_rec[2]} and {far_rec[2]} records"
        else:
            rows += b"\xff" * (16 * ROW_RECORDS)
        places, sizes = places_of()
        table = wheels_at + len(tables)
        tables += b"".join(struct.pack("<3f", *p) for p in places)
        for (radius, width), (radius0, width0) in ((sizes[0], ARCADE_WHEELS[0]),) * 2 + ((sizes[1], ARCADE_WHEELS[1]),) * 2:
            tables += struct.pack("<3f", width / width0, radius / radius0, radius / radius0)
        low, high, halves = shadow_outline(quads, places, sizes)                  # (issue 4, item 1: the car's shadow)
        tables += struct.pack("<I2f", SHADOW_MAGIC, low, high) + struct.pack(f"<{SHADOW_WIDTHS}f", *halves)
        drive = 0
        if name in HANDLING:
            drive = HANDLING_AT + len(handling)
            handling += handling_tables(rs, *HANDLING[name])
        block += (name.encode("ascii").ljust(16, b"\0") + struct.pack("<5I", *pointers) + struct.pack("<2I", row, table)
                  + struct.pack("<5I", *rival) + struct.pack("<IhH", drive, GRIP.get(name, 0), clock_skip(name))
                  + struct.pack("<Hhf", *ENGINE.get(name, (0, 0)), BRAKE_FORCE * min(1.0, BRAKE.get(name, 1.0))) + struct.pack("<4f", *move, *needle))
        lines.append(f"car {k + 1} {name} ({origin}): {len(quads)} faces, object at word {word:#x}, {body[2]} records, "
                     f"{size} bytes, {colour_count} colour entries from {tex:#x}, row at {row:#x}, cockpit object of {seat[2]} records "
                     f"({seat_size} bytes{', its own cockpit moved by ' + ', '.join(f'{v:+.2f}' for v in move) if cockpit_of else ''})"
                     f"{rival_note}, wheels at "
                     + ", ".join(f"({p[0]:+.2f}, {p[2]:+.2f})" for p in places[1::2])
                     + ", radius and width " + ", ".join(f"{r:.2f} and {w:.2f}" for r, w in sizes)
                     + f", shadow from z {low:+.2f} to {high:+.2f}, up to {max(halves):.2f} to each side")
    image = bytes(block) + bytes(rows)
    if len(image) > CAR_DIRECTORY_BYTES:
        raise PatchError(f"the car directory ({len(image)} bytes) does not fit its block ({CAR_DIRECTORY_BYTES})")
    code = bytearray(tables)                              # the block CAR_CODE: the wheel tables, then each routine

    def place(b: Block) -> int:
        nonlocal code
        code += b.bytes()
        return b.base

    b = Block(CAR_CODE + len(code))                       # R10 = the chosen car's table, else the arcade's
    b.emit("mov.w abs,reg", WHEEL_CELL, "r10")
    b.emit("cmp.w imm,reg", 0xFFFFFFFF, "r10")
    b.branch("be", "arcade")
    b.emit("cmp.w imm,reg", 0, "r10")
    b.branch("be", "arcade")
    b.emit("rsr")
    b.label("arcade")
    b.emit("mov.w imm,reg", WHEEL_TABLE, "r10")
    b.emit("rsr")
    wheel_routine = place(b)
    # Draw a wheel: R10 is after the wheel's place in the table, so its scale is at 36[R10]. The arcade's table has no scales.
    b = Block(CAR_CODE + len(code))
    for plain in (0xFFFFFFFF, 0, WHEEL_TABLE):
        b.emit("cmp.w imm,abs", plain, WHEEL_CELL)
        b.branch("be", "plain")
    b.emit("mov.w imm,[reg]", TGP_SCALE, "r24")
    for k in range(3):
        b.emit("mov.w disp[reg],[reg]", 36 + 4 * k, "r10", "r24")
    b.label("plain")
    b.emit("jsr abs", WHEEL_DRAW)
    b.emit("rsr")
    scale_routine = place(b)
    # The grip: the site's two instructions, with the cell's value added between them for the player's car. A cell that the
    # runtime never wrote (0xffffffff) adds nothing. `rsr` keeps the flags of the compare for the site's next branch.
    b = Block(CAR_CODE + len(code))
    b.raw(GRIP_SITE_BYTES[:3])
    b.emit("cmp.w abs,reg", PLAYER_POINTER, "r25")
    b.branch("bne", "plain")
    b.emit("cmp.w imm,abs", 0xFFFFFFFF, GRIP_CELL)
    b.branch("be", "plain")
    b.emit("add.w abs,reg", GRIP_CELL, "r20")
    b.label("plain")
    b.raw(GRIP_SITE_BYTES[3:])
    b.emit("rsr")
    grip_routine = place(b)
    # The race clock: the site's own step, or no step when the sum of shares passes 256. The site's next branch (`blt`: the
    # time is over) reads the flags: after a skipped step they are those of the time left against 0.
    b = Block(CAR_CODE + len(code))
    b.emit("cmp.w imm,abs", 0xFFFFFFFF, CLOCK_CELL)
    b.branch("be", "step")
    b.emit("add.w abs,abs", CLOCK_CELL, CLOCK_SUM)
    b.emit("cmp.w imm,abs", 256, CLOCK_SUM)
    b.branch("blt", "step")
    b.emit("sub.w imm,abs", 256, CLOCK_SUM)
    b.emit("cmp.w imm,abs", 0, TIME_LEFT)
    b.emit("rsr")
    b.label("step")
    b.raw(b"\xd4\xf3" + struct.pack("<I", TIME_LEFT))               # dec.w TIME_LEFT (the absolute form of the site's)
    b.emit("rsr")
    clock_routine = place(b)
    # The engine pitch: R0 is the level (1 to 127). With a value in the cell: R0 = R0 * factor / 64 + shift, kept in 1 to
    # 127. Then the site's two instructions. R1 is saved: the site's code does not say that it is free.
    b = Block(CAR_CODE + len(code))
    b.emit("cmp.w imm,abs", 0xFFFFFFFF, ENGINE_CELL)
    b.branch("be", "plain")
    b.emit("cmp.w imm,abs", 0, ENGINE_CELL)
    b.branch("be", "plain")
    b.emit("push reg", "r1")
    b.emit("mov.w abs,reg", ENGINE_CELL, "r1")
    b.emit("and.w imm,reg", 0xFFFF, "r1")
    b.emit("mul.w reg,reg", "r1", "r0")
    b.emit("sha.w imm,reg", 0xFA, "r0")                               # / 64 (a shift count of -6)
    b.emit("mov.w abs,reg", ENGINE_CELL, "r1")
    b.emit("sha.w imm,reg", 0xF0, "r1")                               # the shift: the high half, with its sign
    b.emit("add.w reg,reg", "r1", "r0")
    b.emit("pop reg", "r1")
    b.emit("cmp.w imm,reg", 1, "r0")
    b.branch("bge", "low")
    b.emit("mov.w imm,reg", 1, "r0")
    b.label("low")
    b.emit("cmp.w imm,reg", 0x7F, "r0")
    b.branch("ble", "plain")
    b.emit("mov.w imm,reg", 0x7F, "r0")
    b.label("plain")
    b.raw(ENGINE_SITE_BYTES)
    b.emit("rsr")
    engine_routine = place(b)
    if len(code) > CAR_CODE_BYTES:
        raise PatchError(f"the cars' wheel tables and routines ({len(code)} bytes) do not fit their block ({CAR_CODE_BYTES})")
    prog = bytearray(out.program)
    prog[off:off + len(image)] = image
    prog[HANDLING_AT - V60_PROGRAM:HANDLING_AT - V60_PROGRAM + len(handling)] = handling
    prog[CAR_CODE - V60_PROGRAM:CAR_CODE - V60_PROGRAM + len(code)] = code
    object.__setattr__(out, "program", bytes(prog))
    patch_handling_sites(out)

    def call(at: int, original: bytes, routine: int, what: str) -> None:
        """Point the game's code at `at` (the bytes `original`) at `routine`."""
        if out.boot[at - V60_BOOT:at - V60_BOOT + len(original)] != original:
            raise PatchError(f"{what} at {at:#x} is not the arcade's")
        site = Block(at)
        site.emit("jsr abs", routine)
        patch_span(out, at, site.bytes(), len(original))
    call(WHEEL_SITE, WHEEL_SITE_BYTES, wheel_routine, "the wheel table's code")
    for at in WHEEL_DRAW_SITES:
        call(at, b"\xe8\xf2" + struct.pack("<i", WHEEL_DRAW - at), scale_routine, "the wheel code's call of the object routine")
    call(GRIP_SITE, GRIP_SITE_BYTES, grip_routine, "the grip code")
    call(CLOCK_SITE, CLOCK_SITE_BYTES, clock_routine, "the race clock's code")
    call(ENGINE_SITE, ENGINE_SITE_BYTES, engine_routine, "the engine sound's code")
    if out.boot[BRAKE_SITE - V60_BOOT:BRAKE_SITE - V60_BOOT + len(BRAKE_SITE_BYTES)] != BRAKE_SITE_BYTES:
        raise PatchError(f"the brake force's code at {BRAKE_SITE:#x} is not the arcade's")
    # (`mov.w #imm, [R24]` to `mov.w BRAKE_CELL, [R24]`: the source's mode byte f4 to f3, the direct address)
    patch_span(out, BRAKE_SITE, BRAKE_SITE_BYTES[:2] + b"\xf3" + struct.pack("<I", BRAKE_CELL) + BRAKE_SITE_BYTES[-1:], len(BRAKE_SITE_BYTES))
    tests = [i for i in range(len(out.boot) - 8) if out.boot[i:i + 8] == BRAKE_LIMIT_TEST]
    if len(tests) != 1 or out.boot[BRAKE_LIMIT_SITE - V60_BOOT:BRAKE_LIMIT_SITE - V60_BOOT + 7] != BRAKE_LIMIT_SITE_BYTES:
        raise PatchError(f"the brake limit's code is not the arcade's (the test: {len(tests)} places)")
    limit = b"\xf3" + struct.pack("<I", BRAKE_LIMIT_CELL)
    patch_span(out, V60_BOOT + tests[0], BRAKE_LIMIT_TEST[:2] + limit + BRAKE_LIMIT_TEST[-1:], 8)
    patch_span(out, BRAKE_LIMIT_SITE, BRAKE_LIMIT_SITE_BYTES[:2] + limit, 7)
    patch_cockpit_sites(out)
    return out, lines


def patch_cockpit_sites(rs: RomSet) -> None:
    """The game's cockpit code reads the camera's view table, the dashboard's places and the damaged cockpit records from
    COCKPIT_CELLS (in place, each instruction at its length). PatchError when an instruction is not the arcade's."""
    def site(at: int, original: bytes, new: bytes, what: str) -> None:
        if rs.boot[at - V60_BOOT:at - V60_BOOT + len(original)] != original:
            raise PatchError(f"{what} at {at:#x} is not the arcade's")
        patch_span(rs, at, new, len(original))
    if rs.boot[PITCH_SITE - V60_BOOT:PITCH_SITE - V60_BOOT + len(PITCH_SITE_BYTES)] != PITCH_SITE_BYTES:
        raise PatchError(f"the cockpit camera's pitch at {PITCH_SITE:#x} is not the arcade's (the runtime uses its value)")
    site(VIEW_SITE, VIEW_SITE_BYTES, VIEW_SITE_BYTES[:3] + struct.pack("<I", VIEW_CELLS), "the view table's address")
    site(SWITCH_SITE, SWITCH_SITE_BYTES, SWITCH_SITE_BYTES[:2] + b"\xf3" + struct.pack("<I", VIEW_CELLS + 16),
         "the cockpit object's switch")
    for k, (at, raw) in enumerate(INTERIOR_SITES):
        raw = bytes.fromhex(raw)
        site(at, raw, raw[:2] + b"\xf3" + struct.pack("<I", INTERIOR_CELLS + 4 * k) + raw[-1:], "the dashboard's place")
    for k, (at, raw) in enumerate(DAMAGED_SITES):
        raw = bytes.fromhex(raw)
        site(at, raw, raw[:2] + b"\xf3" + struct.pack("<I", DAMAGED_CELLS + 4 * k), "a damaged cockpit body")
