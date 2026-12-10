"""Look-alike risk map, from CAD alone (no photos needed).

For every pair of parts in the CAD library: how different are they in weight (g) and in outline (mm, best
over the ways each can lie on the table)? Then: would the station tell them apart?

  STOP   weight differs beyond 5x tolerance, or outline AND weight both differ  -> caught automatically
  HOLD   one check differs (outline OR weight) or they are indistinguishable    -> a person decides
  -      not a look-alike (clearly different outline and weight)               -> not listed by default

Run on Kimura's CAD on the lab PC: `cadcheck riskmap --cad-dir D:\\kimura\\cad`. Writes an HTML page and a CSV
with anonymous counts printed; part numbers stay in the local files.
"""
from __future__ import annotations

import csv
import html
import itertools
import json
import os
import time

import numpy as np

from .gate import Thresholds
from .match import outline_distance


def pair_outline(a, b, limit_mm: float):
    """Part a on the station, sheet says b. For each way a can lie: the closest b outline (mm).
    Returns (difference in a's usual position, share of a's placements where the outline tells them apart)."""
    per = []
    for pa in a.poses:
        ms = [outline_distance(pa.outline, pb.outline) for pb in b.poses]
        per.append((pa.prob, min(m.score for m in ms), min(m.outer for m in ms)))
    tot = sum(p for p, _, _ in per) or 1.0
    _, usual, usual_outer = max(per, key=lambda x: x[0])
    sep = sum(p for p, d, _ in per if d > limit_mm) / tot
    return usual, sep, usual_outer


def classify(dw: float, tol_w: float, d_mm: float, th: Thresholds) -> tuple[str, str]:
    w_off = abs(dw) > tol_w
    w_far = abs(dw) > th.weight_stop_factor * tol_w
    o_off = d_mm > th.outline_ok_mm + th.rival_margin_mm
    o_far = d_mm >= th.outline_stop_mm
    if w_far:
        return "STOP", "weight"
    if o_far and w_off:
        return "STOP", "outline + weight"
    if o_off and w_off:
        return "HOLD", "outline and weight differ, but too little to stop"
    if o_off:
        return "HOLD", "outline only (same weight)"
    if w_off:
        return "HOLD", "weight only (same outline)"
    return "HOLD", "indistinguishable by weight and outline"


def build_map(refs: dict, th: Thresholds, lookalike_mm: float = 5.0) -> list[dict]:
    """Pairs that look alike: OUTER outline within `lookalike_mm` in the way the part usually lies
    (holes may differ: a flange with 4 or 6 holes looks alike at a glance)."""
    rows = []
    names = list(refs)
    for a, b in itertools.combinations(names, 2):
        ra, rb = refs[a], refs[b]
        dw = rb.weight_g - ra.weight_g
        tol_w = th.weight_tol(ra.weight_g)
        rel = abs(dw) / max(ra.weight_g, rb.weight_g)
        ext = np.abs(np.sort(ra.mesh.extents) - np.sort(rb.mesh.extents)).max()
        if ext > 3 * lookalike_mm:
            continue  # clearly different in size: not a look-alike, skip the outline search
        lim = th.outline_ok_mm + th.rival_margin_mm
        dab, sab, oab = pair_outline(ra, rb, lim)
        dba, sba, oba = pair_outline(rb, ra, lim)
        d_mm = min(dab, dba)       # full outline incl. holes, riskier direction: what the station compares
        sep = min(sab, sba)
        if min(oab, oba) > lookalike_mm:
            continue               # different outer shape in the usual position: a person tells them apart at a glance
        verdict, why = classify(dw, tol_w, d_mm, th)
        if verdict == "STOP" and why == "outline + weight" and sep < 0.999:
            why += f" (outline alone in {sep:.0%} of placements)"
        rows.append({"a": a, "b": b, "weight_a": round(ra.weight_g, 1), "weight_b": round(rb.weight_g, 1),
                     "weight_diff_g": round(dw, 1), "weight_tol_g": round(tol_w, 1), "outline_mm": round(d_mm, 2),
                     "outline_separates": round(sep, 3), "station": verdict, "how": why})
    order = {"HOLD": 0, "STOP": 1}
    rows.sort(key=lambda r: (order[r["station"]], r["outline_mm"], abs(r["weight_diff_g"])))
    return rows


def render(rows: list[dict], n_parts: int, source: str) -> str:
    hold = [r for r in rows if r["station"] == "HOLD"]
    stop = [r for r in rows if r["station"] == "STOP"]

    def tr(r):
        cls = "hold" if r["station"] == "HOLD" else "stop"
        return (f'<tr><td class="mono">{html.escape(r["a"])}</td><td class="mono">{html.escape(r["b"])}</td>'
                f'<td class="r">{r["weight_diff_g"]:+.1f}</td><td class="r">±{r["weight_tol_g"]:.1f}</td>'
                f'<td class="r">{r["outline_mm"]:.2f}</td><td><span class="pill {cls}">{r["station"]}</span></td>'
                f'<td>{html.escape(r["how"])}</td></tr>')
    body = "".join(tr(r) for r in rows)
    pts = json.dumps([[r["outline_mm"], abs(r["weight_diff_g"]) / max(r["weight_tol_g"], 1e-9), r["station"], f'{r["a"]} / {r["b"]}'] for r in rows])
    return TEMPLATE.replace("$N_PARTS", str(n_parts)).replace("$N_PAIRS", str(len(rows))).replace("$N_HOLD", str(len(hold))) \
        .replace("$N_STOP", str(len(stop))).replace("$ROWS", body).replace("$POINTS", pts).replace("$SOURCE", html.escape(source)) \
        .replace("$N_ALL", str(n_parts * (n_parts - 1) // 2))


def main(cad_dir: str | None = None, cam_h: float = 500.0, out_html: str = "out/riskmap.html", out_csv: str = "out/riskmap.csv",
         random_n: int = 0):
    t0 = time.time()
    if cad_dir:
        from .session import load_library
        os.makedirs("out", exist_ok=True)
        refs = load_library(cad_dir, cam_h, os.path.join("out", "cad_library.pkl"))
        source = f"{len(refs)} CAD files"
    else:
        from .demo import load_library
        refs = dict(load_library())
        source = "demo library (invented parts)"
        if random_n:
            from multiprocessing import Pool
            from .scale import _build
            with Pool(4) as pool:
                refs.update({pn: r for pn, r in pool.map(_build, range(random_n)) if r is not None})
            source = f"demo library + {random_n} random parts (invented)"
    th = Thresholds(outline_ok_mm=0.4)
    rows = build_map(refs, th)
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["a", "b"])
        w.writeheader(); w.writerows(rows)
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(render(rows, len(refs), source))
    hold = sum(r["station"] == "HOLD" for r in rows)
    print(f"{len(refs)} parts, {len(refs) * (len(refs) - 1) // 2} pairs checked in {time.time() - t0:.0f} s: "
          f"{len(rows)} look-alike pairs, {len(rows) - hold} caught automatically (STOP), {hold} need a person (HOLD)")
    print(f"wrote {out_html} and {out_csv}")
    return rows


def _library(cad_dir: str | None, cam_h: float, random_n: int = 0):
    if cad_dir:
        from .session import load_library
        os.makedirs("out", exist_ok=True)
        return load_library(cad_dir, cam_h, os.path.join("out", "cad_library.pkl")), None
    from .demo import load_library
    refs = dict(load_library())
    if random_n:
        from multiprocessing import Pool
        from .scale import _build
        with Pool(4) as pool:
            refs.update({pn: r for pn, r in pool.map(_build, range(random_n)) if r is not None})
    return refs, "demo library (invented parts)" + (f" + {random_n} random parts" if random_n else "")


def spin_main(cad_dir: str | None = None, cam_h: float = 500.0, step_g: float = 10.0, out_dir: str = "out", random_n: int = 0):
    """Risk map for the hand-spun camera + AI judge (cad-match agent/) with the weight link (spinrisk.py).
    Weights use each part's material (materials.csv) where known, else steel. Prints anonymous totals only."""
    from . import spinrisk
    t0 = time.time()
    refs, source = _library(cad_dir, cam_h, random_n)
    rows = []
    for pn, r in refs.items():
        f = spinrisk.features_from_mesh(pn, r.mesh)
        f["weight_g"] = round(r.weight_g, 1)
        rows.append(f)
    pairs = spinrisk.build(rows, step_g)
    c = spinrisk.write(pairs, rows, out_dir, step_g, source or f"{len(refs)} CAD files")
    print(f"{c['parts']} parts, {c['pairs']} pairs in {time.time() - t0:.0f} s: {c['lookalike']} camera look-alikes -> "
          f"weight-stop {c['weight-stop']}, weight-hold {c['weight-hold']}, ai-only {c['ai-only']}, person {c['person']} "
          f"(scale step {step_g:g} g)")
    print(f"wrote {out_dir}/spinrisk.html, spinrisk.csv, lookalikes.json (part numbers inside: keep on this PC)")
    return pairs, c


TEMPLATE = """<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Look-alike Risk Map</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@500&family=Noto+Sans+JP:wght@400;500&display=swap">
<style>
:root { --bg:#F3F5F7; --paper:#FBFCFD; --ink:#18202A; --muted:#5A6675; --rule:#D6DDE5; --accent:#2550D0;
  --ok:#0F7A52; --hold:#A0620B; --hold-bg:#FBF0DA; --stop:#B8321E; --stop-bg:#FBE4DF;
  --display:"Space Grotesk",system-ui,sans-serif; --body:"Inter",system-ui,sans-serif; --mono:"JetBrains Mono",ui-monospace,monospace; color-scheme:light; }
body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.55 var(--body); padding-block:32px 64px;
  padding-left:max(16px, env(safe-area-inset-left,0px)); padding-right:max(16px, env(safe-area-inset-right,0px)); }
main { max-width:1000px; margin:0 auto; display:grid; gap:34px; }
section, header { display:grid; gap:14px; min-width:0; }
h1, h2 { font-family:var(--display); margin:0; line-height:1.1; }
h1 { font-size:clamp(30px,5vw,44px); } h2 { font-size:22px; }
p { margin:0; max-width:72ch; }
.label { font:600 11.5px var(--body); letter-spacing:.12em; text-transform:uppercase; color:var(--muted); }
.jp { font-family:"Noto Sans JP",sans-serif; color:var(--muted); }
.note { color:var(--muted); font-size:13.5px; }
.tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:10px; }
.tile { background:var(--paper); border:1px solid var(--rule); padding:14px; display:grid; gap:4px; }
.tile b { font:700 30px/1 var(--display); font-variant-numeric:tabular-nums; }
.tile span { color:var(--muted); font-size:12.5px; }
.tile.hold b { color:var(--hold); } .tile.stop b { color:var(--stop); }
.fig { background:var(--paper); border:1px solid var(--rule); padding:14px; display:grid; gap:8px; }
.fig .scroll { overflow-x:auto; } .fig svg { display:block; width:100%; min-width:620px; height:auto; }
svg text { font-family:var(--body); fill:var(--ink); } svg .m { fill:var(--muted); font-size:11px; }
.scroll { overflow-x:auto; }
table { border-collapse:collapse; width:100%; background:var(--paper); border:1px solid var(--rule); font-size:14px; }
th, td { padding:8px 11px; text-align:left; border-bottom:1px solid var(--rule); vertical-align:top; }
th { font:600 11px var(--body); text-transform:uppercase; letter-spacing:.09em; color:var(--muted); }
td.r { text-align:right; font-family:var(--mono); font-variant-numeric:tabular-nums; } .mono { font-family:var(--mono); }
.pill { font:700 11px var(--body); letter-spacing:.08em; padding:2px 8px; border:1.5px solid; border-radius:4px; }
.pill.hold { color:var(--hold); } .pill.stop { color:var(--stop); }
</style><main>
<header>
  <div class="label">CAD part check · from CAD alone, before any photo</div>
  <h1>Look-alike risk map</h1>
  <p class="jp">類似部品マップ：CADだけで、取り違えやすい部品の組み合わせを洗い出す</p>
  <p>Every pair of parts in the library is compared by weight (from CAD volume × density) and by outline (in mm, in the way each part usually lies on the table, holes included). Pairs that look alike are listed with what the station would do if one were packed as the other.</p>
  <p class="note">Source: $SOURCE · $N_ALL pairs checked.</p>
</header>
<section>
  <div class="tiles">
    <div class="tile"><b>$N_PARTS</b><span>parts in the CAD library</span></div>
    <div class="tile"><b>$N_PAIRS</b><span>look-alike pairs (outer shape within 5 mm in the usual position)</span></div>
    <div class="tile stop"><b>$N_STOP</b><span>caught automatically (STOP)</span></div>
    <div class="tile hold"><b>$N_HOLD</b><span>need a person (HOLD): weight and outline not enough</span></div>
  </div>
</section>
<section>
  <h2>Where each look-alike pair sits</h2>
  <div class="fig"><div class="scroll"><svg id="plot" viewBox="0 0 720 380" role="img" aria-label="Look-alike pairs by outline difference and weight difference"></svg></div>
  <p class="note">Shaded area: the station stops the wrong part by itself (weight more than 5× its tolerance off, or outline at least 1.5 mm off and weight off too). Below the dashed line: one check alone is not trusted, so a person decides. Those pairs are where a top-face photo check or a part marking helps most.</p></div>
</section>
<section>
  <h2>All look-alike pairs</h2>
  <div class="scroll"><table><thead><tr><th>Part A</th><th>Part B</th><th class="r">Weight B−A g</th><th class="r">Tolerance g</th><th class="r">Outline diff mm</th><th>Station</th><th>How</th></tr></thead>
  <tbody>$ROWS</tbody></table></div>
  <p class="note">Outline difference = in the way the part usually lies on the table, in the riskier direction (A packed as B, or B as A). Weight tolerance = 0.6 g + 0.5% of the CAD weight (estimate until real parts are weighed). STOP needs two checks to differ, or the weight to be far off; otherwise the part is held for a person.</p>
</section>
</main>
<script>
(function () {
  var pts = $POINTS, NS = "http://www.w3.org/2000/svg", svg = document.getElementById("plot");
  function el(t, a, x) { var e = document.createElementNS(NS, t); for (var k in a) e.setAttribute(k, a[k]); if (x != null) e.textContent = x; return e; }
  var x0 = 70, x1 = 690, y0 = 330, y1 = 24, X = function (v) { return x0 + Math.min(v, 6) / 6 * (x1 - x0); },
      Y = function (v) { return y0 - Math.log10(Math.max(v, 0.05) / 0.05) / Math.log10(400) * (y0 - y1); };
  [0, 1, 2, 3, 4, 5, 6].forEach(function (v) { svg.appendChild(el("line", { x1: X(v), x2: X(v), y1: y1, y2: y0, stroke: "#E3E8EE" }));
    svg.appendChild(el("text", { x: X(v), y: y0 + 18, "text-anchor": "middle", class: "m" }, v + (v === 6 ? "+" : ""))); });
  [0.1, 1, 10, 100].forEach(function (v) { svg.appendChild(el("line", { x1: x0, x2: x1, y1: Y(v), y2: Y(v), stroke: "#E3E8EE" }));
    svg.appendChild(el("text", { x: x0 - 8, y: Y(v) + 4, "text-anchor": "end", class: "m" }, v + "×")); });
  // the station's STOP rule: weight beyond 5x tolerance, or outline >= 1.5 mm together with weight beyond 1x
  svg.appendChild(el("rect", { x: X(1.5), y: y1, width: x1 - X(1.5), height: Y(1) - y1, fill: "#B8321E", "fill-opacity": .06 }));
  svg.appendChild(el("rect", { x: x0, y: y1, width: X(1.5) - x0, height: Y(5) - y1, fill: "#B8321E", "fill-opacity": .06 }));
  svg.appendChild(el("polyline", { points: x0 + "," + Y(5) + " " + X(1.5) + "," + Y(5) + " " + X(1.5) + "," + Y(1) + " " + x1 + "," + Y(1),
    fill: "none", stroke: "#2550D0", "stroke-dasharray": "5 4", "stroke-width": 1.5 }));
  svg.appendChild(el("text", { x: x1 - 6, y: y1 + 16, "text-anchor": "end", class: "m" }, "STOP: caught automatically"));
  svg.appendChild(el("text", { x: x0 + 8, y: y0 - 8, class: "m" }, "HOLD: a person decides"));
  svg.appendChild(el("text", { x: (x0 + x1) / 2, y: y0 + 38, "text-anchor": "middle", class: "m" }, "outline difference, mm (usual position, riskier direction)"));
  svg.appendChild(el("text", { x: 16, y: (y0 + y1) / 2, "text-anchor": "middle", class: "m", transform: "rotate(-90 16 " + (y0 + y1) / 2 + ")" }, "weight difference ÷ tolerance"));
  pts.forEach(function (p) {
    var c = el("circle", { cx: X(p[0]), cy: Y(p[1]), r: 6, fill: p[2] === "HOLD" ? "#A0620B" : "#B8321E", "fill-opacity": .75, stroke: "#fff", "stroke-width": 1.5 });
    c.appendChild(el("title", {}, p[3] + ": " + p[0].toFixed(2) + " mm, weight " + p[1].toFixed(1) + "× tolerance → " + p[2]));
    svg.appendChild(c);
  });
})();
</script>
"""
