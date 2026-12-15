"""Linked play, stage A0: the build switch `--no-link` (design section 4: only the standard build carries the link layer; a set built
with `--no-link`, `--no-cars`, `--no-weather`, `--car` or `--tune` has none). No MAME, no ROM, no build: the build path runs with
stand-ins, as tests/test_cars_switch.py's."""
import itertools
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
    """The stand-in pack_set's end of the build path (what follows writes files)."""


def test_pack_set_installs_the_link_last_and_only_on_the_standard_build(monkeypatch):
    """`pack.pack_set` calls `link.install_link` once, after `cars.install_cars`, exactly when the pack is PS2, `link`, `weather` and
    `cars` are true and no car is fixed; never otherwise."""
    import vrtools.arcade.cars as cars
    import vrtools.arcade.link as link
    seen = []
    monkeypatch.setattr("vrtools.arcade.tencourse.ten_course_set", lambda rs, *a, **k: seen.append("ten_course_set") or "built")
    monkeypatch.setattr(cars, "install_cars", lambda rs, *a, **k: seen.append(("install_cars", rs)) or "with the cars")
    monkeypatch.setattr(link, "install_link", lambda rs, *a, **k: seen.append(("install_link", rs, a, k)) or "with the link")
    for pack, on, weather, with_cars, fixed in itertools.product((packs.SATURN, packs.PS2), (True, False), (True, False),
                                                                  (True, False), (None, 3)):
        seen.clear()
        if fixed and (pack is not packs.PS2 or not with_cars):
            with pytest.raises(packs.PackError):
                packs.pack_set("rs", [], pack, weather=weather, cars=with_cars, arcade_cars=["cars"], fixed_car=fixed, link=on)
            continue
        got = packs.pack_set("rs", [], pack, weather=weather, cars=with_cars, arcade_cars=["cars"], fixed_car=fixed, link=on)
        standard = pack is packs.PS2 and on and weather and with_cars and fixed is None
        names = [s if isinstance(s, str) else s[0] for s in seen]
        case = (pack.name, on, weather, with_cars, fixed, names)
        if standard:
            assert names == ["ten_course_set", "install_cars", "install_link"], case
            assert seen[2][1] == "with the cars" and got == "with the link", case
        else:
            assert "install_link" not in names, case


def _stub_pack_build(monkeypatch, seen):
    """build_pack_set's steps replaced: the inputs' checks pass, nothing is read; pack_set records its arguments and stops."""
    def stop(*a, **k):
        seen.append(k)
        raise Stop
    monkeypatch.setattr(cli, "check_inputs", lambda *a, **k: SimpleNamespace(ok=True, lines=[]))
    monkeypatch.setattr(packs, "check_ps2", lambda *a, **k: ([], []))
    monkeypatch.setattr(cli, "RomSet", SimpleNamespace(from_zip=lambda *a, **k: "the set"))
    monkeypatch.setattr(cli, "tgp_budget", lambda *a, **k: 0)
    monkeypatch.setattr(packs, "build_pack", lambda *a, **k: ("built", ["courses"]))
    monkeypatch.setattr("vrtools.arcade.cars.convert_cars", lambda *a, **k: ["cars"])
    monkeypatch.setattr("vrtools.arcade.cars.report_lines", lambda *a, **k: [])
    monkeypatch.setattr("vrtools.ps2.disc.Ps2Disc", lambda *a, **k: "the disc")
    monkeypatch.setattr(packs, "pack_set", stop)


def test_a_tuned_build_carries_no_link(monkeypatch, tmp_path):
    """`cli.build_pack_set` passes `link=False` to pack_set when `tune` is given, and its own `link` otherwise."""
    seen = []
    _stub_pack_build(monkeypatch, seen)
    for tune, link, want in ((None, True, True), (None, False, False), ({"ISLAND": {"pace": 1.1}}, True, False)):
        seen.clear()
        with pytest.raises(Stop):
            cli.build_pack_set(tmp_path, None, tmp_path / "out", "ps2", tmp_path / "ps2.cue", tune, link=link)
        assert seen[0]["link"] is want, (tune, link, seen)


def test_no_link_reaches_the_pack_two_build(monkeypatch, tmp_path):
    """`vrtools build --pack ps2 --no-link` gives cli.build `link=False`; without the switch `link=True`."""
    for argv, want in ((["--no-link"], False), ([], True)):
        got = {}
        monkeypatch.setattr(cli, "build", lambda *a, **k: got.update(k) or 0)
        rc = cli.main(["build", "--pack", "ps2", *argv, "--roms", str(tmp_path), "--ps2", str(tmp_path / "p.cue"),
                       "--out", str(tmp_path / "out")])
        assert rc == 0 and got["pack"] == "ps2" and got["link"] is want, got


def test_no_link_on_pack_one_is_accepted_and_ignored(monkeypatch, tmp_path, capsys):
    """`vrtools build --pack saturn --no-link` says the switch is read only for the PS2 courses' set and builds pack 1 by the
    unchanged path: cli.build gets pack "saturn", and its pack 1 path makes the same calls with `link` True and False."""
    got = {}
    real_build = cli.build
    monkeypatch.setattr(cli, "build", lambda *a, **k: got.update(k) or 0)
    rc = cli.main(["build", "--pack", "saturn", "--no-link", "--roms", str(tmp_path), "--saturn", str(tmp_path / "s.cue"),
                   "--out", str(tmp_path / "out")])
    assert rc == 0 and got["pack"] == "saturn" and got["link"] is False, got
    assert "--no-link is read only for the PS2 courses' set" in capsys.readouterr().out
    monkeypatch.setattr(cli, "build", real_build)

    def recorder(name, result=None, stop=False):
        def f(*a, **k):
            seen.append((name, a, k))
            if stop:
                raise Stop
            return result
        return f
    calls = {}
    for link in (True, False):
        seen = []
        monkeypatch.setattr(cli, "check_inputs", recorder("check_inputs", SimpleNamespace(ok=True, lines=[])))
        monkeypatch.setattr(cli, "RomSet", SimpleNamespace(from_zip=recorder("from_zip", "the set")))
        monkeypatch.setattr(cli, "tgp_budget", recorder("tgp_budget", 0))
        monkeypatch.setattr(cli, "build_all", recorder("build_all", (Built(), ["courses"])))
        monkeypatch.setattr(cli, "ten_course_set", recorder("ten_course_set", stop=True))
        monkeypatch.setattr(cli, "build_pack_set", recorder("build_pack_set", stop=True))
        with pytest.raises(Stop):
            cli.build(tmp_path, tmp_path / "saturn.cue", tmp_path / "out", link=link)
        calls[link] = seen
    assert calls[True] == calls[False], calls
    assert [c[0] for c in calls[True]] == ["check_inputs", "from_zip", "tgp_budget", "build_all", "ten_course_set"], calls[True]
