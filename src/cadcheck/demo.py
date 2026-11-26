"""Live demo: put a part on the (simulated) station, say which part the sheet names, get the verdict in seconds.

The CAD library is built once and cached (out/library.pkl), so each check takes well under a second.
"""
from __future__ import annotations

import os
import pickle
import time

import numpy as np

from .cad import build
from .catalog import library
from .gate import Thresholds, decide, score_library
from .match import outline_distance
from .measure import outline_from_image
from .report import overlay
from .station import StationConfig, shoot

CACHE = "out/library.pkl"
SCENES = [  # (on the station, sheet says, what the audience should see)
    ("SH-101", "SH-101", "right part"),
    ("SH-102", "SH-101", "twin: step 3 mm longer"),
    ("SH-103", "SH-101", "twin: diameter 1 mm larger"),
    ("SH-101A", "SH-101", "aluminium copy"),
    ("FL-202", "FL-201", "twin: 6 holes instead of 4"),
    ("BR-403", "BR-401", "mirror-image bracket"),
]
COLOR = {"OK": "\033[32m", "HOLD": "\033[33m", "STOP": "\033[31m"}


def load_library():
    if os.path.exists(CACHE):
        with open(CACHE, "rb") as f:
            return pickle.load(f)
    t = time.time()
    refs = {s.part_no: build(s.part_no, s.mesh, s.material) for s in library()}
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "wb") as f:
        pickle.dump(refs, f)
    print(f"built CAD library once ({len(refs)} parts, {time.time() - t:.0f} s), cached in {CACHE}")
    return refs


def thresholds() -> Thresholds:
    import json
    p = "out/results.json"
    return Thresholds(**json.load(open(p))["thresholds"]) if os.path.exists(p) else Thresholds(outline_ok_mm=0.52)


def check(on_station: str, sheet: str, refs, th, rng, picture: str | None = None, color: bool = True):
    s = shoot(refs[on_station], StationConfig(), rng)
    t = time.perf_counter()
    o, _ = outline_from_image(s.image, s.mm_per_px_est)
    ev = score_library(s.weight_g, o, list(refs.values()))
    d = decide(sheet, ev, refs, th)
    secs = time.perf_counter() - t
    if picture:
        pose, m = min(((p, outline_distance(o, p.outline)) for p in refs[sheet].poses), key=lambda x: x[1].score)
        overlay(o, pose.outline, m, width=520).save(picture)
    c0, c1 = (COLOR[d.verdict], "\033[0m") if color else ("", "")
    print(f"{c0}{d.verdict:<4}{c1}  sheet {sheet:<8} station {on_station:<8} weight {s.weight_g:7.1f} g (CAD {refs[sheet].weight_g:6.1f})"
          f"  outline {d.outline_mm:5.2f} mm  {secs:.2f} s")
    for r in d.reasons:
        print("      -", r)
    return d


def main(on_station: str | None = None, sheet: str | None = None, pictures: str | None = None, seed: int = 3):
    refs = load_library()
    th = thresholds()
    rng = np.random.default_rng(seed)
    scenes = [(on_station, sheet or on_station, "")] if on_station else SCENES
    for i, (a, b, label) in enumerate(scenes):
        if label:
            print(f"\n[{i + 1}] {label}")
        pic = os.path.join(pictures, f"{i + 1}_{a}_as_{b}.png") if pictures else None
        if pictures:
            os.makedirs(pictures, exist_ok=True)
        check(a, b, refs, th, rng, pic)
