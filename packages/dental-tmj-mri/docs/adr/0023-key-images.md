# ADR-0023: Stage R, part 3 — key images with their overlay

Status: accepted as our design within ADR-0007 (2026-11-13); decision 8 extended the same day
by ADR-0024 (the frames of enhanced MR images). The display defaults below and the 13 new words
of the glossary (0.3.0) wait for the clinician's word. No clinical value, threshold or norm is
added; nothing in section 4 of the clinical definitions changes.
Context: ADR-0007 (the human-readable report with key slices as PNG with overlays; the light
viewer: a slice with its overlay); prompt §7.8 (the report with key slices and overlays),
section 5 («Помилка сторони = критичний дефект, блокує звіт»), section 14 (synthetic data only
for tests, labelled); the answers of 2026-10-29 (each finding with its evidence, «щоб лікар за
10 секунд підтвердив або відхилив»); ADR-0001 (the clock: with the face to the left, 11:30 is
anterior); ADR-0009 (the joint box and its temporal anchor); ADR-0020–ADR-0022 (the report,
the glossary, the review page); the constraint «PHI не потрапляє в логи, тести, назви файлів,
commit'и». Needs neither data nor GPU: the overlay contract is fixed now, and stage (а) fills
it with its landmarks and masks.

## Decisions

| # | Decision | Implementation |
|---|---|---|
| 1 | A key image is the key slice on its own voxel grid: cropped, then enlarged by a whole number (nearest neighbour, at most 8 times, about 512 screen pixels on the longer side; a non-square pixel keeps its aspect), never interpolated or resampled, so every voxel stays a visible block. Only the grey levels are scaled, to the 1st–99th percentile of the crop — a display setting, not a measurement | `report/keyimage.py`: `render_key_image`, `TARGET_PX`, `MAX_SCALE` |
| 2 | One display convention for every joint: a sagittal slice with the patient's front on the left and the top up — with the face to the left, 11:30 is anterior, so the clock of the report reads on the image (ADR-0001); a coronal or axial slice in the radiological convention (the patient's right on the viewer's left; axial with the front up). The slice is only transposed or flipped to get there; its plane is the patient axis its normal is closest to | `SCREEN`, `EDGE_LETTERS`, `SliceGeometry.plane`, `Display.for_slice` |
| 3 | The overlay contract (findings 0.11.0): a key-slice evidence item may carry `overlay` — points (condylar centre and apex, fossa roof, eminence apex and the lowest posterior point of its base, the junction of the posterior band, Shaefer's reference point), lines (the 12:00 line of each reference method, the line from the condylar centre to the posterior band) and contours (condyle, disc, effusion, temporal bone), each in patient coordinates (LPS, mm). The assembler fills it with the landmarks it has — the condylar centre, the fossa roof, the eminence apex and Shaefer's point — and stage (а) adds the rest. `slice_index` is now defined in the schema: 0-based along the slice normal, ascending | `tmj_findings.schema.json` (`$defs.lps_mm`, `evidence_item.overlay`, `image_ref` pattern), `assemble._overlay`, `_key_slices` |
| 4 | Every element is mapped through the slice's own geometry (position, orientation, pixel size). An element farther from the slice's plane than half the spacing between neighbouring slice centres (half the slice thickness for a single slice) is not on this slice; one outside the image is not either; without a pixel size nothing can be placed. Such an element is not drawn but named (`off_slice`, `outside_image`, `pixel_size_unknown`), and no image is made that leaves out part of its overlay (exit 1): nothing measured on another slice is ever drawn on this one | `SliceGeometry.to_pixel`, `KeyImage.not_drawn`, `make_key_images` |
| 5 | The badge is the side of the pixels. The corner badge R or L is the joint's side, and before an image is made that side must be the side the inventory gives the slice's series — for one series that holds both joints in two sagittal slabs, the side of the slab nearer the slice. A series of the other joint, a side unknown or in conflict, or a series without slabs that holds both joints in one image gets no image (exit 2, the code of a side conflict of the inventory; nothing written) | `check_side`, `SideConflict`; `tmjmri key-images` exit 2 |
| 6 | What else is drawn: the patient's directions at the edges (A/P and S/I; R/L on coronal and axial slices), a 10 mm scale bar (none without a pixel size), «SYNTHETIC» on the images of synthetic findings; no other text — the legend, in the words of the glossary, is under the image. Letters come from a built-in 5 × 7 bitmap font, so the pixels are the same on every machine. Each element has its colour and marker (points), dashes (the 12:00 lines) or a closed outline (contours) | `_GLYPHS`, `_draw_text`, `COLOURS`, `MARKERS` |
| 7 | The crop: with the fossa roof and the eminence apex, the joint box of ADR-0009 (50 mm anterior-posterior and superior-inferior, 40 mm left-right) around `temporal_anchor`; otherwise around the condylar centre; otherwise the whole slice | `_anchor`, `BOX_BY_AXIS` |
| 8 | The slice comes from the classic (single-frame) MR images of the series' reference (one stack of a multi-echo or Dixon series), ordered along the slice normal, ascending; the stored values scaled by RescaleSlope and RescaleIntercept. Refused (exit 1): slices of different orientations, repeated positions (a dynamic series or a repeated acquisition — an index would not name one slice), an index outside the stack, a slice without its position or orientation. Multi-frame (enhanced) objects were refused here at first; since ADR-0024 their frames are slices like any other | `dicom_stack_slice`, `REPEATED_POSITION_MM` (engineering) |
| 9 | An image is identified by the SHA-256 of its pixels (`"RGB"`, width and height, the RGB bytes), not of the PNG's bytes, so the identity does not depend on the compressor. The file is `images/<sha256>.png` next to the findings and the evidence names it (`image_ref`); the PNG has no text, time or other metadata chunk. The report and the review page check every image against its name: a missing one is named («зображення … не знайдено поруч із висновками»), a changed one or one that is not a PNG is named and not shown («… змінено після аналізу»). Pillow, which reads and draws the images, becomes a dependency of the package (it was an extra), so a missing library is never reported as a changed image | `content_sha256`, `png_content_sha256`, `document._Builder.figure`; `pyproject.toml` |
| 10 | The command `tmjmri key-images <findings> <DICOM folder> --salt <salt of the inventory> --out <dir>`: the series by their references (the inventory of the folder with that salt — another salt finds none, exit 1), every key slice rendered and checked, then the images and the findings (with `image_ref` and their report text rendered again) written, the findings through a temporary file; nothing is written when any check fails. Findings with a review history are refused (exit 5): the images change the findings the review is bound to. The cloud folder is refused (exit 5) | `write_key_images`, `cli.cmd_key_images` |
| 11 | The pages: `report`, `review-page` and `review-apply` take the images from `--images` or from the folder `images` next to the findings, and show each in the row of its item — the image (its alternative text names the item, the series and the slice), then the legend of its overlay in the words of the glossary. A notice above the items says how the images are shown (the side badge, the front on the left, the scale). In print an image is at most 60 mm wide. Images are embedded (`data:`): the pages' content security policy allows no other source | `report.load_images`, `image_refs`; `document.Figure`; `render._figure_html` |
| 12 | The words: glossary 0.3.0, a draft — 17 new entries: the four landmarks already named in the clinician's texts verbatim (центр виростка, дах ямки — his decisions; верхівка виростка, вершина горбка — prompt §7.4) and 13 of ours (`proposed`): the notice on the convention, the two image problems, the alternative text, the base of the eminence, the junction of the posterior band («заднє потовщення», as approved), Shaefer's point, the two lines and the four contours | `glossary.yaml` (0.3.0) |

## Our defaults that need the clinician's word

- The display convention of decision 2: both joints with the face to the left on sagittal
  slices, whatever way a series was stored (a slice stored with the face to the right is
  flipped for display only; no measurement changes), coronal slices radiological.
- The crop of decision 7 (the joint box of ADR-0009) and the window of decision 1 (1st–99th
  percentile of the crop).
- The colours and markers of the overlay (decision 6), and the 13 proposed words.

## Checks

- 442 tests pass on Python 3.13; on Python 3.11 with the locked versions 440 pass and the two
  browser tests are skipped (Playwright is not among the locked dependencies) — 416 before; 26
  new in `tests/test_key_images.py`; changed: the version pins (findings 0.11.0, glossary
  0.3.0), the committed examples compared by their pixels (images) and by their pages with the
  embedded images reduced to their pixel hash. pyflakes clean; rules unchanged (0.6.0); the
  synthetic examples regenerated with four key images (`examples/images/`), shown in the
  example reports and review pages.
- The tests (synthetic data only): the display convention for a sagittal slice stored in four
  orientations and for coronal and axial slices stored in two each; a marker on the voxel its
  point lies in, uncropped and in the joint
  box; elements off the slice, outside it or without a pixel size not drawn and named; every
  kind of element drawn; the badge, the label and the scale where they belong; the crop size;
  the same image for the same input, no metadata chunk; the order of slices along the normal
  from files written in a shuffled order; refused stacks; the command on a synthetic study of
  four series (each joint, both joints in one series, a repeated acquisition) — an image of
  each joint, the side check (exit 2), the refusals (exit 1 and 5) with nothing written; the
  report and the review page with an image, a missing one, a changed one and one that is not
  a PNG, and a missing imaging library reported as such, never as a changed image; every new
  word shown on a page; the review page in Chromium loading its images under
  its content security policy.
- Mutation run: 40 safeguards removed one at a time — the overlay on its slice (an element off
  the plane, an unknown plane tolerance, an element outside the image, no pixel size, the
  tolerance being half the slice spacing, no image that leaves an element out); the place of a
  mark (the voxel's centre, the crop); the display convention (the transpose, both flips); what
  every image carries (the side badge, the synthetic label, a side that is R or L); the side of
  the pixels (the check made at all, the series' own side, the slab of the slice, a conflict,
  both joints in one image, an unknown side, a series not in the inventory, exit 2); the slice
  (one orientation, the order along the normal, repeated positions, single frames, the index
  inside the stack); the command (a review begun — by its status, its items, its reviewer, its
  audit log —, the series of this inventory, `image_ref` set, the report text rendered again,
  the cloud folder); the pages (the image checked against its name, a missing image named, a missing
  imaging library not taken for a changed image, the legend); the assembler filling the overlay. Every removal makes a test fail.

## Open (the gate of stage R)

- The landmarks and masks of stage (а) fill the overlay (contours, the posterior band, the
  12:00 lines); the confirmation in about 10 seconds is measured with them, in the formative
  self-check of the review page (R8).
- Multi-frame (enhanced) MR objects: done the same day (ADR-0024).
- The clinician's word on the defaults above, the 13 + 30 proposed words, assumptions 41–42
  and the two defaults of ADR-0022, and whether the review's rules go into section 4.14.
