"""Stage-0 ingest on SYNTHETIC multivendor studies + real vendor headers shipped with pydicom/nibabel."""

import gzip
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pydicom
import pytest

from synthetic_dicom import SeriesSpec, StudySpec, VENDORS, standard_bilateral_study, write_study
from tmjmri.ingest import classify as C
from tmjmri.ingest import tokens as T
from tmjmri.ingest.dicomio import Frame, read_header
from tmjmri.ingest.inventory import build_inventory
from tmjmri.schemas import validation_errors


# ------------------------------------------------------------------ tokens
@pytest.mark.parametrize("text,side", [
    ("PD_TSE_SAG_R_CLOSED", "R"), ("t2 tse fs sag LT", "L"), ("PD sag links geschlossen", "L"),
    ("PD сагіт правий закр", "R"), ("PD сагит левый", "L"), ("TMJ bilat PD", "bilateral"),
    ("PD_TSE_SAG", None), ("TRUFI cine", None),
])
def test_side_tokens(text, side):
    assert T.side_from_tokens(T.tokenize(text))[0] == side


@pytest.mark.parametrize("text,state", [
    ("PD_SAG_R_OPEN", "open"), ("pd sag cm", "closed"), ("PD offen", "open"), ("ПД відкр", "open"),
    ("PD закритий", "closed"), ("cine trufi", "cine"), ("half open", "intermediate"), ("PD_SAG", None),
    ("open closed", None),
])
def test_mouth_tokens(text, state):
    assert T.mouth_from_tokens(T.tokenize(text))[0] == state


@pytest.mark.parametrize("text,cls", [
    ("PD_TSE_FS", "PD"), ("t2_tse_fs_sag", "T2"), ("T2W SPAIR", "T2"), ("STIR cor", "STIR"),
    ("tirm_sag", "STIR"), ("t1_se", "T1"), ("t2star_fl2d", "GRE"), ("PD/T2 dual", None), ("TMJ R", None),
])
def test_sequence_tokens(text, cls):
    assert T.sequence_from_tokens(T.tokenize(text))[0] == cls


@pytest.mark.parametrize("text,fs", [
    ("PD_FS", True), ("t2fs", True), ("T2W_SPAIR", True), ("PDW SPIR", True), ("PD noFS", False),
    ("Dixon W", True), ("T1 WATER", True), ("T1 W", None), ("PD_TSE", None),
])
def test_fat_suppression_tokens(text, fs):
    assert T.fat_suppression_tokens(T.tokenize(text))[0] is fs


# ------------------------------------------------------------------ classification helpers
def test_vendor_and_field():
    assert C.normalize_vendor("GE MEDICAL SYSTEMS") == "ge"
    assert C.normalize_vendor("Siemens Healthineers") == "siemens"
    assert C.normalize_vendor("TOSHIBA_MEC") == "canon"
    assert C.normalize_vendor("UIH") == "united_imaging"
    assert C.normalize_vendor("Hitachi Medical Corporation") == "fujifilm"
    assert C.normalize_vendor("Esaote") == "other"
    assert C.normalize_vendor(None) == "unknown"
    assert C.field_info(15000.0)[:2] == (1.5, True)          # legacy gauss value
    assert C.field_info(0.55)[1] is False
    assert "field_strength_unvalidated" in C.field_info(7.0)[2]


def test_frame_center_uses_pixel_geometry_not_corner():
    row, col = [0.0, -0.94, 0.34], [0.0, 0.0, -1.0]
    row = list(np.array(row) / np.linalg.norm(row))
    center = np.array([-50.0, 0.0, -20.0])
    rows = cols = 64
    ps = 0.5
    ipp = center - np.array(row) * ps * (cols - 1) / 2 - np.array(col) * ps * (rows - 1) / 2
    f = Frame(tuple(row + col), tuple(ipp), (ps, ps), 3.0, rows, cols)
    assert np.allclose(C.frame_center(f), center)


def test_plane_labels():
    def lbl(n):
        return C.plane_of_normal(np.array(n, float) / np.linalg.norm(n))[0]
    assert lbl([1, 0, 0]) == "sagittal"
    t = math.radians(20)
    assert lbl([math.cos(t), math.sin(t), 0]) == "oblique_sagittal"
    t = math.radians(40)
    assert lbl([math.cos(t), math.sin(t), 0]) == "oblique_ambiguous"
    assert lbl([0, 1, 0]) == "coronal"
    assert lbl([0, 0, 1]) == "axial"


# ------------------------------------------------------------------ full synthetic studies
def _series_by_number(study):
    return {s["series_number"]: s for s in study["series"]}


@pytest.mark.parametrize("vendor", sorted(VENDORS))
def test_bilateral_study_all_series_classified(tmp_path, vendor):
    spec, truth = standard_bilateral_study(vendor)
    write_study(spec, tmp_path / "in")
    doc, private = build_inventory(tmp_path / "in", salt="test")
    assert not validation_errors("series_inventory", doc)
    (study,) = doc["studies"]
    got = _series_by_number(study)
    assert set(got) == set(truth)
    for n, (cls, fs, plane, side, mouth) in truth.items():
        s = got[n]
        if cls == "LOCALIZER":
            assert s["is_localizer"], n
            continue
        assert s["sequence"]["class"] == cls, (n, s["sequence"])
        assert s["sequence"]["agreement"] == "agree", (n, s["sequence"])
        assert s["fat_suppression"]["value"] is fs, (n, s["fat_suppression"])
        assert s["plane"]["label"] == plane, (n, s["plane"])
        assert s["side"]["value"] == side and not s["side"]["conflict"], (n, s["side"])
        assert s["mouth"]["state"] == mouth, (n, s["mouth"])
    assert study["scanner"]["vendor"] == vendor
    assert study["quality"]["status"] == "diagnostic", study["quality"]
    assert not study["laterality"]["blocks_report"]
    for j in study["joints"]:
        for gate in ("disc_closed", "reduction", "direction_ml", "effusion", "marrow"):
            assert j["gates"][gate]["status"] == "ok", (j["side"], gate, j["gates"][gate])
        assert j["gates"]["osseous"]["status"] == "limited"   # MRI is screening only


def test_without_descriptions_side_from_geometry_and_mouth_from_order(tmp_path):
    spec, truth = standard_bilateral_study("siemens", with_tokens=False)
    write_study(spec, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    (study,) = doc["studies"]
    got = _series_by_number(study)
    for n, (cls, fs, plane, side, mouth) in truth.items():
        if cls == "LOCALIZER":
            assert got[n]["is_localizer"]
            continue
        assert got[n]["side"]["value"] == side and got[n]["side"]["method"] == "geometry_relative"
        assert got[n]["sequence"]["agreement"] == "tags_only"
    pd_sag = [s for s in study["series"] if s["sequence"]["class"] == "PD" and s["plane"]["label"] == "oblique_sagittal"]
    assert {s["mouth"]["state"] for s in pd_sag} == {"closed", "open"}
    assert all(s["mouth"]["state"] == truth[s["series_number"]][4] for s in pd_sag)   # earliest closed, latest open
    assert all(s["mouth"]["method"] == "acquisition_order" and s["mouth"]["confidence"] == "low" for s in pd_sag)
    assert all("mouth_state_inferred_from_order" in s["needs_confirmation"] for s in pd_sag)
    for j in study["joints"]:
        assert j["gates"]["reduction"]["status"] == "limited"
        assert j["gates"]["effusion"]["status"] == "not_assessable"   # T2 closed state unknown
    assert study["quality"]["status"] == "limited"


def test_side_conflict_blocks_report(tmp_path):
    spec, _ = standard_bilateral_study("siemens")
    # mislabel a left-joint series as right in its description
    left_pd = next(s for s in spec.series if s.description == "PD_TSE_SAG_L_CLOSED")
    left_pd.description = "PD_TSE_SAG_R_CLOSED"
    write_study(spec, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    (study,) = doc["studies"]
    s = next(x for x in study["series"] if x["series_number"] == left_pd.series_number)
    assert s["side"]["conflict"] and s["side"]["value"] == "unknown"
    assert study["laterality"]["blocks_report"] is True
    assert "side_conflict" in s["needs_confirmation"]


def test_bilateral_single_series_is_split(tmp_path):
    study = StudySpec([SeriesSpec("PD SAG BOTH CLOSED", joint_x=-50.0, bilateral_second_x=50.0, plane="sagittal")])
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    (s,) = doc["studies"][0]["series"]
    assert s["side"]["value"] == "bilateral"
    assert sorted(ss["side"] for ss in s["subseries"]) == ["L", "R"]
    joints = {j["side"] for j in doc["studies"][0]["joints"]}
    assert joints == {"L", "R"}


def test_bilateral_series_needs_three_slices_on_each_joint(tmp_path):
    # 2 + 2 slices: 4 in the series, but only 2 through each joint (answers: "< 3 slices
    # through the condyle" -> not assessable).
    study = StudySpec([SeriesSpec("PD SAG BOTH CLOSED", joint_x=-50.0, bilateral_second_x=50.0, plane="sagittal",
                                  n_slices=2)])
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    st = doc["studies"][0]
    (s,) = st["series"]
    assert s["side"]["value"] == "bilateral" and not s["qc"]["gates_failed"]
    for j in st["joints"]:
        gate = j["gates"]["disc_closed"]
        assert gate["status"] == "not_assessable", j["side"]
        assert "series_gate:fewer_than_3_slices_on_this_joint" in gate["reasons"]
    assert st["quality"]["status"] == "nondiagnostic"


def test_midline_coronal_showing_both_joints_serves_both(tmp_path):
    # One coronal image 154 mm wide centred on the midline contains both joints: it must not be
    # given one side by comparison with the sagittal slabs.
    study = StudySpec([
        SeriesSpec("PD SAG CLOSED", joint_x=-50.0, series_number=1),
        SeriesSpec("PD SAG CLOSED", joint_x=50.0, series_number=2),
        SeriesSpec("PD COR CLOSED", joint_x=0.0, plane="coronal", rows=256, cols=256, pixel_mm=0.6, series_number=3),
    ])
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    st = doc["studies"][0]
    assert not validation_errors("series_inventory", doc)
    cor = next(s for s in st["series"] if s["series_number"] == 3)
    assert cor["side"]["value"] == "bilateral" and not cor["side"]["conflict"]
    assert "both_joints_in_plane" in cor["qc"]["flags"]
    for j in st["joints"]:
        assert j["gates"]["direction_ml"]["status"] == "ok", j["side"]
        assert cor["series_ref"] in j["series"]["closed_cor"]


def test_one_sided_coronal_goes_to_the_nearer_joint(tmp_path):
    study = StudySpec([
        SeriesSpec("PD SAG CLOSED", joint_x=-50.0, series_number=1),
        SeriesSpec("PD SAG CLOSED", joint_x=50.0, series_number=2),
        SeriesSpec("PD COR CLOSED", joint_x=50.0, plane="coronal", series_number=3),   # 16 mm wide, left joint
    ])
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    st = doc["studies"][0]
    cor = next(s for s in st["series"] if s["series_number"] == 3)
    assert cor["side"]["value"] == "L" and cor["side"]["method"] == "geometry_relative"
    gates = {j["side"]: j["gates"]["direction_ml"]["status"] for j in st["joints"]}
    assert gates == {"L": "ok", "R": "not_assessable"}


@pytest.mark.parametrize("age,mode", [("015Y", "yes"), ("045Y", "no"), (None, "unknown")])
def test_pediatric_mode_from_age(tmp_path, age, mode):
    study = StudySpec([SeriesSpec("PD_SAG_R_CLOSED")], age=age)
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    assert doc["studies"][0]["pediatric_mode"] == mode


@pytest.mark.parametrize("extra,effusion,marrow", [
    # decision 2026-10-31, item 3
    ([], ("not_assessable", ["no_fluid_sensitive_closed_series"]), ("not_assessable", ["marrow_sequences_missing"])),
    ([SeriesSpec("STIR_SAG_R_CLOSED", scanning_sequence="IR\\SE", tr=4000, te=40, ti=150, series_number=2)],
     ("limited", ["non_reference_sequence_only"]), ("limited", ["sclerosis_not_assessable"])),
    ([SeriesSpec("PD_FS_SAG_R_CLOSED", scan_options="FS", series_number=2)],
     ("limited", ["non_reference_sequence_only"]), ("limited", ["sclerosis_not_assessable"])),
    ([SeriesSpec("T2_SAG_R_CLOSED", tr=3000, te=90, series_number=2)],
     ("ok", []), ("limited", ["edema_on_t2_without_fat_suppression"])),
    ([SeriesSpec("T2_FS_SAG_R_CLOSED", tr=3000, te=90, scan_options="FS", series_number=2)],
     ("ok", []), ("ok", [])),                                  # PD without FS + T2 FS: both bases
])
def test_effusion_and_marrow_gates_follow_the_decided_sequences(tmp_path, extra, effusion, marrow):
    study = StudySpec([SeriesSpec("PD_SAG_R_CLOSED", series_number=1)] + extra)
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    (joint,) = doc["studies"][0]["joints"]
    g = joint["gates"]
    assert (g["effusion"]["status"], g["effusion"]["reasons"]) == effusion
    assert (g["marrow"]["status"], g["marrow"]["reasons"]) == marrow


def test_quality_gates_make_outputs_not_assessable(tmp_path):
    study = StudySpec([
        SeriesSpec("PD_SAG_R_CLOSED", thickness_mm=4.0, series_number=1),
        SeriesSpec("PD_SAG_R_OPEN", pixel_mm=0.9, series_number=2, acq_time="101600"),
    ])
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    st = doc["studies"][0]
    s1, s2 = sorted(st["series"], key=lambda s: s["series_number"])
    assert "slice_thickness_gt_3_5mm" in s1["qc"]["gates_failed"]
    assert "inplane_pixel_gt_0_7mm" in s2["qc"]["gates_failed"]
    (joint,) = st["joints"]
    assert joint["gates"]["disc_closed"]["status"] == "not_assessable"
    assert st["quality"]["status"] == "nondiagnostic"


def test_stir_and_field_flags(tmp_path):
    study = StudySpec([
        SeriesSpec("STIR_SAG_R", scanning_sequence="IR\\SE", tr=4000, te=40, ti=150, series_number=1, field_T=0.55),
        SeriesSpec("IR_SAG_R", scanning_sequence="IR\\SE", tr=4000, te=40, ti=230, series_number=2, field_T=3.0),
    ])
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    s1, s2 = sorted(doc["studies"][0]["series"], key=lambda s: s["series_number"])
    assert s1["sequence"]["class"] == "STIR" and s1["fat_suppression"]["value"] is True
    assert "field_strength_unvalidated" in s1["qc"]["flags"]
    # TI 230 ms outside 120-220: STIR only because the description says so, and it is recorded
    assert s2["sequence"]["class"] == "IR_other"
    assert "field_strength_unvalidated" in doc["studies"][0]["ood_flags"]


def test_inventory_contains_no_identifiers(tmp_path):
    secret_dir = tmp_path / "in" / "DOE_JANE_1970"
    # The description itself carries a name and a date (a failed "Clean Descriptors").
    study = StudySpec([SeriesSpec("PD_SAG_R_CLOSED DOE JANE 01.02.1970", series_number=1,
                                  extra={"ProtocolName": "TMJ DOE^JANE"})],
                      patient_id="SECRET-ID-777", patient_name="DOE^JANE")
    write_study(study, secret_dir)
    doc, private = build_inventory(tmp_path / "in", salt="t")
    text = json.dumps(doc, ensure_ascii=False).upper()
    for secret in ("DOE", "JANE", "SECRET-ID-777", study.study_uid, "1970"):
        assert secret.upper() not in text, secret
    (s,) = doc["studies"][0]["series"]
    assert s["description_tokens"] == ["closed", "pd", "r", "sag", "tmj"]
    assert s["side"]["value"] == "R" and s["mouth"]["state"] == "closed"   # still usable
    assert any(study.study_uid == row["uid"] for row in private)   # mapping stays private


def test_mouth_order_never_pairs_unknown_sides(tmp_path):
    study = StudySpec([SeriesSpec(None, joint_x=0.0, series_number=1, acq_time="100000"),
                       SeriesSpec(None, joint_x=5.0, series_number=2, acq_time="100100")])
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    for s in doc["studies"][0]["series"]:
        assert s["side"]["value"] == "unknown"
        assert s["mouth"]["state"] == "unknown"


# ------------------------------------------------------------------ real vendor headers
def _real_files(tmp_path):
    out = []
    pyd = Path(pydicom.__file__).parent / "data" / "test_files"
    for name in ("MR_small.dcm", "MR_small_implicit.dcm", "MR_small_bigendian.dcm"):
        if (pyd / name).exists():
            out.append(pyd / name)
    try:
        import nibabel
        nd = Path(nibabel.__file__).parent / "nicom" / "tests" / "data"
        for name in ("0.dcm", "1.dcm", "csa_slice_norm.dcm"):
            if (nd / name).exists():
                out.append(nd / name)
        for name in ("philips_mprage.dcm.gz", "siemens_dwi_1000.dcm.gz"):
            if (nd / name).exists():
                dst = tmp_path / name.replace(".gz", "")
                with gzip.open(nd / name, "rb") as fin, open(dst, "wb") as fout:
                    shutil.copyfileobj(fin, fout)
                out.append(dst)
    except ImportError:
        pass
    return out


def test_real_vendor_headers_parse(tmp_path):
    files = _real_files(tmp_path)
    if not files:
        pytest.skip("no bundled DICOM test files available")
    for f in files:
        h = read_header(f)
        assert h is not None, f.name
        toks = T.tokenize(h.series_description, h.protocol_name, h.sequence_name)
        seq = C.classify_sequence(h, toks)
        fs = C.classify_fat_suppression(h, toks, seq["class"])
        plane = C.classify_plane(h.frames)
        assert seq["class"] in ("PD", "T1", "T2", "STIR", "GRE", "FLAIR", "IR_other", "unknown")
        assert fs["value"] in (True, False, None)
        assert plane["label"] in ("sagittal", "oblique_sagittal", "coronal", "oblique_coronal", "axial",
                                  "oblique_axial", "oblique_ambiguous", "mixed", "unknown")
        assert C.normalize_vendor(h.manufacturer) in ("siemens", "ge", "philips", "canon", "united_imaging",
                                                      "fujifilm", "other", "unknown")


def test_real_headers_inventory_is_schema_valid(tmp_path):
    files = _real_files(tmp_path)
    if not files:
        pytest.skip("no bundled DICOM test files available")
    src = tmp_path / "real"
    src.mkdir()
    for i, f in enumerate(files):
        shutil.copy(f, src / f"f{i:02d}.dcm")
    doc, _ = build_inventory(src, salt="t")
    assert not validation_errors("series_inventory", doc)
    assert doc["files"]["dicom"] >= 1


# ------------------------------------------------------------------ stacks inside one series
def test_dual_echo_series_is_split_into_pd_and_t2(tmp_path):
    """Validation-Project-like dual echo: TR 2000 ms, TE 17 (PD) and 102 ms (T2) in one series."""
    study = StudySpec([SeriesSpec("PD T2 SAG R CLOSED", tr=2000.0, te=None, echo_times=[17.0, 102.0])])
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    assert not validation_errors("series_inventory", doc)
    st = doc["studies"][0]
    stacks = sorted(st["series"], key=lambda s: s["stack_key"])
    assert [s["stack_key"] for s in stacks] == ["te102", "te17"]
    by_key = {s["stack_key"]: s for s in stacks}
    assert by_key["te17"]["sequence"]["class"] == "PD"
    assert by_key["te102"]["sequence"]["class"] == "T2"
    assert by_key["te17"]["parent_series_ref"] == by_key["te102"]["parent_series_ref"] is not None
    assert all(s["geometry"]["n_slices"] == 7 for s in stacks)
    (joint,) = st["joints"]
    assert joint["gates"]["disc_closed"]["status"] == "ok"
    assert joint["gates"]["effusion"]["status"] == "ok"


def test_repeated_positions_are_flagged_as_dynamic(tmp_path):
    study = StudySpec([SeriesSpec(None, n_slices=1, repeat_positions=6, series_number=1),
                       SeriesSpec("PD_SAG_R_CLOSED", series_number=2)])
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    cine = next(s for s in doc["studies"][0]["series"] if s["series_number"] == 1)
    assert "repeated_positions" in cine["qc"]["flags"]
    assert cine["mouth"] == {"state": "cine", "method": "repeated_positions",
                             "evidence": ["frames=6", "positions=1"], "confidence": "low"}
    assert "dynamic_series" in cine["needs_confirmation"]
