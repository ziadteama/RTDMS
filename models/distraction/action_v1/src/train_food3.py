"""3-class held-object model: cup_bottle / empty_hand / food, on the 128 px hand-at-mouth crop.

Start: the IR-4 product nano (camsim_light, cup_bottle / empty_hand). Its head gets a third row
(food, initialised from the cup row). Data, balanced over source x class:
  clean      the product's own corpus (clean_binary train: cup / empty)
  hardneg    1,500 SynDD phone-at-mouth crops (empty)
  coco       COCO train2017 ground truth (food / cup / empty)  -- food_coco_crops.py
  ebdd       EBDD train drivers, real snacks (food / empty)    -- food_ebdd_crops.py
CamSim (ir_train.CamSim, p 0.5) on every crop + the product's flips / jitter. Loss: CE over the 3
classes + 0.5 * T^2 KL to the product model on [cup, empty] for the clean / hardneg crops (keeps
the drinking behaviour). Epoch picked on: clean val (cup / empty) + COCO-train held-out food.

python train_food3.py <name>  -> _held_data/food/<name>/weights/best.pt + best.onnx
"""

import random
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as tf
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ir_train import CamSim, logits  # noqa: E402

WT = Path("C:/Users/youss/projects/RTDMS-held-object/models/distraction/action_v1/_held_data")
FOOD = HERE.parent / "_held_data/food"
BASE = WT / "ir/camsim_light/weights/best.pt"
CLASSES = ["cup_bottle", "empty_hand", "food"]
T, EPOCHS, LR, BATCH = 2.0, 10, 3e-4, 64


def samples():
    rng = random.Random(28)
    out, val = [], []
    for c in ("cup_bottle", "empty_hand"):
        out += [(p, CLASSES.index(c), "clean") for p in sorted((WT / "overnight/clean/data/clean_binary/train" / c).glob("*.jpg"))]
        val += [(p, CLASSES.index(c), "clean") for p in sorted((WT / "overnight/clean/data/clean_binary/val" / c).glob("*.jpg"))]
    hard = sorted((WT / "ir/hardneg/train/empty_hand").glob("*.jpg"))
    out += [(p, 1, "hardneg") for p in rng.sample(hard, min(1500, len(hard)))]
    for c in CLASSES:
        coco = sorted((FOOD / "coco/train" / c).glob("*.jpg"))
        rng.shuffle(coco)
        k = len(coco) // 10  # 10 % of COCO-train held out for epoch selection
        val += [(p, CLASSES.index(c), "coco") for p in coco[:k]]
        out += [(p, CLASSES.index(c), "coco") for p in coco[k:]]
        out += [(p, CLASSES.index(c), "ebdd") for p in sorted((FOOD / "ebdd/train" / c).glob("*.jpg"))]
    return out, val


class Crops(torch.utils.data.Dataset):
    def __init__(self, items, train):
        from torchvision import transforms

        self.items = items
        aug = [transforms.Grayscale(1)]
        if train:
            aug += [CamSim(p=0.5),
                    transforms.Grayscale(3),
                    transforms.RandomResizedCrop(128, scale=(0.75, 1.0), ratio=(0.9, 1.1)),
                    transforms.RandomHorizontalFlip(),
                    transforms.ColorJitter(brightness=0.35, contrast=0.35),
                    transforms.RandomApply([transforms.GaussianBlur(5, (0.1, 1.5))], p=0.3)]
        else:
            aug += [transforms.Grayscale(3), transforms.Resize((128, 128))]
        self.tf = transforms.Compose(aug + [transforms.ToTensor()])

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        p, y, src = self.items[i]
        return self.tf(Image.open(p)), y, int(src in ("clean", "hardneg"))


@torch.no_grad()
def evaluate(model, dl, dev):
    model.eval()
    conf = np.zeros((3, 3), int)
    for x, y, _ in dl:
        pred = logits(model, x.to(dev)).argmax(1).cpu().numpy()
        for a, b in zip(y.numpy(), pred):
            conf[a, b] += 1
    rec = conf.diagonal() / np.maximum(conf.sum(1), 1)
    return rec, conf


def main():
    from torch.utils.data import DataLoader, WeightedRandomSampler
    from ultralytics import YOLO

    name = sys.argv[1]
    root = FOOD / name
    torch.manual_seed(28)
    random.seed(28)
    dev = "cuda"
    teacher = YOLO(str(BASE)).model.float().to(dev).eval()
    student = YOLO(str(BASE)).model.float().to(dev)
    head = student.model[-1].linear
    new = nn.Linear(head.in_features, 3).to(dev)
    with torch.no_grad():
        new.weight[:2] = head.weight
        new.bias[:2] = head.bias
        new.weight[2] = head.weight[0] + 0.01 * torch.randn_like(head.weight[0])
        new.bias[2] = head.bias[0]
    student.model[-1].linear = new
    student.names = dict(enumerate(CLASSES))
    student.nc = 3
    for p in student.parameters():
        p.requires_grad_(True)
    train_items, val_items = samples()
    keys = [(s, y) for _, y, s in train_items]
    counts = Counter(keys)
    print(f"[food3] train groups {dict(counts)}; val {Counter(y for _, y, _ in val_items)}", flush=True)
    w = [1.0 / counts[k] for k in keys]
    dl = DataLoader(Crops(train_items, True), batch_size=BATCH, num_workers=0,
                    sampler=WeightedRandomSampler(w, len(w), replacement=True))
    vdl = DataLoader(Crops(val_items, False), batch_size=256, num_workers=0)
    opt = torch.optim.AdamW(student.parameters(), lr=LR, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, EPOCHS * len(dl))
    best = None
    for ep in range(EPOCHS):
        student.train()
        tot = 0.0
        for x, y, keep in dl:
            x, y, keep = x.to(dev), y.to(dev), keep.to(dev).bool()
            sl = logits(student, x)
            loss = tf.cross_entropy(sl, y)
            if keep.any():
                with torch.no_grad():
                    tl = logits(teacher, x[keep])
                loss = loss + 0.5 * T * T * tf.kl_div(tf.log_softmax(sl[keep][:, :2] / T, 1),
                                                       tf.softmax(tl / T, 1), reduction="batchmean")
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            tot += float(loss.detach()) * len(y)
        rec, conf = evaluate(student, vdl, dev)
        score = float(rec.mean())
        print(f"[food3] epoch {ep + 1}/{EPOCHS} loss {tot / len(train_items):.4f} val recall "
              f"cup {rec[0]:.3f} empty {rec[1]:.3f} food {rec[2]:.3f}", flush=True)
        if best is None or score > best[0]:
            best = (score, ep + 1, conf.tolist())
            ckpt = torch.load(BASE, map_location="cpu", weights_only=False)
            ckpt["model"] = __import__("copy").deepcopy(student).cpu().half().eval()
            ckpt.pop("ema", None)
            (root / "weights").mkdir(parents=True, exist_ok=True)
            torch.save(ckpt, root / "weights/best.pt")
    print(f"[food3] best epoch {best[1]} mean val recall {best[0]:.3f} confusion {best[2]}", flush=True)
    f = YOLO(str(root / "weights/best.pt")).export(format="onnx", imgsz=128, opset=17, simplify=True,
                                                   dynamic=False, verbose=False)
    print(f"[food3] onnx {f}", flush=True)


if __name__ == "__main__":
    main()
