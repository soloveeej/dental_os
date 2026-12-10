to: aa91751efd6f4a214

---- message ----
The author fixed your last findings in commit 4172a3e (package only; pushed): decisions Д-41…Д-44 in packages/dental-case/docs/decisions.md, the entry "2026-12-01 — phase 2: the re-check of Д-34…Д-40", and docs/phase2.md ("After the check of those fixes and its re-check"). Please do a short, targeted re-check of 4172a3e against bd21b0d, same rules as before (main tree read-only; a fresh copy by git archive, e.g. /tmp/recheck5, with a fresh DENTAL_CASE_PHASE2_CACHE; no SIGTERM on breakage runs; diff your copies against fresh archives at the end).

Scope: only what 4172a3e changed - capabilities.py (_registration_limits' toothless levels, reads_tooth_map, _tooth_map_limits' skip of registrations with no tooth), capabilities.yaml 0.3.0, registration.py (contradictions: the side contradiction without the CBCT's analysis; withheld_results' docstring), glossary.yaml (two meanings), the new tests and the 4 new breakages, and the docs of the entry.

1. Say for your new problems 1-3, the test gap 7 and nits 4-6 whether each is fixed, with your reproduction scripts (r_notice, r_merge_keys, r_lat_nopair, r_unreg_inv and what else you need).
2. Re-run your 8 mutations N1-N8 on the new code (N1, N3, N5, N6, N8 should now be caught) and try 4 new ones on the code 4172a3e changed.
3. Look in particular for: a side contradiction now found where it should not be (a registration with no CBCT analysis in the case - does any case in the synthetic set or the three real-module cases now get a contradiction, a withheld output or a parser refusal it did not have at bd21b0d?); the merge or the inventory now missing a code or a notice it should carry; any claim of the new docs the code does not hold.
4. Run in the copy: the fast suite, -k every_combination, the repository tests, the breakages whose names hold "last check" plus 3 others, and compare the synthetic set's and the real-module cases' outputs and derived parts between bd21b0d and 4172a3e.
5. Report briefly as before: numbered findings with severity, reproduction and suggested fix; the runs with exact results; mutations caught / survived. Do not fix anything.
