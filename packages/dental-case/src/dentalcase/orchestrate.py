"""The orchestrator: runs the modules on the inputs of a case, one step per study (phase 1b; PLT-RUN-01…04;
brief, section 9).

A step is the module's own commands for one study, run with its own CLI (the platform never imports a module):
dental-ct `confirm-age` and `analyze` on a phantom study, dental-ceph `measure` on a landmarks file, dental-seg
`predict` on the scans of a study. Every step has an explicit state (`vocab.STEP_STATES`) and, unless it is done,
its reasons (`vocab.STEP_REASONS`) and codes. `run_state.json` holds, per step, the commands (paths relative to the
case folder, the tools by name, a model by its sha256: no path of the machine), the module's version, the inputs
and outputs with their sha256, the exit codes and the state. It is written before every step starts and after it
ends - it is the run's progress - and a step it shows `running` (a run that was interrupted) runs again.

- Idempotent: a step whose commands, inputs and module version are unchanged and whose outputs still have their
  sha256 is not run again; the case is then built from the same files, and `build.write` stores no new version for
  the same content.
- A failure or a block of one step does not stop the others (PLT-RUN-01).
- PLT-RUN-02: every dental-ct command that takes a mode is made by `ct_command`, which adds `--mode research`; the
  guard before every command lets through only the options the platform's commands use, so no other mode and no
  abbreviation of an option reaches a module.
- PLT-RUN-03: a CBCT of the case that is, or may be, the clinic's is blocked before any command (decision Г-5): one
  with the anonymiser's sidecar or a DICOM volume, one without dental-ct's phantom record, and every CBCT of a case
  in which the intake found a file named like an anonymiser ID or the anonymiser's sidecar, answered or not. The
  platform cannot check a phantom record against the voxels before the run (dental-ct does that inside `analyze`):
  a study whose record dental-ct did not find holding for its voxels gets no result in the case, and its work folder
  is removed.
- PLT-RUN-04: a numbering step (dental-seg, dental-ct) runs only with the clinician's declared dentition stage and
  age at its study (brief 4.6): the stage reaches dental-seg as `--dentition`; the age reaches dental-ct through
  the module's own tool for a clinician's age (`confirm-age --by`); the platform compares the rest (phase 1a).
- The results and the work folder of a step that no longer holds (blocked now, other inputs, declarations or
  module version) leave the case, and a run counts only while what it started from is unchanged
  (`manifest.basis`).
- Phase 1b runs synthetic cases only (brief, rule 9). The module's messages are kept beside its outputs with the
  paths of the machine replaced, and only when the privacy screen then finds no date and no long number in them.
- Phase 3 (decision Д-47): a dental-ct study step ends with dental-ct's own `meshes` command, which writes a surface
  per structure through the module's own gate (rule 3.6, an unconfirmed orientation: it then ends with an error and
  writes none - the step's results stand, without surfaces); the step keeps its report and its surfaces as the views
  of its analysis, a fusion step its report as the view of its fusion (`views/<study>/...`, named after the result;
  a surface by the structure its header names, `views.structure_of`). The builder checks each (views.py).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path
from typing import Callable

import yaml

from . import adapters, build, declare, intake, locks, manifest, roles, views, vocab

SCHEMA = manifest.STATE_SCHEMA
STATE = manifest.STATE
LOCK = "run.lock"
TOOLS = {"dental-ct": "dentalct", "dental-ceph": "dentalceph", "dental-seg": "dentalseg"}
# the options each command of the platform uses: the guard lets nothing else through (review of phase 1b)
OPTIONS = {("dentalct", "confirm-age"): {"--by", "--age", "--study-id"},
           ("dentalct", "analyze"): {"--image", "--labels", "--study-id", "--out", "--no-figures", "--mode", "--scan"},
           ("dentalct", "meshes"): {"--labels", "--image", "--out", "--study-id"},
           ("dentalceph", "measure"): {"--out"},
           ("dentalseg", "predict"): {"--out", "--dentition", "--checkpoint"}}
MODE_SUBCOMMANDS = ("analyze", "run")       # the dental-ct commands that take --mode (a contract test reads them)
MODEL = "model:"                             # a model in a command, by its sha256; the environment has its file
CT_STEM = "study"                            # dental-ct finds a volume's records by the volume's name
VOLUME_EXT = {"nifti": ".nii", "nifti_gz": ".nii.gz"}
JAWS = {"intraoral_scan_upper": "upper", "intraoral_scan_lower": "lower"}
LOG_LINES = 40
# an absolute path in a message and the rest of its line up to a quote (a folder name may hold spaces: "/Users/a b/"),
# not the case folder's own relative paths, which start with a word
_PATH = re.compile(r"(?<![\w.~-])(?:~|[A-Za-z]:)?[\\/][^\n\"'<>|]*")


class RunError(RuntimeError):
    pass


@dataclass
class Environment:
    """Where the modules' commands and models are. `tools`: tool name -> the argv that starts it; `models`: module
    -> model file; a model counts only if its sha256 is in `registry` (models/registry.yaml, CLAUDE.md rule 5);
    `versions`: module -> its installed version (a new version runs the step again)."""
    tools: dict[str, list[str]]
    models: dict[str, str] = field(default_factory=dict)
    registry: str | None = None
    versions: dict[str, str | None] = field(default_factory=dict)
    timeout: int = 3 * 3600
    runner: Callable | None = None      # (argv, cwd, timeout) -> (exit code, messages); tests stand in here

    def run(self, argv: list[str], cwd: str) -> tuple[int, str]:
        if self.runner is not None:
            return self.runner(argv, cwd, self.timeout)
        p = subprocess.run(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           timeout=self.timeout)
        return p.returncode, p.stdout


def installed_version(module: str) -> str | None:
    """The version the environment has of a module's distribution (its metadata, not its code)."""
    try:
        return metadata.version(module)
    except metadata.PackageNotFoundError:
        return None


def default_environment() -> Environment:
    """The modules' CLIs as the uv workspace installs them, beside this Python; no model."""
    here = Path(sys.executable).parent
    return Environment(tools={name: [str(here / name)] for name in TOOLS.values()},
                       versions={m: installed_version(m) for m in TOOLS})


def ct_command(sub: str, *args: str) -> list[str]:
    """A dental-ct command; one that takes a mode runs in research mode, always (PLT-RUN-02, decision Г-5)."""
    argv = [TOOLS["dental-ct"], sub, *args]
    if sub in MODE_SUBCOMMANDS:
        argv += ["--mode", "research"]
    return argv


def seg_scan_name(case_id: str, jaw: str, visit: int = 1) -> str:
    """The name a scan is given for dental-seg: its scan id `<case pseudonym>_<jaw>`, and the visit's number from
    the second visit on (`_upper2`; dental-seg D-26), so that the visits of one case never share a scan id."""
    return f"{case_id}_{jaw}" + (str(visit) if visit > 1 else "")


def _value(argv: list[str], option: str) -> str | None:
    return next((argv[i + 1] for i in range(len(argv) - 1) if argv[i] == option), None)


def _guard(argv: list[str], step: dict, case_dir: Path) -> None:
    """The last check before a command starts: a step runs its own module's tool, with only the options the
    platform's commands use; dental-ct only in research mode and only on a phantom study with its record
    (PLT-RUN-02, PLT-RUN-03)."""
    if len(argv) < 2 or argv[0] != TOOLS.get(step["module"]):
        raise RunError(f"a step of {step['module']} runs that module's own tool only")
    allowed = OPTIONS.get((argv[0], argv[1]))
    if allowed is None or any(a.startswith("-") and a not in allowed for a in argv[2:]):
        raise RunError("a command with a subcommand or an option the platform does not use")
    if argv[0] != TOOLS["dental-ct"]:
        return
    if argv[1] in MODE_SUBCOMMANDS:
        modes = [argv[i + 1] for i in range(len(argv) - 1) if argv[i] == "--mode"]
        if modes != ["research"]:
            raise RunError("a dental-ct command that takes a mode runs with --mode research only (PLT-RUN-02)")
    sid = _value(argv, "--study-id") or ""
    record = _work(case_dir, step) / "in" / f"{CT_STEM}_phantom.json"
    if not sid.startswith("phantom:") or not record.is_file():
        raise RunError("dental-ct runs only on a phantom study with its record in phase 1b (PLT-RUN-03)")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record(key: str, module: str, state: str, reasons=(), codes=(), *, inputs=(), commands=(), stage=None,
            version=None, partner=None, given=()) -> dict:
    return {"step": manifest.step_name(key, module, partner), "study_key": key, "module": module,
            "module_version": version, "state": state, "reasons": list(reasons), "codes": list(codes),
            "commands": [list(c) for c in commands], "inputs": list(inputs), "stage": dict(stage or {}), "key": None,
            "exit_codes": [], "outputs": [], "partner": partner,
            "given": sorted(given, key=lambda g: (g["role"], g["sha256"]))}


def _given(files, roles=None) -> list[dict]:
    """The files a step gives its module, by the role each plays for it (`module_results[].given`)."""
    return [{"role": (roles or {}).get(e["role"], e["role"]), "sha256": e["sha256"]} for e in files]


def _key(step: dict) -> str:
    """What makes a step's result: the module and its version, its commands, its inputs and how they are laid out."""
    data = {k: step[k] for k in ("module", "module_version", "commands", "inputs", "stage", "partner")}
    return _sha(json.dumps(data, sort_keys=True).encode("utf-8"))


def _missing(decl: dict, key: str) -> list[str]:
    """The declarations a numbering step waits for (PLT-RUN-04), as the codes the case shows."""
    codes = []
    if decl["dentition_stage"].get(key) is None:
        codes.append(f"clinical_input.dentition_stage.{key}=null")
    if decl["age_at_study"].get(key) is None:
        codes.append(f"clinical_input.age_at_study.{key}=null")
    return codes


def registered_model(env: Environment, module: str) -> tuple[str, str] | None:
    """(file, sha256) of the module's model in the environment, if the registry records that file."""
    path = env.models.get(module)
    if not path or not env.registry or not Path(path).is_file() or not Path(env.registry).is_file():
        return None
    sha = _sha(Path(path).read_bytes())
    reg = yaml.safe_load(Path(env.registry).read_text(encoding="utf-8")) or {}
    known = any(m.get("package") == module and m.get("sha256") == sha for m in reg.get("models") or [])
    return (str(path), sha) if known else None


def _check_inputs(rep: dict) -> None:
    """The input entries of the intake report are the intake's own: a study key, a role, a type and a path the
    intake makes (`inputs/<study>/<role>-<n>.<ext>`), so that a damaged report never points a run elsewhere."""
    exts = "|".join(re.escape(x) for x in sorted(set(intake.EXT.values()), key=len, reverse=True))
    for e in rep["files"]:
        if e.get("fate") != "input":
            continue
        key = e.get("study_key")
        good = intake._study_key_ok(key) and e.get("role") in vocab.ROLE_MODALITY \
            and e.get("type") in intake.EXT and isinstance(e.get("sha256"), str) \
            and re.fullmatch(r"[0-9a-f]{64}", e["sha256"]) is not None and isinstance(e.get("path"), str) \
            and re.fullmatch(rf"inputs/{re.escape(key)}/[a-z][a-z-]{{0,31}}-[0-9]{{1,4}}\.(?:{exts})", e["path"])
        if not good:
            raise RunError("the intake report holds an input the intake does not write")


def _plan_ct(key, files, inputs, decl, env, ctx) -> dict:
    part = {r: [e for e in files if e["role"] == r] for r in ("cbct", "cbct_labels", "cbct_record", "cbct_sidecar")}
    vols, labels, records = part["cbct"], part["cbct_labels"], part["cbct_record"]
    version = env.versions.get("dental-ct")
    clinic = [f"{m}_in_case" for m in ctx["marks"]] + \
        (["anonymiser_sidecar"] if part["cbct_sidecar"] else []) + \
        (["dicom_volume"] if any(e["type"] == "dicom" for e in vols) else []) + ([] if records else ["no_phantom_record"])
    if clinic:      # the study is, or may be, the clinic's: no command at all (PLT-RUN-03, decision Г-5)
        return _record(key, "dental-ct", "blocked", ["clinic_study_without_protocol"], clinic, inputs=inputs,
                       version=version)
    many = [f"{r}={len(v)}" for r, v in part.items() if len(v) > 1]
    if many:
        return _record(key, "dental-ct", "blocked", ["inputs_ambiguous"], many, inputs=inputs, version=version)
    if not vols:
        return _record(key, "dental-ct", "blocked", ["inputs_incomplete"], ["cbct=0"], inputs=inputs, version=version)
    if not labels:      # a volume without its label map needs dental-ct's segmentation model
        return _record(key, "dental-ct", "blocked", ["no_registered_model"], ["cbct_labels=0"], inputs=inputs,
                       version=version)
    missing = _missing(decl, key)
    if missing:
        return _record(key, "dental-ct", "awaiting_clinician", ["awaiting_clinician"], missing, inputs=inputs,
                       version=version)
    w = f"runs/{key}/dental-ct"
    vol = f"{w}/in/{CT_STEM}{VOLUME_EXT[vols[0]['type']]}"
    lab = f"{w}/in/{CT_STEM}_labels{VOLUME_EXT[labels[0]['type']]}"
    rec = f"{w}/in/{CT_STEM}_phantom.json"
    sid = f"phantom:{key}"
    age = decl["age_at_study"][key]
    commands = [ct_command("confirm-age", vol, "--by", age["by"], "--age", declare.age_argument(age), "--study-id", sid),
                ct_command("analyze", "--image", vol, "--labels", lab, "--study-id", sid, "--out", f"{w}/out",
                           "--no-figures"),
                ct_command(SURFACES, "--labels", lab, "--image", vol, "--out", f"{w}/surfaces", "--study-id", sid)]
    return _record(key, "dental-ct", "queued", inputs=inputs, commands=commands, version=version,
                   stage={vol: vols[0]["path"], lab: labels[0]["path"], rec: records[0]["path"]},
                   given=_given([vols[0], labels[0], records[0]]))


def _plan_seg(key, files, inputs, decl, env, ctx) -> dict:
    model = registered_model(env, "dental-seg")
    missing = _missing(decl, key)
    version = env.versions.get("dental-seg")
    many = [f"{r}={n}" for r in JAWS if (n := sum(e["role"] == r for e in files)) > 1]
    if many:
        return _record(key, "dental-seg", "blocked", ["inputs_ambiguous"], many, inputs=inputs, version=version)
    if model is None:
        return _record(key, "dental-seg", "blocked", ["no_registered_model"] + (["awaiting_clinician"] if missing else []),
                       ["model=none"] + missing, inputs=inputs, version=version)
    if missing:
        return _record(key, "dental-seg", "awaiting_clinician", ["awaiting_clinician"], missing, inputs=inputs,
                       version=version)
    w = f"runs/{key}/dental-seg"
    visit = ctx["visits"][key]
    stage = {f"{w}/in/{seg_scan_name(ctx['case_id'], JAWS[e['role']], visit)}.{e['path'].rsplit('.', 1)[1]}": e["path"]
             for e in files}
    commands = [[TOOLS["dental-seg"], "predict", f"{w}/in", "--out", f"{w}/out",
                 "--dentition", decl["dentition_stage"][key]["value"], "--checkpoint", MODEL + model[1]]]
    return _record(key, "dental-seg", "queued", inputs=inputs, commands=commands, stage=stage, version=version,
                   given=_given(files, {r: "scan_mesh" for r in JAWS}))


def _plan_ceph(key, files, inputs, decl, env, ctx) -> dict:
    landmarks = [e for e in files if e["role"] == "ceph_landmarks"]
    version = env.versions.get("dental-ceph")
    if len(landmarks) > 1:
        return _record(key, "dental-ceph", "blocked", ["inputs_ambiguous"], [f"ceph_landmarks={len(landmarks)}"],
                       inputs=inputs, version=version)
    if not landmarks:   # an image without its landmarks: the annotation comes with a later phase of the platform
        return _record(key, "dental-ceph", "blocked", ["not_implemented_in_this_version"], ["ceph_landmarks=0"],
                       inputs=inputs, version=version)
    w = f"runs/{key}/dental-ceph"
    lm = f"{w}/in/landmarks.json"
    return _record(key, "dental-ceph", "queued", inputs=inputs, stage={lm: landmarks[0]["path"]}, version=version,
                   commands=[[TOOLS["dental-ceph"], "measure", lm, "--out", f"{w}/out"]], given=_given(landmarks))


PLANNERS = {"dental-ct": _plan_ct, "dental-seg": _plan_seg, "dental-ceph": _plan_ceph}
FUSION_KEEP = ("ct_fusion.v0.2", "planner_scan_frame.v1")     # what a fusion run adds to the study's results
SURFACES = "meshes"         # dental-ct's command of the surfaces: its error writes none and fails no step (Д-47)
REVIEWED = ("labeled", "reviewed")                             # dental-seg: human labels


def _scan_documents(case_dir: Path, rep: dict, key: str, seg_step: dict | None) -> list[tuple[dict, adapters.Read]]:
    """The dental-seg documents of a scan study: those that came with the intake and those its dental-seg step
    wrote, with how the platform reads each."""
    files = [{"path": e["path"], "sha256": e["sha256"]} for e in rep["files"]
             if e.get("fate") == "module_result" and e.get("module") == "dental-seg" and e.get("study_key") == key]
    if seg_step is not None and seg_step["state"] == "done":
        files += seg_step["outputs"]
    out = []
    for f in files:
        path = case_dir / f["path"]
        if path.is_file() and _sha(path.read_bytes()) == f["sha256"]:
            out.append((f, adapters.read("dental-seg", path)))
    return out


def plan_fusions(case_dir, steps: list[dict], env: Environment | None = None,
                 profile: str = "personal_research") -> list[dict]:
    """The second tier (phase 2; docs/phase2.md, section 5): dental-ct's fusion of each CBCT study with each scan
    visit, once its own analysis is done. dental-ct reads a scan as a labelled mesh: each jaw's mesh, as the intake
    took it, beside the dental-seg document of that very mesh (its `provenance.input_sha256`), `<scan id>.<ext>` and
    `<scan id>.json` - the files and their sha256 the platform records, and dental-ct records what it read. A document
    a person labelled (`labeled`, `reviewed`) is taken before the module's own (`auto`, `draft`); two of one kind for
    one mesh are ambiguous, and so are two meshes of one jaw in one visit (no rule picks one). dental-ct reads a mesh
    by its own reader and dental-seg's labels by vertex: only a PLY is read alike by both - dental-seg welds an STL's
    vertices (`scan_mesh_welded`), and an OBJ's reader may split a vertex by its texture coordinates
    (`scan_mesh_format`). The fusion waits for the clinician's stage and age at the scan visit, as at the CBCT
    (П-11: the scan's numbers rest on them). It runs with every jaw of the visit or not at all; never with
    `--renumber-from-scan`."""
    case_dir = Path(case_dir)
    env = env or default_environment()
    rep = manifest.report(case_dir)
    decl = declare.load(case_dir)
    spec = build.profiles()["profiles"][profile]
    by_name = {s["step"]: s for s in steps}
    inputs_of: dict[str, list[dict]] = {}
    for e in rep["files"]:
        if e["fate"] == "input":
            inputs_of.setdefault(e["study_key"], []).append(e)
    scans = [k for k, fs in inputs_of.items() if vocab.ROLE_MODALITY[fs[0]["role"]] == "intraoral_scan"]
    visits = {k: i for i, k in enumerate(scans, start=1)}
    cts = sorted(k for k, fs in inputs_of.items() if vocab.ROLE_MODALITY[fs[0]["role"]] == "cbct")
    out = []
    for ct in cts:
        if "dental-ct" not in spec["modules"]:
            continue
        plain = by_name.get(f"{ct}/dental-ct")
        for sk in sorted(scans):
            version = env.versions.get("dental-ct")
            ct_files = [e for e in inputs_of[ct] if e["role"] in ("cbct", "cbct_labels", "cbct_record")]
            if plain is None or plain["state"] != "done":
                out.append(_record(ct, "dental-ct", "blocked", ["dependency_not_done"],
                                   [f"step={ct}/dental-ct:{plain['state'] if plain else 'none'}"], version=version,
                                   partner=sk, inputs=[{"path": e["path"], "sha256": e["sha256"]} for e in ct_files]))
                continue
            per_jaw: dict[str, list[dict]] = {}
            for e in inputs_of[sk]:
                if e["role"] in JAWS:
                    per_jaw.setdefault(JAWS[e["role"]], []).append(e)
            docs = _scan_documents(case_dir, rep, sk, by_name.get(f"{sk}/dental-seg"))
            staged, codes, ambiguous, unread = {}, [], False, False
            codes += [f"scan_mesh.{jaw}={len(es)}" for jaw, es in sorted(per_jaw.items()) if len(es) > 1]
            ambiguous = bool(codes)
            meshes = {jaw: es[0] for jaw, es in per_jaw.items() if len(es) == 1}
            for jaw, mesh in sorted(meshes.items()):
                mine = [(f, r) for f, r in docs if r.accepted and not r.fields["whole_result_blocked"]
                        and r.fields["observations"].get("jaw") == jaw
                        and r.fields["observations"].get("input_sha256") == mesh["sha256"]]
                reviewed = [(f, r) for f, r in mine if r.fields["source_review_status"] in REVIEWED]
                pick = reviewed or mine
                if not pick:
                    codes.append(f"scan_document.{jaw}=0")
                elif len({f["sha256"] for f, _ in pick}) > 1:
                    codes.append(f"scan_document.{jaw}={len(pick)}")
                    ambiguous = True
                elif pick[0][1].fields["observations"].get("mesh_welded"):
                    codes.append(f"scan_mesh_welded.{jaw}=true")
                    unread = True
                elif pick[0][1].fields["observations"].get("mesh_format") != "ply":
                    codes.append(f"scan_mesh_format.{jaw}={pick[0][1].fields['observations'].get('mesh_format')}")
                    unread = True
                else:
                    staged[jaw] = (mesh, pick[0][0])
            seg = by_name.get(f"{sk}/dental-seg")
            if codes or not per_jaw:
                reason = "inputs_ambiguous" if ambiguous else "not_implemented_in_this_version" if unread else \
                    "dependency_not_done"
                if reason == "dependency_not_done" and seg is not None:
                    codes.append(f"step={sk}/dental-seg:{seg['state']}")
                out.append(_record(ct, "dental-ct", "blocked", [reason], codes or ["scan_mesh=0"], version=version,
                                   partner=sk, inputs=[{"path": e["path"], "sha256": e["sha256"]} for e in ct_files]))
                continue
            waiting = _missing(decl, sk)      # the scan's numbers rest on its visit's stage and age too (П-11)
            if waiting:
                out.append(_record(ct, "dental-ct", "awaiting_clinician", ["awaiting_clinician"], waiting,
                                   version=version, partner=sk,
                                   inputs=[{"path": e["path"], "sha256": e["sha256"]} for e in ct_files]))
                continue
            w = f"runs/{ct}/dental-ct-with-{sk}"
            vol_e = next(e for e in ct_files if e["role"] == "cbct")
            lab_e = next(e for e in ct_files if e["role"] == "cbct_labels")
            rec_e = next(e for e in ct_files if e["role"] == "cbct_record")
            vol = f"{w}/in/{CT_STEM}{VOLUME_EXT[vol_e['type']]}"
            lab = f"{w}/in/{CT_STEM}_labels{VOLUME_EXT[lab_e['type']]}"
            stage = {vol: vol_e["path"], lab: lab_e["path"], f"{w}/in/{CT_STEM}_phantom.json": rec_e["path"]}
            inputs = [{"path": e["path"], "sha256": e["sha256"]} for e in (vol_e, lab_e, rec_e)]
            given = _given([vol_e, lab_e, rec_e])
            rep_id = rep["case_id"]
            for jaw, (mesh, doc_file) in sorted(staged.items()):
                name = seg_scan_name(rep_id, jaw, visits[sk])
                stage[f"{w}/in/scan/{name}.{mesh['path'].rsplit('.', 1)[1]}"] = mesh["path"]
                stage[f"{w}/in/scan/{name}.json"] = doc_file["path"]
                inputs += [{"path": mesh["path"], "sha256": mesh["sha256"]}, dict(doc_file)]
                given += [{"role": "scan_mesh", "sha256": mesh["sha256"]},
                          {"role": "scan_document", "sha256": doc_file["sha256"]}]
            age = decl["age_at_study"][ct]
            sid = f"phantom:{ct}"
            commands = [ct_command("confirm-age", vol, "--by", age["by"], "--age", declare.age_argument(age),
                                   "--study-id", sid),
                        ct_command("analyze", "--image", vol, "--labels", lab, "--study-id", sid, "--scan",
                                   f"{w}/in/scan", "--out", f"{w}/out", "--no-figures")]
            step = _record(ct, "dental-ct", "queued", inputs=inputs, commands=commands, stage=stage, version=version,
                           partner=sk, given=given)
            step["key"] = _key(step)
            out.append(step)
    return out


def plan(case_dir, env: Environment | None = None, profile: str = "personal_research") -> list[dict]:
    """The steps of the case as its intake report and declarations say now, before anything runs."""
    case_dir = Path(case_dir)
    env = env or default_environment()
    rep = manifest.report(case_dir)
    if rep is None:
        raise RunError("no intake report in the case folder: the intake comes first")
    _check_inputs(rep)
    decl = declare.load(case_dir)
    spec = build.profiles()["profiles"][profile]
    by_study: dict[str, list[dict]] = {}
    for e in rep["files"]:
        if e["fate"] == "input":
            by_study.setdefault(e["study_key"], []).append(e)
    scans = [k for k in by_study if vocab.ROLE_MODALITY[by_study[k][0]["role"]] == "intraoral_scan"]
    ctx = {"case_id": rep["case_id"], "marks": manifest.clinic_marks(rep),
           "visits": {k: i for i, k in enumerate(scans, start=1)}}      # in the order the intake met them
    steps = []
    for key in sorted(by_study):
        files = by_study[key]
        module = vocab.MODULE_OF_MODALITY[vocab.ROLE_MODALITY[files[0]["role"]]]
        if module is None:
            continue
        inputs = [{"path": e["path"], "sha256": e["sha256"]} for e in files]
        if module not in spec["modules"]:
            steps.append(_record(key, module, "blocked", ["module_not_in_profile"], [f"profile={profile}"],
                                 inputs=inputs, version=env.versions.get(module)))
        elif module in PLANNERS:
            steps.append(PLANNERS[module](key, files, inputs, decl, env, ctx))
        else:           # dental-tmj-mri and dental-photo take their inputs through steps of a later phase
            steps.append(_record(key, module, "blocked", ["not_implemented_in_this_version"], inputs=inputs,
                                 version=env.versions.get(module)))
    for s in steps:
        if s["state"] == "queued":
            s["key"] = _key(s)
    return steps


def _resolve(argv: list[str], env: Environment, module: str) -> list[str] | None:
    tool = env.tools.get(argv[0])
    if not tool or shutil.which(tool[0]) is None:
        return None
    out = list(tool)
    for a in argv[1:]:
        if a.startswith(MODEL):
            model = registered_model(env, module)
            if model is None or model[1] != a[len(MODEL):]:
                raise RunError("the model of the step is no longer the registered one")
            a = model[0]
        out.append(a)
    return out


def screen_message(text: str) -> str:
    """A module's message as it may be kept: its last lines, every absolute path replaced by `<path>`, and nothing
    at all if a date or a long number is left in it."""
    body = _PATH.sub("<path>", "\n".join((text or "").splitlines()[-LOG_LINES:]))
    if adapters.suspect(body):
        return "withheld: the module's message may carry an identifier (a date or a long number)"
    return body


def _keep_log(work: Path, n: int, text: str) -> None:
    (work / f"messages-{n}.txt").write_text(screen_message(text) + "\n", encoding="utf-8")


def _work(case_dir: Path, step: dict) -> Path:
    """A step's work folder; dental-ct's fusion with a scan visit has its own beside the study's analysis."""
    return case_dir / "runs" / step["study_key"] / (step["module"] + (f"-with-{step['partner']}" if step["partner"]
                                                                       else ""))


def _view_files(step: dict) -> list[dict]:
    return [v for o in step.get("outputs") or [] for v in o.get("views", [])]


def _retire(case_dir: Path, step: dict) -> None:
    """A step that no longer holds leaves the case: its results, their views and its work folder."""
    for o in (step.get("outputs") or []) + _view_files(step):
        path = case_dir / o["path"]
        if path.is_file():
            path.unlink()
    work = _work(case_dir, step)
    if work.is_dir():
        shutil.rmtree(work)
    if work.parent.is_dir() and not any(work.parent.iterdir()):
        work.parent.rmdir()


def _holds(case_dir: Path, items) -> bool:
    return all((case_dir / i["path"]).is_file() and _sha((case_dir / i["path"]).read_bytes()) == i["sha256"]
               for i in items)


def _settled(step: dict) -> bool:
    """A step whose outcome its key decides: it need not run again while the key and its files hold."""
    return step["state"] in ("done", "module_refused") or (step["state"], step["reasons"]) == (
        "failed", ["results_not_accepted"]) or (step["state"] == "blocked" and "phantom_record_not_held" in step["codes"])


def _run_docs(case_dir: Path, step: dict) -> list[tuple[Path, bytes, dict]]:
    """The module's own JSON results in the step's out folder (known by content), in the order of their names."""
    out_dir = _work(case_dir, step) / "out"
    docs = []
    for path in sorted(out_dir.rglob("*.json")) if out_dir.is_dir() else []:
        raw = path.read_bytes()
        try:
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict) or intake.module_input_role(doc) or intake._module_of(doc) != step["module"]:
            continue            # a record the module keeps beside its input is not a result
        docs.append((path, raw, doc))
    return docs


def _collect(case_dir: Path, step: dict) -> list[dict]:
    """The module's own JSON results of the step, stored under the orchestrator's names; of a fusion run, only what
    it adds to the study: the fusion and the planner file in the scan's frame (its analysis is the study's own). The
    views go with the analysis of a study step and with the fusion of a fusion step (Д-47)."""
    outputs = []
    for path, raw, doc in _run_docs(case_dir, step):
        if step["partner"] and doc.get("schema_version") not in FUSION_KEEP:
            continue
        folder = f"{step['study_key']}/" + (f"with-{step['partner']}/" if step["partner"] else "")
        rel = f"modules/{folder}{step['module']}-run-{len(outputs) + 1}.json"
        build._atomic_write(case_dir / rel, raw)
        out = {"path": rel, "sha256": _sha(raw)}
        if step["module"] == "dental-ct" and doc.get("schema_version") == ("ct_fusion.v0.2" if step["partner"]
                                                                           else "ct_analysis.v0.2"):
            vs = _collect_views(case_dir, step, f"views/{folder}dental-ct-run-{len(outputs) + 1}")
            if vs:
                out["views"] = vs
        outputs.append(out)
    return outputs


def _collect_views(case_dir: Path, step: dict, prefix: str) -> list[dict]:
    """The step's report (one `*_report.html` in its out folder) and, of a study step, the surfaces dental-ct's own
    `meshes` wrote, each named by the structure its header names; a file whose header names none is no surface of
    dental-ct, and two files naming one structure are taken neither (none is guessed)."""
    work = _work(case_dir, step)
    found = []
    reports = sorted((work / "out").glob("*_report.html")) if (work / "out").is_dir() else []
    if len(reports) == 1:
        found.append(("report", None, reports[0].read_bytes()))
    if not step["partner"] and (work / "surfaces").is_dir():
        by: dict = {}
        for f in sorted((work / "surfaces").glob("*.stl")):
            raw = f.read_bytes()
            name = views.structure_of(raw)
            if name is not None:
                by.setdefault(name, []).append(raw)
        found += [("surface", name, raws[0]) for name, raws in sorted(by.items()) if len(raws) == 1]
    out = []
    for role, name, raw in found:
        rel = f"{prefix}-report.html" if role == "report" else f"{prefix}-surface-{name}.stl"
        build._atomic_write(case_dir / rel, raw)
        out.append({"role": role, "path": rel, "structure": name, "sha256": _sha(raw)})
    return out


def phantom_held(doc: dict) -> bool:
    """dental-ct's own verdict on a phantom study: it found the phantom record holding for these voxels (its
    orientation check trusted left-right by the record), and it ran the study as a phantom.  Only its analysis says
    so: the planner files and fusion.json carry the orientation's status alone, a text (their `qa` block, dental-ct's
    audit of 17.11.2026, stage 4); a document of a format the platform does not know still reaches the adapter."""
    ori = (doc.get("qa") or {}).get("orientation") or {}
    if not isinstance(ori, dict):
        return False
    return doc.get("study_kind") == "phantom" and (ori.get("lr") or {}).get("source") == "header" \
        and "lr_phantom_without_record" not in (ori.get("problems") or [])


def _execute(case_dir: Path, step: dict, env: Environment, steps: list[dict] | None = None) -> None:
    work = _work(case_dir, step)
    if work.exists():
        shutil.rmtree(work)
    recorded = {i["path"]: i["sha256"] for i in step["inputs"]}
    for dest, src in step["stage"].items():
        raw = (case_dir / src).read_bytes()
        if _sha(raw) != recorded[src]:
            raise RunError("an input changed since the intake")
        (case_dir / dest).parent.mkdir(parents=True, exist_ok=True)
        (case_dir / dest).write_bytes(raw)
    for n, argv in enumerate(step["commands"], start=1):
        _guard(argv, step, case_dir)
        real = _resolve(argv, env, step["module"])
        if real is None:
            step.update(state="failed", reasons=["tool_not_found"], codes=[f"tool={argv[0]}"])
            return
        code, text = env.run(real, str(case_dir))
        step["exit_codes"].append(code)
        work.mkdir(parents=True, exist_ok=True)
        _keep_log(work, n, text)
        if code != 0 and argv[:2] == [TOOLS["dental-ct"], SURFACES]:
            continue        # dental-ct's gate wrote no surface: the analysis stands without them (Д-47)
        if code != 0:
            step.update(state="failed", reasons=["module_exit_nonzero"], codes=[f"exit={code}", f"command={n}"])
            return
    step["outputs"] = _collect(case_dir, step)
    if not step["outputs"]:
        step.update(state="failed", reasons=["no_module_output"])
        return
    _judge(case_dir, step, steps)


def _judge(case_dir: Path, step: dict, steps: list[dict] | None = None) -> None:
    """The state of a step that wrote results, from its results as the platform reads them now (also for a step
    kept from an earlier run: a newer platform may read them otherwise). A fusion run's analysis and planner must be
    the study's own, byte for byte (dental-ct writes them alike with and without a scan): else its registration may
    belong to another analysis than the case shows."""
    if step["partner"]:
        plain = next((s for s in steps or [] if s["step"] == f"{step['study_key']}/dental-ct"), None)
        own = {o["sha256"] for o in (plain or {}).get("outputs") or []}
        rest = [_sha(raw) for _, raw, doc in _run_docs(case_dir, step) if doc.get("schema_version") not in FUSION_KEEP]
        if plain is None or plain["state"] != "done" or not rest or any(h not in own for h in rest):
            _retire(case_dir, step)
            step.update(state="failed", reasons=["run_differs_from_study"], codes=[f"step={step['study_key']}/dental-ct"],
                        outputs=[])
            return
    docs = [json.loads((case_dir / o["path"]).read_text(encoding="utf-8")) for o in step["outputs"]]
    if step["module"] == "dental-ct" and not step["partner"] and not any(phantom_held(d) for d in docs if "qa" in d):
        # dental-ct did not find the phantom record holding for these voxels: the study may be the clinic's
        _retire(case_dir, step)
        step.update(state="blocked", reasons=["phantom_not_confirmed"], codes=["phantom_record_not_held"],
                    outputs=[])
        return
    reads = [adapters.read_bytes(step["module"], (case_dir / o["path"]).read_bytes()) for o in step["outputs"]]
    if step["partner"] and not all(r.accepted for r in reads):
        # a fusion run is its fusion and its planner file in the scan's frame: a refused one leaves the other
        # without its pair, so the step is no fusion of the case
        step.update(state="failed", reasons=["results_not_accepted"],
                    codes=sorted({r.rejection["code"] for r in reads if not r.accepted}))
    elif not any(r.accepted for r in reads):
        step.update(state="failed", reasons=["results_not_accepted"],
                    codes=sorted({r.rejection["code"] for r in reads}))
    elif all(r.accepted and r.fields.get("whole_result_blocked") for r in reads):
        step.update(state="module_refused", reasons=["whole_result_blocked"], codes=[])
    else:
        step.update(state="done", reasons=[], codes=[])


def load_state(case_dir) -> dict | None:
    """The run state as stored (checked by `manifest.read_state`)."""
    rep = manifest.report(case_dir)
    return manifest.read_state(case_dir, rep["case_id"]) if rep is not None else None


def _write_state(case_dir: Path, state: dict) -> None:
    build._atomic_write(case_dir / STATE, (json.dumps(state, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


def run(case_dir, actor: roles.Actor, env: Environment | None = None, profile: str = "personal_research") -> dict:
    """Run every step of the case that can run, then make the manifest and the case again. Returns the stored case
    document. One run of a case at a time (an operating-system lock that ends with its process)."""
    roles.require(actor, "run")
    case_dir = Path(case_dir)
    rep = manifest.report(case_dir)
    if rep is None:
        raise RunError("no intake report in the case folder: the intake comes first")
    if rep.get("synthetic") is not True:
        raise RunError("phase 1b runs synthetic cases only (brief, rule 9)")
    env = env or default_environment()
    try:
        with locks.exclusive(case_dir / LOCK, "a run"):
            return _run(case_dir, rep, env, profile)
    except locks.Busy as exc:
        raise RunError(str(exc)) from None


def _run(case_dir: Path, rep: dict, env: Environment, profile: str) -> dict:
    basis = manifest.basis(case_dir)
    try:
        old = manifest.read_state(case_dir, rep["case_id"]) or {"steps": []}
    except manifest.StateError as exc:
        raise RunError(f"{exc}: nothing is run or deleted (move it aside to start the case's run anew)") from None
    prev = {s["step"]: s for s in old["steps"]}
    state = {"schema": SCHEMA, "case_id": rep["case_id"], "profile": profile, "basis": basis, "steps": []}
    # the first tier (each study's own module), then dental-ct's fusion of each CBCT with each scan visit, which
    # needs the first tier's results; a step of the earlier state that is no longer planned leaves the case
    first = _keep(case_dir, plan(case_dir, env, profile), prev, [])
    state["steps"] = first
    _write_state(case_dir, state)
    _execute_all(case_dir, state, first, env)
    second = _keep(case_dir, plan_fusions(case_dir, first, env, profile), prev, first)
    for name in set(prev) - {s["step"] for s in first + second}:
        _retire(case_dir, prev[name])
    state["steps"] = first + second
    _write_state(case_dir, state)
    _execute_all(case_dir, state, second, env, first)
    return manifest.refresh(case_dir, profile)


def _keep(case_dir: Path, steps: list[dict], prev: dict, others: list[dict]) -> list[dict]:
    """Each planned step that is unchanged since the earlier run (its key, its inputs and its outputs hold) is the
    earlier step, its results read again; every other earlier step of the same name leaves the case."""
    out = []
    for s in steps:
        p = prev.get(s["step"])
        if p is not None and s["state"] == "queued" and _settled(p) and p["key"] == s["key"] \
                and _holds(case_dir, p["inputs"]) and _holds(case_dir, p["outputs"]) \
                and _holds(case_dir, _view_files(p)):
            if p["outputs"]:
                _judge(case_dir, p, others + out)     # its results as this platform reads them
            out.append(p)
        else:
            if p is not None:
                _retire(case_dir, p)
            out.append(s)
    return out


def _execute_all(case_dir: Path, state: dict, steps: list[dict], env: Environment, others=()) -> None:
    for s in steps:
        if s["state"] != "queued":
            continue
        s["state"] = "running"
        _write_state(case_dir, state)
        try:
            _execute(case_dir, s, env, list(others) + steps)
        except Exception as exc:    # noqa: BLE001 - one step's failure never stops the others (PLT-RUN-01)
            for o in s["outputs"] + _view_files(s):
                (case_dir / o["path"]).unlink(missing_ok=True)
            s.update(state="failed", reasons=["platform_error"], codes=[f"error={type(exc).__name__}"], outputs=[])
        _write_state(case_dir, state)
