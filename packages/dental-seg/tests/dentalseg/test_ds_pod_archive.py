"""The pod code archive (``scripts/build_pod_archive.py``, D-92): what a pod runs is the commit named to the user -
tracked files only, byte-identical, with ``COMMIT`` and the registered model files - or no archive at all."""

import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "build_pod_archive.py"
pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@example.org", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
MODEL = b"not a real model, only bytes with a registered sha256\n"


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=ENV).stdout


def _registry(sha):
    return ("models:\n  - id: dental-seg/demo\n    file: demo.pt\n    package: dental-seg\n"
            f"    sha256: {sha}\n  - id: dental-ct/other\n    file: other.pt\n    sha256: {'0' * 64}\n"
            "archives:\n  - file: results_demo.zip\n    sha256: " + "1" * 64 + "\n")


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "repo"
    pkg = r / "packages" / "dental-seg"
    for rel, text in {"src/dentalseg/__init__.py": "X = 1\n", "src/alignerseg/__init__.py": "",
                      "scripts/run.sh": "#!/bin/bash\necho run\n", "docs/STATUS.md": "state\n"}.items():
        (pkg / rel).parent.mkdir(parents=True, exist_ok=True)
        (pkg / rel).write_text(text, encoding="utf-8")
    (pkg / "models").mkdir()
    (pkg / "models" / "demo.pt").write_bytes(MODEL)
    (r / "models").mkdir()
    (r / "models" / "registry.yaml").write_text(_registry(hashlib.sha256(MODEL).hexdigest()), encoding="utf-8")
    (r / ".gitignore").write_text("*.pt\n", encoding="utf-8")
    _git(tmp_path, "init", "-q", "-b", "main", str(r))
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "one")
    return r


def _build(repo, out, *extra):
    return subprocess.run([sys.executable, str(SCRIPT), "--repo", str(repo), "--out", str(out), "--allow-unpushed",
                           *extra], capture_output=True, text=True, env=ENV)


def test_the_archive_is_the_commit_with_its_id_and_the_registered_model(repo, tmp_path):
    short = _git(repo, "rev-parse", "--short", "HEAD").strip()
    pkg = repo / "packages" / "dental-seg"
    (pkg / "docs" / "STATUS.md").write_text("edited, not committed\n", encoding="utf-8")      # the tree is dirty
    (pkg / "notes_untracked.md").write_text("never committed\n", encoding="utf-8")
    r = _build(repo, tmp_path / "out", "--model", "demo.pt")
    assert r.returncode == 0, r.stdout + r.stderr
    z = zipfile.ZipFile(tmp_path / "out" / f"dental-seg-runpod-{short}.zip")
    names = set(z.namelist())
    assert names == {"dental-seg/src/dentalseg/__init__.py", "dental-seg/src/alignerseg/__init__.py",
                     "dental-seg/scripts/run.sh", "dental-seg/docs/STATUS.md", "dental-seg/COMMIT",
                     "dental-seg/models/demo.pt"}
    assert z.read("dental-seg/docs/STATUS.md") == b"state\n"                 # the commit, not the working tree
    assert z.read("dental-seg/COMMIT").decode().strip() == short
    assert z.read("dental-seg/models/demo.pt") == MODEL
    sums = (tmp_path / "out" / f"SHA256SUMS_dental-seg-runpod-{short}.txt").read_text(encoding="utf-8").split()
    assert sums == [hashlib.sha256((tmp_path / "out" / f"dental-seg-runpod-{short}.zip").read_bytes()).hexdigest(),
                    f"dental-seg-runpod-{short}.zip"]
    assert f"code commit {short}" in r.stdout and "code sha256" in r.stdout
    assert f"4 tracked files byte-identical" in r.stdout


def test_the_printed_code_sha256_is_the_one_bench_computes(repo, tmp_path):
    """The pod prints ``dentalseg.bench.code_sha256()``; the builder must print the same sum for the same source."""
    sys.path.insert(0, str(SCRIPT.parent))
    try:
        import build_pod_archive as b
    finally:
        sys.path.pop(0)
    from dentalseg import bench

    src = Path(bench.__file__).resolve().parents[1]
    assert b.code_sha256(src) == bench.code_sha256()


def test_the_same_commit_and_models_give_the_same_bytes(repo, tmp_path):
    a, b = _build(repo, tmp_path / "a", "--model", "demo.pt"), _build(repo, tmp_path / "b", "--model", "demo.pt")
    assert a.returncode == 0 and b.returncode == 0, a.stderr + b.stderr
    one, two = (next((tmp_path / d).glob("*.zip")).read_bytes() for d in ("a", "b"))
    assert one == two


@pytest.mark.parametrize("case", ["wrong_sha", "not_registered", "other_package", "file_missing"])
def test_a_model_that_is_not_the_registered_one_leaves_no_archive(repo, tmp_path, case):
    pkg = repo / "packages" / "dental-seg"
    name = "demo.pt"
    if case == "wrong_sha":
        (pkg / "models" / "demo.pt").write_bytes(MODEL + b"changed")
    elif case == "not_registered":
        name = "stray.pt"
        (pkg / "models" / name).write_bytes(MODEL)
    elif case == "other_package":
        name = "other.pt"
        (pkg / "models" / name).write_bytes(MODEL)
    else:
        (pkg / "models" / "demo.pt").unlink()
    r = _build(repo, tmp_path / "out", "--model", name)
    assert r.returncode != 0 and name in (r.stderr + r.stdout)
    assert not list((tmp_path / "out").glob("*")) if (tmp_path / "out").exists() else True


def test_a_commit_that_is_not_on_origin_main_is_refused_by_default(repo, tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(repo), "--out", str(tmp_path / "out")],
                       capture_output=True, text=True, env=ENV)
    assert r.returncode != 0 and "origin/main" in (r.stderr + r.stdout)
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").glob("*.zip"))
