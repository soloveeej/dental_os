"""R-ANON-02-04: defacing by predict's segmentation and the guard of the folder that leaves the clinic."""

import csv
import json
import os
import shutil

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct.deface import (DefaceError, check_label_map, deface, guard_share, labels_on_grid,
                             transfer_refusals)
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
    assert np.array_equal(a[keep], b[keep])
    assert (b[~keep] == a.min()).all() and rep["changed_voxels"] > 0
    soft = a > HU["air"] / 2                                      # anything denser than air: skin, lips, nose
    assert soft[~keep].sum() > 0 and not (b[~keep] > a.min()).any()
    assert img.GetSpacing() == ph.hu.GetSpacing() and img.GetOrigin() == ph.hu.GetOrigin()
    assert "V-07" in rep["method"]


def test_defacing_needs_a_segmentation(ph):
    empty = sitk.Image(ph.labels.GetSize(), ph.labels.GetPixelID())
    empty.CopyInformation(ph.labels)
    with pytest.raises(DefaceError):
        deface(ph.hu, empty)
    small = sitk.Shrink(ph.labels, [2, 2, 2])
    with pytest.raises(DefaceError):
        deface(ph.hu, small)
    with pytest.raises(DefaceError):                                # the volume itself is no label map
        check_label_map(ph.hu)
    grey = sitk.Cast(ph.raw(), sitk.sitkUInt16)
    with pytest.raises(DefaceError):                                # integer, but no class of the schema
        check_label_map(grey)
    # a label map on another grid (predict's resampled copy) is brought onto the volume's grid first
    on = labels_on_grid(small, ph.hu)
    assert on.GetSize() == ph.hu.GetSize()
    deface(ph.hu, on)
    moved = sitk.Image(ph.labels)
    moved.SetOrigin(tuple(o + 3.0 for o in ph.labels.GetOrigin()))   # same size, another place: resampled too
    on = labels_on_grid(moved, ph.hu)
    assert on.GetOrigin() == ph.hu.GetOrigin()
    assert not np.array_equal(sitk.GetArrayFromImage(on), sitk.GetArrayFromImage(ph.labels))


def _anon(tmp_path, ph):
    """An anonymised volume with its sidecar, and predict's label map with its segmentation.json."""
    from dentalct import provenance as PV
    from dentalct import volmeta
    from dentalct.io import image_info, read_image, write_image, write_json

    anon = tmp_path / "anon"
    inp = anon / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar("ABCDEFGH_cbct", sex="F", age="040Y",
                                                          days_from_anchor="0", tech={}, info=image_info(ph.raw())))
    lab = anon / "ABCDEFGH_cbct_labels.nii.gz"
    write_image(ph.labels, lab)
    write_json(anon / "ABCDEFGH_cbct_segmentation.json", {
        "schema_version": "ct_segmentation.v0.2", "study_id": "ABCDEFGH_cbct",
        "provenance": {"inputs": {"input_sha256": PV.image_digest(read_image(inp)),
                                  "labels_sha256": PV.image_digest(sitk.ReadImage(str(lab)))}}})
    return anon


def _share(tmp_path, ph):
    from dentalct import cli

    anon = _anon(tmp_path, ph)
    share = tmp_path / "share"
    assert cli.main(["deface", str(anon / "ABCDEFGH_cbct.nii.gz"), "--labels",
                     str(anon / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(share)]) == 0
    return share


def test_deface_command_and_guard(tmp_path, ph):
    """A defaced folder passes the guard, and the policy still keeps it in the clinic until V-07 has passed."""
    from dentalct import cli

    share = _share(tmp_path, ph)
    assert sorted(p.name for p in share.iterdir()) == ["ABCDEFGH_cbct.json", "ABCDEFGH_cbct.nii.gz",
                                                       "ABCDEFGH_cbct_labels.nii.gz"]
    side = json.loads((share / "ABCDEFGH_cbct.json").read_text(encoding="utf-8"))
    d = side["deidentification"]
    assert d["defaced"] is True and d["recognizable_visual_features"] == "NO"
    assert d["defacing"]["validation"] == "V-07 not done" and side["patient"]["age"] == "040Y"
    assert d["defacing"]["labels_from"] == "predict" and len(d["defacing"]["volume_file_sha256"]) == 64
    assert guard_share(share) == []
    refusals = transfer_refusals(share)
    assert len(refusals) == 1 and "V-07" in refusals[0]
    assert cli.main(["phi-audit", str(share)]) == 1                 # S10: no transfer while V-07 is not done


def test_deface_takes_only_predict_s_own_segmentation(tmp_path, ph):
    """C3: the map decides what is kept - the volume itself, another study's map, an edited map, a segmentation of
    another volume: all refused."""
    from dentalct import cli
    from dentalct.io import write_image

    anon = _anon(tmp_path, ph)
    inp, lab = anon / "ABCDEFGH_cbct.nii.gz", anon / "ABCDEFGH_cbct_labels.nii.gz"

    def run(labels):
        return cli.main(["deface", str(inp), "--labels", str(labels), "--out", str(tmp_path / "s")])
    assert run(inp) == 2                                            # the volume itself as the map
    other = anon / "ZZZZZZZZ_cbct_labels.nii.gz"
    write_image(ph.labels, other)
    with pytest.raises(SystemExit, match="named for study ZZZZZZZZ_cbct"):
        run(other)                                                  # another study's map
    with pytest.raises(SystemExit, match="folder of their own"):     # m-5: never over the anonymised volume
        cli.main(["deface", str(inp), "--labels", str(lab), "--out", str(anon)])
    edited = sitk.GetArrayFromImage(ph.labels).copy()
    edited[edited > 0] = 1                                          # "keep everything"
    img = sitk.GetImageFromArray(edited)
    img.CopyInformation(ph.labels)
    write_image(img, lab)
    assert run(lab) == 2                                            # not the map predict wrote
    write_image(ph.labels, lab)
    write_image(ph.raw(scale=0.6), inp)                             # the volume changed since predict
    assert run(lab) == 2
    (anon / "ABCDEFGH_cbct_segmentation.json").unlink()
    assert run(lab) == 2                                            # no segmentation of predict at all
    assert not (tmp_path / "s").exists() or not list((tmp_path / "s").glob("*.nii.gz"))


def test_guard_refuses_the_anonymiser_s_folder_before_defacing(tmp_path, ph):
    """R-ANON-02 (BT-15): a volume without the defacing mark does not leave."""
    from dentalct import cli

    anon = _anon(tmp_path, ph)
    problems = guard_share(anon)
    assert any("not defaced" in p for p in problems) and cli.main(["phi-audit", str(anon)]) == 1


def test_guard_refuses_what_is_not_a_folder(tmp_path, ph):
    """C1: an archive, a missing path, a link to a folder, an empty folder - never 'may leave'."""
    share = _share(tmp_path, ph)
    shutil.make_archive(str(tmp_path / "share"), "zip", share)
    for path in (tmp_path / "share.zip", tmp_path / "missing"):
        assert guard_share(path) and "not a folder" in guard_share(path)[0]
    os.symlink(share, tmp_path / "link")
    assert "not a folder" in guard_share(tmp_path / "link")[0]
    (tmp_path / "empty").mkdir()
    assert any("no volume" in p for p in guard_share(tmp_path / "empty"))


def _manifest(rows, path, fields=None):
    from dentalct.anonymize import MANIFEST_FIELDS

    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields or MANIFEST_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


ROW = {"anon_id": "ABCDEFGH", "tag": "cbct", "file": "ABCDEFGH_cbct.nii.gz", "sex": "F", "age": "040Y",
       "manufacturer": "", "model": "", "kvp": "85", "spacing_mm": "0.6;0.6;0.6",
       "size_xyz": "200;184;160", "fov_mm": "120;110;96", "pixel_type": "16-bit signed integer",
       "days_from_anchor": "0", "warnings": "age unknown: the dentition check relies on the image alone"}


@pytest.mark.parametrize("change, why", [
    ("voxel", "not the file"), ("header_text", "not the file"), ("labels", "not the file"),
    ("private_table", "identifier table"), ("private_dir", "not yet checked"), ("dicom", "DICOM"),
    ("dicom_no_suffix", "DICOM"), ("raw_name", "not named by a study ID"), ("other_file", "not a file"),
    ("confirmation", "not a file"), ("sidecar_gone", "no sidecar"), ("sidecar_undefaced", "not defaced"),
    ("sidecar_other_study", "no sidecar of this study"), ("sidecar_patient_name", "other content"),
    ("sidecar_no_digest", "not the file"), ("sidecar_bad_digest", "the defacing record"),
    ("sidecar_malformed", "no sidecar"), ("foreign_json", "without its volume"),
    ("sidecar_v1", "earlier format"),
    ("linked_dir", "a link"), ("linked_file", "a link"), ("nested", "top level"), ("named_dir", "top level"),
    ("sidecar_device_text", "the device's fields"), ("sidecar_labels_from", "the defacing record"),
    ("sidecar_validation", "the defacing record"), ("manifest_device_text", "row(s)"),
    ("ids_as_manifest", "not the anonymiser's manifest"), ("manifest_extra_column", "not the anonymiser's manifest"),
    ("manifest_other_study", "row(s)"), ("manifest_free_text", "row(s)"), ("other_csv", "not a file")])
def test_guard_refuses_whatever_is_not_a_defaced_volume(tmp_path, ph, change, why):
    """C2, S9, BT-15: each way a folder could carry a patient out is refused with its reason, and the refusal
    names no raw file."""
    from dentalct.io import write_image

    share = _share(tmp_path, ph)
    vol, side_p = share / "ABCDEFGH_cbct.nii.gz", share / "ABCDEFGH_cbct.json"
    side = json.loads(side_p.read_text(encoding="utf-8"))
    clinic = tmp_path / "clinic"
    clinic.mkdir()
    (clinic / "ids.csv").write_text("anon_id,jaw,case\nABCDEFGH,upper,Kovalenko\n", encoding="utf-8")
    if change == "voxel":                       # a volume changed after defacing
        img = sitk.ReadImage(str(vol))
        arr = sitk.GetArrayFromImage(img)
        arr[0, 0, 0] += 1
        new = sitk.GetImageFromArray(arr)
        new.CopyInformation(img)
        write_image(new, vol)
    elif change == "header_text":               # the same voxels, a name in the NIfTI header's descrip (S9)
        import gzip

        from dentalct import provenance as PV
        raw = bytearray(gzip.decompress(vol.read_bytes()))
        raw[148:148 + 24] = b"Kovalenko Olena 19900620"             # NIfTI-1 descrip, bytes 148-227
        vol.write_bytes(gzip.compress(bytes(raw)))
        assert PV.image_digest(sitk.ReadImage(str(vol))) == side["deidentification"]["defacing"]["volume_sha256"]
    elif change == "labels":
        write_image(sitk.Shrink(ph.labels, [2, 2, 2]), share / "ABCDEFGH_cbct_labels.nii.gz")
    elif change == "private_table":
        (share / "cbct_private.csv").write_text("anon_id,case\n", encoding="utf-8")
    elif change == "private_dir":
        (share / "ceph_pending").mkdir()
    elif change == "dicom":
        (share / "slice.dcm").write_bytes(b"\0" * 128 + b"DICM" + b"\0" * 16)
    elif change == "dicom_no_suffix":
        (share / "IM000001").write_bytes(b"\0" * 128 + b"DICM" + b"\0" * 16)
    elif change == "raw_name":
        vol.rename(share / "Kovalenko.nii.gz")
    elif change == "other_file":
        (share / "notes.txt").write_text("x", encoding="utf-8")
    elif change == "confirmation":              # the doctor's ID: not needed outside the clinic
        (share / "ABCDEFGH_cbct_orientation.json").write_text(json.dumps({"schema_version": "x"}), encoding="utf-8")
    elif change == "sidecar_gone":
        side_p.unlink()
    elif change == "sidecar_undefaced":
        side["deidentification"]["defaced"] = False
    elif change == "sidecar_other_study":
        side["study_id"] = "ZZZZZZZZ_cbct"
    elif change == "sidecar_patient_name":
        side["patient"]["name"] = "Kovalenko^Olena"
        side["patient_birth_date"] = "19900620"
    elif change == "sidecar_no_digest":
        del side["deidentification"]["defacing"]["volume_file_sha256"]
    elif change == "sidecar_bad_digest":       # a field no file check reads: only the record's own form catches it
        side["deidentification"]["defacing"]["segmentation_input_sha256"] = "Kovalenko Olena"
    elif change == "sidecar_malformed":
        side_p.write_bytes(b"\xff\xfe{not json")
    elif change == "foreign_json":
        (share / "QWERTYUI_cbct.json").write_text(json.dumps({"schema_version": "ct_volume.v3", "x": 1}),
                                                  encoding="utf-8")
    elif change == "sidecar_v1":                # R-ANON-07: days of the earlier basis never pass as the new ones
        side["schema_version"] = "ct_volume.v1"
    elif change == "linked_dir":                # zip -r and scp -r copy what the link points to
        os.symlink(clinic, share / "extra")
    elif change == "linked_file":
        os.symlink(clinic / "ids.csv", share / "manifest_cbct.csv")
    elif change == "nested":
        (share / "sub").mkdir()
        (share / "sub" / "ABCDEFGH_cbct.json").write_text(side_p.read_text(encoding="utf-8"), encoding="utf-8")
    elif change == "named_dir":                 # m-1: a folder's name is free text too, even an empty folder
        (share / "Kovalenko Olena 19900620 card 1234" / "nested empty").mkdir(parents=True)
    elif change == "sidecar_device_text":       # m-2: device text no profile names
        side["device"]["manufacturer"] = "Kovalenko Olena 19900620"
    elif change == "sidecar_labels_from":
        side["deidentification"]["defacing"]["labels_from"] = "Kovalenko"
    elif change == "sidecar_validation":        # typed by hand: neither the record nor the policy follow it
        side["deidentification"]["defacing"]["validation"] = "V-07 passed: (typed by hand)"
    elif change == "manifest_device_text":
        _manifest([{**ROW, "manufacturer": "Kovalenko Olena"}], share / "manifest_cbct.csv")
    elif change == "ids_as_manifest":
        shutil.copy(clinic / "ids.csv", share / "manifest_cbct.csv")
    elif change == "manifest_extra_column":
        from dentalct.anonymize import MANIFEST_FIELDS
        _manifest([{**ROW, "patient_name": "Kovalenko"}], share / "manifest_cbct.csv",
                  fields=MANIFEST_FIELDS + ["patient_name"])
    elif change == "manifest_other_study":      # the characteristics of a study whose volume is not in the folder
        _manifest([ROW, {**ROW, "anon_id": "QWERTYUI", "file": "QWERTYUI_cbct.nii.gz"}], share / "manifest_cbct.csv")
    elif change == "manifest_free_text":
        _manifest([{**ROW, "warnings": "Kovalenko Olena, card 778801"}], share / "manifest_cbct.csv")
    elif change == "other_csv":
        (share / "cases.csv").write_text("case\nKovalenko\n", encoding="utf-8")
    if change.startswith("sidecar_") and change not in ("sidecar_gone", "sidecar_malformed"):
        side_p.write_text(json.dumps(side), encoding="utf-8")
    problems = guard_share(share)
    assert any(why in p for p in problems), (change, problems)
    assert not any(w in p for p in problems for w in ("Kovalenko", "notes", "slice", "IM000001", "cases")), problems
    assert any("V-07" in p for p in transfer_refusals(share))         # the policy is the release's, not a field


def test_guard_passes_the_anonymiser_s_manifest(tmp_path, ph):
    share = _share(tmp_path, ph)
    _manifest([ROW], share / "manifest_cbct.csv")
    assert guard_share(share) == []


def test_guard_takes_negative_days_and_checks_the_age_status(tmp_path, ph):
    """Review F2-F5 (R-ANON-07, decision 2 a): days before the patient's anchor are negative and legitimate, in the
    sidecar and in the manifest; the age status is one of the anonymiser's words and agrees with the age."""
    share = _share(tmp_path, ph)
    side_p = share / "ABCDEFGH_cbct.json"
    side = json.loads(side_p.read_text(encoding="utf-8"))
    side["days_from_anchor"] = -365
    side_p.write_text(json.dumps(side), encoding="utf-8")
    _manifest([{**ROW, "days_from_anchor": "-365"}], share / "manifest_cbct.csv")
    assert guard_share(share) == []
    for patient, why in (({**side["patient"], "age_status": "Kovalenko Olena"}, "patient's fields"),
                         ({**side["patient"], "age": None, "age_status": "known"}, "patient's fields"),
                         ({**side["patient"], "age_status": "unknown"}, "patient's fields"),
                         # review F4: free text in the status of a study without an age
                         ({**side["patient"], "age": None, "age_source": None,
                           "age_status": "Kovalenko Olena 12.03.2014"}, "patient's fields")):
        side_p.write_text(json.dumps({**side, "patient": patient}), encoding="utf-8")
        problems = guard_share(share)
        assert any(why in p for p in problems) and not any("Kovalenko" in p or "2014" in p for p in problems), problems
    # review U1: every status of the anonymiser and of the migration may be shared - 'unverified' too (it blocks the
    # numbering wherever the study goes)
    for status in ("unknown", "unreadable", "unverified"):
        side_p.write_text(json.dumps({**side, "patient": {**side["patient"], "age": None, "age_source": None,
                                                          "age_status": status}}), encoding="utf-8")
        assert guard_share(share) == [], status
    side_p.write_text(json.dumps(side), encoding="utf-8")
    _manifest([{**ROW, "days_from_anchor": "-36x"}], share / "manifest_cbct.csv")
    assert any("row(s)" in p for p in guard_share(share))


def test_guard_takes_this_version_s_age_sources_and_warnings(tmp_path, ph):
    """Review m1/m2/S3: every age source and age warning this version writes may be shared - a study read by a device
    profile's rule says so in both - the earlier versions' texts may not (dentalct migrate first), and no warning
    holds the manifest's separator."""
    from dentalct import volmeta

    share = _share(tmp_path, ph)
    side_p = share / "ABCDEFGH_cbct.json"
    side = json.loads(side_p.read_text(encoding="utf-8"))
    for source in (*volmeta.AGE_SOURCES, "the doctor said 40"):
        side_p.write_text(json.dumps({**side, "patient": {**side["patient"], "age_source": source}}), encoding="utf-8")
        problems = guard_share(share)
        assert (problems == []) is (source in volmeta.AGE_SOURCES), (source, problems)
    side_p.write_text(json.dumps(side), encoding="utf-8")
    current = [w for w in volmeta.AGE_WARNINGS if w not in volmeta.OLD_AGE_WARNINGS]
    assert {volmeta.AGE_DEVICE_RULE, volmeta.AGE_DEIDENTIFIED, volmeta.AGE_ADULT_UNVERIFIED} <= set(current)
    assert all("; " not in w for w in volmeta.AGE_WARNINGS)
    _manifest([{**ROW, "warnings": "; ".join(current)}], share / "manifest_cbct.csv")
    assert guard_share(share) == []
    for old in volmeta.OLD_AGE_WARNINGS:
        _manifest([{**ROW, "warnings": old}], share / "manifest_cbct.csv")
        assert any("row(s)" in p for p in guard_share(share)), old


def test_deface_refuses_a_share_holding_the_clinic_s_tables(tmp_path, ph):
    from dentalct import cli

    anon = _anon(tmp_path, ph)
    share = tmp_path / "share"
    share.mkdir()
    (share / "ids.csv").write_text("anon_id\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        cli.main(["deface", str(anon / "ABCDEFGH_cbct.nii.gz"), "--labels", str(anon / "ABCDEFGH_cbct_labels.nii.gz"),
                  "--out", str(share)])


def test_deface_refuses_another_study_s_sidecar(ph):
    from dentalct import volmeta
    from dentalct.deface import defaced_sidecar

    img, rep = deface(ph.hu, ph.labels)
    other = volmeta.sidecar("ZZZZZZZZ_cbct", sex="F", age="040Y", days_from_anchor="0", tech={}, info={})
    with pytest.raises(DefaceError):
        defaced_sidecar(other, "ABCDEFGH_cbct", img, ph.labels, rep, "a" * 64)
