"""Command line.

  cadcheck bench  [--cal 12 --test 20]          simulated benchmark -> out/results.json
  cadcheck demo [--part SH-102 --sheet SH-101] [--pictures out/demo]   live demo, < 1 s per check
  cadcheck station [--sim realistic|clean] | [--cad-dir cad/ --cam-h 500 --camera camera.json]   worker screen
  cadcheck report out/results.json out/report.html
  cadcheck marker [--mm 40]                       printable ArUco marker sheet (A4, print at 100%)
  cadcheck check  --cad part.step --photo shot.jpg --marker-mm 40 --weight 412.3 --cam-h 500 [--library dir --picture out.png]
  cadcheck session <folder> --cad-dir cad/ --cam-h 500 [--calibrate 10 --camera camera.json]   score a lab session
  cadcheck calib-sheet / cadcheck calib photos/*.jpg --out camera.json             lens calibration
                  real photo on the backlight panel (Level B). CAD and photos stay on the lab PC.
"""
from __future__ import annotations

import argparse
import glob
import os
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cadcheck")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bench"); b.add_argument("--cal", type=int, default=12); b.add_argument("--test", type=int, default=20)
    b.add_argument("--out", default=None, help="default out/results.json (out/results_cad_<condition>.json with --cad-dir)")
    b.add_argument("--cad-dir", help="simulate the station with this folder of real CAD files instead of the invented parts")
    b.add_argument("--cam-h", type=float, default=500.0)
    b.add_argument("--condition", default="clean", choices=["clean", "realistic", "realistic_calibrated", "realistic_twoshot"],
                   help="clean simulation, or realistic photos (glare, burrs, chamfers, dust, oil, JPEG, paper marker, "
                        "lens distortion) without / with checkerboard lens calibration")
    dm = sub.add_parser("demo", help="live demo on the simulated station")
    dm.add_argument("--part", help="part placed on the station (default: run the 6 showcase scenes)")
    dm.add_argument("--sheet", help="part number on the instruction sheet (default: same as --part)")
    dm.add_argument("--pictures", help="folder to save overlay pictures")
    dm.add_argument("--seed", type=int, default=3)
    mk = sub.add_parser("marker", help="printable A4 sheet with an ArUco marker of exact size")
    mk.add_argument("--out", default="marker_40mm.png"); mk.add_argument("--mm", type=float, default=40.0)
    cs = sub.add_parser("calib-sheet", help="printable checkerboard for lens calibration")
    cs.add_argument("--out", default="checkerboard_15mm.png"); cs.add_argument("--square-mm", type=float, default=15.0)
    ca = sub.add_parser("calib", help="lens calibration from 10-20 checkerboard photos")
    ca.add_argument("photos", nargs="+"); ca.add_argument("--out", default="camera.json")
    ca.add_argument("--square-mm", type=float, default=15.0)
    se = sub.add_parser("session", help="score a folder of real photos (Level B)")
    se.add_argument("folder"); se.add_argument("--cad-dir", required=True)
    se.add_argument("--marker-mm", type=float, default=40.0); se.add_argument("--cam-h", type=float, required=True,
                    help="camera lens to panel surface, mm (measure with a tape)")
    se.add_argument("--calibrate", type=int, default=0, help="use the first N shots (right parts) to set the outline limit")
    se.add_argument("--camera", help="camera.json from 'cadcheck calib' (lens distortion correction)")
    st = sub.add_parser("station", help="worker screen (local web app) at http://localhost:8765")
    st.add_argument("--sim", default="realistic", choices=["realistic", "clean"], help="simulated station (default)")
    st.add_argument("--cad-dir", help="real station: folder of CAD files (part_no.step/.stl)")
    st.add_argument("--cam-h", type=float, default=500.0); st.add_argument("--camera"); st.add_argument("--marker-mm", type=float, default=40.0)
    st.add_argument("--port", type=int, default=8765)
    st.add_argument("--camera-index", help="live station: USB camera number (0, 1, …) or 'fake' for the test camera")
    st.add_argument("--scale-port", help="live station: serial port of an A&D-style scale (e.g. COM3, /dev/ttyUSB0)")
    st.add_argument("--settle", type=float, default=0.6, help="seconds to wait after switching the panel before a photo")
    st.add_argument("--lan", action="store_true", help="let the backlight tablet on the same network reach /panel")
    st.add_argument("--random", action="store_true", help="simulation: a fresh random photo every check (default: repeatable demo)")
    st.add_argument("--seed", type=int, default=None, help="simulation: demo seed (default: the rehearsed one)")
    st.add_argument("--sim-cad", action="store_true", help="with --cad-dir: simulated photos of those real CAD parts (no camera)")
    we = sub.add_parser("weights", help="CAD weights, weight range and which scale can tell the parts apart")
    we.add_argument("--cad-dir", required=True); we.add_argument("--measured", help="CSV part_no,weight_g of real weighings")
    we.add_argument("--out", default="out/weights.csv")
    lk = sub.add_parser("link", help="weight-only link for Fuke's recognition: local HTTP POST /check")
    lk.add_argument("--cad-dir", required=True); lk.add_argument("--step-g", type=float, default=10.0, help="scale step (M20K: 10)")
    lk.add_argument("--scale-port", help="serial port of the scale (e.g. COM3); else weight_g must be sent")
    lk.add_argument("--port", type=int, default=8770); lk.add_argument("--lan", action="store_true", help="accept calls from other PCs")
    wg = sub.add_parser("weigh", help="one weight-only check: sheet part vs recognized part vs scale")
    wg.add_argument("--cad-dir", required=True); wg.add_argument("--sheet", required=True); wg.add_argument("--recognized")
    wg.add_argument("--weight", type=float); wg.add_argument("--scale-port"); wg.add_argument("--step-g", type=float, default=10.0)
    ma = sub.add_parser("materials", help="material per part number from the instruction-sheet PDFs (local)")
    ma.add_argument("--pdf", required=True, help="a PDF or a folder of PDFs"); ma.add_argument("--cad-dir", required=True)
    ma.add_argument("--write", action="store_true", help="save <cad-dir>/materials.csv")
    sc_ = sub.add_parser("screen", help="no printer: full-screen marker / black / checkerboard images for a tablet")
    sc_.add_argument("--w", type=int, required=True, help="screen width in pixels"); sc_.add_argument("--h", type=int, required=True)
    sc_.add_argument("--out-dir", default="out/screen")
    cp = sub.add_parser("compare", help="overlap-ranking method (team's other approach) vs CAD check, same photos")
    cp.add_argument("--per-part", type=int, default=48); cp.add_argument("--dirs", type=int, default=300)
    cp.add_argument("--out", default="out/compare.json")
    rm = sub.add_parser("riskmap", help="look-alike risk map from CAD alone (which pairs could be confused)")
    rm.add_argument("--cad-dir"); rm.add_argument("--cam-h", type=float, default=500.0)
    rm.add_argument("--random", type=int, default=0, help="demo only: add N random invented parts")
    rm.add_argument("--out", default="out/riskmap.html")
    rm.add_argument("--spin", action="store_true", help="map for the hand-spun camera + AI judge (cad-match) + weight link")
    rm.add_argument("--step-g", type=float, default=10.0, help="--spin: scale step in g (M20K: 10)")
    sc = sub.add_parser("scale", help="time a check against a large random CAD library (weight-first vs all)")
    sc.add_argument("--n", type=int, default=200); sc.add_argument("--out", default="out/scale.json")
    r = sub.add_parser("report"); r.add_argument("results"); r.add_argument("html")
    r.add_argument("--extra", nargs="*", default=[], help="more results files (other station conditions) to compare")
    c = sub.add_parser("check")
    c.add_argument("--cad", required=True, help="expected part's CAD (STEP/STP/IGES/STL)")
    c.add_argument("--material", default="steel")
    c.add_argument("--photo", required=True); c.add_argument("--marker-mm", type=float, required=True)
    c.add_argument("--weight", type=float, required=True)
    c.add_argument("--library", help="folder of other CAD files (part_no.step/.stl) to check for near-twins")
    c.add_argument("--cam-h", type=float, required=True, help="camera lens to panel surface, mm")
    c.add_argument("--picture", help="save the overlay picture here (PNG)")
    c.add_argument("--camera", help="camera.json from 'cadcheck calib' (lens distortion correction)")
    c.add_argument("--photo-off", help="same scene with the panel switched off: removes glare")
    a = ap.parse_args(argv)

    if a.cmd == "bench":
        from .experiment import main as bench
        out = a.out or (f"out/results_cad_{a.condition}.json" if a.cad_dir else
                        ("out/results.json" if a.condition == "clean" else f"out/results_{a.condition}.json"))
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        res = bench(a.cal, a.test, cam_h=a.cam_h, out_json=out, condition=a.condition, cad_dir=a.cad_dir)
        if a.cad_dir:  # anonymous totals only: part numbers stay in the results file
            sm = res["summary"]
            g, il, iu = sm["genuine"], sm["impostor_library"], sm["impostor_unknown"]
            print(f"{len(res['library'])} real CAD parts, simulated {a.condition} photos, {res['n_test_shots']} test photos "
                  f"({res['failed_shots']} unreadable), field {res['config']['mm_per_px']} mm/px")
            print(f"right part:  OK {g['OK']}  HOLD {g['HOLD']}  STOP {g['STOP']}  (of {g['n']})")
            print(f"wrong part:  OK {il['OK']}  HOLD {il['HOLD']}  STOP {il['STOP']}  (of {il['n']})  <- OK must be 0")
            print(f"wrong part, its CAD missing from the folder:  OK {iu['OK']}  HOLD {iu['HOLD']}  STOP {iu['STOP']}")
            print(f"time per check: {res['seconds_per_part']['mean']} s; thresholds {res['thresholds']}; wrote {out}")
        else:
            print({k: res[k] for k in ("thresholds", "summary", "seconds_per_part")})
    elif a.cmd == "demo":
        from .demo import main as demo
        demo(a.part, a.sheet, a.pictures, a.seed)
    elif a.cmd == "marker":
        from .measure import marker_sheet
        marker_sheet(a.out, a.mm)
        print(f"wrote {a.out}: print at 100% and check the 100 mm ruler")
    elif a.cmd == "calib-sheet":
        from .calib import checkerboard_sheet
        checkerboard_sheet(a.out, square_mm=a.square_mm)
        print(f"wrote {a.out}: print at 100%, glue or tape it flat on card")
    elif a.cmd == "calib":
        import cv2
        from .calib import calibrate, save
        imgs = [g for g in (cv2.imread(p, cv2.IMREAD_GRAYSCALE) for p in a.photos) if g is not None]
        cam = calibrate(imgs, (9, 6), a.square_mm)
        save(cam, a.out)
        print(f"wrote {a.out}: {cam['views']} photos used, reprojection error {cam['rms_px']:.2f} px, k1 {cam['dist'][0]:+.3f}")
        if cam["rms_px"] > 1.0:
            print("warning: error above 1 px; retake with a flat, sharp board filling more of the picture")
    elif a.cmd == "session":
        from .session import run
        run(a.folder, a.cad_dir, a.marker_mm, a.cam_h, a.calibrate, camera=a.camera)
    elif a.cmd == "station":
        from .station_app import Station, serve
        from .station_app import DEMO_SEED
        seed = None if a.random else (a.seed if a.seed is not None else DEMO_SEED)
        serve(Station(a.sim, a.cad_dir, a.cam_h, a.camera, a.marker_mm, seed, a.camera_index, a.scale_port, a.settle,
                      sim_cad=a.sim_cad),
              a.port, "0.0.0.0" if a.lan else "127.0.0.1")
    elif a.cmd == "compare":
        from .baseline import main as compare
        compare(a.per_part, a.dirs, a.out)
    elif a.cmd == "riskmap":
        if a.spin:
            from .riskmap import spin_main
            spin_main(a.cad_dir, a.cam_h, a.step_g, os.path.dirname(a.out) or "out", a.random)
        else:
            from .riskmap import main as riskmap
            riskmap(a.cad_dir, a.cam_h, a.out, a.out.replace(".html", ".csv"), a.random)
    elif a.cmd == "weights":
        from .weights import main as weights
        weights(a.cad_dir, a.measured, a.out)
    elif a.cmd == "link":
        from .link import WeightLink, serve
        serve(WeightLink(a.cad_dir, a.step_g, a.scale_port), a.port, "0.0.0.0" if a.lan else "127.0.0.1")
    elif a.cmd == "weigh":
        import json as _json
        from .link import WeightLink
        r = WeightLink(a.cad_dir, a.step_g, a.scale_port).check(a.sheet, a.recognized, a.weight)
        print(f"{r['verdict']}  " + " | ".join(r["reasons"]))
        print(_json.dumps({k: r[k] for k in ("weight_g", "expected_g", "tolerance_g", "deviation_g")}))
    elif a.cmd == "materials":
        from .materials import main as materials
        materials(a.pdf, a.cad_dir, a.write)
    elif a.cmd == "screen":
        from .screen import write as screen
        screen(a.w, a.h, a.out_dir)
    elif a.cmd == "scale":
        from .scale import main as scale
        scale(a.n, out=a.out)
    elif a.cmd == "report":
        from .report import write
        write(a.results, a.html, a.extra)
        print("wrote", a.html)
    elif a.cmd == "check":
        from .cad import build
        from .gate import Thresholds, decide, score_library
        from .load import load_cad
        from .match import outline_distance
        from .session import CAD_EXT, measure_photo
        o, mk = measure_photo(a.photo, a.marker_mm, a.camera, a.photo_off)
        if mk.tilt > 0.02:
            print(f"warning: camera not square to the panel (marker sides differ {mk.tilt:.1%})")
        expected = os.path.splitext(os.path.basename(a.cad))[0]
        lib = {expected: build(expected, load_cad(a.cad), a.material, a.cam_h)}
        if a.library:
            for f in sorted(glob.glob(os.path.join(a.library, "*"))):
                n, ext = os.path.splitext(os.path.basename(f))
                if ext.lower() in CAD_EXT and n != expected:
                    lib[n] = build(n, load_cad(f), a.material, a.cam_h)
        ev = score_library(a.weight, o, list(lib.values()))
        d = decide(expected, ev, lib, Thresholds())
        print(f"{d.verdict}  {expected}  weight {d.weight_dev_g:+.1f} g (CAD {lib[expected].weight_g:.1f} g)  outline {d.outline_mm:.2f} mm  ({mk.mm_per_px:.4f} mm/px)")
        for x in d.reasons:
            print("  -", x)
        if a.picture:
            from .report import overlay
            pose, m = min(((p, outline_distance(o, p.outline)) for p in lib[expected].poses), key=lambda x: x[1].score)
            overlay(o, pose.outline, m, width=520).save(a.picture)
            print("picture:", a.picture)

if __name__ == "__main__":
    main()
