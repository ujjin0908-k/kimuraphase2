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


def part_mask(gray: np.ndarray, ignore: np.ndarray | None = None) -> np.ndarray:
    """Dark part on bright panel -> bool mask of the largest dark object, through-holes kept.
    `ignore` = area of the paper marker: dark blobs lying mostly inside it are not the part
    (a part that merely touches that area stays whole)."""
    g = cv2.GaussianBlur(gray, (0, 0), 1.0)
    _, th = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    m = th > 0
    # Glare: room light reflected off a shiny top face is brighter than Otsu's cut but still far darker
    # than the backlight. Count clearly-darker-than-panel areas as part, away from the edges only,
    # so the edge position still comes from Otsu (accurate) and glare cannot punch false holes.
    panel = float(np.median(g[~m])) if (~m).any() else 255.0
    darker = g < 0.8 * panel
    m = m | ndimage.binary_erosion(darker, iterations=3)
    m = ndimage.binary_opening(m, iterations=1)
    lab, n = ndimage.label(m)
    if n == 0:
        raise ValueError("no part found on the panel")
    idx = np.arange(1, n + 1)
    sizes = ndimage.sum(m, lab, idx)
    if ignore is not None:
        inside = ndimage.sum(ignore, lab, idx)
        sizes = np.where(inside > 0.5 * sizes, 0, sizes)
    # tablet frame, table edge, a hand: anything touching the picture border is not the part
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    sizes[border[border > 0] - 1] = 0
    if sizes.max() == 0:
        raise ValueError("no part found on the panel (only the marker, or the part touches the picture edge)")
    part = lab == (1 + int(np.argmax(sizes)))
    # fill only tiny specks inside, keep real holes
    holes = ndimage.binary_fill_holes(part) & ~part
    hl, hn = ndimage.label(holes)
    if hn:
        hs = ndimage.sum(holes, hl, range(1, hn + 1))
        for i, sz in enumerate(hs, 1):
            if sz < 20:
                part[hl == i] = True
    return part


def panel_light(on: np.ndarray, off: np.ndarray) -> np.ndarray:
    """Two photos of the same scene, panel on and panel off: their difference is the light that came
    through from the panel only. Room-light reflections (glare) are in both photos and cancel out."""
    d = on.astype(np.int16) - off.astype(np.int16)
    return np.clip(d, 0, 255).astype(np.uint8)


def outline_from_image(gray: np.ndarray, mm_per_px: float, ignore: np.ndarray | None = None) -> tuple[Outline, np.ndarray]:
    m = part_mask(gray, ignore)
    ys, xs = np.nonzero(m)
    crop = m[ys.min(): ys.max() + 1, xs.min(): xs.max() + 1].astype(np.float32)
    f = mm_per_px / GRID_MM
    size = (max(1, round(crop.shape[1] * f)), max(1, round(crop.shape[0] * f)))
    small = cv2.resize(crop, size, interpolation=cv2.INTER_AREA) > 0.5
    o = Outline.from_mask(small, GRID_MM)
    h, w = gray.shape
    o.table_xy = (np.array([xs.mean(), ys.mean()]) - np.array([w, h]) / 2) * mm_per_px  # camera axis = image centre
    return o, m


class Marker:
    """An ArUco marker of known size lying flat on the panel: gives mm per pixel, a tilt check,
    and the area to ignore when looking for the part (paper is dark on a backlight)."""

    def __init__(self, corners: np.ndarray, marker_mm: float):
        self.corners = corners.reshape(4, 2).astype(np.float64)
        sides = [np.linalg.norm(self.corners[i] - self.corners[(i + 1) % 4]) for i in range(4)]
        self.side_px = float(np.mean(sides))
        self.mm_per_px = marker_mm / self.side_px
        self.tilt = (max(sides) - min(sides)) / self.side_px  # 0 = camera square to the panel

    def ignore_mask(self, shape: tuple[int, int], grow: float = 1.6) -> np.ndarray:
        c = self.corners.mean(0)
        poly = (c + (self.corners - c) * grow).astype(np.int32)
        m = np.zeros(shape, np.uint8)
        cv2.fillConvexPoly(m, poly, 1)
        return m.astype(bool)


def find_marker(gray: np.ndarray, marker_mm: float, dictionary: int = cv2.aruco.DICT_4X4_50) -> Marker:
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(dictionary))
    corners, ids, _ = det.detectMarkers(gray)
    if ids is None or len(ids) == 0:
        raise ValueError("no ArUco marker found; cannot measure in mm (is it in the picture, flat and sharp?)")
    return Marker(corners[0], marker_mm)


def mm_per_px_from_aruco(gray: np.ndarray, marker_mm: float, dictionary: int = cv2.aruco.DICT_4X4_50) -> float:
    return find_marker(gray, marker_mm, dictionary).mm_per_px


def marker_sheet(path: str, marker_mm: float = 40.0, dpi: int = 300, marker_id: int = 0) -> None:
    """A4 sheet: one ArUco marker of exactly `marker_mm`, a 100 mm ruler to check the print scale,
    and a cut line 4 mm around the marker. Print at 100% (no 'fit to page')."""
    from PIL import Image, ImageDraw
    px = lambda mm: int(round(mm / 25.4 * dpi))
    W, H = px(210), px(297)
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    side = px(marker_mm)
    mk = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), marker_id, side)
    x0, y0 = px(30), px(40)
    img.paste(Image.fromarray(mk), (x0, y0))
    cut = px(4)
    d.rectangle((x0 - cut, y0 - cut, x0 + side + cut, y0 + side + cut), outline=160, width=2)
    ry = y0 + side + px(30)
    d.line((x0, ry, x0 + px(100), ry), fill=0, width=4)
    for k in range(0, 101, 10):
        h = px(4) if k % 50 else px(7)
        d.line((x0 + px(k), ry - h, x0 + px(k), ry), fill=0, width=3)
    d.text((x0, ry + px(4)), f"100 mm ruler: measure it; if not 100 mm, the print is scaled. Marker side = {marker_mm:g} mm (ArUco 4x4 id {marker_id}).", fill=0)
    d.text((x0, ry + px(10)), "Print at 100% / actual size. Cut along the grey line. Lay flat on the panel, away from the part.", fill=0)
    img.save(path, dpi=(dpi, dpi))
