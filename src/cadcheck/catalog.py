"""Synthetic CAD library for the demo: machined-part families with deliberate near-twins.

All parts are invented. They mimic what Kimura makes (turned shafts, flanges, bushings, brackets)
and the mix-ups the engineers asked about: same look, one step / hole / diameter / material different.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

SECTIONS = 96


@dataclass
class PartSpec:
    part_no: str
    family: str
    material: str
    twin_of: str | None   # the part it is easiest to confuse with
    difference: str       # human description of the difference
    mesh: trimesh.Trimesh


def _revolve(profile: list[tuple[float, float]]) -> trimesh.Trimesh:
    m = trimesh.creation.revolve(np.array(profile, float), sections=SECTIONS)
    m.fix_normals(multibody=False)  # skips body_count (scipy csgraph DLL can be blocked on Windows)
    return m


def shaft(segments: list[tuple[float, float]]) -> trimesh.Trimesh:
    """segments = [(radius, length), ...] along +Z, solid."""
    prof = [(0.0, 0.0)]
    z = 0.0
    for r, l in segments:
        prof += [(r, z), (r, z + l)]
        z += l
    prof.append((0.0, z))
    return _revolve(prof)


def tube(r_out: float, r_in: float, length: float) -> trimesh.Trimesh:
    return _revolve([(r_in, 0.0), (r_out, 0.0), (r_out, length), (r_in, length), (r_in, 0.0)])


def cyl(r: float, h: float, at: tuple[float, float, float], axis: str = "z") -> trimesh.Trimesh:
    c = trimesh.creation.cylinder(radius=r, height=h, sections=48)
    if axis == "x":
        c.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
    elif axis == "y":
        c.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    c.apply_translation(at)
    return c


def cut(m: trimesh.Trimesh, *tools: trimesh.Trimesh) -> trimesh.Trimesh:
    out = m
    for t in tools:
        out = out.difference(t, engine="manifold")
    return out


def flange(holes: int, hole_r: float, blind: bool = False) -> trimesh.Trimesh:
    disc = tube(50.0, 15.0, 15.0)
    tools = []
    for k in range(holes):
        a = 2 * np.pi * k / holes
        tools.append(cyl(hole_r, 40, (35 * np.cos(a), 35 * np.sin(a), 7.5)))
    if blind:  # blind hole from the top face, between bolt holes, depth 10
        a = np.pi / holes
        tools.append(cyl(3.0, 10.0, (25 * np.cos(a), 25 * np.sin(a), 15.0 - 5.0 + 0.001)))
    return cut(disc, *tools)


def bracket(holes: list[tuple[float, float, float]]) -> trimesh.Trimesh:
    plate = trimesh.creation.box(extents=(80.0, 50.0, 10.0))
    return cut(plate, *[cyl(r, 30, (x, y, 0)) for x, y, r in holes])


A1 = [(15, 40), (10, 60), (8, 20)]


def library() -> list[PartSpec]:
    a1 = shaft(A1)
    d_holes = [(-25, -10, 4), (25, -10, 4), (20, 12, 5)]
    return [
        PartSpec("SH-101", "stepped shaft", "steel", None, "reference shaft φ30/φ20/φ16", a1),
        PartSpec("SH-102", "stepped shaft", "steel", "SH-101", "first step 3 mm longer (43 vs 40 mm)", shaft([(15, 43), (10, 57), (8, 20)])),
        PartSpec("SH-103", "stepped shaft", "steel", "SH-101", "middle diameter 1 mm larger (φ21 vs φ20)", shaft([(15, 40), (10.5, 60), (8, 20)])),
        PartSpec("SH-101A", "stepped shaft", "aluminium", "SH-101", "same shape, aluminium instead of steel", shaft(A1)),
        PartSpec("SH-104", "stepped shaft", "steel", "SH-101", "φ6 cross-hole through the middle step", cut(a1, cyl(3, 40, (0, 0, 70), "x"))),
        PartSpec("FL-201", "flange", "steel", None, "reference flange φ100, 4×φ9 holes", flange(4, 4.5)),
        PartSpec("FL-202", "flange", "steel", "FL-201", "6 bolt holes instead of 4", flange(6, 4.5)),
        PartSpec("FL-203", "flange", "steel", "FL-201", "bolt holes φ11 instead of φ9", flange(4, 5.5)),
        PartSpec("FL-204", "flange", "steel", "FL-201", "extra blind hole φ6×10 on the top face", flange(4, 4.5, blind=True)),
        PartSpec("BU-301", "bushing", "steel", None, "reference bushing φ40/φ25 × 50", tube(20, 12.5, 50)),
        PartSpec("BU-302", "bushing", "steel", "BU-301", "bore 1 mm larger (φ26 vs φ25)", tube(20, 13, 50)),
        PartSpec("BR-401", "bracket", "steel", None, "reference bracket 80×50×10, 3 holes", bracket(d_holes)),
        PartSpec("BR-402", "bracket", "steel", "BR-401", "one hole moved 5 mm", bracket([(-20, -10, 4), (25, -10, 4), (20, 12, 5)])),
        PartSpec("BR-403", "bracket", "steel", "BR-401", "mirror image (left-hand version)", bracket([(x * -1, y, r) for x, y, r in d_holes])),
    ]
