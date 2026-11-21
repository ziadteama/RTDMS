from pathlib import Path

import pytest

from rtdms_eating import CLASSES


@pytest.fixture(scope="session")
def export_checkpoint(tmp_path_factory: pytest.TempPathFactory) -> Path:
    import torch

    from rtdms_eating.models.mobilenet import build_model

    path = tmp_path_factory.mktemp("checkpoint") / "best.pt"
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(42)
        model = build_model(pretrained=False)
    torch.save(
        {
            "model": model.state_dict(),
            "labels": list(CLASSES),
            "config": {
                "image_size": 224,
                "dropout": 0.2,
                "mean": [0.485, 0.456, 0.406],
                "std": [0.229, 0.224, 0.225],
            },
        },
        path,
    )
    return path


@pytest.fixture(scope="session")
def exported_model(tmp_path_factory: pytest.TempPathFactory, export_checkpoint: Path) -> Path:
    from rtdms_eating.models.export import export_model

    path = tmp_path_factory.mktemp("onnx") / "eating.onnx"
    export_model(export_checkpoint, path, samples=3)
    return path
