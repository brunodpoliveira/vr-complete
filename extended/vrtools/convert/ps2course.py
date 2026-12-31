"""A PS2 course (vrtools.ps2.course) turned into what the arcade build takes from a Saturn course (Phase 90).

docs/spike/2026-11-phase90-ps2-disc-recon.md §6 measures the steps. The PS2 world is in arcade units: arcade = (−x, −y, −z) + the
host's start (`Frame.for_host`: road point 0 of the host's line 0 and the host's collision height there). The lap comes from the
racing line and the tarmac band scanned across it (`build_lap`); the collision from one tarmac quad per section pair, a verge each
side out to the drawn ground or a wall, a wall strip where a wall stands (`collision`, then `merge_straights` and `cell_lists`, the
Saturn path's own); the road tables from `road.road_tables` with the pitch and roll measured on the tarmac (`attitude`); the
scenery from the split-screen set, triangle pairs of one colour merged into quads and the small far faces thinned (`scenery`);
the checkpoints from the `chk.bin` gates; the tunnels from the lamp meshes; a backdrop from the sky pictures.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field, replace

import numpy as np

from vrtools.arcade.tgp import SURFACE_GRASS, SURFACE_TARMAC, SURFACE_WALL, Collision, Quad16
from vrtools.convert.collision import cell_lists, direction_attr, merge_straights, order_corners, tgp_height
from vrtools.convert.geometry import ConvertError, WorldQuad
from vrtools.convert.lap import ROAD_SPACING, Lap, centreline
from vrtools.convert.road import PITCH_CLAMP, PITCH_SIGN, ROLL_CLAMP, ROLL_SIGN
from vrtools.ps2 import vcp
from vrtools.ps2.course import Ps2Course, swatch_colours

ROAD_KINDS = (0, 0x0A, 0x0B)        # tarmac and the kinds lying on it (recon §3.3)
GROUND_KINDS = (1, 2, 3, 0x0D)      # kerb and verge
KERB_KINDS = (1,)                   # the kerb strips beside the tarmac (recon §3.3): in the collision's tarmac band
SCAN_REACH = 45.0                   # lateral scan, each side (units)
SCAN_STEP = 0.5
# vr-complete (GitHub issue 12, `island_buildings`): the game stops the centre of a car at the edge of a wall, so the walls of such
# a building stand BODY_ROOM units outside its drawn faces (a wheel is 0.9 from the centre). A building is a closed outline of
# upright faces on the ground, one of them BUILDING_HEIGHT high or higher, within BUILDING_NEAR of the lap and of a fork
BODY_ROOM, BUILDING_HEIGHT, BUILDING_NEAR = 1.2, 10.0, 40.0
BLOCK_LEAST = 0.2                   # ... square units of a road quad on the block that count
PAVE_MARGIN = 0.5                   # ... units into the drawn road (`pave_verges`): the edges of the bands are up to 0.4 off it
QUAD_LEAST = 1e-3                     # vr-complete (`_verge_quads`): square units of the smallest quad of a part
CUT_MARGIN, CUT_LEAST = 1.0, 0.05    # vr-complete (`cut_verges`): units into the road, and square units of the smallest part kept
FOLLOW_DY = 1.5                      # vr-complete (`Ground.follow`): the ground rises or falls less than this in one SCAN_STEP
MAX_GROUND = 40.0                   # a verge reaches at most this far past the tarmac (collision.MARGIN)
SECTION_SPACING = 8.0               # cross-sections every 8 units (the Saturn slices' ~8.6)
WALL_STRIP = 4.0                    # the run-off's edge strip (surface 5) where a wall stands
WIDE_STRIPS = (12.0, 8.0, 6.0)      # `widen_walls`: the widths to try, the widest first (12: collision.WALL_WIDTH)
WIDE_MARGIN = 1.0                   # ... the added part may cover this much of other ground
WIDE_LEVEL = 12.0                   # ... ground farther than this above or below the strip does not count
MIN_VERGE = 1.0
INNER_MARGIN = 4.0                  # a wall crossing the scan line this far or more inside the tarmac edge, with tarmac beyond it,
                                    # stands IN the road (Beltway's divider of pylons at road points 54-64): not the road's edge
DIVIDER_MIN = 1.5                   # the narrowest divider wall quad (a single crossing: a thin wall)
THIN = 6.0                          # xz area under which a scenery face farther than 40 units from the road is left out (§6.2)
TUNNEL_REACH = 20.0                 # road points this near a tunnel lamp are in the tunnel
GATE_REACH = 20.0                   # a gate this near the centreline counts as crossing it
FORK_KIND = 0x40                    # vr-complete (report 24): the road of a fork of a custom track (`custom.fork_road`): not a
                                    # kind of the PS2 disc. The road of the course is scanned without it, and each fork with it
FORK_SPACING = 6.0                  # the sections of a fork are this far apart along its line
FORK_OPEN_NEAR = 30.0               # `open_to_road` on a 32X course: the sections this near a fork's line
HOLE_CELL, HOLE_REACH, HOLE_MIN = 0.25, 45.0, 0.25   # vr-complete (GitHub issue 10, `fork_floor`): the grid step and its reach about
                                    # the end of a fork (units), and the smallest hole that gets a quad (square units)
FORK_ON = 1.0                       # a section of a fork is kept when its band reaches this near the line of the fork or nearer
FORK_WIDE = 1.5                     # vr-complete (GitHub issue 8, report 4): a band of a fork wider than this many times the
                                    # middle width of its fork is clipped to that width about the line of the fork


# ---- frame -------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Frame:
    tx: float
    ty: float
    tz: float

    def pts(self, p) -> np.ndarray:
        q = np.array(p, dtype=float)
        q[..., 0] = self.tx - q[..., 0]
        q[..., 1] = self.ty - q[..., 1]
        q[..., 2] = self.tz - q[..., 2]
        return q

    @staticmethod
    def for_host(rs, host: int) -> "Frame":
        """The PS2 origin (its start line, heading −z) on the host's road point 0 (heading +z), at the host's collision height
        there (the tarmac quad containing it, else the nearest quad's centre)."""
        from vrtools.arcade.bank import all_lines
        from vrtools.arcade.tgp import decode_collision
        from vrtools.convert.collision import _point_in_xz
        p0 = all_lines(rs, host)[0][0]
        col = decode_collision(rs, host)
        inside = [q for q in col.quads if _point_in_xz(q.corners, p0.x, p0.z)]
        if inside:
            y = max(tgp_height(q.corners, p0.x, p0.z) for q in inside)
        else:
            q = min(col.quads, key=lambda q: (q.centre[0] - p0.x) ** 2 + (q.centre[2] - p0.z) ** 2)
            y = q.centre[1]
        return Frame(float(p0.x), float(y), float(p0.z))


# ---- triangle queries --------------------------------------------------------------------------------------------

class _TriIndex:
    def __init__(self, tris: np.ndarray, cell: float = 8.0):
        self.cell = cell
        self.b = defaultdict(list)
        xz = tris[:, :, [0, 2]]
        lo = np.floor(xz.min(1) / cell).astype(int)
        hi = np.floor(xz.max(1) / cell).astype(int)
        for i in range(len(tris)):
            for cx in range(lo[i, 0], hi[i, 0] + 1):
                for cz in range(lo[i, 1], hi[i, 1] + 1):
                    self.b[(cx, cz)].append(i)
        self.a = xz[:, 0]
        self.v0, self.v1 = xz[:, 1] - xz[:, 0], xz[:, 2] - xz[:, 0]
        self.den = self.v0[:, 0] * self.v1[:, 1] - self.v1[:, 0] * self.v0[:, 1]
        self.y = tris[:, :, 1]

    def at(self, x: float, z: float) -> list[tuple[int, float]]:
        ids = self.b.get((int(math.floor(x / self.cell)), int(math.floor(z / self.cell))))
        if not ids:
            return []
        ids = np.array(ids)
        ids = ids[np.abs(self.den[ids]) > 1e-9]
        d = self.den[ids]
        px, pz = x - self.a[ids, 0], z - self.a[ids, 1]
        u = (px * self.v1[ids, 1] - self.v1[ids, 0] * pz) / d
        v = (self.v0[ids, 0] * pz - px * self.v0[ids, 1]) / d
        ok = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        return [(int(i), float(self.y[i, 0] + uu * (self.y[i, 1] - self.y[i, 0]) + vv * (self.y[i, 2] - self.y[i, 0])))
                for i, uu, vv in zip(ids[ok], u[ok], v[ok])]


class Ground:
    """The AT triangles in the arcade frame; `probe` = (kind, height) of the triangle under (x, z) nearest `h_ref`."""

    road_kinds = ROAD_KINDS             # the kinds of the road band (`scan`)
    drawn_kinds = None                  # the kinds of the drawn ground beyond the band; None: ground kinds and road kinds
    follows = False                     # vr-complete (GitHub issue 12): `scan` follows the slope of the ground across the road

    def __init__(self, road: list[vcp.CollisionSet], frame: Frame):
        s = vcp.merged(road)
        self.tris = frame.pts(s.triangles)
        self.kinds = s.kinds.astype(int)
        self.idx = _TriIndex(self.tris)

    def view(self, road_kinds, drawn_kinds) -> "Ground":
        """vr-complete (report 24): the same ground with other kinds for the road band and the drawn ground (`scan`)."""
        out = object.__new__(Ground)
        out.__dict__.update(self.__dict__)
        out.road_kinds, out.drawn_kinds = tuple(road_kinds), tuple(drawn_kinds)
        return out

    def probe(self, x: float, z: float, h_ref: float | None, max_dy: float = 4.0):
        hits = self.idx.at(x, z)
        if not hits:
            return None, None
        if h_ref is None:
            i, y = max(hits, key=lambda h: h[1])
        else:
            i, y = min(hits, key=lambda h: abs(h[1] - h_ref))
            if abs(y - h_ref) > max_dy:
                return None, None
        return int(self.kinds[i]), y

    def follow(self, p, r, offs, start: int, h: float) -> tuple[list, list]:
        """vr-complete (GitHub issue 12): (kinds, heights) at the offsets `offs` from `p` along `r`, from the index `start` (height
        `h`) outward: each place is probed at the height of the place before it, not at the height of the road's middle. On a
        banked bend of Sand Park the outer part of the road is 4 to 7 units higher than the middle, and the scan did not see
        it. On its hill the ground beside the road falls 5 to 10 units. A side stops at the first place with no ground."""
        kinds, hs = [None] * len(offs), [None] * len(offs)
        for steps in (range(start, len(offs)), range(start - 1, -1, -1)):
            ref = h
            for i in steps:
                kinds[i], hs[i] = self.probe(p[0] + offs[i] * r[0], p[1] + offs[i] * r[1], ref, FOLLOW_DY)
                if kinds[i] is None:
                    break
                ref = hs[i]
        return kinds, hs


class Walls:
    """The KB triangles' xz footprints as segments; `hit` = the nearest crossing of a ray standing at height `h`."""

    def __init__(self, walls: list[vcp.CollisionSet], frame: Frame, cell: float = 32.0):
        s = vcp.merged(walls)
        t = frame.pts(s.triangles)
        xz = t[:, :, [0, 2]]
        d = np.stack([np.linalg.norm(xz[:, 0] - xz[:, 1], axis=1), np.linalg.norm(xz[:, 0] - xz[:, 2], axis=1),
                      np.linalg.norm(xz[:, 1] - xz[:, 2], axis=1)], 1)
        pairs = np.array([(0, 1), (0, 2), (1, 2)])[np.argmax(d, 1)]
        r = np.arange(len(xz))
        self.a, self.b = xz[r, pairs[:, 0]], xz[r, pairs[:, 1]]
        self.ylo, self.yhi = t[:, :, 1].min(1), t[:, :, 1].max(1)
        self.cell = cell
        self.bk = defaultdict(list)
        lo = np.floor(np.minimum(self.a, self.b) / cell).astype(int)
        hi = np.floor(np.maximum(self.a, self.b) / cell).astype(int)
        for i in range(len(self.a)):
            for cx in range(lo[i, 0], hi[i, 0] + 1):
                for cz in range(lo[i, 1], hi[i, 1] + 1):
                    self.bk[(cx, cz)].append(i)

    def hit(self, p, r, reach: float, h: float) -> float | None:
        t = self.crossings(p, r, reach, h)
        return t[0] if t else None

    def near(self, p, dist: float, h: float) -> bool:
        """Whether a wall standing at height `h` passes within `dist` of the point `p` (x, z)."""
        ids = set()
        for dx in (-dist, 0.0, dist):
            for dz in (-dist, 0.0, dist):
                ids.update(self.bk.get((int(math.floor((p[0] + dx) / self.cell)), int(math.floor((p[1] + dz) / self.cell))), ()))
        if not ids:
            return False
        ids = np.array(sorted(ids))
        ids = ids[(self.ylo[ids] <= h + 2.0) & (self.yhi[ids] >= h + 0.3)]
        if not len(ids):
            return False
        a, e = self.a[ids], self.b[ids] - self.a[ids]
        w = np.clip(((p[0] - a[:, 0]) * e[:, 0] + (p[1] - a[:, 1]) * e[:, 1]) / ((e ** 2).sum(1) + 1e-12), 0, 1)
        return bool((np.hypot(a[:, 0] + w * e[:, 0] - p[0], a[:, 1] + w * e[:, 1] - p[1]) < dist).any())

    def crossings(self, p, r, reach: float, h) -> list[float]:
        """Every crossing of the ray (from `p`, direction `r`, within `reach`) with a wall standing at height `h`, nearest first.
        vr-complete (GitHub issue 12): `h` can be a function of the distance along the ray (the height of the ground there)."""
        ids = set()
        for s in np.linspace(0, reach, int(reach // 4.0) + 2):          # every 4 units: no bucket the ray crosses is skipped
            ids.update(self.bk.get((int(math.floor((p[0] + r[0] * s) / self.cell)), int(math.floor((p[1] + r[1] * s) / self.cell))), ()))
        if not ids:
            return []
        ids = np.array(sorted(ids))
        if not callable(h):
            ids = ids[(self.ylo[ids] <= h + 2.0) & (self.yhi[ids] >= h + 0.3)]
        if not len(ids):
            return []
        a, e = self.a[ids], self.b[ids] - self.a[ids]
        den = r[0] * e[:, 1] - r[1] * e[:, 0]
        ok = np.abs(den) > 1e-9
        safe = np.where(ok, den, 1.0)
        ax, az = a[:, 0] - p[0], a[:, 1] - p[1]
        t = np.where(ok, (ax * e[:, 1] - az * e[:, 0]) / safe, np.inf)
        u = np.where(ok, (ax * r[1] - az * r[0]) / safe, -1.0)
        good = ok & (t > 0.5) & (t <= reach) & (u >= -1e-6) & (u <= 1 + 1e-6)
        if callable(h):
            there = np.array([h(float(v)) if g else 0.0 for v, g in zip(t, good)])
            good &= (self.ylo[ids] <= there + 2.0) & (self.yhi[ids] >= there + 0.3)
        return sorted(float(v) for v in t[good])


# ---- the lap -----------------------------------------------------------------------------------------------------

def smooth_closed(p: np.ndarray, window: int) -> np.ndarray:
    if window <= 1:
        return p
    h = window // 2
    ext = np.concatenate([p[-h:], p, p[:h]])
    k = np.ones(window) / window
    return np.stack([np.convolve(ext[:, j], k, mode="valid") for j in range(p.shape[1])], 1)[:len(p)]


def resample_closed(p: np.ndarray, step: float) -> np.ndarray:
    q = np.vstack([p, p[:1]])
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.arange(0.0, s[-1] - step / 2, step)
    return np.stack([np.interp(t, s, q[:, j]) for j in range(p.shape[1])], 1)


def tangents(p: np.ndarray) -> np.ndarray:
    d = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    return d / np.linalg.norm(d, axis=1, keepdims=True)


@dataclass
class Section:
    centre: tuple[float, float]
    dirn: tuple[float, float]
    height: float
    left: float                 # tarmac edges, along the right-hand lateral from the centre (left < 0 < right)
    right: float
    h_left: float               # tarmac heights at the edges
    h_right: float
    ground_left: float          # outer ends of the drawn ground (kerb, verge), capped
    ground_right: float
    wall_left: float | None     # walls' distances from the centre, if within reach
    wall_right: float | None
    kerb_left: float = 0.0      # outer ends of the kerb strips (kind 1) touching the tarmac; the tarmac edge where there is none
    kerb_right: float = 0.0
    divider: tuple[float, float] | None = None   # a wall standing in the road (lateral offsets of its two faces), tarmac each side
    divider_end: float | None = None             # where that divider stops (or starts) toward the next section (`divider_ends`)
    h_ground_left: float | None = None           # vr-complete (GitHub issue 12, `Ground.follows`): the heights of the outer ends of
    h_ground_right: float | None = None          # the drawn ground; None: the height of the tarmac's edge

    def at(self, off: float, y: float | None = None) -> tuple[float, float, float]:
        r = (self.dirn[1], -self.dirn[0])
        if y is None:
            t = (off - self.left) / ((self.right - self.left) or 1.0)
            y = self.h_left + min(1.0, max(0.0, t)) * (self.h_right - self.h_left)
        return (self.centre[0] + off * r[0], y, self.centre[1] + off * r[1])


def line_through(offs, heights, at) -> tuple[float, ...]:
    """vr-complete (GitHub issue 12): the heights at the places `at` of the best line through `heights` at the offsets `offs`.
    `np.polyfit` gave other last digits on Windows than on Linux. The height of a flat road can be in the middle between two
    32-bit numbers, and then the two builders wrote different sets. Here a flat road keeps its height, digit for digit."""
    x, y = [float(v) - float(offs[0]) for v in offs], [float(v) - float(heights[0]) for v in heights]
    mx, my = math.fsum(x) / len(x), math.fsum(y) / len(y)
    slope = math.fsum((a - mx) * b for a, b in zip(x, y)) / math.fsum((a - mx) * (a - mx) for a in x)
    return tuple(float(heights[0]) + (my + slope * (float(v) - float(offs[0]) - mx)) for v in at)


def scan(ground: Ground, walls: Walls | None, p, d, h_ref) -> Section | None:
    """The tarmac band across the point `p` (direction `d`) at the reference height: its edges and heights, the drawn ground
    beyond, the walls."""
    r = (d[1], -d[0])
    offs = np.arange(-SCAN_REACH, SCAN_REACH + SCAN_STEP / 2, SCAN_STEP)
    probes = [ground.probe(p[0] + o * r[0], p[1] + o * r[1], h_ref) for o in offs]
    kinds = [k for k, _ in probes]
    hs = [h for _, h in probes]
    road = np.array([k in ground.road_kinds for k in kinds])
    if not road.any():
        return None
    mid = len(offs) // 2
    idx = np.flatnonzero(road)
    lo = hi = int(idx[np.argmin(np.abs(idx - mid))])
    if ground.follows:
        kinds, hs = ground.follow(p, r, offs, lo, hs[lo])
        road = np.array([k in ground.road_kinds for k in kinds])
    while lo > 0 and road[lo - 1]:
        lo -= 1
    while hi < len(offs) - 1 and road[hi + 1]:
        hi += 1
    kl, kr = lo, hi
    while kl > 0 and kinds[kl - 1] in KERB_KINDS:
        kl -= 1
    while kr < len(offs) - 1 and kinds[kr + 1] in KERB_KINDS:
        kr += 1
    gl, gr = lo, hi
    if ground.drawn_kinds is None:
        drawn = lambda k: k is not None and (k in GROUND_KINDS or k in ROAD_KINDS)
    else:
        drawn = lambda k: k in ground.drawn_kinds
    while gl > 0 and drawn(kinds[gl - 1]):
        gl -= 1
    while gr < len(offs) - 1 and drawn(kinds[gr + 1]):
        gr += 1
    left, right = offs[lo] - SCAN_STEP / 2, offs[hi] + SCAN_STEP / 2
    c = (left + right) / 2
    cen = (p[0] + c * r[0], p[1] + c * r[1])
    h = hs[(lo + hi) // 2]
    h = h_ref if h is None else h
    wl = wr = divider = None
    if walls is not None:
        level = h
        if ground.follows:                             # (the height of the ground at a place, or of the last ground before it)
            known = [i for i, y in enumerate(hs) if y is not None]
            level = lambda off: float(np.interp(off + c, offs[known], [hs[i] for i in known]))
        wl, wr, divider = _walls_across(walls, cen, r, (right - left) / 2, level)
        if ground.follows:       # the ground ends (or the scan does) and no wall is in reach: a wall at that end. (Not where the
            wl = c - offs[gl] if wl is None and (gl == 0 or kinds[gl - 1] is None) else wl        # ground meets another road)
            wr = offs[gr] - c if wr is None and (gr == len(offs) - 1 or kinds[gr + 1] is None) else wr
    third = max(1, (hi - lo + 1) // 3)                 # the edge heights: medians of the band's outer thirds (a kerb cell or a
    hl = float(np.median([y for y in hs[lo:lo + third] if y is not None] or [h]))      # neighbouring level at the very edge
    hr = float(np.median([y for y in hs[hi + 1 - third:hi + 1] if y is not None] or [h]))   # would tilt the whole band)
    if ground.follows and hi - lo >= 4:                # the best line through the heights of the band: the medians made a banked
        hl, hr = line_through(offs[lo:hi + 1], hs[lo:hi + 1], (left, right))               # road up to 2.5 units too flat
    return Section(cen, (float(d[0]), float(d[1])), float(h), float(left - c), float(right - c), hl, hr,
                   float(max(offs[gl] - c, left - c - MAX_GROUND)), float(min(offs[gr] - c, right - c + MAX_GROUND)), wl, wr,
                   float(offs[kl] - SCAN_STEP / 2 - c) if kl < lo else float(left - c),
                   float(offs[kr] + SCAN_STEP / 2 - c) if kr > hi else float(right - c), divider,
                   h_ground_left=float(hs[gl]) if ground.follows else None, h_ground_right=float(hs[gr]) if ground.follows else None)


def _walls_across(walls: Walls, cen, r, half: float, h):
    """(left wall, right wall, divider) across a band of half-width `half` centred on `cen` (right-hand lateral `r`). The road's
    edge walls are the first crossings each side that are not INSIDE the band: a wall crossing farther than INNER_MARGIN inside
    the tarmac edge has tarmac beyond it and stands in the road (a divider: (lateral offsets of its faces), at least DIVIDER_MIN
    wide); taken as the edge, it made verges and wall strips over both carriageways (Beltway's pylons after the start).
    `h`: the height, or a function of the lateral offset that gives it (`Ground.follows`)."""
    rc = walls.crossings(cen, r, SCAN_REACH, h)
    lc = walls.crossings(cen, (-r[0], -r[1]), SCAN_REACH, (lambda t: h(-t)) if callable(h) else h)
    inner = [-t for t in lc if t < half - INNER_MARGIN] + [t for t in rc if t < half - INNER_MARGIN]
    wr = next((t for t in rc if t >= half - INNER_MARGIN), None)
    wl = next((t for t in lc if t >= half - INNER_MARGIN), None)
    divider = None
    if inner:
        lo_d, hi_d = min(inner), max(inner)
        if hi_d - lo_d < DIVIDER_MIN:
            m = (lo_d + hi_d) / 2
            lo_d, hi_d = m - DIVIDER_MIN / 2, m + DIVIDER_MIN / 2
        divider = (float(lo_d), float(hi_d))
    return wl, wr, divider


def _between(a: Section, b: Section, f: float, divider) -> Section:
    """The cross-section at fraction `f` from `a` to `b` (every field interpolated), with `divider`."""
    lerp = lambda u, v: u + f * (v - u)
    d = (lerp(a.dirn[0], b.dirn[0]), lerp(a.dirn[1], b.dirn[1]))
    dn = math.hypot(*d) or 1.0
    return Section((lerp(a.centre[0], b.centre[0]), lerp(a.centre[1], b.centre[1])), (d[0] / dn, d[1] / dn), lerp(a.height, b.height),
                   lerp(a.left, b.left), lerp(a.right, b.right), lerp(a.h_left, b.h_left), lerp(a.h_right, b.h_right),
                   lerp(a.ground_left, b.ground_left), lerp(a.ground_right, b.ground_right), a.wall_left, a.wall_right,
                   lerp(a.kerb_left, b.kerb_left), lerp(a.kerb_right, b.kerb_right), divider,
                   h_ground_left=None if a.h_ground_left is None or b.h_ground_left is None else lerp(a.h_ground_left, b.h_ground_left),
                   h_ground_right=None if a.h_ground_right is None or b.h_ground_right is None else lerp(a.h_ground_right, b.h_ground_right))


def divider_ends(walls: Walls, secs: list[Section], step: float = 0.5) -> None:
    """Where a divider begins or ends between two sections (one has it, the other not): `divider_end` on the pair's first
    section = the fraction from it to the next at which the divider's footprint stops (or starts), found every `step` units."""
    n = len(secs)
    for k in range(n):
        a, b = secs[k], secs[(k + 1) % n]
        if (a.divider is None) == (b.divider is None):
            continue
        length = math.dist(a.centre, b.centre)
        fs = [i * step / length for i in range(1, int(length / step))] if length > step else []
        has = []
        for f in fs:
            e = _between(a, b, f, None)
            r = (e.dirn[1], -e.dirn[0])
            has.append(_walls_across(walls, e.centre, r, (e.right - e.left) / 2, e.height)[2] is not None)
        if a.divider is not None:              # it ends: the last fraction still crossing it
            a.divider_end = max((f for f, h in zip(fs, has) if h), default=0.0)
        else:                                  # it begins: the first fraction crossing it
            a.divider_end = min((f for f, h in zip(fs, has) if h), default=1.0)


def centred_on(s: Section, p) -> Section:
    """The section `s` measured from the point `p` on its own lateral (the same band, the same walls): its centre is `p`.
    The walls are distances (both > 0), not lateral offsets: the left wall's distance changes by -off (his report of
    2026-12-08: with +off, a wall stood up to 8 units inside the drawn tarmac on the left of Highland's top U-turn)."""
    r = (s.dirn[1], -s.dirn[0])
    off = (s.centre[0] - p[0]) * r[0] + (s.centre[1] - p[1]) * r[1]
    return replace(s, centre=(float(p[0]), float(p[1])), left=s.left + off, right=s.right + off,
                   ground_left=s.ground_left + off, ground_right=s.ground_right + off,
                   wall_left=None if s.wall_left is None else s.wall_left - off,
                   wall_right=None if s.wall_right is None else s.wall_right + off,
                   kerb_left=s.kerb_left + off, kerb_right=s.kerb_right + off,
                   divider=None if s.divider is None else (s.divider[0] + off, s.divider[1] + off))


def sloped(h: float | None, h0: float | None) -> float | None:
    """The height to scan the next section at: the last height `h`, plus the change from the one before (`h0`). On a steep
    road the last height alone can be more than `Ground.probe`'s max_dy from the road ahead. Then the scan finds only the
    part of the band that is near that height. On the descent of Sand Park near (440, 285) the road falls about 6 units in
    each 8-unit section, and the scan found a band 14 units wide, 11 units to the left of the racing line (30 units wide)."""
    return h if h is None or h0 is None else 2 * h - h0


STEADY_ROOM = 8.0                   # `steady`: the room that the centre keeps inside each edge of the band (the AI lines reach 8)
STEADY_PASSES = 2                   # ... measured this many times, each from the centre that the pass before gave


def build_lap(ground: Ground, walls: Walls, racing_line: np.ndarray, spacing: float = SECTION_SPACING,
              steady: bool = False) -> tuple[Lap, list[Section]]:
    """The lap from the racing line (x, z, arcade frame): densified and smoothed, the tarmac band scanned across it every 5 units,
    the band's middle smoothed and scanned again every `spacing` units. One Lap "slice" per section, in lap order from the start.
    With `steady` (vr-complete, a 32X course: the line is the racing line of the game) the centre is the racing line where it has
    STEADY_ROOM inside each edge of the band, else the nearest place that has it, else (a band narrower than 2 * STEADY_ROOM)
    the band's middle; smoothed as the middle is, and the sections are measured from there (`centred_on`). The middle itself is
    not a line to drive where the band changes its width fast: on Highland it moved 22 units across the S-bend after the
    start, and the line turned 66 degrees at one point there. The racing line itself is not either: on Sand Park (points 299 to
    305) it runs on the edge of the band, and two drivers whose line was beside it stayed there for the whole race."""
    line = smooth_closed(resample_closed(np.asarray(racing_line, float), 1.0), 21)
    pts = resample_closed(line, 5.0)
    if steady:
        c = pts
        for _ in range(STEADY_PASSES):       # (a point off the tarmac has no band: its distance comes from its neighbours, and
            offsets, h, h0 = [], None, None  # the next pass scans from there)
            for p, d in zip(c, tangents(c)):
                s = scan(ground, walls, p, d, sloped(h, h0))     # (with the walls, as the sections: a wall can cut the band)
                if s is None:
                    offsets.append(np.nan)
                    continue
                h, h0 = s.height, h
                middle = (s.centre[0] - p[0]) * d[1] - (s.centre[1] - p[1]) * d[0]      # (on the lateral r = (d[1], -d[0]))
                lo, hi = middle + s.left + STEADY_ROOM, middle + s.right - STEADY_ROOM  # where the centre has its room
                offsets.append(middle if lo > hi else min(hi, max(lo, 0.0)))
            o = np.array(offsets)
            known = np.flatnonzero(~np.isnan(o))
            if len(known):
                n = len(o)
                o = np.interp(np.arange(n), np.concatenate([known - n, known, known + n]), np.tile(o[known], 3))
            else:
                o = np.zeros(len(o))
            r = np.stack([tangents(c)[:, 1], -tangents(c)[:, 0]], 1)
            c = smooth_closed(c + o[:, None] * r, 7)
        c = resample_closed(c, spacing)
    else:
        centres, h = [], None
        for p, d in zip(pts, tangents(pts)):
            s = scan(ground, None, p, d, h)
            if s is not None:
                h = s.height
            centres.append(s.centre if s is not None else tuple(p))
        c = resample_closed(smooth_closed(np.array(centres), 7), spacing)
    secs, h, h0 = [], None, None
    for p, d in zip(c, tangents(c)):
        s = scan(ground, walls, p, d, sloped(h, h0) if steady else h)
        if s is None:
            hh = h if h is not None else 0.0
            s = Section((float(p[0]), float(p[1])), (float(d[0]), float(d[1])), hh, -6.0, 6.0, hh, hh, -6.0, 6.0, None, None, -6.0, 6.0)
        elif steady:
            s = centred_on(s, p)
        h, h0 = s.height, h
        secs.append(s)
    if walls is not None:
        divider_ends(walls, secs)
    cen = [s.centre for s in secs]
    arc = [0.0]
    for a, b in zip(cen, cen[1:]):
        arc.append(arc[-1] + math.dist(a, b))
    order = list(range(len(cen)))
    return Lap(order, arc, arc[-1] + math.dist(cen[-1], cen[0]), 0, cen, [], order, list(arc)), secs


# ---- collision ---------------------------------------------------------------------------------------------------

def _quad(corners, d) -> Quad16:
    c = order_corners(corners, d[0], d[1])
    centre = tuple(sum(p[i] for p in c) / 4 for i in range(3))
    return Quad16(tuple(tuple(float(v) for v in p) for p in c), centre, direction_attr(d[0], d[1]))


def _across(w: Quad16) -> bool:
    """The longest edge of the quad `w` (a wall strip) is more than 45 degrees off the direction of its band (its attr)."""
    phi = -(w.attr & 0xFFFF) * 2 * math.pi / 65536             # (collision.direction_attr: -atan2(dx, dz))
    dx, dz = math.sin(phi), math.cos(phi)
    c = [(p[0], p[2]) for p in w.corners]
    ex, ez = max(((c[(k + 1) % 4][0] - c[k][0], c[(k + 1) % 4][1] - c[k][1]) for k in range(4)), key=lambda e: math.hypot(*e))
    return abs(ex * dz - ez * dx) > math.hypot(ex, ez) * math.sqrt(0.5)


def _apart(a: Quad16, b: Quad16, margin: float) -> bool:
    """The XZ footprints of two convex quads do not overlap by more than `margin` (separating-axis test)."""
    pa, pb = [(c[0], c[2]) for c in a.corners], [(c[0], c[2]) for c in b.corners]
    for poly in (pa, pb):
        for k in range(len(poly)):
            ex, ez = poly[(k + 1) % len(poly)][0] - poly[k][0], poly[(k + 1) % len(poly)][1] - poly[k][1]
            n = math.hypot(ex, ez)
            if n < 1e-9:
                continue
            ax, az = -ez / n, ex / n
            ra, rb = [ax * x + az * z for x, z in pa], [ax * x + az * z for x, z in pb]
            if max(ra) <= min(rb) + margin or max(rb) <= min(ra) + margin:
                return True
    return False


LANE_CLEAR_MARGIN = 1.5             # vr-complete (report 12): a verge or a wall may overlap a lane's road piece by this much (the pit wall: 1 unit)


NARROW_VERGE = 0.05                 # vr-complete (GitHub issue 11): with `close`, the narrowest verge before a wall


def _sides(a: Section, b: Section, d, walls: list, close: bool = False) -> tuple:
    """The verge each side of the band from `a` to `b` (None where it is narrower than MIN_VERGE at both ends), out to the
    drawn ground or the wall, at the height of the band's edge. A wall strip goes into `walls` where walls stand on both.
    vr-complete (GitHub issue 11): with `close`, a verge before a wall can be as narrow as NARROW_VERGE. Without it, a strip of
    up to MIN_VERGE units before the wall had no floor. The game gives a wheel there the height 0, and the car turned over."""
    vs = []
    for side, sg in ((0, -1.0), (1, 1.0)):
        ea, eb = (a.kerb_left, b.kerb_left) if side == 0 else (a.kerb_right, b.kerb_right)
        ya, yb = (a.h_left, b.h_left) if side == 0 else (a.h_right, b.h_right)
        ga, gb = (a.ground_left, b.ground_left) if side == 0 else (a.ground_right, b.ground_right)
        wa, wb = (a.wall_left, b.wall_left) if side == 0 else (a.wall_right, b.wall_right)
        oa = sg * min(abs(ga), wa) if wa is not None else ga
        ob = sg * min(abs(gb), wb) if wb is not None else gb
        # (GitHub issue 12: the verge goes down or up to the drawn ground at its outer end. Before, it was level)
        za, zb = (a.h_ground_left, b.h_ground_left) if side == 0 else (a.h_ground_right, b.h_ground_right)
        za, zb = ya if za is None else za, yb if zb is None else zb
        # (a wall a little inside the edge of the band leaves no strip)
        strip = close and wa is not None and wb is not None and max(sg * (oa - ea), sg * (ob - eb)) > NARROW_VERGE
        if abs(oa - ea) < MIN_VERGE and abs(ob - eb) < MIN_VERGE and not strip:
            vs.append(None)
        else:
            vs.append(_quad([b.at(eb, yb), b.at(ob, zb), a.at(oa, za), a.at(ea, ya)], d))
        if wa is not None and wb is not None:
            walls.append(_quad([b.at(ob, zb), b.at(ob + sg * WALL_STRIP, zb), a.at(oa + sg * WALL_STRIP, za), a.at(oa, za)], d))
    return tuple(vs)


def _strip_ends(w: Quad16, floor_c: np.ndarray) -> list[tuple[int, int]] | None:
    """The two short sides of the wall strip `w` as (inner corner, outer corner): the sides of WALL_STRIP length. The inner
    corners are the ones nearer the ground that the strip borders (`floor_c`, the nearest points of it). None when `w` is not
    a strip of that width."""
    c = np.array(w.corners)[:, [0, 2]]
    long = [float(np.hypot(*(c[(k + 1) % 4] - c[k]))) for k in range(4)]
    k = 0 if abs(long[0] - WALL_STRIP) + abs(long[2] - WALL_STRIP) < abs(long[1] - WALL_STRIP) + abs(long[3] - WALL_STRIP) else 1
    if max(abs(long[k] - WALL_STRIP), abs(long[k + 2] - WALL_STRIP)) > 0.05:
        return None
    one, two = (k, (k + 3) % 4), ((k + 1) % 4, (k + 2) % 4)         # the two long sides
    def away(side):
        return float(np.hypot(*(floor_c - c[list(side)].mean(0)).T).min())
    (a, b), (e, f) = (one, two) if away(one) <= away(two) else (two, one)
    return [(a, e), (b, f)]


JOIN_LEAST, JOIN_MOST = 1.0, 18.0    # vr-complete (GitHub issue 11): the width of a gap between two wall strips that `join_walls` closes
JOIN_REACH = 70.0                   # ... within this of an end of a fork
JOIN_FLOOR = 8.0                    # ... with a floor this far in from the new strip


def join_walls(walls: list[Quad16], floor: list[Quad16], lines: list) -> tuple[list[Quad16], list[Quad16]]:
    """vr-complete (GitHub issue 11): (the wall strips over the gaps in the walls at the ends of the forks, a floor before each).
    The strips of the lap and the strips of a fork come from sections of their own, and where the fork joins the road a strip of
    the one can end some units before the first strip of the other. On Highland a gap of 11 units was at the river bend, between
    the bend and the bridge: a car went through it and drove on the water. Another one, of 16.3 units, was beside the river before
    the tunnel, 59 to 65 units from the end of the fork there. Two free ends are joined when each strip goes on
    towards the other end, and no `floor` lies between them (a gap with a road in it is the mouth of a road)."""
    from vrtools.convert.collision import _point_in_xz
    ends = np.array([e for line in lines for e in (line[0], line[-1])], float).reshape(-1, 2)
    near = [w for w in walls if len(ends) and np.hypot(*(ends - (w.centre[0], w.centre[2])).T).min() < JOIN_REACH + WALL_STRIP]
    if not near or not floor:
        return [], []
    edge = np.array([[(c[0], c[2]) for c in q.corners] for q in floor])
    edge = np.concatenate([edge.reshape(-1, 2), ((edge + np.roll(edge, 1, 1)) / 2).reshape(-1, 2)])
    free = []                                           # (strip, inner corner, outer corner, the way that the strip goes on)
    for i, w in enumerate(near):
        found = _strip_ends(w, edge)
        for (a, b), (e, _) in ((found[0], found[1]), (found[1], found[0])) if found else ():
            on = np.array(w.corners[a]) - np.array(w.corners[e])
            free.append((i, np.array(w.corners[a]), np.array(w.corners[b]), on[[0, 2]]))
    flat = np.array([f[1][[0, 2]] for f in free]).reshape(-1, 2)
    own = np.array([f[0] for f in free])
    lone = [k for k, f in enumerate(free) if np.hypot(*(flat[own != f[0]] - flat[k]).T).min(initial=99.0) > JOIN_LEAST]
    pairs = []
    for x, k in enumerate(lone):
        for m in lone[x + 1:]:
            (i, p, _, go), (j, q, _, back) = free[k], free[m]
            gap = (q - p)[[0, 2]]
            long = float(np.hypot(*gap))
            if i != j and long <= JOIN_MOST and abs(p[1] - q[1]) < WIDE_LEVEL and go @ gap > 0 > back @ gap \
                    and not any(_point_in_xz(t.corners, *(p + (q - p) * u)[[0, 2]]) for t in floor for u in (0.2, 0.5, 0.8)):
                pairs.append((long, k, m))
    strips, floors, used = [], [], set()
    for _, k, m in sorted(pairs):
        if k in used or m in used:
            continue
        used |= {k, m}
        phi = -(near[free[k][0]].attr & 0xFFFF) * 2 * math.pi / 65536
        d = (math.sin(phi), math.cos(phi))
        gap = (free[m][1] - free[k][1])[[0, 2]]
        a, b = (free[k], free[m]) if gap @ np.array(d) >= 0 else (free[m], free[k])
        way = (b[1] - a[1])[[0, 2]]
        way = tuple(way / np.hypot(*way))
        point = lambda v: tuple(float(c) for c in v)
        strip = _quad([point(b[1]), point(b[2]), point(a[2]), point(a[1])], way)
        if abs(_area_xz([(c[0], c[2]) for c in strip.corners])) < JOIN_LEAST:       # (two strips back to back: no gap)
            continue
        strips.append(strip)
        inner = [f[1] - (f[2] - f[1]) * (1, 0, 1) * JOIN_FLOOR / WALL_STRIP for f in (a, b)]
        floors.append(_quad([point(inner[1]), point(b[1]), point(a[1]), point(inner[0])], way))
    return strips, floors


SIDE_LEAST = 500.0                  # vr-complete (GitHub issue 11, `side_roads`): square units of the smallest side road
SIDE_LEVEL = 3.0                    # ... two surfaces with this difference of height are one ground


def side_roads(tris: np.ndarray, road: np.ndarray, floor: list[Quad16], tarmac: list[Quad16],
               walls: list[Quad16]) -> tuple[list[Quad16], list[Quad16]]:
    """vr-complete (GitHub issue 11): (the floor of the side roads as grass quads, the walls with a side road open). The ground of a
    32X course is each place where a car can drive. The scans across the lap and the forks do not reach a road that ends after some
    distance. On Highland one goes off after the start of the reverse race, up to a striped barrier, and a wall lay across its
    mouth on the drawn road: a car crashed into nothing. `tris`: the ground, `road`: True for each triangle of road. A side road
    is a group of ground triangles with no `floor`, SIDE_LEAST square units or more, all of the slow class (a group with road in
    it is another street of the course and stays closed). It gets its own ground as floor, no wall lies on it, and a wall
    stands along each edge where the ground ends."""
    from vrtools.convert.collision import _point_in_xz, tgp_height
    quads = [_quad([tuple(map(float, c)) for c in (*t, t[2])], (0.0, 1.0)) for t in tris]
    boxes, wall_boxes, own = _boxes(floor), _boxes(walls), _boxes(quads)

    def near(q: Quad16, some: list[Quad16], bounds: np.ndarray, reach: float = 0.0) -> list[int]:
        b = _boxes([q])[0]
        hit = np.flatnonzero((bounds[:, 0] <= b[1] + reach) & (bounds[:, 1] >= b[0] - reach) & (bounds[:, 2] <= b[3] + reach) & (bounds[:, 3] >= b[2] - reach))
        return [int(i) for i in hit if min(p[1] for p in some[i].corners) - SIDE_LEVEL < q.centre[1] < max(p[1] for p in some[i].corners) + SIDE_LEVEL]

    bare = np.zeros(len(quads))                                     # the part of each triangle with no floor
    for i, q in enumerate(quads):
        area = abs(_area_xz([(c[0], c[2]) for c in q.corners]))
        if area > CUT_LEAST:
            beside, _ = _split_verge(q, [floor[k] for k in near(q, floor, boxes)])
            bare[i] = sum(abs(_area_xz(part)) for part in beside) / area
    left, groups = {int(i) for i in np.flatnonzero(bare > 0.5)}, []
    while left:
        group = [left.pop()]
        for i in group:                                             # (the list grows while it is read)
            more = [k for k in near(quads[i], quads, own) if k in left and not _apart(quads[i], quads[k], -0.05)]
            left.difference_update(more)
            group += more
        area = sum(abs(_area_xz([(c[0], c[2]) for c in quads[i].corners])) for i in group)
        if area >= SIDE_LEAST and not any(road[i] for i in group):
            groups.append(group)
    added: list[Quad16] = []
    for group in groups:
        group = group + sorted({k for i in group for k in near(quads[i], quads, own) if k not in group and not road[k] and bare[k] > 0.02
                                and not _apart(quads[i], quads[k], -0.05)})
        added += cut_verges([quads[i] for i in group], tarmac)
        shut = {k for i in group for k in near(quads[i], walls, wall_boxes) if not _apart(quads[i], walls[k], 1.0)}
        rim = set(group) | {k for w in shut for k in near(walls[w], quads, own) if not _apart(walls[w], quads[k], -0.2)}
        gone = [walls[k] for k in shut]
        walls = [w for k, w in enumerate(walls) if k not in shut]
        ground_boxes = _boxes(floor + added)

        def open_ground(x: float, z: float, y: float) -> bool:
            at = np.flatnonzero((own[:, 0] <= x) & (own[:, 1] >= x) & (own[:, 2] <= z) & (own[:, 3] >= z))
            return any(abs(tgp_height(quads[k].corners, x, z) - y) < SIDE_LEVEL and _point_in_xz(quads[k].corners, x, z) for k in at)
        for i in sorted(rim):
            t = tris[i]
            for k in range(3):
                a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
                e = (b - a)[[0, 2]]
                long = float(np.hypot(*e))
                if long < 0.2:
                    continue
                n = np.array([e[1], -e[0]]) / long
                n = -n if n @ (c - a)[[0, 2]] > 0 else n            # (out of the triangle)
                out = [not open_ground(*(a + (b - a) * u)[[0, 2]] + 0.4 * n, float((a + (b - a) * u)[1])) for u in (0.1, 0.35, 0.65, 0.9)]
                if not any(out):
                    continue
                for u, v in ([(0.0, 1.0)] if all(out) else [(j / 4, (j + 1) / 4) for j in range(4) if out[j]]):
                    p, q = a + (b - a) * u, a + (b - a) * v
                    m = (p + q) / 2
                    if any(_point_in_xz(w.corners, m[0] + 0.5 * n[0], m[2] + 0.5 * n[1]) and abs(w.centre[1] - m[1]) < WIDE_LEVEL for w in walls):
                        continue                                    # (a wall stands there)
                    if i not in group and not any(_point_in_xz(w.corners, m[0] + 0.5 * n[0], m[2] + 0.5 * n[1]) for w in gone):
                        continue                                    # (an edge of the lap that had no wall before)
                    for width in (WALL_STRIP, 2.0, 1.0):            # (between two roads there is less room)
                        strip = _quad([tuple(map(float, q)), (float(q[0] + width * n[0]), float(q[1]), float(q[2] + width * n[1])),
                                       (float(p[0] + width * n[0]), float(p[1]), float(p[2] + width * n[1])), tuple(map(float, p))], tuple(e / long))
                        if all(_apart(strip, (floor + added)[j], 0.3) for j in near(strip, floor + added, ground_boxes)):
                            break
                    walls.append(strip)
    return added, walls


WALL_UNDER = 0.4                    # `close_cracks`: a wall strip comes this far in, under the edge of the floor


def close_cracks(walls: list[Quad16], wide: list[Quad16], floor: list[Quad16]) -> list[Quad16]:
    """vr-complete (GitHub issue 11): each strip of `wide` (the strips `walls` after `widen_walls`) with its inner side WALL_UNDER nearer to the road. One floor quad
    can go along some wall strips (`merge_straights`), and between its straight edge and the strips are cracks of 0.1 to 0.4
    units with no quad. The game gives a wheel in a crack the height 0. Where the tarmac and a wall have one height, the
    tarmac counts (`cell_lists`)."""
    if not walls or not floor:
        return list(wide)
    p = np.array([[(c[0], c[2]) for c in q.corners] for q in floor])
    lo, hi, y = p.min(1), p.max(1), np.array([q.centre[1] for q in floor])
    out = []
    for w, q in zip(walls, wide):
        flat = np.array(w.corners, dtype=float)[:, [0, 2]]
        near = np.flatnonzero((lo < flat.max(0) + 2.0).all(1) & (hi > flat.min(0) - 2.0).all(1) & (abs(y - w.centre[1]) < WIDE_LEVEL))
        edge = p[near]
        ends = _strip_ends(w, np.concatenate([edge.reshape(-1, 2), ((edge + np.roll(edge, 1, 1)) / 2).reshape(-1, 2)])) if len(near) else None
        if ends is not None:
            c = np.array(q.corners, dtype=float)
            for inner, outer in ends:
                go = flat[inner] - flat[outer]
                c[inner, 0], c[inner, 2] = flat[inner] + go * WALL_UNDER / math.hypot(*go)
            corners = tuple(tuple(float(v) for v in one) for one in c)
            q = replace(q, corners=corners, centre=tuple(sum(one[k] for one in corners) / 4 for k in range(3)))
        out.append(q)
    return out


WEDGE_CELL = 0.25                   # `wall_wedges`: the grid
WEDGE_LEAST, WEDGE_MOST = 0.3, 60.0 # ... square units of a hole that becomes wall
WEDGE_GRID = 256                    # ... the corners of its quad are on a grid of 1/256 unit


def wall_wedges(walls: list[Quad16], floor: list[Quad16]) -> tuple[list[Quad16], list[Quad16]]:
    """vr-complete (GitHub issue 11): (a wall over each small hole between the `floor` and the `walls`, a floor over each small hole
    in the floor). At a corner of the road, and at the tip of the island of a pit lane, two wall strips end with a wedge between
    them that no quad covers. A hole is a closed group of grid cells with no quad. Its quad is the smallest rectangle along the
    nearest strip, less the floor, at the heights around it. Where the floor ends with no wall and the hole goes on to the
    outside, the wall is WALL_STRIP deep (GitHub issue 12: beside the pit entry of Sand Park, with the Japan ROM)."""
    if not walls or not floor:
        return [], []
    quads = floor + walls
    p = np.array([[(c[0], c[2]) for c in q.corners] for q in quads])
    lo = p.reshape(-1, 2).min(0) - 2.0
    size = np.ceil((p.reshape(-1, 2).max(0) + 2.0 - lo) / WEDGE_CELL).astype(int)
    grid = np.full(size, -1, dtype=int)
    for i, q in enumerate(p):
        a, b = ((q.min(0) - lo) / WEDGE_CELL).astype(int), ((q.max(0) - lo) / WEDGE_CELL).astype(int) + 2
        x, z = np.meshgrid(*(lo[k] + (np.arange(a[k], b[k]) + 0.5) * WEDGE_CELL for k in (0, 1)), indexing="ij")
        e = np.roll(q, -1, 0) - q
        side = np.stack([e[j, 0] * (z - q[j, 1]) - e[j, 1] * (x - q[j, 0]) for j in range(4)])
        grid[a[0]:b[0], a[1]:b[1]][(side <= 1e-9).all(0) | (side >= -1e-9).all(0)] = i
    ground = (grid >= 0) & (grid < len(floor))
    beside = ground.copy()
    for _ in range(2):                                         # (two cells: a hole can touch the floor at a point only)
        one = beside.copy()
        beside[1:] |= one[:-1]; beside[:-1] |= one[1:]; beside[:, 1:] |= one[:, :-1]; beside[:, :-1] |= one[:, 1:]
    most = int(WEDGE_MOST / WEDGE_CELL ** 2)
    seen: set = set()
    middles = np.array([(w.centre[0], w.centre[2]) for w in walls])
    solid: list[Quad16] = []
    level: list[Quad16] = []
    for start in map(tuple, np.argwhere((grid < 0) & beside)):
        if start in seen:
            continue
        seen.add(start)
        cells, rim = [start], set()
        for a, b in cells:                                     # (the list grows while it is read)
            if len(cells) > most:
                break
            for t in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if not (0 <= t[0] < size[0] and 0 <= t[1] < size[1]):
                    continue
                if grid[t] >= 0:
                    rim.add(t)
                elif t not in seen:
                    seen.add(t)
                    cells.append(t)
        is_open = len(cells) > most
        if is_open:
            c = np.array(cells)
            edge = c[beside[c[:, 0], c[:, 1]]]
            away = np.array([np.hypot(*(edge - one).T).min() for one in c])
            cells = [t for t, far in zip(cells, away) if far * WEDGE_CELL <= WALL_STRIP]
        if len(cells) * WEDGE_CELL ** 2 < WEDGE_LEAST:
            continue
        at = lo + (np.array(cells) + 0.5) * WEDGE_CELL
        near = walls[int(np.hypot(*(middles - at.mean(0)).T).argmin())]
        phi = -(near.attr & 0xFFFF) * 2 * math.pi / 65536
        d = np.array([math.sin(phi), math.cos(phi)])
        r = np.array([d[1], -d[0]])
        a0, a1, b0, b1 = (at @ d).min(), (at @ d).max(), (at @ r).min(), (at @ r).max()
        places = {t: lo + (np.array(t) + 0.5) * WEDGE_CELL for t in rim}
        h = float(np.median([tgp_height(quads[grid[t]].corners, *map(float, xz)) for t, xz in places.items()]))
        # (on a grid: the last digit of a sine is not the same on Windows and Linux, and a corner on the edge of a floor quad then
        # gave two pieces more on Windows. LAN play needs the same set on both)
        corner = lambda u, v: tuple(round(float(c) * WEDGE_GRID) / WEDGE_GRID for c in (d[0] * u + r[0] * v, h, d[1] * u + r[1] * v))
        g = WEDGE_CELL
        quad = _quad([corner(a1 + g, b0 - g), corner(a1 + g, b1 + g), corner(a0 - g, b1 + g), corner(a0 - g, b0 - g)], d)
        (solid if is_open or any(grid[t] >= len(floor) for t in rim) else level).extend(cut_verges([quad], floor))
    return solid, level


def widen_walls(walls: list[Quad16], floor: list[Quad16]) -> list[Quad16]:
    """vr-complete: each wall strip of `walls` as wide as WIDE_STRIPS allows, outward from the road, where the wider strip covers
    no more of the `floor` (roads and verges at its level) and no wall of another direction. A hit starts a response of the game
    of 32 frames, and in that time the game does not test the walls (`0xfebdbe`). On Sand Park Reverse a car crossed a strip of
    WALL_STRIP units in that time and was outside the tunnel (docs/ROADMAP.md)."""
    if not walls or not floor:
        return list(walls)
    def boxes(quads):
        p = np.array([[(c[0], c[2]) for c in q.corners] for q in quads])
        return p.min(1), p.max(1), np.array([q.centre[1] for q in quads]), p
    flo, fhi, fy, fp = boxes(floor)
    wlo, whi, wy, _ = boxes(walls)
    turn = np.array([w.attr & 0xFFFF for w in walls])
    out = []
    for i, w in enumerate(walls):
        reach = max(WIDE_STRIPS) + WIDE_MARGIN
        near = np.flatnonzero((flo < whi[i] + reach).all(1) & (fhi > wlo[i] - reach).all(1) & (abs(fy - w.centre[1]) < WIDE_LEVEL))
        off = abs((turn - turn[i] + 0x8000) % 0x10000 - 0x8000)
        others = np.flatnonzero((wlo < whi[i] + reach).all(1) & (whi > wlo[i] - reach).all(1) & (abs(wy - w.centre[1]) < WIDE_LEVEL)
                                & (off > 0x2000))                    # (more than 45 degrees: the wall of another road, or its far side)
        edge = fp[near]
        ends = _strip_ends(w, np.concatenate([edge.reshape(-1, 2), ((edge + np.roll(edge, 1, 1)) / 2).reshape(-1, 2)])) if len(near) else None
        wide = w
        if ends is not None:
            solid = [floor[j] for j in near] + [walls[j] for j in others]
            (a, b), (e, f) = ends
            old = {b: w.corners[b], f: w.corners[f]}                 # (the outer side of the strip as it was)
            for width in WIDE_STRIPS:
                c = [np.array(p) for p in w.corners]
                for one, two in ends:
                    d = c[two][[0, 2]] - c[one][[0, 2]]
                    c[two][[0, 2]] = c[one][[0, 2]] + d * width / math.hypot(*d)
                inner, outer = (c[e] - c[a])[[0, 2]], (c[f] - c[b])[[0, 2]]
                if float(inner @ outer) <= 0.0:                      # (inside a bend the outer corners pass each other)
                    continue
                centre = tuple(float(sum(p[k] for p in c) / 4) for k in range(3))
                q = Quad16(tuple(tuple(float(v) for v in p) for p in c), centre, w.attr)
                added = replace(q, corners=tuple(old[{a: b, e: f}[k]] if k in (a, e) else q.corners[k] for k in range(4)))
                if all(_apart(added, s, WIDE_MARGIN) for s in solid):
                    wide = q
                    break
        out.append(wide)
    return out


def _clip_xz(poly: list, a, b, keep: float) -> list:
    """The part of the convex polygon `poly` ((x, z) points) on the side `keep` (1.0 or -1.0) of the line from `a` to `b`."""
    out = []
    side = [keep * ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) for p in poly]
    for k, p in enumerate(poly):
        q, u, v = poly[(k + 1) % len(poly)], side[k], side[(k + 1) % len(poly)]
        if u >= 0:
            out.append(p)
        if (u > 0 > v) or (u < 0 < v):
            t = u / (u - v)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def _area_xz(poly: list) -> float:
    return sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(poly, poly[1:] + poly[:1])) / 2


def _footprint(q: Quad16) -> tuple[list, float]:
    """(the part of the ground on which the game finds the quad `q`: inside each of its edges, the sign of its winding)."""
    c = [(p[0], p[2]) for p in q.corners]
    sign = 1.0 if _area_xz(c) >= 0 else -1.0
    out = c
    for a, b in zip(c, c[1:] + c[:1]):
        out = _clip_xz(out, a, b, sign)
    return out, sign


def _split_verge(v: Quad16, road: list[Quad16]) -> tuple[list, list]:
    """(the parts of the verge `v` that lie on no quad of `road`, its parts on one), as polygons of (x, z) points."""
    beside, on = [_footprint(v)[0]], []
    for t in road:
        foot, sign = _footprint(t)
        rest = []
        for part in beside:
            for a, b in zip(foot, foot[1:] + foot[:1]):         # (what is outside this edge stays, the rest goes on to the next)
                if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-9:
                    continue
                beyond = _clip_xz(part, a, b, -sign)
                if len(beyond) >= 3 and abs(_area_xz(beyond)) > CUT_LEAST:
                    rest.append(beyond)
                part = _clip_xz(part, a, b, sign)
                if len(part) < 3:
                    break
            if len(foot) >= 3 and len(part) >= 3 and abs(_area_xz(part)) > CUT_LEAST:
                on.append(part)
        beside = rest
    return beside, on


def _turned(q: Quad16, attr: int) -> Quad16:
    """The quad `q` with the direction of the attribute `attr` (as `_across`), its corners in the game's order for it."""
    phi = -(attr & 0xFFFF) * 2 * math.pi / 65536
    return replace(_quad(list(q.corners), (math.sin(phi), math.cos(phi))), attr=attr)


def _verge_quads(v: Quad16, parts: list) -> list[Quad16]:
    """The polygons `parts` of the verge `v` as quads, with its heights and its direction. A quad with no area stays out (corners
    of a part in one line): the game cannot test it, and `tgp.encode_quad` refuses it."""
    out = []
    phi = -(v.attr & 0xFFFF) * 2 * math.pi / 65536              # (the direction of the verge, as `_across`)
    for part in parts:
        at = [(x, tgp_height(v.corners, x, z), z) for x, z in part]
        for k in range(1, len(at) - 1, 2):                      # quads as a fan (a triangle: its last corner two times)
            c = [at[0], at[k], at[k + 1], at[min(k + 2, len(at) - 1)]]
            if abs(_area_xz([(x, z) for x, _, z in c])) > QUAD_LEAST:
                out.append(replace(_quad(c, (math.sin(phi), math.cos(phi))), attr=v.attr))
    return out


def _road_under(v: Quad16, road: list[Quad16], boxes: np.ndarray, margin: float = CUT_MARGIN) -> list[Quad16]:
    """The quads of `road` under the verge `v`; none when it reaches `margin` or less into each of them."""
    xs, zs = [p[0] for p in v.corners], [p[2] for p in v.corners]
    near = [road[i] for i in np.flatnonzero((boxes[:, 0] < max(xs)) & (boxes[:, 1] > min(xs)) & (boxes[:, 2] < max(zs)) & (boxes[:, 3] > min(zs)))
            if abs(road[i].centre[1] - v.centre[1]) < WIDE_LEVEL]
    return [] if all(_apart(v, t, margin) for t in near) else near


def _boxes(quads: list[Quad16]) -> np.ndarray:
    return np.array([(min(p[0] for p in q.corners), max(p[0] for p in q.corners), min(p[2] for p in q.corners),
                      max(p[2] for p in q.corners)) for q in quads]).reshape(-1, 4)


def cut_verges(verges: list[Quad16], road: list[Quad16]) -> list[Quad16]:
    """vr-complete (GitHub issue 12): the `verges` without their parts on the `road` quads. Where a fork leaves the road of the
    course, the verge of the course becomes narrower in one step, from the far side of the fork to the tip of the island. Its
    quad lay across the full width of the Sand Park shortcut at the height of the road, and a car there was on grass. Only a
    verge that reaches more than CUT_MARGIN into a road quad is cut (a verge beside its road can overlap it by less). Each
    part that stays keeps the heights and the direction of its verge."""
    boxes, out = _boxes(road), []
    for v in verges:
        near = _road_under(v, road, boxes)
        out += _verge_quads(v, _split_verge(v, near)[0]) if near else [v]
    return out


def pave_verges(verges: list[Quad16], fork: "ForkPieces") -> list[Quad16]:
    """vr-complete (GitHub issue 12): the `verges` without their parts on the drawn road near the ends of the forks
    (`ForkPieces.painted`). Those parts become tarmac of the fork, each with the road points and the direction of the
    nearest quad of the fork (the game gives its wrong-way warning by the direction of the quad under the car).
    Beside the tip of the Sand Park island the drawn road had a patch, up to 2 units wide, that no tarmac quad reached."""
    boxes, out, paved = _boxes(fork.painted), [], []
    for v in verges:
        near = _road_under(v, fork.painted, boxes, PAVE_MARGIN)
        if not near:
            out.append(v)
            continue
        beside, on = _split_verge(v, near)
        out += _verge_quads(v, beside)
        for q in _verge_quads(v, on):                           # (two verges can lie on the same patch: it gets one floor)
            under = [t for t in paved if not _apart(q, t, 0.0)]
            paved += _verge_quads(q, _split_verge(q, under)[0]) if under else [q]
    centres = np.array([t.centre for t in fork.tarmac])
    k = [int(np.argmin(((centres - np.array(q.centre)) ** 2).sum(1))) for q in paved]
    fork.tarmac = fork.tarmac + [_turned(q, fork.tarmac[i].attr) for q, i in zip(paved, k)]
    fork.credits = fork.credits + [fork.credits[i] for i in k]
    fork.reverse_credits = fork.reverse_credits + [fork.reverse_credits[i] for i in k]
    return out


def island_buildings(faces, frame: Frame, lap: np.ndarray, forks: list) -> list[Quad16]:
    """vr-complete (GitHub issue 12): the buildings on the islands between the lap and a fork, each as a block: its outline on the
    ground, BODY_ROOM units outside its drawn faces (a convex polygon in a `Quad16`, with more than 4 corners). `faces`: the
    faces of a 32X course (`whole_faces`), `lap`, `forks`: the points (x, z) of the lines.

    On Sand Park a building 13 units wide and 128 long stands between the road and the pit lane. The wall strips had their edge
    on its drawn faces, and half of a car was inside it. At its ends the strips pointed along the road: a car went 22 units in."""
    corners: list[tuple[float, float]] = []

    def corner(x: float, z: float) -> int:                      # (corners nearer than 0.3 are one corner)
        for k, (a, b) in enumerate(corners):
            if abs(a - x) < 0.3 and abs(b - z) < 0.3:
                return k
        corners.append((x, z))
        return len(corners) - 1
    edges: dict[frozenset, tuple[float, float]] = {}            # the foot of each upright face -> (its height, its level)
    ways = [np.asarray(lap)] + [np.asarray(f) for f in forks]
    for face in faces:
        q = np.asarray(frame.pts(np.asarray(face[0])), float)
        lo, high = q[:, 1].min(), float(np.ptp(q[:, 1]))
        if high < 3.0 or np.hypot(*(ways[0] - q[:, [0, 2]].mean(0)).T).min() > 3 * BUILDING_NEAR:
            continue
        foot = q[q[:, 1] < lo + 0.2][:, [0, 2]]
        if len(foot) != 2 or np.hypot(*(foot[1] - foot[0])) < 0.5:
            continue
        e = (foot[1] - foot[0]) / np.hypot(*(foot[1] - foot[0]))
        if max(abs((x - foot[0][0]) * e[1] - (z - foot[0][1]) * e[0]) for x, _, z in q) < 0.2:
            key = frozenset(corner(float(x), float(z)) for x, z in foot)
            if len(key) == 2:
                edges[key] = (max(edges.get(key, (0.0, 0.0))[0], high), float(lo))
    near: dict[int, set[int]] = defaultdict(set)
    for a, b in map(tuple, edges):
        near[a].add(b)
        near[b].add(a)
    loose = [k for k in near if len(near[k]) == 1]              # (a face that hangs on the outline is no part of it)
    while loose:
        k = loose.pop()
        for j in near.pop(k, ()):
            near[j].discard(k)
            if len(near[j]) == 1:
                loose.append(j)
    out, seen = [], set()
    for first in list(near):
        if first in seen:
            continue
        group = [first]
        seen.add(first)
        for k in group:                                         # (the list grows while it is read)
            for j in near[k] - seen:
                seen.add(j)
                group.append(j)
        mine = [v for e, v in edges.items() if e <= set(group)]
        middle = np.mean([corners[k] for k in group], axis=0)
        if len(group) < 4 or any(len(near[k]) != 2 for k in group) or max(h for h, _ in mine) < BUILDING_HEIGHT:
            continue
        away = [float(np.hypot(*(w - middle).T).min()) for w in ways]
        if away[0] > BUILDING_NEAR or min(away[1:], default=math.inf) > BUILDING_NEAR:
            continue
        y = min(level for _, level in mine)
        out.append(Quad16(tuple((x, y, z) for x, z in _grown(_hull([corners[k] for k in group]), BODY_ROOM)),
                          (float(middle[0]), y, float(middle[1])), 0))
    return out


def _hull(points: list) -> list:
    """The convex hull of (x, z) points, counterclockwise (a positive `_area_xz`)."""
    pts, out = sorted(set(points)), []
    for row in (pts, pts[::-1]):
        part: list = []
        for p in row:
            while len(part) > 1 and (part[-1][0] - part[-2][0]) * (p[1] - part[-2][1]) - (part[-1][1] - part[-2][1]) * (p[0] - part[-2][0]) <= 0:
                part.pop()
            part.append(p)
        out += part[:-1]
    return out


def _grown(poly: list, room: float) -> list:
    """The convex polygon `poly` (counterclockwise) with each side moved outward by `room`."""
    lines = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        n = math.hypot(b[0] - a[0], b[1] - a[1])
        nx, nz = (b[1] - a[1]) / n, -(b[0] - a[0]) / n
        lines.append((nx, nz, nx * a[0] + nz * a[1] + room))
    out = []
    for (a, b, c), (d, e, f) in zip(lines[-1:] + lines[:-1], lines):
        det = a * e - b * d
        out.append(((c * e - b * f) / det, (a * f - c * d) / det))
    return out


def _in_block(w: Quad16, block: Quad16) -> bool:
    """More than half of the quad `w` lies on the block."""
    foot = _footprint(w)[0]
    if len(foot) < 3 or _apart(w, block, 0.0):
        return False
    return sum(abs(_area_xz(p)) for p in _split_verge(w, [block])[1]) > abs(_area_xz(foot)) / 2


def _off_block(q: Quad16, block: Quad16) -> list[Quad16]:
    """The quad `q` without its part on the block, the largest piece first; `q` itself when less than BLOCK_LEAST of it is there."""
    if _apart(q, block, 0.0) or sum(abs(_area_xz(p)) for p in _split_verge(q, [block])[1]) < BLOCK_LEAST:
        return [q]
    foot, sign = _footprint(block)
    part, pieces = _footprint(q)[0], []
    while len(part) >= 3:                                       # (the side with the most of the quad beyond it cuts first)
        beyond = [(_clip_xz(part, a, b, -sign), a, b) for a, b in zip(foot, foot[1:] + foot[:1])]
        most, a, b = max(beyond, key=lambda c: abs(_area_xz(c[0])) if len(c[0]) >= 3 else 0.0)
        if len(most) < 3 or abs(_area_xz(most)) <= CUT_LEAST:
            break
        pieces.append(most)
        part = _clip_xz(part, a, b, sign)
    return sorted(_verge_quads(q, pieces), key=lambda p: -abs(_area_xz(_footprint(p)[0])))


def _clear_block(tarmac: list[Quad16], fork: "ForkPieces", block: Quad16) -> list[Quad16]:
    """The `tarmac` of the lap without its parts on the block, and the same for the tarmac of the forks (in place). The road points
    of the lap follow the order of its quads, so the largest piece of a quad of the lap stays in its place. Its other pieces go
    to the tarmac of the forks, each with the road points of its own quad of the lap (`road.segment_credits`). (Before, they had
    those of the nearest quad of a fork. In the USA ROM a piece on the left lane of Sand Park is 41 units long. A car on it had a
    road point 3 behind its line, its target stayed behind it, and it turned around there: GitHub issue 12, 0.11.3.)"""
    from vrtools.convert.reverse import reverse_segments
    from vrtools.convert.road import segment_credits
    lap, loose = [], []
    for k, q in enumerate(tarmac):
        first, *rest = _off_block(q, block) or [q]
        lap.append(first)
        loose += [(p, k) for p in rest]
    pieces = [(p, one, two) for q, one, two in zip(fork.tarmac, fork.credits, fork.reverse_credits) for p in _off_block(q, block)]
    if loose:
        one, two = segment_credits(fork.points, tarmac), reverse_segments(fork.points, tarmac)
        pieces += [(p, one[k].road_point, two[k].road_point) for p, k in loose]
    fork.tarmac, fork.credits, fork.reverse_credits = ([p[k] for p in pieces] for k in range(3))
    return lap


def block_walls(block: Quad16) -> list[Quad16]:
    """The walls that fill a block: for each side, the part of the block that is nearest to that side, with the direction of the
    side. A car that meets a side at a small angle slides along it. At a larger angle it crashes (0xfec152), as at an end."""
    poly, y = [(p[0], p[2]) for p in block.corners], block.corners[0][1]
    sides = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        n = math.hypot(b[0] - a[0], b[1] - a[1])
        sides.append((-(b[1] - a[1]) / n, (b[0] - a[0]) / n, a, b))
    out = []
    for i, (nx, nz, a, b) in enumerate(sides):
        part = list(poly[i:] + poly[:i])                        # (it starts with the side itself)
        for j, (mx, mz, c, _) in enumerate(sides):
            if j == i:
                continue
            # nearer to side i than to side j: (n - m) . p <= n . a - m . c
            ux, uz, w = nx - mx, nz - mz, nx * a[0] + nz * a[1] - mx * c[0] - mz * c[1]
            nearer = []
            for p, q in zip(part, part[1:] + part[:1]):
                u, v = w - ux * p[0] - uz * p[1], w - ux * q[0] - uz * q[1]
                if u >= -1e-9:
                    nearer.append(p)
                if (u > 1e-9 and v < -1e-9) or (u < -1e-9 and v > 1e-9):
                    t = u / (u - v)
                    nearer.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
            part = nearer
        k = min(range(len(part)), key=lambda k: math.hypot(part[k][0] - a[0], part[k][1] - a[1]))
        part = part[k:] + part[:k]
        for k in range(1, len(part) - 1, 2):                    # (a fan: the first quad has the whole side)
            c = [part[0], part[k], part[k + 1], part[min(k + 2, len(part) - 1)]]
            if abs(_area_xz(c)) > CUT_LEAST:
                out.append(_quad([(x, y, z) for x, z in c], (b[0] - a[0], b[1] - a[1])))
    return out


def keep_off(secs: list[Section], blocks: list[Quad16]) -> None:
    """Each section whose road or ground reaches onto a block ends at the block, with a wall there."""
    for sec in secs:
        rx, rz = sec.dirn[1], -sec.dirn[0]
        for block in blocks:
            if math.hypot(block.centre[0] - sec.centre[0], block.centre[2] - sec.centre[1]) > 200.0 or abs(block.centre[1] - sec.height) > WIDE_LEVEL:
                continue
            at = []
            c = [((p[0] - sec.centre[0]) * rx + (p[2] - sec.centre[1]) * rz,
                  (p[0] - sec.centre[0]) * sec.dirn[0] + (p[2] - sec.centre[1]) * sec.dirn[1]) for p in block.corners]
            for (u, v), (w, z) in zip(c, c[1:] + c[:1]):
                if (v > 0) != (z > 0):
                    at.append(u + v / (v - z) * (w - u))
            if len(at) < 2:
                continue
            if 0 < min(at) < sec.ground_right:
                t = min(at)
                y = sec.at(min(t, sec.right))[1]
                sec.right, sec.h_right, sec.kerb_right = min(sec.right, t), y, min(sec.kerb_right, t)
                sec.ground_right, sec.h_ground_right, sec.wall_right = t, y, t
            elif sec.ground_left < max(at) < 0:
                t = max(at)
                y = sec.at(max(t, sec.left))[1]
                sec.left, sec.h_left, sec.kerb_left = max(sec.left, t), y, max(sec.kerb_left, t)
                sec.ground_left, sec.h_ground_left, sec.wall_left = t, y, -t


def collision(secs: list[Section], extra_tarmac: list[Quad16] = (), pair: int | None = None,
              clear_lane: bool = False, fork: "ForkPieces | None" = None) -> tuple[Collision, dict[int, int]]:
    """The course's collision: per section pair a tarmac quad (the band out to the PS2's kerb strips: a kerb is driven as the
    road, and separate kerb quads made Mountain's collision 41 % larger than its slot holds), a verge each side out to the
    drawn ground or the wall
    (at the tarmac edge's height, as the Saturn path's verges), a wall strip where walls stand on both sections; straights merged
    (`merge_straights`); tarmac first, then verges, then walls; the cell lists with the tarmac last in each (`cell_lists`).
    Where both sections of a pair have a wall standing in the road (`Section.divider`: Beltway's pylons after the start), the
    band is two tarmac quads, one each side of a wall quad over the divider's footprint (the TGP gives tarmac the exact ties,
    so a wall over whole tarmac would never be read). Where the divider begins or ends between two sections (`divider_end`) the
    pair is cut there too: the divided part as above, the rest one band. Such a slice is not merged, and its other pieces follow
    its first in the tarmac list in lap order (credited their own road points, as the Saturn path's side strips).
    vr-complete (report 12): with `clear_lane`, no verge or wall lies over a piece of `extra_tarmac` (the pit lane of a custom
    track). Where the pit wall starts, the road's verge and wall run from the outer edge of the mouth to the pit wall, across
    the lane: measured on the sample, the car hit that wall and the pit stop did not start.
    vr-complete (report 24): `fork` adds the road of the forks of a custom track (`fork_pieces`): its tarmac after the lap's
    own tarmac and before the pit lane, its verges and its walls after the lap's.
    vr-complete: the wall strips are wider where there is room (`widen_walls`)."""
    slices, walls = [], []
    seconds: dict[int, list[Quad16]] = {}           # slice -> its other tarmac pieces, in lap order

    def divided(a: Section, b: Section, d) -> list[Quad16]:
        (al, ar), (bl, br) = a.divider, b.divider
        walls.append(_quad([b.at(bl), b.at(br), a.at(ar), a.at(al)], d))
        return [_quad([b.at(b.kerb_left, b.h_left), b.at(bl), a.at(al), a.at(a.kerb_left, a.h_left)], d),
                _quad([b.at(br), b.at(b.kerb_right, b.h_right), a.at(a.kerb_right, a.h_right), a.at(ar)], d)]

    def band(a: Section, b: Section, d) -> Quad16:
        return _quad([b.at(b.kerb_left, b.h_left), b.at(b.kerb_right, b.h_right), a.at(a.kerb_right, a.h_right),
                      a.at(a.kerb_left, a.h_left)], d)

    n = len(secs)
    for k in range(n):
        a, b = secs[k], secs[(k + 1) % n]
        d = (b.centre[0] - a.centre[0], b.centre[1] - a.centre[1])
        if a.divider is not None and b.divider is not None:
            tar, *rest = divided(a, b, d)
            seconds[k] = rest
        elif (a.divider is None) != (b.divider is None) and a.divider_end is not None and 0.0 < a.divider_end < 1.0:
            e = _between(a, b, a.divider_end, a.divider or b.divider)
            if a.divider is not None:             # the divider ends at e: divided from a to e, one band from e to b
                pieces = divided(a, e, d) + [band(e, b, d)]
            else:                                 # it begins at e
                pieces = [band(a, e, d)] + divided(e, b, d)
            tar, *rest = pieces
            seconds[k] = rest
        else:
            tar = _quad([b.at(b.kerb_left, b.h_left), b.at(b.kerb_right, b.h_right), a.at(a.kerb_right, a.h_right),
                         a.at(a.kerb_left, a.h_left)], d)                # the band out to the kerbs' outer ends
        slices.append((tar, _sides(a, b, d, walls, close=fork is not None and fork.clear)))
    tarmac, verges, merged = merge_straights(slices, keep=set(seconds))
    if clear_lane and extra_tarmac:
        verges = [v for v in verges if all(_apart(v, t, LANE_CLEAR_MARGIN) for t in extra_tarmac)]
        walls = [w for w in walls if all(_apart(w, t, LANE_CLEAR_MARGIN) for t in extra_tarmac)]
    for k, rest in seconds.items():                 # a divided slice's other pieces right after its first (an unmerged single)
        i = next(i for i, t in enumerate(tarmac) if t is slices[k][0])
        tarmac[i + 1:i + 1] = rest
    extra = list(extra_tarmac)
    if pair is not None:                      # the pit entry quad twice in a row: the game's PIT WORK check reads the entry quad
        extra.insert(pair + 1, extra[pair])   # OR THE NEXT in the list (collision.pit_entry_quad's pair, Phase 22j)
    if fork is not None:
        # (GitHub issue 8, report 5: a wall strip of the lap across the road, with its middle on the road of a fork, stands
        # across the mouth of that fork. On Sand Park one ran from the edge of the start straight to the island of the pit lane.)
        from vrtools.convert.collision import _point_in_xz
        walls = [w for w in walls if not (_across(w) and any(_point_in_xz(t.corners, w.centre[0], w.centre[2]) for t in fork.tarmac))]
        own = fork.verges
        if fork.clear:                        # (GitHub issue 12: a verge of the lap lay across the mouth of the Sand Park shortcut)
            verges, own = cut_verges(verges, fork.tarmac), cut_verges(own, tarmac)
        road, verges, walls = tarmac + fork.tarmac, verges + own, walls + fork.walls
        if fork.clear:                        # (GitHub issue 11: a gap in the walls where a fork joins, and the floor before it)
            strips, floors = join_walls(walls, road + verges + extra, fork.lines)
            walls, verges = walls + strips, verges + cut_verges(floors, road + extra)
            if fork.ground is not None:       # (the side roads that end after some distance)
                slow, walls = side_roads(*fork.ground, road + verges + extra, road + extra, walls)
                verges = verges + slow
        holes = fork_floor(road + verges + extra, walls, fork.lines)
        verges = verges + (cut_verges(holes, road) if fork.clear else holes)
        if fork.clear and fork.painted:
            verges = pave_verges(verges, fork)                  # (it adds to the tarmac of the fork)
        for block in fork.buildings:
            verges = [q for v in verges for q in _off_block(v, block)]
            tarmac = _clear_block(tarmac, fork, block)
        tarmac = tarmac + fork.tarmac
    tarmac = tarmac + extra                   # after the lap's own tarmac (the segment array credits them to the nearest points)
    blocks = fork.buildings if fork is not None else []         # (GitHub issue 12: the walls of a building, in place of the strips there.
    walls = [w for w in walls if not any(_in_block(w, b) for b in blocks)]      # They go before the widening: a wide one came out on the road)
    wide = widen_walls(walls, tarmac + verges)
    if fork is not None and fork.clear:
        wide = _no_noise(close_cracks(walls, wide, tarmac + verges))
        solid, level = wall_wedges(wide, tarmac + verges)
        wide, verges = wide + solid, verges + level
    walls = wide + [w for b in blocks for w in block_walls(b)]
    quads = tarmac + verges + walls
    surface = bytes([SURFACE_TARMAC] * len(tarmac) + [SURFACE_GRASS] * len(verges) + [SURFACE_WALL] * len(walls))
    lists, cells = cell_lists(quads, last=set(range(len(tarmac))))
    return Collision(lists, quads, surface, merged=merged), cells


def height_fn(secs: list[Section]):
    """A HeightFn: the height of the section nearest (x, z) (for the spawn list's furniture)."""
    c = np.array([s.centre for s in secs])
    h = np.array([s.height for s in secs])
    return lambda x, z: float(h[int(np.argmin((c[:, 0] - x) ** 2 + (c[:, 1] - z) ** 2))])


def attitude(lap: Lap, secs: list[Section], pts, spacing: float = ROAD_SPACING) -> list[tuple[int, int]]:
    """(roll, pitch) per centreline point in 1/65536 turn, the game's signs (road.ROLL_SIGN / PITCH_SIGN): the pitch from the
    sections' heights along the lap, the roll from the tarmac's edge heights across, both averaged over three points, clamped."""
    arc = np.array(lap.arc + [lap.length])
    hs = np.array([s.height for s in secs] + [secs[0].height])
    cs = np.array(lap.centres)
    n = len(pts)
    raw = []
    for k, (x, z) in enumerate(pts):
        a = k * spacing
        rise = np.interp((a + spacing) % lap.length, arc, hs) - np.interp((a - spacing) % lap.length, arc, hs)
        pitch = PITCH_SIGN * int(round(math.atan2(rise, 2 * spacing) / (2 * math.pi) * 65536))
        s = secs[int(np.argmin((cs[:, 0] - x) ** 2 + (cs[:, 1] - z) ** 2))]
        w = (s.right - s.left) or 1.0
        roll = ROLL_SIGN * int(round(math.atan((s.h_right - s.h_left) / w) / (2 * math.pi) * 65536))
        raw.append((roll, max(-PITCH_CLAMP, min(PITCH_CLAMP, pitch))))
    out = []
    for k in range(n):
        r = round((raw[k - 1][0] + raw[k][0] + raw[(k + 1) % n][0]) / 3)
        out.append((max(-ROLL_CLAMP, min(ROLL_CLAMP, r)), raw[k][1]))
    return out


AI_MARGIN = 4.0                     # units the outermost AI line keeps inside the tarmac band's edge (§9: on Mountain's pass the
AI_REACH = 8.0                      # lines at +-8 ran on the band's edge and a car pinned itself on a wall strip for 60 s)
AI_SCALE_MIN = 0.3
WALL_CLEAR = 3.0                    # a wall within this of the outermost plain line pulls that side's lines in (AI_MARGIN from it)
AI_SMOOTH = 3                       # centreline points each side over which the narrowest scale holds
AI_TAPER = 0.1                      # `taper`: the most that a scale changes from one centreline point to the next


def lane_scales(secs: list[Section], pts, side: int = 1, walls: Walls | None = None, taper: bool = False) -> list[tuple]:
    """Per centreline point, (left, right) scales of the AI lines' offsets (`road.road_tables`' `lanes`): the band's half width on
    that side (out to the kerbs) less AI_MARGIN, over the lines' reach, at most 1, at least AI_SCALE_MIN, the narrowest within
    AI_SMOOTH points either side (no line steps sideways at a pinch). Where a divider stands in the road (`Section.divider`),
    every line keeps to ONE carriageway, `side` (+1 right, -1 left: the PS2's racing line's): (scale, scale, shift) putting the
    lines' reach inside that carriageway AI_MARGIN from the divider and from the edge, reached over DIVIDER_RAMP points before and
    left over as many after (`divider_lanes`). With `walls`, a wall standing at the road's height inside the band or at its edge
    (a post on the kerb: Beltway's at road points 104-107, 134, 214, 233, 240, 263, 313) bounds that side like the kerb, AI_MARGIN
    from it, measured across the line at each point and halfway to the next (`_wall_reach`). With `taper` (vr-complete, a 32X
    course) a scale changes by at most AI_TAPER from one point to the next: a wide stretch of about 2 * AI_SMOOTH + 1 points left
    one point wide by the smoothing moved the lines 6 units out and back at one point (Highland, point 176)."""
    cs = np.array([s.centre for s in secs])
    raw, reaches, at = [], [], []
    n = len(pts)
    for k, (x, z) in enumerate(pts):
        s = secs[int(np.argmin((cs[:, 0] - x) ** 2 + (cs[:, 1] - z) ** 2))]
        at.append(s)
        reaches.append([abs(s.kerb_left), abs(s.kerb_right)])
        raw.append([min(1.0, max(AI_SCALE_MIN, (e - AI_MARGIN) / AI_REACH)) for e in reaches[-1]])
    def smooth(r):
        out = [tuple(min(r[(k + j) % n][i] for j in range(-AI_SMOOTH, AI_SMOOTH + 1)) for i in (0, 1)) for k in range(n)]
        if not taper:
            return out
        reach = int(math.ceil(1.0 / AI_TAPER))
        return [tuple(min(out[(k + j) % n][i] + AI_TAPER * abs(j) for j in range(-reach, reach + 1)) for i in (0, 1)) for k in range(n)]
    lanes = smooth(raw)
    if walls is not None:                                # a wall the lines would pass within WALL_CLEAR of bounds that side
        for k in range(n):
            near = [any(walls.near(_lateral(pts, k, sg * AI_REACH * lanes[k][i], u), WALL_CLEAR, at[k].height) for u in (0.0, 0.5))
                    for i, sg in ((0, -1.0), (1, 1.0))]
            if any(near):
                w = _wall_reach(walls, pts, k, at[k], reaches[k])
                for i in (0, 1):
                    if near[i] and w[i] < reaches[k][i]:
                        reaches[k][i] = w[i]
                        raw[k][i] = min(raw[k][i], max(AI_SCALE_MIN, (w[i] - AI_MARGIN) / AI_REACH))
        lanes = smooth(raw)
    return divider_lanes(secs, pts, lanes, side, reaches)


def _lateral(pts, k: int, off: float, u: float = 0.0):
    """The point `off` units to the right of centreline point k (or of the point `u` of the way to the next)."""
    n = len(pts)
    a, b = pts[k], pts[(k + 1) % n]
    d = (b[0] - a[0], b[1] - a[1])
    dn = math.hypot(*d) or 1.0
    return (a[0] + u * d[0] + off * d[1] / dn, a[1] + u * d[1] - off * d[0] / dn)


def _wall_reach(walls: Walls, pts, k: int, s: Section, reach) -> list[float]:
    """(left, right): the nearest wall crossing each side of centreline point k (and of the point halfway to the next), within the
    band out to its kerbs plus a unit; a crossing more than INNER_MARGIN inside the kerb is a divider's, not an edge, and is
    left out."""
    n = len(pts)
    out = [math.inf, math.inf]
    for u in (0.0, 0.5):
        a, b = pts[k], pts[(k + 1) % n]
        p = (a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1]))
        d = (b[0] - a[0], b[1] - a[1])
        dn = math.hypot(*d) or 1.0
        r = (d[1] / dn, -d[0] / dn)
        for i, sg in ((0, -1.0), (1, 1.0)):
            for t in walls.crossings(p, (sg * r[0], sg * r[1]), reach[i] + 1.0, s.height):
                if t < reach[i] - INNER_MARGIN:          # tarmac beyond it: a divider (`_walls_across`), not this side's edge
                    continue
                out[i] = min(out[i], t)
                break
    return out


DIVIDER_RAMP = 10                   # centreline points over which the AI lines move onto (and back off) one carriageway
DIVIDER_GUARD = 6                   # points before and after a divider where they are already there (an opponent steers at its
                                    # cursor + 2 and closes on its line over about ten points: with 2 and 7 the cars from the far
                                    # side reached the divider still on their way across)
DIVIDER_CLEAR = 8.0                 # the lines' reach keeps this far from the divider's face: AI_MARGIN and 4 more, the opponents'
                                    # drift off their lines (cursor + 2) at the bend before Beltway's pylons, measured headless
DIVIDER_JOIN = 2 * DIVIDER_RAMP     # dividers this few points apart are passed as one (Beltway's two rows of pylons)


def _divider_at(secs: list[Section], cs, x: float, z: float):
    """The divider (lateral offsets from that section's centre, its kerbs) under centreline point (x, z), or None."""
    n = len(secs)
    i = int(np.argmin((cs[:, 0] - x) ** 2 + (cs[:, 1] - z) ** 2))
    a = secs[i]
    t = (x - a.centre[0]) * a.dirn[0] + (z - a.centre[1]) * a.dirn[1]
    j = i if t >= 0 else (i - 1) % n                     # the pair (j, j + 1) the point lies in
    a, b = secs[j], secs[(j + 1) % n]
    length = math.dist(a.centre, b.centre) or 1.0
    f = min(1.0, max(0.0, ((x - a.centre[0]) * (b.centre[0] - a.centre[0]) + (z - a.centre[1]) * (b.centre[1] - a.centre[1])) / length ** 2))
    if a.divider is not None and b.divider is not None:
        d = a.divider
    elif a.divider is not None and a.divider_end is not None and f <= a.divider_end:
        d = a.divider
    elif b.divider is not None and a.divider_end is not None and f >= a.divider_end:
        d = b.divider
    else:
        return None
    near = a if f < 0.5 else b
    return d, near.kerb_left, near.kerb_right


def divider_lanes(secs: list[Section], pts, lanes: list[tuple], side: int = 1, reaches=None) -> list[tuple]:
    """`lanes` with the stretches beside a divider replaced: every line on the `side` carriageway (see `lane_scales`); `reaches`:
    per point the (left, right) distance to the kerb or a wall, which bounds the carriageway over the run and its ramps."""
    n = len(pts)
    cs = np.array([s.centre for s in secs])
    at = [_divider_at(secs, cs, x, z) for x, z in pts]
    idx = [k for k in range(n) if at[k] is not None]
    if not idx:
        return lanes
    runs = [[idx[0], idx[0]]]
    for k in idx[1:]:
        if k - runs[-1][1] <= DIVIDER_JOIN:
            runs[-1][1] = k
        else:
            runs.append([k, k])
    out = list(lanes)
    i_side = 1 if side > 0 else 0
    # a point's outer bound on that side: the kerb or a wall there, the narrowest within AI_SMOOTH points
    outer = (lambda k: min(reaches[(k + j) % n][i_side] for j in range(-AI_SMOOTH, AI_SMOOTH + 1))) if reaches else (lambda k: math.inf)

    def edges(lane):                                      # the lines' reach (left edge, right edge) under a lanes entry
        sh = lane[2] if len(lane) > 2 else 0.0
        return (sh - AI_REACH * lane[0], sh + AI_REACH * lane[1])

    def entry(lo_e, hi_e):                                # the lanes entry putting the lines' reach on (lo_e, hi_e)
        if hi_e - lo_e < 1.0:                             # a carriageway too narrow for the margins: its middle
            m = (lo_e + hi_e) / 2
            lo_e, hi_e = m - 0.5, m + 0.5
        h = (hi_e - lo_e) / 2
        return (h / AI_REACH, h / AI_REACH, (lo_e + hi_e) / 2)

    for k0, k1 in runs:
        divided = [j for j in range(k0, k1 + 1) if at[j] is not None]
        span = range(k0 - DIVIDER_GUARD - DIVIDER_RAMP, k1 + DIVIDER_GUARD + DIVIDER_RAMP + 1)
        for k in span:
            (lo, hi), kl, kr = at[min(divided, key=lambda j: abs(j - k))]
            if side > 0:                                  # the carriageway: DIVIDER_CLEAR from the face, AI_MARGIN from the edge
                band = (hi + DIVIDER_CLEAR, min(kr, outer(k)) - AI_MARGIN)
            else:
                band = (max(kl, -outer(k)) + AI_MARGIN, lo - DIVIDER_CLEAR)
            r = max(k0 - DIVIDER_GUARD - k, k - k1 - DIVIDER_GUARD, 0)   # points into the ramp (0: beside it or in the guard)
            if r == 0:
                out[k % n] = entry(*band)
                continue
            w = 1.0 - r / (DIVIDER_RAMP + 1)              # smoothstep from the plain lanes to the carriageway and back
            w = w * w * (3 - 2 * w)
            b = edges(lanes[k % n])
            lo_e, hi_e = b[0] + w * (band[0] - b[0]), b[1] + w * (band[1] - b[1])
            if side > 0:                                  # never past this point's own edge on the way
                hi_e = min(hi_e, max(b[1], min(kr, outer(k)) - AI_MARGIN))
            else:
                lo_e = max(lo_e, min(b[0], max(kl, -outer(k)) + AI_MARGIN))
            out[k % n] = entry(lo_e, hi_e)
    return out


# ---- the pit lane ------------------------------------------------------------------------------------------------

PIT_SPACING = 8.0
PIT_JOIN = 8.0                      # the lane ends where its path comes within this of the centreline (it has rejoined the road)
PIT_ENTRY_SEPARATE = 12.0           # the entry quad: the first lane section whose tarmac does not touch the race band's
PIT_BOX_MIN_RUN = 40.0              # the game's pit autopilot drives straight from the entry quad to the box (collision.pit_box)


@dataclass
class PitLane:
    line: list[tuple[float, float]]           # the lane's polyline, mouth to exit
    quads: list[Quad16]                       # its tarmac, mouth to exit
    entry: int                                # index in `quads` of the entry quad
    box: tuple[float, float, float, int]      # where the pit sequence parks the car: x, y, z, heading (1/65536 turn)


def pit_lane(course: Ps2Course, frame: Frame, ground: Ground, secs: list[Section], pts) -> PitLane | None:
    """The PS2's pit lane in the arcade's terms (the Saturn path's `place.PitLane` and `collision.pit_lane_polygons` / `pit_box`):
    the path `PIT01` from its start to where it rejoins the road, its tarmac band scanned across it every PIT_SPACING units; the
    entry quad the first section clear of the race band; the box at `PIT00`'s farthest point from the road (the PS2's stop: on
    Island the kind-0xa box zone), its heading the lane's beside it (1/65536 turn; h gives the direction (-sin h, cos h)). None for a course without the two paths."""
    if "PIT01" not in course.paths or "PIT00" not in course.paths:
        return None
    path = frame.pts(course.paths["PIT01"])[:, [0, 2]]
    c = np.array(pts)
    dist = np.array([np.sqrt(((c - q) ** 2).sum(1)).min() for q in path])
    end = next((i for i in range(1, len(path)) if dist[i] < PIT_JOIN), len(path) - 1)
    line = resample_open(path[:end + 1], PIT_SPACING)
    href = float(np.median([s.height for s in secs[:5] + secs[-5:]]))
    if getattr(course, "plain_pit", False):                 # vr-complete (report 12): a lane that is not beside the start: the
        cs = np.array([s.centre for s in secs])             # height of the road beside its first point
        href = float(secs[int(np.argmin(((cs - line[0]) ** 2).sum(1)))].height)
    lane_secs = []
    for p, d in zip(line, tangents_open(line)):
        sec = scan(ground, None, p, d, href)
        if sec is not None:
            href = sec.height
            lane_secs.append(sec)
    if len(lane_secs) < 4:
        return None
    quads = []
    for a, b in zip(lane_secs, lane_secs[1:]):
        dd = (b.centre[0] - a.centre[0], b.centre[1] - a.centre[1])
        quads.append(_quad([b.at(b.kerb_left, b.h_left), b.at(b.kerb_right, b.h_right), a.at(a.kerb_right, a.h_right),
                            a.at(a.kerb_left, a.h_left)], dd))
    clear = [min(np.sqrt(((c - np.array(q.centre)[[0, 2]]) ** 2).sum(1))) for q in quads]
    half = [math.dist(q.corners[0], q.corners[1]) / 2 for q in quads]
    entry = next((i for i in range(len(quads)) if clear[i] - half[i] > PIT_ENTRY_SEPARATE), None)
    if entry is None:
        return None
    stop = frame.pts(course.paths["PIT00"])[:, [0, 2]]
    sd = [np.sqrt(((c - q) ** 2).sum(1)).min() for q in stop]
    j = int(np.argmax(sd))
    bx, bz = (float(v) for v in stop[j])
    ex, ez = quads[entry].centre[0], quads[entry].centre[2]
    if math.dist((ex, ez), (bx, bz)) < PIT_BOX_MIN_RUN:
        raise ConvertError(f"{course.name}: the pit box lies {math.dist((ex, ez), (bx, bz)):.0f} units from the entry quad")
    k = int(np.argmin(((line - np.array([bx, bz])) ** 2).sum(1)))      # the lane's direction beside the box (PIT00 turns back to
    a_, b_ = line[max(0, k - 1)], line[min(len(line) - 1, k + 1)]        # the road after it)
    heading = round(-math.atan2(b_[0] - a_[0], b_[1] - a_[1]) * 65536 / (2 * math.pi)) % 65536
    _, y = ground.probe(bx, bz, href, max_dy=10.0)
    return PitLane([tuple(map(float, p)) for p in line], quads, entry, (bx, float(y if y is not None else href), bz, int(heading)))


def open_to_road(secs: list[Section], near: list | None = None) -> None:
    """vr-complete (report 24): on a course with a fork, the drawn ground beside a band can end at another road (the road of
    the course, or of a fork) and not at a wall. A wall farther than that end is not the edge of this ground: `collision`
    put its wall strip at the end of the verge, over the other road. So such a wall is not a wall of the section. A ground
    end at the cap (MAX_GROUND) keeps its wall, as on each course.
    `near` (a 32X course, his report of 2026-12-08): only the sections within FORK_OPEN_NEAR of a point of one of these lines
    (x, z), the lines of the forks. Elsewhere a ground end can be the end of the scan (SCAN_REACH from the racing line, not
    from the band's middle): at Highland's top U-turn the wall went away there, and a car could leave the collision.
    GitHub issue 8, report 5: there, a ground end at the end of the scan (SCAN_REACH) keeps its wall. The pit lane of Sand
    Park starts beside the start line, and the start straight with the mouth of the lane is more than 45 units wide: the
    right side of the road had no wall over 40 units. A side is also near when the end of its ground is within
    FORK_OPEN_NEAR of such a point (the lane runs 43 units from the racing line)."""
    pts = None
    if near is not None:
        pts = np.concatenate([np.asarray(f, float) for f in near]) if len(near) else np.zeros((0, 2))

    def is_near(x: float, z: float) -> bool:
        return pts is None or (len(pts) > 0 and float(np.min(np.hypot(pts[:, 0] - x, pts[:, 1] - z))) <= FORK_OPEN_NEAR)

    def opens(ground: float) -> bool:               # (`near` given: not at the end of the scan, and near a fork's line)
        return pts is None or (abs(ground) < SCAN_REACH - 0.5 and (is_near(sec.centre[0], sec.centre[1]) or is_near(*sec.at(ground)[::2])))
    for sec in secs:
        if sec.wall_left is not None and sec.wall_left > -sec.ground_left + 1.0 and -sec.ground_left < -sec.left + MAX_GROUND - 0.5 \
                and opens(sec.ground_left):
            sec.wall_left = None
        if sec.wall_right is not None and sec.wall_right > sec.ground_right + 1.0 and sec.ground_right < sec.right + MAX_GROUND - 0.5 \
                and opens(sec.ground_right):
            sec.wall_right = None


NOISE_GRID = 2 ** 30                # `_no_noise`


@dataclass
class ForkPieces:
    """vr-complete (report 24): the road of the forks of a custom track in the arcade's terms (`fork_pieces`)."""
    lines: list[list[tuple[float, float]]]    # the line of each fork, split to join
    tarmac: list[Quad16]                      # the tarmac quads of all forks, fork after fork, each from its split to its join
    verges: list[Quad16]
    walls: list[Quad16]
    credits: list[int]                        # for each quad of `tarmac`: the road point of the lap (`road.segment_credits`)
    reverse_credits: list[int]                # ... and of the reverse race
    clear: bool = False                       # no verge lies across the road at the ends of the forks (`cut_verges`: a 32X course)
    painted: list[Quad16] = field(default_factory=list)     # the drawn road near the ends of the forks (`pave_verges`)
    buildings: list[Quad16] = field(default_factory=list)   # the blocks of the buildings on the islands (`island_buildings`)
    ground: tuple[np.ndarray, np.ndarray] | None = None     # the ground of a 32X course: its triangles, True for road (`side_roads`)
    points: list = field(default_factory=list)              # the road points of the lap, x and z (`_clear_block`)


def fork_pieces(course: Ps2Course, frame: Frame, ground: Ground, walls: Walls, secs: list[Section], pts) -> ForkPieces | None:
    """vr-complete (report 24): the road of each fork of a custom track (the paths FORK1, FORK2, ... of `coursekit.make_course`).
    Along the line of a fork, every FORK_SPACING units, the band of road across it (`scan` on `ground`, a view whose road is
    the road of the course and of the forks): where the fork leaves the road, this band is the road and the mouth of the fork
    together. A section is kept when its band reaches the line of the fork (FORK_ON); the tarmac quads, the verges and the
    walls between two kept sections are as the lap's (`collision`). Each quad is credited the road point of the lap that is
    as far along the lap's part from the split to the join as the quad's front is along the fork (the split and the join:
    the points of `pts` nearest the two ends of the fork). So a car on a fork goes on along the lap, and its checkpoints and
    its laps count as on the road of the course. None when the course has no fork."""
    names = sorted((k for k in course.paths if k.startswith("FORK")), key=lambda k: int(k[4:]))
    if not names:
        return None
    c = np.array(pts)
    n = len(c)
    cs = np.array([s.centre for s in secs])
    out = ForkPieces([], [], [], [], [], [], clear=ground.follows)
    for name in names:
        line = resample_open(frame.pts(course.paths[name])[:, [0, 2]], FORK_SPACING)
        a = int(np.argmin(((c - line[0]) ** 2).sum(1)))
        b = int(np.argmin(((c - line[-1]) ** 2).sum(1)))
        span = (b - a) % n
        arc = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
        href = float(secs[int(np.argmin(((cs - line[0]) ** 2).sum(1)))].height)
        kept = []                                       # (its arc along the fork, the section, its point) of each section, None: not kept
        for p, d, s in zip(line, tangents_open(line), arc):
            sec = scan(ground, walls, p, d, href)
            if sec is not None:
                href = sec.height
                r = (d[1], -d[0])
                at = (p[0] - sec.centre[0]) * r[0] + (p[1] - sec.centre[1]) * r[1]
                if not sec.left - FORK_ON <= at <= sec.right + FORK_ON:
                    sec = None
            kept.append((s, sec, p) if sec is not None else None)
        kept = _fork_bands(kept)
        open_to_road([k[1] for k in kept if k is not None])
        for one, two in zip(kept, kept[1:]):
            if one is None or two is None:
                continue
            (s0, sa, pa), (s1, sb, pb) = one, two
            # (GitHub issue 8, report 4: the direction of the fork's line, not of the band centres. At the mouth of a fork the
            # band centres moved along the road of the course, and a quad of Highland pointed 148 degrees off the road)
            d = (pb[0] - pa[0], pb[1] - pa[1])
            out.tarmac.append(_quad([sb.at(sb.kerb_left, sb.h_left), sb.at(sb.kerb_right, sb.h_right), sa.at(sa.kerb_right, sa.h_right),
                                     sa.at(sa.kerb_left, sa.h_left)], d))
            out.verges += [v for v in _sides(sa, sb, d, out.walls, close=out.clear) if v is not None]
            front, rear = math.floor(s1 / arc[-1] * span), math.ceil(s0 / arc[-1] * span)
            out.credits.append((a + min(span, front)) % n)
            out.reverse_credits.append((n - (a + min(span, rear)) % n) % n)
        out.lines.append([tuple(map(float, p)) for p in line])
    if out.clear:
        out.lines = [[tuple(round(v * NOISE_GRID) / NOISE_GRID for v in p) for p in line] for line in out.lines]
        out.tarmac, out.verges, out.walls = (_no_noise(some) for some in (out.tarmac, out.verges, out.walls))
        out.ground = (ground.tris, np.isin(ground.kinds, ROAD_KINDS + (FORK_KIND,)))
        ends = np.array([e for line in out.lines for e in (line[0], line[-1])])
        mid = ground.tris.mean(1)[:, [0, 2]]
        near = np.hypot(*(mid[:, None] - ends[None]).transpose(2, 0, 1)).min(1) < HOLE_REACH
        out.painted = [_quad([tuple(map(float, c)) for c in (*t, t[2])], (0.0, 1.0))
                       for t in ground.tris[near & np.isin(ground.kinds, ROAD_KINDS + (FORK_KIND,))]]
    return out


def _no_noise(quads: list[Quad16]) -> list[Quad16]:
    """vr-complete (release 0.11.4): `quads` with each corner on a grid of 1/2**30 unit. The last digits of `np.interp`, `np.hypot` and
    a sine are not the same on Windows and on Linux. A corner on the edge of another quad was then on the one side of it on
    Windows and on the other side on Linux, and the two builders gave different sets. LAN play needs the same set."""
    out = []
    for q in quads:
        corners = tuple(tuple(round(float(v) * NOISE_GRID) / NOISE_GRID for v in c) for c in q.corners)
        out.append(replace(q, corners=corners, centre=tuple(sum(c[k] for c in corners) / 4 for k in range(3))))
    return out


def _fork_bands(kept: list) -> list:
    """vr-complete (GitHub issue 8, report 4): the bands of a fork (`fork_pieces`) with each band wider than FORK_WIDE times the
    middle width of the fork's bands clipped to that middle width about the line of the fork. Where a fork leaves the road of
    the course, the scan across the fork's line runs along that road: on Highland a band was 80 units long, and its quad lay
    across the road of the course (the wrong-way warning of the game in reverse)."""
    widths = [k[1].right - k[1].left for k in kept if k is not None]
    if not widths:
        return kept
    half = float(np.median(widths)) / 2
    out = []
    for k in kept:
        if k is None or k[1].right - k[1].left <= 2 * half * FORK_WIDE:
            out.append(k)
            continue
        s, sec, p = k
        r = (sec.dirn[1], -sec.dirn[0])
        at = (p[0] - sec.centre[0]) * r[0] + (p[1] - sec.centre[1]) * r[1]
        left, right = max(sec.left, at - half), min(sec.right, at + half)
        h_left, h_right = sec.at(left)[1], sec.at(right)[1]
        # (report 5: a side that the clip does not cut keeps its kerb, its ground and its wall. At the mouth of the Sand Park
        # pit lane the outer side of the first bands had no wall, and the floor of the fork ended there with no wall.)
        cut_left, cut_right = left > sec.left + 1e-6, right < sec.right - 1e-6
        out.append((s, replace(sec, left=left, right=right, h_left=h_left, h_right=h_right,
                               kerb_left=left if cut_left else sec.kerb_left, kerb_right=right if cut_right else sec.kerb_right,
                               ground_left=left if cut_left else sec.ground_left, ground_right=right if cut_right else sec.ground_right,
                               wall_left=None if cut_left else sec.wall_left, wall_right=None if cut_right else sec.wall_right,
                               divider=None, divider_end=None), p))
    return out


def fork_floor(quads: list[Quad16], walls: list[Quad16], lines: list) -> list[Quad16]:
    """vr-complete (GitHub issue 10): a grass quad over each hole in the floor at the two ends of a fork. Where a fork joins the
    road of the course, the band of the course becomes wider in one step, and its oblique edge, the last band of the fork and
    their verges can leave a part of the ground with no quad. On Sand Park a hole of 5 by 3 units was at the tip of the island
    where the shortcut joins: a car on it had no floor, and the game turned it around and put it on the other road.
    `quads`: the floor (tarmac and verges), `walls`: the wall strips, `lines`: the lines of the forks. A grid of HOLE_CELL
    units within HOLE_REACH of each end shows the cells with no quad. A hole is a closed group of them with no wall beside it
    (a crack along a wall is no hole: a car hits the wall there). Its quad is the smallest rectangle over it, along the
    fork, on the plane through the heights around it."""
    out: list[Quad16] = []
    n = int(2 * HOLE_REACH / HOLE_CELL)
    for line in lines:
        for end, before in ((line[0], line[1]), (line[-1], line[-2])):
            ox, oz = end[0] - HOLE_REACH, end[1] - HOLE_REACH
            gx, gz = np.meshgrid(ox + (np.arange(n) + 0.5) * HOLE_CELL, oz + (np.arange(n) + 0.5) * HOLE_CELL)

            def covered(some) -> np.ndarray:
                grid = np.full((n, n), -1, dtype=int)
                for i, q in enumerate(some):
                    c = q.corners
                    xs, zs = [p[0] for p in c], [p[2] for p in c]
                    i0, i1 = max(0, int((min(xs) - ox) / HOLE_CELL) - 1), min(n, int((max(xs) - ox) / HOLE_CELL) + 2)
                    k0, k1 = max(0, int((min(zs) - oz) / HOLE_CELL) - 1), min(n, int((max(zs) - oz) / HOLE_CELL) + 2)
                    if i0 >= i1 or k0 >= k1:
                        continue
                    x, z = gx[k0:k1, i0:i1], gz[k0:k1, i0:i1]
                    side = [(c[(j + 1) % 4][0] - c[j][0]) * (z - c[j][2]) - (c[(j + 1) % 4][2] - c[j][2]) * (x - c[j][0]) for j in range(4)]
                    inside = np.logical_or(np.all([s <= 1e-9 for s in side], axis=0), np.all([s >= -1e-9 for s in side], axis=0))
                    grid[k0:k1, i0:i1][inside] = i
                return grid
            floor, wall = covered(quads + out), covered(walls) >= 0
            empty = (floor < 0) & ~wall
            seen = np.zeros((n, n), dtype=bool)
            for k, i in zip(*np.nonzero(empty)):
                if seen[k, i]:
                    continue
                seen[k, i] = True
                cells, rim, is_open = [(k, i)], set(), False
                for a, b in cells:                             # (the list grows while it is read)
                    for u, v in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                        if not (0 <= u < n and 0 <= v < n) or wall[u, v]:
                            is_open = True                     # not closed, or a crack along a wall
                        elif not empty[u, v]:
                            rim.add((u, v))
                        elif not seen[u, v]:
                            seen[u, v] = True
                            cells.append((u, v))
                if is_open or len(cells) * HOLE_CELL ** 2 < HOLE_MIN:
                    continue
                d = np.array([end[0] - before[0], end[1] - before[1]], float)
                d = d / np.hypot(*d) * (1.0 if end is line[-1] else -1.0)
                r = np.array([d[1], -d[0]])
                p = np.array([(gx[c], gz[c]) for c in cells])
                along, across = p @ d, p @ r
                a0, a1, b0, b1 = along.min() - 2 * HOLE_CELL, along.max() + 2 * HOLE_CELL, across.min() - 2 * HOLE_CELL, across.max() + 2 * HOLE_CELL
                edge = [(gx[c], gz[c], tgp_height((quads + out)[floor[c]].corners, gx[c], gz[c])) for c in sorted(rim)]
                m = np.array([(x - p[0][0], z - p[0][1], 1.0) for x, z, _ in edge])
                plane = np.linalg.lstsq(m, np.array([h for _, _, h in edge]), rcond=None)[0]

                def corner(a: float, b: float) -> tuple[float, float, float]:
                    x, z = d * a + r * b
                    return (float(x), float((x - p[0][0]) * plane[0] + (z - p[0][1]) * plane[1] + plane[2]), float(z))
                out.append(_quad([corner(a1, b0), corner(a1, b1), corner(a0, b1), corner(a0, b0)], d))
    return out


def resample_open(p: np.ndarray, step: float) -> np.ndarray:
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    t = np.arange(0.0, s[-1] + 1e-9, step)
    return np.stack([np.interp(t, s, p[:, j]) for j in range(p.shape[1])], 1)


def tangents_open(p: np.ndarray) -> np.ndarray:
    d = np.empty_like(p)
    d[1:-1] = p[2:] - p[:-2]
    d[0], d[-1] = p[1] - p[0], p[-1] - p[-2]
    return d / np.linalg.norm(d, axis=1, keepdims=True)


# ---- scenery -----------------------------------------------------------------------------------------------------

def _convex(q, nrm) -> bool:
    s = [float(np.cross(q[(k + 1) % 4] - q[k], q[(k + 2) % 4] - q[(k + 1) % 4]) @ nrm) for k in range(4)]
    return all(v > 1e-6 for v in s) or all(v < -1e-6 for v in s)


def pair_triangles(tris: np.ndarray, rgb: np.ndarray, colour_tol: int = 6, cos_tol: float = 0.995) -> tuple[list[WorldQuad], int]:
    """Triangles as WorldQuads, two triangles sharing their LONGEST edges merged into one quad when they are one colour (within
    `colour_tol`), coplanar (normals within `cos_tol`) and convex together (greedy, largest first); an unpaired triangle keeps
    its third corner repeated, the Saturn path's convention. Returns (quads, pairs made)."""
    key = lambda p: (round(float(p[0]), 3), round(float(p[1]), 3), round(float(p[2]), 3))
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    nrm = nrm / np.where(ln > 0, ln, 1.0)[:, None]
    edges = defaultdict(list)
    for i in range(len(tris)):
        for e in ((0, 1), (1, 2), (2, 0)):
            a, b = key(tris[i, e[0]]), key(tris[i, e[1]])
            edges[(min(a, b), max(a, b))].append((i, e))
    el = np.stack([np.linalg.norm(tris[:, 1] - tris[:, 0], axis=1), np.linalg.norm(tris[:, 2] - tris[:, 1], axis=1),
                   np.linalg.norm(tris[:, 0] - tris[:, 2], axis=1)], 1)
    longest = [((0, 1), (1, 2), (2, 0))[k] for k in np.argmax(el, 1)]    # each triangle's longest edge
    used = np.zeros(len(tris), bool)
    out, pairs = [], 0
    for i in np.argsort(-ln, kind="stable"):
        if used[i]:
            continue
        used[i] = True
        best = None
        if ln[i] > 0:
            for e in ((0, 1), (1, 2), (2, 0)):
                if e != longest[i]:                    # only along the diagonal: a pair across two rectangles (a road dash and
                    continue                           # the next) made a long parallelogram the road's faces overdrew (§10)
                a, b = key(tris[i, e[0]]), key(tris[i, e[1]])
                for j, ej in edges[(min(a, b), max(a, b))]:
                    if used[j] or ln[j] == 0 or ej != longest[j] or np.abs(rgb[i].astype(int) - rgb[j].astype(int)).max() > colour_tol \
                            or abs(float(nrm[i] @ nrm[j])) < cos_tol:
                        continue
                    q = [tris[i, 3 - e[0] - e[1]], tris[i, e[0]], tris[j, 3 - ej[0] - ej[1]], tris[i, e[1]]]
                    if _convex(q, nrm[i]):
                        best = (j, q)
                        break
                if best:
                    break
        colour = tuple(int(v) for v in rgb[i])
        if best:
            used[best[0]] = True
            pairs += 1
            out.append(WorldQuad(tuple(tuple(float(v) for v in p) for p in best[1]), colour))
        else:
            t = [tuple(float(v) for v in p) for p in tris[i]]
            out.append(WorldQuad((t[0], t[1], t[2], t[2]), colour))
    return out, pairs


FLAT_NY = 0.7                       # a face this level (|ny| of its unit normal) is ground: lit as the originals' ground


def orient(quads: list[WorldQuad], road, keep_one_sided: bool = False) -> tuple[list[WorldQuad], int]:
    """Each face wound so that the lighting normal its corners give (`geometry._normal`, Newell) points the way the arcade's own
    faces' do: away from the side that is seen. The originals' ground normals point down (Big Forest: 20 362 of 20 362), as the
    Saturn path's ground does (1 272 of 1 272 level faces on Pacific Coast). The PS2 frame is a point reflection of the arcade's,
    so its windings come out the other way (82 % of Island's level faces pointed up and were lit as facing away: the road and the
    ground near black). Level faces (|ny| > FLAT_NY) point down; the others point away from the nearest point of `road` (the
    centreline, x z), the side a driver sees being the road's. With `keep_one_sided`, a one-sided face keeps its winding: it
    gives the side the face is seen from (report 26). Returns (faces, faces turned)."""
    from vrtools.convert.geometry import _normal
    pts = np.asarray(road, float)
    out, turned = [], 0
    for q in quads:
        if keep_one_sided and q.one_sided:
            out.append(q)
            continue
        n = _normal(q.p)
        if abs(n[1]) > FLAT_NY:
            flip = n[1] > 0
        else:
            cx, cz = sum(p[0] for p in q.p) / 4, sum(p[2] for p in q.p) / 4
            k = int(np.argmin((pts[:, 0] - cx) ** 2 + (pts[:, 1] - cz) ** 2))
            flip = n[0] * (cx - pts[k, 0]) + n[2] * (cz - pts[k, 1]) < 0
        if flip:
            a, b, c, d = q.p
            q = replace(q, p=(a, d, c, b))
            turned += 1
        out.append(q)
    return out, turned


NEAR_PROPS = 40.0                   # the one-player set's trees and props this near the road replace the split-screen set's (§8)


def _faces(meshes, frame: Frame, atlas, atlases: dict | None = None) -> tuple[list[WorldQuad], int, int]:
    atlases = atlases or {}
    if not meshes:
        return [], 0, 0
    tris = np.concatenate([frame.pts(m.triangles) for m in meshes])
    rgb = np.concatenate([swatch_colours(m, atlases.get(m.texture_name.split(".")[0].lower(), atlas), shade=False)   # each list's
                          for m in meshes])        # own atlas (Beltway's cous00b); unshaded: the arcade lights each face itself
    quads, pairs = pair_triangles(tris, rgb)                                         # (the PS2's vertex grey is its baked light)
    return quads, len(tris), pairs


def _whole_faces(faces: list, frame: Frame) -> list[WorldQuad]:
    """The faces (corners (3 or 4, 3) in the PS2 frame's sense, colour, sort rule, seen from one side only) as WorldQuads. A
    triangle keeps its last corner repeated, as in `pair_triangles`."""
    out = []
    for corners, rgb, sort, one_sided in faces:
        p = [tuple(float(v) for v in c) for c in frame.pts(corners)]
        out.append(WorldQuad(tuple(p + p[-1:] * (4 - len(p))), tuple(int(v) for v in rgb), one_sided=one_sided, sort=sort))
    return out


def _road_distance(quads: list[WorldQuad], road) -> np.ndarray:
    pts = np.asarray(road, float)
    cen = np.array([[sum(p[0] for p in q.p) / 4, sum(p[2] for p in q.p) / 4] for q in quads]).reshape(-1, 2)
    out = np.empty(len(cen))
    for i in range(0, len(cen), 1024):
        out[i:i + 1024] = np.sqrt(((cen[i:i + 1024, None] - pts[None]) ** 2).sum(2)).min(1)
    return out


FILL_BUCKET = 32.0                  # units: the plan grid `uncovered` buckets the coarse faces by


def uncovered(fine: list[WorldQuad], coarse: list[WorldQuad]) -> list[WorldQuad]:
    """The faces of `fine` whose centre no face of `coarse` covers in plan: ground the split-screen mesh never had (far hills
    behind a ridge, which showed sky through it once the one-player mesh drew the ridge nearer)."""
    buckets: dict = {}
    for q in coarse:
        xs, zs = [p[0] for p in q.p], [p[2] for p in q.p]
        for bx in range(int(min(xs) // FILL_BUCKET), int(max(xs) // FILL_BUCKET) + 1):
            for bz in range(int(min(zs) // FILL_BUCKET), int(max(zs) // FILL_BUCKET) + 1):
                buckets.setdefault((bx, bz), []).append(q)
    out = []
    for q in fine:
        x, z = sum(p[0] for p in q.p) / 4, sum(p[2] for p in q.p) / 4
        cands = buckets.get((int(x // FILL_BUCKET), int(z // FILL_BUCKET)), [])
        if not any(_height_in(np.array(c.p, float), x, z) is not None for c in cands):
            out.append(q)
    return out


def _corner_distance(quads: list[WorldQuad], road) -> np.ndarray:
    """(n, 4): each corner's distance from the road (the nearest of `road`'s points), in plan."""
    pts = np.asarray(road, float)
    cor = np.array([[(p[0], p[2]) for p in q.p] for q in quads]).reshape(-1, 2)
    out = np.empty(len(cor))
    for i in range(0, len(cor), 4096):
        out[i:i + 4096] = np.sqrt(((cor[i:i + 4096, None] - pts[None]) ** 2).sum(2)).min(1)
    return out.reshape(-1, 4)


WATER_BELOW_ROAD = 0.6              # the sea lifted to this far under the lowest road point (§8)


def is_water(q: WorldQuad) -> bool:
    """The PS2's sea faces: level and blue (Island's three sea swatches have blue 189-202, red 62-80)."""
    r, g, b = q.rgb
    return b > r + 60 and b > 150 and max(p[1] for p in q.p) - min(p[1] for p in q.p) < 0.5


def lift_water(quads: list[WorldQuad], road_floor: float) -> tuple[list[WorldQuad], float | None]:
    """The sea plane raised to WATER_BELOW_ROAD under `road_floor` (the lowest road point) when it lies lower. Island's sea is one
    plane at y 27.9 running under the whole course, 1.8 units under its lowest road: from the road, the 2-4-unit coastal berms
    hid it everywhere (the PS2 shows it with its sky dome's sea band). Raised, it meets the low shores. Returns (faces, the
    sea's former height or None)."""
    water = [q for q in quads if is_water(q)]
    if not water:
        return quads, None
    level = float(np.median([q.p[0][1] for q in water]))
    target = road_floor - WATER_BELOW_ROAD
    if level >= target:
        return quads, level
    return [replace(q, p=tuple((p[0], target, p[2]) for p in q.p)) if is_water(q) else q
            for q in quads], level


UPRIGHT_KEEP = 60.0                 # upright faces this near the road are never thinned: signs, posts, rails, trees, fronts (§10)


def picture_faces(course: Ps2Course, frame: Frame) -> list[WorldQuad]:
    """The faces the select picture is drawn from (`preview.course_picture`'s `faces`): the split-screen scenery, its props and the
    tunnels' meshes whole, coloured as `scenery`'s, neither thinned nor cut nor the sea lifted (seen from above, the thinned
    set lost Beltway's city blocks and Island's sea beyond 40 units of the road)."""
    return _faces(course.split_sections + course.split_props + course.tunnels, frame, course.atlases["cous00"], course.atlases)[0]


def thin_roadside(quads: list[WorldQuad], thin: float, road, far_cut: float | None = None,
                  upright_keep: float = UPRIGHT_KEEP) -> tuple[list[WorldQuad], int]:
    """The thinning that keeps the roadside: level faces under `thin` xz area farther than 40 units from the road go (as
    `geometry.thin_quads`), upright faces within UPRIGHT_KEEP of the road always stay, and with `far_cut` every face farther
    than that from the road goes. `thin_quads` judged uprights by their xz area too, which they hardly have: it removed
    Island's signs beyond 40 units; Beltway's true-area rule at its slot's room removed its roadside decor (§10). Returns
    (kept, dropped)."""
    from vrtools.convert.geometry import _normal
    if not quads:
        return quads, 0
    p = np.array([q.p for q in quads], float)
    x, z = p[:, :, 0], p[:, :, 2]
    xz = 0.5 * np.abs(np.sum(x * np.roll(z, -1, axis=1) - np.roll(x, -1, axis=1) * z, axis=1))
    level = np.array([abs(_normal(q.p)[1]) > FLAT_NY for q in quads])
    d = _road_distance(quads, road)
    drop = level & (xz < thin) & (d > 40.0)
    if far_cut is not None:
        drop |= d > far_cut
    drop &= ~(~level & (d < upright_keep))
    return [q for q, k in zip(quads, drop) if not k], int(drop.sum())


BANNER_GATE_REACH = 10              # road points: a checkpoint banner this near a gate stands at it


def place_banners(banners: list[list[WorldQuad]], pts, heights, gates: list[int]) -> tuple[list[list[WorldQuad]], list]:
    """The checkpoint banners at their gates. Island's and Mountain's st01 / st02 sit in world coordinates across their gates;
    Beltway's two both sit at the start line (road point 406 of 407), where the PS2 places them from its gates at run time.
    A banner whose nearest road point is farther than BANNER_GATE_REACH from every checkpoint gate (the gates but the start's)
    is moved to the k-th checkpoint gate (st01 the first, st02 the second): turned about y by the road's change of heading
    and carried with the road's height, its offset from the road kept. Returns (banners, [(from point, to point) or None])."""
    c = np.asarray(pts, float)
    n = len(c)
    h = np.asarray(heights, float)
    cps = [g for g in gates if min(g, n - g) > BANNER_GATE_REACH]
    out, moves = [], []
    for k, faces in enumerate(banners):
        if not faces or k >= len(cps):
            out.append(faces); moves.append(None)
            continue
        cen = np.array([p for q in faces for p in q.p]).mean(0)
        src = int(np.argmin(((c - cen[[0, 2]]) ** 2).sum(1)))
        if any(min(abs(src - g), n - abs(src - g)) <= BANNER_GATE_REACH for g in cps):
            out.append(faces); moves.append(None)
            continue
        dst = cps[k]
        heading = lambda i: math.atan2(*(c[(i + 1) % n] - c[i])[::-1])
        a = heading(dst) - heading(src)
        ca, sa = math.cos(a), math.sin(a)

        def move(p):
            dx, dz = p[0] - c[src][0], p[2] - c[src][1]
            return (c[dst][0] + ca * dx - sa * dz, p[1] - h[src] + h[dst], c[dst][1] + sa * dx + ca * dz)
        out.append([replace(q, p=tuple(move(p) for p in q.p)) for q in faces])
        moves.append((src, dst))
    return out, moves


def merge_scenery(quads: list[WorldQuad], keep_last: int = 0, windows: bool = False) -> tuple[list[WorldQuad], int]:
    """`merge_coplanar` on every face but the last `keep_last` (the checkpoint banners and the start flags, which `scenery` puts
    last): a banner's "C.P" letters lie on its white panel, and folding them into the panel's colour erased them."""
    if keep_last <= 0:
        return merge_coplanar(quads, windows=windows)
    merged, n = merge_coplanar(quads[:-keep_last], windows=windows)
    return merged + quads[-keep_last:], n


def scenery(course: Ps2Course, frame: Frame, keep_near, thin: float = THIN, road_floor: float | None = None,
            far_cut: float | None = None, upright_keep: float = UPRIGHT_KEEP, near_detail: float | None = None,
            gates: list[int] | None = None, heights=None) -> tuple[list[WorldQuad], dict]:
    """The scenery as WorldQuads: the split-screen set, coloured from the course atlas's swatches (not times the vertex grey: the
    arcade lights the faces; the swatches already sit in the arcade's tones per surface, docs/spike/2026-11-phase90-ps2-disc-recon.md
    §8), triangle pairs merged; the one-player set's trees and props within NEAR_PROPS of `keep_near` (the centreline) replace the
    split-screen set's there. The roadside thinning (`thin_roadside`: level faces under `thin` xz area farther than 40 units
    from the road go, uprights within `upright_keep` stay, every face beyond `far_cut` goes), and every face is wound for the
    arcade's lighting (`orient`). With `near_detail`, the one-player set's ground and terrain (about three times finer) replace
    the split-screen set's within that distance of the road (§12). The banners and flags are added after the thinning: never
    thinned, never merged (`merge_scenery`'s keep_last), at their gates with `gates` and `heights`."""
    atlas = course.atlases["cous00"]
    whole = getattr(course, "whole_faces", None)
    if whole is None:
        quads, n, pairs = _faces(course.split_sections, frame, atlas, course.atlases)
    else:                                            # vr-complete (GitHub issue 8): the faces of a 32X course, each with its sort rule
        quads, n, pairs = _whole_faces(whole, frame), len(whole), 0
    if near_detail is not None and whole is None:    # (a 32X course has one level of detail: these faces have no sort rule)
        fine, nf, pf = _faces(course.sections, frame, atlas, course.atlases)
        # the join closed on the coarse side: a split-screen face goes only when all its corners lie within the radius, a
        # one-player face comes when any corner does, so the two overlap along the join instead of leaving a ring of sky
        # between them (judged by the centres, a coarse face straddling the radius went and nothing covered its outer part)
        fd = _corner_distance(fine, keep_near)
        far_fill = uncovered([q for q, d in zip(fine, fd) if d.min() >= near_detail], quads)
        quads = [q for q, d in zip(quads, _corner_distance(quads, keep_near)) if d.max() >= near_detail] + \
                [q for q, d in zip(fine, fd) if d.min() < near_detail] + far_fill
        n, pairs = n + nf, pairs + pf
    props, n2, p2 = _faces(course.split_props + course.tunnels, frame, atlas, course.atlases)   # §13.4: the tunnels' meshes
                                                                 # (the hill over Island's tunnels) are one set for both modes
    if course.props:
        near, n3, p3 = _faces(course.props, frame, atlas, course.atlases)
        props = [q for q, d in zip(props, _road_distance(props, keep_near)) if d >= NEAR_PROPS] + \
                [q for q, d in zip(near, _road_distance(near, keep_near)) if d < NEAR_PROPS]
        n2, p2 = n2 + n3, p2 + p3
    quads, n, pairs = quads + props, n + n2, pairs + p2
    # A custom track (report 26): each face is seen from its front only. The encoder draws a one-sided face from the side its
    # corners go clockwise around (measured on Monaco: with the winding of the model, the road and the tunnel walls were not
    # drawn and the land was drawn from below). So the corners go the other way here.
    # vr-complete (GitHub issue 8, report 6): a face of a 32X course is seen from one side or from both, as its header says.
    sided = getattr(course, "one_sided_scenery", False)
    if sided:
        quads = [replace(q, p=(q.p[0], q.p[3], q.p[2], q.p[1]), one_sided=whole is None or q.one_sided) for q in quads]
    # vr-complete (GitHub issue 8, report 5): a 32X course (`flat_scenery`) is drawn in its palette colours, as the 32X draws
    # it: the arcade's light made its buildings half as bright. And it keeps its small faces: the thinning measures from the
    # racing line only, and it dropped the hatched line of Sand Park beside the pit lane and pieces of its far roads.
    if getattr(course, "flat_scenery", False):
        quads, thin = [replace(q, unlit=True) for q in quads], 0.0
    if not quads:
        raise ConvertError(f"{course.name}: no scenery meshes")
    kept, dropped = thin_roadside(quads, thin, keep_near, far_cut, upright_keep)
    banners = [_faces([m], frame, atlas, course.atlases) for m in course.banners]          # the checkpoint banners and the start
    moves = None                                                                           # flags: never thinned (§10), never merged
    if gates is not None and heights is not None:                                          # (`merge_scenery`), at their gates (§12.6)
        placed, moves = place_banners([b[0] for b in banners], keep_near, heights, gates)
        banners = [(q, b[1], b[2]) for q, b in zip(placed, banners)]
    flags = _faces(course.flags, frame, atlas, course.atlases)
    extra = [q for b in banners for q in b[0]] + flags[0]
    n4, p4 = sum(b[1] for b in banners) + flags[1], sum(b[2] for b in banners) + flags[2]
    kept, n, pairs = kept + extra, n + n4, pairs + p4
    kept, turned = orient(kept, keep_near, keep_one_sided=sided)
    sea = None
    if road_floor is not None:
        kept, sea = lift_water(kept, road_floor)
    return kept, {"triangles": n, "pairs": pairs, "faces": len(quads), "thinned": dropped, "turned": turned, "sea_level": sea,
                  "banner_faces": len(extra), "banner_sizes": [len(b[0]) for b in banners], "banner_moves": moves}


MERGE_COLOUR_TOL = 12               # channel difference under which two faces count as one colour when merging (§11)
MERGE_PLANE_TOL = 0.05              # units a merged polygon's corners may leave its plane


def _poly_key(p) -> tuple:
    return (round(float(p[0]), 2), round(float(p[1]), 2), round(float(p[2]), 2))


def _clean_poly(poly: list) -> list:
    """Repeated corners and corners on a straight line between their neighbours removed."""
    out = []
    for v in poly:
        if not out or _poly_key(v) != _poly_key(out[-1]):
            out.append(v)
    if len(out) > 1 and _poly_key(out[0]) == _poly_key(out[-1]):
        out.pop()
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i in range(len(out)):
            a, b, c = np.array(out[i - 1]), np.array(out[i]), np.array(out[(i + 1) % len(out)])
            if np.linalg.norm(np.cross(b - a, c - b)) < 1e-4 * max(1.0, np.linalg.norm(c - a) ** 2):
                out.pop(i)
                changed = True
                break
    return out


def _poly_area(poly: list) -> float:
    """A planar polygon's area (3-D: half the norm of the summed cross products)."""
    p = np.array(poly, float)
    return 0.5 * float(np.linalg.norm(sum(np.cross(p[i], p[(i + 1) % len(p)]) for i in range(len(p)))))


def _convex_poly(poly: list, n) -> bool:
    k = len(poly)
    s = [float(np.cross(np.subtract(poly[(i + 1) % k], poly[i]), np.subtract(poly[(i + 2) % k], poly[(i + 1) % k])) @ n) for i in range(k)]
    return all(v > -1e-6 for v in s) or all(v < 1e-6 for v in s)


def merge_coplanar(quads: list[WorldQuad], upright_only: bool = True, windows: bool = False,
                   colour_tol: int = MERGE_COLOUR_TOL) -> tuple[list[WorldQuad], int]:
    """A building's faces merged: faces in one plane and of one colour (within `colour_tol` a channel) that share a whole edge
    are joined while their union is a convex polygon of at most four corners, repeatedly, so a wall of window bands and
    strips becomes few quads. An unlit face (a 32X course) stays as it is: its sort rule needs it whole. With `windows`,
    every face in a plane takes the plane's main colour (by area) first: the windows and bands drawn over a wall go into the
    wall. `upright_only`: level faces (the road, its markings, the ground)
    are left as they are. Returns (faces, merges made)."""
    from vrtools.convert.geometry import _normal
    groups: dict = {}
    keep = []
    for q in quads:
        n = np.array(_normal(q.p))
        if q.one_sided or q.unlit or q.palette is not None or (upright_only and abs(n[1]) > FLAT_NY):
            keep.append(q)
            continue
        if n[np.argmax(np.abs(n))] < 0:
            n = -n
        d = float(n @ np.array(q.p[0]))
        key = (tuple(np.round(n, 2)), round(d, 1))
        groups.setdefault(key, []).append(q)
    merges = 0
    out = list(keep)
    for (nk, _), faces in groups.items():
        n = np.array(nk, float)
        if windows:
            area: dict = {}
            for q in faces:
                p = np.array(q.p, float)
                area[q.rgb] = area.get(q.rgb, 0.0) + 0.5 * float(np.linalg.norm(np.cross(p[2] - p[0], p[3] - p[1])))
            main = max(area, key=area.get)
            faces = [replace(q, rgb=main) for q in faces]
        polys = [[_clean_poly(list(q.p)), q.rgb] for q in faces]
        alive = [len(p[0]) >= 3 for p in polys]
        changed = True
        while changed:
            changed = False
            edges: dict = {}
            for i, (poly, _) in enumerate(polys):
                if not alive[i]:
                    continue
                for k in range(len(poly)):
                    a, b = _poly_key(poly[k]), _poly_key(poly[(k + 1) % len(poly)])
                    edges.setdefault((min(a, b), max(a, b)), []).append((i, k))
            touched = set()
            for (_, _), users in edges.items():
                if len(users) != 2:
                    continue
                (i, ki), (j, kj) = users
                if not (alive[i] and alive[j]) or i == j or i in touched or j in touched:
                    continue
                ci, cj = polys[i][1], polys[j][1]
                if max(abs(a - b) for a, b in zip(ci, cj)) > colour_tol:
                    continue
                A, B = polys[i][0], polys[j][0]
                ka, kb = _poly_key(A[ki]), _poly_key(A[(ki + 1) % len(A)])
                # A walked from the shared edge's end round to its start, then B's other corners in its own order
                ra = A[(ki + 1) % len(A):] + A[:(ki + 1) % len(A)]     # from the edge's end (kb) round to its start (ka)
                bk = [_poly_key(v) for v in B]
                if ka not in bk or kb not in bk:
                    continue
                ia, ib, m = bk.index(ka), bk.index(kb), len(B)
                step = 1 if (ia + 1) % m != ib else -1                  # walk B from ka away from kb, round to kb
                walk, t = [], (ia + step) % m
                while t != ib:
                    walk.append(B[t])
                    t = (t + step) % m
                union = ra + walk
                union = _clean_poly(union)
                if not (3 <= len(union) <= 4) or not _convex_poly(union, n):
                    continue
                d0 = float(n @ np.array(union[0]))
                if any(abs(float(n @ np.array(v)) - d0) > MERGE_PLANE_TOL for v in union):
                    continue
                if abs(_poly_area(union) - _poly_area(A) - _poly_area(B)) > 0.01 * (_poly_area(A) + _poly_area(B)) + 1e-6:
                    continue                            # §13.4: the union must cover exactly the two faces (else a hill shows sky)
                polys[i] = [union, ci]
                alive[j] = False
                touched.update((i, j))
                merges += 1
                changed = True
        for (poly, rgb), ok in zip(polys, alive):
            if ok:
                pts = [tuple(float(v) for v in x) for x in poly]
                out.append(WorldQuad(tuple(pts + [pts[-1]] * (4 - len(pts))), rgb))
    return out, merges


# ---- far silhouettes ---------------------------------------------------------------------------------------------

CELL_ORDER_5 = [(dx, dz) for dx in range(-2, 3) for dz in range(-2, 3)]
VIEW_HALF_ANGLE = math.radians(45)  # Phase 28's visible-cell model (out/p28/cellmodel.py): 5 x 5 cells, kept where the square
VIEW_BACK = 10.0                    # meets a +-45 deg wedge from 10 units behind the car (Jaccard 0.84 against the logged lists)
FAR_AREA = 150.0                    # faces of at least this true area are far silhouettes when out of the drawn cells
FAR_MAX = 700.0                     # ... and within this of the camera, ahead
FAR_VOTES = 3                       # road points that must ask for a copy in the same nearer cell


def _cell(x: float, z: float) -> int:
    return (int((x + 1024) // 128) & 15) + 16 * (int((z + 1024) // 128) & 15)


def visible_cells(x: float, z: float, hx: float, hz: float, order=CELL_ORDER_5) -> list[int]:
    """The cells the game draws from a car at (x, z) heading (hx, hz) (Phase 28's model of 0xff7beb..0xff7e1e)."""
    cx, cz = x - VIEW_BACK * hx, z - VIEW_BACK * hz
    c = _cell(cx, cz)
    xc, zc = c & 15, c >> 4
    out = []
    for dx, dz in order:
        X, Z = xc + dx, zc + dz
        if not (0 <= X < 16 and 0 <= Z < 16):
            continue
        x0, z0 = X * 128 - 1024, Z * 128 - 1024
        hit = False
        for u in (0.0, 0.25, 0.5, 0.75, 1.0):
            for v in (0.0, 0.25, 0.5, 0.75, 1.0):
                px, pz = x0 + 128 * u - cx, z0 + 128 * v - cz
                d = math.hypot(px, pz)
                if d < 1e-6 or (px * hx + pz * hz) / d >= math.cos(VIEW_HALF_ANGLE):
                    hit = True
                    break
            if hit:
                break
        if hit:
            out.append(Z * 16 + X)
    return out


def far_copies(quads: list[WorldQuad], pts, area_min: float = FAR_AREA, far_max: float = FAR_MAX,
               votes: int = FAR_VOTES, max_copies: int = 1) -> dict[int, list[WorldQuad]]:
    """Far silhouettes brought in (Phase 31's idea for Metropolis's far buildings, `silhouette.py`): a face of at least
    `area_min` whose own cell the game does not draw from a road point that has it ahead within `far_max` is copied into the
    drawn cell nearest it from there; a copy goes to the cell most road points ask for (at least `votes`), in both directions,
    and to the next most asked-for cells up to `max_copies` cells.
    Returns {cell: copies}, for the copies to be added to those cells' objects."""
    pts = np.asarray(pts, float)
    n = len(pts)
    big = [q for q in quads if 0.5 * np.linalg.norm(np.cross(np.subtract(q.p[2], q.p[0]), np.subtract(q.p[3], q.p[1]))) >= area_min]
    if not big:
        return {}
    cen = np.array([[sum(p[0] for p in q.p) / 4, sum(p[2] for p in q.p) / 4] for q in big])
    own = np.array([_cell(x, z) for x, z in cen])
    ballots: list[dict] = [dict() for _ in big]
    for direction in (1, -1):
        for k in range(n):
            a, b = pts[(k - direction) % n], pts[(k + direction) % n]
            h = (b - a) / (np.linalg.norm(b - a) or 1.0)
            cam = pts[k] - VIEW_BACK * h
            vis = visible_cells(pts[k][0], pts[k][1], h[0], h[1])
            vset = set(vis)
            rel = cen - cam
            dist = np.linalg.norm(rel, axis=1)
            ahead = (rel @ h) / np.maximum(dist, 1e-6) >= math.cos(VIEW_HALF_ANGLE)
            vc = np.array([[(c & 15) * 128 - 960, (c >> 4) * 128 - 960] for c in vis])
            for i in np.flatnonzero(ahead & (dist <= far_max)):
                if own[i] in vset:
                    continue
                t = vis[int(np.argmin(((vc - cen[i]) ** 2).sum(1)))]
                ballots[i][t] = ballots[i].get(t, 0) + 1
    out: dict[int, list[WorldQuad]] = {}
    for q, bal in zip(big, ballots):
        for t, v in sorted(bal.items(), key=lambda kv: -kv[1])[:max_copies]:
            if v >= votes:
                out.setdefault(t, []).append(q)
    return out


# ---- gates, tunnels, backdrop ------------------------------------------------------------------------------------

def gate_points(course: Ps2Course, frame: Frame, pts) -> list[int]:
    """The road points the `chk.bin` gates stand across (each gate quad's centre within GATE_REACH of the centreline), sorted."""
    if course.checkpoints is None:
        return []
    quads = frame.pts(course.checkpoints.positions).reshape(-1, 6, 3).mean(axis=1)[:, [0, 2]]
    c = np.array(pts)
    out = set()
    for q in quads:
        d = ((c - q) ** 2).sum(1)
        k = int(np.argmin(d))
        if d[k] <= GATE_REACH ** 2:
            out.add(k)
    return sorted(out)


def tunnel_stretches(course: Ps2Course, frame: Frame, pts, gap: int = 2) -> tuple[tuple[int, int], ...]:
    """(first, last) road points within TUNNEL_REACH of a tunnel lamp (the `tunNN.bin` meshes), runs closer than `gap` joined."""
    if not course.tunnels:
        return ()
    v = np.concatenate([frame.pts(m.positions)[:, [0, 2]] for m in course.tunnels])
    c = np.array(pts)
    near = [k for k in range(len(c)) if ((v - c[k]) ** 2).sum(1).min() <= TUNNEL_REACH ** 2]
    runs: list[list[int]] = []
    for k in near:
        if runs and k <= runs[-1][1] + gap:
            runs[-1][1] = k
        else:
            runs.append([k, k])
    return tuple((a, b) for a, b in runs)


COVER_CLEAR = (3.0, 40.0)            # a face this far above the road's height at a road point covers it (an overpass, a roof)
COVER_MIN_RUN = 2                    # road points: a shorter run of cover is a sign or a banner, not a roof


def covered_stretches(quads: list[WorldQuad], pts, heights, gap: int = 2) -> tuple[tuple[int, int], ...]:
    """(first, last) road points with a face straight above the road (COVER_CLEAR over its height there): the overpasses and roofs
    the storm must not rain under; runs closer than `gap` joined, runs shorter than COVER_MIN_RUN points left out. The checkpoint
    banners and the start flags span the road too: they are left out by the run length (a banner covers one point or two)."""
    c = np.asarray(pts, float)
    h = np.asarray(heights, float)
    if not quads:
        return ()
    p = np.array([q.p for q in quads], float)
    lo, hi = p[:, :, [0, 2]].min(1), p[:, :, [0, 2]].max(1)
    hit = []
    for k in range(len(c)):
        x, z = c[k]
        cand = np.flatnonzero((lo[:, 0] <= x) & (x <= hi[:, 0]) & (lo[:, 1] <= z) & (z <= hi[:, 1]))
        for i in cand:
            y = _height_in(p[i], x, z)
            if y is not None and COVER_CLEAR[0] <= y - h[k] <= COVER_CLEAR[1]:
                hit.append(k)
                break
    runs: list[list[int]] = []
    for k in hit:
        if runs and k <= runs[-1][1] + gap:
            runs[-1][1] = k
        else:
            runs.append([k, k])
    return tuple((a, b) for a, b in runs if b - a + 1 >= COVER_MIN_RUN)


def _height_in(quad: np.ndarray, x: float, z: float) -> float | None:
    """The quad's height over (x, z) when (x, z) lies inside one of its two triangles (0, 1, 2), (0, 2, 3) in plan, else None."""
    for a, b, c in ((0, 1, 2), (0, 2, 3)):
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = quad[a], quad[b], quad[c]
        det = (x1 - x0) * (z2 - z0) - (x2 - x0) * (z1 - z0)
        if abs(det) < 1e-9:
            continue
        u = ((x - x0) * (z2 - z0) - (x2 - x0) * (z - z0)) / det
        v = ((x1 - x0) * (z - z0) - (x - x0) * (z1 - z0)) / det
        if u >= 0 and v >= 0 and u + v <= 1:
            return y0 + u * (y1 - y0) + v * (y2 - y0)
    return None


def join_stretches(*groups, gap: int = 2) -> tuple[tuple[int, int], ...]:
    """The union of (first, last) stretches, runs closer than `gap` joined."""
    out: list[list[int]] = []
    for a, b in sorted(x for g in groups for x in g):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return tuple((a, b) for a, b in out)


def _axis(src: int, dst: int, wrap: bool) -> np.ndarray:
    """(dst, src) weights of one axis of a resize: each output pixel the mean of the source pixels it covers when it shrinks,
    the two nearest blended when it grows; `wrap`: the axis is a circle."""
    m = np.zeros((dst, src))
    k = src / dst
    for o in range(dst):
        if k > 1:
            a, b = o * k, (o + 1) * k
            for i in range(int(a), int(np.ceil(b))):
                m[o, i % src] += (min(b, i + 1) - max(a, i)) / k
        else:
            x = (o + 0.5) * k - 0.5
            x = x if wrap else min(max(x, 0.0), src - 1.0)
            i0 = int(np.floor(x)); f = x - i0
            m[o, i0 % src if wrap else max(i0, 0)] += 1 - f
            m[o, (i0 + 1) % src if wrap else min(i0 + 1, src - 1)] += f
    return m


def top_fade(course: Ps2Course) -> int:
    """vr-complete (docs/STUDY-32X-SKY.md): the top fade of the band (`convert.backdrop._top_fade`): none for a 32X sky."""
    from vrtools.convert.backdrop import TOP_FADE
    return 0 if getattr(course, "deluxe_sky", None) is not None else TOP_FADE


def panorama_rgb(course: Ps2Course, k: int = 2) -> np.ndarray:
    """vr-complete (report 20): `panorama`'s picture before its 256 colours, smooth and k times as large: (256 · k, 1280 · k, 3)
    floats 0..31 (the sky resized by area and by blends, not by the nearest pixel), for the band picture
    (`tencourse.backdrop_picture`). A 32X course gives its own sky (`deluxe32x_sky.saturn_shaped`)."""
    if getattr(course, "deluxe_sky", None) is not None:
        from vrtools import deluxe32x_sky
        return deluxe32x_sky.saturn_shaped(course.deluxe_sky, k)
    sky = np.concatenate([course.skies["sky0a"].rgb(), course.skies["sky0b"].rgb()], axis=1).astype(float)
    below = (np.concatenate([course.skies["sea0"].rgb()] * 2, axis=1).astype(float) if "sea0" in course.skies
             else np.repeat(sky[-1:], 64, axis=0))

    def fit(img, h, w):
        ay, ax = _axis(img.shape[0], h, False), _axis(img.shape[1], w, True)
        return np.tensordot(np.tensordot(ay, img, axes=(1, 0)), ax, axes=(1, 1)).transpose(0, 2, 1)
    return np.concatenate([fit(sky, 104 * k, 1280 * k), fit(below, 152 * k, 1280 * k)], axis=0) / 8.0


def band_picture(course: Ps2Course, column_offset: int) -> np.ndarray:
    """vr-complete (report 20): the picture that the program draws in place of the background tiles. A 32X course has a picture
    that is higher than the band, in the shape of the 32X screen (`deluxe32x_sky.tall_picture`, GitHub issue 9)."""
    if getattr(course, "deluxe_sky", None) is not None:
        from vrtools import deluxe32x_sky
        return deluxe32x_sky.tall_picture(course.deluxe_sky, column_offset)
    from vrtools.arcade.tencourse import backdrop_picture
    return backdrop_picture(panorama_rgb(course), column_offset, top_fade=top_fade(course))


def panorama(course: Ps2Course):
    """The sky's two halves side by side as a Saturn-shaped panorama (1280 × 256, 256 RGB555 colours) for `convert_panorama`:
    the sky in rows 0..103 (the Saturn's horizon near row 100), below it the sea picture where the course has one, else the
    sky's last row. The halves' mapping onto a turn is assumed (recon §6.5). A 32X course gives its own sky."""
    if getattr(course, "deluxe_sky", None) is not None:
        from vrtools import deluxe32x_sky
        return deluxe32x_sky.saturn_panorama(deluxe32x_sky.saturn_shaped(course.deluxe_sky, 1))
    from vrtools.convert.backdrop import _kmeans, _nearest
    from vrtools.saturn.backdrop import SaturnPanorama
    sky = np.concatenate([course.skies["sky0a"].rgb(), course.skies["sky0b"].rgb()], axis=1).astype(float)
    below = (np.concatenate([course.skies["sea0"].rgb()] * 2, axis=1).astype(float) if "sea0" in course.skies
             else np.repeat(sky[-1:], 64, axis=0))

    def fit(img, h, w):
        ys = np.clip(((np.arange(h) + 0.5) * img.shape[0] / h).astype(int), 0, img.shape[0] - 1)
        xs = np.clip(((np.arange(w) + 0.5) * img.shape[1] / w).astype(int), 0, img.shape[1] - 1)
        return img[ys][:, xs]
    img = np.concatenate([fit(sky, 104, 1280), fit(below, 152, 1280)], axis=0)
    px = img.reshape(-1, 3) / 8.0
    cent, _ = _kmeans(px[::7], 256, iters=6)
    lab = _nearest(px, cent)
    pal = [int(min(31, round(c[0]))) | int(min(31, round(c[1]))) << 5 | int(min(31, round(c[2]))) << 10 for c in cent]
    pal += [0] * (256 - len(pal))
    return SaturnPanorama(lab.reshape(256, 1280).astype(np.uint8), tuple(pal))


# ---- the whole -------------------------------------------------------------------------------------------------------

@dataclass
class Ps2Conversion:
    name: str
    frame: Frame
    lap: Lap
    sections: list[Section]
    centreline: list[tuple[float, float]]
    collision: Collision
    cells: dict[int, int]
    attitude: list[tuple[int, int]]
    height: object
    scenery: list[WorldQuad]
    gates: list[int]
    tunnels: tuple[tuple[int, int], ...]
    report: dict = field(default_factory=dict)
    lanes: list | None = None              # (left, right) AI offset scales per centreline point (`lane_scales`)
    pit: PitLane | None = None
    pit_quad: int | None = None            # index of the pit entry quad in `collision.quads` (its duplicate follows)
    fork: ForkPieces | None = None         # vr-complete (report 24): the forks of a custom track; their tarmac follows the lap's


def _racing_side(course: Ps2Course, frame: Frame, secs: list[Section]) -> int:
    """The side (+1 right, -1 left) of the PS2's racing line (NORMAL.PAT) beside the dividers (`Section.divider`): the
    carriageway the PS2 sends its cars down. +1 when there is no divider."""
    div = [s for s in secs if s.divider is not None]
    if not div:
        return 1
    line = frame.pts(course.paths["NORMAL"])[:, [0, 2]]
    total = 0.0
    for s in div:
        j = int(np.argmin(((line - np.array(s.centre)) ** 2).sum(1)))
        r = (s.dirn[1], -s.dirn[0])
        total += (line[j][0] - s.centre[0]) * r[0] + (line[j][1] - s.centre[1]) * r[1]
    return 1 if total >= 0 else -1


def convert(course: Ps2Course, frame: Frame, pit: bool = False, **detail) -> Ps2Conversion:
    """Everything the arcade build takes from the course, in the arcade frame `frame`; with `pit`, its pit lane (`pit_lane`) in
    the collision's tarmac, the entry quad doubled, and `pit_quad` naming it. `detail`: scenery's other options (far_cut,
    upright_keep, near_detail), passed through."""
    if "NORMAL" not in course.paths:
        raise ConvertError(f"{course.name}: no racing line (NORMAL.PAT)")
    ground, walls = Ground(course.road, frame), Walls(course.walls, frame)
    ground.follows = getattr(course, "steady_middle", False)        # (a 32X course: the ground is the road data of the game)
    has_fork = any(k.startswith("FORK") for k in course.paths)
    if has_fork:                              # vr-complete (report 24): the road of the course stops at the road of a fork, and
        ground = ground.view(ROAD_KINDS, GROUND_KINDS)      # its verge stops at each road
    lap, secs = build_lap(ground, walls, frame.pts(course.paths["NORMAL"])[:, [0, 2]], steady=getattr(course, "steady_middle", False))
    if has_fork:                              # (a 32X course: only near its forks, `open_to_road`)
        steady = getattr(course, "steady_middle", False)
        open_to_road(secs, [frame.pts(course.paths[k])[:, [0, 2]] for k in course.paths if k.startswith("FORK")] if steady else None)
    pts = centreline(lap)
    blocks = []
    if has_fork and getattr(course, "whole_faces", None) is not None:       # (a 32X course: the buildings beside a fork are solid)
        blocks = island_buildings(course.whole_faces, frame, np.asarray(pts, float),
                                  [frame.pts(course.paths[k])[:, [0, 2]] for k in course.paths if k.startswith("FORK")])
        keep_off(secs, blocks)
    lane = pit_lane(course, frame, ground, secs, pts) if pit else None
    fork = fork_pieces(course, frame, ground.view(ROAD_KINDS + (FORK_KIND,), GROUND_KINDS), walls, secs, pts) if has_fork else None
    if fork is not None:
        fork.buildings, fork.points = blocks, pts
    col, cells = collision(secs, lane.quads if lane else (), lane.entry if lane else None,
                           clear_lane=getattr(course, "plain_pit", False), fork=fork)
    pit_quad = col.n_tarmac - (len(lane.quads) + 1) + lane.entry if lane else None
    cs, hs = np.array([s.centre for s in secs]), np.array([s.height for s in secs])
    heights = [hs[int(np.argmin(((cs - p) ** 2).sum(1)))] for p in pts]
    quads, srep = scenery(course, frame, pts, road_floor=min(s.height for s in secs), gates=gate_points(course, frame, pts), heights=heights, **detail)
    widths = [s.right - s.left for s in secs]
    rep = {"sections": len(secs), "lap_units": round(lap.length, 1), "road_points": len(pts),
           "width_median": float(np.median(widths)), "quads": len(col.quads), "tarmac": col.n_tarmac, "merged": col.merged,
           "tgp_words": col.list_words + 16 * len(col.quads),
           "fork_quads": len(fork.tarmac) if fork else 0,
           "divided": sum(1 for a, b in zip(secs, secs[1:] + secs[:1]) if a.divider is not None or b.divider is not None),
           **{f"scenery_{k}": v for k, v in srep.items()}}
    lanes = lane_scales(secs, pts, _racing_side(course, frame, secs), walls, taper=getattr(course, "steady_middle", False))
    return Ps2Conversion(course.name, frame, lap, secs, pts, col, cells, attitude(lap, secs, pts), height_fn(secs), quads,
                         gate_points(course, frame, pts), tunnel_stretches(course, frame, pts), rep,
                         lanes, lane, pit_quad, fork)
