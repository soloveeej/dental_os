# Test data of dental-ct

Synthetic or public reference material only; no patient data.

## `ps3_15_table_e1_1.csv`

DICOM PS3.15 Annex E, Table E.1-1 "Application Level Confidentiality Profile Attributes": 621 rows, one per
attribute (tag, attribute name), with the action of the Basic Profile and of the two options dental-ct uses —
Retain Patient Characteristics and Retain Longitudinal Temporal Information with Modified Dates (`K` keep, `C`
clean / modify, empty: the Basic Profile action applies).

- Source: `standard/confidentiality_profile_attributes.json` of the `innolitics/dicom-standard` repository
  (branch `master`, which its authors regenerate monthly from the current web edition of the standard), turned
  into this CSV by keeping the fields `tag`, `name`, `basicProfile`, `rtnPatCharsOpt` and `rtnLongModifDatesOpt`.
  sha256 of the source file: `a99a35d1278e2bace8d90ff791b11aea2d45f1e3e1230388eb5224c9dbcd29e6`.
- Licence: the repository's `LICENSE.txt` is MIT (Copyright (c) 2017 Innolitics, LLC). The table itself is part of
  the DICOM Standard (NEMA); the terms for reusing its content — **verify**. Used only by
  `tests/test_anonymize.py` (the PHI audit, BT-14), never shipped.
- The edition of the standard behind this extract is not recorded in the source file — **verify** against the
  edition named in phase 3 (PS3.15, "актуальна редакція — verify на етапі 5(g)") before relying on it for
  conformity.
