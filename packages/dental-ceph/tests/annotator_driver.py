"""Drives the annotator page (dentalceph annotator) in Chromium for tests/test_annotator.py.

It runs under a Python that has Playwright (the package's own environment need not have it):

    python annotator_driver.py job.json

The job file holds the page, a list of steps and the report path.  The steps are generic UI actions — open files,
select a point, click on the image at image-pixel coordinates, drag, type, press keys, save (the page's download
fallback, ?save=download) — and evaluations whose results go to the report.  The test prepares the files and checks
what was saved with the module itself (schema, measure).  The report also lists every console error, every page
error, every request other than the page itself and every message the page showed."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def run(job: dict) -> dict:
    rep = {"console_errors": [], "page_errors": [], "requests": [], "messages": [], "evals": {}, "saved": {}}
    page_url = Path(job["html"]).resolve().as_uri() + "?save=download"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        # a fixed zone with an odd offset (+05:45): whatever the machine's zone, a time read as local would show
        ctx = browser.new_context(viewport={"width": job.get("width", 1500), "height": job.get("height", 950)},
                                  accept_downloads=True, timezone_id=job.get("timezone", "Asia/Kathmandu"))
        page = ctx.new_page()
        page.on("console", lambda m: rep["console_errors"].append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: rep["page_errors"].append(str(e)))
        page.on("request", lambda r: rep["requests"].append(r.url) if r.url.split("?")[0] != page_url.split("?")[0]
                and not r.url.startswith(("blob:", "data:")) else None)
        page.goto(page_url)
        api = "window.dentalcephAnnotator"

        def client(px):
            return page.evaluate(f"([x, y]) => {api}.imageToClient(x, y)", px)

        def message():
            return page.evaluate("() => { const m = document.getElementById('msg');"
                                 " return m.style.display === 'block' ? m.textContent : null; }")

        def note_message():
            m = message()
            if m and (not rep["messages"] or rep["messages"][-1] != m):
                rep["messages"].append(m)

        def select(code):
            page.click(f'#lmList .lm[data-code="{code}"]')

        def click_px(px, modifiers=()):
            x, y = client(px)
            for k in modifiers:
                page.keyboard.down(k)
            page.mouse.click(x, y)
            for k in reversed(modifiers):
                page.keyboard.up(k)
            note_message()

        def tab(name):
            page.click(f'#tabs button[data-tab="{name}"]')

        def zoom(px, z):
            page.evaluate(f"([x, y, z]) => {api}.zoomTo(x, y, z)", [px[0], px[1], z])

        for st in job["steps"]:
            op = st["op"]
            if "zoom" in st:              # centre the view on this point at this zoom first (as the doctor would)
                where = st.get("px") or (st.get("pair_px") or [None])[0] or st.get("pts", [None])[0]
                zoom(where, st["zoom"])
            if op == "open":
                page.set_input_files("#fileIn", st["files"])
                page.wait_for_function(f"() => {api}.state().doc !== null || "
                                       "document.getElementById('msg').style.display === 'block'")
                page.wait_for_timeout(100)
            elif op == "open_result":
                page.set_input_files("#resultIn", st["file"])
                page.wait_for_timeout(200)
            elif op == "fit":
                page.evaluate(f"() => {api}.fit()")
            elif op == "zoom_at":
                zoom(st["at"], st["z"])
            elif op in ("place", "single", "coincident"):
                select(st["code"])
                if op != "place":
                    page.click(f'#pane-point [data-mode="{op}"]')
                click_px(st["px"])
            elif op == "pair":
                select(st["code"])
                page.click('#pane-point [data-mode="pair"]')
                page.click('#pane-point [data-contour="0"]')
                click_px(st["pair_px"][0])
                if st.get("only_first"):
                    continue
                select(st["code"])           # the list may have moved on: the second contour of the same point
                click_px(st["pair_px"][1])
            elif op == "select":
                select(st["code"])
            elif op == "mode":
                select(st["code"])
                page.click(f'#pane-point [data-mode="{st["mode"]}"]')
            elif op == "focus":              # as a mouse pick leaves it: the list has the focus
                page.focus(st["selector"])
            elif op == "select_option":
                page.select_option(st["selector"], st["value"])
            elif op == "check":
                page.check(st["selector"]) if st.get("value", True) else page.uncheck(st["selector"])
            elif op == "click":
                page.click(st["selector"])
                note_message()
            elif op == "click_px":
                click_px(st["px"], st.get("modifiers") or ())
            elif op == "tab":
                tab(st["name"])
            elif op == "fill":
                page.fill(st["selector"], str(st["value"]))
                page.dispatch_event(st["selector"], "change")
            elif op == "type":
                page.click(st["selector"])
                page.keyboard.type(st["text"])
            elif op == "key":
                page.keyboard.press(st["key"])
                note_message()
            elif op == "ear":
                tab("ear")
                page.click(f'[data-ear="{st["mark"]}"]')
                if "shape" in st:
                    page.select_option(f'[data-shape="{st["mark"]}"]', st["shape"])
                for p in st["pts"]:
                    click_px(p)
            elif op == "ruler":
                tab("ruler")
                if "step" in st:
                    page.fill("#rulerStep", str(st["step"]))
                for t in st["ticks"]:
                    click_px(t["px"])
                for j, t in enumerate(st["ticks"]):
                    if "mm" in t:
                        sel = f'[data-tick="{st.get("first", 0) + j}"]'
                        page.fill(sel, str(t["mm"]))
                        page.dispatch_event(sel, "change")
            elif op == "drag":
                a, b = client(st["from"]), client(st["to"])
                page.mouse.move(*a)
                page.mouse.down()
                n = st.get("steps", 8)
                for k in range(1, n + 1):
                    page.mouse.move(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
                page.mouse.up()
                note_message()
            elif op == "down":
                page.mouse.move(*client(st["px"]))
                page.mouse.down()
            elif op == "move":
                a = client(st["px"])
                page.mouse.move(a[0], a[1], steps=st.get("steps", 6))
            elif op == "up":
                page.mouse.up()
                note_message()
            elif op == "save":
                with page.expect_download() as dl:
                    page.click(st["selector"])
                d = dl.value
                out = Path(job["out_dir"]) / d.suggested_filename
                d.save_as(str(out))
                rep["saved"][st["name"]] = str(out)
                note_message()
            elif op == "save_key":           # saved by the shortcut, with the focus wherever it is
                with page.expect_download() as dl:
                    page.keyboard.press(st["key"])
                d = dl.value
                out = Path(job["out_dir"]) / (st.get("as") or d.suggested_filename)
                d.save_as(str(out))
                rep["saved"][st["name"]] = str(out)
                note_message()
            elif op == "type_into":          # replace a field's text by typing, and leave the focus in it
                page.click(st["selector"])
                page.keyboard.press("Control+a")
                page.keyboard.type(str(st["text"]))
            elif op == "save_refused":
                page.click(st["selector"])
                page.wait_for_timeout(100)
                rep["evals"][st["name"]] = message()
            elif op == "eval":
                rep["evals"][st["name"]] = page.evaluate(st["js"])
            elif op == "screenshot":
                page.screenshot(path=st["path"])
            elif op == "message":
                rep["evals"][st["name"]] = message()
            elif op == "wait":
                page.wait_for_timeout(st.get("ms", 100))
            else:
                raise ValueError(f"unknown step {op}")
        browser.close()
    return rep


def main() -> int:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    rep = run(job)
    Path(job["report"]).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
