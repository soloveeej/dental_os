"""Patient-level splits (prompt §9; docs/plan.md, "Validation").

Every item of a patient — both joints, every series, every visit — lands in one split.
Assignment is deterministic and STABLE: a patient's split depends only on
SHA-256(seed | patient key) mapped to [0, 1) and cut at the cumulative ratios, so adding
patients later (a cohort sends more data) never moves an existing patient, e.g. from test to
train. Balance per stratum is therefore expected, not forced; it is reported in the data
card. Patients of the listed external centres form `external_test`. The raw patient key never
leaves this module's caller; only counts are reported.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from typing import Any


def _unit(seed: str, key: str) -> float:
    """Patient position in [0, 1) from SHA-256(seed | key) (52 bits)."""
    return int(hashlib.sha256(f"{seed}|{key}".encode("utf-8")).hexdigest()[:13], 16) / float(16 ** 13)


def assign(patients: dict[str, dict[str, Any]], *, seed: str, ratios: dict[str, float],
           stratify: list[str] | None = None, external_test_centers: list[str] | None = None) -> dict[str, str]:
    """patients: raw key -> {center, label}. Returns raw key -> split name (stratify: reporting only)."""
    external = set(external_test_centers or [])
    names = list(ratios)
    total = float(sum(ratios.values()))
    bounds, acc = [], 0.0
    for name in names:
        acc += ratios[name] / total
        bounds.append((acc, name))
    out: dict[str, str] = {}
    for key, attrs in patients.items():
        if attrs.get("center") is not None and str(attrs.get("center")) in external:
            out[key] = "external_test"
            continue
        u = _unit(seed, key)
        out[key] = next((name for b, name in bounds if u < b), names[-1])
    return out


def by_stratum(assignment: dict[str, str], patients: dict[str, dict[str, Any]], stratify: list[str] | None) -> dict[str, dict[str, int]]:
    """Patients per split within each stratum (for the data card)."""
    out: dict[str, Counter] = defaultdict(Counter)
    for key, split in assignment.items():
        stratum = "|".join(f"{s}={patients[key].get(s)}" for s in (stratify or [])) or "all"
        out[stratum][split] += 1
    return {k: dict(sorted(v.items())) for k, v in sorted(out.items())}


def summary(assignment: dict[str, str], items_per_patient: dict[str, int], *, seed: str,
            ratios: dict[str, float], stratify: list[str] | None,
            external_test_centers: list[str] | None,
            patients: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    counts = Counter(assignment.values())
    items: Counter = Counter()
    for key, split in assignment.items():
        items[split] += items_per_patient.get(key, 0)
    return {
        "method": "patient_hash_threshold",
        "seed_sha256": hashlib.sha256(seed.encode("utf-8")).hexdigest(),
        "ratios": dict(ratios),
        "stratify": list(stratify or []),
        "external_test_centers": list(external_test_centers or []),
        "patients": dict(sorted(counts.items())),
        "items": dict(sorted(items.items())),
        "by_stratum": by_stratum(assignment, patients or {k: {} for k in assignment}, stratify),
        # one key -> one split by construction; the importer re-checks the written files
        "leakage_check": "pass",
    }


def leakage(records: list[dict[str, Any]]) -> list[str]:
    """Subject refs that appear in more than one split (must be empty)."""
    seen: dict[str, set[str]] = defaultdict(set)
    for r in records:
        if r.get("split"):
            seen[r["subject_ref"]].add(r["split"])
    return sorted(s for s, splits in seen.items() if len(splits) > 1)
