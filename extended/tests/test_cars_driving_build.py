"""Cars stage 4, build level (docs/superpowers/plans/2026-11-27-cars-stage-4-driving.md): each car's driving as a block of parameters on
the arcade's own model. The four disc cars installed on the v0.5 PS2 Tracks set (VR_V05_PS2_SET, which the tree's `--no-cars` build
is member for member), as test_cars_install does: the tunes; index 0's driving block is the game's own values read from the set;
each car's block its factors on them; every site reads its cell in place (the slide threshold through a stub of the same
instruction count); the wheelspin rules and the launch's grip floor the same bytes for every car; RAIN's shared sites (each car's
wet value its dry value by the F-1's factor); a set without the weather; the refusals. Needs VR_PS2_DISC and VR_V05_PS2_SET (skips
without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1); no MAME. Nothing of the disc or the ROMs in this file: everything is read at
the test's run."""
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
def installed(base, cars):
    from vrtools.arcade.cars import install
    return install._install(base, cars, None)


def _f32(bits: int) -> float:
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def _bits(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


def _u32(region: bytes, base: int, addr: int) -> int:
    return struct.unpack_from("<I", region, addr - base)[0]


def _block(rs, inst, k) -> bytes:
    """Car k's driving block as the set holds it (right after its slot cells: hook B copies both)."""
    from vrtools.arcade.cars import layout
    from vrtools.arcade.romset import V60_PROGRAM
    at = inst.cells[k] - V60_PROGRAM + layout.CELLS_SIZE
    return rs.program[at:at + layout.DRIVE_SIZE]


def _cell(block: bytes, off: int, fmt: str = "<I"):
    return struct.unpack_from(fmt, block, off)[0]


def _game(base) -> dict:
    """The game's own driving values as the v0.5 set's code holds them, read here independently of `driving`: each site's
    immediate (the bits) or the table its PC-relative operand names; the weather's three shared sites from its stubs' dry paths."""
    from vrtools.arcade.romset import V60_BOOT
    from vrtools.arcade.weather import handling
    imm = lambda a, am: _u32(base.boot, V60_BOOT, a + am + 1)
    pcrel = lambda a, am: (a + imm(a, am)) & 0xFFFFFFFF
    out = {"pedal_a": imm(0xFED014, 2), "pedal_e": imm(0xFED02D, 2), "torque_manual": pcrel(0xFED073, 3),
           "torque_auto": pcrel(0xFED092, 3), "ratios": pcrel(0xFED07C, 3), "drag": pcrel(0xFED0BC, 3), "brake": imm(0xFED153, 2),
           "clamp": imm(0xFED183, 2), "inverse_mass": imm(0xFED20E, 2), "steer": imm(0xFEB1F1, 2), "steer_inv": imm(0xFEB21A, 2)}
    assert pcrel(0xFED09B, 3) == pcrel(0xFED252, 3) == out["ratios"]
    stub = handling.stub_labels()
    dry = lambda name, n: base.boot[stub[name + "_dry"] - V60_BOOT:stub[name + "_dry"] - V60_BOOT + n]
    assert dry("brake", 8) == handling.SITE["brake"].original and dry("slide", 8) == handling.SITE["slide"].original
    assert struct.unpack_from("<I", dry("brake", 8), 3)[0] == out["clamp"]
    g = dry("grip", 7)
    assert g[:3] == bytes.fromhex("2d34f3")                       # the stub's dry path: mov.w abs, R20
    out["grip_cell"] = struct.unpack_from("<I", g, 3)[0]
    out["slide"] = struct.unpack_from("<h", dry("slide", 8), 3)[0]
    out["slide_neg"] = struct.unpack_from("<h", base.boot, 0xFED8C9 - V60_BOOT + 3)[0]
    w = base.boot[0xFE1103 - V60_BOOT:0xFE1103 - V60_BOOT + 12]   # the single cabinet's write of the grip base
    assert w[:3] == bytes.fromhex("2d80f4") and struct.unpack_from("<I", w, 8)[0] == out["grip_cell"]
    out["grip"] = struct.unpack_from("<i", w, 3)[0]
    return out


def test_the_tunes_are_five_cars_in_index_order_the_f1_all_one():
    from vrtools.arcade.cars import screen, tune
    assert tuple(tune.TUNES) == screen.NAMES
    names = [f.name for f in dataclasses.fields(tune.CarTune)]
    for need in ("top_speed", "torque", "drag", "inverse_mass", "brake", "coast", "grip", "slide", "steer"):
        assert need in names
    assert all(getattr(tune.TUNES["F-1"], n) == 1.0 for n in names)
    with pytest.raises(dataclasses.FrozenInstanceError):
        tune.TUNES["COUPE"].torque = 2.0
    with pytest.raises(ValueError, match="torque"):
        tune.CarTune(torque=0.0)


def test_index_zero_reads_the_games_own_driving_values(base, installed):
    from vrtools.arcade.cars import driving, layout
    from vrtools.arcade.weather.tune import HandlingTune
    rs, inst = installed
    g, b, t = _game(base), _block(rs, inst, 0), HandlingTune()
    for name, off in (("pedal_a", driving.D_PEDAL_A), ("pedal_e", driving.D_PEDAL_E), ("torque_manual", driving.D_TORQUE_MANUAL),
                      ("torque_auto", driving.D_TORQUE_AUTO), ("ratios", driving.D_RATIOS), ("drag", driving.D_DRAG),
                      ("brake", driving.D_BRAKE), ("clamp", driving.D_CLAMP), ("inverse_mass", driving.D_INVERSE_MASS),
                      ("steer", driving.D_STEER), ("steer_inv", driving.D_STEER_INV), ("grip_cell", driving.D_GRIP_AT)):
        assert _cell(b, off) == g[name], name
    assert _cell(b, driving.D_SLIDE, "<h") == g["slide"] and _cell(b, driving.D_SLIDE_NEG, "<h") == g["slide_neg"] == -g["slide"]
    assert _cell(b, driving.D_WET_CLAMP) == _bits(t.brake_clamp)
    assert _cell(b, driving.D_WET_SLIDE, "<i") == t.slide_threshold
    assert _cell(b, driving.D_WET_GRIP, "<i") == g["grip"] + t.grip_change
    assert layout.DRIVE == layout.CELLS + layout.CELLS_SIZE and layout.COPY_SIZE == layout.CELLS_SIZE + layout.DRIVE_SIZE + layout.FIELD_SIZE


def test_each_cars_block_is_the_f1s_values_by_its_factors(base, installed, record_property):
    from vrtools.arcade.cars import driving, layout, screen
    from vrtools.arcade.cars.tune import TUNES
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
    from vrtools.arcade.weather.tune import HandlingTune
    rs, inst = installed
    g, t = _game(base), HandlingTune()
    f = lambda k: _f32(g[k])
    near = lambda bits, x: bits == _bits(x)
    sizes = {}
    for k in range(1, 5):
        name, tu, b = screen.NAMES[k], TUNES[screen.NAMES[k]], _block(rs, inst, k)
        e = f("pedal_e") * tu.coast
        assert near(_cell(b, driving.D_PEDAL_E), e) and near(_cell(b, driving.D_PEDAL_A), 1.0 + e), name
        for off, x in ((driving.D_BRAKE, f("brake") * tu.brake), (driving.D_CLAMP, f("clamp") * tu.brake),
                       (driving.D_INVERSE_MASS, f("inverse_mass") * tu.inverse_mass), (driving.D_STEER, f("steer") * tu.steer),
                       (driving.D_STEER_INV, f("steer_inv") / tu.steer)):
            assert near(_cell(b, off), x), (name, off)
        assert _cell(b, driving.D_GRIP_AT) == layout.DRIVE + driving.D_GRIP
        grip, slide = round(g["grip"] * tu.grip), round(g["slide"] * tu.slide)
        assert _cell(b, driving.D_GRIP, "<i") == grip and _cell(b, driving.D_SLIDE, "<h") == slide
        assert _cell(b, driving.D_SLIDE_NEG, "<h") == -slide
        for off, game, n, factor in ((driving.D_TORQUE_MANUAL, "torque_manual", driving.TORQUE_ENTRIES, tu.torque),
                                     (driving.D_TORQUE_AUTO, "torque_auto", driving.TORQUE_ENTRIES, tu.torque),
                                     (driving.D_RATIOS, "ratios", driving.RATIO_ENTRIES, 1.0 / tu.top_speed),
                                     (driving.D_DRAG, "drag", driving.DRAG_ENTRIES, tu.drag)):
            at = _cell(b, off)
            if factor == 1.0:
                assert at == g[game], (name, game, "the game's own table")
                continue
            assert layout.block("cars driving").start <= at < layout.block("cars driving").start + layout.block("cars driving").size
            mine = struct.unpack_from(f"<{n}I", rs.program, at - V60_PROGRAM)
            theirs = struct.unpack_from(f"<{n}f", base.boot, g[game] - V60_BOOT)
            assert all(near(a, x * factor) for a, x in zip(mine, theirs)), (name, game)
            sizes[(name, game)] = 4 * n
    record_property("tables_bytes", sizes)


def test_every_site_reads_its_cell_in_place(base, installed):
    from vrtools.arcade import disasm
    from vrtools.arcade.cars import driving, layout
    from vrtools.arcade.romset import V60_BOOT
    rs, _ = installed
    assert len(driving.SITES) == 13
    for s in driving.SITES:
        old = base.boot[s.address - V60_BOOT:s.address - V60_BOOT + s.length]
        new = rs.boot[s.address - V60_BOOT:s.address - V60_BOOT + s.length]
        assert old[:s.am] == new[:s.am] == s.prefix and old[s.am + 5:] == new[s.am + 5:] == s.suffix, s.name
        assert old[s.am] == s.mode and new[s.am] == (0xF3 if s.mode == 0xF4 else 0xFB), s.name
        assert _u32(new, 0, s.am + 1) == layout.DRIVE + s.cell, s.name
        [line] = disasm.listing(rs, s.address, 1)
        assert len(line.bytes) == s.length and f"{layout.DRIVE + s.cell:X}" in line.text, (s.name, line.text)


def _walk(rs, start: int, lat: int, cells: dict[int, int]) -> tuple[int, int]:
    """(instructions run, where it leaves) from `start` in a DRY game (the weather byte 0) with the player's lateral demand `lat`, over
    the few forms the slide test's paths hold: jmp, cmp.b with the weather byte, cmp.h of a threshold (an immediate, or a cell of
    `cells`) with 154[R25], the conditional branches. Leaves at the slide routine's two continuations."""
    from vrtools.arcade import disasm
    from vrtools.arcade.weather import WEATHER_BYTE
    at, n, flags = start, 0, None
    while at not in (0xFED8D4, 0xFED97E):
        [ln] = disasm.listing(rs, at, 1)
        op, *args = ln.text.replace(",", " ").split()
        n += 1
        if op == "jmp":
            at = int(args[0], 16)
            continue
        if op == "cmp.b":
            assert args[1] == f"{WEATHER_BYTE:X}" and args[0] == "#1", ln.text
            flags = -1                                           # 0 - 1: not equal, less
        elif op == "cmp.h":
            assert args[1] == "154[R25]", ln.text
            thr = struct.unpack("<h", struct.pack("<H", int(args[0][1:], 16)))[0] if args[0][0] == "#" else cells[int(args[0], 16)]
            flags = lat - thr
        else:
            taken = {"bgt": flags > 0, "ble": flags <= 0, "bge": flags >= 0, "blt": flags < 0, "bne": flags != 0, "be": flags == 0}[op]
            if taken:
                at = int(args[0], 16)
                continue
        at += len(ln.bytes)
    return n, at


def test_the_slide_thresholds_stub_runs_as_many_instructions_as_the_games_test(base, installed):
    """The plan §4: the slide threshold through the cars' stub, on each of the three paths (over the threshold either way, inside
    it), runs as many instructions in a DRY game as v0.5's weather stub and the game's two tests did, and leaves where they left."""
    from vrtools.arcade.cars import driving, layout
    rs, inst = installed
    b = _block(rs, inst, 0)
    cells = {layout.DRIVE + driving.D_SLIDE: _cell(b, driving.D_SLIDE, "<h"),
             layout.DRIVE + driving.D_SLIDE_NEG: _cell(b, driving.D_SLIDE_NEG, "<h")}
    thr = cells[layout.DRIVE + driving.D_SLIDE]
    for lat in (thr + 1, thr, 0, -thr, -thr - 1, 0x7FFF, -0x8000):
        assert _walk(rs, 0xFED8BE, lat, cells) == _walk(base, 0xFED8BE, lat, cells), lat


def _wheelspin(rs) -> list[bytes]:
    from vrtools.arcade.romset import V60_BOOT
    from vrtools.arcade.cars import driving
    return [rs.boot[a - V60_BOOT:a - V60_BOOT + n] for a, n in driving.WHEELSPIN]


def test_the_wheelspin_rules_and_the_launchs_grip_floor_are_the_same_bytes_for_every_car(base, cars, installed):
    """The brief: "The wheelspin rules and the launch's grip floor are the same bytes for every car". Their operands (the threshold
    and the weather's site on it, the threshold again, the slope, the floor's test and its value) hold v0.5's bytes in the normal
    build and in every fixed car's (the index changes no byte of them: no cell is read there), and the weather's wet wheelspin
    routine in the storm image is v0.5's."""
    from vrtools.arcade.cars import driving, install
    want = _wheelspin(base)
    assert len(want) == 5
    builds = {"normal": installed[0], **{k: install._install(base, cars, k)[0] for k in range(1, 5)}}
    for name, rs in builds.items():
        assert _wheelspin(rs) == want, name
        assert driving.wet_routine(rs, "wspin") == driving.wet_routine(base, "wspin"), name


def test_rain_each_cars_wet_value_is_its_dry_value_by_the_f1s_factor(base, installed, record_property):
    """Dispatch 8 over the hooks: at the brake clamp, the slide threshold and the grip base, each car's wet value is its dry value
    changed by the factor the F-1's is (the tune's wet value over the game's dry one); the wet routines read exactly those cells
    (the storm image's code is `handling.wet_code` with the cars' cells, otherwise v0.5's: the same length and instruction count);
    the stub block's labels where they were."""
    from vrtools.arcade import disasm
    from vrtools.arcade.cars import driving, layout
    from vrtools.arcade.weather import handling
    from vrtools.arcade.weather.tune import HandlingTune
    rs, inst = installed
    t, f1 = HandlingTune(), _block(rs, inst, 0)
    clamp_f = t.brake_clamp / _f32(_cell(f1, driving.D_CLAMP))
    slide_f = t.slide_threshold / _cell(f1, driving.D_SLIDE, "<h")
    grip0 = _game(base)["grip"]
    grip_f = (grip0 + t.grip_change) / grip0
    seen = {}
    for k in range(5):
        b = _block(rs, inst, k)
        dry_grip = grip0 if k == 0 else _cell(b, driving.D_GRIP, "<i")
        assert _cell(b, driving.D_WET_CLAMP) == _bits(_f32(_cell(b, driving.D_CLAMP)) * clamp_f), k
        assert _cell(b, driving.D_WET_SLIDE, "<i") == round(_cell(b, driving.D_SLIDE, "<h") * slide_f), k
        assert _cell(b, driving.D_WET_GRIP, "<i") == round(dry_grip * grip_f), k
        seen[k] = (_f32(_cell(b, driving.D_WET_CLAMP)), _cell(b, driving.D_WET_SLIDE, "<i"), _cell(b, driving.D_WET_GRIP, "<i"))
    record_property("wet_clamp_slide_grip", seen)
    for name in ("slide", "brake", "grip"):
        old, new = driving.wet_routine(base, name), driving.wet_routine(rs, name)
        assert len(old) == len(new) and old != new, name
        at = driving.wet_entry(rs, name)
        lo, ln = disasm.listing_bytes(old, at), disasm.listing_bytes(new, at)
        assert len(lo) == len(ln), name
        changed = [(a.text, b.text) for a, b in zip(lo, ln) if a.bytes != b.bytes]
        assert changed and all(len(a.bytes) == len(b.bytes) for a, b in zip(lo, ln)), (name, changed)
        cells = {layout.DRIVE + c for c in (driving.D_WET_CLAMP, driving.D_WET_SLIDE, driving.D_WET_GRIP, driving.D_CLAMP,
                                            driving.D_GRIP_AT)} | {driving.slide_dry(rs)}
        assert all(any(f"{c:X}" in b for c in cells) for _, b in changed), (name, changed)
    from vrtools.arcade.romset import V60_BOOT
    entries = {n: driving.wet_entry(rs, n) for n in handling.NAMES}
    assert entries == {n: driving.wet_entry(base, n) for n in handling.NAMES}
    blk = handling.stub_block(entries, drive=driving.handling_drive(rs))
    at = handling.STUB_AT - V60_BOOT
    assert rs.boot[at:at + len(blk.bytes())] == blk.bytes()
    assert {k: blk.addr(k) for k in handling.stub_labels()} == handling.stub_labels()


def test_a_set_without_the_weather_takes_the_driving(cars, tmp_path_factory, installed):
    """Dispatch 9: a set built `--no-weather` with the cars is whole: the driving's sites in place there too (the brake clamp's test
    and the grip base read their cells at their own sites), the slide threshold through the cars' dry path (no weather byte read),
    index 0's block the same as in the weather's set."""
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip
    from vrtools.arcade import disasm
    from vrtools.arcade.cars import driving, install, layout
    from vrtools.arcade.romset import RomSet, V60_BOOT
    from vrtools.arcade.weather import WEATHER_BYTE
    nw = RomSet.from_zip(built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, weather=False, cars=False) / "vr.zip",
                         verify=False)
    rs, inst = install._install(nw, cars, None)
    assert _block(rs, inst, 0) == _block(*installed, 0)
    for s in driving.SITES + driving.OWN_SITES:
        [line] = disasm.listing(rs, s.address, 1)
        assert len(line.bytes) == s.length and f"{layout.DRIVE + s.cell:X}" in line.text, (s.name, line.text)
    [jump] = disasm.listing(rs, 0xFED8BE, 1)
    assert jump.text.split() == ["jmp", f"{driving.slide_dry(rs):X}"]
    path = disasm.listing(rs, driving.slide_dry(rs), 6)
    assert not any(f"{WEATHER_BYTE:X}" in ln.text for ln in path)
    assert rs.boot[0xFED8C6 - V60_BOOT:0xFED8D4 - V60_BOOT] == nw.boot[0xFED8C6 - V60_BOOT:0xFED8D4 - V60_BOOT]


def test_the_install_refuses_a_set_it_does_not_know(base, cars):
    """A site holding other bytes, or a storm image whose wet routines are not the expected ones, stops the install (PatchError naming
    it), before anything is written."""
    from vrtools.arcade.cars import driving, install
    from vrtools.arcade.patch import PatchError
    from vrtools.arcade.romset import V60_BOOT
    boot = bytearray(base.boot)
    boot[0xFED20E - V60_BOOT + 2] = 0xF3                          # the inverse mass's operand no longer the game's immediate
    with pytest.raises(PatchError, match="inverse mass"):
        install._install(dataclasses.replace(base, boot=bytes(boot)), cars, None)
    off = driving.image_offset(base, driving.wet_entry(base, "brake")) + 12
    data = bytearray(base.data)
    data[off] ^= 1
    with pytest.raises(PatchError, match="wet routines"):
        install._install(dataclasses.replace(base, data=bytes(data)), cars, None)


def test_the_cars_slide_stub_has_the_weather_stubs_gate(base, installed):
    """Fix round 1 (the review's Important 1): the cars' copy of the slide stub opens with the weather stub's own gate, byte for
    byte, both emitted by `handling.emit_stub_gate` (so a change of the gate moves both, or this fails): the weather's slide stub in
    the boot ROM, the cars' in "cars driving", and the gate the helper emits for the wet slide's entry, the same bytes."""
    from vrtools.arcade.cars import driving, layout
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
    from vrtools.arcade.v60asm import Block
    from vrtools.arcade.weather import handling
    rs, _ = installed
    lab = handling.stub_labels()
    theirs = rs.boot[lab["slide"] - V60_BOOT:lab["slide_dry"] - V60_BOOT]
    code = driving.slide_code(layout.block("cars driving").start, True, driving.wet_entry(rs, "slide"))
    mine = rs.program[code.addr("slide") - V60_PROGRAM:code.addr("slide_dry") - V60_PROGRAM]
    gate = Block(0)
    handling.emit_stub_gate(gate, "dry", driving.wet_entry(rs, "slide"))
    gate.label("dry")
    assert theirs == mine == gate.bytes() and len(mine) > 0, (theirs.hex(), mine.hex(), gate.bytes().hex())
    assert theirs == base.boot[lab["slide"] - V60_BOOT:lab["slide_dry"] - V60_BOOT]      # the weather's stub as v0.5 has it


def test_the_install_refuses_a_set_built_with_another_handling_tune(base, cars):
    """Fix round 1 (the review's minor e): the storm image's wet routines are checked against the build's handling tune; the v0.5
    set (built with the default tune) installed with another tune is refused, by name, before anything is written."""
    import dataclasses
    from vrtools.arcade.cars import install
    from vrtools.arcade.patch import PatchError
    from vrtools.arcade.weather.tune import HandlingTune
    other = dataclasses.replace(HandlingTune(), slide_threshold=HandlingTune().slide_threshold + 1)
    with pytest.raises(PatchError, match="the storm image's wet routines are not the weather's handling with the build's tune"):
        install._install(base, cars, None, handling=other)
