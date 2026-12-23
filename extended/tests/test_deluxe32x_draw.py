"""vr-complete (GitHub issue 8, report 5): how the faces of a 32X course are drawn in the arcade.

- A face that lies on a face that the 32X draws before it (a road line on its road face) is cut into one piece on each
  face under it (`deluxe32x.cut_on_faces`). Before, a line that crossed the edge of its road face sorted behind the next
  road face for some places of the camera: lines that flickered.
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
from vrtools.convert.geometry import UNLIT, WorldQuad, assign_colours

ROAD, LINE = D.SORT_RANK[8], D.SORT_RANK[4]


def _square(x0, z0, x1, z1, y=0.0):
    return np.array([(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], dtype=float)


def _inside(p, q):
    """Each corner of `p` strictly inside the rectangle `q` (level, axis-aligned)."""
    (x0, z0), (x1, z1) = q[:, [0, 2]].min(0), q[:, [0, 2]].max(0)
    return all(x0 < x < x1 and z0 < z < z1 for x, _, z in p)


def test_a_line_over_two_road_faces_is_cut_into_one_piece_on_each():
    roads = [(_square(0, 0, 10, 10), 9, ROAD), (_square(0, 10, 10, 20), 9, ROAD)]
    line = (_square(4, 6, 6, 14), 27, LINE)                       # from the first road face into the second
    out, cut = D.cut_on_faces(roads + [line])
    assert cut == 1
    pieces = [p for p, entry in out if entry == 27]
    assert len(pieces) == 2
    for piece, (road, _, _) in zip(sorted(pieces, key=lambda p: p[:, 2].mean()), roads):
        assert _inside(piece, road)
    # so for each place of the camera, the farthest corner of a piece is nearer than the farthest corner of its road face
    for eye in ((5, 3, -30), (5, 3, 50), (-20, 4, 10), (40, 2, 15)):
        for piece, (road, _, _) in zip(sorted(pieces, key=lambda p: p[:, 2].mean()), roads):
            far = lambda p: max(math.dist(eye, c) for c in p)
            assert far(piece) < far(road)
    assert sum(len(p) for p, entry in out if entry == 9) == 8      # the road faces stay as they are


def test_a_face_that_is_not_on_faces_drawn_before_it_stays_whole():
    road = (_square(0, 0, 10, 10), 9, ROAD)
    over_the_edge = (_square(8, 4, 14, 6), 27, LINE)              # a third of it over no road
    above = (_square(2, 2, 4, 4, y=1.0), 27, LINE)                # not in the plane of the road
    under = (_square(2, 6, 4, 8), 13, D.SORT_RANK[10])            # drawn before the road on the 32X
    out, cut = D.cut_on_faces([road, over_the_edge, above, under])
    assert cut == 0
    assert [len(p) for p, _ in out] == [4, 4, 4, 4]


def test_an_unlit_face_has_a_colour_word_of_its_own():
    from vrtools.arcade.colours import rgb555_word

    class Palette:
        entries = [rgb555_word(0, 0, 0)] * 5 + [rgb555_word(200, 200, 200)] + [rgb555_word(0, 0, 0)] * 0x3fa
    q = ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))
    quads, words = assign_colours([WorldQuad(q, (200, 200, 200)), WorldQuad(q, (200, 200, 200), unlit=True)], Palette(), 100)
    assert sorted(words.values()) == [5, 5 | UNLIT]
    assert [qd.tex_adr for qd in quads] == [100, 101]
    assert UNLIT == 0x800                                         # mode 2: flat in model1_video.cpp (mode 1 blinks, mode 3 is two times as bright)


@pytest.fixture(scope="module")
def sand_park():
    d = os.environ.get("VR_32X_DIR")
    path = Path(d) / "Virtua Racing Deluxe (Japan).32x" if d else None
    if path is None or not path.is_file():
        pytest.skip("set VR_32X_DIR to a folder with the Japan ROM of Virtua Racing Deluxe")
    return D.course_source(D.load(path), "SAND PARK")


def test_the_road_lines_of_sand_park_are_cut_on_their_road_faces(sand_park):
    assert sand_park.deluxe_report["faces_cut_on_faces"] > 1000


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
