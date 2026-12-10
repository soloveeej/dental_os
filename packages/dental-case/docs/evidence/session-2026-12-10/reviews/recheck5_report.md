# RE-CHECK of phase 5 (agent, hand-back 09:16 05.12; it could not write REPORT.md - this is its report, condensed)
R5: 10 FIXED (03,04,06,08,09,10,11,12,17,20), 10 PARTLY (01,02,05,07,13,14,15,16,18,19). New: 1 crit, 4 major, 11 minor.
Scripts: /tmp/recheck5_scratch/work (h.py, page.py, privacy.py, eruption.py, ceph_rule.py, exp2.py, race.py,
race_pw.py, make_germ.py, brk.py); outputs /tmp/recheck5_scratch/out.
RC5-01 CRIT page prints held-back values with fdi under «значення, яких модуль не дав»: reasons awaiting_clinician
  (photo per-tooth), module_blocked numbering_withheld (germ: fdi=41 tooth:angulation_deg), mandible_state_not_habitual
  (Overjet/Overbite/U1_L1, photo occlusion.midline) carry `findings` ids -> viewer.js byResult/findingText draws them.
  Fix: those reasons give a count (no ids); page draws findings only for module_cannot; browser asserts + breakage.
RC5-02 MAJ lens from a newer case version drawn against the page's older doc (race.py: 2nd clinician sets CT aside
  between load and lens choice -> TypeError, pane empty). Fix: compare case_version, reload on mismatch; browser test.
RC5-03 MAJ eruption verdicts (structures.eruption.<fdi>.verdicts) via _verdicts(): states unchecked, results
  (status, winter, pell_gregory_depth) never read; depth value read as result -> draft item. Fix: _ct_verdicts,
  quantity eruption:verdict:<name>, contract rows, tests (unknown state, null result), breakages.
RC5-04 MAJ ceph rule results class_I/II/III/conflict (dental-ceph measure.py:2348-2354) dropped by lowercase
  CATEGORY (value_not_taken); "conflict" enters draft list. Fix: module's own values (contract list), decide how a
  classification enters the draft list (record).
RC5-05 MAJ not caught: lens placed by another result's registration; registration not placing said placing; B7
  inventory contradictions; "source without any finding" (none or not matched); findings table of marks as tooth;
  ceph norm comparison breakage changes nothing (rewrite); r18 decisions-tab style of lens entry (browser).
  Fix: inventory test on the fused phantom (ct_case: c1-c11, placed/not_registered, five scan visits); non-digit key
  test; source matching no finding test; rewrite ceph-norm breakage; assert decisions-tab style.
RC5-06 min O-16 module_blocks hard-coded [] (carry blocks; full case dental-seg:2 quality.flags.review=low_tooth_confidence).
RC5-07 min codes/words: month-name dates, names, grouped card numbers pass (landmark=..._30_November_2026,
  reason=seen_30_nov_2026_by_petrenko in CT verdict/limited/MRI, flag= in ceph, norm source «Petrenko clinic,
  checked Nov 30, 2026», «card 4111 1111 1111 1111»). Fix: screen code values and words with review.note_suspect.
RC5-08 min edentulous scan gives nothing in O-16 (rows 0, reasons []).
RC5-09 min «немає затверджених правил» while an approved verdict exists but is held (approved over shown only).
RC5-10 min ceph norm.population (24/42) and norm.note_uk (11/42) not carried.
RC5-11 min dental-ct bone.verdicts.thin_bone and teeth.<fdi>.verdicts never read.
RC5-12 min draft-list verdict items lack result/day/«не валідовано» (drawn with findingText alone).
RC5-13 min value_not_taken reported as not_provided_by_module (page «модуль значення не дав").
RC5-14 min QUESTION which ceph values are occlusal: Wits (functional occlusal plane), SNB, ANB, FMA, SN_GoGn... shown
  from a ceph whose mandible state is unknown.
RC5-15 min QUESTION dental-ct "missing 46" in a quadrant whose numbers it withholds (germ phantom) shown in inventory.
RC5-16 min page: identity "passed" (fixed already 08:40); decisions tab shows a withheld lens entry as green
  «застосовано»; /api/lenses failing without reload leaves the pane stale.
§4 docs claims: phase5.md §8, orthodontics.md (O-3,O-7,O-8,O-14 printed; O-1 rule; O-11 verdicts), decisions
  Д-146,148,151,152,153,157,159 + heading; requirements PLT-LENS-01 (recorded under instruction, user's approval
  pending), -02, -03, PLT-FIND-01; hazards H15, H05, H17.
Not checked by it: the 34 browser breakages; full suite; click-on-finding evidence (5.7) not built; link level (5.5)
  not shown in the lens.
