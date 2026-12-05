"""The PS2 Tracks set with and without the cars, at build level (no MAME): the tree's `--no-cars` build is the released v0.5 set
member for member (cars stage 0's identity; the final fix wave moved it here from tests/test_cars_polyram.py, whose MAME-only
fixture skipped it), and the normal build differs from the `--no-cars` build only inside what the cars install declares (the
whole-branch review's M5): the blocks and sites of cars/layout.py's table (`layout.tables()`), CAR SELECT's two sites
(`screen.sites`) and the places of the weather's code the driving rewrites in place (`driving.spans`); every other byte of every
member is v0.5's (no course byte, no wall, no contact point, nothing of the polygon ROM moves). Needs VR_ROMDIR, VR_PS2_DISC and
VR_V05_PS2_SET (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1)."""
import dataclasses
import os
import zipfile

import pytest

DISC = os.environ.get("VR_PS2_DISC")


@pytest.fixture(scope="module")
def sets(tmp_path_factory):
    """(the cars build's folder, the --no-cars build's), built from the tree once a session (tests/pack_sets.py). Linked play A1: the
    cars build is the --no-link one (the cars and no link layer), so that "the cars change only what they declare" compares the cars
    alone, as before the layer existed (the standard build adds the link layer after the cars; tests/test_link_sets_build.py proves the
    layer against this same --no-link build)."""
    from tests.pack_sets import built
    from tests.reference_sets import required_ps2_disc, required_romset_zip
    required_ps2_disc()
    zip_ = required_romset_zip()
    return (built("ps2", zip_, tmp_path_factory, ps2_disc=DISC, link=False),
            built("ps2", zip_, tmp_path_factory, ps2_disc=DISC, cars=False))


def _members(folder) -> dict[str, dict[str, bytes]]:
    from vrtools.cli import EXTRA_ZIPS
    out = {}
    for name in ("vr.zip", *EXTRA_ZIPS):
        with zipfile.ZipFile(folder / name) as z:
            out[name] = {i.filename: z.read(i) for i in z.infolist()}
    return out


def test_cars_false_is_v05_member_for_member(sets):
    """The tree's pack 2 built with `cars=False` is the v0.5 PS2 Tracks set (VR_V05_PS2_SET), member for member: every member
    of vr.zip and the two extra zips the same bytes."""
    from tests.reference_sets import reference_set
    ours, ref = _members(sets[1]), _members(reference_set("VR_V05_PS2_SET"))
    assert sorted(ours) == sorted(ref)
    for name in ours:
        assert sorted(ours[name]) == sorted(ref[name]), (name, sorted(ours[name]), sorted(ref[name]))
        differ = [m for m in ours[name] if ours[name][m] != ref[name][m]]
        assert differ == [], (name, "members that differ", differ)


def _declared(rs) -> dict[str, list[tuple[int, int, str]]]:
    """memory -> [(start, end, name)] (indices into the RomSet's region of that name) of everything the cars install declares it
    writes, on `rs` (the set before the install: the --no-cars build)."""
    from vrtools.arcade.cars import driving, layout, screen
    from vrtools.arcade.pack import PS2, pack_tunes
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
    base = {"program": V60_PROGRAM, "boot": V60_BOOT, "data": 0}
    out: dict[str, list[tuple[int, int, str]]] = {}
    for b in layout.tables():
        if b.space in ("ram", "polygon ram"):
            continue
        memory, start, end = layout._span(b)
        out.setdefault(memory, []).append((start - base[memory], end - base[memory], b.name))
    for s in screen.sites(rs):
        out.setdefault("program", []).append((s.addr - V60_PROGRAM, s.addr - V60_PROGRAM + len(s.old), s.name))
    lay = driving.lay_out(rs, tune=pack_tunes(PS2).handling)
    for name, memory, start, end in driving.spans(rs, lay):
        out.setdefault(memory, []).append((start - base[memory], end - base[memory], name))
    return out


def _runs(a: bytes, b: bytes) -> list[tuple[int, int]]:
    out, start = [], None
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y and start is None:
            start = i
        elif x == y and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(a)))
    return out


def test_the_cars_change_only_what_they_declare(sets, record_property):
    """Every region of the ROM set (program, boot, data, polygons and the rest) and every other member of the three zips: the normal
    build's bytes are the --no-cars build's except inside the declared places (`_declared`); and the install did write: the cars'
    program block, payload and colours, both hooks and CAR SELECT's block differ."""
    from vrtools.arcade.romset import RomSet
    normal, nocars = sets
    a, b = RomSet.from_zip(nocars / "vr.zip", verify=False), RomSet.from_zip(normal / "vr.zip", verify=False)
    declared = _declared(a)
    outside, touched = {}, set()
    for f in dataclasses.fields(a):
        x, y = getattr(a, f.name), getattr(b, f.name)
        if not isinstance(x, (bytes, bytearray)):
            continue
        assert len(x) == len(y), (f.name, len(x), len(y))
        for s, e in _runs(x, y):
            inside = [n for lo, hi, n in declared.get(f.name, []) if lo <= s and e <= hi]
            if inside:
                touched.update(inside)
            else:
                outside.setdefault(f.name, []).append((hex(s), e - s))
    record_property("touched", sorted(touched))
    assert outside == {}, ("bytes changed outside what the cars declare (region: (index, length))", outside)
    assert {"cars program", "cars payload", "cars colours", "the list submit call", "the load's submit call", "cars screen"} <= touched
    ma, mb = _members(nocars), _members(normal)
    regions = set(a.to_files())
    assert sorted(ma) == sorted(mb)
    for name in ma:
        assert sorted(ma[name]) == sorted(mb[name]), name
        other = [m for m in ma[name] if m.split("/")[-1] not in regions and ma[name][m] != mb[name][m]]
        assert other == [], (name, "members outside the ROM set's regions that differ", other)
