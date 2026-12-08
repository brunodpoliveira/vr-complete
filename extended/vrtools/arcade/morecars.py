"""vr-complete (docs/STUDY-MORE-CARS.md, step 1): room for 40 cars in a race of one cabinet.

The boot routine FE14BF builds the game's 197 objects from the table at FD26E4 (the count at FD26E0). An entry has 18 bytes:
the flags (+0), the id byte (+4), the size of the record (+6, also the offset to the next record), the handler (+A) and the
RAM cell that gets the record's address (+E). The main loop FE1BEA walks the records by their sizes. The cars are entries 11
to 26: 16 records of 0x280 bytes from 400D00, the id byte is the car number. Seven routines (the course map, a visibility
test, the cameras) take a car as the first car plus n x 0x280, so all cars must be one block.

This patch keeps cars 0 to 15 where they are and adds 24 car records after them (403500 to 4094FF, car numbers 16 to 39).
The objects that were after the cars (entries 27 to 196, 403500 to 40BC7F) move to work RAM at MOVED_TO: the last new car's
size jumps there. The game reaches each of them through its cell or the list, so no code changes. The boot clears work RAM
(FE105C) before it builds the list (FE1071). The new table goes in the program ROM's second megabyte, and the one reader of
the table's address (FE14C6) gets it as an immediate. The count at FD26E0 is data, and three places read it.

Step 2: the count cells 501114 and 501118 decide how many cars the phases turn on. The game start of a race of one cabinet
writes 16 and 15 there (FE110F, FE1118). This patch calls a routine in their place, which takes the count from COUNT_CELL
(the program writes the Cars setting there, 16 to 40) and writes it and the count less one. A linked race starts on
another path (FE115F, FE118D) and keeps 16 cars.

Step 3: the tables of 16 cars. A car's number (its id byte, +4) indexes them. Cars 16 to 39 keep the numbers of the object
table: the start order loop (FE45D1) gives numbers to 16 cars only. The car setup (FE8AB0) takes the record of car
1 + (n - 16) mod 15 of the course's car table for car n (its models, line and pace), and (FE8ADB) moves its start point
ahead of the arcade grid (start_routine): the player starts last. The pass sound (FEA57C, FEA6A5) reads a table of 40 entries. The five
tests of the bit of a car that a person drives (40D833, a 32-bit word) give "no" for the numbers 32 to 39.

Step 4: the end screen of a race (FC2346) draws the player's place in large digits from tables for the places 1 to 19. A
place of 20 or more read a pointer past them, and the tile copy (FF9436) wrote over the stack and the work RAM (found in a
cup of 40 cars at the time limit). For such a place the routine now leaves before it draws, as the arcade does for a place
that is not in the race.

Step 5 (the time trial, docs/ROADMAP.md, 2026-12-04): a race of 2 cars. The program parks the second car far from the course,
so the player races alone. The rank sort (FEA4A0) links the cars between the first and the last with a `dbr` loop whose
count is the car count less 2 (FEA646: mov.w 501118, R0; dec.w R0). `dbr` tests after the step, so a count of 0 ran the
loop 2^32 times, and its writes went over the battery RAM (the pointer 40DF20 of the main loop: a jump to B86140F3). The
patch puts `br` to the `dbr` (FEA664) in the place of the `dec.w`: the loop runs count - 2 times, as before for 3 cars and
more, and 0 times for 2 cars. The count routine now takes 2 to MAX_CARS. A count of 1 is not possible: about 28 loops use
the count less one with `dbr` (docs/STUDY-MORE-CARS.md).

Step 6 (the time trial, his report of 2026-12-08: the pass sound plays again and again): after the rank sort, the game plays
the pass sound when the player's car and a neighbour change places (FEA691 to FEA6AD). It keeps the car ahead (+198) and
the car behind (+19C) of the player before the sort, and it plays the sound with the voice of the car behind when that car
is now the car ahead. In a race of 2 cars, the parked car is both, so the sound played on each rank sort (20 times in 40
frames on Highland). The first test at FEA691 (`cmp.w R14, 19C[R19]; bne FEA699`) is the arcade's, and it has no effect:
its branch goes to the next instruction. The patch puts a test there that leaves the sound out when the car ahead and the
car behind are the same car before the sort (`cmp.w R14, R15; be FEA6B3`). With 3 cars or more they are never the same car,
so such a race does not change.
"""
from __future__ import annotations

import dataclasses
import struct

from vrtools.arcade.codepatch import patch_span
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.v60asm import Block

MAX_CARS = 40
ARCADE_CARS = 16
TABLE, COUNT = 0xFD26E4, 0xFD26E0       # the object table and its count (boot ROM)
ENTRIES, ENTRY = 197, 18
FIRST_CAR = 11                          # entry of car 0 (400D00, handler FE8925); entries 12 to 26 are cars 1 to 15
OBJECTS = 0x400000                      # the first record
CARS_RAM, STEP = 0x400D00, 0x280
AFTER_CARS = 0x403500                   # entry 27: the first object after the cars
OBJECTS_END = 0x40BC80                  # the end of the last object (entry 196)
MOVED_TO = 0x508000                     # work RAM: free from 503100 to 51FFFF (study, canary test); the storm uses 520000 up
STORM_RAM = 0x520000
BLOCK, BLOCK_BYTES = 0x329000, 0x1000   # the new table: program ROM, after the link vote's block (linkvote.BLOCK + 0x400)
SITE, SITE_BYTES = 0xFE14C6, bytes.fromhex("4433f21e12ffff")    # movea.w FD26E4[PC], R19
CAR_HANDLER = 0xFE89D2
COUNT_CELLS = 0x501114, 0x501118        # the car count and the count less one
COUNT_SITE = 0xFE110F                   # mov.b #10, 501114 and mov.b #F, 501118: the game start of a race of one cabinet
COUNT_SITE_BYTES = bytes.fromhex("0980f410f314115000" "0980eff318115000")   # 9 + 8 bytes, to FE1120
COUNT_CELL = 0x411F80                   # the runtime's battery RAM: the Cars setting (a byte), from src/games/vr/gameplay.cpp.
                                        # Free: the link vote ends at 0x411f7c, the cars' cells start at 0x411fbc
COUNT_CODE, COUNT_CODE_BYTES = 0x32A000, 0x400      # the routines and the sound table: program ROM, after the table's block
ORDER_SITE, ORDER_SITE_BYTES = 0xFE45D1, bytes.fromhex("2d2af243cb51ff")              # mov.w 501114[PC], R10
RECORD_SITE, RECORD_SITE_BYTES = 0xFE8AB0, bytes.fromhex("0d2019048520f420000000844a60")   # movz.bw 4[R25], R0; mul.w #20, R0; add.w R10, R0
START_SITE, START_SITE_BYTES = 0xFE8ADB, bytes.fromhex("2d2100181b0139a600")        # mov.w 18[R0], R1; mov.h R1, A6[R25]
SOUND_TABLE = 0xFEA7F0                                  # a pass sound for each car number: 16 halfwords
SOUND_SITES = (0xFEA57C, 0xFEA6A5)                      # mov.h FEA7F0[PC](R0), R0: 1b60c0f2 and a 32-bit displacement
DRIVER_BITS = 0x40D833                                  # a bit for each car that a person drives
DRIVER_SITES = (0xFE19EC, 0xFE8D48, 0xFEA949, 0xFEADE7, 0xFEAF31)     # test1 R0, 40D833[PC]
PLACE_SITE, PLACE_SITE_BYTES = 0xFC237E, bytes.fromhex("0d2a332301" "bc2af291ed53ff")   # movz.bw 123[R19], R10; cmp.w 501114[PC], R10
BIG_PLACES = 19                         # FC2346 draws the places 1 to 19 only (its digit tables): from place 20 it draws none
SORT_SITE, SORT_SITE_BYTES = 0xFEA646, bytes.fromhex("2d20f2d26a51ff" "d560")   # mov.w 501118[PC], R0; dec.w R0
SORT_LOOP = 0xFEA664                    # the `dbr R0` of the loop that links the cars between the first and the last
PASS_SITE, PASS_SITE_BYTES = 0xFEA691, bytes.fromhex("bc0e339c01" "750300")   # cmp.w R14, 19C[R19]; bne FEA699 (no effect)
PASS_SKIP = 0xFEA6B3                    # after the pass sound (the `bne` at FEA69E goes there too)
MIN_CARS = 2                            # the time trial: the player's car and a parked car (step 5)


def record_routine(base: int) -> bytes:
    """R0 = the car table record of the car in R25 (R10 = the table): car n, or car 1 + (n - 16) mod 15 from car 16."""
    b = Block(base)
    b.emit("movz.bw disp[reg],reg", 4, "r25", "r0")
    b.emit("cmp.w imm,reg", ARCADE_CARS, "r0")
    b.branch("blt", "own")
    b.emit("sub.w imm,reg", ARCADE_CARS, "r0")
    b.label("mod")
    b.emit("cmp.w imm,reg", ARCADE_CARS - 1, "r0")
    b.branch("blt", "one")
    b.emit("sub.w imm,reg", ARCADE_CARS - 1, "r0")
    b.branch("br", "mod")
    b.label("one")
    b.emit("add.w imm,reg", 1, "r0")
    b.label("own")
    b.emit("shl.w imm,reg", 5, "r0")
    b.emit("add.w reg,reg", "r10", "r0")
    b.emit("rsr")
    return b.bytes()


def start_routine(base: int) -> bytes:
    """The start point (A6) of the car in R25 from its record in R0, in R1 as the arcade's code leaves it. Car n from 16
    takes the record of car r = 1 + (n - 16) mod 15 of the course's car table, in block m = (n - 16) / 15 (0 or 1). Its
    start point is that record's point plus (m + 1) x (the highest start point of the records 1 to 15, plus 2). So each
    block of new cars stands ahead of the whole arcade grid and of the block before it, as the arcade grid itself: the
    player stays last. (A first version moved them 16 points ahead: on Bay Bridge and Acropolis in reverse the arcade
    cars stand on the points 2 to 30, and two cars stood on one point. docs/STUDY-MORE-CARS.md, step 5.)"""
    b = Block(base)
    b.emit("mov.w disp[reg],reg", 0x18, "r0", "r1")
    for r in ("r2", "r3", "r4", "r5"):
        b.emit("push reg", r)
    b.emit("movz.bw disp[reg],reg", 4, "r25", "r2")
    b.emit("cmp.w imm,reg", ARCADE_CARS, "r2")
    b.branch("blt", "done")
    b.emit("sub.w imm,reg", ARCADE_CARS, "r2")          # k = n - 16
    b.emit("mov.w imm,reg", 1, "r4")                    # m + 1
    b.label("mod")
    b.emit("cmp.w imm,reg", ARCADE_CARS - 1, "r2")
    b.branch("blt", "modded")
    b.emit("sub.w imm,reg", ARCADE_CARS - 1, "r2")
    b.emit("add.w imm,reg", 1, "r4")
    b.branch("br", "mod")
    b.label("modded")                                   # r2 = k mod 15: the record is r2 + 1
    b.emit("add.w imm,reg", 1, "r2")
    b.emit("shl.w imm,reg", 5, "r2")
    b.emit("mov.w reg,reg", "r0", "r3")
    b.emit("sub.w reg,reg", "r2", "r3")                 # r3 = the table (record 0)
    b.emit("mov.w imm,reg", 0, "r2")                    # the highest start point of the records 1 to 15
    b.emit("mov.w imm,reg", ARCADE_CARS - 1, "r5")
    b.label("each")
    b.emit("add.w imm,reg", 0x20, "r3")
    b.emit("cmp.w disp[reg],reg", 0x18, "r3", "r2")
    b.branch("bge", "lower")
    b.emit("mov.w disp[reg],reg", 0x18, "r3", "r2")
    b.label("lower")
    b.emit("sub.w imm,reg", 1, "r5")
    b.branch("bne", "each")
    b.emit("add.w imm,reg", 2, "r2")
    b.emit("mul.w reg,reg", "r4", "r2")
    b.emit("add.w reg,reg", "r2", "r1")
    b.label("done")
    for r in ("r5", "r4", "r3", "r2"):
        b.emit("pop reg", r)
    b.emit("mov.h reg,disp[reg]", "r1", 0xA6, "r25")
    b.emit("rsr")
    return b.bytes()


def driver_routine(base: int) -> bytes:
    """test1 R0, DRIVER_BITS for the car number in R0, with Z set (no person) for 32 and up: the word has 32 bits."""
    b = Block(base)
    b.emit("cmp.w imm,reg", 32, "r0")
    b.branch("bge", "none")
    b.raw(bytes.fromhex("8700f3") + struct.pack("<I", DRIVER_BITS))      # test1 R0, 40D833
    b.emit("rsr")
    b.label("none")
    b.emit("cmp.w reg,reg", "r0", "r0")                    # Z = 1, CY = 0: as test1 of a clear bit
    b.emit("rsr")
    return b.bytes()


def place_routine(base: int) -> bytes:
    """The place of the end screen of a race (FC2346): R10 = the player's place (from 0), and the flags of the arcade's
    `cmp.w 501114, R10`, for its `bge` that leaves the routine. A place of 20 or more leaves it too: the routine's digit
    tables have the places 1 to 19 only, and a higher place reads a pointer past them (a crash in a cup of 40 cars)."""
    b = Block(base)
    b.emit("movz.bw disp[reg],reg", 0x123, "r19", "r10")
    b.emit("cmp.w imm,reg", BIG_PLACES, "r10")
    b.branch("blt", "drawn")
    b.emit("cmp.w imm,reg", 0, "r10")                      # (R10 >= 19: the flags of "greater or equal")
    b.emit("rsr")
    b.label("drawn")
    b.emit("cmp.w abs,reg", COUNT_CELLS[0], "r10")
    b.emit("rsr")
    return b.bytes()


def count_routine(base: int = COUNT_CODE) -> bytes:
    """The car count from COUNT_CELL into the two count cells: 16 when the cell is below MIN_CARS or above MAX_CARS."""
    b = Block(base)
    b.emit("push reg", "r0")
    b.emit("movz.bw abs,reg", COUNT_CELL, "r0")
    b.emit("cmp.w imm,reg", MIN_CARS, "r0")
    b.branch("blt", "arcade")
    b.emit("cmp.w imm,reg", MAX_CARS, "r0")
    b.branch("ble", "store")
    b.label("arcade")
    b.emit("mov.w imm,reg", ARCADE_CARS, "r0")
    b.label("store")
    b.emit("mov.b reg,abs", "r0", COUNT_CELLS[0])
    b.emit("sub.w imm,reg", 1, "r0")
    b.emit("mov.b reg,abs", "r0", COUNT_CELLS[1])
    b.emit("pop reg", "r0")
    b.emit("rsr")
    return b.bytes()


def entries(rs: RomSet) -> list[tuple[int, int, int, int, int]]:
    """The arcade's object table: (flags, id, size, handler, cell) for each entry."""
    off = TABLE - V60_BOOT
    return [struct.unpack_from("<IBxIII", rs.boot, off + ENTRY * i) for i in range(ENTRIES)]


def check_arcade(rs: RomSet) -> list[tuple[int, int, int, int, int]]:
    """The table, after a check that it is the arcade's: the count, the cars and the end of the objects."""
    boot = rs.boot
    if struct.unpack_from("<I", boot, COUNT - V60_BOOT)[0] != ENTRIES:
        raise PatchError(f"the object count at {COUNT:#x} is not {ENTRIES}")
    if boot[SITE - V60_BOOT:SITE - V60_BOOT + len(SITE_BYTES)] != SITE_BYTES:
        raise PatchError(f"the object table's reader at {SITE:#x} is not the arcade's code")
    table = entries(rs)
    at = OBJECTS
    for i, (flags, ident, size, handler, cell) in enumerate(table):
        if FIRST_CAR <= i < FIRST_CAR + ARCADE_CARS:
            car = i - FIRST_CAR
            if at != CARS_RAM + STEP * car or size != STEP or ident != car or handler != (0xFE8925 if car == 0 else CAR_HANDLER):
                raise PatchError(f"entry {i} is not the arcade's car {car}")
        if i == FIRST_CAR + ARCADE_CARS and at != AFTER_CARS:
            raise PatchError(f"the first object after the cars is at {at:#x}, not {AFTER_CARS:#x}")
        at += size
    if at != OBJECTS_END:
        raise PatchError(f"the objects end at {at:#x}, not {OBJECTS_END:#x}")
    return table


def new_table(table: list[tuple[int, int, int, int, int]]) -> list[tuple[int, int, int, int, int]]:
    """The table with MAX_CARS cars in one block from 400D00, and the objects after them moved to MOVED_TO."""
    last = FIRST_CAR + ARCADE_CARS - 1
    flags, _, _, handler, cell = table[last]
    added = [(flags, car, STEP, handler, cell) for car in range(ARCADE_CARS, MAX_CARS)]
    last_car_at = CARS_RAM + STEP * (MAX_CARS - 1)
    added[-1] = (*added[-1][:2], (MOVED_TO - last_car_at) & 0xFFFFFFFF, *added[-1][3:])
    return table[:last + 1] + added + table[last + 1:]


def install_more_cars(rs: RomSet) -> tuple[RomSet, str]:
    """A new RomSet with room for MAX_CARS cars, and a line for the build report. PatchError when the table or its reader
    is not the arcade's, the block is not erased, or the moved objects reach the storm's RAM."""
    table = new_table(check_arcade(rs))
    image = b"".join(struct.pack("<IBxIII", *e) for e in table)
    if len(image) > BLOCK_BYTES:
        raise PatchError(f"the object table ({len(image)} bytes) does not fit its block ({BLOCK_BYTES})")
    if MOVED_TO + (OBJECTS_END - AFTER_CARS) > STORM_RAM:
        raise PatchError("the moved objects reach the storm's RAM")
    if CARS_RAM + STEP * MAX_CARS > OBJECTS_END:
        raise PatchError("the car block does not fit in the room of the moved objects")
    off = BLOCK - V60_PROGRAM
    if len(rs.program) < off + BLOCK_BYTES:
        raise PatchError("the object table needs the program ROM's second megabyte (RomSet.with_room(program=True))")
    if any(x != 0xFF for x in rs.program[off:off + BLOCK_BYTES]):
        raise PatchError(f"the object table's block at {BLOCK:#x} is not erased")
    out = dataclasses.replace(rs)
    program = bytearray(out.program)
    program[off:off + len(image)] = image
    object.__setattr__(out, "program", bytes(program))
    boot = bytearray(out.boot)
    struct.pack_into("<I", boot, COUNT - V60_BOOT, len(table))
    object.__setattr__(out, "boot", bytes(boot))
    patch_span(out, SITE, bytes.fromhex("2d33f4") + struct.pack("<I", BLOCK), len(SITE_BYTES))   # mov.w #BLOCK, R19
    if out.boot[COUNT_SITE - V60_BOOT:COUNT_SITE - V60_BOOT + len(COUNT_SITE_BYTES)] != COUNT_SITE_BYTES:
        raise PatchError(f"the car count's site at {COUNT_SITE:#x} is not the arcade's code")
    for at, was, name in [(ORDER_SITE, ORDER_SITE_BYTES, "start order"), (RECORD_SITE, RECORD_SITE_BYTES, "car record"),
                          (START_SITE, START_SITE_BYTES, "start point"), (PLACE_SITE, PLACE_SITE_BYTES, "end place")] + \
                         [(a, None, "pass sound") for a in SOUND_SITES] + \
                         [(a, None, "driver bit") for a in DRIVER_SITES]:
        have = out.boot[at - V60_BOOT:at - V60_BOOT + max(8, len(was or b""))]
        if was is not None and have[:len(was)] != was:
            raise PatchError(f"the {name} site at {at:#x} is not the arcade's code")
        if name == "pass sound" and (have[:4] != bytes.fromhex("1b60c0f2") or at + struct.unpack_from("<i", have, 4)[0] != SOUND_TABLE):
            raise PatchError(f"the pass sound site at {at:#x} is not the arcade's code")
        if name == "driver bit" and (have[:3] != bytes.fromhex("8700f2") or at + struct.unpack_from("<i", have, 3)[0] != DRIVER_BITS):
            raise PatchError(f"the driver bit site at {at:#x} is not the arcade's code")
    if out.boot[SORT_SITE - V60_BOOT:SORT_SITE - V60_BOOT + len(SORT_SITE_BYTES)] != SORT_SITE_BYTES:
        raise PatchError(f"the rank sort's site at {SORT_SITE:#x} is not the arcade's code")
    if out.boot[PASS_SITE - V60_BOOT:PASS_SITE - V60_BOOT + len(PASS_SITE_BYTES)] != PASS_SITE_BYTES:
        raise PatchError(f"the pass sound's test at {PASS_SITE:#x} is not the arcade's code")
    sounds = out.boot[SOUND_TABLE - V60_BOOT:SOUND_TABLE - V60_BOOT + 2 * ARCADE_CARS]
    at_of, image = {}, b""
    for name, make in (("count", count_routine), ("record", record_routine), ("start", start_routine), ("driver", driver_routine),
                       ("place", place_routine)):
        at_of[name] = COUNT_CODE + len(image)
        image += make(at_of[name])
    image += bytes(-len(image) % 4)
    at_of["sounds"] = COUNT_CODE + len(image)
    image += b"".join(sounds[2 * (k % ARCADE_CARS):2 * (k % ARCADE_CARS) + 2] for k in range(MAX_CARS))
    off = COUNT_CODE - V60_PROGRAM
    if any(x != 0xFF for x in out.program[off:off + COUNT_CODE_BYTES]) or len(image) > COUNT_CODE_BYTES:
        raise PatchError(f"the car count's block at {COUNT_CODE:#x} is not erased, or the routines do not fit it")
    program = bytearray(out.program)
    program[off:off + len(image)] = image
    object.__setattr__(out, "program", bytes(program))
    for site, was, name in ((COUNT_SITE, COUNT_SITE_BYTES, "count"), (RECORD_SITE, RECORD_SITE_BYTES, "record"),
                            (START_SITE, START_SITE_BYTES, "start"), (PLACE_SITE, PLACE_SITE_BYTES, "place")) + \
                           tuple((a, b"\0" * 7, "driver") for a in DRIVER_SITES):
        call = Block(site)
        call.emit("jsr abs", at_of[name])
        patch_span(out, site, call.bytes(), len(was))
    patch_span(out, ORDER_SITE, bytes.fromhex("2d2af4") + struct.pack("<I", ARCADE_CARS), len(ORDER_SITE_BYTES))   # mov.w #10, R10
    for site in SOUND_SITES:
        patch_span(out, site, bytes.fromhex("1b60c0f2") + struct.pack("<i", at_of["sounds"] - site), 8)
    dec_at = SORT_SITE + 7
    patch_span(out, dec_at, bytes([0x6A, SORT_LOOP - dec_at]), 2)   # br SORT_LOOP in the place of dec.w R0
    be_at = PASS_SITE + 3                                               # (step 6) cmp.w R14, R15; be PASS_SKIP
    patch_span(out, PASS_SITE, bytes.fromhex("bc4e6f") + bytes([0x64, PASS_SKIP - be_at]), len(PASS_SITE_BYTES))
    return out, (f"more cars: room for {MAX_CARS} cars from {CARS_RAM:#x}, the {ENTRIES - FIRST_CAR - ARCADE_CARS} objects "
                 f"after them at {MOVED_TO:#x}, {len(table)} objects (table at {BLOCK:#x}); the count of a race of one cabinet from "
                 f"{COUNT_CELL:#x}, {MIN_CARS} to {MAX_CARS}; cars 16 to 39 take the records of cars 1 to 15, in blocks ahead of the "
                 f"arcade grid (routines at {COUNT_CODE:#x})")
