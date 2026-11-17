"""Norm selection and comparison.  Norms come only from configs/norms/*.yaml (one set is default).

* mean + sd → z and status (threshold from rules/interpretation.yaml, provisional until confirmed);
* mean without sd, target (treatment goal) → shown for reference with the deviation, no z;
* range → «in range / below / above»;
* linear norms: the measurement (true mid-sagittal mm) is put on the scale of the norm sample,
  x·m, where m is that sample's magnification; unknown m → policy ``no_z`` (default: no z, no
  deviation, no range verdict) or ``assume`` (an interval of m);
* the same guards apply to every kind of entry: a value measured from a fallback point, a norm marked
  ``no_z`` (e.g. no source) or a linear norm of unknown magnification is never judged against it;
* the age of the set's population (``population_age_years``; аудит 17.11, P1-03, РЛ-1 а): an entry without its own
  age band is the norm of patients of that age.  A patient outside it, or of unknown age, still gets the norm, the
  deviation and z — but no status «норма / ↑ / ↓» (``reference_only``, reason ``norm_population_mismatch`` /
  ``norm_population_age_unknown``); the block says so in ``population``.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class NormChoice:
    set: str
    measurement: str
    selection: str                 # selected | needs_sex | needs_age | no_entry_for_patient | no_norm
    entry: dict | None = None
    meta: dict = field(default_factory=dict)
    population: dict | None = None      # {"age_years": [lo, hi], "patient": inside | outside | age_unknown}


POPULATION_REASONS = {"outside": "norm_population_mismatch", "age_unknown": "norm_population_age_unknown"}


def population_match(band, age) -> str:
    """Where the patient stands against the age of the norm sample, [from, to], both ends included."""
    lo, hi = band
    if age is None:
        return "age_unknown"
    return "outside" if (lo is not None and age < lo) or (hi is not None and age > hi) else "inside"


_META_KEYS = ("source", "population_uk", "verify", "decided", "note_uk", "magnification", "no_z", "alternatives")


def _matches(e: dict, sex, age):
    """(matches, needs) — needs is 'sex' / 'age' when the entry needs data we do not have.
    Age bands include both ends, [from, to]; check-config forbids bands that touch or overlap."""
    if e.get("sex") is not None:
        if sex is None:
            return False, "sex"
        if e["sex"] != sex:
            return False, None
    if e.get("age") is not None:
        lo, hi = e["age"]
        if age is None:
            return False, "age"
        if (lo is not None and age < lo) or (hi is not None and age > hi):
            return False, None
    return True, None


def select(cfg, set_name: str, mid: str, sex=None, age=None) -> NormChoice:
    ns = cfg.norm_sets.get(set_name)
    if ns is None:
        raise KeyError(f"немає набору норм «{set_name}»")
    n = (ns.get("norms") or {}).get(mid)
    if n is None:
        return NormChoice(set_name, mid, "no_norm")
    meta = {k: n[k] for k in _META_KEYS if k in n}
    full, needs = [], set()
    for e in n.get("entries") or []:
        ok, need = _matches(e, sex, age)
        if ok:
            full.append(e)
        elif need:
            needs.add(need)
    if full:
        # most specific entry first; check-config forbids two equally specific matching entries
        full.sort(key=lambda e: -((e.get("sex") is not None) + (e.get("age") is not None)))
        # аудит 17.11, P1-03: an entry with no age band of its own is the norm of the set's population — whether
        # the patient belongs to it goes with the choice (an entry with its own band was matched by it above)
        band = ns.get("population_age_years")
        pop = None
        if band is not None and full[0].get("age") is None:
            pop = {"age_years": [band[0], band[1]], "patient": population_match(band, age)}
        return NormChoice(set_name, mid, "selected", full[0], meta, pop)
    if "sex" in needs:
        return NormChoice(set_name, mid, "needs_sex", None, meta)
    if "age" in needs:
        return NormChoice(set_name, mid, "needs_age", None, meta)
    return NormChoice(set_name, mid, "no_entry_for_patient", None, meta)


def z_status(z: float, thr: float) -> str:
    if z > thr:
        return "high"
    if z < -thr:
        return "low"
    return "normal"


def _range_status(x: float, lo: float, hi: float) -> str:
    return "below_range" if x < lo else "above_range" if x > hi else "in_range"


def compare(value, unit: str, choice: NormChoice, policy: dict, thr: float | None, substituted: bool = False,
            ci95=None, no_interpretation: str | None = None, sides=None) -> dict:
    """Comparison block of the JSON for one measurement.

    ``substituted`` — the value was measured from a fallback point (e.g. from the incisal edge);
    ``no_interpretation`` — a reason not to judge the value at all (e.g. mixed dentition, TZ §2);
    ``sides`` (аудит 17.11, P1-01) — the values of the measure for both sides of its one-contour bilateral points
    (and the ends of their range): they give different statuses — the status is ``borderline``, as with an
    interval that crosses the boundary; their z — ``z_sides`` [min, max]."""
    out = {"set": choice.set, "selection": choice.selection, **choice.meta,
           "entry": choice.entry, "z": None, "z_range": None, "z_ci95": None, "deviation": None,
           "deviation_range": None, "status": "not_compared", "reason": None, "threshold": thr,
           "threshold_confirmed": False}
    if choice.population is not None:
        out["population"] = dict(choice.population)
    # РЛ-1 (а): the norm of another age (or the age not stated) is shown with the deviation and z, but gives no
    # status — whatever the kind of the entry
    pop_reason = POPULATION_REASONS.get((choice.population or {}).get("patient"))

    def judged(status: str) -> None:
        if pop_reason is not None:
            out["status"], out["reason"] = "reference_only", pop_reason
        else:
            out["status"] = status

    if choice.selection != "selected":
        out["reason"] = choice.selection
        return out
    if value is None:
        out["reason"] = "no_value"
        return out
    e = choice.entry

    # value(s) on the scale of the norm sample
    mags, guard = [1.0], None
    if unit == "mm":
        m = choice.meta.get("magnification")
        if m == "unknown":
            if policy.get("linear_unknown_magnification", "no_z") == "no_z":
                guard = "norm_magnification_unknown"
            else:
                mags = [float(x) for x in policy.get("assume_magnification") or []]
        else:
            mags = [float(m)]
    if no_interpretation:
        guard = no_interpretation
    elif substituted:
        guard = "fallback_point"
    elif choice.meta.get("no_z"):
        guard = guard or "no_z_in_config"

    def scaled(x):
        return [x * m for m in mags]

    if guard is not None:
        out["status"], out["reason"] = "reference_only", guard
        if guard == "no_z_in_config" and "mean" in e:       # a mean is still worth showing as a deviation
            dev = [x - e["mean"] for x in scaled(value)]
            out["deviation"] = dev[0] if len(dev) == 1 else None
            out["deviation_range"] = [min(dev), max(dev)] if len(dev) > 1 else None
        return out

    if "range" in e:
        lo, hi = e["range"]
        sts = {_range_status(x, lo, hi) for x in scaled(value)}
        if ci95 is not None:
            sts |= {_range_status(x, lo, hi) for c in ci95 for x in scaled(c)}
        if sides:
            sts |= {_range_status(x, lo, hi) for c in sides for x in scaled(c)}
        judged(sts.pop() if len(sts) == 1 else "borderline")
        return out

    ref = e["target"] if "target" in e else e["mean"]
    dev = [x - ref for x in scaled(value)]
    out["deviation"] = dev[0] if len(dev) == 1 else None
    out["deviation_range"] = [min(dev), max(dev)] if len(dev) > 1 else None
    if "target" in e:
        out["status"], out["reason"] = "reference_only", "treatment_target_without_sd"
        return out
    if "sd" not in e:
        out["status"], out["reason"] = "reference_only", "no_sd"
        return out
    if thr is None:
        out["status"], out["reason"] = "reference_only", "threshold_not_set"
        return out
    mean, sd = e["mean"], e["sd"]
    zs = [(x - mean) / sd for x in scaled(value)]
    out["z"] = zs[0] if len(zs) == 1 else None
    if len(zs) > 1:
        out["z_range"] = [min(zs), max(zs)]
    sts = {z_status(z, thr) for z in zs}
    if ci95 is not None:
        zc = [(x - mean) / sd for c in ci95 for x in scaled(c)]
        out["z_ci95"] = [min(zc), max(zc)]
        sts |= {z_status(z, thr) for z in zc}
    if sides:
        zs_ = [(x - mean) / sd for c in sides for x in scaled(c)]
        out["z_sides"] = [min(zs_), max(zs_)]
        sts |= {z_status(z, thr) for z in zs_}
    judged(sts.pop() if len(sts) == 1 else "borderline")
    return out
