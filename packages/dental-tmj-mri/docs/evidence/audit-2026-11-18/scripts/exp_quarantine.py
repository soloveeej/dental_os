"""Audit experiment: does the quarantine rule of the import (decision 2026-11-03, item 7) fire for
identifiers that sit only inside nested sequences of the source DICOM files?
Synthetic cohort of the package's own test helpers; manifest without recipient de-identification.
Usage: exp_quarantine.py <tests dir of the package> <scratch dir>"""
import pathlib, subprocess, sys, shutil
import pydicom
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence

sys.path.insert(0, sys.argv[1])
from test_datasets import _dicom_cohort, _dicom_manifest  # noqa: E402

tmp = pathlib.Path(sys.argv[2]); tmp.mkdir(parents=True, exist_ok=True)


def variant(name: str, edit) -> None:
    d = tmp / name; d.mkdir()
    src = d / "src"
    _dicom_cohort(src)
    man = pathlib.Path(_dicom_manifest(d))
    text = man.read_text(encoding="utf-8")
    assert "recipient_deidentification: allowed" in text
    man.write_text(text.replace("recipient_deidentification: allowed", "recipient_deidentification: unknown"), encoding="utf-8")
    n = 0
    for p in sorted(src.rglob("*.dcm")):
        ds = pydicom.dcmread(p)
        if edit(ds):
            ds.save_as(p, enforce_file_format=True); n += 1
    r = subprocess.run(["tmjmri", "dataset", "import", str(man), str(src), "--out", str(d / "out"), "--key-dir", str(d / "keys"),
                        "--received", "2026-11-17"], capture_output=True, text=True)
    out = d / "out"
    made = sorted(x.name for x in out.iterdir()) if out.exists() else []
    last = (r.stdout + r.stderr).strip().splitlines()[-1][:170] if (r.stdout + r.stderr).strip() else ""
    print(f"{name:22s} files edited {n:3d} | exit {r.returncode} | out: {made} | {last}")


def none(ds):
    return False


def top_level(ds):
    ds.PatientBirthDate = "20920229"; ds.PatientAddress = "ZZSTREET 1"
    return True


def nested(ds):
    mod = Dataset(); mod.PatientName = "ZZNESTED^ZZNAME"; mod.PatientID = "ZZCARD987654"; mod.PatientBirthDate = "20920229"
    orig = Dataset(); orig.ModifiedAttributesSequence = Sequence([mod]); orig.ModifyingSystem = "ZZPACS"
    orig.SourceOfPreviousValues = "ZZKLINIKA"; orig.ReasonForTheAttributeModification = "COERCE"
    orig.AttributeModificationDateTime = "20950314101112"
    ds.OriginalAttributesSequence = Sequence([orig])
    oid = Dataset(); oid.PatientID = "ZZOTHER555"; oid.IssuerOfPatientID = "ZZKLINIKA"; oid.TypeOfPatientID = "TEXT"
    ds.OtherPatientIDsSequence = Sequence([oid])
    return True


variant("control_clean", none)
variant("top_level_identifiers", top_level)
variant("nested_identifiers", nested)
shutil.rmtree(tmp / "control_clean" / "src", ignore_errors=True)
