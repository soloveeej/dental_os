"""Strict validation of the input tables and the run configuration (photoanalysis.evaluation.io)."""
import math
import sys
from pathlib import Path

import pytest

try:
    import photoanalysis  # noqa: F401
except ModuleNotFoundError:  # source checkout without installation
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from photoanalysis.evaluation import io as E

CLS_HEADER = "patient_id,image_id,task,y_true,y_pred,p_pred,split,mirrored,has_stl"


def _write(tmp_path: Path, name: str, text: str) -> Path:
    p = tmp_path / f"{name}.csv"
    p.write_text(text, encoding="utf-8")
    return p


def test_valid_classification_table(tmp_path):
    p = _write(tmp_path, "classification", "﻿" + CLS_HEADER + "\n"  # a UTF-8 BOM is tolerated
               "P1,img1,view,eo_frontal_rest,eo_frontal_rest,0.97,test,,\n"
               "P1,img1,parity,direct,undetermined,,test,0,1\n"
               "P1,img1,parity,mirrored,mirrored,,test,1,1\n"
               "P1,img2,view,io_buccal,unknown,,test,,\n"
               "P1,img2,qc_issue:BLUR,1,0,,test,,\n"
               "P1,img2,category:smile.arc,flat,flat,,test,,\n")
    t = E.load_table("classification", p)
    assert len(t) == 6
    assert t["y_pred"][3] == "undetermined"  # schema ViewType 'unknown' is an abstention
    assert math.isnan(t["p_pred"][1]) and t["mirrored"][2] == 1.0
    assert t.sha256 and t.path == p


def test_missing_required_and_unknown_columns(tmp_path):
    p = _write(tmp_path, "classification", "patient_id,image_id,task,y_true,split,camera,extra\nP1,i,view,io_buccal,test,x,y\n")
    with pytest.raises(E.TableValidationError) as exc:
        E.load_table("classification", p)
    text = str(exc.value)
    assert "missing required column(s): y_pred" in text
    assert "unknown column(s): camera, extra" in text


def test_declared_subgroup_columns_are_allowed(tmp_path):
    p = _write(tmp_path, "classification", CLS_HEADER + ",camera\nP1,i,rotation,90,90,,test,,,phone\n")
    t = E.load_table("classification", p, subgroup_columns=["camera"])
    assert t["camera"].tolist() == ["phone"] and t.subgroup_columns == ("camera",)
    with pytest.raises(E.ConfigError):
        E.load_table("classification", p, subgroup_columns=["split"])  # collides with a specified column


def test_cell_errors_report_line_and_column(tmp_path):
    p = _write(tmp_path, "classification", CLS_HEADER + "\n"
               "P1,i1,rotation,45,90,,test,,\n"          # line 2: invalid label
               "P1,i2,view,eo_frontal_rest,eo_frontal_rest,1.5,test,,\n"  # line 3: p_pred > 1
               "P1,i3,parity,direct,direct,,test,,\n"     # line 4: parity without mirrored/has_stl
               "P1,i4,view,eo_frontal_rest,eo_frontal_rest,,train,,\n"    # line 5: unknown split
               "P1,i5,shape,a,a,,test,,\n")               # line 6: unknown task
    with pytest.raises(E.TableValidationError) as exc:
        E.load_table("classification", p)
    errors = exc.value.errors
    joined = "\n".join(errors)
    assert f"{p}:2: column 'y_true'" in joined
    assert f"{p}:3: column 'p_pred': must be <= 1" in joined
    assert f"{p}:4: column 'mirrored': required for parity rows" in joined
    assert f"{p}:5: column 'split'" in joined
    assert f"{p}:6: column 'task': unknown task" in joined


def test_duplicate_rows_and_wrong_field_count(tmp_path):
    p = _write(tmp_path, "classification", CLS_HEADER + "\n"
               "P1,i1,rotation,90,90,,test,,\n"
               "P1,i1,rotation,90,0,,test,,\n"
               "P1,i2,rotation,90\n")
    with pytest.raises(E.TableValidationError) as exc:
        E.load_table("classification", p)
    joined = "\n".join(exc.value.errors)
    assert ":3: duplicate row" in joined and ":4: expected 9 fields, got 4" in joined


def test_landmarks_derived_set_and_prediction_consistency():
    base = dict(patient_id="P1", image_id="i", x_true=1, y_true=1, crop_scale=0.25, norm_px=600, split="test")
    t = E.table_from_records("landmarks", [
        dict(base, name="ie_11", x_pred=1, y_pred=2),
        dict(base, name="cp_11_21", x_pred=None, y_pred=None),
        dict(base, name="sn", x_pred=1, y_pred=1, landmark_set="profile"),
        dict(base, name="pu_r", x_pred=1, y_pred=1),
    ])
    assert t["landmark_set"].tolist() == ["dental", "contact", "profile", "face"]
    assert math.isnan(t["x_pred"][1])
    with pytest.raises(E.TableValidationError) as exc:
        E.table_from_records("landmarks", [
            dict(base, name="sn", x_pred=1, y_pred=1, rater_true="doctor_a"),
            dict(base, name="sn", x_pred=2, y_pred=1, rater_true="doctor_b"),
            dict(base, name="g", x_pred=1, y_pred=None),
        ])
    joined = "\n".join(exc.value.errors)
    assert "prediction differs" in joined and "both be given or both be empty" in joined


def test_continuous_and_categorical_checks():
    base = dict(patient_id="P1", case_id="c1", key="smile.gingival_display", unit="mm", split="test")
    with pytest.raises(E.TableValidationError) as exc:
        E.table_from_records("continuous", [
            dict(base, rater="model", value=1.0, ci_lo=2.0, ci_hi=1.0),
            dict(base, rater="model", value=1.0, pose_person="S1", yaw_deg=3),
        ])
    joined = "\n".join(exc.value.errors)
    assert "ci_lo (2.0) > ci_hi (1.0)" in joined and "must be given together" in joined
    # one key may come in mm (calibrated case) and as a ratio (uncalibrated case)
    mixed = E.table_from_records("continuous", [dict(base, rater="model", value=1.0),
                                                dict(base, case_id="c2", rater="model", value=0.1, unit="ratio")])
    assert mixed["unit"].tolist() == ["mm", "ratio"]
    levels = {"smile.lip_line": ["low", "average", "high"]}
    cat = dict(patient_id="P1", case_id="c1", key="smile.lip_line", split="test")
    with pytest.raises(E.TableValidationError, match="not an ordinal level"):
        E.table_from_records("categorical", [dict(cat, rater="model", value="gummy")], ordinal_levels=levels)
    t = E.table_from_records("categorical", [dict(cat, rater="model", value="undetermined")], ordinal_levels=levels)
    assert len(t) == 1


def test_fdi_and_numeric_kinds():
    base = dict(patient_id="P1", image_id="i", has_stl=1, split="test")
    t = E.table_from_records("fdi", [dict(base, segment_id="s1", fdi_true=11, fdi_pred="undetermined"),
                                     dict(base, segment_id="s2", fdi_true="21", fdi_pred=21)])
    assert t["fdi_true"].tolist() == ["11", "21"] and t["fdi_pred"].tolist() == ["undetermined", "21"]
    with pytest.raises(E.TableValidationError, match="not a valid FDI"):
        E.table_from_records("fdi", [dict(base, segment_id="s1", fdi_true=19, fdi_pred=11)])
    seg = dict(patient_id="P1", image_id="i", view_type="io_buccal", cls="tooth", split="test")
    with pytest.raises(E.TableValidationError, match="non-negative integer"):
        E.table_from_records("segmentation", [dict(seg, tp=1.5, fp=0, fn=0)])


def test_split_disjoint_across_tables():
    cls = E.table_from_records("classification", [
        dict(patient_id="P1", image_id="i", task="rotation", y_true="0", y_pred="0", split="test")])
    dec = E.table_from_records("decisions", [dict(patient_id="P1", key="smile.arc", confidence=0.9, correct=1,
                                                  split="val")])
    with pytest.raises(E.TableValidationError, match="more than one split"):
        E.check_split_disjoint({"classification": cls, "decisions": dec})


def test_load_tables_collects_errors_from_all_files(tmp_path):
    a = _write(tmp_path, "classification", "patient_id\nP1\n")
    b = _write(tmp_path, "latency", "scenario,seconds\nqc_image,-1\n")
    with pytest.raises(E.TableValidationError) as exc:
        E.load_tables({"classification": a, "latency": b})
    joined = "\n".join(exc.value.errors)
    assert "classification.csv: missing required column(s)" in joined and "latency.csv:2: column 'seconds'" in joined


def test_run_config(tmp_path):
    (tmp_path / "data").mkdir()
    cfg_path = tmp_path / "run.yaml"
    cfg_path.write_text(
        "stage: v1\nsplit: test\ntables:\n  classification: data/classification.csv\n"
        "subgroup_columns: [camera]\ninter_expert:\n  face_landmarks_mre_px: 3.2\n  categorical_kappa: compute\n"
        "ordinal_levels:\n  smile.lip_line: [low, average, high]\nn_boot: 100\nseed: 3\noutput_dir: out\n"
        "frozen_test:\n  manifest: m.json\n  data_root: /data/frozen\n", encoding="utf-8")
    cfg = E.load_run_config(cfg_path)
    assert cfg.stage == "v1" and cfg.n_boot == 100 and cfg.seed == 3
    assert cfg.tables["classification"] == tmp_path / "data" / "classification.csv"
    assert cfg.inter_expert == {"face_landmarks_mre_px": 3.2}
    assert cfg.frozen_data_root == Path("/data/frozen") and cfg.output_dir == tmp_path / "out"
    assert cfg.config_sha256 and not cfg.allow_unverified_test


def test_readme_documents_exactly_the_specified_columns():
    import re

    readme = (Path(__file__).resolve().parents[2] / "evaluation" / "README.md").read_text(encoding="utf-8")
    sections = re.split(r"^### ", readme, flags=re.M)
    documented = {}
    for sec in sections[1:]:
        title, _, body = sec.partition("\n")
        m = re.fullmatch(r"([a-z_]+)\.csv", title.strip())
        if not m:
            continue
        rows = re.findall(r"^\| `([a-z_]+)` \| [^|]+ \| ([^|]+) \|", body, flags=re.M)
        documented[m.group(1)] = [(name, req.strip().startswith("yes")) for name, req in rows]
    assert set(documented) == set(E.TABLE_SPECS)
    for name, spec in E.TABLE_SPECS.items():
        assert documented[name] == [(c.name, c.required) for c in spec.columns], name


@pytest.mark.parametrize("text,message", [
    ("stage: v3\n", "stage must be one of"),
    ("stage: mvp\ntables: {images: x.csv}\n", "unknown table"),
    ("stage: mvp\nfoo: 1\n", "unknown run-config key"),
    ("stage: mvp\nallow_unverified_test: true\n", "cannot be set in the run config"),
    ("stage: mvp\ninter_expert: {kappa: 0.7}\n", "unknown inter_expert"),
    ("stage: mvp\nordinal_levels: {smile.lip_line: [low]}\n", "at least two distinct levels"),
])
def test_run_config_errors(tmp_path, text, message):
    p = tmp_path / "run.yaml"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(E.ConfigError, match=message):
        E.load_run_config(p)
