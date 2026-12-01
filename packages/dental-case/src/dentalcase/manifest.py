"""The manifest the builder reads, composed from the case folder's sources of truth (phase 1b).

- the intake report (`intake_report.json`): the studies, the module results that came in the inbox, the attachments;
- the orchestrator's state (`run_state.json`): the module results its steps wrote;
- the declarations (`declarations.json`): the clinical input;
- the review journal (`review/journal.jsonl`): the clinician's decisions in force (phase 3, review.py) - a journal that
  is not intact, or no longer holds the head the current case was built with, stops the manifest (`JournalError`):
  the case is never made again without the decisions the clinician took.

`manifest.json` is derived from them and never edited by hand. `refresh()` makes the manifest and the case again
after every change of a source (an intake, a declaration, a run), so that the stored case is never older than its
sources (hazard PLT-H04). The results of a run count only while what the run started from is unchanged - the inputs
of the studies, every module file the intake took (a fusion step reads the dental-seg documents among them), the
marks of a clinic study the intake found, and the stage and age at each study its steps read (its `basis`): after a
change they stay out of the case until the orchestrator runs again and finds them still holding (a step whose key is
unchanged is kept then, without running).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import vocab

FILE = "manifest.json"
REPORT = "intake_report.json"
STATE = "run_state.json"
STATE_SCHEMA = "dental-case/run/0.4"         # 0.2: the module's version in every step; 0.3: a step's partner study
                                              # (dental-ct's fusion with a scan visit) and the files it gave by role;
                                              # 0.4: an output's files for display (views, phase 3)
OLD_STATE_SCHEMAS = ("dental-case/run/0.2", "dental-case/run/0.3")   # read as 0.4: no partner and nothing given
                                                                      # (0.2), no views


class StateError(ValueError):
    """A run state that is not one the orchestrator wrote: nothing is read from it, and nothing deleted."""


STATE_KEYS = {"schema", "case_id", "profile", "basis", "steps"}
STEP_KEYS = {"step", "study_key", "module", "module_version", "state", "reasons", "codes", "commands", "inputs",
             "stage", "key", "exit_codes", "outputs", "partner", "given"}
_KEY = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_SHA = re.compile(r"[0-9a-f]{64}")


def report(case_dir) -> dict | None:
    path = Path(case_dir) / REPORT
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def clinic_marks(rep: dict) -> list[str]:
    """What in the case says that a CBCT of it may be the clinic's (PLT-RUN-03): a file the intake found named like
    an anonymiser ID, or the anonymiser's sidecar - in any study, answered or not."""
    marks = set()
    for e in rep["files"]:
        marks.update(e.get("marks") or [])
        if e.get("role") == "cbct_sidecar" or "cbct_sidecar" in (e.get("candidates") or []):
            marks.add("anonymiser_sidecar")
    return sorted(marks)


RUN_DECLARATIONS = ("dentition_stage", "age_at_study")    # what the steps wait for and their commands carry


def basis(case_dir) -> str:
    """sha256 of what a run starts from: every input with its study, role and sha256, every module file the intake
    took (a fusion step reads the dental-seg documents of its scan visit among them), the clinic marks of the case,
    and the declarations the steps read (the dentition stage and the age at each study). A study's day, its mandible
    state or the sex change no module's run: the case is made again from them (`refresh`), its runs stay."""
    from . import declare

    case_dir = Path(case_dir)
    rep = report(case_dir) or {"files": []}
    inputs = sorted((e["study_key"], e["role"], e["type"], e["path"], e["sha256"]) for e in rep["files"]
                    if e.get("fate") == "input")
    results = sorted((e["study_key"], e.get("module"), e["path"], e["sha256"]) for e in rep["files"]
                     if e.get("fate") == "module_result")
    decl = declare.load(case_dir)
    data = json.dumps({"inputs": inputs, "results": results, "marks": clinic_marks(rep),
                       "declarations": {k: decl[k] for k in RUN_DECLARATIONS}}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def read_state(case_dir, case_id: str) -> dict | None:
    """The orchestrator's state, checked: its outputs are paths it may have written (`modules/<study>/<module>-run-
    <n>.json` of the step's own study and module), so that a damaged file can neither add a result nor make a run
    delete another file."""
    path = Path(case_dir) / STATE
    if not path.is_file():
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise StateError("run_state.json does not read as JSON") from None
    if isinstance(state, dict) and state.get("schema") in OLD_STATE_SCHEMAS and isinstance(state.get("steps"), list):
        state["schema"] = STATE_SCHEMA      # no output of an earlier state has views
        for s in state["steps"]:
            if isinstance(s, dict):
                s.setdefault("partner", None)
                s.setdefault("given", [])
    if not isinstance(state, dict) or set(state) != STATE_KEYS or state["schema"] != STATE_SCHEMA \
            or state["case_id"] != case_id or not isinstance(state["steps"], list):
        raise StateError("run_state.json is not a state of this case's orchestrator")
    for s in state["steps"]:
        ok = isinstance(s, dict) and set(s) == STEP_KEYS and isinstance(s["study_key"], str) \
            and _KEY.fullmatch(s["study_key"]) is not None and s["module"] in vocab.MODULE_OF_MODALITY.values() \
            and (s["partner"] is None or (s["module"] == "dental-ct" and isinstance(s["partner"], str)
                                          and _KEY.fullmatch(s["partner"]) is not None)) \
            and s["step"] == step_name(s["study_key"], s["module"], s["partner"]) and s["state"] in vocab.STEP_STATES \
            and isinstance(s["reasons"], list) and set(s["reasons"]) <= set(vocab.STEP_REASONS) \
            and isinstance(s["outputs"], list) and isinstance(s["given"], list) and all(
                isinstance(g, dict) and set(g) == {"role", "sha256"} and g["role"] in vocab.GIVEN_ROLES
                and isinstance(g["sha256"], str) and _SHA.fullmatch(g["sha256"]) for g in s["given"])
        own = re.compile(rf"modules/{re.escape(s['study_key'])}/"
                         + (rf"with-{re.escape(s['partner'])}/" if s["partner"] else "")
                         + rf"{re.escape(s['module'])}-run-[0-9]{{1,4}}\.json") if ok else None
        if not ok or not all(isinstance(o, dict) and set(o) in ({"path", "sha256"}, {"path", "sha256", "views"})
                             and isinstance(o["path"], str) and own.fullmatch(o["path"])
                             and isinstance(o["sha256"], str) and _SHA.fullmatch(o["sha256"])
                             and _views_ok(s, o) for o in s["outputs"]):
            raise StateError("run_state.json holds a step this orchestrator does not write")
    return state


def _views_ok(step: dict, out: dict) -> bool:
    """An output's views are named after it (`views/<study>/[with-<partner>/]dental-ct-run-<n>-…`), of a dental-ct
    step, each once."""
    from .build import VIEW_PATH

    vs = out.get("views", [])
    if not vs:
        return "views" not in out or vs == []
    n = re.search(r"-run-([0-9]{1,4})\.json$", out["path"]).group(1)
    paths = [v.get("path") for v in vs if isinstance(v, dict)]
    return step["module"] == "dental-ct" and isinstance(vs, list) and len(set(paths)) == len(vs) and all(
        isinstance(v, dict) and set(v) == {"role", "path", "structure", "sha256"} and v["role"] in vocab.VIEW_ROLES
        and isinstance(v["path"], str) and (g := VIEW_PATH.fullmatch(v["path"])) is not None
        and g["study"] == step["study_key"] and g["partner"] == step["partner"] and g["n"] == n
        and (v["role"] == "report") == (g["structure"] is None) and v["structure"] == g["structure"]
        and isinstance(v["sha256"], str) and _SHA.fullmatch(v["sha256"]) is not None for v in vs)


def step_name(study_key: str, module: str, partner: str | None = None) -> str:
    """A step's name: `<study>/<module>`, and `/with-<scan study>` for dental-ct's fusion with a scan visit."""
    return f"{study_key}/{module}" + (f"/with-{partner}" if partner else "")


def modality_of_role(role: str) -> tuple[str, str | None]:
    """(modality, attachment kind) of an intake role."""
    if role.startswith("attachment:"):
        return "attachment", role.split(":", 1)[1]
    return vocab.ROLE_MODALITY[role], None


def study_modalities(case_dir) -> dict[str, tuple[str, str | None]]:
    """The studies the intake made: {study key: (modality, attachment kind)}."""
    rep = report(case_dir)
    if rep is None:
        raise FileNotFoundError("no intake report in the case folder: the intake comes first")
    out: dict[str, tuple[str, str | None]] = {}
    for e in rep["files"]:
        if e["fate"] in ("module_result", "input", "attachment"):
            out.setdefault(e["study_key"], modality_of_role(e["role"]))
    return out


def compose(case_dir) -> dict:
    """The manifest of the case folder as its sources say it now."""
    from . import declare

    case_dir = Path(case_dir)
    rep = report(case_dir)
    if rep is None:
        raise FileNotFoundError("no intake report in the case folder: the intake comes first")
    studies: dict[str, dict] = {}
    for e in rep["files"]:
        if e["fate"] not in ("module_result", "input", "attachment"):
            continue
        s = studies.get(e["study_key"])
        if s is None:
            modality, kind = modality_of_role(e["role"])
            s = studies[e["study_key"]] = {"study_key": e["study_key"], "modality": modality, "results": [],
                                           "attachments": []}
            if kind:
                s["attachment_kind"] = kind
        if e["fate"] == "module_result":
            s["results"].append({"module": e["module"], "path": e["path"]})
        elif e["fate"] == "attachment":
            s["attachments"].append(e["path"])
    state = read_state(case_dir, rep["case_id"])
    if state is not None and state["basis"] == basis(case_dir):
        for step in state["steps"]:
            s = studies.get(step["study_key"])
            if s is not None:      # a failed run's files stay in sight, marked: the builder takes none of them
                s["results"] += [{"module": step["module"], "path": o["path"], "given": step["given"],
                                  **({"views": [{k: v[k] for k in ("role", "path", "structure")} for v in o["views"]]}
                                     if o.get("views") else {}),
                                  **({"run_failed": True} if step["state"] == "failed" else {})}
                                 for o in step["outputs"]]
    return {"case_id": rep["case_id"], "synthetic": rep["synthetic"], "studies": list(studies.values()),
            "clinical_input": declare.clinical_input(declare.load(case_dir)), "review": _review(case_dir)}


def _review(case_dir: Path) -> dict:
    """The decisions in force of an intact journal that still holds the head the current case was built with."""
    from . import review

    stored = case_dir / "case.json"
    head = None
    if stored.is_file():
        old = json.loads(stored.read_text(encoding="utf-8"))
        head = (old.get("review") or {}).get("journal_head") if isinstance(old, dict) else None
    found = review.problems(case_dir, heads=[head] if head else [])
    if found:
        raise review.JournalError(found)
    return review.for_case(review.read(case_dir))


def write(case_dir) -> dict:
    """Compose the manifest and store it as `manifest.json`."""
    from .build import _atomic_write

    m = compose(case_dir)
    _atomic_write(Path(case_dir) / FILE, (json.dumps(m, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    return m


def refresh(case_dir, profile: str | None = None) -> dict:
    """Make the manifest and the case again from the folder's sources; returns the stored case. The profile is the
    stored case's, or `personal_research` for a new case."""
    from . import build

    case_dir = Path(case_dir)
    if profile is None:
        stored = case_dir / "case.json"
        profile = json.loads(stored.read_text(encoding="utf-8"))["provenance"]["profile"] if stored.is_file() \
            else "personal_research"
    m = write(case_dir)
    return build.write(case_dir, build.build(m, case_dir, profile=profile))
