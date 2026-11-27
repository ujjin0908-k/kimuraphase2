"""How a check scales with the size of the CAD library: weight-first (lazy) vs matching every CAD (eager).

Builds N random machined parts (shafts, flanges, bushings, brackets; steel or aluminium) plus the demo
library, then times checks of demo parts against the whole library both ways.
"""
from __future__ import annotations

import json
import time
from multiprocessing import Pool

import numpy as np

from .cad import build
from .catalog import bracket, flange, library, shaft, tube

MATERIALS = ["steel", "steel", "steel", "aluminium", "stainless", "brass"]


def random_part(i: int):
    rng = np.random.default_rng(1000 + i)
    fam = i % 4
    if fam == 0:
        segs = [(float(rng.uniform(5, 25)), float(rng.uniform(10, 60))) for _ in range(int(rng.integers(2, 5)))]
        m = shaft(segs)
    elif fam == 1:
        m = flange(int(rng.integers(3, 9)), float(rng.uniform(3, 6)))
        m.apply_scale(float(rng.uniform(0.6, 1.2)))
    elif fam == 2:
        ro = float(rng.uniform(10, 30))
        m = tube(ro, float(rng.uniform(4, ro - 3)), float(rng.uniform(20, 80)))
    else:
        holes = [(float(rng.uniform(-30, 30)), float(rng.uniform(-15, 15)), float(rng.uniform(2.5, 5))) for _ in range(int(rng.integers(1, 4)))]
        m = bracket(holes)
        m.apply_scale([float(rng.uniform(0.6, 1.3)), float(rng.uniform(0.6, 1.3)), float(rng.uniform(0.5, 1.5))])
    return f"RND-{i:04d}", m, MATERIALS[int(rng.integers(len(MATERIALS)))]


def _build(i):
    pn, m, mat = random_part(i)
    try:
        return pn, build(pn, m, mat)
    except Exception:
        return pn, None


def main(n: int = 200, checks: int = 12, eager_checks: int = 4, out: str = "out/scale.json"):
    from .gate import Thresholds, decide, score_library
    from .measure import outline_from_image
    from .station import StationConfig, shoot
    t0 = time.time()
    with Pool(4) as pool:
        built = pool.map(_build, range(n))
    refs = {pn: r for pn, r in built if r is not None}
    demo = {s.part_no: build(s.part_no, s.mesh, s.material) for s in library()}
    refs.update(demo)
    print(f"library: {len(refs)} CADs ({len(refs) - len(demo)} random + {len(demo)} demo), built in {time.time() - t0:.0f} s")
    rng = np.random.default_rng(9)
    cfg, th = StationConfig(), Thresholds(outline_ok_mm=0.4)
    names = list(demo)
    res = {"n_cads": len(refs), "lazy": [], "eager": [], "verdicts_same": True}
    for k in range(checks):
        pn = names[k % len(names)]
        s = shoot(refs[pn], cfg, rng)
        o, _ = outline_from_image(s.image, s.mm_per_px_est)
        t = time.perf_counter()
        ev = score_library(s.weight_g, o, list(refs.values()))
        d1 = decide(pn, ev, refs, th)
        res["lazy"].append(time.perf_counter() - t)
        if k < eager_checks:
            t = time.perf_counter()
            ev2 = score_library(s.weight_g, o, list(refs.values()), eager=True)
            d2 = decide(pn, ev2, refs, th)
            res["eager"].append(time.perf_counter() - t)
            res["verdicts_same"] &= d1.verdict == d2.verdict
    summary = {"n_cads": len(refs), "lazy_mean_s": round(float(np.mean(res["lazy"])), 3),
               "lazy_max_s": round(float(np.max(res["lazy"])), 3),
               "eager_mean_s": round(float(np.mean(res["eager"])), 2), "verdicts_same": res["verdicts_same"]}
    with open(out, "w") as f:
        json.dump(summary, f, indent=1)
    print(summary)
    return summary
