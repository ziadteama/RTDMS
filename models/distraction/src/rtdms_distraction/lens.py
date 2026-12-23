"""Is the camera's view blocked? Tells "the lens is covered" from "nobody is in the picture"."""

from __future__ import annotations

import cv2
import numpy as np

# Mean edge strength of a 64x48 copy. Measured on 100 frames from 5 public SynDD drivers: normal
# 9.3 or more, darkened to 12 % with sensor noise 1.04 or more, blurred like a hand on the lens
# 0.84 or less, plain black or white 0.27 or less. Not measured on the project's own camera.
MIN_DETAIL = 0.9


def covered(img: np.ndarray) -> bool:
    """True when the picture has no shapes at all: covered, or too dark to see anything.

    Call it only when no face is found; a face is proof enough of a clear view.
    """
    gray = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (64, 48), interpolation=cv2.INTER_AREA).astype(np.float32)
    edges = cv2.Laplacian(cv2.GaussianBlur(small, (3, 3), 0), cv2.CV_32F)
    return float(np.abs(edges)[1:-1, 1:-1].mean()) < MIN_DETAIL
