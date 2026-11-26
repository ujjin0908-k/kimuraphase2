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
        return cls(mm_per_px, pts, dist.astype(np.float32), centre, float(m.sum()) * mm_per_px ** 2, m)


@dataclass
class Match:
    score: float     # mm, robust Hausdorff
    angle: float     # degrees
    mirror: bool
    max_mm: float    # plain max deviation, for display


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
    if len(pts) <= n:
        return pts
    return pts[np.random.default_rng(seed).choice(len(pts), n, replace=False)]


def outline_distance(meas: Outline, ref: Outline, coarse_only: bool = False, allow_mirror: bool = True) -> Match:
    # quick reject: areas very different -> far apart, no search needed
    ra = meas.area_mm2 / ref.area_mm2
    if ra > 1.6 or ra < 1 / 1.6:
        return Match(FAR_MM, 0.0, False, FAR_MM)
    sp = _sub(meas.pts, 400)
    cands = []
    for mirror in ((False, True) if allow_mirror else (False,)):
        for a in np.arange(0, 360, 4.0):
            cands.append((float(np.mean(_lookup(ref, _rot(sp, a, mirror)))), a, mirror))
    cands.sort()
    best = None
    fp = _sub(meas.pts, 3000, 1)
    rp = _sub(ref.pts, 3000, 2)
    for _, a0, mirror in cands[: (1 if coarse_only else 3)]:
        for a in np.arange(a0 - 4, a0 + 4.01, 0.5):
            d1 = _lookup(ref, _rot(fp, a, mirror))
            # reverse direction: rotate the reference points back into the measured frame
            back = _rot(rp, -a, False)
            if mirror:
                back = back * np.array([-1.0, 1.0])
            d2 = _lookup(meas, back)
            s = max(float(np.percentile(d1, PCT)), float(np.percentile(d2, PCT)))
            if best is None or s < best.score:
                best = Match(s, float(a % 360), mirror, float(max(d1.max(), d2.max())))
    return best


def aligned_distance(meas: Outline, ref: Outline, span_deg: float = 1.0) -> Match:
    """Both outlines already in the same orientation (ref re-rendered where the part lies): small angle refine only."""
    fp = _sub(meas.pts, 3000, 1)
    rp = _sub(ref.pts, 3000, 2)
    best = None
    for a in np.arange(-span_deg, span_deg + 1e-9, 0.25):
        d1 = _lookup(ref, _rot(fp, a, False))
        d2 = _lookup(meas, _rot(rp, -a, False))
        s = max(float(np.percentile(d1, PCT)), float(np.percentile(d2, PCT)))
        if best is None or s < best.score:
            best = Match(s, float(a), False, float(max(d1.max(), d2.max())))
    return best
