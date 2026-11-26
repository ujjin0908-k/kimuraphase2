"""Compare two silhouettes in millimetres, whatever their rotation on the table.

Outline = boundary points (mm, centred on the area centroid) + a distance map to the boundary.
Score = the larger of the two directed 99th-percentile boundary distances (a robust Hausdorff), in mm,
at the best rotation (and mirror: a part turned upside down shows the mirrored silhouette).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage

PAD_MM = 25.0
FAR_MM = 50.0
PCT = 99  # percentile of boundary deviation; 95 hid local differences such as a 3 mm step shift


@dataclass
class Outline:
    mm_per_px: float
    pts: np.ndarray       # (n,2) boundary points, mm, centred
    dist: np.ndarray      # distance (mm) from each grid cell to the boundary
    centre_px: np.ndarray  # grid position (x,y) of the centroid
    area_mm2: float
    mask: np.ndarray | None = None  # padded silhouette on the same grid (for pictures)
    outer: np.ndarray | None = None  # per boundary point: True = outer outline, False = edge of a hole
    table_xy: np.ndarray | None = None  # measured: area centroid on the panel, mm from the camera axis

    @classmethod
    def from_mask(cls, mask: np.ndarray, mm_per_px: float) -> "Outline":
        if not mask.any():
            raise ValueError("empty silhouette")
        pad = int(PAD_MM / mm_per_px)
        m = np.pad(mask, pad)
        edge = m & ~ndimage.binary_erosion(m)
        ys, xs = np.nonzero(m)
        centre = np.array([xs.mean(), ys.mean()])
        ey, ex = np.nonzero(edge)
        pts = (np.stack([ex, ey], 1) - centre) * mm_per_px
        dist = ndimage.distance_transform_edt(~edge) * mm_per_px
        filled = ndimage.binary_fill_holes(m)
        outer_edge = filled & ~ndimage.binary_erosion(filled)
        o = cls(mm_per_px, pts, dist.astype(np.float32), centre, float(m.sum()) * mm_per_px ** 2, m)
        o.outer = outer_edge[ey, ex]
        return o


@dataclass
class Match:
    score: float     # mm, robust Hausdorff over all edges (outer outline and holes)
    angle: float     # degrees
    mirror: bool
    max_mm: float    # plain max deviation, for display
    outer: float = -1.0  # same, outer outline only (glare can fake a hole, not a wrong outer shape)

    def __post_init__(self):
        if self.outer < 0:
            self.outer = self.score


def _lookup(o: Outline, pts: np.ndarray) -> np.ndarray:
    idx = np.round(pts / o.mm_per_px + o.centre_px).astype(int)
    h, w = o.dist.shape
    ok = (idx[:, 0] >= 0) & (idx[:, 0] < w) & (idx[:, 1] >= 0) & (idx[:, 1] < h)
    d = np.full(len(pts), FAR_MM, np.float32)
    d[ok] = o.dist[idx[ok, 1], idx[ok, 0]]
    return d


def _rot(pts: np.ndarray, deg: float, mirror: bool) -> np.ndarray:
    p = pts * np.array([-1.0, 1.0]) if mirror else pts
    a = np.deg2rad(deg)
    r = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    return p @ r.T


def _sub(pts: np.ndarray, n: int, seed: int = 0) -> np.ndarray:
    return pts[_idx(len(pts), n, seed)]


def _idx(n_pts: int, n: int, seed: int = 0) -> np.ndarray:
    if n_pts <= n:
        return np.arange(n_pts)
    return np.random.default_rng(seed).choice(n_pts, n, replace=False)


def _scores(meas: Outline, ref: Outline, d1, i1, d2, i2) -> tuple[float, float]:
    s_all = max(float(np.percentile(d1, PCT)), float(np.percentile(d2, PCT)))
    o1 = d1[meas.outer[i1]] if meas.outer is not None else d1
    o2 = d2[ref.outer[i2]] if ref.outer is not None else d2
    s_out = max(float(np.percentile(o1, PCT)) if len(o1) else 0.0, float(np.percentile(o2, PCT)) if len(o2) else 0.0)
    return s_all, s_out


def outline_distance(meas: Outline, ref: Outline, coarse_only: bool = False, allow_mirror: bool = True) -> Match:
    # quick reject: areas very different -> far apart, no search needed
    ra = meas.area_mm2 / ref.area_mm2
    if ra > 1.6 or ra < 1 / 1.6:
        return Match(FAR_MM, 0.0, False, FAR_MM, FAR_MM)
    sp = _sub(meas.pts, 400)
    so = _sub(meas.pts[meas.outer], 400) if meas.outer is not None and meas.outer.any() else sp
    cands_all, cands_out = [], []
    for mirror in ((False, True) if allow_mirror else (False,)):
        for a in np.arange(0, 360, 3.0):
            cands_all.append((float(np.mean(_lookup(ref, _rot(sp, a, mirror)))), a, mirror))
            cands_out.append((float(np.mean(_lookup(ref, _rot(so, a, mirror)))), a, mirror))
    cands_all.sort(); cands_out.sort()
    # glare can fake a hole and pull the all-edges alignment off; outer-only alignment is blind to holes
    # (a round flange looks the same at any angle). Refine candidates from both and keep the best of each.
    starts = cands_all[: (1 if coarse_only else 3)] + cands_out[: (0 if coarse_only else 2)]
    best = None
    best_outer = None
    i1, i2 = _idx(len(meas.pts), 3000, 1), _idx(len(ref.pts), 3000, 2)
    fp, rp = meas.pts[i1], ref.pts[i2]
    for _, a0, mirror in starts:
        for a in np.arange(a0 - 4.5, a0 + 4.51, 0.5):
            d1 = _lookup(ref, _rot(fp, a, mirror))
            # reverse direction: rotate the reference points back into the measured frame
            back = _rot(rp, -a, False)
            if mirror:
                back = back * np.array([-1.0, 1.0])
            d2 = _lookup(meas, back)
            s_, so_ = _scores(meas, ref, d1, i1, d2, i2)
            if best is None or s_ < best.score:
                best = Match(s_, float(a % 360), mirror, float(max(d1.max(), d2.max())), so_)
            best_outer = so_ if best_outer is None else min(best_outer, so_)
    best.outer = min(best.outer, best_outer)
    return best


def aligned_distance(meas: Outline, ref: Outline, span_deg: float = 1.0) -> Match:
    """Both outlines already in the same orientation (ref re-rendered where the part lies): small angle refine only."""
    i1, i2 = _idx(len(meas.pts), 3000, 1), _idx(len(ref.pts), 3000, 2)
    fp, rp = meas.pts[i1], ref.pts[i2]
    best = None
    for a in np.arange(-span_deg, span_deg + 1e-9, 0.25):
        d1 = _lookup(ref, _rot(fp, a, False))
        d2 = _lookup(meas, _rot(rp, -a, False))
        s, so = _scores(meas, ref, d1, i1, d2, i2)
        if best is None or s < best.score:
            best = Match(s, float(a), False, float(max(d1.max(), d2.max())), so)
    return best
