"""Linked play, stage A4: the frame at two and four cabinets (design D3 goal 5 and its anti-goals, section 4, D9's first point; the
stage plan docs/superpowers/plans/2026-12-02-linked-stage-A4-gates.md). One ring run a case (CASES: the master plan's table; H1 and
the heaviest original are both Big Forest, settled by the stage plan's one-cabinet RAIN runs, section 2), SECONDS emulated seconds
with the clock held, every cabinet picking the case's four choices (the group races them: check_vote), each cabinet's autopilot on
its own road line at its own lookahead (LINES: the stage plan section 3, chosen by how the car races, never by a frame figure).
What linked play asserts and what it only reports (rulings A4-R1, A4-R6, A4-R7 and Pascal's two decisions of 4 Dec; the comment
above SKIP_ADMITTED_COURSE, the findings section 11 and the stage plan section 11):
- ASSERTED on every linked cabinet of every case (`test_every_cabinet_holds_the_frame`): the cabinet RACES (ruling A4-R7, the stage
  plan's racing rule, section 3: from the green to the last measured pass a lap or more and never RACING_STAY frames at one road
  point); it linked and raced the case (check_vote: one race), the link held to the run's end, and linked.frame_problems(run,
  rain=...): no stale list but the linked load's excused one and the overrun counter still (no picture repeated or dropped), the
  budget 10 500, the logic pass under 18.9 ms and in RAIN under the storm's cap 17.9 ms; a cockpit case's view in the cockpit from
  before the green and through the measured window (the game's own crash camera, which returns to it, aside); no list skipped, except
  on Big Forest where a skipped list is admitted only when skip_list.lua proves it a scenery cell (Pascal's decisions); need at most
  10 100 (FRAME_BUDGET - MARGIN_FLOOR) off Big Forest.
- ASSERTED on the five four-cabinet car cases only (FOUR_CARS): the cars and their colours (F-d) and the start clock (F-e), below.
- REPORTED, not asserted, on linked cabinets: need over 10 100 on Big Forest; the line's room in RAIN on every course (ruling A4-R6:
  per case and cabinet the passes on the racing line over RECORDS_MAX and the worst count, with the other players' cars' records on
  them); the passes off the racing line over it with their road points; the scenery cells skipped; each cabinet's laps, longest stay
  and worst need and records.
- ASSERTED on every one-cabinet reference (ALONE_CASES: the NO LINK run on cabinet 0's line of each RAIN case's course, direction,
  car and view, fourteen; `test_the_one_cabinet_reference_races_and_keeps_the_rain_s_room`): it races (the same rule) and the line's
  room holds at its design value, RECORDS_MAX, but for the known one-cabinet misses named by pass (ALONE_ROOM: deterministic, the same
  passes in two runs), the cockpit references' view held.
Every reported value is written to REPORT (reported.txt) in the run's basetemp and printed, so a run keeps them:
  $VRPY -m pytest -o addopts="" -p no:cacheprovider --basetemp <dir> tests/test_link_gates.py -q -rA   ->  <dir>/reported.txt
On the four-cabinet cases of the new cars, against a NO LINK run of the same car on cabinet 0's line (the stage plan section 5): each
cabinet, at `vrtools link`'s default CAR COLOR (red, blue, green, yellow), drives car node - 1 and shows every player with the
settled car's player model in that player's colour (`test_four_cabinets_show_the_others_in_the_settled_car`, from the green), and the
start clock on every cabinet is the master's level's one-cabinet record x the car's clock factor
(`test_the_start_clock_is_the_masters_record_times_the_cars_factor`). The pack of four on one line on Big Forest REVERSE in RAIN (the
stage's finding F-a, not a gate case: it does not race by the plan's rule, four autopilots on one line) is held to the hard
frame rules with Big Forest's skip rule (`test_a_pack_of_four_repeats_no_picture`); its laps and stays are reported. Needs MAME, VR_ROMDIR and VR_PS2_DISC (skips without them; FAILS under
VR_REQUIRE_REFERENCE_SETS=1); linked tests run with VR_MAME_JOBS=4."""
import os
import shutil
from pathlib import Path

import pytest

from tests import cars_rules, linked
from tests.link_votes import Cab, check_vote, node
from vrtools.arcade.cars.screen import NAMES
from vrtools.arcade.link import vote
from vrtools.mame import ring
from vrtools.mame.framerate import parse_frame_log

DISC = os.environ.get("VR_PS2_DISC")
SECONDS = 200                    # tests/test_pack_rate.RAIN_SECONDS
VIEW_DELAY = 160                 # frames after the load's mode 0x12: the cockpit's press. A linked load sets the race's camera
                                 # (0x501a28 to 0) about 130 frames after it, dropping an earlier press (the 30 frames of
                                 # tests/test_cars_cockpit_mame.py's one-cabinet press: the stage plan section 10); the green
                                 # follows about 260 frames after it
ISLAND, MOUNTAIN, BELTWAY = 3, 4, 5                 # the PS2 pack's menu entries (tests/test_pack_rate.COURSES)
BIG_FOREST = 0
H1 = BIG_FOREST                  # the heaviest of the six entries (the stage plan, section 2: worst need 10 263 alone)
HEAVIEST_ORIGINAL = BIG_FOREST   # the heaviest of the three originals (the same runs)
F1, PROTOTYPE = NAMES.index("F-1"), NAMES.index("PROTOTYPE")
NEW_CARS = tuple(range(1, len(NAMES)))
NORMAL, REVERSE, DRY, RAIN = 0, 1, 0, 1
CASES = ([(n, e, NORMAL, RAIN, F1, "chase") for n in (2, 4) for e in (ISLAND, MOUNTAIN, BELTWAY, HEAVIEST_ORIGINAL)]
         + [(4, H1, NORMAL, RAIN, c, "chase") for c in NEW_CARS]
         + [(2, H1, NORMAL, RAIN, c, "cockpit") for c in NEW_CARS]
         + [(4, H1, NORMAL, RAIN, F1, "cockpit")]
         + [(n, H1, NORMAL, DRY, F1, "chase") for n in (2, 4)]
         + [(n, H1, REVERSE, RAIN, PROTOTYPE, "chase") for n in (2, 4)])
FOUR_CARS = [c for c in CASES if c[0] == 4 and c[4] != F1 and c[5] == "chase"]
# (entry, direction) -> per cabinet (road line, lookahead): the stage plan section 3 (the lines that race, the most laps, then the
# fewest passes off the racing line, each cabinet its own line); a one-cabinet reference drives cabinet 0's. Big Forest NORMAL
# re-chosen by racing only under ruling A4-R7, linked with the switch of A4-R8 (the findings, section 19): the stage's (1, 6) for
# cabinet 0 ran off at the hairpin near road point 108 and stood against the wall 1 069 frames (four cabinets, DRY); (5, 3), (7, 3),
# (4, 3), (0, 3) raced on all 40 cabinets of the 13 Big Forest NORMAL cases. Mountain and Beltway re-chosen the same way: Mountain's
# (0, 6) stood 425 frames at road point 74, (7, 3), (5, 3), (2, 3), (3, 3) raced in 2 x 2 rings; Beltway's line pairs at one lane
# (slots 6 and 0, 2 and 3) and lookaheads 3-6 stood 400-800 frames against its walls, lookahead 2 on four lanes raced in 4 x 2 rings
LINES = {(BIG_FOREST, NORMAL): ((5, 3), (7, 3), (4, 3), (0, 3)), (BIG_FOREST, REVERSE): ((5, 3), (0, 3), (7, 3), (3, 3)),
         (ISLAND, NORMAL): ((2, 6), (5, 6), (4, 6), (3, 6)), (MOUNTAIN, NORMAL): ((7, 3), (5, 3), (2, 3), (3, 3)),
         (BELTWAY, NORMAL): ((6, 2), (5, 2), (2, 2), (4, 2))}
PACK = (4, BIG_FOREST, REVERSE, RAIN, F1, "chase")      # finding F-a's pack: every cabinet on PACK_LINE
PACK_LINE = (0, 6)

# What linked play asserts, and what it only reports.
# - Pascal's decisions of 4 Dec 2026 (the first: accept the cockpit skip, ruling A4-R3; the second: accept the Big Forest skip in any
#   view): on every linked case on Big Forest (chase and cockpit, two and four cabinets, any car, either direction; the pack too) a
#   skipped list is admitted only when skip_list.lua's record proves every list skipped is a scenery cell (the walker's caller is
#   the scenery cells' loop, never a car's list) and no picture is repeated or dropped (frame_problems' stale lists and overrun
#   counter, unchanged); the budget stays 10 500; no count ceiling. The walker's compare against the budget is Sega's code; the
#   arcade's own set, linked at four in the cockpit on Big Forest, skips lists on 43-51 % of its race passes with its 5 500 budget and
#   skipped too held at this tree's 10 500 (the findings, section 12). On the five other courses a skipped list fails.
# - The need margin (10 100): asserted off Big Forest; on Big Forest reported (rulings A4-R2/R4: alone misses too, or link-added and
#   under the budget, which the hard rules hold).
# - Ruling A4-R6 (the lead's), replacing A4-R4/R5 for the line's room only: three rules failed on run-to-run variation (linked runs
#   differ run to run, and at heavy spots the rain fills to the budget whatever the other players' cars add), so on linked cabinets
#   the line's room is MEASURED AND REPORTED, not asserted; it stays asserted at RECORDS_MAX on the one-cabinet references, Big
#   Forest's known one-cabinet misses named (ALONE_ROOM). rival_records.lua stays as a reporting logger.
# The old by-name table's figures are in the findings (section 16).
SKIP_ADMITTED_COURSE = BIG_FOREST
# The stage plan's racing rule (section 3), asserted by ruling A4-R7 on every cabinet of every gate case and every one-cabinet
# reference: from the green to the last measured pass the car makes RACING_LAPS lap or more (race_log.lua's lap) and never stays
# RACING_STAY frames at one road point (race_log.lua's road point). A case counts only if every cabinet races.
RACING_LAPS, RACING_STAY = 1, 400
# ALONE_ROOM: per one-cabinet reference (`_ref_id`), its passes on the racing line over RECORDS_MAX (frames), measured with the
# switch and the lines above: deterministic, the same passes in two runs (out/p100link/A4/scratch/r7 alone1, alone2; the findings,
# section 19)
ALONE_ROOM: dict = {"e3-normal-rain-F-1-chase": [],
              "e4-normal-rain-F-1-chase": [],
              "e5-normal-rain-F-1-chase": [],
              "e0-normal-rain-F-1-chase": [],
              "e0-normal-rain-F-1 70'S-chase": [],
              "e0-normal-rain-PROTOTYPE-chase": [1618, 4456, 4458, 8102],
              "e0-normal-rain-COUPE-chase": [4082, 7280, 10288],
              "e0-normal-rain-CLASSIC-chase": [],
              "e0-normal-rain-F-1 70'S-cockpit": [],
              "e0-normal-rain-PROTOTYPE-cockpit": [1618, 1620, 1622, 1624, 1626, 4456, 4458, 4460,
                                                   4574, 4576, 4578, 4580, 4582, 4584],
              "e0-normal-rain-COUPE-cockpit": [4068, 4070, 4072, 4074, 4076, 4078, 7268, 7270, 7272, 7274, 7276,
                                               10276, 10278, 10280, 10282, 10284],
              "e0-normal-rain-CLASSIC-cockpit": [],
              "e0-normal-rain-F-1-cockpit": [],
              "e0-reverse-rain-PROTOTYPE-chase": [1508, 1510, 1512, 1514, 1516, 1518, 1520, 1522, 1524, 2580]}
CRASH_CAMERA = 128                # frames: the game's crash camera, mode 0 then back to 2 (every return in the kept logs: findings 19)
REPORT = "reported.txt"           # the reported values, in the run's basetemp
SCENERY_CELLS = 0xFF846F         # the return address of the scenery cells' loop's walker call (0xff8469: jsr 0xff84a2)


def _id(case) -> str:
    n, e, d, w, c, v = case
    return f"{n}cab-e{e}-{'reverse' if d else 'normal'}-{'rain' if w else 'dry'}-{NAMES[c]}-{v}"


def _ref_id(case) -> str:
    """A one-cabinet reference's name: the case's but the cabinets."""
    return _id(case).split("-", 1)[1]


ALONE_CASES = list({c[1:]: c for c in reversed(CASES) if c[3] == RAIN}.values())[::-1]   # one case per reference, first in CASES


def _report(tmp_path_factory, rows: list[str]) -> None:
    """Reported values: appended to REPORT in the run's basetemp and printed (-rA shows them)."""
    with open(tmp_path_factory.getbasetemp() / REPORT, "a") as f:
        f.write("\n".join(rows) + "\n")
    print("\n".join(rows))


def _racing(run) -> tuple:
    """(laps, (longest stay at one road point in frames, its road point, its first frame)) from the green to the last measured pass,
    from race_log.lua's P lines (the plan's racing rule)."""
    green, last = run.frame_of("green"), run.frames[-1].frame
    pts = [(int(q[1]), int(q[7]), int(q[8])) for q in (l.split() for l in open(run.wd / "race.txt"))
           if q and q[0] == "P" and len(q) == 12 and green <= int(q[1]) <= last]
    assert pts, (run.wd.name, "no race_log.lua position between the green and the last pass")
    best, start = (0, pts[0][1], pts[0][0]), 0
    for i in range(1, len(pts)):
        if pts[i][1] != pts[start][1]:
            start = i
        if pts[i][0] - pts[start][0] > best[0]:
            best = (pts[i][0] - pts[start][0], pts[start][1], pts[start][0])
    return max(p[2] for p in pts), best


def _not_racing(run) -> list:
    laps, (stay, rp, at) = _racing(run)
    return ([f"{laps} laps, under {RACING_LAPS}"] if laps < RACING_LAPS else []) + \
           ([f"{stay} frames at road point {rp} from frame {at}"] if stay >= RACING_STAY else [])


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


def _cab(case, k, **kw) -> linked.Cab:
    """A cabinet of `case` with the gate's loggers: handling_log.lua (h.txt: the spin-out and crash states of the racing-line rule),
    rain_count.lua (the rain drawn), view_press.lua for the cockpit; cars_log.lua for the new cars (the model fields); the level and
    the field cells watched (the start clock's rule); cabinet k's lookahead (LINES); VR_PLAYER_RECORD=1 on every gate cabinet and
    one-cabinet reference (ruling A4-R8: on a logic pass without the player's collision cluster the autopilot gets the player's own
    recorded place, never a stale one). On the four-cabinet car cases (FOUR_CARS, linked car colours' suite fix) each linked cabinet
    k carries `vrtools link`'s default CAR COLOR (session.DEFAULT_COLOURS[k]: red, blue, green, yellow) and every cabinet watches its
    CAR COLOR and the sixteen entities' car numbers (tests/test_link_car_mame.py's `_humans`)."""
    from tests.test_link_car_mame import CAR_COLOR, CAR_NUMBER, ENTITIES, ENTITY0, ENTITY_STRIDE
    from tests.test_link_records_mame import LEVEL
    from vrtools.arcade.cars import layout as cars_layout
    from vrtools.mame.runner import LUA_DIR, cars_env
    from vrtools.mame.session import DEFAULT_COLOURS
    n, entry, direction, weather, car, view = case
    env = {"VR_HANDLING_LOG": "h.txt", "VR_RAIN_COUNT_LOG": "rain_count.txt", "VR_AUTOPILOT_LOOKAHEAD": str(_lines(case)[k][1]),
           "VR_PLAYER_RECORD": "1"}     # ruling A4-R8: the autopilot never steers on a stale place (collision_log.lua's header)
    lua = [LUA_DIR / "handling_log.lua", LUA_DIR / "rain_count.lua"]
    if view == "cockpit":
        env.update({"VR_VIEW_PRESS": f"VR1 (Red):{VIEW_DELAY}", "VR_VIEW_LOG": "view.txt"})
        lua.append(LUA_DIR / "view_press.lua")
    if car != F1:
        env.update(cars_env(Path("cars.txt"), ()))
        lua.append(LUA_DIR / "cars_log.lua")
    if entry == SKIP_ADMITTED_COURSE and kw.get("link_id") != ring.NO_LINK:
        env["VR_SKIP_LIST_LOG"] = "skip_list.txt"
        lua.append(LUA_DIR / "skip_list.lua")
    if weather == RAIN and kw.get("link_id") != ring.NO_LINK:                  # reported (A4-R6): the other players' cars' records
        env.update({"VR_RIVAL_RECORDS_LOG": "rival_records.txt", "VR_RIVAL_CARS": f"1-{n - 1}"})
        lua.append(LUA_DIR / "rival_records.lua")
    watch = ((LEVEL, 1), (cars_layout.FIELD, cars_layout.FIELD_SIZE))
    if case in FOUR_CARS:
        watch += ((CAR_COLOR, 1), *((ENTITY0 + ENTITY_STRIDE * e + CAR_NUMBER, 1) for e in range(ENTITIES)))
        if kw.get("link_id") != ring.NO_LINK:
            kw["settings"] = {ring.CAR_COLOR_CELL: DEFAULT_COLOURS[k]}
    return Cab(entry=entry, direction=direction, weather=weather, car=car, env=env, extra_lua=tuple(lua), watch=watch, **kw)


def _lines(case):
    if case == PACK:
        return (PACK_LINE,) * PACK[0]
    return LINES[case[1], case[2]]


def _group(std, tmp_path_factory, case):
    lines = _lines(case)
    return linked.run_group(std, tmp_path_factory.mktemp(_id(case)), [_cab(case, k) for k in range(case[0])], SECONDS,
                            drive=linked.Drive(lines=[s for s, _ in lines[:case[0]]]))


def _runs(std, tmp_path_factory, case):
    """The case's ring run, once a session."""
    return linked.cached(("gate", case), lambda: _group(std, tmp_path_factory, case))


def _alone(std, tmp_path_factory, case):
    """A NO LINK run of the case's course, direction, weather, car and view on cabinet 0's line, once a session."""
    key = ("alone",) + case[1:]
    return linked.cached(key, lambda: linked.run_group(std, tmp_path_factory.mktemp("alone_" + _id(case)),
                                                       [_cab(case, 0, link_id=ring.NO_LINK)], SECONDS,
                                                       drive=linked.Drive(lines=[_lines(case)[0][0]]))[0])


def _link_lost(run) -> tuple[int | None, int | None]:
    """(the first frame after the link-up whose link status is not 1, the cabinet's last logged frame), from the driver's link.txt."""
    gone, last = None, None
    for p in (l.split() for l in open(run.wd / "link.txt")):
        if p and p[0] == "F" and len(p) >= 8:
            last = int(p[1])
            if gone is None and run.link_frame is not None and last > run.link_frame and int(p[7][:2], 16) != 1:
                gone = last
    return gone, last


def _scenery_skips(run) -> tuple[set, list]:
    """Ruling A4-R3: the passes (frames.txt's frames) whose every skipped list is a scenery cell by skip_list.lua's record (as many
    S lines after the previous pass's frame and up to its own as the pass counts skipped lists, each from the scenery cells' loop),
    and the passes that skipped otherwise (or unrecorded), with their callers."""
    rec = [l.split() for l in open(run.wd / "skip_list.txt") if l.startswith("S ")]
    ok, other, prev = set(), [], None
    for f in run.frames:
        lo = f.frame - 3 if prev is None else prev
        prev = f.frame
        if f.skipped == 0:
            continue
        mine = [q for q in rec if lo < int(q[1]) <= f.frame]
        if len(mine) == f.skipped and all(int(q[2], 16) == SCENERY_CELLS for q in mine):
            ok.add(f.frame)
        else:
            other.append((f.frame, f.skipped, [(q[2], q[3], q[4]) for q in mine]))
    return ok, other


def _hard(runs, rain: bool, admit_skips: bool = False) -> dict:
    """Ruling A4-R1's hard rules on every cabinet: linked, the link held to the run's end (lost, if at all, within END_MARGIN of the
    cabinet's last frame: -str ends the instances at slightly different moments), frame_problems but the need margin's messages,
    need at most the budget. With `admit_skips` (a Big Forest case, Pascal's decisions) a pass whose skipped lists are all scenery cells,
    the budget 10 500, is not a problem; any other skip is, and every other rule stands."""
    from vrtools.arcade.budget import FRAME_BUDGET
    out = {}
    for r in runs:
        scenery, other = _scenery_skips(r) if admit_skips else (set(), [])
        bad = [m for m in linked.frame_problems(r, rain=rain) if " need " not in m
               and not (m.startswith("frame ") and int(m.split()[1].rstrip(":")) in scenery
                        and m.endswith(f"lists skipped, budget {FRAME_BUDGET}"))]
        bad += [f"frame {f.frame}: need {f.need} over the budget {FRAME_BUDGET}" for f in r.frames
                if f.need > FRAME_BUDGET and f.frame not in scenery]
        bad += [f"frame {f}: {k} lists skipped, not all scenery cells: {q}" for f, k, q in other]
        gone, last = _link_lost(r)
        if r.link_frame is None:
            bad.append("never linked")
        elif gone is not None and gone < last - linked.END_MARGIN:
            bad.append(f"the link lost at frame {gone} (last frame {last})")
        out[r.wd.name] = bad
    return out


def _rivals(run) -> dict:
    """Reported (ruling A4-R6): per pass (frames.txt's frame) the records of the other players' cars, from rival_records.lua's line of
    the same frame whose peak is the pass's records (else the pass is absent: not readable)."""
    peak = {f.frame: f.records for f in run.frames}
    out = {}
    for q in (l.split() for l in open(run.wd / "rival_records.txt")):
        if q and q[0] == "R" and peak.get(int(q[1])) == int(q[3]):
            out[int(q[1])] = int(q[2])
    return out


def _need_not_admitted(case, misses: dict) -> dict:
    """The need margin's misses (cabinet -> [(frame, need)]) that fail: every one off Big Forest; on Big Forest none (reported)."""
    return {} if case[1] == BIG_FOREST else {c: m for c, m in misses.items() if m}


def _view_held(run) -> list:
    """view_press.lua's log: the press between the load and the green, then the camera's mode 2 (the cockpit) from before the green,
    no other mode before the green, and every departure that begins in the measured window (up to its last pass: the game's own crash
    camera) back in mode 2 later in the log, whether or not it is the last change logged. The one allowance: a departure that begins in
    the window less than CRASH_CAMERA frames before the cabinet's last logged pass (frames.txt's, MAME stopped first) may still be on
    its crash run: recorded with None, not failed. A departure that begins after the window's last pass is not the window's. Returns
    the window's departures (frames from the green, frames away or None), recorded."""
    lines = [l.split() for l in open(run.wd / "view.txt") if l[:2] in ("V ", "A ")]
    presses = [int(l[1]) for l in lines if l[0] == "V"]
    load, green, last = run.frame_of("load"), run.frame_of("green"), run.frames[-1].frame
    end = parse_frame_log(run.wd / "frames.txt")[-1].frame
    assert presses and load < presses[0] < green, (run.wd.name, "the cockpit's press", presses, load, green)
    modes = [(int(l[1]), int(l[2], 16)) for l in lines if l[0] == "A" and int(l[1]) > presses[0]]
    assert modes and modes[0][1] == 2 and modes[0][0] < green, (run.wd.name, "the cockpit before the green", modes[:3])
    assert all(f >= green for f, m in modes[1:]), (run.wd.name, "the camera left the cockpit before the green", modes[:4])
    out = []
    for i, (f, m) in enumerate(modes[1:], 1):
        if m == 2 or f > last:
            continue
        back = next((g for g, n in modes[i + 1:] if n == 2), None)
        assert back is not None or end - f < CRASH_CAMERA, (run.wd.name, "the camera did not come back to the cockpit", modes[i:i + 3],
                                                          "last logged pass", end)
        out.append((f - green, None if back is None else back - f))
    return out


@pytest.mark.parametrize("case", CASES, ids=_id)
def test_every_cabinet_holds_the_frame(std, tmp_path_factory, record_property, case):
    from tests.test_pack_rate import MARGIN_FLOOR
    from vrtools.arcade.budget import FRAME_BUDGET
    n, entry, direction, weather, car, view = case
    big_forest = entry == SKIP_ADMITTED_COURSE
    runs = _runs(std, tmp_path_factory, case)
    rows, over = [], {}
    for r in runs:
        if r.raced is None or not r.frames:
            rows.append(f"{_id(case)} {r.wd.name}: no race"); continue
        laps, (stay, rp, at) = _racing(r)
        w = max(r.frames, key=lambda f: f.need)
        over[r.wd.name] = [(f.frame, f.need) for f in r.frames if f.need > FRAME_BUDGET - MARGIN_FLOOR]
        rows.append(f"{_id(case)} {r.wd.name}: laps {laps}, longest stay {stay} frames at road point {rp} (from frame {at}); passes "
                    f"{len(r.frames)}; worst need {w.need} at green+{w.frame - r.frame_of('green')}; worst records "
                    f"{max(f.records for f in r.frames)}; busy {max(f.busy_us for f in r.frames)} us; need over "
                    f"{FRAME_BUDGET - MARGIN_FLOOR}: {len(over[r.wd.name])} passes {over[r.wd.name]}"
                    + (f"; scenery cells skipped at {sorted(_scenery_skips(r)[0])}" if big_forest else ""))
    _report(tmp_path_factory, rows)
    raced = check_vote(runs, vote.FIELDS)
    assert (raced.entry, raced.direction, raced.weather, raced.car) == (entry, direction, weather, car), raced
    racing = {r.wd.name: _not_racing(r) for r in runs}
    assert racing == {r.wd.name: [] for r in runs}, ("a cabinet does not race (the plan's rule, ruling A4-R7)", racing)
    if view == "cockpit":
        away = {r.wd.name: _view_held(r) for r in runs}
        record_property("out_of_cockpit", away)
        _report(tmp_path_factory, [f"{_id(case)} {c}: out of the cockpit (frames from the green, frames away) {d}"
                                   for c, d in away.items()])
    hard = _hard(runs, bool(weather), admit_skips=big_forest)
    assert hard == {r.wd.name: [] for r in runs}, hard
    missed = _need_not_admitted(case, over)
    assert missed == {}, ("need over", FRAME_BUDGET - MARGIN_FLOOR, "off Big Forest", missed)


def _line_room(run) -> tuple[list, dict]:
    """The passes on the racing line over RECORDS_MAX as (frame, records, road point), and the off-line ones as cars_rules.recorded."""
    from tests.test_pack_rate import RECORDS_MAX
    passes = [f.frame for f in run.frames]
    records = {f.frame: f.records for f in run.frames}
    assert len(passes) >= cars_rules.MIN_PASSES and cars_rules.rain_drawn(run.wd), (run.wd.name, len(passes), "no rain count")
    on, off = cars_rules.room(passes, records, cars_rules.incidents(run.wd, passes), RECORDS_MAX, index0=False)
    rp = cars_rules.road_points(run.wd)
    return [(f, records[f], rp.get(f)) for f in on], cars_rules.recorded(passes, records, run.wd, rp, off)


@pytest.mark.parametrize("case", [c for c in CASES if c[3] == RAIN], ids=_id)
def test_the_rain_is_drawn_whole_on_the_racing_line(std, tmp_path_factory, case):
    """Ruling A4-R6: on linked cabinets the line's room is measured and reported, not asserted (the name is the brief's): per cabinet
    the passes on the racing line over RECORDS_MAX, the worst count and the other players' cars' records on those passes
    (rival_records.lua), and the passes off the line over it with their road points, in REPORT. Asserted: the run measured
    (MIN_PASSES) and the rain drawn on every cabinet."""
    runs = _runs(std, tmp_path_factory, case)
    rows = []
    for r in runs:
        on, off = _line_room(r)
        rv = _rivals(r)
        rows.append(f"{_id(case)} {r.wd.name}: on the line over RECORDS_MAX {len(on)} passes, worst "
                    f"{max((x[1] for x in on), default='-')}, road points {sorted({x[2] for x in on}, key=str)}, the other players' "
                    f"cars on them {sorted({rv.get(x[0]) for x in on}, key=str)}; off the line {off}")
    _report(tmp_path_factory, rows)


@pytest.mark.parametrize("case", ALONE_CASES, ids=_ref_id)
def test_the_one_cabinet_reference_races_and_keeps_the_rain_s_room(std, tmp_path_factory, case):
    """Rulings A4-R6/R7: every one-cabinet reference (the NO LINK run of the case's course, direction, car and view on cabinet 0's
    line) races by the plan's rule, holds a cockpit view, and keeps the line's room at RECORDS_MAX but for its known one-cabinet misses,
    named by pass in ALONE_ROOM."""
    run = _alone(std, tmp_path_factory, case)
    laps, stay = _racing(run)
    on, off = _line_room(run)
    _report(tmp_path_factory, [f"alone {_ref_id(case)}: laps {laps}, longest stay {stay}; on the line over RECORDS_MAX "
                               f"{[(f, x) for f, x, _ in on]}; off the line {off}"])
    assert _not_racing(run) == [], (_ref_id(case), "does not race (ruling A4-R7)", _not_racing(run))
    if case[5] == "cockpit":
        _report(tmp_path_factory, [f"alone {_ref_id(case)}: out of the cockpit (frames from the green, frames away) {_view_held(run)}"])
    assert [f for f, _, _ in on] == ALONE_ROOM[_ref_id(case)], (_ref_id(case), "alone, on-line passes over RECORDS_MAX", on)


@pytest.fixture(scope="module")
def human(std, tmp_path_factory):
    """tests/test_link_car_mame.py's human rows and colour-body records (`human_rows`), read from this module's set."""
    from tests.test_link_car_mame import human_rows
    return human_rows(std, tmp_path_factory)


@pytest.mark.parametrize("case", FOUR_CARS, ids=_id)
def test_four_cabinets_show_the_others_in_the_settled_car(std, human, tmp_path_factory, case):
    """F-d with the linked car colours (the plan docs/superpowers/plans/2026-12-06-linked-car-colours.md, review focus 2; the suite
    fix: the swap rule this test imported went with task 3): the four cabinets at `vrtools link`'s default CAR COLORs (red, blue,
    green, yellow: `_cab`), all four different. From the green to the run's end, on every cabinet: the index the settled car's on
    every line; each cabinet drives car node - 1, its own car its entity 0 and the four humans its entities 0-3 (`_humans`); every
    human, its own car and the three others, holds the car's human row of its cabinet's colour, and the computer cars' rows are the
    NO LINK run's (`_check_models`): tests/test_link_car_mame.py's colour rule, there measured on two and four cabinets on Mountain."""
    from tests.test_link_car_mame import CAR_COLOR, _check_models, _humans, car_fields
    from vrtools.mame.session import DEFAULT_COLOURS
    runs = _runs(std, tmp_path_factory, case)
    ref = car_fields(_alone(std, tmp_path_factory, case))
    assert {i for i, f in ref} == {case[4]}, ("the NO LINK run's index", {i for i, f in ref})
    slots = sorted(node(r) - 1 for r in runs)
    assert slots == list(range(len(runs))), ("the cabinets' cars", slots)
    colours = [r.cell("green", CAR_COLOR) for r in runs]
    assert colours == list(DEFAULT_COLOURS[:len(runs)]) and len(set(colours)) == len(runs), ("the cabinets' CAR COLORs", colours)
    humans = _humans(runs)
    for r in runs:
        got = car_fields(r)
        assert {i for i, f in got} == {case[4]}, (r.wd.name, "the index", {i for i, f in got})
        assert sorted(humans[r.wd.name]) == list(range(len(runs))), (r.wd.name, "the humans' entities", humans[r.wd.name])
        _check_models(r, got, ref, humans[r.wd.name], human[0][case[4]])


@pytest.mark.parametrize("case", FOUR_CARS, ids=_id)
def test_the_start_clock_is_the_masters_record_times_the_cars_factor(std, tmp_path_factory, record_property, case):
    """F-e: on every cabinet the start clock (CLOCK 0x50116c just before the countdown's first step after the load: the keeper's,
    which every other cabinet copies) is round(C x the start time of the one-cabinet record at the master's level), C the settled
    car's clock factor (its field cell, the same on every cabinet), the record read from the built set (tests/test_link_records_mame)."""
    from tests.test_link_car_mame import _scaled
    from tests.test_link_records_mame import LEVEL, ONE_CABINET, _record
    from vrtools.arcade.cars import layout as cars_layout
    from vrtools.arcade.cars.field import F_CLOCK
    from vrtools.arcade.directory import decode_directory
    from vrtools.arcade.romset import RomSet
    runs = _runs(std, tmp_path_factory, case)
    master = next(r for r in runs if r.link_id == ring.MASTER)
    e = decode_directory(RomSet.from_zip(Path(std) / "vr.zip", verify=False))[case[1]]
    clock = {r.cell("green", cars_layout.FIELD + F_CLOCK, 4) for r in runs}
    assert len(clock) == 1, ("the clock factor differs", clock)
    want = _scaled(_record(std_rs(std), e, ONE_CABINET, master.cell("load", LEVEL))[:1], clock.pop())[0]
    starts = {r.wd.name: _start_clock(r) for r in runs}
    record_property("start_clock", (want, starts))
    assert starts == {r.wd.name: want for r in runs}, (want, starts)


def test_a_pack_of_four_repeats_no_picture(std, tmp_path_factory):
    """Finding F-a (ruling A4-R1 item 3): four cabinets on one line on Big Forest REVERSE in RAIN race in a pack (not a gate case: four
    autopilots on one line do not race by the plan's rule, so the racing rule is reported here, not asserted). Held: one race and the
    hard rules whole (`_hard`: the link, no picture repeated or dropped, the budget, the logic pass's caps) with Big Forest's skip rule
    (Pascal's second decision covers the pack): every list skipped a scenery cell. The lists skipped, the need and the stays reported."""
    runs = _runs(std, tmp_path_factory, PACK)
    _report(tmp_path_factory, [f"pack {r.wd.name}: racing {_racing(r)}; lists skipped "
                               f"{[(f.frame, f.skipped, f.need) for f in r.frames if f.skipped]}; worst need "
                               f"{max(f.need for f in r.frames)}" for r in runs if r.frames])
    raced = check_vote(runs, vote.FIELDS)
    assert (raced.entry, raced.direction, raced.weather, raced.car) == PACK[1:5], raced
    hard = _hard(runs, True, admit_skips=True)
    assert hard == {r.wd.name: [] for r in runs}, hard


def std_rs(std):
    from vrtools.arcade.romset import RomSet
    return RomSet.from_zip(Path(std) / "vr.zip", verify=False)


def _start_clock(run) -> int:
    """race_log.lua's clock just before the countdown's first step of one or two counts after the load (tests/test_cars_field_mame's
    `grant`)."""
    log = [(int(q[1]), int(q[10])) for q in (l.split() for l in open(run.wd / "race.txt"))
           if q and q[0] == "P" and len(q) == 12 and int(q[1]) >= run.frame_of("load")]
    start = next((log[i - 1][1] for i in range(1, len(log)) if 0 < log[i][1] < log[i - 1][1] <= log[i][1] + 2), None)
    assert start, (run.wd.name, "no countdown")
    return start
