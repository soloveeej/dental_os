# Decision log

Every decision has an ID, a date, who decided, the reason, and a status: **accepted** (decided by the user), **proposed** (Phase 0 default awaiting approval at the gate), **superseded**. A later phase may not change an earlier interface without a new entry here.

## Recorded user decisions (from the project records, before Phase 0)

### U-01 Product segmentation models (28.10.2026, user) — accepted
Intra-oral scans use `teeth3ds_v1` (trained on Teeth3DS+ only); closed models with a base use `main_v1` (Teeth3DS+ + Poseidon3D), chosen by `ModelChooser`. The Poseidon3D-only model is no longer developed.

### U-02 Teeth3DS+ for product development (28.10.2026, user) — accepted, letter to file
The user reports that Udini granted full permission to use Teeth3DS+ for product development. The written confirmation is to be filed in `docs/licenses/` and attribution requirements checked.

### U-03 Where data go (28–29.10.2026, user) — accepted
Training and large-scale pre-labelling run on RunPod; only anonymised scans go to pods; `ids.csv` and `scans_private.csv` stay on the clinic Mac.

### U-04 Numbering check flags only (28.10.2026) — accepted
`InferConfig.renumber = "flag"`: applying the Viterbi renumbering changed 11 of 591 test scans, 8 of them for the worse.

### U-05 Code 99 and fixed restorations (29.10.2026, user) — accepted
Removable prostheses, healing abutments and scan bodies are labelled 99; fixed crowns and bridges carry position numbers; natural teeth under clasps keep their numbers; a prosthesis covering most of the arch gets the `deferred` tag.

### U-06 Technician start (29.10 → 31.10.2026) — superseded
Technician work was first postponed until external data were used; after the self-training result (U-07) the technician and the user's 20 test scans may start.

### U-07 Self-trained v2 not adopted (30.10.2026) — accepted
On the identical 591-scan list the student equals the teacher (mIoU 0.8865 vs 0.885); self-training on the unlabelled sets is considered exhausted; further gains need labelled data.

### U-08 Official per-scan Teeth3DS+ split (31.10.2026) — accepted
All comparisons use the official per-scan split (train 1107 / val 58 / test 591 after import) and paired per-scan comparison (`paired.py`).

### U-09 Dataset permissions as stated by the user (28–31.10.2026) — accepted as statements, letters to file
Permission recorded for the ditto datasets (including commercial use), Tsinghua, TeethAlign3D, STSR 2025, ProsthoObjects3D, 3DTeethLand and the Basel set. Scope for product use is recorded only for Teeth3DS+/3DTeethLand (Udini) and the ditto sets; see D-17.

### U-10 Universal segmentation system (31.10.2026, user) — accepted
The STL segmentation system covers all dental specialties; the master prompt v1.2 (1.11.2026) is the brief.

## Phase 0 decisions (accepted at the Phase 0 gate on 1.11.2026; amendments in G-xx below)

### D-01 Keep the v1 meaning of `instances` — accepted at the Phase 0 gate (1.11.2026)
Finding: in v1 (labeler 1.1 `buildJson`, Teeth3DS+ JSON) `instances` is a per-vertex array of instance indices, while §4 describes per-instance records. Decision: `instances` stays the per-vertex array; instance records live in `teeth[]` and `objects[]`, linked by `instance_id` (= the per-vertex value). Reason: §4 requires the v1 keys to keep their meaning.

### D-02 Label-status vocabulary — accepted at the Phase 0 gate (1.11.2026)
Finding: §2 lists `auto | draft | reviewed`, but labeler 1.1 writes `draft | labeled | reviewed` (default `labeled`), and `prelabel` writes `auto`. Decision: `meta.status ∈ {auto, draft, labeled, reviewed}`; training accepts `labeled` and `reviewed`; every test scan must be `reviewed` (clinician); `auto` and `draft` never train without `--include-unreviewed`. To confirm against `io.label_status` in the archive.
Amendment after the independent review (verified in the labeler source): `installMesh` sets the status to `labeled` and `applyJson` keeps only `draft | labeled | reviewed`, so a pre-label (`auto`) that a technician opens and saves without edits becomes `labeled`. Therefore CONV-11: `collect` downgrades to `auto` every `labeled` file with `edited_vertices = 0` and an active time below a threshold set from the calibration batch, and labeler 1.2 keeps `auto` until the technician chooses a status (C9).

### D-03 Missing `face_labels` in v1 input — accepted at the Phase 0 gate (1.11.2026)
Finding: labeler 1.1 output has no `face_labels`. Decision: v1 files without `face_labels` remain valid input (derived on read); every 2.0 document always writes `face_labels`.

### D-04 `deferred` is a tag — accepted at the Phase 0 gate (1.11.2026)
§5 says "status `deferred`"; in v1 it is a tag (labeler `TAGS`). Decision: it stays a tag. Its current meaning in labeler 1.1 is "primary or supernumerary teeth: deferred in the MVP", and per U-05 also "prosthesis covers most of the arch"; 2.0 adds a machine-readable reason next to the tag.

### D-05 Null with a reason — accepted at the Phase 0 gate (1.11.2026)
Every 2.0 field is present; a field without a value is `null` and its name appears in the `null_reasons` map of the containing object with a reason from a closed vocabulary (`docs/schema/README.md`). The validator enforces null ⇔ reason.

### D-06 No timestamps or raw filenames in outputs — accepted at the Phase 0 gate (1.11.2026)
2.0 documents carry hashes and runtime, not dates or source filenames; the clinic-internal audit log keeps the time. Finding: labeler 1.1 writes `meta.saved_at` (ISO date) and `meta.source_file` (anonymised name) into JSON that travels to the pod; proposal: `collect --zip` strips `saved_at` before packing (to check in the archive).

### D-07 Vertex identity — accepted at the Phase 0 gate (1.11.2026)
Only STL is welded (it has no shared vertices); indexed PLY and OBJ keep their vertex arrays exactly, so `labels` stay index-identical with the labeler (which rejects a label array of a different length) and with Teeth3DS+ JSON. Duplicate vertices in PLY/OBJ are handled on the working copy only.
Amendment after review (verified in the labeler source): the labeler welds STL — and non-indexed PLY — itself with three.js `mergeVertices` (tolerance 1e-6, first-occurrence order). dental-seg welds STL by exact position in first-occurrence order; labels made on an STL are accepted only together with the labeler's own PLY (the "PLY + JSON" export), which then becomes the reference vertex array. CONV-07 includes an STL case.

### D-08 Pair documents for occlusion and longitudinal results — accepted at the Phase 0 gate (1.11.2026)
Per-scan documents are `dental-seg/2.0`; both-arch results are `dental-seg-occlusion/2.0` (upper + lower + bite transform) and two-visit results are `dental-seg-longitudinal/2.0`. The per-scan `occlusion` and `longitudinal` fields hold references (or null with a reason).

### D-09 Large arrays in sidecars — accepted at the Phase 0 gate (1.11.2026)
Per-vertex float arrays and per-instance index lists may be stored in a sidecar `.npz` referenced by path and SHA-256; inline arrays are allowed for small meshes. Per-instance membership defaults to "derived from `instances` / `face_labels`" to avoid duplication.

### D-10 Supernumerary record — accepted at the Phase 0 gate (1.11.2026)
Per-vertex code 2xx; the tooth record carries `code` = 2xx, `supernumerary = true`, `fdi = null` (reason `supernumerary`) and `nearest_fdi` = code − 200, so no consumer keyed by FDI can merge it with the real tooth. Per-tooth files and all cross-references use `instance_id`; pair documents use tooth codes (2xx allowed). Amended after review.

### D-11 Position class of primary and supernumerary teeth — accepted at the Phase 0 gate (1.11.2026)
`position` (1–16) of a primary tooth is the class of the corresponding permanent site (5x→1x, 6x→2x, 7x→3x, 8x→4x); of a supernumerary, the class of its nearest permanent position.

### D-12 Requirements as data — accepted at the Phase 0 gate (1.11.2026)
Requirement, edge-case and risk rows live in `docs/phase0/tools/*.py`; tables are generated and cross-checked by `build_docs.py`. IDs never change meaning; retired rows are marked, not reused.

### D-13 Face-count range — accepted at the Phase 0 gate (1.11.2026)
Below 20 000 or above 2 000 000 faces the scan is refused with `face_count_out_of_range`; the prompt does not specify the behaviour.

### D-14 Unscored rows at a gate — accepted at the Phase 0 gate (1.11.2026)
See thresholds T-22.

### D-15 k-of-n tiers — accepted at the Phase 0 gate (1.11.2026)
See thresholds T-19 and `docs/requirements/edge_cases.csv`. Amended after review: every row where a non-tooth could be labelled as a tooth is tier A; tier A allows 20 % flagged failures at any n; manifest identity is deterministic (tier D); scanner slices are scored by the slice-metric floor (tier M); unrepresentative synthetic proxies do not count toward n.

### D-16 Handedness table not assumed — accepted at the Phase 0 gate (1.11.2026)
The code-side table seen in labeler 1.1 (lower +x→Q4, −x→Q3; upper +x→Q2, −x→Q1; comment: mirrors `fdi.py`) is recorded as **unverified**. It matches the §2 worked example, but nothing relies on it until the Phase 1 data test (CONV-02) passes. The table lives in the versioned file `docs/schema/side_table.json` (`verified: false`); the validator reports position mismatches against it as warning W06 and makes them errors only after the table is marked verified.

### D-17 Licence roles until letters are filed — accepted at the Phase 0 gate (1.11.2026)
Product weights may use: Teeth3DS+ and 3DTeethLand (Udini permission for product development as stated by the user on 28.10; the letter must be filed before any release), Poseidon3D, ProsthoObjects3D and Basel (CC BY 4.0, attribution), Bite2Text and Bits2Bites (ditto permission including commercial use; check that it covers the Ferrara-owned sets). Existing exposure: the current product baselines `teeth3ds_v1` and `main_v1` are already trained on Teeth3DS+ and Poseidon3D, so filing the Udini letter and confirming the Poseidon3D licence are needed for models that already exist, not only for future ones. Tsinghua, TeethAlign3D and STSR train **research weights only** until a filed letter states product use. Clinic scans: product use after the lawyer confirms the legal basis for scans and pod transfer (Q6).

### D-18 Bolton in Phase 3 — accepted at the Phase 0 gate (1.11.2026)
§4 lists Bolton under occlusion outputs, but it needs both arches' widths, not a bite transform; it is built and tested with the arch metrics in Phase 3.

### D-19 Curve of Wilson definition — accepted at the Phase 0 gate (1.11.2026)
The prompt names the metric without a definition. A sourced definition is chosen in Phase 3 with the clinician; until then the field is null with reason `definition_pending`.

### D-20 Minimal labeler update before Phase 6 — accepted at the Phase 0 gate (1.11.2026)
Labeler 1.1 supports only 11–48, gingiva and 99 (primary codes are invalid in it). Phase 2 gates on objects, primary teeth, supernumeraries and tori would therefore stay unscored. Proposal: a labeler 1.2 in Phase 1–2 adds codes 51–85, 211–248, 100–104 and typed objects, keeping the PLY + JSON exchange format; the full review-loop work stays in Phase 6.

### D-21 3DTeethLand evaluation and overlap — accepted at the Phase 0 gate (1.11.2026)
The 100 test scans are hidden, so landmarks are evaluated on a patient-level held-out part of the 240 public scans and reported with both the official mAP/mAR and MRE/SDR. 3DTeethLand scans are Teeth3DS+ scans: any landmark-training scan that lies in the Teeth3DS+ official test list is excluded from training whenever the landmark model shares weights or features with segmentation, and the overlap is reported.

### D-22 Deliverable language — accepted at the Phase 0 gate (1.11.2026)
English code and repository documents; Ukrainian for technician-facing material and for reports to the user.

### D-23 Tag `partial` vs scan flag `partial_scan` — accepted at the Phase 0 gate (1.11.2026)
In v1 the tag `partial` means "a partially erupted tooth is present" (labeler 1.1). A partial or quadrant scan is marked by `scene.partial = true` and the flag `partial_scan`, never by the tag. Found in the review.

### D-24 Sign conventions for tooth angles and movements — accepted at the Phase 0 gate (1.11.2026)
Translations: + mesial, + buccal/facial, + extrusion. Tip (crown angulation): positive when the incisal or occlusal part of the crown long axis is mesial to the gingival part; torque (crown inclination): positive when the incisal or occlusal part of the crown is facial to the gingival part — Andrews' conventions (Am J Orthod 1972; to re-check against the paper in Phase 3). Rotation about the long axis: + = mesial edge facial (vestibular), − = mesial edge oral (G-18); reports give the sign with words.

### D-25 Closed vocabulary of flag codes — accepted at the Phase 0 gate (1.11.2026)
Flag codes come from the list in the schema (`FLAG_CODES` in `build_schema.py`); a new code needs an entry here, so consumers can route every flag.

### D-26 Pseudonymous IDs contain a letter — accepted at the Phase 0 gate (1.11.2026)
`id_patient` and the ID part of `scan_id` must contain at least one letter, so a raw (digit-only) card number can never pass as a pseudonym; importers prefix digit-only external IDs. Found in the review.

## Phase 0 gate — user answers (1.11.2026, `docs/phase0/GATE.md`)

### G-01 Where work runs (Q1) — accepted
Development in this chat; the user attaches archives here; the clinic Mac is used only for steps that touch clinic data. No monthly GPU limit given: every pod run is approved separately with an hours estimate.

### G-02 Starting code (Q2) — accepted
Start from `aligner-seg-runpod.zip` (received 1.11.2026). The branch A archive will be sent if found; otherwise `draft` and `label-stats` are re-implemented.

### G-03 Language (Q3) — accepted
English code and repository documents; Ukrainian technician material and reports to the user (D-22).

### G-04 Licence evidence (Q4) — accepted with detail
D-17 holds. The Udini and ditto letters come first because the current models depend on them. Bite2Text and Bits2Bites count as covered only if the ditto letter names them (or "all datasets") together with commercial use; otherwise a one-sentence confirmation from their authors (including Ferrara) is needed.

### G-05 Clinic labelling state (Q5) — accepted
No clinic labels yet (default). If only one technician is available, the clinician labels the second copy of `batch_00_calib`. New exports: not stated.

### G-06 Clinic scans stay on the Mac (Q6) — user's modification, supersedes the Q6 default
Until the lawyer confirms the legal basis, clinic scans stay on the clinic Mac: pre-labelling and test evaluation on CPU only. They never go to a pod and enter no weights at all — product or research — because research weights are also trained on pods and the prompt (§8) allows the transfer only after the lawyer's confirmation. The question for the lawyer: do the consents already reviewed for photos cover anonymised scans and their transfer to a contractor (RunPod) for model training? Phase 1 needs only open datasets and is not blocked.

### G-07 Clinic case types (Q7) — accepted
The archive contains removable partial dentures, implants with abutments and partially edentulous areas (further types to be listed by the user). Types that are absent or have fewer than 20 scans stay `no_data` and their outputs are not claimed.

### G-08 Colour, consumers, specialty order (Q8–Q10) — accepted defaults
Geometry only (colour kept in archives); blocks 3–6 and `dental-ct` fusion first, then `photo-analysis`; orthodontics → prosthodontics/implantology → periodontics/restorative → pediatric → gnathology/aesthetics.

### G-09 Bite frame of Primescan exports (Q11) — accepted with detail
Until a shared frame is shown, separate upper/lower files are treated as unregistered. The user notes that the scanner workflow exports STL after the buccal bite has been registered in the model phase, so same-visit exports are probably in one frame; this is checked in Phase 1 on same-visit upper/lower pairs already in `anon_share` (on the Mac), provided `anonymize` keeps the coordinates.

### G-10 ArchForm-style correction (Q12) — accepted
In Phase 6; earlier if technicians in batches 00–01 often redraw whole teeth instead of correcting boundaries.

### G-11 Thresholds (Q13) — accepted as starting values, with a split boundary-spill distance
T-01…T-23 accepted as starting values. The boundary-spill distance is split (T-17): tooth–gingiva X_g = the technicians' 95th-percentile disagreement (provisional 1.0 mm); tooth–tooth X_t = 0.5 mm, or that disagreement if it is larger. The user's bar is no spill onto a neighbouring tooth: 1 mm at a contact is twice a typical anterior IPR (about 0.5 mm) and corrupts widths for Bolton and space analysis. Estimator rule and k-of-n tiers accepted. Reviewing clinicians: names not yet given; a reviewer never assesses scans they labelled; an external colleague may be involved.

### G-12 Regulatory target (Q14) — accepted with detail (user-supplied, to confirm with a consultant)
No target yet; documents kept per Technical Regulation №759 (medical devices; №758 covers in vitro diagnostics) and EU MDR. User's reading of the transition: the new regulations and the repeal of the 2013 acts apply from 31.12.2030; devices placed on the market under the old rules before 30.12.2030 are not restricted, so the 2013 rules apply on the Ukrainian market until the end of 2030. The device class may differ between the old and new rules — the first question for the regulatory consultant.

### G-13 Deployment and performance hardware (Q15) — accepted
Clinic Mac (cloud later); access limited to the clinic's doctors and technician; daily volume not stated. T-16 machines: CPU = the clinic Mac itself (not the VM inside the Claude app); GPU = A100 SXM on RunPod.

### G-14 Least acceptable failure (Q16) — accepted
Silent wrong numbering > boundary spill > missed object > refused scan.

### G-15 First demonstration (Q17) — accepted
First: the 600-scan comparison with the official code, then a demo on the 30 clinic test scans after clinician review. Deadline not stated. User's estimate: labelling the 30 test scans takes 5–8 technician hours plus a few clinician hours.

### G-16 Sources and stable teeth (Q18) — accepted with an addition
18.1: labeler source and project documents are copied into the repository. 18.2: no default list of stable lower teeth; the clinician declares them per pair, or bone via CBCT when available. Addition: after registration each declared-stable tooth shows its own residual; a tooth moving more than a threshold (set in Phase 3) raises flag `stable_tooth_moved` and the clinician reviews the choice.

### G-17 Phase 0 conflicts (C1–C9) — accepted
D-01…D-23, D-25 and D-26 accepted as proposed.

### G-18 Rotation sign (C10) — accepted, completes D-24
Rotation about the long axis: + = mesial edge facial (vestibular), − = mesial edge oral. Reports state the sign together with words, e.g. "+12°, mesial edge facial".


## Phase 1 decisions (proposed 1.11.2026; to be accepted at the Phase 1 gate)

### D-27 Schema 2.0 draft 2 — proposed
Changes to the Phase 0 draft, all inside `2.0.0-draft.2`: flag codes `stable_tooth_moved` (G-16), `unusual_arch_size`, `arch_asymmetric`, `few_teeth`, `unmapped_v1_flag` (every aligner-seg free-text flag maps to a code, unknown text is kept under `unmapped_v1_flag`) and `weld_ambiguous` (D-33); nullable with a reason: `eruption`, `restoration`, `mesh.units_detected` and `mesh.scale_to_mm` (refusals), `scene.edentulous` and `edentulous.state` (Phase 1 does not assess edentulism, so it never writes an unverified "none"); mesh format `off`; unit `m` (D-28); `n_vertices`/`n_faces` may be 0 so that a refusal of an empty file is still a document; validator rule R24 (rescaled ⇔ a unit other than mm, and every rescale carries `rescaled_units`). Per-vertex and per-face arrays are checked with numpy against the same constraints as the JSON Schema (7.5 s → 0.05 s on a 44 k-vertex scan); the structural check sees the rest of the document unchanged.

### D-28 Unit detection: millimetres first, ties refused — proposed; the question is answered by G-20
Rule in `dentalseg/units.py`: an arch-sized reading in mm (20–130 mm) is mm; a crown-sized mm reading (3.5–20 mm) is refused (a die or crown scan in mm must not be rescaled ×10); otherwise the single other unit with an arch-sized reading is accepted, several (only cm vs inch can tie) are refused, never ranked. Metres are added to IN-06's list because aligner-seg's anonymiser already rescales metre files. Declared units (`--units`) override detection; every non-mm unit is flagged. Size alone recovers mm, µm and m always, inch below 50.8 mm and cm never — short of IN-06/T-13 (100 % recovery of cm and inch copies). A tie-break by segmenting under both scales was tried and rejected: at 1/2.54 scale teeth3ds_v1 still finds 9–11 "teeth" with confidence 0.85–0.89 on synthetic arches. Question for the gate: accept "declare cm/inch" for those files, or require another cue (scanner metadata) in Phase 2.

### D-29 Candidate poses — proposed
When aligner-seg's anterior cues disagree or the occlusal side is uncertain, the scan is also segmented in the flipped pose(s); the result with the highest plausibility (mean tooth confidence × 0.8 per arch-order flag × 0.9 if a label is split) wins if it leads by ≥ 0.05; otherwise the first pose is kept, the scan is deferred (`orientation_uncertain`). The score and the 0.05 margin are provisional engineering values, to be calibrated on the reviewed clinic test (IN-13).

### D-30 Refusals are documents — proposed
A face count outside 20 000–2 000 000 (D-13) and undetermined units produce a valid 2.0 document with every label 255, no teeth, units null with a reason and a flag of severity `refuse`; the v1 export maps 255 to 99, so a refused scan can never train or be scored as gingiva (NFR-21).

### D-31 v1 export — proposed
Codes down-mapped as OUT-06; `instances` labeler-style (rank of the code among the teeth present; 99 and down-mapped codes get 0, unlike aligner-seg's `instances_from_labels`, which also numbers 99); `face_labels` always written; meta carries status, `prosthesis_code` 99, producer, counts and the annotation fields — never dates or source file names.

### D-32 Unchecked pre-labels never train (CONV-11) and no dates leave the clinic (D-06) — proposed; completed by G-23
`collect` treats a file with status `labeled` and `edited_vertices` = 0 as the model's pre-label (status `auto`, not collected) unless the technician spent at least `--min-active-seconds-unedited` on it; until that threshold is set from the calibration batch, every unedited file is downgraded. Files without `edited_vertices` (other tools) keep their status. `meta.saved_at` and `meta.source_file` are stripped from every JSON written to the training layout and to `_second_labels`. An unedited second labeller is not used as a calibration pair.

### D-33 STL weld identity with the labeler — proposed (closes K-12 for scanner STL)
Golden test against the labeler's own code path run with three.js 0.160.0 from npm (`tools/weld_golden.mjs`): binary and ASCII STL give identical vertex arrays and faces in both. The two rules differ only for distinct corners closer than about 2e-6 mm (three.js truncates x·1e6 + 0.5, numpy rounds); such pairs are counted and flagged `weld_ambiguous` (review), and the labeler's PLY export stays the reference for labels made on an STL (D-07).

### D-34 Benchmark conventions — proposed; completed by G-22
`dentalseg bench` scores every scan of a named list (scans our import rejected are read from the dataset zips), records the list's sha256, and reports both our means and the 3DTeethSeg'22 aggregation as the official script computes it, with failed, missing and tooth-less predictions counted 0 / 0 / 0 (`docs/phase1/official-scorer.md`). "All numbers correct" is reported two ways (`all_gt_identified`: every GT tooth identified; `all_correct`: and no extra tooth), because the definition behind the published 87 % is not recorded. `compare` refuses different lists, bootstraps over patients and leaves TIA and all-correct margins "pending" until the replicate run (T-20). The official Teeth3DS+ split is per scan (a patient's upper jaw can be in training and the lower in testing, `alignerseg/splits.py`): benchmarks on it pass `--allow-patient-overlap` with that reason, names and content stay hard checks, and the summary adds the patient-clean subset. Finding of the leakage assertion: the import carved validation scans by scan, so teeth3ds_v1 and main_v1 had patients in both train and val (model selection only, not the test); from now on validation is carved by patient (`--val-by scan` reproduces the old split for the replicate run).

### D-35 Branch A — proposed; closed by G-21 (`draft` not restored)
The branch A archive was not received (G-02). `label-stats` is re-implemented as `dentalseg label-stats` (counts per code, status, tag, jaw; no scan names; reads folders and zip parts) and covers PED-07. The classical `draft` command is not re-implemented: its algorithm is not recorded anywhere we can read, and `prelabel` (model pre-labels, status `auto`) covers the same need. Question for the gate: still needed?

### D-36 Scene v0 and leakage fingerprint — proposed
Scene v0 (IN-10): `closed_model` when the frame's occlusal cue came from the base (the cue ModelChooser uses), `partial` when the scan is not U-shaped (second / first principal extent < 0.55), flag `both_arches_in_file` when a second piece holds more than 5 % of the faces (the anonymiser's statistic). Impressions, edentulism and software processing are null with a reason. Leakage (NFR-02): train/val/test disjoint by name and patient, and by content — identical file bytes or the same pose-free descriptor (surface area and the three principal extents within a relative 1e-4). Re-meshed copies are not caught (KNOWN_ISSUES).

### D-37 G-06 enforced in the scripts — proposed
`scripts/runpod_clinic.sh` refuses to start (exit 3) unless `CLINIC_PODS_APPROVED=1` is set, which the user does only after the lawyer's confirmation is recorded here; `status`, `stop` and synthetic smoke runs still work. `alignerseg collect --zip` reminds that its archive stays on the clinic Mac. `docs/data-protocol.md` and `docs/runpod_clinic.md` carry the same notice. The Phase 1 gate script touches no clinic data.

### D-38 Changes after the independent review of Phase 1 — proposed
The review (a separate agent reading the code, not the conclusions) reproduced ten problems; all are fixed and each has a regression test (`tests/dentalseg/test_ds_safety.py`):
1. Text from outside the builder (model name, licence note, messages of the core) is scrubbed of dates before it enters a document (`dentalseg/privacy.py`); a dated licence note no longer makes every prediction fail.
2. `compare`: a scan the candidate fails on, or a value it lacks, makes the candidate worse on every metric (before: silently dropped, so a crashing candidate could pass); failures of the baseline only are listed; `compare` exits 2 when a metric is not "not worse"; no margin proposal from a replicate pair with failures; any failed scan fails a reproduction; summaries count missing values.
3. `bench --train-split` checks content when given `--leakage-index` (the listed scans missing from the index are fingerprinted) and states in the summary which checks ran; the gate script passes the index to every bench run.
4. A v1 file without `meta.status` is never assumed human-labelled on import (`--status` must say so); an unedited `labeled` file becomes `auto` on import as in `collect`; the core's `predict` and `evaluate` now write `meta.status = auto` into their labels JSON.
5. Messages never repeat a file name that is not an anonymised scan id; scan ids with separators or dates are refused before anything is written.
6. Rule R12 finds dates next to "_" and scanner timestamps (`2026-11-15`, `20261031093000`); two invalid examples added (38 in all).
7. The harness scores the v1 view of both labellings, so 2.0 region and unknown codes in ground truth are never counted as teeth.
8. `docs/phase1/official-scorer.md` corrected: accepted scans carry label-derived ground-truth instances (as in the published run); the gate run measures whether the originals differ.
9. Tests for the CLI paths (bench, summarize, official-lists, calibrate-margins, verify-handedness, predict, export-v1, import-v1) and the schema self-test inside pytest.
10. Gate script: the split-file count no longer trips the error trap, a crash of `summarize`/`compare`/`verify-handedness`/`check-leakage` stops the run while their findings (exit code 2) are reported, and the step-10 bench has the leakage assertion.
Not changed: CONV-04 (a scan whose name says the wrong jaw is numbered in the wrong quadrants without a flag) stays open for Phase 2.

## Phase 1 gate — user answers (1.11.2026)

### G-19 Pod runs and the seed replicate — approved with conditions
Both pod runs approved (the gate run and the seed replicate). The replicate must differ from teeth3ds_v1 only in the training seed: the same train/val split (1107/58, `--val-by scan`), the same learning-rate schedule and the same number of epochs, 76. A time budget does not guarantee that (a pod with fewer vCPUs fits fewer epochs and the seed difference mixes with the hardware difference), so the epoch count is fixed. If it could not be fixed, the run would count for the margins only with 76 ± 1 epochs. If the seed-to-seed difference is larger than half of the proposed margin, another seed is needed before T-20 is approved.
Implementation: `dentalseg replicate-config` takes the configuration stored in `teeth3ds_v1.pt` and changes only the seed, the epoch count (76, no time budget, no hard stop) and the paths (`replicate_seed43.diff.json` lists every change); `dentalseg replicate-check` refuses to train on another split and afterwards checks the epochs and, when the original run's `metrics.csv` is still on the volume, the learning rate of every epoch; `calibrate-margins --replicate-check` proposes no margin from an invalid replicate and marks `another_seed_needed` when |seed-to-seed mean| > half the proposed margin. `num_workers` stays 24 as in the original run (it changes the augmentation random streams); on a pod with fewer vCPUs this is slower, not different.
Refinement (D-39): `teeth3ds_v1.pt` records only its best epoch (76, validated every epoch), not the planned count, so before training `replicate-check` also reads the original run's `metrics.csv` when it is still on the volume and stops unless the original trained exactly 76 epochs and its learning rate ended at the floor (`min_lr`, reached only at the end of the planned schedule); afterwards it also requires the replicate's own schedule to end at the floor.

### G-20 Units — answered; closes the D-28 question
Refusal with an explanation; the user states the unit. No heuristics in Phase 2: scanners and CAD write STL in millimetres and such files are rare. Only a unit the file names itself is taken (the `unit` attribute of 3MF, when 3MF input exists). A unit stated by hand is recorded as a separate scale factor with a QA flag (`units_declared`, new code). Refusals are counted in a journal (`refusals.csv` next to the outputs); the question is reopened only if they occur in practice.

### G-21 Branch A `draft` — not restored; closes D-35
The branch A archive is no longer looked for. For the "click in the centre of a tooth" mode (Q12, G-10) the boundary is built from the model's probabilities and the curvature (graph cut from the click point), which is better than the classical draft. The status `draft` stays in the format.

### G-22 Benchmark split — answered; completes D-34
Gates are decided on the official split, because only it is comparable with the baseline and the literature. The patient-clean subset is always reported next to it, with the number of scans and a 95 % CI. If the candidate is worse than the baseline there by more than the non-inferiority margin, that is an open question in the report even when the official row passed. Implementation: `bench` writes `patient_clean.txt` and the subset's means with patient-bootstrap CIs; `compare --clean-list` adds the subset comparison and lists open questions; the exit code follows the official rows.

### G-23 Unedited files (CONV-11) — answered; completes D-32
Unedited files do not train. The doctor reviews every test scan (as planned) and, of the unedited training files, only 2–3 per delivery to check the technician; the rest wait for the threshold calibration, after which `collect` sorts them by the C9 rule itself. An unedited scan is one the model already labels correctly, so it adds little to training, and the doctor's time is the scarcer resource. Implementation: `collect --review-per-batch 3` writes `doctor_review_sample.csv` (deterministic choice per delivery, test scans excluded) and a note in `collect_summary.md`.

### G-24 Jaw contradiction before Phase 2 (CONV-04 v0) — requested
Agreed that CONV-04 is the first task of Phase 2. Before it, the existing `jaw_from_widths` is switched on as a contradiction flag without renumbering: upper central incisors are about 1.7 times wider than lower ones, so a swapped jaw shows in the widths. Implementation: `pipeline.jaw_check` adds `jaw_label_conflict` (severity review) when the widths fit the other jaw with the function's own thresholds (cost ratio ≥ 2); positional classes do not depend on the stated jaw, so the check is independent of the name. The thresholds are not calibrated for this use: the gate run measures, on correctly named Teeth3DS+ scans, how often the check agrees (a swapped name would be caught), is unsure, or contradicts (a false alarm).

## Phase 1 — after the gate answers

### D-39 Replicate checks, per-seed files and margin refusals — proposed
1. The exported checkpoint keeps only the best epoch, so "76 epochs" is the best epoch of teeth3ds_v1; the planned count is known only from the original run's `metrics.csv`. When that file is on the pod volume, `replicate-check` stops the replicate before training if the original did not train exactly the requested number of epochs to the end of its learning-rate schedule (last lr = `min_lr`); the message names the count to use (`REPL_EPOCHS`), and the user decides. Without the file, the replicate runs the fixed 76 epochs as decided in G-19 and `replicate_check.json` says the original schedule could not be compared.
2. After training the replicate's own learning rate must end at `min_lr` (a run stopped before the end of its schedule does not count), and epochs are compared by the `epoch` column, so a row lost at a pod restart does not shift the comparison.
3. `calibrate-margins` proposes no margin for a metric with a value missing in either run (for example no boundary distance when a scan has no predicted tooth); before, only values missing in the second run blocked the proposal. The other metrics are unaffected; the missing scans are listed per run.
4. Training data: `alignerseg train` skips split scans that have no preprocessed file with a warning only, so a replicate on a thinner set would still show a 1107/58 split. Before training, every train/val scan must have its file; when the original run's copy of `preprocess/index.csv` is on the volume, the data-describing columns (jaw, face counts, ignored faces, arch width, symmetry) of every train/val scan must match it. The gate script reuses the preprocessed data already on the volume and records whether it did (`replicate_inputs.txt`; per seed, `replicate_inputs_seedNN.txt`, since D-40).
5. A failed pre-check skips the replicate (no training) instead of failing the gate run: the gate results are packaged as usual and the closing message says the replicate was not run; a re-run with the corrected setting repeats only that step. A crash of the check itself still stops the run.
6. Every file of a replicate carries its seed (`train_seed43/`, `model_seed43.pt`, `replicate_check_seed43.json`, `margins_proposal_seed43.json`, done marker per seed). Before, a second replicate (`SEED=44`, needed when `another_seed_needed`) would have found the step marked done or, run by hand, resumed seed 43's `last.pt` in the shared `train/` folder and silently exported seed 43's weights as seed 44. When the gate run is complete, `REPLICATE=1` without `restart` now runs only the replicate step and packages the results again; packaging takes only `metrics.csv` and `config.yaml` from training folders.
After an independent review of the replicate path (seven findings, all fixed; the reviewer read the code, not these notes):
7. The original run folder is used as the reference only if its `metrics.csv` carries the checkpoint's best epoch and that epoch's validation mIoU exactly (the exported checkpoint keeps both); a later, unrelated run in the same folder (for example after `runpod_teeth3ds.sh restart`) would otherwise have set the epoch count, split and data references. On a mismatch the pre-check stops and names the remedy: `ORIG_RUN=<that run's folder>` or `ORIG_RUN=none`.
8. Whole learning-rate schedule: `replicate.expected_lrs` reproduces the end-of-epoch learning rate of a fixed plan from the configuration (warm-up, lr, min_lr, steps per epoch from the split and the batch size; a test fails if `alignerseg/train.py`'s schedule changes without it). Before training the original must follow a fixed plan of its own length (this catches an original resumed in its first two epochs, whose budget shrank the plan one epoch late, and one stopped before the end of its plan), and `REPL_EPOCHS` is suggested only then; after training the replicate must follow its own fixed plan exactly (this catches a resume with another plan even without the original folder). This supersedes the end-of-schedule test of items 1–2, which stays as a fallback.
9. Before training, an earlier attempt of the same seed with another planned count stops the replicate (a resume would mix two schedules; move `train_seedNN` away or use another seed); the gate script compares epochs with tolerance 0, since the count is fixed (G-19's ±1 applies only when it cannot be fixed); the baseline's own seed is refused; the model file appears only complete (export to `.part`, then rename), because it marks training as done.
10. Every bench run records its environment in `summary.json` (sha256 of the code of both packages, torch and numpy versions, device, mode). `calibrate-margins --env1/--env2` proposes nothing when the two runs differ, and the gate script scores teeth3ds_v1 again in the replicate's run when its step-8 bench differs (for example `SEED=44` later, with a newer archive or on another GPU), so code or hardware differences are never counted as seed noise.
11. `calibrate-margins` also proposes nothing after scans that failed in both runs, nor for a metric with a value missing in both runs (before, both were dropped silently).
12. The closing message names an invalid replicate (`replicate_check_seedNN.json`) or `another_seed_needed`, with the command for the next seed.
Tests: `tests/dentalseg/test_ds_gate_decisions.py` (the schedule of a budget-shortened 400 → 76 run equals a fixed 76-epoch run exactly; an original resumed after epoch 1 differs at epoch 3 only; a foreign original, a mixed-plan resume, the baseline's seed and different environments are all refused).

## Phase 1 gate run on the pod (3.11.2026)

### G-25 The same scan under two IDs in the official Teeth3DS+ split — treated like patient overlap (user's answer, 3.11.2026)
Finding: the first gate run stopped at step 6, as designed. Among the 1756 accepted Teeth3DS+ scans there are 23 groups of byte-identical meshes under different IDs (50 scans; 3 groups of three); 12 of the 591 accepted test scans have such a copy in teeth3ds_v1's training data (11 in train, 1 in val), mostly a whole patient re-published under a second ID (both jaws). The copies were annotated separately: the tooth sets differ in 5 of the 23 groups (for example 12 against 13) and the gum fraction is identical in only 6. The Teeth3DS+ paper does not mention duplicates. Steps 1–5 passed (tests 327 passed; data md5; import 1756 accepted, split 1107/58/591 as in the original run).
Decision (the user chose the recommended option): as with the per-scan patient overlap (D-34, G-22), the duplicates are allowed explicitly, with the reason recorded, for the official benchmark lists only (`--allow-content-duplicates REASON` on `check-leakage` and `bench`); gates are decided on the official lists, comparable with the published 0.885 / 0.965 (which include the 12 copies); the patient-clean subset counts IDs of one content as one patient, so it excludes the copies and their other jaws; every group is reported with how the copies' labels differ (`leakage/duplicate_groups.csv`, `leakage/duplicates.csv` + `.json`, `same_content_in_training.txt` per bench). Training jobs and our own splits keep the hard content check; the seed replicate keeps teeth3ds_v1's training data as it was (G-19), copies included. The gate script now re-runs its self-tests when the code changed since they ran (step 2 records the code's sha256).


## Phase 1 gate run on the pod, complete (results of 4.11.2026)

The third start ran every step (code d7de0b47, RTX A6000, 0 failed scans in any run): teeth3ds_v1 reproduced its published numbers on the 591 accepted scans (mIoU 0.8850 against 0.885, TIA 0.9654 against 0.965; T-REPRO passed); all 600 official test scans: 3DTeethSeg'22 score 0.9623; the seed-43 replicate repeated the recipe exactly. Results and analysis: `docs/phase1/PHASE1_REPORT_uk.md`.

### G-26 CONV-02 criterion and the verified side table — accepted (user's answer, 4.11.2026)
Finding: under the first criterion ("checked" = orientation cues agree) the quadrants agreed in 1776 of 1786 checked scans (upper 899/900, lower 877/886) and the central incisors disagreed in 71 (11 upper, 60 lower), so CONV-02 did not pass. In every one of these disagreements both central incisors lie on the same side of the frame's midline: the midline does not pass between them, so the frame failed, not the table (in 9 of the 10 quadrant disagreements the centrals are 19–30 mm off it — most likely a wrong front direction). No scan shows the mirror pattern (both quadrants and both centrals on the opposite sides). The import excluded those 10 scans, but its check uses the table, so it is not counted as evidence.
Decision (the user chose the recommended option): a scan is *checked* when its cues agree **and the frame's midline passes between the two central incisors** (their mean x have opposite signs). The added condition does not use the table and cannot hide a mirror: under a wrong table the centrals still lie on opposite sides, only the other way round, and the scan counts as a disagreement. Pass = every checked scan agrees (quadrants and centrals) and ≥ 50 checked per jaw. On the pod measurement: upper 888/888, lower 821/821 — **CONV-02 passed**, and the user set `verified: true`. The table's content is unchanged; its version is `conv-1` (was `conv-draft-0`), so documents made under the unverified table carry a W06 warning on the version, and a position that contradicts the table is now an error (W06 at error level). The criterion was proposed after the data were seen; that is why it was the user's decision. Frame failures (71 with the midline missing the centrals, 6 without both centrals, 14 with disagreeing cues) stay open under CONV-05 with their list (`handedness/handedness.json`). IN-15 and OUT-15 are unblocked. `dentalseg verify-handedness --from-csv` judges an earlier measurement again under the current criterion; the gate script does so for a measurement made before G-26.

### G-27 T-20 from three seeds — accepted (user's answer, 4.11.2026)
Finding: the seed-43 replicate is valid (same split and preprocessed data, 76 epochs, the learning rate of every epoch as in the original, the same evaluation environment) and worse than teeth3ds_v1 (seed 42) on every metric: mIoU 0.8813 against 0.8850, TIA 0.9615 against 0.9654, ASSD 0.1725 against 0.1631 mm, HD95 1.170 against 1.093 mm; the 95 % CI of the difference excludes 0 for mIoU, TIA, ASSD, HD95 and TSA. Proposed margins: mIoU 0.008, TIA 0.008, all teeth identified 0.032, all numbers correct 0.022, ASSD 0.014 mm, HD95 0.117 mm, TSA 0.003, exp(−TLA) 0.018, TIR 0.006. The half-margin rule (G-19) asks for another seed for ASSD (0.0094 > 0.007) and HD95 (0.077 > 0.0585); mIoU and TIA are just below it (0.0036 and 0.0039 against 0.004).
Decision (the user chose the recommended option): one more replicate, seed 44, under the same conditions; then T-20 per metric = **the larger of the two proposals** (42 vs 43, 42 vs 44), a metric getting a margin only if both proposals for it are valid; no further seed. `dentalseg combine-margins` implements it; the gate script writes `margins_t20.json` once two replicates exist. The margins still need the user's approval after that run.

### G-28 Pod run: main_v1 and seed 44 — approved (user's answer, 4.11.2026)
One start on RTX A6000 with the same volume, ≈9 h: main_v1 (step 12, ≈1–1.5 h), then the seed-44 replicate (step 13, ≈7 h, with teeth3ds_v1 scored again because the code changed); about 2.5 h more on a new volume.

### D-40 main_v1 in the gate; step numbers — proposed
The gate condition names the baselines, and CONV-09 names both: teeth3ds_v1 (T3D 591) and main_v1 (T3D 591, Poseidon3D 34). The first gate script reproduced teeth3ds_v1 only — an omission, found when the results were read. Step 12 now reproduces main_v1 through the same harness: Poseidon3D from Zenodo (md5; a zip on the volume is reused), its import, main_v1's training split — the original run's (`ORIG_MAIN`, default `/workspace/main-run`) when that folder carries main_v1's fingerprint (best epoch 20 and its val mIoU, as D-39), else rebuilt as `runpod_main.sh` made it (Teeth3DS+ import split + Poseidon3D ×3) and compared with the recorded counts 1533 / 68 / 625 (`dentalseg training-split`) — then the leakage assertion (Teeth3DS+ with the D-34/G-25 allowances; Poseidon3D with none), `bench` on all 600 Teeth3DS+ test scans and the 591 subset (`main_v1@t3d-test-591`), and `bench` on main_v1's Poseidon3D test models (`main_v1@pos-test-34`), both against the published numbers within T-REPRO. The step runs apart from the rest: if it fails (a slow Zenodo, a leakage finding), the replicate still runs and the next start repeats only this step. The replicate became step 13 (its marker `13_seedNN`; a marker `12_seedNN` of the earlier numbering counts as done) and the archive step 14 (an archive marker 13 of the earlier numbering is cleared on start), so a volume of the earlier run repeats only what is missing. Two informational leakage reports of step 6 (the official lists, teeth3ds_v1's import split with its val by scan) are worded as findings, not as a stop (`check-leakage --report-only`); before, they printed "the job must not start" although no job uses those splits.
An independent review of this change set (a separate agent reading the code, each finding reproduced) found five problems, all fixed before the archive went out: (1) `set +e` does not lift the ERR trap, so a failure of step 12 would still have stopped the run before the replicate — the trap is now lifted around the step and set again after it; (2) a rebuilt split with counts other than 1533 / 68 / 625 passed silently — `training-split` now exits 2, the step writes the warning into `main_v1/summary.txt` and the closing message, and `reproduce` fails a list whose size differs from the published run's (591, 34); (3) an invalid replicate's proposal would have blocked every later combination — `combine-margins` now leaves a replicate out when its recipe check failed, its runs were scored in different environments or a scan failed (listed in `_replicates`), needs two valid replicates, and the closing note follows its exit code; (4) the main_v1 leakage check applied the Teeth3DS+ allowances to Poseidon3D too — two more checks without allowances (Teeth3DS+ test scans against main_v1's Poseidon3D training scans; Poseidon3D test models against all training scans) now run before the benches; (5) a PID file left by the earlier pod could name an unrelated live process after a restart and make `start` show the old log instead of starting — the script now checks the process's command line and removes the PID file when the pipeline ends. main_v1's original run folder is looked for in `/workspace/main-run` and then in `/workspace/results_main` (the extracted `results_main_*.zip` of that run), each used only if it carries main_v1's fingerprint.


## Phase 1 gate — second run and the user's answers (5.11.2026)

The second start (code 7186891, RTX A6000, a new volume, 0 failed scans in any run; 10 h 13 min) ran all 14 steps. main_v1 reproduced its published numbers on both lists (T-REPRO): Teeth3DS+ 591 mIoU 0.8843 against 0.884, TIA 0.9649 against 0.965, score 0.9730 against 0.9726; Poseidon3D 34 mIoU 0.7877 against 0.788, TIA 0.9191 against 0.917. teeth3ds_v1 scored again on the new pod gave the first run's numbers to the fourth decimal (mIoU 0.8850, TIA 0.9654, score 0.9709 on the 591), and the CONV-02 measurement repeated (upper 888/888, lower 821/821). With both baselines reproduced through the new harness, the gate condition is met. Results and analysis: `docs/phase1/PHASE1_REPORT_uk.md`.

### G-29 T-20 margins — approved (user's answer, 5.11.2026)
Finding: the seed-44 replicate is valid — the configuration differs from teeth3ds_v1's in the seed only (as seed 43's), split 1107/58, 76 epochs, the learning rate of every epoch equal to seed 43's (which equalled the original's); the raw data, the import split and the scan lists are byte-identical to the first run's. The new volume held neither the original run's folder nor seed 43's results, so on the pod only the replicate's own epochs and schedule were checked (K-23) and the two proposals were combined from the two archives with `dentalseg combine-margins` (both valid, same environment, no failed scan, n = 591). Like seed 43, seed 44 is below teeth3ds_v1 in mIoU: 0.8829 against 0.8850 (seed-to-seed −0.0021, 95 % CI −0.0050 … +0.0008), TIA 0.9634 (−0.0020), ASSD 0.1665 mm (+0.0034), HD95 1.105 mm (+0.012), but above it in every number correct, 0.821 against 0.812 (K-25).
Decision (the user chose the recommended option): **T-20 = mIoU 0.008, TIA 0.008, every ground-truth tooth identified 0.032, every number correct 0.030, ASSD 0.014 mm, HD95 0.117 mm, TSA 0.003, exp(−TLA) 0.020, TIR 0.006** (`margins_t20.json`; seed 43 sets seven of them, seed 44 every number correct and exp(−TLA)). They are now the default of `dentalseg compare` (`compare.T20_MARGINS`); the starting values (mIoU 0.003, ASSD 0.01 mm) stay the floor of `calibrate-margins`. As G-27 decided, no further seed is run: the seed-44 proposal alone marked TSA (−0.0007 against half of its own 0.001; half of the approved 0.003 is 0.0015), and seed 43's ASSD and HD95 differences stay above half of their margins (0.0094 against 0.007; 0.077 against 0.0585). The margins were measured on the 591 accepted scans and are applied to the 600 as well (see G-30).

### G-30 Phase 1 gate closed; Phase 2 starts with a plan for approval (user's answer, 5.11.2026)
Decision (the user chose the recommended option): the Phase 1 gate is closed; Phase 2 begins with its plan and GPU-hour estimates, which the user approves before any Phase 2 work or pod run (G-01). First task: CONV-04 (G-24).
Recorded with it (to be confirmed or corrected by the user with the plan): the decisions proposed during Phase 1 and listed in the gate report (D-27…D-40) are treated as accepted with the gate, as D-01…D-26 were at the Phase 0 gate; where a gate answer completed or closed one (G-20…G-28), the answer governs. The brief's rule for the 600-scan re-score (§9) now applies: Phase 2 gates compare on all 600 official Teeth3DS+ test scans (the 591 stay reported next to them for comparison with the published numbers), and the §9 thresholds are re-confirmed against the 600-scan baseline — a question of the Phase 2 plan (`docs/phase2/PLAN_uk.md`).

### G-31 T-03 counts an extra tooth as an error (user's answer, 5.11.2026); closes K-18
Decision (the user chose the recommended option): a scan counts for T-03 only when every ground-truth tooth carries its number **and no extra tooth is predicted** (the per-scan `all_correct` of the harness), not the lenient "every ground-truth tooth identified" behind the published 87 %. Baseline under this reading: teeth3ds_v1 0.812 on the 591 (480 scans) and 0.800 on all 600; main_v1 0.814 and 0.802. The overall target stays ≥ 90 %.
Measured with it (`per_scan.csv` of the second run): each of the 35 scans that the two readings tell apart (all ground-truth teeth identified, not all correct) has an extra predicted tooth. By ground-truth tooth count, 591 scans: ≥ 14 teeth 0.942 (338/359), 11–13 teeth, i.e. 1–3 missing, 0.631 (137/217), ≤ 10 teeth 0.333 (5/15); on the 600: 0.926, 0.623, 0.333. The strata in the T-03 row (14 teeth 99 %, 12–13 teeth 81 %, ≤ 11 teeth 64 %) do not reproduce under either reading (lenient, same groups: 0.964, 0.772, 0.641) and their source is not recorded, so the thresholds table now shows the measured values; the stratum target (≥ 80 % with 1–3 missing teeth, against 0.63 now) is re-confirmed with the others (G-30).

### D-41 After the gate answers — proposed
`compare` uses the approved T-20 margins by default (G-29), so every metric has a margin and "margin pending" appears only when `--margins` leaves one out; the tests that relied on the starting values pass them explicitly. The second run's closing note asked for seed 45, against G-27: on a new volume only the replicate's own proposal is present, and the per-replicate half-margin rule fired for TSA. The gate script now asks for a further seed only after the first replicate (seed 43); after a later one it points to `combine-margins` over the proposals of both archives.


## Phase 2 plan — the user's answers (5.11.2026)

The plan (`docs/phase2/PLAN_uk.md`, also the doc "dental-seg — план фази 2") was approved with the four answers below; Phase 2 work starts with CONV-04 and stage 0.

### G-32 Segmentation candidates: A and B; C after run 2-3 (user's answer, 5.11.2026)
Candidate A (two-stage: instances on the whole arch, then each tooth at full resolution) and candidate B (a point-transformer backbone in place of MeshSegNet) are built and trained, one training run each (K-25: the T-20 margins absorb the seed noise; a second seed only by the user's decision). Whether to build candidate C (multi-view 2D) is decided after pod run 2-3, with A's and B's numbers on Teeth3DS+ and on the clinic test. Estimate for the whole phase with A and B: ≈ 33–58 h of RTX A6000; the pilot run 2-2 replaces the training ranges with measured times before run 2-3 is approved.

### G-33 §9 thresholds on the 600 scans: the absolute targets are kept (user's answer, 5.11.2026)
Phase 2 gates compare on all 600 official Teeth3DS+ test scans (G-30), and the §9 targets stay as they are: T-01 mIoU ≥ 0.90, T-02 TIA ≥ 0.97, T-03 ≥ 90 % (≥ 80 % with 1–3 missing teeth), T-04 ASSD ≤ 0.15 mm and HD95 ≤ 1.0 mm, T-07 ≥ 0.975, and the others of `docs/thresholds.md`. On the 600 the baseline is further from them (mIoU 0.875, TIA 0.954, T-03 0.800, ASSD 0.209 mm, HD95 1.39 mm, score 0.962) — they are harder than on the 591, by the user's choice. The 591 stay reported next to the 600.

### G-34 Pod run 2-1 approved, ≈ 3.5 h (user's answer, 5.11.2026)
Contents: tests and Teeth3DS+ data; one run of teeth3ds_v1 on the 600 test scans with crown features for CONV-04 plus features from the ground truth of the official training part; renders and frame diagnostics of the CONV-05 lists with a re-import; K-26 — the seed-43 and seed-44 models on the 600, only if their checkpoints are still on the pod volumes (else ≈ 2 h). I ask for the start only once its script has passed a synthetic smoke run on CPU here.

### G-35 Human tasks start now, in parallel (user's answer, 5.11.2026)
The technician labels and the clinician reviews the 30 clinic test scans (estimate from the Phase 0 gate, Q17: 5–8 h of the technician, a few hours of the clinician); two annotators label `batch_00_calib` independently (T-23 noise floor). Both stay on the clinic Mac (G-06). They are needed for stage 6 (clinic test on the Mac CPU) and for the boundary thresholds at the Phase 2 gate.

## Phase 2 — stage 1 and pod run 2-1

### D-42 CONV-04 v1 design; tools for run 2-1 — proposed
The jaw check becomes a learned decision instead of v0's fixed width cost (`docs/phase2/conv04.md`): numbers-only
features of the crowns and the arch per scan (per tooth type 1–7: log mesiodistal width, buccolingual width, crown
height and BL/MD; arch ratios; the share of gingiva inside the arch; v0's cost ratio; the tooth count), an L2
logistic regression fitted on the ground truth of the accepted official training scans and cross-validated by
patient, and thresholds calibrated on the out-of-fold probabilities — every swapped training copy below the
"verified" threshold (T-13: 100 % flagged), no correctly named training scan below the "conflict" threshold, both
widened by 0.02 — never on the test scans. The stated jaw does not enter the features (the frame and the positional
classes do not use it, G-24), so a swapped copy is the same features with the other name, and one prediction per
scan serves both. Tools: `dentalseg jaw-features` (ground truth, the predictor's decimation), `jaw-fit`, `jaw-eval`; `bench` also counts tooth detection regardless of the number (T-06: a ground-truth tooth is found when a predicted tooth covers it with vertex IoU ≥ 0.5; F1 over all teeth in the summary), so run 2-1 gives T-06 its first baseline;
`bench` writes `jaw_features.csv` for its predictions; `frame-diagnostics` (CONV-05) writes the frame numbers and a
render in the estimated frame for each listed scan (the 99 frame failures of the Phase 1 gate are listed with their
reasons in `docs/phase2/conv05_scans.csv`). Pod run 2-1 (`scripts/runpod_phase2_run1.sh`, runbook
`docs/runpod_phase2_run1.md`) collects the features, fits and evaluates the check, renders the CONV-05 scans and
scores the seed-43/44 checkpoints on the 600 when they are on the volume (K-26); it reuses the Phase 1 gate's
data, import and fingerprint index when it runs on that volume. The plan's re-import of the CONV-05 scans moves
to the run after the frame fixes, since an import before them would change nothing. Once fitted, the model goes
into the package and `pipeline.jaw_check` uses it; the "unverified jaw" flag it needs (a new flag code, a schema
change) is proposed with the measured price in flagged correct scans, for the user's decision.

## Shared ID table

### G-36 One anchor date per patient in the shared ID table (user's answer, 8.11.2026; R-ANON-07) — accepted
The scan-to-CBCT interval (dental-ct R-FUS-10) needs the days of every module counted from the same day. Before,
the scan manifest counted from the patient's first scan and dental-ct from the first CBCT, and both moved their day
zero whenever an earlier study arrived — archives arrive out of order (scans from Google Drive and the NAS, Morita
discs, Sidexis), so every earlier find would have changed days already written. The user chose a fixed anchor:
one date per patient in the shared ID table for all modules, set once at the patient's first registration and
never changed; earlier studies get negative days, and the contract allows them; the schema with days gets a new
version so that the old days never mix with the new ones unnoticed, and old files are recounted in the clinic.
Interface change (CONV-08): `ids.csv` gains a 7th column `anchor_date`; the anchor is one row per patient,
`jaw = anchor` (`case` and `sha256` empty), appended before any file that counts from it by the first tool that
needs it — the earliest study date that tool knows of the patient (for a new patient, its first registered dated
study); an anchor row without a readable date or ID, two different anchors of one patient, or an anchor date on a
file row stop the run before anything is written; one run at a time holds the table (`ids.csv.lock` next to it).
`manifest.csv`: `days_from_first_scan` becomes
`days_from_anchor` (the header is the new version; the manifest is rewritten whole by the next run, so no row keeps a
day counted from the first scan). The same rules, as their own copies, in `dentalct.anchor` and `dentalceph.deid`
(contract: `docs/architecture.md` of the repository; test: `tests/test_anchor_contract.py`).

### G-37 The brief records the shared ID table and the monorepo (user's text, 8.11.2026) — accepted
The user gave the text for the brief (`docs/brief/dental-seg-prompt-v1.2.md`, the copy of the project doc
`claude/dental-seg-prompt.md`; the file name stays, the title says "ID table updated 8 Nov 2026"): section 2, clinic
pipeline — `ids.csv` is shared by `dental-seg`, `dental-ct` and `dental-ceph`, 7 columns with `anchor_date`, one
`jaw = anchor` row per patient, study timing leaves the clinic only as `days_from_anchor`, the contract lives in
`docs/architecture.md` of the repository (R-ANON-07, G-36); section 3, metadata — the scan's `days_from_anchor`
instead of the scan date (the date stays in `scans_private.csv`). The placeholder of the code archive is replaced:
the code is `packages/dental-seg` of the `dental_os` monorepo. No interface changes beyond G-36.

## Pod run 2-1 — results (run 5.11.2026, analysed 6.11.2026)

Report: `docs/phase2/run1_results_uk.md`. teeth3ds_v1 reproduced its Phase 1 numbers on the 600 (score 0.9623,
mIoU 0.8746, TIA 0.9538); K-26 did not run (no seed checkpoints on the new volume).

### D-43 Jaw check: the two-cue rule and an "unverified" flag — proposed, for the user's decision
CONV-04 v1 (D-42) separates the jaws on all 1165 training scans (out-of-fold accuracy 1.0, closest correct scan
s = 0.62), so its calibrated thresholds meet at 0.5 and leave no "unsure" band. On teeth3ds_v1's predictions for
the 600 test scans that cut misses 6 swapped names (T-13 asks for 100 %), on three hook-shaped arches with a failed
segmentation and three upper scans, all six already under a review flag. Proposed rule (`docs/phase2/conv04.md`):
unverified when the frame's two front checks disagree or when the classifier and v0's width fit name different
jaws; otherwise conflict below s = 0.5 and agree at or above it. On the 600: every swapped copy flagged (573
conflicts, 27 unverified), no false conflict, 27 correctly named scans unverified (4.5 %; 9 of them without another
review flag); ground truth, rule 2 only: 18 of 1165 training scans (out of fold) and 12 of 600 test scans
unverified, none missed. The rule was formulated after the six misses were seen, so Poseidon3D's 34 test models
(next pod run) and the clinic's 30 test scans (Mac CPU, stage 6) are its independent test. It needs a new flag code
`jaw_label_unverified` (severity `review`; schema draft 3). `pipeline.jaw_check` would load the model fitted on
all 1165 scans, packaged with the training list's sha256 and without scan names; v0 stays until then.

### D-44 Frame failures: four groups; the fix goes into the candidates — proposed
The 99 renders of run 2-1, reviewed one by one (`docs/phase2/conv05.md`, `conv05_groups.csv`), fall into four
groups. 32 scans have a hook-shaped arch (J, C or "?"; 31 lower): the network segments almost nothing in their
frame (6 test scans: mIoU 0.035, TIA 0), and the shape looks like a scanning distortion, which a clinician should
confirm. 54 have the whole-arch mirror axis 2–9 mm from the contact of the central incisors (13 test scans: TIA
0.828). 8 have teeth out of the arch line by crowding and a right frame. 5 lack a central incisor. Scored like the
other 577, the 23 test scans of the first three groups would lift TIA from 0.954 to 0.968 and every-number-correct
from 0.800 to 0.823 — the largest single lever for TIA, not enough alone for the targets. Direction:
- the midline through the contact of the detected central incisors;
- numbers by order along the arch from it (candidate A), not by the sign of x;
- the anterior of a hook-shaped arch from the middle of the arch curve, and `orientation_uncertain` beyond a
  calibrated bend;
- rotation augmentation about z;
- the four groups as edge-case slices.
The baseline keeps its frame as the reference.

### D-45 T-06 strata are scan types; the first baseline — proposed
The brief's "full arch" and "partial" in T-06 refer to the scan: "partial arch" there means a scan of part of the
arch (partial crops, the synthetic generator's partial arches, ToothInstanceNet's partial-arch scans). Every
Teeth3DS+ scan is a full-arch scan, so its target is ≥ 0.99. Baseline, teeth3ds_v1 on the 600: F1 0.9804
(precision 0.9792, recall 0.9816; 147 teeth missed, 167 extra; 491 scans without a detection error), reported also
by ground-truth tooth count (≥ 14: 0.9862, 11–13: 0.9716, ≤ 10: 0.9408). Partial-arch scans are measured once the
edge-case suite has crops (or the clinic has partial scans). Extra predicted teeth are also the main cause of T-03
failures: 78 of the 102 wrong-number scans among the 577 with a good frame carry one.

## The user's answers on the run 2-1 results (6.11.2026)

### G-38 Jaw check v1 with the two-cue rule and a new flag code (user's answer, 6.11.2026)
Decision (the user chose the recommended option): D-43 is adopted. `pipeline.jaw_check` runs CONV-04 v1 with the
packaged model and the two-cue rule. A conflict gives `jaw_label_conflict`; an unverified name gives the new code
`jaw_label_unverified`. Both have severity review, and numbers are never changed. The schema becomes
`2.0.0-draft.3`; this flag code is its only change.
Implementation:
- **Model.** The packaged model `src/dentalseg/data/jawcheck_v1.json` was refitted here from the pod's
  `features_train_gt.csv`. Its weights equal the pod fit exactly. It carries its dataset manifest (Teeth3DS+,
  Udini's permission as the user stated it, letter to be filed before any release), the table's sha256 and the
  rule. It carries no scan names: `jaw-fit` keeps the hardest training scans out of the file and requires
  `--licence-note`.
- **One more condition.** Fewer teeth than in any training scan (8) also leaves the name unverified, because the
  classifier would extrapolate. On the 600 test predictions this adds one scan: a hook-shaped arch with 4 teeth
  found, already under review. Result: 572 agree, 28 unverified (4.7 %; 19 already under review, so 9 new reviews,
  1.5 %), 0 conflicts; all 600 swapped names flagged (572 conflicts, 28 unverified). On the ground truth: 588 / 12 /
  0, and 600 of 600 flagged.
- **A check that cannot run** leaves the name unverified (never a silent pass, never a crash).
- **bench** keeps v0's columns for comparison and adds v1's decision (`jaw_v1`, `jaw_v1_s`, summary
  `jaw_check_v1`). Its features table now carries the frame's front checks, so `jaw-eval` applies the whole rule.
- **A `--jaw` that contradicts the scan id** stays a refusal: two statements of the jaw disagree before any
  geometry is seen.
- **Independent confirmation** is still due: Poseidon3D 34 on the next pod run, the clinic's 30 test scans on the
  Mac (stage 6). Until then the rule's numbers come from data that was seen while it was formulated.

### G-39 Hook-shaped arches: the clinician looks later (user's answer, 6.11.2026)
The user will look at the 32 hook-shaped arches later (scanning distortion or real shape). Until then they stay a
slice of the edge-case suite: no decision on training with them, and the official 600 keep all six test scans.

K-26: the user asked how to check whether the volumes of 4.11 and 5.11 still hold `model_seed43.pt` and
`model_seed44.pt`. The RunPod steps were sent in the chat; the answer is pending.

## Phase 2 stage 0, the D-44 fixes and candidates A and B (user's go-ahead 8.11.2026)

The user asked for stage 0, the D-44 frame fixes and candidates A and B ("роби", 8.11.2026). Everything below runs on
CPU here; the pilots of A and B need pod run 2-2, which waits for its own approval (D-54).

### D-46 The candidates' training split merges copies before splitting (K-24)
`dentalseg candidate-split` builds the split from the accepted official training scans and the official test scans
(`src/dentalseg/candsplit.py`):
1. Every training scan whose content equals an official test scan leaves training (13 scans). The candidates never
   train on a test mesh; teeth3ds_v1 did (K-24).
2. Of a same-content group inside training, the first name in sorted order stays (14 extra copies dropped).
3. Validation is carved by patient (5 % of patients, seed 42; D-34), patients of copies unified.
4. The split is checked: names, patients (training/validation) and content disjoint; training and test may share a
   patient because the official split is per scan (D-34).

Frozen in `docs/phase2/splits/` from run 2-1's fingerprint index: train 1078, val 60 (38 patients), test 600,
27 dropped. The index lacks the 9 test scans the import excluded, so the pod run rebuilds the split with every
fingerprint and stops before training if it differs (`--expect`) — unless those 9 alone explain the
difference (D-55).

### D-47 Frozen slices of the official test set
`docs/phase2/slices/` (`dentalseg slices`, `src/dentalseg/slices.py`): lists with a manifest of counts and hashes,
refused when edited by hand. Built from the import report, the fingerprint index and `conv05_groups.csv`:

| slice | scans |
|---|---|
| `test_600` | 600 |
| `test_591` | 591 |
| `test_clean` | 218 |
| `teeth_14plus` | 365 |
| `teeth_11_13` | 220 |
| `teeth_10_or_fewer` | 15 |
| `third_molars` / `no_third_molars` | 33 / 567 |
| `upper` / `lower` | 300 / 300 |
| `frame_hook_shaped_arch` | 6 |
| `frame_midline_through_central` | 13 |
| `frame_teeth_out_of_arch_line` | 3 |
| `frame_central_incisor_missing` | 1 |
| `frame_failures` / `frame_ok` | 23 / 577 |

`compare --slices` compares every metric per slice. A slice under 20 scans is indicative only. `slice-report`
summarises one run per slice.

### D-48 Edge-case suite
`src/dentalseg/edgesuite.py`, `dentalseg edge-suite`.
- **Source of truth.** The catalogue is `docs/phase0/tools/reqdata.py`; `build_docs.py` writes the package copy
  `src/dentalseg/data/edge_cases.json`, and a test keeps the two equal.
- **Running a case.** Every case goes through `pipeline.predict_scan`. Its outcome is one of:
  - `pass`;
  - `fail_flagged` — a review or refuse flag;
  - `fail_silent` — no flag; crashes count here.
- **Scoring a row.** At least `n_min` cases, at most `k_silent` silent failures and `k_any` failures in all. With fewer
  cases the row is "unscored", never passed.
- **Correct numbering.** Judged with the benchmark's own definitions: every number correct (T-03 as read in G-31)
  and detection (T-06).
- **Generated cases:**
  - EC-24 (T-13): cm, inch, m and µm copies; the mirror image (equivariance against the base run); the other jaw's
    name.
  - EC-25: ×4 subdivision and decimation under 50 k faces.
  - EC-18: three partial crops.
  - EC-23: holes, a double surface, a flipped patch, floating debris, a non-manifold fin.
  - EC-20: the impression, every normal inverted.
- **Real cases** from the frozen slices: EC-01 (11–13 and ≤ 10 teeth), EC-02 (third molars), EC-07 (teeth out of the
  arch line), EC-31 (hook-shaped arches and midline through a central incisor).
- **Unscored for now.** EC-07 has only 3 test scans and EC-31 19, so both stay unscored until more cases exist.
- **Impressions.** No code identifies an impression yet, so an impression can at best be flagged.

### D-49 Mesh defects are logged, safe repairs only, the index contract kept (IN-11, IN-08)
`src/dentalseg/repair.py`, called in `predict_scan` before the model.
- **Repaired.** Winding is made consistent per component (`faces_reoriented`).
- **Left out, as `prepare_mesh` always left them out, but now logged:**
  - degenerate and duplicate faces (`*_skipped`);
  - floating pieces under the clean-mesh limit, recorded in `mesh.components.dropped`.

  Their vertices, and vertices on no face, get label 255 instead of the nearest tooth's label.
- **Counted, not changed:** holes, non-manifold edges and possible double surfaces. Double surfaces are faces whose
  barycentres lie within 0.05 mm of another face's without a shared vertex; this is a detection limit, not a
  clinical value.
- **Vertex map.** No vertex is removed or reordered, so `mesh.vertex_map` is null with the reason `not_applicable`.
- **Holes are not filled**, because filling would invent geometry.

### D-50 Automated privacy scan (NFR-07)
`dentalseg privacy-scan PATH… [--deny FILE]` (`dentalseg.privacy.privacy_scan`).
- **Scanned:** dates and times, and the private identifiers of a deny list.
- **Where:**
  - file names;
  - text files;
  - image metadata (PNG text chunks, EXIF);
  - zip archives, opened recursively;
  - model files (metadata through `torch.load(weights_only=True)`).
- **Severity:**
  - an identifier from the deny list is always an error;
  - a date is an error in outputs, previews and model files, and a warning in logs and reports (pod logs carry
    clock times by design).
- **Output.** Excerpts are masked, never echoing the private value.
- **Where it runs.** The deny list exists only on the clinic Mac (from `ids.csv`). Pod scripts scan their own results
  without it.
- **First findings, on our own artefacts.** The packaged jaw model's licence note carried two dates (the
  permission's and run 2-1's), and so did the run 2-2 pilots' note and the Teeth3DS+ import summary. Licence notes
  now carry no date; the permission's date stays in `docs/licenses.md`. `models/*.pt` are clean. A test keeps the
  packaged data and the run 2-2 note clean.

### D-51 The D-44 fixes as code; the baseline unchanged by default
- **Second pass.** Optional (`bench` / `predict --midline-pass`, `pipeline.MIDLINE`, off by default). The frame is
  re-centred on the dental midline found in the first pass, and the scan is predicted again. `prepare_mesh` and
  `Predictor.predict` take `x_shift_mm` for this.

  Two estimators (`src/dentalseg/archshape.py`):
  - `incisor_contact`: trusts the network's sides;
  - `central_area_median`: the side-free central-incisor region split at its area median, used only when the region
    is about two crowns wide.

  The limits are provisional and are calibrated in run 2-2 before the pass can become a default:
  - the shift that triggers the pass (1 mm);
  - the pair width (1.5–2.6 typical central widths).
- **Hook measure.** The angle between the two arch ends, with teeth ordered by the longest path of their minimum
  spanning tree. It is reported only (`report.arch_shape`, bench columns) until calibrated. Once calibrated, it
  raises `orientation_uncertain`.
- **Rotation augmentation.** About the occlusal axis (`augment.rotate_z_deg`, 0 by default, so the baseline recipe
  and its random streams are unchanged).
- **Numbering by arch order.** It needs a side-free tooth-type classifier, so it moves to numbering v2 (stage 4).
  Candidate A keeps stage 1's numbers.

### D-52 Candidate B: a point transformer written from the papers
`src/alignerseg/models/point_transformer.py`.
- **Network.** Vector self-attention with a subtraction relation and a learned relative-position encoding (Zhao et
  al., ICCV 2021), grouped vector attention (Wu et al., NeurIPS 2022), and a U-Net of transition-down and
  transition-up stages. No code of either implementation is copied.
- **Input.** Points are face barycentres; the input is MeshSegNet's 15 face features.
- **Hierarchy.** Built in the data loader with a k-d tree and voxel-grid sub-sampling (plain PyTorch, no custom
  kernels).
- **Model families.** A registry (`alignerseg.models.model_io`) gives every family its sample, collate and forward
  functions, so training, inference, `bench` and the pipeline treat B like MeshSegNet. MeshSegNet's path is
  unchanged.
- **Recipe** (`configs/candidate_b_pt.yaml`):
  - channels 32–512, k 16, stride 4, five levels;
  - mirror 0.5, z-rotation ±15°;
  - AdamW, lr 1e-3, weight decay 0.01, bf16.

### D-53 Candidate A: stage 1 as it is, a crop refiner as stage 2
`src/dentalseg/cand_a.py`.
- **Stage 1.** teeth3ds_v1, unchanged.
- **Crops.** For every stage-1 tooth, the full-resolution faces inside a ball around it (the tooth's 98th-percentile
  radius plus 2.5 mm) are cut out and decimated to at most 8 000 faces.
- **Refiner.** Decides "this tooth / not this tooth" per face from the 15 features plus stage 1's prior (this tooth /
  another / gingiva). Per vertex, the tooth with the highest probability above one half wins; otherwise a vertex
  stage 1 called a tooth becomes gingiva, and other codes (base, 255) stay.
  Numbers stay stage 1's.
- **Training crops.** Cut around ground-truth teeth of the candidate split, with a simulated prior: the true region
  grown or shrunk by up to three face rings, seeded per scan (`dentalseg cand-a-crops`).
- **Crop labels.** Each face carries `target + 2 × prior`, so the standard training loop and file format serve the
  refiner. Mirroring is refused for crops.
- **Running it.** `bench` and `predict` run A with `--refiner`. The document's model name and licence note combine
  both models.
- **Recipe:** `configs/candidate_a_refiner.yaml`.

### D-54 Pod run 2-2 (pilots) — approved in full (G-40)
`scripts/runpod_phase2_run2.sh`, `docs/runpod_phase2_run2.md`.
1. Environment, tests, data and import, reused when on the volume.
2. The candidate split rebuilt with every fingerprint; it must equal the frozen one.
3. Crops for A.
4. One-hour pilots of A, B and the baseline recipe on the same split. Each records epoch time, peak memory and the
   validation curve.
5. An early look on 72 test scans (the 23 frame failures and every 12th of the 577 with a good frame, 49):
   teeth3ds_v1, A and B, compared per slice. This is not a verdict.
6. The D-44 second pass of teeth3ds_v1 on all 600, for calibration and its effect.
7. The archive, with the privacy scan.

Estimate on an RTX A6000: about 5 h; about 3.3 h without the baseline-recipe pilot and the D-44 pass
(`BASELINE_PILOT=0 D44=0`). The synthetic smoke run on CPU is recorded in `docs/phase2/test_run.txt`.

### G-40 Pod run 2-2 approved in full (user's answer, 8.11.2026)
Decision (the user chose the recommended option): run 2-2 as proposed in D-54, all steps, about 5 h on an RTX A6000:
the three one-hour pilots (A, B, the baseline recipe), the early look on 72 test scans and the D-44 pass on the 600.
Code: prepared as commit 2045f18 outside the monorepo; it runs from the monorepo's `main` (pod archive built from
`packages/dental-seg`, G-41). No clinic data (G-06). The results come back as
`results_phase2_run2.zip`; the pilots' checkpoints stay on the volume for run 2-3.

### G-41 K-26: the old volumes are gone; pods start from scratch (user's answer, 8.11.2026)
The user's answer: the volumes of 4.11 and 5.11 do not exist, because the user's pods are erased when they stop. So
the seed-43 and seed-44 checkpoints cannot be scored on the 600. K-26 stays open as a caveat: each Phase 2 verdict
on the 600 is also shown on the 591 (where the T-20 margins were measured) and per scan for the 9 added scans; two
new trainings of the baseline recipe (about 6 h each) are proposed only if a gate verdict depends on those scans
or lands within a margin.
Consequences for every pod run:
- **Data.** Each run downloads and imports Teeth3DS+ itself (≈ 40 min).
- **Models.** Anything worth keeping is downloaded before the pod stops.
- **Run 2-2.** It runs on a new pod: ≈ 5.5 h instead of ≈ 5 h (≈ 3.8 h without steps 9 and 11); the user approved
  the new estimate (8.11.2026).
  - Step 12 also writes `models_phase2_run2.zip` with the three pilots' exported models (≈ 25 MB). It is kept on the
    Mac, in case the pilots must be scored again without a new training.
  - Step 1 now stops at once if `models/teeth3ds_v1.pt` is missing: weights are not in git, so they travel inside
    the pod archive.
  - A failed run is not stopped at once, because only the same pod can resume it.

**Note, 18.12.2026.** The seed-43 replicate had been downloaded after all: `phase1-gate-run.zip` on the owner's Mac
holds `model_seed43.pt` and the two training checkpoints (found when the owner asked for every weight file;
registered in the repository's `models/registry.yaml`). Seed 44's weights were not found. K-26 says what this changes.

### G-42 The packaged jaw model and its fixture stay in git (user's answer, 8.11.2026)
Bringing this chat's work into the monorepo met the repository's rule that datasets and weights stay outside git and
test fixtures are synthetic. Two files break it: the packaged jaw model `src/dentalseg/data/jawcheck_v1.json` (4 KB;
coefficients of the logistic regression fitted on ground-truth features of the 1165 Teeth3DS+ training scans, G-38),
which `pipeline.jaw_check` loads for every scan, and the fixture `tests/data/jawcheck/t3d_test_gt_rows.csv` (9 KB;
crown features of Teeth3DS+ test scans under row names, no scan names), which pins the packaged model's behaviour on
real rows. Decision (the user chose the recommended option): both stay in git as an explicit, recorded exception, so
the jaw check always runs and is always tested. Recorded in the repository's `docs/architecture.md`; the model is in
`models/registry.yaml`. Any other model or dataset-derived file still stays outside git.

### D-55 Run 2-2 stopped at step 5: the leakage check reads excluded scans from the zips; a split difference the missing fingerprints explain proceeds
**What happened.** The first attempt of run 2-2 (commit f903aa8) ran steps 1–4 and stopped at step 5, before any
training:
- **Steps 1–4 passed:** tests 405 passed; Teeth3DS+ 8.9 GB downloaded, md5 checked; import accepted 1756 of 1900
  scans; preprocessing 1756, 0 errors.
- **Step 5 stopped, by design (it fails closed):** `check-leakage` over the 1165 training scans and all 600 test scans
  found no fingerprint for the 9 test scans that the import excluded, because it fingerprints only the import folder.
  Run 2-1 had checked the import's 591.
- **Why the smoke runs missed it:** their synthetic data excludes no test scan.

**Fix.**
- `check-leakage --zips` fingerprints scans missing from the folders from the dataset zips, as `candidate-split`
  already did. Step 5 passes the zips.
- The same 9 were also missing when the candidate split was frozen (D-46). Once they are fingerprinted, the rebuilt
  split differs from the frozen one if one of the 9 has the content of a training scan, and D-46 stopped the run then.
  Now `candidate-split` exits 4 when the frozen report lists scans without a fingerprint and they alone explain the
  difference:
  - the same test list;
  - every frozen drop kept;
  - every new drop shares its content with one of those scans;
  - no leakage.
- After exit 4 the rebuilt split replaces the frozen one for the run, `split/REPLACES_FROZEN` marks it, and the
  difference is reviewed after the run (the frozen split is then updated). Any other difference still stops the run
  (exit 3).
- Steps 6–9 use the split that step 5 built (`$RUN/split/split.json`): the frozen one, or its explained replacement.

**Checked.**
- On the pod's real fingerprints (the 1756 accepted scans, from the failed run's archive) `candidate-split` rebuilds
  exactly the frozen split.
- Tests cover both paths: the zips in `check-leakage`, and exits 0, 3 and 4 of `candidate-split`.
- Not checkable here: whether one of the 9 has a training copy, because their meshes exist only in the zips on the pod.
- The smoke run now covers this path: `alignerseg synth --mislabel-test 1` writes one test scan with labels
  mirrored left to right, which the import rejects. On it the old step 5 fails exactly as on the pod
  ("no fingerprint for 1 scans", exit 2), and the fixed one passes (all 32 scans checked).

## Pod run 2-2 — results (run 8–9.11.2026, analysed 9.11.2026)

Report: `docs/phase2/run2_results_uk.md`. The second attempt (code b73518b, same pod) took 4 h 40 min from start to
archive; 408 tests passed on the pod. No clinic data (G-06).
- **Split.** With every fingerprint (1765 of 1765) the rebuilt candidate split equals the frozen one. So none of the
  9 test scans the import excluded has a copy under another ID (D-55's open check), and D-55's replacement path was
  not needed.
- **Crops for A:** 15 185 from 1138 scans, 0 failed.
- **Privacy scan:** 0 errors, 22 warnings — 17 step times in the log and 5 false dates inside sha256 digests of
  `leakage/index.csv`. The scan now ignores digit runs inside hex runs of 16 or more characters (the validator is
  unchanged); the rescan gives 0 errors and 17 warnings.

Pilots, 60 min each on the candidate split (1078 train, 60 val; A on their 14 382 / 803 crops), bf16:

| | A: crop refiner | B: point transformer | baseline recipe (MeshSegNet) |
| --- | --- | --- | --- |
| epoch | 313 s | 59 s | 281 s |
| epochs in 60 min | 11 | 61 | 12 |
| peak GPU memory | 3.4 GB | 1.9 GB | 1.9 GB |
| val mIoU, last / best | 0.984 / 0.984 (two classes, crops) | 0.906 / 0.909 | 0.827 / 0.829 |
| val mIoU at epoch 12 | — | 0.849 | 0.827 |

Early look, not a verdict: 72 test scans (the 23 frame failures and 49 with a good frame), all three models through
the pipeline with the same code. Differences from teeth3ds_v1, 95 % CI by patient bootstrap:
- **B:**
  - better on ASSD by 0.165 mm (CI 0.043…0.318) and HD95 by 1.54 mm (CI 0.48…2.90);
  - mIoU +0.009 and every number correct +0.069, both CIs include 0;
  - not worse (T-21) is not shown for mIoU, TIA, all GT identified, exp(−TLA) and TIR on 72 scans.

  By slice:
  - **frame failures (23):** every number correct on 10 vs 5; ASSD better by 0.49 mm;
  - **good frame (49):** mIoU −0.003 (CI −0.018…+0.009), TIA −0.010 (CI −0.025…+0.003), ASSD better by 0.014 mm (CI
    0.006…0.022);
  - **clean (22):** TIA −0.019 (CI −0.048…+0.004).
- **A:** mIoU −0.0055 (CI −0.0065…−0.0045; worse on 64 of 72), ASSD worse by 0.026 mm, TSA by 0.003; numbers
  unchanged by design.

### D-56 Candidate A: no full training — proposed, for the user's decision
**Why.**
- **Ceiling.** A's path converts labels vertex → crop face → vertex. A perfect refiner (ground truth through the same
  conversion) reaches mIoU 0.990, not 1.000, on synthetic scans. That holds with or without decimation, and with
  interpolation instead of the nearest face. So A starts below the labels it refines and must correct more than the
  conversion loses.
- **Training prior.** Its refiner learned from a simulated stage-1 prior (ground truth grown or shrunk by up to three
  face rings, K-32).
- **Result.** On teeth3ds_v1's real errors it corrected less than the conversion lost.
- **B.** Candidate B improves the boundaries by itself.

**Proposal.**
- No full training of A in run 2-3, by the plan's rule: a pilot clearly worse than the baseline does not get its full
  training. This saves the plan's 4–10 h.
- The code stays: tests and `bench --refiner`.
- An A v2 comes only if B's boundaries fall short of T-04. It would predict labels per full-resolution vertex and
  train on stage 1's real outputs.

### D-57 Pod run 2-3: candidate B only, about 8.5 h — proposed, for the user's decision (G-01)
`scripts/runpod_phase2_run3.sh`, written and smoke-tested on synthetic data after the decision, on a new pod:
1. **Setup (≈ 0.9 h, measured in run 2-2).**
   - Environment, tests, Teeth3DS+ and its import.
   - The candidate split rebuilt with every fingerprint and checked against the frozen one.
2. **B's full training (4 h).** `candidate_b_pt.yaml` on the candidate split with a 4 h budget, ≈ 240 epochs at 59 s;
   the learning-rate schedule fits the budget.
3. **B on the 600 (≈ 1 h).** Through the pipeline, with the slice report.
4. **teeth3ds_v1 on the 600 (≈ 0.9 h).** Through the pipeline, with the same code on the same pod and the second pass
   off.
   - The existing runs cannot serve as the reference. Run 2-1 used one pose and older code; run 2-2 had the second
     pass on.
   - This run also measures the difference between pods (K-27).
5. **`compare` B against teeth3ds_v1** on 600 / 591 / clean and the frozen slices, with the T-20 margins; the 9
   added scans are shown per scan (K-26).
6. **Edge-case suite on both models (≈ 1.2 h).** The generated rows EC-24, EC-25, EC-18 (partial scans), EC-23 and
   EC-20, plus EC-07.
   - The real-slice rows EC-01, EC-02 and EC-31 are measured per slice on the 600; their per-row verdicts stay for the
     gate run (2-6).
7. **Poseidon3D (≈ 0.5 h, estimate).** CC BY 4.0, 1 GB from Zenodo: the jaw rule's independent test (D-43). main_v1
   runs through the pipeline on its 34 test models: it is the pipeline's model for models with a base and has not
   seen them, and the gate scored v0 the same way (K-22). This proposal first named teeth3ds_v1; corrected while
   writing the script (G-44).
8. **Wrap-up.** Renders of DG27PDD4_upper and 0IU0UV8E_upper (left over from CONV-05); the privacy scan;
   `results_phase2_run3.zip` and `models_phase2_run3.zip` (B's model).

Total ≈ 8.5 h on an RTX A6000; the plan's estimate for A and B was 13–27 h.

**Options.**
- B for 6 h (≈ 360 epochs, teeth3ds_v1's training time): ≈ 10.5 h.
- Without steps 6–7: ≈ 6.8 h. Those two tasks then wait for another pod, and each pod spends ≈ 0.9 h on setup.

The runbook will say when to stop a failed pod: when the fix will take longer than redoing the finished steps on a
new pod. Run 2-2's pod idled ≈ 10 h between its two attempts.

### D-58 The D-44 second pass stays off; the hook is to be measured on the scan's geometry
Run 2-2 measured the pass (`central_area_median`, 1 mm) with teeth3ds_v1 on the 600. "Before" is run 2-1.
- **Where it ran.** On 92 scans: the shift's magnitude has a median of 1.8 mm, a 90th percentile of ≈ 4 mm and a
  maximum of 9.0 mm. The pass did re-centre them: the central-incisor region's median ends ≤ 0.7 mm from x = 0 on 91
  of 92 (median 0.01 mm).
- **Numbering.** It changed on 6 of the 92 scans: 2 better, 4 worse.
  - On the 600: TIA 0.9538 → 0.9537, every number correct 480 → 479.
  - On the 13 midline scans (11 re-centred): TIA 0.828 → 0.827, every number correct 4 → 4.
- **What it means.** The midline group's numbering errors do not come from the frame's x offset: training already
  shifts scans by up to ±2 mm and rotates them by up to ±15°. Arch shape is the likelier cause. That is for numbering
  v2 (stage 4) and candidate B: in the early look B got every number right on 4 more of these 13 scans (indicative).
- **Hook measure.** On predictions it is missing for 3 of the 6 hook-shaped test scans and above 80° for only 1 (the
  good-frame maximum is 72.8°), so it cannot flag hooks.

**Decision.** The second pass stays off, as D-51 left it, so no default changes; the code stays for experiments. The
hook is to be measured on the scan's geometry (stage 2) before `orientation_uncertain` can use it.

**Mode note.** Run 2-1 scored the 600 in the baseline mode with one pose; run 2-2 used the pipeline. That difference
changed one scan without the pass: EKITH3BB_lower, a hook whose two front checks disagree. The pipeline tried its
flipped front and kept it, and mIoU went 0.029 → 0.155. Two more scans had two candidate poses and kept their own.
The other 507 scans without the pass did not change.

## The user's answers on the run 2-2 results (9.11.2026)

### G-43 Candidate A: no full training (user's answer, 9.11.2026)
Decision (the user chose the recommended option): D-56 adopted. A gets no full training in run 2-3 and its code
stays. An A v2 comes only if B's boundaries fall short of T-04.

### G-44 Pod run 2-3 approved: B for 4 h, with the edge-case suite and Poseidon3D, about 8.5 h (user's answer, 9.11.2026)
Decision (the user chose the recommended options): D-57 as proposed.
- B trains with a 4 h budget (≈ 240 epochs).
- The edge-case suite on both models and the Poseidon3D test of the jaw rule are included.
- About 8.5 h on an RTX A6000 is approved (G-01).

Script `scripts/runpod_phase2_run3.sh`, runbook `docs/runpod_phase2_run3.md`. Settled while writing the script:
- **Poseidon3D.** The jaw rule's test runs main_v1 on Poseidon3D's 34 test models, as the gate did for v0 (K-22).
  D-57 first named teeth3ds_v1 and is corrected.
- **B's leakage assertion.** B's bench asserts that its training split and the 600 share no name and no content
  (K-24); only the per-scan patient overlap of the official split is allowed (D-34). Checked here on run 2-2's
  fingerprints: 0 cross-subset duplicates.
- **teeth3ds_v1's bench** keeps the official split's allowances (D-34, G-25), as in run 2-1.
- **Frozen slices.** They are rebuilt from the run's import and compared with `docs/phase2/slices`: a report, never a
  stop.
- **Extras.** A failure in the edge-case suite, Poseidon3D or the renders is recorded and the run goes on; the
  training, the two benches and the comparison stop the run as before.
- **Edge-case documents.** The per-case documents stay on the pod, out of the results archive (they label every
  vertex).

## Pod run 2-3 — results (run 9–10.11.2026, analysed 10.11.2026)

Report: `docs/phase2/run3_results_uk.md`.
- **Run.** Code d395538, code sha256 527fb3c82a2b6320, on run 2-2's pod. The Teeth3DS+ download, import and
  training data were reused. 6 h 45 min.
- **Checks.** 409 tests passed. The candidate split equals the frozen one; the frozen slices rebuilt from the import
  are 16 of 16 identical.
- **B's training.** 241 epochs (60 s each), best val mIoU 0.9294 at epoch 181.

B against teeth3ds_v1 on the 600, both through the pipeline with the same code on the same pod:

| Metric | teeth3ds_v1 | B | Δ (95 % CI) | not worse / better |
| --- | --- | --- | --- | --- |
| mIoU | 0.8748 | 0.8843 | +0.0095 (+0.0034…+0.0156) | yes / yes |
| TIA | 0.9540 | 0.9517 | −0.0023 (−0.0087…+0.0045) | **no** / no |
| every number correct (T-03) | 0.8000 | 0.8267 | +0.0267 (+0.0016…+0.0529) | yes / yes |
| ASSD mm | 0.1996 | 0.1637 | 0.036 better (−0.003…+0.068) | yes / no |
| HD95 mm | 1.352 | 1.019 | 0.333 better (+0.165…+0.520) | yes / yes |
| TIR | 0.9612 | 0.9580 | −0.0032 (−0.0092…+0.0027) | **no** / no |

More measures:
- **Overall:** TSA and exp(−TLA) better; score 0.9626 → 0.9676; detection F1 0.9810 → 0.9844.
- **Silent errors** (not every number correct and no review flag): 43 → 35, with 17 in common.
- **Full arches (≥ 14 teeth, 365):** mIoU 0.903 → 0.918, every number correct 92.6 → 94.8 %.
- **Arches with 11–13 teeth (220):** TIA 0.927 → 0.918.
- **Patient-clean scans (218):** TIA −0.011, significant.

Other results:
- **Jaw check v1 on B's predictions:** 1 false conflict and 1 missed swap (the same frame-failure scan, K-35).
- **Poseidon3D (main_v1, 34 test models):** agree 31, unverified 3, conflict 0, 34 of 34 swaps flagged (K-22).
- **Edge-case suite:** both runs stopped in EC-18 (D-60). Rows completed before the stop:
  - EC-24: teeth3ds_v1 1 silent mirror failure of 120 cases, B 4 — both fail (k = 0);
  - EC-25: teeth3ds_v1 passes (0 silent, 2 flagged), B fails (3 silent).
- **Privacy scan:** 9 errors, all false — digits after the decimal point in the edge-case documents (D-60).

### D-59 teeth3ds_v1 stays the pipeline's network; B is the second route for stage 4
**What run 2-3 showed.** B misses the replacement rule (Phase 2 plan, §7 and §9): not worse fails on TIA and TIR.
Its numbering is also less stable in EC-24 and EC-25 (K-34). Its segmentation is better: mIoU, every number correct,
HD95, TSA, exp(−TLA), detection and silent errors.

**Decision.**
- teeth3ds_v1 stays the default.
- B stays a research network and the second route.
- Numbering v2 (stage 4) is built and compared on the outputs of both networks. The replacement is decided again on
  the 600 with the same rule (run 2-4 or the gate).
- Before any switch, the jaw rule is checked on the new network's predictions (K-35).

### D-60 Fixes after run 2-3: edge-suite crash, false dates in floats, edge documents kept out of the archive
- **Edge-case crash.** The edge-case suite read the scorer's `extra` field (codes such as "32 33 34 35") as one
  integer. It stopped on two or more extra teeth and wrote a single code as a count ("extra teeth 27"). The
  verdicts were not affected: they come from `all_correct`. `tooth_check` now returns the count and the codes; there
  is a test.
- **False dates in floats.** The privacy scan read the digits after the decimal point of a number
  (-84.2038041735719) as a date. It now skips spans made only of digits that follow the point of a number. A date
  after a word, an underscore or with separators is still found; there is a test. The validator's R12 is unchanged.
- **Edge documents in the archive.** The run 2-3 script now moves the per-case documents out of the results whether
  the suite finished or not, and the archive skips `edge_*/docs`.
- **Re-run.** The full edge-case suite on both networks (≈ 1.2 h) goes into the next pod run.

### D-61 Candidate C: not now — proposed, for the user's decision (G-32)
**Why.**
- **Boundaries.** B brought them close to T-04: 0.164 / 1.02 mm on the 600, 0.152 / 0.94 mm on the 591.
- **The gap is numbering.** It lies mostly in arches with missing teeth, and C does not target it.
- **Cost.** C costs ≈ 18–39 pod hours.
- **Its case.** The brief's argument for C is generalization to clinic scans, which only the clinic test (stage 6)
  can show; that test waits for the doctor's review of the 30 scans (K-08).

**Proposal.** Revisit C after stage 6.

### D-62 Stage 4 starts on CPU: numbering v2 on both networks' outputs
Numbering v2 targets three things:
- the shift errors where teeth are missing;
- stability under mirroring and density changes (EC-24, EC-25);
- arbitration of the two routes (candidate D of the plan, OUT-49, T-14). The two networks' silent errors overlap on
  only 17 of 43 / 35 scans, so their disagreement is a review signal.

Run 2-4 will be proposed with measured hours once the code passes its tests and the synthetic smoke run. It adds the
full edge-case suite on both networks.

### G-45 Candidate C: not now, revisited after the clinic test (user's answer, 10.11.2026)
Decision (the user chose the recommended option): D-61 adopted. No work and no pod hours go to candidate C now. It
is revisited after the clinic test (stage 6), whose 30 scans wait for the doctor's review (K-08). This answers the
question G-32 left for after run 2-3.

## Stage 4 on CPU — numbering v2 (10.11.2026)

### D-63 Numbering v2: terms fitted on ground truth, evaluated offline from records; pod run 2-4 — proposed, for the user's decision (G-01)
**Built (CPU, synthetic tests).** Design in `docs/phase2/stage4_numbering_v2_uk.md`.
- `alignerseg.numbering.FittedTerms` keeps v1's search along the arch and fits its terms on ground truth:
  - **shape:** per jaw and tooth type, a robust Gaussian of log mesiodistal width, log buccolingual width and log
    crown height after the patient's scale; a region's shape costs at most 12 nats;
  - **missing teeth:** per type, the probability of being missing between present teeth (its log odds is the cost);
    per side, the distribution of the last tooth (the ends);
  - **partial scans:** the ends cost nothing (offline only: the pipeline knows "partial" only after numbering).
- `dentalseg.numbering2` evaluates offline, from records exported on the pod:
  - **records:** `bench` / `edge-suite --export-numbering`, `numbering-gt`;
  - **rescoring:** exact after any relabelling of whole teeth. Exception: a merge with a region under 8 mm², where
    TIR is approximate;
  - **fit and tuning:** `numbering-fit`; `numbering-tune` keeps the default unless it gains 2 scans without losing
    TIA;
  - **modes:** network / v1 / v2 / v2_flag, with two routes' disagreement as a review flag (candidate D), and the
    edge rows judged as the suite judges them;
  - **checks** that the records reproduce the pipeline.
- **Pipeline plumbing, off by default:** `InferConfig.numbering_model`, `--numbering-model`, `--renumber`, and
  `--tta-mirror` (mirror test-time augmentation) on the dentalseg commands.
- **Privacy:** the privacy scan reads `.jsonl` strictly.
- **First look.** A coarse model from run 2-1's jaw table, checked on the 600 test scans' ground truth.
  - Shape alone gives the right type for 78.5 % (upper) and 77.7 % (lower) of side-averaged teeth.
  - It rarely confuses distant types; it often confuses neighbours (4 / 5, 6 / 7, lower 1 / 2, upper 2 / 3).

**Proposal: pod run 2-4, ≈ 3.5–4.5 h on an RTX A6000.** No training. Script `scripts/runpod_phase2_run4.sh`, runbook
`docs/runpod_phase2_run4.md`.
- **Both networks through the pipeline,** each with its leakage assertion and records:
  - on the 600;
  - on validation scans each did not train on: B — the candidate split's 60; teeth3ds_v1 — its own 58;
  - with and without mirror augmentation; the four variants run in parallel.
- **Ground truth:** the regions of the 1165 training scans.
- **Edge-case suite:** in full on both networks; mirror and density rows on the augmented ones.
- **Then:** comparisons and the offline evaluation.

`TTA=0` drops the augmented variants and saves only ≈ 15–30 min, since the variants run in parallel. One network
on the 600 took 51–53 min in run 2-3; how four processes share one GPU is not measured yet, hence the upper bound.

**After run 2-4.** A numbering variant replaces the current one by the rule for networks (plan §7, §9):
- not worse than any T-20 margin on the 600;
- better on its target slices (11–13 and ≤ 10 teeth);
- shown alongside: the edge rows EC-24, EC-25, EC-01, EC-18 and silent errors.

Adoption needs a pod run of the pipeline with v2 (benchmark and edge suite) and, for another network, the jaw rule
on its predictions (K-35). Three choices stay the user's:
- v2's review margin;
- the mode;
- whether the model file (derived from Teeth3DS+ ground truth) may live in git (as G-42).

### G-46 Pod run 2-4 approved, with the mirror augmentation (user's answer, 10.11.2026)
Decision (the user chose the recommended option): D-63's pod run 2-4 runs as proposed, about 3.5–4.5 h on an RTX
A6000, no training:
- both networks, with and without mirror test-time augmentation, on their validation scans and the 600, with
  numbering records;
- the ground-truth records;
- the full edge-case suite.

Approved with its hours (G-01). The other options were `TTA=0` (only about 15–30 min shorter, the augmented variant
not measured) and not now.

## Pod run 2-4 — results (run 11–12.11.2026, analysed 12.11.2026)

Report: `docs/phase2/run4_results_uk.md`.
- **Run.** Code 77e770d (code sha256 7cadc41747807b82, both models' sha256 as in the registry) on an NVIDIA A40
  (the A6000s were taken; 96 CPUs); 3 h 21 min against the estimate of 3.5–4.5 h; no training. All 11 steps and
  every extra step finished. The first attempt (archive @ 2e14eaf) stopped before step 1 on a script bug that only
  shows with 8 or more CPUs (fixed in 77e770d, see CHANGELOG).
- **Checks.** 462 tests passed on the pod; leakage NONE; the candidate split equals the frozen one; the frozen slices
  rebuilt from the import are 16 of 16 identical; privacy scan 0 errors (11 warnings: the step clock times in
  `run.log`, as in earlier runs).
- **Reproduction (K-27).** Against run 2-3 on an A6000: B identical on 600 of 600 scans to 1e-6; teeth3ds_v1 on
  593 of 600 (the rest ≤ 4.4e-5). Every number correct did not change on any scan.

The four variants on the 600, all through the pipeline on the same pod ("mirror": test-time mirror augmentation;
silent: not every number correct and no review flag):

| Variant | mIoU | TIA | every number correct | TIR | ASSD mm | HD95 mm | detection F1 | score | review | silent |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| teeth3ds_v1 (the pipeline now) | 0.8748 | 0.9540 | 0.8000 | 0.9612 | 0.200 | 1.35 | 0.9810 | 0.9626 | 88 | 43 |
| teeth3ds_v1 + mirror | 0.8790 | 0.9562 | 0.8217 | 0.9624 | 0.185 | 1.28 | 0.9840 | 0.9661 | 98 | 32 |
| B | 0.8843 | 0.9517 | 0.8267 | 0.9580 | 0.164 | 1.02 | 0.9844 | 0.9676 | 86 | 35 |
| B + mirror | 0.8892 | 0.9549 | 0.8450 | 0.9608 | 0.169 | 1.07 | 0.9871 | 0.9677 | 108 | 22 |

Comparisons with the replacement rule (not worse than any T-20 margin, better on the target):
- **teeth3ds_v1 + mirror against teeth3ds_v1:** not worse on all nine metrics; better on mIoU, all GT identified,
  every number correct, ASSD, HD95, TSA and exp(−TLA). Median time per scan +6 % (3.63 → 3.85 s on the pod's GPU).
- **B against teeth3ds_v1:** not worse fails on TIA and TIR (as in run 2-3).
- **B + mirror against B:** fails on ASSD and HD95.
- **B + mirror against teeth3ds_v1:** fails on ASSD only (CI lower bound −0.0145, margin 0.014).
- **B + mirror against teeth3ds_v1 + mirror** (computed here from the same `per_scan.csv`): fails on TIR and ASSD.

Other results:
- **Jaw rule on each variant's predictions (K-35):**
  - teeth3ds_v1: agree 572, unverified 28, 0 false conflicts, 600 of 600 swaps flagged;
  - with mirror: 575 / 25 / 0, 600 of 600;
  - B: 574 / 25 / 1, 599 of 600;
  - B + mirror: 572 / 26 / 2, 598 of 600.
- **Edge-case suite, first full run on both networks** (pass / flagged / silent):

  | Row | teeth3ds_v1 | B |
  | --- | --- | --- |
  | EC-01 (235) | 142 / 18 / 75 fail | 150 / 27 / 58 fail |
  | EC-02 (33) | 22 / 8 / 3 fail | 26 / 4 / 3 fail |
  | EC-18 (30) | 2 / 22 / 6 fail | 5 / 19 / 6 fail |
  | EC-20 (100) | 0 / 100 / 0 fail | 0 / 100 / 0 fail |
  | EC-23 (100) | 100 / 0 / 0 **pass** | 89 / 3 / 8 fail |
  | EC-24 (120) | 119 / 0 / 1 fail (the mirror) | 116 / 0 / 4 fail |
  | EC-25 (20) | 18 / 2 / 0 **pass** | 16 / 1 / 3 fail |

  EC-07 and EC-31: too few cases (3 and 19 of 20), unscored. With the mirror augmentation only the mirror and density
  rows ran: teeth3ds_v1 20 / 0 / 0 on both; B 17 / 0 / 3 (mirror) and 17 / 3 / 0 (density). EC-01 derived from the
  benchmark records: teeth3ds_v1 + mirror 148 / 22 / 65 against 142 / 17 / 76.
- **Numbering v2.**
  - **Replay:** the records reproduce the pipeline on every scan of all four variants (scores, review, v1's
    proposals); the edge rows in network mode equal the suite's own outcomes.
  - **Model:** fitted on the ground truth of 1048 training scans (the 117 validation scans held out). Alone, on the
    ground-truth regions of 589 test arches, it numbers 97.3 % (upper) and 99.0 % (lower) exactly.
  - **Tuning:** on the validation scans v2 renumbered nothing at any grid point (B + mirror: 1 scan), so v1's values
    stayed.
  - **On the 600:** every number correct 80.0 → 79.5 % (teeth3ds_v1), 82.7 → 83.2 % (B), 82.2 → 81.7 % (with mirror),
    84.5 → 84.2 % (B + mirror). Weights chosen on the 600 themselves (diagnostic only) reach +0 and +5 scans.
  - **Where the errors are:** about three quarters of the wrong scans are segmentation errors. The best
    relabelling of whole predicted teeth would fix only 25 of 120 (teeth3ds_v1), 31 of 104 (B), 27 of 107 and 33 of
    93 (with mirror). v2 fixes 0, 3, 0 and 1 of them: mostly shifts by one tooth in arches with a missing tooth.
  - **Edge rows** (teeth3ds_v1): EC-01 silent 75 → 74, EC-18 6 → 4, EC-24 and EC-25 unchanged.
- **Two routes (candidate D)**, the second network's disagreement as a review flag (review / silent / false alarms):

  | Pipeline | Second opinion | review | silent | false alarms |
  | --- | --- | --- | --- | --- |
  | teeth3ds_v1 | — | 88 | 43 | 11 |
  | teeth3ds_v1 | B | 121 | 25 | 26 |
  | teeth3ds_v1 + mirror | — | 98 | 32 | 23 |
  | teeth3ds_v1 + mirror | B | 126 | 18 | 37 |
  | teeth3ds_v1 + mirror | B + mirror | 120 | 20 | 33 |

- **Small fragments** (a finding from the records). 35 of teeth3ds_v1's 120 wrong scans are wrong only through extra
  regions (36 regions; median 1.2 % of the scan's tooth vertices; 21 lie mostly on gingiva). A predicted tooth with
  fewer vertices than t × the scan's median predicted tooth becomes gingiva (exact from the records):
  - t = 0.1: teeth3ds_v1 +12 / −0 scans with every number correct; with mirror +11 / −1; B +0; B + mirror +1 / −0;
  - validation: no case at t = 0.1;
  - t = 0.1 rests on the training ground truth: a real tooth below 0.1 of its scan's median tooth area occurs in 2
    of 1165 training scans. The test rows were seen next to the validation rows, so the test gain is indicative only.
- **Fixed here:** the offline edge check (`numbering2.edge_checks`) matched cases by name only. One real scan can be
  a case of several rows (EC-01, EC-07, EC-31), so it reported 9 false differences. It now matches row, kind and
  name; there is a test.

### D-64 Numbering v2 is not adopted; its offline tools stay — proposed, for the user's decision
**Why.** v2 changes 14–25 scans per variant and breaks about as many as it fixes. Tuning on validation found nothing
to change, and even weights chosen on the 600 gain at most 5 scans. The model itself is sound (97–99 % exact on
ground-truth arches). The errors it was built for are mostly segmentation errors, and the numbering-only ones are
shifts where the shape evidence loses to the missing-tooth frequencies and the network's confidence.

**Proposal.**
- The pipeline stays as it is: `numbering_model` None, v1 proposes and flags only.
- `numbering2` and the `numbering-*` commands stay as diagnostics: records, replay checks, exact rescoring, the model
  check on ground truth. They are how the next post-processing variants are measured.
- K-34 is reframed: the shifts in arches with missing teeth are mostly segmentation and genuinely ambiguous cases;
  numbering weights do not fix them.

### D-65 Mirror test-time augmentation for teeth3ds_v1 — proposed, for the user's decision
**Why.** On the 600 it passes the replacement rule against the pipeline as it is: not worse on all nine metrics,
better on seven (every number correct 80.0 → 82.2 %, silent errors 43 → 32, ASSD 0.200 → 0.185 mm). The jaw rule
holds on its predictions (0 false conflicts, 600 of 600 swaps flagged), and EC-24's mirror row goes from 1 silent
failure to 0. Cost: +6 % time per scan on the pod's GPU; 98 reviews instead of 88.

**Proposal.**
- Mirror augmentation on by default for teeth3ds_v1 (open intraoral scans); `main_v1` unchanged until it is measured
  on Poseidon3D.
- Not run with the augmentation yet: EC-18, EC-23, EC-20 and the real-scan rows (EC-02, EC-07, EC-31). They run in
  the next pod run; until then they are "not run". If a row gets worse there, the default is revisited.
- Time on the clinic Mac's CPU is not measured; it is measured with the clinic test (stage 6).
- Options for the user: adopt now (recommended) / adopt after the confirming pod run / not now.

### D-66 Two routes (candidate D) as an option, measured on the clinic test — proposed, for the user's decision
**Why.** The second network's disagreement removes about 40 % of the silent errors: 43 → 25 with B beside
teeth3ds_v1, 32 → 18 beside teeth3ds_v1 + mirror. Cost: 28–33 more reviews on the 600 (16 → 21 % of scans with the
mirror) and a second network pass per scan. As the second opinion, B's own errors (EC-23, its numbering) can only
add reviews, not silent errors: a scan stays silent only when both networks agree on a wrong answer. The jaw rule
keeps running on the pipeline network's predictions.

**Proposal.**
- An option, off by default: the second route's disagreement becomes a review flag.
- It needs a new flag code in the documents' schema (to be named with the decision) and a change of B's role in the
  registry from research weights to a second route of the product. B is trained on Teeth3DS+ only, so its permission
  state is that of teeth3ds_v1 (Udini, the user's statement; the letter is not filed yet, D-17).
- Measured on the clinic test (stage 6): reviews added and silent errors removed on the clinic's scans, on the Mac's
  CPU.

### D-67 Stage 4 goes on: small fragments, partial scans, then boundaries — proposed, for the user's decision
**Next on CPU, measured from the run 2-4 records first:**
- the small-fragment rule (t = 0.1, off by default) in the pipeline, with its exact rescoring from the records; the
  variant that merges a fragment into the tooth it touches needs the geometry, so it is measured on the next pod;
- the partial-scan mode (EC-18): a "partial" cue before numbering, so that the arch ends are free only where the
  scan is partial.

**Then the boundaries** (gum line along the curvature groove, interproximal contacts by a min-cut on curvature) on
full-resolution outputs. Code and synthetic tests on CPU; measured on the next pod run, together with the merge
variant, the remaining edge rows with the mirror augmentation (D-65) and Poseidon3D. That run is proposed with
hours once its code passes the tests and the synthetic smoke run (G-01).

## The user's answers on the run 2-4 results (12.11.2026)

### G-47 Numbering v2 is not adopted; its offline tools stay (user's answer, 12.11.2026)
Decision (the user chose the recommended option): D-64 adopted. The pipeline keeps v1's numbering check (flag only,
`numbering_model` None). `numbering2` and the `numbering-*` commands stay as diagnostics and as the way the next
post-processing variants are measured. The other options were a flag-only v2 (on the 600: silent errors 43 → 46) and
removing the v2 code.

### G-48 Mirror test-time augmentation on for teeth3ds_v1 now; the remaining edge rows on the next pod (user's answer, 12.11.2026)
Decision (the user chose the recommended option): D-65 adopted.
- **Pipeline:** `dentalseg predict` runs mirror augmentation by default (`--tta-mirror auto`) for the model file it
  was measured with — teeth3ds_v1, recognised by its sha256 (`pipeline.MIRROR_TTA_ADOPTED`). Any other or retrained
  model, main_v1 included, runs without it unless asked (`--tta-mirror on`); it gets the default only after its own
  measurement. The resolved setting enters the documents' `config_sha256`.
- **Measuring commands:** `bench` and `edge-suite` keep `off` as their default, so that the scripts of earlier runs
  measure what they measured; a run that measures the pipeline as adopted passes `--tta-mirror auto`. The summary of
  `bench` records the setting per model (`inference.tta_mirror`, `inference.tta_mirror_base`).
- **Not run yet with the augmentation:** EC-18, EC-23, EC-20 and the real-scan rows (EC-02, EC-07, EC-31). They go
  into the next pod run; until then they are "not run". If a row gets worse there, the default is revisited.
- The other options were a confirming pod run first (≈ 2–2.5 h) and not now.

### G-49 Two routes as an option, measured on the clinic test (user's answer, 12.11.2026)
Decision (the user chose the recommended option): D-66 adopted. The second route (B's disagreement as a review flag)
becomes an option, off by default, built before the clinic test (stage 6) and measured there. It brings a new flag
code in the documents' schema and B's new role in the registry (a second route of the product, not only research
weights); both are recorded when they are made. The other options were on by default now and not at all.

### G-50 Stage 4 goes on: small fragments and partial scans, then boundaries (user's answer, 12.11.2026)
Decision (the user chose the recommended option): D-67 adopted. Next on CPU, measured from the run 2-4 records: the
small-fragment rule (off by default) and a "partial" cue before numbering (EC-18); then the boundaries (gum line,
interproximal contacts) with code and synthetic tests here; then a pod run proposed with hours (G-01). The other
options were the boundaries first and moving on to stage 5.

## Stage 4 on CPU — small fragments and partial scans (12.11.2026; G-50)

Note: `docs/phase2/stage4_fragments_uk.md`.

### D-68 The small-fragment rule: built, off by default; through the pipeline on the next pod — proposed, for the user's decision
**Built.**
- `alignerseg.postprocess.drop_small_teeth`, called in `Predictor.predict` right after full resolution, when
  `InferConfig.min_tooth_fraction` > 0. A predicted tooth with fewer full-resolution vertices than that fraction of
  the scan's median predicted tooth becomes gingiva; nothing changes with fewer than three predicted teeth.
- The decimated labels and probabilities follow, and the report lists each drop as an automatic fix; no review flag.
- CLI: `--min-tooth-fraction` (default 0 = off) on `predict`, `bench` and `edge-suite`; recorded in the documents'
  config and the bench summary.
- Offline: `numbering2.small_teeth_map` (the same rule on the records' vertex counts) and `numbering-eval --fragments T`
  (mode `network+frag`). Exact for mIoU, TIA and every number correct; TIR approximate; boundaries, TSA and TLA
  copied; the review keeps the recorded flags.

**Measured from the run 2-4 records (t = 0.1).**
- teeth3ds_v1 on the 600: every number correct 80.0 → 82.0 % (+12 / −0, CI +1.0…+3.2 points); mIoU better; TIA and
  all GT identified unchanged; TIR −0.0003 (approximate).
- With mirror augmentation (the pipeline now, G-48): every number correct 82.2 → 83.8 % (+11 / −1, CI +0.7…+2.9
  points); mIoU better; TIA −0.0001; TIR −0.0005 (CI lower bound −0.0011, margin 0.006).
- Arches with 11–13 teeth: +5.0 points (CI +2.3…+8.0) and +4.1 points (+1.4…+7.1) — K-34's target slice.
- B: +0 scans; B with mirror: +1. Validation (58 / 60 scans): no change in every number correct (B with mirror +1).
- t = 0.1 rests on the training ground truth (a real tooth under 0.1 of its scan's median tooth area in 2 of 1165
  training scans), but the test rows were seen while choosing it: the test gain is indicative.

**Proposal.** Keep it off now; run the pipeline with `--min-tooth-fraction 0.1` on the next pod, where TIR, the
boundaries, TSA and TLA are exact, together with the merge variant; turn it on by default if it passes the replacement
rule there. Options for the user: as proposed (recommended) / on by default now / not at all.

### D-69 A partial-scan cue from the mesh, before numbering (EC-18) — proposed
**What the EC-18 records show** (teeth3ds_v1, 30 crops of test scans):
- ANT: 0 / 9 / 1 (pass / flagged / silent); DIS: 2 / 5 / 3; QUA: 0 / 8 / 2.
- The present cue ("not U-shaped") fires on 9 ANT, 4 QUA and 4 DIS crops.
- All six silent crops carry other review codes in the product (few teeth, low tooth confidence, split label, arch
  order, jaw unverified, arch size), so a clinician would see them. EC-18 still counts them silent, because it
  requires `partial_scan` or `numbering_uncertain`, and these say what to check.
- The records hold only tooth centres and areas. A DIS crop then looks like a full arch without second molars; only
  the mesh tells them apart.

**Proposal.**
- Two cues from the mesh, before numbering:
  - how much of a tooth label lies on the open boundary of the mesh — a crop cuts through teeth, while a real scan's
    boundary runs along the gingiva;
  - teeth on one side of the midline only (QUA).
- Thresholds are calibrated on training scans, full and cropped as EC-18 crops them, and checked on EC-18 and on
  the 600 full test scans (false "partial"). No threshold is set by hand.
- Code and synthetic tests here; calibration and the check need the meshes, so they run on the next pod.

### G-51 The small-fragment rule goes through the pipeline on the next pod first (user's answer, 12.11.2026)
Decision (the user chose the recommended option): D-68 adopted. The rule stays off by default. The next pod run runs
the pipeline with `--min-tooth-fraction 0.1` (all metrics exact, with the variant that merges a fragment into the
tooth it touches); it is turned on by default if it passes the replacement rule there. The other options were on by
default now and not at all.

### D-69 in code: the partial-scan cues are measured and recorded; no thresholds yet (12.11.2026)
- `dentalseg.partial.partial_cues(V, F, labels, Vc)`:
  - `cut` per tooth: open boundary between two vertices of the tooth (mm) over the square root of its area;
    `cut_max` is the largest; a full scan's teeth have none;
  - `side_fdi`: teeth per side by their codes; `side_geom`: per side by their centroid in the canonical frame;
  - `boundary_mm` and `boundary_tooth_mm`.
- **Where they are recorded:**
  - with every pipeline prediction (`classify_scene(..., cues=...)`);
  - in the numbering records of `bench` and `edge-suite`, as `partial_cues` together with `u_shape`.
- **Effect on the pipeline:** none yet. The cues mark a scan partial only with thresholds
  (`partial.PARTIAL_CUE_THRESHOLDS`, None). So `partial_scan` is still "not U-shaped".
- **Calibration data: `dentalseg partial-cues`.** Training scans with their ground truth, whole and cropped as EC-18
  crops the test scans (`edgesuite.gen_crop`). The frame and the U-shape cue are estimated on each mesh. It writes
  `partial_cues.csv` and a summary of how often each candidate level fires on full scans and on each kind of crop.
- **Next, on the pod:** the calibration on the training scans, and the records of the 600 and of EC-18 with their
  cues. Then, here: the trade-off between false "partial" on full scans and caught crops. The thresholds are the
  user's choice from that table.
- **Not "before numbering".** With numbering v2 off (G-47), nothing in numbering consumes the cue. It is computed
  after the network, where the scene is.

### D-70 Pod run 2-5: boundaries, small fragments, partial-scan cues — proposed, for the user's approval (G-01)
**Code for it (12.11.2026):**
- The merge variant of the small-fragment rule (`--min-tooth-merge`): a fragment joins the tooth it touches most
  along its border, gingiva when it touches none.
- The full-resolution boundary refinement on the command line (`--refine-full`, `--refine-lam`, `--band-mm`). It was
  in the code since Phase 1 but off, "until it is A/B-tested on real scans".
- All of these enter the documents' config and the bench summary.
- `scripts/runpod_phase2_run5.sh`, runbook `docs/runpod_phase2_run5.md`.

**The run** (teeth3ds_v1 as the pipeline runs it now, with mirror augmentation; no training, no clinic data):
- **Validation scans (58):** the pipeline, the fragment rule (drop, merge) and four boundary settings (weight 0.3 / 1.0
  × band 0.5 / 1.0 mm). The setting for the 600 is fixed in advance: the lowest mean ASSD on the validation scans,
  ties by HD95.
- **The 600:** the pipeline, drop, merge and the chosen boundary setting, each compared with the pipeline by the
  replacement rule.
- **Beside it:**
  - the edge-case suite in full with the augmentation (the rows G-48 left "not run");
  - the partial-scan calibration data (D-69) from the training scans;
  - the cues in every record;
  - the offline checks;
  - main_v1 on Poseidon3D without and with the augmentation, with the jaw rule on both.
- **Estimate ≈ 3–4 h** (≈ 2.5–3.5 h with `POSEIDON=0`), from run 2-4's measured steps. Not measured yet: the
  refinement's time on real scans and the Poseidon3D step on its own.

### G-52 Pod run 2-5 approved in full (user's answer, 12.11.2026)
Decision (the user chose the recommended option): D-70 approved with Poseidon3D, about 3–4 h of GPU (G-01). The
code archive is built from the commit that records this approval, with models/teeth3ds_v1.pt and models/main_v1.pt
(sha256 as in the registry). The other options were the run without Poseidon3D (about 2.5–3.5 h) and not now.

## The independent audit of 8.11.2026 (main @ eaad433): fixes in the user's order (from 12.11.2026)
The audit report and the user's task are outside the repository. Each finding is closed by its acceptance criterion,
with the command and its output; the order is the user's: P0-01, P1-01, P1-04, P1-03, P1-02, P1-06, P1-07 with the
determinism and EC-02 tests, P2-02, P2-03, P2-01, then the human part of Phase 2 (G-35). The user decides Л-1…Л-5.

### D-71 Synthetic scan names in code, tests and documents; the guard reads file contents (audit P0-01)
- **Found:** real card numbers with scan times in the anonymiser's docstring, its tests and `docs/data-protocol.md`
  (the audit), and beyond the audit's pattern a patient's surname with a scan time, two patients' initials with scan
  times and the surname in a code comment (`test_real_export_quirks`, `anonymize.py`). The same card numbers stood in
  dental-ct's tests, docstring, tool pages and data protocol and in the repository's anchor test.
- **Now:** synthetic names of the same shape — a word prefix (`demo_…`, `Ivanenko_…`, initials `А.Б.`) and scan times
  in the years 2090–2099, which no real export carries; placeholders (`<card>_<YYYYMMDDhhmmss>`) in documents; dental-ct
  and the repository's tests use the card numbers `0001` and `0002`.
- **The guard** (`scripts/guard_private_files.py`, pre-commit) now reads every staged text file and refuses:
  - a card number with a scan time (the audit's pattern `[0-9]{3,}_[0-9]{14}`), in any form;
  - a name or initials with a scan time (`<name>_<YYYYMMDDhhmmss>`) and a card number with a date
    (`<card>/<YYYY-MM-DD>`), unless the year is 2090–2099; web links are left out of these two.

  It names the file, the kind and the lines, never the text. Repository tests plant raw names (assembled at run time)
  and check every tracked file.
- **Not caught:** a surname or a card number alone, a date alone, other layouts. The project notes outside git are
  checked with the same pattern by hand.
- **Git history** still holds the earlier names (from 5e73442 on). Rewriting it is the user's decision (Л-5); until then
  only HEAD is clean (K-36).

### G-53 Git history rewritten without patient identifiers (user's answer Л-5, 13.11.2026)
Decision (the user chose "rewrite now"): `main` was rewritten with git filter-repo. In every past version of every
text file the real card numbers, the scan times with them, the surname and the two patients' initials became
synthetic values (binary files untouched); the tree of the last commit did not change. 99 of 109 commits got new
hashes, from the dental-seg import on; the push used a lease on the old tip, so no commit pushed by another session
was lost. Checks: the audit pattern matches in no commit (every commit grepped, `git log -p` too); no card number,
surname or initials in any blob. The map of old to new hashes is `docs/history-rewrite-map.txt` at the repository
root; root `CLAUDE.md` rule 10 says how a clone made before recovers. Hashes written before in these documents are
old ones. Not covered: copies made before — pod archives and chat zips hold the old test file (K-36); GitHub may serve
old commits by their hash until its own clean-up (only GitHub support can force it). The other options were HEAD only.

### G-54 Pod run 2-5 held until P1-01, P1-04 and P1-03 are closed (user's answer, 13.11.2026)
Decision (the user chose the recommended option): the run approved by G-52 has not started and waits, as the audit's
order says. The archive built for it (code before P0-01) is withdrawn; a new one is built after P1-04 (hashing and
registration of archives and weights, also in this run's script) and P1-03. The plan of the run stays as approved.
The other options were to run it as it is, or that it had already started.

### G-55 Children's scans: an input for the dentition stage or age, and a flag (user's answer Л-1, 13.11.2026)
Decision (the user chose the recommended option) for audit P1-02: the technician or doctor states the dentition stage
(or age); for a mixed or primary dentition the document carries `primary_permanent_ambiguous` and gives no automatic
numbers there. No threshold is invented for it. The other options were a heuristic from crown widths (needs sourced
thresholds) or nothing for now.

### G-56 tidy_last_molars stays on, with a review flag when it changes the tooth count (user's answer Л-4, 13.11.2026)
Decision (the user chose the recommended option) for audit P2-07: the behaviour and the measured numbers stay; every
change of the tooth count by `tidy_last_molars` raises a review flag; an EC-02 test comes with it (audit step 7).
The other option was to turn it off until the EC-02 test, which would change teeth3ds_v1's numbers.

### D-72 Pod outputs are sealed on the pod: sha256 of every archive, a registry entry for every model (audit P1-04)
- **Why:** the Phase 1 seed replicates were lost with their pod (K-26) and no downloaded archive could be checked
  afterwards; the brief (§11) asks for archives downloaded and checksummed before any pod volume is released.
- **Now:**
  - `dentalseg register-models <run folder> --run <name>` (`dentalseg.podseal`) writes `registry_<run>.yaml` — one
    `models/registry.yaml` entry per model file: sha256, size, and the licence note and training summary from the
    model's own metadata; the role is left for the registration, nothing is invented — and `SHA256SUMS_models.txt`.
    It runs before the results archive is packed, so the archive carries both to the chat even when the models
    archive stays on the Mac. A model without a licence note is a finding (exit 2), not a silent entry.
  - Every pod script from run 2-5 on ends with the archives' sha256 in `SHA256SUMS_<run>.txt` and asks for
    `shasum -a 256 -c SHA256SUMS_<run>.txt` on the Mac before the pod is stopped. A training run also packs its
    models into `models_<run>.zip` with `SHA256SUMS_models.txt` inside (as runs 2-2 and 2-3 already packed them).
  - The repository's `models/registry.yaml` has an `archives:` section with the archives sent so far.
- **Checked:** step 12 of the run 2-5 script in a smoke run: `results_phase2_run5.zip: OK` with `shasum -a 256 -c`;
  the archive holds `registry_phase2_run5.yaml` ("no model files in this run") and `SHA256SUMS_models.txt`.

### D-73 The jaw rule's results on the 600 are in-sample; T-13 rests on lists the rule has not seen (audit P1-03)
- **Found:** `docs/phase2/conv04.md` said the thresholds come "never from the test scans" — true for the classifier
  and its thresholds (out-of-fold probabilities of the 1165 training scans) — while the two-cue rule itself was
  formulated after six misses on the 600 official test scans were seen (D-43 said so; the summaries did not).
- **Now:** every jaw result on the 600 (run 2-1 to 2-5) is marked in-sample for the rule: conv04.md, thresholds.md
  (T-13), STATUS, K-35. T-13's jaw criterion is judged on lists the rule has not seen: Poseidon3D (run 2-3,
  `main_v1`: 31 agree, 3 unverified, 0 false conflicts, 34 of 34 swaps flagged) and the clinic's test scans (stage 6,
  not run yet). Synthetic arches are no test of it (K-37).
- **Already in place (audit acceptance):** `src/dentalseg/data/jawcheck_v1.json` holds the rule (`two-cue-v1`), the
  thresholds (t_conflict 0.5, t_verified 0.5, safety 0.02, with the out-of-fold margins) and the training list's
  sha256 (1165 scans: 597 upper, 568 lower; 5 folds by patient). No model change.

### G-57 Children's scans: a refusal document for a declared mixed or primary dentition; the stage only (user's answers, 13.11.2026)
Decision (the user chose the recommended option in both questions) for G-55: a scan declared mixed or primary
dentition gets a refusal document - no teeth and no numbers - rather than numbers under a review flag; the input is
the dentition stage only, not the age (taking an age would need a rule from age to stage, and none is given).

### D-74 The declared dentition stage: a refusal document, per run or per scan (audit P1-02; G-55, G-57)
- **Found (audit P1-02):** on a child's scan the networks number a primary tooth as the permanent one of its
  position (55 as 15), with high confidence and no flag: Teeth3DS+ has no primary codes and labels primary molars as
  premolar positions (PED-07), the flag `primary_permanent_ambiguous` was in the schema but nothing raised it, and no
  input said that the patient was a child.
- **Now:**
  - `alignerseg.dentition`: the stages `permanent`, `mixed`, `primary`; a list of rows `name,dentition` (the
    anonymised scan name, with or without its extension; comma or semicolon; Excel's BOM); its errors give the row,
    never the name.
  - `dentalseg predict --dentition STAGE` (every scan of the run) or `--dentition-list CSV` (per scan; the list wins
    for the scans it names): a scan declared mixed or primary gets a refusal document - flag
    `primary_permanent_ambiguous`, severity `refuse`; deferred with the reason `primary_or_supernumerary`, as the
    labeller's tag «відкласти» already defers primary teeth; no teeth; every vertex 255 (99 in v1) - and a row in
    `refusals.csv`. The network does not run on it. On a numbered scan the stage enters the document's config
    (`not_declared` when there is none). A run in which no scan has a declared stage prints a note; a list with an
    error stops the run before the model loads (exit 2).
  - `alignerseg prelabel --dentition | --dentition-list`: such a scan gets no pre-labels, only a summary row whose
    `error` reads "refused: declared ... dentition" (summary.csv keeps its columns); `--retry-errors` looks at it
    again after the list changes. `alignerseg select --dentition-list` leaves declared scans out also when the model
    pre-labelled them before the list existed; refused rows are always left out.
  - The technician's instruction: `docs/data-protocol.md` §4 and §6, `docs/labeling-guidelines.md`.
- **The acceptance, adapted:** the audit asked for "a synthetic arch with primary widths -> flag". Under G-55 nothing
  reads widths (a width cue needs thresholds from a source; none is invented), so the flag follows the declaration:
  the tests declare a synthetic arch mixed or primary and pin that an undeclared one is numbered as before
  (`tests/dentalseg/test_ds_dentition.py`, `tests/test_dentition.py`, `tests/test_selection.py`).
- **Not closed (K-38):** a child's scan that nobody declared is still numbered as a permanent dentition. In labelling
  the guidelines' «відкласти» catches it; in `dentalseg predict` nothing does. An automatic cue (arch size, tooth
  count, crown widths at positions 4-5) needs thresholds from a source and the user's decision.
- **Interfaces:** optional arguments only; `predict_scan(..., dentition=None)`, `prelabel(..., dentition=None,
  dentition_list=None)` and `select_scans(..., dentition=None)` behave as before when they are not given.

### D-75 Units: the size gives mm, µm and m only; cm and inch only when stated (audit P1-06; G-20)
- **Found (audit P1-06):** G-20 says refusal with an explanation and no heuristics, and T-13 "a unit is taken only
  from the size (mm/µm/m), the user or the file … never a wrong scale"; `detect_units` still took inches from the
  size (arches below 50.8 mm) and so read an object under 20 mm stored in cm as inches - a 15 mm die in cm became a
  38 mm "arch" (×25.4 instead of ×10), flagged `rescaled_units` with a reason that said "as inch". K-13 recorded
  that residual.
- **Now:** the size is read only as mm, µm or m (a factor of 1000 apart, so two arch-sized readings cannot collide);
  cm and inch are never taken from the size. A scan whose mm reading is crown-sized or no dental size is refused
  (`unusual_arch_size`), and the reason gives the size read as cm and as inch side by side, without choosing; the
  user states the unit the file was written in (`--units cm|inch`, flag `units_declared`, G-20). G-20, T-13 and the
  code now say the same; K-13 and IN-06 are updated.
- **Not changed:** µm and m from the size, as T-13 has said since the Phase 1 gate. Taking only mm from the size
  (the audit's other option) would refuse µm and m files too; it is the user's call if wanted.
- **Checked:** `detect_units` on a synthetic arch scaled to 15 mm and stored in cm: before `inch` (×25.4), now
  refused ("read as cm it is 15.0 mm, as inch 38.1 mm: declare the unit…"); a 40 mm arch in inches: before `inch`,
  now refused until stated; 50 mm arches in m and µm: taken as before. Tests: the 15 mm case, arches in inches at 25,
  40 and 50 mm, and the size sweep (10-140 mm, five units, full and half arches: never a wrong unit at any size).

### D-76 One table from 2.0 codes down to v1, checked code by code (audit P1-07)
- **Found (audit P1-07):** OUT-06 was `done` with "unit test", yet no test covered the v1 mapping of the artifact
  (103): the audit's breakage B12 (`_V1_DOWN[103] = 0` in `dentalseg/document.py`, which would send artifacts into
  training as gingiva) left the suite green, and the table was written twice - in `dentalseg.document` and in
  `docs/phase0/tools/build_schema.py` - with no test between them.
- **Now:** `dentalseg.v1map` holds the one table (pure Python, so the build tool imports it without the package's
  dependencies). `dentalseg.document` takes `v1_code` and the vectorised `v1_codes` from it; `build_schema.py`
  writes the `v1_code` column of `schemas/label_codes.csv` from it. `tests/dentalseg/test_ds_v1map.py`:
  - every code of the CSV (it covers all 92 codes of 2.0) maps to its `v1_code`, scalar and vectorised;
  - the rule written out once more, so that a change of the table has to change the test too;
  - every code's `v1_training_role` against what training does with it (`alignerseg.fdi.fdi_to_class`): an
    `IGNORE` role never trains - the artifact included -, a `class 0` role trains as gingiva, a permanent tooth
    as a positional class of its own jaw.
- **The table's wording, brought up to date (no code or mapping changed):** the role of the 32 permanent codes still
  said "side table UNVERIFIED" from Phase 0 - the table is verified since the Phase 1 gate (`conv-1`, G-26); the
  role of the 20 primary codes said "fdi.py behaviour to check" - checked now: IGNORE (`deciduous='ignore'`). The
  regenerated schemas and examples are otherwise byte-identical; every `v1_code` is unchanged.
- **Checked:** B12 on the code before this change (the old `_V1_DOWN[103] = 0`): every dental-seg test passes, as
  the audit found; B12 on the new table (`V1_DOWN[103] = 0`): 4 tests of `test_ds_v1map.py` fail. OUT-06 stays
  `done`, now with this evidence.

### D-77 A determinism test: the same scan twice on CPU gives the same bytes (audit P2-04)
- **Found (audit P2-04):** NFR-09 is partial and no test said that the pipeline is deterministic; the audit's own run
  on CPU gave byte-identical documents, so the behaviour was there without a test.
- **Now:** `tests/dentalseg/test_ds_determinism.py` runs `predict_scan` twice on a synthetic arch, each time with a
  freshly loaded model, and compares the written files: the 2.0 documents byte for byte with only `runtime_s` set
  aside, the v1 files whole. Once with a randomly initialised MeshSegNet in the training checkpoint layout (no
  weights needed, so it runs wherever torch is), once with teeth3ds_v1 where the file exists.
- **Not covered:** the GPU (K-27: last-digit differences on a few of the 600 scans) and training (K-33: not
  bit-reproducible). NFR-09 stays partial.

### D-78 tidy_last_molars raises a review flag when it takes a tooth away; the EC-02 test (G-56; audit P2-07)
- **Found (audit P2-07):** `tidy_last_molars` is on by default with thresholds set on a few clinic scans (the audit
  counts two; the code notes split crowns of 0.5-0.65 of a first molar), and what it did appeared only among the
  automatic fixes - no flag, no EC-02 test (EC-02: "a real 7 merged or relabelled as 8, or
  the other way round, without a flag" is a silent failure).
- **Now (G-56: the behaviour and the thresholds stay):** every change of `tidy_last_molars` takes a tooth class
  away - a split "8" merged into "7", an "8" patch or a tiny isolated region turned to gingiva - so the scan gets
  one review flag naming the changes. aligner-seg's report says "last molars tidied (38 -> 37): the tooth count
  changed, check" (`postprocess.tidy_flags`) and `needs_review` turns on; dental-seg maps it to
  `numbering_uncertain`, severity review, target scan - an existing code, so the schema does not change. The fix
  stays listed among the automatic fixes.
- **The EC-02 test** (`tests/dentalseg/test_ds_ec02.py`, synthetic arches, thresholds loosened as in
  `tests/test_postprocess.py`): a real third molar is kept and not flagged (both jaws); a split second molar is
  merged and flagged; an "8" patch on the gingiva is removed and flagged; the flag names the right teeth in either
  jaw; `Predictor._report` carries the flag and the fix, and no flag without a change.
- **What it changes in runs:** a scan tidied by the step is counted for review; in the edge-case suite an EC-02
  case where the step took a real tooth away is `fail_flagged`, no longer `fail_silent`. Pod run 2-5's archive
  (code @ cde830b) predates this: its review counts do not include the flag. EC-02's real slices are scored by the
  edge-case suite on a pod; on synthetic arches nothing is scored.
- **Not changed:** the thresholds (K-39) - recorded, not re-derived.

### D-79 With two models, a document names the model that labelled its scan (audit P2-02)
- **Found (audit P2-02, X11):** with `--checkpoint-base` the document's `provenance.model` carried the name
  "teeth3ds_v1+main_v1" and the sha256 of the first model only, so a closed model labelled by main_v1 carried
  teeth3ds_v1's hash; which model had worked (`report.model`) was not written anywhere.
- **Now:** `_predictor` gives the chooser the note of each model by the name it reports (`model_metas`: name,
  sha256, licence note); `predict_scan(..., model_metas=)` puts into `provenance.model` the model the report names
  for this scan - `dentalseg predict` and `edge-suite` pass them. The combined note stays only for a report that
  names no model, and for candidate A's refiner (its note covers both stages). No schema change.
- **Checked:** `tests/dentalseg/test_ds_provenance.py` - with stand-in models, the document names the model its
  report names (either one) and keeps the note given when the report names none; through `dentalseg predict` with
  teeth3ds_v1 and main_v1, a synthetic closed model with a base carries main_v1's name and sha256 and an open
  scan teeth3ds_v1's.

### D-80 A document claims nothing it did not measure: components, repairs, scene type and partial (audit P2-03; schema draft 4)
- **Found (audit P2-03, X12, at eaad433):** `document.build` wrote `mesh.components = {count: 1, dropped: []}`,
  `quality.repairs = []` and `scene.scene_type = "open_scan"` (with `partial = false`) whatever the mesh.
- **Already done after eaad433 (rule 2 of the task):** the product path measures components and repairs since D-49
  (commit 376c995: `dentalseg.repair.inspect_mesh`; `tests/dentalseg/test_ds_repair.py` - a floating piece gives
  `components.count` 2 and one dropped piece) and classifies the scene (`ingest.classify_scene`).
- **What was left, now fixed:** the documents that measure nothing of the mesh or the scene still made those claims -
  every refusal (face count, units, a declared mixed or primary dentition) and every import of labels (`from_v1`,
  `import-v1`). `document.build` now writes `components`, `repairs`, `scene_type` and `partial` null when the caller
  did not measure them, with the reason the caller gives: a refusal `not_applicable`, an import
  `not_implemented_in_this_version` (the default). Schema `2.0.0-draft.4` allows these nulls (`build_schema.py`;
  `document.SCHEMA_DRAFT`); R09 needs the reason, and three new invalid examples (I36-I38: a null without its reason)
  are caught on R09. The product path is unchanged.
- **Not changed:** what the scene classifier can tell (K-14): `open_scan` means "neither closed nor partial";
  impressions, edentulism and both arches as one scene type are not recognised (both arches only as a flag).
- **Checked:** `tests/dentalseg/test_ds_unmeasured.py` - the product path measures all four; a units refusal and a
  dentition refusal measure nothing and say so; an import says so, and its v1 view is unchanged; the validator accepts
  all of them. Schema self-test: 5 valid examples pass, 41 invalid are caught on their own rule.

### D-81 The risk register refreshed: statuses with evidence, checked by the build (audit P2-01)
- **Found (audit P2-01):** the register was the Phase 0 draft - all 40 rows `open`; closed known issues and done
  project risks (P05, P16) not shown; no rows for the module's state split between chats and the repository, for a
  rule chosen on the test set, nor any word on primary teeth going without a flag.
- **Now (`docs/phase0/tools/riskdata.py`, `REFRESH` and `NEW_RISKS` over the Phase 0 rows):**
  - statuses `open` / `mitigated` (controls in the code and passing their tests; residual risk until the verification
    rows pass on real data) / `verified` (they passed on real data) / `closed` (the cause is gone); a new column
    `evidence` names the decisions, known issues and tests behind each status;
  - 12 rows `mitigated` (H02, H03, H04, H13, H14, H17, H21, H24, P01, P02 and the new P17, P18), 3 `closed` (P04, P05,
    P16), 27 `open`; none `verified` - no verification row has passed on real data as a whole;
  - H15 (primary/permanent confusion) and P02 (pod results lost) get their controls and causes of now (D-74, K-38;
    D-72, K-26); H15 stays `open` - a child's scan nobody declared is still numbered as permanent;
  - new P17 (module state split between chat archives and the repository; audit P1-01) and P18 (a rule or threshold
    chosen on the test set; D-73).
- **The build checks it (`build_docs.py`):** every status is one of the four; a status other than `open` has evidence;
  every decision, answer (G-), known issue and test or document file the evidence names exists; IDs are unique. It
  prints the count per status (the audit's acceptance): `status {'open': 27, 'mitigated': 12, 'closed': 3}`. Checked
  the other way: a planted unknown decision, answer, known issue, missing test file and unknown status each fail the
  build.
- **When:** the register is refreshed at every gate (the docstring says so), with the gate's evidence.

### G-58 An unverified jaw keeps the review flag; a contradicting --jaw gets a refusal document (user's answer Л-2, 13.11.2026)
Decision (the user chose the recommended option) for audit P1-05: a jaw the rule cannot verify keeps the review flag
`jaw_label_unverified` and its numbers (≈ 4.5 % of correctly named scans go to review: 28 of the 600 on
teeth3ds_v1's predictions, in-sample for the rule); a `--jaw` that contradicts the scan id becomes a refusal document
instead of an exception. The other option was a refusal document for every unverified jaw.

### G-59 The side check on 5–10 clinic scans with the clinician's dental chart, on the Mac (user's answer Л-3, 13.11.2026)
Decision (the user chose the recommended option) for audit P2-05: the clinician checks the side of one-sided features
(a missing tooth, an implant, a crown) from the patients' dental charts against the numbers the model put on 5–10
anonymised clinic scans; everything stays on the clinic Mac and only the table of anonymised scan names and FDI codes
comes to the chat. Procedure: `docs/phase2/side_check_clinic_uk.md`. One opposite side stops the work until it is
explained (H02). The other options were Poseidon3D only, or no independent check.

### G-60 No children among the clinic scans selected for the test and calibration (user's answer, 13.11.2026)
The user states that none of the 30 test and 10 calibration scans selected on 29.10.2026 has a mixed or primary
dentition, so the selection stays (D-74 would leave declared scans out) and the technician may start with
`batch_00_calib` (G-35).

### D-82 A --jaw that contradicts the scan id gets a refusal document (audit P1-05; G-58)
- **Found (audit P1-05):** `predict_scan` raised an exception when the stated jaw contradicted the scan id, against
  NFR-21 (a refusal is a document, never an exception).
- **Now:** the scan gets a refusal document - flag `jaw_label_conflict`, severity `refuse`, the reason naming both
  statements; no teeth, every vertex 255; the document keeps the scan id's jaw (R21), so its jaw is never a guess; a
  row in `refusals.csv` through `dentalseg predict`. The model does not run. An unverifiable jaw keeps the review
  flag `jaw_label_unverified` (G-58).
- **The audit's acceptance:** the test (`tests/dentalseg/test_ds_pipeline.py`,
  `test_a_jaw_that_contradicts_the_scan_id_gets_a_refusal_document`); T-13 on lists the rule has not seen:
  Poseidon3D 34 of 34 swaps flagged (run 2-3), the clinic test not run yet (stage 6).

### G-61 Pod run 2-5 had not started: its code archive is rebuilt from main (user's answer, 18.11.2026)
The archive of 13.11 (`cde830b`) predates the audit fixes P1-02, P1-05, P1-06, P1-07, P2-01, P2-02, P2-03, P2-04 and
P2-07. The user had not started the pod and chose the recommended option: a new archive from `main`, sent with its
sha256, with the plan and the estimate of G-52 (≈ 3–4 h) unchanged. The archives of 12.11 and 13.11 are withdrawn. For
the analysis: the pipeline's documents now carry the review flag of G-56 when `tidy_last_molars` changes the tooth
count, so the share of scans sent to review is not comparable one to one with run 2-4; the labels are not affected.

**Note, 18.12.2026.** `results_phase2_run5.zip` was found in the owner's `~/Downloads`: a complete run 2-5 (all 12
steps, 12–13.11.2026) made from the code archive of 12.11 (commit `8d728b0`), which this decision withdrew. The chat
had not received the archive, and it is not analysed. What to do with it is with the owner (`docs/STATUS.md`, Next
step, item 8).

### D-83 The patient-clean counts name their list: 227 of the 600, 226 of the 591 (audit P2-08)
- **Found (audit P2-08, X6):** G-25's check gave 226 patient-clean test scans, while `thresholds.md`, K-16 and the
  Phase 1 report give 227; it was unclear whether the gate's numbers merged IDs of the same content.
- **Checked on the gate archives (both runs; the run 2-1, 2-3 and 2-4 benches of teeth3ds_v1 give the same lists):**
  every bench merged same-content IDs (summary: "same-content duplicates allowed and counted", 1765 fingerprints for
  the 600, 1756 for the 591). `bench_test_all/patient_clean.txt` (the 600) has 227 scans of 118 patients;
  `bench_test_accepted_seedNN/patient_clean.txt` (the 591) has 226 of the same 118 patients. The one scan between
  them is one of the nine excluded at import (failed side or order checks), whose patient has no scan in training.
  Recomputed with `leakage.clean_test_scans` from the gate's index: the 591 give 227 by IDs alone and 226 merged,
  the 600 give 228 and 227 (the bench's list exactly); the merge removes the same scan in both, a re-published copy
  of a training scan (duplicate group 1).
- **So:** both numbers are right; the documents did not say which list. `thresholds.md`, K-16 and the Phase 1
  report now name it. No code or result changed.

### D-84 The official scorer's version recorded; its licence history; it was never run (audit P2-10)
- **Found (audit P2-10, K-20):** byte identity of the official 3DTeethSeg'22 `evaluation.py` with the challenge's
  version was unconfirmed; the hash of the file read was not recorded.
- **Now (18.11.2026):** the challenge repository cloned read-only into a scratch folder (nothing copied here, nothing
  executed): commit `6220bfa6c26a…` of `main`; sha256 of `evaluation.py`, `jsonloader.py` and the four split files
  in `docs/phase1/official-scorer.md`. The split files equal those every pod run downloaded (`data_sha256.txt`).
- **What the history shows:** the evaluation files came in one commit on 8.6.2023 and never changed; before it the
  repository held no evaluation code. Whether the 2022 scoring container ran the same bytes cannot be read from the
  repository; only the organisers could confirm it (K-20 stays open on that point, the user's call whether to ask).
- **The formulas:** syntax trees of the published functions against the transcription of 1.11: six identical,
  `calculate_metrics` identical except the text of its error branches; the numerical check re-run against the
  current `official_3dteethseg`: 300 synthetic jaws, differences 0 (TLA, TSA, TIR) and 1.1e-16 (exp(-TLA)).
- **Corrected:** `docs/licenses.md` said the script ran unchanged on the pod; no script ever ran it - the re-score is
  our re-implementation. The repository's root `LICENSE` (MIT, 8.6.2023) was removed on 21.10.2026; what that means
  is for the lawyer, and the rule stays: read, never copy.

### D-85 Every checkpoint is read with weights_only=True (audit P3-03)
- **Found (audit P3-03):** `train.py` read checkpoints with `weights_only=False` when exporting a model and when
  resuming training, and so did `replicate.py` when reading a baseline's stored configuration - against the brief
  (§7): opening a checkpoint must not be able to run code.
- **Now:** all eight `torch.load` calls of the package pass `weights_only=True`. The checkpoints the package writes
  hold tensors, numbers, strings, lists and dicts only, which the safe reader takes: the slow training tests (train,
  resume from `last.pt`, export; candidate A's refiner; candidate B) pass with it, and teeth3ds_v1, main_v1 and B's
  file load with it. `tests/test_weights_only.py` fails on any `torch.load` without `weights_only=True`.

### D-86 A register of the engineering constants, tied to the code (audit P3-07)
- **Found (audit P3-07, its section 8):** about two dozen values in the code - graph-cut weights, flag bounds, frame
  and numbering costs - carried no machine-readable mark and no source; comments explained some of them.
- **Now:** `docs/engineering_constants.csv` holds the audit's 29 rows (EV-01…EV-29): file, the code that holds the
  value, the value, what it does, a status - decided (a decision, requirement or the brief fixes it; 6),
  measured (from data named in the source; 1: `tidy_last_molars`, K-39), provisional (chosen by hand, no
  measurement behind it; 21), verify (a source cited but not confirmed; 1: the crown widths, P3-04) - the source,
  and the next step where one is planned. Where nothing is recorded the row says so; nothing was invented and no
  value changed. `tests/dentalseg/test_ds_constants_register.py` ties the register to the code: every snippet must
  stand in its file, so a value changed in one place fails the test until the other follows.
- **Noted while registering, not changed:** EV-07's warning band for the arch width (30-90 mm) is wider than the
  brief's full arch (35-75 mm) without a recorded reason - a change would be a decision; EV-08's default graph-cut
  weight (0.5) is never used, as the predictor passes its own (1.0, EV-13).

### D-87 `dentalseg predict --crowns`: the crowns the CT fusion reads (audit P2-11, CONV-10)
- **Found (audit P2-11):** `dentalseg predict` wrote no `crowns/` and no PLY, so dental-ct's fusion worked only from
  the old `alignerseg predict`; CONV-10 had never run.
- **Now:** `--crowns` (off by default; the documents do not change) also writes `crowns/<scan_id>_<FDI>.stl` - one
  STL per labelled tooth, a face going to the tooth that holds two of its corners, in millimetres in the scan file's
  own frame (the frame of the document's geometry and of the fusion's "scan coordinates (mm)"; a file whose unit was
  stated is scaled to mm as the document is). Tooth codes only; a refused scan has none. This is the layout
  `alignerseg predict` writes, so the fusion runs unchanged.
- **Checked:** `tests/dentalseg/test_ds_crowns.py` (5: one file per tooth, the scan's own vertices, no crowns
  unless asked and the document the same, none for a refusal, a stated unit in mm). CONV-10 on the dental-ct phantom
  pair (the repository's `tests/test_seg_ct_fusion.py`): the scan crowns, moved by a rigid transform, joined into
  one scan per jaw and put through the pipeline with a stand-in network returning the phantom's own labels; the
  fusion of dental-seg's crowns equals the v1 path's (transforms within 1e-6, the same crown fit, no numbering
  disagreements) and recovers the move (rotation under 0.4 degrees, translation under 0.25 mm). A real clinic pair
  is not run yet (it needs a clinic CBCT and its scan on the Mac).
- **Not built yet (OUT-51):** the labelled PLY (label + colour) and one mesh per object - built in D-89, which also
  keeps the crowns of a deferred labelling back.
- **Correction (25.11.2026):** there is no `dentalct fusion` command - the fusion is the `--scan` option of
  `dentalct analyze` and `dentalct run` (the root `docs/architecture.md` was corrected that day); the texts
  here and in `docs/cli.md` now name it so.

### D-88 The second route as G-49 decided: `--second-route`, the flag `second_route_disagrees`, schema draft 5
- **What:** `dentalseg predict --second-route CHECKPOINT` (off by default) runs a second network on every scan that
  is not refused. Its numbering is set against the pipeline's by the measure of run 2-4 (`numbering2.disagreement`
  on the tooth regions of both predictions: a matched pair of regions, centroids within 4 mm, with different numbers;
  a tooth of at least 20 mm² only one network found; or different poses - each network chooses its own pose, as
  there). A disagreement, or a second route that cannot run, gives the review flag `second_route_disagrees` with the
  pairs in FDI (pipeline/second); the pipeline's labels and numbers are never changed. `--renumber apply` is refused
  with it (exit 2): the measure compares the networks' own numbers.
- **Schema `2.0.0-draft.5`:** the flag code, and `provenance.second_route` = {name, sha256, licence_note, agrees},
  null with `not_requested` when the option is off and `not_applicable` for refusals and imports; rule R25 (the flag
  exactly when a second route does not agree); invalid examples I39-I42; the valid example `scan_upper_mixed`
  carries a disagreeing route.
- **As measured:** in run 2-4 the second opinion was B without mirror augmentation beside teeth3ds_v1 with it - on
  the 600, 126 reviews and 18 silent errors instead of 98 and 32. With `--tta-mirror auto` (the default) a second
  checkpoint gets the mirror only when it is the registered teeth3ds_v1 (G-48), so `--second-route
  models/cand_b.pt` is that configuration. Not measured: beside main_v1 (`--checkpoint-base`) or with `--refiner`.
- **Next:** measured on the clinic test (stage 6) on the Mac's CPU - reviews added, silent errors removed, the
  second pass's time. B's registry role now names the option (root commit); the 4 mm and 20 mm² are EV-30.

### D-89 `dentalseg predict --meshes`: the mesh exports of OUT-51; a deferred labelling exports none
- **What:** `--meshes` (off by default) writes, beside the document: `<scan_id>_segmented.ply` - the scan in its own
  vertex order and original faces with per-vertex `label` (the v1 code, `v1map`), `code` (the 2.0 code of the
  document) and the labeler's colours (the palette of the positional classes, its prosthesis colour for 99, dark grey
  otherwise; the colours only show) - the name and properties `alignerseg prelabel` uses, so the labeler opens it
  and `alignerseg pack` takes it as a pre-label; one STL per tooth (`crowns/<scan_id>_<FDI>.stl`, as `--crowns`) and
  per object (`objects/<scan_id>_object1.stl`: the vertices labelled 99, the document's object 1). All in mm in the
  scan file's frame. The document references the files with their sha256: `teeth[].crown_mesh` and
  `objects[].mesh`, fields the schema always had (no schema change). A tooth or object without a face of its own is
  null with `not_applicable`; without `--meshes` they stay null with `not_requested`.
- **A deferred labelling exports nothing:** when the pipeline defers the labelling (`orientation_uncertain`), no
  crown, mesh or labelled PLY is written - with `--crowns` too, which until now wrote them (D-87) - and the document
  says `scan_deferred`. The labels of a withheld result must not reach the CT fusion or a viewer as if they stood
  (the platform applies the same rule to the document, root `docs/architecture.md`).
- **Checked:** `tests/dentalseg/test_ds_meshes.py` (5): the PLY's `label` equals the v1 view, `code` the document,
  the colours the labeler's; the references and sha256; nothing without the option; nothing for a deferred
  labelling; `pack_batches` takes the PLY. The labeler's own loader (three.js 0.160.0 `PLYLoader`, as
  `tools/labeler.html` imports it) read a synthetic export: indexed, every vertex and face, colours, and `label`
  equal to the v1 labels - the extra `code` property does not disturb it.

### D-90 `provenance.device` from the device that ran: `dentalseg predict` wrote no document with its default device
- **Found (25.11.2026, trying the clinic test of stage 6 on synthetic scans):** `dentalseg predict` copied its
  `--device` option into `provenance.device`, which the schema allows as `cpu` or `gpu` only. With the default `auto`
  - and with `cuda` or `mps` - every document failed validation and none was written: each scan printed
  `DocumentInvalid` and the run returned 1. Only `--device cpu` worked, which is what every check so far passed.
  Edge-suite passed no device at all, so its documents said `cpu` on GPU pods (its outcomes do not read it). No pod
  script calls `dentalseg predict`; the archive of run 2-5 (G-61) is not affected beyond that label.
- **What:** `pipeline.document_device` takes the device the predictor resolved (cpu -> `cpu`; cuda, mps -> `gpu`;
  through the network of a chooser or of candidate A's two stages; a stand-in without a device falls back to the
  request, `auto` meaning cpu as `pick_device` resolves it without CUDA). `dentalseg predict` and edge-suite pass it;
  the documents' `config` keeps the option as given, so `config_sha256` is unchanged. No schema change.
- **Checked:** `tests/dentalseg/test_ds_device.py` (10): the mapping, and `dentalseg predict` with the default device
  writes a valid document naming `cpu` (or `gpu` for a network on cuda); without the fix its two command-line tests
  fail with `DocumentInvalid`.

### D-91 Stage 6 tooling: `dentalseg clinic-test` on the clinic Mac (CPU)
- **What:** one command for the clinic test of the phase plan (stage 6; runbook `docs/phase2/clinic_test_uk.md`).
  It takes the test subset of `selection.csv` (subset `test`; the other visits of the test patients, `held_out`, are
  not part of it) from the collect output, keeps the scans whose labels are clinician-reviewed (status `reviewed`,
  read as `collect` reads it) and not tagged `deferred`, and lists every left-out scan with its reason
  (`list.csv`). Each network runs once over them through the product itself - the code path and the defaults of
  `dentalseg predict` (`cli.predict_files`, `predict_setup`, `predict_one`, and `build_parser` for predict's own
  defaults); checked: its documents have the labels, flags and config hash of a direct `dentalseg predict` run.
  Routes: the pipeline's network (with `--second-route` as in predict) and any `--candidate NAME=CHECKPOINT`, compared
  paired with it (`compare`, marked indicative). A stopped run resumes: while a route's settings stay the same
  (model sha256, second route, dentition list, mirror augmentation as resolved, device), a scan with its document is
  not predicted again; `--fresh` starts over.
- **Scored against the reviewed labels** (`dentalseg/clinic.py`): T-01…T-04 and T-06 by `bench.score_row`, means with
  a patient bootstrap, T-03 also by the teeth in the reviewed label; OUT-50's bad scan; T-14's recall and precision
  with exact (Clopper–Pearson) intervals, with and without the second route, and `numbering-eval`'s review / silent /
  false-alarm counts; OUT-49's per-tooth reliability table and ECE; T-13 on the correct names and on the same
  predictions under the swapped name; seconds per scan against the brief's 90 s on a CPU. Everything indicative at
  n = 30 (T-21): the report shows each number with its interval next to the target of `thresholds.md`, never a
  verdict.
- **Readings for the user to confirm (not new thresholds):**
  - bad (OUT-50) = not every number correct - T-03's `all_correct`: a reference tooth without a prediction of the same
    number at IoU >= 0.5, or an extra predicted tooth - or a spill beyond X (T-17) with the provisional X every
    document records (X_g 1.0 mm, X_t 0.5 mm, G-11);
  - spill (T-17) = the 99th percentile of the distances from a predicted tooth's vertices that are gingiva or another
    tooth in the reviewed label to that tooth's reference boundary, taken as the midpoints of the reference label's
    edges between the tooth and the gingiva (or another tooth); only teeth both labellings have (a renumbered or extra
    tooth is bad through `all_correct` already); a construction (99) in either labelling is not scored. As T-17 reads,
    a tooth predicted too small at the gingiva is no spill;
  - flagged (T-14) = any flag of severity review or refuse, as the edge-case suite counts; a refused scan is a failed
    row, out of the means and of T-14, listed with its reason;
  - OUT-49's per-tooth event = IoU >= 0.90 against the same number in the reviewed label; the documents' confidences
    are raw (`calibrated: false`), so the report measures what a calibration starts from; the per-scan confidence
    does not exist yet, and its event ("no tooth needs more than a minor edit") is the clinicians' acceptability
    rating of the brief's clinical validation protocol, which the review does not record: not measured;
  - ECE over 10 equal-width bins (EV-31, provisional), with a bootstrap over patients;
  - T-13 under the swapped name: the jaw check on the same prediction with the other jaw (positional classes do not
    depend on the name, G-24), as `jaw-eval` measured the 600.
- **Privacy (NFR-07):** `privacy-scan --deny-table CSV` and `clinic-test --deny-table` build the deny list from the
  private tables (`ids.csv`, `scans_private.csv`: case, source file and its name and stem, file, visit key, patient
  fields, sha256; not `anon_id`, which every output carries); the values stay in memory. `clinic-test` writes
  `clinic_test_results.zip` (report, list, per-scan and per-tooth rows, comparisons, privacy report) only after a
  scan of those files without errors; the documents stay on the Mac. `dentalseg predict --list` takes only the
  listed scans of a folder.
- **Checked:** `tests/dentalseg/test_ds_clinic.py` (15): the list (statuses, the `deferred` tag, other visits of
  test patients, scans never returned); the spill on a grid with a known boundary (0.55 mm of either kind, none,
  a construction left out); the bad-scan rule; Clopper–Pearson and ECE; the targets tied to `thresholds.md` and
  the brief; a whole run with a stand-in network - a correct scan, a flagged and a silent numbering error, a scan
  in cm refused: T-14 recall 1 of 2, precision 1 of 1, the swapped name flagged on all three, a zip without the
  documents; its documents equal those of `dentalseg predict`; resume and `--fresh`; a trial says so first; a
  private identifier in the outputs withholds the zip; early stops; an error row without the Mac's folders; the
  deny list from the private tables; `predict --list`.
- **Tried (25.11.2026, this 2-CPU container):** on synthetic arches with stand-in and real networks, and on the
  public Teeth3DS+ example (a training scan, 0.18 M faces, with the dataset's labels as the "reviewed" ones) and a
  copy of it divided to 0.71 M faces: teeth3ds_v1 with the second route took 18 s and 47 s per scan, B alone 6 s and
  24 s - at 1 M faces about 65 s and 35 s, so about 50 min for 30 scans and both routes on such a processor. On that
  scan (mIoU 0.92, ASSD 0.17 mm) teeth3ds_v1's spill passed X_t = 0.5 mm at 4 of 14 teeth (up to 1.66 mm at
  tooth 31, where B agreed with it, not with the label) and X_g = 1.0 mm at the second molars (1.3-1.4 mm): with
  the provisional X nearly every scan may be bad by the spill alone, so the report gives T-14 against the wrong
  numbers alone too. One scan against independent labels; X stays the user's decision (T-17, Q13).
- **A bias the report names:** the reviewed labels began as teeth3ds_v1's pre-labels (`alignerseg prelabel`;
  main_v1 for closed models) and keep their boundaries where they were acceptable, so the boundary measures and
  spills of the clinic test favour the network that pre-labelled; the numbers do not depend on it.
- **Also:** T-21's example in `thresholds.md` said 74–98 % for 27 of 30; the exact interval is 73.5–97.9 % (Wilson
  gives 74–97 %), now "73–98 % (exact)". `EV-32` registers the requirement values the module uses (0.90, the 99th
  percentile, 90 s).

### D-92 The pod archive builder and the chat's analysis scripts move into the repository (9.12.2026)
What was found, when the user asked that nothing of the development chat live only in its session: two things lived
nowhere else. The script that builds the pod code archive was written on 10.11.2026 in the session's scratch folder
and built every archive since run 2-4; it was not in git, and the container that held it was replaced. The same
holds for the one-off scripts behind numbers of the run reports.

Decision (engineering; the product's behaviour does not change):
- **`scripts/build_pod_archive.py`.** The same build as before - `git archive` of `packages/dental-seg` at a commit,
  `COMMIT`, the model files checked against their sha256 - with the checks of 13.11 and 18.11, then made by hand,
  inside it, so that a failed check leaves no archive:
  - every tracked file byte-identical to the commit's blob, nothing in the archive but those, `COMMIT` and the models;
  - the models' sha256 read from `models/registry.yaml`, not typed;
  - the repository's privacy guard on the archive's text files;
  - a commit that is not on `origin/main` refused unless `--allow-unpushed` is given.
  It writes `SHA256SUMS_dental-seg-runpod-<commit>.txt` and prints the code sha256 the pod will print (the sum of
  `dentalseg.bench.code_sha256`, computed without importing the archive). Entries carry the commit's time: the same
  commit and models give the same bytes on one machine.
- **Checked on the archive of 18.11:** built at fd2188b with the registered teeth3ds_v1 and main_v1 it reports 301
  tracked files byte-identical to the commit, code sha256 1d4062319f0e6162 (the value recorded for the archive that
  was sent) and the guard passing on 302 files; two builds give identical bytes. Its zip has another sha256 than the
  archive sent on 18.11 (bc0c3297…a107, built by the old tool, whose entries carry the build's time): the contents
  are the same by commit and code sha256, and **the archive sent on 18.11 stays the one to run**.
- **Tests:** `tests/dentalseg/test_ds_pod_archive.py` (8): the archive is the commit and not the working tree, with
  `COMMIT` and the registered model; the printed code sha256 equals `bench.code_sha256()`; two builds are equal; a
  model with another sha256, an unregistered one, another package's or a missing one leaves no archive; an unpushed
  commit is refused. Three deliberate breakages of the script (no sha256 check, a wrong `COMMIT`, the working tree
  instead of the commit) each fail a test.
- **`docs/phase2/analysis_scripts/`:** 19 scripts recovered word for word from the chat's history, with a README
  that says what each computes, what it reads and where its number is cited. Four were run again on the run 2-4
  archive and give the report's numbers (the variant table, the fragment rule at 0.1: +12 / −0 and +11 / −1, the
  numbering-only split, EC-01). They are evidence: not maintained, not tested.
- **Not stored:** the history-rewrite tools of 13.11 (they held the identifiers they removed); the gate analyses of
  3–4.11 that later became `duplicate-labels` and `verify-handedness --from-csv`.
- The weights are not in the session either: `models/*.pt` come back from the owner's archives by sha256 (the
  registry); the repository's skill `skills/dental-os-seg` carries a script for it.

### G-62 The Phase 2 plan in Claude Docs gets a note at its top; the rest of it stays (user's answer, 10.12.2026)
Found on 10.12.2026 while the chat's Claude Docs documents were exported (`docs/history/claude-docs/README.md`): the
plan in Claude Docs was last brought up to date on 6.11.2026. It calls the two decisions of that day G-36 and G-37 -
here they are G-38 and G-39 since the numbers were shifted on 8.11.2026 - and it knows nothing of pod runs 2-2…2-4,
G-40…G-50 or the answer to K-26 (G-41). Asked with three options (a note at the top - recommended; leave the document
as it is; rewrite it from `docs/phase2/PLAN_uk.md`), the user chose the note. It was added the same day as the first
block under the byline (the document's revision 19) and says: the document was not updated after 6.11.2026, the plan
in force is `docs/phase2/PLAN_uk.md`, its G-36 and G-37 are G-38 and G-39. Nothing else in the document was changed.
The export in `docs/history/claude-docs/` is revision 18, the document before the note.

### G-63 The package's two skills stay in `skills/` until the repository's consolidated step (user's answer, 10.12.2026)
The owner's request of 10.12.2026 to lift the chat's results into the repository puts a module's skills in
`.claude/skills/<prefix>-<name>/`. For `skills/dental-os-seg` and `skills/dental-os-pod-run` that contradicts three
files the same request forbids changing: `docs/architecture.md` (Skills) and the root `README.md` name
`skills/<name>/`, and the repository's `tests/test_seg_skills.py` holds the two skills at those paths under the name
`dental-os-<topic>`. A trial in a separate work tree: after the bare `git mv` 17 of the 54 skills tests fail; they
pass again once the test, two rows of the README and lines in four skills (three of them other modules') are edited
(the repository's `docs/handoff/dental-seg/lift-2026-12-10/`). Asked with two options (leave the skills where they
are until the consolidated step - recommended; move them now with those edits), the user chose to leave them. The
move, with the edits the trial lists, belongs to the consolidated step. `skills/dental-os-audit-fix` is shared with
dental-ceph and was not part of the question.
