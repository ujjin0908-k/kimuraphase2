"""CAD weights and the scale question, from the CAD folder alone (no photos).

  cadcheck weights --cad-dir <CAD> [--measured weights.csv]

- Weight of every part from CAD volume x density (steel unless <CAD>/materials.csv says otherwise).
- Which scale is needed: for every pair of parts, can the scale's reading tell them apart?
  A pair is told apart when the weight difference is larger than the scale's tolerance for the
  expected part: steps + oil/density spread (the same rule the station uses, gate.Thresholds).
    EK30KL  3 kg x 0.1 g  -> tolerance 0.6 g + 0.5 %   (station default)
    M20K   20 kg x 10 g   -> tolerance 10 g + 0.5 %
- --measured: a CSV `part_no,weight_g` (one row per weighing; repeats are averaged) of real parts,
  compared with their CAD weight. Large differences usually mean a different material.

Prints anonymous totals only; part numbers stay in the local CSV (default out/weights.csv).
"""
from __future__ import annotations

import csv
import glob
import itertools
import os
import time
from collections import defaultdict

from .cad import DENSITY
from .load import load_cad

CAD_EXT = (".step", ".stp", ".stl", ".obj", ".ply")
SCALES = {  # name: (capacity g, step g)
    "EK30KL (3 kg x 0.1 g)": (3000.0, 0.1),
    "M20K (20 kg x 10 g)": (20000.0, 10.0),
}
REL = 0.005  # material density spread + oil, as in gate.Thresholds


def tolerance(step_g: float, expected_g: float) -> float:
    """0.1 g scale: 0.6 g (oil + scale, the station default). Coarser scale: one step (a reading can be a
    whole step off). Plus 0.5 % of the weight for density spread."""
    return max(0.6, step_g) + REL * expected_g


def cad_weights(cad_dir: str) -> dict[str, tuple[float, str, tuple]]:
    mats = {}
    mp = os.path.join(cad_dir, "materials.csv")
    if os.path.exists(mp):
        with open(mp, newline="", encoding="utf-8") as f:
            mats = {r["part_no"]: r["material"] for r in csv.DictReader(f)}
    out = {}
    for path in sorted(glob.glob(os.path.join(cad_dir, "*"))):
        pn, ext = os.path.splitext(os.path.basename(path))
        if ext.lower() not in CAD_EXT:
            continue
        try:
            m = load_cad(path)
        except Exception as e:  # one broken file must not stop the rest
            print(f"skipped one file ({type(e).__name__}: {e})")
            continue
        mat = mats.get(pn, "steel")
        out[pn] = (float(m.volume) / 1000.0 * DENSITY[mat], mat, tuple(sorted(m.extents, reverse=True)))
    if not out:
        raise SystemExit(f"no CAD files in {cad_dir}")
    return out


def main(cad_dir: str, measured: str | None = None, out_csv: str = "out/weights.csv"):
    t0 = time.time()
    w = cad_weights(cad_dir)
    os.makedirs(os.path.dirname(out_csv) or ".", exist_ok=True)
    ws = sorted(v[0] for v in w.values())
    n = len(w)
    print(f"{n} parts loaded in {time.time() - t0:.0f} s (material: "
          f"{', '.join(f'{k} {c}' for k, c in sorted(_count(v[1] for v in w.values()).items()))})")
    print(f"CAD weight: lightest {ws[0]:.1f} g, median {ws[n // 2]:.1f} g, heaviest {ws[-1]:.1f} g")
    for name, (cap, _) in SCALES.items():
        over = sum(x > cap for x in ws)
        print(f"  over the {name} capacity: {over} parts")
    pairs = list(itertools.combinations(w, 2))
    print(f"{len(pairs)} pairs. Pairs the scale alone can NOT tell apart (weight difference within tolerance):")
    res = {}
    for name, (cap, step) in SCALES.items():
        close = [(a, b) for a, b in pairs if abs(w[a][0] - w[b][0]) <= tolerance(step, max(w[a][0], w[b][0]))]
        res[name] = set(close)
        print(f"  {name}: {len(close)} pairs")
    ek, m20 = res["EK30KL (3 kg x 0.1 g)"], res["M20K (20 kg x 10 g)"]
    print(f"  -> {len(m20 - ek)} pairs the 0.1 g scale separates but the 10 g scale does not")
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["part_no", "material", "cad_weight_g", "size_mm"])
        for pn, (g, mat, ext) in sorted(w.items(), key=lambda x: x[1][0]):
            wr.writerow([pn, mat, round(g, 1), " x ".join(f"{e:.1f}" for e in ext)])
    pc = out_csv.replace(".csv", "_pairs.csv")
    with open(pc, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["a", "b", "weight_a_g", "weight_b_g", "diff_g", "m20k_cannot", "ek30kl_cannot"])
        for a, b in sorted(m20 | ek, key=lambda p: abs(w[p[0]][0] - w[p[1]][0])):
            wr.writerow([a, b, round(w[a][0], 1), round(w[b][0], 1), round(abs(w[a][0] - w[b][0]), 1),
                         (a, b) in m20, (a, b) in ek])
    print(f"wrote {out_csv} and {pc} (part numbers: keep local)")
    if measured:
        compare_measured(w, measured, out_csv.replace(".csv", "_measured.csv"))


def compare_measured(w, measured: str, out_csv: str):
    reads = defaultdict(list)
    with open(measured, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            reads[r["part_no"].strip()].append(float(r["weight_g"]))
    rows, missing = [], 0
    for pn, gs in reads.items():
        if pn not in w:
            missing += 1
            continue
        m = sum(gs) / len(gs)
        cad = w[pn][0]
        rows.append((pn, len(gs), m, cad, m - cad, (m - cad) / cad * 100, max(gs) - min(gs)))
    print(f"\nMeasured vs CAD ({len(rows)} parts; {missing} part numbers not found in the CAD folder):")
    for i, (_, k, m, cad, d, pct, spread) in enumerate(rows, 1):
        flag = "" if abs(pct) < 2 else ("  <- check material" if abs(pct) > 20 else "  <- check")
        print(f"  part {i}: measured {m:.1f} g ({k}x, spread {spread:.1f} g), CAD {cad:.1f} g, "
              f"diff {d:+.1f} g ({pct:+.1f} %){flag}")
    if rows:
        ab = sorted(abs(r[5]) for r in rows)
        print(f"  median |diff| {ab[len(ab) // 2]:.2f} %, max {ab[-1]:.2f} %")
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["part_no", "weighings", "measured_g", "cad_g", "diff_g", "diff_pct", "spread_g"])
        for r in rows:
            wr.writerow([r[0], r[1], round(r[2], 2), round(r[3], 2), round(r[4], 2), round(r[5], 2), round(r[6], 2)])
    print(f"wrote {out_csv}")


def _count(xs):
    c = defaultdict(int)
    for x in xs:
        c[x] += 1
    return c
