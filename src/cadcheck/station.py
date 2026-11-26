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


@dataclass
class Shot:
    image: np.ndarray        # uint8 greyscale, bright background, dark part
    mm_per_px_est: float     # what the marker says
    weight_g: float
    true_part: str
    pose_index: int
    angle_deg: float
    offset_mm: tuple[float, float]


def shoot(ref: CadRef, cfg: StationConfig, rng: np.random.Generator) -> Shot:
    ts, ps = zip(*ref.all_poses)
    ps = np.array(ps) / np.sum(ps)
    k = int(rng.choice(len(ts), p=ps))
    ang = float(rng.uniform(0, 360))
    off = rng.normal(0, cfg.place_sd_mm, 2)
    rot = trimesh.transformations.rotation_matrix(np.deg2rad(ang), [0, 0, 1])
    rot[:2, 3] = off
    v = trimesh.transform_points(ref.mesh.vertices, rot @ ts[k])
    h, w = cfg.size_px
    origin = -np.array([w, h]) * cfg.mm_per_px / 2
    mask = rasterize(project(v, cfg.cam_h), ref.mesh.faces, cfg.mm_per_px, origin, (h, w))
    # backlight: slightly uneven panel, dark part, soft edge, sensor noise
    yy, xx = np.mgrid[0:h, 0:w]
    panel = 225 - 20 * (((xx - w / 2) / w) ** 2 + ((yy - h / 2) / h) ** 2)
    img = np.where(mask, 30.0, panel)
    img = cv2.GaussianBlur(img, (0, 0), cfg.blur_px)
    img = img + rng.normal(0, cfg.noise_grey, img.shape)
    img = np.clip(img, 0, 255).astype(np.uint8)
    true_w = ref.mesh.volume / 1000 * DENSITY[ref.material] * (1 + rng.normal(0, cfg.density_sd))
    weight = true_w + rng.uniform(0, cfg.oil_g_max) + rng.normal(0, cfg.scale_sd_g)
    mmpp = cfg.mm_per_px * (1 + rng.normal(0, cfg.scale_err_sd))
    return Shot(img, float(mmpp), float(weight), ref.part_no, k, ang, (float(off[0]), float(off[1])))
