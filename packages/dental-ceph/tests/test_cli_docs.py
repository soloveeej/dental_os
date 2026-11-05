import json
import re

import pytest

from dentalceph.cli import main
from dentalceph.docs_gen import landmarks_md, measurements_md

from conftest import CONFIGS, ROOT


def _help(argv, capsys):
    with pytest.raises(SystemExit) as e:
        main(argv + ["--help"])
    assert e.value.code == 0, argv
    return capsys.readouterr().out


def test_every_help_renders(capsys):
    """argparse formats help strings with %, so a literal «95 %» made `dentalceph --help` and `coverage --help` fail
    (found at the end of 0.8.0). Every subcommand is taken from the top-level usage, so new ones are checked too."""
    top = _help([], capsys)
    assert "покриття 95 % інтервалів" in top
    cmds = re.search(r"\{([a-z0-9,\-]+)\}", top).group(1).split(",")
    assert {"check-config", "measure", "coverage", "device-g", "ar-prior-fit"} <= set(cmds)
    for cmd in cmds:
        assert _help([cmd], capsys)
    cov = " ".join(_help(["coverage"], capsys).split())
    assert "у 20 % (q = 0,2" in cov and "%%" not in cov


def test_check_config_ok(capsys):
    assert main(["--config", str(CONFIGS), "check-config"]) == 0
    assert "узгоджена" in capsys.readouterr().out


def test_check_config_reports_problems(config_copy, capsys):
    config_copy.edit("analyses/steiner.yaml", lambda d: d["measurements"]["SNA"].update(points=["S", "N", "Q"]))
    assert main(["--config", str(config_copy.root), "check-config"]) == 1
    assert "невідома точка 'Q'" in capsys.readouterr().out


def test_phantom_measure_roundtrip(tmp_path, capsys):
    lm = tmp_path / "PHANTOM1_landmarks.json"
    assert main(["--config", str(CONFIGS), "phantom", "--out", str(lm), "--sex", "M", "--age", "30",
                 "--pairs", "--rotation", "4", "--mirrored", "--spacing", "0.11", "0.1"]) == 0
    assert main(["--config", str(CONFIGS), "measure", str(lm), "--out", str(tmp_path), "--sigma-mm", "0.5",
                 "--samples", "600"]) == 0
    out = json.loads((tmp_path / "ceph" / "PHANTOM1_ceph.json").read_text(encoding="utf-8"))
    assert out["measurements"]["SNA"]["value"] == 82.0 or abs(out["measurements"]["SNA"]["value"] - 82.0) < 1e-6
    assert out["uncertainty"]["estimated"] and out["rotation"]["level"] == "possible"
    assert "ротація" in capsys.readouterr().out


def test_measure_bad_input_exit_code(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"format": "dentalceph-landmarks"}), encoding="utf-8")
    assert main(["--config", str(CONFIGS), "measure", str(bad), "--out", str(tmp_path)]) == 2
    assert "[помилка]" in capsys.readouterr().out


def test_random_phantoms(tmp_path):
    assert main(["--config", str(CONFIGS), "phantom", "--out", str(tmp_path / "rnd"), "--random", "3"]) == 0
    assert len(list((tmp_path / "rnd").glob("RND*_landmarks.json"))) == 3


def test_sensitivity_table(tmp_path):
    out = tmp_path / "s.md"
    assert main(["--config", str(CONFIGS), "sensitivity", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "| SNA | ° | N " in text and "Носогубний" in text


def test_readme_carries_the_sensitivity_table(cfg):
    from dentalceph.docs_gen import sensitivity_block

    assert sensitivity_block(cfg) in (ROOT / "README.md").read_text(encoding="utf-8"), \
        "таблиця чутливості в README застаріла: dentalceph docs"


def test_committed_docs_are_up_to_date(cfg):
    assert (ROOT / "docs" / "landmarks.md").read_text(encoding="utf-8") == landmarks_md(cfg), \
        "docs/landmarks.md застарів: dentalceph docs"
    assert (ROOT / "docs" / "measurements.md").read_text(encoding="utf-8") == measurements_md(cfg), \
        "docs/measurements.md застарів: dentalceph docs"
