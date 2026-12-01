# Gate record — phase 3 (the avatar and the clinician's review)

Status: **built and checked; open until the formative check with the user at the workstation** - the one criterion
that needs the user (the standing instruction of 2026-11-30 replaces the user's confirmation of a gate, not a check
made with the user: `docs/phase3.md`). Glossary 0.5.0 stays a draft until then, since the check may change its words.
Written 2026-12-01, after the independent review, its fixes, the re-check of the fixes, its fixes and the final runs.
On 2026-12-01 (20:34) the user, told that the check is the one thing open, repeated the instruction to go on to the end:
the check is deferred, not replaced (Д-87) - the work goes on to phase 4, this criterion stays open, and the check's
findings are handled when the user makes it.

## Criteria (step 0b, section 8; `docs/gates/README.md`)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Every layer in 3D is a reference data set or geometric | `scene.py` (Д-46, Д-61, Д-75): the accepted surfaces dental-ct wrote of the CBCT that defines the patient frame, from its analysis that neither its module nor a contradiction withholds - nothing else; every other study listed with its link's level and reasons; with the shipped parameters no scan is geometric (Д-31). `tests/test_scene.py`; in a headless Chrome the page draws exactly the scene's surfaces, each asked for by its sha256, all of them or none, never mirrored (the patient's right structures on the screen's left), the scene of the day chosen (`apps/patient-viewer/tests/test_in_browser.py`) | done |
| The modules' caveats on every screen | every module's own words about its result (Д-48, Д-63, Д-70, Д-79), its codes, review status, validation state, mode (Д-80) and how it checked its input (Д-64) stand on the caveats panel with its data; the browser test holds every line of every accepted result's words on the screen, on the demo case and on a case without 3D data | done |
| The confirmation queue holds every confirmation the modules wait for | `confirmations.py` (Д-49, Д-57, Д-62, Д-68, Д-69, Д-78, Д-85): every waiting status of each module's own outputs and of every synthetic variant, each with the module's own tool as its documents name it; the platform's own requests (a declaration missing, a pair's identity, side or cause, a stop gone stale, a contradiction); what waits for the user per installation apart, not counted; `tests/test_confirmations.py` | done |
| A formative check with the user at the workstation | not run: needs the user (how to run it - below); deferred by the user's instruction of 01.12, not replaced (Д-87) | open |
| Independent review by a separate agent | 19 findings (the queue, the server, the review layer, the modules' words, the scene, the viewer, the tests), all fixed - Д-68…Д-80 | done |
| Re-check of the fixes | 1 major, 12 minor findings and 5 nits (9 of the 19 fixes verified, 10 incomplete), all fixed - Д-81…Д-86 | done |
| The list of deliberate breakages "N of N" | `scripts/breakages_phase3.py`: 206 of 206 caught (205 on `5cf941b`, the 206th on `66350d9`, below); the earlier phases' on the same code: phase 2 190 of 190, phase 1a 12 of 12, phase 1b 51 of 51 | done |

Commands and results (2026-12-01; each run in a fresh copy of its commit made by `git archive`, the repository's
environment importing the copy's code through `PYTHONPATH` (`dentalcase.__file__` checked in the copy of `66350d9`; in
the copies of the breakages every breakage applied to the copy's source was caught); the package suite with a fresh
`DENTAL_CASE_PHASE2_CACHE`; the breakages of phase 3 in one copy and those of phases 2, 1a and 1b in another, each with
a copy of the cache the tests made; up to three runs at once on a machine of two cores):

```
on 5cf941b (the code of the phase):
DENTAL_CASE_PHASE2_CACHE=<fresh folder> python -m pytest packages/dental-case/tests -q  ->  625 passed in 1233.94s (0:20:33)
python -m pytest apps/patient-viewer/tests -q                                          ->  15 passed in 185.45s (0:03:05)
python -m pytest tests -q                                                              ->  81 passed, 2 skipped, 128 warnings in 189.15s (0:03:09)
python3 -I packages/dental-case/scripts/breakages_phase3.py <copy>                     ->  205 of 205 caught
python3 -I packages/dental-case/scripts/breakages_phase2.py <other copy>               ->  190 of 190 caught
python3 -I packages/dental-case/scripts/breakages_phase1a.py <other copy>              ->  12 of 12 caught
python3 -I packages/dental-case/scripts/breakages_phase1b.py <other copy>              ->  51 of 51 caught

on 66350d9 (5cf941b, a browser test, its breakage and docs/architecture.md):
python -m pytest apps/patient-viewer/tests -q                                          ->  16 passed in 157.51s (0:02:37)
python3 -I packages/dental-case/scripts/breakages_phase3.py <copy> "a clinical mode in a module"  ->  1 of 1 caught
python -m pytest tests -q            (the working tree at 66350d9)                     ->  83 passed, 128 warnings in 177.30s (0:02:57)
```

`66350d9` adds to `5cf941b` the browser test with a synthetic dental-ct output in clinical mode, which the brief's check
before each gate asks for (section 13; below) and no test of the viewer held, the breakage that test holds («page: a
clinical mode in a module's file shown as no mode»: caught by it - the six tests of the file before it passed with the
breakage applied), and the phase 3 paragraph of `docs/architecture.md`. The package's code is the same in both (`git
diff 5cf941b 66350d9 -- packages/dental-case/src` is empty), so the package suite and the breakages run on `5cf941b`
hold for `66350d9`: a test added can make no breakage pass. The viewer's 16 tests ran with none skipped, the 8 of
`test_in_browser.py` in a headless Chrome (system `python3` with Playwright).

A first full run of the breakages, on the code before the re-check's fixes, caught 170 of 173; the three it did not
catch are held now, each checked by applying its breakage (`docs/decisions.md`, the re-check of the review's fixes).
`DENTAL_CASE_PHASE2_CACHE` keeps the made phantom scans and the run cases between runs; each test run copies them and
builds the case again with the code under test (a breakage of the orchestrator, the intake or the manifest runs on
cases made anew). The 128 warnings come from the repository's other tests, as at the earlier gates; in a copy made by
`git archive` two repository tests skip (`tests/test_guard_private_files.py`: not a git checkout;
`tests/test_seg_photo_contract.py`: dental-photo has no environment there), and in the working tree both pass. Other
packages' tests were not run: no other package changed in phase 3 (`git diff --stat b076246 66350d9 -- packages/
':!packages/dental-case'` is empty). Every copy was compared with a fresh archive of its commit after the runs (no
breakage left behind), and the working tree was clean.

## What runs in phase 3

| What | How | On |
| --- | --- | --- |
| the server | `dentalcase serve <case> --viewer apps/patient-viewer/web --actor <role>:<id> …` on 127.0.0.1, a token per actor, every request in the hash-chained access log | the tests' cases; the demo case |
| the viewer | a static page served by the server: three.js 0.187.0 bundled, no network, every word from the glossary | headless Chrome (Playwright) in the tests |
| the demo case | `scripts/make_demo_case.py`: dental-ct's asymmetric phantom analysed and meshed by dental-ct itself, three scan visits with dental-seg's own documents (the same anatomy, the same mirrored, another anatomy), dental-ceph's phantom tracing measured by dental-ceph, dental-tmj-mri's own synthetic example | synthetic only (brief, rule 9) |
| dental-ct `meshes` | the study step's new command (Д-47): one surface per structure, none of a canal, through dental-ct's own gate | dental-ct's phantoms |
| dental-seg | `predict` with a registered model | not run (no registered weights, rule 9): the scans' documents are dental-seg's own, written by `dentalseg import-v1` |

## Glossary 0.5.0

The words of the server and the viewer: 167 terms proposed with phase 3 (`src: proposed`), 443 in all (the 276 of 0.4.0
approved). The glossary stays a draft until the formative check, which may change its words; it is approved with the
gate. The words a clinician reads most on the viewer: «Лише для досліджень — не для клінічних рішень», «схема, не
модель пацієнта», «Не намальовано в 3D», «Докази», «Висновок платформи», «режим у файлі модуля — clinical; сам нічого не
дозволяє», «модуль не пише режиму», «якість не перевірялась», «рішення застаріло: дані змінилися — перегляньте», «досі
зупиняє пару — перегляньте», «канал нижньощелепного нерва — лише на зрізах, не шар у 3D; зрізів модуль не дає; не для
проєктування хірургічних шаблонів».

## Checks before the gate (brief, section 13)

| Check | Evidence | Status |
| --- | --- | --- |
| Every requirement has an ID, a test and a status; none «done by assumption» | `docs/requirements.csv`: PLT-VIEW-03, PLT-REV-01, PLT-REV-02 tested; PLT-VIEW-01 and PLT-VIEW-02 partly - their screens wait for the formative check; PLT-ING-04 tested, its screen in phase 3 | done |
| All tests of the platform and the packages touched passed; the repository's too | above, "Commands and results"; no other package changed | done |
| No number without its source and status; no clinical threshold the user did not approve | `params.yaml` unchanged: every bound `pending`, `value: null`; the page computes no measurement and no transform; the numbers in the evidence are dental-ct's own, under «Докази», each check of the platform «не оцінено» while its bound is unset | done |
| Blocks and refusals of the modules reach the screen unchanged; no `null` shown as normal | every module's own words and codes on the caveats panel (the browser test holds every line of every accepted result's words on the screen); a module's blocks as written (Д-40); a file for display the platform did not take named with its problem (Д-58, Д-65); a check of the platform's not assessed is «не оцінено» with its codes, a number dental-ct gave none of «—» in its table - never 0 or a norm | done |
| No `not_validated` value without its mark; a test with dental-ct in `clinical` mode | every accepted result on the caveats panel and in the evidence with «не валідовано — не для клінічних рішень» (every module version is `not_validated` until the user's record), the banner «Лише для досліджень — не для клінічних рішень» on every screen; `test_in_browser.py::test_a_mode_the_module_writes_is_shown_as_it_says_and_allows_nothing` (dental-ct's output in clinical mode shown as its file says it, «сам нічого не дозволяє», beside «не валідовано»), `test_capabilities.py::test_mode_is_clinical_only_when_every_source_says_so` | done |
| Side: right and left only on confirmed sets; a mirrored input and a CBCT with unconfirmed orientation tested; no automatic mirroring | the scene draws only the patient frame's CBCT, which needs the side dental-ct confirms (phase 2; `test_scene.py`: without a patient frame the schema); the side marks only on a scene (the schema and the clinical-mode tests hold them hidden); nothing mirrored: the browser test measures where each side's structures stand on the screen, the breakage «page: the scene drawn mirrored» caught; a mirrored scan is never merged (phase 2's planted faults, their code unchanged); where dental-ct cannot tell a pair's side (a symmetric arch) the queue asks the clinician (`test_confirmations.py`) | done |
| Identity and time: a substitution, a stale and an undated study caught on synthetic data | phase 2's planted faults (their code unchanged); a scan visit of another anatomy asks its cause (`test_confirmations.py`); with a day chosen the scene draws the CBCT only as that day's layer, an undated one only without a day (Д-61, `test_scene.py`) | done |
| Every layer in 3D is a reference set or geometric with its residual recorded; approximate only marked and without measurements | the scene holds only the patient frame's CBCT, the reference set; no approximate layer is drawn in this phase (Д-46, Д-55) | done |
| No identifiers in logs, reports and previews; pages work without network | the journal and the access log hold no date, time, address or path (Д-51, Д-73); notes and study keys screened for dates and phone or card numbers (Д-76, Д-81, Д-82); the guard; `test_page.py` (no outside address, no font), the browser test (every request goes to the server) | done |
| The `product` profile holds no non-commercial module or weights | `tests/test_profiles.py` (unchanged) | done |
| `docs/STATUS.md`, the decision log, `docs/architecture.md`, the project note and `claude/index.md` updated | this gate's commits; the Project notes `claude/patient-avatar.md` and `claude/index.md` | done |
| Read with the eyes of five specialists | below | done |

## Read with the eyes of five specialists (brief, section 13)

| Who | Would object to | What changed | What stays |
| --- | --- | --- | --- |
| Orthodontist | a scan of another anatomy or a mirrored scan drawn with the CBCT; a clinician's «так» given without the evidence; requests that need no answer, which teach to click through; a confirmation read as a check of the teeth's positions | the 3D view draws only the surfaces dental-ct wrote of the CBCT that defines the patient frame; every scan visit is listed under «Не намальовано в 3D» with its link's level and reasons (Д-46, Д-61); a pair's identity and side are asked one at a time, only where the answer can change the case, after its evidence, the modules' values apart from the platform's outcome (Д-57, Д-80, Д-84, Д-85); a confirmation never makes a link geometric (Д-50); a stop the clinician made still stops when the data change, and is asked again (Д-69) | no scan is drawn in 3D in this phase (with the shipped parameters none is geometric, Д-31; an approximate layer the clinician turns on is a later step, Д-55); no ruler; occlusion not assessed; whether the number of requests is bearable is the formative check's question |
| Implant surgeon | the mandibular canal drawn as a surface and taken for a guide's reference; a volume of unconfirmed side drawn with sides; a structure missing from the scene read as absent | no canal surface is taken (dental-ct writes none, R-SEG-13; such a file is refused, Д-47, Д-58); the bone carries «канал нижньощелепного нерва — лише на зрізах, не шар у 3D; зрізів модуль не дає; не для проєктування хірургічних шаблонів»; only a CBCT whose side dental-ct confirms is drawn, as dental-ct wrote it, never mirrored, with the side marks; a scene is drawn whole or not at all, with the reason (Д-72); a surface the platform did not take is named with its problem (Д-58, Д-65) | no CBCT slices (dental-ct writes none from `analyze`: ЗК-21, not sent); no measurement and no planning; the surfaces are made by dental-ct from the label map its analysis used (that analysis run in research mode), not validated |
| Prosthodontist | dental-ct's crown fit or a tooth's residual read as the platform's verdict; a tooth number shown where the module withholds it; a module's warning lost on the way to the screen | under «Докази» dental-ct's own values of each fusion and its numbers of each tooth as it gave them; under «Висновок платформи» each check with its state and codes - with the shipped parameters «не оцінено» (Д-80, Д-84); no number the module withholds is shown in the scene, the evidence or the server's answers (Д-75, Д-84); dental-ct's report banners, disclaimers and warnings stand on the caveats panel in its words (Д-70), and its report opens as it is | no scan surface is drawn, so no crown is seen against the CBCT in this phase; occlusion not assessed; every bound unset |
| 3D registration engineer | a transform computed in the page; a scene put together from files of two case versions; a partial scene; a mirrored drawing read as the patient; the scene of one day shown under another day's choice | the page computes no transform: it draws dental-ct's surfaces in the CBCT's LPS frame as dental-ct wrote them (its header checked by the builder, Д-58); every file asked for by its view id and the sha256 the case names, another file answered `case_changed` («кейс змінився, відколи його показано — подивіться знову») and the case shown again (Д-72, Д-83); all of a scene or none; its box and the sides of its structures measured on the world transforms as drawn; a late answer for another day dropped (Д-84) | no registration of the platform's own (as in phase 2); no scan in 3D; the page is tested in headless Chrome only |
| Regulatory specialist | a gate closed without the user; a decision taken by the platform in the clinician's name; a module's review marked done by the platform; a log that names the patient or the time of a visit; decisions in bulk | the gate stays open until the formative check with the user; the platform's decisions are the clinician's only, one per request, after the evidence was served to that person for that case version, bound to the sha256 of their results, in a hash-chained journal without date or time (Д-50, Д-51, Д-52, Д-60); the platform never marks a module's result reviewed and sends each module's confirmation to its own tool (Д-49, Д-78); notes and study keys screened (Д-76, Д-81, Д-82); the access log names routes only (Д-73); every decision of the phase recorded with its reason (Д-46…Д-86) under the instruction of 30.11 | the journals have no secret key (a consistent rewrite of a whole journal is not found); the hazards are `in test`, none closed; no clinical validation (synthetic data only, brief rule 9); glossary 0.5.0 a draft until the check |

## Not in phase 3 and known limits

- Not in this phase (Д-55): the clinician's ruler; an approximate layer turned on by the clinician; CBCT slices
  (dental-ct writes no section figure from `analyze`: request ЗК-21, not sent); the reports and images of the MRI, the
  photos and the cephalogram (they need an intake that ties a module's report to its result); the lenses (phase 5).
- With the shipped parameters nothing is merged: every pair waits for the clinician's confirmation, which phase 3 now
  takes (the identity and the side of a pair), or for the user's bounds with their source (Д-31); a confirmation makes
  no link geometric (Д-50), so no scan is drawn in 3D.
- The review journal and the access log are hash-chained without a secret key: they show an entry edited, removed,
  added outside the layer or cut off, and a journal cut back to before a stored case version; one who rewrites a whole
  journal, its head and every stored version consistently is not stopped (an open question: where the clinic keeps
  keys).
- A note is screened for the common forms of a date and a number (Д-81); a date written in a form no screen knows
  («позавчора», a weekday) is not caught - the page asks for no dates and numbers.
- The page is tested in a headless Chrome; other browsers are not tested.
- Synthetic data only; no clinic data was read (brief, rule 9). ЗК-01…ЗК-21 are not sent to the module chats (Р-8).

## The formative check: how to run it

On the workstation (a Mac with the repository and `uv sync --all-packages` done):

```sh
uv run python packages/dental-case/scripts/make_demo_case.py /tmp/demo
uv run dentalcase serve /tmp/demo/case --viewer apps/patient-viewer/web --actor clinician:dr-demo
```

Open the printed link in Chrome on the same computer (the page is tested in Chrome; other browsers are not). Think
aloud; for each task note where you hesitated, what you misread and what you missed (no patient data in the notes):

1. Say what the 3D view shows, what it does not show («Не намальовано в 3D») and why.
2. Find dental-ct's caveats for this CBCT: what it did not assess, what is limited, which checks are off; open its
   report.
3. Say which results are not validated, in which mode each module ran and how each checked its input.
4. In the queue: how many requests; for each, who waits and with which tool you would do it.
5. Open the evidence of a scan visit's pair and decide (one patient? its side?); say whether the evidence was enough and
   whether the platform's outcome was clear apart from it.
6. Name the cause of a pair the platform found inconsistent, with a note; revoke one decision.
7. Choose a day; turn a layer off; change its transparency; cut a section; switch the language; show the case again.

Then: did anything look like a measurement or a finding the platform made itself? Was any word unclear or misleading?
Did any request seem needless? Would you take «підтверджено лікарем» you did not make for granted? What was missing for
a decision? Each finding becomes a decision and a fix; the gate closes when the user says the check is done and its
findings are handled, and glossary 0.5.0 is approved with it.
