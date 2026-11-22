"""Read WP2 frame crops and augment grayscale training inputs."""

import csv
from pathlib import Path

import cv2
import numpy as np
import torch
from torch.utils.data import Dataset, get_worker_info

from rtdms_eating import CLASSES
from rtdms_eating.datasets.manifests import crop_path
from rtdms_eating.datasets.preprocessing import Channels, normalize

LABEL_IDS = {label: index for index, label in enumerate(CLASSES)}


def augment(image: np.ndarray, cfg: dict[str, float], rng: np.random.Generator) -> np.ndarray:
    """Apply independent mild transforms with a caller-supplied RNG."""

    def enabled(name: str) -> bool:
        return rng.random() < cfg.get(name, 0)

    h, w = image.shape
    if enabled("affine"):
        matrix = cv2.getRotationMatrix2D(
            ((w - 1) / 2, (h - 1) / 2), rng.uniform(-7, 7), rng.uniform(0.92, 1.08)
        )
        matrix[:, 2] += rng.uniform(-0.06, 0.06, 2) * [w, h]
        image = cv2.warpAffine(image, matrix, (w, h), borderMode=cv2.BORDER_REFLECT)
    values = image.astype(np.float32) / 255
    if enabled("brightness_contrast"):
        values = (values - 0.5) * rng.uniform(0.75, 1.25) + 0.5 + rng.uniform(-0.25, 0.25)
        values = values.clip(0, 1)
    if enabled("gamma"):
        values = values ** rng.uniform(0.7, 1.5)
    if enabled("noise"):
        values = values + rng.normal(0, rng.uniform(0, 6) / 255, image.shape)
    if enabled("blur"):
        values = cv2.GaussianBlur(values, (3, 3), 0)
    if enabled("ir_sim"):
        y = np.linspace(-1, 1, h)[:, None]
        x = np.linspace(-1, 1, w)[None, :]
        vignette = 1 - rng.uniform(0.12, 0.3) * (x * x + y * y) / 2
        values = values.clip(0, 1) ** rng.uniform(1.5, 2.5) * vignette
        values += rng.normal(0, rng.uniform(1, 5) / 255, image.shape)
    if enabled("horizontal_flip"):
        values = values[:, ::-1]
    return np.rint(values.clip(0, 1) * 255).astype(np.uint8)


class ManifestDataset(Dataset):
    def __init__(
        self,
        manifest: str | Path,
        out_root: str | Path,
        train: bool = False,
        aug: dict[str, float] | None = None,
        *,
        include_unlabelled: bool = False,
        image_size: int = 224,
        mean: Channels = (0.485, 0.456, 0.406),
        std: Channels = (0.229, 0.224, 0.225),
        seed: int = 42,
        exclude_drivers: frozenset[str] = frozenset(),
    ) -> None:
        self.out_root = Path(out_root)
        self.image_size, self.mean, self.std = image_size, mean, std
        self.aug = aug if train else None
        self.seed = seed
        self.epoch = torch.zeros((), dtype=torch.int64)
        self.rng_epoch = -1
        self.rng = np.random.default_rng(seed)
        self.rows: list[dict[str, str]] = []
        labels = []
        with Path(manifest).open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            if not {"path", "label"}.issubset(reader.fieldnames or ()):
                raise ValueError(f"{manifest}: expected path and label columns")
            for row in reader:
                if train and exclude_drivers:
                    if not row.get("driver"):
                        raise ValueError(f"{manifest}:{reader.line_num}: missing driver")
                    if row["driver"] in exclude_drivers:
                        continue
                label = LABEL_IDS.get(row["label"], -1)
                if label < 0 and not include_unlabelled:
                    raise ValueError(
                        f"{manifest}:{reader.line_num}: invalid label {row['label']!r}"
                    )
                if not row["path"]:
                    raise ValueError(f"{manifest}:{reader.line_num}: missing image path")
                self.rows.append(row)
                labels.append(label)
        self.labels = np.asarray(labels, dtype=np.int64)

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int]:
        path = crop_path(self.rows[index], self.out_root)
        image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise OSError(f"Cannot read crop {path}")
        if image.shape != (self.image_size, self.image_size):
            raise ValueError(
                f"{path}: expected {self.image_size}x{self.image_size}, got {image.shape}"
            )
        if self.aug:
            epoch = int(self.epoch)
            if epoch != self.rng_epoch:
                worker = get_worker_info()
                self.rng = np.random.default_rng([self.seed, epoch, worker.id if worker else 0])
                self.rng_epoch = epoch
            image = augment(image, self.aug, self.rng)
        return torch.from_numpy(normalize(image, self.mean, self.std)), int(self.labels[index])
