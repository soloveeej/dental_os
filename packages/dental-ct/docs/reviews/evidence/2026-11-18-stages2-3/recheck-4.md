## Fourth recheck of dental-ct stages 2–3 (`wip/dental-ct-stage2` at `be2dce6`)

### Verdict
**Ready for main, with two things to do before landing.** No serious finding remains.
- **S-A is fixed for the folders the tool writes to.** Every applied renumbering clears the meshes there and says so on the console.
- **m-A, m-B, m-C and m-D are fixed.** The m-2 reason and the m-7 condition are in the record. My four surviving mutants (S1c, S1e, S1h, R13b) are now killed.
- **Before landing:**
  1. Fix or record m-E (an intermediate map of a renumbering chain reads as "not renumbered"). Recording it would sit beside the existing open item on the renamed copy after a block.
  2. Add the renumbering step of my Q2 to the m-A test. The test does not cover m-A's main behaviour today; mutant MJ3 survives.
- **Can follow later:** the other items below are minor or cosmetic, plus five more untested branches.

I wrote nothing to the repository or any worktree; `wt_s2` is clean at `be2dce6`.
- My snapshot's `src` is identical to the worktree.
- Every pytest was one process per lock acquisition, with `MALLOC_ARENA_MAX=2` and `-o addopts=`. There were no OOM kills.
- Temp folders and mutant copies are deleted.

### Per finding
| # | Status | Pinned by | Notes |
|---|---|---|---|
| S-A | fixed; residual m-F | `test_a_renumbered_map_renumbered_again_keeps_the_first_renumbering`, `test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering` | Q1 re-run: `p/meshes` went from 36 files to 0, with a console line. Safety: removing meshes in the analysed map's folder is safe. It takes only this study's exact mesh names, follows no linked folder, and anything there has the numbers from before the renumbering. Each of the three folders is pinned only as "at least one of them" (MA1, MA2 and MA4 survive) |
| m-A | fixed | `test_a_copy_of_the_renumbered_map_elsewhere_is_known_by_predict_s_record` | Q2 re-run: c's journal now holds E1 with its changes and its confirmer, read from predict's folder. After predict's map is analysed in p, E1 survives in c's journal. The refusal works, and a run without `--confirm-renumbering` still records `journal: not_found`, which is right. Gaps: the test never renumbers such a copy (MJ3 survives), and the name-only refusal is untested (MN2 survives) |
| m-B | fixed | same other-folder test | Q3 and Q4 are refused, and q is unchanged (checked by file mtimes). These pass, as they should: re-analysis in its own folder, a copy into its own folder, and an empty folder twice. The branch "another renumbered map without its journal" is untested (MB2 survives) |
| m-C | fixed | — | The exact condition is now in README, H04, H35, the docstring and the record |
| m-D | fixed | chain test (console after each change) | No doctor ID in any console line of the chain (R1, Q2), of either refusal, or in any file except journals. `confirm-orientation` and `confirm-age` still print the doctor's ID (cli.py:1041, 1120); that is outside this finding |
| m-2 reason | fixed | — | Now in "Відкрите" |
| m-7 condition | accepted | — | Grep at landing; deleting the branch is the user's decision |
| Survivors | killed | chain test | S1c, S1e, S1h and R13b killed. The lines for Cnf, Wnf and S1s are gone; no `journal: not_found` entry is written into a chain any more |

### New findings
**Minor**
- **m-E: an intermediate map of a renumbering chain is not recognised** (cli.py:489-503; probe R5). Setup: chain E1 → E2 in p, and a copy of the map taken between them (after E1).
  - Analysed into its own folder: `labels_renumbered_from_scan: false`, no record and no console line, although it carries E1's change. dental-case would then accept it.
  - Analysed into p: p's renumbered map and journal are removed as "another map's", and predict's mark is cleared. Both confirmers are now in no file, while the analysed map still carries E1's change.
  - Cause: `_analysed_renumbering` compares the digest with the journal's top-level digest only. The journal's `earlier` entries hold the intermediate map's digest.
  - Fix: also match the `labels_scan_numbering_sha256` of each `earlier` entry. Treat a match as renumbered: refuse analysis into the chain's folder, and record the chain prefix elsewhere. Otherwise, record this case with the renamed-copy item.
- **m-F: meshes written anywhere else keep their old numbers** (probe R1). Meshes from `meshes --out` into a fourth folder, or into a folder without the `meshes/` subfolder, stayed (36 and 36) with no warning.
  - The console says "write them again … with `dentalct meshes`" without naming a folder.
  - Fix: name the folders it cleaned, and say that meshes written elsewhere keep the numbers from before. Or have `meshes` record its exports, or put the map's digest in each STL header.
- **Cosmetic:**
  - A refused run (m-A or m-B) leaves an empty output folder behind if it did not exist yet (probe R4b). The comment at cli.py:704 says a refused run leaves no folder.
  - By the code, not probed: m-B also refuses the same renumbered map when the target folder holds that map without its journal, for example after a block. The message then says "another renumbering (event unknown)". This is harmless.

### Mutants (14: 7 killed, 6 survived, control passed)
| Group | Killed | Survived |
|---|---|---|
| My survivors whose lines remain (4) | S1c, S1e, S1h, R13b | — |
| Mesh removal's folders (3) | — | MA1 (predict's folder left out), MA2 (renumbered map's folder left out), MA4 (output folder left out) |
| `_other_renumbering_here` (3) | MB1 (another event's journal does not block), MB4 (a copy refused in its own folder) | MB2 (another renumbered map without its journal does not block) |
| m-A (3) | MJ2 (analysis does not look in predict's folder) | MN2 (a name-only map renumbered further: would crash on the missing journal), MJ3 (renumbering does not look in predict's folder: Q2's chain refused instead) |
| Control Z0 (comment) | — | passed, as it should |

All 6 survivors are test gaps; none is equivalent. MJ3 matters most, because it pins m-A's main behaviour. Each of the others would fail safe or noisily.

### Not checked
- The full suite, the slow test and the torch tests. The record's runs were not re-run; I ran only my mutants' targets.
- Real data, and dental-case's refusal of renumbered analyses (taken from the record).
- The landing tree and stage 6.

Everything is in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/recheck4/`:
- Probes R1–R5: `probe/packages/dental-ct/tests/test_review5_probes.py`, output in `out/probes.jsonl`.
- Mutants: `mut/mutants5.py`, `mut/run_mut5.py`, results in `out/mut.jsonl`.

Nothing new for memory.
