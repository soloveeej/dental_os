# STL geometry: method description

Package `photoanalysis.stl` (files `io.py`, `frame.py`, `occlusion.py`, `teeth.py`). This is clinician
decision support, not diagnosis: every result carries its provenance and quality fields, and failures are
reported, never silently corrected. Export settings for clinics are covered in [stl-export.md](stl-export.md).

## 1. Inputs (`load_jaw`, format `teeth3ds_v1`)

The upstream segmentation block delivers, per jaw, a mesh in millimetres plus a JSON labels file in
Teeth3DS format: `{"id_patient"?: str, "jaw": "upper"|"lower", "labels": [int per vertex], "instances": [int per vertex]}`.
Label 0 = gingiva, otherwise the FDI (ISO 3950) code.

- **OBJ (primary).** Only `v` and `f` records are read; `vn`, `vt`, groups and materials are ignored. Face tokens
  `a`, `a/b`, `a//c`, `a/b/c` and negative (relative) indices are accepted; polygons are fan-triangulated.
  Labels index the `v` records in file order.
- **STL (binary or ASCII).** STL stores every facet corner separately. Corners closer than 1e-6 mm are merged
  (grid hashing plus a k-d tree pass for points straddling grid cells). **Merged vertices are numbered in
  order of first appearance in the facet stream** (facet 0 corners 1-3, facet 1, ...); the labels file of an STL
  must list one label per merged vertex in exactly this order. `stl_vertex_order(faces)` gives that order for an
  indexed mesh written facet by facet. Binary/ASCII detection uses the facet count in the header (a binary header
  that starts with `solid` is handled). Facets that become degenerate after merging are dropped.
- **PLY** (ASCII, binary little- or big-endian): the `vertex` element's x, y, z in file order, faces from the list
  property `vertex_indices` (or `vertex_index`), fan-triangulated; other vertex properties are read too
  (dental-seg's `label` and `code`).
- **Validation (ValueError, with the offending values):** label count = vertex count; every label is 0, 99 or a
  valid FDI of that jaw (upper quadrants 1, 2, 5, 6; lower 3, 4, 7, 8); integers only; `jaw` present and valid;
  face indices in range; finite coordinates. `instances` is optional here (derived from labels when absent).
- **Label 99 (`OTHER`)** - an object (attachment, bracket, scan body), an artifact, a supernumerary tooth or an
  unknown region, as dental-seg's v1 export writes them (since 0.3.0; 0.1.0-0.2.0 rejected it, photo audit P2-02).
  It is never a tooth and never a gingival margin; an `OTHER` region that touches both a crown and the gingiva hides
  part of the margin (`covered_margin_mask`).

### 1a. dental-seg's own output (`stl/seg2.py`, photo audit P2-02)

`load_jaw` hands a document whose `schema` starts with `dental-seg/` to `load_seg2_jaw`. The document's `labels` hold
one code per vertex of the mesh dental-seg read, in the codes of its `label_codes.csv`; this module reads each code
by `config/seg_label_codes.csv` - roles `tooth` (11-48, 51-85: the code is the FDI), `gingiva` (0; base, palate,
soft tissue, torus: label 0), `other` (99 object, 103 artifact, 255 unknown: label 99) and `supernumerary`
(211-248: label 99, recorded as "near" code - 200) - the same split as dental-seg's own v1 down-mapping. The
repository test `tests/test_seg_photo_contract.py` holds the table to dental-seg's and runs a scan through
dental-seg's pipeline into this reader (PLY input, STL input, labelled export, v1 export, a refused scan).

- **The mesh.** Either the file dental-seg read - its sha256 equals `provenance.input_sha256`; an STL is welded as
  dental-seg welds it (`weld_like_dental_seg`: corners equal after rounding to 1e-6, numbered by first appearance);
  coordinates are multiplied by `mesh.scale_to_mm` - or dental-seg's labelled export `<scan_id>_segmented.ply` (mm,
  the codes in the vertex property `code`, compared with the document's `labels`). Any other mesh is refused.
- **What dental-seg withholds is not used.** A quality flag of severity `refuse`, `meta.deferred_reason`, or units
  that were not determined raise `ScanNotUsable` with the reasons; the photos are analysed without the scan
  (warning `SCAN_NOT_USABLE`; no millimetres, crowns or midline from it).
- **Contract changes are refused, not guessed.** An unknown `schema_draft` (the reader knows `2.0.0-draft.5`), an
  unknown code, a status outside `auto | draft | labeled | reviewed`, or teeth of the other jaw raise ValueError.
- The absolute orientation of an export is never used. Upper and lower files are usually, but not always,
  exported in one coordinate system and in occlusion (iTero "Files per Arch (Arches oriented in occlusion)",
  TRIOS Y-up/Z-up question, Medit bite variants); `occlusion_check` verifies this.

## 2. Patient frame (`anatomical_frame(upper, lower=None)`)

RAS: x -> patient right, y -> anterior, z -> superior, right-handed (x = y x z). Output: `scan_to_ras` (4x4 rigid),
`origin_scan`, the three axes in scan coordinates, and `quality`. Built from the upper jaw alone.

1. **Provisional occlusal direction.** Smallest principal axis of the tooth centroids if the arch is
   two-dimensional (2nd principal std >= 3 mm and >= 2x the 3rd); otherwise the gingiva-to-crown direction.
   Sign: from the gingiva (label 0) centroid toward the crowns.
2. **Occlusal plane.** Per tooth, the tip region = vertices in the most occlusal 20 % of the tooth's extent
   along the current axis. Weighted least-squares plane (each tooth weighs the same; third molars excluded);
   tip regions are re-selected with the fitted normal until convergence (<= 10 iterations). A tooth whose tip
   centroid is > 2 mm off the plane is excluded and the fit repeated (at most a quarter of the teeth).
3. **z** = plane normal, oriented from the occlusal surface toward the upper gingiva. Without upper gingiva
   the sign is taken from the lower jaw (lower arch assumed below); with neither, ValueError.
4. **y** = from the posterior reference to the anterior reference, projected onto the plane. Anterior: the most
   mesial tooth rank present on both sides (normally 11/21). Posterior: the most distal rank present on both
   sides among 7, 6, 5, 4, 3, 2, then 8. One-sided fallbacks are noted as asymmetric.
5. **x** = y x z (orthonormal by construction).
6. **Origin.** The 11/21 contact zone (section 4) gives the lateral and anteroposterior position; the vertical
   position is the incisal level (mean incisal-edge height of 11 and 21). If the gap is > 1.5 mm (diastema):
   the mean of the 11 and 21 incisal points. If 11 or 21 is missing: the mean incisal point of the most mesial
   present tooth of each side.
7. **Side check.** Every tooth of quadrants 1/5 must have x > 0 and of quadrants 2/6 x < 0. A violation sets
   `quality["side_check"] = False` with reason "labels inconsistent with geometry (mirrored mesh or wrong FDI)"
   and the list of teeth; nothing is flipped. Exchanging two export axes is a reflection and is caught here.
8. **Lower jaw (optional)** only confirms the vertical sign (`z_confirmed_by_lower`); a disagreement is noted
   and z is kept.

`quality` also reports the plane RMS (mm; it reflects the thickness of the 20 % tip slab, not only noise), the
point count, teeth used and excluded, the provisional axis source and its angle to the final normal, the sign
source and margin, the references used, the origin method and the 11/21 gap.

## 3. Occlusion check (`occlusion_check(upper, lower, frame, params)`)

Question: are both meshes in one frame and in occlusion? Per patient side, the lower posterior crown vertices
(34-37 / 44-47, primary 74/75/84/85) are measured against the upper posterior crown surface of the same side
(14-17 / 24-27, primary 54/55/64/65), restricted to those crowns (k-d tree).

- **Signed distance.** Nearest upper vertex first; for lower vertices within 1.0 mm of it, and for the 256 closest
  per side, the exact distance to the nearest triangle among those incident to the 6 nearest upper vertices
  (closest point on triangle, Ericson 2005). Sign: negative when the point lies behind the barycentric-interpolated,
  area-weighted vertex normal (inside the upper crown). Normals come from the face winding; an inward-wound mesh
  is detected (normals vs crown centroids) and flipped, with a note.
- **Per-side metrics.** Contact vertices (|d| <= `contact_tol`) and their area (barycentric vertex areas); minimum
  gap (min |d|) and minimum signed distance; 1st/5th percentiles of d; robust penetration = depth exceeded over at
  least 1 mm^2 of lower crown surface (independent of mesh density); area deeper than `max_penetration`.
- **Decision.** `ok` only if no check fails; `reason` = the first failing check in this order:
  `DIFFERENT_FRAMES` (lower occlusal normal or anteroposterior axis > 30 deg from the upper frame's, lower arch not
  below the upper along z, or posterior segments > 5 mm apart), `MISSING_POSTERIOR_TEETH` (a side lacks upper or
  lower posterior teeth), `INTERPENETRATION` (robust penetration > 0.5 mm on a side), `NO_CONTACT_RIGHT`,
  `NO_CONTACT_LEFT` (< 20 contact vertices or < 2 mm^2 contact area). All failing codes are in
  `metrics["failed_checks"]`, the evidence for different frames in `metrics["different_frames_evidence"]`.
- **Defaults** (`OcclusionParams`, starting values; calibrate on the clinic's scans, spec 6.5): contact_tol 0.3 mm,
  min 20 contact vertices and 2.0 mm^2 per side, max penetration 0.5 mm over 1.0 mm^2, far apart 5 mm, axis
  deviation 30 deg, exact radius 1.0 mm, 6 candidate vertices. Runtime about 0.6 s for two meshes of about 145k
  vertices.

## 4. Tooth measurements (`teeth.py`)

- **Contact point** `contact_point(jaw, a, b)` (any two teeth of one jaw, e.g. 12/11, 11/21, 41/31): gap = smallest
  vertex-to-vertex distance between the teeth; point = mean of the midpoints of all nearest-neighbour pairs (both
  directions) within gap + 0.05 mm, which is the closest pair's midpoint when that pair is unique and the centre
  of the contact zone for flat contacts. Named `cp_<a>_<b>` as in the result schema. None if a tooth is missing.
  The lower dental midline is `to_ras(frame, contact_point(lower, 41, 31).point)` when the lower mesh is in the
  frame's coordinates (occlusion check ok).
- **Incisor widths** `incisor_widths(upper, frame)` for 11 and 21 (calibration reference): mesial contact 11/21,
  distal 12/11 resp. 21/22. `md_width_3d` = 3D distance between the two contact points; `projected_width` =
  |x_RAS(mesial) - x_RAS(distal)|, the width a frontal photo sees between the contact points. A contact whose
  neighbour is missing or whose gap is > 1.5 mm is replaced by the tooth's extreme point along the arch tangent
  (least-squares parabola through the tooth centroids in RAS) within the incisal half of the crown; flags
  `*_FROM_EXTREME`, `NEIGHBOUR_MISSING_<fdi>`, `CONTACT_GAP_EXCEEDED_<a>_<b>`, and `contact_from_extreme = True`.
  Gaps of 0.5-1.5 mm are flagged `OPEN_CONTACT_<a>_<b>` (the midpoint then lies up to half the gap off the tooth).
  A failed frame side check is propagated as `FRAME_SIDE_CHECK_FAILED`.
- **Incisal points** `incisal_points(upper, frame)` for 13..23 in RAS: incisors = mean of the vertices within
  0.1 mm of the most occlusal point inside the central 40 % of the mesiodistal extent (along the arch tangent);
  canines = cusp tip (most occlusal point, mean of vertices within 0.05 mm).
- **Clinical crown** `clinical_crown(jaw, frame, fdi)` for 13..23 and 33..43: gingival margin = tooth vertices
  joined by a mesh edge to a gingiva or other-tooth vertex (the edge of an `OTHER` object on the crown is not a
  margin; an object that reaches the gingiva flags `MARGIN_COVERED_BY_OBJECT`, and the photo pipeline does not use
  that crown height); zenith = most apical margin point (+z upper, -z lower;
  mean of margin vertices within 0.05 mm of it); incisal point as above (lower: highest z); crown height =
  |z(incisal) - z(zenith)| along RAS z. Returns None without the tooth or without a margin. `zenith_side`
  reports whether the zenith lies labially or lingually of the tooth centroid (flag `ZENITH_LINGUAL`);
  `labial_only=True` restricts the margin to its labial half, which matches the frontal photo.

## 5. Verification

`tests/stl` (94 tests, about 10 s) uses closed triangle "box" teeth along a U-shaped arch with known geometry:
frame axes within 2 deg under random rigid transforms and Y-up/Z-up exports (observed < 0.05 deg, RAS coordinates
identical to 1e-6 mm); mirrored meshes, axis swaps and swapped FDI labels fail the side check; occlusion in contact,
3 mm apart, 1.5 mm interpenetration, rotated lower, other up-axis, missing posterior teeth, unilateral open bite;
widths against analytic values (0.05 mm) including a rotated incisor (projected = 8.5 mm x cos(theta)), missing 12,
diastema and open contacts; OBJ and binary/ASCII STL round trips; closest-point routine against an independent
reference; runtime < 1 s at about 145k vertices.

## 6. Limitations

- Synthetic verification only; thresholds are starting values and must be calibrated on clinic scans (spec 6.5).
- The occlusal plane is a best fit through all crown tips; curve of Spee, compensating curves, tipped or
  partially erupted teeth tilt it (outliers > 2 mm are dropped). The y axis is a dental reference (arch symmetry),
  not the facial midsagittal plane; asymmetric arches or one-sided references rotate it slightly.
- The vertical sign relies on gingiva (label 0) in the upper scan, or on the lower jaw if there is none.
- Contacts are vertex-based: accuracy is limited by mesh resolution (about half an edge length), and on scans where
  the interproximal surface is bridged, the closest pairs follow the segmentation boundary, so the contact point's
  vertical position is approximate (its lateral position, used for widths, is not affected).
- The extreme-point fallback and the arch tangent assume a smooth arch; with severe crowding or rotation the
  fallback width is less reliable (flagged). Incisor widths assume contact points are where a photo sees the
  tooth outline.
- Occlusion signed distances beyond 1 mm use the nearest-vertex distance (overestimates by up to about half an edge);
  the decisions near the thresholds use exact distances. The inside test needs consistent face winding.
- Lower-jaw measurements in the upper frame (clinical crowns 33..43, lower midline) are valid only when the lower
  mesh is in the same coordinate system; confirm with `occlusion_check`.
- Labels other than 0 and valid FDI codes of the jaw (e.g. 99 for prostheses) are rejected.
