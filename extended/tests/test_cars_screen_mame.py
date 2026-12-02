"""Cars stage 3a in MAME: the CAR SELECT screen of the normal PS2 Tracks set (tests/pack_sets.py's pack 2 with the cars: the screen
in, no car fixed). docs/superpowers/plans/2026-11-27-cars-stage-3a-select.md; Review Focus 1 (the player does nothing, or something
else, on CAR SELECT) and 2 (a stale car); gate 3.

The owner's choice (spec, "Why"): "CAR SELECT screen in the game (Recommended)", "Turning 3D car (Recommended)", with the mock

                CAR SELECT              10
          <      ( car, turning )      >
                    C O U P E
      F-1   F-1 70'S   PROTOTYPE  [COUPE]  CLASSIC
            STEER TO CHOOSE   GAS TO START

The runs (made together at the first test, JOBS MAME processes; carscreen_log.lua, polyram_log.lua, frame_rate.lua, stale_list.lua,
dirscreen_log.lua):
- ("car", k): Island, autoplay's own answer (the three screens on its C_ frames), CAR SELECT pushed right k times (VR_CAR_PATH; the
  wheel full right, then centred: the owner's stick's values), the gas at 1400 locking it on 1402; layer 0 dumped at DUMP.
- "timeout": the gas held from COURSE WEATHER's press on (dirscreen_drive.lua): CAR SELECT sees no edge and locks at its countdown.
- "held": COURSE WEATHER chosen RAIN with the wheel full right and kept full right into CAR SELECT, centred late, then one push.
- "wrap": two pushes left on the F-1, six right (the CLASSIC reached at the fourth), the gas.
- "manual": START held on the course select (autoplay's VR_MANUAL), the COUPE.
- "coin": a coin during CAR SELECT (test_inputs.lua), the PROTOTYPE.
- "operator": the operator's COURSE SELECT set (its poke): the SHIFT MODE SELECTOR, no CAR SELECT.
- "session": Review Focus 2 (race_end.lua): on Island highlight the F-1 70'S, the PROTOTYPE, the COUPE, back to the PROTOTYPE and
  lock it, a one-lap race to its finish, the attract; then on Beltway the COUPE; then on Mountain the F-1 70'S highlighted and the
  F-1 locked.
Needs MAME, VR_ROMDIR, VR_PS2_DISC and VR_V05_PS2_SET; skips without them (FAILS under VR_REQUIRE_REFERENCE_SETS=1)."""
import os
import shutil
import struct
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

DISC = os.environ.get("VR_PS2_DISC")
JOBS = 4
ISLAND, MOUNTAIN, BELTWAY = 3, 4, 5
SECONDS = 40
DUMP = 1398                                # layer 0 dumped here: every path's last step shown (autoplay's C_STEP + 4 pushes)
LOCK_FRAME, LOAD_FRAME = 1402, 1600        # autoplay's answer: CAR SELECT locks where COURSE WEATHER locked on v0.5's set
SESSION_SECONDS = 470
OPERATOR_POKE = "40dca1=2,501103=2"        # test_tgp_build.test_operator_fixed_course_still_loads_the_original's
SESSION_PATHS = ("RRRL", "RRR", "RL")      # Island: the PROTOTYPE (after three others highlighted); Beltway: the COUPE; Mountain: the F-1
SESSION_CARS = (2, 3, 0)
SHIFT_MODE_SELECTOR = 0xFC29B3            # the select entity's handler while the operator's SHIFT MODE SELECTOR is up (0xfc298a writes it)
LOCK_PASS = 8                              # frames either side of a load in which its lock pass's list is rendered
SETTLE = 8                                 # frames from a load to its car setup's end (tests/test_cars_slots_mame.py's)
# dirscreen_drive.lua's schedules (W: the course's wheel): the course pressed at 1200, COURSE DIRECTION at 1230, COURSE WEATHER at
# 1300 (autoplay's C_ frames); CAR SELECT opens 34 frames after the weather's lock and is drawn 4-6 frames later
_SCREENS = "1200:255:W,1210:0:128,1230:255:128,1236:0:128"
DRIVES = {"timeout": _SCREENS + ",1300:255:128",                                 # the gas held from the weather's press on
          "held": _SCREENS + ",1284:0:255,1300:255:255,1306:0:255,1420:0:128,1440:0:255,1444:0:128,1480:255:128",
          "wrap": _SCREENS + ",1300:255:128,1306:0:128" + "".join(f",{1346 + 10 * i}:0:{v},{1350 + 10 * i}:0:128"
                                                                  for i, v in enumerate((0, 0, 255, 255, 255, 255, 255, 255)))
          + ",1440:255:128",
          # fix round 1 (minor 4): the wheel full right one logic frame before the gas, so the step and the lock fall on one pass
          "steplock": _SCREENS + ",1300:255:128,1306:0:128,1364:0:255,1366:255:255,1372:0:128"}
COURSE_CAR = {0: 1, 1: 2, 2: 3, 3: 4, 4: 1, 5: 2}   # fix round 1: the car locked on each course of the wheel (pushes right)
DRY_PATH = "RR"                                   # fix round 1: the PROTOTYPE on the set built without the weather
SECONDS_OF = {"timeout": 45, "held": SECONDS, "wrap": SECONDS, "manual": SECONDS, "coin": SECONDS, "operator": 50}
HELD_CENTRED, HELD_PUSH = 1420, 1440


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, reference_set, required_ps2_disc
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()
    reference_set("VR_V05_PS2_SET")


class Run:
    def __init__(self, wd: Path):
        from tests.test_frame_rate import Run as RateRun
        from vrtools.mame.runner import parse_carscreen_log, parse_polyram_log, parse_polyram_marks, parse_stale_log
        self.wd = wd
        self.rate = RateRun(wd, finish=False)
        self.frames = self.rate.frames
        self.screen = parse_carscreen_log(wd / "screen.txt")
        self.uploads = parse_polyram_log(wd / "polyram.txt")
        self.marks = parse_polyram_marks(wd / "polyram.txt")
        self.stale = set(parse_stale_log(wd / "stale_list.txt"))
        self.banks = self.marks.banks

    def ram_sets(self, lo: int, hi: int) -> list:
        """[(frame, the poly_adr drawn from polygon RAM)] over frames [lo, hi): the set carried in at `lo`, then each change inside."""
        return [(lo, self.marks.ram_objects_at(lo))] + [(f, objs) for f, objs in self.marks.ram_sets if lo < f < hi]

    def loads(self) -> list[int]:
        """The frames the mode byte first reads 0x11 after another mode (each race's load)."""
        out, last = [], None
        for f in self.screen.frames:
            if f.mode == 0x11 and last != 0x11:
                out.append(f.frame)
            last = f.mode
        return out


class Session:
    def __init__(self, romset_zip: Path, base: Path, tmp_path_factory):
        from tests.pack_sets import arcade_cars, built
        from tests.reference_sets import reference_set
        from vrtools.arcade.cars import install, layout, screen
        from vrtools.arcade.romset import RomSet, V60_PROGRAM
        self.base = base
        self.set = built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC)              # the normal build: the cars, CAR SELECT
        self.rs = RomSet.from_zip(self.set / "vr.zip", verify=False)
        v05 = RomSet.from_zip(reference_set("VR_V05_PS2_SET") / "vr.zip", verify=False)   # the --no-cars build, member for member
        self.cars = arcade_cars(DISC)
        _, self.inst = install._install(v05, self.cars, None)                               # where the install put everything
        blk = layout.block("cars screen")
        self.entries = screen.cars_of(v05, self.inst)
        inputs = screen.inputs_of(v05, self.inst)
        self.lay = screen.code_layout(blk.start, inputs)
        code = b"".join(screen.routines(blk.start, self.lay, inputs).values())
        assert self.rs.program[blk.start - V60_PROGRAM:blk.start - V60_PROGRAM + len(code)] == code, "the set's screen is not this tree's"
        self.carsel = self.lay["carsel"]
        self.romset_zip, self.tmp, self._dry = romset_zip, tmp_path_factory, None
        self.runs, self.failed, self._lock = {}, {}, threading.Lock()

    def dry_set(self) -> Path:
        """Fix round 1: pack 2 built without the weather, the cars on (`--no-weather`): CAR SELECT follows COURSE DIRECTION."""
        from tests.pack_sets import built
        if self._dry is None:
            self._dry = built("ps2", self.romset_zip, self.tmp, ps2_disc=DISC, weather=False)
        return self._dry

    def _env(self, wd: Path, entry: int, lua: list) -> dict:
        from vrtools.arcade.cars import layout, screen
        from vrtools.arcade.course import DIRECTION_RAM
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.select import wheel_for
        from vrtools.mame.runner import LUA_DIR
        return {"VR_COURSE": "0", "VR_SNAPS": "", "VR_WHEEL": str(wheel_for(entry, PS2.menu)), "VR_FRAME_LOG": str(wd / "frames.txt"),
                "VR_STALE_LOG": str(wd / "stale_list.txt"), "VR_CARSCREEN_LOG": str(wd / "screen.txt"),
                "VR_CARSCREEN_CELLS": f"{screen.CELLS:x}", "VR_CARS_BYTE": f"{layout.CAR_BYTE:x}",
                "VR_DIRECTION_RAM": f"{DIRECTION_RAM:x}", "VR_POLYRAM_LOG": str(wd / "polyram.txt"), "VR_DIR_LOG": str(wd / "dir.txt"),
                "VR_CARSCREEN_TILES": str(DUMP),
                "VR_EXTRA_LUA": ";".join(str(LUA_DIR / x) for x in ["carscreen_log.lua", "polyram_log.lua"] + lua)}

    def _make(self, key):
        from tests.test_pack_rate import COURSES
        from vrtools.arcade.course import course_entry_at, road_lines
        from vrtools.arcade.directory import decode_directory
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.select import wheel_for
        from vrtools.mame.runner import LUA_DIR, cars_env, run_mame, write_centreline
        wd = self.base / "_".join(str(k) for k in key)
        wd.mkdir(parents=True, exist_ok=True)
        lua, seconds = [], SECONDS_OF.get(key[0], SECONDS)
        entry = ISLAND
        extra = {}
        set_dir = self.set
        if key[0] == "car":
            extra["VR_CAR_PATH"] = "R" * key[1]
        elif key[0] == "course":
            entry = key[1]
            extra["VR_CAR_PATH"] = "R" * COURSE_CAR[entry]
        elif key[0] == "dry":
            set_dir = self.dry_set()
            extra["VR_CAR_PATH"] = DRY_PATH
        elif key[0] in DRIVES:
            lua = ["dirscreen_drive.lua"]
            extra.update({"VR_DIR_ANSWER": "0", "VR_DIR_DRIVE": DRIVES[key[0]].replace("W", str(wheel_for(entry, PS2.menu)))})
        elif key[0] == "manual":
            extra.update({"VR_MANUAL": "1", "VR_CAR_PATH": "RRR"})
        elif key[0] == "coin":
            lua = ["test_inputs.lua"]
            extra.update({"VR_CAR_PATH": "RR", "VR_TEST_INPUT": "1350:Coin 1:8", "VR_TEST_LOG": str(wd / "inputs.txt")})
        elif key[0] == "operator":
            extra["VR_POKE"] = OPERATOR_POKE
            entry = 0
        elif key[0] == "session":
            d = decode_directory(self.rs)

            def line_of(e, li):
                return [(p.x, p.z) for p in road_lines(self.rs, course_entry_at(self.rs, d[e].bank, window_base=d[e].header_base))[li]]
            lua = ["race_end.lua", "cars_log.lua"]
            from vrtools.arcade.course import DIRECTION_RAM
            f1 = sorted({struct.unpack_from("<I", self.rs.program, r - 0x200000)[0] for r in (self.entries[0].body,)})
            extra.update({"VR_CAR_PATH": SESSION_PATHS[0], "VR_END_LOG": str(wd / "end.txt"), "VR_DIRECTION_RAM": f"{DIRECTION_RAM:x}",
                          "VR_END_NEXT": f"{wheel_for(BELTWAY, PS2.menu)}:0:0:{SESSION_PATHS[1]};"
                                         f"{wheel_for(MOUNTAIN, PS2.menu)}:0:0:{SESSION_PATHS[2]}",
                          "VR_END_NEXT_LINE": str(write_centreline(wd / "l2.csv", line_of(BELTWAY, COURSES["beltway"][1]))),
                          "VR_AUTOPILOT": str(write_centreline(wd / "line.csv", line_of(ISLAND, 0))), "VR_AUTOPILOT_LOOKAHEAD": "3",
                          **cars_env(wd / "cars.txt", f1)})
            seconds = SESSION_SECONDS
        env = {**self._env(wd, entry, lua), **extra}
        run_mame(LUA_DIR / "autoplay.lua", seconds, wd, set_dir, env=env, timeout=5400)
        return Run(wd)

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
        keys = sorted((k for k in dict.fromkeys(keys) if k not in self.runs), key=lambda k: k[0] != "session")
        with ThreadPoolExecutor(JOBS) as ex:
            list(ex.map(make, keys))

    def run(self, *key):
        if key in self.failed:
            raise AssertionError(f"the run {key} failed: {self.failed[key]!r}") from self.failed[key]
        if key not in self.runs:
            self.runs[key] = self._make(key)
        return self.runs[key]


NEEDS = {"test_each_car_is_reached_and_locked": lambda p: [("car", p["k"])],
         "test_every_pass_of_the_screen_holds_the_frame": lambda p: [p["key"]],
         "test_the_preview_is_in_polygon_ram_before_it_is_drawn": lambda p: [p["key"]],
         "test_the_lettering_is_the_mocks": lambda p: [("car", p["k"])],
         "test_doing_nothing_gives_the_f1_at_the_countdown": lambda p: [("timeout",)],
         "test_a_wheel_held_over_from_course_weather_moves_nothing_until_centred": lambda p: [("held",)],
         "test_start_held_on_the_course_select_still_gives_the_manual_box": lambda p: [("manual",)],
         "test_a_coin_during_the_screen_breaks_nothing": lambda p: [("coin",)],
         "test_no_wrap_at_either_end": lambda p: [("wrap",)],
         "test_the_operators_fixed_course_shows_no_car_select_and_runs_the_f1": lambda p: [("operator",)],
         "test_the_bank_is_the_select_screens_before_every_write": lambda p: [("car", 4), ("session",)],
         "test_no_slot_or_copy_is_left_from_a_previous_car": lambda p: [("session",)],
         "test_car_select_opens_on_every_course": lambda p: [("course", p["entry"])],
         "test_the_no_weather_set_chains_off_course_direction": lambda p: [("dry",)],
         "test_a_lock_on_a_steps_pass_still_shows_the_locked_car": lambda p: [("steplock",)]}
_SESSION: dict = {}


@pytest.fixture
def screen_runs(request, tmp_path_factory) -> Session:
    if "s" not in _SESSION:
        from tests.reference_sets import required_romset_zip
        s = Session(required_romset_zip(), tmp_path_factory.mktemp("cars_screen"), tmp_path_factory)
        keys = []
        for i in request.session.items:
            name = getattr(i, "originalname", i.name)
            if name in NEEDS:
                keys += NEEDS[name](getattr(getattr(i, "callspec", None), "params", {}))
        s.prefetch(keys)
        _SESSION["s"] = s
    return _SESSION["s"]


# ---- helpers -----------------------------------------------------------------------------------------------------------------------
def _window(s: Session, r: Run):
    """(first frame CAR SELECT's handler is the entity's, the first frame of the race load after it): the screen and its lock's 198
    frames; AssertionError when the screen never opened, never locked, or no race loaded after it (an empty window fails)."""
    from vrtools.arcade.cars import screen
    frames = r.screen.frames
    first = next((f.frame for f in frames if f.handler == s.carsel), None)
    assert first is not None, (r.wd, "CAR SELECT never became the select entity's handler")
    assert any(f.state == screen.OPEN for f in frames if f.frame >= first), (r.wd, "CAR SELECT never opened")
    lock = next((f.frame for f in frames if f.frame >= first and f.state == screen.LOCKED), None)
    assert lock is not None, (r.wd, "CAR SELECT never locked")
    load = next((f.frame for f in frames if f.frame > lock and f.mode == 0x11), None)
    assert load is not None, (r.wd, "no race loaded after CAR SELECT's lock")
    return first, lock, load


def _at(frames, frame: int):
    """The S line in force at `frame` (the last at or before it)."""
    got = None
    for f in frames:
        if f.frame > frame:
            break
        got = f
    assert got is not None, ("no screen state at", frame)
    return got


def _fields_at(frames, frame: int):
    """cars_log.lua's F line in force at `frame` (the last at or before it), or None."""
    got = None
    for f in frames:
        if f.frame > frame:
            break
        got = f
    return got


def _car_records(s: Session, k: int) -> int:
    """Car k's body and four wheels' records (the turning car's), read from the records the screen draws."""
    from vrtools.arcade.cars import layout
    from vrtools.arcade.romset import V60_PROGRAM
    cells = s.entries[k].cells - V60_PROGRAM
    recs = [s.entries[k].body] + [struct.unpack_from("<I", s.rs.program, cells + layout.C_WHEELS + 4 * w)[0] for w in range(4)]
    return sum(struct.unpack_from("<I", s.rs.program, rec - V60_PROGRAM + 8)[0] for rec in recs)


def _whole_copy_problems(s: "Session", r: "Run", load: int, car: int) -> list:
    """Each upload of car `car`'s whole copy (its image's pieces: address, words, the words' sum) that the lock pass's list (the uploads
    rendered within LOCK_PASS frames of the load) does not carry as the last upload at that address: [(address, wanted, found)]."""
    img = s.inst.images[car]
    out = []
    for off, adr, n in img.chunk1 + img.chunk2:
        want = (n, sum(struct.unpack_from(f"<{n}I", img.words, 4 * off)) & 0xFFFFFFFF)
        got = [(u.words, u.sum) for u in r.uploads if u.adr == adr and load - LOCK_PASS <= u.frame <= load + LOCK_PASS]
        if not got or got[-1] != want:
            out.append((hex(adr), want, got[-1] if got else None))
    return out if img.chunk1 else [("no pieces", car)]


def _r10(f) -> int:
    return (f.wheel + f.previous) >> 1


def _race_index(r: Run, load: int) -> set[int]:
    """Every index the screen log shows at the load and in the race modes (0x11-0x14) after it; empty when no race mode follows."""
    race = [f for f in r.screen.frames if f.frame > load and 0x12 <= f.mode <= 0x14]
    return {_at(r.screen.frames, load).index} | {f.index for f in r.screen.frames if f.frame >= load and 0x11 <= f.mode <= 0x14} \
        if race else set()


# ---- the five cars, the passes, the copy, the lettering ----------------------------------------------------------------------------
@pytest.mark.parametrize("k", range(5))
def test_each_car_is_reached_and_locked(screen_runs, k):
    """Gate 3: pushed right k times (the wheel full right, then centred), car k is shown after each push one car on (0, 1, .., k)
    and locked by the gas edge on autoplay's frame; the index is 0 until the lock (CAR SELECT is its only writer in a normal build),
    k from the lock, at the race load and through the race."""
    s = screen_runs
    r = s.run("car", k)
    first, lock, load = _window(s, r)
    shown = [f.shown for f in r.screen.frames if first <= f.frame < lock]
    seq = [v for i, v in enumerate(shown) if i == 0 or v != shown[i - 1]]
    assert seq == list(range(k + 1)), (r.wd, seq)
    assert lock == LOCK_FRAME and load == LOAD_FRAME, (r.wd, lock, load)
    assert {f.index for f in r.screen.frames if f.frame < lock and f.mode == 0x10} == {0}, (r.wd, "the index written before the lock")
    assert _at(r.screen.frames, lock).index == k and _race_index(r, load) == {k}, (r.wd, _race_index(r, load))


SCREEN_KEYS = [("car", k) for k in range(5)] + [("wrap",), ("held",), ("coin",), ("timeout",), ("dry",), ("steplock",)]


@pytest.mark.parametrize("key", SCREEN_KEYS, ids=lambda k: "_".join(str(x) for x in k))
def test_every_pass_of_the_screen_holds_the_frame(screen_runs, key, record_property):
    """Every pass from CAR SELECT's first (the weather's look held) to the race load (its lock's 198 frames, the car still turning)
    is under DEADLINE_MS, writes a fresh list (no stale list), skips no object list, and the overrun counter 0x501148 stands still;
    the passes before the first drawn car (the hold, the open pass with the frame-end wait and the clears, the drawing phases) draw
    no record, and cars are drawn after them. Recorded: the busiest pass, the busiest pass that draws a car per car shown, the step
    passes and the copy passes."""
    from vrtools.mame.framerate import DEADLINE_MS
    s = screen_runs
    r = s.run(*key)
    first, lock, load = _window(s, r)
    passes = [f for f in r.frames if first <= f.frame <= load]
    assert len(passes) > 50, (r.wd, len(passes))
    over = [(f.frame, f.busy_us) for f in passes if f.busy_us >= DEADLINE_MS * 1000]
    stale = sorted(f.frame for f in passes if f.frame in r.stale)
    assert over == [] and stale == [] and not any(f.skipped for f in passes), (r.wd, over, stale)
    assert len({f.overrun for f in passes}) == 1, (r.wd, sorted({f.overrun for f in passes}))
    car_min = min(_car_records(s, k) for k in range(5))                                 # the lightest car: body and four wheels
    drawn = next(f.frame for f in r.screen.frames if f.frame >= first and f.yaw > 0)    # the first pass that drew a car ended here
    before = [f for f in passes if f.frame <= drawn]
    assert before and all(f.records < car_min for f in before), (r.wd, [(f.frame, f.records) for f in before if f.records >= car_min])
    assert any(f.records >= car_min for f in passes if f.frame > drawn), (r.wd, "no car drawn")
    by_car = {}
    for f in passes:
        if f.records >= car_min:
            car = _at(r.screen.frames, f.frame - 1).shown
            by_car[car] = max(by_car.get(car, 0), f.busy_us)
    busiest = max(passes, key=lambda f: f.busy_us)
    assert busiest.records < car_min, (r.wd, "the busiest pass draws a car", busiest)
    record_property("busiest_pass", (busiest.frame, busiest.busy_us))
    record_property("car_pass_us_by_car", by_car)
    record_property("no_car_passes_us", sorted({f.busy_us for f in passes if f.frame > drawn and f.records < car_min}))


PREVIEW_KEYS = [("car", k) for k in range(1, 5)] + [("wrap",)]


@pytest.mark.parametrize("key", PREVIEW_KEYS, ids=lambda k: "_".join(str(x) for x in k))
def test_the_preview_is_in_polygon_ram_before_it_is_drawn(screen_runs, key):
    """Every list rendered before the race load that draws from polygon RAM draws exactly one car's preview (its body and its four
    wheels at the addresses its whole copy gives them), that car's body and wheels uploaded (their words' sums) in an earlier frame
    and not overwritten by another car's since; the F-1 is never drawn from polygon RAM; each car shown is drawn (none missing).
    Two cars whose copies lie alike draw the same addresses (phase 98: the F-1 70'S and the COUPE, the PROTOTYPE and the CLASSIC
    have bodies, lighter copies and cockpits of the same lengths): the one drawn is the one whose words were uploaded. Fix round 1
    of phase 98: frame by frame, the car drawn is the car the screen shows (CS_SHOWN) at that frame; on a step's pass (CS_LOADED
    cleared to NONE: the screen draws no car on it) the list rendered may still draw the car shown the frame before, and only then."""
    from vrtools.arcade.cars import screen
    s = screen_runs
    r = s.run(*key)
    first, lock, load = _window(s, r)
    sums = {}
    for k in range(1, 5):
        img = s.inst.images[k]
        words = lambda a, n: sum(struct.unpack_from(f"<{n}I", img.words, 4 * (a - 0x800000))) & 0xFFFFFFFF
        (_, a0, n0), (_, a1, n1) = s.entries[k].rows
        drawn = frozenset(img.starts[n] for n in ("body", "wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"))
        sums[k] = (drawn, (a0, n0, words(a0, n0)), (a1, n1, words(a1, n1)))
    seen = set()

    def last_upload(frame, a):
        last = [u for u in r.uploads if u.frame < frame and u.adr == a]
        return (last[-1].words, last[-1].sum) if last else None
    for frame in range(first, load):
        objs = r.marks.ram_objects_at(frame)
        if not objs:
            continue
        cands = [k for k, v in sums.items() if v[0] == objs]
        assert cands, (r.wd, frame, sorted(hex(o) for o in objs))
        car = next((k for k in cands if all(last_upload(frame, a) == (n, sm) for a, n, sm in sums[k][1:])), None)
        assert car is not None, (r.wd, frame, cands, [(hex(a), last_upload(frame, a)) for a, _, _ in sums[cands[0]][1:]])
        seen.add(car)
        now, before = _at(r.screen.frames, frame), _at(r.screen.frames, frame - 1)
        assert car == now.shown or (now.loaded == screen.NONE and car == before.shown), \
            (r.wd, frame, "drawn", car, "shown", now.shown, "loaded", now.loaded, "shown the frame before", before.shown)
    shown = {f.shown for f in r.screen.frames if first <= f.frame < lock and f.state == screen.OPEN and f.loaded == f.shown}
    assert shown - {0} and shown - {0} <= seen, (r.wd, shown, seen)


def _hud_text(words, orv: int):
    """The 8 x 16 font's cells decoded (hudname.PRINTER: glyph (attr << 7) - 0x40 + 2 ch | or-word on the row): [(attr, char)]."""
    from vrtools.arcade.cars import screen
    table = {(((a << 7) - 0x40 + 2 * c) | orv) & 0xFFFF: (a, chr(c)) for a in (screen.WHITE, screen.ORANGE) for c in range(0x20, 0x7F)}
    return [table.get(w, (None, None)) for w in words]


LABEL_GLYPHS = 0x2F2456                    # the labels' printer's glyph table (0xffe8fb: six cell bytes a character, (ch & 0x3f) * 6)


def _title_cells(ch: str, orv: int, base: int) -> tuple:
    """The six cells (2 x 3, row by row) the countdown's font printer (dirscreen.TITLE_PRINT, 0xff870d) writes for `ch`: its first
    cell ((ch - 0x20) * 6 + the base word [0x501438] with its low half shifted 7) or-ed with [0x50143c], then the next five."""
    r2 = (base & 0xFFFF0000) | ((base << 7) & 0xFFFF)
    first = (((ord(ch) - 0x20) * 6 + r2) | orv) & 0xFFFFFFFF
    return tuple((first + k) & 0xFFFF for k in range(6))


def _label_cells(rs, ch: str, attr: int) -> tuple:
    """The six cells (2 x 3, row by row) the labels' printer (0xffe8fb) writes for `ch` in colour `attr`: attr or-ed with the glyph
    table's six bytes for (ch & 0x3f), read from the set."""
    from vrtools.arcade.romset import V60_PROGRAM
    a = LABEL_GLYPHS + 6 * (ord(ch) & 0x3F) - V60_PROGRAM
    return tuple(attr | b for b in rs.program[a:a + 6])


@pytest.mark.parametrize("k", range(5))
def test_the_lettering_is_the_mocks(screen_runs, k):
    """Layer 0 at DUMP with car k shown, every word read back exactly: the row of names is the mock's row in the game's 8 x 16 font
    (its second glyph row under it), white, car k's name and its brackets in orange; the instruction reads `STEER TO CHOOSE   GAS TO
    START`, white; the title reads `CAR SELECT` in the countdown's font, the cleared layer either side; the big name is car k's name
    letter-spaced in the labels' font, yellow; `<` beside the car unless k is the first, `>` unless the last (the font's space there:
    the builder's choice where the mock is silent, not the mock's)."""
    from vrtools.arcade.cars import screen
    s = screen_runs
    r = s.run("car", k)
    assert DUMP in r.screen.tiles, (r.wd, "no tile dump")
    orv, rows, base = r.screen.tiles[DUMP]
    hl, col = screen.highlight(k)
    want = list(screen.ROW)
    at = col - screen.ROW_CELL[1]
    want[at:at + len(hl)] = hl
    row, c0 = screen.ROW_CELL
    got = _hud_text(rows[row][c0:c0 + len(screen.ROW)], orv & 0xFFFF)
    assert "".join(ch or "?" for _, ch in got) == "".join(want), (r.wd, got)
    assert [a for a, _ in got] == [screen.ORANGE if at <= i < at + len(hl) else screen.WHITE for i in range(len(want))]
    assert rows[row + 1][c0:c0 + len(want)] == [w + 1 for w in rows[row][c0:c0 + len(want)]]
    ir, ic = screen.INSTRUCTION_CELL
    got = _hud_text(rows[ir][ic:ic + len(screen.INSTRUCTION)], orv & 0xFFFF)
    assert "".join(ch or "?" for _, ch in got) == screen.INSTRUCTION and {a for a, _ in got} == {screen.WHITE}, (r.wd, got)
    glyph = lambda r0, c0: tuple(rows[r0 + y][c0 + x] for y in range(3) for x in range(2))
    cleared = rows[47][0]                                     # a cell of layer 0 nothing prints on (the layer's clear)
    tr, tc = screen.TITLE_CELL
    for i, ch in enumerate(screen.TITLE):
        assert glyph(tr, tc + 2 * i) == _title_cells(ch, orv, base), (r.wd, "title", i, ch)
    assert rows[tr][:tc] == [cleared] * tc and rows[tr][tc + 2 * len(screen.TITLE):] == [cleared] * (64 - tc - 2 * len(screen.TITLE))
    br, bc = screen.BIG_CELL
    for i, ch in enumerate(screen.big_name(screen.NAMES[k])):
        assert glyph(br, bc + 2 * i) == _label_cells(s.rs, ch, screen.LABEL_YELLOW), (r.wd, "big name", i, ch)
    for cell, ch in zip(screen.ARROW_CELLS, ("<" if k > 0 else " ", ">" if k < 4 else " ")):
        assert glyph(*cell) == _title_cells(ch, orv, base), (r.wd, "arrow", cell, ch)


# ---- Review Focus 1 ------------------------------------------------------------------------------------------------------------------
def test_doing_nothing_gives_the_f1_at_the_countdown(screen_runs):
    """The gas held from COURSE WEATHER's press (no edge on CAR SELECT) and the wheel centred: CAR SELECT stays on the F-1, locks
    when its countdown reaches LOCK_TIMER (its 10 counts run out, about 2 x 288 frames after it opened), and the race loads with the
    F-1: no stuck screen."""
    from vrtools.arcade.cars import screen
    from vrtools.arcade.dirscreen import LOCK_TIMER
    s = screen_runs
    r = s.run("timeout")
    first, lock, load = _window(s, r)
    opened = next(f.frame for f in r.screen.frames if f.frame >= first and f.state == screen.OPEN)
    assert {f.shown for f in r.screen.frames if opened <= f.frame <= lock} == {0}, r.wd
    before = _at(r.screen.frames, lock - 1)
    assert before.timer <= LOCK_TIMER + 1 and lock - opened >= 2 * (0x140 - LOCK_TIMER) - 8, (r.wd, before, opened, lock)
    assert _at(r.screen.frames, lock).index == 0 and _race_index(r, load) == {0}, r.wd


def test_a_wheel_held_over_from_course_weather_moves_nothing_until_centred(screen_runs):
    """COURSE WEATHER chosen RAIN with the wheel full right, the wheel kept full right into CAR SELECT: nothing moves (the F-1 shown,
    the latch set) until the wheel has come back inside the centre band; a fresh push after that moves one car; the weather is
    RAIN and the race the F-1 70'S."""
    from vrtools.arcade.cars import screen
    from vrtools.mame.runner import parse_dir_log
    s = screen_runs
    r = s.run("held")
    first, lock, load = _window(s, r)
    opened = next(f.frame for f in r.screen.frames if f.frame >= first and f.state == screen.OPEN)
    assert _r10(_at(r.screen.frames, opened)) > screen.PUSH, (r.wd, "the wheel was not held over when CAR SELECT opened")
    centred = next(f.frame for f in r.screen.frames if f.frame > opened and abs(_r10(f)) <= screen.BAND)
    assert centred >= HELD_CENTRED, (r.wd, centred)
    held = [f for f in r.screen.frames if opened <= f.frame < centred]
    assert held and {f.shown for f in held} == {0} and {f.latch for f in held} == {1}, (r.wd, sorted({(f.shown, f.latch) for f in held}))
    stepped = next(f.frame for f in r.screen.frames if f.frame > centred and f.shown != 0)
    assert stepped > HELD_PUSH and _at(r.screen.frames, stepped).shown == 1, (r.wd, stepped)
    assert _at(r.screen.frames, lock).index == 1 and _race_index(r, load) == {1}, r.wd
    weather = [d.armed for d in parse_dir_log(r.wd / "dir.txt") if d.frame >= load and d.mode == 0x11]
    assert weather and weather[0] == 1, (r.wd, "the weather byte at the load", weather[:1])


def test_start_held_on_the_course_select_still_gives_the_manual_box(screen_runs):
    """START held on the course select (autoplay's VR_MANUAL): the manual box (0x501936 = 1) at CAR SELECT's lock, the race load and
    through the race, as in v0.5; the COUPE chosen."""
    s = screen_runs
    r = s.run("manual")
    first, lock, load = _window(s, r)
    assert {f.manual for f in r.screen.frames if lock <= f.frame and 0x10 <= f.mode <= 0x14} == {1}, r.wd
    assert _race_index(r, load) == {3}, r.wd


def test_a_coin_during_the_screen_breaks_nothing(screen_runs):
    """A coin inserted while CAR SELECT is open: the screen goes on, locks on autoplay's frame with the car steered to (the
    PROTOTYPE) and the race loads on its frame."""
    from vrtools.arcade.cars import screen
    s = screen_runs
    r = s.run("coin")
    first, lock, load = _window(s, r)
    coin = [int(l.split()[1]) for l in open(r.wd / "inputs.txt") if l.startswith("I ") and "Coin" in l]
    opened = next(f.frame for f in r.screen.frames if f.frame >= first and f.state == screen.OPEN)
    assert coin and opened < coin[0] < lock, (r.wd, coin, opened, lock)
    assert (lock, load) == (LOCK_FRAME, LOAD_FRAME) and _race_index(r, load) == {2}, (r.wd, lock, load)


def test_no_wrap_at_either_end(screen_runs):
    """Two pushes left on the F-1 move nothing (each sets the latch); six pushes right reach the CLASSIC at the fourth and the last
    two move nothing; the CLASSIC is locked."""
    s = screen_runs
    r = s.run("wrap")
    first, lock, load = _window(s, r)
    from vrtools.arcade.cars import screen
    opened = next(f.frame for f in r.screen.frames if f.frame >= first and f.state == screen.OPEN)   # the latch set at the open
    frames = [f for f in r.screen.frames if opened <= f.frame < lock]
    shown = [f.shown for f in frames]
    assert [v for i, v in enumerate(shown) if i == 0 or v != shown[i - 1]] == [0, 1, 2, 3, 4], r.wd
    latch_sets = sum(1 for a, b in zip(frames, frames[1:]) if a.latch == 0 and b.latch == 1)        # one a push
    assert latch_sets == 8, (r.wd, latch_sets)
    assert _race_index(r, load) == {4}, r.wd


# ---- the operator's fixed course ---------------------------------------------------------------------------------------------------
def test_the_operators_fixed_course_shows_no_car_select_and_runs_the_f1(screen_runs):
    """The operator's COURSE SELECT set (its poke): the game reaches its race through the SHIFT MODE SELECTOR, CAR SELECT's handler is
    never the select entity's, the direction word's phase never CAR SELECT's, the index is 0 at the load and through the race, and
    nothing is uploaded to or drawn from polygon RAM."""
    from vrtools.arcade.cars import screen
    s = screen_runs
    r = s.run("operator")
    loads = r.loads()
    assert loads, (r.wd, "no race loaded")
    assert not any(f.handler == s.carsel or f.phase == screen.CARS_PHASE for f in r.screen.frames), r.wd
    assert any(f.handler == SHIFT_MODE_SELECTOR for f in r.screen.frames if f.frame < loads[0]), (r.wd, "no SHIFT MODE SELECTOR")
    assert any(f.mode in (0x13, 0x14) for f in r.screen.frames if f.frame > loads[0]), (r.wd, "no race")
    assert {f.index for f in r.screen.frames if f.frame >= loads[0]} == {0}, r.wd
    assert r.uploads == [] and not any(objs for _, objs in r.marks.ram_sets), r.wd


# ---- the bank (deferred from stage 0) ------------------------------------------------------------------------------------------------
def test_the_bank_is_the_select_screens_before_every_write(screen_runs, record_property):
    """Every write of the bank register by CAR SELECT's copy and by hook A in the lock pass maps data bank 1 and then puts back 0x01:
    the value the last write before each of those pairs left, which is the select screens' 0x01 (the game's own set-up write at the
    game's start), so the constant put back is what was mapped. The writers before each pair are recorded."""
    from vrtools.arcade.cars import layout
    s = screen_runs
    blk, prog = layout.block("cars screen"), layout.block("cars program")
    mine = lambda pc: blk.start <= pc < blk.start + blk.size or prog.start <= pc < prog.start + prog.size
    seen = {}
    for key in (("car", 4), ("session",)):
        r = s.run(*key)
        b = r.banks
        pairs = [i for i in range(len(b) - 1) if mine(b[i][1]) and b[i][2] == (layout.BANK << 4) | 1]
        assert pairs, (r.wd, "no copy's bank write")
        for i in pairs:
            assert mine(b[i + 1][1]) and b[i + 1][2] == 0x01, (r.wd, b[i:i + 2])
            before = b[i - 1] if i else None
            assert before is not None and before[2] == 0x01, (r.wd, "the bank before", before)
            seen.setdefault(key[0], set()).add((hex(before[1]), before[2]))
    record_property("bank_before", {k: sorted(v) for k, v in seen.items()})


# ---- Review Focus 2: a stale car ---------------------------------------------------------------------------------------------------
def test_no_slot_or_copy_is_left_from_a_previous_car(screen_runs, record_property):
    """Three games and the attract between the first two (race_end.lua): on Island several cars highlighted and the PROTOTYPE locked,
    on Beltway the COUPE, on Mountain the F-1 70'S highlighted and the F-1 locked. At each load the index is the car locked; in each
    car's race every object drawn from polygon RAM is that car's copy (a stored object's address of its image), and the lock pass's
    uploads cover that car's whole copy with its image's word counts and sums (fix round 1: addresses alone would pass a stale
    copy, every car's copy starting at the same address); the cells hook B copies are that car's block from its load; in the attract
    (CAR SELECT's handler never runs; its phase mark is cleared by the attract's own course load) and the F-1 game the cells are
    the F-1's block and nothing is drawn from polygon RAM (and nothing uploaded from the F-1 game's lock on)."""
    from vrtools.arcade.cars import layout, screen
    from vrtools.arcade.romset import V60_PROGRAM
    from vrtools.mame.runner import parse_cars_extra, parse_cars_log
    s = screen_runs
    r = s.run("session")
    loads = r.loads()
    assert len(loads) == 3, (r.wd, loads)
    for load, car in zip(loads, SESSION_CARS):
        assert _at(r.screen.frames, load).index == car, (r.wd, load, car)
    attract = next(int(l.split()[1]) for l in open(r.wd / "end.txt") if l.startswith("M ") and int(l.split()[1]) > loads[0]
                   and l.split()[2] == "02")
    ends = (attract, next(int(l.split()[1]) for l in open(r.wd / "end.txt") if l.startswith("M ") and int(l.split()[1]) > loads[1]
                          and l.split()[2] == "02"), 1 << 30)
    log = parse_cars_extra(r.wd / "cars.txt")
    block = lambda k: struct.unpack_from(f"<{layout.CELLS_SIZE // 4}I", s.rs.program, s.inst.cells[k] - V60_PROGRAM)
    for (load, end, car) in zip(loads, ends, SESSION_CARS):
        stored = {a for n, a in s.inst.images[car].starts.items()} if car else set()
        drawn = set().union(*[objs for f, objs in r.ram_sets(load + 4, end)])
        if car:
            assert drawn and drawn <= stored, (r.wd, car, sorted(hex(a) for a in drawn - stored)[:5])
            assert _whole_copy_problems(s, r, load, car) == [], (r.wd, car, _whole_copy_problems(s, r, load, car)[:3])
        else:
            assert drawn == set(), (r.wd, "the F-1 game drew from polygon RAM", sorted(hex(a) for a in drawn)[:5])
            assert [u for u in r.uploads if u.frame >= load - 4] == [], (r.wd, "an upload from the F-1 game's lock on")
        states = log.states("cells", load + 4, end)
        assert {st[1][:len(block(car))] for st in states[1:]} <= {block(car)} and states[-1][1][:len(block(car))] == block(car), \
            (r.wd, car, "the cells")
    fields = parse_cars_log(r.wd / "cars.txt")
    cars_records = {k: set(s.inst.records[k].values()) for k in range(1, 5)}
    for (load, end, car) in zip(loads, ends, SESSION_CARS):          # the sixteen entities' model fields after the load's car setup
        window = [f for f in fields if load + SETTLE <= f.frame < end] + [_fields_at(fields, load + SETTLE)]
        assert window[-1] is not None, (r.wd, "no fields at", load + SETTLE)
        for f in window:
            if car:
                assert set(f.fields) <= cars_records[car], (r.wd, car, f.frame, sorted(hex(v) for v in set(f.fields) - cars_records[car])[:4])
            else:
                assert not set(f.fields) & set().union(*cars_records.values()), (r.wd, "a car's record in the F-1 game", f.frame)
    f1 = block(0)
    att = log.states("cells", attract + 10, loads[1])
    assert att[-1][1][:len(f1)] == f1, (r.wd, "the attract's cells are not the F-1's")
    assert attract + 4 < loads[1] - 600, (r.wd, "the attract's window is empty", attract, loads[1])
    assert not any(objs for f, objs in r.ram_sets(attract + 4, loads[1] - 600)), (r.wd, "the attract drew from polygon RAM")
    coin = next(int(l.split()[1]) for l in open(r.wd / "end.txt") if l.startswith("C ") and int(l.split()[1]) > attract)
    shown = [_at(r.screen.frames, attract)] + [f for f in r.screen.frames if attract < f.frame < coin]   # the attract to the coin
    assert coin > attract + SETTLE, (r.wd, attract, coin)
    assert not any(f.handler == s.carsel for f in shown), (r.wd, "CAR SELECT's handler in the attract")
    # the direction word (CARS_PHASE in its phase byte since game 1's CAR SELECT) is cleared by the attract's course load (`bankdemo`)
    cleared = next((f.frame for f in shown if f.phase != screen.CARS_PHASE), None)
    assert cleared is not None and cleared <= attract + SETTLE, (r.wd, "the phase not cleared by the attract's load", cleared)
    assert not any(f.phase == screen.CARS_PHASE for f in shown if f.frame >= cleared), (r.wd, "CAR SELECT's phase in the attract")
    record_property("session", {"loads": loads, "attract": attract})


# ---- fix round 1 ---------------------------------------------------------------------------------------------------------------
def _race_draws_the_cars_copy(s: Session, r: Run, load: int, car: int):
    """In the race after `load` (to the run's end) something is drawn from polygon RAM, all of it car `car`'s copy, and the lock pass
    uploaded its whole copy."""
    stored = set(s.inst.images[car].starts.values())
    drawn = set().union(*[objs for f, objs in r.ram_sets(load + 4, 1 << 30)])
    assert drawn and drawn <= stored, (r.wd, car, sorted(hex(a) for a in drawn - stored)[:5])
    assert _whole_copy_problems(s, r, load, car) == [], (r.wd, car, _whole_copy_problems(s, r, load, car)[:3])


@pytest.mark.parametrize("entry", range(6))
def test_car_select_opens_on_every_course(screen_runs, entry):
    """The review's (a): on each of the six courses of the PS2 Tracks set's wheel (the arcade's three, the PS2's three) CAR SELECT
    opens after the last screen the course shows, a car other than the F-1 is locked (COURSE_CAR) on autoplay's frame, the race loads
    on its frame with that index and draws that car's copy, uploaded whole at the lock pass."""
    s = screen_runs
    r = s.run("course", entry)
    first, lock, load = _window(s, r)
    car = COURSE_CAR[entry]
    assert (lock, load) == (LOCK_FRAME, LOAD_FRAME), (r.wd, lock, load)
    assert _at(r.screen.frames, lock).index == car and _race_index(r, load) == {car}, (r.wd, _race_index(r, load))
    _race_draws_the_cars_copy(s, r, load, car)


def test_the_no_weather_set_chains_off_course_direction(screen_runs):
    """Important 1 (fix round 1): on pack 2 built without the weather (`--no-weather`, the cars on) CAR SELECT follows COURSE
    DIRECTION: the select entity goes from `dirsel` to `carsel` with DIR_PHASE at the direction's LOCKED (2) when `carsel` first
    runs, COURSE WEATHER's selector never runs, autoplay's answer locks the PROTOTYPE on its frame, and the race loads on its frame
    with that index and draws the PROTOTYPE's copy, uploaded whole at the lock pass. (Its passes: test_every_pass_of_the_screen.)"""
    from vrtools.arcade.cars import screen
    from vrtools.arcade.directory import directory_layout
    s = screen_runs
    r = s.run("dry")
    first, lock, load = _window(s, r)
    before = [f for f in r.screen.frames if f.frame < first and f.mode == 0x10]
    assert before and before[-1].handler == directory_layout()["dirsel"], (r.wd, before[-1:])
    assert _at(r.screen.frames, first).phase in (screen.DIRECTION_LOCKED, screen.CARS_PHASE), (r.wd, _at(r.screen.frames, first))
    assert any(f.phase == screen.DIRECTION_LOCKED for f in r.screen.frames if f.frame <= first), r.wd
    assert not any(f.handler == screen.weather_code()["wxsel"] for f in r.screen.frames), (r.wd, "COURSE WEATHER ran")
    car = len(DRY_PATH)
    assert (lock, load) == (LOCK_FRAME, LOAD_FRAME) and _race_index(r, load) == {car}, (r.wd, lock, load, _race_index(r, load))
    _race_draws_the_cars_copy(s, r, load, car)


def test_a_lock_on_a_steps_pass_still_shows_the_locked_car(screen_runs):
    """Minor 4 (fix round 1): the gas edge on the very pass that steps to the F-1 70'S locks it with nothing loaded; `cardone` then
    copies its preview on the locked screen and draws it from the pass after: the F-1 70'S turns on the locked screen, from polygon
    RAM, and is raced."""
    from vrtools.arcade.cars import screen
    s = screen_runs
    r = s.run("steplock")
    first, lock, load = _window(s, r)
    at = _at(r.screen.frames, lock)
    assert (at.state, at.shown, at.loaded) == (screen.LOCKED, 1, screen.NONE), (r.wd, "the step and the lock not on one pass", at)
    assert _at(r.screen.frames, lock - 2).shown == 0, (r.wd, "the step came before the lock's pass")
    later = [f for f in r.screen.frames if lock < f.frame < load]
    assert later and later[-1].loaded == 1 and later[-1].yaw > at.yaw, (r.wd, later[-1:] if later else None)
    car1 = {a for n, a in s.inst.images[1].starts.items() if n in ("body", "wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr")}
    assert any(objs == car1 for f, objs in r.ram_sets(lock, load - LOCK_PASS)), (r.wd, "the locked car never drawn")
    assert _race_index(r, load) == {1}, r.wd


@pytest.mark.parametrize("script", ["autoplay", "race_end"])
def test_a_car_path_over_four_pushes_is_refused(screen_runs, tmp_path, script):
    """Minor 5 (fix round 1): a CAR SELECT path of five pushes (more than autoplay's C_PUSHES fit before the gas at 1400) ends MAME
    with a failure status and a message naming the limit, from autoplay.lua's VR_CAR_PATH and from race_end.lua's fourth field."""
    from vrtools.arcade.course import DIRECTION_RAM
    from vrtools.mame.runner import LUA_DIR, MameError, run_mame
    env = {"VR_COURSE": "0", "VR_SNAPS": ""}
    if script == "autoplay":
        env["VR_CAR_PATH"] = "RRRRR"
    else:
        env.update({"VR_EXTRA_LUA": str(LUA_DIR / "race_end.lua"), "VR_END_LOG": str(tmp_path / "end.txt"),
                    "VR_DIRECTION_RAM": f"{DIRECTION_RAM:x}", "VR_END_NEXT": "106:0:0:RRRRR"})
    with pytest.raises(MameError, match="at most 4"):
        run_mame(LUA_DIR / "autoplay.lua", 5, tmp_path / "run", screen_runs.set, env=env, timeout=600)
