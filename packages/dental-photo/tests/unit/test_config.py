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


def test_a_typed_value_needs_its_range_and_a_field_must_be_a_name(cfg, tmp_path):
    """Audit P0-01: every unit a doctor can type a number in has its range; P3-08: `no:` was read as False."""
    root = tmp_path / "config"
    shutil.copytree(cfg.root, root)
    path = root / "parameter_catalog.yaml"
    text = path.read_text(encoding="utf-8")
    text = text.replace("    typed_range: {deg: [-90, 90]}\n", "", 1)                # angulation loses its range
    text = text.replace("    spec_no: 6\n", "    no: 6\n", 1)                         # face.thirds: `no` is False
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(root)
    msg = str(exc.value)
    assert "smile.midline.angulation: typed_range for deg must be [low, high]" in msg
    assert "face.thirds: field False is not a name" in msg


def test_typed_ranges_hold_the_definitions(cfg):
    """Angles between two lines lie within +-90 deg and a share of a crown within 0..1 by definition; the other
    ranges are provisional outer limits (audit decision 7) and must at least contain zero or the norm."""
    for key in ("smile.midline.angulation", "smile.occlusal_cant.interpupillary", "smile.commissure_cant"):
        assert cfg.typed_range(key, "deg") == (-90.0, 90.0)
    assert cfg.typed_range("smile.incisor_display_ratio", "ratio") == (0.0, 1.0)
    assert cfg.typed_range("smile.arc", "category") is None


def test_check_config_finds_a_key_no_code_reads(cfg):
    """Audit P3-10: a number in the config that no code reads looks like a working threshold and is not one."""
    import copy
    from dataclasses import replace

    from photoanalysis.core.config import validate_config

    assert validate_config(cfg) == []
    rules = copy.deepcopy(cfg.qc_rules)
    rules["rules"]["DUPLICATE"]["min_embedding_cosine"] = 0.97
    problems = validate_config(replace(cfg, qc_rules=rules))
    assert problems == ["qc_rules.yaml: DUPLICATE.min_embedding_cosine is read by no code"]
