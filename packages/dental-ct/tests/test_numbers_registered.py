"""Every number that decides a result is a parameter of configs/thresholds.yaml (dental-ct audit of 17.11.2026, P1-11).

The analysis, the QA and the fusion have their own test (test_v0_fixes.py: no unregistered number, no number in a
comparison).  The same rules hold here for every other module of src/dentalct:

* a module-level number is a code, a format or a discretisation listed below by name, with its reason;
* a float inside a function, a number compared with, and an integer default or keyword argument (other than 0 and
  +-1, its sign read: iterations, points sampled, a floor) is read from the registry - unless its line says
  ``# numeric: <why>`` (a unit, a format, a definition, a sign; a marker without its reason does not count);
* a module that makes no result is named below with its reason, and so is a function that only draws.

Since the review of stage 6 (S3) and its recheck (N2), over every module but the exempt ones, the analysis included,
an integer other than 0 and +-1 inside a function says why on its line as a slice's bound or step, as an operand of
arithmetic - 2 aside only as a divisor (a half) or an exponent (a square); an FDI code (``q * 10 + p``), a unit factor
and a divisor alike say why -, given to a name (``k = 3``; the author's mutant S3b) or held in a collection: a dict's
key or value, a list's, a tuple's or a set's element, a subscript's index aside (``{..., L.MANDIBLE: 300}``; the
recheck's R2).  A conditional expression's branches are read where it stands (``(2 if vox else 0) * vox``; the second
recheck's S3o2).  So does a number in a class's body (a trainer's epochs); 100 and 1000 are no tolerance either (a
percent or a unit factor says so).
Not read: positional arguments of calls, a subscript's index and a returned number.  The recheck's pass and the
author's over them found decimals, shapes, axes, formats, label and FDI codes, exit codes and the definitions of
statistics (a median, a 95th percentile); the one scope among them - the implant sites' ``range(1, 8)`` - is now
``tooth_scope``, like the occlusal plane's and the germ sign's 7, which stood behind markers.

The audit's own pass over the code (section 8.2) found these numbers outside the registry: the post-processing, the
grey-scale step, the orientation check, the prediction's crop and slabs, the surfaces, the metrics, the selection of a
DICOM series, the training import and split - now parameters (see configs/thresholds.yaml) - and the trainer's, which
runs inside nnU-Net and records its numbers with the run (model.json, ``training``)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "dentalct"
MARK = re.compile(r"#\s*numeric:\s*\S")            # the marker with its reason
FORMATS = {"indent"}                                  # keyword arguments that only format (JSON indentation)
TRIVIAL = {0.0, 1e-3, 1e-5, 1e-6, 1e-8, 1e-9, 1e-12}    # tolerances (review of stage 6, S3: 100 and 1000 were too)

# test_v0_fixes.py holds these to the stricter rules of the analysis
ANALYSIS = sorted((SRC / "analysis").glob("*.py")) + sorted((SRC / "qa").glob("*.py")) + [SRC / "fusion.py"]
# modules whose numbers decide no clinical or training result
EXEMPT = {
    "synthetic.py": "the phantom generator: its numbers are the synthetic anatomy of test data and dry runs",
    "fetch.py": "the dataset download: retries, timeouts and sizes of the transfer",
    "labels.py": "label codes, FDI numbers and colour tables: codes, not parameters",
}
# module-level constants that hold numbers: name -> why the number is no parameter
CONSTANTS = {
    "datasets.py": {"SOURCES": "dataset facts: each source's licence and its authors' raw flip axes",
                    "DEFAULT_IDS": "dataset IDs (codes)", "LPS_AXIS": "the array axes of LPS",
                    "HASH_SLAB_VOXELS": "the piece the hash reads at a time: the digest is the same for any piece",
                    "_INT16": "the int16 range of the hash"},
    "deface.py": {"LABEL_VALUES": "the label values of the face mask (codes)"},
    "anonymize.py": {"INT_CHECK_SLICES": "the slices the integer check reads at a time: the answer is the same for any"},
    "nnunet/trainers.py": {"LR_ARRAY_AXIS": "the x axis of a (z, y, x) LPS array",
                           "nnUNetTrainer_DentalNoLR.default_epochs": "the trainer's: recorded in model.json (training: "
                                                                       "num_epochs)",
                           "BUDGET_EPOCHS_TIMED": "the trainer's: recorded in model.json (training)",
                           "FT_EPOCHS": "the trainer's: recorded in model.json (training)",
                           "FT_LR": "the trainer's: recorded in model.json (training)",
                           "INIT_MATCH_MIN": "the trainer's: recorded in model.json (training)"},
    "params.py": {"SOURCE_TREE": "the path from params.py to the source tree",
                  "STRICTER": "the direction each protective parameter protects in (a sign)",
                  "HARD_MIN": "a plane needs three crown tips (geometry)"},
    "postprocess.py": {"STRUCT26": "the 26-neighbourhood"},
    "provenance.py": {"DIRECTION_DECIMALS": "the precision NIfTI keeps a direction in (the hash's)"},
    "report.py": {"SCALE_BAR_MM": "the length of the figures' scale bar", "REPORT_VERSION": "a version number"},
    "volmeta.py": {"ADULT_YEARS": "the AS form of R-ANON-01 (months below 18 years): a requirement's format; the "
                                  "dentition rule's adult age is dentition_adult_age_years"},
}
# functions that only draw: their numbers place lines, text and colours on a figure
DRAWING = {"report.py": {"tooth_section_png", "odontogram_svg"}}


def _modules() -> list[Path]:
    skip = {p.resolve() for p in ANALYSIS}
    return sorted(p for p in SRC.rglob("*.py") if p.resolve() not in skip and "schemas" not in p.parts
                  and p.relative_to(SRC).as_posix() not in EXEMPT)


def _drawing_lines(rel: str, tree: ast.AST) -> set[int]:
    out: set[int] = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name in DRAWING.get(rel, set()):
            out |= set(range(fn.lineno, fn.end_lineno + 1))
    return out


def _numbers(node) -> list:
    return [c.value for c in ast.walk(node) if isinstance(c, ast.Constant) and isinstance(c.value, (int, float))
            and not isinstance(c.value, bool)]


def test_the_lists_name_real_things():
    """No stale entry: every exempt module, listed constant and drawing function exists."""
    for rel in EXEMPT:
        assert (SRC / rel).is_file(), rel
    for rel, names in CONSTANTS.items():
        tree = ast.parse((SRC / rel).read_text(encoding="utf-8"))
        defined = {e.id for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))
                   for t in (n.targets if isinstance(n, ast.Assign) else [n.target])
                   for e in ([t] if isinstance(t, ast.Name) else getattr(t, "elts", [])) if isinstance(e, ast.Name)}
        defined |= {f"{c.name}.{n}" for c in tree.body if isinstance(c, ast.ClassDef) for n in _class_names(c)}
        assert set(names) <= defined, (rel, sorted(set(names) - defined))
    for rel, names in DRAWING.items():
        tree = ast.parse((SRC / rel).read_text(encoding="utf-8"))
        assert names <= {f.name for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)}, rel


def _module_findings(rel: str, text: str) -> list[str]:
    """One module's unregistered, unmarked numbers under the rules of the first bullets above: module-level constants,
    floats inside functions, numbers compared with, integer defaults and keyword arguments."""
    src = text.splitlines()
    tree = ast.parse("\n".join(src))
    allowed = CONSTANTS.get(rel, {})
    drawing = _drawing_lines(rel, tree)
    found = []
    for node in tree.body:                                          # module-level constants
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and _numbers(node.value):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {t.id for t in targets if isinstance(t, ast.Name)} | \
                {e.id for t in targets if isinstance(t, ast.Tuple) for e in t.elts if isinstance(e, ast.Name)}
            if not names <= set(allowed) and not MARK.search(src[node.lineno - 1]):
                found.append(f"{rel}:{node.lineno} module constant {sorted(names)}")
    for fn in ast.walk(tree):                                       # floats inside functions
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        for c in ast.walk(fn):
            if isinstance(c, ast.Constant) and isinstance(c.value, float) and abs(c.value) not in TRIVIAL \
                    and c.lineno not in drawing and not MARK.search(src[c.lineno - 1]):
                found.append(f"{rel}:{c.lineno} {c.value!r}")
    for node in ast.walk(tree):                                     # numbers compared with
        if not isinstance(node, ast.Compare):
            continue
        for c in [a for part in [node.left, *node.comparators] for a in _alternatives(part)]:
            c = c.operand if isinstance(c, ast.UnaryOp) else c
            if isinstance(c, ast.Constant) and isinstance(c.value, (int, float)) and not isinstance(c.value, bool) \
                    and abs(c.value) > 1e-3 and abs(c.value) != 1 and c.lineno not in drawing \
                    and not MARK.search(src[c.lineno - 1]):
                found.append(f"{rel}:{c.lineno} compared with {c.value!r}")
    for fn in ast.walk(tree):                                       # integer defaults
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for d in [*fn.args.defaults, *[d for d in fn.args.kw_defaults if d is not None]]:
                found += [f"{rel}:{line} default {value!r}" for line, value in _flagged(d, drawing, src)]
    for k in ast.walk(tree):                                        # integer keyword arguments
        if isinstance(k, ast.keyword) and k.arg not in FORMATS:
            found += [f"{rel}:{line} {k.arg}={value!r}" for line, value in _flagged(k.value, drawing, src)]
    return found


def test_no_unregistered_number_in_any_module():
    found = [x for f in _modules() for x in _module_findings(f.relative_to(SRC).as_posix(),
                                                              f.read_text(encoding="utf-8"))]
    assert not found, "numbers outside configs/thresholds.yaml:\n" + "\n".join(sorted(set(found)))


def _class_names(cls: ast.ClassDef) -> set[str]:
    return {t.id for n in cls.body if isinstance(n, (ast.Assign, ast.AnnAssign))
            for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)}


def _int(node) -> tuple[int, int] | None:
    """An integer literal with its sign (``-3`` is a unary minus on 3; recheck of stage 6, N2): its line and value."""
    sign = 1
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        sign, node = (-1 if isinstance(node.op, ast.USub) else 1), node.operand
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.lineno, sign * node.value
    return None


def _alternatives(node):
    """The node, or each branch of a conditional expression (second recheck of stage 6, N-d) and each operand of
    ``and`` / ``or`` (``k or 5``: the number stands in for the other operand all the same; the author's mutants after
    that recheck)."""
    if isinstance(node, ast.IfExp):
        yield from _alternatives(node.body)
        yield from _alternatives(node.orelse)
    elif isinstance(node, ast.BoolOp):
        for v in node.values:
            yield from _alternatives(v)
    else:
        yield node


def _flagged(node, drawing: set[int], src: list[str]) -> list[tuple[int, int]]:
    """The integer literals ``node`` stands for - itself, or a conditional expression's branches - other than 0 and
    +-1, their sign read, on lines that neither draw nor say why: ``(line, value)`` each."""
    out = []
    for alt in _alternatives(node):
        c = _int(alt)
        if c is not None and abs(c[1]) > 1 and c[0] not in drawing and not MARK.search(src[c[0] - 1]):
            out.append(c)
    return out


def _integer_findings(rel: str, text: str) -> list[str]:
    """One module's unmarked integers inside functions - in slices, arithmetic, assignments and collections - and the
    numbers of its classes' bodies, under the rules since the review of stage 6 above."""
    src = text.splitlines()
    tree = ast.parse("\n".join(src))
    drawing = _drawing_lines(rel, tree)
    found = []
    indices = {id(n.slice) for n in ast.walk(tree) if isinstance(n, ast.Subscript)}      # x[:, 2]: an index
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        for n in ast.walk(fn):
            if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and n.value is not None:
                found += [f"{rel}:{line} assigned {value!r}"                   # given to a name (k = 3)
                          for line, value in _flagged(n.value, drawing, src)]
            items = [k for k in n.keys if k is not None] + n.values if isinstance(n, ast.Dict) else \
                n.elts if isinstance(n, (ast.List, ast.Tuple, ast.Set)) and id(n) not in indices else []
            found += [f"{rel}:{line} in a collection {value!r}" for v in items
                      for line, value in _flagged(v, drawing, src)]
    for n in ast.walk(tree):
        if isinstance(n, ast.Slice):
            found += [f"{rel}:{c.lineno} slice {c.value!r}" for part in (n.lower, n.upper, n.step) if part is not None
                      for c in ast.walk(part) if isinstance(c, ast.Constant) and _counts(c, drawing, src)]
        elif isinstance(n, ast.BinOp):
            for side in (n.left, n.right):
                # 2 is a half as a divisor, a square as an exponent; anywhere else it says why (recheck, S3o1)
                found += [f"{rel}:{line} arithmetic {value!r}" for line, value in _flagged(side, drawing, src)
                          if not (side is n.right and isinstance(n.op, (ast.Div, ast.Pow)) and value == 2)]
        elif isinstance(n, ast.ClassDef):
            allowed = CONSTANTS.get(rel, {})
            for b in n.body:                                # 0 and +-1: an identity's defaults (scale 1, offset 0)
                if isinstance(b, (ast.Assign, ast.AnnAssign)) and b.value is not None and \
                        [v for v in _numbers(b.value) if abs(v) not in (0, 1)]:
                    targets = b.targets if isinstance(b, ast.Assign) else [b.target]
                    names = {f"{n.name}.{t.id}" for t in targets if isinstance(t, ast.Name)}
                    if not names <= set(allowed) and not MARK.search(src[b.lineno - 1]):
                        found.append(f"{rel}:{b.lineno} class constant {sorted(names)}")
    return found


def test_no_unmarked_integer_in_slices_arithmetic_or_class_bodies():
    """Review of stage 6, S3 (its mutants R1-R3, R5): the rules above saw no integer in a slice (``[:50]`` files read,
    ``[:10]`` teeth), in arithmetic (``// 5`` for a registered divisor) or in a class's body (a trainer's 1000 epochs);
    nor (the author's mutant S3b, round 2) an integer given to a name inside a function (``k = 3`` for a registered
    corner); nor (its recheck, N2: R2, S3o1) one held in a collection (``{**island_cutoffs(P), L.MANDIBLE: 300}``) or
    a 2 that is no half or square (``2 * vox`` for the registered resolution voxels - eleven registered integers are
    2).  Every module of src/dentalct but the exempt ones, the analysis too; a drawing function's lines are not read."""
    found = [x for f in sorted(p for p in SRC.rglob("*.py") if "schemas" not in p.parts
                               and p.relative_to(SRC).as_posix() not in EXEMPT)
             for x in _integer_findings(f.relative_to(SRC).as_posix(), f.read_text(encoding="utf-8"))]
    assert not found, "numbers outside configs/thresholds.yaml:\n" + "\n".join(sorted(set(found)))


def test_the_rules_see_what_slipped_past_them_in_the_recheck_of_stage_6():
    """Recheck of stage 6, N2(b): a number in a collection inside a function (its mutant R2), a 2 that is no half or
    square (S3o1: ``2 * vox``) and a negative integer as a keyword argument or a default went unseen; its second
    recheck, N-d: so did a conditional expression's branches (S3o2: ``(2 if vox else 0) * vox``) and a dict's keys,
    and - the author's mutants after it - the operands of ``and`` / ``or``.  The rules read them now; a half, a square,
    a subscript's index and a marked line stay unread."""
    code = """
def f(P, vox, x, k=-3):
    cut = {**island_cutoffs(P), L.MANDIBLE: 300}
    limit = 2 * vox
    n = 2
    mid = len(x) // 2
    shift = x - 2
    y = sample(x, cval=-1000)
    keep = [11, 21]
    guarded = (2 if vox else 0) * vox
    table = {300: x, 1: x}
    m = 3 if x else 1
    if x > (4 if vox else 1):
        pass
    if len(x) < (k or 5):
        pass
    j = vox or 6
    half, square, column, item = x / 2, x ** 2, x[:, 2], x[2]
    return {"a": 2}, (3, 3), 3 * x  # numeric: a marked line says why
"""
    found = sorted(x.removeprefix("probe.py:") for x in _integer_findings("probe.py", code)
                   + _module_findings("probe.py", code))
    assert found == ["10 arithmetic 2", "11 in a collection 300", "12 assigned 3", "13 compared with 4",
                     "15 compared with 5", "17 assigned 6", "2 default -3", "3 in a collection 300", "4 arithmetic 2", "5 assigned 2", "6 arithmetic 2",
                     "7 arithmetic 2", "8 cval=-1000", "9 in a collection 11", "9 in a collection 21"]


def _counts(node, drawing: set[int], src: list[str]) -> bool:
    """An integer literal other than 0 and +-1, its sign read, on a line that neither draws nor says why it is no
    parameter."""
    c = _int(node)
    return c is not None and abs(c[1]) > 1 and c[0] not in drawing and not MARK.search(src[c[0] - 1])


def test_the_moved_numbers_are_parameters():
    """The numbers of the audit's section 8.2 are parameters with a kind and a status, the canals' island cut-off, the
    numbering checks and the enamel vote protective (a smaller cut-off and tolerance, a larger vote protect more), and
    no copy of a registered value is left in code (P3-05)."""
    from dentalct import geometry, postprocess
    from dentalct.params import PROTECTIVE, STRICTER, load_params

    P = load_params()
    technical = ("postprocess_island_min_mm3", "postprocess_loose_pulp_max_mm3", "postprocess_tooth_pieces_examined_max",
                 "postprocess_tooth_split", "postprocess_arch_numbering", "plane_fit_refit", "arch_curve_sampling",
                 "intensity_standardisation", "intensity_landmarks", "fov_padding", "orientation_enamel_sampling",
                 "training_grid", "training_import", "training_set_vote", "training_split", "prediction_crop",
                 "prediction_memory", "prediction_slabs", "prediction_tiles", "surface_meshes", "evaluation_metrics",
                 "dicom_volume_series", "volume_sanity_warnings",
                 # the analysis' and the fusion's own sampling (section 8.2, its last rows)
                 "bone_rays", "bone_cross_section", "bone_profile", "interdental_crest_search", "structure_sampling",
                 "restoration_detection", "mask_inside_fraction", "tooth_sampling", "fusion_registration",
                 "fusion_meshes",
                 # integers a second pass found as arguments (stage 6): points sampled, iterations
                 "postprocess_sampling", "orientation_centroid_points",
                 # scopes by FDI position the review of stage 6 found (S3)
                 "tooth_scope", "numbering_order_scope", "orientation_ap_teeth")
    for n in technical:
        assert P.param(n).kind == "technical" and P.param(n).status == "pending", n
    for n, keys in {"fusion_registration": ("icp_iterations", "icp_min_pairs", "gate_median_factor",
                                            "crown_target_vertices_min"),
                    "fusion_meshes": ("crown_ring_voxels",), "grey_reference": ("core_erosion_voxels",),
                    "fov_padding": ("slices_sampled", "corner_voxels"), "axis_definition": ("root_piece_min_voxels",),
                    "crest_rule": ("run_known_share",),
                    # the fewest points, samples and slices behind a "fewest" marker before the review of stage 6 (S3)
                    "periapical_rule": ("min_inner_voxels", "min_shell_voxels"), "bone_cross_section": ("min_points",),
                    "bone_profile": ("min_known_samples",), "tooth_sampling": ("min_bin_samples", "min_grey_points"),
                    "cej_enamel_rule": ("min_window_bins",),
                    "structure_sampling": ("tad_min_root_points", "airway_min_slices"),
                    # the scopes and the grid's tolerance its recheck found as literals (N2)
                    "tooth_scope": ("sinus_from_position", "canal_from_position", "tad_pair_from_position",
                                    "occlusal_plane_to_position", "implant_site_to_position", "germ_to_position"),
                    "training_grid": ("spacing_mm", "resample_below_factor", "inference_rtol")}.items():
        assert set(keys) <= set(P[n]), (n, sorted(set(keys) - set(P[n])))
    assert {"postprocess_canal_island_min_mm3", "numbering_checks", "orientation_enamel_vote"} <= PROTECTIVE
    assert STRICTER["postprocess_canal_island_min_mm3"] == STRICTER["numbering_checks"] == -1
    assert STRICTER["orientation_enamel_vote"] == 1
    for name in ("MIN_MM3", "PULP_MIN_MM3", "LOOSE_PULP_MAX_MM3", "TOOTH_PIECE_MIN_MM3", "TYPICAL_MD"):
        assert not hasattr(postprocess, name), name
    assert not hasattr(geometry, "TYPICAL_MD") and not hasattr(geometry, "TYPICAL_VOLUME")
    from dentalct import fusion
    from dentalct.analysis import bone, context, findings, structures, teeth

    gone = {bone: ("RAY_STEP", "RAY_LEN", "SLAB_MM", "GRID_MM", "MIN_LEVEL_ABOVE_APEX_MM", "PROFILE_STEP_MM",
                   "CONTACT_WALK_MM", "PAIR_PAD_MM"),
            structures: ("SEGMENT_HALF_MM", "SITE_SEARCH_MM", "DEPTH_MAX_MM", "IMPLANT_PROBE_MM", "TAD_SLAB_MM",
                         "TRANSVERSE_RAY_MM"),
            teeth: ("PROFILE_STEP_MM", "CROWN_PAD_MM", "SURFACE_PAD_MM", "PAIR_PAD_MM", "RATIO_MIN_ROOT_MM"),
            context: ("INSIDE",), findings: ("RING_ITER", "CORE_EROSION", "BOX_PAD_MM"),
            fusion: ("ICP_COARSE_MM", "ICP_KEEP_FINE", "SCAN_POINTS_JAW", "MESH_FACES", "VOTE_POINTS", "RANK_TOL_MM",
                     "ICP_NORMAL_COS", "ICP_INLIER_MM")}
    for mod, names in gone.items():
        assert not [n for n in names if hasattr(mod, n)], mod.__name__
    # the grey reference everyone falls back on is the registry's (P3-05; the review of stage 6, R7: copies of its numbers
    # were left in datasets.py and predict.py, and the float rule did not see them)
    from dentalct.preprocess import default_reference

    s = P["intensity_standardisation"]
    moved = P.with_changes("intensity_standardisation", value={**s, "reference_air_hu": -900.0, "reference_soft_hu": 50.0})
    assert default_reference(moved) == {"air": -900.0, "soft": 50.0}


def test_the_scopes_its_recheck_found_are_read():
    """Recheck of stage 6, N2(a): the teeth the occlusal plane goes through and the missing teeth an implant site is
    sought for are ``tooth_scope``'s - positions 1-7, third molars (often out of the plane) left out; another value
    moves them (the germ sign's scope: test_dentition.py).  A lower jaw whose crown tips lie in one plane."""
    import numpy as np
    import SimpleITK as sitk

    from dentalct import labels as L
    from dentalct.analysis.context import Case
    from dentalct.analysis.frame import build_jaw_frame
    from dentalct.analysis.structures import implant_sites
    from dentalct.params import load_params

    P = load_params()
    P8 = P.with_changes("tooth_scope", value={**P["tooth_scope"], "occlusal_plane_to_position": 8,
                                              "implant_site_to_position": 8})
    geo = {}
    for q, sign in ((4, -1.0), (3, 1.0)):                   # LPS: the patient's left is +x
        for p in range(1, 9):
            x = sign * (2.0 + 4.5 * (p - 1))
            tip = np.array([x, 0.04 * x * x, 0.0])
            geo[q * 10 + p] = {"crown_tip": tip, "crown_center": tip - np.array([0.0, 0.0, 2.0]), "centroid": tip}
    assert not {38, 48} & set(build_jaw_frame("lower", geo, P).tips_used)
    assert {38, 48} <= set(build_jaw_frame("lower", geo, P8).tips_used)
    # 38 and 48 missing: no site for them under the registry's scope, one each when it reaches position 8
    present = {f: g for f, g in geo.items() if L.position(f) <= 7}
    teeth = {f: {"fdi": f, "crown_center": g["crown_center"].tolist()} for f, g in present.items()}
    arr = np.zeros((8, 8, 8), np.uint8)
    arr[:4] = L.MANDIBLE
    lab, hu = sitk.GetImageFromArray(arr), sitk.GetImageFromArray(np.where(arr > 0, 1200.0, 0.0).astype(np.float32))

    def sites(params):
        case = Case(hu, lab, "probe", params=params)
        return sorted(e["fdi"] for e in implant_sites(case, teeth, {"lower": build_jaw_frame("lower", present, params)}))
    assert sites(P) == [] and sites(P8) == [38, 48]


def test_a_float_volume_is_stored_as_integers_only_when_every_slice_holds_integers():
    """Review of stage 6, S3: the storage type was decided from about eight sampled slices - a volume whose other slices
    held fractions was cast to int16 and rounded.  Every slice is read now (a few at a time)."""
    import numpy as np
    import SimpleITK as sitk

    from dentalct.anonymize import _to_storage_type

    arr = np.zeros((40, 6, 6), np.float32)
    arr[:, 2, 2] = 300.0
    whole = sitk.GetImageFromArray(arr)
    assert _to_storage_type(whole).GetPixelID() == sitk.sitkInt16
    arr[3, 1, 1] = 0.5                                    # slice 3: no multiple of 40 // 8, which the sample read
    assert _to_storage_type(sitk.GetImageFromArray(arr)).GetPixelID() == sitk.sitkFloat32


def test_a_dicom_export_is_refused_however_many_other_files_come_first(tmp_path):
    """Review of stage 6, S3: predict refused a folder with a DICOM file only when it was among the first 50 files."""
    import pytest

    from dentalct.cli import _refuse_dicom

    for i in range(60):
        (tmp_path / f"note_{i:02d}.txt").write_text("x", encoding="utf-8")
    _refuse_dicom(tmp_path)                               # no DICOM: nothing to refuse
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "slice.dcm").write_bytes(b"\0" * 200)
    with pytest.raises(SystemExit, match="DICOM export"):
        _refuse_dicom(tmp_path)
