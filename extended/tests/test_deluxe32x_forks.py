"""vr-complete (GitHub issue 8, report 3): the splits of the 32X courses (`deluxe32x.SPLIT_SECTIONS`) become forks of the
course. Highland has two islands. Sand Park has a shortcut across the middle, from its second split line to the main
section 172 (`deluxe32x.split_sections`): before, it was not ground, and a wall stood where it leaves the road. Report 5:
the pit lane of Sand Park beside the start is a fork too (`deluxe32x.PIT_LANE_FORKS`): before, a wall stood across each of
its ends.

The ROM tests need VR_32X_DIR: a folder with the Japan and the USA ROM of Virtua Racing Deluxe ("Virtua Racing Deluxe
(Japan).32x" and "Virtua Racing Deluxe (USA).32x"). Without it they skip."""
import os
from pathlib import Path

import numpy as np
import pytest

from vrtools import deluxe32x as D

ROM_NAMES = {"JAPAN": "Virtua Racing Deluxe (Japan).32x", "USA": "Virtua Racing Deluxe (USA).32x"}


@pytest.fixture(scope="module")
def roms():
    d = os.environ.get("VR_32X_DIR")
    paths = {v: Path(d) / n for v, n in ROM_NAMES.items()} if d else {}
    if not paths or not all(p.is_file() for p in paths.values()):
        pytest.skip("set VR_32X_DIR to a folder with the Japan and the USA ROM of Virtua Racing Deluxe")
    return {v: D.load(p) for v, p in paths.items()}


@pytest.fixture(scope="module")
def sand_park(roms):
    return D.course_source(roms["JAPAN"], "SAND PARK")


@pytest.mark.parametrize("rom, sections, mains", [("JAPAN", (198, 235), (135, 172)), ("USA", (191, 225), (131, 165))])
def test_the_shortcut_sections_are_one_branch_beside_the_main_route(roms, rom, sections, mains):
    centres, owner = D.course_sections(roms[rom], "SAND PARK")
    assert D.split_sections(roms[rom], "SAND PARK")[-1] == sections
    first, last = sections
    assert all(owner[k] != k for k in range(first, last + 1))
    assert sorted(owner[k] for k in range(first, last + 1)) == list(range(mains[0], mains[1] + 1))
    # in the order of their main sections, each section of the shortcut is near the one before it: one road, no jump
    chain = sorted(range(first, last + 1), key=lambda k: owner[k])
    steps = [np.hypot(*(np.array(centres[b]) - np.array(centres[a]))) / D.LOGIC_UNITS for a, b in zip(chain, chain[1:])]
    assert max(steps) < 60


@pytest.mark.parametrize("rom, sections", [("JAPAN", (236, 239)), ("USA", (226, 229))])
def test_the_sand_park_pit_lane_is_the_first_split(roms, rom, sections):
    """GitHub issue 8, report 5: the pit lane beside the main sections 3 to 6 is a split, before the shortcut."""
    _, owner = D.course_sections(roms[rom], "SAND PARK")
    splits = D.split_sections(roms[rom], "SAND PARK")
    assert len(splits) == 2 and splits[0] == sections
    assert [owner[k] for k in range(sections[0], sections[1] + 1)] == [3, 4, 5, 6]


def test_sand_park_has_the_pit_lane_and_the_shortcut_as_forks_of_road(roms, sand_park):
    report = sand_park.deluxe_report
    assert len(report["forks"]) == 2
    points, split, join = report["forks"][-1]
    assert 0 < split < join < report["line_points"]
    assert report["fork_road_triangles"] > 200
    assert report["road_polygons"] == len(D.road_polygons(roms["JAPAN"], "SAND PARK"))   # (the shortcut is ground now)
    assert report["line_points_off_the_ground"] == 0 and report["line_points_off_the_tarmac"] == 0


def test_the_shortcut_starts_at_the_second_split_line_and_is_the_shorter_way(roms, sand_park):
    report = sand_park.deluxe_report
    points, split, join = report["forks"][-1]
    centres, _ = D.course_sections(roms["JAPAN"], "SAND PARK")
    line = np.array([(x, z) for x, z, _ in D.racing_line(roms["JAPAN"], "SAND PARK")]) / D.LOGIC_UNITS
    # the racing line goes the long way round between the split and the join: the main sections 135 to 172
    main = sum(np.hypot(*(np.array(centres[k + 1]) - np.array(centres[k]))) for k in range(135, 172)) / D.LOGIC_UNITS
    assert points * 3 < main             # (the fork's line has a point each LINE_STEP: 299 points for 884 units)
    assert report["split_sections"][1] == 135
    assert len(line) == 198


def test_highland_keeps_its_two_island_forks(roms):
    assert D.split_sections(roms["USA"], "HIGHLAND") == D.SPLIT_SECTIONS["HIGHLAND"]
    report = D.course_source(roms["JAPAN"], "HIGHLAND").deluxe_report
    assert len(report["forks"]) == 2


def test_the_usa_rom_gives_a_shortcut_too(roms, sand_park):
    usa = D.course_source(roms["USA"], "SAND PARK").deluxe_report
    assert len(usa["forks"]) == 2 and usa["fork_road_triangles"] > 200
    assert usa["line_points_off_the_ground"] == 0 and usa["line_points_off_the_tarmac"] == 0


def test_the_quads_of_the_highland_forks_point_along_their_forks(roms):
    """GitHub issue 8, report 4 (Highland Reverse: the wrong-way warning beside the bridge): the first quads of the first fork
    were bands of 80 units along the road of the course, one 148 degrees off it. Each quad of a fork now points along its
    fork and is no longer than the bands of its fork (`ps2course._fork_bands`)."""
    from tests.test_fork import _fork_quads_off_their_line
    from vrtools.convert import ps2course as PC
    course = D.course_source(roms["JAPAN"], "HIGHLAND")
    conv = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    assert len(conv.fork.lines) == 2 and len(conv.fork.tarmac) > 30
    assert _fork_quads_off_their_line(conv) == []
    spans = [max(np.hypot(a[0] - b[0], a[2] - b[2]) for a in q.corners for b in q.corners) for q in conv.fork.tarmac]
    assert max(spans) < 40.0


def test_a_car_on_the_line_of_the_sand_park_pit_lane_meets_no_wall(roms, sand_park):
    """GitHub issue 8, report 5 (a crash at the right side of the building after the start line): each point of the line of
    the pit lane is on the tarmac of the collision, and in no wall quad. Before, no collision quad covered the lane, and a
    wall stood across each of its ends. The outer wall of the start straight stays (`ps2course.open_to_road`: a ground end
    at the end of the scan keeps its wall)."""
    from vrtools.convert import ps2course as PC
    from vrtools.convert.collision import _point_in_xz
    from vrtools.arcade.tgp import SURFACE_WALL
    conv = PC.convert(sand_park, sand_park.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    col = conv.collision
    walls = [q for q, s in zip(col.quads, col.surface) if s == SURFACE_WALL]
    tarmac = col.quads[:col.n_tarmac]
    lane = conv.fork.lines[0]
    assert len(conv.fork.lines) == 2 and 30 < len(lane) < 60
    inside = lambda q, x, z: _point_in_xz(q.corners, x, z)
    assert [p for p in lane if any(inside(w, *p) for w in walls)] == []
    assert [p for p in lane if not any(inside(t, *p) for t in tarmac)] == []
    # the start straight keeps a wall on its right side before the mouth of the lane (line point 5: the road is 53 units wide)
    line = np.asarray(conv.centreline)
    d = line[6] - line[4]
    d /= np.hypot(*d)
    right = [(line[5][0] + lat * d[1], line[5][1] - lat * d[0]) for lat in np.arange(40.0, 60.0, 0.5)]
    assert any(any(inside(w, x, z) for w in walls) for x, z in right)


def _floor_with_a_hole(gap: float):
    """A road floor of 60 by 60 units about (0, 0), in four quads that leave a square of `gap` units open in the middle."""
    from vrtools.convert.ps2course import _quad
    g = gap / 2

    def flat(x0, z0, x1, z1):
        return _quad([(x, 2.0 + 0.1 * z, z) for x, z in ((x0, z1), (x1, z1), (x1, z0), (x0, z0))], (0.0, 1.0))
    return [flat(-60, -60, -g, 60), flat(g, -60, 60, 60), flat(-g, -60, g, -g), flat(-g, g, g, 60)]


def test_a_closed_hole_at_the_end_of_a_fork_gets_a_quad():
    """GitHub issue 10: a hole in the floor at the end of a fork gets one quad, on the plane of the ground around it."""
    from vrtools.convert.ps2course import fork_floor
    line = np.array([(0.0, -200.0), (0.0, -100.0), (0.0, 0.0)])
    quads = fork_floor(_floor_with_a_hole(4.0), [], [line])
    assert len(quads) == 1
    xs, zs = [p[0] for p in quads[0].corners], [p[2] for p in quads[0].corners]
    assert min(xs) < -2 and max(xs) > 2 and min(zs) < -2 and max(zs) > 2 and max(xs) - min(xs) < 6 and max(zs) - min(zs) < 6
    assert all(abs(y - (2.0 + 0.1 * z)) < 0.02 for _, y, z in quads[0].corners)
    assert fork_floor(_floor_with_a_hole(0.0), [], [line]) == []                          # no hole, no quad
    assert fork_floor(_floor_with_a_hole(4.0), quads, [line]) == []                       # a wall there: not a hole


@pytest.mark.parametrize("name", ["SAND PARK", "HIGHLAND"])
def test_no_hole_in_the_floor_at_the_ends_of_the_forks(roms, name):
    """GitHub issue 10: the hole at the tip of the island of Sand Park turned the car around."""
    from vrtools.convert import ps2course as PC
    course = D.course_source(roms["JAPAN"], name)
    conv = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    col = conv.collision
    floor = [q for q, s in zip(col.quads, col.surface) if s != 5]
    walls = [q for q, s in zip(col.quads, col.surface) if s == 5]
    assert PC.fork_floor(floor, walls, conv.fork.lines) == []


def _strip(x0, x1, y=0.0, z0=0.0, z1=8.0, d=(0.0, 1.0)):
    from vrtools.convert.ps2course import _quad
    return _quad([(x0, y, z1), (x1, y, z1), (x1, y, z0), (x0, y, z0)], d)


def _span(q):
    xs = [c[0] for c in q.corners]
    return round(min(xs), 3), round(max(xs), 3)


def test_a_wall_strip_grows_away_from_the_road_where_there_is_room():
    """A car crossed the strip of 4 units on Sand Park Reverse: in the 32 frames after a hit the game does not test the walls
    (docs/ROADMAP.md). A strip becomes 12 units wide, or as wide as the ground behind it permits."""
    from vrtools.convert.ps2course import widen_walls
    road, right, left = _strip(-10.0, 10.0), _strip(10.0, 14.0), _strip(-14.0, -10.0)
    wide = widen_walls([right, left], [road])
    assert [_span(w) for w in wide] == [(10.0, 22.0), (-22.0, -10.0)]
    assert [w.attr for w in wide] == [right.attr, left.attr]                               # (the direction of the road)
    behind = _strip(18.5, 40.0)                                                            # another road at the same level
    assert _span(widen_walls([right], [road, behind])[0]) == (10.0, 18.0)
    assert _span(widen_walls([right], [road, _strip(14.0, 40.0)])[0]) == (10.0, 14.0)      # no room: as before
    assert _span(widen_walls([right], [road, _strip(14.0, 40.0, y=20.0)])[0]) == (10.0, 22.0)   # a bridge above does not count
    under = _strip(12.0, 40.0)                                                             # the strip is over that road before
    assert _span(widen_walls([right], [road, under])[0]) == (10.0, 14.0)
    other = _strip(17.0, 21.0, d=(0.0, -1.0))                                              # the wall of a road the other way
    assert _span(widen_walls([right, other], [road])[0]) == (10.0, 18.0)
    divider = _strip(-1.5, 1.5)                                                            # not a strip of the road's edge
    assert widen_walls([divider], [road]) == [divider]


@pytest.mark.parametrize("name, walls_least", [("SAND PARK", 1200), ("HIGHLAND", 800)])
def test_the_walls_of_the_32x_courses_are_wide_and_cover_no_more_road(roms, name, walls_least):
    """Each strip keeps its inner side, and no point of a road is in a wall that was not in one before."""
    from vrtools.arcade.ps2entry import has_split_lines
    from vrtools.convert import ps2course as PC
    from vrtools.convert.collision import _point_in_xz
    course = D.course_source(roms["JAPAN"], name)
    assert has_split_lines(course)                               # a 32X course gets the C.P. gantries, a custom track does not
    seen = []
    keep = PC.widen_walls

    def watch(walls, floor):
        seen.append((list(walls), list(floor), keep(walls, floor)))
        return seen[-1][2]
    PC.widen_walls = watch
    try:
        PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    finally:
        PC.widen_walls = keep
    (before, floor, after), = seen
    grown = [max(np.hypot(a[0] - b[0], a[2] - b[2]) for a, b in zip(p.corners, q.corners)) for p, q in zip(before, after)]
    assert sum(g > 7.9 for g in grown) > walls_least
    assert all(sum(a == b for a, b in zip(p.corners, q.corners)) >= 2 for p, q in zip(before, after))
    lo = np.array([np.min(q.corners, axis=0) for q in after])
    hi = np.array([np.max(q.corners, axis=0) for q in after])
    for f in floor:
        c = np.array(f.corners)
        for u, v in [(u, v) for u in (0.1, 0.5, 0.9) for v in (0.1, 0.5, 0.9)]:
            x, y, z = (c[0] * (1 - u) + c[1] * u) * (1 - v) + (c[3] * (1 - u) + c[2] * u) * v
            near = np.flatnonzero((lo[:, 0] <= x) & (hi[:, 0] >= x) & (lo[:, 2] <= z) & (hi[:, 2] >= z) & (abs(lo[:, 1] - y) < PC.WIDE_LEVEL))
            now = [k for k in near if _point_in_xz(after[k].corners, x, z)]
            assert not now or any(_point_in_xz(before[k].corners, x, z) for k in near), (f, now)
