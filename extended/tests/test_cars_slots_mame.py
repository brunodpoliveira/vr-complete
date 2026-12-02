"""Cars stage 2a in MAME, with pack 2 whose games start with a car (tests/pack_sets.py `car=NAME`: the set `vrtools build --pack
ps2 --car NAME` makes); stage 3b: every test over the cars of MATRIX (the four but where said), each car's runs its own. docs/superpowers/plans/2026-11-27-cars-stage-2a-install.md; Review Focus 2 (a stale car), 3 (the slots
outside a clean race) and 4 (the frame limits, the chase view; the cockpit view's are stage 2b's, with its camera).

The runs (made together at the first test, JOBS MAME processes; cars_log.lua, polyram_log.lua, frame_rate.lua, stale_list.lua):
- "session": Island DRY, the autopilot on the centreline with the lookahead 3 (with which it runs wide at Island's road points
  152-160), a put-back staged at quad PUTBACK_QUAD (putback.lua), a staged crash (cars_log.lua's VR_CARS_DAMAGE: no crash of the
  autopilot's reaches the damaged path, so the damaged slots are entered as putback.lua enters a put-back) in the chase view and
  again in the cockpit view, the one-lap race to its finish (race_end.lua), the attract, then a second game on Beltway in which
  the index is held at 0 on its course select (cars_log.lua's VR_CARS_SET: a stand-in for CAR SELECT choosing the F-1), then a
  third game, on Mountain, with the car again (driven on Beltway's line: only its load and first laps are read).
- "pit": Island normal on the released pit test's path (test_pack_gates' `_pit` form) with its road part started on the start
  straight (`road_first_pit_path`, Tuning 1's close-out): a pit stop. Cars stage 4 (the lead's ruling
  R5): the clock held and PIT_MORE seconds more, so that each car reaches the pit box at its own pace; every window of every run
  ends at that game's own end (the attract's load), not at the run's end.
- ("start", entry): every course of pack 2's wheel (six), the gas floored from the green: its start straight (START_SECONDS).
- ("race", course, rain, reverse): Island, Mountain and Beltway, DRY and RAIN, and Island reverse, the clock held, RACE_SECONDS
  (about two laps: test_pack_rate's form) on test_pack_rate's lines.
Needs MAME, VR_ROMDIR and VR_PS2_DISC; skips without them (FAILS under VR_REQUIRE_REFERENCE_SETS=1)."""
import math
import os
import shutil
import struct
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tests.cars_rules import room_params

DISC = os.environ.get("VR_PS2_DISC")
JOBS = 4
ISLAND, MOUNTAIN, BELTWAY = 3, 4, 5
SESSION_SECONDS = 450
PUTBACK_QUAD = 60
SETTLE = 8                                # frames from the attract's load (mode 0x02) to its car setup's end (two frames, 0x02 + 4 .. + 5)
# the staged crash: three windows a view (the damaged body 1, 2, 3; in VR1 the damaged cockpit bodies 1, 2, 3), after VR1 is
# pressed and before VR2 is pressed again (test_inputs.lua's absolute frames: the first race loads on frame 1600)
DAMAGE = "3000-3060:10:0,3060-3120:8:0,3120-3180:18:0,3500-3560:10:c,3560-3620:8:8,3620-3680:18:4"
VIEW_PRESSES = "3300:VR1 (Red):8,3800:VR2 (Blue):8"
START_SECONDS = 50
COURSES_ON_THE_WHEEL = 6                  # pack 2's wheel (pack.PS2.menu): the arcade's three, Island, Mountain, Beltway
RACE_SECONDS = 200
PIT_MORE = 60                             # cars stage 4: the pit run's seconds beyond test_pit_build's (ruling R5)
RACES = [("island", False, False), ("island", True, False), ("mountain", False, False), ("mountain", True, False),
         ("beltway", False, False), ("beltway", True, False), ("island", False, True), ("island", True, True)]
CREW_WHEELS = (0x2E05D0, 0x2E05C0)        # the crew carry the F-1's front left and rear left wheels ([M] §5.1)
CAR_TABLE = 0xFCD395                      # the boot ROM's car table (the F-1's fields: every converted course's copy names the same)


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, required_ps2_disc
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()


def _poly(rs, record: int) -> int:
    from vrtools.arcade.romset import V60_PROGRAM
    return struct.unpack_from("<I", rs.program, record - V60_PROGRAM)[0]


class Shared:
    """What the four cars' sessions share: the set without the cars and where the install puts everything (the same for every fixed
    car: the install with another `fixed_car` differs only in `carclear`'s byte), the F-1's objects, v0.5's set, and every run
    keyed by (car name, or None for v0.5's set, run key)."""
    def __init__(self, romset_zip: Path, base: Path, tmp_path_factory):
        from tests.pack_sets import arcade_cars, built
        from vrtools.arcade.cars import install
        from vrtools.arcade.romset import RomSet
        self.base, self.romset_zip, self.tmp = base, romset_zip, tmp_path_factory
        nocars = RomSet.from_zip(built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC, cars=False) / "vr.zip", verify=False)
        self.rs = nocars                                                # the courses' data (every build has the same)
        _, self.inst = install._install(nocars, arcade_cars(DISC), None)          # where the install put everything
        # (fix round 2) the objects the F-1 uses in any slot: the install's own F-1 cell values (every slot outside the car table:
        # `install.f1_cells`, the cells holding values left out: the wheel offsets, stage 2b's view table and interior) and the
        # F-1 car table's fields (body, the same, cockpit body, far model)
        from vrtools.arcade.cars import layout
        from vrtools.arcade.romset import V60_BOOT
        cells = install.f1_cells(nocars)
        slot_cells = [struct.unpack_from("<I", cells, o)[0] for o in range(0, layout.CELLS_USED, 4)
                      if not any(at <= o < at + n for at, n in layout.VALUE_CELLS)]
        self.field_records = {struct.unpack_from("<I", nocars.boot, CAR_TABLE + 0x20 * k + 4 * j - V60_BOOT)[0]
                              for k in range(16) for j in range(4)}
        self.f1_records = set(slot_cells) | self.field_records
        self.f1_polys = sorted({_poly(nocars, r) for r in self.f1_records})
        self.crew_polys = {_poly(nocars, w) for w in CREW_WHEELS}
        from tests.reference_sets import reference_set
        from vrtools.cli import EXTRA_ZIPS
        self.v05 = base / "v05"                                         # v0.5's PS2 Tracks set, copied (never run in place)
        self.v05.mkdir(exist_ok=True)
        for name in ("vr.zip", *EXTRA_ZIPS):
            shutil.copy(reference_set("VR_V05_PS2_SET") / name, self.v05 / name)
        self.v05_rs = RomSet.from_zip(self.v05 / "vr.zip", verify=False)
        self.sets, self.set_rs = {}, {}
        self.runs, self.failed, self._lock = {}, {}, threading.Lock()

    def set_of(self, car: str) -> Path:
        """The `--car` set of `car` (tests/pack_sets.py, built once a session)."""
        from tests.pack_sets import built
        from vrtools.arcade.romset import RomSet
        if car not in self.sets:
            self.sets[car] = built("ps2", self.romset_zip, self.tmp, ps2_disc=DISC, car=car)
            self.set_rs[car] = RomSet.from_zip(self.sets[car] / "vr.zip", verify=False)
        return self.sets[car]

    def _env(self, wd: Path, car, entry: int, line, look, **cars) -> dict:
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.select import wheel_for
        from vrtools.mame.runner import cars_env, polyram_env, wheelset_env, write_centreline
        env = {"VR_COURSE": "0", "VR_SNAPS": "", "VR_WHEEL": str(wheel_for(entry, PS2.menu)), "VR_COLLISION_LOG": str(wd / "c.txt"),
               "VR_FRAME_LOG": str(wd / "frames.txt"), "VR_STALE_LOG": str(wd / "stale_list.txt"), "VR_RACE_LOG": str(wd / "race.txt"),
               "VR_RACE_LOG_FROM": "0", **polyram_env(wd / "polyram.txt", self.f1_polys),
               **cars_env(wd / "cars.txt", self.f1_polys, callers=list(CAR_CALLERS.values()), **cars),
               **wheelset_env(wd / "wheelset.txt", self.v05_rs if car is None else self.set_rs[car])}
        if line is not None:
            env.update({"VR_AUTOPILOT": str(write_centreline(wd / "line.csv", line)), "VR_AUTOPILOT_LOOKAHEAD": str(look)})
        return env

    def _make(self, car, key):
        from tests.test_frame_rate import Run
        from tests.test_pack_rate import COURSES
        from vrtools.arcade.course import DIRECTION_RAM, course_entry_at, road_lines
        from vrtools.arcade.directory import decode_directory
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.select import wheel_for
        from vrtools.convert.reverse import reverse_points
        from vrtools.mame.runner import LUA_DIR, run_mame, write_centreline
        wd = self.base / _slug(car) / "_".join(str(k) for k in key)
        wd.mkdir(parents=True, exist_ok=True)
        d = decode_directory(self.rs)

        def line_of(entry, li):
            return [(p.x, p.z) for p in road_lines(self.rs, course_entry_at(self.rs, d[entry].bank,
                                                                            window_base=d[entry].header_base))[li]]
        lua = ["polyram_log.lua", "cars_log.lua", "wheelset_log.lua"]
        if key[0] == "session":
            env = self._env(wd, car, ISLAND, line_of(ISLAND, 0), 3, set_index={2: 0}, damage=DAMAGE)
            env.update({"VR_END_LOG": str(wd / "end.txt"), "VR_DIRECTION_RAM": f"{DIRECTION_RAM:x}",
                        "VR_END_NEXT": f"{wheel_for(BELTWAY, PS2.menu)}:0;{wheel_for(MOUNTAIN, PS2.menu)}:0",
                        "VR_END_NEXT_LINE": str(write_centreline(wd / "l2.csv", line_of(BELTWAY, COURSES["beltway"][1]))),
                        "VR_PUTBACK_QUAD": str(PUTBACK_QUAD), "VR_PUTBACK_LOG": str(wd / "putback.txt"),
                        "VR_TEST_INPUT": VIEW_PRESSES, "VR_TEST_LOG": str(wd / "inputs.txt")})
            lua = ["race_end.lua", "putback.lua", "test_inputs.lua"] + lua
            seconds = SESSION_SECONDS
        elif key[0] == "pit":
            return self._pit(wd, car, line_of(ISLAND, 6), lua)
        elif key[0] == "start":
            env = self._env(wd, car, key[1], None, None)
            seconds = START_SECONDS
        elif key[0] == "bigforest":                    # Big Forest's standing start as the models recon's run v1 made it
            env = self._env(wd, car, 0, None, None)
            env.update({"VR_TEST_INPUT": V1_PRESSES, "VR_TEST_LOG": str(wd / "inputs.txt")})
            lua = ["test_inputs.lua"] + lua
            seconds = START_SECONDS
        elif key[0] == "operator":                     # the operator's COURSE SELECT set to MIDDLE (test_tgp_build's poke)
            env = self._env(wd, car, 0, None, None)
            env["VR_POKE"] = OPERATOR_POKE
            seconds = START_SECONDS
        else:
            course, rain, reverse = key[1:]
            entry, li, look = COURSES[course]
            line = line_of(entry, li)
            env = self._env(wd, car, entry, reverse_points(line) if reverse else line, look)
            env["VR_HOLD_CLOCK"] = "1"
            if rain:
                env["VR_RAIN"] = "1"
                # cars stage 5 (the lead's ruling T5-R4): the game's spin-out and crash states, the rain's own count, the field's places
                env.update({"VR_HANDLING_LOG": str(wd / "h.txt"), "VR_RAIN_COUNT_LOG": str(wd / "rain_count.txt"),
                            "VR_RACE_CARS_TO": str(10 ** 7)})
                lua = lua + ["handling_log.lua", "rain_count.lua"]
            if reverse:
                env["VR_DIRECTION"] = "1"
            seconds = RACE_SECONDS
        env["VR_EXTRA_LUA"] = ";".join(str(LUA_DIR / x) for x in lua)
        run_mame(LUA_DIR / "autoplay.lua", seconds, wd, self.v05 if car is None else self.sets[car], env=env, timeout=5400)
        return Run(wd, finish=key[0] != "pit")

    def _pit(self, wd, car, line6, lua):
        """test_pack_gates' gate c run on Island, with the cars' loggers, on the released pit test's normal pit path with its road
        part started on the start straight (`road_first_pit_path`): no car is put back by the game's off-course rescue at the start,
        each reaches the box by driving (Tuning 1's close-out)."""
        from tests.test_frame_rate import Run
        from tests.test_pit_build import SECONDS as PIT_SECONDS
        from vrtools.arcade import tencourse as T
        from vrtools.arcade.pack import ISLAND as ISLAND_PLAN
        from vrtools.arcade.romset import RomSet
        from vrtools.convert import ps2course as PC
        from vrtools.mame.pitpaths import normal_pit_path
        from vrtools.mame.runner import LUA_DIR, run_mame
        from vrtools.ps2.course import load_from_disc
        from vrtools.ps2.disc import Ps2Disc
        conv = PC.convert(load_from_disc(Ps2Disc(DISC), ISLAND_PLAN.index),
                          PC.Frame.for_host(RomSet.from_zip(self.romset_zip), T.HOST_OF_BANK[ISLAND_PLAN.bank]), pit=True)
        env = self._env(wd, car, ISLAND, road_first_pit_path(line6, normal_pit_path(line6, conv.pit.line)), 6)
        env.pop("VR_AUTOPILOT_LOOKAHEAD")
        # cars stage 4 (ruling R5): the clock held and PIT_MORE seconds more, so that every car, at its own pace (the grid lane holds
        # the path's start for 40 s or more with the F-1 too), reaches the pit box (its own pit event); the guard stays
        env.update({"VR_PIT_LOG": str(wd / "pit.txt"), "VR_EXTRA_LUA": ";".join(str(LUA_DIR / x) for x in lua), "VR_HOLD_CLOCK": "1"})
        run_mame(LUA_DIR / "autoplay.lua", PIT_SECONDS + PIT_MORE, wd, self.sets[car], env=env, timeout=5400)
        return Run(wd, finish=False)

    def prefetch(self, pairs):
        """The runs (car, key) not made yet, JOBS at a time, the longest first."""
        def make(p):
            try:
                r = self._make(*p)
            except Exception as e:                     # noqa: BLE001 (raised again by `run`)
                with self._lock:
                    self.failed[p] = e
                return
            with self._lock:
                self.runs[p] = r
        for car in {c for c, _ in pairs if c is not None}:
            self.set_of(car)
        order = {"session": 0, "race": 1, "pit": 2}
        pairs = sorted((p for p in dict.fromkeys(pairs) if p not in self.runs), key=lambda p: order.get(p[1][0], 3))
        with ThreadPoolExecutor(JOBS) as ex:
            list(ex.map(make, pairs))

    def run(self, car, key):
        p = (car, key)
        if p in self.failed:
            raise AssertionError(f"the run {p} failed: {self.failed[p]!r}") from self.failed[p]
        if p not in self.runs:
            self.set_of(car) if car is not None else None
            self.runs[p] = self._make(car, key)
        return self.runs[p]


def road_first_pit_path(line6, path):
    """`path` (pitpaths.normal_pit_path on `line6`) with line 6 from its first point (the start straight, where the grid stands) up
    to the path's own first point put before it, every PATH_STEP. Tuning 1's close-out (the diagnosis,
    .superpowers/sdd/2026-11-27-ps2-cars/tuning-1-pit-report.md): the normal path's last points are the pit-exit lane beside the
    start straight, beyond its barrier; from the grid, the autopilot's nearest-point search found them and steered the car across
    the barrier, and the game's off-course rescue put it back on the road every 128 logic frames until an opponent happened to
    knock it off that line. With line 6's start ahead of them, the search finds the road first. The released pit tests keep the
    normal path (their F-1 does the same rounds on v0.5's set). Both from the run's own conversion: nothing typed."""
    from vrtools.mame.pitpaths import nearest, resample
    k = nearest(line6, *path[0])[0]
    road = resample(list(line6[:k]) + [tuple(path[0])], closed=False)
    if road and math.dist(road[-1], path[0]) < 1e-6:
        road.pop()
    return road + list(path)


def _slug(car) -> str:
    return "v05_runs" if car is None else "".join(c for c in car.lower() if c.isalnum())


class CarSession:
    """One car's view of the shared runs: its `--car` set, its index, its converted car; `run(*key)` that car's run of `key` (a key
    ending in "v05": v0.5's set's)."""
    def __init__(self, shared: Shared, name: str):
        from tests.pack_sets import arcade_cars
        from vrtools.arcade.cars import car_index
        self.shared, self.name = shared, name
        self.set = shared.set_of(name)
        self.rs = shared.set_rs[name]
        self.index = car_index(name)
        self.inst = shared.inst
        self.car = next(c for c in arcade_cars(DISC) if c.index == self.index)
        self.field_records, self.f1_records = shared.field_records, shared.f1_records
        self.f1_polys, self.crew_polys = shared.f1_polys, shared.crew_polys

    def run(self, *key):
        return self.shared.run(None if key[-1] == "v05" else self.name, key)

    # what the install put where
    def car_rows(self) -> tuple[int, ...]:
        from vrtools.arcade.romset import V60_PROGRAM
        a = self.inst.rows[self.index] - V60_PROGRAM
        return struct.unpack_from("<64I", self.rs.program, a)

    def cells(self, index: int) -> tuple[int, ...]:
        from vrtools.arcade.cars import layout
        from vrtools.arcade.romset import V60_PROGRAM
        a = self.inst.cells[index] - V60_PROGRAM
        return struct.unpack_from(f"<{layout.CELLS_SIZE // 4}I", self.rs.program, a)

    def copies(self) -> dict[int, str]:
        """{polygon-RAM address: the object stored there} (stage 3b: an undrawn wheel-set frame names its drawn frame's copy, so the
        stored objects only)."""
        from vrtools.arcade.cars import install
        return {v: k for k, v in self.inst.images[self.index].starts.items() if k not in install.ALIAS}


V1_PRESSES = "1660:VR2 (Blue):8,1710:VR3 (Yellow):8,1760:VR4 (Green):8,1810:VR1 (Red):8"   # [M] §1's run v1
OPERATOR_POKE = "40dca1=2,501103=2"      # test_tgp_build.test_operator_fixed_course_still_loads_the_original's
CRASHES = [("start", 2), ("start", 4), ("race", "mountain", False, False), ("race", "mountain", True, False)]   # real crashes
NEEDS = {"test_a_car_game_then_the_attract_and_an_f1_game": [("session",)],
         "test_the_copy_holds_the_frame_at_the_real_size": [("session",), ("session", "v05")],
         "test_the_operators_fixed_course_races_the_f1": [("operator",)],
         "test_the_standing_start_scene_is_the_cars": [("bigforest",)],
         "test_no_rendered_list_draws_an_f1_car_object": [("session",), ("pit",), ("bigforest",), *CRASHES,
                                                         *(("start", e) for e in range(COURSES_ON_THE_WHEEL)), *(("race", *x) for x in RACES)],
         "test_every_car_object_drawn_is_the_cars_outside_a_clean_race": [("session",), ("pit",), ("bigforest",), *CRASHES],
         "test_car_frame_limits": [("start", e) for e in range(COURSES_ON_THE_WHEEL)] + [("race", *r) for r in RACES],
         "test_car_rains_room": [("race", *r) for r in RACES if r[1]],
         "test_the_wheel_set_draws_its_even_frames_only": [("session", "v05")]}
# Cars stage 3b: which cars each test runs (the stage plan §1). Every check of a car's objects, copy, slots and frame limits runs
# every car; the operator's fixed course runs one car (the index's clear does not depend on which car the build fixes: the builds
# differ only in `carclear`'s byte); the wheel set's parity is read in every run (v0.5's session, and each car's runs).
CARS = ("F-1 70'S", "PROTOTYPE", "COUPE", "CLASSIC")
MATRIX = {"test_a_car_game_then_the_attract_and_an_f1_game": CARS,
          "test_the_copy_holds_the_frame_at_the_real_size": CARS,
          "test_the_operators_fixed_course_races_the_f1": ("COUPE",),
          "test_the_standing_start_scene_is_the_cars": CARS,
          "test_no_rendered_list_draws_an_f1_car_object": CARS,
          "test_every_car_object_drawn_is_the_cars_outside_a_clean_race": CARS,
          "test_car_frame_limits": CARS,
          "test_car_rains_room": CARS,
          "test_the_wheel_set_draws_its_even_frames_only": CARS}
_SESSION: dict = {}


def _over(test: str):
    """The test's cars (MATRIX), as the `cars` fixture's parameter."""
    return pytest.mark.parametrize("cars", MATRIX[test], indirect=True)


@pytest.fixture
def cars(request, tmp_path_factory) -> CarSession:
    """The car session of the test's car (MATRIX). At the first use: the runs every collected test needs for its car (NEEDS), made
    together (JOBS MAME processes)."""
    if "s" not in _SESSION:
        from tests.reference_sets import required_romset_zip
        s = Shared(required_romset_zip(), tmp_path_factory.mktemp("cars_slots"), tmp_path_factory)
        pairs = []
        for i in request.session.items:
            name = getattr(i, "originalname", i.name)
            car = getattr(getattr(i, "callspec", None), "params", {}).get("cars")
            if name in NEEDS and car is not None:
                pairs += [(None if k[-1] == "v05" else car, k) for k in NEEDS[name]]
        s.prefetch(pairs)
        _SESSION["s"] = s
    s = _SESSION["s"]
    if request.param not in _SESSION:
        _SESSION[request.param] = CarSession(s, request.param)
    return _SESSION[request.param]


def _loads(r) -> list[int]:
    return [int(l.split()[1]) for l in open(r.wd / "end.txt") if l.startswith("L ")]


def _attract_load(r, after: int) -> int:
    """The first frame after `after` at which the mode byte reads 0x02 (the attract's load: race_end.lua's M lines)."""
    return next(int(l.split()[1]) for l in open(r.wd / "end.txt") if l.startswith("M ") and int(l.split()[1]) > after
                and l.split()[2] == "02")


def _fields_at(frames, frame: int):
    got = None
    for f in frames:
        if f.frame > frame:
            break
        got = f
    return got


def _car_games(r, marks):
    """[(the race_end L frame, the first car frame, the game's end)] of the session's two games in the car (games 1 and 3). Cars
    stage 4 (the lead's ruling R5): each game's end is its own, the attract's load after it (race_end.lua's M lines); the third
    game ends at the run's end only when no attract follows it in the run (it is still on: the cars' own pace decides which)."""
    loads = _loads(r)
    assert len(loads) == 3, ("three games", loads)
    third_end = next((int(l.split()[1]) for l in open(r.wd / "end.txt") if l.startswith("M ") and int(l.split()[1]) > loads[2]
                      and l.split()[2] == "02"), 1 << 30)
    ends = (_attract_load(r, loads[0]), third_end)
    return [(load, next(f for f in marks.car_frames if f >= load), end) for load, end in zip((loads[0], loads[2]), ends)]


def _game_end(r, first_car: int) -> int:
    """Cars stage 4 (ruling R5): the end of the game whose first car frame is `first_car` in a run without race_end.lua: the first
    frame after it at which the index reads 0 (cars_log's F lines: the attract's load clears it, `carbank`); the run's end only when
    the game is still on there."""
    from vrtools.mame.runner import parse_cars_log
    return next((f.frame for f in parse_cars_log(r.wd / "cars.txt") if f.frame > first_car and f.index == 0), 1 << 30)


@_over("test_a_car_game_then_the_attract_and_an_f1_game")
def test_a_car_game_then_the_attract_and_an_f1_game(cars):
    """Review Focus 2. The session: before the first game every field is the game's own (no record of the cars' block); the
    index is the car's from the course select on; from the load's last pass of each car's game to its end every one of the
    sixteen cars' four model fields is the car's row for that car (the player's body, body, cockpit body, body; an opponent's
    livery near body, the same, the cockpit body, its livery far model), and from hook B's copy of the cells (the first C line at or
    after the load, before the first car frame) to the game's end every state of the cells is the car's block; the uploads cover
    the car's chunks before the first car frame and none follows. From the attract's load on (the first frames, where the fields
    still name the car's records until the attract's car setup, included): nothing is drawn from polygon RAM and nothing is
    uploaded; no car is drawn before the attract's own copy of the cells (hook B, the F-1's block), and from it every state of the
    cells is the F-1's block; after the attract's
    car setup (SETTLE frames) no field names a record of the cars' block and the index is 0; the following game (the F-1, its course
    select's index held at 0) likewise, its player's body the game's own; the third game (the car on Mountain, another course) is
    the car's again, its copy redone. Every window reads the state carried in at its start (cars_log writes a line only on a
    change): an unknown state fails. Nothing but the boot's clear and the cars' code writes the cars' RAM."""
    from vrtools.arcade.cars import layout
    from vrtools.mame.runner import parse_cars_extra, parse_cars_log, parse_polyram_log, parse_polyram_marks
    r = cars.run("session")
    frames, log = parse_cars_log(r.wd / "cars.txt"), parse_cars_extra(r.wd / "cars.txt")
    assert log.ended and log.writes == [], ("writes into the cars' RAM by other code", log.writes[:5])
    marks, ups = parse_polyram_marks(r.wd / "polyram.txt"), parse_polyram_log(r.wd / "polyram.txt")
    loads = _loads(r)
    games = _car_games(r, marks)
    attract = games[0][2]
    block = layout.block("cars program")
    ours = lambda v: block.start <= v < block.start + block.size
    before = [f for f in frames if f.frame < loads[0]]
    assert before and not any(ours(v) for f in before for v in f.fields)
    rows = cars.car_rows()
    cells_car, cells_f1 = cars.cells(cars.index), cars.cells(0)
    img = cars.inst.images[cars.index]
    want = sorted((adr, n) for _, adr, n in img.chunk1 + img.chunk2)
    for load, first_car, end in games:
        game = [f for f in frames if load <= f.frame < end]
        start = next(f.frame for f in game if f.fields == rows)
        assert start < first_car and all(f.index == cars.index for f in game), (load, start, first_car)
        assert all(f.fields == rows for f in game if f.frame >= start), ("a field off the car's row during the race", load)
        copied = next(f for f, _ in log.cells if f >= load)
        assert copied < first_car, ("hook B's cells after the first car frame", load, copied, first_car)
        states = log.states("cells", copied, end)
        assert all(c == cells_car for _, c in states), ("the cells are not the car's", load, [f for f, c in states])
        assert sorted({(u.adr, u.words) for u in ups if load - 2 <= u.frame < first_car}) == want, ("the uploads", load)
        assert [u for u in ups if first_car <= u.frame < end] == [], ("uploads after the first car frame", load)
    # from the attract's load to the third game's load: the attract, then the F-1 game
    hold, attract2, third = log.sets[0][0], _attract_load(r, loads[1]), loads[2]
    assert log.sets[0][1] == 2 and attract < hold < loads[1] < attract2 < third, (log.sets, attract, loads, attract2)
    drawn = log.states("objects", attract, third - 2)
    assert all(not ram for _, ram, _ in drawn), ("drawn from polygon RAM after the car's game", [f for f, ram, _ in drawn if ram][:5])
    assert [u for u in ups if attract <= u.frame < third - 2] == [], "an upload in the attract or the F-1 game"
    # the attract's load copies the F-1's cells (hook B) before its first car frame; from the attract's load to that copy no car is
    # drawn (the cells are read only by car draws), from it on every state is the F-1's
    copied = next(f for f, _ in log.cells if f >= attract)
    attract_car = next(f for f in marks.car_frames if f >= attract)
    assert copied < attract_car, ("the attract's cells copied after its first car frame", copied, attract_car)
    cells = log.states("cells", copied, third - 2)
    assert all(c == cells_f1 for _, c in cells), ("the cells are not the F-1's", [f for f, c in cells])
    settled = [f for f in frames if attract + SETTLE <= f.frame < third - 2]
    carried = _fields_at(frames, attract + SETTLE)
    assert carried is not None and not any(ours(v) for f in [carried] + settled for v in f.fields), \
        "a field naming a car's record after the attract's car setup"
    zero = [f for f in [carried] + settled if f.frame < hold - 2 or hold <= f.frame < attract2]   # the F-1 game's select
    assert zero and all(f.index == 0 for f in zero), [(f.frame, f.index) for f in zero if f.index][:3]
    f1_game = _fields_at(frames, attract2 - 1)      # the F-1 game's fields at its end (the state carried in: its car setup wrote
    assert f1_game.fields[0] == _poly_record(cars, 0x00), ("the F-1 game's body", f1_game.frame)   # the values its select had)
    print("car's games", games, "attract", attract, "F-1 game load", loads[1])


def _poly_record(cars, row_offset: int) -> int:
    """The F-1 player's record in the boot car table's row 0 at `row_offset` (the game's own value the F-1 game must show)."""
    from vrtools.arcade.romset import V60_BOOT
    return struct.unpack_from("<I", cars.rs.boot, 0xFCD395 + row_offset - V60_BOOT)[0]


@_over("test_the_operators_fixed_course_races_the_f1")
def test_the_operators_fixed_course_races_the_f1(cars):
    """Fix round 1, item 3: on the car's build with the operator's COURSE SELECT set to MIDDLE (the game skips the course select and
    picks the course itself), the race is the F-1's: the index 0 from its select screen's next pass (carclear writes the build's
    car, hook A clears it on the operator's path) to the end, the F-1's cells from the
    load's copy to the end (the state carried in included), no upload, nothing drawn from polygon RAM, the player's body the game's
    own. (Linked play cannot be run headless here: the code clears the index at its loads (bankdemo), and both hooks clear it
    whenever 0x40dc8c is set, before anything uses it (`carclear` writes the build's car unconditionally); unmeasured.)"""
    from vrtools.mame.runner import parse_cars_extra, parse_cars_log, parse_polyram_log, parse_polyram_marks
    r = cars.run("operator")
    frames, log = parse_cars_log(r.wd / "cars.txt"), parse_cars_extra(r.wd / "cars.txt")
    marks = parse_polyram_marks(r.wd / "polyram.txt")
    first_car = next(f for f in marks.car_frames if f > 600)
    operator = [p for p in log.player if p[0] > 600]
    assert operator and all(p[5] == 2 for p in operator if p[0] > 700), ("the operator's course not set", operator[:3])
    # `carclear` writes the build's car on every select screen's start (it may write no flag, fix round 2): on the operator's path
    # hook A's next pass clears it (`_f1_only`), before any load. Asserted: the index is not 0 at most one logged frame, never
    # within 300 frames of the load, and 0 from there to the end (the state carried in, then every change)
    after = [_fields_at(frames, 600)] + [f for f in frames if f.frame > 600]
    load = first_car - 8
    nonzero = [(f.frame, f.index) for f in after if f.index]
    assert len(nonzero) <= 1 and all(fr < load - 300 for fr, _ in nonzero), nonzero
    nxt = [f for f in after if nonzero and f.frame > nonzero[0][0]]
    assert not nonzero or (nxt and nxt[0].index == 0 and nxt[0].frame - nonzero[0][0] <= 2), ("the index's clear", nonzero, nxt[:1])
    tail = [_fields_at(frames, load)] + [f for f in frames if f.frame > load]
    assert all(f.index == 0 for f in tail), [(f.frame, f.index) for f in tail if f.index]
    assert parse_polyram_log(r.wd / "polyram.txt") == [], "an upload on the operator's course"
    assert all(not ram for _, ram, _ in log.states("objects", 600, 1 << 30)), "drawn from polygon RAM on the operator's course"
    assert all(c == cars.cells(0) for _, c in log.states("cells", first_car, 1 << 30)), "the cells are not the F-1's"
    assert _fields_at(frames, first_car + 60).fields[0] == _poly_record(cars, 0x00), "the player's body"
    print("operator's course: first car frame", first_car)


SLOW_LOAD_US = 17_400                    # the re-sync's wait: until the next screen update, at most one frame (16.7 ms) more
NOWAIT_LOAD_US = 1_000                   # stage 3b: a car without a chunk 2 (hook B neither uploads nor waits): its load pass measured
                                         # 149 to 156 us longer than v0.5's on the four cars (emulated time: the same on any machine);
                                         # a waited screen update would cost over 16 000 us


@_over("test_the_copy_holds_the_frame_at_the_real_size")
def test_the_copy_holds_the_frame_at_the_real_size(cars, record_property):
    """Ruling 4 (stage 0's guarantees at the real size), on both car's games of the session against the same session on v0.5: the
    lock pass (L + 1, the pass whose list carries chunk 1, the first frame rendering it) is under DEADLINE_MS and submits a fresh
    list; with a chunk 2, the re-sync's list (chunk 2) is rendered before the first car frame; between the lock pass and the race's
    first car pass the passes are v0.5's in number and stale status, and v0.5's in records and within BUSY_SLACK_US of v0.5's time,
    but the load's pass: its records at most v0.5's (its list, never rendered, holds the car's wheels from the cells, the F-1's body
    from the fields), and its time longer than v0.5's by at most SLOW_LOAD_US with a chunk 2 (the re-sync waits for the screen
    update), by at most NOWAIT_LOAD_US without one (stage 3b: every car's copy fits the lock pass's list, hook B uploads nothing and
    does not wait; the time added is the cars' code in that pass); without a chunk 2 no upload but chunk 1's; the first car frame is v0.5's
    (the same distance from the lock); every upload is before it and none after (the session test)."""
    from tests.test_cars_polyram import BUSY_SLACK_US
    from vrtools.mame.framerate import DEADLINE_MS, FRAME_US
    from vrtools.mame.runner import parse_polyram_log, parse_polyram_marks, parse_stale_log
    b, a = cars.run("session"), cars.run("session", "v05")
    mb, ma = parse_polyram_marks(b.wd / "polyram.txt"), parse_polyram_marks(a.wd / "polyram.txt")
    ups = parse_polyram_log(b.wd / "polyram.txt")
    img = cars.inst.images[cars.index]
    chunk2 = {(adr, n) for _, adr, n in img.chunk2}
    fa, fb = {f.frame: f for f in a.frames}, {f.frame: f for f in b.frames}
    sa, sb = set(parse_stale_log(a.wd / "stale_list.txt")), set(parse_stale_log(b.wd / "stale_list.txt"))
    games_b = _car_games(b, mb)
    loads_a = _loads(a)
    report = []
    for (lb, carb, _), la in zip(games_b, (loads_a[0], loads_a[2])):
        cara = next(f for f in ma.car_frames if f >= la)
        mine = [u for u in ups if lb <= u.frame < carb]
        lock = min(u.frame for u in mine)
        resync = sorted({u.frame for u in mine if (u.adr, u.words) in chunk2})
        if chunk2:
            assert lock == lb + 1 and resync and max(resync) < carb, ("the lock pass and the re-sync's list", lb, lock, resync, carb)
        else:
            chunk1 = {(adr, n) for _, adr, n in img.chunk1}
            assert lock == lb + 1 and {(u.adr, u.words) for u in mine} == chunk1, ("the lock pass's uploads, chunk 1's only", lb, lock)
        assert lock in fb and fb[lock].busy_us < DEADLINE_MS * 1000 and lock not in sb, ("the lock pass", lock, fb.get(lock))
        assert carb - lb == cara - la, ("the first car frame's distance from the lock", carb - lb, cara - la)
        pb = [f for f in sorted(fb) if lock < f < carb]
        pa = [f for f in sorted(fa) if la + 1 < f < cara]
        assert len(pb) == len(pa) and pb, ("the passes from the lock to the race", pb, pa)
        # the load's pass (the one long pass: the course load, 47 ms on v0.5 too) carries the re-sync's wait; its list (never
        # rendered) already draws the car's wheels from the cells hook B wrote, so its records are at most v0.5's, not equal
        loadb = [x for x in pb if fb[x].busy_us >= FRAME_US]
        assert len(loadb) == 1, ("one long pass, the load's", [(x, fb[x].busy_us) for x in pb])
        for x, y in zip(pb, pa):
            assert (x in sb) == (y in sa), ("a pass's stale status", x, y)
            if x == loadb[0]:
                slower = fb[x].busy_us - fa[y].busy_us
                assert 0 < slower <= (SLOW_LOAD_US if chunk2 else NOWAIT_LOAD_US) and fb[x].records <= fa[y].records, \
                    ("the load's pass", x, fb[x].busy_us, fa[y].busy_us, fb[x].records, fa[y].records)
                load_pass = (x, fb[x].busy_us, fa[y].busy_us, fb[x].records, fa[y].records)
            else:
                assert fb[x].records == fa[y].records and abs(fb[x].busy_us - fa[y].busy_us) <= BUSY_SLACK_US, ("a pass", x, y)
        report.append({"chunk2": bool(chunk2), "lock_us": (fb[lock].busy_us, fa[la + 1].busy_us if la + 1 in fa else None),
                       "load_pass (frame, us, v05 us, records, v05 records)": load_pass})
    record_property("copy", report)
    print(report)


ALLOW_CALLERS = {                        # the game's own objects by design, each with its reason (fix round 1, item 4a)
    "interior": ((0xFF0D84, 0xFF10F1), "the arcade's steering wheel, hands, arms and panel stay (spec S3: 'arcade wheel and hands')"),
    "effects": ((0xFF1849, 0xFF1D18), "the smoke and sparks keep the F-1's frames and anchors (ruling 5)"),
    "crew": ((0xFF4226, 0xFF4490), "the pit crew carries the F-1's wheels at the F-1's places (ruling 5)"),
    "hud map": ((0xFEAD00, 0xFEB000), "the map dot is the game's (ruling 5)"),
}
CAR_CALLERS = {                          # the car-drawing code of the sixteen entities
    "player": (0xFEFA25, 0xFEFB8F), "body or cockpit": (0xFF0C66, 0xFF0D84), "wheels": (0xFF10F1, 0xFF13C2),
    "opponents": (0xFEFB8F, 0xFEFD21), "start routine": (0xFC065E, 0xFC0900)}
ALLOW_RECORDS = {**{r: "the start routine's four 16-record objects at the F-1's wheel spots (not a slot of slots.SLOTS)"
                    for r in (0x2E0580, 0x2E0590, 0x2E05A0, 0x2E05B0)},
                 0x2E06C0: "a one-record mark drawn scaled by 0xff2066 (an effect beside the car, not a car model)"}
CAR_RECORD_SPANS = ((0x2E0580, 0x2E1340), (0x2E8F30, 0x2E9920))   # the program ROM's car object records ([M] §6, §10)
DAMAGE_SITES = (0xFEB8E7, 0xFEC102, 0xFFB361, 0xFF6394, 0xFF6496)      # the writers of +0x18 from the damaged bodies' table


def _caller(addr: int, table: dict):
    return next((name for name, v in table.items() if (v[0] if isinstance(v[0], tuple) else v)[0] <= addr
                 < (v[0] if isinstance(v[0], tuple) else v)[1]), None)


def _lock_to_first_car(cars, key, r, log, ups, first_car: int) -> tuple[int, tuple[int, int]]:
    """The lock-to-race check of one car's game (fix rounds 2 and 3): the lock pass is the first frame rendering an upload; exactly
    one long pass (the load's) lies between it and the first car frame; no list rendered from the lock pass to the first car frame
    draws a car object (from polygon RAM or the F-1's), and the first car list draws polygon-RAM car objects and no F-1 object of
    any slot (the crew's wheels aside). Returns (the lock pass's frame, the load's pass's frames (after, to])."""
    from vrtools.mame.framerate import FRAME_US
    mine = [u.frame for u in ups if first_car - 16 <= u.frame < first_car]
    assert mine, (key, "no upload before the first car frame", first_car)
    lock = min(mine)
    passes = [f.frame for f in r.frames if lock <= f.frame < first_car]
    longs = [f.frame for f in r.frames if lock < f.frame < first_car and f.busy_us >= FRAME_US]
    assert len(longs) == 1, (key, "the load's pass", lock, first_car, longs)
    before = log.states("objects", lock, first_car)
    assert all(not ram and not rom for _, ram, rom in before), (key, "a car drawn before the first car frame", before[:3])
    at = log.state_at("objects", first_car)
    assert at[1] and not (at[2] - cars.crew_polys), (key, "the first car list", at)
    return lock, (passes[passes.index(longs[0]) - 1], longs[0])


@_over("test_every_car_object_drawn_is_the_cars_outside_a_clean_race")
def test_every_car_object_drawn_is_the_cars_outside_a_clean_race(cars, record_property):
    """Review Focus 3, by who draws (cars_log.lua's D lines: every object record handed to the game's object drawer, with the return
    address of its caller: a car caller's object not from polygon RAM and any F-1 car object at every frame, once a frame; every
    other pair once a game). In both car's games of the session (the standing start, the put-back, the staged crash in
    the chase view and in the cockpit, the finish), the pit run on Island and the runs in which the car really crashes (the
    start straights of Acropolis and Mountain, the gas floored; Mountain DRY and RAIN): every record the car-drawing code hands to
    the drawer (the player's car, its body or cockpit body, its wheels, the opponents, the start routine) names a polygon-RAM
    object, but the allowlisted records (ALLOW_RECORDS, each with its reason); every record of the F-1's car objects handed by any
    other code comes from an allowlisted caller (ALLOW_CALLERS: the interior, the smoke and sparks, the pit crew, the map dot).
    Reached: the small shadow (the player's code hands the car's small shadow: in the pit stop; Island's standing start uses the
    plain shadow); the start routine's wheels if any run reaches the start routine (recorded); the damaged slots in the staged crash; in the real crashes the game
    writes the player's +0x18 from the damaged bodies' table (cars_log's E lines: the sites reached are recorded) and the body drawn
    stays the car's. The wheels: the cells the two reading sites read during the race hold the car's offsets (cars_log's X lines:
    the draw's own `mov.w [R10+], [R24]` reads them as the translation it sends the coprocessor for each wheel, and the pitch and
    roll code reads them); no frame needs more than 10 100 records or skips a list.
    The load's pass hands the drawer the F-1's records (its car setup has run, hook A writes the fields at the pass's end) into a
    list that is never rendered; allowed there only, and only while no rendered list draws an F-1 car object.
    The damaged bodies' table's six sites (fix round 1, item 4b): the real crashes reach 0xfeb8e7 and 0xfec102 (the collision code
    writing +0x18 from table[+0x1ab & 0xf]); not reached, covered by reading only: 0xff6394 and 0xff6496 (the pit crew's repairs: they
    clear the front or rear damage bits and write table[0]), 0xffb356 / 0xffb361 (if +0x18 is table[0], it becomes table[+0x131 & 7]):
    all read the 16 cells, which hold the car's body. The staged crash stays for the draw side's damaged slots (`+0x191` != 0),
    which no real crash in these runs entered. The start routine (0xfc065e) drew nothing in any run (recorded)."""
    from tests.test_pack_rate import MARGIN_FLOOR
    from vrtools.arcade.budget import FRAME_BUDGET
    from vrtools.arcade.cars import layout
    from vrtools.mame.framerate import FRAME_US
    from vrtools.mame.runner import parse_cars_extra, parse_pit_log, parse_polyram_log, parse_polyram_marks
    copies = cars.copies()
    rec = cars.inst.records[cars.index]
    f1_polys = set(cars.f1_polys)
    want_offsets = [v for w in cars.car.wheel_offsets for v in w]
    offsets_at = {layout.CELLS + layout.C_OFFSETS + 4 * k: v for k, v in enumerate(want_offsets)}
    f32 = lambda u: struct.unpack("<f", struct.pack("<I", u))[0]
    seen, reached, sites, loads_seen, crash_sites = {}, set(), set(), [], {}
    for key in (("session",), ("pit",), ("bigforest",), *CRASHES):
        r = cars.run(*key)
        log = parse_cars_extra(r.wd / "cars.txt")
        marks = parse_polyram_marks(r.wd / "polyram.txt")
        ups = parse_polyram_log(r.wd / "polyram.txt")
        if key == ("session",):
            spans = [(c - 8, e) for _, c, e in _car_games(r, marks)]
        else:
            first = next(f for f in marks.car_frames if f > 1500)
            spans = [(first - 8, _game_end(r, first))]
        for lo, hi in spans:
            draws = [d for d in log.draws if lo <= d[0] < hi]
            assert draws, (key, "no draw logged", lo)
            first_car = lo + 8
            bad = [(f, c, rc, p) for f, c, rc, p in draws if _caller(c, CAR_CALLERS) and not p & 0x800000 and rc not in ALLOW_RECORDS]
            # the load's pass (the one long pass between the lock pass and the first car frame, by position) hands the drawer the
            # F-1's car table records: its car setup runs twice and the drawer between the two, after hook B (measured, fix round 2),
            # and hook A writes the fields only at the pass's end. Allowed exactly there and exactly those records.
            lock, span = _lock_to_first_car(cars, key, r, log, ups, first_car)
            early = [b_ for b_ in bad if span[0] < b_[0] <= span[1]]
            assert {b_[2] for b_ in early} <= cars.field_records, (key, "the load's pass draws other than the F-1's fields",
                                                                   sorted(hex(b_[2]) for b_ in early))
            assert [b_ for b_ in bad if b_ not in early] == [], (key, "car code drawing a ROM object",
                                                                 [(f, hex(c), hex(rc)) for f, c, rc, _ in bad if (f, c, rc, _) not in early][:8])
            in_spans = lambda rc: any(a <= rc < z for a, z in CAR_RECORD_SPANS)
            stray = [(f, hex(c), hex(rc)) for f, c, rc, p in draws if (p in f1_polys or in_spans(rc)) and not _caller(c, CAR_CALLERS)
                     and not _caller(c, ALLOW_CALLERS) and rc not in ALLOW_RECORDS]
            assert stray == [], (key, "an F-1 car object drawn by other code than the allowlisted", stray[:8])
            loads_seen.append((key, span, sorted({hex(b_[2]) for b_ in early})))
            seen.setdefault(key[0], set()).update(copies.get(p, hex(p)) for _, c, _, p in draws if _caller(c, CAR_CALLERS))
            reached |= {(_caller(c, CAR_CALLERS), copies.get(p, hex(p))) for _, c, _, p in draws if _caller(c, CAR_CALLERS)}
            reads = [x for x in log.offset_reads if lo <= x[0] < hi]
            for name, (plo, phi) in (("draw", (0xFF10F1, 0xFF13C2)), ("pitch and roll", (0xFED680, 0xFED800))):
                got = [(adr, v) for _, pc, adr, v in reads if plo <= pc < phi]          # every read (fix round 2), not the last
                assert got and all(abs(f32(v) - offsets_at[adr]) < 1e-6 for adr, v in got), (key, name, "offsets read", got[:6])
            writes = [w for w in log.body_writes if lo <= w[0] < hi and w[1] in DAMAGE_SITES]
            sites |= {hex(w[1]) for w in writes}
            if key in CRASHES:                          # the real crashes' own sites (the session's staged crash writes them too)
                crash_sites.setdefault(key, set()).update(hex(w[1]) for w in writes)
            body_halves = {rec["body"] & 0xFFFF, rec["body"] >> 16}
            assert all(w[2] in body_halves for w in writes), (key, "+0x18 written with another record", writes[:4])
        heavy = [(f.frame, f.need, f.skipped) for f in r.frames if f.frame >= spans[0][0] and (f.need > FRAME_BUDGET - MARGIN_FLOOR
                                                                                              or f.skipped)]
        assert heavy == [], (key, heavy[:5])
        if key == ("session",):
            windows = {}
            for f, w, on in log.damage:
                windows.setdefault(w, [None, None])[0 if on else 1] = f
            assert sorted(windows) == [1, 2, 3, 4, 5, 6], log.damage

            def in_w(w):
                lo, hi = windows[w][0] + 2, windows[w][1]
                return {copies[p] for _, ram, _ in log.states("objects", lo, hi) for p in ram}
            assert "body" in in_w(1) and "body_damaged" in in_w(2) | in_w(3) and "shadow_damage" in in_w(3), \
                [sorted(in_w(w)) for w in (1, 2, 3)]
            # in the cockpit view the damaged cockpit slots draw the car's cockpit body; the staged state takes the camera out of
            # the cockpit within window 5 (0xff0c66: the camera's distance test), after which the chase-view damaged slot is drawn
            assert "cockpit" in in_w(4) and "cockpit" in in_w(5), [sorted(in_w(w)) for w in (4, 5, 6)]
            assert [l for l in open(r.wd / "putback.txt") if l.startswith("B ")], "no put-back"
        elif key == ("pit",):
            from vrtools.mame.runner import PARK_FLAG, PIT_HANDLER
            stopped = [p.frame for p in parse_pit_log(r.wd / "pit.txt") if p.handler == PIT_HANDLER or p.flags & PARK_FLAG]
            assert stopped, "no pit stop in the pit run"
            crew = [d for d in log.draws if _caller(d[1], ALLOW_CALLERS) == "crew"]
            assert crew, "the crew's wheels not drawn in the pit run"
    assert ("player", "shadow_small") in reached, ("the small shadow never drawn by the player's code", sorted(reached))
    # over the real-crash runs only (fix round 3): each named site is reached by at least one of them
    real = sorted(k for k, v in crash_sites.items() if v)
    reached_by_crashes = set().union(*crash_sites.values()) if crash_sites else set()
    assert {"0xfeb8e7", "0xfec102"} <= reached_by_crashes, ("the real crashes' sites", {k: sorted(v) for k, v in crash_sites.items()})
    start_wheels = sorted(n for c, n in reached if c == "start routine")
    record_property("reached", {"objects": {k: sorted(v) for k, v in seen.items()}, "damage_sites": sorted(sites),
                                "real_crash_runs": {"_".join(map(str, k)): sorted(v) for k, v in crash_sites.items()},
                                "start_routine": start_wheels,
                                "load_pass": loads_seen})
    print({"objects": {k: sorted(v) for k, v in seen.items()}, "damage sites": sorted(sites),
           "real crashes": {"_".join(map(str, k)): sorted(v) for k, v in crash_sites.items()},
           "start routine": start_wheels, "load pass": loads_seen})


@_over("test_no_rendered_list_draws_an_f1_car_object")
def test_no_rendered_list_draws_an_f1_car_object(cars, record_property):
    """Fix round 2, item 1b: in every car's run (the session's two car's games, the pit run, Big Forest's standing start, the crash
    runs, every start straight and every race of the frame limits), from the first frame whose rendered list draws a car to the
    game's end, no rendered list holds an object the F-1 uses in any slot (CarSession.f1_records: the install's own F-1 cell
    values, every slot outside the car table, and the F-1 car table's fields), the crew's carried F-1 wheels aside (the same
    objects as the F-1's front and rear left wheels: who draws them is the who-draws test's). Every frame is covered: the state
    carried in at the first car frame, then every change (cars_log's O lines); every span of every run is asserted (the session's
    two car's games each). And on every one of those games, the frame-limit runs included, the lock-to-race check
    (`_lock_to_first_car`): one long pass between the lock pass and the first car frame, no car in a list rendered in between, the
    first car list polygon-RAM objects only."""
    from vrtools.mame.runner import parse_cars_extra, parse_polyram_log, parse_polyram_marks
    keys = [("session",), ("pit",), ("bigforest",), *CRASHES, *(("start", e) for e in range(COURSES_ON_THE_WHEEL)),
            *(("race", *x) for x in RACES)]
    found, locks = {}, {}
    for key in dict.fromkeys(keys):
        r = cars.run(*key)
        log, marks = parse_cars_extra(r.wd / "cars.txt"), parse_polyram_marks(r.wd / "polyram.txt")
        ups = parse_polyram_log(r.wd / "polyram.txt")
        first = next(f for f in marks.car_frames if f > 1500)
        spans = [(c, e) for _, c, e in _car_games(r, marks)] if key == ("session",) else [(first, _game_end(r, first))]
        assert len(spans) == (2 if key == ("session",) else 1), (key, "the car's games", spans)
        for k, (lo, hi) in enumerate(spans):               # every span of every run, keyed by both (fix round 3)
            name = "_".join(map(str, key)) + f"#{k}"
            locks[name] = _lock_to_first_car(cars, key, r, log, ups, lo)        # the lock to the race, on every car's run
            hits = [(f, sorted(hex(p) for p in rom - cars.crew_polys)) for f, _, rom in log.states("objects", lo, hi)
                    if rom - cars.crew_polys]
            found[name] = hits[:3]
    assert len(found) == len(dict.fromkeys(keys)) + 1, (len(found), sorted(found))     # (the crash runs are frame-limit runs too)
    bad = {k: v for k, v in found.items() if v}
    record_property("spans", sorted(found))
    record_property("locks", locks)
    print("spans", len(found), "locks", locks)
    assert bad == {}, ("rendered lists holding an F-1 car object", bad)


@_over("test_the_standing_start_scene_is_the_cars")
def test_the_standing_start_scene_is_the_cars(cars):
    """Fix round 2, item 2: Big Forest's standing start as the models recon's run v1 made it (the view presses VR2, VR3, VR4, VR1 from
    frame 1660): the car stands on the small shadow with its wheels on the `+0x191` path, the crew carrying wheels. With the car:
    the player's code draws the car's small shadow; the `+0x191` path draws the car's four wheel objects (each by its own site)
    and its translations are the car's hub places (the offsets that path reads: cars_log's X lines); the crew draws the F-1's
    wheels (allowlisted, ruling 5); the car-drawing code draws nothing else than polygon-RAM objects there (the who-draws test).
    The start routine 0xfc0656..0xfc08df (the recon's "start routine", [M] §5.1) did not run here nor in any other run: no jsr,
    bsr, branch or 32-bit pointer in the boot or program ROM names it (stage 2a, fix round 2); its sixteen sites (four wheel
    records, twelve offsets) are covered by test_cars_install's site test only."""
    from vrtools.arcade.cars import layout
    from vrtools.mame.runner import parse_cars_extra, parse_polyram_marks
    r = cars.run("bigforest")
    log, marks = parse_cars_extra(r.wd / "cars.txt"), parse_polyram_marks(r.wd / "polyram.txt")
    first_car = next(f for f in marks.car_frames if f > 1500)
    green = next(f for f, *_ in log.player if f > first_car and _[2] == 0x14)
    rec = cars.inst.records[cars.index]
    # a polygon-RAM pair is written once a game (cars_log), first in the load's pass: the who-draws log is read from the load on, and
    # the rendered lists of the standing start (sub-state +0x191 != 0) are read frame by frame from the O lines
    scene = [d for d in log.draws if first_car - 8 <= d[0] < green]
    assert any(_caller(c, CAR_CALLERS) == "player" and rc == rec["shadow_small"] for _, c, rc, _ in scene), "the small shadow"
    path = {rc for _, c, rc, _ in scene if 0xFF1273 <= c < 0xFF13C2}
    assert path == {rec[f"wheel_{w}"] for w in ("fl", "fr", "rl", "rr")}, ("the +0x191 path's wheels", sorted(hex(x) for x in path))
    assert any(_caller(c, ALLOW_CALLERS) == "crew" for _, c, _, _ in scene), "the crew's wheels"
    want = {layout.CELLS + layout.C_OFFSETS + 4 * k: v for k, v in enumerate(v for w in cars.car.wheel_offsets for v in w)}
    reads = [(adr, v) for f, pc, adr, v in log.offset_reads if first_car - 8 <= f < green and 0xFF1273 <= pc < 0xFF13C2]
    # the scene: from the first car frame while the player's sub-state +0x191 is not 0 (the wheels carried; back on before the green)
    on = next(p[0] for p in log.player if p[0] >= first_car and p[1] == 0)
    assert log.state_at("player", first_car)[1] and on - first_car >= 60, ("the standing start's scene", first_car, on)
    copies = cars.copies()
    shown = log.states("objects", first_car, on)
    need = {"shadow_small", "wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"}
    assert need <= {copies.get(p) for _, ram, _ in shown for p in ram}, "the standing start's car's objects not rendered"
    assert all(not (rom - cars.crew_polys) for _, _, rom in shown), "an F-1 car object rendered at the standing start"
    f32 = lambda u: struct.unpack("<f", struct.pack("<I", u))[0]
    assert reads and all(abs(f32(v) - want[adr]) < 1e-6 for adr, v in reads), ("the +0x191 path's offsets", reads[:6])
    assert not any(0xFC0656 <= c < 0xFC08E0 for _, c, _, _ in log.draws), "the start routine ran"
    print("standing start scene", first_car, on, "green", green, sorted(hex(x) for x in path))


@_over("test_car_frame_limits")
@pytest.mark.parametrize("kind", ["start", "race"])
def test_car_frame_limits(cars, record_property, kind):
    """Review Focus 4, the chase view (the cockpit's with its own camera is stage 2b's): with the car, every course's start
    straight ("start") and two laps of Island, Mountain and Beltway DRY and RAIN and of Island reverse DRY and RAIN ("race"): from
    the race's first logic frame, no stale display list, the overrun counter 0x501148 still, every pass under DEADLINE_MS (and in
    RAIN under the rain's cap), no pass needing more than 10 100 records or skipping a list. Cars stage 5 (the lead's ruling T5-R4):
    the rain's room (10 200 records drawn in RAIN) is test_car_rains_room, split so that it can hide no 60 fps limit."""
    from tests.test_frame_rate import _stale
    from tests.test_pack_rate import MARGIN_FLOOR
    from vrtools.arcade.budget import FRAME_BUDGET
    from vrtools.mame.framerate import DEADLINE_MS, RAIN_BUSY_MAX_MS
    keys = [("start", e) for e in range(COURSES_ON_THE_WHEEL)] if kind == "start" else [("race", *r) for r in RACES]
    worst, problems = {}, []
    for key in keys:
        r = cars.run(*key)
        st = r.stretch() if r.end else [f for f in r.frames if r.start and f.frame >= r.start]
        rain = kind == "race" and key[2]
        if len(st) < 300:
            problems.append((key, "too few passes", len(st)))
            continue
        cap = RAIN_BUSY_MAX_MS if rain else DEADLINE_MS
        w = {"need": max(f.need for f in st), "records": max(f.records for f in st), "busy_us": max(f.busy_us for f in st),
             "stale": _stale(r), "overrun": sorted({f.overrun for f in st})}
        worst["_".join(map(str, key))] = w
        if w["need"] > FRAME_BUDGET - MARGIN_FLOOR or any(f.skipped for f in st):
            problems.append((key, "records", w["need"], [f.frame for f in st if f.need > FRAME_BUDGET - MARGIN_FLOOR][:5]))
        if w["busy_us"] >= cap * 1000:
            problems.append((key, "busy", w["busy_us"], [f.frame for f in st if f.busy_us >= cap * 1000][:5]))
        if w["stale"] or len(w["overrun"]) != 1:
            problems.append((key, "stale or overrun", w["stale"][:5], w["overrun"]))
    record_property("worst", worst)
    print(worst)
    assert problems == [], problems


ON_LINE_OPEN = ("the owner's decision open on the rain's room on the racing line with the pace's first values (1 Dec), re-measured "
                "when the factors are final")
# car -> {case: (the on-line passes over 10 200, (first, last road point), the most records)} measured 1 Dec (the pace's first values,
# RECOVER 120), the only xfail case: the F-1 70'S on Island reverse RAIN, road points 133-138, 4 passes up to 10 337 records (need
# 8 549, the rain drew 1 740), at 312-313 km/h on the scripted line, no incident of the game's within RECOVER. Fix round 1
# (Important 1): the entry is the case's bound (tests/cars_rules.py, room_breaches), the marker on that one (car, case) only.
# Tuning 1 (2 Dec, each car's pace x 0.97), measured again on the tuned head: that case no longer goes over on the racing line (its
# gate passed: no pass over 10 200 on the line), so its entry and its marker are removed; no other case goes over on the line.
ROOM_ON_LINE: dict = {}
ROOM_KEYS = {"_".join(map(str, k)): k for k in [("race", *r) for r in RACES if r[1]]}


@pytest.mark.parametrize("cars,case", room_params(MATRIX["test_car_rains_room"], ROOM_KEYS, ROOM_ON_LINE, ON_LINE_OPEN),
                         indirect=["cars"])
def test_car_rains_room(cars, record_property, case):
    """Cars stage 5, the lead's ruling T5-R4: the rain's room (at most 10 200 records drawn, test_pack_rate's number) in each of the
    car's RAIN race runs (Island, Mountain, Beltway, Island reverse: `case`), from the race's first logic frame, on the passes ON the
    racing line (tests/cars_rules.py: the game's spin-out, crash or off-course state and RECOVER passes after it); off the racing
    line the passes over are recorded, the owner having answered "accept" to thinner rain off the racing line, as v0.5 does.

    Fix round 1 (Important 1): one test a (car, case). The (car, case) pairs ROOM_ON_LINE lists are expected to fail (ON_LINE_OPEN),
    and only the gate's own assert is under that marker: the run and its logs (h.txt finished, race.txt's off-course field, the rain's
    count, at least 300 passes) and the listed entry as the bound (no more passes, no other road points, no more records) are raised
    with pytest.fail, which the marker does not take."""
    from tests import cars_rules as R
    from tests.test_pack_rate import RECORDS_MAX
    key = ROOM_KEYS[case]
    try:
        r = cars.run(*key)
        st = r.stretch() if r.end else [f for f in r.frames if r.start and f.frame >= r.start]
        passes = [f.frame for f in st]
        records = {f.frame: f.records for f in st}
        gated, off = R.room(passes, records, R.incidents(r.wd, passes), RECORDS_MAX, index0=False)
        rp = R.road_points(r.wd)
        rain_logged = bool(R.rain_drawn(r.wd))
    except Exception as e:                             # noqa: BLE001 (a failed run, an unfinished log: never under the marker)
        pytest.fail(f"{cars.name} {case}: the run or its logs: {e}")
    over = [(f, records[f], rp.get(f)) for f in gated]
    record_property("over", {"off_line": R.recorded(passes, records, r.wd, rp, off),
                             "on_line": R.recorded(passes, records, r.wd, rp, gated)})
    R.room_gate(f"{cars.name} {case}", len(passes), rain_logged, over, ROOM_ON_LINE.get(cars.name, {}).get(case))


@_over("test_the_wheel_set_draws_its_even_frames_only")
def test_the_wheel_set_draws_its_even_frames_only(cars, record_property):
    """Stage 3b (deferred item 6a): the opponents' wheel set's draw (0xfefd0a, entry (+0xb4 >> 1) & 7) reads entries 0, 2, 4, 6 only, in
    v0.5's session (Island, the attract, Beltway, Mountain) and in every run of the car (its session, pit stop, standing start, start
    straights and races), and no write of an entity's +0xb4 has bit 1 set (wheelset_log.lua: the entries the draw's reads name, R12
    at its pc; every write of the sixteen +0xb4). Each run's log finished and its draw read some entry (an empty log fails)."""
    from vrtools.mame.runner import parse_wheelset_log, wheelset_problems
    keys = [("session", "v05")] + [k for name, ks in NEEDS.items() if name != "test_the_wheel_set_draws_its_even_frames_only"
                                   and cars.name in MATRIX[name] for k in ks if k[-1] != "v05"]
    seen, bad = {}, {}
    for key in dict.fromkeys(keys):
        r = cars.run(*key)
        w = parse_wheelset_log(r.wd / "wheelset.txt")
        name = "_".join(map(str, key))
        seen[name] = (sorted(w.reads), w.writes)
        if wheelset_problems(w):
            bad[name] = wheelset_problems(w)
    record_property("entries", seen)
    print(seen)
    assert bad == {}, bad
