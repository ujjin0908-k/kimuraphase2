"""Benchmark on the simulated station: calibrate thresholds, then test once on fresh shots.

Trials
- genuine:  part P on the station, sheet says P            -> should be OK (or HOLD), never STOP
- impostor: part P on the station, sheet says Q (Q != P)   -> must never be OK
  Two settings: 'library' (P's CAD is in the library, the normal case at Kimura) and
  'unknown' (P's CAD is missing from the library: only Q's CAD and the others are known).
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass

import numpy as np

from .cad import CadRef, build
from .catalog import PartSpec, library
from .gate import Evidence, Thresholds, decide, score_library
from .calib import undistort
from .measure import find_marker, outline_from_image, panel_light
from .station import StationConfig, shoot


@dataclass
class Trial:
    split: str
    true_part: str
    claimed: str
    kind: str          # genuine / impostor
    setting: str       # library / unknown
    twin: bool         # claimed part is the true part's designed near-twin (either direction)
    verdict: str
    weight_dev_g: float
    outline_mm: float
    reasons: list


def build_library(specs: list[PartSpec], cam_h: float) -> dict[str, CadRef]:
    return {s.part_no: build(s.part_no, s.mesh, s.material, cam_h) for s in specs}


def measure_shot(s, cfg: StationConfig, cam: dict | None):
    """Station photo -> outline, the same way a real photo is measured."""
    img = s.image
    off = s.image_off
    if cam is not None:
        img = undistort(img, cam)
        off = undistort(off, cam) if off is not None else None
    part_img = panel_light(img, off) if off is not None else img  # glare cancels in the difference
    if cfg.marker_mm:
        mk = find_marker(img, cfg.marker_mm)  # the marker is read on the panel-on photo
        o, _ = outline_from_image(part_img, mk.mm_per_px, ignore=mk.ignore_mask(img.shape))
        return o
    o, _ = outline_from_image(img, s.mm_per_px_est)
    return o


def collect(refs: dict[str, CadRef], n_per_part: int, cfg: StationConfig, seed: int, cam: dict | None = None):
    rng = np.random.default_rng(seed)
    shots = []
    t0, total = time.time(), len(refs) * n_per_part
    for k, (pn, ref) in enumerate(refs.items(), 1):
        if k % 5 == 0 or k == len(refs):
            print(f"  simulated photos: {k * n_per_part}/{total}, {time.time() - t0:.0f} s", flush=True)
        for _ in range(n_per_part):
            s = shoot(ref, cfg, rng)
            t = time.perf_counter()
            try:
                o = measure_shot(s, cfg, cam)
            except ValueError as e:  # no marker / no part: in the lab this is a retake; count it
                s.seconds = time.perf_counter() - t
                s.failed = str(e)
                shots.append((s, None))
                continue
            ev = score_library(s.weight_g, o, list(refs.values()))
            decide(s.true_part, ev, refs, Thresholds())  # the real path: the sheet names this part
            s.seconds = time.perf_counter() - t  # photo -> decision (outline fits only where needed)
            shots.append((s, ev))
    return shots


def is_twin(specs: dict[str, PartSpec], a: str, b: str) -> bool:
    if a not in specs or b not in specs:  # real CAD folder: no twin labels
        return False
    return specs[a].twin_of == b or specs[b].twin_of == a


def fit_field(cfg: StationConfig, refs: dict[str, CadRef]) -> StationConfig:
    """Real parts can be bigger than the demo field (160 x 240 mm at 0.1 mm/px): zoom out so the longest
    part fits in the free area (the marker takes the left ~60 mm), as a real camera would be set up."""
    longest = max(float(max(r.mesh.extents)) for r in refs.values())
    h, w = cfg.size_px
    need = longest * 1.25 / min(h, w - 600)  # free height / width in px at the demo scale
    if need > cfg.mm_per_px:
        cfg.mm_per_px = round(need, 4)
    return cfg


def run_trials(shots, refs, specs, th: Thresholds, split: str) -> list[Trial]:
    out = []
    for s, ev in shots:
        if ev is None:
            continue
        p = s.true_part
        for q in refs:
            kind = "genuine" if q == p else "impostor"
            settings = ["library"] if kind == "genuine" else ["library", "unknown"]
            for setting in settings:
                lib = refs if setting == "library" else {k: v for k, v in refs.items() if k != p}
                sub = Evidence(ev.weight_g, ev.outline, ev.fits, {k: v for k, v in ev.refs.items() if k in lib})
                d = decide(q, sub, lib, th)
                out.append(Trial(split, p, q, kind, setting, kind == "impostor" and is_twin(specs, p, q),
                                 d.verdict, d.weight_dev_g, d.outline_mm, d.reasons))
    return out


def calibrate(shots, refs, specs) -> Thresholds:
    """Outline limit from genuine fits (99th percentile x 1.25), then widen the rival margin / lower the
    limit until no impostor is accepted on the calibration shots. Calibrated on the normal setting
    (the wrong part's CAD is in the library); the 'unknown' setting is a stress test, reported as is."""
    gen = np.array([ev.fit(s.true_part).score for s, ev in shots if ev is not None])
    # typical fits set the limit; a few broken photos (glare, dust) must not drag it up: they go to HOLD
    ok = float(np.clip(max(np.percentile(gen, 90) * 1.25, np.median(gen) * 2.0), 0.3, 1.0))
    th = Thresholds(outline_ok_mm=round(ok, 2))
    for _ in range(20):
        trials = run_trials(shots, refs, specs, th, "calibration")
        bad = [t for t in trials if t.kind == "impostor" and t.setting == "library" and t.verdict == "OK"]
        if not bad:
            return th
        # an impostor got through: tighten the outline limit just below its fit, widen the rival margin
        worst = min(t.outline_mm for t in bad)
        th.outline_ok_mm = round(min(th.outline_ok_mm, worst * 0.8), 2)
        th.rival_margin_mm = round(th.rival_margin_mm * 1.5, 2)
    return th


def summarize(trials: list[Trial]) -> dict:
    def count(ts):
        c = {"OK": 0, "HOLD": 0, "STOP": 0}
        for t in ts:
            c[t.verdict] += 1
        return {"n": len(ts), **c}
    g = [t for t in trials if t.kind == "genuine"]
    il = [t for t in trials if t.kind == "impostor" and t.setting == "library"]
    iu = [t for t in trials if t.kind == "impostor" and t.setting == "unknown"]
    tw = [t for t in iu if t.twin]
    per_part = {}
    for pn in sorted({t.true_part for t in g}):
        per_part[pn] = count([t for t in g if t.true_part == pn])
    return {"genuine": count(g), "impostor_library": count(il), "impostor_unknown": count(iu),
            "impostor_unknown_twins": count(tw), "genuine_per_part": per_part}


CONDITIONS = {
    "clean": dict(),
    "realistic": dict(realistic=True, k1=-0.15, marker_mm=40.0, size_px=(1600, 2400)),
    "realistic_calibrated": dict(realistic=True, k1=-0.15, marker_mm=40.0, size_px=(1600, 2400)),
    "realistic_twoshot": dict(realistic=True, k1=-0.15, marker_mm=40.0, size_px=(1600, 2400), two_shot=True),
}


def main(n_cal: int = 12, n_test: int = 20, cam_h: float = 500.0, out_json: str | None = None,
         condition: str = "clean", refs=None, cad_dir: str | None = None) -> dict:
    t0 = time.time()
    if cad_dir:  # simulated station, real CAD folder (e.g. Kimura's STEP files): no invented parts
        import os
        from .session import load_library as load_real
        os.makedirs("out", exist_ok=True)
        refs = load_real(cad_dir, cam_h, os.path.join("out", "cad_library.pkl"))
        specs_l, specs = [], {}
    else:
        specs_l = library()
        specs = {s.part_no: s for s in specs_l}
        refs = refs or build_library(specs_l, cam_h)
    cfg = StationConfig(cam_h=cam_h, **CONDITIONS[condition])
    if cad_dir:
        cfg = fit_field(cfg, refs)
    cam = None
    if condition in ("realistic_calibrated", "realistic_twoshot"):
        cam = calibrated_camera(cfg)
    cal = collect(refs, n_cal, cfg, seed=11, cam=cam)
    th = calibrate(cal, refs, specs)
    test_shots = collect(refs, n_test, cfg, seed=2026, cam=cam)  # fresh shots, run once with frozen thresholds
    test = run_trials(test_shots, refs, specs, th, "test")
    secs = [s.seconds for s, _ in test_shots]
    failed = [getattr(s, "failed", None) for s, ev in test_shots if ev is None]
    result = {
        "condition": condition, "failed_shots": len(failed), "camera": cam,
        "config": asdict(cfg), "thresholds": asdict(th), "n_cal_shots": len(cal), "n_test_shots": len(test_shots),
        "summary": summarize(test),
        "seconds_per_part": {"mean": round(float(np.mean(secs)), 2), "max": round(float(np.max(secs)), 2)},
        "calibration_summary": summarize(run_trials(cal, refs, specs, th, "calibration")),
        "library": [{"part_no": s.part_no, "family": s.family, "material": s.material, "twin_of": s.twin_of,
                     "difference": s.difference, "weight_g": round(refs[s.part_no].weight_g, 1),
                     "poses": [round(p.prob, 3) for p in refs[s.part_no].poses]} for s in specs_l] or
                   [{"part_no": pn, "family": "", "material": r.material, "twin_of": None, "difference": "",
                     "weight_g": round(r.weight_g, 1), "poses": [round(p.prob, 3) for p in r.poses]}
                    for pn, r in refs.items()],
        "source": f"{len(refs)} CAD files (simulated photos)" if cad_dir else "invented parts",
        "trials": [asdict(t) for t in test],
        "seconds_total": round(time.time() - t0, 1),
    }
    if out_json:
        with open(out_json, "w") as f:
            json.dump(result, f, indent=1)
    return result


def calibrated_camera(cfg: StationConfig, n_views: int = 12, seed: int = 5) -> dict:
    """Calibrate the simulated lens exactly as in the lab: photos of a checkerboard, then calib.calibrate."""
    from .calib import calibrate as calib_fit
    from .calib import distort
    from .station import camera_matrix
    K, dist = camera_matrix(cfg)
    imgs = synthetic_board_views(K, dist, cfg.size_px, n_views, seed, square_mm=10.0)
    cam = calib_fit(imgs, (9, 6), 10.0)
    return cam


def synthetic_board_views(K, dist, size_px, n, seed, inner=(9, 6), square_mm=20.0):
    """Checkerboard photos at varied tilt/position, rendered through the lens model (for tests and the
    simulated calibration)."""
    import cv2
    from .calib import distort
    rng = np.random.default_rng(seed)
    h, w = size_px
    cols, rows = inner[0] + 1, inner[1] + 1
    sq = 40  # px per square on the flat board raster
    board = np.full(((rows + 2) * sq, (cols + 2) * sq), 255, np.uint8)
    for r in range(rows):
        for c in range(cols):
            if (r + c) % 2 == 0:
                board[(r + 1) * sq:(r + 2) * sq, (c + 1) * sq:(c + 2) * sq] = 0
    # board raster pixel -> board mm: (px - sq) / sq * square_mm, origin at the first inner corner - 1 square
    S = np.array([[sq / square_mm, 0, 2 * sq - sq], [0, sq / square_mm, 2 * sq - sq], [0, 0, 1]], np.float64)
    imgs = []
    while len(imgs) < n:
        rvec = rng.normal(0, 0.35, 3) * np.array([1, 1, 0.5])
        R, _ = cv2.Rodrigues(rvec)
        z = rng.uniform(380, 520)
        t = np.array([rng.uniform(-75, -25), rng.uniform(-50, -20), z])
        H = K @ np.column_stack([R[:, 0], R[:, 1], t])  # board mm (x,y,1) -> ideal image
        Hb = H @ np.linalg.inv(S)                          # board raster -> ideal image
        ideal = cv2.warpPerspective(board, Hb, (w, h), borderValue=255)
        imgs.append(distort(ideal, K, dist))
    return imgs
