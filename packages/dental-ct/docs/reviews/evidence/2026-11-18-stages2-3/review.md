> Before it was committed, the synthetic identifiers of the reviewer's probes in this report were replaced with the repository's convention (a word prefix and years 2090-2099; root CLAUDE.md, rule 4). Nothing else changed.

# 1 handbacks: ['2026-11-18T02:04:24.866Z']


######## 2026-11-18T02:04:24.866Z
## message
## Review of dental-ct stage 2 (audit 17.11: P1-01…P1-06, P1-12, P3-01, P3-02)

I reviewed branch `wip/dental-ct-audit-17-11` at `0389a32` against `main`, without the stage-1 files. I did not change the repo: HEAD is still `0389a32` and `git status` is empty. All runs used copies under `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/`, with the copy's `src` first on `PYTHONPATH` and `DENTALCT_CONFIG` pointing at the copy's `configs`.

### Verdict
**Not ready for main yet.** There are no critical findings, 6 serious and 12 minor. Each fix is S–M.

**What holds:**
- **No path renumbers without confirmation.**
  - `labels.renumber_teeth` has one caller, `fusion.renumber_from_scan` (fusion.py:663). It needs a non-empty confirmation that matches the scan's current proposal.
  - `analyze` and `run` share `_analyze` (cli.py:588-622). `run` rejects `--confirm-renumbering` without `--scan` before loading the model and creates no output folder (my reviewer test).
- **Renumbering edge cases, unit level** (`exp/e4_chains.py`):
  - A chain 16→17, 17→18 with 18 present is refused (`merge`). With 18 absent it is applied, and pulps 116/117 follow their teeth.
  - Cycles and swaps are applied.
  - Two scan crowns on one label are refused (`shared`).
  - 15→55 is applied at unit level. Through the CLI with the age unknown, the C7 recheck then blocks the study.
- **E2:** the map is unchanged, and the report names the proposal and "стали б одним зубом 17".
- **C7 recheck still works** (my reviewer test, confirmed `15:55`, age unknown): blocked analysis, no renumbered map, journal or fusion folder, no tooth number on the console or in `out`, and predict's folder becomes `mask_variant unnumbered`.
- **P1-02:**
  - A deferred or non-mm scan is refused (exit 2, the message says "scan i of n").
  - auto/draft/orientation warnings appear on the console and in the report.
  - The scan files' hashes are in both fusion files.
  - The analysis's own provenance is untouched.
- **P1-05 (E3):** teeth 44/45/47 get `not_found:canal_right`, the study gets a flag, and the report has 3 not-assessed rows.
- **P1-06 / P3-01:** no level is filled from a neighbour, and the margin logic is conservative. Same phantom run through `main` and the branch:
  - The only differences are 6 new not-assessed sides (tooth 26) and 10 `ray_limit` limits.
  - Flags and envelopes are identical.
  - The report diff shows only these plus the new fusion lines.
- **P1-12:** the numbering checks reach the flags, the report and both planner files.
- **Reason codes:**
  - Every new code passes `R.valid`, has a label and reads correctly (`exp/e10_codes.py`). `dentalct check-config` is ok.
  - The registry and schema tests pass.
  - The privacy guard passes on the changed files.
- **The handedness check does not crash.**
  - Jaws with 1–2 crowns, or none, return before it runs. A mirrored copy that does not register returns early.
  - Cost is about 0.5 s per `fuse` call (11 %).

**What does not hold:** the new mirror check is unsound in two ways, and its texts contradict the renumbering path. Two neighbouring silent paths of P1-05 and P1-12 remain. The C7 recheck lost its only test, and the test named for M8 checks nothing.

### Serious

**S1. One faceless crown switches the mirror check off and writes NaN.**
- `load_scan_crowns` (fusion.py:185-190) keeps a label that has no face with ≥2 of its vertices as an empty crown.
- `_surface_fit` (fusion.py:469-472) takes the median of that empty crown, gets `nan`, and `copy <= given` is then False (fusion.py:494).
- Evidence (`exp/e3_empty_crown.py`, mirrored scan of the asymmetric phantom as a labelled mesh):

  | Input | `possibly_mirrored` | Fits (given / copy) | Planner `limited.registration` | `<ID>_fusion.json` |
  |---|---|---|---|---|
  | No stray labels | True | 0.314 / 0.138 | set | valid JSON |
  | 3 stray vertices labelled 28 | False | nan / nan | `[]` | contains `NaN` (not strict JSON) |

- **Fix:**
  - Drop faceless crowns in `load_scan_crowns` and record them.
  - Skip them (nanmean) in `_surface_fit`.
  - Treat a non-finite fit as "not determined" and limit the jaw.
  - Add a test with stray-labelled vertices.

**S2. The mirror rule is decided by noise on near-symmetric jaws.** `checked: true, possibly_mirrored: false` therefore does not mean the scan was shown to be the right way round.
- fusion.py:475-495 compares `copy <= given` strictly, with no margin and no "cannot tell" state. When the copy does not register (`Tm is None`), the scan simply stands.
- Evidence, `exp/e1_handedness.py` (4 random transforms per case):

  | Phantom / jaw | True scans flagged | Mirrored scans missed | Note |
  |---|---|---|---|
  | Default, both jaws | 1/8 | 1/8 | |
  | 22 missing, upper | 0/4 | 0/4 | clear gap: 0.137 vs 0.314 |
  | 22 missing, lower | 3/4 | 3/4 | fits equal to 0.001 mm |

- Evidence, `exp/e13_toothsets.py`: when the scan and the CBCT hold different teeth (22 missed by one of them), the fits tie at 0.001 mm.
- Evidence, CLI phantom at 0.6 mm: a true scan gets both jaws flagged (0.228 vs 0.229, and 0.231 vs 0.231).
- The docstring's "the safe side" holds only for exact float ties.
- **Fix:**
  - Give the check three outcomes. Flag only when the copy fits better by more than a margin (a pending entry in thresholds.yaml, or a per-crown sign test).
  - Inside the margin, when the copy does not register, or when a fit is NaN, report "not determined" with a new reason code and a report line. Whether that limits the teeth is the doctor's decision.
  - Test a true and a mirrored scan on the symmetric phantom.

**S3. A flagged jaw's numbers "change nothing" according to the console and report, yet a confirmed renumbering from that scan is applied.**
- Two docstrings say such a change is refused (fusion.py:648-650, cli.py:589-592), but fusion.py:584-586 allows it.
- The sentence is at fusion.py:846-850 and report.py:398-401 ("номери скану нічого не змінюють").
- The `mirrored` problem kind (fusion.py:626, 635) is never produced.
- Evidence (`out/e6`, CLI phantom with 12↔13 swapped, `--confirm-renumbering 12:13,13:12 --by D1`):
  - The console says "...its numbers change nothing", then "CBCT teeth renumbered from the scan, as D1 confirmed: 12 -> 13, 13 -> 12".
  - The report contains both sentences.
  - The repo's own CLI test runs exactly this state without noticing.
- **Fix** (a doctor's decision is needed):
  - Either refuse a confirmed change in a flagged jaw unless it is explicitly acknowledged, emitting the `mirrored` problem;
  - or drop the sentence and correct both docstrings.
  - Add a test either way.

**S4. A tooth number on the wrong side is still measured to the wrong canal, shown as a plain value.**
- pipeline.py:225-238 only limits `teeth[f].limited.numbering`. structures.py:121-128 chooses the canal from the number's side.
- Evidence (`exp/e8_wrong_side.py`, 37↔47 swapped):
  - The checks name both teeth.
  - `sinus_canal[47].min_root_distance_mm` is 46.79 mm (true map: 5.34 mm), with no limited or not-assessed marker.
  - The report's canal table shows 46,8.
- **Fix:** for teeth named by a `side` (or `jaws`) check, mark the relation keys of `sinus_canal[f]` and `eruption[f].canal` not assessed with `qa_limited:numbering_check`, or measure to the nearest canal of either side. Add a test with the swap.

**S5. Implant sites ignore a canal or sinus the segmentation did not find.** This is pre-existing and was not touched by this stage.
- structures.py:309-335: when `dist is None`, no `crest_to_canal_mm` or `crest_to_sinus_floor_mm` record is written, and `available_length_mm` is limited only by "end of bone".
- Evidence (`exp/e11_implant_site.py`, approved parameters, right canal removed):

  | Site 46 | `available_length_mm` | `limited_by` | `crest_to_canal_mm` |
  |---|---|---|---|
  | Canal present | 9.6 | canal | 11.5 |
  | Canal removed | 31.2 | end of bone | None, no `not_assessed` |

  - `structure_not_found` names only roots 44/45/47, and the report cell reads "—" rather than «н/в».
- Today the length verdict is disabled because its parameter is pending, but the distance is silently missing. This becomes P0 the day `implant_canal_margin_mm` is approved.
- **Fix:** when the side's structure is absent, `set_na` the distance and `available_length_mm` with `not_found:<structure>`, and add the site to the flag.

**S6. The C7 recheck has no test any more.**
- `tests/test_dentition.py:608-653` was rewritten into a `shared` refusal that never reaches cli.py:604-610.
- Mutant C7 (recheck removed) and C6 (orientation recheck dropped) both survive all repo tests.
- My `test_c7_a_confirmed_change_that_blocks` kills C7. C6 needs a confirmed change that fails the orientation check.
- **Fix:** add these two tests.

### Minor
1. **Scan-document text reaches the console and outputs.**
   - fusion.py:283-284 echoes `units_detected` and `scale_to_mm` raw. Via the CLI: `error: scan 1 of 1: it is not in millimetres (units 'Testname Testsurname card 2091-0042', ...)`.
   - `_CODE` (fusion.py:210) lets code-like IDs through: in `deferred_reason` to the console (`(card-20910042)`), and in tags into fusion.json and the planner's provenance (`['bridge','card20910042']`).
   - Fix: use fixed wording without document values, and whitelist dental-seg's tag vocabulary.
2. **Scan file names reach the console through uncaught exceptions.**
   - A missing `--scan` path raises `FileNotFoundError` with the full path from the new `scan_input`.
   - Pre-existing: a mesh without its JSON, and `card20919999_upper.ply: 2 labels for 8 vertices` (fusion.py:180).
   - Fix: wrap these as `ScanInputError` with "scan i of n".
3. **Malformed documents.** `tags: 5` or `quality.flags: 5` crash with a TypeError. `tags: "deferred"` (a string) is iterated by character and the scan is accepted. Fix: type checks; a malformed document is a refusal.
4. **The doctor's ID (`confirmed_by: "D1"`) lands in 5 JSON outputs** (analysis, planner, fusion, scan-frame planner, journal) and in the report. Orientation confirmations put only role and event in outputs (qa/orientation.py:313). Fix: keep the ID in the journal only.
5. **Journal robustness.**
   - It is written last (cli.py:680-685), after the renumbered map (cli.py:616) and `superseded_by` (cli.py:641-644). A crash in between leaves an unlogged change.
   - It is deleted on a later blocked analysis (doctor_age.py:34-35).
   - A later run without confirmation leaves a stale journal and a stale renumbered map.
6. **Predict's meshes keep the old numbers** after a confirmed renumbering into predict's folder (reviewer test: `tooth_12.stl` unchanged after the 12↔13 swap). Pre-existing.
7. **A not-assessed row shows the raw key `relation`.** It is missing from report.py's `KEY_UK`.
8. **"47 — ліворуч від середньої лінії"** (postprocess.py:428-430) does not say "пацієнта".
9. **Merge check gaps.** `renumbering_problems` ignores pulp labels: an orphan pulp 117 plus a confirmed 16:17 merges the pulps. A label holding two teeth with only one scan crown on it is renamed whole (16→26 moves both components).
10. **`--renumber-from-scan` is now a no-op.** The `renumber` parameter is unused (cli.py:482) and README:52 still uses the flag. The code refuses merges only; shifts into free numbers are applied, while the audit asked to refuse every mapping that is not a permutation. Record this as a decision.
11. **The scan-frame planner pairs crown and root by the scan's number when it disagrees with the CBCT** (`exp/e12_e2_planner.py`). The pair is limited only via the crown-fit flag, and CBCT tooth 16 is absent with no not-assessed entry. Pre-existing.
12. **`test_a_lower_tooth_is_measured_to_the_canal_of_its_side` checks nothing.** `closest_point` is the tooth's own root point (structures.py:62-67), so its side always matches. Audit M8 (my S1) passes it and is caught only by the E3 test.

### Mutants
68 mutants, each a single exact change, plus 2 controls that behaved correctly. Mutant definitions are in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/mut/mutants.py`. Each was run alone, from the second runner on with OOM-retry and from the third on under `timeout 900 nice -n 10` (all logged results from completed runs). Results are in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/mut/log.jsonl`.

| Area | Killed | Survived |
|---|---|---|
| P1-01 fusion (F1–F11, F6b) | F1 merge needs 3 teeth; F2 merge check ignores unmapped teeth; F3 shared needs 3 crowns; F4 shared counts only disagreeing crowns; F6 other_jaw inverted; F8 empty confirmation accepted; F9 problems ignored; F10 proposal reversed; F11 problems hidden | F5 not_in_map never raised (unreachable); F6b other_jaw never raised (unreachable); F7 confirmation checked by key only, so 16:18 against a proposed 16:17 would apply |
| P1-01 CLI / report (C1–C9, R1–R2) | C1 `--by` optional; C4 journal hashes the wrong map; C5 no provenance record; C9 role instead of doctor; R1 confirmed changes not in report; R2 proposal shown only with problems | C2 confirmation without `--scan` silently ignored; C3 a number named twice; C6 orientation recheck dropped; C7 recheck removed (killed only by my test); C8 journal not removed on block |
| P1-03 (H1–H9) | H1 faces not flipped; H2 copy keeps its numbers; H6 planner not limited; H8 audit M10; H9 fit measured without the registration | H3 y-reflection (equivalent); H4 `<` instead of `<=` (ties only); H5 0.1 mm margin; H7 report warns on every checked jaw |
| P1-02 (D1–D12, R3) | D5 quality flag ignored; D6 no `no_document` warning; D8 refusal off; D9 scan-frame planner names no scan; D10 analysis provenance mutated; D11 status free text kept; D12 no file hashes; R3 report omits scan warnings | D1 `deferred_reason` alone not refused; D2 units unchecked; D3 scale unchecked; D4 `draft` not reported; D7 document inside the crowns folder not read |
| P1-04/05 (S1–S7) | S1 (= audit M8) and S2, both only via the E3 test; S3 reason lost; S4 unsided canal not limited; S5 unsided canal not used; S7 flag severity lowered | S6 a missing sinus raises no flag |
| P1-06 / P3-01 (B1–B9) | B2, B3 unknown-level rules removed; B7 `at_least` never set; B8 margin not assessed without a reason | B1 two known levels judged; B4, B5 fenestration limits removed; B6 side without a ray omitted again (main's behaviour); B9 enabled dehiscence verdict left without reason |
| P1-12 / P3-02 (P1, P3–P8) | P1 unsided canal not recorded; P3 side reversed; P6 planner not limited; P7 no flag; P8 tooth not limited | P4 reversed arch order limits no tooth; P5 "upper below lower" limits no tooth |

**Total: 43 killed, 25 survived.** Four survivors are equivalent or unreachable (F5, F6b, H3, H4), so 43 of 64 non-equivalent mutants are killed (67 %). C6, C7 and C8 survived even with `tests/test_dentition.py`'s renumbering tests included.

### Not checked
- The full dental-ct suite (not allowed), the slow test and the torch tests.
- Real dental-seg documents and scan/CBCT pairs, so the mirror rule's behaviour on real anatomy is unknown.
- A deciduous confirmation for a study with a known adult age (the quadrant should be withheld rather than blocked).
- `run` with a model, beyond the refusal path.
- Broader second-round tests for the survivors other than C6/C7.
- The stage-1 files.
- A visual check of the report.

### Run notes
- **OOM incident:** before the shared lock existed, my first mutant runner overlapped other sessions' runs. At about 00:35–00:38 the memory cgroup OOM-killed several of my pytest runs and also another session's pytest (pid 15349, running `test_orientation`/`test_v0_fixes`/`test_analysis`…). Please re-run it if it was not already.
- My OOM-killed runs were discarded and re-run; every logged result comes from a completed run. After the first runner, my pytest ran with `oom_score_adj` 1000 so the kernel would kill it first. After the coordinator's lock message, every mutant run took the shared lock (`flock /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock`). No processes of mine are left running.

Files are in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/`:
- `exp/` — experiment scripts
- `pkg_exp/tests/test_review2.py` — my three reviewer tests
- `out/e5`, `out/e6`, `out/e7`, `out/e9`, `out/e15` — CLI and report outputs
- `mut/log.jsonl`, `mut/round2.jsonl` — mutant results

Nothing new for memory.
