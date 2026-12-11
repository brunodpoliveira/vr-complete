"""Linked play, stage A3: CAR SELECT on linked cabinets (the stage plan docs/superpowers/plans/2026-12-02-linked-stage-A3-car.md).
CAR SELECT opens on every cabinet after its own weather lock, the last of the linked screens; each cabinet sends its car, the leader
settles it with the vote's rule (vote.py) and every cabinet races the settled car whatever it picked: its copy in polygon RAM before
the first frame that draws a car, its slot, driving and field cells, its clock's scale and its mark on the winner's record; a member
that never presses votes its cursor and the group waits for it no longer than CAR SELECT's one-cabinet time; WAITING FOR
CHALLENGERS comes on CAR SELECT's locked look, the instruction blanked under it; no car reaches the next game; a group not all ours
races the F-1. Linked car colours (docs/superpowers/plans/2026-12-06-linked-car-colours.md, task 3): every human drawn on every
cabinet with the car's player model in its cabinet's CAR COLOR, the computer cars in their liveries; one-cabinet races and the
F-1 as before. Every run that races also holds the frame limits on every cabinet (linked.frame_problems); the vote's, the draws' and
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
MOUNTAIN = 4                     # a converted course (the PS2 pack's menu entry 4)
ENTITY0, ENTITY_STRIDE, ENTITIES = 0x400D00, 0x280, 16   # the sixteen cars' entities (cars.install's)
CAR_NUMBER = 4                   # an entity's car number (a linked cabinet drives car node - 1, the stage plan section 4)
CAR_COLOR = 0x40DC80 + ring.CAR_COLOR_CELL      # the game's settings copy's CAR COLOR (dirscreen.LINKED is its cell 0x0C)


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


def _field_cab(watch=(), env=None, extra_lua=(), **kw):
    """A cabinet logging the cars (cars_log.lua, polyram_log.lua) and watching the cars' cells, the time record, the level, its CAR
    COLOR and the sixteen entities' car numbers; `watch`, `env`, `extra_lua` added to those."""
    from vrtools.arcade.cars import layout as cars_layout
    from vrtools.mame.runner import LUA_DIR, cars_env
    from tests.test_link_records_mame import LEVEL
    watch = ((cars_layout.CELLS, cars_layout.COPY_SIZE), (cars_layout.FIELD_RECORD, 4 * RECORD_WORDS), (LEVEL, 1), (CAR_COLOR, 1),
             *((ENTITY0 + ENTITY_STRIDE * e + CAR_NUMBER, 1) for e in range(ENTITIES)), *watch)
    return Cab(watch=watch, env={**cars_env(Path("cars.txt"), ()), "VR_POLYRAM_LOG": "polyram.txt", **(env or {})},
               extra_lua=(LUA_DIR / "cars_log.lua", LUA_DIR / "polyram_log.lua", *extra_lua), **kw)


@pytest.fixture(scope="module")
def human(std, tmp_path_factory):
    return human_rows(std, tmp_path_factory)


def human_rows(std, tmp_path_factory):
    """({car index: its eight human rows, CAR COLOR c's four model fields (+0xAC, +0x18, +0xA2, +0xA8) at c}, the game's eight
    colour-body records): where the cars install lays them out (`install._install` on the session's pack 2 without the cars, as
    tests/test_cars_cockpit_mame.py reads its records), read from `std`, which holds the same bytes there (the `human` fixture's;
    tests/test_link_gates.py's four-cabinet colour rule reads them too)."""
    import struct
    from tests.pack_sets import arcade_cars, built
    from tests.reference_sets import required_romset_zip
    from vrtools.arcade.cars import install
    from vrtools.arcade.romset import V60_PROGRAM, RomSet
    nocars = RomSet.from_zip(built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, cars=False) / "vr.zip", verify=False)
    out, inst = install._install(nocars, arcade_cars(DISC), None)
    rs = _rs(std)
    at = lambda a, n: (rs.program[a - V60_PROGRAM:a - V60_PROGRAM + n], out.program[a - V60_PROGRAM:a - V60_PROGRAM + n])
    rows = {}
    for k, a in inst.human.items():
        got, laid = at(a, 16 * install.COLOURS)
        assert got == laid, (k, "the set's human rows are not where the install lays them")
        rows[k] = tuple(struct.unpack_from("<4I", got, 16 * c) for c in range(install.COLOURS))
    got, laid = at(inst.human_table, 4 * install.COLOURS)
    assert got == laid
    table = struct.unpack("<8I", got)
    assert table == install.human_bodies(nocars)
    return rows, table


def _humans(runs) -> dict[str, dict[int, int]]:
    """{cabinet: {entity: CAR COLOR}}: on each linked cabinet of `runs`, the entities whose car number at the green names a cabinet
    of the group (car number node - 1), each with that cabinet's CAR COLOR (its settings copy's cell at the green). AssertionError
    unless each cabinet's own car is its entity 0 and every cabinet holds every human."""
    colour = {node(x) - 1: x.cell("green", CAR_COLOR) for x in runs}
    out = {}
    for x in runs:
        cars = {e: x.cell("green", ENTITY0 + ENTITY_STRIDE * e + CAR_NUMBER) for e in range(ENTITIES)}
        assert cars[0] == node(x) - 1, (x.wd.name, "the own car is not entity 0", cars)
        out[x.wd.name] = {e: colour[j] for e, j in cars.items() if j in colour}
        assert sorted(cars[e] for e in out[x.wd.name]) == sorted(colour), (x.wd.name, "humans", cars)
    return out


def _rows(fields, entities) -> tuple:
    return tuple(tuple(fields[4 * e:4 * e + 4]) for e in entities)


def _check_models(x, got, ref, humans: dict[int, int], rows) -> None:
    """car_fields `got` of cabinet `x`: on every line each human entity (`humans`: entity -> CAR COLOR) holds its colour's human row
    (`rows`: the car's), and the computer cars' rows change as `ref`'s (a NO LINK run's car_fields of the same car and entry) do."""
    others = [e for e in range(ENTITIES) if e not in humans]
    for i, f in got:
        assert {e: _rows(f, (e,))[0] for e in humans} == {e: rows[c] for e, c in humans.items()}, (x.wd.name, "a human's row", humans)

    def seq(lines):
        out = []
        for i, f in lines:
            if not out or out[-1] != (i, _rows(f, others)):
                out.append((i, _rows(f, others)))
        return out
    assert seq(got) == seq(ref), (x.wd.name, "the computer cars' rows")


@pytest.mark.parametrize("entry_at,cars,settled", [(ISLAND, (3, 4, 4), 4), (ISLAND, (3, 0, 0), 0), (BIG_FOREST, (1, 3, 3), 3)],
                         ids=["classic", "f1", "original"])
def test_every_cabinet_draws_the_settled_car_whatever_it_picked(std, nolink, human, tmp_path, entry_at, cars, settled,
                                                                  record_property):
    """Three cabinets against a NO LINK run of the settled car on the same entry (Island, a converted course; Big Forest, an original,
    which races the arcade's linked table of computer-driven cars, the stage plan section 13): on every cabinet the race's car is the
    settled one. The cars' cells (slot, driving and field: COPY_SIZE from cars.layout.CELLS) at the green are the one-cabinet run's
    (the clock's factor among them: one scale on every cabinet of the group). The time record at the green: the set's one-cabinet
    record at the cabinet's own level (the linked level is the arcade's linked one, A1's ruling: not the one-cabinet run's) x the
    car's clock factor, which FIELD_RECORD holds (the same rule checked on the NO LINK run at its level); the F-1's: the record
    unscaled. car_fields: the index the settled car's on every line, and the model fields (linked car colours, task 3): each human's
    (`_humans`) the car's human row of its cabinet's CAR COLOR, the computer cars' those of the NO LINK run (`_check_models`); with the
    F-1 settled, those of the arcade's own linked game (the --no-link build, three cabinets: its linked models). Polygon RAM: the lock pass's uploads (address, words, sum) are the NO LINK run's, the last of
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
    humans = _humans(runs)
    for x in runs:
        assert x.cell("green", cars_layout.CELLS, cars_layout.COPY_SIZE) == cells, (x.wd.name, "the cars' cells")
        assert x.time_record() == record_rule(x), (x.wd.name, "the time record", x.cell("load", LEVEL))
        if settled:
            raw = x.cell("green", cars_layout.FIELD_RECORD, 4 * RECORD_WORDS)
            assert tuple((raw >> (32 * k)) & 0xFFFFFFFF for k in range(RECORD_WORDS)) == x.time_record(), (x.wd.name, "FIELD_RECORD")
        got = car_fields(x)
        assert {i for i, f in got} == {settled}, (x.wd.name, "the index", {i for i, f in got})
        if settled:
            _check_models(x, got, ref, humans[x.wd.name], human[0][settled])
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


# ---- each human in its colour (linked car colours, task 3) ---------------------------------------------------------------------

MODEL_WORDS = (0x18, 0xA8, 0xAC)  # the human's model fields the write log covers (+0xA2 is not word-aligned: car_fields covers it)
VIEW_DELAY = 400                  # frames from the race mode's first frame to the cockpit view's press (view_press.lua): after the green
VIEW_SETTLE = 16                  # frames after the press within which the camera's mode must change (the press is held 8)
POSITION = 0x1C                   # the write log's 8 bytes there hold the car's x (+0x1E, two halfwords)
CONTACT_PUSH = (0xFEBAEF, 0xFEBB15)  # the game's car-to-car contact routine's writes of the two cars' x (R19's, R22's) [V] below


def _alone(std, tmp_path_factory, colour: int):
    """The NO LINK COUPE race on Mountain at CAR COLOR `colour`, once a session."""
    return linked.cached(f"colour alone {colour}", lambda: group(
        std, tmp_path_factory.mktemp(f"colour_alone_{colour}"),
        [_field_cab(entry=MOUNTAIN, car=COUPE, link_id=ring.NO_LINK, settings={ring.CAR_COLOR_CELL: colour})], 90)[0])


def _words_written(x) -> list[tuple[int, int, int, int]]:
    """(frame, pc, address, value) of each 32-bit write the W lines log (link_cab.lua: one line a halfword, the low half first):
    AssertionError naming a half written alone."""
    out, pend = [], None
    for fr, pc, a, d, m in linked.writes_of(x):
        if (a - ENTITY0) % ENTITY_STRIDE not in {o + h for o in MODEL_WORDS for h in (0, 2)}:
            continue                                    # (the position taps: `_contacts`)
        if pend is not None and (fr, pc, a) == (pend[0], pend[1], pend[2] + 2):
            out.append((fr, pc, pend[2], pend[3] | d << 16))
            pend = None
            continue
        assert pend is None and (a - ENTITY0) % ENTITY_STRIDE in MODEL_WORDS, (x.wd.name, "a half written alone", pend, (fr, pc, a, d))
        pend = (fr, pc, a, d)
    assert pend is None, (x.wd.name, "a half written alone", pend)
    return out


def _contacts(x, humans, after: int) -> list[tuple[int, int, int]]:
    """(frame, pc, entity) of each push of a human's x (`humans`' entities) by the game's car-to-car contact routine (CONTACT_PUSH)
    from frame `after` on, in cabinet `x`'s position taps."""
    return [(fr, pc, (a - ENTITY0) // ENTITY_STRIDE) for fr, pc, a, d, m in linked.writes_of(x)
            if fr >= after and pc in CONTACT_PUSH and (a - ENTITY0) % ENTITY_STRIDE == POSITION + 2
            and (a - ENTITY0) // ENTITY_STRIDE in humans]


def _view_changed(run) -> tuple[int, int, int]:
    """view_press.lua's log of `run`: (the press's frame, the camera mode before it, the mode it changed to within VIEW_SETTLE
    frames); AssertionError unless one press was logged and the camera's mode changed after it."""
    lines = [p for p in (line.split() for line in open(run.wd / "view.txt")) if p and p[0] in ("V", "A")]
    (press,) = [int(p[1]) for p in lines if p[0] == "V"]
    modes = [(int(p[1]), int(p[2], 16)) for p in lines if p[0] == "A"]
    before = [m for f, m in modes if f <= press][-1:]
    changed = [m for f, m in modes if press < f <= press + VIEW_SETTLE]
    assert before and changed and changed[0] != before[0], (run.wd.name, "the press changed no camera mode", press, modes[-6:])
    return press, before[0], changed[0]


@pytest.mark.parametrize("n", [2, 4])
def test_each_human_is_drawn_in_its_cabinets_colour(std, human, tmp_path, tmp_path_factory, n, record_property):
    """n cabinets, the COUPE on Mountain, cabinet k at CAR COLOR (k * 3) % 8 (0, 3, 6, 1): from the green, on every cabinet, each
    human entity's +0xAC/+0x18/+0xA2/+0xA8 are the COUPE's human row of that human's colour (its own entity's and, by the link copy,
    the others'); the computer cars' are the NO LINK run's; every write to a human's +0x18/+0xA8/+0xAC after the green is one of its
    colour's records. Through a contact and a view change: every cabinet drives road line 0 (Drive(lines=...)) and the group must
    log at least one push of a human's x by the game's car-to-car contact routine after the green (`_contacts`; [V] task 3 fix round
    1's probes, out/p103colour/t3/probe: on Mountain with every cabinet on line 0, each cabinet of each 2-cabinet group logged one
    push of its own car at 0xfebaef, frames 2134-2563, 300-750 after the green; in a 4-cabinet group two cabinets logged the
    routine's spin timer and smoke writes on a human, 0xfebbc4 / 0xfebbee, three and two times; this test's own runs logged two
    humans pushed apart in one frame, 0xfebaef on the own car and 0xfebb15 on another human, on every cabinet of both groups); the last cabinet presses the cockpit
    view after the green (VIEW_DELAY) and its camera's mode must change (`_view_changed`). The 90-s runs end long before the race's
    end and see no repair: a pit stop is `test_a_linked_pit_stop_keeps_the_cars_colour`'s."""
    from vrtools.mame.runner import LUA_DIR
    rows, _ = human
    colours = [(k * 3) % 8 for k in range(n)]
    alone = _alone(std, tmp_path_factory, 0)
    writes = tuple((ENTITY0 + ENTITY_STRIDE * e + o, 4) for e in range(n) for o in MODEL_WORDS) + \
        tuple((ENTITY0 + ENTITY_STRIDE * e + POSITION, 8) for e in range(n))
    view = dict(env={"VR_VIEW_PRESS": f"VR1 (Red):{VIEW_DELAY}", "VR_VIEW_LOG": "view.txt"}, extra_lua=(LUA_DIR / "view_press.lua",))
    cabs = [_field_cab(entry=MOUNTAIN, car=COUPE, settings={ring.CAR_COLOR_CELL: c}, writes=writes, **(view if k == n - 1 else {}))
            for k, c in enumerate(colours)]
    runs = group(std, tmp_path, cabs, 90, drive=Drive(lines=(0,) * n))
    assert check_vote(runs, ALL).car == COUPE and alone.raced.car == COUPE
    assert [x.cell("green", CAR_COLOR) for x in runs] == colours
    view_change = _view_changed(runs[-1])
    assert view_change[0] > runs[-1].frame_of("green"), (view_change, runs[-1].frame_of("green"))
    record_property("view_change", view_change)
    humans = _humans(runs)
    ref = car_fields(alone)
    counts, contacts = {}, {}
    for x in runs:
        mine = humans[x.wd.name]
        assert sorted(mine) == list(range(n)), (x.wd.name, mine)
        _check_models(x, car_fields(x), ref, mine, rows[COUPE])
        green = x.frame_of("green")
        after = [w for w in _words_written(x) if w[0] >= green]
        wrong = [(fr, hex(pc), (a - ENTITY0) // ENTITY_STRIDE, hex((a - ENTITY0) % ENTITY_STRIDE), hex(v)) for fr, pc, a, v in after
                 if v not in rows[COUPE][mine[(a - ENTITY0) // ENTITY_STRIDE]]]
        assert wrong == [], (x.wd.name, "a human's model field written another record after the green", len(wrong), wrong[:5])
        counts[x.wd.name] = len(after)
        contacts[x.wd.name] = [(fr, hex(pc), e) for fr, pc, e in _contacts(x, mine, green)]
    record_property("writes_after_green", counts)
    record_property("contacts", contacts)
    assert all(counts.values()), counts
    assert any(contacts.values()), ("no human car touched another after the green", contacts)


# ---- a pit stop in a linked race (linked car colours, the final review's fix wave) -------------------------------------------

PIT_COLOURS = (1, 6)              # cabinet 0 blue, cabinet 1 (the one that stops) light blue: no human in colour 0, whose records
                                  # are the ones the damage and repair cells hold (cars.install.cell_block)
PIT_SECONDS = 150                 # the stop's trigger about 3 800 frames after the green, its release about 700 after it ([V] below)
RACE_MODE, LINKED_PLAYERS = 0x501105, 0x40D826    # the game's copy of RACE MODE (link.settle.RACE_MODE); the linked players'
                                  # count: the race start grants +0x1bf stops 5 when RACE MODE is GRANDPRIX, else none when this is 2
                                  # or more (0xfe8bd8..0xfe8c03, the `pitstops` routine keeps that rule) [R], [V] below
OWN_BODY_DRAW = 0xFF0D83          # the return address of the own car's chase-view body draw (`jsr FF84A2` at 0xff0d7d), after the
                                  # pit's swap to the damaged bodies (0xff0d4d..0xff0d72: +0x191 != 0 and +0 bit 4 or 3) [R]
REPAIR_WRITES = (0xFF6394, 0xFF6496)  # the crew's writes of the damage-body cell 0 into the player's +0x18 (crew steps 17-18,
                                      # 22-23) [R]
LOAD_PASS_DRAW = 1                # frames after "load": the load's last pass draws the own car once with the game's record before
                                  # hook A's a_load writes the model fields in that pass ([V] this test's runs and
                                  # out/p103colour/pit/runs/gp2: that D line and a_load's write both at load + 1, about 260 frames
                                  # before the green); the colour record from the next pass on


def _island_pit_path(rs):
    """Island's normal pit path (tests/test_pack_gates.py's gate c: line 6 with the conversion's lane spliced in,
    `pitpaths.normal_pit_path`), the lane read from the disc as the build reads it; the set's pit quad checked against it."""
    from tests.reference_sets import required_romset_zip
    from vrtools.arcade import tencourse as T
    from vrtools.arcade.course import course_entry_at, road_lines
    from vrtools.arcade.directory import decode_directory
    from vrtools.arcade.pack import ISLAND as ISLAND_PLAN
    from vrtools.arcade.romset import RomSet
    from vrtools.convert import ps2course as PC
    from vrtools.mame.pitpaths import normal_pit_path
    from vrtools.ps2.course import load_from_disc
    from vrtools.ps2.disc import Ps2Disc
    e = decode_directory(rs)[ISLAND]
    conv = PC.convert(load_from_disc(Ps2Disc(DISC), ISLAND_PLAN.index),
                      PC.Frame.for_host(RomSet.from_zip(required_romset_zip()), T.HOST_OF_BANK[ISLAND_PLAN.bank]), pit=True)
    assert e.name == "ISLAND" and e.pit_quad == conv.pit_quad, (e.name, e.pit_quad, conv.pit_quad)
    line6 = [(p.x, p.z) for p in road_lines(rs, course_entry_at(rs, e.bank, window_base=e.header_base))[6]]
    return normal_pit_path(line6, conv.pit.line), e.pit_quad


def _draws(run, after: int) -> list[tuple[int, int, int]]:
    """(frame, caller, record) of cars_log.lua's D lines from frame `after` on (each caller and record once a game: the set is
    emptied at the lock pass, so every pair drawn from the load on is listed at its first draw)."""
    return [(int(p[1]), int(p[2], 16), int(p[3], 16)) for p in (line.split() for line in open(run.wd / "cars.txt"))
            if len(p) == 5 and p[0] == "D" and int(p[1]) >= after]


def test_a_linked_pit_stop_keeps_the_cars_colour(std, human, tmp_path, record_property):
    """Pascal: "Car dont change color half way through a race". Two cabinets, the COUPE on Island (a pit lane), RACE MODE GRANDPRIX
    (the only linked race with pit stops: [V] out/p103colour/pit/runs, a linked NORMAL race grants none, +0x1bf 0 on every cabinet
    with LINKED_PLAYERS 2 and 4, the car driven over the pit pair; GRANDPRIX grants 5), CAR COLOR PIT_COLOURS; cabinet 1 drives
    Island's pit path and must stop: the pit handler runs after the green, the car parks at the box with the crew out (pit_log.lua),
    and the race goes on after the release. The stop is work state 1: in a linked race the damage flags +0x1ab are cleared
    (0xfeb8f3) or never set (0xfec0ae), so the trigger (0xff222f) picks state 1, whose crew never runs the steps that write the
    damage-body cell 0 into +0x18 (REPAIR_WRITES) or set +0 bit 4 or 3 (the chase view's swap to the damaged bodies) [R]. Then, on
    both cabinets from the green to the run's end: each human's +0xAC/+0x18/+0xA2/+0xA8 its colour's human row on every car_fields
    line, every write to a human's +0x18/+0xA8/+0xAC one of its colour's records and none by REPAIR_WRITES; from the load on no
    object drawn is one of the colour-0 records the damage and repair cells hold (C_DAMAGED, C_DAMAGE_BODIES, C_COCKPIT_DAMAGED at
    the green), and the own car's chase-view body (OWN_BODY_DRAW) is drawn, only in its colour's body record, from the pass after the
    load's (LOAD_PASS_DRAW)."""
    from vrtools.arcade.cars import layout as cars_layout
    from vrtools.mame.runner import PARK_FLAG, PIT_HANDLER, PLAYER_HANDLER, parse_pit_log
    rows, _ = human
    path, quad = _island_pit_path(_rs(std))
    n = len(PIT_COLOURS)
    writes = tuple((ENTITY0 + ENTITY_STRIDE * e + o, 4) for e in range(n) for o in MODEL_WORDS)
    cabs = [_field_cab(entry=ISLAND, car=COUPE, settings={ring.CAR_COLOR_CELL: c, ring.RACE_MODE_CELL: 1}, writes=writes,
                       watch=((RACE_MODE, 1), (LINKED_PLAYERS, 1)), env={"VR_PIT_LOG": "pit.txt"})
            for c in PIT_COLOURS]
    runs = group(std, tmp_path, cabs, PIT_SECONDS, drive=Drive(lines=(0, {ISLAND: path})))
    r = check_vote(runs, ALL)
    assert (r.entry, r.car) == (ISLAND, COUPE)
    assert [x.cell("green", CAR_COLOR) for x in runs] == list(PIT_COLOURS)
    assert [(x.cell("green", RACE_MODE), x.cell("green", LINKED_PLAYERS)) for x in runs] == [(1, n)] * n, "a linked GRANDPRIX race"
    pitter = runs[1]
    green = pitter.frame_of("green")
    log = [f for f in parse_pit_log(pitter.wd / "pit.txt") if f.frame >= green]
    stop = [f for f in log if f.handler == PIT_HANDLER]
    assert stop, ("the car never stopped: the crew never ran", sorted({f.stops for f in log}))
    parked = [f for f in stop if f.flags & PARK_FLAG and f.crew]
    assert parked, ("the car never parked at the box with the crew out", stop[0], stop[-1])
    released = [f for f in log if f.frame > stop[-1].frame and f.handler == PLAYER_HANDLER]
    assert released and log[-1].frame - stop[-1].frame >= 300, ("no race after the release", stop[-1].frame, log[-1].frame)
    work = stop[0].state
    record_property("stop", {"trigger": stop[0].frame, "quad": stop[0].quad, "park": parked[0].frame, "release": stop[-1].frame + 1,
                             "work_state": work, "crew": len(parked[0].crew)})
    assert stop[0].quad in (quad, quad + 1) and work == 1, ("not a work state 1 stop at Island's pit pair", stop[0])
    humans = _humans(runs)
    for x in runs:
        mine = humans[x.wd.name]
        assert sorted(mine) == list(range(n)), (x.wd.name, mine)
        for i, f in car_fields(x):
            assert {e: _rows(f, (e,))[0] for e in mine} == {e: rows[COUPE][c] for e, c in mine.items()}, (x.wd.name, "a human's row")
        after = [w for w in _words_written(x) if w[0] >= x.frame_of("green")]
        wrong = [(fr, hex(pc), (a - ENTITY0) // ENTITY_STRIDE, hex((a - ENTITY0) % ENTITY_STRIDE), hex(v)) for fr, pc, a, v in after
                 if v not in rows[COUPE][mine[(a - ENTITY0) // ENTITY_STRIDE]] or pc in REPAIR_WRITES]
        assert after and wrong == [], (x.wd.name, "a human's model field written another record", len(wrong), wrong[:5])
        at = lambda off, k: [x.cell("green", cars_layout.CELLS + off + 4 * j, 4) for j in range(k)]
        damage = set(at(cars_layout.C_DAMAGED, 3) + at(cars_layout.C_DAMAGE_BODIES, 16) + at(cars_layout.C_COCKPIT_DAMAGED, 3))
        assert damage == set(rows[COUPE][0]) | {at(cars_layout.C_DAMAGED, 3)[1]}, (x.wd.name, "the damage cells",
                                                                                     sorted(map(hex, damage)))
        draws = _draws(x, x.frame_of("load"))
        assert [(f, hex(c), hex(rec)) for f, c, rec in draws if rec in damage] == [], (x.wd.name, "a damage cell's record drawn")
        own = {rec for f, c, rec in draws if c == OWN_BODY_DRAW and f > x.frame_of("load") + LOAD_PASS_DRAW}
        assert own == {rows[COUPE][mine[0]][1]}, (x.wd.name, "the own car's chase-view body", sorted(map(hex, own)))


def test_a_one_cabinet_race_is_unchanged(std, tmp_path_factory):
    """NO LINK, the COUPE, CAR COLOR 5: the entities' model fields at the green are those of CAR COLOR 0 (the setting is linked
    play's only, as on the arcade's own set), and so is every change of them to the run's end."""
    five, zero = _alone(std, tmp_path_factory, 5), _alone(std, tmp_path_factory, 0)
    assert (five.cell("green", CAR_COLOR), zero.cell("green", CAR_COLOR)) == (5, 0)
    assert five.raced.car == zero.raced.car == COUPE
    assert car_fields(five) == car_fields(zero)


def test_the_f1s_linked_colours_are_the_games(std, nolink, human, tmp_path):
    """Two cabinets, the F-1, CAR COLOR 0 and 1: each cabinet's model fields from the green are the --no-link build's cabinet of the
    same node (the game's own colour handling untouched), its own entity's +0xAC the game's colour-body record of its colour."""
    _, table = human
    cabs = lambda: [_field_cab(entry=ISLAND, car=0, settings={ring.CAR_COLOR_CELL: c}) for c in (0, 1)]
    runs = group(std, tmp_path / "std", cabs(), 90)
    arcade = linked.run_group(nolink, tmp_path / "arcade", cabs(), 90)
    assert {x.raced.car for x in runs + arcade} == {0}
    theirs = {node(x): car_fields(x) for x in arcade}
    for x in runs:
        got = car_fields(x)
        assert got == theirs[node(x)], (x.wd.name, "the F-1's model fields are not the arcade's linked game's")
        assert got[0][1][0] == table[x.cell("green", CAR_COLOR)], (x.wd.name, hex(got[0][1][0]))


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
