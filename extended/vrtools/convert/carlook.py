"""Drawing a car's triangles orthographically, and the quality measure that compares a converted object with the disc part it came
from (cars stage 1; moved out of `convert.ps2car`). The views and the measure: docs/superpowers/plans/2026-11-27-cars-stage-1-convert.md
§5."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

SILHOUETTE_PIXELS = 256            # across the unreduced part's largest extent
VIEWS = {                          # (yaw about y, pitch about x) in degrees, applied before an orthographic look down −z
    "side": (90.0, 0.0),
    "front": (0.0, 0.0),
    "top": (0.0, 90.0),
    "three_quarter": (45.0, 30.0),
    "other_side": (-90.0, 0.0),
    "rear": (180.0, 0.0),
    "three_quarter_rear": (225.0, 30.0),
}
SHEET_VIEWS = ("side", "front", "top", "three_quarter")      # the contact sheets' four (drawn one-sided, every side is not seen)
OUTLINE_VIEWS = SHEET_VIEWS                                     # `silhouette_error`'s (both sides drawn: four are every side)
GATE_VIEWS = tuple(VIEWS)          # `drawn_error`'s: one-sided, so both sides, the front, the rear and a rear three quarters too
COLOUR_TOLERANCE = 24              # a channel's difference within which two flat colours are one
DEFECT_OPENING = 1                 # a defect is what is left of the differing pixels after an opening of (2k+1) pixels: a moved
                                   # edge's one- and two-pixel slivers are not one


OFF_AXIS_VIEWS = ("165:15", "195:15", "150:15", "210:15")   # the chase camera 15 and 30 degrees either side of straight behind,
                                   # 15 degrees above (fix round 5): where a car that turns shows the inside of its wheel arches
ENVELOPE = (15.0, 10.0, 60.0)      # every heading this many degrees apart, every pitch this many degrees apart up to this one


def envelope_views(step: float = ENVELOPE[0], pitch_step: float = ENVELOPE[1], top: float = ENVELOPE[2]) -> tuple[str, ...]:
    """Every camera of the envelope (fix round 5): all round, from level with the car to `top` degrees above it; none below."""
    return tuple(f"{h:g}:{p:g}" for h in np.arange(0.0, 360.0, step) for p in np.arange(0.0, top + 1e-9, pitch_step))


def view_matrix(view: str) -> np.ndarray:
    """A named view (VIEWS) or "yaw:pitch" in degrees."""
    yaw, pitch = (math.radians(a) for a in (VIEWS[view] if view in VIEWS else map(float, view.split(":"))))
    ry = np.array([[math.cos(yaw), 0, math.sin(yaw)], [0, 1, 0], [-math.sin(yaw), 0, math.cos(yaw)]])
    rx = np.array([[1, 0, 0], [0, math.cos(pitch), -math.sin(pitch)], [0, math.sin(pitch), math.cos(pitch)]])
    return rx @ ry


@dataclass(frozen=True)
class Frame2D:
    """An orthographic picture frame: the view's rotation, a scale (pixels a unit) and the picture's centre in view units."""
    view: str
    scale: float
    centre: tuple[float, float]
    size: int
    matrix: tuple | None = None    # a rotation (three rows) in place of the named view's: a look along any direction

    def rotation(self) -> np.ndarray:
        return np.asarray(self.matrix, float) if self.matrix is not None else view_matrix(self.view)

    @staticmethod
    def looking(direction, centre3, scale: float, size: int) -> "Frame2D":
        """A frame looking at `centre3` from the side `direction` points to (the view's z along `direction`: nearer is further
        along it), `scale` pixels a unit."""
        n = np.asarray(direction, float) / np.linalg.norm(direction)
        up = np.array([0.0, 1.0, 0.0]) if abs(n[1]) < 0.9 else np.array([0.0, 0.0, 1.0])
        u = np.cross(up, n)
        u /= np.linalg.norm(u)
        v = np.cross(n, u)
        m = np.array([u, v, n])
        c = m @ np.asarray(centre3, float)
        return Frame2D("", scale, (float(c[0]), float(c[1])), size, tuple(map(tuple, m)))

    @staticmethod
    def around(tris: np.ndarray, view: str, size: int = SILHOUETTE_PIXELS, margin: float = 0.06) -> "Frame2D":
        p = tris.reshape(-1, 3) @ view_matrix(view).T
        lo, hi = p[:, :2].min(axis=0), p[:, :2].max(axis=0)
        ext = float((hi - lo).max()) or 1.0
        return Frame2D(view, size * (1 - 2 * margin) / ext, tuple((lo + hi) / 2), size)

    def project(self, tris: np.ndarray) -> np.ndarray:
        p = tris @ self.rotation().T
        out = np.empty_like(p)
        out[..., 0] = (p[..., 0] - self.centre[0]) * self.scale + self.size / 2
        out[..., 1] = self.size / 2 - (p[..., 1] - self.centre[1]) * self.scale
        out[..., 2] = p[..., 2]
        return out


def rasterise(tris: np.ndarray, frame: Frame2D, colours: np.ndarray | None = None, culled: np.ndarray | None = None,
              light=(0.4, 0.75, 0.55), background=(255, 255, 255), depth_out: np.ndarray | None = None, shade: bool = True):
    """(coverage (size, size) bool, picture (size, size, 3) uint8 or None): the triangles drawn orthographically, nearest wins
    (larger view z is nearer), flat-shaded by |normal · light| when `colours` are given; a triangle `culled` marks is drawn only
    from the side its right-hand normal faces (the arcade's one-sided records). `depth_out` (size, size), when given, receives the
    nearest view z at each pixel (−inf where nothing is drawn)."""
    s = frame.size
    cover = np.zeros((s, s), bool)
    depth = np.full((s, s), -np.inf) if depth_out is None else depth_out
    depth[:] = -np.inf
    pic = np.full((s, s, 3), background, np.uint8) if colours is not None else None
    p = frame.project(tris)
    if culled is not None:
        facing = (np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]) @ frame.rotation().T)[:, 2] > 0
        keep = facing | ~np.asarray(culled, bool)
        tris, p = tris[keep], p[keep]
        colours = colours[keep] if colours is not None else None
    lit = None
    if colours is not None:
        n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        lv = np.asarray(light) / np.linalg.norm(light)
        lit = 0.35 + 0.65 * np.abs(n @ lv) if shade else np.ones(len(tris))
    for t in range(len(p)):
        a, b, c = p[t]
        x0, x1 = int(max(0, math.floor(min(a[0], b[0], c[0])))), int(min(s - 1, math.ceil(max(a[0], b[0], c[0]))))
        y0, y1 = int(max(0, math.floor(min(a[1], b[1], c[1])))), int(min(s - 1, math.ceil(max(a[1], b[1], c[1]))))
        if x1 < x0 or y1 < y0:
            continue
        det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(det) < 1e-12:
            continue
        ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1]
        px, py = xs + 0.5, ys + 0.5
        w1 = ((px - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (py - a[1])) / det
        w2 = ((b[0] - a[0]) * (py - a[1]) - (px - a[0]) * (b[1] - a[1])) / det
        w0 = 1 - w1 - w2
        inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not inside.any():
            continue
        cover[y0:y1 + 1, x0:x1 + 1] |= inside
        if pic is not None or depth_out is not None:
            z = w0 * a[2] + w1 * b[2] + w2 * c[2]
            sub = depth[y0:y1 + 1, x0:x1 + 1]
            nearer = inside & (z > sub)
            sub[nearer] = z[nearer]
            if pic is not None:
                pic[y0:y1 + 1, x0:x1 + 1][nearer] = np.clip(np.asarray(colours[t], float) * lit[t], 0, 255).astype(np.uint8)
    return cover, pic


def silhouette_error(reference: np.ndarray, reduced: np.ndarray) -> dict[str, float]:
    """{view: pixels where the two outlines differ / the reference outline's pixels}, each view framed on the reference."""
    out = {}
    for view in OUTLINE_VIEWS:
        frame = Frame2D.around(reference, view)
        a, _ = rasterise(reference, frame)
        b, _ = rasterise(reduced, frame)
        out[view] = float((a ^ b).sum()) / max(1, int(a.sum()))
    return out


def _shifts(mask: np.ndarray, k: int, op) -> np.ndarray:
    out = mask.copy()
    pad = np.pad(mask, k, constant_values=False)
    h, w = mask.shape
    for dy in range(2 * k + 1):
        for dx in range(2 * k + 1):
            out = op(out, pad[dy:dy + h, dx:dx + w])
    return out


def _open(mask: np.ndarray, k: int = DEFECT_OPENING) -> np.ndarray:
    """The mask eroded then dilated by a (2k+1)-pixel square: what is thinner than 2k+1 pixels goes."""
    return _shifts(_shifts(mask, k, np.logical_and), k, np.logical_or)


def largest_blob(mask: np.ndarray) -> int:
    """The pixels of the largest 8-connected blob of `mask`."""
    seen = np.zeros_like(mask)
    best = 0
    h, w = mask.shape
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        seen[y0, x0] = True
        stack, n = [(y0, x0)], 0
        while stack:
            y, x = stack.pop()
            n += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not seen[yy, xx]:
                        seen[yy, xx] = True
                        stack.append((yy, xx))
        best = max(best, n)
    return best


@dataclass(frozen=True)
class ViewError:
    coverage: float                # pixels covered by one drawing and not the other / the reference's covered pixels
    defect: float                  # the largest blob of pixels that differ (covered or not, or a colour off by more than
                                   # COLOUR_TOLERANCE), after the opening / the reference's covered pixels


def drawn_error(ref_tris: np.ndarray, ref_colours: np.ndarray, tris: np.ndarray, colours: np.ndarray, culled: np.ndarray,
                ref_culled: np.ndarray | None = None, views=GATE_VIEWS, size: int = SILHOUETTE_PIXELS) -> dict[str, ViewError]:
    """The quality gate: an object as the game draws it (`tris` one-sided where `culled`, in its flat colours, unshaded) against
    the disc part (`ref_tris`, one-sided unless `ref_culled` says otherwise), each view framed on the reference. A face wound the
    wrong way or missing leaves a hole, a lost or broken part a blob of uncovered pixels, a face in the wrong colour a blob of
    differing colour: each counts in `defect`, which a moved edge's thin slivers do not."""
    ref_culled = np.ones(len(ref_tris), bool) if ref_culled is None else ref_culled
    out = {}
    for view in views:
        frame = Frame2D.around(ref_tris, view, size)
        a, pa = rasterise(ref_tris, frame, np.asarray(ref_colours), ref_culled, shade=False)
        b, pb = rasterise(tris, frame, np.asarray(colours), culled, shade=False)
        area = max(1, int(a.sum()))
        colour = a & b & (np.abs(pa.astype(int) - pb.astype(int)).max(axis=2) > COLOUR_TOLERANCE)
        differ = (a ^ b) | colour
        out[view] = ViewError(float((a ^ b).sum()) / area, largest_blob(_open(differ)) / area)
    return out
