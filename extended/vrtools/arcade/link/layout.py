"""Every block of ROM and RAM the link layer writes, in one table per pack (`tables`), the check that none of them overlaps another,
a block of the weather's layout (`weather.layout.blocks()`, its sites included), one of the cars' (`cars.layout.tables()`), main's
reserved blocks of the program ROM (`weather.layout._reserved()`) or the reverse variants' annex (`weather.layout.annex_span`), and
that the erased ones are still erased before the install (`check`); and the room measure (`room`, design D9).

Spaces, as the weather's and the cars' layouts name them: "program" (erased program ROM, 0x200000..0x2fffff), "boot" (erased boot
ROM, 0xfc0000..0xffffff), "program site" / "boot site" (code changed in place, the same length), "ram" (work RAM the layer owns).

Stage A0 (docs/superpowers/plans/2026-12-02-linked-stage-A0-ground.md): the tables are empty (the layer writes nothing yet); the
room is measured on the standard build (`room`) and the RAM block the stage proposes (RAM_BLOCK) is proved free by a write tap
(tests/test_linked_harness.py::test_the_link_ram_block_is_free); the findings
(docs/spike/2026-12-phase100-link-ground-findings.md) give the runs and the block proposed for each of A1-A3. Each later stage
adds its own blocks to its pack's table.

Stage A1 (docs/superpowers/plans/2026-12-02-linked-stage-A1-course.md): the program block "link program" (the signature, then
settle.py's and result.py's code and tables), the RAM cells of "link RAM (A1)" (GATE, LAPS_GATE and the layer's own) and the in-place
sites (`sites`: six in the boot ROM on linked-only paths, the network check's call among them since fix round 1, which puts the gates
up at the boot; the loader's three LINK ID tests in main's code, each the same instruction with LAPS_GATE for LINK ID). Each site says
how it is patched (`Site.kind`).

Stage A2 (docs/superpowers/plans/2026-12-02-linked-stage-A2-direction-weather.md): the RAM cells of "link RAM (A2)" (the rest of
RAM_BLOCK) and five sites (`_screen_sites`: olock's LINK ID test in the originals' picture block, the storm's switch inside the weather's
storm stub, the joiner's countdown and the leader's two decrements of the shared countdown), patched by screens.py; a site may lie
inside another layer's code block (`check_table`), never over its sites.

Stage A3 (docs/superpowers/plans/2026-12-02-linked-stage-A3-car.md): DRAW_CAR in "link RAM (A2)" and three sites (`_car_sites`): the cars' two `_f1_only` LINK ID
tests (hooks A and B, kind "car gate": the same instruction with GATE) and the chain to CAR SELECT (kind "car chain": the weather
lock's handler write, checked, never written)."""
from __future__ import annotations

import struct
from dataclasses import dataclass

from vrtools.arcade.cars import layout as cars_layout
from vrtools.arcade.dirscreen import LINKED                # LINK ID's cell in the game's settings copy
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.weather import layout as weather_layout
from vrtools.arcade.weather.layout import Block

SPACES = ("program", "boot", "program site", "boot site", "ram")
BOUNDS = {"program": (0x200000, 0x300000), "program site": (0x200000, 0x300000), "boot": (0xFC0000, 0x1000000),
          "boot site": (0xFC0000, 0x1000000), "ram": (0x500000, 0x600000)}
ROM_OF = {"program": "program", "program site": "program", "boot": "boot", "boot site": "boot", "ram": "ram"}
ERASED = ("program", "boot")                    # erased before the install
BASE = {"program": V60_PROGRAM, "boot": V60_BOOT}
ROOM_MIN = 96                                   # the room measure's shortest run (bytes)

# A0's proposal (the stage plan, section 5): the layer's work RAM cells, in the run 0x5030c0..0x520000 the cars' probe found free
# (the cars' RAM ends at 0x51f280). Proved free by the RAM block's test; it joins the table with the first stage that writes a cell.
RAM_BLOCK = Block("link RAM", "ram", 0x51F800, 0x100, "link")

# ---- stage A1 (docs/superpowers/plans/2026-12-02-linked-stage-A1-course.md) -----------------------------------------------------
# The program block A0 proposed for A1: the signature's six bytes first (signature.py), then the code and tables (settle.py, result.py).
PROGRAM_BLOCK = Block("link program", "program", 0x2855E0, 0x1000, "link")
SIGNATURE_AT = PROGRAM_BLOCK.start
CODE_AT = PROGRAM_BLOCK.start + 8
# A1's RAM cells: its share of RAM_BLOCK (A0's proposal, 0x51f800..0x51f87f)
RAM_A1 = Block("link RAM (A1)", "ram", RAM_BLOCK.start, 0x80, "link")
GATE = RAM_A1.start            # 0: the one-cabinet paths run: with LINK ID "NO LINK" (never written), or on a linked cabinet from the
                               # apply of a settled group whose members all carry this set's signature to the end of that race's end
                               # modes. Nonzero at every other moment.
LAPS_GATE = GATE + 1           # as GATE, and nonzero too while the operator's RACE MODE is GRANDPRIX. The loader's three tests read it.
TICK = GATE + 2                # the draw counter: + 1 every linked logic frame, modulo vote.DRAW_RANGE (the stage plan, section 4)
ACTIVE = GATE + 3              # 1 from the apply of a settled race of ours to the gates' put-back
APPLIED = GATE + 4             # the settled entry that apply took
PHASE = GATE + 5               # the result screen's drawing phase (0: none; result.py)
COUNTS = GATE + 0x10           # the settle's count of each entry (directory.ENTRIES bytes)
# A2's RAM cells (the stage plan docs/superpowers/plans/2026-12-02-linked-stage-A2-direction-weather.md section 12): the rest of RAM_BLOCK
RAM_A2 = Block("link RAM (A2)", "ram", RAM_BLOCK.start + 0x80, 0x80, "link")
SCREENS_SHUT = RAM_A2.start    # never written (0 on every cabinet): olock's LINK ID test reads it, so the screens open when linked
NO_LINE = SCREENS_SHUT + 1     # 1 while the result screen's restore draws the slots (result.py): no line until state 5's end
DRAW_DIR = SCREENS_SHUT + 2    # the direction's draw: TICK until this cabinet's direction lock (settle.py's `frame`)
DRAW_WX = SCREENS_SHUT + 3     # the weather's draw: TICK until this cabinet's weather lock
DRAW_CAR = SCREENS_SHUT + 4    # A3: the car's draw: TICK until this cabinet's CAR SELECT lock
LINE =RAM_A2.start + 0x10     # the result screen's line, composed (result.py), NUL-ended
LINE_BYTES = 0x30
NETWORK_CALL, NETWORK_CHECK = 0xFE1134, 0xFE6C5F     # the boot's linked branch's first instruction (a call of the network check)
SUBSTATE = 0x501180            # the select's sub-state
FALLBACK_TABLE = 0xFE3FBA      # state 5's three halfwords: the template's original menu entry (directory.FALLBACK's values)


@dataclass(frozen=True)
class Site:
    """An instruction the layer rewrites in place, the same length. `old` is what the set must hold there before the install:
    `install_link` refuses anything else, naming the site."""
    name: str
    space: str                 # "boot site" or "program site"
    address: int
    old: bytes
    kind: str                  # how install_link patches it: "jsr" (a `jsr` to `routine`, nop-padded) or "laps gate" (the same
                               # `cmp.b #0, abs` with LAPS_GATE for LINK ID); A2's kinds (screens.KINDS) by screens.install:
                               # "shut", "storm", "join", "hold"; any other kind is refused by name
    routine: str | None = None # "jsr": the settle.py routine it enters

    @property
    def length(self) -> int:
        return len(self.old)


def _pcrel(own: int, target: int) -> bytes:
    """A `disp32[PC]` operand's four bytes in an instruction at `own` (V60: the displacement is from the instruction's address)."""
    return struct.pack("<i", target - own)


def _boot_sites() -> tuple[Site, ...]:
    """The six boot-ROM sites (the stage plan, section 1), each on a path only a linked cabinet runs."""
    from vrtools.arcade.directory import DATA_INDEX, MENU_INDEX
    from vrtools.arcade.link import frame
    from vrtools.arcade.v60asm import asm
    pick, menu = 0xFC273B, 0xFE3F66
    return (
        # mov.b 501934[PC], 10A[R28]: the select handler's vote write (behind its own LINK ID test at 0xfc272c)
        Site("the pick's vote write", "boot site", pick,
             b"\x09\x80\xf2" + _pcrel(pick, DATA_INDEX) + b"\x3c" + struct.pack("<h", frame.G_VOTE), "jsr", "pick"),
        # mov.w #B00010, R20: the first instruction of the link's per-frame routine (called only behind 0xfe15e2's LINK ID test)
        Site("the link's per-frame routine", "boot site", 0xFE1670, asm("mov.w imm,reg", frame.OWN, "r20"), "jsr", "frame"),
        # mov.b #3, 501180: mode 0x10 state 2's leader, the group locked (state 2 is linked only)
        Site("state 2's lock", "boot site", 0xFE3E2D, asm("mov.b imm,abs", 3, SUBSTATE), "jsr", "settle"),
        # mov.b #5, 501180: state 4's linked branch (NO LINK goes to state 6)
        Site("state 4's linked branch", "boot site", 0xFE3F2C, asm("mov.b imm,abs", 5, SUBSTATE), "jsr", "apply"),
        # mov.h FE3FBA[PC](R0), 501940[PC]: state 5's menu entry from the template (state 5 is linked only)
        Site("state 5's menu entry", "boot site", menu,
             b"\x1b\xc0\xc0\xf2" + _pcrel(menu, FALLBACK_TABLE) + b"\xf2" + _pcrel(menu, MENU_INDEX), "jsr", "menu"),
        # jsr FE6C5F[PC]: the boot's call of the network check, reached only with LINK ID not NO LINK (0xfe10ed's `bne`), after the
        # boot's clear of the work RAM and before any course load: the gates go up here (settle.py's `boot`)
        Site("the network check's call", "boot site", NETWORK_CALL, b"\xe8\xf2" + _pcrel(NETWORK_CALL, NETWORK_CHECK), "jsr", "boot"),
    )


LOADER_TESTS = ("the loader's time record test", "the loader's pointer chain test", "the loader's lap count test")


def _loader_sites() -> tuple[Site, ...]:
    """The loader's three LINK ID tests, in its order (the race blob's time record variant, the originals' pointer chain, the lap
    count): each `cmp.b #0, 40DC8C` of main's loader (`directory._routines`), at its address in the directory's layout."""
    from vrtools.arcade import directory
    from vrtools.arcade.v60asm import asm
    code = directory._routines(directory._table_layout(directory.CODE_FREE[0]))["loader"]
    old = asm("cmp.b imm,abs", 0, LINKED)
    found, at = [], 0
    while (i := code.find(old, at)) >= 0:
        found.append(i)
        at = i + 1
    if len(found) != len(LOADER_TESTS):
        from vrtools.arcade.link import LinkError
        raise LinkError(f"main's loader holds {len(found)} LINK ID tests, not {len(LOADER_TESTS)}")
    base = directory.directory_layout()["loader"]
    return tuple(Site(n, "program site", base + i, old, "laps gate") for n, i in zip(LOADER_TESTS, found))


OLOCK_TEST = 0x28F5D0          # origpic's `olock`, its first instruction (origpic_layout's "olock" in the originals' picture block)
STORM_SWITCH = 0xFFF14E        # the weather's storm stub: its only LINK ID test (the stage plan, section 3)
JOIN_TIMER = 0xFE3D63          # state 0's follower: movz.hw 112[R28], 50113C
HOLDS = (0xFE3DC0, 0xFE3DFF)   # the leader's dec.h 5011AC[PC] in state 1 and in state 2


def _screen_sites() -> tuple[Site, ...]:
    """A2's five sites (the stage plan, sections 2, 3 and 9): olock's LINK ID test and the storm's switch (kinds "shut", "storm": the
    same `cmp.b #0, abs` with another cell), the joiner's countdown ("join": the same `movz.hw` with one cabinet's time) and the
    leader's two decrements of the shared countdown ("hold": `jsr hold`)."""
    from vrtools.arcade.dirscreen import TIMER
    from vrtools.arcade.v60asm import asm
    shut = asm("cmp.b imm,abs", 0, LINKED)
    hold = lambda at: b"\xd2\xf2" + _pcrel(at, 0x5011AC)                    # dec.h 5011AC[PC]
    return (
        Site("olock's LINK ID test", "program site", OLOCK_TEST, shut, "shut"),
        Site("the storm's switch", "boot site", STORM_SWITCH, shut, "storm"),
        Site("the joiner's countdown", "boot site", JOIN_TIMER, b"\x1d\x80\x3c" + struct.pack("<h", 0x112) + b"\xf3"
             + TIMER.to_bytes(4, "little"), "join"),
        Site("state 1's countdown", "boot site", HOLDS[0], hold(HOLDS[0]), "hold", "hold"),
        Site("state 2's countdown", "boot site", HOLDS[1], hold(HOLDS[1]), "hold", "hold"),
    )


CAR_GATES = (0x28BCEB, 0x28BFEE)   # A3: the cars' `_f1_only` LINK ID tests in hook A and in hook B (cars/install.py; linked car
                                   # colours: 0x5A0 bytes on for both since the colour records and the human rows, hook B 0x23 more
                                   # since a_load's colour search, 0x4A more since its one-cabinet loop (the suite fix);
                                   # tests/test_cars_install.py ties them to the install's hooks)
CHECKED_ONLY = ("car chain",)      # A3: site kinds install_link checks and never writes (not blocks of `tables`)
CAR_CHAIN = 0x2DFB3A               # A3: the weather lock's handler write `mov.w #carsel, A[R25]` in wxsel (screens.chain finds it there)


def _car_sites() -> tuple[Site, ...]:
    """A3's two sites (the stage plan docs/superpowers/plans/2026-12-02-linked-stage-A3-car.md, section 1): the cars' `_f1_only`
    LINK ID tests in hook A and in hook B, kind "car gate": the same `cmp.b #0, abs` with GATE for LINK ID, so the one-cabinet
    paths of both hooks (the copy, the slot cells, the driving and field cells, the clock's scale, the record's mark) run on a linked
    cabinet from the apply of a settled race of ours to the end of that race's end modes, and on NO LINK as before (GATE never
    written there). Both lie on a path a NO LINK game runs with a car (index 1..4): the instruction keeps its form, length and
    count, another operand. And the chain to CAR SELECT that a linked cabinet now follows (kind "car chain", checked, never
    written): the weather lock's handler write naming carsel, the cars screen block's start (screens.chain finds the same instruction
    inside wxsel)."""
    from vrtools.arcade.v60asm import asm
    from vrtools.arcade.dirscreen import HANDLER
    old = asm("cmp.b imm,abs", 0, LINKED)
    carsel = next(b for b in cars_layout.tables() if b.name == "cars screen").start
    gates = tuple(Site(f"the cars' hook {h}'s LINK ID test", "program site", a, old, "car gate") for h, a in zip("AB", CAR_GATES))
    return gates + (Site("CAR SELECT's chain, the weather lock's handler write", "program site", CAR_CHAIN,
                         asm("mov.w imm,disp[reg]", carsel, HANDLER, "r25"), "car chain"),)


def sites(pack: str = "ps2") -> tuple[Site, ...]:
    """The in-place sites of `pack`'s layer (LinkError for a pack without one)."""
    from vrtools.arcade.link import LinkError
    if pack not in TABLE:
        raise LinkError(f"no link layer for the {pack!r} pack")
    return _boot_sites() + _loader_sites() + _screen_sites() + _car_sites()


TABLE: dict[str, tuple[Block, ...]] = {"ps2": (PROGRAM_BLOCK, RAM_A1, RAM_A2)}


def tables(pack: str = "ps2") -> tuple[Block, ...]:
    """Every block the layer writes in `pack`'s set (A1: its program block, its RAM cells and its in-place sites, each a block named
    "site: ..."; A3: a site install_link only checks, CHECKED_ONLY, is not one). LinkError for a pack without a layer (the first set's
    is Task B's)."""
    return TABLE.get(pack, ()) + tuple(Block(f"site: {s.name}", s.space, s.address, s.length, "link") for s in sites(pack)
                                       if s.kind not in CHECKED_ONLY)


def checked(pack: str = "ps2") -> tuple[Block, ...]:
    """The sites install_link only checks (CHECKED_ONLY: A3's chain to CAR SELECT), each a block named "site: ...": not written, so
    not blocks of `tables`, but `check` holds them to check_table's rules with the written ones (fix round 1, the review's Minor 6: no
    block or site of the layer may lie over them)."""
    return tuple(Block(f"site: {s.name}", s.space, s.address, s.length, "link") for s in sites(pack) if s.kind in CHECKED_ONLY)


def _others(*, spaces: bool = False) -> list[tuple]:
    """(owner and name, memory, start, end) of every block the weather and the cars declare in the program ROM, the boot ROM or the
    work RAM (their own spaces mapped to those memories; the data banks, polygon ROM and RAM and the sound board are not this
    layer's); with `spaces`, each with the block's own space after it."""
    out = []
    for b in weather_layout.blocks():
        m = weather_layout.ROM_OF[b.space]
        if m in ("program", "boot", "ram"):
            out.append((f"the weather's {b.name!r}", m, b.start, b.start + b.size) + ((b.space,) if spaces else ()))
    for b in cars_layout.tables():
        if b.space == "polygon ram":
            continue
        m, s, e = cars_layout._span(b)
        if m in ("program", "boot", "ram"):
            out.append((f"the cars' {b.name!r}", m, s, e) + ((b.space,) if spaces else ()))
    return out


def check_table(bl) -> None:
    """PatchError naming the blocks: one outside its space, two of the layer's own overlapping, one over a block of the weather or
    the cars (a site of the layer may lie inside another layer's code, a block of space "program" or "boot", never over its sites
    or RAM), a program block over main's reserved blocks."""
    from vrtools.arcade.patch import PatchError
    bl = list(bl)
    for b in bl:
        if b.space not in BOUNDS:
            raise PatchError(f"the link block {b.name!r}: no space {b.space!r} ({', '.join(SPACES)})")
        lo, hi = BOUNDS[b.space]
        if b.size <= 0 or not (lo <= b.start and b.start + b.size <= hi):
            raise PatchError(f"the link block {b.name!r} ({b.start:#x}, {b.size} bytes) is not inside the {b.space}")
    for k, a in enumerate(bl):
        for b in bl[k + 1:]:
            if ROM_OF[a.space] == ROM_OF[b.space] and a.start < b.start + b.size and b.start < a.start + a.size:
                raise PatchError(f"the link blocks {a.name!r} and {b.name!r} overlap")
    others = _others(spaces=True)
    for b in bl:
        for name, m, s, e, space in others:
            if b.space.endswith("site") and space in ERASED:
                continue                           # A2: a site may change an instruction of another layer's code, never its site
            if ROM_OF[b.space] == m and b.start < e and s < b.start + b.size:
                raise PatchError(f"the link block {b.name!r} ({b.start:#x}, {b.size} bytes) overlaps {name} ({s:#x}..{e:#x})")
        if b.space == "program":
            for name, lo, hi in weather_layout._reserved():
                if b.start < hi and lo < b.start + b.size:
                    raise PatchError(f"the link block {b.name!r} ({b.start:#x}, {b.size} bytes) overlaps main's {name} "
                                     f"({lo:#x}..{hi:#x})")


def rom_bytes(rs: RomSet, b: Block) -> bytes:
    """The bytes of ROM block `b` in `rs`."""
    region = {"program": rs.program, "boot": rs.boot}[ROM_OF[b.space]]
    off = b.start - BASE[ROM_OF[b.space]]
    return region[off:off + b.size]


def check(rs: RomSet, pack: str = "ps2", *, bl=None) -> None:
    """As cars.layout.check: `check_table` on the pack's blocks (`bl` when given: synthetic blocks); no program block inside the
    reverse variants' annex as `rs` holds it; every erased-space block still erased in `rs` (call it before the install). A3 fix round
    1: check_table also over the sites only checked (`checked`), so nothing of the layer lies over them."""
    from vrtools.arcade.patch import PatchError
    bl = tables(pack) if bl is None else tuple(bl)
    check_table(bl + checked(pack))
    span = weather_layout.annex_span(rs)
    for b in bl:
        if span and b.space == "program" and b.start < span[1] and span[0] < b.start + b.size:
            raise PatchError(f"the link block {b.name!r} ({b.start:#x}, {b.size} bytes) overlaps the reverse variants' annex "
                             f"({span[0]:#x}..{span[1]:#x})")
        if b.space in ERASED and any(x != 0xFF for x in rom_bytes(rs, b)):
            raise PatchError(f"the link block {b.name!r} ({b.start:#x}, {b.size} bytes) is not erased")


def declared(rs: RomSet) -> dict[str, list[tuple[str, int, int]]]:
    """memory ("program", "boot") -> [(name, start, end)] of every block declared there: the weather's and the cars' (their sites
    included), main's reserved blocks, the reverse variants' annex as `rs` holds it, and the layer's own (the PS2 pack's)."""
    out: dict[str, list[tuple[str, int, int]]] = {"program": [], "boot": []}
    for name, m, s, e in _others():
        if m in out:
            out[m].append((name, s, e))
    for name, lo, hi in weather_layout._reserved():
        out["program"].append((f"main's {name}", lo, hi))
    span = weather_layout.annex_span(rs)
    if span:
        out["program"].append(("the reverse variants' annex", *span))
    for b in tables("ps2"):
        if ROM_OF[b.space] in out:
            out[ROM_OF[b.space]].append((f"the link's {b.name!r}", b.start, b.start + b.size))
    return out


def room(rs: RomSet) -> dict[str, list[tuple[int, int]]]:
    """"program", "boot" -> (start, bytes) of each erased run (0xff bytes) of ROOM_MIN or more in that ROM of `rs`, outside every
    declared block (`declared`), in address order."""
    out = {}
    for memory, region in (("program", rs.program), ("boot", rs.boot)):
        base = BASE[memory]
        free = bytearray(1 if x == 0xFF else 0 for x in region)
        for _, s, e in declared(rs)[memory]:
            lo, hi = max(s - base, 0), min(e - base, len(region))
            if lo < hi:
                free[lo:hi] = bytes(hi - lo)
        runs, start = [], None
        for i, f in enumerate(free):
            if f and start is None:
                start = i
            elif not f and start is not None:
                if i - start >= ROOM_MIN:
                    runs.append((base + start, i - start))
                start = None
        if start is not None and len(region) - start >= ROOM_MIN:
            runs.append((base + start, len(region) - start))
        out[memory] = runs
    return out
