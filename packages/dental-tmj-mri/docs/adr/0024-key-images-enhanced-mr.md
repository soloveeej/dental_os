# ADR-0024: Key images from enhanced (multi-frame) MR images

Status: accepted as our design within ADR-0023 (2026-11-13). No clinical value, threshold or
norm is added; nothing in section 4 of the clinical definitions changes.
Context: ADR-0023 refused multi-frame (enhanced) MR images — «their frames are not shown yet» —
while the inventory already reads them (ADR-0004: pydicom reads the Enhanced MR functional
groups; `ingest/dicomio.py`). Philips and other scanners export Enhanced MR Image Storage
(1.2.840.10008.5.1.4.1.1.4.1): one file, one frame per slice, each frame's geometry in its
functional groups (PS3.3 C.7.6.16: a per-frame functional group holds what differs between
frames, the shared groups what does not). Prompt section 5: «Помилка сторони = критичний
дефект, блокує звіт». The constraint «PHI не потрапляє в логи, тести, назви файлів, commit'и».

## Decisions

| # | Decision | Implementation |
|---|---|---|
| 1 | A frame of an enhanced MR image is a slice like a classic image: its orientation (Plane Orientation), position (Plane Position), pixel size and thickness (Pixel Measures), rescale (Pixel Value Transformation) and laterality (Frame Anatomy: FrameLaterality) come from its own per-frame functional groups, else from the shared ones. A frame without its position or orientation is refused; a multi-frame image without functional groups is refused — its frames have no geometry of their own | `report/keyimage.py`: `_frames_of` |
| 2 | One stack, whatever the files: all slices of a series reference — classic images and the frames of any number of enhanced images — are ordered along the slice normal, and the rules of ADR-0023 hold for them all: one orientation, no repeated positions, the index inside the stack, the plane tolerance from the spacing between neighbouring slices. An enhanced image with several echo times in its frames is one stack for the inventory (its known limitation, ADR-0004) and so repeats positions: refused, as any dynamic or repeated acquisition | `dicom_stack_slice` |
| 3 | Only the chosen slice's pixels are read: the headers first, then that one frame alone (pydicom's frame reader), rescaled by its own slope and intercept; a MONOCHROME1 image is negated, so the display window shows it as stored; a slice that is not one greyscale image is refused; pixels that cannot be decoded (a compressed transfer syntax without its decoder, broken data) are refused with a message that names the transfer syntax and never the file | `_pixels_of`, `StackSlice` |
| 4 | The slice's own laterality joins the side check of ADR-0023 (decision 5): ImageLaterality and Laterality of a classic image, FrameLaterality of a frame — R or L when a tag names one («U» and «B» name none), both («RL») when the image's two tags disagree. When it names a side, it must be the joint's side; otherwise no image is made (exit 2) | `check_side(..., laterality)`, `make_key_images` |

## Checks

- 449 tests pass on Python 3.13; on Python 3.11 with the locked versions 447 pass and the two
  browser tests are skipped — 442 before; 7 new, and the tests of the slices adapted to the
  slice object. pyflakes clean; rules unchanged (0.6.0); the examples unchanged.
- The tests (synthetic data only): the frames of an enhanced image stored in a shuffled order,
  with the geometry shared or per frame; each frame's own rescale and laterality, a classic
  image's ImageLaterality and Laterality, and two tags that disagree; the frames of an enhanced
  image and classic images of one series as one stack; refused stacks — orientations, frames
  without functional groups, a frame without its position, repeated positions classic and
  enhanced, a classic image without its position; MONOCHROME1; pixels that cannot be decoded
  refused without the file's name; a colour image refused; the side check with the slice's own
  laterality; end to end, the enhanced series of the right joint gives the very image of its
  classic twin, and a slice of the right joint's series tagged as the left one gets no image
  (exit 2) while its untagged neighbour does.
- Mutation run: 20 safeguards removed one at a time — the frames (their own groups before the
  shared ones, their position and orientation, frames without functional groups, a classic
  image's position), the laterality (of a frame, of a classic image, two tags that disagree),
  the pixels (the frame read alone, the rescale, MONOCHROME1, one greyscale image, undecodable
  pixels refused, the file never named), the stack as rewritten (one orientation, the order
  along the normal, repeated positions, the index inside the stack, the tolerance) and the
  side (the slice's own laterality checked, and passed on by the command). Every removal makes
  a test fail.

## Open

- Per-frame echo times and per-frame orientations of different planes are not split into
  stacks by the inventory (ADR-0004, ADR-0009); when a cohort needs it, the split goes there
  first, and the key images follow its references.
