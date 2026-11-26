# Research: how others check "is this the right part?"

Web search, 26 Nov 2026. Numbers are what each source reports about itself; vendor pages are marketing. Not verified by us.

## What industry does

| Approach | Who / where | How it works | Fit for Kimura |
|---|---|---|---|
| **Image + weight** | NEC 画像・重量検品支援システム (2014, 3D objects 2015) | Camera photo matched to pre-registered images; scale weight matched to registered weight. Works without barcodes | High. Cheap, physics-based, catches near-twins that look alike |
| **Barcode + weight gate** | Fulfillment / 3PL guides | Scan to confirm item, weigh against expected, block shipment until both pass; outside tolerance → manual check | High for the "gate" idea: system blocks until checks pass |
| **Barcode + OCR + image (hybrid)** | Japanese logistics (Nsight) | Barcode for the ID, image for appearance; described as the common real-world setup | Medium. Our sheet already has barcodes (伝票No) |
| **Different-part detection without per-part master images** | Skylogiq (JP) | Detects 異品 in high-mix lines without switching master images per product | Worth reading: same problem as ours |
| **CAD-rendered reference** | QualitasTech (incoming inspection) | Render expected appearance from 3D CAD, compare | Needs CAD (= approach B) |
| **Direct part marking (DataMatrix)** | Aerospace/auto standard | Laser/dot-peen the ID onto the part | Most dependable, but changes Kimura's process; laser cell ~$60–100/h outsourced |

## What research does

| Work | Idea | Reported result |
|---|---|---|
| CAD-free fine-grained part recognition via 3D Gaussian Splatting (Springer, 2026) | Frozen DINOv2 + small head, nearest reference view; references from turntable video, no CAD | 91.6% (10-shot), 75.5% (zero-shot), 18 near-identical parts |
| CALIPER (arXiv 2609.17820) | Model-free recognition of similar parts: appearance + **metric size profile** | Accuracy not read yet; authors say it fails when parts overlap in both look and size |
| SIP-17 sim-to-real | Train on synthetic CAD renders, test on real | Metal parts with similar colour are hard for synthetic-only training |
| AnomalyDINO (WACV 2025) | DINOv2 patch memory from 1 good image → anomaly score | Few-shot defect detection; could flag "this is not the reference part" |

## Round 2 (26 Nov)

| Source | Finding | Meaning for us |
|---|---|---|
| CALIPER (arXiv 2609.17820) | YOLOv8n-seg finds part → frozen DINOv2 + small head matches against reference photos → **size from depth only decides when the two best look-alikes are close**. CAD-free; references from a few RGB-D captures. 18 3D-printed parts | Same structure as our idea: appearance first, size (mm) as tie-breaker. We use marker + sheet size instead of depth |
| MVIP dataset (arXiv 2502.15448) | Multi-view, multi-modal industrial part recognition dataset | Possible public test data before Kimura data arrives |
| Engine-tube study (PMC10422286) | Compares visual ID methods for highly similar aircraft tubes | Similar "near-twin" problem; read for which method won |
| Real mix-up case (OKWave, JP) | Wrong part looked almost identical; mix-up happened **at packing**, bag by bag | Confirms the check belongs at packing, and near-twins are the real risk |
| Ricoh SC-10A work camera | Pattern matching flags similar/missing parts during assembly | Commercial proof that a camera at the workstation is accepted |
| Takasaki column (JP) | Photo-based "digital judgement standard": show the worker where the difference is | Our on-hold screen should show the reference photo next to the live one |
| Job shops / FAI (AS9102) | First Article Inspection on a part's first run; photos kept for repeat orders | Enrol references at the first run: the FAI moment = when a worker confirms a new part |

Not found: a public SME case combining weight + image for machined parts. Weight checks are standard in logistics, not yet documented for this.

## Round 3 (26 Nov, search snippets only — arxiv.org and ncbi.nlm.nih.gov blocked by session network)

| Source | Finding | Meaning for us |
|---|---|---|
| CALIPER | Confirmed: size only decides when the appearance margin (best vs 2nd best) is small ("margin-conditioned metric fusion"). 18 single-colour 3D-printed parts + robot-arm demo. Accuracy numbers not read yet | Copy the rule: photo first, size/weight decide only when top-2 photo scores are close. Their parts are plastic, not shiny metal |
| MVIP (Fraunhofer IPK, 2025) | 308 industrial part classes, 18 super-classes; 10 calibrated RGB-D cameras **+ a scale**; per-object **weight**, package size (W×H×L), text tags, masks. Reported >95% top-1 (secondary review, not checked) | **Best public test set for our gate**: has photo + weight + size for the same parts. Data: fordatis.fraunhofer.de handle 358 (licence not checked) |
| Engine-tube study (Sensors 2023, 10.3390/s23156779) | Near-identical unmarked tubes; compares keypoints (SIFT/ORB), silhouettes, geometric extent on a small demonstrator set. Winner not read | Silhouette + extent ≈ our marker-mm size check; read result when ncbi is reachable |
| Depth-NOCTIS | Adding depth size score to DINOv2 instance segmentation: +1.1 AP | Size helps, but modestly, when appearance already strong |

Still to read in full: CALIPER results table, engine-tube winner, MVIP licence + download size.

## Round 4 (26 Nov): sensors + conventional vs novel methods (2 web surveys; prices: src = cited listing, est. = unverified)

### Sensors worth adding to camera + scale

| Sensor | Catches | Cost | Shiny/oily metal | Fit |
|---|---|---|---|---|
| **Precision scale** (A&D EK30KL 3 kg × 0.1 g) | size, holes, Al vs steel | ¥39,980 (src, Monotaro) | oil adds grams → tolerance band | 5 |
| **Backlight silhouette** (LED panel under part; telecentric lens optional) | diameter, length, steps, through-holes, true scale | panel ¥5–10k est.; telecentric 0.5× ~£570 (src, Edmund) or ¥15–30k no-brand est. | **immune to shine** (shadow only) | 5 |
| **Acoustic tap / resonance** (USB mic + striker, FFT) | whole-part fingerprint: shape, mass, holes, material, heat treatment | ¥10–25k est. | irrelevant | 4 (novel; needs fixture + quiet spot) |
| Turntable / mirrors, 2–3 cameras | cross-holes, flats, threads hidden from top | ¥15–25k est. | glare varies per view | 4 |
| Magnet / Hall sensor | ferrous vs Al/SUS | ~¥1k est. | none | 4 (narrow but free) |
| Eddy-current conductivity | alloy, heat treatment | ¥200–500k used est. | none | 3 (only if material mix-ups happen) |
| Depth camera (RealSense D405 ~$259 src) | coarse 3D | low | **fails on specular metal** (Zivid) | 2 |
| Polarization, thermal, hyperspectral, XRF, laser profiler | — | high or weak effect on metal | — | 1–2 |

Commercial turnkey (Keyence IM-8000 ≈ $40k used, src) does the silhouette idea professionally: proof the signal works, not affordable.

### Methods

| Group | Method | Wrong-accepted story | Fit |
|---|---|---|---|
| Conventional | Barcode scan gate (sheet barcode vs bag/label) | deterministic; silent only if wrong part already in right bag | dropped 26 Nov (owner: out of scope, project = CAD matching) |
| Conventional | **Weight gate** (expected = CAD volume × density, or first good part) | separation computable from CAD | 4 |
| Conventional | Part-specific nest / go-no-go jig (3D printed) | physical refusal; costly per part | 3 (only for worst look-alike pairs) |
| Conventional | Commercial vision (Keyence IV4, Ricoh SC-10A, NEC image+weight) | vendor claims only; accept rate unpublished | 3 (budget) |
| Novel | **DINOv2 / AnomalyDINO reference match** (1–5 photos per part) | threshold toward hold; small features may be missed at low res | 5 |
| Novel | **Conformal calibrated rejection** around all scores | "0 wrong accepted in N impostor trials, 95% upper bound ≈ 3/N" | 5 |
| Novel | CAD render-and-compare / pose (FoundationPose, MegaPose) | may silently fit a near-twin; heavy | 3 (stretch: new parts) |
| Novel | VLM photo vs drawing | **silent hallucination** (GPT-4V 11% part description, Picard et al.) | 1 as gate |
| Novel | AR CAD-outline overlay for worker | human judgement | 2 (UX add-on) |

Key point: zero can't be proven, only bounded: N impostor trials with 0 accepted → 95% upper bound ≈ 3/N (rule of three). **To claim ≤ 1% we need ≥ 300 impostor trials.**

Sources round 4: https://www.monotaro.com/p/5737/6917/ · https://edmundoptics.co.uk/p/05x-65mm-wd-compacttl-telecentric-lens/18471 · https://www.keyence.com/products/measure-sys/image-measure/im-8000/models/im-8010 · https://blog.zivid.com/long-range-bin-picking-of-shiny-metal-in-large-bins-the-3d-data-challenge · https://www.mdpi.com/2076-3417/12/15/7648 · https://www.modalshop.com/ndt/ndt.asp?ID=103 · https://www.foerstergroup.com/en/sorting-of-alloys-and-pure-non-ferrous-metals-by-conductivity-measurement · https://www.keyence.com/solutions/application-selecting/?case_id=84 · https://rpc.ricoh.com/en/products/workprocess/sc-10a/point · https://jpn.nec.com/press/201507/20150723_02.html · https://arxiv.org/abs/2405.14529v3 · https://arxiv.org/abs/2107.07511 · https://arxiv.org/abs/2510.13037v1 · https://openaccess.thecvf.com/content/CVPR2024/html/Wen_FoundationPose_Unified_6D_Pose_Estimation_and_Tracking_of_Novel_Objects_CVPR_2024_paper.html · https://arxiv.org/pdf/2311.12668 · https://monoist.itmedia.co.jp/mn/articles/1903/19/news010.html

## Takeaways

1. Nobody serious relies on one camera image alone. Real systems combine **2+ independent signals** (image + weight, barcode + image, appearance + size).
2. **Weight** is the cheapest independent signal and is already used for exactly this (NEC, fulfillment).
3. **Size in mm + appearance** beats appearance alone for look-alike parts (CALIPER).
4. **CAD is optional**: DINOv2 nearest-reference works with a few real reference views.
5. The **gate** matters: block the shipment until checks pass; unsure → person.

## Sources

- Round 3: https://arxiv.org/html/2502.15448v1 · https://fordatis.fraunhofer.de/handle/fordatis/358 · https://mdpi.com/1424-8220/23/15/6779 · https://arxiv.org/pdf/2507.01463v4
- Round 2: https://arxiv.org/pdf/2609.17820 · https://arxiv.org/pdf/2502.15448 · https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10422286/ · https://okbizcs.okwave.jp/mori.nc-net/qa/q9475026.html · https://www.ricoh.co.jp/service/digital-manufacturing/media/article/detail06 · https://mbp-japan.com/gunma/monozukuri-takasaki/column/5206914/ · https://mpofcinci.com/blog/part-identification-best-practices-for-oems/ · https://mmsonline.com/articles/precision-metal-fabricator-depends-on-multimedia-software-to-maintain

- NEC image+weight: https://monoist.itmedia.co.jp/mn/articles/1411/19/news112.html · https://jpn.nec.com/logistics_service/logistics/pdf/ca_gazou_kenpin_leaf.pdf
- Fulfillment scan+weigh: https://racklify.com/encyclopedia/how-to-implement-weight-verification-in-a-fulfillment-center/ · https://cleverence.com/articles/3pl-business/order-verification-processes-to-ensure-accuracy-before-shipping-4837
- Hybrid barcode+OCR+image: https://www.nsight.jp/blog/shipping-verification-mis-shipment-prevention/
- Skylogiq 異品検出: https://www.skylogiq.co.jp/blog/20190507_matsushita/index.html
- QualitasTech CAD reference: https://qualitastech.com/app-notes/ai-powered-incoming-parts-inspection-high-mix-precision/
- DPM: https://todaysmachiningworld.com/?p=1501 · https://mmsonline.com/articles/direct-part-marking-enhances-product-traceability
- 3DGS + DINOv2: https://link.springer.com/article/10.1007/s00138-026-01945-3
- CALIPER: https://arxiv.org/pdf/2609.17820
- SIP-17: https://lacuna.tiptreesystems.com/work/towards-sim-to-real-industrial-parts-classification-with-synthetic-dataset/wrk_be39be06c5e924434b250ac8d1417405
- AnomalyDINO: https://arxiv.org/html/2405.14529v2
- Kimoknow CAD→detector: https://www.ff4eurohpc.eu/en/success-stories/2022111918551565/aiplatform_for_automated_training_of_object_detection_models_based_on_cad_data
