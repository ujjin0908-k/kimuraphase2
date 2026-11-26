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
from .measure import outline_from_image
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


def collect(refs: dict[str, CadRef], n_per_part: int, cfg: StationConfig, seed: int):
    rng = np.random.default_rng(seed)
    shots = []
    for pn, ref in refs.items():
        for _ in range(n_per_part):
            s = shoot(ref, cfg, rng)
            t = time.perf_counter()
            o, _ = outline_from_image(s.image, s.mm_per_px_est)
            ev = score_library(s.weight_g, o, list(refs.values()))
            s.seconds = time.perf_counter() - t  # photo -> scores against the whole library
            shots.append((s, ev))
    return shots


def is_twin(specs: dict[str, PartSpec], a: str, b: str) -> bool:
    return specs[a].twin_of == b or specs[b].twin_of == a


def run_trials(shots, refs, specs, th: Thresholds, split: str) -> list[Trial]:
    out = []
    for s, ev in shots:
        p = s.true_part
        for q in refs:
            kind = "genuine" if q == p else "impostor"
            settings = ["library"] if kind == "genuine" else ["library", "unknown"]
            for setting in settings:
                lib = refs if setting == "library" else {k: v for k, v in refs.items() if k != p}
                d = decide(q, Evidence(ev.weight_g, ev.outline, {k: v for k, v in ev.fits.items() if k in lib}), lib, th)
                out.append(Trial(split, p, q, kind, setting, kind == "impostor" and is_twin(specs, p, q),
                                 d.verdict, d.weight_dev_g, d.outline_mm, d.reasons))
    return out


def calibrate(shots, refs, specs) -> Thresholds:
    """Outline limit from genuine fits (99th percentile x 1.25), then widen the rival margin / lower the
    limit until no impostor is accepted on the calibration shots. Calibrated on the normal setting
    (the wrong part's CAD is in the library); the 'unknown' setting is a stress test, reported as is."""
    gen = [ev.fits[s.true_part].score for s, ev in shots]
    th = Thresholds(outline_ok_mm=round(float(np.percentile(gen, 99)) * 1.25, 2))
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


def main(n_cal: int = 12, n_test: int = 20, cam_h: float = 500.0, out_json: str | None = None) -> dict:
    t0 = time.time()
    specs_l = library()
    specs = {s.part_no: s for s in specs_l}
    refs = build_library(specs_l, cam_h)
    cfg = StationConfig(cam_h=cam_h)
    cal = collect(refs, n_cal, cfg, seed=11)
    th = calibrate(cal, refs, specs)
    test_shots = collect(refs, n_test, cfg, seed=2026)  # fresh shots, run once with frozen thresholds
    test = run_trials(test_shots, refs, specs, th, "test")
    secs = [s.seconds for s, _ in test_shots]
    result = {
        "config": asdict(cfg), "thresholds": asdict(th), "n_cal_shots": len(cal), "n_test_shots": len(test_shots),
        "summary": summarize(test),
        "seconds_per_part": {"mean": round(float(np.mean(secs)), 2), "max": round(float(np.max(secs)), 2)},
        "calibration_summary": summarize(run_trials(cal, refs, specs, th, "calibration")),
        "library": [{"part_no": s.part_no, "family": s.family, "material": s.material, "twin_of": s.twin_of,
                     "difference": s.difference, "weight_g": round(refs[s.part_no].weight_g, 1),
                     "poses": [round(p.prob, 3) for p in refs[s.part_no].poses]} for s in specs_l],
        "trials": [asdict(t) for t in test],
        "seconds_total": round(time.time() - t0, 1),
    }
    if out_json:
        with open(out_json, "w") as f:
            json.dump(result, f, indent=1)
    return result
