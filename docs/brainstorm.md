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

## Open questions for Kimura

- CAD format: STEP / IGES / DXF / paper only?
- Which parts get mixed up in practice?
- What must be checked: shape only, or holes/threads/finish?
