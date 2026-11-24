"""What the case can show, output by output (brief 4.5; requirement PLT-COMB-01).

For every row of `capabilities.yaml` the platform says either which accepted module results carry the output,
with their review, validation and mode, or why it is not assessed. It computes no value of its own and never
reads a missing result as normal.
"""
from __future__ import annotations

import math
from functools import lru_cache
from importlib import resources

import yaml

from . import vocab


@lru_cache(maxsize=None)
def matrix() -> dict:
    return yaml.safe_load(resources.files("dentalcase").joinpath("capabilities.yaml").read_text(encoding="utf-8"))


def _strictest_review(values: list[str]) -> str:
    return min(values, key=lambda v: vocab.REVIEW_ORDER[v])


def _strictest_validation(values: list[str]) -> str:
    order = {s: i for i, s in enumerate(vocab.VALIDATION_STATES)}
    return min(values, key=lambda v: order[v])


def _age_months(entry: dict) -> int:
    return entry["value"] * 12 if entry["unit"] == "years" else entry["value"]


# A module's block of the whole result: the platform shows none of it (brief 5.5; a false display is worse than
# none, decision Р-14). Every other block is shown with the result, unchanged (PLT-ADP-04).
WHOLE_RESULT_BLOCKS = ("blocked.rule=",            # dental-ct: no numbers, no sides, no fusion
                       "meta.deferred_reason=",    # dental-seg: labelling deferred (e.g. primary teeth)
                       "tags=deferred")


def _deferred(r: dict) -> bool:
    return r["refusal"] is not None or any(b.startswith(("meta.deferred_reason=", "tags=deferred"))
                                           for b in r["module_blocks"])


def contradictions(doc: dict) -> list[dict]:
    """The contradictions the platform can see in phase 1a, between the clinician's declarations and what a module
    wrote. Nothing is resolved here: the clinician decides (phase 3)."""
    found: list[dict] = []
    stage = doc["clinical_input"]["dentition_stage"]
    for r in doc["module_results"]:
        if not r["accepted"]:
            continue
        if r["kind"] == "scan_segmentation" and stage and stage["value"] in ("mixed", "primary") and not _deferred(r):
            # dental-seg numbers a scan as permanent dentition unless told otherwise (K-38): a numbered scan of a
            # patient declared mixed or primary was not run with that declaration
            found.append({"topic": "dentition_stage", "sources": ["clinical_input", r["result_id"]],
                          "codes": [f"clinical_input.dentition_stage={stage['value']}",
                                    "scan_segmentation=numbered_not_deferred"]})
        if r["kind"] == "cbct_analysis":
            age = doc["clinical_input"]["age_at_study"].get(r["study_key"])
            blocked = "qa.dentition.blocked=true" in r["module_blocks"]
            if age is not None and _age_months(age) < 18 * 12 and not blocked:
                # dental-ct blocks numbering under 18 (rule 3.6) by the age it reads; it did not read this one
                found.append({"topic": "age", "sources": ["clinical_input", r["result_id"]],
                              "codes": ["clinical_input.age_at_study=under_18", "qa.dentition.blocked=false"]})
        if r["kind"] == "ceph_analysis":
            age = doc["clinical_input"]["age_at_study"].get(r["study_key"])
            used = [c.split("=", 1)[1] for c in r["contents"] or [] if c.startswith("patient.age_years=")]
            if age is not None and used and used[0] != "null" and math.floor(float(used[0])) != _age_months(age) // 12:
                # the module chose its norms by another age than the clinician declared (compared in whole years)
                found.append({"topic": "age", "sources": ["clinical_input", r["result_id"]],
                              "codes": [f"clinical_input.age_at_study={_age_months(age) // 12}y",
                                        f"patient.age_years={used[0]}"]})
    return [{"contradiction_id": f"c{i}", "topic": c["topic"], "sources": c["sources"], "codes": c["codes"],
             "resolved": False} for i, c in enumerate(found, start=1)]


def assess(doc: dict, validation_of: dict) -> list[dict]:
    """One output record per row of the matrix. `validation_of[(module, version)]` -> validation state.

    An output is available only when every result it rests on is usable: a file the platform did not accept, a
    module's refusal, a clinician's rejection, a block of the whole result, a missing declaration or an
    unresolved contradiction makes it `not_assessed` with that reason and the codes behind it. The order of these
    checks is the order of this function."""
    present = {s["modality"] for s in doc["studies"]}
    studies = {s["study_key"]: s for s in doc["studies"]}
    clinical = doc["clinical_input"]
    contra = {rid for c in doc["contradictions"] for rid in c["sources"] if rid != "clinical_input"}
    out = []
    for row in matrix()["outputs"]:
        missing = [f"missing={m}" for m in row["requires"] if m not in present]
        missing += ["missing_any=" + "+".join(g) for g in row.get("requires_any", []) if not set(g) & present]
        if missing:
            out.append(_not(row, "data_missing", *missing))
            continue
        if "no_module" in row:
            out.append(_not(row, "no_module", "planned=" + row["no_module"].split(",")[0]))
            continue
        if "module_unavailable" in row:
            out.append(_not(row, "not_available_in_module_version", "module=" + row["module_unavailable"].split(" ")[0]))
            continue
        if row.get("platform_phase", 0) > matrix()["platform_phase_now"]:
            out.append(_not(row, "not_implemented_in_this_version", f"platform_phase={row['platform_phase']}"))
            continue
        modalities = {vocab.MODALITY_OF_KIND[k] for k in row["kinds"]}
        mine = [r for r in doc["module_results"] if studies[r["study_key"]]["modality"] in modalities]
        refused_files = [f"{r['result_id']}:{r['rejection']['code']}" for r in mine if not r["accepted"]]
        if refused_files:
            out.append(_not(row, "result_not_accepted", *refused_files))
            continue
        good = [r for r in mine if r["kind"] in row["kinds"]]
        if not good:
            out.append(_not(row, "data_missing", *(f"no_result={k}" for k in row["kinds"])))
            continue
        refusals = [f"{r['result_id']}:{c}" for r in good if r["refusal"] for c in r["refusal"]["codes"]]
        if refusals:
            out.append(_not(row, "module_refused", *refusals))
            continue
        rejected = [r["result_id"] for r in good if r["review"] == "rejected"]
        if rejected:
            out.append(_not(row, "rejected_by_clinician", *rejected))
            continue
        whole = [f"{r['result_id']}:{b}" for r in good for b in r["module_blocks"] if b.startswith(WHOLE_RESULT_BLOCKS)]
        if whole:
            out.append(_not(row, "module_blocked", *whole))
            continue
        if "needs_contents_any" in row:
            have = {c for r in good for c in (r["contents"] or [])}
            if not have & set(row["needs_contents_any"]):
                out.append(_not(row, "data_missing", *(f"missing_any={c}" for c in row["needs_contents_any"])))
                continue
        waiting = []
        if "dentition_stage" in row.get("needs_clinical", []) and clinical["dentition_stage"] is None:
            waiting.append("clinical_input.dentition_stage=null")
        if "age" in row.get("needs_clinical", []):
            waiting += sorted({f"clinical_input.age_at_study.{r['study_key']}=null" for r in good
                               if r["study_key"] not in clinical["age_at_study"]})
        if waiting:
            out.append(_not(row, "awaiting_clinician", *waiting))
            continue
        clash = [r["result_id"] for r in good if r["result_id"] in contra]
        if clash:
            out.append(_not(row, "contradiction_unresolved", *clash))
            continue
        validation = _strictest_validation([validation_of[(r["module"], r["module_version"] or "unknown")]
                                            for r in good])
        mode = "clinical" if all(r["mode"] == "clinical" for r in good) else "research"
        review = _strictest_review([r["review"] for r in good])
        notices = []
        if validation == "not_validated":
            notices.append("not_validated_notice")
        if review != "confirmed":
            notices.append("automated_result_notice")
        if mode == "research":
            notices.append("research_mode")
        if doc["synthetic"] or any(r["synthetic"] for r in good):
            notices.append("synthetic_data")
        out.append({"output_id": row["id"], "assessment": "available",
                    "sources": sorted(r["result_id"] for r in good), "review": review, "validation": validation,
                    "mode": mode, "module_blocks": sorted({f"{r['result_id']}:{b}" for r in good
                                                           for b in r["module_blocks"]}),
                    "notices": notices})
    return out


def _not(row: dict, reason: str, *codes: str) -> dict:
    return {"output_id": row["id"], "assessment": "not_assessed", "reason": reason, "codes": list(codes)}


def clinical_view(doc: dict) -> list[dict]:
    """Brief 5.5: the clinical view holds only findings validated on the clinic's data, in clinical mode and
    confirmed by the clinician. On 2026-11-25 nothing qualifies, and an empty view is the right result."""
    return [o for o in doc["outputs"] if o["assessment"] == "available" and o["validation"] == "validated_clinic"
            and o["mode"] == "clinical" and o["review"] in ("confirmed", "confirmed_with_changes")]
