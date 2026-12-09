"""docs/architecture.md: the dental-ct contracts after stages 2-5 of its audit of 17.11.2026 (on main of 25.11.2026).
usage: root_arch2.py <worktree> <minutes of the dental-ct suite>"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "docs" / "architecture.md"
minutes = sys.argv[2]
s = p.read_text(encoding="utf-8")
reps = [
("""  both on the dental-ct phantom pair, `tests/test_seg_ct_fusion.py`), and writes, under `fusion/`,
  `<case>_fusion.json` (`ct_fusion.v0.2`), roots, apices and centres of resistance in the scan frame
  (`<stem>_planner_scan_frame.json`, `planner_export.v1`) and per-tooth STL for the planner. It runs only
  with a confirmed orientation and outside rule 3.6 (R-FUS-06). The current dental-ct outputs
  (`ct_analysis.v0.2`, `ct_segmentation.v0.2`, `ct_fusion.v0.2`, `planner_export.v1`) have no schema yet;
  the schemas in `packages/dental-ct/src/dentalct/schemas/` (`ct_result.v3`, `planner_export.v2`,
  `run_manifest.v1`) are not written by the code yet.
""",
"""  both on the dental-ct phantom pair, `tests/test_seg_ct_fusion.py`), and the dental-seg document next to them:
  a scan the document marks `deferred`, one not in millimetres or a document not shaped as dental-seg writes it is
  refused; `auto` / `draft`, an unknown status, an uncertain orientation or no document are said in the report and
  in `fusion.json`; only dental-seg's own codes reach the outputs, and a scan is named by its place on the command
  line, never by its file name. A mirrored copy of each jaw's scan is registered too and both are measured without
  their numbers: the copy fitting better than the crowns' own fit flags the jaw `possibly_mirrored`, a difference
  within it leaves it `undetermined` (`handedness_undetermined`); either limits the jaw's teeth for the planner.
  The CBCT tooth numbers change only by the changes a doctor confirms (`--confirm-renumbering … --by`, R-FUS-01),
  never one that merges two teeth. It writes, under `fusion/`, `<case>_fusion.json` (`ct_fusion.v0.2`; the scan
  inputs with the sha256 of their files and documents, the scan's numbering proposal), roots, apices and centres
  of resistance in the scan frame (`<stem>_planner_scan_frame.json`, `planner_scan_frame.v1`; files written before
  25.11.2026 carry `planner_export.v1`) and per-tooth STL for the planner. It runs only with a confirmed
  orientation and outside rule 3.6 (R-FUS-06). The current dental-ct outputs (`ct_analysis.v0.2`,
  `ct_segmentation.v0.2`, `ct_fusion.v0.2`, `planner_export.v1`, `planner_scan_frame.v1`) have no schema yet; the
  schemas in `packages/dental-ct/src/dentalct/schemas/` (`ct_result.v3`, `planner_export.v2`, `run_manifest.v1`)
  are not written by the code yet (dental-ct audit of 17.11.2026, P1-01 … P1-03, P2-12).
- **dental-ct outputs for the planner** — `<ID>_planner.json` (`planner_export.v1`, CBCT, LPS mm) and the
  scan-frame file above. Every dental-ct JSON carries `validation` (`state: not_validated`,
  `for_clinical_decisions: false`, `validated_on_sirona: false`, `uncertainty_intervals: false`,
  `volume_review_recorded: false`); both planner files are written only with exactly that block, and they and
  `fusion.json` carry a `qa` block (audit P1-07). No surface of a canal is exported, neither as a file nor inside a
  bone's surface (R-SEG-13, audit P1-08). `<ID>_ct.json` (`ct_result.v3`) is specified, not written.
- **Label codes above 90** — module-specific, never mixed: dental-seg (`label_codes.csv`) 99 object, 100 base,
  101 palate, 102 soft tissue, 103 artifact, 104 torus or exostosis, 2xx supernumerary teeth; dental-ct
  (`dentalct/labels.py`) 90 and 91 teeth without numbers (upper, lower), 92 a canal without its side, 101
  nasopalatine canal, 102 mental foramen, 103 and 104 incisive canals, 105 lingual canal, 100 + FDI a tooth's pulp.
  Neither module reads the other's codes; a shared table with a namespace is for `dental-core` (dental-ct audit
  P2-06).
"""),
("`uv run pytest packages/dental-ct/tests` (synthetic phantoms, ≈2–4 min)",
 f"`uv run pytest packages/dental-ct/tests` (synthetic phantoms, ≈{minutes} min on two cores)"),
]
for a, b in reps:
    assert s.count(a) == 1, a[:70]
    s = s.replace(a, b)
p.write_text(s, encoding="utf-8")
print("ok")
