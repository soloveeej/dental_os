"""Roles in the data model and the API (PLT-SEC-01): one permission table, checked on every call."""
from __future__ import annotations

import pytest

from dentalcase import roles


def test_every_permission_names_known_roles_only():
    for permission, who in roles.PERMISSIONS.items():
        assert who and set(who) <= set(roles.ROLES), permission


def test_the_admin_makes_no_clinical_decision_and_the_patient_sees_no_finding():
    clinical = ("intake", "answer_question", "declare_clinical_input", "run", "view_case", "review_finding")
    for permission in clinical:
        assert not roles.may(roles.Actor("admin", "a"), permission), permission
        assert not roles.may(roles.Actor("patient", "p"), permission), permission
    assert roles.may(roles.Actor("auditor", "x"), "view_case") and not roles.may(roles.Actor("auditor", "x"), "run")
    assert roles.PERMISSIONS["review_finding"] == ("clinician",)


def test_a_face_is_shown_to_the_treating_roles_only():
    """A face scan's surface is a biometric identifier (brief 10; PLT-SEC-03; decision Д-102): the clinician and the
    assistant, as dental-photo's `image.read` - never an auditor (who reads the case and the logs), an admin or,
    before phase 7, the patient role."""
    assert roles.PERMISSIONS["view_face"] == ("clinician", "assistant")
    assert set(roles.PERMISSIONS["view_face"]) < set(roles.PERMISSIONS["view_case"])
    for role in ("auditor", "admin", "patient"):
        assert not roles.may(roles.Actor(role, "x"), "view_face")


def test_an_assistants_declaration_needs_the_clinicians_confirmation():
    clinician, assistant = roles.Actor("clinician", "c"), roles.Actor("assistant", "s")
    assert roles.declared_by(clinician) == "clinician"
    assert roles.declared_by(assistant, confirmed_by=clinician) == "assistant_confirmed_by_clinician"
    with pytest.raises(roles.PermissionDenied):
        roles.declared_by(assistant)
    with pytest.raises(roles.PermissionDenied):
        roles.declared_by(assistant, confirmed_by=roles.Actor("assistant", "t"))


def test_the_patient_sees_only_own_files_and_processing(full_case):
    view = roles.patient_view(full_case, roles.Actor("patient", "p"))
    assert set(view) == {"case_id", "studies", "results_read", "results_not_read"}
    assert "outputs" not in view and "contradictions" not in view
    with pytest.raises(roles.PermissionDenied):
        roles.patient_view(full_case, roles.Actor("clinician", "c"))


def test_an_unknown_role_or_permission_is_refused():
    with pytest.raises(ValueError):
        roles.Actor("owner", "o")
    with pytest.raises(ValueError):
        roles.require(roles.Actor("clinician", "c"), "delete_everything")
