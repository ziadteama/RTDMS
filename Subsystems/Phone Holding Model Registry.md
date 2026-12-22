# Phone in hand — research registry (21 Dec 2026)

[[Phone In Hand Plan]] · [[Texting Handoff]] · [[Texting Model Transfer]] · [[Texting Body Pose]]

Research input to Step 3 (possession labels and candidate models) of [[Phone In Hand Plan]]. That plan owns sequencing; this note only records models, weights, licences and datasets.

**Decision so far** No published model or dataset detects "driver holding a phone" from a mirror-mounted IR camera out of the box. The documented industry pattern is a crop around each wrist (pose) and each ear (face landmarks), a small "holding a phone" classifier on those crops, and a persistence rule of about 1–5 s before alerting. Use large models only offline on the laptop to label public training data. On the Pi, run our own small crop classifier at about 5 Hz. Skeleton tracking stays as the crop anchor and supporting evidence.

**User decisions (21 Dec 2026)**
- This model's job is a phone held in either hand. A phone resting in the lap or on a mount stays negative here. "Driver keeps looking at a resting phone" becomes a separate gaze signal in fusion later.
- Planning assumes about 2 s to the alert instead of 1 s, in exchange for far fewer false alarms. The project objective "phone alert within 1 s" needs a matching update in the team docs.

Every figure below is **cited** from the linked source unless marked **measured** (ours) or **checked** (re-read in the primary document on 21 Dec 2026). All sources were accessed 21 Dec 2026. Nothing was downloaded except public PDFs and web pages. No images were uploaded anywhere. See [[Texting Model Transfer]] for the earlier local model trials and [[Texting Body Pose]] for skeleton evidence.

## Deployed systems and published methods

| Source | What it does | Reusable for RTDMS |
|---|---|---|
| [Netradyne patent US 2025/0381975](https://patents.google.com/patent/US20250381975A1/en) (checked) | Wrist keypoint, crop around the wrist, classify "holding a smartphone", accumulate over frames. A phone raised into the windscreen view counts as distraction even when gaze is forward. Camera behind the rear-view mirror. | Closest match to our design. Pending US patent, so note it for any commercial path. |
| [Seshadri et al., CVPR-W 2015](https://openaccess.thecvf.com/content_cvpr_workshops_2015/W11/papers/Seshadri_Driver_Cell_Phone_2015_CVPR_paper.pdf) | SHRP2 naturalistic driving, 356×240 camera below the rear-view mirror. Face landmarks anchor crops beside each ear; HOG + AdaBoost; 93.86% accuracy for phone at the ear (cited). | Ear-anchored crops cover calls when the wrist is hidden. |
| [SMART Hands, arXiv 2301.05838](https://arxiv.org/abs/2301.05838) (checked) | HRNet wrists, crops around each wrist, CNN names the held object (phone, beverage, tablet, none). 98% (cited), but on a 4-camera RGB rig. | Wrist-crop object classifier design. |
| [arXiv 2512.22298](https://arxiv.org/abs/2512.22298) (checked) | Raspberry Pi 5 CPU, INT8, about 16 fps end to end, NIR camera at the dashboard or mirror. Explicit look-alike classes (grooming, control panel). Alert only when confidence is high and sustained for about 1 s, with a lower release threshold. | Look-alike classes and hysteresis. Shows a Pi 5 NIR budget is achievable. |
| [FHWA-HRT-24-078](https://rosap.ntl.bts.gov/view/dot/79738) | VTTI naturalistic study. HRNet pose; phone class in a 25-class cabin detector at 56.0% mAP. The mirror view hid the left wrist more often. | Expect weak full-frame phone detection; prefer the better-seen arm. |
| [Motive / VTTI 2023 benchmark](https://vtechworks.lib.vt.edu/server/api/core/bitstreams/6d4b6449-5654-40df-8351-338184bab4d4/content) | Motive-funded, one driver, test track. Phone-call alerts Motive 95%, Samsara 38%, Lytx 28% (cited). Alert after 5 s above 25 mph. | Scripted test sequences: call, 45° texting, lap texting. |
| [Samsara study](https://www.samsara.com/pdf/docs/samsara-ai-detection-algorithms.pdf) | Samsara-funded. Phone held at least 5 s. Phone at ear 90% day, 75% dark (cited). Monitoring starts only above 5 mph for 1 minute. | Vehicle-state gating. Contradicts VTTI's 38%. |
| [Nauto / VTTI report](https://vtechworks.lib.vt.edu/server/api/core/bitstreams/e7b3ea38-5ee6-4309-9c3e-6fd91575e57e/content) | Alerts at 2.5, 4 and 5.5 s of distraction. Average time to alert about 3–3.7 s (cited). | Industry persistence range. |
| [Seeing Machines Guardian](https://seeingmachines.com/wp-content/uploads/2025/12/Guardian-Insights-Report-2024-25.pdf) | IR gaze; phone use mainly through gaze time-sharing. Human analysts confirm phone events. | Human review of every event. |
| [Cipia FS10](https://fleetsafe.com.au/wp-content/uploads/2024/03/Cipia-FS10-Plus-Datasheet-1.pdf) | 940 nm monochrome global-shutter camera; alerts when the driver is holding the phone. Method not published. | Confirms the IR camera choice. |
| Acusensus enforcement cameras ([TfNSW](https://www.parliament.nsw.gov.au/lcdocs/submissions/66382/0007%20Transport%20for%20NSW.pdf), [NSW answer](https://www.parliament.nsw.gov.au/parliamentary-business/questions-answers-tracking-details?id=105694)) | AI screening then human review. 8,569 of 155,641 flagged in 2024 not confirmed (cited). Documented false positives: a food box on a lap, a phone-case card holder. | Look-alike negatives to include. |

## Euro NCAP 2026 (checked)

- [Protocol v1.2](https://cdn.euroncap.com/cars/assets/Euro_NCAP_Protocol_Safe_Driving_Driver_Engagement_v1_2_ebce03a443.pdf) §1.2.3: "Phone use is a specific type of short distraction (or visual attention time sharing) event where the driver's repeated gaze is towards their mobile phone." Basic positions include driver knee, lap, dashboard-mounted phone and OEM charge port. Advanced positions include phone held on the wheel and phone held in view of the road or cluster.
- [SD-201 v1.1](https://cdn.euroncap.com/cars/assets/sd_201_driver_monitoring_dossier_guidance_v11_4fbc6a9531.pdf) results table: phone-use guidance values are **0.05 false alerts per hour** (naturalistic unscripted driving, every detection reviewed) and **60% true-positive rate**, marked "indicative only and NOT a pass criteria".
- Our development proxy measured 38.27 false starts per labeled other-action hour (measured, [[Texting Body Pose]]), so false alarms are the dominant gap.
- Euro NCAP counts gaze toward a resting phone as phone use. Our user decision keeps that out of this model and hands it to a future fusion gaze signal.

## Models and weights

| Candidate | Relevant output | Weights | Licence (code / weights / data) | Role |
|---|---|---|---|---|
| [Hands23](https://github.com/EvaCheng-cty/hands23_detector) (NeurIPS 2023) | Per hand: contact state, touched-object box, hold vs touch, grasp type | `model_hands23.pth`, 468 MB. Server TLS certificate expired, so pin the hash. | MIT / unstated / CC BY-NC 4.0 | **First offline labeller.** detectron2, so build under WSL2. |
| [UPT](https://github.com/fredzzhang/upt) (CVPR 2022) | HICO-DET cell_phone verbs: hold (HOI 285), talk_on (288), text_on (289) | `upt-r50-hicodet.pt`, `upt-r50-vcoco.pt` on Google Drive | BSD-3 / same / HICO research only | Second-opinion labeller. Pure PyTorch, easiest on Windows. Detector trained on colour photos. |
| [PViC](https://github.com/fredzzhang/pvic), [GEN-VLKT](https://github.com/YueLiao/gen-vlkt), [CDN](https://github.com/YueLiao/CDN) | Same HICO outputs | Google Drive | BSD-3 / MIT / Apache-2.0 | Alternative labellers |
| Grounding DINO, OWLv2 (Hugging Face) | Phone boxes from a text prompt | Yes | Apache-2.0 | Phone-box labeller, matched to Hands23 object boxes |
| Qwen3-VL 4B/8B | Yes/no "is the driver holding a phone" on a crop | Yes, safetensors | Apache-2.0 | Tie-breaker. A 2026 ICCAS abstract reports a LoRA-tuned 2B at 95.5% on in-cabin IR (unverified). |
| [BPJDetPlus](https://huggingface.co/HoyerChou/BPJDet) `ch_contact_s` | Hand linked to body, contact state incl. object contact | 25 MB `.pt` | GPL-3.0 + Ultralytics terms | Starting weights or design for a Pi-sized model |
| [100DOH](https://github.com/ddshan/hand_object_detector) | Hand contact with a portable object | Official links dead (issues #37, #38); third-party mirrors only | MIT / MIT / non-commercial | Fallback only. ONNX export broken. |
| [DAOS / AOR-Net](https://arxiv.org/abs/2601.11990) | Holding vs picking up a phone, RGB + IR + depth | Not released | — | Design reference; ask the authors for data |
| QPIC, HOICLIP, egocentric hand models | — | No weights / no licence / wrong viewpoint | — | Reject |

Weights policy (user decision): pickle checkpoints only on the laptop, SHA-256 recorded, loaded with `torch.load(weights_only=True)` in a separate environment after reading the code. A file that needs full unpickling is blocked.

## Pi runtime facts (cited, standalone, not concurrent)

- Arm YOLO26n runtime: 36.6 ms at 640 px on Pi 5 ([HF card](https://huggingface.co/Arm/Arm-Runtime-for-YOLO26-on-Raspberry-Pi-5)). ONNX Runtime 123–166 ms; NCNN FP16 65 ms; LiteRT INT8 55.7 ms ([Ultralytics guide](https://docs.ultralytics.com/guides/raspberry-pi/)). Runtime licence unverified; weights AGPL.
- MediaPipe palm detector + hand landmarker: about 25–50 ms on Pi 5. Only worth adding if pose wrists prove insufficient.
- Licence-clean detector options: RF-DETR (Apache-2.0, no Pi numbers), D-FINE, YOLOX, NanoDet, PicoDet. DEIMv2 is non-commercial.
- Every number here is single-model. Gate any decision on concurrent measurement with face at 15 fps (see `.cursor/rules/pi-performance-pipeline.mdc`).

## Datasets

| Dataset | IR / view | Drivers | Possession labels | Use |
|---|---|---|---|---|
| SynDD2 / AI City 2024 Track 3 (already local) | IR, near the rear-view mirror | 69 labelled (A1) | Actions only; starts padded up to 10 s | Training drivers for labelling; development replay. Licence bans production use of trained models. |
| [Drive&Act](https://driveandact.com/) (already local) | NIR centre mirror | 15 | Reach / interact / place phone triplets with times | Pickup and release boundaries |
| [100-Driver](https://100-driver.github.io/) | Night NIR, 4 views | 100 | Talk / text classes only | Large NIR training set; needs signed form |
| [3MDAD](https://sites.google.com/view/ihsen-alouani/datasets) (Night IR2 already local) | Night IR, dashboard and side | 19 night | Actions only | Night check |
| [TICaM](https://vizta-tof.kl.dfki.de/) | ToF IR, wide front | 13 | MobilePhone boxes; `using_phone` intervals | Small detector sanity set |
| [Hands23 data](https://github.com/ddshan/hands23_data/) | RGB, not in a car | — | **Explicit** hold vs touch | Labeller training domain only |
| HICO-DET / V-COCO | RGB web images | — | cell_phone hold / talk_on / text_on | Already used in `direct-v1` |
| DMD | IR and depth removed in the 2026 release | 14 usable | Action proxy | Reject for IR |

**Gap no public dataset fills:** explicit held / not-held labels for an IR driver seen from the mirror, the hard negatives (mounted phone, phone on lap or seat, empty hand near the ear, cup held like a phone), and a frame-accurate onset of holding. Every in-car dataset is non-commercial.

## Mapping to our measured failures

| Measured failure | Explanation from the research | Implication |
|---|---|---|
| Phone detector 39/80 fresh events, 30 starts over 0.78389 h (measured) | A held phone is small in a full frame; FHWA's cabin detector managed only 56% mAP on phones | Classify enlarged wrist and ear crops instead of finding the phone in the full frame |
| Hard wrist gate 29/80 (measured) | Wrist often hidden at the ear or by the mirror geometry | Add ear-anchored crops from face landmarks; never require a detector box to line up with a wrist |
| Held-object score on proposals raised starts to 67 (measured) | Trained on colour V-COCO crops around true boxes | Train on IR crops at the wrist and ear anchors with look-alike classes |
| 0.39 s experimental dwell | Industry uses 1–5 s plus hysteresis and vehicle-state gating | Plan around about 2 s (user decision) |

## Proposed next direction (to be planned)

1. Label SynDD A1 training drivers offline: Hands23 contact + Grounding DINO / OWLv2 phone box, Qwen3-VL as tie-breaker, images in RAM only.
2. Human review of a sample, including the unlabeled hard negatives.
3. One small classifier on crops around both wrists (skeleton) and both ears (face mesh) at about 5 Hz, ONNX on the Pi.
4. About 2 s persistence with a lower release threshold; no wrist requirement.
5. Replay on the same development set against the measured phone-only (39/80, 30 starts) and optional-pose (40/80, 32 starts) controls. Independent evaluation still needs explicit possession labels and a frozen protocol.
