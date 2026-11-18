"""The pod script's gates and records (dental-ct audit of 17.11.2026, P1-09, P2-07, P2-08, P3-06, and the review of
its stage 5), without a pod: `runpod_ct.sh check` decides whether a run may start - product weights only on ToothFairy3,
with a non-empty test list (S-INT), its seal and the filled record of the owners' written permission; `vars` shows the
dataset ID, folder and names a purpose gets; the parts of the pipeline that pass the test list on, refuse a run split
with another list, bind a training folder to its split, and write the checksums and the registry entry are run on their
own.  Every test starts from a clean environment (the pod's own settings must not leak into the self-test of step 2)
and from synthetic copies of docs/licences.md, never the real one."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1]
SCRIPT = PKG / "scripts" / "runpod_ct.sh"

pytestmark = pytest.mark.skipif(not shutil.which("bash") or not shutil.which("sha256sum"), reason="needs bash")

FIELDS = {"Дата листа": "2090-01-01", "Від кого (установа, роль)": "synthetic university, dataset owners",
          "Що дозволено": "synthetic: training a commercial model", "Кого покриває": "synthetic: every contributor",
          "Де зберігається оригінал": "synthetic archive"}


def _record(values: dict) -> str:
    rows = "".join(f"| {k} | {v} |\n" for k, v in values.items())
    head = "# Licences\n\n### Запис про письмовий дозвіл ToothFairy3\n\n| Поле | Значення |\n|---|---|\n"
    return f"{head}{rows}\n## Next\n"


def _pkg(tmp_path, record: dict | None = None) -> Path:
    """The script with its helpers and a synthetic docs/licences.md (the record filled when ``record`` says so)."""
    root = tmp_path / "pkg"
    (root / "scripts").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / "src" / "dentalct").mkdir(parents=True)
    for name in ("runpod_ct.sh", "licence_record.py", "pod_finish.py", "zipfiles.py"):
        shutil.copy2(PKG / "scripts" / name, root / "scripts" / name)
    shutil.copy2(PKG / "src" / "dentalct" / "licence_record.py", root / "src" / "dentalct" / "licence_record.py")
    rec = record if record is not None else {k: "не записано" for k in FIELDS}
    (root / "docs" / "licences.md").write_text(_record(rec), encoding="utf-8")
    return root / "scripts" / "runpod_ct.sh"


def _run(script, tmp_path, *args, **env):
    """The script in a clean environment: nothing of the caller's PURPOSE, TEST_LIST, DATASET ... gets in."""
    ws = tmp_path / "ws"
    ws.mkdir(exist_ok=True)
    e = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp_path), "WORKSPACE": str(ws),
         "PYTHON": sys.executable, **env}
    r = subprocess.run(["bash", str(script), *args], env=e, capture_output=True, text=True, timeout=120,
                       stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def _list(tmp_path, text="P001\nP002\n", name="s_int.txt"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p, hashlib.sha256(p.read_bytes()).hexdigest()


def test_product_weights_only_on_toothfairy3_with_a_sealed_list_and_the_record(tmp_path):
    unfilled, filled = _pkg(tmp_path / "a"), _pkg(tmp_path / "b", FIELDS)
    tl, sha = _list(tmp_path)
    rc, out = _run(unfilled, tmp_path, "check")                                   # the default: research weights
    assert rc == 0 and "personal" in out
    rc, out = _run(unfilled, tmp_path, "check", PURPOSE="product")
    assert rc == 2 and "TEST_LIST" in out
    rc, out = _run(filled, tmp_path, "check", PURPOSE="product", TEST_LIST=str(tl))        # the seal is required
    assert rc == 2 and "TEST_LIST_SHA256" in out
    rc, out = _run(unfilled, tmp_path, "check", PURPOSE="product", TEST_LIST=str(tl), TEST_LIST_SHA256=sha)
    assert rc == 2 and "docs/licences.md" in out and "не заповнено" in out
    rc, out = _run(filled, tmp_path, "check", PURPOSE="product", TEST_LIST=str(tl), TEST_LIST_SHA256=sha)
    assert rc == 0 and f"sha256 {sha}" in out and "product" in out and "2 ID" in out
    rc, out = _run(filled, tmp_path, "check", PURPOSE="product", TEST_LIST=str(tl), TEST_LIST_SHA256=sha.upper())
    assert rc == 0
    rc, out = _run(filled, tmp_path, "check", PURPOSE="product", TEST_LIST=str(tl), TEST_LIST_SHA256="0" * 64)
    assert rc == 2 and "не той список" in out
    for text in ("", " \n\n"):                                                   # an empty list seals nothing
        empty, esha = _list(tmp_path, text, "empty.txt")
        rc, out = _run(filled, tmp_path, "check", PURPOSE="product", TEST_LIST=str(empty), TEST_LIST_SHA256=esha)
        assert rc == 2 and "хоч один" in out
    rc, out = _run(filled, tmp_path, "check", PURPOSE="product", TEST_LIST=str(tl), TEST_LIST_SHA256=sha,
                   DENTALCT_INIT_CHECKPOINT=str(tl))
    assert rc == 2 and "з нуля" in out
    # ToothFairy2's volumes are ToothFairy3's sets P and F under other IDs: personal only (phase 4, section 3.2)
    rc, out = _run(filled, tmp_path, "check", PURPOSE="product", DATASET="toothfairy2", TEST_LIST=str(tl),
                   TEST_LIST_SHA256=sha)
    assert rc == 2 and "ToothFairy3" in out
    assert _run(filled, tmp_path, "check", DATASET="toothfairy2")[0] == 0
    rc, out = _run(filled, tmp_path, "check", SMOKE="1", PURPOSE="product", TEST_LIST=str(tl), TEST_LIST_SHA256=sha)
    assert rc == 2 and "SMOKE=1" in out
    assert _run(unfilled, tmp_path, "check", PURPOSE="sale")[0] == 2
    assert _run(unfilled, tmp_path, "check", TEST_LIST=str(tmp_path / "none.txt"))[0] == 2
    assert _run(unfilled, tmp_path, "check", TEST_LIST=str(tmp_path))[0] == 2            # a folder is no list


def test_the_purpose_decides_the_dataset_id_the_folder_and_the_names(tmp_path):
    """Personal and product weights never share a dataset ID, a run folder or a file name (review of stage 5, S11, S12;
    minor 7), and the Python's own folder comes first on PATH (P3-06)."""
    script = _pkg(tmp_path)
    rc, out = _run(script, tmp_path, "vars")
    assert rc == 0 and "DATASET_ID=602" in out and "TAG=ct_tf3_personal" in out
    assert out.split("RUN=", 1)[1].splitlines()[0].endswith("/ct-run-toothfairy3-personal")
    rc, out = _run(script, tmp_path, "vars", PURPOSE="product")
    assert rc == 0 and "DATASET_ID=502" in out and "TAG=ct_tf3\n" in out and "ct-run-toothfairy3-product" in out
    rc, out = _run(script, tmp_path, "vars", DATASET="toothfairy2")
    assert "DATASET_ID=601" in out and "TAG=ct_tf2_personal" in out
    rc, out = _run(script, tmp_path, "vars", DATASET_ID="502")                  # a product ID for personal weights
    assert rc == 2 and "DATASET_ID=502" in out
    rc, out = _run(script, tmp_path, "vars", PURPOSE="product", DATASET_ID="602")
    assert rc == 2
    # PYTHON in a folder that is on PATH only behind another: that folder goes first, the other stays after it
    env_bin, other = tmp_path / "env" / "bin", tmp_path / "other"
    env_bin.mkdir(parents=True)
    other.mkdir()
    (env_bin / "python3").symlink_to(sys.executable)
    rc, out = _run(script, tmp_path, "vars", PYTHON=str(env_bin / "python3"),
                   PATH=f"{other}:{env_bin}:{os.environ.get('PATH', '/usr/bin:/bin')}")
    assert rc == 0 and f"PATH_FIRST={env_bin}" in out and f"PY={env_bin}/python3" in out


def _fake_python(tmp_path) -> tuple[Path, Path]:
    """A 'python' that records its arguments and succeeds."""
    log = tmp_path / "py_args.txt"
    py = tmp_path / "fakebin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text(f'#!/bin/bash\nprintf "%s\\n" "$*" >> "{log}"\n', encoding="utf-8")
    py.chmod(0o755)
    return py, log


def test_the_import_of_step_4_takes_the_test_list(tmp_path):
    """P1-09 (review of stage 5, S5): the import of step 4 gets the run's list; without one it gets none."""
    script = _pkg(tmp_path)
    py, log = _fake_python(tmp_path)
    tl, _ = _list(tmp_path)
    rc, out = _run(script, tmp_path, "_import", PYTHON=str(py), TEST_LIST=str(tl))
    assert rc == 0, out
    args = log.read_text(encoding="utf-8").splitlines()[-1]
    assert args.startswith("-m dentalct.cli import-dataset ") and f"--test-list {tl}" in args
    assert "--purpose personal" in args and "--dataset-id 602" in args and "--fix-flips" in args
    log.unlink()
    rc, out = _run(script, tmp_path, "_import", PYTHON=str(py))
    assert rc == 0 and "--test-list" not in log.read_text(encoding="utf-8")


def test_a_run_keeps_the_list_it_was_split_with(tmp_path):
    """Review of stage 5, F3: a resumed run whose dataset was split with another list (or with none) stops."""
    script = _pkg(tmp_path)
    tl, sha = _list(tmp_path)
    other, osha = _list(tmp_path, "P003\n", "other.txt")
    ds = tmp_path / "Dataset602_DentalCTpersonalv2tf3"
    ds.mkdir()
    (ds / "splits.json").write_text(json.dumps({"train": [], "val": [], "test": ["P001", "P002"],
                                                "test_list_sha256": sha}), encoding="utf-8")
    assert _run(script, tmp_path, "_check_applied", str(ds), TEST_LIST=str(tl))[0] == 0
    rc, out = _run(script, tmp_path, "_check_applied", str(ds), TEST_LIST=str(other))
    assert rc == 2 and sha in out and osha in out
    rc, out = _run(script, tmp_path, "_check_applied", str(ds))
    assert rc == 2 and "none" in out
    (ds / "splits.json").write_text(json.dumps({"train": [], "val": [], "test": [], "test_list_sha256": None}),
                                    encoding="utf-8")
    assert _run(script, tmp_path, "_check_applied", str(ds))[0] == 0
    assert _run(script, tmp_path, "_check_applied", str(ds), TEST_LIST=str(tl))[0] == 2


def test_a_training_folder_is_never_continued_on_another_split(tmp_path):
    """Review of stage 5, F3: nnU-Net's --c would resume a checkpoint trained on the earlier split."""
    script = _pkg(tmp_path)
    ds, out_dir = tmp_path / "ds", tmp_path / "results" / "fold_0"
    ds.mkdir()
    (ds / "splits.json").write_text('{"train": ["P001"]}', encoding="utf-8")
    assert _run(script, tmp_path, "_check_split", str(ds), str(out_dir))[0] == 0     # the first session records it
    assert _run(script, tmp_path, "_check_split", str(ds), str(out_dir))[0] == 0     # the same split resumes
    (ds / "splits.json").write_text('{"train": ["P002"]}', encoding="utf-8")
    rc, out = _run(script, tmp_path, "_check_split", str(ds), str(out_dir))
    assert rc == 2 and "іншому поділі" in out
    old = tmp_path / "old" / "fold_0"
    old.mkdir(parents=True)
    (old / "checkpoint_latest.pth").write_bytes(b"x")                                  # trained before the record
    assert _run(script, tmp_path, "_check_split", str(ds), str(old))[0] == 2


@pytest.mark.parametrize("purpose,smoke", [("personal", ""), ("product", ""), ("personal", "1")])
def test_the_checksums_and_the_registry_entry(tmp_path, purpose, smoke):
    """P1-09, P2-08 (review of stage 5, F4, S7, S8): SHA256SUMS next to the archives verifies with sha256sum -c; the
    registry entry is YAML that parses, with the model archive's sha256 and size; a dry run registers nothing."""
    yaml = pytest.importorskip("yaml")
    script = _pkg(tmp_path, FIELDS)
    ws = tmp_path / "ws"
    tag = "ct_tf3" if purpose == "product" else "ct_tf3_personal"
    run = ws / f"ct-run-toothfairy3-{purpose}"
    run.mkdir(parents=True)
    model, res = ws / f"model_{tag}_20900101_0000.zip", ws / f"results_{tag}_20900101_0000.zip"
    model.write_bytes(b"synthetic model archive")
    res.write_bytes(b"synthetic results archive")
    note = "ToothFairy3 CC BY-NC-SA 4.0: synthetic note: with a colon"
    (run / "model_meta.json").write_text(json.dumps({"trained_on": "toothfairy3", "purpose": purpose,
                                                     "licence_note": note}), encoding="utf-8")
    env = {"PURPOSE": purpose} | ({"SMOKE": "1"} if smoke else {})
    rc, out = _run(script, tmp_path, "_finish", str(model), str(res), "20900101_0000", **env)
    assert rc == 0, out
    sums = ws / f"SHA256SUMS_{tag}_20900101_0000.txt"
    assert sums.exists()
    r = subprocess.run(["sha256sum", "-c", sums.name], cwd=ws, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.count(": OK") == 2, r.stdout + r.stderr
    if smoke:
        assert "нічого не записують" in out and "sha256:" not in out
        return
    block = out.split("4) Запис для models/registry.yaml", 1)[1].split("\n", 1)[1].split("\n5) ", 1)[0]
    entry = yaml.safe_load("\n".join(line[2:] for line in block.splitlines()))[0]
    assert entry["sha256"] == hashlib.sha256(model.read_bytes()).hexdigest() and entry["file"] == model.name
    assert entry["bytes"] == model.stat().st_size and entry["licence_note"] == note
    assert entry["id"] == f"dental-ct/{tag}_20900101_0000"
    assert entry["role"] == ("product model candidate" if purpose == "product" else
                             "research weights, not for the product")


def test_status_and_stop_find_the_run_started_last_and_a_second_run_waits(tmp_path):
    """Review of stage 5, F5: a product run started with PURPOSE=product is seen by a plain status and stop, and a run
    of another purpose does not start next to it on the same pod."""
    script = _pkg(tmp_path)
    ws = tmp_path / "ws"
    run = ws / "ct-run-toothfairy3-product"
    run.mkdir(parents=True)
    proc = subprocess.Popen(["sleep", "60"], start_new_session=True)
    try:
        (run / "run.pid").write_text(str(proc.pid), encoding="utf-8")
        (run / ".current_step").write_text("6", encoding="utf-8")
        (ws / "ct-run-active").write_text(f"{run}\nct_tf3\n", encoding="utf-8")
        rc, out = _run(script, tmp_path, "status")
        assert rc == 0 and "Працює" in out and "ct-run-toothfairy3-product" in out and "крок: 6" in out
        rc, out = _run(script, tmp_path, "start", PURPOSE="personal")
        assert rc == 2 and "уже йде інший запуск" in out
        rc, out = _run(script, tmp_path, "stop")
        assert rc == 0 and "Зупинено" in out
        proc.wait(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
    rc, out = _run(script, tmp_path, "status")
    assert "Не запущено" in out and "ct-run-toothfairy3-product" in out


def _reader():
    sys.path.insert(0, str(PKG / "src"))
    try:
        from dentalct import licence_record as LR
    finally:
        sys.path.pop(0)
    return LR


@pytest.mark.parametrize("value", ["", "  ", "не записано", "Не записано", "не записано.", "не записано (див. лист)",
                                   "—", "–", "−", "-", "--", "...", "…", "?", "??", "TBD", "tbd", "N/A", "TODO",
                                   "TODO:", "to do", "невідомо", "unknown", "pending", "0", "<дата>", "<хто>", "x",
                                   "так", "див. лист"])
def test_a_placeholder_never_fills_a_field(value):
    """Review of stage 5, F6: what people write instead of a value does not open product training."""
    LR = _reader()
    for field in LR.FIELDS:
        assert not LR.field_filled(field, value), (field, value)


def test_the_permission_record_reader():
    LR = _reader()
    assert LR.field_filled("Дата листа", "2090-01-01") and LR.field_filled("Дата листа", "01.01.2090")
    assert not LR.field_filled("Дата листа", "2090-13-01") and not LR.field_filled("Дата листа", "синтетичний лист")
    assert LR.field_filled("Від кого", "synthetic university, dataset owners")
    found, missing = LR.record(_record(FIELDS), "toothfairy3")
    assert len(found) == 5 and missing == []
    half = dict(FIELDS, **{"Кого покриває": "не записано"})
    assert LR.record(_record(half), "toothfairy3")[1] == ["Кого покриває"]
    short = {k: v for k, v in FIELDS.items() if not k.startswith("Де зберігається")}         # a missing row
    assert LR.record(_record(short), "toothfairy3")[1] == ["Де зберігається оригінал"]
    assert LR.record("no heading here", "toothfairy3")[1] == list(LR.FIELDS)
    # the real file has the table with every field (filled or not is the clinic's)
    found, _ = LR.record((PKG / "docs" / "licences.md").read_text(encoding="utf-8"), "toothfairy3")
    assert set(found) == set(LR.FIELDS)


def _finish_module():
    sys.path.insert(0, str(PKG / "scripts"))
    try:
        import pod_finish as PF
    finally:
        sys.path.pop(0)
    return PF


@pytest.mark.parametrize("source,purpose", [("toothfairy3", "personal"), ("toothfairy3", "product"),
                                            ("toothfairy2", "personal")])
def test_the_model_metadata_carries_its_data_and_an_honest_licence_note(tmp_path, source, purpose):
    """P2-08: the cases of every part with their voxel hashes, the sha256 of the manifest, of both splits, of the
    fingerprint and of the test list, the counts and the starting checkpoint; P2-07: personal weights say they are not
    for the product, and no note claims what is not recorded."""
    PF = _finish_module()
    metrics = tmp_path / "metrics.json"
    metrics.write_text(json.dumps({"summary": {"dice_mean": 0.5, "classes": {}}}), encoding="utf-8")
    ds, pre = tmp_path / "ds", tmp_path / "pre"
    ds.mkdir()
    pre.mkdir()
    (ds / "manifest.csv").write_text("case_id,ok,voxel_sha256\nP001,True,aa\nP002,True,bb\nP003,True,cc\n"
                                     "P004,True,dd\nP005,True,dd\n", encoding="utf-8")
    (ds / "splits.json").write_text(json.dumps({
        "train": ["P001", "P002"], "val": ["P003"], "test": ["P004"], "excluded_duplicates_of_test": ["P005"],
        "duplicate_groups": [["P004", "P005"]], "test_list_sha256": "ab" * 32}), encoding="utf-8")
    (pre / "splits_final.json").write_text("[]", encoding="utf-8")
    (pre / "dataset_fingerprint.json").write_text('{"spacings": []}', encoding="utf-8")
    ckpt = tmp_path / "start.pth"
    ckpt.write_bytes(b"synthetic checkpoint")
    meta = PF.model_meta(str(metrics), "v2-tf3", source, "plans", purpose, ds, pre, init_checkpoint=str(ckpt))
    d = meta["data"]
    assert d["manifest_sha256"] == hashlib.sha256((ds / "manifest.csv").read_bytes()).hexdigest()
    assert d["splits_sha256"] == hashlib.sha256((ds / "splits.json").read_bytes()).hexdigest()
    assert d["splits_final_sha256"] == hashlib.sha256(b"[]").hexdigest()
    assert d["fingerprint_sha256"] == hashlib.sha256(b'{"spacings": []}').hexdigest()
    assert d["test_list_sha256"] == "ab" * 32 and (d["n_train"], d["n_val"], d["n_test"]) == (2, 1, 1)
    assert d["n_excluded_duplicates_of_test"] == 1 and d["duplicate_groups"] == 1
    assert d["cases"]["train"] == [["P001", "aa"], ["P002", "bb"]] and d["cases"]["test"] == [["P004", "dd"]]
    assert d["cases"]["excluded_duplicates_of_test"] == [["P005", "dd"]]
    assert meta["init_checkpoint"] == {"file": "start.pth", "sha256": hashlib.sha256(ckpt.read_bytes()).hexdigest()}
    assert meta["purpose"] == purpose and meta["validation"] == {"dice_mean": 0.5} and meta["dry_run"] is False
    note = meta["licence_note"]
    assert "kept with the clinic's contracts" not in note
    if source == "toothfairy3" and purpose == "personal":
        assert "not for the product" in note and "non-commercial" in note
    if source == "toothfairy3" and purpose == "product":
        assert "written permission recorded in docs/licences.md" in note
    dry = PF.model_meta(str(metrics), "v2-tf3", source, "plans", purpose, ds, pre, dry_run=True)
    assert dry["dry_run"] is True and dry["licence_note"].startswith("Dry run on synthetic phantoms - not a model.")
    assert dry["init_checkpoint"] is None


def test_the_self_test_of_step_2_runs_without_the_run_s_settings():
    """Review of stage 5, F1: step 2 runs the package's tests without PURPOSE, TEST_LIST, DATASET ... of the run."""
    s = SCRIPT.read_text(encoding="utf-8")
    step2 = s[s.index('step 2 "Самоперевірка коду"'):s.index('step 3 "Дані"')]
    for v in ("PURPOSE", "TEST_LIST", "TEST_LIST_SHA256", "DATASET", "DATASET_ID", "SMOKE", "WORKSPACE",
              "DENTALCT_INIT_CHECKPOINT", "DENTALCT_LICENCES_MD"):
        assert f"-u {v} " in step2, v
    assert '>"$RUN/selftest.txt"' in step2 and "[selftest]" in step2
    assert "--verify_dataset_integrity --clean" in s                     # F2: a fresh fingerprint
