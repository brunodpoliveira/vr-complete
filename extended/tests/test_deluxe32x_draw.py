"""vr-complete (GitHub issue 8, report 5): how the faces of a 32X course are drawn in the arcade.

- Each face carries the sort rule of the 32X (`deluxe32x.sort_of`) in its colour word, and the program sorts it by that rule
  (model1_video.cpp, `flat_face_depth`). The arcade sorts each face by its farthest corner. With that rule, the sand covered
  the fences of Sand Park, and the road covered its lines.
- The faces of a 32X course are unlit (`geometry.UNLIT`): the 32X draws them in their palette colours, and the arcade's
  light made the buildings of Sand Park half as bright. The program draws a face of colour word mode 2 unlit in its palette
  colour as it is.
- The faces of a 32X course are not thinned: the thinning dropped the hatched line beside the pit lane of Sand Park.

The ROM tests need VR_32X_DIR (see test_deluxe32x_forks.py). Without it they skip."""
import math
import os
from pathlib import Path

import numpy as np
import pytest

from vrtools import deluxe32x as D
from vrtools.convert.geometry import SORT_SHIFT, UNLIT, WorldQuad, assign_colours


def test_the_sort_rule_comes_from_the_header_of_the_face():
    assert [D.sort_of(mode) for mode in (0, 2, 4, 6, 8, 10)] == [1, 2, 3, 4, 5, 6]
    assert D.sort_of(0x10 | 8 | 1) == 5                           # the other bits of the header do not change it


def test_an_unlit_face_has_a_colour_word_of_its_own():
    from vrtools.arcade.colours import rgb555_word

    class Palette:
        entries = [rgb555_word(0, 0, 0)] * 5 + [rgb555_word(200, 200, 200)] + [rgb555_word(0, 0, 0)] * 0x3fa
    q = ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))
    faces = [WorldQuad(q, (200, 200, 200)), WorldQuad(q, (200, 200, 200), unlit=True), WorldQuad(q, (200, 200, 200), unlit=True, sort=5)]
    quads, words = assign_colours(faces, Palette(), 100)
    assert [words[k] for k in sorted(words)] == [5, 5 | UNLIT, 5 | UNLIT | 5 << SORT_SHIFT]
    assert [qd.tex_adr for qd in quads] == [100, 101, 102]
    assert UNLIT == 0x800                                         # mode 2: flat in model1_video.cpp (mode 1 blinks, mode 3 is two times as bright)


@pytest.fixture(scope="module")
def sand_park():
    d = os.environ.get("VR_32X_DIR")
    path = Path(d) / "Virtua Racing Deluxe (Japan).32x" if d else None
    if path is None or not path.is_file():
        pytest.skip("set VR_32X_DIR to a folder with the Japan ROM of Virtua Racing Deluxe")
    return D.course_source(D.load(path), "SAND PARK")


@pytest.mark.parametrize("near_detail", [None, 120.0])           # (a plan can ask for finer faces near the track: a 32X course has none)
def test_each_face_of_sand_park_is_whole_and_has_its_sort_rule(sand_park, near_detail):
    from vrtools.convert import ps2course as PC
    conv = PC.convert(sand_park, sand_park.arcade_frame(PC.Frame(0.0, 0.0, 0.0)), near_detail=near_detail)
    assert len(conv.scenery) == sand_park.deluxe_report["faces"] == len(sand_park.whole_faces) > 5000
    assert {q.sort for q in conv.scenery} <= {1, 2, 3, 4, 5, 6}
    # the level faces with a bias are the road and the sand: a fence (grey, upright) has none
    biased = sum(q.sort >= 4 for q in conv.scenery)
    assert 1000 < biased < 3000
    assert any(len(set(q.p)) == 3 for q in conv.scenery) and any(len(set(q.p)) == 4 for q in conv.scenery)


def test_the_scenery_of_sand_park_is_unlit_and_keeps_the_hatched_line(sand_park):
    from vrtools.convert import ps2course as PC
    frame = sand_park.arcade_frame(PC.Frame(0.0, 0.0, 0.0))
    conv = PC.convert(sand_park, frame)
    assert conv.scenery and all(q.unlit for q in conv.scenery)
    assert conv.report["scenery_thinned"] == 0
    # the hatched line: black faces on the outer edge of the pit lane, 50 to 65 units right of the line at road points 4 to 14
    line = np.asarray(conv.centreline)
    hatched = []
    for q in conv.scenery:
        if q.rgb == (0, 0, 0):
            x, z = sum(p[0] for p in q.p) / 4, sum(p[2] for p in q.p) / 4
            k = int(np.argmin(np.hypot(line[:, 0] - x, line[:, 1] - z)))
            if 4 <= k <= 14 and 50 <= math.dist(line[k], (x, z)) <= 65:
                hatched.append(q)
    assert len(hatched) >= 10
