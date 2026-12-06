"""Closed vocabularies of the case document (brief, sections 5.1, 5.3, 5.5).

A value outside these sets is an error, never a guess. Every term the interface shows has a glossary entry
(`glossary.yaml`); a new term is `proposed` until the user approves it.
"""
from __future__ import annotations

# 0.2.0 (phase 1b review): the dentition stage is declared per study, as the age is; a 0.1.0 document is not read.
# 0.3.0 (phase 2): the clinician also declares each study's mandible state and day from the anchor (П-17, П-18);
# a module's own date is a field of its result, and a date contradiction withholds the study's date.
# 0.4.0 (phase 2): one coordinate system - each result's own facts (`observations`) and the files the platform gave
# the module (`given`); the registrations of dental-ct's fusion, the transforms, the frames, the cycles, the links of
# every dataset to the avatar and the tooth map (registration.py).
# 0.5.0 (phase 3): the files for display (`views`: dental-ct's reports and surfaces, Д-47), the modules' own words with
# their results (`module_notices`, Д-48), the clinician's decisions of the platform's review layer (`review`, Д-50): a
# pair's identity and side may be `confirmed_by_clinician`, a result `rejected_by_clinician`.
# 0.7.0 (phase 4): the face scan - dental-face's results (`face_scan`, `face_registration`), a face study's state
# from its result, the frames `face:<study>` with their scale, the registrations of a face scan with the upper jaw's
# scan and with another face scan (`face_registrations`), their edges among the transforms (a scale of their own),
# the link of every face study, the face surface among the views (faces.py; decisions Д-94…Д-96).
# 0.8.0 (phase 5): the findings (brief 5.5; findings.py, `findings.yaml`; decision Д-141) - each value a lens asks
# for, from each accepted result as its module gave it: entity, quantity, value, unit, frame, uncertainty, the
# module's status and own verdicts as codes; a value it did not give is null with its reason.
# 0.9.0 (phase 5, lens 2: aligners; decision Д-178): a finding of a pair of neighbouring teeth (`tooth_pair`: `fdi`
# and `fdi2`, in its module's namespace), the part `interdental` of dental-ct's analysis, the findings of dental-ct's
# planner file in the frame of a scan (`cbct_planner_scan_frame`).
# 0.10.0 (phase 5, lens 3: brackets; decision Д-197): an entry on the bracket lens; the findings of dental-ct's tables
# per pair of neighbouring teeth (`parallelism`, `root_proximity`), its mini-screw sites (`tad_sites`), its teeth's axis
# and crown tip and their bone envelope in the CBCT's frame, dental-seg's cervical zeniths and landmarks.
# 0.11.0 (phase 5, lens 4: implantology and augmentation; decision Д-212): an entry on the implant lens; the findings of
# dental-ct's sites of missing teeth (`implant_sites`) and its roots' relation to the sinus and the canal
# (`sinus_canal`), dental-seg's saddles and ridge; a value the contract lists of up to 61 characters with parentheses.
# 0.12.0 (phase 5, lens 5: prosthodontics; decision Д-223): an entry on the prosthodontic lens; the findings of
# dental-ct's restorations (`restorations`) and of its teeth's crown, root and bone values and crown tip against the
# occlusal plane, dental-seg's Kennedy class, surveying, denture landmarks, vibrating line and preparations.
# 0.13.0 (phase 5, lens 6: endodontics and restorative dentistry; decision Д-236): an entry on the endodontic lens; the
# findings of dental-ct's root-canal filling, pulp and sign near the apex and of its tooth's apex given or not.
# 0.14.0 (phase 5, lens 7: oral surgery; decision Д-258): an entry on the oral surgery lens; the finding of dental-ct's
# third molar's angle against its second molar (`eruption:winter_angle_deg`).
SCHEMA = "dental-case/0.14"
SCHEMA_VERSION = "0.14.0"

# The finding (Д-141): what it is of, in which frame, with which kind of uncertainty (brief 5.5: «95 %
# інтервал, розкид вибірок, немає»; a spread of samples is never renamed into a probability).
FINDING_ENTITIES = ("tooth", "tooth_pair", "jaw", "arch", "joint", "structure", "profile", "face", "smile", "rest",
                    "occlusion")
FINDING_FRAMES = ("cephalogram", "cbct", "scan", "photo", "mri")
UNCERTAINTY_KINDS = ("ci95", "range95", "sample_spread")   # brief 5.5; a value without any: an empty list

# The six modalities of brief section 4.1 that a module analyses.
MODALITIES = ("intraoral_scan", "cbct", "ceph", "tmj_mri", "photo", "face_scan")
# Data the platform keeps as attachments without analysis (decision Р-11).
ATTACHMENT_KINDS = ("panoramic", "periapical", "msct", "jaw_tracking", "other")
MODULE_OF_MODALITY = {"intraoral_scan": "dental-seg", "cbct": "dental-ct", "ceph": "dental-ceph",
                      "tmj_mri": "dental-tmj-mri", "photo": "dental-photo", "face_scan": "dental-face"}
# What a file is for at intake (brief 4.2): a role that names a modality is the study's own data (an intraoral scan
# with its jaw, which dental-seg needs in the scan's name); a part is a file a module needs beside them - dental-ct:
# the label map, its phantom record, the anonymiser's sidecar; dental-ceph: the landmarks file. An attachment's role
# is `attachment:<kind>`. `intraoral_scan` alone is the role of a dental-seg result; `face_scan` is the role of
# dental-face's results and of the surface its import wrote (taken only with the result that names it: Д-94).
ROLE_MODALITY = {"intraoral_scan": "intraoral_scan", "intraoral_scan_upper": "intraoral_scan",
                 "intraoral_scan_lower": "intraoral_scan", "cbct": "cbct", "cbct_labels": "cbct",
                 "cbct_record": "cbct", "cbct_sidecar": "cbct", "ceph": "ceph", "ceph_landmarks": "ceph",
                 "tmj_mri": "tmj_mri", "photo": "photo", "face_scan": "face_scan"}
# The fate of every file of an intake, and why a file is a question, in quarantine or not taken (shown on the page
# in glossary words). A file not taken stays in the inbox only: its bytes never enter the case folder.
INTAKE_FATES = ("module_result", "input", "attachment", "question", "duplicate", "quarantine", "refused")
INTAKE_REASONS = ("answer_not_a_candidate", "study_not_named", "study_of_another_modality", "archive_not_unpacked",
                  "type_unknown", "private_table", "identifier_suspect",
                  "face_scan_not_imported",     # a raw mesh answered as a face scan: `dentalface import` comes first
                  "face_result_missing")        # a surface dental-face wrote whose result is not in the case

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
    "no_tooth_registered",              # the jaws placed hold no tooth whose root may be joined (phase 2)
    "value_not_taken",                  # the module gave a value the case document cannot hold (phase 5, Д-173)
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
# what a clinician declares; a study nobody declared is `unknown` (П-18)
DECLARABLE_MANDIBLE_STATES = tuple(s for s in MANDIBLE_STATES if s != "unknown")
# a day from the anchor (days_from_anchor, docs/architecture.md: negative for an older study found later) is whole
# and within the span of the oldest age a declaration takes (1500 months, in days): a bound of the type, not a
# clinical number
DAYS_FROM_ANCHOR_SPAN = 45656
DENTITION_STAGES = ("permanent", "mixed", "primary")
DECLARED_BY = ("clinician", "assistant_confirmed_by_clinician")
FACE_SCAN_STATES = ("rest", "smile", "retractor", "unknown")

ASSESSMENTS = ("available", "not_assessed")
SEXES = ("female", "male", "unspecified")
NOTICES = ("not_validated_notice", "automated_result_notice", "research_mode", "synthetic_data", "numbers_withheld",
           "approximate_link", "limits_not_validated", "scale_unverified")
CONTRADICTION_TOPICS = ("dentition_stage", "age", "identity", "laterality", "tooth_presence", "date",
                        "tooth_numbering",
                        "face_state",       # two results of one face surface that say different states (phase 4)
                        "face_surface")     # one face surface that two studies hold (Д-134)
WITHHOLDS = ("numbers", "result", "date", "link")   # what an unresolved contradiction withholds (date: the study's
                                                    # place in time, never its results; link: the registration of two
                                                    # studies, never their own results)
# The files the orchestrator gave a module for a run, by role (`module_results[].given`; phase 2).
GIVEN_ROLES = ("cbct", "cbct_labels", "cbct_record", "scan_mesh", "scan_document", "ceph_landmarks")

# Phase 2: one coordinate system (registration.py; docs/phase2.md). Every value has a glossary term.
LEVELS = ("geometric", "approximate", "semantic")       # frames.LEVELS: from the best to the worst (brief 5.3)
REGISTRATION_CHECKS = ("common_teeth", "scan_document", "scan_hashes", "mirror_excluded", "cbct_side", "residual",
                       "identity", "time", "arithmetic",
                       # of a face scan's registration (phase 4; faces.py)
                       "face_inputs", "face_state", "face_region", "face_scale", "face_mirror", "face_fit",
                       "face_identity")
CHECK_STATES = ("passed", "failed", "not_assessed")
# brief 5.4: a contradiction of the sides blocks; no asymmetric feature both studies show (or no arbiter whose side its
# own module confirms) is `laterality_not_cross_checked`; `mirror_not_excluded` is a mark of the pair beside it
SIDE_STATES = ("agrees", "laterality_conflict", "laterality_not_cross_checked", "confirmed_by_clinician")
REGISTRATION_MARKS = ("mirror_not_excluded",)
IDENTITY_STATES = ("consistent", "pair_inconsistent", "not_assessed", "confirmed_by_clinician")
TOOTH_STATES = ("placed", "not_registered")
TOOTH_REASONS = ("crown_fit", "crown_on_other_tooth", "crown_on_no_tooth", "not_in_cbct", "module_flag_unknown",
                 "no_tooth_transform", "numbering_withheld")
TOOTH_MARKS = ("moved", "limited_by_module")
LINK_REASONS = ("semantic_in_v1", "not_implemented_in_this_version", "no_registration", "patient_frame_not_defined",
                "patient_frame_ambiguous", "side_not_confirmed", "other_cbct_defines_patient_frame",
                "occlusion_not_verified", "scan_frames_ambiguous", "pair_inconsistent", "laterality_conflict",
                "awaiting_clinician", "contradiction_unresolved", "no_result", "whole_result_withheld",
                "no_analysis",
                # of a face study (phase 4): two surfaces in one study; no registration that reaches a scan's upper
                # jaw; registered only with a scan whose own jaw is not placed; a registration whose inputs do not
                # hold (a surface not in the case, the scan's document withheld or not in millimetres); a
                # registration that another failed check of its own stops - the state of the scan placed on the
                # teeth, the region between two states, the fit (Д-133)
                "face_frames_ambiguous", "face_not_registered", "scan_not_placed", "face_inputs_failed",
                "face_state_failed", "face_region_failed", "face_fit_failed")
LINK_SIDES = ("confirmed", "not_confirmed") + SIDE_STATES
FRAME_KINDS = ("study", "scan", "canonical_arch", "patient", "named_system", "face_scan")
FRAME_STATES = ("defined", "not_defined", "ambiguous", "not_available", "not_settled")
NAMED_SYSTEMS = ("occlusal_plane", "frankfort_horizontal", "natural_head_position", "ceph_reference_3d")
FRAME_CONVENTIONS = ("lps", "scan_as_exported", "seg_canonical_upper", "seg_canonical_lower", "face_as_exported")
FRAME_UNITS = ("mm", "as_exported")         # a face scan's own units are millimetres only where its scale is verified
# Phase 4: the face scan (faces.py; docs/phase4.md). A face scan's scale: verified by an independent reference (the
# teeth of a scan the clinician confirmed as this patient's, within the platform's tolerance; or the scanner's
# passport calibration a clinician declared, where no registration with the teeth leaves it unconfirmed), declared
# and not confirmed by the teeth, contradicted by the teeth, or none of these (brief 8: «міліметри не припускаються»).
FACE_SCALE_STATES = ("verified", "declared", "unverified", "mismatch")
FACE_PAIR_KINDS = ("face_to_scan", "face_to_face")
FACE_METHODS = ("retracted_face_scan_teeth", "stable_region")       # dental-face's own names of its two methods
FACE_REGIONS = ("forehead_glabella",)       # the stable regions the platform knows, each with its source (Д-92)
FACE_START_KINDS = ("picked_pairs", "already_aligned")
FACE_MIRROR_VERDICTS = ("given_fits_better", "mirrored_copy_fits_better", "undetermined")    # dental-ct's words
TRANSFORM_METHODS = ("dental-ct_fusion", "dental-face_teeth", "dental-face_region")
TRANSFORM_UNITS = ("mm", "fixed_as_exported")   # the units of an edge's shift and residual: its `to` frame's
# Why the platform did not accept a module's file (the adapters and the profile).
REJECTION_CODES = ("not_json", "unknown_format", "unknown_version", "schema_invalid", "unexpected_keys",
                   "missing_keys", "unknown_status", "wrong_module", "clinic_study_without_protocol",
                   "module_not_in_profile", "identifier_suspect", "model_not_in_profile", "renumbered_from_scan",
                   "run_failed", "rejected_by_clinician",
                   "subject_of_another_case")      # a dental-face result under another pseudonym than the case's
PROFILES = ("personal_research", "product")

# Phase 3: the files for display (decision Д-47) and the platform's review layer (review.py; Д-50).
VIEW_ROLES = ("report", "surface")
VIEW_PROBLEMS = ("structure", "header", "size", "not_text", "not_html", "active_content",    # views.py (Д-58)
                 "content")         # a face surface whose numbers are no surface (phase 4)
DECISION_KINDS = ("pair_identity", "pair_side", "result_use", "lens_entry")     # lens_entry: phase 5 (Д-143)
DECISION_ANSWERS = ("same_patient", "another_patient", "mirrored_file", "anatomy_changed", "side_agrees",
                    "side_disagrees", "not_used", "entry", "revoked")
DECISION_STATES = ("applied", "stale", "not_applicable")
# How a module checked its input's quality (decision Д-64, brief 4.2; adapters.py).
QUALITY_CHECKS = ("own_rules", "headers_only", "not_checked", "not_applicable")

# The orchestrator (phase 1b; brief, section 9). The first six states are the brief's own list («у черзі,
# виконується, готово, чекає лікаря, відмова модуля, збій»); `blocked` is a step the platform does not run by a rule
# of its own, with the reason. A step's reasons say why it is not done, the first one sets its state.
STEP_STATES = ("queued", "running", "done", "awaiting_clinician", "module_refused", "failed", "blocked")
STEP_REASONS = (
    "awaiting_clinician",               # the declaration the step needs is missing (stage, age at the study)
    "clinic_study_without_protocol",    # the study is, or may be, the clinic's (decision Г-5, PLT-RUN-03)
    "no_registered_model",              # the step needs a model the module has none registered of
    "module_not_in_profile",            # the build profile does not take the module
    "not_implemented_in_this_version",  # the platform does not run this step yet (a later phase)
    "inputs_incomplete",                # a file the module needs is not in the study
    "inputs_ambiguous",                 # several files of one role in the study
    "tool_not_found",                   # the module's command is not installed where the platform looks
    "module_exit_nonzero",              # the module ended with an error code
    "no_module_output",                 # the module ended without a file the adapters know
    "whole_result_blocked",             # the module withheld its whole result by its own rule
    "results_not_accepted",             # the platform accepted none of the module's results (their codes are in the case)
    "phantom_not_confirmed",            # dental-ct did not find the phantom record holding: its results are not taken
    "platform_error",                   # the platform itself failed on this step
    "dependency_not_done",              # a step it needs first is not done (dental-ct's fusion: the CBCT's analysis,
                                        # the scan's dental-seg document)
    "run_differs_from_study",           # a fusion run's analysis is not the study's own (another volume, version or
                                        # configuration): its registration is not taken
)

# The glossary term of each shown value: (vocabulary, term id prefix). Tests hold every value to a term.
GLOSSARY_PREFIX = {
    "NULL_REASONS": "", "REVIEW_DISPLAY": "review_", "VALIDATION_STATES": "validation_", "MODALITIES": "",
    "ATTACHMENT_KINDS": "attachment_", "MANDIBLE_STATES": "mandible_", "FACE_SCAN_STATES": "face_state_",
    "DENTITION_STAGES": "stage_", "SEXES": "sex_", "NOTICES": "", "CONTRADICTION_TOPICS": "topic_",
    "ASSESSMENTS": "", "REJECTION_CODES": "rejection_", "PROFILES": "profile_", "WITHHOLDS": "withholds_",
    "STEP_STATES": "step_", "STEP_REASONS": "step_reason_", "INTAKE_REASONS": "intake_reason_",
    "INTAKE_FATES": "fate_", "LEVELS": "level_", "REGISTRATION_CHECKS": "check_", "CHECK_STATES": "check_state_",
    "SIDE_STATES": "side_", "REGISTRATION_MARKS": "mark_", "IDENTITY_STATES": "identity_",
    "TOOTH_STATES": "tooth_state_",
    "TOOTH_REASONS": "tooth_reason_", "TOOTH_MARKS": "tooth_mark_", "LINK_REASONS": "link_reason_",
    "LINK_SIDES": "link_side_", "FRAME_KINDS": "frame_kind_", "FRAME_STATES": "frame_state_",
    "NAMED_SYSTEMS": "system_", "VIEW_ROLES": "view_", "DECISION_KINDS": "decision_",
    "DECISION_ANSWERS": "answer_", "DECISION_STATES": "decision_state_", "QUALITY_CHECKS": "quality_",
    "VIEW_PROBLEMS": "view_problem_", "FACE_SCALE_STATES": "face_scale_", "FACE_PAIR_KINDS": "face_pair_",
    "FACE_REGIONS": "face_region_",
}   # dental-face's own names of its methods, starts and mirror verdicts are shown as its codes, as written

# Kinds of module result the adapters accept (one per accepted format).
RESULT_KINDS = ("scan_segmentation", "cbct_analysis", "cbct_fusion", "cbct_planner_lps", "cbct_planner_scan_frame",
                "ceph_analysis", "tmj_findings", "tmj_flags", "photo_analysis", "face_scan", "face_registration")
MODALITY_OF_KIND = {"scan_segmentation": "intraoral_scan", "cbct_analysis": "cbct", "cbct_fusion": "cbct",
                    "cbct_planner_lps": "cbct", "cbct_planner_scan_frame": "cbct", "ceph_analysis": "ceph",
                    "tmj_findings": "tmj_mri", "tmj_flags": "tmj_mri", "photo_analysis": "photo",
                    "face_scan": "face_scan", "face_registration": "face_scan"}
