"""Load a CAD file as a closed triangle mesh in millimetres.

STEP/IGES go through cascadio (OpenCascade), which hands back metres: scaled x1000 here.
STL/OBJ/PLY are taken as millimetres (the usual export). The mesh must be closed (watertight),
or volume and weight are wrong: we refuse rather than guess.
"""
from __future__ import annotations

import os

import trimesh

BREP = {".step", ".stp", ".iges", ".igs"}


def load_cad(path: str) -> trimesh.Trimesh:
    ext = os.path.splitext(path)[1].lower()
    m = trimesh.load(path, force="mesh")
    if ext in BREP:
        m.apply_scale(1000.0)  # cascadio -> glTF in metres
    m.merge_vertices(merge_tex=True, merge_norm=True)
    m.remove_unreferenced_vertices()
    trimesh.repair.fix_normals(m)
    if not m.is_watertight:
        trimesh.repair.fill_holes(m)
    if not m.is_watertight:
        raise ValueError(f"{os.path.basename(path)}: CAD mesh is not closed; export it again as a solid")
    if m.volume < 0:
        m.invert()
    return m
