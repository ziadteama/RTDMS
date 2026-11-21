import numpy as np
import pytest

from rtdms_eating.training.metrics import classification_metrics, confusion_matrix, group_accuracy


def test_classification_metrics() -> None:
    truth = np.array([0, 0, 1, 1, 1])
    pred = np.array([0, 2, 1, 0, 1])
    report = classification_metrics(truth, pred)
    assert report["confusion_matrix"] == [[1, 0, 1], [1, 2, 0], [0, 0, 0]]
    assert report["accuracy"] == 0.6
    assert report["macro_f1"] == pytest.approx((0.5 + 0.8) / 3)
    normal, eating, drinking = (report["per_class"][name] for name in report["classes"])
    assert normal["recall"] == 0.5
    assert eating["precision"] == 1.0
    assert eating["recall"] == pytest.approx(2 / 3)
    assert drinking["recall"] == drinking["precision"] == drinking["f1"] == 0
    assert drinking["absent"] and not drinking["recall_defined"]
    assert drinking["precision_defined"]
    assert not classification_metrics(np.array([0]), np.array([0]))["per_class"]["DRINKING"][
        "precision_defined"
    ]


def test_group_accuracy_and_invalid_labels() -> None:
    truth, pred = np.array([0, 1, 2]), np.array([0, 0, 2])
    assert group_accuracy(truth, pred, np.array(["a", "a", "b"])) == {
        "a": {"accuracy": 0.5, "frames": 2},
        "b": {"accuracy": 1.0, "frames": 1},
    }
    with pytest.raises(ValueError, match="valid class IDs"):
        confusion_matrix(truth, np.array([0, -1, 2]))
