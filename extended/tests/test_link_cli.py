"""Linked play, stage A5: `vrtools link` (vrtools/mame/session.py; the stage plan docs/superpowers/plans/2026-12-02-linked-stage-A5-session.md):
the MAME command of each cabinet, its start file for Windows, macOS and Linux, the folders prepared for a session and put back.

No game data and no MAME: the set is synthetic (a vr.zip of the right members, empty but for a synthetic settings table in its boot
ROM and a synthetic signature), the settings files too (as tests/test_ring.py), and the start files are run with a stand-in `mame`
that records its folder and arguments. Runs in the public CI on Windows, macOS and Linux (design D9: that covers the start files'
text, nothing of the link)."""
import dataclasses
import os
import random
import shlex
import shutil
import signal
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from vrtools import cli
from vrtools.mame import ring, session
from vrtools.mame.ring import KEPT, LINK_ID_CELL, MASTER, NO_LINK, SETTINGS_FILE, SLAVE
from vrtools.mame.session import Cabinet, SessionError

_RNG = random.Random(17)
TABLE = tuple(_RNG.randrange(0x10000) for _ in range(256))      # a synthetic table: any 256 halfwords will do
SIG = (2, 1, 0x12345678)                                         # a synthetic signature (set id, layer version, checksum)
HOSTS = ("10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4")
PORTS = (47101, 47102, 47103, 47104)


def _settings(nvram: Path, seed: int = 11, table=TABLE) -> Path:
    """A settings file of synthetic cells with its sum written by `table`, as MAME saves it (the words swapped)."""
    rng = random.Random(seed)
    cells = bytearray(rng.randrange(256) for _ in range(ring.CELLS))
    cells[LINK_ID_CELL] = NO_LINK
    cells[8:10] = ring.checksum(bytes(cells), table).to_bytes(2, "little")
    path = nvram / SETTINGS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(cells[i ^ 1] for i in range(ring.CELLS)))
    return path


@pytest.fixture(scope="module")
def synthetic(tmp_path_factory) -> Path:
    """A synthetic set folder: vr.zip (every member the build reads at MAME 0.289's size, zero bytes, the boot ROM holding TABLE at
    the game's table address and the program the signature SIG), the two extra zips, a build report and a settings file."""
    from vrtools.arcade.link import signature
    from vrtools.arcade.romset import EXPECTED, REQUIRED_FILES, V60_BOOT, RomSet
    folder = tmp_path_factory.mktemp("synthetic_set")
    rs = RomSet.from_files({n: bytes(EXPECTED[n][0]) for n in REQUIRED_FILES})
    boot = bytearray(rs.boot)
    at = ring.CRC_TABLE - V60_BOOT
    boot[at:at + 512] = b"".join(t.to_bytes(2, "little") for t in TABLE)
    rs = signature.write(dataclasses.replace(rs, boot=bytes(boot)), signature.Signature(*SIG))
    with zipfile.ZipFile(folder / "vr.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name, blob in rs.to_files().items():
            z.writestr(name, blob)
    for name in cli.EXTRA_ZIPS:
        (folder / name).write_bytes(b"synthetic " + name.encode())
    (folder / "build-report.txt").write_text("synthetic build report\n")
    _settings(folder / "nvram")
    return folder


def _copy(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst


def _player(synthetic: Path, dst: Path) -> Path:
    """A player's own set folder: the set, its own settings (not the set folder's), a battery RAM file and a MAME cfg."""
    _copy(synthetic, dst)
    _settings(dst / "nvram", seed=23)
    (dst / "nvram" / "vr" / "nvram").write_bytes(bytes(random.Random(5).randrange(256) for _ in range(65536)))
    (dst / "cfg").mkdir()
    (dst / "cfg" / "vr.cfg").write_text("<mameconfig/>\n")
    return dst


def _files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def _link_id(folder: Path) -> int:
    cells = ring.read_settings(folder / "nvram")
    assert ring.checksum(cells, TABLE) == cells[8] | cells[9] << 8, (folder, "the sum does not hold")
    return cells[LINK_ID_CELL]


def _cabs(n: int, system: str = "linux") -> list[Cabinet]:
    return [Cabinet(HOSTS[k], PORTS[k], system) for k in range(n)]


def _here() -> str:
    return "windows" if os.name == "nt" else "macos" if sys.platform == "darwin" else "linux"


# --- the command and the start files ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("n", [2, 3, 4])
def test_the_command_runs_the_folders_set_then_the_rings_arguments(n):
    cabs = _cabs(n)
    for k in range(n):
        cmd = session.command(k, cabs)
        tail = ring.ring_args(k, list(HOSTS[:n]), list(PORTS[:n]))
        assert cmd[:2] == ["mame", "vr"] and cmd[-len(tail):] == tail, (k, cmd)
        assert cmd == ["mame", "vr", "-rompath", ".", "-nvram_directory", "nvram", *tail]
    assert session.command(0, cabs, mame="/opt/mame/mame")[0] == "/opt/mame/mame"


def test_the_default_port_is_mames_own():
    assert session.DEFAULT_PORT == 15112 and Cabinet("10.0.0.1").port == 15112


def test_the_windows_start_file():
    cabs = _cabs(2, "windows")
    for k in range(2):
        name, text = session.start_file(k, cabs)
        assert name == "start-linked.bat"
        assert text.endswith("\r\n") and text.count("\n") == text.count("\r\n"), "CRLF line ends, every line"
        lines = text.split("\r\n")
        assert lines[0] == "@echo off" and 'cd /d "%~dp0"' in lines
        assert lines.index('cd /d "%~dp0"') < lines.index(" ".join(session.command(k, cabs)))
        assert lines.count(" ".join(session.command(k, cabs))) == 1
        assert not any("trap" in x for x in lines), "SIGPIPE is a POSIX signal: nothing to set on Windows"
        run = lines.index(" ".join(session.command(k, cabs)))
        assert run == session.BAT_MAME_LINE - 1, "the line the message names is the MAME line"
        assert lines[run + 1] == "if not errorlevel 1 exit /b 0", "MAME ended well: the window closes"
        said = [x[len("echo "):] for x in lines[run + 2:] if x.startswith("echo ")]
        assert said and lines.index("pause") > run + len(said), "the message comes before the pause"
        text_said = " ".join(said)
        assert f"line {session.BAT_MAME_LINE}" in text_said and "PATH" in text_said and "not recognized" in text_said
        assert not any(c in x for x in said for c in "<>|&%^"), "nothing cmd would read as an operator in an echo"


@pytest.mark.parametrize("system, name", [("macos", "start-linked.command"), ("linux", "start-linked.sh")])
def test_the_shell_start_files(system, name):
    cabs = _cabs(3, system)
    for k in range(3):
        got, text = session.start_file(k, cabs)
        assert got == name
        assert "\r" not in text and text.endswith("\n"), "LF line ends"
        lines = text.splitlines()
        assert lines[0] == "#!/bin/sh"
        assert 'cd "$(dirname "$0")" || exit 1' in lines
        runs = [line for line in lines if line.startswith("exec ")]
        assert len(runs) == 1 and shlex.split(runs[0]) == ["exec", *session.command(k, cabs)]
        assert lines.index('cd "$(dirname "$0")" || exit 1') < lines.index(runs[0])
        assert "trap '' PIPE" in lines and lines.index("trap '' PIPE") < lines.index(runs[0]), \
            "SIGPIPE ignored before the exec (ruling A5-R1: as the harness ran the cabinets measured)"


def test_a_mame_path_with_a_space_is_quoted():
    mame = "C:\\Program Files\\MAME\\mame.exe"
    _, bat = session.start_file(0, _cabs(2, "windows"), mame=mame)
    assert f'"{mame}" vr -rompath . ' in bat
    _, sh = session.start_file(0, _cabs(2, "macos"), mame="/Applications/My MAME/mame")
    assert [shlex.split(line) for line in sh.splitlines() if line.startswith("exec ")] == [
        ["exec", *session.command(0, _cabs(2, "macos"), mame="/Applications/My MAME/mame")]]


def test_a_percent_in_a_windows_line_is_doubled_and_read_back(synthetic, tmp_path):
    mame = "C:\\100%\\mame.exe"
    _, bat = session.start_file(0, _cabs(2, "windows"), mame=mame)
    assert "C:\\100%%\\mame.exe vr -rompath . " in bat, "cmd expands a single % in a .bat"
    _, sh = session.start_file(0, _cabs(2, "linux"), mame="/opt/100%/mame")
    assert "exec /opt/100%/mame vr " in sh, "sh takes % as it is"
    folders = session.prepare(synthetic, _cabs(2, "windows"), tmp_path / "out", mame=mame)
    assert session.start_command(folders[0]) == session.command(0, _cabs(2, "windows"), mame=mame)


def test_a_word_outside_ascii_in_a_windows_line_is_refused_before_anything_is_written(synthetic, tmp_path):
    mame = "C:\\Users\\Jos\u00e9\\mame\\mame.exe"
    with pytest.raises(SessionError, match="outside ASCII"):
        session.start_file(1, _cabs(2, "windows"), mame=mame)
    mine = _player(synthetic, tmp_path / "mine")
    before = _files(mine)
    with pytest.raises(SessionError, match="outside ASCII"):
        session.prepare(synthetic, [Cabinet("10.0.0.1", 15112, "macos", mine), Cabinet("10.0.0.2", 15112, "windows")],
                        tmp_path / "out", mame=mame)
    assert _files(mine) == before and not (tmp_path / "out").exists()
    _, sh = session.start_file(0, _cabs(2, "macos"), mame="/opt/Jos\u00e9/mame")       # UTF-8 on macOS and Linux: kept
    assert "/opt/Jos\u00e9/mame" in sh


def test_a_cabinet_without_a_system_gets_this_machines():
    cabs = [Cabinet("10.0.0.1", 47101), Cabinet("10.0.0.2", 47102)]
    assert session.start_file(0, cabs)[0] == session.START_FILES[_here()]


# --- the limits ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("n", [1, 5])
def test_one_cabinet_or_five_is_refused(n, tmp_path, capsys):
    cabs = [Cabinet(f"10.0.0.{k + 1}", 47101 + k, "linux") for k in range(n)]
    for call in (lambda: session.command(0, cabs), lambda: session.start_file(0, cabs)):
        with pytest.raises(SessionError, match="two to four cabinets"):
            call()
    with pytest.raises(SessionError, match="two to four cabinets"):
        session.prepare(tmp_path, cabs, tmp_path / "out")
    argv = ["link", "--set", str(tmp_path)] + [a for c in cabs for a in ("--cabinet", f"{c.host}:{c.port}")]
    with pytest.raises(SystemExit) as e:
        cli.main(argv)
    assert e.value.code == 2 and "two to four cabinets (2..4)" in capsys.readouterr().err


def test_a_ring_with_two_cabinets_on_one_address_or_an_unknown_system_is_refused():
    with pytest.raises(SessionError, match="10.0.0.1:47101"):
        session.command(0, [Cabinet("10.0.0.1", 47101, "linux"), Cabinet("10.0.0.1", 47101, "linux")])
    with pytest.raises(SessionError, match="amiga"):
        session.command(0, [Cabinet("10.0.0.1", 47101, "amiga"), Cabinet("10.0.0.2", 47101, "linux")])
    with pytest.raises(SessionError, match="port"):
        session.command(0, [Cabinet("10.0.0.1", 0, "linux"), Cabinet("10.0.0.2", 47101, "linux")])


def test_a_cabinet_is_read_from_its_option():
    assert session.parse_cabinet("192.168.1.10") == Cabinet("192.168.1.10", 15112, "", None)
    assert session.parse_cabinet("192.168.1.11:15113,windows") == Cabinet("192.168.1.11", 15113, "windows", None)
    assert session.parse_cabinet("pc2:15112,windows,C:\\vr ps2") == Cabinet("pc2", 15112, "windows", Path("C:\\vr ps2"))
    assert session.parse_cabinet("pc3,,/home/me/vr") == Cabinet("pc3", 15112, "", Path("/home/me/vr"))
    for bad in ("", ":15112", "pc:x", "pc:70000", "pc,amiga"):
        with pytest.raises(SessionError):
            session.parse_cabinet(bad)


# --- prepare and unlink ----------------------------------------------------------------------------------------------------

def test_prepare_writes_master_then_slaves_and_keeps_each_earlier_settings_file(synthetic, tmp_path):
    cabs = _cabs(3)
    folders = session.prepare(synthetic, cabs, tmp_path / "out")
    assert folders == [tmp_path / "out" / f"cabinet{k + 1}" for k in range(3)]
    assert [_link_id(f) for f in folders] == [MASTER, SLAVE, SLAVE]
    before = (synthetic / "nvram" / SETTINGS_FILE).read_bytes()
    for k, f in enumerate(folders):
        assert (f / "nvram" / "vr" / KEPT).read_bytes() == before, "the earlier settings file kept beside the new one"
        cells, old = ring.read_settings(f / "nvram"), bytes(before[i ^ 1] for i in range(ring.CELLS))
        assert {i for i in range(ring.CELLS) if cells[i] != old[i]} - {8, 9} <= {LINK_ID_CELL, ring.CAR_COLOR_CELL}
        assert cells[LINK_ID_CELL] != old[LINK_ID_CELL]
        for name in ("vr.zip", *cli.EXTRA_ZIPS, "build-report.txt"):
            assert (f / name).read_bytes() == (synthetic / name).read_bytes()
        name, text = session.start_file(k, cabs)
        assert (f / name).read_bytes() == text.encode()
        assert session.start_command(f) == session.command(k, cabs)
        if os.name != "nt":
            assert os.access(f / name, os.X_OK), "the shell start file is executable"
    assert _link_id(synthetic) == NO_LINK, "--set itself is not touched"


def test_prepare_gives_each_new_cabinet_its_own_car_colour(synthetic, tmp_path):
    folders = session.prepare(synthetic, _cabs(4), tmp_path / "out")
    assert [ring.read_settings(f / "nvram")[ring.CAR_COLOR_CELL] for f in folders] == [0, 1, 3, 2], "red, blue, green, yellow"
    assert [_link_id(f) for f in folders] == [MASTER, SLAVE, SLAVE, SLAVE], "the sum holds"


def test_prepare_keeps_a_colour_already_chosen(synthetic, tmp_path):
    mine = _player(synthetic, tmp_path / "mine")
    ring.write_settings(mine / "nvram", {ring.CAR_COLOR_CELL: 6}, TABLE)
    folders = session.prepare(synthetic, [Cabinet("10.0.0.1", 15112, "linux"), Cabinet("10.0.0.2", 15112, "linux", mine)],
                              tmp_path / "out")
    assert ring.read_settings(folders[1] / "nvram")[ring.CAR_COLOR_CELL] == 6
    assert _link_id(folders[1]) == SLAVE


def test_a_players_own_folder_changes_only_in_its_link_role(synthetic, tmp_path):
    mine = _player(synthetic, tmp_path / "mine")
    before = _files(mine)
    folders = session.prepare(synthetic, [Cabinet("10.0.0.1", 15112, "macos", mine), Cabinet("10.0.0.2", 15112, "windows")],
                              tmp_path / "out")
    assert folders == [mine, tmp_path / "out" / "cabinet2"]
    after = _files(mine)
    settings, kept = f"nvram/{SETTINGS_FILE.as_posix()}", f"nvram/vr/{KEPT}"
    assert set(after) - set(before) == {kept, "start-linked.command"}
    assert {n for n in before if after[n] != before[n]} == {settings}
    assert after["nvram/vr/nvram"] == before["nvram/vr/nvram"], "the battery RAM file, byte for byte"
    assert after[kept] == before[settings]
    assert _link_id(mine) == MASTER and _link_id(folders[1]) == SLAVE
    assert (folders[1] / "start-linked.bat").is_file() and not (folders[1] / "nvram" / "vr" / "nvram").exists()


def test_prepare_again_keeps_the_first_kept_file_and_a_copys_battery_ram(synthetic, tmp_path):
    cabs = _cabs(2)
    first = session.prepare(synthetic, cabs, tmp_path / "out")
    (first[1] / "nvram" / "vr" / "nvram").write_bytes(b"best times")
    kept = (first[1] / "nvram" / "vr" / KEPT).read_bytes()
    again = session.prepare(synthetic, [cabs[1], cabs[0]], tmp_path / "out")      # the other one is the master now
    assert again == first and [_link_id(f) for f in again] == [MASTER, SLAVE]
    assert (first[1] / "nvram" / "vr" / "nvram").read_bytes() == b"best times"
    assert (first[1] / "nvram" / "vr" / KEPT).read_bytes() == kept


def test_unlink_writes_no_link_and_the_checksum(synthetic, tmp_path):
    mine = _player(synthetic, tmp_path / "mine")
    folders = session.prepare(synthetic, [Cabinet("10.0.0.1", 15112, "linux", mine), Cabinet("10.0.0.2", 15112, "linux")],
                              tmp_path / "out")
    linked = _files(mine)
    session.unlink(synthetic, folders)
    assert [_link_id(f) for f in folders] == [NO_LINK, NO_LINK]
    after = _files(mine)
    settings = f"nvram/{SETTINGS_FILE.as_posix()}"
    assert {n for n in after if after[n] != linked[n]} == {settings} and set(after) == set(linked)
    assert after[settings] == after[f"nvram/vr/{KEPT}"], "back to the player's own settings, cell for cell"


def test_a_folder_that_holds_no_set_is_refused_before_anything_is_written(synthetic, tmp_path):
    mine, empty = _player(synthetic, tmp_path / "mine"), tmp_path / "empty"
    empty.mkdir()
    before = _files(mine)
    cabs = [Cabinet("10.0.0.1", 15112, "linux", mine), Cabinet("10.0.0.2", 15112, "linux", empty),
            Cabinet("10.0.0.3", 15112, "linux")]
    with pytest.raises(SessionError, match="holds no set"):
        session.prepare(synthetic, cabs, tmp_path / "out")
    assert _files(mine) == before and list(empty.iterdir()) == [] and not (tmp_path / "out").exists()
    with pytest.raises(SessionError, match="holds no set"):
        session.unlink(synthetic, [mine, empty])
    assert _files(mine) == before


def test_a_folder_with_another_build_is_refused(synthetic, tmp_path):
    other = _player(synthetic, tmp_path / "other")
    with zipfile.ZipFile(other / "vr.zip", "a") as z:
        z.writestr("extra.bin", b"another build")
    before = _files(other)
    with pytest.raises(SessionError, match="not the set"):
        session.prepare(synthetic, [Cabinet("10.0.0.1", 15112, "linux"), Cabinet("10.0.0.2", 15112, "linux", other)],
                        tmp_path / "out")
    assert _files(other) == before and not (tmp_path / "out").exists()


def test_the_checksums_table_is_the_sets_own(synthetic, tmp_path):
    mine = _player(synthetic, tmp_path / "mine")
    _settings(mine / "nvram", table=tuple(reversed(TABLE)))                 # a sum the set's own table does not give
    before = _files(mine)
    with pytest.raises(SessionError, match="sum"):
        session.prepare(synthetic, [Cabinet("10.0.0.1", 15112, "linux", mine), Cabinet("10.0.0.2", 15112, "linux")],
                        tmp_path / "out")
    assert _files(mine) == before and not (tmp_path / "out").exists()


def test_one_folder_under_two_spellings_is_refused(synthetic, tmp_path, monkeypatch):
    mine = _player(synthetic, tmp_path / "mine")
    before = _files(mine)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "x").mkdir()
    for second in (Path("mine"), tmp_path / "x" / ".." / "mine"):
        with pytest.raises(SessionError, match="another cabinet's too"):
            session.prepare(synthetic, [Cabinet("10.0.0.1", 15112, "linux", mine), Cabinet("10.0.0.2", 15112, "linux", second)],
                            tmp_path / "out")
        assert _files(mine) == before and not (tmp_path / "out").exists()
    session.prepare(synthetic, _cabs(2), tmp_path / "out")
    with pytest.raises(SessionError, match="another cabinet's too"):              # a FOLDER that is the copy of another cabinet
        session.prepare(synthetic, [Cabinet("10.0.0.1", 15112, "linux"), Cabinet("10.0.0.2", 15112, "linux",
                                                                                   Path("out") / "cabinet1")],
                        tmp_path / "out")


def test_preparing_again_for_another_system_leaves_one_start_file(synthetic, tmp_path, capsys):
    out = tmp_path / "out"
    first = session.prepare(synthetic, _cabs(2, "windows"), out)
    assert (first[1] / "start-linked.bat").is_file()
    again = [Cabinet("10.0.0.9", 15112, "macos"), Cabinet("10.0.0.8", 15112, "linux")]
    assert cli.main(["link", "--set", str(synthetic), "--cabinet", "10.0.0.9,macos", "--cabinet", "10.0.0.8,linux",
                     "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    for k, system in enumerate(("macos", "linux")):
        assert sorted(p.name for p in first[k].glob("start-linked.*")) == [session.START_FILES[system]]
        assert session.start_command(first[k]) == session.command(k, again)
        assert session.line(session.command(k, again), system) in printed
    assert "10.0.0.2" not in printed


def test_an_error_while_copying_is_a_problem_and_leaves_no_half_copy(synthetic, tmp_path, capsys, monkeypatch):
    mine = _player(synthetic, tmp_path / "mine")
    before = _files(mine)
    out = tmp_path / "out"
    real = shutil.copyfile

    def copyfile(src, dst, *a, **kw):
        if Path(dst).parent.name == "cabinet3" and Path(dst).name == "model1io.zip":
            raise OSError(28, "No space left on device")
        return real(src, dst, *a, **kw)
    monkeypatch.setattr(session.shutil, "copyfile", copyfile)
    rc = cli.main(["link", "--set", str(synthetic), "--cabinet", f"10.0.0.1,linux,{mine}", "--cabinet", "10.0.0.2,linux",
                   "--cabinet", "10.0.0.3,linux", "--out", str(out)])
    said = capsys.readouterr()
    assert rc == 1 and "problem:" in said.out and "No space left on device" in said.out and "Traceback" not in said.err
    assert not (out / "cabinet2").exists() and not (out / "cabinet3").exists(), "the copies made by this run removed"
    assert _files(mine) == before, "nothing written into a player's folder before the copies are whole"


def test_an_error_inside_a_players_folder_names_it_as_maybe_half_prepared(synthetic, tmp_path, capsys, monkeypatch):
    mine = _player(synthetic, tmp_path / "mine")
    real = ring.write_settings

    def write_settings(nvram, cells, table, **kw):
        real(nvram, cells, table, **kw)
        if Path(nvram).parent == mine:
            raise OSError(13, "Permission denied")                         # after its settings, before its start file
    monkeypatch.setattr(session.ring, "write_settings", write_settings)
    rc = cli.main(["link", "--set", str(synthetic), "--cabinet", "10.0.0.1,linux", "--cabinet", f"10.0.0.2,linux,{mine}",
                   "--out", str(tmp_path / "out")])
    said = capsys.readouterr().out
    assert rc == 1 and "problem:" in said and "Permission denied" in said
    assert f"cabinet 2, {mine}" in said and "may be half prepared" in said, said
    assert "Nothing else was written" not in said
    assert (mine / "nvram" / "vr" / KEPT).is_file(), "its earlier settings file kept"


def test_back_to_one_cabinet_without_python_by_the_kept_settings_file(synthetic, tmp_path):
    """The README's way back on a computer with no Python: the kept earlier settings file copied over the settings file."""
    mine = _player(synthetic, tmp_path / "mine")
    folders = session.prepare(synthetic, [Cabinet("10.0.0.1", 15112, "linux", mine), Cabinet("10.0.0.2", 15112, "windows")],
                              tmp_path / "out")
    for f in folders:
        assert _link_id(f) != NO_LINK
        shutil.copyfile(f / "nvram" / "vr" / KEPT, f / "nvram" / SETTINGS_FILE)
        assert _link_id(f) == NO_LINK, "NO LINK, its sum holding with the set's table"


def test_a_copy_of_a_linked_set_keeps_a_no_link_earlier_file(synthetic, tmp_path):
    """Branch review Minor 1: a --set whose own settings are linked (its folder a cabinet's FOLDER before, or linked and not put
    back): each new copy's kept earlier file must still be a one-cabinet file, so that the README's way back without the tool works."""
    linked = _copy(synthetic, tmp_path / "linked-set")
    ring.write_settings(linked / "nvram", {LINK_ID_CELL: MASTER}, TABLE)
    assert _link_id(linked) == MASTER
    folders = session.prepare(linked, _cabs(2), tmp_path / "out")
    for f in folders:
        shutil.copyfile(f / "nvram" / "vr" / KEPT, f / "nvram" / SETTINGS_FILE)
        assert _link_id(f) == NO_LINK, (f, "the kept file of a copy is NO LINK, its sum holding")
    assert _link_id(linked) == MASTER, "--set itself is not touched"


def test_link_out_defaults_beside_the_set_when_the_set_is_given_as_a_dot(synthetic, tmp_path, monkeypatch, capsys):
    here = _copy(synthetic, tmp_path / "vr-ps2")
    monkeypatch.chdir(here)
    assert cli.main(["link", "--set", ".", "--cabinet", "10.0.0.1,linux", "--cabinet", "10.0.0.2,linux"]) == 0
    assert (tmp_path / "vr-ps2-linked" / "cabinet1" / "start-linked.sh").is_file()
    assert not any(p.name.endswith("-linked") for p in here.iterdir()), "not inside the set's own folder"


def test_a_copy_target_holding_something_else_is_refused(synthetic, tmp_path):
    (tmp_path / "out" / "cabinet2").mkdir(parents=True)
    (tmp_path / "out" / "cabinet2" / "notes.txt").write_text("mine")
    with pytest.raises(SessionError, match="cabinet2"):
        session.prepare(synthetic, _cabs(2), tmp_path / "out")
    assert not (tmp_path / "out" / "cabinet1").exists()


# --- a start file run by its system's shell ---------------------------------------------------------------------------------

def _stand_in(bin_dir: Path) -> None:
    """A stand-in `mame` that writes its working folder, then its arguments, into $SEEN; on POSIX it also writes into $SEEN.pipe
    the exit status of a `yes` whose reader has gone: 1 when SIGPIPE is ignored (yes gets EPIPE and exits), 141 when not (yes is
    killed by SIGPIPE)."""
    bin_dir.mkdir()
    if os.name == "nt":
        (bin_dir / "mame.bat").write_text('@echo off\r\n>"%SEEN%" echo(%CD%\r\n>>"%SEEN%" echo(%*\r\n')
    else:
        (bin_dir / "mame").write_text('#!/bin/sh\npwd -P > "$SEEN"\nprintf "%s\\n" "$@" >> "$SEEN"\n'
                                      '{ yes; echo $? > "$SEEN.pipe"; } 2>/dev/null | head -n 1 > /dev/null\n')
        (bin_dir / "mame").chmod(0o755)


def test_a_start_file_runs_mame_from_its_own_folder(synthetic, tmp_path):
    system = _here()
    cabs = [Cabinet("127.0.0.1", 47101, system), Cabinet("127.0.0.1", 47102, system)]
    folders = session.prepare(synthetic, cabs, tmp_path / "out")
    _stand_in(tmp_path / "bin")
    seen = tmp_path / "seen.txt"
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}", "SEEN": str(seen)}
    for k, folder in enumerate(folders):
        start = folder / session.START_FILES[system]
        argv = ["cmd", "/c", str(start)] if os.name == "nt" else [str(start)]
        subprocess.run(argv, cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, timeout=60, check=True)
        lines = seen.read_text().splitlines()
        assert os.path.samefile(lines[0].strip(), folder), (lines[0], folder)
        args = lines[1].split() if os.name == "nt" else lines[1:]
        assert args == session.command(k, cabs)[1:]
        if os.name != "nt":                         # started with SIGPIPE at its default (subprocess restores it, as a shell has it)
            assert Path(f"{seen}.pipe").read_text().strip() == "1", "the started MAME has SIGPIPE ignored (ruling A5-R1)"


@pytest.mark.skipif(os.name != "nt", reason="runs a .bat in cmd: Windows only (the public CI's Windows job)")
def test_a_windows_start_file_without_mame_says_which_line_to_edit(synthetic, tmp_path):
    folders = session.prepare(synthetic, _cabs(2, "windows"), tmp_path / "out")
    system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    env = {**os.environ, "PATH": str(system32)}                    # no mame on it
    done = subprocess.run(["cmd", "/c", str(folders[0] / "start-linked.bat")], cwd=tmp_path, env=env,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    said = done.stdout + done.stderr
    assert "not recognized" in said and f"line {session.BAT_MAME_LINE}" in said and "PATH" in said, said


# --- the command line --------------------------------------------------------------------------------------------------------

def test_vrtools_link_prepares_and_prints_every_cabinet(synthetic, tmp_path, capsys):
    out = tmp_path / "out"
    rc = cli.main(["link", "--set", str(synthetic), "--cabinet", "10.0.0.1,linux", "--cabinet", "10.0.0.2:15113,windows",
                   "--out", str(out), "--mame", "mame"])
    printed = capsys.readouterr().out
    assert rc == 0
    assert "link signature: ps2 layer 1 checksum 12345678" in printed
    cabs = [Cabinet("10.0.0.1", 15112, "linux"), Cabinet("10.0.0.2", 15113, "windows")]
    for k, (role, name, colour) in enumerate((("MASTER", "start-linked.sh", "red"), ("SLAVE", "start-linked.bat", "blue"))):
        assert f"cabinet {k + 1} of 2, {role}" in printed and str(out / f"cabinet{k + 1}" / name) in printed
        assert f", car colour {colour}: {out / f'cabinet{k + 1}' / name}" in printed
        assert " ".join(session.command(k, cabs)) in printed
    assert "warning:" not in printed, "two colours: nothing shared"
    assert [_link_id(out / f"cabinet{k}") for k in (1, 2)] == [MASTER, SLAVE]
    assert cli.main(["link", "--set", str(synthetic), "--off", str(out / "cabinet1"), str(out / "cabinet2")]) == 0
    assert [_link_id(out / f"cabinet{k}") for k in (1, 2)] == [NO_LINK, NO_LINK]


def test_vrtools_link_warns_when_two_cabinets_share_a_colour(synthetic, tmp_path, capsys):
    """A player's own folder whose settings already hold red (an earlier version's folder: CAR COLOR 0) keeps it, as cabinet 1's
    new copy gets red: both lines name red and one warning names the two cabinets; the third cabinet's green is not in it."""
    mine = _player(synthetic, tmp_path / "mine")
    ring.write_settings(mine / "nvram", {ring.CAR_COLOR_CELL: 0}, TABLE)
    out = tmp_path / "out"
    assert cli.main(["link", "--set", str(synthetic), "--cabinet", "10.0.0.1,linux", "--cabinet", f"10.0.0.2,linux,{mine}",
                     "--cabinet", "10.0.0.3,linux", "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert [line.split(", car colour ")[1].split(":")[0] for line in printed.splitlines() if ", car colour " in line] == \
        ["red", "red", "green"]
    warnings = [line for line in printed.splitlines() if line.startswith("warning:")]
    assert len(warnings) == 1 and "cabinets 1 and 2 share the car colour red" in warnings[0], warnings
    assert "GAME ASSIGNMENTS" in warnings[0]


def test_the_colour_names_are_the_games_order():
    assert [session.colour_name(c) for c in range(8)] == ["red", "blue", "yellow", "green", "black", "pink", "light blue", "orange"]
    assert session.colour_name(9) == "CAR COLOR 9 (not 0..7)"
    assert [session.colour_name(c) for c in session.DEFAULT_COLOURS] == ["red", "blue", "green", "yellow"]
    assert session.shared_colours([0, 1, 0, 1]) == [(0, [1, 3]), (1, [2, 4])] and session.shared_colours([0, 1, 3, 2]) == []


def test_vrtools_link_off_alone_puts_the_set_back_and_a_refusal_is_a_problem(synthetic, tmp_path, capsys):
    mine = _player(synthetic, tmp_path / "mine")
    assert cli.main(["link", "--set", str(mine), "--cabinet", f"10.0.0.1,linux,{mine}", "--cabinet", "10.0.0.2,linux",
                     "--out", str(tmp_path / "out")]) == 0
    assert _link_id(mine) == MASTER
    assert cli.main(["link", "--set", str(mine), "--off"]) == 0 and _link_id(mine) == NO_LINK
    capsys.readouterr()
    assert cli.main(["link", "--set", str(tmp_path / "nothing"), "--off"]) == 1
    assert "problem:" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        cli.main(["link", "--set", str(mine)])                               # neither --cabinet nor --off
    assert e.value.code == 2


# --- the harness's `prepared` keyword (ring.run_ring), with MAME replaced ----------------------------------------------------

def test_a_prepared_folder_runs_its_own_command_from_itself_and_is_not_written(synthetic, tmp_path, monkeypatch):
    cabs = _cabs(2, _here())
    folders = session.prepare(synthetic, cabs, tmp_path / "out")
    before = [_files(f) for f in folders]
    started = []

    class Done:
        args, returncode = None, 0

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    def popen(cmd, wd, env, cwd=None):
        started.append((cmd, cwd))
        return Done()
    monkeypatch.setattr(ring, "_popen", popen)
    instances = [ring.Instance(f, tmp_path / "run" / f"i{k}", tmp_path / "s.lua", {}, MASTER if k == 0 else SLAVE, {})
                 for k, f in enumerate(folders)]
    for inst in instances:
        inst.workdir.mkdir(parents=True)               # as run_group makes them
    procs = ring.run_ring(instances, 30, timeout=60, prepared=folders)
    assert [p.returncode for p in procs] == [0, 0]
    for k, (cmd, cwd) in enumerate(started):
        own = session.command(k, cabs)
        assert cwd == folders[k] and cmd[:len(own)] == own, (cmd, cwd)
        rest = cmd[len(own):]
        assert "-rompath" not in rest and "-nvram_directory" not in rest and rest[rest.index("-str") + 1] == "30"
        assert rest[rest.index("-snapshot_directory") + 1] == str(tmp_path / "run" / f"i{k}" / "snap")
    assert [_files(f) for f in folders] == before, "nothing written into a prepared folder"


@pytest.mark.skipif(not hasattr(signal, "SIGKILL"), reason="the retry is for a cabinet killed by SIGKILL (no such signal here)")
def test_the_harness_retry_puts_back_the_prepared_folders_battery_ram(synthetic, tmp_path, monkeypatch):
    cabs = _cabs(2, _here())
    folders = session.prepare(synthetic, cabs, tmp_path / "out")
    for f in folders:
        (f / "nvram" / "vr" / "nvram").write_bytes(b"best times")
    before = [_files(f / "nvram") for f in folders]
    seen = []

    class Proc:
        args = None

        def __init__(self, code):
            self.returncode = code

        def poll(self):
            return self.returncode

        def wait(self, timeout=None):
            return self.returncode

    def popen(cmd, wd, env, cwd=None):
        seen.append(_files(Path(cwd) / "nvram"))
        attempt = 1 + (len(seen) - 1) // len(folders)
        (Path(cwd) / "nvram" / "vr" / "nvram").write_bytes(f"written by attempt {attempt}".encode())   # as MAME at its exit
        return Proc(-signal.SIGKILL if attempt == 1 else 0)
    monkeypatch.setattr(ring, "_popen", popen)
    instances = [ring.Instance(f, tmp_path / "run" / f"i{k}", tmp_path / "s.lua", {}, MASTER if k == 0 else SLAVE, {})
                 for k, f in enumerate(folders)]
    for inst in instances:
        inst.workdir.mkdir(parents=True)
    with pytest.warns(Warning, match="killed"):
        ring.run_ring(instances, 30, timeout=60, prepared=folders)
    assert len(seen) == 4
    assert seen[2:] == before, "the second attempt starts from the folders' battery RAM as it was"
    assert not list((tmp_path / "run").glob(".*snap-*")) and not list((tmp_path / "out").glob(".*snap-*")), "no copy left"
