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

## Takeaways

1. Nobody serious relies on one camera image alone. Real systems combine **2+ independent signals** (image + weight, barcode + image, appearance + size).
2. **Weight** is the cheapest independent signal and is already used for exactly this (NEC, fulfillment).
3. **Size in mm + appearance** beats appearance alone for look-alike parts (CALIPER).
4. **CAD is optional**: DINOv2 nearest-reference works with a few real reference views.
5. The **gate** matters: block the shipment until checks pass; unsure → person.

## Sources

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
