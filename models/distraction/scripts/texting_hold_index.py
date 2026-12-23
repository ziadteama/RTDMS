"""Index training hand-object pairs. COCO-only candidates are unverified."""

import json
import zipfile
from collections import Counter, defaultdict

from texting_wide_data import OUT

ROOT = OUT / "direct-v1"


def build(data, vc):
    licenses = {s["id"]: s for s in data["licenses"]}
    names = {c["id"]: c["name"] for c in data["categories"]}
    images = {i["file_name"]: i for i in data["images"] if i["license"] in (1, 2, 4, 5)}
    objects = defaultdict(set)
    cells = []
    for a in data["annotations"]:
        category = names[a["category_id"]]
        objects[a["image_id"]].add(category)
        if category == "cell phone" and not a["iscrowd"]:
            cells.append(a)
    rows = []

    def add(im, box, label):
        x, y, x2, y2 = box
        if min(x2 - x, y2 - y) < 12:
            return
        rows.append(
            dict(
                image=im["file_name"],
                box=box,
                label=label,
                license=licenses[im["license"]],
                credit=im["flickr_url"],
                source=im["coco_url"],
            )
        )

    for row in vc["annotations"]:
        im = images.get(row["file_name"])
        if not im:
            continue
        for a, o, b in zip(row["actions"], row["objects"], row["boxes_o"], strict=True):
            if vc["classes"][a] != "hold obj":
                continue
            name = vc["objects"][o]
            if name == "cell phone":
                add(im, b, "held_phone")
            elif (
                name in {"remote", "cup", "bottle", "book"}
                and "cell phone" not in objects[im["id"]]
            ):
                add(im, b, "held_" + name)
    lookup = {i["id"]: i for i in images.values()}
    for ann in cells:
        i = ann["image_id"]
        if i in lookup and "person" not in objects[i]:
            x, y, w, h = ann["bbox"]
            add(lookup[i], [x, y, x + w, y + h], "unknown_review_only")
    return rows


if __name__ == "__main__":
    with zipfile.ZipFile(ROOT / "annotations_trainval2014.zip") as archive:
        data = json.load(archive.open("annotations/instances_train2014.json"))
    result = build(data, json.loads((ROOT / "vcoco.json").read_text()))
    (ROOT / "pairs.json").write_text(json.dumps(result))
    print(Counter(row["label"] for row in result), len(set(row["image"] for row in result)))
