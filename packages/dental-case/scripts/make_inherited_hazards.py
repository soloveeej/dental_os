"""Write packages/dental-case/docs/hazards-inherited.csv: every hazard of the modules' registers -> whether the
platform's merging and display touch it -> the platform's control (step 0b, section 5: no module control is
weakened). The hazard words and severities are the modules' own; the mapping below is the engineer's and is
reviewed at each gate.

    python3 packages/dental-case/scripts/make_inherited_hazards.py .     # from the repository root

Sources: packages/dental-seg/docs/risk_register.csv, packages/dental-ct/docs/ct-analysis/phase3-hazards.csv,
packages/dental-tmj-mri/docs/risk-analysis.md (tables H1-H8 and R1-R25).
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
DONE = {"1a", "1b"}    # phases whose controls are in tests
P = ROOT / "packages"
C = {  # control patterns
 "carry": ("yes", "the platform shows this module's result", "PLT-ADP-04: the module's blocks, refusals and flags reach the case and the screen unchanged; a block of the whole result shows none of it (WHOLE_RESULT_BLOCKS); never a missing value read as normal (PLT-H06); on screen with phase 3", "1a, 3"),
 "number": ("yes", "tooth numbers from the module are shown and merged across modalities", "PLT-ADP-04 (module flags carried); numbered outputs only with the clinician's dentition stage and age (needs_clinical); a numbered scan of a child declared mixed or primary is a contradiction (PLT-H12); a numbering step runs only with the stage and the age declared at its study, which reach the modules the way they take them: dental-seg `--dentition` (and a scan name it takes), dental-ct `confirm-age` (PLT-RUN-04, 1b, test_orchestrate); the tooth correspondence across modalities in phase 2", "1a, 1b, 2"),
 "side": ("yes", "sides from several modules meet in one model", "PLT-LAT-01..04 (phase 2, PLT-H02); in 1a every result carries its own side status (laterality.side_confirmed) and an unconfirmed orientation of dental-ct blocks the whole result", "1a, 2"),
 "identity": ("yes", "the platform puts studies of one patient together", "PLT-ID-01 and PLT-H01 (phase 2: cross-checks, pair_inconsistent stops the merge); in 1a identity comes from the manifest only and each result keeps the module's own pseudonym (subject); in 1b a part of a study (a label map, a record) joins only the study the clinician's answer names (an assistant's answer only with the clinician's confirmation), and a study answered with two modalities stays a question (test_intake)", "1b, 2"),
 "scale": ("yes", "the platform will place module geometry in one frame", "PLT-REG-01..04 and PLT-H03 (phase 2); module scale flags carried in 1a (PLT-ADP-04)", "2"),
 "fusion": ("yes", "the platform shows the merged roots and crowns", "the merged output waits for phase 2 (platform_phase 2: PLT-REG-04, step 0a ЗК-03..07); link levels and residual limits (PLT-H03)", "2"),
 "time": ("yes", "studies of different dates meet in one model", "PLT-TIME-01 and PLT-H04 (phase 2: state as of a date, the age of each layer); in 1a a module that gives no date has days_from_anchor null with its reason", "2"),
 "validation": ("yes", "the platform displays findings", "PLT-VAL-01 and PLT-H05: the validation state of every module version, the not-validated notice on every output; the clinical view is empty until a module is validated on the clinic's data (1a: validation_records.yaml empty, test_capabilities)", "1a"),
 "mode": ("yes", "the platform displays results of either mode", "PLT-H05/H16: the output's mode is clinical only when every source says so, research mode is a notice; PLT-RUN-02 passes --mode research to dental-ct (phase 1b, decision Г-5)", "1a, 1b"),
 "bias": ("yes", "the platform's screens and confirmation queue", "PLT-REV-01..02 and PLT-H14 (phase 3: no accept-all, evidence first); in 1a every output carries the automated-result notice until confirmed", "3"),
 "complete": ("yes", "the platform shows what was assessed", "PLT-H13: every output is either available or not assessed with a reason from a closed list (1a); the list of what was not assessed is on every screen (phase 3)", "1a, 3"),
 "privacy": ("yes", "the platform reads and stores the modules' outputs", "PLT-SEC-02 and PLT-H10: the guard over every file of the package, intake names instead of export names, no logs (1a, test_privacy); the orchestrator's state names no original file and no path of the machine, and a module's messages are kept with the machine's paths replaced and only through the privacy screen (1b, test_orchestrate); local only (decision Р-1)", "1a, 1b"),
 "versions": ("yes", "the platform reads module files of a given format", "PLT-ADP-01/02 and PLT-H07: only known formats and versions are accepted, the rest refused with a code (1a, test_adapters)", "1a"),
 "threshold": ("yes", "lenses and targets may show values against limits", "the platform holds no threshold of its own (PLT-LENS-01, PLT-H17, phase 5); pending parameters stay pending (docs/planner-parameters-pending.md)", "5, 6"),
 "words": ("yes", "the platform's own words on screen and in reports", "every shown word from the approved glossary (rule 5, PLT-H08; 1a: test_package checks every shown value has a term)", "1a, 7"),
 "review": ("yes", "the platform shows the module's review state", "PLT-ADP-03: the status map, an unknown status refused; the strictest review of the sources is shown (1a); the clinician's own review in phase 3 (PLT-REV-01)", "1a, 3"),
 "patient": ("yes", "the patient mode of the platform", "decision Р-2: the patient sees only own files and the processing state until review; patient mode in phase 7 (PLT-H08)", "7"),
 "mandible": ("yes", "the platform shows one bite", "PLT-H15: the mandible state is a property of each study (1a: mandible_state); occlusion only from a verified habitual occlusion (phase 3)", "1a, 3"),
 "licence": ("yes", "the platform's build profiles", "PLT-PROF-01: the product profile is not assembled until the user decides; a model enters it only with a recorded decision; dental-ceph, dental-tmj-mri and the face scan never (1a, test_profiles)", "1a"),
 "acquire": ("yes", "the platform says which data are missing", "a missing modality is stated as data missing (`missing=cbct`), never as a request to take a study; whether to irradiate stays the clinician's decision (brief, section 1: decision support only); wording from the approved glossary (PLT-H08)", "1a, 3"),
 "availability": ("yes", "the platform shows what a module did not deliver", "a module that did not run or failed is not assessed with its reason; nothing is substituted or guessed (PLT-H06, PLT-ADP-01); a step that did not run or failed says why, and one failure stops no other step (PLT-RUN-01, 1b, test_orchestrate)", "1a, 1b"),
 "module": ("no", "inside the module's own processing or development", "none needed from the platform: the module's own control stands; the platform carries any flag the module writes (PLT-ADP-04)", "-"),
}
rows = []
seg = {"H01": "number", "H02": "side", "H03": "side", "H04": "scale", "H05": "carry", "H06": "carry", "H07": "number",
       "H08": "side", "H09": "complete", "H10": "time", "H11": "identity", "H12": "carry", "H13": "side",
       "H14": "validation", "H15": "number", "H16": "carry", "H17": "scale", "H18": "carry", "H19": "mandible",
       "H20": "carry", "H21": "privacy", "H22": "words", "H23": "complete", "H24": "module"}
for r in csv.DictReader(open(P / "dental-seg/docs/risk_register.csv", encoding="utf-8")):
    key = seg.get(r["id"], "licence" if r["id"] == "P03" else "module")
    rows.append(("dental-seg", f"seg:{r['id']}", r["hazard"], r["severity"], key))
ct = {"H01": "carry", "H02": "carry", "H03": "number", "H04": "side", "H05": "scale", "H06": "identity", "H07": "time",
      "H08": "fusion", "H09": "carry", "H10": "carry", "H11": "complete", "H12": "threshold", "H13": "number",
      "H14": "carry", "H15": "bias", "H16": "validation", "H17": "complete", "H18": "carry", "H19": "carry",
      "H20": "complete", "H21": "carry", "H22": "carry", "H23": "carry", "H24": "privacy", "H25": "versions",
      "H26": "availability", "H27": "patient", "H28": "threshold", "H29": "carry", "H30": "versions", "H31": "mode",
      "H32": "words", "H33": "validation", "H34": "acquire", "H35": "fusion", "H36": "validation"}
for r in csv.DictReader(open(P / "dental-ct/docs/ct-analysis/phase3-hazards.csv", encoding="utf-8-sig")):
    rows.append(("dental-ct", f"ct:{r['id']}", r["hazard"], r["severity"], ct[r["id"]]))
tmj = {"H1": "carry", "H2": "carry", "H3": "side", "H4": "identity", "H5": "scale", "H6": "privacy", "H7": "complete",
       "H8": "carry", "R1": "side", "R2": "carry", "R3": "carry", "R4": "carry", "R5": "complete", "R6": "carry",
       "R7": "number", "R8": "bias", "R9": "privacy", "R10": "carry", "R11": "module", "R12": "carry", "R13": "complete",
       "R14": "time", "R15": "versions", "R16": "threshold", "R17": "module", "R18": "module", "R19": "identity",
       "R20": "scale", "R21": "complete", "R22": "carry", "R23": "words", "R24": "review", "R25": "carry"}
text = (P / "dental-tmj-mri/docs/risk-analysis.md").read_text(encoding="utf-8")
for line in text.splitlines():
    m = re.match(r"^\| (H\d|R\d+) \| (.+?) \| (.+?) \|", line)
    if m and m.group(1) in tmj:
        sev = re.search(r"\bS\d\b", line)
        rows.append(("dental-tmj-mri", f"tmj:{m.group(1)}", m.group(2).strip(), sev.group(0) if sev else "see module",
                     tmj[m.group(1)]))
ids = [r[1] for r in rows]
assert len(ids) == len(set(ids)) == 42 + 36 + 33, (len(ids), len(set(ids)))
# tmj R7 is about osseous norms of a child (not tooth numbers): carried, with the age contradiction checks
out = ROOT / "packages/dental-case/docs/hazards-inherited.csv"
with open(out, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["source", "id", "hazard", "module_severity", "touches_platform", "where", "platform_control", "phase", "status"])
    for src, i, hz, sev, key in rows:
        touches, where, control, phase = C[key]
        if i == "tmj:R7":
            control = "PLT-ADP-04 (the module's paediatric mode and blocks carried); the clinician's age declared per study and compared where a module states its own (1a: ceph, dental-ct)"
        phases = [x.strip() for x in phase.split(",") if x.strip() != "-"]
        status = ("not_applicable" if touches == "no" else "in_test" if phases and all(x in DONE for x in phases)
                  else "partly_in_test" if any(x in DONE for x in phases) else "planned")
        w.writerow([src, i, hz, sev, touches, where, control, phase, status])
print(len(rows), "rows ->", out)
from collections import Counter
print(Counter(r[4] for r in rows))
