"""Cars stage 0, the polygon RAM spike (docs/superpowers/plans/2026-11-27-cars-stage-0-polyram.md; spec S4): a payload of polygon
objects stored in a data bank is copied into polygon RAM at every course load, and named object-record pointers are pointed at
records that name the copies, so the game draws those objects from polygon RAM with its own draw code ([M] §7.3: an object record
whose `poly_adr` has bit 0x800000 is read from polygon RAM).

HOW THE COPY RUNS. The game hands a display list to the renderer with its submit 0xff96d0 (the end marker at [0x5017f4], bit 3 of
the list control toggled), called once a pass by the main loop at 0xfe122f; MAME renders that list at every screen update until
the next submit, and executes its uploads (command 0x05: `5`, a polygon-RAM word address, a length, the words) at each. The loader
takes that call's place (HOOK_SITE): when the next-mode byte 0x501139 reads 0x11 (LOCK_MODE: the pass in which the select screen
has locked the course; the next pass is the course load, then the race's first logic frame), it maps the payload's data bank
(interrupts masked by the carrier's own pair: the vblank handler reads the bank window), writes one upload a payload piece at
[0x5017f4] with `movcu.h` (the carrier's copy, at most carrier.CHUNK halfwords a piece), maps bank 0 back (the select screens'
bank, the bank register's last value in every measured lock pass), and submits. In every other pass it only tests the byte and
submits. MAME executes the uploads at every screen update from the lock pass's submit to the load's first submit, and again after
the load's second (frames L+1, L+2, L+3, L+5, L+6, L the lock pass's; the first car list at L+7): before the race's first car list,
from the lock pass alone; nothing of the load or the race moves (the findings, docs/spike/2026-11-phase95-cars-polyram-findings.md).

THE BLOCK (layout's "polyram loader"): the object table (rows of three words: the piece's source in the bank window, its
polygon-RAM word address, its length in words; a zero row ends it), the RAM object records (16 bytes: `poly_adr` = the copy's
address, the colour list of the record the redirected pointer named, the payload object's records, 0; a zero record ends them),
then the loader's code. The payload's words lie in layout's "polyram payload" (data bank 1), the copies from POLY_RAM's start.

THE SPIKE'S TEST PAYLOADS (SPIKES; installed only when a test asks, through the `polyram_spike` argument of tests/pack_sets.py's
`built`, which calls `install_spike` on a set without the cars; `cars.install_cars` has no such argument): the F-1's own objects read
from the built set's polygon ROM at build time (arcade data into the arcade set, never into the repository). "f1_bodies": the
player's body and cockpit body, Island's car table row 0 pointed at their copies (+0x00 and +0x04, the player's `+0xac` and
`+0x18`, at the body's; +0x08, `+0xa2`, which the cockpit view draws, at the cockpit body's). "f1_full": the F-1's objects of
the caps table (spec S3: body, cockpit body, four wheels, shadow, opponent near body, eight wheel-set frames, far body) taken in
that order and cut to SPIKE_FULL_WORDS (one car at the caps: 1 451 records of 10 words), Island's and Beltway's row 0 pointed at
the body's copy."""
from __future__ import annotations

import dataclasses
import struct
from dataclasses import dataclass

from vrtools.arcade.cars import layout
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.v60asm import Block
from vrtools.arcade.weather.carrier import BANKREG, CHUNK, IRQ_OFF, IRQ_ON, LIST_PTR

HOOK_SITE = 0xFE122F                    # the main loop's `jsr FF96D0[abs]`: the pass's list submit
SUBMIT = 0xFF96D0
HOOK_PATTERN = bytes.fromhex("e8f3") + struct.pack("<I", SUBMIT)
NEXT_MODE = 0x501139                    # the game's next-mode byte
LOCK_MODE = 0x11                        # set by the select screen in the pass that locks the course (the load is the next pass)
SELECT_BANK = 0x01                      # bank 0 at the window: the select screens' (the bank register's value at every lock measured)
UPLOAD = 0x05                           # list command: polygon-RAM upload
LIST_BYTES = 0x10000                    # one display list
GAME_ROOM = 0x800                       # kept for the game's own entries in the lock pass's list (44 bytes measured)
SAVE = 0x1F | (3 << 27)                 # R0-R4, R27, R28 (movcu.h leaves R27 / R28 at the ends)
ROW, RECORD = 12, 16


@dataclass(frozen=True)
class PolyObject:
    """One polygon object: its words as the polygon ROM holds them (little-endian 32-bit words, the end marker included) and the
    records the game counts for it (an object record's third word: the frame budget's count)."""
    name: str
    words: bytes
    records: int

    def __post_init__(self):
        if not self.words or len(self.words) % 4:
            raise PatchError(f"the polygon object {self.name!r}: {len(self.words)} bytes, not a whole number of words")


def place(payload: list[PolyObject]) -> list[tuple[int, int, int]]:
    """(payload index, polygon-RAM word address, words) of every piece: the objects one after the other from POLY_RAM's start,
    each cut into pieces of at most CHUNK halfwords (one upload each)."""
    out, at = [], layout.POLY_RAM[0]
    for k, obj in enumerate(payload):
        n = len(obj.words) // 4
        for off in range(0, n, CHUNK // 2):
            out.append((k, at + off, min(CHUNK // 2, n - off)))
        at += n
    return out


def _starts(payload: list[PolyObject]) -> list[int]:
    out, at = [], layout.POLY_RAM[0]
    for obj in payload:
        out.append(at)
        at += len(obj.words) // 4
    return out


def loader_code(at: int, table: int, bank: int, list_need: int) -> Block:
    """The loader at `at` (the hook site's callee): the lock pass's copy of the object table at `table` from data bank `bank`
    into the list (`list_need` bytes of uploads), else nothing; then the game's submit."""
    b = Block(at)
    b.emit("cmp.b imm,abs", LOCK_MODE, NEXT_MODE)
    b.branch("be", "copy")
    b.emit("jmp abs", SUBMIT)                           # every other pass: the submit, as before
    b.label("copy")
    b.emit("pushm imm", SAVE)
    b.emit("mov.w abs,reg", LIST_PTR, "r1")
    b.emit("mov.w reg,reg", "r1", "r2")
    b.emit("and.w imm,reg", LIST_BYTES - 1, "r2")       # the list's bytes used so far
    b.emit("cmp.w imm,reg", LIST_BYTES - 4 - list_need, "r2")
    b.branch("bgt", "out")                              # no room for the uploads and the end marker: no copy (never measured)
    b.raw(IRQ_OFF)
    b.emit("mov.b imm,abs", (bank << 4) | 1, BANKREG)
    b.emit("mov.w imm,reg", table, "r4")
    b.label("next")
    b.emit("mov.w [reg],reg", "r4", "r0")               # the piece's source (0 ends the table)
    b.emit("cmp.w imm,reg", 0, "r0")
    b.branch("be", "done")
    b.emit("mov.w imm,disp[reg]", UPLOAD, 0, "r1")
    b.emit("mov.w disp[reg],reg", 4, "r4", "r2")
    b.emit("mov.w reg,disp[reg]", "r2", 4, "r1")        # its polygon-RAM address
    b.emit("mov.w disp[reg],reg", 8, "r4", "r3")
    b.emit("mov.w reg,disp[reg]", "r3", 8, "r1")        # its length in words
    b.emit("add.w imm,reg", 12, "r1")
    b.emit("shl.w imm,reg", 1, "r3")                    # halfwords
    b.emit("movcu.h [reg],reg,[reg],reg", "r0", "r3", "r1", "r3")
    b.emit("mov.w reg,reg", "r27", "r1")                # the destination's end
    b.emit("add.w imm,reg", ROW, "r4")
    b.branch("br", "next")
    b.label("done")
    b.emit("mov.w reg,abs", "r1", LIST_PTR)
    b.emit("mov.b imm,abs", SELECT_BANK, BANKREG)
    b.raw(IRQ_ON)
    b.label("out")
    b.emit("popm imm", SAVE)
    b.emit("jmp abs", SUBMIT)
    return b


def _u32(region: bytes, off: int) -> int:
    return struct.unpack_from("<I", region, off)[0]


def install_loader(rs: RomSet, payload: list[PolyObject], *, redirect: dict[int, int]) -> RomSet:
    """`rs` with the loader (module docstring): `payload` stored in the payload block, copied to polygon RAM at every course load;
    `redirect` maps the program-ROM address of a 32-bit cell that holds an object record's address to the index of the payload
    object it shall name instead (a RAM object record in the loader block: the copy's address, the colour list of the record the
    cell held, the object's records). PatchError, `rs` untouched, when a block is not free (layout.check), the hook site holds other
    bytes, the payload does not fit its block, polygon RAM's first MB or one list beside the game's own entries, or a cell is not
    in the program ROM, holds no program-ROM record, or names no payload object."""
    layout.check(rs, layout.SPIKE_TABLE)
    site = layout.block("the list submit call")
    if rs.boot[site.start - V60_BOOT:site.start - V60_BOOT + site.size] != HOOK_PATTERN:
        raise PatchError(f"the cars' hook site {site.start:#x} holds other bytes than the game's submit call")
    if not payload:
        raise PatchError("the polygon RAM loader needs a payload")
    pieces, starts = place(payload), _starts(payload)
    words = sum(len(o.words) // 4 for o in payload)
    code_at, bank_block = layout.block("polyram loader"), layout.block("polyram payload")
    if layout.POLY_RAM[0] + words > layout.POLY_RAM[1]:
        raise PatchError(f"the payload's {words} words reach past polygon RAM's first MB")
    if 4 * words > bank_block.size:
        raise PatchError(f"the payload's {4 * words} bytes do not fit the payload block ({bank_block.size})")
    list_need = sum(ROW + 4 * n for _, _, n in pieces)
    if list_need + GAME_ROOM + 4 > LIST_BYTES:
        raise PatchError(f"the payload's uploads take {list_need} bytes of a list: with the game's {GAME_ROOM} they exceed one list")
    # the RAM object records, one per (payload object, colour list)
    records, cells = [], {}
    for cell, k in sorted(redirect.items()):
        if not (V60_PROGRAM <= cell < V60_PROGRAM + len(rs.program)) or not 0 <= k < len(payload):
            raise PatchError(f"the redirect {cell:#x} -> {k}: not a program-ROM cell or not a payload object")
        old = _u32(rs.program, cell - V60_PROGRAM)
        if not V60_PROGRAM <= old < V60_PROGRAM + len(rs.program) - RECORD:
            raise PatchError(f"the redirected cell {cell:#x} holds {old:#x}, not a program-ROM object record")
        rec = (starts[k], _u32(rs.program, old - V60_PROGRAM + 4), payload[k].records)
        if rec not in records:
            records.append(rec)
        cells[cell] = rec
    table = code_at.start
    rec_at = table + ROW * (len(pieces) + 1)
    rec_at = (rec_at + 15) // 16 * 16
    code_start = rec_at + RECORD * (len(records) + 1)
    data = b"".join(o.words for o in payload)
    src = [bank_block.start + 4 * sum(len(o.words) // 4 for o in payload[:k]) + 4 * (adr - starts[k]) for k, adr, _ in pieces]
    rows = b"".join(struct.pack("<3I", s, adr, n) for s, (_, adr, n) in zip(src, pieces)) + bytes(ROW)
    recs = b"".join(struct.pack("<4I", poly, tex, n, 0) for poly, tex, n in records) + bytes(RECORD)
    code = loader_code(code_start, table, layout.BANK, list_need).bytes()
    blob = rows + b"\xff" * (rec_at - table - len(rows)) + recs + code
    if len(blob) > code_at.size:
        raise PatchError(f"the loader block holds {len(blob)} bytes, {code_at.size} at most")
    program, boot, rdata = bytearray(rs.program), bytearray(rs.boot), bytearray(rs.data)
    program[table - V60_PROGRAM:table - V60_PROGRAM + len(blob)] = blob
    for cell, rec in cells.items():
        program[cell - V60_PROGRAM:cell - V60_PROGRAM + 4] = struct.pack("<I", rec_at + RECORD * records.index(rec))
    off = layout.BANK * layout.BANK_SIZE + bank_block.start - layout.WINDOW
    rdata[off:off + len(data)] = data
    boot[site.start - V60_BOOT:site.start - V60_BOOT + site.size] = bytes.fromhex("e8f3") + struct.pack("<I", code_start)
    return dataclasses.replace(rs, program=bytes(program), boot=bytes(boot), data=bytes(rdata))


# ---- reading an installed loader back (the tests) ------------------------------------------------------------------------------
def _rows(rs: RomSet) -> list[tuple[int, int, int]]:
    at, out = layout.block("polyram loader").start - V60_PROGRAM, []
    while True:
        s, adr, n = struct.unpack_from("<3I", rs.program, at)
        if s in (0, 0xFFFFFFFF):
            return out
        out.append((s, adr, n))
        at += ROW


def uploads_of(rs: RomSet) -> list[tuple[int, int, int]]:
    """(polygon-RAM word address, words, the words' 32-bit sum) of every upload the loader installed in `rs` makes."""
    out = []
    for s, adr, n in _rows(rs):
        off = layout.BANK * layout.BANK_SIZE + s - layout.WINDOW
        out.append((adr, n, sum(struct.unpack_from(f"<{n}I", rs.data, off)) & 0xFFFFFFFF))
    return out


def ram_records(rs: RomSet) -> list[tuple[int, int, int]]:
    """(poly_adr, tex_adr, records) of every RAM object record of the loader installed in `rs`."""
    at = layout.block("polyram loader").start - V60_PROGRAM + ROW * (len(_rows(rs)) + 1)
    at = (at + 15) // 16 * 16
    out = []
    while True:
        poly, tex, n, _ = struct.unpack_from("<4I", rs.program, at)
        if poly == 0:
            return out
        out.append((poly, tex, n))
        at += RECORD


# ---- the spike's test payloads -------------------------------------------------------------------------------------------------
# The F-1's object records of the caps table (spec S3), as the recon names them ([M] §10): addresses only.
F1_OBJECTS = (("body", 0x2E0BC0), ("cockpit body", 0x2E9630), ("wheel FL", 0x2E05D0), ("wheel FR", 0x2E05F0),
              ("wheel RL", 0x2E05C0), ("wheel RR", 0x2E05E0), ("shadow", 0x2E06A0), ("opponent near", 0x2E0BF0),
              *((f"wheel set {k}", 0x2E0620 + 0x10 * k) for k in range(8)), ("opponent far", 0x2E0C10))
F1_BODY, F1_COCKPIT = 0x2E0BC0, 0x2E9630
SPIKE_FULL_WORDS = 14_510               # one car at the caps: 1 451 records of 10 words
# the payload -> (the menu entries whose car table row 0 is redirected, {the row's offset: (the F-1 record it holds, payload index)})
SPIKES = {"f1_bodies": ((3,), {0x00: (F1_BODY, 0), 0x04: (F1_BODY, 0), 0x08: (F1_COCKPIT, 1)}),
          "f1_full": ((3, 5), {0x00: (F1_BODY, 0), 0x04: (F1_BODY, 0)})}


def f1_object(rs: RomSet, name: str, record: int) -> PolyObject:
    """The F-1's object behind the program-ROM object record `record`, read from `rs`'s polygon ROM."""
    from vrtools.arcade.polyrom import decode_object
    poly, _tex, n, _ = struct.unpack_from("<4I", rs.program, record - V60_PROGRAM)
    obj = decode_object(rs.polygons, poly)              # to its end marker, which the copy must carry
    if len(obj.records) != n:
        raise PatchError(f"the F-1's {name} at {record:#x}: {len(obj.records)} records in the polygon ROM, {n} in its record")
    return PolyObject(name, rs.polygons[4 * poly:4 * (poly + obj.word_count)], n)


def f1_polys(rs: RomSet) -> list[int]:
    """The `poly_adr` of every F-1 object of F1_OBJECTS in `rs` (the logger's car objects)."""
    return [struct.unpack_from("<I", rs.program, rec - V60_PROGRAM)[0] for _, rec in F1_OBJECTS]


def spike_payload(rs: RomSet, kind: str) -> list[PolyObject]:
    """The test payload `kind` (SPIKES) read from `rs`: "f1_bodies" the body and the cockpit body; "f1_full" the F-1's objects of
    F1_OBJECTS in order,
    repeated as needed and cut to SPIKE_FULL_WORDS (the cut object is never drawn)."""
    objs = [f1_object(rs, n, r) for n, r in F1_OBJECTS]
    if kind == "f1_bodies":
        return objs[:2]
    if kind != "f1_full":
        raise PatchError(f"no polygon RAM spike payload {kind!r} (known: {', '.join(SPIKES)})")
    out, left, k = [], SPIKE_FULL_WORDS, 0
    while left:
        o = objs[k % len(objs)]
        n = min(left, len(o.words) // 4)
        out.append(o if n == len(o.words) // 4 else PolyObject(f"{o.name} (cut)", o.words[:4 * n], o.records))
        left, k = left - n, k + 1
    return out


def install_spike(rs: RomSet, kind: str) -> RomSet:
    """The loader with the test payload `kind` (SPIKES): in each of its entries' race blob, the car table row 0's cells SPIKES names
    pointed at their payload objects' copies; PatchError when a cell does not hold the F-1 record SPIKES says it holds."""
    from vrtools.arcade.directory import CARS_OFFSET, decode_directory
    payload = spike_payload(rs, kind)
    d = decode_directory(rs)
    entries, cells = SPIKES[kind]
    redirect = {}
    for e in entries:
        for off, (record, k) in cells.items():
            cell = d[e].race + CARS_OFFSET + off
            if not d[e].race or _u32(rs.program, cell - V60_PROGRAM) != record:
                raise PatchError(f"entry {e} ({d[e].name}): its car table's row 0 +{off:#x} does not hold {record:#x} ({cell:#x})")
            redirect[cell] = k
    return install_loader(rs, payload, redirect=redirect)
