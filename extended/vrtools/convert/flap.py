"""vr-complete (docs/STUDY-PROPS.md, section 11): one wave for the banners and the flags of all the courses.

The arcade waves its START and C.P. banners and its start flags through 32 models (`arcade.gantry`), one for each picture the
game draws (30 a second). The project owner chose that wave for every course (2026-12-15): "make all banners of all tracks flap
the same way; no need for multiple bespoke solutions". The arcade's own courses, and the arcade's START banner that stands on
most converted courses, have it already. Here the banners of the Saturn and the PS2 courses get it.

`BannerWave` reads the motion from the player's own polygon ROM: the height and the depth of the top and the bottom edge of the
cloth and its ropes, at each step. `BannerWave.frames` puts any banner on it: it takes the banner's own bend away and gives it the
arcade's, between its own posts and at its own width. `FlagWave` does the same for a flag: the PS2's flags are the arcade's flag
model, frozen on one step, so each corner follows the arcade's corner it lies on.

The frames are lists of WorldQuads for `animated.AnimatedProp`. No data of a game is in this file."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from vrtools.convert.geometry import ConvertError, WorldQuad, _normal

STEPS = 32                      # the arcade's models of one wave
TICKS = 2                       # video frames for each: the arcade steps its banner when it draws, every second video frame
FLAG_OBJECTS = tuple(range(0xFD9FC3, 0xFDA4C4, 0x80))      # boot ROM: the object lists of the arcade's start flags (handler
                                # 0xffc17e): some patterns are cut in other strips, so their corners lie on other places

CLOTH_HEIGHT = (2.0, 5.0)       # arcade units: a cloth's panel (3.8 in the arcade and on the PS2, 3.3 to 4.1 on the Saturn)
BAND = 0.7                      # the ropes and the letters lie between the cloth's edges within this
STRIP = 1.9                     # a panel or a rope wider than this is cut, so that it can bend (the PS2's strips: 1.75)
LETTER_PUSH = 0.5               # a one-sided letter stands this much farther from the cloth than in its source: the game sorts
                                # whole faces, and a strip of a bent cloth would cover a letter nearer than the arcade's own (0.52)
INSET_PUSH = 0.12               # and the light part that lies on a letter's block (the inside of a C) this much farther than the
                                # block: in the source they are 0.1 apart, and the sort would change them where the cloth slopes
SAMPLES = 129                   # points along a banner where its edges are measured
FLAG_REACH = 0.4                # a flag's corner lies this near a corner of the arcade's flag (measured: 0.31 at most)


@dataclass(frozen=True)
class Axis:
    """A banner's own frame: x along it from its middle, y up, z across it."""
    cx: float
    cz: float
    ux: float
    uz: float

    def local(self, p) -> np.ndarray:
        p = np.asarray(p, float)
        dx, dz = p[..., 0] - self.cx, p[..., 2] - self.cz
        return np.stack([dx * self.ux + dz * self.uz, p[..., 1], -dx * self.uz + dz * self.ux], -1)

    def world(self, q) -> np.ndarray:
        q = np.asarray(q, float)
        return np.stack([self.cx + q[..., 0] * self.ux - q[..., 2] * self.uz, q[..., 1],
                         self.cz + q[..., 0] * self.uz + q[..., 2] * self.ux], -1)


def _corners(quads) -> np.ndarray:
    return np.array([q.p for q in quads], float).reshape(-1, 4, 3)


def _cloth(pts: np.ndarray) -> np.ndarray:
    """Which faces are panels of the cloth: upright, CLOTH_HEIGHT tall, and wider than a post. Tall letters pass too: they lie
    within the cloth, so they change neither its band nor its ends."""
    height = np.ptp(pts[:, :, 1], axis=1)
    width = np.hypot(np.ptp(pts[:, :, 0], axis=1), np.ptp(pts[:, :, 2], axis=1))
    return (height >= CLOTH_HEIGHT[0]) & (height <= CLOTH_HEIGHT[1]) & (width > 0.5)


def moving_faces(pts: np.ndarray) -> np.ndarray:
    """Which faces move: the cloth, and all that lies between its edges (the ropes, the letters). The posts go to the ground."""
    cloth = _cloth(pts)
    if not cloth.any():
        raise ConvertError("a banner without a cloth")
    panels = pts[cloth]
    lo, hi = panels[:, :, 1].min() - BAND, panels[:, :, 1].max() + BAND
    return (pts[:, :, 1] >= lo).all(1) & (pts[:, :, 1] <= hi).all(1)


def banner_axis(pts: np.ndarray) -> tuple[Axis, float]:
    """The frame of a banner from its moving faces, and half its length: the line between its ropes' outer ends."""
    xz = pts.reshape(-1, 3)[:, [0, 2]]
    u = np.linalg.svd(xz - xz.mean(0), full_matrices=False)[2][0]
    for _ in range(3):
        s = (xz - xz.mean(0)) @ u
        a, b = xz[s < s.min() + 0.1].mean(0), xz[s > s.max() - 0.1].mean(0)
        u = (b - a) / np.linalg.norm(b - a)
    mid = (a + b) / 2
    return Axis(float(mid[0]), float(mid[1]), float(u[0]), float(u[1])), float(np.linalg.norm(b - a)) / 2


@dataclass(frozen=True)
class Edges:
    """The top and the bottom edge of a banner's cloth, from its one side to the other, at `x`: height and depth of each. The
    ropes have no part in it: on two PS2 courses only one of them reaches the outermost point of the banner."""
    x: np.ndarray
    top: np.ndarray             # (SAMPLES, 2): y, z
    bottom: np.ndarray

    def at(self, x) -> tuple[np.ndarray, np.ndarray]:
        get = lambda e: np.stack([np.interp(x, self.x, e[:, k]) for k in (0, 1)], -1)
        return get(self.top), get(self.bottom)


def edges(local: np.ndarray) -> Edges:
    """The edges of the cloth in the moving faces `local` (a banner's own frame): at each x its highest and its lowest point."""
    cloth = local[_cloth(local)]
    xs = np.linspace(cloth[:, :, 0].min(), cloth[:, :, 0].max(), SAMPLES)
    a, b = cloth.reshape(-1, 3), np.roll(cloth, -1, axis=1).reshape(-1, 3)
    dx = b[:, 0] - a[:, 0]
    keep = np.abs(dx) > 1e-6
    a, b, dx = a[keep], b[keep], dx[keep]
    top, bottom = np.empty((SAMPLES, 2)), np.empty((SAMPLES, 2))
    for k, x in enumerate(xs):
        t = (x - a[:, 0]) / dx
        on = (t >= -1e-6) & (t <= 1 + 1e-6)
        if not on.any():
            raise ConvertError("a banner with a gap in its cloth")
        p = a[on, 1:] + t[on, None] * (b[on, 1:] - a[on, 1:])
        top[k], bottom[k] = p[p[:, 0].argmax()], p[p[:, 0].argmin()]
    tall = top[:, 0] - bottom[:, 0]
    whole = tall > 0.9 * np.median(tall)                 # (a side that is not quite upright: only one edge reaches its last bit)
    for e in (top, bottom):
        for c in (0, 1):
            e[:, c] = np.interp(xs, xs[whole], e[whole, c])
    return Edges(xs, top, bottom)


def cut(q: WorldQuad, axis: Axis, strip: float = STRIP) -> list[WorldQuad]:
    """The face `q` in pieces of at most `strip` along the banner."""
    p = np.array(q.p, float)
    x = axis.local(p)[:, 0]
    n = math.ceil(np.ptp(x) / strip - 1e-6)
    if n <= 1:
        return [q]
    along = abs(x[1] - x[0]) + abs(x[2] - x[3]) >= abs(x[2] - x[1]) + abs(x[3] - x[0])
    a, b, c, d = p if along else p[[1, 2, 3, 0]]         # a to b and d to c run along the banner
    out = []
    for k in range(n):
        s, t = k / n, (k + 1) / n
        out.append(replace(q, p=tuple(tuple(float(v) for v in r) for r in
                                      (a + s * (b - a), a + t * (b - a), d + t * (c - d), d + s * (c - d)))))
    return out


def _pairs(quads: list[WorldQuad]) -> list[tuple[WorldQuad, bool]]:
    """The faces, and for each whether the mesh stores it two times, once for each side (the Saturn's cloth and ropes): such a
    pair comes back as one face, and `_both_sides` makes the two again."""
    key = lambda q: (frozenset(tuple(round(v, 3) for v in p) for p in q.p), q.rgb, q.palette)
    count: dict = {}
    for q in quads:
        if not q.one_sided:
            count[key(q)] = count.get(key(q), 0) + 1
    out, seen = [], set()
    for q in quads:
        if q.one_sided:
            out.append((q, False))
        elif key(q) not in seen:
            seen.add(key(q))
            out.append((q, count[key(q)] > 1))
    return out


def _both_sides(faces: list[WorldQuad], paired: list[bool]) -> list[WorldQuad]:
    """Each face of a pair as two one-sided faces, so that each side of the cloth has the light of the letters on it. One
    two-sided face has one light for both sides, and the panels of a cloth then differ by the winding each was stored with."""
    out = []
    for q, two in zip(faces, paired):
        out += [replace(q, one_sided=True), replace(q, p=(q.p[0], q.p[3], q.p[2], q.p[1]), one_sided=True)] if two else [q]
    return out


def _insets(faces: list[WorldQuad], local: np.ndarray, side: np.ndarray) -> np.ndarray:
    """Which letter faces lie on a larger letter face of another colour on the same side."""
    lo, hi = local[..., :2].min(1), local[..., :2].max(1)
    mid, area = (lo + hi) / 2, np.prod(hi - lo, axis=1)
    return np.array([s != 0 and any(side[j] == s and faces[j].rgb != q.rgb and area[j] > area[k]
                                    and (lo[j] <= mid[k]).all() and (mid[k] <= hi[j]).all() for j in range(len(faces)))
                     for k, (q, s) in enumerate(zip(faces, side))])


@dataclass(frozen=True)
class BannerWave:
    steps: tuple[Edges, ...]    # the arcade's banner at each step

    @staticmethod
    def read(rs) -> "BannerWave":
        """The wave of the arcade's START banner in the set `rs` (its C.P. banners have the same)."""
        from vrtools.arcade import gantry
        models = [gantry.frame_quads(rs, r) for r in gantry.frame_records(rs)]
        moves = gantry._moving(models)
        steps = []
        for m in models:
            pts = np.array([q.p for q, on in zip(m, moves) if on], float)      # (the model's own frame is the banner's)
            steps.append(edges(pts))
        return BannerWave(tuple(steps))

    def move(self, own: Edges, step: int, x) -> tuple[np.ndarray, np.ndarray]:
        """What the top and the bottom edge at `x` of a cloth with the edges `own` move by to get the arcade's bend at a step:
        (height, depth) of each. The cloth's own bend in height is measured from its straight line, so a banner keeps its place
        and its slope."""
        e = self.steps[step]
        arcade = e.at(np.interp(x, own.x[[0, -1]], e.x[[0, -1]]))
        level = [np.mean([getattr(f, edge)[:, 0].mean() for f in self.steps]) for edge in ("top", "bottom")]
        out = []
        for moved, rest, mine, now in zip(arcade, level, (own.top, own.bottom), own.at(x)):
            line = np.polyval(np.polyfit(own.x, mine[:, 0], 1), x)
            out.append(np.stack([(moved[..., 0] - rest) - (now[..., 0] - line), moved[..., 1] - now[..., 1]], -1))
        return out[0], out[1]

    def frames(self, quads: list[WorldQuad]) -> tuple[list[WorldQuad], tuple[list[WorldQuad], ...]]:
        """A banner's faces in the world -> (the faces that stay: the posts, the moving faces at each step)."""
        pts = _corners(quads)
        moves = moving_faces(pts)
        still = [q for q, m in zip(quads, moves) if not m]
        axis, half = banner_axis(pts[moves])
        own = edges(axis.local(pts[moves]))
        faces, paired = [], []
        for q, two in _pairs([q for q, m in zip(quads, moves) if m]):
            strips = [q] if q.one_sided else cut(q, axis)
            faces += strips
            paired += [two] * len(strips)
        local = axis.local(_corners(faces))
        side = np.array([-math.copysign(1, _normal(tuple(map(tuple, p)))[2]) if q.one_sided else 0      # (the winding points away
                         for q, p in zip(faces, local)])                                                # from the letter's side)
        push = side * (LETTER_PUSH + INSET_PUSH * _insets(faces, local, side))
        x = np.clip(local[..., 0], own.x[0], own.x[-1])                           # a rope moves as the side of the cloth it holds,
        fade = np.interp(local[..., 0], [-half, own.x[0], own.x[-1], half], [0, 1, 1, 0])[..., None]      # less near its post
        top, bottom = own.at(x)
        v = np.clip((local[..., 1] - bottom[..., 0]) / (top[..., 0] - bottom[..., 0]), 0, 1)[..., None]
        out = []
        for step in range(len(self.steps)):
            t, b = self.move(own, step, x)
            moved = local.copy()
            moved[..., 1:] += fade * (b + v * (t - b))
            moved[..., 2] += push[:, None]
            out.append(_both_sides([replace(q, p=tuple(tuple(float(c) for c in p) for p in w))
                                    for q, w in zip(faces, axis.world(moved))], paired))
        return still, tuple(out)


@dataclass(frozen=True)
class FlagWave:
    models: tuple[np.ndarray, ...]      # each (STEPS, corners, 3): the arcade's flags, the pole edge at x = 0

    @staticmethod
    def read(rs) -> "FlagWave":
        from vrtools.arcade import gantry
        return FlagWave(tuple(np.array([[p for q in gantry.frame_quads(rs, r) for p in q.p]
                                        for r in gantry.frame_records(rs, objects)], float) for objects in FLAG_OBJECTS))

    def frames(self, quads: list[WorldQuad]) -> tuple[int, tuple[list[WorldQuad], ...]]:
        """A flag's faces in the world -> (the step of the arcade that it is frozen on, its faces at each step)."""
        pts = _corners(quads).reshape(-1, 3)
        best = None
        for ux, uz in ((1, 0), (-1, 0), (0, 1), (0, -1)):                        # the flags hang across or along the map
            pole = pts[np.argmin(pts[:, 0] * ux + pts[:, 2] * uz)]
            edge = pts[np.hypot(pts[:, 0] - pole[0], pts[:, 2] - pole[2]) < 0.05]
            axis = Axis(float(edge[:, 0].mean()), float(edge[:, 2].mean()), ux, uz)
            mine = axis.local(pts)
            for steps in self.models:
                edge_top = steps[0][np.abs(steps[0][:, 0]) < 0.05, 1].max()
                at_pole = mine + (0.0, edge_top - edge[:, 1].max(), 0.0)
                for step, model in enumerate(steps):
                    d = np.linalg.norm(at_pole[:, None] - model[None], axis=2)
                    near = d.argmin(1)
                    worst = float(d[np.arange(len(near)), near].max())
                    if best is None or worst < best[0]:
                        best = (worst, step, near, axis, steps)
        worst, at, near, axis, steps = best
        if worst > FLAG_REACH:
            raise ConvertError(f"a flag that is not the arcade's: a corner {worst:.2f} units from its model")
        local = axis.local(pts)
        out = []
        for model in steps:
            world = axis.world(local + model[near] - steps[at][near]).reshape(-1, 4, 3)
            out.append([replace(q, p=tuple(tuple(float(c) for c in p) for p in w)) for q, w in zip(quads, world)])
        return at, tuple(out)


def single_flags(quads: list[WorldQuad], reach: float = 4.0) -> list[list[WorldQuad]]:
    """The flags of a list of faces: each face goes to the flag whose first face is within `reach` along the ground."""
    flags: list[list[WorldQuad]] = []
    centre = lambda q: (sum(p[0] for p in q.p) / 4, sum(p[2] for p in q.p) / 4)
    for q in quads:
        for f in flags:
            if math.dist(centre(q), centre(f[0])) < reach:
                f.append(q)
                break
        else:
            flags.append([q])
    return flags
