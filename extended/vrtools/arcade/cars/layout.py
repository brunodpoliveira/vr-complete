"""Every block of ROM and RAM the cars feature writes, in one table (`TABLE`, with the program sites: `tables()`), and the check that
none of them overlaps another, a block of the weather's layout (`weather.layout.blocks()`, its sites included), main's reserved
blocks of the program ROM or the reverse variants' annex, and that the erased ones are still erased before the install (`check`).
The cars are the PS2 Tracks set's (pack 2): the blocks are placed in that set's erased runs.

Spaces: "program" (erased program ROM, 0x200000..0x2fffff), "program site" (main's code in the program ROM changed in place, the
same length), "boot site" (the game's code changed in place, the same length), "bank1" (erased data bank 1 at its window
0x100000..0x1fffff), "polygon ram" (polygon RAM by word address as list command 0x05 and an object record's `poly_adr` name it:
0x800000 + the word's index), which no ROM holds and `check` keeps inside POLY_RAM, and "ram" (work RAM the cars own).

Stage 0 (the polygon RAM spike, docs/superpowers/plans/2026-11-27-cars-stage-0-polyram.md): SPIKE_TABLE, the spike's own blocks
(`polyram.install_spike`, a test hook installed on a set without the cars: `check(rs, SPIKE_TABLE)`).

Stage 2a (the install, docs/superpowers/plans/2026-11-27-cars-stage-2a-install.md; cars/install.py): TABLE. The program block in
the erased run 0x28845c..0x28f320 of the v0.5 PS2 Tracks set, past main's spawn-list slots (to 0x28a33c), after the reverse annex,
below the weather's "screen pieces 1"; the colour lists in the colour table's erased run 0x2b3ad6..0x2be160 whole (up to the
weather's "screen pieces 3"); the payload in data bank 1's erased tail (from 0x196620 in v0.5) to the bank's end; the copies in
polygon RAM's first MB; "cars RAM" 0x51f000 in the run 0x5030c0..0x520000, which held no nonzero word through boot, the attract,
a DRY game and a RAIN game (the stage plan's probe p2) and which the slots test taps through a whole session. SITES: every
boot-ROM instruction that names a car slot outside the car table, rewritten in place to read its cell (CELLS + the site's cell
offset); PROGRAM_SITES: the index's two clears.

Stage 2b (the cockpit view, docs/superpowers/plans/2026-11-27-cars-stage-2b-cockpit.md): ten more SITES, the view routine's table
(its address immediate names the cells' copy, C_VIEWS), the cockpit body's switch and the interior's eight placements (C_INTERIOR);
"cars RAM" grows to 0x200 bytes (same free run).

Stage 3a (CAR SELECT, docs/superpowers/plans/2026-11-27-cars-stage-3a-select.md; cars/screen.py): "cars screen", the screen's code
and tables in the erased run after "cars program" (0x28c340.., 12 256 bytes free in the normal set); its eight RAM cells right after
the slot cells, inside "cars RAM" (screen.CELLS); its two sites lie inside the weather's code and site blocks (screen.sites, which
checks them), so they are not blocks of this table. A build with a fixed car writes none of it.

Stage 4 (each car's driving, docs/superpowers/plans/2026-11-27-cars-stage-4-driving.md; cars/driving.py): the driving cells DRIVE right
after the slot cells (CAR SELECT's cells move up by DRIVE_SIZE), copied with them by hook B's one copy (COPY_SIZE); "cars driving",
the cars' driving tables and the slide threshold's stub, in the erased run after "cars screen" up to the weather's "screen pieces 1";
its in-place sites outside the weather's blocks (driving.SITES). Its three sites that are the weather's handling sites in a set with
the weather (the brake clamp's test, the grip base, the slide threshold) and the weather's stub block and storm image it patches are
not blocks of this table: driving checks them itself.

Stage 5 (the field's pace, the clock, the best times, docs/superpowers/plans/2026-11-27-cars-stage-5-field.md; cars/field.py,
cars/records.py): the field cells FIELD right after the driving cells, copied with them (COPY_SIZE; CAR SELECT's cells move up by
FIELD_SIZE); the time record's copy FIELD_RECORD after CAR SELECT's cells ("cars RAM" grows to 0x280, inside the free run stage 2a
probed); "cars field", the stretched force tables and the ranking page's mark, in the erased run at 0x2823b0; the field's in-place
sites (field.SITES: FIELD_SITES) and the ranking row printer's picture call (records.PAGE_SITE)."""
from __future__ import annotations

from dataclasses import dataclass

from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import RomSet
from vrtools.arcade.weather import layout as weather_layout
from vrtools.arcade.weather.layout import Block

SPACES = ("program", "program site", "boot site", "bank1", "polygon ram", "ram")
BOUNDS = {"program": (0x200000, 0x300000), "program site": (0x200000, 0x300000), "boot site": (0xFC0000, 0x1000000),
          "bank1": (0x100000, 0x200000), "ram": (0x500000, 0x600000)}
ROM_OF = {"program": "program", "program site": "program", "boot site": "boot", "bank1": "bank1", "ram": "ram"}   # the
                                                # weather layout's names for the same memories
ERASED = ("program", "bank1")
BANK, BANK_SIZE, WINDOW = 1, 0x100000, 0x100000    # the payload's data bank; a bank's size; the window it is mapped at
POLY_RAM = (0x800000, 0x840000)                 # polygon RAM's first MB by word address: MAME keeps 16 MB, saves only this much

SPIKE_TABLE = (
    # stage 0: the polygon RAM spike (cars/polyram.py's install_spike, a test hook)
    Block("the list submit call", "boot site", 0xFE122F, 6, "polyram"),      # the main loop's `jsr FF96D0` -> `jsr loader`
    Block("polyram loader", "program", 0x28A340, 0x400, "polyram"),          # code, object table, RAM object records
    Block("polyram payload", "bank1", 0x1A0000, 0x40000, "polyram"),         # the payload's words (by window address)
    Block("polyram copies", "polygon ram", POLY_RAM[0], POLY_RAM[1] - POLY_RAM[0], "polyram"),   # by word address, in words
)

# ---- stage 2a: the RAM cells ----------------------------------------------------------------------------------------------------
CARS_RAM = 0x51F000
CAR_BYTE = CARS_RAM                      # the car index: 0 the F-1, 1..4 the disc's cars (ps2.car.NAMES order)
CELLS = CARS_RAM + 0x10                  # the slot cells (hook B copies the chosen car's cell block here at every load)
CELLS_SIZE = 0x130
C_SHADOW = 0x00                          # the shadow (player and opponents)
C_SHADOWS = 0x04                         # the shadow table [8]: the shadow, the standing start's, six damage shadows
C_DAMAGED = 0x24                         # the damaged chase-view bodies [3]
C_COCKPIT_DAMAGED = 0x30                 # the damaged cockpit bodies [3], in the order of their sites below
C_WHEELS = 0x3C                          # the player's wheels FL FR RL RR
C_WHEEL_SET = 0x4C                       # the opponents' wheel set [8]
C_OFFSETS = 0x6C                         # the wheel offsets: FL FR RL RR, (x, y, z) each, f32
C_DAMAGE_BODIES = 0x9C                   # the player's visibly damaged bodies [16] (+0x1ab & 0xf), written into its +0x18
# stage 2b (docs/superpowers/plans/2026-11-27-cars-stage-2b-cockpit.md): the cockpit view
C_VIEWS = 0xDC                           # the view table [4 rows x (height offset f32, distance offset f32, camera mode)]
C_COCKPIT_DISTANCE = C_VIEWS + 16        # the cockpit row's distance (view 1): also read by the cockpit body's switch
C_INTERIOR = 0x10C                       # the interior's four placements (y, z f32 each): backing, panel, needle, steering wheel
CELLS_USED = 0x12C
# stage 4: the driving cells (cars/driving.py's offsets), copied with the slot cells at every load
DRIVE = CELLS + CELLS_SIZE               # 0x51f140
DRIVE_SIZE = 0x48
# stage 5: the field cells (cars/field.py's offsets), copied with the slot and driving cells at every load
FIELD = DRIVE + DRIVE_SIZE               # 0x51f188
FIELD_SIZE = 0x20
COPY_SIZE = CELLS_SIZE + DRIVE_SIZE + FIELD_SIZE    # hook B's one copy: a car's slot cells, driving and field cells, one after another
FIELD_RECORD = CELLS + COPY_SIZE + 0x10  # the time record's copy (24 words), after CAR SELECT's eight cells (screen.CELLS)
FIELD_SAVED = FIELD_RECORD + 0x60        # the game's time record pointer, kept while the copy stands in for it (the race's end puts it
                                         # back: the next load's start time is read through the pointer before the loader sets it)
VALUE_CELLS = ((C_OFFSETS, 48), (C_VIEWS, 48), (C_INTERIOR, 32))     # (offset, bytes) of the cells that hold values, not records
DIRECTION_WORD = 0x502294                # course.DIRECTION_RAM: the word `dirclear` clears

AM_IMM, AM_ABS, AM_PC32 = 0xF4, 0xF3, 0xF2   # V60 operand modes: #imm32, absolute, PC + disp32 (indexed: after the index byte)


@dataclass(frozen=True)
class Site:
    """A boot-ROM instruction naming a car slot. Its bytes: `prefix`, the operand's mode byte `mode` (offset `am`) and its four
    bytes, then `suffix`; `expect` the value (#imm) or the table (PC-relative) it names in the game; `cell` its cell's offset;
    `table` the entries the instruction reads from that table (its cells then hold the entries), 0 for a value; `keep_mode` (stage
    2b): an immediate that is a table's address keeps its mode and names the table's cells instead (`add.w #table, R0`); `expect`
    None: the value is not named here (the instruction's form is checked; the value is read from the set); `expect_entry` (stage
    3b): (the name of a table site, k): the value must be entry k of the table that site names, as the set holds it."""
    name: str
    address: int
    prefix: bytes
    mode: int
    suffix: bytes
    expect: int | None
    cell: int
    table: int = 0
    keep_mode: bool = False
    expect_entry: tuple[str, int] | None = None

    @property
    def am(self) -> int:
        return len(self.prefix)

    @property
    def length(self) -> int:
        return len(self.prefix) + 5 + len(self.suffix)


def _imm_r(name: str, address: int, reg_byte: int, expect: int, cell: int) -> Site:     # `mov.w #imm, Rn`
    return Site(name, address, bytes([0x2D, reg_byte]), AM_IMM, b"", expect, cell)


_WHEELS = (("FL", 0x2E05D0), ("FR", 0x2E05F0), ("RL", 0x2E05C0), ("RR", 0x2E05E0))
_WHEEL_SITES = ((0xFF115E, 0xFF11A5, 0xFF1201, 0xFF125D),      # all four drawn
                (0xFF12B1, 0xFF1309, 0xFF1356, 0xFF13A3),      # `+0x191` != 0: each by its flag bit
                (0xFC068B, 0xFC06D5, 0xFC071F, 0xFC0769))      # the start routine
SITES: tuple[Site, ...] = (
    _imm_r("shadow (player)", 0xFEFA93, 0x2C, 0x2E06A0, C_SHADOW),
    _imm_r("shadow (opponents)", 0xFEFC97, 0x20, 0x2E06A0, C_SHADOW),
    Site("shadow table", 0xFEFAC9, bytes.fromhex("2d6cc0"), AM_PC32, b"", 0xFD4A19, C_SHADOWS, 8),
    Site("damaged bodies", 0xFF0D72, bytes.fromhex("2d61c0"), AM_PC32, b"", 0xFD4A39, C_DAMAGED, 3),
    _imm_r("cockpit damaged 1", 0xFF0CEC, 0x20, 0x2E1270, C_COCKPIT_DAMAGED),
    _imm_r("cockpit damaged 2", 0xFF0CCE, 0x20, 0x2E1280, C_COCKPIT_DAMAGED + 4),
    _imm_r("cockpit damaged 3", 0xFF0CDD, 0x20, 0x2E1290, C_COCKPIT_DAMAGED + 8),
    *(_imm_r(f"wheel {w} ({a:#x})", a, 0x20, rec, C_WHEELS + 4 * k)
      for row in _WHEEL_SITES for k, (a, (w, rec)) in enumerate(zip(row, _WHEELS))),
    Site("wheel set", 0xFEFD0A, bytes.fromhex("2d60cc"), AM_PC32, b"", 0xFF13B9, C_WHEEL_SET, 8),
    Site("wheel offsets (draw)", 0xFF10F1, bytes.fromhex("442a"), AM_PC32, b"", 0xFD3856, C_OFFSETS, 12),
    Site("wheel offsets (pitch and roll)", 0xFED6B9, bytes.fromhex("4425"), AM_PC32, b"", 0xFD3856, C_OFFSETS, 12),
    # the start routine's twelve immediates: the F-1's hub places, each the wheel offsets table's entry 3k + i as the set holds it
    # (stage 3b: read at the build, never written here)
    *(Site(f"start wheel {w} {'xyz'[i]}", a + 8 * i, bytes.fromhex("2d80"), AM_IMM, b"\x78", None,
           C_OFFSETS + 4 * (3 * k + i), expect_entry=("wheel offsets (draw)", 3 * k + i))
      for k, (a, (w, _)) in enumerate(zip((0xFC0666, 0xFC06B0, 0xFC06FA, 0xFC0744), _WHEELS)) for i in range(3)),
    # found by the slots test (stage 2a), not in the models recon: the player's visibly damaged chase-view bodies, a table of 16
    # (by its damage bits, +0x1ab & 0xf; entry 0 after a repair) written into its +0x18 by the collision code; 389-488 records
    *(Site(f"damage bodies ({a:#x})", a, bytes.fromhex(pre), AM_PC32, bytes.fromhex(post), 0xFD377A, C_DAMAGE_BODIES, 16)
      for a, pre, post in ((0xFEB8E7, "2dc0c0", "1318"), (0xFEC102, "2dc0c0", "1918"), (0xFFB361, "2dc0c0", "1318"),
                           (0xFF6394, "2d80", "1318"), (0xFF6496, "2d80", "1318"), (0xFFB356, "bc80", "1318"))),
    # stage 2b: the cockpit view. The view routine's table (four rows: height and distance offsets eased into 0x501a04 / 0x501a08,
    # the camera mode); the cockpit body's switch (`mov.w #distance, R11`: the cockpit row's distance, the fly-in's compare); the
    # interior's four placements in the car's frame (y and z of `mov.w #f32, [R24]`; x is the short form #0)
    Site("view table", 0xFF150F, bytes.fromhex("8420"), AM_IMM, b"", 0xFF15C6, C_VIEWS, 12, keep_mode=True),
    Site("cockpit body's switch", 0xFF0C74, bytes.fromhex("2d2b"), AM_IMM, b"", None, C_COCKPIT_DISTANCE),
    *(Site(f"interior {part} {axis}", a + 8 * i, bytes.fromhex("2d80"), AM_IMM, b"\x78", None, C_INTERIOR + 8 * k + 4 * i)
      for k, (part, a) in enumerate((("backing", 0xFF0E62), ("panel", 0xFF0EA9), ("needle", 0xFF0EFC), ("steering wheel", 0xFF0F49)))
      for i, axis in enumerate("yz")),
)


@dataclass(frozen=True)
class ProgramSite:
    """Main's code in the program ROM, changed in place to `jmp target` (nop-padded to the old bytes' length)."""
    start_of: str                       # the directory layout's routine
    offset: int                         # from that routine's start
    target: str                         # the cars' routine jumped to
    old_form: str                       # "dirclear": `mov.w #0, 502294; rsr`; "bankdemo": `jmp bank`

    def old(self, lay: dict) -> bytes:
        from vrtools.arcade.v60asm import asm
        if self.old_form == "dirclear":
            return asm("mov.w imm,abs", 0, DIRECTION_WORD) + asm("rsr")
        return asm("jmp abs", lay["bank"])

    @property
    def start(self) -> int:
        from vrtools.arcade.directory import directory_layout
        return directory_layout()[self.start_of] + self.offset


PROGRAM_SITES = {"dirclear's tail": ProgramSite("dirclear", 8, "carclear", "dirclear"),
                 "bankdemo's jmp": ProgramSite("bankdemo", 8, "carbank", "bankdemo")}

# stage 4: the driving's in-place sites outside the weather's blocks (name, address, length: cars/driving.py's SITES, checked there)
DRIVING_SITES = (("pedal law 1 + e", 0xFED014, 8), ("pedal law e", 0xFED02D, 8), ("torque, manual", 0xFED073, 9),
                 ("ratios, manual", 0xFED07C, 9), ("torque, automatic", 0xFED092, 9), ("ratios, automatic", 0xFED09B, 9),
                 ("drag", 0xFED0BC, 8), ("brake force", 0xFED153, 8), ("brake clamp", 0xFED183, 7), ("inverse mass", 0xFED20E, 8),
                 ("ratios, revs", 0xFED252, 9), ("steering speed term", 0xFEB1F1, 8), ("steering speed term's inverse", 0xFEB21A, 8))

# stage 5: the field's in-place sites (name, address, length: cars/field.py's SITES, checked there) and the ranking row printer's
# picture call (cars/records.py's PAGE_SITE)
FIELD_SITES = (("past the cursor", 0xFEC742, 7), ("bend coefficient", 0xFEC777, 8), ("bend limit", 0xFEC78D, 8),
               ("force table", 0xFED47F, 9), ("pit extension", 0xFEA43E, 12))
PAGE_SITE = ("the ranking row's picture call", 0xFC3E91, 6)

TABLE = (
    Block("the list submit call", "boot site", 0xFE122F, 6, "install"),      # hook A: the main loop's `jsr FF96D0`
    Block("the load's submit call", "boot site", 0xFFE021, 6, "install"),    # hook B: the load's re-sync `jsr FF96D0`
    *(Block(f"site: {s.name}", "boot site", s.address, s.length, "install") for s in SITES),
    Block("cars program", "program", 0x28A340, 0x2000, "install"),           # code, chunk tables, records, rows, cell blocks
    Block("cars colours", "program", 0x2B3AD6, 0x2BE160 - 0x2B3AD6, "install"),   # the colour table's erased run, whole
    Block("cars colours 2", "program", 0x282FB0, 0x1100, "install"),         # the colour table's erased run past "cars field"
    Block("cars payload", "bank1", 0x1A0000, 0x60000, "install"),            # the four cars' words (by window address)
    Block("polyram copies", "polygon ram", POLY_RAM[0], POLY_RAM[1] - POLY_RAM[0], "install"),
    Block("cars RAM", "ram", CARS_RAM, 0x280, "install"),                    # CAR_BYTE, the cells, CAR SELECT's cells, the record
    Block("cars screen", "program", 0x28C340, 0x1000, "install"),            # stage 3a: CAR SELECT's code and tables
    Block("cars driving", "program", 0x28D340, 0x1FE0, "install"),           # stage 4: the cars' driving tables, the slide stub
    *(Block(f"site: driving {s[0]}", "boot site", s[1], s[2], "install") for s in DRIVING_SITES),
    # stage 5: stretched force tables, the page's mark. 2151 bytes used: one stretched force table (2048 bytes, the F-1 70'S's, the
    # only car with pace > 1 today) and the mark. 0x0C00 leaves room for that one table only: a second car tuned above 1.0 would fail
    # the build loudly (field.lay_out's PatchError: two tables are 4096 bytes)
    Block("cars field", "program", 0x2823B0, 0x0C00, "install"),
    *(Block(f"site: field {s[0]}", "boot site", s[1], s[2], "install") for s in FIELD_SITES),
    Block(f"site: {PAGE_SITE[0]}", "boot site", PAGE_SITE[1], PAGE_SITE[2], "install"),
)


def tables() -> tuple[Block, ...]:
    """TABLE with the program sites (their addresses are main's directory layout's)."""
    from vrtools.arcade.directory import directory_layout
    lay = directory_layout()
    return TABLE + tuple(Block(name, "program site", s.start, len(s.old(lay)), "install") for name, s in PROGRAM_SITES.items())


def block(name: str) -> Block:
    return next(b for b in TABLE + SPIKE_TABLE if b.name == name)


def _span(b: Block) -> tuple[str, int, int]:
    """(memory, start, end) of one of the cars' blocks; a data bank's by data-ROM offset (the window addresses of banks 0, 1
    and 3 are the same numbers)."""
    if b.space == "bank1":
        off = BANK * BANK_SIZE + b.start - WINDOW
        return "data", off, off + b.size
    return ROM_OF[b.space], b.start, b.start + b.size


def _weather_span(b: Block) -> tuple[str, int, int]:
    rom = weather_layout.ROM_OF[b.space]
    if rom in ("bank0", "bank3"):
        off = int(rom[-1]) * BANK_SIZE + b.start - WINDOW
        return "data", off, off + b.size
    return rom, b.start, b.start + b.size


def check_table(bl: list[Block] | None = None) -> None:
    """PatchError naming the blocks: one outside its space, two of one memory overlapping (the cars' own, or one of the cars' over
    one of the weather layout's), a program block over main's reserved blocks."""
    bl = list(tables()) if bl is None else list(bl)
    for b in bl:
        lo, hi = POLY_RAM if b.space == "polygon ram" else BOUNDS[b.space]
        if b.size <= 0 or not (lo <= b.start and b.start + b.size <= hi):
            raise PatchError(f"the cars block {b.name!r} ({b.start:#x}, {b.size}) is not inside the {b.space}")
    rom_blocks = [(b.name, *_span(b)) for b in bl if b.space != "polygon ram"]
    for k, (na, ma, sa, ea) in enumerate(rom_blocks):
        for nb, mb, sb, eb in rom_blocks[k + 1:]:
            if ma == mb and sa < eb and sb < ea:
                raise PatchError(f"the cars blocks {na!r} and {nb!r} overlap")
    for wb in weather_layout.blocks():
        mw, sw, ew = _weather_span(wb)
        for na, ma, sa, ea in rom_blocks:
            if ma == mw and sa < ew and sw < ea:
                raise PatchError(f"the cars block {na!r} overlaps the weather's {wb.name!r} ({sw:#x}..{ew:#x})")
    for b in bl:
        if b.space != "program":
            continue
        for name, lo, hi in weather_layout._reserved():
            if b.start < hi and lo < b.start + b.size:
                raise PatchError(f"the cars block {b.name!r} ({b.start:#x}, {b.size} bytes) overlaps main's {name} ({lo:#x}..{hi:#x})")


def rom_bytes(rs: RomSet, b: Block) -> bytes:
    region, off = {"program": (rs.program, b.start - 0x200000), "program site": (rs.program, b.start - 0x200000),
                   "boot site": (rs.boot, b.start - 0xFC0000), "bank1": (rs.data, BANK * BANK_SIZE + b.start - WINDOW)}[b.space]
    return region[off:off + b.size]


def check(rs: RomSet, bl: tuple[Block, ...] | None = None) -> None:
    """check_table on `bl` (the install's blocks, `tables()`, when None); no program block inside the reverse variants' annex as
    `rs` holds it (weather.layout.annex_span); every erased-space block still erased in `rs` (call it before the install)."""
    bl = tables() if bl is None else bl
    check_table(bl)
    span = weather_layout.annex_span(rs)
    for b in bl:
        if span and b.space == "program" and b.start < span[1] and span[0] < b.start + b.size:
            raise PatchError(f"the cars block {b.name!r} ({b.start:#x}, {b.size} bytes) overlaps the reverse variants' annex "
                             f"({span[0]:#x}..{span[1]:#x})")
        if b.space in ERASED and any(x != 0xFF for x in rom_bytes(rs, b)):
            raise PatchError(f"the cars block {b.name!r} ({b.start:#x}, {b.size} bytes) is not erased")
