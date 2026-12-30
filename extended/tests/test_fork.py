"""vr-complete (docs/ROADMAP.md, report 24): a fork of a custom track (`vrtools.custom.fork_lines`, `custom.fork_road`) and its
road in the arcade's terms (`vrtools.convert.ps2course.fork_pieces`, the credits of `convert.road.road_tables`)."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from vrtools import coursekit, custom
from vrtools.arcade.ps2entry import has_split_lines
from vrtools.arcade.tgp import SURFACE_WALL
from vrtools.convert import ps2course as PC
from vrtools.convert.road import segment_credits, with_credits

SAMPLE = Path(__file__).resolve().parents[2] / "tools" / "vr" / "custom" / "sample_track.py"


def _ring(radius: float = 400.0, step: float = 3.0) -> np.ndarray:
    k = np.arange(0.0, 2 * np.pi, step / radius)
    return np.stack([radius * np.sin(k), radius * np.cos(k)], 1)


def _ground(line: np.ndarray, half: float = 30.0) -> np.ndarray:
    """A flat band of triangles under `line`, `half` units each side."""
    ahead = np.roll(line, -1, 0) - line
    ahead /= np.hypot(ahead[:, 0], ahead[:, 1])[:, None]
    right = np.stack([ahead[:, 1], -ahead[:, 0]], 1)
    tris = []
    for k in range(len(line)):
        a0, a1 = line[k] - half * right[k], line[k] + half * right[k]
        j = (k + 1) % len(line)
        b0, b1 = line[j] - half * right[j], line[j] + half * right[j]
        p = [np.array([q[0], 0.0, q[1]]) for q in (a0, a1, b1, b0)]
        tris += [(p[0], p[1], p[2]), (p[0], p[2], p[3])]
    return np.array(tris)


def test_a_fork_line_from_a_file_and_from_the_model(tmp_path):
    line = _ring()
    folder = tmp_path / "t"
    folder.mkdir()
    # a fork on the ring from its point 100 to its point 160, 15 units outside it, written against the race direction
    k = np.arange(100, 161)
    out = line[k] * (1 + 15.0 / 400.0 * np.sin(np.pi * (k - 100) / 60))[:, None]
    (folder / "fork.txt").write_text("".join(f"{x:.3f} {-z:.3f}\n" for x, z in out[::-1][::4]))
    track = custom.read_settings(folder)
    forks = custom.fork_lines(track, [], _ground(line), line)
    assert len(forks) == 1
    f, a, b = forks[0]
    assert (a, b) == (100, 160)                                  # the split comes first: the line was turned round
    assert np.hypot(*(f[0] - line[100])) < 1.0 and np.hypot(*(f[-1] - line[160])) < 1.0
    assert np.allclose(np.hypot(*np.diff(f, axis=0).T)[3:-3], coursekit.LINE_STEP, atol=0.5)
    # the same fork as an object of edges in the model, its edges in no order
    obj = ["mtllib track.mtl", "o road", "usemtl road"]
    obj += [f"v {x:.3f} 0 {-z:.3f}" for x, z in out[::4]]
    m = len(out[::4])
    obj += ["f 1 2 3", "o fork_west"] + [f"l {i + 1} {i + 2}" for i in reversed(range(m - 1))]
    (folder / "fork.txt").unlink()
    (folder / "track.obj").write_text("\n".join(obj) + "\n")
    (folder / "track.mtl").write_text("newmtl road\nKd 0.4 0.4 0.4\n")
    *_, model_forks = custom.read_model(track)
    assert len(model_forks) == 1 and len(model_forks[0]) == m
    assert len(custom.read_model(track)[0]) == 1                # the faces of the model stay
    g, a, b = custom.fork_lines(track, model_forks, _ground(line), line)[0]
    assert (a, b) == (100, 160) and np.allclose(g, f, atol=0.2)


def test_a_fork_that_cannot_be_a_fork_is_refused(tmp_path):
    line = _ring()
    folder = tmp_path / "t"
    folder.mkdir()
    track = custom.read_settings(folder)
    ground = _ground(line)

    def refused(points, match):
        (folder / "fork.txt").write_text("".join(f"{x:.3f} {-z:.3f}\n" for x, z in points))
        with pytest.raises(custom.CustomError, match=match):
            custom.fork_lines(track, [], ground, line)
    refused(line[100:161] * 1.05, "from the line")               # 20 units out at each end
    refused(np.vstack([line[-30:], line[:30]]), "start line")    # across the start line
    refused(line[100:110], "long")                               # 27 units
    refused(line[100:161] * 1.12, "from the line")
    far = line[100:161] * (1 + 0.2 * np.sin(np.linspace(0, np.pi, 61)))[:, None]
    refused(far, "not over the ground")                          # 80 units out in the middle: off the band of 30
    for k in range(5):
        (folder / f"fork{k + 2}.txt").write_text("".join(f"{x:.3f} {-z:.3f}\n" for x, z in line[100:161]))
    with pytest.raises(custom.CustomError, match="most"):
        custom.fork_lines(track, [], ground, line)


def test_the_walk_credits_the_other_quads_as_if_the_fork_was_not_there():
    from vrtools.arcade.tgp import Quad16
    pts = [(0.0, 10.0 * k) for k in range(40)]

    def quad(z0, z1, x0=-6.0, x1=6.0):
        return Quad16(((x0, 0, z1), (x1, 0, z1), (x1, 0, z0), (x0, 0, z0)), ((x0 + x1) / 2, 0, (z0 + z1) / 2), 0)
    lap = [quad(10.0 * k, 10.0 * k + 10) for k in range(40)]
    fork = [quad(100.0 + 20 * k, 120.0 + 20 * k, 30, 40) for k in range(5)]
    walk = lambda quads: segment_credits(pts, quads)
    credits = {40 + k: 10 + 2 * k for k in range(5)}
    segments = with_credits(walk, lap + fork, credits)
    assert [s.road_point for s in segments[:40]] == [s.road_point for s in walk(lap)]
    assert [s.road_point for s in segments[40:]] == [10, 12, 14, 16, 18]
    assert [s.index for s in segments] == list(range(45))
    assert with_credits(walk, lap, None) == walk(lap)


def test_the_sample_track_with_a_fork(tmp_path):
    subprocess.run([sys.executable, str(SAMPLE), str(tmp_path / "fork"), "FORK LONG", "2.4", "--fork"], check=True, capture_output=True)
    course = custom.course_source(tmp_path / "fork")
    assert set(course.paths) == {"NORMAL", "FORK1"}
    assert hasattr(course, "arcade_frame") and not has_split_lines(course)       # no C.P. gantries of the host: they stopped the build
    (length, split, join), = course.custom_report["forks"]
    assert length > 150 and 0 < split < join                     # 3 metres a point: about 570 metres
    assert course.custom_report["fork_road_triangles"] > 100
    conv = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    fork, col = conv.fork, conv.collision
    assert conv.report["fork_quads"] == len(fork.tarmac) > 60 and fork.walls
    # the road of the course keeps its width beside the fork: the road of the fork is not a part of its band
    assert all(abs((s.right - s.left) - 30.0) < 0.6 for s in conv.sections)
    # the credits go along the lap from the split to the join, and the other way in the reverse race
    n = len(conv.centreline)
    assert fork.credits == sorted(fork.credits) and fork.credits[-1] - fork.credits[0] > n // 8
    assert [(n - c) % n for c in fork.reverse_credits] == sorted((n - c) % n for c in fork.reverse_credits)
    first = col.n_tarmac - len(fork.tarmac)                      # (no pit lane: the forks' tarmac is last)
    assert col.quads[first:col.n_tarmac] == fork.tarmac
    # each point of the road of the fork is over a tarmac or verge quad, and no wall stands on a tarmac quad
    ground = PC.Ground(course.road, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    ids = np.flatnonzero(ground.kinds == PC.FORK_KIND)
    middles = ground.tris[ids][:, :, [0, 2]].mean(1)
    floor = [q for q, s in zip(col.quads, col.surface) if s != SURFACE_WALL]
    assert all(any(_inside(q, x, z) for q in floor) for x, z in middles)
    walls = [q for q, s in zip(col.quads, col.surface) if s == SURFACE_WALL]
    tarmac = col.quads[:col.n_tarmac]
    assert not [w for w in walls if any(not PC._apart(w, t, 1.0) for t in tarmac)]


def test_a_track_with_no_fork_converts_as_before(tmp_path):
    """The ground of a track with no fork keeps the kinds and the scan of before (no FORK path, no view of the ground)."""
    subprocess.run([sys.executable, str(SAMPLE), str(tmp_path / "ring"), "SAMPLE RING", "1.6"], check=True, capture_output=True)
    course = custom.course_source(tmp_path / "ring")
    assert set(course.paths) == {"NORMAL"} and course.custom_report["forks"] == []
    assert PC.FORK_KIND not in set(course.road[0].kinds.tolist())
    conv = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    assert conv.fork is None and conv.report["fork_quads"] == 0


def _inside(q, x, z):
    c = [(p[0], p[2]) for p in q.corners]
    cross = [(c[(k + 1) % 4][0] - c[k][0]) * (z - c[k][1]) - (c[(k + 1) % 4][1] - c[k][1]) * (x - c[k][0]) for k in range(4)]
    return all(v >= -0.05 for v in cross) or all(v <= 0.05 for v in cross)


REAL = Path(__file__).resolve().parents[2] / "tools" / "vr" / "custom" / "real_track.py"


def test_each_real_circuit_has_a_pit_lane_on_the_side_of_its_real_lane(tmp_path):
    """Report 24: tools/vr/custom/real_track.py gives each circuit a lane beside its start straight and the setting `pit`.
    It needs the map data of the circuits (`real_track.py fetch`, in $VR_TRACKS_SRC or /home/pc/vr-sets/tracks-src)."""
    import os
    src = Path(os.environ.get("VR_TRACKS_SRC", "/home/pc/vr-sets/tracks-src"))
    sides = {"interlagos": "left", "monaco": "right", "suzuka": "right", "spa": "right", "monza": "right", "le-mans": "right",
             "cota": "left", "laguna-seca": "left", "fuji": "right", "autopolis": "left"}
    if not all((src / f"{key}-relation.json").is_file() for key in sides):
        pytest.skip(f"no map data of the circuits in {src}")
    for key, side in sides.items():
        subprocess.run([sys.executable, str(REAL), "make", key, str(tmp_path / key), str(src)], check=True, capture_output=True)
        pit = [row for row in (tmp_path / key / "track.ini").read_text().splitlines() if row.startswith("pit =")]
        assert len(pit) == 1 and pit[0].endswith(" " + side), (key, pit)
        course = custom.course_source(tmp_path / key)
        assert set(course.paths) == {"NORMAL", "PIT01", "PIT00"}, key
        assert course.custom_report["pit_lane_points"] >= 40, key           # 3 metres a point: 120 metres or more


def test_the_circuits_of_the_release_are_ready_for_one_set():
    """The ten real circuits that come with the program (tools/games/vr/circuits): the plan of one custom pack takes them all, with
    four at most in one bank copy (five large tracks did not fit in bank 5), and each one keeps its attribution."""
    from collections import Counter
    from vrtools.arcade import pack
    folder = REAL.parents[2] / "games" / "vr" / "circuits"
    plan = pack.custom_pack(folder)
    names = [s.name for s in plan.slots if not isinstance(s, pack.Hidden)]
    assert names == ["INTERLAGOS", "MONACO", "SUZUKA", "SPA", "MONZA", "LE MANS", "COTA", "LAGUNA SECA", "FUJI SPEEDWAY", "AUTOPOLIS"]
    banks = Counter(s.bank for s in plan.slots if not isinstance(s, pack.Hidden))
    assert max(banks.values()) <= 4 and banks[7] <= 2              # (the rain keeps data in the upper half of bank 7)
    for track in pack.custom_tracks(folder):
        for name in ("track.obj", "track.ini", "line.txt"):
            assert "OpenStreetMap contributors" in (track / name).read_text()[:2000], (track.name, name)


def test_the_road_of_le_mans_has_no_folded_face_and_no_steep_hill():
    """His report of 2026-12-29 on Le Mans: gaps in the road before the tyre bridge, a broken pit entry, and barriers on the
    road in two corners. The corners had a radius below the half road, so the inner edges of the road pieces crossed. Each
    ground face of the finished track is now convex from above, each corner of the line has a radius of 34 metres or more,
    the lane stands beside a straight, and the road climbs 7 % at most."""
    import math
    folder = REAL.parents[2] / "games" / "vr" / "circuits" / "06-le-mans"
    points, faces, material = [], [], ""
    for row in (folder / "track.obj").read_text().splitlines():
        p = row.split()
        if p[:1] == ["v"]:
            points.append(tuple(map(float, p[1:4])))
        elif p[:1] == ["usemtl"]:
            material = p[1]
        elif p[:1] == ["f"] and material.startswith(("road", "kerb", "grass", "gravel")):
            faces.append((material, [points[int(i) - 1] for i in p[1:]]))
    for name, f in faces:
        n = len(f)
        turn = [(f[(k + 1) % n][0] - f[k][0]) * (f[(k + 2) % n][2] - f[(k + 1) % n][2]) -
                (f[(k + 1) % n][2] - f[k][2]) * (f[(k + 2) % n][0] - f[(k + 1) % n][0]) for k in range(n)]
        assert min(turn) > -0.05 or max(turn) < 0.05, (name, f)
        if name in ("road", "road_dark"):
            for a, b in zip(f, f[1:] + f[:1]):
                flat = math.hypot(a[0] - b[0], a[2] - b[2])
                assert abs(a[1] - b[1]) <= 0.07 * flat + 0.02, (name, a, b)
    line = [tuple(map(float, row.split())) for row in (folder / "line.txt").read_text().splitlines() if row[0] != "#"]
    n = len(line)
    ahead = [math.atan2(line[(k + 1) % n][0] - line[k][0], line[(k + 1) % n][1] - line[k][1]) for k in range(n)]
    radius = [12.0 / max(1e-6, abs((ahead[k] - ahead[k - 1] + math.pi) % (2 * math.pi) - math.pi)) for k in range(n)]
    assert min(radius) >= 34.0
    start, end = [float(v) for v in next(r for r in (folder / "track.ini").read_text().splitlines() if r.startswith("pit =")).split()[2:4]]
    assert all(r > 400.0 for k, r in enumerate(radius) if k >= start * n or k <= end * n)


def _fork_quads_off_their_line(conv) -> list:
    """(quad, degrees) of each fork tarmac quad whose stored direction is more than 45 degrees off the line of its fork at its
    nearest point (GitHub issue 8, report 4: at the mouth of a fork of Highland a quad lay across the road of the course and
    pointed 148 degrees off it, and the game showed its wrong-way warning in the reverse race)."""
    from vrtools.convert.collision import direction_attr
    lines = [np.asarray([(p[0], p[1]) for p in line], dtype=float) for line in conv.fork.lines]
    off = []
    for i, q in enumerate(conv.fork.tarmac):
        cx, cz = q.centre[0], q.centre[2]
        line = min(lines, key=lambda l: float(np.min(np.hypot(l[:, 0] - cx, l[:, 1] - cz))))
        k = int(np.argmin(np.hypot(line[:, 0] - cx, line[:, 1] - cz)))
        a, b = line[max(k - 1, 0)], line[min(k + 1, len(line) - 1)]
        diff = ((q.attr - direction_attr(b[0] - a[0], b[1] - a[1]) + 0x8000) & 0xFFFF) - 0x8000
        if abs(diff) > 0x2000:
            off.append((i, round(diff * 360 / 65536)))
    return off


def test_each_quad_of_a_fork_points_along_its_fork(tmp_path):
    """GitHub issue 8, report 4: the quads of a fork take the direction of the fork's line, and no band of a fork is wider than
    FORK_WIDE times the middle width of its fork (`ps2course._fork_bands`)."""
    subprocess.run([sys.executable, str(SAMPLE), str(tmp_path / "fork"), "FORK LONG", "2.4", "--fork"], check=True, capture_output=True)
    course = custom.course_source(tmp_path / "fork")
    conv = PC.convert(course, course.arcade_frame(PC.Frame(0.0, 0.0, 0.0)))
    assert _fork_quads_off_their_line(conv) == []
    widths = [np.hypot(q.corners[0][0] - q.corners[1][0], q.corners[0][2] - q.corners[1][2]) for q in conv.fork.tarmac]
    assert max(widths) <= PC.FORK_WIDE * float(np.median(widths)) + 2.0


def test_a_custom_track_goes_to_the_cache(tmp_path):
    """The builder keeps the slow steps of a course under the pickled course. A custom track could not be pickled, so each build
    of a custom pack converted each track again."""
    import pickle
    subprocess.run([sys.executable, str(SAMPLE), str(tmp_path / "ring"), "RING", "2.4"], check=True, capture_output=True)
    first, again = (pickle.dumps(custom.course_source(tmp_path / "ring")) for _ in range(2))
    assert first == again and pickle.loads(first).name == "RING"


def test_the_rain_data_starts_after_a_large_track():
    """The course data of the rain goes on in the upper half of bank 7. A large track that is past the start of that half moves it."""
    from vrtools.arcade.weather.carrier import COURSE_DATA_MORE, MORE_MARGIN, more_room
    bank, start, _ = COURSE_DATA_MORE
    data = bytearray(b"\xff" * 0x800000)
    assert more_room(data, bank, start) == start                    # an empty bank, as in the released sets
    data[bank * 0x100000 + 0x7ffff] = 0
    assert more_room(data, bank, start) == start                    # the last byte before the half
    data[bank * 0x100000 + 0x92345] = 0
    assert more_room(data, bank, start) >= 0x192346 + MORE_MARGIN


def test_the_reverse_block_keeps_off_the_storm_blocks():
    """The set of ten real circuits has 13 reverse races. Their block fitted in the last free run of the colour table only over a
    block of the storm, which a later step writes. It must go to the second megabyte then, as in the set with all courses."""
    from types import SimpleNamespace
    from vrtools.arcade import shape, tencourse
    from vrtools.arcade.weather import layout
    free = 0x2b7f10                                                # the end of the select pictures in that set
    program = bytearray(b"\0" * 0x200000)
    for lo, hi in ((free, 0x2c0000), (0x330000, 0x400000)):
        program[lo - 0x200000:hi - 0x200000] = b"\xff" * (hi - lo)
    with shape.using(13, blocks_base=0x300000):
        storm = [(b.start, b.start + b.size) for b in layout.blocks() if b.space == "program"]
        places = {count: tencourse.reverse_annex(SimpleNamespace(program=bytes(program)), count) for count in (8, 13)}
    assert places[8]["load"] == 0x2b7f20                           # a set with fewer courses keeps its place
    assert places[13]["load"] >= 0x330000
    for at in places.values():
        assert not any(lo < at["end"] and at["load"] < hi for lo, hi in storm)
