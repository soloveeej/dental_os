import copy

import pytest

from dentalceph import norms as N
from dentalceph.config import load_config


def test_sna_z_from_config(cfg):
    # an adult: the default set gives a status only to a patient of its population's age (аудит 17.11, P1-03)
    c = N.select(cfg, "classic", "SNA", age=30)
    assert c.selection == "selected" and c.entry == {"mean": 82.0, "sd": 3.5}
    out = N.compare(89.7, "deg", c, {}, 2.0)
    assert out["z"] == pytest.approx(2.2) and out["status"] == "high"
    assert N.compare(82.0 - 7.1, "deg", c, {}, 2.0)["status"] == "low"
    assert N.compare(84.0, "deg", c, {}, 2.0)["status"] == "normal"


def test_threshold_is_marked_unconfirmed(cfg):
    out = N.compare(80.0, "deg", N.select(cfg, "classic", "SNA"), {}, 2.0)
    assert out["threshold_confirmed"] is False


def test_borderline_when_interval_crosses_boundary(cfg):
    c = N.select(cfg, "classic", "SNA", age=30)
    out = N.compare(88.0, "deg", c, {}, 2.0, ci95=[86.0, 90.5])      # z 1.71, CI z 1.14…2.43
    assert out["status"] == "borderline"
    assert N.compare(92.0, "deg", c, {}, 2.0, ci95=[90.0, 94.0])["status"] == "high"


def test_wits_needs_sex_and_has_unknown_magnification(cfg):
    assert N.select(cfg, "classic", "Wits").selection == "needs_sex"
    m = N.select(cfg, "classic", "Wits", sex="M")
    f = N.select(cfg, "classic", "Wits", sex="F")
    assert m.entry["mean"] == -1.0 and f.entry["mean"] == 0.0
    out = N.compare(3.0, "mm", m, {"linear_unknown_magnification": "no_z"}, 2.0)
    assert out["status"] == "reference_only" and out["reason"] == "norm_magnification_unknown" and out["z"] is None
    assert out["deviation"] is None          # x and the norm are on different scales: no deviation either


def test_assume_policy_gives_z_range(cfg):
    m = N.select(cfg, "classic", "Wits", sex="M", age=30)
    out = N.compare(3.0, "mm", m, {"linear_unknown_magnification": "assume", "assume_magnification": [1.08, 1.10]}, 2.0)
    assert out["z"] is None and out["z_range"] == pytest.approx([(3 * 1.08 + 1) / 2, (3 * 1.10 + 1) / 2])
    assert out["status"] == "high"


def test_age_dependent_entries(cfg):
    assert N.select(cfg, "classic", "Li_E").selection == "needs_age"
    assert N.select(cfg, "classic", "Li_E", age=30).entry["age"] == [18.0, None]
    assert N.select(cfg, "classic", "Li_E", age=8.7).entry["age"] == [8.5, 9.0]
    assert N.select(cfg, "classic", "Li_E", age=12).selection == "no_entry_for_patient"


def test_target_range_and_no_z(cfg):
    fma = N.compare(30.0, "deg", N.select(cfg, "classic", "FMA"), {}, 2.0)
    assert fma["status"] == "reference_only" and fma["deviation"] == pytest.approx(5.0) and fma["z"] is None
    jr = N.select(cfg, "classic", "Jarabak_ratio", age=30)
    assert N.compare(63.0, "percent", jr, {}, 2.0)["status"] == "in_range"
    assert N.compare(60.0, "percent", jr, {}, 2.0)["status"] == "below_range"
    sn_pp = N.compare(14.0, "deg", N.select(cfg, "classic", "SN_PP"), {}, 2.0)
    assert sn_pp["status"] == "reference_only" and sn_pp["reason"] == "no_z_in_config"


def test_fallback_value_never_gets_z(cfg):
    c = N.select(cfg, "classic", "SNA")
    out = N.compare(90.0, "deg", c, {}, 2.0, substituted=True)
    assert out["status"] == "reference_only" and out["reason"] == "fallback_point" and out["z"] is None


def _choice(entry, unit="deg", **meta):
    return N.NormChoice("t", "X", "selected", entry, meta)


@pytest.mark.parametrize("entry,unit,meta,kw,reason", [
    # range norms obey the same guards as mean ± sd (review finding 3)
    ({"range": [5.0, 11.0]}, "deg", {"no_z": True, "source": None}, {}, "no_z_in_config"),
    ({"range": [0.0, 5.0]}, "mm", {"magnification": "unknown"}, {}, "norm_magnification_unknown"),
    ({"range": [0.0, 5.0]}, "mm", {"magnification": 1.1}, {"substituted": True}, "fallback_point"),
    ({"target": 25.0}, "mm", {"magnification": "unknown"}, {}, "norm_magnification_unknown"),
])
def test_guards_apply_to_every_entry_kind(entry, unit, meta, kw, reason):
    out = N.compare(3.0, unit, _choice(entry, **meta), {"linear_unknown_magnification": "no_z"}, 2.0, **kw)
    assert out["status"] == "reference_only" and out["reason"] == reason
    assert out["z"] is None and out["deviation"] is None


def test_any_fallback_flag_name_blocks_z():
    """The guard follows the substitution itself, not a particular flag spelling (review finding 4)."""
    out = N.compare(3.3, "mm", _choice({"mean": 4.0, "sd": 2.0}, magnification=1.1), {}, 2.0, substituted=True)
    assert out["status"] == "reference_only" and out["z"] is None


def test_linear_deviation_is_on_the_norm_scale():
    out = N.compare(3.0, "mm", _choice({"mean": 4.0, "sd": 2.0}, magnification=1.1), {}, 2.0)
    assert out["deviation"] == pytest.approx(3.0 * 1.1 - 4.0)
    assert out["z"] * 2.0 == pytest.approx(out["deviation"])


def test_range_with_interval_can_be_borderline():
    out = N.compare(64.5, "percent", _choice({"range": [62.0, 65.0]}), {}, 2.0, ci95=[63.0, 66.0])
    assert out["status"] == "borderline"


def test_age_bands_include_both_ends(cfg, config_copy):
    assert N.select(cfg, "classic", "Li_E", age=9.0).entry["age"] == [8.5, 9.0]     # «8,5–9 років» includes 9
    assert N.select(cfg, "classic", "Li_E", age=8.5).entry["age"] == [8.5, 9.0]

    def bands(d):
        d["norms"]["Li_E"]["entries"] = [{"age": [12.0, 17.9], "mean": -1.0}, {"age": [18.0, None], "mean": -2.0}]
    config_copy.edit("norms/classic.yaml", bands)
    cfg2 = load_config(config_copy.root)
    assert N.select(cfg2, "classic", "Li_E", age=18.0).entry["mean"] == -2.0
    assert N.select(cfg2, "classic", "Li_E", age=17.9).entry["mean"] == -1.0


def test_no_norm_for_service_measures(cfg):
    assert N.select(cfg, "classic", "Interlabial_gap").selection == "no_norm"


def test_norm_values_come_only_from_yaml(config_copy):
    config_copy.edit("norms/classic.yaml", lambda d: d["norms"]["SNA"]["entries"][0].update(mean=80.0))
    cfg2 = load_config(config_copy.root)
    out = N.compare(82.0, "deg", N.select(cfg2, "classic", "SNA"), {}, 2.0)
    assert out["z"] == pytest.approx(2.0 / 3.5)


def test_child_set_is_not_default(cfg):
    assert cfg.default_norm_set == "classic"
    assert not cfg.norm_sets["riedel1952_mixed"].get("default")
    assert cfg.norm_sets["ua_drachevska2022"]["norms"] == {}
