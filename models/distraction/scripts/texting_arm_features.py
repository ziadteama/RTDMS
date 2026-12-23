"""Offline arm geometry only. A visible body does not establish driver identity."""

import cv2
import numpy as np
import onnxruntime as ort

from rtdms_distraction.detector import letterbox
from rtdms_distraction.pose import ARMS, decode_pose


def features(points):
    """Per side: elbow xy, wrist xy, elbow cosine, valid. Then wrist separation."""
    xy = points[:, :2]
    visible = (points[:, 2] >= 0.5) & (points[:, 2] <= 1)
    good = visible & (xy > 1).all(1) & (xy < [254, 190]).all(1)
    width = np.linalg.norm(xy[5] - xy[6])
    if not good[5:7].all() or width < 12:
        return None
    centered = (xy - xy[5:7].mean(0)) / width
    out = np.zeros(13, dtype=np.float32)
    for i, (shoulder, elbow, wrist) in enumerate(ARMS):
        if not (good[elbow] and good[wrist]):
            continue
        a, b = xy[shoulder] - xy[elbow], xy[wrist] - xy[elbow]
        denom = np.linalg.norm(a) * np.linalg.norm(b)
        if denom == 0:
            continue
        bend = np.clip(a @ b / denom, -1, 1)
        out[i * 6 : i * 6 + 6] = [*centered[elbow], *centered[wrist], bend, 1]
    if not (out[5] or out[11]):
        return None
    if out[5] and out[11]:
        out[12] = np.linalg.norm(centered[9] - centered[10])
    return np.clip(out, -4, 4)


class ArmFeatures:
    def __init__(self, path):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.net = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        self.name = self.net.get_inputs()[0].name

    def extract(self, gray):
        points = self.keypoints(gray)
        return None if points is None else features(points)

    def keypoints(self, gray):
        if not isinstance(gray, np.ndarray) or gray.dtype != np.uint8 or gray.shape != (192, 256):
            return None
        try:
            img, scale, px, py = letterbox(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), 320)
            tensor = img.transpose(2, 0, 1)[None].astype(np.float32) / 255
            raw = self.net.run(None, {self.name: tensor})[0]
            if raw.shape != (1, 56, 2100) or not np.isfinite(raw).all():
                return None
            people = decode_pose(raw, 0.30, 0.5)
            if len(people) != 1:
                return None
            _, score, points = people[0]
            if score > 1:
                return None
            points[:, :2] = (points[:, :2] - [px, py]) / scale
            return points
        except Exception:
            return None
