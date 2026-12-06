"""Contracts between dental-case and the six modules it reads (platform requirements PLT-ADP-01…03).

dental-case never imports a module; it reads their output files. These repository tests hold its copies and
fixtures to the modules as they are now:
  * the module schemas dental-case keeps are byte-equal to the modules' own;
  * the modules' own examples are accepted, and the fixtures copied from them are still byte-equal to them;
  * outputs the modules write now with their own commands (dental-ct, dental-ceph) and pipeline (dental-seg,
    with the stand-in network of tests/test_seg_ct_fusion.py) are accepted with the same format as the committed
    fixtures, including the dental-seg refusal of a declared mixed dentition;
  * every review status dental-ct's code writes has a display status (dental-ct v0.2 outputs have no schema);
  * the commands dental-case's orchestrator builds use only options the modules have, the dental-ct commands that
    take a mode are the ones it adds `--mode research` to, and the scan names it gives dental-seg are scan ids
    dental-seg takes;
  * the axis meanings dental-case gives dental-seg's canonical arch frame agree with dental-seg's verified side table;
  * the results of dental-ct's verdicts its findings contract names as flagged are those dental-ct's own flags select
    (Д-199, Д-214);
  * what dental-case says dental-ct's pulp values are (lens 6: its volume, the end of the visible canal) is what its
    phantom with the pulp labelled holds, computed from the label map alone (R6-10, Д-247);
  * what dental-case says dental-ct's angle of a third molar against its second molar is (lens 7: its sign positive
    mesially) is what dental-ct's own Winter classes read (Д-258);
  * dental-face (phase 4): its two result schemas are copied byte for byte; what its own commands write now - the
    scan results with their surfaces, a registration with the teeth and one between two states - is accepted, each
    surface is one the platform takes, and each number the platform reads of a fit is the one the file holds; the
    orchestrator runs no dental-face command (a registration needs pairs picked by a person), and the commands the
    queue names are dental-face's own.
A failure here means a module changed a contract: dental-case is updated in its own commit (`case:`), never the
module from here (brief, section 0, rule 7).
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "packages" / "dental-case"
COPIES = CASE / "src" / "dentalcase" / "module_schemas"
ORIGINALS = {
    "dental-seg/dental-seg-2.0.schema.json": "packages/dental-seg/src/dentalseg/schemas/dental-seg-2.0.schema.json",
    "dental-ceph/ceph.schema.json": "packages/dental-ceph/src/dentalceph/schema/ceph.schema.json",
    "dental-tmj-mri/tmj_findings.schema.json": "packages/dental-tmj-mri/src/tmjmri/schemas/tmj_findings.schema.json",
    "dental-tmj-mri/tmj_flags.schema.json": "packages/dental-tmj-mri/src/tmjmri/schemas/tmj_flags.schema.json",
    "dental-photo/photo-analysis-result.schema.json": "packages/dental-photo/schemas/photo-analysis-result.schema.json",
    "dental-face/face_scan.v1.schema.json": "packages/dental-face/src/dentalface/schemas/face_scan.v1.schema.json",
    "dental-face/face_registration.v1.schema.json":
        "packages/dental-face/src/dentalface/schemas/face_registration.v1.schema.json",
}
EXAMPLES = {
    "dental-seg": sorted((ROOT / "packages/dental-seg/tests/data/schema/valid").glob("*.json")),
    "dental-tmj-mri": [ROOT / "packages/dental-tmj-mri/examples/tmj_findings.synthetic.json",
                       ROOT / "packages/dental-tmj-mri/examples/tmj_flags.synthetic.json"],
    "dental-photo": sorted((ROOT / "packages/dental-photo/schemas/examples").glob("*.json")),
}
COPIED = {"dental-seg": ROOT / "packages/dental-seg/tests/data/schema/valid",
          "dental-tmj-mri": ROOT / "packages/dental-tmj-mri/examples",
          "dental-photo": ROOT / "packages/dental-photo/schemas/examples"}


def adapters():
    from dentalcase import adapters as A
    return A


def test_every_module_schema_copy_is_byte_equal_to_the_modules_own():
    assert sorted(str(p.relative_to(COPIES)) for p in COPIES.rglob("*.json")) == sorted(ORIGINALS)
    for copy, original in ORIGINALS.items():
        assert (COPIES / copy).read_bytes() == (ROOT / original).read_bytes(), copy


@pytest.mark.parametrize("module,path", [(m, p) for m, ps in EXAMPLES.items() for p in ps],
                         ids=lambda x: x if isinstance(x, str) else x.name)
def test_the_modules_own_examples_are_accepted(module, path):
    r = adapters().read(module, path)
    if module == "dental-seg" and json.loads(path.read_text())["schema"] != "dental-seg/2.0":
        # dental-seg's occlusion and longitudinal documents: not read by the platform in phase 1a
        assert r.rejection["code"] == "unknown_format", (path.name, r.rejection)
        return
    assert r.accepted, (path.name, r.rejection)


def test_the_fixtures_copied_from_module_examples_are_still_the_examples():
    index = json.loads((CASE / "tests/data/modules/fixtures.json").read_text())["files"]
    copied = [e for e in index if e["how"].startswith("copy of the module's")]
    assert copied
    for e in copied:
        name = e["file"].rsplit("/", 1)[1]
        assert (CASE / "tests/data/modules" / e["file"]).read_bytes() == (COPIED[e["module"]] / name).read_bytes(), name


def test_the_mri_words_the_platform_carries_are_the_modules_own():
    """dental-tmj-mri writes its red-flags notice in its report, not in its findings: the platform carries the words
    of the module's report glossary (dental-case Д-63, the review of 01.12)."""
    glossary = yaml.safe_load((ROOT / "packages/dental-tmj-mri/src/tmjmri/report/glossary.yaml").read_text(
        encoding="utf-8"))
    entry = glossary["entries"]["ui.red_flags_not_assessed"]
    assert {"uk": entry["uk"], "en": entry["en"]} == adapters().TMJ_RED_FLAGS_NOT_ASSESSED


def test_every_review_status_dental_ct_writes_has_a_display_status():
    written = set()
    for p in (ROOT / "packages/dental-ct/src/dentalct").rglob("*.py"):
        written |= set(re.findall(r'"review":\s*\{\s*"status":\s*"([a-z_]+)"', p.read_text(encoding="utf-8")))
    sm = yaml.safe_load((CASE / "src/dentalcase/status_map.yaml").read_text(encoding="utf-8"))
    assert written and written <= set(sm["modules"]["dental-ct"]["map"]), written


@pytest.fixture(scope="module")
def regenerated(tmp_path_factory):
    """Every fixture made anew by the modules (dental-photo's variants only when its own environment exists)."""
    spec = importlib.util.spec_from_file_location("make_module_fixtures", CASE / "scripts" / "make_module_fixtures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = tmp_path_factory.mktemp("regenerated")
    made = mod.generate(out, everything=True, photo=mod.PHOTO_PY.exists())
    return out, made, mod.PHOTO_PY.exists()


# lens 7's variants of dental-ct's phantom (scripts/make_module_fixtures.py, CT_VARIANTS)
CT_STATES = ("third_molars", "borrowed", "no_plane")


def test_what_the_modules_write_now_is_accepted_as_before(regenerated):
    out, made, photo = regenerated
    committed = {e["file"]: e for e in json.loads((CASE / "tests/data/modules/fixtures.json").read_text())["files"]}
    names = {m["file"] for m in made}
    expected = set(committed) if photo else {f for f in committed if not f.startswith("dental-photo/") or
                                             committed[f]["how"].startswith("copy of")}
    assert expected <= names, expected - names
    for m in made:
        if m["file"].endswith(".ply"):          # a face scan's surface: a file for display, read with its result
            _surface_as_before(out, m, committed)
            continue
        r = adapters().read(m["module"], out / m["file"])
        assert r.accepted, (m["file"], r.rejection)
        if m["file"] in committed:
            old = adapters().read(m["module"], CASE / "tests/data/modules" / m["file"])
            for k in ("kind", "format", "format_version"):
                assert r.fields[k] == old.fields[k], (m["file"], k)
            a = json.loads((out / m["file"]).read_text())
            b = json.loads((CASE / "tests/data/modules" / m["file"]).read_text())
            if m["file"].split("/")[0] == "dental-ct" and m["file"].split("/")[1] in CT_STATES:
                # lens 7's variants of the phantom (RC7-01, RC7C-01): made anew, each the state it was committed as -
                # its teeth, each with its plane borrowed or not and its crest found or not, its jaws' planes, its
                # eruption table (each entry's keys: a depth, an angle, a class, a canal), its inventory, its label
                # schema (the pulp labelled or not), its dentition check, its block
                def state(x):
                    inv = x.get("inventory") or {}
                    return ({k: (t.get("frame_borrowed") is True, t.get("crest") is None)
                             for k, t in (x.get("teeth") or {}).items()},
                            {k: sorted(e) for k, e in ((x.get("structures") or {}).get("eruption") or {}).items()},
                            {j: (x.get("frames") or {}).get(j) is None for j in ("upper", "lower")},
                            sorted(inv.get("missing") or []), sorted(inv.get("third_molars_absent") or []),
                            sorted(inv.get("not_assessed") or {}), x.get("label_schema"),
                            ((x.get("qa") or {}).get("dentition") or {}).get("basis"), x.get("blocked"))
                assert state(a) == state(b), m["file"]
            assert sorted(a) == sorted(b), m["file"]


def _surface_as_before(out: Path, m: dict, committed: dict) -> None:
    """A surface dental-face writes now: one the platform takes, with the counts and the sha256 its result names."""
    from dentalcase import views

    raw = (out / m["file"]).read_bytes()
    result = json.loads((out / m["file"]).with_name("face_scan.json").read_text(encoding="utf-8"))
    assert views.face_counts(raw) == (result["surface"]["vertices"], result["surface"]["triangles"]), m["file"]
    assert views.face_surface_problem(raw, result["surface"]["vertices"], result["surface"]["triangles"]) is None
    read = adapters().read("dental-face", (out / m["file"]).with_name("face_scan.json"))
    assert read.accepted and read.fields["observations"]["surface_sha256"] == m["sha256"] == result["surface"]["sha256"]
    assert m["file"] in committed, m["file"]


def test_what_dental_face_registers_now_is_read_with_its_own_numbers(tmp_path):
    """dental-face's commands as they are now - the head, a registration with the teeth, one between two states -
    and what the platform reads of them: the kind, the two inputs by their sha256, the transform as it stands in the
    file, the scale apart, the residual, the mirror verdict. (The head's teeth are dental-face's own synthetic arch:
    no other module's data is needed for this contract.)"""
    from dentalcase import frames

    bin_dir = Path(sys.executable).parent
    head = tmp_path / "head"

    def run(*args):
        subprocess.run([str(bin_dir / "dentalface"), *map(str, args)], check=True, capture_output=True)

    run("phantom", head, "--case-id", "SYNTHPT1")           # at its own density: a coarse head has no forehead region
    run("register-teeth", head / "retractor", "--scan", head / "teeth_upper.ply", "--pairs", head / "pairs_teeth.json",
        "--out", head / "teeth")
    run("register-states", head / "rest", head / "retractor", "--region", head / "region.json", "--pairs",
        head / "pairs_rest.json", "--out", head / "states")
    A = adapters()
    for name, kind, method in (("teeth/face_registration_teeth.json", "face_to_scan", "retracted_face_scan_teeth"),
                               ("states/face_registration_states.json", "face_to_face", "stable_region")):
        path = head / name
        doc = json.loads(path.read_text(encoding="utf-8"))
        read = A.read("dental-face", path)
        assert read.accepted, (name, read.rejection)
        assert (read.fields["kind"], read.fields["format"], read.fields["format_version"]) == (
            "face_registration", "dental-face/face_registration", doc["format"])
        obs = read.fields["observations"]
        assert obs["registration_kind"] == kind and obs["registered"] is True
        geometry = A.face_geometry(doc)
        assert geometry["matrix"] == doc["transform_moving_to_fixed"] and frames.is_rigid(geometry["matrix"])
        assert (geometry["kind"], geometry["method"]) == (kind, method)
        # the scale stands apart from the matrix; between two states dental-face fits no scale
        assert geometry["scale"] == doc["scale_moving_to_fixed"] and doc["scale_estimated"] is (kind == "face_to_scan")
        assert kind == "face_to_scan" or geometry["scale"] == 1.0
        assert geometry["fit"]["residual_median"] == doc["fit"]["residual_median"]
        assert geometry["mirror"]["verdict"] == doc["mirror"]["verdict"]
        assert geometry["moving_surface_sha256"] == json.loads(
            (head / doc["moving"]["state"] / "face_scan.json").read_text(encoding="utf-8"))["surface"]["sha256"]


def test_the_orchestrator_runs_no_dental_face_command_and_the_queue_names_its_own():
    """A registration of a face scan needs pairs of points a person picked: the platform never starts one. What the
    queue and the intake tell the clinician to run are commands dental-face has."""
    from dentalcase import confirmations, orchestrate

    assert not [key for key in orchestrate.OPTIONS if key[0] == "dentalface"]
    named = sorted(text for kind, text in confirmations.MODULE_TOOLS.values() if text.startswith("dentalface "))
    assert named == ["dentalface register-states", "dentalface register-teeth"]
    glossary = yaml.safe_load((CASE / "src/dentalcase/glossary.yaml").read_text(encoding="utf-8"))
    words = next(t for t in glossary["terms"] if t["id"] == "intake_reason_face_scan_not_imported")
    assert "dentalface import" in words["uk"] and "dentalface import" in words["en"]
    for command in named + ["dentalface import"]:
        tool, sub = command.split()
        r = subprocess.run([str(Path(sys.executable).parent / tool), sub, "--help"], capture_output=True, text=True)
        assert r.returncode == 0 and sub in r.stdout, command


def test_the_dental_seg_refusal_of_a_declared_mixed_dentition_reaches_the_case(regenerated, tmp_path):
    out, made, _ = regenerated
    refusal = next(m for m in made if m["file"] == "dental-seg/SYNTHCH1_upper.json")
    r = adapters().read("dental-seg", out / refusal["file"])
    assert r.accepted and r.fields["refusal"]["codes"]
    from dentalcase import build
    (tmp_path / "modules" / "scan-upper").mkdir(parents=True)
    (tmp_path / "modules" / "scan-upper" / "dental-seg-1.json").write_bytes((out / refusal["file"]).read_bytes())
    m = {"case_id": "SYNTHCH1", "synthetic": True, "clinical_input": {
            "dentition_stage": {"scan-upper": {"value": "mixed", "declared_by": "clinician"}},
            "age_at_study": {"scan-upper": {"value": 10, "unit": "years", "declared_by": "clinician"}},
            "sex": "unspecified"},
         "studies": [{"study_key": "scan-upper", "modality": "intraoral_scan",
                      "results": [{"module": "dental-seg", "path": "modules/scan-upper/dental-seg-1.json"}]}]}
    doc = build.build(m, tmp_path)
    crowns = next(o for o in doc["outputs"] if o["output_id"] == "crowns_gingiva_numbering")
    assert crowns["reason"] == "module_refused"
    assert all(c.startswith("dental-seg:1:quality.flags=") for c in crowns["codes"])


def test_the_orchestrators_commands_use_only_options_the_modules_have():
    """PLT-RUN-02 rests on two facts of the modules: which dental-ct commands take --mode (the orchestrator adds
    --mode research to exactly those) and the options of every command it builds (its guard lets only those through)."""
    from dentalcase import orchestrate
    from dentalct import cli as ct

    subs = next(a for a in ct.build_parser()._actions if isinstance(a, argparse._SubParsersAction)).choices
    assert sorted(n for n, p in subs.items() if "--mode" in p._option_string_actions) == \
        sorted(orchestrate.MODE_SUBCOMMANDS)
    for (tool, sub), options in orchestrate.OPTIONS.items():
        if tool == "dentalct":
            assert options <= set(subs[sub]._option_string_actions), (sub, options)
            continue
        text = subprocess.run([str(Path(sys.executable).parent / tool), sub, "--help"], capture_output=True,
                              text=True, check=True).stdout
        for option in options:
            assert re.search(rf"(?<![\w-]){re.escape(option)}(?![\w-])", text), (tool, sub, option)


def test_the_scan_names_the_orchestrator_gives_are_scan_ids_dental_seg_takes():
    from dentalcase import orchestrate
    from dentalseg.document import check_scan_id

    for case_id in ("SYNTHPT1", "Q7K2M9XA", "A0000000"):
        for jaw in orchestrate.JAWS.values():
            check_scan_id(orchestrate.seg_scan_name(case_id, jaw))


def test_the_platforms_canonical_frame_directions_agree_with_dental_segs_side_table():
    """dental-case writes the patient's direction of dental-seg's canonical +x per jaw (`conventions.AXES`);
    dental-seg's own side table (conv-1, verified on Teeth3DS+, CONV-02) gives the FDI quadrant on that side. The
    FDI quadrants (ISO 3950): 1 the patient's upper right, 2 upper left, 3 lower left, 4 lower right."""
    from dentalcase import conventions as C

    table = json.loads((ROOT / "packages/dental-seg/src/dentalseg/schemas/side_table.json").read_text(encoding="utf-8"))
    side_of_quadrant = {1: "right", 2: "left", 3: "left", 4: "right"}
    assert table["verified"] is True
    for jaw in ("upper", "lower"):
        axes = C.AXES[C.seg_canonical(jaw)]
        assert side_of_quadrant[table[jaw]["+x"]] == axes[0], jaw
        assert side_of_quadrant[table[jaw]["-x"]] == C.OPPOSITE[axes[0]], jaw
        assert axes[1] == "anterior" and axes[2] == ("superior" if jaw == "lower" else "inferior"), jaw


# a verdict's row of the findings contract with `flagged` -> its table in dental-ct's analysis and the result's key
FLAGGED = {
    "eruption:verdict:winter": (("structures", "eruption"), "winter"),
    "eruption:verdict:pell_gregory_depth": (("structures", "eruption"), "pell_gregory_depth"),
    "interdental:verdict:papilla_risk": (("pairs", "interdental"), "papilla_risk"),
    "root_proximity:verdict:proximity": (("pairs", "root_proximity"), "proximity"),
    "tad_sites:verdict:suitability": (("structures", "tad_sites"), "suitability"),
    "implant_site:verdict:available_length_mm": (("structures", "implant_sites"), "available_length_mm"),
    "root_to_sinus:verdict:relation": (("structures", "sinus_canal"), "relation"),
    "root_to_canal:verdict:relation": (("structures", "sinus_canal"), "relation"),
}


def test_the_results_the_platform_takes_as_flagged_are_those_dental_cts_own_flags_select():
    """Д-199, Д-214: a verdict's row of dental-case's findings contract names the results dental-ct's own
    `collect_flags` selects with a flag (`flagged`) - those alone enter a lens's draft list. Run on the platform's
    fixture with each result of the row in turn (a length: a few numbers, none a threshold), its verdict enabled: the
    results whose record gets a flag naming it that not every result gets are the row's `flagged`; a flag every result
    gets (dental-ct's note on a site's length) selects none. A possible contact is dental-ct's suspicion - its record
    when a distance is below the resolution (status.py `distance`) -, any other result's record has none."""
    from dentalct.analysis.findings import collect_flags

    contract = yaml.safe_load((CASE / "src/dentalcase/findings.yaml").read_text(encoding="utf-8"))
    rows = {q["pattern"]: q for k in contract["kinds"] if (k["module"], k["kind"]) == ("dental-ct", "cbct_analysis")
            for q in k["quantities"] if "flagged" in q}
    assert set(rows) == set(FLAGGED), set(rows) ^ set(FLAGGED)
    base = json.loads((CASE / "tests/data/modules/dental-ct/clinical/analysis.json").read_text(encoding="utf-8"))
    for quantity, (path, key) in FLAGGED.items():
        row = rows[quantity]
        tried = row.get("values") or [1.0, 9.5, 25.0]
        raised = {}
        for v in tried:
            doc = copy.deepcopy(base)
            table = doc[path[0]][path[1]]
            if isinstance(table, list):
                e = next(x for x in table if x.get("status", "site") == "site" and key in (x.get("verdicts") or {}))
                pair, fdi = e.get("pair"), e.get("fdi")
            else:
                structure = {"root_to_sinus": "sinus", "root_to_canal": "canal"}.get(quantity.split(":")[0])
                fdi = next(int(k) for k, x in sorted(table.items()) if key in (x.get("verdicts") or {})
                           and (structure is None or x.get("structure") == structure))
                e, pair = table[str(fdi)], None
            e["verdicts"][key] = {"status": "enabled", "params": [], "reasons": []}
            e[key] = v
            e.pop("suspicion", None)
            if v == "possible contact (below the resolution limit)":
                e["suspicion"] = "possible_contact"
            raised[v] = {(f["code"], f.get("fdi")) for f in collect_flags(doc)
                         if (pair is not None and pair in ([(f.get("data") or {}).get("pair")]
                                                           + list((f.get("data") or {}).get("pairs") or [])))
                         or (pair is None and f.get("fdi") == fdi)}
        common = set.intersection(*raised.values())
        selected = sorted(str(v) for v in tried if raised[v] - common)
        expected = [] if len(selected) == len(tried) else selected
        assert sorted(str(v) for v in row["flagged"]) == expected, (quantity, raised)


def test_what_dental_case_says_the_pulps_values_are_is_what_dental_cts_phantom_holds():
    """Д-237, R6-10 (Д-247): the definitions dental-case attaches to dental-ct's pulp values (findings.CT_ENDO_MEANING)
    held to dental-ct's own output - its phantom with the pulp labelled (made again here by its own code, as the
    fixture was made) and the fixture of its analysis: each tooth's pulp volume is its pulp label's voxels
    (`basis=its_pulp_labels_voxels`), and the end of the visible canal the pulp's lowest point above the tooth's apex
    along its axis, the apex and the axis as the file gives them
    (`basis=apex_to_the_pulps_most_apical_point_along_the_axis`) - computed here from the label map alone, never by
    dental-ct's pulp_info; the fixture's values those within its rounding, an end below its resolution limit not
    given. (A root filling and a sign near the apex: no output of dental-ct holds one - its phantom has neither.)"""
    import numpy as np
    import SimpleITK as sitk
    from dentalct import labels as L
    from dentalct.synthetic import PhantomConfig, make_phantom
    from dentalcase import findings as FD

    assert FD.CT_ENDO_MEANING["pulp:volume_mm3"] == ["basis=its_pulp_labels_voxels"]
    assert FD.CT_ENDO_MEANING["pulp:canal_end_to_apex_mm"] == [
        "basis=apex_to_the_pulps_most_apical_point_along_the_axis"]
    ph = make_phantom(PhantomConfig(pulp_labels=True))
    lab = sitk.GetArrayFromImage(ph.labels)                       # z, y, x
    spacing = np.array(ph.labels.GetSpacing(), dtype=float)       # x, y, z
    origin = np.array(ph.labels.GetOrigin(), dtype=float)
    direction = np.array(ph.labels.GetDirection(), dtype=float).reshape(3, 3)
    doc = json.loads((CASE / "tests/data/modules/dental-ct/pulp/research/analysis.json").read_text(encoding="utf-8"))
    assert doc["label_schema"] == "v2"
    limit = doc["resolution"]["limit_mm"]
    given = below = 0
    for k, t in sorted(doc["teeth"].items()):
        xyz = np.argwhere(lab == L.PULP_OFFSET + int(k))[:, ::-1].astype(float)
        assert len(xyz), k
        assert t["pulp"]["volume_mm3"] == round(len(xyz) * float(np.prod(spacing)), 1), k
        world = origin + (xyz * spacing) @ direction.T
        h = float(((world - np.array(t["apex"])) @ np.array(t["axis"])).min())
        end = t["pulp"].get("canal_end_to_apex_mm")
        if end is None:
            assert h < limit + 0.1 and t["pulp"]["not_assessed"]["canal_end_to_apex_mm"][0] == "below_resolution", k
            below += 1
        else:
            assert end >= limit and abs(end - h) <= 0.1, (k, end, h)
            given += 1
    assert given and below


def test_what_dental_case_says_a_third_molars_angle_is_reads_as_dental_cts_own_winter_classes():
    """Д-258, RC7-05 (lens 7): the sign dental-case attaches to dental-ct's angle of a third molar against its second
    molar (findings.CT_WINTER_MEANING) is read from dental-ct's own `winter_class` with its own parameter file's limits:
    the class it gives a positive angle above `vertical_max` names the way a positive angle leans - mesioangular,
    mesially -, and the negative one the other way. (That the angle is the one the definition computes from the file's
    axes, crown centres and plane is held by dental-case's own test on dental-ct's analyses of its phantom.)"""
    from dentalct.analysis.structures import winter_class
    from dentalcase import findings as FD

    params = yaml.safe_load((ROOT / "packages/dental-ct/configs/thresholds.yaml").read_text(encoding="utf-8"))
    w = params["parameters"]["winter_class_deg"]["value"]
    above = w["vertical_max"] + 1.0
    assert above < w["mesioangular_max"] and winter_class(0.0, w) == "vertical"
    lean = {"mesioangular": "mesially", "distoangular": "distally"}[winter_class(above, w)]
    other = {"mesially": "distoangular", "distally": "mesioangular"}[lean]
    assert winter_class(-above, w) == other
    basis, sign = FD.CT_WINTER_MEANING
    assert basis.startswith("basis=") and sign == f"sign=positive_{lean}_as_its_winter_classes_read_it"
