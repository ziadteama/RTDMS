import csv
import json
from dataclasses import replace
from pathlib import Path
from shutil import copyfile

import cv2
import numpy as np
import pytest
import torch

from rtdms_eating import CLASSES
from rtdms_eating.config import TrainDataConfig, load_train_config
from rtdms_eating.datasets.prepare_data import FRAME_FIELDS
from rtdms_eating.training.evaluate import dump_probs, evaluate
from rtdms_eating.training.train import main

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "train.yaml"


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _write_manifest(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FRAME_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def test_train_resume_and_evaluation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    rng = np.random.default_rng(10)
    train_path, val_path = tmp_path / "train.csv", tmp_path / "val.csv"
    train_rows, val_rows = [], []
    for i in range(24):
        image = rng.integers(0, 256, (224, 224), dtype=np.uint8)
        name = f"{i}.jpg"
        assert cv2.imwrite(str(tmp_path / name), image)
        split = "train" if i < 16 else "val"
        row = {
            "path": name,
            "label": CLASSES[i % 3],
            "source": "synthetic",
            "driver": split,
            "split": split,
            "video": split,
            "segment_id": str(i),
            "t_s": str(i / 10),
            "source_label": str(i % 3),
            "modality": "mono_daylight",
        }
        (train_rows if split == "train" else val_rows).append(row)
    _write_manifest(train_path, train_rows)
    _write_manifest(val_path, val_rows)
    external = tmp_path / "external"
    (external / "streams").mkdir(parents=True)
    streams = external / "streams_val.csv"
    stream_rows = []
    for row in val_rows:
        crop = f"streams/{row['path']}"
        copyfile(tmp_path / row["path"], external / crop)
        stream_rows.append(row | {"path": crop})
    stream_rows.append(stream_rows[0] | {"label": "UNLABELLED", "t_s": "3.0"})
    _write_manifest(streams, stream_rows)
    out = tmp_path / "run"
    cfg = replace(
        load_train_config(CONFIG),
        out_dir=out,
        epochs=2,
        pretrained=False,
        data=TrainDataConfig(
            tmp_path, {"train": train_path, "val": val_path, "streams_val": streams}
        ),
        batch_size=8,
        num_workers=0,
        augmentation={},
    )
    threads = torch.get_num_threads()
    deterministic = torch.are_deterministic_algorithms_enabled()
    benchmark = torch.backends.cudnn.benchmark
    try:
        torch.set_num_threads(2)
        assert main(cfg) == out
        for name in ("best.pt", "last.pt", "history.csv", "metadata.json", "confusion_matrix.json"):
            assert (out / name).is_file()
        metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
        assert metadata["device"] == "cpu"
        assert metadata["best_epoch"] in (1, 2)
        assert len(metadata["manifests"]["train"]["sha256"]) == 64
        original = _read_csv(out / "history.csv")
        assert [row["epoch"] for row in original] == ["1", "2"]
        main(replace(cfg, epochs=3), out / "last.pt")
        history = _read_csv(out / "history.csv")
        assert history[:2] == original
        assert [row["epoch"] for row in history] == ["1", "2", "3"]
        assert torch.load(out / "last.pt", weights_only=True)["epoch"] == 3

        checkpoint = out / "best.pt"
        report = evaluate(checkpoint, streams, out / "score")
        assert (out / "score" / "metrics.md").is_file()
        assert report["frames"] == 8 and report["unlabelled_frames"] == 1
        assert report["per_driver"]["val"]["frames"] == 8
        assert report["per_modality"]["mono_daylight"]["frames"] == 8
        (probs_path,) = dump_probs(checkpoint, streams, out / "dump")
        probs = _read_csv(probs_path)
        assert [{key: row[key] for key in FRAME_FIELDS} for row in probs] == stream_rows
        for row in probs:
            values = [float(row[f"p_{name}"]) for name in CLASSES]
            assert all(0 <= value <= 1 for value in values)
            assert sum(values) == pytest.approx(1)
    finally:
        torch.set_num_threads(threads)
        torch.use_deterministic_algorithms(deterministic)
        torch.backends.cudnn.benchmark = benchmark
