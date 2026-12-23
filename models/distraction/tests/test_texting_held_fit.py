import numpy as np
import pytest
from texting_held_fit import crop, groups, partition
from texting_hold_index import build


def test_unverified_phone_excluded_and_same_image_grouped():
    rows = [
        dict(image="a", label=label)
        for label in ("held_phone", "held_phone", "unknown_review_only")
    ]
    assert groups(rows) == {"a": rows[:2]}
    assert partition("a") == partition(rows[0]["image"])


def test_only_explicit_holds_and_permitted_images():
    data = dict(
        licenses=[dict(id=4)],
        categories=[dict(id=1, name="cell phone")],
        images=[
            dict(id=i, file_name=str(i), license=i, flickr_url="src", coco_url="url")
            for i in [4, 6]
        ],
        annotations=[dict(category_id=1, image_id=4, iscrowd=False, bbox=[0, 0, 20, 20])],
    )
    vc = dict(
        classes=["hold obj", "look obj"],
        objects=["cell phone", "cup"],
        annotations=[
            dict(
                file_name=str(i), actions=[0, 1, 0], objects=[0, 0, 1], boxes_o=[[0, 0, 20, 20]] * 3
            )
            for i in [4, 6]
        ],
    )
    assert [r["label"] for r in build(data, vc)] == ["held_phone", "unknown_review_only"]


def test_crop_retains_context_and_rejects_empty():
    image = np.zeros((64, 64), np.uint8)
    image[20:40, 20:40] = 255
    out = crop(image, [20, 20, 40, 40])
    assert out.shape == (160, 160) and out[80, 80] == 255 and out[0, 0] == 0
    with pytest.raises(ValueError):
        crop(image, [1, 1, 1, 1])
