"""Backlight photo -> silhouette outline in mm.

Works the same for simulated and real photos. For real photos the mm/px comes from an ArUco
marker of known size lying on the panel (see `mm_per_px_from_aruco`).
"""
from __future__ import annotations

import cv2
import numpy as np
from scipy import ndimage

from .cad import GRID_MM
from .match import Outline


def part_mask(gray: np.ndarray) -> np.ndarray:
    """Dark part on bright panel -> bool mask of the largest dark object, through-holes kept."""
    g = cv2.GaussianBlur(gray, (0, 0), 1.0)
    _, th = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    m = th > 0
    m = ndimage.binary_opening(m, iterations=1)
    lab, n = ndimage.label(m)
    if n == 0:
        raise ValueError("no part found on the panel")
    sizes = ndimage.sum(m, lab, range(1, n + 1))
    part = lab == (1 + int(np.argmax(sizes)))
    # fill only tiny specks inside, keep real holes
    holes = ndimage.binary_fill_holes(part) & ~part
    hl, hn = ndimage.label(holes)
    if hn:
        hs = ndimage.sum(holes, hl, range(1, hn + 1))
        for i, s in enumerate(hs, 1):
            if s < 20:
                part[hl == i] = True
    return part


def outline_from_image(gray: np.ndarray, mm_per_px: float) -> tuple[Outline, np.ndarray]:
    m = part_mask(gray)
    ys, xs = np.nonzero(m)
    crop = m[ys.min(): ys.max() + 1, xs.min(): xs.max() + 1].astype(np.float32)
    f = mm_per_px / GRID_MM
    size = (max(1, round(crop.shape[1] * f)), max(1, round(crop.shape[0] * f)))
    small = cv2.resize(crop, size, interpolation=cv2.INTER_AREA) > 0.5
    o = Outline.from_mask(small, GRID_MM)
    h, w = gray.shape
    o.table_xy = (np.array([xs.mean(), ys.mean()]) - np.array([w, h]) / 2) * mm_per_px  # camera axis = image centre
    return o, m


def mm_per_px_from_aruco(gray: np.ndarray, marker_mm: float, dictionary: int = cv2.aruco.DICT_4X4_50) -> float:
    """Mean side length of the first detected ArUco marker -> mm per pixel."""
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(dictionary))
    corners, ids, _ = det.detectMarkers(gray)
    if ids is None or len(ids) == 0:
        raise ValueError("no ArUco marker found; cannot measure in mm")
    c = corners[0].reshape(4, 2)
    side = np.mean([np.linalg.norm(c[i] - c[(i + 1) % 4]) for i in range(4)])
    return marker_mm / float(side)
