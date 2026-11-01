# ADR-0001: Clock-face angle in patient coordinates

Status: accepted (2026-10-30); 12:00 reference decided by the clinician on 2026-10-31
(ADR-0008, item 1); construction of the secondary method decided on 2026-11-01 (ADR-0010).

## Context

The DC/TMD disc criterion uses clock positions of the posterior-band junction relative to the
condyle (11:30–12:30 normal). A clock time read on a screen depends on the display: with the
face to the left, 11:30 is anterior; with the image flipped (or for the other joint displayed
as acquired), the same anatomy reads 12:30. A side or display error then silently turns a
displaced disc into a normal one.

## Decision

- Angles are computed in DICOM patient coordinates (LPS), at the condylar centre, in the plane
  of the oblique-sagittal slice: θ = atan2(d·anterior, d·up), where *up* is the 12:00
  reference projected into the slice and *anterior* is the patient's −y projected into the
  slice and orthogonalised. θ > 0 is anterior; 12:00 = 0°, 11:30 = +15°, 12:30 = −15°.
- The clock string is derived from θ (`angle_to_clock`) only for display.
- **Primary method `condyle_centre_vertical`** (decision 2026-10-31): the condylar centre is
  the centre of a circle fitted to the superior contour of the head on the central slice
  (`fit_circle`, radius kept); 12:00 = the S–I axis of the oblique-sagittal image through it
  (`frame_condyle_centre_vertical`), a proxy for the perpendicular to the Frankfort plane
  (assumption 16). It alone decides the posterior-band criterion.
- **Secondary method `eminence_slope_perpendicular`** (Shaefer et al. 2012): perpendicular to
  the line from the 12:00 point of the fossa roof to the lowest posterior point of the
  eminence base (`frame_eminence_slope_perpendicular`, which returns the vertex together with
  the frame); > 0° anterior = anterior displacement. Active construction `segment_midpoint`
  (decision 2026-11-01; Shaefer et al. 2012, §2.1 and §2.4.1): the perpendicular from the
  midpoint of that line; the angle is measured at the reference point where it meets the
  superior surface of the condyle. `through_condyle_centre` (decision 2026-10-31, angle at the
  centre) is superseded and kept as an option. Used only within the borderline band and for
  `reference_methods_disagree`.
- **Borderline band** `angle_uncertainty_deg` (5°, provisional): near +15° a disagreement
  between the methods across their limits → `method_conflict` → disc `indeterminate`.
- `frankfort_perpendicular` stays available for studies whose field of view shows porion and
  orbitale. The former condyle–eminence-apex line options were dropped by the decision.

## Consequences

- Left and right joints, mirrored or not, give the same anterior-positive angle (tested).
- An axial slice has no vertical reference and raises an error instead of returning a number.
- Each report shows the angle and clock time per computed method and which method decided.
- Head tilt in the scanner shifts the primary angle; the borderline band and the secondary
  method (independent of head tilt) limit the effect.

## Alternatives considered

- Reading the clock on the displayed image: rejected (display-dependent).
- Consensus of all methods while the reference was undecided (v1): replaced by the decision.
- Mirroring left joints to a right canon before measuring: kept for model input (plan.md),
  but the measurement itself does not depend on it.
