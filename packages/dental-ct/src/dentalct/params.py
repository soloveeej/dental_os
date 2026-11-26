"""Parameters with a status (``configs/thresholds.yaml``) and the reason catalogue (``configs/reasons.yaml``).

Phase 2, section 2.5 (R-GEN-03, R-MIG-09): every threshold, norm, limit, margin and measurement-definition
number the analysis reads lives in YAML with a kind and a status.  What ``pending`` means depends on the kind:

* ``verdict``    - disabled: no verdict, reason ``param_pending:<name>``; the measurement is still computed;
* ``protective`` - acts with its conservative start value; an output it limited also gets ``param_pending:<name>``;
* ``model``      - the estimate is computed and ``limited`` with ``param_pending:<name>``;
* ``technical``  - acts with its v0 value; the validation of phase 4 justifies it, an engineer approves it.

In code the parameters are always read through an object named ``P`` (``P["name"]``, ``P.param("name")``,
``P.verdict("a", "b")``), so that ``dentalct check-config`` can find every name the code reads.

Every record also keeps its ``start_value``.  While a parameter is pending its value must equal the start value
(a change of value is an approval decision), and a protective parameter cannot be switched off (its numbers
stay above 0); loading refuses anything else, so a run never acts on an unapproved edit.  The start values
themselves belong to the release, not to the configuration: their sha256 is pinned below
(``START_VALUES_SHA256``), so editing a start value together with its value is refused as well.  A new start
value is a code change and goes through review like one.

Where the configuration lives (first found wins): an explicit directory (CLI ``--config``), the environment
variable ``DENTALCT_CONFIG``, ``configs/`` of the source tree (editable install, the pod archive), the copy a
non-editable install puts at ``<prefix>/share/dental-ct/configs`` (the release's own, P3-04) - found where the
install's own record says it went (``--prefix`` and ``--user`` included), else under ``sys.prefix``.  There is no
fall-back to the current directory: a stray ``configs/`` folder must never be picked up silently.
"""

from __future__ import annotations

import ast
import copy
import datetime as dt
import hashlib
import os
import re
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml

KINDS = ("verdict", "protective", "model", "technical")
STATUSES = ("pending", "approved")
REQUIRED = ("value", "start_value", "unit", "kind", "source", "status", "approved_by", "approved_at", "label_uk")
OPTIONAL = ("used_by", "note")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
SOURCE = re.compile(r"(^verify$)|doi:10\.|\b(REF|C|T|V)-\d+")
VALIDATION = re.compile(r"\bV-\d+\b")             # a row of the phase-4 acceptance table (phase4-acceptance.csv)
READ_METHODS = ("param", "verdict", "enabled", "pending")
SOURCE_TREE = Path(__file__).resolve().parents[2] / "configs"
# the copy a non-editable install puts next to the environment (pyproject.toml, [tool.setuptools.data-files]; dental-ct
# audit of 17.11.2026, P3-04): the release's own configuration, every parameter as shipped
INSTALLED = Path(sys.prefix) / "share" / "dental-ct" / "configs"
INSTALLED_RECORD = "share/dental-ct/configs/thresholds.yaml"
# kinds the code relies on (the kind is bound to the name, phase 2 section 2.5): verdict parameters are the
# ones the code gates verdicts on (found by check-config); these two sets are fixed here
PROTECTIVE = frozenset({"resolution_limit_mm", "min_teeth_plane", "below_plane_skip_mm", "fusion_crown_fit_flag_mm",
                        "fusion_moved_flag", "dentition_adult_age_years", "dentition_germ_depth_mm",
                        "dentition_object_min_mm3", "age_plausible_max_years", "age_device_rule_min_children",
                        "age_device_rule_min_birthday_studies", "postprocess_canal_island_min_mm3",
                        "numbering_checks", "orientation_enamel_vote"})
MODEL = frozenset({"cres_root_fraction_single_root", "cres_root_fraction_multi_root"})
# the direction in which each protective parameter protects more: +1 a larger number, -1 a smaller one.  An
# approved value softer than the start value needs a phase-4 validation (V-<n>) in its source (decision of
# 06.11.2026, option b): the protection is changed on evidence, never switched off.
STRICTER = {"resolution_limit_mm": 1, "min_teeth_plane": 1, "below_plane_skip_mm": -1, "fusion_crown_fit_flag_mm": -1,
            "fusion_moved_flag": -1, "dentition_adult_age_years": 1, "dentition_germ_depth_mm": -1,
            "dentition_object_min_mm3": -1, "age_plausible_max_years": -1, "age_device_rule_min_children": 1,
            "age_device_rule_min_birthday_studies": 1, "postprocess_canal_island_min_mm3": -1, "numbering_checks": -1,
            "orientation_enamel_vote": 1}
# lower bounds that are geometry, not clinical choice: a plane through crown tips needs three of them
HARD_MIN = {"min_teeth_plane": (3, "a plane needs three crown tips")}
# verdict thresholds a measured thickness or distance is compared with only when the value is at or above the
# resolution limit (analysis.status.distance: below it the value is not determined), with the code's comparison:
# "<" - the class is given below the threshold, "<=" - at it too. One below the limit's floor, or at it with "<", can
# never be met, so its class is never given (dental-ct audit of 17.11.2026, P2-09; decision Л-4)
RESOLVED_VERDICTS = {"thin_bone_flag_mm": "<", "root_proximity_critical_mm": "<", "root_proximity_attention_mm": "<",
                     "canal_contact_mm": "<=", "canal_close_mm": "<=", "sinus_contact_mm": "<=", "sinus_close_mm": "<="}
# sha256 of the start values this release ships (``start_values_digest`` of configs/thresholds.yaml)
START_VALUES_SHA256 = "3f6ab7c46a4ba9e182f3558e1f01b00794977f6dc6783dde572c25c7d6ebd62d"
PIN_ERROR = ("start values differ from the ones this release ships: a start value changes only with the code "
             "(START_VALUES_SHA256 in params.py) and its review; to change what a parameter does, approve a new value")


class ConfigError(ValueError):
    pass


def installed_configs() -> Path | None:
    """The ``configs/`` a non-editable install of dental-ct put with it, where the install's record (its RECORD, read
    by ``importlib.metadata``) says ``share/dental-ct/configs`` went: under the environment, a ``--prefix`` or the
    user's folder alike (the review of stage 6 of the dental-ct audit of 17.11.2026, M1 - ``sys.prefix`` alone missed
    the last two).  None for an editable install or none at all."""
    from importlib import metadata

    try:
        dist = metadata.distribution("dental-ct")
    except metadata.PackageNotFoundError:
        return None
    for f in dist.files or ():
        if f.as_posix().endswith(INSTALLED_RECORD):
            return Path(dist.locate_file(f)).parent
    return None


def config_dir(explicit: str | os.PathLike | None = None) -> Path:
    """The configuration directory (see the module docstring for the search order)."""
    if explicit:
        if not (Path(explicit) / "thresholds.yaml").is_file():
            raise ConfigError(f"{explicit}: no thresholds.yaml there")
        return Path(explicit).resolve()
    for c in (os.environ.get("DENTALCT_CONFIG"), SOURCE_TREE, installed_configs(), INSTALLED):
        if c and (Path(c) / "thresholds.yaml").is_file():
            return Path(c).resolve()
    raise ConfigError("configs/thresholds.yaml not found: pass --config <dir> or set DENTALCT_CONFIG")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ----------------------------------------------------------------------------------------------
# Parameters
# ----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Param:
    name: str
    value: Any
    unit: str
    kind: str
    source: str
    status: str
    approved_by: str | None
    approved_at: str | None
    label_uk: str
    used_by: tuple = ()
    note: str = ""
    start_value: Any = None

    @property
    def approved(self) -> bool:
        return self.status == "approved"

    @property
    def pending_reason(self) -> str:
        return f"param_pending:{self.name}"

    def state(self) -> dict:
        return {"kind": self.kind, "status": self.status, "value": copy.deepcopy(self.value),
                "start_value": copy.deepcopy(self.start_value),
                "approved_by": self.approved_by, "approved_at": self.approved_at}


def _numbers(v):
    if isinstance(v, bool):
        return
    if isinstance(v, (int, float)):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _numbers(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _numbers(x)


def start_values_digest(recs: dict) -> str:
    """sha256 of the start values of the parameter records (name -> start_value), independent of YAML layout."""
    table = {n: (r.get("start_value") if isinstance(r, dict) else None) for n, r in recs.items()}
    return hashlib.sha256(yaml.safe_dump(table, sort_keys=True, allow_unicode=True).encode()).hexdigest()


def _as_text(v):
    """Approval fields as text: YAML turns an unquoted 2026-11-06 into a date."""
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()[:10]  # numeric: the date part of an ISO time (format)
    return None if v is None else str(v)


def softer_leaves(name: str, value: Any, start: Any) -> list[str]:
    """The numbers of an approved protective ``value`` that protect less than the same numbers of ``start``.  A
    number the start value leaves empty (e.g. ``device_phantom_mm``) only adds a bound and is never softer."""
    sign = STRICTER.get(name)
    out: list[str] = []

    def walk(v, s, path):
        if isinstance(s, dict):
            for k in s:
                walk(v.get(k) if isinstance(v, dict) else None, s[k], path + (str(k),))
        elif all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (v, s)) and (v - s) * sign < 0:
            out.append(".".join(path) or name)
    if sign is not None:
        walk(value, start, ())
    return out


def _problems_of(name: str, rec: Any) -> list[str]:
    out = []
    if not NAME.match(name):
        out.append(f"{name}: parameter names are lower_snake_case")
    if not isinstance(rec, dict):
        return out + [f"{name}: a record must be a mapping"]
    for k in REQUIRED:
        if k not in rec:
            out.append(f"{name}: no '{k}'")
    for k in rec:
        if k not in REQUIRED + OPTIONAL:
            out.append(f"{name}: unknown field '{k}'")
    if rec.get("kind") not in KINDS:
        out.append(f"{name}: kind must be one of {', '.join(KINDS)} (got {rec.get('kind')!r})")
    if rec.get("status") not in STATUSES:
        out.append(f"{name}: status must be pending or approved (got {rec.get('status')!r})")
    if not str(rec.get("source") or "").strip():
        out.append(f"{name}: no source (a reference with DOI, or 'verify')")
    elif not SOURCE.search(str(rec.get("source"))):
        out.append(f"{name}: source must be 'verify', a doi:10.… or a REF-/C-/T- reference (got {rec.get('source')!r})")
    if not str(rec.get("label_uk") or "").strip():
        out.append(f"{name}: no label_uk")
    if rec.get("value") is None:
        out.append(f"{name}: no value")
    if rec.get("status") == "approved":
        if not rec.get("approved_by"):
            out.append(f"{name}: approved without approved_by")
        if not DATE.match(_as_text(rec.get("approved_at")) or ""):
            out.append(f"{name}: approved without approved_at (YYYY-MM-DD)")
    else:
        if rec.get("approved_by") or rec.get("approved_at"):
            out.append(f"{name}: pending but approved_by/approved_at set")
        if "start_value" in rec and rec.get("value") != rec.get("start_value"):
            out.append(f"{name}: pending, but value {rec.get('value')!r} differs from start_value "
                       f"{rec.get('start_value')!r}: changing a value is an approval")
    if name in PROTECTIVE and rec.get("kind") != "protective":
        out.append(f"{name}: must be kind protective (the code relies on it)")
    if name in MODEL and rec.get("kind") != "model":
        out.append(f"{name}: must be kind model (the code relies on it)")
    if rec.get("kind") == "protective" and any(x <= 0 for x in _numbers(rec.get("value"))):
        out.append(f"{name}: a protective parameter cannot be switched off (every number must stay above 0)")
    if name in HARD_MIN and isinstance(rec.get("value"), (int, float)) and rec["value"] < HARD_MIN[name][0]:
        out.append(f"{name}: cannot be below {HARD_MIN[name][0]} ({HARD_MIN[name][1]})")
    start = rec.get("start_value")
    value = rec.get("value")
    if name in STRICTER and isinstance(start, dict) and (not isinstance(value, dict) or set(value) != set(start)):
        out.append(f"{name}: the value must keep the fields of start_value ({', '.join(map(str, start))})")
    elif name in STRICTER and not isinstance(start, dict) and (isinstance(value, bool)
                                                               or not isinstance(value, (int, float))):
        out.append(f"{name}: the value must be a number, like start_value")
    soft = softer_leaves(name, rec.get("value"), start) if rec.get("status") == "approved" else []
    if soft and not VALIDATION.search(str(rec.get("source") or "")):
        out.append(f"{name}: the approved value protects less than the start value ({', '.join(soft)}); cite the "
                   "phase-4 validation that supports it in source (V-<n>, phase4-acceptance.csv)")
    return out


class Params:
    """The parameters of one configuration; read-only.  ``P["name"]`` gives the value."""

    def __init__(self, params: dict[str, Param], sha256: str, source: str = "configs/thresholds.yaml"):
        self._p = dict(params)
        self.sha256 = sha256
        self.source = source

    # ---------------------------------------------------------------- loading
    @classmethod
    def from_mapping(cls, doc: dict, sha256: str = "", source: str = "<mapping>", pinned: bool = True) -> "Params":
        """``pinned``: refuse start values other than the release's (``START_VALUES_SHA256``)."""
        if not isinstance(doc, dict) or doc.get("schema_version") != 1:
            raise ConfigError(f"{source}: schema_version must be 1")
        recs = doc.get("parameters")
        if not isinstance(recs, dict) or not recs:
            raise ConfigError(f"{source}: no parameters")
        problems = [p for n, r in recs.items() for p in _problems_of(n, r)]
        if pinned and start_values_digest(recs) != START_VALUES_SHA256:
            problems.append(PIN_ERROR)
        if problems:
            raise ConfigError(f"{source}:\n  " + "\n  ".join(problems))
        params = {n: Param(name=n, value=r["value"], unit=str(r["unit"]), kind=r["kind"], source=str(r["source"]),
                           status=r["status"], approved_by=_as_text(r.get("approved_by")),
                           approved_at=_as_text(r.get("approved_at")), label_uk=str(r["label_uk"]),
                           used_by=tuple(r.get("used_by") or ()), note=str(r.get("note") or ""),
                           start_value=r["start_value"])
                  for n, r in recs.items()}
        if not sha256:
            sha256 = hashlib.sha256(yaml.safe_dump(doc, sort_keys=True, allow_unicode=True).encode()).hexdigest()
        return cls(params, sha256, source)

    @classmethod
    def load(cls, directory: str | os.PathLike | None = None, pinned: bool = True) -> "Params":
        path = config_dir(directory) / "thresholds.yaml"
        try:
            doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ConfigError(f"{path.name}: {exc}") from exc
        return cls.from_mapping(doc, _sha256_file(path), source=path.name, pinned=pinned)

    # ---------------------------------------------------------------- access
    def __getitem__(self, name: str) -> Any:
        return copy.deepcopy(self.param(name).value)

    def __contains__(self, name: str) -> bool:
        return name in self._p

    def __iter__(self):
        return iter(self._p)

    def param(self, name: str) -> Param:
        try:
            return self._p[name]
        except KeyError:
            raise ConfigError(f"parameter '{name}' is not in thresholds.yaml (run `dentalct check-config`)") from None

    def pending(self, *names: str) -> list[str]:
        """``param_pending:<name>`` for each of ``names`` that is not approved."""
        return [self.param(n).pending_reason for n in names if not self.param(n).approved]

    def enabled(self, *names: str) -> bool:
        """A verdict on these parameters may be given: every one of them is approved."""
        for n in names:
            if self.param(n).kind != "verdict":
                raise ConfigError(f"'{n}' is a {self.param(n).kind} parameter, not a verdict parameter")
        return not self.pending(*names)

    def verdict(self, *names: str) -> dict:
        """State of a verdict on ``names``: ``enabled`` only when all of them are approved (Q8 a)."""
        on = self.enabled(*names)
        out = {"status": "enabled" if on else "disabled", "params": list(names)}
        if not on:
            out["reasons"] = self.pending(*names)
        return out

    def snapshot(self) -> dict:
        """State of every parameter, for ``provenance.parameters`` (R-GEN-06)."""
        return {n: p.state() for n, p in sorted(self._p.items())}

    # ---------------------------------------------------------------- variants (tests, approval tooling)
    def with_changes(self, name: str, **changes) -> "Params":
        new = dict(self._p)
        new[name] = replace(self.param(name), **changes)
        return Params(new, _sha_of(new), self.source + f" (+{name})")

    def all_approved(self, by: str, at: str) -> "Params":
        """Copy with every parameter approved - for tests of the enabled path only."""
        new = {n: replace(p, status="approved", approved_by=by, approved_at=at) for n, p in self._p.items()}
        return Params(new, _sha_of(new), self.source + " (all approved)")


def _sha_of(params: dict[str, Param]) -> str:
    doc = {n: {**p.state(), "unit": p.unit, "source": p.source} for n, p in sorted(params.items())}
    return hashlib.sha256(yaml.safe_dump(doc, sort_keys=True, allow_unicode=True).encode()).hexdigest()


_CACHE: dict[tuple, Params] = {}


def load_params(directory: str | os.PathLike | None = None) -> Params:
    """Parameters of the configuration directory, cached while the file is unchanged."""
    path = config_dir(directory) / "thresholds.yaml"
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _CACHE:
        _CACHE.clear()
        _CACHE[key] = Params.load(path.parent)
    return _CACHE[key]


# ----------------------------------------------------------------------------------------------
# Reasons
# ----------------------------------------------------------------------------------------------

# how a "not assessed" text reads when the same reason only limits a value that is given (R11 of the recheck)
AS_LIMITED = {"uk": (("не оцінено (", "обмежено ("), ("не визначено (", "обмежено ("),
                     ("обмежено або не оцінено (", "обмежено (")),
              "en": (("not assessed (", "limited ("), ("not determined (", "limited ("),
                     ("limited or not assessed (", "limited ("))}


@dataclass
class Reasons:
    texts: dict[str, dict]
    sha256: str
    labels: dict[str, dict] = field(default_factory=dict)
    _re: re.Pattern | None = field(default=None, repr=False)

    @classmethod
    def load(cls, directory: str | os.PathLike | None = None) -> "Reasons":
        path = config_dir(directory) / "reasons.yaml"
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or doc.get("schema_version") != 1 or not isinstance(doc.get("reasons"), dict):
            raise ConfigError(f"{path.name}: schema_version 1 with a 'reasons' mapping expected")
        for code, rec in doc["reasons"].items():
            if not isinstance(rec, dict) or not rec.get("uk") or not rec.get("en"):
                raise ConfigError(f"{path.name}: {code} needs both 'uk' and 'en' (R-GEN-08)")
        labels = doc.get("labels") or {}
        for name, rec in labels.items():
            if not isinstance(rec, dict) or not rec.get("uk") or not rec.get("en"):
                raise ConfigError(f"{path.name}: label {name} needs both 'uk' and 'en' (R-GEN-08)")
        return cls(doc["reasons"], _sha256_file(path), labels)

    def label(self, name: str, lang: str = "uk") -> str | None:
        """The report name of what follows a prefix code; ``cej_37`` uses the prefix label ``cej_``."""
        if name in self.labels:
            return self.labels[name][lang]
        head, sep, tail = name.rpartition("_")
        if sep and f"{head}_" in self.labels and tail:
            return self.labels[f"{head}_"][lang].replace("…", tail)
        return None

    @property
    def regex(self) -> re.Pattern:
        if self._re is None:
            fixed = [k for k in self.texts if not k.endswith(":")]
            prefix = [k[:-1] for k in self.texts if k.endswith(":")]
            self._re = re.compile("^(" + "|".join(map(re.escape, fixed)) + ")$|^(" +
                                  "|".join(map(re.escape, prefix)) + r"):[A-Za-z0-9_.\-]+$")
        return self._re

    def valid(self, code: str) -> bool:
        return bool(self.regex.match(code))

    def text(self, code: str, lang: str = "uk", params: Params | None = None, limited: bool = False) -> str:
        """The report text of a reason code.  ``limited``: the reason limits a value that is given, so a "not
        assessed" text reads "limited" instead."""
        if code in self.texts:
            out = self.texts[code][lang]
        else:
            head, _, suffix = code.partition(":")
            rec = self.texts.get(head + ":")
            if rec is None:
                return code
            if head == "param_pending" and params is not None and suffix in params:
                label = params.param(suffix).label_uk if lang == "uk" else suffix
            else:
                label = self.label(suffix, lang) or suffix
            out = rec[lang].replace("…", label)
        if limited:
            for old, new in AS_LIMITED.get(lang, ()):
                if out.startswith(old):
                    return new + out[len(old):]
        return out


_RCACHE: dict[str, Reasons] = {}


def load_reasons(directory: str | os.PathLike | None = None) -> Reasons:
    key = str(config_dir(directory))
    if key not in _RCACHE:
        _RCACHE[key] = Reasons.load(key)
    return _RCACHE[key]


# ----------------------------------------------------------------------------------------------
# check-config
# ----------------------------------------------------------------------------------------------

def names_read_by_code(paths) -> dict[str, list[str]]:
    """Parameter names the code reads: ``P["x"]``, ``<obj>.P["x"]`` and ``P.<method>("x", ...)``."""
    out: dict[str, list[str]] = {}

    def is_p(node) -> bool:
        return (isinstance(node, ast.Name) and node.id == "P") or (isinstance(node, ast.Attribute)
                                                                   and node.attr == "P")
    for path in paths:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Subscript) and is_p(node.value) and isinstance(node.slice, ast.Constant):
                names = [node.slice.value]
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                    node.func.attr in READ_METHODS and is_p(node.func.value):
                names = [a.value for a in node.args if isinstance(a, ast.Constant)]
            elif isinstance(node, ast.Call) and any(is_p(a) for a in node.args):
                # helpers that take P and a tuple of parameter names, e.g. set_verdict(obj, key, P, ("x",), v)
                names = [e.value for a in node.args if isinstance(a, (ast.Tuple, ast.List))
                         for e in a.elts if isinstance(e, ast.Constant)]
            for n in names:
                if isinstance(n, str):
                    out.setdefault(n, []).append(f"{Path(path).name}:{node.lineno}")
    return out


def verdict_names_in_code(paths) -> dict[str, list[str]]:
    """Parameter names the code gates a verdict on: ``set_verdict(obj, key, P, ("x", ...), value)``,
    ``P.verdict("x")`` and ``P.enabled("x")``.  Their kind must be ``verdict``."""
    out: dict[str, list[str]] = {}
    for path in paths:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "set_verdict" \
                    and len(node.args) >= 4 and isinstance(node.args[3], (ast.Tuple, ast.List)):  # numeric: arg place
                names = [e.value for e in node.args[3].elts if isinstance(e, ast.Constant)]
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                    node.func.attr in ("verdict", "enabled") and isinstance(node.func.value, (ast.Name, ast.Attribute)):
                names = [a.value for a in node.args if isinstance(a, ast.Constant)]
            for n in names:
                if isinstance(n, str):
                    out.setdefault(n, []).append(f"{Path(path).name}:{node.lineno}")
    return out


def code_files() -> list[Path]:
    root = Path(__file__).resolve().parent
    return sorted(p for p in root.rglob("*.py") if "schemas" not in p.parts)


def unreachable_verdicts(P: Params) -> list[tuple[str, Any, Any]]:
    """``(name, value, floor)`` of each threshold of ``RESOLVED_VERDICTS`` below the resolution limit every case has -
    the larger of ``resolution_limit_mm.floor_mm`` and its ``device_phantom_mm`` - or at it where the class is given
    only below the threshold: every value it would be compared with is at least that, so its class can never be given
    (P2-09; the review of stage 6, S4: the device's resolution counted too).  The values are compared as
    ``analysis.status.distance`` gives them, rounded to 2 decimals, so the limit is too."""
    if "resolution_limit_mm" not in P:
        return []
    r = P["resolution_limit_mm"]
    floor = round(max(float(r["floor_mm"]), float(r.get("device_phantom_mm") or 0.0)), 2)  # numeric: distance()'s decimals
    return [(n, P[n], floor) for n, op in RESOLVED_VERDICTS.items() if n in P
            and (float(P[n]) < floor or (op == "<" and float(P[n]) == floor))]


def check_config(directory: str | os.PathLike | None = None) -> tuple[list[str], list[str]]:
    """(errors, warnings).  Errors: unreadable files, a record without kind, source or label, an approved
    record without approver or date, a pending value other than its start value, start values other than the
    release's, a name the code reads that the YAML lacks, a kind other than the one the code uses the name as,
    a reason without both languages, an approved verdict threshold below the resolution floor (P2-09).
    Warnings: parameters no code reads, a pending verdict threshold below the resolution floor."""
    errors, warnings = [], []
    try:
        d = config_dir(directory)
    except ConfigError as exc:
        return [str(exc)], []
    try:
        P = Params.load(d, pinned=False)
    except ConfigError as exc:
        errors.append(str(exc))
        P = None
    try:
        recs = (yaml.safe_load((d / "thresholds.yaml").read_text(encoding="utf-8")) or {}).get("parameters") or {}
        if isinstance(recs, dict) and start_values_digest(recs) != START_VALUES_SHA256:
            errors.append(f"thresholds.yaml: {PIN_ERROR}")
    except (yaml.YAMLError, AttributeError):
        pass                                       # reported by the load above
    try:
        Reasons.load(d)
    except (ConfigError, OSError, yaml.YAMLError) as exc:
        errors.append(f"reasons.yaml: {exc}")
    if P is not None:
        files = code_files()
        read = names_read_by_code(files)
        for n, where in sorted(read.items()):
            if n not in P:
                places = ", ".join(where[:3])  # numeric: the error names three places (format)
                errors.append(f"code reads '{n}' ({places}) but thresholds.yaml has no such parameter")
        gated = verdict_names_in_code(files)
        for n, where in sorted(gated.items()):
            if n in P and P.param(n).kind != "verdict":
                places = ", ".join(where[:3])  # numeric: the error names three places (format)
                errors.append(f"'{n}' gates a verdict ({places}) but is kind {P.param(n).kind}, not verdict")
        # the converse: a name the code reads without gating a verdict on it is what the code treats it as
        for n in sorted(set(read) & set(P) - set(gated)):
            expected = "protective" if n in PROTECTIVE else "model" if n in MODEL else "technical"
            if P.param(n).kind != expected:
                errors.append(f"'{n}' is kind {P.param(n).kind}, but the code gates no verdict on it: it must be kind "
                              f"{expected}")
        for n in P:
            if n not in read:
                warnings.append(f"'{n}' is in thresholds.yaml but no code reads it")
        # a verdict that can never be given (P2-09): refused once approved, named while pending
        for n, value, floor in unreachable_verdicts(P):
            where = "below" if float(value) < float(floor) else "at"
            text = (f"'{n}' = {value} mm is {where} the resolution floor (resolution_limit_mm: the larger of floor_mm "
                    f"and device_phantom_mm, {floor} mm): no value under the limit is measured, so this class can never "
                    "be given (decision Л-4)")
            (errors if P.param(n).approved else warnings).append(text)
    from .age_units import profile_errors as age_profile_errors
    from .qa.orientation import load_profiles, profile_errors      # the device profiles decide left-right trust (S-5)

    errors += profile_errors(directory)
    if P is not None:                                        # and whether a PatientAge without a unit reads as years:
        errors += age_profile_errors(load_profiles(directory), P)      # its record judged under this configuration
    return errors, warnings
