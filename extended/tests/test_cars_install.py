"""Cars stage 2a, build level (docs/superpowers/plans/2026-11-27-cars-stage-2a-install.md): the four disc cars installed on the v0.5
PS2 Tracks set (VR_V05_PS2_SET, which the tree's `--no-cars` build is member for member: test_cars_sets_build): every slot of
`slots.SLOTS` filled with the car's object for it within its cap, for the player and the fifteen opponents; index 0's cells are the
game's own values; the blocks' overlap check; the colour table's room; the build converts the cars before it writes anything.
Needs VR_PS2_DISC and VR_V05_PS2_SET (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1); no MAME. Nothing of the disc
or the ROMs is in this file: everything is read at the test's run."""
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


def _record(rs, addr):
    from vrtools.arcade.romset import V60_PROGRAM
    return struct.unpack_from("<4I", rs.program, addr - V60_PROGRAM)


def _slot_records(rs, inst, k) -> dict[str, list[int]]:
    """{slot name: the record address(es) the set draws in that slot for car k}: the cells' slots from car k's cell block, the
    car table's from its sixteen entity rows (the player's row for the body and the cockpit body, the opponents' for the rest)."""
    from vrtools.arcade.cars import layout
    from vrtools.arcade.romset import V60_PROGRAM
    cell = lambda off, n=1: list(struct.unpack_from(f"<{n}I", rs.program, inst.cells[k] - V60_PROGRAM + off))
    rows = [struct.unpack_from("<4I", rs.program, inst.rows[k] - V60_PROGRAM + 16 * c) for c in range(16)]
    shadows = cell(layout.C_SHADOWS, 8)
    damaged = cell(layout.C_DAMAGED, 3)
    cockpit = cell(layout.C_COCKPIT_DAMAGED, 3)
    wheels = cell(layout.C_WHEELS, 4)
    wset = cell(layout.C_WHEEL_SET, 8)
    out = {"body": [rows[0][0], rows[0][1], rows[0][3]], "cockpit body": [rows[0][2]] + [r[2] for r in rows[1:]],
           "body damaged 1": [damaged[0]], "body damaged 2": [damaged[1]], "body damaged 3": [damaged[2]],
           "cockpit damaged 1": [cockpit[0]], "cockpit damaged 2": [cockpit[1]], "cockpit damaged 3": [cockpit[2]],
           "wheel FL": [wheels[0]], "wheel FR": [wheels[1]], "wheel RL": [wheels[2]], "wheel RR": [wheels[3]],
           "shadow": cell(layout.C_SHADOW) + [shadows[0]], "shadow, standing start": [shadows[1]],
           "shadow, damage": shadows[2:], "opponent near": [x for r in rows[1:] for x in r[:2]],
           "opponent far": [r[3] for r in rows[1:]], "body, visible damage": cell(layout.C_DAMAGE_BODIES, 16)}
    out.update({f"opponent wheel set {f}": [wset[f]] for f in range(8)})
    return out


def test_every_slot_is_filled_with_the_cars_object_within_its_cap(base, cars, installed, record_property):
    """For each of the four cars, every slot of slots.SLOTS (the model fields of the player and the fifteen opponents, the cells of
    every other slot) names a record of that car's object for it (the slot's `fill`): its polygon-RAM address is that object's
    copy, its record count the object's and within the slot's cap; the words the uploads carry there decode (polyrom) to an object
    of that many records; the opponents' liveries are the arcade's (the boot car table's row k)."""
    from vrtools.arcade import polyrom
    from vrtools.arcade.cars import install, layout, slots
    rs, inst = installed
    plan = install.cockpit_plan(base, cars)                        # (stage 3b, fix round 2: the cockpit body as pushed)
    by_index = {c.index: install.pushed_car(c, plan[c.index][2]) for c in cars}
    livery = install.liveries(base)
    report = {}
    for k in range(1, 5):
        img, car = inst.images[k], by_index[k]
        named = _slot_records(rs, inst, k)
        assert set(named) == {s.name for s in slots.SLOTS}, sorted(set(named) ^ {s.name for s in slots.SLOTS})
        uploaded = {}
        for which in ("chunk1", "chunk2"):
            for off, adr, n in getattr(img, which):
                for i in range(n):
                    uploaded[adr + i] = img.words[4 * (off + i):4 * (off + i) + 4]
        for s in slots.SLOTS:
            fill = install.ALIAS.get(s.fill, s.fill)             # stage 3b: an undrawn wheel-set frame's slot names its drawn frame
            for rec in named[s.name]:
                poly, tex, n, zero = _record(rs, rec)
                assert poly == img.starts[fill] and n == car.objects[fill].records <= s.cap and zero == 0, \
                    (car.name, s.name, hex(rec), hex(poly), n, s.cap)
                words = b"".join(uploaded[poly + i] for i in range(len(car.objects[fill].poly.words) // 4))
                assert words == car.objects[fill].poly.words, (car.name, s.name)
                assert len(polyrom.decode_object(words, 0).records) == n, (car.name, s.name)
        for c in range(1, 16):
            near = struct.unpack_from("<I", rs.program, inst.rows[k] - 0x200000 + 16 * c)[0]
            assert near == inst.records[k][f"opponent_near/{install.LIVERIES[livery[c]]}"], (car.name, c)
        assert sum(n for _, _, n in img.chunk1 + img.chunk2) == len(img.words) // 4
        assert all(layout.POLY_RAM[0] <= a and a + n <= layout.POLY_RAM[1] for _, a, n in img.chunk1 + img.chunk2)
        report[car.name] = {"records": sum(car.objects[n].records for n in install.STORED), "words": len(img.words) // 4,
                            "chunk1": sum(n for _, _, n in img.chunk1), "chunk2": sum(n for _, _, n in img.chunk2)}
    record_property("payload", report)
    print(report)


def test_index_zero_reads_the_games_own_values(base, installed):
    """Index 0's cell block holds what every rewritten site read in the game (its immediate, or its table's entries, from `base`);
    each site now reads its cell (the same instruction with an absolute operand: unidasm); the sites outside are untouched."""
    from vrtools.arcade import disasm
    from vrtools.arcade.cars import install, layout
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
    rs, inst = installed
    f1 = rs.program[inst.cells[0] - V60_PROGRAM:inst.cells[0] - V60_PROGRAM + layout.CELLS_SIZE]
    assert f1 == install.f1_cells(base)
    for s in layout.SITES:
        old = base.boot[s.address - V60_BOOT:s.address - V60_BOOT + s.length]
        if s.table:
            table = install._site_value(base, s)
            want = base.boot[table - V60_BOOT:table - V60_BOOT + 4 * s.table]
        else:
            want = old[s.am + 1:s.am + 5]
        assert f1[s.cell:s.cell + len(want)] == want, s.name
        a, b = disasm.listing(base, s.address, 1)[0], disasm.listing(rs, s.address, 1)[0]
        assert len(b.bytes) == s.length and b.text.split()[0] == a.text.split()[0], (s.name, a.text, b.text)
        assert f"{layout.CELLS + s.cell:X}" in b.text, (s.name, b.text)
    changed = [i for i in range(len(base.boot)) if base.boot[i] != rs.boot[i]]
    allowed = {s.address - V60_BOOT + s.am + j for s in layout.SITES for j in range(5)}
    for name in ("the list submit call", "the load's submit call"):
        b = layout.block(name)
        allowed |= set(range(b.start - V60_BOOT, b.start - V60_BOOT + b.size))
    # stage 4 (each car's driving, tests/test_cars_driving_build.py): its sites' operands, the weather's slide site (to the cars' own
    # slide stub) and the operands of the weather stubs' brake and grip dry paths
    from vrtools.arcade.cars import driving
    from vrtools.arcade.weather import handling
    allowed |= {s.address - V60_BOOT + s.am + j for s in driving.SITES for j in range(5)}
    slide = handling.SITE["slide"]
    allowed |= set(range(slide.addr - V60_BOOT, slide.addr - V60_BOOT + len(slide.original)))
    allowed |= {handling.stub_labels()[n + "_dry"] - V60_BOOT + 2 + j for n in ("brake", "grip") for j in range(5)}
    # stage 5 (the field and the clock, the best times' mark: tests/test_cars_field_build.py): the field sites' operands and the
    # ranking row printer's picture call
    from vrtools.arcade.cars import field, records
    allowed |= {s.address - V60_BOOT + s.am + j for s in field.SITES for j in range(5)}
    allowed |= set(range(records.PAGE_SITE - V60_BOOT, records.PAGE_SITE - V60_BOOT + 6))
    assert set(changed) <= allowed, [hex(V60_BOOT + i) for i in sorted(set(changed) - allowed)][:5]


def test_the_index_is_cleared_where_the_direction_word_is(base, cars):
    """`dirclear`'s clear of the direction word and bankdemo's jump to the bank routine now jump to the cars' clears: `carclear`
    clears the word, then writes the build's fixed car (0 without one), no register and no condition flag written (`dirclear`'s
    contract; fix round 2), `carbank` writes 0 and jumps to the bank routine."""
    from vrtools.arcade import disasm
    from vrtools.arcade.cars import install, layout
    for fixed, want in ((None, 0), (3, 3)):
        rs, inst = install._install(base, cars, fixed)
        for name, site in layout.PROGRAM_SITES.items():
            line = disasm.listing(rs, site.start, 1)[0]
            assert line.text.split() == ["jmp", f"{inst.labels[site.target]:X}"], (name, line.text)
        clear = [l.text for l in disasm.listing(rs, inst.labels["carclear"], 8)]
        bank = [l.text for l in disasm.listing(rs, inst.labels["carbank"], 2)]
        assert clear[0].split() == ["mov.w", "#0,", f"{layout.DIRECTION_WORD:X}"], clear
        assert clear[1].split() == ["mov.b", f"#{want},", f"{layout.CAR_BYTE:X}"] and clear[2] == "rsr", clear
        assert bank[0].split() == ["mov.b", "#0,", f"{layout.CAR_BYTE:X}"], bank


def test_the_blocks_check_and_the_colour_room(base, installed, record_property):
    """The install's blocks pass the overlap check (the cars' own, the weather's blocks and sites, main's reserved); a second install
    is refused (the blocks are no longer erased), and so is a set whose slot site holds other bytes; the four cars' colour lists fit
    the colour table's run: the entries used and left are recorded."""
    from vrtools.arcade.cars import install, layout
    from vrtools.arcade.patch import PatchError
    from vrtools.arcade.romset import V60_BOOT
    rs, inst = installed
    layout.check_table()
    layout.check(base)
    with pytest.raises(PatchError, match="not erased"):
        layout.check(rs)
    s = layout.SITES[3]
    boot = bytearray(base.boot)
    boot[s.address - V60_BOOT] ^= 0xFF
    with pytest.raises(PatchError, match=s.name):
        install.check_sites(dataclasses.replace(base, boot=bytes(boot)))
    assert inst.colour_entries <= inst.colour_room
    record_property("colour_entries", {"used": inst.colour_entries, "left": inst.colour_room - inst.colour_entries})
    assert inst.colour_room - inst.colour_entries >= 300


def test_an_object_over_its_cap_is_refused_naming_the_car_and_the_object(base, cars):
    """A car whose object has more records than its slots' cap is refused before anything is written, naming car and object."""
    from vrtools.arcade.cars import install, slots
    from vrtools.arcade.patch import PatchError
    car = cars[2]
    big = car.objects["opponent_far"]
    poly = dataclasses.replace(big.poly, records=slots.CAPS["opponent_far"] + 1)
    bad = dataclasses.replace(car, objects={**car.objects, "opponent_far": dataclasses.replace(big, poly=poly)})
    with pytest.raises(PatchError, match=rf"car {car.index} \({car.name}\): opponent_far"):
        install.install_cars(base, [bad if c is car else c for c in cars])


def test_the_build_converts_the_cars_before_it_writes(monkeypatch, tmp_path, capsys):
    """`build_pack_set` for pack 2 with the cars: a car that reads but does not convert stops the build ("build failed", 2) after
    the courses and before the cars' install or any write, naming the car and the object; nothing is in the output folder.
    Stand-ins for the inputs' checks, the courses' build and the disc."""
    from types import SimpleNamespace
    from vrtools import cli
    from vrtools.arcade import pack as packs
    from vrtools.convert import ps2car
    from vrtools.ps2 import car as disc_car
    monkeypatch.setattr(cli, "check_inputs", lambda *a, **k: SimpleNamespace(ok=True, lines=[]))
    monkeypatch.setattr(packs, "check_ps2", lambda *a, **k: ([], []))
    monkeypatch.setattr(cli.RomSet, "from_zip", staticmethod(lambda path: None))
    monkeypatch.setattr(cli, "tgp_budget", lambda rs: 0)
    monkeypatch.setattr(packs, "build_pack", lambda *a, **k: ("the set", ["the courses"]))
    monkeypatch.setattr("vrtools.ps2.disc.Ps2Disc", lambda path: "the disc")
    monkeypatch.setattr(disc_car, "read_car", lambda disc, index: SimpleNamespace(index=index, eye=(0.0, 0.0, 0.0)))
    monkeypatch.setattr("vrtools.arcade.cars.wheels.read_wheel_draw", lambda rs: "the wheel draw")

    def convert(car, draw):
        if car.index == 2:
            raise ps2car.CarConvertError("opponent_far: 61 records over its cap of 58")
        return SimpleNamespace(index=car.index)
    monkeypatch.setattr(ps2car, "convert_car", convert)
    monkeypatch.setattr(packs, "pack_set", lambda *a, **k: pytest.fail("the build went on after a car failed to convert"))
    out = tmp_path / "out"
    out.mkdir()
    rc = cli.build_pack_set(tmp_path, None, out, "ps2", tmp_path / "disc.cue")
    text = capsys.readouterr().out
    assert rc == 2 and "build failed: car 2 (PROTOTYPE) cannot be converted: opponent_far" in text, text
    assert list(out.iterdir()) == []


def test_a_copy_that_does_not_fit_leaves_the_race_on_the_f1(base, cars):
    """Fix round 1, item 5a: in a build whose room guards are forced to fail, the lock pass's failed guard (hook A) and the re-sync's
    (hook B) both branch to code that writes the index 0 first, and hook B copies the cells only after that (the index as it then
    stands: the F-1's), so no field or cell can name a copy that was not made. Read by unidasm on the built code."""
    from vrtools.arcade import disasm
    from vrtools.arcade.cars import install, layout
    rs, inst = install._install(base, cars, 3, force_room_fail=True)
    car = f"{layout.CAR_BYTE:X}"
    for label in ("a_fail", "b_zero"):
        first = disasm.listing(rs, inst.labels[label], 1)[0].text.split()
        assert first == ["mov.b", "#0,", car], (label, first)
    hook_b = [l.text for l in disasm.listing(rs, inst.labels["hook_b"], 60)]
    zero_at = next(i for i, t in enumerate(hook_b) if t.split() == ["mov.b", "#0,", car])
    copy_at = next(i for i, t in enumerate(hook_b) if t.startswith("movcu.h"))
    assert zero_at < copy_at, (zero_at, copy_at)
    for start, target in (("a_lock", "a_fail"), ("hook_b", "b_zero")):    # each room guard: cmp #-1 (forced), then bgt to its target
        lines = disasm.listing(rs, inst.labels[start], 40)
        k = next(i for i, l in enumerate(lines) if l.text.startswith("cmp.w") and "#FFFFFFFF," in l.text)
        assert lines[k + 1].text.split() == ["bgt", f"{inst.labels[target]:X}"], (start, lines[k].text, lines[k + 1].text)


def test_the_index_stays_zero_on_linked_play_and_the_operators_course(base, cars):
    """Fix round 1, items 3 and 5b (fix round 2: `carclear` writes no flag, so it has no guard): hooks A and B clear the index when
    it names no car (above 4), linked play (0x40dc8c) or the operator's fixed course (0x501103) is set, before anything uses it;
    `carclear` writes the build's car and nothing else. Read by unidasm on the built code."""
    from vrtools.arcade import disasm
    from vrtools.arcade.cars import install, layout
    rs, inst = install._install(base, cars, 3)
    car = f"{layout.CAR_BYTE:X}"
    clear = [l.text.split() for l in disasm.listing(rs, inst.labels["carclear"], 3)]
    assert clear[1] == ["mov.b", "#3,", car] and clear[2] == ["rsr"], clear       # no flag written (dirclear's contract)
    for hook, n in (("a_car", 8), ("hook_b", 10)):
        text = [l.text.split() for l in disasm.listing(rs, inst.labels[hook], n)]
        assert ["cmp.b", "#4,", car] in text and ["cmp.b", "#0,", "40DC8C"] in text and ["cmp.b", "#0,", "501103"] in text, \
            (hook, text)


def test_the_cockpit_cells_put_the_camera_and_the_interior_at_the_cars_eye(base, cars, installed, record_property):
    """Stage 2b (docs/superpowers/plans/2026-11-27-cars-stage-2b-cockpit.md): the F-1's eye in car space (`install.f1_eye`, from the
    set's cockpit row, the two placement immediates and the pitch target) lies behind and above the steering wheel's place (the
    interior's last placement, read from the set); with D the car's disc steering wheel place less the F-1's (ArcadeCar.eye and
    Cars.f1_wheel: the disc table stage 1 calls the eye, stage 2b's ruling 1), each car's cell block holds the view table with the
    cockpit row moved so that the camera's eye (the same computation on the car's row) is the F-1's eye + D on the centre line
    (x = 0), the other rows and the modes the game's; the interior's eight cells the F-1's moved by D; the cockpit body's switch
    reads the car's cockpit distance (one cell with the row's)."""
    from vrtools.arcade.cars import install, layout
    from vrtools.arcade.romset import V60_PROGRAM
    rs, inst = installed
    f32s = lambda raw: struct.unpack(f"<{len(raw) // 4}f", raw)
    f1 = install.f1_cells(base)
    f1_eye = install.f1_eye(base)
    wy, wz = f32s(f1[layout.C_INTERIOR + 24:layout.C_INTERIOR + 32])          # the steering wheel's place (y, z)
    assert f1_eye[0] == 0 and 0.1 < f1_eye[1] - wy < 0.5 and 0.1 < wz - f1_eye[2] < 0.5, (f1_eye, wy, wz)
    # ruling 1's premise (fix round 1, item 5c): the disc's F-1 point (the table stage 1 calls the eye) is the arcade's steering
    # wheel's place (its interior cells), within 5 mm: a frame or sign error in D would break this
    assert abs(cars.f1_wheel[0]) < 0.005 and abs(cars.f1_wheel[1] - wy) < 0.005 and abs(cars.f1_wheel[2] - wz) < 0.005, \
        "the disc's F-1 point is not at the arcade's steering wheel"
    views = lambda c: c[layout.C_VIEWS:layout.C_VIEWS + 48]
    eyes = {}
    plan = install.cockpit_plan(base, cars)                       # fix round 2: the pull the build computes, no fallback
    for car in cars:
        cell = rs.program[inst.cells[car.index] - V60_PROGRAM:inst.cells[car.index] - V60_PROGRAM + layout.CELLS_SIZE]
        v, w = views(cell), views(f1)
        assert v[:12] == w[:12] and v[20:] == w[20:], car.name                 # the chase rows and the cockpit's mode
        eye = install.eye_of_row(base, *f32s(v[12:20]))
        dy, dz = car.eye[1] - cars.f1_wheel[1], car.eye[2] - cars.f1_wheel[2]
        push = plan[car.index][2]
        assert plan[car.index][:2] == (dy, dz) and push.most <= install.PUSH_MAX
        assert abs(eye[0]) < 1e-9 and abs(eye[1] - f1_eye[1] - dy) < 1e-5 and abs(eye[2] - f1_eye[2] - dz) < 1e-5, (car.name, eye)
        got, was = f32s(cell[layout.C_INTERIOR:layout.C_INTERIOR + 32]), f32s(f1[layout.C_INTERIOR:layout.C_INTERIOR + 32])
        assert all(abs(g - (o + (dy if k % 2 == 0 else dz))) < 1e-5 for k, (g, o) in enumerate(zip(got, was))), (car.name, got)
        assert cell[layout.C_VIEWS + 16:layout.C_VIEWS + 20] == v[16:20]
        eyes[car.name] = (round(dy, 4), round(dz, 4), len(push.faces), round(push.most, 4))
    switch = next(s for s in layout.SITES if s.name == "cockpit body's switch")
    assert switch.cell == layout.C_VIEWS + 16 and install.eye_of_row(base, *f32s(views(f1)[12:20])) == f1_eye
    record_property("eye_moves", eyes)
    print("F-1 eye", f1_eye, "moves", eyes)


def test_a_car_whose_cockpit_body_cannot_give_way_stops_the_build(base, cars, monkeypatch):
    """Fix round 2 of stage 2b and of stage 3b: a car whose cockpit body would have to move more than PUSH_MAX for the interior to
    show in front of it (forced here by lowering the limit below the COUPE's push) is refused by the install before it writes
    anything (the build's PatchError: "build failed", nothing written), naming the car, the face, the move and the limit; and the
    disc's F-1 point away from the arcade's steering wheel (another release of the disc) stops it too. The build report's cockpit
    lines name each car's D and its push."""
    from vrtools.arcade.cars import Cars, install
    from vrtools.arcade.patch import PatchError
    coupe = next(c for c in cars if c.name == "COUPE")
    need = install.cockpit_plan(base, cars)[coupe.index][2].most
    monkeypatch.setattr(install, "PUSH_MAX", need / 2)
    with pytest.raises(PatchError, match=r"car \d \(.+\): its cockpit body's face \d+ must move 0\.\d{4} away from the eye .* the limit is ") as e:
        install.install_cars(base, cars)
    assert float(str(e.value).split("must move ")[1].split()[0]) > need / 2, str(e.value)
    monkeypatch.undo()
    moved = cars.copy_of()
    moved.f1_wheel = (cars.f1_wheel[0], cars.f1_wheel[1] + 2 * install.PREMISE_TOL, cars.f1_wheel[2])
    with pytest.raises(PatchError, match="the disc's cars cannot be placed"):
        install.install_cars(base, moved)
    lines = install.cockpit_lines(install.cockpit_plan(base, cars), cars)
    assert len(lines) == 4 and all("pushed away from the eye" in l and "cockpit moved" in l for l in lines), lines

def test_the_start_routines_wheel_places_are_checked_against_the_table_read_from_the_set(base):
    """Stage 3b (deferred item 6b): the start routine's twelve immediates (the F-1's hub places) are named in the source by the table
    entry they must equal (`layout.Site.expect_entry`), never by value: `check_sites` reads the wheel offsets table the draw site
    names from the set and compares; one entry of that table changed in a copy of the set stops it, naming the start routine's site
    that reads it. The twelve start-routine sites name no value of their own (`expect` None): the table is their reference."""
    from vrtools.arcade.cars import install, layout
    from vrtools.arcade.patch import PatchError
    from vrtools.arcade.romset import V60_BOOT
    install.check_sites(base)
    starts = [s for s in layout.SITES if s.name.startswith("start wheel")]
    assert len(starts) == 12 and all(s.expect is None and s.expect_entry[0] == "wheel offsets (draw)" for s in starts)
    table = install._site_value(base, next(s for s in layout.SITES if s.name == "wheel offsets (draw)"))
    for s in (starts[0], starts[7]):
        boot = bytearray(base.boot)
        boot[table + 4 * s.expect_entry[1] - V60_BOOT] ^= 0x01
        with pytest.raises(PatchError, match=rf"{s.name} .* not entry {s.expect_entry[1]} of the table"):
            install.check_sites(dataclasses.replace(base, boot=bytes(boot)))


def test_the_install_checks_the_wheel_draw_the_cars_were_converted_against(base, cars):
    """The whole-branch review's C1 and M7: the cars are converted against the wheel draw read from the user's set (`Cars.draw`,
    `wheels.read_wheel_draw`), the set the cars go into draws them so, and cars converted against another draw (each field changed in
    turn) or with none are refused by the install, naming the field."""
    from vrtools.arcade.cars import install
    from vrtools.arcade.cars.wheels import read_wheel_draw
    from vrtools.arcade.patch import PatchError
    assert cars.draw == read_wheel_draw(base)
    install.check_wheel_draw(base, cars)
    d = cars.draw
    for field, other in (("rear_scale", d.rear_scale * 2), ("set_lift", (0.0, 0.0, 0.0) if any(d.set_lift) else (0.0, 1.0, 0.0)),
                         ("set_angle_deg", d.set_angle_deg + 1), ("set_step_deg", -d.set_step_deg)):
        moved = cars.copy_of()
        moved.draw = dataclasses.replace(d, **{field: other})
        with pytest.raises(PatchError, match=rf"draws the wheels otherwise than the cars were converted for \({field}: "):
            install.install_cars(base, moved)
    with pytest.raises(PatchError, match="needs the wheel draw"):
        install.check_wheel_draw(base, list(cars))


def test_only_the_drawn_wheel_set_frames_are_stored_and_uploaded(base, cars, installed, record_property):
    """Stage 3b (deferred item 6a): the game draws frames 0, 2, 4, 6 of the wheel set only (slots.WHEEL_SET_DRAWN; measured on the
    v0.5 set by test_cars_cockpit_mame's wheel set test). For each car the copy holds the stored objects only (install.STORED), one
    after another, the four undrawn frames' words nowhere in it; the wheel set's eight cells name the records of frames 0, 0, 2, 2,
    4, 4, 6, 6 (each undrawn frame its drawn frame's copy), every record within the slot's cap; the copy fits the lock pass's list,
    so no car has a second chunk (hook B uploads nothing)."""
    from vrtools.arcade.cars import install, layout, slots
    from vrtools.arcade.romset import V60_PROGRAM
    rs, inst = installed
    plan = install.cockpit_plan(base, cars)
    cars = [install.pushed_car(c, plan[c.index][2]) for c in cars]  # (stage 3b, fix round 2: the cockpit body as pushed)
    assert slots.WHEEL_SET_DRAWN == (0, 2, 4, 6) and sorted(install.ALIAS) == [f"opponent_wheels_{k}" for k in (1, 3, 5, 7)]
    report = {}
    for car in cars:
        img = inst.images[car.index]
        assert img.words == b"".join(car.objects[n].poly.words for n in install.STORED), car.name
        for k in (1, 3, 5, 7):
            w = car.objects[f"opponent_wheels_{k}"].poly.words
            assert w != car.objects[f"opponent_wheels_{k - 1}"].poly.words and w not in img.words, (car.name, k)
        wset = struct.unpack_from("<8I", rs.program, inst.cells[car.index] - V60_PROGRAM + layout.C_WHEEL_SET)
        rec = inst.records[car.index]
        assert list(wset) == [rec[f"opponent_wheels_{k - k % 2}"] for k in range(8)], (car.name, [hex(x) for x in wset])
        assert all(_record(rs, r)[2] <= slots.CAPS["opponent_wheels_0"] for r in wset)
        assert img.chunk2 == [] and sum(n for _, _, n in img.chunk1) == len(img.words) // 4 <= install.chunk_words(), car.name
        report[car.name] = {"words": len(img.words) // 4, "left out": sum(len(car.objects[a].poly.words) // 4 for a in install.ALIAS)}
    record_property("copy", report)
    print(report)


def test_the_car_builds_differ_only_in_carclears_byte(base, cars):
    """Stage 3b (the review's item 4): the four `--car` builds (the install with fixed car 1..4) are the same set but for the byte
    `carclear` writes into the index: one byte of one member, inside `carclear`'s `mov.b #car, index` (its immediate). What the tests
    lean on: one install's addresses serve every car's runs, and the operator's course runs one car. The failure names the member
    and the offset."""
    from vrtools.arcade import disasm
    from vrtools.arcade.cars import install, layout
    from vrtools.arcade.romset import V60_PROGRAM
    built = {k: install._install(base, cars, k) for k in range(1, 5)}
    files = {k: rs.to_files() for k, (rs, _) in built.items()}
    labels = built[1][1].labels
    lines = disasm.listing(built[1][0], labels["carclear"], 2)
    at, n = lines[1].addr, len(lines[1].bytes)                            # carclear's `mov.b #car, index`
    for k in range(2, 5):
        assert built[k][1].labels == labels
        diff = [(name, i) for name, blob in files[1].items() for i in range(len(blob)) if blob[i] != files[k][name][i]]
        prog = [i + V60_PROGRAM for i in range(len(built[1][0].program)) if built[1][0].program[i] != built[k][0].program[i]]
        assert len(diff) == 1 and len(prog) == 1 and at <= prog[0] < at + n, (k, "member and offset", diff[:6], [hex(a) for a in prog])
        assert disasm.listing(built[k][0], at, 1)[0].text.split() == ["mov.b", f"#{k},", f"{layout.CAR_BYTE:X}"]


# ---- stage 3b, fix round 2: the cockpit body gives way (the session lead's ruling, option 3) ------------------------------------
RENDER_F, RENDER_W, RENDER_H = 400.0, 496, 384         # a pinhole at the game's screen size (the coverage test, not the game's zoom)
WANDER, SLIDE = 0.002, 0.03                            # the camera off the nominal eye: measured on the move (2 mm), a slide (3 cm)


def _render(words: bytes, eye, m):
    """The object drawn as MAME's sort model draws it from `eye`: faces culled by the determinant, the rest painted far to near by
    their one key (z mode 1 nearest, 2 farthest); an image of the face index at each pixel centre (-1: background)."""
    import numpy as np
    from vrtools.arcade import polyrom
    img = np.full((RENDER_H, RENDER_W), -1, dtype=int)
    ys, xs = np.mgrid[0:RENDER_H, 0:RENDER_W]
    px, py = (xs + 0.5 - RENDER_W / 2) / RENDER_F, (RENDER_H / 2 - ys - 0.5) / RENDER_F
    drawn = []
    for i, q in enumerate(polyrom.quads(polyrom.decode_object(words, 0))):
        v = np.array([m @ (np.asarray(p) - eye) for p in q.p])
        if not (v[:, 2] > 0.01).all() or (not q.flags & 0x4000 and float(v[0] @ np.cross(v[1] - v[0], v[2] - v[0])) > 0):
            continue
        mode = (q.flags >> 10) & 3
        drawn.append((min(v[:, 2]) if mode == 1 else max(v[:, 2]), i, v[:, :2] / v[:, 2:3]))
    for _, i, sv in sorted(drawn, key=lambda d: -d[0]):
        inside = None
        for tri in ((0, 1, 2), (0, 2, 3)):
            a, b, c = sv[list(tri)]
            area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if abs(area) < 1e-12:
                continue
            sg = 1 if area > 0 else -1
            e = [sg * ((q2[0] - q1[0]) * (py - q1[1]) - (q2[1] - q1[1]) * (px - q1[0])) >= 0 for q1, q2 in ((a, b), (b, c), (c, a))]
            t = e[0] & e[1] & e[2]
            inside = t if inside is None else inside | t
        if inside is not None:
            img[inside] = i
    return img


def _see_through(unpushed, pushed) -> tuple[int, int]:
    """(pixels seen through the pushed body inside its silhouette: background pixels of `pushed` that the unpushed body covers and
    that no background path (4-connected, through the pushed picture's background) joins to the unpushed picture's background or the
    image's edge; pixels the silhouette only gave up at its outline: the rest of those the unpushed covers and the pushed does not)."""
    import numpy as np
    bg = pushed < 0
    seed = bg & ((unpushed < 0) | np.pad(np.zeros((RENDER_H - 2, RENDER_W - 2), bool), 1, constant_values=True))
    while True:
        grown = seed.copy()
        grown[1:] |= seed[:-1]
        grown[:-1] |= seed[1:]
        grown[:, 1:] |= seed[:, :-1]
        grown[:, :-1] |= seed[:, 1:]
        grown &= bg
        if (grown == seed).all():
            break
        seed = grown
    lost = (unpushed >= 0) & bg
    return int((lost & ~seed).sum()), int((lost & seed).sum())


def test_the_cockpit_body_gives_way_and_keeps_its_picture(base, cars, record_property):
    """Stage 3b, fix round 2 (option 3): the arcade's interior at the F-1's place + D for every car (no pull: its cells the F-1's
    + D), and each car's cockpit body pushed away from its eye along the rays (`install.push_cockpit`): every face that covered the
    backing or the panel on the screen now sorts behind it by PUSH_MARGIN; the record count and every flag and normal unchanged;
    drawn with the sort model from the nominal eye its picture is the unpushed body's, face for face; from the eye moved by WANDER
    and by SLIDE along each axis it shows no background pixel enclosed by the body (`_see_through`: a hole or a line inside the
    silhouette) that the unpushed body does not show from there (pixels its outline gives up are recorded, not a hole); the other objects of the car are not changed; the PROTOTYPE (no face covering) unchanged byte for byte."""
    import numpy as np
    from vrtools.arcade import polyrom
    from vrtools.arcade.cars import install, layout
    from vrtools.arcade.romset import V60_PROGRAM
    rs, inst = install._install(base, cars, None)
    plan = install.cockpit_plan(base, cars)
    report = {}
    for car in cars:
        dy, dz, push = plan[car.index]
        old = car.objects["cockpit"].poly.words
        a, b = polyrom.decode_object(old, 0), polyrom.decode_object(push.words, 0)
        assert len(a.records) == len(b.records) and all(r.flags == t.flags and r.normal == t.normal for r, t in zip(a.records, b.records))
        img = inst.images[car.index]
        for n in install.STORED:                                       # in the copy: the pushed body, every other object the car's
            at = (img.starts[n] - layout.POLY_RAM[0]) * 4
            want = push.words if n == "cockpit" else car.objects[n].poly.words
            assert img.words[at:at + len(want)] == want, (car.name, n)
        cell = rs.program[inst.cells[car.index] - V60_PROGRAM:inst.cells[car.index] - V60_PROGRAM + layout.CELLS_SIZE]
        f1 = install.f1_cells(base)
        got = struct.unpack_from("<8f", cell, layout.C_INTERIOR)
        assert all(abs(g - (o + (dy if j % 2 == 0 else dz))) < 1e-5 for j, (g, o) in enumerate(zip(got, struct.unpack_from("<8f", f1, layout.C_INTERIOR))))
        eye, m = install.cockpit_view(base, car.eye, cars.f1_wheel)
        if car.name == "PROTOTYPE":                                  # no face covers its interior: its body byte for byte
            assert push.faces == () and push.words == old, car.name
        else:
            assert push.faces, (car.name, "no face moved")
        picture = _render(old, eye, m)
        assert (picture >= 0).sum() > 1000, (car.name, "the body draws nothing")         # (an empty picture fails)
        assert (_render(push.words, eye, m) == picture).all(), (car.name, "the picture from the nominal eye")
        holes = {}
        for size in (WANDER, SLIDE):
            for axis in range(3):
                for sign in (1, -1):
                    off = np.zeros(3)
                    off[axis] = sign * size
                    u, p = _render(old, eye + off, m), _render(push.words, eye + off, m)
                    assert (u >= 0).sum() > 1000 and (p >= 0).sum() > 1000, (car.name, off, "nothing drawn")
                    holes[(size, axis, sign)] = _see_through(u, p)
        assert not any(h for h, _ in holes.values()), (car.name, "see-through from off the eye", {k: v for k, v in holes.items() if v[0]})
        report[car.name] = (len(push.faces), round(push.most, 4), push.rounds, max(o for _, o in holes.values()))
    record_property("push", report)
    print(report)



def _square(x0, y0, size):
    import numpy as np
    return np.array([(x0, y0), (x0 + size, y0), (x0 + size, y0 + size), (x0, y0 + size)], dtype=float)


def test_the_overlap_test_takes_triangles():
    """Stage 3b, fix round 3 (the re-review's finding 1): a face with a repeated corner is a triangle and overlaps what it overlaps:
    triangle against triangle, triangle against quad (either order); faces touching along an edge or at a point, or apart, do not."""
    import numpy as np
    from vrtools.arcade.cars import install
    tri = np.array([(0, 0), (1, 0), (1, 0), (0, 1)], dtype=float)          # a quad whose second and third corners are one
    tri2 = np.array([(0.2, 0.2), (0.2, 0.2), (2, 0.2), (0.2, 2)], dtype=float)
    assert install._overlap(tri, tri) and install._overlap(tri, tri2) and install._overlap(tri2, tri)
    assert install._overlap(tri, _square(0.1, 0.1, 10)) and install._overlap(_square(-5, -5, 10), tri)
    assert install._overlap(_square(0, 0, 1), _square(0.5, 0.5, 1))
    assert not install._overlap(_square(0, 0, 1), _square(1, 0, 1))      # along an edge
    assert not install._overlap(_square(0, 0, 1), _square(1, 1, 1))      # at a point
    assert not install._overlap(tri, _square(0.5, 0.5, 1))               # the triangle's long edge against the square's corner
    assert not install._overlap(tri, _square(3, 3, 1)) and not install._overlap(_square(3, 3, 1), tri2[[0, 0, 0, 0]])


def _cockpit_scene(base, car, f1_wheel, words):
    """From the car's nominal eye: the drawn faces of `words` [(index, screen corners, key, view points)], the backing's and the
    panel's quads [(part, screen corners, key)], the player's wheels' quads [(wheel, screen corners, key)]."""
    import math as _m
    import numpy as np
    from vrtools.arcade import polyrom
    from vrtools.arcade.cars import install, layout
    eye, m = install.cockpit_view(base, car.eye, f1_wheel)
    dy, dz = install.cockpit_move(car.eye, f1_wheel)
    scr = lambda v: v[:, :2] / v[:, 2:3]
    faces, _ = install._faces(words, eye, m)
    body = [(i, scr(v), install._key(v[:, 2], fl), v) for i, ids, v, fl in faces]
    places = struct.unpack_from("<8f", install.f1_cells(base), layout.C_INTERIOR)
    rot = lambda a: np.array([[1, 0, 0], [0, _m.cos(a), _m.sin(a)], [0, -_m.sin(a), _m.cos(a)]])
    parts = []
    for k, (part, (quads, pitch)) in enumerate(install._rom_interior(base).items()):
        place = np.array([0.0, places[2 * k] + dy, places[2 * k + 1] + dz])
        for q in quads:
            v = np.array([m @ (place + rot(pitch) @ np.asarray(p) - eye) for p in q.p])
            parts.append((part, scr(v), install._key(v[:, 2], q.flags)))
    wheels = []
    for k, w in enumerate(("fl", "fr", "rl", "rr")):
        for q in polyrom.quads(polyrom.decode_object(car.objects[f"wheel_{w}"].poly.words, 0)):
            v = np.array([m @ (np.array(car.wheel_offsets[k]) + np.asarray(p) - eye) for p in q.p])
            if (v[:, 2] > 0.01).all():
                wheels.append((w, scr(v), install._key(v[:, 2], q.flags)))
    return body, parts, wheels


def test_the_push_keeps_the_bodys_order_and_puts_the_interior_in_front(base, cars, record_property):
    """Stage 3b, fix round 3 (the re-review's findings 1 and 2). For each car, from the nominal eye, on the whole projected faces
    (not only inside the screen: the camera leaves the eye in a slide and the fly-out): every pair of drawn body faces that overlap
    keeps its order through the push (triangles included), and every body face in front of a face of a player's wheel stays in
    front; no drawn body face sorts in front of a backing or panel quad it overlaps beyond install.SLIVER unless it is on the
    listed exemption (`Push.exempt`: wholly in front of the quad, not over its centre: the car's own cowl); no exempt face overlaps
    a quad of the panel (the dial, the needle over it and the lamps)."""
    from vrtools.arcade.cars import install
    plan = install.cockpit_plan(base, cars)
    report = {}
    for car in cars:
        push = plan[car.index][2]
        before, parts, wheels = _cockpit_scene(base, car, cars.f1_wheel, car.objects["cockpit"].poly.words)
        after = {i: k for i, _, k, _ in _cockpit_scene(base, car, cars.f1_wheel, push.words)[0]}
        assert before and parts and wheels, car.name
        flipped = [(a[0], b[0]) for a in before for b in before if a[2] < b[2] and install._overlap(a[1], b[1])
                   and after[a[0]] >= after[b[0]]]
        assert flipped == [], (car.name, "pairs of faces whose order the push reversed", flipped[:6])
        wheel = [(a[0], w) for a in before for w, sw, kw in wheels if a[2] < kw and install._overlap(a[1], sw) and after[a[0]] >= kw]
        assert wheel == [], (car.name, "faces moved behind a wheel they covered", wheel[:6])
        listed = {(i, part, j) for i, part, j, _ in push.exempt}
        front = [(i, part, j) for i, sv, kb, _ in before for j, (part, sp, kp) in enumerate(parts)
                 if after[i] < kp and install._overlap(sv, sp) and install._area(install._clip(sv, sp)) >= install.SLIVER]
        assert set(front) <= listed, (car.name, "faces in front of the backing or the panel, not listed", sorted(set(front) - listed)[:6])
        assert all(part == "backing" for _, part, _, _ in push.exempt), (car.name, push.exempt)
        report[car.name] = (len(push.faces), push.rounds, round(push.most, 4), [(i, part, px) for i, part, _, px in push.exempt])
    record_property("push", report)
    print(report)



def test_the_see_through_check_finds_a_hole(base, cars):
    """Stage 3b, fix round 3 (the re-review's minor 3): `_see_through` finds a hole: the CLASSIC's cockpit body as drawn from its
    eye with a 3 x 3 hole cut inside its picture (every pixel round it drawn) counts those nine pixels as seen through, and the
    picture against itself none; a cut at the picture's outline is counted as outline, not as a hole."""
    import numpy as np
    from vrtools.arcade.cars import install
    car = next(c for c in cars if c.name == "CLASSIC")
    eye, m = install.cockpit_view(base, car.eye, cars.f1_wheel)
    full = _render(car.objects["cockpit"].poly.words, eye, m)
    drawn = full >= 0
    inner = drawn.copy()
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            inner &= np.roll(np.roll(drawn, dy, 0), dx, 1)
    inner[:4], inner[-4:], inner[:, :4], inner[:, -4:] = False, False, False, False
    ys, xs = np.nonzero(inner)
    assert len(ys), "no pixel inside the picture"
    y, x = ys[len(ys) // 2], xs[len(xs) // 2]
    holed = full.copy()
    holed[y - 1:y + 2, x - 1:x + 2] = -1
    assert _see_through(full, full) == (0, 0) and _see_through(full, holed) == (9, 0)
    edge = full.copy()
    ey, ex = next((yy, xx) for yy, xx in zip(*np.nonzero(drawn)) if not drawn[yy, max(xx - 1, 0)] or xx == 0)
    edge[ey, ex] = -1
    assert _see_through(full, edge) == (0, 1)


def test_recolour_changes_only_the_main_red():
    """`recolour` swaps exactly the entries equal to the car's main red for colour c's target scaled by the red's brightness
    (the F-1's 248 being full); colour 0 is the list as it is."""
    from vrtools.arcade.cars.install import recolour
    red = (167, 1, 2)
    cols = (red, (0, 0, 0), (202, 202, 202), red)
    assert recolour(cols, 0, red) == cols
    blue = recolour(cols, 1, red)
    assert blue[1:3] == cols[1:3] and blue[0] == blue[3] == (0, 0, 167)
    assert recolour(cols, 4, red)[0] == (22, 22, 22)


def test_the_human_rows_name_each_colours_records(base, installed):
    """Each car's human rows (`tabs["human"]`, 16 bytes a CAR COLOR 0..7) are (body, body, cockpit, body) records of that colour
    (colour 0: `body`, `cockpit`); the table at `human_table` is the game's eight colour-body records (`human_bodies`)."""
    from vrtools.arcade.cars import install
    from vrtools.arcade.romset import V60_PROGRAM
    rs, inst = installed
    for k in range(1, install.CARS):
        rec = inst.records[k]
        for c in range(install.COLOURS):
            b, ck = (rec["body"], rec["cockpit"]) if c == 0 else (rec[f"body/colour{c}"], rec[f"cockpit/colour{c}"])
            assert struct.unpack_from("<4I", rs.program, inst.human[k] - V60_PROGRAM + 16 * c) == (b, b, ck, b), (k, c)
    table = struct.unpack_from("<8I", rs.program, inst.human_table - V60_PROGRAM)
    assert table == install.human_bodies(base)
    assert table == (0x2e9660, 0x2e96a0, 0x2e96e0, 0x2e9720, 0x2e9760, 0x2e97a0, 0x2e97e0, 0x2e9820)
    for k in range(1, install.CARS):                            # fix round 1: colour 0's row is the player's row (car 0), byte for byte
        row = lambda a: rs.program[a - V60_PROGRAM:a - V60_PROGRAM + 16]
        assert row(inst.human[k]) == row(inst.rows[k]) and inst.human[k] == inst.rows[k] + 16 * install.ENTITIES, k



def test_human_bodies_refuses_a_colour_record_another_table_names(base):
    """`human_bodies` (final review, Minor 9): each colour-body record must name its colour alone: PatchError when two colours share
    one, or one is also a row of the car table or of the linked computer-car table (whose rows hold 0x2e98f0, the record every
    computer car holds at a_load in a linked race, measured)."""
    from vrtools.arcade.cars import install
    from vrtools.arcade.patch import PatchError
    from vrtools.arcade.romset import V60_BOOT
    first = lambda table, k: struct.unpack_from("<I", base.boot, table + 0x20 * k - V60_BOOT)[0]
    assert {first(install.LINKED_CAR_TABLE, k) for k in range(install.COLOURS)} == {0x2E98F0}
    bodies = install.human_bodies(base)

    def with_row(table, k, value):
        boot = bytearray(base.boot)
        struct.pack_into("<I", boot, table + 0x20 * k - V60_BOOT, value)
        return dataclasses.replace(base, boot=bytes(boot))
    for rs, said in ((with_row(install.OPERATOR_TABLE, 3, bodies[5]), "not eight different ones"),
                     (with_row(install.CAR_TABLE, 7, bodies[2]), "rows of the car table"),
                     (with_row(install.OPERATOR_TABLE, 4, 0x2E98F0), "rows of the linked computer-car table"),
                     (with_row(install.LINKED_CAR_TABLE, 6, bodies[1]), "rows of the linked computer-car table")):
        with pytest.raises(PatchError, match=said):
            install.human_bodies(rs)

def test_the_link_layers_car_gates_are_the_hooks_link_id_tests(installed):
    """link.layout.CAR_GATES (the link layer's A3 sites, a constant install_link checks at the build) name the one `cmp.b #0, LINKED`
    of hook A (before `a_lock`) and of hook B (before `b_cells`) as this install places them: a change of the cars' program block
    before or inside the hooks moves them (linked car colours: the colour records, the human rows and a_load's search did, unseen
    until a linked set was built)."""
    from vrtools.arcade.dirscreen import LINKED
    from vrtools.arcade.link import layout as link_layout
    from vrtools.arcade.romset import V60_PROGRAM
    from vrtools.arcade.v60asm import asm
    rs, inst = installed
    old = asm("cmp.b imm,abs", 0, LINKED)
    found = []
    for lo, hi in ((inst.labels["hook_a"], inst.labels["a_lock"]), (inst.labels["hook_b"], inst.labels["b_cells"])):
        seg = rs.program[lo - V60_PROGRAM:hi - V60_PROGRAM]
        found.append([lo + i for i in range(len(seg)) if seg[i:i + len(old)] == old])
    assert found == [[a] for a in link_layout.CAR_GATES], ([[hex(a) for a in f] for f in found], link_layout.CAR_GATES)


def test_a_load_searches_the_colours_only_in_a_linked_game(installed):
    """The suite fix (tests/test_link_one_cabinet.py's island_coupe: the colour search cost a one-player load 344 us): a_load tests
    LINK ID (`cmp.b #0, 40DC8C`, then `bne a_entity`) before any entity; at 0 it runs v0.7's loop (a_plain: each entity its
    car-number row, back to a_plain, then on to a_rows_done), which never reads the colour-body table; the search (a_entity, its
    own loop back to a_entity) reads it."""
    from vrtools.arcade.dirscreen import LINKED
    from vrtools.arcade.disasm import listing_bytes
    from vrtools.arcade.romset import V60_PROGRAM
    rs, inst = installed
    lab = inst.labels

    def text(lo, hi):
        return [l.text.split() for l in listing_bytes(rs.program[lab[lo] - V60_PROGRAM:lab[hi] - V60_PROGRAM], lab[lo])]
    pre, plain, search = text("a_load", "a_plain"), text("a_plain", "a_entity"), text("a_entity", "a_rows_done")
    assert pre[-2:] == [["cmp.b", "#0,", f"{LINKED:X}"], ["bne", f"{lab['a_entity']:X}"]], pre[-2:]
    assert [t for t in pre if t[0] == "cmp.b"] == [pre[-2]]
    table = f"{inst.human_table:X}"
    assert not any(table in w for t in plain for w in t), plain
    assert any(table in w for t in search for w in t), search
    assert plain[-2:] == [["bne", f"{lab['a_plain']:X}"], ["br", f"{lab['a_rows_done']:X}"]], plain[-2:]
    assert search[-1] == ["bne", f"{lab['a_entity']:X}"], search[-1]


def test_the_eight_colours_fit_and_each_car_has_them(base, installed, cars, record_property):
    """Every car's body and cockpit lists in colours 1..7 (the records `body/colour{c}`, `cockpit/colour{c}`) are as long as colour
    0's and differ from it only where colour 0 is the car's main red, there the palette's nearest to colour c's scaled target; the
    colour lists of all the cars fit the colour room (the entries used and left are recorded)."""
    from vrtools.arcade.cars import install
    from vrtools.arcade.colours import colour_of, colour_table, nearest, palette_from_rom, rgb
    rs, inst = installed
    pal = palette_from_rom(rs, 0)
    table = colour_table(rs)
    by_index = {c.index: c for c in cars}
    for k in range(1, install.CARS):
        red = install.player_red(by_index[k])
        for n in ("body", "cockpit"):
            r0 = _record(rs, inst.records[k][n])
            list0 = [colour_of(table, pal, r0[1] + 1 + i)[0] for i in range(r0[2])]
            assert r0[2] == len(install.colour_lists(by_index[k])[(n, install.PLAYER)])
            n0 = len(by_index[k].objects[n].colours[install.PLAYER])
            for c in range(1, install.COLOURS):
                rc = _record(rs, inst.records[k][f"{n}/colour{c}"])
                assert rc[0] == r0[0] and rc[2] == r0[2], (k, n, c)
                listc = [colour_of(table, pal, rc[1] + 1 + i)[0] for i in range(n0)]
                target = tuple(round(v * red[0] / 248) for v in install.COLOUR_TARGETS[c])
                want = rgb(pal.entries[nearest(pal, target) & 0x3FF])
                is_red = [tuple(int(v) for v in e) == red for e in by_index[k].objects[n].colours[install.PLAYER]]
                assert any(is_red), (k, n)
                for i in range(n0):
                    assert listc[i] == (want if is_red[i] else list0[i]), (k, n, c, i)
    assert inst.colour_entries <= inst.colour_room
    record_property("colour_entries", {"used": inst.colour_entries, "left": inst.colour_room - inst.colour_entries})

