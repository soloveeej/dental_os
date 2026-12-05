"""Drive the viewer in a headless browser and report what it did, as JSON (used by test_in_browser.py).

    python3 browser_check.py URL OUT_DIR [--chrome PATH] [--decide [--other URL]] [--schema] [--failed] [--days]
                             [--stale] [--faces] [--face-refused] [--face-words STUDY] [--lens ID]

Needs Playwright for Python and a Chrome or Chromium; it imports nothing of dental_os (the server runs in the test's
own process). It records every request the page makes and every console error; waits for the 3D view; reads the
caveats, the marks, the studies not drawn, the queue, where the labels and each side's structures stand on the screen;
switches the page's language and back; with `--decide` opens the evidence of the first pair whose identity waits for
the clinician, checks that the evidence comes before the answers, and records one decision through the form - with
`--other`, another clinician's decision on another pair reaches the server first (through the API, as that clinician's
page would send it), so the page's first answer is refused, the page shows the case again, and the answer is given
again; opens the module's report in its frame; with `--schema` only waits for the schema of a case without 3D data;
with `--failed`, for the schema a scene not drawn leaves (a surface the server refuses), then watches a while longer;
with `--days`, chooses a day and at once no day, and reports which choice the scene shown is of; with `--stale`, opens
the evidence of the first stop gone stale and reports the answers its form offers and the decisions tab; with
`--faces` (phase 4), reports the approximate layers and the scans offered alone as the page first shows them, turns
the first approximate layer on (its caption, the section, the requests made), shows a face scan alone (its caption,
no side label, the section) and comes back to the avatar (the approximate layer off again); with `--face-refused`,
turns the first approximate layer on where the surface received is not one the page reads, and reports what the page
says and that the layer stays off; with `--face-words STUDY`, shows that face scan alone and reports its caption in
both languages, then opens the evidence of its first pair in the queue and reports, as the page words them, the
module's values and the platform's outcome of each of the pair's registrations; with `--lens ID` (phase 5), chooses
that lens and reports its pane in both languages, the questions it shows open and the lenses offered - with
`--lens-elsewhere URL`, another clinician sets the case's cephalogram analysis aside (through the API, as that
clinician's page would send it) after the page was loaded and before the lens is chosen; with `--lens-fail`, the lens then fails to come
(the server's answer replaced by a refusal) when it is chosen again, and is chosen once more when it comes; then an
entry is written while it fails to come again, and the page shows the case anew without it.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

from playwright.sync_api import sync_playwright


def _drawn(page, at_least: int, timeout: float = 180.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        v = page.get_attribute("body", "data-drawn")
        if v is not None and int(v) >= at_least:
            return int(v)
        time.sleep(0.25)
    return None


def _reloads(page, at_least: int, timeout: float = 180.0) -> int | None:
    """The times the page showed the case again (a decision recorded, a refusal because the case changed)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        v = page.get_attribute("body", "data-reloads")
        if v is not None and int(v) >= at_least:
            return int(v)
        time.sleep(0.25)
    return None


def _decide_elsewhere(page, url: str, not_item: str) -> dict:
    """Another clinician's decision, sent as that clinician's page sends it: the session, the queue, the evidence of a
    pair whose identity waits (another than `not_item`), then the answer."""
    parts = urlsplit(url)
    base, token = f"{parts.scheme}://{parts.netloc}", parts.fragment.split("=", 1)[1]
    head = {"Authorization": f"Bearer {token}"}
    session = page.request.get(base + "/api/session", headers=head).json()
    queue = page.request.get(base + "/api/queue", headers=head).json()
    item = next(i for i in reversed(queue["items"]) if i["what"] == "pair_identity" and i["item_id"] != not_item)
    subject = item["decision"]["subject"]
    ev = page.request.get(f"{base}/api/evidence?kind=pair_identity&subject={quote(json.dumps(subject))}",
                          headers=head)
    r = page.request.post(base + "/api/decisions", headers={**head, "Content-Type": "application/json"},
                          data=json.dumps({"kind": "pair_identity", "subject": subject, "answer": "same_patient",
                                           "case_sha256": session["case_sha256"]}))
    return {"item": item["item_id"], "evidence": ev.status, "status": r.status}


def _set_aside_elsewhere(page, url: str) -> dict:
    """Another clinician sets the case's cephalogram analysis aside (the scene stays drawn), as that clinician's page
    sends it: the session, the case, the evidence of the result, then the answer «not used» with its note."""
    parts = urlsplit(url)
    base, token = f"{parts.scheme}://{parts.netloc}", parts.fragment.split("=", 1)[1]
    head = {"Authorization": f"Bearer {token}"}
    session = page.request.get(base + "/api/session", headers=head).json()
    doc = page.request.get(base + "/api/case", headers=head).json()
    result = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "ceph_analysis")
    subject = {"result_sha256": result["sha256"]}
    ev = page.request.get(f"{base}/api/evidence?kind=result_use&subject={quote(json.dumps(subject))}", headers=head)
    r = page.request.post(base + "/api/decisions", headers={**head, "Content-Type": "application/json"},
                          data=json.dumps({"kind": "result_use", "subject": subject, "answer": "not_used",
                                           "note": "set aside by another clinician",
                                           "case_sha256": session["case_sha256"]}))
    after = page.request.get(base + "/api/case", headers=head).json()
    return {"result_id": result["result_id"], "evidence": ev.status, "status": r.status,
            "case_version_before": doc["case_version"], "case_version_after": after["case_version"]}


def _attr(page, name: str, want=None, timeout: float = 120.0):
    """The body's data attribute `name`, once it is `want` (or as it is after the wait)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        v = page.get_attribute("body", name)
        if want is None or v == want:
            return v
        time.sleep(0.25)
    return page.get_attribute("body", name)


def _section(page) -> dict:
    return {"disabled": page.evaluate("document.getElementById('section-axis').disabled"),
            "value": page.input_value("#section-axis"),
            "note": page.inner_text("#section-note") if page.evaluate(
                "!document.getElementById('section-note').hidden") else ""}


def _caption(page) -> str:
    return "" if page.evaluate("document.getElementById('caption').hidden") else page.inner_text("#caption")


def _faces(page, report: dict, out: Path, refused: bool) -> None:
    """The face scans on the page (phase 4): what is offered, an approximate layer turned on, a scan alone."""
    views_asked = lambda: [u for u in report["requests"] if "/api/views/" in u]     # noqa: E731
    report["approx_text"] = page.inner_text("#approx")
    report["approx_boxes"] = page.locator("#approx input[type=checkbox]").evaluate_all(
        "(xs) => xs.map((x) => [x.dataset.approx, x.checked])")
    report["alone_options"] = page.locator("#alone option").evaluate_all("(xs) => xs.map((x) => x.value)")
    report["before"] = {"approx": json.loads(_attr(page, "data-approx") or "[]"), "caption": _caption(page),
                        "section": _section(page), "views_asked": len(views_asked()),
                        "not_drawn": page.inner_text("#not-drawn"), "layers": page.inner_text("#layers")}
    report["alone_disabled"] = page.evaluate("document.getElementById('alone').disabled")
    if not report["approx_boxes"]:                            # nothing offered (a role that is shown no face)
        page.screenshot(path=str(out / "no_face.png"))
        return
    page.select_option("#section-axis", "lr")                 # a section chosen before the layer is turned on
    report["section_chosen"] = _section(page)
    first = report["approx_boxes"][0][0]
    page.locator(f'#approx input[data-approx="{first}"]').check()
    if refused:
        deadline = time.time() + 60
        while time.time() < deadline and not page.inner_text("#status").strip():
            time.sleep(0.25)
        time.sleep(1)
        report["status"] = page.inner_text("#status")
        report["after"] = {"approx": json.loads(_attr(page, "data-approx") or "[]"), "caption": _caption(page),
                           "section": _section(page), "drawn": int(page.get_attribute("body", "data-drawn") or -1),
                           "boxes": page.locator("#approx input[type=checkbox]").evaluate_all(
                               "(xs) => xs.map((x) => [x.dataset.approx, x.checked])")}
        page.screenshot(path=str(out / "face_refused.png"))
        return
    _attr(page, "data-approx", json.dumps([first]))
    time.sleep(1)
    report["on"] = {"approx": json.loads(_attr(page, "data-approx") or "[]"), "caption": _caption(page),
                    "drawn_as": json.loads(_attr(page, "data-approx-drawn") or "[]"),
                    "section": _section(page), "views_asked": views_asked()[report["before"]["views_asked"]:],
                    "drawn": int(page.get_attribute("body", "data-drawn") or -1),
                    "side_labels_hidden": page.evaluate(
                        "document.getElementById('side-right').hidden || document.getElementById('side-left').hidden"),
                    "approx_text": page.inner_text("#approx")}
    page.screenshot(path=str(out / "approximate.png"))
    # the page in English: the captions are the glossary's
    page.click("#lang")
    report["on_en"] = {"caption": _caption(page), "section": _section(page)}
    page.click("#lang")
    # turned off again by hand: the caption goes, the section comes back (with no plane chosen)
    page.locator(f'#approx input[data-approx="{first}"]').uncheck()
    _attr(page, "data-approx", "[]")
    report["off"] = {"approx": json.loads(_attr(page, "data-approx") or "[]"), "caption": _caption(page),
                     "section": _section(page), "views_asked": len(views_asked())}
    page.locator(f'#approx input[data-approx="{first}"]').check()
    _attr(page, "data-approx", json.dumps([first]))
    report["on_again"] = {"views_asked": len(views_asked())}        # the surface is asked for once
    # one face scan alone, in its own frame
    alone = next(v for v in report["alone_options"] if v)
    before = len(views_asked())
    page.select_option("#alone", alone)
    _attr(page, "data-alone", alone)
    _drawn(page, 1)
    time.sleep(1)
    report["alone"] = {"key": alone, "data_alone": _attr(page, "data-alone"), "caption": _caption(page),
                       "drawn": int(page.get_attribute("body", "data-drawn") or -1),
                       "sides": page.get_attribute("body", "data-sides"),
                       "side_labels_hidden": page.evaluate(
                           "document.getElementById('side-right').hidden && document.getElementById('side-left').hidden"),
                       "section": _section(page), "approx": json.loads(_attr(page, "data-approx") or "[]"),
                       "approx_text": page.inner_text("#approx"), "layers": page.inner_text("#layers"),
                       "views_asked": views_asked()[before:],
                       "canvas_hidden": page.evaluate("document.getElementById('canvas').hidden")}
    page.screenshot(path=str(out / "alone.png"))
    # back to the avatar: drawn anew, the approximate layer off again
    page.select_option("#alone", "")
    _attr(page, "data-alone", "")
    report["back"] = {"drawn": _drawn(page, 2), "approx": json.loads(_attr(page, "data-approx") or "[]"),
                      "caption": _caption(page), "section": _section(page),
                      "boxes": page.locator("#approx input[type=checkbox]").evaluate_all(
                          "(xs) => xs.map((x) => [x.dataset.approx, x.checked])"),
                      "side_labels_hidden": page.evaluate(
                          "document.getElementById('side-right').hidden || document.getElementById('side-left').hidden")}
    page.screenshot(path=str(out / "back.png"))


EVIDENCE_PARTS = """(node) => {
    const kids = [...node.querySelector('.evidence').children];
    const h = kids.filter((k) => k.tagName === 'H3').map((k) => kids.indexOf(k));
    const f = kids.findIndex((k) => k.tagName === 'FORM');
    const text = (a, b) => kids.slice(a + 1, b).map((k) => k.innerText).join('\\n');
    return [text(h[0], h[1]), text(h[1], f)];
}"""


def _face_words(page, report: dict, out: Path, key: str) -> None:
    """The words of one face scan (phase 4, after its review): looked at alone - its caption, in both languages - and,
    back at the avatar, the evidence of its first pair in the queue: the module's values of each of the pair's
    registrations, then the platform's outcome of each."""
    page.select_option("#alone", key)
    _attr(page, "data-alone", key)
    _drawn(page, 1)
    time.sleep(1)
    report["alone"] = {"key": key, "data_alone": _attr(page, "data-alone"), "caption": _caption(page)}
    page.click("#lang")
    report["alone"]["caption_en"] = _caption(page)
    page.click("#lang")
    page.screenshot(path=str(out / "face_words_alone.png"))
    page.select_option("#alone", "")
    _attr(page, "data-alone", "")
    _drawn(page, 2)
    item = page.locator(f'.item[data-item^="platform:face_pair_identity:{key}:"]').first
    report["item"] = item.get_attribute("data-item")
    item.locator("button").first.click()
    item.locator(".evidence form").wait_for(timeout=60000)
    report["evidence_parts"] = item.evaluate(EVIDENCE_PARTS)
    page.screenshot(path=str(out / "face_words_evidence.png"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("out")
    ap.add_argument("--chrome")
    ap.add_argument("--decide", action="store_true")
    ap.add_argument("--other", help="another clinician's URL: decides first, through the API")
    ap.add_argument("--schema", action="store_true")
    ap.add_argument("--failed", action="store_true")
    ap.add_argument("--days", action="store_true")
    ap.add_argument("--stale", action="store_true")
    ap.add_argument("--faces", action="store_true")
    ap.add_argument("--face-refused", action="store_true")
    ap.add_argument("--face-words", help="a face study's key: its caption alone and the evidence of its pair")
    ap.add_argument("--lens", help="a lens's id: its pane, as the page shows it, in both languages")
    ap.add_argument("--lens-entry", help="with --lens: write this entry on the first question offered, through the form")
    ap.add_argument("--lens-revoke", help="with --lens-entry: revoke it from the decisions pane, with this note")
    ap.add_argument("--lens-elsewhere", help="with --lens: another clinician's URL - sets the cephalogram analysis "
                    "aside after the page was loaded, before the lens is chosen")
    ap.add_argument("--lens-fail", action="store_true", help="with --lens: the lens fails to come once")
    ap.add_argument("--lens-switch", help="with --lens: this lens chosen first, its answer held until the lens of "
                    "--lens is chosen and shown - then let through")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    report: dict = {"requests": [], "errors": [], "failed": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=a.chrome or None,
                                    args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 1500, "height": 1000})
        page.on("request", lambda r: report["requests"].append(r.url))
        # a console error but the browser's own line for an answer that is not 2xx (those are `failed`, with their
        # request): the test says which answers may fail
        page.on("console", lambda m: report["errors"].append(m.text) if m.type == "error"
                and not m.text.startswith("Failed to load resource") else None)
        page.on("response", lambda r: report["failed"].append([r.status, r.request.method, urlsplit(r.url).path])
                if r.status >= 400 else None)
        page.on("pageerror", lambda e: report["errors"].append(f"pageerror: {e}"))
        page.goto(a.url)
        report["address_after_start"] = page.url
        if a.schema:
            page.wait_for_selector("#schema .schema-caption", timeout=60000)
            time.sleep(1)
            report["drawn"] = int(page.get_attribute("body", "data-drawn") or -1)
            report["schema_caption"] = page.inner_text("#schema .schema-caption")
            report["caveats"] = page.inner_text("#caveats")
            report["canvas_hidden"] = page.evaluate("document.getElementById('canvas').hidden")
            # no mark of the patient's sides without a scene whose side dental-ct confirms (brief 5.4)
            report["side_labels_hidden"] = page.evaluate(
                "document.getElementById('side-right').hidden && document.getElementById('side-left').hidden")
            page.screenshot(path=str(out / "schema.png"))
            browser.close()
            print(json.dumps(report))
            return 0
        if a.failed:
            page.wait_for_selector("#schema .schema-caption", timeout=120000)
            time.sleep(4)                    # long enough for a page that kept asking again to show it
            report["drawn"] = int(page.get_attribute("body", "data-drawn") or -1)
            report["reloads"] = int(page.get_attribute("body", "data-reloads") or 0)
            report["status"] = page.inner_text("#status")
            report["notice"] = page.inner_text("#notice")
            report["layers"] = page.inner_text("#layers")
            report["canvas_hidden"] = page.evaluate("document.getElementById('canvas').hidden")
            report["schema_caption"] = page.inner_text("#schema .schema-caption")
            page.screenshot(path=str(out / "failed.png"))
            browser.close()
            print(json.dumps(report))
            return 0
        report["drawn"] = _drawn(page, 1)
        time.sleep(1)
        if a.faces or a.face_refused:
            _faces(page, report, out, refused=a.face_refused)
            browser.close()
            print(json.dumps(report))
            return 0
        if a.face_words:
            _face_words(page, report, out, a.face_words)
            browser.close()
            print(json.dumps(report))
            return 0
        if a.lens:
            report["lens_options"] = page.locator("#lens option").evaluate_all("(xs) => xs.map((x) => x.value)")
            report["tab_hidden_before"] = page.evaluate("document.getElementById('tab-lens').hidden")
            # the lenses' names only until one is chosen: nothing shown, no evidence recorded (Д-146)
            report["lens_requests_before"] = [u for u in report["requests"] if "/api/lenses" in u]
            switches = "(xs) => Object.fromEntries(xs.map((x) => [x.getAttribute('aria-label'), x.checked]))"
            report["layers_before"] = page.locator("#layers input[type=checkbox]").evaluate_all(switches)
            reloads = int(page.get_attribute("body", "data-reloads") or 0)
            if a.lens_elsewhere:               # the case changes between the page's load and the lens's choice
                report["case_line_before"] = page.inner_text("#case-line")
                report["elsewhere"] = _set_aside_elsewhere(page, a.lens_elsewhere)
            page.select_option("#lens", a.lens)
            if a.lens_elsewhere:
                report["reloads_after_lens"] = (_reloads(page, reloads + 1) or 0) - reloads
                report["case_line_after"] = page.inner_text("#case-line")
                report["notice_after_lens"] = page.inner_text("#notice")
            page.wait_for_selector("#pane-lens:not([hidden]) h3", timeout=60000)
            report["layers_with_lens"] = page.locator("#layers input[type=checkbox]").evaluate_all(switches)
            for d in page.locator("#pane-lens details").all():          # every question open, to read it whole
                d.evaluate("(x) => { x.open = true; }")
            report["lens_pane"] = page.inner_text("#pane-lens")
            report["lens_questions"] = page.locator("#pane-lens details").evaluate_all(
                "(xs) => xs.map((x) => x.dataset.question)")
            # each result the lens takes findings from: its report buttons (brief 5.7: a click opens the evidence)
            report["lens_result_buttons"] = page.locator("#pane-lens [data-result]").evaluate_all(
                "(xs) => Object.fromEntries(xs.map((x) => [x.dataset.result, x.querySelectorAll('button').length]))")
            report["lens_requests_after"] = [u for u in report["requests"] if "/api/lenses" in u]
            report["lens_result_headers"] = page.locator("#pane-lens [data-result]").evaluate_all(
                "(xs) => Object.fromEntries(xs.map((x) => [x.dataset.result, x.querySelector('header').innerText]))")
            # the draft list's parts, each as the page shows it (or absent)
            report["lens_parts"] = {k: page.inner_text("#" + k) if page.locator("#" + k).count() else None
                                    for k in ("lens-no-rules", "lens-no-verdict", "lens-verdicts", "lens-entries")}
            report["entry_questions_offered"] = page.locator("#lens-entry-question option").evaluate_all(
                "(xs) => xs.map((x) => x.value)") if page.locator("#lens-entry-question").count() else None
            report["lens_tab"] = page.inner_text("#tab-lens")
            # the header of each group of values under its result (its study, day, links and the not-validated mark)
            report["lens_group_headers"] = page.locator("#pane-lens details[data-question] div.muted:not(.lens-blocks)") \
                .evaluate_all("(xs) => xs.map((x) => x.innerText)")
            # each tooth in a scan's frame whose registration marks it, as the page writes it (lens 2)
            report["lens_placements"] = page.locator("#pane-lens .lens-placements li").evaluate_all(
                "(xs) => xs.map((x) => x.innerText)")
            # a click on a finding opens its evidence: its result's report, as its module made it (brief 5.7)
            evidence = page.locator("#pane-lens details[data-question] .lens-evidence")
            report["lens_evidence_buttons"] = evidence.count()
            if evidence.count():
                report["lens_evidence_opened"] = {"finding": evidence.first.locator(
                    "xpath=ancestor::li[@data-finding][1]").get_attribute("data-finding")}
                evidence.first.click()
                page.frame_locator("#report-frame").locator("h1").first.wait_for(timeout=60000)
                report["lens_evidence_opened"]["title"] = page.inner_text("#report-title")
                page.click("#report-close")
            # each count of values a reason holds back, as the page writes it
            report["lens_held"] = page.locator("#pane-lens .lens-held").evaluate_all("(xs) => xs.map((x) => x.textContent)")
            # and the findings without a value held back with them, counted apart (RC5B-01)
            report["lens_held_not_given"] = page.locator("#pane-lens .lens-held-not-given").evaluate_all(
                "(xs) => xs.map((x) => x.textContent)")
            page.screenshot(path=str(out / "lens.png"))
            page.click("#lang")
            page.wait_for_function("document.documentElement.lang === 'en'")
            for d in page.locator("#pane-lens details").all():
                d.evaluate("(x) => { x.open = true; }")
            report["lens_pane_en"] = page.inner_text("#pane-lens")
            page.click("#lang")
            if a.lens_entry:
                report["entry_questions"] = page.locator("#lens-entry-question option").evaluate_all(
                    "(xs) => xs.map((x) => x.value)")
                before = int(page.get_attribute("body", "data-reloads") or 0)
                page.fill("#pane-lens .lens-entry textarea", a.lens_entry)
                page.click("#pane-lens .lens-entry button[type=submit]")
                report["reloads_after_entry"] = _reloads(page, before + 1)
                page.wait_for_selector("#lens-entries", timeout=60000)
                report["entries"] = page.inner_text("#lens-entries")
                report["no_rules_after_entry"] = page.inner_text("#lens-no-rules")
                if a.lens_revoke:              # the entry in the decisions pane names its lens and question; its
                    page.click("#tab-decisions")   # revocation opens the lens first (its evidence), on that question
                    box = page.locator("#pane-decisions .item").filter(has_text=a.lens_entry).first
                    report["decision_header"] = box.locator("header").inner_text()
                    # its tags' kinds: a lens entry is a note, no gate passed or stopped (the re-check, RC5-16)
                    report["decision_tags"] = box.locator("header .tag").evaluate_all(
                        "(xs) => xs.map((x) => x.className)")
                    box.locator("button").first.click()
                    page.wait_for_selector("#pane-lens:not([hidden]) .lens-entry form", timeout=60000)
                    report["revoke_question"] = page.input_value("#lens-entry-question")
                    form = page.locator("#pane-lens .lens-entry form")
                    report["revoke_answers"] = form.locator("input[type=radio]").evaluate_all(
                        "(xs) => xs.map((x) => x.value)")
                    form.locator('input[value="revoked"]').check()
                    form.locator("textarea").fill(a.lens_revoke)
                    before = int(page.get_attribute("body", "data-reloads") or 0)
                    form.locator("button[type=submit]").click()
                    report["reloads_after_revoke"] = _reloads(page, before + 1)
                    page.click("#tab-decisions")
                    report["decisions_after_revoke"] = page.inner_text("#pane-decisions")
                    page.click("#tab-lens")
            if a.lens_fail:                    # the lens refused once: said in its pane, never the lens shown before
                def refuse(route):
                    route.fulfill(status=500, content_type="application/json", body=json.dumps({"error": "server_error"}))

                def whole(u: str) -> bool:          # the lens chosen (never the lenses' names)
                    return urlsplit(u).path == "/api/lenses" and "lens=" in urlsplit(u).query
                page.route(whole, refuse)
                page.select_option("#lens", "")
                page.select_option("#lens", a.lens)
                page.wait_for_selector("#lens-error", timeout=60000)
                report["lens_fail_pane"] = page.inner_text("#pane-lens")
                report["lens_fail_pane_hidden"] = page.evaluate("document.getElementById('pane-lens').hidden")
                report["lens_fail_headings"] = page.locator("#pane-lens h3").count()
                # no lens held, none of its layer choice: every layer as without a lens
                report["layers_on_fail"] = page.locator("#layers input[type=checkbox]").evaluate_all(switches)
                page.unroute(whole, refuse)
                page.select_option("#lens", "")
                page.select_option("#lens", a.lens)
                page.wait_for_selector("#pane-lens:not([hidden]) h3", timeout=60000)
                report["lens_error_after"] = page.locator("#lens-error").count()
                # the case shown again (an entry recorded) while the lens does not come: its pane says so, the rest of
                # the case is shown anew
                page.fill("#pane-lens .lens-entry textarea", "written while the lens does not come")
                page.route(whole, refuse)
                before = int(page.get_attribute("body", "data-reloads") or 0)
                page.click("#pane-lens .lens-entry button[type=submit]")
                report["reloads_on_fail"] = (_reloads(page, before + 1) or 0) - before
                page.wait_for_selector("#lens-error", timeout=60000)
                report["lens_fail_on_reload"] = page.inner_text("#pane-lens")
                report["case_line_on_fail"] = page.inner_text("#case-line")
                page.unroute(whole, refuse)
            if a.lens_switch:                  # one lens chosen, then another before the first came: the second stays
                held = []

                def hold(route):
                    held.append(route)

                def first(u: str) -> bool:
                    return urlsplit(u).path == "/api/lenses" and f"lens={a.lens_switch}" in urlsplit(u).query
                page.route(first, hold)
                page.select_option("#lens", "")
                page.select_option("#lens", a.lens_switch)
                for _ in range(300):
                    if held:
                        break
                    page.wait_for_timeout(100)
                page.select_option("#lens", a.lens)
                page.wait_for_selector("#pane-lens:not([hidden]) h3", timeout=60000)
                report["lens_switch_before"] = page.locator("#pane-lens h3").first.inner_text()
                for r in held:
                    r.continue_()
                page.wait_for_timeout(2500)
                report["lens_switch_held"] = len(held)
                report["lens_switch_title"] = page.locator("#pane-lens h3").first.inner_text() \
                    if page.locator("#pane-lens h3").count() else None
                # again, the first lens's answer now a failure: the chosen lens stays, no error in its pane (RC5A-04)
                held.clear()
                page.select_option("#lens", a.lens_switch)
                for _ in range(300):
                    if held:
                        break
                    page.wait_for_timeout(100)
                page.select_option("#lens", a.lens)
                page.wait_for_selector("#pane-lens:not([hidden]) h3", timeout=60000)
                for r in held:
                    r.fulfill(status=500, content_type="application/json", body=json.dumps({"error": "server_error"}))
                page.wait_for_timeout(2500)
                report["lens_switch_fail_held"] = len(held)
                report["lens_switch_fail_title"] = page.locator("#pane-lens h3").first.inner_text() \
                    if page.locator("#pane-lens h3").count() else None
                report["lens_switch_fail_error"] = page.locator("#lens-error").count()
                page.unroute(first, hold)
            page.select_option("#lens", "")
            report["layers_after"] = page.locator("#layers input[type=checkbox]").evaluate_all(switches)
            report["tab_hidden_after"] = page.evaluate("document.getElementById('tab-lens').hidden")
            report["pane_hidden_after"] = page.evaluate("document.getElementById('pane-lens').hidden")
            browser.close()
            print(json.dumps(report))
            return 0
        if a.stale:
            item = page.locator('.item[data-item^="platform:decision_stale:"]').first
            report["stale_item"] = item.get_attribute("data-item")
            item.locator("button").first.click()
            item.locator(".evidence form").wait_for(timeout=60000)
            report["stale_answers"] = item.locator("input[type=radio]").evaluate_all("(xs) => xs.map((x) => x.value)")
            page.click("#tab-decisions")
            report["decisions_pane"] = page.inner_text("#pane-decisions")
            browser.close()
            print(json.dumps(report))
            return 0
        if a.days:
            day = page.eval_on_selector("#day", "(s) => [...s.options].map((o) => o.value).find((v) => v !== '')")
            page.select_option("#day", day)          # the server answers this one late (the test delays it)
            page.select_option("#day", "")
            time.sleep(6)
            report["chosen_day"] = day
            report["scene_day"] = page.get_attribute("body", "data-scene-day")
            report["day_value"] = page.input_value("#day")
            report["drawn_after"] = int(page.get_attribute("body", "data-drawn") or -1)
            browser.close()
            print(json.dumps(report))
            return 0
        report["caveats"] = page.inner_text("#caveats")
        report["marks"] = page.inner_text("#marks")
        report["not_drawn"] = page.inner_text("#not-drawn")
        report["queue_tab"] = page.inner_text("#tab-queue")
        report["side_labels"] = [page.inner_text("#side-right"), page.inner_text("#side-left")]
        # where each label stands on the screen (its centre's x): the view is from the front, so the patient's right
        # is on the screen's left (LPS, never mirrored: brief 5.4)
        report["side_label_x"] = [(lambda b: b["x"] + b["width"] / 2)(page.locator(sel).bounding_box())
                                  for sel in ("#side-right", "#side-left")]
        # where the patient's own right and left structures stand (the page measures their centres on the screen)
        report["sides"] = json.loads(page.get_attribute("body", "data-sides") or "null")
        report["banner"] = page.inner_text("#banner")
        page.screenshot(path=str(out / "view.png"))
        # the page in English and back: every word from the glossary in the chosen language
        page.click("#lang")
        report["banner_en"] = page.inner_text("#banner")
        report["side_labels_en"] = [page.inner_text("#side-right"), page.inner_text("#side-left")]
        report["lang_en"] = page.evaluate("document.documentElement.lang")
        page.click("#lang")
        report["banner_back"] = page.inner_text("#banner")
        # the case shown again by its button: the token kept, the scene as it was
        base = int(page.get_attribute("body", "data-reloads") or 0)
        page.click("#reload")
        report["reloads_by_button"] = (_reloads(page, base + 1) or 0) - base
        report["drawn_after_reload"] = int(page.get_attribute("body", "data-drawn") or -1)
        base += report["reloads_by_button"]
        if a.decide:
            item = page.locator('.item[data-item^="platform:pair_identity:"]').first
            report["decision_item"] = item.get_attribute("data-item")
            item.locator("button").first.click()
            item.locator(".evidence form").wait_for(timeout=60000)
            ev = item.locator(".evidence")
            heads = ev.locator("h3").all_inner_texts()
            report["evidence_heads"] = heads
            report["evidence_text"] = ev.inner_text()
            # the evidence before the platform's outcome before the answers (brief 5.8), and the text of each part
            report["evidence_order"] = item.evaluate("""(node) => {
                const ev = node.querySelector('.evidence');
                const pos = (el) => [...ev.children].indexOf(el);
                const h = [...ev.querySelectorAll(':scope > h3')];
                return [pos(h[0]), pos(h[1]), pos(ev.querySelector(':scope > form'))];
            }""")
            report["evidence_parts"] = item.evaluate(EVIDENCE_PARTS)
            item.locator("input[type=radio]").first.check()
            if a.other:
                report["other_decision"] = _decide_elsewhere(page, a.other, report["decision_item"])
                item.locator("button[type=submit]").click()
                # refused: the case changed since the page showed it; the page shows the case again and says why
                report["reloads_after_refusal"] = (_reloads(page, base + 1) or 0) - base
                report["refused_message"] = page.inner_text("#notice")
                report["refused_class"] = page.get_attribute("#notice", "class")
                item = page.locator(f'.item[data-item="{report["decision_item"]}"]')
                item.locator("button").first.click()
                item.locator(".evidence form").wait_for(timeout=60000)
                item.locator("input[type=radio]").first.check()
            item.locator("button[type=submit]").click()
            report["reloads_after_decision"] = (_reloads(page, base + (2 if a.other else 1)) or 0) - base
            report["decision_message"] = page.inner_text("#notice")
            _drawn(page, 1)
            page.click("#tab-decisions")
            report["decisions_pane"] = page.inner_text("#pane-decisions")
            page.screenshot(path=str(out / "decided.png"))
        page.click("#tab-queue")
        page.locator("#caveats button").first.click()
        page.frame_locator("#report-frame").locator("h1").first.wait_for(timeout=60000)
        report["report_h1"] = page.frame_locator("#report-frame").locator("h1").first.inner_text()
        report["report_scripts"] = page.frame_locator("#report-frame").locator("script").count()
        page.screenshot(path=str(out / "report.png"))
        browser.close()
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
