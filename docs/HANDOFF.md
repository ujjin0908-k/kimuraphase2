# Handoff — 26 Nov 2026

**Read `docs/GOAL.md` and `docs/PLAN.md` first.**

Start here in the next chat. Private repo: `ujjin0908-k/kimuraphase2` (team has no access).

## State
- Phase 1 done in practice (A3G 93.5% on 31 unseen sheets; details in the vault note "Phase 1 Progress Log").
- Phase 2: brainstorm stage. Owner wants an approach **different from Fuke's** (his = hand-turned part + camera video). Must be effective, cheap, dependable.
- Research done: `docs/research.md` (2 rounds, sources listed). Lead candidate: **multi-signal gate, no CAD** in `docs/brainstorm.md` §5 = sheet size/holes (already built) + weight + DINOv2 photo match, unsure → person.
- Already-built code to reuse: `26C04/ocrbench` branch `claude/affectionate-meitner-swn48g` commit `6d77463` (`ocrbench parts`: sheet spec reader, ArUco mm measurement, SAM3 segmenter, pass/fail/cannot-check, SQLite registry of confirmed parts, calibrate). Tested on invented photos only.
- Usage Zero kit is committed here (`.claude/settings.json`, hook, CLAUDE.md block). `/reload-plugins` is not available in remote sessions, so add-ons load next session (hook) or from the first message via the environment setup script (`docs/cloud-setup-script.sh`).

## Session 2 (26 Nov)
- Usage Zero not active this session (no usage-zero agents, no /ponytail-review). Check setup script / hook.
- Network blocks arxiv.org, www.ncbi.nlm.nih.gov (and likely fordatis.fraunhofer.de): read abstracts only. Round 3 in `docs/research.md`.
- Found **MVIP**: public part dataset with photo + weight + size → test set for the lead candidate.
- Added `docs/brainstorm.md` §6 prototype plan (verification framing, near-twin impostors, CALIPER-style gate) and §7 Kimura questions draft.

- **Decision:** owner confirmed the multi-signal gate; port code here. Kimura already sent some CAD → used for expected weight (volume × density), exact size, later render references (§5b).

## Session 3 (26 Nov)
- Owner: no lab PC 26–27 Nov; no build yet — first a clear goal, research, plan, schedule.
- Wrote `docs/GOAL.md` (Kimura's ask, done-means, targets) and `docs/PLAN.md` (gate design, hardware ≈ ¥50k, test set, schedule to 13 Jan). CLAUDE.md points every chat to both.
- Research round 4 (sensors + conventional/novel methods) in `docs/research.md`. Added: backlight silhouette (shine-proof), scan gate, conformal/calibrated hold, tap test as experiment.

## Next
Follow `docs/PLAN.md` schedule row "26–29 Nov": code skeleton + MVIP prototype, Kimura questions, ask Prof. for scale + backlight.

## Rules
See `CLAUDE.md`. No Kimura data in the repo; estimates labelled; wrong parts accepted = 0; update the vault "Artifacts & Handover" note at session end.
