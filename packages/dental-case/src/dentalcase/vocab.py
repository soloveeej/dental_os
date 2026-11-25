"""Closed vocabularies of the case document (brief, sections 5.1, 5.3, 5.5).

A value outside these sets is an error, never a guess. Every term the interface shows has a glossary entry
(`glossary.yaml`); a new term is `proposed` until the user approves it.
"""
from __future__ import annotations

SCHEMA = "dental-case/0.1"
SCHEMA_VERSION = "0.1.0"

# The six modalities of brief section 4.1 that a module (or, for the face scan, a planned package) analyses.
MODALITIES = ("intraoral_scan", "cbct", "ceph", "tmj_mri", "photo", "face_scan")
# Data the platform keeps as attachments without analysis (decision Р-11).
ATTACHMENT_KINDS = ("panoramic", "periapical", "msct", "jaw_tracking", "other")
MODULE_OF_MODALITY = {"intraoral_scan": "dental-seg", "cbct": "dental-ct", "ceph": "dental-ceph",
                      "tmj_mri": "dental-tmj-mri", "photo": "dental-photo", "face_scan": None}

# Why a value is null. Each reason has a glossary term (`glossary.yaml`, id = the reason).
NULL_REASONS = (
    "data_missing",                     # the case has no study of a modality the value needs
    "not_available_in_module_version",  # the module cannot produce it in its current version
    "no_module",                        # data of a kind no module analyses (attachment)
    "module_refused",                   # the module wrote a refusal for this study
    "module_blocked",                   # the module wrote the output but blocked this part (verbatim codes)
    "awaiting_clinician",               # a declaration or confirmation of the clinician is missing
    "not_implemented_in_this_version",  # the platform does not do it yet (a later phase)
    "date_not_provided_by_module",      # the module gives no days_from_anchor (tmj P2-06, photo P2-01)
    "not_provided_by_module",           # the module's output has no such field
    "result_not_accepted",              # the platform refused the module's file (unknown format, version, status)
    "contradiction_unresolved",         # two sources disagree and nobody has decided
    "rejected_by_clinician",            # the clinician rejected the module's result
    "not_applicable",                   # the field has no meaning here (e.g. no previous version)
)

# Display vocabulary of the clinician's review (brief 5.5: proposed by the engineer, approved by the user).
# Status: proposed on 25.11.2026, not yet approved.
REVIEW_DISPLAY = ("unreviewed", "partially_confirmed", "confirmed", "confirmed_with_changes", "rejected")
REVIEW_ORDER = {"rejected": 0, "unreviewed": 1, "partially_confirmed": 2, "confirmed_with_changes": 3,
                "confirmed": 4}      # lower is stricter: an output shows the strictest of its sources

# Validation state, kept by the platform for every module version (brief 5.5). Changed only by the user's
# entry in the decision log with a link to a validation report.
VALIDATION_STATES = ("not_validated", "validated_public", "validated_clinic")
MODES = ("clinical", "research")

MANDIBLE_STATES = ("habitual_occlusion", "rest", "smile", "open_mouth", "unknown")
DENTITION_STAGES = ("permanent", "mixed", "primary")
DECLARED_BY = ("clinician", "assistant_confirmed_by_clinician")
FACE_SCAN_STATES = ("rest", "smile", "retractor", "unknown")

ASSESSMENTS = ("available", "not_assessed")
SEXES = ("female", "male", "unspecified")
NOTICES = ("not_validated_notice", "automated_result_notice", "research_mode", "synthetic_data", "numbers_withheld")
CONTRADICTION_TOPICS = ("dentition_stage", "age", "identity", "laterality", "tooth_presence", "date")
WITHHOLDS = ("numbers", "result")             # what an unresolved contradiction withholds
# Why the platform did not accept a module's file (the adapters and the profile).
REJECTION_CODES = ("not_json", "unknown_format", "unknown_version", "schema_invalid", "unexpected_keys",
                   "missing_keys", "unknown_status", "wrong_module", "clinic_study_without_protocol",
                   "module_not_in_profile", "identifier_suspect", "model_not_in_profile", "renumbered_from_scan")
PROFILES = ("personal_research", "product")

# The glossary term of each shown value: (vocabulary, term id prefix). Tests hold every value to a term.
GLOSSARY_PREFIX = {
    "NULL_REASONS": "", "REVIEW_DISPLAY": "review_", "VALIDATION_STATES": "validation_", "MODALITIES": "",
    "ATTACHMENT_KINDS": "attachment_", "MANDIBLE_STATES": "mandible_", "FACE_SCAN_STATES": "face_state_",
    "DENTITION_STAGES": "stage_", "SEXES": "sex_", "NOTICES": "", "CONTRADICTION_TOPICS": "topic_",
    "ASSESSMENTS": "", "REJECTION_CODES": "rejection_", "PROFILES": "profile_", "WITHHOLDS": "withholds_",
}

# Kinds of module result the adapters accept (one per accepted format).
RESULT_KINDS = ("scan_segmentation", "cbct_analysis", "cbct_fusion", "cbct_planner_lps", "cbct_planner_scan_frame",
                "ceph_analysis", "tmj_findings", "tmj_flags", "photo_analysis")
MODALITY_OF_KIND = {"scan_segmentation": "intraoral_scan", "cbct_analysis": "cbct", "cbct_fusion": "cbct",
                    "cbct_planner_lps": "cbct", "cbct_planner_scan_frame": "cbct", "ceph_analysis": "ceph",
                    "tmj_findings": "tmj_mri", "tmj_flags": "tmj_mri", "photo_analysis": "photo"}
