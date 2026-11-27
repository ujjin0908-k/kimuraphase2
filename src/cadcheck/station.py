"""Simulated packing station: LED backlight panel, one camera looking down, a 0.1 g scale.

Used for the demo and tests while lab time is not available. Every error source is explicit
so the report can say what was simulated. Real photos go through measure.py instead.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import trimesh

from .cad import DENSITY, CadRef
from .raster import project, rasterize


@dataclass
class StationConfig:
    cam_h: float = 500.0            # camera height above the table, mm
    mm_per_px: float = 0.1          # at the table plane
    size_px: tuple[int, int] = (1600, 2000)  # rows, cols -> 160 x 200 mm field
    place_sd_mm: float = 4.0        # how far from the centre mark the worker puts the part (sd)
    scale_err_sd: float = 0.0015    # marker-based mm/px estimate error (relative sd)
    blur_px: float = 1.2
    noise_grey: float = 4.0
    density_sd: float = 0.0015      # real material vs nominal density (relative sd)
    oil_g_max: float = 0.4          # oil film adds 0..this many grams
    scale_sd_g: float = 0.05        # scale noise
    # --- realistic mode (off = clean simulation) ---
    realistic: bool = False
    chamfer_mm: float = 0.5         # real edges are chamfered/rounded; CAD edges are sharp
    burrs: int = 4                  # small bumps on the outline, 0.1-0.3 mm
    glare: int = 3                  # bright reflections of room light on the part's top (grey 90-160)
    dust: int = 25                  # dark specks on the panel
    oil_spots: int = 2              # faint oil smears on the panel
    tol_sd: float = 0.0005          # part-to-part size variation (relative sd), ~0.05 mm on 100 mm
    jpeg_quality: int = 85
    k1: float = 0.0                 # lens barrel distortion (OpenCV k1); -0.15 ~ a USB webcam lens
    marker_mm: float | None = None  # paper ArUco marker on the panel (then mm/px is measured from it)
    two_shot: bool = False          # also take a photo with the panel OFF (room light only), for glare removal
    ambient_grey: float = 35.0      # panel-off brightness of the dark panel under room light


@dataclass
class Shot:
    image: np.ndarray        # uint8 greyscale, bright background, dark part
    mm_per_px_est: float     # what the marker says
    weight_g: float
    true_part: str
    pose_index: int
    angle_deg: float
    offset_mm: tuple[float, float]
    image_off: np.ndarray | None = None  # same scene, panel off (two-shot glare removal)


def shoot(ref: CadRef, cfg: StationConfig, rng: np.random.Generator) -> Shot:
    ts, ps = zip(*ref.all_poses)
    ps = np.array(ps) / np.sum(ps)
    k = int(rng.choice(len(ts), p=ps))
    h, w = cfg.size_px
    origin = -np.array([w, h]) * cfg.mm_per_px / 2
    size = 1 + rng.normal(0, cfg.tol_sd) if cfg.realistic else 1.0  # this part is a little bigger/smaller
    for _ in range(50):  # the worker keeps the part off the marker (lab checklist)
        ang = float(rng.uniform(0, 360))
        off_xy = rng.normal(0, cfg.place_sd_mm, 2)
        rot = trimesh.transformations.rotation_matrix(np.deg2rad(ang), [0, 0, 1])
        rot[:2, 3] = off_xy
        v = trimesh.transform_points(ref.mesh.vertices, rot @ ts[k]) * size
        mask = rasterize(project(v, cfg.cam_h), ref.mesh.faces, cfg.mm_per_px, origin, (h, w))
        if not cfg.marker_mm or not mask[_marker_box(cfg, margin_mm=10)].any():
            break
    if cfg.realistic:
        mask = _real_edges(mask, cfg, rng)
    # backlight: slightly uneven panel, dark part, soft edge, sensor noise
    yy, xx = np.mgrid[0:h, 0:w]
    panel = 225 - 20 * (((xx - w / 2) / w) ** 2 + ((yy - h / 2) / h) ** 2)
    img = np.where(mask, 30.0, panel)
    glare = None
    if cfg.realistic:
        img, glare = _real_panel_and_glare(img, mask, panel, cfg, rng)
    if cfg.marker_mm:
        img = _paper_marker(img, cfg)
    img = _camera(img, cfg, rng)
    img_off = None
    if cfg.two_shot:
        # panel off: only room light. The part and its glare look the same; the panel is dark.
        off = np.where(mask, 30.0, cfg.ambient_grey)
        if glare is not None:
            off = off + glare
        if cfg.marker_mm:
            off = _paper_marker(off, cfg, paper=110.0, ink=15.0)
        img_off = _camera(off, cfg, rng)
    true_w = ref.mesh.volume / 1000 * DENSITY[ref.material] * (1 + rng.normal(0, cfg.density_sd))
    weight = true_w + rng.uniform(0, cfg.oil_g_max) + rng.normal(0, cfg.scale_sd_g)
    mmpp = cfg.mm_per_px * (1 + rng.normal(0, cfg.scale_err_sd)) if not cfg.marker_mm else float("nan")
    return Shot(img, float(mmpp), float(weight), ref.part_no, k, ang, (float(off_xy[0]), float(off_xy[1])), img_off)


def _camera(img, cfg: StationConfig, rng):
    """Lens blur, sensor noise, lens distortion, JPEG: what the camera does to the scene."""
    img = cv2.GaussianBlur(img, (0, 0), cfg.blur_px)
    img = img + rng.normal(0, cfg.noise_grey, img.shape)
    img = np.clip(img, 0, 255).astype(np.uint8)
    if cfg.k1:
        from .calib import distort
        K, dist = camera_matrix(cfg)
        img = distort(img, K, dist)
    if cfg.realistic and cfg.jpeg_quality:
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, cfg.jpeg_quality])
        img = cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)
    return img


def camera_matrix(cfg: StationConfig):
    h, w = cfg.size_px
    f = cfg.cam_h / cfg.mm_per_px
    K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]], np.float64)
    return K, np.array([cfg.k1, 0, 0, 0, 0], np.float64)


def _disk(r: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def _real_edges(mask: np.ndarray, cfg: StationConfig, rng) -> np.ndarray:
    m = mask.astype(np.uint8)
    r = max(1, int(round(cfg.chamfer_mm / cfg.mm_per_px)))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, _disk(r))  # rounds every convex corner
    edge = m - cv2.erode(m, _disk(1))
    ys, xs = np.nonzero(edge)
    for i in rng.choice(len(ys), size=min(cfg.burrs, len(ys)), replace=False) if len(ys) else []:
        cv2.circle(m, (int(xs[i]), int(ys[i])), int(rng.integers(1, 4)), 1, -1)
    return m.astype(bool)


def _real_panel_and_glare(img, mask, panel, cfg: StationConfig, rng):
    h, w = img.shape
    out = img.copy()
    ys, xs = np.nonzero(mask)
    glare = np.zeros_like(out)
    for _ in range(cfg.glare):  # room light reflected off the part's top face
        i = rng.integers(len(ys))
        g = np.zeros_like(out)
        cv2.ellipse(g, (int(xs[i]), int(ys[i])), (int(rng.integers(20, 120)), int(rng.integers(5, 30))),
                    float(rng.uniform(0, 180)), 0, 360, float(rng.uniform(60, 130)), -1)
        g = cv2.GaussianBlur(g, (0, 0), 6)
        glare = glare + np.where(mask, g, 0)
    out = out + glare
    for _ in range(cfg.dust):  # dust on the panel
        cv2.circle(out, (int(rng.integers(w)), int(rng.integers(h))), int(rng.integers(1, 4)), float(rng.uniform(40, 150)), -1)
    for _ in range(cfg.oil_spots):  # faint oil smear: slightly darker panel
        g = np.zeros_like(out)
        cv2.ellipse(g, (int(rng.integers(w)), int(rng.integers(h))), (int(rng.integers(40, 150)), int(rng.integers(20, 80))),
                    float(rng.uniform(0, 180)), 0, 360, float(rng.uniform(15, 35)), -1)
        g = cv2.GaussianBlur(g, (0, 0), 15)
        out = np.where(mask, out, out - g)
    return out, glare


def _marker_box(cfg: StationConfig, margin_mm: float = 0.0):
    side = int(round(cfg.marker_mm / cfg.mm_per_px)) + 2 * int(round(4 / cfg.mm_per_px))
    m = int(round(margin_mm / cfg.mm_per_px))
    y0 = (cfg.size_px[0] - side) // 2
    x0 = int(round(8 / cfg.mm_per_px))
    return slice(max(0, y0 - m), y0 + side + m), slice(max(0, x0 - m), x0 + side + m)


def _paper_marker(img, cfg: StationConfig, paper: float = 190.0, ink: float = 20.0):
    """Paper ArUco marker at the left edge, middle height (where the lab checklist puts it).
    paper/ink = how bright paper and print look (backlit: 190/20; panel off, room light: 110/15)."""
    side = int(round(cfg.marker_mm / cfg.mm_per_px))
    b = int(round(4 / cfg.mm_per_px))
    mk = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), 0, side)
    sheet = np.full((side + 2 * b, side + 2 * b), paper)
    sheet[b:b + side, b:b + side] = np.where(mk > 0, paper, ink)
    y0 = (img.shape[0] - sheet.shape[0]) // 2
    x0 = int(round(8 / cfg.mm_per_px))
    out = img.copy()
    out[y0:y0 + sheet.shape[0], x0:x0 + sheet.shape[1]] = sheet
    return out
