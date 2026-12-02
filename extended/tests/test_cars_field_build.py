"""Cars stage 5, build level (docs/superpowers/plans/2026-11-27-cars-stage-5-field.md): the field's pace and the clock follow the car,
an entry remembers its car. The four disc cars installed on the v0.5 PS2 Tracks set (VR_V05_PS2_SET, which the tree's `--no-cars`
build is member for member), as test_cars_driving_build does: the tunes' `pace` and `clock`; the four in-place sites of the opponents'
working performance and force and the pit lane's extension; index 0's field cells the game's own values read from the set, each car's
its factors on them; the stretched force table of a car faster than the F-1; the field cells copied with the others; the scaling and
the record's mark on hook A's index != 0 path only; the ranking page's site (`--no-cars` untouched: tests/test_cars_sets_build.py's
test_cars_false_is_v05_member_for_member builds it and compares every member with v0.5's; a set without the weather:
test_cars_field_mame's race on it). Needs
VR_PS2_DISC and VR_V05_PS2_SET (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1); no MAME. Nothing of the disc or the
ROMs in this file: everything is read at the test's run."""
import os
import struct

import pytest

DISC = os.environ.get("VR_PS2_DISC")
BEND, SLOPE, FORCE, PIT = 0xFEC742, 0xFEC777, 0xFED47F, 0xFEA43E     # the sites (the plan section 2, 4)
BEND2 = 0xFEC78D
ROW_PRINTER_PICTURE = 0xFC3E91                                         # the row printer's `jsr` of the view's picture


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
def installed(base, cars):
    from vrtools.arcade.cars import install
    return install._install(base, cars, None)


def _f32(bits: int) -> float:
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def _bits(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


def _u32(region: bytes, base: int, addr: int) -> int:
    return struct.unpack_from("<I", region, addr - base)[0]


def _boot(rs, addr: int, n: int) -> bytes:
    from vrtools.arcade.romset import V60_BOOT
    return rs.boot[addr - V60_BOOT:addr - V60_BOOT + n]


def _game(base) -> dict:
    """The game's values at the field's sites as the v0.5 set's code holds them, read here independently of `field`."""
    from vrtools.arcade.romset import V60_BOOT
    g = {"bend": _u32(base.boot, V60_BOOT, BEND + 3), "slope": _u32(base.boot, V60_BOOT, SLOPE + 3),
         "bend2": _u32(base.boot, V60_BOOT, BEND2 + 3), "force": (FORCE + _u32(base.boot, V60_BOOT, FORCE + 4)) & 0xFFFFFFFF}
    pit_at = (PIT + _u32(base.boot, V60_BOOT, PIT + 3)) & 0xFFFFFFFF
    g["pit"] = _u32(base.boot, V60_BOOT, pit_at)
    assert _boot(base, BEND, 3) == bytes.fromhex("2d20f4") and _boot(base, SLOPE, 3) == bytes.fromhex("2d80f4")
    assert _boot(base, FORCE, 4) == bytes.fromhex("2dc0ccf2") and _boot(base, PIT, 3) == bytes.fromhex("8480f2")
    return g


def _field(rs, inst, k) -> bytes:
    """Car k's field cells as the set holds them (right after its driving block: hook B copies all three)."""
    from vrtools.arcade.cars import layout
    from vrtools.arcade.romset import V60_PROGRAM
    at = inst.cells[k] - V60_PROGRAM + layout.CELLS_SIZE + layout.DRIVE_SIZE
    return rs.program[at:at + layout.FIELD_SIZE]


def test_the_tunes_carry_pace_and_clock():
    from vrtools.arcade.cars import screen, tune
    assert tuple(tune.TUNES) == screen.NAMES
    assert tune.TUNES["F-1"].pace == 1.0 and tune.TUNES["F-1"].clock == 1.0
    for name, t in tune.TUNES.items():
        assert 0.5 <= t.pace <= 2.0 and 0.5 <= t.clock <= 2.0, name
        # T5-R2 (spec section 6: "the clock factor its inverse"): both are the measured ratio's 4-decimal roundings (pace the mean
        # ratio, clock its inverse), so the clock is 1 / pace within the two roundings: 0.5e-4 on the clock, 0.5e-4 / pace^2 from pace's
        assert abs(t.clock - 1.0 / t.pace) <= 0.5e-4 + 0.5e-4 / t.pace ** 2, (name, t.pace, t.clock, 1.0 / t.pace)
    assert tune.TUNES["F-1 70'S"].pace > 1.0            # measured: the F-1 70'S laps quicker than the F-1 (the stretched force)


def test_the_field_cells_follow_the_driving_cells_in_the_copy():
    from vrtools.arcade.cars import layout, screen
    assert layout.FIELD == layout.DRIVE + layout.DRIVE_SIZE
    assert layout.COPY_SIZE == layout.CELLS_SIZE + layout.DRIVE_SIZE + layout.FIELD_SIZE
    assert screen.CELLS == layout.CELLS + layout.COPY_SIZE
    ram = layout.block("cars RAM")
    assert screen.CELLS + screen.CELLS_SIZE <= layout.FIELD_RECORD
    assert layout.FIELD_RECORD + 96 <= layout.FIELD_SAVED and layout.FIELD_SAVED + 4 <= ram.start + ram.size


def test_index_zero_field_cells_are_the_games_values(base, installed):
    from vrtools.arcade.cars import field
    rs, inst = installed
    g, c = _game(base), _field(rs, inst, 0)
    assert g["bend"] == g["bend2"]
    cell = lambda off, fmt="<I": struct.unpack_from(fmt, c, off)[0]
    assert cell(field.F_PACE) == _bits(1.0)
    assert cell(field.F_BEND) == g["bend"] and cell(field.F_SLOPE) == g["slope"] and cell(field.F_FORCE) == g["force"]
    assert cell(field.F_CLOCK) == 0x10000 and cell(field.F_PIT) == g["pit"]
    assert c[field.F_PENDING] == 0


def test_each_cars_field_cells_are_the_f1s_by_its_factors(base, installed, record_property):
    from vrtools.arcade.cars import field, layout, screen
    from vrtools.arcade.cars.tune import TUNES
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
    rs, inst = installed
    g = _game(base)
    seen = {}
    for k, name in enumerate(screen.NAMES[1:], start=1):
        t, c = TUNES[name], _field(rs, inst, k)
        cell = lambda off, fmt="<I": struct.unpack_from(fmt, c, off)[0]
        assert cell(field.F_PACE) == _bits(t.pace), name
        assert cell(field.F_BEND) == _bits(_f32(g["bend"]) * t.pace), name
        assert cell(field.F_SLOPE) == _bits(_f32(g["slope"]) * t.pace), name
        assert cell(field.F_CLOCK) == round(t.clock * 0x10000), name
        assert cell(field.F_PIT) == (g["pit"] * round(t.clock * 0x10000) + 0x8000) >> 16, name
        assert c[field.F_PENDING] == 1, name
        if t.pace <= 1.0:
            assert cell(field.F_FORCE) == g["force"], name
        else:                                            # stretched: entry v is the game's entry int(v / pace)
            blk = layout.block("cars field")
            at = cell(field.F_FORCE)
            assert blk.start <= at and at + 4 * field.FORCE_ENTRIES <= blk.start + blk.size, name
            mine = struct.unpack_from(f"<{field.FORCE_ENTRIES}f", rs.program, at - V60_PROGRAM)
            game = struct.unpack_from(f"<{field.FORCE_ENTRIES}f", base.boot, g["force"] - V60_BOOT)
            for v in range(field.FORCE_ENTRIES):
                assert mine[v] == game[min(field.FORCE_ENTRIES - 1, int(v / t.pace))], (name, v)
            last = max(v for v in range(field.FORCE_ENTRIES) if mine[v] != 0.0)
            assert last > max(v for v in range(field.FORCE_ENTRIES) if game[v] != 0.0), name
            seen[name] = last
    record_property("stretched_force_last_kmh", seen)


def test_the_sites_read_their_cells_in_place(base, installed):
    from vrtools.arcade.cars import layout
    rs, _ = installed
    cell = lambda off: struct.pack("<I", layout.FIELD + off)
    from vrtools.arcade.cars import field
    assert _boot(rs, BEND, 7) == bytes.fromhex("2d20f3") + cell(field.F_BEND)
    assert _boot(rs, BEND2, 8) == bytes.fromhex("2d80f3") + cell(field.F_BEND) + b"\x78"
    assert _boot(rs, SLOPE, 8) == bytes.fromhex("2d80f3") + cell(field.F_SLOPE) + b"\x78"
    assert _boot(rs, FORCE, 9) == bytes.fromhex("2dc0ccfb") + cell(field.F_FORCE) + b"\x78"
    # the pit lane's extension: its first operand an absolute cell, its second (the clock, PC-relative) the same bytes
    assert _boot(rs, PIT, 12) == bytes.fromhex("8480f3") + cell(field.F_PIT) + _boot(base, PIT + 7, 5)
    for a, n in ((BEND, 7), (BEND2, 8), (SLOPE, 8), (FORCE, 9), (PIT, 12)):
        assert len(_boot(rs, a, n)) == n


def test_the_scaling_and_the_mark_are_on_hook_as_car_path_only(installed):
    """Hook A's index-0 path is exactly stage 0's three instructions: `cmp.b #0, index`, `bne a_car`, `jmp SUBMIT` (the bytes, so
    index 0 runs nothing else); the field's scaling, the time record pointer's restore and the record's mark lie after `a_car` (the
    index != 0 path). Hook B's index-0 path up to its copy is exactly: `pushm SAVE`, `cmp.b #0, index`, `be b_cells`, then at
    `b_cells` the index read, its cell block's address from the five-word table (index 0's the game's own values), the copy's
    destination, its count COPY_SIZE / 2 halfwords and `movcu.h` (fix round 1, item a). The count is stage 5's for index 0 too:
    FIELD_SIZE more bytes copied in the load's re-sync pass, once a load."""
    from vrtools.arcade.cars import install, layout
    from vrtools.arcade.romset import V60_PROGRAM
    from vrtools.arcade.v60asm import asm, branch
    rs, inst = installed
    lab = inst.labels
    at = lambda a, n: rs.program[a - V60_PROGRAM:a - V60_PROGRAM + n]
    a = lab["hook_a"]
    cmp = asm("cmp.b imm,abs", 0, layout.CAR_BYTE)
    bne = branch("bne", a + len(cmp), lab["a_car"])
    jmp = asm("jmp abs", install.SUBMIT)
    assert (lab["a_submit"], lab["a_car"]) == (a + len(cmp) + len(bne), a + len(cmp) + len(bne) + len(jmp))
    assert at(a, lab["a_car"] - a) == cmp + bne + jmp
    for name in ("a_scale", "a_mark", "r_kept"):              # r_kept: the time record pointer put back at the race's end
        assert lab[name] > lab["a_car"], name
    b = lab["hook_b"]
    head = asm("pushm imm", install.SAVE) + asm("cmp.b imm,abs", 0, layout.CAR_BYTE)
    assert at(b, len(head) + 2) == head + branch("be", b + len(head), lab["b_cells"])
    c = lab["b_cells"]
    read = asm("movz.bw abs,reg", layout.CAR_BYTE, "r5")
    probe = asm("mov.w abs(reg),reg", 0x12345678, "r5", "r1")
    k = probe.index(bytes.fromhex("78563412"))
    table = struct.unpack_from("<I", at(c + len(read) + k, 4))[0]
    assert [_u32(rs.program, V60_PROGRAM, table + 4 * i) for i in range(5)] == [inst.cells[i] for i in range(5)]
    copy = (read + asm("mov.w abs(reg),reg", table, "r5", "r1") + asm("mov.w imm,reg", layout.CELLS, "r2")
            + asm("mov.w imm,reg", layout.COPY_SIZE // 2, "r3") + asm("movcu.h [reg],reg,[reg],reg", "r1", "r3", "r2", "r3"))
    assert at(c, len(copy)) == copy
    assert layout.COPY_SIZE == layout.CELLS_SIZE + layout.DRIVE_SIZE + layout.FIELD_SIZE


def test_the_ranking_pages_row_shows_the_mark(base, installed):
    from vrtools.arcade.cars import records
    from vrtools.arcade.romset import V60_BOOT
    from vrtools.arcade.v60asm import asm
    rs, inst = installed
    old = _boot(base, ROW_PRINTER_PICTURE, 6)
    assert old[:2] == bytes.fromhex("e8f2")                       # jsr FF9436[PC]
    assert (ROW_PRINTER_PICTURE + _u32(base.boot, V60_BOOT, ROW_PRINTER_PICTURE + 2)) & 0xFFFFFF == records.PICTURE
    assert _boot(rs, ROW_PRINTER_PICTURE, 6) == asm("jsr abs", inst.labels["mark"])
    assert records.car_of(bytes(12) + b"\x00\x00\x00\x00" + bytes(8)) == 0
    assert records.car_of(bytes(12) + b"\xff\xff\xff\xff" + bytes(8)) == 0
    assert records.car_of(bytes(12) + b"\x2a\x01\x03\x00" + bytes(8)) == 3
    assert records.car_of(bytes(12) + b"\x2a\x01\x05\x00" + bytes(8)) == 0
    assert [records.MARKS[k] for k in range(5)] == list(records.MARKS)


def test_every_time_record_word_is_checked_at_the_build(base):
    """Fix round 1 (d): `lay_out` reads every time record the set holds (the original tables and each entry's race blob, reverse
    variants too, three variants x four levels) and refuses a word outside 1..RECORD_WORD_MAX (`a_scale` scales all 24 words: a
    sentinel would be changed, a bigger word overflow the fixed point). The set's own records pass (every word a time, none unused:
    the 24 words of a record are all times); a record doctored with a 0 or a word over the bound is refused, named."""
    import dataclasses

    from vrtools.arcade.cars import field
    from vrtools.arcade.patch import PatchError
    from vrtools.arcade.race import TIME_TABLES
    from vrtools.arcade.romset import V60_BOOT
    recs = field.time_records(base)
    assert len(recs) == 3 * 3 * 4 + 3 * 4 * sum(1 for n in recs if n.startswith("entry") and n.endswith("variant 0, level 0"))
    assert all(0 < w <= field.RECORD_WORD_MAX for ws in recs.values() for w in ws)
    field.lay_out(base)
    at = _u32(base.boot, V60_BOOT, _u32(base.boot, V60_BOOT, TIME_TABLES[0]))       # variant 0, data index 0, level 0
    for k, bad in ((23, 0), (5, field.RECORD_WORD_MAX + 1), (0, 0xFFFFFFFF)):
        boot = bytearray(base.boot)
        struct.pack_into("<I", boot, at - V60_BOOT + 4 * k, bad)
        with pytest.raises(PatchError, match=rf"variant 0, data index 0, level 0: time record words \[\({k}, {bad}\)\]"):
            field.lay_out(dataclasses.replace(base, boot=bytes(boot)))


@pytest.mark.parametrize("clock", [0.9995, 0.999, 0.9986])
def test_a_clock_lowering_a_start_by_one_or_two_counts_is_refused(base, clock):
    """Fix round 1 (c): a car's clock factor whose scaling lowers any record's start time by 1 or 2 counts (not 0) is refused with
    the reason (the tests' green: the countdown's first fall of 1 or 2 counts); the tunes' factors under 1 lower every start by 12
    or more (tuning 1: the F-1 70'S's clock 0.9925, the only one under 1; 60 with the first values), and a factor lowering by 3
    passes."""
    import dataclasses

    from vrtools.arcade.cars import field
    from vrtools.arcade.patch import PatchError
    tunes = dict(field.TUNES, COUPE=dataclasses.replace(field.TUNES["COUPE"], clock=clock))
    with pytest.raises(PatchError, match=r"COUPE: a clock factor of .* by [12] count\(s\): the tests read a fall of 1 or 2 counts"):
        field.lay_out(base, tunes)
    field.lay_out(base, dict(field.TUNES, COUPE=dataclasses.replace(field.TUNES["COUPE"], clock=0.998)))
    drops = {n: min(ws[0] - field.scaled_word(ws[0], field.clock_fixed(t.clock)) for ws in field.time_records(base).values())
             for n, t in field.TUNES.items() if t.clock < 1}
    assert min(drops.values()) >= 12, drops
