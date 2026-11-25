"""Every number that decides a result is a parameter of configs/thresholds.yaml (dental-ct audit of 17.11.2026, P1-11).

The analysis, the QA and the fusion have their own test (test_v0_fixes.py: no unregistered number, no number in a
comparison).  The same rules hold here for every other module of src/dentalct:

* a module-level number is a code, a format or a discretisation listed below by name, with its reason;
* a float inside a function, a number compared with, and an integer default or keyword argument (other than 0 and
  1: iterations, points sampled, a floor) is read from the registry - unless its line says ``# numeric: <why>`` (a
  unit, a format, a definition, a sign; a marker without its reason does not count);
* a module that makes no result is named below with its reason, and so is a function that only draws.

Positional integers and integer arithmetic are not checked: an FDI code (``q * 10 + p``) and a factor look the same to
the syntax tree. The audit's pass and the reviews read them (the ICP gate's factor, the crest rule's share of measured
bins and the root pieces' floor of voxels are parameters since stage 6).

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
TRIVIAL = {0.0, 1e-3, 1e-5, 1e-6, 1e-8, 1e-9, 1e-12, 100.0, 1000.0}    # tolerances, percent, unit factors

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
    "nnunet/trainers.py": {"LR_ARRAY_AXIS": "the x axis of a (z, y, x) LPS array",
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
DRAWING = {"report.py": {"tooth_section_png"}}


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
        assert set(names) <= defined, (rel, sorted(set(names) - defined))
    for rel, names in DRAWING.items():
        tree = ast.parse((SRC / rel).read_text(encoding="utf-8"))
        assert names <= {f.name for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)}, rel


def test_no_unregistered_number_in_any_module():
    found = []
    for f in _modules():
        rel = f.relative_to(SRC).as_posix()
        src = f.read_text(encoding="utf-8").splitlines()
        tree = ast.parse("\n".join(src))
        allowed = CONSTANTS.get(rel, {})
        drawing = _drawing_lines(rel, tree)
        for node in tree.body:                                      # module-level constants
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and _numbers(node.value):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names = {t.id for t in targets if isinstance(t, ast.Name)} | \
                    {e.id for t in targets if isinstance(t, ast.Tuple) for e in t.elts if isinstance(e, ast.Name)}
                if not names <= set(allowed) and not MARK.search(src[node.lineno - 1]):
                    found.append(f"{rel}:{node.lineno} module constant {sorted(names)}")
        for fn in ast.walk(tree):                                   # floats inside functions
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            for c in ast.walk(fn):
                if isinstance(c, ast.Constant) and isinstance(c.value, float) and abs(c.value) not in TRIVIAL \
                        and c.lineno not in drawing and not MARK.search(src[c.lineno - 1]):
                    found.append(f"{rel}:{c.lineno} {c.value!r}")
        for node in ast.walk(tree):                                 # numbers compared with
            if not isinstance(node, ast.Compare):
                continue
            for part in [node.left, *node.comparators]:
                c = part.operand if isinstance(part, ast.UnaryOp) else part
                if isinstance(c, ast.Constant) and isinstance(c.value, (int, float)) and not isinstance(c.value, bool) \
                        and abs(c.value) > 1e-3 and abs(c.value) != 1 and c.lineno not in drawing \
                        and not MARK.search(src[c.lineno - 1]):
                    found.append(f"{rel}:{c.lineno} compared with {c.value!r}")
        for fn in ast.walk(tree):                                   # integer defaults
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                for d in [*fn.args.defaults, *[d for d in fn.args.kw_defaults if d is not None]]:
                    if _counts(d, drawing, src):
                        found.append(f"{rel}:{d.lineno} default {d.value!r}")
        for k in ast.walk(tree):                                    # integer keyword arguments
            if isinstance(k, ast.keyword) and k.arg not in FORMATS and _counts(k.value, drawing, src):
                found.append(f"{rel}:{k.value.lineno} {k.arg}={k.value.value!r}")
    assert not found, "numbers outside configs/thresholds.yaml:\n" + "\n".join(sorted(set(found)))


def _counts(node, drawing: set[int], src: list[str]) -> bool:
    """An integer literal other than 0 and +-1 on a line that neither draws nor says why it is no parameter."""
    return isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) > 1 \
        and node.lineno not in drawing and not MARK.search(src[node.lineno - 1])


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
                 "postprocess_sampling", "orientation_centroid_points")
    for n in technical:
        assert P.param(n).kind == "technical" and P.param(n).status == "pending", n
    for n, keys in {"fusion_registration": ("icp_iterations", "icp_min_pairs", "gate_median_factor",
                                            "crown_target_vertices_min"),
                    "fusion_meshes": ("crown_ring_voxels",), "grey_reference": ("core_erosion_voxels",),
                    "fov_padding": ("slices_sampled",), "axis_definition": ("root_piece_min_voxels",),
                    "crest_rule": ("run_known_share",)}.items():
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
