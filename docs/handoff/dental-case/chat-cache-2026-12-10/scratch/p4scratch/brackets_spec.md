# Lens specification — brackets: the diagnostic inputs of a fixed appliance

One page, before code (brief 6; `docs/phase5.md`, section 10). Recorded as decision Д-196 under the user's standing
instruction of 2026-11-30; the user may change any line. Brief 6: «Брекети. Опорні точки й осі коронок для
позиціонування, паралельність і близькість коренів, опора й місця для мінігвинтів, межі кістки для торку й
розширення». The lens gives these as the modules give them: it places no bracket, chooses no slot, prescription, torque
or wire, no mini-screw site and no movement, and recommends no treatment; it measures nothing and compares nothing with
a number of its own. A point or an axis - a crown's landmark, its frame, a crown tip - is said as given or not, with the
module's marks on it: its coordinates are a planner's input, not a value a clinician reads. Its draft problem list
holds what `docs/phase5.md`, section 3 allows - today «немає затверджених правил». Its layers of the scene: the teeth
with their roots, the bone.

«Опора» is read as the anchorage the brief names beside the mini-screws: the sites between the roots, which dental-ct
measures. A site outside the alveolar process (the palate, the buccal shelf, the infrazygomatic crest) no module
measures: not in v1, said so.

| No. | Question (brief 6) | Findings that answer it (module: its keys) | Not assessed when | Norm and its source |
| --- | --- | --- | --- | --- |
| B-1 | Crowns' reference points and axes for positioning | dental-seg, per tooth: whether its crown frame, its crown axis and its cervical zenith are given (`frame`, `long_axis_crown`, `zenith`: `requires_landmarks` in this version), its landmarks - each by its family (the facial axis point, a cusp, an incisal edge's middle, a marginal ridge…), whether its position is given, its provenance; the list is empty with no reason in its code and example, which says no absence and is shown as no value (request ЗК-28) -, each with the flags it puts on the tooth; dental-ct, per tooth in the CBCT's frame: whether its axis and its crown tip are given, and its angulation, inclination and tilt as it measures them (O-8's findings) | no scan or no CBCT of the jaw, or no result of its module; the study's stage or age not declared; the result withheld or blocked; a number dental-ct withholds; the module's own null reasons | none |
| B-2 | Root parallelism and proximity | dental-ct, per pair of neighbouring teeth: the difference of the two axes' mesio-distal angles (`pairs.parallelism`, `md_angle_difference_deg`: its own sign, + = the roots diverge apically), the smallest distance between the two roots below their crest and its height above the apices (`pairs.root_proximity`, `min_root_distance_mm`, `at_height_above_apex_mm`: not determined below its resolution, the pair then marked `suspicion: possible_contact`), its verdict `proximity` as it stands | no CBCT, or no analysis; the result withheld or blocked; the study's stage or age not declared; a pair with a number dental-ct withholds; dental-ct's own reasons | dental-ct's parameters, pending (`root_proximity_attention_mm`, `root_proximity_critical_mm`) |
| B-3 | Anchorage and sites for mini-screws | dental-ct, per pair of neighbouring teeth of its scope (`structures.tad_sites`): the distance between the roots at each of its levels below the crest (`inter_radicular_mm.<level>`, each with its own marks; the site marked `suspicion: possible_contact` where a level is below the resolution), its verdict `suitability` as it stands; a site outside the alveolar process: not in v1 | as B-2; a level whose crest dental-ct did not find (`dependency:contact_to_crest_mm`) or where it found too little root (`dependency:roots_at_level`) | dental-ct's, pending (`tad_min_space_mm`, `tad_borderline_mm`, `tad_suitability_levels_mm`) |
| B-4 | Bone limits for torque and expansion | dental-ct, per tooth: the bone's thickness below the crest and at the apex, buccal and lingual (O-9's findings), the dehiscence and fenestration values and verdicts (O-10's), the envelope in the CBCT's frame per side and level (`bone.envelope`: not assessed until its margin is approved and the tooth reviewed); per jaw its transverse table (O-12's) | as B-2 | dental-ct's, pending (`envelope_margin_mm`, `thin_bone_flag_mm` and the others of O-9, O-10, O-12) |

Everywhere, as lenses 1 and 2: a value shown carries its module's words, its review state, its study's day and link
level and «не валідовано — не для клінічних рішень»; a block of a module stays a block; a value held back is counted,
never shown; a tooth, or a pair of teeth, is shown by its numbers only with the declarations of its study and never by
a number dental-ct withholds. One lens is shown at a time: an entry is taken only on the lens shown to that person.
