# Mapping external labels to the findings schema (provisional)

There are no in-house annotators, so every training or test label comes from an external
dataset. Each source uses its own vocabulary; this table states how it maps to the fields of
`tmj_findings.schema.json`. Rows are provisional until a sample of each dataset is received;
the importer of each dataset (stage 1) must check the mapping on real files and fail loudly on
any unknown label value. Since stage 1 the mapping is written into the dataset's manifest
(`src/tmjmri/datasets/manifests/`, ADR-0009) and applied by `tmjmri dataset import`.

| Source | Native label (as published) | Maps to | Notes |
|---|---|---|---|
| RDC/TMD Validation Project (Ahmad et al. 2009) | normal, ADD with reduction, ADD without reduction, disc not visible, indeterminate | `disc_closed.summary`: normal, ddwr, ddwor, not_visible, indeterminate | Same definitions as ours: the reference set for (а) |
| | effusion absent / slight / frank (T2) | `effusion.rdc_tmd`; `effusion.binary` = present only for frank | (б); binary as decided on 2026-10-31 (item 2) — the RDC/TMD definition; the module's own operational criterion since 2026-11-03 is the Table-2 image criterion of Ahmad & Schiffman 2016, which these labels do not carry (ADR-0011); no Larheim grade from these labels |
| | OA normal / indeterminate / OA on MRI and on CT | `osseous.djd_category` with `modality_basis` MRI_suspicion or CT | (в): CT is the reference |
| | condylar translation less than / to / beyond apex | `condyle_mobility.translation_category` | |
| Yu et al. 2024 | normal or ADD, closed and open mouth (image level) | closed: normal → `disc_closed.category` normal; ADD → displaced. Open, for joints displaced at closed mouth: normal → reduction yes; ADD → reduction no | Pair closed and open images of the same joint; otherwise only closed-mouth position is usable. Opening adequacy is not in these labels: `opening_adequacy = not_assessable` unless translation can be measured on the images |
| Lee et al. 2022 | ADD detection (details pending) | `disc_closed.category` displaced / normal | |
| Dong et al. 2021 | ADDwR / ADDwoR confirmed by arthroscopy or surgery | `summary` ddwr / ddwor | Surgical reference: use as an external test, not for training |
| TISC (Ju et al. 2026) | disc masks on PD slices; mouth-opening-limitation flag | disc segmentation target (stage а) | The MOL flag is clinical (< 40 mm) and is **not** a target: MRI does not determine the DDwoR subtype |
| Ito et al. 2022 | disc masks (PD); patient / control | disc segmentation; control → normal | |
| Liu et al. 2025 | masks of disc, condyle, glenoid fossa | segmentation targets | |
| IXI, SynthRAD2025 (A, C), HaN-Seg | no TMJ labels | self-supervised pre-training; MR→CT for bone | NC/ND terms apply (data-licenses.md) |
| Cevidanes TMJ OA CBCT | condylar OA progression (CBCT) | (в′) `osseous` on CBCT | verify licence |

Rules for every importer:

- Keep the native label next to the mapped one; store raw measurements where they exist.
- Labels that do not map exactly (for example "ADD" without open-mouth information) map to the
  narrowest field that is certain (`disc_closed.category = displaced`), never to a guess about
  reduction.
- For κ against a dataset's labels, `not_visible`, `indeterminate` and other excluded classes
  are left out as in Ahmad et al. 2009 ("Data Analysis"), and the exclusions are reported.

How the importer applies these rules (ADR-0009):

- Label targets are limited to the rule domains: `disc_closed.category`, `disc_closed.summary`,
  `disc_closed.position_detail`, `disc_open.iz_position` (IZ at open mouth: between / anterior /
  posterior), `disc_open.reduction`, `condyle_mobility.translation_category`, `effusion.rdc_tmd`,
  `effusion.larheim`, `effusion.binary`, `bone_marrow.category`, `osseous.djd_category`.
- Image-level labels of closed and open mouth (Yu et al. 2024 row) give a joint-level reduction
  only when the joint has exactly one labelled closed and one labelled open image: closed
  normal → `not_applicable`; closed displaced + open IZ between → `yes`; + open IZ anterior →
  `no`. Otherwise no reduction is derived and the reason is recorded.
- Mask values are recoded to fixed structure codes: background 0, disc 1, condyle 2, fossa 3,
  eminence 4, temporal bone 5, effusion 6, ignore 255. Only finite integer mask values are
  accepted; a mask must lie on its image's grid (axis flips and permutations are reoriented
  exactly, anything else excludes the item): labels are never resampled or rounded. Where the
  image is defaced, its mask is set to `ignore` beyond the same cut plane.
- A clinical flag that is not a target (e.g. the TISC mouth-opening-limitation flag) is kept as
  a native value only (`keep_only`); its values must still be listed in the map (each with no
  target), so source free text never reaches the output and an unknown value stops the import.
