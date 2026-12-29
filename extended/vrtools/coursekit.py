"""vr-complete (docs/ROADMAP.md, M11 and M13): a course from plain data, in the shape of a `ps2.course.Ps2Course`.

The PS2 course path of the builder (`convert.ps2course.convert`, `arcade.ps2entry.convert_ps2_course`) makes an arcade
course from four things: a picture of the course, a ground for the cars, walls, and a line. This module makes these from
plain data, so a source that is not a PS2 disc can use the path: a course of the 32X ROM (`deluxe32x.course_source`) and a
custom track of the player (`custom.course_source`).

All input is in arcade units (one unit is about one metre), in the frame of the source: x to the right and z ahead when
the car stands on the start line, y up. The course that comes out has its points in the PS2 frame's sense: the start at
the origin, and the arcade point = the frame's translation - the point."""
from __future__ import annotations

import numpy as np

from vrtools.ps2.course import Ps2Course

LINE_STEP = 3.0            # the step of the course line that the builder gets
LINE_ROUND = 26            # the length of line that makes one point of the rounded line
WALL_STEP = 2.0            # the wall finder looks at the edge of a ground triangle in pieces of this length
WALL_HEIGHT = 4.0
GATE_HALF_WIDTH = 5.0


class CourseError(ValueError):
    """The data cannot make a course."""


def closed_curve(points, step: float) -> np.ndarray:
    """A smooth closed line through `points` (a Catmull-Rom curve), as points about `step` apart."""
    p = np.asarray(points, dtype=float)
    out = []
    for k in range(len(p)):
        a, b, c, d = p[k - 1], p[k], p[(k + 1) % len(p)], p[(k + 2) % len(p)]
        for t in np.arange(0.0, 1.0, 1.0 / max(1, int(round(float(np.hypot(*(c - b))) / step)))):
            out.append(0.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out)


def round_line(points, round_length: int = LINE_ROUND, step: float = LINE_STEP) -> tuple[np.ndarray, np.ndarray]:
    """The line for the builder from the points of a driving line (x, z): a curve through them, made round, as points
    `step` apart. Returns (the line, the fine curve of one point for each unit). A curve through points that are far apart
    turns very fast in a tight corner, and a driver of the arcade game that follows it turns about its own axis. So each
    point of the line is the mean of the curve over `round_length` units."""
    fine = closed_curve(points, 1.0)
    half = round_length // 2
    if half:
        wide = np.concatenate([fine[-half:], fine, fine[:half]])
        fine = np.stack([np.convolve(wide[:, j], np.ones(2 * half + 1) / (2 * half + 1), mode="valid") for j in range(2)], 1)
    return fine[::int(step)], fine


def ground_walls(tris: np.ndarray, index) -> np.ndarray:
    """The edges of the ground `tris` (triangles) where no other ground triangle goes on, at about the same height: a
    wall stands there, so that a car cannot leave the ground. Wall triangles, two for each piece. `index`: a
    `convert.ps2course._TriIndex` of `tris`."""
    walls = []

    def ground_at(x: float, z: float, h: float) -> bool:
        return any(abs(y - h) < 3.0 for _, y in index.at(x, z))
    for t in tris:
        area = (t[1][0] - t[0][0]) * (t[2][2] - t[0][2]) - (t[2][0] - t[0][0]) * (t[1][2] - t[0][2])
        for k in range(3):
            a, b = t[k], t[(k + 1) % 3]
            length = float(np.hypot(b[0] - a[0], b[2] - a[2]))
            if length < 1e-6:
                continue
            ex, ez = (b[0] - a[0]) / length, (b[2] - a[2]) / length
            nx, nz = (ez, -ex) if area > 0 else (-ez, ex)          # away from the triangle
            pieces = max(1, int(round(length / WALL_STEP)))
            run = None
            for i in range(pieces + 1):
                free = False
                if i < pieces:
                    m = a + (b - a) * ((i + 0.5) / pieces)
                    # (two places beyond the edge: a small gap between two triangles is not an edge of the ground)
                    free = not ground_at(m[0] + 0.15 * nx, m[2] + 0.15 * nz, m[1]) and not ground_at(m[0] + 0.6 * nx, m[2] + 0.6 * nz, m[1])
                if free and run is None:
                    run = i
                if not free and run is not None:
                    p, q = a + (b - a) * (run / pieces), a + (b - a) * (i / pieces)
                    top = np.array([0.0, WALL_HEIGHT, 0.0])
                    walls += [(p, q, q + top), (p, q + top, p + top)]
                    run = None
    return np.array(walls, dtype=float).reshape(-1, 3, 3)


class PlainCourse(Ps2Course):
    """A course of this module. (At the top of the module, not in `make_course`: the builder keeps the slow steps of a course in its
    cache under the pickled course, `arcade.precompute.cached_step`, and pickle cannot keep a class of a function.)"""
    plain_name = ""
    kit_shift = (0.0, 0.0)
    plain_pit = True                                     # (convert.ps2course: the rules for a pit lane of this module)

    @property
    def name(self) -> str:
        return self.plain_name

    @property
    def prefix(self) -> str:
        return self.plain_name[:3]

    def arcade_frame(self, frame):
        """The frame for this course: the host's height, and the middle of the course's picture at the middle of the
        arcade's map. A course can be larger than the room around the host's start (the map is 2048 units wide)."""
        return type(frame)(self.kit_shift[0], frame.ty, self.kit_shift[1])


def make_course(name: str, scenery: np.ndarray, colour_of: np.ndarray, colours, ground: np.ndarray, tarmac: np.ndarray,
                line: np.ndarray, gates: list, start_height: float | None = None, sky=((70, 120, 200), (220, 230, 250)),
                pit=None, one_sided: bool = False, forks=(), fork_ground=None):
    """The course `name`.
    - `scenery`: the triangles that the player sees (N, 3, 3). `colour_of`: for each one its entry of `colours`, a list
      of at most 256 (r, g, b).
    - `ground`: the triangles that the cars stand on (M, 3, 3). `tarmac`: for each one, True for road and False for a
      verge that slows the car. A wall goes at each edge of the ground.
    - `line`: the points (x, z) of the line for the builder, `LINE_STEP` apart, closed, in the race direction, the first
      one on the start and finish line (`round_line` makes it). Each point must be over the ground.
    - `gates`: the places (x, z) of the checkpoints, in the order of the lap. A gate goes at the line point nearest to
      each one.
    - `start_height`: the height of the ground at the first line point, when two grounds are one over the other there.
    - `sky`: the colours of the sky at the horizon and at the top.
    - `pit` (report 12 of docs/ROADMAP.md): (the points (x, z) of the middle of the pit lane, in the race direction, the place
      (x, z) of the pit box), or None. The lane is road of `ground` beside the road, apart from it (`custom.pit_lane`). The PS2
      course path makes the pit stop from them (`convert.ps2course.pit_lane`: the paths PIT01 and PIT00).
    - `one_sided` (report 26): each face of `scenery` is seen from its front only, the side its corners go anticlockwise
      around (the front of a face of an OBJ model). The arcade then does not draw its back. Without it, the arcade draws
      each face from both sides, and with no depth buffer a face seen from its back can come in front of nearer faces: a
      tunnel wall seen from outside, a roof seen from inside a tunnel.
    - `forks` (report 24): the line (x, z) of each fork, from the split to the join, in the race direction (`custom.fork_lines`).
      `fork_ground`: for each triangle of `ground`, True for road of a fork that is not road of the course (`custom.fork_road`).
      The PS2 course path makes the road of each fork from them (`convert.ps2course.fork_pieces`: the paths FORK1, FORK2, ...).
    The report of the course is its `source_report`."""
    from vrtools.convert.ps2course import _TriIndex
    from vrtools.ps2 import model, picture, vcp
    if len(colours) > 256:
        raise CourseError(f"{name}: {len(colours)} colours, 256 at most")
    if not len(ground) or not len(scenery) or len(line) < 16:
        raise CourseError(f"{name}: a course needs a picture, a ground and a line")
    index = _TriIndex(ground)
    heights = []
    for x, z in line:
        hits = [y for _, y in index.at(float(x), float(z))]
        if not hits:
            heights.append(heights[-1] if heights else 0.0)
        elif not heights:
            heights.append(start_height if start_height is not None and len(hits) > 1 else max(hits))
        else:
            heights.append(min(hits, key=lambda y: abs(y - heights[-1])))       # (under a bridge: the ground it is on)
    off_ground = sum(1 for x, z in line if not index.at(float(x), float(z)))
    tarmac_index = _TriIndex(ground[tarmac]) if tarmac.any() else None
    off_tarmac = sum(1 for x, z in line if tarmac_index is None or not tarmac_index.at(float(x), float(z)))
    step = np.roll(line, -1, axis=0) - line
    heading = np.arctan2(step[:, 0], step[:, 1])
    turn = np.degrees(np.abs((np.roll(heading, -1) - heading + np.pi) % (2 * np.pi) - np.pi)) / LINE_STEP
    origin = np.array([line[0][0], heights[0], line[0][1]])
    kinds = np.where(tarmac, vcp.KIND_TARMAC, vcp.KINDS_VERGE[0]).astype(np.uint32)
    if fork_ground is not None and len(forks):
        from vrtools.convert.ps2course import FORK_KIND
        kinds[np.asarray(fork_ground, dtype=bool)] = FORK_KIND
    road = vcp.CollisionSet((0, 0, 0, 0), 6.0, (-(ground - origin)).astype(np.float32), kinds, 0)
    wall_tris = ground_walls(ground, index)
    walls = vcp.CollisionSet((0, 0, 0, 0), 6.0, (-(wall_tris - origin)).astype(np.float32), np.zeros(len(wall_tris), np.uint32), 0)
    path = -(np.stack([line[:, 0], np.array(heights), line[:, 1]], 1) - origin)
    paths = {"NORMAL": path}
    if pit is not None:                                  # (the PS2 path reads x and z of these two paths)
        lane, box = np.asarray(pit[0], dtype=float), np.asarray([pit[1]], dtype=float)
        paths["PIT01"] = -(np.stack([lane[:, 0], np.zeros(len(lane)), lane[:, 1]], 1) - origin)
        paths["PIT00"] = -(np.stack([box[:, 0], np.zeros(1), box[:, 1]], 1) - origin)
    for k, fork in enumerate(forks):                    # (the PS2 path reads x and z of these paths)
        f = np.asarray(fork, dtype=float)
        paths[f"FORK{k + 1}"] = -(np.stack([f[:, 0], np.zeros(len(f)), f[:, 1]], 1) - origin)
    q = -(scenery - origin)                              # the picture, in the PS2 frame's sense
    # the picture: one mesh, each triangle with the texture place of its colour in a 16 by 16 atlas
    colour_of = np.asarray(colour_of)
    uv = np.stack([((colour_of % 16) + 0.5) / 16.0, ((colour_of // 16) + 0.5) / 16.0], 1)
    count = len(scenery) * 3
    mesh = model.Mesh(0, 0, q.reshape(-1, 3).astype(np.float32), np.zeros((count, 3), np.float32),
                      np.repeat(uv, 3, axis=0).astype(np.float32), np.full((count, 4), 128, np.uint8), 0, "cous00")
    table = np.zeros((256, 4), dtype=np.uint8)
    table[:, 3] = 255
    table[:len(colours), :3] = np.array(colours, dtype=np.uint8).reshape(-1, 3)
    atlas = picture.Picture(np.arange(256, dtype=np.uint8).reshape(16, 16), table)
    (r0, g0, b0), (r1, g1, b1) = sky
    sky_pal = np.array([(int(r0 + (r1 - r0) * k / 255), int(g0 + (g1 - g0) * k / 255), int(b0 + (b1 - b0) * k / 255), 255) for k in range(256)], dtype=np.uint8)
    sky_picture = picture.Picture(np.repeat(np.arange(256, dtype=np.uint8)[:, None], 256, axis=1), sky_pal)

    low, high = scenery[:, :, [0, 2]].reshape(-1, 2).min(0), scenery[:, :, [0, 2]].reshape(-1, 2).max(0)
    middle = (low + high) / 2

    # the checkpoints: a gate is two triangles whose middle is on the line
    gate_points = []
    for gx, gz in gates:
        c = path[int(np.argmin(np.hypot(line[:, 0] - gx, line[:, 1] - gz)))]
        w = GATE_HALF_WIDTH
        gate_points += [c + (-w, 0, 0), c + (w, 0, 0), c + (w, -4, 0), c + (-w, 0, 0), c + (w, -4, 0), c + (-w, -4, 0)]
    gate_array = np.array(gate_points, dtype=np.float32)
    gate_mesh = model.Mesh(0, 0, gate_array, np.zeros((len(gate_array), 3), np.float32), np.zeros((len(gate_array), 2), np.float32),
                           np.full((len(gate_array), 4), 128, np.uint8), 0, "cous00")
    course = PlainCourse(index=0, road=[road], walls=[walls], paths=paths, checkpoints=gate_mesh, sections=[mesh], props=[],
                         tunnels=[], shadows=[], split_sections=[mesh], split_props=[], atlases={"cous00": atlas},
                         skies={"sky0a": sky_picture, "sky0b": sky_picture})
    course.plain_name = name
    course.kit_shift = (float(origin[0] - middle[0]), float(origin[2] - middle[1]))
    course.one_sided_scenery = one_sided
    course.kit_origin = origin                           # (arcade.ps2entry: a point of the source in the PS2 frame is -(p - origin))
    course.source_report = {"triangles": len(scenery), "ground_triangles": len(ground), "tarmac_triangles": int(tarmac.sum()),
                            "wall_pieces": len(wall_tris) // 2, "line_points": len(line),
                            "line_points_off_the_ground": off_ground, "line_points_off_the_tarmac": off_tarmac,
                            "largest_turn_degrees_for_a_unit": round(float(turn.max()), 1),
                            "lap_units": round(float(np.hypot(*np.diff(np.vstack([line, line[:1]]), axis=0).T).sum()), 1),
                            "ground_size": tuple(round(float(v), 1) for v in high - low)}
    return course
