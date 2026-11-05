"""Consistency of configs/ and the checks that catch typical editing mistakes."""

import pytest

from dentalceph.config import ConfigError, check_config, load_config


def test_shipped_config_is_consistent(cfg):
    assert check_config(cfg) == []
    assert len(cfg.landmarks) == 42 and len(cfg.computed) == 7
    assert len(cfg.measurements) == 42
    assert cfg.default_norm_set == "classic"


def test_mvp_report_composition(cfg):
    sections = {s["title_uk"]: s["measurements"] for s in cfg.report("mvp")["sections"]}
    clinical = [m for t, ms in sections.items() if t not in ("Службові", "Опорні кути для 3D") for m in ms]
    assert len(clinical) == 28
    assert len(sections["Опорні кути для 3D"]) == 6
    assert set(cfg.report_measurements("mvp")) == set(cfg.measurements)


def test_every_landmark_is_verified_or_decided(cfg):
    for code, d in cfg.landmarks.items():
        assert d.get("verify") or d.get("decided"), code


def test_decisions_of_30_10_are_in_config(cfg):
    assert cfg.landmarks["Gn"]["decided"] == "2026-10-30"
    assert cfg.norm_sets["classic"]["norms"]["SNA"]["entries"] == [{"mean": 82.0, "sd": 3.5}]
    assert cfg.norm_sets["classic"]["norms"]["SNB"]["verify"] is True
    assert cfg.geometry["sn_length_plausible_mm"] == [55.0, 95.0]
    assert cfg.geometry["rotation_flags_deg"] == {"possible": 3.0, "significant": 5.0}
    assert cfg.uncertainty["doubling_residual_sigma_factor"] == 0.5


def test_decisions_zh_are_in_config(cfg):
    g = cfg.geometry
    assert g["half_width_prior_mm"]["Go"] == {"M": [50.7, 3.7], "F": [46.9, 3.5], "any": [48.8, 4.1]}
    assert g["half_width_prior_mm"]["Ar"]["any"] == [52.9, 3.1]
    assert g["projection"]["source_to_midsagittal_mm"] == {"unknown_range": [1355.0, 1524.0], "deterministic": 1440.0}
    assert g["projection"]["g"]["unknown_range"] == [0.0, 1.0] and g["projection"]["cbct_synthetic_g"] == [0.0, 0.0]
    assert g["central_ray"] == {"from": "Po", "offset_mm": [2.3, -10.3], "sigma_mm": [2.3, 2.8]}
    assert g["asymmetry_sd_mm"]["vertical"]["Go"] == 1.43 and g["asymmetry_test_chi2"] == 5.99
    assert g["u1_length_check"] == {"expected_mm": 23.5, "ratio_band": [0.7, 1.4], "min_age_years": 11}
    assert cfg.uncertainty["aspect_ratio_unknown_range"] == [0.96, 1.04]


def test_decisions_z_are_in_config(cfg):
    g, u = cfg.geometry, cfg.uncertainty
    a = g["asymmetry_sd_mm"]
    assert (a["horizontal"]["Ar"], a["vertical"]["Ar"]) == (2.01, 1.02) == (a["horizontal"]["Co"], a["vertical"]["Co"])
    # И1 (б): no projection-error term, only «> 10° — angles without z»
    assert g["projection_error_deg"] == {"bands": [], "no_z_above_deg": 10.0}
    # И2: the neighbour's SD, RP between Go and the condyle by height
    assert g["asymmetry_sd_like"] == {"UPM": "U6", "LPM": "L6", "MT": "Go", "RP": {"interpolate": ["Go", "Ar"], "by": "height"}}
    assert cfg.uncertainty["single_pair_omega"] == "tied" and cfg.uncertainty["without_rotation"] == "withhold_intervals"
    # К1: no share rule; Л2: the likelihood of one contour (q = ½, verify), Л3: uniform prior of the midpoint until the
    # prior from data (М2: its file, applied to the side only), Л6: RP and Go may say which contour Ar runs into; Л1:
    # the safeguard at a significant ψ
    assert g["ar_shift"] == {"ramus": ["Ar", "RP"], "base": ["Ar", "Ba"], "min_angle_deg": 20.0,
                             "second_ar_limit": "Ba", "single_contour_model": "likelihood",
                             "q_second_contour_missed": 0.5, "midpoint_prior": "uniform",
                             "midpoint_prior_file": "priors/ar_cl_detection.yaml", "midpoint_prior_applies_to": "side",
                             # Н4, Н5: the most probable side with the prior from data, the other side at P ≥ 2.5 %;
                             # Н3 (в): the base direction combined; Н2: the safeguard kept until confirmed on data
                             "side_rule_with_prior": "most_probable", "other_side_min_probability": 0.025,
                             "base_direction_with_prior": "combine", "safeguard_with_prior": "keep",
                             # О2 (в): the other side's values whenever the prior chose, until the journal (О2 а: 100
                             # confident cases, ≥ 6 wrong — the prior does not fit); П1 (а, 06.11): the mark does not
                             # lift the safeguard until a check on real data shows a small bias (О3)
                             "other_side_with_prior": "always", "mark_lifts_safeguard": False,
                             "prior_check": {"confident_cases": 100, "max_wrong": 5},
                             "continuation_points": ["RP", "Go"], "continuation_min_fwd_mm": 0.5,
                             # огляд О: the side of the marked contour with its probability (threshold of Н5)
                             "mark_side_rule": "probability",
                             "single_contour_at_significant_rotation": "not_determined_psi",
                             "deterministic_side_from_limit": True, "deterministic_side_weights": "reject"}
    assert g["half_width_prior_mm"]["RP"] == {"interpolate": ["Go", "Ar"], "by": "height", "sd_mm": 4.1}
    assert g["half_width_prior_mm"]["MT"] == {"like": "Go", "sd_factor": 1.5}
    assert g["premolar_interpolation"]["sd_mm"] == {"LPM": 3.0} and g["u1_length_check"]["min_age_years"] == 11
    assert g["projection"]["g"]["fit"] is True and u["pair_midpoint_sigma"] == "contour_over_sqrt2"
    rs = u["rough_scale_for_intervals"]
    assert rs["sn_reference"]["adult"] == {"film_mm": 71.0, "sd_mm": 3.0, "magnification": 1.10}
    assert rs["disagreement_flag"] == 0.30 and u["scale_sigma_rel"] == {"A": None, "B": 0.01}
    assert u["film_photo"]["max_aspect_error_rel"] == 0.04


def test_clinical_rules_disabled_until_confirmed(cfg):
    for name in ("sagittal_class", "vertical_type", "incisors"):
        assert cfg.interpretation[name]["enabled"] is False
    assert all(not r["enabled"] for r in cfg.planner_limits["rules"].values())
    assert cfg.interpretation["z_status"]["confirm_by_clinician"] is True


def test_config_hash_changes_with_content(cfg, config_copy):
    config_copy.edit("norms/classic.yaml", lambda d: d["norms"]["ANB"]["entries"][0].update(sd=2.5))
    assert load_config(config_copy.root).hash != cfg.hash


@pytest.mark.parametrize("rel,fn,needle", [
    ("analyses/steiner.yaml", lambda d: d["measurements"]["SNA"].update(points=["S", "N", "Q"]), "невідома точка 'Q'"),
    ("analyses/steiner.yaml", lambda d: d["measurements"]["SNA"].update(unit="mm"), "unit має бути deg"),
    ("analyses/steiner.yaml", lambda d: d["measurements"]["U1_NA_mm"].pop("fallback_flag"), "fallback без fallback_flag"),
    ("analyses/steiner.yaml", lambda d: d["measurements"]["ANB"].update(of=["SNA", "XXX"]), "невідомий вимір 'XXX'"),
    ("analyses/mvp.yaml", lambda d: d["sections"][0]["measurements"].append("NOPE"), "невідомий вимір 'NOPE'"),
    ("norms/classic.yaml", lambda d: d["norms"]["SNA"].pop("source"), "не вказано source"),
    ("norms/classic.yaml", lambda d: d["norms"]["Wits"].pop("magnification"), "вкажіть magnification"),
    ("norms/classic.yaml", lambda d: d["norms"]["SNA"]["entries"][0].update(sd=-1), "sd має бути додатним"),
    ("norms/classic.yaml", lambda d: d["norms"].update(FOO={"source": "x", "entries": [{"mean": 1}]}), "невідомий вимір"),
    ("norms/riedel1952_mixed.yaml", lambda d: d.update(default=True), "рівно один набір default"),
    ("norms/classic.yaml", lambda d: d["norms"]["SN_PP"].pop("no_z"), "без джерела норма може бути лише довідкою"),
    ("landmarks.yaml", lambda d: d["landmarks"]["S"].pop("verify"), "verify: true або decided"),
    ("landmarks.yaml", lambda d: d["computed"]["AO"]["construct"].update(line=["M6c", "ZZ"]), "невідома точка 'ZZ'"),
    ("geometry.yaml", lambda d: d.update(sn_length_plausible_mm=[95, 55]), "sn_length_plausible_mm"),
    ("uncertainty.yaml", lambda d: d.update(samples=200), "samples ≥ min_samples"),
    ("datasets/aariz.yaml", lambda d: d["mapping"]["S"].update(code="SS"), "невідома точка 'SS'"),
    # review finding 14: cheap checks that were missing
    ("geometry.yaml", lambda d: d["half_width_prior_mm"]["Go"].update(M=[0, 3.7]), "half_width_prior_mm.Go.M"),
    ("geometry.yaml", lambda d: d["half_width_prior_mm"]["Go"].update(M=[50.7, -1]), "half_width_prior_mm.Go.M"),
    ("geometry.yaml", lambda d: d["half_width_prior_mm"]["Go"].update(M="50.7 mm"), "half_width_prior_mm.Go.M"),
    ("geometry.yaml", lambda d: d["half_width_prior_mm"]["Go"].pop("any"), "any обов'язковий"),
    ("geometry.yaml", lambda d: d["half_width_prior_mm"].update(N={"any": [1, 1]}), "half_width_prior_mm.N — точка не двобічна"),
    ("geometry.yaml", lambda d: d["projection"]["g"].update(deterministic=1.5), "projection.g.deterministic"),
    ("geometry.yaml", lambda d: d["projection"]["source_to_midsagittal_mm"].update(unknown_range=[1524, 1355]),
     "projection.source_to_midsagittal_mm.unknown_range"),
    ("geometry.yaml", lambda d: d["central_ray"].update(sigma_mm=[2.3, -2.8]), "central_ray.sigma_mm"),
    ("geometry.yaml", lambda d: d["central_ray"].update(**{"from": "Porion"}), "central_ray.from"),
    ("geometry.yaml", lambda d: d["premolar_interpolation"].update(to="U6"), "premolar_interpolation.to"),
    ("geometry.yaml", lambda d: d["asymmetry_sd_mm"]["vertical"].update(Go=0), "asymmetry_sd_mm.vertical.Go"),
    ("geometry.yaml", lambda d: d["u1_length_check"].update(ratio_band=[1.4, 0.7]), "u1_length_check.ratio_band"),
    ("geometry.yaml", lambda d: d.update(rotation_flags_deg={"possibl": 3, "significant": 5}), "rotation_flags_deg"),
    ("geometry.yaml", lambda d: d.update(rotation_flags_deg={"possible": 5, "significant": 3}), "rotation_flags_deg"),
    ("uncertainty.yaml", lambda d: d.update(aspect_ratio_unknown_range=[1.04, 0.96]), "aspect_ratio_unknown_range"),
    ("geometry.yaml", lambda d: d["projection_error_deg"].update(bands=[[5.0, 2.0], [3.0, 1.0]]), "projection_error_deg.bands"),
    ("geometry.yaml", lambda d: d["projection_error_deg"].update(bands=[[3.0, 1.0], [5.0, 2.0]], no_z_above_deg=4.0),
     "no_z_above_deg"),
    ("geometry.yaml", lambda d: d["projection_error_deg"].update(no_z_above_deg=-1.0), "no_z_above_deg"),
    ("uncertainty.yaml", lambda d: d.update(single_pair_omega="zero"), "single_pair_omega"),
    ("uncertainty.yaml", lambda d: d.update(without_rotation="none"), "without_rotation"),
    ("geometry.yaml", lambda d: d["asymmetry_sd_like"].update(RP={"interpolate": ["Go", "XX"], "by": "height"}),
     "asymmetry_sd_like.RP"),
    ("geometry.yaml", lambda d: d["ar_shift"].update(base=["Ar", "Bazion"]), "невідома точка 'Bazion'"),
    ("geometry.yaml", lambda d: d["ar_shift"].update(min_angle_deg=95), "ar_shift.min_angle_deg"),
    ("geometry.yaml", lambda d: d["ar_shift"].update(second_ar_limit="Bx"), "ar_shift.second_ar_limit"),
    ("geometry.yaml", lambda d: d["ar_shift"].update(max_beyond_limit_share=0.05), "ar_shift.max_beyond_limit_share"),
    ("geometry.yaml", lambda d: d["half_width_prior_mm"].update(RP={"interpolate": ["Go", "Xx"], "by": "height", "sd_mm": 4.1}),
     "half_width_prior_mm.RP.interpolate"),
    ("geometry.yaml", lambda d: d["half_width_prior_mm"].update(MT={"like": "Go", "sd_factor": 0}), "half_width_prior_mm.MT.sd_factor"),
    ("geometry.yaml", lambda d: d.update(asymmetry_test_chi2=0), "asymmetry_test_chi2"),
    ("uncertainty.yaml", lambda d: d.update(pair_midpoint_sigma="half"), "pair_midpoint_sigma"),
    ("uncertainty.yaml", lambda d: d["scale_sigma_rel"].update(B=-0.01), "scale_sigma_rel.B"),
    ("uncertainty.yaml", lambda d: d["rough_scale_for_intervals"].update(sn_rel_sd=7), "sn_rel_sd"),
    ("geometry.yaml", lambda d: d.update(fop_line=["M6c", "XX"]), "невідома точка 'XX'"),
    ("geometry.yaml", lambda d: d["unconfirmed"].update(no_such_key="verify"), "такого параметра немає"),
    ("uncertainty.yaml", lambda d: d.update(fop_pm2_angle_sigma_deg="1-2"), "fop_pm2_angle_sigma_deg"),
    ("uncertainty.yaml", lambda d: d["sigma_mm"].update(per_landmark={"S": {"sigma": [1, 2]}}), "per_landmark.S"),
    ("uncertainty.yaml", lambda d: d["sigma_mm"].update(per_landmark={"S": -1}), "per_landmark.S"),
    ("norms/classic.yaml", lambda d: d["norms"]["SNA"]["entries"][0].update(mean="82°"), "mean має бути числом"),
    ("norms/classic.yaml", lambda d: d["norms"]["SNA"]["entries"][0].update(target=82.0), "рівно одне з mean, target, range"),
    ("norms/classic.yaml", lambda d: d["norms"]["SNA"].update(unit="mm"), "не збігається з одиницею"),
    ("norms/classic.yaml", lambda d: d["norms"]["Wits"]["entries"].append({"mean": 0.0, "sd": 2.0, "sex": "M"}),
     "два записи підходять тому самому пацієнтові"),
    ("rules/interpretation.yaml", lambda d: d["sagittal_class"].update(uses=["ANB", "Witz"]), "невідомий вимір 'Witz'"),
    ("rules/interpretation.yaml", lambda d: d["vertical_type"].update(enabled=True), "ще не реалізоване"),
    ("rules/planner_limits.yaml", lambda d: d["rules"]["limit_l1_protrusion"].update(enabled=True), "ще не реалізовані"),
    ("analyses/tweed.yaml", lambda d: d["measurements"]["FMA"].update(open_question="Б7"), "verify: true"),
    # age bands include both ends, so bands that touch are ambiguous at the boundary
    ("norms/classic.yaml", lambda d: d["norms"]["Li_E"].update(entries=[{"age": [12.0, 18.0], "mean": -1.0},
                                                                       {"age": [18.0, None], "mean": -2.0}]),
     "два записи підходять тому самому пацієнтові"),
])
def test_editing_mistakes_are_caught(config_copy, rel, fn, needle):
    config_copy.edit(rel, fn)
    with pytest.raises(ConfigError) as e:
        load_config(config_copy.root)
    assert needle in str(e.value)


def test_cyclic_computed_points_are_caught(config_copy):
    def fn(d):
        d["computed"]["M6c"]["construct"] = {"op": "midpoint", "points": ["AO", "L6"]}
    config_copy.edit("landmarks.yaml", fn)
    with pytest.raises(ConfigError, match="циклічн|cyclic"):
        load_config(config_copy.root)


def test_duplicate_measurement_ids_are_caught(config_copy):
    config_copy.edit("analyses/tweed.yaml", lambda d: d["measurements"].update(SNA={"name_uk": "x", "group": "sagittal",
                                                                                   "unit": "deg", "kind": "angle3",
                                                                                   "points": ["S", "N", "A"]}))
    with pytest.raises(ConfigError, match="повторені id"):
        load_config(config_copy.root)
