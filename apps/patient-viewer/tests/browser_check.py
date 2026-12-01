"""Drive the viewer in a headless browser and report what it did, as JSON (used by test_in_browser.py).

    python3 browser_check.py URL OUT_DIR [--chrome PATH] [--decide] [--schema]

Needs Playwright for Python and a Chrome or Chromium; it imports nothing of dental_os (the server runs in the test's
own process). It records every request the page makes and every console error; waits for the 3D view; reads the
caveats, the marks, the studies not drawn and the queue; with `--decide` opens the evidence of the first pair whose
identity waits for the clinician, checks that the evidence comes before the answers, and records one decision through
the form; opens the module's report in its frame; with `--schema` only waits for the schema of a case without 3D data.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


def _drawn(page, at_least: int, timeout: float = 180.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        v = page.get_attribute("body", "data-drawn")
        if v is not None and int(v) >= at_least:
            return int(v)
        time.sleep(0.25)
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("out")
    ap.add_argument("--chrome")
    ap.add_argument("--decide", action="store_true")
    ap.add_argument("--schema", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    report: dict = {"requests": [], "errors": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=a.chrome or None,
                                    args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 1500, "height": 1000})
        page.on("request", lambda r: report["requests"].append(r.url))
        page.on("console", lambda m: report["errors"].append(m.text) if m.type == "error" else None)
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
            page.screenshot(path=str(out / "schema.png"))
            browser.close()
            print(json.dumps(report))
            return 0
        report["drawn"] = _drawn(page, 1)
        time.sleep(1)
        report["caveats"] = page.inner_text("#caveats")
        report["marks"] = page.inner_text("#marks")
        report["not_drawn"] = page.inner_text("#not-drawn")
        report["queue_tab"] = page.inner_text("#tab-queue")
        report["side_labels"] = [page.inner_text("#side-right"), page.inner_text("#side-left")]
        report["banner"] = page.inner_text("#banner")
        page.screenshot(path=str(out / "view.png"))
        if a.decide:
            item = page.locator('.item[data-item^="platform:pair_identity:"]').first
            report["decision_item"] = item.get_attribute("data-item")
            item.locator("button").first.click()
            item.locator(".evidence form").wait_for(timeout=60000)
            ev = item.locator(".evidence")
            heads = ev.locator("h3").all_inner_texts()
            report["evidence_heads"] = heads
            report["evidence_text"] = ev.inner_text()
            # the evidence before the platform's outcome before the answers (brief 5.8)
            report["evidence_order"] = item.evaluate("""(node) => {
                const ev = node.querySelector('.evidence');
                const pos = (el) => [...ev.children].indexOf(el);
                const h = [...ev.querySelectorAll(':scope > h3')];
                return [pos(h[0]), pos(h[1]), pos(ev.querySelector(':scope > form'))];
            }""")
            item.locator("input[type=radio]").first.check()
            item.locator("button[type=submit]").click()
            page.locator("#notice.ok, #notice.stop").wait_for(timeout=60000)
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
