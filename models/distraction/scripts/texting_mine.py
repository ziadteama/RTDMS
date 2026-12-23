"""Training-only orchestration. Images only live in memory."""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
from texting_wide_data import decode, records


def collect():
    videos = records("train")
    rows = []
    with ThreadPoolExecutor(4) as pool:
        for i, (x, y, t) in enumerate(pool.map(decode, videos)):
            rows.append((x, y, np.repeat(str(videos[i]["driver"]), len(y)), np.full(len(y), i), t))
            if (i + 1) % 10 == 0 or i + 1 == len(videos):
                print("train", i + 1, len(videos), flush=True)
    return tuple(np.concatenate(col) for col in zip(*rows, strict=True))


if __name__ == "__main__":
    from texting_oof import run

    run(*collect())
