"""The review page (stage R, part 2; ADR-0022): the report of one findings document with a
decision control on every item the clinician decides on — the side of each joint, the items of
section 4 the module assessed or found not assessable, the candidate diagnoses and the routing.

The page shows the same document as the report, evidence first (risk R8), and adds to each
item: «Прийняти» / «Відхилити» (prompt §7.9), a comment (required for a rejection) and the
state of the decision. There is no control that accepts several items at once: every item is
decided on its own, from its evidence. The side comes first; a side found wrong rejects the
whole analysis (prompt section 5: «Помилка сторони = критичний дефект, блокує звіт»).

The page is one self-contained file: no network (its content security policy allows nothing
but its own style and script, named by hash), no storage. What the clinician does is kept as
events in memory and saved to a file (`tmj_review`, tmj_review.schema.json); `tmjmri
review-apply` applies that file to the findings it was built from (review.py). A comment that
looks like patient data (a date, a long number, a card number, a year of birth, an e-mail address)
is not recorded.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any, Mapping

from .document import LATERALITY, Document, Para, _Builder, findings_digest, review_builder, reviewable_items
from .glossary import Glossary, GlossaryGap, load_glossary
from .render import _e, render_html

REVIEW_FORMAT = "0.1.0"
REVIEW_PAGE_FILES = {"uk": "review.uk.html", "en": "review.en.html"}

# Comments are free text that reaches the findings and the audit log, which must hold no patient
# data. A name cannot be told from other words; these catch what can be: an e-mail address; a date
# in figures (spaces round its separators too) or with its month in words (Ukrainian, Russian,
# English); an identifier of six or more digits; three or more digits after a word for a card, a
# chart or a record; a year with a word for birth; a phone number (nine or more digits with
# separators). The text is read in its NFKC form and in lower case, so full-width digits are
# digits (audit of 2026-11-18, P3-07; independent review of 2026-11-18, C-23). A technical screen
# of ours, not a clinical value; the page reads the text the same way with the same patterns
# (ASCII classes and literal Cyrillic letters only, so Python and the browser read them alike).
_LETTER = "a-zа-яіїєґё"     # a-z, а-я, і ї є ґ ё
_MONTHS = ("січень|січня|лютий|лютого|березень|березня|квітень|квітня|травень|травня|червень|червня|липень|липня|"
           "серпень|серпня|вересень|вересня|жовтень|жовтня|листопад|листопада|грудень|грудня|"
           "январь|января|февраль|февраля|март|марта|апрель|апреля|май|мая|июнь|июня|июль|июля|август|августа|"
           "сентябрь|сентября|октябрь|октября|ноябрь|ноября|декабрь|декабря|"
           "january|february|march|april|may|june|july|august|september|october|november|december|"
           "jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec")
_MONTH = f"(?<![{_LETTER}])(?:{_MONTHS})(?![{_LETTER}])"
_YEAR = "(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])"
PHI_PATTERNS = (
    re.compile(r"[^ \t\n\r\f\v@]+@[^ \t\n\r\f\v@]+\.[^ \t\n\r\f\v@]+"),   # no \s: JS and Python differ
    re.compile(r"(?<![0-9])[0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{2,4}(?![0-9])"),
    re.compile(r"(?<![0-9])[0-9]{4}-[0-9]{2}-[0-9]{2}(?![0-9])"),
    re.compile(r"[0-9]{6,}"),
    re.compile(r"(?:[0-9][ ()-]{0,2}){8,}[0-9]"),
    # a date with spaces round one separator used twice, or with spaces only and a year
    re.compile(r"(?<![0-9])[0-9]{1,2}[ \t]*([./–-])[ \t]*[0-9]{1,2}[ \t]*\1[ \t]*[0-9]{2,4}(?![0-9])"),
    re.compile(r"(?<![0-9])(?:19|20)[0-9]{2}[ \t]*([./–-])[ \t]*[0-9]{1,2}[ \t]*\1[ \t]*[0-9]{1,2}(?![0-9])"),
    re.compile(r"(?<![0-9])[0-9]{1,2}[ \t]+[0-9]{1,2}[ \t]+" + _YEAR),
    # the month in words: a day before it, or a day or a year after it
    re.compile(r"(?<![0-9])[0-9]{1,2}(?:-?(?:го|st|nd|rd|th))?\.?(?:[ \t]+of)?[ \t]+" + _MONTH),
    re.compile(_MONTH + r"\.?,?[ \t]+[0-9]{1,4}(?![0-9])"),
    # a number after a word for a card, a chart or a record
    re.compile(rf"(?<![{_LETTER}])(?:(?:медкарт|картк|карт)[{_LETTER}]*|(?:card|chart|record|mrn|id)(?![{_LETTER}]))"
               r"[ \t]*(?:№|#|no\.?|nr\.?)?[ \t:.-]*[0-9]{3,}"),
    # a year with a word for birth, after it or before it
    re.compile(_YEAR + rf"[ \t]*(?:р\.?[ \t]*н(?![{_LETTER}])|г\.?[ \t]*р(?![{_LETTER}])|"
               r"року народження|рік народження|года рождения|год рождения)"),
    re.compile(rf"(?<![{_LETTER}])(?:народ(?:ж|ив|ил)[{_LETTER}]*|родил[{_LETTER}]*|рожд[{_LETTER}]*|born|birth|dob|д\.?[ \t]*н(?![{_LETTER}])|"
               rf"р\.?[ \t]*н(?![{_LETTER}]))[^0-9]{{0,12}}" + _YEAR),
)


def screened_text(text: str) -> str:
    """The text the screen reads: NFKC form (full-width digits are digits), lower case."""
    return unicodedata.normalize("NFKC", text).lower()


def looks_like_patient_data(text: str | None) -> bool:
    if not text:
        return False
    t = screened_text(text)
    return any(p.search(t) for p in PHI_PATTERNS)


_CSS = """
:root { --ok: #1e6b3a; --ok-bg: #e5f2e9; --bad: #8a1c1c; --bad-bg: #fbecec; --wait: #7a5200; --wait-bg: #fff1cc;
        --focus: #2c6bd6; }
[hidden] { display: none !important; }
.review .table-wrap table.keyed { min-width: 1000px; }
.review table.keyed td:last-child { min-width: 15em; }
.rv-bar { position: sticky; top: 0; z-index: 10; background: #fff; border-bottom: 1px solid var(--rule);
          box-shadow: 0 2px 8px rgba(29, 35, 43, 0.08); }
.rv-bar-in { max-width: 1100px; margin: 0 auto; padding: 8px 16px; display: flex; flex-wrap: wrap;
             gap: 8px 14px; align-items: center; }
.rv-progress { font-weight: 600; flex: 1 1 260px; }
.rv-name { display: flex; gap: 6px; align-items: center; }
.rv-name span { color: var(--muted); }
.rv-name input { font: inherit; padding: 4px 8px; border: 1px solid var(--rule); border-radius: 4px; width: 15em;
                 max-width: 100%; }
.rv-bar-row { flex: 1 1 100%; display: flex; flex-wrap: wrap; gap: 6px 12px; align-items: center; }
.rv-message { flex: 1 1 100%; margin: 0; font-size: 13px; overflow-wrap: anywhere; }
.rv-message:empty { display: none; }
.rv-message[data-kind="error"] { color: var(--bad); font-weight: 600; }
.rv-message[data-kind="ok"] { color: var(--ok); font-weight: 600; }
.rv-analysis-state { color: var(--bad); font-weight: 600; overflow-wrap: anywhere; }
.rv-panel { flex: 1 1 100%; display: flex; flex-wrap: wrap; gap: 6px; align-items: flex-end; }
.rv-panel label { flex: 1 1 320px; }
.rv-panel label span, .rv-comment span { display: block; font-size: 12px; color: var(--muted); }
.rv-intro { margin: 4px 0 10px; padding: 8px 10px; border-left: 4px solid var(--rule); background: var(--head); }
.review button { font: inherit; font-size: 13px; cursor: pointer; border-radius: 4px; padding: 4px 10px;
                 border: 1px solid var(--rule); background: #fff; color: var(--ink); }
.review button:focus-visible, .review textarea:focus-visible, .review input:focus-visible {
  outline: 3px solid var(--focus); outline-offset: 1px; }
.review .rv-save { background: var(--ink); border-color: var(--ink); color: #fff; font-weight: 600; }
.review .rv-accept { border-color: var(--ok); color: var(--ok); }
.review .rv-accept[aria-pressed="true"] { background: var(--ok); color: #fff; }
.review .rv-reject { border-color: var(--bad); color: var(--bad); }
.review .rv-reject[aria-pressed="true"] { background: var(--bad); color: #fff; }
.review .rv-link, .review .rv-clear { border: none; background: none; padding: 4px 2px; color: var(--muted);
                                      text-decoration: underline; }
.rv { margin-top: 6px; white-space: normal; }
dd .rv { padding-top: 6px; border-top: 1px dashed var(--rule); }
.rv-state { display: inline-block; font-size: 12px; font-weight: 600; padding: 1px 8px; border-radius: 10px;
            background: var(--wait-bg); color: var(--wait); margin-bottom: 4px; }
.rv[data-state="accepted"] .rv-state { background: var(--ok-bg); color: var(--ok); }
.rv[data-state="rejected"] .rv-state { background: var(--bad-bg); color: var(--bad); }
.rv-buttons { display: flex; flex-wrap: wrap; gap: 6px; }
.rv-comment { display: block; margin-top: 6px; }
.rv textarea, .rv-panel textarea { box-sizing: border-box; width: 100%; min-width: 10em; font: inherit; font-size: 13px;
                                   padding: 4px 6px; border: 1px solid var(--rule); border-radius: 4px;
                                   resize: vertical; }
.rv-error, .rv-warn { display: block; margin-top: 4px; font-size: 12px; color: var(--bad); }
.rv-warn { font-weight: 600; }
tr[data-item] > td:first-child { box-shadow: inset 4px 0 0 var(--wait); }
tr[data-state="accepted"] > td:first-child { box-shadow: inset 4px 0 0 var(--ok); }
tr[data-state="rejected"] > td:first-child { box-shadow: inset 4px 0 0 var(--bad); }
@media (max-width: 760px) {
  .rv-bar { position: static; }
  .review .table-wrap table.keyed { min-width: 0; }
  .review table.keyed td:last-child { min-width: 0; }
  .review table.keyed, .review table.keyed tbody, .review table.keyed tr, .review table.keyed td {
    display: block; width: auto; }
  .review table.keyed thead { display: none; }
  .review table.keyed tr { border: 1px solid var(--rule); margin: 0 0 10px; }
  .review table.keyed td { border: none; border-top: 1px solid var(--rule); }
  .review table.keyed td:first-child { border-top: none; font-weight: 600; }
  .review table.keyed td::before { content: attr(data-col); display: block; font-size: 12px; font-weight: 400;
                                   color: var(--muted); }
  .rv-name input { width: 11em; }
}
@media print { .rv-bar, .rv-buttons, .rv-comment, .rv-error, .rv-intro { display: none; } }
"""

# The page's one script. It reads the embedded data, never writes markup (textContent and
# attributes only), and records an event only for a valid state: a rejection with its comment,
# a comment that does not look like patient data.
_JS = r"""
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("rv-data").textContent);
  var W = D.words;
  var PHI = D.phi_patterns.map(function (p) { return new RegExp(p); });
  var events = [];
  var dirty = false;
  var shown = {};   // the decision on screen per item
  var sent = {};    // the decision and comment last recorded per item
  Object.keys(D.decisions).forEach(function (k) {
    shown[k] = D.decisions[k].decision;
    sent[k] = D.decisions[k].decision + "\u0000" + (D.decisions[k].comment || "");
  });
  var reviewer = D.reviewer;
  var analysis = {rejected: D.analysis.rejected, comment: D.analysis.comment};
  var controls = Array.prototype.slice.call(document.querySelectorAll(".rv"));
  var msg = document.getElementById("rv-message");
  var prog = document.getElementById("rv-progress");

  function fmt(s, kw) {
    return s.replace(/\{([a-z_]+)\}/g, function (m, k) {
      return Object.prototype.hasOwnProperty.call(kw, k) ? String(kw[k]) : m;
    });
  }
  function clean(s) { s = (s || "").trim(); return s === "" ? null : s; }
  function phi(s) {
    if (!s) { return false; }
    var t = s.normalize("NFKC").toLowerCase();   // as screened_text() reads it
    return PHI.some(function (re) { return re.test(t); });
  }
  function say(text, kind) { msg.textContent = text; msg.setAttribute("data-kind", kind); }
  function record(ev) {
    ev.seq = events.length + 1;
    ev.at = new Date().toISOString();
    events.push(ev);
    if (ev.type !== "opened" && ev.type !== "saved") { dirty = true; }
  }
  function key(el) { return el.getAttribute("data-joint") + ":" + el.getAttribute("data-item"); }
  function area(el) { return el.querySelector("textarea"); }
  function problem(el) {
    var dec = shown[key(el)], c = clean(area(el).value);
    if (dec === "rejected" && !c) { return W.need_comment; }
    if (dec && phi(c)) { return W.phi_suspect; }
    return null;
  }
  function commit(el) {
    var k = key(el), dec = shown[k], c = clean(area(el).value);
    if (!dec || problem(el)) { return; }
    var sig = dec + "\u0000" + (c || "");
    if (sent[k] === sig) { return; }
    sent[k] = sig;
    record({type: "item", joint: el.getAttribute("data-joint"), item: el.getAttribute("data-item"),
            decision: dec, comment: c});
  }
  function paint(el) {
    var dec = shown[key(el)] || "pending";
    var side = el.getAttribute("data-kind") === "side";
    el.setAttribute("data-state", dec);
    var row = el.closest("tr");
    if (row) { row.setAttribute("data-state", dec); }
    el.querySelector(".rv-state").textContent = side && dec !== "pending" ? W["side_" + dec] : W["state_" + dec];
    el.querySelector(".rv-accept").setAttribute("aria-pressed", String(dec === "accepted"));
    el.querySelector(".rv-reject").setAttribute("aria-pressed", String(dec === "rejected"));
    el.querySelector(".rv-clear").hidden = dec === "pending";
    el.querySelector(".rv-comment").hidden = dec === "pending";
    var warn = el.querySelector(".rv-warn");
    if (warn) { warn.hidden = !(side && dec === "rejected"); }
    var p = problem(el), err = el.querySelector(".rv-error");
    err.hidden = !p;
    err.textContent = p || "";
  }
  function outcome() {
    var wrongSide = controls.some(function (el) {
      return el.getAttribute("data-kind") === "side" && shown[key(el)] === "rejected";
    });
    if (analysis.rejected || wrongSide) { return "rejected"; }
    var all = controls.length > 0 && controls.every(function (el) { return !!shown[key(el)]; });
    if (!all || !reviewer || !D.joints) { return "pending"; }
    var rejected = controls.some(function (el) { return shown[key(el)] === "rejected"; });
    return rejected || D.edits ? "edited" : "accepted";
  }
  function progress() {
    var done = controls.filter(function (el) { return !!shown[key(el)]; }).length;
    prog.textContent = fmt(W.progress, {done: done, total: controls.length}) + " · "
      + fmt(W.outcome, {status: W["status_" + outcome()]}) + (dirty ? " · " + W.unsaved : "");
  }
  function decide(el, dec) {
    var k = key(el);
    if (dec === "cleared") {
      delete shown[k];
      area(el).value = "";
      if (sent[k] !== undefined) {
        delete sent[k];
        record({type: "item", joint: el.getAttribute("data-joint"), item: el.getAttribute("data-item"),
                decision: "cleared", comment: null});
      }
    } else {
      shown[k] = dec;
      commit(el);
    }
    paint(el);
    progress();
    if (dec === "rejected" && problem(el)) { area(el).focus(); }
  }

  controls.forEach(function (el) {
    var d = D.decisions[key(el)];
    area(el).value = d && d.comment ? d.comment : "";
    el.querySelector(".rv-accept").addEventListener("click", function () { decide(el, "accepted"); });
    el.querySelector(".rv-reject").addEventListener("click", function () { decide(el, "rejected"); });
    el.querySelector(".rv-clear").addEventListener("click", function () { decide(el, "cleared"); });
    area(el).addEventListener("input", function () { paint(el); });
    area(el).addEventListener("change", function () { commit(el); paint(el); progress(); });
    paint(el);
  });

  var name = document.getElementById("rv-reviewer");
  name.value = reviewer;
  name.addEventListener("change", function () {
    var n = name.value.trim();
    if (n === reviewer) { return; }
    reviewer = n;
    record({type: "reviewer", name: n});
    progress();
  });

  var aOpen = document.getElementById("rv-analysis-open"), aPanel = document.getElementById("rv-analysis-panel"),
      aText = document.getElementById("rv-analysis-comment"), aState = document.getElementById("rv-analysis-state"),
      aReopen = document.getElementById("rv-analysis-reopen");
  function paintAnalysis() {
    aOpen.hidden = analysis.rejected;
    aReopen.hidden = !analysis.rejected;
    aState.hidden = !analysis.rejected;
    aState.textContent = analysis.rejected ? fmt(W.analysis_rejected, {comment: analysis.comment}) : "";
    if (analysis.rejected) { aPanel.hidden = true; }
  }
  aOpen.addEventListener("click", function () { aPanel.hidden = false; aText.focus(); });
  document.getElementById("rv-analysis-confirm").addEventListener("click", function () {
    var c = clean(aText.value);
    if (!c || phi(c)) { say(c ? W.phi_suspect : W.need_comment, "error"); aText.focus(); return; }
    analysis = {rejected: true, comment: c};
    record({type: "analysis", decision: "rejected", comment: c});
    say("", "");
    paintAnalysis();
    progress();
  });
  aReopen.addEventListener("click", function () {
    analysis = {rejected: false, comment: null};
    aText.value = "";
    record({type: "analysis", decision: "reopened", comment: null});
    paintAnalysis();
    progress();
  });

  document.getElementById("rv-save").addEventListener("click", function () {
    controls.forEach(commit);
    var bad = controls.filter(function (el) { return !!problem(el); });
    if (bad.length) {
      controls.forEach(paint);
      say(fmt(W.problems, {list: bad.map(function (el) {
        return el.getAttribute("data-label") + ": " + problem(el);
      }).join("; ")}), "error");
      area(bad[0]).focus();
      return;
    }
    record({type: "saved"});
    var doc = {kind: "tmj_review", format: D.format, findings_sha256: D.findings_sha256, pseudo_id: D.pseudo_id,
               events: events};
    var stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.[0-9]+Z$/, "Z");
    var file = "tmj-review-" + D.findings_sha256.slice(0, 8) + "-" + stamp + ".json";
    var url = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2) + "\n"], {type: "application/json"}));
    var a = document.createElement("a");
    a.href = url;
    a.download = file;
    a.hidden = true;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
    dirty = false;
    progress();
    say(fmt(W.saved, {file: file}), "ok");
  });

  window.addEventListener("beforeunload", function (e) {
    if (dirty) { e.preventDefault(); e.returnValue = ""; }
  });
  record({type: "opened"});
  paintAnalysis();
  progress();
}());
"""


def _json_for_html(data: Any) -> str:
    """JSON inside a <script type="application/json"> element: nothing in it can close the
    element or start markup."""
    return (json.dumps(data, ensure_ascii=False, sort_keys=True)
            .replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


class _Controls:
    """The decision control of each keyed item (render.Controls). Every word is looked up here,
    before the document is built, so the build's glossary checks cover them."""

    def __init__(self, b: _Builder, findings: dict[str, Any]):
        T = b.T
        self.words = {k: T.t(f"viewer.{k}") for k in ("accept", "reject", "clear", "comment", "side_accept",
                                                       "side_reject", "side_warning")}
        self.labels: dict[tuple[str, str], str] = {}
        self.states: dict[tuple[str, str], str] = {}
        for j in findings["joints"]:
            side = j["side"]
            for item in reviewable_items(j):
                self.labels[(side, item)] = f"{T.t(f'ui.joint_{side}')} — {b.item_label(item)}"
                d = b.dec.get((side, item))
                self.states[(side, item)] = (b.val("review.status", "pending") if d is None
                                             else T.t(f"viewer.side_{d['decision']}") if item == LATERALITY
                                             else b.val("review.items.decision", d["decision"]))

    def _control(self, joint: str | None, key: str) -> str:
        if (joint, key) not in self.labels:
            raise ValueError(f"a control for an item the clinician does not decide on: {joint} {key}")
        w, side = self.words, key == LATERALITY
        label = self.labels[(joint, key)]
        accept, reject = (w["side_accept"], w["side_reject"]) if side else (w["accept"], w["reject"])
        warn = f"<span class=\"rv-warn\" hidden>{_e(w['side_warning'])}</span>" if side else ""
        return (f"<div class=\"rv\" data-kind=\"{'side' if side else 'item'}\" data-joint=\"{_e(joint)}\" "
                f"data-item=\"{_e(key)}\" data-label=\"{_e(label)}\" data-state=\"pending\">"
                f"<span class=\"rv-state\">{_e(self.states[(joint, key)])}</span>"
                f"<span class=\"rv-buttons\">"
                f"<button type=\"button\" class=\"rv-accept\" aria-pressed=\"false\">{_e(accept)}</button>"
                f"<button type=\"button\" class=\"rv-reject\" aria-pressed=\"false\">{_e(reject)}</button>"
                f"<button type=\"button\" class=\"rv-clear\" hidden>{_e(w['clear'])}</button></span>"
                f"<label class=\"rv-comment\" hidden><span>{_e(w['comment'])}</span>"
                f"<textarea rows=\"2\" maxlength=\"4000\" spellcheck=\"true\"></textarea></label>"
                f"<span class=\"rv-error\" role=\"alert\" hidden></span>{warn}</div>")

    def field(self, joint: str | None, key: str) -> str:
        return self._control(joint, key)

    def cell(self, joint: str | None, key: str, text: str) -> str:
        return self._control(joint, key)


def _bar(b: _Builder) -> str:
    T = b.T
    return "".join([
        "<div class=\"rv-bar\"><div class=\"rv-bar-in\">",
        "<span id=\"rv-progress\" class=\"rv-progress\" aria-live=\"polite\"></span>",
        f"<label class=\"rv-name\"><span>{_e(T.t('field.review.reviewer'))}</span>",
        "<input id=\"rv-reviewer\" type=\"text\" maxlength=\"200\" autocomplete=\"off\" spellcheck=\"false\"></label>",
        f"<button type=\"button\" id=\"rv-save\" class=\"rv-save\">{_e(T.t('viewer.save'))}</button>",
        "<div class=\"rv-bar-row\">",
        f"<button type=\"button\" id=\"rv-analysis-open\" class=\"rv-link\">{_e(T.t('viewer.reject_analysis'))}</button>",
        "<span id=\"rv-analysis-state\" class=\"rv-analysis-state\" hidden></span>",
        f"<button type=\"button\" id=\"rv-analysis-reopen\" class=\"rv-link\" hidden>"
        f"{_e(T.t('viewer.reopen_analysis'))}</button></div>",
        "<div id=\"rv-analysis-panel\" class=\"rv-panel\" hidden>",
        f"<label><span>{_e(T.t('viewer.analysis_reason'))}</span>",
        "<textarea id=\"rv-analysis-comment\" rows=\"2\" maxlength=\"4000\"></textarea></label>",
        f"<button type=\"button\" id=\"rv-analysis-confirm\" class=\"rv-reject\">"
        f"{_e(T.t('viewer.confirm_reject_analysis'))}</button></div>",
        "<p id=\"rv-message\" class=\"rv-message\" role=\"status\"></p>",
        "</div></div>",
    ])


def review_page_data(findings: dict[str, Any], b: _Builder) -> dict[str, Any]:
    """What the page's script needs: the findings it belongs to, the decisions so far, the
    patterns of the patient-data screen and its words (all from the glossary)."""
    T, review = b.T, findings["review"]
    statuses = ("pending", "accepted", "edited", "rejected")
    words = {f"status_{s}": b.val("review.status", s) for s in statuses}
    words |= {"state_pending": b.val("review.status", "pending"),
              "state_accepted": b.val("review.items.decision", "accepted"),
              "state_rejected": b.val("review.items.decision", "rejected"),
              "side_accepted": T.t("viewer.side_accepted"), "side_rejected": T.t("viewer.side_rejected")}
    words |= {k: T.t(f"viewer.{k}") for k in ("need_comment", "phi_suspect", "analysis_rejected", "saved", "unsaved",
                                               "progress", "outcome", "problems")}
    rejected = review["status"] == "rejected" and bool((review.get("comment") or "").strip())
    return {
        "format": REVIEW_FORMAT,
        "findings_sha256": findings_digest(findings),
        "pseudo_id": findings["study"]["pseudo_id"],
        "joints": len(findings["joints"]),
        "edits": bool(review["edits"]),
        "decisions": {f"{d['joint']}:{d['item']}": {"decision": d["decision"], "comment": d["comment"]}
                      for d in review["items"]},
        "reviewer": review["reviewer"] or "",
        "analysis": {"rejected": rejected, "comment": review.get("comment") if rejected else None},
        "phi_patterns": [p.pattern for p in PHI_PATTERNS],
        "words": words,
    }


def build_review_page(findings: dict[str, Any], lang: str = "uk", glossary: Glossary | None = None,
                      images: Mapping[str, bytes] | None = None) -> str:
    """The review page of these findings in one language, with their key images when given.
    Raises GlossaryGap when the glossary does not name a word of the page; findings the
    clinician rejected get a page too (he may withdraw the rejection there)."""
    return review_page(findings, lang, glossary, images)[0]


def review_page(findings: dict[str, Any], lang: str = "uk", glossary: Glossary | None = None,
                images: Mapping[str, bytes] | None = None) -> tuple[str, Document]:
    """The page and the document it shows (with the proposed terms the page uses)."""
    glossary = glossary or load_glossary()
    b = review_builder(findings, lang, glossary, images)
    controls = _Controls(b, findings)
    top = _bar(b)
    data = review_page_data(findings, b)
    intro = Para(f"{b.T.t('viewer.intro')} {b.T.t('viewer.no_patient_data')}", "rv-intro")
    doc = b.build()
    at = sum(1 for it in doc.items if isinstance(it, Para) and it.kind.startswith("banner"))
    doc.items.insert(at, intro)
    expected = sum(len(reviewable_items(j)) for j in findings["joints"])
    page = render_html(doc, controls, css=_CSS, top=top,
                       data=f"<script type=\"application/json\" id=\"rv-data\">{_json_for_html(data)}</script>",
                       script=_JS)
    if page.count("<div class=\"rv\" ") != expected:      # every reviewable item has its control
        raise RuntimeError("the review page lacks a control for an item")
    if b.T.missing:                                       # nothing is looked up after the build
        raise GlossaryGap(b.T.missing)
    return page, doc


__all__ = ["PHI_PATTERNS", "REVIEW_FORMAT", "REVIEW_PAGE_FILES", "build_review_page", "looks_like_patient_data",
           "review_page", "review_page_data"]
