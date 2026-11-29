"""Recognition by silhouette overlap (a reimplementation of the team's other approach, from its description),
scored on the same simulated photos as the CAD check, so both can be compared on equal terms.

Method as described:
- CAD silhouettes of every part from N directions spread over a half sphere, orthographic.
- Each photo silhouette is compared with all of them; rotations and flips are tried; size is ignored
  (shapes are normalised); score = best overlap (IoU).
- Per part number, the overlap is averaged over the last K frames; parts are ranked by it; parts whose
  size is off by more than +-25% are removed. The top part is shown, with "?" if 1st - 2nd < 0.01.

Used as a check against the sheet: OK when the top part (without "?") is the sheet's part.
"""
from __future__ import annotations

import json
import time

import cv2
import numpy as np
import trimesh

from .raster import silhouette

CANVAS = 64          # normalised silhouette canvas (px)
SCALE = 18.0         # sqrt(area) maps to this many canvas px (size ignored)


def hemisphere(n: int) -> np.ndarray:
    """n directions spread evenly over the upper half sphere (Fibonacci)."""
    i = np.arange(n) + 0.5
    z = i / n                      # cos(polar) in (0, 1]
    phi = np.pi * (1 + 5 ** 0.5) * i
    r = np.sqrt(1 - z ** 2)
    return np.stack([r * np.cos(phi), r * np.sin(phi), z], 1)


def _normalise(mask: np.ndarray, angle_deg: float = 0.0, flip: bool = False) -> np.ndarray:
    """Centre on the area centroid, rotate so the main axis is horizontal (+angle), scale by sqrt(area)."""
    ys, xs = np.nonzero(mask)
    cx, cy = xs.mean(), ys.mean()
    cov = np.cov(np.stack([xs - cx, ys - cy]))
    ev, evec = np.linalg.eigh(cov)
    theta = np.degrees(np.arctan2(evec[1, 1], evec[0, 1]))
    s = SCALE / np.sqrt(len(xs))
    M = cv2.getRotationMatrix2D((float(cx), float(cy)), theta + angle_deg, s)
    M[:, 2] += np.array([CANVAS / 2 - cx, CANVAS / 2 - cy])
    out = cv2.warpAffine(mask.astype(np.uint8), M, (CANVAS, CANVAS), flags=cv2.INTER_NEAREST)
    if flip:
        out = out[:, ::-1]
    return out.astype(bool)


def _isotropic(mask: np.ndarray) -> bool:
    ys, xs = np.nonzero(mask)
    ev = np.linalg.eigvalsh(np.cov(np.stack([xs - xs.mean(), ys - ys.mean()])))
    return ev[1] / max(ev[0], 1e-9) < 1.3


def photo_variants(mask: np.ndarray) -> np.ndarray:
    """All orientations tried for one photo silhouette: flips x (main-axis angle, 180 deg) x fine turns;
    a full turn in 6-degree steps when the main axis is not defined (round parts)."""
    angles = np.arange(0, 360, 6.0) if _isotropic(mask) else np.concatenate([a + np.arange(-8, 9, 4.0) for a in (0, 180)])
    return np.stack([_normalise(mask, a, f) for f in (False, True) for a in angles])


class ViewBank:
    def __init__(self, refs: dict, n_dirs: int = 300):
        self.parts, views, areas = [], [], []
        for pn, ref in refs.items():
            m = ref.mesh
            ext = float(max(m.extents))
            mmpp = ext / 110.0
            for d in hemisphere(n_dirs):
                R = trimesh.geometry.align_vectors(d, [0, 0, 1])
                v = trimesh.transform_points(m.vertices - m.centroid, R)
                v[:, 2] -= v[:, 2].min()
                sil, _ = silhouette(v, m.faces, mmpp, cam_h=None, pad_mm=2 * mmpp)
                views.append(_normalise(sil))
                areas.append(sil.sum() * mmpp ** 2)
                self.parts.append(pn)
        self.parts = np.array(self.parts)
        self.views = np.stack(views).reshape(len(views), -1).astype(np.float32)
        self.vsum = self.views.sum(1)
        self.areas = np.array(areas)
        self.names = list(refs)

    def scores(self, mask: np.ndarray, area_mm2: float) -> dict:
        """Best IoU per part number over all its views and all photo orientations, plus the size check
        on the best view."""
        pv = photo_variants(mask).reshape(-1, CANVAS * CANVAS).astype(np.float32)
        inter = pv @ self.views.T                                   # (variants, views)
        union = pv.sum(1)[:, None] + self.vsum[None, :] - inter
        iou = (inter / np.maximum(union, 1)).max(0)                 # best orientation per view
        out = {}
        for pn in self.names:
            idx = np.nonzero(self.parts == pn)[0]
            j = idx[np.argmax(iou[idx])]
            size_ratio = float(np.sqrt(area_mm2 / self.areas[j]))   # px/mm check, in mm terms
            out[pn] = (float(iou[j]), size_ratio)
        return out


def rank(frames: list[dict], gap: float = 0.01, size_tol: float = 0.25):
    """frames: per-frame {part: (iou, size_ratio)}. Returns (top part, flagged?, ranking)."""
    names = list(frames[0])
    avg = {pn: float(np.mean([f[pn][0] for f in frames])) for pn in names}
    size = {pn: float(np.mean([f[pn][1] for f in frames])) for pn in names}
    keep = [pn for pn in names if abs(size[pn] - 1) <= size_tol]
    order = sorted(keep, key=lambda pn: -avg[pn])
    if not order:
        return None, True, []
    flagged = len(order) > 1 and avg[order[0]] - avg[order[1]] < gap
    return order[0], flagged, [(pn, round(avg[pn], 4)) for pn in order[:3]]


def main(per_part: int = 48, n_dirs: int = 300, out: str = "out/compare.json", seed: int = 77):
    from .catalog import library
    from .demo import load_library
    from .gate import Thresholds, decide, score_library
    from .measure import part_mask
    from .station import StationConfig, shoot
    from .match import Outline
    t0 = time.time()
    refs = load_library()
    specs = {s.part_no: s for s in library()}
    bank = ViewBank(refs, n_dirs)
    print(f"view bank: {len(bank.parts)} silhouettes ({n_dirs} per part), {time.time() - t0:.0f} s")
    cfg = StationConfig()
    th = Thresholds(**json.load(open("out/results.json"))["thresholds"])
    rng = np.random.default_rng(seed)
    shots = {pn: [] for pn in refs}
    for pn in refs:
        for _ in range(per_part):
            s = shoot(refs[pn], cfg, rng)
            m = part_mask(s.image)
            area = m.sum() * s.mm_per_px_est ** 2
            f = bank.scores(m, area)
            from .measure import outline_from_image
            o, _ = outline_from_image(s.image, s.mm_per_px_est)
            ev = score_library(s.weight_g, o, list(refs.values()))
            shots[pn].append({"frame": f, "ev": ev})
    print(f"{len(refs) * per_part} photos scored, {time.time() - t0:.0f} s")

    def twin(a, b):
        return specs[a].twin_of == b or specs[b].twin_of == a

    res = {"per_part": per_part, "n_dirs": n_dirs, "overlap": {}, "cad_check": {}}
    for K in (1, 6, 24):
        g = {"right_ok": 0, "right_n": 0, "wrong_ok": 0, "wrong_n": 0, "twin_wrong_ok": 0, "twin_wrong_n": 0,
             "top1_correct": 0, "top1_wrong_confident": 0, "flagged": 0, "groups": 0, "confusions": {}}
        for pn, lst in shots.items():
            for k0 in range(0, per_part - K + 1, K):
                top, flag, _ = rank([x["frame"] for x in lst[k0:k0 + K]])
                g["groups"] += 1
                g["flagged"] += int(flag)
                g["top1_correct"] += int(top == pn and not flag)
                if top != pn and not flag:
                    g["top1_wrong_confident"] += 1
                    key = f"{pn} shown as {top}"
                    g["confusions"][key] = g["confusions"].get(key, 0) + 1
                for q in refs:  # as a check against the sheet: OK when the top part is the sheet's part
                    ok = (top == q) and not flag
                    if q == pn:
                        g["right_n"] += 1; g["right_ok"] += int(ok)
                    else:
                        g["wrong_n"] += 1; g["wrong_ok"] += int(ok)
                        if twin(pn, q):
                            g["twin_wrong_n"] += 1; g["twin_wrong_ok"] += int(ok)
        res["overlap"][f"frames_{K}"] = g
    c = {"right_ok": 0, "right_n": 0, "wrong_ok": 0, "wrong_n": 0, "twin_wrong_ok": 0, "twin_wrong_n": 0}
    for pn, lst in shots.items():
        for x in lst:
            for q in refs:
                v = decide(q, x["ev"], refs, th).verdict
                if q == pn:
                    c["right_n"] += 1; c["right_ok"] += int(v == "OK")
                else:
                    c["wrong_n"] += 1; c["wrong_ok"] += int(v == "OK")
                    if twin(pn, q):
                        c["twin_wrong_n"] += 1; c["twin_wrong_ok"] += int(v == "OK")
    res["cad_check"] = c
    res["seconds"] = round(time.time() - t0, 1)
    with open(out, "w") as f:
        json.dump(res, f, indent=1)
    for k, g in res["overlap"].items():
        print(f"overlap {k}: wrong accepted {g['wrong_ok']}/{g['wrong_n']} (twins {g['twin_wrong_ok']}/{g['twin_wrong_n']}), "
              f"right accepted {g['right_ok']}/{g['right_n']}, confidently wrong {g['top1_wrong_confident']}/{g['groups']}, '?' {g['flagged']}")
    print(f"cad check (1 photo): wrong accepted {c['wrong_ok']}/{c['wrong_n']} (twins {c['twin_wrong_ok']}/{c['twin_wrong_n']}), right accepted {c['right_ok']}/{c['right_n']}")
    return res
