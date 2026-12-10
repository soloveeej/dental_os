
## 9. Lens 2 — aligners: the diagnostic inputs of `dental-plan` (as built, 2026-12-05; Д-177…Д-179)

Its one-page specification is `docs/lenses/aligners.md` (recorded before code, Д-177). What it took to build:

- **The facts** (the modules' fixtures and the real dental-ct's files on the phantoms): dental-seg gives per tooth its
  crown mesh (a file reference with its sha256), null closed crown and surfaces (`not_implemented_in_this_version`),
  null frame, crown axis and zenith (`requires_landmarks`), its gingival margin, restoration and eruption, the objects
  on it (`objects[].attached_to_teeth`: its instance ids) and its contacts - an empty list with no reason (ЗК-24).
  dental-ct's analysis gives per pair of neighbouring teeth (`pairs.interdental`) the gap between the crowns where it
  sees one (`contact_gap_mm`, else not assessed `below_resolution` with its pending resolution limit), its rounded
  twin `space_mm`, the contact's height above the crest (`contact_to_crest_mm`, not assessed `no_contact` where there
  is a gap) and its verdict `papilla_risk` (disabled, pending). Its planner file in a scan's frame
  (`cbct_planner_scan_frame`, one per fused scan visit) gives per tooth its root, crown and tooth meshes, apex and
  apices, axis, CEJ, crown tip, root length, number of roots, centre of resistance (limited until its root fraction is
  approved - and absent, with no reason, where the crest was not found: ЗК-25), its envelope (null until its margin is
  approved, or `dependency:crest`) and its registration's limit (`handedness_undetermined` where the handedness of the
  scan is not determined); the teeth of a jaw with no scan, or whose number the analysis withholds, only in its table
  of what it did not assess. Its planner file in the CBCT's frame (`cbct_planner_lps`, LPS) holds the same points with
  angulation, inclination and crest, and no meshes: not read by this lens (A-3 asks for the scan's frame).
- **The finding record** (case document 0.9.0, Д-178): a pair of teeth (`tooth_pair`, `fdi` and `fdi2`, its module's
  namespace); the rows of `findings.yaml` for the three sources above (dental-seg's listed values from its own schema);
  a point said as given or not, its coordinates never a value; the registration's limit with every value of its tooth.
- **The lens** (`lenses/aligners.yaml`): A-1 dental-seg's crown per tooth; A-2 dental-ct's interdental table and
  dental-seg's contacts; A-3 and A-4 the planner file, each value only where the scan's jaw it rests on is placed on
  the patient frame (`needs_link`; `link_not_ready` otherwise, counted, with the link's reasons) - with the shipped
  parameters every pair waits for the clinician, so A-3 and A-4 wait until the clinician confirms a pair -; A-5 never
  (`not_in_v1`: the target state is not in the case). The framework's gates hold a pair of teeth as a tooth (the
  declarations, the numbers dental-ct withholds - a planner file's by its study's analysis's). One lens's failure
  leaves the other shown.
- **The page**: the lens is offered beside the first; a pair of teeth is written `fdi=17-16`; a question's values in
  a scan's frame name the links they rest on, each with its level.
