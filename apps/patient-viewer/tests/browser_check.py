"""Drive the viewer in a headless browser and report what it did, as JSON (used by test_in_browser.py).

    python3 browser_check.py URL OUT_DIR [--chrome PATH] [--decide [--other URL]] [--schema] [--failed] [--days]
                             [--stale]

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
the evidence of the first stop gone stale and reports the answers its form offers and the decisions tab.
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
            report["evidence_parts"] = item.evaluate("""(node) => {
                const kids = [...node.querySelector('.evidence').children];
                const h = kids.filter((k) => k.tagName === 'H3').map((k) => kids.indexOf(k));
                const f = kids.findIndex((k) => k.tagName === 'FORM');
                const text = (a, b) => kids.slice(a + 1, b).map((k) => k.innerText).join('\\n');
                return [text(h[0], h[1]), text(h[1], f)];
            }""")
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
