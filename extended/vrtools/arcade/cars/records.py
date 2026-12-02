"""Cars stage 5: a best time remembers the car that set it (docs/superpowers/plans/2026-11-27-cars-stage-5-field.md section 6; spec
section 7; the owner: "Shared tables, car shown (Recommended)"). The tables stay v0.5's (one per course and direction, the battery RAM's
layout, size and tag unchanged; RAIN still records nothing: the weather's gate).

WHERE THE CAR IS. An entry's byte +0xe, the high half of +0xc, which the game's insert writes as the player's +0x171 zero-extended
(0 in every entry a race wrote, 0xff in a default entry, whose +0xc is -1). The car of an entry is that byte when it is 1..4, else the
F-1 (`car_of`): every entry v0.5 wrote reads as the F-1, and the new set writes nothing for the F-1, so its F-1 entries are v0.5's
byte for byte. v0.5 never reads +0xc (its page prints the name, the time and +8's picture), so a battery RAM of the new set shows in
v0.5 as v0.5 shows any entry; the insert's sort moves whole words, so the byte moves with its entry.

HOW IT IS WRITTEN (`emit_mark`, hook A's index != 0 path, no instruction on index 0's): in the race's end modes, each pass, when the
record flag 0x5018fc bit 0 is set (cleared at every finished race before the record test, set after an insert) and the entry the
table's slot names ([[0x501918]]: the insert writes the new entry's address there) holds this race's time [0x501168] at +0x10, its
+0xe := the index. Idempotent; a stale flag (an earlier race's) fails the time test.

THE RANKING PAGE'S MARK (`page_code`). The row printer's call of the view's picture (PAGE_SITE, `jsr 0xff9436[PC]`) becomes `jsr
mark` (the same length): the picture one column right of its place, then the entry's car's MARK (two letters) printed with the game's string printer (0xffe8fb,
the ranking font, the time's colour) at MARK_AT in the row, between the time and the picture (the row's layer shows columns 8..53). Every row shows its car, the F-1's too; the name entry's
table and the attract's pages share the row printer."""
from __future__ import annotations

import dataclasses
import struct

from vrtools.arcade.cars import layout
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import V60_BOOT, RomSet
from vrtools.arcade.v60asm import Block, asm

PAGE_SITE = layout.PAGE_SITE[1]          # the row printer's `jsr FF9436[PC]` (the view's picture), 6 bytes
PICTURE = 0xFF9436                       # the picture's blit (R0 the map, R1 the place)
STRING = 0xFFE8FB                        # the string printer: call with (string, place, colour) on the stack
# The row's layer shows columns 8..53 only (measured: out/p95/stage5/runs/vis1, words written at columns 0..56); the time ends at
# column 38 and the view's picture takes columns 43..52: the picture moves one column right (PICTURE_SHIFT, to 44..53, the layer's
# last) and the mark, two letters, takes columns 40..43 (one column after the time)
MARK_AT = 0x50                           # the mark's place in the row (bytes from the row's base R11: column 40)
PICTURE_SHIFT = 2                        # the picture's place moved one column right (R1, bytes)
COLOUR = 0x8200                          # the time's colour (the row printer's `movz.hw #8200, [-SP]`)
MARKS = ("F1", "70", "PR", "CP", "CL")   # by index (screen.NAMES order): two letters of the ranking font
CAR_BYTE_IN_ENTRY = 0x0E
RECORD_FLAG, SLOT_RAM, RACE_TIME = 0x5018FC, 0x501918, 0x501168
END_MODES = (0x15, 0x1F)                 # the race's end: the goal, the results, the record, the name entry
MODE = 0x501138


def car_of(entry: bytes) -> int:
    """The car of a 24-byte ranking entry: its byte +0xe when it is 1..4, else 0 (the F-1: every entry v0.5 wrote)."""
    v = entry[CAR_BYTE_IN_ENTRY]
    return v if 1 <= v < len(MARKS) else 0


def emit_mark(b: Block, out: str) -> None:
    """Hook A's `a_mark` (index != 0, the race's end modes; saves what it uses): the record's entry gets the index at +0xe when the
    record flag is set and the slot's entry holds this race's time. Then to `out`."""
    b.label("a_mark")
    b.emit("pushm imm", 0x3)
    b.emit("movz.bw abs,reg", RECORD_FLAG, "r0")
    b.emit("and.w imm,reg", 1, "r0")
    b.branch("be", "m_out")
    b.emit("mov.w abs,reg", SLOT_RAM, "r1")
    b.emit("mov.w [reg],reg", "r1", "r1")                    # the record's entry
    b.emit("mov.w abs,reg", RACE_TIME, "r0")
    b.emit("cmp.w reg,disp[reg]", "r0", 0x10, "r1")
    b.branch("bne", "m_out")
    b.emit("movz.bw abs,reg", layout.CAR_BYTE, "r0")
    b.emit("mov.b reg,disp[reg]", "r0", CAR_BYTE_IN_ENTRY, "r1")
    b.label("m_out")
    b.emit("popm imm", 0x3)
    b.branch("br", out)


def page_code(at: int, marks_at: int = 0) -> Block:
    """The ranking row's picture and mark ("mark") at `at`; `marks_at` the table of the five strings' addresses (the instruction's
    length does not depend on it)."""
    b = Block(at)
    b.label("mark")
    b.emit("pushm imm", (1 << 10) | (1 << 11))                # R10 the entry, R11 the row: the picture's blit may change them
    b.emit("add.w imm,reg", PICTURE_SHIFT, "r1")              # the picture one column right (the mark goes before it)
    b.emit("jsr abs", PICTURE)
    b.emit("popm imm", (1 << 10) | (1 << 11))
    b.emit("movz.bw disp[reg],reg", CAR_BYTE_IN_ENTRY, "r10", "r0")
    b.emit("cmp.w imm,reg", len(MARKS) - 1, "r0")
    b.branch("bnh", "k_car")                                  # 0..4 (unsigned): its own; anything else: the F-1
    b.emit("mov.w imm,reg", 0, "r0")
    b.label("k_car")
    b.emit("mov.w abs(reg),reg", marks_at, "r0", "r0")       # the car's string (the index scaled by the word)
    b.raw(bytes.fromhex("1da0f4") + struct.pack("<H", COLOUR) + b"\xbf")          # movz.hw #colour, [-SP]
    b.raw(bytes.fromhex("40a00b") + bytes([MARK_AT]) + b"\xbf")                   # movea.b MARK_AT[R11], [-SP]
    b.emit("push reg", "r0")                                                       # the string
    b.raw(bytes.fromhex("4980f3") + struct.pack("<I", STRING) + b"\x7f")           # call STRING, [SP]
    b.raw(bytes.fromhex("843fec"))                                                 # add.w #C, SP
    b.emit("rsr")
    return b


def page_bytes(at: int) -> tuple[bytes, dict[str, int]]:
    """`page_code` laid out: the code, then (word-aligned) the table of the five strings' addresses, then the strings
    (NUL-terminated); its labels with "marks" (the table)."""
    n = len(page_code(at)._layout()[0])
    marks_at = at + (n + 3) // 4 * 4
    strings, addrs, pos = bytearray(), [], marks_at + 4 * len(MARKS)
    for m in MARKS:
        addrs.append(pos + len(strings))
        strings += m.encode("ascii") + b"\x00"
    code, labels = page_code(at, marks_at)._layout()
    if len(code) != n:
        raise PatchError("the ranking mark's code changed length with its table's address")
    labels["marks"] = marks_at
    return code + b"\xff" * (marks_at - at - n) + struct.pack(f"<{len(MARKS)}I", *addrs) + bytes(strings), labels


def install(rs: RomSet, mark: int) -> RomSet:
    """`rs` with the row printer's picture call to `mark` (the routine `page_bytes` laid out, written by the cars install in "cars
    field"): PatchError, `rs` untouched, when the site is not the game's `jsr` of the picture."""
    raw = rs.boot[PAGE_SITE - V60_BOOT:PAGE_SITE - V60_BOOT + 6]
    if raw[:2] != bytes.fromhex("e8f2") or (PAGE_SITE + struct.unpack_from("<I", raw, 2)[0]) & 0xFFFFFFFF != PICTURE:
        raise PatchError(f"the ranking row printer's picture call ({PAGE_SITE:#x}) holds {raw.hex()}, not the game's")
    boot = bytearray(rs.boot)
    boot[PAGE_SITE - V60_BOOT:PAGE_SITE - V60_BOOT + 6] = asm("jsr abs", mark)
    return dataclasses.replace(rs, boot=bytes(boot))
