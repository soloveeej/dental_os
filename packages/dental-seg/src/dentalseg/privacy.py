"""Identifiers that must not appear in outputs (D-06, IN-25): dates and times, and how to remove them.

One set of patterns serves the validator (rule R12 rejects a document that contains one) and the
producers (``scrub`` removes them from free text that comes from outside the builder - model names,
licence notes, messages of the core - before it enters a document). Digit runs are delimited by
non-digits rather than word boundaries, so a date next to "_" (``model_2026-11-15``) is found too.
"""

from __future__ import annotations

import re

_D = r"(?<!\d)"
_E = r"(?!\d)"
DATE_RES = [
    re.compile(_D + r"(19|20)\d{2}[-/._](0[1-9]|1[0-2])[-/._](0[1-9]|[12]\d|3[01])" + _E),   # 2026-11-15, 2026_11_15
    re.compile(_D + r"(0[1-9]|[12]\d|3[01])[./_-](0[1-9]|1[0-2])[./_-](19|20)\d{2}" + _E),   # 15.11.2026
    re.compile(_D + r"(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])" + _E),               # 20261115 (also in 20261115093000)
    re.compile(_D + r"1[4-9]\d{8}" + _E),                                                     # Unix time in seconds
    re.compile(r"\d{2}:\d{2}:\d{2}"),                                                         # 09:30:00
]
_COMPACT_TS = re.compile(_D + r"(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{4,6}" + _E)   # 20261115093000


def has_date(text: str) -> bool:
    return any(r.search(text) for r in DATE_RES) or bool(_COMPACT_TS.search(text))


def scrub(text, limit: int = 300) -> str:
    """``text`` with every date or time replaced by ``<date>``, cut to ``limit`` characters."""
    s = _COMPACT_TS.sub("<date>", str(text))
    for r in DATE_RES:
        s = r.sub("<date>", s)
    return s[:limit]
