# Phase 2 goal — read this first, every chat

## What Kimura wants

Before a part is packed and shipped, confirm that **the physical part is the part on its instruction sheet (生産指示書)**, so a wrong part never reaches the customer.

Kimura engineers' own questions (mid-term, 11 Nov 2026):
1. "How does it verify that the part name matches the actual part?"
2. "How does it tell apart similar-looking parts in 3D?"

So the hard case is **near-identical parts** (same look, different hole/size/feature), not obviously different parts.

**How: match the physical part to its CAD model.** The CAD is the reference for every check (weight, outline, appearance). Barcode/label checks are out of scope.

## Done means

A worker at packing puts the part down, and within seconds the system says one of:
- **OK** → pack (the part matches the sheet's part number)
- **On hold** → a person checks (system shows why, with the reference next to the live view)
- **Stop** → clear mismatch

Measured on a labelled test set kept back until the end:

| Score | Target |
|---|---|
| Wrong part accepted | **0** (main score, never traded away) |
| Right part accepted | as high as possible (first goal: ≥ 80%, estimate) |
| Sent to a person | low enough that workers keep using it (first goal: ≤ 20%, estimate) |
| Time per part | ≤ 10 s (estimate; packing must not slow down) |

## Constraints (from Kimura and the project)

- High-mix, small batches, new parts keep coming → cannot train on many photos per part.
- Every part number comes from Phase 1 OCR; **CAD exists for some parts** (received). Parts without CAD → hold.
- Runs locally on one PC (RTX 5070 Ti). No cloud without Kimura's approval.
- Cheap hardware; must fit the packing table and the worker's flow.
- Unsure → on hold, never a guess.

## Deadlines

Final slides 18 Dec · final presentation faculty 23 Dec · poster 5 Jan · engineers 6 Jan 2027 · report 13 Jan · engineer approval 20 Jan.

## Not the goal

- Fuke's hand-turn video approach (team compares approaches; ours must differ).
- Defect inspection (scratches, tolerances) beyond "is this the right part".
- Perfect accuracy on every part: holding for a person is an allowed answer.

Status of approach, plan and schedule: `docs/PLAN.md`. Targets marked "estimate" are proposals to confirm with Kimura.
