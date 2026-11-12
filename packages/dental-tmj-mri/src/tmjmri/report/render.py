"""Text and HTML renderings of the report document (document.py).

The HTML page is self-contained: inline styles, no scripts, no fonts or images fetched from
anywhere, every string escaped; its content security policy lets the browser run no script and
fetch nothing, so even a string that escaped the escaping could not act. A draft carries its
banner at the top and a watermark that prints on every page. The review page (review_page.py)
is the same rendering with its controls added to the keyed items and its one script, which the
policy names by hash.
"""

from __future__ import annotations

import base64
import hashlib
import html
import textwrap
from typing import Protocol

from .document import Document, Field, Figure, Item, Para, Section, Table

_RULE = {1: "=", 2: "-", 3: "~"}


def _text_items(items: list[Item], level: int, out: list[str]) -> None:
    for it in items:
        if isinstance(it, Section):
            out.append("")
            out.append(it.title)
            out.append(_RULE.get(level, "~") * len(it.title))
            _text_items(it.items, level + 1, out)
        elif isinstance(it, Para):
            text = it.text.upper() if it.kind in ("banner_draft", "banner_synthetic") else it.text
            prefix = "!! " if it.kind.startswith("banner") else ""
            out.append(prefix + text)
        elif isinstance(it, Field):
            lines = it.value.split("\n")
            out.append(f"{it.label}: {lines[0]}")
            out.extend(textwrap.indent(line, "    ") for line in lines[1:])
        elif isinstance(it, Table):
            if it.caption:
                out.append("")
                out.append(it.caption + ":")
            for row in it.rows:
                out.append("  * " + row[0].replace("\n", "; "))
                for head, cell in zip(it.header[1:], row[1:]):
                    out.append(f"      {head}: {cell.replace(chr(10), '; ')}")


def render_text(doc: Document) -> str:
    out: list[str] = [doc.title, "=" * len(doc.title)]
    _text_items(doc.items, 2, out)
    out.append("")
    out.extend(doc.footer)
    return "\n".join(out).strip() + "\n"


_CSS = """
:root { --ink: #1d232b; --muted: #5a6573; --rule: #c9d0d8; --head: #eef1f4;
        --draft: #8a1c1c; --draft-bg: #fbecec; --synth: #6b4a00; --synth-bg: #fff5d6;
        --gloss: #2c4a6b; --gloss-bg: #e9f0f7; }
* { box-sizing: border-box; }
body { margin: 0; background: #fff; color: var(--ink);
       font: 14px/1.45 "Segoe UI", "Helvetica Neue", Arial, sans-serif; }
main { max-width: 1100px; margin: 0 auto; padding: 24px 16px 48px; }
h1 { font-size: 22px; margin: 0 0 16px; overflow-wrap: anywhere; }
h2 { font-size: 18px; margin: 28px 0 10px; padding-bottom: 4px; border-bottom: 2px solid var(--rule); }
h3 { font-size: 15px; margin: 20px 0 8px; }
.banner { padding: 10px 12px; margin: 0 0 10px; border-left: 6px solid; font-weight: 600; }
.banner_draft { color: var(--draft); background: var(--draft-bg); border-color: var(--draft); }
.banner_synthetic { color: var(--synth); background: var(--synth-bg); border-color: var(--synth); }
.banner_glossary { color: var(--gloss); background: var(--gloss-bg); border-color: var(--gloss); font-weight: 500; }
.notice { margin: 4px 0; padding: 6px 10px; background: var(--head); overflow-wrap: anywhere; }
dl { display: grid; grid-template-columns: minmax(180px, 30%) 1fr; gap: 4px 14px; margin: 8px 0; }
dt { color: var(--muted); }
dd { margin: 0; white-space: pre-line; overflow-wrap: anywhere; min-width: 0; }
.table-wrap { overflow-x: auto; margin: 8px 0 14px; }
.table-wrap table { min-width: 640px; }
table { border-collapse: collapse; width: 100%; font-size: 13px; }
caption { text-align: left; font-weight: 600; padding: 4px 0; }
th, td { border: 1px solid var(--rule); padding: 5px 7px; vertical-align: top; text-align: left; white-space: pre-line;
         overflow-wrap: anywhere; }
th { background: var(--head); font-weight: 600; }
footer { margin-top: 32px; color: var(--muted); font-size: 12px; word-break: break-all; }
.watermark { display: none; }
figure.key { margin: 8px 0 4px; max-width: 320px; }
figure.key img { display: block; width: 100%; height: auto; border: 1px solid var(--rule); background: #000; }
figure.key figcaption { font-size: 12px; color: var(--muted); margin-top: 3px; white-space: normal; }
.lg { display: inline-block; min-width: 1.3em; text-align: center; background: #1d232b; border-radius: 3px;
      margin-right: 3px; font-weight: 700; }
.lg-condyle_centre, .lg-condyle_apex, .lg-reference_12-condyle_centre_vertical, .lg-condyle { color: #ffd600; }
.lg-fossa_roof, .lg-eminence_apex, .lg-eminence_base, .lg-reference_12-eminence_slope_perpendicular,
.lg-temporal_bone { color: #00c8ff; }
.lg-pb_junction, .lg-pb_line { color: #ff4040; }
.lg-shaefer_reference_point { color: #ff00ff; }
.lg-reference_12-frankfort_perpendicular { color: #ffffff; }
.lg-disc { color: #ff8c00; }
.lg-effusion { color: #50a0ff; }
.image-problem { color: var(--draft); font-weight: 600; white-space: normal; }
@media (max-width: 640px) { dl { grid-template-columns: 1fr; } dt { margin-top: 6px; } }
@media print {
  figure.key { max-width: 60mm; }
  body { font-size: 11px; }
  main { max-width: none; padding: 0; }
  .table-wrap { overflow: visible; }
  .table-wrap table { min-width: 0; }
  tr, .banner, .notice { break-inside: avoid; }
  .draft .watermark { display: block; position: fixed; top: 40%; left: 0; right: 0; text-align: center;
                      font-size: 72px; font-weight: 700; color: rgba(138, 28, 28, 0.12);
                      transform: rotate(-30deg); z-index: 0; }
}
"""


def _e(s: str) -> str:
    return html.escape(s, quote=True)


# The glyph of each overlay element in the legend (its colour comes from the style sheet).
_GLYPH = {"condyle_centre": "⊕", "condyle_apex": "△", "fossa_roof": "□", "eminence_apex": "▽", "eminence_base": "○",
          "pb_junction": "◆", "shaefer_reference_point": "×", "pb_line": "—", "condyle": "◯", "disc": "◯",
          "effusion": "◯", "temporal_bone": "◯"}


def _figure_html(fig: Figure) -> str:
    if fig.png is None:
        return f"<p class=\"image-problem\">{_e(fig.problem or '')}</p>"
    import base64

    legend = "; ".join(f"<span class=\"lg lg-{_e(key)}\">{_GLYPH.get(key.split('-')[0], '╌')}</span>{_e(words)}"
                       for key, words in fig.legend)
    data = base64.b64encode(fig.png).decode("ascii")
    return (f"<figure class=\"key\"><img src=\"data:image/png;base64,{data}\" alt=\"{_e(fig.alt)}\">"
            f"<figcaption>{_e(fig.alt)}{'. ' + legend if legend else ''}</figcaption></figure>")


class Controls(Protocol):
    """The review page's controls for the keyed items of the document (review_page.py)."""

    def field(self, joint: str | None, key: str) -> str: ...

    def cell(self, joint: str | None, key: str, text: str) -> str: ...


def _html_items(items: list[Item], level: int, out: list[str], ctl: Controls | None = None,
                joint: str | None = None) -> None:
    fields: list[Field] = []

    def flush() -> None:
        if fields:
            out.append("<dl>")
            for f in fields:
                extra = ctl.field(joint, f.key) if ctl is not None and f.key else ""
                out.append(f"<dt>{_e(f.label)}</dt><dd>{_e(f.value)}{extra}</dd>")
            out.append("</dl>")
            fields.clear()

    for it in items:
        if isinstance(it, Field):
            fields.append(it)
            continue
        flush()
        if isinstance(it, Section):
            tag = f"h{min(level, 4)}"
            attr = f" data-joint=\"{_e(it.key)}\"" if it.key else ""
            out.append(f"<section class=\"{_e(it.kind)}\"{attr}><{tag}>{_e(it.title)}</{tag}>")
            _html_items(it.items, level + 1, out, ctl, it.key or joint)
            out.append("</section>")
        elif isinstance(it, Para):
            cls = f"banner {it.kind}" if it.kind.startswith("banner") else it.kind
            out.append(f"<p class=\"{_e(cls)}\">{_e(it.text)}</p>")
        elif isinstance(it, Table):
            keyed = ctl is not None and it.row_keys is not None
            out.append("<div class=\"table-wrap\"><table class=\"keyed\">" if keyed
                       else "<div class=\"table-wrap\"><table>")
            if it.caption:
                out.append(f"<caption>{_e(it.caption)}</caption>")
            out.append("<thead><tr>" + "".join(f"<th scope=\"col\">{_e(h)}</th>" for h in it.header)
                       + "</tr></thead><tbody>")
            figures = it.figures or {}
            for i, row in enumerate(it.rows):
                key = it.row_keys[i] if keyed else None

                def cell(c: int, text: str) -> str:
                    inner = ctl.cell(joint, key, text) if keyed and key and c == it.decision_col else _e(text)
                    if c == it.figure_col and i in figures:
                        inner += "".join(_figure_html(f) for f in figures[i])
                    return inner

                if not keyed:
                    out.append("<tr>" + "".join(f"<td>{cell(c, text)}</td>" for c, text in enumerate(row)) + "</tr>")
                    continue
                cells = []
                for c, (h, text) in enumerate(zip(it.header, row)):
                    cells.append(f"<td data-col=\"{_e(h)}\">{cell(c, text)}</td>")
                attr = f" data-item=\"{_e(key)}\"" if key else ""
                out.append(f"<tr{attr}>" + "".join(cells) + "</tr>")
            out.append("</tbody></table></div>")
    flush()


def csp_hash(text: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii") + "'"


def content_policy(style: str, script: str | None = None) -> str:
    """No network, no plug-ins, no forms; only the page's own style and script (by hash) apply."""
    parts = ["default-src 'none'", f"style-src {csp_hash(style)}", "img-src data:"]
    if script is not None:
        parts.append(f"script-src {csp_hash(script)}")
    return "; ".join(parts + ["base-uri 'none'", "form-action 'none'"])


def render_html(doc: Document, ctl: Controls | None = None, *, css: str = "", top: str = "",
                data: str = "", script: str | None = None) -> str:
    """The page of a document: the report (no arguments) or, with the review page's controls,
    extra style, top block, embedded data and script, the review page."""
    title = doc.title
    body: list[str] = []
    _html_items(doc.items, 2, body, ctl)
    classes = " ".join(c for c, on in (("draft", doc.draft), ("synthetic", doc.synthetic),
                                       ("review", ctl is not None)) if on)
    style = _CSS + css
    return "\n".join(x for x in [
        "<!doctype html>",
        f"<html lang=\"{_e(doc.lang)}\">",
        "<head>",
        "<meta charset=\"utf-8\">",
        f"<meta http-equiv=\"Content-Security-Policy\" content=\"{_e(content_policy(style, script))}\">",
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
        "<meta name=\"referrer\" content=\"no-referrer\">",
        f"<title>{_e(title)}</title>",
        f"<style>{style}</style>",
        "</head>",
        f"<body class=\"{classes}\">",
        f"<div class=\"watermark\" aria-hidden=\"true\">{_e(doc.watermark)}</div>" if doc.draft else "",
        top,
        "<main>",
        f"<h1>{_e(title)}</h1>",
        *body,
        "<footer>" + "<br>".join(_e(x) for x in doc.footer) + "</footer>",
        "</main>",
        data,
        f"<script>{script}</script>" if script is not None else "",
        "</body>",
        "</html>",
    ] if x != "") + "\n"
