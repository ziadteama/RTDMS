"""Export a fresh mirror candidate and compare public image logits on the laptop."""

import hashlib
import json

import numpy as np
import onnxruntime as ort
import torch
from texting_wide_data import OUT, external
from texting_wide_fit import build, prepare


def run():
    torch.set_num_threads(3)
    net = build().eval()
    state = torch.load(OUT / "best.pt", map_location="cpu", weights_only=True)
    net.load_state_dict(state["net"])
    data, truth = external()
    inp = prepare(torch.from_numpy(data))
    file = OUT / "mirror.onnx"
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
        native = torch.cat([net(b).softmax(1) for b in inp.split(32)])
        exported = torch.cat(
            [
                torch.from_numpy(session.run(None, {"grey": b.numpy()})[0]).softmax(1)
                for b in inp.split(32)
            ]
        )
    delta = float((exported - native).abs().max())
    if not np.isfinite(delta) or delta > 0.001:
        raise ValueError("export mismatch")
    p = exported[:, 1:3].sum(1).numpy()
    report = dict(
        epoch=state["report"]["epoch"],
        sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
        bytes=file.stat().st_size,
        probability_error=delta,
        external_image_confusion_at_half=np.bincount(2 * truth + (p >= 0.5), minlength=4).tolist(),
    )
    print(report)
    (OUT / "export.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
