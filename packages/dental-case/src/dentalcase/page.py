"""A page that shows what is in a case, with its statuses, without network (phase 1b; brief 6, rule 5).

One self-contained HTML file from the case document (and the intake report and the orchestrator's state, when
there are): the studies, the module results with their review and whether the platform read them, every output
with its reason or its notices, the contradictions, the steps of the processing with their states and reasons, the
intake's questions, duplicates and quarantine. A state of processing that is older than the latest intake or
declaration says so. An attachment's quality was not checked, and the page says that rather than nothing (brief
4.2). Every word comes from the glossary (Ukrainian, or English); module and platform codes are shown as codes. No
external URL, script, style sheet or font: the page opens without network. The 3D viewer comes with phase 3.
"""
from __future__ import annotations

import html
from functools import lru_cache
from importlib import resources

import yaml

from . import roles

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


def render(doc: dict, intake_report: dict | None = None, lang: str = "uk", run_state: dict | None = None,
           basis: str | None = None, *, actor: roles.Actor, case_dir=None) -> str:
    """The page, for an actor who may view the case (the patient sees `roles.patient_view` instead). `basis`: the
    case folder's current `manifest.basis`; a run state from another basis is marked, and a case document that
    still holds that run's results is refused (it is older than its folder: `manifest.refresh` makes it again).
    With `case_dir`, a case document its folder does not stand behind (`build.verify`) is refused too."""
    roles.require(actor, "view_case")
    if case_dir is not None:
        from . import build

        problems = build.verify(case_dir)
        if problems:
            raise ValueError("the stored case is not what its folder says (" + ", ".join(problems)
                             + "): make it again (manifest.refresh) before showing it")
    outdated = run_state is not None and basis is not None and run_state.get("basis") != basis
    if outdated and any("-run-" in r["path"] for r in doc["module_results"]):
        raise ValueError("the case document holds the results of a run its folder no longer stands behind: "
                         "make it again (manifest.refresh) before showing it")
    t = lambda i: term(i, lang)  # noqa: E731
    head = [t("page_col_what"), t("page_col_state"), t("page_col_detail")]
    parts = [f"<h1>{t('page_case')} <code>{html.escape(doc['case_id'])}</code></h1>",
             f"<p class='notice'>{t('not_validated_notice')}. {t('automated_result_notice')}"
             + (f" {t('synthetic_data')}." if doc["synthetic"] else "") + "</p>"]
    parts.append(f"<h2>{t('page_studies')}</h2>")
    parts.append(_table([t("page_col_what"), t("mandible_state"), t("face_scan_state")], [
        [f"<code>{html.escape(s['study_key'])}</code> {t(s['modality'])}"
         + (f" — {t('attachment_' + s['attachment_kind'])}" if s["attachment_kind"] else ""),
         t("mandible_" + s["mandible_state"]),
         t("face_state_" + s["face_scan_state"]) if s["face_scan_state"] else
         (t("quality_not_checked") if s["modality"] == "attachment" else "")] for s in doc["studies"]], lang))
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
    parts.append(_table(head, rows, lang))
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
    parts.append(_table(head, rows, lang))
    parts.append(f"<h2>{t('page_contradictions')}</h2>")
    parts.append(_table(head, [[t("topic_" + c["topic"]), t("withholds_" + c["withholds"]),
                                        _codes(c["sources"] + c["codes"])] for c in doc["contradictions"]], lang))
    if run_state is not None:
        parts.append(f"<h2>{t('page_steps')}</h2>")
        if outdated:
            parts.append(f"<p class='notice'>{t('page_run_outdated')}</p>")
        parts.append(_table(head, [
            [f"<code>{html.escape(st['step'])}</code>", t("step_" + st["state"]),
             " · ".join(t("step_reason_" + r) for r in st["reasons"]) + " " + _codes(st["codes"])]
            for st in run_state["steps"]], lang))
    if intake_report is not None:
        parts.append(f"<h2>{t('page_intake')}</h2>")
        parts.append(_table(head, [
            [f"<code>{e['n']}</code> <code>{html.escape(e['type'])}</code>", t("fate_" + e["fate"]),
             (t("intake_reason_" + e["reason"]) + " " if e.get("reason") else "")
             + _codes(([e["path"]] if e.get("path") else []) + ([f"of={e['of']}"] if "of" in e else [])
                      + [f"candidate={c}" for c in e.get("candidates", [])] + list(e.get("marks") or []))]
            for e in intake_report["files"]], lang))
    return (f"<!DOCTYPE html><html lang='{lang}'><head><meta charset='utf-8'>"
            f"<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            f"<title>{t('page_case')} {html.escape(doc['case_id'])}</title><style>{STYLE}</style></head><body>"
            + "".join(parts) + "</body></html>\n")
