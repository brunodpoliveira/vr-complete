"""Linked play, stage A5: `vrtools link`, a session of two to four cabinets, each MAME on its own computer (design D3 goal 7, D6.9;
the stage plan docs/superpowers/plans/2026-12-02-linked-stage-A5-session.md).

Given ONE built set and each cabinet's address, `prepare` makes a folder a cabinet: the link role written into its I/O board settings
(the first cabinet MASTER, the others SLAVE; `ring.write_settings`, the earlier settings file kept once beside it), its car colour
when this run makes its settings file (DEFAULT_COLOURS: red, blue, green, yellow; a file that existed keeps its own) and a start file
for the system that cabinet runs on, holding its MAME command with paths relative to the folder (`command`, `start_file`). A
cabinet's folder is the player's own set folder when one is given (its best times stay: only the link role is written), or a copy
of the set under `out/cabinet<n>` (it takes the set's settings file as a one-cabinet one, LINK ID NO LINK, so its kept earlier
file is NO LINK even when the set's folder is itself linked). Each prepared folder is copied to its computer and started with its
file; no Python is needed there. `unlink` writes LINK ID "NO LINK" back for one-cabinet play.

THE COMMAND. `mame vr -rompath . -nvram_directory nvram` (the build's own `run:` line, made relative to the folder), then the ring's
arguments (`ring.ring_args`): cabinet k listens on its own address and port and sends to cabinet (k + 1) % n, frame sync on. The
port defaults to MAME's own (DEFAULT_PORT: MAME 0.289's -comm_localport and -comm_remoteport both default to it), so each cabinet on
its own computer listens on it; the start file writes it anyway.

THE START FILES (START_FILES). Windows: CRLF line ends, `cd /d "%~dp0"` (the file's own drive and folder), the command on line
BAT_MAME_LINE (words with a space or a special character double-quoted, `%` doubled, a word outside ASCII refused: cmd reads a .bat
in the computer's own code page), then, when MAME did not start or ended with an error, a message naming that line and a pause, so
both stay on screen. macOS (`.command`, which Finder opens in Terminal) and Linux: `#!/bin/sh`,
LF line ends, `cd "$(dirname "$0")"`, `trap '' PIPE`, `exec` the command; written executable. The trap (ruling A5-R1) hands MAME
SIGPIPE ignored, as the tests' harness runs every cabinet measured: when the next cabinet has gone, MAME's write returns an error,
the link is lost and the cabinet can race on alone, instead of MAME being killed by the signal (the Dec recon, Q7; what a quit
was measured to do: the gates findings, section 9). Preparing a folder again for another system removes the other start files
(START_FILES' names are the tool's own), so a folder holds one.

A FOLDER MAME HAS NEVER RUN has no settings file. A file made without MAME is reset by the game at its boot (the stage plan, section
1: it checks more than the sum, and typing the game's defaults is not allowed), so such a folder gets the settings file of one
headless first boot of the set, made in a temporary folder with the MAME on this machine's PATH; nothing else of that boot is kept.

Every check is made before anything is written: one folder named twice (compared resolved), a folder that holds no set, or another build than the given set (its group would
race the arcade's own linked game: the public repository's issue 5), or a settings file whose sum the set's own table does not give,
is refused with SessionError and nothing changed. An OSError while writing (a full disk, no permission) is a SessionError too:
every copy this run made is removed; a player's own folder, or one prepared before, keeps what was written before the error
(the message names those cabinets, and the one the error stopped in as maybe half prepared), and the same command run again
finishes it."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from vrtools.mame import ring

DEFAULT_PORT = 15112                     # MAME 0.289's own default for -comm_localport and -comm_remoteport (src/emu/emuopts.cpp)
SYSTEMS = ("windows", "macos", "linux")
DEFAULT_COLOURS = (0, 1, 3, 2)      # CAR COLOR by cabinet 1..4: red, blue, green, yellow (the operator car table's rows)
COLOUR_NAMES = ("red", "blue", "yellow", "green", "black", "pink", "light blue", "orange")   # CAR COLOR 0..7, the game's order
START_FILES = {"windows": "start-linked.bat", "macos": "start-linked.command", "linux": "start-linked.sh"}
MIN_CABINETS = 2
COPIED = ("vr.zip", "model1io.zip", "m1comm.zip", "build-report.txt")   # what a copy of the set takes (the settings file apart)
ROLES = {ring.MASTER: "MASTER", ring.SLAVE: "SLAVE"}
_BAT_SPECIAL = set(' &|<>^()"')
BAT_MAME_LINE = 4                        # the MAME line of start-linked.bat, counted from 1 (its message names it)
_BAT_HELP = ("MAME did not start, or it stopped with an error: its message is above.",
             "If Windows says it is not recognized, MAME is not on this computer's PATH.",
             f"Open this file in Notepad and, on line {BAT_MAME_LINE}, put MAME's full path in double quotes",
             'in place of the first word, for example "C:\\mame\\mame.exe" vr -rompath . ...')


class SessionError(Exception):
    pass


@dataclass(frozen=True)
class Cabinet:
    host: str                            # that computer's address on the local network
    port: int = DEFAULT_PORT
    system: str = ""                     # one of SYSTEMS; "": the system this runs on
    folder: Path | None = None           # the player's own set folder; None: a copy of the set


def colour_name(value: int) -> str:
    """CAR COLOR `value` by name (COLOUR_NAMES), or "CAR COLOR <value> (not 0..7)" for a cell no colour has."""
    return COLOUR_NAMES[value] if 0 <= value < len(COLOUR_NAMES) else f"CAR COLOR {value} (not 0..7)"


def colours(folders: Sequence[Path]) -> list[int]:
    """Each prepared folder's CAR COLOR (its settings file's cell `ring.CAR_COLOR_CELL`)."""
    return [ring.read_settings(Path(f) / "nvram")[ring.CAR_COLOR_CELL] for f in folders]


def shared_colours(values: Sequence[int]) -> list[tuple[int, list[int]]]:
    """(colour, the cabinets 1.. that hold it) for each colour two cabinets or more of `values` share, in colour order."""
    return [(c, [k + 1 for k, v in enumerate(values) if v == c]) for c in sorted(set(values)) if values.count(c) > 1]


def this_system() -> str:
    return "windows" if os.name == "nt" else "macos" if sys.platform == "darwin" else "linux"


def _system(cab: Cabinet) -> str:
    return cab.system or this_system()


def _check(cabinets: Sequence[Cabinet]) -> None:
    n = len(cabinets)
    if not MIN_CABINETS <= n <= ring.MAX_CABINETS:
        raise SessionError(f"two to four cabinets ({MIN_CABINETS}..{ring.MAX_CABINETS}), not {n}")
    seen = set()
    for k, c in enumerate(cabinets):
        if not c.host:
            raise SessionError(f"cabinet {k + 1}: no address")
        if not 1 <= c.port <= 65535:
            raise SessionError(f"cabinet {k + 1}: port {c.port} is not a port (1..65535)")
        if c.system and c.system not in SYSTEMS:
            raise SessionError(f"cabinet {k + 1}: system {c.system!r} is not one of {', '.join(SYSTEMS)}")
        if (c.host, c.port) in seen:
            raise SessionError(f"two cabinets on {c.host}:{c.port}: each cabinet listens on its own address and port")
        seen.add((c.host, c.port))


def parse_cabinet(text: str) -> Cabinet:
    """`HOST[:PORT][,SYSTEM[,FOLDER]]` (the CLI's --cabinet) as a Cabinet; SessionError naming what is wrong."""
    where, _, rest = text.partition(",")
    system, _, folder = rest.partition(",")
    host, colon, port = where.strip().partition(":")
    if not host:
        raise SessionError(f"--cabinet {text!r}: no address (HOST[:PORT][,SYSTEM[,FOLDER]])")
    if colon and not (port.isdigit() and 1 <= int(port) <= 65535):
        raise SessionError(f"--cabinet {text!r}: {port!r} is not a port (1..65535)")
    system = system.strip()
    if system and system not in SYSTEMS:
        raise SessionError(f"--cabinet {text!r}: system {system!r} is not one of {', '.join(SYSTEMS)}")
    return Cabinet(host, int(port) if colon else DEFAULT_PORT, system, Path(folder) if folder else None)


def command(k: int, cabinets: Sequence[Cabinet], *, mame: str = "mame") -> list[str]:
    """Cabinet k's MAME command, run from its folder: `mame vr`, the folder's own paths, then `ring.ring_args(k, hosts, ports)`."""
    _check(cabinets)
    return [mame, "vr", "-rompath", ".", "-nvram_directory", "nvram",
            *ring.ring_args(k, [c.host for c in cabinets], [c.port for c in cabinets])]


def _bat_word(word: str) -> str:
    if not word.isascii():
        raise SessionError(f"{word!r} has a character outside ASCII: cmd reads a .bat in the computer's own code page, so the "
                           f"Windows start file cannot hold it; give a MAME path in plain ASCII (for example C:\\mame\\mame.exe)")
    word = word.replace("%", "%%")                                      # cmd expands a single % in a .bat, quoted or not
    return f'"{word}"' if not word or _BAT_SPECIAL.intersection(word) else word


def line(cmd: Sequence[str], system: str) -> str:
    """`cmd` as one line of that system's start file (Windows: words with a space or a special character double-quoted, `%`
    doubled; SessionError for a word outside ASCII)."""
    return " ".join(_bat_word(w) for w in cmd) if system == "windows" else shlex.join(cmd)


def start_file(k: int, cabinets: Sequence[Cabinet], *, mame: str = "mame") -> tuple[str, str]:
    """(file name, text) of cabinet k's start file for its system (the module docstring)."""
    cmd = command(k, cabinets, mame=mame)
    system = _system(cabinets[k])
    about = (f"Virtua Racing Extended, linked play: cabinet {k + 1} of {len(cabinets)}, "
             f"{ROLES[ring.MASTER if k == 0 else ring.SLAVE]} (made by vrtools link)")
    if system == "windows":
        lines = ["@echo off", f"rem {about}", 'cd /d "%~dp0"', line(cmd, system), "if not errorlevel 1 exit /b 0", "echo.",
                 *(f"echo {x}" for x in _BAT_HELP), "pause"]
        return START_FILES[system], "\r\n".join(lines) + "\r\n"
    lines = ["#!/bin/sh", f"# {about}", 'cd "$(dirname "$0")" || exit 1', "trap '' PIPE", "exec " + line(cmd, system)]
    return START_FILES[system], "\n".join(lines) + "\n"


def start_command(folder: Path) -> list[str]:
    """The command a prepared folder's start file runs (its words, paths relative to the folder); SessionError without one."""
    folder = Path(folder)
    for system, name in START_FILES.items():
        path = folder / name
        if not path.is_file():
            continue
        text = path.read_bytes().decode("utf-8")
        if system == "windows":
            lines = text.split("\r\n")
            run = lines[lines.index('cd /d "%~dp0"') + 1]
            words = [w[1:-1] if len(w) >= 2 and w[0] == w[-1] == '"' else w for w in shlex.split(run, posix=False)]
            return [w.replace("%%", "%") for w in words]
        run = next(x for x in text.splitlines() if x.startswith("exec "))
        return shlex.split(run)[1:]
    raise SessionError(f"{folder}: no start file ({', '.join(START_FILES.values())})")


def _members(zip_path: Path) -> dict[str, tuple[int, int]]:
    with zipfile.ZipFile(zip_path) as z:
        return {Path(i.filename).name: (i.file_size, i.CRC) for i in z.infolist()}


def _holds_set(folder: Path) -> bool:
    return (Path(folder) / "vr.zip").is_file()


def _table(set_dir: Path) -> tuple[int, ...]:
    from vrtools.arcade.romset import RomSet, RomSetError
    try:
        return ring.crc_table(RomSet.from_zip(Path(set_dir) / "vr.zip", verify=False))
    except (RomSetError, zipfile.BadZipFile, OSError) as e:
        raise SessionError(f"{set_dir}: its vr.zip cannot be read as a set: {e}") from e


def _check_folder(folder: Path, what: str, members: dict, table) -> bool:
    """SessionError unless `folder` holds the set (`members`) and a settings file, if any, whose sum `table` gives; True when it has
    a settings file."""
    if not _holds_set(folder):
        raise SessionError(f"{what} {folder} holds no set (no vr.zip): give a folder holding a copy of the set")
    theirs = _members(folder / "vr.zip")
    differ = sorted((set(members) ^ set(theirs)) | {n for n in set(members) & set(theirs) if members[n] != theirs[n]})
    if differ:
        raise SessionError(f"{what} {folder}: its vr.zip is not the set given with --set ({len(differ)} members differ, e.g. "
                           f"{', '.join(differ[:3])}): every cabinet must run a copy of ONE built set (copy the set's vr.zip "
                           f"into that folder: its best times stay)")
    path = folder / "nvram" / ring.SETTINGS_FILE
    if not path.is_file():
        return False
    try:
        cells = ring.read_settings(folder / "nvram")
    except ring.RingError as e:
        raise SessionError(str(e)) from e
    if ring.checksum(cells, table) != cells[ring.SUM_CELLS[0]] | cells[ring.SUM_CELLS[1]] << 8:
        raise SessionError(f"{path}: its sum does not hold with the set's own table: not written (the game would reset these "
                           f"settings); is it the settings file of another game?")
    return True


def _first_boot(set_dir: Path) -> bytes:
    """The settings file one headless first boot of the set leaves (the stage plan, section 1), made in a temporary folder."""
    from vrtools.mame import runner
    if shutil.which("mame") is None:
        raise SessionError("a folder has no settings file and MAME is not on this machine's PATH to make one: start the set once "
                           "in MAME with -nvram_directory <folder>/nvram (the build's run: line), quit, and run this again")
    with tempfile.TemporaryDirectory(prefix="vrtools-link-") as tmp:
        wd = Path(tmp)
        script = wd / "first_boot.lua"
        script.write_text("-- vrtools link: a first boot that only makes the settings file\n")
        cmd = runner.mame_command(Path(set_dir).resolve(), ring.FIRST_BOOT_SECONDS, script, wd)
        try:
            done = subprocess.run(cmd, cwd=wd, env={**os.environ, **runner.HEADLESS_ENV}, capture_output=True, text=True,
                                  timeout=120 + 4 * ring.FIRST_BOOT_SECONDS)
        except subprocess.TimeoutExpired as e:
            raise SessionError(f"the first boot of {set_dir} did not end in time") from e
        made = wd / "nvram" / ring.SETTINGS_FILE
        if done.returncode != 0 or not made.is_file():
            raise SessionError(f"the first boot of {set_dir} exited {done.returncode} and made no settings file: "
                               f"{done.stderr[-500:]}")
        return made.read_bytes()


def prepare(set_dir: Path, cabinets: Sequence[Cabinet], out: Path, *, mame: str = "mame") -> list[Path]:
    """Each cabinet's folder prepared (the module docstring), in cabinet order: its own FOLDER, or a copy of `set_dir` under
    `out`/cabinet<k + 1> (a folder prepared before, of the same set, is prepared again in place: its battery RAM stays). `mame`:
    the MAME the start files run (the other computers'). SessionError, nothing written, when a check fails."""
    _check(cabinets)
    set_dir, out = Path(set_dir), Path(out)
    if not _holds_set(set_dir):
        raise SessionError(f"--set {set_dir} holds no set (no vr.zip)")
    table = _table(set_dir)
    members = _members(set_dir / "vr.zip")
    set_settings = _check_folder(set_dir, "--set", members, table)
    folders, fresh, needs, seen, wrote = [], [], [], set(), []
    for k, cab in enumerate(cabinets):
        if cab.folder is not None:
            folder, copy = Path(cab.folder), False
            has = _check_folder(folder, f"cabinet {k + 1}'s folder", members, table)
        else:
            folder = out / f"cabinet{k + 1}"
            if folder.exists() and not folder.is_dir():
                raise SessionError(f"{folder} is a file: choose another --out")
            copy = not (folder.exists() and any(folder.iterdir()))
            has = False if copy else _check_folder(folder, f"{folder}, which exists already and", members, table)
        if folder.resolve() in seen:
            raise SessionError(f"cabinet {k + 1}'s folder {folder} is another cabinet's too")
        seen.add(folder.resolve())
        folders.append(folder)
        fresh.append(copy)
        needs.append(not has and not (copy and set_settings))
        wrote.append(needs[-1] or (copy and bool(set_settings)))      # this run writes the settings file: the colour goes in
    texts = [start_file(k, cabinets, mame=mame) for k in range(len(cabinets))]      # a word a start file cannot hold: refused here
    settings = _first_boot(set_dir) if any(needs) else None
    made, done, k = [], [], 0                                    # (copy this run made, it existed empty), the cabinets prepared
    try:
        for k, (folder, copy) in enumerate(zip(folders, fresh)):
            if copy:
                made.append((folder, folder.exists()))
                folder.mkdir(parents=True, exist_ok=True)
                for name in COPIED:
                    if (set_dir / name).is_file():
                        shutil.copyfile(set_dir / name, folder / name)
                if set_settings:                   # the set's settings as one cabinet's (the set may be linked itself): the
                    (folder / "nvram" / "vr").mkdir(parents=True, exist_ok=True)    # copy's kept earlier file is then NO LINK
                    shutil.copyfile(set_dir / "nvram" / ring.SETTINGS_FILE, folder / "nvram" / ring.SETTINGS_FILE)
                    ring.write_settings(folder / "nvram", {ring.LINK_ID_CELL: ring.NO_LINK}, table, keep=False)
        for k, (folder, need) in enumerate(zip(folders, needs)):
            if need:
                (folder / "nvram" / "vr").mkdir(parents=True, exist_ok=True)
                (folder / "nvram" / ring.SETTINGS_FILE).write_bytes(settings)
            cells = {ring.LINK_ID_CELL: ring.MASTER if k == 0 else ring.SLAVE}
            if wrote[k]:                         # a settings file that existed keeps the colour its player chose
                cells[ring.CAR_COLOR_CELL] = DEFAULT_COLOURS[k]
            ring.write_settings(folder / "nvram", cells, table)
            name, text = texts[k]
            for other in START_FILES.values():
                if other != name:
                    (folder / other).unlink(missing_ok=True)
            (folder / name).write_bytes(text.encode("utf-8"))
            if _system(cabinets[k]) != "windows":
                (folder / name).chmod(0o755)
            done.append(k)
    except OSError as e:
        for folder, existed in made:
            shutil.rmtree(folder, ignore_errors=True)
            if existed:
                folder.mkdir(exist_ok=True)
        ours = {folder for folder, _ in made}
        kept = [j + 1 for j in done if folders[j] not in ours]
        half = folders[k] not in ours and k not in done              # a player's or an earlier-prepared folder, part-way
        raise SessionError(
            f"cabinet {k + 1}, {folders[k]}: {e}. Removed: every copy of the set this run made"
            + (f" ({', '.join(str(f) for f, _ in made)})" if made else "")
            + (f". Prepared and left so: cabinet {', '.join(map(str, kept))} (its own folder)" if kept else "")
            + (f". Cabinet {k + 1}'s folder {folders[k]} may be half prepared (its earlier settings file is kept beside it)"
               if half else ". Nothing else was written")
            + "; run the same command again once the cause is fixed.") from e
    return folders


def unlink(set_dir: Path, folders: Sequence[Path]) -> None:
    """Each folder's LINK ID back to NO LINK, with the sum (the kept earlier file left as it is). SessionError, nothing written,
    when a folder holds no set, another build, or no settings file."""
    set_dir = Path(set_dir)
    if not _holds_set(set_dir):
        raise SessionError(f"--set {set_dir} holds no set (no vr.zip)")
    table, members = _table(set_dir), _members(set_dir / "vr.zip")
    for folder in folders:
        if not _check_folder(Path(folder), "the folder", members, table):
            raise SessionError(f"{folder} has no settings file: it was never linked")
    for folder in folders:
        ring.write_settings(Path(folder) / "nvram", {ring.LINK_ID_CELL: ring.NO_LINK}, table, keep=False)
