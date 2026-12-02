"""Cars stage 4, in the running game (docs/superpowers/plans/2026-11-27-cars-stage-4-driving.md): each of the five cars drives in its own
way, measured headless on Big Forest as the F-1's baseline was ([D] §2, the stage plan §1): the automatic box, the gas held at 0 for
WAIT frames after the race start (the field leaves the grid), then floored. The F-1 is the normal build (index 0: autoplay answers CAR
SELECT by steering nothing); every other car its `--car` build.

Three runs a car (handling_log.lua's F lines, one a logic pass):
- "straight": no autopilot (the wheel centred), at BRAKE_AT km/h the gas lifted and the brake floored to a stop: the time from the first
  pass with the gas floored to the first at 200 km/h (the F-1 70'S: the value the stage measured, F170_T200, and the shortest of the
  five), the full braking's deceleration from 220 to 50 km/h;
- "lap": the autopilot (line 0), the clock held, LAP_SECONDS: the top speed HELD (the km/h the car spends the most race passes at among
  those within HELD_BAND of its fastest: the plateau of the long straights; Big Forest's slopes and the slipstream of a car ahead
  give stretches of a second to several seconds above it), a lap completed (its time recorded), no
  wall parked on (no PARKED_S seconds under PARKED_KMH after the first floor), the DRY frame limits; the PROTOTYPE's steering answers
  above 330 km/h (the plan §8);
- "rain": the RAIN limits run on the rain's room's own terms (the lead's ruling R1): test_pack_rate's run (`rain_run`: the
  autopilot on Island's scripted line from the boot through the start with the whole field, no wait, the clock held, its seconds),
  one per car, asserted as test_pack_rate asserts it with the 60 fps limits beside it: need at most 10 100 and no list skipped, at
  most 10 200 drawn, every pass under the rain's cap, no stale list, the overrun counter still. No excuse: a car over stays failing
  (its passes over and their road points are recorded). The wait above stays in the runs that measure 0 -> 200.
- "straight_nw": the "straight" run on the set built `--no-weather` with the cars (dispatch 9: a whole set too, CAR SELECT after
  COURSE DIRECTION; there the brake clamp's test and the grip base are the driving's own sites and the slide threshold's stub has no
  weather tests): each car's 0 -> 200 and full braking as on the normal set.
Every measure fails on a log that never reached what it measures. Needs MAME, VR_ROMDIR and VR_PS2_DISC (skips without them; FAILS
under VR_REQUIRE_REFERENCE_SETS=1). Nothing of the ROMs or the disc in this file."""
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

DISC = os.environ.get("VR_PS2_DISC")
JOBS = 4
HZ = 57.52416                            # the Model 1 screen's rate (a logic pass every second frame)
BIG_FOREST, ISLAND = 0, 3
WAIT = 900                               # frames of gas 0 after the race start (the recon's schedule)
BRAKE_AT = 220                           # km/h: gas 0 and brake 255 to a stop (the plan §9: under the straight's end for every car)
BRAKE_FROM, BRAKE_TO = 220, 50           # the deceleration measured between these speeds
STRAIGHT_SECONDS, LAP_SECONDS = 60, 200
HELD_BAND = 0.10
PARKED_KMH, PARKED_S = 40, 3.0
CARS = ("F-1", "F-1 70'S", "PROTOTYPE", "COUPE", "CLASSIC")
TOP = {"F-1": 328, "F-1 70'S": 313, "PROTOTYPE": 338, "COUPE": 328, "CLASSIC": 306}          # km/h (spec section 5)
T200 = {"F-1": 3.58, "PROTOTYPE": 4.90, "COUPE": 3.54, "CLASSIC": 3.54}                      # s
F170_T200 = 1.77                         # s: the F-1 70'S's 0 -> 200 as the stage measured it (dispatch 4: 1.773 s)
BRAKING = {"F-1": 101, "F-1 70'S": 106, "PROTOTYPE": 116, "COUPE": 101, "CLASSIC": 101}      # km/h per s
TOP_TOL, T200_TOL, BRAKING_TOL = 0.01, 0.05, 0.03


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, required_ps2_disc
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()


class DriveSession:
    def __init__(self, romset_zip: Path, base: Path, tmp_path_factory):
        from tests.pack_sets import built
        self.base = base
        self.sets = {c: built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC, car=None if c == "F-1" else c) for c in CARS}
        self._built = lambda c: built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC, weather=False, car=None if c == "F-1" else c)
        self.nw_sets, self.rain_frames = {}, {}
        self.runs, self.failed, self._lock = {}, {}, threading.Lock()

    def set_of(self, kind, car) -> Path:
        if kind != "straight_nw":
            return self.sets[car]
        with self._lock:
            if car not in self.nw_sets:
                self.nw_sets[car] = self._built(car)
        return self.nw_sets[car]

    def _make(self, key):
        from vrtools.arcade.course import course_entry_at, road_lines
        from vrtools.arcade.directory import decode_directory
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.romset import RomSet
        from vrtools.arcade.select import wheel_for
        from vrtools.mame.runner import LUA_DIR, run_mame, write_centreline
        kind, car = key
        wd = self.base / f"{kind}_{''.join(c for c in car.lower() if c.isalnum())}"
        wd.mkdir(parents=True, exist_ok=True)
        if kind == "rain":
            from tests.test_pack_rate import rain_run
            self.rain_frames[car] = rain_run(self.sets[car], wd, "island", False, extra_env={   # T5-R4: the game's state, the rain
                "VR_STALE_LOG": str(wd / "stale_list.txt"), "VR_HANDLING_LOG": str(wd / "h.txt"),
                "VR_EXTRA_LUA": f"{LUA_DIR / 'handling_log.lua'};{LUA_DIR / 'rain_count.lua'}",
                "VR_RAIN_COUNT_LOG": str(wd / "rain_count.txt")})
            (wd / "c.txt").unlink(missing_ok=True)
            return wd
        entry = BIG_FOREST
        env = {"VR_COURSE": "0", "VR_SNAPS": "", "VR_WHEEL": str(wheel_for(entry, PS2.menu)),
               "VR_HANDLING_LOG": str(wd / "h.txt"), "VR_EXTRA_LUA": str(LUA_DIR / "handling_log.lua")}
        if kind in ("straight", "straight_nw"):
            env["VR_HANDLING_ACT"] = f"at0,gas,0,0,{WAIT};kmh{BRAKE_AT},gas,0,0,600;kmh{BRAKE_AT},brake,255,0,600"
            seconds = STRAIGHT_SECONDS
        else:
            rs = RomSet.from_zip(self.sets[car] / "vr.zip", verify=False)
            d = decode_directory(rs)[BIG_FOREST]
            line = [(p.x, p.z) for p in road_lines(rs, course_entry_at(rs, d.bank, window_base=d.header_base))[0]]
            env.update({"VR_AUTOPILOT": str(write_centreline(wd / "line.csv", line)), "VR_COLLISION_LOG": str(wd / "c.txt"),
                        "VR_HOLD_CLOCK": "1", "VR_HANDLING_ACT": f"at0,gas,0,0,{WAIT}", "VR_FRAME_LOG": str(wd / "frames.txt"),
                        "VR_STALE_LOG": str(wd / "stale_list.txt"), "VR_RACE_LOG": str(wd / "race.txt"), "VR_RACE_LOG_FROM": "0"})
            seconds = LAP_SECONDS
        run_mame(LUA_DIR / "autoplay.lua", seconds, wd, self.set_of(kind, car), env=env, timeout=5400)
        (wd / "c.txt").unlink(missing_ok=True)
        return wd

    def prefetch(self, keys):
        def make(k):
            try:
                r = self._make(k)
            except Exception as e:                     # noqa: BLE001 (raised again by `run`)
                with self._lock:
                    self.failed[k] = e
                return
            with self._lock:
                self.runs[k] = r
        with ThreadPoolExecutor(JOBS) as ex:
            list(ex.map(make, [k for k in dict.fromkeys(keys) if k not in self.runs]))

    def run(self, kind, car) -> Path:
        key = (kind, car)
        if key in self.failed:
            raise AssertionError(f"the run {key} failed: {self.failed[key]!r}") from self.failed[key]
        if key not in self.runs:
            self.runs[key] = self._make(key)
        return self.runs[key]


_SESSION: dict = {}


@pytest.fixture
def drive(request, tmp_path_factory) -> DriveSession:
    if "s" not in _SESSION:
        from tests.reference_sets import required_romset_zip
        s = DriveSession(required_romset_zip(), tmp_path_factory.mktemp("cars_drive"), tmp_path_factory)
        keys = []
        for item in request.session.items:
            if item.module.__name__ != __name__ or not hasattr(item, "callspec"):
                continue
            kinds = getattr(item.function, "runs", ())
            cars = [item.callspec.params["car"]] if "car" in item.callspec.params else list(CARS)
            keys += [(k, c) for k in kinds for c in cars]
        s.prefetch(keys)
        _SESSION["s"] = s
    return _SESSION["s"]


def runs(*kinds):
    def mark(f):
        f.runs = kinds
        return f
    return mark


# ---- the measures ---------------------------------------------------------------------------------------------------------------
def _frames(wd: Path):
    from vrtools.mame.runner import parse_handling_log
    text = (wd / "h.txt").read_text()
    assert text.rstrip().endswith("END"), f"handling_log.lua did not finish in {wd}"
    log = parse_handling_log(wd / "h.txt")
    assert len(log.frames) > 500, (wd, len(log.frames))
    return log


def _floored(frames) -> int:
    """The index of the first race pass (mode 0x14) with the gas floored after the wait."""
    i = next((i for i, f in enumerate(frames) if f.rel > WAIT // 2 and f.mode == 0x14 and f.gas == 255), None)
    assert i is not None, "the gas was never floored in the race"
    assert all(f.kmh == 0 for f in frames[max(0, i - 20):i] if f.mode == 0x14), "the car moved before the gas was floored"
    return i


def time_to(frames, kmh: int) -> float:
    i0 = _floored(frames)
    hit = next((f for f in frames[i0:] if f.kmh >= kmh), None)
    assert hit is not None, f"the car never reached {kmh} km/h"
    return (hit.frame - frames[i0].frame) / HZ


def braking(frames) -> float:
    """km/h per second from the first pass at or under BRAKE_FROM to the first at or under BRAKE_TO, with the brake floored."""
    i0 = _floored(frames)
    bi = next((i for i in range(i0, len(frames)) if frames[i].brake == 255), None)
    assert bi is not None and frames[bi].kmh >= BRAKE_FROM, ("no full braking from above the measured range", bi and frames[bi].kmh)
    a = next(f for f in frames[bi:] if f.kmh <= BRAKE_FROM)
    b = next((f for f in frames[bi:] if f.kmh <= BRAKE_TO), None)
    assert b is not None, "the car never slowed to the measure's end"
    held = [f for f in frames[bi:] if a.frame <= f.frame <= b.frame]
    assert all(f.brake == 255 and f.gas == 0 for f in held), "the brake was not held through the measure"
    return (a.kmh - b.kmh) / ((b.frame - a.frame) / HZ)


def held_top(frames) -> int:
    """The km/h the car spends the most race passes at (after the first floor) among those within HELD_BAND of its fastest; it must
    be held for 4 s at least in all (the car reached a plateau)."""
    from collections import Counter
    seg = [f for f in frames[_floored(frames):] if f.mode == 0x14]
    fastest = max(f.kmh for f in seg)
    count = Counter(f.kmh for f in seg if f.kmh >= (1 - HELD_BAND) * fastest)
    top, n = max(count.items(), key=lambda kv: (kv[1], kv[0]))
    assert n * 2 >= 4 * HZ, ("no plateau: the top speed held for less than 4 s", top, n)
    return top


def lap_frames(log) -> tuple[int, int]:
    """The first whole lap after the start: the frames at which the player's lap counter reached 1 and 2."""
    ups = [(a.frame, b.lap) for a, b in zip(log.frames, log.frames[1:]) if b.lap != a.lap and b.mode == 0x14]
    ends = {lap: f for f, lap in ups}
    assert 1 in ends and 2 in ends, ("no whole lap completed", ups)
    return ends[1], ends[2]


def parked(frames) -> list[tuple[int, int]]:
    """Stretches (first frame, last frame) of PARKED_S seconds or more under PARKED_KMH in the race after the first floor."""
    seg = [f for f in frames[_floored(frames):] if f.mode == 0x14]
    out, start = [], None
    for f in seg + [None]:
        slow = f is not None and f.kmh < PARKED_KMH
        if slow and start is None:
            start = f
        elif not slow and start is not None:
            if prev.frame - start.frame >= PARKED_S * HZ:
                out.append((start.frame, prev.frame))
            start = None
        prev = f
    return out


def _limits(wd: Path, rain: bool, record_property) -> None:
    """The frame limits over the run's race stretch (the DRY lap runs); the worst values recorded before anything is asserted."""
    from tests.test_frame_rate import Run, _stale
    from tests.test_pack_rate import MARGIN_FLOOR, RECORDS_MAX
    from vrtools.arcade.budget import FRAME_BUDGET
    from vrtools.mame.framerate import DEADLINE_MS, RAIN_BUSY_MAX_MS
    r = Run(wd)
    st = r.stretch()
    assert r.green is not None and len(st) > 2000, (wd, r.green, len(st))
    cap = RAIN_BUSY_MAX_MS if rain else DEADLINE_MS
    over = [(f.frame, f.records) for f in st if f.records > RECORDS_MAX]
    record_property("worst_busy_us_need_records", (max(f.busy_us for f in st), max(f.need for f in st), max(f.records for f in st)))
    record_property("passes_over_records_max", (len(over), over[:10]))
    assert _stale(r) == [], ("stale lists", _stale(r)[:5])
    assert len({f.overrun for f in st}) == 1, ("the overrun counter moved", sorted({f.overrun for f in st}))
    assert all(not f.skipped for f in st), [f.frame for f in st if f.skipped][:5]
    assert max(f.need for f in st) <= FRAME_BUDGET - MARGIN_FLOOR, max(f.need for f in st)
    assert not rain or over == [], ("passes drawing more than the rain's room", len(over), over[:5])
    assert max(f.busy_us for f in st) < cap * 1000, max(f.busy_us for f in st)


# ---- the tests ------------------------------------------------------------------------------------------------------------------
@runs("straight")
@pytest.mark.parametrize("car", CARS)
def test_zero_to_200(drive, record_property, car):
    t = time_to(_frames(drive.run("straight", car)).frames, 200)
    record_property("t200_s", round(t, 3))
    if car == "F-1 70'S":
        want = F170_T200
    else:
        want = T200[car]
    assert abs(t - want) <= T200_TOL * want, (car, round(t, 3), want)


@runs("straight")
@pytest.mark.parametrize("car", ["F-1 70'S"])
def test_the_f1_70s_launches_quickest(drive, record_property, car):
    times = {c: time_to(_frames(drive.run("straight", c)).frames, 200) for c in CARS}
    record_property("t200_s", {c: round(t, 3) for c, t in times.items()})
    assert min(times, key=times.get) == car and all(times[car] < t for c, t in times.items() if c != car), times


@runs("straight")
@pytest.mark.parametrize("car", CARS)
def test_full_braking(drive, record_property, car):
    rate = braking(_frames(drive.run("straight", car)).frames)
    record_property("braking_kmh_s", round(rate, 2))
    assert abs(rate - BRAKING[car]) <= BRAKING_TOL * BRAKING[car], (car, round(rate, 2), BRAKING[car])


@runs("lap")
@pytest.mark.parametrize("car", CARS)
def test_top_speed(drive, record_property, car):
    top = held_top(_frames(drive.run("lap", car)).frames)
    record_property("top_kmh", top)
    assert abs(top - TOP[car]) <= TOP_TOL * TOP[car], (car, top, TOP[car])


@runs("lap")
@pytest.mark.parametrize("car", CARS)
def test_the_autopilot_laps_big_forest(drive, record_property, car):
    log = _frames(drive.run("lap", car))
    a, b = lap_frames(log)
    lap = [f for f in log.frames if a <= f.frame <= b]
    record_property("lap_s", round((b - a) / HZ, 2))
    record_property("lap_top_kmh", max(f.kmh for f in lap))
    assert parked(log.frames) == [], ("parked on a wall", parked(log.frames))


@runs("lap")
@pytest.mark.parametrize("car", CARS)
def test_dry_frame_limits(drive, record_property, car):
    _limits(drive.run("lap", car), False, record_property)


@runs("rain")
@pytest.mark.parametrize("car", CARS)
def test_rain_frame_limits(drive, record_property, car):
    """Ruling R1: test_pack_rate's frames (the race's load on, its own pass excepted), the 60 fps limits on every pass, never marked:
    no list skipped, the need, no stale list, the overrun counter, the rain's cap. Cars stage 5 (the lead's ruling T5-R4): the rain's
    room is test_rain_rains_room; the passes over it are still recorded here with the car's road point (race_log's P lines)."""
    from tests.test_frame_rate import Run, _stale
    from tests.test_pack_rate import MARGIN_FLOOR, RECORDS_MAX
    from vrtools.arcade.budget import FRAME_BUDGET
    from vrtools.mame.framerate import RAIN_BUSY_MAX_MS
    wd = drive.run("rain", car)
    frames = drive.rain_frames[car]
    assert len(frames) > 2000, (car, len(frames))
    place = {int(p[1]): int(p[7]) for p in (l.split() for l in open(wd / "race.txt")) if p and p[0] == "P"}
    over = [(f.frame, f.records, place.get(f.frame)) for f in frames if f.records > RECORDS_MAX]
    record_property("need_records_busy_max", (max(f.need for f in frames), max(f.records for f in frames),
                                              max(f.busy_us for f in frames)))
    record_property("over_records_max_frame_records_road_point", (len(over), over[:20]))
    r = Run(wd)
    skipped = [f.frame for f in frames if f.skipped]
    assert skipped == [] and {f.budget for f in frames} == {FRAME_BUDGET}, (car, skipped[:5])
    assert max(f.need for f in frames) <= FRAME_BUDGET - MARGIN_FLOOR, (car, "the scenery's margin", max(f.need for f in frames))
    assert _stale(r) == [], ("stale lists", _stale(r)[:5])
    assert len({f.overrun for f in frames}) == 1, ("the overrun counter moved", sorted({f.overrun for f in frames}))
    assert max(f.busy_us for f in frames) < RAIN_BUSY_MAX_MS * 1000, max(f.busy_us for f in frames)


@runs("rain")
@pytest.mark.parametrize("car", CARS)
def test_rain_rains_room(drive, record_property, car):
    """The lead's ruling T5-R4 (cars stage 5), split from test_rain_frame_limits so that nothing here can hide a 60 fps limit: the
    rain's room (at most 10 200 records drawn, test_pack_rate's number) over the same frames: the F-1 (index 0, what v0.5 is) on every
    pass, as test_pack_rate writes it; a car on the passes on the racing line (tests/cars_rules.py: the game's spin-out, crash or
    off-course state and RECOVER passes after it); off the racing line the passes over are recorded, the owner having answered
    "accept" to thinner rain off the racing line, as v0.5 does."""
    from tests import cars_rules as R
    from tests.test_pack_rate import RECORDS_MAX
    wd = drive.run("rain", car)
    frames = drive.rain_frames[car]
    assert len(frames) > 2000, (car, len(frames))
    passes = [f.frame for f in frames]
    records = {f.frame: f.records for f in frames}
    gated, off = R.room(passes, records, R.incidents(wd, passes), RECORDS_MAX, index0=car == "F-1")
    rp = R.road_points(wd)
    record_property("off_line_over", R.recorded(passes, records, wd, rp, off))
    record_property("on_line_over", R.recorded(passes, records, wd, rp, gated))
    assert R.rain_drawn(wd), (car, "no rain count logged")
    assert gated == [], (car, "the rain's room on the racing line", len(gated), [(f, records[f], rp.get(f)) for f in gated][:5])


@runs("straight_nw")
@pytest.mark.parametrize("car", CARS)
def test_a_set_without_the_weather_drives_each_car(drive, record_property, car):
    """Dispatch 9: in the set built `--no-weather` with the cars, each car's 0 -> 200 and full braking are its targets (as on the
    normal set: test_zero_to_200, test_full_braking)."""
    fr = _frames(drive.run("straight_nw", car)).frames
    t, rate = time_to(fr, 200), braking(fr)
    record_property("t200_s_braking_kmh_s", (round(t, 3), round(rate, 2)))
    want = F170_T200 if car == "F-1 70'S" else T200[car]
    assert abs(t - want) <= T200_TOL * want, (car, round(t, 3), want)
    assert abs(rate - BRAKING[car]) <= BRAKING_TOL * BRAKING[car], (car, round(rate, 2), BRAKING[car])


@runs("lap")
@pytest.mark.parametrize("car", ["PROTOTYPE"])
def test_the_prototype_steers_above_330(drive, record_property, car):
    """The plan §8: above the F-1's top speed the steering still answers: of the consecutive passes over 330 km/h with the wheel
    turned (the lateral demand L nonzero), at least three quarters turn the car's yaw the way L asks for (the same sign)."""
    fr = [f for f in _frames(drive.run("lap", car)).frames if f.mode == 0x14]
    fast = [(a, b) for a, b in zip(fr, fr[1:]) if a.kmh > 330 and b.kmh > 330 and b.frame - a.frame <= 2]
    turned = [(a, b) for a, b in fast if a.lat != 0]
    answered = [(a, b) for a, b in turned if ((b.yaw - a.yaw + 0x8000) % 0x10000 - 0x8000) * a.lat > 0]
    record_property("passes_over_330_turned_answered", (len(fast), len(turned), len(answered)))
    assert len(fast) > 50 and len(turned) > 10 and 4 * len(answered) >= 3 * len(turned), (len(fast), len(turned), len(answered))
