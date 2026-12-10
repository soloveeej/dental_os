# Gate record — phase 3 (the avatar and the clinician's review)

Status: **built and checked; open until the formative check with the user at the workstation** - the one criterion
that needs the user (the standing instruction of 2026-11-30 replaces the user's confirmation of a gate, not a check
made with the user: `docs/phase3.md`). Glossary 0.5.0 stays a draft until then, since the check may change its words.
Written 2026-12-01, after the independent review, its fixes, the re-check of the fixes, its fixes and the final runs.

## Criteria (step 0b, section 8; `docs/gates/README.md`)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Every layer in 3D is a reference data set or geometric | `scene.py` (Д-46, Д-61, Д-75): the accepted surfaces dental-ct wrote of the CBCT that defines the patient frame, from its analysis that neither its module nor a contradiction withholds - nothing else; every other study listed with its link's level and reasons; with the shipped parameters no scan is geometric (Д-31). `tests/test_scene.py`; in a headless Chrome the page draws exactly the scene's surfaces, each asked for by its sha256, all of them or none, never mirrored (the patient's right structures on the screen's left), the scene of the day chosen (`apps/patient-viewer/tests/test_in_browser.py`) | done |
| The modules' caveats on every screen | every module's own words about its result (Д-48, Д-63, Д-70, Д-79), its codes, review status, validation state, mode (Д-80) and how it checked its input (Д-64) stand on the caveats panel with its data; the browser test holds every line of every accepted result's words on the screen, on the demo case and on a case without 3D data | done |
| The confirmation queue holds every confirmation the modules wait for | `confirmations.py` (Д-49, Д-57, Д-62, Д-68, Д-69, Д-78, Д-85): every waiting status of each module's own outputs and of every synthetic variant, each with the module's own tool as its documents name it; the platform's own requests (a declaration missing, a pair's identity, side or cause, a stop gone stale, a contradiction); what waits for the user per installation apart, not counted; `tests/test_confirmations.py` | done |
| A formative check with the user at the workstation | needs the user: how to run it - below | open |
| Independent review by a separate agent | 19 findings (the queue, the server, the review layer, the modules' words, the scene, the viewer, the tests), all fixed - Д-68…Д-80 | done |
| Re-check of the fixes | 1 major, 12 minor findings and 5 nits (9 of the 19 fixes verified, 10 incomplete), all fixed - Д-81…Д-86 | done |
| The list of deliberate breakages "N of N" | `scripts/breakages_phase3.py`: FIN_B3 on the final code (below); the earlier phases' on the same code: FIN_C2, FIN_C1A, FIN_C1B | FIN_STATUS |

Commands and results (2026-12-01, on the final code `5cf941b`: each run in a fresh copy of the commit made by `git
archive`, the repository's environment importing the copy's code through `PYTHONPATH`; the package suite with a fresh
`DENTAL_CASE_PHASE2_CACHE`, the breakages of phase 3 in one copy and those of phases 2, 1a and 1b in another, each with
a copy of the cache the tests made; the three runs at once on a machine of two cores):

```
FIN_COMMANDS
```

FIN_NOTES

## What runs in phase 3

| What | How | On |
| --- | --- | --- |
| the server | `dentalcase serve <case> --viewer apps/patient-viewer/web --actor <role>:<id> …` on 127.0.0.1, a token per actor, every request in the hash-chained access log | the tests' cases; the demo case |
| the viewer | a static page served by the server: three.js 0.187.0 bundled, no network, every word from the glossary | headless Chrome (Playwright) in the tests |
| the demo case | `scripts/make_demo_case.py`: dental-ct's asymmetric phantom analysed and meshed by dental-ct itself, three scan visits with dental-seg's own documents (the same anatomy, the same mirrored, another anatomy), dental-ceph's phantom tracing measured by dental-ceph, dental-tmj-mri's own synthetic example | synthetic only (brief, rule 9) |
| dental-seg | `predict` with a registered model | not run (no registered weights, rule 9): the scans' documents are dental-seg's own, written by `dentalseg import-v1` |

## Not in phase 3 and known limits

- Not in this phase (Д-55): the clinician's ruler; an approximate layer turned on by the clinician; CBCT slices (dental-ct
  writes no section figure from `analyze`: request ЗК-21, not sent); the reports and images of the MRI, the photos and
  the cephalogram (they need an intake that ties a module's report to its result); the lenses (phase 5).
- With the shipped parameters nothing is merged: every pair waits for the clinician's confirmation, which phase 3 now
  takes (the identity and the side of a pair), or for the user's bounds with their source (Д-31).
- The review journal and the access log are hash-chained without a secret key: they show an entry edited, removed,
  added outside the layer or cut off, and a journal cut back to before a stored case version; one who rewrites a whole
  journal, its head and every stored version consistently is not stopped (an open question: where the clinic keeps
  keys).
- A note is screened for the common forms of a date and a number (Д-81); a date written in a form no screen knows
  («позавчора», a weekday) is not caught - the page asks for no dates and numbers.
- Synthetic data only; no clinic data was read (brief, rule 9).

## The formative check: how to run it

On the workstation (a Mac with the repository and `uv sync --all-packages` done):

```sh
uv run python packages/dental-case/scripts/make_demo_case.py /tmp/demo
uv run dentalcase serve /tmp/demo/case --viewer apps/patient-viewer/web --actor clinician:dr-demo
```

Open the printed link in Chrome or Safari on the same computer. Think aloud; for each task note where you hesitated,
what you misread and what you missed (no patient data in the notes):

1. Say what the 3D view shows, what it does not show («Не намальовано в 3D») and why.
2. Find dental-ct's caveats for this CBCT: what it did not assess, what is limited, which checks are off; open its report.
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
