"""A page that shows what is in a case, with its statuses, without network (phase 1b; brief 6, rule 5).

One self-contained HTML file from the case document (and the intake report and the orchestrator's state, when
there are): the studies, the module results with their review and whether the platform read them, every output
with its reason or its notices, the contradictions, the steps of the processing with their states and reasons, the
intake's questions, duplicates and quarantine. A state of processing that is older than the latest intake or
declaration says so. An attachment's quality was not checked, and the page says that rather than nothing (brief
4.2). Phase 2: the frames of the case, each registration of a scan with a CBCT with its checks, outcomes and level,
the teeth «не суміщено» with their reasons and the marked ones with dental-ct's own move, the link of every dataset
to the avatar, the tooth map, and the layers on a chosen day with their ages («дата невідома» apart). An approximate
level carries «наближено — не для вимірів», a geometric registration «межі не валідовано», an unconfirmed side
«сторону не підтверджено» (brief 5.3-5.5). A stale case document (built from other data files, glossary or
parameters: `case.stale`) is refused: its derived parts are not trusted until it is made again. Every word comes
from the glossary (Ukrainian, or English); module and platform codes are shown as codes. No external URL, script,
style sheet or font: the page opens without network. The 3D viewer comes with phase 3. Phase 4: each face scan's
frame with its scale («масштаб не перевірено» unless an independent reference confirms millimetres), each
registration of a face scan with the upper jaw's scan or with another face scan - dental-face's own numbers as
codes, the platform's checks, outcomes and level - and each face scan's link.
"""
from __future__ import annotations

import html
from functools import lru_cache
from importlib import resources

import yaml

from . import params as P, registration, roles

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


def _level(level: str, t, registered: bool = True) -> str:
    """A link level in words, with the mark it carries (brief 5.3, 5.5); the patient frame's own CBCT is no
    registration (`registered=False`): no residual of it has bounds to validate."""
    mark = {"approximate": "approximate_link", "geometric": "limits_not_validated"}.get(level)
    if not registered and level == "geometric":
        mark = None
    return t("level_" + level) + (f" · {t(mark)}" if mark else "")


def _tooth_marks(x: dict, t) -> str:
    """A placed tooth's marks, with dental-ct's own move and turn of it where it gives them."""
    words = [t("tooth_mark_" + m) for m in x["marks"]]
    if "moved" in x["marks"]:
        nums = [f"{t(name)}: <code>{x[key]}</code>" for key, name in (("moved_mm", "page_moved_mm"),
                                                                       ("rotated_deg", "page_rotated_deg"))
                if x[key] is not None]
        words[x["marks"].index("moved")] += (" (" + ", ".join(nums) + ")") if nums else ""
    return f"<code>{x['fdi']}</code> " + " · ".join(words)


def _phase2(doc: dict, t, lang: str, day, params) -> list[str]:
    head = [t("page_col_what"), t("page_col_state"), t("page_col_detail")]
    parts = [f"<h2>{t('page_frames')}</h2>", _table(head, [
        [f"<code>{html.escape(f['frame_id'])}</code> {t('frame_kind_' + f['kind'])}"
         + (f" · {t('system_' + f['system'])}" if f.get("system") else ""),
         t("frame_state_" + f["state"]) + (f" · {t('face_scale_' + f['scale'])}" if "scale" in f else ""),
         _codes(f["defined_by"])] for f in doc["frames"]], lang)]
    rows = []
    for r in doc["registrations"]:
        checks = "<br>".join(f"{t('check_' + c['check'])}: {t('check_state_' + c['state'])} {_codes(c['codes'])}"
                             for c in r["checks"])
        mv = r["module_values"]
        fit = [f"{t('page_crown_fit')}: " + " · ".join(
            f"{name} <code>{mv[key]}</code>" for key, name in (("crown_fit_median_mm", t("page_median")),
                                                              ("crown_fit_p95_mm", "p95")) if mv[key] is not None)
               ] if mv["crown_fit_median_mm"] is not None or mv["crown_fit_p95_mm"] is not None else []
        held = registration.numbers_withheld(doc, r)
        if held:    # no number of it is shown (П-6, Д-25, Д-29): how many teeth, and why
            apart = [f"{t('numbers_withheld')}: {_codes(held)} · {t('tooth_state_not_registered')}: <code>"
                     f"{sum(x['state'] == 'not_registered' for x in r['teeth'])}</code> · {t('tooth_state_placed')}: "
                     f"<code>{sum(x['state'] == 'placed' for x in r['teeth'])}</code>"]
            marked = []
        else:
            apart = [f"<code>{x['fdi']}</code> {t('tooth_state_not_registered')}: "
                     + ", ".join(t("tooth_reason_" + why) for why in x["reasons"]) for x in r["teeth"]
                     if x["state"] == "not_registered"]
            marked = [_tooth_marks(x, t) + f" · {t('level_' + x['level'])}" for x in r["teeth"]
                      if x["state"] == "placed" and x["marks"]]
            withheld = registration.withheld_numbers(doc, r)        # a number dental-ct withholds: its reason above
            per_tooth = [f"<code>{x['fdi']}</code> {x['residual_median_mm']}" for x in r["teeth"]
                         if x["residual_median_mm"] is not None and x["fdi"] not in withheld]
            fit += [f"{t('page_tooth_residuals')}: " + " · ".join(per_tooth)] if per_tooth else []
        rows.append([f"<code>{html.escape(r['registration_id'])}</code> "
                     + (f"<code>{html.escape(r['scan_study'])}</code> → " if r["scan_study"] else "")
                     + f"<code>{html.escape(r['cbct_study'])}</code>",
                     _level(r["level"], t) + " · " + t("side_" + r["side"])
                     + "".join(" · " + t("mark_" + m) for m in r["marks"]) + " · " + t("identity_" + r["identity"]),
                     checks + ("<br>" + "<br>".join(fit + apart + marked) if fit or apart or marked else "")])
    parts += [f"<h2>{t('page_registrations')}</h2>", _table(head, rows, lang)]
    rows = []
    for r in doc["face_registrations"]:     # phase 4: dental-face's numbers as its codes, then the platform's checks
        mv = r["module_values"]
        values = [f"registered={str(mv['registered']).lower()}", f"start.kind={mv['start']['kind']}",
                  f"mirror.verdict={mv['mirror']['verdict']}", f"mirror.ratio={mv['mirror']['ratio']}"]
        values += [f"mirror.{k}={mv['mirror'][k]}" for k in ("cost_given", "cost_mirrored")
                   if mv["mirror"][k] is not None]
        if mv["region"] is not None:
            values += [f"region.{k}={mv['region'][k]}" for k in ("name", "triangles", "surface_triangles",
                                                                 "area_share")]
        if mv["registered"]:
            values += [f"scale={mv['scale']}", f"scale_estimated={str(mv['scale_estimated']).lower()}"] + [
                f"fit.{k}={mv['fit'][k]}" for k in ("residual_median", "residual_p95", "used_fraction", "stability",
                                                    "points_used", "band_final")]
        else:
            values.append(f"reason={mv['reason']}")
        values.append(f"params_sha256={mv['params_sha256']}")
        checks = "<br>".join(f"{t('check_' + c['check'])}: {t('check_state_' + c['state'])} {_codes(c['codes'])}"
                             for c in r["checks"])
        rows.append([f"<code>{html.escape(r['face_registration_id'])}</code> {t('face_pair_' + r['kind'])}: "
                     f"<code>{html.escape(r['face_study'])}</code> → "
                     + (f"<code>{html.escape(r['with_study'])}</code>" if r["with_study"] else t("page_none")),
                     # a registration that did not hold places nothing: said so, never worded as a layer's level
                     (_level(r["level"], t) if mv["registered"] else t("face_registration_not_held"))
                     + " · " + t("side_" + r["side"])
                     + "".join(" · " + t("mark_" + m) for m in r["marks"]) + " · " + t("identity_" + r["identity"]),
                     checks + "<br>" + _codes(values)])
    parts += [f"<h2>{t('page_face_registrations')}</h2>", _table(head, rows, lang)]
    rows = []
    for x in doc["links"]:
        detail = " · ".join(t("link_reason_" + why) for why in x["reasons"])
        if x.get("placed_as_in"):
            p = x["placed_as_in"]
            detail += (" · " if detail else "") + f"{t('page_placed_as_in')} <code>{html.escape(p['study_key'])}" \
                f"</code>: {t('mandible_' + p['mandible_state'])}"
        rows.append([f"<code>{html.escape(x['link_id'])}</code>",
                     _level(x["level"], t, bool(x["path"])) + " · " + t("link_side_" + x["side"])
                     + (" · " + t("identity_" + x["identity"]) if "identity" in x else "")
                     + (" · " + t("face_scale_" + x["scale"]) if "scale" in x else ""),
                     detail + " " + _codes(x["path"])])
    parts += [f"<h2>{t('page_links')}</h2>", _table(head, rows, lang)]
    regs = {r["registration_id"]: r for r in doc["registrations"]}
    links = {x["link_id"]: x for x in doc["links"]}

    def unplaced(rid: str) -> str:
        """Why the jaw of a registration the tooth map lists is not placed through it (Д-37): its link's reasons."""
        r = regs[rid]
        x = links.get(f"scan:{r['scan_study']}:{r['jaw']}") or {"reasons": [], "path": []}
        if x["path"] and x["path"][0] == r["transform_id"]:
            return ""
        why = " · ".join(t("link_reason_" + w) for w in x["reasons"]) if not x["path"] else \
            _codes(["placed_by_another_registration"])
        return f" · {t('page_not_placed')}" + (f": {why}" if why else "")

    parts += [f"<h2>{t('page_tooth_map')}</h2>", _table(head, [
        [f"<code>{x['fdi']}</code>", _codes(x["held_by"]),
         "<br>".join(f"<code>{html.escape(g['registration_id'])}</code> {t('tooth_state_' + g['state'])}"
                     + unplaced(g["registration_id"]) for g in x["registrations"])] for x in doc["tooth_map"]], lang)]
    days = [s["days_from_anchor"] for s in doc["studies"] if s["days_from_anchor"] is not None]
    if day is None and days:
        day = max(days)
    parts.append(f"<h2>{t('page_layers')}</h2>")
    if day is None:
        parts.append(f"<p>{t('page_no_dated_study')}</p>")
        return parts
    parts.append(f"<p>{t('page_layers_day')}: <code>{int(day)}</code></p>")
    rows = []
    for x in registration.layers_on(doc, int(day), params):
        if x["layer"].startswith("face_scan_"):         # a face scan's layer is per state
            name = t("face_scan") + " · " + t("face_state_" + x["layer"][len("face_scan_"):])
        else:
            name = t("layer_" + x["layer"]) if x["layer"].startswith("crowns_") else t(x["layer"])
        if x["study_key"]:
            state = f"<code>{html.escape(x['study_key'])}</code> · {t('page_layer_age')}: <code>{x['age_days']}</code>"
        else:
            state = t("page_tied") if x["tied"] else t("page_no_dated_study")
        state += " · " + t("check_state_" + x["age_check"])
        undated = (t("page_undated") + ": " + _codes(x["undated"])) if x["undated"] else ""
        rows.append([name, state, _codes(x["tied"]) + " " + undated + " " + _codes(x["codes"])])
    parts.append(_table(head, rows, lang))
    return parts


def render(doc: dict, intake_report: dict | None = None, lang: str = "uk", run_state: dict | None = None,
           basis: str | None = None, *, actor: roles.Actor, case_dir=None, day: int | None = None,
           params=None) -> str:
    """The page, for an actor who may view the case (the patient sees `roles.patient_view` instead). `basis`: the
    case folder's current `manifest.basis`; a run state from another basis is marked, and a case document that
    still holds that run's results is refused (it is older than its folder: `manifest.refresh` makes it again).
    A document its parser refuses (`case.problems`: an edited level, link or output) is refused; with `case_dir`, so
    is one its folder does not stand behind (`build.verify`)."""
    roles.require(actor, "view_case")
    from . import case

    params = params or P.load()
    old = case.stale(doc, params)
    if old:
        raise ValueError("the case document was derived with other " + ", ".join(old)
                         + ": make it again (manifest.refresh) before showing it")
    broken = case.problems(doc, params=params)      # an edited document is shown by nobody
    if broken:
        raise ValueError("the case document breaks the rules of its parser (" + "; ".join(broken[:3])
                         + "): make it again (manifest.refresh) before showing it")
    if case_dir is not None:
        from . import build

        problems = build.verify(case_dir, params=params)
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
    parts += _phase2(doc, t, lang, day, params or P.load())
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
