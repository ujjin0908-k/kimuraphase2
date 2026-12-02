"""Everything we expect from one CAD model, worked out once per part number.

- expected weight = volume x density
- stable resting poses on a flat table (with probabilities)
- the silhouette of each distinct resting pose, as the station camera would see it
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh

from .match import Match, Outline, aligned_distance, outline_distance
from .raster import silhouette

DENSITY = {"steel": 7.85, "stainless": 7.93, "aluminium": 2.70, "brass": 8.50, "cast_iron": 7.20}  # g/cm3
GRID_MM = 0.2  # matching grid resolution


@dataclass
class Pose:
    transform: np.ndarray  # 4x4, puts the mesh on the table (z>=0) centred at XY origin
    prob: float
    outline: Outline


@dataclass
class CadRef:
    part_no: str
    mesh: trimesh.Trimesh
    material: str
    cam_h: float | None
    poses: list[Pose] = field(default_factory=list)
    all_poses: list[tuple[np.ndarray, float]] = field(default_factory=list)  # every stable pose, for simulation

    @property
    def weight_g(self) -> float:
        return float(self.mesh.volume) / 1000.0 * DENSITY[self.material]


def rest(mesh: trimesh.Trimesh, transform: np.ndarray) -> np.ndarray:
    """Return a transform that applies `transform`, drops the part onto z=0 and centres it at XY origin."""
    v = trimesh.transform_points(mesh.vertices, transform)
    c = np.array([(v[:, 0].max() + v[:, 0].min()) / 2, (v[:, 1].max() + v[:, 1].min()) / 2, v[:, 2].min()])
    t = np.eye(4)
    t[:3, 3] = -c
    return t @ transform


def build(part_no: str, mesh: trimesh.Trimesh, material: str, cam_h: float | None = 500.0,
          merge_mm: float = 0.25, min_prob: float = 0.02, max_poses: int = 12,
          max_considered: int = 24) -> CadRef:
    if not mesh.is_watertight:
        raise ValueError(f"{part_no}: mesh is not watertight; volume and weight would be wrong")
    ref = CadRef(part_no, mesh, material, cam_h)
    transforms, probs = trimesh.poses.compute_stable_poses(mesh, n_samples=1)
    order = np.argsort(-probs)
    clusters: list[Pose] = []
    considered = 0
    for i in order:
        t = rest(mesh, transforms[i])
        p = float(probs[i])
        ref.all_poses.append((t, p))
        if p < 1e-4 or considered >= max_considered:
            continue  # tessellated round parts give hundreds of near-identical rolling poses: the likeliest suffice
        considered += 1
        v = trimesh.transform_points(mesh.vertices, t)
        mask, _ = silhouette(v, mesh.faces, GRID_MM, cam_h)
        o = Outline.from_mask(mask, GRID_MM)
        for c in clusters:
            if outline_distance(o, c.outline, coarse_only=False).score < merge_mm:
                c.prob += p
                break
        else:
            clusters.append(Pose(t, p, o))
    clusters.sort(key=lambda c: -c.prob)
    kept = [c for c in clusters if c.prob >= min_prob][:max_poses]
    ref.poses = kept or clusters[:1]
    return ref


def refit_in_place(ref: CadRef, pose: Pose, m: Match, meas: Outline) -> Match:
    """Re-render the CAD in the orientation found by `m`, at the spot on the panel where the part was
    measured, so the plain lens's perspective (tall parts look bigger off-centre) is the same on both sides."""
    if ref.cam_h is None or meas.table_xy is None:
        return m
    v = trimesh.transform_points(ref.mesh.vertices, pose.transform)
    a = np.deg2rad(-m.angle)
    rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    v[:, :2] = v[:, :2] @ rot.T
    if m.mirror:
        v[:, 0] *= -1
    for _ in range(2):  # put the silhouette's area centroid where the measured one is
        mask, lo = silhouette(v, ref.mesh.faces, GRID_MM, ref.cam_h)
        ys, xs = np.nonzero(mask)
        c = lo + np.array([xs.mean(), ys.mean()]) * GRID_MM
        v[:, :2] += meas.table_xy - c
    mask, _ = silhouette(v, ref.mesh.faces, GRID_MM, ref.cam_h)
    r = aligned_distance(meas, Outline.from_mask(mask, GRID_MM))
    return Match(r.score, (m.angle + r.angle) % 360, m.mirror, r.max_mm, min(r.outer, m.outer) if r.score <= m.score + 1.0 else r.outer)
