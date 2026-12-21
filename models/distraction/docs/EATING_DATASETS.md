# Eating: datasets that match our camera, and the plan for a new eating model

2026-12-20. Why a fresh start: every eating attempt so far is in
[`action_v1/ir_report.md`](../action_v1/ir_report.md) and [`REPORT_v2.md`](../action_v1/REPORT_v2.md).
The best result was the GRU head, with 13/19 found on SynDD at 10–16 false alarms per hour; the
box detector found 0/19. The blocker named there is data. All our eating clips are SynDD daylight
monochrome, and no true-IR eating clip is on disk.

## Our camera (the target view)

Pi 160° NoIR camera at the centre, mirror height, looking back at the cabin, with active IR at
night. The driver is on the image right, at about 3/4 face. The passenger and rear seats are in view.
The image is gray, with strong fisheye distortion at the edges.

## Candidates

Facts come from web search results on 2026-12-20. This session's network could not open the
dataset pages or the papers (DNS refused), so each line marked *unverified* must be checked on
the dataset page before use.

| Dataset | Camera vs ours | IR / NIR | Eating label | Drivers | Access | Verdict |
|---|---|---|---|---|---|---|
| **Drive&Act**, `inner_mirror` view | **NIR camera at the rear-view mirror**, the closest real view to ours. Narrower lens than 160° (*unverified*). Car body in a lab, manual + automated driving. | yes, 850 nm active IR on every view | **`eating`**, plus `drinking`, `preparing_food`, `opening_bottle`, `closing_bottle` (mid-level, 34 classes) | 15 | Videos **already on D:** (`Data Sets\inner_mirror`, 2.1 GB). Annotations: registration form on driveandact.com | **Primary.** The only true-IR, mirror-view set with time-stamped eating. |
| SynDD A1, rear view | Rear-view mirror, normal lens | monochrome daylight, not active IR | `eating` (class 4) | 69 | on D:, already used | Second source, for more drivers. Already in `ir_split.json`. |
| 100-Driver | 4 cameras: front-left, front, front-right, side. **No mirror camera** found in the results. | NIR at night (224,942 NIR images) | **"Drinking / Eating (left / right)"**: one merged class (*unverified*) | 100 | request form, 100-driver.github.io | Weak. The view differs, eating is merged with drinking, and the data are still images (no time). Possible extra night-IR negatives only. |
| TICaM | **Wide-angle Azure Kinect at the rear-view mirror**, sees the whole cabin. Geometrically the closest to ours. | IR + depth + RGB | activity labels exist for driver and passenger; **eating not confirmed** | lab mock-up | vizta-tof.kl.dfki.de/cabin-dataset | Check the class list. If eating is there, it is the best FOV match and should be added. |
| DMD | face / body / hands cameras, IR | yes | no eating class (drinking yes) | 37 | form, dmd.vicomtech.org | Drinking and negatives only. |
| DAD | front + top, true IR | yes | none (drinking only) | ~31 (3 on D:) | GitHub | Already used as an IR false-alarm test. |
| DAOS (arXiv 2601.11990, 2026) | 4 views, RGB + IR + depth | yes | class list not seen (36 actions, 15 object types incl. boxes) | ? | arXiv | Check the class list: object boxes for food would help a detector. |
| PMOF (arXiv 2606.13910, 2026) | **overhead fisheye in a moving car** | not stated | passenger monitoring, no eating seen | 67 | arXiv | Fisheye domain only; not for eating labels. |

No public dataset matches all of these together: a 160° lens, mirror mount, night IR, and labelled
eating. Drive&Act `inner_mirror` comes closest on mount, IR and labels. We add the wide-lens look
with the fisheye conversion we already have (`domain.py`, `scripts/domain_convert.py`).

## What you need to do

1. **Drive&Act annotations** (blocking): register on driveandact.com and download the activity
   annotations, `activities_3s` mid-level CSVs, for the `inner_mirror` view. Put them in
   `D:\rtdms-data\raw\driveact\activities_3s\`. The videos you already have stay in place.
2. Optional: download the TICaM activity list and check it for eating. Do the same for the DAOS class list.

The new adapter `datasets.driveact(ann_root, video_root)` reads those CSVs. It merges the 3 s
chunks and the repeated split files into one span per annotation, and maps:

| Drive&Act | Our label |
|---|---|
| `eating` | eating |
| `drinking` | drinking |
| `sitting_still` | normal |
| `interacting_with_phone` | phone_in_hand |
| `preparing_food`, `opening_bottle`, `closing_bottle` | neg_preparing_food (food in hand, not at the mouth) |
| `fetching_an_object`, `placing_an_object` | neg_reaching |
| `putting_on_sunglasses`, `taking_off_sunglasses` | neg_hand_on_head |

The column names (`participant_id, file_id, annotation_id, frame_start, frame_end, activity`)
follow the dataset's documented format. They have **not** been checked against the real download;
the adapter raises an error if they do not match.

## Plan for the new eating model

> **Built (2026-12-21):** [`eating/README.md`](../eating/README.md) — how it works and the
> step-by-step run. What changed from the plan below, after the Drive&Act contact sheet showed
> ~2/3 of "eating" frames are food in the lap: crops come only from hand-at-mouth frames; the
> temporal part is a bite + chewing rule (tuned on val drivers) instead of a learned head; the
> mouth model's third class is **cup** so eating and drinking compete, and `eating.resolve`
> keeps the two from being reported together. 2026-12-21 (later): the same model can also
> serve drinking (P(cup) only, one inference for both), behind a gate: it replaces `held_food3`
> only if it catches at least as many drinks with no more drinking false alarms on the val drivers.


Pi budget first (`.cursor/rules/pi-performance-pipeline.mdc`). The face mesh and wrists are
already computed every frame, so the model reuses them and adds one small crop model.

1. **Per-frame cues (no new network):** wrist-to-mouth distance in face widths, `jaw_open`, lip
   gap, and head pitch. Add the chewing band power from the existing `ChewingDetector`
   (1–2 Hz jaw rhythm, lips closed).
2. **Mouth crop classifier**: YOLO26n-cls, INT8 NCNN, 96–128 px. It runs only on frames with a hand
   at the mouth. Classes: `food_at_mouth` / `empty_hand_at_mouth` / `none`. The training crops come
   from Drive&Act `eating` spans (true NIR, mirror view), with the fisheye warp applied, plus SynDD.
   Negatives are `neg_preparing_food`, drinking, yawning with a hand at the mouth (the main false
   alarm last time) and hand-on-face.
3. **Temporal head**: a ~4 s window. Eating is *repeated* hand-to-mouth bites followed by chewing.
   A yawn is one long open mouth without chewing; drinking has a cup and no chewing. The head is a
   small GRU or gradient-boosted model on per-frame cues + crop scores, exported to ONNX or JSON.
   It outputs `P(eating)` + quality. **Fusion owns the threshold.**
4. **Splits by driver:** Drive&Act 15 drivers → 10 train / 2 val / 3 test; SynDD keeps
   `ir_split.json`. Report results per dataset; the Drive&Act test is the headline, because it is
   the only true-IR one.
5. **Release gate:** recall per event and false alarms per hour on held-out Drive&Act drivers. Also
   false alarms on DAD IR and on the SynDD yawning / singing / talking clips. Then the in-car test
   with the real camera (`IN_CAR_TEST_PROTOCOL.md`, own clips are test-only).
