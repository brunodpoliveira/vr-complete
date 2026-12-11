"""Linked play, stage A0: the PS2 Tracks set built with `--no-link` is the released v0.6.1 PS2 Tracks set but for the cars layer's own
changes since (design section 4: the released second set stays buildable). At build level, no MAME. Needs VR_ROMDIR, VR_PS2_DISC
and VR_V061_PS2_SET (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1)."""
import os

from tests.pack_sets import built
from tests.reference_sets import reference_set, required_ps2_disc, required_romset_zip
from tests.test_cars_sets_build import _members

DISC = os.environ.get("VR_PS2_DISC")
# The cars layer's declared places the linked car colours (docs/superpowers/plans/2026-12-06-linked-car-colours.md) changed in every
# build, --no-link included ([V] the suite fix, 7 Dec: the --no-link build against VR_V061_PS2_SET): the eight colours' body and
# cockpit lists ("cars colours", "cars colours 2", the room past the shrunk "cars field"); the human rows, the colour-body table and
# a_load's search ("cars program", whose records and routines therefore moved); and the words that name what moved: CAR SELECT's
# record pointers ("cars screen", 16 bytes), the hooks' two calls in the boot ROM and the two tails that jump into the cars program
LINKED_COLOURS_PLACES = {"cars program", "cars colours", "cars colours 2", "cars screen", "the list submit call",
                         "the load's submit call", "dirclear's tail", "bankdemo's jmp"}


def test_no_link_is_v061_but_inside_the_cars_layer(tmp_path_factory, record_property):
    """Until the linked car colours the --no-link build was v0.6.1's bytes member for member. That branch changed the cars layer of
    every build (the colour lists in eight colours, "cars colours 2", "cars field" shrunk to make room, the human rows and the
    colour-body table, a_load's search), so v0.6.1 is now matched everywhere else (the suite fix, 7 Dec): the same zips and members;
    every member outside the ROM set's regions and every member of the two extra zips the same bytes; in every region of the ROM set
    (program, boot, data, polygons and the rest) every byte that differs lies inside a block or site the cars install declares
    (tests/test_cars_sets_build.py's `_declared`, read on the --no-cars build as there), and the places that differ are exactly those
    the colours changed (LINKED_COLOURS_PLACES)."""
    import dataclasses

    from tests.test_cars_sets_build import _declared, _runs
    from vrtools.arcade.romset import RomSet
    required_ps2_disc()
    zip_ = required_romset_zip()
    nolink, ref_dir = built("ps2", zip_, tmp_path_factory, ps2_disc=DISC, link=False), reference_set("VR_V061_PS2_SET")
    ours, ref = _members(nolink), _members(ref_dir)                     # {zip: {member: bytes}}
    assert sorted(ours) == sorted(ref)
    a, b = RomSet.from_zip(ref_dir / "vr.zip", verify=False), RomSet.from_zip(nolink / "vr.zip", verify=False)
    regions = set(a.to_files())
    for name in ours:
        assert sorted(ours[name]) == sorted(ref[name]), (name, sorted(ours[name]), sorted(ref[name]))
        other = [m for m in ours[name] if (name != "vr.zip" or m.split("/")[-1] not in regions) and ours[name][m] != ref[name][m]]
        assert other == [], (name, "members outside the ROM set's regions that differ", other)
    declared = _declared(RomSet.from_zip(built("ps2", zip_, tmp_path_factory, ps2_disc=DISC, cars=False) / "vr.zip", verify=False))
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
    assert outside == {}, ("bytes differ from v0.6.1 outside what the cars declare (region: (index, length))", outside)
    assert touched == LINKED_COLOURS_PLACES, ("the declared places that differ from v0.6.1", sorted(touched))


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
