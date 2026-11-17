"""Norm lookup and flags (spec 6.2, 14).

A norm yields an in/out-of-norm flag only when (1) the profile entry has `verified: true` (a clinician
checked it against the primary source) and (2) its unit equals the unit of the value. Otherwise the norm
is attached as a reference only and the flag stays `not_evaluated`.
"""
from __future__ import annotations

from typing import Any

from ..core.config import Config
from ..core.types import ParameterResult, PatientContext


def select_profile(cfg: Config, ctx: PatientContext | None) -> str | None:
    """Explicit profile, else the adult profile matching the sex; none below the profile's age range."""
    if ctx is not None and ctx.norm_profile_id:
        return ctx.norm_profile_id if ctx.norm_profile_id in cfg.norm_profiles else None
    sex = ctx.sex if ctx is not None else "unspecified"
    candidates = [pid for pid, p in cfg.norm_profiles.items() if p.get("sex", "any") == ({"female": "female", "male": "male"}.get(sex, "any"))]
    if not candidates:
        candidates = [pid for pid, p in cfg.norm_profiles.items() if p.get("sex", "any") == "any"]
    age = ctx.age_years if ctx is not None else None
    for pid in sorted(candidates):
        lo, hi = _resolved(cfg, pid).get("age_years", [0, 200])
        if age is None or lo <= age <= hi:
            return pid
    return None


def _resolved(cfg: Config, profile_id: str) -> dict[str, Any]:
    prof = dict(cfg.norm_profiles[profile_id])
    parent = prof.get("inherits")
    if parent:
        base = _resolved(cfg, parent)
        merged = {**base, **{k: v for k, v in prof.items() if k != "entries"}}
        merged["entries"] = {**base.get("entries", {}), **(prof.get("entries") or {})}
        return merged
    prof["entries"] = dict(prof.get("entries") or {})
    return prof


def norm_entry(cfg: Config, profile_id: str | None, key: str) -> dict[str, Any] | None:
    if profile_id is None or profile_id not in cfg.norm_profiles:
        return None
    return _resolved(cfg, profile_id)["entries"].get(key)


def norm_range(entry: dict[str, Any], profile_id: str) -> dict[str, Any]:
    out: dict[str, Any] = {"kind": entry["kind"], "unit": entry["unit"], "norm_profile_id": profile_id,
                           "source_id": entry["source_id"], "verified": bool(entry.get("verified", False)),
                           "note_key": entry.get("note_key")}
    if entry["kind"] == "interval":
        out["low"], out["high"] = entry.get("low"), entry.get("high")
    else:
        out["categories"] = list(entry["categories"])
    return out


def flag_for(value: Any, unit: str, entry: dict[str, Any]) -> str:
    if not entry.get("verified", False) or entry["unit"] != unit or value is None:
        return "not_evaluated"
    if entry["kind"] == "categorical":
        return "within_norm" if value in entry["categories"] else "outside_norm"
    lo, hi = entry.get("low"), entry.get("high")
    if lo is not None and value < lo:
        return "below_norm"
    if hi is not None and value > hi:
        return "above_norm"
    return "within_norm"


def apply_norms(params: list[ParameterResult], cfg: Config, ctx: PatientContext | None) -> str | None:
    """Attach `norm_range` and `flag` in place; returns the profile used."""
    pid = select_profile(cfg, ctx)
    for p in params:
        entry = norm_entry(cfg, pid, p.key)
        if entry is None or p.status == "not_applicable":
            continue
        p.norm_range = norm_range(entry, pid)
        p.flag = flag_for(p.value, p.unit, entry) if p.status == "determined" else "not_evaluated"
    return pid
