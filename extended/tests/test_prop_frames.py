"""vr-complete (docs/STUDY-PROPS.md, section 8): the Saturn props that move by a change of mesh, and the program's table."""
from pathlib import Path

import pytest

from vrtools.arcade.patch import PatchError
from vrtools.arcade.propframes import PROP_FRAMES, PROP_FRAMES_BYTES, decode_table, encode_table, install_prop_frames
from vrtools.arcade.romset import RomSet
from vrtools.arcade.tencourse import load_saturn_course
from vrtools.convert.animated import FRAME_SETS, FrameSet, encode_animated, split_animated
from vrtools.convert.geometry import TILE_GRID


def test_pacific_coast_birds_leave_the_cells_with_their_four_frames(saturn_cue: Path):
    sat = load_saturn_course(saturn_cue, "PACCOAST/TRCKPACC")
    still, props = split_animated(sat, FRAME_SETS["PACIFIC COAST"])
    assert len(props) == 14                                          # three flocks: 3, 5 and 6 birds
    assert len(still.placements[4]) == len(sat.placements[4]) - 14
    assert all(p.mesh not in range(4) for p in still.placements[4])
    assert sorted({p.start for p in props}) == [0, 1, 2, 3]          # placements of meshes 1 to 3 start on their own frame
    assert [len(f) for f in props[0].frames] == [15, 15, 15, 7]      # wings down, level, up; the body alone
    assert sat.placements[4] is not still.placements[4] and len(sat.placements[4]) == 19   # the course itself is kept


def test_a_set_with_missing_meshes_is_baked_as_before(saturn_cue: Path):
    sat = load_saturn_course(saturn_cue, "PACCOAST/TRCKPACC")
    still, props = split_animated(sat, (FrameSet(0, 999),))
    assert props == [] and still is sat


def test_frames_with_the_same_colours_share_their_entries(saturn_cue: Path, romset_zip: Path):
    from vrtools.arcade.colours import palette_from_rom
    rs = RomSet.from_zip(romset_zip)
    sat = load_saturn_course(saturn_cue, "AMAZON00/TRCKAMAZ")
    _, props = split_animated(sat, FRAME_SETS["AMAZON FALLS"])
    animated, words, tex = encode_animated(props, TILE_GRID, palette_from_rom(rs, 0), 0x2000, 0x3000)
    assert len(animated) == 2 and all(len(objects) == 4 for _, _, _, objects in animated)
    starts = {t for _, _, _, objects in animated for _, _, t in objects}
    assert len(starts) == 1                                          # the two waterfalls have the same colours: one run
    assert tex == 0x2000 + len(words)


def test_the_table_reads_back_and_refuses_a_bad_prop(romset_zip: Path):
    rs = RomSet.from_zip(romset_zip)
    rs = rs.with_room(program=True)                                  # (the unified packs' program room: the block is there)
    courses = [(0x300000, ((12, 1, 4, ((0x10000, 0x2001), (0x10040, 0x2001))),)),
               (0x301400, ((200, 0, 6, ((0x20000, 0x2010),)), (201, 0, 6, ((0x20100, 0x2010),))))]
    out = install_prop_frames(rs, courses)
    assert decode_table(out) == courses
    assert decode_table(rs) == []
    assert install_prop_frames(rs, [(0x300000, ())]) is rs           # no props: nothing written
    with pytest.raises(PatchError):
        encode_table([(0x300000, ((12, 2, 4, ((0x10000, 0x2001), (0x10040, 0x2001))),))])   # first frame past the last
