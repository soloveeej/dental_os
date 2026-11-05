"""Decision-table engine for the clinical rules in ``tmj_rules.yaml``.

Design (docs/adr/0005-rule-engine.md):

* Rules are first-match decision tables over *categorical* inputs. Numeric measurements
  are turned into categories by small, tested functions in ``criteria.py`` that read their
  thresholds from the same YAML ``params`` section.
* Every table ends with exactly one default rule (no ``when``), so every combination of
  inputs has an answer. At load time the engine enumerates all input combinations and
  refuses a table that contains a rule which can never fire (a shadowed rule usually means
  the clinician's intent was lost by rule ordering).
* A parameter with ``status: pending`` is an unapproved [PARAM]. Its value must be null and
  asking for it raises :class:`ParamPending`; callers turn that into
  ``not_assessable`` with reason ``param_pending:<name>``. No invented number is ever used
  silently.
* Every decision carries the rule id, the source text and the inputs, so the report can
  show which rule produced which category.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any, Mapping

import yaml

_FLAG_RE = re.compile(r"^[a-z][a-z0-9_]*(:[a-z0-9_]+)?$")
_ID_RE = re.compile(r"^[A-Z]{1,4}-\d{2}[a-z]?$")
PARAM_STATUSES = ("approved", "pending")
RULE_STATUSES = ("approved", "provisional")


class RulesError(ValueError):
    """The rules file is malformed or internally inconsistent."""


class ParamPending(LookupError):
    """A [PARAM] that the clinician has not approved yet was requested."""

    def __init__(self, name: str):
        super().__init__(f"parameter '{name}' is pending clinician approval")
        self.name = name

    @property
    def reason(self) -> str:
        return f"param_pending:{self.name}"


@dataclass(frozen=True)
class Rule:
    id: str
    when: Mapping[str, frozenset]
    then: Mapping[str, str]
    flags: tuple[str, ...]
    source: str
    status: str

    def matches(self, inputs: Mapping[str, str]) -> bool:
        return all(inputs[name] in allowed for name, allowed in self.when.items())


@dataclass(frozen=True)
class Table:
    name: str
    description: str
    inputs: Mapping[str, str]
    outputs: Mapping[str, str]
    rules: tuple[Rule, ...]


@dataclass(frozen=True)
class Decision:
    table: str
    outputs: Mapping[str, str]
    rule_id: str
    flags: tuple[str, ...]
    source: str
    rule_status: str
    inputs: Mapping[str, str] = field(default_factory=dict)

    def __getitem__(self, key: str) -> str:
        return self.outputs[key]

    @property
    def needs_review(self) -> bool:
        return "needs_review" in self.flags

    @property
    def reasons(self) -> list[str]:
        return [f for f in self.flags if f != "needs_review"]

    def as_trace(self) -> dict[str, Any]:
        return {
            "table": self.table,
            "rule_id": self.rule_id,
            "rule_status": self.rule_status,
            "source": self.source,
            "inputs": dict(self.inputs),
            "outputs": dict(self.outputs),
        }


def _as_str_list(value: Any, where: str) -> list[str]:
    values = value if isinstance(value, list) else [value]
    for v in values:
        if not isinstance(v, str):
            raise RulesError(
                f"{where}: value {v!r} is not a string (unquoted yes/no/on/off become booleans in YAML)"
            )
    return values


class RuleSet:
    """A validated set of decision tables, parameters and domains."""

    def __init__(self, data: Mapping[str, Any], origin: str = "<memory>", text: str | None = None):
        self.origin = origin
        if not isinstance(data, Mapping):
            raise RulesError(f"{origin}: top level must be a mapping")
        # Hash of the configuration, written into every report (decision 2026-10-31): the
        # file bytes when loaded from a file, else a canonical dump of the mapping.
        payload = text if text is not None else json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
        self.sha256: str = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        self.features: Mapping[str, Any] = data.get("features", {}) or {}
        for key in ("rules_version", "params", "domains", "tables"):
            if key not in data:
                raise RulesError(f"{origin}: missing '{key}'")
        self.version: str = str(data["rules_version"])
        self.approval: Mapping[str, Any] = data.get("approval", {}) or {}
        self.aggregation: Mapping[str, Any] = data.get("aggregation", {}) or {}
        self.changelog: list = data.get("changelog", []) or []
        self.params = self._parse_params(data["params"])
        self.domains = self._parse_domains(data["domains"])
        self.tables = self._parse_tables(data["tables"])
        self.check()

    # ------------------------------------------------------------------ parsing
    def _parse_params(self, raw: Mapping[str, Any]) -> dict[str, dict]:
        params: dict[str, dict] = {}
        for name, spec in (raw or {}).items():
            if not isinstance(spec, Mapping) or "status" not in spec or "value" not in spec:
                raise RulesError(f"param '{name}': needs 'value' and 'status'")
            status = spec["status"]
            if status not in PARAM_STATUSES:
                raise RulesError(f"param '{name}': status must be one of {PARAM_STATUSES}")
            if status == "pending" and spec["value"] is not None:
                raise RulesError(f"param '{name}': a pending [PARAM] must have value null")
            if status == "approved" and spec["value"] is None:
                raise RulesError(f"param '{name}': an approved param needs a value")
            if status == "approved" and not (spec.get("source") or spec.get("note")):
                raise RulesError(f"param '{name}': an approved param needs a source")
            if "allowed" in spec and spec["value"] is not None and spec["value"] not in spec["allowed"]:
                raise RulesError(f"param '{name}': value {spec['value']!r} not in {spec['allowed']}")
            if "provisional" in spec and not isinstance(spec["provisional"], bool):
                raise RulesError(f"param '{name}': 'provisional' must be true or false")
            if spec.get("provisional") and status != "approved":
                raise RulesError(f"param '{name}': only an approved value can be provisional")
            params[name] = dict(spec)
        return params

    def _parse_domains(self, raw: Mapping[str, Any]) -> dict[str, tuple[str, ...]]:
        domains: dict[str, tuple[str, ...]] = {}
        for name, values in (raw or {}).items():
            vals = _as_str_list(values, f"domain '{name}'")
            if len(set(vals)) != len(vals) or not vals:
                raise RulesError(f"domain '{name}': values must be unique and non-empty")
            domains[name] = tuple(vals)
        return domains

    def _parse_tables(self, raw: Mapping[str, Any]) -> dict[str, Table]:
        tables: dict[str, Table] = {}
        seen_ids: set[str] = set()
        for tname, spec in (raw or {}).items():
            where = f"table '{tname}'"
            inputs = dict(spec.get("inputs") or {})
            outputs = dict(spec.get("outputs") or {})
            if not inputs or not outputs:
                raise RulesError(f"{where}: needs inputs and outputs")
            for io_name, dom in list(inputs.items()) + list(outputs.items()):
                if dom not in self.domains:
                    raise RulesError(f"{where}: '{io_name}' uses unknown domain '{dom}'")
            raw_rules = spec.get("rules") or []
            if not raw_rules:
                raise RulesError(f"{where}: no rules")
            rules: list[Rule] = []
            for i, r in enumerate(raw_rules):
                rid = r.get("id")
                if not isinstance(rid, str) or not _ID_RE.match(rid):
                    raise RulesError(f"{where}: rule #{i} has a malformed id {rid!r}")
                if rid in seen_ids:
                    raise RulesError(f"{where}: duplicate rule id {rid}")
                seen_ids.add(rid)
                is_last = i == len(raw_rules) - 1
                when_raw = r.get("when")
                if is_last and when_raw:
                    raise RulesError(f"{where}: the last rule ({rid}) must be the default (no 'when')")
                if not is_last and not when_raw:
                    raise RulesError(f"{where}: only the last rule may be a default ({rid})")
                when: dict[str, frozenset] = {}
                for key, val in (when_raw or {}).items():
                    if key not in inputs:
                        raise RulesError(f"{where} {rid}: unknown input '{key}'")
                    vals = _as_str_list(val, f"{where} {rid} when.{key}")
                    bad = [v for v in vals if v not in self.domains[inputs[key]]]
                    if bad:
                        raise RulesError(f"{where} {rid}: {bad} not in domain '{inputs[key]}'")
                    when[key] = frozenset(vals)
                then_raw = r.get("then") or {}
                if set(then_raw) != set(outputs):
                    raise RulesError(f"{where} {rid}: 'then' must set exactly {sorted(outputs)}")
                then: dict[str, str] = {}
                for key, val in then_raw.items():
                    (v,) = _as_str_list(val, f"{where} {rid} then.{key}")
                    if v not in self.domains[outputs[key]]:
                        raise RulesError(f"{where} {rid}: output {v!r} not in domain '{outputs[key]}'")
                    then[key] = v
                flags = tuple(_as_str_list(r.get("flags") or [], f"{where} {rid} flags"))
                for f in flags:
                    if not _FLAG_RE.match(f):
                        raise RulesError(f"{where} {rid}: malformed flag {f!r}")
                source = r.get("source")
                if not source:
                    raise RulesError(f"{where} {rid}: every rule needs a source")
                status = r.get("status", "approved")
                if status not in RULE_STATUSES:
                    raise RulesError(f"{where} {rid}: status must be one of {RULE_STATUSES}")
                rules.append(Rule(rid, when, then, flags, str(source), status))
            tables[tname] = Table(tname, str(spec.get("description", "")), inputs, outputs, tuple(rules))
        return tables

    # ----------------------------------------------------------------- checking
    def check(self) -> None:
        """Every input combination must reach a rule, and every rule must be reachable."""
        for table in self.tables.values():
            names = list(table.inputs)
            fired: set[str] = set()
            for combo in itertools.product(*(self.domains[table.inputs[n]] for n in names)):
                inputs = dict(zip(names, combo))
                rule = next(r for r in table.rules if r.matches(inputs))
                fired.add(rule.id)
            dead = [r.id for r in table.rules if r.id not in fired]
            if dead:
                raise RulesError(f"table '{table.name}': unreachable rule(s) {dead} (shadowed by earlier rules)")

    # --------------------------------------------------------------- evaluation
    def decide(self, table_name: str, **inputs: str) -> Decision:
        try:
            table = self.tables[table_name]
        except KeyError:
            raise RulesError(f"unknown table '{table_name}'") from None
        missing = set(table.inputs) - set(inputs)
        extra = set(inputs) - set(table.inputs)
        if missing or extra:
            raise ValueError(f"{table_name}: missing inputs {sorted(missing)}, unexpected {sorted(extra)}")
        for name, value in inputs.items():
            domain = self.domains[table.inputs[name]]
            if value not in domain:
                raise ValueError(f"{table_name}: input {name}={value!r} not in {domain}")
        rule = next(r for r in table.rules if r.matches(inputs))
        return Decision(table_name, dict(rule.then), rule.id, rule.flags, rule.source, rule.status, dict(inputs))

    # ---------------------------------------------------------------- params
    def param(self, name: str) -> Any:
        """Approved value of a parameter; raises ParamPending for an unapproved [PARAM]."""
        try:
            spec = self.params[name]
        except KeyError:
            raise RulesError(f"unknown param '{name}'") from None
        if spec["status"] != "approved":
            raise ParamPending(name)
        return spec["value"]

    def param_or_none(self, name: str) -> Any:
        try:
            return self.param(name)
        except ParamPending:
            return None

    def pending_params(self) -> list[str]:
        return [n for n, s in self.params.items() if s["status"] == "pending"]

    def provisional_params(self) -> list[str]:
        """Approved values marked preliminary (decision 2026-10-31, assumption 13)."""
        return [n for n, s in self.params.items() if s.get("provisional")]

    def feature_enabled(self, name: str) -> bool:
        spec = self.features.get(name) or {}
        return bool(spec.get("enabled", False))

    def domain(self, name: str) -> tuple[str, ...]:
        return self.domains[name]


def load_rules(path: str | Path | None = None) -> RuleSet:
    """Load and validate a rules file (default: the packaged ``tmj_rules.yaml``)."""
    if path is None:
        text = resources.files("tmjmri.rules").joinpath("tmj_rules.yaml").read_text(encoding="utf-8")
        origin = "tmjmri/rules/tmj_rules.yaml"
    else:
        text = Path(path).read_text(encoding="utf-8")
        origin = str(path)
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:  # pragma: no cover - message passthrough
        raise RulesError(f"{origin}: YAML error: {exc}") from exc
    return RuleSet(data, origin, text=text)
