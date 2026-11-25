"""Dental-ct audit of 17.11.2026, P3-04: ``dentalct`` is a regular package, and a non-editable install carries the
configuration it reads - pyproject's data-files put ``configs/`` at ``<prefix>/share/dental-ct/configs``, where
``params.INSTALLED`` looks after ``--config``, ``DENTALCT_CONFIG`` and the source tree (never the current folder)."""
from __future__ import annotations

import glob
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_dentalct_is_a_regular_package():
    import dentalct

    assert dentalct.__file__ and Path(dentalct.__file__).name == "__init__.py"
    assert Path(dentalct.__file__).resolve().parent == (ROOT / "src" / "dentalct").resolve()


def test_the_install_carries_every_configuration_file():
    tomllib = pytest.importorskip("tomllib")
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]["data-files"]
    shipped = {Path(p).resolve() for pats in data.values() for pat in pats for p in glob.glob(str(ROOT / pat))}
    files = {p.resolve() for p in (ROOT / "configs").rglob("*") if p.is_file()}
    assert files and files <= shipped, sorted(files - shipped)
    for dest, pats in data.items():          # each file lands at the same place under the installed copy
        for pat in pats:
            assert Path(dest) == Path("share/dental-ct/configs") / Path(pat).parent.relative_to("configs"), pat
    from dentalct import params as PR        # and the search looks exactly there

    assert "share/dental-ct/configs" in data and PR.INSTALLED == Path(sys.prefix) / "share" / "dental-ct" / "configs"


def test_a_non_editable_install_reads_its_own_copy(tmp_path, monkeypatch):
    from dentalct import params as PR

    inst = tmp_path / "share" / "dental-ct" / "configs"
    inst.mkdir(parents=True)
    (inst / "thresholds.yaml").write_bytes((ROOT / "configs" / "thresholds.yaml").read_bytes())
    monkeypatch.delenv("DENTALCT_CONFIG", raising=False)
    monkeypatch.setattr(PR, "SOURCE_TREE", tmp_path / "nowhere")
    monkeypatch.setattr(PR, "INSTALLED", inst)
    assert PR.config_dir() == inst.resolve()
    monkeypatch.setattr(PR, "INSTALLED", tmp_path / "none")
    with pytest.raises(PR.ConfigError):
        PR.config_dir()
