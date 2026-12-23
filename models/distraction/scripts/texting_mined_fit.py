"""Paired train-only fit of base vs OOF-mined MobileNetV3-Small. No val or test.

API
---
fit(images, labels, p) -> dict
    images: uint8 array (N, 192, 256), already-cleaned train crops in RAM.
    labels: raw SynDD actions 0..15, length N.
    p: out-of-fold P(texting) float array, length N, aligned to images/labels.
    Trains two fresh ImageNet models from texting_wide_fit.build(True) with the
    same seed, augment, cosine schedule and per-epoch shuffle. Targets are
    texting_wide_data.group(labels). Both use CrossEntropy(reduction='none') and
    the same class weights. The mined run multiplies a sample by 2 when it is a
    negative with p>=0.15 or a positive with p<=0.1, then divides the weighted
    sum by the sum of those sample weights. Five CUDA AMP epochs, channels_last.
    Writes OUT/mined-v1/{base,mined}/final.pt, training.pt (optimizer resume +
    data fingerprint), mirror.onnx (grey -> logits [N,8], opset 17, dynamo=False)
    and export.json (sha256). Parity is checked on a small train slice.
"""

import hashlib
import json

import numpy as np
import onnxruntime as ort
import torch
from texting_wide_data import OUT, group
from texting_wide_fit import build, prepare
from torch.nn import functional as F

EPOCHS = 5
SEED = 411
BATCH = 80
HARD_NEG = 0.15
HARD_POS = 0.1
BOOST = 2.0
SMOOTH = 0.02
SHAPE = (192, 256)
TEXTING = (1, 2)
SLICE = 8
PARITY = 0.001
DEST = OUT / "mined-v1"
VARIANTS = (("base", False), ("mined", True))


def fingerprint(images, labels, p):
    digest = hashlib.sha256()
    digest.update(f"{EPOCHS}:{SEED}:{HARD_NEG}:{HARD_POS}:{BOOST}:{SMOOTH}".encode())
    for array in (images, labels, p):
        packed = np.ascontiguousarray(array)
        digest.update(str(packed.dtype).encode())
        digest.update(np.asarray(packed.shape, np.int64).tobytes())
        digest.update(packed.tobytes())
    return digest.hexdigest()


def check(images, labels, p):
    images = np.asarray(images)
    labels = np.asarray(labels)
    p = np.asarray(p, dtype=float)
    n = len(images)
    if images.dtype != np.uint8 or images.shape != (n, *SHAPE) or n == 0:
        raise ValueError("images")
    if labels.shape != (n,) or not np.isin(labels, np.arange(16)).all():
        raise ValueError("labels")
    if p.shape != (n,) or not np.isfinite(p).all():
        raise ValueError("p")
    return images, labels.astype(np.int64), p


def targets(labels):
    labels = np.asarray(labels)
    if labels.ndim != 1 or not np.isin(labels, np.arange(16)).all():
        raise ValueError("labels")
    return group(labels.astype(np.int64))


def class_weights(grouped):
    y = torch.as_tensor(grouped, dtype=torch.int64)
    counts = torch.bincount(y, minlength=8).float().clamp_min(1)
    return (len(y) / counts).sqrt()


def extra(grouped, p, mined):
    grouped = np.asarray(grouped)
    p = np.asarray(p, dtype=float)
    weights = np.ones(len(grouped), dtype=np.float32)
    if mined:
        pos = np.isin(grouped, TEXTING)
        weights[(~pos) & (p >= HARD_NEG)] = BOOST
        weights[pos & (p <= HARD_POS)] = BOOST
    return weights


def reduce(per, sample_w):
    sample_w = sample_w.to(dtype=per.dtype)
    return (per * sample_w).sum() / sample_w.sum()


def save_pt(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    torch.save(payload, part)
    part.replace(path)


def save_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    part.replace(path)


def epoch(net, opt, scaler, x, y, sample_w, class_w):
    net.train()
    losses = []
    for idx in torch.randperm(len(x)).split(BATCH):
        if len(idx) < 2:
            continue
        batch = prepare(x[idx].cuda(), True)
        target = y[idx].cuda()
        extra_w = sample_w[idx].cuda()
        opt.zero_grad(set_to_none=True)
        with torch.autocast("cuda", dtype=torch.float16):
            per = F.cross_entropy(
                net(batch), target, weight=class_w, label_smoothing=SMOOTH, reduction="none"
            )
            loss = reduce(per.float(), extra_w)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        losses.append(loss.detach())
    return float(torch.stack(losses).mean())


def resume(net, opt, sched, scaler, path, digest):
    if not path.exists():
        return 0
    saved = torch.load(path, weights_only=True, map_location="cpu")
    if saved.get("fingerprint") != digest:
        return 0
    net.load_state_dict(saved["net"])
    opt.load_state_dict(saved["opt"])
    sched.load_state_dict(saved["sched"])
    scaler.load_state_dict(saved["scaler"])
    return int(saved["epoch"])


def train_variant(name, mined, x, y, p, class_w, digest):
    folder = DEST / name
    folder.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(SEED)
    torch.set_num_threads(3)
    torch.backends.cudnn.benchmark = True
    net = build(True).cuda().to(memory_format=torch.channels_last)
    weights = class_w.cuda()
    sample_w = torch.from_numpy(extra(y.numpy(), p, mined))
    opt = torch.optim.AdamW(
        [
            dict(params=net.features.parameters(), lr=0.00035),
            dict(params=net.classifier.parameters(), lr=0.001),
        ],
        weight_decay=0.01,
    )
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOCHS, eta_min=0.000025)
    scaler = torch.amp.GradScaler("cuda")
    ck = folder / "training.pt"
    start = resume(net, opt, sched, scaler, ck, digest)
    print(name, "train", len(x), torch.bincount(y, minlength=8).tolist(), "from", start, flush=True)
    for i in range(start, EPOCHS):
        torch.manual_seed(SEED + i)
        loss = epoch(net, opt, scaler, x, y, sample_w, weights)
        sched.step()
        if not np.isfinite(loss):
            raise ValueError("nonfinite training")
        report = dict(variant=name, epoch=i + 1, loss=loss)
        print(report, flush=True)
        save_pt(
            ck,
            dict(
                net=net.state_dict(),
                opt=opt.state_dict(),
                sched=sched.state_dict(),
                scaler=scaler.state_dict(),
                epoch=i + 1,
                fingerprint=digest,
            ),
        )
    save_pt(folder / "final.pt", dict(net=net.state_dict(), fingerprint=digest, epoch=EPOCHS))
    return net


def export_variant(name, net, images, digest):
    folder = DEST / name
    net = net.cpu().eval()
    n = min(SLICE, len(images))
    raw = torch.from_numpy(np.ascontiguousarray(images[:n]))
    inp = prepare(raw)
    file = folder / "mirror.onnx"
    torch.onnx.export(
        net,
        inp[:1],
        file,
        input_names=["grey"],
        output_names=["logits"],
        dynamic_axes={"grey": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=17,
        dynamo=False,
    )
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2
    session = ort.InferenceSession(str(file), opt, providers=["CPUExecutionProvider"])
    with torch.no_grad():
        native = net(inp).numpy()
    exported = session.run(None, {"grey": inp.numpy()})[0]
    if exported.shape != (n, 8) or native.shape != (n, 8):
        raise ValueError("export shape")
    delta = float(np.max(np.abs(exported - native)))
    if not np.isfinite(delta) or delta > PARITY:
        raise ValueError("export mismatch")
    report = dict(
        variant=name,
        sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
        bytes=file.stat().st_size,
        logit_error=delta,
        slice=n,
        fingerprint=digest,
    )
    print(report, flush=True)
    save_json(folder / "export.json", report)
    return report


def fit(images, labels, p):
    """Train paired base/mined models on cleaned train crops and OOF P(texting)."""
    images, labels, p = check(images, labels, p)
    grouped = targets(labels)
    digest = fingerprint(images, labels, p)
    x = torch.from_numpy(np.ascontiguousarray(images))
    y = torch.from_numpy(np.ascontiguousarray(grouped))
    weights = class_weights(grouped)
    DEST.mkdir(parents=True, exist_ok=True)
    reports = {}
    for name, mined in VARIANTS:
        net = train_variant(name, mined, x, y, p, weights, digest)
        reports[name] = export_variant(name, net, images, digest)
    return reports
