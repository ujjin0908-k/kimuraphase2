"""Project a posed mesh onto the table plane and rasterize its silhouette.

The camera looks straight down from height `cam_h` (mm) above the table centre.
A point at height z appears scaled by cam_h / (cam_h - z) on the table plane (pinhole).
With cam_h=None the projection is orthographic (telecentric lens).
"""
from __future__ import annotations

import cv2
import numpy as np

SHIFT = 4  # sub-pixel bits for cv2 polygon fill


def project(vertices: np.ndarray, cam_h: float | None) -> np.ndarray:
    """(n,3) vertices in table mm, table at z=0 -> (n,2) table-plane mm as the camera sees them."""
    xy = vertices[:, :2]
    if cam_h is None:
        return xy.copy()
    z = np.clip(vertices[:, 2], 0.0, cam_h * 0.9)
    return xy * (cam_h / (cam_h - z))[:, None]


def rasterize(xy: np.ndarray, faces: np.ndarray, mm_per_px: float, origin_mm: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """Union of projected triangles -> bool mask. origin_mm = table mm at pixel (0,0) centre; row = +y."""
    mask = np.zeros(shape, np.uint8)
    pts = (xy - origin_mm) / mm_per_px
    pts = np.round(pts * (1 << SHIFT)).astype(np.int32)
    tri = pts[faces]  # (f,3,2) x,y
    for t in tri:
        cv2.fillConvexPoly(mask, t, 1, lineType=cv2.LINE_8, shift=SHIFT)
    return mask.astype(bool)


def silhouette(vertices: np.ndarray, faces: np.ndarray, mm_per_px: float, cam_h: float | None, pad_mm: float = 10.0):
    """Silhouette of an already posed mesh (resting on z=0), centred on its own XY bbox.
    Returns (mask, origin_mm)."""
    xy = project(vertices, cam_h)
    lo = xy.min(0) - pad_mm
    hi = xy.max(0) + pad_mm
    w, h = np.ceil((hi - lo) / mm_per_px).astype(int) + 1
    return rasterize(xy, faces, mm_per_px, lo, (h, w)), lo
