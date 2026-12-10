# Independent review — dental-ct 0.2.0.dev8, age rules of 08.11.2026 evening (uncommitted, base d953299)

Saved by the main session from the reviewer's hand-back (the reviewer could not write files in this environment).

Result: not ready to commit as is. 0 critical, 4 serious, 16 minor. Suites and checks pass (dental-ct 398 passed,
1 skipped, 1 deselected; root 31 passed; check-config ok; ruff F,E9 clean; private-file guard rc 0). 19 of 69
mutants survive (3 canaries killed). Mutant data: work/results.json; logs: work/logs/; probes: work/.

## Serious
- S1. Every bare PatientAge, also under 18, is `unreadable` (volmeta.header_age; migrate patient_without_export;
  README) - the user's text says "від 18". A certain minor's "15" loses its age and a doctor's adult age can replace
  it; migrate drops earlier `015Y`. Fix: under 18 keep `0NNY` known with AGE_NO_UNIT + MINOR_IN_YEARS; migrate keeps a
  known age under 18 even with AGE_NO_UNIT.
- S2. A corrected doctor's age never reaches predict's outputs; an existing record is replaced silently (predict copies
  the record once, also when the header's age decided; analyze/meshes read only the copy). Probe: 034Y -> predict ->
  corrected 15Y -> analyze not blocked, meshes 36. Fix: --age refuses to change an existing record without
  --replace-age; on replace say predict/run must be made again; predict copies only when the doctor's age was used.
- S3. The device rule leaves no trace (sidecar identical to a real header age), its check can pass on adults alone (an
  export path that drops the unit writes children in months), withdrawal never reaches existing outputs. Fix: a
  manifest warning and an age_source for the rule (guard whitelists accept them); age-units counts minors separately;
  the pass criterion is the user's (Q2).
- S4. Tests do not pin the safety rules: survivors C3, C6, D1, D2, HF2-HF6, ME1, AU1, AU2, AU4, AU10, AU11, MI1, MI3,
  MI10, RE1. Defence in depth: assess treats a present but unparsable age as unreadable; patient_age accepts only AS
  doctor ages.

## Minor
- m1 share guard's warning whitelist lacks five new age warnings (deface.py) - build it from volmeta.AGE_WARNINGS.
- m2 AGE_BIRTH_UNREADABLE and AGE_BIRTH_IMPLAUSIBLE contain "; " (the manifest separator).
- m3 a v2 manifest row whose sidecar is not in the folders keeps its v2 age and old texts.
- m4 without the export migrate keeps a v2 date-derived age where v3 would find a cross-18 conflict (document / Q5).
- m5 the bare-number conflict check considers only n < 18 (a bare 150 or 215 with adult dates gives the adult age).
- m6 unitless_years raises AttributeError on a non-mapping patient_age / unitless_check.
- m7 check-config accepts list match strings (never match) and a non-boolean switch.
- m8 age-units: a missing path exits 0; counts series, not studies; StudyDate only; no catch-all handler.
- m9 the de-identified-export refusal relies on one flag (also (0012,0063) / (0012,0064)).
- m10 --age accepted for a clinic volume without the anonymiser's sidecar (Q3).
- m11 the doctor's age only through a new orientation confirmation (a confirm-age command).
- m12 a bad --config gives an opaque error in anonymize and migrate.
- m13 README «Перевірено» still describes dev7.
- m14 observation: PatientAge 000Y reads as a known minor (fail-safe).
- m15 observation: analysis/pipeline library path ignores the doctor's age (fail-safe).
- m16 the Primescan scan-date check is recorded nowhere (note: it is in dental-seg docs/STATUS.md, commit d953299).

## Questions for the user
Q1 bare number under 18: the user's text (known minor) or unreadable. Q2 what the device rule's check must cover
(number of dated studies, minors among them). Q3 --age for a clinic volume without a sidecar. Q4 a bare number
implausible as years with adult dates. Q5 earlier date-derived ages without the export: known or unverified.

## Mutants (survivors in capitals)
K1-K3 killed; C1 C2 killed, C3 SURVIVED, C4 C5 killed, C6 SURVIVED, C7-C11 killed; H1-H4 killed; B1-B5 killed;
D1 D2 SURVIVED, D3 killed; HF1 killed, HF2-HF6 SURVIVED, HF7 killed; PA1 PA2 killed; CO1 CO2 killed; PR1 PR2 killed;
AN1 killed; ME1 SURVIVED; PI1 killed; AU1 AU2 SURVIVED, AU3 killed, AU4 SURVIVED, AU5-AU9 killed, AU10 AU11 SURVIVED,
AU12 killed; G1-G3 killed; P1-P3 killed; MI1 SURVIVED, MI2 killed, MI3 SURVIVED, MI4-MI9 killed, MI10 SURVIVED,
MI11 killed; RE1 SURVIVED.

The full text of the hand-back (probe table, evidence, commands, not-checked list) is in the session transcript.
