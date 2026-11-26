# Phase 2 plan and schedule

Goal: `docs/GOAL.md`. Research behind this plan: `docs/research.md` rounds 1–4. Written 26 Nov 2026.

## The system (one station at packing)

**Core idea (owner, 26 Nov): match the physical part to its CAD.** Every check compares the part with what its CAD model predicts. No barcode/label check (out of scope).

```
Sheet → Phase 1 OCR → expected part no. → that part's CAD model
From CAD, offline per part: volume → expected weight (× material density from the sheet)
                            stable resting poses on a flat table (few per part)
                            silhouette in mm for each resting pose
                            rendered views for photo matching
Part placed on: scale + backlight panel, one camera above (marker board for mm)

Gate; any check can say OK / unsure / mismatch
 1 weight   measured vs CAD weight                                   cheap, shine-proof
 2 outline  backlight silhouette in mm vs CAD silhouette of the      main check, shine-proof,
            best resting pose (rotate to align, compare in mm)       exact geometry
 3 look     top/side photo vs CAD renders (DINOv2; edges)            catches top-side features
 4 decide   calibrated rule: all OK → OK · any unsure → HOLD · clear mismatch → STOP
            thresholds set so the nearest look-alike CAD is never accepted on calibration data
On hold: live view next to the CAD outline/render + which check failed → person decides
```

Near-twin test built in: for each part, also score it against the **most similar other CAD** (closest weight + outline). Accept only if the expected CAD clearly beats it.

Parts with no CAD: sheet stock-size check only → always HOLD (out of scope, count how many).
Photos of confirmed parts may be added later as extra references, never instead of CAD.

Experiment track (only if time): acoustic tap test; CAD pose fit (FoundationPose) for 3D check.

Why this mix: each check reads a different CAD property (mass, outline, surface features), so a near-twin must fool all of them. Shine breaks depth cameras and photos, not scale or backlight silhouette.

## Hardware (ask Prof. Sato; estimates unless cited)

| Item | Cost | Status |
|---|---|---|
| Scale 3 kg × 0.1 g (A&D EK30KL) | ¥39,980 (Monotaro) | to order |
| LED backlight panel A4 | ¥5–10k est. | to order |
| Camera + stand | have (lab) | — |
| Telecentric lens 0.5× | ¥15–30k no-brand est. | only if plain camera outline error is too large |
| USB mic + striker (tap test) | ¥10–25k est. | optional |
| **Total core** | **≈ ¥50k** | |

## Test set (the benchmark, shared with team)

- Lab parts, each labelled with part no.: weight (3×), backlight photo, top + side photo.
- Impostor trials = every part checked against the **nearest look-alike** part number(s).
- Split: references · calibration · **final test (kept closed until 16 Dec, run once)**.
- Scores: wrong accepted (0, with 95% upper bound 3/N) · right accepted % · held % · s/part.
- Claim honestly: with N impostor trials and 0 accepted, wrong-accept ≤ 3/N (95%).

## Schedule

| When | Lab? | Work | Done when |
|---|---|---|---|
| **26–29 Nov** (now) | no | Goal, research, plan ✔. Code skeleton: CAD → weight, stable poses, silhouettes (trimesh) on public CAD models; gate + scoring; synthetic fixtures. Optional: photo/weight check on public MVIP. Send Kimura questions (via Sakaguchi). Ask Prof. for scale + backlight | MVIP report: wrong-accepted / held per signal and combined |
| **30 Nov–6 Dec** (Wed 2 Dec) | yes | Count CAD files/format (totals only); load them. Capture lab dataset. Weight + outline vs CAD on lab data | Lab dataset frozen; first dev scores |
| **7–13 Dec** (Wed 9 Dec) | yes | Photo vs CAD renders. Calibrated gate. Hold screen (live vs CAD). Compare with team approaches | Full gate on dev split; team comparison |
| **14–18 Dec** (Wed 16 Dec) | yes | **Final test run once.** Slides | **Slides approved 18 Dec 17:00** |
| 19–23 Dec | — | Rehearse (2–3 Japanese lines) | **Faculty final 23 Dec** |
| 24 Dec–6 Jan | some | Live demo at the station; tap-test experiment if time; poster | **Poster 5 Jan · engineers 6 Jan** |
| 7–13 Jan | — | Report | **Report 13 Jan 23:59** |

## Decisions still open

1. Scale + backlight purchase (Prof.).
2. How many part numbers have CAD; format (STEP/IGES/STL?); material included? **Biggest unknown: decides coverage.**
3. Can we get CAD for the lab parts (to build the test set)?
4. Tap test: in or out (decide 13 Dec).

## Risks

| Risk | Plan B |
|---|---|
| No hardware budget | Kitchen scale 0.1 g (~¥3k) + tablet/monitor as backlight |
| Too few lab parts for 300 impostor trials | Report the honest bound (3/N) + MVIP results; ask Kimura for near-twin pairs |
| CAD format unreadable | Convert with FreeCAD/OCC (STEP→mesh); else sheet stock size, and say so |
| CAD missing for lab parts | Ask Kimura first week; meanwhile public CAD sets (ABC, Fusion 360 Gallery) + 3D-printed near-twins |
| Lab PC access gaps | Everything except data capture runs in cloud on public/synthetic data |
