"""vr-complete (docs/STUDY-PROPS.md, section 9): the objects that the 32X game turns (`deluxe32x.turning_props`), and their
frames in the arcade's world (`arcade.ps2entry.turning_props`).

The ROM tests need VR_32X_DIR: a folder with the Japan and the USA ROM of Virtua Racing Deluxe ("Virtua Racing Deluxe
(Japan).32x" and "Virtua Racing Deluxe (USA).32x"). Without it they skip."""
import math
import os
from pathlib import Path

import numpy as np
import pytest

from vrtools import deluxe32x as D
from vrtools.arcade.ps2entry import turning_props
from vrtools.convert.ps2course import Frame

ROM_NAMES = {"JAPAN": "Virtua Racing Deluxe (Japan).32x", "USA": "Virtua Racing Deluxe (USA).32x"}


@pytest.fixture(scope="module")
def roms():
    d = os.environ.get("VR_32X_DIR")
    paths = {v: Path(d) / n for v, n in ROM_NAMES.items()} if d else {}
    if not paths or not all(p.is_file() for p in paths.values()):
        pytest.skip("set VR_32X_DIR to a folder with the Japan and the USA ROM of Virtua Racing Deluxe")
    return {v: D.load(p) for v, p in paths.items()}


def test_highland_has_one_turning_object_and_the_other_courses_none(roms):
    for data in roms.values():
        props = D.turning_props(data, "HIGHLAND")
        assert len(props) == 1
        frames, ticks = props[0]
        assert len(frames) == D.PROP_STEPS and ticks == D.PROP_TICKS
        assert all(len(f) == 22 for f in frames)                       # the winged horse and its bar
        for name in ("BIG FOREST", "BAY BRIDGE", "ACROPOLIS", "SAND PARK"):
            assert D.turning_props(data, name) == []
    assert D.turning_props(roms["JAPAN"], "HIGHLAND") == D.turning_props(roms["USA"], "HIGHLAND")   # the USA model is 4 bytes later


def test_the_horse_stands_on_the_pole_of_the_ground(roms):
    data = roms["JAPAN"]
    frames, _ = D.turning_props(data, "HIGHLAND")[0]
    horse = np.array([p for corners, _ in frames[0] for p in corners])
    x, z = -3359 / D.LOGIC_UNITS, 10889 / D.LOGIC_UNITS
    pole = np.array([p for face, _, _ in D.course_ground(data, "HIGHLAND") for p in face
                     if all(abs(q[0] / D.COURSE_UNITS - x) < 1.5 and abs(q[2] / D.COURSE_UNITS - z) < 1.5 for q in face)])
    pole = pole / D.COURSE_UNITS
    assert len(pole)
    assert abs(horse[:, 1].min() - pole[:, 1].max()) < 1.5               # the bar on the top of the pole
    assert abs(pole[:, 0].mean() - x) < 0.5 and abs(pole[:, 2].mean() - z) < 1.5   # the turn axis through the pole


def test_each_frame_turns_by_one_step_about_the_place(roms):
    frames, _ = D.turning_props(roms["JAPAN"], "HIGHLAND")[0]
    x, z = -3359 / D.LOGIC_UNITS, 10889 / D.LOGIC_UNITS
    a, b = np.array(frames[0][0][0][0]), np.array(frames[D.PROP_STEPS // 4][0][0][0])   # one corner, a quarter turn later
    ra, rb = a - (x, 0, z), b - (x, 0, z)
    assert a[1] == pytest.approx(b[1])
    assert math.hypot(ra[0], ra[2]) == pytest.approx(math.hypot(rb[0], rb[2]))
    assert ra[0] * rb[0] + ra[2] * rb[2] == pytest.approx(0, abs=1e-6)   # 90 degrees


def test_the_frames_go_to_the_arcade_world_as_the_scenery():
    class Course:
        kit_origin = np.array([10.0, 2.0, -5.0])
        deluxe_props = [(tuple([(((1.0, 3.0, 4.0), (2.0, 3.0, 4.0), (2.0, 5.0, 4.0)), (200, 100, 50))] for _ in range(4)), 8)]
    frame = Frame(100.0, 7.0, 50.0)
    props = turning_props(Course(), frame)
    assert len(props) == 1 and props[0].ticks == 8 and props[0].start == 0 and len(props[0].frames) == 4
    q = props[0].frames[0][0]
    assert q.rgb == (200, 100, 50)
    assert q.p[0] == pytest.approx(tuple(frame.pts(-(np.array([1.0, 3.0, 4.0]) - Course.kit_origin))))
    assert q.p[2] == q.p[3]                                              # a triangle is a quad with its last corner twice
    assert turning_props(object(), frame) == []
