"""Load a CAD file as a closed triangle mesh in millimetres.

STEP/IGES go through cascadio (OpenCascade), which hands back metres: scaled x1000 here.
If cascadio cannot load (e.g. its DLL is blocked by a Windows application control policy),
gmsh (also OpenCascade inside) reads the STEP instead and meshes it in millimetres.
STL/OBJ/PLY are taken as millimetres (the usual export). The mesh must be closed (watertight),
or volume and weight are wrong: we refuse rather than guess.
"""
from __future__ import annotations

import os

import trimesh

BREP = {".step", ".stp", ".iges", ".igs"}


def _step_gmsh(path: str) -> trimesh.Trimesh:
    import gmsh
    import numpy as np
    gmsh.initialize(readConfigFiles=False)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 36)  # ~10 degrees per segment on arcs
        gmsh.option.setNumber("Mesh.MeshSizeMax", 5.0)
        gmsh.option.setNumber("Mesh.Algorithm", 6)
        gmsh.model.occ.importShapes(path)
        gmsh.model.occ.synchronize()
        gmsh.model.mesh.generate(2)
        tags, xyz, _ = gmsh.model.mesh.getNodes()
        idx = {t: i for i, t in enumerate(tags)}
        _, _, faces = gmsh.model.mesh.getElements(2)
        tri = np.concatenate([f for f in faces]) if faces else np.zeros(0)
        tri = np.vectorize(idx.get)(tri.astype(np.int64)).reshape(-1, 3)
        return trimesh.Trimesh(np.asarray(xyz).reshape(-1, 3), tri, process=True)
    finally:
        gmsh.finalize()


def _load_any(path: str, ext: str) -> trimesh.Trimesh:
    if ext not in BREP:
        return trimesh.load(path, force="mesh")
    try:
        m = trimesh.load(path, force="mesh")
        m.apply_scale(1000.0)  # cascadio -> glTF in metres
        return m
    except ImportError:  # cascadio DLL missing or blocked
        return _step_gmsh(path)


def load_cad(path: str) -> trimesh.Trimesh:
    ext = os.path.splitext(path)[1].lower()
    m = _load_any(path, ext)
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
