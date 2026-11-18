# Requirements map (Phase 1 status, 1.11.2026)

Generated from `docs/phase0/tools/reqdata.py` by `build_docs.py`; do not edit by hand. The CSV next to this file has every column (test, data, notes).

**204 requirements**: 167 from §2–§5 and §1/§7–§10 (NFR), 37 edge-case rows (§6). Safety-relevant (S): 85; privacy/licence (P): 7. Priority: MVP 141, deferrable 63.

Status: assumed 1, blocked 1, by_design 1, done 15, no_data 32, open 115, partial 23, v1 16. Phase: P0 1, P1 57, P2 54, P3 37, P4 33, P5 16, P6 1, P7 5.

Status legend: **v1** exists in aligner-seg (checked against the archive in Phase 1 where a note starts with 'P1:'); **done** built in Phase 1, its test passes (the note cites it); **partial** built, but the acceptance still needs data, a pod run or an answer (named in the note); **open** to build, test defined; **assumed** contains a non-safety assumption awaiting an answer; **blocked** waits for the archive, data or an answer (for safety-relevant rows nothing is assumed meanwhile); **no_data** no test data yet, stays unscored; **by_design** output is null/estimated by design.

Phase 1 statuses are an overlay on the Phase 0 rows (`P1` in reqdata.py). Acceptance IDs T-xx are in `docs/thresholds.md`; D-xx/U-xx in `docs/decisions.md`; Q/C questions in `docs/phase0/PHASE0_REPORT_uk.md`; A1 = the code archive.

## Inherited conventions (§2)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| CONV-01 | 1 | MVP | S | Canonical arch frame: +z occlusal, +y anterior, origin at the arch centroid; 16 positional classes per arch mapped to FDI with the jaw, so one model serves both jaws. | unit tests pass | synthetic | v1 | A1 |
| CONV-02 | 1 | MVP | S | Side-to-quadrant table per jaw established from labelled scans (sign of canonical x of 11 vs 21 and 31 vs 41), written into docs/conventions.md and unit-tested; never derived from the prompt or from code comments alone. | 100 % of checked scans agree with the table; disagreements listed | available | done | A1, Q4 |
| CONV-03 | 1 | MVP | S | A jaw-label swap maps quadrants 1<->3 and 2<->4 through the production mapping function; the jaw-swap test exercises that function, not a copy of the table. | pass | synthetic | partial | CONV-02 |
| CONV-04 | 1 | MVP | S | A run-time jaw label that contradicts the geometry raises a flag (jaw_label_conflict); never a silent remap. | 0 silent remaps (EC-24) | synthetic | partial | IN-23 |
| CONV-05 | 1 | MVP | S | Lower-jaw orientation failures (44 of 1800 Teeth3DS+ scans failed side/order checks, 41 lower; excluded Poseidon3D lower jaws) investigated scan by scan; fixed only by heuristic changes, never by a global sign flip; the list stays in the risk register until closed. | every listed scan fixed or flagged orientation_uncertain | available | partial | A1 |
| CONV-06 | 1 | MVP | S | Code 99 (removable prostheses, healing abutments, scan bodies): IGNORE in training, accepted by collect, skipped by evaluate.score_scan; fixed crowns and bridges carry position numbers; teeth under clasps keep their numbers. | pass | partial | v1 | A1 |
| CONV-07 | 1 | MVP |  | v1 JSON compatibility: labels and instances per vertex, face_labels, meta.status, tag deferred; unreviewed auto labels never train without --include-unreviewed. | identical v1 view after round-trip | available | v1 | C1, C2, C3 |
| CONV-08 | 1 | MVP | P | Clinic pipeline compatibility (anonymize -> prelabel -> select -> pack -> labeler -> collect -> preprocess/split/train); card number used only inside the clinic; visits <ID>_upper, <ID>_upper2; ids.csv (shared with dental-ct and dental-ceph; 6 columns, a 7th anchor_date since G-36) never leaves the clinic. | smoke passes | available | v1 | A1 |
| CONV-09 | 1 | MVP |  | teeth3ds_v1.pt and main_v1.pt frozen as baselines; ModelChooser choice preserved; Viterbi numbering check flag-only by default. | within T-REPRO | available | done | A1 |
| CONV-10 | 1 | MVP |  | dental-ct fusion (RANSAC on same-numbered tooth triplets -> point-to-plane ICP -> per-tooth ICP, control > 0.3 mm) runs unchanged on the v1 view of dental-seg output. | same fusion result as the v1 path | partial | partial | Q5 |
| CONV-11 | 1 | MVP | S | Unchecked model output never trains as a human label: collect downgrades to auto any file with status labeled whose edited_vertices = 0 and active time is below a threshold set from the calibration batch; labeler 1.2 keeps status auto until the technician sets a status explicitly. | 0 unchecked model labels in training manifests | synthetic | partial | D-02, C9 |

## Input specification (§3)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| IN-01 | 1 | MVP |  | STL binary and ASCII; weld coincident vertices into a vertex array and keep vertex_map back to the raw corners. | round-trip exact | synthetic | partial | D-07 |
| IN-02 | 1 | MVP |  | PLY ASCII/binary with optional colours and normals; vertex order preserved (index identity with the labeler). | round-trip exact | available | v1 | D-07 |
| IN-03 | 1 | MVP |  | OBJ with optional MTL/texture; vertices without faces kept; own parser preserves file vertex order. | labels align with file order | available | v1 |  |
| IN-04 | 7 | DEF |  | 3MF input (optional). | round-trip | synthetic | open |  |
| IN-05 | 1 | MVP |  | ZIP exports from scanner software read without unpacking (__MACOSX skipped). | pass | synthetic | v1 |  |
| IN-06 | 1 | MVP | S | Units: mm, um and m are read from the size against the dental dimensions of §3 (a full or partial arch, a crown); cm and inch are never taken from the size, only when the user states the unit (flag units_declared, a separate scale factor) or the file names it (3MF, once read); otherwise the scan is refused with the size read as cm and as inch side by side (G-20, D-75). Every rescale flagged (rescaled_units). | um and m 100 % recovered; cm and inch 100 % refused unless stated; never a wrong unit (T-13) | synthetic | done |  |
| IN-07 | 1 | MVP |  | Meshes of 20 000 to 2 000 000 faces accepted; outside the range the scan is refused with flag face_count_out_of_range. | pass | synthetic | done | D-13 |
| IN-08 | 1 | MVP | S | Repairs, hole filling and decimation run on a working copy; every result is projected back to the original face indices and vertex array; added geometry is reported separately, never inside original-index arrays. | exact index identity | synthetic | partial |  |
| IN-09 | 2 | DEF |  | Per-source test slices: Primescan/Omnicam, TRIOS 3/4/5, iTero (software-processed), Medit, Carestream/Dexis, Planmeca, Shining 3D; lab scanners; plaster and impression scans; CBCT-derived crowns. | no slice below T-01 slice floor (n >= 20); smaller slices indicative | partial | no_data | Q4, Q5 |
| IN-10 | 1 | MVP |  | Scene classification (open scan \| closed model with base \| impression \| both arches \| partial \| edentulous \| software-processed) drives ModelChooser and which modules run. | report in P1; scene rows of §6 gate in P2/P4 | partial | partial |  |
| IN-11 | 1 | MVP | S | Repair then log: duplicate vertices, degenerate/duplicate faces, non-manifold edges, holes, several components (keep the arch, flag the rest), flipped normals, self-intersections, noise and double surfaces, floating artefacts, density extremes; dropped or ignored geometry listed in the QA report. | EC-23 | synthetic | partial |  |
| IN-12 | 1 | MVP | S | Canonical frame from at least two independent cues that must agree (open scans: consistent-normal sum + a normal-independent cue; closed models: roughness), crown-tip plane, sagittal axis by mirror symmetry, anterior end where the arch crosses it (fallback: transverse spread). | T-13 | available | v1 | A1 |
| IN-13 | 1 | MVP | S | When cues disagree: segment in every candidate pose, keep the most plausible; if no pose is clearly better, emit orientation_uncertain and defer. | 0 silent wrong poses on the synthetic set | synthetic | partial |  |
| IN-14 | 1 | MVP | S | Rotation block of every transform has determinant +1; any rescale recorded as its own factor. | pass | synthetic | done |  |
| IN-15 | 1 | MVP | S | Left/right follows from the anterior and occlusal directions plus the CONV-02 table; never from crown widths. | pass | synthetic | open | CONV-02 |
| IN-16 | 1 | MVP | S | Mirrored input handled by equivariance: a reflected arch gets reflected numbering. | 100 % equivariant numbering (T-13) | synthetic | open | CONV-02 |
| IN-17 | 1 | MVP | S | Mirroring detected only from cross-references available at ingest: determinants of transforms the system applies, file metadata, a supplied dental chart (restoration or missing tooth on the other side). | detections listed; no claim from the arch alone | synthetic | open |  |
| IN-18 | 3 | MVP | S | Mirroring cross-checked against the same patient's previous scan. | mirrored member flagged | partial | open |  |
| IN-19 | 3 | MVP | S | IOS-CBCT fusion residual above the fusion control flags possibly_mirrored. | every mirrored copy flagged | unlabelled | open | Q5 |
| IN-20 | 2 | MVP | S | Crown chirality (e.g. the oblique ridge of upper molars) used as an orientation check; disagreement with the assigned side raises a flag. | flag on every flipped copy | synthetic | open |  |
| IN-21 | 1 | MVP |  | The 4x4 transform to canonical and its inverse stored with every output. | pass | synthetic | done |  |
| IN-22 | 1 | MVP |  | Optional metadata used when present, never required: jaw, age or dentition stage, dental chart or missing teeth, scanner and software version, scan date and visit index, pre/post role, bite transform, CBCT pairing via ids.csv, software processing. | pipeline runs with none of them | synthetic | partial | IN-25 |
| IN-23 | 1 | MVP | S | Jaw inferred from crown-width tables when not given; threshold calibrated on sets with known jaw. | inference only above the calibrated threshold, otherwise flag | available | v1 | A1 |
| IN-24 | 2 | MVP | S | A supplied dental chart is a prior for numbering, never an override; disagreement with the geometry is a flag. | every contradiction flagged; numbering unchanged by the chart | synthetic | open |  |
| IN-25 | 1 | MVP | P | Filenames and embedded metadata treated as identifiers: no raw filenames, card numbers or dates in logs, reports, model artefacts or previews that leave the clinic. | 0 findings (DoD privacy check) | n/a | partial | D-06 |
| IN-26 | 4 | MVP |  | Buccal bite scan accepted as a registration source: it yields the inter-arch transform and is never segmented as an arch. | transform residual reported; never a tooth instance | none | open | Q11 |

## Output specification (§4)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| OUT-01 | 1 | MVP |  | One versioned JSON per scan (dental-seg/2.0), backward-compatible: labels, instances, face_labels, meta.status and meta.prosthesis_code keep their v1 meaning. | pass | synthetic | done | D-01, D-02, D-03 |
| OUT-02 | 1 | MVP |  | JSON Schema file and a reference parser published with the code. | pass | synthetic | done |  |
| OUT-03 | 1 | MVP |  | Every field is present or explicitly null with a reason; never missing. | pass on all examples; negative examples rejected | synthetic | done | D-05 |
| OUT-04 | 1 | MVP |  | labels per vertex (welded for STL, with vertex_map) and face_labels per original face. | pass | synthetic | partial | D-07 |
| OUT-05 | 1 | MVP | S | Integer codes: 0 gingiva; valid FDI only (11-18, 21-28, 31-38, 41-48, 51-55, 61-65, 71-75, 81-85); 99 object umbrella; 100 base, 101 palate, 102 soft_tissue, 103 artifact, 104 torus_exostosis; 255 unknown; supernumerary 200 + nearest permanent position (211-248; beside a primary tooth the permanent position of that site). | invalid codes rejected | synthetic | done |  |
| OUT-06 | 1 | MVP |  | v1 down-mapping published: 100-102 and 104 -> 0; 103 and 255 -> 99; 2xx -> 99; base handling confirmed against what main_v1 training used. | pass | available | done | A1 |
| OUT-07 | 2 | MVP |  | Per-vertex probability of the assigned class and a per-vertex uncertain mask; the mask is IGNORE only for pseudo-labels; human-reviewed labels are never masked by model output. | pass | synthetic | open |  |
| OUT-08 | 2 | MVP |  | Tooth record: code/fdi, position (1-16), calibrated confidence, vertex and face membership, centroid, oriented bounding box, crown mesh in original coordinates. | pass | available | open | D-01, D-09, D-10 |
| OUT-09 | 3 | MVP |  | Optional closed crown capped at the gingival margin for downstream collision checks. | watertight on every reviewed test tooth | available | open |  |
| OUT-10 | 3 | MVP |  | Mesiodistal width = maximum contact-point diameter parallel to the occlusal plane (not a bounding-box width); crown height. | T-11 widths | restricted | open | Q4 |
| OUT-11 | 2 | MVP |  | Orthogonal status fields: dentition (derived from the code), eruption (erupted \| partially_erupted \| unerupted_visible), restoration (13 values), supernumerary (bool). | per specialty row | partial | open |  |
| OUT-12 | 3 | MVP | S | Tooth-local frame: origin at the crown centroid; z occlusal (same sense as arch +z); y facial; x = y x z (right-handed). | pass | synthetic | open | OUT-15 |
| OUT-13 | 1 | MVP | S | mesial_direction derived from the FDI quadrant, never estimated: +x mesial in quadrants 1, 3, 5, 7; distal in 2, 4, 6, 8; unit test on one tooth per quadrant. | pass | synthetic | done |  |
| OUT-14 | 3 | MVP | S | Movements and rotations in tooth frames converted to anatomical terms (mesial/distal, buccal/lingual, intrusion/extrusion, tip, torque, rotation) with the mesial_direction sign; raw components never reported without the convention. | signs correct in all quadrants | synthetic | open | OUT-13, D-24, C10 |
| OUT-15 | 1 | MVP | S | If aligner-seg already defines tooth frames: keep, check for the chirality trap, document differences; otherwise the §4 definition is normative in docs/conventions.md with a drawing. | decision recorded | n/a | open | A1 |
| OUT-16 | 3 | DEF |  | Per-tooth surface partition: occlusal/incisal, facial, lingual, mesial, distal (using mesial_direction). | report; threshold set in P3 | none | no_data |  |
| OUT-17 | 2 | MVP |  | Gingival-margin polyline per tooth, ordered, closed when the margin is fully visible. | T-04, T-05 | partial | open |  |
| OUT-18 | 3 | MVP |  | Interproximal contact segments with each neighbour; gingival zenith. | T-08 | available | open |  |
| OUT-19 | 4 | DEF | S | Prepared tooth: margin as an ordered curve with segments tagged visible \| obscured \| interpolated, insertion axis, undercut map, reduction map against the antagonist when a bite exists. | T-09 | none | no_data | Q7 |
| OUT-20 | 3 | MVP |  | Landmarks per tooth with confidence and measured \| estimated: 3DTeethLand families (mesial, distal, inner, outer, FA, variable named cusps) + incisal-edge midpoint, central fossa, mesial/distal marginal ridges, cervical point at the zenith, crown long-axis estimate (flagged crown-based). | T-08 | partial | open | D-21 |
| OUT-21 | 2 | MVP |  | Orthodontic objects (bracket, wire, band, button, attachment, bonded_retainer, tad, fixed_appliance subtypes) as instances with faces and bbox, axis for TADs; tooth identity under hardware kept on the tooth; temporary crown is a tooth with restoration = temporary_crown. | T-10 | synthetic | no_data | D-20 |
| OUT-22 | 4 | DEF |  | Prosthetic objects (scan_body, healing_abutment, implant_abutment, removable_prosthesis, removable_appliance, retraction_cord, bite_material) with axis for scan bodies and abutments. | T-10 | partial | open |  |
| OUT-23 | 3 | MVP |  | Every arch and occlusion metric ships with a one-line measurement definition by named landmarks in a published protocol (docs/measurement-protocol.md). | every metric in the schema has a definition id | n/a | open |  |
| OUT-24 | 3 | MVP |  | Occlusal plane: functional (least squares through posterior buccal cusp tips) by default; anatomical (all cusp tips and incisal edges) as a named variant. | angle error report; T-11 | synthetic | open |  |
| OUT-25 | 3 | MVP |  | Arch curve through FA points; dental midline at the central incisors' contact point. | T-11 | none | open |  |
| OUT-26 | 3 | MVP |  | Arch widths intercanine (cusp tips), interpremolar (buccal cusp tips of first premolars), intermolar (mesio-buccal cusp tips of first molars), each named with its landmark; arch depth and perimeter; sum of mesiodistal widths. | T-11 | none | open |  |
| OUT-27 | 3 | MVP |  | Space analysis (arch-length discrepancy per segment); crowding/spacing in mm; Little's irregularity index. | T-11 | none | open |  |
| OUT-28 | 3 | MVP |  | Curve of Spee (lower): per side, largest perpendicular distance from a premolar or molar buccal cusp tip to the plane through the lower central incisors' incisal midpoint and the disto-buccal cusp tips of the most distal fully erupted molars on both sides; report left, right, mean and the molars used; never against the functional plane. | T-11 | synthetic | open |  |
| OUT-29 | 3 | DEF |  | Curve of Wilson. | to define | none | assumed | D-19 |
| OUT-30 | 3 | MVP | S | Per-tooth rotation, angulation (tip) and inclination (torque) relative to the arch curve and occlusal plane (crown-based, Andrews' three angles), with signs in anatomical terms. | sign correct in all quadrants; T-11 | synthetic | open | OUT-13, D-24, C10 |
| OUT-31 | 3 | MVP |  | Symmetry as left-right landmark distances to the midsagittal axis. | report | synthetic | open |  |
| OUT-32 | 3 | DEF |  | Leeway-space inputs in mixed dentition. | report | none | no_data | PED-07 |
| OUT-33 | 4 | DEF |  | Edentulous state (true \| partial), ridge-crest curve, ridge width/height profile, saddle extents. | EC-11, EC-12 | partial | no_data | Q7 |
| OUT-34 | 4 | DEF | S | Kennedy class reported as estimated with the Applegate assumption stated (a missing third molar that will not be replaced is ignored) and an override field. | agreement report | partial | open |  |
| OUT-35 | 4 | DEF |  | Surveying along a chosen path of insertion: survey line, undercut-depth map at 0.25 / 0.5 / 0.75 mm, guide-plane candidates. | report | synthetic | open |  |
| OUT-36 | 4 | DEF |  | Complete-denture landmarks where visible (incisive papilla, midpalatal raphe, rugae region, foveae palatinae, tuberosities, hamular notches, retromolar pads, buccal shelf, mylohyoid ridge, vestibular depth, frenal attachments); the vibrating line is never claimed from a scan. | report; vibrating_line always null with reason | none | no_data | Q7 |
| OUT-37 | 4 | MVP |  | Contact points and areas between arches (distance <= configurable threshold) when a bite transform exists. | report; T-11 | unlabelled | open | Q11 |
| OUT-38 | 4 | MVP |  | Overjet and overbite in mm plus overbite as a percentage of lower-incisor crown height. | T-11 | unlabelled | open | Q11 |
| OUT-39 | 4 | MVP |  | Lower dental midline deviation from the upper dental midline. | T-11 | unlabelled | open | Q11 |
| OUT-40 | 4 | MVP |  | Molar and canine relationship per side as Angle class plus the mesio-distal offset in mm. | class agreement report; T-11 for mm | available | open |  |
| OUT-41 | 4 | MVP |  | Crossbite and open-bite flags. | flag precision/recall report | unlabelled | open |  |
| OUT-42 | 3 | MVP |  | Bolton ratios (anterior 6 and overall 12) only over natural or restored teeth with a valid width. | T-11 | none | open | D-18 |
| OUT-43 | 4 | DEF |  | Inter-arch clearance map (prosthetic and splint design); inter-arch distance over edentulous regions. | report | synthetic | open |  |
| OUT-44 | 3 | MVP | S | Persistent tooth identity across visits of the same patient. | T-12 identity 100 % | partial | open |  |
| OUT-45 | 3 | MVP | S | Upper-arch movement reference: registration on the palatal region (medial two-thirds of the third rugae + about 10 mm dorsal), residual reported; palatal_reference_low_confidence when the pair spans expansion or the residual exceeds T-18. | T-18 calibrated; residual reported on every pair | partial | open | Q13 |
| OUT-46 | 3 | MVP | S | Lower-arch movement reference: relative_to stable_teeth (listed) or relative_to bone via dental-ct; never silently bone-referenced. | relative_to always present | synthetic | open | Q18 |
| OUT-47 | 5 | DEF |  | Wear and recession change maps from per-tooth rigid registration excluding gingiva, with the residual reported. | report | synthetic | open |  |
| OUT-48 | 1 | MVP | S | Quality block: scene_type, orientation method and whether the cues agreed, repairs, dropped components, auto_fixes, flags with codes and readable reasons, model/config/input hashes, runtime, input-canonical transforms. | pass | synthetic | partial | D-06 |
| OUT-49 | 2 | MVP | S | Calibrated confidences: per tooth = probability of correct number and IoU >= 0.90 vs the reviewed label; per scan = probability that no tooth needs more than a minor edit; calibration measured and reported on the clinician-reviewed test. | reported (indicative at n = 30) | unlabelled | open | Q5 |
| OUT-50 | 2 | MVP | S | A scan is bad when it has any wrong number, any boundary spill beyond X, or a missed or extra tooth; X fixed in Phase 0. | T-17 | partial | open | Q13, T-17 |
| OUT-51 | 1 | MVP |  | Exports: labelled PLY (label + colour); one STL/PLY per tooth and per object in original coordinates. | pass | synthetic | partial |  |
| OUT-52 | 3 | MVP |  | Landmarks and metrics as CSV. | pass | synthetic | open |  |
| OUT-53 | 6 | DEF |  | glTF bundle for the web viewer/labeler. | pass | synthetic | open |  |
| OUT-54 | 1 | MVP |  | aligner-seg v1 JSON produced from the same result; names and folder layout accepted by the current collect and preprocess. | accepted unchanged | synthetic | done | A1 |
| OUT-55 | 3 | MVP | S | After longitudinal registration each declared-stable tooth shows its own residual; a tooth moving more than a threshold (set in Phase 3) raises flag stable_tooth_moved and the clinician reviews the choice of stable teeth. | flag raised on every planted movement above the threshold | partial | open | G-16, OUT-46 |

## Orthodontics and clear aligners (§5)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| ORT-01 | 2 | MVP | S | Full-arch tooth instances with correct FDI incl. third molars, partially erupted teeth, retained primary teeth and mixed dentition. | T-02, T-03 | partial | open |  |
| ORT-02 | 2 | MVP | S | Boundary at the gingival margin reaching the gingival sulcus without spilling onto neighbours (user's acceptance bar; ArchForm segmentation is the reference quality). | T-04, T-05, T-17 | partial | open | Q13 |
| ORT-03 | 2 | MVP | S | Correct interproximal splits in crowded, overlapping and rotated dentitions. | EC-07 | available | open |  |
| ORT-04 | 3 | MVP |  | Landmarks and frames feeding 6-DOF transforms and staging: FA point, cusp tips, incisal edges, contact points, marginal ridges, crown centroid, crown long-axis estimate, tooth frame. | T-08 | partial | open |  |
| ORT-05 | 3 | MVP |  | Arch analysis: form and curve, widths, depth, perimeter, Bolton (both arches), space analysis, crowding/spacing, irregularity, curve of Spee, midline; molar/canine relationship and overjet/overbite when a bite exists. | T-11 | none | open |  |
| ORT-06 | 2 | MVP | S | Appliances are objects (brackets, wires, bands, attachments, buttons, bonded retainers, TADs, RPE/Hyrax, TPA, lingual arch, Nance, quad-helix); the tooth keeps its identity, covered surface marked, no landmarks on hardware, no tooth split by a wire. | EC-16, EC-36, T-10 | synthetic | no_data | D-20 |
| ORT-07 | 2 | MVP | S | Extraction and agenesis cases: no numbering shift (45->44); explicit missing-tooth reasoning; numbering_uncertain when the margin between the two best numberings is small. | EC-01, T-03 | available | open |  |
| ORT-08 | 2 | MVP | S | Impacted or ectopic canines and transpositions flagged; arch order not forced. | EC-04 | synthetic | open |  |
| ORT-09 | 3 | MVP | S | Longitudinal pairs keep tooth identity; per-tooth movement in the stated reference (palatal for upper, declared-stable teeth or CBCT for lower) for predictability and staging. | T-12 | partial | open | Q18 |

## Prosthodontics, fixed and removable (§5)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| PRO-01 | 4 | DEF | S | Prepared teeth: detect the preparation; margin as an ordered curve with per-segment visibility; insertion axis; undercut map; occlusal reduction map against the antagonist; die separated; neighbours and antagonists intact with contacts; retraction cord and bite material are objects. | T-09, EC-15, EC-37 | none | no_data | Q7 |
| PRO-02 | 2 | MVP | S | Scan bodies, healing abutments and multi-unit abutments are never labelled as teeth. | EC-14 | available | v1 |  |
| PRO-03 | 4 | DEF |  | Scan bodies and abutments detected as typed objects with an axis estimate; implant-library matching out of scope unless a library is supplied. | T-10 + axis-angle report | partial | open |  |
| PRO-04 | 4 | DEF | S | Crowns, bridges, pontics, veneers, inlays/onlays, temporaries carry the position number with the right restoration value; a pontic is never a natural tooth in widths, Bolton or space analysis. | EC-13 | partial | open |  |
| PRO-05 | 4 | DEF |  | Removable prostheses/appliances: 99 umbrella + type; natural teeth under clasps keep their numbers; tag deferred if the prosthesis covers most of the arch. | EC-17 | partial | v1 | D-04 |
| PRO-06 | 4 | DEF | S | Edentulous and partially edentulous arches: Kennedy (estimated, Applegate assumptions), saddles, ridge geometry, surveying, complete-denture landmarks, abutment candidates; zero teeth on a fully edentulous arch. | EC-11, EC-12 | partial | no_data | Q7 |
| PRO-07 | 4 | DEF |  | Occlusal plane, curves of Spee/Wilson and inter-arch clearance for prosthetic set-up; emergence-profile region around implant sites. | report | none | open |  |

## Restorative and conservative dentistry (§5)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| RES-01 | 3 | DEF |  | Per-tooth surface partition for charting findings per surface. | report | none | no_data |  |
| RES-02 | 5 | DEF |  | Geometry-detectable defects: prepared cavities, fractured or missing cusps, large restorations (status), fragments and root remnants. | per-class report | none | no_data | Q7 |
| RES-03 | 5 | DEF |  | Longitudinal wear: per-tooth registration of two visits excluding gingiva; height and volume loss maps per surface; wear facets per tooth. | report | synthetic | open |  |
| RES-04 | 3 | DEF |  | Proximal contacts: presence, tightness proxy (gap distance), open contacts. | report | none | open |  |
| RES-05 | 2 | MVP |  | Colour/texture is an optional hook, never a dependency of the geometry pipeline. | EC-28 identical outputs | synthetic | open | Q8 |
| RES-06 | 3 | DEF |  | Crown meshes delivered in the tooth-local frame for morphology-library and biogeneric tools. | pass | synthetic | open |  |

## Oral surgery, implantology, orthognathic surgery (§5)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| SUR-01 | 1 | MVP |  | Registration-grade tooth surfaces for IOS-CBCT fusion with dental-ct (per-tooth crowns and landmarks in the canonical frame). | same fusion result as v1 | partial | open |  |
| SUR-02 | 4 | DEF |  | Teeth with metal or ceramic crowns marked so the registration can down-weight CBCT artefact regions. | EC-13 | partial | open |  |
| SUR-03 | 5 | DEF |  | Implant sites: edentulous-site geometry (ridge crest, mucosa surface, adjacent teeth); support surfaces for tooth- and mucosa-supported guides with undercut analysis along the guide insertion path. | report | none | no_data | Q7 |
| SUR-04 | 5 | DEF |  | Extraction planning: identity of the tooth to be extracted and geometry of its neighbours; immediate-implant site mapping. | report | none | open |  |
| SUR-05 | 5 | DEF |  | Orthognathic: both-arch occlusion analysis in the planned position (contacts, midline, arch relationships) as input to splint design. | report | none | no_data |  |
| SUR-06 | 2 | MVP | S | Partially exposed impacted third molars labelled eruption = partially_erupted and flagged. | EC-02 | partial | open |  |

## Periodontics (§5)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| PER-01 | 5 | DEF |  | Gingival-margin polyline, gingival zenith, papilla tips, papilla height from the contact point (black-triangle metric), embrasure geometry. | report | none | no_data |  |
| PER-02 | 5 | DEF |  | CEJ reported as measured with confidence where a curvature/normal discontinuity is detected on exposed roots, estimated otherwise; recession change measured longitudinally after per-tooth registration. | report | none | no_data |  |
| PER-03 | 5 | DEF |  | Mucogingival junction and attached-gingiva width are null (not reliable from geometry) unless a colour model is added later. | always null with reason | n/a | by_design | Q8 |
| PER-04 | 2 | MVP | S | Tori and exostoses labelled as regions, never as teeth. | EC-35 | synthetic | no_data | D-20 |
| PER-05 | 5 | DEF |  | Lingual surfaces and contacts prepared for periodontal-splint design. | report | synthetic | open |  |

## Pediatric dentistry (§5)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| PED-01 | 2 | DEF | S | Primary teeth 51-85 with mixed-dentition coexistence logic; eruption status of permanent molars and incisors. | EC-05 | none | no_data | PED-07, D-20 |
| PED-02 | 2 | DEF |  | Space maintainers and fixed appliances as objects. | EC-36 | synthetic | no_data | D-20 |
| PED-03 | 4 | DEF |  | Stainless-steel crowns on primary molars = restoration full_crown on a primary code. | report | none | no_data |  |
| PED-04 | 3 | DEF |  | Lower-incisor widths and leeway-space inputs for mixed-dentition analyses. | report | none | no_data |  |
| PED-05 | 2 | DEF | S | Own test: a primary molar numbered as a premolar (observed 75/85 labelled 35/45). | EC-05 | none | no_data | PED-07 |
| PED-06 | 2 | DEF | S | Own test: primary second molar (E) taken for the permanent first molar with the sequence shifting (E->6, 6->7) at ages 6-11; decide by crown width and morphology, not position alone. | EC-34 | none | no_data | PED-07 |
| PED-07 | 0 | DEF |  | Count the 51-85 labels in every dataset; every pediatric requirement stays no_data until labelled mixed-dentition scans exist. | counts recorded in docs/licenses.md data table | available | partial |  |
| PED-08 | 2 | DEF |  | Robustness to small arches and lower scan quality. | EC-29 | partial | open |  |

## Endodontics (§5)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| END-01 | 3 | DEF |  | Crown frame, occlusal surface and long-axis estimate per tooth for guided-access planning after fusion with CBCT. | report | synthetic | open |  |
| END-02 | 5 | DEF |  | Access cavities and endocrowns detected as restoration values. | report | partial | no_data |  |
| END-03 | 1 | MVP |  | Roots and canals come from dental-ct only; dental-seg does not duplicate them. | no root module in dental-seg | n/a | open |  |

## Gnathology, TMD and occlusal appliances (§5)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| GNA-01 | 4 | DEF |  | Both-arch contact analysis, occlusal plane, curves of Spee and Wilson for appliances. | report | unlabelled | open |  |
| GNA-02 | 5 | DEF |  | Canine and incisal guidance geometry (static). | report | none | open |  |
| GNA-03 | 5 | DEF |  | Undercut and insertion-axis analysis of both arches for splints and mandibular-advancement devices. | report | synthetic | open |  |
| GNA-04 | 5 | DEF |  | Wear-facet maps for bruxism. | report | none | no_data |  |
| GNA-05 | 4 | DEF |  | Articulator mounting data accepted as an optional transform, never derived. | pass | synthetic | open |  |

## Aesthetic dentistry and smile design (§5)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| AES-01 | 5 | DEF |  | Incisal edges and incisal plane, gingival zeniths and gingival line, tooth widths and heights with width/height ratios, midline and symmetry, exported for registration with photo-analysis. | report | none | open |  |

## Cross-cutting (§5)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| XC-01 | 3 | MVP | S | Same-patient identity across visits. | T-12 | partial | open |  |
| XC-02 | 4 | MVP |  | Both-arch registration kept as a transform, never baked into geometry. | pass | available | open |  |
| XC-03 | 3 | DEF |  | Per-surface partition (see OUT-16). | see OUT-16 | none | no_data |  |
| XC-04 | 3 | MVP |  | Every metric defined by named landmarks with a published measurement protocol clinicians can check. | see OUT-23 | n/a | open |  |

## Edge cases and failure modes (§6) — k-of-n in edge_cases.csv

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| EC-01 | 2 | MVP | S | Missing teeth (extractions, agenesis): Number by position, morphology and width priors; no sequential shift (45->44); numbering_uncertain when the margin is small; never renumber silently. | silent <= 1 and any <= 4 of n >= 20 (tier B) | available | open | T-19 |
| EC-02 | 2 | MVP | S | Third molars present, partial or absent: Label 18/28/38/48; partial eruption -> eruption = partially_erupted; tidy_last_molars never swallows a real second molar. | silent <= 1 and any <= 4 of n >= 20 (tier B) | available | open | T-19 |
| EC-03 | 2 | MVP | S | Supernumerary teeth (mesiodens, extra premolar): supernumerary = true, code 200 + nearest permanent position; never steals a neighbour's number. | silent <= 1 and any <= 4 of n >= 20 (tier B) | synthetic | open | T-19 |
| EC-04 | 2 | MVP | S | Impacted or ectopic canine, transposition: Flag; non-sequential arch order allowed; expected sequence not forced. | silent <= 1 and any <= 4 of n >= 20 (tier B) | synthetic | open | T-19 |
| EC-05 | 2 | DEF | S | Mixed dentition, retained primary tooth: Primary codes 51-85 by width and morphology; never 35/45 for a primary molar; eruption status. | silent <= 1 and any <= 4 of n >= 20 (tier B) | none | no_data | T-19 |
| EC-06 | 2 | MVP |  | Fused/geminated teeth, macro/microdontia, peg laterals: One instance with a flag; width priors do not force a split or merge. | silent <= 2 and any <= 6 of n >= 20 (tier C) | synthetic | open | T-19 |
| EC-07 | 2 | MVP | S | Severe crowding, overlap, rotation: Correct interproximal split (full-resolution refinement); no merged instances. | silent <= 1 and any <= 4 of n >= 20 (tier B) | available | open | T-19 |
| EC-08 | 2 | MVP |  | Diastemas and spacing: No merging across gaps; spacing metrics correct. | silent <= 2 and any <= 6 of n >= 20 (tier C) | available | open | T-19 |
| EC-09 | 2 | MVP | S | Worn, fractured teeth, fragments, root remnants: Instance kept with restoration = fragment or root_remnant; number from position and neighbours. | silent <= 1 and any <= 4 of n >= 20 (tier B) | partial | open | T-19 |
| EC-10 | 2 | MVP |  | Exposed roots, recession, inflamed or overgrown gingiva: Boundary at the visible margin, root surface inside the tooth; recession reported as estimated (P5). | silent <= 2 and any <= 6 of n >= 20 (tier C) | none | no_data | T-19 |
| EC-11 | 4 | DEF | S | Fully edentulous arch: Zero teeth, edentulous = true, ridge outputs; no hallucinated teeth. | silent <= 0 and any <= 4 of n >= 20 (tier A) | none | no_data | T-19 |
| EC-12 | 4 | DEF | S | Partial edentulism, long saddles: Kennedy class; numbering across saddles with absolute-position priors. | silent <= 1 and any <= 4 of n >= 20 (tier B) | partial | open | T-19 |
| EC-13 | 4 | DEF | S | Crowns, bridges, pontics, implant crowns, veneers, temporaries: Position number + restoration value; pontics excluded from natural-tooth analyses. | silent <= 1 and any <= 4 of n >= 20 (tier B) | partial | open | T-19 |
| EC-14 | 4 | DEF | S | Scan bodies, healing abutments, abutments: Object with type and axis; never a tooth; emergence region kept. | silent <= 0 and any <= 4 of n >= 20 (tier A) | available | open | T-19 |
| EC-15 | 4 | DEF | S | Prepared teeth: restoration = prepared, margin with per-segment visibility, insertion axis, undercuts; no misnumbering. | silent <= 1 and any <= 4 of n >= 20 (tier B) | none | no_data | T-19 |
| EC-16 | 2 | MVP | S | Brackets, wires, bands, attachments, bonded retainers, buttons: Objects; tooth identity preserved; no landmarks on hardware. | silent <= 0 and any <= 4 of n >= 20 (tier A) | synthetic | open | T-19 |
| EC-17 | 4 | DEF | S | Removable denture or appliance in the scan: Object 99 + type; teeth under clasps numbered; deferred if it covers most of the arch. | silent <= 0 and any <= 4 of n >= 20 (tier A) | partial | open | T-19 |
| EC-18 | 2 | MVP | S | Partial / quadrant scans, distal molars cut off: Partial mode; numbering from absolute-position priors and the midline when visible; flag partial_scan. | silent <= 1 and any <= 4 of n >= 20 (tier B) | synthetic | open | T-19 |
| EC-19 | 2 | MVP | S | Closed model with base (lab): Base labelled base and ignored; orientation by roughness. | silent <= 1 and any <= 4 of n >= 20 (tier B) | available | open | T-19 |
| EC-20 | 2 | MVP | S | Impression (negative) scan: Detected by inverted curvature/normals; refused with a clear flag or inverted explicitly. | silent <= 0 and any <= 20 of n >= 100 (tier A) | synthetic | open | T-19 |
| EC-21 | 4 | MVP | S | Both arches in one file: Split into arches; inter-arch transform kept; occlusion module. | silent <= 1 and any <= 4 of n >= 20 (tier B) | available | open | T-19 |
| EC-22 | 2 | MVP | S | Palate, vestibule, tongue, cheek, fingers, retractor, mirror: Region classes palate/soft_tissue; artefacts removed and listed. | silent <= 0 and any <= 4 of n >= 20 (tier A) | partial | open | T-19 |
| EC-23 | 2 | MVP | S | Holes, non-manifold, several components, double surfaces, flipped normals: Repair, log each repair, keep index mapping; never drop the arch. | silent <= 0 and any <= 20 of n >= 100 (tier A) | synthetic | open | T-19 |
| EC-24 | 2 | MVP | S | Wrong units, mirrored geometry, swapped jaw label: Units from arch dimensions and ratios; mirroring by equivariance; jaw label contradicting geometry flagged. | silent <= 0 and any <= 0 of n >= 100 (tier A) | synthetic | open | T-19 |
| EC-25 | 2 | MVP | S | Extreme density (> 1.5 M faces) or sparsity (< 50 k): Resample with mapping; results stable. | silent <= 1 and any <= 4 of n >= 20 (tier B) | synthetic | open | T-19 |
| EC-26 | 2 | MVP |  | Software-processed scans (virtual gingiva, hole filling, smoothing): Generalise; processed detector; separate test slice. | silent <= 2 and any <= 6 of n >= 20 (tier C) | restricted | blocked | T-19, Q4 |
| EC-27 | 2 | MVP |  | Scanner domain shift: Per-scanner test slices; no slice below threshold. | scored by the T-01/T-02 slice floor | partial | open | T-01, T-02 |
| EC-28 | 2 | MVP |  | Colour present: Ignored by the geometry model; optional colour head later. | silent <= 0 and any <= 0 of n >= 20 (tier D) | synthetic | open | T-19 |
| EC-29 | 2 | MVP |  | Pediatric small arches, movement artefacts: Robust orientation and numbering. | silent <= 2 and any <= 6 of n >= 20 (tier C) | partial | open | T-19 |
| EC-30 | 4 | DEF | S | Full-mouth rehabilitation, many objects: All objects typed; remaining natural teeth numbered. | silent <= 0 and any <= 4 of n >= 20 (tier A) | partial | open | T-19 |
| EC-31 | 2 | MVP |  | Cleft, asymmetric or collapsed arches: Symmetry assumptions do not break orientation or numbering. | silent <= 2 and any <= 6 of n >= 20 (tier C) | synthetic | open | T-19 |
| EC-32 | 3 | MVP |  | Duplicate scans, same-day rescans, initials shared by two patients: Identity from the manifest, never from geometry alone; pairs verified. | silent <= 0 and any <= 0 of n >= 20 (tier D) | available | open | T-19 |
| EC-33 | 2 | MVP |  | Any low-confidence result: Flag with code, route to review, never silent. | scored by T-14 | unlabelled | open | T-14 |
| EC-34 | 2 | DEF | S | Primary second molar (E) vs permanent first molar (6), ages 6-11: No sequence shift (E->6, 6->7); crown width, morphology and eruption state decide; flag when ambiguous. | silent <= 1 and any <= 4 of n >= 20 (tier B) | none | no_data | T-19 |
| EC-35 | 2 | MVP | S | Palatal/mandibular tori, exostoses: Region torus_exostosis; never a tooth; kept for splint, denture and guide design. | silent <= 0 and any <= 4 of n >= 20 (tier A) | synthetic | open | T-19 |
| EC-36 | 2 | MVP | S | TADs, fixed appliances (RPE/Hyrax, TPA, lingual arch, Nance, quad-helix): Objects with type and subtype; teeth under bands keep their numbers. | silent <= 0 and any <= 4 of n >= 20 (tier A) | synthetic | open | T-19 |
| EC-37 | 4 | DEF | S | Retraction cord, bite material (split from §6 row 36): Objects; never tooth or gingiva. | silent <= 0 and any <= 4 of n >= 20 (tier A) | none | no_data | T-19 |

## Non-functional requirements carried from §1, §7–§10 (traceability for risk controls)

| ID | Ph | Pri | Saf | Requirement | Acceptance | Data | Status | Depends |
|---|---|---|---|---|---|---|---|---|
| NFR-01 | 1 | MVP |  | Pinned environments, seeded runs, versioned models and data splits; an audit record for every output. | T-REPRO | available | partial |  |
| NFR-02 | 1 | MVP | S | Leakage assertion (train and test disjoint by patient and by content hash) runs before every training and evaluation job. | job refuses to start on overlap | n/a | done |  |
| NFR-03 | 1 | MVP | S | Splits by patient; the clinic's 30 test scans and their patients' other visits held out from every run; Teeth3DS+ official split; teacher/student on identical lists; stratified by jaw, missing teeth, crowding/spacing, objects, primary dentition, partial scans, scanner. | pass | available | v1 |  |
| NFR-04 | 1 | MVP |  | Non-regression gate: paired per-scan test with non-inferiority margins calibrated on a replicate run; better on the target slice; compare.md with per-scan deltas. | T-20, T-21 | available | done | Q13 |
| NFR-05 | 1 | MVP | P | Every training run writes the dataset manifest with licence and permission into model metadata (model_meta.licence_note); non-commercial sources train only separate research weights. | run refuses unflagged sources for product weights | n/a | partial | D-17 |
| NFR-06 | 1 | MVP | P | torch.load(weights_only=True) for all checkpoints. | pass | n/a | v1 |  |
| NFR-07 | 1 | MVP | P | Logging without PHI; automated privacy scan of logs, reports, previews, archives and model metadata. | 0 findings | n/a | partial | IN-25 |
| NFR-08 | 1 | MVP |  | Smoke mode on CPU for the whole pipeline and every script. | pass | synthetic | v1 |  |
| NFR-09 | 1 | MVP |  | Deterministic outputs for a fixed seed within GPU tolerance; second run within mIoU +-0.002, TIA +-0.003. | T-REPRO | available | partial |  |
| NFR-10 | 7 | MVP |  | Full pipeline <= 20 s per 1 M-face scan on a single modern GPU and <= 90 s on CPU; batch mode on pods. | T-16 | available | open | Q1, Q15 |
| NFR-11 | 5 | DEF |  | Specialty analyses as separate packages consuming the core JSON. | no specialty code in the core | n/a | open |  |
| NFR-12 | 1 | MVP |  | Pod scripts idempotent and resumable; result archives downloaded and checksummed before any pod volume is released. | pass | synthetic | v1 |  |
| NFR-13 | 7 | MVP |  | Model registry with versioned weights, dataset manifests and rollback. | rollback works | n/a | open |  |
| NFR-14 | 2 | MVP | P | Self-training rules: TTA teacher; vertex p < 0.9 or network/graph-cut disagreement -> IGNORE; tooth mean < 0.8 -> tooth IGNORE; reject scans with flags or > 15-20 % uncertain vertices; hold out every 10th patient; product weights only from sources with a product-use permission flag. | rules applied; adoption via NFR-04 | partial | v1 | D-17 |
| NFR-15 | 2 | MVP |  | Augmentation: rotation +-15 deg plus a full-SO(3) slice for orientation, scale +-10 %, mirror with class swap 1-8 <-> 9-16, noise, holes, partial crops, decimation, synthetic objects and extractions. | pass | synthetic | partial |  |
| NFR-16 | 1 | MVP |  | Annotation protocol: two annotators on the calibration batch -> noise floor; clinician reviews every test scan; active time recorded per scan. | noise floor measured before any boundary gate (T-23) | unlabelled | open | Q5 |
| NFR-17 | 7 | DEF |  | IEC 62304-style documents (plan, requirements, architecture, verification, release notes, SOUP list), ISO 14971 risk management, IEC 62366-1 usability of the review UI. | present at release | n/a | open | Q14 |
| NFR-18 | 1 | MVP | S | Decision-support positioning: no autonomous diagnostic or planning claims in code, UI text or docs. | 0 findings | n/a | open | Q14 |
| NFR-19 | 1 | MVP | S | KNOWN_ISSUES.md kept current; a known-limitations document ships with every release. | present | n/a | partial |  |
| NFR-20 | 7 | DEF | P | DPIA template, encryption in transit and at rest, retention and deletion rules, data-processing basis for the pod provider. | present | n/a | open | Q6 |
| NFR-21 | 1 | MVP | S | A flag is an output, never an exception: no flag aborts a run; a refusal is an explicit result document with a flag of severity refuse. | 0 unhandled exceptions; every refusal is a valid document | synthetic | partial |  |
