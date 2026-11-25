"""A page that shows what is in a case, with its statuses, without network (phase 1b; brief 6, rule 5).

One self-contained HTML file from the case document (and the intake report, when there is one): the studies,
the module results with their review and whether the platform read them, every output with its reason or its
notices, the contradictions, the intake's questions, duplicates and quarantine. Every word comes from the
glossary (Ukrainian, or English); module and platform codes are shown as codes. No external URL, script, style
sheet or font: the page opens without network. The 3D viewer comes with phase 3.
"""
from __future__ import annotations

import html
from functools import lru_cache
from importlib import resources

import yaml

STYLE = ("body{font-family:system-ui,sans-serif;margin:1.5rem;max-width:72rem}table{border-collapse:collapse;"
         "width:100%;margin:.5rem 0 1.5rem}td,th{border:1px solid #bbb;padding:.25rem .4rem;text-align:left;"
         "vertical-align:top;font-size:.9rem}code{font-size:.8rem;word-break:break-all}.notice{background:#fff3cd;"
         "padding:.5rem;border:1px solid #e0c36c}")


@lru_cache(maxsize=None)
def _terms() -> dict:
    g = yaml.safe_load(resources.files("dentalcase").joinpath("glossary.yaml").read_text(encoding="utf-8"))
    return {t["id"]: t for t in g["terms"]}


def term(term_id: str, lang: str) -> str:
    """The word of a glossary term; a term the glossary lacks is an error, never a made-up word."""
    return html.escape(_terms()[term_id][lang])


def _codes(codes) -> str:
    return " ".join(f"<code>{html.escape(c)}</code>" for c in codes or [])


def _table(head: list[str], rows: list[list[str]], lang: str) -> str:
    if not rows:
        return f"<p>{term('page_none', lang)}</p>"
    th = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{th}</tr>{body}</table>"


def render(doc: dict, intake_report: dict | None = None, lang: str = "uk") -> str:
    t = lambda i: term(i, lang)  # noqa: E731
    parts = [f"<h1>{t('page_case')} <code>{html.escape(doc['case_id'])}</code></h1>",
             f"<p class='notice'>{t('not_validated_notice')}. {t('automated_result_notice')}"
             + (f" {t('synthetic_data')}." if doc["synthetic"] else "") + "</p>"]
    parts.append(f"<h2>{t('page_studies')}</h2>")
    parts.append(_table(["", t("mandible_state"), t("face_scan_state")], [
        [f"<code>{html.escape(s['study_key'])}</code> {t(s['modality'])}"
         + (f" — {t('attachment_' + s['attachment_kind'])}" if s["attachment_kind"] else ""),
         t("mandible_" + s["mandible_state"]),
         t("face_state_" + s["face_scan_state"]) if s["face_scan_state"] else ""] for s in doc["studies"]], lang))
    parts.append(f"<h2>{t('page_module_results')}</h2>")
    rows = []
    for r in doc["module_results"]:
        if r["accepted"]:
            status = t("accepted") + " · " + t("review_" + r["review"])
            if r["whole_result_blocked"]:
                status += " · " + t("whole_result_withheld")
            detail = _codes(r["module_blocks"]) + " " + _codes(r["module_contradictions"])
        else:
            status = t("rejection_" + r["rejection"]["code"])
            detail = _codes(r["rejection"].get("codes"))
        rows.append([f"<code>{html.escape(r['result_id'])}</code>", status, detail])
    parts.append(_table(["", "", ""], rows, lang))
    parts.append(f"<h2>{t('page_outputs')}</h2>")
    rows = []
    for o in doc["outputs"]:
        if o["assessment"] == "available":
            what = t("available") + " · " + t("review_" + o["review"]) + " · " + t("validation_" + o["validation"])
            what += "".join(" · " + t(n) for n in o["notices"])
            detail = _codes(o["platform_blocks"]) + " " + _codes(o["module_blocks"])
        else:
            what = t("not_assessed") + " · " + t(o["reason"])
            detail = _codes(o["codes"])
        rows.append([t(o["output_id"]), what, detail])
    parts.append(_table(["", "", ""], rows, lang))
    parts.append(f"<h2>{t('page_contradictions')}</h2>")
    parts.append(_table(["", "", ""], [[t("topic_" + c["topic"]), t("withholds_" + c["withholds"]),
                                        _codes(c["sources"] + c["codes"])] for c in doc["contradictions"]], lang))
    if intake_report is not None:
        parts.append(f"<h2>{t('page_intake')}</h2>")
        parts.append(_table(["", "", ""], [
            [f"<code>{e['n']}</code> <code>{html.escape(e['type'])}</code>", t("fate_" + e["fate"]),
             _codes([e[k] for k in ("path", "reason") if e.get(k)] + ([f"of={e['of']}"] if "of" in e else [])
                    + [f"candidate={c}" for c in e.get("candidates", [])])]
            for e in intake_report["files"]], lang))
    return (f"<!DOCTYPE html><html lang='{lang}'><head><meta charset='utf-8'>"
            f"<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            f"<title>{t('page_case')} {html.escape(doc['case_id'])}</title><style>{STYLE}</style></head><body>"
            + "".join(parts) + "</body></html>\n")
