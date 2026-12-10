"""Look-alike risk map for the hand-spun camera + AI judge (cad-match agent/), with the weight link behind it.

The station risk map (riskmap.py) asks "can the backlight outline in mm + a 0.1 g scale tell these two apart?".
The spin camera sees something else: a part turned by hand at an unknown height (about +-20 % in size), from many
directions, and a local model that compares what it sees with CAD numbers and drawings. So here a pair of CAD parts
is a CAMERA LOOK-ALIKE when the camera cannot tell them apart by size and shape alone:

  - every size along the part's own axes within SIZE_TOL (hand height makes absolute size uncertain)
  - the same proportions (middle/long, short/long within PROP_TOL; these do not depend on hand height)
  - not clearly different in roundness (a turned part vs a flat one)

For each look-alike pair it lists what CAN separate them, which is what the AI has to look for:
  - through-holes (count from the mesh: unreliable, check by eye), box fill (hollow vs solid),
    outer / inner radius along the axis of turned parts (steps, collars, grooves, bores) where they differ >= PROFILE_MM
and what the scale does (weight link rule, link.py): weight off > 5 x tol -> STOP, > tol -> HOLD, else blind.

Tier of each pair (what keeps a wrong part from being packed):
  weight-stop   the scale stops it whatever the AI says
  weight-hold   the scale sends it to a person whatever the AI says
  ai-only       the scale cannot tell them apart; only the AI's look at the listed features can (link: HOLD)
  person        no difference in the CAD numbers the camera resolves, same weight (mirror image, hole moved,
                bore +0.5 mm): only the drawings side by side, a person, or the outline station can tell

Works from the agent's CAD table (cad-match results/agent_cache/cad_table.json + <part>.npz surface points) or
straight from meshes (kimuraphase2: `cadcheck riskmap --spin`). numpy only; trimesh only for features_from_mesh.
Weights are CAD volume x density (steel 7.85 unless given): estimates until materials are known.
This file is shared as-is between kimuraphase2 (src/cadcheck/spinrisk.py) and cad-match (agent/spinrisk.py).
"""
from __future__ import annotations

import csv
import html
import itertools
import json
from pathlib import Path

import numpy as np

SIZE_TOL = 0.25      # hand height +-20 % -> sizes within 25 % are not told apart by the camera
PROP_TOL = 0.10      # proportions (middle/long, short/long): independent of hand height
FILL_TOL = 0.08      # box fill difference worth checking (bores, pockets, thin walls)
PROFILE_MM = 1.0     # radius difference the camera resolves (hand height 5 px/mm -> 5 px)
ROUND_MAX = 0.03     # roundness below this = round about that axis (same as cad-match prep_cad.py)
NOT_ROUND = 0.08     # roundness above this on every axis = clearly not a turned part
DENSITY = 7.85       # g/cm3, steel (estimate)
MIN_TOL_G, REL = 0.6, 0.005   # weight tolerance = max(0.6 g, scale step) + 0.5 % (link.py / weights.py)
STOP_FACTOR = 5.0
N_BINS = 40
TIERS = ["person", "ai-only", "weight-hold", "weight-stop"]          # riskiest first


# ------------------------------------------------------------------ CAD features (same as cad-match prep_cad.py)
def axes(points: np.ndarray):
    """Centre, principal axes (rows, longest extent first) and extents along them (mm)."""
    c = points.mean(0)
    _, _, vt = np.linalg.svd(points[::max(1, len(points) // 200_000)] - c, full_matrices=False)
    q = (points - c) @ vt.T
    lo, hi = q.min(0), q.max(0)
    centre = c + ((lo + hi) / 2) @ vt
    ext = hi - lo
    order = np.argsort(-ext)
    return centre, vt[order], ext[order]


def roundness(points: np.ndarray, centre: np.ndarray, axis: np.ndarray) -> float:
    """Spread of the outer radius over 72 angle bins looking along AXIS (0 = circle)."""
    p = points - centre
    e1 = np.cross(axis, [1, 0, 0] if abs(axis[0]) < 0.9 else [0, 1, 0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(axis, e1)
    x, y = p @ e1, p @ e2
    r, t = np.hypot(x, y), np.arctan2(y, x)
    b = ((t + np.pi) / (2 * np.pi) * 72).astype(int) % 72
    rmax = np.zeros(72)
    np.maximum.at(rmax, b, r)
    return float(rmax.std() / max(rmax.mean(), 1e-6))


def profile(points: np.ndarray, centre: np.ndarray, axis: np.ndarray, n: int = N_BINS):
    """Outer and inner radius (mm) in n bins along AXIS (as cad-match tools.cad_profile); inner 0 = solid."""
    p = points - centre
    t = p @ axis
    rad = np.linalg.norm(p - np.outer(t, axis), axis=1)
    edges = np.linspace(t.min(), t.max(), n + 1)
    idx = np.clip(np.searchsorted(edges, t, side="right") - 1, 0, n - 1)
    outer, inner = np.full(n, np.nan), np.full(n, np.nan)
    for i in range(n):
        s = rad[idx == i]
        if len(s):
            outer[i] = np.percentile(s, 99)
            ri = np.percentile(s, 1)
            inner[i] = ri if ri > 1.0 else 0.0
    return outer.round(2).tolist(), inner.round(2).tolist()


def features_from_points(part: str, points: np.ndarray, row: dict | None = None) -> dict:
    """Fill size / roundness / profile from surface points; keep holes, volume, fill from ROW if given."""
    centre, vt, ext = axes(points)
    rnd = [roundness(points, centre, vt[i]) for i in range(3)]
    f = dict(row or {})
    f.update(part=part, size_mm=[round(float(x), 1) for x in ext], roundness=[round(x, 3) for x in rnd])
    f.setdefault("round_about_axis", ["long", "middle", "short"][int(np.argmin(rnd))] if min(rnd) < ROUND_MAX else None)
    if f["round_about_axis"]:
        k = ["long", "middle", "short"].index(f["round_about_axis"])
        f["profile_outer"], f["profile_inner"] = profile(points, centre, vt[k])
    return f


def features_from_mesh(part: str, mesh, n_points: int = 200_000) -> dict:
    """Same numbers as cad-match prep_cad.features, from a trimesh mesh (kimuraphase2 library)."""
    import trimesh
    pts, _ = trimesh.sample.sample_surface(mesh, n_points, seed=0)
    closed = bool(mesh.is_watertight)
    bodies = len(mesh.split(only_watertight=False))
    row = {"closed_surface": closed, "bodies": bodies,
           "through_holes": int(round((2 * bodies - mesh.euler_number) / 2)) if closed else None,
           "volume_cm3": round(abs(float(mesh.volume)) / 1000, 2) if closed else None}
    f = features_from_points(part, np.asarray(pts), row)
    if f["volume_cm3"] is not None:
        f["box_fill"] = round(f["volume_cm3"] * 1000 / float(np.prod(f["size_mm"])), 3)
    return f


def load_agent_table(cache_dir: str | Path) -> list[dict]:
    """cad-match: results/agent_cache/cad_table.json + <part>.npz (points, centre, axes) for the profiles."""
    cache_dir = Path(cache_dir)
    rows = json.loads((cache_dir / "cad_table.json").read_text(encoding="utf-8"))
    for r in rows:
        npz = cache_dir / f"{r['part']}.npz"
        if r.get("round_about_axis") and npz.exists():
            z = np.load(npz)
            k = ["long", "middle", "short"].index(r["round_about_axis"])
            r["profile_outer"], r["profile_inner"] = profile(z["points"].astype(float), z["centre"].astype(float),
                                                             z["axes"][k].astype(float))
    return rows


# ------------------------------------------------------------------ pair scoring
def weight_g(f: dict, density: float = DENSITY) -> float | None:
    if f.get("weight_g") is not None:
        return float(f["weight_g"])
    return None if f.get("volume_cm3") is None else float(f["volume_cm3"]) * density


def tolerance(expected_g: float, step_g: float) -> float:
    return max(MIN_TOL_G, step_g) + REL * expected_g


def _round_class(f: dict) -> str | None:
    """'long' / 'middle' / 'short' (round about), 'flat' (clearly not round), None (in between / unknown)."""
    if f.get("round_about_axis"):
        return f["round_about_axis"]
    rnd = f.get("roundness")
    return "flat" if rnd and min(rnd) > NOT_ROUND else None


def camera_lookalike(a: dict, b: dict) -> tuple[bool, str]:
    sa, sb = np.array(a["size_mm"], float), np.array(b["size_mm"], float)
    ratio = float(np.max(np.maximum(sa, sb) / np.maximum(np.minimum(sa, sb), 1e-6)) - 1)
    if ratio > SIZE_TOL:
        return False, f"size differs {ratio:.0%}"
    pa, pb = sa[1:] / sa[0], sb[1:] / sb[0]
    dp = float(np.abs(pa - pb).max())
    if dp > PROP_TOL:
        return False, f"proportions differ {dp:.2f}"
    ra, rb = _round_class(a), _round_class(b)
    if ra and rb and ra != rb:
        return False, f"round about {ra} vs {rb}"
    return True, f"size within {ratio:.0%}, proportions within {dp:.2f}"


def _profile_diff(a: dict, b: dict):
    """Largest outer / inner radius difference (mm) at the same relative position, best of both orientations."""
    out = {}
    for key in ("profile_outer", "profile_inner"):
        pa, pb = a.get(key), b.get(key)
        if not pa or not pb:
            return None
        pa, pb = np.array(pa, float), np.array(pb, float)
        out[key] = (pa, pb)
    best = None
    for flip in (False, True):
        d = {k: np.abs(pa - (pb[::-1] if flip else pb)) for k, (pa, pb) in out.items()}
        worst = max(np.nanmax(v) if np.isfinite(v).any() else 0.0 for v in d.values())
        if best is None or worst < best[0]:
            best = (worst, d)
    return best[1]


def _where(d: np.ndarray) -> str:
    bad = np.nonzero(d >= PROFILE_MM)[0]
    lo, hi = bad.min() / len(d), (bad.max() + 1) / len(d)
    return f"{lo:.0%}-{hi:.0%} of the length"


def differences(a: dict, b: dict) -> list[str]:
    """What the AI can look for to tell A from B (camera-visible features)."""
    out = []
    ha, hb = a.get("through_holes"), b.get("through_holes")
    if ha is not None and hb is not None and ha != hb:
        out.append(f"through-holes {ha} vs {hb} (mesh count: count them in the video)")
    fa, fb = a.get("box_fill"), b.get("box_fill")
    if fa is not None and fb is not None and abs(fa - fb) >= FILL_TOL:
        out.append(f"box fill {fa:.2f} vs {fb:.2f} ({'B' if fb < fa else 'A'} is more hollow: bores, pockets, thin walls)")
    if (a.get("bodies") or 1) != (b.get("bodies") or 1):
        out.append(f"separate bodies {a.get('bodies')} vs {b.get('bodies')}")
    pd = _profile_diff(a, b) if a.get("round_about_axis") == b.get("round_about_axis") else None
    if pd:
        o, i = pd["profile_outer"], pd["profile_inner"]
        if np.nanmax(o) >= PROFILE_MM:
            out.append(f"outer radius differs up to {np.nanmax(o):.1f} mm at {_where(o)} (step, collar, groove)")
        if np.nanmax(i) >= PROFILE_MM:
            out.append(f"bore radius differs up to {np.nanmax(i):.1f} mm at {_where(i)}")
    return out


def pair(a: dict, b: dict, step_g: float | None, density: float = DENSITY) -> dict | None:
    """None if the camera tells them apart by size/shape; else the pair's row. step_g None = no scale."""
    alike, why = camera_lookalike(a, b)
    if not alike:
        return None
    wa, wb = weight_g(a, density), weight_g(b, density)
    diffs = differences(a, b)
    if step_g is None:
        w_state, dw, tol, wa, wb = "none", None, None, None, None
    elif wa is None or wb is None:
        w_state, dw, tol = "unknown", None, None
    else:
        dw = wb - wa
        tol = tolerance(max(wa, wb), step_g)       # the larger tolerance = the riskier direction
        w_state = "stop" if abs(dw) > STOP_FACTOR * tol else "hold" if abs(dw) > tol else "blind"
    tier = {"stop": "weight-stop", "hold": "weight-hold"}.get(w_state) or ("ai-only" if diffs else "person")
    return {"a": a["part"], "b": b["part"], "camera": why,
            "weight_a_g": None if wa is None else round(wa, 1), "weight_b_g": None if wb is None else round(wb, 1),
            "weight_diff_g": None if dw is None else round(dw, 1), "weight_tol_g": None if tol is None else round(tol, 1),
            "scale": w_state, "tier": tier, "check": diffs}


def build(rows: list[dict], step_g: float | None = 10.0, density: float = DENSITY) -> list[dict]:
    out = [p for a, b in itertools.combinations(rows, 2) if (p := pair(a, b, step_g, density))]
    out.sort(key=lambda r: (TIERS.index(r["tier"]), r["a"], r["b"]))
    return out


def families(pairs: list[dict]) -> list[list[str]]:
    """Look-alike families: parts linked by look-alike pairs (connected groups), largest first."""
    parent: dict[str, str] = {}

    def root(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for p in pairs:
        parent[root(p["a"])] = root(p["b"])
    groups: dict[str, list[str]] = {}
    for x in parent:
        groups.setdefault(root(x), []).append(x)
    return sorted((sorted(g) for g in groups.values()), key=lambda g: (-len(g), g[0]))


def group_for(look: dict, seeds: list[str]) -> list[str]:
    """Candidates for one clip: the seed parts (best outline matches) and each one's look-alikes, seeds first."""
    out: list[str] = []
    for s in seeds:
        for p in [s] + [r["part"] for r in (look.get(s) or {}).get("rivals", [])]:
            if p in look and p not in out:
                out.append(p)
    return out


def lookalikes(pairs: list[dict], rows: list[dict]) -> dict:
    """Per part: its own camera features + its look-alikes with what to check (for the agent's lookalikes tool)."""
    by = {r["part"]: {"part": r["part"], "size_mm": r["size_mm"], "round_about_axis": r.get("round_about_axis"),
                      "through_holes": r.get("through_holes"), "box_fill": r.get("box_fill"), "rivals": []} for r in rows}
    for p in pairs:
        for me, other, wm, wo, flip in ((p["a"], p["b"], p["weight_a_g"], p["weight_b_g"], False),
                                        (p["b"], p["a"], p["weight_b_g"], p["weight_a_g"], True)):
            chk = [_swap(c) for c in p["check"]] if flip else p["check"]
            by[me]["rivals"].append({"part": other, "tier": p["tier"], "scale": p["scale"], "weight_g": wm,
                                     "rival_weight_g": wo, "weight_tol_g": p["weight_tol_g"], "check": chk})
    for v in by.values():
        v["rivals"].sort(key=lambda r: TIERS.index(r["tier"]))
    return by


def _swap(text: str) -> str:
    """'x 4 vs 6' written from the other part's side."""
    import re
    t = re.sub(r"(-?[\d.]+) vs (-?[\d.]+)", lambda m: f"{m.group(2)} vs {m.group(1)}", text)
    return t.replace("(B is", "(_X is").replace("(A is", "(B is").replace("(_X is", "(A is")


def describe(entry: dict, measured_g: float | None = None) -> str:
    """Text for the agent tool: this part's look-alikes and the features to check. A = this part, B = the rival."""
    if entry is None:
        return "unknown part"
    lines = [f"{entry['part']}: camera look-alikes (same size within +-25 % and same proportions/roundness) and what tells "
             f"them apart. A = {entry['part']}, B = the look-alike."]
    if not entry["rivals"]:
        lines.append("No CAD part looks like it to the camera: size and shape already separate it.")
    for r in entry["rivals"]:
        w = "same size and shape to the camera"
        if r["weight_g"] is not None:
            w = f"CAD weight A {r['weight_g']:.0f} g vs B {r['rival_weight_g']:.0f} g (estimate, steel)"
            if measured_g is not None:
                w += f"; scale reads {measured_g:.0f} g"
        chk = "; ".join(r["check"]) or "nothing the camera resolves differs"
        lines.append(f"- {r['part']}: {w}. Check in the video: {chk}.")
    if entry["rivals"] and all(r["weight_g"] is None for r in entry["rivals"]):
        lines.insert(1, "(no scale: weight is not used)")
    lines.append("Confirm the features of your choice in the video. If the video shows a feature your choice does not have "
                 "(or lacks one it clearly has) and no look-alike has it either, the answer is \"none\".")
    return "\n".join(lines)


# ------------------------------------------------------------------ the agent's earlier answers vs the map
def check_runs(pairs: list[dict], answers: list[dict]) -> dict:
    """answers: [{truth, answer}] (cad-match results/agent_runs/*/*/answer.json). Are the AI's CAD-for-CAD
    mistakes look-alike pairs in the map, and would the scale have caught them?"""
    key = {frozenset((p["a"], p["b"])): p for p in pairs}
    s = {"answers": len(answers), "wrong_cad_for_cad": 0, "in_map": 0, "weight_caught": 0, "none_missed": 0,
         "no_answer": 0, "not_in_map": []}
    for r in answers:
        t, a = (r.get("truth") or "").strip(), (r.get("answer") or "").strip()
        if not r.get("submitted", True) or not a:
            s["no_answer"] += 1
            continue
        if t.lower() == a.lower():
            continue
        if t.lower().startswith("none"):
            s["none_missed"] += 1
            continue
        if a.lower().startswith("none"):
            continue
        s["wrong_cad_for_cad"] += 1
        p = key.get(frozenset((t, a)))
        if p:
            s["in_map"] += 1
            s["weight_caught"] += p["tier"].startswith("weight")
        else:
            s["not_in_map"].append(f"{t} -> {a}")
    return s


def group_coverage(look: dict, clips: list[dict], seeds: int = 3) -> dict:
    """clips: [{truth, cutouts}] with <cutouts>/match.json (outline scores). Would group search keep the right part?"""
    rows = []
    for c in clips:
        t = (c.get("truth") or "").strip()
        m = Path(c.get("cutouts") or "") / "match.json"
        if not t or t.lower().startswith("none") or not m.exists():
            continue
        best = sorted(json.loads(m.read_text(encoding="utf-8")).get("rows", []), key=lambda r: -r["mean"])
        g = group_for(look, [r["cad"] for r in best[:seeds]])
        rows.append({"id": c.get("id"), "in_group": t in g, "size": len(g),
                     "outline_rank": next((i + 1 for i, r in enumerate(best) if r["cad"] == t), None)})
    n = len(rows)
    return {"clips": n, "in_group": sum(r["in_group"] for r in rows),
            "mean_group": round(sum(r["size"] for r in rows) / n, 1) if n else None,
            "missed": [r for r in rows if not r["in_group"]]}


# ------------------------------------------------------------------ output
def counts(pairs: list[dict], n_parts: int) -> dict:
    c = {t: sum(p["tier"] == t for p in pairs) for t in TIERS}
    return {"parts": n_parts, "pairs": n_parts * (n_parts - 1) // 2, "lookalike": len(pairs), **c}


def _put(path: Path, text: str) -> None:
    """Write via a temp file and swap it in, so a reader never sees a half-written file."""
    import os
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:   # newline="": CSV keeps its own line ends on Windows
        fh.write(text)
    os.replace(tmp, path)


def write(pairs: list[dict], rows: list[dict], out_dir: str | Path, step_g: float | None, source: str) -> dict:
    import io
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    f = io.StringIO(newline="")
    w = csv.DictWriter(f, fieldnames=["a", "b", "tier", "scale", "weight_a_g", "weight_b_g", "weight_diff_g",
                                      "weight_tol_g", "camera", "check"])
    w.writeheader()
    for p in pairs:
        w.writerow({**p, "check": " | ".join(p["check"])})
    _put(out_dir / "spinrisk.csv", f.getvalue())
    _put(out_dir / "lookalikes.json", json.dumps(lookalikes(pairs, rows), indent=1, ensure_ascii=False))
    c = counts(pairs, len(rows))
    fam = families(pairs)
    c.update(families=len(fam), largest_family=max((len(f) for f in fam), default=0),
             parts_in_families=sum(len(f) for f in fam), step_g=step_g)
    _put(out_dir / "families.json", json.dumps(fam, indent=1, ensure_ascii=False))
    _put(out_dir / "spinrisk.html", render(pairs, c, step_g, source))
    _put(out_dir / "spinrisk_summary.json", json.dumps({**c, "source": source}, indent=1))   # last: marks the set complete
    return c


def render(pairs: list[dict], c: dict, step_g: float | None, source: str) -> str:
    def tr(p):
        w = "-" if p["weight_diff_g"] is None else f"{p['weight_diff_g']:+.0f} (±{p['weight_tol_g']:.0f})"
        chk = "<br>".join(html.escape(x) for x in p["check"]) or "<i>nothing the camera resolves</i>"
        return (f'<tr><td class="m">{html.escape(p["a"])}</td><td class="m">{html.escape(p["b"])}</td>'
                f'<td><span class="pill {p["tier"]}">{p["tier"]}</span></td><td class="r">{w}</td><td>{chk}</td></tr>')
    tiles = "".join(f'<div class="tile {t}"><b>{c[t]}</b><span>{t}</span></div>' for t in reversed(TIERS))
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Look-alike risk map: spin camera + AI + scale</title><style>
body{{font:14px/1.45 system-ui,sans-serif;margin:24px auto;max-width:1100px;padding:0 16px;color:#1d2b22}}
h1{{font-size:22px;margin:0 0 4px}} .sub{{color:#5b6b60;margin:0 0 18px}}
.tiles{{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}} .tile{{border-radius:8px;padding:10px 14px;min-width:120px;background:#f2f5f3}}
.tile b{{display:block;font-size:26px}} .tile span{{color:#4a5a50}}
table{{border-collapse:collapse;width:100%}} th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid #e3e8e5;vertical-align:top}}
th{{background:#f2f5f3;font-weight:600}} .m{{font-family:ui-monospace,monospace;white-space:nowrap}} .r{{text-align:right;white-space:nowrap}}
.pill{{border-radius:10px;padding:1px 8px;font-size:12px;white-space:nowrap}}
.person{{background:#fde2e1}} .ai-only{{background:#fff1cc}} .weight-hold{{background:#e2eefc}} .weight-stop{{background:#dff3e4}}
@media (prefers-color-scheme:dark){{body{{background:#121815;color:#e3ebe6}} th,.tile{{background:#1d2621}} td{{border-color:#2a352f}}
.person{{background:#5a2523}} .ai-only{{background:#5a4a14}} .weight-hold{{background:#1f3a5a}} .weight-stop{{background:#1f4a2c}} .tile span,.sub{{color:#9fb0a5}}}}
</style></head><body>
<h1>Look-alike risk map: spin camera + AI judge + scale</h1>
<p class="sub">{html.escape(source)} · {c['parts']} parts, {c['pairs']} pairs · {"no scale (camera + AI only)" if step_g is None else f"scale step {step_g:g} g · weights = CAD volume × density (estimates)"}</p>
<p>A pair is listed when the hand-spun camera cannot tell the two parts apart by size and shape (sizes within ±{SIZE_TOL:.0%}
because hand height varies, same proportions within {PROP_TOL}, same roundness). For each pair: what the scale does, and the
features the AI has to see to tell them apart.</p>
<div class="tiles"><div class="tile"><b>{c['lookalike']}</b><span>camera look-alike pairs</span></div>{tiles}</div>
<p><b>weight-stop / weight-hold</b>: the scale stops the wrong part or sends it to a person, whatever the AI says.
<b>ai-only</b>: same weight within tolerance; only the listed features separate them (the weight link holds these).
<b>person</b>: same weight and no difference in the CAD numbers the camera resolves (mirror image, moved hole, small bore change): only the drawings side by side, a person, or the outline station.</p>
<table><tr><th>A</th><th>B</th><th>tier</th><th>weight B−A g (tol)</th><th>what tells them apart (A vs B)</th></tr>
{''.join(tr(p) for p in pairs)}</table></body></html>"""


def main(argv=None) -> None:
    """cad-match: python agent/spinrisk.py [--cache results/agent_cache] [--step-g 10 | --no-weight] [--runs results/agent_runs]"""
    import argparse
    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("--cache", default=r"C:/Users/26c04/Desktop/research/cad-match/results/agent_cache")
    ap.add_argument("--step-g", type=float, default=10.0, help="scale step in g (M20K: 10)")
    ap.add_argument("--no-weight", action="store_true", help="no scale: camera + AI only (tiers ai-only / person)")
    ap.add_argument("--density", type=float, default=DENSITY)
    ap.add_argument("--weights", help="JSON {part: grams} (e.g. measured or from cadcheck weights) instead of volume x density")
    ap.add_argument("--runs", help="agent_runs folder: compare the AI's earlier answers with the map")
    ap.add_argument("--clips", help="clips.csv (id,cutouts,truth): would group search (top 3 outline + look-alikes) keep the right part?")
    ap.add_argument("--seeds", type=int, default=3, help="--clips: best outline matches that seed the group")
    a = ap.parse_args(argv)
    rows = load_agent_table(a.cache)
    if a.weights:
        w = json.loads(Path(a.weights).read_text(encoding="utf-8"))
        for r in rows:
            if r["part"] in w:
                r["weight_g"] = w[r["part"]]
    step = None if a.no_weight else a.step_g
    pairs = build(rows, step, a.density)
    c = write(pairs, rows, a.cache, step, f"{len(rows)} CAD parts (agent CAD table)")
    print(f"{c['parts']} parts, {c['pairs']} pairs: {c['lookalike']} camera look-alikes -> weight-stop {c['weight-stop']}, "
          f"weight-hold {c['weight-hold']}, ai-only {c['ai-only']}, person {c['person']}; {c['families']} families "
          f"(largest {c['largest_family']})")
    print(f"wrote {Path(a.cache) / 'spinrisk.html'}, spinrisk.csv, lookalikes.json, families.json")
    if a.runs:
        ans = [json.loads(p.read_text(encoding="utf-8")) for p in Path(a.runs).glob("*/*/answer.json")]
        s = check_runs(pairs, ans)
        print(f"AI answers: {s['answers']}; wrong CAD-for-CAD {s['wrong_cad_for_cad']}, of them in the map {s['in_map']} "
              f"(scale catches {s['weight_caught']}); 'none' missed {s['none_missed']}; no answer {s['no_answer']}")
        for x in sorted(set(s["not_in_map"])):
            print(f"  not in the map: {x}")
    if a.clips:
        look = lookalikes(pairs, rows)
        cl = list(csv.DictReader(open(a.clips, encoding="utf-8")))
        g = group_coverage(look, cl, a.seeds)
        print(f"group search (top {a.seeds} outline + look-alikes): right part in the group for {g['in_group']}/{g['clips']} "
              f"clips with CAD, mean group {g['mean_group']} of {len(rows)} parts")
        for r in g["missed"]:
            print(f"  {r['id']}: right part NOT in the group (outline rank {r['outline_rank']}, group of {r['size']})")


if __name__ == "__main__":
    main()
