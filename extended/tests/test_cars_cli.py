"""The cars' command line and build messages (the whole-branch review's M1 and I3): `--car` checked before anything is read (an
unknown name, with --no-cars, on the first set's pack, and the F-1, which the set built without --car already starts with); every
failure of the cars' conversion or installation names the way out (`--no-cars`, said once, after the failure), a failure of the
courses does not; the build report names each car's converted objects' digest and how the set's car is chosen. No MAME, no ROM,
no disc: the build path runs on stand-ins."""
import dataclasses
from types import SimpleNamespace

import pytest

from vrtools import cli
from vrtools.arcade import pack as packs
from vrtools.arcade.cars import NO_CARS


def _build(tmp_path, *argv):
    return cli.main(["build", "--roms", str(tmp_path / "roms"), "--out", str(tmp_path / "out"), "--ps2", str(tmp_path / "disc.cue"),
                     *argv])


@pytest.mark.parametrize("argv,said", [
    (["--pack", "ps2", "--car", "LANCIA"], "problem: no car 'LANCIA' (the cars: F-1, F-1 70'S, PROTOTYPE, COUPE, CLASSIC)"),
    (["--pack", "ps2", "--car", "COUPE", "--no-cars"], "problem: --car COUPE needs the PS2 courses' set with the cars (not --no-cars)"),
    (["--pack", "ps2", "--car", "F-1"], "problem: --car F-1: the set built without --car already starts with the F-1"),
    (["--pack", "ps2", "--car", "f-1"], "problem: --car f-1: the set built without --car already starts with the F-1"),
])
def test_a_car_the_build_cannot_fix_is_refused_before_anything_is_read(tmp_path, capsys, argv, said):
    """Refused with 1 and the reason, before the inputs are checked (the ROM folder, the disc and the output do not exist here: their
    check would say so first) and with nothing written."""
    rc = _build(tmp_path, *argv)
    out = capsys.readouterr().out
    assert rc == 1 and said in out, out
    assert "does not exist" not in out, out
    assert not (tmp_path / "out").exists()


def test_car_on_the_first_sets_pack_is_a_usage_error(tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["build", "--pack", "saturn", "--car", "COUPE", "--roms", str(tmp_path), "--saturn", str(tmp_path / "s.cue"),
                  "--out", str(tmp_path / "out")])
    assert e.value.code == 2
    assert "--car is the PS2 courses' set's (--pack ps2)" in capsys.readouterr().err


def test_the_help_offers_the_four_other_cars_only(capsys):
    with pytest.raises(SystemExit):
        cli.main(["build", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "every game starts with this car (\"F-1 70'S\", PROTOTYPE, COUPE, CLASSIC;" in text and "The F-1 is refused" in text, text


def _stand_ins(monkeypatch, build_pack=None, convert=None, pack_set=None):
    """The build path of `build_pack_set` for pack 2 on stand-ins up to the courses' build; `convert` (cars.convert_cars),
    `pack_set` replace the cars' steps."""
    monkeypatch.setattr(cli, "check_inputs", lambda *a, **k: SimpleNamespace(ok=True, lines=[]))
    monkeypatch.setattr(packs, "check_ps2", lambda *a, **k: ([], []))
    monkeypatch.setattr(cli.RomSet, "from_zip", staticmethod(lambda path: "the user's set"))
    monkeypatch.setattr(cli, "tgp_budget", lambda rs: 0)
    monkeypatch.setattr(cli, "write_backdrops", lambda out, converted: 0)   # (vr-complete, report 20: the band pictures)
    monkeypatch.setattr(packs, "build_pack", build_pack or (lambda *a, **k: ("the set", ["the courses"])))
    monkeypatch.setattr("vrtools.ps2.disc.Ps2Disc", lambda path: "the disc")
    monkeypatch.setattr("vrtools.arcade.cars.convert_cars", convert or (lambda disc, rs: "the cars"))
    monkeypatch.setattr("vrtools.arcade.cars.report_lines", lambda rs, cars, fixed: ["the cars' lines"])
    monkeypatch.setattr(packs, "pack_set", pack_set or (lambda *a, **k: pytest.fail("not reached in this test")))


def test_a_failure_of_the_cars_names_the_way_out_once(monkeypatch, tmp_path, capsys):
    """A conversion that fails (cars.CarsError from convert_cars) and an install that fails (from pack_set, which installs the cars
    last): "build failed: ..." then NO_CARS, once; 2; nothing written. A courses' failure (PatchError from the courses' build) says
    nothing of --no-cars."""
    from vrtools.arcade.cars import CarsError
    from vrtools.arcade.patch import PatchError

    def fail(exc):
        def f(*a, **k):
            raise exc
        return f
    out = tmp_path / "out"
    out.mkdir()
    for kind, kw in (("convert", {"convert": fail(CarsError("car 2 (PROTOTYPE) cannot be converted: the reason"))}),
                     ("install", {"pack_set": fail(CarsError("the cars' program block holds 9000 bytes, 8192 at most"))})):
        _stand_ins(monkeypatch, **kw)
        rc = cli.build_pack_set(tmp_path, None, out, "ps2", tmp_path / "disc.cue")
        lines = capsys.readouterr().out.splitlines()
        assert rc == 2, kind
        assert lines[-2].startswith("build failed: ") and lines[-1] == NO_CARS, (kind, lines)
        assert sum(NO_CARS in l for l in lines) == 1, (kind, lines)
        assert list(out.iterdir()) == [], kind
    _stand_ins(monkeypatch, build_pack=fail(PatchError("Island: its road does not fit")))
    rc = cli.build_pack_set(tmp_path, None, out, "ps2", tmp_path / "disc.cue")
    text = capsys.readouterr().out
    assert rc == 2 and "build failed: Island: its road does not fit" in text and "--no-cars" not in text, text


def test_the_install_wraps_every_failure_as_a_cars_failure(monkeypatch):
    """cars.install_cars: what the install refuses (PatchError) or anything it raises becomes a CarsError (a PatchError: the callers'
    catches still hold) with the message kept."""
    from vrtools.arcade import cars
    from vrtools.arcade.cars import CarsError, install
    from vrtools.arcade.patch import PatchError
    for exc, said in ((PatchError("a site holds other bytes"), "a site holds other bytes"),
                      (ZeroDivisionError("division by zero"), "ZeroDivisionError: division by zero")):
        def boom(*a, exc=exc, **k):
            raise exc
        monkeypatch.setattr(install, "install_cars", boom)
        with pytest.raises(CarsError, match=said) as e:
            cars.install_cars("rs", [])
        assert isinstance(e.value, PatchError)


@dataclasses.dataclass
class _Obj:
    poly: SimpleNamespace
    colours: dict


def _car(index, name, word=b"\x01\x02\x03\x04", colour=(10, 20, 30)):
    from vrtools.arcade.cars import install
    objs = {n: _Obj(SimpleNamespace(words=word * (k + 1)), {"player": (colour,), "shared": ((1, 2, 3),)})
            for k, n in enumerate(install.ORDER)}
    return SimpleNamespace(index=index, name=name, objects=objs)


def test_the_digest_follows_every_word_and_colour():
    """install.car_digest: a SHA-256 (64 hex digits), the same for the same car, another when one word or one colour differs;
    digest_lines one line a car, by index."""
    from vrtools.arcade.cars import install
    a = install.car_digest(_car(1, "A"))
    assert len(a) == 64 and int(a, 16) >= 0 and a == install.car_digest(_car(1, "A"))
    assert install.car_digest(_car(1, "A", word=b"\x01\x02\x03\x05")) != a
    assert install.car_digest(_car(1, "A", colour=(10, 20, 31))) != a
    lines = install.digest_lines([_car(2, "B"), _car(1, "A")])
    assert lines == [f"car 1 A: converted objects SHA-256 {a}", f"car 2 B: converted objects SHA-256 {install.car_digest(_car(2, 'B'))}"]


def test_the_report_says_how_the_car_is_chosen(monkeypatch):
    """cars.report_lines: the cockpit lines, a digest line a car, then the car: chosen on CAR SELECT, or fixed by --car NAME; a
    cockpit that cannot be placed is a CarsError."""
    from vrtools.arcade import cars
    from vrtools.arcade.cars import CarsError, install
    from vrtools.arcade.patch import PatchError
    monkeypatch.setattr(install, "cockpit_plan", lambda rs, c: "the plan")
    monkeypatch.setattr(install, "cockpit_lines", lambda plan, c: ["cockpit"])
    four = [_car(k, n) for k, n in enumerate(("F-1 70'S", "PROTOTYPE", "COUPE", "CLASSIC"), 1)]
    free = cars.report_lines("rs", four, None)
    assert free[0] == "cockpit" and len(free) == 6 and all("converted objects SHA-256" in l for l in free[1:5])
    assert free[5].startswith("the car: chosen on the CAR SELECT screen (no --car)"), free
    fixed = cars.report_lines("rs", four, 3)
    assert fixed[5].startswith("the car: fixed by --car COUPE: every game starts with car 3 COUPE"), fixed

    def no_place(rs, c):
        raise PatchError("the disc's cars cannot be placed")
    monkeypatch.setattr(install, "cockpit_plan", no_place)
    with pytest.raises(CarsError, match="cannot be placed"):
        cars.report_lines("rs", four, None)


def test_a_build_with_the_cars_writes_their_lines_in_the_report(monkeypatch, tmp_path):
    """The whole path of `build_pack_set` for pack 2 on stand-ins, to its report: the courses' report lines (tencourse's, not the
    cars' function of the same name) then the cars' lines (`cars.report_lines`), 0. The --no-cars build's report says it has none.
    The stand-in set carries a link signature in its program, as a built pack 2 set does, so the report's signature line is
    written from it (linked play A1)."""
    from vrtools.arcade.link import signature

    class Set:
        program = bytes(signature._at()) + signature.Signature(2, 1, 0x12345678).encode()

        def to_zip(self, path, source):
            path.write_bytes(b"a set")
    for cars, want in ((True, "the cars' lines"), (False, "the cars: none (--no-cars: the v0.5 PS2 Tracks set)")):
        _stand_ins(monkeypatch, pack_set=lambda *a, **k: Set())
        monkeypatch.setattr(cli, "report_lines", lambda *a, **k: ["the courses' lines"])
        monkeypatch.setattr(cli, "poly_budget", lambda rs: 0)
        monkeypatch.setattr(cli, "decode_directory", lambda rs: {})
        out = tmp_path / f"out{cars}"
        out.mkdir()
        assert cli.build_pack_set(tmp_path, None, out, "ps2", tmp_path / "disc.cue", cars=cars) == 0
        lines = (out / "build-report.txt").read_text().splitlines()
        assert "the courses' lines" in lines and want in lines, lines
        assert lines.index(want) > lines.index("the courses' lines"), lines
        assert "link signature: ps2 layer 1 checksum 12345678" in lines, lines
