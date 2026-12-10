# Скрипти й чернетки з тимчасової теки сесії (відновлено з історії чату)

Знімок на 09.12.2026, `main` @ `a2b0697`; правду кажуть файли пакета, не цей архів.

Це файли, які асистент писав у тимчасову теку (`Write` чи heredoc у `Bash`): діагностика «поза пакетом», на яку
посилаються `docs/assumptions.md` і `docs/coverage.md`, скрипти навмисних поломок, запуск покриття частинами,
чернетки текстів і повідомлень комітів. Сама тека не збереглася. Кожен файл — як у виклику, з суфіксом `.txt`
(щоб pytest і лінтери їх не чіпали). Писані під код свого дня: **сьогодні не запускались** і без правок
можуть не працювати (шляхи тимчасової теки, старі назви). Виводу цих скриптів немає — числа з них записано в
документах пакета. `append` — дописаний шматок файлу, не весь файл. Файл тут — такий, яким його записав цей
виклик: пізніших правок інструментом `Edit` (у збережених ходах їх 406 на всі файли сесії) до копій не
застосовано, тож остання робоча версія скрипту могла відрізнятися.
У ході 10 серед них — перші версії файлів конфігурації пакета (записані відносними шляхами, тому потрапили сюди);
чинні — у `configs/`.

| Хід | № | Вид | Файл у тимчасовій теці | Байтів | Для чого (опис виклику) |
| --- | --- | --- | --- | --- | --- |
| 1 | 75 | heredoc | `sign_check.py` | 4335 | Check measurement sign conventions on a synthetic tracing |
| 10 | 24 | heredoc | `steiner.yaml` | 1961 | Write the analysis YAML files |
| 10 | 24 | heredoc | `wits.yaml` | 229 | Write the analysis YAML files |
| 10 | 24 | heredoc | `tweed.yaml` | 474 | Write the analysis YAML files |
| 10 | 24 | heredoc | `bjork_jarabak.yaml` | 1070 | Write the analysis YAML files |
| 10 | 24 | heredoc | `vertical.yaml` | 492 | Write the analysis YAML files |
| 10 | 24 | heredoc | `incisors.yaml` | 462 | Write the analysis YAML files |
| 10 | 24 | heredoc | `ricketts.yaml` | 1063 | Write the analysis YAML files |
| 10 | 24 | heredoc | `legan_burstone.yaml` | 495 | Write the analysis YAML files |
| 10 | 24 | heredoc | `service.yaml` | 1842 | Write the analysis YAML files |
| 10 | 24 | heredoc | `reference_3d.yaml` | 1522 | Write the analysis YAML files |
| 10 | 24 | heredoc | `mvp.yaml` | 1054 | Write the analysis YAML files |
| 10 | 25 | heredoc | `norms/classic.yaml` | 6167 | Write norms, rules, uncertainty, geometry and dataset YAMLs |
| 10 | 25 | heredoc | `norms/ua_drachevska2022.yaml` | 920 | Write norms, rules, uncertainty, geometry and dataset YAMLs |
| 10 | 25 | heredoc | `norms/riedel1952_mixed.yaml` | 740 | Write norms, rules, uncertainty, geometry and dataset YAMLs |
| 10 | 25 | heredoc | `rules/interpretation.yaml` | 1170 | Write norms, rules, uncertainty, geometry and dataset YAMLs |
| 10 | 25 | heredoc | `rules/planner_limits.yaml` | 961 | Write norms, rules, uncertainty, geometry and dataset YAMLs |
| 10 | 25 | heredoc | `uncertainty.yaml` | 791 | Write norms, rules, uncertainty, geometry and dataset YAMLs |
| 10 | 25 | heredoc | `geometry.yaml` | 918 | Write norms, rules, uncertainty, geometry and dataset YAMLs |
| 10 | 25 | heredoc | `datasets/isbi2015.yaml` | 1659 | Write norms, rules, uncertainty, geometry and dataset YAMLs |
| 10 | 25 | heredoc | `datasets/aariz.yaml` | 2093 | Write norms, rules, uncertainty, geometry and dataset YAMLs |
| 17 | 37 | heredoc | `$SP/build_zip.py` | 476 | Build candidate zip and test a fresh install |
| 20 | 2 | heredoc | `audit.py` | 1835 | List the user's messages from the session transcript |
| 24 | 9 | heredoc | `mut/run_mut.py` | 3826 | Run a mutation check to confirm the new tests catch each break |
| 26 | 91 | heredoc | `cov_exp.py` | 1753 | Run coverage experiments on asymmetry and projection error |
| 26 | 153 | Write | `plan_z.md` | 3535 |  |
| 26 | 170 | Write | `coverage_notes.py` | 1167 |  |
| 26 | 205 | heredoc | `run_mut.py` | 2666 | Run targeted mutation checks on new code |
| 26 | 237 | heredoc | `run_mut2.py` | 2882 | Re-check mutations against the new tests |
| 26 | 251 | heredoc | `quote_numbers.py` | 1026 | Prepare script to extract quoted numbers |
| 26 | 253 | heredoc | `regime.py` | 1830 | Prepare fit-regime coverage script |
| 26 | 287 | Write | `render_notes.py` | 1417 |  |
| 26 | 293 | Write | `write_notes.py` | 8599 |  |
| 26 | 299 | Write | `numbers.py` | 1327 |  |
| 31 | 43 | heredoc | `dbg_flat.py` | 272 | Look at the typical fixture |
| 31 | 44 | heredoc | `dbg_flat.py` | 953 | Debug flat vs rotated pair FMA spread |
| 31 | 46 | heredoc | `dbg_sol.py` | 889 | Print joint-fit solutions at zero rotation |
| 31 | 49 | heredoc | `dbg_sol2.py` | 1112 | Inspect joint fit for Go and U6 pairs |
| 31 | 50 | heredoc | `dbg_tie.py` | 1227 | Compare tied single-pair tilt across structures |
| 31 | 150 | heredoc | `$SP/diag_ar.py` | 1680 | Diagnose wide N–S–Ar and Björk intervals on phantoms |
| 31 | 151 | heredoc | `$SP/diag_ar2.py` | 1669 | Inspect the Ar shift computation on extreme phantoms |
| 31 | 153 | heredoc | `$SP/diag_ar3.py` | 2160 | Instrument the Monte-Carlo Ar shift on an extreme phantom |
| 31 | 155 | heredoc | `$SP/diag_ar4.py` | 1058 | Add per-draw Ar safeguard statistic and flag; measure frequency |
| 31 | 158 | heredoc | `$SP/write_notes4.py` | 11363 | Prepare the coverage notes generator for 0.4.0 |
| 34 | 61 | heredoc | `dbg_rank1.py` | 1537 | Check the Go+Ar partially determined g case |
| 34 | 94 | heredoc | `smoke_i2.py` | 1334 | Smoke-test curved phantoms with the new Ar rules |
| 34 | 95 | heredoc | `dbg_case11.py` | 1616 | Debug the paired-Ar case with a large error |
| 34 | 96 | append | `dbg_case11.py` | 239 | Compare true Ar with the crossing midpoint |
| 34 | 115 | heredoc | `probe_i2.py` | 1338 | Probe the beyond-Ba share across rotations |
| 34 | 189 | heredoc | `diag/ar_bias.py` | 1710 | Diagnose S-Ar-Go bias by Ar contour type |
| 34 | 190 | heredoc | `diag/ar_single.py` | 1342 | Separate geometric bias of single Ar from noise |
| 34 | 191 | heredoc | `diag/ar_side.py` | 1692 | Check selection bias by visible side relative to Ba |
| 36 | 13 | heredoc | `diag/devg_noise.py` | 1516 | Check device-g accumulation with noise and an interior g |
| 36 | 15 | heredoc | `diag/devg_2d.py` | 2383 | Prototype 2-D mixture accumulation and inspect weights |
| 37 | 34 | heredoc | `$SP/diag/k5_check.py` | 1368 | Check what a Go plus Ar pair image gives for g accumulation |
| 37 | 42 | heredoc | `$SP/diag/bias_summary.py` | 1510 | Write the bias-run summary script |
| 40 | 26 | heredoc | `$SP/diag/k1_missing_side.py` | 1457 | Count phantoms whose far condyle crosses beyond Ba |
| 40 | 92 | heredoc | `$SP/diag/group_summary.py` | 1046 | Write the group summary script |
| 40 | 98 | heredoc | `$SP/diag/k5_device.py` | 2350 | Write the К5 device accumulation diagnostic |
| 40 | 105 | heredoc | `$SP/diag/k1_riskdiag.py` | 4129 | Diagnose where the risk-group misses come from |
| 41 | 11 | heredoc | `$SP/diag/s1_check.py` | 1772 | Check the S1 fix on the reviewer's near-Ba cases |
| 41 | 69 | Write | `plan_k_draft.md` | 4310 |  |
| 44 | 19 | heredoc | `$SP/notes7_final.md` | 12142 | Write the 0.6.0 hand notes into coverage.md |
| 44 | 24 | heredoc | `$SP/lq_readme.md` | 5630 | Insert the Л questions into the README |
| 44 | 36 | Write | `final_msg_draft.md` | 4965 |  |
| 48 | 19 | heredoc | `$SP/l/phi_group.py` | 1518 | Run the tilt-group check on the 0.6.0 module |
| 48 | 56 | heredoc | `$SP/l/control_small.py` | 1360 | Run the small-rotation control group on the 0.6.0 package |
| 48 | 162 | Write | `l/show_groups.py` | 1260 |  |
| 48 | 186 | Write | `l/side_diag.py` | 5536 |  |
| 48 | 276 | heredoc | `l/probe_tests.py` | 1810 | Probe settings for the effective-number test |
| 48 | 278 | append | `l/probe_tests.py` | 685 | Probe kept versus effective draws with a spy |
| 48 | 279 | heredoc | `l/probe2.py` | 3164 | Probe the independent mark check, the S1 case and class C output |
| 48 | 307 | heredoc | `final070/merge.py` | 902 | Write the merge script for the chunked runs |
| 48 | 320 | Write | `final070/numbers.py` | 3045 |  |
| 48 | 352 | Write | `final070/notes.md` | 12030 |  |
| 51 | 99 | heredoc | `pchk.py` | 1030 | Check the p-posterior relation across seeds |
| 51 | 104 | heredoc | `pchk2.py` | 975 | Reproduce the failing case with more samples |
| 51 | 121 | heredoc | `prior_smoke.py` | 2084 | Smoke-test the prior on the S1 near-Ba case |
| 51 | 158 | heredoc | `$SP/final080/merge.py` | 1145 | Prepare the chunk merge script for 0.8.0 |
| 51 | 180 | heredoc | `m/diag31.py` | 3142 | Diagnose the residual bias near Ba in the marked group |
| 51 | 208 | heredoc | `$F/run_chunk.sh` | 588 | Write the coverage chunk runner |
| 51 | 261 | Write | `final080/state_decisions_m.md` | 3595 |  |
| 51 | 277 | Write | `final080/notes.md` | 14528 |  |
| 55 | 36 | heredoc | `$SP/expH/fullbayes.py` | 2349 | Start the full-Bayes investigation experiments |
| 55 | 129 | Write | `review_n_brief.md` | 6724 |  |
| 55 | 142 | Write | `final090/run_chunk.sh` | 760 |  |
| 55 | 172 | Write | `final090/state_decisions_n.md` | 5794 |  |
| 61 | 5 | heredoc | `$SP/final090/nums_n.py` | 2243 | Extract the Н-relevant numbers per variant and group |
| 61 | 25 | heredoc | `notes090/old_paras.py` | 2702 | Extract numbers for the older note paragraphs |
| 61 | 38 | heredoc | `$SP/notes090/far_check.py` | 2401 | Diagnose far-side group side choices in variant 18 |
| 61 | 41 | heredoc | `$SP/notes090/far_split.py` | 2237 | Write far-side split diagnostic script |
| 61 | 61 | heredoc | `$SP/notes090/far_kind.py` | 1858 | Check why one side's ramus has no crossing |
| 61 | 63 | heredoc | `$SP/notes090/far_sum.py` | 1463 | Summarize far-side group by visible contour kind |
| 61 | 66 | Write | `notes090/notes.md` | 26461 |  |
| 65 | 12 | heredoc | `$SP/notes090/artifact_count.py` | 1758 | Count phantom ramus-artifact cases by kind |
| 65 | 47 | heredoc | `$SP/notes090/journal_try.py` | 1144 | Try the journal record on marked phantoms |
| 65 | 51 | heredoc | `$SP/check100/run.sh` | 627 | Freeze a code copy for the О3 check round |
| 65 | 97 | heredoc | `$SP/notes090/chk_groups.py` | 1299 | Prepare the group analysis script and view variant 42 |
| 65 | 127 | heredoc | `$SP/notes090/psi_sel.py` | 1425 | Collect true vs estimated rotation per phantom of variant 63 |
| 65 | 131 | heredoc | `$SP/check100/runn.sh` | 633 | Add variant 64 and a runner with configurable phantom count |
| 65 | 135 | Write | `review_o_brief.md` | 7863 |  |
| 65 | 142 | heredoc | `$SP/notes090/shift_len.py` | 2102 | Diagnose shift length error in the far-from-Ba subgroup |
| 65 | 175 | heredoc | `$SP/notes0100/mark_wrong.py` | 2625 | Diagnose marked cases counted as wrong side |
| 65 | 187 | heredoc | `$SP/notes0100/proto_eval.py` | 1545 | Evaluate mark mapping probability on 1200 phantoms |
| 65 | 196 | heredoc | `$SP/notes0100/proto_sum.py` | 1449 | Write summary script for prototype |
| 65 | 238 | heredoc | `notes0100/dbg_rot90.py` | 1554 | Debug rotated RP pair test case |
| 65 | 285 | heredoc | `$SP/full0100/run_full.sh` | 987 | Prepare full coverage run script |
| 65 | 287 | heredoc | `$SP/full0100/facts.py` | 3258 | Write and test the facts extraction script |
| 65 | 316 | heredoc | `notes0100/cont_check.py` | 1363 | Check continued and snapped crossings over 1500 phantoms |
| 65 | 317 | heredoc | `notes0100/chord_check.py` | 1935 | Evaluate chord-line crossing for odd phantoms |
| 65 | 346 | heredoc | `$SP/full0100/run_one.sh` | 732 | Kill stray run and prepare chunk runner |
| 65 | 348 | heredoc | `$SP/full0100/run_one.sh` | 732 | Create chunk runner script |
| 65 | 375 | heredoc | `$SP/full0100/compare.py` | 1013 | Write 0.9.0 vs 0.10.0 comparison script |
| 65 | 395 | heredoc | `notes0100/mark_psi.py` | 933 | Check mark probabilities across ψ after the fix |
| 65 | 425 | heredoc | `$SP/full0100/state_decisions_o.md` | 3823 | Draft the state-doc decisions О2–О3 |
| 67 | 10 | heredoc | `$SP/full0100/h5metric.py` | 942 | Compute the Н5 would-be-wrong metric |
| 67 | 47 | heredoc | `$SP/redraw_count.py` | 716 | Count phantom redraws in 1000 phantoms |
| 67 | 76 | Write | `full0100/notes0100.md` | 10770 |  |
| 67 | 96 | heredoc | `$SP/diag_peek.py` | 1304 | Inspect doubling.Ar block of one phantom |
| 67 | 97 | heredoc | `$SP/diag_shift.py` | 3807 | Write and smoke-test the shift-length diagnostic |
| 67 | 107 | Write | `full0100/readme_open.md` | 2838 |  |
| 67 | 111 | heredoc | `$SP/full0100/run_extra.sh` | 571 | Prepare the chained extra runs script |
| 67 | 123 | Write | `full0100/readme_item9.md` | 4992 |  |
| 69 | 10 | Write | `full0100/readme_continue1.md` | 1836 |  |
| 70 | 11 | heredoc | `$SP/journal_decomp.py` | 3521 | Write the journal decomposition diagnostic |
| 71 | 31 | heredoc | `$SP/rewrap.py` | 1094 | Fix gonial-centre wording; prepare a re-wrap helper |
| 77 | 157 | heredoc | `$F/run_one.sh` | 750 | Freeze a copy of the code and write the run script |
| 77 | 189 | Write | `full0101/compare.py` | 2192 |  |
| 77 | 214 | Write | `s2/readme_stage2.py` | 5956 |  |
| 79 | 49 | Write | `full0101/merge.py` | 1481 |  |
| 79 | 94 | Write | `state/make_state.py` | 7050 |  |
| 79 | 96 | Write | `state/new_text.py` | 14348 |  |
| 79 | 100 | Write | `full0101/detail.py` | 3575 |  |
| 81 | 57 | heredoc | `smoke.py` | 1712 | Smoke-test the import on synthetic files |
| 81 | 58 | heredoc | `smoke2.py` | 962 | Smoke-test redaction and confirmation |
| 81 | 97 | Write | `state/make_state2.py` | 4680 |  |
| 84 | 38 | heredoc | `mut/mutate.py` | 6467 | Run a manual mutation pass over deid.py against its tests |
| 84 | 83 | Write | `state/new_text2.py` | 13102 |  |
| 87 | 74 | heredoc | `s3/sim_prior.py` | 3721 | Run a small simulation of the device g prior |
| 87 | 78 | heredoc | `s3/dbg.py` | 633 | Inspect why the simulated outputs have no intervals |
| 87 | 106 | heredoc | `s3/bf_check.py` | 260 | Look up how the test config fixture is built |
| 87 | 107 | heredoc | `s3/bf_check.py` | 1382 | Check the Bayes factor values on the test phantoms |
| 87 | 137 | heredoc | `s3/readme_edit.py` | 13647 | Apply the step 3 updates to the package README |
| 87 | 149 | heredoc | `s3/stage2_edit.py` | 12097 | Write the step 3 section and questions Р10–Р11 into the stage plan |
| 87 | 150 | heredoc | `s3/assump_edit.py` | 7517 | Add assumptions 61–67 for step 3 |
| 87 | 169 | heredoc | `s3/fill_docs.py` | 9078 | Prepare the script that fills phantom-check numbers into the docs |
| 87 | 192 | heredoc | `state3/make_state3.py` | 5407 | Draft the state-document update script for step 3 |
| 87 | 253 | heredoc | `s3/fill_docs4.py` | 11823 | Prepare the script that swaps in the post-review phantom numbers |
| 90 | 106 | heredoc | `s4/fastcov.py` | 1362 | Measure the central-ray coverage per axis rule on 4000 synthetic mark pairs (current code) |
| 90 | 108 | heredoc | `s4/diag.py` | 1682 | Diagnose the similarity-centre coverage per axis and by relative σ of ρ |
| 90 | 109 | heredoc | `s4/diag2.py` | 1083 | Check the semi-axis bias and the coverage of ρ for a pair of noisy balls |
| 90 | 111 | heredoc | `$S/run_checks.sh` | 316 | Add per-axis interval coverage to the phantom check and prepare the rerun |
| 90 | 148 | heredoc | `state4/make_state4.py` | 12544 | Write the state-doc update script and check its anchors exist |
| 90 | 167 | heredoc | `state4/report_draft.md` | 4262 | Draft the final report to the user |
| 90 | 172 | heredoc | `state4/plan_step4.txt` | 2536 | Draft the plan paragraph for step 4 |
| 90 | 214 | heredoc | `s4/commit_msg.txt` | 2263 | Write the commit message and stage the package changes |
| 92 | 26 | heredoc | `t5/exp.py` | 1915 | Try whether the ray covariance and the aspect σ visibly reach the intervals |
| 92 | 30 | heredoc | `t5/cov.py` | 1934 | Measure coverage of the similarity centre, the aspect and the semi-axes for test bounds |
| 92 | 35 | heredoc | `$M/mutate.py` | 5702 | Prepare a mutation run on a scratch copy of the current code |
| 92 | 50 | heredoc | `state4/review_uk.txt` | 1638 | Draft the review summary text |
| 92 | 74 | heredoc | `s4/commit_msg2.txt` | 1780 | Commit the review fixes and push to main |
| 94 | 95 | heredoc | `t5/r14.py` | 1341 | Measure how much the between-draw widens intervals on one case |
| 94 | 200 | heredoc | `s6/pool_check.py` | 1748 | Check device-level pooling on phantom series of 10 and 20 images |
| 94 | 240 | heredoc | `s6/chord_share.py` | 862 | Inspect the fixtures to reproduce the flaky scenario |
| 94 | 242 | heredoc | `s6/chord_share.py` | 1227 | Measure the rejected-draw share under several Monte-Carlo seeds |
| 94 | 295 | heredoc | `s6/dir_check.py` | 1717 | Look at how far the aspect moves each measure relative to its interval |
| 94 | 338 | heredoc | `commit_msg.txt` | 2397 | Write the commit message and rebase the work onto the updated main |
| 97 | 58 | heredoc | `$S/summ.py` | 1748 | Summarize the finished phantom runs |
| 97 | 103 | append | `$S/summ.py` | 584 | Summarize the first two runs including rotation stats |
| 97 | 123 | Write | `s10/phantom_block.md` | 15390 |  |
| 97 | 213 | heredoc | `r14_ratio_probe.py` | 1272 | Probe how many interval widths grow by more than 5 % across phantoms |
| 97 | 214 | heredoc | `r14_ratio_probe2.py` | 1669 | Probe interval widening on the aspect-sensitive measures only |
| 97 | 234 | heredoc | `$D/recheck/run2.sh` | 807 | Prepare a fresh copy of the package to recheck the surviving mutants |
| 97 | 239 | heredoc | `$S/cmp.py` | 597 | Compare the rerun with the earlier run field by field |
| 100 | 49 | heredoc | `sides_probe.py` | 933 | Check the new pixel midpoints of Ar sides on phantoms |
| 100 | 117 | heredoc | `prep.py` | 309 | Prepare scratch dir and list phantom functions |
| 100 | 118 | heredoc | `$SP/../prep.py` | 962 | Generate scratch annotator, stub and view PNG |
| 100 | 244 | heredoc | `patch_page.py` | 27249 | Apply the review fixes to the annotator page |
| 100 | 263 | heredoc | `mut/run.py` | 6608 | Write a mutation runner for the review fixes, with backups |
| 100 | 307 | heredoc | `commit_msg.txt` | 2802 | Stage the step 5 changes and commit |
| 103 | 77 | heredoc | `r18_try.py` | 341 | Look at test fixtures for an ad-hoc run |
| 103 | 79 | heredoc | `r18_try.py` | 2216 | Try the new ruler rules on sample cases |
| 103 | 92 | heredoc | `rc.py` | 718 | Add the ruler phantom check and run it |
| 103 | 172 | Write | `commit_msg.txt` | 2288 |  |
| 103 | 179 | Write | `report_draft.md` | 4421 |  |
| 103 | 216 | heredoc | `mut18/rerun.py` | 1570 | Write a re-run script for the surviving mutants |
| 103 | 225 | heredoc | `mut18/batch2.py` | 4952 | Write a second mutation batch for the fixes |
| 108 | 124 | heredoc | `commit_p102.txt` | 2151 | Commit and push the P1-02 fix |
| 108 | 152 | heredoc | `commit_p103.txt` | 1840 | Draft the P1-03 note entry and commit message |
| 110 | 24 | heredoc | `$S/run_p101.sh` | 740 | Fix a test comment and prepare the check-and-test chain |
| 110 | 61 | Write | `apply_p204.py` | 9805 |  |
| 110 | 71 | heredoc | `$S/commit_p101.txt` | 2157 | Commit P1-01 and push it to main |
| 110 | 90 | Write | `apply_p205.py` | 10021 |  |
| 110 | 101 | heredoc | `commit_p204.txt` | 2046 | Draft the P2-04 commit message |
| 110 | 102 | Write | `docs_p205.py` | 6031 |  |
| 110 | 115 | heredoc | `commit_p205.txt` | 1406 | Fill in the P2-05 counts, commit and push |
| 112 | 14 | Write | `apply_review.py` | 16536 |  |
| 112 | 25 | heredoc | `explore_review.py` | 4830 | Probe the review scenarios with the fixed code |
| 112 | 27 | heredoc | `explore_review2.py` | 1753 | Check the sign meaning of the side values and the range-norm case |
| 112 | 30 | Write | `apply_review_tests.py` | 20895 |  |
| 112 | 36 | Write | `mutcheck.py` | 4401 |  |
| 112 | 49 | heredoc | `commit_review.txt` | 2128 | Draft the commit message for the review fixes |
| 114 | 76 | heredoc | `p208_probe.py` | 327 | Find asym usage and test fixtures |
| 114 | 101 | Write | `p203/decisions.yaml` | 4177 |  |
| 114 | 103 | Write | `p203/apply_p203.py` | 18065 |  |
| 114 | 108 | Write | `p203/tests_p203.py` | 10163 |  |
| 114 | 113 | Write | `p203/docs_p203.py` | 11531 |  |
| 114 | 123 | heredoc | `commit_p208.txt` | 1175 | Commit P2-08, rebase on origin and push |
| 114 | 138 | heredoc | `p203/mut203.py` | 2874 | Mutation check of the P2-03 check-config rules |
| 114 | 153 | heredoc | `commit_p203.txt` | 2191 | Commit P2-03, rebase and push |
| 114 | 169 | heredoc | `p203/mut211.py` | 1950 | Mutation check of the P2-11 rules |
| 114 | 177 | heredoc | `commit_p211.txt` | 1297 | Fill counts, commit P2-11 and push |
| 114 | 209 | heredoc | `p209_map.py` | 1933 | Map each decision ID to tests and config lines that mention it |
| 114 | 212 | heredoc | `commit_p207.txt` | 1742 | Commit P2-07 and push |
| 114 | 248 | heredoc | `p209/cands.py` | 2820 | Build candidate keys and tests per decision ID |
| 114 | 269 | Write | `p209/gen_register.py` | 78602 |  |
| 114 | 273 | heredoc | `verify_register.py` | 1279 | Generate the register draft and verify keys and tests |
| 114 | 383 | heredoc | `p209/mut/mut209.py` | 5283 | Run mutation checks against the P2-09 code |
| 114 | 397 | heredoc | `commit_p209.txt` | 2286 | Commit P2-09 |
| 114 | 442 | heredoc | `review_fix/mut_b.py` | 4197 | Mutation-check the new code of the review fixes |
| 114 | 454 | heredoc | `commit_review.txt` | 2566 | Write the commit message for the review fixes |
| 114 | 473 | heredoc | `note/upd1.py` | 5507 | Add the P2-09 and review entries to the local note |
| 114 | 477 | heredoc | `note/upd2.py` | 2549 | Rewrite the next-steps line of the local note |
| 114 | 500 | heredoc | `p202/peek.py` | 621 | Inspect phantom helpers for building single-contour cases |
| 114 | 501 | heredoc | `p202/peek2.py` | 1060 | Run one phantom case and print its projection, rotation and doubling blocks |
| 114 | 531 | heredoc | `p202/mut206.py` | 1376 | Run five deliberate breaks of reference_3d against the contract test |
| 114 | 540 | heredoc | `p202/commit206.txt` | 1800 | Run the privacy guard and prepare the P2-06 commit message |
| 114 | 543 | heredoc | `note/upd3.py` | 2691 | Add the P2-06 entry to the local note |
| 114 | 557 | heredoc | `p202/arpsi.py` | 823 | Compare the Ar-pair rotation of both implementations on one case |
| 114 | 558 | heredoc | `p202/mut202.py` | 4270 | Run 14 deliberate breaks of the main code against the comparison test |
| 114 | 559 | heredoc | `p202/peek3.py` | 716 | Print the single_contour block of three measures |
| 114 | 566 | heredoc | `p202/mut202b.py` | 2121 | Run two more breaks and print the comparison counts |
| 114 | 578 | heredoc | `p202/commit202.txt` | 2672 | Write the ASCII commit message for P2-02 |
| 114 | 583 | heredoc | `note/upd4.py` | 3030 | Add the P2-02 entry and update the next steps in the local note |
| 114 | 593 | heredoc | `p202/mut306.py` | 1546 | Run four deliberate breaks of the zip handling against the new tests |
| 114 | 615 | heredoc | `p202/commit306.txt` | 1530 | Commit P3-06 with its ASCII message |
| 114 | 616 | heredoc | `p202/commit306r.txt` | 723 | Run the repository tests before the root commit |
| 114 | 619 | heredoc | `p202/oldprior.py` | 545 | See what an old-version prior file raises when loaded |
| 114 | 623 | heredoc | `p202/mut305.py` | 1836 | Run four deliberate breaks of the P3-05 fixes |
| 114 | 628 | heredoc | `p202/commit305.txt` | 1284 | Commit and push P3-05 |
| 114 | 636 | heredoc | `p202/mut307.py` | 1634 | Run five deliberate breaks of the fixed file times |
| 114 | 646 | heredoc | `p202/commit307.txt` | 1428 | Commit and push P3-07 |
| 114 | 647 | heredoc | `p202/cov308.py` | 837 | Compute group coverage of Ar and FOP measures on the short run |
| 114 | 652 | heredoc | `p202/mut308.py` | 1524 | Run three coverage regressions against the new group bounds |
| 114 | 653 | heredoc | `p202/mut308b.py` | 1190 | Measure the group coverage under the two missed regressions |
| 114 | 658 | heredoc | `p202/commit308.txt` | 1386 | Commit and push P3-08 |
| 114 | 664 | heredoc | `p202/commit301.txt` | 1010 | Commit and push P3-01 and P3-02 |
| 114 | 666 | heredoc | `note/upd5.py` | 4909 | Add the P3 entries and the new next steps to the local note |
| 114 | 702 | heredoc | `p202/decided.py` | 509 | Compute per-decision hashes of the decided values |
| 114 | 707 | heredoc | `p202/mut206b.py` | 1771 | Run six breaks of the reference_3d block against the contract test |
| 114 | 709 | heredoc | `p202/mutrev.py` | 4686 | Run 19 breaks of the review fixes against the audit tests |
| 114 | 712 | heredoc | `p202/k1peek.py` | 1351 | Find how the module reports a K1-chosen side of Ar |
| 114 | 719 | heredoc | `p202/mut202c.py` | 1893 | Run the review's P2-02 breaks against the updated comparison |
| 114 | 733 | heredoc | `msg_root_review.txt` | 650 | Write the root commit message and check it is ASCII |
| 114 | 742 | heredoc | `msg_ceph_review.txt` | 2282 | Draft the package commit message and check progress |
| 114 | 745 | heredoc | `plan_para.md` | 5179 | Draft the updated plan paragraph with placeholders |
| 114 | 746 | heredoc | `note_update.py` | 3638 | Prepare the script that updates the project note |
| 114 | 752 | heredoc | `lock_patch.py` | 3256 | Prepare the lock-window patch and its test (applied after the run) |
| 114 | 791 | heredoc | `msg_ceph_left.txt` | 594 | Draft the docs commit message and check it is ASCII |
