description: Independent review of stage 2 step 2
run_in_background: True
subagent_type: general-purpose

---- prompt ----
You are an independent code reviewer. You have NOT written this code. Review commit 19843c3 in the git repository at /home/claude/dental_os (package `packages/dental-ceph`, Python, CLI `dentalceph`). The commit implements "stage 2, step 2": de-identification of lateral cephalogram images (DICOM and raster) and pseudonymous IDs — `dentalceph import` and `dentalceph redact`.

Files to review (read them fully):
- packages/dental-ceph/src/dentalceph/deid.py (new, the main subject)
- packages/dental-ceph/src/dentalceph/imageio.py (refactor: `load_dicom`, `dicom_display`, `open_raster` were split out of `_read_dicom` / `_read_raster`; behaviour must be unchanged)
- packages/dental-ceph/src/dentalceph/cli.py (`cmd_import`, `cmd_redact`, parsers)
- packages/dental-ceph/src/dentalceph/measure.py, prior_journal.py (new `study` field: output name `ceph/<ID>_<study>.json`, journal keyed by (case_id, study))
- packages/dental-ceph/src/dentalceph/schema/landmarks.schema.json, ceph.schema.json, redaction.schema.json
- packages/dental-ceph/tests/test_deid.py, tests/dicom_synth.py (synthetic DICOM generator)
- The design and the decisions: packages/dental-ceph/docs/stage2.md (step 2, and questions Р1–Р6 with the clinician's decisions Р2 and Р3), docs/assumptions.md items 53–58, README.md sections «Знеособлення знімків» and «Дані пацієнтів».
- The rules this copies: packages/dental-ct/src/dentalct/anonymize.py (do not modify it) and the repository rules /home/claude/dental_os/CLAUDE.md and docs/architecture.md.

What the code must do (the clinician's decisions, verbatim intent):
- De-identification before any processing. Real images stay in the clinic or the chat. Privacy rule: no raw filenames, card numbers, dates or patient identifiers in code, tests, logs, reports, previews, docs, commit messages or model metadata. `ids.csv`, `*_private.csv`, `*mapping*.csv` never leave the clinic Mac.
- Р2 (approved): what goes on is a NEW copy made of pixels and whitelisted technical tags, not the original cleaned by a PS3.15 action table. DeviceSerialNumber only in ceph_private.csv; the device key in the manifest is a sha256 of manufacturer, model, serial number and frame size with a salt that lives only on the clinic Mac; manufacturer and model in the copy only when they match a device profile, otherwise a hash.
- Р3 (approved, options а + в): only the BurnedInAnnotation tag plus a manual confirmation by the clinician that there is no patient text (а), and blacking out in the copy the areas the clinician marked (в).
- ID rules follow dentalct.anonymize: random 8-character IDs, norm_key matching, the shared ids.csv with columns anon_id, jaw, case, source, sha256, anonymized_at; ceph rows have jaw = ceph, ceph2, ...; the manifest has no dates, only days from the first image.
- The clinician sees every point and conclusion; nothing may be silently invented (no clinical thresholds, norms or licence facts invented).

Review goals — find real defects, with evidence:
1. Privacy leaks: any path by which a patient identifier, a date, a free-text value, a file or folder name, the serial number or the raw manufacturer/model could reach the shareable folder (copies, `_view.png`, `_landmarks.json`, `manifest_ceph.csv`), the console output, exception messages, or the commit. Think about DICOM elements that could carry identifiers despite the whitelist (inside copied sequences, multi-valued elements, character sets, file meta, preamble, pixel data, palette data), PNG/TIFF/JPEG metadata, error messages, zip handling (zip slip, absolute paths, symlinks), temp files left behind on errors, files left in pending/ when a step fails, the salt file location checks.
2. Correctness of the ID rules versus dental-ct (and whether the documented extension is safe): re-runs, duplicates, tag numbering, a case mixing patients, pairs table, PatientID matching, interaction with rows written by dental-ct and aligner-seg in the same ids.csv.
3. Fidelity of the copy: does the DICOM copy display exactly like the original and give the same `image`/`scale` blocks (signed data, BitsStored < BitsAllocated, MONOCHROME1, VOI LUT, Modality LUT, palette, RGB/YBR, RLE, JPEG, odd-length pixel data, big-endian sources, raw datasets without file meta)? Raster copies: orientation, densities, 16-bit, palette/RGBA/CMYK/1-bit modes. Is the read-back self-check sound?
4. Redaction: are the regions really destroyed in the copy and the view, can a redaction be silently ineffective (e.g. for some photometric / VOI / signed / palette / RGB cases), coordinates and bounds, the pending→shared move, manifest bookkeeping, the stub sha256 update.
5. The schema/version changes and `study` plumbing (landmarks 1.1 gating, output schema 1.11, measure file naming, prior journal keying) — any regression for existing users of format 1.0 and outputs.
6. Robustness: exceptions not caught (one bad file must not stop the batch), partially written tables or manifest, Windows/macOS path issues the clinic Mac might hit, very large images (memory), non-ASCII names.
7. Test quality: do the tests actually catch the failures they claim to? Try a few deliberate breakages of deid.py in a COPY (never edit the repository files — copy the package to a scratch directory, e.g. under /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_s2/, and run the tests there with PYTHONPATH pointing at the copy's src) and report which breakages survive.

How to work:
- You may run code: `cd /home/claude/dental_os && uv run pytest packages/dental-ceph/tests/test_deid.py -q -p no:cacheprovider` runs the step tests; the venv python is /home/claude/dental_os/.venv/bin/python. Build synthetic files only (the generator tests/dicom_synth.py has fake identifiers FAKE_NAME etc.). Never use real patient data. Do NOT modify any file inside /home/claude/dental_os; write any scratch scripts and copies under /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_s2/.
- Verify each finding by running code where possible (a failing reproduction beats an argument). Mark each as CONFIRMED (reproduced) or PLAUSIBLE (reasoned, not reproduced).
- A check you did not run is "not run", never "passed".

Report format (plain text, English is fine): a numbered list of findings, most severe first, each with: severity (serious / medium / minor), file:line, what is wrong, a concrete failure scenario (inputs → wrong output), evidence (the command and its output, shortened), and a suggested fix. Then a short list of mutation results (which deliberate breakages the tests caught and which survived). Then anything you checked and found fine (one line each). Be specific and terse; no praise.
