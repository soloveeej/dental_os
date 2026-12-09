# Stage 6 fixes after its review (review6/report.md) - plan and state

Base: wt_s6 `wip/dental-ct-stage6` at f7da4dd (on stage 5's 16dada3; stage 5 is now 07f8e8b+ -> rebase later).

## Decisions
- S1 contact place: Tarnow's lower edge per the spec (phase1-coverage M56 + row 7 of 7.1: "від нижнього краю
  контактного пункту до гребеня"; v0's walk along the occlusal normal kept - the spec records it). Place of a tie:
  the lowest row along the measuring direction (half a voxel band); relation_to / root proximity: lowest row along
  the tooth / pair axis, several separate pieces there -> the mesial-most piece by the jaw frame's arc (|s| smaller),
  then the buccal one; the frame passed in. Contact point inside another tooth -> new reason `other_tooth_between`
  (contact gap, space, contact-to-crest, papilla not assessed).
- B1: TAD sites without a determined contact-to-crest: every level and suitability not assessed,
  `dependency:contact_to_crest_mm` (verdict record kept, as thin bone).
- M4: crest_not_found split: walk entering one of the pair's teeth before bone -> `walk_meets_root`?; no bone within
  walk_mm -> `crest_not_found` (text: "within <walk_mm> mm").  (decide after probing the phantom)
- M3: papilla not assessed keeps `verdicts.papilla_risk` (set_verdict None, then set_na).

## Items
- [ ] B1 tad_sites dependency + test on 14-13, 37-38, 23-24 (phantom)
- [ ] S1 lower edge / pieces + probes as tests (one area, two contacts at different depths, two-rooted molar to
      canal, retained tooth between)
- [ ] S2 metamorphic: docstring scope (mirror only, analysis only; translation/rotation/voxel step/slice order open);
      README/traceability claims; compare restorations, inventory, frames, qa, flags; mirror with approved params
- [ ] S3 numbers: findings.py:197, bone.py:197, structures.py:394, :499, teeth.py:170/175/217, bone.py:86/98,
      FDI scopes postprocess.py:453/461, structures.py:379, preprocess.py:302-303; anonymize.py:241, cli.py:389;
      -1000 copies datasets.py:507, predict.py:149 -> default_reference(P); TRIVIAL drop 100.0/1000.0; walk class
      bodies (trainers.py:71 default_epochs); ints in slices/count args/arithmetic; notes of 6 integer keys
- [ ] S4 P2-09 floor = max(floor_mm, device_phantom_mm) (+ rounding note) + test
- [ ] M1 configs located via importlib.metadata (prefix/user installs) + K1 test (source tree first)
- [ ] M2 traceability: test vs module-level mention; test of what the script finds (T1); evidence at landing
- [ ] M3 enamel vote reason test; trainer settings record on resume (_load_state); canal island pending reason;
      papilla verdict record
- [ ] M4 crest_not_found causes; record text (v0 14-13 had 6.7 mm)
- [ ] M5 slabs test: second patch size (S5), docstring; over-pinning S4 noted; dry-run comparison open
- [ ] M6 order dependence list in the record (fusion.py:621, postprocess.py:115/136/297, bone.py:127, midline canal)
- [ ] M7 README 903 on pre-rebase faf9847; "26 markers" count (reviewer: 15)
- [ ] outputs comparison 16dada3 vs new tip (only intended keys differ)
- [ ] mutants round (author) for all the above; full suite; dry run; recheck by aa3c94698423d42c0
