"""Leak check test <-> training by content (audit P1-11): the same photo renamed, re-encoded, resized or mirrored is
found; another photo is not; the summary names no path, the pairs with paths go to a private table."""
import io
import json

import numpy as np
from PIL import Image

from photoanalysis.evaluation.cli import main
from photoanalysis.evaluation.leakage import PRIVATE


def _photo(seed: int, size=(240, 180)) -> Image.Image:
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 255, (9, 12, 3)).astype(np.uint8)            # a coarse pattern a resize keeps
    return Image.fromarray(base).resize(size, Image.BILINEAR)


def _save(img: Image.Image, path, fmt="JPEG", **kw) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    img.save(buf, fmt, **kw)
    path.write_bytes(buf.getvalue())


def test_the_same_photo_under_another_name_and_form_is_found(tmp_path):
    test, train = tmp_path / "test" / "Surname 0042", tmp_path / "train"
    _save(_photo(1), test / "smile.jpg", quality=95)
    _save(_photo(2), test / "rest.jpg", quality=95)
    (train / "card").mkdir(parents=True)
    (train / "card" / "copy.jpg").write_bytes((test / "smile.jpg").read_bytes())             # the same file renamed
    _save(_photo(1), train / "card" / "png.png", fmt="PNG")                                  # re-encoded
    _save(_photo(1).resize((120, 90)), train / "small.jpg", quality=80)                     # resized
    _save(_photo(1).transpose(Image.FLIP_LEFT_RIGHT), train / "mirror.jpg", quality=90)       # mirrored
    _save(_photo(3), train / "other.jpg", quality=95)                                        # another photo
    out = tmp_path / "report" / "leak.json"
    assert main(["leak-check", "--test", str(tmp_path / "test"), "--train", str(train), "--out", str(out)]) == 1
    summary = json.loads(out.read_text())
    assert summary["test_images"] == 2 and summary["train_images"] == 5
    assert summary["test_images_in_a_pair"] == 1 and summary["pairs"] == 4
    assert set(summary["by_kind"]) <= {"identical_bytes", "identical_pixels", "near_duplicate", "mirrored_near_duplicate"}
    assert summary["by_kind"].get("identical_bytes") == 1 and summary["by_kind"].get("mirrored_near_duplicate") == 1
    text = out.read_text()
    assert "Surname" not in text and "0042" not in text and str(tmp_path) not in text
    private = (out.parent / PRIVATE).read_text()
    assert "copy.jpg" in private and "other.jpg" not in private
    _save(_photo(4), tmp_path / "test2" / "x.jpg")
    assert main(["leak-check", "--test", str(tmp_path / "test2"), "--train", str(train), "--out", str(out)]) == 0
