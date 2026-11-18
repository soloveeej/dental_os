"""scripts/runpod_ct.sh: guards that run before anything is downloaded or trained."""
import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "runpod_ct.sh"


def _run(tmp_path, *args, **env):
    ws = tmp_path / "ws"
    ws.mkdir(exist_ok=True)
    e = {k: v for k, v in os.environ.items()
         if not k.startswith(("DITTO_", "DATA_URL", "nnUNet_", "ALLOW_EPHEMERAL", "SMOKE", "PURPOSE", "TEST_LIST",
                              "DATASET", "RUN_DIR", "DATA_DIR", "DENTALCT_INIT_CHECKPOINT"))}
    # ROOT_FS: a folder on the same disk as the workspace, i.e. "no volume of its own"
    e.update(WORKSPACE=str(ws), ROOT_FS=str(tmp_path), **env)
    return subprocess.run(["bash", str(SCRIPT), *args], env=e, capture_output=True, text=True,
                          timeout=120, stdin=subprocess.DEVNULL)


def test_refuses_a_workspace_on_the_container_disk(tmp_path):
    r = _run(tmp_path)
    assert r.returncode == 4, r.stdout + r.stderr
    assert "Volume Disk" in r.stdout and "ALLOW_EPHEMERAL=1" in r.stdout
    assert (tmp_path / "ws" / "ct-run-toothfairy3-personal").is_dir()          # the default run's folder ...
    assert not (tmp_path / "ws" / "ct-run-toothfairy3-personal" / "run.pid").exists()     # ... and nothing started
    assert not (tmp_path / "ws" / "ct-run-active").exists()


def test_ephemeral_workspace_allowed_on_request(tmp_path):
    r = _run(tmp_path, ALLOW_EPHEMERAL="1")
    # past the volume check; without a terminal and a ditto account it stops before downloading
    assert r.returncode == 3, r.stdout + r.stderr
    assert "Volume Disk" not in r.stdout and "DITTO_USER" in r.stdout


def test_data_augmentation_workers(tmp_path):
    r = _run(tmp_path, "_da_workers")
    assert r.returncode == 0, r.stdout + r.stderr
    assert 12 <= int(r.stdout.strip()) <= 24
    r = _run(tmp_path, "_da_workers", nnUNet_n_proc_DA="7")
    assert r.returncode == 0 and r.stdout.strip() == "7"


def test_worker_count_does_not_trip_the_error_trap(tmp_path):
    """The pipeline runs with set -Eeuo pipefail and an ERR trap; da_workers must not set it off."""
    body = SCRIPT.read_text(encoding="utf-8")
    start = body.index("da_workers() {")
    end = body.index("\n}\n", start) + 3
    probe = tmp_path / "probe.sh"
    probe.write_text("set -Eeuo pipefail\ntrap 'echo TRAPPED; exit 9' ERR\n" + body[start:end]
                     + "da_workers\necho \"da=$nnUNet_n_proc_DA\"\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("nnUNet_")}
    r = subprocess.run(["bash", str(probe)], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "TRAPPED" not in r.stdout, r.stdout + r.stderr
    assert "da=" in r.stdout
