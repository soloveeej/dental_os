"""Dry run of the whole RunPod pipeline on synthetic ToothFairy3-like phantoms (CPU, ~5-8 min):
import (77 classes, pulp) -> nnU-Net planning (ResEnc) -> our trainer without left-right mirroring
-> validation -> metrics -> exported model -> prediction with that model, in slabs.

    pytest -m slow tests/test_nnunet_smoke.py
"""

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# the run's own settings stay out: this is the default personal dry run
RUN_SETTINGS = ("PURPOSE", "TEST_LIST", "TEST_LIST_SHA256", "DATASET", "DATASET_ID", "RUN_DIR", "DATA_DIR",
                "DENTALCT_INIT_CHECKPOINT", "SMOKE_INSTALL", "DITTO_", "DATA_URL", "nnUNet_")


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
    from dentalct.nnunet.model import load_model
    from dentalct.predict import run_segmentation
    from dentalct.synthetic import PhantomConfig, make_phantom
    from dentalct.io import write_image

    ph = make_phantom(PhantomConfig(spacing=1.2, seed=5))
    # a phantom named and recorded as `dentalct phantom` writes it: since 06.11 a volume nobody confirmed gets a map
    # without numbers, and a clinic-like name without its sidecar blocks the numbering (audit 17.11.2026, P2-11)
    from dentalct import provenance as PV
    from dentalct.ids import study_id_from_path
    from dentalct.io import read_image, write_json
    from dentalct.qa import orientation as OQ

    vol = tmp_path / "phantom-smoke_cbct.nii.gz"
    write_image(ph.raw(), vol)
    write_json(OQ.phantom_record_path(vol), OQ.phantom_record(study_id_from_path(vol).study_id,
                                                              PV.image_digest(read_image(vol)),
                                                              PV.image_digest(ph.labels)))
    from dentalct import labels as L

    m = load_model(models[0], device="cpu")
    assert m.kind == "dentalct" and m.predictor.allowed_mirroring_axes == (0, 1)
    assert sum(1 for v in m.index_to_value if L.is_pulp(v)) == 32
    logs = []
    os.environ["DENTALCT_MAX_LOGITS_GB"] = "0.02"          # force prediction in slabs
    try:
        # the study as the CLI passes it (a validated ID): from a bare case name the library makes an "unvalidated"
        # study, for which the phantom's record does not count (the fifth full run of this test, 25.11.2026)
        sid = study_id_from_path(vol)
        out = run_segmentation(vol, m, tmp_path / "pred", case_id=sid.file_stem, study=sid, log=logs.append)
    finally:
        os.environ.pop("DENTALCT_MAX_LOGITS_GB", None)
    assert Path(out["labels"]).exists() and any("slabs" in str(x) for x in logs)
    ctbl = (tmp_path / "pred" / "dentalct_colors.ctbl").read_text()
    values = sorted({int(line.split()[0]) for line in ctbl.splitlines() if line[:1].isdigit()})
    # the phantom's record vouches for its left and right; a dry-run model's map is noise, so the anatomy may still
    # leave the orientation unconfirmed and the dentition may be judged not permanent (rule 3.6): then the map and the
    # colour table hold no tooth numbers, and no sides while the orientation is unconfirmed (the first full runs of
    # this test, 25.11.2026: mixed dentition - the table rightly had no pulps)
    ori = out["info"]["qa"]["orientation"]
    assert "lr_phantom_without_record" not in ori["problems"], ori
    assert "(its record)" in str(ori["lr"]["trusted_because"]), ori
    if out["blocked"]:
        assert not L.numbered_values(values), values
        assert not out["unsided"] or not L.sided_values(values), values
    else:
        assert "136 pulp_36" in ctbl
