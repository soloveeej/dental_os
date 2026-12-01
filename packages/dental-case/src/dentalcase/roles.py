"""Roles in the data model and the API (requirement PLT-SEC-01; brief, section 3; decisions Г-7, Р-2).

Every call that changes a case, runs something on it or shows it to a person takes an actor and is checked against
one table: the intake, the answers to its questions, the declarations, a run, the page. The library functions
under them (building, composing, reading the state) take none; the service with its read scopes comes later. The
patient's interface comes with phase 7; until a clinician has reviewed a study, the patient sees only the own
files and the processing state (decision Р-2). The admin runs the installation and makes no clinical decision.
An assistant's answer to an intake question and an assistant's declaration count only with a clinician's
confirmation: they decide which files are one study and what the modules are told.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

ROLES = ("clinician", "assistant", "patient", "admin", "auditor")
# A person's pseudonymous id: lowercase letters, digits, '-' and '_'; no run of five digits (it could be a card
# number). It reaches module records that name who confirmed (dental-ct `--by`), so it is never a name.
ACTOR_ID = re.compile(r"[a-z][a-z0-9_-]{0,31}")


def valid_id(text) -> bool:
    """A pseudonymous id: the whole text, no five digits in a row."""
    return isinstance(text, str) and ACTOR_ID.fullmatch(text) is not None and re.search(r"[0-9]{5}", text) is None

PERMISSIONS = {
    "intake": ("clinician", "assistant"),                  # bring files into a case
    "answer_question": ("clinician", "assistant"),         # which study a file is (an intake question)
    "declare_clinical_input": ("clinician", "assistant"),  # an assistant's declaration needs the clinician's confirmation
    "run": ("clinician", "assistant"),                     # start the orchestrator
    "view_case": ("clinician", "assistant", "auditor"),    # the case, its findings and statuses
    # a face scan's surface - a biometric identifier that is never de-identified (brief 10; PLT-SEC-03, PLT-H10):
    # the treating roles only, as dental-photo's `image.read` (its API: doctor, assistant); an auditor reads the
    # case's records and the logs, never the face itself (decision Д-102)
    "view_face": ("clinician", "assistant"),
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
        if not valid_id(self.id):
            raise ValueError("an actor id is lowercase letters, digits, '-' and '_' (at most 32, no five digits in a "
                             "row): a pseudonymous id, never a name")


def may(actor: Actor, permission: str) -> bool:
    return actor.role in PERMISSIONS[permission]


def require(actor: Actor, permission: str) -> None:
    if permission not in PERMISSIONS:
        raise ValueError(f"unknown permission {permission!r}")
    if not may(actor, permission):
        raise PermissionDenied(permission, actor.role)


def confirmed(actor: Actor, confirmed_by: Actor | None, permission: str) -> str:
    """Who stands behind a clinical answer or declaration: `clinician`, or `assistant_confirmed_by_clinician`;
    anything else is refused."""
    require(actor, permission)
    if actor.role == "clinician":
        return "clinician"
    if confirmed_by is None or confirmed_by.role != "clinician":
        raise PermissionDenied(f"{permission} without the clinician's confirmation", actor.role)
    return "assistant_confirmed_by_clinician"


def declared_by(actor: Actor, confirmed_by: Actor | None = None) -> str:
    """The `declared_by` of a clinical declaration: the clinician's own, or the assistant's with the clinician's
    confirmation; anything else is refused."""
    return confirmed(actor, confirmed_by, "declare_clinical_input")


def clinician_id(actor: Actor, confirmed_by: Actor | None) -> str:
    """The id of the clinician behind an answer or a declaration (the actor, or the one who confirmed)."""
    return actor.id if actor.role == "clinician" else confirmed_by.id


def patient_view(doc: dict, actor: Actor) -> dict:
    """What a patient may see of the own case before review (Р-2): the studies and their files, the processing
    state; no finding, no output, no contradiction."""
    require(actor, "view_own_processing")
    return {"case_id": doc["case_id"],
            "studies": [{"study_key": s["study_key"], "modality": s["modality"],
                         "files": len(s["result_ids"]) + len(s["attachments"])} for s in doc["studies"]],
            "results_read": sum(1 for r in doc["module_results"] if r["accepted"]),
            "results_not_read": sum(1 for r in doc["module_results"] if not r["accepted"])}
