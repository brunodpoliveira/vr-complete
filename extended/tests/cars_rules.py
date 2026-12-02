"""Cars stage 5, the lead's rulings (`.superpowers/sdd/2026-11-27-ps2-cars/task-5-rulings.md`): two rules shared by the cars' MAME
tests, kept here (beside `rain_run`'s users, not inside tests/test_pack_rate.py's own gate) and tested without MAME
(tests/test_cars_rules.py).

THE RACING LINE (T5-R4). The owner's decision on the rain's room off the racing line: the lead asked, in full, "The rain question
(accept thinner rain off the racing line, as v0.5 does) is still open for when you want to answer it."; the owner answered exactly:
"accept". A pass is OFF the racing line when, by the game's own state, the spin-out state
(+0x6c) or the crash state (+0x56) is on in that pass, or the car is off-course in that pass (0x50115c), or one of those was on within
the RECOVER passes before it (the lead's limit: a car still turned or slow from an incident).

THE PLACE EXCUSE (the cockpit view's limits; the whole-branch review's I2, the lead's resolution 10). A car's pass over a limit
is excused when its road point lies within PARK_NEAR road points of a place where v0.5's control run of the same key is over that
limit itself (`place_excused`). Not for `need` (the records a pass needs, at most 10 100): no run of the last batches needed the
excuse (0 excused passes in every batch, the counts in the fix report), so a car's pass over it fails wherever it is. For `records`
(the rain's room, 10 200 drawn in RAIN) only up to the frame's budget (FRAME_BUDGET, 10 500): a pass near such a place that draws
more is the gate's, not excused. Nothing kinematic: a car sliding
without the game's spin-out state is ON the line. Every other pass is on the racing line. Index 0 (the F-1, what v0.5 is) is gated
on every pass, as tests/test_pack_rate.py writes it: no rule of this module applies to it.

THE GRANT (T5-R2). The clock the game grants a race: its start time (the clock once the load's pass is over) and each extension the
game adds (a checkpoint passed: the checkpoint counter's step). race_log.lua logs the clock at frame ends; the game takes one count a
logic frame (every other frame), and the frame in which an extension is added may also hold that count, so the logged rise is the
extension less 0 or 1. `exact_extensions` puts that count back from the count's own rhythm (the nearest frame before it holding a
plain countdown step gives the parity); `grant_problems` then compares a car's grant with round(C x the F-1's), the build's own
rounding (`field.scaled_word`), exactly."""
from __future__ import annotations

from vrtools.arcade.budget import FRAME_BUDGET

RECOVER = 120                          # passes (two seconds): the lead's limit after an incident
PLACE_EXCUSE = {"need": None, "records": FRAME_BUDGET}   # per limit: the most a pass excused by its place may reach (None: no excuse)


def place_excused(limit: str, value: int, road_point: int | None, spots: set[int], points: int, near: int) -> bool:
    """THE PLACE EXCUSE: True when a pass over `limit` ("need" or "records") at `road_point` (None: not logged) with `value` is
    excused: the limit has an excuse (PLACE_EXCUSE), `value` is within its bound, and `road_point` lies within `near` road points,
    either way round the lap of `points` road points, of one of `spots` (where the control run is over the limit itself)."""
    bound = PLACE_EXCUSE[limit]
    if bound is None or value > bound or road_point is None:
        return False
    return any(min((road_point - x) % points, (x - road_point) % points) <= near for x in spots)


def off_line(passes: list[int], incident: dict[int, bool], recover: int = RECOVER) -> set[int]:
    """The passes (frames, in order) off the racing line: an incident (the game's spin-out, crash or off-course state, `incident`
    by frame, missing = none) in that pass or in one of the `recover` passes before it."""
    out, last = set(), None
    for i, f in enumerate(passes):
        if incident.get(f):
            last = i
        if last is not None and i - last <= recover:
            out.add(f)
    return out


def room(passes: list[int], records: dict[int, int], incident: dict[int, bool], limit: int, index0: bool,
         recover: int = RECOVER) -> tuple[list[int], list[int]]:
    """(the passes over `limit` that are gated, those recorded): index 0 gates every pass; a car gates the passes on the racing line
    and records the ones off it."""
    over = [f for f in passes if records[f] > limit]
    if index0:
        return over, []
    off = off_line(passes, incident, recover)
    return [f for f in over if f not in off], [f for f in over if f in off]


def exact_extensions(log: list[tuple[int, int, int]], after: int) -> list[tuple[int, int, int]]:
    """From race_log's (frame, clock, checkpoints) in frame order: (frame, checkpoint count, the extension the game added) for every
    checkpoint step after frame `after`. The logged rise plus the countdown's count when that frame holds one: a frame holds one when
    it is an even number of frames after the nearest earlier frame whose clock fell by exactly one with no checkpoint passed."""
    out = []
    for i in range(1, len(log)):
        f, c, k = log[i]
        if f <= after or k != log[i - 1][2] + 1:
            continue
        rise = c - log[i - 1][1]
        step = next((log[j][0] for j in range(i - 1, max(0, i - 16), -1)
                     if log[j][1] == log[j - 1][1] - 1 and log[j][2] == log[j - 1][2]), None)
        held = step is not None and (f - step) % 2 == 0
        out.append((f, k, rise + (1 if held else 0)))
    return out


def scaled(v: int, fixed: int) -> int:
    """The build's rounding of a clock word by the factor in 16.16 (cars/field.py's `scaled_word`)."""
    return (v * fixed + 0x8000) >> 16


def grant_problems(car_start: int, car_ext: list[int], f1_start: int, f1_ext: list[int], fixed: int) -> list:
    """What differs between a car's grant and round(C x the F-1's): the start, each extension by its order, and a race with fewer
    extensions than the F-1's."""
    bad = []
    if car_start != scaled(f1_start, fixed):
        bad.append(("start", car_start, scaled(f1_start, fixed)))
    if len(car_ext) < len(f1_ext):
        bad.append(("extensions", len(car_ext), "fewer than the F-1's", len(f1_ext)))
    for n, (a, b) in enumerate(zip(car_ext, f1_ext), start=1):
        if a != scaled(b, fixed):
            bad.append((f"extension {n}", a, scaled(b, fixed)))
    return bad


def pit_extensions(ext: list[tuple[int, int, int]]) -> list[tuple[int, int, int]]:
    """The pit lane's extensions among `exact_extensions`: the lane's own checkpoint (0xfea42f) comes within 4 frames before the line's
    (two steps of the counter that close)."""
    return [a for a, b in zip(ext, ext[1:]) if 0 < b[0] - a[0] <= 4]


def incidents(wd, passes: list[int]) -> dict[int, bool]:
    """By pass (frame): the game's spin-out or crash state on (handling_log.lua's h.txt, its pass at or before the frame) or the car
    off-course (race_log.lua's P line of that frame, 0x50115c nonzero). AssertionError when h.txt did not finish."""
    from pathlib import Path
    from vrtools.mame.runner import parse_handling_log
    wd = Path(wd)
    text = (wd / "h.txt").read_text()
    assert text.rstrip().endswith("END"), f"handling_log.lua did not finish in {wd}"
    h = [(f.frame, bool(f.spinout or f.crash)) for f in parse_handling_log(wd / "h.txt").frames]
    off = {}
    for line in open(wd / "race.txt"):
        q = line.split()
        if q and q[0] == "P" and len(q) == 12:
            off[int(q[1])] = int(q[11]) != 0
    assert off, f"race_log.lua wrote no P line with the off-course field in {wd}: the off-course part of the rule would go unread"
    out, j, state = {}, 0, False
    for f in passes:
        while j < len(h) and h[j][0] <= f:
            state = h[j][1]
            j += 1
        out[f] = state or off.get(f, False)
    return out


def rain_drawn(wd) -> dict[int, int]:
    """By frame: the records the rain drew (rain_count.lua's K lines); {} when the run has no such log."""
    from pathlib import Path
    p = Path(wd) / "rain_count.txt"
    if not p.exists():
        return {}
    return {int(q[1]): int(q[3]) - int(q[2]) for q in (l.split() for l in open(p)) if q and q[0] == "K"}


def recorded(passes: list[int], records: dict[int, int], wd, frames_rp: dict[int, int], over: list[int]) -> dict:
    """What a test records of over passes: their count, road points, the worst records and the rain drawn at it (measured)."""
    if not over:
        return {"passes": 0}
    rain = rain_drawn(wd)
    w = max(over, key=lambda f: records[f])
    return {"passes": len(over), "road_points": sorted({frames_rp.get(f) for f in over if frames_rp.get(f) is not None}),
            "worst_records": records[w], "rain_at_worst": rain.get(w)}


def road_points(wd) -> dict[int, int]:
    from pathlib import Path
    return {int(q[1]): int(q[7]) for q in (l.split() for l in open(Path(wd) / "race.txt")) if q and q[0] == "P" and len(q) == 12}


MIN_PASSES = 300                       # the passes a run must hold from the race's first logic frame (the frame-limit tests' own)


def room_breaches(passes: int, rain_logged: bool, over: list[tuple[int, int, int | None]],
                  listed: tuple[int, tuple[int, int], int] | None) -> list:
    """Fix round 1 (Important 1): what must hold in a rain's-room case whatever the owner decides, raised by the tests with
    `pytest.fail` so that no xfail marker can hide it. `passes`: the run's passes measured; `rain_logged`: rain_count.lua's log holds
    K lines; `over`: the on-line passes over the room as (frame, records, road point or None); `listed`: the case's entry of
    ROOM_ON_LINE (count, (first, last road point), the most records), None for a case not listed. A listed case's measured passes
    must stay within its entry (the runs are deterministic: the entry is what was measured, so the bound is exact); an unlisted
    case's passes over are the gate's own assert, not a breach."""
    out = []
    if passes < MIN_PASSES:
        out.append(("too few passes", passes))
    if not rain_logged:
        out.append(("no rain count logged",))
    if listed is not None and over:
        count, (first, last), most = listed
        if len(over) > count:
            out.append(("more passes over on the racing line than listed", len(over), count))
        away = [o for o in over if o[2] is None or not first <= o[2] <= last]
        if away:
            out.append(("passes over away from the listed road points", (first, last), away[:5]))
        top = max(o[1] for o in over)
        if top > most:
            out.append(("more records than listed", top, most))
    return out


def room_gate(label: str, passes: int, rain_logged: bool, over: list, listed, what: str = "the rain's room on the racing line"):
    """A rain's-room case after its measure: every breach of `room_breaches` raised with pytest.fail (an xfail marker taking only
    AssertionError cannot hide it), then the gate's own assert, alone: no pass over on the racing line."""
    import pytest
    breaches = room_breaches(passes, rain_logged, over, listed)
    if breaches:
        pytest.fail(f"{label}: {breaches}")
    assert over == [], (what, label, over[:5], len(over))


def room_params(cars, keys, listed: dict, reason: str) -> list:
    """The rain's-room tests' (car, case name) parameters: an xfail marker (strict=False, raises=AssertionError: the gate's own
    assert only) on exactly the cases ROOM_ON_LINE (`listed`: car -> {case name: entry}) lists, nothing on any other."""
    import pytest
    return [pytest.param(c, k, marks=pytest.mark.xfail(strict=False, raises=AssertionError, reason=reason), id=f"{c}-{k}")
            if k in listed.get(c, {}) else pytest.param(c, k, id=f"{c}-{k}") for c in cars for k in keys]
