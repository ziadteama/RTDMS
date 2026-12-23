"""Laptop MobileNetV3-Large grey fine-tune. New artifacts live under syndd-wide/large."""

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import torch
from texting_wide_data import OUT as WIDE
from texting_wide_fit import metrics, prepare
from torch import nn
from torch.nn import functional as F
from torchvision.models import mobilenet_v3_large

OUT = WIDE / "large"
SHA = "5c1a416349c4cf298f2a6a5e2600ed0ee55e604713578f5e74e6bc8bcaef7997"
BATCH = 48
EPOCHS = 9
SMOOTH = 0.002
BOOST = 1.5


def build(pretrained=False):
    model = mobilenet_v3_large(weights=None)
    if pretrained:
        file = OUT / "imagenet.pth"
        if hashlib.sha256(file.read_bytes()).hexdigest() != SHA:
            raise ValueError("unexpected ImageNet weights")
        model.load_state_dict(torch.load(file, weights_only=True, map_location="cpu"))
    stem = nn.Conv2d(1, 16, 3, 2, 1, bias=False)
    with torch.no_grad():
        stem.weight.copy_(model.features[0][0].weight.sum(1, keepdim=True))
    model.features[0][0] = stem
    model.classifier[-1] = nn.Linear(1280, 8)
    return model


def class_weights(y):
    counts = torch.bincount(y, minlength=8).float().clamp_min(1)
    weights = (len(y) / counts).sqrt()
    weights[1] *= BOOST
    weights[2] *= BOOST
    return weights


@torch.inference_mode()
def predict(net, x):
    net.eval()
    return torch.cat([net(prepare(b.cuda())).softmax(1).cpu() for b in x.split(BATCH)]).numpy()


def epoch(net, opt, scaler, x, y, weights):
    net.train()
    losses = []
    for idx in torch.randperm(len(x)).split(BATCH):
        if len(idx) < 2:
            continue
        batch = prepare(x[idx].cuda(), True)
        target = y[idx].cuda()
        opt.zero_grad(set_to_none=True)
        with torch.autocast("cuda", dtype=torch.float16):
            loss = F.cross_entropy(net(batch), target, weight=weights, label_smoothing=SMOOTH)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        losses.append(loss.detach())
    return float(torch.stack(losses).mean())


def fit(training, validation):
    OUT.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(411)
    torch.set_num_threads(3)
    torch.backends.cudnn.benchmark = True
    x, y = map(torch.from_numpy, training)
    u = np.asarray(validation[0])
    v = validation[1]
    print("train", len(x), torch.bincount(y).tolist(), "val", len(v), flush=True)
    net = build(True).cuda().to(memory_format=torch.channels_last)
    weights = class_weights(y).cuda()
    opt = torch.optim.AdamW(
        [
            dict(params=net.features.parameters(), lr=0.00035),
            dict(params=net.classifier.parameters(), lr=0.001),
        ],
        weight_decay=0.01,
    )
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOCHS, eta_min=0.000025)
    scaler = torch.amp.GradScaler("cuda")
    ck = OUT / "training.pt"
    start, best = resume(net, opt, sched, scaler, ck)
    for i in range(start, EPOCHS):
        torch.manual_seed(411 + i)
        loss = epoch(net, opt, scaler, x, y, weights)
        sched.step()
        p = predict(net, torch.from_numpy(u))
        stats = metrics(v, p)
        if not np.isfinite(loss) or not np.isfinite(p).all():
            raise ValueError("nonfinite training")
        report = dict(epoch=i + 1, loss=loss, **stats)
        print(report, flush=True)
        (OUT / f"epoch-{i + 1}.json").write_text(json.dumps(report))
        if stats["tpr_at_one_percent"] > best:
            best = stats["tpr_at_one_percent"]
            torch.save(dict(net=net.state_dict(), report=report), OUT / "best.part")
            (OUT / "best.part").replace(OUT / "best.pt")
        torch.save(
            dict(
                net=net.state_dict(),
                opt=opt.state_dict(),
                scaler=scaler.state_dict(),
                sched=sched.state_dict(),
                epoch=i + 1,
                best=best,
            ),
            ck.with_suffix(".part"),
        )
        ck.with_suffix(".part").replace(ck)


def resume(net, opt, sched, scaler, ck):
    if not ck.exists():
        return 0, -1
    saved = torch.load(ck, weights_only=True, map_location="cpu")
    net.load_state_dict(saved["net"])
    opt.load_state_dict(saved["opt"])
    sched.load_state_dict(saved["sched"])
    scaler.load_state_dict(saved["scaler"])
    return saved["epoch"], saved["best"]


def bind():
    import texting_wide_data as data
    import texting_wide_fit as fitmod

    data.OUT = OUT
    fitmod.OUT = OUT
    fitmod.build = build
    fitmod.prepare = prepare


def child(args):
    bind()
    if args[0] == "export":
        import texting_wide_export as export

        export.OUT = OUT
        export.build = build
        OUT.mkdir(parents=True, exist_ok=True)
        export.run()
        return
    if args[0] == "predict":
        import texting_wide_eval as ev

        ev.OUT = OUT
        ev.run("val", "predict", int(args[1]))
        return
    if args[0] == "probe":
        import texting_wide_data as data
        import texting_wide_eval as ev
        import texting_wide_export as export
        import texting_wide_fit as fitmod

        print(data.OUT, export.OUT, ev.OUT, fitmod.build is build, export.build is build)
        return
    raise SystemExit("bad child")


def launch(args):
    subprocess.run([sys.executable, str(Path(__file__).resolve()), "_child", *args], check=True)


def check():
    global OUT
    torch.manual_seed(0)
    rgb = mobilenet_v3_large(weights=None)
    expect = rgb.features[0][0].weight.sum(1, keepdim=True)
    torch.manual_seed(0)
    net = build(False).eval()
    assert net.features[0][0].in_channels == 1
    assert torch.equal(net.features[0][0].weight, expect)
    assert net.classifier[-1].out_features == 8
    raw = torch.randint(0, 256, (2, 192, 256), dtype=torch.uint8)
    with torch.no_grad():
        logits = net(prepare(raw).cpu())
    assert logits.shape == (2, 8) and torch.isfinite(logits).all()
    y = torch.tensor([0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7])
    plain = (len(y) / torch.bincount(y, minlength=8).float().clamp_min(1)).sqrt()
    got = class_weights(y)
    assert torch.allclose(got[1], plain[1] * BOOST) and torch.allclose(got[2], plain[2] * BOOST)
    assert torch.allclose(got[0], plain[0])
    saved = OUT
    with tempfile.TemporaryDirectory() as folder:
        OUT = Path(folder)
        (OUT / "imagenet.pth").write_bytes(b"nope")
        try:
            build(True)
            raise AssertionError("hash must reject")
        except ValueError as err:
            assert "ImageNet" in str(err)
        finally:
            OUT = saved
    probe = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "_child", "probe"],
        check=True,
        capture_output=True,
        text=True,
    )
    line = probe.stdout.strip().splitlines()[-1]
    assert str(saved) in line and line.endswith("True True")
    import texting_wide_data as data

    assert data.OUT == WIDE
    print("ok", saved, "batch", BATCH, "smooth", SMOOTH, flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["_child"]:
        child(sys.argv[2:])
    elif sys.argv[1:] == ["export"]:
        launch(["export"])
    elif sys.argv[1:3] == ["val", "predict"]:
        workers = "3"
        if "--workers" in sys.argv:
            workers = sys.argv[sys.argv.index("--workers") + 1]
        launch(["predict", workers])
    elif sys.argv[1:] == ["check"]:
        check()
    else:
        raise SystemExit("usage: export | val predict [--workers N] | check")
