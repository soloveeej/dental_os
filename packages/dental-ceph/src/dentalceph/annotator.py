"""Stage 2, step 5: the annotator — one self-contained HTML page that the doctor opens locally in a browser.

The page holds no patient data.  The doctor opens in it the view (``<ID>_<study>_view.png``) and the landmarks file
(``<ID>_<study>_landmarks.json``) from the de-identified folder, places and confirms the points, marks the contours
(И4, К4, Л6), the ear-rod marks (Р13) and the nasion-relator ruler, and saves the landmarks file back (format 1.2);
for Р3 it also writes the file of burned-in text regions that ``dentalceph redact --regions`` paints over.  Everything
the module computes — scale, central ray, doubling, measurements — stays with ``dentalceph measure``; the page shows
its result (the side midpoints of Ar, Л6) as calculation markers that are never saved as points.

What the page needs from the configuration — the landmark list with names and definitions, the continuation points
of Л6, the minimum number of points of an ear-rod mark — is embedded when the page is built, so the page needs no
server and no network: its Content-Security-Policy forbids every connection and runs no script but the page's own
(by its hash), and it keeps nothing in the browser.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from importlib import resources
from pathlib import Path

from . import __version__
from .config import Config
from .ear_rods import MIN_POINTS as EAR_ROD_MIN_POINTS
from .ear_rods import Z975, t975
from .measure import RULER_CLASS_A_MIN_TICKS, RULER_MIN_SPAN_PX, ruler_settings
from .stats import chi2_quantile

LANDMARKS_FORMAT = "1.2"          # what the annotator writes (schema/landmarks.schema.json)
PLACEHOLDER = "__DENTALCEPH_CONFIG__"
SCRIPT_HASH = "__SCRIPT_HASH__"     # CSP script-src: only the page's own script runs (its sha256), no inline handlers
# docs/stage2.md, крок 5: «12 точок на мітку» — a hint of the page; the module's minimum is ear_rods.MIN_POINTS
EAR_ROD_RECOMMENDED_POINTS = 12
STAFF_CODE_PATTERN = "^[A-Z0-9]{1,4}$"        # schema/landmarks.schema.json, $defs/log_entry/by
GROUP_ORDER = ("skeletal", "dental", "soft_tissue")
GROUP_UK = {"skeletal": "Скелетні", "dental": "Зубні", "soft_tissue": "М'які тканини"}
# the codes of schema/landmarks.schema.json ($defs/landmark/reason) the doctor picks; moved_by_clinician is set by the
# page itself when a point from another source is moved
REASONS_UK = [("contour_unclear", "контур нечіткий"), ("double_contour", "подвійний контур"),
              ("artifact", "артефакт"), ("outside_image", "поза знімком")]
DEFAULT_NAME = "dentalceph_annotator.html"


def annotator_config(cfg: Config) -> dict:
    """What the page knows of the configuration: base landmarks only (computed points are the module's), grouped
    skeletal → dental → soft tissue, in the order of ``configs/landmarks.yaml`` within a group."""
    order = {g: i for i, g in enumerate(GROUP_ORDER)}
    items = list(cfg.landmarks.items())
    items.sort(key=lambda kv: order.get((kv[1] or {}).get("group"), len(order)))      # stable: config order kept
    landmarks = []
    for code, d in items:
        d = d or {}
        landmarks.append({
            "code": code,
            "name_uk": d.get("name_uk") or d.get("name") or code,
            "definition_uk": d.get("definition_uk") or "",
            "note_uk": d.get("note_uk") or "",
            "group": d.get("group") or "",
            "bilateral": bool(d.get("bilateral")),
            "verify": bool(d.get("verify")),
            "difficulty": d.get("difficulty"),
        })
    ars = (cfg.geometry or {}).get("ar_shift") or {}
    return {
        "version": __version__,
        "landmarks_format": LANDMARKS_FORMAT,
        "landmarks": landmarks,
        "groups": {g: GROUP_UK.get(g, g) for g in GROUP_ORDER},
        "continuation_points": [str(c) for c in ars.get("continuation_points") or []],
        "ear_rods": {"min_points": EAR_ROD_MIN_POINTS, "recommended_points": EAR_ROD_RECOMMENDED_POINTS},
        "ruler": ruler_config(cfg),
        "staff_code_pattern": STAFF_CODE_PATTERN,
        "reasons": [list(r) for r in REASONS_UK],
    }


RULER_MAX_TICKS = 64               # schema/landmarks.schema.json, scale.ruler.ticks.maxItems


def ruler_config(cfg: Config) -> dict:
    """Р18: what the page needs to preview the module's check and class of the ruler — the same numbers measure takes
    (uncertainty.yaml, ruler: and scale_sigma_rel.B): σ of a click, the χ² thresholds of the check for 1 … 62 degrees
    of freedom at its level, the factors t₉₇.₅(n − 2) / 1,96 that widen σ from the residuals, the class rule."""
    rs = ruler_settings(cfg)
    dofs = range(1, RULER_MAX_TICKS - 1)
    return {"min_span_px": RULER_MIN_SPAN_PX, "max_ticks": RULER_MAX_TICKS, "click_sigma_px": rs["click_sigma_px"],
            "level": rs["level"], "sigma_b": rs["sigma_b"], "class_a_min_ticks": RULER_CLASS_A_MIN_TICKS,
            "chi2_threshold": [chi2_quantile(rs["level"], k) for k in dofs],
            "t_widen": [t975(k) / Z975 for k in dofs]}


def _embed(obj) -> str:
    """JSON for a ``<script type="application/json">`` element: nothing in it can close the element or open a
    comment — ``<``, ``>`` and ``&`` as ``\\u`` escapes (JSON.parse reads them back unchanged)."""
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return s.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def template() -> str:
    return resources.files("dentalceph").joinpath("templates/annotator.html").read_text(encoding="utf-8")


def script_hash(page: str) -> str:
    """The CSP source of the page's code: sha256 of the text of its one ``<script>`` element without attributes (the
    configuration is a data block — ``type="application/json"`` — and is not run)."""
    found = re.findall(r"<script>(.*?)</script>", page, re.S)
    if len(found) != 1:
        raise RuntimeError("шаблон анотатора пошкоджено: код сторінки — не один елемент <script>")
    return "'sha256-" + base64.b64encode(hashlib.sha256(found[0].encode("utf-8")).digest()).decode("ascii") + "'"


def build_html(cfg: Config) -> str:
    page = template()
    if page.count(PLACEHOLDER) != 1 or page.count(SCRIPT_HASH) != 1:
        raise RuntimeError("шаблон анотатора пошкоджено: місце для конфігурації чи хешу коду — не одне")
    page = page.replace(PLACEHOLDER, _embed(annotator_config(cfg)))
    return page.replace(SCRIPT_HASH, script_hash(page))


def write_html(cfg: Config, out: str | Path) -> Path:
    """``out`` — a file ``*.html`` / ``*.htm``, or a folder (made if missing) for ``dentalceph_annotator.html``."""
    out = Path(out).expanduser()
    if out.is_dir() or out.suffix.lower() not in (".html", ".htm"):
        out = out / DEFAULT_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_html(cfg), encoding="utf-8")
    return out
