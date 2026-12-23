"""Night runloss with 25% upper-half Gaussian blur on training batches.

Reuses texting_night_runloss.run with DEST=OUT/night-dev/blur-v1 and a
prepare wrapper. Evaluation and the face region stay on the original path.
Restores DEST, prepare and train in finally.
"""

import argparse
import random

import texting_night_runloss as runloss
import torch
from texting_wide_data import OUT
from torchvision.transforms import functional as TVF

DEST = OUT / "night-dev" / "blur-v1"
SEED = 411
PROB = 0.25
KERNEL = 41
SIGMA = 10.0
ORIGINAL = runloss.prepare
rng = random.Random(SEED)


def reset():
    global rng
    rng = random.Random(SEED)


def prepare(x, augment=False):
    frames = ORIGINAL(x, augment)
    if not augment or rng.random() >= PROB:
        return frames
    half = frames.shape[-2] // 2
    out = frames.clone()
    with torch.backends.cudnn.flags(benchmark=False):
        out[:, :, :half] = TVF.gaussian_blur(frames[:, :, :half], KERNEL, SIGMA)
    return out.contiguous(memory_format=torch.channels_last)


def run(fold=None):
    saved = runloss.DEST, runloss.prepare, runloss.fit.train
    original_train = runloss.fit.train

    def train(images, labels):
        reset()
        return original_train(images, labels)

    try:
        runloss.DEST = DEST
        runloss.prepare = prepare
        runloss.fit.train = train
        return runloss.run(fold)
    finally:
        runloss.DEST, runloss.prepare, runloss.fit.train = saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fold", type=int)
    run(parser.parse_args().fold)


if __name__ == "__main__":
    main()
