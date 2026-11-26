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
