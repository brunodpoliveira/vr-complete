"""Cars stage 0, the session lead's ruling 1: the first set (pack 1, `--pack saturn`) does not change by one byte whatever the cars
switch says. No MAME, no ROM, no build: the build path runs with stand-ins, and the cars' installer is replaced by one that fails the
test if it runs. `vrtools build --pack saturn --no-cars` is accepted and ignored, with a note (as `--saturn` is for pack 2)."""
from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from vrtools import cli
from vrtools.arcade import pack as packs


# The built set is a stand-in dataclass: since db5e659 (2026-12-04) `cli.build` gives each try of ten_course_set its own
# copy, made with dataclasses.replace, so a plain string stops the build with a TypeError.
@dataclass(frozen=True)
class Built:
    name: str = "built"


class Stop(Exception):
    """The stand-in ten_course_set's end of the build path (what follows writes files)."""


@pytest.fixture(autouse=True)
def _no_cars_installer(monkeypatch):
    import vrtools.arcade.cars as cars

    def refuse(*a, **k):
        raise AssertionError("install_cars ran for pack 1")
    monkeypatch.setattr(cars, "install_cars", refuse)


def test_pack_ones_build_path_is_the_same_whatever_the_cars_switch(monkeypatch, tmp_path):
    """`cli.build` for pack 1 with `cars` True and False: the same calls with the same arguments to the build's steps (the inputs'
    check, the conversion, ten_course_set), no `cars` among them, never build_pack_set, never install_cars."""
    def recorder(name, result=None, stop=False):
        def f(*a, **k):
            seen.append((name, a, k))
            if stop:
                raise Stop
            return result
        return f
    calls = {}
    for cars in (True, False):
        seen = []
        monkeypatch.setattr(cli, "check_inputs", recorder("check_inputs", SimpleNamespace(ok=True, lines=[])))
        monkeypatch.setattr(cli, "RomSet", SimpleNamespace(from_zip=recorder("from_zip", "the set")))
        monkeypatch.setattr(cli, "tgp_budget", recorder("tgp_budget", 0))
        monkeypatch.setattr(cli, "build_all", recorder("build_all", (Built(), ["courses"])))
        monkeypatch.setattr(cli, "ten_course_set", recorder("ten_course_set", stop=True))
        monkeypatch.setattr(cli, "build_pack_set", recorder("build_pack_set", stop=True))
        with pytest.raises(Stop):
            cli.build(tmp_path, tmp_path / "saturn.cue", tmp_path / "out", cars=cars)
        calls[cars] = seen
    assert calls[True] == calls[False], calls
    assert [c[0] for c in calls[True]] == ["check_inputs", "from_zip", "tgp_budget", "build_all", "ten_course_set"], calls[True]
    assert not any("cars" in k for _, _, k in calls[True]), calls[True]


def test_pack_set_gives_pack_one_the_cars_never(monkeypatch):
    """`pack.pack_set` on pack 1 returns ten_course_set's set unchanged with `cars` True or False (install_cars never runs), and
    refuses a fixed car there (cars stage 2a: `--car`; stage 0 refused the spike's test hook, which pack_set no longer takes)."""
    monkeypatch.setattr("vrtools.arcade.tencourse.ten_course_set", lambda *a, **k: "pack one's set")
    assert packs.pack_set("rs", [], packs.SATURN, cars=True) == packs.pack_set("rs", [], packs.SATURN, cars=False) == "pack one's set"
    with pytest.raises(packs.PackError):
        packs.pack_set("rs", [], packs.SATURN, fixed_car=3)


def test_no_cars_on_pack_one_is_accepted_and_ignored(monkeypatch, tmp_path, capsys):
    """`vrtools build --pack saturn --no-cars` says the switch is read only for the PS2 courses' set and builds pack 1 (cli.build
    gets pack "saturn", which takes the path above whatever `cars` is)."""
    got = {}
    monkeypatch.setattr(cli, "build", lambda *a, **k: got.update(k) or 0)
    rc = cli.main(["build", "--pack", "saturn", "--no-cars", "--roms", str(tmp_path), "--saturn", str(tmp_path / "s.cue"),
                   "--out", str(tmp_path / "out")])
    assert rc == 0 and got["pack"] == "saturn" and got["cars"] is False, got
    assert "--no-cars is read only for the PS2 courses' set" in capsys.readouterr().out
