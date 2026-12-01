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


def _close(m: trimesh.Trimesh, digits: int | None) -> trimesh.Trimesh:
    if digits is None:
        m.merge_vertices(merge_tex=True, merge_norm=True)
    else:  # STEP tessellators leave face seams a few micrometres apart: weld within 10^-digits mm
        m.merge_vertices(merge_tex=True, merge_norm=True, digits_vertex=digits)
    m.update_faces(m.nondegenerate_faces())
    m.update_faces(m.unique_faces())
    m.remove_unreferenced_vertices()
    trimesh.repair.fix_normals(m)
    return m


def _solid(m: trimesh.Trimesh) -> bool:
    """Closed AND encloses real volume (a patched triangle soup is 'closed' with volume ~0)."""
    return bool(m.is_watertight) and abs(m.volume) > 0.01 * m.convex_hull.volume


def load_cad(path: str) -> trimesh.Trimesh:
    ext = os.path.splitext(path)[1].lower()
    m = _close(_load_any(path, ext), None)
    for digits in (3, 2):  # 0.001 mm, then 0.01 mm
        if _solid(m):
            break
        m = _close(m, digits)
    if not _solid(m) and ext in BREP:
        try:  # second tessellator: gmsh meshes all faces with shared edges (closed by construction)
            g = _close(_step_gmsh(path), 3)
            if _solid(g):
                m = g
        except Exception:
            pass
    if not _solid(m):  # last resort: small holes only
        f = m.copy()
        trimesh.repair.fill_holes(f)
        if _solid(f):
            m = f
    if not _solid(m):
        raise ValueError(f"{os.path.basename(path)}: CAD mesh is not closed; export it again as a solid")
    if m.volume < 0:
        m.invert()
    return m
