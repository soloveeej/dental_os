# Review of dental-ct audit stage 6 (`16dada3..f7da4dd`, branch `wip/dental-ct-stage6`)

I'm an independent reviewer and touched no worktree: `git -C /home/claude/wt_s6 status` is clean and HEAD is still f7da4dd. All my scripts, logs and extracts are in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/` (`scripts/`, `out/`). I did **not** write `review6/report.md`: my operating rules forbid writing report files as a subagent, so this message is the report. As the rules asked, I deleted the mutant copies, phantom outputs, arrays and scratch venvs after use; `out/extract_pairs_before_after.json` keeps the pair values I cite.

## 1. Verdict

**Do not land as is.** The registry move is faithful: 38 new records, all `pending`/`verify`, start values equal to v0. Stages 6a–6c change no phantom output at all. The other modules also give bit-identical results: post-processing, intensity landmarks, the orientation check, crop, metrics and meshes. P2-02, P2-04, P2-05, P2-09 and P3-04 work in their main case.

Two P2-03 problems block landing:
- **TAD distances are still taken from the contact point.** The late fix leaves `or 0.0` in `tad_sites` for exactly the pairs it now marks "not determined". On the phantom this silently changed 14–13 and 37–38.
- **The new "mean of all tied places" is symmetric but not anatomical.** It moves the contact off Tarnow's lower edge (the project's own definition): median 0.9 mm, up to 4.9 mm on the phantom. Eleven of 23 phantom pairs change papilla class and 2 become not assessed. It can also put a contact or closest point where there is no contact or root.

## 2. Findings (most severe first)

### B1 — blocker — TAD distances of a pair without a determined contact-to-crest are measured from the contact point, silently
- **Where:**
  - `src/dentalct/analysis/structures.py:386`: `start = np.array(idd["contact_point"]) - axis * float(idd.get("contact_to_crest_mm") or 0.0)`.
  - The late fix (commit f5adff5, "never 0.0 mm nor silence"; `analysis/bone.py:340–351`) makes `contact_to_crest_mm` null with `contact_in_bone`/`crest_not_found`, but `tad_sites` was not touched.
  - So the levels "2/4/6/8 mm below the interdental crest" become levels below the contact point: crown level for `crest_not_found`, below a point inside bone for `contact_in_bone`. They are reported as normal values with no reason.
  - The report prints them under "Глибина — від міжзубного гребеня" (`report.py:605`).
- **Phantom evidence** (`dentalct phantom --scan`, then `analyze --mode research`; 16dada3 → f7da4dd):

| Pair | contact-to-crest before → after | TAD before | TAD after |
|---|---|---|---|
| 14–13 | 6.7 → null `[crest_not_found]` | {2.2, 2.2, 2.4, 2.1} | {1.1, 1.4, 1.3, 2.2}, no reason |
| 37–38 | 1.8 → null `[contact_in_bone]` | {n/d, 1.3, 3.1, 6.1} | {0.8, n/d, 2.2, 5.2} |
| 23–24 | silent in v0 → `crest_not_found` | — | still taken from the contact point |

- **Untested:** mutant L1 (`or 0.0` → `or 3.0`) survives `test_tad_distance_is_as_measured`, the late-fix test and the mirror site test.
- **Fix:**
  - When `contact_to_crest_mm` is not determined, mark every `inter_radicular_mm` level and `suitability` as not assessed with `dependency:contact_to_crest_mm`.
  - Add a test on these three pairs.

### S1 — should-fix, decide before landing — the new "place" (mean of all tied places) is mirror-symmetric but not anatomical
- **Code:**
  - `analysis/teeth.py:363–377`: `closest_pairs` returns the mean of the midpoints of every pair at the smallest distance. It is used for the contact point (`bone.interdental`) and for root proximity.
  - `analysis/structures.py:60`: `relation_to` takes the mean of every closest root voxel.
  - On a voxel grid, ties are normal: touching crowns are exactly one voxel step apart.
- **Spec conflict:**
  - The project's phase 1 (`docs/ct-analysis/phase1-coverage.md:596`, Tarnow 1992) measures "від нижнього краю контактного пункту до гребеня" — from the contact's lower edge. The mean is instead the centre of the contact area.
  - On the phantom the tied contact set spans up to 7.6 mm along the occlusal axis. The reported point lies a median 0.88 mm (max 4.93 mm, pair 41–31) above the apical edge (`out/contact_spread.txt`).
  - v0's array-order point happened to be the apical edge in the lower jaw and the occlusal edge in the upper jaw. That jaw inconsistency is not mentioned in the stage.
- **Effect on the phantom (research mode, 23 pairs):**
  - Contact-to-crest changes by −2.4 to +5.1 mm: upper jaw mean −0.53, lower jaw +1.17.
  - The (disabled) papilla class changes in 11 pairs (e.g. 45–44 4.6→6.3, 43–42 4.7→6.1, 34–35 4.7→6.3, 11–21 8.7→6.3, 13–12 6.7→11.8), and 2 more become not assessed.
  - Small field of view: 5 of 10 pairs change class.
- **Synthetic probes** (`scripts/probe_contact.py`, `scripts/probe_third.py`, run on both trees):

| Geometry | v0 | Tip |
|---|---|---|
| One contact area 0.75–1.75 mm above the crest | 0.8 | 1.3 (the area's centre) |
| Two separate equal-distance contacts (0.75–1.75 and 8.25–9.25 mm), as with a rotated or tipped neighbour | 0.8 | 5.0 — a spot where the crowns do not touch |
| Same, with the second contact at 15.25–16.25 mm | 0.8 | 8.5 |
| Two-rooted lower molar, both roots equally close to the canal | `closest_point` on the root | `closest_point` in the furcation (label `mandible`) |
| Non-touching 44–45 with a retained 85 between them | 0.3 (from 44's surface) | contact point inside 85; the walk crosses 85 → 10.5 mm |

- **Walk direction:** on the phantom, the walk along the jaw's occlusal normal from the new contact of 14–13 and 23–24 meets no bone within 15 mm. Along the pair's own axis, bone is 6.1 mm below (`out/crest_walk.txt`). So the change made both sides "not determined" instead of measuring both.
- **Fix:**
  - Keep the result mirror-invariant but use an anatomical rule: take the apical-most tied row along the pair's mean axis (Tarnow's lower edge) and average only within it.
  - For `relation_to` and root proximity, report a point of the root (the apical-most closest voxel, or the mean within one connected cluster).
  - Reject a contact point that lies inside a tooth or bone.
  - Consider walking along the pair's axis, as `tad_sites` does.
  - Turn the probes into tests.

### S2 — should-fix — the mirror tests cover less than the texts say and cannot detect equivariant side errors
- **Scope:**
  - R-MEAS-06 asks for translation, rotation, mirror with side swap, voxel step and slice permutation. Only the mirror is implemented, and only for the analysis (no fusion).
  - It runs only with every parameter pending (the `mirror` fixture uses the default config), so all verdicts are null on both sides.
  - `restorations`, `inventory`, `frames`, `qa`, top-level `flags` and per-tooth `flags` (`SKIP`, `tests/test_metamorphic.py:35`) are not compared.
  - Tolerance is 0.06 mm / 0.2°. Mutant X2 (a 0.05 mm side bias in every place) is killed, so the tolerance itself is fine.
- **Over-claims:**
  - The docstring (`:8–9`) says "a structure of the wrong side … breaks it". Mutant X1 (every lower tooth measured to the other side's canal) passes the mirror tests. By reading, `test_audit_17_11.py::test_a_lower_tooth_is_measured_to_the_canal_of_its_side` would catch it; I did not run that.
  - Mutant X3 (every restoration centroid shifted 0.5 mm to the patient's left) also passes.
  - The README's "кожен вимір і місце — як у дзеркального" over-claims.
  - The traceability table marks R-MEAS-06 `test` based only on `test_metamorphic.py::<module>`.
- **Fix:**
  - State the scope (mirror, analysis, pending parameters).
  - List the other transforms as open.
  - Compare restorations, inventory, frames, qa and flags.
  - Also run the mirror with `approved_params`.
  - Reword the docstring.

### S3 — should-fix — P1-11: the audit's section 8.2 is not empty on my repeat pass
My own AST walk is `scripts/ast_pass.py`: every numeric literal with its syntactic context. Emulating the stage's rules at the tip flags nothing outside the exempt modules and `tooth_section_png`, consistent with its test. The walk leaves 596 literals those rules cannot see; these decide results:

**(a) Behind a marker whose reason is not a unit, format, definition, sign or geometric minimum:**
- `analysis/findings.py:197` — `inner.sum() < 10 or shell.sum() < 30  # numeric: fewest voxels`. Yet this same stage made `root_piece_min_voxels` a parameter.
- `analysis/bone.py:197` — `sum(known) < 3  # numeric: fewest profile samples`. The README states this as a rule.
- `analysis/structures.py:394` — `< 3` points per root slice; a distance needs one.
- `analysis/structures.py:499` — airway `< 5` slices.
- `analysis/teeth.py:170, 175, 217` — sample minima of the CEJ rule, whose own `min_bins` is a parameter.
- `analysis/bone.py:86, 98` — fewest-points minima.
- FDI-position scopes of the kind the audit sent to the doctor for `structures.py:115/118`:
  - `postprocess.py:453` (third molars excluded from the order check)
  - `postprocess.py:461` (order checked only from position 4)
  - `structures.py:379` (no TAD site between the central incisors)
  - `preprocess.py:302–303` (which teeth vote front/back)

**(b) Unmarked and invisible to the tests:**
- `anonymize.py:241` — `arr.shape[0] // 8`: the storage type is decided from about 8 sampled slices; non-integer voxels in other slices are cast to int16.
- `cli.py:389` — `[:50]`: the DICOM refusal looks at only 50 files.

**(c) White-list and test holes:**
- `TRIVIAL` (`tests/test_numbers_registered.py:29`) contains 1000.0. That lets `datasets.py:507` (`{"air": -1000.0, "soft": 0.0, …}`) pass. It is a copy of the newly registered `intensity_standardisation.reference_air_hu`/`reference_soft_hu` and becomes a model's `intensity_reference`.
- `predict.py:149` carries the same −1000.0 behind "air in HU (definition)". So "Копій зареєстрованих значень у коді немає" is not true.
- Class bodies are not walked: `nnunet/trainers.py:71 default_epochs = 1000`.
- Mutants R1 (integer arithmetic), R2 (int in a dict literal), R3 (slice bound), R5 (class attribute) and R7 (registry bypassed by −1000.0) all survive.

**(d) Notes:** six keys added by the integer pass are not explained in their records' notes. In `fusion_registration` (whose note still says "4 x median") these are `icp_iterations`, `icp_min_pairs`, `gate_median_factor` and `crown_target_vertices_min`. The other two are `axis_definition.root_piece_min_voxels` and `grey_reference.core_erosion_voxels`.

**Fix:**
- Register (a) and (b) or give them true reasons.
- Replace both −1000 copies with `default_reference(P)`.
- Drop 100.0 and 1000.0 from `TRIVIAL`.
- Walk class bodies.
- Flag integer literals in nested comparison arithmetic, in slices and in count arguments.

### S4 — should-fix — the P2-09 rule uses `floor_mm` only
- **Gap:**
  - `params.py:496` uses only `floor_mm`, but every case's limit is `max(voxels × voxel, device_phantom_mm, floor_mm)` (`analysis/status.py:47–57`).
  - Probe: with `device_phantom_mm = 0.8` the limit is 0.8 mm for 0.08–0.3 mm voxels, so `root_proximity_attention_mm` (0.8, "<") can never be given. `unreachable_verdicts` still names only the four.
- **Rounding:** `distance()` rounds to 2 decimals before the comparison. That is exact for a floor on the 0.01 grid. With a 3-decimal floor (0.625), a raw 0.625 becomes 0.62 and reaches a "<=" threshold of 0.62 that the rule calls unreachable. This is an edge case.
- **What works:** comparisons match the code (`bone.py:382`, `teeth.py:418–419`, `structures.py:70,72`). `check-config` behaves as described on my config: `thin_bone_flag_mm` approved at 0.6 gives the error "…is at the resolution floor"; `sinus_contact_mm` approved at 0.6 with "<=" gives no error; pending ones give warnings.
- **Fix:** use `floor = max(floor_mm, device_phantom_mm or 0)` and add a test with a device-phantom value.

### M1 — minor — P3-04: the installed config is found only when the data path equals `sys.prefix`
- **Works:** an offline venv install (`python3 -m venv --system-site-packages …/pkg/venv`; `pip install --no-deps --no-build-isolation --no-index <copy>`) puts `share/dental-ct/configs/{thresholds,reasons}.yaml,devices/*`. Then `dentalct check-config` from an unrelated folder prints 4 warnings and `ok: …/venv/share/dental-ct/configs`.
- **Fails:** `pip install --prefix <pfx>` gives `ConfigError: configs/thresholds.yaml not found`, because `INSTALLED` is `sys.prefix/share/...` (`params.py:54`). `--user` uses the same mechanism (data path `/root/.local` here); I did not run it, because it would have modified the system Python's existing dental-ct.
- **Untested order:** mutant K1 (installed copy searched before the source tree) survives.
- **Fix:** locate the configs via `importlib.metadata` or ship them as package data.

### M2 — minor — P2-05
- **Reproduced:** `traceability.py --check` in my copy returns rc 0. Counts match: v1 34/171 named in a test (12 only in code), BT 5/129, H 0/36 (3 only in code).
- **But:** of those 34, 13 are named only at module level — docstrings, comments, a white-list reason (R-ANON-06, R-GEN-03, R-GEN-10, R-MEAS-02, R-MEAS-06, R-MIG-04/05/06/08/10/11/12, R-SEC-06). Only 21/171 are named inside a test function, and the CSV does not distinguish the two.
- **Untested semantics:** mutant T1 (hazards never matched, table regenerated) survives. The test pins freshness and catalogue sizes, not what the script finds.
- **Missing evidence:** the record cites `docs/reviews/evidence/2026-11-25-stage6/`, which is not on the branch; the logs exist only in session scratch. Audit step 9 asks for them in the repository.

### M3 — minor — new behaviour without tests
- The enamel vote's `param_pending:orientation_enamel_vote` reason (`qa/orientation.py:328–329`) is untested: mutant O1 survives `test_orientation.py`.
- The trainer's settings record that goes into `model.json` (`training`) has no test. By reading, a resumed session's `_load_state` overwrites the current settings with the first session's.
- `postprocess_canal_island_min_mm3` is protective, but no output carries its pending reason.
- The not-assessed papilla drops its `verdicts.papilla_risk` record, while thin bone keeps both.

### M4 — minor — `crest_not_found`
- It conflates "the walk along the jaw's occlusal normal missed the bone" (phantom 14–13/23–24: none vs 6.1 mm along the pair axis; 13–12: 11.8 vs 5.7) with "the crest is beyond `walk_mm`". The second case (severe bone loss) would deserve a lower bound.
- The record's "у v0 … на фантомі 14–13 і 23–24" is inaccurate: in v0, 14–13 had 6.7 mm.

### M5 — minor — P2-02 test limits
- **Torch run (system Python):** the tip passes (2 passed). Mutants S1 (no context before the kept part), S2 (half the context) and S3 (last slice never written) are killed.
- **Over-pinning:** S4 (one more slice of context, harmless) also fails, so the test pins the context exactly.
- **Single patch size:** S5 (context capped at 2 slices — right for the test's patch of 8, wrong for 128) survives.
- **Docstring:** "exactly the labels of a single pass" holds only when the receptive field fits within the context and a slab is one call. nnU-Net's field and per-slab window placement do not fit that.
- **Not done:** the audit's "comparison on the dry-run model". The slow test only checks for a "slabs" log line (`tests/test_nnunet_smoke.py:78–86`).

### M6 — minor — order dependence the record does not list
- `fusion.py:621` — numbering vote `max(votes, key=…)`.
- `postprocess.py:115, 136, 297` — `argmax` over label or instance ids; instance ids follow raster order.
- `bone.py:127` — `min()` over roots.
- The unsided canal piece exactly on the midline.

### M7 — minor — text accuracy
- README "903 passed, 0 failed": I re-added `runs/s6_full2.log` (31 files, 903 passed, 3 skipped). That run is on pre-rebase faf9847; after the rebase only the changed files were rerun. The record says so; the README does not.
- "у 26 позначок без причини її дописано": I count 15 bare markers in `src` at 16dada3.

**Checked and fine:**
- The late fix's key rename: no registry name, key, value or label contains a tooth-type word or an FDI key. The values 15, 16, 85 and 128 appear only under `provenance.parameters`, which `NUMERIC_KEYS` exempts.
- `ADULT_YEARS` is the R-ANON-01 AS-form number, as the stage says.
- P2-04 notes add no numbers, licence or source facts; they quote the audit's reading.
- Privacy: no dates, IDs or filenames in the diff or logs, only audit/stage dates.

## 3. Per-finding table

| Finding | Status | Basis |
|---|---|---|
| P1-11 | Partly | 38 records `pending`/`verify`, start = v0 (checked against the diff value by value); 6a–6c changed no output; other modules identical. Gaps: S3 residual numbers; R1–R7 survive. |
| P3-05 | Partly | The audit's four handled (ADULT_YEARS justified). New copies of `reference_air_hu` at `datasets.py:507` and `predict.py:149` (R7). |
| P2-02 | Resolved for the unit claim | 2 passed with torch; S1–S3 killed; S5 survives; no dry-run-model comparison; docstring over-claims. |
| P2-03 | Partly | The mirror test is real (it found the v0 asymmetry: 14–13 6.7 vs 23–24 none; X2 killed), but see B1, S1 and S2. |
| P2-04 | Resolved | Kim 2008 source marked "verify - transferred"; Sun 2015/Kim 2008 notes quote the audit. |
| P2-05 | Resolved (table); evidence partly | Counts reproduced; module-level mentions inflate "test"; evidence folder absent; T1 survives. |
| P2-09 | Resolved for the floor | Error/warning behaviour verified; misses `device_phantom_mm` (S4). |
| P3-04 | Resolved for venv installs | Offline venv install verified; `--prefix` fails; K1 survives. |
| P2-10 / P2-13 / rest of P3-07 | Stated honestly | Decision Л-7 / process / `bone.py:291 max(0.0, …)` and v3 `crest_plus_1_5mm` deferred with v3. |

## 4. Mutants (one replacement in a copy of the tip; listed tests; my runs)

The control K0 (a comment change, `test_numbers_registered.py`) survived as it should.

| ID | Change | Tests run | Result |
|---|---|---|---|
| R1 | `datasets.py`: `// int(split["full_fov_val_one_in"])` → `// 5` | `test_numbers_registered.py` | survived |
| R2 | `postprocess.py`: `cut = {**island_cutoffs(P), L.MANDIBLE: 300}` | same | survived |
| R3 | `preprocess.py`: `[:int(smp["teeth_max"])]` → `[:10]` | same | survived |
| R5 | `trainers.py`: `default_epochs = 1000` → `800` | same | survived |
| R7 | `preprocess.default_reference`: air → literal `-1000.0` | same | survived |
| X1 | Lower teeth measured to the other side's canal | `test_metamorphic.py` | survived (6 passed) |
| X2 | `closest_pairs` + 0.12 voxel in x | same | killed (2 failed) |
| X3 | Restoration centroid + 0.5 mm in x | same | survived |
| V1 | Rule floor = `min(floor_mm, voxels × 0.25)` | `test_audit_17_11_verdicts.py` | killed (2 failed) |
| T1 | Hazard regex `H\d{2}` → `H\d{3}`, table regenerated | `test_traceability.py` | survived |
| K1 | `INSTALLED` searched before `SOURCE_TREE` | `test_packaging.py`; `test_v0_fixes::test_configs_are_never_taken_from_the_current_folder` | survived |
| O1 | Drop the enamel vote's pending reason | `test_orientation.py`; `test_numbers_registered.py` | survived |
| L1 | TAD `or 0.0` → `or 3.0` | `test_v0_fixes::test_tad_distance_is_as_measured`; `::test_a_contact_in_bone…`; `test_metamorphic::test_each_site_pair…` | survived |
| S1 / S2 / S3 | No context before the kept part / half the context / last slice never written | `test_predict_slabs.py` (torch) | killed |
| S4 | One more slice of context (harmless) | same | killed (over-pinned) |
| S5 | Context capped at 2 slices | same | survived |

## 5. Commands and summary lines

Every pytest ran under the shared lock with `MALLOC_ARENA_MAX=2` and the copy's `src` on PYTHONPATH.

**Baseline at the tip (my copy):**

| Test target | Result |
|---|---|
| `test_numbers_registered.py` | 3 passed |
| `test_audit_17_11_verdicts.py` | 6 passed |
| `test_traceability.py` | 1 passed |
| `test_packaging.py` | 3 passed |
| `test_metamorphic.py` | 6 passed in 70.39s |
| `test_v0_fixes.py::test_tad_distance_is_as_measured` | 1 passed |
| `::test_a_contact_in_bone_or_no_crest_below_it_is_not_assessed` | 1 passed |
| `::test_check_config_passes_on_the_package_configuration` | 1 passed |
| `test_orientation.py` | 25 passed |
| `test_predict_slabs.py` (torch 2.15) | 2 passed |

**Phantom outputs** (`scripts/gen.sh`, as in `make_module_fixtures.py`; `dentalct.__path__` checked — the copy came first in each run):
- 16dada3 vs 802ad25 (6c): 0 differing leaves in 11 files.
- 16dada3 vs f7da4dd:
  - planner, fusion and blocked files: only the `provenance.configs.reasons.yaml` digest differs.
  - `analysis.json`: 213 / 213 / 93 differing leaves (research / clinical / small field). The only keys involved are `contact_point`, `point`, `closest_point`, `at_height_above_apex_mm`, `contact_to_crest_mm`, `inter_radicular_mm` and their not-assessed entries, the papilla verdict, and the `reasons.yaml` digest.
  - Parameter snapshots differ only by additions.

**Other modules** (`scripts/equiv_nonanalysis.py`, both trees): all identical — post-processing of a DentalSegmentator-like map and of a numbered map, standardisation output and info, padding, orientation (both jaws and lower jaw only), crop box, `evaluate_case`, the mesh of tooth 16. My grey input found no landmarks, so the mapping branch itself was not exercised.

**Other runs:**
- Registry diff: 69 → 107 records; 38 new, all pending/verify/value = start.
- `traceability.py --check`: rc 0.
- Offline venv install plus `check-config`: ok with 4 warnings; the `--prefix` install gives `ConfigError`.
- Probes: `probe_contact`, `probe_third`, P2-09 limit/rounding, `crest_walk`, `contact_spread` (results as above).

**Not run, and why:**
- The full suite and `test_dentition.py` / `test_audit_17_11.py` / `test_analysis.py` and the rest: lock contention. The stage's own logs show 903 passed pre-rebase; I re-added the counts.
- The slow dry run (about 37 min; the stage's log says 1 passed).
- `pip --user` (it would have touched the system Python's existing dental-ct install).
- 6e separately from 6f: they share commit aef97f5.

No new memory items.
