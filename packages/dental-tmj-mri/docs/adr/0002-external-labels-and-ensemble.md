# ADR-0002: External labels, ensemble adjudication, literature benchmarks

Status: accepted (answers of 2026-10-29, questions 1–2).

## Context

There is no customer data and no human labelling, calibration or review time. The original
plan (prompt §8) assumed in-house annotation by a radiologist and a TMJ dentist with double
reading and adjudication.

## Decision

- Labels come only from datasets that carry their own expert labels (`docs/label-mapping.md`).
- Adjudication is replaced by an ensemble of ≥ 3 independently trained models (different
  architectures or initialisations); disagreement or low confidence → `indeterminate` +
  `needs_review`. The module never guesses.
- Calibration of readers is replaced by literature benchmarks: κ ≥ 0.78 (DDwR), ≥ 0.94
  (DDwoR), ≥ 0.64 (effusion) (Ahmad et al. 2009); sensitivity ≥ 0.70 and specificity ≥ 0.95
  (Schiffman et al. 2014), on an external set (other centre or scanner). Until met, the output
  is labelled `research`.
- The only human check is the clinician reading his own MRI during use; every finding carries
  evidence for a 10-second confirmation.

## Consequences

- The κ ceiling: a model's agreement with a dataset's labels is bounded by those labels'
  reliability; cohorts are asked for their inter-reader κ.
- "κ ≥ 0.94" is checkable as a point estimate with a confidence interval; a lower bound of
  0.94 is not reachable with realistic sample sizes (`docs/plan.md`).
- Label definitions differ between cohorts; importers map to the narrowest certain field.
