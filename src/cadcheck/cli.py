"""Command line.

  cadcheck bench  [--cal 12 --test 20]          simulated benchmark -> out/results.json
  cadcheck demo [--part SH-102 --sheet SH-101] [--pictures out/demo]   live demo, < 1 s per check
  cadcheck report out/results.json out/report.html
  cadcheck check  --cad part.stl --material steel --photo shot.png --marker-mm 40 --weight 412.3 [--library dir]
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
    b.add_argument("--out", default="out/results.json")
    dm = sub.add_parser("demo", help="live demo on the simulated station")
    dm.add_argument("--part", help="part placed on the station (default: run the 6 showcase scenes)")
    dm.add_argument("--sheet", help="part number on the instruction sheet (default: same as --part)")
    dm.add_argument("--pictures", help="folder to save overlay pictures")
    dm.add_argument("--seed", type=int, default=3)
    r = sub.add_parser("report"); r.add_argument("results"); r.add_argument("html")
    c = sub.add_parser("check")
    c.add_argument("--cad", required=True, help="expected part's CAD (STL/OBJ/PLY; STEP needs conversion)")
    c.add_argument("--material", default="steel")
    c.add_argument("--photo", required=True); c.add_argument("--marker-mm", type=float, required=True)
    c.add_argument("--weight", type=float, required=True)
    c.add_argument("--library", help="folder of other CAD files (name.stl) to check for near-twins")
    c.add_argument("--cam-h", type=float, default=500.0)
    a = ap.parse_args(argv)

    if a.cmd == "bench":
        from .experiment import main as bench
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        res = bench(a.cal, a.test, out_json=a.out)
        print({k: res[k] for k in ("thresholds", "summary", "seconds_per_part")})
    elif a.cmd == "demo":
        from .demo import main as demo
        demo(a.part, a.sheet, a.pictures, a.seed)
    elif a.cmd == "report":
        from .report import write
        write(a.results, a.html)
        print("wrote", a.html)
    elif a.cmd == "check":
        import cv2
        import trimesh
        from .cad import build
        from .gate import Thresholds, decide, score_library
        from .measure import mm_per_px_from_aruco, outline_from_image
        gray = cv2.imread(a.photo, cv2.IMREAD_GRAYSCALE)
        if gray is None:
            sys.exit(f"cannot read {a.photo}")
        mmpp = mm_per_px_from_aruco(gray, a.marker_mm)
        expected = os.path.splitext(os.path.basename(a.cad))[0]
        lib = {expected: build(expected, trimesh.load(a.cad, force="mesh"), a.material, a.cam_h)}
        if a.library:
            for f in sorted(glob.glob(os.path.join(a.library, "*.stl"))):
                n = os.path.splitext(os.path.basename(f))[0]
                if n != expected:
                    lib[n] = build(n, trimesh.load(f, force="mesh"), a.material, a.cam_h)
        o, _ = outline_from_image(gray, mmpp)
        ev = score_library(a.weight, o, list(lib.values()))
        d = decide(expected, ev, lib, Thresholds())
        print(f"{d.verdict}  {expected}  weight {d.weight_dev_g:+.1f} g  outline {d.outline_mm:.2f} mm")
        for x in d.reasons:
            print("  -", x)


if __name__ == "__main__":
    main()
