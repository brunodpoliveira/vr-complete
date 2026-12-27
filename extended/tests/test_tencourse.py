"""Phase 8 (M5): the seven Saturn courses in their banks and TGP slots, budget-checked."""
import math

import pytest

from vrtools.arcade.patch import COPRO_FREE, COPRO_ZERO_GAPS, PatchError
from vrtools.arcade.romset import RomSet
from vrtools.arcade.tencourse import COURSES, OFF_COURSE_LIMIT, CoursePlan, build_all, tgp_budget
from vrtools.arcade.tgp import slot_table
from tests.test_convert_collision import _saturn_course


BANK_ONE_FLOOR = 4_656      # bytes bank 1 has in its largest free run, EXACTLY (review, Phase 33 fix wave: not a floor chosen to pass).
                            # Phase 26 stage 2 kept 13 000 as a floor (13 488 left with three stored reverse lines a converted course);
                            # Phase 33's Bay Bridge one-line reverse variant (a stopgap, tencourse.ORIGINAL_REVERSE_PAIRS) takes 12 336
                            # of the 13 488, by design: the bank is full, and any other writer into bank 1 changes this number
                            # (issue 7: 1 152 -> 1 840. Pacific Coast starts at its START gate on the arrows'
                            # lap, 81 more road quads and a 752-byte larger reverse block, and its aligned backdrop is 2 452 smaller;
                            # public pull request 13: 1 840 -> 2 896, its ground has fewer surface records;
                            # v0.7.3, Pacific Coast's corrected lap and the fillers' winding: 2 896 -> 4 656)


def replace_copro_free(rs: RomSet, words: int) -> RomSet:
    """A RomSet whose free TGP area keeps only `words` free words: the rest of every free run is filled with a
    marker word, so the allocator sees less space."""
    copro = bytearray(rs.copro_data)
    left = words
    for start, count in COPRO_ZERO_GAPS + COPRO_FREE:
        keep = min(left, count)
        left -= keep
        for w in range(start + keep, start + count):
            copro[4 * w:4 * w + 4] = b"\x11\x22\x33\x44"
    return RomSet(rs.program, rs.boot, rs.data, rs.polygons, bytes(copro), rs.tgp_program)


def test_course_plan_table_is_consistent():
    assert [p.tgp_slot for p in COURSES] == list(range(3, 10)) and len({p.name for p in COURSES}) == 7
    assert all(p.template == {1: 0, 2: 1, 3: 2}[p.bank] for p in COURSES)
    assert all(0 <= p.label <= 2 and 0.5 <= p.min_coverage <= 1.0 for p in COURSES)
    assert next(p for p in COURSES if "SPEEDWAY" in p.path).min_coverage == 0.8
    assert all(p.min_coverage == 0.98 for p in COURSES if "SPEEDWAY" not in p.path)
    assert isinstance(COURSES[0], CoursePlan) and COURSES[0].thin == 0.0
    assert all(p.reverse for p in COURSES)                                   # Phase 26 stage 2: a reverse variant on every course
    assert {p.name: p.reverse_pairs for p in COURSES if p.reverse_pairs != tuple(range(8))} == {   # plan D2: three stored lines on the
        **{n: (0, 7, 7, 5, 5, 5, 5, 7) for n in ("AMAZON FALLS", "PACIFIC COAST", "SURFERS OVAL", "SURFERS ROAD")},   # bank-1 courses;
        "METROPOLIS": (0, 7, 2, 3, 5, 5, 6, 7)}                              # after the owner's drive: Metropolis's ±8 cars on ±5
    assert all(p.bank == 1 for p in COURSES if len(set(p.reverse_pairs)) == 3)


REVERSE_LINE_SIDE = (0, 8, 3, -3, -8, -5, 0, 5)     # the eight lines' places across the road (units, right positive), as built on every course


def test_no_reverse_grid_puts_a_car_right_behind_another():
    """After v0.7.3 (measured on Diablo Canyon, Alpine and Metropolis): on the standing grid the game turns a car whose neighbour on the next
    road point stands 2 units or less to its side, not only on its own line; at 3 units and more none was turned. On every course's
    reverse grid the cars on neighbouring points stand at least 3 units apart across the road."""
    from tests.test_convert_race import CAR_LINES
    from vrtools.arcade.tencourse import BANK_ONE_GRID, EIGHT_LINE_GRID, interleaved_grid
    assert EIGHT_LINE_GRID == (0, 1, 3, 2, 4, 5, 7, 6, 8, 9, 12, 10, 14, 11, 13, 15)
    assert max(abs(point - car) for car, point in enumerate(EIGHT_LINE_GRID)) == 2           # near the game's own order
    assert {p.name: p.reverse_grid for p in COURSES if p.name in ("ALPINE", "DIABLO CANYON", "METROPOLIS")} == {
        "ALPINE": EIGHT_LINE_GRID, "DIABLO CANYON": EIGHT_LINE_GRID, "METROPOLIS": BANK_ONE_GRID}

    def gaps(plan, grid):
        side = {point: REVERSE_LINE_SIDE[plan.reverse_pairs[CAR_LINES[car]]] for car, point in enumerate(grid) if car}
        assert sorted(side) == list(range(1, 16)), plan.name
        return min(abs(side[p] - side[p + 1]) for p in range(1, 15))
    for plan in COURSES:
        assert gaps(plan, plan.reverse_grid) >= 3, plan.name
        assert gaps(plan, tuple(range(16))) == 0, plan.name                                   # the control: the game's order
    metropolis = next(p for p in COURSES if p.name == "METROPOLIS")
    own = interleaved_grid(tuple(metropolis.reverse_pairs[line] for line in CAR_LINES))        # no two of one line together, yet
    assert gaps(metropolis, own) == 2                                                          # five cars turned, up to 29.4 degrees


def test_the_bank_one_reverse_grid_interleaves_its_two_lines():
    """Phase 26 stage 2, after the owner's drive (stage 2 findings §11.5): on the four courses whose variant shares three stored
    lines (BANK_ONE_PAIRS) the reverse grid is the measured `grid_alt`: cars 5-12 (the +5 line) on points 1, 3, ..., 15, cars 1-4
    and 13-15 (the -5 line) on 2, 4, ..., 14, so no two cars of one stored line stand on neighbouring points (10 units nose to
    tail, where the game's contact B turned them on the standing grid). Metropolis takes the same order
    (its lines run close together); Alpine and Diablo Canyon have EIGHT_LINE_GRID (the test above)."""
    from tests.test_convert_race import CAR_LINES
    from vrtools.arcade.tencourse import BANK_ONE_GRID, BANK_ONE_PAIRS
    assert {k: BANK_ONE_GRID[k] for k in range(5, 13)} == {5: 1, 6: 3, 7: 5, 8: 7, 9: 9, 10: 11, 11: 13, 12: 15}
    assert {k: BANK_ONE_GRID[k] for k in (1, 2, 3, 4, 13, 14, 15)} == {1: 2, 2: 4, 3: 6, 4: 8, 13: 10, 14: 12, 15: 14}
    assert BANK_ONE_GRID[0] == 0 and sorted(BANK_ONE_GRID) == list(range(16))
    assert {p.name for p in COURSES if p.reverse_grid == BANK_ONE_GRID} == {"AMAZON FALLS", "METROPOLIS", "PACIFIC COAST", "SURFERS OVAL", "SURFERS ROAD"}
    assert all(p.reverse_grid == BANK_ONE_GRID for p in COURSES if p.reverse_pairs == BANK_ONE_PAIRS)

    def neighbours_on_one_line(grid):
        at = {grid[k]: BANK_ONE_PAIRS[CAR_LINES[k]] for k in range(1, 16)}           # opponent's point -> stored line
        return [(p, p + 1) for p in range(1, 15) if at[p] == at[p + 1]]
    assert neighbours_on_one_line(tuple(range(16)))                                  # the normal grid: cars 1-4 on -5 in a row ...
    assert not neighbours_on_one_line(BANK_ONE_GRID)                                 # ... grid_alt: the two lines alternate


def test_backdrop_headers_list_every_variant():
    """Phase 26: the `gfx` routine reads [header] of a variant as of a normal entry, so the GFX_MAGIC check covers both."""
    from vrtools.arcade.directory import ORIGINALS, CourseEntry10, ReverseRecord
    from vrtools.arcade.tencourse import backdrop_headers
    from dataclasses import replace
    a = CourseEntry10("ALPINE", 0, 3, 0x15A2B0, 3, 2, 0x27B000, 0x28C000, None, 0x1E0000)
    m = CourseEntry10("METROPOLIS", 1, 2, 0x18ACD0, 6, 1, 0x27C000, 0x28D000, None, 0x1E015C)
    m = replace(m, reverse=ReverseRecord(0x28EA00, replace(m, header_base=0x1A0000)))
    assert backdrop_headers([a, m]) == [(3, 0x15A2B0), (2, 0x18ACD0), (2, 0x1A0000)]
    assert backdrop_headers(list(ORIGINALS)) == [(3, 0x100000), (1, 0x100000), (2, 0x100000)]


def test_tgp_budget_counts_the_free_words(romset_zip):
    rs = RomSet.from_zip(romset_zip)
    full = tgp_budget(rs)
    assert full == sum(n for _, n in COPRO_ZERO_GAPS + COPRO_FREE)      # the 0xff tail plus the zero gaps
    assert tgp_budget(replace_copro_free(rs, 0x8000)) == 0x8000


SATURN_GATES = {"ALPINE": (88, 215, 398), "AMAZON FALLS": (0, 117, 237), "DIABLO CANYON": (179, 289, 421),   # 22h: Diablo's pit list (its lap
                "METROPOLIS": (0, 126, 222), "PACIFIC COAST": (11, 157, 287), "SURFERS OVAL": (127, 299, 382),      # start at the mouth) moved its
                "SURFERS ROAD": (127, 299, 436)}   # points by 4-5; Phase 22l: Amazon and Metropolis start at their START gate, the Oval and Road 50-60 units after it
# (issue 7: Alpine and Pacific Coast on their new laps; before 65, 192, 333 and 40, 186, 320; v0.7.3: Pacific Coast 13, 158, 289 before)


def _expected_checkpoints(c) -> tuple[int, ...]:
    """The converted course's checkpoints: its Saturn gates (Phase 22e), less those the start rule drops (Phase 22i/22l)."""
    from vrtools.convert.race import gate_checkpoints
    return gate_checkpoints(list(SATURN_GATES[c.entry.name]), len(c.centreline))


def test_build_all_fits_the_budgets(romset_zip, saturn_cue):
    rs = RomSet.from_zip(romset_zip)
    before = tgp_budget(rs)
    out, conv = build_all(rs, saturn_cue)
    assert [c.entry.name for c in conv] == [p.name for p in COURSES]
    assert [c.entry.tgp_slot for c in conv] == list(range(3, 10))
    assert 0 <= tgp_budget(out) < before
    assert tgp_budget(out) >= 4_900                                      # GitHub issue 4 item 7 (Bruno, 2026-12-06: lower the floor): Alpine and Pacific Coast on their new laps, Pacific Coast from its START gate (81 more road quads), leave 4 927 (7 651 before), the room kept for later scenery is smaller; Phase 25 (Pascal): the grass runs end where the road's slope changes, GRASS_CHORD_TOL 0.15 (7 651 left at p25play2; 9 864 before); Phase 22l: 9 500, the flag starts' split before the line (9 621 left at p22play90 with the apron's slices split too — to the road alone the Oval's field stalled); Phase 22k (Pascal): walls following the drawn faces, BARRIER_CHORD_TOL 2.0 (11 185 left at p22play80; 10 725 at p22play85 with the wall_min floor of the run's line); Phase 22j: 12 000 (15 681 left at p22play61); Phase 19 review: 30 000 -> 25 000 (Pascal), Phase 22: 17 500
    assert slot_table(out)[:3] == slot_table(rs)[:3]                      # the originals' slots untouched
    bases = sorted((c.entry.bank, c.entry.header_base) for c in conv)
    for (b1, h1), (b2, h2) in zip(bases, bases[1:]):
        assert b1 != b2 or h2 - h1 >= 0x10000                             # two blobs in a bank never overlap (blobs are >= 64 KB)
    assert all(c.report["capped_cells"] == 0 for c in conv)
    # Phase 22o: one START arch — the host's start gantry only where the Saturn's gate is not at the line
    assert {c.entry.name: c.report["start_gantry"] for c in conv} == {"ALPINE": True, "AMAZON FALLS": False, "DIABLO CANYON": True,
                                                                        "METROPOLIS": False, "PACIFIC COAST": True, "SURFERS OVAL": False, "SURFERS ROAD": False}
    assert all(c.report["grid_boards"] is False for c in conv)             # Phase 22q: no host grid boards (the country flags' row)
    shifted = {c.entry.name for c in conv if c.entry.map_tx != 149.0}  # Phase 14: the anticlockwise courses shift the HUD map
    assert shifted == set()                                            # (vr-complete issue 4 item 7: Alpine and Pacific Coast now clockwise)
    assert all((c.entry.map_tx, c.entry.map_cross) == (237.0, 22) for c in conv if c.entry.name in shifted)
    assert all((c.entry.map_tx, c.entry.map_cross) == (149.0, 0) for c in conv if c.entry.name not in shifted)
    assert all(c.entry.off_course == OFF_COURSE_LIMIT for c in conv)
    from vrtools.convert.place import COURSE_OF_TEMPLATE, GRID_OF_COURSE, grid_pose
    for c in conv:                                                        # the car spawns on the converted road
        if c.entry.name == "DIABLO CANYON":                               # Phase 22f: it spawns in its pit lane (22n: 40 units in), beside
            continue                                                      # the lap's road (the pit-lane placement)
        course = COURSE_OF_TEMPLATE[c.entry.template]
        point = GRID_OF_COURSE[course][0]
        px, pz, _, _ = grid_pose(rs, course)
        cl = c.centreline
        near = min(range(len(cl)), key=lambda i: math.dist(cl[i], (px, pz)))
        assert math.dist(cl[near], (px, pz)) < 5.0, (c.entry.name, cl[near], (px, pz))        # the road passes under the car
        assert abs(((near - point) + len(cl) // 2) % len(cl) - len(cl) // 2) <= 2, (c.entry.name, near, point)   # at its spawn point (±1 slice)
    oval = next(c for c in conv if c.entry.name == "SURFERS OVAL")
    usable = sum(1 for s in _saturn_course(saturn_cue, "SPEEDWAY/TRCKSPEE").segments if s.corners() is not None)
    assert len(oval.lap.order) < 0.9 * usable                             # the unused infield is left out
    import struct
    from vrtools.arcade.race import RACE_BLOB_BYTES, decode_race_blob, race_blob_layout
    from vrtools.arcade.tencourse import race_blob_address, tile_table_address
    for k, c in enumerate(conv):                                          # every course races on its own blob
        assert c.entry.race == race_blob_address(k) and c.entry.laps == 5
        lay = race_blob_layout(c.entry.race)
        ptrs = struct.unpack_from("<12I", out.program, c.entry.race - 0x200000)
        assert all(lay["records"] <= p < lay["checkpoints"] for p in ptrs)
        blob = decode_race_blob(out, c.entry.race)
        assert all(abs(a - b) <= 2 for a, b in zip(blob.checkpoints, _expected_checkpoints(c))) and len(blob.checkpoints) == len(_expected_checkpoints(c)), (c.entry.name, blob.checkpoints)
        assert blob.times[(0, 0)].initial == 2080
        assert len(blob.cars) == 16 and blob.cars[0].perf == pytest.approx(2.847, abs=0.001)
    assert race_blob_address(0) >= tile_table_address(7) and race_blob_address(1) - race_blob_address(0) == RACE_BLOB_BYTES
    from vrtools.arcade.spawn import GRID_BOARDS, KEEP_HANDLERS, MINIMAP, decode_spawn_list, road_relative
    from vrtools.arcade.tencourse import spawn_list_address
    for k, c in enumerate(conv):                                          # the host's props are gone, its furniture re-placed
        assert c.entry.spawn_table == spawn_list_address(k)
        ents = decode_spawn_list(out, c.entry.spawn_table)
        assert ents and {e.handler for e in ents} <= KEEP_HANDLERS
        cps = _expected_checkpoints(c)
        placed_at = {}
        for e in ents:
            if e.handler == MINIMAP:
                continue
            rp, lat, _ = road_relative(e, c.centreline)
            placed_at.setdefault(e.handler, []).append(rp)
            if abs(lat) < 13 and e.handler != GRID_BOARDS:                  # on the tarmac: only at the start line or a checkpoint
                assert min(abs(((rp - p) + len(c.centreline) // 2) % len(c.centreline) - len(c.centreline) // 2) for p in cps) <= 6, (c.entry.name, e)
        gantries = sorted(rp for h, rps in placed_at.items() if h not in (GRID_BOARDS,) and h != 0xFFB07F for rp in rps)
        assert all(abs(a - b) <= 3 for a, b in zip(gantries, cps[1:])), (c.entry.name, gantries, cps)
    assert spawn_list_address(0) >= race_blob_address(7)


def test_build_all_names_the_course_that_does_not_fit(romset_zip, saturn_cue):
    rs = RomSet.from_zip(romset_zip)
    small = replace_copro_free(rs, words=0x4000)                 # Alpine needs about 0x4800 words (929 quads and their lists)
    with pytest.raises(PatchError, match="ALPINE"):
        build_all(small, saturn_cue, plans=COURSES[:1])


def test_build_all_keeps_every_list_and_quad_inside_a_tgp_window(romset_zip, saturn_cue):
    """The TGP reads ROM through a 32K-word window: it sets the window base from a list's or a quad's address and
    walks on with a 15-bit index, so a list (count + entries) or a 16-word quad that straddles a multiple of
    0x8000 words continues from I/O address 0, not from ROM. The originals never straddle."""
    from vrtools.arcade import tgp
    rs = RomSet.from_zip(romset_zip)
    out, conv = build_all(rs, saturn_cue)
    words = tgp.words(out)
    for c in conv:
        block, pool = slot_table(out)[c.entry.tgp_slot]
        assert pool % tgp.QUAD_WORDS == 0, (c.entry.name, hex(pool))                  # a quad never crosses 0x8000
        # walk the lists as the TGP does: every referenced offset's count + entries inside one window
        offs = sorted({w for w in _list_offsets(out, c) if w})
        for off in offs:
            at = block + off
            count = words[at]
            assert (at // 0x8000) == ((at + count) // 0x8000), (c.entry.name, hex(at), count)


def _list_offsets(rs, c):
    """The list offsets a converted course's collision map carries (its blob's 128x128 halfword map)."""
    from vrtools.arcade.course import collision_map, course_entry_at
    e = course_entry_at(rs, c.entry.bank, c.entry.header_base)
    return collision_map(rs, e)


def test_interior_on_the_left_from_the_signed_area(romset_zip):
    """The HUD map is car-centred and heading-up: a course whose interior lies on the car's left (anticlockwise) hangs
    its outline to the left of the cross, into the middle of the screen (Phase 14). The sign of the centreline's
    shoelace area over (x, z) tells the side; the three originals are clockwise (recon: -505k, -449k, -656k)."""
    from vrtools.arcade.course import course_table, road_centreline, road_lines
    from vrtools.arcade.tencourse import interior_on_the_left
    square_ccw = [(0, 0), (10, 0), (10, 10), (0, 10)]          # heading +x first, turning towards +z: the interior on the left
    assert interior_on_the_left(square_ccw) and not interior_on_the_left(square_ccw[::-1])
    rs = RomSet.from_zip(romset_zip)
    for e in course_table(rs):
        assert not interior_on_the_left(road_centreline(road_lines(rs, e)))


def test_the_direction_screens_block_tops_the_colour_run(romset_zip):
    """Phase 26 stage 3 (plan D11, Task 5): `dirscreen_block()` is dirgfx's block, at most 8 192 bytes ending at the colour-table
    run's end 0x2c0000, 16-aligned, erased in the original; the annex's colour-run region ends at its start and no annex region
    meets it or the start-gantry block; the select pictures' free-run search leaves it out; and `install_dirscreen_block` gives a
    new set with block_image there (nothing else changed, the given set untouched), keeps a set that has it, and refuses ROM that
    is neither erased nor the block."""
    from vrtools.arcade.course import CODE_FREE
    from vrtools.arcade.dirgfx import BLOCK_LIMIT, block_image, block_start
    from vrtools.arcade.gantry import BLOCK_BYTES
    from vrtools.arcade.picture import free_runs
    from vrtools.arcade.romset import V60_PROGRAM
    from vrtools.arcade.tencourse import (COLOUR_RUN_TAIL, annex_regions, dirscreen_block, install_dirscreen_block, picture_exclusions,
                                          start_gantry_address)
    lo, hi = dirscreen_block()
    assert (lo, hi) == (block_start(), 0x2C0000) and hi == COLOUR_RUN_TAIL[1] and hi - lo <= BLOCK_LIMIT == 8192 and lo % 16 == 0
    assert COLOUR_RUN_TAIL[0] < lo
    rs = RomSet.from_zip(romset_zip)
    assert set(rs.program[lo - V60_PROGRAM:hi - V60_PROGRAM]) == {0xFF}
    assert annex_regions()[-1] == (COLOUR_RUN_TAIL[0], lo)
    gantry = (start_gantry_address(), start_gantry_address() + BLOCK_BYTES)
    for a, b in annex_regions():
        assert b <= lo or a >= hi
        assert b <= gantry[0] or a >= gantry[1]
    assert gantry[1] <= lo and (lo, hi - lo) in picture_exclusions()
    assert all(a + n <= lo or a >= hi for a, n in free_runs(rs, picture_exclusions()))
    out = install_dirscreen_block(rs)
    assert out.program[lo - V60_PROGRAM:hi - V60_PROGRAM] == block_image(lo)[0]
    assert out.program[:lo - V60_PROGRAM] == rs.program[:lo - V60_PROGRAM] and out.program[hi - V60_PROGRAM:] == rs.program[hi - V60_PROGRAM:]
    assert set(rs.program[lo - V60_PROGRAM:hi - V60_PROGRAM]) == {0xFF}
    assert install_dirscreen_block(out).program == out.program
    prog = bytearray(out.program)
    prog[lo - V60_PROGRAM] ^= 1
    with pytest.raises(PatchError, match=f"{lo:#x}"):
        install_dirscreen_block(RomSet(bytes(prog), rs.boot, rs.data, rs.polygons, rs.copro_data, rs.tgp_program))


FAR_START = {"ALPINE", "DIABLO CANYON", "PACIFIC COAST"}
# vr-complete report 15 (6f51898): on these courses the lap does not start at the Saturn's START gate, so
# gates.far_start_as_checkpoint gives that gate the C.P. banner (C.P. lettering 7 faces, START 14)


def test_the_ten_course_set_keeps_polygon_rom_free(romset_zip, saturn_cue):
    """Phase 18: with the Saturn's terrain, road paint and structures on all seven courses the polygon ROM keeps
    POLY_FLOOR_BYTES free; only small distant terrain is thinned, never half of a course's terrain. Weather Task 7 (the whole
    suite): POLY_FLOOR_BYTES is the room the courses' own installers keep (the lettering, the far copies: tencourse refuses to go
    under it) BEFORE the weather, which then takes 145 696 bytes of it for its three object blocks (its layout's "polygon" blocks):
    a weather build leaves 8 952 bytes, held by test_weather_carrier.py::test_the_polygon_roms_room_after_the_weather
    (POLY_FREE_FLOOR). So the floor is checked here with the weather's blocks counted back, and future scenery needs room freed
    first."""
    from vrtools.arcade.tencourse import POLY_FLOOR_BYTES, load_saturn_course, poly_budget, ten_course_set
    from vrtools.convert.geometry import course_quads
    rs = RomSet.from_zip(romset_zip)
    out, conv = build_all(rs, saturn_cue)
    out = ten_course_set(out, conv)
    from vrtools.arcade.weather import layout as weather_layout
    weather = sum(b.size for b in weather_layout.blocks() if b.space == "polygon")
    assert weather == 145_696 and poly_budget(out) + weather >= POLY_FLOOR_BYTES, (poly_budget(out), weather)
    for plan, c in zip(COURSES, conv):
        sat = load_saturn_course(saturn_cue, plan.path)
        terrain = len(course_quads(sat, (1,)))
        assert c.report["terrain_thinned"] < 0.5 * terrain, (plan.name, c.report["terrain_thinned"], terrain)
        if plan.terrain_thin == 0 and plan.thin == 0:                    # nothing thinned: every polygon of every layer is drawn
            hidden = 27 * c.report["hidden_gates"]                       # Phase 22t: a C.P. gate that is no checkpoint (27 faces) is left out
            copies = c.report["lettering_copies"]                         # Phase 26 stage 2: the gates' mirrored lettering
            far = 7 if plan.name in FAR_START else 0                      # report 15: the far START gate has the C.P. banner (7 faces less)
            assert c.report["quads"] == sum(len(course_quads(sat, (g,))) for g in range(5)) - hidden - far + copies, plan.name   # (review: no verge holes)
    assert {plan.name: c.report["hidden_gates"] for plan, c in zip(COURSES, conv) if c.report["hidden_gates"]} == {"PACIFIC COAST": 1}
    assert {plan.name: c.report["lettering_copies"] for plan, c in zip(COURSES, conv)} == {   # START 14 faces, C.P. 7, each copied
        plan.name: 28 - 7 * (plan.name in FAR_START) - 7 * (plan.name == "PACIFIC COAST") for plan in COURSES}


def test_every_course_has_its_own_backdrop(romset_zip, saturn_cue):
    """Phase 18b: each converted course's graphics-upload directory carries its own panorama (the converted Saturn
    backdrop), the host bank's other tile uploads kept; the three originals' backdrops are untouched; each bank keeps
    room."""
    import hashlib
    from vrtools.arcade.backdrop import read_panorama
    from vrtools.arcade.blob import free_runs
    from vrtools.arcade.course import course_entry_at
    from vrtools.arcade.tencourse import ten_course_set
    from vrtools.convert.backdrop import TOP_CODE
    rs = RomSet.from_zip(romset_zip)
    out, conv = build_all(rs, saturn_cue)
    out = ten_course_set(out, conv)
    for bank in (1, 2, 3):
        a, b = read_panorama(rs, course_entry_at(rs, bank)), read_panorama(out, course_entry_at(out, bank))
        assert a.tiles == b.tiles and a.palettes == b.palettes and (a.map == b.map).all() and a.uploads == b.uploads, bank
        if bank == 1:                                                      # Phase 26 stage 2: design §6.4 (Pascal) spends bank 1's free space on the
            assert max(n for _, n in free_runs(out, bank, min_size=16)) == BANK_ONE_FLOOR, bank   # reverse lines (99 888 of 113 380 bytes), so the
        else:                                                              # Phase 18b reserve no longer applies there; a later writer that does not
            assert sum(n for _, n in free_runs(out, bank)) >= 16 * 1024, bank   # fit fails in place_blob with the sizes
    for c in conv:
        host = read_panorama(rs, course_entry_at(rs, c.entry.bank))
        p = read_panorama(out, course_entry_at(out, c.entry.bank, c.entry.header_base))
        rep = c.report["backdrop"]
        assert hashlib.sha1(p.map.tobytes()).hexdigest() == rep["map_sha1"] and p.map.shape == (24, 256), c.entry.name
        assert TOP_CODE in p.tiles and len(p.palettes) == rep["palettes"] == 32 and rep["mean_error"] < 14, (c.entry.name, rep)
        assert p.map[0, 0] == TOP_CODE and all(c2 < 0x4000 for c2 in p.tiles), c.entry.name   # review: one code range, 32 palettes


def render_record(read, r):
    """A picture record rendered to RGB (168 x 128) from the ROM, as the select routines would draw it."""
    import struct
    import numpy as np
    from vrtools.arcade.panel import char_pixels
    n = [r.counts & 0xFF, r.counts >> 8 & 0xFF, r.counts >> 16 & 0xFF]
    data = read(r.chars_addr, 32 * sum(n))
    chars = {}
    for p in range(3):
        for k in range(n[p]):
            o = 32 * (sum(n[:p]) + k)
            chars[128 * p + k] = data[o:o + 32]
    pal = struct.unpack("<48H", read(r.normal_addr, 96)); m = struct.unpack("<336H", read(r.map_addr, 672))
    img = np.zeros((168, 128, 3), int)
    for i, local in enumerate(m):
        px = char_pixels(chars[local])
        for y in range(8):
            for x in range(8):
                w = pal[16 * (local >> 7) + px[y][x]]
                img[(i // 16) * 8 + y, (i % 16) * 8 + x] = ((w & 31) * 8, (w >> 5 & 31) * 8, (w >> 10 & 31) * 8)
    return img


def _records(out):
    import struct
    from vrtools.arcade.directory import directory_layout
    from vrtools.arcade.picture import PictureRecord
    lay = directory_layout()
    table = struct.unpack_from("<10I", out.program, lay["pictures"] - 0x200000)
    def read(a, n):
        if a >= 0xFC0000:                                         # the originals' START sets live in the boot ROM
            return out.boot[a - 0xFC0000:a - 0xFC0000 + n]
        return out.data[a - 0x100000:a - 0x100000 + n] if a < 0x200000 else out.program[a - 0x200000:a - 0x200000 + n]
    return table, [PictureRecord(*struct.unpack("<9I", read(a, 36))) for a in table], read


def test_every_entry_has_a_picture_record(romset_zip, saturn_cue):
    """Phase 21: ten picture records; the originals' point at their own select-list characters (311 / 258 / 288 in
    three runs) and the START tables; the converted ones hold at most PICTURE_CHARS characters; every blob lies in
    bank 0 or the program ROM without overlapping another (the title lettering's characters too), and no record
    targets blocks or palettes 0-95. The set's attract logo says "Extended" (title.py)."""
    from vrtools.arcade.panel import select_uploads
    from vrtools.arcade.picture import PICTURE_CHARS
    from vrtools.arcade.select import CHAR_RAM, SLOT_CHAR
    from vrtools.arcade.tencourse import ten_course_set
    rs = RomSet.from_zip(romset_zip)
    out, conv = build_all(rs, saturn_cue)
    out = ten_course_set(out, conv)
    table, recs, read = _records(out)
    n = lambda r: (r.counts & 0xFF) + (r.counts >> 8 & 0xFF) + (r.counts >> 16 & 0xFF)
    srcs = {d: s for s, d, _ in select_uploads(out)}
    for art, want in enumerate((311, 258, 288)):
        r = recs[art]
        assert n(r) == want and r.chars_addr == srcs[CHAR_RAM + 32 * SLOT_CHAR[art]] + 4
        assert r.a_dst == (0x900C00, 0x900C40, 0x900C80)[art] and r.chosen_addr >= 0xFC0000 and r.grey_addr >= 0xFC0000
    spans = []
    for r in recs[3:]:
        assert 0 < n(r) <= PICTURE_CHARS and r.a_dst == 0
        spans.append((r.chars_addr, r.map_addr + 672))
    from vrtools.arcade.title import FREE_CHARS, LOWER_MAP, boot_uploads, install_title
    src, dst, count = boot_uploads(out)[-1]                                      # the title lettering (title.py)
    assert dst == 0x780000 + 32 * FREE_CHARS[0] and boot_uploads(out)[:-1] == boot_uploads(rs)
    spans.append((src, src + 4 + 32 * count))
    spans.sort()
    assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))
    assert all(0x100000 <= a < 0x300000 for a, _ in spans)
    lower = slice(LOWER_MAP - 0x200000, LOWER_MAP - 0x200000 + 12 + 2 * 27 * 62)
    assert out.program[lower] == install_title(rs).program[lower]


def test_stand_in_entries_show_their_course_picture(romset_zip, saturn_cue):
    """Phase 21: a set with Alpine alone repeats it under the other Saturn names; their pictures are Alpine's, lettered
    with their own names: rendered back, the stand-ins match Alpine's entry above the name (rows 0-139: mean difference
    under 9 levels: two quantisations, each 3-8 off the source) and differ in the name's rows (over 12)."""
    import numpy as np
    from vrtools.arcade.tencourse import ten_course_set
    rs = RomSet.from_zip(romset_zip)
    out, conv = build_all(rs, saturn_cue, plans=[COURSES[0]])
    out = ten_course_set(out, conv, weather=False)      # a one-course set (its stand-ins' pictures fill the weather screen's room)
    _, recs, read = _records(out)
    render = lambda r: render_record(read, r)
    first = render(recs[3])
    for r in recs[4:]:
        other = render(r)
        assert np.abs(other[:140] - first[:140]).mean() < 9.0
        assert np.abs(other[148:164] - first[148:164]).mean() > 12.0


def test_every_saturn_course_has_three_gates_on_its_lap(saturn_cue, romset_zip):
    """Phase 22e recon (docs/follow-ups.md): each Saturn course draws a START/GOAL gate and two C.P. gates as props
    spanning the road; on the converted laps (Pascal's choice A) they are the checkpoints."""
    from vrtools.arcade.tencourse import COURSES, load_saturn_course
    from vrtools.convert.gates import saturn_gates
    from vrtools.convert.geometry import placed
    from vrtools.convert.lap import centreline, order_slices
    from vrtools.convert.place import COURSE_OF_TEMPLATE, GRID_OF_COURSE, choose_placement, grid_pose
    rs = RomSet.from_zip(romset_zip)
    want = SATURN_GATES
    for plan in COURSES:
        sat = load_saturn_course(saturn_cue, plan.path); gc = COURSE_OF_TEMPLATE[plan.template]
        pl = choose_placement(sat, grid_pose(rs, gc), grid_point=GRID_OF_COURSE[gc][0], min_coverage=plan.min_coverage,
                              flag_start=plan.flag_start)
        with placed(pl.angle, pl.tx, pl.tz):
            lap = order_slices(sat, start_slice=pl.start_slice, direction=pl.direction, min_coverage=plan.min_coverage)
            got = saturn_gates(sat, centreline(lap))
        assert len(got) == 3 and all(abs(a - b) <= 2 for a, b in zip(got, want[plan.name])), (plan.name, got)


def test_the_lap_starts_at_the_saturns_flag_where_it_fits(saturn_cue):
    """Phase 22l (Pascal: "let's do the flag start"): a course whose plan names `flag_start` has its lap start that
    many centreline points after the Saturn's START gate (0: at it) — Amazon Falls and Metropolis at the flag (map
    extents 737 and 714 of 970), the Surfers Oval and Surfers Road 60 units after it (992 at the flag, 935 and 944
    there); Alpine (1202) and Pacific Coast (1139) cannot, Diablo starts by its flag through its pit-lane placement. Issue 7:
    on the arrows' lap Pacific Coast's best grid pose (no flag_start) has the line 13 points before the gate (v0.7.3: 11)."""
    import os
    from pathlib import Path
    from vrtools.arcade.romset import RomSet
    from vrtools.arcade.tencourse import COURSES, load_saturn_course
    from vrtools.convert.gates import start_gate_point
    from vrtools.convert.geometry import placed
    from vrtools.convert.lap import centreline, order_slices
    from vrtools.convert.place import COURSE_OF_TEMPLATE, GRID_OF_COURSE, choose_placement, grid_pose
    rs = RomSet.from_zip(Path(os.environ["VR_ROMDIR"]) / "vr.zip")
    flagged = {p.name: p.flag_start for p in COURSES if p.flag_start is not None}
    assert flagged == {"AMAZON FALLS": 0, "METROPOLIS": 0, "SURFERS OVAL": 5, "SURFERS ROAD": 6}
    for plan in COURSES:
        if plan.flag_start is None:
            continue
        sat = load_saturn_course(saturn_cue, plan.path); gc = COURSE_OF_TEMPLATE[plan.template]
        pl = choose_placement(sat, grid_pose(rs, gc), grid_point=GRID_OF_COURSE[gc][0], min_coverage=plan.min_coverage,
                              flag_start=plan.flag_start)
        with placed(pl.angle, pl.tx, pl.tz):
            lap = order_slices(sat, start_slice=pl.start_slice, direction=pl.direction, min_coverage=plan.min_coverage)
            cl = centreline(lap)
            k = start_gate_point(sat, cl)
        n = len(cl)
        assert k is not None and (n - k) % n <= plan.flag_start + 1 and (n - k) % n >= max(0, plan.flag_start - 1), (plan.name, k, n)



def test_the_aligned_backdrop_moves_at_most_half_a_tile(saturn_cue, romset_zip):
    """vr-complete (issue 4 item 7): with `backdrop_align` the column offset is the nearest multiple of 8 (a whole tile, at most 4
    columns of 2048 from the unaligned one). Only Pacific Coast uses it: its START gate start needs 1776 bytes more in bank 1,
    and the aligned panorama gives 2452 back (offset 118 -> 120, 89700 -> 87248 bytes). v0.7.3: the
    course turned with its new start, and its offset is a whole tile without the rounding (16)."""
    from vrtools.arcade import tencourse as tc
    from vrtools.arcade.backdrop import encode_panorama
    from vrtools.arcade.romset import RomSet
    from vrtools.convert.geometry import placed
    assert {p.name for p in COURSES if p.backdrop_align} == {"PACIFIC COAST"}
    rs = RomSet.from_zip(romset_zip)
    plan = next(p for p in COURSES if p.name == "PACIFIC COAST")
    sat = tc.load_saturn_course(saturn_cue, plan.path)
    pl = tc.course_placement(rs, sat, plan.template, min_coverage=plan.min_coverage, flag_start=plan.flag_start)
    with placed(pl.angle, pl.tx, pl.tz):
        plain, aligned = (tc.column_offset_for(sat, plan.min_coverage, a) for a in (False, True))
    assert (plain, aligned) == (16, 16)
    pano = tc.load_saturn_backdrop(saturn_cue, plan.name)
    size = [len(encode_panorama(tc.backdrop_for(rs, plan.bank, pano, o)[0], 0x100000)[0]) for o in (plain, aligned)]
    assert size == [87248, 87248]


def test_no_courses_lap_runs_through_its_pit_lane(saturn_cue, romset_zip):
    """v0.7.3 (Pascal, 24 Dec 2026, Pacific Coast: "on start, oponents start partly from the pit lane and on the start the car is
    also not aligned straight"): the lap's last slice is the farthest one just behind the start line, and on Pacific Coast, whose
    line lies beside the pit lane, a slice of the lane won by 9 units: the race line ran its last 104 units down the lane and
    came back over the border at the line. No slice of a pit lane is on a course's route, and the line is straight at the start:
    its bearing turns at most 15 degrees a point there (Pacific Coast turned 29)."""
    import math
    from vrtools.arcade import tencourse as tc
    from vrtools.arcade.romset import RomSet
    from vrtools.convert.geometry import placed
    from vrtools.convert.lap import centreline, order_slices
    from vrtools.convert.place import pit_lane_of
    rs = RomSet.from_zip(romset_zip)
    in_lane, turn = {}, {}
    for plan in COURSES:
        sat = tc.load_saturn_course(saturn_cue, plan.path)
        pl = tc.course_placement(rs, sat, plan.template, min_coverage=plan.min_coverage, flag_start=plan.flag_start)
        with placed(pl.angle, pl.tx, pl.tz):
            lap = order_slices(sat, start_slice=pl.start_slice, direction=pl.direction, min_coverage=plan.min_coverage)
            cl = centreline(lap)
        in_lane[plan.name] = [i for i in lap.route if i in pit_lane_of(sat).slices]
        b = [math.atan2(cl[k + 1][0] - cl[k][0], cl[k + 1][1] - cl[k][1]) for k in range(-4, 3)]
        turn[plan.name] = round(max(abs(math.degrees(math.remainder(q - p, math.tau))) for p, q in zip(b, b[1:])), 1)
    print(turn)
    assert in_lane == {p.name: [] for p in COURSES}
    assert max(turn.values()) <= 15, turn


def test_pacific_coasts_pit_entry_is_off_the_race_road(saturn_cue, romset_zip):
    """vr-complete (issue 4 item 7): on the arrows' lap the line of Pacific Coast's pit lane follows the race road for 104 units
    from the mouth. The entry quad there (45 units in, 3 units off the race line) took every car into the pit, the autopilot on
    the line too (2 stops in 2 laps). With PitLane.entry_off_road the entry lies where the lane runs 30 units off the race line,
    and the box stays after it. Only Pacific Coast sets the flag."""
    import math
    from vrtools.arcade import tencourse as tc
    from vrtools.arcade.romset import RomSet
    from vrtools.convert import collision
    from vrtools.convert.geometry import placed
    from vrtools.convert.lap import centreline, order_slices
    from vrtools.convert.place import PIT_LANES
    assert [k for k, p in PIT_LANES.items() if p.entry_off_road] == ["605058cec7430b9d"]
    rs = RomSet.from_zip(romset_zip)
    plan = next(p for p in COURSES if p.name == "PACIFIC COAST")
    sat = tc.load_saturn_course(saturn_cue, plan.path)
    pl = tc.course_placement(rs, sat, plan.template, min_coverage=plan.min_coverage, flag_start=plan.flag_start)
    with placed(pl.angle, pl.tx, pl.tz):
        cc = tc.course_collision(sat, pl, plan.template, min_coverage=plan.min_coverage, banking=plan.banking, camber=plan.camber,
                                 lane_points=plan.lane_points)
        cl = centreline(order_slices(cc.sat, start_slice=pl.start_slice, direction=pl.direction, min_coverage=plan.min_coverage))
        k = collision.pit_entry_quad(cc.sat, cc.col, cl)
        box = collision.pit_box(cc.sat, cc.col, cl)
    x, z = cc.col.quads[k].centre[0], cc.col.quads[k].centre[2]
    assert min(math.hypot(px - x, pz - z) for px, pz in cl) > 25
    assert math.hypot(box[0] - x, box[2] - z) >= collision.PIT_BOX_MIN_RUN


def test_alpines_pit_box_is_past_the_entry_pair(saturn_cue, romset_zip):
    """vr-complete (issue 4 item 7): on the arrows' lap Alpine's entry quad is 111 units long. The box of 0.4.0's search
    stood on it (z 431.5), and then at z 322 behind it. In both cases the parked car came onto the entry quad again with a
    stop left, and the game made a second stop. The box is now past the pair along the lane, on no quad of the pair."""
    import math
    from vrtools.arcade import tencourse as tc
    from vrtools.arcade.romset import RomSet
    from vrtools.convert import collision
    from vrtools.convert.geometry import placed
    from vrtools.convert.lap import centreline, order_slices
    rs = RomSet.from_zip(romset_zip)
    plan = next(p for p in COURSES if p.name == "ALPINE")
    sat = tc.load_saturn_course(saturn_cue, plan.path)
    pl = tc.course_placement(rs, sat, plan.template, min_coverage=plan.min_coverage, flag_start=plan.flag_start)
    with placed(pl.angle, pl.tx, pl.tz):
        cc = tc.course_collision(sat, pl, plan.template, min_coverage=plan.min_coverage, banking=plan.banking, camber=plan.camber,
                                 lane_points=plan.lane_points)
        cl = centreline(order_slices(cc.sat, start_slice=pl.start_slice, direction=pl.direction, min_coverage=plan.min_coverage))
        line = collision.pit_lane_centres(cc.sat, cl)
        k = collision.pit_entry_quad(cc.sat, cc.col, cl)
        box = collision.pit_box(cc.sat, cc.col, cl)
    pair = [cc.col.quads[q].corners for q in (k, k + 1)]
    on_pair = [i for i, p in enumerate(line) if any(collision._point_in_xz(c, *p) for c in pair)]
    at_box = min(range(len(line)), key=lambda i: math.dist(line[i], (box[0], box[2])))
    assert on_pair and at_box > max(on_pair)
    assert not any(collision._point_in_xz(c, box[0], box[2]) for c in pair)


def test_a_drawn_cp_gate_is_always_a_checkpoint(saturn_cue, romset_zip):
    """Phase 22t (Pascal, 8 Nov: "one remaining checkpoint flag in pacific ... with no real checkpoint under it"): Phase
    22i dropped a Saturn gate within GATE_START_GAP points after our start line as a checkpoint (Pacific Coast's first
    C.P., 400 units after the line), but the gate was still drawn. `hide_unused_gates` leaves out the C.P. gates (68
    vertices) that are not checkpoints, from the scenery and the collision alike; the START/GOAL gate (96) always stays
    (on the Oval and Surfers Road it stands 50-60 units before our line: the line's own arch), except a far one: vr-complete
    report 15 gives it the C.P. banner, and the host's START gantry stands at the line."""
    import math
    from vrtools.arcade.tencourse import COURSES, load_saturn_course
    from vrtools.arcade.tencourse import START_GATE_NEAR
    from vrtools.convert.gates import GATE_GROUP, far_start_as_checkpoint, hide_unused_gates, saturn_gates
    from vrtools.convert.geometry import face_quads, placed
    from vrtools.convert.lap import centreline, order_slices
    from vrtools.convert.place import COURSE_OF_TEMPLATE, GRID_OF_COURSE, choose_placement, grid_pose
    from vrtools.convert.race import gate_checkpoints
    rs = RomSet.from_zip(romset_zip)
    hidden = {}
    for plan in COURSES:
        sat = load_saturn_course(saturn_cue, plan.path); gc = COURSE_OF_TEMPLATE[plan.template]
        pl = choose_placement(sat, grid_pose(rs, gc), grid_point=GRID_OF_COURSE[gc][0], min_coverage=plan.min_coverage,
                              flag_start=plan.flag_start)
        with placed(pl.angle, pl.tx, pl.tz):
            cl = centreline(order_slices(sat, start_slice=pl.start_slice, direction=pl.direction, min_coverage=plan.min_coverage))
            cps = gate_checkpoints(saturn_gates(sat, cl), len(cl))
            # the build's steps (tencourse.course_collision): report 15 first gives a far START gate the C.P. banner, then the
            # C.P. gates that are no checkpoint go (on Pacific Coast one of them)
            kept = hide_unused_gates(far_start_as_checkpoint(sat, cl, START_GATE_NEAR), cl)
            assert gate_checkpoints(saturn_gates(kept, cl), len(cl)) == cps, plan.name          # the checkpoints do not move
            meshes = kept.meshes[GATE_GROUP]
            for p in kept.placements[GATE_GROUP]:
                if 0 <= p.mesh < len(meshes) and len(meshes[p.mesh].vertices) == 68:
                    q = [v for f in face_quads(meshes[p.mesh], p) for v in f.p]
                    c = (sum(v[0] for v in q) / len(q), sum(v[2] for v in q) / len(q))
                    k = min(range(len(cl)), key=lambda i: math.dist(cl[i], c))
                    assert k in cps, (plan.name, k, cps)
            starts = 0 if plan.name in FAR_START else 1                    # a far START gate has the C.P. banner (report 15)
            assert sum(1 for p in kept.placements[GATE_GROUP] if len(meshes[p.mesh].vertices) == 96) == starts, plan.name
        hidden[plan.name] = len(sat.placements[GATE_GROUP]) - len(kept.placements[GATE_GROUP])
    assert hidden == {"ALPINE": 0, "AMAZON FALLS": 0, "DIABLO CANYON": 0, "METROPOLIS": 0, "PACIFIC COAST": 1,
                      "SURFERS OVAL": 0, "SURFERS ROAD": 0}


def test_a_far_start_gate_shows_the_cp_banner(saturn_cue, romset_zip):
    """vr-complete, report 15 (the project owner, 2026-11-30: two START banners on Alpine and on Diablo Canyon, and the
    second one extends the time). Where the lap does not start at the Saturn's START/GOAL gate, that gate is a checkpoint
    and the host's START gantry stands at the line. `far_start_as_checkpoint` gives the gate a C.P. banner as wide as the
    START banner, at the same place. The checkpoints do not move, and the other courses do not change."""
    from vrtools.arcade.tencourse import COURSES, START_GATE_NEAR, load_saturn_course
    from vrtools.convert.gates import GATE_GROUP, far_start_as_checkpoint, lettered_quads, saturn_gates
    from vrtools.convert.geometry import placed
    from vrtools.convert.lap import centreline, order_slices
    from vrtools.convert.place import COURSE_OF_TEMPLATE, GRID_OF_COURSE, choose_placement, grid_pose
    from vrtools.convert.race import gate_checkpoints
    rs = RomSet.from_zip(romset_zip)
    changed = set()
    for plan in COURSES:
        sat = load_saturn_course(saturn_cue, plan.path); gc = COURSE_OF_TEMPLATE[plan.template]
        pl = choose_placement(sat, grid_pose(rs, gc), grid_point=GRID_OF_COURSE[gc][0], min_coverage=plan.min_coverage,
                              flag_start=plan.flag_start)
        with placed(pl.angle, pl.tx, pl.tz):
            cl = centreline(order_slices(sat, start_slice=pl.start_slice, direction=pl.direction, min_coverage=plan.min_coverage))
            got = far_start_as_checkpoint(sat, cl, START_GATE_NEAR)
            if got is sat:
                continue
            changed.add(plan.name)
            assert gate_checkpoints(saturn_gates(got, cl), len(cl)) == gate_checkpoints(saturn_gates(sat, cl), len(cl)), plan.name
        meshes, old = got.meshes[GATE_GROUP], sat.meshes[GATE_GROUP]
        counts = [len(meshes[p.mesh].vertices) for p in got.placements[GATE_GROUP] if 0 <= p.mesh < len(meshes)]
        assert 96 not in counts and counts.count(68) == 3, (plan.name, counts)
        start = next(old[p.mesh] for p in sat.placements[GATE_GROUP] if 0 <= p.mesh < len(old) and len(old[p.mesh].vertices) == 96)
        wide = meshes[len(old)]                                   # the one new mesh
        for f in (min, max):
            assert abs(f(v[0] for v in wide.vertices) - f(v[0] for v in start.vertices)) < 1e-6, plan.name
        assert sum(1 for p in got.placements[GATE_GROUP] if p.mesh == wide.index) == 1, plan.name
        lettered_quads(got)                                       # the stretched banner's lettering is found (else ConvertError)
    assert changed == {"ALPINE", "DIABLO CANYON", "PACIFIC COAST"}
