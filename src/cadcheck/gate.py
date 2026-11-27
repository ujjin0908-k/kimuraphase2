"""The decision: OK / HOLD / STOP for 'is this the part the sheet says?'

OK   only if weight AND outline fit the expected CAD, and no other CAD in the library fits as well
     (a near-twin that also fits means we cannot tell -> HOLD, never a guess).
STOP if weight or outline is clearly wrong for the expected CAD.
HOLD everything else; a person decides.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .cad import CadRef, refit_in_place
from .match import FAR_MM, Match, Outline, outline_distance


REFIT_BELOW_MM = 3.5


@dataclass
class Thresholds:
    outline_ok_mm: float = 0.35     # expected CAD must fit within this
    rival_margin_mm: float = 0.25   # another CAD within ok+margin counts as a rival
    outline_stop_mm: float = 1.5
    weight_abs_g: float = 0.6       # oil + scale
    weight_rel: float = 0.005       # material density spread
    weight_stop_factor: float = 5.0

    def weight_tol(self, expected_g: float) -> float:
        return self.weight_abs_g + self.weight_rel * expected_g


@dataclass
class Evidence:
    """What was measured about one part on the station. Outline fits against a CAD are worked out only
    when a decision needs them (lazily) and cached: the expected CAD, plus CADs whose weight also fits.
    A CAD whose weight does not fit can never be a rival, so it is never outline-matched. This keeps a
    check fast however many CADs the library holds."""
    weight_g: float
    outline: Outline
    fits: dict[str, Match] = field(default_factory=dict)  # part_no -> best match over that CAD's poses
    refs: dict | None = None                               # part_no -> CadRef, for lazy fits

    def fit(self, pn: str) -> Match | None:
        if pn not in self.fits:
            if not self.refs or pn not in self.refs:
                return None
            self.fits[pn] = fit_one(self.outline, self.refs[pn])
        return self.fits[pn]


@dataclass
class Decision:
    verdict: str            # OK / HOLD / STOP
    reasons: list[str]
    weight_dev_g: float
    outline_mm: float
    rivals: list[str]


def fit_one(outline: Outline, ref: CadRef) -> Match:
    best = None
    for pose in ref.poses:
        m = outline_distance(outline, pose.outline)
        if best is None or m.score < best[0].score:
            best = (m, pose)
    m, pose = best
    if m.score < REFIT_BELOW_MM:  # only close candidates are worth the exact re-render
        m = refit_in_place(ref, pose, m, outline)
    return m


def score_library(weight_g: float, outline: Outline, library: list[CadRef], eager: bool = False) -> Evidence:
    """eager=True outline-matches every CAD up front (the old behaviour: slow for a big library, used for
    charts and the speed comparison). Default: lazy, only what a decision needs."""
    ev = Evidence(weight_g, outline, refs={r.part_no: r for r in library})
    if eager:
        for r in library:
            ev.fit(r.part_no)
    return ev


def decide(expected: str, ev: Evidence, library: dict[str, CadRef], th: Thresholds) -> Decision:
    ref = library[expected]
    tol = th.weight_tol(ref.weight_g)
    dw = ev.weight_g - ref.weight_g
    fit = ev.fit(expected)
    d = fit.score if fit else FAR_MM
    d_outer = fit.outer if fit else FAR_MM
    reasons = []
    # STOP needs the evidence of two checks (or a gross weight error): one check against the CAD alone
    # could be a bad photo (glare, a part on the marker) or a bad weighing -> HOLD, a person looks.
    w_far = abs(dw) > th.weight_stop_factor * tol
    w_off = abs(dw) > tol
    # outline clearly off. Holes count too here: STOP also needs the weight off, and glare cannot change weight.
    o_far = d >= th.outline_stop_mm
    if w_far:
        reasons.append(f"weight {ev.weight_g:.1f} g vs CAD {ref.weight_g:.1f} g")
    if o_far and w_off:
        reasons.append(f"outline off by {d:.2f} mm and weight off by {dw:+.1f} g")
    if reasons:
        return Decision("STOP", reasons, dw, d, [])
    w_ok = abs(dw) <= tol
    o_ok = d <= th.outline_ok_mm
    rivals = []
    for pn, other in library.items():
        if pn == expected:
            continue
        if abs(ev.weight_g - other.weight_g) > th.weight_tol(other.weight_g):
            continue  # weight first: never outline-match a CAD whose weight does not fit
        f = ev.fit(pn)
        if f is not None and f.score <= th.outline_ok_mm + th.rival_margin_mm:
            rivals.append(pn)
    if not w_ok:
        reasons.append(f"weight off by {dw:+.1f} g (tolerance ±{tol:.1f} g)")
    if not o_ok:
        where = "holes differ" if d_outer <= th.outline_ok_mm else "outline off"
        reasons.append(f"{where} by {d:.2f} mm (limit {th.outline_ok_mm:.2f} mm)")
    if rivals:
        reasons.append("also fits " + ", ".join(rivals))
    if w_ok and o_ok and not rivals:
        return Decision("OK", ["weight and outline match the CAD; no other CAD fits"], dw, d, [])
    return Decision("HOLD", reasons, dw, d, rivals)
