"""Local review of original Drive&Act training/validation frames. Saves annotations only."""

import argparse
import json
import zipfile
from pathlib import Path

import cv2
import numpy as np


def samples(index, split):
    if split not in {"train", "val"}:
        raise ValueError("test split is locked")
    for file, video in sorted(index.items()):
        if video["split"] != split:
            continue
        for event, info in video["events"].items():
            action = info["activity"]
            if action not in {
                "interacting_with_phone",
                "talking_on_phone",
                "sitting_still",
                "using_multimedia_display",
                "fetching_an_object",
                "writing",
            }:
                continue
            for a, b in info["spans"]:
                for frame in range(a + min(15, (b - a) // 2), b, 60):
                    yield file, event, frame, action


def select(view):
    name = "Phone box - drag and Enter, Esc cancels"
    x, y, w, h = cv2.selectROI(name, view, showCrosshair=True, fromCenter=False)
    cv2.destroyWindow(name)
    if w * h == 0:
        return None
    name = "Click hand contact, N absent, U unknown"
    point = []

    def click(action, x, y, flags, param):
        if action == cv2.EVENT_LBUTTONDOWN:
            point.append([x / view.shape[1], y / view.shape[0]])

    cv2.namedWindow(name)
    cv2.setMouseCallback(name, click)
    cv2.imshow(name, view)
    while not point:
        k = cv2.waitKey(25) & 255
        if k in (ord("n"), ord("u")):
            point.append([] if k == ord("n") else None)
        if k == 27:
            cv2.destroyWindow(name)
            return None
    cv2.destroyWindow(name)
    cv2.imshow("Y interaction, N other, U unknown", view)
    k = cv2.waitKey(0) & 255
    cv2.destroyWindow("Y interaction, N other, U unknown")
    return dict(
        phone=[x / view.shape[1], y / view.shape[0], w / view.shape[1], h / view.shape[0]],
        contact=point[0],
        interaction={ord("y"): True, ord("n"): False}.get(k),
        usable=True,
    )


def review(folder, split):
    data = json.loads((folder / "index.json").read_text())
    dest = folder / f"{split}-review.json"
    done = json.loads(dest.read_text()) if dest.exists() else {}
    title = "B box | N confirmed no phone | U uncertain | X unusable | Q save and stop"
    with zipfile.ZipFile(folder / "inner_mirror.zip") as archive:
        last = None
        for file, event, frame, action in samples(data, split):
            key = f"{file}:{event}:{frame}"
            if key in done:
                continue
            if file != last:
                # Reference the existing source video, never write sampled frames.
                source = folder / file
                if not source.exists():
                    if not source.resolve().is_relative_to(folder.resolve()):
                        raise ValueError("unsafe archive path")
                    source.parent.mkdir(parents=True, exist_ok=True)
                    temp = source.with_suffix(".part")
                    temp.write_bytes(archive.read(file))
                    temp.replace(source)
                cap = cv2.VideoCapture(str(source))
                last = file
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame)
            ok, bgr = cap.read()
            if not ok:
                raise ValueError("decode failure")
            view = letterbox(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), 768)
            while True:
                cv2.imshow(title, view)
                k = cv2.waitKey(0) & 255
                if k in [ord("q"), 27]:
                    return
                label = {
                    ord("n"): dict(phone=[], contact=[], usable=True),
                    ord("u"): dict(usable=None),
                    ord("x"): dict(usable=False),
                }.get(k)
                if k == ord("b"):
                    label = select(view)
                if label is not None:
                    break
            done[key] = dict(**label, activity=action)
            tmp = dest.with_suffix(".tmp")
            tmp.write_text(json.dumps(done))
            tmp.replace(dest)


def letterbox(gray, size):
    h, w = gray.shape
    factor = size / max(w, h)
    w, h = round(w * factor), round(h * factor)
    result = np.zeros((size, size), np.uint8)
    x, y = (size - w) // 2, (size - h) // 2
    result[y : y + h, x : x + w] = cv2.resize(gray, (w, h), interpolation=cv2.INTER_AREA)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--split", choices=["train", "val"], default="train")
    args = p.parse_args()
    try:
        review(args.folder, args.split)
    finally:
        cv2.destroyAllWindows()
