"""Cars stage 5: the field's pace and the race clock follow the car (docs/superpowers/plans/2026-11-27-cars-stage-5-field.md; spec
section 6: "their pace follows it by one factor per car", "The clock follows the car by one factor per car on the start time and the
extensions"). The factors are `tune.CarTune.pace` (K) and `.clock` (C); the F-1's are 1.0.

THE CELLS. layout.FIELD (right after the driving cells; hook B's one copy takes the slot cells, the driving cells and these at every
course load): +F_PACE K (f32); +F_BEND f32(2.847 K) and +F_SLOPE f32(6.7e-5 K) (the opponents' bend limit, 2.847 - 6.7e-5 x (...),
both terms K times the F-1's); +F_FORCE the opponents' force table's address (by km/h); +F_CLOCK C as 16.16 fixed point; +F_PIT the
pit lane's extension (the game's word x C, rounded); +F_PENDING 1 for a car (0 for the F-1): hook A's `a_scale` scales a load once.
Index 0's cells are the game's own values read from the set (the immediates as the sites hold them, the table the site names, the word
the pit's operand names), so with the F-1 every site reads what it read before.

THE SITES (`SITES`, in place: the same instruction, its operand's mode byte and four bytes changed): the opponents' working performance
when the target is past the cursor (0xfec742, `mov.w #f32, R0`), the bend limit's coefficient and its 2.847 (0xfec777, 0xfec78d, `mov.w
#f32, [R24]`), the opponents' force table (0xfed47f, `mov.w table[PC](R12), [R24]` -> `[cell](R12)`), and the pit lane's checkpoint
extension (0xfea43e, `add.w word[PC], 50116C[PC]` -> `add.w cell, 50116C[PC]`: the second operand's displacement is from the
instruction's start and does not move).

THE LOAD (`emit_scale`, in hook A's `a_load`: index != 0, the load's last pass, after the car setup): each opponent's (car number
1..15) base performance +0x3c, working performance +0x48 and speed +0x44 (the grid's rolling start) x K; the time record at
[0x501968] (the start time and the 23 extensions) copied to layout.FIELD_RECORD x C, the pointer moved to the copy, the clock
0x50116c (already set from the game's record) x C; the game's pointer is kept in layout.FIELD_SAVED and put back at the race's
end (`emit_restore`: the next load reads its start time through the pointer before the loader sets it). The opponents' working performance is then K times the F-1's on every path
(min(K bend, K base)), the weather's `opp` wet routine's 0.97 multiplies it in RAIN (the F-1's wet factor x the car's), and a set
without the weather has the same sites.

A CAR FASTER THAN THE F-1 (K > 1): the game's force table ends (0) below the speeds its fastest opponents would target; the car's cell
names its own table in "cars field", the game's stretched by K (entry v the game's entry int(v / K))."""
from __future__ import annotations

import dataclasses
import struct
from dataclasses import dataclass

from vrtools.arcade.cars import layout
from vrtools.arcade.cars.tune import TUNES, CarTune
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.v60asm import Block

F_PACE, F_BEND, F_SLOPE, F_FORCE, F_CLOCK, F_PIT, F_PENDING = 0x00, 0x04, 0x08, 0x0C, 0x10, 0x14, 0x18
AM_IMM, AM_PC32, AM_ABS, AM_DEFERRED = 0xF4, 0xF2, 0xF3, 0xFB
FORCE_ENTRIES = 512                                  # the force table by km/h
FIXED = 0x10000                                      # the clock factor's fixed point
TIME_POINTER, CLOCK = 0x501968, 0x50116C
RECORD_WORDS = 24                                    # the time record: the start time, 23 extensions
OPPONENTS = 15
SCALED = (0x3C, 0x44, 0x48)                          # an opponent's base performance, speed, working performance
RECORD_WORD_MAX = 0x3000                             # fix round 1 (d): every time record word the set holds is 1..this (read at
                                                     # the build: lay_out), so word x a clock factor's fixed point fits mul.w
GREEN_DROP = 3                                       # fix round 1 (c): a scaled start time is the game's or at least 3 counts lower
                                                     # (the tests' green: the countdown's first fall of 1 or 2 counts, COUNTDOWN_STEP)


@dataclass(frozen=True)
class Site:
    """A boot-ROM instruction of the field or the clock: `prefix`, the operand's mode byte (the game's `mode`) and its four bytes,
    then `suffix`; `cell` its field cell's offset."""
    name: str
    address: int
    prefix: bytes
    mode: int
    suffix: bytes
    cell: int

    @property
    def am(self) -> int:
        return len(self.prefix)

    @property
    def length(self) -> int:
        return len(self.prefix) + 5 + len(self.suffix)

    @property
    def indexed(self) -> bool:
        """A table read (`table[PC](Rx)`, the index byte ends the prefix): it becomes `[cell](Rx)`, the table at the cell's address;
        an immediate or a PC-relative word becomes the cell itself (absolute)."""
        return self.mode == AM_PC32 and len(self.prefix) == 3

    def new_bytes(self, suffix: bytes | None = None) -> bytes:
        return self.prefix + bytes([AM_DEFERRED if self.indexed else AM_ABS]) + struct.pack("<I", layout.FIELD + self.cell) + \
            (self.suffix if suffix is None else suffix)


def _s(name, address, prefix, mode, suffix, cell) -> Site:
    return Site(name, address, bytes.fromhex(prefix), mode, bytes.fromhex(suffix), cell)


SITES: tuple[Site, ...] = (
    _s("past the cursor", 0xFEC742, "2d20", AM_IMM, "", F_BEND),             # mov.w #f32, R0
    _s("bend coefficient", 0xFEC777, "2d80", AM_IMM, "78", F_SLOPE),         # mov.w #f32, [R24]
    _s("bend limit", 0xFEC78D, "2d80", AM_IMM, "78", F_BEND),               # mov.w #f32, [R24]
    _s("force table", 0xFED47F, "2dc0cc", AM_PC32, "78", F_FORCE),           # mov.w table[PC](R12), [R24]
    _s("pit extension", 0xFEA43E, "8480", AM_PC32, "", F_PIT),               # add.w word[PC], <the clock>[PC] (suffix: the set's)
)
PIT_SUFFIX = 5                                       # the pit site's second operand (the clock, PC-relative): its bytes are kept
if {(s.name, s.address, s.length + (PIT_SUFFIX if s.name == "pit extension" else 0)) for s in SITES} != set(layout.FIELD_SITES):
    raise PatchError("cars/layout.py's FIELD_SITES and cars/field.py's SITES do not name the same sites")


def _boot(rs: RomSet, addr: int, n: int) -> bytes:
    return rs.boot[addr - V60_BOOT:addr - V60_BOOT + n]


def _f32(bits: int) -> float:
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def _bits(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


def _site_value(rs: RomSet, s: Site) -> int:
    """What the site names in the game: its immediate's bits, or the address its PC-relative operand names; PatchError naming the
    site when it is not the game's form."""
    raw = _boot(rs, s.address, s.length)
    if raw[:s.am] != s.prefix or raw[s.am] != s.mode or raw[s.am + 5:] != s.suffix:
        raise PatchError(f"the field's site {s.name} ({s.address:#x}) holds {raw.hex()}, not the game's instruction")
    v = struct.unpack_from("<I", raw, s.am + 1)[0]
    return v if s.mode == AM_IMM else (s.address + v) & 0xFFFFFFFF


def pit_clock_operand(rs: RomSet) -> bytes:
    """The pit site's second operand as the set holds it: the clock, PC-relative (PatchError when it is not)."""
    s = next(x for x in SITES if x.name == "pit extension")
    raw = _boot(rs, s.address + s.length, PIT_SUFFIX)
    if raw[0] != AM_PC32 or (s.address + struct.unpack_from("<I", raw, 1)[0]) & 0xFFFFFFFF != CLOCK:
        raise PatchError(f"the pit extension's second operand ({raw.hex()}) is not the clock")
    return raw


@dataclass(frozen=True)
class Game:
    """The game's own values at the field's sites (index 0's cells)."""
    bend: int
    slope: int
    force: int
    pit: int


def game_values(rs: RomSet) -> Game:
    """The game's values in `rs` (before the field is installed), each checked: every site in the game's form, the two 2.847s one
    value, the pit's second operand the clock."""
    by = {s.name: _site_value(rs, s) for s in SITES}
    pit_clock_operand(rs)
    if by["past the cursor"] != by["bend limit"]:
        raise PatchError("the opponents' two 2.847s are not one value")
    pit_at = by["pit extension"]
    if not V60_BOOT <= pit_at < V60_BOOT + len(rs.boot) - 4:
        raise PatchError(f"the pit extension's word ({pit_at:#x}) is not in the boot ROM")
    return Game(by["bend limit"], by["bend coefficient"], by["force table"], struct.unpack_from("<I", rs.boot, pit_at - V60_BOOT)[0])


def clock_fixed(clock: float) -> int:
    return round(clock * FIXED)


def scaled_word(v: int, fixed: int) -> int:
    """The game's word v x the fixed-point factor, rounded (what `emit_scale` computes)."""
    return (v * fixed + FIXED // 2) >> 16


def time_records(rs: RomSet) -> dict[str, tuple[int, ...]]:
    """Fix round 1 (d): every time record the set holds, by a name, read at the build: the original tables (race.TIME_TABLES: three
    variants x three data indices x four levels) and each directory entry's race blob, its reverse variant's too (three variants x
    four levels; directory.decode_directory). PatchError when a pointer leaves the ROMs."""
    from vrtools.arcade import directory, race

    def word(at: int, what: str) -> int:
        for base, region in ((V60_BOOT, rs.boot), (V60_PROGRAM, rs.program)):
            if base <= at and at + 4 <= base + len(region):
                return struct.unpack_from("<I", region, at - base)[0]
        raise PatchError(f"{what}: {at:#x} is not in the ROMs")
    where = {}
    for v in range(race.VARIANTS):
        for c in range(len(directory.FALLBACK)):
            for lv in range(race.LEVELS):
                name = f"the original tables, variant {v}, data index {c}, level {lv}"
                where[name] = word(word(race.TIME_TABLES[v] + 4 * c, name) + 4 * lv, name)
    for i, e in enumerate(directory.decode_directory(rs)):
        for side, ent in (("", e), (" reverse", e.reverse.entry if e.reverse else None)):
            if ent is None or not ent.race:                  # no blob: the template's original tables, read above
                continue
            for v in range(race.VARIANTS):
                for lv in range(race.LEVELS):
                    name = f"entry {i} {ent.name}{side}, variant {v}, level {lv}"
                    where[name] = word(ent.race + 16 * v + 4 * lv, name)
    return {name: tuple(word(at + 4 * k, name) for k in range(RECORD_WORDS)) for name, at in where.items()}


def check_records(records: dict[str, tuple[int, ...]], tunes: dict[str, CarTune]) -> None:
    """Fix round 1, the two refusals (c, d): PatchError when a time record word is outside 1..RECORD_WORD_MAX (`a_scale` scales all
    24 words of the record: a sentinel or an out-of-range word would be changed or overflow), and when a car's clock factor lowers
    any record's start time by 1 or 2 counts (the tests take the countdown's first fall of 1 or 2 counts for the green)."""
    for name, words in records.items():
        bad = [(k, w) for k, w in enumerate(words) if not 0 < w <= RECORD_WORD_MAX]
        if bad:
            raise PatchError(f"{name}: time record words {bad} (word index, value) are outside 1..{RECORD_WORD_MAX:#x}: the clock's "
                             f"scaling assumes every word is a time in that range (a sentinel or unused word would be scaled)")
    for car, t in tunes.items():
        fx = clock_fixed(t.clock)
        for name, words in records.items():
            drop = words[0] - scaled_word(words[0], fx)
            if 0 < drop < GREEN_DROP:
                raise PatchError(f"{car}: a clock factor of {t.clock} lowers the start time of {name} from {words[0]} by {drop} "
                                 f"count(s): the tests read a fall of 1 or 2 counts as the countdown's first step (the green, "
                                 f"tests/test_frame_rate.py's COUNTDOWN_STEP); a start must stay the game's or fall by "
                                 f"{GREEN_DROP} or more")


@dataclass(frozen=True)
class Layout:
    """What the field install writes: each index's cells (index 0 the game's values) and the "cars field" block's bytes (the
    stretched force tables first; the ranking page's routine follows, records.py)."""
    blocks: dict[int, bytes]
    rom: bytes
    tunes: dict


def lay_out(rs: RomSet, tunes: dict[str, CarTune] | None = None) -> Layout:
    """The field's cells and ROM for `rs` (the field not yet installed): PatchError when a site is not the game's or something does
    not fit."""
    from vrtools.arcade.cars import screen
    tunes = TUNES if tunes is None else tunes
    if tuple(tunes) != screen.NAMES or tunes["F-1"].pace != 1.0 or tunes["F-1"].clock != 1.0:
        raise PatchError(f"the field's tunes must be the five cars in index order, the F-1's 1.0: {tuple(tunes)}")
    g = game_values(rs)
    check_records(time_records(rs), tunes)
    blk = layout.block("cars field")
    rom = bytearray()
    game_force = struct.unpack_from(f"<{FORCE_ENTRIES}f", rs.boot, g.force - V60_BOOT)

    def cells(pace: float, clock: float, force: int, pending: int) -> bytes:
        b = bytearray(layout.FIELD_SIZE)
        fx = clock_fixed(clock)
        struct.pack_into("<f", b, F_PACE, pace)
        struct.pack_into("<I", b, F_BEND, g.bend if pace == 1.0 else _bits(_f32(g.bend) * pace))
        struct.pack_into("<I", b, F_SLOPE, g.slope if pace == 1.0 else _bits(_f32(g.slope) * pace))
        struct.pack_into("<I", b, F_FORCE, force)
        struct.pack_into("<I", b, F_CLOCK, fx)
        struct.pack_into("<I", b, F_PIT, g.pit if fx == FIXED else scaled_word(g.pit, fx))
        b[F_PENDING] = pending
        return bytes(b)
    blocks = {0: cells(1.0, 1.0, g.force, 0)}
    for k, name in enumerate(screen.NAMES[1:], start=1):
        t = tunes[name]
        force = g.force
        if t.pace > 1.0:
            force = blk.start + len(rom)
            rom.extend(struct.pack(f"<{FORCE_ENTRIES}f", *(game_force[min(FORCE_ENTRIES - 1, int(v / t.pace))]
                                                         for v in range(FORCE_ENTRIES))))
        if not 0 < clock_fixed(t.clock) * 0x3000 < 1 << 31:
            raise PatchError(f"{name}: a clock factor of {t.clock} does not fit the fixed-point scaling")
        blocks[k] = cells(t.pace, t.clock, force, 1)
    if len(rom) > blk.size:
        raise PatchError(f"the cars' field block holds {len(rom)} bytes, {blk.size} at most")
    return Layout(blocks, bytes(rom), dict(tunes))


def emit_scale(b: Block, done: str) -> None:
    """Hook A's `a_scale` (index != 0, the load's last pass; R0..R4 free, saved by the caller): when the pending cell is set, the
    opponents' three fields x K, the time record copied x C and the pointer moved to it, the clock x C; the pending cell cleared.
    Then to `done`."""
    f = layout.FIELD
    b.label("a_scale")
    b.emit("cmp.b imm,abs", 0, f + F_PENDING)
    b.branch("be", done)
    b.emit("mov.b imm,abs", 0, f + F_PENDING)
    b.emit("mov.w imm,reg", 0x400D00, "r2")
    b.emit("mov.w imm,reg", OPPONENTS + 1, "r3")
    b.label("s_car")
    b.emit("movz.bw disp[reg],reg", 4, "r2", "r0")           # the car's number: 1..15 the opponents
    b.emit("cmp.w imm,reg", 0, "r0")
    b.branch("be", "s_next")
    b.emit("cmp.w imm,reg", OPPONENTS, "r0")
    b.branch("bh", "s_next")
    for off in SCALED:
        b.emit("mulf.s abs,disp[reg]", f + F_PACE, off, "r2")
    b.label("s_next")
    b.emit("add.w imm,reg", 0x280, "r2")
    b.emit("sub.w imm,reg", 1, "r3")
    b.branch("bne", "s_car")
    b.emit("mov.w abs,reg", TIME_POINTER, "r1")              # the record x C into the copy
    b.emit("mov.w reg,abs", "r1", layout.FIELD_SAVED)        # the game's pointer kept (`emit_restore` puts it back)
    b.emit("mov.w imm,reg", layout.FIELD_RECORD, "r2")
    b.emit("mov.w imm,reg", RECORD_WORDS, "r3")
    b.label("s_word")
    b.emit("mov.w [reg],reg", "r1", "r0")
    _scale_r0(b)
    b.emit("mov.w reg,[reg]", "r0", "r2")
    b.emit("add.w imm,reg", 4, "r1")
    b.emit("add.w imm,reg", 4, "r2")
    b.emit("sub.w imm,reg", 1, "r3")
    b.branch("bne", "s_word")
    b.emit("mov.w imm,abs", layout.FIELD_RECORD, TIME_POINTER)
    b.emit("mov.w abs,reg", CLOCK, "r0")                     # the clock, set from the game's record at the pass's start
    _scale_r0(b)
    b.emit("mov.w reg,abs", "r0", CLOCK)
    b.branch("br", done)


def emit_restore(b: Block) -> None:
    """Hook A's index != 0 path in the race's end modes: the time record pointer back to the game's when it names the copy (the next
    course load sets the clock from the pointer before the loader writes it: v0.5 read the game's record there, whatever came
    before). Uses no register; the flags are the caller's to set again."""
    b.emit("cmp.w imm,abs", layout.FIELD_RECORD, TIME_POINTER)
    b.branch("bne", "r_kept")
    b.emit("mov.w abs,abs", layout.FIELD_SAVED, TIME_POINTER)
    b.label("r_kept")


def _scale_r0(b: Block) -> None:
    """R0 := (R0 x the clock factor + 0x8000) >> 16 (unsigned; R4 used)."""
    b.emit("mul.w abs,reg", layout.FIELD + F_CLOCK, "r0")
    b.emit("add.w imm,reg", FIXED // 2, "r0")
    b.emit("shl.w imm,reg", -16, "r0")


def install(rs: RomSet, lay: Layout) -> RomSet:
    """`rs` with the field's sites and its ROM block written, as a new set (`lay` from `lay_out` on the same set). The cells
    themselves (`lay.blocks`) are written by the cars install after each car's driving block. PatchError, `rs` untouched, when a
    site is not the game's or the block is not erased."""
    boot, program = bytearray(rs.boot), bytearray(rs.program)
    blk = layout.block("cars field")
    if any(x != 0xFF for x in rs.program[blk.start - V60_PROGRAM:blk.start - V60_PROGRAM + blk.size]):
        raise PatchError("the cars' field block is not erased")
    for s in SITES:
        _site_value(rs, s)
        suffix = pit_clock_operand(rs) if s.name == "pit extension" else None
        new = s.new_bytes(suffix)
        boot[s.address - V60_BOOT:s.address - V60_BOOT + len(new)] = new
    program[blk.start - V60_PROGRAM:blk.start - V60_PROGRAM + len(lay.rom)] = lay.rom
    return dataclasses.replace(rs, boot=bytes(boot), program=bytes(program))
