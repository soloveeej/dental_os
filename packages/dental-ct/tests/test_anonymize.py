import csv
import gzip

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct.anonymize import AnonymizeError, anonymize_cbct
from dentalct.synthetic import PhantomConfig, make_phantom, write_dicom_series

PHI = [b"Ivanenko", b"Petrenko", b"19800101", b"20260310", b"Test Clinic", b"Doctor"]


@pytest.fixture(scope="module")
def small_raw():
    ph = make_phantom(PhantomConfig(spacing=1.0))
    return ph.raw()


def _write_mapping(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["anon_id", "jaw", "case", "source", "sha256", "anonymized_at"])
        w.writeheader()
        w.writerows(rows)


def test_anonymize_pairs_and_strips(tmp_path, small_raw):
    exp = tmp_path / "export"
    write_dicom_series(small_raw, exp / "demo" / "DICOM", patient_name="Ivanenko^Ivan",
                       patient_id="demo", study_date="20260310")
    write_dicom_series(small_raw, exp / "Petrenko_P" / "a", patient_name="Petrenko^Petro",
                       patient_id="5555", study_date="20251001", flip_x=True)
    write_dicom_series(small_raw, exp / "Petrenko_P" / "b", patient_name="Petrenko^Petro",
                       patient_id="5555", study_date="20260415")
    write_dicom_series(small_raw, exp / "card_0042", patient_name="Sydorenko^S", patient_id="0042",
                       study_date="20260101")
    private = tmp_path / "clinic"
    private.mkdir()
    mapping = private / "ids.csv"
    _write_mapping(mapping, [
        dict(anon_id="GLKFXILD", jaw="upper", case="demo", source="x", sha256="a", anonymized_at="t"),
        dict(anon_id="QWERTY12", jaw="lower", case="0042", source="x", sha256="b", anonymized_at="t")])
    share = tmp_path / "share"
    rows = anonymize_cbct(exp, share, mapping, log=lambda *a: None)
    files = {r["file"]: r for r in rows if r.get("file")}
    assert "GLKFXILD_cbct.nii.gz" in files                    # same case name as the scans
    assert "QWERTY12_cbct.nii.gz" in files                    # DICOM PatientID = scan case
    pet = [r for r in rows if r.get("file") and r["file"].endswith(("cbct.nii.gz", "cbct2.nii.gz"))
           and not r["file"].startswith(("GLKF", "QWER"))]
    assert {r["tag"] for r in pet} == {"cbct", "cbct2"}
    assert sorted(r["days_from_first_cbct"] for r in pet) == ["0", "196"]
    # nothing identifying in anything that may leave the clinic
    for p in share.iterdir():
        data = gzip.open(p).read() if p.suffix == ".gz" else p.read_bytes()
        for s in PHI:
            assert s not in data, (p.name, s)
    # the flipped export decodes to the same voxels in patient space
    a = sitk.ReadImage(str(share / pet[0]["file"]))
    b = sitk.ReadImage(str(share / pet[1]["file"]))
    a = sitk.DICOMOrient(a, "LPS")
    b = sitk.DICOMOrient(b, "LPS")
    assert np.array_equal(sitk.GetArrayFromImage(a), sitk.GetArrayFromImage(b))
    # private table has the names, shared mapping only IDs / case names
    priv = (private / "cbct_private.csv").read_text()
    assert "Ivanenko" in priv
    assert "Ivanenko" not in mapping.read_text()
    # re-run: same IDs, no duplicate rows
    n_rows = len(mapping.read_text().splitlines())
    anonymize_cbct(exp, share, mapping, log=lambda *a: None)
    assert len(mapping.read_text().splitlines()) == n_rows


def test_mapping_must_stay_outside_share(tmp_path, small_raw):
    write_dicom_series(small_raw, tmp_path / "exp" / "1")
    with pytest.raises(AnonymizeError):
        anonymize_cbct(tmp_path / "exp", tmp_path / "share", tmp_path / "share" / "ids.csv",
                       log=lambda *a: None)
