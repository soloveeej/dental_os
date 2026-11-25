"""The audit of 2026-11-18, findings P3-02…P3-11 that need no decision of the clinician
(claude/audit-dental-tmj-mri-2026-11-18-part3.md, section 5, P3); each test names its finding."""

from __future__ import annotations

import json

import numpy as np
import pytest

from tmjmri import assemble as A
from tmjmri import examples as EX
from tmjmri.rules import criteria as K
from tmjmri.rules import load_rules

NOT_NUMBERS = [np.float32("nan"), np.float64("nan"), float("nan"), float("inf"), -np.inf, np.float32("inf"), True,
               False, np.bool_(True), "12", None]


# ------------------------------------------------------------------ P3-05: a measurement that is not a number
@pytest.mark.parametrize("value", NOT_NUMBERS, ids=repr)
def test_p3_05_an_angle_that_is_not_a_finite_number_is_not_identified(value):
    rules = load_rules()
    assert K.pb_criterion(value, rules) == "not_identified"
    assert K._secondary_criterion(value, rules) is None
    primary, secondary = rules.param("primary_reference_method"), rules.param("secondary_reference_method")
    pb = K.pb_assess({primary: value, secondary: 5.0}, rules)
    assert (pb.criterion, pb.reasons) == ("not_identified", ("primary_method_not_computable",))
    # nor does it stand for the secondary method, or for the tangent control
    pb = K.pb_assess({primary: 0.0, secondary: value}, rules, tangent_offset_deg=value)
    assert pb.criterion == "normal" and secondary not in pb.per_method and "pb_tangent_line_disagrees" not in pb.reasons


def test_p3_05_numbers_of_numpy_types_still_count():
    rules = load_rules()
    assert [K.pb_criterion(v, rules) for v in (np.float32(20.0), np.float64(-20.0), np.int64(0), 20)] == \
        ["anterior", "posterior", "normal", "anterior"]


@pytest.mark.parametrize("value", [np.float32("nan"), float("inf"), True], ids=repr)
def test_p3_05_a_millimetre_that_is_not_a_finite_number_gives_no_category(value):
    rules = load_rules()
    assert K.disc_motion(value, rules)[0] == "unknown"        # a NaN shift read as "the disc moves"
    assert K.opened(value, rules) == "unknown"
    assert K.translation_category(value, rules, 0.5)[0] == "not_assessable"
    assert K.pullinger(value, 2.0, rules) == (None, "not_assessable")
    assert K.clinical_freshness(value, rules) == "absent"
    assert K.opening_below_limit(value, True, None, rules) == "unknown"
    assert K.opening_below_limit(35.0, False, value, rules) == "unknown"
    grade, reasons = K.djd_grade([{"type": "osteophyte", "size_mm": value, "visible_in_two_orientations": True}],
                                 rules)
    assert (grade, reasons) == (None, ["feature_size_missing"])
    rules.features["jma_comparison"] = {"enabled": True}          # disabled by the rules; switched on here
    assert K.jma_comparison(value, 30.0, 10, rules) == ("not_assessable", ["translation_not_available"])
    assert K.jma_comparison(30.0, value, 10, rules) == ("not_assessable", ["translation_not_available"])
    assert K.jma_comparison(30.0, 30.0, 10, rules) == ("consistent", [])


def test_p3_05_a_joint_with_a_nan_angle_is_assembled_and_says_not_identified():
    rules = load_rules()
    primary = rules.param("primary_reference_method")
    j = EX.synthetic_ddwr_right()
    for s in j.closed_slices:
        s.pb_angles = {m: np.float32("nan") if m == primary else a for m, a in s.pb_angles.items()}
    j.disc_shift_mm, j.disc_moves = float("nan"), "no"     # a shift not made leaves its place to disc_moves
    j.clinical = A.ClinicalContext(interval_days=np.int64(10), max_assisted_opening_mm=np.float32("inf"),
                                   includes_vertical_overlap=True)
    out = A.assemble_joint(j, rules)                     # stopped with a ValueError in angle_to_clock
    closed = out["disc_closed"]
    assert closed["pb_criterion"] == "not_identified"
    assert closed["pb_angle_by_method"][primary] is None and closed["pb_clock_by_method"][primary] is None
    assert all(s["pb_criterion"] == "not_identified" and s["pb_angle_by_method"][primary] is None
               for s in closed["per_slice"])
    assert "primary_method_not_computable" in closed["reasons"]
    json.dumps(out, allow_nan=False)                     # nothing that is not a number reaches the findings
    # the joint is the same as one whose angle was never computed
    k = EX.synthetic_ddwr_right()
    for s in k.closed_slices:
        s.pb_angles = {m: None if m == primary else a for m, a in s.pb_angles.items()}
    k.disc_shift_mm, k.disc_moves = None, "no"
    k.clinical = A.ClinicalContext(interval_days=10, includes_vertical_overlap=True)
    assert json.dumps(out, sort_keys=True) == json.dumps(A.assemble_joint(k, rules), sort_keys=True)


def test_p3_05_whole_numbers_stay_whole_in_the_findings():
    assert [K.finite_value(v) for v in (np.int64(7), 7, 7.5, np.float32(0.5), np.nan, True)] == \
        [7, 7, 7.5, 0.5, None, None]
    assert type(K.finite_value(np.int64(7))) is int and type(K.finite_value(np.float32(0.5))) is float


# ------------------------------------------------------------------ P3-04: a damaged file of an imported dataset
def _imported_nifti(tmp_path):
    from test_datasets import _nifti_cohort, _prov
    from test_datasets_provenance import _nifti_manifest
    from tmjmri.datasets.importer import import_dataset

    src = tmp_path / "src"
    _nifti_cohort(src)
    return import_dataset(_nifti_manifest(tmp_path, "damaged"), src, tmp_path / "out", **_prov(tmp_path, src))


def test_p3_04_a_damaged_gzip_is_a_changed_file_named_without_a_traceback(tmp_path, capsys):
    from tmjmri.cli import main
    from tmjmri.datasets import cloud as CL

    res = _imported_nifti(tmp_path)
    folder = res.out_dir
    items = sorted(p for p in (folder / "images").rglob("*.nii.gz"))
    first, second = items[0], items[1]
    data = bytearray(first.read_bytes())
    data[len(data) // 2] ^= 0xFF                        # one flipped byte: the gzip stream is broken
    first.write_bytes(bytes(data))
    second.write_bytes(second.read_bytes()[:-9])        # cut short: the stream ends early
    named = sorted(p.relative_to(folder).as_posix() for p in (first, second))
    capsys.readouterr()
    assert main(["dataset", "verify", str(folder)]) == 1
    err = capsys.readouterr().err
    assert "2 file(s) changed since the import" in err and all(n in err for n in named)
    assert "Traceback" not in err
    cloud = CL.init_cloud_folder(tmp_path / "cloud")
    assert main(["dataset", "export", str(folder), "--to", str(cloud)]) == 5
    err = capsys.readouterr().err
    assert "does not verify" in err and all(n in err for n in named) and "Traceback" not in err
    assert not (cloud / res.card["dataset"]["id"]).exists()


def test_p3_04_more_than_five_changed_files_are_counted_and_five_named(tmp_path):
    from tmjmri.datasets.integrity import DatasetIntegrityError, verify_dataset

    res = _imported_nifti(tmp_path)
    items = sorted(p for p in res.out_dir.rglob("*.nii.gz"))
    assert len(items) > 5
    for p in items:
        p.write_bytes(b"not a gzip stream")
    with pytest.raises(DatasetIntegrityError) as exc:
        verify_dataset(res.out_dir)
    assert f"{len(items)} file(s) changed" in str(exc.value) and f"and {len(items) - 5} more" in str(exc.value)


def test_p3_04_a_png_that_cannot_be_decoded_has_no_content_hash(tmp_path):
    from PIL import Image

    from tmjmri.datasets.integrity import _content_digest

    png = tmp_path / "a.png"
    Image.new("L", (8, 8), 7).save(png)
    assert _content_digest(png) is not None
    png.write_bytes(png.read_bytes()[:30])
    assert _content_digest(png) is None
    assert _content_digest(tmp_path / "missing.nii.gz") is None


# ------------------------------------------------------------------ P3-07, review C-23: the comment screen
SCREEN_CATCHES = [
    "synthetic: картка 12345", "synthetic: мед. картка № 20901", "synthetic: медкартка 209", "synthetic: card no. 209",
    "synthetic: chart #4402", "synthetic: 12 березня 2091", "synthetic: 1 травня", "synthetic: 3-го липня",
    "synthetic: March 12, 2091", "synthetic: the 12th of March", "synthetic: березня 2091", "synthetic: БЕРЕЗНЯ 12",
    "synthetic: 12 . 03 . 2091", "synthetic: 12 / 03 / 2091", "synthetic: 12 03 2091", "synthetic: 2091 - 03 - 12",
    "synthetic: 12–03–2091", "synthetic: １２.０３.２０９１", "synthetic: ID １２３４５６", "synthetic: ｃａｒｄ １２３４５",
    "synthetic: 2091 р.н.", "synthetic: 2091 р. н.", "synthetic: р.н. 2091", "synthetic: born in 2090",
    "synthetic: рік народження 2090", "synthetic: народилася 2090", "synthetic: родился 2090", "synthetic: 2090 г.р.", "synthetic: DOB: 2090",
]
SCREEN_PASSES = [
    "synthetic: кут 35,5° на зрізі 12, зрізи 4–6", "synthetic: 1.5 mm, PD-07, RR-02", "synthetic: 2.5-3.0 мм",
    "synthetic: index -20 %", "synthetic: кут 11.5 - 12.0 мм", "synthetic: posterior band at 11:30, 12:00 medially",
    "synthetic: may need a second look", "synthetic: marrow 12 mm, decreased 3 mm", "synthetic: 3 slices of 24",
    "synthetic: PD 2000/30", "synthetic: картина як у 2009 р.", "synthetic: as Ahmad 2009 describes",
    "synthetic: id the slice first", "synthetic: зріз 12 з 24, серія 3", "synthetic: septum 120 mm away",
    "synthetic: interne 2090", "synthetic: ширина 2 мм, 3 мм",
]


@pytest.mark.parametrize("text", SCREEN_CATCHES)
def test_p3_07_the_screen_catches_more_identifiers(text):
    from tmjmri.report.review_page import looks_like_patient_data

    assert looks_like_patient_data(text)


@pytest.mark.parametrize("text", SCREEN_PASSES)
def test_p3_07_clinical_comments_still_pass(text):
    from tmjmri.report.review_page import looks_like_patient_data

    assert not looks_like_patient_data(text)


def test_p3_07_the_page_reads_a_comment_as_python_does():
    """The page script reads the comment in NFKC form and lower case with the same patterns: run
    the same code in a JavaScript engine (node here; the browser test covers Chromium)."""
    import shutil
    import subprocess

    from tmjmri.report.review_page import PHI_PATTERNS, looks_like_patient_data

    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    texts = SCREEN_CATCHES + SCREEN_PASSES
    script = ("const P = JSON.parse(process.argv[1]).map(p => new RegExp(p));"
              "const T = JSON.parse(process.argv[2]);"
              "console.log(JSON.stringify(T.map(s => { const t = s.normalize('NFKC').toLowerCase();"
              " return P.some(re => re.test(t)); })));")
    out = subprocess.run([node, "-e", script, json.dumps([p.pattern for p in PHI_PATTERNS]), json.dumps(texts)],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [looks_like_patient_data(t) for t in texts]
    from tmjmri.report import review_page

    assert 'var t = s.normalize("NFKC").toLowerCase();' in review_page._JS      # the page's own phi()


# ------------------------------------------------------------------ P3-02: one lock, dcm2niix pinned
def _requirements(path):
    import re

    pins, current = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Za-z0-9_.-]+)==([^ ;\\]+)", line)
        if m:
            current = (m.group(1).lower(), m.group(2))
            assert current not in pins, current
            pins[current] = set()
        elif current and line.strip().startswith("--hash="):
            pins[current].add(line.strip().split("=", 1)[1].rstrip(" \\"))
    return pins


def _lock_closure(lock, root, extras):
    from collections import defaultdict

    by_name = defaultdict(list)
    for p in lock["package"]:
        by_name[p["name"]].append(p)
    top = by_name[root][0]
    stack = list(top.get("dependencies", [])) + [d for e in extras for d in top["optional-dependencies"].get(e, [])]
    seen = {}
    while stack:
        dep = stack.pop()
        for p in by_name[dep["name"]]:
            if "version" in dep and p["version"] != dep["version"]:
                continue
            key = (p["name"], p["version"])
            if key not in seen:
                seen[key] = p
                stack.extend(p.get("dependencies", []))
            for e in dep.get("extra", []):
                stack.extend(p.get("optional-dependencies", {}).get(e, []))
    return seen


def test_p3_02_the_module_lock_is_the_workspace_lock_exported():
    """requirements-lock.txt is exported from uv.lock: the same packages, versions and hashes, so the
    two cannot drift (numpy 2.4.6 for Python 3.11 in both; 2.5.4 from 3.12)."""
    import tomllib
    from pathlib import Path

    pkg = Path(__file__).resolve().parents[1]
    lock_path = pkg.parents[1] / "uv.lock"
    if not lock_path.is_file():
        pytest.skip("not in the monorepo")
    lock = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    req = pkg / "requirements-lock.txt"
    assert "uv export --frozen --package dental-tmj-mri --extra dev --extra data --extra localize" in \
        req.read_text(encoding="utf-8").splitlines()[1]
    pins = _requirements(req)
    closure = {k: p for k, p in _lock_closure(lock, "dental-tmj-mri", ("dev", "data", "localize")).items()
               if "registry" in p["source"]}
    assert set(pins) == set(closure)
    for key, hashes in pins.items():
        p = closure[key]
        assert hashes == {w["hash"] for w in p.get("wheels", [])} | ({p["sdist"]["hash"]} if "sdist" in p else set()), key
    assert ("numpy", "2.4.6") in pins and ("dcm2niix", "1.0.20261029") in pins


def test_p3_02_dcm2niix_is_pinned_and_the_pinned_one_is_run(tmp_path, monkeypatch):
    import os
    import stat
    import tomllib
    from pathlib import Path

    from tmjmri.datasets import provenance as PV
    from tmjmri.ingest import convert as CV

    project = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
    extras = project["project"]["optional-dependencies"]
    assert "dcm2niix==1.0.20261029" in extras["data"] and "dcm2niix==1.0.20261029" in extras["dev"]
    scripts, elsewhere = tmp_path / "env-bin", tmp_path / "path-bin"
    for d, line in ((scripts, "pinned v1.0.20261029"), (elsewhere, "other v1.0.20200101")):
        d.mkdir()
        exe = d / "dcm2niix"
        exe.write_text(f"#!/bin/sh\necho 'dcm2niiX version {line}'\n", encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(elsewhere) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setattr(CV.sysconfig, "get_path", lambda name: str(scripts))
    assert CV.dcm2niix_path() == str(scripts / "dcm2niix")
    assert PV.environment(dcm2niix=True, ocr=False)["dcm2niix"] == "dcm2niiX version pinned v1.0.20261029"
    (scripts / "dcm2niix").unlink()                  # not installed with the package: the one on PATH
    assert CV.dcm2niix_path() == str(elsewhere / "dcm2niix")
    assert PV.environment(dcm2niix=True, ocr=False)["dcm2niix"] == "dcm2niiX version other v1.0.20200101"


# ------------------------------------------------------------------ review A-11: SpacingBetweenSlices
def test_review_a11_every_file_tag_counts_and_a_negative_or_zero_one_is_a_mismatch(tmp_path):
    """PS3.3 C.7.6.2 and C.7.6.16.2.1: SpacingBetweenSlices, "if present, shall not be negative" -
    the MR image IODs give its sign no meaning. A negative tag disabled the 5 % comparison, and only
    the first file's tag was read (independent review of 2026-11-18, A-11)."""
    from test_decisions_1108 import _one_file, _scale

    trusted = {"trusted": True, "reasons": []}
    mismatch = {"trusted": False, "reasons": ["slice_step_tag_mismatch"]}
    every = lambda v: lambda i, ds: setattr(ds, "SpacingBetweenSlices", v)  # noqa: E731
    assert _scale(tmp_path, "sbs_ok", every(3.0)) == trusted                      # the step is 3 mm
    assert _scale(tmp_path, "sbs_negative", every(-3.0)) == mismatch             # not a sign
    assert _scale(tmp_path, "sbs_zero", every(0.0)) == mismatch
    # one file whose tag disagrees with the step, the others without the tag or with the right one
    assert _scale(tmp_path, "sbs_one_off", _one_file(3, lambda ds: setattr(ds, "SpacingBetweenSlices", 6.0))) \
        == mismatch
    both = lambda i, ds: setattr(ds, "SpacingBetweenSlices", 6.0 if i == 4 else 3.0)  # noqa: E731
    assert _scale(tmp_path, "sbs_two_values", both) == mismatch
    assert _scale(tmp_path, "sbs_one_right", _one_file(3, lambda ds: setattr(ds, "SpacingBetweenSlices", 3.0))) \
        == trusted


# ------------------------------------------------------------------ section 10, item 15: what no break had touched
def test_a15_a_disputed_sequence_class_or_the_fat_image_of_a_dixon_series_is_not_used(tmp_path):
    """A series whose sequence class the tags and the description dispute, and the fat image of
    a Dixon series, are listed as present but never serve an output (gates.joint_availability)."""
    import copy

    from synthetic_dicom import SeriesSpec, StudySpec, write_study
    from tmjmri.ingest import gates as G
    from tmjmri.ingest.inventory import build_inventory

    write_study(StudySpec([SeriesSpec("PD_SAG_R_CLOSED", series_number=1)]), tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    (s,) = [x for x in doc["studies"][0]["series"] if not x["is_localizer"]]
    assert s["sequence"]["agreement"] != "conflict" and s["fat_suppression"]["dixon_component"] != "fat"
    usable = G.joint_availability("R", [s])
    assert usable["gates"]["disc_closed"]["status"] == "ok"
    assert usable["series"]["closed_sag_pd_t1"] == [s["series_ref"]]
    disputed, fat = copy.deepcopy(s), copy.deepcopy(s)
    disputed["sequence"]["agreement"] = "conflict"
    fat["fat_suppression"]["dixon_component"] = "fat"
    for bad in (disputed, fat):
        a = G.joint_availability("R", [bad])
        assert a["series"]["present"] == [bad["series_ref"]]
        assert a["series"]["closed_sag_pd_t1"] == [] and a["gates"]["disc_closed"]["status"] == "not_assessable"


def test_a15_without_an_acquisition_order_the_mouth_state_stays_unknown(tmp_path):
    """The order fallback of the mouth state needs the order of every series of its group; a
    study whose files carry neither a time nor a series number keeps the state unknown."""
    import pydicom

    from synthetic_dicom import SeriesSpec, StudySpec, write_study
    from tmjmri.ingest.inventory import build_inventory

    write_study(StudySpec([SeriesSpec(None, series_number=1, acq_time=None),
                           SeriesSpec(None, series_number=2, acq_time=None)]), tmp_path / "in")
    for p in (tmp_path / "in").rglob("*.dcm"):
        ds = pydicom.dcmread(p)
        for kw in ("SeriesNumber", "AcquisitionTime", "ContentTime", "SeriesTime", "AcquisitionDateTime"):
            if kw in ds:
                delattr(ds, kw)
        ds.save_as(p)
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    series = [s for s in doc["studies"][0]["series"] if not s["is_localizer"]]
    assert len(series) == 2 and {s["side"]["value"] for s in series} == {"R"}
    assert all(s["acquisition_order"] is None for s in series)
    assert all(s["mouth"]["state"] == "unknown" and "mouth_state_unknown" in s["needs_confirmation"]
               for s in series)


@pytest.mark.parametrize("source, confirmed", [("description_tokens", True), ("acquisition_order", False),
                                               ("unknown", False)])
def test_a15_a_mouth_state_not_read_from_the_description_sends_the_reduction_to_review(source, confirmed):
    from dataclasses import replace

    joint = A.assemble_joint(replace(EX.synthetic_ddwr_right(), mouth_state_source=source), load_rules())
    named = "mouth_state_not_confirmed" in joint["disc_open"]["reasons"]
    assert named is not confirmed and ("mouth_state_not_confirmed" in joint["review_reasons"]) is not confirmed


def _left(**changes):
    """The left example joint (marked effusion on T2, marrow edema read on a fat-suppressed
    fluid-sensitive sequence, sclerosis absent) with some fields changed."""
    from dataclasses import replace

    return A.assemble_joint(replace(EX.synthetic_ddwor_left(), **changes), load_rules())


def _routing(joint):
    [t] = joint["routing_trace"]
    return t["inputs"], joint["radiologist_reading_recommended"]


def test_a15_the_marrow_is_read_only_on_its_sequences():
    """Decision 2026-10-31, item 3: edema on T2 FS, STIR or PD FS (T2 without fat suppression
    with reduced confidence); sclerosis on PD or T1 without fat suppression plus T2."""
    no_edema_sequence = _left(marrow_edema_sequence="none", marrow_sclerosis_sequences_ok=True)
    assert no_edema_sequence["bone_marrow"]["category"] == "not_assessable"          # edema yes is not read
    no_sclerosis_sequences = _left(edema="no", sclerosis="yes", marrow_sclerosis_sequences_ok=False)
    assert no_sclerosis_sequences["bone_marrow"]["category"] == "not_assessable"     # sclerosis yes is not read
    reason = "edema_on_t2_without_fat_suppression_reduced_confidence"
    t2, fs = _left(marrow_edema_sequence="non_fs_t2"), _left(marrow_edema_sequence="fs_fluid")
    assert t2["bone_marrow"]["category"] == fs["bone_marrow"]["category"] == "edema"
    assert reason in t2["bone_marrow"]["reasons"] and reason not in fs["bone_marrow"]["reasons"]


def test_a15_the_routing_inputs_are_read_from_the_blocks():
    """Decision 2026-10-31, item 7, and assumption 7: what the routing table is given."""
    inputs, rec = _routing(_left())                       # marked on T2 + marrow edema (RR-02)
    assert inputs["large_effusion_with_marrow_change"] == "yes" and rec == "yes"
    frank = _left(effusion_sequence="non_reference", larheim_grade="unknown", rdc_grade="frank")
    assert frank["effusion"]["larheim"] == "not_assessable"
    inputs, rec = _routing(frank)                         # frank on STIR / PD FS counts as large
    assert inputs["large_effusion_with_marrow_change"] == "yes" and rec == "yes"
    inputs, _ = _routing(_left(effusion_sequence="non_reference", larheim_grade="unknown", rdc_grade="slight"))
    assert inputs["large_effusion_with_marrow_change"] == "no"
    inputs, _ = _routing(_left(effusion_assessed=False))  # effusion not read, marrow changed: never "no"
    assert inputs["large_effusion_with_marrow_change"] == "unknown"
    inputs, rec = _routing(_left(effusion_assessed=False, sclerosis="yes"))   # edema + sclerosis (RR-03)
    assert inputs["edema_and_sclerosis"] == "yes" and rec == "yes"
    loose = [{"type": "loose_body", "location": "condyle", "size_mm": None, "visible_in_two_orientations": True,
              "merged_with_erosion": False, "evidence_ref": None}]
    inputs, rec = _routing(_left(effusion_assessed=False, marrow_assessed=False, osseous_assessed=True,
                                 osseous_findings=loose))                       # a loose body (RR-01)
    assert inputs["loose_body"] == "yes" and rec == "yes"
