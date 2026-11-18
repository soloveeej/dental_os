"""Dry run of the whole RunPod pipeline on synthetic ToothFairy3-like phantoms (CPU, ~5-8 min):
import (77 classes, pulp) -> nnU-Net planning (ResEnc) -> our trainer without left-right mirroring
-> validation -> metrics -> exported model -> prediction with that model, in slabs.

    pytest -m slow tests/test_nnunet_smoke.py
"""

import json
import os
import subprocess
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.slow
def test_runpod_pipeline_smoke(tmp_path):
    env = dict(os.environ, SMOKE="1", WORKSPACE=str(tmp_path))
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
    assert list(tmp_path.glob("SHA256SUMS_ct_tf3_personal_*.txt"))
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
        out = run_segmentation(vol, m, tmp_path / "pred", case_id="phantom-smoke_cbct", log=logs.append)
    finally:
        os.environ.pop("DENTALCT_MAX_LOGITS_GB", None)
    assert Path(out["labels"]).exists() and any("slabs" in str(x) for x in logs)
    assert "136 pulp_36" in (tmp_path / "pred" / "dentalct_colors.ctbl").read_text()
