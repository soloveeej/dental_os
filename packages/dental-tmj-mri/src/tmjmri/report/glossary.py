"""Report glossary: every word of the human-readable report, in English and Ukrainian.

The findings JSON is the single source of truth (ADR-0007); the glossary only names its codes.
Each entry says where its Ukrainian wording comes from (`src`): verbatim from the clinician's
texts (the approved terminology table, the prompt, his answers or decisions), a fixed text of the
findings schema, our wording he approved (`approved`, naming his decision), or `proposed` —
our wording, pending his approval (stage R gate). A code without an entry stops the report
(`GlossaryGap`): a report never shows a word that is not in the glossary.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

LANGS = ("uk", "en")
SOURCES = ("terminology", "prompt", "answers", "decision", "schema", "approved", "proposed")
STATUSES = ("draft", "approved")
KEY_RE = re.compile(r"^[a-z]+(\.[A-Za-z0-9_]+)+$")
PLACEHOLDER_RE = re.compile(r"\{([^{}]*)\}")
# Composite reason codes "prefix:detail" whose detail is an identifier shown as it is (a rules
# parameter name), not a code with a glossary entry.
VERBATIM_DETAIL = frozenset({"param_pending"})
# Study quality reasons of the inventory: "<side>_<gate>:<reason>" (ingest/inventory.py).
QUALITY_PREFIX_RE = re.compile(r"^(r|l)_([a-z][a-z0-9_]*)$")
# Groups of `series_brief.used_for`: "<side>_<group>" (assemble.study_from_inventory).
USED_FOR_RE = re.compile(r"^(r|l)_([a-z][a-z0-9_]*)$")


def _parameter_names() -> frozenset[str]:
    """The names a "param_pending:<name>" reason may show: the parameters of the rules."""
    from ..rules import load_rules

    return frozenset(load_rules().params)


class GlossaryError(ValueError):
    """The glossary file is malformed."""


class GlossaryGap(LookupError):
    """The findings hold codes the glossary does not name: no report is produced."""

    def __init__(self, keys: Iterable[str]):
        self.keys = sorted(set(keys))
        super().__init__("the report glossary has no entry for: " + ", ".join(self.keys))


@dataclass(frozen=True)
class Entry:
    key: str
    en: str
    uk: str
    src: str
    ref: str | None = None
    dctmd: bool = False      # a DC/TMD term: the Ukrainian report shows the English term with it


def _placeholders(text: str) -> set[str]:
    return set(PLACEHOLDER_RE.findall(text))


class Glossary:
    def __init__(self, data: Mapping[str, Any], origin: str = "<memory>"):
        if not isinstance(data, Mapping):
            raise GlossaryError(f"{origin}: top level must be a mapping")
        for key in ("glossary_version", "status", "entries"):
            if key not in data:
                raise GlossaryError(f"{origin}: missing '{key}'")
        self.origin = origin
        self.version = str(data["glossary_version"])
        self.status = data["status"]
        if self.status not in STATUSES:
            raise GlossaryError(f"{origin}: status must be one of {STATUSES}")
        self.approvals = self._approvals(data.get("approvals") or [])
        self.entries: dict[str, Entry] = {}
        for key, raw in (data["entries"] or {}).items():
            self.entries[key] = self._entry(key, raw)
        refs = {a["ref"] for a in self.approvals}
        unnamed = sorted(k for k, e in self.entries.items() if e.src == "approved" and e.ref not in refs)
        if unnamed:
            raise GlossaryError(f"{origin}: approved terms must name an approval of the glossary: {unnamed[:5]}")
        # the status follows the terms: approved = no term of ours awaits the clinician, and the
        # last approval is of this very version
        if self.status == "approved":
            if self.proposed():
                raise GlossaryError(f"{origin}: an approved glossary has no proposed entries")
            if not self.approvals or self.approvals[-1]["version"] != self.version:
                raise GlossaryError(f"{origin}: an approved glossary names the approval of version {self.version}")
        elif not self.proposed():
            raise GlossaryError(f"{origin}: a draft glossary has proposed entries (else it is approved)")
        self._texts: dict[str, Entry] = {}
        for key, e in self.entries.items():
            if key.startswith("text."):
                if e.en in self._texts:
                    raise GlossaryError(f"{origin}: two text entries with the same English text: {key}")
                self._texts[e.en] = e

    def _approvals(self, raw: Any) -> list[dict[str, str]]:
        if not isinstance(raw, list):
            raise GlossaryError(f"{self.origin}: approvals is a list")
        out = []
        for a in raw:
            if not isinstance(a, Mapping) or set(a) != {"version", "date", "ref"} or not all(
                    isinstance(a[k], str) and a[k].strip() for k in a):
                raise GlossaryError(f"{self.origin}: an approval names version, date and ref")
            out.append(dict(a))
        return out

    def _entry(self, key: str, raw: Any) -> Entry:
        where = f"{self.origin}: {key}"
        if not KEY_RE.match(str(key)):
            raise GlossaryError(f"{where}: bad key")
        if not isinstance(raw, Mapping):
            raise GlossaryError(f"{where}: an entry is a mapping")
        unknown = set(raw) - {"en", "uk", "src", "ref", "dctmd"}
        if unknown:
            raise GlossaryError(f"{where}: unknown fields {sorted(unknown)}")
        for lang in LANGS:
            if not isinstance(raw.get(lang), str) or not raw[lang].strip():
                raise GlossaryError(f"{where}: '{lang}' must be a non-empty string")
        if raw.get("src") not in SOURCES:
            raise GlossaryError(f"{where}: src must be one of {SOURCES}")
        if raw["src"] != "proposed" and not raw.get("ref"):
            raise GlossaryError(f"{where}: a term taken from a text names where ('ref')")
        if _placeholders(raw["en"]) != _placeholders(raw["uk"]):
            raise GlossaryError(f"{where}: the two languages must have the same placeholders")
        for name in _placeholders(raw["en"]):
            if not re.fullmatch(r"[a-z_]+", name):
                raise GlossaryError(f"{where}: bad placeholder {{{name}}}")
        if not isinstance(raw.get("dctmd", False), bool):
            raise GlossaryError(f"{where}: dctmd is true or false")
        return Entry(key, raw["en"], raw["uk"], raw["src"], raw.get("ref"), raw.get("dctmd", False))

    def get(self, key: str) -> Entry | None:
        return self.entries.get(key)

    def has(self, key: str) -> bool:
        return key in self.entries

    def text_entry(self, english: str) -> Entry | None:
        return self._texts.get(english)

    def proposed(self) -> list[str]:
        return sorted(k for k, e in self.entries.items() if e.src == "proposed")

    @property
    def approved(self) -> bool:
        return self.status == "approved"


def default_glossary_path() -> Path:
    return Path(str(resources.files("tmjmri.report").joinpath("glossary.yaml")))


def load_glossary(path: str | Path | None = None) -> Glossary:
    p = Path(path) if path else default_glossary_path()
    return Glossary(yaml.safe_load(p.read_text(encoding="utf-8")), origin=str(p.name))


class Terms:
    """Glossary lookups in one language. Missing keys are collected, not raised one by one, so
    a gap lists every missing code at once; the caller raises `GlossaryGap`."""

    def __init__(self, glossary: Glossary, lang: str):
        if lang not in LANGS:
            raise ValueError(f"language must be one of {LANGS}")
        self.g = glossary
        self.lang = lang
        self.missing: list[str] = []
        self.used: set[str] = set()      # the entries shown, to count those awaiting approval

    def _miss(self, key: str) -> str:
        self.missing.append(key)
        return f"[{key}]"

    def _say(self, e: Entry) -> str:
        self.used.add(e.key)
        s = getattr(e, self.lang)
        # the DC/TMD term next to its Ukrainian equivalent (prompt: terms in reports follow DC/TMD
        # in English + the Ukrainian equivalent); brackets, since the English term may hold parentheses
        return f"{s} [{e.en}]" if self.lang == "uk" and e.dctmd else s

    def t(self, key: str, **kw: Any) -> str:
        e = self.g.get(key)
        if e is None:
            return self._miss(key)
        s = self._say(e)
        return s.format(**{k: str(v) for k, v in kw.items()}) if kw else s

    def value(self, domain: str, v: Any) -> str:
        """A value of an enumerated field: `value.<domain>.<v>`, else the shared generic state
        `value.any.<v>` (indeterminate, not assessable, yes, no, ...). None is shown as a dash."""
        if v is None:
            return self.t("ui.dash")
        if isinstance(v, bool):
            return self.t("value.any.yes" if v else "value.any.no")
        for key in (f"value.{domain}.{v}", f"value.any.{v}"):
            e = self.g.get(key)
            if e is not None:
                return self._say(e)
        return self._miss(f"value.{domain}.{v}")

    def reason(self, code: str) -> str:
        """A reason code; "prefix:detail" codes fill the prefix's {detail} template."""
        if ":" not in code:
            return self.t(f"reason.{code}")
        prefix, detail = code.split(":", 1)
        e = self.g.get(f"reason.{prefix}")
        if e is not None and "{detail}" in e.en:
            if prefix in VERBATIM_DETAIL and detail not in _parameter_names():
                # shown as it is only when it names a parameter: any other text would be a word
                # nobody approved (independent review of 2026-11-18, C-17)
                return self._miss(f"reason.{prefix}:{detail}")
            return self.t(f"reason.{prefix}", detail=detail if prefix in VERBATIM_DETAIL else self._detail(detail))
        m = QUALITY_PREFIX_RE.match(prefix)
        if m and self.g.has(f"gate.{m.group(2)}"):
            return self.t("ui.quality_reason", side=self.t(f"side.{m.group(1).upper()}"),
                          gate=self.t(f"gate.{m.group(2)}"), detail=self._detail(detail))
        return self._miss(f"reason.{prefix}")

    def _detail(self, detail: str) -> str:
        # a nested code keeps a dot instead of a colon ("series_gate.fewer_than_3_slices")
        if "." in detail:
            outer, inner = detail.split(".", 1)
            e = self.g.get(f"reason.{outer}")
            if e is not None and "{detail}" in e.en:
                return self.t(f"reason.{outer}", detail=self.t(f"reason.{inner}"))
            return self._miss(f"reason.{outer}")
        return self.t(f"reason.{detail}")

    def text(self, english: str | None) -> str:
        """A fixed English text of the findings (a candidate's note or basis)."""
        if english is None:
            return self.t("ui.dash")
        e = self.g.text_entry(english)
        if e is None:
            return self._miss(f"text:{english}")
        return self._say(e)

    def used_for(self, code: str) -> str:
        m = USED_FOR_RE.match(code)
        if m and self.g.has(f"group.{m.group(2)}"):
            return self.t("ui.used_for_item", side=self.t(f"side.{m.group(1).upper()}"),
                          group=self.t(f"group.{m.group(2)}"))
        return self._miss(f"group:{code}")
