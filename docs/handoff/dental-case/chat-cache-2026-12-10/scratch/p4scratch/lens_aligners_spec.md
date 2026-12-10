# Lens specification — aligners (diagnostic inputs for dental-plan)

One page, before code (brief 6; `docs/phase5.md`, sections 4 and 9). Recorded as decision Д-177 under the user's
standing instruction of 2026-11-30; the user may change any line. Brief 6: «Елайнери. Діагностичні входи для
`dental-plan`: коронки й поверхні під атачменти, контакти для сепарації, корені й центри опору в системі скану, межі
кістки (у `dental-ct` межі переміщень порожні, доки я не затверджу запас), типи потрібних рухів». The lens gives the
inputs as the modules give them: it plans nothing, stages nothing, places no attachment, chooses no movement and
recommends no treatment; it measures nothing and compares nothing with a number of its own. A point (a centre of
resistance, an apex, an axis) is said as given or not, with the module's marks on it - its coordinates are the
planner's input, not a value a clinician reads. Its draft problem list: as lens 1 (`docs/phase5.md`, section 3) -
today «немає затверджених правил». Its layers: the teeth with their roots, the bone.

Not in the lens: the predictability coefficients of movements and the speed limits per aligner. They are parameters
of the planner (brief 6), taken only from a file the user approves, with sources - the values the user named earlier
are recorded, each `pending` with its source and scope, in `docs/planner-parameters-pending.md` (decision Д-3); none is
a finding of a case.

| No. | Question (brief 6) | Findings that answer it (module: its keys) | Not assessed when | Norm and its source |
| --- | --- | --- | --- | --- |
| A-1 | Crowns and surfaces for attachments | dental-seg, per tooth: its crown mesh (given, by its sha256), its closed crown, its surfaces (`not_implemented_in_this_version` today), its frame and crown axis (`requires_landmarks`), its gingival margin (given, closed or not), the objects on it as the module says them (an attachment, a bracket), its restoration and eruption | no scan of the jaw, or no result of dental-seg for it; the study's stage or age not declared; dental-seg's own null reasons | none |
| A-2 | Contacts for separation | dental-ct, per pair of neighbouring teeth (`pairs.interdental`): the contact gap (`contact_gap_mm`; not assessed below its resolution: `below_resolution`, `param_pending:resolution_limit_mm`), the contact to the crest (`contact_to_crest_mm`, with its limits), its verdict `papilla_risk` as it stands; dental-seg's contacts: none shown - its example writes an empty list with no reason, which says no absence (ЗК-24) | no CBCT, or no analysis; the result withheld or blocked; the study's stage or age not declared; a pair with a number dental-ct withholds | dental-ct's parameters, pending |
| A-3 | Roots and centres of resistance in the scan's frame | dental-ct's planner file in the scan's frame (`cbct_planner_scan_frame`), per tooth: whether its root, apex or apices, axis and centre of resistance are given, its root length and number of roots, the CEJ found or not, each with dental-ct's marks (`center_of_resistance` limited `param_pending:cres_root_fraction_*`; `registration` limited `handedness_undetermined`) | no CBCT with a scan visit; the registration of that visit's jaw not placed (`link_not_ready`: its identity or side waits, a contradiction); the study's stage or age not declared; dental-ct's own reasons | dental-ct's, pending (its process) |
| A-4 | Bone limits of movement | the same file: per tooth and side the envelope (`envelope_mm`, cervical, middle, apical) - not assessed until the user approves its margin (`param_pending:envelope_margin_mm`) | as A-3 | dental-ct's `envelope_margin_mm`, pending |
| A-5 | Types of movement needed | none: they need the target state (brief 7; `dental-plan`), which the case does not hold | always today (`not_in_v1`) | — |

Everywhere: as lens 1 - a value shown carries its module's words, its review state, its day, its link level and «не
валідовано — не для клінічних рішень»; a block of a module stays a block; a value held back is counted, never shown.
