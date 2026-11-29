# Level B lab checklist (Mon 30 Nov / Tue 1 Dec)

Goal: real parts with their CAD, real backlight photos, scored by `cadcheck`. Result for Wednesday:
"N real photos of K parts: X wrong parts accepted, Y right parts passed", plus one live check.
Time: about 2 h 15 min (30 min setup, 10 min lens calibration, 60 min photos, 30 min run and record).

**Data rules:** CAD files, photos and overlay pictures stay on the lab PC (a folder outside the repo, e.g. `D:\kimura\levelB\`). Nothing from Kimura goes to GitHub, the cloud or a chat. Write down only anonymous totals.

## Before you go (at home)

- [ ] Print `docs/marker_40mm.pdf` at **100% / actual size**, not "fit to page". Measure the 100 mm ruler: it must read 100 mm (±0.5). Cut along the grey line. Print 2 copies.
- [ ] Print `docs/checkerboard_15mm.pdf` at 100%. Check one square is 15 mm. Tape it **flat** onto stiff card (a bent board spoils the calibration).
- [ ] Charge a tablet (10 inch or larger). Find a plain white full-screen image and a plain black one (switch between them without moving the tablet). Turn off auto-lock and auto-brightness, and set brightness to maximum.
- [ ] Bring a tape measure, a little masking tape, and a scale with 0.1 g steps (a kitchen scale is fine for now).
- [ ] On the lab PC: `git pull`, then `python -m venv .venv`, `.venv\Scripts\activate`, `pip install -e .`, `cadcheck demo` (should print 6 lines, under 1 s each).

## Pick the parts (first 10 min in the lab)

- [ ] Choose 3–5 lab parts **that have a CAD file**. A look-alike pair is worth the most.
- [ ] Copy each CAD to `D:\kimura\levelB\cad\<part_no>.step` (STEP, STP or STL). The file name must be the part number.
- [ ] If a part is not steel, write `D:\kimura\levelB\cad\materials.csv`:
  ```
  part_no,material
  ABC-123,aluminium
  ```
  (materials: steel, stainless, aluminium, brass)
- [ ] Weigh each part 3 times and write down the weights.

## Set up the station (20 min)

- [ ] Tablet flat on the table, white screen on. Turn off the ceiling light straight above it.
- [ ] **Shade the station from room light** (a cardboard box with the top and front open, or a dark cloth over the stand). Shiny tops reflect room light; a white reflection can look like a hole. In the simulation this was the one thing that broke a measurement.
- [ ] Camera on its stand, **looking straight down** at the middle of the screen.
- [ ] **Frame it so only the white screen fills the picture.** The tablet frame and the table should not show; if they touch the edge, they are ignored, but a frame inside the picture is not.
- [ ] Measure **camera height**: lens front to screen surface, in mm. Write it down (this is `--cam-h`).
- [ ] Fix focus and exposure (manual if possible). The screen should look white, the part black, with sharp edges.
- [ ] Put the marker at the **left edge** of the screen, flat, at least 3 cm from where parts go. Tape it down at the corners.
- [ ] Put a small tape mark at the screen edge pointing to the centre (not in the middle: tape there would be in the picture).

## Lens calibration (10 min, once per camera position)

- [ ] Hold the checkerboard card under the camera and take **15 photos**: tilt it (up to about 30°), move it to the corners and the middle, keep the whole board in the picture and sharp.
- [ ] Run:
  ```
  cadcheck calib D:\kimura\levelB\calib\*.jpg --out D:\kimura\levelB\camera.json
  ```
  It prints the reprojection error; under 0.5 px is good, over 1 px: retake (blur, bent card, board cut off).
- [ ] From now on add `--camera D:\kimura\levelB\camera.json` to every `check` and `session` command.
- [ ] If the camera, zoom or focus changes, calibrate again.

## First check (5 min)

- [ ] Photo of one part in the middle, then:
  ```
  cadcheck check --cad D:\kimura\levelB\cad\<part>.step --photo shot1.jpg --marker-mm 40 --weight <g> --cam-h <mm> --library D:\kimura\levelB\cad --camera D:\kimura\levelB\camera.json --photo-off shot1_off.jpg --picture check1.png
  ```
- [ ] Look at `check1.png`: dark = measured shadow, blue = CAD edge agrees, red = more than 1 mm off.
- [ ] Warnings to act on:
  - `no ArUco marker found`: marker out of view, blurred or creased. Refocus or reprint.
  - `camera not square to the panel`: level the camera.
  - `part is close to the marker`: move the marker further out.
  - Right part with outline above 1 mm: recheck `--cam-h`, check `--camera` is given, keep the part near the centre, check focus.
  - "holes differ" on a part with no holes: a reflection on the top face. Shade the station more.

## Photos (60 min)

Folder `D:\kimura\levelB\session1\photos\`. For each part, about 10 photos:

- [ ] 2 photos first, for calibration (`--calibrate` uses the first rows of the CSV, so put 1–2 per part at the top).
- [ ] Then 8 photos: turn the part to a new angle each time, flip it over if it can lie on both faces, place it up to 1 cm off centre, lay it down the way a worker would.
- [ ] Never put a hand in the picture. Keep the part off the marker.
- [ ] **Two photos per placement:** one with the white screen, then (without touching anything) one with the tablet showing a **black** screen. Name them `001.jpg` and `001_off.jpg`. The difference removes reflections of room light, the main cause of false "holes" in the simulation. Keep camera exposure fixed between the two.
- [ ] Fill in `D:\kimura\levelB\session1\shots.csv` as you go:
  ```
  photo,sheet,weight_g,true_part,photo_off
  photos/001.jpg,ABC-123,401.3,ABC-123,photos/001_off.jpg
  ```
  `sheet` = the part the sheet would name, `true_part` = what is really on the panel; for normal photos they are the same. Wrong-part trials (every other CAD) are generated automatically.

## Live worker screen with the camera (15 min, after the photos)

- [ ] PC and tablet on the same network (e.g. the PC's hotspot). Find the PC's IP (`ipconfig`).
- [ ] Start: `cadcheck station --cad-dir D:\kimura\levelB\cad --cam-h <mm> --camera D:\kimura\levelB\camera.json --camera-index 0 --lan`
  (camera not found: try `--camera-index 1`; a scale on USB: add `--scale-port COM3`)
- [ ] On the tablet, open `http://<PC IP>:8765/panel`, tap once (full screen). The worker screen should show "Panel connected (2 photos)".
- [ ] On the PC, open `http://localhost:8765`. The Live tab shows the camera.
- [ ] Choose the sheet's part number, place the part, type the weight, press **Check part**. The tablet flashes black for the second photo by itself.
- [ ] If results look wrong only in live mode, raise `--settle 1.0` (the camera needs longer after the panel switches).
- [ ] Photos taken this way are saved in `out\station\` on the PC (stay local).

## Run and record (20 min)

- [ ] Score the session:
  ```
  cadcheck session D:\kimura\levelB\session1 --cad-dir D:\kimura\levelB\cad --cam-h <mm> --camera D:\kimura\levelB\camera.json --calibrate <number of calibration rows>
  ```
- [ ] Copy the four printed lines (right part, wrong part, outline fit; no part numbers) into `docs/HANDOFF.md` and the vault note.
- [ ] Look at 3–4 pictures in `session1\out\`. Any right part with red edges: note why (blur, glare, burr, chamfer, wrong `--cam-h`).
- [ ] Optional for Wednesday: pick one part for a live `cadcheck check` in front of the engineers (Kimura's own part, on the lab PC).

## Write down (anonymous)

| Item | Value |
|---|---|
| Parts (count) / photos | |
| Camera height (mm) / mm per px | |
| Right parts: OK / HOLD / STOP | |
| Wrong-part trials: OK / HOLD / STOP | |
| Outline fit of right parts: median / max (mm) | |
| What went wrong (glare, burrs, focus…) | |

Also try one session **without** `--camera` and compare: in the simulation the lens calibration cut the right-part outline error by about half.
