"""docs/architecture.md: the dental-ct contracts as the code has them after stages 2-3 of the audit of 17.11.2026."""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "docs" / "architecture.md"
s = p.read_text(encoding="utf-8")
a = """- **Fusion** — `dentalct fusion` consumes the `crowns` output of `alignerseg predict` and writes
  roots, apices and centres of resistance in the scan frame (`<ID>_planner_scan_frame.json`,
  per-tooth STL) for the planner.
"""
b = """- **Fusion** — there is no command of its own: `dentalct analyze --scan <folder>` (and `dentalct run --scan`)
  read the per-tooth `crowns` STL of `alignerseg predict` and the dental-seg document next to them. A scan the
  document marks `deferred`, or whose mesh is not in millimetres, is refused (exit 2); `auto` / `draft`, an unknown
  status, an uncertain orientation or no document are said in the report and in `fusion.json`; a mirrored copy of
  the scan that fits as well flags the jaw `possibly_mirrored`. The CBCT tooth numbers change only by the changes a
  doctor confirms (`--confirm-renumbering … --by`, R-FUS-01). Outputs: `fusion/<ID>_fusion.json` (`ct_fusion.v0.2`)
  and `fusion/<ID>_planner_scan_frame.json` (`planner_scan_frame.v1`: roots, apices and centres of resistance in the
  scan frame, per-tooth STL with their sha256); the sha256 of the scan files and documents are in their
  `provenance.inputs.intraoral_scans` (dental-ct audit of 17.11.2026, P1-01 … P1-03).
- **dental-ct outputs for the planner** — `<ID>_planner.json` (`planner_export.v1`, CBCT LPS mm) and the scan-frame
  file above. Every dental-ct JSON carries `validation` (`state: not_validated`, `for_clinical_decisions: false`,
  `validated_on_sirona: false`, `uncertainty_intervals: false`, `volume_reviewed: false`) and both planner files a
  `qa` block; an export without them is refused (audit P1-07). No canal surface is ever exported (R-SEG-13, audit
  P1-08). `<ID>_ct.json` (`ct_result.v3`) and `planner_export.v2` are specified (schemas in
  `packages/dental-ct/src/dentalct/schemas/`) but not written yet; dental-ceph reads no dental-ct file today.
- **Label codes** — dental-seg (`label_codes.csv`) and dental-ct (`dentalct/labels.py`) give 101–104 different
  meanings (dental-seg: palate, soft tissue, artifact, torus; dental-ct: nasopalatine canal, mental foramen, incisive
  canals). Neither reads the other's codes today; a shared table with a module namespace is open (dental-ct audit
  P2-06).
"""
assert s.count(a) == 1, "the Fusion item changed on main"
s = s.replace(a, b)
a = "`uv run pytest packages/dental-ct/tests` (synthetic phantoms, ≈2–4 min)"
if s.count(a) == 1:
    s = s.replace(a, "`uv run pytest packages/dental-ct/tests` (synthetic phantoms, ≈20 min on two cores)")
p.write_text(s, encoding="utf-8")
print("ok")
