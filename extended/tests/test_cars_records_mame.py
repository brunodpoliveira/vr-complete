"""Cars stage 5, the best times in the running game (docs/superpowers/plans/2026-11-27-cars-stage-5-field.md section 6; spec section 7;
the owner: "Shared tables, car shown (Recommended)"): a record remembers the car that set it and the ranking page shows it; the
battery RAM keeps v0.5's layout and tag, both ways.

Runs (each on its own work directory; tests/test_pack_gates.py's gate d form: Beltway, normal, race_end.lua's one-lap race with the
clock held, ranking_attract.lua beside autoplay with the car's mark columns logged (VR_RANK_MARKS), BEST_SECONDS: to the name entry
and the attract's first page after the game, which shows the table just raced):
- "coupe": the COUPE's `--car` build on a fresh battery RAM (a snapshot of that page for the owner: `snap/`);
- "v05": v0.5's own set (VR_V05_PS2_SET, copied), the F-1, its inputs taped (input_tape.lua);
- "f1": the normal build (index 0) on v0.5's tape;
- "rain": the COUPE in RAIN (the weather's gate: no record);
- "boot_new_on_v05": the normal build booted on v0.5's battery RAM, the attract's pages (ranking_attract.lua), BOOT_SECONDS;
- "boot_v05_on_coupe": v0.5's set booted on the COUPE's battery RAM, the same (a snapshot of Beltway's page).
The final fix wave (the whole-branch review's I4):
- "above" / "below": the normal build (CAR SELECT in) on a fresh battery RAM, two games in one session (race_end.lua's VR_END_NEXT,
  TWO_SECONDS): a COUPE game (CAR SELECT answered by COUPE_PATH), then an F-1 game, both on Beltway's normal table; at the F-1's
  results, before the game's insert, race_end.lua's VR_END_RETIME sets the COUPE's entry's time (and nothing else of it) to the F-1
  race's time + RETIME (above: the F-1's record ranks ABOVE the COUPE's, which the insert moves down) or - RETIME (below: the F-1's
  ranks BELOW it), so the order does not hang on two autopilot laps' times;
- "boot_above" / "boot_below": the normal build restarted on each one's battery RAM (ranking_attract.lua, BOOT_SECONDS);
- "coupe_rev": the COUPE's `--car` build, Beltway REVERSE, one lap (its reverse table, 4 entries);
- "coupe_tover": the COUPE's `--car` build, Beltway, the race not held (race_end.lua's VR_END_FREE) and ended by time over
  (clock_out.lua, TOVER_AFTER frames after the start), the race end's record state logged (VR_END_WATCH's X lines).
Needs MAME, VR_ROMDIR, VR_PS2_DISC and VR_V05_PS2_SET (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1). Nothing of the
ROMs, the disc or a battery RAM in this file: the font's glyphs are read from the set at the test's run."""
import os
import shutil
import struct
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

DISC = os.environ.get("VR_PS2_DISC")
JOBS = 4
BEST_SECONDS = 270                       # tests/test_pack_gates.py's gate d
BOOT_SECONDS = 700                       # its restart: the attract's pages round to Beltway's
BELTWAY = 5                              # its menu entry and ranking id in pack 2
MAGIC_AT, MAGIC = 0x40E6D0, b"S-RAM CHECK OK P2\x00"
FONT = 0x2F2456                          # the ranking font's glyphs (6 bytes a character), read from the set
COUPE = 3
VISIBLE = (8, 53)                        # the ranking rows' layer shows these columns only (measured: words written at columns 0..61
                                         # on v0.5's page, out/p95/stage5/runs/vis1: those under 8 and over 53 never appear)
TWO_SECONDS = 560                        # the final fix wave: two one-lap Beltway games, each to its name entry and the attract's page
COUPE_PATH = "RRR"                       # CAR SELECT's pushes to the COUPE (autoplay.lua's VR_CAR_PATH, test_cars_screen_mame's)
RETIME = 64                              # 2 s (1/32 s): the COUPE's entry set this far from the F-1 race's time, slower or quicker
TOVER_AFTER = 600                        # clock_out.lua: the time over 10 s after the start


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, reference_set, required_ps2_disc
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()
    reference_set("VR_V05_PS2_SET")


class RecordSession:
    def __init__(self, romset_zip: Path, base: Path, tmp_path_factory):
        from tests.pack_sets import built
        from tests.reference_sets import reference_set
        from vrtools.cli import EXTRA_ZIPS
        self.base = base
        self.v05 = base / "v05set"
        self.v05.mkdir()
        for name in ("vr.zip", *EXTRA_ZIPS):
            shutil.copy(reference_set("VR_V05_PS2_SET") / name, self.v05 / name)
        self.normal = built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC)
        self.coupe = built("ps2", romset_zip, tmp_path_factory, ps2_disc=DISC, car="COUPE")
        self.runs, self.failed, self._lock = {}, {}, threading.Lock()

    def _env(self, wd: Path, set_dir: Path, reverse: bool = False) -> dict:
        """Gate d's environment (Beltway, the autopilot) with race_end.lua and ranking_attract.lua beside autoplay, the tables'
        writes tapped from the coin and the car's mark columns logged."""
        from tests.test_pack_gates import GateSession
        from tests.test_reverse_ranking import BATTERY, TAP_AT
        from vrtools.arcade.cars import records
        from vrtools.arcade.course import DIRECTION_RAM
        from vrtools.mame.runner import LUA_DIR
        env = GateSession._env(None, wd, "beltway", reverse, set_dir)
        env.update({"VR_EXTRA_LUA": f"{LUA_DIR / 'race_end.lua'};{LUA_DIR / 'ranking_attract.lua'}", "VR_END_LOG": str(wd / "end.txt"),
                    "VR_RANK_LOG": str(wd / "log.txt"), "VR_DIRECTION_RAM": f"{DIRECTION_RAM:x}", "VR_RANK_SNAPS": str(BELTWAY),
                    "VR_END_TABLE": f"{BATTERY[0]:x}-{BATTERY[1]:x}", "VR_END_TAP_AT": str(TAP_AT),
                    "VR_RANK_MARKS": f"{records.MARK_AT // 2}:{2 * len(records.MARKS[0])}"})
        return env

    def _wave(self, key):
        """The final fix wave's runs (the module docstring)."""
        from vrtools.arcade.cars import layout
        from vrtools.arcade.pack import PS2
        from vrtools.arcade.ranking import NEW_TABLES
        from vrtools.arcade.select import wheel_for
        from vrtools.mame.runner import LUA_DIR, run_mame
        wd = self.base / key
        wd.mkdir(parents=True, exist_ok=True)
        if key in ("above", "below"):
            env = self._env(wd, self.normal)
            env.update({"VR_CAR_PATH": COUPE_PATH, "VR_END_NEXT": f"{wheel_for(BELTWAY, PS2.menu)}:0:0:",
                        "VR_END_NEXT_LINE": env["VR_AUTOPILOT"],
                        "VR_END_RETIME": f"{NEW_TABLES[BELTWAY - 3]:x}:{COUPE}:{RETIME if key == 'above' else -RETIME}:2"})
            run_mame(LUA_DIR / "autoplay.lua", TWO_SECONDS, wd, self.normal, env=env, timeout=5400)
        elif key == "coupe_rev":
            run_mame(LUA_DIR / "autoplay.lua", BEST_SECONDS, wd, self.coupe, env=self._env(wd, self.coupe, reverse=True), timeout=3600)
        elif key == "coupe_tover":
            env = self._env(wd, self.coupe)
            env.update({"VR_EXTRA_LUA": env["VR_EXTRA_LUA"] + f";{LUA_DIR / 'clock_out.lua'}", "VR_CLOCK_OUT": str(TOVER_AFTER),
                        "VR_END_FREE": "1", "VR_END_WATCH": "1", "VR_CAR_BYTE": f"{layout.CAR_BYTE:x}"})
            run_mame(LUA_DIR / "autoplay.lua", BEST_SECONDS, wd, self.coupe, env=env, timeout=3600)
        return wd

    def _race(self, key):
        from tests.test_pack_gates import GateSession
        from tests.test_reverse_ranking import BATTERY, TAP_AT
        from vrtools.arcade.cars import records
        from vrtools.arcade.course import DIRECTION_RAM
        from vrtools.mame.runner import LUA_DIR, run_mame
        set_dir = {"coupe": self.coupe, "rain": self.coupe, "v05": self.v05, "f1": self.normal}[key]
        wd = self.base / key
        wd.mkdir(parents=True, exist_ok=True)
        env = GateSession._env(None, wd, "beltway", False, set_dir)
        env.update({"VR_EXTRA_LUA": f"{LUA_DIR / 'race_end.lua'};{LUA_DIR / 'ranking_attract.lua'}", "VR_END_LOG": str(wd / "end.txt"),
                    "VR_RANK_LOG": str(wd / "log.txt"), "VR_DIRECTION_RAM": f"{DIRECTION_RAM:x}", "VR_RANK_SNAPS": str(BELTWAY),
                    "VR_END_TABLE": f"{BATTERY[0]:x}-{BATTERY[1]:x}", "VR_END_TAP_AT": str(TAP_AT),
                    "VR_RANK_MARKS": f"{records.MARK_AT // 2}:{2 * len(records.MARKS[0])}"})
        if key == "rain":
            env["VR_RAIN"] = "1"
        if key == "v05":
            env["VR_INPUT_LOG"] = str(wd / "tape.txt")
        if key == "f1":
            env.update({"VR_INPUT_REPLAY": str(self.run("v05") / "tape.txt"), "VR_INPUT_LOG": str(wd / "tape.txt")})
        run_mame(LUA_DIR / "autoplay.lua", BEST_SECONDS, wd, set_dir, env=env, timeout=3600)
        return wd

    def _boot(self, key):
        from tests.test_reverse_ranking import BATTERY
        from vrtools.arcade.cars import records
        from vrtools.mame.runner import LUA_DIR, run_mame
        set_dir, src = {"boot_new_on_v05": (self.normal, "v05"), "boot_v05_on_coupe": (self.v05, "coupe"),
                        "boot_above": (self.normal, "above"), "boot_below": (self.normal, "below")}[key]
        wd = self.base / key
        (wd / "nvram" / "vr").mkdir(parents=True)
        shutil.copy(self.run(src) / "nvram" / "vr" / "nvram", wd / "nvram" / "vr" / "nvram")
        shutil.copy(wd / "nvram" / "vr" / "nvram", wd / "before.bin")
        run_mame(LUA_DIR / "ranking_attract.lua", BOOT_SECONDS, wd, set_dir,
                 env={"VR_RANK_LOG": str(wd / "log.txt"), "VR_RANK_TAP": f"{BATTERY[0]:x}-{BATTERY[1]:x}",
                      "VR_RANK_SNAPS": str(BELTWAY), "VR_RANK_MARKS": f"{records.MARK_AT // 2}:{2 * len(records.MARKS[0])}"}, timeout=3600)
        return wd

    def _make(self, key):
        if key in WAVE:
            return self._wave(key)
        return self._boot(key) if key.startswith("boot") else self._race(key)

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
        for wave in (["v05", "coupe", "rain", "above"], ["f1", "boot_new_on_v05", "boot_v05_on_coupe", "below"],
                     ["coupe_rev", "coupe_tover", "boot_above", "boot_below"]):
            with ThreadPoolExecutor(JOBS) as ex:
                list(ex.map(make, [k for k in wave if k in keys and k not in self.runs]))

    def run(self, key) -> Path:
        if key in self.failed:
            raise AssertionError(f"the run {key} failed: {self.failed[key]!r}") from self.failed[key]
        if key not in self.runs:
            self.runs[key] = self._make(key)
        return self.runs[key]


_SESSION: dict = {}
WAVE = ("above", "below", "coupe_rev", "coupe_tover")
ALL = ("v05", "coupe", "rain", "f1", "boot_new_on_v05", "boot_v05_on_coupe", *WAVE, "boot_above", "boot_below")


@pytest.fixture
def rec(request, tmp_path_factory) -> RecordSession:
    if "s" not in _SESSION:
        from tests.reference_sets import required_romset_zip
        s = RecordSession(required_romset_zip(), tmp_path_factory.mktemp("cars_records"), tmp_path_factory)
        s.prefetch(ALL)
        _SESSION["s"] = s
    return _SESSION["s"]


# ---- reading the runs ---------------------------------------------------------------------------------------------------------
def _battery(wd: Path) -> bytes:
    b = (wd / "nvram" / "vr" / "nvram").read_bytes()
    assert len(b) >= 0x10000, (wd, len(b))
    return b


def _table(battery: bytes) -> list[bytes]:
    from vrtools.arcade.ranking import NEW_TABLES
    at = NEW_TABLES[BELTWAY - 3] - 0x400000
    return [battery[at + 24 * k:at + 24 * k + 24] for k in range(24)]


def _tables_span(battery: bytes) -> bytes:
    """Every ranking table and slot word of the persistent battery RAM, in one string (tests/test_reverse_ranking.py's TABLES)."""
    from tests.test_reverse_ranking import TABLES
    return bytes(battery[a - 0x400000] for a in sorted(TABLES))


def _all_tables() -> dict[int, int]:
    """Every ranking table of the battery RAM: its address and bytes (tests/test_pack_gates.py's gate d)."""
    from vrtools.arcade.ranking import NEW_TABLES, ORIG_REVERSE_TABLES, ORIG_TABLES, REVERSE_TABLES, SHORT_ENTRIES, TABLE_BYTES
    return {b: TABLE_BYTES for b in ORIG_TABLES + NEW_TABLES} | {b: 24 * SHORT_ENTRIES for b in REVERSE_TABLES + ORIG_REVERSE_TABLES}


def _race_time(wd: Path) -> int:
    from tests.test_reverse_ranking import _parse_rank
    r = _parse_rank(wd / "end.txt", ("normal",), _battery(wd))
    assert len(r.times) == 1, (wd, "the race did not finish once", r.times)
    return r.times[0][1]


def _marks(wd: Path, shown: int = BELTWAY, after: int = 0) -> list[list[list[int]]]:
    """The C lines of the first page showing ranking id `shown` (from frame `after` on), its last state: per row, its three tile
    rows' words."""
    lines = [l.split() for l in open(wd / "log.txt") if l.startswith("C ")]
    pages = [l for l in lines if int(l[2]) == shown and int(l[1]) >= after]
    assert pages, (wd, "no page of id", shown, "logged with its mark columns")
    first = pages[0][1]
    last = [l for l in pages if int(l[1]) - int(first) < 260][-1]        # within the page's first screen
    return [[[int(w, 16) for w in t.split(",")] for t in row.split("/")] for row in last[3].split("|")]


def _glyphs(set_dir: Path, text: str) -> list[list[int]]:
    """The words the game's string printer writes for `text` in the mark's colour: three tile rows of 2 x len(text) words."""
    from vrtools.arcade.cars import records
    from vrtools.arcade.romset import V60_PROGRAM, RomSet
    rs = RomSet.from_zip(set_dir / "vr.zip", verify=False)
    out = [[], [], []]
    for ch in text.encode("ascii"):
        g = rs.program[FONT - V60_PROGRAM + 6 * (ch & 0x3F):FONT - V60_PROGRAM + 6 * (ch & 0x3F) + 6]
        for line in range(3):
            out[line] += [records.COLOUR | g[2 * line], records.COLOUR | g[2 * line + 1]]
    return out


# ---- the tests ------------------------------------------------------------------------------------------------------------------
def test_a_coupe_record_is_stored_with_its_car(rec, record_property):
    from tests.test_reverse_ranking import _parse_rank
    from vrtools.arcade.cars import records
    from vrtools.arcade.ranking import NEW_TABLES, TABLE_BYTES
    wd = rec.run("coupe")
    t = _race_time(wd)
    rows = _table(_battery(wd))
    mine = [k for k, e in enumerate(rows) if struct.unpack_from("<I", e, 4)[0] == t and struct.unpack_from("<I", e, 0x10)[0] == t]
    record_property("race_time_s_rank", (round(t / 32, 2), [k + 1 for k in mine]))
    assert len(mine) == 1, ("the COUPE's time in Beltway's table", mine)
    assert records.car_of(rows[mine[0]]) == COUPE, rows[mine[0]].hex()
    assert all(records.car_of(e) == 0 for k, e in enumerate(rows) if k != mine[0]), "another entry got a car"
    r = _parse_rank(wd / "end.txt", ("normal",), _battery(wd))
    table = NEW_TABLES[BELTWAY - 3]
    wrote = {b for f, _, a, _, _ in r.writes if f >= r.loads[0] for b, n in _all_tables().items() if b <= a < b + n}
    assert wrote == {table}, ("the race wrote these tables", sorted(map(hex, wrote)))


def test_the_page_shows_each_entrys_car(rec, record_property):
    """The attract's first page after the COUPE's race (Beltway's table): the COUPE's row shows the COUPE's mark, every other row
    (the defaults) the F-1's; its snapshot is kept for the owner."""
    from vrtools.arcade.cars import records
    first, last = records.MARK_AT // 2, records.MARK_AT // 2 + 2 * len(records.MARKS[0]) - 1
    assert VISIBLE[0] <= first and last <= VISIBLE[1], ("the mark's columns are not where the row's layer is shown", first, last)
    wd = rec.run("coupe")
    t = _race_time(wd)
    rows = _table(_battery(wd))
    rank = next(k for k, e in enumerate(rows) if struct.unpack_from("<I", e, 4)[0] == t)
    assert rank < 6, ("the COUPE's record is not on the page's first screen", rank + 1)
    shown = _marks(wd)
    want = {car: _glyphs(rec.coupe, records.MARKS[car]) for car in (0, COUPE)}
    record_property("snapshots", sorted(str(p) for p in (wd / "snap").rglob("*.png")))
    for k in range(6):
        car = COUPE if k == rank else 0
        assert shown[k] == want[car], ("row", k + 1, "car", car, shown[k], want[car])
    assert list((wd / "snap").rglob("*.png")), "no snapshot of the page"


def test_a_v05_battery_ram_shows_as_the_f1(rec, record_property):
    """v0.5's battery RAM (an F-1 record made in v0.5's own set) boots in the new set with every table kept byte for byte and its
    rows marked as the F-1 (Beltway's page, its record among them)."""
    from vrtools.arcade.cars import records
    wd = rec.run("boot_new_on_v05")
    before, after = (wd / "before.bin").read_bytes(), _battery(wd)
    assert before[MAGIC_AT - 0x400000:MAGIC_AT - 0x400000 + len(MAGIC)] == MAGIC
    assert _tables_span(after) == _tables_span(before), "the new set changed v0.5's tables"
    assert all(records.car_of(e) == 0 for e in _table(after))
    shown = _marks(wd)
    want = _glyphs(rec.normal, records.MARKS[0])
    assert all(row == want for row in shown), shown


def test_the_new_battery_ram_loads_in_v05(rec, record_property):
    """The COUPE's battery RAM boots in v0.5's own set without a reset (every table byte for byte, the magic kept); v0.5's page shows
    the entry as any other (no mark: what it shows in the mark's columns is recorded; its snapshot kept)."""
    wd = rec.run("boot_v05_on_coupe")
    before, after = (wd / "before.bin").read_bytes(), _battery(wd)
    assert after[MAGIC_AT - 0x400000:MAGIC_AT - 0x400000 + len(MAGIC)] == MAGIC
    assert _tables_span(after) == _tables_span(before), "v0.5 reset or changed the new set's tables"
    record_property("v05_mark_columns", _marks(wd))
    record_property("snapshots", sorted(str(p) for p in (wd / "snap").rglob("*.png")))
    assert list((wd / "snap").rglob("*.png")), "no snapshot of v0.5's page"


def test_an_f1_record_is_v05s_byte_for_byte(rec):
    """With the F-1 on v0.5's tape the new set writes the battery RAM v0.5 wrote (the persistent part, byte for byte)."""
    from tests.test_reverse_ranking import BATTERY
    a, b = rec.run("v05"), rec.run("f1")
    assert (a / "tape.txt").read_text() == (b / "tape.txt").read_text(), "the replay did not feed v0.5's inputs"
    assert _race_time(a) == _race_time(b)
    lo, hi = BATTERY[0] - 0x400000, BATTERY[1] - 0x400000 + 1
    ba, bb = _battery(a), _battery(b)
    diff = [hex(0x400000 + k) for k in range(lo, hi) if ba[k] != bb[k]]
    assert diff == [], ("bytes differing", diff[:10], len(diff))


def test_a_rain_race_writes_nothing(rec):
    from tests.test_reverse_ranking import _parse_rank
    wd = rec.run("rain")
    r = _parse_rank(wd / "end.txt", ("normal",), _battery(wd))
    assert len(r.times) == 1, ("the RAIN race did not finish", r.times)
    wrote = {b for f, _, a, _, _ in r.writes if f >= r.loads[0] for b, n in _all_tables().items() if b <= a < b + n}
    assert wrote == set(), ("a RAIN race wrote the tables", sorted(map(hex, wrote)))


def test_the_layout_and_tag_are_v05s(rec):
    """The COUPE's battery RAM against v0.5's (an F-1 record on the same course): the magic and the reverse blocks' tags the same
    bytes; every byte that differs lies in Beltway's table, the game's bookkeeping or the cells a race writes (test_reverse_ranking's
    MAIN_OUTSIDE)."""
    from tests.test_reverse_ranking import BATTERY, BOOKKEEPING, MAIN_OUTSIDE
    from vrtools.arcade.ranking import NEW_TABLES, TABLE_BYTES
    a, b = _battery(rec.run("v05")), _battery(rec.run("coupe"))
    assert a[MAGIC_AT - 0x400000:MAGIC_AT - 0x400000 + len(MAGIC)] == b[MAGIC_AT - 0x400000:MAGIC_AT - 0x400000 + len(MAGIC)] == MAGIC
    table = NEW_TABLES[BELTWAY - 3]
    allowed = set(range(table, table + TABLE_BYTES)) | set(BOOKKEEPING) | MAIN_OUTSIDE
    diff = [0x400000 + k for k in range(BATTERY[0] - 0x400000, BATTERY[1] - 0x400000 + 1) if a[k] != b[k]]
    assert diff and all(x in allowed for x in diff), [hex(x) for x in diff if x not in allowed][:10]


# ---- the final fix wave (the whole-branch review's I4) -------------------------------------------------------------------------
def _entry_times(e: bytes) -> tuple[int, int]:
    return struct.unpack_from("<I", e, 4)[0], struct.unpack_from("<I", e, 0x10)[0]


@pytest.mark.parametrize("order", ["above", "below"])
def test_a_second_record_keeps_each_entrys_car(rec, record_property, order):
    """A COUPE record, then an F-1 record on the same table (Beltway's normal) ranking ABOVE it ("above": the insert moves the COUPE's
    entry down a row) or BELOW it ("below"), then the set restarted on that battery RAM: in the table's bytes the COUPE's entry
    (its time the one VR_END_RETIME set, read back on its Q line) keeps the COUPE and the F-1's (the second race's time) the F-1,
    one row apart in the order asked, every other entry the F-1; the attract's page after the second game and the restarted set's
    page show each row's own car's mark; the restart leaves every table byte as it was."""
    from tests.test_reverse_ranking import _parse_rank
    from vrtools.arcade.cars import records
    wd = rec.run(order)
    r = _parse_rank(wd / "end.txt", ("normal", "normal"), _battery(wd))
    assert len(r.loads) == 2 and len(r.times) == 2, ("two races to their results", r.loads, r.times)
    q = [l.split() for l in open(wd / "end.txt") if l.startswith("Q ")]
    assert len(q) == 1 and q[0][3] != "none", ("the COUPE's entry not retimed", q)
    t2 = r.times[1][1]
    coupe_time = t2 + (RETIME if order == "above" else -RETIME)
    assert _entry_times(bytes.fromhex(q[0][4])) == (coupe_time, coupe_time), q[0]
    rows = _table(_battery(wd))
    cars = [records.car_of(e) for e in rows]
    coupe = [k for k, e in enumerate(rows) if cars[k] == COUPE]
    f1 = [k for k, e in enumerate(rows) if _entry_times(e) == (t2, t2)]
    record_property("rows_coupe_f1", (coupe, f1, round(r.times[0][1] / 32, 2), round(t2 / 32, 2)))
    assert len(coupe) == 1 and _entry_times(rows[coupe[0]]) == (coupe_time, coupe_time), ("the COUPE's entry", coupe)
    assert len(f1) == 1 and cars[f1[0]] == 0, ("the F-1's entry", f1, [cars[k] for k in f1])
    assert f1[0] == (coupe[0] - 1 if order == "above" else coupe[0] + 1), ("the order", f1, coupe)
    assert all(c == 0 for k, c in enumerate(cars) if k != coupe[0]), cars
    assert max(coupe[0], f1[0]) < 6, ("the two records are not on the page's first screen", coupe, f1)
    want = {car: _glyphs(rec.normal, records.MARKS[car]) for car in (0, COUPE)}
    boot = rec.run(f"boot_{order}")
    before, after = (boot / "before.bin").read_bytes(), _battery(boot)
    assert _tables_span(after) == _tables_span(before), "the restart changed the tables"
    assert [records.car_of(e) for e in _table(after)] == cars
    for where, shown in (("after the second game", _marks(wd, after=r.times[1][0])), ("after the restart", _marks(boot))):
        for k in range(6):
            assert shown[k] == want[COUPE if k == coupe[0] else 0], (where, "row", k + 1)


def test_a_cars_record_in_a_reverse_table(rec, record_property):
    """The COUPE's one-lap REVERSE race on Beltway: its record goes into Beltway's reverse table (the only table the race writes)
    with the COUPE, every other entry of that table the F-1."""
    from tests.test_reverse_ranking import _parse_rank
    from vrtools.arcade.cars import records
    from vrtools.arcade.ranking import REVERSE_TABLES, SHORT_ENTRIES
    wd = rec.run("coupe_rev")
    r = _parse_rank(wd / "end.txt", ("reverse",), _battery(wd))
    assert len(r.times) == 1, ("the reverse race did not finish once", r.times)
    t = r.times[0][1]
    table = REVERSE_TABLES[BELTWAY - 3]
    b = _battery(wd)
    rows = [b[table - 0x400000 + 24 * k:table - 0x400000 + 24 * k + 24] for k in range(SHORT_ENTRIES)]
    mine = [k for k, e in enumerate(rows) if _entry_times(e) == (t, t)]
    record_property("race_time_s_rank", (round(t / 32, 2), [k + 1 for k in mine]))
    assert len(mine) == 1, ("the COUPE's time in Beltway's reverse table", mine, [e.hex() for e in rows])
    assert records.car_of(rows[mine[0]]) == COUPE, rows[mine[0]].hex()
    assert all(records.car_of(e) == 0 for k, e in enumerate(rows) if k != mine[0]), "another entry got a car"
    wrote = {x for f, _, a, _, _ in r.writes if f >= r.loads[0] for x, n in _all_tables().items() if x <= a < x + n}
    assert wrote == {table}, ("the race wrote these tables", sorted(map(hex, wrote)))


def test_a_time_over_in_a_car_marks_nothing(rec, record_property):
    """The COUPE's race ended by time over (clock_out.lua; the race not held): the race end's mark (records.emit_mark, which runs
    in the end modes for a car other than the F-1) writes no car byte anywhere: no write at the car byte (+0xe) of any entry of any
    table from the race's load on, every entry of every table the F-1 in the battery RAM after it, and no row of any ranking page
    the attract shows after it ever shows a car's mark (the C lines as the rows are drawn; a reverse table's page has rows 5 and 6
    empty); at least one page, with its first row the F-1's. The race end's record state is recorded (race_end.lua's X lines).
    What the tap showed (the tuned head, 2 Dec; TOVER_AFTER = 600): in every end mode (0x15, 0x16, 0x1b, 0x1c, 0x1d) [0x501168]
    holds this race's own running time at the time over (171 counts, 5.3 s), the record flag [0x5018fc] is 0, and the slot
    [0x501918] still holds the boot's 0x40e6c0, whose +0x10 is not a time of any table: the mark's first test (the flag) already
    sends it out, and the time test could not match either."""
    from tests.test_reverse_ranking import _parse_rank
    from vrtools.arcade.cars import records
    wd = rec.run("coupe_tover")
    r = _parse_rank(wd / "end.txt", ("normal",), _battery(wd))
    assert len(r.loads) == 1, ("one race load", r.loads)
    x = [l.split() for l in open(wd / "end.txt") if l.startswith("X ")]
    ends = [l for l in x if int(l[1]) >= r.loads[0] and records.END_MODES[0] <= int(l[2], 16) <= records.END_MODES[1]]
    record_property("end_modes_mode_flag_slot_entry_time_car", [l[1:] for l in ends][:12])
    assert ends, "the race end's modes were not reached (no X line in them)"
    assert all(int(l[7], 16) == COUPE for l in ends), ("the car index in the end modes", [l[7] for l in ends])
    record_property("results_time", [l.split()[2] for l in open(wd / "end.txt") if l.startswith("T ")])
    car_bytes = {t + 24 * k + records.CAR_BYTE_IN_ENTRY for t, n in _all_tables().items() for k in range(n // 24)}
    hits = [(f, hex(a), hex(d), hex(m)) for f, _, a, d, m in r.writes if f >= r.loads[0] and
            any(a <= c < a + 2 and (m >> 8 * (c - a)) & 0xFF for c in car_bytes)]
    assert hits == [], ("writes at an entry's car byte", hits[:5])
    b = _battery(wd)
    assert all(records.car_of(b[c - records.CAR_BYTE_IN_ENTRY - 0x400000:c - records.CAR_BYTE_IN_ENTRY - 0x400000 + 24]) == 0
               for c in car_bytes), "an entry holds a car"
    pages = [l.split() for l in open(wd / "log.txt") if l.startswith("C ") and int(l.split()[1]) > int(ends[0][1])]
    assert pages, "no ranking page shown after the race"
    f1 = _glyphs(rec.coupe, records.MARKS[0])
    cars = [_glyphs(rec.coupe, records.MARKS[k]) for k in range(1, len(records.MARKS))]
    for p in pages:
        rows = [[[int(w, 16) for w in t.split(",")] for t in row.split("/")] for row in p[3].split("|")]
        assert not any(row in cars for row in rows), ("a page after the time over shows a car's mark", p[1], p[2])
    assert any([[int(w, 16) for w in t.split(",")] for t in p[3].split("|")[0].split("/")] == f1 for p in pages), \
        "no page after the time over shows its first row with the F-1's mark"
    record_property("pages_after", sorted({int(p[2]) for p in pages}))
