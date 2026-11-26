# Phase 2 plan and schedule

Goal: `docs/GOAL.md`. Research behind this plan: `docs/research.md` rounds 1–4. Written 26 Nov 2026.

## The system (one station at packing)

```
Sheet → Phase 1 OCR → expected part no. → reference (CAD, sheet stock size, registry of confirmed parts)
Part placed on: scale + backlight panel, one camera above (marker board in view)

Gate, cheapest and surest first; any check can say OK / unsure / mismatch
 0 scan     sheet barcode vs bag label (if Kimura labels bags)      conventional
 1 weight   vs CAD volume × density, or first confirmed part        conventional
 2 outline  backlight silhouette in mm vs CAD / sheet size           conventional optics, shine-proof
 3 look     DINOv2 match vs reference photos (top + side)            novel
 4 decide   calibrated rule: all OK → OK · any unsure → HOLD · clear mismatch → STOP
            thresholds set so impostors (nearest look-alike) are never accepted on calibration data
On hold: screen shows live photo next to reference + which check failed → person decides → saved to registry
```

Experiment track (novel, only if time): **acoustic tap test** (USB mic + striker) as a 5th independent signal; CAD renders as photo references for brand-new parts.

Why this mix: each signal fails differently (weight misses same-mass twins, silhouette misses top-side features, photo misses small holes), so a near-twin must fool all of them at once. Shine breaks depth cameras and photos, not scale or silhouette.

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
| **26–29 Nov** (now) | no | Goal, research, plan ✔. Code skeleton in this repo: gate + scoring + synthetic fixtures; port `ocrbench parts`. Prototype gate on public MVIP (photo + weight + size). Send Kimura questions (via Sakaguchi). Ask Prof. for scale + backlight | MVIP report: wrong-accepted / held per signal and combined |
| **30 Nov–6 Dec** (Wed 2 Dec) | yes | Count CAD files/format (totals only). Capture lab dataset (protocol above). CAD → expected weight + outline. Run weight + photo on lab data | Lab dataset frozen; first dev scores |
| **7–13 Dec** (Wed 9 Dec) | yes | Backlight outline check. Calibrated gate. Hold screen (live vs reference). Compare with team approaches | Full gate on dev split; team comparison |
| **14–18 Dec** (Wed 16 Dec) | yes | **Final test run once.** Slides | **Slides approved 18 Dec 17:00** |
| 19–23 Dec | — | Rehearse (2–3 Japanese lines) | **Faculty final 23 Dec** |
| 24 Dec–6 Jan | some | Live demo at the station; tap-test experiment if time; poster | **Poster 5 Jan · engineers 6 Jan** |
| 7–13 Jan | — | Report | **Report 13 Jan 23:59** |

## Decisions still open

1. Scale + backlight purchase (Prof.).
2. Does Kimura label bags with the part no.? (decides check 0)
3. How many part numbers have CAD; format; material included?
4. Tap test: in or out (decide 13 Dec).

## Risks

| Risk | Plan B |
|---|---|
| No hardware budget | Kitchen scale 0.1 g (~¥3k) + tablet/monitor as backlight |
| Too few lab parts for 300 impostor trials | Report the honest bound (3/N) + MVIP results; ask Kimura for near-twin pairs |
| CAD format unreadable | Use sheet stock size + first confirmed part as reference |
| Lab PC access gaps | Everything except data capture runs in cloud on public/synthetic data |
