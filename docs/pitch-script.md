# Wednesday 2 Dec pitch — script (about 8 min + live demo)

Deck: https://claude.ai/artifact/2S5gJZ5vVB1MqBuGf85chU (speaker notes on every slide)
Results page: https://claude.ai/artifact/KrcKQH9aXgf71Y1jEHiY7s · Proposal: https://claude.ai/artifact/TLawsxfD8PqsviprLrZ3GL
Share all three from each page's Share menu before the meeting.

## Japanese lines (memorise these three)

1. **Opening (slide 1):** 「本日は、部品をCADと照合するシステムをご紹介します。」
   Honjitsu wa, buhin o CAD to shōgō suru shisutemu o goshōkai shimasu.
2. **Core idea (slide 4):** 「実物の重さと輪郭を測り、CADと比べます。迷った場合は、人が確認します。」
   Jitsubutsu no omosa to rinkaku o hakari, CAD to kurabemasu. Mayotta baai wa, hito ga kakunin shimasu.
3. **Close (slide 14):** 「シミュレーションでは、間違った部品の合格はゼロでした。次は実物で検証します。ありがとうございました。」
   Shimyurēshon de wa, machigatta buhin no gōkaku wa zero deshita. Tsugi wa jitsubutsu de kenshō shimasu. Arigatō gozaimashita.

## Flow

| # | Slide | Say (short) | Time |
|---|---|---|---|
| 1 | Cover: Is it really the part on the sheet? | Japanese line 1. | 0:20 |
| 2 | This week's result | 60 Kimura CAD files: 1,770 pairs (each vs every other), weight separates 1,759; 11 look-alike → 8 stopped automatically, 3 to a person; 0 wrong of 10,620 simulated. Steel assumed. | 0:50 |
| 3 | What it adds to Fuke | His camera + scale name the part; the CAD sets what to expect: no reference weighing, outline in mm, twin search. | 0:50 |
| 4 | Workflow | Sheet → camera → match → CAD → weigh → backlight photo → decide and log. | 0:50 |
| 5 | LED panel | Shadow instead of shiny metal: mm edges, no glare (86→94%), holes light up. | 0:40 |
| 6 | One check, step by step | Walkthrough, look-alike case → STOP. | 0:40 |
| 7 | **LIVE** worker screen | `cadcheck station`: OK / STOP / STOP / HOLD (table below). | 1:30 |
| 8 | Risk map, Kimura CAD | How the pairs are counted; why the 3 are held. | 0:40 |
| 9 | Weight, Kimura CAD | 0.4–14.5 kg; 20 kg scale is right; aluminium range if asked. | 0:30 |
| 10 | Simulated station, Kimura parts | Safe (0 of 10,620) but too careful (179/180 held): camera must be sized for big parts. | 0:40 |
| 11 | Why no turntable | Weight + outline already separate all but 3 pairs; heavy parts; glare; Fuke's hand turn shows the sides. | 0:30 |
| 12 | Next steps and requests | Lab this week; material per part, mixed-up pairs, 2 STEP files. | 0:30 |
| 13 | Close | Japanese line 3. Questions. Backup slides follow. | 0:20 |

## Live demo (slide 7): the worker screen

Start it before the meeting, open http://localhost:8765 in a full-screen browser (F11):

```
cadcheck station          # simulated station, realistic photos, two-photo glare removal, repeatable
```

Show these, in order (each answer appears in under a second; the first press of each pair is always the same photo):

| Sheet says | Put on the station | Screen shows | Say |
|---|---|---|---|
| SH-101 | SH-101 | **OK** | Right part: weight and outline match, no look-alike. |
| SH-101 | SH-102 | **STOP** | Step 3 mm longer: red edge, and weight +10 g. |
| SH-101 | SH-101A | **STOP** | Same shape, aluminium: the scale catches it. |
| BR-401 | BR-403 | **HOLD** | Mirror image: two CADs fit, so a person decides. Press “Right part” or “Wrong part”: it is logged. |
| FL-201 | FL-201 | **HOLD** | Honest limit: its twin FL-204 differs only by a blind hole. |

Tabs above the picture: Compare (shadow + CAD edge), Photo (what the camera took), CAD (expected shadow).
`cadcheck station --random` gives a fresh random photo each time, if someone asks “is it rehearsed?”.

### Terminal fallback

On the laptop, before the meeting (builds the cache, 35 s once):

```
git clone <private repo> && cd kimuraphase2
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
cadcheck demo        # first run builds the CAD library cache (~35 s)
```

During the pitch (each check under 1 s):

```
cadcheck demo                                  # six showcase checks
cadcheck demo --part SH-102 --sheet SH-101     # near-twin, step +3 mm → STOP
cadcheck demo --part SH-101 --sheet SH-101     # right part → OK
```

Backup if the laptop fails: slide 7 pictures + the results page.

## Likely questions

| Question | Answer |
|---|---|
| Real photos? | Not yet; next week in the lab. The realistic simulation adds glare, burrs, chamfers, dust, oil, JPEG, a paper marker and a webcam lens: still 0 wrong accepted; with two photos 94% of right parts pass. |
| What breaks it? | Glare on shiny tops can look like a hole. Fixed by a second photo with the panel off (reflections cancel); without it the part goes to a person, never STOP. |
| All our parts? | Weight is checked first; outlines only for CADs whose weight also fits. 214 CADs: 0.23 s per check (8.6 s without). |
| Parts without CAD? | They always go to HOLD; we will count how many. |
| Why not only a camera / AI? | Too few photos per part to train; shiny metal; the CAD exists from day one. |
| What about Fuke’s approach? | Strong where ours is weak (other sides). Score both on the same parts; combine. |
| Cost / speed? | ≈ ¥50,000; under 0.5 s per part on one PC. |
| Can it guarantee zero? | No one can prove zero; we report 0 of N with an upper bound (3/N), and unsure goes to a person. |
