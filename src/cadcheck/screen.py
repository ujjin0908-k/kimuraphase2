"""No printer: show the marker and the checkerboard on a screen instead of paper.

  cadcheck screen --w 2560 --h 1600 --out-dir out/screen

Writes three full-screen images at the tablet's exact pixel size:
  panel_white_marker.png  white backlight with the ArUco marker at the left edge (the panel-on photo)
  panel_black.png         black screen (the panel-off photo for glare removal)
  checkerboard.png        10 x 7 squares for lens calibration (show it on any flat screen)
Open each full screen with no zoom (1 image pixel = 1 screen pixel). Then measure on the glass with a ruler:
  the marker's black square side  -> --marker-mm   (check, station, session)
  5 checkerboard squares / 5      -> --square-mm   (calib)
The marker is on the glass, about 1 mm below the part's resting plane: negligible at 300+ mm camera height.
"""
from __future__ import annotations

import os

import cv2
import numpy as np


def write(w: int, h: int, out_dir: str, marker_frac: float = 0.22, squares=(10, 7)) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    side = int(round(h * marker_frac))
    quiet = max(8, side // 6)
    white = np.full((h, w), 255, np.uint8)
    mk = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), 0, side)
    y0, x0 = (h - side) // 2, quiet * 2
    white[y0:y0 + side, x0:x0 + side] = mk
    paths = [os.path.join(out_dir, n) for n in ("panel_white_marker.png", "panel_black.png", "checkerboard.png")]
    cv2.imwrite(paths[0], white)
    cv2.imwrite(paths[1], np.zeros((h, w), np.uint8))
    cols, rows = squares
    s = int(min((w * 0.9) / cols, (h * 0.9) / rows))
    board = np.full((h, w), 255, np.uint8)
    bx, by = (w - cols * s) // 2, (h - rows * s) // 2
    for r in range(rows):
        for c in range(cols):
            if (r + c) % 2 == 0:
                board[by + r * s:by + (r + 1) * s, bx + c * s:bx + (c + 1) * s] = 0
    cv2.imwrite(paths[2], board)
    print(f"wrote {', '.join(paths)}")
    print(f"marker {side} px, checkerboard square {s} px. Show full screen, no zoom; measure on the glass:")
    print("  marker black square side (mm) -> --marker-mm;  5 checkerboard squares / 5 (mm) -> --square-mm")
    print("  marker stays in the same place for every photo; keep the part at least 3 cm from it")
    return paths
