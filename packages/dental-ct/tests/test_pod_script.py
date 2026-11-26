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
import zipfile
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1]
SCRIPT = PKG / "scripts" / "runpod_ct.sh"

pytestmark = pytest.mark.skipif(not shutil.which("bash") or not shutil.which("sha256sum"),
                                reason="needs bash and sha256sum")
# `start` runs the pipeline with setsid and follows its log with GNU tail --pid: Linux, as on the pod (recheck 2 of
# stage 5: a Mac with Homebrew's coreutils has sha256sum, not these)
LINUX_START = pytest.mark.skipif(sys.platform != "linux" or not shutil.which("setsid"),
                                 reason="start needs Linux (setsid, GNU tail --pid), as on the pod")


def _has_locale(name: str) -> bool:
    """Whether the system has ``name`` (glibc lists C.UTF-8 as C.utf8); a missing one falls back to C silently."""
    r = subprocess.run(["locale", "-a"], capture_output=True, text=True) if shutil.which("locale") else None
    have = {x.lower().replace("-", "") for x in (r.stdout.split() if r and r.returncode == 0 else [])}
    return name.lower().replace("-", "") in have

YES_ROW = "Лист дозволяє навчати модель для комерційного продукту (так / ні)"
FIELDS = {"Дата листа": "2090-01-01", "Від кого (установа, роль)": "synthetic university, dataset owners",
          "Що дозволено": "synthetic: training a commercial model", YES_ROW: "так",
          "Кого покриває": "synthetic: every contributor", "Де зберігається оригінал": "synthetic archive"}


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
    for name in ("licence_record.py", "testlist.py"):
        shutil.copy2(PKG / "src" / "dentalct" / name, root / "src" / "dentalct" / name)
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
    # a relative PYTHON whose folder is missing is refused, never taken for /python (recheck of stage 5, R6)
    rc, out = _run(script, tmp_path, "vars", PYTHON="no/such/dir/python")
    assert rc == 2 and "no/such/dir" in out and "PY=" not in out
    # and a Python that is not there at all, by name, by path or as a folder (recheck 2 of stage 5): every command
    # stops on it at once - a product check no longer blames the test list for it
    tl, sha = _list(tmp_path)
    noexec = tmp_path / "not_executable_python"              # a file that cannot run (recheck 3 of stage 5, nit 3)
    noexec.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    noexec.chmod(0o644)
    for missing in ("python3.99", str(tmp_path / "no" / "python3"), str(tmp_path / "python3"), str(tmp_path),
                    str(noexec)):
        for cmd, env in (("vars", {}), ("check", {"PURPOSE": "product", "TEST_LIST": str(tl),
                                                  "TEST_LIST_SHA256": sha})):
            rc, out = _run(script, tmp_path, cmd, PYTHON=missing, **env)
            assert rc == 2 and "такого виконуваного файлу немає" in out and "TEST_LIST" not in out, (missing, out)
    # PYTHON in a folder that is on PATH only behind another: that folder goes first, the other stays after it
    env_bin, other = tmp_path / "env" / "bin", tmp_path / "other"
    env_bin.mkdir(parents=True)
    other.mkdir()
    (env_bin / "python3").symlink_to(sys.executable)
    rc, out = _run(script, tmp_path, "vars", PYTHON=str(env_bin / "python3"),
                   PATH=f"{other}:{env_bin}:{os.environ.get('PATH', '/usr/bin:/bin')}")
    assert rc == 0 and f"PATH_FIRST={env_bin}" in out and f"PY={env_bin}/python3" in out


def _fake_python(tmp_path) -> tuple[Path, Path]:
    """A 'python' that records its arguments (and whether DENTALCT_LICENCES_MD reached it) and succeeds."""
    log = tmp_path / "py_args.txt"
    py = tmp_path / "fakebin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text(f'#!/bin/bash\nprintf "%s | licences=%s\\n" "$*" "${{DENTALCT_LICENCES_MD:-unset}}" >> "{log}"\n',
                  encoding="utf-8")
    py.chmod(0o755)
    return py, log


def test_the_import_of_step_4_takes_the_test_list(tmp_path):
    """P1-09 (review of stage 5, S5): the import of step 4 gets the run's list; without one it gets none."""
    script = _pkg(tmp_path)
    py, log = _fake_python(tmp_path)
    tl, _ = _list(tmp_path)
    # the CLI's record is this checkout's, whatever DENTALCT_LICENCES_MD says (recheck of stage 5, R7)
    rc, out = _run(script, tmp_path, "_import", PYTHON=str(py), TEST_LIST=str(tl),
                   DENTALCT_LICENCES_MD=str(tmp_path / "elsewhere.md"))
    assert rc == 0, out
    args = log.read_text(encoding="utf-8").splitlines()[-1]
    assert args.startswith("-m dentalct.cli import-dataset ") and f"--test-list {tl}" in args
    assert "--purpose personal" in args and "--dataset-id 602" in args and "--fix-flips" in args
    assert args.endswith(" | licences=unset")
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
    proc = _looks_like_a_pipeline(tmp_path)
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


def _looks_like_a_pipeline(tmp_path) -> subprocess.Popen:
    """A process whose command line is a pipeline's (``bash .../runpod_ct.sh _pipeline``); it only sleeps."""
    fake = tmp_path / "elsewhere" / "scripts" / "runpod_ct.sh"
    fake.parent.mkdir(parents=True)
    fake.write_text("sleep 60\n", encoding="utf-8")
    return subprocess.Popen(["bash", str(fake), "_pipeline"], start_new_session=True)


def test_a_stale_run_pid_is_no_run(tmp_path):
    """Recheck of stage 5, R1: after a pod restart the PID in an old run.pid can be another process's (Jupyter, sshd):
    status does not call it a run, start is not blocked by it, and stop leaves that process alone."""
    script = _pkg(tmp_path)
    ws = tmp_path / "ws"
    run = ws / "ct-run-toothfairy3-product"
    run.mkdir(parents=True)
    other = subprocess.Popen(["sleep", "60"], start_new_session=True)
    try:
        (run / "run.pid").write_text(str(other.pid), encoding="utf-8")
        (run / ".current_step").write_text("6", encoding="utf-8")
        (ws / "ct-run-active").write_text(f"{run}\nct_tf3\n", encoding="utf-8")
        rc, out = _run(script, tmp_path, "status")
        assert "Не запущено" in out and "Працює" not in out
        rc, out = _run(script, tmp_path, "start", PURPOSE="product")       # refused for its own reason, not as a run
        assert rc == 2 and "уже йде інший запуск" not in out and "TEST_LIST" in out
        rc, out = _run(script, tmp_path, "stop")
        assert rc == 0 and "Нічого не запущено" in out
        assert other.poll() is None                                         # the other process lives
    finally:
        other.kill()
        other.wait(timeout=10)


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
        if field == LR.YES_FIELD and value == "так":         # the one value that fills the yes/no field
            assert LR.field_filled(field, value)
            continue
        assert not LR.field_filled(field, value), (field, value)


@pytest.mark.parametrize("value,fills", [("так", True), ("Так", True), ("ТАК.", True), ("yes", True), ("Yes", True),
                                         ("ні", False), ("Ні.", False), ("no", False), ("не дозволено", False),
                                         ("дозволено", False), ("так / ні", False), ("так, але лише для досліджень",
                                                                                       False),
                                         ("не записано", False), ("", False), ("<так>", False)])
def test_the_yes_no_field_opens_product_training_only_with_yes(tmp_path, value, fills):
    """Recheck of stage 5, R7: the record says what the letter allows - "ні" or a sentence in the yes/no field never
    opens product training, however filled the other fields are."""
    LR = _reader()
    assert LR.field_filled(LR.YES_FIELD, value) is fills
    tl, sha = _list(tmp_path)
    rc, out = _run(_pkg(tmp_path, dict(FIELDS, **{YES_ROW: value})), tmp_path, "check", PURPOSE="product",
                   TEST_LIST=str(tl), TEST_LIST_SHA256=sha)
    assert rc == (0 if fills else 2), out
    if not fills:
        assert "«так»" in out and LR.YES_FIELD in out


def test_the_permission_record_reader():
    LR = _reader()
    assert LR.field_filled("Дата листа", "2090-01-01") and LR.field_filled("Дата листа", "01.01.2090")
    assert not LR.field_filled("Дата листа", "2090-13-01") and not LR.field_filled("Дата листа", "синтетичний лист")
    assert LR.field_filled("Від кого", "synthetic university, dataset owners")
    found, missing = LR.record(_record(FIELDS), "toothfairy3")
    assert len(found) == 6 and missing == []
    assert LR.record(_record(dict(FIELDS, **{YES_ROW: "ні"})), "toothfairy3")[1] == [LR.YES_FIELD]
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
              "DENTALCT_INIT_CHECKPOINT", "DENTALCT_LICENCES_MD", "PYTEST_ADDOPTS"):
        assert f"-u {v} " in step2, v
    assert '>"$RUN/selftest.txt"' in step2 and "[selftest]" in step2
    # one -q: with the package's addopts a second one makes pytest print no summary line (the slow dry run)
    assert '-m pytest -q -o addopts= -m "not slow"' in step2
    assert '--basetemp="$st_tmp"' in step2 and 'st_tmp="$RUN/selftest-tmp"' in step2
    assert "--verify_dataset_integrity --clean" in s                     # F2: a fresh fingerprint


def test_a_self_test_without_a_summary_line_stops_the_run(tmp_path):
    """The slow dry run of 25.11.2026 (P2-11): pytest ran with -q twice (its own and the package's addopts), printed no
    summary line, and the empty search for it raised the error trap - "[error]" and a FAILED archive - while the run
    went on.  A self-test that says nothing now stops the run at step 2, before the data."""
    script, py, calls = _fake_pod(tmp_path)
    run = tmp_path / "ws" / "ct-run-toothfairy3-personal"
    rc, out = _run(script, tmp_path, "_pipeline", PYTHON=str(py), SMOKE="1", FAKE_PYTEST_SILENT="1")
    assert rc != 0 and "pytest не надрукував підсумку" in out and not (run / ".done_2").exists(), out
    assert not _calls(calls, "cli import-dataset")
    # the file the message names goes into the archive for the chat (recheck 2 of stage 5)
    failed = list((tmp_path / "ws").glob("results_*_FAILED.zip"))
    assert len(failed) == 1, out
    with zipfile.ZipFile(failed[0]) as z:
        assert "selftest.txt" in z.namelist()
    # the caller's pytest options never reach the self-test (a -k would shrink it, a -q silence it), nor a plugin of
    # the caller's or the pod image's (recheck 3 of stage 5, nit 1), and its temporary files live in the run's folder
    # until it passed (recheck 2 of stage 5)
    rc, out = _run(script, tmp_path, "_pipeline", PYTHON=str(py), SMOKE="1", PYTEST_ADDOPTS="-k nothing -q",
                   PYTEST_PLUGINS="some_plugin")
    assert rc == 0 and "[selftest] 3 passed" in out and "[error]" not in out, out
    assert _calls(calls, "pytest-env") == ["pytest-env addopts=unset plugins=unset autoload_off=1"] * 2
    st = [c for c in _calls(calls, "py") if c.startswith("py -m pytest")]
    assert len(st) == 2 and all(f"--basetemp={run}/selftest-tmp " in c for c in st), st
    assert not (run / "selftest-tmp").exists()


@pytest.mark.parametrize("locale", ["C", pytest.param("C.UTF-8", marks=pytest.mark.skipif(
    not _has_locale("C.UTF-8"), reason="no C.UTF-8 locale here: it would fall back to C"))])
def test_a_list_with_no_id_never_passes_the_gate(tmp_path, locale):
    """Recheck of stage 5, R2: the gate counts the IDs as import-dataset reads them - in any locale a byte-order mark
    alone is no ID (``wc -w`` counted it as one under UTF-8); a list that is not UTF-8 is refused; a list saved with a
    byte-order mark and CRLF line ends keeps its IDs."""
    filled = _pkg(tmp_path, FIELDS)
    for data, rc_want, says in ((b"\xef\xbb\xbf", 2, "хоч один"), (b"\xef\xbb\xbf \r\n\r\n", 2, "хоч один"),
                                (b"\xef\xbb\xbfP001\r\nP002\r\n", 0, "2 ID"),
                                ("P001\nP002\n".encode("utf-16"), 2, "UTF-8")):
        p = tmp_path / "list.txt"
        p.write_bytes(data)
        rc, out = _run(filled, tmp_path, "check", PURPOSE="product", TEST_LIST=str(p),
                       TEST_LIST_SHA256=hashlib.sha256(data).hexdigest(), LC_ALL=locale)
        assert rc == rc_want and says in out, (data, out)


# ------------------------------------------------------------------------------------------------------------------
# The pipeline on a fake pod (recheck of stage 5, R4): the script's own steps 1-8, with a 'python' that answers the
# environment's probes, passes `-m dentalct.cli` to a stub writing what the next step reads, and hands everything else
# (pod_finish.py, zipfiles.py, the test-list reader, the here-documents) to the real Python; fake nnU-Net commands sit
# next to it, so they come first on PATH.  SMOKE=1: no download, no volume check.
# ------------------------------------------------------------------------------------------------------------------

FAKE_PY = r'''#!/bin/bash
printf 'py %s\n' "$*" >> "@CALLS@"
ready() { [ -z "${FAKE_NO_ENV:-}" ] || [ -f "@STATE@/installed" ]; }
case "${1:-}" in
  -c)
    case "${2:-}" in
      "import dentalct"*) ready; exit $? ;;
      *"import torch; print"*) echo "[gpu] CPU only | torch (fake)"; exit 0 ;;
      *"import torch,sys"*) exit 1 ;;
    esac ;;
  -m)
    case "${2:-}" in
      dentalct.cli) shift 2; exec "@REAL@" -I "@STUB@" "$@" ;;
      pytest) printf 'pytest-env addopts=%s plugins=%s autoload_off=%s\n' "${PYTEST_ADDOPTS-unset}" \
                  "${PYTEST_PLUGINS-unset}" "${PYTEST_DISABLE_PLUGIN_AUTOLOAD-unset}" >> "@CALLS@"
              for a in "$@"; do case "$a" in --basetemp=*) mkdir -p "${a#--basetemp=}/test_x0" ;; esac; done
              [ -n "${FAKE_PYTEST_SILENT:-}" ] || echo "3 passed in 0.01s"; exit 0 ;;
      pip) touch "@STATE@/installed"; exit 0 ;;
    esac ;;
esac
case "$*" in *"pod_finish.py sums"*)
  [ -z "${FAKE_SUMS_FAIL:-}" ] || exit 1
  if [ -n "${FAKE_SUMS_LATE_FAIL:-}" ]; then "@REAL@" "$@"; exit 1; fi ;;   # the sums written, then a failure
esac
exec "@REAL@" "$@"
'''

FAKE_PLAN = r'''#!/bin/bash
printf 'plan %s\n' "$*" >> "@CALLS@"
did=""
while [ $# -gt 0 ]; do case "$1" in -d) did="$2"; shift ;; esac; shift; done
ds="$(ls -d "$nnUNet_raw"/Dataset"$did"_* | head -n 1)"
pre="$nnUNet_preprocessed/$(basename "$ds")"
mkdir -p "$pre"
for plans in nnUNetResEncUNetMPlans nnUNetResEncUNetLPlans; do
  echo '{"configurations": {"3d_fullres": {"batch_size": 2, "patch_size": [96, 160, 160]}}}' > "$pre/$plans.json"
done
echo '{"spacings": []}' > "$pre/dataset_fingerprint.json"
echo "fake planning of dataset $did"
'''

FAKE_TRAIN = r'''#!/bin/bash
printf 'train %s\n' "$*" >> "@CALLS@"
did="$1" cfg="$2" fold="$3"
shift 3
tr="" plans=""
while [ $# -gt 0 ]; do case "$1" in -tr) tr="$2"; shift ;; -p) plans="$2"; shift ;; esac; shift; done
ds="$(ls -d "$nnUNet_raw"/Dataset"$did"_* | head -n 1)"
out="$nnUNet_results/$(basename "$ds")/${tr}__${plans}__${cfg}/fold_${fold}"
mkdir -p "$out/validation"
echo ckpt > "$out/checkpoint_final.pth"; echo '{}' > "$out/validation/summary.json"
[ -n "${FAKE_NO_TRAINING_LOG:-}" ] || echo log > "$out/training_log_fake.txt"; echo png > "$out/progress.png"
[ -z "${FAKE_RM:-}" ] || rm -f "$FAKE_RM"           # the list leaves the pod while the model trains
'''

STUB_CLI = r'''"""The fake pod's dentalct.cli: each subcommand writes what the next step of the pipeline reads."""
import hashlib, json, os, shutil, sys, zipfile
from pathlib import Path

cmd, args = sys.argv[1], sys.argv[2:]


def opt(name):
    return args[args.index(name) + 1] if name in args else None


with open("@CALLS@", "a", encoding="utf-8") as fh:
    fh.write("cli " + " ".join(sys.argv[1:]) + "\n")
if cmd == "phantom-dataset":
    Path(args[0]).mkdir(parents=True, exist_ok=True)
    (Path(args[0]) / "dataset.json").write_text("{}", encoding="utf-8")
elif cmd == "import-dataset":       # like the real one: splits.json with the list's sha256, the list copied next to it
    ds = Path(opt("--raw")) / f"Dataset{opt('--dataset-id')}_DentalCT{opt('--purpose')}v2tf3"
    ds.mkdir(parents=True, exist_ok=True)
    tl = opt("--test-list")
    test = Path(tl).read_text(encoding="utf-8-sig").split() if tl else []
    sha = os.environ.get("FAKE_SPLIT_SHA") or (hashlib.sha256(Path(tl).read_bytes()).hexdigest() if tl else None)
    cases = ["P001", "P002", "P003"] + test
    (ds / "manifest.csv").write_text("case_id,ok,voxel_sha256\n" + "".join(
        f"{c},True,{i:064x}\n" for i, c in enumerate(cases)), encoding="utf-8")
    (ds / "splits.json").write_text(json.dumps({"train": ["P001", "P002"], "val": ["P003"], "test": test,
                                                "excluded_duplicates_of_test": [], "duplicate_groups": [],
                                                "test_list_sha256": sha}), encoding="utf-8")
    if tl:
        shutil.copyfile(tl, ds / "test_list.txt")
    else:
        (ds / "test_list.txt").unlink(missing_ok=True)
    print("[dataset] done: 3 ok")
elif cmd == "write-splits":
    pre = Path(opt("--preprocessed"))
    pre.mkdir(parents=True, exist_ok=True)
    (pre / "splits_final.json").write_text("[]", encoding="utf-8")
elif cmd == "evaluate":
    out = Path(opt("--out"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps({"summary": {"dice_mean": 0.5, "classes": {}}}), encoding="utf-8")
    print("dice_mean 0.5")
elif cmd == "export-model":
    with zipfile.ZipFile(opt("--out"), "w") as z:
        z.write(opt("--meta"), "model.json")
elif cmd != "install-trainers":
    sys.exit(f"stub: no {cmd}")
'''


def _fake_pod(tmp_path):
    """(script, fake python, call log) of a fake pod; see the section comment."""
    script = _pkg(tmp_path)
    bin_, state, calls = tmp_path / "podbin", tmp_path / "state", tmp_path / "calls.txt"
    bin_.mkdir()
    state.mkdir()
    calls.write_text("", encoding="utf-8")
    stub = tmp_path / "stub_cli.py"
    subs = {"@CALLS@": str(calls), "@STATE@": str(state), "@REAL@": sys.executable, "@STUB@": str(stub)}

    def fill(text):
        for k, v in subs.items():
            text = text.replace(k, v)
        return text
    stub.write_text(fill(STUB_CLI), encoding="utf-8")
    for name, body in (("python", FAKE_PY), ("nnUNetv2_plan_and_preprocess", FAKE_PLAN),
                       ("nnUNetv2_train", FAKE_TRAIN)):
        (bin_ / name).write_text(fill(body), encoding="utf-8")
        (bin_ / name).chmod(0o755)
    return script, bin_ / "python", calls


def _calls(calls: Path, kind: str) -> list[str]:
    return [line for line in calls.read_text(encoding="utf-8").splitlines() if line.startswith(kind + " ")]


@LINUX_START
def test_start_runs_the_pipeline_with_its_checks_on_a_fake_pod(tmp_path):
    """Recheck of stage 5, R4 (N5, N38) and R1, R5: `start` writes the pointer and runs steps 1-8 in the background;
    the import gets the run's list, nnU-Net plans afresh after it, training follows; step 8 archives the list the split
    applied (its copy next to splits.json - here the list itself left the pod while the model trained) with checksums
    that verify, marks the run done last, and the finished pipeline takes its run.pid with it."""
    script, py, calls = _fake_pod(tmp_path)
    tl, sha = _list(tmp_path)
    original = tl.read_bytes()
    ws = tmp_path / "ws"
    run = ws / "ct-run-toothfairy3-personal"
    rc, out = _run(script, tmp_path, "start", PYTHON=str(py), SMOKE="1", TEST_LIST=str(tl), TEST_LIST_SHA256=sha,
                   FAKE_RM=str(tl))
    log = (run / "run.log").read_text(encoding="utf-8")
    assert rc == 0 and "Готово." in log, out + log
    assert (ws / "ct-run-active").read_text(encoding="utf-8") == f"{run}\nct_tf3_personal\n"          # N5
    assert all((run / f".done_{i}").exists() for i in (2, 4, 5, 6, 7, 8)) and not (run / "run.pid").exists()
    imp, plan, train = _calls(calls, "cli import-dataset"), _calls(calls, "plan"), _calls(calls, "train")
    assert len(imp) == 1 and f"--test-list {tl}" in imp[0] and "--purpose personal" in imp[0]
    assert len(plan) == 1 and "--clean" in plan[0] and len(train) == 1
    order = calls.read_text(encoding="utf-8")
    assert order.index("cli import-dataset") < order.index("plan ") < order.index("train ")
    assert not tl.exists()
    results = list(ws.glob("results_ct_tf3_personal_[0-9]*.zip"))
    assert len(results) == 1 and not list(ws.glob("*FAILED*")), [p.name for p in ws.iterdir()]
    with zipfile.ZipFile(results[0]) as z:
        assert z.read("test_list.txt") == original                                  # N38: the applied copy
        assert {"run.log", "selftest.txt", "model_meta.json", "splits.json"} <= set(z.namelist())
    sums = list(ws.glob("SHA256SUMS_ct_tf3_personal_*.txt"))
    r = subprocess.run(["sha256sum", "-c", sums[0].name], cwd=ws, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.count(": OK") == 2
    rc, out = _run(script, tmp_path, "status", PYTHON=str(py))
    assert "Завершено" in out and results[0].name in out


def test_the_pipeline_stops_on_another_split_or_another_training(tmp_path):
    """Recheck of stage 5, R4 (N35, N36): a dataset split with another list stops the run before nnU-Net plans on it;
    a training folder of another split stops it before training resumes there."""
    script, py, calls = _fake_pod(tmp_path)
    tl, sha = _list(tmp_path)
    env = {"PYTHON": str(py), "SMOKE": "1", "TEST_LIST": str(tl), "TEST_LIST_SHA256": sha}
    rc, out = _run(script, tmp_path, "_pipeline", FAKE_SPLIT_SHA="0" * 64, **env)
    assert rc == 2 and "поділено з іншим тестовим списком" in out, out
    assert _calls(calls, "cli import-dataset") and not _calls(calls, "plan")
    run = tmp_path / "ws" / "ct-run-toothfairy3-personal"
    assert not (run / "run.pid").exists()
    shutil.rmtree(run)
    out_dir = (tmp_path / "ws" / "ct-data" / "nnunet" / "results" / "Dataset602_DentalCTpersonalv2tf3"
               / "nnUNetTrainer_DentalNoLR__nnUNetResEncUNetMPlans__3d_fullres" / "fold_0")
    out_dir.mkdir(parents=True)
    (out_dir / "dentalct_splits_sha256.txt").write_text("0" * 64 + "\n", encoding="utf-8")
    rc, out = _run(script, tmp_path, "_pipeline", **env)
    assert rc == 2 and "іншому поділі" in out, out
    assert _calls(calls, "plan") and not _calls(calls, "train")


def test_a_dry_run_installs_nothing_unless_asked(tmp_path):
    """Recheck of stage 5, R4 (N23): without dentalct, nnU-Net, torch or pytest in its Python a dry run stops and
    installs nothing; SMOKE_INSTALL=1 installs (said in the log) and goes on."""
    script, py, calls = _fake_pod(tmp_path)
    rc, out = _run(script, tmp_path, "_pipeline", PYTHON=str(py), SMOKE="1", FAKE_NO_ENV="1")
    assert rc == 2 and "сухий прогін нічого не ставить" in out, out
    assert not [c for c in _calls(calls, "py") if c.startswith("py -m pip")]
    rc, out = _run(script, tmp_path, "_pipeline", PYTHON=str(py), SMOKE="1", FAKE_NO_ENV="1", SMOKE_INSTALL="1")
    assert rc == 0, out
    assert [c for c in _calls(calls, "py") if c.startswith("py -m pip install")]


def test_a_run_is_done_only_after_its_checksums(tmp_path):
    """Recheck of stage 5, R5: when the checksums cannot be written the run is not marked done, so a re-run finishes
    step 8 instead of reporting a run without SHA256SUMS as finished."""
    script, py, calls = _fake_pod(tmp_path)
    ws = tmp_path / "ws"
    run = ws / "ct-run-toothfairy3-personal"
    rc, out = _run(script, tmp_path, "_pipeline", PYTHON=str(py), SMOKE="1", FAKE_SUMS_FAIL="1")
    assert rc == 1 and not (run / ".done_8").exists() and (run / ".done_7").exists(), out
    assert list(ws.glob("results_*_FAILED.zip"))
    # and the failed attempt's archives go: none without checksums stays beside the next attempt's (recheck 2 of
    # stage 5); the archive for the chat stays
    assert not list(ws.glob("model_*.zip")) and not [p for p in ws.glob("results_*.zip") if "FAILED" not in p.name]
    assert "Неповний архів кроку 8 прибрано" in out
    # a failure after the checksums were written: they go with the archives they name (recheck 3 of stage 5, nit 3)
    rc, out = _run(script, tmp_path, "_pipeline", PYTHON=str(py), SMOKE="1", FAKE_SUMS_LATE_FAIL="1")
    assert rc == 1 and not (run / ".done_8").exists(), out
    assert not list(ws.glob("SHA256SUMS_*.txt")) and not list(ws.glob("model_*.zip")), out
    rc, out = _run(script, tmp_path, "_pipeline", PYTHON=str(py), SMOKE="1")
    assert rc == 0 and (run / ".done_8").exists() and list(ws.glob("SHA256SUMS_*.txt")), out
    assert len(list(ws.glob("model_*.zip"))) == 1
    assert len([p for p in ws.glob("results_*.zip") if "FAILED" not in p.name]) == 1


def test_a_run_without_a_training_log_finishes(tmp_path):
    """Recheck 3 of stage 5, nit 2: step 8 lists the training logs inside a command substitution; with none there the
    error trap must not fire inside it - it would remove this attempt's model archive there.  The run finishes."""
    script, py, calls = _fake_pod(tmp_path)
    ws = tmp_path / "ws"
    run = ws / "ct-run-toothfairy3-personal"
    rc, out = _run(script, tmp_path, "_pipeline", PYTHON=str(py), SMOKE="1", FAKE_NO_TRAINING_LOG="1")
    assert rc == 0 and (run / ".done_8").exists() and "[error]" not in out, out
    assert len(list(ws.glob("model_*.zip"))) == 1 and list(ws.glob("SHA256SUMS_*.txt"))
    assert not list(run.glob("training_log_*.txt"))


@LINUX_START
def test_start_shows_the_log_of_a_run_that_ended_at_once(tmp_path):
    """Recheck 2 of stage 5 (R1f): a run that ends before `start` sees its run.pid - here a dry run without its
    environment, which refuses at step 1 - is not left silent: `start` says so and shows the log's last lines."""
    script, py, calls = _fake_pod(tmp_path)
    run = tmp_path / "ws" / "ct-run-toothfairy3-personal"
    rc, out = _run(script, tmp_path, "start", PYTHON=str(py), SMOKE="1", FAKE_NO_ENV="1")
    assert rc == 0 and "сухий прогін нічого не ставить" in out, out
    assert "Запуск уже завершився" in out or "--- журнал" in out, out      # the second: if start caught it running
    assert not (run / "run.pid").exists() and not (run / ".done_2").exists()
