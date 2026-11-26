"""Dental-ct audit of 17.11.2026, P2-09: a verdict threshold below the resolution floor can never be met - every value
it is compared with is at least the floor (below the limit a value is not determined) - so ``check-config`` names it
while it is pending and refuses it once approved (decision Л-4 is the doctor's: drop the class, raise the threshold or
keep it).  P2-04: a threshold used wider than its source shows is marked to verify (decision Л-5)."""
from __future__ import annotations

import shutil
from pathlib import Path

import yaml

from dentalct.params import RESOLVED_VERDICTS, check_config, load_params, unreachable_verdicts

CONFIGS = Path(__file__).resolve().parents[1] / "configs"
# the audit's X16: the four thresholds under the floor of 0.6 mm (thresholds.yaml as shipped)
BELOW_FLOOR = {"thin_bone_flag_mm", "root_proximity_critical_mm", "canal_contact_mm", "sinus_contact_mm"}


def _approved(tmp_path, *names) -> Path:
    d = tmp_path / "configs"
    shutil.copytree(CONFIGS, d)
    p = d / "thresholds.yaml"
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    for n in names:
        doc["parameters"][n].update(status="approved", approved_by="test:doctor", approved_at="2090-01-01")
    p.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return d


def test_the_thresholds_measured_against_the_resolution_limit_are_verdicts_in_millimetres():
    P = load_params()
    for n in RESOLVED_VERDICTS:
        assert P.param(n).kind == "verdict" and P.param(n).unit == "mm", n
    assert {n for n, _, _ in unreachable_verdicts(P)} == BELOW_FLOOR


def test_check_config_names_a_pending_one_and_refuses_an_approved_one(tmp_path):
    errors, warnings = check_config()
    assert errors == []
    named = {n for n in BELOW_FLOOR if any(f"'{n}' = " in w and "resolution floor" in w for w in warnings)}
    assert named == BELOW_FLOOR
    # the floor says where it comes from: floor_mm or the device's measured resolution, the larger (recheck N5)
    assert all("the larger of floor_mm and device_phantom_mm" in w for w in warnings if "resolution floor" in w)
    errors, warnings = check_config(_approved(tmp_path, "canal_contact_mm", "canal_close_mm"))
    assert len(errors) == 1 and "'canal_contact_mm' = 0.3 mm is below the resolution floor" in errors[0], errors
    assert not any("canal_close_mm" in e for e in errors)          # 2.0 mm: above the floor, approved, fine
    assert not any("'canal_contact_mm' = " in w for w in warnings)


def test_a_lower_floor_makes_the_threshold_reachable():
    """The rule follows the floor in force, not a number of the test: a floor under the threshold names nothing."""
    P = load_params()
    floor = P.with_changes("resolution_limit_mm", value={**P["resolution_limit_mm"], "floor_mm": 0.25})
    assert unreachable_verdicts(floor) == []
    assert {n for n, _, _ in unreachable_verdicts(P.with_changes("canal_close_mm", value=0.5))} == BELOW_FLOOR | {
        "canal_close_mm"}


def test_the_device_s_resolution_counts_as_the_floor_does():
    """Review of stage 6, S4: every case's limit is at least the device's resolution measured on a phantom, too - with
    0.8 mm there, root proximity's attention (0.8, given below it) can never be given either; and the limit counts as
    the values are compared, rounded to 2 decimals (0.625 mm: a value at it reads 0.62)."""
    P = load_params()
    r = P["resolution_limit_mm"]
    device = P.with_changes("resolution_limit_mm", value={**r, "device_phantom_mm": 0.8})
    assert {n for n, _, _ in unreachable_verdicts(device)} == BELOW_FLOOR | {"root_proximity_attention_mm"}
    assert {f for _, _, f in unreachable_verdicts(device)} == {0.8}
    odd = P.with_changes("resolution_limit_mm", value={**r, "floor_mm": 0.625})

    def named(value):
        return "canal_contact_mm" in {n for n, _, _ in unreachable_verdicts(odd.with_changes("canal_contact_mm",
                                                                                              value=value))}
    assert not named(0.62) and named(0.61)


def test_a_threshold_at_the_floor_is_unreachable_only_where_the_class_is_given_below_it():
    """At the floor itself: thin bone and root proximity are given below their thresholds, so at the floor they can
    never be; contact with a canal or a sinus is given at its threshold too, so it can (P2-09)."""
    P = load_params()
    floor = P["resolution_limit_mm"]["floor_mm"]
    at = P
    for n in RESOLVED_VERDICTS:
        at = at.with_changes(n, value=floor)
    assert {n for n, _, _ in unreachable_verdicts(at)} == {n for n, op in RESOLVED_VERDICTS.items() if op == "<"} == {
        "thin_bone_flag_mm", "root_proximity_critical_mm", "root_proximity_attention_mm"}


def test_the_table_s_comparisons_are_the_analysis_own():
    """RESOLVED_VERDICTS says how the analysis compares each threshold; the code's own comparisons, read from its
    source, are the same (a change of one is a change of the other)."""
    src = Path(__file__).resolve().parents[1] / "src" / "dentalct" / "analysis"
    bone, teeth, structures = ((src / f).read_text(encoding="utf-8") for f in ("bone.py", "teeth.py", "structures.py"))
    assert 'x < P["thin_bone_flag_mm"]' in bone
    assert 'v < P["root_proximity_critical_mm"]' in teeth and 'v < P["root_proximity_attention_mm"]' in teeth
    assert "elif v <= contact_mm:" in structures and "elif v <= close_mm:" in structures
    assert 'contact_mm, close_mm = P["canal_contact_mm"], P["canal_close_mm"]' in structures
    assert 'contact_mm, close_mm = P["sinus_contact_mm"], P["sinus_close_mm"]' in structures


def test_a_threshold_used_wider_than_its_source_is_marked_to_verify():
    """P2-04 (X14, X15): Kim 2008's 0.8 mm, used for any pair of roots at any height in 3D, keeps its source but is
    marked to verify; the fenestration and dehiscence records give the audit's reading of Sun 2015 - each names
    decision Л-5."""
    P = load_params()
    src = P.param("root_proximity_attention_mm").source
    assert src.startswith("verify") and "transferred" in src and "doi:10.1902/jop.2008.070477" in src
    for n in ("root_proximity_attention_mm", "fenestration_min_mm", "dehiscence_cej_margin_mm"):
        assert "P2-04" in P.param(n).note and "Л-5" in P.param(n).note, n
