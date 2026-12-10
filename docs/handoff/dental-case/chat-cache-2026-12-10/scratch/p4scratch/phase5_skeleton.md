# Phase 5 — the lenses (skeleton, scratch; to become packages/dental-case/docs/phase5.md)

Order of work (proposal):
1. Facts (section 0): what each module gives today for the questions of the general orthodontic lens - from the
   adapters, the module schemas the platform holds, the modules' own fixtures (dental-ct analysis per tooth and its
   structures; dental-ceph's 42 measurements with norms and disabled interpretation rules; dental-seg 2.0 teeth,
   arch, occlusion (draft, mostly null until its phases 3-4); dental-photo parameters with CI95 and reliability;
   dental-tmj-mri joints; dental-face: no measurement in v1).
2. The finding record (brief 5.5) in case document 0.8.0: `findings`, built by the adapters from each accepted
   module result as the module gave it (no new measurement): entity (tooth by FDI instance, jaw, joint, face region,
   structure), quantity (the module's own key), value, unit, frame, uncertainty with its kind, source (module,
   version, schema, file sha256), source_status verbatim, display status (status_map), mode, validation state,
   days_from_anchor, link level, review, reason of absence (null reasons).
3. The lens framework: `dentalcase.lenses` - each lens a module with a spec (yaml) and a pure function of the case
   document; a lens error is caught and shown as the lens's own failure (brief 6: separate plugins; an error in one
   changes neither the model nor the others). Output: seen (findings with evidence), not assessed and why (data
   missing / module block / module cannot / norm not verified), draft problems (only module verdicts enabled by
   approved thresholds, deviations from norms the user verified, the user's own entries - else «немає затверджених
   правил»).
4. Lens 1: general orthodontics with the inventory of teeth across modalities (Р-5).
5. Then aligners, brackets, implantology + augmentation, prosthodontics, endodontics + restorative, the rest.

## Proposed decisions (to number from Д-140 after the gate's Д-138, Д-139)
- Approval of each lens spec: recorded as a decision under the standing instruction of 30.11 (brief 6 says the
  user approves; the instruction says answer as is best and record); the user may revise any time.
- The lens has no norm or threshold of its own: it shows a module's norm status as the module gives it, with the
  module's source and whether the module's threshold is confirmed (dental-ceph: threshold_confirmed false); the
  draft problem list holds only (a) module verdicts that a threshold the user approved enables, (b) deviations
  from norms the user verified, (c) the user's own entries - today none: «немає затверджених правил».
- Case document 0.8.0 `findings`: the unified record of brief 5.5, built by the builder from accepted results,
  values copied as given (no new measurement): entity, quantity (module key), value, unit, frame, uncertainty
  {kind: ci95 | sample_spread | none}, source {module, version, schema, sha256}, source_status verbatim, display
  status (status_map; unknown status stops the intake of the result), mode, validation state, days_from_anchor,
  link level, review, null reason.
- Lenses: `dentalcase.lenses`, each a spec file + a pure function of the stored case document; computed on
  request (server/page), never stored in the case document; a lens error is caught per lens and shown as that
  lens's failure (brief 6: separate plugins).
- Lens 1 general orthodontics: ceph (skeletal relation, growth type: measurements + the module's disabled rules),
  scans (arch, crowding, spacing, molar/canine relation, overjet/overbite, midlines: dental-seg gives null with
  reasons - «модуль цього ще не вміє»), CBCT (root position/inclination, bone thickness, dehiscence/fenestration
  - check what dental-ct writes, impacted teeth (eruption), transverse, airway), photo (smile/face parameters),
  face scan (no measurement v1), MRI (TMJ state); blocks for mixed dentition / under 18 stay blocks; the tooth
  inventory across modalities from the tooth map (phase 2).
