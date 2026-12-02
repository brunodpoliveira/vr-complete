"""Quadric edge collapse for the cars' parts (cars stage 1; moved out of `convert.ps2car`, which assembles a car).

`Simplifier`: Garland and Heckbert's error quadrics over welded triangles, with planes along open borders and colour seams, point
quadrics at the corners of those borders and of sharp edges and on every corner of a small part, the box held, a collapse that
turns a face over refused; `levels` replays the collapse once and keeps a snapshot at each face count asked for. The stage plan
(docs/superpowers/plans/2026-11-27-cars-stage-1-convert.md §4) gives the measurements behind the weights."""
from __future__ import annotations

import heapq
from collections import defaultdict

import numpy as np

KEY_DECIMALS = 4                   # corners equal to this many decimals are one corner (welding, strips)
FACE_FLOOR = 0.01                  # a face's quadric weighs at least as a square this share of the part's extent wide (thin
                                   # parts, the suspension's rods, would otherwise go first: their area is small)
CORNER_WEIGHT = 8.0                # a border corner's (where the border turns) hold on its place
SHARP_COS = 0.5                    # an edge between faces turned more than 60 degrees is a feature (a thin part's long edge)
CORNER_COS = 0.94                  # a border straighter than this (about 20 degrees) is no corner
SMALL_PART = 16                    # a connected part of this many faces or fewer (a rod, an end plate) is held in place by
SMALL_PART_WEIGHT = 50.0           # point quadrics weighing this times its extent squared
SEAM_WEIGHT = 8.0                  # an open border's or a colour seam's plane, against the faces' own (area-weighted) planes
FLIP_COS = 0.2                     # a collapse that turns a neighbouring face's normal by more than acos(FLIP_COS) is refused
HOLD_WEIGHT = 50.0                 # a held corner's (`Simplifier`'s `held`: a tail lamp) hold, times the part's extent squared
BOX_SHARE = 0.01                   # a corner within this share of the box's extent of a box face is held on it (box within 2 %)
MIN_AREA = 1e-7


def _plane_quadric(n: np.ndarray, p: np.ndarray, w: float) -> np.ndarray:
    q = np.append(n, -float(n @ p))
    return w * np.outer(q, q)


class Simplifier:
    """Quadric edge collapse over a part's welded triangles; `levels` replays it down to a floor and keeps a snapshot at each face
    count asked for. `held`: corners (rounded to KEY_DECIMALS) held in place as if they were the whole part's extent away from
    anywhere else."""

    def __init__(self, tris: np.ndarray, materials: np.ndarray, held: set | None = None, hold_weight: float = HOLD_WEIGHT):
        keys = np.round(tris.reshape(-1, 3), KEY_DECIMALS)
        uniq, inv = np.unique(keys, axis=0, return_inverse=True)
        self.v = uniq.astype(float)
        f = inv.reshape(-1, 3)
        good = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
        self.f = f[good].copy()
        self.mat = np.asarray(materials)[good].copy()
        self.alive = np.ones(len(self.f), bool)
        self.vfaces: list[set[int]] = [set() for _ in range(len(self.v))]
        for i, face in enumerate(self.f):
            for a in face:
                self.vfaces[a].add(i)
        lo, hi = self.v.min(axis=0), self.v.max(axis=0)
        tol = BOX_SHARE * float((hi - lo).max())
        self.box = (lo - tol, hi + tol)
        self.pins = np.zeros(len(self.v), np.int64)               # bit 2k: on the low face of axis k, 2k + 1: the high face
        for k in range(3):
            self.pins |= (self.v[:, k] <= lo[k] + tol).astype(np.int64) << (2 * k)
            self.pins |= (self.v[:, k] >= hi[k] - tol).astype(np.int64) << (2 * k + 1)
        self.holders = np.array([sum(1 for v in range(len(self.v)) if self.vfaces[v] and (int(self.pins[v]) >> k) & 1)
                                 for k in range(6)])
        self.q = np.zeros((len(self.v), 4, 4))
        n = np.cross(self.v[self.f[:, 1]] - self.v[self.f[:, 0]], self.v[self.f[:, 2]] - self.v[self.f[:, 0]])
        area = np.linalg.norm(n, axis=1)
        unit = n / np.where(area > 0, area, 1.0)[:, None]
        floor = (FACE_FLOOR * float((hi - lo).max())) ** 2
        for i, face in enumerate(self.f):
            kq = _plane_quadric(unit[i], self.v[face[0]], area[i] / 2 + floor)
            for a in face:
                self.q[a] += kq
        edges: dict[tuple[int, int], list[int]] = defaultdict(list)
        for i, face in enumerate(self.f):
            for k in range(3):
                a, b = int(face[k]), int(face[(k + 1) % 3])
                edges[(min(a, b), max(a, b))].append(i)
        border: list[list[int]] = [[] for _ in range(len(self.v))]     # each corner's open-border, seam and sharp edges' ends
        for (a, b), fs in edges.items():
            sharp = len(fs) == 2 and float(unit[fs[0]] @ unit[fs[1]]) < SHARP_COS
            if sharp or len(fs) != 2 or self.mat[fs[0]] != self.mat[fs[1]]:
                border[a].append(b)
                border[b].append(a)
            if len(fs) == 2 and self.mat[fs[0]] == self.mat[fs[1]]:
                continue
            e = self.v[b] - self.v[a]
            for i in fs:
                m = np.cross(e, unit[i])
                ln = float(np.linalg.norm(m))
                if ln > 0:
                    kq = _plane_quadric(m / ln, self.v[a], SEAM_WEIGHT * float(e @ e))
                    self.q[a] += kq
                    self.q[b] += kq
        for a, ends in enumerate(border):                                # a border's corners hold their place (else a thin
            if not ends:                                                 # part slides shorter along its own border for free)
                continue
            d = [self.v[b] - self.v[a] for b in ends]
            ln = [float(np.linalg.norm(x)) for x in d]
            straight = len(d) == 2 and min(ln) > 0 and float(d[0] @ d[1]) < -CORNER_COS * ln[0] * ln[1]
            if not straight:
                w = CORNER_WEIGHT * (sum(ln) / len(ln)) ** 2
                pq = np.zeros((4, 4))
                pq[:3, :3] = np.eye(3)
                pq[:3, 3] = pq[3, :3] = -self.v[a]
                pq[3, 3] = float(self.v[a] @ self.v[a])
                self.q[a] += w * pq
        parent = list(range(len(self.v)))                                # thin small parts (a suspension rod's tube) weigh
        def root(x):                                                     # as their own extent held in place: QEM would flatten
            while parent[x] != x:                                        # them first (a tube's cross-section costs nothing)
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for face in self.f:
            for c in face[1:]:
                parent[root(int(c))] = root(int(face[0]))
        members: dict[int, list[int]] = defaultdict(list)
        for i, face in enumerate(self.f):
            members[root(int(face[0]))].append(i)
        for fs in members.values():
            if len(fs) > SMALL_PART:
                continue
            corners = sorted({int(c) for i in fs for c in self.f[i]})
            ext = self.v[corners].max(axis=0) - self.v[corners].min(axis=0)
            w = SMALL_PART_WEIGHT * float(ext @ ext)
            for a in corners:
                pq = np.zeros((4, 4))
                pq[:3, :3] = np.eye(3)
                pq[:3, 3] = pq[3, :3] = -self.v[a]
                pq[3, 3] = float(self.v[a] @ self.v[a])
                self.q[a] += w * pq
        if held:                                                         # corners that must not move (a tail lamp's): as
            w = hold_weight * float((hi - lo) @ (hi - lo))               # costly as moving across the whole part
            for a in range(len(self.v)):
                if tuple(float(x) for x in self.v[a]) in held:
                    pq = np.zeros((4, 4))
                    pq[:3, :3] = np.eye(3)
                    pq[:3, 3] = pq[3, :3] = -self.v[a]
                    pq[3, 3] = float(self.v[a] @ self.v[a])
                    self.q[a] += w * pq
        self.version = np.zeros(len(self.v), np.int64)
        self.heap: list = []
        for a, b in edges:
            self._push(a, b)

    def _target(self, a: int, b: int) -> tuple[float, np.ndarray] | None:
        pa, pb = self.pins[a], self.pins[b]
        q = self.q[a] + self.q[b]
        if pa | pb:
            if pa | pb == pa:
                cands = [self.v[a]]
            elif pa | pb == pb:
                cands = [self.v[b]]
            else:
                return None
        else:
            cands = [self.v[a], self.v[b], (self.v[a] + self.v[b]) / 2]
            try:
                x = np.linalg.solve(q[:3, :3], -q[:3, 3])
                if np.all(np.isfinite(x)) and np.linalg.norm(x - cands[2]) <= np.linalg.norm(self.v[a] - self.v[b]) / 2 \
                        and np.all(x >= self.box[0]) and np.all(x <= self.box[1]):
                    cands.append(x)
            except np.linalg.LinAlgError:
                pass
        best = None
        for c in cands:
            h = np.append(c, 1.0)
            cost = float(h @ q @ h)
            if best is None or cost < best[0]:
                best = (cost, c)
        return best

    def _push(self, a: int, b: int) -> None:
        t = self._target(a, b)
        if t is not None:
            heapq.heappush(self.heap, (t[0], a, b, int(self.version[a]), int(self.version[b])))

    def _holders_after(self, a: int, b: int) -> np.ndarray | None:
        """The box faces' holder counts after collapsing b into a, or None when a box face would be left with no corner that
        still has a face (its whole part collapsed away: the box would shrink)."""
        around = self.vfaces[a] | self.vfaces[b]
        dying = {i for i in around if a in self.f[i] and b in self.f[i]}
        thirds = {int(c) for i in dying for c in self.f[i]} - {a, b}
        bits = lambda v: np.array([(int(self.pins[v]) >> k) & 1 for k in range(6)])
        before = sum((bits(v) for v in {a, b} | thirds if self.vfaces[v]), np.zeros(6, int))
        after = np.zeros(6, int)
        if around - dying:
            after += bits(a) | bits(b)
        for c in thirds:
            if self.vfaces[c] - dying:
                after += bits(c)
        count = self.holders - before + after
        return None if np.any((count == 0) & (self.holders > 0)) else count

    def _valid(self, a: int, b: int, pos: np.ndarray) -> bool:
        for v in (a, b):
            for i in self.vfaces[v]:
                face = self.f[i]
                if a in face and b in face:
                    continue
                old = self.v[face]
                new = old.copy()
                new[list(face).index(v)] = pos
                n0 = np.cross(old[1] - old[0], old[2] - old[0])
                n1 = np.cross(new[1] - new[0], new[2] - new[0])
                l0, l1 = np.linalg.norm(n0), np.linalg.norm(n1)
                if l1 < MIN_AREA or (l0 > 0 and float(n0 @ n1) < FLIP_COS * l0 * l1):
                    return False
        return True

    def _collapse(self) -> bool:
        while self.heap:
            cost, a, b, va, vb = heapq.heappop(self.heap)
            if va != self.version[a] or vb != self.version[b] or not self.vfaces[a] or not self.vfaces[b]:
                continue
            t = self._target(a, b)
            if t is None:
                continue
            pos = t[1]
            holders = self._holders_after(a, b)
            if holders is None or not self._valid(a, b, pos):
                continue
            self.holders = holders
            for i in list(self.vfaces[b]):
                face = self.f[i]
                if a in face:
                    self.alive[i] = False
                    for c in face:
                        self.vfaces[c].discard(i)
                else:
                    face[list(face).index(b)] = a
                    self.vfaces[a].add(i)
            self.vfaces[b] = set()
            self.v[a] = pos
            self.q[a] += self.q[b]
            self.pins[a] |= self.pins[b]
            self.version[a] += 1
            self.version[b] += 1
            for c in {int(c) for i in self.vfaces[a] for c in self.f[i]} - {a}:
                self._push(min(a, c), max(a, c))
            return True
        return False

    def faces(self) -> int:
        return int(self.alive.sum())

    def snapshot(self) -> tuple[np.ndarray, np.ndarray]:
        idx = np.nonzero(self.alive)[0]
        return self.v[self.f[idx]].copy(), idx

    def levels(self, counts: list[int]) -> dict[int, tuple[np.ndarray, np.ndarray]]:
        """{count: (triangles, indices of the kept faces into the welded faces)} for each face count in `counts` (descending
        replay; a count the collapses cannot reach is absent)."""
        out = {}
        for c in sorted(counts, reverse=True):
            while self.faces() > c:
                if not self._collapse():
                    return out
            out[c] = self.snapshot()
        return out


def welded_index(triangles: np.ndarray) -> np.ndarray:
    """The part's triangle index of each of the simplifier's welded faces (it drops triangles with a repeated corner)."""
    keys = np.round(triangles.reshape(-1, 3), KEY_DECIMALS)
    _, inv = np.unique(keys, axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    good = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    return np.nonzero(good)[0]
