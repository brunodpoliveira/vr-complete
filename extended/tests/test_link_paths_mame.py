"""Linked play, stage A4: the arcade's other paths (design D9's second point; the stage plan
docs/superpowers/plans/2026-12-02-linked-stage-A4-gates.md section 8, where each path was first observed, out/p100link/A4/scratch's
paths.py). Every group runs this tree's standard build headless through tests/linked.py's run_group; the frame limits hold on every
cabinet that raced (`_ok`, tests/test_link_dirwx_mame.py's rule). The players: a pair on Island REVERSE RAIN COUPE (PAIR), the
second leaving its cursor on CAR SELECT (so that the leader waits for its countdown), and a joiner picking Mountain NORMAL RAIN
PROTOTYPE (JOINER).
- `test_joiners_at_every_moment_of_the_select`, at three and four cabinets (Review Focus 1): the joiner coins while the leader is on
  COURSE SELECT, COURSE DIRECTION, COURSE WEATHER, CAR SELECT and while it waits (the pair's own run measured first, `_solo`; in
  the run itself the joiner's coin falls between the leader's events that open and close that screen, WINDOW); the three race together: check_vote(vote.FIELDS) holds over them, the joiner's sent picks are its own, and the cabinet that never
  coins stays out of the group.
- `test_a_cabinet_that_coins_during_a_race_races_alone_and_sound` ([Nov] v_late_join): the pair's race goes on unchanged, the late
  cabinet starts a group of its own and races its own four picks; the bank's demo entry (0x2799f6) named by its caller.
- `test_a_cabinet_alone_in_its_group_races_its_own_picks` ([Nov] v_s_only).
- `test_grandprix_with_the_four_choices`: RACE MODE GRANDPRIX, Island REVERSE RAIN COUPE: check_vote holds, laps GRANDPRIX_LAPS,
  no ranking table written.
- `test_the_operators_fixed_course_stays_the_arcades`: COURSE SELECT on the operator's fixed course: no vote, the layer settles
  nothing: Bay Bridge (the course value 2 fixes), NORMAL, DRY, the F-1, ARCADE_LAPS, GATE nonzero.
- `test_the_group_clock_running_out_ends_the_race_for_all` (Drive(hold_clock=False)): every cabinet's race ends with the group's
  clock run out (race_log.lua's clock at most 0 at its end: the same race, so the same clock, ends for all), no table written, and a
  second game loads and races.
The late cabinet's bank demo callers are written to REPORT in the basetemp. A cabinet that quits between the result and the race is observed only (the findings document; the design's non-goal). Needs MAME,
VR_ROMDIR and VR_PS2_DISC (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1); linked tests run with VR_MAME_JOBS=4."""
import os
import shutil

import pytest

from tests import linked
from tests.link_votes import Cab, check_vote, sent
from vrtools.arcade.link import layout, vote
from vrtools.mame import ring

DISC = os.environ.get("VR_PS2_DISC")
PAIR = dict(entry=3, direction=1, weather=1, car=3)        # Island REVERSE RAIN COUPE
JOINER = dict(entry=4, direction=0, weather=1, car=2)      # Mountain NORMAL RAIN PROTOTYPE
LATE = dict(entry=4, direction=1, weather=1, car=4)        # Mountain REVERSE RAIN CLASSIC
IDLE_CAR = (True, True, True, False)                       # the cursor left on CAR SELECT: the leader waits for the countdown
FIXED = 2                                                  # COURSE SELECT's fixed course (tests/test_cars_screen_mame.OPERATOR_POKE)
BAY_BRIDGE = 1                                             # the course it fixes, observed (the stage plan section 8)
LATE_COIN = 3300                                           # frames after the link-up: the pair is racing (its green near 2 100-2 500)
BANKDEMO_CALLERS = {0xfe1d37: "a joiner into a race", 0xfe2b07: "mode 5's load", 0xfe2160: "the attract's load", 0xfe2cf7: "the attract's load"}
MOMENTS = ("course", "direction", "weather", "car", "wait")
WINDOW = {"course": ("coin", "lock:course"), "direction": ("lock:course", "lock:direction"),       # the leader's events that open
          "weather": ("lock:direction", "lock:weather"), "car": ("lock:weather", "lock:car"),   # and close each moment's screen
          "wait": ("lock:car", "settled")}
REPORT = "reported.txt"                                    # the reported values, in the run's basetemp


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


def _ok(runs):
    from tests.test_link_dirwx_mame import _ok as ok
    return ok(runs)


def _picks(r) -> dict:
    return {f: getattr(r.raced, f) for f in vote.FIELDS}


def _solo(std, tmp_path_factory, n):
    """The pair and n - 2 cabinets that never coin, once a session: the leader's moments."""
    return linked.cached(("paths solo", n), lambda: _ok(linked.run_group(
        std, tmp_path_factory.mktemp(f"solo{n}"), [Cab(**PAIR), Cab(**PAIR, press=IDLE_CAR)] + [Cab()] * (n - 2), 150)))


def _coin_at(lead, moment) -> int:
    """Frames after the leader's link-up at which a joiner coins with the leader on `moment`'s screen (10 frames after it locked the
    screen before; COURSE SELECT 60 frames after its coin), or waiting (10 frames after its CAR SELECT lock, the other member still
    on CAR SELECT)."""
    at = {"course": lead.frame_of("coin") + 60, "direction": lead.frame_of("lock:course") + 10,
          "weather": lead.frame_of("lock:direction") + 10, "car": lead.frame_of("lock:weather") + 10,
          "wait": lead.frame_of("lock:car") + 10}[moment]
    return at - lead.link_frame


@pytest.mark.parametrize("moment", MOMENTS)
@pytest.mark.parametrize("n", [3, 4])
def test_joiners_at_every_moment_of_the_select(std, tmp_path_factory, record_property, n, moment):
    lead = _solo(std, tmp_path_factory, n)[0]
    coin = _coin_at(lead, moment)
    cabs = [Cab(**PAIR), Cab(**PAIR, press=IDLE_CAR)] + [Cab()] * (n - 3) + [Cab(**JOINER, coin=coin)]
    runs = _ok(linked.run_group(std, tmp_path_factory.mktemp(f"join{n}_{moment}"), cabs, 200))
    group = [runs[0], runs[1], runs[-1]]
    record_property("coin", coin)
    record_property("settled", [r.frame_of("settled") - r.link_frame for r in group])
    opens, closes = (runs[0].frame_of(e) - runs[0].link_frame for e in WINDOW[moment])     # this run's leader, from its link-up
    joined = runs[-1].frame_of("coin") - runs[-1].link_frame
    assert opens < joined < closes, ("the joiner did not coin on the leader's", moment, "screen", opens, joined, closes)
    raced = check_vote(group, vote.FIELDS)
    assert sent(group)[2] == JOINER, ("the joiner's sent picks", sent(group))
    assert _picks(runs[-1]) == {f: getattr(raced, f) for f in vote.FIELDS}
    assert all(r.raced is None for r in runs[2:-1]), "a cabinet that never coined raced"


def _bank_sites(run) -> list[int]:
    """The callers of the bank's demo entry 0x2799f6 (`jsr 2799F6`'s return address less its length), from bank_sites.lua's log."""
    return [int(p[2], 16) for p in (l.split() for l in open(run.wd / "bs.txt")) if p and p[0] == "J"]


def test_a_cabinet_that_coins_during_a_race_races_alone_and_sound(std, tmp_path_factory, record_property):
    from vrtools.mame.runner import LUA_DIR
    late = Cab(**LATE, coin=LATE_COIN, env={"VR_BS_LOG": "bs.txt"}, extra_lua=(LUA_DIR / "bank_sites.lua",))
    runs = _ok(linked.run_group(std, tmp_path_factory.mktemp("late"), [Cab(**PAIR), Cab(**PAIR), late], 240))
    pair = check_vote(runs[:2], vote.FIELDS)
    assert _picks(runs[0]) == PAIR, pair
    coin = runs[2].frame_of("coin") - runs[2].link_frame
    assert runs[0].frame_of("green") - runs[0].link_frame < coin, ("the late cabinet coined before the pair's race", coin)
    assert all(r.raced is not None and len(r.frames) >= 300 for r in runs[:2]), "the pair's race did not go on"
    alone = check_vote(runs[2:], vote.FIELDS)                           # a group of one: its own leader, its own picks
    assert _picks(runs[2]) == LATE, ("the late cabinet's race", alone)
    sites = _bank_sites(runs[2])
    record_property("bank_sites", [(hex(s), BANKDEMO_CALLERS.get(s)) for s in sites])
    with open(tmp_path_factory.getbasetemp() / REPORT, "a") as f:
        f.write(f"late cabinet's bank demo callers: {[(hex(s), BANKDEMO_CALLERS.get(s)) for s in sites]}\n")
    assert set(sites) <= set(BANKDEMO_CALLERS), sites


def test_a_cabinet_alone_in_its_group_races_its_own_picks(std, tmp_path_factory):
    runs = _ok(linked.run_group(std, tmp_path_factory.mktemp("alone"), [Cab(**LATE), Cab(), Cab()], 150))
    raced = check_vote(runs[:1], vote.FIELDS)
    assert _picks(runs[0]) == LATE, raced
    assert runs[1].raced is None and runs[2].raced is None


def test_grandprix_with_the_four_choices(std, tmp_path_factory):
    gp = {ring.RACE_MODE_CELL: 1}
    runs = _ok(linked.run_group(std, tmp_path_factory.mktemp("gp"), [Cab(**PAIR, settings=gp), Cab(**PAIR, settings=gp)], 150))
    raced = check_vote(runs, vote.FIELDS)
    assert _picks(runs[0]) == PAIR and raced.laps == linked.GRANDPRIX_LAPS, raced
    assert [r.table_writes() for r in runs] == [[], []]


def test_the_operators_fixed_course_stays_the_arcades(std, tmp_path_factory):
    fixed = {ring.COURSE_SELECT_CELL: FIXED}
    runs = _ok(linked.run_group(std, tmp_path_factory.mktemp("fixed"),
                                [Cab(**PAIR, settings=fixed), Cab(**JOINER, settings=fixed)], 150))
    raced = linked.same_race(runs)
    assert not [k for r in runs for k in r._events if k.startswith("lock:")], "a select screen locked: the vote ran"
    assert raced.entry == BAY_BRIDGE and (raced.direction, raced.weather, raced.car, raced.laps) == (0, 0, 0, linked.ARCADE_LAPS), raced
    assert all(r.cell("load", layout.GATE) != 0 for r in runs), [r.cell("load", layout.GATE) for r in runs]


def test_the_group_clock_running_out_ends_the_race_for_all(std, tmp_path_factory):
    again = linked.Cab(entry=4, coin=600)
    runs = _ok(linked.run_group(std, tmp_path_factory.mktemp("clockout"), [Cab(**PAIR, again=again), Cab(**PAIR, again=again)], 300,
                                drive=linked.Drive(hold_clock=False)))
    check_vote(runs, vote.FIELDS)
    for r in runs:
        end = r.frame_of("end")
        clock = {int(q[1]): int(q[10]) for q in (l.split() for l in open(r.wd / "race.txt")) if q and q[0] == "P" and len(q) == 12}
        assert clock.get(end) is not None and clock[end] <= 0, (r.wd.name, "the race did not end on the clock", end, clock.get(end))
        assert r.table_writes() == [], (r.wd.name, "a table written")
        assert r.second is not None and r.second.raced is not None, (r.wd.name, "no second game raced")
