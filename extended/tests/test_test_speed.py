"""vr-complete (test speed): the narrow key of the course cache (precompute.source_closure) and the kept test sets
(pack_sets with $VR_TEST_SET_CACHE). No ROM and no build: a fake build stands in for cli.build."""
from __future__ import annotations

from pathlib import Path

import pytest

import vrtools
from tests import pack_sets
from vrtools.arcade import precompute


def _tree(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    return root


def test_the_closure_follows_absolute_relative_and_function_imports(tmp_path):
    root = _tree(tmp_path / "pkg", {
        "__init__.py": "",
        "a.py": "from . import b\ndef f():\n    from .sub import c\n",
        "b.py": "import pkg.sub.e as e\nimport os\n",
        "sub/__init__.py": "",
        "sub/c.py": "from ..d import thing\n",
        "sub/e.py": "",
        "d.py": "thing = 1\n",
        "not_imported.py": "import pkg.a\n",
    })
    got = {str(f.relative_to(root)) for f in precompute.source_closure(root, ["pkg.a"])}
    assert got == {"__init__.py", "a.py", "b.py", "sub/__init__.py", "sub/c.py", "sub/e.py", "d.py"}


def test_the_course_key_reads_the_conversion_and_not_the_rest_of_the_builder():
    root = Path(vrtools.__file__).resolve().parent
    got = {str(f.relative_to(root)) for f in precompute.source_closure(root, precompute.CONVERSION_MODULES)}
    for needed in ("__init__.py", "arcade/__init__.py", "arcade/precompute.py", "arcade/tencourse.py", "arcade/romset.py",
                   "convert/geometry.py", "convert/collision.py", "convert/backdrop.py"):
        assert needed in got
    for other in ("cli.py", "arcade/cardir.py", "arcade/pack.py"):
        assert other not in got
    assert precompute.code_id() != precompute.code_id(None)


@pytest.fixture
def fake_build(monkeypatch, tmp_path):
    """pack_sets with empty session stores, the cache in a temporary folder and a counted fake `_build`."""
    monkeypatch.setattr(pack_sets, "_SETS", {})
    monkeypatch.setattr(pack_sets, "_LAYOUTS", {})
    monkeypatch.setenv(pack_sets.CACHE_ENV, str(tmp_path / "cache"))
    calls = []

    def build(key, name, romset_zip, tmp_path_factory, *rest, **kw):
        out = tmp_path_factory.mktemp(f"pack_{key}")
        (out / "vr.zip").write_text(f"set {key} {len(calls)}")
        pack_sets._LAYOUTS[key] = ("layout", key)
        pack_sets._SETS[key] = out
        calls.append(key)
    monkeypatch.setattr(pack_sets, "_build", build)
    roms = tmp_path / "roms"
    roms.mkdir()
    (roms / "vr.zip").write_text("rom")
    disc = tmp_path / "disc.iso"
    disc.write_text("disc")
    return calls, roms / "vr.zip", disc


def _new_session(monkeypatch):
    monkeypatch.setattr(pack_sets, "_SETS", {})
    monkeypatch.setattr(pack_sets, "_LAYOUTS", {})


def test_a_later_session_copies_the_kept_set_and_its_layout(fake_build, monkeypatch, tmp_path_factory):
    calls, rom, disc = fake_build
    first = pack_sets.built("ps2", rom, tmp_path_factory, ps2_disc=disc)
    assert calls == ["ps2"]
    _new_session(monkeypatch)
    again = pack_sets.built("ps2", rom, tmp_path_factory, ps2_disc=disc)
    assert calls == ["ps2"]                                    # not built again
    assert again != first and (again / "vr.zip").read_text() == (first / "vr.zip").read_text()
    assert pack_sets.layout("ps2") == ("layout", "ps2")


def test_a_changed_input_or_switch_builds_again_and_keeps_only_the_newest(fake_build, monkeypatch, tmp_path_factory, tmp_path):
    calls, rom, disc = fake_build
    pack_sets.built("ps2", rom, tmp_path_factory, ps2_disc=disc)
    _new_session(monkeypatch)
    monkeypatch.setenv("VR_POLY_BYTES", "0x2000000")
    pack_sets.built("ps2", rom, tmp_path_factory, ps2_disc=disc)
    _new_session(monkeypatch)
    rom.write_text("another rom")
    pack_sets.built("ps2", rom, tmp_path_factory, ps2_disc=disc)
    _new_session(monkeypatch)
    monkeypatch.setenv("VR_BUILD_JOBS", "1")                  # not in the key
    pack_sets.built("ps2", rom, tmp_path_factory, ps2_disc=disc)
    assert calls == ["ps2", "ps2", "ps2"]
    assert len(list((tmp_path / "cache" / "ps2").iterdir())) == 1


def test_no_cache_folder_means_a_build_each_session(fake_build, monkeypatch, tmp_path_factory, tmp_path):
    calls, rom, disc = fake_build
    monkeypatch.delenv(pack_sets.CACHE_ENV)
    pack_sets.built("ps2", rom, tmp_path_factory, ps2_disc=disc)
    _new_session(monkeypatch)
    pack_sets.built("ps2", rom, tmp_path_factory, ps2_disc=disc)
    assert calls == ["ps2", "ps2"]
    assert not (tmp_path / "cache").exists()


def test_a_damaged_entry_is_built_again(fake_build, monkeypatch, tmp_path_factory, tmp_path):
    calls, rom, disc = fake_build
    pack_sets.built("ps2", rom, tmp_path_factory, ps2_disc=disc)
    for f in (tmp_path / "cache" / "ps2").rglob("layout.pickle"):
        f.write_bytes(b"not a pickle")
    _new_session(monkeypatch)
    pack_sets.built("ps2", rom, tmp_path_factory, ps2_disc=disc)
    assert calls == ["ps2", "ps2"]
