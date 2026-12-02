"""A disc car (vrtools.ps2.car) turned into arcade polygon objects, each no heavier than the arcade F-1's object in its slot (cars
stage 1; the spec's section 3, docs/superpowers/specs/2026-11-27-ps2-cars-design.md; the stage plan
docs/superpowers/plans/2026-11-27-cars-stage-1-convert.md gives the measurements behind every number here). The collapse is
`convert.quadric`, the drawing and the quality measure `convert.carlook`.

- FRAME. The arcade's car frame is the PS2 model frame turned through the origin: arcade = (−x, −y, −z) (`to_arcade`; the courses'
  own mapping, `ps2course`, without its translation). Nothing is moved: the ground stays at y 0, the origin between the axles.
- WINDING. The arcade's car records are drawn from one side only (bit 14 clear): from the side the drawn quad's first three corners'
  right-hand normal faces (docs/formats/model1-polygon-rom.md), and the stored normal, which only lights the quad, points the other
  way (the arcade F-1's own records). Each triangle is wound so that its right-hand normal points along the PS2's stored corner
  normals (`orient`).
- REDUCTION. Quadric edge collapse (`Simplifier`): every collapse moves two corners to the point that least moves the faces around
  them (Garland and Heckbert's error quadrics), with planes along the open borders and the colour seams, point quadrics at the
  corners of those borders and of sharp edges and on every corner of a small part (a rod, a plate), so that outlines, colour
  patches and thin parts keep their place; a collapse that turns a face over refused; the box kept (a corner on the box's faces
  stays there and the last corner holding a box face keeps a face). Triangles are then paired into quads by the course converter's
  own pairing (`ps2course.pair_triangles`) and chained into strips (`chains`); `fit` keeps, of the largest snapshots whose strips
  fit the cap, the one with the least gate score. The far model is built, not reduced (`far_hull`): closed blocks from the near
  model's body pieces' cross-sections, the rear wing from its own pieces, box wheels, each face coloured by what the near model
  shows from its side.
- WHEELS. Built, not reduced (`player_wheel`, `wheel_set`): prisms with the disc wheel's radius, width and colours, in the hub's
  frame for the player (the arcade spins and steers each with the matrix, [M] §3.2), four at the hubs in eight spin frames for the
  opponents ([M] §4). What the arcade program does to the wheels it draws (the rear wheels' scale, the wheel set's translation and
  its frames' turn) is read from the user's set (`arcade.cars.wheels.WheelDraw`, the whole-branch review's C1): `convert_car` is
  given it, nothing of it is typed here. SHADOWS (`shadow`): the outline seen from above as one strip across the car, flat at y 0.
- RECORDS. A car object is written as the arcade writes its cars (`encode`): every record advances the colour entry (one colour entry
  a record, `ArcadeObject.colours`), z mode 1 (the nearest corner), light mode 1, one-sided; a strip costs one record a polygon after
  its first record (the object's seed points stand for the first strip's).
- QUALITY. The gate (`carlook.drawn_error`, `ArcadeObject.quality`): each object as its records draw (decoded, one-sided, in its
  flat colours) against the unreduced disc part, from seven directions: the coverage error and the largest blob of differing
  pixels (uncovered, or a colour off), within QUALITY_BOUNDS (`ArcadeCar.failures` names the objects over them).
"""
from __future__ import annotations

import dataclasses
import math
import struct
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from vrtools.arcade import polyrom
from vrtools.arcade.cars import slots
from vrtools.arcade.cars.polyram import PolyObject
from vrtools.arcade.cars.wheels import WheelDraw
from vrtools.convert.carlook import (GATE_VIEWS, OFF_AXIS_VIEWS, SHEET_VIEWS, SILHOUETTE_PIXELS, VIEWS, Frame2D, ViewError, drawn_error,
                                     envelope_views, rasterise, view_matrix)
from vrtools.convert.ps2course import pair_triangles
from vrtools.convert.quadric import HOLD_WEIGHT, KEY_DECIMALS, MIN_AREA, Simplifier, welded_index
from vrtools.ps2.car import DiscCar, DiscMesh

RGB = tuple[int, int, int]
Point = tuple[float, float, float]

# --- the records -----------------------------------------------------------------------------------------------------------------

TYPE_QUAD, TYPE_POINT = 1, 2       # flag bits 0-1: a record with two points, or one (p1 := p0: a triangle's last corner)
ADVANCE = 0x1000                   # the colour entry advances before the record is drawn
Z_NEAREST = 1 << 10                # z mode 1: the polygon sorts at its nearest corner (the arcade's cars)
Z_FARTHEST = 2 << 10               # z mode 2: at its farthest (the arcade's shadows, under the car)
MOIRE = 0x2000                     # stippled: the arcade's shadows
TWO_SIDED = 0x4000                 # the back-face test skipped
LIGHT_MODE_1 = 1 << 17             # the arcade's car records' light mode
CAR_FLAGS = ADVANCE | Z_NEAREST | LIGHT_MODE_1
SHADOW_FLAGS = ADVANCE | Z_FARTHEST | MOIRE | TWO_SIDED
SHADOW_NORMAL = (0.0, -1.0, 0.0)   # the arcade's shadows' stored normal

# --- the places ------------------------------------------------------------------------------------------------------------------

WHEEL_SET_SIDES = 6                # the opponents' wheels: hexagonal prisms, as the arcade's
WHEEL_SET_FRAMES = 8               # the wheel set's spin frames (their turn: WheelDraw, read from the set)
PLAYER_WHEEL_SIDES = (8, 24)       # the player's wheels: the most sides in this range whose records fit the cap
HUB_SHARE = 0.45                   # a built wheel's rim radius over its radius where the disc wheel shows no step
RIM_SHARES = (0.3, 0.9)            # a measured rim outside this share of the radius is not taken
RIM_PLANE = 0.004                  # units: corners this near the outer face's plane are on it; a step shallower is flush

# --- fitting a cap, the far model, the bounds ------------------------------------------------------------------------------------

FIT_CANDIDATES = 6                 # `fit` weighs the six largest snapshots that fit by the gate (`gate_score`) and keeps the best

SCORE_PIXELS = 128                 # the views' size when `fit` ranks its candidates by the gate
QUALITY_BOUNDS = {                 # the gate's bounds (coverage error, defect) in every view, by object (the stage plan §5)
    **{n: (0.05, 0.01) for n in ("body", "body_damaged", "cockpit", "opponent_near")},   # a band of about a pixel round the
                                   # outline; no blob of differing pixels over 1 % of the part's drawing (an end plate, a fender)
    **{f"wheel_{w}": (0.20, 0.15) for w in ("fl", "fr", "rl", "rr")},              # a sharp-edged prism against a rounded tyre
}

# --- the liveries ----------------------------------------------------------------------------------------------------------------

PLAYER = "player"                  # scheme 0 of CAR0N
LIVERIES = tuple(f"livery{k}" for k in range(1, 8))   # the arcade's seven opponent colours: livery k from CARE0N's scheme k
SHARED = "shared"                  # drawn the same for the player and every opponent (shadows, the opponents' wheel set)
SHADOW_RGB = (0, 0, 0)


class CarConvertError(Exception):
    pass


def to_arcade(p: np.ndarray) -> np.ndarray:
    """PS2 model frame → arcade car frame: the courses' point reflection, nothing moved."""
    return -np.asarray(p, float)


# --- parts -------------------------------------------------------------------------------------------------------------------------

@dataclass
class Part:
    """Triangles in the arcade frame, wound to be seen from outside, with a colour per triangle for each scheme it is drawn in."""
    triangles: np.ndarray                   # (n, 3, 3)
    colours: dict[str, np.ndarray]          # scheme → (n, 3) uint8

    def __len__(self) -> int:
        return len(self.triangles)

    def materials(self) -> np.ndarray:
        """(n,) int: one id per distinct colour tuple across the schemes (a seam in any scheme is a seam)."""
        keys = np.concatenate([self.colours[k] for k in sorted(self.colours)], axis=1) if self.colours else np.zeros((len(self), 1))
        _, ids = np.unique(keys, axis=0, return_inverse=True)
        return ids.reshape(-1)

    def subset(self, keep: np.ndarray) -> "Part":
        return Part(self.triangles[keep], {k: v[keep] for k, v in self.colours.items()})

    @staticmethod
    def join(parts: list["Part"]) -> "Part":
        keys = set(parts[0].colours)
        return Part(np.concatenate([p.triangles for p in parts]), {k: np.concatenate([p.colours[k] for p in parts]) for k in keys})


def _right_normals(tris: np.ndarray) -> np.ndarray:
    return np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])


def orient(tris: np.ndarray, outward: np.ndarray) -> np.ndarray:
    """Each triangle's corners in the order whose right-hand normal points along `outward` (n, 3): two corners swapped where not."""
    out = tris.copy()
    flip = np.einsum("ij,ij->i", _right_normals(tris), outward) < 0
    out[flip, 1], out[flip, 2] = tris[flip, 2], tris[flip, 1]
    return out


def part_from_mesh(mesh: DiscMesh, colours: dict[str, np.ndarray], offset=(0.0, 0.0, 0.0), x_scale: float = 1.0) -> Part:
    """A disc mesh in the arcade frame (moved by `offset` in the PS2 frame first: a wheel to its hub), wound by its stored normals,
    its x scaled by `x_scale` about the origin (the rear wheels)."""
    tris = to_arcade(mesh.triangles + np.asarray(offset, float))
    outward = to_arcade(mesh.normals.mean(axis=1))
    tris = orient(tris, outward)
    if x_scale != 1.0:
        tris = tris.copy()
        tris[..., 0] /= x_scale
    keep = np.linalg.norm(_right_normals(tris), axis=1) > MIN_AREA
    return Part(tris[keep], {k: np.asarray(v, np.uint8)[keep] for k, v in colours.items()})


# --- quads, strips and records -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class CarQuad:
    p: tuple[Point, Point, Point, Point]    # wound to be seen from outside (a triangle repeats its last corner)
    colours: dict[str, RGB]


def _key(p) -> tuple:
    return tuple(round(float(v), KEY_DECIMALS) for v in p)


def _material_rgb(ids: np.ndarray) -> np.ndarray:
    """Material ids as colours 8 apart per channel: the pairing's colour test (within 6) then pairs one material only."""
    ids = np.asarray(ids, np.int64)
    return np.stack([(ids & 31) * 8, ((ids >> 5) & 31) * 8, ((ids >> 10) & 31) * 8], axis=1).astype(np.uint8)


def to_quads(part: Part) -> list[CarQuad]:
    """The part's triangles paired into quads by the course converter's pairing (one material, coplanar, convex), each keeping the
    winding of the triangle it started from."""
    if not len(part):
        return []
    mats = part.materials()
    first = {}
    for i, m in enumerate(mats):
        first.setdefault(int(m), i)
    quads, _ = pair_triangles(part.triangles, _material_rgb(mats))
    out = []
    for wq in quads:
        r, g, b = wq.rgb
        m = r // 8 + (g // 8 << 5) + (b // 8 << 10)
        i = first[m]
        out.append(CarQuad(wq.p, {k: tuple(int(c) for c in v[i]) for k, v in part.colours.items()}))
    return out


def _edges(p) -> list[tuple[int, tuple, tuple]]:
    ks = [_key(c) for c in p]
    return [(k, ks[k], ks[(k + 1) % 4]) for k in range(4) if ks[k] != ks[(k + 1) % 4]]


def _drawn(p, entry: int | None, exit: int | None) -> tuple[tuple, int]:
    """(D, link): the polygon `p` drawn entering by its edge `entry` (None: the strip's first, any edge but `exit`) and leaving by
    `exit` (None: the strip's last, link 2). A quad's corners are turned to start at the entry edge; a triangle (u, v, w) entered by
    (u, v) is drawn (u, v, w, w), so that its first three drawn corners are distinct and the back-face test holds for it."""
    edges = {k: (a, b) for k, a, b in _edges(p)}
    if entry is None:
        entry = next(k for k in edges if k != exit)
    if len(edges) == 4:
        d = tuple(p[(entry + m) % 4] for m in range(4))
        link = 2 if exit is None else (exit - entry) % 4
    else:
        u, v = edges[entry]
        corners = {_key(c): c for c in p}
        w = next(k for k in corners if k not in (u, v))
        d = (corners[u], corners[v], corners[w], corners[w])
        link = 2 if exit is None else {(v, w): 1, (w, u): 3}.get(edges[exit], 0)
    if exit is not None and link == 0:
        raise CarConvertError("a strip leaves a polygon by the edge it entered by")
    return d, link


def chains(quads: list[CarQuad]) -> list[list[tuple[tuple, int, int]]]:
    """Strips: lists of (drawn corners D, exit link, quad index). A record with link 1, 2 or 3 draws D = (old_p1, old_p0, p0, p1)
    and keeps (D1, D2), (D2, D3) or (D3, D0) as the next polygon's first edge, reversed: a polygon sharing an edge (wound the other
    way) with the previous one costs one record. A strip grows at both ends, always toward the unused neighbour with the fewest
    unused neighbours of its own, and starts at the unused quad with the fewest."""
    index: dict[tuple, list[tuple[int, int]]] = defaultdict(list)
    for i, q in enumerate(quads):
        for k, a, b in _edges(q.p):
            index[(a, b)].append((i, k))
    nbrs: list[list[tuple[int, int, int]]] = []       # quad → every (neighbour, my edge, its edge) of an edge they share: the
    for i, q in enumerate(quads):                     # two faces of a plate share all their edges, and the strip must enter the
        nbrs.append([(j, k, kj) for k, a, b in _edges(q.p)          # next face by the very edge it left the last one by
                     for j, kj in index.get((b, a), []) if j != i])
    used = [False] * len(quads)
    degree = [len({j for j, _, _ in n}) for n in nbrs]

    def take(i):
        used[i] = True
        for j in {j for j, _, _ in nbrs[i]}:
            degree[j] -= 1

    def pick(i, banned_edges):
        best = None
        for j, k, kj in nbrs[i]:
            if used[j] or k in banned_edges:
                continue
            if best is None or (degree[j], j) < (degree[best[0]], best[0]):
                best = (j, k, kj)
        return best

    out = []
    while not all(used):
        s = min((i for i in range(len(quads)) if not used[i]), key=lambda i: (degree[i], i))
        take(s)
        path = [s]
        entry_edge = {s: None}                         # quad → its edge index the strip enters it by
        exit_edge = {}
        while True:                                    # forward
            last = path[-1]
            banned = {entry_edge[last]} if entry_edge[last] is not None else set()
            nxt = pick(last, banned)
            if nxt is None:
                break
            j, k, kj = nxt
            exit_edge[last] = k
            entry_edge[j] = kj
            take(j)
            path.append(j)
        while True:                                    # backward from the first
            first = path[0]
            banned = {exit_edge[first]} if first in exit_edge else set()
            prv = pick(first, banned)
            if prv is None:
                break
            j, k, kj = prv
            entry_edge[first] = k
            exit_edge[j] = kj
            entry_edge[j] = None
            take(j)
            path.insert(0, j)
        out.append([_drawn(quads[i].p, entry_edge[i], exit_edge.get(i)) + (i,) for i in path])
    return out


def records_of(quads: list[CarQuad]) -> int:
    """The records `encode` writes for these quads: one a polygon and one a strip but the first (the seed points)."""
    if not quads:
        return 0
    cs = chains(quads)
    return sum(len(c) for c in cs) + len(cs) - 1


def _newell(p) -> np.ndarray:
    v = np.asarray(p, float)
    v = v - v[0]
    n = np.cross(v, np.roll(v, -1, axis=0)).sum(axis=0)
    ln = float(np.linalg.norm(n))
    return n / ln if ln > 0 else np.array([0.0, -1.0, 0.0])


def _record(flags: int, normal, p0, p1) -> bytes:
    return struct.pack("<I9f", flags, *normal, *p0, *p1)


def encode(quads: list[CarQuad], schemes: tuple[str, ...], flags: int = CAR_FLAGS,
           normal_of=None) -> tuple[bytes, int, dict[str, tuple[RGB, ...]]]:
    """(the object's words, its records, {scheme: one colour a record}). Every record advances the colour entry: record i draws
    with the object record's colour address + 1 + i. Seed points: the first strip's first edge. A strip's first record (link 0)
    takes the colour of the polygon after it. The stored normal is the quad's outward normal turned inward (`normal_of` overrides)."""
    if not quads:
        raise CarConvertError("no polygons to encode")
    cs = chains(quads)
    d0 = cs[0][0][0]
    out = bytearray(struct.pack("<6f", *d0[1], *d0[0]))
    cols: dict[str, list[RGB]] = {s: [] for s in schemes}
    records = 0
    for n, chain in enumerate(cs):
        d, _, i = chain[0]
        if n:
            out += _record(TYPE_QUAD | flags, (0.0, 0.0, 0.0), d[1], d[0])          # link 0: sets the first edge, draws nothing
            for s in schemes:
                cols[s].append(quads[i].colours[s])
            records += 1
        for d, link, i in chain:
            same = _key(d[2]) == _key(d[3])
            normal = normal_of(d) if normal_of else tuple(-_newell(d))
            out += _record((TYPE_POINT if same else TYPE_QUAD) | flags | (link << 8), normal, d[2], d[3])
            for s in schemes:
                cols[s].append(quads[i].colours[s])
            records += 1
    out += _record(0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    return bytes(out), records, {s: tuple(v) for s, v in cols.items()}


# --- the mirror ------------------------------------------------------------------------------------------------------------------

MIRROR_DEFECT = 0.005              # a part whose mirrored half differs from it by no more than this defect and
MIRROR_COVERAGE = 0.01             # this coverage error in any view is symmetric (`symmetric`)
ON_PLANE = 1e-4                    # units: a corner this near x 0 is on the mirror plane


def symmetric(part: Part) -> bool:
    """The part, drawn as the gate draws it, is its own x ≥ 0 half mirrored (the disc's cars are mirror images side to side in
    their corners and colours; their two sides' triangles are not always cut along the same diagonals, so the test is on the
    drawing, not on the triangles). The cockpits are not (the driver's side)."""
    if not len(part):
        return False
    whole = mirrored(half(part))
    scheme = next(iter(part.colours))
    err = drawn_error(part.triangles, part.colours[scheme], whole.triangles, whole.colours[scheme], np.ones(len(whole), bool),
                      size=SCORE_PIXELS)
    return all(e.defect <= MIRROR_DEFECT and e.coverage <= MIRROR_COVERAGE for e in err.values())


def half(part: Part) -> Part:
    """The part's x ≥ 0 half: triangles across the plane clipped there (a corner on it put exactly on it), winding kept."""
    tris, keep = [], []
    for i, t in enumerate(part.triangles):
        t = np.where(np.abs(t[:, :1]) < ON_PLANE, t * [0, 1, 1], t)
        x = t[:, 0]
        if np.all(x >= 0):
            tris.append(t)
            keep.append(i)
            continue
        if np.all(x <= 0):
            continue
        poly = []
        for k in range(3):
            a, b = t[k], t[(k + 1) % 3]
            if a[0] >= 0:
                poly.append(a)
            if (a[0] > 0) != (b[0] > 0) and a[0] != b[0] and (a[0] < 0 or b[0] < 0):
                f = a[0] / (a[0] - b[0])
                c = a + f * (b - a)
                c[0] = 0.0
                poly.append(c)
        for k in range(1, len(poly) - 1):
            tri = np.array([poly[0], poly[k], poly[k + 1]])
            if np.linalg.norm(np.cross(tri[1] - tri[0], tri[2] - tri[0])) > MIN_AREA:
                tris.append(tri)
                keep.append(i)
    keep = np.array(keep, int)
    return Part(np.array(tris).reshape(-1, 3, 3), {k: v[keep] for k, v in part.colours.items()})


def mirrored(part: Part) -> Part:
    """The half and its mirror image (x → −x, corners reversed so the image is seen from outside too); a triangle lying in the
    plane is not doubled."""
    flat = np.all(np.abs(part.triangles[..., 0]) < ON_PLANE, axis=1)
    image = part.triangles[~flat][:, ::-1] * [-1, 1, 1]
    return Part(np.concatenate([part.triangles, image]), {k: np.concatenate([v, v[~flat]]) for k, v in part.colours.items()})


# --- fitting a cap -----------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Fitted:
    part: Part                       # what was kept (triangles)
    quads: list[CarQuad]
    records: int
    disc_triangles: int
    disc_polygons: int               # the unreduced part's quads after pairing


def fit(part: Part, cap: int, step: int = 2, extra: list[CarQuad] = (), held: set | None = None,
        hold_weight: float = HOLD_WEIGHT) -> Fitted:
    """The best by the gate (`gate_score`) of the largest reductions of `part` whose quads' strips, with the `extra` quads, fit `cap`
    records: the part collapsed whole (`Simplifier`), and, when it is `symmetric`, its half collapsed and mirrored (the records
    spent once, the two sides the same); of each, the FIT_CANDIDATES largest snapshots that fit are weighed; `held` corners (keys)
    are held in place by the collapse. CarConvertError when even the floor of the reduction does not fit."""
    extra = list(extra)
    quads = to_quads(part)
    disc_polygons = len(quads)
    if records_of(quads + extra) <= cap:
        return Fitted(part, quads + extra, records_of(quads + extra), len(part), disc_polygons)
    candidates = []
    for mirror in ((False, True) if symmetric(part) else (False,)):
        candidates += _fitting(part, cap, step, extra, mirror, held, hold_weight)
    if not candidates:
        raise CarConvertError(f"{len(part)} triangles do not fit {cap} records even at the reduction's floor")
    sub, q, r = min(candidates, key=lambda c: (round(gate_score(part, c[1]), 4), -len(c[1])))
    return Fitted(sub, q, r, len(part), disc_polygons)


def _fitting(part: Part, cap: int, step: int, extra: list[CarQuad], mirror: bool,
             held: set | None = None, hold_weight: float = HOLD_WEIGHT) -> list[tuple[Part, list[CarQuad], int]]:
    """(part kept, quads, records) of the FIT_CANDIDATES largest snapshots of the collapse (of the half, mirrored, when `mirror`)
    that fit `cap`."""
    source = half(part) if mirror else part
    simp = Simplifier(source.triangles, source.materials(), held, hold_weight)
    n = simp.faces()
    snaps = simp.levels(list(range(n, 3, -max(1, step // 2 if mirror else step))))
    have = sorted(snaps)                                  # ascending face counts reached
    welded = welded_index(source.triangles)
    pairs = None if mirror else mirror_twins(source)
    cache = {}

    def evaluate(c):
        if c not in cache:
            tris, idx = snaps[c]
            sub = Part(tris, {k: v[welded[idx]] for k, v in source.colours.items()})
            if mirror:
                sub = mirrored(sub)
            elif pairs[1]:
                sub = _paired(sub, pairs, welded[idx], cap, extra)
            q = to_quads(sub) + extra
            cache[c] = (sub, q, records_of(q) if len(sub) else cap + 1)
        return cache[c]

    if not have or evaluate(have[0])[2] > cap:
        return []
    lo, hi = 0, len(have) - 1
    while lo < hi:                                        # the largest count that fits
        mid = (lo + hi + 1) // 2
        if evaluate(have[mid])[2] <= cap:
            lo = mid
        else:
            hi = mid - 1
    fits = [k for k in range(max(0, lo - FIT_CANDIDATES), min(lo + FIT_CANDIDATES, len(have)))   # records are not strictly
            if evaluate(have[k])[2] <= cap]                                                       # monotonic: look either side
    return [evaluate(have[k]) for k in sorted(fits, reverse=True)[:FIT_CANDIDATES]]


def _vertices(tris: np.ndarray, sx: float = 1.0) -> tuple[int, frozenset]:
    return len(tris), frozenset(tuple(np.round(p * [sx, 1, 1], 3) + 0.0) for p in tris.reshape(-1, 3))


def mirror_twins(part: Part) -> tuple[np.ndarray, list[tuple[int, int]]]:
    """(each triangle's piece, the pairs of pieces that are each other's mirror image: the same triangles' corners mirrored, to
    1/1000, and the same colours)."""
    pieces = parts_of(part) if len(part) else []
    piece_of = np.zeros(len(part), int)
    for i, g in enumerate(pieces):
        piece_of[g] = i
    keys = {}
    for i, g in enumerate(pieces):
        keys.setdefault((_vertices(part.triangles[g])[0], tuple(sorted(map(tuple, np.concatenate(
            [part.colours[k][g] for k in sorted(part.colours)], axis=1).tolist())))), []).append(i)
    pairs = []
    for group in keys.values():
        for a_, i in enumerate(group):
            for j in group[a_ + 1:]:
                gi, gj = pieces[i], pieces[j]
                if _vertices(part.triangles[gi], -1.0) == _vertices(part.triangles[gj]) != _vertices(part.triangles[gi]):
                    pairs.append((i, j))
    return piece_of, pairs


def _paired(sub: Part, pairs, source_index: np.ndarray, cap: int, extra) -> Part:
    """The reduced part with every pair of mirror twins treated alike (fix round 4): where the collapse left the two differently,
    both take the richer one's result (it and its mirror image), or, if that is over `cap`, the poorer one's; an empty part when
    neither fits."""
    piece_of, twins = pairs
    of = piece_of[source_index]
    odd = [(i, j) for i, j in twins if _vertices(sub.triangles[of == i], -1.0) != _vertices(sub.triangles[of == j])]
    if not odd:
        return sub
    for richer in (True, False):
        drop, add_t, add_c = np.zeros(len(sub), bool), [], {k: [] for k in sub.colours}
        for i, j in odd:
            ni, nj = int((of == i).sum()), int((of == j).sum())
            src, dst = (i, j) if (ni >= nj) == richer else (j, i)
            drop |= of == dst
            m = of == src
            add_t.append(sub.triangles[m][:, ::-1] * [-1, 1, 1])
            for k in sub.colours:
                add_c[k].append(sub.colours[k][m])
        out = Part(np.concatenate([sub.triangles[~drop]] + add_t),
                   {k: np.concatenate([sub.colours[k][~drop]] + add_c[k]) for k in sub.colours})
        if records_of(to_quads(out) + list(extra)) <= cap:
            return out
    return Part(np.zeros((0, 3, 3)), {k: np.zeros((0, 3), np.uint8) for k in sub.colours})


def coloured_triangles(quads: list[CarQuad], scheme: str) -> tuple[np.ndarray, np.ndarray]:
    """(triangles, colours) of the quads (each split in two, a triangle once) in `scheme`."""
    tris, cols = [], []
    for q in quads:
        a, b, c, d = (np.asarray(x, float) for x in q.p)
        for t in ((a, b, c),) + (((a, c, d),) if _key(c) != _key(d) and _key(d) != _key(a) else ()):
            tris.append(t)
            cols.append(q.colours[scheme])
    return np.array(tris).reshape(-1, 3, 3), np.array(cols, np.uint8).reshape(-1, 3)


def gate_score(reference: Part, quads: list[CarQuad], size: int = SCORE_PIXELS) -> float:
    """The gate, coarse and on the quads (one-sided as their records will draw them), as one number to rank candidates by: the
    worst view's defect, twice, and its coverage error."""
    scheme = next(iter(reference.colours))
    tris, cols = coloured_triangles(quads, scheme)
    err = drawn_error(reference.triangles, reference.colours[scheme], tris, cols, np.ones(len(tris), bool), size=size)
    return 2 * max(e.defect for e in err.values()) + max(e.coverage for e in err.values())


def quad_triangles(quads: list[CarQuad]) -> np.ndarray:
    tris = []
    for q in quads:
        a, b, c, d = (np.asarray(x, float) for x in q.p)
        tris.append((a, b, c))
        if _key(c) != _key(d) and _key(d) != _key(a):
            tris.append((a, c, d))
    return np.array(tris).reshape(-1, 3, 3)


# --- the shadows -------------------------------------------------------------------------------------------------------------------

SHADOW_GRID = 0.01                 # units: the outline's raster
SHADOW_LIFT = 0.0                  # the arcade's shadows lie at y 0


def half_widths(tris: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(z, half width) along the car: the plan view's widest |x| at each SHADOW_GRID row of z (the outline seen from above)."""
    frame_lo = tris[..., 2].min()
    zs = np.arange(frame_lo, tris[..., 2].max() + SHADOW_GRID, SHADOW_GRID)
    w = np.zeros(len(zs))
    for t in tris:
        z0, z1 = t[:, 2].min(), t[:, 2].max()
        i0, i1 = int(np.searchsorted(zs, z0)), int(np.searchsorted(zs, z1, side="right"))
        for i in range(i0, i1):
            z = zs[i]
            xs = []
            for k in range(3):
                p, q = t[k], t[(k + 1) % 3]
                if (p[2] - z) * (q[2] - z) <= 0 and p[2] != q[2]:
                    f = (z - p[2]) / (q[2] - p[2])
                    xs.append(abs(p[0] + f * (q[0] - p[0])))
                elif p[2] == z:
                    xs.append(abs(p[0]))
            if xs:
                w[i] = max(w[i], max(xs))
    keep = w > 0
    return zs[keep], w[keep]


def simplify_profile(z: np.ndarray, w: np.ndarray, stations: int) -> list[int]:
    """Indices of `stations` points of the profile (its two ends kept) whose polyline least departs from it: repeatedly drop the
    point whose removal adds the least area (Visvalingam), the polyline staying at or outside the profile nowhere required."""
    keep = list(range(len(z)))
    if len(keep) <= stations:
        return keep

    def cost(i):
        a, b, c = keep[i - 1], keep[i], keep[i + 1]
        return abs((z[b] - z[a]) * (w[c] - w[a]) - (z[c] - z[a]) * (w[b] - w[a])) / 2

    while len(keep) > stations:
        i = min(range(1, len(keep) - 1), key=cost)
        keep.pop(i)
    return keep


def shadow(tris: np.ndarray, cap: int) -> list[CarQuad]:
    """The car's outline seen from above as a strip across the car: `cap` + 1 stations along z, a quad between each two, each as
    wide as the outline there; flat at y 0; colour SHADOW_RGB. One strip: `cap` records."""
    z, w = half_widths(tris)
    idx = simplify_profile(z, np.maximum(w, 0.02), cap + 1)
    pts = [(float(z[i]), float(max(w[i], 0.02))) for i in idx]
    quads = []
    for (za, wa), (zb, wb) in zip(pts, pts[1:]):
        a, b = (wa, SHADOW_LIFT, za), (-wa, SHADOW_LIFT, za)
        c, d = (-wb, SHADOW_LIFT, zb), (wb, SHADOW_LIFT, zb)
        quads.append(CarQuad((a, b, c, d), {SHARED: SHADOW_RGB}))
    return quads


# --- the wheels --------------------------------------------------------------------------------------------------------------------

def _dominant(colours: np.ndarray) -> RGB:
    if not len(colours):
        return (40, 40, 40)
    vals, counts = np.unique(colours.reshape(-1, 3), axis=0, return_counts=True)
    return tuple(int(v) for v in vals[np.argmax(counts)])


@dataclass(frozen=True)
class WheelLook:
    """What a built wheel takes from a disc wheel: its colours and the shape of its outer face's recess."""
    tread: RGB                       # the commonest colour of the tread (faces across the axle)
    sidewall: RGB                    # the commonest colour of the outer face beyond the rim
    hub: RGB                         # the mean colour of the outer face within the rim (the disc's lighter greys there)
    rim: float                       # the rim's radius over the wheel's: where the outer face steps in to the hub
    depth: float                     # how far the hub stands in from the outer face (0: flush)
    mark: RGB = (60, 60, 60)         # the lightest grey of the disc wheel (its rim): every other sector of the outer ring, so the
                                     # wheel shows its turn (the default is a made-up placeholder: wheel_look always measures it)


def wheel_look(car: DiscCar, k: int) -> WheelLook:
    """Wheel `k`'s tyre-picture colours and its outer face's step, measured on its mesh in the hub's frame (the outside toward
    the hub's side of the car: +x in the models' frame for a left wheel)."""
    w = car.wheels[k]
    tris, rgb, outward = w.mesh.triangles, w.mesh.colours(car.schemes.tyres), (1.0 if w.hub[0] > 0 else -1.0)
    n = _right_normals(tris)
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    side = np.abs(n[:, 0]) > 0.7
    rmax = float(np.hypot(tris[..., 1], tris[..., 2]).max())
    x = tris[..., 0] * outward                                       # outward along the axle
    r = np.hypot(tris[..., 1], tris[..., 2])
    x_out = float(x.max())
    on_face = side[:, None] & (np.abs(x - x_out) <= RIM_PLANE)
    rim = float(r[on_face].min()) / rmax if on_face.any() else HUB_SHARE
    inner = side[:, None] & (r < rim * rmax * 0.98)
    depth = max(0.0, x_out - float(np.median(x[inner]))) if inner.any() else 0.0
    rim = rim if RIM_SHARES[0] <= rim <= RIM_SHARES[1] else HUB_SHARE
    centre_r = np.hypot(tris.mean(axis=1)[:, 1], tris.mean(axis=1)[:, 2])
    within = side & (centre_r <= rim * rmax)
    hub = tuple(int(round(v)) for v in rgb[within].astype(float).mean(axis=0)) if within.any() else _dominant(rgb[side])
    mark = tuple(int(v) for v in rgb[np.argmax(rgb.astype(int).sum(axis=1))])
    return WheelLook(_dominant(rgb[~side]), _dominant(rgb[side & ~within]), hub, rim, depth if depth >= RIM_PLANE else 0.0, mark)


def _polygon_quads(points: list[Point]) -> list[tuple[Point, Point, Point, Point]]:
    """A convex polygon's corners as quads sharing its first corner (a triangle last, its third corner repeated, when odd)."""
    n = len(points)
    out = []
    for k in range(1, n - 1, 2):
        c = points[k + 2] if k + 2 < n else points[k + 1]
        out.append((points[0], points[k], points[k + 1], c))
    return out


def wheel_prism(hub, radius: float, x_in: float, x_out: float, angle: float, look: WheelLook, schemes: tuple[str, ...], sides: int,
                ring: bool = True, lip: bool = False, inner: bool = True) -> list[CarQuad]:
    """A wheel as a closed prism of `sides` (arcade frame) about `hub`: its tread between x_in and x_out (the car's centre side and
    the outside, about the hub) and its inner face; its outer face, when `ring`, a ring in the sidewall's colour out to the disc
    wheel's rim (`look.rim`) round the hub's polygon in the hub's colour, the hub stepped in by `look.depth` behind a lip when `lip`
    (the step's faces, lit each its own way, show the turn); else one polygon in the sidewall's colour. Turned by `angle` about the
    axle (atan2(y, z) from the hub). Every face wound to be seen from outside; the colours the same in every scheme. `inner` False
    leaves the inner face out (never for a wheel that is drawn: a wheel seen past the car would be an open bracket)."""
    hub = np.asarray(hub, float)
    sign = 1.0 if x_out > x_in else -1.0
    out_dir = np.array([sign, 0.0, 0.0])
    a = [angle + 2 * math.pi * k / sides for k in range(sides)]

    def at(x, r, t):
        return (float(hub[0] + x), float(hub[1] + r * math.sin(t)), float(hub[2] + r * math.cos(t)))

    def radial(t):
        return np.array([0.0, math.sin(t), math.cos(t)])

    faces = []                                            # (corners, colour, outward)
    for k in range(sides):
        t0, t1 = a[k], a[(k + 1) % sides]
        faces.append(((at(x_in, radius, t0), at(x_out, radius, t0), at(x_out, radius, t1), at(x_in, radius, t1)), look.tread,
                      radial(t0 + math.pi / sides)))
    if ring:
        hr = look.rim * radius
        x_hub = x_out - sign * look.depth if lip else x_out
        for k in range(sides):
            t0, t1 = a[k], a[(k + 1) % sides]
            faces.append(((at(x_out, radius, t0), at(x_out, hr, t0), at(x_out, hr, t1), at(x_out, radius, t1)),
                          look.mark if k % 2 else look.sidewall, out_dir))          # alternating sectors: the turn shows
            if lip and look.depth > 0:
                faces.append(((at(x_out, hr, t0), at(x_hub, hr, t0), at(x_hub, hr, t1), at(x_out, hr, t1)), look.sidewall,
                              -radial(t0 + math.pi / sides)))
        faces += [(q, look.hub, out_dir) for q in _polygon_quads([at(x_hub, hr, t) for t in a])]
    else:
        faces += [(q, look.sidewall, out_dir) for q in _polygon_quads([at(x_out, radius, t) for t in a])]
    if inner:
        faces += [(q, look.sidewall, -out_dir) for q in _polygon_quads([at(x_in, radius, t) for t in a])]
    out = []
    for q, col, outward in faces:
        if float(_newell(q) @ outward) < 0:
            q = (q[0], q[3], q[2], q[1])
        out.append(CarQuad(q, {s: col for s in schemes}))
    return out


def _wheel_sides(w, outside_negative: bool) -> tuple[float, float]:
    """(x_in, x_out) of a disc wheel about its hub in the arcade frame: its mesh's extent across the car, the outside away from the
    car's centre line (`outside_negative`: the car's left, −x in the arcade frame)."""
    xs = -w.mesh.triangles[..., 0]
    lo, hi = float(xs.min()), float(xs.max())
    return (hi, lo) if outside_negative else (lo, hi)


# --- the car -----------------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Candidate:
    """One of the lighter copy's two candidates (`lighter_copy`)."""
    label: str                               # "collapse" or "pieces, then collapse"
    coverage: float                          # worst coverage error in CHOICE_VIEWS against the full body
    defect: float                            # worst defect there
    records: int
    left_out: tuple[str, ...]                # the whole pieces it leaves out, described
    share: float                             # their share of the body's surface
    gate_coverage: float = 0.0               # its seven-view gate (worst coverage error, worst defect) against the full body
    gate_defect: float = 0.0
    over: str = ""                           # the lighter copy's chase candidate: where its gate is over today's (views outside
                                             # the chase views only), e.g. "front defect 0.0207 > 0.020"


@dataclass(frozen=True)
class ArcadeObject:
    poly: PolyObject
    colours: dict[str, tuple[RGB, ...]]      # scheme → one colour a record (record i: the object record's colour address + 1 + i)
    disc_triangles: int                      # of the part it was made from (0: made here, the shadows and the wheel set)
    disc_polygons: int                       # that part after pairing
    polygons: int                            # drawn polygons kept
    quality: dict[str, ViewError] | None     # the gate (`carlook.drawn_error`): the object as its records draw against the unreduced
                                             # part, per view (None: made here, nothing to compare: the shadows, the wheel set)
    left_out: tuple[str, ...] = ()           # the whole parts of the disc part left out to fit (`fit_by_parts`), described
    chosen: str = ""                         # the lighter copy: which candidate was taken (`lighter_copy`)
    candidates: tuple = ()                   # the lighter copy: each candidate weighed (`Candidate`)

    def worst(self) -> tuple[float, float]:
        """(the worst view's coverage error, the worst view's defect)."""
        return (max(v.coverage for v in self.quality.values()), max(v.defect for v in self.quality.values()))

    @property
    def records(self) -> int:
        return self.poly.records

    def colour_entries(self) -> int:
        return sum(len(v) for v in self.colours.values())

    def drawn(self, scheme: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(triangles (n, 3, 3), colours (n, 3), one-sided (n,)) as the arcade draws the object's words in `scheme`: decoded by
        `polyrom` (strips, links, the colour entry advanced per record), each drawn quad split in two."""
        obj = polyrom.decode_object(self.poly.words, 0)
        tris, cols, culled = [], [], []
        for q in polyrom.quads(obj, tex_adr=-1):              # record i draws with entry i (the advance comes first)
            a, b, c, d = (np.asarray(x, float) for x in q.p)
            col = self.colours[scheme][q.tex_adr]
            for t in ((a, b, c), (a, c, d)):
                if np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) > MIN_AREA:
                    tris.append(t)
                    cols.append(col)
                    culled.append(not q.flags & TWO_SIDED)
        return np.array(tris).reshape(-1, 3, 3), np.array(cols, np.uint8).reshape(-1, 3), np.array(culled, bool)


@dataclass(frozen=True)
class ArcadeCar:
    index: int
    name: str
    objects: dict[str, ArcadeObject]         # one per slots.CAPS name
    wheel_offsets: tuple[Point, ...]         # FL FR RL RR hubs, arcade frame (what the arcade's table 0xfd3856 holds for the F-1)
    eye: Point                               # arcade frame
    look: Point

    def colour_entries(self) -> int:
        return sum(o.colour_entries() for o in self.objects.values())

    def failures(self) -> dict[str, tuple[float, float]]:
        """{object: (its worst coverage error, its worst defect)} of the objects over their QUALITY_BOUNDS."""
        out = {}
        for name, (cov, defect) in QUALITY_BOUNDS.items():
            worst = self.objects[name].worst()
            if worst[0] > cov or worst[1] > defect:
                out[name] = worst
        return out


def _player_part(car: DiscCar, mesh: DiscMesh) -> Part:
    return part_from_mesh(mesh, {PLAYER: mesh.colours(car.schemes.player)})


def body_part(car: DiscCar) -> Part:
    """The player's body: the body list alone. The tail-lamp list (`DiscCar.tail_lamps`) is not part of it: it is the brake glow,
    a soft sprite the PS2 fades in by vertex alpha with the brake (nothing drawn when the car is not braking), which the arcade
    cannot fade, so the converted cars look as the PS2 shows them off the brake; the body's own lamp housings and lenses are
    ordinary body faces (found after v0.6, 2 Dec 2026: joined as opaque triangles in one flat colour, the glow's sprite drew as
    solid plates, the COUPE's over its rear wing's ends)."""
    return _player_part(car, car.body)


def wheel_part(car: DiscCar, k: int, placed: bool = False, draw: WheelDraw | None = None) -> Part:
    """Wheel `k` in its hub's frame, the rear ones narrowed by `draw.rear_scale` (the arcade widens them when it draws them); or,
    `placed`, at its hub as it stands on the car (no `draw` needed)."""
    w = car.wheels[k]
    colours = {PLAYER: w.mesh.colours(car.schemes.tyres)}
    if placed:
        return part_from_mesh(w.mesh, colours, offset=w.hub)
    if draw is None:
        raise ValueError("a wheel in its hub's frame needs the arcade's wheel draw (WheelDraw)")
    return part_from_mesh(w.mesh, colours, x_scale=draw.rear_scale if w.name.startswith("r") else 1.0)


def in_wheels(car: DiscCar, tris_model: np.ndarray, margin: float = 0.03) -> np.ndarray:
    """(n,) bool: the triangle lies (all three corners) within one of the car's wheels' cylinders (model frame)."""
    inside = np.zeros(len(tris_model), bool)
    for w in car.wheels:
        p = tris_model - np.asarray(w.hub)
        xs = w.mesh.triangles[..., 0]
        lo, hi = float(xs.min()) - margin, float(xs.max()) + margin
        r = np.hypot(p[..., 1], p[..., 2])
        inside |= np.all((p[..., 0] >= lo) & (p[..., 0] <= hi) & (r <= w.radius + margin), axis=1)
    return inside


def opponent_part(car: DiscCar, wheels: bool, keep_tyres: bool = False) -> Part:
    """The opponents' model `elodb` in the seven liveries: with its wheels (as the disc draws it), or without them and without its
    shadow plates on the ground (the near model: the arcade draws the opponents' wheels as the wheel set and their shadow as the
    shadow object, [M] §4.1; the plates would be a second, solid shadow), and without any piece that is a tyre at one of the wheel
    set's hubs (`tyre_pieces`: the wheel set's wheels are the only wheels) unless `keep_tyres` (the far model's look)."""
    mesh = car.opponent
    colours = {LIVERIES[k]: mesh.colours(car.schemes.opponents[k + 1]) for k in range(len(LIVERIES))}
    part = part_from_mesh(mesh, colours)
    if wheels:
        return part
    keep = ~in_wheels(car, mesh.triangles) & ~np.all(np.abs(mesh.triangles[..., 1]) < GROUND, axis=1)
    keep = keep[np.linalg.norm(_right_normals(to_arcade(mesh.triangles)), axis=1) > MIN_AREA]
    part = part.subset(keep)
    if keep_tyres:
        return part
    drop = tyre_pieces(car, part)
    return part.subset(np.setdiff1d(np.arange(len(part)), np.concatenate([np.zeros(0, int)] + drop)))


TYRE_CENTRE = 0.5                  # a tyre's centre lies within this share of the wheel's radius of the hub (side view)
TYRE_ROUND = 1.2                   # it reaches this many radii across, both along and up (round the axle),
TYRE_REACH = 1.6                   # no corner farther than this many radii from the axle,
TYRE_BELOW = 0.5                   # and below the axle by this share of the radius (a fender stays above it)


def tyre_pieces(car: DiscCar, part: Part) -> list[np.ndarray]:
    """The part's pieces that are a tyre at one of the car's hubs (arcade frame): round the hub's axle in the side view, within the
    wheel's span across the car, whatever their size against the wheel file (the F-1 70'S's opponent model carries front tyres
    larger than its wheel files)."""
    out = []
    for g in parts_of(part) if len(part) else []:
        c = part.triangles[g].reshape(-1, 3)
        for w in car.wheels:
            hub, r = to_arcade(np.asarray(w.hub)), w.radius
            xs = -w.mesh.triangles[..., 0] + hub[0]
            lo, hi = c.min(axis=0), c.max(axis=0)
            mid = (lo + hi) / 2
            if (hi[0] >= xs.min() - 0.1 and lo[0] <= xs.max() + 0.1
                    and np.hypot(mid[1] - hub[1], mid[2] - hub[2]) <= TYRE_CENTRE * r
                    and min(hi[1] - lo[1], hi[2] - lo[2]) >= TYRE_ROUND * r
                    and np.hypot(c[:, 1] - hub[1], c[:, 2] - hub[2]).max() <= TYRE_REACH * r
                    and lo[1] <= hub[1] - TYRE_BELOW * r):
                out.append(g)
                break
    return out


def wheel_offsets(car: DiscCar) -> tuple[Point, ...]:
    return tuple(tuple(float(v) for v in to_arcade(np.asarray(w.hub))) for w in car.wheels)


def wheel_set(car: DiscCar, frame: int, draw: WheelDraw) -> list[CarQuad]:
    """The opponents' four wheels in one object, spin frame `frame`: each a closed hexagonal prism (tread, sidewall ring, hub, inner
    face: 16 polygons, as the arcade's) with the disc wheel's radius, width and colours at the car's own hub, authored against the
    translation the arcade draws the set with (`draw.set_lift`), turned as the arcade's frame `frame` (`draw`)."""
    quads = []
    lift = -np.asarray(draw.set_lift)
    for k, w in enumerate(car.wheels):
        hub = to_arcade(np.asarray(w.hub)) + lift
        x_in, x_out = _wheel_sides(w, hub[0] < 0)
        quads += wheel_prism(hub, w.radius, x_in, x_out, draw.set_angle + frame * draw.set_step, wheel_look(car, k), (SHARED,),
                             WHEEL_SET_SIDES)
    return quads


def player_wheel(car: DiscCar, k: int, cap: int, draw: WheelDraw) -> list[CarQuad]:
    """The player's wheel `k` as the arcade draws it: one object in its hub's frame (the arcade spins it about x and steers the
    front ones about y with the matrix, [M] §3.2), narrowed by `draw.rear_scale` when a rear one; a closed prism (tread, sidewall
    ring, lip, hub stepped in as the disc wheel's, inner face) of the disc wheel's radius, width and colours, of the most sides
    whose records fit `cap`."""
    w = car.wheels[k]
    x_in, x_out = _wheel_sides(w, to_arcade(np.asarray(w.hub))[0] < 0)
    look = wheel_look(car, k)
    if w.name.startswith("r"):
        x_in, x_out = x_in / draw.rear_scale, x_out / draw.rear_scale
        look = dataclasses.replace(look, depth=look.depth / draw.rear_scale)
    for sides in range(PLAYER_WHEEL_SIDES[1], PLAYER_WHEEL_SIDES[0] - 1, -1):
        quads = wheel_prism((0.0, 0.0, 0.0), w.radius, x_in, x_out, 0.0, look, (PLAYER,), sides, lip=True)
        if records_of(quads) <= cap:
            return quads
    raise CarConvertError(f"{car.name} wheel {w.name}: no prism of {PLAYER_WHEEL_SIDES[0]} sides or more fits {cap} records")


def reference_parts(car: DiscCar, draw: WheelDraw) -> dict[str, Part]:
    """{object name: the unreduced part it is made from (or, for the shadows, whose outline it is)}; the opponents' wheel set has
    none (made here). `draw`: the arcade's wheel draw (the player's rear wheels are narrowed by its scale)."""
    body = body_part(car)
    placed = Part.join([body] + [wheel_part(car, k, placed=True) for k in range(len(car.wheels))])
    out = {"body": body, "body_damaged": body, "cockpit": _player_part(car, car.drivers_view)}
    for k, w in enumerate(car.wheels):
        out[f"wheel_{w.name}"] = wheel_part(car, k, draw=draw)
    out.update(shadow=placed, shadow_small=body, shadow_damage=placed,
               opponent_near=opponent_part(car, wheels=False), opponent_far=opponent_part(car, wheels=True))
    return out


# --- the far model: built --------------------------------------------------------------------------------------------------------

HULL_SAMPLES = 4                   # per triangle side: the barycentric grid the near model is sampled at (points, normals, colours)
SHOULDER_SHARE = 0.75              # the lower body's top: the height above which the body is narrower than this share
CABIN_MIN_SHARE = 0.03             # an upper block is built only over this share of the samples at least
HULL_PLANS = ((6, 3), (5, 3), (5, 2), (4, 2), (4, 0), (3, 2), (3, 0))
                                   # (lower body stations, upper block stations): the richest whose records fit is built
SIDE_FACING = 0.6                  # |nx| of a sample on the body's side
WALL_QUANTILE = 0.9                # the shoulder: this area-weighted quantile of the side samples' |x| above a height
CABIN_SINK = 0.15                  # the upper block starts this share of the car's height inside the lower body
WHEEL_MARK_LIFT = 0.005            # units: a hidden wheel's dark quad stands this far out of the hull's side
GROUND = 0.01                      # units: a piece of the near model with every corner this near y 0 is the shadow under the car
THIN = 0.08                        # units: a piece this thin along one axis is a plate (a wing, an end plate, a lamp)
WING_ZONE = 0.35                   # the rear wing's pieces lie in this share of the length from the tail
FACE_PIXELS = 40.0                 # pixels a unit when a face is coloured by looking at the near model
REACH_FRONT = 0.12                 # units: the near model's surface this far out in front of a built face, or
REACH_BEHIND = 0.45                # this far behind it, stands for it (the face's colour)
SPLIT_GAIN = 0.2                   # a face is split when the split turns this share of its pixels to their own part's colour
SPLIT_MIN = 0.01                   # units²: faces under this seen area are not split
SPLIT_DEPTH = 2                    # a face is split at most twice over
CHASE_VIEWS = ("rear", "three_quarter_rear")   # how the game shows an opponent: from behind and three quarters behind, above


@dataclass(frozen=True)
class Samples:
    p: np.ndarray                  # (n, 3) points of the near model's surface
    n: np.ndarray                  # (n, 3) their faces' outward unit normals
    w: np.ndarray                  # (n,) area each stands for
    colours: dict[str, np.ndarray] # scheme → (n, 3)


def samples(part: Part, per_side: int = 0) -> Samples:
    s = per_side or HULL_SAMPLES
    bary = np.array([(i, j, s - 1 - i - j) for i in range(s) for j in range(s - i)], float) / (s - 1)
    tris = part.triangles
    pts = np.einsum("kc,ncd->nkd", bary, tris).reshape(-1, 3)
    nrm = _right_normals(tris)
    area = np.linalg.norm(nrm, axis=1) / 2
    nrm = nrm / np.maximum(2 * area, 1e-12)[:, None]
    k = len(bary)
    return Samples(pts, np.repeat(nrm, k, axis=0), np.repeat(area / k, k),
                   {sc: np.repeat(v, k, axis=0) for sc, v in part.colours.items()})


def _weighted_quantile(v: np.ndarray, w: np.ndarray, q: float) -> float:
    order = np.argsort(v)
    c = np.cumsum(w[order])
    return float(v[order][min(len(v) - 1, int(np.searchsorted(c, q * c[-1])))])


PROFILE_SLICES = 80                # the body is cut across at this many places along its length to choose the stations from
END_ZONE = 0.05                    # an end station stands for this share of the length at its end (the very tip is a point)


def _sections(tris: np.ndarray, zs: np.ndarray) -> list[np.ndarray]:
    """Each cross-section of the triangles at z in `zs`: its segments (k, 2, 2) as (x, y) pairs."""
    out = []
    for z in zs:
        segs = []
        for t in tris:
            d = t[:, 2] - z
            if d.min() > 0 or d.max() < 0:
                continue
            pts = []
            for k in range(3):
                p, q = t[k], t[(k + 1) % 3]
                if (d[k] <= 0 <= d[(k + 1) % 3] or d[(k + 1) % 3] <= 0 <= d[k]) and d[k] != d[(k + 1) % 3]:
                    f = d[k] / (d[k] - d[(k + 1) % 3])
                    pts.append(p[:2] + f * (q[:2] - p[:2]))
            if len(pts) >= 2:
                segs.append((pts[0], pts[1]))
        out.append(np.array(segs, float).reshape(-1, 2, 2))
    return out


def _clip_y(segs: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """The segments' points within lo <= y <= hi (a segment crossing a bound cut there)."""
    pts = []
    for (x0, y0), (x1, y1) in segs:
        for (xa, ya) in ((x0, y0), (x1, y1)):
            if lo <= ya <= hi:
                pts.append((xa, ya))
        for bound in (lo, hi):
            if (y0 - bound) * (y1 - bound) < 0:
                f = (bound - y0) / (y1 - y0)
                pts.append((x0 + f * (x1 - x0), bound))
    return np.array(pts, float).reshape(-1, 2)


def _profile(sections: list[np.ndarray], zs: np.ndarray, lo: float, hi: float):
    """(z, half width, bottom, top) of the sections' parts between heights lo and hi, where there are any (empty sections, a gap
    between two pieces, take their neighbours' values)."""
    rows = []
    for z, segs in zip(zs, sections):
        p = _clip_y(segs, lo, hi)
        rows.append((z, float(np.abs(p[:, 0]).max()), float(p[:, 1].min()), float(p[:, 1].max())) if len(p) else (z, np.nan, np.nan,
                                                                                                                  np.nan))
    r = np.array(rows)
    have = ~np.isnan(r[:, 1])
    if not have.any():
        return None
    for k in (1, 2, 3):
        r[~have, k] = np.interp(r[~have, 0], r[have, 0], r[have, k])
    first, last = np.nonzero(have)[0][[0, -1]]
    r = r[first:last + 1]
    zone = END_ZONE * float(zs[-1] - zs[0])
    for end in (0, len(r) - 1):
        m = np.abs(r[:, 0] - r[end, 0]) <= zone
        r[end, 1:] = r[m, 1].max(), r[m, 2].min(), r[m, 3].max()
    return tuple(r[:, k] for k in range(4))


def _choose_stations(z, w, yb, yt, count: int) -> list[int]:
    """`count` of the profile's points (both ends kept) whose polyline least departs from it in width, bottom and top together:
    the point whose removal adds the least area dropped, one at a time (Visvalingam), so stations fall where the body changes (a
    cabin's back, a nose)."""
    keep = list(range(len(z)))
    if len(keep) <= count:
        return keep

    def cost(i):
        a, b, c = keep[i - 1], keep[i], keep[i + 1]
        return sum(abs((z[b] - z[a]) * (v[c] - v[a]) - (z[c] - z[a]) * (v[b] - v[a])) for v in (w, yb, yt))

    while len(keep) > count:
        keep.pop(min(range(1, len(keep) - 1), key=cost))
    return keep


def _stations(tris: np.ndarray, count: int, lo: float, hi: float):
    """(z, half width, bottom, top) at `count` stations of the body's part between heights lo and hi: its exact cross-sections at
    PROFILE_SLICES places along its length, the stations chosen where the profile turns (`_choose_stations`)."""
    z0, z1 = float(tris[..., 2].min()), float(tris[..., 2].max())
    eps = 1e-4 * (z1 - z0)
    zs = np.linspace(z0 + eps, z1 - eps, PROFILE_SLICES)
    prof = _profile(_sections(tris, zs), zs, lo, hi)
    if prof is None:
        return None
    idx = _choose_stations(*prof, count)
    return tuple(np.asarray(v[idx], float) for v in prof)


@dataclass(frozen=True)
class NearPieces:
    """The near model's connected pieces sorted by what the far model makes of them."""
    pieces: list[np.ndarray]       # triangle indices
    kind: dict[int, str]           # piece → "body" (the lower body and the upper block are built from these: the largest piece and
                                   # the thick pieces within its width), "wing" (thin or high pieces in the tail's WING_ZONE: the
                                   # rear wing's plane, end plates and supports), "outboard" (thick pieces beyond the largest's width:
                                   # a fender, the near model's own front wheels; taken into the wheel's box), "plate" (other thin
                                   # pieces: lamps, a front wing; only coloured from), "ground" (the shadow plate under the car)
    corners: list[np.ndarray]      # each piece's corners (m, 3)


def near_pieces(near: Part) -> NearPieces:
    pieces = parts_of(near)
    pts = [near.triangles[g].reshape(-1, 3) for g in pieces]
    area = [float(np.linalg.norm(_right_normals(near.triangles[g]), axis=1).sum()) for g in pieces]
    kind = {i: "ground" for i, p in enumerate(pts) if np.all(np.abs(p[:, 1]) < GROUND)}
    live = [i for i in range(len(pieces)) if i not in kind]
    allp = np.concatenate([pts[i] for i in live])
    height, z0 = float(allp[:, 1].max()), float(allp[:, 2].min())
    length = float(allp[:, 2].max()) - z0
    main = max(live, key=lambda i: area[i])
    width = float(np.abs(pts[main][:, 0]).max())
    for i in live:
        p = pts[i]
        thin = float((p.max(axis=0) - p.min(axis=0)).min()) < THIN
        tail = float(p[:, 2].max()) < z0 + WING_ZONE * length
        if i == main:
            kind[i] = "body"
        elif tail and ((thin and p[:, 1].max() > 0.5 * height) or p[:, 1].min() > 0.6 * height):
            kind[i] = "wing"
        elif thin:
            kind[i] = "plate"
        elif abs(float(p[:, 0].mean())) > width:
            kind[i] = "outboard"
        else:
            kind[i] = "body"
    return NearPieces(pieces, kind, pts)


class FaceLook:
    """A built face's colour: what the near model (one-sided, with its wheels, without its shadow plate) shows from the face's own
    side over the face's own area: drawn orthographically along the face's outward normal, the surface from REACH_FRONT in front of
    the face's plane to REACH_BEHIND behind it, the dominant colour of the pixels inside the face, per livery."""

    def __init__(self, ref: Part, schemes: tuple[str, ...]):
        self.ref, self.schemes = ref, schemes
        k = np.arange(len(ref)) + 1
        self.ids = np.stack([k & 255, (k >> 8) & 255, np.zeros(len(ref), int)], axis=1).astype(np.uint8)

    def seen(self, quad, outward) -> np.ndarray:
        """The near model's triangle indices of the pixels seen inside the face."""
        q = np.asarray(quad, float)
        n = np.asarray(outward, float) / np.linalg.norm(outward)
        c = q.mean(axis=0)
        size = int(math.ceil(float(np.linalg.norm(np.ptp(q, axis=0))) * FACE_PIXELS)) + 4
        frame = Frame2D.looking(n, c, FACE_PIXELS, size)
        keep = ((self.ref.triangles - c) @ n).min(axis=1) <= REACH_FRONT
        depth = np.full((size, size), -np.inf)
        cover, pic = rasterise(self.ref.triangles[keep], frame, self.ids[keep], np.ones(int(keep.sum()), bool), depth_out=depth,
                               shade=False, background=(0, 0, 0))
        inside, _ = rasterise(np.array([(q[0], q[1], q[2]), (q[0], q[2], q[3])]), frame)
        ok = cover & inside & (depth >= float(c @ n) - REACH_BEHIND)
        tid = pic[..., 0].astype(int) + (pic[..., 1].astype(int) << 8)
        return tid[ok & (tid > 0)] - 1

    def colours(self, quad, outward, fallback: dict[str, RGB]) -> dict[str, RGB]:
        seen = self.seen(quad, outward)
        if not len(seen):
            return fallback
        return {s: _dominant(self.ref.colours[s][seen]) for s in self.schemes}

    def agreement(self, quad, outward) -> tuple[int, int]:
        """(pixels agreeing with the face's dominant colour, summed over the liveries; pixels seen)."""
        seen = self.seen(quad, outward)
        total = 0
        for s in self.schemes:
            if len(seen):
                total += int(np.unique(self.ref.colours[s][seen], axis=0, return_counts=True)[1].max())
        return total, len(seen)


@dataclass
class HullFace:
    q: tuple                         # four corners, wound to be seen from the side `n` points to
    n: np.ndarray
    kind: str                        # "low", "cab", "wing", "wheel", "mark" (a hidden wheel's dark quad: its colour is the tread's)
    colours: dict[str, RGB] | None = None
    depth: int = 0                   # how many splits made it

    def __post_init__(self):
        self.q = tuple(tuple(float(v) for v in c) for c in self.q)
        self.n = np.asarray(self.n, float)
        if float(_newell(self.q) @ self.n) < 0:
            self.q = (self.q[0], self.q[3], self.q[2], self.q[1])

    def quad(self) -> CarQuad:
        return CarQuad(self.q, self.colours)


def _side_normal(sx: float, za: float, zb: float, wa: float, wb: float) -> np.ndarray:
    n = np.array([zb - za, 0.0, -sx * (wb - wa)]) * (1.0 if sx * (zb - za) >= 0 else -1.0)
    return n / np.linalg.norm(n)


def _block(z, w, yb, yt, kind: str) -> list[HullFace]:
    """A closed block along z (stations z, half widths w, bottoms, tops): the top and both sides between stations and both ends; no
    bottom (the fix-round-3 ruling: no camera sees under a far opponent)."""
    out = []
    for a in range(len(z) - 1):
        b = a + 1
        out.append(HullFace(((-w[a], yt[a], z[a]), (w[a], yt[a], z[a]), (w[b], yt[b], z[b]), (-w[b], yt[b], z[b])), (0, 1, 0), kind))
        for sx in (1, -1):
            out.append(HullFace(((sx * w[a], yb[a], z[a]), (sx * w[a], yt[a], z[a]), (sx * w[b], yt[b], z[b]), (sx * w[b], yb[b], z[b])),
                                _side_normal(sx, z[a], z[b], w[a], w[b]), kind))
    for i, sz in ((0, -1), (len(z) - 1, 1)):
        out.append(HullFace(((-w[i], yb[i], z[i]), (w[i], yb[i], z[i]), (w[i], yt[i], z[i]), (-w[i], yt[i], z[i])), (0, 0, sz), kind))
    return out


def _body_blocks(tris: np.ndarray, smp: Samples, plan: tuple[int, int]):
    """(lower body (z, w, bottom, top), upper block or None) from the body's triangles: the lower body's stations as wide and high
    as the body's cross-section there below its shoulder (the height above which its sides are narrower than SHOULDER_SHARE of the widest), on a
    flat floor at its lowest bottom (no look under it from behind or ahead); the upper block over what stands above the shoulder,
    sunk into the lower body."""
    walls = np.abs(smp.n[:, 0]) > SIDE_FACING
    widest = _weighted_quantile(np.abs(smp.p[walls, 0]), smp.w[walls], WALL_QUANTILE)
    ys = np.sort(smp.p[:, 1])
    shoulder = float(ys[-1])
    for y in np.linspace(ys[0], ys[-1], 60):
        above = walls & (smp.p[:, 1] >= y)
        if not above.any() or _weighted_quantile(np.abs(smp.p[above, 0]), smp.w[above], WALL_QUANTILE) < SHOULDER_SHARE * widest:
            shoulder = float(y)
            break
    z, w, yb, yt = _stations(tris, plan[0], -np.inf, shoulder)
    yb[:] = float(yb.min())                            # a flat floor: no look under the open bottom from ahead or behind
    high = smp.p[:, 1] > shoulder
    cabin = _stations(tris, max(2, plan[1]), shoulder, np.inf) if plan[1] and high.sum() >= CABIN_MIN_SHARE * len(smp.p) else None
    if cabin is None:
        return (z, w, yb, yt), None
    cz, cw, _, ct = cabin
    cb = np.interp(cz, z, yt) - CABIN_SINK * float(np.ptp(smp.p[:, 1]))
    return (z, w, yb, yt), (cz, cw, cb, np.maximum(ct, cb + 0.01))


def _wing_faces(np_: NearPieces, top_at) -> list[HullFace]:
    """The rear wing from its own pieces: its plane as a plate (top, rear and front faces) at the plane pieces' extent, as deep as
    their height (the wing's slope seen from behind); the end plates, where the car has them, as plates seen from both sides at
    their place (they close the plate's ends), else the plate's ends closed; the supports, where the car has them, as plates seen
    from both sides at their place down to the body, else two at half the span where the plate stands clear of the body."""
    wing = [i for i, k in np_.kind.items() if k == "wing"]
    ext = {i: np.ptp(np_.corners[i], axis=0) for i in wing}
    plane = [i for i in wing if int(np.argmin(ext[i])) == 1]
    if not plane:
        return []
    pp = np.concatenate([np_.corners[i] for i in plane])
    xw = float(np.abs(pp[:, 0]).max())
    za, zb, ytop = float(pp[:, 2].min()), float(pp[:, 2].max()), float(pp[:, 1].max())
    yl = ytop - float(np.clip(max(ext[i][1] for i in plane), 0.03, 0.15))
    ends = [i for i in wing if i not in plane and int(np.argmin(ext[i])) == 0 and abs(np_.corners[i][:, 0].mean()) >= 0.8 * xw]
    supports = [i for i in wing if i not in plane and i not in ends]
    out = [HullFace(((-xw, ytop, za), (xw, ytop, za), (xw, ytop, zb), (-xw, ytop, zb)), (0, 1, 0), "wing"),
           HullFace(((-xw, yl, za), (xw, yl, za), (xw, ytop, za), (-xw, ytop, za)), (0, 0, -1), "wing"),
           HullFace(((-xw, yl, zb), (xw, yl, zb), (xw, ytop, zb), (-xw, ytop, zb)), (0, 0, 1), "wing")]
    if ends:
        e = np.concatenate([np_.corners[i] for i in ends])
        xe = float(np.abs(e[:, 0]).mean())
        for sx in (1, -1):
            q = ((sx * xe, e[:, 1].min(), e[:, 2].min()), (sx * xe, e[:, 1].max(), e[:, 2].min()),
                 (sx * xe, e[:, 1].max(), e[:, 2].max()), (sx * xe, e[:, 1].min(), e[:, 2].max()))
            out += [HullFace(q, (sx, 0, 0), "wing"), HullFace(q, (-sx, 0, 0), "wing")]
    else:
        for sx in (1, -1):
            out.append(HullFace(((sx * xw, yl, za), (sx * xw, ytop, za), (sx * xw, ytop, zb), (sx * xw, yl, zb)), (sx, 0, 0), "wing"))
    groups: dict[int, list[int]] = defaultdict(list)
    for i in supports:
        cx = float(np_.corners[i][:, 0].mean())
        groups[0 if abs(cx) < 0.02 else int(np.sign(cx))].append(i)
    zm = (za + zb) / 2
    planes = []
    for side, idx in groups.items():
        s = np.concatenate([np_.corners[i] for i in idx])
        s0, s1 = float(s[:, 2].min()), float(s[:, 2].max())
        planes.append((float(s[:, 0].mean()) if side else 0.0, min(float(s[:, 1].min()), top_at((s0 + s1) / 2)), s0, s1))
    if not groups and yl - top_at(zm) > 0.05:
        planes = [(sx * 0.5 * xw, top_at(zm), zm - 0.05, zm + 0.05) for sx in (1, -1)]
    for x, y0, s0, s1 in planes:
        q = ((x, y0, s0), (x, yl, s0), (x, yl, s1), (x, y0, s1))
        out += [HullFace(q, (1, 0, 0), "wing"), HullFace(q, (-1, 0, 0), "wing")]
    return out


def _wheel_faces(car: DiscCar, np_: NearPieces, low) -> list[HullFace]:
    """Each wheel: where it stands outside the lower body's side at its place, a closed box about it (no bottom), widened over the
    outboard pieces beside it (a fender over it, the near model's own wheel); where inside, a dark quad on the hull's side as built:
    one piece on each side face it crosses, in that face's plane, WHEEL_MARK_LIFT out of it, within its height (seen wherever
    the side is)."""
    z, w, yb, yt = low
    out = []
    for k, wh in enumerate(car.wheels):
        hub = to_arcade(np.asarray(wh.hub))
        x_in, x_out = _wheel_sides(wh, hub[0] < 0)
        r = wh.radius
        sx = 1.0 if hub[0] > 0 else -1.0
        y0, y1, za, zb = hub[1] - r, hub[1] + r, hub[2] - r, hub[2] + r
        if abs(hub[0] + x_out) <= float(np.interp(hub[2], z, w)) + 0.01:
            tread = {s: wheel_look(car, k).tread for s in LIVERIES}
            for i in range(len(z) - 1):
                s0, s1 = max(za, z[i]), min(zb, z[i + 1])
                if s1 - s0 < 1e-3:
                    continue
                n = _side_normal(sx, z[i], z[i + 1], w[i], w[i + 1])
                ends = []
                for zz in (s0, s1):
                    f = (zz - z[i]) / (z[i + 1] - z[i])
                    ends.append((sx * (w[i] + f * (w[i + 1] - w[i])), max(y0, yb[i] + f * (yb[i + 1] - yb[i])),
                                 min(y1, yt[i] + f * (yt[i + 1] - yt[i])), zz))
                if any(hi - lo < 1e-3 for _, lo, hi, _ in ends):
                    continue
                (xa, la, ha, s0), (xb, lb, hb, s1) = ends
                out.append(HullFace(np.array(((xa, la, s0), (xa, ha, s0), (xb, hb, s1), (xb, lb, s1))) + WHEEL_MARK_LIFT * n, n,
                                    "mark", tread))
            continue
        lo_x, hi_x = sorted((hub[0] + x_in, hub[0] + x_out))
        for i, kd in np_.kind.items():
            p = np_.corners[i]
            if kd == "outboard" and np.sign(p[:, 0].mean()) == sx and p[:, 2].min() < zb and p[:, 2].max() > za:
                lo_x, hi_x = min(lo_x, float(p[:, 0].min())), max(hi_x, float(p[:, 0].max()))
                za, zb, y1 = min(za, float(p[:, 2].min())), max(zb, float(p[:, 2].max())), max(y1, float(p[:, 1].max()))
        xo, xi = (hi_x, lo_x) if sx > 0 else (lo_x, hi_x)
        out += [HullFace(((xi, y1, za), (xo, y1, za), (xo, y1, zb), (xi, y1, zb)), (0, 1, 0), "wheel"),
                HullFace(((xi, y0, za), (xo, y0, za), (xo, y1, za), (xi, y1, za)), (0, 0, -1), "wheel"),
                HullFace(((xi, y0, zb), (xo, y0, zb), (xo, y1, zb), (xi, y1, zb)), (0, 0, 1), "wheel"),
                HullFace(((xo, y0, za), (xo, y1, za), (xo, y1, zb), (xo, y0, zb)), (sx, 0, 0), "wheel"),
                HullFace(((xi, y0, za), (xi, y1, za), (xi, y1, zb), (xi, y0, zb)), (-sx, 0, 0), "wheel")]
    return out


def _mirror(q) -> tuple:
    return tuple((-c[0], c[1], c[2]) for c in q)


def _qkey(q) -> frozenset:
    return frozenset((round(c[0], 4) + 0.0, round(c[1], 4), round(c[2], 4)) for c in q)


def _splits(f: HullFace) -> list[list[tuple]]:
    """The ways `f` may be split: in two across either pair of opposite edges, or, for a face that is its own mirror image, in
    three (two mirror-image outer parts and a centre); a face that is its own mirror image only along a line that keeps it so."""
    a, b, c, d = (np.asarray(x) for x in f.q)
    selfsym = _qkey(_mirror(f.q)) == _qkey(f.q)
    out = []
    for p, q, r, s in ((a, b, c, d), (b, c, d, a)):
        for t in (0.3, 0.4, 0.5, 0.6, 0.7):
            e, h = p + t * (q - p), s + t * (r - s)
            parts = [(p, e, h, s), (e, q, r, h)]
            if selfsym and _qkey(_mirror(parts[0])) != _qkey(parts[0]):
                continue
            out.append(parts)
        if selfsym:
            for t in (0.2, 0.3, 0.4):
                e1, h1, e2, h2 = p + t * (q - p), s + t * (r - s), p + (1 - t) * (q - p), s + (1 - t) * (r - s)
                parts = [(p, e1, h1, s), (e1, e2, h2, h1), (e2, q, r, h2)]
                if _qkey(_mirror(parts[0])) == _qkey(parts[2]):
                    out.append(parts)
    return out


def _chase_weight(n: np.ndarray) -> float:
    """How much of a face the chase camera sees: its facing toward the CHASE_VIEWS' cameras, averaged (a little for every face)."""
    toward = [view_matrix(v).T @ np.array([0.0, 0.0, 1.0]) for v in CHASE_VIEWS]
    return 0.1 + sum(max(0.0, float(n @ t)) for t in toward) / len(toward)


def _split_faces(faces: list[HullFace], look: FaceLook, cap: int) -> list[HullFace]:
    """Faces that stand for two clearly different colours split while the records allow: the split that turns the most pixels to
    their own part's dominant colour (at least SPLIT_GAIN of the face's), weighted by how much the chase camera sees of the face
    (`_chase_weight`), first; a face and its mirror image together."""
    refused: set[frozenset] = set()
    while True:
        best = None
        for i, f in enumerate(faces):
            if f.kind == "mark" or f.depth >= SPLIT_DEPTH or _qkey(f.q) in refused:
                continue
            if all(c[0] <= 1e-6 for c in f.q) and any(c[0] < -1e-6 for c in f.q):
                continue                                          # a left face follows its right image
            whole, seen = look.agreement(f.q, f.n)
            if seen < SPLIT_MIN * FACE_PIXELS ** 2:
                continue
            for parts in _splits(f):
                gain = sum(look.agreement(p, f.n)[0] for p in parts) - whole
                gain_seen = gain * _chase_weight(f.n / np.linalg.norm(f.n))
                if gain >= SPLIT_GAIN * seen * len(look.schemes) and (best is None or gain_seen > best[0]):
                    best = (gain_seen, i, parts)
        if best is None:
            return faces
        _, i, parts = best
        f = faces[i]
        twin = next((g for g in faces if g is not f and _qkey(g.q) == _qkey(_mirror(f.q))), None)
        new = {id(f): [HullFace(tuple(map(tuple, p)), f.n, f.kind, depth=f.depth + 1) for p in parts]}
        if twin is not None:
            new[id(twin)] = [HullFace(_mirror(tuple(map(tuple, p))), twin.n, twin.kind, depth=twin.depth + 1) for p in parts]
        trial = []
        for g in faces:
            for h in new.get(id(g), [g]):
                if h is not g:
                    h.colours = look.colours(h.q, h.n, g.colours)
                trial.append(h)
        if records_of([h.quad() for h in trial]) <= cap:
            faces = trial
        else:
            refused.add(_qkey(f.q))


def far_hull(car: DiscCar, near: Part, cap: int) -> list[CarQuad]:
    """The far model, built (the arcade's own far model is a hand-made block; fix round 3): the near model's pieces sorted
    (`near_pieces`); a closed, mirror-symmetric lower body and upper block from the BODY's pieces alone (not the wing, its end
    plates, the fenders or the near model's own wheels, so an open-wheel car keeps the gaps between its body and its wheels); the
    rear wing from its own pieces (`_wing_faces`); a box about each wheel outside the body, a dark quad on the side as built for
    each inside it (`_wheel_faces`); no undersides. The richest of HULL_PLANS whose records fit `cap`; every face coloured by what
    the near model shows from its side over its area (`FaceLook`), per livery; then faces split while the records allow where one
    face stands for two clearly different colours (`_split_faces`)."""
    np_ = near_pieces(near)
    body = near.subset(np.concatenate([np_.pieces[i] for i, k in np_.kind.items() if k == "body"]))
    shown = near.subset(np.concatenate([np_.pieces[i] for i, k in np_.kind.items() if k != "ground"]))
    full = opponent_part(car, wheels=True)
    wheels = full.subset(np.nonzero(in_wheels(car, to_arcade(full.triangles)))[0])
    look = FaceLook(Part.join([shown, wheels]), LIVERIES)
    smp = samples(body)
    faces: list[HullFace] = []
    for plan in HULL_PLANS:
        low, cab = _body_blocks(body.triangles, smp, plan)

        def top_at(zz, low=low, cab=cab):
            t = float(np.interp(zz, low[0], low[3]))
            return max(t, float(np.interp(zz, cab[0], cab[3], left=-1e9, right=-1e9))) if cab else t
        faces = _block(*low, "low") + (_block(*cab, "cab") if cab else []) + _wing_faces(np_, top_at) + _wheel_faces(car, np_, low)
        if records_of([CarQuad(f.q, {}) for f in faces]) <= cap:
            break
    else:
        raise CarConvertError(f"{car.name}: the smallest built far model takes {records_of([CarQuad(f.q, {}) for f in faces])} records, "
                              f"over {cap}")
    for f in faces:
        if f.colours is None:
            f.colours = look.colours(f.q, f.n, {s: _dominant(shown.colours[s]) for s in LIVERIES})
    return [f.quad() for f in _split_faces(faces, look, cap)]


def _object(name: str, quads: list[CarQuad], schemes: tuple[str, ...], cap: int, flags: int = CAR_FLAGS, normal_of=None,
            disc_triangles: int = 0, disc_polygons: int = 0, reference: Part | None = None, body_gate: bool = False,
            wheels: Part | None = None) -> ArcadeObject:
    """The object's records; with a `reference`, its gate (`drawn_error`). `body_gate` (the body and its lighter copy, fix round 5):
    the seven views and the off-axis chase views (OFF_AXIS_VIEWS), these with the car's `wheels` drawn in place in both pictures,
    so that a see-through hole at an arch counts."""
    words, records, cols = encode(quads, schemes, flags, normal_of)
    if records > cap:
        raise CarConvertError(f"{name}: {records} records over its cap of {cap}")
    obj = ArcadeObject(PolyObject(name, words, records), cols, disc_triangles, disc_polygons or len(quads), len(quads), None)
    if reference is None:
        return obj
    return dataclasses.replace(obj, quality=_gate(reference, obj, schemes[0], GATE_VIEWS + (OFF_AXIS_VIEWS if body_gate else ()),
                                                  wheels if body_gate else None))


def _gate(reference: Part, obj: "ArcadeObject", scheme: str, views, wheels: Part | None = None) -> dict[str, ViewError]:
    """`drawn_error` in `views`; the off-axis views (OFF_AXIS_VIEWS) with the car's `wheels` drawn in place in both pictures."""
    tris, colours, culled = obj.drawn(scheme)
    rt, rc = reference.triangles, reference.colours[scheme]
    plain = [v for v in views if v not in OFF_AXIS_VIEWS]
    out = drawn_error(rt, rc, tris, colours, culled, views=plain) if plain else {}
    off = [v for v in views if v in OFF_AXIS_VIEWS]
    if off:
        if wheels is not None and len(wheels):
            wc = wheels.colours[scheme] if scheme in wheels.colours else wheels.colours[next(iter(wheels.colours))]
            rt, rc = np.concatenate([rt, wheels.triangles]), np.concatenate([rc, wc])
            tris, colours = np.concatenate([tris, wheels.triangles]), np.concatenate([colours, wc])
            culled = np.concatenate([culled, np.ones(len(wheels), bool)])
        out.update(drawn_error(rt, rc, tris, colours, culled, views=off))
    return out


# --- the lighter copy (the damaged chase slots) ------------------------------------------------------------------------------

REMOVABLE_AREA = 0.006             # a connected piece (and what it alone holds up) of at most this share of the part's surface may
                                   # be left out whole; a wing or a fender is larger
TOUCH_SAMPLES = 10                 # per triangle side: the grid two pieces' surfaces are compared at
TOUCH = 0.05                       # units: two pieces (or a piece and a wheel) whose surfaces come this near touch
HUB_REACH = 0.05                   # units: a piece with a corner within a wheel's cylinder grown by this reaches the wheel (a rod,
                                   # an arm: the wheels are objects of their own and must stay held)
REAR_FACE = 0.25                   # share of the length from the tail: a piece there seen from behind is on the car's rear face
CHOICE_VIEWS = ("rear", "three_quarter_rear", "top")   # the lighter copy's two candidates are weighed against the full body here


def parts_of(part: Part) -> list[np.ndarray]:
    """The part's connected pieces (triangles sharing a corner), as triangle index arrays, the largest first."""
    keys = np.round(part.triangles.reshape(-1, 3), KEY_DECIMALS)
    _, inv = np.unique(keys, axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    parent = list(range(int(inv.max()) + 1))

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for face in f:
        for c in face[1:]:
            parent[root(int(c))] = root(int(face[0]))
    groups: dict[int, list[int]] = defaultdict(list)
    for i, face in enumerate(f):
        groups[root(int(face[0]))].append(i)
    return sorted((np.array(g) for g in groups.values()), key=len, reverse=True)


def _near(a: np.ndarray, b: np.ndarray, reach: float) -> bool:
    lo, hi = np.maximum(a.min(axis=0), b.min(axis=0)) - reach, np.minimum(a.max(axis=0), b.max(axis=0)) + reach
    if np.any(lo > hi):
        return False
    a = a[np.all((a >= lo) & (a <= hi), axis=1)]
    b = b[np.all((b >= lo) & (b <= hi), axis=1)]
    return bool(len(a) and len(b) and any(float(np.min(np.linalg.norm(a[k:k + 512, None] - b[None], axis=2))) <= reach
                                          for k in range(0, len(a), 512)))


def describe(part: Part, idx: np.ndarray) -> str:
    """A piece's place in words (front/middle/rear, high/low, left/right/centre) and its triangles (no colour, no coordinate)."""
    pts = part.triangles.reshape(-1, 3)
    c = part.triangles[idx].reshape(-1, 3).mean(axis=0)
    zr = (c[2] - pts[:, 2].min()) / max(1e-9, np.ptp(pts[:, 2]))
    yr = (c[1] - pts[:, 1].min()) / max(1e-9, np.ptp(pts[:, 1]))
    where = "rear" if zr < 1 / 3 else ("front" if zr > 2 / 3 else "middle")
    side = "centre" if abs(c[0]) < 0.1 else ("left" if c[0] < 0 else "right")
    return f"{where}, {'high' if yr > 0.5 else 'low'}, {side}: {len(idx)} triangles"


@dataclass(frozen=True)
class PieceRules:
    """What may be left out of a part whole (the session lead's fix-round-3 rule c)."""
    pieces: list[np.ndarray]
    area: np.ndarray                 # each piece's share of the part's surface
    protected: dict[int, str]        # piece → why it is never left out ("rear face", "wing", "reaches a wheel")
    touching: list[set[int]]         # piece (or wheel: len(pieces) + k) → the pieces and wheels it touches
    twin: dict[int, int | None]      # piece → its mirror image


def piece_rules(part: Part, wheels: list[Part] = ()) -> PieceRules:
    """The part's pieces and the rule c: never left out are what is seen from behind in the tail's REAR_FACE share (the body's own
    rear: its lamp housings and lenses and everything else lit or coloured on the rear face; a second pass for what those pieces
    hid, the housings behind the tail lamps' glow plates, went with the glow list after v0.6: it found nothing more on any car),
    every wing's plane (`wing_plane`,
    front or rear) and the pieces touching it (its end plates and supports), and every piece reaching into a wheel (`HUB_REACH`); contact (TOUCH) among the pieces
    and the `wheels` (placed: each counts as a kept piece to be held up)."""
    pieces = parts_of(part)
    n = len(pieces)
    tris = part.triangles
    area = np.array([float(np.linalg.norm(_right_normals(tris[g]), axis=1).sum()) for g in pieces])
    area = area / area.sum()
    pts = tris.reshape(-1, 3)
    z0, length, height = float(pts[:, 2].min()), float(np.ptp(pts[:, 2])), float(pts[:, 1].max())
    k = np.arange(len(tris)) + 1
    ids = np.stack([k & 255, (k >> 8) & 255, np.zeros(len(tris), int)], axis=1).astype(np.uint8)
    frame = Frame2D.around(tris, "rear", SILHOUETTE_PIXELS)
    tail = [i for i, g in enumerate(pieces) if tris[g].reshape(-1, 3)[:, 2].mean() < z0 + REAR_FACE * length]
    _, pic = rasterise(tris, frame, ids, np.ones(len(tris), bool), shade=False, background=(0, 0, 0))
    seen_tri = pic[..., 0].astype(int) + (pic[..., 1].astype(int) << 8)
    seen = set(np.unique(seen_tri[seen_tri > 0] - 1).tolist())
    protected: dict[int, str] = {i: "rear face" for i in tail if seen & set(pieces[i].tolist())}
    points = [samples(part.subset(g), TOUCH_SAMPLES).p for g in pieces] + [samples(w, TOUCH_SAMPLES).p for w in wheels]
    touching = [set() for _ in points]
    for i in range(len(points)):
        for j in range(i + 1, len(points)):
            if (i < n or j < n) and _near(points[i], points[j], TOUCH):
                touching[i].add(j)
                touching[j].add(i)
    planes = {i for i in range(1, n) if wing_plane(tris[pieces[i]].reshape(-1, 3))}
    for i in range(1, n):
        if i not in protected and (i in planes or touching[i] & planes):
            protected[i] = "wing"                      # a wing's plane, front or rear, and its end plates and supports
    for i, g in enumerate(pieces):
        for w in wheels:
            if _in_cylinder(tris[g].reshape(-1, 3), w):
                protected[i] = "reaches a wheel"
    centre = [tris[g].reshape(-1, 3).mean(axis=0) for g in pieces]
    twin = {i: next((j for j in range(n) if j != i and len(pieces[j]) == len(pieces[i])
                     and np.linalg.norm(centre[j] * [-1, 1, 1] - centre[i]) <= TOUCH), None) for i in range(n)}
    return PieceRules(pieces, area, protected, touching, twin)


WING_THICKNESS = 0.08              # units: a plate thinner than this across its plane
WING_SPAN = (0.3, 0.1)             # units: and at least this long and this wide in its plane, lying flat (its normal within about
                                   # 45 degrees of vertical), is a wing's plane


def wing_plane(corners: np.ndarray) -> bool:
    """The piece is a wing's plane by its shape: a thin plate lying flat, of a wing's span (a lamp or a rod is smaller)."""
    c = corners - corners.mean(axis=0)
    _, _, axes = np.linalg.svd(c, full_matrices=False)
    ext = np.ptp(c @ axes.T, axis=0)                   # extents along the principal axes, the longest first
    return bool(ext[2] < WING_THICKNESS and abs(axes[2][1]) > 0.7 and ext[0] >= WING_SPAN[0] and ext[1] >= WING_SPAN[1])


def _in_cylinder(corners: np.ndarray, wheel: Part) -> bool:
    """A corner lies in the wheel's cylinder (its axle along x) grown by HUB_REACH."""
    w = wheel.triangles.reshape(-1, 3)
    lo, hi = w.min(axis=0), w.max(axis=0)
    hub = (lo + hi) / 2
    r = max(hi[1] - lo[1], hi[2] - lo[2]) / 2 + HUB_REACH
    inside_x = (corners[:, 0] >= lo[0] - HUB_REACH) & (corners[:, 0] <= hi[0] + HUB_REACH)
    return bool(np.any(inside_x & (np.hypot(corners[:, 1] - hub[1], corners[:, 2] - hub[2]) <= r)))


def fit_by_parts(part: Part, cap: int, wheels: list[Part] = ()) -> tuple[Part, list[str], float]:
    """The part with whole small pieces left out, smallest first, until its quads' strips fit `cap` (the collapse takes what is
    still over): a piece goes with its mirror image and with everything it alone holds up (no longer touching, through kept pieces,
    the largest piece), and never when any of these is protected (`piece_rules`), is a wheel, or is over REMOVABLE_AREA.
    (kept part, the pieces left out described, each once, their share of the part's surface)."""
    rules = piece_rules(part, list(wheels))
    pieces, n = rules.pieces, len(rules.pieces)
    if records_of(to_quads(part)) <= cap or n < 2:
        return part, [], 0.0
    kept = set(range(n)) | set(range(n, n + len(wheels)))
    removed: list[int] = []

    def held(keep):
        seen, stack = {0}, [0]
        while stack:
            for j in rules.touching[stack.pop()]:
                if j in keep and j not in seen:
                    seen.add(j)
                    stack.append(j)
        return seen

    for i in sorted(range(1, n), key=lambda i: (rules.area[i], i)):
        if i not in kept:
            continue
        drop = {i} | ({rules.twin[i]} if rules.twin[i] is not None and rules.twin[i] in kept else set())
        loose = (held(kept) - drop) - held(kept - drop)      # held up before, no longer (a piece apart from the start stays)
        going = drop | loose
        if any(k >= n or k in rules.protected or rules.area[k] > REMOVABLE_AREA for k in going):
            continue
        kept -= going
        removed += sorted(going)
        if records_of(to_quads(part.subset(np.concatenate([pieces[k] for k in sorted(kept) if k < n])))) <= cap:
            break
    sub = part.subset(np.concatenate([pieces[k] for k in sorted(kept) if k < n]))
    return sub, [describe(part, pieces[k]) for k in removed], float(sum(rules.area[k] for k in removed))


def _choice_score(reference: Part, obj: "ArcadeObject", scheme: str, wheels: Part | None = None) -> tuple[float, float]:
    """(worst coverage error, worst defect) of the object as its records draw against the full `reference` in the chase views
    (CHOICE_VIEWS and, fix round 5, OFF_AXIS_VIEWS), the `wheels` in place in both."""
    err = _gate(reference, obj, scheme, CHOICE_VIEWS + OFF_AXIS_VIEWS, wheels)
    return max(e.coverage for e in err.values()), max(e.defect for e in err.values())


def tail_corners(part: Part) -> set:
    """The corners (keys) of the part's pieces on its rear face (`piece_rules`: the body's own lamp housings and lenses and what
    else is lit or coloured there), the largest piece's excepted."""
    rules = piece_rules(part)
    return {_key(c) for i, why in rules.protected.items() if i and why == "rear face"
            for c in part.triangles[rules.pieces[i]].reshape(-1, 3)}


def _fitted(name: str, part: Part, cap: int, schemes: tuple[str, ...], extra: list[CarQuad] = (),
            held: set | None = None, body_gate: bool = False, wheels: Part | None = None) -> ArcadeObject:
    """The object fitted to `cap` by the collapse (`fit`, `held` corners held); the gate compares it with the whole disc part."""
    f = fit(part, cap, extra=extra, held=held)
    return _object(name, f.quads, schemes, cap, disc_triangles=len(part), disc_polygons=len(to_quads(part)), reference=part,
                   body_gate=body_gate, wheels=wheels)


CHASE_HOLDS = (50.0, 2.0, 0.5, 0.1, 0.02)   # the chase candidate's holds on the rear face, the strongest first (`chase_body`)


def seen_faces(part: Part, views=None, size: int = 2 * SILHOUETTE_PIXELS, occluders: Part | None = None) -> np.ndarray:
    """(n,) bool: the part's triangle shows (one-sided, nearest wins, the `occluders` drawn too) to at least one camera of `views`
    (default: the whole envelope, `envelope_views`: every heading 15 degrees apart, every pitch 10 degrees apart from level with the
    car to 60 degrees above it; none from below the ground) at `size` pixels."""
    views = envelope_views() if views is None else views
    tris = part.triangles if occluders is None else np.concatenate([part.triangles, occluders.triangles])
    k = np.arange(len(tris)) + 1
    ids = np.stack([k & 255, (k >> 8) & 255, np.zeros(len(tris), int)], axis=1).astype(np.uint8)
    seen = np.zeros(len(tris), bool)
    for v in views:
        _, pic = rasterise(tris, Frame2D.around(tris, v, size), ids, np.ones(len(tris), bool), shade=False, background=(0, 0, 0))
        t = pic[..., 0].astype(int) + (pic[..., 1].astype(int) << 8)
        seen[np.unique(t[t > 0]) - 1] = True
    return seen[:len(part)]


def describe_faces(part: Part, mask: np.ndarray, wheels: Part | None = None) -> tuple[str, ...]:
    """The masked faces named by place: what they are (an underside, facing the ground, or a face inside the car's shell), where
    along the car (ahead of the front axle, between the axles, behind the rear axle; or front, middle, rear without wheels) and how
    high (low: the lowest quarter of the car's height), with their triangles."""
    pts = part.triangles.reshape(-1, 3)
    h0, h = float(pts[:, 1].min()), float(np.ptp(pts[:, 1]))
    if wheels is not None and len(wheels):
        wz = wheels.triangles.reshape(-1, 3)[:, 2]
        mid = (float(wz.max()) + float(wz.min())) / 2
        front_axle, rear_axle = float(wz[wz > mid].mean()), float(wz[wz < mid].mean())
        where = lambda z: "ahead of the front axle" if z > front_axle else ("behind the rear axle" if z < rear_axle else
                                                                             "between the axles")
    else:
        z0, length = float(pts[:, 2].min()), float(np.ptp(pts[:, 2]))
        where = lambda z: "front" if z > z0 + 2 * length / 3 else ("rear" if z < z0 + length / 3 else "middle")
    n = _right_normals(part.triangles)
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    groups: dict[str, int] = defaultdict(int)
    for i in np.nonzero(mask)[0]:
        c = part.triangles[i].mean(axis=0)
        what = "the underside" if n[i, 1] < -0.5 else "faces inside the shell"
        groups[f"{what}, {where(float(c[2]))}, {'low' if c[1] < h0 + h / 4 else 'high'}"] += 1
    return tuple(f"{k}: {v} triangle{'s' if v > 1 else ''}" for k, v in sorted(groups.items(), key=lambda kv: (-kv[1], kv[0])))


def _candidate(label: str, part: Part, obj: ArcadeObject, left_out=(), share: float = 0.0, scheme: str = PLAYER,
               wheels: Part | None = None) -> Candidate:
    cov, defect = _choice_score(part, obj, scheme, wheels)
    g = obj.worst()
    return Candidate(label, cov, defect, obj.records, tuple(left_out), share, g[0], g[1])


def _score(c: Candidate) -> float:
    return round(2 * c.defect + c.coverage, 4)


def chase_body(name: str, part: Part, cap: int, today: ArcadeObject, today_c: Candidate, scheme: str = PLAYER,
               outside_chase_free: bool = False, wheels: Part | None = None):
    """The chase candidate (fix rounds 4 and 5): the faces NO camera of the envelope sees (`seen_faces`, the car's `wheels` in
    place) left out whole and named by place (`describe_faces`), the rear face's pieces (`tail_corners`) held through the collapse,
    as strongly as CHASE_HOLDS allows: the strongest hold whose chase-view score (CHOICE_VIEWS and OFF_AXIS_VIEWS) is better than
    today's object's and whose gate (the seven views and the off-axis views) is no worse than today's within its pinned margin
    (each term no more than today's rounded up to 1/1000, or the bound); for the lighter copy (`outside_chase_free`, the lead's
    fix-round-4 ruling) the gate may be over only in views outside the chase views, stated in the candidate's `over`. (object or
    None, the candidates weighed, its description of what it leaves out, their share)."""
    seen = seen_faces(part, occluders=wheels)
    area = np.linalg.norm(_right_normals(part.triangles), axis=1)
    out = describe_faces(part, ~seen, wheels)
    share = float(area[~seen].sum() / area.sum())
    kept = part.subset(np.nonzero(seen)[0])
    held = tail_corners(kept)
    bound = QUALITY_BOUNDS.get(name, (1.0, 1.0))
    allowed = (max(bound[0], math.ceil(today_c.gate_coverage * 1000) / 1000), max(bound[1], math.ceil(today_c.gate_defect * 1000) / 1000))
    chase = CHOICE_VIEWS + OFF_AXIS_VIEWS
    tried = []
    for w in CHASE_HOLDS:
        try:
            f = fit(kept, cap, held=held, hold_weight=w)
        except CarConvertError:
            continue
        obj = _object(name, f.quads, (scheme,), cap, disc_triangles=len(part), disc_polygons=len(to_quads(part)), reference=part,
                      body_gate=True, wheels=wheels)
        c = _candidate(f"chase, hold {w:g}", part, obj, out, share, scheme, wheels)
        over = [(v, term, val) for v, e in obj.quality.items()
                for term, val, lim in (("coverage", e.coverage, allowed[0]), ("defect", e.defect, allowed[1])) if val > lim]
        lims = {"coverage": allowed[0], "defect": allowed[1]}
        c = dataclasses.replace(c, over="; ".join(f"{v} {t} {x:.4f} > {lims[t]:.3f}" for v, t, x in over))
        tried.append(c)
        within = not over or (outside_chase_free and all(v not in chase for v, _, _ in over))
        if _score(c) < _score(today_c) and within:
            return obj, tried, out, c.label
    return None, tried, out, ""


def _with_chase(name: str, part: Part, cap: int, today: ArcadeObject, today_label: str, today_out, today_share: float,
                others: list[Candidate], scheme: str = PLAYER, wheels: Part | None = None) -> ArcadeObject:
    """Today's object, or the chase candidate where it is better in the chase views and no worse by the gate (`chase_body`); every
    candidate's numbers kept on the object."""
    today_c = next(c for c in others if c.label == today_label)
    obj, tried, out, label = chase_body(name, part, cap, today, today_c, scheme, outside_chase_free=name == "body_damaged",
                                        wheels=wheels)
    cands = tuple(others) + tuple(tried)
    if obj is None:
        return dataclasses.replace(today, left_out=tuple(today_out), chosen=today_label, candidates=cands)
    return dataclasses.replace(obj, left_out=out, chosen=label, candidates=cands)


def body_object(name: str, part: Part, cap: int, scheme: str = PLAYER, wheels: Part | None = None) -> ArcadeObject:
    """The body (fix round 4): today's collapse, or the chase candidate (`_with_chase`); both measured with the body's gate
    (fix round 5: the off-axis chase views, the `wheels` in place)."""
    today = _fitted(name, part, cap, (scheme,), body_gate=True, wheels=wheels)
    return _with_chase(name, part, cap, today, "collapse", (), 0.0, [_candidate("collapse", part, today, scheme=scheme, wheels=wheels)],
                       scheme, wheels)


def lighter_copy(name: str, part: Part, cap: int, wheels: list[Part], scheme: str = PLAYER) -> ArcadeObject:
    """The lighter copy of the body for the damaged slots (the session lead's fix-round-3 rule b): two candidates, the collapse
    alone (small parts protected, as the body's own reduction) and whole pieces left out under `fit_by_parts`' rules then the
    collapse; the one with the least worst-view score (2 x defect + coverage) against the FULL body in the chase views is taken;
    then, as for the body, the chase candidate where it does better (fix round 4, `_with_chase`). Every candidate's numbers are
    kept on the object (`candidates`); all measured with the body's gate (fix round 5)."""
    placed = Part.join(list(wheels)) if len(wheels) else None
    cands = [("collapse", _fitted(name, part, cap, (scheme,), body_gate=True, wheels=placed), (), 0.0)]
    kept, left_out, share = fit_by_parts(part, cap, wheels)
    if left_out:
        f = fit(kept, cap)
        obj = _object(name, f.quads, (scheme,), cap, disc_triangles=len(part), disc_polygons=len(to_quads(part)), reference=part,
                      body_gate=True, wheels=placed)
        cands.append(("pieces, then collapse", obj, tuple(left_out), share))
    scored = [(c, _candidate(c[0], part, c[1], c[2], c[3], scheme, placed)) for c in cands]
    (label, obj, out, share), _ = min(scored, key=lambda c: (_score(c[1]), c[0][0] != "collapse"))
    return _with_chase(name, part, cap, obj, label, out, share, [c for _, c in scored], scheme, placed)


def convert_car(car: DiscCar, draw: WheelDraw, caps: dict[str, int] = slots.CAPS) -> ArcadeCar:
    """Every object of the caps table for one disc car, each within its cap; the wheel offsets and the eye in the arcade frame.
    `draw`: what the arcade program does to the wheels it draws, read from the user's set (`arcade.cars.wheels.read_wheel_draw`)."""
    ref = reference_parts(car, draw)
    objs: dict[str, ArcadeObject] = {}
    placed = Part.join([wheel_part(car, k, placed=True) for k in range(len(car.wheels))])
    objs["body"] = body_object("body", ref["body"], caps["body"], wheels=placed)
    objs["cockpit"] = _fitted("cockpit", ref["cockpit"], caps["cockpit"], (PLAYER,))
    objs["body_damaged"] = lighter_copy("body_damaged", ref["body_damaged"], caps["body_damaged"],
                                        [wheel_part(car, k, placed=True) for k in range(len(car.wheels))])
    for k, w in enumerate(car.wheels):
        name = f"wheel_{w.name}"
        d = ref[name]
        objs[name] = _object(name, player_wheel(car, k, caps[name], draw), (PLAYER,), caps[name], disc_triangles=len(d),
                             disc_polygons=len(to_quads(d)), reference=d)
    objs["opponent_near"] = _fitted("opponent_near", ref["opponent_near"], caps["opponent_near"], LIVERIES,
                                    held=tail_corners(ref["opponent_near"]))   # seen mostly from behind: its rear face stays
                                                                               # (its lamps: faces of the elodb model itself)
    whole = ref["opponent_far"]
    objs["opponent_far"] = _object("opponent_far", far_hull(car, opponent_part(car, wheels=False, keep_tyres=True),
                                                            caps["opponent_far"]),
                                   LIVERIES, caps["opponent_far"], disc_triangles=len(whole), disc_polygons=len(to_quads(whole)),
                                   reference=whole)
    for name in ("shadow", "shadow_small", "shadow_damage"):
        objs[name] = _object(name, shadow(ref[name].triangles, caps[name]), (SHARED,), caps[name], SHADOW_FLAGS,
                             lambda d: SHADOW_NORMAL)
    for f in range(WHEEL_SET_FRAMES):
        name = f"opponent_wheels_{f}"
        objs[name] = _object(name, wheel_set(car, f, draw), (SHARED,), caps[name])
    missing = set(caps) - set(objs)
    if missing:
        raise CarConvertError(f"no object made for {sorted(missing)}")
    return ArcadeCar(car.index, car.name, objs, wheel_offsets(car), tuple(float(v) for v in to_arcade(np.asarray(car.eye))),
                     tuple(float(v) for v in to_arcade(np.asarray(car.look))))
