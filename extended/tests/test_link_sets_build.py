"""Linked play, stage A0: the PS2 Tracks set built with `--no-link` is the released v0.6.1 PS2 Tracks set member for member (design
section 4: the released second set stays buildable). At build level, no MAME. Needs VR_ROMDIR, VR_PS2_DISC and VR_V061_PS2_SET
(skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1)."""
import os

from tests.pack_sets import built
from tests.reference_sets import reference_set, required_ps2_disc, required_romset_zip
from tests.test_cars_sets_build import _members

DISC = os.environ.get("VR_PS2_DISC")


def test_no_link_is_v061_member_for_member(tmp_path_factory):
    required_ps2_disc()
    ours = _members(built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, link=False))
    ref = _members(reference_set("VR_V061_PS2_SET"))                     # _members as tests/test_cars_sets_build.py's: {zip: {member: bytes}}
    assert sorted(ours) == sorted(ref)
    for name in ours:
        assert sorted(ours[name]) == sorted(ref[name]), (name, sorted(ours[name]), sorted(ref[name]))
        assert [m for m in ours[name] if ours[name][m] != ref[name][m]] == [], (name, "members that differ")


def test_the_link_layer_changes_only_what_it_declares(tmp_path_factory):
    """Stage A1 (the form of tests/test_cars_sets_build.py::test_the_cars_change_only_what_they_declare): every byte of every region
    of the ROM set and every other member of the three zips of the standard build is the --no-link build's except inside the blocks
    and sites of `link.layout.tables()`; and the blocks the layer names do differ (its program block and every in-place site)."""
    import dataclasses

    from tests.test_cars_sets_build import _runs
    from vrtools.arcade.link import layout
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
    required_ps2_disc()
    std = built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC)
    nolink = built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, link=False)
    a, b = RomSet.from_zip(nolink / "vr.zip", verify=False), RomSet.from_zip(std / "vr.zip", verify=False)
    base = {"program": V60_PROGRAM, "boot": V60_BOOT}
    declared = {}
    for blk in layout.tables():
        if blk.space != "ram":
            m = layout.ROM_OF[blk.space]
            declared.setdefault(m, []).append((blk.start - base[m], blk.start + blk.size - base[m], blk.name))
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
    assert outside == {}, ("bytes changed outside what the link layer declares (region: (index, length))", outside)
    assert {blk.name for blk in layout.tables() if blk.space != "ram"} == touched
    ma, mb = _members(nolink), _members(std)
    regions = set(a.to_files())
    assert sorted(ma) == sorted(mb)
    for name in ma:
        assert sorted(ma[name]) == sorted(mb[name]), name
        other = [m for m in ma[name] if m.split("/")[-1] not in regions and ma[name][m] != mb[name][m]]
        assert other == [], (name, "members outside the ROM set's regions that differ", other)
