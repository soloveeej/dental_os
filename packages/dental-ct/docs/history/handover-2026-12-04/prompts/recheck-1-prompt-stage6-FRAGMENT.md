Recheck of your review of dental-ct stage 6 (audit of 17.11.2026: P1-11, P3-05, P2-02, P2-03, P2-04, P2-05, P2-09,
P3-04) - the fixes for your findings B1, S1-S4, M1-M7.

You reviewed `wip/dental-ct-stage6` at f7da4dd. The fixes are on the same branch (worktree /home/claude/wt_s6), on
top of f7da4dd: `git -C /home/claude/wt_s6 log --oneline f7da4dd..HEAD` lists them, `git -C /home/claude/wt_s6 diff
f7da4dd..HEAD -- packages/dental-ct` is the change. The branch stays at 42d8290 during your recheck (the stages 2-5 fixes are merged into it only
afterwards). Your report is saved as the stage's evidence
(/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/report.md).

What to read first: the gate record `packages/dental-ct/docs/reviews/2026-11-25-audit-stage6.md` - section
"Незалежний огляд" has one row per finding of yours with what was done; "Мутанти раунду 2" the author's mutants of the
fixes (script and log: .../scratchpad/audit/mut6e/); "Прогони" the runs; "Відкрите після етапу" what is left and why.

Please check, read-only as before:
1. Each of B1, S1-S4, M1-M7: right, complete, pinned by a test (name it)? In particular:
   - B1: `structures.tad_sites` - a pair whose contact-to-crest is not determined gets no inter-radicular distance and
     no suitability, each with `dependency:contact_to_crest_mm`, the verdict's record kept;
     `tests/test_audit_17_11_places.py::test_tad_depths_need_the_crest`.
   - S1: `teeth.lowest_place` - the place of a tie is the row farthest along the measuring direction (half a voxel),
     its mean; given the jaw's frame, of separate pieces in that row the mesial one (smallest |arc position|), then
     the buccal one. The contact uses it along the walk's direction without the frame (the whole lowest row);
     `relation_to` along the tooth's axis and root proximity along the pair's axis, with the frame. A contact point
     inside another tooth -> `other_tooth_between`. Your probes are tests now (`test_audit_17_11_places.py`). Is the
     rule mirror-invariant (the frame's arc and offset), does a tilted measuring direction pick a sensible row, can the
     mesial choice pick a piece that is not a root's (the canal's ties), is "the whole lowest row" right for a contact
     with a buccal and a lingual piece at one height?
   - M4 (with S1): the walk keeps the occlusal normal (v0, phase 1 M56); a walk that never leaves a tooth before the
     bone, or enters one again, is `walk_in_root` (on the test phantom 13-12 and 22-23, 14.8 mm before - inside the
     canine). Is the guard right (the crowns at the start, the interpolated membership, another tooth than the
     pair's), and is it honest to leave the direction (occlusal normal vs the pair's axis) as an open method question
     rather than change it?
   - S2: the mirror tests' scope stated; restorations, inventory, frames (the patient's left stays +x; the arch's b
     changes sign), the dentition and orientation records and the flags (code, severity, tooth, pair) compared; the
     whole set with every parameter approved too. Would your X1 and X3 now be caught or stated? Note: that new test
     (`test_restorations_inventory_frames_qa_and_flags_are_the_mirror_s`) failed on its own comparisons until 1e7586e -
     three tooth numbers (`touches_teeth`) were taken for a point and reflected, and a pair's flag was compared by the
     tooth it names, which is the pair's first in arch order (the distal tooth on the patient's right, the mesial one
     on the left; of a midline pair neither could be the mirror's). Now the teeth are a tuple and a pair's flag is
     compared by its pair; the convention is left in the record's "Відкрите". Is that right, or should the code name a
     side-independent tooth (and which, for 31-41)? My mutants S2a (your X3) and S2b (a pair's flag with its first
     tooth twice as the pair) are in round 2.
   - S3: the registered minima and scopes (new keys of `periapical_rule`, `bone_cross_section`, `bone_profile`,
     `tooth_sampling`, `cej_enamel_rule`, `structure_sampling`, `fov_padding`; new records `tooth_scope`,
     `numbering_order_scope`, `orientation_ap_teeth` - start values v0's, `pending`/`verify`), the -1000 copies, the
     integer check of `anonymize._to_storage_type` (every slice) and `cli._refuse_dicom` (every file until a DICOM
     one), TRIVIAL without 100 and 1000, and the new test rule (slices, arithmetic operands other than 0, +-1 and 2,
     class bodies over every module but the exempt ones). Run your AST pass again: what decides a result and is still a
     literal or behind an untrue marker? Is exempting 2 in arithmetic acceptable? Your R5 (a listed class constant's
     value changed) still passes by design - the value is recorded in model.json; agree? Since my round-2 mutant S3b
     (`k = 3` for a registered corner) survived, the rule also reads an integer given to a name inside a function
