"""R-ANON-02-04: defacing by the segmentation and the guard of the folder that leaves the clinic."""

import json

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct.deface import DefaceError, deface, guard_share, labels_on_grid
from dentalct.synthetic import HU, PhantomConfig, make_phantom


@pytest.fixture(scope="module")
def ph():
    return make_phantom(PhantomConfig(spacing=0.6))


def test_defacing_keeps_every_structure_voxel_and_clears_the_face(ph):
    """V-07, the part a phantom can check: the voxels of every segmented structure stay identical, and nothing of
    the soft tissue outside them is left - the skin of the face is gone."""
    img, rep = deface(ph.hu, ph.labels)
    a, b = sitk.GetArrayFromImage(ph.hu), sitk.GetArrayFromImage(img)
    keep = sitk.GetArrayFromImage(ph.labels) > 0
    assert np.array_equal(a[keep], b[keep]) and rep["structures_voxels_identical"]
    assert (b[~keep] == a.min()).all() and rep["changed_voxels"] > 0
    soft = a > HU["air"] / 2                                      # anything denser than air: skin, lips, nose
    assert soft[~keep].sum() > 0 and not (b[~keep] > a.min()).any()
    assert img.GetSpacing() == ph.hu.GetSpacing() and img.GetOrigin() == ph.hu.GetOrigin()
    assert "V-07" in rep["method"]


def test_defacing_needs_the_volume_s_own_segmentation(ph):
    empty = sitk.Image(ph.labels.GetSize(), ph.labels.GetPixelID())
    empty.CopyInformation(ph.labels)
    with pytest.raises(DefaceError):
        deface(ph.hu, empty)
    small = sitk.Shrink(ph.labels, [2, 2, 2])
    with pytest.raises(DefaceError):
        deface(ph.hu, small)
    # a label map on another grid (predict's resampled copy) is brought onto the volume's grid first
    on = labels_on_grid(small, ph.hu)
    assert on.GetSize() == ph.hu.GetSize()
    deface(ph.hu, on)


def _share(tmp_path, ph, defaced=True):
    """An anonymised volume (with its sidecar) and, when ``defaced``, the folder deface makes of it."""
    from dentalct import cli, volmeta
    from dentalct.io import image_info, write_image, write_json

    anon = tmp_path / "anon"
    inp = anon / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar("ABCDEFGH_cbct", sex="F", age="040Y",
                                                          days_from_first="0", tech={}, info=image_info(ph.raw())))
    write_image(ph.labels, anon / "ABCDEFGH_cbct_labels.nii.gz")
    if not defaced:
        return anon
    share = tmp_path / "share"
    assert cli.main(["deface", str(inp), "--labels", str(anon / "ABCDEFGH_cbct_labels.nii.gz"),
                     "--out", str(share)]) == 0
    return share


def test_deface_command_and_guard(tmp_path, ph):
    from dentalct import cli

    share = _share(tmp_path, ph)
    assert sorted(p.name for p in share.iterdir()) == ["ABCDEFGH_cbct.json", "ABCDEFGH_cbct.nii.gz",
                                                       "ABCDEFGH_cbct_labels.nii.gz"]
    side = json.loads((share / "ABCDEFGH_cbct.json").read_text(encoding="utf-8"))
    d = side["deidentification"]
    assert d["defaced"] is True and d["recognizable_visual_features"] == "NO"
    assert d["defacing"]["validation"] == "V-07 not done" and side["patient"]["age"] == "040Y"
    assert guard_share(share) == [] and cli.main(["phi-audit", str(share)]) == 0


def test_guard_refuses_the_anonymiser_s_folder_before_defacing(tmp_path, ph):
    """R-ANON-02 (BT-15): a volume without the defacing mark does not leave."""
    from dentalct import cli

    anon = _share(tmp_path, ph, defaced=False)
    problems = guard_share(anon)
    assert any("not defaced" in p for p in problems) and cli.main(["phi-audit", str(anon)]) == 1


@pytest.mark.parametrize("change, why", [
    ("voxel", "voxels differ"), ("labels", "voxels differ"), ("private_table", "identifier table"),
    ("private_dir", "not yet checked"), ("dicom", "DICOM"), ("raw_name", "not named by a study ID"),
    ("other_file", "not a file"), ("confirmation", "not a file"), ("sidecar_gone", "no sidecar"),
    ("sidecar_undefaced", "not defaced"), ("sidecar_other_study", "no sidecar of this study")])
def test_guard_refuses_whatever_is_not_a_defaced_volume(tmp_path, ph, change, why):
    """Each way a folder could carry a patient out: refused, and the refusal names no patient."""
    from dentalct.io import write_image

    share = _share(tmp_path, ph)
    if change == "voxel":                       # a volume changed after defacing: its digest no longer fits
        img = sitk.ReadImage(str(share / "ABCDEFGH_cbct.nii.gz"))
        arr = sitk.GetArrayFromImage(img)
        arr[0, 0, 0] += 1
        new = sitk.GetImageFromArray(arr)
        new.CopyInformation(img)
        write_image(new, share / "ABCDEFGH_cbct.nii.gz")
    elif change == "labels":
        write_image(sitk.Shrink(ph.labels, [2, 2, 2]), share / "ABCDEFGH_cbct_labels.nii.gz")
    elif change == "private_table":
        (share / "cbct_private.csv").write_text("anon_id,case\n", encoding="utf-8")
    elif change == "private_dir":
        (share / "ceph_pending").mkdir()
    elif change == "dicom":
        (share / "slice.dcm").write_bytes(b"\0" * 128 + b"DICM" + b"\0" * 16)
    elif change == "raw_name":
        (share / "ABCDEFGH_cbct.nii.gz").rename(share / "Kovalenko.nii.gz")
    elif change == "other_file":
        (share / "notes.txt").write_text("x", encoding="utf-8")
    elif change == "confirmation":              # the doctor's ID: not needed outside the clinic
        (share / "ABCDEFGH_cbct_orientation.json").write_text(json.dumps({"schema_version": "x"}), encoding="utf-8")
    elif change == "sidecar_gone":
        (share / "ABCDEFGH_cbct.json").unlink()
    elif change == "sidecar_undefaced":
        side = json.loads((share / "ABCDEFGH_cbct.json").read_text(encoding="utf-8"))
        side["deidentification"]["defaced"] = False
        (share / "ABCDEFGH_cbct.json").write_text(json.dumps(side), encoding="utf-8")
    elif change == "sidecar_other_study":
        side = json.loads((share / "ABCDEFGH_cbct.json").read_text(encoding="utf-8"))
        side["study_id"] = "ZZZZZZZZ_cbct"
        (share / "ABCDEFGH_cbct.json").write_text(json.dumps(side), encoding="utf-8")
    problems = guard_share(share)
    assert any(why in p for p in problems), (change, problems)
    assert not any("Kovalenko" in p or "notes" in p or "slice" in p for p in problems), problems   # rule 4


def test_deface_refuses_a_share_holding_the_clinic_s_tables(tmp_path, ph):
    from dentalct import cli

    anon = _share(tmp_path, ph, defaced=False)
    share = tmp_path / "share"
    share.mkdir()
    (share / "ids.csv").write_text("anon_id\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        cli.main(["deface", str(anon / "ABCDEFGH_cbct.nii.gz"), "--labels", str(anon / "ABCDEFGH_cbct_labels.nii.gz"),
                  "--out", str(share)])
