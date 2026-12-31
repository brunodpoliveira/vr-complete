"""vr-complete (GitHub issue 12): the other drivers of a 32X course keep off its walls (`convert.drivers`). On Highland and Sand Park
many of them hit a wall in each lap, because a car cuts a sharp bend and the lines did not know it.

The ROM test needs VR_32X_DIR, as tests/test_deluxe32x_forks.py."""
import math
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from vrtools.arcade.course import RoadPoint, Segment
from vrtools.arcade.tgp import Quad16
from vrtools.convert import drivers as V
from vrtools.convert.road import RoadTables, _directions, unwrapped_headings


def _quad(a, b, c, d) -> Quad16:
    corners = tuple((float(x), 0.0, float(z)) for x, z in (a, b, c, d))
    return Quad16(corners, tuple(sum(v[k] for v in corners) / 4 for k in range(3)), 0)


def _course(half=9.0, wall=7.6, side=50, turn=3):
    """A square lap from the middle of a side, 10 units from point to point: `side` points a side and `turn` points a corner. (the tables,
    the tarmac, a wall at the inner side of each corner, `wall` units from the middle)"""
    pts, x, z, way = [], 0.0, 0.0, 0.0
    for _ in range(4):
        for k in range(side + turn):
            pts.append((x, z))
            if side // 2 <= k < side // 2 + turn:
                way += math.pi / 2 / turn
            x, z = x + 10 * math.sin(way), z + 10 * math.cos(way)
    n = len(pts)
    dirs, _ = _directions(pts)
    right = [(dz, -dx) for dx, dz in dirs]
    at = lambda k, o: (pts[k % n][0] + o * right[k % n][0], pts[k % n][1] + o * right[k % n][1])
    words = [(h & 0xFFFF) << 16 for h in unwrapped_headings(dirs)]
    lines = [[RoadPoint(*at(k, o), words[k], k << 16) for k in range(n)] for o in (0.0, -5.0, -2.0, 2.0, 5.0, 3.0, 0.0, -3.0)]
    tarmac = [_quad(at(k, -half), at(k, half), at(k + 1, half), at(k + 1, -half)) for k in range(n)]
    walls = [_quad(at(k, wall), at(k, wall + 3), at(k + 1, wall + 3), at(k + 1, wall)) for k in range(n)
             if (k - side // 2) % (side + turn) in (*range(-3 % (side + turn), side + turn), 0, 1)]
    return RoadTables(lines, [Segment(k, k, 1) for k in range(n)]), tarmac, walls, [0.0] * n


def _near(tables, tarmac, walls, heights) -> dict:
    lines = np.array([[(p.x, p.z) for p in line] for line in tables.lines[1:]])
    return V.lap(V.Course(tables, tarmac, walls, heights), lines)[1]


def _hits(*course) -> list:
    return [k for k, (gap, _) in _near(*course).items() if gap < V.HIT]


def test_the_lines_keep_the_drivers_off_a_wall_inside_a_corner():
    tables, *ground = _course()
    assert _hits(tables, *ground)                                                               # the cars cut the corners
    out = V.fit_lines(tables, *ground)
    assert _hits(out, *ground) == []
    assert out.lines[0] == tables.lines[0] and out.segments == tables.segments                  # the middle does not move
    moved = [math.dist((a.x, a.z), (b.x, b.z)) for p, q in zip(tables.lines[1:], out.lines[1:]) for a, b in zip(p, q)]
    assert 1.0 < max(moved) <= V.MOST + 1e-6
    assert all(a == b for p, q in zip(tables.lines[1:], out.lines[1:]) for a, b in zip(p[:2], q[:2]))   # the start line stays


def test_a_driver_that_loses_the_road_counts_as_a_contact():
    tables, *ground = _course(wall=30.0)
    away = [replace(p, x=p.x + 40.0) if k > 40 else p for k, p in enumerate(tables.lines[1])]
    assert {k[:2] for k in _near(replace(tables, lines=[tables.lines[0], away, *tables.lines[2:]]), *ground) if k[2] == -1} == {(0, p) for p in range(5)}


def test_a_course_with_room_does_not_change():
    tables, tarmac, walls, heights = _course(wall=30.0)
    assert V.fit_lines(tables, tarmac, walls, heights) == tables
    above = [Quad16(tuple((x, 20.0, z) for x, _, z in q.corners), (q.centre[0], 20.0, q.centre[2]), 0) for q in _course()[2]]
    assert V.fit_lines(tables, tarmac, above, heights) == tables                                # a wall of a road on a bridge


@pytest.mark.parametrize("version", ["Japan", "USA"])
@pytest.mark.parametrize("way", ["forward", "reverse"])
@pytest.mark.parametrize("name", ["HIGHLAND", "SAND PARK"])
def test_the_drivers_of_the_32x_courses_keep_off_the_walls(name, way, version):
    """A car that loses the road (road point // 8 = -1) does not count here: on the outer line of Sand Park Reverse the cars of
    `lap` stop where a quad of the pit lane fork lies over the road (road point 513), and in the game all 15 drivers pass there."""
    from vrtools import deluxe32x as D
    from vrtools.convert import ps2course as PC
    from vrtools.convert.reverse import reverse_points, reverse_tables
    from vrtools.convert.road import road_tables
    rom = Path(os.environ.get("VR_32X_DIR", "")) / f"Virtua Racing Deluxe ({version}).32x"
    if not rom.is_file():
        pytest.skip("set VR_32X_DIR to a folder with the ROM of Virtua Racing Deluxe")
    course = D.course_source(D.load(rom), name)
    conv = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    col = conv.collision
    tarmac, walls = col.quads[:col.n_tarmac], [q for q, s in zip(col.quads, col.surface) if s == PC.SURFACE_WALL]
    first = col.n_tarmac - len(conv.fork.tarmac)
    high = [conv.height(x, z) for x, z in conv.centreline]
    tables = road_tables(conv.lap, tarmac, attitude=conv.attitude, lanes=conv.lanes,
                         credits={first + k: p for k, p in enumerate(conv.fork.credits)})
    if way == "reverse":
        tables = reverse_tables(tables, tarmac, first, credits={first + k: p for k, p in enumerate(conv.fork.reverse_credits)})
        high = reverse_points(high)
    ground = tarmac, walls, high
    assert len(_hits(tables, *ground)) > 20
    hits = _hits(V.fit_lines(tables, *ground), *ground)
    assert [k for k in hits if k[2] >= 0] == []
    if version == "USA":                    # (GitHub issue 12, 0.11.3: two lines of Sand Park stopped at the building, road point 21)
        assert hits == []
