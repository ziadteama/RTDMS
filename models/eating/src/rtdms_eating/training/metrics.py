"""Frame-level classification metrics using NumPy."""

import numpy as np

from rtdms_eating import CLASSES


def confusion_matrix(
    truth: np.ndarray, pred: np.ndarray, num_classes: int = len(CLASSES)
) -> np.ndarray:
    truth, pred = np.asarray(truth), np.asarray(pred)
    for values in (truth, pred):
        if values.ndim != 1 or (
            values.size
            and (values.dtype.kind not in "iu" or np.any((values < 0) | (values >= num_classes)))
        ):
            raise ValueError("Expected one-dimensional arrays of valid class IDs")
    if truth.shape != pred.shape:
        raise ValueError("Truth and predictions must have the same length")
    keys = truth.astype(np.int64) * num_classes + pred.astype(np.int64)
    return np.bincount(keys, minlength=num_classes**2).reshape(num_classes, num_classes)


def classification_metrics(truth: np.ndarray, pred: np.ndarray) -> dict:
    matrix = confusion_matrix(truth, pred)
    tp = matrix.diagonal()
    support, predicted = matrix.sum(axis=1), matrix.sum(axis=0)
    precision = tp / np.maximum(predicted, 1)
    recall = tp / np.maximum(support, 1)
    f1 = 2 * tp / np.maximum(support + predicted, 1)
    return {
        "accuracy": float(tp.sum() / max(matrix.sum(), 1)),
        "macro_f1": float(f1.mean()),
        "frames": int(matrix.sum()),
        "classes": list(CLASSES),
        "confusion_matrix": matrix.tolist(),
        "per_class": {
            name: {
                "precision": float(precision[i]),
                "recall": float(recall[i]),
                "f1": float(f1[i]),
                "support": int(support[i]),
                "absent": not bool(support[i]),
                "precision_defined": bool(predicted[i]),
                "recall_defined": bool(support[i]),
            }
            for i, name in enumerate(CLASSES)
        },
    }


def group_accuracy(truth: np.ndarray, pred: np.ndarray, groups: np.ndarray) -> dict:
    names, indices = np.unique(groups, return_inverse=True)
    counts = np.bincount(indices)
    correct = np.bincount(indices, weights=truth == pred)
    return {
        str(name): {"accuracy": float(correct[i] / counts[i]), "frames": int(counts[i])}
        for i, name in enumerate(names)
    }
