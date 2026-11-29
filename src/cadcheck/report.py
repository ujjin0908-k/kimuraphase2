"""results.json -> one self-contained HTML page: numbers, separation chart, overlay pictures."""
from __future__ import annotations

import base64
import html
import io
import json
from collections import Counter

import numpy as np
from PIL import Image, ImageDraw

from .cad import build
from .catalog import library
from .gate import Thresholds, decide, score_library
from .match import _lookup, _rot, outline_distance
from .measure import outline_from_image
from .station import StationConfig, shoot

EXAMPLES = [  # (part on the station, part on the sheet, what it shows)
    ("SH-101", "SH-101", "Right part on the station"),
    ("SH-102", "SH-101", "Twin: first step 3 mm longer"),
    ("SH-103", "SH-101", "Twin: middle diameter 1 mm larger"),
    ("SH-101A", "SH-101", "Same shape, aluminium"),
    ("FL-202", "FL-201", "Twin: 6 bolt holes instead of 4"),
    ("FL-204", "FL-201", "Twin: blind hole on the top face"),
    ("BR-403", "BR-401", "Mirror-image bracket"),
    ("BU-302", "BU-301", "Twin: bore 1 mm larger"),
]


def _png(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.convert("P", palette=Image.ADAPTIVE, colors=64).save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def overlay(meas, ref_outline, m, width: int = 340) -> Image.Image:
    """Measured silhouette (dark) with the expected CAD outline drawn over it:
    blue where it agrees, red where the CAD edge is more than 1 mm from the measured edge."""
    back = _rot(ref_outline.pts, -m.angle, False)
    if m.mirror:
        back = back * np.array([-1.0, 1.0])
    ys, xs = np.nonzero(meas.mask)
    sil = (np.stack([xs, ys], 1) - meas.centre_px) * meas.mm_per_px
    allp = np.vstack([sil, back])
    lo, hi = allp.min(0) - 4, allp.max(0) + 4
    scale = width / max(hi[0] - lo[0], hi[1] - lo[1])
    W, H = int((hi[0] - lo[0]) * scale) + 1, int((hi[1] - lo[1]) * scale) + 1
    s = 2  # draw at 2x then downsample for smooth edges
    img = Image.new("RGB", (W * s, H * s), (240, 243, 246))
    d = ImageDraw.Draw(img)
    cell = max(1, int(np.ceil(meas.mm_per_px * scale * s)))
    for x, y in ((sil - lo) * scale * s).astype(int):
        d.rectangle((x, y, x + cell, y + cell), fill=(52, 58, 68))
    dev = _lookup(meas, back)
    r = 1.6 * s
    for (x, y), e in zip((back - lo) * scale * s, dev):
        col = (222, 60, 45) if e > 1.0 else (70, 130, 255)
        d.ellipse((x - r, y - r, x + r, y + r), fill=col)
    return img.resize((W, H), Image.LANCZOS)


def examples(th: Thresholds, seed: int = 7):
    specs = {s.part_no: s for s in library()}
    refs = {k: build(k, s.mesh, s.material) for k, s in specs.items()}
    rng = np.random.default_rng(seed)
    cfg = StationConfig()
    out = []
    for true, claimed, label in EXAMPLES:
        s = shoot(refs[true], cfg, rng)
        o, _ = outline_from_image(s.image, s.mm_per_px_est)
        ev = score_library(s.weight_g, o, list(refs.values()))
        dec = decide(claimed, ev, refs, th)
        pose, m = min(((p, outline_distance(o, p.outline)) for p in refs[claimed].poses), key=lambda t: t[1].score)
        out.append({"true": true, "claimed": claimed, "label": label, "verdict": dec.verdict, "reasons": dec.reasons,
                    "weight_g": s.weight_g, "cad_g": refs[claimed].weight_g, "outline_mm": dec.outline_mm,
                    "img": _png(overlay(o, pose.outline, m))})
    return out


def write(results_path: str, html_path: str, extra: list[str] | None = None):
    r = json.load(open(results_path))
    ex = examples(Thresholds(**r["thresholds"]))
    conds = [r] + [json.load(open(p)) for p in (extra or [])]
    with open(html_path, "w") as f:
        f.write(render(r, ex, conds))


LABEL = {"clean": "Clean simulation", "realistic": "Realistic photos, lens not calibrated",
         "realistic_calibrated": "Realistic photos, lens calibrated",
         "realistic_twoshot": "Realistic, lens calibrated, two photos (panel on − off)"}


def _conditions(conds: list[dict]) -> str:
    rows = []
    for c in conds:
        s = c["summary"]
        g, il = s["genuine"], s["impostor_library"]
        gen = [t["outline_mm"] for t in c["trials"] if t["kind"] == "genuine"]
        rows.append(
            f'<tr><td>{_e(LABEL.get(c.get("condition", "clean"), c.get("condition")))}</td>'
            f'<td class="r stop">{il["OK"]} / {il["n"]}</td><td class="r">{g["OK"]}</td><td class="r">{g["HOLD"]}</td><td class="r">{g["STOP"]}</td>'
            f'<td class="r">{np.median(gen):.2f} / {np.percentile(gen, 99):.2f}</td><td class="r">{c["thresholds"]["outline_ok_mm"]:.2f}</td>'
            f'<td class="r">{c.get("failed_shots", 0)}</td></tr>')
    note = ""
    by = {c.get("condition"): c for c in conds}
    if "realistic" in by and "realistic_calibrated" in by:
        def okfits(c):
            return np.array([t["outline_mm"] for t in c["trials"] if t["kind"] == "genuine" and t["verdict"] == "OK"])
        u, k = okfits(by["realistic"]), okfits(by["realistic_calibrated"])
        hd = sum(1 for t in by["realistic"]["trials"] if t["kind"] == "genuine" and any(x.startswith("holes differ") for x in t["reasons"]))
        note = (f'<p><b>What the realistic photos change:</b> still no wrong part accepted and no right part stopped. More right parts go to a person; '
                f'the biggest new cause is glare on shiny tops that looks like a hole ({hd} right-part photos), which is why the lab checklist shades the station. '
                f'<b>Lens calibration</b> halves the outline error of passing parts (median {np.median(u):.2f} → {np.median(k):.2f} mm, 90th percentile '
                f'{np.percentile(u, 90):.2f} → {np.percentile(k, 90):.2f} mm). At today’s limit the decisions are the same; the gain is margin for near-twins '
                f'that differ by less than 1 mm.</p>')
    if "realistic_twoshot" in by and "realistic_calibrated" in by:
        def notwin_ok(c):
            tw = {"FL-201", "FL-204", "BR-401", "BR-403", "FL-202", "FL-203", "BR-402"}
            g = [t for t in c["trials"] if t["kind"] == "genuine" and t["true_part"] not in tw]
            return 100 * sum(t["verdict"] == "OK" for t in g) / len(g)
        c1, c2 = by["realistic_calibrated"], by["realistic_twoshot"]
        g2 = [t["outline_mm"] for t in c2["trials"] if t["kind"] == "genuine"]
        g1 = [t["outline_mm"] for t in c1["trials"] if t["kind"] == "genuine"]
        note += (f'<p><b>Two photos remove the glare:</b> a second photo with the panel switched off holds only the room light; '
                 f'subtracting it leaves the light that came through the panel, so reflections cancel. Right parts passed '
                 f'(parts without a look-alike twin) rise from {notwin_ok(c1):.1f}% to {notwin_ok(c2):.1f}%, the worst right-part fit drops '
                 f'from {max(g1):.1f} mm to {max(g2):.2f} mm, and the calibrated OK limit tightens from {c1["thresholds"]["outline_ok_mm"]:.1f} '
                 f'to {c2["thresholds"]["outline_ok_mm"]:.1f} mm.</p>')
    import os
    if os.path.exists("out/scale.json"):
        sc = json.load(open("out/scale.json"))
        note += (f'<p><b>Speed with a big library:</b> the weight is checked first, and only CADs whose weight also fits are '
                 f'outline-matched. With {sc["n_cads"]} CADs a check takes {sc["lazy_mean_s"]:.2f} s on average '
                 f'(max {sc["lazy_max_s"]:.2f} s) instead of {sc["eager_mean_s"]:.1f} s when matching every CAD, with the same verdicts.</p>')
    return note + ('<div class="scroll"><table><thead><tr><th>Station</th><th class="r">Wrong accepted</th><th class="r">Right OK</th>'
            '<th class="r">Right HOLD</th><th class="r">Right STOP</th><th class="r">Right-part fit mm (median / 99%)</th>'
            '<th class="r">OK limit mm</th><th class="r">Photos unusable</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")


# ---------------------------------------------------------------- page

def _e(x) -> str:
    return html.escape(str(x))


def _pct(a, b) -> str:
    return f"{100 * a / b:.1f}%" if b else "–"


def _strip_chart(trials, th) -> str:
    """Per twin family: outline fit of the right CAD (genuine) vs the twin's CAD (impostor, unknown setting)."""
    pairs = [("SH-101", "SH-102"), ("SH-101", "SH-103"), ("FL-201", "FL-202"), ("FL-201", "FL-203"),
             ("FL-201", "FL-204"), ("BU-301", "BU-302"), ("BR-401", "BR-402"), ("BR-401", "BR-403"), ("SH-101", "SH-104")]
    x0, x1, top, rh = 210, 760, 34, 30
    vmax = 4.0
    X = lambda v: x0 + min(v, vmax) / vmax * (x1 - x0)
    h = top + rh * len(pairs) + 30
    out = [f'<svg viewBox="0 0 780 {h}" role="img" aria-label="Outline fit of the right CAD versus the near-twin CAD">']
    for v in (0, 1, 2, 3, 4):
        out.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{top - 8}" y2="{h - 26}" class="grid"/>'
                   f'<text x="{X(v):.1f}" y="{h - 10}" text-anchor="middle" class="m">{v}{"+" if v == 4 else ""} mm</text>')
    ok = th["outline_ok_mm"]
    out.append(f'<line x1="{X(ok):.1f}" x2="{X(ok):.1f}" y1="{top - 14}" y2="{h - 26}" class="lim"/>'
               f'<text x="{X(ok) + 4:.1f}" y="{top - 16}" class="m">OK limit {ok:.2f} mm</text>')
    for i, (a, b) in enumerate(pairs):
        y = top + i * rh + 12
        out.append(f'<text x="8" y="{y + 4}" class="t">{a} vs {b}</text>')
        gen = [t["outline_mm"] for t in trials if t["kind"] == "genuine" and t["true_part"] == a]
        imp = [t["outline_mm"] for t in trials if t["kind"] == "impostor" and t["setting"] == "unknown" and t["true_part"] == b and t["claimed"] == a]
        for k, v in enumerate(gen):
            out.append(f'<circle cx="{X(v):.1f}" cy="{y - 5 + (k % 3) * 2:.1f}" r="3" class="g"/>')
        for k, v in enumerate(imp):
            out.append(f'<circle cx="{X(v):.1f}" cy="{y + 5 + (k % 3) * 2:.1f}" r="3" class="i"/>')
    out.append("</svg>")
    return "".join(out)


def render(r: dict, ex: list, conds: list | None = None) -> str:
    s, th, cfg = r["summary"], r["thresholds"], r["config"]
    g, il, iu, tw = s["genuine"], s["impostor_library"], s["impostor_unknown"], s["impostor_unknown_twins"]
    n_imp = il["n"]
    bound = 300.0 / n_imp if n_imp else float("nan")
    trials = r["trials"]
    hold_reasons = Counter()
    for t in trials:
        if t["kind"] == "genuine" and t["verdict"] == "HOLD":
            for x in t["reasons"]:
                hold_reasons[x.split(" (")[0].split(" by ")[0].replace("also fits", "another CAD also fits")] += 1
    lib_rows = "".join(
        f'<tr><td class="mono">{_e(p["part_no"])}</td><td>{_e(p["family"])}</td><td>{_e(p["material"])}</td>'
        f'<td class="mono">{_e(p["twin_of"] or "—")}</td><td>{_e(p["difference"])}</td><td class="r">{p["weight_g"]:.1f}</td></tr>'
        for p in r["library"])
    per = "".join(
        f'<tr><td class="mono">{_e(pn)}</td><td class="r">{c["n"]}</td><td class="r ok">{c["OK"]}</td>'
        f'<td class="r hold">{c["HOLD"]}</td><td class="r stop">{c["STOP"]}</td><td>{_e(_why(pn, trials))}</td></tr>'
        for pn, c in s["genuine_per_part"].items())
    cards = "".join(
        f'<figure class="card"><img src="{e["img"]}" alt="Measured silhouette of {_e(e["true"])} with the CAD outline of {_e(e["claimed"])}">'
        f'<figcaption><div class="row"><span class="pill {e["verdict"].lower()}">{e["verdict"]}</span>'
        f'<span class="mono">{_e(e["true"])} on station · sheet says {_e(e["claimed"])}</span></div>'
        f'<b>{_e(e["label"])}</b><span class="mono small">weight {e["weight_g"]:.1f} g (CAD {e["cad_g"]:.1f}) · outline {e["outline_mm"]:.2f} mm</span>'
        f'<span class="small">{_e("; ".join(e["reasons"]))}</span></figcaption></figure>'
        for e in ex)
    gh = [t for t in trials if t["kind"] == "genuine" and t["verdict"] == "HOLD"]
    rival = [t for t in gh if any(x.startswith("also fits") for x in t["reasons"])]
    pairs = Counter(tuple(sorted([t["true_part"]] + [x for x in t["reasons"] if x.startswith("also fits")][0][10:].split(", "))) for t in rival)
    in_pairs = {pn for k in pairs for pn in k}
    clean = [t for t in trials if t["kind"] == "genuine" and t["true_part"] not in in_pairs]
    clean_ok = sum(1 for t in clean if t["verdict"] == "OK")
    hold_note = (f"{len(rival)} of {len(gh)} holds happened because another CAD in the library fits just as well "
                 f"({', '.join(' / '.join(k) for k, _ in pairs.most_common(4))}). Weight and outline cannot separate those, "
                 f"so the gate asks a person instead of guessing. For the {len({t['true_part'] for t in clean})} part numbers "
                 f"without such a twin, {clean_ok} of {len(clean)} right parts passed ({_pct(clean_ok, len(clean))}).")
    reasons = "".join(f"<li>{_e(k)}: {v}</li>" for k, v in hold_reasons.most_common())
    return _template().substitute(
        n_shots=r["n_test_shots"], n_cal=r["n_cal_shots"], n_parts=len(r["library"]),
        wrong_lib=il["OK"], n_imp=n_imp, bound=f"{bound:.2f}%",
        wrong_unk=iu["OK"], n_unk=iu["n"], wrong_tw=tw["OK"], n_tw=tw["n"],
        right_ok=_pct(g["OK"], g["n"]), held=_pct(g["HOLD"], g["n"]), g_stop=g["STOP"], g_n=g["n"],
        g_ok=g["OK"], g_hold=g["HOLD"],
        il_ok=il["OK"], il_hold=il["HOLD"], il_stop=il["STOP"], iu_ok=iu["OK"], iu_hold=iu["HOLD"], iu_stop=iu["STOP"],
        tw_hold=tw["HOLD"], tw_stop=tw["STOP"],
        secs=r["seconds_per_part"]["mean"], secs_max=r["seconds_per_part"]["max"],
        ok_mm=th["outline_ok_mm"], margin=th["rival_margin_mm"], stop_mm=th["outline_stop_mm"],
        w_abs=th["weight_abs_g"], w_rel=th["weight_rel"] * 100,
        cam_h=cfg["cam_h"], mmpp=cfg["mm_per_px"], place=cfg["place_sd_mm"], scale_err=cfg["scale_err_sd"] * 100,
        blur=cfg["blur_px"], noise=cfg["noise_grey"], dens=cfg["density_sd"] * 100, oil=cfg["oil_g_max"], scale_sd=cfg["scale_sd_g"],
        lib_rows=lib_rows, hold_note=_e(hold_note), conditions=_conditions(conds or [r]), comparison=_comparison(), per=per, cards=cards, chart=_strip_chart(trials, th), reasons=reasons or "<li>none</li>")


def _why(pn, trials):
    c = Counter()
    for t in trials:
        if t["kind"] == "genuine" and t["true_part"] == pn and t["verdict"] != "OK":
            for x in t["reasons"]:
                c[x.split(" (")[0]] += 1
    return "; ".join(f"{k} ×{v}" for k, v in c.most_common(2)) or "—"


def _comparison() -> str:
    import os
    if not os.path.exists("out/compare.json"):
        return ""
    c = json.load(open("out/compare.json"))
    rows = []
    lab = {"frames_1": "Overlap ranking, 1 photo", "frames_6": "Overlap ranking, average of 6 frames", "frames_24": "Overlap ranking, average of 24 frames"}
    for k, g in c["overlap"].items():
        rows.append(f'<tr><td>{lab[k]}</td><td class="r stop">{g["wrong_ok"]:,} / {g["wrong_n"]:,}</td>'
                    f'<td class="r">{100 * g["top1_wrong_confident"] / g["groups"]:.0f}%</td>'
                    f'<td class="r">{100 * g["right_ok"] / g["right_n"]:.0f}%</td><td class="r">{100 * g["flagged"] / g["groups"]:.0f}%</td></tr>')
    k = c["cad_check"]
    rows.append(f'<tr><td><b>CAD check, 1 photo</b></td><td class="r stop">{k["wrong_ok"]:,} / {k["wrong_n"]:,}</td><td class="r">0%</td>'
                f'<td class="r">{100 * k["right_ok"] / k["right_n"]:.0f}%</td><td class="r">— (HOLD: a person decides)</td></tr>')
    conf = sorted(c["overlap"]["frames_1"]["confusions"].items(), key=lambda x: -x[1])[:4]
    conf_txt = ", ".join(f"{_e(a)} ({b})" for a, b in conf)
    return f"""<section>
  <h2>Next to overlap ranking (the team's other approach)</h2>
  <p>The other approach compares the part's outline with CAD views from many directions, ignores size, ranks every part by overlap and shows the top one (with “?” when 1st and 2nd are within 0.01). It is reimplemented here from its description ({c["n_dirs"]} views per part over a half sphere, every rotation and flip, parts more than ±25% off in size removed) and run on the same {c["per_part"] * 14} simulated photos as the CAD check.</p>
  <div class="scroll"><table><thead><tr><th>Method</th><th class="r">Wrong part accepted</th><th class="r">Photos confidently named the wrong part</th><th class="r">Right part accepted</th><th class="r">Answered “?”</th></tr></thead>
  <tbody>{"".join(rows)}</tbody></table></div>
  <p class="note">Most frequent confident mistakes from one photo: {conf_txt}. Each is a size difference (or a mirror image), which a size-free overlap score cannot see; parts that differ only in material always tie. Fairness: the other approach is designed for hand-rotated video, which shows more sides than a station photo from above; the 24-frame row is a small sample ({c["overlap"]["frames_24"]["groups"]} groups). Recognising which part it is and verifying it is the sheet’s part are different jobs; the two can be combined.</p>
</section>"""


def _template():
    from importlib.resources import files
    from string import Template
    return Template(files("cadcheck").joinpath("report_template.html").read_text(encoding="utf-8"))
