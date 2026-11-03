import numpy as np
import SimpleITK as sitk

from dentalct import labels as L
from dentalct.preprocess import (check_label_orientation, flip_axes, prepare_labels, prepare_volume,
                                 standardize_intensity)


def test_raw_grey_scale_is_mapped_to_hu(phantom):
    raw = phantom.raw(scale=0.5, offset=700.0)
    arr = sitk.GetArrayFromImage(raw).astype(np.float32)
    out, info = standardize_intensity(arr)
    assert info.method == "air_soft_linear"
    hu = sitk.GetArrayFromImage(phantom.hu)
    lbl = sitk.GetArrayFromImage(phantom.labels)
    teeth = np.isin(lbl, L.PERMANENT_FDI)
    # dentine/enamel come back within ~10 % of their HU values
    assert abs(np.median(out[teeth]) - np.median(hu[teeth])) < 0.1 * np.median(hu[teeth])


def test_hu_volume_left_alone(phantom):
    arr = sitk.GetArrayFromImage(phantom.hu).astype(np.float32)
    out, info = standardize_intensity(arr)
    assert info.method in ("already_hu", "air_soft_linear")
    assert abs(np.median(out) - np.median(arr)) < 60


def test_orientation_and_flip_detection(phantom):
    img = phantom.hu
    flipped = sitk.Flip(img, [True, False, False])       # same voxels, header mirrored in x
    prep = prepare_volume(flipped, standardize=False)
    lbl = prepare_labels(sitk.Flip(phantom.labels, [True, False, False]), prep.image)
    D = np.array(prep.image.GetDirection()).reshape(3, 3)
    assert np.allclose(D, np.eye(3))
    arr = sitk.GetArrayFromImage(lbl)
    assert not any(check_label_orientation(arr, prep.image).values())
    # a volume whose voxels are mirrored but whose header is not is caught by anatomy
    bad = flip_axes(sitk.GetArrayFromImage(phantom.labels), {"lr_flipped": True})
    res = check_label_orientation(bad, phantom.labels)
    assert res["lr_flipped"] is True and res["si_flipped"] is False
