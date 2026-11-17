"""Decisions of 2026-11-06 (answers to the questions of ADR-0012). SYNTHETIC data only."""

from __future__ import annotations

import csv
import inspect
import json
from pathlib import Path

import numpy as np
import pydicom
import pytest
import yaml

from synthetic_dicom import standard_bilateral_study, write_study
from test_datasets import (_dicom_cohort, _dicom_manifest, _image2d_cohort, _image2d_manifest, _manifest,
                           _nifti_cohort, _prov, _write_manifest, needs_dcm2niix)
from tmjmri import assemble as A
from tmjmri import examples as EX
from tmjmri import validation as V
from tmjmri.datasets import importer as IM
from tmjmri.datasets.imageio import load_nifti, nifti_header_facts, save_nifti
from tmjmri.datasets.importer import ImportBlocked, import_dataset
from tmjmri.datasets.integrity import DatasetIntegrityError, dataset_reference, verify_model_card
from tmjmri.deid import crop as CR
from tmjmri.deid import face as F
from tmjmri.ingest.inventory import build_inventory
from tmjmri.rules.engine import load_rules
from tmjmri.schemas import validation_errors


# ------------------------------------------------------------------ item 1: no anatomical scale
def test_the_anatomical_scale_is_withdrawn():
    assert not hasattr(F, "CONDYLE_AP_REFERENCE_MM") and not hasattr(F, "condyle_ap_width_px")
    assert "condyle_ap_px" not in inspect.signature(F.face_risk).parameters
    kw = dict(n_dims_image=2, spacing_known=False)
    assert F.face_risk((256, 256, 1), np.eye(4), None, published=True, **kw)["risk"] == "no"
    assert F.face_risk((256, 256, 1), np.eye(4), None, **kw) == {
        "risk": "unknown", "basis": "fov_unknown_unpublished", "anterior_reach_mm": None}


def test_an_unpublished_2d_dataset_without_pixel_size_is_not_imported(tmp_path):
    src = tmp_path / "src"
    _image2d_cohort(src)
    unpublished = _image2d_manifest(tmp_path, "unpub", access="dua")
    with pytest.raises(ImportBlocked, match="pixel size"):
        import_dataset(unpublished, src, tmp_path / "o1", **_prov(tmp_path, src))
    assert not (tmp_path / "o1").exists()                                  # nothing written
    data = yaml.safe_load(unpublished.read_text())
    data["id"], data["orientation_2d"]["pixel_spacing_mm"] = "unpub_px", 0.5   # the size alone: still refused
    with pytest.raises(ImportBlocked, match="image matrix"):                # (decision 2026-11-08, item 1)
        import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o2", **_prov(tmp_path, src))
    data["orientation_2d"]["image_matrix"] = [64, 48]                      # with size and matrix: imported
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o3", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 12


def test_an_unknown_pixel_size_is_written_as_unknown_never_as_1_mm(tmp_path):
    save_nifti(tmp_path / "known.nii.gz", np.zeros((4, 4, 1), np.int16), np.eye(4))
    save_nifti(tmp_path / "unknown.nii.gz", np.zeros((4, 4, 1), np.int16), np.eye(4), spacing_known=False)
    assert nifti_header_facts(tmp_path / "known.nii.gz")["spacing_known"] is True
    facts = nifti_header_facts(tmp_path / "unknown.nii.gz")
    assert (facts["spacing_known"], facts["spatial_unit"]) == (False, "unknown")
    src = tmp_path / "src"
    _image2d_cohort(src)                                                   # published, no pixel size
    res = import_dataset(_image2d_manifest(tmp_path, "pub"), src, tmp_path / "out", **_prov(tmp_path, src))
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert rows and all(r["mm"]["pixel_spacing_mm"] is None and r["mm"]["reason"] == "pixel_spacing_unknown"
                        for r in rows)
    written = [p for p in res.out_dir.rglob("*.nii.gz")]
    assert written and not any(nifti_header_facts(p)["spacing_known"] for p in written)
    sidecars = [json.loads(p.read_text()) for p in (res.out_dir / "images").rglob("*.json")]
    assert sidecars and not any("PixelSpacingDeclared" in s for s in sidecars)


def test_a_volume_whose_unit_is_unknown_is_never_measured_in_mm(tmp_path, monkeypatch):
    src = tmp_path / "src"
    _nifti_cohort(src)
    for p in (src / "images").glob("*.nii.gz"):                            # a writer that left the unit unset
        data, aff, _ = load_nifti(p)
        save_nifti(p, data, aff, spacing_known=False)
    data = _manifest("template_nifti_masks", id="unit_unknown", status="unverified_layout")
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 0
    assert {e["reason"] for e in res.card["exclusions"]} == {"face_not_placeable:voxel_size_unknown"}
    # the crop path of whole-head data never localizes such a volume
    import tmjmri.localize.joints as LJ

    monkeypatch.setattr(LJ, "localize", lambda *a, **k: pytest.fail("localized a volume of unknown size"))
    p = next((src / "images").glob("*.nii.gz"))
    it = IM.SRC.Item(item_ref="x", subject_key="k", subject_ref="s", kind="volume",
                     rel_paths=[p.relative_to(src).as_posix()], declared={})
    assert IM._write_joint_crops(it, src, tmp_path / "crops", None, {}) == ([], None)
    assert it.excluded == "voxel_size_unknown"


# ------------------------------------------------------------------ item 1: H5, the DICOM vouches for the scale
def _series_dir(root: Path, number: int) -> Path:
    return root / f"series_{number:03d}"


def _edit(folder: Path, change) -> None:
    for i, f in enumerate(sorted(folder.glob("*.dcm"))):
        ds = pydicom.dcmread(f)
        change(i, ds)
        ds.save_as(f, enforce_file_format=True)


def _joints_by_side(study: dict) -> dict:
    return {j["side"]: j for j in study["joints"]}


def test_the_scale_is_trusted_only_from_original_mr_images_with_consistent_tags(tmp_path):
    spec, _ = standard_bilateral_study("siemens")              # 5 / 9: right / left open-mouth PD
    write_study(spec, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    assert not validation_errors("series_inventory", doc)
    (study,) = doc["studies"]
    assert all(s["mm_scale"] == {"trusted": True, "reasons": []} for s in study["series"] if not s["is_localizer"])
    assert {j["gates"]["translation"]["status"] for j in study["joints"]} == {"limited"}

    _edit(_series_dir(tmp_path / "in", 5), lambda i, ds: setattr(ds, "ImageType", ["DERIVED", "SECONDARY"]))
    _edit(_series_dir(tmp_path / "in", 9),
          lambda i, ds: setattr(ds, "PixelSpacing", [0.5, 0.5] if i else [0.5, 0.49]))
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    (study,) = doc["studies"]
    by_number = {s["series_number"]: s for s in study["series"]}
    assert by_number[5]["mm_scale"] == {"trusted": False, "reasons": ["not_original_image"]}
    assert by_number[9]["mm_scale"] == {"trusted": False, "reasons": ["pixel_spacing_inconsistent"]}
    joints = _joints_by_side(study)
    assert joints["R"]["gates"]["translation"] == {
        "status": "not_assessable", "reasons": ["mm_scale_not_trusted", "mm_scale:not_original_image"]}
    assert joints["L"]["gates"]["translation"]["reasons"] == ["mm_scale_not_trusted", "mm_scale:pixel_spacing_inconsistent"]
    assert joints["R"]["gates"]["reduction"]["status"] == "ok"            # no mm needed to see the disc

    # a frame without PixelSpacing is unknown, never 1.0
    _edit(_series_dir(tmp_path / "in", 9), lambda i, ds: delattr(ds, "PixelSpacing") if i == 2 else None)
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    by_number = {s["series_number"]: s for s in doc["studies"][0]["series"]}
    assert by_number[9]["mm_scale"]["reasons"] == ["pixel_spacing_missing"]


@needs_dcm2niix
def test_dicom_import_keeps_mm_only_where_the_dicom_vouches_for_the_scale(tmp_path):
    src = tmp_path / "src"
    _dicom_cohort(src)
    _edit(_series_dir(src / "SYNTH0001", 5), lambda i, ds: setattr(ds, "ImageType", ["DERIVED", "SECONDARY"]))
    _edit(_series_dir(src / "SYNTH0002", 4), lambda i, ds: delattr(ds, "PixelSpacing"))   # coronal, right
    res = import_dataset(_dicom_manifest(tmp_path), src, tmp_path / "out", **_prov(tmp_path, src))
    assert {"reason": "pixel_spacing_unknown", "count": 1} in res.card["exclusions"]
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    kept = [r for r in rows if not r["excluded"]]
    derived = [r for r in kept if r["mm"]["mm_outputs"] != "available"]
    assert len(derived) == 1 and derived[0]["mm"]["reasons"] == ["mm_scale_not_trusted"]
    assert derived[0]["mm"]["mm_scale_reasons"] == ["not_original_image"]
    assert len(kept) - 1 == sum(1 for r in kept if r["mm"]["mm_outputs"] == "available")


def test_nifti_without_dicom_tags_and_2d_sources_give_no_mm_outputs(tmp_path):
    from test_datasets import _slab

    src = tmp_path / "src"
    for pid in ("A01", "A02"):                                             # 0.5 mm pixels: fine, yet no mm
        for side, x in (("R", -50.0), ("L", 50.0)):
            shape, aff = _slab([x, 10.0, -20.0], [1.0 if side == "L" else -1.0, 0.2, 0.0], fov=40.0, n=6, px=0.5)
            ii, jj, kk = np.meshgrid(*(np.arange(n) for n in shape), indexing="ij")
            save_nifti(src / "images" / f"{pid}_{side}.nii.gz", (100 + ii + jj + kk).astype(np.int16), aff)
    data = _manifest("template_nifti_masks", id="fine3d", status="unverified_layout")
    del data["source"]["masks"]
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    assert rows and {(r["mm"]["mm_outputs"], r["mm"]["reason"]) for r in rows} == {
        ("mm_unavailable", "scale_not_from_original_mr_dicom")}
    assert res.card["splits"]["mm_metric_items"] == {}
    assert "mm_outputs_need_original_mr_dicom" in res.card["limitations"]


def test_the_assembler_drops_millimetres_without_a_pixel_size():
    rules = load_rules()
    j = EX.synthetic_ddwr_right()
    full = A.assemble_joint(j, rules)
    assert full["condyle_mobility"]["translation_category"] != "not_assessable"
    j.open_pixel_spacing_mm = None
    out = A.assemble_joint(j, rules)
    mob = out["condyle_mobility"]
    assert (mob["translation_category"], mob["condyle_translation_mm"], mob["apex_offset_mm"]) == (
        "not_assessable", None, None)
    assert "pixel_spacing_unknown" in mob["reasons"]
    j = EX.synthetic_ddwr_right()
    j.closed_pixel_spacing_mm = None
    out = A.assemble_joint(j, rules)
    assert out["condyle_fossa_position"]["status"] == "not_assessable"
    assert all(s["anterior_space_mm"] is None and s["index_pct"] is None
               for s in out["condyle_fossa_position"]["per_slice"])
    assert out["condyle_mobility"]["condyle_translation_mm"] is None        # needs both series


# ------------------------------------------------------------------ item 2: the box centre
def test_box_centre_midway_in_ap_and_at_the_level_of_the_eminence_apex():
    roof, apex = np.array([-52.0, 0.0, 8.0]), np.array([-48.0, -12.0, 0.0])
    anchor = CR.temporal_anchor(roof, apex)
    assert anchor == pytest.approx([-50.0, -6.0, 0.0])                      # z at the apex, not 4.0
    box = CR.joint_box(anchor)
    closed_condyle, open_condyle = np.array([-50.0, 0.0, -4.0]), np.array([-50.0, -14.0, -6.0])
    head = 6.0
    for c in (closed_condyle, open_condyle):
        assert box.contains(c - head) and box.contains(c + head)


# ------------------------------------------------------------------ item 3: the safety metric
def test_minimum_test_sizes_follow_from_the_two_conditions():
    assert [V.minimum_patients(k) for k in (0, 1, 2)] == [59, 93, 124]     # the clinician's numbers
    for k, n in ((0, 59), (1, 93), (2, 124)):
        assert V.passes(k, n) and not V.passes(k, n - 1)
    assert V.upper_bound(0, 59) <= 0.05 < V.upper_bound(0, 58)
    assert V.minimum_patients(4) == 200 and V.upper_bound(4, 199) <= 0.05  # here the point estimate binds
    assert V.POINT_LIMIT == 0.02 and V.BOUND_LIMIT == 0.05


def test_a_miss_is_any_output_giving_ddwor_false_counted_per_patient():
    joints = [("A", "ddwor", "ddwor"), ("A", "ddwor", "normal"),        # one missed joint: A is missed
              ("B", "ddwor", "ddwor"), ("B", "ddwr", "ddwr"),
              ("C", "ddwor", "indeterminate"),                          # null: not cleared, not a miss
              ("D", "ddwor", "displaced_other"),                        # null as well
              ("E", "ddwor", "ddwr"),                                   # H8
              ("F", "ddwr", "normal"), ("F", "normal", "ddwor")]        # no reference DDwoR: not counted
    m = V.ddwor_safety(joints, datasets=["a" * 64])
    assert (m["n_patients"], m["n_missed"], m["null_joints"]) == (5, 2, 2)
    assert m["missed_as"] == {"ddwr": 1, "normal": 1} and m["null_means"] == "not_cleared"
    assert not m["passed"]
    ok = V.ddwor_safety([(f"p{i}", "ddwor", "ddwor") for i in range(92)] + [("x", "ddwor", "normal")])
    assert ok["passed"] and ok["n_patients"] == 93


def test_null_never_clears_in_the_flags():
    rules = load_rules()
    summaries = rules.domains["summary"]
    assert {s: A.ddwor_value(s) for s in summaries} == {
        "normal": False, "ddwr": False, "ddwor": True, "displaced_other": None, "not_visible": None,
        "indeterminate": None, "not_assessable": None}
    flags = EX.build_examples(rules)["tmj_flags"]
    assert flags["null_means"] == "not_cleared" and not validation_errors("flags", flags)
    committed = json.loads((Path(__file__).resolve().parents[1] / "examples" / "tmj_flags.synthetic.json").read_text())
    assert committed["null_means"] == "not_cleared" and not validation_errors("flags", committed)
    assert not validation_errors("flags", {**flags, "null_means": "not_cleared"})
    assert validation_errors("flags", {k: v for k, v in flags.items() if k != "null_means"})


def _joint_label_cohort(root: Path, n_external: int, missed: int = 0) -> None:
    """One sagittal NIfTI slab per joint and a joint table: centre H2 holds n_external patients
    with a DDwoR joint (the external test), centre H1 a few others."""
    from test_datasets import _slab

    rows = [("stem", "diagnosis", "hospital")]
    joints = [(f"E{i:03d}", "R", "ddwor", "H2") for i in range(n_external)]
    joints += [("E000", "L", "ddwr", "H2")]                               # a second joint of one patient
    joints += [("T001", "R", "ddwr", "H1"), ("T001", "L", "ddwor", "H1"), ("T002", "R", "normal", "H1")]
    for pid, side, dx, hosp in joints:
        x = -50.0 if side == "R" else 50.0
        shape, aff = _slab([x, 10.0, -20.0], [1.0 if side == "L" else -1.0, 0.2, 0.0], fov=20.0, n=4, px=1.0)
        ii, jj, kk = np.meshgrid(*(np.arange(n) for n in shape), indexing="ij")
        save_nifti(root / "images" / f"{pid}_{side}.nii.gz", (100 + 2 * ii + jj + kk).astype(np.int16), aff)
        rows.append((f"{pid}_{side}", dx, hosp))
    with open(root / "labels.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)


def _joint_label_dataset(tmp_path: Path, n_external: int, standard: str):
    src = tmp_path / f"src_{standard}"
    _joint_label_cohort(src, n_external)
    data = _manifest("template_nifti_masks", id=f"disc_external_{standard}", status="unverified_layout")
    del data["source"]["masks"]
    data["source"]["table"] = {"path": "labels.csv", "key_column": "stem", "item_key": "stem"}
    data["source"]["path_regex"] = r"^images/(?P<patient>[ET]\d{3})_(?P<side>[LR])\.nii\.gz$"
    data["attributes"]["center"] = {"from": "table", "key": "hospital", "map": {"H1": "c1", "H2": "c2"}}
    data["labels"] = {"level": "joint", "reader": "synthetic", "reference_standard": standard, "fields": [
        {"name": "disc_diagnosis", "native": {"from": "table", "key": "diagnosis"},
         "map": {"normal": {"disc_closed.summary": "normal"}, "ddwr": {"disc_closed.summary": "ddwr"},
                 "ddwor": {"disc_closed.summary": "ddwor"}}}]}
    data["splits"]["external_test_centers"] = ["c2"]
    return import_dataset(_write_manifest(tmp_path, data), src, tmp_path / f"out_{standard}", **_prov(tmp_path, src))


def test_a_disc_model_card_needs_the_gate_on_a_consensus_or_surgical_external_test(tmp_path):
    res = _joint_label_dataset(tmp_path, 59, "consensus")
    assert res.card["gate_stage1"]["met"], res.card["gate_stage1"]
    assert res.card["labels"]["reference_standard"] == "consensus"
    labels = [json.loads(x) for x in (res.out_dir / "labels.jsonl").read_text().splitlines()]
    assert len(V.reference_ddwor_patients(labels)) == 59
    ref = dataset_reference(res.out_dir, ["train", "external_test"])
    sha = ref["dataset_sha256"]
    card = {"schema_version": "0.3.0", "model": {"name": "disc_position", "version": "0.0.1"},
            "code": {"git_sha": "b" * 40, "git_dirty": False}, "datasets": [ref],
            "intended_use": "research_use_only", "outputs": ["disc_position"]}

    def with_metric(m, base=card):
        return {**base, "safety": {V.METRIC_KEY: m}}

    def patients(n, misses=0):
        return [(f"p{i}", "ddwor", "ddwor") for i in range(n - misses)] + [(f"m{i}", "ddwor", "ddwr")
                                                                            for i in range(misses)]

    with pytest.raises(DatasetIntegrityError, match="missing"):
        verify_model_card(card, [res.out_dir])
    assert verify_model_card(with_metric(V.ddwor_safety(patients(59), datasets=[sha])), [res.out_dir])
    # one miss in 59: point estimate 1.7 % is within 2 %, the bound is not within 5 %
    with pytest.raises(DatasetIntegrityError, match="at least 93 patients"):
        verify_model_card(with_metric(V.ddwor_safety(patients(59, 1), datasets=[sha])), [res.out_dir])
    forged = {**V.ddwor_safety(patients(40), datasets=[sha]), "passed": True}   # recomputed
    with pytest.raises(DatasetIntegrityError, match="upper bound"):
        verify_model_card(with_metric(forged), [res.out_dir])
    with pytest.raises(DatasetIntegrityError, match="60 patients with DDwoR counted"):  # not more, not fewer
        verify_model_card(with_metric(V.ddwor_safety(patients(60), datasets=[sha])), [res.out_dir])
    joints_counted = {**V.ddwor_safety(patients(59), datasets=[sha]), "unit": "joint"}
    with pytest.raises(DatasetIntegrityError, match="schema"):
        verify_model_card(with_metric(joints_counted), [res.out_dir])
    # a single-reader reference does not count
    single = _joint_label_dataset(tmp_path, 59, "single_reader")
    sref = dataset_reference(single.out_dir, ["train", "external_test"])
    scard = {**card, "datasets": [sref]}
    with pytest.raises(DatasetIntegrityError, match="consensus or surgical"):
        verify_model_card(with_metric(V.ddwor_safety(patients(59), datasets=[sref["dataset_sha256"]]), scard),
                          [single.out_dir])
    assert verify_model_card({**card, "outputs": ["pretraining_only"]}, [res.out_dir])


def test_the_exporter_refuses_volumes_of_unknown_size(tmp_path):
    from tmjmri.datasets import cloud as CL

    src = tmp_path / "src"
    _nifti_cohort(src)
    data = _manifest("template_nifti_masks", id="exp_check", status="unverified_layout")
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    assert res.card["counts"]["items_kept"] == 4 and CL._face_problems(res.out_dir) == []
    rows = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    rel = rows[0]["outputs"][0]
    img, aff, _ = load_nifti(res.out_dir / rel)
    save_nifti(res.out_dir / rel, img, aff, spacing_known=False)          # a stale or edited file
    assert CL._face_problems(res.out_dir) == [f"voxel_size_unknown:{rel}"]
    save_nifti(res.out_dir / rel, img, aff)
    # a record whose joints would put the face inside this slab: the exporter's own check finds
    # voxels in front of the cut plane (the cut never enters a box: 35 mm vs 25 mm)
    from tmjmri.datasets.imageio import corners

    mid = float(corners(img.shape, aff)[:, 0].mean())                    # the midline through this slab
    moved = dict(rows[0])
    moved["face"] = {**moved["face"], "joint_reference": {"centers_lps_mm": {"R": [mid - 2.0, 60.0, -20.0],
                                                                             "L": [mid + 2.0, 60.0, -20.0]}}}
    lines = [json.dumps(moved)] + [json.dumps(r) for r in rows[1:]]
    (res.out_dir / "items.jsonl").write_text("\n".join(lines) + "\n")
    assert CL._face_problems(res.out_dir) == [f"face_not_removed:{rel}"]
