"""vr-complete (GitHub issue 8, report 3): the splits of the 32X courses (`deluxe32x.SPLIT_SECTIONS`) become forks of the
course. Highland has two islands. Sand Park has a shortcut across the middle, from its second split line to the main
section 172 (`deluxe32x.split_sections`): before, it was not ground, and a wall stood where it leaves the road.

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
    assert D.split_sections(roms[rom], "SAND PARK") == (sections,)
    first, last = sections
    assert all(owner[k] != k for k in range(first, last + 1))
    assert sorted(owner[k] for k in range(first, last + 1)) == list(range(mains[0], mains[1] + 1))
    # in the order of their main sections, each section of the shortcut is near the one before it: one road, no jump
    chain = sorted(range(first, last + 1), key=lambda k: owner[k])
    steps = [np.hypot(*(np.array(centres[b]) - np.array(centres[a]))) / D.LOGIC_UNITS for a, b in zip(chain, chain[1:])]
    assert max(steps) < 60


def test_sand_park_has_the_shortcut_as_one_fork_of_road(roms, sand_park):
    report = sand_park.deluxe_report
    assert len(report["forks"]) == 1
    points, split, join = report["forks"][0]
    assert 0 < split < join < report["line_points"]
    assert report["fork_road_triangles"] > 200
    assert report["road_polygons"] == len(D.road_polygons(roms["JAPAN"], "SAND PARK"))   # (the shortcut is ground now)
    assert report["line_points_off_the_ground"] == 0 and report["line_points_off_the_tarmac"] == 0


def test_the_shortcut_starts_at_the_second_split_line_and_is_the_shorter_way(roms, sand_park):
    report = sand_park.deluxe_report
    points, split, join = report["forks"][0]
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
    assert len(usa["forks"]) == 1 and usa["fork_road_triangles"] > 200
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
