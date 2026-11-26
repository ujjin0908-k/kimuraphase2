# CLAUDE.md

Private Phase 2 workspace for Capstone group 26C04 (KUAS), client Kimura Industry. Owner: ENKHBAYAR Anu-Ujin (AI integration lead). Teammates do not have access; share results, not this repo, until the owner decides.

## Goal

**Every chat: read `docs/GOAL.md` first, then `docs/PLAN.md`, and steer all work toward that goal.**

Phase 2: check that the physical part in front of the worker is the part on the instruction sheet (生産指示書). Phase 1 (OCR → 4 fields → EDI) lives in `26C04/ocrbench`; the part number from Phase 1 tells us which part to expect.

## Status

Lead approach chosen 26 Nov (multi-signal gate, `docs/brainstorm.md` §5). Plan and schedule: `docs/PLAN.md`.

Existing related work:
- Sheet-based part check (no CAD): `26C04/ocrbench` branch `claude/affectionate-meitner-swn48g`, commit `6d77463` (`ocrbench parts ...`). Tested on invented photos only.
- Team SAM3 test: 98% of 193 frames masked, 6 part types, no training, 0.17 s/frame (still photos).
- Hand-rotation + one camera design deck and feasibility page (links in the vault note "Artifacts & Handover").

## Rules

- Never commit Kimura data: sheet images, part photos, CAD files, ground truth, EDI credentials, API keys. Keep them in local folders outside the repo and OneDrive; commit only synthetic fixtures.
- Never open, read or display real sheet images or Kimura files; write code against them and report only anonymous totals.
- Models that see Kimura data run locally (lab PC, RTX 5070 Ti). Cloud services need Kimura's approval.
- Main score: wrong parts accepted = 0. Unsure → on hold (a person checks), never a guess.
- Percentages not measured on a test set are estimates and must be labelled as such.
- Keep the owner's Obsidian handover note ("Artifacts & Handover" in `ujjin0908-k/obsidian-vault`) up to date at the end of each session.

<!-- usage-zero:start -->
## Usage Zero

Set up by Usage Zero. Edit outside this block; the dashboard and `/usage-zero:setup` rewrite only the part between the markers.

- **Router:** before a non-trivial task, pick a tier. Easy (search, grep, reading long files or logs) goes to the `usage-zero:haiku-scout` subagent, including any search across more than a few files. Medium (summaries, commit messages, docs, clear single-file edits) goes to `usage-zero:sonnet-writer`. Hard or unclear work stays in the main session. When unsure, treat it as hard. Tiny edits are done directly.
- **Token diet:** never read a file over about 2,000 lines whole (grep, then read line ranges). Subagents return short summaries, never raw output. When a chat gets long or changes topic, suggest `/usage-zero:handoff` and a fresh chat.
- **Caveman:** reply tersely by default (caveman lite): no preamble, no recap, no filler, keep every fact, command, path and error exact. Full explanations only when asked to explain or walk through something. "stop caveman" turns it off.
- **Ponytail:** after building, run `/ponytail-review` before other reviews. Record known limits as `shortcut: <limit>, <when to upgrade>`.
- **Graphify:** if `graphify-out/GRAPH_REPORT.md` exists, read it before grepping, and use `graphify query "..."` for "how does X connect to Y" questions. After changing code, run `graphify update .` (code only, no model tokens). Don't build a graph until there is real code, and never point it at notes.
<!-- usage-zero:end -->
