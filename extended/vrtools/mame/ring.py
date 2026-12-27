"""Linked play, stage A0: a ring of linked cabinets in MAME (docs/superpowers/plans/2026-12-02-linked-stage-A0-ground.md; the recipe
of docs/spike/2026-11-phase84-linked-play-recon.md, Q1, re-measured on the PS2 Tracks set by docs/spike/2026-12-phase99-linked-play-recon.md).

Product code: Task A5's session tool takes the settings (`read_settings`, `write_settings`) and the ring's arguments (`ring_args`);
the tests run whole rings with `run_ring`.

THE SETTINGS. A cabinet's operator settings are the I/O board's EEPROM, which MAME saves as `nvram/vr/ioboard_eeprom` (SETTINGS_FILE)
under its -nvram_directory: 64 big-endian words, so the file's byte i ^ 1 is the game's settings cell i (0x80 cells, the game's copy
in work RAM). The cells this project writes: LINK ID (LINK_ID_CELL: NO_LINK, MASTER, SLAVE), COURSE SELECT and RACE MODE; the tests also CAR
COLOR (CAR_COLOR_CELL). The game
checks cells 0x0a..0x80 against a 16-bit sum in cells 8 and 9 (little-endian), each byte b folded as
`crc = (crc << 8) ^ T[(crc >> 8) ^ b]` with T the 256 halfwords of the game's own table (`crc_table`, read from the set's boot ROM,
never typed here). `write_settings` refuses a file whose sum is not its own (the game would reset it at boot) and keeps the file as it
was, once, beside it (KEPT), so that the same command can put a player's folder back.

THE RING. MAME's comm board links its instances by TCP: each listens on -comm_localhost:-comm_localport and connects to
-comm_remotehost:-comm_remoteport, so N cabinets form a ring, cabinet k sending to cabinet (k + 1) % N; -comm_framesync locks them
frame by frame (`ring_args`). The game numbers the cabinets itself at the link-up (the master 1, the slaves 2.. in ring order).

THE RUN (`run_ring`). Under `runner.slots(len(instances))`: a cabinet whose settings file is missing gets one from a first headless
boot of its own set (FIRST_BOOT_SECONDS); LINK ID and the instance's settings written; the linked cabinets (LINK ID not NO_LINK) one
ring on the loopback, on consecutive ports in PORTS each proven free by a bind just before the start and reserved in this
process while the ring lives (`free_ports`, `release_ports`: two rings started together never share a port); every instance started with
`runner.mame_command` and the scripts' environment (`runner.script_env`), its output in its work directory (OUT_FILES). With
`prepared` (stage A5, the stage plan docs/superpowers/plans/2026-12-02-linked-stage-A5-session.md, section 5) each instance runs its
folder as `vrtools link` prepared it: nothing written into it, no first boot, no port chosen; its command the folder's own start
file's (`session.start_command`) with the headless arguments added (`_prepared_command`), started in that folder. Only the pids
it started are ever killed: on the timeout, MameError naming the cabinets that had not ended. A ring that loses an instance to
SIGKILL from outside (exit -9, not its own timeout) is run once more whole, every work directory put back as it was before the
first attempt (and every prepared folder's nvram, which MAME writes at its exit), with a MameKilledWarning, as `run_mame` does for one run; a second such loss raises MameError."""
from __future__ import annotations

import os
import random
import shutil
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from vrtools.mame import runner

MAX_CABINETS = 4
NO_LINK, MASTER, SLAVE = 0, 1, 2
LINK_ID_CELL, COURSE_SELECT_CELL, RACE_MODE_CELL = 0x0C, 0x21, 0x23     # in the 0x80-cell settings block ([Nov] Q1)
CAR_COLOR_CELL = 0x22                                                   # GAME ASSIGNMENTS' CAR COLOR, 0..7 (the operator car table's rows)
SETTINGS_FILE = Path("vr") / "ioboard_eeprom"                           # under a cabinet's -nvram_directory
KEPT = "ioboard_eeprom.before-link"                                     # the file as it was, beside it
CELLS = 0x80
SUM_CELLS = (8, 9)                                                      # the check's sum, little-endian
CHECKED = range(0x0A, CELLS)                                            # the cells the sum covers
CRC_TABLE = 0xFD24C0                                                    # the game's table: 256 halfwords in the boot ROM ([Nov] Q1)
FIRST_BOOT_SECONDS = 25
PORTS = (47000, 48000)                                                  # [lo, hi): the ring's consecutive ports are taken here
LOOPBACK = "127.0.0.1"
OUT_FILES = ("mame_stdout.txt", "mame_stderr.txt")


class RingError(Exception):
    pass


def crc_table(rs) -> tuple[int, ...]:
    """The game's own settings check's 256 halfwords, read from that set's boot ROM."""
    from vrtools.arcade.romset import V60_BOOT
    at = CRC_TABLE - V60_BOOT
    return tuple(int.from_bytes(rs.boot[at + 2 * i:at + 2 * i + 2], "little") for i in range(256))


def read_settings(nvram: Path) -> bytearray:
    """The 0x80 cells in the game's order (the file's words swapped); RingError when the file is not a settings file's size."""
    raw = (Path(nvram) / SETTINGS_FILE).read_bytes()
    if len(raw) != CELLS:
        raise RingError(f"{Path(nvram) / SETTINGS_FILE}: {len(raw)} bytes, not the {CELLS} of a settings file")
    return bytearray(raw[i ^ 1] for i in range(CELLS))


def checksum(cells: bytes, table: Sequence[int]) -> int:
    """The game's check of `cells` (the 0x80 cells in the game's order) with its table `table`."""
    crc = 0
    for i in CHECKED:
        crc = ((crc << 8) & 0xFFFF) ^ table[((crc >> 8) ^ cells[i]) & 0xFF]
    return crc & 0xFFFF


def _stored(cells: bytes) -> int:
    return cells[SUM_CELLS[0]] | cells[SUM_CELLS[1]] << 8


def write_settings(nvram: Path, cells: Mapping[int, int], table: Sequence[int], *, keep: bool = True) -> None:
    """The settings `cells` ({cell: value}) written into the settings file under `nvram`, the sum recomputed. RingError, the file
    untouched, unless the file's own sum is `checksum()` of it, or for a cell outside 0..0x7f, one of the sum's or a value that is
    no byte. `keep`: the file as it was copied once to KEPT beside it (an earlier copy stays: it is the player's own)."""
    path = Path(nvram) / SETTINGS_FILE
    now = read_settings(nvram)
    if checksum(now, table) != _stored(now):
        raise RingError(f"{path}: its check does not hold (sum {_stored(now):#06x}, computed {checksum(now, table):#06x}): not "
                        f"written, the game would reset these settings at boot")
    for cell, value in cells.items():
        if not 0 <= cell < CELLS or cell in SUM_CELLS or not 0 <= value <= 0xFF:
            raise RingError(f"{path}: cell {cell:#x} := {value!r} is not a settings cell and byte")
    if keep and not (path.parent / KEPT).exists():
        shutil.copyfile(path, path.parent / KEPT)
    for cell, value in cells.items():
        now[cell] = value
    s = checksum(now, table)
    now[SUM_CELLS[0]], now[SUM_CELLS[1]] = s & 0xFF, s >> 8
    path.write_bytes(bytes(now[i ^ 1] for i in range(CELLS)))


def ring_args(k: int, hosts: Sequence[str], ports: Sequence[int]) -> list[str]:
    """Cabinet k's comm arguments in a ring of len(hosts) cabinets (at most MAX_CABINETS): it listens on hosts[k]:ports[k] and
    sends to the next cabinet, j = (k + 1) % len(hosts); frame sync on. RingError for a ring the game does not take."""
    n = len(hosts)
    if not 1 <= n <= MAX_CABINETS or len(ports) != n or not 0 <= k < n:
        raise RingError(f"cabinet {k} of a ring of {n} hosts and {len(ports)} ports (1..{MAX_CABINETS} cabinets)")
    j = (k + 1) % n
    return ["-comm_localhost", hosts[k], "-comm_localport", str(ports[k]), "-comm_remotehost", hosts[j], "-comm_remoteport",
            str(ports[j]), "-comm_framesync"]


@dataclass(frozen=True)
class Instance:
    """One cabinet of a run: its set, work directory (snapshots, battery RAM, settings, logs), Lua script and environment, LINK ID
    and the other settings cells written before the start."""
    rom_dir: Path
    workdir: Path
    script: Path
    env: Mapping[str, str]
    link_id: int
    settings: Mapping[int, int]


def _table(rom_dir: Path) -> tuple[int, ...]:
    from vrtools.arcade.romset import RomSet
    return crc_table(RomSet.from_zip(Path(rom_dir) / "vr.zip", verify=False))


def _free(port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind((LOOPBACK, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


_HELD: set[int] = set()                          # the ports of this process's live rings (`free_ports` .. `release_ports`)
_HELD_LOCK = threading.Lock()


def free_ports(n: int) -> list[int]:
    """n consecutive ports in PORTS, each free on the loopback now (a bind proves it) and held by no live ring of this process, and
    reserved for the caller until `release_ports` (two rings starting together never take the same port); RingError when no such
    run is found."""
    rng = random.Random(os.getpid() ^ time.monotonic_ns())
    with _HELD_LOCK:
        for _ in range(200):
            base = rng.randrange(PORTS[0], PORTS[1] - n)
            run = range(base, base + n)
            if not _HELD.intersection(run) and all(_free(p) for p in run):
                _HELD.update(run)
                return list(run)
    raise RingError(f"no {n} consecutive free ports in {PORTS[0]}..{PORTS[1] - 1}")


def release_ports(ports) -> None:
    """The ports `free_ports` reserved given back (the ring has ended)."""
    with _HELD_LOCK:
        _HELD.difference_update(ports)


def _popen(cmd: list[str], wd: Path, env: dict[str, str], cwd: Path | None = None):
    wd.mkdir(parents=True, exist_ok=True)
    out, err = (open(wd / name, "w") for name in OUT_FILES)
    try:
        return subprocess.Popen(cmd, cwd=cwd or wd, env=env, stdout=out, stderr=err, restore_signals=False)    # SIGPIPE stays ignored
                                    # (as Python has it): a comm write to a cabinet that has ended returns its error, the instance
                                    # sees the link lost and runs on to its own -str end (stage A2, fix round 1)
    except FileNotFoundError as e:
        raise runner.MameError(f"{cmd[0]!r} was not found: MAME 0.289 must be on the PATH (mame.exe on Windows)") from e
    finally:
        out.close()
        err.close()


def _finish(procs: list, names: list[str], deadline: float) -> list[int]:
    """Every process waited for until `deadline`; at the deadline the ones still running (and only they) killed, MameError naming
    their cabinets."""
    late = []
    for p, name in zip(procs, names):
        try:
            p.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            late.append(name)
    if late:
        for p in procs:
            if p.poll() is None:
                p.kill()
                p.wait()
        raise runner.MameError(f"the ring's cabinets {', '.join(late)} did not end in time and were killed (with the others still "
                               f"running)")
    return [p.returncode for p in procs]


def _first_boots(instances: Sequence[Instance], deadline: float) -> None:
    """A first headless boot of its own set for each cabinet without a settings file (MAME writes the file at its exit)."""
    need = [i for i in instances if not (Path(i.workdir) / "nvram" / SETTINGS_FILE).is_file()]
    procs, names = [], []
    for inst in need:
        wd = Path(inst.workdir)
        boot = wd / "first_boot.lua"
        wd.mkdir(parents=True, exist_ok=True)
        boot.write_text("-- linked play: a first boot that only makes the settings file\n")
        procs.append(_popen(runner.mame_command(inst.rom_dir, FIRST_BOOT_SECONDS, boot, wd), wd, runner.headless_env()))
        names.append(f"{wd.name} (first boot)")
    for inst, rc in zip(need, _finish(procs, names, deadline)):
        if rc != 0 or not (Path(inst.workdir) / "nvram" / SETTINGS_FILE).is_file():
            raise runner.MameError(f"{inst.workdir}: the first boot exited {rc} and made no settings file")


def _prepared_command(folder: Path, seconds: int, script: Path, workdir: Path) -> list[str]:
    """The command of a prepared folder's start file (`session.start_command`, its paths relative to the folder) followed by
    `runner.mame_command`'s headless arguments for `seconds`, `script` and `workdir` less its -rompath and -nvram_directory (the
    folder's own); run in the folder."""
    from vrtools.mame import session
    own = session.start_command(folder)
    rest = runner.mame_command(Path(folder), seconds, script, workdir)[2:]          # after the program and "vr"
    headless, i = [], 0
    while i < len(rest):
        if rest[i] in ("-rompath", "-nvram_directory"):
            i += 2
            continue
        headless.append(rest[i])
        i += 1
    return own + headless


def run_ring(instances: Sequence[Instance], seconds: int, *, timeout: float,
             prepared: Sequence[Path] | None = None) -> list[subprocess.CompletedProcess]:
    """Every instance run for `seconds` emulated seconds at once (the module docstring); a CompletedProcess each, in order (its
    output from OUT_FILES). `timeout`: wall-clock seconds for the whole run, the first boots included. `prepared`: instance k runs
    the folder prepared[k] as `vrtools link` prepared it (the module docstring); its settings file must be there."""
    import signal
    import warnings
    instances = list(instances)
    if prepared is not None:
        prepared = [Path(f) for f in prepared]
        if len(prepared) != len(instances):
            raise RingError(f"{len(prepared)} prepared folders for {len(instances)} instances")
        missing = [str(f) for f in prepared if not (f / "nvram" / SETTINGS_FILE).is_file()]
        if missing:
            raise RingError(f"prepared folders without a settings file: {', '.join(missing)}")
    linked = [k for k, i in enumerate(instances) if prepared is not None or i.link_id != NO_LINK]
    if not instances or len(linked) > MAX_CABINETS:
        raise RingError(f"{len(instances)} instances, {len(linked)} of them linked (at most {MAX_CABINETS})")
    killed = getattr(signal, "SIGKILL", None)
    names = [Path(i.workdir).name for i in instances]
    with runner.slots(len(instances)):
        deadline = time.monotonic() + timeout
        if prepared is None:
            _first_boots(instances, deadline)
            for inst in instances:
                write_settings(Path(inst.workdir) / "nvram", {LINK_ID_CELL: inst.link_id, **inst.settings}, _table(inst.rom_dir))
        copies, nvram_copies = [], []
        try:
            for inst in instances:
                wd = Path(inst.workdir)
                runner._sweep_once(wd.parent)
                copy = wd.parent / f".{wd.name}.snap-{os.getpid()}-{next(runner._SNAP_SEQ)}"
                shutil.copytree(wd, copy, symlinks=True)
                copies.append(copy)
            for inst, folder in zip(instances, prepared or []):        # a prepared folder's nvram, which MAME writes at its exit
                wd = Path(inst.workdir)
                copy = wd.parent / f".{wd.name}.nvram.snap-{os.getpid()}-{next(runner._SNAP_SEQ)}"
                shutil.copytree(folder / "nvram", copy, symlinks=True)
                nvram_copies.append((folder / "nvram", copy))
            for attempt in (1, 2):
                ports = free_ports(len(linked)) if prepared is None else []
                hosts = [LOOPBACK] * len(linked)
                procs = []
                try:
                    try:
                        for k, inst in enumerate(instances):
                            if prepared is None:
                                extra = ring_args(linked.index(k), hosts, ports) if k in linked else []
                                cmd, cwd = runner.mame_command(inst.rom_dir, seconds, inst.script, inst.workdir, extra), None
                            else:
                                cmd, cwd = _prepared_command(prepared[k], seconds, inst.script, inst.workdir), prepared[k]
                            procs.append(_popen(cmd, Path(inst.workdir), runner.script_env(dict(inst.env)), cwd))
                    except BaseException:
                        for p in procs:
                            if p.poll() is None:
                                p.kill()
                                p.wait()
                        raise
                    codes = _finish(procs, names, deadline)
                finally:
                    release_ports(ports)
                lost = [n for n, c in zip(names, codes) if killed is not None and c == -killed]
                if lost and attempt == 1:
                    warnings.warn(f"the ring's cabinets {', '.join(lost)} were killed (SIGKILL) from outside the runner; the whole "
                                  f"ring is run once more from its work directories as they were", runner.MameKilledWarning,
                                  stacklevel=2)
                    for inst, copy in zip(instances, copies):
                        wd = Path(inst.workdir)
                        shutil.rmtree(wd)
                        shutil.copytree(copy, wd, symlinks=True)
                    for nvram, copy in nvram_copies:
                        shutil.rmtree(nvram)
                        shutil.copytree(copy, nvram, symlinks=True)
                    continue
                if lost:
                    raise runner.MameError(f"the ring's cabinets {', '.join(lost)} were killed (SIGKILL) from outside the runner "
                                           f"twice")
                break
        finally:
            for copy in copies + [c for _, c in nvram_copies]:
                shutil.rmtree(copy, ignore_errors=True)
    out = []
    for inst, p, code in zip(instances, procs, codes):
        wd = Path(inst.workdir)
        text = [(wd / name).read_text(errors="replace") if (wd / name).is_file() else "" for name in OUT_FILES]
        out.append(subprocess.CompletedProcess(p.args, code, *text))
    return out
