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
  it, as the row that each arcade car has in the third model pointer (COCKPIT_ROW). The disc's driver view model `carNN_Dr.bin`
  is not used: the arcade camera is where the F-1's driver sits, and in a closed car that model's cabin covers the picture;
- a table of the car's four wheel places, as the arcade's own at 0xfd3856 (left front, right front, left rear, right rear: x, y,
  z), from the places where the car's full model `lodbNN.bin` touches the ground;
- a row of six object records as the player's own, with the new object in each body place;
- an entry in the car directory, a block at CAR_DIRECTORY in the program ROM's second megabyte, which the runtime reads: the
  car's name and the five model pointers of the game's car table (0xfcd395), with the row in the places of the player's.

The game's code takes the wheel places from its table at WHEEL_SITE. This module points that site at a small routine
(WHEEL_ROUTINE) that takes the table's address from a cell of the runtime's battery RAM (WHEEL_CELL) when the runtime has set
one, else the arcade's own. So the arcade's wheel objects turn and steer at the places of the chosen car. They keep the arcade
car's size. The runtime sets the cell and the five pointers of the player's car record (src/games/vr/gameplay.cpp). The
opponents, the cockpit camera, the handling and the sound are later steps of M7."""
from __future__ import annotations

import dataclasses
import struct

import numpy as np

from vrtools.arcade import colours as C
from vrtools.arcade.codepatch import patch_span
from vrtools.arcade.patch import Allocator, PatchError, poly_free_runs, write_colour_entries, write_polygons
from vrtools.arcade.polyrom import encode_object
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.v60asm import Block
from vrtools.convert.geometry import WorldQuad, assign_colours

CAR_DIRECTORY = 0x322000            # in the program ROM's second megabyte, after the storm's lists (carrier.LISTS_MORE)
CAR_DIRECTORY_BYTES = 0x1000
MAGIC = b"VRXCARS1"
ENTRY_BYTES = 72                    # name[16], five model pointers for the player, the row's address, the wheel table's address,
                                    # five model pointers for another driver's car (0: none), 8 zero bytes
RIVAL_ROW = 0x2E0BF0                # the arcade's row for another driver's car: the body at the middle distance (75 quads), a
                                    # record of three large quads, the body far away (42 quads), then the next colour's three
COCKPIT_FRONT, COCKPIT_TOP = -0.2, 0.55    # the cockpit object: the body's faces in front of this z and below this y
WHEEL_SITE = 0xFF10F1               # movea.w FD3856[PC], R10: the wheel places' table for the player's car (7 bytes)
WHEEL_SITE_BYTES = bytes.fromhex("442af26527feff")
WHEEL_TABLE = 0xFD3856              # the arcade's: four places of three floats
WHEEL_HEIGHTS = (0.27, 0.32)        # the arcade wheel objects' axle heights, front and rear (WHEEL_TABLE's)
WHEEL_CELL = 0x411FF0               # in the runtime's battery RAM (ranking.EXTRA_RAM's region): the table's address, set by the
                                    # runtime on each frame; 0xffffffff (never written) or 0: the arcade's own table
WHEEL_ROUTINE = 0x322F00            # in the car directory's block
PLAYER_ROW = 0x2E0BC0               # the arcade player's row of object records
ROW_RECORDS = 6
COCKPIT_ROW = 0x2E9630              # the third model pointer of each car of the arcade's table: the cockpit camera's nose
PS2_CARS = ((1, "F-1 70'S"), (2, "PROTOTYPE"), (3, "COUPE"), (4, "CLASSIC"))      # (the disc's car number, the name)
MAX_RECORDS = 4000


def _car_files(disc, car: int) -> dict[str, bytes]:
    from vrtools.ps2 import pac
    files = {}
    for archive in (f"CAR{car:02d}", f"DIVCAR{car:02d}"):
        files.update(pac.read_pac(disc.read(f"DATA/CAR/{archive}.PAC")))
    return files


def ps2_wheel_places(disc, car: int) -> tuple[tuple[float, float, float], ...]:
    """The four wheel places of PS2 car `car` in the arcade car's frame and the arcade table's order: where the full model
    touches the ground on each side, front and rear (the inner end of that line, at the arcade wheel's axle height)."""
    from vrtools.ps2 import model
    pts = np.concatenate([m.positions for m in model.meshes(_car_files(disc, car)[f"lodb{car:02d}.bin"])]) * [1.0, -1.0, -1.0]
    low = pts[pts[:, 1] < 0.02]
    out = []
    for front, height in ((True, WHEEL_HEIGHTS[0]), (False, WHEEL_HEIGHTS[1])):
        for side in (-1.0, 1.0):
            s = low[(np.sign(low[:, 0]) == side) & ((low[:, 2] > 0) == front)]
            if len(s) < 2:
                raise PatchError(f"PS2 car {car}: no ground contact found for a wheel ({'front' if front else 'rear'}, side {side:+.0f})")
            # (the arcade's table has the wheel's inner edge: the F-1's contact lines start at 0.74 and 0.68, its table's values)
            out.append((side * float(np.abs(s[:, 0]).min()), height, float((s[:, 2].min() + s[:, 2].max()) / 2)))
    return tuple(out)


def ps2_car_quads(disc, car: int, name: str | None = None) -> list[WorldQuad]:
    """The body model of PS2 car `car` (0 to 4; `name`: another model of its archives) as coloured faces in the arcade car's
    frame: x as on the PS2, y up, z to the front (the PS2 has y down and z to the rear; the units are the same)."""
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
        for t, c in zip(tri, rgb):
            a, b, cc = [(float(p[0]), float(-p[1]), float(-p[2])) for p in t]
            quads.append(WorldQuad((a, b, cc, cc), tuple(int(v) for v in c)))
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


def saturn_wheel_places(disc, row: int) -> tuple[tuple[float, float, float], ...]:
    """The four wheel places of a Saturn car in the arcade car's frame and the arcade table's order, at the arcade wheel's
    axle heights."""
    shift, places = _saturn_shift(disc, row)
    rear, front = places[0], places[2]
    return ((-abs(front[0]), WHEEL_HEIGHTS[0], front[2] + shift), (abs(front[0]), WHEEL_HEIGHTS[0], front[2] + shift),
            (-abs(rear[0]), WHEEL_HEIGHTS[1], rear[2] + shift), (abs(rear[0]), WHEEL_HEIGHTS[1], rear[2] + shift))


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
    count = struct.unpack_from("<I", rs.program, off + 8)[0]
    out = []
    for k in range(count):
        at = off + 16 + ENTRY_BYTES * k
        name = rs.program[at:at + 16].split(b"\0")[0].decode("ascii")
        ptrs = struct.unpack_from("<5I", rs.program, at + 16)
        row, wheels = struct.unpack_from("<2I", rs.program, at + 36)
        out.append({"name": name, "pointers": ptrs, "row": row, "wheels": wheels, "rival": struct.unpack_from("<5I", rs.program, at + 44)})
    return out


def install_cars(rs: RomSet, ps2_disc=None, saturn_disc=None) -> tuple[RomSet, list[str]]:
    """The four other PS2 cars (from `ps2_disc`, a `ps2.disc.Ps2Disc`) and the Saturn's cars (from `saturn_disc`, a
    `saturn.iso.Iso2352`) into `rs` (a set with the program ROM's second megabyte), and the car directory. Returns the set and
    one report line for each car."""
    # (name, where from, its faces, its wheel places, for another driver's car: the faces at the middle distance and far away)
    sources = []
    if ps2_disc is not None:
        sources += [(name, f"PS2 car {car}", (lambda car=car: ps2_car_quads(ps2_disc, car)),
                     (lambda car=car: ps2_wheel_places(ps2_disc, car)), None) for car, name in PS2_CARS]
    if saturn_disc is not None:
        sources += [(name, f"Saturn {file}", (lambda file=file, row=row: saturn_car_quads(saturn_disc, file, row)),
                     (lambda row=row: saturn_wheel_places(saturn_disc, row)),
                     (lambda file=file, row=row: (saturn_rival_quads(saturn_disc, file, row, 2), saturn_rival_quads(saturn_disc, file, row, 3))))
                    for file, row, name in SATURN_CARS]
    if not sources:
        return rs, []
    off = CAR_DIRECTORY - V60_PROGRAM
    if len(rs.program) < off + CAR_DIRECTORY_BYTES:
        raise PatchError("the cars need the program ROM's second megabyte (RomSet.with_room(program=True))")
    if any(b != 0xFF for b in rs.program[off:off + CAR_DIRECTORY_BYTES]):
        raise PatchError(f"the car directory's block at {CAR_DIRECTORY:#x} is not erased")
    out = dataclasses.replace(rs)
    pal = C.palette_from_rom(rs, 0)
    row0 = [struct.unpack_from("<4I", rs.program, PLAYER_ROW - V60_PROGRAM + 16 * k) for k in range(ROW_RECORDS)]
    block = bytearray(MAGIC + struct.pack("<II", len(sources), 0))
    rows_at = CAR_DIRECTORY + 16 + ENTRY_BYTES * len(sources)
    wheels_at = rows_at + 3 * 16 * ROW_RECORDS * len(sources)
    rival0 = [struct.unpack_from("<4I", rs.program, RIVAL_ROW - V60_PROGRAM + 16 * k) for k in range(ROW_RECORDS)]
    cockpit0 = [struct.unpack_from("<4I", rs.program, COCKPIT_ROW - V60_PROGRAM + 16 * k) for k in range(ROW_RECORDS)]
    rows, tables = bytearray(), bytearray()
    if rs.boot[WHEEL_SITE - V60_BOOT:WHEEL_SITE - V60_BOOT + len(WHEEL_SITE_BYTES)] != WHEEL_SITE_BYTES:
        raise PatchError(f"the wheel table's site at {WHEEL_SITE:#x} is not the arcade's")
    lines = []
    for k, (name, origin, faces_of, places_of, rival_of) in enumerate(sources):
        def write_object(quads):
            """The faces as one object in free polygon ROM, with their colour entries: its record (word, colours, count, 0)."""
            need = len({q.rgb for q in quads}) + 8
            runs = [r for r in C.free_runs(C.colour_table(out), min_entries=need)]
            if not runs:
                raise PatchError(f"car {name}: no free run of {need} colour table entries")
            tex = max(runs, key=lambda r: r[1])[0] + 4               # (the largest run that is left after the courses)
            coloured, words = assign_colours(quads, pal, tex_start=tex)
            blob, layout = encode_object(coloured, tex_start=tex, no_cull=True, max_records=MAX_RECORDS)
            write_colour_entries(out, words)
            alloc = Allocator(poly_free_runs(out))
            word = write_polygons(out, blob, alloc.alloc(len(blob), align=4, unit="bytes"))
            return (word, tex, layout.record_count, 0), len(blob), len(words)
        quads = faces_of()
        body, size, colour_count = write_object(quads)
        word, tex = body[0], body[1]
        for top in (COCKPIT_TOP, COCKPIT_TOP + 0.15, COCKPIT_TOP + 0.3, COCKPIT_TOP + 0.45):       # (a car with few faces: a
            front = [q for q in quads if all(p[2] >= COCKPIT_FRONT and p[1] <= top for p in q.p)]    # higher line, in steps)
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
            far_rec, far_size, _ = write_object(far)
            rrow = rows_at + len(rows)
            for i, rec in enumerate(rival0):
                rows += struct.pack("<4I", *(rec if rec[2] <= 8 else mid_rec if i % 3 == 0 else far_rec))
            rival = (rrow, rrow, cockpit, rrow + 0x20, rrow + 0x10)
            rival_note = f", for another driver {mid_rec[2]} and {far_rec[2]} records"
        else:
            rows += b"\xff" * (16 * ROW_RECORDS)
        places = places_of()
        table = wheels_at + len(tables)
        tables += b"".join(struct.pack("<3f", *p) for p in places)
        block += (name.encode("ascii").ljust(16, b"\0") + struct.pack("<5I", *pointers) + struct.pack("<2I", row, table)
                  + struct.pack("<5I", *rival) + bytes(8))
        lines.append(f"car {k + 1} {name} ({origin}): {len(quads)} faces, object at word {word:#x}, {body[2]} records, "
                     f"{size} bytes, {colour_count} colour entries from {tex:#x}, row at {row:#x}, cockpit object of {seat[2]} records "
                     f"({seat_size} bytes){rival_note}, wheels at "
                     + ", ".join(f"({p[0]:+.2f}, {p[2]:+.2f})" for p in places[1::2]))
    image = bytes(block) + bytes(rows) + bytes(tables)
    b = Block(WHEEL_ROUTINE)                              # R10 = the chosen car's table, else the arcade's
    b.emit("mov.w abs,reg", WHEEL_CELL, "r10")
    b.emit("cmp.w imm,reg", 0xFFFFFFFF, "r10")
    b.branch("be", "arcade")
    b.emit("cmp.w imm,reg", 0, "r10")
    b.branch("be", "arcade")
    b.emit("rsr")
    b.label("arcade")
    b.emit("mov.w imm,reg", WHEEL_TABLE, "r10")
    b.emit("rsr")
    routine = b.bytes()
    if len(image) > WHEEL_ROUTINE - CAR_DIRECTORY or WHEEL_ROUTINE + len(routine) > CAR_DIRECTORY + CAR_DIRECTORY_BYTES:
        raise PatchError(f"the car directory ({len(image)} bytes) and its routine do not fit their block")
    image += b"\xff" * (WHEEL_ROUTINE - CAR_DIRECTORY - len(image)) + routine
    if len(image) > CAR_DIRECTORY_BYTES:
        raise PatchError(f"the car directory ({len(image)} bytes) does not fit its block ({CAR_DIRECTORY_BYTES})")
    prog = bytearray(out.program)
    prog[off:off + len(image)] = image
    object.__setattr__(out, "program", bytes(prog))
    site = Block(WHEEL_SITE)
    site.emit("jsr abs", WHEEL_ROUTINE)
    patch_span(out, WHEEL_SITE, site.bytes(), len(WHEEL_SITE_BYTES))
    return out, lines
