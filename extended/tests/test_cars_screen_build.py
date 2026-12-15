"""Cars stage 3a, build level (docs/superpowers/plans/2026-11-27-cars-stage-3a-select.md): the CAR SELECT screen installed by
`cars.install_cars` when no car is fixed (`cars/screen.py`): its block and its two sites in the weather's code, checked and refused;
its routines fit and settle; its words are the owner's mock's; each car's entry names its body, its preview (the body and the four
wheels, the same words its whole copy puts there) and its cell block; a fixed-car build has no screen and is stage 3b's install.
Needs VR_PS2_DISC and VR_V05_PS2_SET (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1); no MAME. Nothing of the disc
or the ROMs is in this file: everything is read at the test's run.

The owner's mock (spec, "Why"; "Turning 3D car (Recommended)"):

                CAR SELECT              10
          <      ( car, turning )      >
                    C O U P E
      F-1   F-1 70'S   PROTOTYPE  [COUPE]  CLASSIC
            STEER TO CHOOSE   GAS TO START
"""
import dataclasses
import os
import struct

import pytest

DISC = os.environ.get("VR_PS2_DISC")


@pytest.fixture(scope="module")
def base():
    from tests.reference_sets import reference_set, required_ps2_disc
    from vrtools.arcade.romset import RomSet
    required_ps2_disc()
    return RomSet.from_zip(reference_set("VR_V05_PS2_SET") / "vr.zip", verify=False)


@pytest.fixture(scope="module")
def cars(base):
    from tests.pack_sets import arcade_cars
    return arcade_cars(DISC)


@pytest.fixture(scope="module")
def normal(base, cars):
    """(the normal build's set: the cars and the screen, the install's record of where the cars went)."""
    from vrtools.arcade.cars import install, install_cars
    return install_cars(base, cars), install._install(base, cars, None)[1]


def test_the_words_are_the_mocks():
    """The title, the five names in index order, the instruction: the mock's words exactly; the row is the mock's spacing (three
    columns between names, the highlighted name's brackets in the columns next to it); the big name letter-spaced (`C O U P E`)."""
    from vrtools.arcade.cars import screen
    from vrtools.ps2.car import NAMES
    assert screen.TITLE == "CAR SELECT"
    assert screen.NAMES == ("F-1", "F-1 70'S", "PROTOTYPE", "COUPE", "CLASSIC") == NAMES
    assert screen.INSTRUCTION == "STEER TO CHOOSE   GAS TO START"
    mock = "F-1   F-1 70'S   PROTOTYPE  [COUPE]  CLASSIC"
    hl, col = screen.highlight(3)
    row = list(screen.ROW)
    at = col - screen.ROW_CELL[1]
    row[at:at + len(hl)] = hl
    assert "".join(row).strip() == mock
    assert screen.big_name("COUPE").strip() == "C O U P E" and len({len(screen.big_name(n)) for n in screen.NAMES}) == 1
    for k in range(5):                                       # every bracket inside the row's width
        hl, col = screen.highlight(k)
        assert screen.ROW_CELL[1] <= col and col + len(hl) <= screen.ROW_CELL[1] + len(screen.ROW)
    texts = dict(screen.text_items())
    assert texts["title"] == b"CAR SELECT\0" and texts["instruction"] == b"STEER TO CHOOSE   GAS TO START\0"


@pytest.mark.xfail(strict=True, raises=__import__("vrtools.arcade.patch", fromlist=["PatchError"]).PatchError,
                   reason="known fault (vr-complete, 2026-12-14): the upstream 'cars program' block (0x28a340, 8 KB) overlaps our spawn-list room for 40 cars (0x287240..0x28a35c). This program builds the PS2 set with --no-cars, so no set has the block. See docs/ROADMAP.md, \"Faults to correct after the main features\"")
def test_the_cells_and_the_block_in_the_layout():
    """The screen's eight cells lie right after the slot cells and (stage 4) the driving cells, inside "cars RAM"; its program block is in the cars' table, in the
    run the plan measured free, and passes the layout's overlap check; the stepping's band is the other screens' threshold and the
    push more than twice it."""
    from vrtools.arcade.cars import layout, screen
    from vrtools.arcade.dirscreen import THRESHOLD
    ram = layout.block("cars RAM")
    assert screen.CELLS == layout.CELLS + layout.COPY_SIZE and ram.start <= screen.CELLS     # stage 4: after the driving cells
    assert screen.CELLS + screen.CELLS_SIZE <= ram.start + ram.size
    blk = layout.block("cars screen")
    assert (blk.space, blk.start, blk.size) == ("program", 0x28C340, 0x1000)
    layout.check_table()
    assert screen.BAND == THRESHOLD and screen.PUSH > 2 * screen.BAND


def test_the_routines_fit_and_settle():
    """The routines in ROM order (carsel first: the harness tells a set with the screen by its first word), laid out at the block,
    fit it with the tables; the layout does not depend on what the code reads."""
    from vrtools.arcade.cars import layout, screen
    blk = layout.block("cars screen")
    lay = screen.code_layout(blk.start, screen.Inputs.placeholder())
    assert list(lay)[:len(screen.ROUTINES)] == list(screen.ROUTINES) and screen.ROUTINES[0] == "carsel"
    assert lay["end"] - blk.start <= blk.size
    first = screen.routines(blk.start, lay, screen.Inputs.placeholder())["carsel"]
    assert first[:len(screen.SIGNATURE)] == screen.SIGNATURE
    rows = ((0x1A0000, 0x800000, 3000), (0x1A1000, 0x801000, 1800))
    other = screen.Inputs(0x2F0000, 0x2F1000, screen.DIRECTION_LOCKED,
                          tuple(screen.Car(0x2E0000 + k, rows if k else (), 0x28B000 + k) for k in range(5)))
    assert screen.code_layout(blk.start, other) == lay


def test_the_normal_build_has_the_screen(base, normal, record_property):
    """The normal build: the block holds the routines and tables the install lays out (the rest erased), the weather lock's handler
    names `carsel` and `start`'s jump names `cardone`; nothing else of the set differs from the install without the screen (the
    cars' own blocks and sites) but the block and the two sites. The block's room used and left is recorded."""
    from vrtools.arcade.cars import layout, screen
    from vrtools.arcade.romset import V60_PROGRAM
    from vrtools.arcade.v60asm import asm
    rs, inst = normal
    blk = layout.block("cars screen")
    inputs = screen.inputs_of(base, inst)
    lay = screen.code_layout(blk.start, inputs)
    code = b"".join(screen.routines(blk.start, lay, inputs).values())
    got = rs.program[blk.start - V60_PROGRAM:blk.start - V60_PROGRAM + blk.size]
    assert got[:len(code)] == code and set(got[len(code):]) == {0xFF}
    s = {x.name: x for x in screen.sites(base, lay)}
    assert s["the weather lock's handler"].new == asm("mov.w imm,disp[reg]", lay["carsel"], 0xA, "r25")
    assert s["start's jmp wxdone"].new == asm("jmp abs", lay["cardone"])
    for x in s.values():
        assert rs.program[x.addr - V60_PROGRAM:x.addr - V60_PROGRAM + len(x.new)] == x.new, x.name
    record_property("screen_block", {"used": len(code), "left": blk.size - len(code)})


def test_only_the_block_and_the_two_sites_differ_from_the_install_without_the_screen(base, cars, normal):
    """The normal build against the install without the screen (`install._install`, no car fixed): every member the same but the
    program ROM, and there only the screen's block and the two sites' bytes."""
    from vrtools.arcade.cars import install, layout, screen
    from vrtools.arcade.romset import V60_PROGRAM
    rs, _ = normal
    plain, _ = install._install(base, cars, None)
    assert [f.name for f in dataclasses.fields(rs) if getattr(rs, f.name) != getattr(plain, f.name)] == ["program"]
    blk = layout.block("cars screen")
    spans = [(blk.start, blk.start + blk.size)] + [(s.addr, s.addr + len(s.old)) for s in screen.sites(base)]
    diff = [i + V60_PROGRAM for i in range(len(rs.program)) if rs.program[i] != plain.program[i]]
    assert diff and all(any(lo <= d < hi for lo, hi in spans) for d in diff), [hex(d) for d in diff
                                                                                if not any(lo <= d < hi for lo, hi in spans)][:5]


def test_a_fixed_car_build_has_no_screen(base, cars):
    """`fixed_car` skips the screen: `install_cars` with a fixed car is the install without the screen byte for byte (stage 3b's),
    its block erased and the two sites the weather's own."""
    from vrtools.arcade.cars import install, install_cars, layout, screen
    from vrtools.arcade.romset import V60_PROGRAM
    rs = install_cars(base, cars, fixed_car=3)
    assert rs.to_files() == install._install(base, cars, 3)[0].to_files()
    blk = layout.block("cars screen")
    assert set(rs.program[blk.start - V60_PROGRAM:blk.start - V60_PROGRAM + blk.size]) == {0xFF}
    screen.sites(rs)                                         # the weather's own instructions still there


def test_each_cars_entry_names_its_body_preview_and_cells(base, normal, record_property):
    """Each car's entry: the F-1's body is the car table's first record (read from the set), no preview, index 0's cell block; car
    k's body is its install record, its cell block the install's, and its preview two uploads (the body, then the four wheels) whose
    words are exactly the words its whole copy puts at the same polygon-RAM addresses (the lock pass's copy writes the same there).
    The preview's sizes are recorded."""
    from vrtools.arcade.cars import install, layout, screen
    from vrtools.arcade.romset import V60_BOOT
    rs, inst = normal
    cars = screen.cars_of(base, inst)
    assert cars[0].body == struct.unpack_from("<I", base.boot, install.CAR_TABLE - V60_BOOT)[0] and cars[0].rows == ()
    assert [c.cells for c in cars] == [inst.cells[k] for k in range(5)]
    sizes = {}
    for k in range(1, 5):
        img = inst.images[k]
        assert cars[k].body == inst.records[k]["body"]
        assert len(cars[k].rows) == 2
        (s0, a0, n0), (s1, a1, n1) = cars[k].rows
        assert a0 == img.starts["body"] and a1 == img.starts["wheel_fl"]
        assert a1 + n1 == img.starts["shadow"]                # the four wheels, whole, and nothing after them
        whole = {a: n for _, a, n in img.chunk1 + img.chunk2}
        off = layout.BANK * layout.BANK_SIZE - layout.WINDOW
        for src, adr, n in cars[k].rows:
            assert rs.data[off + src:off + src + 4 * n] == img.words[4 * (adr - layout.POLY_RAM[0]):4 * (adr - layout.POLY_RAM[0] + n)]
        sizes[k] = n0 + n1
        assert whole
    record_property("preview_words", sizes)


def test_a_site_or_the_block_not_as_expected_is_refused(base, cars):
    """The install refuses, writing nothing, a set whose weather lock's handler is not the weather's (named), a set whose `start`
    jumps to neither `wxdone` nor `dirdone` (neither chain: both named), and a set whose screen block is not erased."""
    from vrtools.arcade.cars import install_cars, layout, screen
    from vrtools.arcade.patch import PatchError
    from vrtools.arcade.romset import V60_PROGRAM
    for name, match in (("the weather lock's handler", "the weather lock's handler"),
                        ("start's jmp wxdone", "neither COURSE WEATHER's .* nor COURSE DIRECTION's")):
        s = next(x for x in screen.sites(base) if x.name == name)
        prog = bytearray(base.program)
        prog[s.addr - V60_PROGRAM + len(s.old) - 1] ^= 0xFF
        with pytest.raises(PatchError, match=match):
            install_cars(dataclasses.replace(base, program=bytes(prog)), cars)
    blk = layout.block("cars screen")
    prog = bytearray(base.program)
    prog[blk.start - V60_PROGRAM + 5] = 0
    with pytest.raises(PatchError, match="cars screen"):
        install_cars(dataclasses.replace(base, program=bytes(prog)), cars)


def test_the_screen_code_reads_and_writes_only_its_cells_and_the_index(normal):
    """Every absolute RAM operand of the screen's routines is one of its cells, the index, the direction word's phase byte, the
    select countdown, the wheel's two values, the gas edge, the list pointer, the HUD printer's colour cell or the bank register: a
    disassembly of the block's routines."""
    from vrtools.arcade import disasm
    from vrtools.arcade.cars import layout, screen
    from vrtools.arcade.dirscreen import DIR_PHASE, EDGE, TIMER, WHEEL, WHEEL_PREV
    from vrtools.arcade.hudname import ATTR
    from vrtools.arcade.weather.carrier import BANKREG, LIST_PTR
    rs, inst = normal
    blk = layout.block("cars screen")
    lay = screen.code_layout(blk.start, screen.Inputs(0, 0, screen.WEATHER_LOCKED, screen.cars_of(rs, inst)))
    lines = disasm.listing_bytes(rs.program[blk.start - 0x200000:lay["cartable"] - 0x200000], blk.start)
    ram = {v for v in disasm.immediates(lines, 0x400000, 0xFFFFFF) if 0x500000 <= v < 0x600000 or v == BANKREG}
    allowed = {screen.CELLS + k for k in range(screen.CELLS_SIZE)} | {layout.CAR_BYTE, DIR_PHASE, TIMER, WHEEL, WHEEL_PREV, EDGE,
                                                                       LIST_PTR, ATTR, BANKREG}
    assert ram and ram <= allowed, sorted(hex(v) for v in ram - allowed)


# ---- fix round 1 (the review's Important 1): without the weather, CAR SELECT chains off COURSE DIRECTION's lock -----------------
@pytest.fixture(scope="module")
def dry_base(tmp_path_factory):
    """Pack 2 built from the tree without the weather and without the cars (`--no-weather --no-cars`), once a session."""
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip
    from vrtools.arcade.romset import RomSet
    return RomSet.from_zip(built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, weather=False, cars=False) / "vr.zip",
                           verify=False)


@pytest.mark.parametrize("variant", ["weather", "direction"])
def test_the_chain_follows_the_last_screen_before_the_lock(base, dry_base, cars, variant):
    """With the weather (the normal set) CAR SELECT follows COURSE WEATHER's lock; without it (`--no-weather`) COURSE DIRECTION's: the
    lock's handler in that screen's selector (`wxsel` / `dirsel`) names `carsel`, `start`'s jump to that screen's lock look (`wxdone`
    / `dirdone`) names `cardone`, `carsel` takes that screen's LOCKED phase (4 / 2) as its first pass's mark (any other phase hands
    the entity to the game's lock handler), holds that screen's lock look (`wxcursor` / `dirdone`) and `cardone` falls back to that
    screen's look; the install succeeds and writes exactly that."""
    from vrtools.arcade.cars import install, install_cars, layout, screen
    from vrtools.arcade.directory import directory_layout
    from vrtools.arcade.dirscreen import COURSE_LOCK, DIR_PHASE
    from vrtools.arcade.romset import V60_PROGRAM
    from vrtools.arcade.v60asm import asm
    rs0 = base if variant == "weather" else dry_base
    ch = screen.chain_of(rs0)
    lay_dir = directory_layout()
    w = screen.weather_code()
    want = {"weather": ("weather", 4, w["wxcursor"], w["wxdone"], (w["wxsel"], w["wxdraw"])),
            "direction": ("direction", 2, lay_dir["dirdone"], lay_dir["dirdone"], (lay_dir["dirsel"], lay_dir["dirdone"]))}[variant]
    assert (ch.name, ch.mark, ch.hold, ch.fallback) == want[:4]
    assert want[4][0] <= ch.lock < want[4][1]
    assert ch.mark == (screen.WEATHER_LOCKED if variant == "weather" else screen.DIRECTION_LOCKED)
    rs = install_cars(rs0, cars)
    inst = install._install(rs0, cars, None)[1]
    blk = layout.block("cars screen")
    inputs = screen.inputs_of(rs0, inst)
    lay = screen.code_layout(blk.start, inputs)
    code = b"".join(screen.routines(blk.start, lay, inputs).values())
    assert rs.program[blk.start - V60_PROGRAM:blk.start - V60_PROGRAM + len(code)] == code
    for site in screen.sites(rs0, lay):
        assert rs.program[site.addr - V60_PROGRAM:site.addr - V60_PROGRAM + len(site.new)] == site.new, site.name
    carsel = screen.routines(blk.start, lay, inputs)["carsel"]
    assert asm("cmp.b imm,abs", ch.mark, DIR_PHASE) in carsel and asm("jmp abs", ch.hold) in carsel
    assert asm("mov.w imm,disp[reg]", COURSE_LOCK, 0xA, "r25") in carsel
    assert asm("jmp abs", ch.fallback) in screen.routines(blk.start, lay, inputs)["cardone"]


def test_linked_play_never_reaches_car_select(base, normal):
    """The review's (b), by the code path (linked play needs a second cabinet; forcing its flag 0x40dc8c headless across the course
    lock stops the game's logic frames, the game waiting for the link: fix round 1's probe, out/p95/stage3a/runs/linked_*): CAR
    SELECT is entered only through the chained screen's lock (`carsel`'s address is an operand once in the program and boot ROMs, at
    that site; `cardone`'s once, at `start`'s jump), and in linked play the course lock never opens a select screen: `olock` (origpic's
    `dirlock`, at the course lock handler's site) tests the linked flag first and installs the game's own handler 0xfc27be. With the
    index cleared by `_f1_only` in both hooks (tests/test_cars_install.py), linked play stays on the F-1."""
    from vrtools.arcade import disasm, tencourse
    from vrtools.arcade.cars import layout, screen
    from vrtools.arcade.directory import directory_layout
    from vrtools.arcade.dirscreen import LINKED, LOCK_PATTERN, LOCK_SITE
    from vrtools.arcade.origpic import origpic_layout
    from vrtools.arcade.romset import V60_BOOT
    from vrtools.arcade.v60asm import asm
    rs, inst = normal
    blk = layout.block("cars screen")
    lay = screen.code_layout(blk.start, screen.inputs_of(base, inst))
    s = {x.name: x for x in screen.sites(base, lay)}
    for name, target in (("carsel", s["the weather lock's handler"].addr), ("cardone", s["start's jmp wxdone"].addr)):
        refs = disasm.find_refs(rs, lay[name])
        assert len(refs) == 1 and target <= refs[0] < target + 9, (name, [hex(a) for a in refs])
    ol = origpic_layout(tencourse.origpic_address(), directory_layout())["olock"]     # `dirlock` with origpic's handlers
    assert rs.boot[LOCK_SITE - V60_BOOT:LOCK_SITE - V60_BOOT + 6] == asm("jsr abs", ol)
    lines = disasm.listing(rs, ol, 2)
    assert rs.program[ol - 0x200000:ol - 0x200000 + 8] == asm("cmp.b imm,abs", 0, LINKED) and lines[1].text.split()[0] == "bne"
    orig = int(lines[1].text.split()[-1], 16)                          # the linked branch's target: the game's own handler
    code = rs.program[orig - 0x200000:orig - 0x200000 + 16].lstrip(asm("nop"))
    assert code.startswith(LOCK_PATTERN), code.hex()
