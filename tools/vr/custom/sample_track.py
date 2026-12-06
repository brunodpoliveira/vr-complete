#!/usr/bin/env python3
"""A sample custom track for the importer (docs/CUSTOM-TRACKS.md): it writes a folder with track.obj, track.mtl,
line.txt and track.ini. The track is made here from numbers: a road of 30 metres with grass beside it, over low
hills, with trees, three buildings and a ring of mountains. It has nothing from a game.

    python3 tools/vr/custom/sample_track.py OUT_FOLDER [NAME [SIZE]] [--pit] [--fork]

SIZE is the size of the course: the default 1.6 gives a lap of 2,230 metres, and 2.4 gives 3,340 metres. The importer
refuses a lap below 2,100 metres.

With --pit the track has a pit lane on the left of the start straight, with a pit wall between it and the road, and its
track.ini has the setting `pit` (docs/CUSTOM-TRACKS.md).

With --fork the track has a fork (report 24 of docs/ROADMAP.md): a second route on the right of the road from FORK[0] to
FORK[1] of the lap, with grass between the two routes, and the file fork.txt with its line.

The first corner after the start is a right-hand corner. This shows that a model keeps its left and right in the game."""
import math
import sys
from pathlib import Path

with_pit = "--pit" in sys.argv[1:]
with_fork = "--fork" in sys.argv[1:]
args = [a for a in sys.argv[1:] if a not in ("--pit", "--fork")]
out = Path(args[0])
name = args[1] if len(args) > 1 else "SAMPLE RING"
size = float(args[2]) if len(args) > 2 else 1.6             # the size of the course: each distance of the plan times this
out.mkdir(parents=True, exist_ok=True)

# The course from above, as control points (x to the right, z ahead): the start is at the first point and goes ahead.
CONTROL = [(0, 0), (0, 120), (40, 200), (130, 230), (210, 190), (230, 100), (300, 40), (330, -60), (270, -150), (160, -160),
           (110, -90), (60, -150), (-10, -190), (-60, -120), (-30, -60)]
ROAD, VERGE = 15.0, 23.0            # half the width of the road, and the reach of the grass from the middle (the road of an
                                    # arcade course is about 30 metres wide: tools/vr/custom/real_track.py, CIRCUITS)
CONTROL = [(x * size, z * size) for x, z in CONTROL]


def height(x, z):
    return 6.0 + 4.0 * math.sin(x / 85.0) * math.cos(z / 70.0) + 2.0 * math.sin((x + z) / 130.0)


def curve(points, step=6.0):
    res = []
    n = len(points)
    for k in range(n):
        a, b, c, d = points[k - 1], points[k], points[(k + 1) % n], points[(k + 2) % n]
        count = max(1, round(math.hypot(c[0] - b[0], c[1] - b[1]) / step))
        for i in range(count):
            t = i / count
            res.append(tuple(0.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t
                                   + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3) for j in range(2)))
    return res


centre = curve(CONTROL)
n = len(centre)
vertices, faces = [], {}            # faces: material -> lists of vertex numbers (from 1)


def vertex(x, y, z):
    vertices.append((x, y, -z))     # (an OBJ file has its z toward the viewer)
    return len(vertices)


def face(material, *ids):
    faces.setdefault(material, []).append(ids)


# The pit lane (--pit): along the start straight on the left, from PIT[0] to PIT[3] metres after the line. The road widens to
# the lane from PIT[0] to PIT[1], the pit wall stands between the road and the lane from PIT[1] to PIT[2], and the lane joins
# the road again up to PIT[3]. The lane is 11 metres wide, its near edge 24 metres from the middle of the road. The pit wall
# is a gap of 3 metres in the ground (the builder puts a wall at the edge of the ground), with a face of concrete in it that
# is a part of the picture only. The grass of the road ends at the pit wall, and the lane has no grass on its outer side there.
PIT = (10.0, 55.0, 185.0, 230.0)
LANE_OUT, LANE_IN, WALL_IN = 35.0, 24.0, 21.0
arc = [0.0]
for k in range(1, n):
    arc.append(arc[-1] + math.hypot(centre[k][0] - centre[k - 1][0], centre[k][1] - centre[k - 1][1]))
lap = arc[-1] + math.hypot(centre[0][0] - centre[-1][0], centre[0][1] - centre[-1][1])


def left_side(s):
    """The offsets to the left of the middle (as positive numbers): the outer edge of the grass, the outer edge of the lane,
    the inner edge of the lane, the outer edge of the grass of the road, the edge of the road."""
    if not with_pit or not PIT[0] <= s <= PIT[3]:
        return VERGE, ROAD, ROAD, ROAD, ROAD
    if PIT[1] <= s <= PIT[2]:
        return LANE_OUT, LANE_OUT, LANE_IN, WALL_IN, ROAD
    if s < PIT[1]:
        lane = ROAD + (LANE_OUT - ROAD) * min(1.0, (s - PIT[0]) / (PIT[1] - 10.0 - PIT[0]))
    else:
        lane = ROAD + (LANE_OUT - ROAD) * min(1.0, (PIT[3] - s) / (PIT[3] - PIT[2] - 10.0))
    return lane + VERGE - ROAD, lane, ROAD, ROAD, ROAD


# The fork (--fork): a second route on the right, from FORK[0] to FORK[1] of the lap. Its middle goes out from the middle of
# the road to FORK_OUT metres in FORK_RAMP metres, stays there, and comes back in FORK_RAMP metres. The road of the fork is
# 20 metres wide. Grass is between the two routes where they are apart.
FORK = (0.25, 0.42)
FORK_OUT, FORK_RAMP, FORK_HALF = 40.0, 90.0, 10.0


def fork_offset(s):
    """The offset of the middle of the fork to the right of the middle of the road at `s` metres of the lap, or None."""
    a, b = FORK[0] * lap, FORK[1] * lap
    if not with_fork or not a <= s <= b:
        return None
    t = min(1.0, (s - a) / FORK_RAMP, (b - s) / FORK_RAMP)
    return FORK_OUT * (3 * t * t - 2 * t * t * t)


def right_side(s):
    """The offsets to the right of the middle: the edge of the road, the inner edge of the fork, the outer edge of the fork,
    the outer edge of the grass. With no fork here, the fork has no width."""
    o = fork_offset(s)
    if o is None or o + FORK_HALF <= ROAD:
        return ROAD, ROAD, ROAD, VERGE
    inner = max(ROAD, o - FORK_HALF)
    return ROAD, inner, o + FORK_HALF, max(VERGE, o + FORK_HALF + 8.0)


def strip(material, a, b, c, d):
    """The quad a, b, c, d as two triangles, without a triangle that has no area (two of its corners at one place)."""
    for tri in ((a, b, c), (a, c, d)):
        p = [vertices[i - 1] for i in tri]
        if len({tuple(round(v, 4) for v in q) for q in p}) == 3:
            face(material, *tri)


# the road and the grass: a strip of quads along the course
rows = []
for k in range(n):
    (x, z), (xa, za), (xb, zb) = centre[k], centre[k - 1], centre[(k + 1) % n]
    d = math.hypot(xb - xa, zb - za)
    rx, rz = (zb - za) / d, -(xb - xa) / d           # to the right of the race direction
    left = left_side(arc[k])
    rows.append([vertex(x + rx * o, height(x + rx * o, z + rz * o), z + rz * o) for o in (*(-v for v in left), *right_side(arc[k]))])
for k in range(n):
    a, b = rows[k], rows[(k + 1) % n]
    strip("grass", a[0], a[1], b[1], b[0])
    strip("road", a[1], a[2], b[2], b[1])             # the pit lane, or the road where it joins the lane
    strip("pit_wall", a[2], a[3], b[3], b[2])         # the pit wall: a part of the picture only
    strip("grass", a[3], a[4], b[4], b[3])            # the grass of the road beside the pit wall
    face("road_dark" if (k // 4) % 2 else "road", a[4], a[5], b[5], b[4])
    strip("grass", a[5], a[6], b[6], b[5])            # the grass between the two routes of the fork
    strip("road", a[6], a[7], b[7], b[6])             # the road of the fork
    strip("grass", a[7], a[8], b[8], b[7])
# the start line: a white band across the road, a little over it
a, b = rows[0], rows[1]
(x0, y0, z0), (x1, y1, z1) = vertices[a[4] - 1], vertices[a[5] - 1]
(x2, y2, z2), (x3, y3, z3) = vertices[b[5] - 1], vertices[b[4] - 1]
lift = 0.05
band = [vertex(x0, y0 + lift, -z0), vertex(x1, y1 + lift, -z1),
        vertex(x1 + (x2 - x1) * 0.25, y1 + (y2 - y1) * 0.25 + lift, -(z1 + (z2 - z1) * 0.25)),
        vertex(x0 + (x3 - x0) * 0.25, y0 + (y3 - y0) * 0.25 + lift, -(z0 + (z3 - z0) * 0.25))]
face("paint_white", *band)
# the land: a grid of low ground under the course, as picture only
xs = [p[0] for p in centre]
zs = [p[1] for p in centre]
x_lo, x_hi, z_lo, z_hi = min(xs) - 120, max(xs) + 120, min(zs) - 120, max(zs) + 120
GRID = 40.0
cols, lines = int((x_hi - x_lo) / GRID) + 1, int((z_hi - z_lo) / GRID) + 1
land = [[vertex(x_lo + i * GRID, height(x_lo + i * GRID, z_lo + j * GRID) - 1.5, z_lo + j * GRID) for i in range(cols + 1)] for j in range(lines + 1)]
for j in range(lines):
    for i in range(cols):
        face("land" if (i + j) % 2 else "land_light", land[j][i], land[j][i + 1], land[j + 1][i + 1], land[j + 1][i])


def box(material, x, z, wx, wz, h):
    y = height(x, z) - 1.0
    low = [vertex(x + sx * wx, y, z + sz * wz) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    top = [vertex(x + sx * wx, y + h, z + sz * wz) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for k in range(4):
        face(material, low[k], low[(k + 1) % 4], top[(k + 1) % 4], top[k])
    face(material + "_roof", *top)


def tree(x, z, h=9.0):
    y = height(x, z) - 0.5
    base = [vertex(x + 2.2 * math.cos(a), y + 1.5, z + 2.2 * math.sin(a)) for a in (0.0, 2.1, 4.2)]
    tip = vertex(x, y + h, z)
    for k in range(3):
        face("tree", base[k], base[(k + 1) % 3], tip)


# trees beside the road, on both sides, and three buildings near the start
for k in range(0, n, 5):
    (x, z), (xb, zb) = centre[k], centre[(k + 1) % n]
    d = math.hypot(xb - x, zb - z)
    rx, rz = (zb - z) / d, -(xb - x) / d
    side = 1 if (k // 5) % 2 else -1
    if side < 0 and left_side(arc[k])[0] > VERGE:      # (no tree on the pit lane)
        continue
    if side > 0 and fork_offset(arc[k]) is not None:   # (no tree on the fork)
        continue
    tree(x + rx * side * (VERGE + 6), z + rz * side * (VERGE + 6), 8.0 + (k % 3))
box("building", -54, 30, 10, 22, 9)
box("building_red", -54, 85, 8, 12, 14)
box("building", 54, 60, 6, 10, 6)
if with_pit:                                          # the pit building, behind the lane
    box("building", -51, 140, 6, 28, 7)
# a ring of mountains far from the course
cx, cz, reach = (x_lo + x_hi) / 2, (z_lo + z_hi) / 2, max(x_hi - x_lo, z_hi - z_lo) * 0.62
for k in range(14):
    a0, a1 = 2 * math.pi * k / 14, 2 * math.pi * (k + 1) / 14
    p0 = vertex(cx + reach * math.cos(a0), 0.0, cz + reach * math.sin(a0))
    p1 = vertex(cx + reach * math.cos(a1), 0.0, cz + reach * math.sin(a1))
    am = (a0 + a1) / 2
    tip = vertex(cx + reach * 1.08 * math.cos(am), 70.0 + 25.0 * (k % 3), cz + reach * 1.08 * math.sin(am))
    face("mountain" if k % 2 else "mountain_dark", p0, p1, tip)

COLOURS = {"road": (0.38, 0.38, 0.40), "pit_wall": (0.80, 0.80, 0.78), "road_dark": (0.33, 0.33, 0.35), "grass": (0.25, 0.55, 0.22), "paint_white": (0.95, 0.95, 0.95),
           "land": (0.30, 0.48, 0.24), "land_light": (0.36, 0.54, 0.28), "tree": (0.08, 0.36, 0.14), "building": (0.72, 0.70, 0.62),
           "building_roof": (0.45, 0.20, 0.16), "building_red": (0.70, 0.25, 0.20), "building_red_roof": (0.30, 0.30, 0.34),
           "mountain": (0.52, 0.47, 0.42), "mountain_dark": (0.42, 0.38, 0.35)}
with open(out / "track.mtl", "w") as f:
    for material, (r, g, b) in COLOURS.items():
        f.write(f"newmtl {material}\nKd {r:.3f} {g:.3f} {b:.3f}\n\n")
with open(out / "track.obj", "w") as f:
    f.write("# A sample custom track, made by tools/vr/custom/sample_track.py\nmtllib track.mtl\no track\n")
    for x, y, z in vertices:
        f.write(f"v {x:.3f} {y:.3f} {z:.3f}\n")
    for material, group in faces.items():
        f.write(f"usemtl {material}\n")
        for ids in group:
            f.write("f " + " ".join(str(i) for i in ids) + "\n")
with open(out / "line.txt", "w") as f:
    f.write("# The line of the course: x z of each point (the frame of the model), in the race direction\n")
    for x, z in centre[::3]:
        f.write(f"{x:.2f} {-z:.2f}\n")
with open(out / "track.ini", "w") as f:
    f.write(f"# The settings of a custom track (docs/CUSTOM-TRACKS.md)\nname = {name}\nhost = bay bridge\nlevel = medium\nlaps = 5\n"
            "# checkpoints = 0.5\n" + (f"pit = {PIT[0] / lap:.3f} {PIT[3] / lap:.3f} left\n" if with_pit else ""))
if with_fork:
    fork = [k for k in range(n) if fork_offset(arc[k]) is not None]
    with open(out / "fork.txt", "w") as f:
        f.write("# The line of the fork: x z of each point (the frame of the model), from where it leaves the road to where it joins it\n")
        for k in fork[::3] + ([fork[-1]] if (len(fork) - 1) % 3 else []):
            (x, z), (xa, za), (xb, zb) = centre[k], centre[k - 1], centre[(k + 1) % n]
            d = math.hypot(xb - xa, zb - za)
            o = fork_offset(arc[k])
            f.write(f"{x + (zb - za) / d * o:.2f} {-(z - (xb - xa) / d * o):.2f}\n")
triangles = sum(len(ids) - 2 for group in faces.values() for ids in group)
print(f"{out}: {len(vertices)} points, {triangles} triangles, {len(COLOURS)} materials, a line of {len(centre[::3])} points")
