import numpy as np
import pytest
import trimesh
import cv2

from cadcheck.cad import DENSITY, GRID_MM, build
from cadcheck.catalog import bracket, shaft
from cadcheck.gate import Evidence, Thresholds, decide
from cadcheck.match import Match, Outline, outline_distance
from cadcheck.measure import mm_per_px_from_aruco, outline_from_image
from cadcheck.raster import silhouette
from cadcheck.station import StationConfig, shoot


def lying_outline(mesh, angle_deg=0.0):
    t = trimesh.transformations.rotation_matrix(np.deg2rad(angle_deg), [0, 0, 1])
    v = trimesh.transform_points(mesh.vertices, t)
    v[:, 2] -= v[:, 2].min()
    m, _ = silhouette(v, mesh.faces, GRID_MM, cam_h=None)
    return Outline.from_mask(m, GRID_MM)


def test_weight_from_cad_volume():
    cyl = trimesh.creation.cylinder(radius=10, height=20, sections=256)
    ref = build("CYL", cyl, "steel", cam_h=None)
    assert ref.weight_g == pytest.approx(np.pi * 100 * 20 / 1000 * DENSITY["steel"], rel=0.002)


def test_same_part_any_rotation_matches():
    b = bracket([(-25, -10, 4), (25, -10, 4), (20, 12, 5)])
    a, r = lying_outline(b), lying_outline(b, 37)
    assert outline_distance(r, a).score <= 0.3


def test_hole_moved_5mm_is_far():
    a = lying_outline(bracket([(-25, -10, 4), (25, -10, 4), (20, 12, 5)]))
    b = lying_outline(bracket([(-20, -10, 4), (25, -10, 4), (20, 12, 5)]))
    assert outline_distance(b, a).score > 2.0


def test_step_shift_3mm_is_far():
    # shafts lie along X after a 90 deg turn
    turn = trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0])
    s1 = shaft([(15, 40), (10, 60), (8, 20)]); s1.apply_transform(turn)
    s2 = shaft([(15, 43), (10, 57), (8, 20)]); s2.apply_transform(turn)
    assert outline_distance(lying_outline(s2), lying_outline(s1)).score > 2.0


def test_mirror_image_is_indistinguishable_by_outline():
    holes = [(-25, -10, 4), (25, -10, 4), (20, 12, 5)]
    a = lying_outline(bracket(holes))
    m = lying_outline(bracket([(-x, y, r) for x, y, r in holes]))
    assert outline_distance(m, a).score <= 0.3          # flipped over, it looks the same
    assert outline_distance(m, a, allow_mirror=False).score > 2.0


def _lib():
    b1 = build("B1", bracket([(-25, -10, 4), (25, -10, 4)]), "steel", cam_h=None)
    b2 = build("B2", bracket([(-20, -10, 4), (25, -10, 4)]), "steel", cam_h=None)
    return {"B1": b1, "B2": b2}


def _ev(weight, fits):
    o = Outline.from_mask(np.ones((5, 5), bool), GRID_MM)
    return Evidence(weight, o, {k: Match(v, 0, False, v) for k, v in fits.items()})


def test_gate_ok_hold_stop():
    lib, th = _lib(), Thresholds()
    w = lib["B1"].weight_g
    assert decide("B1", _ev(w, {"B1": 0.2, "B2": 4.0}), lib, th).verdict == "OK"
    assert decide("B1", _ev(w, {"B1": 0.2, "B2": 0.3}), lib, th).verdict == "HOLD"   # twin fits too
    assert decide("B1", _ev(w, {"B1": 0.5, "B2": 4.0}), lib, th).verdict == "HOLD"   # unsure fit
    assert decide("B1", _ev(w, {"B1": 4.0, "B2": 0.2}), lib, th).verdict == "HOLD"   # outline off, weight fits
    assert decide("B1", _ev(w + 20, {"B1": 4.0, "B2": 0.2}), lib, th).verdict == "STOP"  # outline and weight off
    assert decide("B1", _ev(w * 0.5, {"B1": 0.2, "B2": 4.0}), lib, th).verdict == "STOP"  # wrong material


def test_simulated_photo_area_close_to_cad():
    ref = build("B1", bracket([(-25, -10, 4), (25, -10, 4)]), "steel", cam_h=500)
    shot = shoot(ref, StationConfig(), np.random.default_rng(0))
    o, _ = outline_from_image(shot.image, shot.mm_per_px_est)
    best = min(outline_distance(o, p.outline).score for p in ref.poses)
    assert best < 0.6


def test_aruco_scale():
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    marker = cv2.aruco.generateImageMarker(d, 0, 200)
    img = np.full((400, 400), 255, np.uint8)
    img[100:300, 100:300] = marker
    assert mm_per_px_from_aruco(img, 40.0) == pytest.approx(0.2, rel=0.02)


def test_odd_holes_alone_hold_not_stop():
    # glare can fake a hole: outer outline fits, holes differ -> HOLD, never STOP a right part
    lib, th = _lib(), Thresholds()
    o = Outline.from_mask(np.ones((5, 5), bool), GRID_MM)
    ev = Evidence(lib["B1"].weight_g, o, {"B1": Match(3.0, 0, False, 3.0, 0.2), "B2": Match(4.0, 0, False, 4.0, 4.0)})
    assert decide("B1", ev, lib, th).verdict == "HOLD"


def test_weight_first_gives_same_verdicts_as_matching_everything():
    from cadcheck.gate import score_library
    lib = _lib()
    b3 = build("B3", bracket([(-25, -10, 4), (25, -10, 4)]), "aluminium", cam_h=None)  # same shape, 1/3 weight
    lib["B3"] = b3
    o = lying_outline(bracket([(-25, -10, 4), (25, -10, 4)]))
    th = Thresholds()
    for claim in lib:
        lazy = score_library(lib["B1"].weight_g, o, list(lib.values()))
        eager = score_library(lib["B1"].weight_g, o, list(lib.values()), eager=True)
        assert decide(claim, lazy, lib, th).verdict == decide(claim, eager, lib, th).verdict
    lazy = score_library(lib["B1"].weight_g, o, list(lib.values()))
    decide("B1", lazy, lib, th)
    assert "B3" not in lazy.fits  # weight does not fit: never outline-matched


def test_panel_off_photo_cancels_glare():
    from cadcheck.measure import panel_light, part_mask
    on = np.full((300, 400), 225, np.uint8)
    on[100:200, 150:250] = 30
    on[130:150, 180:230] = 255          # saturated glare on the part's top: looks like a hole
    off = np.full((300, 400), 35, np.uint8)
    off[100:200, 150:250] = 30
    off[130:150, 180:230] = 255         # same glare with the panel off
    assert (part_mask(on) [130:150, 180:230]).mean() < 0.5      # one photo: glare reads as a hole
    assert (part_mask(panel_light(on, off))[130:150, 180:230]).all()  # difference: part is whole


def test_riskmap_rules_match_the_station():
    from cadcheck.riskmap import classify
    th = Thresholds(outline_ok_mm=0.4)
    assert classify(300.0, 2.6, 0.0, th)[0] == "STOP"     # aluminium copy: weight far off
    assert classify(9.2, 2.6, 3.0, th)[0] == "STOP"       # step 3 mm longer: outline and weight
    assert classify(0.0, 2.1, 4.3, th)[0] == "HOLD"       # hole moved, same weight: one check only
    assert classify(-2.2, 4.7, 0.0, th)[0] == "HOLD"      # blind hole: neither
    assert classify(-4.4, 2.6, 0.0, th)[0] == "HOLD"      # cross-hole: weight only, not far


def test_spinrisk_tiers():
    """Spin-camera risk map: size/proportion separates; same size -> scale tiers; same weight -> features or person."""
    import trimesh
    from cadcheck import spinrisk as sr
    def f(pn, mesh):
        return sr.features_from_mesh(pn, mesh, 60_000)
    shaft = trimesh.creation.cylinder(radius=10, height=80, sections=96)
    tube = trimesh.creation.annulus(r_min=6, r_max=10, height=80, sections=96)          # same outline, bored
    block = trimesh.creation.box((80, 40, 10))
    rows = [f("SHAFT", shaft), f("TUBE", tube), f("BLOCK", block)]
    assert rows[0]["round_about_axis"] == "long" and rows[1]["through_holes"] == 1
    pairs = {(p["a"], p["b"]): p for p in sr.build(rows, step_g=10)}
    assert ("SHAFT", "BLOCK") not in pairs and ("TUBE", "BLOCK") not in pairs     # shape tells them apart
    p = pairs[("SHAFT", "TUBE")]
    assert p["tier"] == "weight-stop" and any("through-holes" in c for c in p["check"])
    # same weight forced: the bore is the only difference -> ai-only, with the bore in the checklist
    rows[1]["weight_g"] = rows[0]["weight_g"] = 200.0
    p = sr.pair(rows[0], rows[1], 10)
    assert p["tier"] == "ai-only" and any("bore" in c for c in p["check"])
    twin = dict(rows[0], part="SHAFT2")
    assert sr.pair(rows[0], twin, 10)["tier"] == "person"
    text = sr.describe(sr.lookalikes([p], rows[:2])["TUBE"], measured_g=201)
    assert "SHAFT" in text and "scale reads 201 g" in text and "1 vs 0" in text           # written from TUBE's side
    s = sr.check_runs([p], [{"truth": "SHAFT", "answer": "TUBE"}, {"truth": "none", "answer": "SHAFT"},
                             {"truth": "TUBE", "answer": "TUBE"}])
    assert s["wrong_cad_for_cad"] == 1 and s["in_map"] == 1 and s["none_missed"] == 1
