"""vr-complete (GitHub issue 8, report 5): how the faces of a 32X course are drawn in the arcade.

- Each face carries the sort rule of the 32X (`deluxe32x.sort_of`) in its colour word, and the program sorts it by that rule
  (model1_video.cpp, `flat_face_depth`). The arcade sorts each face by its farthest corner. With that rule, the sand covered
  the fences of Sand Park, and the road covered its lines.
- The faces of a 32X course are unlit (`geometry.UNLIT`): the 32X draws them in their palette colours, and the arcade's
  light made the buildings of Sand Park half as bright. The program draws a face of colour word mode 2 unlit in its palette
  colour as it is.
- A line on a road face with the same sort rule has a rule of its own, 1/8 unit nearer (`deluxe32x.faces_on_faces`, GitHub
  issue 11). With the rule of the 32X alone, the rounding of the corners put it behind the road in some directions.
- A long road face with the average depth as its rule takes the rule of the road next to it (`deluxe32x.long_road_faces`, GitHub
  issue 11). In reverse, it covered the arrow signs in front of it.
- Each face is seen from one side or from both, as its header says (`deluxe32x.ONE_SIDED`, report 6). With each face
  one-sided, the windows of far walls and the high road from below went away.
- The C.P. gantries stand on the yellow lines of the road (`deluxe32x.split_line`, report 6).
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


def test_a_line_on_a_road_face_has_a_rule_of_its_own():
    def level(x0, z0, x1, z1, y=0.0):
        return [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
    road, line = level(0, 0, 18, 14), level(2, 0, 2.3, 14.03)      # (the line ends one rounding step past the edge)
    on = lambda *faces: D.faces_on_faces(list(faces))
    assert on((road, 3, 1), (line, 3, 1)) == {1}
    assert on((road, 3, 1), (line[::-1], 3, 1)) == {1}             # the winding of the two does not matter
    assert on((line, 3, 1), (road, 3, 1)) == set()                 # the ROM draws the road after it: not a line on the road
    assert on((line, 3, 2), (road, 3, 1)) == {0}                   # (two pieces have no order between them)
    assert on((road, 5, 1), (line, 3, 1)) == set()                 # a road with a bias is always behind its lines
    assert on((road, 3, 1), (line, 1, 1)) == set()
    assert on((road, 3, 1), (level(2, 0, 2.3, 28), 3, 1)) == set()          # it goes on over the next road face
    assert on((road, 3, 1), (level(2, 0, 2.3, 14, y=1.0), 3, 1)) == set()   # above the road
    assert on((road, 3, 1), ([(2, 0, 5), (2.3, 0, 5), (2.3, 3, 5), (2, 3, 5)], 3, 1)) == set()      # a post on the road


def test_a_long_road_face_takes_the_rule_of_the_road_next_to_it():
    def level(x0, z0, x1, z1, y=0.0):
        return [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
    road, long = level(0, 0, 10, 20), level(10, 0, 90, 20)
    assert D.long_road_faces([(road, 5), (long, 1)]) == {1}
    assert D.long_road_faces([(road, 5), (long[::-1], 1)]) == {1}               # the winding does not matter
    assert D.long_road_faces([(road, 5), (long, 1), (level(90, 0, 170, 20), 1)]) == {1, 2}      # the next one, by the first
    assert D.long_road_faces([(road, 5), (long, 3)]) == set()                   # another rule stays
    assert D.long_road_faces([(road, 3), (long, 1)]) == set()                   # no road next to it: a roof stays
    assert D.long_road_faces([(road, 5), (level(10, 0, 50, 20), 1)]) == set()   # a short face stays
    assert D.long_road_faces([(road, 5), (level(10, 0, 90, 20, y=2.0), 1)]) == set()            # above the road
    assert D.long_road_faces([(road, 5), ([(10, 0, 0), (90, 0, 0), (90, 9, 0), (10, 9, 0)], 1)]) == set()       # a wall
    assert D.long_road_faces([(road, 5), (level(10, 20, 90, 40), 1)]) == set()  # only a corner on the road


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


def test_a_two_sided_face_is_encoded_two_sided_and_is_not_merged():
    from vrtools.convert.ps2course import merge_coplanar
    left = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0))
    right = ((1, 0, 0), (2, 0, 0), (2, 1, 0), (1, 1, 0))
    walls = [WorldQuad(p, (200, 200, 200), unlit=True, sort=1) for p in (left, right)]
    assert merge_coplanar(walls) == (walls, 0)                    # (merged, a wall lost its flat colour and its sort rule)
    assert merge_coplanar([WorldQuad(q.p, q.rgb) for q in walls])[1] == 1


def test_a_split_line_is_the_edge_where_the_road_of_its_section_starts():
    def road(section, z0, z1, timing=0, surface=1, x0=-240.0, x1=240.0):
        corners = ((x0, 0.0, z0), (x1, 0.0, z0), (x1, 0.0, z1), (x0, 0.0, z1))
        return D.RoadPolygon(corners, surface, timing, 0, 0, section, 0)
    polygons = [road(4, 0, 160), road(5, 160, 320, 2), road(5, 160, 320, 2, 2, 240.0, 400.0), road(6, 320, 480)]
    assert D.split_line(polygons, 5, 2) == ((-15.0, 10.0), (15.0, 10.0))        # (the verge, surface 2, is not a part of it)
    with pytest.raises(D.DeluxeError):
        D.split_line(polygons[1:], 5, 2)


def test_a_gantry_stands_on_its_split_line_and_square_to_it():
    from vrtools.arcade.ps2entry import gantry_places

    class Frame:
        pts = staticmethod(np.asarray)
    line = [(0.0, 10.0 * k) for k in range(20)] + [(50.0, 190.0 - 10.0 * k) for k in range(20)]
    lines = [np.array([(-15.0, 0.0, 47.0), (15.0, 0.0, 53.0)]), np.array([(-15.0, 0.0, 90.0), (15.0, 0.0, 90.0)][::-1])]
    (mid, (dx, dz), half), (_, back, _) = gantry_places(lines, Frame, line, (0, 5, 9))
    assert mid == (0.0, 50.0) and half == pytest.approx(math.hypot(30, 6) / 2)
    assert dz > 0.9 and 30 * dx + 6 * dz == pytest.approx(0)
    assert back == pytest.approx((0.0, 1.0))                      # the direction of travel, for each order of the two ends


@pytest.fixture(scope="module")
def sand_park():
    return rom_course("SAND PARK")


def rom_course(name):
    d = os.environ.get("VR_32X_DIR")
    path = Path(d) / "Virtua Racing Deluxe (Japan).32x" if d else None
    if path is None or not path.is_file():
        pytest.skip("set VR_32X_DIR to a folder with the Japan ROM of Virtua Racing Deluxe")
    return D.course_source(D.load(path), name)


@pytest.fixture(scope="module")
def highland():
    return rom_course("HIGHLAND")


def yellow_lines(conv, course, frame):
    """For each split line of `course`, the yellow faces along it: the distances of their corners from it."""
    out = []
    for ends in course.gate_lines:
        a, b = (np.array(p)[[0, 2]] for p in frame.pts(ends))
        u = (b - a) / np.linalg.norm(b - a)
        found = []
        for q in conv.scenery:
            p = np.array(q.p)[:, [0, 2]] - a
            along, off = p @ u, p @ np.array([-u[1], u[0]])
            if q.rgb[0] > 180 and q.rgb[1] > 130 and q.rgb[2] < 90 and np.ptp(along) > 25 and np.abs(off).max() < 4 and np.abs(along - 15).max() < 45:
                found.append(np.abs(off))
        out.append(found)
    return out


@pytest.mark.parametrize("name, both", [("highland", 2428), ("sand_park", 2701)])
def test_a_course_has_faces_of_one_side_and_of_two_and_its_gates_on_the_yellow_lines(request, name, both):
    from vrtools.convert import ps2course as PC
    course = request.getfixturevalue(name)
    frame = course.arcade_frame(PC.Frame(0.0, 0.0, 0.0))
    conv = PC.convert(course, frame)
    assert sum(not q.one_sided for q in conv.scenery) == both     # (the faces with no ONE_SIDED in their headers)
    assert sum(q.one_sided for q in conv.scenery) == len(course.whole_faces) - both
    assert len(course.gate_lines) == 2
    for ends, faces in zip(course.gate_lines, yellow_lines(conv, course, frame)):
        assert math.dist(ends[0][[0, 2]], ends[1][[0, 2]]) == pytest.approx(30, abs=0.1)
        assert faces and min(f.min() for f in faces) < 0.2        # a yellow line starts at the split line


def in_plan(face, point):
    """`point` lies in `face` (convex), seen from above."""
    edges, way = np.roll(face, -1, axis=0) - face, np.asarray(point) - face
    side = edges[:, 0] * way[:, 2] - edges[:, 2] * way[:, 0]
    return bool((side >= 0).all() or (side <= 0).all())


def test_no_road_face_of_highland_hides_its_lines(highland):
    """GitHub issue 11: the two white lines of a road segment went away when the car looked square to the end of the segment."""
    assert highland.deluxe_report["faces_on_faces"] == 62
    faces = [(np.array(corners), rgb, rule) for corners, rgb, rule, _ in highland.whole_faces]
    greys = [f for f in faces if f[2] == 3 and np.ptp(f[1]) == 0 and 49 < f[1][0] < 120 and np.ptp(f[0][:, 1]) < 2]
    marked = [f for f in faces if f[2] == D.SORT_ON_FACE and f[1] in ((213, 213, 213), (246, 205, 0))]
    assert len(marked) == 22
    yaw = np.radians(np.arange(0, 360, 0.25))
    ways = np.stack([np.cos(yaw), np.full(len(yaw), -0.12), np.sin(yaw)])
    tight = 0
    for p, _, _ in marked:
        under = [q for q, _, _ in greys if abs(q[:, 1].mean() - p[:, 1].mean()) < 1.5 and in_plan(q, p.mean(0))]
        assert under
        past = max(float(((p @ ways).max(0) - (q @ ways).max(0)).max()) for q in under)
        tight += past > 0                                         # with the rule of the 32X alone, the road can hide it
        assert past < 0.125                                       # with 1/8 unit nearer, it cannot
    assert tight >= 6


def test_only_highland_has_long_road_faces_with_the_average_rule(highland, sand_park):
    assert highland.deluxe_report["long_road_faces"] == 9
    assert sand_park.deluxe_report["long_road_faces"] == 0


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


@pytest.mark.parametrize("name", ["SAND PARK", "HIGHLAND"])
@pytest.mark.parametrize("rom", ["Japan", "USA"])
def test_the_race_starts_on_the_yellow_lines_and_the_start_gate_stands_over_them(name, rom):
    """GitHub issue 12: the line of a 32X course started at the first point of the racing line. The player waited there, 16 units
    past the yellow lines of Sand Park, and the START gate stood there too. In the 32X game the player waits on the lines, and
    the gate stands at their front."""
    from vrtools.arcade.ps2entry import start_place
    from vrtools.arcade.tgp import encode_quads
    from vrtools.convert import ps2course as PC
    path = Path(os.environ.get("VR_32X_DIR", "")) / f"Virtua Racing Deluxe ({rom}).32x"
    if not path.is_file():
        pytest.skip("set VR_32X_DIR to a folder with the two ROMs of Virtua Racing Deluxe")
    data = D.load(path)
    course = D.course_source(data, name)
    frame = course.arcade_frame(PC.Frame(0.0, 0.0, 0.0))
    place = lambda p: np.array(frame.pts(np.atleast_2d(p)))[0][[0, 2]]
    conv = PC.convert(course, frame)
    encode_quads(conv.collision.quads)                            # (it refuses a quad with no area: the cut of a verge made some)
    line = conv.centreline                                        # (the player starts at its point 0)
    (x, z), way, half = start_place(course.start_line, frame, line)
    way, gate = np.array(way), np.array((x, z))
    lines = []                                                    # the yellow lines: from their back to their front along the road
    for corners, rgb, _, _ in course.whole_faces:
        p = np.array(frame.pts(np.array(corners)))[:, [0, 2]] - gate
        if rgb[0] > 200 and rgb[1] > 120 and rgb[2] < 110 and np.abs(p @ way).max() < 14 and np.ptp(p @ [way[1], -way[0]]) > 20:
            lines.append(((p @ way).min(), (p @ way).max()))
    back, front = min(a for a, _ in lines), max(b for _, b in lines)
    assert -1.2 < front < 1.6                                     # the gate: at the front line (Highland has other lines in the USA ROM)
    x, _, z, _ = D.start_grid(data, name)[0]
    grid = place(-(np.array((x / D.LOGIC_UNITS, course.kit_origin[1], z / D.LOGIC_UNITS)) - course.kit_origin))
    start = np.array(line[0])
    assert np.abs((grid - start) @ way) < 2.0, (grid - start) @ way         # our start: the place of the 32X player along the road
    assert back - 2.0 < (start - gate) @ way < front + 2.0                  # ... on the yellow lines (a car is 4.5 units long)
    assert half == pytest.approx(19.0 if name == "SAND PARK" else 17.5, abs=1.0)
    from vrtools.arcade.gantry import ARCADE_POST, SOLID_LIST, SOLID_OBJECTS, wide_start_addresses
    from vrtools.arcade.ps2entry import widen_start
    from vrtools.arcade.spawn import CHECKPOINT_HANDLERS, MINIMAP, START_GANTRY, Entity
    ents = [Entity(0.0, 0.0, 0.0, 0, 0, h, 0xFDC033) for h in (MINIMAP, START_GANTRY)]
    ents += [Entity(0.0, 0.0, 0.0, 0, 0, h, o) for o, h in CHECKPOINT_HANDLERS.items()]
    new, (slot, post) = widen_start(ents, 1, half)
    assert new[0] == ents[0] and (new[1].objlist, new[1].handler) == wide_start_addresses(1) and slot == 1
    assert [(e.objlist, e.handler) for e in new[2:]] == [(SOLID_LIST if o == SOLID_OBJECTS else o, h) for o, h in CHECKPOINT_HANDLERS.items()]
    def ground(p):                                                # the tarmac quads under a point
        out = []
        for q, kind in zip(conv.collision.quads, conv.collision.surface):
            c = np.array(q.corners)[:, [0, 2]]
            e = np.roll(c, -1, 0) - c
            s = e[:, 0] * (p - c)[:, 1] - e[:, 1] * (p - c)[:, 0]
            s = s[np.hypot(*e.T) > 1e-6]
            if kind & 15 == 1 and ((s > 0).all() or (s < 0).all()):
                out.append(q)
        return out
    for side in (-1, 1):                                          # the arcade's posts would stand on the road, and the wide ones do not
        across = side * np.array((way[1], -way[0]))
        assert ground(gate + ARCADE_POST * across) and not ground(gate + post * across)
