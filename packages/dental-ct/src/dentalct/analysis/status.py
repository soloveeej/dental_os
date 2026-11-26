"""Statuses of the v0 outputs (phase 2, sections 2.3-2.5; R-MIG-01-12).

The v0 JSON keeps its layout; what changed is how a value that cannot be given is written:

* not assessed - the value is ``null`` and ``<entity>["not_assessed"][<key>]`` lists the reason codes;
* limited      - the value stays and ``<entity>["limited"][<key>]`` lists the reasons;
* a verdict (class, relation, flag, planner limit) - ``<entity>["verdicts"][<key>]`` is
  ``{"status": "enabled" | "disabled", "params": [...], "reasons": [...]}``; a disabled verdict has value ``null``.

Below the resolution limit a thickness or smallest distance is "not determined" (``below_resolution``), never
0 mm (R-MEAS-02); the limit is a protective parameter, so while it is pending it acts with its start value and
the reason ``param_pending:resolution_limit_mm`` is added.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..params import Params

NA = "not_assessed"
LIM = "limited"
POSSIBLE_CONTACT = "possible_contact"


@dataclass(frozen=True)
class Resolution:
    limit_mm: float
    basis: str                  # voxels | floor | device_phantom
    voxel_mm: float             # the coarser of the native and the analysis voxel (largest axis)
    native_voxel_mm: float | None   # None: unknown (the image was resampled and its original voxel is not known)
    reasons: tuple

    @property
    def native_known(self) -> bool:
        return self.native_voxel_mm is not None

    def below(self, value: float | None) -> bool:
        return value is not None and value < self.limit_mm

    def as_dict(self) -> dict:
        return {"limit_mm": round(self.limit_mm, 3), "basis": self.basis, "voxel_mm": round(self.voxel_mm, 4),
                "native_voxel_mm": None if self.native_voxel_mm is None else round(self.native_voxel_mm, 4),
                "native_voxel_known": self.native_known, "reasons": list(self.reasons)}


def resolution(P: Params, analysis_voxel_mm: float, native_voxel_mm: float | None = None) -> Resolution:
    """Limit = the largest of: ``voxels`` x the coarser voxel, the device phantom resolution, the floor.  With
    the native voxel unknown the limit may be too low, so every value measured against it is ``limited`` with
    ``dependency:native_voxel`` (see ``distance``)."""
    v = P["resolution_limit_mm"]
    vox = max(float(analysis_voxel_mm), float(native_voxel_mm or 0.0))
    cand = {"voxels": float(v["voxels"]) * vox, "floor": float(v["floor_mm"])}
    if v.get("device_phantom_mm"):
        cand["device_phantom"] = float(v["device_phantom_mm"])
    basis = max(cand, key=cand.get)
    return Resolution(cand[basis], basis, vox, native_voxel_mm,
                      tuple(["below_resolution"] + P.pending("resolution_limit_mm")))


def _uniq(items) -> list[str]:
    out = []
    for x in items:
        if x not in out:
            out.append(x)
    return out


def set_na(obj: dict, key: str, *reasons: str) -> None:
    """``obj[key]`` is not assessed: null, with reasons."""
    obj[key] = None
    obj.setdefault(NA, {})
    obj[NA][key] = _uniq(list(obj[NA].get(key, [])) + list(reasons))


def add_na_reasons(obj: dict, key: str, *reasons: str) -> None:
    """Reasons for a not-assessed value that lives elsewhere (e.g. ``inter_radicular_mm.<level>``, inside a dict
    of levels): only the reasons are written, no ``obj[key]``."""
    obj.setdefault(NA, {})
    obj[NA][key] = _uniq(list(obj[NA].get(key, [])) + list(reasons))


def set_limited(obj: dict, key: str, *reasons: str) -> None:
    obj.setdefault(LIM, {})
    obj[LIM][key] = _uniq(list(obj[LIM].get(key, [])) + list(reasons))


def set_verdict(obj: dict, key: str, P: Params, names: tuple | list, value) -> bool:
    """Give the verdict ``value`` under ``key`` only when every parameter in ``names`` is approved; returns
    whether it was given."""
    v = P.verdict(*names)
    obj.setdefault("verdicts", {})[key] = v
    obj[key] = value if v["status"] == "enabled" else None
    return v["status"] == "enabled"


def distance(obj: dict, key: str, value_mm: float | None, res: Resolution, contact: bool = False,
             nd: int = 2) -> float | None:  # numeric: decimals
    """A smallest distance or thickness: the value (rounded to ``nd`` decimals as in v0), or not determined
    below the resolution limit.  For a distance to a structure (``contact=True``) below the limit the entry
    also gets ``suspicion: possible_contact`` - never a measured contact."""
    if value_mm is None:
        obj[key] = None
        return None
    if res.below(value_mm):
        set_na(obj, key, *res.reasons)
        if contact:
            obj["suspicion"] = POSSIBLE_CONTACT
        return None
    obj[key] = round(float(value_mm), nd)
    if not res.native_known:
        set_limited(obj, key, "dependency:native_voxel")
    return obj[key]


# ----------------------------------------------------------------------------------------------
# Collecting for the report and the tests
# ----------------------------------------------------------------------------------------------

KEYED_BY_TOOTH = ("teeth", "sinus_canal", "eruption")


def _located(obj, path=(), where=""):
    """Like ``walk`` but with the location of the nearest tooth, pair or site above each node."""
    if isinstance(obj, dict):
        if isinstance(obj.get("pair"), (list, tuple)):
            where = "-".join(str(x) for x in obj["pair"])
        elif "fdi" in obj and not isinstance(obj.get("fdi"), (dict, list)):
            where = str(obj["fdi"])
        elif len(path) >= 2 and path[-2] in KEYED_BY_TOOTH:  # numeric: index guard
            where = str(path[-1])
        yield path, obj, where
        for k, v in obj.items():
            if not str(k).startswith("_"):
                yield from _located(v, path + (k,), where)
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from _located(v, path + (i,), where)


def walk(obj, path=()):
    for p, node, _ in _located(obj, path):
        yield p, node


def _collect(result: dict, field: str) -> list[dict]:
    out = []
    for path, node, where in _located(result):
        if path and path[-1] in (NA, LIM, "verdicts"):
            continue
        head = ".".join(str(p) for p in path[:2])  # numeric: the first two parts of a path name the place (format)
        for key, reasons in (node.get(field) or {}).items():
            out.append({"path": ".".join(str(p) for p in path), "where": where or head,
                        "key": key, "reasons": list(reasons)})
    return out


def not_assessed(result: dict) -> list[dict]:
    """Every not-assessed value: ``{"path", "where", "key", "reasons"}``."""
    return _collect(result, NA)


def limited(result: dict) -> list[dict]:
    return _collect(result, LIM)


def disabled_verdicts(result: dict) -> dict[str, dict]:
    """Disabled verdicts by key: ``{key: {"params": [...], "reasons": [...], "count": n}}``."""
    out: dict[str, dict] = {}
    for _, node in walk(result):
        for key, v in (node.get("verdicts") or {}).items():
            if v.get("status") == "disabled":
                e = out.setdefault(key, {"params": list(v["params"]), "reasons": list(v.get("reasons", [])),
                                         "count": 0})
                e["count"] += 1
    return out


def reason_codes(result: dict) -> set[str]:
    codes = set()
    for _, node in walk(result):
        for field in (NA, LIM):
            for reasons in (node.get(field) or {}).values():
                codes.update(reasons)
        for v in (node.get("verdicts") or {}).values():
            codes.update(v.get("reasons", []))
        for r in node.get("reasons", []) if isinstance(node.get("reasons"), list) else []:
            codes.add(r)
    return codes
