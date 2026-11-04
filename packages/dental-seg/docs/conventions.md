# Conventions (draft, Phase 1)

Status: **draft**. Items marked UNVERIFIED must not be relied on until the named test passes. Sources: prompt v1.2 §2–§4, labeler 1.1 source (`tools/labeler.html`), the `aligner-seg` archive (read in Phase 1), project records. Code: `src/dentalseg/conventions.py`; tests: `tests/dentalseg/test_conventions.py` derive every sign from an anatomical basis and from rotating crown points, not from the formulas they check.

## 1. Units and coordinates
- Lengths in millimetres, angles in degrees, areas in mm², volumes in mm³.
- All geometry in a 2.0 document is in the **input frame** (the file's own coordinates after the unit factor), unless the field name ends in `_canonical`.
- Transforms are 4×4, row-major, acting on column vectors `[x, y, z, 1]ᵀ`: `to_canonical` maps input → canonical, `from_canonical` is its inverse. Every stored transform is rigid: the rotation block is orthonormal with determinant +1 and the last row is `0 0 0 1`; a unit change or rescale is a separate scalar `scale_to_mm`, never folded into the rotation (validator R10 rejects scale, shear and reflection).
- Units (D-28, `src/dentalseg/units.py`): millimetres first — an arch-sized mm reading (20–130 mm) is mm, a crown-sized one (3.5–20 mm) is refused, otherwise the single other unit (cm, inch, µm, m) with an arch-sized reading is used and cm/inch ties are refused. A declared unit (`--units`) overrides detection. Every non-mm unit sets `mesh.rescaled` and the flag `rescaled_units` (validator R24).

## 2. Canonical arch frame
- +z occlusal, +y anterior (toward the incisors), origin at the arch centroid; x̂ = ŷ × ẑ (right-handed). The construction of x̂ in the orientation code is to be read in the archive (A1).
- In patient terms (anatomical basis R = patient's right, A = anterior, S = superior, with R × A = S):
  - lower jaw, ẑ = S: x̂ = A × S = **R** (patient's right);
  - upper jaw, ẑ = −S: x̂ = A × (−S) = **−R** (patient's left).

## 3. Side-to-quadrant table — VERIFIED (CONV-02, G-26)

| Jaw | canonical +x side | canonical −x side |
|---|---|---|
| lower | quadrant 4 (patient's right) | quadrant 3 (patient's left) |
| upper | quadrant 2 (patient's left) | quadrant 1 (patient's right) |

Source: labeler 1.1 `QUAD = { lower: { pos: 4, neg: 3 }, upper: { pos: 2, neg: 1 } }` with the comment "pos/neg: quadrant on the +x / −x side of the canonical frame (fdi.py)"; Phase 1 confirmed that `alignerseg/fdi.py` (`_POS_SIDE_QUADRANT`, `_NEG_SIDE_QUADRANT`) holds the same table. Machine-readable copy: `src/dentalseg/schemas/side_table.json` (`version: conv-1`, `verified: true`; the content is that of the unverified `conv-draft-0`). It agrees with §2 of the prompt and with §2 above.

**Verification (CONV-02, Phase 1 gate run, 1800 labelled Teeth3DS+ scans).** The tool `dentalseg verify-handedness` estimates the canonical frame of each scan as the import does, moves the annotators' teeth into it and reads the sign of canonical x for each quadrant (mean x of its teeth) and for each central incisor. A scan is *checked* when its orientation cues agree and the frame's midline passes between the two central incisors (their mean x have opposite signs; criterion G-26 — this condition does not use the table, and a wrong table would still put the centrals on opposite sides, only the other way round). Pass = every checked scan agrees and ≥ 50 checked per jaw. Result: **upper 888/888, lower 821/821 agree; no scan of the 1786 with agreeing cues shows the mirror pattern**. Not checked: 71 scans whose frame midline misses the central incisors (frame failures; in the 10 that also flip a quadrant the centrals lie 5–30 mm off the midline, 9 of them 19–30 mm — most likely a wrong front direction), 6 without both central incisors, 14 lower scans whose cues disagree — all listed in `handedness/handedness.json` of the gate run and open under CONV-05. Under the first, cue-only criterion the quadrants agreed in 1776 of 1786 scans; every disagreement was one of these frame failures. The user set `verified: true` at the gate (G-26). A document's `position` that contradicts the table is now an error (W06 at error level); a document made under another table version keeps a warning.

Consequence: a jaw-label swap moves the same canonical side from quadrant 4 to quadrant 2 (and 3 to 1), i.e. 1↔3 and 2↔4 — never 1↔4. A wrong jaw label at run time is a flag, never a silent remap.

Known open issue: 44 of 1800 Teeth3DS+ scans failed side/order checks at import (41 lower jaws); several excluded Poseidon3D lower jaws show the same pattern. This is treated as an orientation-heuristic failure on some lower scans, never "fixed" by a global sign change.

## 4. Positional classes (v1 model)
From labeler 1.1 `fdiToClass` (said to mirror `fdi.py`): for tooth number t = 1…8, class = t on the +x-side quadrant and 8 + t on the −x side; gingiva = 0. Lower: 41 → 1, 48 → 8, 31 → 9, 38 → 16. Upper: 21 → 1, 28 → 8, 11 → 9, 18 → 16. Mirror augmentation swaps classes 1–8 ↔ 9–16.

Primary codes 51–85 have no class in v1 (labeler 1.1 returns −1, so it cannot label them). 2.0 (D-11): the `position` of a primary tooth is the class of the corresponding permanent site (5x→1x, 6x→2x, 7x→3x, 8x→4x); of a supernumerary, the class of its nearest permanent position. Archive: `alignerseg.fdi.fdi_to_class` maps primary codes to IGNORE by default (`deciduous="ignore"`) or to the permanent position (`"position"`); `dentalseg.conventions.position` implements D-11 through it.

## 5. Label codes
See `src/dentalseg/schemas/label_codes.csv` (generated) for the full table and the v1 down-mapping. A supernumerary tooth record has `fdi = null` and `nearest_fdi` = code − 200 (D-10); tooth codes 11–85 are unique per scan (R19). Summary: 0 gingiva; 11–18, 21–28, 31–38, 41–48, 51–55, 61–65, 71–75, 81–85; 99 object umbrella; 100 base, 101 palate, 102 soft_tissue, 103 artifact, 104 torus_exostosis; 211–248 supernumerary (200 + nearest permanent position; beside a primary tooth the permanent position of that site); 255 unknown. v1 down-mapping: 100–102 and 104 → 0; 103, 255 and 2xx → 99.

## 6. Tooth-local frame and `mesial_direction`
Origin at the crown centroid; z occlusal (same sense as the arch +z); y facial; x = y × z (right-handed, determinant +1). `mesial_direction` is derived from the quadrant, never estimated:

| Quadrant | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| +x points | mesial | distal | mesial | distal | mesial | distal | mesial | distal |

Phase 0 re-derivation (R × A = S, so A × S = R and R × S = −A):

| Tooth | facial y | occlusal z | x = y × z | mesial is | +x is |
|---|---|---|---|---|---|
| 11 | A | −S | −R (patient's left) | toward the patient's left | mesial |
| 16 | R | −S | A | anterior | mesial |
| 21 | A | −S | −R | toward the patient's right | distal |
| 26 | −R | −S | −A | anterior | distal |
| 31 | A | S | R | toward the patient's right | mesial |
| 36 | −R | S | A | anterior | mesial |
| 41 | A | S | R | toward the patient's left | distal |
| 46 | R | S | −A | anterior | distal |

### 6b. Signs in anatomical terms (D-24 + G-18, accepted 1.11.2026)
- Translations: + mesial, + buccal/facial, + extrusion (toward the occlusal plane).
- Tip (crown angulation): positive when the incisal/occlusal part of the crown long axis is mesial to the gingival part (Andrews 1972).
- Torque (crown inclination): positive when the incisal/occlusal part of the crown is facial (labial/buccal) to the gingival part (Andrews 1972).
- Rotation about the long axis: + = mesial edge facial (vestibular), − = mesial edge oral (G-18). Reports always state the sign with words, e.g. "+12°, mesial edge facial".

Every movement or angle reported in a tooth frame is converted to anatomical terms (mesial/distal, buccal/lingual, intrusion/extrusion, tip, torque, rotation) with this sign; raw frame components are never reported without the convention. If `aligner-seg` already defines tooth frames, its definition is kept, checked for this chirality trap, and differences are documented here (OUT-15).

## 7. Label status and tags
- `meta.status` ∈ {`auto` (model output), `draft` (unfinished human labels), `labeled` (technician-labelled), `reviewed` (checked by a clinician)} — D-02.
- Caution (labeler 1.1): opening a file resets the status to `labeled`, and `auto` is not kept on import, so an opened-and-saved pre-label looks human-labelled. Phase 1: `collect` treats `labeled` with `edited_vertices` = 0 as `auto` (CONV-11, D-32) and strips `saved_at` and `source_file` from everything it writes.
- Tags (labeler 1.1): `bridge`, `implant`, `denture`, `partial` (partially erupted tooth present — not a partial scan; partial scans use `scene.partial` and the flag `partial_scan`, D-23), `attachments`, `retainer`, `deferred`. `deferred` currently means "primary or supernumerary teeth: deferred in the MVP" and, per U-05, "prosthesis covers most of the arch"; 2.0 adds a machine-readable reason (D-04).

## 8. Null with a reason
Every field of a 2.0 document is present. A field without a value is `null`, and the containing object's `null_reasons` map names it with a reason code from the closed vocabulary in `docs/schema/README.md` (D-05).

## 9. Naming and layout (Phase 1: `predict` writes `<scan_id>.json` and `<scan_id>.v1.json`; the other files come with their modules)
- `scan_id` = `<ID>_<jaw><visit>`, e.g. `<ID>_upper`, `<ID>_upper2`; `<ID>` is the pseudonymous patient ID from `anonymize`.
- Outputs per scan: `<scan_id>.json` (2.0), `<scan_id>.v1.json` (v1 view), `<scan_id>_segmented.ply`, `teeth/<scan_id>_i<instance_id>.ply`, `objects/<scan_id>_o<object_id>.ply`, `<scan_id>.landmarks.csv`, `<scan_id>.metrics.csv`, optional `<scan_id>.pv.npz` sidecar. Files are named by instance id, never by FDI (two supernumeraries can share a code).
- IDs: the pseudonymous patient ID contains at least one letter (D-26).

## 10. Privacy
No raw filenames, card numbers, dates or patient identifiers in any output that leaves the clinic; `id_patient` is the pseudonym; provenance carries hashes and runtime only (D-06).
