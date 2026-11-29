"""Score a lab session of REAL photos (Level B).

Folder layout (stays on the lab PC, never in the repo):
  <session>/shots.csv     photo,sheet,weight_g,true_part[,photo_off]   (true_part = what is really on the panel;
                          photo_off = same scene with the panel switched off, for glare removal)
  <session>/photos/...    backlight photos with the ArUco marker in view
  <cad-dir>/<part_no>.step|.stp|.stl                          one CAD per part number
  <cad-dir>/materials.csv part_no,material   (optional; default steel)

Every shot is checked as the sheet says (genuine if sheet == true_part) and also as if the sheet named
each other CAD (impostor trials). Prints anonymous totals only; writes details to <session>/out/.
"""
from __future__ import annotations

import csv
import glob
import json
import os
import pickle

import cv2
import numpy as np

from .cad import build
from .gate import Evidence, Thresholds, decide, score_library
from .load import load_cad
from .match import outline_distance
from .measure import find_marker, outline_from_image

CAD_EXT = (".step", ".stp", ".stl", ".obj", ".ply")


def load_library(cad_dir: str, cam_h: float, cache: str):
    if os.path.exists(cache):
        with open(cache, "rb") as f:
            lib = pickle.load(f)
        if all(r.cam_h == cam_h for r in lib.values()):
            return lib
    mats = {}
    mp = os.path.join(cad_dir, "materials.csv")
    if os.path.exists(mp):
        with open(mp, newline="", encoding="utf-8") as f:
            mats = {r["part_no"]: r["material"] for r in csv.DictReader(f)}
    lib = {}
    for path in sorted(glob.glob(os.path.join(cad_dir, "*"))):
        pn, ext = os.path.splitext(os.path.basename(path))
        if ext.lower() in CAD_EXT:
            lib[pn] = build(pn, load_cad(path), mats.get(pn, "steel"), cam_h)
    if not lib:
        raise SystemExit(f"no CAD files in {cad_dir}")
    with open(cache, "wb") as f:
        pickle.dump(lib, f)
    return lib


def measure_arrays(gray, off, marker_mm: float, camera: str | dict | None = None):
    """Greyscale photo (+ optional panel-off photo) -> outline. Same steps as measure_photo, from memory."""
    if camera:
        from .calib import load, undistort
        cam = load(camera) if isinstance(camera, str) else camera
        gray = undistort(gray, cam)
        off = undistort(off, cam) if off is not None else None
    from .measure import panel_light
    mk = find_marker(gray, marker_mm)
    ign = mk.ignore_mask(gray.shape)
    o, mask = outline_from_image(panel_light(gray, off) if off is not None else gray, mk.mm_per_px, ignore=ign)
    return o, mk


def measure_photo(path: str, marker_mm: float, camera: str | dict | None = None, off_path: str | None = None):
    """off_path: the same scene with the panel switched off (two-shot glare removal), optional."""
    gray = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise ValueError(f"cannot read {path}")
    off = None
    if off_path:
        off = cv2.imread(off_path, cv2.IMREAD_GRAYSCALE)
        if off is None or off.shape != gray.shape:
            raise ValueError(f"cannot use panel-off photo {off_path}")
    if camera:
        from .calib import load, undistort
        cam = load(camera) if isinstance(camera, str) else camera
        gray = undistort(gray, cam)
        off = undistort(off, cam) if off is not None else None
    from .measure import panel_light
    mk = find_marker(gray, marker_mm)
    ign = mk.ignore_mask(gray.shape)
    o, mask = outline_from_image(panel_light(gray, off) if off is not None else gray, mk.mm_per_px, ignore=ign)
    from scipy import ndimage
    if (ndimage.binary_dilation(mask, iterations=10) & ign).any():
        print(f"warning {os.path.basename(path)}: part is close to the marker; move the marker further away")
    return o, mk


def run(session: str, cad_dir: str, marker_mm: float, cam_h: float, calibrate_n: int = 0, pictures: bool = True,
        camera: str | None = None):
    out = os.path.join(session, "out")
    os.makedirs(out, exist_ok=True)
    lib = load_library(cad_dir, cam_h, os.path.join(out, "library.pkl"))
    with open(os.path.join(session, "shots.csv"), newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    shots = []
    for r in rows:
        try:
            off = os.path.join(session, r["photo_off"]) if r.get("photo_off") else None
            o, mk = measure_photo(os.path.join(session, r["photo"]), marker_mm, camera, off)
        except ValueError as e:
            print(f"skip {r['photo']}: {e}")
            continue
        ev = score_library(float(r["weight_g"]), o, list(lib.values()))
        shots.append({"row": r, "ev": ev, "tilt": mk.tilt, "mmpp": mk.mm_per_px})
        if mk.tilt > 0.02:
            print(f"warning {r['photo']}: camera not square to the panel (marker sides differ {mk.tilt:.1%})")
    th = Thresholds()
    if calibrate_n:
        gen = [s["ev"].fit(s["row"]["true_part"]).score for s in shots[:calibrate_n] if s["row"]["true_part"] in lib]
        if gen:
            th.outline_ok_mm = round(max(0.3, float(np.percentile(gen, 99)) * 1.25), 2)
        shots = shots[calibrate_n:]
        print(f"calibrated on {len(gen)} shots: outline OK limit {th.outline_ok_mm} mm (test on the remaining {len(shots)})")
    trials = []
    for k, s in enumerate(shots):
        r, ev = s["row"], s["ev"]
        true = r.get("true_part") or r["sheet"]
        for claim in lib:
            d = decide(claim, ev, lib, th)
            trials.append({"photo": r["photo"], "true_part": true, "claimed": claim,
                           "kind": "genuine" if claim == true else "impostor", "listed_sheet": claim == r["sheet"],
                           "verdict": d.verdict, "weight_dev_g": round(d.weight_dev_g, 2), "outline_mm": round(d.outline_mm, 3),
                           "reasons": d.reasons})
        if pictures and r["sheet"] in lib:
            from .report import overlay
            pose, m = min(((p, outline_distance(ev.outline, p.outline)) for p in lib[r["sheet"]].poses), key=lambda x: x[1].score)
            overlay(ev.outline, pose.outline, m, width=520).save(os.path.join(out, f"{k:03d}_{r['sheet']}.png"))
    summary = {}
    for kind in ("genuine", "impostor"):
        ts = [t for t in trials if t["kind"] == kind]
        summary[kind] = {"n": len(ts), **{v: sum(1 for t in ts if t["verdict"] == v) for v in ("OK", "HOLD", "STOP")}}
    gen = [t["outline_mm"] for t in trials if t["kind"] == "genuine"]
    summary["genuine_outline_mm"] = {"median": round(float(np.median(gen)), 3), "max": round(float(np.max(gen)), 3)} if gen else {}
    summary["thresholds"] = th.__dict__
    with open(os.path.join(out, "results.json"), "w") as f:
        json.dump({"summary": summary, "trials": trials}, f, indent=1)
    g, i = summary["genuine"], summary["impostor"]
    n = i["n"] or 1
    print(f"shots {len(shots)} · parts in library {len(lib)}")
    print(f"right part   : {g['OK']} OK · {g['HOLD']} HOLD · {g['STOP']} STOP  (of {g['n']})")
    print(f"wrong part   : {i['OK']} OK · {i['HOLD']} HOLD · {i['STOP']} STOP  (of {i['n']}; 95% bound on wrong-accept ≈ {300 / n:.1f}%)")
    if gen:
        print(f"outline fit of right parts: median {summary['genuine_outline_mm']['median']} mm, max {summary['genuine_outline_mm']['max']} mm")
    return summary
