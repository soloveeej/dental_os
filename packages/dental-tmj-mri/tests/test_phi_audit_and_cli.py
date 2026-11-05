"""PHI audit (incl. optional OCR), CLI commands and the dcm2niix wrapper, on SYNTHETIC data."""

import json
import shutil

import numpy as np
import pytest
from pydicom.dataset import Dataset

from synthetic_dicom import SeriesSpec, StudySpec, standard_bilateral_study, write_study
from tmjmri.cli import main
from tmjmri.deid.audit import audit_dataset, audit_folder, classify_patient_name, ocr_available


def test_patient_name_heuristic():
    assert classify_patient_name("") is None
    assert classify_patient_name("ANONYMOUS") is None
    assert classify_patient_name("SYNTH0001") is None
    assert classify_patient_name("DOE^JANE") == "patient_name_looks_real"
    assert classify_patient_name("Тестова Пацієнтка") == "patient_name_looks_real"
    assert classify_patient_name("DOE") == "patient_name_present"


def test_audit_dataset_codes():
    ds = Dataset()
    ds.PatientName = "DOE^JANE"
    ds.PatientBirthDate = "19700101"
    ds.InstitutionName = "SYNTHETIC CLINIC"
    ds.StudyDate = "20260101"
    ds.PatientAge = "045Y"
    ds.add_new(0x00191010, "LO", "private")
    codes = dict((c, s) for s, c in audit_dataset(ds, allow=set()))
    assert codes["patient_name_looks_real"] == "leak"
    assert codes["patientbirthdate_present"] == "leak"
    assert codes["institutionname_present"] == "leak"
    assert codes["private_attributes_present"] == "leak"
    assert codes["studydate_present"] == "check"
    assert codes["patientage_present"] == "info"
    codes = dict((c, s) for s, c in audit_dataset(ds, allow={"institution", "dates"}))
    assert codes["institutionname_present"] == "info" and codes["studydate_present"] == "info"


def test_audit_screens_retained_descriptors():
    ds = Dataset()
    ds.PatientName = "DOE^JANE"
    ds.PatientID = "SECRET-ID-777"
    ds.SeriesDescription = "PD SAG R closed Doe 01.02.1970"
    ds.ProtocolName = "TMJ SECRET-ID-777 DOE^J"
    codes = dict((c, s) for s, c in audit_dataset(ds, allow=set()))
    assert codes["descriptor_contains_patient_name"] == "leak"
    assert codes["descriptor_contains_patient_id"] == "check"
    assert codes["descriptor_contains_date"] == "check"
    assert codes["descriptor_contains_person_name_separator"] == "check"
    clean = Dataset()
    clean.PatientName = "SYNTH0001"
    clean.SeriesDescription = "t2_tse_fs_sag_384 R closed"
    assert not [c for _, c in audit_dataset(clean, allow=set()) if c.startswith("descriptor_")]


def test_audit_folder_clean_vs_leaky(tmp_path):
    clean = StudySpec([SeriesSpec("PD_SAG_R_CLOSED", acq_time=None)], age=None)
    write_study(clean, tmp_path / "clean")
    rep = audit_folder(tmp_path / "clean")
    assert rep["leaks"] == 0, rep["findings"]
    leaky = StudySpec([SeriesSpec("PD_SAG_R_CLOSED", patient={"PatientBirthDate": "19700101",
                                                              "ReferringPhysicianName": "DR^SYNTHETIC"})],
                      patient_name="DOE^JANE")
    write_study(leaky, tmp_path / "leaky")
    rep = audit_folder(tmp_path / "leaky")
    codes = {f["code"] for f in rep["findings"] if f["severity"] == "leak"}
    assert {"patient_name_looks_real", "patientbirthdate_present", "referringphysicianname_present"} <= codes
    assert "DOE" not in json.dumps(rep)


@pytest.mark.ocr
@pytest.mark.skipif(not ocr_available(), reason="tesseract not installed")
def test_ocr_flags_burned_in_text(tmp_path):
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("L", (512, 256), 0)
    ImageDraw.Draw(img).text((20, 90), "DOE JANE 01.02.1970", fill=255, font=ImageFont.load_default(size=36))
    text_pixels = (np.asarray(img, dtype=np.uint16) * 4)
    with_text = StudySpec([SeriesSpec("SCREENSHOT", rows=256, cols=512, pixel=text_pixels, n_slices=3)])
    write_study(with_text, tmp_path / "text")
    rep = audit_folder(tmp_path / "text", ocr=True)
    assert rep["ocr"]["suspected"] == 1
    assert any(f["code"] == "burned_in_text_suspected_by_ocr" for f in rep["findings"])
    smooth = np.tile(np.linspace(0, 300, 128, dtype=np.uint16), (128, 1))   # no text
    plain = StudySpec([SeriesSpec("PD", rows=128, cols=128, pixel=smooth, n_slices=3)])
    write_study(plain, tmp_path / "plain")
    rep = audit_folder(tmp_path / "plain", ocr=True)
    assert rep["ocr"]["suspected"] == 0


def test_cli_inventory_phi_rules_validate_examples(tmp_path, capsys):
    spec, _ = standard_bilateral_study("ge")
    write_study(spec, tmp_path / "in")
    inv = tmp_path / "out" / "inventory.json"
    pm = tmp_path / "private_map.csv"
    assert main(["inventory", str(tmp_path / "in"), "--out", str(inv), "--private-map", str(pm), "--salt", "s"]) == 0
    assert main(["validate", "series_inventory", str(inv)]) == 0
    assert pm.read_text().count("series") >= 9
    assert main(["phi-audit", str(tmp_path / "in"), "--out", str(tmp_path / "phi.json"), "--allow", "dates"]) == 0
    assert main(["rules-check"]) == 0
    out = capsys.readouterr().out
    assert "pending [PARAM]: none" in out and "provisional values:" in out and "apex_tolerance_mm" in out
    assert "disabled rules: jma_comparison" in out and "sha256: " in out
    assert main(["examples", "--out", str(tmp_path / "ex")]) == 0
    for kind, name in (("findings", "tmj_findings"), ("flags", "tmj_flags"), ("clinical_input", "clinical_input")):
        assert main(["validate", kind, str(tmp_path / "ex" / f"{name}.synthetic.json")]) == 0


def test_cli_inventory_exit_code_on_side_conflict(tmp_path):
    spec, _ = standard_bilateral_study("siemens")
    next(s for s in spec.series if s.description == "PD_TSE_SAG_L_CLOSED").description = "PD_TSE_SAG_R_CLOSED"
    write_study(spec, tmp_path / "in")
    assert main(["inventory", str(tmp_path / "in"), "--out", str(tmp_path / "inv.json")]) == 2


@pytest.mark.dcm2niix
@pytest.mark.skipif(shutil.which("dcm2niix") is None, reason="dcm2niix not installed")
def test_convert_strips_identifiers(tmp_path, capsys):
    # Identifiers in descriptors and institution survive dcm2niix "-ba y"; the allowlist removes them.
    study = StudySpec([SeriesSpec("PD_SAG_R_CLOSED DOE 01.02.1970", n_slices=5, series_number=1,
                                  extra={"ProtocolName": "TMJ DOE^JANE", "StudyDescription": "TMJ DOE",
                                         "InstitutionName": "SYNTHETIC CLINIC"}),
                       SeriesSpec("LOCALIZER", plane="localizer", series_number=2),
                       SeriesSpec("PD_COR_WIDE", plane="coronal", rows=128, cols=128, pixel_mm=2.0, n_slices=3,
                                  series_number=3)],
                      patient_name="DOE^JANE", patient_id="SECRET-ID-777")
    write_study(study, tmp_path / "DOE_FOLDER")
    out = tmp_path / "nii"
    assert main(["convert", str(tmp_path / "DOE_FOLDER"), "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "localizer x1" in printed and "large_fov_face_risk x1" in printed
    files = [f for f in out.iterdir() if not f.name.startswith(".")]
    niftis = [f for f in files if f.name.endswith(".nii.gz")]
    assert len(niftis) == 1 and niftis[0].name.startswith("s1_")     # only the TMJ series
    for f in files:
        assert "DOE" not in f.name and "SECRET" not in f.name
        if f.suffix == ".json":
            text = f.read_text().upper()
            for secret in ("DOE", "SECRET-ID-777", "1970", "SYNTHETIC CLINIC"):
                assert secret not in text, secret
            doc = json.loads(f.read_text())
            assert doc["EchoTime"] and doc["MagneticFieldStrength"] == 3   # technical tags stay
