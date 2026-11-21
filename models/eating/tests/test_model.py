import torch

from rtdms_eating.models.mobilenet import build_model


def test_mobilenet_output_and_parameter_count() -> None:
    threads = torch.get_num_threads()
    try:
        torch.set_num_threads(2)
        model = build_model(pretrained=False).eval()
        with torch.inference_mode():
            result = model(torch.zeros(2, 3, 224, 224))
        assert result.shape == (2, 3)
        assert 1_400_000 <= sum(p.numel() for p in model.parameters()) <= 1_700_000
    finally:
        torch.set_num_threads(threads)
