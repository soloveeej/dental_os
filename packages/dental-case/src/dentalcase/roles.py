"""Roles in the data model and the API (requirement PLT-SEC-01; brief, section 3; decisions Г-7, Р-2).

Every API call of the platform takes an actor and is checked against one table. The patient's interface comes
with phase 7; until a clinician has reviewed a study, the patient sees only the own files and the processing
state (decision Р-2). The admin runs the installation and makes no clinical decision.
"""
from __future__ import annotations

from dataclasses import dataclass

ROLES = ("clinician", "assistant", "patient", "admin", "auditor")

PERMISSIONS = {
    "intake": ("clinician", "assistant"),                  # bring files into a case
    "answer_question": ("clinician", "assistant"),         # which study a file is (an intake question)
    "declare_clinical_input": ("clinician", "assistant"),  # an assistant's declaration needs the clinician's confirmation
    "run": ("clinician", "assistant"),                     # start the orchestrator
    "view_case": ("clinician", "assistant", "auditor"),    # the case, its findings and statuses
    "view_own_processing": ("patient",),                   # own files and processing state only (Р-2)
    "read_logs": ("auditor", "admin"),
    "manage_installation": ("admin",),
    "review_finding": ("clinician",),                      # confirm or reject a finding (phase 3)
}


class PermissionDenied(PermissionError):
    def __init__(self, permission: str, role: str):
        super().__init__(f"{role} may not {permission}")
        self.permission, self.role = permission, role


@dataclass(frozen=True)
class Actor:
    """Who acts: a role and a pseudonymous id of the person (never a name)."""
    role: str
    id: str

    def __post_init__(self):
        if self.role not in ROLES:
            raise ValueError(f"unknown role {self.role!r}")


def may(actor: Actor, permission: str) -> bool:
    return actor.role in PERMISSIONS[permission]


def require(actor: Actor, permission: str) -> None:
    if permission not in PERMISSIONS:
        raise ValueError(f"unknown permission {permission!r}")
    if not may(actor, permission):
        raise PermissionDenied(permission, actor.role)


def declared_by(actor: Actor, confirmed_by: Actor | None = None) -> str:
    """The `declared_by` of a clinical declaration: the clinician's own, or the assistant's with the clinician's
    confirmation; anything else is refused."""
    require(actor, "declare_clinical_input")
    if actor.role == "clinician":
        return "clinician"
    if confirmed_by is None or confirmed_by.role != "clinician":
        raise PermissionDenied("declare_clinical_input without the clinician's confirmation", actor.role)
    return "assistant_confirmed_by_clinician"


def patient_view(doc: dict, actor: Actor) -> dict:
    """What a patient may see of the own case before review (Р-2): the studies and their files, the processing
    state; no finding, no output, no contradiction."""
    require(actor, "view_own_processing")
    return {"case_id": doc["case_id"],
            "studies": [{"study_key": s["study_key"], "modality": s["modality"],
                         "files": len(s["result_ids"]) + len(s["attachments"])} for s in doc["studies"]],
            "results_read": sum(1 for r in doc["module_results"] if r["accepted"]),
            "results_not_read": sum(1 for r in doc["module_results"] if not r["accepted"])}
