"""Linked play, stage A1: the third anti-goal from this stage on (Task A4 widens its cases): with LINK ID "NO LINK" the standard build
(the link layer installed) plays as v0.6.1's PS2 Tracks set does, frame for frame (design D3's anti-goals; the master plan's rule "no
instruction on a one-cabinet path"). Stage A4 widens the cases (CASES): Island and Beltway, DRY and RAIN; Island REVERSE; Island in
the COUPE; Island in the cockpit view (each of the last three DRY). The same autoplay.lua schedule on a copy of VR_V061_PS2_SET (never run in
place) and on the standard build, the reference taping the autopilot's inputs and the build replaying them (the form of
tests/test_cars_f1_identity.py): from the boot on the mode, the sub-state and the select's countdown are the same at every frame;
twelve snapshots spread over the attract, the four screens, the load and the race are byte-identical; from the load on the race is
the same (test_cars_f1_identity._same_race: the player's record, the sixteen cars, the collision log, every pass's records and stale
status, every pass's time within BUSY_SLACK_US, the worst difference recorded). And through such a game nothing writes the layer's RAM
block after the boot's clear, and nothing reads it but the three loader tests the layer replaced. Needs MAME, VR_ROMDIR, VR_PS2_DISC and
VR_V061_PS2_SET (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1). The cockpit case presses the cockpit's button
VIEW_DELAY frames after the race's load (view_press.lua, as tests/test_cars_cockpit_mame.py) on both runs, and checks that both
cameras reached the cockpit (mode 2) after the press; it is DRY, so _same_race's cockpit flag (its RAIN records rule) changes nothing
there."""
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from vrtools.arcade.cars.install import MODE
from vrtools.arcade.dirscreen import TIMER
from vrtools.arcade.link.layout import SUBSTATE

DISC = os.environ.get("VR_PS2_DISC")
JOBS = 4
SECONDS = 120
SNAPS = (300, 550, 800, 1100, 1225, 1270, 1350, 1480, 1700, 2500, 4000, 6000)   # the attract, the four screens, the load, the race
STATE = f"{MODE:x}:1,{SUBSTATE:x}:1,{TIMER:x}:4"                # the mode, the select's sub-state, its countdown (link_watch.lua's C lines)
BOOT_FRAMES = 10                                        # the boot's work RAM clear (tests/test_linked_harness.py's)
VIEW_DELAY = 30                                         # frames after the load's mode 0x12 (tests/test_cars_cockpit_mame.py's press)
# case -> (tests/test_pack_rate.COURSES' course, REVERSE, RAIN, the car (cars.screen.NAMES), the view)
CASES = {"island_dry": ("island", False, False, "F-1", "chase"), "island_rain": ("island", False, True, "F-1", "chase"),
         "beltway_dry": ("beltway", False, False, "F-1", "chase"), "beltway_rain": ("beltway", False, True, "F-1", "chase"),
         "island_reverse": ("island", True, False, "F-1", "chase"), "island_coupe": ("island", False, False, "COUPE", "chase"),
         "island_cockpit": ("island", False, False, "F-1", "cockpit")}


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, reference_set, required_ps2_disc
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()
    reference_set("VR_V061_PS2_SET")


class Session:
    def __init__(self, base: Path, tmp_path_factory):
        from tests.pack_sets import built
        from tests.reference_sets import reference_set, required_romset_zip
        from vrtools.cli import EXTRA_ZIPS
        self.base = base
        self.v061 = base / "v061"
        self.v061.mkdir()
        for name in ("vr.zip", *EXTRA_ZIPS):
            shutil.copy(reference_set("VR_V061_PS2_SET") / name, self.v061 / name)
        self.std = built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC)
        self.runs, self.failed, self._lock = {}, {}, threading.Lock()

    def _make(self, key):
        from tests.test_frame_rate import Run
        from tests.test_pack_rate import COURSES
        from vrtools.arcade.cars.screen import NAMES
        from vrtools.arcade.course import course_entry_at, road_lines
        from vrtools.arcade.directory import decode_directory
        from vrtools.arcade.link.layout import RAM_BLOCK
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.romset import RomSet
        from vrtools.arcade.select import wheel_for
        from vrtools.convert.reverse import reverse_points
        from vrtools.mame.runner import LUA_DIR, run_mame, write_centreline
        which, case = key
        course, reverse, rain, car, view = CASES[case]
        set_dir = self.v061 if which == "v061" else self.std
        wd = self.base / f"{which}_{case}"
        wd.mkdir(parents=True, exist_ok=True)
        entry, li, look = COURSES[course]
        rs = RomSet.from_zip(set_dir / "vr.zip", verify=False)
        d = decode_directory(rs)
        line = [(p.x, p.z) for p in road_lines(rs, course_entry_at(rs, d[entry].bank, window_base=d[entry].header_base))[li]]
        if reverse:
            line = reverse_points(line)
        lua = [LUA_DIR / "link_watch.lua"]
        env = {"VR_COURSE": "0", "VR_SNAPS": ",".join(map(str, SNAPS)), "VR_WHEEL": str(wheel_for(entry, PS2.menu)),
               "VR_COLLISION_LOG": str(wd / "c.txt"), "VR_AUTOPILOT": str(write_centreline(wd / "line.csv", line)),
               "VR_AUTOPILOT_LOOKAHEAD": str(look), "VR_FRAME_LOG": str(wd / "frames.txt"), "VR_STALE_LOG": str(wd / "stale_list.txt"),
               "VR_RACE_LOG": str(wd / "race.txt"), "VR_RACE_LOG_FROM": "0", "VR_RACE_CARS_TO": str(10 ** 7), "VR_HOLD_CLOCK": "1",
               "VR_INPUT_LOG": str(wd / "tape.txt"), "VR_LW_LOG": str(wd / "state.txt"), "VR_LW_CELLS": STATE}
        if rain:
            env["VR_RAIN"] = "1"
        if reverse:
            env["VR_DIRECTION"] = "1"
        if car != "F-1":
            env["VR_CAR_PATH"] = "R" * NAMES.index(car)
        if view == "cockpit":
            env.update({"VR_VIEW_PRESS": f"VR1 (Red):{VIEW_DELAY}", "VR_VIEW_LOG": str(wd / "view.txt")})
            lua.append(LUA_DIR / "view_press.lua")
        env["VR_EXTRA_LUA"] = ";".join(str(p) for p in lua)
        if which != "v061":
            env["VR_INPUT_REPLAY"] = str(self.run("v061", case).wd / "tape.txt")
            span = f"{RAM_BLOCK.start:x}-{RAM_BLOCK.start + RAM_BLOCK.size - 1:x}"
            env.update({"VR_TRACE_LOG": str(wd / "trace.txt"), "VR_TRACE_WRITE": span, "VR_TRACE_READ": span, "VR_TRACE_FINE": "1"})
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
        for wave in ("v061", "std"):                   # the replays after the runs that record their tapes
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
def session(tmp_path_factory) -> Session:
    if "s" not in _SESSION:
        s = Session(tmp_path_factory.mktemp("link_one"), tmp_path_factory)
        s.prefetch([(w, c) for c in CASES for w in ("v061", "std")])
        _SESSION["s"] = s
    return _SESSION["s"]


def _state(run) -> list[str]:
    return [line for line in open(run.wd / "state.txt") if line.startswith("C ")]


@pytest.mark.parametrize("case", list(CASES))
def test_a_no_link_game_is_v061s_frame_for_frame(session, record_property, case):
    from tests.test_cars_f1_identity import _same_race
    course, reverse, rain, car, view = CASES[case]
    a, b = session.run("v061", case), session.run("std", case)
    sa, sb = _state(a), _state(b)
    assert len(sa) > 100 and sa == sb, ("the mode, sub-state or countdown", next(((x, y) for x, y in zip(sa, sb) if x != y), None))
    pa, pb = (sorted((r.wd / "snap").rglob("*.png"))[:len(SNAPS)] for r in (a, b))
    assert len(pa) == len(pb) == len(SNAPS), (len(pa), len(pb))
    assert [p.read_bytes() for p in pa] == [p.read_bytes() for p in pb], \
        [SNAPS[k] for k, (x, y) in enumerate(zip(pa, pb)) if x.read_bytes() != y.read_bytes()]
    if view == "cockpit":
        for r in (a, b):
            log = [l.split() for l in open(r.wd / "view.txt") if l[:2] in ("V ", "A ")]
            press = next(int(l[1]) for l in log if l[0] == "V")
            assert [int(l[2], 16) for l in log if l[0] == "A" and int(l[1]) > press][:1] == [2], (r.wd.name, "not in the cockpit", log)
    _same_race(a, b, record_property, course, rain, cockpit=view == "cockpit")


def test_a_no_link_game_never_touches_the_layers_ram(session):
    from vrtools.arcade.link import layout
    sites = {s.address for s in layout.sites() if s.space == "program site"} | {layout.STORM_SWITCH}   # A2: the storm's switch (a
                                                            # boot site) reads GATE in a RAIN race's load
    for case in CASES:
        run = session.run("std", case)
        lines = [line.split() for line in open(run.wd / "trace.txt") if line[:2] in ("W ", "R ")]
        late = [w for w in lines if w[0] == "W" and int(w[1]) >= BOOT_FRAMES]
        assert late == [], ("writes after the boot (W frame pc address count)", late[:5])
        readers = {int(r[2], 16) for r in lines if r[0] == "R"}
        assert readers and readers <= sites, ("readers of the layer's RAM", sorted(hex(p) for p in readers - sites))
