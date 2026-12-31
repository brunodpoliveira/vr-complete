"""`vrtools check` asks for the inputs that the set needs, as `build` does (GitHub issue 16). No game data."""
import pytest

from vrtools import cli, deluxe32x


@pytest.fixture
def check(tmp_path, monkeypatch, capsys):
    """Run `check` for a pack with a good ROM directory, no disc, and a 32X ROM file that `load` accepts (or does not)."""
    monkeypatch.delenv("VR_PS2_DISC", raising=False)
    monkeypatch.delenv("VR_SATURN_CUE", raising=False)
    monkeypatch.setenv("VR_DELUXE_ROM", "")                          # (main writes it: monkeypatch puts it back)
    monkeypatch.setattr(cli, "check_inputs", lambda *a, **k: cli.Report(True, ["the ROM set is good"]))
    rom = tmp_path / "game.32x"
    rom.write_bytes(b"\0" * 0x200)

    def run(pack, good=True):
        if good:
            monkeypatch.setattr(deluxe32x, "load", lambda path: rom.read_bytes())
        code = cli.main(["check", "--roms", str(tmp_path), "--out", str(tmp_path / "out"), "--pack", pack, "--deluxe", str(rom)])
        return code, capsys.readouterr().out
    return run


def test_the_arcade_and_32x_set_needs_no_ps2_disc(check):
    code, out = check("arcade32x")
    assert code == 0 and "PS2" not in out and "ok: ready to build" in out, out


def test_a_file_that_is_not_the_32x_rom_is_a_problem(check):
    code, out = check("arcade32x", good=False)
    assert code == 1 and "problem: the 32X ROM cannot be read" in out, out


@pytest.mark.parametrize("pack", ["ps2", "deluxe-test"])
def test_a_set_with_a_course_of_the_ps2_disc_still_needs_it(check, pack):
    code, out = check(pack)
    assert code == 1 and "needs the PS2 disc" in out, out
