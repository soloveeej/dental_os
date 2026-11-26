"""Tests of the v0 fixes (phase 2, section 13; R-MIG-01-04, 08-12) and their breakage tests (phase 3).

Each test names the requirement it guards.  The package configuration keeps every parameter pending, so
these tests also check what "pending" means for each kind (R-GEN-03).  The independent review of the stage
mutated the safeguards; the tests marked "BT" are the ones that must fail when a safeguard is removed.
"""

import ast
import copy
import datetime as dt
import importlib.util
import json
import re
import shutil
from pathlib import Path

import numpy as np
import pytest
import SimpleITK as sitk
import yaml

from dentalct import labels as L
from dentalct.analysis import status as ST
from dentalct.analysis.pipeline import planner_export, to_json
from dentalct.ids import StudyIdError, parse_study_id, study_id_from_path
from dentalct.params import ConfigError, Params, check_config, load_params, load_reasons
from dentalct.provenance import ProvenanceError

PKG = Path(__file__).resolve().parents[1]
CONFIGS = PKG / "configs"
SRC = PKG / "src" / "dentalct"
HEX64 = set("0123456789abcdef")

# phase 1, section 7.1 (thresholds of A18) and 7.2 (numbers without a source) -> parameter names
A18 = ["crest_contact_tolerance_mm", "fallback_cej", "bone_levels_mm", "envelope_margin_mm",
       "dehiscence_cej_margin_mm", "dehiscence_below_crest_mm", "fenestration_min_mm", "fenestration_suspect_min_mm",
       "root_proximity_attention_mm", "root_proximity_critical_mm", "black_triangle_risk_mm",
       "black_triangle_high_mm", "implant_canal_margin_mm", "implant_sinus_margin_mm", "tad_min_space_mm",
       "cres_root_fraction_single_root", "cres_root_fraction_multi_root", "resolution_limit_mm"]
SEVENTEEN = ["thin_bone_flag_mm", "airway_mcsa_flag_mm2", "bone_loss_flag_mm", "impacted_depth_mm",
             "canal_contact_mm", "canal_close_mm", "sinus_contact_mm", "sinus_close_mm", "winter_class_deg",
             "pell_gregory_depth_mm", "ridge_width_levels_mm", "implant_min_space_mm", "typical_md_width_mm",
             "tad_borderline_mm", "tad_levels_mm", "typical_crown_height_mm", "cej_enamel_rule", "crest_rule",
             "pdl_gap_max_mm", "root_filling_rule", "periapical_rule", "fusion_crown_margin_mm",
             "fusion_root_above_cej_mm", "crown_root_split_fraction", "airway_trim_fraction"]
# lengths that must never be 0 mm and, as smallest distances or thicknesses, never below the resolution limit
SMALL_DISTANCES = ("thickness_mm", "min_root_distance_mm", "apex_distance_mm", "contact_gap_mm", "crest_to_canal_mm",
                   "crest_to_sinus_floor_mm", "canal_end_to_apex_mm")
SIGNED_LENGTHS = {"tip_to_occlusal_plane_mm", "min_area_level_vs_occlusal_plane_mm", "below_interproximal_crest_mm",
                  "cej_to_crest_mm", "at_height_above_apex_mm", "arc_mm", "upper_minus_lower_furcation_mm",
                  "upper_minus_lower_apical_mm", "closest_to_apex_mm"}
HU_KEYS = {"grey_levels", "enamel", "dentin", "contrast", "inner_mean", "bone_median"}


def _tree(result):
    """(path, node) of the JSON form of a result, without the status maps themselves."""
    for path, node in ST.walk(to_json(result)):
        if path and path[-1] in ("not_assessed", "limited", "verdicts"):
            continue
        yield path, node


# ----------------------------------------------------------------------------------------------
# R-MIG-09 / R-GEN-03: parameters with a status
# ----------------------------------------------------------------------------------------------

def test_every_v0_number_is_a_pending_parameter():
    P = load_params()
    for name in A18 + SEVENTEEN:
        assert name in P, name
    assert {P.param(n).status for n in P} == {"pending"}                       # A39
    assert all(P.param(n).kind in ("verdict", "protective", "model", "technical") for n in P)
    assert all(P.param(n).value == P.param(n).start_value for n in P)


def test_start_values_are_v0_or_the_oq8a_values():
    """v0 numbers, except the three thresholds phase 1 recommended changing from the sources (OQ8 a)."""
    P = load_params()
    assert P["resolution_limit_mm"] == {"voxels": 2, "device_phantom_mm": None, "floor_mm": 0.6}
    assert P.param("resolution_limit_mm").kind == "protective"
    v0 = {"dehiscence_cej_margin_mm": 2.5, "dehiscence_below_crest_mm": 1.5, "fenestration_suspect_min_mm": 1.0,
          "implant_canal_margin_mm": 2.0, "implant_sinus_margin_mm": 1.0, "tad_min_space_mm": 3.0,
          "envelope_margin_mm": 0.5, "cres_root_fraction_single_root": 0.35, "cres_root_fraction_multi_root": 0.25,
          "thin_bone_flag_mm": 0.5, "airway_mcsa_flag_mm2": 80.0, "crest_contact_tolerance_mm": 0.65,
          "bone_levels_mm": [3.0, 6.0, 9.0], "bone_margin_min_run_mm": 1.0}
    oq8a = {"fenestration_min_mm": 2.2, "root_proximity_attention_mm": 0.8, "root_proximity_critical_mm": 0.5,
            "black_triangle_risk_mm": 5.0, "black_triangle_high_mm": 7.0}
    for k, v in {**v0, **oq8a}.items():
        assert P[k] == v, k
    assert P["winter_class_deg"] == {"vertical_max": 10.0, "mesioangular_max": 80.0, "horizontal_max": 100.0}
    for k in oq8a:
        assert "doi:10." in P.param(k).source and "OQ8 a" in P.param(k).note


def test_check_config_passes_on_the_package_configuration():
    """No error; the only warnings are the four pending verdict thresholds below the resolution floor (dental-ct
    audit of 17.11.2026, P2-09, decision Л-4) - any other warning fails."""
    errors, warnings = check_config()
    assert errors == []
    named = sorted(w.split("'")[1] for w in warnings if "is below the resolution floor" in w)
    assert len(named) == len(warnings), warnings
    assert named == ["canal_contact_mm", "root_proximity_critical_mm", "sinus_contact_mm", "thin_bone_flag_mm"]


@pytest.fixture
def config_copy(tmp_path):
    d = tmp_path / "configs"
    shutil.copytree(CONFIGS, d)
    return d


def _edit(path: Path, fn):
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    fn(doc)
    path.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")


def test_check_config_catches_a_parameter_the_code_reads(config_copy):
    _edit(config_copy / "thresholds.yaml", lambda d: d["parameters"].pop("dehiscence_cej_margin_mm"))
    errors, _ = check_config(config_copy)
    assert any("dehiscence_cej_margin_mm" in e and "code reads" in e for e in errors)


def test_check_config_catches_a_record_without_kind_or_with_a_bad_source(config_copy):
    def drop(d):
        d["parameters"]["thin_bone_flag_mm"].pop("kind")
        d["parameters"]["bone_levels_mm"]["source"] = ""
        d["parameters"]["tad_levels_mm"]["source"] = "trust me"
    _edit(config_copy / "thresholds.yaml", drop)
    errors, _ = check_config(config_copy)
    text = "\n".join(errors)
    assert "thin_bone_flag_mm: no 'kind'" in text and "bone_levels_mm: no source" in text
    assert "tad_levels_mm: source must be" in text


def test_check_config_catches_an_approval_without_approver_or_date(config_copy):
    _edit(config_copy / "thresholds.yaml", lambda d: d["parameters"]["envelope_margin_mm"].update(status="approved"))
    errors, _ = check_config(config_copy)
    text = "\n".join(errors)
    assert "approved without approved_by" in text and "approved without approved_at" in text


def test_a_pending_value_cannot_be_changed(config_copy):
    """BT (C6): an edit of a pending value is an unapproved decision - refused by check-config and by every run."""
    _edit(config_copy / "thresholds.yaml", lambda d: d["parameters"]["dehiscence_cej_margin_mm"].update(value=2.0))
    errors, _ = check_config(config_copy)
    assert any("dehiscence_cej_margin_mm: pending, but value" in e for e in errors)
    with pytest.raises(ConfigError):
        load_params(config_copy)


@pytest.mark.parametrize("value", [{"voxels": 0, "device_phantom_mm": None, "floor_mm": 0.0},
                                   {"voxels": 2, "device_phantom_mm": None, "floor_mm": -0.6}])
def test_a_protective_parameter_cannot_be_switched_off(config_copy, value):
    """BT (C6): even approved, a protective parameter keeps every number above 0 (section 2.5)."""
    _edit(config_copy / "thresholds.yaml", lambda d: d["parameters"]["resolution_limit_mm"].update(
        value=value, status="approved", approved_by="x", approved_at="1970-01-02"))
    errors, _ = check_config(config_copy)
    assert any("cannot be switched off" in e for e in errors)


@pytest.mark.parametrize("name, value, softer", [
    ("resolution_limit_mm", {"voxels": 1, "device_phantom_mm": None, "floor_mm": 0.6}, True),
    ("resolution_limit_mm", {"voxels": 2, "device_phantom_mm": None, "floor_mm": 0.4}, True),
    ("resolution_limit_mm", {"voxels": 2, "device_phantom_mm": 0.5, "floor_mm": 0.6}, False),   # adds a bound
    ("resolution_limit_mm", {"voxels": 3, "device_phantom_mm": None, "floor_mm": 0.8}, False),
    ("min_teeth_plane", 4, False), ("below_plane_skip_mm", 6.0, True), ("below_plane_skip_mm", 3.0, False),
    ("fusion_crown_fit_flag_mm", 0.5, True), ("fusion_moved_flag", {"moved_mm": 0.5, "rotated_deg": 3.0}, True),
    ("age_plausible_max_years", 110, True), ("age_plausible_max_years", 90, False),      # 08.11.2026
    ("age_device_rule_min_children", 35, True), ("age_device_rule_min_children", 72, False),  # 09.11.2026
    ("age_device_rule_min_birthday_studies", 9, True), ("age_device_rule_min_birthday_studies", 11, False)])  # 11.11
def test_a_softer_protective_value_needs_a_phase4_validation(config_copy, name, value, softer):
    """Decision of 06.11.2026 (option b): an approved protective value may protect less than its start value, but
    only with the phase-4 validation that supports it (V-<n> of phase4-acceptance.csv) in its source."""
    def approve(source):
        _edit(config_copy / "thresholds.yaml", lambda d: d["parameters"][name].update(
            value=value, status="approved", approved_by="dr-test", approved_at="1970-01-02", source=source))
        return [e for e in check_config(config_copy)[0] if "protects less" in e]
    assert bool(approve("verify")) is softer
    assert approve("V-01") == []


@pytest.mark.parametrize("value, error", [(2, "cannot be below 3"), ({"teeth": 3}, None)])
def test_protective_values_keep_their_shape_and_geometry(config_copy, value, error):
    _edit(config_copy / "thresholds.yaml", lambda d: d["parameters"]["min_teeth_plane"].update(
        value=value, status="approved", approved_by="dr-test", approved_at="1970-01-02", source="V-01"))
    errors, _ = check_config(config_copy)
    assert errors and (error is None or any(error in e for e in errors)), errors
    _edit(config_copy / "thresholds.yaml", lambda d: d["parameters"]["fusion_moved_flag"].update(
        value={"moved_mm": 0.5}, status="approved", approved_by="dr-test", approved_at="1970-01-02"))
    assert any("must keep the fields" in e for e in check_config(config_copy)[0])


@pytest.mark.parametrize("name, kind", [("resolution_limit_mm", "verdict"), ("dehiscence_cej_margin_mm", "technical"),
                                        ("cres_root_fraction_single_root", "technical"), ("canal_contact_mm", "technical"),
                                        ("implant_canal_margin_mm", "technical"), ("envelope_margin_mm", "technical"),
                                        ("bone_levels_mm", "verdict"), ("bone_levels_mm", "protective")])
def test_the_kind_is_bound_to_the_name(config_copy, name, kind):
    _edit(config_copy / "thresholds.yaml", lambda d: d["parameters"][name].update(kind=kind))
    errors, _ = check_config(config_copy)
    assert any(name in e and ("must be kind" in e or "gates a verdict" in e) for e in errors), errors


def test_start_values_are_pinned_to_the_release(config_copy):
    """BT (recheck R1): editing a pending value together with its start value is refused as well - the start values
    belong to the release (``START_VALUES_SHA256``), so a pending protective parameter acts with the shipped one."""
    from dentalct.params import START_VALUES_SHA256, start_values_digest

    recs = yaml.safe_load((CONFIGS / "thresholds.yaml").read_text(encoding="utf-8"))["parameters"]
    assert start_values_digest(recs) == START_VALUES_SHA256, f"start values changed; new pin {start_values_digest(recs)}"
    tiny = {"voxels": 1e-6, "device_phantom_mm": None, "floor_mm": 1e-6}
    _edit(config_copy / "thresholds.yaml",
          lambda d: d["parameters"]["resolution_limit_mm"].update(value=tiny, start_value=tiny))
    errors, _ = check_config(config_copy)
    assert any("start values differ" in e for e in errors)
    with pytest.raises(ConfigError, match="start values differ"):
        load_params(config_copy)


def test_check_config_catches_a_reason_without_both_languages(config_copy):
    _edit(config_copy / "reasons.yaml", lambda d: d["reasons"]["below_resolution"].pop("en"))
    errors, _ = check_config(config_copy)
    assert any("below_resolution" in e and "uk" in e for e in errors)


def _approve_in_text(text: str, name: str, by: str, at: str) -> str:
    """Edit one record of thresholds.yaml by hand, as the README says (unquoted date)."""
    lines = text.splitlines(keepends=True)
    i = lines.index(f"  {name}:\n")
    j = i + 1
    while j < len(lines) and lines[j].startswith("    "):
        j += 1
    block = "".join(lines[i:j])
    for old, new in (("status: pending", "status: approved"), ("approved_by: null", f"approved_by: {by}"),
                     ("approved_at: null", f"approved_at: {at}")):
        assert block.count(old) == 1, (name, old)
        block = block.replace(old, new)
    return "".join(lines[:i]) + block + "".join(lines[j:])


def test_approval_written_as_the_readme_says_works_end_to_end(config_copy, tmp_path, small_phantom):
    """S1: an unquoted date in the YAML (PyYAML reads a date) is accepted and the outputs stay valid JSON."""
    path = config_copy / "thresholds.yaml"
    path.write_text(_approve_in_text(path.read_text(encoding="utf-8"), "envelope_margin_mm", "dr-test", "1970-01-02"),
                    encoding="utf-8")
    assert isinstance(yaml.safe_load(path.read_text(encoding="utf-8"))["parameters"]["envelope_margin_mm"]
                      ["approved_at"], dt.date)
    errors, _ = check_config(config_copy)
    assert errors == []
    P = load_params(config_copy)
    assert P.param("envelope_margin_mm").approved_at == "1970-01-02" and P.enabled("envelope_margin_mm")
    from dentalct.analysis import analyze_case
    from dentalct.io import write_json

    r = analyze_case(small_phantom.hu, small_phantom.labels, "phantom:approval", trust_phantom_id=True, log=lambda *a: None, params=P)
    write_json(tmp_path / "a.json", to_json(r))
    doc = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))
    assert doc["provenance"]["parameters"]["envelope_margin_mm"]["approved_at"] == "1970-01-02"
    assert doc["provenance"]["configs"]["thresholds.yaml"] == P.sha256 != load_params().sha256


def test_kind_of_a_parameter_decides_what_pending_means(analysis):
    P = load_params()
    with pytest.raises(ConfigError):
        P.enabled("resolution_limit_mm")                 # protective: never a verdict switch
    v = P.verdict("dehiscence_cej_margin_mm", "dehiscence_below_crest_mm")
    assert v["status"] == "disabled" and len(v["reasons"]) == 2
    t = analysis["teeth"][11]                            # model kind: the estimate is there and limited
    assert t["center_of_resistance"] and t["limited"]["center_of_resistance"] == \
        ["param_pending:cres_root_fraction_single_root"]


def test_typical_widths_are_one_table():
    """P3-05 (dental-ct audit of 17.11.2026): the arch-order numbering reads the registry's widths - no copy in code."""
    from dentalct import geometry, postprocess

    widths = load_params()["typical_md_width_mm"]
    assert set(widths) == {"upper", "lower"} and all(set(w) == set(range(1, 9)) for w in widths.values())
    assert not hasattr(geometry, "TYPICAL_MD") and not hasattr(postprocess, "TYPICAL_MD")


def test_configs_are_never_taken_from_the_current_folder(tmp_path, monkeypatch):
    from dentalct import params as PR

    (tmp_path / "configs").mkdir()
    shutil.copy(CONFIGS / "thresholds.yaml", tmp_path / "configs" / "thresholds.yaml")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DENTALCT_CONFIG", raising=False)
    monkeypatch.setattr(PR, "SOURCE_TREE", tmp_path / "nowhere")
    monkeypatch.setattr(PR, "INSTALLED", tmp_path / "nowhere")      # an install's own copy (P3-04)
    with pytest.raises(ConfigError):
        PR.config_dir()


# numeric constants of the analysis modules that are codes or structure, not parameters: the 26-neighbourhood, the size
# of a uint8 table, the 8 positions of a quadrant and positions 1-7 of the germ sign (anatomy, not thresholds); the
# sampling numbers of the analysis and the fusion are parameters since the audit of 17.11.2026 (P1-11)
NUMERICS = {
    "teeth.py": {"STRUCT26"},
    "findings.py": {"STRUCT26"},
    "context.py": {"LUT_SIZE"},
    "dentition.py": {"STRUCT26", "POSITIONS"},
}
TRIVIAL = {0.0, 1e-3, 1e-5, 1e-6, 1e-8, 1e-9, 1e-12}    # tolerances (a percent or mm3 -> cm3 says so: review of stage 6)
# "# numeric: <why>" marks a line whose literals are not clinical numbers (unit vector, midpoint, sign, FDI position,
# fewest points for a fit); a marker without its reason does not count (dental-ct audit of 17.11.2026, P1-11)
MARK = re.compile(r"#\s*numeric:\s*\S")


def _analysis_files():
    # the QA modules decide what may be concluded: the same rule for their numbers (rule 3.6, stage 5.0 part 2)
    return sorted((SRC / "analysis").glob("*.py")) + sorted((SRC / "qa").glob("*.py")) + [SRC / "fusion.py"]


def _source(f: Path):
    src = f.read_text(encoding="utf-8").splitlines()
    return src, ast.parse("\n".join(src))


def test_no_unregistered_numbers_in_the_analysis_code():
    """R-MIG-09 (BT-108): no threshold, norm, margin or level in code.  A float inside a function (or a default)
    comes from thresholds.yaml unless its line is marked ``# numeric``; a module-level number must be listed above
    as discretisation.  Integers: see the comparison test and the fixed list below."""
    found = []
    for f in _analysis_files():
        src, tree = _source(f)
        allowed = NUMERICS.get(f.name, set())
        for node in tree.body:                                     # module-level constants
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                value = node.value
                if value is None:
                    continue
                consts = [c for c in ast.walk(value) if isinstance(c, ast.Constant)
                          and isinstance(c.value, (int, float)) and not isinstance(c.value, bool)]
                names = {t.id for t in targets if isinstance(t, ast.Name)} | \
                    {e.id for t in targets if isinstance(t, ast.Tuple) for e in t.elts if isinstance(e, ast.Name)}
                if consts and not names <= allowed:
                    found.append(f"{f.name}:{node.lineno} module constant {sorted(names)}")
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.Lambda)):
                continue
            for c in ast.walk(fn):
                if isinstance(c, ast.Constant) and isinstance(c.value, float) and abs(c.value) not in TRIVIAL \
                        and not MARK.search(src[c.lineno - 1]):
                    found.append(f"{f.name}:{c.lineno} {c.value}")
    assert not found, "numbers outside thresholds.yaml:\n" + "\n".join(sorted(set(found)))


def _alternatives(node):
    """The node, or each branch of a conditional expression and each operand of ``and`` / ``or``: a number behind
    them stands for the value all the same (the second recheck of stage 6, N-d; the author's mutant Nd2 after it - an
    integer threshold behind a conditional expression in a comparison of the analysis went unseen)."""
    if isinstance(node, ast.IfExp):
        yield from _alternatives(node.body)
        yield from _alternatives(node.orelse)
    elif isinstance(node, ast.BoolOp):
        for v in node.values:
            yield from _alternatives(v)
    else:
        yield node


def test_no_unregistered_integer_argument_in_the_analysis_code():
    """An integer default or keyword argument other than 0 and +-1 (iterations of an erosion, of the ICP, points
    sampled) comes from thresholds.yaml unless its line says why it is none (dental-ct audit of 17.11.2026, P1-11)."""
    def counts(node, src):
        return isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) > 1 \
            and not MARK.search(src[node.lineno - 1])

    found = []
    for f in _analysis_files():
        src, tree = _source(f)
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                found += [f"{f.name}:{a.lineno} default {a.value}" for d in
                          [*fn.args.defaults, *[d for d in fn.args.kw_defaults if d is not None]]
                          for a in _alternatives(d) if counts(a, src)]
        found += [f"{f.name}:{a.lineno} {k.arg}={a.value}" for k in ast.walk(tree) if isinstance(k, ast.keyword)
                  for a in _alternatives(k.value) if counts(a, src)]
    assert not found, "integers outside thresholds.yaml:\n" + "\n".join(sorted(set(found)))


def test_no_number_in_a_comparison():
    """A number compared with is a threshold: in the analysis, the fusion and the report it comes from
    thresholds.yaml unless its line is marked (BT, M27: an integer threshold such as ``len(levels) >= 2``)."""
    found = []
    for f in _analysis_files() + [SRC / "report.py"]:
        src, tree = _source(f)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare):
                continue
            for part in [a for p in [node.left, *node.comparators] for a in _alternatives(p)]:
                c = part.operand if isinstance(part, ast.UnaryOp) else part
                if isinstance(c, ast.Constant) and isinstance(c.value, (int, float)) and not isinstance(c.value, bool) \
                        and abs(c.value) > 1e-3 and not MARK.search(src[c.lineno - 1]):
                    found.append(f"{f.name}:{c.lineno} {c.value!r}")
    assert not found, "numbers in comparisons:\n" + "\n".join(found)


# Where v0 had the numbers that moved to thresholds.yaml (phase 1, sections 7.1 and 7.2, and the technical numbers
# found with them), taken from the v0 archive: each may not come back as a literal in that function.  Type-exact
# (1.0 is a float, 80 an int); round() digits and marked lines are not counted.
V0_NUMBERS = {
    "analysis/bone.py": {"dehiscence_fenestration": [2.5, 1.0, 1.5], "envelope": [0.5],
                         "analyse_bone": [2.0, 1.5], "interdental": [5.0, 6.0, 0.5]},
    "analysis/teeth.py": {"crest_heights": [1.0, 0.5, 0.75],
                          "cej_from_enamel": [250.0, 120.0, 6, 3, 8, 1.0, 0.6, 0.3, 0.55, 0.5],
                          "measure_tooth": [1.0, 0.5, 1.5, 0.35, 0.25],
                          "raw_geometry": [30, 0.5, 15, 85, 0.4, 2.0, 0.3, 0.6]},
    "analysis/structures.py": {"relation_to": [0.3, 2.0], "winter_class": [10, 80, 100],
                               "eruption_status": [4.0, 1.0], "implant_sites": [2.0, 1.0, 4.5, 0.3, 3.0, 5.0],
                               "tad_sites": [2.0, 4.0, 6.0, 8.0, 3.0, 0.5], "transverse": [0.75, 0.15, 0.8],
                               "airway": [0.05]},
    "analysis/findings.py": {"collect_flags": [0.5, 1.0, 2.5, 0.3, 80], "root_filling": [1.5, 1.0, 3.0, 0.6],
                             "periapical_lucency": [2.0, 3.5, 5.5, 150, 0.5, 1.0], "restorations": [5.0, 0.25],
                             "inventory": [4], "pulp_info": [1.0]},
    "analysis/frame.py": {"build_jaw_frame": [3, 2.5, 3.0, 75, 4]},
    "analysis/pipeline.py": {"analyze_case": [2.0, 1.0, 4.0, 400.0, 2500.0, 2000.0]},
    "fusion.py": {"cbct_teeth": [0.5, 0.6], "export_scan_frame": [1.0], "fuse_jaw": [0.5, 2.0, 0.3],
                  "initial_by_fdi": [2.5]},
    "report.py": {"tooth_section_png": [0.5], "_thick": [0.5]},
}
# v0 module constants that held such numbers (crest contact, typical crown heights, bone levels, PDL gap, thin
# bone, fusion crown fit)
V0_CONSTANTS = {"analysis/teeth.py": {"CONTACT_MM", "TYPICAL_CROWN"},
                "analysis/bone.py": {"LEVELS_MM", "MAX_PDL_GAP", "THIN_MM", "VERY_THIN_MM"}, "fusion.py": {"QA_MM"}}


def _literals(fn: ast.AST, src: list[str]):
    skip = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "round" and len(node.args) > 1:
            skip.add(id(node.args[1]))                                 # round(x, 2)
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "round" and node.args:
            skip.add(id(node.args[0]))                                 # arr.round(2)
    for c in ast.walk(fn):
        if isinstance(c, ast.Constant) and not isinstance(c.value, bool) and id(c) not in skip \
                and not MARK.search(src[c.lineno - 1]):
            yield c


@pytest.mark.parametrize("rel", sorted(V0_NUMBERS))
def test_the_v0_numbers_are_gone_from_their_functions(rel):
    """BT-108: a fixed list - each number may not come back as a literal where v0 had it."""
    src, tree = _source(SRC / rel)
    fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    back = []
    for name, numbers in V0_NUMBERS[rel].items():
        assert name in fns, f"{rel}: no function {name}"
        for c in _literals(fns[name], src):
            if any(type(c.value) is type(x) and c.value == x for x in numbers):
                back.append(f"{rel}:{c.lineno} {name}: {c.value!r}")
    names = {t.id for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))
             for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)}
    back += [f"{rel}: v0 constant {n} is back" for n in sorted(names & V0_CONSTANTS.get(rel, set()))]
    assert not back, "\n".join(back)


# ----------------------------------------------------------------------------------------------
# R-MIG-08 / R-GEN-06: version, study ID, hashes
# ----------------------------------------------------------------------------------------------

def test_outputs_carry_version_ids_and_hashes(analysis):
    j = to_json(analysis)
    assert j["schema_version"] == "ct_analysis.v0.2" and j["study_id"] == "phantom:main"
    prov = j["provenance"]
    assert prov["software"]["name"] == "dental-ct" and prov["software"]["version"] != "unknown"
    for k in ("image_sha256", "labels_sha256"):
        assert len(prov["inputs"][k]) == 64 and set(prov["inputs"][k]) <= HEX64
    P = load_params()
    assert prov["configs"]["thresholds.yaml"] == P.sha256 and prov["configs"]["reasons.yaml"]
    assert set(prov["parameters"]) == set(P) and prov["parameters"]["envelope_margin_mm"]["status"] == "pending"
    assert prov["mode"] == "clinical" and prov["research_use_only"] is False
    p = to_json(planner_export(analysis))
    assert p["schema_version"] == "planner_export.v1" and p["provenance"] == prov
    assert j["review"]["status"] == p["review"]["status"] == "auto_unreviewed"          # BT (M39)


@pytest.mark.parametrize("path", [("provenance", "inputs", "image_sha256"), ("provenance", "inputs", "labels_sha256"),
                                  ("provenance", "configs"), ("provenance", "parameters"), ("schema_version",)])
def test_export_refuses_without_provenance(analysis, path):
    """BT (R-GEN-06): remove a hash and the planner export refuses."""
    bad = {k: v for k, v in analysis.items()}
    bad["provenance"] = copy.deepcopy(analysis["provenance"])
    node = bad
    for k in path[:-1]:
        node = node[k]
    node.pop(path[-1])
    with pytest.raises(ProvenanceError):
        planner_export(bad)


@pytest.mark.parametrize("source", ["model", "edited_after_model"])
def test_export_refuses_a_model_map_without_the_model_hash(analysis, source):
    bad = {k: v for k, v in analysis.items()}
    bad["provenance"] = copy.deepcopy(analysis["provenance"])
    bad["provenance"].update(labels_source=source, model={"kind": "dentalct", "sha256": None})
    with pytest.raises(ProvenanceError, match="model.sha256"):
        planner_export(bad)
    bad["provenance"]["model"]["sha256"] = "ab" * 32
    planner_export(bad)
    bad["provenance"]["software"] = {"name": "dental-ct", "version": "unknown"}
    with pytest.raises(ProvenanceError, match="software.version"):
        planner_export(bad)


def test_image_hash_survives_a_nifti_round_trip(tmp_path):
    """C2: predict hashes the label map in memory, analyze re-reads it from NIfTI (float32 geometry)."""
    from dentalct.io import write_image
    from dentalct.provenance import image_digest

    c, s = np.cos(np.radians(33.0)), np.sin(np.radians(33.0))
    rotated = [c, 0.0, s, 0.0, 1.0, 0.0, -s, 0.0, c]
    for origin in ((-80.1234, -61.75, 12.6), (-105.4, -120.2, 345.6), (123.456789, -987.654321, 543.21)):
        for direction in ((1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0), (-1.0, 0, 0, 0, -1.0, 0, 0, 0, 1.0), rotated):
            lbl = sitk.GetImageFromArray(np.arange(4000, dtype=np.uint8).reshape(10, 20, 20) % 7)
            lbl.SetSpacing((0.3, 0.3, 0.3))
            lbl.SetOrigin(origin)
            lbl.SetDirection(direction)
            write_image(lbl, tmp_path / "x_labels.nii.gz")
            back = sitk.ReadImage(str(tmp_path / "x_labels.nii.gz"))
            assert image_digest(back) == image_digest(lbl), (origin, direction)
    assert back.GetOrigin() != lbl.GetOrigin()                       # float32 in the file
    arr = sitk.GetArrayFromImage(back)
    arr[0, 0, 0] += 1
    changed = sitk.GetImageFromArray(arr)
    changed.CopyInformation(back)
    assert image_digest(changed) != image_digest(lbl)


def test_second_study_of_a_patient_is_not_merged():
    first = study_id_from_path("Q7K2M9XA_cbct.nii.gz")
    second = study_id_from_path("Q7K2M9XA_cbct2_image.nii.gz")
    assert (first.study_id, second.study_id) == ("Q7K2M9XA_cbct", "Q7K2M9XA_cbct2")
    assert first.patient_pseudo_id == second.patient_pseudo_id == "Q7K2M9XA"
    assert first.file_stem != second.file_stem and first.case_id == second.case_id == "Q7K2M9XA"
    assert study_id_from_path("phantom-demo_labels.nii.gz").study_id == "phantom:demo"
    assert parse_study_id("pub:toothfairy3:P042").kind == "public"


@pytest.mark.parametrize("name", ["Ivanov_2024.nii.gz", "0001.nii.gz", "q7k2m9xa_cbct.nii.gz", "scan.nii",
                                  "12345678_cbct.nii.gz"])           # m7: eight digits read as a card number
def test_raw_file_names_are_refused(name):
    with pytest.raises(StudyIdError):
        study_id_from_path(name)


def test_new_pseudonyms_always_hold_a_capital(monkeypatch):
    """m7: a pseudonym of eight digits would read as a card number - the anonymiser never makes one."""
    from dentalct import anonymize

    draws = iter("12345678" + "1234567A")
    monkeypatch.setattr(anonymize.secrets, "choice", lambda alphabet: next(draws))
    assert anonymize.new_id(set()) == "1234567A"


def test_an_open_dataset_id_may_not_hide_a_clinic_pseudonym():
    with pytest.raises(StudyIdError):
        parse_study_id("pub:toothfairy3:Q7K2M9XA_cbct")


def test_cli_refuses_a_raw_file_name(tmp_path):
    from dentalct.cli import main

    with pytest.raises(SystemExit) as e:
        main(["analyze", "--image", str(tmp_path / "Ivanov_2024.nii.gz"), "--labels", str(tmp_path / "x.nii.gz"),
              "--out", str(tmp_path / "out")])
    assert "anonymiser ID" in str(e.value)


@pytest.fixture(scope="module")
def small_phantom():
    from dentalct.synthetic import PhantomConfig, make_phantom

    return make_phantom(PhantomConfig(spacing=0.6))


def test_cli_analyze_writes_versioned_outputs_named_after_the_study(tmp_path, small_phantom):
    from dentalct.cli import main
    from dentalct.io import write_image

    from dentalct import provenance as PV
    from dentalct.io import read_image, write_json
    from dentalct.qa import orientation as OQ

    img, lbl = tmp_path / "phantom-e2e_cbct.nii.gz", tmp_path / "phantom-e2e_cbct_labels.nii.gz"
    write_image(small_phantom.raw(), img)
    write_image(small_phantom.labels, lbl)
    # what `dentalct phantom` writes with a phantom: the record that lets its left-right be trusted (C4)
    write_json(OQ.phantom_record_path(img), OQ.phantom_record("phantom:e2e_cbct", PV.image_digest(read_image(img)),
                                                              PV.image_digest(read_image(lbl))))
    out = tmp_path / "out"
    assert main(["analyze", "--image", str(img), "--labels", str(lbl), "--out", str(out), "--no-figures"]) == 0
    stem = "phantom-e2e_cbct"
    a = json.loads((out / f"{stem}_analysis.json").read_text(encoding="utf-8"))
    p = json.loads((out / f"{stem}_planner.json").read_text(encoding="utf-8"))
    assert a["study_id"] == p["study_id"] == "phantom:e2e_cbct" and a["study_kind"] == "phantom"
    assert a["provenance"]["inputs"]["image_file_sha256"] and a["provenance"]["labels_source"] == "file"
    assert a["resolution"]["native_voxel_known"] is True             # an anonymised / phantom volume is native
    assert all(v is None for t in p["teeth"].values() for s in ("buccal", "lingual")
               for v in (t["envelope_mm"] or {}).get(s, {}).values())
    html = (out / f"{stem}_report.html").read_text(encoding="utf-8")
    assert "phantom:e2e_cbct" in html and "_cbct.nii.gz" not in html


def test_run_path_keeps_the_model_hash(tmp_path, monkeypatch, small_phantom):
    """C2 (BT): predict -> analyze without torch: the model block and its hash reach the analysis and the
    planner file, and the label map counts as the model's."""
    from dentalct import cli, predict
    from dentalct.io import image_info, write_image

    from dentalct import volmeta
    from dentalct.io import write_json

    ph = small_phantom
    inp = tmp_path / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    # the anonymiser's sidecar (no age data: the image decides) - a clinic volume without one blocks (recheck N2)
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar("ABCDEFGH_cbct", sex="F", age="", days_from_anchor="0",
                                                          tech={}, info=image_info(ph.raw())))
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0      # the doctor looked (R-QA-04)
    sha = "ab" * 32

    class FakeModel:
        index_to_value = np.array(sorted({int(v) for v in np.unique(sitk.GetArrayFromImage(ph.labels))}), dtype=np.uint8)

    def fake_segment(img, model, roi=True, log=print, P=None):
        info = {"model": "model_ct.zip", "model_kind": "dentalct", "folds": ["0"], "model_sha256": sha,
                "device": "cpu", "input": image_info(img), "warnings": []}
        hu, lbl = sitk.Image(ph.hu), sitk.Image(ph.labels)
        for im in (hu, lbl):                       # not float32-exact: the NIfTI round trip changes the bits
            im.SetOrigin((-105.4, -120.2, 345.6))
        return predict.SegResult(hu, lbl, info)

    monkeypatch.setattr(predict, "segment", fake_segment)
    monkeypatch.setattr(cli, "_load_model", lambda a: FakeModel())
    out = tmp_path / "out"
    assert cli.main(["run", str(inp), "--model", "x", "--out", str(out), "--no-figures"]) == 0
    a = json.loads((out / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    p = json.loads((out / "ABCDEFGH_cbct_planner.json").read_text(encoding="utf-8"))
    assert a["provenance"]["labels_source"] == "model" and a["provenance"]["model"]["sha256"] == sha
    assert p["provenance"]["model"]["sha256"] == sha and a["provenance"]["inputs"]["scan_sha256"]
    assert a["study_id"] == "ABCDEFGH_cbct" and a["case_id"] == "ABCDEFGH"
    seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["schema_version"] == "ct_segmentation.v0.2" and seg["provenance"]["model"]["sha256"] == sha
    # the label map corrected after the model (e.g. in 3D Slicer), next to its segmentation.json: the model stays,
    # and the source says the labels were edited (review N08)
    edited = tmp_path / "edited"
    edited.mkdir()
    for k in ("image.nii.gz", "segmentation.json", "orientation.json"):
        shutil.copy(out / f"ABCDEFGH_cbct_{k}", edited / f"ABCDEFGH_cbct_{k}")
    shutil.copy(out / "ABCDEFGH_cbct.json", edited / "ABCDEFGH_cbct.json")       # the sidecar travels with it
    lab = sitk.ReadImage(str(out / "ABCDEFGH_cbct_labels.nii.gz"))
    arr = sitk.GetArrayFromImage(lab)
    arr[tuple(np.argwhere(arr == 11)[0])] = 0
    fixed = sitk.GetImageFromArray(arr)
    fixed.CopyInformation(lab)
    write_image(fixed, edited / "ABCDEFGH_cbct_labels.nii.gz")
    assert cli.main(["analyze", "--image", str(edited / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(edited / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(edited / "out"), "--no-figures"]) == 0
    e = json.loads((edited / "out" / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert e["provenance"]["labels_source"] == "edited_after_model" and e["provenance"]["model"]["sha256"] == sha
    # the same image analysed on its own, without its segmentation.json: the original voxel is unknown (S2)
    other = tmp_path / "copy"
    other.mkdir()
    for k in ("image", "labels"):
        shutil.copy(out / f"ABCDEFGH_cbct_{k}.nii.gz", other / f"ABCDEFGH_cbct_{k}.nii.gz")
    shutil.copy(out / "ABCDEFGH_cbct_orientation.json", other / "ABCDEFGH_cbct_orientation.json")
    shutil.copy(out / "ABCDEFGH_cbct.json", other / "ABCDEFGH_cbct.json")
    assert cli.main(["analyze", "--image", str(other / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(other / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(other / "out"), "--no-figures"]) == 0
    b = json.loads((other / "out" / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert b["resolution"]["native_voxel_known"] is False and b["provenance"]["labels_source"] == "file"
    assert any("dependency:native_voxel" in x["reasons"] for x in ST.limited(b))
    # research mode on a clinic study: no planner file (A35, R-FUS-08)
    assert cli.main(["analyze", "--image", str(other / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(other / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(other / "ruo"), "--no-figures",
                     "--mode", "research", "--native-voxel-mm", "0.6"]) == 0
    assert (other / "ruo" / "ABCDEFGH_cbct_analysis.json").exists()
    assert not (other / "ruo" / "ABCDEFGH_cbct_planner.json").exists()
    c = json.loads((other / "ruo" / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert c["research_use_only"] == "Research use only" and c["resolution"]["native_voxel_known"] is True


# ----------------------------------------------------------------------------------------------
# Verdicts while pending (Q8 a)
# ----------------------------------------------------------------------------------------------

def test_every_verdict_is_disabled_and_empty_while_pending(analysis):
    """BT: whatever the verdict, while its parameters are pending its value is null (catches a verdict given
    anywhere while pending, e.g. TAD suitability, short root, bone loss)."""
    seen, envelopes = set(), 0
    for path, node in _tree(analysis):
        for key, v in (node.get("verdicts") or {}).items():
            seen.add(key)
            assert v["status"] == "disabled" and v["reasons"], (path, key)
            assert node.get(key) is None, (path, key, node.get(key))
        if path and path[-1] == "envelope":
            envelopes += 1
            assert node["verdict"]["status"] == "disabled", path
    assert envelopes > 20
    assert {"proximity", "suitability", "short_root", "bone_loss", "dehiscence", "papilla_risk", "relation",
            "thin_bone", "small_mcsa", "winter", "available_length_mm"} <= seen, seen


def _measurements(result: dict) -> dict:
    """Numeric leaves of the JSON form that are measurements: without verdicts and what is computed from them
    (flags, the planner envelope, the implant limit's companions) and without the provenance."""
    out = {}

    def walk(node, path):
        if isinstance(node, dict):
            skip = set(node.get("verdicts") or {}) | {"verdicts", "flags", "envelope", "provenance", "limited_by",
                                                      "safety_margin_mm"}
            for k, v in node.items():
                if k not in skip:
                    walk(v, path + (str(k),))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, path + (str(i),))
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            out[".".join(path)] = node
    walk(to_json(result), ())
    return out


def test_verdict_parameters_never_change_a_measurement(small_phantom, approved_params):
    """BT (S11; review N07): a verdict parameter decides a verdict only.  Every verdict parameter approved at 1.5
    times its value leaves every measurement as it was (e.g. the bone margin run is not the fenestration size)."""
    from dentalct.analysis import analyze_case

    def scaled(v):
        if isinstance(v, bool) or v is None:
            return v
        if isinstance(v, (int, float)):
            return type(v)(v * 1.5) if isinstance(v, float) else int(round(v * 1.5))
        if isinstance(v, dict):
            return {k: scaled(x) for k, x in v.items()}
        if isinstance(v, list):
            return [scaled(x) for x in v]
        return v

    Q = approved_params
    for n in approved_params:
        if approved_params.param(n).kind == "verdict":
            Q = Q.with_changes(n, value=scaled(approved_params[n]))
    a = analyze_case(small_phantom.hu, small_phantom.labels, "phantom:verdicts", trust_phantom_id=True, log=lambda *x: None,
                     params=approved_params)
    b = analyze_case(small_phantom.hu, small_phantom.labels, "phantom:verdicts", trust_phantom_id=True, log=lambda *x: None, params=Q)
    ma, mb = _measurements(a), _measurements(b)
    assert len(ma) > 300 and set(ma) == set(mb)
    changed = {k: (ma[k], mb[k]) for k in ma if ma[k] != mb[k]}
    assert not changed, list(changed.items())[:5]


def test_not_determined_is_never_turned_into_no(analysis_approved):
    """S3: with the thresholds approved, a distance or a thickness that is not determined gives no verdict."""
    pairs = analysis_approved["pairs"]["root_proximity"]
    undetermined = [p for p in pairs if p["min_root_distance_mm"] is None]
    assert undetermined
    for p in undetermined:
        assert p["verdicts"]["proximity"]["status"] == "enabled"
        assert p["proximity"] is None and "below_resolution" in p["not_assessed"]["proximity"]
    b41 = analysis_approved["teeth"][41]["bone"]
    assert b41["thin_bone"] is None and "below_resolution" in b41["not_assessed"]["thin_bone"]


def test_pell_gregory_needs_the_enamel_cej_of_the_second_molar(analysis_approved, approved_params):
    """BT (M18, R-MIG-02): with the CEJ of 37 estimated the depth class of 38 (not A) is not assessed."""
    from dentalct.analysis import structures as S

    case, frames = analysis_approved["_case"], analysis_approved["_frames"]
    teeth = dict(analysis_approved["teeth"])
    teeth[37] = {**teeth[37], "_cej_estimated": True}
    e = S.eruption_status(case, teeth, frames)[38]
    assert e["pell_gregory_depth"] is None and e["not_assessed"]["pell_gregory_depth"] == ["dependency:cej_37"]
    assert analysis_approved["structures"]["eruption"][38]["pell_gregory_depth"] == "C"


# ----------------------------------------------------------------------------------------------
# R-MIG-01: the movement envelope does not reach the planner
# ----------------------------------------------------------------------------------------------

def test_envelope_null_until_approved_and_reviewed(analysis, analysis_approved):
    for res, why in ((analysis, "param_pending:envelope_margin_mm"), (analysis_approved, "awaiting_review")):
        p = to_json(planner_export(res))
        for f, t in p["teeth"].items():
            env = t["envelope_mm"]
            if env is None:
                continue
            assert all(v is None for s in ("buccal", "lingual") for v in env[s].values()), f
            assert t["not_assessed"]["envelope_mm"] == [why], f
        env = res["teeth"][11]["bone"]["envelope"]
        assert env["verdict"]["status"] == "disabled" and env["verdict"]["reasons"] == [why]


def test_envelope_after_review_never_turns_undetermined_bone_into_zero(phantom, approved_params, analysis_approved):
    from dentalct.analysis import bone as B
    from dentalct.analysis.context import Case

    case = Case(phantom.hu, phantom.labels, params=approved_params)
    t = analysis_approved["teeth"][41]
    levels, apical = t["bone"]["thickness_below_crest"], t["bone"]["thickness_apical"]
    env = B.envelope(case, levels, apical, reviewed=True)
    assert env["verdict"]["status"] == "enabled" and env["margin_mm"] == 0.5
    assert env["buccal"]["cervical"] is None and "below_resolution" in env["buccal"]["not_assessed"]["cervical"]
    lingual = levels["3.0"]["lingual"]["thickness_mm"]
    assert env["lingual"]["cervical"] == pytest.approx(lingual - 0.5, abs=0.01)


# ----------------------------------------------------------------------------------------------
# R-MIG-02: nothing is measured from an estimated CEJ
# ----------------------------------------------------------------------------------------------

def test_estimated_cej_measures_nothing(analysis):
    t = analysis["teeth"][16]                                        # crowned: no enamel to find the CEJ
    assert t["cej"]["method"] != "enamel" and t["cej"]["status"] == "limited"
    assert t["cej"]["reasons"] == ["cej_not_found", "restoration_covers_cej"]
    assert t["cej"]["point"] is not None                              # for the viewer only
    for k in ("root_length_mm", "crown_length_mm", "crown_root_ratio", "cej_to_crest_mm", "bone_support_pct"):
        assert t[k] is None and "cej_not_found" in t["not_assessed"][k], k
    for side, v in t["bone"]["dehiscence_fenestration"].items():
        assert v["margin_below_cej_mm"] is None and v["not_assessed"]["margin_below_cej_mm"] == ["cej_not_found"]
    p = to_json(planner_export(analysis))["teeth"]["16"]
    assert p["cej_method"] != "enamel" and p["cej_status"] == "limited" and p["limited"]["cej"]
    assert p["root_length_mm"] is None and "cej_not_found" in p["not_assessed"]["root_length_mm"]
    good = analysis["teeth"][11]
    assert good["cej"]["method"] == "enamel" and good["root_length_mm"] > 5


# ----------------------------------------------------------------------------------------------
# R-MIG-03 / R-MIG-12 / R-MEAS-02: below the resolution limit - not determined, never 0 mm
# ----------------------------------------------------------------------------------------------

def test_no_zero_and_nothing_below_the_limit_in_the_outputs(analysis):
    """BT (C1, C4): no length leaf is 0 mm, and no smallest distance or thickness is below the limit."""
    limit = analysis["resolution"]["limit_mm"]
    assert limit == pytest.approx(0.8)                                 # 2 x 0.4 mm voxel > 0.6 mm floor
    zero, small, n = [], [], 0
    for path, node in _tree(analysis):
        for k, v in node.items():
            if isinstance(v, list) and str(k).endswith(("_mm", "_mm2", "_mm3")) and k not in SIGNED_LENGTHS:
                nums = [x for x in v if isinstance(x, (int, float)) and not isinstance(x, bool)]
                n += len(nums)
                if any(x == 0 for x in nums):
                    zero.append((path, k))
                continue
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                continue
            if str(k).endswith(("_mm", "_mm2", "_mm3", "_cm3")) and k not in SIGNED_LENGTHS:
                n += 1
                if v == 0:
                    zero.append((path, k))
            if k in SMALL_DISTANCES and v < limit:
                small.append((path, k, v))
        if isinstance(node.get("inter_radicular_mm"), dict):
            small += [(path, k, v) for k, v in node["inter_radicular_mm"].items() if v is not None and v < limit]
    assert n > 500 and not zero and not small, (zero[:5], small[:5])


def test_a_contact_in_bone_or_no_crest_below_it_is_not_assessed(analysis):
    """The full run of stage 6 of the audit of 17.11.2026 (the test above failed): with the symmetric contact the crowns'
    contact of 37 and the third molar below its crest lay in bone and read 0.0 mm; a pair whose walk towards the roots
    meets no bone had no value and no word (v0 too).  Both are not assessed, and so is the papilla's verdict; so is a
    walk that runs through a root before any bone (review of stage 6, M4: 13-12 and 22-23 read 14.8 mm through the
    canine's root once the contact sat at its lower edge); every measured pair stays above 0 and short of the walk's
    end.  Since the recheck of stage 6 (N1) a pair's crowns are the teeth above their CEJ, and crowns a measured gap
    apart have no contact: the impacted 38's crown and 37's are 3.4 mm apart (2.6 mm before, when a crown was the tooth
    above its crest, and the walk from that place started in bone), so 37-38 has no contact (no_contact); a contact in
    bone has its own map (test_audit_17_11_places.py)."""
    inter = {tuple(p["pair"]): p for p in to_json(analysis)["pairs"]["interdental"]}
    for pair, why in (((37, 38), "no_contact"), ((13, 12), "walk_in_root"), ((22, 23), "walk_in_root")):
        p = inter[pair]
        assert p["contact_to_crest_mm"] is None and p["not_assessed"]["contact_to_crest_mm"] == [why], (pair, p)
        assert p["papilla_risk"] is None and "papilla_risk" in p["verdicts"], pair       # its record kept (M3)
        assert p["not_assessed"]["papilla_risk"] == ["dependency:contact_to_crest_mm"], pair
    measured = [p["contact_to_crest_mm"] for p in inter.values() if p.get("contact_to_crest_mm") is not None]
    walk = load_params()["interdental_crest_search"]
    assert len(measured) >= 15 and min(measured) > 0, measured
    assert max(measured) < walk["walk_mm"] - walk["walk_step_mm"], measured


def test_the_raw_thickness_profile_stays_internal(analysis):
    """BT (C1): the raw thickness profile (0.0 = no bone on the ray) only feeds the dehiscence rule.  The output
    carries no list of raw numbers per side - each thickness it reports went through the resolution check."""
    leaked = []
    for path, node in _tree(analysis):
        for side in ("buccal", "lingual", "mesial", "distal"):
            v = node.get(side)
            if isinstance(v, list) and any(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
                leaked.append(".".join(map(str, path)) + "." + side)
    assert not leaked, leaked[:5]


def test_bone_margin_and_fenestration_on_a_drawn_profile(approved_params):
    """S11 (review N07): the bone margin is the first covered run of ``bone_margin_min_run_mm`` (1 mm), not of the
    fenestration size; a gap below it with bone again further down is a fenestration, suspected from 1 mm."""
    from dentalct.analysis.bone import dehiscence_fenestration

    case = _tiny_case(5)
    case.params = approved_params                                     # before the resolution is first read
    cej_t = 10.0
    buccal = [0.0, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0] + [1.0] * 10        # raw thickness every 0.5 mm below the CEJ
    prof = {"height_mm": [cej_t - 0.5 - 0.5 * i for i in range(len(buccal))], "buccal": buccal,
            "lingual": [1.0] * len(buccal)}
    out = dehiscence_fenestration(case, prof, cej_t, False)
    b = out["buccal"]
    assert b["margin_below_cej_mm"] == 1.5                           # a 1.5 mm island of bone is the margin
    assert b["fenestrations"] == [{"from_below_cej_mm": 3.0, "to_below_cej_mm": 3.5, "length_mm": 1.0,
                                   "class": "suspected"}]
    assert out["lingual"]["margin_below_cej_mm"] == 0.5 and out["lingual"]["fenestrations"] == []


def test_small_distances_are_written_only_through_the_resolution_check():
    """BT (C4): a smallest distance, thickness or depth to a structure is set only by ``status.distance``, which
    applies the resolution limit - never assigned directly (as v0 did for the sinus floor and the canal end)."""
    keys = set(SMALL_DISTANCES)
    found = []
    for f in sorted((SRC / "analysis").glob("*.py")):
        src, tree = _source(f)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) and t.slice.value in keys \
                            and not (isinstance(node.value, ast.Constant) and node.value.value is None):
                        found.append(f"{f.name}:{node.lineno} {t.slice.value}")
    assert not found, "\n".join(found)


def test_crest_to_canal_is_the_depth_to_the_canal(phantom, analysis):
    """S4 (M03): the depth along the implant column from the crest to the coronal edge of the canal - not the
    smallest distance along the column, which is about 0 by construction."""
    s46 = {s["fdi"]: s for s in analysis["structures"]["implant_sites"]}[46]
    truth = phantom.truth["edentulous_site"]
    assert s46["crest_to_canal_mm"] == pytest.approx(truth["crest_z"] - truth["canal_top_z"], abs=1.5)
    assert "suspicion" not in s46 and "crest_to_canal_mm" not in (s46.get("not_assessed") or {})


def test_implant_limits_wait_for_the_margin(analysis, analysis_approved):
    """BT (M07): which structure limits the implant length, and the margin used, depend on the pending margin -
    not given while it is pending; given once it is approved."""
    checked = 0
    for s in analysis["structures"]["implant_sites"]:
        if "available_length_mm" in (s.get("verdicts") or {}):
            checked += 1
            assert s["available_length_mm"] is None and s["limited_by"] is None and s["safety_margin_mm"] is None, \
                s["fdi"]
    assert checked
    s46 = {s["fdi"]: s for s in analysis_approved["structures"]["implant_sites"]}[46]
    assert s46["limited_by"] in ("canal", "end of bone") and s46["available_length_mm"] is not None


def _tiny_case(gap_vox: int, spacing: float = 0.3, structure: int = 12, plate_vox: int | None = None):
    """Two boxes along x: tooth 11 and, ``gap_vox`` voxels further (centre to centre), ``structure``; or a
    bone plate of ``plate_vox`` voxels right next to the tooth."""
    from dentalct.analysis.context import Case

    lab = np.zeros((20, 20, 40), dtype=np.uint8)                      # z, y, x
    lab[5:15, 5:15, 5:12] = 11
    if plate_vox is not None:
        lab[5:15, 5:15, 12:12 + plate_vox] = L.MANDIBLE
    else:
        lab[5:15, 5:15, 11 + gap_vox: 11 + gap_vox + 6] = structure
    lbl = sitk.GetImageFromArray(lab)
    lbl.SetSpacing((spacing,) * 3)
    img = sitk.GetImageFromArray(np.zeros(lab.shape, dtype=np.float32))
    img.CopyInformation(lbl)
    return Case(img, lbl)


def _tooth(f):
    return {"fdi": f, "apex": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "_crest_t": None}


@pytest.mark.parametrize("gap_vox, expected", [(5, 1.5), (3, 0.9)])
def test_root_distance_is_as_measured(gap_vox, expected):
    """BT-19: centre-to-centre distance without subtracting a voxel (v0 gave expected - 0.3)."""
    from dentalct.analysis.teeth import root_proximity

    r = root_proximity(_tiny_case(gap_vox), _tooth(11), _tooth(12))
    assert r["min_root_distance_mm"] == pytest.approx(expected, abs=1e-6)
    assert "suspicion" not in r and r["verdicts"]["proximity"]["status"] == "disabled"


def test_root_distance_below_the_limit_is_a_possible_contact():
    from dentalct.analysis.teeth import root_proximity

    r = root_proximity(_tiny_case(1), _tooth(11), _tooth(12))           # touching voxels: 0.3 mm < 0.6 mm
    assert r["min_root_distance_mm"] is None and r["suspicion"] == ST.POSSIBLE_CONTACT
    assert r["not_assessed"]["min_root_distance_mm"] == ["below_resolution", "param_pending:resolution_limit_mm"]


@pytest.mark.parametrize("gap_vox, expected", [(4, 1.2), (1, None)])
def test_root_to_canal_distance(gap_vox, expected):
    from dentalct.analysis.structures import relation_to

    case = _tiny_case(gap_vox, structure=L.CANAL_LEFT)
    t = {"fdi": 11, "apex": list(case.to_world(np.array([[10, 10, 11]]))[0]), "axis": [0.0, 0.0, 1.0],
         "_crest_t": None}
    r = relation_to(case, t, [L.CANAL_LEFT], "canal")
    assert r["min_root_distance_mm"] == (pytest.approx(expected) if expected else None)
    assert r["relation"] is None and r["verdicts"]["relation"]["status"] == "disabled"
    if expected is None:
        assert r["suspicion"] == ST.POSSIBLE_CONTACT and r["apex_distance_mm"] is None
    else:
        # the apex sits on a voxel centre: its distance is exact too (BT, M14: v0 subtracted half a voxel)
        assert r["apex_distance_mm"] == pytest.approx(expected)


def test_tad_distance_is_as_measured(analysis):
    """BT (M15): the inter-radicular distance of a TAD level equals the raw closest distance between the two
    root slices - no voxel subtracted."""
    import numpy as np
    from scipy.spatial import cKDTree

    from dentalct.geometry import unit

    case = analysis["_case"]
    slab = case.P["structure_sampling"]["tad_slab_half_mm"]
    site = next(s for s in analysis["structures"]["tad_sites"] if s["inter_radicular_mm"].get("4") is not None)
    a, b = site["pair"]
    idd = next(p for p in analysis["pairs"]["interdental"] if p["pair"] == [a, b])
    ta, tb = analysis["teeth"][a], analysis["teeth"][b]
    axis = unit(np.array(ta["axis"]) + np.array(tb["axis"]))
    q = np.array(idd["contact_point"]) - axis * float(idd["contact_to_crest_mm"]) - axis * 4.0
    Pa, Pb = case.tooth_points(a), case.tooth_points(b)
    sa, sb = Pa[np.abs((Pa - q) @ axis) <= slab], Pb[np.abs((Pb - q) @ axis) <= slab]
    raw = float(cKDTree(sb).query(sa)[0].min())
    assert site["inter_radicular_mm"]["4"] == pytest.approx(round(raw, 1), abs=1e-9)
    for s in analysis["structures"]["tad_sites"]:                   # level reasons only under not_assessed
        assert not [k for k in s if str(k).startswith("inter_radicular_mm.")], s["pair"]


def test_crown_contact_gap_is_as_measured(analysis):
    """BT (M16): a measured crown gap equals the raw centre distance (diastema-sized gaps exist in the phantom
    only as undetermined contacts, so the exact value is checked on a tiny case)."""
    from dentalct.analysis.bone import interdental
    from dentalct.analysis.frame import JawFrame

    case = _tiny_case(5)
    fr = JawFrame("upper", np.zeros(3), np.array([0.0, 0.0, 1.0]), np.array([1.0, 0.0, 0.0]),
                  np.array([0.0, 1.0, 0.0]), None, 0.0, [11, 12, 13], 0.0)
    r = interdental(case, {**_tooth(11), "_crest_t": None}, _tooth(12), fr)
    assert r["contact_gap_mm"] == pytest.approx(1.5) and r["space_mm"] == pytest.approx(1.5)
    r1 = interdental(_tiny_case(1), _tooth(11), _tooth(12), fr)
    assert r1["contact_gap_mm"] is None and "below_resolution" in r1["not_assessed"]["contact_gap_mm"]


@pytest.mark.parametrize("plate_vox, determined", [(1, False), (5, True)])
def test_thin_plate_is_not_determined(plate_vox, determined):
    """Thin-plate phantom: a 0.3 mm plate is below the limit, a 1.5 mm one is measured."""
    from dentalct.analysis.bone import _ray

    case = _tiny_case(0, plate_vox=plate_vox)
    start = case.to_world(np.array([[10, 10, 9]]))[0]
    raw = _ray(case, start, np.array([1.0, 0.0, 0.0]), 11)
    entry = {}
    ST.distance(entry, "thickness_mm", raw["thickness_mm"], case.res)
    if determined:
        assert entry["thickness_mm"] == pytest.approx(plate_vox * 0.3, abs=0.1)
    else:
        assert entry["thickness_mm"] is None and "below_resolution" in entry["not_assessed"]["thickness_mm"]


def test_resolution_limit_takes_the_coarser_voxel():
    P = load_params()
    assert ST.resolution(P, 0.2, native_voxel_mm=0.2).limit_mm == pytest.approx(0.6)       # floor
    assert ST.resolution(P, 0.3, native_voxel_mm=0.4).limit_mm == pytest.approx(0.8)
    assert ST.resolution(P, 0.2, native_voxel_mm=0.2).reasons == ("below_resolution", "param_pending:resolution_limit_mm")
    assert not ST.resolution(P, 0.3).native_known


def test_unknown_native_voxel_limits_every_measured_distance():
    """S2: with the original voxel unknown the limit may be too low, so a measured value is limited."""
    case = _tiny_case(5)
    case.native_voxel_mm = None
    entry = {}
    ST.distance(entry, "d", 1.5, case.res)
    assert entry["d"] == 1.5 and entry["limited"]["d"] == ["dependency:native_voxel"]


def test_a_tooth_deep_below_the_plane_gets_no_bone(analysis):
    """BT (M33): the protective below_plane_skip_mm keeps the bone envelope away from an impacted tooth."""
    t = analysis["teeth"][38]
    assert t.get("bone") is None and "dependency:tip_to_occlusal_plane_mm" in t["not_assessed"]["bone"]
    assert "param_pending:below_plane_skip_mm" in t["not_assessed"]["bone"]


def test_a_borrowed_occlusal_plane_limits_the_tooth(phantom):
    """S7: a jaw with too few teeth borrows the opposing plane; its frame-dependent values are limited.  Two lower
    teeth whose crowns touch (31-32: the crowns of 41 and 31 are 0.8 mm apart on the phantom, no contact - the recheck
    of stage 6, N1)."""
    from dentalct.analysis import analyze_case

    arr = sitk.GetArrayFromImage(phantom.labels).copy()
    for f in L.PERMANENT_FDI:
        if L.jaw_of(f) == "lower" and f not in (31, 32):
            arr[arr == f] = 0
    arr[arr == L.PHARYNX] = 0
    lbl = sitk.GetImageFromArray(arr)
    lbl.CopyInformation(phantom.labels)
    r = analyze_case(phantom.hu, lbl, "phantom:fewteeth", trust_phantom_id=True, log=lambda *a: None)
    assert r["frames"]["lower"] is None
    why = ["dependency:frame_lower", "param_pending:min_teeth_plane"]
    t = r["teeth"][31]
    assert t["frame_borrowed"] and t["limited"]["angulation_deg"] == why
    # recheck R3: values of the pair computed with that plane are limited as well
    idd = next(d for d in r["pairs"]["interdental"] if set(d["pair"]) == {31, 32})
    assert idd["contact_to_crest_mm"] is not None and idd["limited"]["contact_to_crest_mm"] == why
    par = next(p for p in r["pairs"]["parallelism"] if set(p["pair"]) == {31, 32})
    assert par["limited"]["md_angle_difference_deg"] == why
    # m9: a jaw with too few teeth lists no missing teeth and says why; no pharynx - the airway is not assessed
    assert r["inventory"]["not_assessed"] == {"missing_lower": ["dependency:teeth_lower"]}
    assert r["structures"]["airway"] is None and r["structures"]["not_assessed"]["airway"] == ["no_class:pharynx"]


# ----------------------------------------------------------------------------------------------
# R-MIG-04 / R-GEN-10: experimental signs only in research mode
# ----------------------------------------------------------------------------------------------

def test_root_filling_from_an_estimated_cej_is_limited():
    """BT (m14): a root filling is told from a crown restoration at the CEJ; from an estimated CEJ the class and
    the extent are limited (the phantom has no root filling, so a tiny case)."""
    from dentalct.analysis.context import Case
    from dentalct.analysis.findings import root_filling

    lab = np.zeros((60, 20, 20), dtype=np.uint8)                     # z, y, x; 0.3 mm voxels
    lab[5:55, 5:15, 5:15] = 11
    hu = np.where(lab == 11, 1500.0, 0.0).astype(np.float32)
    hu[10:30, 9:11, 9:11] = 3000.0                                   # dense material in the root core
    lbl = sitk.GetImageFromArray(lab)
    lbl.SetSpacing((0.3, 0.3, 0.3))
    img = sitk.GetImageFromArray(hu)
    img.CopyInformation(lbl)
    case = Case(img, lbl)
    t = {"fdi": 11, "apex": [3.0, 3.0, 1.5], "axis": [0.0, 0.0, 1.0], "length_mm": 15.0, "_cej_t": 9.0}
    enamel = root_filling(case, {**t, "_cej_estimated": False})
    assert enamel["kind"] == "root canal filling suspected" and "limited" not in enamel
    assert enamel["closest_to_apex_mm"] == pytest.approx(1.5)
    estimated = root_filling(case, {**t, "_cej_estimated": True})
    assert estimated["kind"] == enamel["kind"] and estimated["limited"]["kind"] == ["cej_not_found"]
    # recheck R6: the apical end is a signed height - past the (mean) apex it is negative, near it not determined
    past = root_filling(case, {**t, "apex": [3.0, 3.0, 4.5], "_cej_estimated": False})
    assert past["closest_to_apex_mm"] == pytest.approx(-1.5) and past["beyond_mean_apex"] is True
    near = root_filling(case, {**t, "apex": [3.0, 3.0, 2.85], "_cej_estimated": False})
    assert near["closest_to_apex_mm"] is None and "below_resolution" in near["not_assessed"]["closest_to_apex_mm"]


def test_clinical_mode_has_no_experimental_signs(analysis):
    assert analysis["mode"] == "clinical" and "research_use_only" not in analysis
    assert all("periapical" not in t for t in analysis["teeth"].values())
    assert not {f["code"] for f in analysis["flags"]} & {"periapical_lucency", "no_pulp"}
    assert analysis["not_assessed"] == {"periapical_lucency": ["research_only"], "pulp_visibility": ["research_only"]}


def test_the_periapical_sign_is_never_computed_or_flagged_in_clinical_mode(small_phantom, monkeypatch):
    """BT (M19, M20): the phantom triggers no periapical sign, so the guard is tested directly."""
    from dentalct.analysis import analyze_case
    from dentalct.analysis import findings as FD

    def boom(*a, **k):
        raise AssertionError("periapical_lucency ran in clinical mode")
    monkeypatch.setattr(FD, "periapical_lucency", boom)
    r = analyze_case(small_phantom.hu, small_phantom.labels, "phantom:clin", trust_phantom_id=True, log=lambda *a: None)
    fake = {**r, "teeth": {**r["teeth"], 11: {**r["teeth"][11], "periapical": {"relative_drop": 0.9}}}}
    assert not [f for f in FD.collect_flags(fake) if f["code"] == "periapical_lucency"]
    fake["mode"] = "research"
    assert [f for f in FD.collect_flags(fake) if f["code"] == "periapical_lucency"]


def test_pulp_visibility_only_in_research_mode():
    """C5: in clinical mode a tooth without segmented pulp gets no volume and no "detected"."""
    from dentalct.analysis import analyze_case
    from dentalct.synthetic import PhantomConfig, make_phantom

    ph = make_phantom(PhantomConfig(spacing=0.8, pulp_labels=True))
    arr = sitk.GetArrayFromImage(ph.labels).copy()
    arr[arr == 121] = 21
    lbl = sitk.GetImageFromArray(arr)
    lbl.CopyInformation(ph.labels)
    c = analyze_case(ph.hu, lbl, "phantom:pulp", trust_phantom_id=True, log=lambda *a: None)
    p21, p11 = c["teeth"][21]["pulp"], c["teeth"][11]["pulp"]
    assert "detected" not in p21 and p21["volume_mm3"] is None and p21["not_assessed"]["volume_mm3"] == ["research_only"]
    assert p11["volume_mm3"] > 0 and "detected" not in p11
    r = analyze_case(ph.hu, lbl, "phantom:pulp", trust_phantom_id=True, log=lambda *a: None, mode="research")
    assert r["teeth"][21]["pulp"]["detected"] is False and r["teeth"][11]["pulp"]["detected"] is True
    assert r["teeth"][21]["pulp"]["not_assessed"]["volume_mm3"] == ["below_resolution"]


def test_removed_option_is_refused(phantom):
    from dentalct.analysis import analyze_case

    with pytest.raises(ValueError, match="research"):
        analyze_case(phantom.hu, phantom.labels, "X", options={"experimental": True}, log=lambda *a: None)


def test_no_grey_values_are_reported(analysis, analysis_approved):
    """R-QA-16 (S10): no HU or pseudo-HU leaves in the outputs."""
    for res in (analysis, analysis_approved):
        keys = {k for _, node in _tree(res) for k in node}
        assert not keys & HU_KEYS, keys & HU_KEYS


# ----------------------------------------------------------------------------------------------
# R-MIG-11: airway
# ----------------------------------------------------------------------------------------------

def test_airway_flag_disabled_and_method_recorded(analysis, analysis_approved):
    aw = analysis["structures"]["airway"]
    assert aw["method"] == {"kind": "segmentation_class", "grey_threshold": None}
    assert aw["small_mcsa"] is None and aw["verdicts"]["small_mcsa"]["status"] == "disabled"
    assert aw["trim_fraction"] == load_params()["airway_trim_fraction"]
    assert analysis_approved["structures"]["airway"]["verdicts"]["small_mcsa"]["status"] == "enabled"


# ----------------------------------------------------------------------------------------------
# Reasons
# ----------------------------------------------------------------------------------------------

def test_reasons_yaml_matches_the_schema_dictionary():
    spec = importlib.util.spec_from_file_location("reasons_py", PKG / "tools" / "schemas" / "reasons.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    R = load_reasons()
    assert set(R.texts) == set(mod.REASONS)
    for code, (_, req, uk, en) in mod.REASONS.items():
        assert (R.texts[code]["uk"], R.texts[code]["en"], R.texts[code]["requirement"]) == (uk, en, req), code


def test_every_reason_in_the_outputs_is_in_the_vocabulary(analysis, analysis_approved):
    R = load_reasons()
    for res in (analysis, analysis_approved):
        codes = ST.reason_codes(to_json(res))
        assert codes and all(R.valid(c) for c in codes), sorted(c for c in codes if not R.valid(c))
    assert "ЕЦМ" in R.text("cej_not_found")
    assert "запас до кортикальної пластинки" in R.text("param_pending:envelope_margin_mm", params=load_params())
    # what follows a prefix code reads as words in the report, and every one in the outputs has its label
    assert R.text("dependency:cej_37") == "не оцінено (залежить від «ЕЦМ зуба 37»)"
    for res in (analysis, analysis_approved):
        for c in ST.reason_codes(to_json(res)):
            head, _, suffix = c.partition(":")
            if head in ("dependency", "no_class"):
                assert R.label(suffix) and R.label(suffix, "en"), c
    for c in ("dependency:frame_lower", "dependency:native_voxel", "no_class:pharynx", "dependency:teeth_lower"):
        assert R.label(c.partition(":")[2]), c


def test_a_limiting_reason_reads_as_a_limitation():
    """Recheck R11: a value that is given with a caveat is not called "не оцінено" in the «Обмежено» table."""
    R = load_reasons()
    assert R.text("dependency:frame_lower", limited=True) == \
        "обмежено (залежить від «площина нижньої щелепи (взято площину верхньої)»)"
    assert R.text("cej_not_found", limited=True) == "обмежено (ЕЦМ не знайдено)"
    assert R.text("cej_not_found") == "не визначено (ЕЦМ не знайдено)"
    assert R.text("dependency:native_voxel", "en", limited=True) == "limited (depends on 'voxel of the scan (unknown)')"
    assert R.text("truncated", limited=True) == R.text("truncated")


# ----------------------------------------------------------------------------------------------
# R-MIG-10: report
# ----------------------------------------------------------------------------------------------

def test_report_has_sides_scale_statuses_and_versions(analysis, tmp_path, monkeypatch):
    import matplotlib.figure

    from dentalct.report import build_report

    drawn = []
    real = matplotlib.figure.Figure.savefig

    def spy(fig, *a, **k):
        texts = [t.get_text() for ax in fig.axes for t in ax.texts] + [ax.get_title() for ax in fig.axes]
        bars = [ln for ax in fig.axes for ln in ax.lines if len(ln.get_xdata()) == 2
                and abs(float(ln.get_xdata()[1]) - float(ln.get_xdata()[0])) == pytest.approx(5.0)
                and float(ln.get_ydata()[0]) == float(ln.get_ydata()[1])]
        drawn.append(texts + ["<bar>"] * len(bars))
        return real(fig, *a, **k)
    monkeypatch.setattr(matplotlib.figure.Figure, "savefig", spy)
    html = build_report(analysis, tmp_path / "r.html", figures=True, max_figures=3).read_text(encoding="utf-8")
    # every section image draws the 5 mm scale bar and the patient's side (BT, M22, M23; R-REP-06)
    assert len(drawn) == 3
    for texts in drawn:
        assert "5 мм" in texts and "<bar>" in texts and any("сторона пацієнта" in x for x in texts), texts
    captions = html.count("<figcaption class='fig-meta'>")
    assert captions == 3 and html.count("сторона пацієнта · лінійка 5 мм") == captions
    assert "R — права сторона пацієнта" in html and "ліва сторона пацієнта — L" in html
    # not assessed: the count, and every place of every not-assessed value in the table (R-REP-04; BT, M37)
    items = ST.not_assessed(analysis)
    assert "id='not-assessed'" in html and f"Значень без оцінки — {len(items)} " in html
    table = html.split("class='na-table'")[1].split("</table>")[0]
    for it in items:
        assert (it["where"] or "увесь знімок") in table, it
    assert "не визначено (нижче межі роздільності)" in table and "ЕЦМ не знайдено" in table
    assert "лише для дослідження" in table                           # periapical and pulp: research only
    lim = html.split("class='lim-table'")[1].split("</table>")[0]   # recheck R11: limited reads as limited
    assert "<td>" in lim and "не оцінено" not in lim and "не визначено" not in lim
    # disabled checks, versions and status (R-REP-05)
    assert "id='disabled'" in html and "дегісценція" in html
    assert "ct_analysis.v0.2" in html and analysis["provenance"]["configs"]["thresholds.yaml"][:12] in html
    assert "auto_unreviewed" in html and "Версія звіту" in html
    assert ">нпл<" not in html                                       # C3: the unerupted class is a pending verdict


def test_report_marks_research_mode(tmp_path):
    from dentalct.analysis import analyze_case
    from dentalct.report import build_report
    from dentalct.synthetic import PhantomConfig, make_phantom

    ph = make_phantom(PhantomConfig(spacing=0.8))
    r = analyze_case(ph.hu, ph.labels, "phantom:ruo", trust_phantom_id=True, log=lambda *a: None, mode="research")
    html = build_report(r, tmp_path / "r.html", figures=False).read_text(encoding="utf-8")
    assert "Research use only" in html
    assert to_json(planner_export(r))["research_use_only"] == "Research use only"


def test_params_variants_keep_the_original():
    P = load_params()
    Q = P.with_changes("envelope_margin_mm", status="approved", approved_by="x", approved_at="1970-01-01")
    assert P.param("envelope_margin_mm").status == "pending" and Q.enabled("envelope_margin_mm")
    assert Q.sha256 != P.sha256 and isinstance(Q, Params)
