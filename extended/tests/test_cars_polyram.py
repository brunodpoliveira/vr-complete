"""Cars stage 0: the polygon RAM spike (docs/superpowers/plans/2026-11-27-cars-stage-0-polyram.md; spec S4). Game-side code copies a
payload from a data bank into polygon RAM at every course load (cars.polyram's loader, in the pass that locks the course: the
main loop's list submit) and the game draws the player's body from the copy.

The payloads are the spike's test payloads (cars.polyram.SPIKES), the F-1's own objects read from the built set's polygon ROM at
build time: `f1_bodies` (the body and the cockpit body; Island's car table row 0 pointed at their copies) and `f1_full` (the F-1's objects of the caps table,
14 510 words; Island's and Beltway's row 0 pointed at the body's copy). The sets: pack 2 built from the tree once a session
(tests/pack_sets.py, `polyram_spike`) and the v0.5 PS2 Tracks set (VR_V05_PS2_SET, copied into the session's folder: never run
in place). Needs MAME, VR_ROMDIR, VR_PS2_DISC and VR_V05_PS2_SET; skips without them (FAILS under VR_REQUIRE_REFERENCE_SETS=1:
tests/reference_sets.py). The runs are made together at the first test (JOBS MAME processes)."""
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

DISC = os.environ.get("VR_PS2_DISC")
JOBS = 2
ISLAND, BELTWAY = 3, 5                          # pack 2's menu entries
BODY_SECONDS = 50                               # the race starts some 27 s in; the cockpit pictures end some 16 s after it
CHASE_SNAPS = (100, 160, 220, 280, 340, 400)    # frames after the race start (autoplay.lua's VR_SNAPS_AFTER_START): VR2
VR1_PRESS = 2060                                # the cockpit button (test_inputs.lua, an absolute frame: both runs load on one frame)
COCKPIT_SNAPS = (640, 700, 760, 820, 880, 940)  # after the camera's flight into the cockpit (some 100 frames from the press)
SESSION_SECONDS = 300                           # race_end.lua: a one-lap race, the attract, a second game's race
FINISH_SECONDS = 400                            # Island's five laps to the finish (test_pack_gates' gate b)
BUSY_SLACK_US = 50                              # a race pass's time within 0.05 ms of v0.5's at the same frame



@pytest.fixture(autouse=True)
def _inputs():
    """`mame`, VR_PS2_DISC or VR_V05_PS2_SET missing: skip, or FAIL under VR_REQUIRE_REFERENCE_SETS=1."""
    from tests.reference_sets import missing_input, reference_set, required_ps2_disc
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()
    reference_set("VR_V05_PS2_SET")


def _course_line(set_dir: Path, entry: int):
    """The course's road line test_pack_rate drives (COURSES: the entry's line and lookahead) as points."""
    from tests.test_pack_rate import COURSES
    from vrtools.arcade.course import course_entry_at, road_lines
    from vrtools.arcade.directory import decode_directory
    from vrtools.arcade.romset import RomSet
    li, look = next((li, look) for e, li, look in COURSES.values() if e == entry)
    rs = RomSet.from_zip(set_dir / "vr.zip", verify=False)
    d = decode_directory(rs)
    return [(p.x, p.z) for p in road_lines(rs, course_entry_at(rs, d[entry].bank, window_base=d[entry].header_base))[li]], look


class SpikeSession:
    def __init__(self, romset_zip: Path, base: Path, tmp_path_factory):
        from tests.pack_sets import built
        from tests.reference_sets import reference_set
        from vrtools.cli import EXTRA_ZIPS
        self.base = base
        self.v05 = base / "v05"                                      # the reference set, copied (never run in place)
        self.v05.mkdir()
        for name in ("vr.zip", *EXTRA_ZIPS):
            shutil.copy(reference_set("VR_V05_PS2_SET") / name, self.v05 / name)
        self.sets = {kind: built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC, polyram_spike=kind)
                     for kind in ("f1_bodies", "f1_full")}
        self.runs, self.failed, self._lock = {}, {}, threading.Lock()

    def set_of(self, which: str) -> Path:
        return self.v05 if which == "v05" else self.sets[which]

    def _cars_env(self, wd: Path, set_dir: Path) -> dict:
        from vrtools.arcade.cars import polyram
        from vrtools.arcade.romset import RomSet
        from vrtools.mame.runner import polyram_env
        return polyram_env(wd / "polyram.txt", polyram.f1_polys(RomSet.from_zip(set_dir / "vr.zip", verify=False)))

    def _make(self, key):
        from tests.test_frame_rate import Run
        from vrtools.arcade.course import DIRECTION_RAM
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.select import wheel_for
        from vrtools.mame.runner import LUA_DIR, run_mame, write_centreline
        kind, which = key
        wd = self.base / f"{kind}_{which}"
        wd.mkdir(parents=True, exist_ok=True)
        set_dir = self.set_of(which)
        env = {"VR_COURSE": "0", "VR_SNAPS": "", "VR_COLLISION_LOG": str(wd / "c.txt"),    # the autopilot's position
               "VR_FRAME_LOG": str(wd / "frames.txt"), "VR_RATE_LOG": str(wd / "rate.txt"),
               "VR_STALE_LOG": str(wd / "stale_list.txt"), "VR_RACE_LOG": str(wd / "race.txt"), "VR_RACE_LOG_FROM": "0",
               **self._cars_env(wd, set_dir)}
        extra = [str(LUA_DIR / "polyram_log.lua")]
        if kind == "body":                                           # Island DRY, VR2 then VR1, pictured
            line, look = _course_line(set_dir, ISLAND)
            env.update({"VR_WHEEL": str(wheel_for(ISLAND, PS2.menu)), "VR_AUTOPILOT": str(write_centreline(wd / "line.csv", line)),
                        "VR_AUTOPILOT_LOOKAHEAD": str(look), "VR_SNAPS_AFTER_START": ",".join(map(str, CHASE_SNAPS + COCKPIT_SNAPS)),
                        "VR_SNAP_LOG": str(wd / "snaps.txt"), "VR_TEST_INPUT": f"{VR1_PRESS}:VR1 (Red):8",
                        "VR_TEST_LOG": str(wd / "inputs.txt")})
            extra.append(str(LUA_DIR / "test_inputs.lua"))
            seconds = BODY_SECONDS
        elif kind in ("island_beltway", "beltway_island"):           # two games: a one-lap race, the attract, a second game
            first, second = (ISLAND, BELTWAY) if kind == "island_beltway" else (BELTWAY, ISLAND)
            (l1, look1), (l2, _) = _course_line(set_dir, first), _course_line(set_dir, second)
            env.update({"VR_WHEEL": str(wheel_for(first, PS2.menu)), "VR_AUTOPILOT": str(write_centreline(wd / "l1.csv", l1)),
                        "VR_AUTOPILOT_LOOKAHEAD": str(look1), "VR_END_LOG": str(wd / "end.txt"),
                        "VR_DIRECTION_RAM": f"{DIRECTION_RAM:x}", "VR_END_NEXT": f"{wheel_for(second, PS2.menu)}:0",
                        "VR_END_NEXT_LINE": str(write_centreline(wd / "l2.csv", l2))})
            extra.insert(0, str(LUA_DIR / "race_end.lua"))
            seconds = SESSION_SECONDS
        else:                                                        # "finish": Island DRY to the finish, the clock held, taped
            line, look = _course_line(set_dir, ISLAND)
            env.update({"VR_WHEEL": str(wheel_for(ISLAND, PS2.menu)), "VR_AUTOPILOT": str(write_centreline(wd / "line.csv", line)),
                        "VR_AUTOPILOT_LOOKAHEAD": str(look), "VR_HOLD_CLOCK": "1", "VR_INPUT_LOG": str(wd / "tape.txt")})
            if which != "v05":
                env["VR_INPUT_REPLAY"] = str(self.run("finish", "v05").wd / "tape.txt")
            seconds = FINISH_SECONDS
        env["VR_EXTRA_LUA"] = ";".join(extra)
        run_mame(LUA_DIR / "autoplay.lua", seconds, wd, set_dir, env=env, timeout=5400)
        return Run(wd, finish=kind == "finish")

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
        for wave in (False, True):                     # the taped replays after the run that records their tape
            with ThreadPoolExecutor(JOBS) as ex:
                list(ex.map(make, [k for k in keys if (k[0] == "finish" and k[1] != "v05") == wave]))

    def run(self, *key):
        if key in self.failed:
            raise AssertionError(f"the run {key} failed: {self.failed[key]!r}") from self.failed[key]
        if key not in self.runs:
            self.runs[key] = self._make(key)
        return self.runs[key]


NEEDS = {"test_f1_body_from_ram_is_the_same_picture": [("body", "v05"), ("body", "f1_bodies")],
         "test_full_car_copy_fits_the_load": [("island_beltway", "f1_full"), ("beltway_island", "f1_full")],
         "test_no_stale_list_and_the_frame_limits": [("finish", "v05"), ("finish", "f1_full")],
         "test_polygon_ram_stays_in_the_first_megabyte": [("island_beltway", "f1_full"), ("beltway_island", "f1_full")]}
_SESSION: dict = {}


@pytest.fixture
def spike(request, tmp_path_factory) -> SpikeSession:
    if "s" not in _SESSION:
        from tests.reference_sets import required_romset_zip
        s = SpikeSession(required_romset_zip(), tmp_path_factory.mktemp("cars_polyram"), tmp_path_factory)
        s.prefetch([k for i in request.session.items for k in NEEDS.get(getattr(i, "originalname", i.name), [])])
        _SESSION["s"] = s
    return _SESSION["s"]


def _snaps(r) -> tuple[int, dict[int, Path]]:
    """(the race start's frame, {frames after the race start: the PNG}) from autoplay.lua's VR_SNAP_LOG."""
    files = sorted((r.wd / "snap").rglob("*.png"))
    starts, out = set(), {}
    for line in open(r.wd / "snaps.txt"):
        n, frame, after = map(int, line.split()[1:])                # S <n> <frame> <frames after the race start>
        starts.add(frame - after)
        out[after] = files[n - 1]
    assert len(starts) == 1, starts
    return starts.pop(), out


def test_f1_body_from_ram_is_the_same_picture(spike):
    """Island DRY, the player's body (`+0x18`, `+0xac`) and cockpit body (`+0xa2`, which the cockpit view draws), all from Island's
    car table row 0, drawn from their polygon-RAM copies: the pictures at six frames in the chase view (VR2) and six in the cockpit
    (VR1) are byte-identical to v0.5's, the race's first logic frame at the same distance from the race start on both; the record
    count of every pass from the race's first logic frame is v0.5's; at each chase frame the list MAME rendered drew the body's
    copy, at each cockpit frame the cockpit body's (their polygon-RAM addresses, polyram_log.lua's M lines); v0.5's drew nothing
    from polygon RAM."""
    from vrtools.arcade.cars import polyram
    from vrtools.arcade.romset import RomSet
    from vrtools.mame.runner import parse_polyram_marks
    a, b = spike.run("body", "v05"), spike.run("body", "f1_bodies")
    (ta, sa), (tb, sb) = _snaps(a), _snaps(b)
    assert ta == tb and a.start - ta == b.start - tb, ("the race start or its first logic frame", ta, tb, a.start, b.start)
    named = CHASE_SNAPS + COCKPIT_SNAPS
    assert sorted(sa) == sorted(sb) == sorted(named), (sorted(sa), sorted(sb))
    differ = [k for k in named if sa[k].read_bytes() != sb[k].read_bytes()]
    assert differ == [], ("pictures that differ from v0.5's (frames after the race start)", differ)
    ra = {f.frame: f.records for f in a.frames if f.frame >= a.start}
    rb = {f.frame: f.records for f in b.frames if f.frame >= b.start}
    assert len(ra) > 600 and ra == rb, ("the records a pass", next(((k, ra[k], rb.get(k)) for k in ra if ra[k] != rb.get(k)), None))
    rs = RomSet.from_zip(spike.set_of("f1_bodies") / "vr.zip", verify=False)
    body, cockpit = (next(poly for poly, _tex, n in polyram.ram_records(rs) if n == o.records)
                     for o in polyram.spike_payload(rs, "f1_bodies"))
    marks = parse_polyram_marks(b.wd / "polyram.txt")
    missing = [(k, "body") for k in CHASE_SNAPS if body not in marks.ram_objects_at(tb + k)] + \
              [(k, "cockpit body") for k in COCKPIT_SNAPS if cockpit not in marks.ram_objects_at(tb + k)]
    assert missing == [], ("pictured frames not drawing the copy from polygon RAM", missing)
    assert not parse_polyram_marks(a.wd / "polyram.txt").ram_draws


def _games(r) -> list[int]:
    """The frames of the session's race loads (race_end.lua's L lines: the first frame end the next mode reads 0x11)."""
    return [int(l.split()[1]) for l in open(r.wd / "end.txt") if l.startswith("L ")]


@pytest.mark.parametrize("kind", ["island_beltway", "beltway_island"])
def test_full_car_copy_fits_the_load(spike, kind):
    """A payload of 14 510 words (one car at the caps: the F-1's objects) on Island and Beltway, first game and second game after
    the attract: at each game's load, the uploads in the lists MAME rendered cover the payload exactly (every object's polygon-RAM
    address, length and sum, cars.polyram.uploads_of) at frames before the first frame whose rendered list draws a car object,
    and none from that frame to the next game's load (nor before the first game's). The loader found the select screens' bank at
    the window and put it back (the bank register's last write before the loader's first, and the loader's last)."""
    from vrtools.arcade.cars import layout, polyram
    from vrtools.arcade.romset import RomSet
    from vrtools.mame.runner import parse_polyram_log, parse_polyram_marks
    r = spike.run(kind, "f1_full")
    want = sorted(polyram.uploads_of(RomSet.from_zip(spike.set_of("f1_full") / "vr.zip", verify=False)))
    assert sum(w for _, w, _ in want) == polyram.SPIKE_FULL_WORDS, want
    ups, marks = parse_polyram_log(r.wd / "polyram.txt"), parse_polyram_marks(r.wd / "polyram.txt")
    loads = _games(r)
    assert len(loads) == 2, ("two games", loads)
    assert [u for u in ups if u.frame < loads[0]] == [], "uploads before the first game's load"
    code = layout.block("polyram loader")
    mine = [k for k, (_, pc, _) in enumerate(marks.banks) if code.start <= pc < code.start + code.size]
    assert len(mine) == 2 * len(loads), ("the loader's bank writes: two a load", [marks.banks[k] for k in mine])
    for k in mine[::2]:
        assert k > 0 and marks.banks[k - 1][2] == marks.banks[k + 1][2] == polyram.SELECT_BANK, (marks.banks[k - 1:k + 2])
    for k, load in enumerate(loads):
        nxt = loads[k + 1] if k + 1 < len(loads) else 1 << 30
        first_car = next(f for f in marks.car_frames if load <= f < nxt)
        before = {(u.adr, u.words, u.sum) for u in ups if load <= u.frame < first_car}
        after = [u for u in ups if first_car <= u.frame < nxt]
        print(kind, "game", k + 1, "load", load, "first car frame", first_car, "upload frames",
              sorted({u.frame for u in ups if load <= u.frame < first_car}))
        assert sorted(before) == want, (kind, k, "the uploads before the first car frame", len(before), len(want))
        assert after == [], (kind, k, "uploads from the first car frame on", after[:3])


def test_no_stale_list_and_the_frame_limits(spike, record_property):
    """Island DRY to the finish with the full payload, the v0.5 run's autopilot tape replayed; the race loads on v0.5's frame.
    The loader fired in this run: the uploads MAME rendered are the payload's exactly, all before the first car frame, none from it
    to the run's end, and the body is drawn from polygon RAM from that frame (v0.5's run: no upload, nothing from RAM).
    The copy's own pass, the lock pass (the pass whose list carries the uploads: its frame is the first that renders them, the
    frame before the load's), is under DEADLINE_MS and submits a fresh list (not among stale_list.lua's stale passes); its time and
    v0.5's are recorded. The passes from it to the race's first logic frame (the course load: 47 ms in v0.5 too, so no deadline holds
    there) have v0.5's time within BUSY_SLACK_US, v0.5's record count and v0.5's stale status.
    The race, from its first logic frame to the finish: no stale display list (test_frame_rate's `_stale`, which excuses the pass
    right after the load, stale on v0.5 too), the overrun counter 0x501148 at every pass v0.5's and the same throughout, every pass
    under DEADLINE_MS and within BUSY_SLACK_US of v0.5's at the same frame, every pass's record count v0.5's, and no pass needing
    more than FRAME_BUDGET - MARGIN_FLOOR records (test_pack_rate's 10 100) or skipping a list."""
    from tests.test_frame_rate import _stale
    from tests.test_pack_rate import MARGIN_FLOOR
    from vrtools.arcade.budget import FRAME_BUDGET
    from vrtools.arcade.cars import polyram
    from vrtools.arcade.romset import RomSet
    from vrtools.mame.framerate import DEADLINE_MS
    from vrtools.mame.runner import parse_polyram_log, parse_polyram_marks, parse_stale_log
    a, b = spike.run("finish", "v05"), spike.run("finish", "f1_full")
    assert (a.wd / "tape.txt").read_text() == (b.wd / "tape.txt").read_text(), "the replay did not feed v0.5's inputs"
    assert a.load == b.load and a.start == b.start and b.end, (a.load, b.load, a.start, b.start, b.end)
    # the loader fired, and only before the first car frame
    rs = RomSet.from_zip(spike.set_of("f1_full") / "vr.zip", verify=False)
    ups, marks = parse_polyram_log(b.wd / "polyram.txt"), parse_polyram_marks(b.wd / "polyram.txt")
    assert ups, "no upload in the full payload's run"
    lock = min(u.frame for u in ups)
    first_car = next(f for f in marks.car_frames if f > lock)
    assert sorted({(u.adr, u.words, u.sum) for u in ups if u.frame < first_car}) == sorted(polyram.uploads_of(rs))
    assert [u for u in ups if u.frame >= first_car] == [], ("uploads during the race", [u for u in ups if u.frame >= first_car][:3])
    body = next(poly for poly, _tex, n in polyram.ram_records(rs) if n == polyram.spike_payload(rs, "f1_full")[0].records)
    assert marks.ram_draws and min(marks.ram_draws) == first_car and body in marks.ram_objects_at(first_car), (marks.ram_draws[:3],
                                                                                                             first_car)
    assert parse_polyram_log(a.wd / "polyram.txt") == [] and parse_polyram_marks(a.wd / "polyram.txt").ram_draws == []
    # the lock pass and the load
    fa, fb = {f.frame: f for f in a.frames}, {f.frame: f for f in b.frames}
    sa, sb = set(parse_stale_log(a.wd / "stale_list.txt")), set(parse_stale_log(b.wd / "stale_list.txt"))
    assert lock in fa and lock in fb and lock < b.load, ("the lock pass", lock, b.load)
    record_property("lock_pass_us", {"spike": fb[lock].busy_us, "v05": fa[lock].busy_us})
    print("lock pass", lock, "busy", fb[lock].busy_us, "us against v0.5's", fa[lock].busy_us)
    assert fb[lock].busy_us < DEADLINE_MS * 1000 and lock not in sb, ("the lock pass", lock, fb[lock].busy_us, lock in sb)
    load = [f for f in sorted(fb) if lock < f < b.start]
    assert load and all(f in fa for f in load), ("the load's passes", load)
    off = [(f, fb[f].busy_us, fa[f].busy_us, fb[f].records, fa[f].records, f in sb, f in sa) for f in load
           if abs(fb[f].busy_us - fa[f].busy_us) > BUSY_SLACK_US or fb[f].records != fa[f].records or (f in sb) != (f in sa)]
    assert off == [], ("the load's passes off v0.5's", off)
    # the race
    stretch = b.stretch()
    assert len(stretch) > 5000, len(stretch)
    assert _stale(b) == [], ("stale lists", _stale(b))
    assert {f.overrun for f in stretch} == {stretch[0].overrun} and all(f.overrun == fa[f.frame].overrun for f in stretch), \
        ("0x501148", sorted({f.overrun for f in stretch}))
    over = [(f.frame, f.busy_us) for f in stretch if f.busy_us >= DEADLINE_MS * 1000]
    ref = {f.frame: f.busy_us for f in a.stretch()}
    drift = [(f.frame, f.busy_us, ref.get(f.frame)) for f in stretch if ref.get(f.frame) is None
             or abs(f.busy_us - ref[f.frame]) > BUSY_SLACK_US]
    worst = max(stretch, key=lambda f: f.busy_us)
    record_property("worst_busy_us", worst.busy_us)
    record_property("max_drift_us", max(abs(f.busy_us - ref.get(f.frame, f.busy_us)) for f in stretch))
    assert over == [] and drift == [], ("over the deadline", over[:5], "off v0.5's time", drift[:5])
    ra, rb = {f.frame: f.records for f in a.stretch()}, {f.frame: f.records for f in stretch}
    assert ra == rb, ("the records a pass", next(((k, ra[k], rb.get(k)) for k in ra if ra[k] != rb.get(k)), None))
    heavy = [(f.frame, f.need, f.skipped) for f in stretch if f.need > FRAME_BUDGET - MARGIN_FLOOR or f.skipped]
    record_property("need_max", max(f.need for f in stretch))
    assert heavy == [], ("passes over the frame's records or skipping a list", heavy[:5])


def test_polygon_ram_stays_in_the_first_megabyte(spike):
    """Every copy the loader places and every RAM object record it writes lies inside polygon RAM's first MB (words 0x800000..
    0x840000: MAME saves only that much), and so does every upload the sessions' rendered lists carried."""
    from vrtools.arcade.cars import layout, polyram
    from vrtools.arcade.romset import RomSet
    from vrtools.mame.runner import parse_polyram_log
    lo, hi = layout.POLY_RAM
    for kind in ("f1_bodies", "f1_full"):
        rs = RomSet.from_zip(spike.set_of(kind) / "vr.zip", verify=False)
        assert all(lo <= adr and adr + n <= hi for adr, n, _ in polyram.uploads_of(rs)), kind
        assert all(lo <= poly < hi for poly, _tex, _n in polyram.ram_records(rs)), kind
    for kind in ("island_beltway", "beltway_island"):
        ups = parse_polyram_log(spike.run(kind, "f1_full").wd / "polyram.txt")
        assert ups and all(lo <= u.adr and u.adr + u.words <= hi for u in ups), kind
