import io
import json

import numpy as np
import pytest
from PIL import Image

from photoanalysis.ingest.annotations import load_annotations
from photoanalysis.ingest.duplicates import find_duplicates, hash_record
from photoanalysis.ingest.normalize import (UnsupportedMedia, encode_master, estimate_jpeg_quality, normalize_image,
                                            technical_exif)


def _jpeg(arr: np.ndarray, quality: int = 90, exif: Image.Exif | None = None) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr, "RGB").save(buf, "JPEG", quality=quality, exif=(exif or Image.Exif()).tobytes())
    return buf.getvalue()


def _gradient(h=60, w=90, seed=0):
    rng = np.random.default_rng(seed)
    a = np.zeros((h, w, 3), np.uint8)
    a[..., 0] = np.linspace(0, 255, w)[None, :]
    a[..., 1] = np.linspace(0, 255, h)[:, None]
    a[..., 2] = rng.integers(0, 255, (h, w))
    return a


def test_exif_orientation_is_applied_and_recorded():
    ex = Image.Exif()
    ex[0x0112] = 6  # rotate 90 CW to display
    data = _jpeg(_gradient(), exif=ex)
    img = normalize_image(data, "img_01", "a.jpg")
    assert (img.height, img.width) == (90, 60)
    assert img.exif_orientation == 6
    # the original top-left corner lands on the top-right corner after a 90 deg clockwise rotation
    x, y, _ = img.transform @ np.array([0.0, 0.0, 1.0])
    assert (round(x), round(y)) == (59, 0)


def test_gps_and_serials_never_reach_the_master():
    ex = Image.Exif()
    ex[0x010F] = "Canon"            # Make: technical, kept
    ex[0xA431] = "SERIAL123"        # BodySerialNumber: dropped
    ex[0x013B] = "Dr Owner"         # Artist: dropped
    gps = ex.get_ifd(0x8825)
    gps[2] = (50.0, 27.0, 0.0)      # GPSLatitude
    data = _jpeg(_gradient(), exif=ex)
    img = normalize_image(data, "img_01", "a.jpg")
    master = encode_master(img, technical_exif=technical_exif(data))
    back = Image.open(io.BytesIO(master)).getexif()
    assert back.get(0x010F) == "Canon"
    assert 0xA431 not in back and 0x013B not in back
    assert not back.get_ifd(0x8825)
    assert b"SERIAL123" not in master and b"Dr Owner" not in master


@pytest.mark.parametrize("q", [50, 75, 95])
def test_jpeg_quality_estimate(q):
    img = Image.open(io.BytesIO(_jpeg(_gradient(), quality=q)))
    assert abs(estimate_jpeg_quality(img) - q) <= 3


def test_unsupported_media():
    with pytest.raises(UnsupportedMedia):
        normalize_image(b"not an image", "img_01")


def test_duplicates_identical_near_and_mirror():
    base = _gradient(64, 64, seed=1)
    noisy = np.clip(base.astype(int) + np.random.default_rng(2).integers(-3, 4, base.shape), 0, 255).astype(np.uint8)
    flipped = np.ascontiguousarray(base[:, ::-1])
    recs = [hash_record("a", "io_buccal", "sha_a", base, quality_score=0.9),
            hash_record("b", "io_buccal", "sha_a", base, quality_score=0.5),
            hash_record("c", "io_buccal", "sha_c", noisy, quality_score=0.4),
            hash_record("d", "io_buccal", "sha_d", flipped, quality_score=0.3)]
    found = {f.image_id: (f.duplicate_of, f.relation) for f in find_duplicates(recs)}
    assert found["b"] == ("a", "identical")
    assert found["c"] == ("a", "near_duplicate")
    assert found["d"] == ("a", "mirror_of")


def test_annotations_json_and_cvat(tmp_path):
    j = tmp_path / "a.json"
    j.write_text(json.dumps({"images": {"s.jpg": {
        "view": {"view_type": "eo_frontal_smile"}, "parity": "direct",
        "landmarks": {"pu_r": [10, 20], "um_inc": [30, 40, {"sigma_px": 2.5, "visibility": "estimated"}]},
        "polygons": [{"class": "lip_upper", "points": [[0, 0], [20, 0], [20, 10]]}]}}}), encoding="utf-8")
    ann = load_annotations(j)["s.jpg"]
    lms = ann.to_landmarks()
    assert lms["um_inc"].sigma_px == 2.5 and lms["um_inc"].visibility == "estimated" and lms["pu_r"].source == "doctor"
    assert ann.view.view_type == "eo_frontal_smile" and ann.parity == "direct"
    masks = ann.to_masks(12, 24)
    assert masks[0].cls == "lip_upper" and masks[0].mask[1, 15]
    x = tmp_path / "a.xml"
    x.write_text("""<annotations><image id="0" name="b.jpg" width="100" height="80">
      <tag label="view:io_buccal"/><tag label="side:right"/><tag label="parity:mirrored"/>
      <points label="mb_16" points="12.5,30.0" occluded="1"/>
      <polygon label="gingiva" points="1,1;30,1;30,20"/></image></annotations>""", encoding="utf-8")
    b = load_annotations(x)["b.jpg"]
    assert b.view.side == "right" and b.parity == "mirrored"
    assert b.to_landmarks()["mb_16"].visibility == "occluded"
    with pytest.raises(ValueError):
        ann.polygons.append(("not_a_class", ann.polygons[0][1]))
        ann.to_masks(12, 24)
