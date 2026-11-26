"""Dry run of the whole RunPod pipeline on synthetic ToothFairy3-like phantoms (CPU; about 35 minutes, 30 of them the
self-test of step 2): import (77 classes, pulp) -> nnU-Net planning (ResEnc) -> our trainer without left-right
mirroring -> validation -> metrics -> exported model -> prediction with that model, in slabs.

    pytest -m slow tests/test_nnunet_smoke.py

The checks of its last step - the prediction's map, colour table and record against its block - also run on their own,
on a fake model's maps of a phantom (one numbered, one blocked): the dry run's noise map takes only one of their
branches (recheck 2 of stage 5 of the audit of 17.11.2026).
"""

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest
import SimpleITK as sitk

ROOT = Path(__file__).resolve().parents[1]
# the run's own settings stay out: this is the default personal dry run
RUN_SETTINGS = ("PURPOSE", "TEST_LIST", "TEST_LIST_SHA256", "DATASET", "DATASET_ID", "RUN_DIR", "DATA_DIR",
                "DENTALCT_INIT_CHECKPOINT", "SMOKE_INSTALL", "DITTO_", "DATA_URL", "nnUNet_")


def _phantom_volume(tmp_path, ph) -> Path:
    """The phantom's volume named and recorded as `dentalct phantom` writes it: since 06.11 a volume nobody confirmed
    gets a map without numbers, and a clinic-like name without its sidecar blocks the numbering (audit P2-11)."""
    from dentalct import provenance as PV
    from dentalct.ids import study_id_from_path
    from dentalct.io import read_image, write_image, write_json
    from dentalct.qa import orientation as OQ

    vol = tmp_path / "phantom-smoke_cbct.nii.gz"
    write_image(ph.raw(), vol)
    write_json(OQ.phantom_record_path(vol), OQ.phantom_record(study_id_from_path(vol).study_id,
                                                              PV.image_digest(read_image(vol)),
                                                              PV.image_digest(ph.labels)))
    return vol


def _predict(vol: Path, model, pred: Path, log) -> dict:
    """Prediction under the study as the CLI passes it (a validated ID): from a bare case name the library makes an
    "unvalidated" study, for which the phantom's record does not count (the fifth full run of the dry run, 25.11.2026)."""
    from dentalct.ids import study_id_from_path
    from dentalct.predict import run_segmentation

    sid = study_id_from_path(vol)
    return run_segmentation(vol, model, pred, case_id=sid.file_stem, study=sid, log=log)


def check_prediction(out: dict, pred: Path) -> None:
    """The prediction's map, colour table and record agree with its block, and the block has a cause the record gives:
    the dentition not cleared (rule 3.6) or the orientation unconfirmed - for a phantom with its record, by the
    anatomy of the map alone.  Blocked, neither the map nor the colour table holds a tooth number, and unconfirmed,
    neither holds a side; numbered, the map holds numbers and the colour table the model's pulp of 36."""
    from dentalct import labels as L
    from dentalct.io import read_image
    from dentalct.qa import dentition as DQ
    from dentalct.qa import orientation as OQ

    info, ctbl = out["info"], (pred / "dentalct_colors.ctbl").read_text(encoding="utf-8")
    table = sorted({int(line.split()[0]) for line in ctbl.splitlines() if line[:1].isdigit()})
    mask = [int(v) for v in np.unique(sitk.GetArrayFromImage(read_image(out["labels"])))]
    dent, ori = info["qa"]["dentition"], info["qa"]["orientation"]
    # the phantom's record was read (the study is the phantom's own) and vouches for its left and right
    assert "lr_phantom_without_record" not in ori["problems"], ori
    assert "(its record)" in str(ori["lr"]["trusted_because"]), ori
    assert out["unsided"] == OQ.unconfirmed(ori), ori
    assert out["blocked"] == (DQ.blocked(dent) or out["unsided"]), (dent, ori)
    assert info["mask_variant"] == ("unnumbered_unsided" if out["unsided"] else
                                    "unnumbered" if out["blocked"] else "fdi"), info["mask_variant"]
    if out["unsided"]:
        assert ori["problems"] and all(p.startswith("anatomy_") for p in ori["problems"]), ori
    if out["blocked"]:
        assert not L.numbered_values(table) and not L.numbered_values(mask), (table, mask)
        assert not out["unsided"] or not (L.sided_values(table) or L.sided_values(mask)), (table, mask)
    else:
        assert "136 pulp_36" in ctbl and L.numbered_values(mask), (table, mask)


@pytest.mark.slow
def test_runpod_pipeline_smoke(tmp_path):
    # without torch and nnU-Net in the Python that runs the tests, skip: the dry run installs nothing into a workstation
    # (review of stage 5 of the audit of 17.11.2026, F7; root CLAUDE.md: torch-only tests skip without torch)
    pytest.importorskip("torch")
    pytest.importorskip("nnunetv2")
    env = {k: v for k, v in os.environ.items() if not k.startswith(RUN_SETTINGS)}
    env.update(SMOKE="1", WORKSPACE=str(tmp_path), PYTHON=sys.executable)
    r = subprocess.run(["bash", str(ROOT / "scripts" / "runpod_ct.sh"), "_pipeline"], env=env,
                       capture_output=True, text=True, timeout=3600)
    log = r.stdout + r.stderr
    assert r.returncode == 0, log[-3000:]
    assert "left-right axis 2 excluded" in log
    results = list(tmp_path.glob("results_ct_tf3_*.zip"))
    models = list(tmp_path.glob("model_ct_tf3_*.zip"))
    assert results and models
    with zipfile.ZipFile(models[0]) as z:
        names = z.namelist()
        assert "model/weights_fold_0.pth" in names and "model/plans.json" in names
        meta = json.loads(z.read("model/model.json"))
        assert meta["trained_on"] == "toothfairy3" and meta["label_schema"] == "v2-tf3"
        assert "permission" in meta["licence_note"]
        # the default run gives research weights, and the model names its data (audit 17.11.2026, P2-07, P2-08)
        assert meta["purpose"] == "personal" and "not for the product" in meta["licence_note"]
        assert len(meta["data"]["manifest_sha256"]) == 64 and len(meta["data"]["splits_sha256"]) == 64
        assert meta["dry_run"] is True and len(meta["data"]["fingerprint_sha256"]) == 64
        assert sum(len(v) for v in meta["data"]["cases"].values()) == 4
    assert list(tmp_path.glob("SHA256SUMS_ct_tf3_personal_*.txt"))
    assert "нічого не записують" in log                       # a dry run is no model for the registry
    assert "[selftest]" in log and "passed" in log.split("[selftest]", 1)[1].splitlines()[0]
    # the exported model predicts on a phantom with our own loader (weights_only)
    from dentalct import labels as L
    from dentalct.nnunet.model import load_model
    from dentalct.synthetic import PhantomConfig, make_phantom

    vol = _phantom_volume(tmp_path, make_phantom(PhantomConfig(spacing=1.2, seed=5)))
    m = load_model(models[0], device="cpu")
    assert m.kind == "dentalct" and m.predictor.allowed_mirroring_axes == (0, 1)
    assert sum(1 for v in m.index_to_value if L.is_pulp(v)) == 32
    logs = []
    os.environ["DENTALCT_MAX_LOGITS_GB"] = "0.02"          # force prediction in slabs
    try:
        out = _predict(vol, m, tmp_path / "pred", log=logs.append)
    finally:
        os.environ.pop("DENTALCT_MAX_LOGITS_GB", None)
    assert Path(out["labels"]).exists() and any("slabs" in str(x) for x in logs)
    # a dry-run model's map is noise: the anatomy may leave the orientation unconfirmed and the dentition may be judged
    # not permanent (rule 3.6) - the full runs of 25.11.2026 met both - and the map is numbered only if neither does
    check_prediction(out, tmp_path / "pred")


def _fake_model(monkeypatch, ph, labels: sitk.Image):
    """A model with the classes of the v2-tf3 schema, as the dry run's model has (its index -> value table), whose
    segmentation is ``labels``."""
    from dentalct import labels as L
    from dentalct import predict
    from dentalct.io import image_info

    class FakeModel:
        kind = "dentalct"
        index_to_value = np.array((0,) + L.SCHEMA_V2_TF3.values, dtype=np.uint8)

    def fake_segment(img, model, roi=True, log=print, P=None):
        info = {"model": "model_ct.zip", "model_kind": "dentalct", "folds": ["0"], "model_sha256": "ab" * 32,
                "device": "cpu", "input": image_info(img), "warnings": [],
                "present": [int(v) for v in np.unique(sitk.GetArrayFromImage(labels)) if v]}
        return predict.SegResult(sitk.Image(ph.hu), labels, info)

    monkeypatch.setattr(predict, "segment", fake_segment)
    return FakeModel()


@pytest.mark.parametrize("upside_down", [False, True])
def test_the_dry_run_s_last_checks_on_a_numbered_and_a_blocked_map(tmp_path, monkeypatch, upside_down):
    """Recheck 2 of stage 5: both branches of the dry run's last checks, on a fake model's maps of a phantom with its
    pulp under its record - its own labels (numbered: the pulp of 36 reaches the colour table), and the same upside
    down (the anatomy contradicts the header: no numbers and no sides in the map or the colour table)."""
    from dentalct.synthetic import PhantomConfig, make_phantom

    ph = make_phantom(PhantomConfig(spacing=1.2, seed=5, pulp_labels=True))
    labels = sitk.Image(ph.labels)
    if upside_down:
        labels = sitk.GetImageFromArray(np.ascontiguousarray(sitk.GetArrayFromImage(ph.labels)[::-1]))
        labels.CopyInformation(ph.labels)
    vol = _phantom_volume(tmp_path, ph)
    out = _predict(vol, _fake_model(monkeypatch, ph, labels), tmp_path / "pred", log=lambda *a: None)
    assert out["blocked"] is upside_down and out["unsided"] is upside_down, out["info"]["qa"]
    check_prediction(out, tmp_path / "pred")
