"""The pod script's gates and records (dental-ct audit of 17.11.2026, P1-09, P2-07, P2-08, P3-06), without a pod:
`runpod_ct.sh check` decides whether a run may start - product weights only with the test list (S-INT) and, for
ToothFairy3, the filled record of the owners' written permission; the sealed list's hash is checked; the step that
writes the model's metadata is run on its own with sample files."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1]
SCRIPT = PKG / "scripts" / "runpod_ct.sh"

pytestmark = pytest.mark.skipif(not shutil.which("bash") or not shutil.which("sha256sum"), reason="needs bash")


def _copy_pkg(tmp_path, filled: bool) -> Path:
    """The script, its record checker and docs/licences.md - with the ToothFairy3 record filled or not."""
    root = tmp_path / "pkg"
    (root / "scripts").mkdir(parents=True)
    (root / "docs").mkdir()
    for name in ("runpod_ct.sh", "licence_record.py"):
        shutil.copy2(PKG / "scripts" / name, root / "scripts" / name)
    text = (PKG / "docs" / "licences.md").read_text(encoding="utf-8")
    if filled:
        text = re.sub(r"(\| (?:Дата листа|Від кого[^|]*|Що дозволено[^|]*|Кого покриває[^|]*|Де зберігається оригінал) \| )"
                      r"не записано", r"\1synthetic value", text)
    (root / "docs" / "licences.md").write_text(text, encoding="utf-8")
    return root / "scripts" / "runpod_ct.sh"


def _check(script, tmp_path, **env):
    e = dict(os.environ, WORKSPACE=str(tmp_path / "ws"), PYTHON=sys.executable, **env)
    e.pop("SMOKE", None)
    (tmp_path / "ws").mkdir(exist_ok=True)
    r = subprocess.run(["bash", str(script), "check"], env=e, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout + r.stderr


def test_product_weights_need_the_test_list_and_the_permission_record(tmp_path):
    tl = tmp_path / "s_int.txt"
    tl.write_text("P001\nP002\n", encoding="utf-8")
    sha = hashlib.sha256(tl.read_bytes()).hexdigest()
    unfilled, filled = _copy_pkg(tmp_path / "a", False), _copy_pkg(tmp_path / "b", True)
    rc, out = _check(unfilled, tmp_path)                                # the default: research weights
    assert rc == 0 and "personal" in out
    rc, out = _check(unfilled, tmp_path, PURPOSE="product")
    assert rc == 2 and "TEST_LIST" in out
    rc, out = _check(unfilled, tmp_path, PURPOSE="product", TEST_LIST=str(tl))
    assert rc == 2 and "docs/licences.md" in out and "не заповнено" in out
    rc, out = _check(filled, tmp_path, PURPOSE="product", TEST_LIST=str(tl))
    assert rc == 0 and f"sha256 {sha}" in out and "product" in out
    rc, out = _check(filled, tmp_path, PURPOSE="product", TEST_LIST=str(tl), TEST_LIST_SHA256="0" * 64)
    assert rc == 2 and "не той список" in out
    rc, out = _check(filled, tmp_path, PURPOSE="product", TEST_LIST=str(tl), TEST_LIST_SHA256=sha)
    assert rc == 0
    # ToothFairy2's licence allows a commercial model: no record needed, the test list still is
    rc, out = _check(unfilled, tmp_path, PURPOSE="product", DATASET="toothfairy2", TEST_LIST=str(tl))
    assert rc == 0
    rc, out = _check(unfilled, tmp_path, PURPOSE="product", DATASET="toothfairy2")
    assert rc == 2
    rc, out = _check(unfilled, tmp_path, PURPOSE="sale")
    assert rc == 2
    rc, out = _check(unfilled, tmp_path, TEST_LIST=str(tmp_path / "none.txt"))
    assert rc == 2


def test_the_permission_record_reader():
    sys.path.insert(0, str(PKG / "scripts"))
    try:
        import licence_record as LR
    finally:
        sys.path.pop(0)
    text = (PKG / "docs" / "licences.md").read_text(encoding="utf-8")
    found, missing = LR.record(text, "toothfairy3")
    assert len(found) == 5 and missing == list(LR.FIELDS)          # the table is there, nothing recorded yet
    assert LR.record("no heading here", "toothfairy3")[1] == list(LR.FIELDS)
    filled = text.replace("| Дата листа | не записано |", "| Дата листа | 2090-01-01 |")
    assert "Дата листа" not in LR.record(filled, "toothfairy3")[1]
    dash = text.replace("| Дата листа | не записано |", "| Дата листа | — |")
    assert "Дата листа" in LR.record(dash, "toothfairy3")[1]


def _step8_snippet() -> str:
    s = SCRIPT.read_text(encoding="utf-8")
    m = re.search(r'step 8 .*?<<\'EOF\'\n(.*?)\nEOF\n', s, flags=re.S)
    assert m, "the metadata step of runpod_ct.sh"
    return m.group(1)


@pytest.mark.parametrize("source,purpose", [("toothfairy3", "personal"), ("toothfairy3", "product"),
                                            ("toothfairy2", "product")])
def test_the_model_metadata_carries_its_data_and_an_honest_licence_note(tmp_path, source, purpose):
    """P2-08: hashes of the manifest, the splits and the test list and the counts; P2-07: personal weights say they
    are not for the product, and no note claims what is not recorded."""
    metrics = tmp_path / "metrics.json"
    metrics.write_text(json.dumps({"summary": {"dice_mean": 0.5, "classes": {}}}), encoding="utf-8")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text("case_id,ok\nP001,True\n", encoding="utf-8")
    splits = tmp_path / "splits.json"
    splits.write_text(json.dumps({"train": ["P001", "P002"], "val": ["P003"], "test": ["P004"],
                                  "excluded_duplicates_of_test": ["P005"], "duplicate_groups": [["P004", "P005"]],
                                  "test_list_sha256": "ab" * 32}), encoding="utf-8")
    out = tmp_path / "model_meta.json"
    subprocess.run([sys.executable, "-", str(metrics), str(out), "v2-tf3", source, "plans", purpose, str(manifest),
                    str(splits)], input=_step8_snippet(), text=True, check=True, timeout=60)
    meta = json.loads(out.read_text(encoding="utf-8"))
    d = meta["data"]
    assert d["manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert d["splits_sha256"] == hashlib.sha256(splits.read_bytes()).hexdigest()
    assert d["test_list_sha256"] == "ab" * 32 and (d["n_train"], d["n_val"], d["n_test"]) == (2, 1, 1)
    assert d["n_excluded_duplicates_of_test"] == 1 and d["duplicate_groups"] == 1
    assert meta["purpose"] == purpose and meta["validation"] == {"dice_mean": 0.5}
    note = meta["licence_note"]
    assert "kept with the clinic's contracts" not in note
    if source == "toothfairy3" and purpose == "personal":
        assert "not for the product" in note and "non-commercial" in note
    if source == "toothfairy3" and purpose == "product":
        assert "written permission recorded in docs/licences.md" in note


def test_the_script_finds_nnunet_in_its_python_s_environment_and_keeps_the_self_test_counts():
    s = SCRIPT.read_text(encoding="utf-8")
    assert 'export PATH="$PY_BIN:$PATH"' in s                            # P3-06
    assert '>"$RUN/selftest.txt"' in s and "[selftest]" in s and "selftest.txt metrics" in s
    assert '${TEST_LIST:+--test-list "$TEST_LIST"}' in s                  # P1-09: S-INT out of training
    assert 'sha256sum "$(basename "$res")" "$(basename "$model_zip")"' in s
    assert 'PURPOSE="${PURPOSE:-personal}"' in s and "PURPOSE=product\n" not in s
