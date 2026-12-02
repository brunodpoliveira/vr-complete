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
COUNT_CODE, COUNT_CODE_BYTES = 0x32A000, 0x100      # the routine: program ROM, after the table's block


def count_routine(base: int = COUNT_CODE) -> bytes:
    """The car count from COUNT_CELL into the two count cells: 16 when the cell is below 16 or above MAX_CARS."""
    b = Block(base)
    b.emit("push reg", "r0")
    b.emit("movz.bw abs,reg", COUNT_CELL, "r0")
    b.emit("cmp.w imm,reg", ARCADE_CARS, "r0")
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
    code, off = count_routine(), COUNT_CODE - V60_PROGRAM
    if any(x != 0xFF for x in out.program[off:off + COUNT_CODE_BYTES]) or len(code) > COUNT_CODE_BYTES:
        raise PatchError(f"the car count's block at {COUNT_CODE:#x} is not erased, or the routine does not fit it")
    program = bytearray(out.program)
    program[off:off + len(code)] = code
    object.__setattr__(out, "program", bytes(program))
    call = Block(COUNT_SITE)
    call.emit("jsr abs", COUNT_CODE)
    patch_span(out, COUNT_SITE, call.bytes(), len(COUNT_SITE_BYTES))
    return out, (f"more cars: room for {MAX_CARS} cars from {CARS_RAM:#x}, the {ENTRIES - FIRST_CAR - ARCADE_CARS} objects "
                 f"after them at {MOVED_TO:#x}, {len(table)} objects (table at {BLOCK:#x}); the count of a race of one cabinet from "
                 f"{COUNT_CELL:#x}, 16 to {MAX_CARS} (routine at {COUNT_CODE:#x})")
