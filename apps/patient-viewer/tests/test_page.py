"""The viewer's page without a browser (decisions Д-53, Д-60; brief 5.7; PLT-VIEW-03): no network but its own server,
no inline script or style, no way for a case's text to become markup, three.js as pinned, and every word from the
platform's glossary."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from dentalcase import capabilities, confirmations, review, scene, vocab

APP = Path(__file__).resolve().parents[1]
WEB = APP / "web"
OWN = ("index.html", "style.css", "viewer.js")
NAMESPACES = {"http://www.w3.org/2000/svg", "http://www.w3.org/1999/xhtml"}     # names, never requests
JS = (WEB / "viewer.js").read_text(encoding="utf-8")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_the_page_is_these_files_and_nothing_else():
    files = sorted(p.relative_to(WEB).as_posix() for p in WEB.rglob("*") if p.is_file())
    assert files == ["index.html", "style.css", "vendor/THREE-LICENSE.txt", "vendor/bundle.json",
                     "vendor/three-subset.min.js", "viewer.js"]


def test_no_address_outside_the_server_and_no_font():
    for name in OWN + ("vendor/three-subset.min.js",):
        text = (WEB / name).read_text(encoding="utf-8")
        assert set(re.findall(r"https?://[^\s\"'`)<>]+", text)) <= NAMESPACES, name
        assert "@font-face" not in text and "fonts.googleapis" not in text, name
    css = (WEB / "style.css").read_text(encoding="utf-8")
    assert "url(" not in css and "@import" not in css


def test_the_page_holds_no_inline_script_or_style_and_loads_its_own_files_only():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", html, re.S)
    assert scripts == [(' type="module" src="viewer.js"', "")]
    assert not re.search(r"\sstyle\s*=|\son[a-z]+\s*=|<style\b", html, re.I)
    assert re.findall(r'(?:href|src)="([^"]+)"', html) == ["data:,", "style.css", "viewer.js"]
    assert re.search(r"<iframe[^>]*\bsandbox\b", html)                   # a module's report runs no script
    imports = re.findall(r'^import\b.*?from\s+"([^"]+)"', JS, re.M | re.S)
    assert imports == ["./vendor/three-subset.min.js"]


def test_no_text_of_the_case_becomes_markup_and_nothing_is_stored_in_the_browser():
    for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                      "localStorage", "sessionStorage", "document.cookie", "XMLHttpRequest", "WebSocket"):
        assert forbidden not in JS, forbidden
    # every request goes to the server's own API, by a path written here
    assert re.findall(r"\bfetch\(([^,)]+)", JS) == ["path"]
    for call in re.findall(r"\b(?:api|post)\(\s*([`\"][^`\"]*)", JS):
        assert call[1:].startswith("/api/"), call


def test_three_js_is_the_pinned_bundle_under_the_repositorys_size_limit():
    rec = json.loads((WEB / "vendor" / "bundle.json").read_text(encoding="utf-8"))
    bundle = WEB / "vendor" / rec["bundle"]
    assert _sha(bundle) == rec["bundle_sha256"] and bundle.stat().st_size == rec["bundle_bytes"]
    assert rec["bundle_bytes"] < 1024 * 1024                              # the repository's large-file hook
    assert rec["entry_sha256"] == _sha(APP / "vendor" / "entry.js")
    assert rec["lock_sha256"] == _sha(APP / "vendor" / "package-lock.json")
    lock = json.loads((APP / "vendor" / "package-lock.json").read_text(encoding="utf-8"))
    for name, version in (("three", "0.187.0"), ("esbuild", "0.28.2")):
        entry = lock["packages"][f"node_modules/{name}"]
        assert entry["version"] == version == rec["packages"][name]["version"]
        assert entry["integrity"] == rec["packages"][name]["integrity"] and entry["license"] == "MIT"
    pkg = json.loads((APP / "vendor" / "package.json").read_text(encoding="utf-8"))
    assert pkg["devDependencies"] == {"esbuild": "0.28.2", "three": "0.187.0"}       # exact pins, no ranges
    licence = (WEB / "vendor" / "THREE-LICENSE.txt").read_text(encoding="utf-8")
    assert licence.startswith("The MIT License") and _sha(WEB / "vendor" / "THREE-LICENSE.txt") == \
        rec["licence"]["sha256"]
    assert bundle.read_text(encoding="utf-8").startswith("/**\n * @license\n * Copyright 2010-")


def _terms() -> set:
    return {t["id"] for t in capabilities.glossary()["terms"]}


def test_every_word_of_the_page_is_in_the_glossary():
    terms = _terms()
    literal = set(re.findall(r'\bt\("([a-z0-9_]+)"\)', JS)) | set(re.findall(r'\["(?:h|tab|report)-[a-z-]+", "([a-z0-9_]+)"\]', JS))
    assert literal and sorted(x for x in literal if x not in terms) == []
    families = {
        "layer_": scene.LAYERS,
        "structure_": ("maxilla", "mandible", "sinus_left", "sinus_right", "pharynx", "crown", "bridge", "implant"),
        "queue_": confirmations.WHAT + confirmations.INSTALLATION_WHAT,
        "tool_": tuple(sorted({text for kind, text in confirmations.MODULE_TOOLS.values() if kind == "none"}
                              | {"user_decision"})),
        "viewer_tool_": tuple(sorted({kind for kind, _ in confirmations.MODULE_TOOLS.values()} | {"platform", "none"})),
        "viewer_axis_": ("lr", "ap", "si"),
        "answer_": vocab.DECISION_ANSWERS, "decision_": vocab.DECISION_KINDS,
        "decision_state_": vocab.DECISION_STATES,
        "mark_": ("canal_on_slices_only", "tmj") + vocab.REGISTRATION_MARKS,
        "scene_": ("not_the_layer_of_the_day", "no_dated_study_on_or_before_the_day", "studies_on_the_same_day",
                   "no_cbct_layer", "no_analysis_to_draw", "no_surface_written"),
        "view_": vocab.VIEW_ROLES, "view_problem_": vocab.VIEW_PROBLEMS, "quality_": vocab.QUALITY_CHECKS,
    }
    missing = [p + v for p, values in families.items() for v in values if p + v not in terms]
    assert missing == []


def test_every_refusal_the_page_may_show_has_its_words():
    src = Path(review.__file__).parent
    serve_src, review_src = ((src / f).read_text(encoding="utf-8") for f in ("serve.py", "review.py"))
    codes = set(re.findall(r'Refusal\(\d+, "([a-z_]+)"\)', serve_src))
    codes |= set(re.findall(r'\{"error": "([a-z_]+)"\}', serve_src)) - {"method_not_allowed"}   # the page sends none
    codes |= set(re.findall(r'DecisionRefused\("([a-z_]+)"', review_src))
    codes |= set(re.findall(r'return "(note_[a-z_]+)"', review_src))           # a note refused, by its code
    assert {"note_not_text", "journal_not_intact", "request_timeout", "token", "server_error"} <= codes
    assert len(codes) > 20
    assert sorted(c for c in codes if f"error_{c}" not in _terms()) == []


def test_the_answers_the_page_offers_are_the_review_layers():
    answers = dict(re.findall(r"^\s+(pair_identity|pair_cause|pair_side|result_use): \[([^\]]*)\]", JS, re.M))
    offered = {k: re.findall(r'"([a-z_]+)"', v) for k, v in answers.items()}
    assert offered["pair_identity"] == [a for a in review.KINDS["pair_identity"] if a != "revoked"]
    assert offered["pair_cause"] == list(review.CAUSES)
    assert offered["pair_side"] == [a for a in review.KINDS["pair_side"] if a != "revoked"]
    assert offered["result_use"] == ["not_used"]
    assert re.search(r'CONFIRMING = \["same_patient", "side_agrees"\]', JS) and review.CONFIRMING == (
        "same_patient", "side_agrees")
    stops = re.search(r"^const STOPS = \[([^\]]*)\]", JS, re.M)
    assert stops and tuple(re.findall(r'"([a-z_]+)"', stops.group(1))) == review.STOPS
