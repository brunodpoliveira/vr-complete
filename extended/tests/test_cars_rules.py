"""Cars stage 5, the lead's rulings T5-R2 and T5-R4 (tests/cars_rules.py), without MAME: the racing line's rule on made-up flag lists,
the exact grant on made-up clock logs (a doctored extension and a race short of one fail). Fix round 1 (Important 1): the rain's-room
cases' breaches and marker, on made-up measures and through pytest itself (pytester: what FAILS and what is XFAIL). The whole-branch
review's I2: the cockpit view's place excuse, on made-up measures."""
import pytest

from tests.cars_rules import (RECOVER, exact_extensions, grant_problems, incidents, off_line, pit_extensions, place_excused, room,
                              room_breaches, room_params, scaled)

pytest_plugins = "pytester"


def _passes(n, first=1000):
    return [first + 2 * k for k in range(n)]


def test_an_over_pass_inside_an_incident_is_recorded():
    p = _passes(400)
    records = {f: 9000 for f in p}
    records[p[50]] = 10400                        # the incident's own pass
    records[p[150]] = 10300                       # 100 passes after it, within RECOVER (120): still off the line
    gated, recorded = room(p, records, {p[30]: True, p[50]: True}, 10200, index0=False)
    assert gated == [] and recorded == [p[50], p[150]]


def test_an_over_pass_recover_plus_one_after_is_gated():
    p = _passes(400)
    records = {f: 9000 for f in p}
    records[p[30 + RECOVER + 1]] = 10300
    gated, recorded = room(p, records, {p[30]: True}, 10200, index0=False)
    assert gated == [p[30 + RECOVER + 1]] and recorded == []
    assert p[30 + RECOVER] in off_line(p, {p[30]: True}) and p[30 + RECOVER + 1] not in off_line(p, {p[30]: True})


def test_an_over_pass_with_no_incident_is_gated():
    p = _passes(300)
    records = {f: 9000 for f in p}
    records[p[200]] = 10201
    assert room(p, records, {}, 10200, index0=False) == ([p[200]], [])


def test_index_zero_is_gated_on_every_pass():
    p = _passes(300)
    records = {f: 10300 if k % 7 == 0 else 9000 for k, f in enumerate(p)}
    incident = {f: True for f in p}               # an incident on every pass changes nothing for index 0
    gated, recorded = room(p, records, incident, 10200, index0=True)
    assert gated == [f for k, f in enumerate(p) if k % 7 == 0] and recorded == []


def _clock_log(start, ext, gap=300, first=1700):
    """A made-up race_log: the clock counting one a logic frame (every other frame), `ext` added at a checkpoint every `gap` frames
    (some on a counting frame, some not)."""
    log, c, k, f = [], start, 0, first
    plan = {first + gap * (n + 1) + (n % 2): e for n, e in enumerate(ext)}
    while f < first + gap * (len(ext) + 1) + 4:
        if (f - first) % 2 == 0:
            c -= 1
        if f in plan:
            c += plan[f]
            k += 1
        log.append((f, c, k))
        f += 1
    return log


def test_the_extensions_come_back_exactly_from_the_logged_clock():
    ext = [306, 200, 240, 306, 200, 240, 384, 306]
    got = [e for _, _, e in exact_extensions(_clock_log(2080, ext), 1700)]
    assert got == ext


def test_the_exact_grant_holds_and_fails_on_a_doctored_extension_and_a_short_race():
    fixed = round(1.129 * 0x10000)
    f1 = [306, 200, 240] * 4
    car = [scaled(e, fixed) for e in f1]
    assert grant_problems(scaled(2080, fixed), car, 2080, f1, fixed) == []
    doctored = list(car)
    doctored[4] += 2
    assert grant_problems(scaled(2080, fixed), doctored, 2080, f1, fixed) == [("extension 5", car[4] + 2, car[4])]
    assert grant_problems(scaled(2080, fixed), car[:-1], 2080, f1, fixed)[0][0] == "extensions"
    assert grant_problems(2080, car, 2080, f1, fixed)[0][0] == "start"


def test_the_pit_lanes_extension_is_the_first_of_two_close_steps():
    ext = [(1000, 1, 306), (1600, 2, 200), (2400, 3, 384), (2402, 4, 306), (3000, 5, 200)]
    assert pit_extensions(ext) == [(2400, 3, 384)]


LISTED = (4, (133, 138), 10337)                    # the slots case's entry (ROOM_ON_LINE)
MEASURED = [(5000, 10210, 133), (5002, 10337, 135), (5004, 10300, 136), (5006, 10201, 138)]


def test_a_listed_case_as_measured_has_no_breach_and_a_worse_one_has():
    assert room_breaches(4000, True, MEASURED, LISTED) == []
    assert room_breaches(4000, True, MEASURED[:2], LISTED) == []          # fewer: within the bound (the gate's assert decides)
    assert room_breaches(4000, True, MEASURED + [(5008, 10202, 137)], LISTED)[0][0] == "more passes over on the racing line than listed"
    assert room_breaches(4000, True, MEASURED[:3] + [(5006, 10201, 139)], LISTED)[0][0] == "passes over away from the listed road points"
    assert room_breaches(4000, True, MEASURED[:3] + [(5006, 10201, None)], LISTED)[0][0] == "passes over away from the listed road points"
    assert room_breaches(4000, True, MEASURED[:3] + [(5006, 10338, 137)], LISTED) == [("more records than listed", 10338, 10337)]


def test_an_empty_log_is_a_breach_listed_or_not(tmp_path):
    for listed in (LISTED, None):
        assert room_breaches(0, False, [], listed) == [("too few passes", 0), ("no rain count logged",)]
        assert room_breaches(299, True, [], listed) == [("too few passes", 299)]
    (tmp_path / "h.txt").write_text("")
    (tmp_path / "race.txt").write_text("")
    with pytest.raises(AssertionError, match="did not finish"):
        incidents(tmp_path, [])
    (tmp_path / "h.txt").write_text("END\n")
    (tmp_path / "race.txt").write_text("P 1000 0 0 0 0 0 5\n")                # P lines without the off-course field
    with pytest.raises(AssertionError, match="off-course"):
        incidents(tmp_path, [])


def test_an_over_in_an_unlisted_case_is_the_gates_and_carries_no_marker():
    assert room_breaches(4000, True, MEASURED, None) == []                # not a breach: the gate's own assert fails it
    params = room_params(["F-1 70'S", "COUPE"], ["race_island_True_False", "race_island_True_True"],
                         {"F-1 70'S": {"race_island_True_True": LISTED}}, "open")
    marked = {p.id for p in params if p.marks}
    assert marked == {"F-1 70'S-race_island_True_True"} and len(params) == 4
    assert [m.kwargs for p in params for m in p.marks] == [{"strict": False, "raises": AssertionError, "reason": "open"}]
    assert not issubclass(pytest.fail.Exception, AssertionError)      # pytest.fail escapes raises=AssertionError


INNER = """
import pytest
from tests.cars_rules import room_gate, room_params
LISTED = {"CAR": {"listed": (4, (133, 138), 10337)}}
OVER = [(5000, 10210, 133), (5002, 10337, 135), (5004, 10300, 136), (5006, 10201, 138)]
MEASURES = {"as_measured": ("listed", 4000, True, OVER), "worse": ("listed", 4000, True, OVER + [(5008, 10202, 137)]),
            "empty_log": ("listed", 0, False, []), "unlisted_over": ("other", 4000, True, OVER[:1]),
            "unlisted_clean": ("other", 4000, True, []), "failed_run": ("listed", None, True, [])}


@pytest.mark.parametrize("car,case", room_params(["CAR"], ["listed", "other"], LISTED, "open"))
@pytest.mark.parametrize("measure", list(MEASURES))
def test_room(car, case, measure):
    key, passes, rain, over = MEASURES[measure]
    if key != case:
        pytest.skip("another case's measure")
    try:
        if passes is None:
            raise AssertionError("the run failed")
    except Exception as e:
        pytest.fail(f"the run or its logs: {e}")
    room_gate(case, passes, rain, over, LISTED[car].get(case))
"""


def test_the_marker_takes_the_gates_assert_only(pytester):
    """Through pytest: in the listed case only the measure as listed is XFAIL; a worse outcome, an empty log and a failed run FAIL;
    in an unlisted case an over FAILS and a clean run passes."""
    pytester.makepyfile(test_inner=INNER)
    res = pytester.runpytest_inprocess("-rA", "-p", "no:cacheprovider")
    out = res.stdout.str()
    got = {}
    for line in out.splitlines():
        for word in ("PASSED", "FAILED", "XFAIL", "XPASS"):
            if line.startswith(word + " "):
                got[line.split("[")[1].split("]")[0]] = word
    assert got == {"as_measured-CAR-listed": "XFAIL", "worse-CAR-listed": "FAILED", "empty_log-CAR-listed": "FAILED",
                   "failed_run-CAR-listed": "FAILED", "unlisted_over-CAR-other": "FAILED", "unlisted_clean-CAR-other": "PASSED"}, out


def test_the_place_excuse_never_covers_need():
    """`need` (the records a pass needs) has no place excuse: a pass over it right at a place where the control is over it too is
    not excused."""
    assert not place_excused("need", 10_101, 40, {40}, 600, 8)
    assert not place_excused("need", 10_101, 40, set(range(600)), 600, 8)


def test_the_place_excuse_for_records_is_bounded_by_the_frames_budget():
    """`records` (drawn): excused within `near` road points of a control spot, either way and round the lap's end, while within
    the frame's budget (10 500); one record more, a pass farther than `near`, or a pass with no road point logged: not excused."""
    spots = {40, 597}
    assert place_excused("records", 10_500, 40, spots, 600, 8)
    assert place_excused("records", 10_300, 48, spots, 600, 8) and place_excused("records", 10_300, 32, spots, 600, 8)
    assert place_excused("records", 10_300, 4, spots, 600, 8)               # 597 + 7 round the lap's end
    assert not place_excused("records", 10_501, 40, spots, 600, 8)
    assert not place_excused("records", 10_300, 49, spots, 600, 8)
    assert not place_excused("records", 10_300, None, spots, 600, 8)
    assert not place_excused("records", 10_300, 40, set(), 600, 8)


def test_the_cars_pit_path_starts_on_the_road():
    """tests/test_cars_slots_mame.py's `road_first_pit_path` on a made-up line and path (Tuning 1's close-out): line 6 from its first
    point up to the path's first point, every PATH_STEP, then the path itself unchanged, point for point."""
    import math
    from tests.test_cars_slots_mame import road_first_pit_path
    from vrtools.mame.pitpaths import PATH_STEP
    line = [(0.0, float(z)) for z in range(0, 200, 5)]
    path = [(0.0, 100.0), (0.0, 110.0), (5.0, 120.0)]
    got = road_first_pit_path(line, path)
    assert got[-len(path):] == path
    road = got[:-len(path)]
    assert road[0] == line[0] and all(abs(math.dist(a, b) - PATH_STEP) < 1e-9 for a, b in zip(road, road[1:]))
    assert road[-1][1] < path[0][1] and math.dist(road[-1], path[0]) <= PATH_STEP + 1e-9
