"""Cars stage 2a: with the F-1 (index 0) the PS2 Tracks set with the cars installed (the normal pack 2, tests/pack_sets.py) races as
the v0.5 PS2 Tracks set does (spec S1, "What index 0 guarantees"; gate 1). Island and Beltway, DRY and RAIN: the v0.5 set (VR_V05_PS2_SET,
copied: never run in place) records the autopilot's inputs (input_tape.lua), the cars build replays them; from the course load on
the two runs are the same race frame for frame: the player's record (race_log.lua's P lines), the sixteen cars' states (its O lines:
road point, x, z, heading, speed), the collision log, every pass's record count and stale status, every pass's time within
BUSY_SLACK_US; and v0.5's frame gates hold (no pass needing more than 10 100 records or skipping a list, in RAIN no frame over
10 200, every pass under the deadline). Strict: no statistical fallback. Needs MAME, VR_ROMDIR, VR_PS2_DISC and VR_V05_PS2_SET
(skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1).

Stage 2b (docs/superpowers/plans/2026-11-27-cars-stage-2b-cockpit.md): the same on Island, DRY and RAIN, in the cockpit view (VR1
pressed VIEW_DELAY frames after the load, view_press.lua, on both runs: the camera, the cockpit body's switch and the interior read
stage 2b's cells, index 0's holding the game's own values). The RAIN records gate (ruling 2): never more than v0.5's at the same
frame, the limit asserted on every frame where v0.5 meets it, v0.5's own frames over it listed (record_property
`v05_rain_records_over`).

Stage 3a (docs/superpowers/plans/2026-11-27-cars-stage-3a-select.md §4): the cars build has CAR SELECT after COURSE WEATHER. autoplay.lua
answers it there (nothing steered: the F-1) and presses the two earlier screens sooner, so that CAR SELECT locks on the frame the
weather locked on v0.5's set and the race loads on v0.5's frame; the tape (the race only, from the race start + 2) replays as
before. What replaces the tape before the load is that fixed schedule, each set's screens on its own frames; from the load on the
test is as strict as it was."""
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

DISC = os.environ.get("VR_PS2_DISC")
JOBS = 4
SECONDS = 200                                   # about two laps, the clock held (test_pack_rate's form)
BUSY_SLACK_US = 50                              # as test_cars_polyram: a pass's time within 0.05 ms of v0.5's at the same frame
CASES = [("island", False), ("island", True), ("beltway", False), ("beltway", True)]
VIEW_DELAY = 100                                # frames from the race's mode (0x12, the load's end) to the press: before the green


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, reference_set, required_ps2_disc
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()
    reference_set("VR_V05_PS2_SET")


class IdentitySession:
    def __init__(self, romset_zip: Path, base: Path, tmp_path_factory):
        from tests.pack_sets import built
        from tests.reference_sets import reference_set
        from vrtools.cli import EXTRA_ZIPS
        self.base = base
        self.v05 = base / "v05"
        self.v05.mkdir()
        for name in ("vr.zip", *EXTRA_ZIPS):
            shutil.copy(reference_set("VR_V05_PS2_SET") / name, self.v05 / name)
        self.cars = built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC)       # the four cars, index 0
        self.runs, self.failed, self._lock = {}, {}, threading.Lock()

    def _make(self, key):
        from tests.test_frame_rate import Run
        from tests.test_pack_rate import COURSES
        from vrtools.arcade.course import course_entry_at, road_lines
        from vrtools.arcade.directory import decode_directory
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.romset import RomSet
        from vrtools.arcade.select import wheel_for
        from vrtools.mame.runner import LUA_DIR, run_mame, write_centreline
        which, course, rain, *view = key
        set_dir = self.v05 if which == "v05" else self.cars
        wd = self.base / "_".join([which, course, "rain" if rain else "dry", *view])
        wd.mkdir(parents=True, exist_ok=True)
        entry, li, look = COURSES[course]
        rs = RomSet.from_zip(set_dir / "vr.zip", verify=False)
        d = decode_directory(rs)
        line = [(p.x, p.z) for p in road_lines(rs, course_entry_at(rs, d[entry].bank, window_base=d[entry].header_base))[li]]
        env = {"VR_COURSE": "0", "VR_SNAPS": "", "VR_WHEEL": str(wheel_for(entry, PS2.menu)), "VR_COLLISION_LOG": str(wd / "c.txt"),
               "VR_AUTOPILOT": str(write_centreline(wd / "line.csv", line)), "VR_AUTOPILOT_LOOKAHEAD": str(look),
               "VR_FRAME_LOG": str(wd / "frames.txt"), "VR_STALE_LOG": str(wd / "stale_list.txt"), "VR_RACE_LOG": str(wd / "race.txt"),
               "VR_RACE_LOG_FROM": "0", "VR_RACE_CARS_TO": str(10 ** 7), "VR_HOLD_CLOCK": "1", "VR_INPUT_LOG": str(wd / "tape.txt")}
        if rain:
            env["VR_RAIN"] = "1"
        if view:
            env.update({"VR_VIEW_PRESS": f"VR1 (Red):{VIEW_DELAY}", "VR_VIEW_LOG": str(wd / "view.txt"),
                        "VR_EXTRA_LUA": str(LUA_DIR / "view_press.lua")})
        if which != "v05":
            env["VR_INPUT_REPLAY"] = str(self.run("v05", course, rain, *view).wd / "tape.txt")
        run_mame(LUA_DIR / "autoplay.lua", SECONDS, wd, set_dir, env=env, timeout=5400)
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
        keys = [k for k in dict.fromkeys(keys) if k not in self.runs]
        for wave in ("v05", "cars"):                   # the replays after the runs that record their tapes
            with ThreadPoolExecutor(JOBS) as ex:
                list(ex.map(make, [k for k in keys if k[0] == wave]))

    def run(self, *key):
        if key in self.failed:
            raise AssertionError(f"the run {key} failed: {self.failed[key]!r}") from self.failed[key]
        if key not in self.runs:
            self.runs[key] = self._make(key)
        return self.runs[key]


_SESSION: dict = {}


@pytest.fixture
def identity(request, tmp_path_factory) -> IdentitySession:
    if "s" not in _SESSION:
        from tests.reference_sets import required_romset_zip
        s = IdentitySession(required_romset_zip(), tmp_path_factory.mktemp("cars_f1"), tmp_path_factory)
        cases = [c for i in request.session.items if getattr(i, "originalname", i.name) == "test_index_zero_races_as_v05"
                 for c in [tuple(i.callspec.params[k] for k in ("course", "rain"))]]
        cases += [("island", i.callspec.params["rain"], "vr1") for i in request.session.items
                  if getattr(i, "originalname", i.name) == "test_index_zero_races_as_v05_in_the_cockpit"]
        s.prefetch([(w, *c) for c in cases for w in ("v05", "cars")])
        _SESSION["s"] = s
    return _SESSION["s"]


def _from(path: Path, frame: int, kinds: tuple[str, ...]) -> list[str]:
    """The lines of a log whose kind is in `kinds` and whose frame (the second field) is `frame` or later."""
    out = []
    for line in open(path):
        p = line.split()
        if len(p) > 1 and p[0] in kinds and p[1].isdigit() and int(p[1]) >= frame:
            out.append(line)
    return out


@pytest.mark.parametrize("rain", [False, True], ids=["dry", "rain"])
@pytest.mark.parametrize("course", ["island", "beltway"])
def test_index_zero_races_as_v05(identity, record_property, course, rain):
    _same_race(identity.run("v05", course, rain), identity.run("cars", course, rain), record_property, course, rain)


@pytest.mark.parametrize("rain", [False, True], ids=["dry", "rain"])
def test_index_zero_races_as_v05_in_the_cockpit(identity, record_property, rain):
    """Stage 2b: Island in the cockpit view (VR1 pressed before the green on both runs), the same race as v0.5's frame for frame and
    v0.5's gates (as test_index_zero_races_as_v05); both runs entered the cockpit (the camera's mode 0x501a28 = 2) before the green
    and changed the camera's mode at the same frames."""
    a, b = identity.run("v05", "island", rain, "vr1"), identity.run("cars", "island", rain, "vr1")
    views = []
    for r in (a, b):
        lines = [l.split() for l in open(r.wd / "view.txt") if l[0] in "VA"]
        presses = [int(l[1]) for l in lines if l[0] == "V"]
        assert len(presses) == 1 and r.load < presses[0] < r.green, (r.wd, presses, r.load, r.green)
        modes = [(int(l[1]), int(l[2], 16)) for l in lines if l[0] == "A" and int(l[1]) >= r.load]
        assert any(m == 2 and presses[0] < f < r.green for f, m in modes), ("the cockpit before the green", r.wd, modes[:8])
        views.append(modes)
    assert views[0] == views[1], ("the camera's mode", next(((x, y) for x, y in zip(*views) if x != y), (len(views[0]), len(views[1]))))
    _same_race(a, b, record_property, "island", rain, cockpit=True)


def _same_race(a, b, record_property, course, rain, cockpit=False):
    """The two runs (v0.5's, the cars build's on v0.5's tape) the same race from the load on, and v0.5's gates on the cars build.
    `cockpit`: the cockpit view, where v0.5's own frames over the RAIN records limit are excused (listed); elsewhere there must be
    none (fix round 1, item 5b: stage 2a's chase cases keep their strict gate)."""
    from tests.test_frame_rate import _stale
    from tests.test_pack_rate import MARGIN_FLOOR, RECORDS_MAX
    from vrtools.arcade.budget import FRAME_BUDGET
    from vrtools.mame.framerate import DEADLINE_MS, RAIN_BUSY_MAX_MS
    from vrtools.mame.runner import parse_stale_log
    assert (a.wd / "tape.txt").read_text() == (b.wd / "tape.txt").read_text(), "the replay did not feed v0.5's inputs"
    assert a.load == b.load and a.start == b.start and a.green == b.green, (a.load, b.load, a.start, b.start, a.green, b.green)
    for name, kinds in (("race.txt", ("P", "O", "J")), ("c.txt", ("C", "S"))):
        la, lb = _from(a.wd / name, a.load, kinds), _from(b.wd / name, b.load, kinds)
        assert len(la) > 1000 and la == lb, (name, len(la), len(lb), next(((x, y) for x, y in zip(la, lb) if x != y), None))
    fa, fb = {f.frame: f for f in a.frames if f.frame >= a.load}, {f.frame: f for f in b.frames if f.frame >= b.load}
    assert sorted(fa) == sorted(fb) and len(fa) > 2000, (len(fa), len(fb))
    sa, sb = set(parse_stale_log(a.wd / "stale_list.txt")), set(parse_stale_log(b.wd / "stale_list.txt"))
    off = [(k, fa[k].records, fb[k].records) for k in fa if fa[k].records != fb[k].records or fa[k].need != fb[k].need]
    assert off == [], ("the records drawn", off[:5])
    stale = [k for k in fa if (k in sa) != (k in sb)]
    assert stale == [], ("stale status", stale[:5])
    drift = [(k, fb[k].busy_us - fa[k].busy_us) for k in fa]
    record_property("drift_us", (min(d for _, d in drift), max(d for _, d in drift)))
    assert all(abs(d) <= BUSY_SLACK_US for _, d in drift), [x for x in drift if abs(x[1]) > BUSY_SLACK_US][:5]
    st = b.stretch()
    cap = RAIN_BUSY_MAX_MS if rain else DEADLINE_MS
    assert _stale(b) == [] and len({f.overrun for f in st}) == 1, (_stale(b)[:5], sorted({f.overrun for f in st}))
    assert all(f.need <= FRAME_BUDGET - MARGIN_FLOOR and not f.skipped for f in st), max(f.need for f in st)
    # the RAIN records gate (the session lead's ruling 2, stage 2b): never more than v0.5 at the same frame, and the absolute limit on
    # every frame where v0.5 itself meets it; v0.5's own frames over it are listed (recorded), not hidden
    over = [] if not rain else [(f.frame, fa[f.frame].records) for f in st if fa[f.frame].records > RECORDS_MAX]
    record_property("v05_rain_records_over", (len(over), over))
    if over:
        print(course, "v0.5's own frames over the RAIN records limit", len(over), over)
    assert cockpit or over == [], ("v0.5 over the RAIN records limit outside the cockpit view", over[:5])
    assert all(f.records <= fa[f.frame].records for f in st), "more records than v0.5 at the same frame"
    assert not rain or all(f.records <= RECORDS_MAX for f in st if fa[f.frame].records <= RECORDS_MAX), \
        [(f.frame, f.records) for f in st if f.records > RECORDS_MAX and fa[f.frame].records <= RECORDS_MAX][:5]
    assert max(f.busy_us for f in st) < cap * 1000, max(f.busy_us for f in st)
    print(course, "rain" if rain else "dry", "passes", len(fa), "drift", min(d for _, d in drift), max(d for _, d in drift))
