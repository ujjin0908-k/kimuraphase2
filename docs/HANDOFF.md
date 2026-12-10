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

## Session 4 (26 Nov)
- Owner: no barcode; core = match part to CAD. Wednesday 2 Dec = pitch to engineers next to Fuke's plan.
- Proposal page (with §10 vs Fuke): https://claude.ai/artifact/TLawsxfD8PqsviprLrZ3GL (`docs/proposal.html`).
- Built `cadcheck` (Level A): `src/cadcheck/`, 8 tests, `.venv` local. Results page: https://claude.ai/artifact/KrcKQH9aXgf71Y1jEHiY7s (`docs/demo-results.html`).
  Test run: 0/3,640 wrong accepted (library setting); right parts 195/280 OK, 85 HOLD (83 from indistinguishable twin pairs), 0 STOP; 139/140 OK for parts without such a twin; 0.58 s/part. Stress test (twin CAD missing): 78 accepted, all blind-hole / mirror / flange-on-edge pairs.
- shortcut: simulated photos are cleaner than real ones (no glare, burrs, oil edges); upgrade = Level B lab photos.
- shortcut: no photo-vs-render check yet; blind holes and mirror parts go to HOLD.

## Session 4b (26 Nov)
- `cadcheck demo`: live showcase, < 1 s per check (library cached in out/library.pkl).
- Pitch deck (14 slides, EN + JP subtitles, speaker notes): https://claude.ai/artifact/2S5gJZ5vVB1MqBuGf85chU
- Script + 3 Japanese lines + Q&A: `docs/pitch-script.md`.

## Session 4c (26 Nov)
- Level B tools: STEP/IGES loading (`load.py`, cascadio, metres→mm, closed-mesh check); marker sheet `docs/marker_40mm.pdf`; marker masking + tilt + proximity warnings; border blobs ignored; `check --picture`; `cadcheck session` scores a folder of real photos with automatic wrong-part trials. 11 tests pass.
- Checklist: `docs/levelB-checklist.md`.
- shortcut: no lens-distortion correction; build checkerboard calibration if right parts show 0.5–1 mm off near picture edges.

## Session 4d (26 Nov)
- Realistic station (`--condition realistic|realistic_calibrated`): glare, burrs, 0.5 mm chamfers, dust, oil, ±0.05% size, JPEG 85, paper marker, webcam lens k1 −0.15.
- Lens calibration: `cadcheck calib-sheet` (`docs/checkerboard_15mm.pdf`), `cadcheck calib`, `--camera` on check/session. Recovers k1 within 5% from 12 board photos.
- Fixes found by the realistic run: rotation search also from outer outline (glare holes misled it); STOP needs two checks (weight grossly off, or outline incl. holes off AND weight off; glare cannot change weight); outline limit from typical fits, capped 1 mm. Full rerun under the final rule (27 Nov) matches the recompute exactly.
- Results (each station 280 right / 3,640 wrong trials): wrong accepted 0 / 0 / 0; right stopped 0 / 0 / 0; right OK 67.5% / 59.6% / 59.6%; no-twin parts 96.4% / 86.4% / 86.4%. Calibration: passing-part fit median 0.60 → 0.28 mm (decisions same at 1 mm limit). Glare = main new HOLD cause (28).
- Results page v2, deck v7, proposal updated.

## Session 5 (27 Nov): optimizations 1 + 2
- Weight first (lazy outline fits in `gate.Evidence.fit`): a CAD whose weight doesn't fit is never outline-matched; verdicts identical (test). `cadcheck scale --n 200`: 214 CADs → 0.23 s per check (max 0.46) vs 8.6 s matching all.
- Two photos (panel on − panel off, `measure.panel_light`): glare cancels. `realistic_twoshot`: 0/3,640 wrong, 0 right stopped, no-twin parts 94.3% (was 86.4%), worst right-part fit 0.63 mm (was 20), OK limit 0.4 mm (was 1.0), 0.54 s/part. `--photo-off` on check, `photo_off` column in session CSV; checklist updated (tablet white then black).
- Clean rerun with weight-first: same verdicts, 0.41 s/part.
- Results page v4, deck v8, proposal, pitch script updated.

## Session 6 (27 Nov): worker screen
- `cadcheck station`: local web app (http://localhost:8765, stdlib server, `station_app.py` + `station_ui.html`). Sheet card (part no., material, sample order/qty), expected-from-CAD tiles, camera view with Compare/Photo/CAD tabs, big OK/HOLD/STOP (EN + JP) with instruction, checks with gauges (weight vs tolerance, outline vs limit, look-alikes), plain-language reasons (EN + JP), HOLD buttons log the person's decision to out/station/decisions.csv, session counts + history.
- Simulation (default realistic two-shot) is repeatable: n-th check of a (sheet, part) pair → same photo (seed 1; most seeds give the same showcase verdicts). `--random` for fresh photos. Real mode: `--cad-dir --cam-h --camera`, upload photo + panel-off photo + weight.
- Live camera (29 Nov): `--camera-index 0 --lan`: USB camera (focus/exposure locked, newest frame), tablet as backlight at /panel switched white/black automatically for the two photos, optional A&D scale over serial (`--scale-port`). `--camera-index fake` = test camera for the full flow without hardware. Untested on a real camera until the lab (settle time, exposure lock vary by camera).

## Comparison vs overlap ranking (29 Nov, `cadcheck compare`, same 672 clean simulated photos)
- Overlap (reimplemented from Fuke's description: 300 hemisphere views/part, size ignored, ±25% size filter, '?' if gap < 0.01): 1 photo: 79/8,736 wrong accepted, 12% of photos confidently wrong (mirror brackets, hole moved 5 mm, bore +1 mm), 20% right accepted, 68% '?'. 24-frame average: 0/364 wrong, 21% right accepted, 79% '?'.
- CAD check, 1 photo: 0/8,736 wrong accepted, 66% right accepted (rest HOLD).
- Caveat: his real system uses hand-rotated video (more views); small 24-frame sample (28 groups).

## Risk map (29 Nov)
- `cadcheck riskmap [--cad-dir D:\kimura\cad]`: every CAD pair compared by weight (CAD) and outline (mm, usual resting position, holes included); look-alike = outer shape within 5 mm; verdict = the station's rule (STOP: weight >5× tol, or outline ≥1.5 mm and weight off; else HOLD). Demo (74 invented parts, 2,701 pairs): 113 look-alike pairs, 105 STOP, 8 HOLD (exactly the benchmark's hard twins). Page: https://claude.ai/artifact/LnT5eMUTkk87T1aT8QMrG1
- On Kimura CAD (lab PC): gives "of your N parts, these pairs could be confused; X caught automatically, Y need a person". Anonymous totals only outside the lab.
- Deck v11: new slide 8 "What the worker sees" (screenshot). PPTX via Share → Export.

## Session end (30 Nov)
- Vault: [[North Star - Capstone]] + [[Schedule - Capstone]] created (goal, done list, dated tasks); handover note updated.
- Pages: status deck (7 slides) https://claude.ai/artifact/6v7UP9Gp3kfZiUpbYrx6aW · weekly report week 9 https://claude.ai/artifact/KeZ6yAd437BgYZN3h7EJ5p · worker screen demo https://claude.ai/artifact/8Z8NxE55ncmk2VNGo3uyUM · risk map https://claude.ai/artifact/LnT5eMUTkk87T1aT8QMrG1 · pitch deck v12 https://claude.ai/artifact/2S5gJZ5vVB1MqBuGf85chU · results v5 https://claude.ai/artifact/KrcKQH9aXgf71Y1jEHiY7s

## Session 7 (1 Dec): Kimura's 62 STEP files, offline on the owner's laptop
- Lab PC: Windows application control blocks cascadio, gmsh and scipy csgraph DLLs → cannot read STEP there. Work moved to the owner's laptop (offline, CAD stays local).
- Loader: STEP via cascadio, fallback gmsh; welds face seams (0.001/0.01 mm), rejects patched soups; 60/62 files load (2 not closed solids).
- Build: library built in parallel, cached per folder signature (`out/cad_library.pkl`, shared by riskmap/bench/station); only the 24 likeliest poses clustered; pose merge 0.25 mm (= one 0.2 mm grid cell; at 0.15 mm rolling poses of tessellated round parts never merged and the lying pose was dropped).
- New: `cadcheck weights` (CAD weights, scale capacity/resolution, `--measured`), `bench --cad-dir` (simulated station on a real CAD folder, anonymous totals, progress), `station --cad-dir --sim-cad`, `cadcheck screen` (marker/black/checkerboard images for a tablet, no printer).
- Results on Kimura CAD (60 parts, anonymous; weights assume steel = estimates):
  - Risk map: 1,770 pairs, 11 look-alike, 8 STOP, 3 HOLD.
  - Weights: 0.4–14.5 kg, median 4.8 kg; 45/60 over 3 kg → EK30KL dropped, M20K (20 kg × 10 g) fits; weight alone separates 1,759/1,770 pairs (0.1 g adds 1).
  - Bench (realistic two-shot, cal 1 / test 3): wrong accepted 0/10,620; right parts OK 1 / HOLD 179 / STOP 0.
- shortcut: simulated station is sized for small parts (160 × 240 mm at 0.1 mm/px); Kimura parts force ~0.21 mm/px → 2–4 mm outline error → HOLD. Upgrade: size the field/camera for the parts and scale the outline limit with resolution, then re-run bench.
- Decks updated: pitch (risk map, weights, real-CAD bench slide 13, cost, need, plan, Fuke row) and status deck; pitch-script flow table renumbered (18 slides).

## Session 8 (2 Dec): pitch day — deck rework, materials, walkthrough
- Pitch deck (https://claude.ai/artifact/2S5gJZ5vVB1MqBuGf85chU) reworked to 13 slides: cover → this week's result (Kimura 60 CAD) → what it adds to Fuke → workflow (sheet → camera → match → CAD → weigh → backlight photo → decide) → LED panel → setup (marker, checkerboard, camera height) → 3D walkthrough → live worker screen → risk map (pairs explained) → weights (steel/aluminium range) → safe but too careful (bench) → why no turntable → close. Green palette (guess at KUAS; real mid-term template not seen). No "you/your". The owner removed the next-steps slide. 12 earlier slides saved in `docs/pitch-backup-slides/`.
- Framing: Fuke's camera + scale name the part; the CAD check adds the reference (expected weight + outline in mm from the sheet part's CAD, no reference weighing, twin search → HOLD). Fuke also weighs: not a new signal, the CAD reference is.
- Aluminium worst case (all 60 as aluminium): 0.15–5.0 kg, 16 over 3 kg; M20K cannot separate 17 pairs (steel 11), 0.1 g scale 10 (both) → weight separates 1,753–1,759 of 1,770.
- New: `cadcheck materials --pdf <sheets> --cad-dir <CAD> [--write]` reads JIS material codes from the sheet PDFs' text layer (local, anonymous totals), writes materials.csv; cast_iron density added; pypdf dependency. Not yet run on Kimura's PDFs (owner to run; unknown whether sheets carry 材質 or are scans).
- Worker screen restyled (plant HMI look, system fonts, offline). 3D walkthrough https://claude.ai/artifact/PKV3SKFLP2YSyNND2XgXzC (numbers match the worker screen, Japanese, offline copy `docs/station-walkthrough.html`).
- LED panel: Amazon JP LED tracing table A3 (匠彩 / Shosai, stepless dimming, USB) chosen; thin acrylic → glass/acrylic sheet on top for heavy parts; printed ruler border must stay outside the frame.
- Open: Fuke's weight reference (table/CAD vs weighed sample?) decides how strong "no reference weighing" is; owner's own turntable reasons (slide built from data); 2 STEP files not closed; materials per part; station sizing for large parts (shortcut from session 7); real mid-term template.

## Session 8, after the pitch (2–8 Dec)
- Risk map pages: demo (74 invented parts) https://claude.ai/artifact/LnT5eMUTkk87T1aT8QMrG1 ; Kimura's own map is only on the owner's laptop (`out\riskmap.html`, part numbers inside: never upload, email, OneDrive or chat).
- Sharing with teammates: options given — show in person; an anonymised copy (part numbers → P01–P60) via a `riskmap --anonymous` option (not built yet, owner to decide); full copy only by USB/in person with supervisor or Kimura OK.
- No code changes since `6b4ca8b`. Lab results, materials run and pitch feedback not recorded here yet.

## Session 9 (9–10 Dec): scale arrived, weight-only link to Fuke
- Status: scale arrived; LED panel not yet → outline check on real parts untested. Scale model/step and interface (USB/serial?) still to confirm; default `--step-g 10`.
- Weekly report week 10: https://claude.ai/artifact/CQ2vS8Gt1hMt9JD39HEFTX (have / connect now / waiting).
- Built `src/cadcheck/link.py` (`0a0a4ed`): `cadcheck link` = local HTTP `POST /check {sheet, recognized, weight_g}` → OK/HOLD/STOP from the sheet part's CAD weight; `cadcheck weigh` = one check by hand. Rules: camera ≠ sheet → STOP; > 5× tol → STOP; > tol → HOLD; another CAD's weight fits too → HOLD; no CAD → HOLD; else OK. Tol = max(0.6 g, step) + 0.5 %. Optional A&D serial scale (`--scale-port`, untested on hardware). Log `out/link_log.csv`. CAD weights cached `out/link_weights.json`. Guide for Fuke: `docs/fuke-link.md`; one-page guide https://claude.ai/artifact/6CvxGyycu3wkLuiHkbcaha . 20 tests pass.
- shortcut: weight-only gate gives OK when no other CAD weight fits; outline (LED) and parts without CAD not covered. Upgrade when the LED panel arrives: add the outline check behind the same endpoint.

## Session 10 (10 Dec): risk map fitted to the agent judge (team `26C04/cad-match`, branch `feature/agent-judge`)
- His new work: a local model (Ollama; gemma4:12b thinking off, 11/12 clips at 10 s; qwen 27B 12/12 at 3-4 min) names which of 68 CADs a hand-spun clip shows, using tools (cut-out frames, size in mm at hand height, outline rank, CAD table: size/round axis/through-holes/volume/box fill, CAD drawings, radius profile, overlay). In his live app. Weak spots (his report): no model says "none" for the part without CAD; look-alike pairs; hole counts from the mesh unreliable; confidence 0.9-1.0 even when wrong.
- Built `src/cadcheck/spinrisk.py` + `cadcheck riskmap --spin [--cad-dir] [--step-g 10]`: risk map for HIS camera instead of the backlight station. Camera look-alike = sizes within 25 % (hand height ±20 %), proportions within 0.10, same roundness. Per pair: what separates them (holes, box fill, outer/bore radius along the axis ≥ 1 mm and where) and what the weight link does → tiers weight-stop / weight-hold / ai-only / person. Writes `out/spinrisk.html|csv` and `out/lookalikes.json` (part numbers inside: laptop only). Demo library (14 invented parts): 20 look-alikes → 10 g scale: stop 4, hold 6, ai-only 5, person 5; 0.1 g: stop 8, hold 7, ai-only 1, person 4. 21 tests pass.
- Enriched his agent (same `spinrisk.py` copied to `agent/`), commit `03d097c` on new branch `feature/agent-judge-riskmap` in cad-match, pushed 10 Dec (no PR): `--riskmap` adds tool `lookalikes(part)` (choice's look-alikes, what to check, CAD weights, scale reading if clips.csv has `weight_g`); `--checklist` makes the model list feature checks, and code turns a clear mismatch into "none" (his report's next step 1); `spinrisk.py --runs` checks his earlier wrong answers against the map. Defaults unchanged. 2 tests with a stand-in model; not run with a real model or his CAD cache.
- shortcut: thresholds (25 %, 0.10, 1 mm, fill 0.08) are first guesses from his hand-height spread; upgrade = tune with `--runs` on his 22-config results (every past CAD-for-CAD mistake should be a listed pair).
- shortcut: mirror parts / moved holes land in "person" (no CAD number differs); upgrade = a hole-position or view-difference feature if they matter.

## Session 10b (10 Dec, for the 11 Dec company test, no scale)
- Owner's idea: the risk map groups look-alikes in advance, so the AI does not search all 68 CADs: it takes the look-alike group of the clip and compares only inside it; the screen shows the AI's choice, what it could be mistaken for and the difference.
- cad-match `feature/agent-judge-riskmap` commit `f2d0de2` (pushed): `agent/dashboard.py` (http://localhost:8780) runs beside his live app and only reads its files (`results/spin_live/agent_log.csv`, `agent/<time>/`), builds the no-scale risk map in the background; shows per part the AI answer, cut-out + CAD drawing, reason, could-be-mistaken-for + differences, the clip's group (top 3 outline + look-alikes, outline scores), whole map (families, pairs). Group search = `lookalike_group` tool, `run.py --groups` / `live.py --agent-groups`, default OFF (his app unchanged). `spinrisk.py --no-weight --clips agent/clips.csv` checks without a model whether the right part is inside the group. `spinrisk.py` synced here (`--no-weight`, families, group_for, coverage). Tests: 4 in cad-match (stand-in model, invented parts), 21 here. Dashboard screenshot checked on invented parts; never run on his PC / real clips.
- shortcut: group = top 3 outline matches + their look-alikes; if the outline puts the right part outside all three groups the AI cannot find it. Upgrade = more seeds or size-filtered seeds, decided by `--clips` coverage.

## Session 10c (10 Dec night): dashboard cleaned up, reviewed
- Dashboard: Worker tab = cut-out + part number + one plain hint (look-alike + what to look at / no look-alike / person checks); Details, Risk map, History in tabs (Digital Agency dashboard guidebook site blocked here; its main principles applied from memory).
- Review (independent): no break in live.py/run.py/matrix.py defaults. Fixed: Python ≤3.11 SyntaxError in tools.py (nested f-string; would have stopped the AI check), false "no look-alike" while map builds / unknown part / case, stale "checking", half-written files, old cache format, live folder path, atomic writes. cad-match `61a6366`, 6 tests on Python 3.10 and 3.13.
- `agent/compare_runs.py A B`: accuracy without vs with group search, clip by clip. **Accuracy with vs without the risk map is not measured yet** (needs his PC + Ollama).
- Deck for the engineers (8 slides, not in any repo): AI-check-risk-map.pptx, sent in chat.

## Next
0. Tonight/before the test on his PC: `python agent/spinrisk.py --no-weight --clips agent/clips.csv` (coverage) and `run.py --groups` on the 15 clips; use `--agent-groups` live only if both are at least as good. Tomorrow: `start_live.ps1` + `python agent/dashboard.py`. Tell him about `feature/agent-judge-riskmap`. On his PC: `python agent/spinrisk.py --runs results/agent_runs` (anonymous totals: how many of his past mistakes are in the map), then `run.py --riskmap --checklist` on the 15 clips. On the laptop: `cadcheck riskmap --spin --cad-dir C:\kimura\levelB\cad` (totals only).
1. On the laptop: update the code (link.py, cli.py, fuke-link.md; plus materials.py, weights.py, cad.py if not yet), start `cadcheck link`, weigh real parts 3× each and check the verdicts; `cadcheck weights --measured` for CAD vs real weight.
2. With Fuke: agree how his program sends the part number (HTTP snippet in docs/fuke-link.md, or a file/other input to add).
3. Confirm the scale's step and port; LED panel delivery date; then the outline test on real parts.
4. `cadcheck materials` on the sheet PDFs; Kimura: materials, 2 STEP re-exports.
5. Decide how to share the Kimura risk map with the team (`riskmap --anonymous` if wanted).

## Rules
See `CLAUDE.md`. No Kimura data in the repo; estimates labelled; wrong parts accepted = 0; update the vault "Artifacts & Handover" note at session end.
