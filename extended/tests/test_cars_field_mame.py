"""Cars stage 5, in the running game (docs/superpowers/plans/2026-11-27-cars-stage-5-field.md): with each of the five cars the
opponents' pace and the race clock follow the car. The F-1 is the normal build (index 0: autoplay answers CAR SELECT by steering
nothing), every other car its `--car` build; each car's own race by the test autopilot (the lead's resolution 4), level 0.

Runs (race_log.lua's P and O lines, handling_log.lua's F and L lines):
- "race", per car and course (Big Forest, Island, Mountain, Beltway: the autopilot's line and lookahead as tests/test_pack_rate.py's,
  Big Forest its line 0): from the boot with the whole field, the clock held (frame_rate.lua's VR_HOLD_CLOCK: back to 60 s below 30
  s), RACE_SECONDS: the race's five laps, the goal and the drive after it to the attract. The clock as the game would have run it
  (`free_clock`: the logged clock less every hold's top-up) gives the margin at the goal.
- "rain", per car: tests/test_pack_rate.py's own RAIN run (`rain_run`, Island, the clock held), handling_log beside it.
- "race_nw": the "race" on the set built `--no-weather` with the cars, in the COUPE on Island (resolution 7).

- "pit", the F-1 and the CLASSIC (PIT_CAR) on Island: tests/test_cars_slots_mame.py's pit run (test_pack_gates' gate c path on Island:
  the pit lane on its laps), the clock held (T5-R2: the pit lane's extension in a car's race).
- "after" / "after_nw" (fix round 1, Important 2): two games in one session on the normal build (CAR SELECT in; "after_nw" the
  set built --no-weather), Island: a CLASSIC game, the clock NOT held, ended by time over (AFTER), a coin and START in its results
  (next_game.lua), the next game in the F-1 or the F-1 70'S from there; or (the final fix wave, "goal") an F-1 70'S game with the
  clock held to the goal, then the F-1. In every such run the game passes through the attract's
  opening (mode 0x02, then 0x03, whose load writes the time record pointer again) before the next game's course select, so the
  second game's grant alone could not tell the put-back from its absence (6ffc004's game side measured the same grant); the
  pointer is asserted directly too: the game's record again inside the end modes, and at the attract's opening.

What is asserted, as the lead ruled (`.superpowers/sdd/2026-11-27-ps2-cars/task-5-rulings.md`; each fails on a run that never
reached what it measures):
- T5-R1: the race reaches the goal (the lap counter at the race's laps, the goal's modes after it), the drive after the goal runs (the
  car the game's AI drives, mode 0x1a: no PARKED_S seconds under PARKED_KMH, no crash or spin-out still running when it ends) and the
  results follow. The clock is held: the test autopilot runs out of v0.5's own level-0 clock with the F-1 itself (Big Forest in the
  4th lap, Island in the 5th, Mountain in the 3rd, Beltway in the 2nd, measured with the clock not held), so "inside the clock" is
  judged on the owner's drive. The free-clock margin at the goal is recorded (the F-1's beside it).
- T5-R2: the clock follows the car exactly: the start time and each extension the game adds in the car's race equal round(C x the
  F-1's at the same checkpoint) (`cars_rules`: the logged rise with the countdown's count put back; a race with fewer extensions than
  the F-1's fails); the pit lane's extension likewise in the PIT_CAR's pit run. The time over grant (to the F-1's) and the race's
  incidents (the game's spin-outs and crashes, the time under 80 km/h) are recorded.
- T5-R3: the field's leader's lead over the player at each of the player's lap ends is recorded (the F-1's beside it), not asserted:
  inside one F-1 run it moves by more than a 15 % tolerance (Mountain 87 then 128; on Beltway the field pulls away 102-131 a lap), and
  the first lap holds the standing start; the pace's final values are the owner's drive's (spec section 6).
- DRY, every course: each opponent's base performance (+0x3c) is the car's `pace` times the F-1's run's, and its working performance
  (+0x48) is most often that base (the straights);
- RAIN: the base the car's pace times the F-1's RAIN run's, the working performance most often 0.97 x the base (the F-1's wet factor x
  the car's); the 60 fps limits on every pass (test_rain_frame_limits); the rain's room (T5-R4, test_rain_rains_room): the F-1 on
  every pass as tests/test_pack_rate.py writes it; a car on the passes on the racing line (`cars_rules.room`; off it recorded: the
  owner's word on thinner rain off the racing line, "accept");
- a car faster than the F-1: its field's leader runs faster than the F-1's field's leader (the force table no longer ends at 327
  km/h); the speeds and laps recorded;
- the `--no-weather` set: the COUPE's race reaches the goal, its grant is round(C x the F-1's) and its field runs at its pace.
Needs MAME, VR_ROMDIR and VR_PS2_DISC (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1). Nothing of the ROMs or the disc
in this file."""
import os
import shutil
import struct
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

DISC = os.environ.get("VR_PS2_DISC")
JOBS = 4
HZ = 57.52416
CARS = ("F-1", "F-1 70'S", "PROTOTYPE", "COUPE", "CLASSIC")
COURSES = {"bigforest": (0, 0, None), "island": (3, 0, 6), "mountain": (4, 0, 6), "beltway": (5, 6, 3)}
RACE_SECONDS = {"bigforest": 560, "island": 520, "mountain": 560, "beltway": 640}
LAPS = 5                                 # the PS2 Tracks set's races (the lap counter's last value at the goal)
PIT_CAR, PIT_MORE = "CLASSIC", 60          # T5-R2's one car on one course; the pit run's seconds beyond test_pit_build's (slots')
SLOW_KMH = 80                              # the time under this speed is recorded with a race's incidents
PARKED_KMH, PARKED_S = 40, 3.0
RACE, GOAL, DRIVE_ON = 0x14, 0x15, 0x1A        # the race; the goal's first mode; the drive after the goal
RESULTS = (0x16, 0x1B, 0x1C)                   # the results' modes after the drive (the time, the record test, the results)
HOLD_LOW, HOLD_TO = 960, 1920            # frame_rate.lua's hold: below 30 s, back to 60 s (1/32 s)
WET = 0.97                               # weather.tune.HandlingTune().opponents
# Fix round 1 (Important 2), the time record pointer's put-back: seq -> (the first game's car index, the second game's, clock_out.lua's
# frames after the race start (None: the clock runs out on its own), the run's seconds). "tover": the CLASSIC (clock 1.164) ended
# early by time over, then the F-1; "end": the CLASSIC to its own time over, then the F-1 70'S (clock 0.9925); "tover" on the set
# built --no-weather too ("after_nw"). The final fix wave (the deferred Task 5 item): "goal": the F-1 70'S (the quickest on Island)
# with its clock held (frame_rate.lua's VR_HOLD_CLOCK, as the "race" runs: AFTER_HELD) so that the autopilot reaches the goal, the
# drive after it and the results, then the F-1: the common ending for a good player.
AFTER = {"tover": (4, 0, 200, 170), "end": (4, 1, None, 290), "goal": (1, 0, None, 520)}
AFTER_HELD = {"goal"}                    # the sequences whose first game ends at the goal (the clock held), not by time over
AFTER_EXTENSIONS = 4                     # the second game reaches at least this many extensions (an empty window fails)


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, required_ps2_disc
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()


def _slug(s: str) -> str:
    return "".join(c for c in s.lower() if c.isalnum())


class FieldSession:
    def __init__(self, romset_zip: Path, base: Path, tmp_path_factory):
        from tests.pack_sets import built
        self.base = base
        self._built = lambda c, weather=True: built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC, weather=weather,
                                                    car=None if c == "F-1" else c)
        self.sets, self.runs, self.failed, self._lock = {}, {}, {}, threading.Lock()
        self.rain_frames = {}

    def set_of(self, car: str, weather: bool = True) -> Path:
        with self._lock:
            if (car, weather) not in self.sets:
                self.sets[car, weather] = self._built(car, weather)
        return self.sets[car, weather]

    def _make(self, key):
        from vrtools.arcade.course import course_entry_at, road_lines
        from vrtools.arcade.directory import decode_directory
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.romset import RomSet
        from vrtools.arcade.select import wheel_for
        from vrtools.mame.runner import LUA_DIR, run_mame, write_centreline
        kind, car, course = key
        wd = self.base / f"{kind}_{_slug(car)}_{course}"
        wd.mkdir(parents=True, exist_ok=True)
        hlog = {"VR_EXTRA_LUA": str(LUA_DIR / "handling_log.lua"), "VR_HANDLING_LOG": str(wd / "h.txt")}
        if kind == "rain":
            from tests.test_pack_rate import rain_run
            self.rain_frames[car] = rain_run(self.set_of(car), wd, "island", False, extra_env={
                "VR_STALE_LOG": str(wd / "stale_list.txt"), "VR_HANDLING_LOG": str(wd / "h.txt"),
                "VR_EXTRA_LUA": f"{LUA_DIR / 'handling_log.lua'};{LUA_DIR / 'rain_count.lua'}",
                "VR_RAIN_COUNT_LOG": str(wd / "rain_count.txt")})
            (wd / "c.txt").unlink(missing_ok=True)
            return wd
        if kind == "pit":
            return self._pit(wd, car)
        if kind in ("after", "after_nw"):
            return self._after(wd, course, weather=kind == "after")
        set_dir = self.set_of(car, weather=kind != "race_nw")
        entry, li, look = COURSES[course]
        rs = RomSet.from_zip(set_dir / "vr.zip", verify=False)
        d = decode_directory(rs)[entry]
        line = [(p.x, p.z) for p in road_lines(rs, course_entry_at(rs, d.bank, window_base=d.header_base))[li]]
        (wd / "points.txt").write_text(str(len(line)))
        env = {"VR_COURSE": "0", "VR_SNAPS": "", "VR_WHEEL": str(wheel_for(entry, PS2.menu)),
               "VR_AUTOPILOT": str(write_centreline(wd / "line.csv", line)), "VR_HOLD_CLOCK": "1",
               "VR_COLLISION_LOG": str(wd / "c.txt"),                    # the autopilot reads the player's place from it
               "VR_RACE_LOG": str(wd / "race.txt"), "VR_RACE_LOG_FROM": "0", "VR_RACE_CARS_TO": str(10 ** 7), **hlog}
        if look:
            env["VR_AUTOPILOT_LOOKAHEAD"] = str(look)
        run_mame(LUA_DIR / "autoplay.lua", RACE_SECONDS[course], wd, set_dir, env=env, timeout=7200)
        (wd / "c.txt").unlink(missing_ok=True)
        return wd

    def _after(self, wd: Path, seq: str, weather: bool) -> Path:
        """Fix round 1 (Important 2): two games in one session on the normal build (CAR SELECT in; `weather` False: the set built
        `--no-weather`), Island, the autopilot on its line: the first game in AFTER[seq]'s first car (the clock NOT held: ended by
        time over, early through clock_out.lua or at the clock's own end; a sequence of AFTER_HELD: the clock held, ended at the
        goal), a coin and START in its results (next_game.lua), the second game in the second car from there, driven on."""
        from vrtools.arcade.cars import layout
        from vrtools.arcade.course import course_entry_at, road_lines
        from vrtools.arcade.directory import decode_directory
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.romset import RomSet
        from vrtools.arcade.select import wheel_for
        from vrtools.mame.runner import LUA_DIR, run_mame, write_centreline
        first, second, tover, seconds = AFTER[seq]
        set_dir = self.set_of("F-1", weather=weather)
        entry, li, look = COURSES["island"]
        rs = RomSet.from_zip(set_dir / "vr.zip", verify=False)
        d = decode_directory(rs)[entry]
        line = write_centreline(wd / "line.csv", [(p.x, p.z) for p in road_lines(rs, course_entry_at(rs, d.bank,
                                                                                                    window_base=d.header_base))[li]])
        lua = [str(LUA_DIR / "next_game.lua")] + ([str(LUA_DIR / "clock_out.lua")] if tover else [])
        wheel = wheel_for(entry, PS2.menu)
        env = {"VR_COURSE": "0", "VR_SNAPS": "", "VR_WHEEL": str(wheel), "VR_AUTOPILOT": str(line),
               "VR_AUTOPILOT_LOOKAHEAD": str(look), "VR_COLLISION_LOG": str(wd / "c.txt"), "VR_RACE_LOG": str(wd / "race.txt"),
               "VR_RACE_LOG_FROM": "0", "VR_NEXT_LOG": str(wd / "next.txt"), "VR_NEXT_LINE": str(line),
               "VR_NEXT_GAME": f"{wheel}:0:0:{'R' * second}", "VR_CAR_BYTE": f"{layout.CAR_BYTE:x}",
               "VR_CAR_PATH": "R" * first, "VR_EXTRA_LUA": ";".join(lua)}
        if tover:
            env["VR_CLOCK_OUT"] = str(tover)
        if seq in AFTER_HELD:
            env["VR_HOLD_CLOCK"] = "1"
        run_mame(LUA_DIR / "autoplay.lua", seconds, wd, set_dir, env=env, timeout=7200)
        (wd / "c.txt").unlink(missing_ok=True)
        return wd

    def _pit(self, wd: Path, car: str) -> Path:
        """tests/test_cars_slots_mame.py's pit run (test_pack_gates' gate c path: Island's line 6 with the pit lane spliced in, the
        clock held, PIT_SECONDS + PIT_MORE), the race log beside it."""
        from tests.reference_sets import required_romset_zip
        from tests.test_pit_build import SECONDS as PIT_SECONDS
        from vrtools.arcade import tencourse as T
        from vrtools.arcade.course import course_entry_at, road_lines
        from vrtools.arcade.directory import decode_directory
        from vrtools.arcade.pack import ISLAND as ISLAND_PLAN, PS2
        from vrtools.arcade.romset import RomSet
        from vrtools.arcade.select import wheel_for
        from vrtools.convert import ps2course as PC
        from vrtools.mame.pitpaths import normal_pit_path
        from vrtools.mame.runner import LUA_DIR, run_mame, write_centreline
        from vrtools.ps2.course import load_from_disc
        from vrtools.ps2.disc import Ps2Disc
        set_dir = self.set_of(car)
        rs = RomSet.from_zip(set_dir / "vr.zip", verify=False)
        entry = COURSES["island"][0]
        d = decode_directory(rs)[entry]
        line6 = [(p.x, p.z) for p in road_lines(rs, course_entry_at(rs, d.bank, window_base=d.header_base))[6]]
        conv = PC.convert(load_from_disc(Ps2Disc(DISC), ISLAND_PLAN.index),
                          PC.Frame.for_host(RomSet.from_zip(required_romset_zip()), T.HOST_OF_BANK[ISLAND_PLAN.bank]), pit=True)
        env = {"VR_COURSE": "0", "VR_SNAPS": "", "VR_WHEEL": str(wheel_for(entry, PS2.menu)), "VR_COLLISION_LOG": str(wd / "c.txt"),
               "VR_AUTOPILOT": str(write_centreline(wd / "line.csv", normal_pit_path(line6, conv.pit.line))),
               "VR_PIT_LOG": str(wd / "pit.txt"), "VR_HOLD_CLOCK": "1", "VR_RACE_LOG": str(wd / "race.txt"), "VR_RACE_LOG_FROM": "0"}
        run_mame(LUA_DIR / "autoplay.lua", PIT_SECONDS + PIT_MORE, wd, set_dir, env=env, timeout=5400)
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
        keys = [k for k in dict.fromkeys(keys) if k not in self.runs]
        for c in dict.fromkeys(k[1] for k in keys):    # the sets first, one build at a time (pack_sets' lock)
            self.set_of(c)
        with ThreadPoolExecutor(JOBS) as ex:
            list(ex.map(make, keys))

    def run(self, kind, car, course="island") -> Path:
        key = (kind, car, course)
        if key in self.failed:
            raise AssertionError(f"the run {key} failed: {self.failed[key]!r}") from self.failed[key]
        if key not in self.runs:
            self.runs[key] = self._make(key)
        return self.runs[key]


_SESSION: dict = {}


@pytest.fixture
def field(request, tmp_path_factory) -> FieldSession:
    if "s" not in _SESSION:
        from tests.reference_sets import required_romset_zip
        s = FieldSession(required_romset_zip(), tmp_path_factory.mktemp("cars_field"), tmp_path_factory)
        keys = []
        for item in request.session.items:
            if item.module.__name__ != __name__ or not hasattr(item, "callspec"):
                continue
            for kind, car, course in getattr(item.function, "runs", lambda p: ())(item.callspec.params):
                keys.append((kind, car, course))
        s.prefetch(keys)
        _SESSION["s"] = s
    return _SESSION["s"]


def runs(f):
    """The runs a test reads, from its parameters (set as `f.runs`, a function of the callspec's params)."""
    def need(p):
        car, course = p.get("car"), p.get("course", "island")
        if f.__name__.startswith("test_rain"):
            return [("rain", c, "island") for c in {car, "F-1"} if c]
        if f.__name__.startswith("test_a_set_without"):
            return [("race_nw", "COUPE", "island"), ("race", "F-1", "island")]
        if f.__name__.startswith("test_the_pit"):
            return [("pit", c, "island") for c in (PIT_CAR, "F-1")]
        return [("race", c, course) for c in {car, "F-1"} if c]
    f.runs = need
    return f


# ---- the logs ---------------------------------------------------------------------------------------------------------------
class Race:
    """One race run: the player's P lines (frame -> (road point, lap, checkpoints, clock)), the opponents' O lines (car ->
    [(frame, road point, km/h)]), handling_log's passes, the course's road points."""

    def __init__(self, wd: Path):
        from vrtools.mame.runner import parse_handling_log
        text = (wd / "h.txt").read_text()
        assert text.rstrip().endswith("END"), f"handling_log.lua did not finish in {wd}"
        self.wd, self.h = wd, parse_handling_log(wd / "h.txt")
        assert len(self.h.frames) > 2000, (wd, len(self.h.frames))
        self.points = int((wd / "points.txt").read_text())
        self.p, self.o = {}, {c: [] for c in range(1, 16)}
        for line in open(wd / "race.txt"):
            q = line.split()
            if q and q[0] == "P" and len(q) == 12:
                self.p[int(q[1])] = (int(q[7]), int(q[8]), int(q[9]), int(q[10]))
            elif q and q[0] == "O" and len(q) == 8:
                self.o[int(q[2])].append((int(q[1]), int(q[3]), int(q[7])))
        race = [f for f in self.h.frames if f.mode == RACE]
        assert race, (wd, "no race pass")
        self.green = race[0].frame
        # the goal: the player's lap counter reaching the race's laps (the goal's modes, 0x15.., follow within a pass)
        self.goal = next((f for f in sorted(self.p) if f > self.green and self.p[f][1] == LAPS), None)
        self.ended = self.goal is not None and any(GOAL <= f.mode < 0x20 and f.frame >= self.goal for f in self.h.frames)

    def free_clock(self) -> dict[int, int]:
        """frame -> the clock as the game would have run it: the logged clock less every top-up of the harness's hold (a rise to
        HOLD_TO from HOLD_LOW with no checkpoint passed on that frame)."""
        out, held, prev = {}, 0, None
        for f in sorted(self.p):
            rp, lap, cp, clock = self.p[f]
            if prev is not None and clock == HOLD_TO and prev[1] <= HOLD_LOW and cp == prev[0]:
                held += clock - (prev[1] - 1)          # the game's decrement to under HOLD_LOW, then the hold's write (both in
                                                       # the frame: the log sees the clock at HOLD_LOW, then at HOLD_TO)
            out[f] = clock - held
            prev = (cp, clock)
        return out

    def granted(self) -> int:
        """The clock's grant to the goal (1/32 s): the start time and every extension the game added (the free clock at the goal plus
        the logic frames run since the green)."""
        fc = self.free_clock()
        assert self.goal is not None and self.goal in fc, (self.wd, "no goal")
        return fc[self.goal] + (self.goal - self.green) // 2

    def progress(self, series: list[tuple[int, int]]) -> dict[int, int]:
        """frame -> road points travelled from the grid line (a car behind the line at the start is negative), unwrapped."""
        n, out, last, turns = self.points, {}, None, 0
        for f, rp in series:
            if last is None:
                turns = -1 if rp > n // 2 else 0
            elif rp - last < -n // 2:
                turns += 1
            elif rp - last > n // 2:
                turns -= 1
            last = rp
            out[f] = turns * n + rp
        return out

    def first_lap_end(self) -> int:
        laps = sorted((f, v[1]) for f, v in self.p.items() if f > self.green)
        hit = next((f for (f, lap), (_, before) in zip(laps[1:], laps) if lap == 1 and before == 0), None)
        assert hit is not None, (self.wd, "the player never completed a first lap")
        return hit

    def leaders_lead(self) -> tuple[int, int]:
        """(the frame the player completes its first lap, the field's leader's lead over the player then, road points)."""
        f = self.first_lap_end()
        me = self.progress([(k, self.p[k][0]) for k in sorted(self.p) if k >= self.green - 100])[f]
        best = max(self.progress([(k, rp) for k, rp, _ in s if k >= self.green - 100]).get(f, -10 ** 6) for s in self.o.values())
        assert best > -10 ** 5, (self.wd, "no opponent logged at the player's first lap's end")
        return f, best - me

    def grant(self) -> tuple[int, list[int]]:
        """(the start time: the clock when the countdown takes its first step, after the load's pass (and a car's scaling in it); each
        extension the game added to the goal, `cars_rules.exact_extensions`)."""
        from tests.cars_rules import exact_extensions
        log = [(f, self.p[f][3], self.p[f][2]) for f in sorted(self.p)]
        start = next((log[i - 1][1] for i in range(1, len(log)) if 0 < log[i][1] < log[i - 1][1] <= log[i][1] + 2), None)
        assert start and start > 0, (self.wd, "no countdown")
        return start, [e for f, _, e in exact_extensions(log, self.green) if self.goal is None or f <= self.goal]

    def leads(self) -> list[int]:
        """The field's leader's lead over the player (road points) at each of the player's lap ends to the goal."""
        laps = sorted((f, v[1]) for f, v in self.p.items() if f > self.green)
        ends = [f for (f, lap), (_, before) in zip(laps[1:], laps) if lap == before + 1 and lap >= 1]
        me = self.progress([(k, self.p[k][0]) for k in sorted(self.p) if k >= self.green - 100])
        opp = [self.progress([(k, rp) for k, rp, _ in s if k >= self.green - 100]) for s in self.o.values()]
        return [max(o.get(f, -10 ** 6) for o in opp) - me[f] for f in ends]

    def incidents(self) -> dict:
        """The race's incidents to the goal: the game's spin-outs and crashes (their states rising), the seconds under SLOW_KMH after
        the start's first 600 frames."""
        fr = [f for f in self.h.frames if f.mode == RACE and f.frame <= (self.goal or 10 ** 9)]
        spins = sum(1 for a, b in zip(fr, fr[1:]) if b.spinout and not a.spinout)
        crashes = sum(1 for a, b in zip(fr, fr[1:]) if b.crash and not a.crash)
        slow = sum(b.frame - a.frame for a, b in zip(fr, fr[1:]) if a.frame > self.green + 600 and a.kmh < SLOW_KMH)
        return {"spin_outs": spins, "crashes": crashes, "s_under_80": round(slow / HZ, 1)}

    def leader_top(self) -> int:
        return max(v for s in self.o.values() for k, _, v in s if self.green <= k <= (self.goal or 10 ** 9))


def _f32(bits: int) -> float:
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= 2e-6 * max(abs(a), abs(b))


def _race(field, car, course) -> Race:
    return Race(field.run("race", car, course))


def _pace(car: str) -> float:
    from vrtools.arcade.cars.tune import TUNES
    return TUNES[car].pace


# ---- the tests ----------------------------------------------------------------------------------------------------------------
@runs
@pytest.mark.parametrize("course", list(COURSES))
@pytest.mark.parametrize("car", CARS)
def test_each_car_finishes_its_race_and_drives_on_after_the_goal(field, record_property, car, course):
    r = _race(field, car, course)
    assert r.goal is not None and r.ended, (car, course, "no goal", r.goal)
    record_property("race_s", round((r.goal - r.green) / HZ, 2))
    f1 = _race(field, "F-1", course)
    record_property("free_clock_margin_s_at_goal_car_f1", (round(r.free_clock()[r.goal] / 32, 2),
                                                           round(f1.free_clock()[f1.goal] / 32, 2) if f1.goal else None))
    after = [f for f in r.h.frames if f.frame >= r.goal]
    end = next((f.frame for f in after if not RACE <= f.mode < 0x20), None)        # (the goal's pass may still read 0x14)
    assert end is not None, (car, course, "the game did not leave the race's end modes after the goal")
    post = [f for f in after if f.frame < end and f.mode == DRIVE_ON]       # the game's AI drives the player's car (then it stops
    assert len(post) > 100, (car, course, "no drive after the goal", len(post))     # for the results and the name entry)
    slow, start, stretches = PARKED_S * HZ, None, []
    for f in post + [None]:
        if f is not None and f.kmh < PARKED_KMH:
            start = start or f
        elif start is not None:
            if prev.frame - start.frame >= slow:
                stretches.append((start.frame, prev.frame))
            start = None
        prev = f
    record_property("post_goal_drive_s_min_max_kmh", (round((post[-1].frame - post[0].frame) / HZ, 1), min(f.kmh for f in post),
                                                      max(f.kmh for f in post)))
    assert stretches == [], (car, course, "parked after the goal", stretches)
    last = post[-1]
    assert last.crash == 0 and last.spinout == 0, (car, course, "an episode still running at the game's end", last.crash, last.spinout)
    results = [f.mode for f in after if f.frame > last.frame and f.frame < end]
    assert any(m in RESULTS for m in results), (car, course, "no results after the drive", sorted({hex(m) for m in results}))


@runs
@pytest.mark.parametrize("course", list(COURSES))
@pytest.mark.parametrize("car", CARS[1:])
def test_the_clock_follows_the_car(field, record_property, car, course):
    """T5-R2: the start time and each extension the game adds in the car's race equal round(C x the F-1's at the same checkpoint of
    the same session), exactly once the countdown's count of the logged frame is put back (`cars_rules.exact_extensions`); a race with
    fewer extensions than the F-1's fails. Recorded: the time over grant (to the F-1's) and both races' incidents."""
    from tests.cars_rules import grant_problems
    from vrtools.arcade.cars.field import clock_fixed
    from vrtools.arcade.cars.tune import TUNES
    mine, f1 = _race(field, car, course), _race(field, "F-1", course)
    assert mine.goal is not None and f1.goal is not None, (car, course, "no goal", mine.goal, f1.goal)
    (s, e), (s1, e1) = mine.grant(), f1.grant()
    ratio = {k: ((r.goal - r.green) // 2) / r.granted() for k, r in (("car", mine), ("f1", f1))}
    record_property("time_over_grant_car_f1", (round(ratio["car"], 4), round(ratio["f1"], 4)))
    record_property("incidents_car_f1", (mine.incidents(), f1.incidents()))
    record_property("start_extensions_car_f1", ((s, e), (s1, e1)))
    assert len(e1) >= LAPS * 3 - 1, (course, "the F-1's race has too few extensions", len(e1))
    assert grant_problems(s, e, s1, e1, clock_fixed(TUNES[car].clock)) == [], (car, course)


@runs
@pytest.mark.parametrize("car", [PIT_CAR])
def test_the_pit_lanes_extension_follows_the_car(field, record_property, car):
    """T5-R2: in the slots test's pit run (Island) the pit lane's extension (its checkpoint's step, `cars_rules.pit_extensions`) is
    round(C x the F-1's in its own pit run of the same path), every time the lane is passed in both runs."""
    from tests.cars_rules import exact_extensions, pit_extensions, scaled
    from vrtools.arcade.cars.field import clock_fixed
    from vrtools.arcade.cars.tune import TUNES

    def pits(wd):
        log = [(int(q[1]), int(q[10]), int(q[9])) for q in (l.split() for l in open(wd / "race.txt")) if q and q[0] == "P" and len(q) == 12]
        return pit_extensions(exact_extensions(log, 1700))
    mine, f1 = pits(field.run("pit", car)), pits(field.run("pit", "F-1"))
    record_property("pit_extensions_car_f1", (mine, f1))
    assert mine and f1, (car, "the pit lane was not passed", mine, f1)
    assert len({e for _, _, e in f1}) == 1, ("the F-1's pit lane extension is not one value", f1)
    want = scaled(f1[0][2], clock_fixed(TUNES[car].clock))
    assert all(e == want for _, _, e in mine), (car, [e for _, _, e in mine], want)


@runs
@pytest.mark.parametrize("course", list(COURSES))
@pytest.mark.parametrize("car", CARS[1:])
def test_the_leaders_lead_is_recorded(field, record_property, car, course):
    """T5-R3: the field's leader's lead over the player at each of the player's lap ends, recorded (the F-1's beside it), not
    asserted (the module docstring: the measure's own spread, the standing start, the pace's final values on the owner's drive). Fails
    only when it cannot be measured (no lap end, no opponent logged)."""
    mine, f1 = _race(field, car, course).leads(), _race(field, "F-1", course).leads()
    record_property("lead_road_points_at_lap_ends_car_f1", (mine, f1))
    assert len(mine) >= LAPS and len(f1) >= LAPS and all(v > -10 ** 5 for v in mine + f1), (car, course, mine, f1)


@runs
@pytest.mark.parametrize("course", list(COURSES))
@pytest.mark.parametrize("car", CARS)
def test_the_field_runs_at_the_cars_pace(field, record_property, car, course):
    mine, f1 = _race(field, car, course), _race(field, "F-1", course)
    k = _pace(car)
    _field_paced(mine, f1, k, 1.0, (car, course), record_property)


def _field_paced(mine: Race, f1: Race, k: float, wet: float, what, record_property) -> None:
    """Each opponent's base (+0x3c, read at the first race pass) the F-1 run's x k; its working performance (+0x48) most often
    f32(wet x base) over the race passes."""
    a = next(f for f in mine.h.frames if f.mode == RACE)
    b = next(f for f in f1.h.frames if f.mode == RACE)
    assert len(a.opp_base) == len(b.opp_base) == 15
    base = [_f32(x) for x in a.opp_base]
    want = [_f32(struct.unpack("<I", struct.pack("<f", _f32(x) * k))[0]) for x in b.opp_base]
    record_property("bases_car_f1", ([round(x, 4) for x in base], [round(_f32(x), 4) for x in b.opp_base]))
    assert all(_close(x, y) for x, y in zip(base, want)), (what, "the bases", list(zip(base, want)))
    common = []
    for j in range(15):
        c = Counter(f.opponents[j] for f in mine.h.frames if f.mode == RACE)
        top = _f32(c.most_common(1)[0][0])
        common.append(top)
        assert _close(top, wet * base[j]) or _close(top, _f32(struct.unpack("<I", struct.pack("<f", wet * base[j]))[0])), \
            (what, "opponent", j + 1, "working performance most often", top, "base", base[j])
    record_property("working_most_often", [round(x, 4) for x in common])


@runs
@pytest.mark.parametrize("car", ["F-1 70'S"])
def test_a_faster_cars_field_runs_past_the_f1s(field, record_property, car):
    """Resolution 5: with K > 1 the field's leader runs faster than the F-1's field's leader on Beltway (its long straights) and its
    first lap ends sooner; both recorded on every course."""
    seen = {}
    for course in COURSES:
        mine, f1 = _race(field, car, course), _race(field, "F-1", course)
        seen[course] = (mine.leader_top(), f1.leader_top())
    record_property("leader_top_kmh_car_f1", seen)
    assert _pace(car) > 1.0
    assert seen["beltway"][0] > seen["beltway"][1], seen


test_a_faster_cars_field_runs_past_the_f1s.runs = lambda p: [("race", c, k) for c in ("F-1 70'S", "F-1") for k in COURSES]


@runs
@pytest.mark.parametrize("car", CARS[1:])
def test_rain_composes_the_wet_factor_with_the_cars(field, record_property, car):
    _field_paced(_rain(field, car), _rain(field, "F-1"), _pace(car), WET, (car, "island rain"), record_property)


def _rain(field, car) -> Race:
    wd = field.run("rain", car)
    if not (wd / "points.txt").exists():
        (wd / "points.txt").write_text("1")
    return Race(wd)


@runs
@pytest.mark.parametrize("car", CARS)
def test_rain_frame_limits(field, record_property, car):
    """Resolution 8, the 60 fps limits on every pass of test_pack_rate's frames (the race's load on, its own pass excepted), never
    marked: no list skipped (the budget the game's), the need at most 10 100, no stale list, the overrun counter still, every pass under
    the rain's cap. The rain's room is test_rain_rains_room (T5-R4: split so that nothing there can hide a 60 fps limit)."""
    from tests.test_frame_rate import Run, _stale
    from tests.test_pack_rate import MARGIN_FLOOR
    from vrtools.arcade.budget import FRAME_BUDGET
    from vrtools.mame.framerate import RAIN_BUSY_MAX_MS
    wd = field.run("rain", car)
    frames = field.rain_frames[car]
    assert len(frames) > 2000, (car, len(frames))
    record_property("need_records_busy_max", (max(f.need for f in frames), max(f.records for f in frames),
                                              max(f.busy_us for f in frames)))
    r = Run(wd)
    skipped = [f.frame for f in frames if f.skipped]
    assert skipped == [] and {f.budget for f in frames} == {FRAME_BUDGET}, (car, skipped[:5])
    assert max(f.need for f in frames) <= FRAME_BUDGET - MARGIN_FLOOR, (car, "the scenery's margin", max(f.need for f in frames))
    assert _stale(r) == [], ("stale lists", _stale(r)[:5])
    assert len({f.overrun for f in frames}) == 1, ("the overrun counter moved", sorted({f.overrun for f in frames}))
    assert max(f.busy_us for f in frames) < RAIN_BUSY_MAX_MS * 1000, max(f.busy_us for f in frames)


@runs
@pytest.mark.parametrize("car", CARS)
def test_rain_rains_room(field, record_property, car):
    """T5-R4, the rain's room (at most 10 200 records drawn, test_pack_rate's number) on test_pack_rate's frames: the F-1 (index 0,
    what v0.5 is) on every pass, as test_pack_rate writes it; a car on the passes on the racing line (`cars_rules.room`: the game's
    spin-out, crash or off-course state, RECOVER passes after it); off the racing line the passes over are recorded, the owner having
    answered "accept" to thinner rain off the racing line, as v0.5 does."""
    from tests import cars_rules as R
    from tests.test_pack_rate import RECORDS_MAX
    wd = field.run("rain", car)
    frames = field.rain_frames[car]
    assert len(frames) > 2000, (car, len(frames))
    passes = [f.frame for f in frames]
    records = {f.frame: f.records for f in frames}
    gated, off = R.room(passes, records, R.incidents(wd, passes), RECORDS_MAX, index0=car == "F-1")
    rp = R.road_points(wd)
    record_property("off_line_over", R.recorded(passes, records, wd, rp, off))
    record_property("on_line_over", R.recorded(passes, records, wd, rp, gated))
    assert R.rain_drawn(wd), (car, "no rain count logged")
    assert gated == [], (car, "the rain's room on the racing line", len(gated), [(f, records[f], rp.get(f)) for f in gated][:5])


@runs
def test_a_set_without_the_weather_takes_the_field(field, record_property):
    """Resolution 7: the set built `--no-weather` with the cars, the COUPE on Island: the race reaches the goal, its grant is round(C x
    the F-1's on the normal set) (T5-R2) and the field runs at its pace."""
    from tests.cars_rules import grant_problems
    from vrtools.arcade.cars.field import clock_fixed
    from vrtools.arcade.cars.tune import TUNES
    nw, f1 = Race(field.run("race_nw", "COUPE", "island")), _race(field, "F-1", "island")
    assert nw.goal is not None and nw.ended, "no goal"
    ratio = {k: ((r.goal - r.green) // 2) / r.granted() for k, r in (("nw", nw), ("f1", f1))}
    record_property("time_over_grant_nw_f1", ratio)
    record_property("margin_s_at_goal", round(nw.free_clock()[nw.goal] / 32, 2))
    (s_, e), (s1, e1) = nw.grant(), f1.grant()
    assert grant_problems(s_, e, s1, e1, clock_fixed(TUNES["COUPE"].clock)) == []
    _field_paced(nw, f1, _pace("COUPE"), 1.0, ("COUPE", "island, --no-weather"), record_property)


def after_problems(wd: Path, control: tuple[int, list[int]], first: int, second: int, goal: bool = False) -> tuple[list, dict]:
    """Fix round 1 (Important 2): what is wrong in a two-game run (`FieldSession._after`; next_game.lua's L, M, C and E lines,
    race_log.lua's P lines): the two loads, the coin and the end logged; the first game in car `first` (its copy of the time record
    named by the pointer from its load's pass) ended by time over (the clock at 0 or under when its race ends: the clock not held),
    or, `goal` (the final fix wave), at the goal (time left on the held clock when its race ends, and the drive after the goal,
    DRIVE_ON, among its end modes: next_game.lua logs the next-mode byte, which reads 0x19 then DRIVE_ON at a goal);
    the pointer put back to the loader's own (the game's record) inside the race's end modes (0x15..0x1f), and still the game's when
    the attract's opening (mode 0x02) comes; the second game in car `second`, its start time and every extension it reaches
    (`cars_rules.exact_extensions`, at least AFTER_EXTENSIONS) round(C of `second` x the F-1's `control` (start, extensions)), exactly:
    for the F-1 the control's own. Also what was seen."""
    from tests.cars_rules import exact_extensions, scaled
    from vrtools.arcade.cars import layout, screen
    from vrtools.arcade.cars.field import clock_fixed
    from vrtools.arcade.cars.tune import TUNES
    lines = (wd / "next.txt").read_text().splitlines()
    loads = [int(q.split()[1]) for q in lines if q.startswith("L ")]
    seen = {"loads": loads, "coin": [int(q.split()[1]) for q in lines if q.startswith("C ")]}
    if len(loads) != 2 or len(seen["coin"]) != 1 or not any(q.startswith("E ") for q in lines):
        return [("the two loads, the coin and the end are not all logged", loads, seen["coin"])], seen
    l1, l2 = loads
    ms = [(int(q[1]), int(q[2], 16), int(q[3], 16), int(q[4], 16), int(q[5])) for q in (x.split() for x in lines)
          if q and q[0] == "M"]

    def at(f):                                     # the state (mode, index, pointer, clock) at frame f (M lines: on a change)
        return next(m for m in reversed(ms) if m[0] <= f)[1:]
    bad = []
    g1 = [m for m in ms if l1 <= m[0] < l2]
    if at(l1)[1] != first:
        bad.append(("the first game's index", at(l1)[1], first))
    game = next((m[3] for m in g1 if m[1] == 0x12 and m[3] != layout.FIELD_RECORD), None)
    copied = next((m[0] for m in g1 if m[3] == layout.FIELD_RECORD), None)
    ended = next((m[0] for m in g1 if m[1] >= 0x15 and m[0] > l1), None)
    seen.update({"game_pointer": game and hex(game), "copy_from": copied, "race_end": ended})
    if game is None or copied is None or ended is None:
        return bad + [("the first game's load, copy or end not seen", game, copied, ended)], seen
    seen["clock_at_end"] = at(ended)[3]
    if goal and (at(ended)[3] <= 0 or not any(m[1] == DRIVE_ON for m in g1 if m[0] >= ended)):
        bad.append(("the first game did not end at the goal", at(ended)))
    if not goal and at(ended)[3] > 0:
        bad.append(("the first game did not end by time over", at(ended)))
    back = next((m for m in g1 if m[0] >= ended and m[3] != layout.FIELD_RECORD), None)
    attract = next((m for m in g1 if m[0] >= ended and m[1] == 0x02), None)
    seen.update({"put_back": back, "attract_opening": attract})
    if back is None or not 0x15 <= back[1] <= 0x1F or back[3] != game:
        bad.append(("the pointer not put back to the game's record inside the end modes", hex(game), back))
    if attract is None or attract[3] != game:
        bad.append(("the pointer at the attract's opening is not the game's record", hex(game), attract))
    if at(l2)[1] != second:
        bad.append(("the second game's index", at(l2)[1], second))
    green = next((m[0] for m in ms if m[0] > l2 and m[1] == 0x14), None)
    log = [(int(q[1]), int(q[10]), int(q[9])) for q in (x.split() for x in open(wd / "race.txt"))
           if q and q[0] == "P" and len(q) == 12 and int(q[1]) >= l2]
    start = next((log[i - 1][1] for i in range(1, len(log)) if 0 < log[i][1] < log[i - 1][1] <= log[i][1] + 2), None)
    ext = [e for _, _, e in exact_extensions(log, green)] if green else []
    fixed = clock_fixed(TUNES[screen.NAMES[second]].clock)
    want = (scaled(control[0], fixed), [scaled(e, fixed) for e in control[1][:len(ext)]])
    seen.update({"second": {"green": green, "start": start, "extensions": ext}, "wanted": want})
    if green is None or len(ext) < AFTER_EXTENSIONS:
        bad.append(("the second game reached too few extensions", green, len(ext)))
    if start != want[0]:
        bad.append(("the second game's start time", start, want[0]))
    if ext != want[1]:
        bad.append(("the second game's extensions", ext, want[1]))
    return bad, seen


@pytest.mark.parametrize("seq", ["tover", "end", "tover_nw", "goal"])
def test_the_time_record_pointer_is_put_back_for_the_next_game(field, record_property, seq):
    """Fix round 1 (Important 2), d3804ad's put-back: a car's game (the CLASSIC, the clock not held) ended by time over (early:
    "tover"; at the clock's own end: "end"), a coin and START in its results, the next game from there: the F-1 ("tover", and
    "tover_nw" on the set built --no-weather) or another car, the F-1 70'S ("end"). The final fix wave (the deferred Task 5 item),
    "goal": the F-1 70'S's game with the clock held, so that the autopilot reaches the goal, ended there (the common ending for a good
    player), then the F-1. The pointer is the game's record again from the end modes on, and the second game's start time and every
    extension it reaches are round(C x the F-1's) exactly, the F-1's own for the F-1 (`after_problems`; the F-1's from this
    session's own Island race, the control)."""
    kind, name = ("after_nw", "tover") if seq == "tover_nw" else ("after", seq)
    first, second = AFTER[name][:2]
    control = _race(field, "F-1", "island").grant()
    bad, seen = after_problems(field.run(kind, "F-1", name), control, first, second, goal=name in AFTER_HELD)
    record_property("seen", seen)
    print(seq, seen)
    assert bad == [], bad


test_the_time_record_pointer_is_put_back_for_the_next_game.runs = lambda p: [
    ("after_nw" if p["seq"] == "tover_nw" else "after", "F-1", "tover" if p["seq"] == "tover_nw" else p["seq"]), ("race", "F-1", "island")]
