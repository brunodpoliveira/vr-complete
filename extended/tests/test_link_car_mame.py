"""Linked play, stage A3: CAR SELECT on linked cabinets (the stage plan docs/superpowers/plans/2026-12-02-linked-stage-A3-car.md).
CAR SELECT opens on every cabinet after its own weather lock, the last of the linked screens; each cabinet sends its car, the leader
settles it with the vote's rule (vote.py) and every cabinet races the settled car whatever it picked: its copy in polygon RAM before
the first frame that draws a car, its slot, driving and field cells, its clock's scale and its mark on the winner's record; a member
that never presses votes its cursor and the group waits for it no longer than CAR SELECT's one-cabinet time; WAITING FOR
CHALLENGERS comes on CAR SELECT's locked look, the instruction blanked under it; no car reaches the next game; a group not all ours
races the F-1. Every run that races also holds the frame limits on every cabinet (linked.frame_problems); the vote's, the draws' and
the line's runs also hold the select's limit on every cabinet (`_select_held`, fix round 1), the lock pass that copies a car
included; the result line names the settled car on the screen. Needs MAME, VR_ROMDIR and
VR_PS2_DISC (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1); linked tests run with VR_MAME_JOBS=4."""
import os
import shutil
from pathlib import Path

import pytest

from tests import linked
from tests.link_votes import CELLS, Cab, check_vote, node, sent
from tests.linked import Drive
from vrtools.arcade.link import screens, vote
from vrtools.mame import ring

DISC = os.environ.get("VR_PS2_DISC")
ALL = vote.FIELDS
VIDEO_PER_LOGIC = 2              # video frames a logic frame (A2's stage plan, section 5)
SLACK = 8                        # frames (A2's stage plan, section 5)
ISLAND = 3                       # a converted course (the PS2 pack's menu entry 3)
BIG_FOREST = 0                   # an original (menu entry 0, template 2)
COUPE = 3                        # cars.screen.NAMES' index
WFC_ROWS = (30, 47)              # layer 0's rows WAITING FOR CHALLENGERS changes (A2's stage plan, section 7)
RECORD_WORDS = 24                # the time record (cars.field.RECORD_WORDS)


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, required_ps2_disc, required_romset_zip
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()
    required_romset_zip()


@pytest.fixture(scope="module")
def std(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC)


@pytest.fixture(scope="module")
def nolink(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, link=False)


def _rs(folder):
    from vrtools.arcade.romset import RomSet
    return RomSet.from_zip(Path(folder) / "vr.zip", verify=False)


def _ok(runs):
    """The frame limits on every cabinet that raced (`rain` as raced)."""
    raced = [r for r in runs if r.raced is not None]
    assert raced and [linked.frame_problems(r, rain=bool(r.raced.weather)) for r in raced] == [[]] * len(raced)
    return runs


def group(set_dir, wd, cabs, seconds, **kw):
    return _ok(linked.run_group(set_dir, wd, cabs, seconds, **kw))


def _select_held(runs) -> dict:
    """Fix round 1 (the review's Important 1, the lead's ruling 1): test_link_dirwx_mame's select rule on every cabinet: every pass of
    mode 0x10 after the select's first (link_cab.lua's F lines, frames.txt) under DEADLINE_MS and none stale, CAR SELECT's opening
    included, and the lock pass among them: the first pass of the select whose next-mode byte reads 0x11 (hook A's `a_lock` runs on
    it: the pass whose display list carries the settled car's copy, the stage plan section 4). {cabinet: (the worst pass after the
    first, the lock pass's frame, its time), us}."""
    from vrtools.mame.framerate import DEADLINE_MS, parse_frame_log
    from vrtools.mame.runner import parse_stale_log
    out = {}
    for r in runs:
        f = _f_lines(r)
        passes = [x for x in parse_frame_log(r.wd / "frames.txt") if x.frame > r.link_frame and x.frame in f and f[x.frame][3] == "10"]
        stale = set(parse_stale_log(r.wd / "stale_list.txt"))
        late = [(x.frame, x.busy_us) for x in passes[1:] if x.busy_us >= DEADLINE_MS * 1000 or x.frame in stale]
        assert late == [], (r.wd.name, "passes of the select over the deadline or stale", late[:5])
        lock = [x for x in passes if f[x.frame][2] == "11"]
        assert lock and lock[0] in passes[1:], (r.wd.name, "no lock pass among the select's passes")
        out[r.wd.name] = (max(x.busy_us for x in passes[1:]), lock[0].frame, lock[0].busy_us)
    return out


def _f_lines(run):
    """link_cab.lua's F lines of the first game: frame -> the fields split."""
    out = {}
    for line in open(run.wd / "link.txt"):
        p = line.split()
        if p and p[0] == "F":
            out[int(p[1])] = p
    return out


# ---- the vote -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cars", [(3, 3), (1, 4), (3, 4, 4), (0, 3, 3, 0), (1, 2, 3, 4)])
def test_the_car_is_voted(std, tmp_path, cars, record_property):
    runs = group(std, tmp_path, [Cab(entry=ISLAND, car=c) for c in cars], 90)
    r = check_vote(runs, ALL)
    assert [s["car"] for s in sent(runs)] == list(cars), sent(runs)
    assert r.car in vote.leaders(list(cars))
    record_property("select_worst_lock_us", _select_held(runs))


def _bound_car(std, tmp_path_factory) -> int:
    """BOUND_CAR: the load after the link-up of the pair pressing everything (this session's run), + 2 x CAR SELECT's countdown
    (ScreenTune.timer, logic frames: the cars screen's own countdown, cars/screen.py) + SLACK."""
    from vrtools.arcade.weather.tune import ScreenTune
    both = linked.cached("car both", lambda: group(std, tmp_path_factory.mktemp("car_both"),
                                                     [Cab(entry=ISLAND, car=COUPE), Cab(entry=ISLAND, car=COUPE)], 150))
    base = max(x.frame_of("load") - x.link_frame for x in both)
    return base + VIDEO_PER_LOGIC * ScreenTune().timer + SLACK


def test_a_member_that_never_presses_on_car_select_votes_its_cursor(std, tmp_path, tmp_path_factory, record_property):
    """The second cabinet steers to the COUPE and never presses on CAR SELECT: CAR SELECT's countdown locks its cursor, which it
    sends (not a default: a tie of COUPE against a default would draw half the time); the group's load comes no later than BOUND_CAR."""
    press = (True, True, True, False)
    runs = group(std, tmp_path, [Cab(entry=ISLAND, car=COUPE), Cab(entry=ISLAND, car=COUPE, press=press)], 150)
    r = check_vote(runs, ALL)
    assert [s["car"] for s in sent(runs)] == [COUPE, COUPE] and r.car == COUPE
    assert runs[1].frame_of("lock:car") - runs[0].frame_of("lock:car") > VIDEO_PER_LOGIC * 100, "the second cabinet pressed"
    bound = _bound_car(std, tmp_path_factory)
    record_property("load_after_link", [x.frame_of("load") - x.link_frame for x in runs])
    record_property("bound", bound)
    assert max(x.frame_of("load") - x.link_frame for x in runs) <= bound


# ---- the settled car on every cabinet -------------------------------------------------------------------------------------------

def _scaled(words, clock: int) -> tuple[int, ...]:
    """cars.field's `_scale_r0` on each word: (w x the clock factor + 0x8000) >> 16, in 32 bits."""
    return tuple(((((w * clock) & 0xFFFFFFFF) + 0x8000) & 0xFFFFFFFF) >> 16 for w in words)


def car_fields(run) -> list[tuple[int, tuple[int, ...]]]:
    """(the car index, the 16 cars' model fields) at "green" and at every change after it (cars_log.lua's F lines,
    runner.parse_cars_log), to the run's end."""
    from vrtools.mame.runner import parse_cars_log
    green = run.frame_of("green")
    frames = parse_cars_log(run.wd / "cars.txt")
    before = [f for f in frames if f.frame <= green]
    assert before, (run.wd.name, "no cars line by the green")
    out = [(before[-1].index, before[-1].fields)]
    for f in frames:
        if f.frame > green and (f.index, f.fields) != out[-1]:
            out.append((f.index, f.fields))
    return out


def _as_player_zero(fields: tuple[int, ...], slot: int) -> tuple[int, ...]:
    """The 16 cars' model fields (4 words a car) with car `slot`'s and car 0's swapped: a linked cabinet drives car node - 1 (the
    stage plan, section 4), a one-cabinet game car 0."""
    rows = [fields[4 * k:4 * k + 4] for k in range(16)]
    rows[0], rows[slot] = rows[slot], rows[0]
    return tuple(w for row in rows for w in row)


def _polyram(run):
    """polyram_log.lua's uploads [(frame, address, words, sum)] and drawn sets [(frame, the polygon-RAM objects drawn)]."""
    ups, drawn = [], []
    for line in open(run.wd / "polyram.txt"):
        p = line.split()
        if p and p[0] == "U":
            ups.append((int(p[1]), int(p[2], 16), int(p[3]), p[4]))
        elif p and p[0] == "M":
            drawn.append((int(p[1]), frozenset() if p[2] == "-" else frozenset(int(x, 16) for x in p[2].split(","))))
    return ups, drawn


LOCK_PASS = 10                   # frames around "load" that hold the lock pass's and the load's uploads (measured: within 4)


def _lock_uploads(run):
    ups, _ = _polyram(run)
    load = run.frame_of("load")
    return [u for u in ups if load - LOCK_PASS <= u[0] <= load + LOCK_PASS]


def _drawn_after(run, lo: int) -> set[int]:
    _, drawn = _polyram(run)
    held = [s for f, s in drawn if f <= lo][-1:]
    return set().union(*(held + [s for f, s in drawn if f > lo]))


def _field_cab(**kw):
    from vrtools.arcade.cars import layout as cars_layout
    from vrtools.mame.runner import LUA_DIR, cars_env
    from tests.test_link_records_mame import LEVEL
    watch = ((cars_layout.CELLS, cars_layout.COPY_SIZE), (cars_layout.FIELD_RECORD, 4 * RECORD_WORDS), (LEVEL, 1))
    return Cab(watch=watch, env={**cars_env(Path("cars.txt"), ()), "VR_POLYRAM_LOG": "polyram.txt"},
               extra_lua=(LUA_DIR / "cars_log.lua", LUA_DIR / "polyram_log.lua"), **kw)


@pytest.mark.parametrize("entry_at,cars,settled", [(ISLAND, (3, 4, 4), 4), (ISLAND, (3, 0, 0), 0), (BIG_FOREST, (1, 3, 3), 3)],
                         ids=["classic", "f1", "original"])
def test_every_cabinet_draws_the_settled_car_whatever_it_picked(std, nolink, tmp_path, entry_at, cars, settled, record_property):
    """Three cabinets against a NO LINK run of the settled car on the same entry (Island, a converted course; Big Forest, an original,
    which races the arcade's linked table of computer-driven cars, the stage plan section 13): on every cabinet the race's car is the
    settled one. The cars' cells (slot, driving and field: COPY_SIZE from cars.layout.CELLS) at the green are the one-cabinet run's
    (the clock's factor among them: one scale on every cabinet of the group). The time record at the green: the set's one-cabinet
    record at the cabinet's own level (the linked level is the arcade's linked one, A1's ruling: not the one-cabinet run's) x the
    car's clock factor, which FIELD_RECORD holds (the same rule checked on the NO LINK run at its level); the F-1's: the record
    unscaled. car_fields: the index the settled car's on every line, and the model fields those of the NO LINK run with the
    cabinet's own car (node - 1) in car 0's place; with the F-1 settled, those of the arcade's own linked game (the --no-link build,
    three cabinets: its linked models). Polygon RAM: the lock pass's uploads (address, words, sum) are the NO LINK run's, the last of
    them before the first frame that draws from polygon RAM, the objects drawn the NO LINK run's, every CAR SELECT preview upload
    inside the settled car's copy, and no upload from the green on; with the F-1 settled, no upload from the lock pass on and nothing
    drawn from polygon RAM. Fix round 1: the group holds one level, one time record, one clock factor and one index (the record's
    mark) on every cabinet (the brief's stop rule); nothing is drawn from polygon RAM from the result screen's second frame (the
    settle + one logic frame: CAR SELECT's preview gone) until the frame after the lock pass's last upload; the select's limit on
    every cabinet (`_select_held`), the lock pass the one whose display list carries the copy."""
    from tests.test_link_records_mame import LEVEL, ONE_CABINET, _record
    from vrtools.arcade.cars import layout as cars_layout
    from vrtools.arcade.cars.field import F_CLOCK
    from vrtools.arcade.directory import decode_directory
    rs = _rs(std)
    entry = decode_directory(rs)[entry_at]
    (alone,) = group(std, tmp_path / "one", [_field_cab(entry=entry_at, car=settled, link_id=ring.NO_LINK)], 90)
    runs = group(std, tmp_path / "linked", [_field_cab(entry=entry_at, car=c) for c in cars], 90)
    r = check_vote(runs, ALL)
    assert r.car == settled and alone.raced.car == settled
    if not settled:
        arcade = linked.run_group(nolink, tmp_path / "arcade", [_field_cab(entry=entry_at, car=c) for c in cars], 90)
        assert {x.raced.car for x in arcade} == {0}
        models = {tuple(car_fields(x)) for x in arcade}
        assert len(models) == 1, "the arcade's linked cabinets' models differ"
    cells = alone.cell("green", cars_layout.CELLS, cars_layout.COPY_SIZE)

    def record_rule(x) -> tuple[int, ...]:
        words = _record(rs, entry, ONE_CABINET, x.cell("load", LEVEL))
        return _scaled(words, x.cell("green", cars_layout.FIELD + F_CLOCK, 4)) if settled else words
    assert alone.time_record() == record_rule(alone)
    ref = car_fields(alone)
    a_lock = sorted(u[1:] for u in _lock_uploads(alone))
    a_drawn = _drawn_after(alone, alone.frame_of("load") + 4)
    assert bool(a_lock) == bool(a_drawn) == bool(settled), (alone.wd.name, "the NO LINK run's copy")
    group_wide = {"level": {x.cell("load", LEVEL) for x in runs}, "time record": {x.time_record() for x in runs},
                  "clock factor": {x.cell("green", cars_layout.FIELD + F_CLOCK, 4) for x in runs},
                  "index (the mark)": {frozenset(i for i, f in car_fields(x)) for x in runs}}
    assert {k: len(v) for k, v in group_wide.items()} == dict.fromkeys(group_wide, 1), ("the group differs", group_wide)
    held = _select_held(runs)
    record_property("select_worst_lock_us", held)
    for x in runs:
        assert x.cell("green", cars_layout.CELLS, cars_layout.COPY_SIZE) == cells, (x.wd.name, "the cars' cells")
        assert x.time_record() == record_rule(x), (x.wd.name, "the time record", x.cell("load", LEVEL))
        if settled:
            raw = x.cell("green", cars_layout.FIELD_RECORD, 4 * RECORD_WORDS)
            assert tuple((raw >> (32 * k)) & 0xFFFFFFFF for k in range(RECORD_WORDS)) == x.time_record(), (x.wd.name, "FIELD_RECORD")
        got = car_fields(x)
        assert {i for i, f in got} == {settled}, (x.wd.name, "the index", {i for i, f in got})
        if settled:
            slot = node(x) - 1
            assert [(i, _as_player_zero(f, slot)) for i, f in got] == ref, (x.wd.name, "the model fields", slot)
        else:
            assert (tuple(got),) == tuple(models), (x.wd.name, "the F-1's models are not the arcade's linked game's")
        ups, drawn = _polyram(x)
        lock = _lock_uploads(x)
        assert sorted(u[1:] for u in lock) == a_lock, (x.wd.name, "the lock pass's uploads")
        load, green, result_screen = x.frame_of("load"), x.frame_of("green"), x.frame_of("settled") + VIDEO_PER_LOGIC
        on = [s for f, s in drawn if f <= result_screen][-1:]
        assert not (on and on[0]), (x.wd.name, "drawn from polygon RAM on the result screen", sorted(on[0]) if on else None)
        first = min((f for f, s in drawn if f > result_screen and s), default=None)
        assert [u for u in ups if u[0] >= green] == [], (x.wd.name, "a copy to polygon RAM during the race")
        if settled:
            assert held[x.wd.name][1] == min(u[0] for u in lock), (x.wd.name, "the copy not on the lock pass", held[x.wd.name])
            assert first is not None and first > max(u[0] for u in lock), (x.wd.name, "a car drawn before its copy", first)
            assert _drawn_after(x, load + 4) <= a_drawn, (x.wd.name, "objects the NO LINK run never drew")
            spans = [(a, a + n) for _, a, n, _ in lock]
            preview = [u for u in ups if x.frame_of("lock:weather") <= u[0] <= x.frame_of("settled")]
            assert all(any(a <= u[1] and u[1] + u[2] <= b for a, b in spans) for u in preview), (x.wd.name, "a preview outside the copy")
        else:
            assert lock == [] and first is None, (x.wd.name, "the F-1's race used polygon RAM")


# ---- the result line ------------------------------------------------------------------------------------------------------------

def _drawn_line(run) -> tuple[str, int]:
    """The result screen's line as the dump holds it (link_watch.lua's VR_LW_SCREEN: screen_tile.bin at the select's last frame end,
    the printers' or-word on its S line), read back in the game's 8 x 16 font as tests/test_link_course_mame.py's result-screen test
    reads it: a column holds a letter when its top cell (result.LINE_ROW) is ((result.LINE_COLOUR << 7) - 0x40 + 2 x the letter) |
    the or-word and the cell below it that + 1. (the letters' run, its first column)."""
    import struct
    from vrtools.arcade.dirscreen import tile_address
    from vrtools.arcade.link import result
    tile = (run.wd / "screen_tile.bin").read_bytes()
    orv = next(int(p[2], 16) for p in (line.split() for line in open(run.wd / "link_watch.txt")) if p and p[0] == "S") & 0xFFFF
    glyph = {(((result.LINE_COLOUR << 7) - 0x40 + 2 * c) | orv) & 0xFFFF: chr(c) for c in range(0x20, 0x60)}

    def cell(row, col):
        return struct.unpack_from("<H", tile, tile_address(0, row, col) - 0x700000)[0]
    cols = [glyph.get(cell(result.LINE_ROW, c)) if cell(result.LINE_ROW + 1, c) == (cell(result.LINE_ROW, c) + 1) & 0xFFFF else None
            for c in range(2 * result.LINE_CENTRE)]
    lit = [c for c, ch in enumerate(cols) if ch is not None and ch != " "]
    assert lit, (run.wd.name, "no letter on the line's rows")
    return "".join(ch or "?" for ch in cols[lit[0]:lit[-1] + 1]), lit[0]


@pytest.mark.parametrize("car", [1, 2, 3, 4])
def test_the_line_names_the_settled_car(std, tmp_path, car, record_property):
    """Fix round 1 (the review's Important 2): two cabinets that agree on `car` (cars.screen.NAMES' index); on each, the result
    screen's line as drawn (`_drawn_line`) is result.line_text of the settled entry's name, the direction, the weather and the car
    raced, from its first column result.LINE_CENTRE - len // 2, its last word NAMES[car] (the V60 loop that skips `car` names in the
    table "line words" runs); the select's limit held on both (`_select_held`)."""
    from tests.test_link_course_mame import d_of
    from vrtools.arcade.cars.screen import NAMES
    from vrtools.arcade.link import result
    runs = group(std, tmp_path, [Cab(entry=ISLAND, car=car, screen=True) for _ in range(2)], 60)
    r = check_vote(runs, ALL)
    assert r.car == car
    d = d_of(std)
    lines = {}
    for x in runs:
        assert x.raced.car == car, (x.wd.name, x.raced)
        want = result.line_text(d[r.entry].name, x.raced.direction, x.raced.weather, x.raced.car)
        assert want.split("   ")[-1] == NAMES[car], want
        lines[x.wd.name] = _drawn_line(x)
        assert lines[x.wd.name] == (want, result.LINE_CENTRE - len(want) // 2), (x.wd.name, "the line drawn", lines[x.wd.name], want)
    record_property("lines", lines)
    record_property("select_worst_lock_us", _select_held(runs))


# ---- CAR SELECT on each cabinet -------------------------------------------------------------------------------------------------

def test_car_select_is_the_last_screen(std, tmp_path, record_property):
    """Two cabinets (COUPE, CLASSIC): on each, the four screens' locks in SCREENS order, CAR SELECT open (DIR_PHASE CARS_PHASE, OPEN)
    between the weather lock and the car lock and showing only this cabinet's own cursor (no car past its pick), its own pick shown
    from the lock to the result. Sub-state 2 and P_DONE never before the car lock (A2's test holds the hold after it: SCREENS[-1]).
    WAITING FOR CHALLENGERS on the locked look (layer 0, rows WFC_ROWS, link_watch.lua; the stage plan, section 7): the game's
    drawing leaves the instruction's top row showing between its two halves, so the layer blanks CAR SELECT's instruction (its two
    rows of the 8 x 16 font) one logic pass before WFC's pass (the pass that sets the sub-state to 2), changing nothing else of the
    rows (fix round 1, the review's Minor 3: never on WFC's own pass, the timing that tore on leaders: the stage plan section 7);
    from WFC's pass to the result the rows do not change (no half-drawn WFC: a frame end inside its drawing would show as a second
    change) and no letter of the instruction is left."""
    from tests.test_link_dirwx_mame import _own
    from vrtools.arcade.cars.screen import CARS_PHASE, INSTRUCTION, INSTRUCTION_CELL, OPEN
    from vrtools.arcade.dirgfx import BLANK_TILE
    from vrtools.arcade.dirscreen import tile_address
    band = tile_address(0, WFC_ROWS[0], 0)
    size = tile_address(0, WFC_ROWS[1], 0) - band
    env = {"VR_LW_CELLS": ",".join(f"{a:x}:{n}" for a, n in CELLS + ((band, size),))}
    picks = (COUPE, 4)
    runs = group(std, tmp_path, [Cab(entry=ISLAND, car=c, env=env) for c in picks], 90)
    check_vote(runs, ALL)
    assert screens.SCREENS[-1] == "car"
    inst = {tile_address(0, INSTRUCTION_CELL[0] + y, INSTRUCTION_CELL[1] + i) - band: INSTRUCTION[i] for y in (0, 1)
            for i in range(len(INSTRUCTION))}
    blank = BLANK_TILE.to_bytes(2, "little")
    gaps = []
    for x, car in zip(runs, picks):
        locks = [x.frame_of(f"lock:{s}") for s in screens.SCREENS]
        assert locks == sorted(locks), (x.wd.name, locks)
        f = _f_lines(x)
        phase = {k: (int(p[14], 16), int(p[17], 16), int(p[18], 16)) for k, p in f.items()}
        opened = [k for k, (ph, st, sh) in phase.items() if ph == CARS_PHASE and st == OPEN]
        assert opened and locks[2] < min(opened) and max(opened) < locks[3], (x.wd.name, "CAR SELECT open", opened[:1], locks)
        assert {sh for k, (ph, st, sh) in phase.items() if k in opened} <= set(range(car + 1)), (x.wd.name, "a car past its pick")
        settled = x.frame_of("settled")
        assert {phase[k][2] for k in phase if locks[3] <= k < settled} == {car}, (x.wd.name, "the locked look's car")
        select = min(k for k, p in f.items() if k > x.frame_of("coin") and p[3] == "10")
        own = [(k, s, d) for k, s, d in _own(x) if k >= select]
        assert [(k, s, d) for k, s, d in own if k < locks[3] and (s >= 2 or d)] == [], (x.wd.name, "locked before the car lock")
        pas = min(next(k for k, s, d in own if s >= 2), next(k for k, s, d in own if d))
        tiles = [(int(p[1]), bytes.fromhex(p[3])) for p in (line.split() for line in open(x.wd / "link_watch.txt"))
                 if len(p) == 4 and p[0] == "C" and int(p[2], 16) == band]

        def at(k):
            return [t for fr, t in tiles if fr <= k][-1]
        whole = at(locks[3])
        letters = {i: whole[i:i + 2] for i, ch in inst.items() if ch != " "}
        assert all(v != blank for v in letters.values()), (x.wd.name, "the instruction not whole at the lock")
        changed = [fr for fr, t in tiles if locks[3] < fr < settled and any(t[i:i + 2] != v for i, v in letters.items())]
        assert changed, (x.wd.name, "the instruction never left")
        blanked = changed[0]
        assert pas - 2 * VIDEO_PER_LOGIC <= blanked < pas, (x.wd.name, "the instruction left", blanked, "WFC's pass", pas)
        t, before = at(blanked), at(blanked - 1)
        assert all(t[i:i + 2] == blank for i in inst), (x.wd.name, "the instruction not blank", blanked)
        assert all(t[i:i + 2] == before[i:i + 2] for i in range(0, size, 2) if i not in inst), (x.wd.name, "more than the "
                                                                                                "instruction changed", blanked)
        assert [fr for fr, t in tiles if blanked < fr < pas] == [], (x.wd.name, "a change between the blank and WFC's pass")
        final = at(pas)
        assert final != at(pas - 1), (x.wd.name, "nothing drawn at WFC's pass")
        assert [fr for fr, t in tiles if pas < fr < settled] == [], (x.wd.name, "the rows changed after WFC's pass (half-drawn?)")
        left = [i for i, v in letters.items() if final[i:i + 2] == v]
        assert left == [], (x.wd.name, "a letter of the instruction left under WAITING FOR CHALLENGERS", left[:4])
        gaps.append((blanked - locks[3], pas - locks[3]))
    record_property("blank_and_wfc_after_car_lock", gaps)


# ---- the record -----------------------------------------------------------------------------------------------------------------

def _new_entry(run):
    """The winner's entry in Island's table (ranking.NEW_TABLES[ISLAND - 3]) of its battery RAM after the race: the one whose two
    time words (+4, +0x10) are the race's time (race_end.lua's T line)."""
    import struct
    from vrtools.arcade.ranking import NEW_TABLES
    times = [int(p[2]) for p in (line.split() for line in open(run.wd / "end.txt")) if p and p[0] == "T"]
    assert len(times) == 1, (run.wd.name, "the race did not end once", times)
    battery = (run.wd / "nvram" / "vr" / "nvram").read_bytes()
    at = NEW_TABLES[ISLAND - 3] - 0x400000
    rows = [battery[at + 24 * k:at + 24 * k + 24] for k in range(24)]
    mine = [e for e in rows if struct.unpack_from("<I", e, 4)[0] == times[0] and struct.unpack_from("<I", e, 0x10)[0] == times[0]]
    assert len(mine) == 1, (run.wd.name, "the race's time in Island's table", len(mine))
    return mine[0], rows


def _index_at_end(run) -> int:
    """The car index (link_cab.lua's F line) at the cabinet's race end (its "end" event): the index hook A's `a_mark` writes."""
    f = _f_lines(run)
    return int(f[max(k for k in f if k <= run.frame_of("end"))][12])


def test_a_linked_record_carries_the_settled_cars_mark(std, tmp_path):
    """Three cabinets, the COUPE by majority, the winner (cabinet 0, one lap) picked the F-1 70'S: its record's entry carries the
    COUPE (records.car_of), no other entry of the table a car; the losers write nothing. With the F-1 settled (cabinet 0 picked the
    COUPE, the others the F-1), the winner's entry's byte +0xe is the one a one-cabinet F-1 record writes (a NO LINK run, one lap).
    Fix round 1 (the brief's stop rule): the index the mark is written from is the settled car's on every cabinet at its race's end."""
    from vrtools.arcade.cars import records
    runs = group(std, tmp_path / "coupe", [Cab(entry=ISLAND, car=1), Cab(entry=ISLAND, car=COUPE), Cab(entry=ISLAND, car=COUPE)], 300,
                 drive=Drive(one_lap=True, winner=0))
    assert check_vote(runs, ALL).car == COUPE
    assert [_index_at_end(x) for x in runs] == [COUPE] * len(runs), "the mark's car differs between the cabinets"
    mine, rows = _new_entry(runs[0])
    assert records.car_of(mine) == COUPE, mine.hex()
    assert [records.car_of(e) for e in rows].count(COUPE) == 1 and {records.car_of(e) for e in rows} <= {0, COUPE}
    assert runs[1].table_writes() == runs[2].table_writes() == []
    f1 = group(std, tmp_path / "f1", [Cab(entry=ISLAND, car=COUPE), Cab(entry=ISLAND, car=0), Cab(entry=ISLAND, car=0)], 300,
               drive=Drive(one_lap=True, winner=0))
    assert check_vote(f1, ALL).car == 0
    assert [_index_at_end(x) for x in f1] == [0] * len(f1), "the mark's car differs between the cabinets"
    (alone,) = group(std, tmp_path / "alone", [Cab(entry=ISLAND, car=0, link_id=ring.NO_LINK)], 300, drive=Drive(one_lap=True))
    linked_f1, _ = _new_entry(f1[0])
    alone_f1, _ = _new_entry(alone)
    assert linked_f1[0xE] == alone_f1[0xE] and records.car_of(linked_f1) == 0, (linked_f1.hex(), alone_f1.hex())


# ---- the next game, a group not all ours ----------------------------------------------------------------------------------------

def _game_objects_only(run, lo: int, what: str) -> None:
    """Fix round 1 (the review's Minor 5, the brief's "the game's own objects in every slot"): from frame `lo` to the run's end
    nothing is uploaded to polygon RAM and nothing drawn from it (polyram_log.lua): every object drawn is the game's own."""
    ups, drawn = _polyram(run)
    on = [s for f, s in drawn if f <= lo][-1:]
    assert [u[:3] for u in ups if u[0] >= lo][:3] == [], (run.wd.name, what, "an upload to polygon RAM")
    assert sorted(f for f, s in drawn if f > lo and s)[:3] == [] and not (on and on[0]), (run.wd.name, what, "drawn from polygon RAM")


def test_no_car_reaches_the_next_game(std, tmp_path):
    """After a linked COUPE race a second linked game whose players steer nothing races the F-1; in the attract between them (the
    last frame before the second game's coin) the car index reads 0 on every cabinet. Fix round 1: from the attract on (the attract,
    the second game's screens and its race) every object drawn is the game's own: nothing uploaded to polygon RAM, nothing drawn
    from it (`_game_objects_only`)."""
    cabs = [_field_cab(entry=ISLAND, car=COUPE, again=Cab(entry=ISLAND)) for _ in range(2)]
    runs = group(std, tmp_path, cabs, 240, drive=Drive(one_lap=True, winner=0))
    assert check_vote(runs, ALL).car == COUPE
    for x in runs:
        assert x.second is not None and x.second.raced is not None, (x.wd.name, "no second game")
        assert x.second.raced.car == 0, (x.wd.name, x.second.raced)
        at = x.second.frame_of("coin")
        assert x.frame_of("attract") < at, x.wd.name
        f = _f_lines(x)
        assert int(f[max(k for k in f if k < at)][12]) == 0, (x.wd.name, "the car index in the attract")
        _game_objects_only(x, x.frame_of("attract"), "from the attract on")


def test_a_group_that_is_not_all_ours_races_the_f1(std, nolink, tmp_path):
    """A std cabinet that picked the COUPE beside a --no-link one: it races the F-1 (the arcade's own linked game). Fix round 1: from
    the result screen's second frame (CAR SELECT's preview gone) to the run's end every object it draws is the game's own
    (`_game_objects_only`)."""
    ours, them = runs = linked.run_group(std, tmp_path, [_field_cab(entry=ISLAND, car=COUPE), linked.Cab(entry=ISLAND, rom_dir=nolink)],
                                         90)
    _ok(runs)
    assert ours.raced.car == 0 and them.raced.car == 0, (ours.raced, them.raced)
    assert ours.raced.laps == linked.ARCADE_LAPS
    _game_objects_only(ours, ours.frame_of("settled") + VIDEO_PER_LOGIC, "from the result screen on")
