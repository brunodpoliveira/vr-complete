"""vr-complete (GitHub issue 8, report 3): the splits of the 32X courses (`deluxe32x.SPLIT_SECTIONS`) become forks of the
course. Highland has two islands. Sand Park has a shortcut across the middle, from its second split line to the main
section 172 (`deluxe32x.split_sections`): before, it was not ground, and a wall stood where it leaves the road. Report 5:
the pit lane of Sand Park beside the start is a fork too (`deluxe32x.PIT_LANE_FORKS`): before, a wall stood across each of
its ends.

The ROM tests need VR_32X_DIR: a folder with the Japan and the USA ROM of Virtua Racing Deluxe ("Virtua Racing Deluxe
(Japan).32x" and "Virtua Racing Deluxe (USA).32x"). Without it they skip."""
import math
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


def test_highland_has_its_two_island_forks_and_its_pit_lane(roms):
    """GitHub issue 11: the pit lane of Highland goes across the start line, so its split comes after its join."""
    assert D.split_sections(roms["USA"], "HIGHLAND") == D.SPLIT_SECTIONS["HIGHLAND"] + (D.START_LANES["HIGHLAND"],)
    report = D.course_source(roms["JAPAN"], "HIGHLAND").deluxe_report
    assert len(report["forks"]) == 3
    assert [split < join for _, split, join in report["forks"]] == [True, True, False]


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
    assert len(conv.fork.lines) == 3 and len(conv.fork.tarmac) > 70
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


@pytest.mark.parametrize("name, bare_before", [("SAND PARK", 0), ("HIGHLAND", 2)])
def test_the_road_of_a_32x_course_has_a_floor_and_a_wall_at_each_side(roms, name, bare_before):
    """GitHub issue 12: on a banked bend of Sand Park (road points 289 to 311) 1,341 square units of the road had no floor,
    and a car there fell. A side of the road has no wall only beside a fork, where the ground meets the other road. (`bare_before`:
    two road pieces of Highland, sections 74 and 107, had no floor before this correction and still have none.)"""
    from vrtools.convert import ps2course as PC
    from vrtools.convert.collision import _point_in_xz
    course = D.course_source(roms["JAPAN"], name)
    frame, seen, keep = course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)), [], PC.fork_pieces

    def watch(*args):
        seen.append(args[4])
        return keep(*args)
    PC.fork_pieces = watch
    try:
        conv = PC.convert(course, frame)
    finally:
        PC.fork_pieces = keep
    forks = np.concatenate([np.asarray(f) for f in conv.fork.lines])
    for s in seen[0]:
        if s.wall_left is None or s.wall_right is None:
            assert np.min(np.hypot(*(forks - s.centre).T)) < 60, s.centre
    quads = [q.corners for q in conv.collision.quads]
    box = np.array([(min(p[0] for p in c), max(p[0] for p in c), min(p[2] for p in c), max(p[2] for p in c)) for c in quads])
    scale = np.array([1 / D.LOGIC_UNITS, 1 / D.LOGIC_HEIGHTS, 1 / D.LOGIC_UNITS])
    bare = total = 0
    for p in D.road_polygons(roms["JAPAN"], name):
        if p.surface not in D.SURFACE_ROAD or p.flags & 6:
            continue
        x, _, z = frame.pts([-(np.mean(np.array(p.corners) * scale, axis=0) - course.kit_origin)])[0]
        near = np.flatnonzero((box[:, 0] <= x) & (box[:, 1] >= x) & (box[:, 2] <= z) & (box[:, 3] >= z))
        total += 1
        bare += not any(_point_in_xz(quads[i], x, z) for i in near)
    assert total > 300 and bare <= bare_before


def _covered(quads, X, Z):
    """The points of the grid that the game finds on one of the quads (its one-sided test)."""
    out = np.zeros(X.shape, bool)
    for q in quads:
        c = [(p[0], p[2]) for p in q.corners]
        out |= np.all([(b[0] - a[0]) * (Z - a[1]) - (b[1] - a[1]) * (X - a[0]) <= 0 for a, b in zip(c, c[1:] + c[:1])], axis=0)
    return out


def test_a_verge_across_the_road_of_a_fork_is_cut_there():
    """GitHub issue 12: a verge of the lap lay across the Sand Park shortcut, and a car on the road there was on grass."""
    from vrtools.convert import ps2course as PC
    road = [_strip(0, 10, z0=0, z1=8), _strip(0, 10, z0=8, z1=16)]
    across, beside, bridge = _strip(-5, 15, z0=6, z1=10), _strip(-6, 0.5, z0=0, z1=8), _strip(-5, 15, y=30.0, z0=6, z1=10)
    out = PC.cut_verges([across, beside, bridge], road)
    assert beside in out and bridge in out and across not in out        # (an overlap below CUT_MARGIN and another level stay)
    parts = [q for q in out if q is not beside and q is not bridge]
    X, Z = np.meshgrid(np.arange(-5.95, 16, 0.1), np.arange(0.05, 16, 0.1))
    assert (_covered(parts, X, Z) == (_covered([across], X, Z) & ~_covered(road, X, Z))).mean() > 0.999
    assert _covered(parts, X, Z).sum() * 0.01 > 35 and all(q.attr == across.attr for q in parts)
    assert PC.cut_verges([across], []) == [across]


def test_a_verge_on_the_drawn_road_becomes_tarmac_of_the_fork():
    """GitHub issue 12: beside the tip of the Sand Park island a patch of the drawn road had grass only."""
    from vrtools.convert import ps2course as PC
    fork = PC.ForkPieces([], [_strip(0, 10), _strip(0, 10, z0=40, z1=48)], [], [], [7, 9], [3, 1], clear=True, painted=[_strip(8, 14), _strip(14, 30, y=40.0)])
    verge, away = _strip(10, 20, d=(1.0, 0.0)), _strip(13.5, 20)
    out = PC.pave_verges([verge, verge, away], fork)
    X, Z = np.meshgrid(np.arange(0.05, 30, 0.1), np.arange(0.05, 8, 0.1))
    paved = fork.tarmac[2:]
    assert (_covered(paved, X, Z) == ((X > 10) & (X < 14))).mean() > 0.999                 # (the road 40 units higher is another road)
    assert sum(abs(PC._area_xz([(p[0], p[2]) for p in q.corners])) for q in paved) < 33     # (one floor where two verges lie)
    assert verge.attr != fork.tarmac[0].attr and all(q.attr == fork.tarmac[0].attr for q in paved)   # (it points along the fork)
    assert away in out and _covered([q for q in out if q is not away], X, Z).sum() * 0.01 > 47
    assert fork.credits == [7, 9] + [7] * len(paved) and fork.reverse_credits == [3, 1] + [3] * len(paved)


@pytest.mark.parametrize("name", ["SAND PARK", "HIGHLAND"])
def test_no_verge_lies_across_the_road_at_the_ends_of_the_forks(roms, name):
    """GitHub issue 12. Before the correction: 34 square units of one verge at the start of the Sand Park shortcut in reverse,
    and 43 at its other end. The cut opens no hole and takes no tarmac."""
    from vrtools.convert import ps2course as PC
    course = D.course_source(roms["JAPAN"], name)
    frame, cut, pave = course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)), PC.cut_verges, PC.pave_verges
    new = PC.convert(course, frame)
    PC.cut_verges, PC.pave_verges = lambda verges, road: list(verges), lambda verges, fork: list(verges)
    try:
        old = PC.convert(course, frame)
    finally:
        PC.cut_verges, PC.pave_verges = cut, pave
    kinds = [[[q for q, s in zip(c.collision.quads, c.collision.surface) if s == k] for k in (1, 2, 5)] for c in (old, new)]
    added = len(kinds[1][0]) - len(kinds[0][0])                                            # (`pave_verges`)
    # (GitHub issue 11: 27 and 20 pieces, 11 at most before. The narrow verges before the walls lie on the drawn road there too)
    assert 0 <= added < 40 and len(new.fork.tarmac) == len(new.fork.credits) == len(new.fork.reverse_credits)
    assert {q.corners for q in kinds[0][0]} - {q.corners for q in old.fork.tarmac} <= {q.corners for q in kinds[1][0]}
    before = after = 0.0
    for line in new.fork.lines:
        for x, z in (line[0], line[-1]):
            X, Z = np.meshgrid(x + np.arange(-40, 40, 0.2), z + np.arange(-40, 40, 0.2))
            near = [[[q for q in k if min(p[0] for p in q.corners) < x + 40 and max(p[0] for p in q.corners) > x - 40
                      and min(p[2] for p in q.corners) < z + 40 and max(p[2] for p in q.corners) > z - 40] for k in ks] for ks in kinds]
            (t0, g0, w0), (t1, g1, w1) = [[_covered(k, X, Z) for k in ks] for ks in near]
            before, after = before + (t0 & g0).sum() * 0.04, after + (t1 & g1).sum() * 0.04
            assert ((t0 | g0 | w0) & ~(t1 | g1 | w1)).sum() * 0.04 < 0.5
    print(f"{name}: grass on tarmac {before:.1f} before, {after:.1f} after")
    assert before > 40 and after < 0.15 * before


def test_a_piece_of_the_road_beside_a_building_keeps_the_road_points_of_the_road():
    """GitHub issue 12, 0.11.3, the USA ROM: a piece of the road of Sand Park had the road points of the pit lane beside it, 3 points
    behind its own. The other drivers on it turned around without end."""
    from vrtools.convert import ps2course as PC
    from vrtools.convert.reverse import reverse_segments
    from vrtools.convert.road import segment_credits
    points = [(5.0, 10.0 * k) for k in range(40)]
    lap = [_strip(-10, 20, z0=40 * k, z1=40 * k + 40) for k in range(10)]
    fork = PC.ForkPieces([], [_strip(30, 40, z0=80, z1=160)], [], [], [3], [30], clear=True, points=points)
    block = _strip(4, 12, z0=90, z1=110)                                       # (in the road, so that it cuts quad 2 in pieces)
    out = PC._clear_block(lap, fork, block)
    assert len(out) == len(lap) and len(fork.tarmac) == len(fork.credits) == len(fork.reverse_credits) > 1
    one, two = segment_credits(points, lap)[2].road_point, reverse_segments(points, lap)[2].road_point
    assert (one, two) != (3, 30)
    assert set(zip(fork.credits[1:], fork.reverse_credits[1:])) == {(one, two)} and (fork.credits[0], fork.reverse_credits[0]) == (3, 30)


def _upright(a, b, y0=0.0, y1=17.0):
    return [(a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1])]


class _Same:
    """A frame that changes nothing."""
    @staticmethod
    def pts(p):
        return np.asarray(p, float)


def test_a_building_between_the_road_and_a_fork_is_a_block_of_walls():
    """GitHub issue 12: half of a car was inside the building of Sand Park along its sides, and a car went 22 units in at its end."""
    from vrtools.convert import ps2course as PC
    ring = [(18.0, 0.0), (28.0, 0.0), (30.0, 60.0), (16.0, 60.0)]
    faces = [(_upright(a, b),) for a, b in zip(ring, ring[1:] + ring[:1])]
    lap, fork = np.array([(0.0, z) for z in range(-50, 120, 10)]), np.array([(45.0, z) for z in range(-50, 120, 10)])
    hanging = [(_upright((28.0, 0.0), (33.0, 5.0)),)]
    blocks = PC.island_buildings(faces + hanging, _Same, lap, [fork])
    assert len(blocks) == 1 and len(blocks[0].corners) == 4                                 # (the loose face is no part of it)
    assert PC.island_buildings(faces[:-1], _Same, lap, [fork]) == []                        # not closed
    assert PC.island_buildings(faces, _Same, lap, [fork + 200.0]) == []                     # not beside a fork
    assert PC.island_buildings([([(x, y / 3, z) for x, y, z in f],) for f, in faces], _Same, lap, [fork]) == []     # a low wall
    X, Z = np.meshgrid(np.arange(10.05, 36, 0.1), np.arange(-5.95, 66, 0.1))
    inside = np.ones(X.shape, bool)
    for (ax, az), (bx, bz) in zip(ring, ring[1:] + ring[:1]):
        inside &= ((bx - ax) * (Z - az) - (bz - az) * (X - ax)) / np.hypot(bx - ax, bz - az) >= -PC.BODY_ROOM
    walls = PC.block_walls(blocks[0])
    assert (_covered(walls, X, Z) == inside).mean() > 0.999                                 # filled, BODY_ROOM outside the faces
    for x, z, across in ((23.0, 0.0, True), (23.0, 60.0, True), (17.0, 30.0, False), (29.0, 30.0, False)):
        w = next(w for w in walls if _covered([w], np.array([[x]]), np.array([[z]]))[0, 0])
        a = (w.attr & 0xFFFF) / 0x10000 * 2 * np.pi
        assert (abs(np.sin(a)) > 0.7) == across                                             # an end points across the road


def test_the_building_of_sand_park_is_solid(roms):
    """GitHub issue 12: no road, no grass and no gap on the block of the building, and the block is walls. Highland has none."""
    from vrtools.convert import ps2course as PC
    course = D.course_source(roms["JAPAN"], "SAND PARK")
    conv = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    block, = conv.fork.buildings
    xs, zs = [p[0] for p in block.corners], [p[2] for p in block.corners]
    assert 125 < np.hypot(max(xs) - min(xs), max(zs) - min(zs)) < 140
    X, Z = np.meshgrid(np.arange(min(xs) - 1, max(xs) + 1, 0.2), np.arange(min(zs) - 1, max(zs) + 1, 0.2))
    inside = _covered([block], X, Z) | _covered([PC.replace(block, corners=block.corners[::-1])], X, Z)
    kinds = [[q for q, s in zip(conv.collision.quads, conv.collision.surface) if s == k] for k in (1, 2, 5)]
    floor, wall = _covered(kinds[0] + kinds[1], X, Z), _covered(kinds[2], X, Z)
    assert inside.sum() * 0.04 > 1500 and (inside & ~wall).sum() * 0.04 < 1.0 and (inside & floor).sum() * 0.04 < 3.0
    assert (~inside & ~floor & ~wall).sum() * 0.04 < 1.0                                    # no gap beside it
    assert len(conv.fork.tarmac) == len(conv.fork.credits) == len(conv.fork.reverse_credits)


def test_a_flat_road_keeps_its_height_digit_for_digit():
    """GitHub issue 12, found by the release check of 0.10.7: the Windows builder and the Linux builder wrote 91 other bytes for
    Sand Park and Highland. The heights are in the middle between two 32-bit numbers, and `np.polyfit` moved them by some 1e-15."""
    from vrtools.convert import ps2course as PC
    for y in (36.3980464935302734, 6.6902344226837158, 4.5808594226837158):
        for n in range(5, 90):
            offs = np.arange(n) * 0.5 - 20.0
            assert PC.line_through(offs, [y] * n, (offs[0] - 0.25, offs[-1] + 0.25)) == (y, y)
    offs = np.arange(40) * 0.5 - 7.0                                    # a banked road: the best line, as before
    heights = 3.0 + 0.12 * offs + 0.2 * np.sin(offs)
    slope, base = np.polyfit(offs, heights, 1)
    assert np.allclose(PC.line_through(offs, heights, (-7.25, 12.75)), (base - 7.25 * slope, base + 12.75 * slope), rtol=0, atol=1e-9)


def test_a_gap_between_the_walls_at_the_end_of_a_fork_gets_a_wall():
    """GitHub issue 11: two wall strips in one line with a gap of 10 units between them, near the end of a fork, get a strip over the
    gap and a floor before it. A gap with a road in it, a gap far from the forks and a gap that is too long stay open."""
    from vrtools.convert import ps2course as PC
    walls = [_strip(20.0, 20.0 + PC.WALL_STRIP, z0=-40.0, z1=-5.0), _strip(20.0, 20.0 + PC.WALL_STRIP, z0=5.0, z1=40.0)]
    floor = [_strip(0.0, 20.0, z0=-40.0, z1=-5.0), _strip(0.0, 20.0, z0=5.0, z1=40.0)]
    line = [(0.0, -100.0), (0.0, -50.0), (0.0, 0.0)]
    strips, floors = PC.join_walls(walls, floor, [line])
    assert len(strips) == len(floors) == 1
    xs, zs = [p[0] for p in strips[0].corners], [p[2] for p in strips[0].corners]
    assert (min(xs), max(xs), min(zs), max(zs)) == pytest.approx((20.0, 20.0 + PC.WALL_STRIP, -5.0, 5.0))
    xs = [p[0] for p in floors[0].corners]
    assert (min(xs), max(xs)) == pytest.approx((20.0 - PC.JOIN_FLOOR, 20.0))
    assert PC.join_walls(walls, floor + [_strip(10.0, 40.0, z0=-5.0, z1=5.0)], [line]) == ([], [])      # the mouth of a road
    assert PC.join_walls(walls, floor, [[(500.0, -100.0), (500.0, 0.0)]]) == ([], [])                    # far from the fork
    assert PC.join_walls([walls[0], _strip(20.0, 20.0 + PC.WALL_STRIP, z0=PC.JOIN_MOST, z1=40.0)], floor, [line]) == ([], [])
    assert PC.join_walls(walls, floor, []) == ([], [])


@pytest.mark.parametrize("name, gaps", [("SAND PARK", 0), ("HIGHLAND", 3)])
def test_the_walls_at_the_ends_of_the_forks_have_no_gap(roms, name, gaps, monkeypatch):
    """GitHub issue 11: a car went through the gap at the river bend of Highland and drove on the water. The other two: beside the
    river before the tunnel, and at the tip of the island of the pit lane."""
    from vrtools.convert import ps2course as PC
    made, join = [], PC.join_walls
    monkeypatch.setattr(PC, "join_walls", lambda *a: made.append(join(*a)) or made[-1])
    course = D.course_source(roms["JAPAN"], name)
    conv = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    assert len(made[0][0]) == gaps
    walls = [q for q, s in zip(conv.collision.quads, conv.collision.surface) if s == 5]
    for q in made[0][0]:
        assert any(np.hypot(w.centre[0] - q.centre[0], w.centre[2] - q.centre[2]) < 5.0 for w in walls)


def _pair(x0, x1, z0, z1, y=0.0):
    """The rectangle as two ground triangles."""
    a, b, c, d = (x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)
    return [(a, b, c), (a, c, d)]


def _under(quads, x, z):
    from vrtools.convert.collision import _point_in_xz
    return any(_point_in_xz(q.corners, x, z) for q in quads)


def test_a_side_road_that_ends_is_open_up_to_its_end():
    """GitHub issue 11: the lap runs along z. A side road of the slow class goes off at its right side, and a wall strip of the lap lies
    across its mouth. The side road gets a floor, the wall goes away, and walls stand along its sides and at its end."""
    from vrtools.convert import ps2course as PC
    lap = [_strip(-10.0, 10.0, z0=-60.0, z1=60.0)]
    wall = [_strip(10.0, 10.0 + PC.WALL_STRIP, z0=a, z1=a + 20.0) for a in range(-60, 60, 20)]
    tris = np.array(_pair(-10, 10, -60, 60) + _pair(10, 60, -20, 0), float)
    road = np.array([True, True, False, False])
    floors, walls = PC.side_roads(tris, road, lap, lap, wall)
    assert all(_under(floors, x, z) for x in (12, 35, 58) for z in (-18, -10, -2))
    assert not any(_under(walls, x, z) for x in (11, 13, 35, 58) for z in (-18, -10, -2))
    assert _under(walls, 61, -10) and all(_under(walls, 35, z) for z in (-20.5, 0.5))           # its end and its two sides
    assert all(_under(walls, 12, z) for z in (-50, -30, 10, 30, 50))                            # the walls of the lap
    # a small one, and a group with road in it (another street of the course), stay closed
    small = np.array(_pair(-10, 10, -60, 60) + _pair(10, 30, -20, 0), float)
    assert PC.side_roads(small, road, lap, lap, wall) == ([], wall)
    assert PC.side_roads(tris, np.array([True, True, False, True]), lap, lap, wall) == ([], wall)


def test_the_side_road_of_highland_is_open(roms):
    """GitHub issue 11: in reverse, a car on the drawn side road after the start crashed into nothing."""
    from vrtools.convert import ps2course as PC
    course = D.course_source(roms["JAPAN"], "HIGHLAND")
    col = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0))).collision
    walls = [q for q, s in zip(col.quads, col.surface) if s == 5]
    floor = [q for q, s in zip(col.quads, col.surface) if s != 5]
    for x, z in ((-235.0, -300.0), (-215.0, -310.0), (-205.0, -330.0), (-185.0, -345.0)):
        assert _under(floor, x, z) and not _under(walls, x, z)
    assert _under(walls, -180.0, -355.0)                                                        # the striped barrier at its end


def test_a_wall_reaches_under_the_floor_and_its_wedges_are_wall():
    """GitHub issue 11: a wall strip comes WALL_UNDER in, a hole beside a wall becomes wall, a hole in the floor becomes floor, and an
    edge of the floor with no wall gets one."""
    from vrtools.convert import ps2course as PC
    floor, walls = [_strip(0.0, 20.0)], [_strip(20.3, 20.3 + PC.WALL_STRIP)]
    moved = PC.close_cracks(walls, walls, floor)
    assert _span(moved[0]) == pytest.approx((20.3 - PC.WALL_UNDER, 20.3 + PC.WALL_STRIP))
    ring = [_strip(-10.0, 0.0, z1=12.0), _strip(3.0, 13.0, z1=12.0), _strip(0.0, 3.0, z1=4.0), _strip(0.0, 3.0, z0=8.0, z1=12.0)]
    box = [_strip(-14.0, -10.0, z0=-4.0, z1=16.0), _strip(13.0, 17.0, z0=-4.0, z1=16.0), _strip(-10.0, 13.0, z0=-4.0, z1=0.0),
           _strip(-10.0, 13.0, z0=12.0, z1=16.0)]
    solid, level = PC.wall_wedges(box, ring)
    assert solid == [] and len(level) >= 1                                               # (floor on all sides)
    solid, level = PC.wall_wedges(box + [_strip(1.0, 2.0, z0=5.0, z1=7.0)], ring)
    assert level == [] and len(solid) >= 1                                               # (a wall in it)
    solid, level = PC.wall_wedges(box[1:], ring + [_strip(0.0, 3.0, z0=4.0, z1=8.0)])
    assert level == [] and all(_span(q)[1] <= -10.0 + 0.3 for q in solid) and solid      # (no wall at x -10)


def _openings(quads, surface, cell=0.25):
    """The holes beside the floor, as areas (square units). A hole that is larger than 60 counts as 60."""
    q = np.array([[(c[0], c[2]) for c in one.corners] for one in quads])
    lo = q.reshape(-1, 2).min(0) - 2.0
    size = np.ceil((q.reshape(-1, 2).max(0) + 2.0 - lo) / cell).astype(int)
    floor, wall = np.zeros(size, bool), np.zeros(size, bool)
    for p, s in zip(q, surface):
        a, b = ((p.min(0) - lo) / cell).astype(int), ((p.max(0) - lo) / cell).astype(int) + 2
        x, z = np.meshgrid(*(lo[k] + (np.arange(a[k], b[k]) + 0.5) * cell for k in (0, 1)), indexing="ij")
        e = np.roll(p, -1, 0) - p
        side = np.stack([e[j, 0] * (z - p[j, 1]) - e[j, 1] * (x - p[j, 0]) for j in range(4)])
        (wall if s == 5 else floor)[a[0]:b[0], a[1]:b[1]] |= (side <= 1e-9).all(0) | (side >= -1e-9).all(0)
    beside = np.zeros_like(floor)
    beside[1:] |= floor[:-1]; beside[:-1] |= floor[1:]; beside[:, 1:] |= floor[:, :-1]; beside[:, :-1] |= floor[:, 1:]
    empty, seen, out = ~floor & ~wall, set(), []
    for start in map(tuple, np.argwhere(empty & beside)):
        if start in seen:
            continue
        seen.add(start)
        cells = [start]
        for a, b in cells:
            if len(cells) * cell ** 2 >= 60.0:
                break
            for t in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if t not in seen and 0 <= t[0] < size[0] and 0 <= t[1] < size[1] and empty[t]:
                    seen.add(t)
                    cells.append(t)
        out.append(len(cells) * cell ** 2)
    return out


@pytest.mark.parametrize("rom", ["JAPAN", "USA"])
@pytest.mark.parametrize("name", ["SAND PARK", "HIGHLAND"])
def test_the_floor_of_a_32x_course_ends_at_a_wall(roms, name, rom):
    """GitHub issue 11: with a wheel over a strip with no quad, the game took the height 0 and the car turned over. 944 of 3,410
    places on Highland had such a strip, and beside the river the floor was open to the outside. Issue 12: Sand Park too."""
    from vrtools.convert import ps2course as PC
    course = D.course_source(roms[rom], name)
    conv = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    assert max(_openings(conv.collision.quads, conv.collision.surface), default=0.0) < 0.5


class _OtherDigits:
    """The module `math` with another last digit of each sine and cosine: as on Windows."""
    def __init__(self, way: float):
        self.way = way

    def __getattr__(self, name):
        f = getattr(math, name)
        return (lambda x: math.nextafter(f(x), self.way)) if name in ("sin", "cos") else f


@pytest.mark.parametrize("rom", ["JAPAN", "USA"])
def test_the_last_digit_of_a_number_does_not_change_the_quads_of_highland(roms, rom, monkeypatch):
    """Release 0.11.4: the Windows builder gave Highland two quads more than the Linux builder, and LAN play needs the same set. The
    line of a fork and each sine get another last digit here."""
    from vrtools.convert import ps2course as PC
    course, resample, found = D.course_source(roms[rom], "HIGHLAND"), PC.resample_open, []
    for way in (None, math.inf, -math.inf):
        if way is not None:
            monkeypatch.setattr(PC, "math", _OtherDigits(way))
            monkeypatch.setattr(PC, "resample_open", lambda p, step, way=way: np.nextafter(resample(p, step), way))
        conv = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
        found.append([np.array(q.corners, dtype=np.float32).tobytes() + bytes([s]) for q, s in zip(conv.collision.quads, conv.collision.surface)])
    assert found[0] == found[1] == found[2]
