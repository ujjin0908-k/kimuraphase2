"""Level B path end to end on synthetic photos: paper ArUco marker on the panel, CAD from files."""
import csv
import os

import cv2
import numpy as np

from cadcheck.cad import build
from cadcheck.catalog import bracket
from cadcheck.load import load_cad
from cadcheck.measure import find_marker
from cadcheck.session import run
from cadcheck.station import StationConfig, shoot


def _with_marker(img: np.ndarray, mm_per_px: float, marker_mm: float = 40.0) -> np.ndarray:
    side = int(round(marker_mm / mm_per_px))
    mk = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), 0, side)
    paper = np.full((side + 2 * int(4 / mm_per_px),) * 2, 190, np.uint8)  # paper looks grey on a backlight
    b = int(4 / mm_per_px)
    paper[b:b + side, b:b + side] = np.where(mk > 0, 190, 20)
    out = img.copy()
    y0 = (img.shape[0] - paper.shape[0]) // 2  # left edge, middle: away from the part
    out[y0:y0 + paper.shape[0], 40:40 + paper.shape[1]] = paper
    return out


def test_load_cad_stl_roundtrip(tmp_path):
    m = bracket([(-25, -10, 4)])
    p = tmp_path / "B1.stl"
    m.export(p)
    assert abs(load_cad(str(p)).volume - m.volume) < 1e-3 * m.volume


def test_session_scores_real_like_photos(tmp_path):
    cad = tmp_path / "cad"; cad.mkdir()
    sess = tmp_path / "s"; (sess / "photos").mkdir(parents=True)
    parts = {"B1": bracket([(-25, -10, 4), (25, -10, 4)]), "B2": bracket([(-15, -10, 4), (25, -10, 4)])}
    for pn, m in parts.items():
        m.export(cad / f"{pn}.stl")
    cfg = StationConfig(size_px=(1600, 2400), place_sd_mm=2.0)
    rng = np.random.default_rng(0)
    rows = []
    for pn, m in parts.items():
        ref = build(pn, m, "steel", cfg.cam_h)
        for k in range(2):
            s = shoot(ref, cfg, rng)
            img = _with_marker(s.image, cfg.mm_per_px)
            name = f"photos/{pn}_{k}.jpg"
            cv2.imwrite(str(sess / name), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
            rows.append({"photo": name, "sheet": pn, "weight_g": f"{s.weight_g:.1f}", "true_part": pn})
    with open(sess / "shots.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["photo", "sheet", "weight_g", "true_part"]); w.writeheader(); w.writerows(rows)
    mk = find_marker(cv2.imread(str(sess / rows[0]["photo"]), 0), 40.0)
    assert abs(mk.mm_per_px - cfg.mm_per_px) / cfg.mm_per_px < 0.01
    summ = run(str(sess), str(cad), 40.0, cfg.cam_h, pictures=False)
    assert summ["impostor"]["OK"] == 0
    assert summ["genuine"]["STOP"] == 0
    assert summ["genuine"]["OK"] >= 3
    assert os.path.exists(sess / "out" / "results.json")


def test_frame_at_picture_edge_is_ignored():
    from cadcheck.measure import part_mask
    img = np.full((400, 600), 220, np.uint8)
    img[:, :60] = 15            # tablet frame along the left edge: big and dark
    img[150:250, 250:350] = 30  # the part
    m = part_mask(img)
    ys, xs = np.nonzero(m)
    assert xs.min() >= 245 and m.sum() < 12000


def test_lens_calibration_recovers_distortion():
    from cadcheck.calib import calibrate, undistort
    from cadcheck.experiment import synthetic_board_views
    from cadcheck.station import StationConfig, camera_matrix
    cfg = StationConfig(k1=-0.15, size_px=(1600, 2400))
    K, dist = camera_matrix(cfg)
    cam = calibrate(synthetic_board_views(K, dist, cfg.size_px, 8, 3, square_mm=10.0), (9, 6), 10.0)
    assert cam["rms_px"] < 0.5
    assert abs(cam["dist"][0] - (-0.15)) < 0.03
    assert abs(cam["K"][0][0] - K[0, 0]) / K[0, 0] < 0.02


def test_weight_link_rules(tmp_path, monkeypatch):
    from cadcheck.link import WeightLink
    monkeypatch.chdir(tmp_path)
    lk = WeightLink("", step_g=10.0, weights={"A": 401.2, "B": 406.0, "C": 900.0})
    assert lk.check("C", "C", 902.0)["verdict"] == "OK"            # fits, no other CAD near
    assert lk.check("A", "A", 402.0)["verdict"] == "HOLD"           # B's weight fits too
    assert lk.check("A", "B", 401.0)["verdict"] == "STOP"           # camera disagrees with the sheet
    assert lk.check("C", "C", 800.0)["verdict"] == "STOP"           # far off (> 5 x 14.5 g)
    assert lk.check("C", "C", 880.0)["verdict"] == "HOLD"           # off, not far
    assert lk.check("X", None, 100.0)["verdict"] == "HOLD"          # no CAD
    assert (tmp_path / "out" / "link_log.csv").exists()
