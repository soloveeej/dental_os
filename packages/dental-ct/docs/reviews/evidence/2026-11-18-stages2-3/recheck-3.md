## Third recheck of dental-ct stages 2–3 (`wip/dental-ct-stage2` at `e5b72e6`)

### Verdict
**Not ready for main.** One new serious problem remains on S-1's own path:
- **New serious problem (S-A).** Meshes written from the renumbered map keep their old tooth numbers after that map is renumbered again. The console itself tells the doctor to write those meshes.
- **S-1 fixed for the cases you named.** I re-ran P5 with a third renumbering in place:
  - The journal holds every earlier renumbering, newest first, each with its confirmer.
  - The outputs and the report list all of them, with no doctor ID.
  - Predict's record names the latest event and the map's digest after each step.
  - A later analysis of predict's map removes the map, journal, fusion files, meshes and the mark, and `meshes` works again.
  - The renumbered map of another folder is also handled.
- **Other fixes:** m-1, m-4, m-5 and m-8 are fixed. m-2 and m-3 are acceptable. I agree with m-7, with one condition. The m-6 wording now overshoots (cosmetic).
- **Also open:** two minor gaps on rarer chain paths (m-A, m-B), and 7 test gaps from surviving mutants.

I wrote nothing to the repository or any worktree; `wt_s2` is clean at `e5b72e6`.
- My snapshot's `src` is identical to the worktree.
- Every pytest and phantom run was one process per lock acquisition, with `MALLOC_ARENA_MAX=2`. There were no OOM kills.
- Temp folders and mutant copies are deleted.

### Per finding
| # | Status | Pinned by | Notes |
|---|---|---|---|
| S-1 | partly | `test_a_renumbered_map_renumbered_again_keeps_the_first_renumbering`, `test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering` | Q1 is my P5 plus a third step. The journal's `earlier` lists E2 (DOCTORY) then E1 (DOCTORX). The provenance `earlier` has no IDs. The report lists both earlier changes. No file other than the journal contains an ID. Gaps: S-A, m-A, m-B; survivors S1c, S1e, Cnf, Wnf |
| m-1 | fixed | `test_a_blocked_analysis_of_the_renumbered_map_records_none_and_its_journal_s_loss_is_said` | R9 and R10b killed. See "Your questions" below |
| m-2 | fixed; acceptable | `test_the_report_names_the_jaw_the_journal_names_and_the_first_pass_is_said_as_such` | Safe side, and the report now says why. The stated reason needs rewording; see below |
| m-3 | accepted | `test_a_mark_of_an_earlier_version_goes_only_with_the_renumbered_map_in_predict_s_folder` | R11 and R12 killed. Fine, since no earlier-version records exist |
| m-4 | fixed | `test_a_copy_of_the_renumbered_map_elsewhere_is_known_by_predict_s_record` | It also works inside a chain (Q2), but see m-A |
| m-5 | fixed | `test_a_date_shaped_schema_or_version_is_left_out` | The only date shape still accepted is y.m.d with a one-digit year (`0.3.15`), which nobody writes |
| m-6 | partly (cosmetic) | — | m-C |
| m-7 | agreed, one condition | — | The source copy is sanitised. But `wt_land` still has the old file on disk and at HEAD `a17b749`, and that branch is on origin. Rebuild with `evidence.py`, grep the tree before landing, and delete the branch afterwards |
| m-8 | fixed | tests named in the record | My re-runs of R1, R5, R6, R7, R9, R11, R12 and R31 were all killed. `test_v0_fixes`: both analysis rules pass (2 passed) |

**Your questions on S-1**
- **First renumbering's files:** its fusion files are removed as before. Its scan hashes stay in the journal, per event (`intraoral_scans`).
- **Renumbered map of another folder (`--labels` in p, `--out` q):** the chain is correct.
- **A copy known only by predict's record:** the chain is not correct (m-A).

**Your questions on m-1**
- The file name is a sound basis: only the renumbering writes `<ID>_labels_scan_numbering.nii.gz`.
- A false "renumbered" errs to the safe side: dental-case refuses, and the report says the changes are unknown.
- After a block, the name is the only basis left, because `withdraw_numbers` clears predict's mark. By the code, a renamed copy then reads as not renumbered. Worth saying in the open item.

**Your question on m-2.** The record's reason, "what the doctor confirmed against", is not accurate. The doctor confirmed against the previous run's report. That run's fusion had the eruption record and showed no doubt for the jaw. Reword the reason, or give the first pass the eruption record.

### New findings
**Serious**

**S-A. Meshes of the renumbered map keep their old numbers when that map is renumbered again** (cli.py:827-887). Probe Q1:
- After E1, `dentalct meshes --labels <ID>_labels_scan_numbering.nii.gz --out p/meshes` wrote 36 meshes, as the console advises.
- E2 on that map (22↔23) left all 36 meshes unchanged. `…_tooth_22.stl` is now the tooth the analysis calls 23, and nothing is said.
- Only a renumbering of predict's own map removes meshes (cli.py:869-876). The chain branch (cli.py:879) only moves the mark.
- This is round 2's (C) again, on the S-1 path.
- Fix: remove the study's meshes in `out/meshes` and in predict's folder on every applied renumbering. Add a test that writes meshes between two renumberings.

**Minor**
- **m-A (Q2): a copy known only by predict's record ignores the journal in predict's folder.**
  - Setup: E1 in predict's folder p, then a copy of the renumbered map renumbered again in folder c.
  - c's journal records E1 as `journal: not_found, known_by: predict_record`, with no changes and no confirmer. p's journal sits next to predict's record, and c's report says that journal does not exist.
  - Then predict's map, analysed in p, deletes p's journal. E1's confirmer is now in no file, while c's map still carries 12↔13. This is S-1's loss on a rarer path.
  - Fix: also read the journal in predict's folder (`seg_path.parent`) in `_analysed_renumbering` (cli.py:489).
- **m-B (Q3, Q4): another folder's renumbered map analysed or renumbered into a folder that holds its own renumbering.**
  - Q3, analysis without confirmation: q keeps its own journal, map and 36 meshes (22↔23) next to an analysis that now records p's E1 (12↔13). Only q's fusion files go.
  - Q4, renumbering: q's own journal is replaced with no console line. Its map is replaced too, so that change is no longer in use. Predict's mark keeps naming q's old event, whose map no longer exists.
  - In Q4, a later analysis of predict's map in q leaves that mark. The N8 line points to a missing map and `meshes` exits 2.
  - Fix: when the map comes from another folder, treat out's own renumbering files as another map's (remove them) or refuse. Move predict's mark when the journal being replaced is the one it names.
- **m-C (m-6 wording; cosmetic).** The new wording now overshoots. X5 case (f): CBCT without 14 and 17, scan without 24 and 17.
  - By the new wording this case cannot be told apart. In fact both scans come out `undetermined` 6/6 (the mirrored one lacks [27]).
  - The exact condition is: every tooth that the CBCT and the scan both hold has its partner in the scan.
  - H04's clause "дзеркальний скан тоді не має жодного зуба КПКТ, пару якого він має" is false in case (f).
  - Control case (d) still passes the mirrored scan 3/3, as documented.
- **m-D (note, unchanged since round 1).** The console prints the confirming doctor's ID ("as <ID> confirmed", cli.py:796). No later run prints an earlier confirmer, and no file other than the journal holds an ID (checked in Q1 and Q2).

### Mutants (20 runs: 13 killed, 7 survived, control passed)
| Group | Killed | Survived |
|---|---|---|
| Survivors whose lines stayed (8) | R1, R5, R6, R7, R9, R11, R12, R31 | — |
| Moved survivors, in my own form (4) | R10b (record dropped when the journal is missing), R18b, R19b | R13b (unmark by the journal's own event, not its chain) |
| New (7) | Ehere (journal found by digest only) | S1c (a third renumbering drops the first), S1e (mark moved by digest only), S1s (mark moved by event only), S1h (journal events without earlier ones), Cnf (no earlier entry for a map known without its journal), Wnf (report wording for that entry) |
| Control N0 | — | passed, as it should |

All survivors are test gaps; only S1s looks equivalent in practice.
- **S1c matters most.** A three-step chain would lose the first record again (Q1 shows today's code is right).
- **S1e** leaves a stale mark when an edited renumbered map is renumbered again.
- **Cnf and Wnf:** Q2 shows the code works; no test covers it.

### Not checked
- The full suite, the slow test and the torch tests. The record's file-by-file runs were not re-run; I ran only my mutants' targets and the two analysis rules.
- Real data, and dental-case's refusal of renumbered analyses (taken from the record).
- The landing tree beyond the evidence file, and stage 6.

Everything is in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/recheck3/`:
- Probes Q1–Q4: `probe/packages/dental-ct/tests/test_review4_probes.py`, output in `out/probes.jsonl`.
- X5: `exp/x5_r4.py`, output in `out/x5.jsonl`.
- Mutants: `mut/mutants4.py`, `mut/run_mut4.py`, results in `out/mut.jsonl`.
- Analysis rules: `out/v0rules.log`.

Nothing new for memory.
