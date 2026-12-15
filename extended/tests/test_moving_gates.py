"""vr-complete (docs/STUDY-PROPS.md, section 10): the banners of the Saturn START and C.P. gates wave in the unified packs.

The Saturn code (0x06028842) plays each gate's mesh and the 4 meshes after it. The builder takes each placed gate as a moving
prop after the build's own gate steps (the far START gate with the C.P. banner, then the hidden C.P. gates)."""
from pathlib import Path

import pytest

from vrtools.arcade import tencourse as tc
from vrtools.arcade.romset import RomSet
from vrtools.convert.animated import FRAME_SETS, GATE_TICKS, gate_frame_sets, split_animated
from vrtools.convert.gates import GATE_FRAMES, GATE_GROUP, far_start_as_checkpoint, gate_quads, hide_unused_gates, lettered_quads
from vrtools.convert.geometry import placed
from vrtools.convert.lap import centreline, order_slices


def _gates(rs, saturn_cue, plan):
    """The course after the build's gate steps (tencourse.course_collision), the original course, and the placement."""
    sat = tc.load_saturn_course(saturn_cue, plan.path)
    pl = tc.course_placement(rs, sat, plan.template, min_coverage=plan.min_coverage, flag_start=plan.flag_start)
    with placed(pl.angle, pl.tx, pl.tz):
        cl = centreline(order_slices(sat, start_slice=pl.start_slice, direction=pl.direction, min_coverage=plan.min_coverage))
        return hide_unused_gates(far_start_as_checkpoint(sat, cl, tc.START_GATE_NEAR), cl), sat, pl


_COURSES: dict = {}


@pytest.fixture
def courses(romset_zip: Path, saturn_cue: Path):
    """Each course after its gate steps, made once for this file (the fixtures of the inputs are function-scoped)."""
    if not _COURSES:
        rs = RomSet.from_zip(romset_zip)
        _COURSES.update({plan.name: (plan, *_gates(rs, saturn_cue, plan)) for plan in tc.COURSES})
    return _COURSES


def test_each_drawn_gate_waves_through_five_frames(courses):
    for name, (plan, sat, _, pl) in courses.items():
        sets = gate_frame_sets(sat)
        meshes = sat.meshes[GATE_GROUP]
        placed_gates = [p for p in sat.placements[GATE_GROUP] if len(meshes[p.mesh].vertices) in (68, 96)]
        assert {p.mesh for p in placed_gates} == {s.first for s in sets}, name
        assert all(s.last - s.first + 1 == GATE_FRAMES and s.ticks == GATE_TICKS for s in sets), name
        assert not any(s.first <= n.last and n.first <= s.last for s in sets for n in FRAME_SETS.get(name, ())), name
        with placed(pl.angle, pl.tx, pl.tz):
            still, props = split_animated(sat, sets)
            assert len(props) == len(placed_gates), name                 # 3 gates, 2 on Pacific Coast (one C.P. is hidden)
            assert not any(len(meshes[p.mesh].vertices) in (68, 96) for p in still.placements[GATE_GROUP]), name
            for prop in props:
                p = sat.placements[GATE_GROUP][prop.placement]
                assert prop.start == 0 and len(prop.frames) == GATE_FRAMES, name
                assert prop.frames[0] == gate_quads(meshes[p.mesh], p, prop.placement), name   # frame 0: the gate as in the cells
                assert len({len(f) for f in prop.frames}) == 1, name     # each frame has the faces of the first
                assert len({sum(q.one_sided for q in f) for f in prop.frames}) == 1, name      # and its lettering, both sides
                first = {c for q in prop.frames[0] for c in q.p}
                for frame in prop.frames[1:]:
                    corners = {c for q in frame for c in q.p}
                    assert corners != first, name                         # the cloth moves
                    assert len(corners & first) >= 8, name               # the posts stay


def test_the_cells_keep_no_moving_gate(courses):
    """The gates' faces leave the cells: `lettered_quads` of the course without the moving gates has none of their faces."""
    for name, (plan, sat, _, pl) in courses.items():
        with placed(pl.angle, pl.tx, pl.tz):
            still, props = split_animated(sat, gate_frame_sets(sat))
            cells = lettered_quads(still)
            assert len(cells) == len(lettered_quads(sat)) - sum(len(p.frames[0]) for p in props), name


def test_the_wide_start_banner_has_its_frames(courses):
    """The far START gate (vr-complete report 15: Alpine, Diablo Canyon and Pacific Coast) has the C.P. banner, made as wide as
    the START banner: its 4 more frames come right after it, each as wide. On Pacific Coast that gate is no checkpoint, so
    `hide_unused_gates` hides it (the build report's 1 hidden gate there) and it does not move."""
    for name in ("ALPINE", "DIABLO CANYON", "PACIFIC COAST"):
        plan, sat, original, _ = courses[name]
        meshes, base = sat.meshes[GATE_GROUP], len(original.meshes[GATE_GROUP])
        assert len(meshes) == base + GATE_FRAMES, name
        drawn = any(p.mesh == base for p in sat.placements[GATE_GROUP])
        assert drawn == (name != "PACIFIC COAST"), name                 # Pacific Coast: no checkpoint there, so it is hidden
        start = next(m for m in original.meshes[GATE_GROUP] if len(m.vertices) == 96)
        width = max(v[0] for v in start.vertices) - min(v[0] for v in start.vertices)
        for k in range(GATE_FRAMES):
            m = meshes[base + k]
            assert m.index == base + k and len(m.vertices) == 68, name
            assert abs(max(v[0] for v in m.vertices) - min(v[0] for v in m.vertices) - width) < 0.05, (name, k)
        assert any(s.first == base for s in gate_frame_sets(sat)) == drawn, name     # a hidden gate gets no frame set


def test_only_the_unified_packs_move_the_gates(courses, monkeypatch):
    from vrtools.arcade import shape
    plan, sat, _, _ = courses["METROPOLIS"]
    monkeypatch.setattr(shape, "blocks_base", lambda: None)
    assert tc.course_frame_sets(plan.name, sat) == ()
    monkeypatch.setattr(shape, "blocks_base", lambda: 0x300000)
    assert tc.course_frame_sets(plan.name, sat) == gate_frame_sets(sat)
    plan, sat, _, _ = courses["AMAZON FALLS"]
    sets = tc.course_frame_sets(plan.name, sat)
    assert sets[:2] == FRAME_SETS["AMAZON FALLS"] and sets[2:] == gate_frame_sets(sat)   # the waterfalls, then the gates
