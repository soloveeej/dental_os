# Review of phase 5 (agent, 07:21 05.12) - 20 findings: 1 critical, 12 major, 7 minor (full text was in the hand-back)
R5-01 CRIT inventory (O-16) and O-12 show numbers that should be hidden: (a) no declarations (stage/age) -> П-6/П-11,
  4.6, PLT-H12; (b) dental-seg whole_result_blocked (deferred) teeth listed; (c) dental-ct numbering_withheld teeth
  listed; O-12 transverse:molar_inclination_deg not by_number. Fix: gate per study by registration.undeclared(),
  skip whole-blocked (module_blocked), drop numbering_withheld (module_blocked numbering_withheld=n); O-12 by_number.
R5-02 MAJ inventory merges teeth across modules by bare FDI (rows keyed by number; placed [] and identity not
  assessed: the full synthetic case joins two different people). Fix: rows per (result, number); join only through
  placed registrations; show placed / not placed.
R5-03 MAJ page never shows missing_not_assessed (missing_upper=out_of_fov) nor placed; O-16 «оцінено». Fix: render,
  O-16 reason + partly_seen when a jaw is not assessed; test + breakage (B1).
R5-04 MAJ lens entry stays applied when an unresolved contradiction withholds its results (5.6). Repro: ceph entry
  O-1, then declare 12 y -> age contradiction c1 withholds result; item state applied. Fix: own state (withheld) shown
  as a stop until resolved; test with a real contradiction + breakage.
R5-05 MAJ H15: ceph Overjet/Overbite (dental group, O-3) shown from a study whose mandible state is unknown; photo
  occlusion.midline.lower_to_upper_offset (O-7) ungated. Fix: gate occlusal quantities of every module.
R5-06 MAJ dental-ct limited values shown plain (bone thickness ray_limit = at least; airway truncated); tooth-level
  not_assessed reasons (bone: dependency:crest) dropped. [ALREADY FIXED in working tree by _ct_marks; add tests on
  research (ray_limit) and small_field (truncated) fixtures]
R5-07 MAJ dental-ceph: single_contour.range95 (11 of 42, e.g. Wits -1.40 [-4.05, 1.73]) dropped (uncertainty none);
  definition_verify (17/42), norm.verify, norm.reason, population, flags, z_range/deviation_range dropped; norm.source
  mangled by code() (Ukrainian qualifiers -> underscores, «звірити» lost); norm status as neutral tag without
  «поріг модуля не підтверджено». Fix: range95 uncertainty kind; codes; source as screened text; page words.
R5-08 MAJ dental-tmj-mri: side=L/R without «сторону не підтверджено» (approved term side_not_confirmed unused);
  rules_provisional_params (9) missing; aspect reasons (mri_screening_only) dropped; evidence (key slices) not
  carried; joint-level needs_review true while aspects show needs_review=false.
R5-09 MAJ dental-photo: undetermined_reason (VIEW_MISSING, LOW_CONFIDENCE, PARITY_UNDETERMINED) dropped; `confidence`
  = "Spread of the Monte-Carlo samples within the tolerance of the median ... not a calibrated probability" = brief's
  sample spread, dropped; the docs' claim "no module gives a sample spread" FALSE. Fix: reason as null code;
  confidence as sample_spread (schema kind); correct §8 and Д-141.
R5-10 MAJ no evidence field on the finding (5.5 «докази»; 5.7 click opens evidence); lens pane has no reportButtons.
R5-11 MAJ a module file whose finding strings break the case schema stops the whole build (CaseError): verdict state
  'disabled/pending', transverse key 99 (fdi > 88), verdict name 'dehiscence=x'. Fix: validate each finding against
  $defs.finding in the adapter and refuse; validate transverse keys; tests with these three files.
R5-12 MAJ O-12 drops dental-ct transverse `upper_minus_lower_<level>_mm`; a jaw dental-ct leaves out (no first molars,
  structures.py:484-487) gives no finding/reason; O-12 «оцінено» from the upper jaw alone.
R5-13 MAJ controls without tests (reviewer's breakages NOT CAUGHT): B1 inventory missing_not_assessed dropped; B2
  joint needs_review dropped; B3 photo laterality dropped; B4 check_safe returns []; B5 CT tooth-level limited codes
  dropped; B6 photo value's fdi dropped; B7 inventory contradictions dropped; B8 seg CI taken for a value not given;
  page P1 withheld day written as a day; P2 inventory contradictions not shown; P3 partial module blocks not shown.
R5-14 MIN rules none_approved hard-coded; Д-143 source 1 not implemented; test asserts the opposite of §3; unknown CT
  verdict states shown verbatim instead of stopping intake (5.5); PLT-H17 cites a contract that does not exist.
R5-15 MIN privacy: month-name date, name, 16-digit number reach finding values/codes and the page (case doc holds
  'seen_30_Nov_2026_by_Petrenko', 'source=Petrenko_clinic__checked_Nov_30__2026', 4111111111111111); CLI output
  none. Fix: categories only ^[a-z][a-z0-9_]{0,40}$, reuse review.note_suspect; correct PLT-FIND-01.
R5-16 MIN verdict result taken whatever its state; dict/list result -> "given" (empty vs three fenestrations alike);
  an enabled verdict's own not_assessed reason replaced by verdict=enabled.
R5-17 MIN supernumerary tooth without FDI silently absent from the inventory (scan_upper_mixed: fdi None, code 211,
  nearest_fdi 11).
R5-18 MIN page/wording: (1) decisions tab styles «запис» as a stop; (2) lens-entry evidence recorded at page load
  (/api/lenses fetched before a lens is chosen); (3) awaiting_clinician codes say clinical_input.age.<k> (field is
  age_at_study); (4) a CBCT whose run went stale after a new declaration shown as «бракує даних»; (5) «не валідовано»
  per result/pane, not beside each value; (6) raw float noise z=7.105427357601002e-15; (7) stale lens entry not in
  the queue.
R5-19 MIN doc claims that do not hold (§8, Д-141, orthodontics.md O-1/O-15/O-16, requirements PLT-LENS-03, PLT-INV-01,
  PLT-FIND-01, hazards PLT-H17, H02/H04/H05/H06/H13/H14/H15 not updated; STATUS/decisions unchanged).
R5-20 MIN ceph soft_tissue group (4 measurements) in no question and nothing says so.
Sound per the reviewer: value gates (ceph ok, seg measured/estimated, photo determined, MRI assessed); nothing renamed
into a probability; withheld/blocked results give no finding in O-1..O-15; withheld date not said; undated shows
«дата невідома»; isolation; no markup injection; glossary words; lens_entry (roles, note, subject, basis, stale,
revocable), /api/evidence refuses it, /api/lenses view_case + logged; ЗК-24 holds; copy restored.
Reviewer's scripts: /tmp/review5_scratch/ (r_*.py, my_breakages.py, page_breakage.py, work/).
