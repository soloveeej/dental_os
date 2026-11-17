import shutil

import pytest
import yaml

from photoanalysis.core.config import ConfigError, load_config


def test_config_loads_and_validates(cfg):
    assert cfg.param("smile.arc")["categories"]
    assert cfg.text("summary.unit_mm") == "мм"
    assert cfg.text("summary.unit_mm", "en") == "mm"
    assert cfg.min_confidence("smile.arc") == 0.5


def test_every_norm_ships_unverified(cfg):
    for prof in cfg.norm_profiles.values():
        for entry in (prof.get("entries") or {}).values():
            assert entry["verified"] is False


def test_mediapipe_map_is_unverified(cfg):
    assert all(p["verified"] is False for p in cfg.mediapipe_map["points"].values())


def test_broken_config_is_rejected(cfg, tmp_path):
    root = tmp_path / "config"
    shutil.copytree(cfg.root, root)
    cat = yaml.safe_load((root / "parameter_catalog.yaml").read_text(encoding="utf-8"))
    cat["parameters"]["smile.arc"]["views"].append("eo_not_a_view")
    cat["parameters"]["smile.midline.lower_to_facial_offset"]["planner_key"] = "target.upper_midline_shift"
    (root / "parameter_catalog.yaml").write_text(yaml.safe_dump(cat, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(root)
    text = str(exc.value)
    assert "unknown view eo_not_a_view" in text
    assert "only reliable parameters may feed a target" in text
