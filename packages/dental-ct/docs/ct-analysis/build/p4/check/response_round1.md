# Author's response to review round 1 (for the reviewer)

All 36 findings were addressed in the draft except where noted. Key changes:
- F-01: S-ENR now draws only on D-CLINIC; build check: sets other than S-TRAIN/S-INT/S-DET may not draw D-TF3; no decision on S-TRAIN/S-DEV.
- F-02/F-03: one convention (two-sided 95 % CI, one-sided alpha 0.025) incl. zero-event rows; barrier unit = patient/scan; exact Clopper-Pearson on independent units; 72 / 122 / 36; one miss -> 110. New stats functions in p4/stats_p4.py (cp_upper, n_zero_events, n_for_events, icc_power_oneway, n_icc_exact).
- F-04: mask consensus = shape-based averaging (mean boundary), source added (Rohlfing & Maurer 2007); stringency note in 6.2.
- F-05: V-51 on all 100 S-TEST reports; V-16 per-scan; rationale in 7.1 rewritten.
- F-06: tooth groups on Sirona; dense subset = 30 large-FOV scans; masks for implants/bridges/third molars on S-ENR (AN-ENRM); AN-PULP 33.
- F-07: all decision sets sealed (incl. S-CAL); S-DEV added for tuning; S-QA = clinic DICOM only.
- F-08: reference annotators excluded from S-READ; owner excluded from summative criterion.
- F-09: new section 1.4 revalidation protocol + OQ52. F-10: 7.3 corrected; P-levels confirm_by_clinician.
- F-11: new 5.4; MT-IOU, MT-RNSD, MT-AUC, MT-QAR added. F-12: specificity thresholds for V-02/V-05 (≤ 10 %, verify).
- F-13: TF2 licence corrected + fallback/ShareAlike in OQ32. F-14: hours rewritten with per-structure breakdown; Tier 1 minimum = core + enrichment; plan date stated as unreachable; cuts computed by script (9.9).
- F-15: calibration quotas (AN-CALQ). F-16: V-03 Б-5 + root-cause rule + Q11 б fallback. F-17: self-check items 1 and 5 «частково»; H06 mapping fixed; items 2, 3, 6 kept «так» after fixes — please judge.
- F-18–F-35: applied as proposed (V-46 now uses AN-TD dense pharynx masks; V-28 basis technical; V-07 justification; basis/metric fixes; all rows confirm_by_clinician; exceptions listed in 1.2; IUT wording; V-01 max(1 voxel, 0.6 %); V-04 timing; PMCF two bounds; STSR; TR 753 p. 34 + ДСТУ EN ISO 14155:2015; data-flow sentences; label completeness; OOD decision 8.6; Q2 а quote; breakdown table).
- F-36: language edits applied, except «лікуючий лікар»: kept, because it is the statutory term (Основи законодавства України про охорону здоров'я, ст. 34 «Лікуючий лікар»).
- Not adopted as proposed: item 19 (RD-67 «між спостерігачами — 0,902»). The PubMed abstract (PMID 37870152) gives "consistency ... 0.910 for manual segmentation"; 0.902 is the refined-AI recall, not inter-observer agreement. Wording now says what the abstract says.
