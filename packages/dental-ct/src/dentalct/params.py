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
stay above 0); loading refuses anything else, so a run never acts on an unapproved edit.

Where the configuration lives (first found wins): an explicit directory (CLI ``--config``), the environment
variable ``DENTALCT_CONFIG``, ``configs/`` of the source tree (editable install, the pod archive).  There is no
fall-back to the current directory: a stray ``configs/`` folder must never be picked up silently.
"""

from __future__ import annotations

import ast
import copy
import datetime as dt
import hashlib
import os
import re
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
SOURCE = re.compile(r"(^verify$)|doi:10\.|\b(REF|C|T)-\d+")
READ_METHODS = ("param", "verdict", "enabled", "pending")
SOURCE_TREE = Path(__file__).resolve().parents[2] / "configs"
# kinds the code relies on (the kind is bound to the name, phase 2 section 2.5): verdict parameters are the
# ones the code gates verdicts on (found by check-config); these two sets are fixed here
PROTECTIVE = frozenset({"resolution_limit_mm", "min_teeth_plane", "below_plane_skip_mm", "fusion_crown_fit_flag_mm",
                        "fusion_moved_flag"})
MODEL = frozenset({"cres_root_fraction_single_root", "cres_root_fraction_multi_root"})


class ConfigError(ValueError):
    pass


def config_dir(explicit: str | os.PathLike | None = None) -> Path:
    """The configuration directory (see the module docstring for the search order)."""
    if explicit:
        if not (Path(explicit) / "thresholds.yaml").is_file():
            raise ConfigError(f"{explicit}: no thresholds.yaml there")
        return Path(explicit).resolve()
    for c in (os.environ.get("DENTALCT_CONFIG"), SOURCE_TREE):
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


def _as_text(v):
    """Approval fields as text: YAML turns an unquoted 2026-11-06 into a date."""
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()[:10]
    return None if v is None else str(v)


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
    return out


class Params:
    """The parameters of one configuration; read-only.  ``P["name"]`` gives the value."""

    def __init__(self, params: dict[str, Param], sha256: str, source: str = "configs/thresholds.yaml"):
        self._p = dict(params)
        self.sha256 = sha256
        self.source = source

    # ---------------------------------------------------------------- loading
    @classmethod
    def from_mapping(cls, doc: dict, sha256: str = "", source: str = "<mapping>") -> "Params":
        if not isinstance(doc, dict) or doc.get("schema_version") != 1:
            raise ConfigError(f"{source}: schema_version must be 1")
        recs = doc.get("parameters")
        if not isinstance(recs, dict) or not recs:
            raise ConfigError(f"{source}: no parameters")
        problems = [p for n, r in recs.items() for p in _problems_of(n, r)]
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
    def load(cls, directory: str | os.PathLike | None = None) -> "Params":
        path = config_dir(directory) / "thresholds.yaml"
        try:
            doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ConfigError(f"{path.name}: {exc}") from exc
        return cls.from_mapping(doc, _sha256_file(path), source=path.name)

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

@dataclass
class Reasons:
    texts: dict[str, dict]
    sha256: str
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
        return cls(doc["reasons"], _sha256_file(path))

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

    def text(self, code: str, lang: str = "uk", params: Params | None = None) -> str:
        if code in self.texts:
            return self.texts[code][lang]
        head, _, suffix = code.partition(":")
        rec = self.texts.get(head + ":")
        if rec is None:
            return code
        label = suffix
        if head == "param_pending" and params is not None and suffix in params:
            label = params.param(suffix).label_uk if lang == "uk" else suffix
        return rec[lang].replace("…", label)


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
                    and len(node.args) >= 4 and isinstance(node.args[3], (ast.Tuple, ast.List)):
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


def check_config(directory: str | os.PathLike | None = None) -> tuple[list[str], list[str]]:
    """(errors, warnings).  Errors: unreadable files, a record without kind, source or label, an approved
    record without approver or date, a name the code reads that the YAML lacks, a reason without both
    languages.  Warnings: parameters no code reads."""
    errors, warnings = [], []
    try:
        d = config_dir(directory)
    except ConfigError as exc:
        return [str(exc)], []
    try:
        P = Params.load(d)
    except ConfigError as exc:
        errors.append(str(exc))
        P = None
    try:
        Reasons.load(d)
    except (ConfigError, OSError, yaml.YAMLError) as exc:
        errors.append(f"reasons.yaml: {exc}")
    if P is not None:
        files = code_files()
        read = names_read_by_code(files)
        for n, where in sorted(read.items()):
            if n not in P:
                errors.append(f"code reads '{n}' ({', '.join(where[:3])}) but thresholds.yaml has no such parameter")
        for n, where in sorted(verdict_names_in_code(files).items()):
            if n in P and P.param(n).kind != "verdict":
                errors.append(f"'{n}' gates a verdict ({', '.join(where[:3])}) but is kind {P.param(n).kind}, "
                              "not verdict")
        for n in P:
            if n not in read:
                warnings.append(f"'{n}' is in thresholds.yaml but no code reads it")
    return errors, warnings
