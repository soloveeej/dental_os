"""Patient-level splits (prompt §9; docs/plan.md, "Validation").

Every item of a patient — both joints, every series, every visit — lands in one split.
Assignment is deterministic and STABLE: a patient's split depends only on
SHA-256(seed | patient key) mapped to [0, 1) and cut at the cumulative ratios, so adding
patients later (a cohort sends more data) never moves an existing patient, e.g. from test to
train. Balance per stratum is therefore expected, not forced; it is reported in the data
card. The external test is a whole held-out centre or scanner, never a hash share: patients
of the listed external centres, or with any series from a listed scanner, form
`external_test` (decision 2026-11-03, item 9). The proportions of the other splits may
deviate from the ratios by up to SPLIT_TOLERANCE_PCT_POINTS; beyond that the data card says so
and the remedy is adding patients - balancing by adding, never by moving (same item). The raw
patient key never leaves this module's caller; only counts are reported.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from typing import Any

SPLIT_TOLERANCE_PCT_POINTS = 5.0   # decision 2026-11-03, item 9: +-5 %, read as percentage points (assumption 21)


def _unit(seed: str, key: str) -> float:
    """Patient position in [0, 1) from SHA-256(seed | key) (52 bits)."""
    return int(hashlib.sha256(f"{seed}|{key}".encode("utf-8")).hexdigest()[:13], 16) / float(16 ** 13)


def held_scanner(scanners: Any, held: list[dict[str, Any]]) -> bool:
    """Does any (vendor, model) of the patient match a held-out scanner (model optional)?"""
    for vendor, model in scanners or ():
        for h in held:
            if str(vendor) == str(h["vendor"]) and (h.get("model") is None or str(model) == str(h["model"])):
                return True
    return False


def assign(patients: dict[str, dict[str, Any]], *, seed: str, ratios: dict[str, float],
           stratify: list[str] | None = None, external_test_centers: list[str] | None = None,
           external_test_scanners: list[dict[str, Any]] | None = None) -> dict[str, str]:
    """patients: raw key -> {center, label, scanners}. Returns raw key -> split name
    (stratify: reporting only). A patient with ANY series from a held-out scanner goes to
    external_test with all of his items, so no patient spans two splits."""
    if set(ratios) - {"train", "val", "test"}:
        # the external test is a held-out centre or scanner, never a share of the others (A-04)
        raise ValueError(f"split ratios may name only train, val and test, not {sorted(set(ratios) - {'train', 'val', 'test'})}")
    external = set(external_test_centers or [])
    held = list(external_test_scanners or [])
    names = list(ratios)
    total = float(sum(ratios.values()))
    bounds, acc = [], 0.0
    for name in names:
        acc += ratios[name] / total
        bounds.append((acc, name))
    out: dict[str, str] = {}
    for key, attrs in patients.items():
        if (attrs.get("center") is not None and str(attrs.get("center")) in external) \
                or held_scanner(attrs.get("scanners"), held):
            out[key] = "external_test"
            continue
        u = _unit(seed, key)
        out[key] = next((name for b, name in bounds if u < b), names[-1])
    return out


def unmatched_external(patients: dict[str, dict[str, Any]], centers: list[str] | None,
                       scanners: list[dict[str, Any]] | None) -> list[str]:
    """Held-out centres or scanners of the manifest that no patient matches (a typo would
    otherwise silently leave the external test empty)."""
    out = []
    for c in centers or []:
        if not any(str(p.get("center")) == str(c) for p in patients.values()):
            out.append(f"center:{c}")
    for h in scanners or []:
        if not any(held_scanner(p.get("scanners"), [h]) for p in patients.values()):
            out.append("scanner:" + "/".join(str(h[k]) for k in ("vendor", "model") if h.get(k) is not None))
    return out


def by_stratum(assignment: dict[str, str], patients: dict[str, dict[str, Any]], stratify: list[str] | None) -> dict[str, dict[str, int]]:
    """Patients per split within each stratum (for the data card)."""
    out: dict[str, Counter] = defaultdict(Counter)
    for key, split in assignment.items():
        stratum = "|".join(f"{s}={patients[key].get(s)}" for s in (stratify or [])) or "all"
        out[stratum][split] += 1
    return {k: dict(sorted(v.items())) for k, v in sorted(out.items())}


def proportions(counts: dict[str, int], ratios: dict[str, float]) -> dict[str, Any]:
    """Realised share of each hash split vs its ratio, in percentage points (external_test,
    a held-out centre or scanner, is not a hash share and is left out)."""
    n = sum(v for k, v in counts.items() if k in ratios)
    total = float(sum(ratios.values()))
    if n == 0 or total <= 0:
        return {"tolerance_pct_points": SPLIT_TOLERANCE_PCT_POINTS, "deviation_pct_points": {},
                "check": "not_applicable"}
    dev = {k: round(100.0 * counts.get(k, 0) / n - 100.0 * r / total, 2) for k, r in ratios.items()}
    ok = all(abs(v) <= SPLIT_TOLERANCE_PCT_POINTS for v in dev.values())
    return {"tolerance_pct_points": SPLIT_TOLERANCE_PCT_POINTS, "deviation_pct_points": dev,
            "check": "pass" if ok else "fail"}


def summary(assignment: dict[str, str], items_per_patient: dict[str, int], *, seed: str,
            ratios: dict[str, float], stratify: list[str] | None,
            external_test_centers: list[str] | None,
            patients: dict[str, dict[str, Any]] | None = None,
            external_test_scanners: list[dict[str, Any]] | None = None,
            mm_items: dict[str, int] | None = None) -> dict[str, Any]:
    counts = Counter(assignment.values())
    items: Counter = Counter()
    for key, split in assignment.items():
        items[split] += items_per_patient.get(key, 0)
    out = {
        "method": "patient_hash_threshold",
        "seed_sha256": hashlib.sha256(seed.encode("utf-8")).hexdigest(),
        "ratios": dict(ratios),
        "stratify": list(stratify or []),
        "external_test_centers": list(external_test_centers or []),
        "external_test_scanners": [dict(h) for h in (external_test_scanners or [])],
        "patients": dict(sorted(counts.items())),
        "items": dict(sorted(items.items())),
        "proportions": proportions(dict(counts), ratios),
        "by_stratum": by_stratum(assignment, patients or {k: {} for k in assignment}, stratify),
        # one key -> one split by construction; the importer re-checks the written files
        "leakage_check": "pass",
    }
    if mm_items is not None:
        # items whose mm outputs can be derived (pixel known and <= 0.7 mm); only these enter
        # a test set for mm metrics (decision 2026-11-03, item 4)
        out["mm_metric_items"] = {k: v for k, v in sorted(mm_items.items()) if k is not None}
    return out


def leakage(records: list[dict[str, Any]]) -> list[str]:
    """Subject refs that appear in more than one split (must be empty)."""
    seen: dict[str, set[str]] = defaultdict(set)
    for r in records:
        if r.get("split"):
            seen[r["subject_ref"]].add(r["split"])
    return sorted(s for s, splits in seen.items() if len(splits) > 1)
