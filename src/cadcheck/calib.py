"""Lens distortion: calibrate once with a printed checkerboard, then undistort every photo.

A plain (non-telecentric) USB/industrial lens bends straight lines, most near the picture edges.
The marker usually sits near an edge, so an uncorrected lens can make the mm-per-pixel scale wrong
by a few percent. Calibration removes that.
"""
from __future__ import annotations

import json

import cv2
import numpy as np


def checkerboard_sheet(path: str, cols: int = 10, rows: int = 7, square_mm: float = 20.0, dpi: int = 300) -> None:
    """A4 landscape checkerboard: cols x rows squares (inner corners (cols-1) x (rows-1)). Print at 100%."""
    from PIL import Image, ImageDraw
    px = lambda mm: int(round(mm / 25.4 * dpi))
    W, H = px(297), px(210)
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    s = px(square_mm)
    x0, y0 = (W - cols * s) // 2, (H - rows * s) // 2
    for r in range(rows):
        for c in range(cols):
            if (r + c) % 2 == 0:
                d.rectangle((x0 + c * s, y0 + r * s, x0 + (c + 1) * s - 1, y0 + (r + 1) * s - 1), fill=0)
    d.text((x0, y0 + rows * s + px(4)), f"Checkerboard {cols}x{rows} squares of {square_mm:g} mm (inner corners {cols - 1}x{rows - 1}). Print at 100%.", fill=0)
    img.save(path, dpi=(dpi, dpi))


def board_points(inner: tuple[int, int], square_mm: float) -> np.ndarray:
    cols, rows = inner
    g = np.zeros((rows * cols, 3), np.float32)
    g[:, :2] = np.mgrid[0:cols, 0:rows].T.reshape(-1, 2) * square_mm
    return g


def calibrate(images: list[np.ndarray], inner: tuple[int, int] = (9, 6), square_mm: float = 20.0) -> dict:
    """images: greyscale photos of the board at different angles and places (10-20 is plenty)."""
    obj, img_pts, size = [], [], None
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 1e-3)
    for g in images:
        size = g.shape[::-1]
        ok, corners = cv2.findChessboardCorners(g, inner, cv2.CALIB_CB_ADAPTIVE_THRESH + cv2.CALIB_CB_NORMALIZE_IMAGE)
        if not ok:
            continue
        corners = cv2.cornerSubPix(g, corners, (11, 11), (-1, -1), crit)
        obj.append(board_points(inner, square_mm))
        img_pts.append(corners)
    if len(obj) < 5:
        raise ValueError(f"board found in only {len(obj)} photos; need at least 5 (tilt the board, fill the picture)")
    flags = cv2.CALIB_FIX_K3 | cv2.CALIB_ZERO_TANGENT_DIST
    rms, K, dist, _, _ = cv2.calibrateCamera(obj, img_pts, size, None, None, flags=flags)
    return {"K": K.tolist(), "dist": dist.ravel().tolist(), "size": list(size), "rms_px": float(rms), "views": len(obj)}


def save(cam: dict, path: str) -> None:
    with open(path, "w") as f:
        json.dump(cam, f, indent=1)


def load(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def undistort(gray: np.ndarray, cam: dict) -> np.ndarray:
    K = np.array(cam["K"], np.float64)
    dist = np.array(cam["dist"], np.float64)
    return cv2.undistort(gray, K, dist, None, K)


def distort(img: np.ndarray, K: np.ndarray, dist: np.ndarray, fill: int = 255) -> np.ndarray:
    """Simulate a lens: output pixel (distorted) samples the ideal image at its undistorted position."""
    h, w = img.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    pts = np.stack([xs.ravel(), ys.ravel()], 1).reshape(-1, 1, 2)
    und = cv2.undistortPoints(pts, K, dist, P=K).reshape(h, w, 2)
    return cv2.remap(img, und[..., 0], und[..., 1], cv2.INTER_LINEAR, borderValue=fill)
