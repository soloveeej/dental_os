## Fifth recheck of dental-ct stages 2–3 (`wip/dental-ct-stage2` at `0221639`)

### Verdict
**Ready for main.** Both landing conditions from my fourth recheck are met:
- **m-E:** an intermediate map of a chain is now recognised and recorded when it is analysed into its own folder, and refused into the chain's folder. My R5, both halves, confirms this.
- **MJ3:** the Q2 renumbering step is now a test, and the mutant is killed.

m-F, the empty-folder fix and all six of my round-5 survivors are fixed and pinned by tests. What remains is two minor gaps on rare paths, two cosmetic items and three small test gaps. None of them blocks landing. I suggest recording m-G and m-H under "Відкрите after the stage", or fixing them.

I wrote nothing to the repository or any worktree; `wt_s2` is clean at `0221639`.
- My snapshot's `src` is identical to the worktree.
- Every pytest was one process per lock acquisition, with `MALLOC_ARENA_MAX=2` and `-o addopts=`. There were no OOM kills.
- Temp folders and mutant copies are deleted.

### Per finding
| # | Status | Pinned by | Notes |
|---|---|---|---|
| m-E | fixed; residual m-G | `test_an_intermediate_map_of_a_chain_is_a_renumbered_map` | Copy of the map between E1 and E2, into its own folder: `labels_renumbered_from_scan: true`, the record is E1 with its changes, the console says "a map between two renumberings", and no ID appears. Into p: refused with "this folder holds a later renumbering"; p's map, journal and predict's mark are unchanged. Branching from such a copy works as the record says (S2): the branch journal holds E1 with its confirmer, and predict's mark stays on E2. See m-H |
| MJ3 / m-A | fixed | `test_a_copy_renumbered_elsewhere_keeps_the_renumbering_the_journal_in_predict_s_folder_holds` | Q2 re-run: c's journal keeps E1's changes and confirmer. After predict's map is analysed in p, p's journal goes and c keeps both confirmations |
| m-F | fixed | `test_a_renumbering_removes_the_study_s_meshes_from_each_of_its_three_folders` | R1 re-run: `p/meshes` went from 36 to 0. Meshes in a fourth folder and in a folder without `meshes/` stay (36 and 36), and the console now says that meshes written anywhere else keep the old numbers |
| Empty folder | fixed for the two new refusals; cosmetic residual | `test_a_refused_analysis_leaves_no_new_folder` | A renumbering refused after the first pass still leaves an empty new folder (S3). Example: a change that would merge two teeth. The README's "відмовлений прогін теки виходу не створює" is broader than the code |
| MA1, MA2, MA4 | killed | the mesh test above | Each of the three folders is now pinned on its own |
| MB2 | killed | `test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering` | |
| MN2 | killed | `test_a_blocked_analysis_of_the_renumbered_map_records_none_and_its_journal_s_loss_is_said` | |
| Accepted items | agree | — | Two items, both on the safe side or outside these stages: m-B refusing the same map when its folder has lost the journal ("event unknown"), and `confirm-orientation` / `confirm-age` printing the doctor's ID |

### New findings
**Minor**
- **m-G: an intermediate map is recognised only when the chain's journal sits in one of three folders** (cli.py:494-509; probe S1). The three folders are the output folder, the copy's folder and predict's folder.
  - Setup: a chain made in q (E1 on predict's map into q, then E2 into q) and a copy of q's intermediate map in c.
  - Analysed into c, the copy reads `labels_renumbered_from_scan: false`, with no record and no console line, so dental-case would accept it. Analysed into q it is refused, which is correct.
  - The README's "проміжна карта ланцюжка … — теж перенумерована" claims more than this.
  - Cheap fix: keep every map digest of the chain in predict's mark. A copy is then known at least as `predict_record`, which fails safe. Otherwise, record this case next to the renamed-copy-after-a-block item.
- **m-H: a branch becomes invisible once the main chain goes** (probe S2).
  - Setup: a branch is made from an intermediate copy in m. Then predict's map is analysed in p, which removes the main chain.
  - Predict's mark is cleared, although m's branch map still supersedes predict's map.
  - `meshes` on predict's map then works (exit 0), and an analysis of predict's map in a third folder gives no N8 warning.
  - The "Відкрите" item on branches does not say this. Fix: record branch events in predict's mark, or refuse a further renumbering of an intermediate copy.

**Cosmetic**
- The empty-folder residual (row above).
- The later-renumbering refusal says p's renumbered map and journal "would go". With the m-E fix, an unrefused run would leave them beside an analysis of other numbers and remove only the later event's fusion files.

**Privacy (repo rule 4):** no doctor ID appeared on the console or in any file other than the journals. I checked the chain, the branch, every refusal, R1 and R2. All synthetic IDs followed the convention.

### Mutants (14: 10 killed, 3 survived, control passed)
| Group | Killed | Survived |
|---|---|---|
| My round-5 survivors on the new tests (6) | MA1, MA2, MA4, MB2, MN2, MJ3 | — |
| Second pass and chain prefix (5) | ME3 (later event not named), ME5 (no "between two renumberings" line), ME7 (second pass in the output folder only) | ME1 (only the newest `earlier` entry matched), ME2 (chain prefix without its older entries) |
| Console mesh line, mkdir (2) | MK2 (folder made before the journal-missing refusal) | MF2 (console claims a removal when there was none) |
| Control Y0 | — | passed, as it should |

ME1 and ME2 are real gaps; they matter only for chains of three or more renumberings:
- **ME1** would let an older intermediate map read as "not renumbered" again.
- **ME2** would drop E1 from the record of a copy of M2, the map after E2. A branch from that copy would then lose E1's confirmer.

Add a three-step chain to the intermediate-map test. MF2 is a wording-only gap.

### Not checked
- The full suite, the slow test and the torch tests. The record's file-by-file runs were not re-run; I ran only my mutants' targets.
- Real data, and dental-case's refusal itself.
- The landing tree and stage 6.

Everything is in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/recheck5/`:
- Probes S1–S4: `probe/packages/dental-ct/tests/test_review6_probes.py`, run together with the re-runs of R1, R2 and R5 from `test_review5_probes.py`. Output is in `out/probes.jsonl`.
- Mutants: `mut/mutants6.py`, `mut/run_mut6.py`, results in `out/mut.jsonl`.

Nothing new for memory.
