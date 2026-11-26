"""Command line.

  cadcheck bench  [--cal 12 --test 20]          simulated benchmark -> out/results.json
  cadcheck demo [--part SH-102 --sheet SH-101] [--pictures out/demo]   live demo, < 1 s per check
  cadcheck report out/results.json out/report.html
  cadcheck marker [--mm 40]                       printable ArUco marker sheet (A4, print at 100%)
  cadcheck check  --cad part.step --photo shot.jpg --marker-mm 40 --weight 412.3 --cam-h 500 [--library dir --picture out.png]
  cadcheck session <folder> --cad-dir cad/ --cam-h 500 [--calibrate 10]   score a whole lab session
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
    mk = sub.add_parser("marker", help="printable A4 sheet with an ArUco marker of exact size")
    mk.add_argument("--out", default="marker_40mm.png"); mk.add_argument("--mm", type=float, default=40.0)
    se = sub.add_parser("session", help="score a folder of real photos (Level B)")
    se.add_argument("folder"); se.add_argument("--cad-dir", required=True)
    se.add_argument("--marker-mm", type=float, default=40.0); se.add_argument("--cam-h", type=float, required=True,
                    help="camera lens to panel surface, mm (measure with a tape)")
    se.add_argument("--calibrate", type=int, default=0, help="use the first N shots (right parts) to set the outline limit")
    r = sub.add_parser("report"); r.add_argument("results"); r.add_argument("html")
    c = sub.add_parser("check")
    c.add_argument("--cad", required=True, help="expected part's CAD (STEP/STP/IGES/STL)")
    c.add_argument("--material", default="steel")
    c.add_argument("--photo", required=True); c.add_argument("--marker-mm", type=float, required=True)
    c.add_argument("--weight", type=float, required=True)
    c.add_argument("--library", help="folder of other CAD files (part_no.step/.stl) to check for near-twins")
    c.add_argument("--cam-h", type=float, required=True, help="camera lens to panel surface, mm")
    c.add_argument("--picture", help="save the overlay picture here (PNG)")
    a = ap.parse_args(argv)

    if a.cmd == "bench":
        from .experiment import main as bench
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        res = bench(a.cal, a.test, out_json=a.out)
        print({k: res[k] for k in ("thresholds", "summary", "seconds_per_part")})
    elif a.cmd == "demo":
        from .demo import main as demo
        demo(a.part, a.sheet, a.pictures, a.seed)
    elif a.cmd == "marker":
        from .measure import marker_sheet
        marker_sheet(a.out, a.mm)
        print(f"wrote {a.out}: print at 100% and check the 100 mm ruler")
    elif a.cmd == "session":
        from .session import run
        run(a.folder, a.cad_dir, a.marker_mm, a.cam_h, a.calibrate)
    elif a.cmd == "report":
        from .report import write
        write(a.results, a.html)
        print("wrote", a.html)
    elif a.cmd == "check":
        from .cad import build
        from .gate import Thresholds, decide, score_library
        from .load import load_cad
        from .match import outline_distance
        from .session import CAD_EXT, measure_photo
        o, mk = measure_photo(a.photo, a.marker_mm)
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
