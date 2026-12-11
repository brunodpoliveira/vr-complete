"""Linked play, stage A0: the linked harness. Two to four headless cabinets of one built set (or a cabinet on another set) run at once
in a loopback ring (vrtools/mame/ring.py), each driven by vrtools/mame/lua/link_cab.lua beside autoplay.lua (VR_LINK_DRIVER=1), and
what each raced read back from the game's own cells (docs/superpowers/plans/2026-12-02-linked-stage-A0-ground.md).

Frames count from the link-up (share byte 0 first reads 1): instances started together still link at different frames of their
own. Outcomes are asserted, never byte-exact RAM (the master's car differs in float low bits run to run, [Nov] Q1). Every cabinet
gets the frame, stale-list, race and collision logs under the names tests/test_pack_rate.py's runs use (frames.txt,
stale_list.txt, race.txt, c.txt) and the driver's own (link.txt). Every `run_group` checks the fourth anti-goal: a linked cabinet's
own vote byte (frame +0x10a) never reads above 2, from its link-up on (before it the network check's RAM test owns the share)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

from vrtools.mame import ring
from vrtools.mame.framerate import FrameSample

ARCADE_LAPS, GRANDPRIX_LAPS = 4, 20                  # D6.6, D6.8
SCREENS = ("course", "direction", "weather", "car")
MOMENTS = ("settled", "load", "green", "end")        # the result's first frame; the load's last pass; the race's first logic frame; the race's end
END_MARGIN = 120                                     # frames before the group's first exit left out of a cabinet's window ([Dec] Q3)
VOTE, VOTE_MAX = 0x10A, 2                            # the own frame's vote byte and its largest value an unpatched tally takes
REGION = (0xB8, 0x143)                               # the frame bytes link_cab.lua logs (B lines), passed as VR_LINK_REGION
DIR_CHOOSING, DIR_ARMED_ON = 1, 1                    # dirscreen.DIR_PHASE choosing, dirscreen.DIR_ARMED armed: dirscreen.py names no
                                                     # constant for them (its docstring: "DIR_PHASE (0 no direction screen, 1 choosing,
                                                     # 2 locked)", "DIR_ARMED (1 once the wheel has been at or left of the threshold)")
LOOKAHEAD = 6                                        # the autopilot's (tests/test_pack_rate.COURSES' for Island and Mountain)
ALONE_LOAD_PASSES = 1
"""A one-cabinet run (ring.NO_LINK): the one stale pass excused is the pass right after the course load's own, if stale. It is
a re-implementation of tests/test_frame_rate._stale's excuse, not a call to it: like `_stale` it excuses
the one pass right after the course load, if stale; unlike it, the load is anchored on link_cab.lua's `load` moment (the last
frame end with the next mode at 0x11), not on `Run.load` (the race clock first above 0), and the course load's own pass is
taken as the first pass at or after it without checking that it is a long one (FRAME_US or more). Were it not the long pass,
the long pass would fall inside the window and `frame_problems` would report it (its time over the deadline): the difference
fails loudly, never silently."""
LINKED_LOAD_PASSES = 2
"""A linked cabinet: at most one stale pass among the first LINKED_LOAD_PASSES passes after the course load's own (long) pass is
excused, and only before the green (the session lead's ruling, A0; findings section 10). Measured with this harness: on the
original arcade set 24 linked cabinets (4 pairs, 4 fours), 21 repeated a picture on the first pass after the load and 3 on the
second (cabinet 0 each time); on the --no-link set 26 linked cabinets (5 pairs, 4 fours), 13 on the first and 13 on the second;
every cabinet exactly one stale pass, about 128 passes before the green, nothing else to the race's end (and the original set's lone
cabinet repeats on the second pass too). This is the arcade's own linked load; the share of second-pass repeats is higher on this
tree's set (13 of 26 against 3 of 24): noticed, not hidden. A second stale pass among the two, one from the third pass on, and one
at or after the green are reported."""


@dataclass(frozen=True)
class Cab:
    entry: int | None = None       # COURSE SELECT's pick (a menu entry); None: the cabinet never coins
    direction: int = 0             # 0 NORMAL, 1 REVERSE
    weather: int = 0               # 0 DRY, 1 RAIN
    car: int = 0                   # an index of cars.screen.NAMES
    wheel: int | None = None       # a raw paddle value for the pick instead of `entry`'s (a cabinet running the arcade's own set);
                                   # the cabinet coins when `entry` or `wheel` is given: only Cab() with neither stays in the attract
    coin: int = 700                # frames after the link-up
    press: tuple[bool, bool, bool, bool] = (True, True, True, True)     # per SCREENS: the gas on the pick; False: the cursor left on it
    link_id: int | None = None     # None: MASTER for cabinet 0, SLAVE for the others; ring.NO_LINK: a one-cabinet game
    rom_dir: Path | None = None    # a built set other than the group's
    settings: Mapping[int, int] = field(default_factory=dict)
    watch: tuple[tuple[int, int], ...] = ()         # (address, bytes) read at each of MOMENTS
    again: "Cab | None" = None     # a second game in the session, its coin counted from the attract's first load
    quit_at: tuple[str, int] | None = None          # (an event of frame_of, frames after it): this MAME exits there
    env: Mapping[str, str] = field(default_factory=dict)
    extra_lua: tuple[Path, ...] = ()
    writes: tuple[tuple[int, int], ...] = ()        # (address, bytes): every write logged from the boot (W lines, `writes_of`)


@dataclass(frozen=True)
class Drive:                       # the race, once loaded
    one_lap: bool = False          # race_end.lua's one-lap finish
    hold_clock: bool = True
    winner: int | None = None      # with one_lap: only this cabinet's autopilot steers ([Dec] Q6, q6_end3_n2)
    lines: Sequence[int | str | Mapping] | None = None
    """Per cabinet, its autopilot's road line (tests/test_pack_rate.COURSES' second field), taken as given; None (stage A1, the
    session lead's ruling on finding A1-F1): cabinet k drives the (k mod n)-th of the n distinct road lines of the entry loaded
    (`cabinet_line`; reversed in REVERSE, as every line here), so that the players do not collide by sitting on one line (until A1
    every cabinet drove line 0); a mapping {menu entry: (x, z) points} (linked car colours, the final review's fix wave: a pit
    path): those points on those entries, cabinet k's `cabinet_line` on the others."""


@dataclass(frozen=True)
class Raced:
    entry: int
    template: int
    direction: int
    weather: int
    car: int
    laps: int                      # the game's own cells at "load"


class CabRun:
    """One cabinet's run (`run_group`), or its second game (`second`, the same work directory)."""

    def __init__(self, wd: Path, link_id: int, link_frame: int | None, raced: Raced | None, second: "CabRun | None", exit: int,
                 frames: list[FrameSample], stale: list[int], events: dict[str, int], watched: dict, writes: list[int],
                 record: tuple[int, ...] | None, after_load: tuple[int, ...] = ()):
        self.wd, self.link_id, self.link_frame, self.raced, self.second, self.exit = wd, link_id, link_frame, raced, second, exit
        # the race's passes as a one-cabinet race of this project counts them (`_window`: test_frame_rate.Run's stretch, `_stale`)
        self.frames, self._window_stale, self._after_load = frames, list(stale), tuple(after_load)
        self._events, self._watched, self._writes, self._record = events, watched, writes, record

    @property
    def stale(self) -> list[int]:
        """The window's stale passes less the one the load excuses: a one-cabinet run (ring.NO_LINK) the pass right after the course
        load's own, if stale (ALONE_LOAD_PASSES: a re-implementation of test_frame_rate._stale's excuse with another anchor, its
        docstring); a linked cabinet at most one among the first LINKED_LOAD_PASSES passes after it, before the green."""
        alone = self.link_id == ring.NO_LINK
        first = self._after_load[:ALONE_LOAD_PASSES if alone else LINKED_LOAD_PASSES]
        green = self._events.get("green")
        excusable = [f for f in self._window_stale if f in first and (alone or (green is not None and f < green))]
        return [f for f in self._window_stale if f not in excusable[:1]]

    def __repr__(self) -> str:
        return f"CabRun({self.wd.name}, link {self.link_frame}, raced {self.raced}, exit {self.exit})"

    def frame_of(self, event: str) -> int:
        """The frame of "coin", "lock:<screen>", each of MOMENTS (and "link", "start", "attract", "quit"); AssertionError when it
        did not happen."""
        assert event in self._events, (self.wd.name, event, "did not happen; seen:", sorted(self._events))
        return self._events[event]

    def cell(self, moment: str, address: int, size: int = 1) -> int:
        """The `size` bytes at `address` at `moment` (a range of Cab.watch), little-endian."""
        for (m, a), raw in self._watched.items():
            if m == moment and a <= address and address + size <= a + len(raw):
                return int.from_bytes(raw[address - a:address - a + size], "little")
        raise AssertionError((self.wd.name, moment, hex(address), size, "not watched at that moment (Cab.watch)"))

    def table_writes(self) -> list[int]:
        """Addresses written inside any of ranking.py's tables from the load on."""
        return list(self._writes)

    def time_record(self) -> tuple[int, ...]:
        """The 24 words the time record pointer names at "green"."""
        assert self._record is not None, (self.wd.name, "no green")
        return self._record


def writes_of(run: CabRun) -> list[tuple[int, int, int, int, int]]:
    """(frame, pc, address, data, mask) of each write Cab.writes logged (link_cab.lua's W lines), in order."""
    return [tuple(int(v, 10 if i == 0 else 16) for i, v in enumerate(p[1:6]))
            for p in (line.split() for line in open(run.wd / "link.txt")) if len(p) == 6 and p[0] == "W"]


def cabinet_line(k: int, lines) -> int:
    """The slot of `lines` (an entry's road line table, `course.road_lines`) cabinet k drives when Drive.lines is None: the
    (k mod n)-th of its n distinct lines, each taken at the slot of its first occurrence in table order (a table repeats lines in its
    slots)."""
    firsts, seen = [], []
    for slot, pts in enumerate(lines):
        key = tuple((p.x, p.z) for p in pts)
        if key not in seen:
            seen.append(key)
            firsts.append(slot)
    return firsts[k % len(firsts)]


def _lines_of(rs, menu: int, line, wd: Path, k: int = 0) -> dict[tuple[int, int], Path]:
    """The autopilot's line file of each entry of the wheel, both ways (tests/test_pack_rate.rain_run's lines): road line `line`
    (an index or "right"), or with `line` None cabinet k's (`cabinet_line`); `line` a mapping {entry: (x, z) points}: those points
    on its entries, cabinet k's line on the others."""
    from tests.test_pack_rate import _moved_right
    from vrtools.arcade.course import course_entry_at, road_lines
    from vrtools.arcade.directory import decode_directory
    from vrtools.convert.reverse import reverse_points
    from vrtools.mame.runner import write_centreline
    d = decode_directory(rs)
    paths = dict(line) if isinstance(line, Mapping) else {}
    line = None if paths else line
    out = {}
    for e in range(menu):
        pts = road_lines(rs, course_entry_at(rs, d[e].bank, window_base=d[e].header_base))
        slot = cabinet_line(k, pts) if line is None else 0 if line == "right" else line
        xz = [(float(x), float(z)) for x, z in paths[e]] if e in paths else [(p.x, p.z) for p in pts[slot]]
        if line == "right":
            xz = _moved_right(xz)
        out[(e, 0)] = write_centreline(wd / f"line_{e}_0.csv", xz)
        out[(e, 1)] = write_centreline(wd / f"line_{e}_1.csv", reverse_points(xz))
    return out


def _env(cab: Cab, k: int, wd: Path, lines: dict, drive: Drive, alone: bool) -> dict[str, str]:
    """Cabinet k's environment: autoplay with the switch, the driver and its cells, the loggers, the race's drive."""
    from vrtools.arcade import directory, race, ranking
    from vrtools.arcade.cars import field as cars_field, layout as cars_layout, screen as cars_screen
    from vrtools.arcade.course import DIRECTION_RAM
    from vrtools.arcade.pack import PS2
    from vrtools.arcade.select import wheel_for
    from vrtools.arcade.weather import WEATHER_BYTE, screen as weather_screen
    from vrtools.mame.runner import LUA_DIR

    def pick(c: Cab) -> tuple[str, str]:
        return ("-" if c.entry is None else str(c.entry),
                str(c.wheel if c.wheel is not None else wheel_for(c.entry, PS2.menu) if c.entry is not None else 128))
    lua = [LUA_DIR / "link_cab.lua"] + ([LUA_DIR / "race_end.lua"] if drive.one_lap else []) + list(cab.extra_lua)
    tables = [(t, t + ranking.TABLE_BYTES) for t in ranking.ORIG_TABLES + ranking.NEW_TABLES]
    tables += [(t, t + ranking.SHORT_ENTRIES * 24) for t in ranking.REVERSE_TABLES]
    env = {"VR_LINK_DRIVER": "1", "VR_EXTRA_LUA": ";".join(str(p) for p in lua), "VR_LINK_LOG": str(wd / "link.txt"),
           "VR_LINK_ADDR": ",".join(f"{n}={a:x}" for n, a in (
               ("menu", directory.MENU_INDEX), ("data", directory.DATA_INDEX), ("dir", DIRECTION_RAM), ("weather", WEATHER_BYTE),
               ("car", cars_layout.CAR_BYTE), ("laps", race.LAP_COUNT), ("cs", cars_screen.CS_STATE),
               ("timeptr", cars_field.TIME_POINTER))),
           "VR_LINK_VALUES": ",".join(f"{n}={v:x}" for n, v in (
               ("dchoose", DIR_CHOOSING), ("dlocked", weather_screen.DIRECTION_LOCKED), ("armed", DIR_ARMED_ON),
               ("wopen", weather_screen.OPEN), ("wlocked", weather_screen.LOCKED), ("cars", cars_screen.CARS_PHASE),
               ("csopen", cars_screen.OPEN), ("cslocked", cars_screen.LOCKED), ("csdrawn", cars_screen.DRAWN))),
           "VR_LINK_DIRECTION": str(cab.direction), "VR_LINK_WEATHER": str(cab.weather), "VR_LINK_CAR": str(cab.car),
           "VR_LINK_PRESS": "".join("1" if p else "0" for p in cab.press),
           "VR_LINK_LINES": ";".join(f"{e}:{dr}={p}" for (e, dr), p in sorted(lines.items())),
           "VR_LINK_TABLES": ",".join(f"{lo:x}-{hi - 1:x}" for lo, hi in tables), "VR_LINK_REGION": f"{REGION[0]:x}-{REGION[1]:x}",
           "VR_SNAPS": "", "VR_COLLISION_LOG": str(wd / "c.txt"), "VR_FRAME_LOG": str(wd / "frames.txt"),
           "VR_STALE_LOG": str(wd / "stale_list.txt"), "VR_RACE_LOG": str(wd / "race.txt"), "VR_RACE_LOG_FROM": "0",
           "VR_AUTOPILOT": str(lines[(0, 0)]), "VR_AUTOPILOT_LOOKAHEAD": str(LOOKAHEAD)}
    if cab.entry is not None or cab.wheel is not None:                # the cabinet coins (Cab() alone stays in the attract)
        entry, wheel = pick(cab)
        env.update({"VR_LINK_COIN": str(cab.coin), "VR_LINK_WHEEL": wheel})
        if cab.wheel is None:
            env["VR_LINK_ENTRY"] = entry
    if alone:
        env["VR_LINK_ALONE"] = "1"
    if cab.again is not None:
        a = cab.again
        if a.again is not None or (a.entry is None and a.wheel is None):
            raise ValueError("Cab.again: one second game, with a pick (an entry or a wheel)")
        entry, wheel = pick(a)
        env["VR_LINK_AGAIN"] = (f"{a.coin}:{entry if a.wheel is None else '-'}:{wheel}:{a.direction}:{a.weather}:{a.car}:"
                                + "".join("1" if p else "0" for p in a.press))
    if cab.quit_at is not None:
        env["VR_LINK_QUIT"] = f"{cab.quit_at[0]}:{cab.quit_at[1]}"
    if cab.watch:
        env["VR_LINK_WATCH"] = ",".join(f"{a:x}:{n}" for a, n in cab.watch)
    if cab.writes:
        env["VR_LINK_WRITES"] = ",".join(f"{a:x}-{a + n - 1:x}" for a, n in cab.writes)
    if drive.hold_clock:
        env["VR_HOLD_CLOCK"] = "1"
    if drive.one_lap:
        env.update({"VR_END_LOG": str(wd / "end.txt"), "VR_DIRECTION_RAM": f"{DIRECTION_RAM:x}"})
    if drive.winner is not None and drive.winner != k:
        env["VR_AUTOPILOT_GAIN"] = "0"
    env.update(cab.env)
    return env


def _parse(wd: Path, link_id: int, exit: int, game: int = 1) -> CabRun | None:
    """A cabinet's run from its logs (game 2: its second game, None when it never coined)."""
    events, watched, writes, raced, record, link_frame, last, lost = {}, {}, [], None, None, None, 0, None
    for line in open(wd / "link.txt"):
        p = line.split()
        if not p:
            continue
        if p[0] == "F" and len(p) >= 8:
            last = int(p[1])
            if link_frame is not None and lost is None and int(p[7][:2], 16) != 1:
                lost = last                                         # the link lost: the group's first exit as this cabinet saw it
        elif p[0] == "E" and len(p) == 4:
            if p[3] == "link":
                link_frame = int(p[1])
            elif int(p[2]) == game:
                events.setdefault(p[3], int(p[1]))
        elif p[0] == "R" and len(p) == 9 and int(p[2]) == game:
            raced = Raced(*(int(v) for v in p[3:9]))
        elif p[0] == "G" and len(p) == 4 and int(p[2]) == game:
            record = tuple(int(w, 16) for w in p[3].split(","))
        elif p[0] == "X" and len(p) == 6 and int(p[2]) == game:
            watched[(p[3], int(p[4], 16))] = bytes.fromhex(p[5])
        elif p[0] == "T" and len(p) == 7 and int(p[2]) == game:
            writes.append(int(p[4], 16))
    if game == 2 and "coin" not in events:
        return None
    if link_frame is not None:
        events["link"] = link_frame
    frames, stale, after = [], [], ()
    if "load" in events and (wd / "frames.txt").exists():
        end = (lost if lost is not None else last) - END_MARGIN
        if "end" in events:
            end = min(end, events["end"])
        frames, stale, after = _window(wd, events["load"], end)
    second = _parse(wd, link_id, exit, 2) if game == 1 else None
    return CabRun(wd, link_id, link_frame, raced, second, exit, frames, stale, events, watched, writes, record, after)


def _window(wd: Path, load: int, end: int) -> tuple[list[FrameSample], list[int], tuple[int, ...]]:
    """(the passes, every stale one, the frames of the first LINKED_LOAD_PASSES passes after the course load's own) of a race whose
    course load is the game's `load` moment, held to the one-cabinet rule of this project's rate tests (tests/test_frame_rate.py:
    `Run.start` and `Run.stretch`, and `_stale`, which the cars' frame tests use too), the load's excuse applied by `CabRun.stale`:

    - the first pass in the window is "the pass after the course load's own" (`Run.start`): the course load's own pass is the
      first pass at or after `load` (the long pass, 47-57 ms), and the window starts on the frame after it, so the pass right after
      the load is IN the window (its time, need, budget, overrun and skips counted);
    - a stale pass is excused only after the course load (the attract's and the boot's loads are not the race's): on a one-cabinet
      run the pass right after the course load's own, if stale (ALONE_LOAD_PASSES: `_stale`'s excuse re-implemented, anchored on
      link_cab's `load` and not checking the pass is a long one, its docstring); on a linked
      cabinet at most one of the first two passes after it, before the green (LINKED_LOAD_PASSES, the arcade's own linked load).
      Any other stale pass in the window is reported;
    - the window ends (exclusive, as `Run.stretch`) at the EARLIER of the race's end (the `end` moment: the first frame end after
      the green outside modes 0x11..0x14) and END_MARGIN frames before the group's first exit as this cabinet saw it (its link
      status leaving 1, else its own last frame): `-str` ends the instances at slightly different moments and the cabinets left
      lose the link ([Dec] Q3); a race's end comes first in a one-lap run, the margin in a run cut by its time limit. The results,
      the attract and a next game are no race's passes (`Run.stretch` ends at the race's end as well)."""
    from vrtools.mame.framerate import parse_frame_log
    from vrtools.mame.runner import parse_stale_log
    every = parse_frame_log(wd / "frames.txt")
    own = next((f for f in every if f.frame >= load), None)            # the course load's own pass
    if own is None:
        return [], [], ()
    start = own.frame + 1                                               # test_frame_rate.Run.start: the pass after it
    after = tuple(f.frame for f in every if f.frame > own.frame)[:LINKED_LOAD_PASSES]
    stale = [f for f in parse_stale_log(wd / "stale_list.txt") if start <= f < end]
    return [f for f in every if start <= f.frame < end], stale, after


def _votes_above(wd: Path, link_frame: int | None) -> list[tuple[int, int]]:
    """(frame, value) of each logged value of the own frame's vote byte above VOTE_MAX from the link-up on (B lines: a change log)."""
    at = 2 * (VOTE - REGION[0])
    out = []
    for line in open(wd / "link.txt"):
        p = line.split()
        if len(p) == 4 and p[0] == "B" and p[2] == "own" and link_frame is not None and int(p[1]) >= link_frame:
            v = int(p[3][at:at + 2], 16)
            if v > VOTE_MAX:
                out.append((int(p[1]), v))
    return out


def run_group(set_dir: Path, wd: Path, cabs: Sequence[Cab], seconds: int, *, drive: Drive | None = None,
              prepared: Sequence[Path] | None = None) -> list[CabRun]:
    """The group `cabs` run together for `seconds` emulated seconds on `set_dir` (a cabinet's own `rom_dir` if it has one), each in
    `wd`/i<k>; the runs in cabinet order. AssertionError when a cabinet's MAME exits other than 0 without a `quit_at`, or when a
    linked cabinet's own vote byte ever reads above 2 (the fourth anti-goal). `prepared` (stage A5): cabinet k runs the folder
    prepared[k] as `vrtools link` prepared it (vrtools/mame/session.py): its own set copy, its own settings file (its link id read
    from there), its start file's command from that folder, with the headless arguments and this driver added (`ring.run_ring`'s
    `prepared`); the lines are still `set_dir`'s. A Cab with its own `rom_dir`, `link_id` or `settings` is refused with it."""
    from vrtools.arcade.pack import PS2
    from vrtools.arcade.romset import RomSet
    from vrtools.mame.runner import LUA_DIR
    drive = Drive() if drive is None else drive
    if not 1 <= len(cabs) <= ring.MAX_CABINETS:
        raise ValueError(f"{len(cabs)} cabinets (1..{ring.MAX_CABINETS})")
    if drive.lines is not None and len(drive.lines) != len(cabs):
        raise ValueError("Drive.lines: one line per cabinet")
    if prepared is not None:
        if len(prepared) != len(cabs):
            raise ValueError("prepared: one folder per cabinet")
        if any(c.rom_dir is not None or c.link_id is not None or c.settings for c in cabs):
            raise ValueError("prepared: a prepared folder runs as it is (no Cab.rom_dir, link_id or settings)")
    wd = Path(wd)
    rs = RomSet.from_zip(Path(set_dir) / "vr.zip", verify=False)     # the lines are the group's set's (a cabinet on the arcade's
    instances = []                                                   # own set races its originals, the same roads)
    for k, cab in enumerate(cabs):
        cwd = wd / f"i{k}"
        cwd.mkdir(parents=True, exist_ok=True)
        rom_dir = Path(cab.rom_dir or set_dir) if prepared is None else Path(prepared[k])
        lines = _lines_of(rs, PS2.menu, None if drive.lines is None else drive.lines[k], cwd, k)
        if prepared is not None:
            link_id = ring.read_settings(rom_dir / "nvram")[ring.LINK_ID_CELL]
        else:
            link_id = cab.link_id if cab.link_id is not None else (ring.MASTER if k == 0 else ring.SLAVE)
        env = _env(cab, k, cwd, lines, drive, link_id == ring.NO_LINK)
        instances.append(ring.Instance(rom_dir, cwd, LUA_DIR / "autoplay.lua", env, link_id, dict(cab.settings)))
    procs = ring.run_ring(instances, seconds, timeout=600 + 4 * seconds, prepared=prepared)
    runs = []
    for k, (cab, inst, proc) in enumerate(zip(cabs, instances, procs)):
        if proc.returncode != 0 and cab.quit_at is None:
            raise AssertionError(f"cabinet {k} ({inst.workdir}): MAME exited {proc.returncode}: {proc.stdout[-500:]}\n"
                                 f"{proc.stderr[-1500:]}")
        run = _parse(Path(inst.workdir), inst.link_id, proc.returncode)
        run.rom_dir = Path(inst.rom_dir)                             # the set this cabinet ran (stage A1: tests/link_votes.check_vote)
        if inst.link_id != ring.NO_LINK:
            above = _votes_above(Path(inst.workdir), run.link_frame)
            assert above == [], (f"cabinet {k}: its own vote byte (frame +{VOTE:#x}) read above {VOTE_MAX} (frame, value)", above[:5])
        runs.append(run)
    return runs


def same_race(runs: Sequence[CabRun]) -> Raced:
    """The race every linked cabinet of `runs` raced; AssertionError unless every linked cabinet linked and raced and their Raced are
    equal."""
    mine = [r for r in runs if r.link_id != ring.NO_LINK]
    assert mine, "no linked cabinet"
    assert all(r.link_frame is not None for r in mine), ("a linked cabinet never linked", mine)
    assert all(r.raced is not None for r in mine), ("a linked cabinet never raced", mine)
    assert len({r.raced for r in mine}) == 1, ("the linked cabinets raced different things", [r.raced for r in mine])
    return mine[0].raced


def frame_problems(run: CabRun, *, rain: bool) -> list[str]:
    """One message for each breach of the design's limits (section 4) in `run`'s measured window, on a cabinet running a build of
    this tree (the 10 200 room on the racing line is Task A4's). The window is `_window`'s, the one-cabinet rule: from the pass
    right after the course load's own long pass (included) to the earlier of the race's end and 120 frames before the group's first
    exit (excluded); the stale pass excused (`CabRun.stale`): one cabinet, the pass right after the course load's own, if stale;
    a linked cabinet, at most one of the first two passes after it, before the green (LINKED_LOAD_PASSES). An empty window is a problem
    (nothing measured passes nothing)."""
    from tests.test_pack_rate import MARGIN_FLOOR
    from vrtools.arcade.budget import FRAME_BUDGET
    from vrtools.mame.framerate import DEADLINE_MS, RAIN_BUSY_MAX_MS
    if not run.frames:
        return [f"{run.wd.name}: no frame measured (raced {run.raced})"]
    out = []
    if run.stale != []:
        out.append(f"stale display lists at {run.stale[:5]} ({len(run.stale)})")
    first = run.frames[0].overrun
    for f in run.frames:
        if f.overrun != first:
            out.append(f"frame {f.frame}: the overrun counter moved ({first} -> {f.overrun})")
        if f.skipped != 0 or f.budget != FRAME_BUDGET:
            out.append(f"frame {f.frame}: {f.skipped} lists skipped, budget {f.budget}")
        if f.need > FRAME_BUDGET - MARGIN_FLOOR:
            out.append(f"frame {f.frame}: need {f.need} over {FRAME_BUDGET - MARGIN_FLOOR}")
        if f.busy_us >= DEADLINE_MS * 1000:
            out.append(f"frame {f.frame}: the logic pass {f.busy_us} us, not under {DEADLINE_MS} ms")
        if rain and f.busy_us > RAIN_BUSY_MAX_MS * 1000:
            out.append(f"frame {f.frame}: the logic pass {f.busy_us} us over the storm's cap {RAIN_BUSY_MAX_MS} ms")
    return out


_CACHE: dict = {}


def cached(key, make):
    """A run shared by a session's tests: `make()` once for `key` (tests/session_cache.py's behaviour: a failure is kept)."""
    from tests.session_cache import cached as _cached
    return _cached(_CACHE, key, make)
