"""Regression tests for the independent review of the stage-1 import (2026-11-01). SYNTHETIC data only."""

from __future__ import annotations

import csv
import gzip
import json
import os
import shutil
import stat
from pathlib import Path

import numpy as np
import pytest

from synthetic_dicom import SeriesSpec, StudySpec, standard_bilateral_study, write_study
from test_datasets import (_dicom_manifest, _image2d_cohort, _image2d_manifest, _manifest, _nifti_cohort,
                           _write_manifest)
from tmjmri.datasets import labels as LB
from tmjmri.datasets.importer import _scan_output, import_dataset
from tmjmri.datasets.imageio import load_nifti, save_nifti, voxel_to_patient
from tmjmri.datasets.manifest import UnknownValue, manifest_errors
from tmjmri.deid import face as F
from tmjmri.ingest.inventory import make_ref

nib = pytest.importorskip("nibabel")
needs_dcm2niix = pytest.mark.skipif(shutil.which("dcm2niix") is None, reason="dcm2niix not installed")
needs_tesseract = pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")


def _axial(n: int, y: float, fov_px: int, n_slices: int, px: float = 2.0) -> SeriesSpec:
    return SeriesSpec("T2_TSE_AX", joint_x=0.0, joint_y=y, plane="axial", series_number=n, rows=fov_px,
                      cols=fov_px, pixel_mm=px, n_slices=n_slices, slice_gap_mm=3.0, thickness_mm=3.0,
                      tr=4000.0, te=90.0, acq_time=f"{102000 + n:06d}")


def _shift(series: list[SeriesSpec], y: float) -> list[SeriesSpec]:
    out = []
    for s in series:
        s2 = SeriesSpec(**{**s.__dict__})
        s2.joint_y = y
        out.append(s2)
    return out


def _labels_csv(root: Path, pids: list[str]) -> None:
    rows = [("patient_id", "joint", "disc_diagnosis", "effusion", "center")]
    for pid in pids:
        rows += [(pid, "right", "normal", "absent", "A"), (pid, "left", "normal", "absent", "A")]
    with open(root / "labels.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)


# ------------------------------------------------------------------ face, end to end
@needs_dcm2niix
def test_face_bearing_series_are_defaced_with_the_reference_of_their_own_study(tmp_path):
    src = tmp_path / "src"
    base, _ = standard_bilateral_study("siemens")
    # patient 1, visit 1 (joints at y = 0) and visit 2 (scanner coordinates 70 mm further) + axial head
    write_study(StudySpec(base.series, patient_id="SYNTH0001", patient_name="SYNTH0001"), src / "v1")
    visit2 = _shift(base.series, 70.0) + [_axial(20, 70.0, 120, 40)]
    write_study(StudySpec(visit2, patient_id="SYNTH0001", patient_name="SYNTH0001"), src / "v2")
    # patient 2: right joint only + an axial slab through the face (180 mm FOV, 15 x 3 mm)
    right = [s for s in base.series if s.plane == "localizer" or s.joint_x < 0] + [_axial(20, 0.0, 90, 15)]
    write_study(StudySpec(right, patient_id="SYNTH0002", patient_name="SYNTH0002"), src / "p2")
    _labels_csv(src, ["SYNTH0001", "SYNTH0002"])
    res = import_dataset(_dicom_manifest(tmp_path), src, tmp_path / "out", qa_sheet=False)
    axial = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    axial = [it for it in axial if it["attributes"]["plane"] == "axial"]
    assert len(axial) == 2 and all(it["face"]["action"] == "deface" for it in axial)
    for it in axial:
        joint_y = 70.0 if it["plane_geometry"]["center_lps_mm"][1] > 35 else 0.0
        data, aff, _ = load_nifti(res.out_dir / it["outputs"][0])
        y = voxel_to_patient(aff, np.argwhere(np.ones(data.shape[:3], bool)))[:, 1].reshape(data.shape[:3])
        front = y < joint_y - F.FACE_CUT_MM
        assert front.any() and not np.asarray(data)[front].any()          # nothing left in front of the cut
        assert np.asarray(data)[~front].any()
    assert res.card["face"]["defaced"] == 2 and res.card["gate_stage1"]["zero_phi_leaks"]


def test_non_mr_dicom_objects_are_excluded(tmp_path):
    src = tmp_path / "src"
    base, _ = standard_bilateral_study("siemens")
    photo = SeriesSpec("PHOTO", joint_x=-50.0, series_number=30, extra={"SOPClassUID": "1.2.840.10008.5.1.4.1.1.7"})
    write_study(StudySpec(base.series + [photo], patient_id="SYNTH0001", patient_name="SYNTH0001"), src / "p1")
    _labels_csv(src, ["SYNTH0001"])
    res = import_dataset(_dicom_manifest(tmp_path), src, tmp_path / "out", convert=False, qa_sheet=False)
    reasons = {e["reason"]: e["count"] for e in res.card["exclusions"]}
    assert reasons.get("not_mr_image:secondary_capture") == 1


def test_missing_patient_id_blocks_the_gate(tmp_path):
    src = tmp_path / "src"
    base, _ = standard_bilateral_study("siemens")
    write_study(StudySpec(base.series, patient_id="", patient_name=""), src / "p1")
    _labels_csv(src, ["SYNTH0001"])
    res = import_dataset(_dicom_manifest(tmp_path), src, tmp_path / "out", convert=False, qa_sheet=False)
    assert "patient_grouping_uncertain" in res.card["gate_stage1"]["reasons"]


# ------------------------------------------------------------------ masks
def _mask_manifest(tmp_path: Path, name: str) -> Path:
    return _write_manifest(tmp_path, _manifest("template_nifti_masks", id=name))


@pytest.mark.parametrize("bad", ["fraction", "nan"])
def test_non_integer_masks_stop_the_import(tmp_path, bad):
    src = tmp_path / "src"
    _nifti_cohort(src)
    p = src / "masks" / "A01_L.nii.gz"
    m, aff, _ = load_nifti(p)
    m = np.asarray(m, dtype=np.float32)
    m[m == 1] = 1.6 if bad == "fraction" else np.nan
    save_nifti(p, m, aff)
    with pytest.raises(UnknownValue) as exc:
        import_dataset(_mask_manifest(tmp_path, f"m_{bad}"), src, tmp_path / "out")
    assert exc.value.what == "masks/values"


def test_mask_with_flipped_axis_is_reoriented_exactly(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    p = src / "masks" / "A01_L.nii.gz"
    m, aff, _ = load_nifti(p)
    flipped_aff = aff.copy()
    flipped_aff[:3, 0] = -aff[:3, 0]
    flipped_aff[:3, 3] = aff[:3, 3] + aff[:3, 0] * (m.shape[0] - 1)       # same world positions
    save_nifti(p, np.asarray(m)[::-1], flipped_aff)
    res = import_dataset(_mask_manifest(tmp_path, "m_flip"), src, tmp_path / "out")
    assert res.card["labels"]["masks"] == {"disc": 4}
    item = next(json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()
                if any(o.endswith("_mask.nii.gz") for o in json.loads(x)["outputs"])
                and json.loads(x)["attributes"]["side"] == "L")
    out_mask, out_aff, _ = load_nifti(res.out_dir / [o for o in item["outputs"] if o.endswith("_mask.nii.gz")][0])
    world = voxel_to_patient(out_aff, np.argwhere(np.asarray(out_mask) > 0))
    expected = voxel_to_patient(aff, np.argwhere(np.asarray(m) > 0))
    assert np.allclose(np.sort(world, axis=0), np.sort(expected, axis=0))


def test_mask_off_the_image_grid_excludes_the_item_and_its_image(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    p = src / "masks" / "A01_L.nii.gz"
    m, aff, _ = load_nifti(p)
    shifted = aff.copy()
    shifted[:3, 3] += 10.0
    save_nifti(p, m, shifted)
    res = import_dataset(_mask_manifest(tmp_path, "m_shift"), src, tmp_path / "out")
    assert {"reason": "mask_not_on_image_grid", "count": 1} in res.card["exclusions"]
    assert len(list((res.out_dir / "images").rglob("*.nii.gz"))) == 3      # the excluded image is gone


def test_4d_volume_does_not_abort_the_import(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    p = src / "images" / "A01_L.nii.gz"
    v, aff, _ = load_nifti(p)
    save_nifti(p, np.stack([np.asarray(v)] * 3, axis=-1), aff)
    (src / "masks" / "A01_L.nii.gz").unlink()
    res = import_dataset(_mask_manifest(tmp_path, "m_4d"), src, tmp_path / "out")
    assert res.card["counts"]["items_kept"] == 4 and (res.out_dir / "qa" / "sample_sheet.png").exists()


def test_nifti_without_orientation_is_excluded(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    p = src / "images" / "A02_R.nii.gz"
    img = nib.load(str(p))
    bare = nib.Nifti1Image(np.asarray(img.dataobj), None)
    bare.set_sform(None, code=0)
    bare.set_qform(None, code=0)
    nib.save(bare, str(p))
    res = import_dataset(_mask_manifest(tmp_path, "m_noorient"), src, tmp_path / "out")
    assert {"reason": "nifti_without_orientation", "count": 1} in res.card["exclusions"]


# ------------------------------------------------------------------ identifiers
def test_refs_use_a_secret_salt_and_can_be_kept_across_imports(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    data = _manifest("template_nifti_masks", id="salted")
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out")
    subjects = json.loads((res.out_dir / "splits.json").read_text())["subjects"]
    public = f"{data['id']}|{data['splits']['seed']}"
    assert make_ref("pt", "A01", public) not in subjects                  # not recomputable from the manifest
    salt = res.key_file.read_text().strip()                               # kept in the key store
    assert len(salt) == 32 and make_ref("pt", "A01", salt) in subjects
    again = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out2")
    assert json.loads((again.out_dir / "splits.json").read_text())["subjects"] == subjects


def test_unmapped_source_text_is_refused():
    d = _manifest("template_image2d_cohort")
    d["attributes"]["center"] = {"from": "table", "key": "hospital"}
    assert any("a value map is required" in e for e in manifest_errors(d))
    d = _manifest("template_image2d_cohort")
    d["labels"]["fields"].append({"name": "note", "native": {"from": "table", "key": "note"}, "keep_only": True})
    assert any("needs a map" in e for e in LB.label_map_errors(d))
    d["labels"]["fields"][-1]["map"] = {"limited": {"disc_closed.category": "normal"}}
    assert any("keep_only maps every native value to {}" in e for e in LB.label_map_errors(d))
    fields = [{"name": "mol", "native": {"from": "table", "key": "mol"}, "keep_only": True, "map": {"yes": {}, "no": {}}}]
    assert LB.map_item(fields, {}, groups=None, row={"mol": "yes"}) == ({"mol": "yes"}, {})
    with pytest.raises(UnknownValue):
        LB.map_item(fields, {}, groups=None, row={"mol": "Doe Jane, seen 2021-03-04"})


def test_output_scan_finds_source_strings_and_header_text(tmp_path):
    dest = tmp_path / "out"
    (dest / "images" / "pt_x").mkdir(parents=True)
    (dest / "items.jsonl").write_text('{"note": "SECRET0042"}\n', encoding="utf-8")
    (dest / "images" / "pt_x" / "a.json").write_text('{"SeriesDescription": "x"}', encoding="utf-8")
    save_nifti(dest / "images" / "pt_x" / "a.nii.gz", np.zeros((2, 2, 2), np.int16), np.eye(4))
    img = nib.load(str(dest / "images" / "pt_x" / "a.nii.gz"))
    img.header["descrip"] = b"Time=101500"
    nib.save(img, str(dest / "images" / "pt_x" / "b.nii.gz"))
    codes = {f["code"]: f["count"] for f in _scan_output(dest, {"SECRET0042"})}
    assert codes == {"output:source_string_in_file": 1, "output:sidecar_key_not_allowed": 1,
                     "output:nifti_header_text": 1}


def test_cli_failure_prints_no_source_paths(tmp_path, capsys):
    from tmjmri.cli import main

    src = tmp_path / "src"
    _image2d_cohort(src)
    os.rename(src / "p001", src / "Doe_Jane_19800102")
    (src / "Doe_Jane_19800102" / "R_open.png").write_bytes(b"not an image")
    text = (src / "labels.csv").read_text(encoding="utf-8").replace("p001/", "Doe_Jane_19800102/")
    (src / "labels.csv").write_text(text, encoding="utf-8")
    data = _manifest("template_image2d_cohort", id="cli_fail", access="open")
    data["source"]["path_regex"] = r"(?P<key>(?P<patient>[A-Za-z0-9_]+)/(?P<side>[LR])_(?P<mouth>closed|open)\.png)$"
    data["source"]["table"] = {"path": "labels.csv", "key_column": "key", "item_key": "group:key"}
    code = main(["dataset", "import", str(_write_manifest(tmp_path, data)), str(src), "--out", str(tmp_path / "o")])
    out = capsys.readouterr()
    assert code == 7 and "Doe_Jane" not in out.out + out.err and "import failed" in out.err


@needs_dcm2niix
def test_convert_scrubs_files_when_a_later_series_fails(tmp_path, monkeypatch):
    from tmjmri.cli import main
    from tmjmri.ingest import convert as CV

    real = CV.dcm2niix_path()                 # the pinned one when installed with the package (P3-02)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    wrapper = bindir / "dcm2niix"
    wrapper.write_text(f"#!/bin/sh\nc=$(cat '{tmp_path}/n' 2>/dev/null || echo 0)\necho $((c+1)) > '{tmp_path}/n'\n"
                       f"[ \"$c\" -ge 2 ] && exit 1\nexec '{real}' \"$@\"\n", encoding="utf-8")
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(CV, "dcm2niix_path", lambda: str(wrapper))
    study, _ = standard_bilateral_study("siemens")
    write_study(study, tmp_path / "in")
    assert main(["convert", str(tmp_path / "in"), "--out", str(tmp_path / "nii")]) != 0
    files = list((tmp_path / "nii").glob("*.nii.gz"))
    assert files
    for f in files:
        assert gzip.decompress(f.read_bytes())[148:228].strip(b"\0 ") == b""
        side = json.loads(f.with_name(f.name[:-7] + ".json").read_text())
        assert "SeriesDescription" not in side and "AcquisitionTime" not in side


# ------------------------------------------------------------------ 2D exports
def test_exif_orientation_and_per_side_orientation(tmp_path):
    from PIL import Image

    src = tmp_path / "src"
    _image2d_cohort(src)
    p = src / "p001" / "L_closed.png"
    im = Image.open(p)
    exif = Image.Exif()
    exif[0x0112] = 6                                                     # rotate 90 degrees on display
    im.save(p, exif=exif)
    data = _manifest("template_image2d_cohort", id="exif_side", status="unverified_layout", access="open")
    data["source"]["path_regex"] = r"(?P<key>(?P<patient>p\d{3})/(?P<side>[LR])_(?P<mouth>closed|open)\.png)$"
    data["source"]["table"] = {"path": "labels.csv", "key_column": "key", "item_key": "group:key"}
    data["orientation_2d"]["by_side"] = {"L": {"image_right": "posterior", "image_down": "inferior"},
                                         "R": {"image_right": "anterior", "image_down": "inferior"}}
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out")
    items = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    for it in items:
        vol, aff, _ = load_nifti(res.out_dir / it["outputs"][0])
        assert np.allclose(aff[:3, 0], [0, 1, 0] if it["attributes"]["side"] == "L" else [0, -1, 0])
    paths = {r["source_paths"]: r["item_ref"] for r in csv.DictReader(open(res.private_dir / "map.csv"))}
    by_ref = {it["item_ref"]: it for it in items}
    rotated = load_nifti(res.out_dir / by_ref[paths["p001/L_closed.png"]]["outputs"][0])[0]
    upright = load_nifti(res.out_dir / by_ref[paths["p001/R_closed.png"]]["outputs"][0])[0]
    assert rotated.shape[:2] == (48, 64) and upright.shape[:2] == (64, 48)   # EXIF applied as displayed


@needs_tesseract
def test_ocr_excludes_images_with_burned_in_text(tmp_path):
    from PIL import Image, ImageDraw, ImageFont

    src = tmp_path / "src"
    yy, xx = np.mgrid[0:300, 0:400]
    blob = (40 + 120 * np.exp(-(((xx - 200) / 90.0) ** 2 + ((yy - 150) / 70.0) ** 2))).astype(np.uint8)
    rows = [("key", "label", "hospital")]
    (src / "p001").mkdir(parents=True)
    for side in ("L", "R"):
        for mouth in ("closed", "open"):
            im = Image.fromarray(blob, mode="L")
            if side == "R" and mouth == "open":
                font = ImageFont.load_default(size=28)
                ImageDraw.Draw(im).text((10, 240), "DOE JANE 1980-01-02", fill=255, font=font)
            im.save(src / "p001" / f"{side}_{mouth}.png")
            rows.append((f"p001/{side}_{mouth}.png", "normal", "H1"))
    with open(src / "labels.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    # a 2D export has no joint box: text anywhere excludes it (decision 2026-11-03, item 8)
    res = import_dataset(_image2d_manifest(tmp_path, "ocr_cohort"), src, tmp_path / "out", ocr=True)
    assert {"reason": "burned_in_text_suspected", "count": 1} in res.card["exclusions"]
    assert res.card["counts"]["items_kept"] == 3
    assert "burned_in_text_not_screened" not in res.card["gate_stage1"]["reasons"]
    assert not (res.private_dir / "ocr_excluded").exists()                # the review set is optional
    assert not list(res.out_dir.rglob("*ocr*"))
    rows = list(csv.DictReader(open(res.private_dir / "ocr_findings.csv", encoding="utf-8")))
    assert sorted(r["status"] for r in rows) == ["no_box", "none", "none", "none"]    # every output checked
    assert all(int(r["words"]) >= 1 for r in rows if r["status"] == "no_box")
    record = (res.private_dir / "ocr_findings.csv").read_text(encoding="utf-8")
    assert "DOE" not in record and "JANE" not in record                    # keyed hashes, never the text
    again = import_dataset(_image2d_manifest(tmp_path, "ocr_cohort2"), src, tmp_path / "out2", ocr=True,
                           ocr_review=True)
    assert (again.private_dir / "qa_ocr_excluded.png").exists()           # local review sheet only on request


def _blob_slab(center, normal, text=None, at=(0, 0), fov=160.0, n=6, px=0.5, fill=255):
    from PIL import Image, ImageDraw, ImageFont

    from test_datasets import _slab

    shape, aff = _slab(center, normal, fov=fov, n=n, px=px)
    w = shape[0]
    yy, xx = np.mgrid[0:w, 0:w]
    smooth = (30 + 30 * (xx + yy) / (2.0 * w)).astype(np.uint8)        # a gentle gradient, no texture
    im = Image.fromarray(smooth, mode="L")
    if text:
        ImageDraw.Draw(im).text(at, text, fill=fill, font=ImageFont.load_default(size=28))
    img = np.asarray(im, dtype=np.int16)                          # rows = j, columns = i
    return np.repeat(img.T[:, :, None], n, axis=2), aff


@needs_tesseract
def test_ocr_text_on_the_margins_keeps_the_crop_to_the_joint_box(tmp_path):
    # Decision 2026-11-03, item 8: text inside the joint box -> exclude; text only on the
    # margins -> keep the crop to the box (and its mask, cropped the same way).
    from test_datasets import _prov, _write_manifest

    from tmjmri.deid import crop as CR

    src = tmp_path / "src"
    margin, maff = _blob_slab([-50.0, 10.0, -20.0], [-1.0, 0.2, 0.0], "DOE JANE 1980-01-02", at=(20, 12))
    inside, iaff = _blob_slab([50.0, 10.0, -20.0], [1.0, 0.2, 0.0], "DOE JANE 1980-01-02", at=(60, 150))
    save_nifti(src / "images" / "A01_R.nii.gz", margin, maff)
    save_nifti(src / "images" / "A01_L.nii.gz", inside, iaff)
    mask = np.zeros(margin.shape, dtype=np.uint8)
    mask[150:170, 150:170, 2:4] = 1                               # the disc, near the joint centre
    save_nifti(src / "masks" / "A01_R.nii.gz", mask, maff)
    save_nifti(src / "masks" / "A01_L.nii.gz", np.zeros(inside.shape, dtype=np.uint8), iaff)
    data = _manifest("template_nifti_masks", id="ocr_box", status="unverified_layout")
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", ocr=True, **_prov(tmp_path, src))
    card = res.card
    assert card["counts"]["items_kept"] == 1
    assert {"reason": "burned_in_text_suspected", "count": 1} in card["exclusions"]
    codes = {f["code"]: f["count"] for f in card["phi"]["findings"]}
    assert codes["output:margin_text_items_cropped_to_joint_box"] == 1
    (row,) = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines() if '"excluded": null' in x]
    assert "margin_text_cropped_to_joint_box" in row["notes"] and row["attributes"]["side"] == "R"
    img, aff, _ = load_nifti(res.out_dir / row["outputs"][0])
    msk, maff2, _ = load_nifti(res.out_dir / row["outputs"][1])
    assert img.shape == msk.shape and np.allclose(aff, maff2)      # the mask follows the crop exactly
    assert img.shape[0] < margin.shape[0] and img.shape[1] < margin.shape[1]
    assert (msk == 1).sum() == (mask == 1).sum()                  # the disc label is kept whole
    box = CR.joint_box(np.mean(CR.extent(margin.shape, maff), axis=0))   # the joint = this slab's centre
    bounds = CR.voxel_bounds(box, margin.shape, maff)
    assert img.shape == tuple(b - a for a, b in bounds)                  # exactly the voxels of the box
    assert bounds[2] == (0, margin.shape[2])                             # the slab is thinner than the box
