description: Independent review of stage-2 image reader
run_in_background: True
subagent_type: general-purpose

---- prompt ----
You are an independent reviewer of new code in the Python package `dental-ceph` (import `dentalceph`, lateral cephalogram analysis) in the uv workspace /home/claude/dental_os (package dir /home/claude/dental_os/packages/dental-ceph). You did not write it. Do NOT edit repository files; put scratch scripts/files only under /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_s2/ (create it). The machine has 2 CPUs shared with a long background job: run only targeted tests (`cd /home/claude/dental_os && uv run pytest packages/dental-ceph/tests/test_imageio.py -q -o addopts="" -p no:cacheprovider`) or small `uv run python` scripts — never the whole suite.

## Under review (stage 2, step 1)
- `packages/dental-ceph/src/dentalceph/imageio.py` (new): reads a cephalogram — DICOM DX/CR/SC via pydicom 3.0.2 (uncompressed), TIFF 8/16, PNG, JPEG, BMP via Pillow 13 — into a display array (grey pipeline per DICOM PS3.4: Modality LUT → VOI LUT or window → MONOCHROME1 inversion) plus whitelisted technical metadata, and `input_blocks()` builds the `image` and `scale` blocks of the landmarks input file (schema `src/dentalceph/schema/landmarks.schema.json`, format now 1.1 with new enum values `png_phys`, `bmp_resolution`, `dicom_sid_sod` — see `git diff -- packages/dental-ceph/src/dentalceph/schema/landmarks.schema.json`).
- Tests: `tests/test_imageio.py`, helper `tests/dicom_synth.py` (synthetic DICOM writer).
- Plan with the open questions Р1–Р6: `docs/stage2.md`.

The scale CLASS (A/B/C) is decided by existing code `measure._scale_class` / `measure.frame_from_input` (src/dentalceph/measure.py ~lines 108–280); `input_blocks` must only transfer tags faithfully so that measure decides correctly. Read `_scale_class` and the schema descriptions of `image` and `scale` to know what each field means (e.g. for method `pixel_spacing` the DICOM PixelSpacing goes AS IS; for other methods `pixel_spacing_mm` must already be in the mid-sagittal plane, i.e. ImagerPixelSpacing / M).

## Rules of the project that the code must respect
- De-identification before any processing; real images never leave the clinic. This module must expose no patient identifiers: only whitelisted technical tags; free text (Pixel Spacing Calibration Description) and the device serial number only as presence booleans. No raw filenames, dates or identifiers in outputs.
- Never invent clinical thresholds or facts about standards; anything uncertain must be marked as a question. Check the DICOM/TIFF/PNG/JFIF/EXIF facts the code relies on (e.g. PixelSpacing order [row spacing, column spacing]; PixelAspectRatio = vertical\horizontal; PatientOrientation first value = direction of the row axis (left→right), so "A" means the face looks right; MONOCHROME1 = minimum is white; Presentation LUT Shape; the LINEAR window function; VOI LUT descriptor semantics incl. 8-bit LUT packing; TIFF ResolutionUnit default; JFIF unit 0 = aspect only; PNG pHYs unit 0; EXIF orientation 5–8 swap axes; (0018,1114) = SID/SOD; SOP Class UIDs) — use your knowledge and, where you can, pydicom/Pillow source in /home/claude/dental_os/.venv. Do not fetch web pages that require permission; if you cannot verify a fact, say "not verified".

## What to look for (verified findings only)
- Wrong geometry: swapped row/column spacings or aspect (y/x) anywhere (DICOM tags, DPI, EXIF rotation), wrong magnification handling, wrong D = SID/M, wrong method choice per decision А1 order (ruler → PixelSpacing → ImagerPixelSpacing with magnification → none), cases where measure would then get a wrong class or a wrong spacing (demonstrate with `frame_from_input`).
- Grey pipeline errors: VOI LUT normalisation, windowing range with rescale/signed data, MONOCHROME1 + VOI, Presentation LUT handling, colour images, 16-bit rasters, palette/1-bit PNGs, display dtype/shape.
- Robustness: malformed tags (empty strings, wrong VM, zero/negative spacing, non-numeric), DICOM without preamble, multi-frame, compressed transfer syntax error path (can you construct one cheaply, e.g. set a JPEG transfer syntax UID on uncompressed data?), large images, `ImageReadError` codes; anything that can raise an unhandled exception from realistic input.
- Leaks: any identifying value reaching `meta`, `notes` or the blocks (the tests write a fake name/ID/date/institution/serial — try more: OtherPatientIDs, private tags, ImageComments, StationName, a description containing a name).
- Schema validity of the blocks for all paths; whether the 1.1 schema change is backwards compatible.
- Test quality: tests that would pass with a wrong implementation (e.g. symmetric aspect values hiding a y/x swap), missing cases. 

## Output
Findings ranked serious / medium / minor, each with file:line, one-sentence statement, and a concrete failing scenario with the exact script/command you ran and its output. Then a short list of what you checked and found correct, with evidence. No style nits; mark anything unverified as "not verified".
