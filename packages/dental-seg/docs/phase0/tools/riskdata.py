"""Risk register of dental-seg (ISO 14971-style, living document): Phase 0 draft 1 (1 Nov 2026), refreshed at the
audit fixes (13 Nov 2026, audit P2-01) and to be refreshed at every gate.

Severity scale (proposed, to confirm with the clinician in the risk-management plan):
  critical - can lead to irreversible wrong treatment (wrong tooth extracted or prepared, wrong-side procedure)
  serious  - reversible but significant wrong treatment, remake or treatment delay
  moderate - extra chair time, re-scan or re-planning
  minor    - report or cosmetic issue without clinical effect
Status: open - controls planned or partly in place, nothing verified; mitigated - the controls are in the code and
pass their tests, the residual risk stays until the verification rows pass on real data; verified - the verification
rows passed on real data; closed - the cause no longer exists (project risks). A status other than open names its
evidence (decisions, known issues, tests), and an open row may note what is in place. Probability is not estimated
before data exist.
"""

RISK_COLUMNS = ["id", "kind", "hazard", "cause", "harm", "severity", "controls", "verification", "status", "evidence"]
STATUSES = ("open", "mitigated", "verified", "closed")

RISKS = [
    ("H01", "hazard", "Wrong FDI number (sequence shift such as 45->44)",
     "missing teeth, primary/permanent confusion, partial scans, crowns, crowding",
     "wrong tooth moved, stripped, extracted or prepared", "critical",
     "numbering check as flag; numbering_uncertain; tooth-type classifier; chart prior disagreement flag; no silent renumbering; review routing",
     "ORT-07, EC-01, EC-05, EC-34, T-02, T-03, T-14", "open"),
    ("H02", "hazard", "Left/right (mirror) error for a whole arch or quadrant",
     "wrong side-to-quadrant table, global sign error, mirrored file, orientation flip",
     "wrong-side treatment", "critical",
     "data-verified handedness table with unit test; equivariance tests; cross-reference mirror detection; determinant checks; crown-chirality check",
     "CONV-02, CONV-03, IN-14, IN-15, IN-16, IN-17, IN-18, IN-19, IN-20, EC-24, T-13", "open"),
    ("H03", "hazard", "Upper/lower jaw label swap",
     "wrong filename or metadata, wrong inference",
     "quadrants 1<->3 and 2<->4 swapped; plan made for the wrong arch", "critical",
     "jaw inferred from geometry and compared with the label; conflict is a flag, never a silent remap",
     "CONV-03, CONV-04, IN-23, EC-24", "open"),
    ("H04", "hazard", "Wrong scale or units",
     "cm/inch/um exports, scanner software settings",
     "every millimetre metric wrong (IPR, widths, Bolton, space analysis, movements)", "serious",
     "ratio-based unit detection; every rescale flagged; ambiguous scale refused",
     "IN-06, EC-24, T-13", "open"),
    ("H05", "hazard", "Boundary spill onto a neighbour or the gingiva",
     "crowding, rotations, low resolution, processed scans",
     "wrong widths and IPR, wrong attachment position, aligner trim-line and collision errors", "serious",
     "full-resolution refinement; spill distance X in the bad-scan definition; boundary metrics; review",
     "ORT-02, ORT-03, EC-07, T-04, T-05, T-17", "open"),
    ("H06", "hazard", "Non-tooth labelled as a tooth (scan body, abutment, bracket, appliance, denture, cord, torus, artefact)",
     "objects and regions not in training labels; code 99 not typed; soft-tissue artefacts",
     "numbering errors; movement planned for hardware or a torus; implant site misread", "serious",
     "object classes and region classes; code 99 umbrella; never-a-tooth tests (tier A)",
     "PRO-02, EC-14, EC-16, EC-17, EC-22, EC-30, EC-35, EC-36, EC-37, T-10", "open"),
    ("H07", "hazard", "Hallucinated tooth, or a pontic counted as a natural tooth",
     "edentulous ridges, bridges, dentures",
     "wrong Bolton and space analysis; prosthetic plan for a non-existent tooth", "serious",
     "edentulous mode returning zero teeth; restoration field; pontic exclusion rule",
     "EC-11, EC-13, PRO-04, OUT-42", "open"),
    ("H08", "hazard", "Orientation failure (upside-down or anterior-posterior flip)",
     "heuristic failure on some lower jaws (41 of the 44 Teeth3DS+ import failures), closed models, partial scans",
     "wrong numbering and sides downstream", "critical",
     "two independent cues that must agree; candidate poses; orientation_uncertain defers the scan; chirality check",
     "CONV-05, IN-12, IN-13, IN-20, T-13", "open"),
    ("H09", "hazard", "Bad result without a flag (over-trust)",
     "uncalibrated confidence, flag thresholds too lax",
     "clinician accepts a wrong output", "serious",
     "calibrated confidences; flag recall target; uncertainty shown in the UI",
     "OUT-49, OUT-50, EC-33, T-14", "open"),
    ("H10", "hazard", "Wrong longitudinal reference",
     "lower arch reported as if bone-referenced; palate changed by expansion or growth",
     "wrong movement and predictability data; wrong judgement of treatment response", "serious",
     "relative_to always stated; palatal_reference_low_confidence; residual reported",
     "OUT-45, OUT-46, T-18", "open"),
    ("H11", "hazard", "Identity swap between visits or patients",
     "same-day rescans, initials shared by two patients, duplicates",
     "movement attributed to the wrong patient or tooth", "serious",
     "identity from the manifest only; pair verification",
     "EC-32, OUT-44, XC-01", "open"),
    ("H12", "hazard", "Preparation margin interpolated but presented as visible",
     "gingiva, cord, blood or saliva hide subgingival margins",
     "ill-fitting restoration", "serious",
     "per-segment visible|obscured|interpolated tags; metrics on visible segments only; clinician confirmation",
     "OUT-19, PRO-01, EC-15, T-09", "open"),
    ("H13", "hazard", "Tooth-frame chirality or sign error",
     "right-handed frame flips mesial/distal between sides; raw frame components reported",
     "movement or angle prescribed in the wrong direction", "critical",
     "mesial_direction from the quadrant; mandatory anatomical conversion; per-quadrant tests",
     "OUT-12, OUT-13, OUT-14, OUT-30", "open"),
    ("H14", "hazard", "Unvalidated or stale model released",
     "retraining without the gate; wrong weights shipped",
     "silent quality drop on every output", "serious",
     "statistical non-regression gate; model registry with hashes; rollback",
     "NFR-04, NFR-13", "open"),
    ("H15", "hazard", "Primary/permanent confusion in children",
     "no labelled mixed-dentition data; positional model; width overlap of E and 6",
     "wrong extraction or space-maintainer decision", "critical",
     "tooth-type classifier; flags; pediatric outputs not claimed while rows are no_data",
     "PED-05, PED-06, EC-05, EC-34", "open"),
    ("H16", "hazard", "Impression (negative) processed as a positive arch",
     "lab impression scans, inverted exports",
     "meaningless outputs used for planning", "serious",
     "impression detector; refusal with a flag",
     "EC-20", "open"),
    ("H17", "hazard", "Mesh repair changes geometry used for measurement",
     "hole filling counted as tooth surface; decimation shifts boundaries",
     "metric errors", "moderate",
     "index contract; added geometry reported separately",
     "IN-08, EC-23", "open"),
    ("H18", "hazard", "Kennedy class or surveying presented as definitive",
     "treatment intent unknown to the system",
     "wrong removable partial denture design", "moderate",
     "estimated status; stated assumptions; override field",
     "OUT-34, OUT-35", "open"),
    ("H19", "hazard", "Wrong or baked-in bite transform",
     "both-arch files, missing bite, manual articulation",
     "wrong occlusal metrics, splint or occlusal design", "serious",
     "transform kept separate and validated; flag when missing",
     "XC-02, EC-21, OUT-37, OUT-38, OUT-39, OUT-40, OUT-41", "open"),
    ("H20", "hazard", "Software-processed scan (virtual gingiva, filled holes)",
     "iTero-type processing, smoothing",
     "boundary placed at fake gingiva; wrong margin and trim line", "moderate",
     "processed-scan detector; separate slice; flag",
     "EC-26", "open"),
    ("H21", "hazard", "Privacy breach",
     "identifiers in logs, previews, archives or model metadata; non-anonymised scans sent to a pod",
     "patient privacy violation", "serious",
     "anonymize first; automated privacy scan; no dates or raw filenames in outputs; pods receive anonymised archives only",
     "IN-25, NFR-07, CONV-08", "open"),
    ("H22", "hazard", "Misleading positioning (autonomous claims)",
     "UI or document wording",
     "over-reliance on the system; change of regulatory class", "serious",
     "wording review at every gate",
     "NFR-18", "open"),
    ("H23", "hazard", "Missed tooth (false negative)",
     "fragments, partially erupted or small primary teeth, partial scans, teeth under hardware",
     "tooth absent from the plan; neighbours renumbered; wrong space analysis", "serious",
     "detection F1 target; a missed tooth makes the scan bad (OUT-50); review flags",
     "T-06, EC-02, EC-09, OUT-50", "open"),
    ("H24", "hazard", "Unchecked model labels enter training as human labels",
     "labeler 1.1 saves an opened prelabel as labeled; self-training without filters",
     "model errors reinforced; test contamination; silent quality drop", "serious",
     "collect downgrades unedited quick saves to auto; labeler 1.2 keeps auto until set; pseudo-label rules",
     "CONV-11, NFR-14, NFR-03", "open"),
    # ---------------------------------------------------------------- project risks
    ("P01", "project", "Split leakage between training and test", "teacher/student list mismatch (30.10); 3DTeethLand scans inside Teeth3DS+ splits",
     "invalid claims; wrong model adopted", "serious", "leakage assertion before every job; identical lists; cross-task overlap rule (D-21)",
     "NFR-02, NFR-03", "open"),
    ("P02", "project", "Pod results lost", "container disk instead of a volume; stop before download (30.10 CT run)",
     "lost compute and time", "moderate", "volume check; download and checksum before stop",
     "NFR-12", "open"),
    ("P03", "project", "Licence scope unclear", "Tsinghua, TeethAlign3D, STSR letters not filed; ditto letter may not cover Ferrara-owned sets; Align IP in Tsinghua data; existing exposure: the product baselines teeth3ds_v1 and main_v1 are already trained on Teeth3DS+ (letter not filed) and Poseidon3D (licence to confirm)",
     "product weights unusable or legal exposure", "serious", "conservative licence roles (D-17); manifest in model metadata; letters filed",
     "NFR-05", "open"),
    ("P04", "project", "Code branches A and B diverged", "parallel sessions 26-28.10",
     "merge regressions; duplicate label-status logic", "moderate", "merge in Phase 1 with all tests green; branch A archive needed",
     "CONV-07", "open"),
    ("P05", "project", "Optimistic baseline", "591 of 600 test scans scored; 9 orientation failures excluded",
     "over-claiming against 3DTeethSeg'22", "moderate", "re-score all 600 with the official code, failures counted",
     "T-07", "open"),
    ("P06", "project", "Clinic test too small", "30 scans", "gates on clinic data only indicative", "moderate",
     "grow towards ~140 scans; mark indicative", "T-21", "open"),
    ("P07", "project", "No data for pediatric, edentulous, prosthetic and periodontal rows", "public sets lack them; clinic not labelled",
     "requirements unverifiable", "serious", "no_data status disables claims; labelling plan (Q7); labeler update (D-20)",
     "PED-07, EC-05, EC-11, EC-15", "open"),
    ("P08", "project", "Annotation capacity", "one technician, clinician time", "schedule slip", "moderate",
     "active time recorded; prioritised batches", "NFR-16", "open"),
    ("P09", "project", "Scope breadth", "all specialties requested", "delays to the orthodontic MVP", "moderate",
     "phase gates; MVP first (Q10)", "NFR-04", "open"),
    ("P10", "project", "Inter-annotator floor unknown", "calibration batch not yet labelled twice",
     "thresholds below noise block good models", "moderate", "measure on batch_00_calib before boundary gates (T-23)",
     "NFR-16, T-23", "open"),
    ("P11", "project", "Single-scanner clinic data", "clinic uses Primescan only", "claims for other scanners unverified", "moderate",
     "per-scanner slices; no_data rows for missing scanners", "IN-09, EC-27", "open"),
    ("P12", "project", "3DTeethLand hidden test unavailable", "labels of the 100 test scans held by organisers",
     "landmark numbers not comparable with the leaderboard", "minor", "patient-level held-out split of the 240; report the official metrics too (D-21)",
     "T-08", "open"),
    ("P13", "project", "Self-training exhausted", "v2 equal to v1 on identical lists (30.10)", "improvement depends on labelled data", "moderate",
     "labelling plan; Tsinghua once the licence role is settled", "NFR-14", "open"),
    ("P14", "project", "Labeler cannot label the new classes", "labeler 1.1 supports 11-48 and 99 only",
     "Phase 2 rows for objects, primary teeth, tori and supernumeraries stay unscored", "serious",
     "pull a minimal labeler update forward into Phase 1-2 (D-20)", "OUT-21, PED-01, PER-04", "open"),
    ("P15", "project", "Network limits of the chat environment", "Zenodo, OSF and download.pytorch.org blocked in the container",
     "data steps only on pods; longer cycles", "minor", "pod scripts with SMOKE mode", "NFR-08", "open"),
    ("P16", "project", "Archive not read in Phase 0", "computer offline during Phase 0",
     "inventory based on project records, not code", "moderate", "attach the archive; re-check inventory at the start of Phase 1",
     "CONV-01, OUT-06, OUT-15", "open"),
]


# ---------------------------------------------------------------- refreshed at the audit fixes (13 Nov 2026, P2-01)
# id -> (status, evidence[, controls, cause]) laid over the Phase 0 rows; rows not named keep "open" with no evidence.
REFRESH = {
    "H01": ("open", "numbering check flags and never renumbers silently (U-04); numbering v2 not adopted (D-64); "
                    "tidy_last_molars changes flagged (D-78); T-03 on the 600: 80.0 % of scans with every number "
                    "correct against the target 90 % (G-31, G-33)"),
    "H02": ("mitigated", "side table conv-1 verified against the labelled Teeth3DS+ scans at the Phase 1 gate (CONV-02: "
                         "upper 888/888, lower 821/821; G-26; tests/dentalseg/test_ds_gate2.py); mirror equivariance "
                         "EC-24 20 of 20 with the mirror augmentation (run 2-4, D-65); no anatomical check against an "
                         "independent source yet (audit P2-05, the user's question Л-3)"),
    "H03": ("mitigated", "CONV-04 v1 in the pipeline (G-38): a flag for a jaw conflict or an unverifiable jaw, never a "
                         "renumbering (tests/dentalseg/test_ds_gate_decisions.py); Poseidon3D 34 of 34 swapped names "
                         "flagged, no false conflict (run 2-3); the 600 are in-sample for the rule (D-73); clinic test not "
                         "run; an unverifiable jaw keeps the review flag (G-58); a --jaw that contradicts the scan id "
                         "gets a refusal document (D-82, tests/dentalseg/test_ds_pipeline.py)"),
    "H04": ("mitigated", "the size gives mm, um and m only, cm and inch are refused until stated (D-75, G-20); "
                         "tests/dentalseg/test_ds_units.py: never a wrong unit at any size; every rescale or stated "
                         "unit flagged (R24)"),
    "H08": ("open", "two cues, candidate poses and deferral of an uncertain pose in the pipeline "
                    "(tests/dentalseg/test_ds_pipeline.py); 99 frame failures on the official scans analysed (CONV-05, "
                    "D-44); the second pass stays off (D-58)"),
    "H09": ("open", "confidence not calibrated: quality.confidence_scan is null (not_calibrated)"),
    "H13": ("mitigated", "mesial_direction follows the quadrant, checked by the validator (R05, invalid example I03) "
                         "and tests/dentalseg/test_conventions.py"),
    "H14": ("mitigated", "non-regression margins approved (T-20, G-29) and used by dentalseg compare; every model and "
                         "archive in models/registry.yaml with its sha256; pod outputs sealed on the pod (D-72, "
                         "tests/dentalseg/test_ds_podseal.py); the margins rest on two seed replicates (audit P2-06)"),
    "H15": ("open", "the declared case only: D-74, tests/dentalseg/test_ds_dentition.py; a child's scan nobody declared "
                    "is still numbered as permanent (K-38)",
            "the dentition stage is declared (per run or per scan): a mixed or primary dentition gets a refusal document "
            "with no numbers (D-74, G-55, G-57); no tooth-type classifier and no automatic cue (no sourced thresholds); "
            "pediatric outputs not claimed while rows are no_data",
            "no labelled mixed-dentition data (primary molars labelled as premolar positions in Teeth3DS+); positional "
            "model; width overlap of E and 6; nothing tells the stage unless it is declared"),
    "H17": ("mitigated", "mesh defects found and logged before the model, nothing deleted (D-49, "
                         "tests/dentalseg/test_ds_repair.py); EC-23 passed by teeth3ds_v1 (run 2-4); what is not "
                         "measured is null with a reason (D-80)"),
    "H21": ("mitigated", "anonymiser with the shared ID table (tests/test_anonymize.py); privacy scan of pod outputs "
                         "(D-50, tests/dentalseg/test_ds_privacyscan.py); synthetic names only and a repository guard "
                         "that reads file contents (D-71); git history rewritten (G-53); clinic scans stay on the "
                         "clinic Mac (G-06)"),
    "H23": ("open", "detection F1 on the 600: 0.9804 against the target 0.99 (D-45)"),
    "H24": ("mitigated", "collect turns opened-and-saved pre-labels back to auto (CONV-11, G-23, "
                         "tests/test_collect_conv11.py); preprocess skips auto, draft and deferred labels "
                         "(tests/test_preprocess.py)"),
    "P01": ("mitigated", "leakage assertion before every job; same-content IDs merged before the split (D-46, "
                         "tests/dentalseg/test_ds_leakage.py)"),
    "P02": ("mitigated", "D-72, tests/dentalseg/test_ds_podseal.py; run 2-5 is the first pod run that seals its "
                         "outputs",
            "download and checksum before stop: every pod run writes the sha256 of each archive and a registry entry "
            "for each model before it is packed, checked with shasum on the Mac before the pod stops (D-72)",
            "container disk instead of a volume; stop before download (30.10 CT run); the Phase 1 seed-replicate "
            "weights were lost with their pod (K-26); pods are erased when they stop (G-41)"),
    "P03": ("open", "permission letters are not filed in the repository (audit P2-12)"),
    "P04": ("closed", "merged in Phase 1 with all tests green (CONV-07); branch A's archive no longer looked for "
                      "(G-21); one repository since November 2026"),
    "P05": ("closed", "all 600 scored with the official aggregation at the Phase 1 gate, 0 failed (K-03 closed)"),
    "P16": ("closed", "the archive was read at the start of Phase 1 (docs/phase1/inventory-check.md)"),
}

NEW_RISKS = [
    ("P17", "project", "Module state split between chat archives and the repository",
     "work done in chats without write access to the repository; zip archives taken as the source",
     "decisions and code lost, duplicated or contradicted; a review sees an old state", "serious",
     "the repository is the only source (root CLAUDE.md and the project's instruction); work from chats is applied as "
     "commits; every module's state file is updated before a session ends",
     "NFR-01", "mitigated",
     "audit P1-01: the work of 6-8.11 is on main (merge 3066107), checked 13.11; dental-tmj-mri still has commits "
     "made in chats that wait to be applied"),
    ("P18", "project", "A rule or threshold chosen on the test set",
     "the two-cue jaw rule was formulated after six misses on the 600 official test scans were seen (D-43)",
     "in-sample results reported as independent; a gate passed on the data a rule was tuned on", "serious",
     "rules and thresholds fixed on training data only (out of fold) with the training list's hash; results on lists "
     "a rule has seen marked in-sample; gates judged on lists it has not seen",
     "D-73, T-13", "mitigated",
     "D-73: every 600-scan jaw result marked in-sample, T-13 rests on Poseidon3D and the clinic test; the "
     "small-fragment threshold (D-68) goes through the pipeline on a pod before any adoption (G-51)"),
]


def _refresh(rows):
    out = []
    for r in rows:
        r = tuple(r) + (("",) if len(r) == len(RISK_COLUMNS) - 1 else ())
        if r[0] in REFRESH:
            status, evidence, *more = REFRESH[r[0]]
            r = list(r)
            r[8], r[9] = status, evidence
            if more:
                r[6] = more[0]
            if len(more) > 1:
                r[3] = more[1]
            r = tuple(r)
        out.append(r)
    return out


RISKS = _refresh(RISKS + NEW_RISKS)
