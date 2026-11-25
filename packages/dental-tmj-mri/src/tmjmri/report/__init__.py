"""Human-readable report (stage R, ADR-0007, ADR-0020): text and HTML in Ukrainian and English
from `tmj_findings.json`, the single source of truth, in the words of the glossary; the
clinician's review page and the applying of what he decided there (ADR-0022)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Mapping

from .document import (Document, ReportRefused, build_document, draft_reasons, findings_digest, review_errors,
                       reviewable_items)
from .glossary import Glossary, GlossaryError, GlossaryGap, load_glossary
from .render import render_html, render_text

__all__ = ["Document", "Glossary", "GlossaryError", "GlossaryGap", "ReportRefused", "REPORT_FILES", "REPORT_LANGS",
           "IMAGES_DIR", "build_document", "draft_reasons", "fill_report_text", "findings_digest", "image_refs",
           "load_glossary", "load_images", "render_html", "render_text", "report_html", "report_text", "review_errors",
           "reviewable_items", "stale_report_text", "write_report"]

REPORT_LANGS = ("uk", "en")
REPORT_FILES = {"uk": "report.uk.html", "en": "report.en.html"}
FINDINGS_FILE = "tmj_findings.json"
IMAGES_DIR = "images"            # the key images, next to the findings (ADR-0023)


def image_refs(findings: dict[str, Any]) -> list[str]:
    """The key images the findings name, in order, once each."""
    out: list[str] = []
    for j in findings.get("joints", []):
        for value in j.values():
            if isinstance(value, dict):
                for ev in value.get("evidence", []) or []:
                    ref = ev.get("image_ref")
                    if ref and ref not in out:
                        out.append(ref)
    return out


def load_images(findings: dict[str, Any], folder: str | Path | None) -> dict[str, bytes]:
    """The key images the findings name that are in ``folder``, by file name. A name the
    findings hold but the folder lacks is simply absent: the report names it as missing, and
    checks every image it shows against its name."""
    out: dict[str, bytes] = {}
    if folder is None:
        return out
    base = Path(folder)
    for ref in image_refs(findings):
        p = base / ref
        if p.is_file():
            out[ref] = p.read_bytes()
    return out


def report_text(findings: dict[str, Any], lang: str, glossary: Glossary | None = None) -> str:
    return render_text(build_document(findings, lang, glossary or load_glossary()))


def stale_report_text(findings: dict[str, Any], glossary: Glossary | None = None) -> list[str]:
    """The languages whose stored ``report_text`` is not the text these findings give with this
    glossary (independent review of 2026-11-18, C-09: the findings' digest leaves the text out,
    so nothing else checks it): edited by hand, or written with another glossary. A text not
    written yet (null) is not stale. Raises GlossaryGap like the report."""
    stored = findings.get("report_text") or {}
    glossary = glossary or load_glossary()
    return [lang for lang in REPORT_LANGS
            if stored.get(lang) is not None and stored[lang] != report_text(findings, lang, glossary)]


def report_html(findings: dict[str, Any], lang: str, glossary: Glossary | None = None,
                images: Mapping[str, bytes] | None = None) -> str:
    """The HTML report; with ``images`` (the key images by file name) each one is shown in its
    row — the page then holds patient images and stays where the findings are."""
    return render_html(build_document(findings, lang, glossary or load_glossary(), images))


def fill_report_text(findings: dict[str, Any], glossary: Glossary | None = None) -> dict[str, Any]:
    """A copy of the findings with `report_text` rendered in both languages."""
    glossary = glossary or load_glossary()
    out = copy.deepcopy(findings)
    out["report_text"] = {lang: report_text(findings, lang, glossary) for lang in REPORT_LANGS}
    return out


def write_report(findings: dict[str, Any], out_dir: str | Path, glossary: Glossary | None = None,
                 images: Mapping[str, bytes] | None = None) -> list[Path]:
    """Write report.uk.html, report.en.html and the findings with `report_text` filled.

    Invalid findings raise ValueError (the schema, or a review that contradicts itself); nothing
    is written when the findings are rejected (ReportRefused) or hold a code the glossary does
    not name (GlossaryGap)."""
    from ..schemas import validation_errors

    errs = validation_errors("findings", findings)
    if errs:
        raise ValueError("the findings do not match the schema: " + "; ".join(errs[:5]))
    errs = review_errors(findings)
    if errs:
        raise ValueError("the findings' review contradicts itself: " + "; ".join(errs[:5]))
    glossary = glossary or load_glossary()
    pages = {lang: report_html(findings, lang, glossary, images) for lang in REPORT_LANGS}  # raises before writing
    filled = fill_report_text(findings, glossary)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for lang in REPORT_LANGS:
        p = out / REPORT_FILES[lang]
        p.write_text(pages[lang], encoding="utf-8")
        paths.append(p)
    p = out / FINDINGS_FILE
    p.write_text(json.dumps(filled, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    paths.append(p)
    return paths
