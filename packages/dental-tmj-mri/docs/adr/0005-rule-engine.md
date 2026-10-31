# ADR-0005: Rule engine as YAML decision tables

Status: accepted (2026-10-30).

## Context

Prompt §7.6 asks for transparent, versioned DC/TMD/Wilkes rules in configuration, editable by
the clinician, with a log of which rule gave which category. Models must not be the only source
of a category (§7.5).

## Decision

- `src/tmjmri/rules/tmj_rules.yaml` holds params, domains, decision tables, aggregation rules and
  a changelog. Each rule has an id, a `when` over categorical inputs, a `then` for every output,
  optional flags (`needs_review`, reason codes), a `source`, and a status (approved/provisional).
- First match wins; every table ends with exactly one default rule. At load time the engine
  enumerates all input combinations and rejects any unreachable (shadowed) rule, so every
  combination has exactly one, intended, answer.
- Numeric thresholds live in `params`; `status: pending` means [PARAM] not approved: the value
  must be null, and code asking for it gets `ParamPending` → the output is not_assessable with
  `param_pending:<name>`. `provisional: true` marks an approved but preliminary value
  (decision 2026-10-31). `features` hold switches for rules that exist but must not run yet
  (the JMA comparison).
- The SHA-256 of the configuration text is written into every report (`rules_sha256`), with
  the list of provisional parameters.
- Measurements become categories in `criteria.py` (tested functions using the params);
  slice-level → joint-level aggregation in `aggregate.py`; assembly into schema-valid findings
  in `assemble.py`, with the rule trace attached to each finding.
- YAML gotcha guarded: unquoted yes/no become booleans; the engine rejects non-string domain
  values.

## Consequences

- Changing clinical logic = editing the YAML + bumping `rules_version`; tests and
  `tmjmri rules-check` show coverage, pending params and provisional rules.
- Enumerations in the JSON Schema are tested against the YAML domains.
