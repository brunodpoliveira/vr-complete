"""vr-complete (docs/STUDY-PROPS.md, section 11): one wave for the banners and the flags of all the courses (`convert/flap.py`).

The wave is the arcade's. The Saturn gates and the PS2's C.P. banners and start flags take it from the player's own ROM set. The
first tests use a made-up wave and need no ROM."""
import math
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from vrtools.arcade import tencourse as tc
from vrtools.arcade.romset import RomSet
from vrtools.convert import flap
from vrtools.convert.animated import split_gates
from vrtools.convert.gates import GATE_GROUP, GATE_VERTICES, far_start_as_checkpoint, hide_unused_gates, lettered_quads
from vrtools.convert.geometry import ConvertError, WorldQuad, placed
from vrtools.convert.lap import centreline, order_slices

WHITE, RED, BROWN = (248, 248, 248), (248, 0, 0), (144, 104, 56)


def _upright(x0, x1, y0, y1, z=0.0, rgb=WHITE, one_sided=False):
    return WorldQuad(((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)), rgb, one_sided)


def _wave(steps=8):
    """A made-up wave: the cloth swings in depth as a sine."""
    x = np.linspace(-10, 10, flap.SAMPLES)
    out = []
    for k in range(steps):
        z = np.sin(x / 4 + 2 * math.pi * k / steps)
        out.append(flap.Edges(x, np.stack([np.full_like(x, 12.0), z], -1), np.stack([np.full_like(x, 8.0), z], -1)))
    return flap.BannerWave(tuple(out))


def _banner(turn=0.0, one_rope_ends_first=False):
    """Two posts, four ropes, a cloth of one panel, and a letter on each side of it, turned about the origin by `turn`. A letter's
    winding points away from the side it is seen from, as in the Saturn's meshes."""
    top = 14.0 if one_rope_ends_first else 15.5
    quads = [_upright(-16, -15.7, 0, 13, rgb=BROWN), _upright(15.7, 16, 0, 13, rgb=BROWN), _upright(-10, 10, 8, 12),
             _upright(-top, -10, 11.5, 12), _upright(-15.5, -10, 8, 8.5), _upright(10, top, 11.5, 12), _upright(10, 15.5, 8, 8.5),
             _upright(-1, 1, 9, 11, -0.05, RED, True)]
    front = _upright(-1, 1, 9, 11, 0.05, RED, True)
    quads.append(replace(front, p=front.p[::-1]))
    inset = _upright(-0.3, 0.9, 9.5, 10.5, 0.1, WHITE, True)                     # the light inside of the front letter
    quads.append(replace(inset, p=inset.p[::-1]))
    c, s = math.cos(turn), math.sin(turn)
    return [replace(q, p=tuple((x * c - z * s, y, x * s + z * c) for x, y, z in q.p)) for q in quads]


@pytest.mark.parametrize("turn", [0.0, 0.7, math.pi / 2, 2.5])
@pytest.mark.parametrize("one_rope_ends_first", [False, True])                  # (as on the PS2's Mountain and Island)
def test_a_banner_takes_the_wave_between_its_still_posts(turn, one_rope_ends_first):
    quads = _banner(turn, one_rope_ends_first)
    still, frames = _wave().frames(quads)
    assert still == quads[:2]                                                    # the posts
    assert len(frames) == 8 and len({len(f) for f in frames}) == 1
    back = lambda p: (p[0] * math.cos(turn) + p[2] * math.sin(turn), p[1], -p[0] * math.sin(turn) + p[2] * math.cos(turn))
    flat = np.array([[[back(p) for p in q.p] for q in f] for f in frames])
    ends = np.abs(flat[0, :, :, 0]) > 15.4
    assert np.abs(flat[:, ends, 2]).max() < 1e-6                                 # the ropes' ends stay on the posts
    cloth = [k for k, q in enumerate(frames[0]) if not q.one_sided]
    assert max(np.ptp(flat[0, k, :, 0]) for k in cloth) <= flap.STRIP + 1e-6      # the one panel is cut into strips
    assert np.abs(_heights(flat[:, cloth]) - 4).max() < 0.01                     # the cloth stays as tall as it was
    assert 1.7 < np.ptp(flat[:, cloth, :, 2], axis=0).max() <= 2.01              # they swing as the wave does
    for f, pts in zip(frames, flat):
        for q, p in zip(f, pts):
            if q.one_sided:                                                      # each letter stays on its own side of the cloth,
                z = np.array([np.interp(x, *_surface(pts[cloth])) for x in p[:, 0]])     # farther than in its source
                facing = -np.sign(np.cross(p[1] - p[0], p[3] - p[0])[2])
                gap = (p[:, 2] - z) * facing
                assert gap.min() > (0.4 if q.rgb == RED else 0.6)                # (the inset in front of its block)


def _heights(pts):
    """The height of each cloth panel (they are the tall ones) at each step: (steps, panels)."""
    tall = np.ptp(pts[..., 1], axis=2)
    return tall[:, tall[0] > 2.0] if (tall[0] > 2.0).any() else np.zeros((1, 1))


def _surface(cloth):
    p = cloth.reshape(-1, 3)
    p = p[np.argsort(p[:, 0])]
    return p[:, 0], p[:, 2]


def test_a_cloth_stored_for_each_side_keeps_a_face_for_each():
    quads = _banner()
    cloth = quads[2]
    once = _wave().frames(quads)[1]
    twice = _wave().frames([*quads, replace(cloth, p=cloth.p[::-1])])[1]
    strips = [q for q in once[3] if not q.one_sided and q.p[0][0] >= -10 - 1e-6 and q.p[1][0] <= 10 + 1e-6]
    assert len(twice[3]) == len(once[3]) + len(strips)
    for q in strips:
        assert replace(q, one_sided=True) in twice[3]
        assert replace(q, p=(q.p[0], q.p[3], q.p[2], q.p[1]), one_sided=True) in twice[3]


def test_a_mesh_with_no_cloth_is_an_error():
    with pytest.raises(ConvertError):
        _wave().frames([_upright(0, 0.3, 0, 13)])


def test_the_flags_of_a_list_come_apart():
    a, b = [_upright(0, 1, 8, 9), _upright(1, 2, 8, 9)], [_upright(30, 31, 8, 9)]
    assert flap.single_flags([a[0], b[0], a[1]]) == [a, b]


# --- with the player's own data

def _gates(rs, saturn_cue, plan):
    """The course after the build's gate steps (tencourse.course_collision), and its placement."""
    sat = tc.load_saturn_course(saturn_cue, plan.path)
    pl = tc.course_placement(rs, sat, plan.template, min_coverage=plan.min_coverage, flag_start=plan.flag_start)
    with placed(pl.angle, pl.tx, pl.tz):
        cl = centreline(order_slices(sat, start_slice=pl.start_slice, direction=pl.direction, min_coverage=plan.min_coverage))
        return hide_unused_gates(far_start_as_checkpoint(sat, cl, tc.START_GATE_NEAR), cl), pl


_COURSES: dict = {}


@pytest.fixture
def courses(romset_zip: Path, saturn_cue: Path):
    """The wave, and each course after its gate steps, made once for this file (the fixtures of the inputs are function-scoped)."""
    if not _COURSES:
        rs = RomSet.from_zip(romset_zip)
        _COURSES.update(wave=flap.BannerWave.read(rs), all={plan.name: _gates(rs, saturn_cue, plan) for plan in tc.COURSES})
    return _COURSES["wave"], _COURSES["all"]


def _swing(frames):
    """(the most that a corner moves over the wave, the most from one step to the next, the last to the first too)."""
    pts = np.array([[q.p for q in f] for f in frames])
    return np.ptp(pts, axis=0).max(), np.abs(np.diff(np.concatenate([pts, pts[:1]]), axis=0)).max()


def _whole(frames, tall, name):
    """The cloth is as tall as a cloth at each step (a first version made the banners of Mountain and Island flat)."""
    heights = _heights(np.array([[q.p for q in f] for f in frames]))
    assert tall < heights.max(axis=1).min() and heights.max() < 4.7, name
    assert (heights.max(axis=1) - heights.max()).min() > -0.6, name


def test_the_arcade_wave(courses):
    wave, _ = courses
    assert len(wave.steps) == flap.STEPS
    tall = np.array([e.top[:, 0] - e.bottom[:, 0] for e in wave.steps])
    assert 3.3 < tall.min() and tall.max() < 4.1 and np.ptp([e.top[:, 1] for e in wave.steps], axis=0).max() > 2.0


def test_each_drawn_saturn_gate_has_the_arcade_wave(courses):
    wave, all_courses = courses
    for name, (sat, pl) in all_courses.items():
        meshes = sat.meshes[GATE_GROUP]
        gates = [p for p in sat.placements[GATE_GROUP] if 0 <= p.mesh < len(meshes) and len(meshes[p.mesh].vertices) in GATE_VERTICES]
        with placed(pl.angle, pl.tx, pl.tz):
            kept, still, props = split_gates(sat, wave)
            assert len(props) == len(gates) == (2 if name == "PACIFIC COAST" else 3), name      # (there one C.P. is hidden)
            assert len(kept.placements[GATE_GROUP]) == len(sat.placements[GATE_GROUP]) - len(gates), name
            assert len(still) == 6 * len(gates), name                                            # two posts of three faces
            assert {q.rgb for q in still} == {BROWN}, name
            letters = [sum(q.rgb == RED for q in lettered_quads(replace(sat, placements={GATE_GROUP: [p]}))) for p in gates]
        for prop, n in zip(props, letters):
            assert 3.0 < np.ptp([p[1] for q in prop.frames[0] for p in q.p]) < 6.0, name         # the whole cloth, with its ropes
            assert len(prop.frames) == flap.STEPS and prop.ticks == flap.TICKS and prop.start == 0, name
            assert {len(f) for f in prop.frames} == {len(prop.frames[0])}, name
            assert all(sum(q.rgb == RED for q in f) == n for f in prop.frames), name             # the lettering, both sides
            assert all(q.one_sided for q in prop.frames[0]), name                                # the cloth and the ropes have a
            turned = lambda q: (q.p[0], q.p[3], q.p[2], q.p[1])                                  # face for each side, so each side
            corners = {q.p for q in prop.frames[0] if q.rgb != RED}                              # has the light of its letters
            assert sum(turned(q) in corners for q in prop.frames[0]) >= 2 * 15, name
            _whole(prop.frames, 3.0, name)
            swing, step = _swing(prop.frames)
            assert 1.5 < swing < 3.0 and step < 0.5, name                                        # smooth, the loop's end too


def test_only_the_unified_packs_wave_the_banners(romset_zip, monkeypatch):
    from vrtools.arcade import shape
    rs = RomSet.from_zip(romset_zip)
    monkeypatch.setattr(shape, "blocks_base", lambda: None)
    assert tc.banner_wave(rs) is None
    monkeypatch.setattr(shape, "blocks_base", lambda: 0x300000)
    assert len(tc.banner_wave(rs).steps) == flap.STEPS


@pytest.fixture
def ps2_disc():
    cue = os.environ.get("VR_PS2_DISC")
    if not cue:
        pytest.skip("set VR_PS2_DISC to the .cue of the PS2 disc (Sega Ages 2500 Vol. 8)")
    from vrtools.ps2.disc import Ps2Disc
    return Ps2Disc(cue)


@pytest.mark.parametrize("index, name, flags", [(3, "MOUNTAIN", 7), (4, "ISLAND", 0), (5, "BELTWAY", 0)])
def test_the_ps2_banners_and_flags_have_the_arcade_motion(romset_zip, ps2_disc, index, name, flags):
    from vrtools.convert import ps2course as PC
    from vrtools.ps2.course import load_from_disc
    rs = RomSet.from_zip(romset_zip)
    course, frame = load_from_disc(ps2_disc, index), PC.Frame.for_host(rs, 0)
    assert course.name == name and len(course.banners) == 2
    atlas = course.atlases["cous00"]
    wave = flap.BannerWave.read(rs)
    for mesh in course.banners:
        still, frames = wave.frames(PC._faces([mesh], frame, atlas, course.atlases)[0])
        swing, step = _swing(frames)
        _whole(frames, 3.4, name)
        assert not still and len(frames) == flap.STEPS and 1.5 < swing < 3.0 and step < 0.5
    found = flap.single_flags(PC._faces(course.flags, frame, atlas, course.atlases)[0])
    assert len(found) == flags
    for faces in found:
        at, frames = flap.FlagWave.read(rs).frames(faces)
        assert np.allclose([q.p for q in frames[at]], [q.p for q in faces])      # the disc's own pose is one step of the motion
        pts = np.array([[q.p for q in f] for f in frames]).reshape(flap.STEPS, -1, 3)
        pole = np.abs(pts[0, :, 0] - pts[0, :, 0].min()) < 0.005
        assert np.ptp(pts[:, pole], axis=0).max() < 0.15 and np.ptp(pts, axis=0).max() > 1.0
