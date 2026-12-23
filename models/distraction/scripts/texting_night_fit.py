"""Offline 3MDAD Night IR development fit. Training frames only; no held-out scoring.

Reads the sorted BASE/extra/night-six.json list and basename TIFFs in
BASE/extra/3mdad-ir2. Decoded frames stay in RAM. Each driver fold
(driver - 1) % 5 trains a fresh texting_wide_fit.build(True) with a 16-way
head, then writes OUT/night-dev/fit-v1/fold-{k}.onnx and fold-{k}.json.
"""

import argparse
import hashlib
import json
import zlib

import cv2
import numpy as np
import onnxruntime as ort
import torch
from texting_wide_data import BASE, OUT
from texting_wide_fit import build, epoch, prepare
from torch import nn

FOLDS = 5
EPOCHS = 6
SEED = 411
CLASSES = 16
DRIVERS = 19
ACTIONS = 16
STEP = 6
PROBE = 8
PARITY = 0.001
DEST = OUT / "night-dev" / "fit-v1"
LUT = np.rint(np.sqrt(np.arange(256) * 255)).astype(np.uint8)


def need_int(value, label):
    if type(value) is not int:
        raise ValueError(label)
    return value


def parse_row(row):
    keys = {"driver", "action", "frame", "name", "crc"}
    if not isinstance(row, dict) or set(row) != keys or not isinstance(row["name"], str):
        raise ValueError("manifest")
    driver = need_int(row["driver"], "driver")
    action = need_int(row["action"], "action")
    frame = need_int(row["frame"], "frame")
    crc = need_int(row["crc"], "crc")
    name = f"IR2_SUB{driver}ACT{action}F{frame}.tiff"
    if row["name"] != name or not 0 <= crc <= 0xFFFFFFFF:
        raise ValueError("name")
    return driver, action, frame, name, crc


def manifest():
    # Same night-six contract as texting_night_coverage. That module imports FaceMesh.
    rows = json.loads((BASE / "extra" / "night-six.json").read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("manifest")
    parsed = [parse_row(row) for row in rows]
    if parsed != sorted(parsed):
        raise ValueError("unsorted")
    groups = {}
    for item in parsed:
        groups.setdefault((item[0], item[1]), []).append(item)
    expected = {(d, a) for d in range(1, DRIVERS + 1) for a in range(1, ACTIONS + 1)}
    if set(groups) != expected:
        raise ValueError("groups")
    for items in groups.values():
        frames = [item[2] for item in items]
        if frames != [1 + STEP * j for j in range(len(frames))]:
            raise ValueError("frames")
    return groups


def decode(name, crc):
    path = BASE / "extra" / "3mdad-ir2" / name
    raw = path.read_bytes()
    if zlib.crc32(raw) != crc:
        raise ValueError("crc")
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None or image.ndim != 2 or image.dtype != np.uint16:
        raise ValueError("image")
    grey = cv2.medianBlur((image >> 8).astype(np.uint8), 3)
    small = cv2.resize(grey, (256, 192), interpolation=cv2.INTER_AREA)
    return LUT[small]


def load():
    images, labels, drivers = [], [], []
    for (driver, action), items in manifest().items():
        for item in items:
            images.append(decode(item[3], item[4]))
            labels.append(action - 1)
            drivers.append(driver)
    return np.stack(images), np.asarray(labels, np.int64), np.asarray(drivers, np.int64)


def chosen(fold):
    if fold is None:
        return list(range(FOLDS))
    if type(fold) is not int or not 0 <= fold < FOLDS:
        raise ValueError("fold")
    return [fold]


def split(drivers, fold):
    drivers = np.asarray(drivers, dtype=np.int64)
    assigned = (drivers - 1) % FOLDS
    train = np.flatnonzero(assigned != fold)
    hold = np.flatnonzero(assigned == fold)
    train_ids = sorted(set(drivers[train].tolist()))
    hold_ids = sorted(set(drivers[hold].tolist()))
    expect_hold = [d for d in range(1, DRIVERS + 1) if (d - 1) % FOLDS == fold]
    expect_train = [d for d in range(1, DRIVERS + 1) if d not in set(expect_hold)]
    leaked = set(train_ids) & set(hold_ids)
    if (
        not len(train)
        or not len(hold)
        or len(train) + len(hold) != len(drivers)
        or train_ids != expect_train
        or hold_ids != expect_hold
        or leaked
    ):
        raise ValueError("split")
    return train, hold, train_ids, hold_ids


def class_weights(y):
    y = torch.as_tensor(y, dtype=torch.int64).reshape(-1)
    if y.numel() == 0 or int(y.min()) < 0 or int(y.max()) >= CLASSES:
        raise ValueError("class")
    counts = torch.bincount(y, minlength=CLASSES)
    if int(counts.min()) < 1:
        raise ValueError("class")
    return (y.numel() / counts.float()).sqrt()


def ids_sha(ids):
    return hashlib.sha256(json.dumps(list(ids), separators=(",", ":")).encode()).hexdigest()


def fresh():
    net = build(True)
    net.classifier[-1] = nn.Linear(1024, CLASSES)
    return net.cuda().to(memory_format=torch.channels_last)


def train(images, labels):
    if len(images) < 2:
        raise ValueError("split")
    torch.manual_seed(SEED)
    torch.set_num_threads(3)
    torch.backends.cudnn.benchmark = True
    x = torch.from_numpy(np.ascontiguousarray(images))
    y = torch.from_numpy(np.ascontiguousarray(labels))
    net = fresh()
    weights = class_weights(y).cuda()
    opt = torch.optim.AdamW(
        [
            dict(params=net.features.parameters(), lr=0.00035),
            dict(params=net.classifier.parameters(), lr=0.001),
        ],
        weight_decay=0.01,
    )
    scaler = torch.amp.GradScaler("cuda")
    for i in range(EPOCHS):
        torch.manual_seed(SEED + i)
        loss = epoch(net, opt, scaler, x, y, weights)
        if not np.isfinite(loss):
            raise ValueError("nonfinite training")
    return net


def export_net(net, sample, path):
    torch.onnx.export(
        net,
        sample,
        path,
        input_names=["grey"],
        output_names=["logits"],
        opset_version=17,
        dynamo=False,
    )


def logit_error(net, path, inp):
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2
    session = ort.InferenceSession(str(path), opt, providers=["CPUExecutionProvider"])
    worst = 0.0
    with torch.no_grad():
        for row in inp:
            batch = row[None]
            native = net(batch).numpy()
            exported = session.run(None, {"grey": batch.numpy()})[0]
            if native.shape != (1, CLASSES) or exported.shape != (1, CLASSES):
                raise ValueError("export shape")
            worst = max(worst, float(np.max(np.abs(exported - native))))
    if not np.isfinite(worst) or worst > PARITY:
        raise ValueError("export mismatch")
    return worst


def save_json(path, payload):
    part = path.with_suffix(".part")
    part.write_text(json.dumps(payload), encoding="utf-8")
    part.replace(path)


def publish(net, images, fold, train_ids, hold_ids):
    net = net.cpu().eval()
    n = min(PROBE, len(images))
    inp = prepare(torch.from_numpy(np.ascontiguousarray(images[:n])))
    if tuple(inp.shape[:2]) != (n, 1):
        raise ValueError("probe")
    DEST.mkdir(parents=True, exist_ok=True)
    final = DEST / f"fold-{fold}.onnx"
    part = final.with_suffix(".part")
    try:
        export_net(net, inp[:1], part)
        error = logit_error(net, part, inp)
    except Exception:
        part.unlink(missing_ok=True)
        raise
    part.replace(final)
    report = dict(
        fold=fold,
        sha256=hashlib.sha256(final.read_bytes()).hexdigest(),
        train_sha256=ids_sha(train_ids),
        heldout_sha256=ids_sha(hold_ids),
        train_drivers=list(train_ids),
        heldout_drivers=list(hold_ids),
        logit_error=error,
    )
    print(report, flush=True)
    save_json(DEST / f"fold-{fold}.json", report)
    return report


def run(fold=None):
    picks = chosen(fold)
    cv2.setNumThreads(1)
    images, labels, drivers = load()
    plan = []
    for k in picks:
        train_idx, _hold, train_ids, hold_ids = split(drivers, k)
        class_weights(labels[train_idx])
        plan.append((k, train_idx, train_ids, hold_ids))
    reports = []
    for k, train_idx, train_ids, hold_ids in plan:
        net = train(images[train_idx], labels[train_idx])
        reports.append(publish(net, images[train_idx], k, train_ids, hold_ids))
        del net
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fold", type=int)
    run(parser.parse_args().fold)


if __name__ == "__main__":
    main()
