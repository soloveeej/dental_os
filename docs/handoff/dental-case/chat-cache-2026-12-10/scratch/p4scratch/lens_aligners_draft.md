# Lens specification — aligners (DRAFT; to docs/lenses/aligners.md after phase 5's first commits)

One page, before code (brief 6: «Елайнери. Діагностичні входи для dental-plan: коронки й поверхні під атачменти,
контакти для сепарації, корені й центри опору в системі скану, межі кістки (у dental-ct межі переміщень порожні, доки
я не затверджу запас), типи потрібних рухів. Коефіцієнти передбачуваності рухів і ліміти швидкості на елайнер —
параметри планувальника…»). Recorded as decision Д-1xx under the user's standing instruction; the user may change any
line. The lens gives the diagnostic inputs `dental-plan` would take for aligners - as the modules give them; it plans
nothing, stages nothing, chooses no attachment and no movement, recommends no treatment. Its draft problem list: as
lens 1. Its layers: the teeth with their roots, the bone.

| No. | Question | Findings that answer it (module: its keys) | Not assessed when | Norm |
| --- | --- | --- | --- | --- |
| A-1 | Crowns and surfaces for attachments | dental-seg: per tooth whether its crown mesh is given (`crown_mesh`, by its sha256), its closed crown and surfaces (null today: `not_implemented_in_this_version`), its frame and crown axis (null: `requires_landmarks`) | no scan, no result; the study's stage or age not declared; dental-seg's own reasons | none |
| A-2 | Contacts for separation (IPR) | dental-seg: per tooth its contacts (an empty list with no reason says no absence: ЗК-24, not shown); dental-ct: per pair of neighbours `pairs.interdental` - the contact gap (`contact_gap_mm`; not assessed below its resolution: `below_resolution`, `param_pending:resolution_limit_mm`) and the contact to the crest (`contact_to_crest_mm`, with its limits) | as A-1; no CBCT | none |
| A-3 | Roots and centres of resistance in the scan's frame | dental-ct's planner file in the scan's frame (`cbct_planner_scan_frame`): per tooth whether its root, apex, axis and centre of resistance are given, its root length and number of roots, each with dental-ct's marks (`center_of_resistance` limited `param_pending:cres_root_fraction_*`; the registration's `handedness_undetermined`) | no CBCT with a scan visit; the fusion's pair not placed; dental-ct's own reasons | dental-ct's, pending (its process) |
| A-4 | Bone limits of movement | dental-ct's planner file: per tooth and side the envelope (`envelope_mm`) - not assessed until the user approves its margin (`param_pending:envelope_margin_mm`) | as A-3 | dental-ct's `envelope_margin_mm`, pending |
| A-5 | Types of movement needed | none: they need the target setup (block 3 of `dental-plan`, Р-15), which does not exist | always today: `not_in_v1` | - |

Not in this lens: the planner's predictability coefficients and per-aligner limits - parameters of `dental-plan`
(Д-3; `docs/planner-parameters-pending.md`, every value pending with its source and scope), not findings of a case.
Needs: a finding entity for a pair of teeth (dental-ct's `pairs`), the contract's rows for the planner files'
kinds (`cbct_planner_scan_frame`), a point given or not as a finding (its coordinates are not a value of a lens).
