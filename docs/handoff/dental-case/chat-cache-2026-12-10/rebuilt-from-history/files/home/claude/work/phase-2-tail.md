## Independent review (01.12.2026) and what was done

A separate agent that wrote none of the code reviewed steps 3-5 of phase 2 read-only, on copies of the repository, on
01.12.2026 from 00:35 to about 01:30 Kyiv time (30.11 in UTC, the date the fixes' commit gives). It ran the 62
breakages of that day (62 of 62 caught) and 25 mutations of its own, of which 21 survived the tests, and reproduced its
findings with scripts on dental-ct's own phantoms (a germ phantom, a visit of one jaw, two meshes of one jaw, an OBJ
mesh). Every finding was fixed on 01.12 (decisions Д-9…Д-20, commit `f3df94e`); every surviving mutation is a breakage
of `scripts/breakages_phase2.py` now.

| No. | Finding | Severity | Fix |
| --- | --- | --- | --- |
| C1 | A pair the modules contradict (`pair_inconsistent`, `laterality_conflict`) or one waiting for the clinician kept an approximate link with a path: the avatar would draw a scan the modules disagree with | critical | Д-9: such a pair, and one an unresolved contradiction stops, keeps a semantic link with its reasons and no path |
| C2 | Teeth dental-ct flags as moved or limits in the scan's frame were placed `geometric`; the mark's words claimed a move | critical | Д-10: placed with their own transform, never above `approximate`; a crown fit flagged alone or a crown on no CBCT tooth «не суміщено»; the mark says what dental-ct says |
| C3 | A cycle above its closure bound lowered its edges, not their registrations and teeth | critical | a registration's level is never above its transform's after the cycles; a tooth never above its jaw |
| C4 | Teeth whose numbers dental-ct withholds (its rule 3.6 quadrant, a limited number) were placed and compared | critical | Д-13: «не суміщено» (`numbering_withheld`), out of the identity and of the tooth map's CBCT holders |
| M5, M6 | The dental-ct contract refused a planner file with `not_assessed` and a fusion of one jaw - dental-ct's own outputs | major | Д-12: contract 0.3.0 |
| M7 | Two meshes of one jaw in a visit: the last by name was fused | major | Д-11: `inputs_ambiguous`; only a PLY is fused |
| M8 | No time condition on a pair | major | Д-15: the `time` check (`scan_cbct_max_gap_days`, unset) |
| M9 | A stale case document was shown | major | Д-18: the page refuses it |
| M10 | dental-ct's `given_fits_better` read as «mirror excluded» and «side agrees» | major | Д-16: the words say what dental-ct's check says; `mirror_not_excluded` a mark of the pair |
| M11 | The tooth inventory available despite unresolved tooth contradictions; the merge for a fusion whose scan the case did not hold | major | Д-17: both read the links |
| M12 | 21 of the review's 25 mutations survived | major | each is a breakage now; the tests made stricter |
| minor | Fail-closed reading (dental-seg's flags or orientation missing, an unknown warning or limit of dental-ct's); the scan's units in the document check; a fusion step whose fusion file is refused; a CBCT frame from a refused result; dental-seg's canonical frame with an unsettled orientation; cycle points across the bodies; the parser's checks of the jaws and of the pairing (volume, labels, module version); two studies of one day chosen silently; the merge's limits; the run basis | minor | Д-19, Д-20 and the fixes named there |

## Re-check of the fixes (01.12.2026) and what was done

The same agent re-checked the fixes on a copy of `f3df94e`: the package's fast suite 401 passed, the combination
test passed, the repository tests 80 passed and 2 skipped (a copy is no git checkout; dental-photo has no environment
there); 17 of the 124 breakages, all caught; 10 mutations of its own, 3 caught. It found C2, C3, M5-M8, M10, M11 and
most minor points fixed, C1, C4, M9, M12 and two minor points partly fixed, and 4 major and 8 minor new findings.
Planting the variants of the brief's section 11 that phase 2 had not planted found one more (Д-21). All were fixed on
01.12 (decisions Д-21…Д-30, commit `{FIX2}`):

| No. | Finding | Severity | Fix |
| --- | --- | --- | --- |
| 1 | With every number of a jaw withheld by dental-ct the identity passed and the jaw was merged, resting only on numbers nobody assesses | major | Д-24: nothing compared is `not_assessed` (`teeth_compared=0`); the common teeth count only the numbers not withheld; a jaw placed with none of its teeth makes no merge |
| 2 | The scan's numbers were used and shown without the scan visit's declared stage and age | major | Д-25: the fusion step waits for them; a registration compares nothing and waits; the tooth map lists no number of such a study; the merge names the missing declaration |
| 3 | A failed fusion step still entered the case and placed the jaw | major | Д-26: a failed run's files stay in the case refused (`run_failed`) |
| 4 | A contradiction through another fusion of the same scan visit and CBCT did not stop the jaw | major | Д-27: two fusions of one pair are one pair; the link weighs every registration of the pair |
| 5 | One jaw's dental-seg mirror sign was applied to both jaws (dental-ct reads both jaws as one scan path) | minor | Д-28: the jaw's own, as dental-ct attributes it |
| 6 | The patient frame and the CBCT's link rested on an analysis an unresolved contradiction withholds; the tooth map listed its numbers | minor | Д-29 |
| 7 | The builder crashed on dental-ct's own `not_assessable` planner file beside a fusion | minor | Д-30: such a planner pairs with nothing (`planner_without_points`) |
| 8 | The run basis missed the dental-seg documents a fusion step reads | minor | Д-30: it holds every module file the intake took |
| 9 | The page validated nothing but staleness | minor | Д-30: it refuses a document its parser refuses |
| 10 | The page did not show the residuals per tooth the brief asks for (5.3) | minor | Д-30: each registration's crown fit and each tooth's residual |
| 11 | «пара узгоджена» claimed more than a comparison of tooth sets | minor | «розбіжностей у зубах не знайдено» |
| 12 | Seven of its mutations survived: no test held the scan-side stop, dental-seg's own mirror flags in the contradictions, the module's block of the patient frame's analysis, the tooth map without a withheld result, an unregistered jaw as a cause, a layer on its study's own day, the documents given in the hashes check | minor | each is a test and a breakage now |
| Д-21 | (found by planting a small field of view) A CBCT of one jaw made every pair `pair_inconsistent` with a contradiction per tooth out of view - a claim dental-ct does not make | major | what dental-ct's inventory does not assess is no difference: `not_assessed`, for the clinician |

{RECHECK2}

## Glossary 0.4.0

The terms proposed with phase 2 ({NEW_TERMS} of them, `src: proposed`) are approved with this gate under the user's
instruction of 30.11 (`docs/decisions.md`, 2026-12-01): glossary 0.4.0, {ALL_TERMS} terms, status `approved`. The
words a clinician reads most on the page of phase 2: «ознак дзеркалення не знайдено» (no sign of mirroring found -
dental-ct's mirrored copy fits worse; no verified side), «дзеркальну копію не виключено», «розбіжностей у зубах не
знайдено», «пара неузгоджена», «ідентичність не оцінено», «чекає на рішення лікаря», «нерозв'язана суперечність»,
«положення зуба на КПКТ і скані різне», «обмежено модулем», «номери, які модуль утримує», «залишок посадки коронок,
мм», «залишки по зубах, мм», «зсув, мм», «поворот, °». Any word may be changed later: a changed word makes a new
glossary version.

## Checks before the gate (brief, section 13)

| Check | Evidence | Status |
| --- | --- | --- |
| Every requirement has an ID, a test and a status; none «done by assumption» | `docs/requirements.csv`: the 12 rows of phase 2 tested (PLT-VAL-01 named its tests now); PLT-SYN-01 partial with what is planted and what is not | done |
| All tests of the platform and the packages touched passed; the repository's too | above, "Commands and results"; no other package changed | done |
| No number without its source and status; no clinical threshold the user did not approve | `params.yaml`: every bound `pending`, `value: null`; the tests set theirs inside the tests; dental-ct's numbers are dental-ct's (its pending parameters named as such) | done |
| Blocks and refusals of the modules reach the screen unchanged; no `null` shown as normal | the registrations keep dental-ct's flags, limits, errors and withheld quadrants as codes; every null has a reason (the parser) | done |
| No `not_validated` value without its mark; a test with dental-ct in `clinical` mode | «не валідовано» on every output, «межі не валідовано» on a geometric registration; `test_capabilities.py::test_mode_is_clinical_only_when_every_source_says_so` | done |
| Side: right and left only on confirmed sets; a mirrored input and a CBCT with unconfirmed orientation tested; no automatic mirroring | PLT-LAT-01…04 (the planted faults above); nothing is mirrored | done |
| Identity and time: a substitution, a stale and an undated study caught on synthetic data | the planted faults above | done |
| Every layer in 3D is a reference set or geometric with its residual recorded; approximate only marked and without measurements | the links and their levels (phase 2); the 3D scene itself is phase 3 | done for phase 2 |
| No identifiers in logs, reports and previews; pages work without network | `tests/test_privacy.py`, the guard (`scripts/guard_private_files.py`); `tests/test_page.py` | done |
| The `product` profile holds no non-commercial module or weights | `tests/test_profiles.py` | done |
| `docs/STATUS.md`, the decision log, `docs/architecture.md`, the project note and `claude/index.md` updated | this gate's commits | done |
| Read with the eyes of five specialists | below | done |

## Read with the eyes of five specialists (brief, section 13)

| Who | Would object to | What changed | What stays |
| --- | --- | --- | --- |
| Orthodontist | a scan of another patient's anatomy or a mirrored scan drawn on the CBCT; a tooth that moved between the CBCT and the scan drawn as if it had not; numbers of a child's visit used without its stage | a pair the modules contradict or a check cannot settle is not merged; a tooth dental-ct finds in another position is drawn with its own transform, «наближено», with dental-ct's move and turn on the page (planted: 0.8 and 2 mm, dental-ct measures 0.80 and 2.03 mm); the numbers of a visit wait for its stage and age | every bound is unset, so on a real case no link is geometric; at the phantom's grid dental-ct flags unmoved teeth too (turn 2-10°); occlusal values stay not assessed (dental-seg's occlusion phases are not built) |
| Implant surgeon | CBCT roots joined to scan crowns where dental-ct withholds a number or cannot see the jaw; the side of the volume | withheld numbers are neither placed nor compared; a jaw out of the CBCT's field of view is not compared and not placed; the merge is shown only for the jaws placed, with what keeps each from geometric | no planning; the side of a symmetric arch waits for the clinician, and the clinician's confirmation is phase 3 (the queue); dental-ct's own error at its phantom's known transform is up to 0.46 mm at the crown centres - the bound is the user's to set |
| Prosthodontist | a crown matched to the wrong CBCT tooth; a restoration read as a missing tooth | a crown on another CBCT tooth, or on none, is «не суміщено»; a CBCT tooth below the occlusal plane the scan lacks makes the identity not assessed, never a difference | dental-ct's depth for «below the plane» is its pending parameter (4.0 mm): the phantom's restored 16 sits at exactly that depth; occlusion not assessed |
| 3D registration engineer | a transform that is not rigid; a composition error; cycles; a frame across the two bodies; a fit statistic one tooth sets | rigid 4×4 only (det +1, tolerances from dental-ct's 6-digit rounding); paths within a body; a cycle lowers its registrations; the platform reproduces dental-ct's numbers to 0.0008 mm; the p95 bound is described as dental-ct defines it (one moved crown sets it) | the platform runs no registration of its own; the mirror check reads an asymmetry both studies show and cannot tell on a symmetric arch; no 3D scene yet |
| Regulatory specialist | thresholds invented; a check shown passed that was not run; decisions made without the user; what a module did not say claimed | every bound a [PARAM], unset, «не оцінено»; each check with its codes; every decision of the gate recorded with its reason (Д-1…Д-30) under the user's instruction of 30.11; what dental-ct does not assess is not turned into a finding (Д-21) | no clinical validation (synthetic data only, brief rule 9); the hazards are `in test`, none closed; the user's own confirmation of the gate and of glossary 0.4.0 is replaced by the instruction |

## Limits of phase 2

- Every bound is a parameter with no value (no source, brief rule 4): on a real case no link is `geometric`, every
  residual, closure and gap is «не оцінено».
- The clinician's confirmations (side, identity, the cause of a difference) do not exist in v1 yet: a pair that waits
  for the clinician is not merged until the confirmation queue of phase 3.
- dental-seg's real run is not shown (no registered weights): the scans' documents are dental-seg's own, written by
  `dentalseg import-v1` from the phantom's labels.
- Only a PLY scan is fused (an STL waits for ЗК-19); a small field of view is honoured as dental-ct's inventory says
  it; where dental-ct lists a tooth out of a partial field of view as missing, the platform shows that as dental-ct
  says it (a change request to dental-ct, ЗК-20: tell missing from out of view by the volume's extent).
- A child's primary teeth and an edentulous jaw are not planted (dental-ct's phantom builds permanent teeth and
  successor germs only).
- Synthetic data only (brief rule 9); ЗК-01…ЗК-20 are not sent to the module chats (Р-8).
