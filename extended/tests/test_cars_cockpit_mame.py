"""Cars stage 2b, in the running game (docs/superpowers/plans/2026-11-27-cars-stage-2b-cockpit.md): the cockpit view's camera and
interior per car; stage 3b (docs/superpowers/plans/2026-11-27-cars-stage-3b-three-cars.md): every test over the four cars (CARS),
each car's runs its own, the F-1's run (index 0) and v0.5's runs shared. Runs on Island, DRY, the autopilot, VR1 pressed VIEW_DELAY frames after the load (view_press.lua), VR2 then VR1
again later (TOGGLE: the camera leaves the cockpit and comes back), cockpit_log.lua's K lines (the view, the camera's mode and its two
offsets) and M lines (the matrix the rendered list holds before the cockpit body and the steering wheel): one for each car on its
`--car` build, "F-1" on the normal build (index 0). A car's eye is the F-1's moved by D, the car's disc steering wheel place less
the F-1's (the session lead's ruling 1), its interior moved by D. The eye in car space is -R^T t of the cockpit body's matrix (R the rotation, t the
translation: the car's origin seen from the camera, stage 2b's measure).

The damaged cockpit slots in the cockpit view, nothing F-1 rendered in a car's game (the session's VR1 windows included) and the
real crashes are test_cars_slots_mame's (stage 2a's), whose runs read the cells this stage adds. The wheel set's parity in v0.5's
runs here (stage 3b, deferred item 6a): `test_the_wheel_set_draws_its_even_frames_only_in_every_course`. Needs MAME, VR_ROMDIR and
VR_PS2_DISC (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1). Nothing of the ROMs or the disc in this file: the eye, the
rows and the interior's places are read from the sets and the disc at the test's run."""
import os
import shutil
import struct
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest

from tests.cars_rules import room_params

DISC = os.environ.get("VR_PS2_DISC")
ISLAND = 3
SECONDS = 64
VIEW_DELAY = 30                          # the press at the load's end + 30: the fly-in converges while the car stands
TOGGLE = "2600:VR2 (Blue):8,2900:VR1 (Red):8"
WHEEL_SITE = 0xFF0F64                    # `mov.w #record, R0` naming the steering wheel's record (the interior's draw)
PART_SITES = {"backing": 0xFF0E80, "panel": 0xFF0EC7, "needle": 0xFF0F25, "wheel": WHEEL_SITE}   # (fix round 1: the four parts)
SNAP_FRAME = 1850                        # a snapshot of both runs at rest in the cockpit (the panel seen: fix round 1, item 3)
CONVERGED = 1e-3                         # the distance offset this near its target: the camera at the row's place
EASING = 0.02                            # at the standing start the ease (1/16 a logic frame) is still this near: the eye is held
                                         # to the car's within the frame's remaining offsets (a rotation keeps lengths) + REST
REST, STRAIGHT = 0.002, 0.01             # eye tolerance at the standing start; on the move, the body straight and level
F1 = "F-1"                               # the normal build's run (index 0)
CARS = ("F-1 70'S", "PROTOTYPE", "COUPE", "CLASSIC")   # stage 3b: every test of a car's cockpit runs every car (the stage plan §1)


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, required_ps2_disc
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()


class CockpitSession:
    def __init__(self, romset_zip: Path, base: Path, tmp_path_factory, names):
        from tests.pack_sets import arcade_cars, built
        from vrtools.arcade import disasm
        from vrtools.arcade.cars import car_index, install
        from vrtools.arcade.romset import V60_PROGRAM, RomSet
        self.base = base
        self.sets = {F1: built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC),
                     **{n: built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC, car=n) for n in names}}
        nocars = RomSet.from_zip(built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC, cars=False) / "vr.zip", verify=False)
        self.rs = nocars
        cars = arcade_cars(DISC)
        _, inst = install._install(nocars, cars, None)
        rec = lambda a: struct.unpack_from("<I", nocars.program, a - V60_PROGRAM)[0]
        f1_cockpit = struct.unpack_from("<I", nocars.boot, 0xFCD395 + 8 - 0xFC0000)[0]     # the boot car table's row 0, +0x08
        self.part_poly = {}
        for part, site in PART_SITES.items():
            line = disasm.listing(nocars, site, 1)[0]
            assert line.bytes[:3] == bytes.fromhex("2d20f4"), line.text                    # mov.w #record, R0
            self.part_poly[part] = rec(struct.unpack_from("<I", line.bytes, 3)[0])
        self.wheel_poly = self.part_poly["wheel"]
        self.f1_cells = install.f1_cells(nocars)
        f1 = install.f1_eye(nocars)
        self.cockpit_poly, self.eye, self.cells, self.car = {F1: rec(f1_cockpit)}, {F1: f1}, {F1: self.f1_cells}, {}
        for n in names:
            k = car_index(n)
            self.car[n] = car = next(c for c in cars if c.index == k)
            self.cockpit_poly[n] = inst.images[k].starts["cockpit"]
            dy, dz = install.cockpit_move(car.eye, cars.f1_wheel)      # ArcadeCar.eye: the disc's steering wheel place (2b)
            self.eye[n] = (0.0, f1[1] + dy, f1[2] + dz)
            self.cells[n] = install.cockpit_cells(nocars, car.eye, cars.f1_wheel)
        self.runs, self.failed, self._lock = {}, {}, threading.Lock()

    def row_height(self, which) -> float:
        """The cockpit row's height offset."""
        from vrtools.arcade.cars import layout
        at = layout.C_COCKPIT_DISTANCE - 4 - (layout.C_VIEWS if which != F1 else 0)
        return struct.unpack_from("<f", self.cells[which], at)[0]

    def target(self, which) -> float:
        """The cockpit row's distance offset the camera eases to."""
        from vrtools.arcade.cars import layout
        cells = self.cells[which]
        at = layout.C_COCKPIT_DISTANCE - (layout.C_VIEWS if which != F1 else 0)
        return struct.unpack_from("<f", cells, at)[0]

    def _make(self, which):
        from vrtools.mame.runner import LUA_DIR, run_mame, write_centreline
        from tests.test_cars_polyram import _course_line
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.select import wheel_for
        wd = self.base / _slug(which)
        wd.mkdir(parents=True, exist_ok=True)
        line, look = _course_line(self.sets[which], ISLAND)
        env = {"VR_COURSE": "0", "VR_SNAPS": str(SNAP_FRAME), "VR_SNAP_LOG": str(wd / "snaps.txt"),
               "VR_WHEEL": str(wheel_for(ISLAND, PS2.menu)), "VR_AUTOPILOT": str(write_centreline(wd / "line.csv", line)), "VR_AUTOPILOT_LOOKAHEAD": str(look),
               "VR_FRAME_LOG": str(wd / "frames.txt"), "VR_RACE_LOG": str(wd / "race.txt"), "VR_RACE_LOG_FROM": "0",
               "VR_VIEW_PRESS": f"VR1 (Red):{VIEW_DELAY}", "VR_VIEW_LOG": str(wd / "view.txt"),
               "VR_TEST_INPUT": TOGGLE, "VR_TEST_LOG": str(wd / "inputs.txt"),
               "VR_COCKPIT_LOG": str(wd / "cockpit.txt"), "VR_COCKPIT_FROM": "1500", "VR_COCKPIT_EVERY": "2",
               "VR_COCKPIT_POLYS": ",".join(f"{p:x}" for p in (self.cockpit_poly[which], *self.part_poly.values())),
               "VR_EXTRA_LUA": ";".join(str(LUA_DIR / x) for x in ("view_press.lua", "test_inputs.lua", "cockpit_log.lua"))}
        run_mame(LUA_DIR / "autoplay.lua", SECONDS, wd, self.sets[which], env=env, timeout=3600)
        return wd

    def prefetch(self):
        def make(k):
            try:
                r = self._make(k)
            except Exception as e:                     # noqa: BLE001 (raised again by `run`)
                with self._lock:
                    self.failed[k] = e
                return
            with self._lock:
                self.runs[k] = r
        with ThreadPoolExecutor(FL_JOBS) as ex:
            list(ex.map(make, list(self.sets)))

    def run(self, which) -> "Log":
        if which in self.failed:
            raise AssertionError(f"the run {which} failed: {self.failed[which]!r}") from self.failed[which]
        if which not in self.runs:
            self.runs[which] = self._make(which)
        return Log(self.runs[which])


class Log:
    def __init__(self, wd: Path):
        self.k, self.m = {}, {}
        lines = open(wd / "cockpit.txt").read().split("\n")
        assert "END" in lines, "cockpit_log.lua did not finish"
        for l in lines:
            p = l.split()
            if p and p[0] == "K":
                self.k[int(p[1])] = (int(p[2]), int(p[3], 16), float(p[4]), float(p[5]))
            elif p and p[0] == "M":
                v = np.array([float(x) for x in p[3].split(",")])
                self.m[(int(p[1]), int(p[2], 16))] = (v[:9].reshape(3, 3).T, v[9:])      # R (rows), t
        self.press = [int(l.split()[1]) for l in open(wd / "view.txt") if l.startswith("V ")]
        assert self.press, "no view press"
        self.moving = _moving(wd, self.press[0])

    def eye(self, frame, poly):
        r, t = self.m[(frame, poly)]
        return -r.T @ t

    def frames(self, lo, hi, poly, target, still: bool, near: float = CONVERGED):
        """The frames in [lo, hi) with a matrix of `poly`, the view the cockpit (view byte 1, mode 2), the distance converged on
        `target`; `still`: the body's rotation the camera's pitch alone and no slide across (|t_x|, the yaw and roll terms < REST)."""
        out = []
        for (f, p), (r, t) in sorted(self.m.items()):
            if p != poly or not lo <= f < hi or f not in self.k:
                continue
            view, mode, _, d = self.k[f]
            if view != 1 or mode != 2 or abs(d - target) > near:
                continue
            if still and (abs(t[0]) > REST or abs(r[0, 1]) > REST or abs(r[0, 2]) > REST or abs(r[1, 0]) > REST):
                continue
            out.append(f)
        return out


_SESSION: dict = {}


def _slug(which) -> str:
    return "".join(c for c in which.lower() if c.isalnum())


def _collected_cars(request) -> list[str]:
    """The cars the collected tests of this module run (their `car` or `which` parameter), in CARS' order."""
    got = set()
    for i in request.session.items:
        params = getattr(getattr(i, "callspec", None), "params", {})
        if i.module is not None and i.module.__name__ == __name__:
            got |= {params[k] for k in ("car", "which") if params.get(k) in CARS}
    return [c for c in CARS if c in got]


@pytest.fixture
def cockpit(request, tmp_path_factory) -> CockpitSession:
    if "s" not in _SESSION:
        from tests.reference_sets import required_romset_zip
        s = CockpitSession(required_romset_zip(), tmp_path_factory.mktemp("cars_cockpit"), tmp_path_factory,
                           _collected_cars(request))
        s.prefetch()
        _SESSION["s"] = s
    return _SESSION["s"]


def _moving(wd: Path, after: int) -> int:
    """The first frame after `after` at which the player's car has left its place at `after` (race_log.lua's P lines: x, z)."""
    at = None
    for l in open(wd / "race.txt"):
        p = l.split()
        if not p or p[0] != "P" or int(p[1]) < after:
            continue
        if at is None:
            at = (p[2], p[3])
        elif (p[2], p[3]) != at:
            return int(p[1])
    raise AssertionError("the car never moved")


@pytest.mark.parametrize("which", [*CARS, F1])
def test_the_camera_sits_at_the_cars_eye(cockpit, record_property, which):
    """The cockpit body's matrix puts the camera at the car's eye: the F-1's eye + D on the centre line (x = 0) with a car, the
    F-1's (install.f1_eye: the game's cockpit row) with index 0. At the standing start, the fly-in within EASING of the row: the eye
    within the frame's remaining offsets (the row's less the camera's, both of them) + REST, at least 10 frames; on the move, the
    distance converged, every straight and level frame within STRAIGHT, at least 50 frames. An empty window fails."""
    log = cockpit.run(which)
    poly, target, want = cockpit.cockpit_poly[which], cockpit.target(which), np.array(cockpit.eye[which])
    assert len(log.press) == 1, log.press
    moving = log.moving
    rest = log.frames(log.press[0], moving, poly, target, still=True, near=EASING)
    assert len(rest) >= 10, ("standing start frames in the cockpit, near the row", len(rest), log.press, moving)
    height = cockpit.row_height(which)
    gap = {f: abs(log.k[f][3] - target) + abs(log.k[f][2] - height) for f in rest}
    worst = max(float(np.abs(log.eye(f, poly) - want).max()) - gap[f] for f in rest)
    assert worst < REST, (which, "at rest", worst, log.eye(rest[-1], poly), want)
    drive = log.frames(moving, 2600, poly, target, still=True)
    assert len(drive) >= 50, ("straight frames in the cockpit", len(drive))
    worst_drive = max(float(np.abs(log.eye(f, poly) - want).max()) for f in drive)
    assert worst_drive < STRAIGHT, (which, "on the move", worst_drive)
    record_property("eye", (list(np.round(log.eye(rest[-1], poly), 4)), worst, worst_drive))
    print(which, "eye", np.round(log.eye(rest[-1], poly), 4), "want", np.round(want, 4), len(rest), len(drive))


@pytest.mark.parametrize("car", CARS)
def test_the_interior_keeps_its_place_in_front_of_the_eye(cockpit, record_property, car):
    """The interior's four placed parts, the instrument backing, the panel, the needle and the steering wheel (the hands, the arms and
    the yawed part are placed in the wheel's frame), each at the same frames of the two runs, the car's and the F-1's. In car space
    each stands at the F-1's place (the game's immediates, index 0) with index 0 and at the F-1's place moved by D with the car
    (stage 3b, fix round 2: no pull, the car's cockpit body gives way at the build instead); seen from the camera, each part's matrix
    in the car's run is the F-1 run's, rotation and translation, but the needle's: its place (the translation) is compared the same
    way, its rotation follows the car's own revs since this stage and is not compared with the F-1's at the same frame (cars stage
    4, the lead's second rulings, R3). Frames: on the move before TOGGLE, both runs converged, straight and level, at least 10, every
    part in every one (the game's own cockpit moves the camera against the car over a bump: outside these frames)."""
    from vrtools.arcade.cars import layout
    a, b = cockpit.run(car), cockpit.run(F1)
    parts = list(PART_SITES)                                          # the interior cells' order: backing, panel, needle, wheel
    fa = set(a.frames(a.moving, 2600, cockpit.cockpit_poly[car], cockpit.target(car), still=True))
    fb = set(b.frames(b.moving, 2600, cockpit.cockpit_poly[F1], cockpit.target(F1), still=True))
    both = sorted(f for f in fa & fb if all((f, cockpit.part_poly[q]) in a.m and (f, cockpit.part_poly[q]) in b.m for q in parts))
    assert len(both) >= 10, ("frames with both runs in the converged cockpit, every part drawn", len(both))
    move = np.array(cockpit.eye[car]) - np.array(cockpit.eye[F1])
    worst = 0.0
    for k, part in enumerate(parts):
        w = cockpit.part_poly[part]
        f1_place = np.array((0.0, *struct.unpack_from("<2f", cockpit.f1_cells, layout.C_INTERIOR + 8 * k)))
        for f in both:
            (ra, ta), (rb, tb) = a.m[(f, w)], b.m[(f, w)]
            turns = part == "needle"                                    # the car's own revs: its rotation not compared
            worst = max(worst, 0.0 if turns else float(np.abs(ra - rb).max()), float(np.abs(ta - tb).max()))
            for log, poly, want in ((a, cockpit.cockpit_poly[car], f1_place + move), (b, cockpit.cockpit_poly[F1], f1_place)):
                rc, tc = log.m[(f, poly)]
                place = rc.T @ (log.m[(f, w)][1] - tc)                 # the part's origin in car space
                assert np.abs(place - want).max() < REST, (part, f, place, want)
    assert worst < REST, ("the interior seen from the camera", worst)
    assert np.abs(move).max() > 0.05, ("the eyes do not differ enough to tell", move)
    record_property("interior", (len(both), worst, list(np.round(move, 4))))


@pytest.mark.parametrize("car", CARS)
def test_the_panel_is_seen(cockpit, record_property, car):
    """Fix round 1, item 3: the instrument panel is drawn and seen in the car's cockpit, not covered by its cockpit body: in the
    snapshot at SNAP_FRAME (both cars at rest in the converged cockpit) the panel's green, yellow and blue lamps show below the
    middle of the screen in at least half as many pixels as in the F-1's snapshot at the same frame, which shows each in 10 or more."""
    from PIL import Image
    cockpit.run(car), cockpit.run(F1)                                  # (a failed run raises here)
    counts = {}
    for which in (car, F1):
        wd = cockpit.runs[which]
        n = next(int(l.split()[1]) for l in open(wd / "snaps.txt") if l.split()[2] == str(SNAP_FRAME))
        img = np.asarray(Image.open(sorted((wd / "snap" / "vr").glob("*.png"))[n - 1]).convert("RGB")).astype(int)
        a = img[img.shape[0] * 2 // 3:, img.shape[1] // 4:img.shape[1] * 3 // 4]       # the lower third, the middle half
        r, g, bl = a[..., 0], a[..., 1], a[..., 2]
        counts[which] = {"green": int(((g > 150) & (r < 100) & (bl < 100)).sum()), "yellow": int(((r > 180) & (g > 180) & (bl < 80)).sum()),
                         "blue": int(((bl > 150) & (r < 80) & (g < 120)).sum())}
    record_property("lamp_pixels", counts)
    for colour, n in counts[F1].items():
        assert n >= 10 and counts[car][colour] >= n / 2, (colour, counts)


LAMP_PX = 2                              # the lamps' bounding boxes: each edge within this of the F-1's (fix round 1)
LAMP_RATIO = 2.0                         # and each lamp's pixel count within this factor of the F-1's


@pytest.mark.parametrize("car", CARS)
def test_the_lamps_sit_at_the_f1s_place_and_size(cockpit, record_property, car):
    """Stage 3b, fix round 1 (the session lead's ruling: in every car the arcade's interior is seen at the F-1's screen place and
    size): in the snapshot at SNAP_FRAME, for each of the panel's green, yellow and blue lamps (the lower third, the middle half, the
    colours of `test_the_panel_is_seen`), the car's lamp pixels exist and their bounding box's four edges lie within LAMP_PX pixels of
    the F-1's: one pixel of rasterisation either way of an edge, the cameras still easing into the cockpit row at that frame (each
    from its own chase distance to its own row: a remainder of a few millimetres). The counts within a factor LAMP_RATIO of the F-1's:
    the lamps are 3 to 8 pixels tall, and the steering wheel's rim and the hands, drawn over them, cover a different part with the
    wheel's angle at that frame (measured at k 1 on the PROTOTYPE: half as many yellow pixels again as the F-1's, in the F-1's box)."""
    cockpit.run(car), cockpit.run(F1)                                  # (a failed run raises here)
    boxes = {which: _lamps(cockpit.runs[which]) for which in (car, F1)}
    record_property("lamps", boxes)
    for colour, (n1, *box1) in boxes[F1].items():
        nc, *boxc = boxes[car][colour]
        assert n1 >= 10 and nc and n1 / LAMP_RATIO <= nc <= n1 * LAMP_RATIO, (colour, boxes)
        assert all(abs(u - v) <= LAMP_PX for u, v in zip(boxc, box1)), (colour, "the bounding box", boxes)


def _lamps(wd: Path) -> dict:
    """{colour: (pixels, x0, x1, y0, y1)} of the panel's lamps in the run's snapshot at SNAP_FRAME (the lower third, the middle half;
    the bounding box left out when no pixel)."""
    from PIL import Image
    n = next(int(l.split()[1]) for l in open(wd / "snaps.txt") if l.split()[2] == str(SNAP_FRAME))
    img = np.asarray(Image.open(sorted((wd / "snap" / "vr").glob("*.png"))[n - 1]).convert("RGB")).astype(int)
    y0, x0 = img.shape[0] * 2 // 3, img.shape[1] // 4
    a = img[y0:, x0:img.shape[1] * 3 // 4]
    r, g, bl = a[..., 0], a[..., 1], a[..., 2]
    out = {}
    for colour, m in (("green", (g > 150) & (r < 100) & (bl < 100)), ("yellow", (r > 180) & (g > 180) & (bl < 80)),
                      ("blue", (bl > 150) & (r < 80) & (g < 120))):
        ys, xs = np.nonzero(m)
        out[colour] = (int(m.sum()), *((int(xs.min()) + x0, int(xs.max()) + x0, int(ys.min()) + y0, int(ys.max()) + y0)
                                      if m.sum() else ()))
    return out


@pytest.mark.parametrize("car", CARS)
def test_the_camera_flies_out_and_back_to_the_cars_eye(cockpit, car):
    """VR2 takes the camera out of the car's cockpit (the camera's mode 0, the distance eased away from the cockpit row's by more
    than the cockpit body's switch, 0.35: the chase body drawn), VR1 brings it back (mode 2, the distance converged on the car's
    row) and the camera sits at the car's eye again (straight frames, within STRAIGHT, at least 20)."""
    log = cockpit.run(car)
    target, poly = cockpit.target(car), cockpit.cockpit_poly[car]
    out = [f for f in range(2600, 2900) if f in log.k and log.k[f][1] == 0 and abs(log.k[f][3] - target) > 0.35]
    assert len(out) >= 60, ("out of the cockpit after VR2", len(out))
    back = log.frames(2900, 1 << 30, poly, target, still=True)
    assert len(back) >= 20, ("back in the cockpit after VR1", len(back))
    worst = max(float(np.abs(log.eye(f, poly) - np.array(cockpit.eye[car])).max()) for f in back)
    assert worst < STRAIGHT, worst


# ---- the cockpit view's frame limits with each car (Review Focus 4; the session lead's ruling 2) ---------------------------------
FL_JOBS = 4
STARTS = range(6)                        # pack 2's wheel: the arcade's three, Island, Mountain, Beltway (each start straight)
RACES = [("island", False, False), ("island", True, False), ("mountain", False, False), ("mountain", True, False),
         ("beltway", False, False), ("beltway", True, False), ("island", False, True), ("island", True, True)]
LIMIT_KEYS = [("start", e) for e in STARTS] + [("race", *r) for r in RACES]
EPISODE_KEY = ("episode", "island", True, False)  # cars stage 4 (ruling R4): Island RAIN with a staged crash, the camera logged
STAGED_CRASH = "kmh200,crash,60,0,1"     # handling_log.lua: at the first frame of the race at 200 km/h the crash counter +0x56 := 60
EPISODE_SECONDS = 120
# the start runs' length, the control's and every car's (cars stage 4, the lead's second rulings, R8): with the wheel centred and the
# gas floored a car runs off the road where a start straight ends and meets the barrier above 280 km/h: the game's crash (+0x56 from
# 64, the camera out of the cockpit for 126-128 frames), then it drives on to the next bend. Measured on 70 s runs of every car and
# the control on the six courses: every run ends in the cockpit at 51-55 s (at 50 s the F-1 70'S's second crash on Big Forest is
# still open; from 56 s other crashes straddle the end); 53 s keeps 2.5 s to either side
START_SECONDS = 53
EPISODE_MAX = 400                        # frames: the game's own episodes out of the cockpit (mode 2 -> other -> 2) are bounded


class LimitSession:
    """Each key on v0.5's PS2 Tracks set (VR_V05_PS2_SET, copied: the control), VR1 pressed VIEW_DELAY frames after the load, and on
    each car's `--car` build the same schedule (the same line, lookahead, clock held, view, course, weather and direction): cars
    stage 4, the lead's ruling R2, each car drives its own race (the replay of v0.5's tape ended with the cars' own driving). Every
    run also logs the wheel set's draw (wheelset_log.lua: stage 3b, deferred item 6a)."""
    def __init__(self, cockpit: CockpitSession, base: Path, names):
        from tests.reference_sets import reference_set
        from vrtools.arcade.romset import RomSet
        from vrtools.cli import EXTRA_ZIPS
        self.base, self.cockpit, self.names = base, cockpit, names
        self.v05 = base / "v05"
        self.v05.mkdir(exist_ok=True)
        for name in ("vr.zip", *EXTRA_ZIPS):
            shutil.copy(reference_set("VR_V05_PS2_SET") / name, self.v05 / name)
        self.dirs = {"v05": self.v05, **{n: cockpit.sets[n] for n in names}}
        self.rs = {w: RomSet.from_zip(d / "vr.zip", verify=False) for w, d in self.dirs.items()}
        self.runs, self.failed, self._lock = {}, {}, threading.Lock()

    def _make(self, which, key):
        from tests.test_frame_rate import Run
        from tests.test_pack_rate import COURSES
        from tests.test_cars_polyram import _course_line
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.select import wheel_for
        from vrtools.convert.reverse import reverse_points
        from vrtools.mame.runner import LUA_DIR, run_mame, wheelset_env, write_centreline
        wd = self.base / "_".join(map(str, (_slug(which), *key)))
        wd.mkdir(parents=True, exist_ok=True)
        set_dir = self.dirs[which]
        entry = key[1] if key[0] == "start" else COURSES[key[1]][0]
        env = {"VR_COURSE": "0", "VR_SNAPS": "", "VR_WHEEL": str(wheel_for(entry, PS2.menu)), "VR_FRAME_LOG": str(wd / "frames.txt"),
               "VR_STALE_LOG": str(wd / "stale_list.txt"), "VR_RACE_LOG": str(wd / "race.txt"), "VR_RACE_LOG_FROM": "0",
               "VR_VIEW_PRESS": f"VR1 (Red):{VIEW_DELAY}", "VR_VIEW_LOG": str(wd / "view.txt"),
               **wheelset_env(wd / "wheelset.txt", self.rs[which]),
               "VR_EXTRA_LUA": str(LUA_DIR / "view_press.lua") + ";" + str(LUA_DIR / "wheelset_log.lua")}
        seconds = START_SECONDS
        if key[0] == "episode":                         # the camera logged and a crash staged (ruling R4)
            env.update({"VR_COCKPIT_LOG": str(wd / "cockpit.txt"), "VR_COCKPIT_FROM": "1500", "VR_COCKPIT_EVERY": "2",
                        "VR_COCKPIT_POLYS": f"{self.cockpit.cockpit_poly[which]:x}", "VR_HANDLING_LOG": str(wd / "h.txt"),
                        "VR_HANDLING_ACT": STAGED_CRASH,
                        "VR_EXTRA_LUA": env["VR_EXTRA_LUA"] + ";" + str(LUA_DIR / "cockpit_log.lua") + ";"
                                        + str(LUA_DIR / "handling_log.lua")})
        if key[0] in ("race", "episode"):
            _, rain, reverse = key[1:]
            line, look = _course_line(set_dir, entry)
            env.update({"VR_AUTOPILOT": str(write_centreline(wd / "line.csv", reverse_points(line) if reverse else line)),
                        "VR_AUTOPILOT_LOOKAHEAD": str(look), "VR_HOLD_CLOCK": "1"})
            if rain:
                env["VR_RAIN"] = "1"
                if key[0] == "race":                    # cars stage 5 (T5-R4): the game's states, the rain's own count, the field
                    env.update({"VR_HANDLING_LOG": str(wd / "h.txt"), "VR_RAIN_COUNT_LOG": str(wd / "rain_count.txt"),
                                "VR_RACE_CARS_TO": str(10 ** 7),
                                "VR_EXTRA_LUA": env["VR_EXTRA_LUA"] + ";" + str(LUA_DIR / "handling_log.lua") + ";"
                                                + str(LUA_DIR / "rain_count.lua")})
            if reverse:
                env["VR_DIRECTION"] = "1"
            seconds = 200 if key[0] == "race" else EPISODE_SECONDS
        run_mame(LUA_DIR / "autoplay.lua", seconds, wd, set_dir, env=env, timeout=5400)
        return Run(wd)

    def prefetch(self):
        def make(k):
            try:
                r = self._make(*k)
            except Exception as e:                     # noqa: BLE001 (raised again by `run`)
                with self._lock:
                    self.failed[k] = e
                return
            with self._lock:
                self.runs[k] = r
        with ThreadPoolExecutor(FL_JOBS) as ex:        # the longest first
            list(ex.map(make, sorted([("v05", k) for k in LIMIT_KEYS] + [(n, k) for n in self.names for k in LIMIT_KEYS]
                                     + [(n, EPISODE_KEY) for n in self.names], key=lambda p: p[1][0] != "race")))

    def longest_start_episode(self) -> int:
        """N of the window rule (`window_end`): the longest closed episode out of the cockpit in the session's start runs (the
        control's and every car's)."""
        if not hasattr(self, "_longest"):
            closed = [e - b for w in ("v05", *self.names) for k in LIMIT_KEYS if k[0] == "start"
                      for b, e in _cockpit_held(self.run(w, k), 10 ** 9) if e is not None]
            assert closed, "no closed episode in the session's start runs: N of the window rule is unknown"
            self._longest = max(closed)
        return self._longest

    def road_points(self, key) -> int:
        """The road points of the key's course (its line 0: one point a road point)."""
        from tests.test_pack_rate import COURSES
        from vrtools.arcade.course import course_entry_at, road_lines
        from vrtools.arcade.directory import decode_directory
        entry = key[1] if key[0] == "start" else COURSES[key[1]][0]
        rs = self.rs["v05"]
        d = decode_directory(rs)[entry]
        return len(road_lines(rs, course_entry_at(rs, d.bank, window_base=d.header_base))[0])

    def run(self, which, key):
        k = (which, key)
        if k in self.failed:
            raise AssertionError(f"the run {k} failed: {self.failed[k]!r}") from self.failed[k]
        return self.runs[k]


@pytest.fixture
def limits(request, cockpit, tmp_path_factory) -> LimitSession:
    if "limits" not in _SESSION:
        s = LimitSession(cockpit, tmp_path_factory.mktemp("cars_cockpit_limits"), _collected_cars(request))
        s.prefetch()
        _SESSION["limits"] = s
    return _SESSION["limits"]


def window_end(episodes: list, run_end: int, n: int) -> int:
    """Cars stage 4, fix round 1 (the lead's R8 rule): the end of a cockpit run's measured window. `episodes`: the run's episodes out
    of the cockpit, (start, end), the end None for one still open at the run's end; `run_end`: the run's last frame; `n`: the
    longest closed episode of the session's start runs. No open episode: the run's end (the window whole). One open that began
    within n frames of the run's end: the window ends at its beginning. One open longer than n: AssertionError (the guard: a run
    that leaves the cockpit for good). Closed episodes do not move the window."""
    opened = [b for b, e in episodes if e is None]
    if not opened:
        return run_end
    assert len(opened) == 1 and run_end - opened[0] <= n, ("out of the cockpit to the run's end", opened, run_end, n)
    return opened[0]


def _cockpit_held(r, n: int | None = None) -> list:
    """Fix round 1, item 2: the run's view press (view_press.lua's V line) between the load and the green, the camera's mode 2 from
    before the green to the run's end but for the game's own episodes out of the cockpit (mode 2 -> other -> 2), each at most
    EPISODE_MAX frames (one still open at the run's end only from the finish, `r.end`, on, or, with `n` (cars stage 4, fix round 1),
    one that began within n frames of the run's end: `window_end`). The episodes (start, end); AssertionError otherwise."""
    lines = [l.split() for l in open(r.wd / "view.txt") if l[:2] in ("V ", "A ")]
    presses = [int(l[1]) for l in lines if l[0] == "V"]
    assert len(presses) == 1 and r.load < presses[0] < r.green, (r.wd.name, "the press", presses, r.load, r.green)
    modes = [(int(l[1]), int(l[2], 16)) for l in lines if l[0] == "A" and int(l[1]) > presses[0]]
    assert modes and modes[0][1] == 2 and modes[0][0] < r.green, (r.wd.name, "the cockpit before the green", modes[:4])
    episodes, out = [], None
    for f, m in modes[1:]:
        if m != 2 and out is None:
            out = f
        elif m == 2 and out is not None:
            episodes.append((out, f))
            out = None
    assert all(e - b <= EPISODE_MAX for b, e in episodes), (r.wd.name, "an episode out of the cockpit", episodes)
    # an episode still open at the run's end is allowed only from the finish on (fix round 2: a run that leaves the cockpit for good
    # mid-race, or in a start run, which has no finish, is not measured in a chase view)
    held = episodes + ([(out, None)] if out is not None else [])
    if out is not None and not (r.end is not None and out >= r.end):
        assert n is not None, (r.wd.name, "out of the cockpit to the run's end", out, r.end)
        window_end(held, r.frames[-1].frame, n)
    return held


def test_the_window_rule_on_made_up_episodes():
    """Fix round 1 (the lead's R8 rule, without MAME): an episode that opens within N frames of the run's end ends the window at its
    beginning; one open for longer than N fails the guard; no episode leaves the window whole; closed episodes leave it whole."""
    n, end = 128, 3049
    assert window_end([], end, n) == end
    assert window_end([(2231, 2359), (2700, 2828)], end, n) == end
    assert window_end([(2231, 2359), (2950, None)], end, n) == 2950
    assert window_end([(end - n, None)], end, n) == end - n
    with pytest.raises(AssertionError, match="out of the cockpit to the run's end"):
        window_end([(2231, 2359), (end - n - 1, None)], end, n)
    with pytest.raises(AssertionError):
        window_end([(2900, None), (3000, None)], end, n)


_MEASURED: dict = {}


def _cockpit_limits(limits, kind: str, car: str) -> dict:
    """The measure of the cockpit runs of `kind` for `car` (once a session): per key (name), the passes over each limit for the car
    and for the control and how many of the car's were excused, the car's unexcused passes (frame, limit, value, road point), the
    worst values, the episodes; and the problems that are not the rain's room. The place excuse is tests/cars_rules.py's
    `place_excused` (the whole-branch review's I2): never for `need`; for `records` up to the frame's budget (10 500). A pass over a
    limit is excused only within PARK_NEAR
    road points (test_pack_rate's, both ways along the line) of a place where v0.5's control run of the same key is over THAT limit
    itself (each limit's excuses its own; the road point of a pass from race_log's P lines); nothing else is excused."""
    if (kind, car) in _MEASURED:
        return _MEASURED[(kind, car)]
    from tests import cars_rules as R
    from tests.test_frame_rate import _stale
    from tests.test_pack_rate import MARGIN_FLOOR, PARK_NEAR, RECORDS_MAX
    from vrtools.arcade.budget import FRAME_BUDGET
    from vrtools.mame.framerate import DEADLINE_MS, RAIN_BUSY_MAX_MS
    need_max = FRAME_BUDGET - MARGIN_FLOOR
    out = {"worst": {}, "counts": {}, "episodes": {}, "fps": [], "room": {}, "room_off": {}, "passes": {},
           "keys": [k for k in LIMIT_KEYS if k[0] == kind]}

    def places(r):
        return {int(p[1]): int(p[7]) for p in (l.split() for l in open(r.wd / "race.txt")) if p and p[0] == "P"}

    longest = limits.longest_start_episode()
    for key in out["keys"]:
        a, b = limits.run("v05", key), limits.run(car, key)
        name = "_".join(map(str, key))
        if (a.load, a.green) != (b.load, b.green):
            out["fps"].append((name, "not the same schedule", (a.load, a.green), (b.load, b.green)))
            continue
        ea, eb = _cockpit_held(a, longest), _cockpit_held(b, longest)
        out["episodes"][name] = (ea, eb)
        n = limits.road_points(key)
        pa, pb = places(a), places(b)
        ends = {"a": window_end(ea, a.frames[-1].frame, longest), "b": window_end(eb, b.frames[-1].frame, longest)}
        sa = [f for f in (a.stretch() if a.end else [f for f in a.frames if a.start and f.frame >= a.start]) if f.frame < ends["a"]]
        st = [f for f in (b.stretch() if b.end else [f for f in b.frames if b.start and f.frame >= b.start]) if f.frame < ends["b"]]
        rain = kind == "race" and key[2]
        out["passes"][name] = len(st)
        if len(st) < 300:
            out["fps"].append((name, "too few passes", len(st)))
            continue
        case = {}
        for limit, over_of in (("need", lambda f: f.need > need_max), ("records", lambda f: rain and f.records > RECORDS_MAX)):
            v05_over = [f for f in sa if over_of(f)]
            spots = {pa[f.frame] for f in v05_over if f.frame in pa}
            car_over = [f for f in st if over_of(f)]
            excused = [f for f in car_over if R.place_excused(limit, getattr(f, limit), pb.get(f.frame), spots, n, PARK_NEAR)]
            off = []
            if limit == "records" and car_over:         # cars stage 5 (T5-R4): off the racing line recorded, not gated
                passes = [f.frame for f in st]
                gone = R.off_line(passes, R.incidents(b.wd, passes))
                off = [f for f in car_over if f not in excused and f.frame in gone]
            bad = [(f.frame, limit, getattr(f, limit), pb.get(f.frame)) for f in car_over if f not in excused and f not in off]
            if bad and limit == "need":
                out["fps"].append((name, "need (frame, limit, value, road point)", bad[:5], len(bad)))
            if bad and limit == "records":
                out["room"][name] = [(f, v, rp) for f, _, v, rp in bad]   # every one (fix round 1: the listed case's bound)
            if off:
                out["room_off"][name] = ([(f.frame, f.records, pb.get(f.frame)) for f in off][:5], len(off))
            case[limit] = {"car": len(car_over), "control": len(v05_over), "excused": len(excused), "off_line": len(off)}
        skipped = [f.frame for f in st if f.skipped]
        if skipped:
            out["fps"].append((name, "lists skipped", skipped[:5]))
        cap = RAIN_BUSY_MAX_MS if rain else DEADLINE_MS
        w = {"need": max(f.need for f in st), "records": max(f.records for f in st), "busy_us": max(f.busy_us for f in st),
             "stale": len(_stale(b)), "overrun": sorted({f.overrun for f in st})}
        out["worst"][name], out["counts"][name] = w, case
        if w["busy_us"] >= cap * 1000:
            out["fps"].append((name, "busy", w["busy_us"], [f.frame for f in st if f.busy_us >= cap * 1000][:5]))
        if w["stale"] or len(w["overrun"]) != 1:
            out["fps"].append((name, "stale or overrun", w["stale"], w["overrun"]))
    _MEASURED[(kind, car)] = out
    return out


@pytest.mark.parametrize("car", CARS)
@pytest.mark.parametrize("kind", ["start", "race"])
def test_car_cockpit_frame_limits(limits, record_property, kind, car):
    """The 60 fps limits in the cockpit view, hard for every car and kind. The cockpit view held from before the green on every run
    (VR1, view_press.lua; `_cockpit_held`: the guard included, a run that ends out of the cockpit fails, but an episode that began
    within the session's longest closed start episode of the run's end ends the measured window there: `window_end`), every course's start
    straight ("start", START_SECONDS) and two laps of Island, Mountain and Beltway DRY and RAIN and of Island reverse DRY and RAIN
    ("race"), the car driving its own race on the schedule of v0.5's control run (cars stage 4, the lead's ruling R2). The session
    lead's ruling 3 (stage 3b): a camera that sees more may draw more while under the limits, so no comparison with v0.5's records.
    Every pass from the race start: the records needed at most 10 100 (no pass over excused: tests/cars_rules.py's place excuse has
    none for `need`, the whole-branch review's I2; before it: a pass over excused only near a place where the control is
    over it: `_cockpit_limits`), no list skipped, every pass under DEADLINE_MS (in RAIN the rain's cap), no stale list, the overrun
    counter still; at least 300 passes a run. The rain's room (10 200 drawn in RAIN) is its own test (the lead's ruling R7). Recorded
    per case: each limit's passes over for the car and for the control and how many of the car's were excused."""
    m = _cockpit_limits(limits, kind, car)
    record_property("worst", m["worst"])
    record_property("over_counts", m["counts"])
    record_property("episodes", m["episodes"])
    print("worst", m["worst"], "over", m["counts"], "episodes", m["episodes"])
    assert m["fps"] == [], m["fps"]
    assert len(m["worst"]) == len(m["keys"]), sorted(m["worst"])


ON_LINE_OPEN = ("the owner's decision open on the rain's room on the racing line with the pace's first values (1 Dec), re-measured "
                "when the factors are final")
# car -> {case: (the on-line passes over 10 200, (first, last road point), the most records)} measured 1 Dec (the pace's first values,
# RECOVER 120), the only xfail case: the F-1 70'S on Island reverse RAIN, road point 6, 1 pass at 10 209 records (need 8 341, the rain
# drew 1 868), at 209 km/h in the start's traffic, no incident of the game's within RECOVER and not near a place where v0.5's control
# is over 10 200. Fix round 1 (Important 1): the entry is the case's bound (tests/cars_rules.py, room_breaches), the marker on that
# one (car, case) only. Tuning 1 (2 Dec, each car's pace x 0.97), measured again on the tuned head: that case's 14 passes over 10 200
# (up to 10 497) are all off the racing line (recorded, not gated), none on it; its entry and its marker are removed; no other case
# goes over on the line.
ROOM_ON_LINE: dict = {}
ROOM_KEYS = {"_".join(map(str, k)): k for k in LIMIT_KEYS if k[0] == "race" and k[2]}


@pytest.mark.parametrize("car,case", room_params(CARS, ROOM_KEYS, ROOM_ON_LINE, ON_LINE_OPEN))
def test_car_cockpit_rains_room(limits, record_property, car, case):
    """The rain's room in the cockpit runs (the lead's ruling R7: split from the 60 fps limits, the same runs, the same rule): in RAIN
    the records drawn at most 10 200 (test_pack_rate's RECORDS_MAX), a pass over excused (tests/cars_rules.py's place excuse: at most
    the frame's budget, 10 500, the whole-branch review's I2) within PARK_NEAR road points of a place where
    v0.5's control run of the same key draws over 10 200 itself; each RAIN `race` run its own case (the start runs are never in RAIN).

    Cars stage 5, the lead's ruling T5-R4: the lead asked "The rain question (accept thinner rain off the racing line, as v0.5 does)
    is still open for when you want to answer it."; the owner answered "accept": a pass off the racing line (tests/cars_rules.py: the game's spin-out, crash or off-course state, RECOVER passes after it) is
    recorded, not gated. On the racing line the rain's room stays gated.

    Fix round 1 (Important 1): one test a (car, case). The (car, case) pairs ROOM_ON_LINE lists, with their counts as the bound, are
    expected to fail (ON_LINE_OPEN), and only the gate's own assert is under that marker: the case measured (its run made, on the
    control's schedule), the logs (h.txt finished, race.txt's off-course field, the rain's count, at least 300 passes) and the listed
    entry as the bound (no more passes, no other road points, no more records) are raised with pytest.fail, which the marker does not
    take."""
    from tests import cars_rules as R
    try:
        m = _cockpit_limits(limits, "race", car)
        r = limits.run(car, ROOM_KEYS[case])
        R.incidents(r.wd, [])                          # h.txt finished, race.txt's off-course field logged
        rain_logged = bool(R.rain_drawn(r.wd))
    except Exception as e:                             # noqa: BLE001 (a failed run, an unfinished log: never under the marker)
        pytest.fail(f"{car} {case}: the run or its logs: {e}")
    if case not in m["counts"]:
        pytest.fail(f"{car} {case}: not measured: {[p for p in m['fps'] if p[0] == case]}")
    over = m["room"].get(case, [])
    record_property("over_counts", m["counts"][case]["records"])
    record_property("off_line_recorded", m["room_off"].get(case))
    record_property("unexcused_records", (over[:5], len(over)))
    R.room_gate(f"{car} {case}", m["passes"][case], rain_logged, over, ROOM_ON_LINE.get(car, {}).get(case),
                "passes drawing more than the rain's room on the racing line, not near a place where the control does")


@pytest.mark.parametrize("car", CARS)
def test_the_camera_comes_back_to_the_cars_eye_after_the_games_episodes(limits, cockpit, record_property, car):
    """Fix round 1, item 5a: in the car's run of EPISODE_KEY (Island RAIN, VR1 held) the game's episodes out of the cockpit (mode 2
    -> other -> 2: crashes) end with the camera back at the car's eye: after each, within 300 frames, straight and level frames with
    the distance converged put the eye within STRAIGHT of the F-1's eye + D. Cars stage 4 (the lead's ruling R4): the run stages its
    own crash (STAGED_CRASH: the game's crash counter set once at 200 km/h, handling_log.lua's T line), so the episode no longer
    depends on the car's driving producing one (its trigger recorded). At least one episode; an empty window fails."""
    r = limits.run(car, EPISODE_KEY)
    staged = [l for l in open(r.wd / "h.txt") if l.startswith("T ") and l.split()[4] == "crash"]
    record_property("staged", staged)
    assert staged, "the staged crash did not fire (handling_log.lua's crash trigger)"
    log = Log(r.wd)
    target, poly, want = cockpit.target(car), cockpit.cockpit_poly[car], np.array(cockpit.eye[car])
    eps = [(b, e) for b, e in _cockpit_held(r) if e is not None]
    assert eps, "no episode out of the cockpit in the run"
    seen = []
    for b, e in eps:
        back = log.frames(e, e + 300, poly, target, still=True)
        assert back, ("no converged straight frame after the episode", b, e)
        worst = max(float(np.abs(log.eye(f, poly) - want).max()) for f in back)
        assert worst < STRAIGHT, ("the eye after the episode", b, e, worst)
        seen.append((b, e, len(back), round(worst, 4)))
    record_property("episodes", seen)


def test_the_wheel_set_draws_its_even_frames_only_in_every_course(limits, record_property):
    """Stage 3b (deferred item 6a), on v0.5's set: in every one of the fourteen runs (each course of the wheel's start straight, two
    laps of Island, Mountain and Beltway DRY and RAIN and of Island reverse DRY and RAIN, the cockpit view held) the opponents' wheel
    set's draw (0xfefd0a, entry (+0xb4 >> 1) & 7) reads entries 0, 2, 4, 6 only and no write of an entity's +0xb4 has bit 1 set
    (wheelset_log.lua); the cars' replays of the same races likewise. Each log finished, its draw read some entry and some write was
    seen (an empty log fails)."""
    from vrtools.mame.runner import parse_wheelset_log, wheelset_problems
    seen, bad = {}, {}
    for which in ("v05", *limits.names):
        for key in LIMIT_KEYS:
            r = limits.run(which, key)
            w = parse_wheelset_log(r.wd / "wheelset.txt")
            name = "_".join(map(str, (_slug(which), *key)))
            seen[name] = (sorted(w.reads), w.writes)
            if wheelset_problems(w):
                bad[name] = wheelset_problems(w)
    record_property("entries", seen)
    print(seen)
    assert bad == {}, bad
