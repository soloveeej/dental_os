# ADR-0001: Clock-face angle in patient coordinates

Status: accepted for implementation (2026-10-30); choice of the 12:00 reference is a pending [PARAM].

## Context

The DC/TMD disc criterion uses clock positions of the posterior-band junction relative to the
condyle (11:30–12:30 normal). A clock time read on a screen depends on the display: with the
face to the left, 11:30 is anterior; with the image flipped (or for the other joint displayed
as acquired), the same anatomy reads 12:30. A side or display error then silently turns a
displaced disc into a normal one.

## Decision

- Angles are computed in DICOM patient coordinates (LPS), at the condylar centre, in the plane
  of the oblique-sagittal slice: θ = atan2(d·anterior, d·up), where *up* is the 12:00 reference
  projected into the slice and *anterior* is the patient's −y projected into the slice and
  orthogonalised. θ > 0 is anterior; 12:00 = 0°, 11:30 = +15°, 12:30 = −15°.
- The clock string is derived from θ (`angle_to_clock`) only for display.
- Three references are implemented (`src/tmjmri/rules/geometry.py`): perpendicular to the
  Frankfort horizontal (needs porion and orbitale, usually outside a TMJ FOV), the slice
  vertical (patient superior projected into the slice), and the condylar centre → eminence apex
  line (mode "perpendicular" or "line" must be given explicitly; pending clarification).
- While `primary_reference_method` is pending, the posterior-band criterion is the consensus
  of all computable methods; disagreement → `method_conflict` → disc category indeterminate.
  When approved, the primary method decides and disagreement is still reported.

## Consequences

- Left and right joints, mirrored or not, give the same anterior-positive angle (tested).
- An axial slice has no vertical reference and raises an error instead of returning a number.
- Each report shows the angle and clock time per method, as §4.2 asks.

## Alternatives considered

- Reading the clock on the displayed image: rejected (display-dependent).
- Mirroring left joints to a right canon before measuring: kept for model input (plan.md),
  but the measurement itself does not depend on it.
