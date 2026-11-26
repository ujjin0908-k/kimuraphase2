# Phase 2 brainstorm

Status: open. Fill in together, then pick one approach to own.

## 1. Approaches

| # | Approach | Reference it compares against | Needs | Main risk |
|---|---|---|---|---|
| A | Sheet-based check (built, branch above) | Stock size φD×L, holes, shape class printed on the sheet | Marker for mm, camera | Sheet info is coarse; near-twins pass |
| B | CAD matching ("brain") | CAD renders of today's ordered parts | CAD files (format unknown) | Finding the angle on shiny/round parts |
| C | Hand rotation + one camera (Fuke too) | B or A per frame | Video, SAM3 on GPU | Hand covers part; overlaps with Fuke |
| D | Weight check | Weight from CAD volume × density, or first confirmed part | Scale (cheap) | Similar weights |
| E | Depth camera | CAD 3D shape | Depth camera (~¥30–50k) | Shiny metal confuses depth |
| F | Registry of confirmed parts | Photos/sizes the worker confirmed before | Worker confirms first part | No reference for brand-new parts |

## 2. Questions to answer per approach

- What does it need from Kimura?
- What can go wrong, and does it fail safe (on hold) or silently?
- Can it be tested without the lab? Without Kimura data?
- Does it overlap with Fuke's work?

## 3. How we compare (Phase 2 benchmark)

Same test set for every approach: labelled part photos/videos (part number known).
Scores: wrong part accepted (target 0) · right part % · sent to a person % · seconds per part.

## 4. My angle

Candidate after research (`docs/research.md`): **multi-signal check, no CAD needed** = sheet-based size/holes (A, built) + weight (D) + DINOv2 nearest-reference photo (F). Different from Fuke (video + hand rotation). Plus the benchmark (3). Decide after brainstorm.

## 5. Lead candidate (draft): multi-signal gate, no CAD

```
Sheet (Phase 1 OCR) → expected part no + stock size/holes
Part on the scale under one fixed camera (marker board in view)
  1 size/holes vs sheet     (built: ocrbench parts, approach A)
  2 weight vs reference     (scale; reference = first confirmed part, or CAD volume × density later)
  3 photo vs reference photos (DINOv2 nearest neighbour; size breaks ties, like CALIPER)
Gate: all agree → OK · any unsure → on hold (show reference photo next to live photo) · clear conflict → stop
New part (no reference yet): sheet check only → worker confirms → photo + weight saved (like a First Article)
```

Why: real systems combine 2+ independent signals (NEC image+weight, scan+weigh gates). Cheap (scale + camera). No CAD, no video, different from Fuke.

Risks to check:
- How often is a part brand new vs a repeat order? (decides how often 2 and 3 are available)
- Weight differences between near-twins: is one hole enough to show on a scale? (steel, φ5 hole × 10 mm ≈ 1.5 g → needs a 0.1–0.5 g scale for small parts)
- Very heavy parts (scale range), oily parts (photo)

## Open questions for Kimura

- How many part numbers are repeat orders vs first-time each month?
- Weight range of parts (lightest/heaviest)?

- CAD format: STEP / IGES / DXF / paper only?
- Which parts get mixed up in practice?
- What must be checked: shape only, or holes/threads/finish?

## 6. Prototype plan (draft, public data only)

Framing: **verification, not classification**. The sheet already says which part to expect, so each test is "claimed part X + photo + weight → OK / hold / stop".

Data: MVIP (photo + weight + package size per part, 308 classes). No Kimura data.

Test pairs per sample:
- genuine: claim = true class
- impostor: claim = **nearest look-alike** class (top DINOv2 neighbour of another class) — the near-twin case that matters

Signals:
1. Photo: DINOv2 (ViT-S/14 first, local GPU or CPU) cosine to the claimed part's reference photos (k = 1, 3, 5 shots)
2. Weight: |w − w_ref| / w_ref vs tolerance (scale precision + part variation)
3. Size: package size W×H×L vs reference (stands in for sheet φD×L + marker mm)

Gate (CALIPER-style): photo score high and margin to best other part large → check weight/size → all pass = OK; any unsure = hold; clear weight/size conflict = stop.
Thresholds set on a calibration split so wrong-accepted = 0 there, then reported on a held-out split.

Report: wrong accepted (target 0) · right accepted % · hold % · ms/part — per signal alone and combined, to show what each signal adds.

shortcut: MVIP weight may be one value per class, so real part-to-part spread is unknown; add simulated ±noise, upgrade when Kimura weights exist.
shortcut: MVIP parts are not Kimura's turned/milled metal; results show the method, not Kimura accuracy.

Blocked now: arxiv.org, ncbi, fordatis (download) not in the session's allowed domains; licence unchecked.

## 7. Questions for Kimura (draft, to send via the team)

1. Per month: how many part numbers are repeats vs first-time? (decides how often photo + weight references exist)
2. Lightest and heaviest part? Typical batch size? (scale range and precision)
3. Which parts have been mixed up before, or are most alike? Can we photograph 3–5 such pairs?
4. What counts as "wrong part": different part number only, or also wrong material/finish/missing hole/thread?
5. Where would the check happen: at the machine, inspection, or packing? Is there room for a scale + camera?
6. CAD format, if any: STEP / IGES / DXF / paper drawing only?
7. May a local PC store photos and weights of confirmed parts (registry), and for how long?
8. Who confirms a new part the first time (First Article): worker, inspector, leader?
