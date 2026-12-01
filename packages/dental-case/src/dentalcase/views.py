"""Files for display: what the platform keeps of a module's run to show it, and the module's words it carries
(phase 3; decisions Д-47, Д-48; brief 5.7).

A view is a module's own file, shown as it is and used in no calculation:

- `report` - dental-ct's HTML report of a study (`<stem>_report.html`), of its analysis or of a fusion run. It is
  served in a sandboxed frame with a content security policy that loads nothing; the platform takes only a report with
  no script, frame, object, embedded resource or external stylesheet.
- `surface` - a binary STL of one structure that dental-ct's own `meshes` command wrote (header
  `dentalct <structure> SPACE=LPS`, the volume's LPS frame in mm; `dentalct.mesh.export_meshes`). Only the structures
  dental-ct gives a surface: the teeth and their pulps, the jaws, the sinuses, the pharynx, the restorations. A canal,
  the mental foramen or a canal's continuation never (R-SEG-13; dental-ct's `NO_SURFACE`): such a file is not taken
  even if one appeared.

- `surface` of a face scan (phase 4, decision Д-94) - the file dental-face's import wrote: a PLY with exactly its
  header (binary little-endian, the vertices as doubles, the triangles as 32-bit indices, nothing else: no comment,
  no texture, no colour, no name), of exactly the size the header says, whose every coordinate is a finite number
  and every index a vertex. The platform takes it only with the accepted `face_scan` result that names its sha256
  and its counts; a raw export of a scanner is never a view.

`report_sections(html)` takes the parts of dental-ct's report that hold its caveats (`dentalct.report` at
0.2.0.dev11): its banners (`class='banner'`: research use only, the first version without uncertainty intervals, the
numbering blocked by rule 3.6), its disclaimers (`class='disc'`: a decision-support tool, its quality checks not run,
not validated on Sirona - the report does not replace reading every slice), its warnings (`class='warn'`: a scan that
may be mirrored, a side not determined), and the sections «Не оцінено» (`not-assessed`), «Обмежено» (`limited`) and
«Вимкнені перевірки» (`disabled`) - as lines of text: each heading, paragraph and list item a line, each table row a
line of its cells joined by " · ". They go with the result as `module_notices` (`report#banners`,
`report#disclaimers`, `report#warnings`, `report#<section id>`): the module's own words on every screen with its data
(decisions Д-48, Д-63, Д-70), each line screened as every module's words are (`adapters.notice_lines`: a line with a
date or a run of five digits is `redacted`).
"""
from __future__ import annotations

import array
import math
import re
import struct
import sys
from html.parser import HTMLParser

from . import adapters

REPORT_SECTIONS = ("not-assessed", "limited", "disabled")
REPORT_BLOCKS = {"banner": "banners", "disc": "disclaimers", "warn": "warnings"}   # its caveat blocks by their class
# dental-ct's structure names that get a surface (dentalct.labels.STRUCTURES, mesh.NO_SURFACE): a tooth or a pulp by its
# FDI number (permanent 11-48, primary 51-85), the jaws, the sinuses, the pharynx, the restorations
_TEETH = r"(?:[1-4][1-8]|[5-8][1-5])"
SURFACE_STRUCTURES = re.compile(rf"(?:tooth|pulp)_{_TEETH}|mandible|maxilla|sinus_left|sinus_right|pharynx|bridge"
                                r"|crown|implant")
NO_SURFACE = ("canal_left", "canal_right", "canal", "incisive_canal_left", "incisive_canal_right", "lingual_canal",
              "mental_foramen", "nasopalatine_canal")
_FORBIDDEN = re.compile(rb"<\s*(script|iframe|frame|object|embed|link|base|form|meta\s+http-equiv\s*=\s*['\"]?refresh)\b"
                        rb"|@import|javascript:|\bon[a-z]+\s*=|url\(\s*['\"]?\s*(?:(?!data:)[a-z][a-z0-9+.-]*:|//)"
                        rb"|\b(?:src|href|action|formaction|poster|background|srcset)\s*=\s*['\"]?\s*(?!data:)(?:[a-z][a-z0-9+.-]*:|//)",
                        re.I)
MAX_LINE = 2000
# dental-face's own surface file (its meshio.OWN_HEADER, held to it by the repository test tests/test_case_contracts.py)
FACE_HEADER = re.compile(rb"ply\nformat binary_little_endian 1\.0\nelement vertex ([1-9][0-9]{0,9})\n"
                         rb"property double x\nproperty double y\nproperty double z\n"
                         rb"element face ([1-9][0-9]{0,9})\nproperty list uchar int vertex_indices\nend_header\n")
FACE_STRUCTURE = "face"
_VERTEX, _TRIANGLE = 24, 13         # bytes: three doubles; a count byte and three 32-bit indices


def structure_of(raw: bytes) -> str | None:
    """The structure the header of a surface file names (`dentalct <structure> SPACE=LPS`), or None. The file's name
    is not read: a study key may hold an underscore, so `<stem>_<structure>.stl` cannot be split."""
    m = re.fullmatch(rb"dentalct ([a-z][a-z0-9_]{0,40}) SPACE=LPS", raw[:80].rstrip(b" "))
    return m.group(1).decode("ascii") if m else None


def surface_problem(raw: bytes, structure: str) -> str | None:
    """Why `raw` is not a surface dental-ct wrote of `structure` (None when it is): `structure` (a name that gets no
    surface, a canal above all), `header`, `size`."""
    if not SURFACE_STRUCTURES.fullmatch(structure) or structure in NO_SURFACE:
        return "structure"
    if len(raw) < 84 or raw[:80].rstrip(b" ") != f"dentalct {structure} SPACE=LPS".encode("ascii"):
        return "header"
    n = struct.unpack("<I", raw[80:84])[0]
    if n < 1 or len(raw) != 84 + 50 * n:
        return "size"
    return None


def face_counts(raw: bytes) -> tuple[int, int] | None:
    """(vertices, triangles) when `raw` has exactly dental-face's header and exactly the size it says, else None."""
    m = FACE_HEADER.match(raw[:512])
    if m is None:
        return None
    n, k = int(m.group(1)), int(m.group(2))
    return (n, k) if len(raw) == m.end() + _VERTEX * n + _TRIANGLE * k else None


def face_surface_problem(raw: bytes, vertices: int | None = None, triangles: int | None = None) -> str | None:
    """Why `raw` is not a surface dental-face's import wrote (None when it is): `header` (not exactly its header),
    `size` (not the size the header says, or not the counts its result names), `content` (a coordinate that is not
    a finite number, a face that is not a triangle, an index that is no vertex). Read whole: the page draws only a
    file every number of which is a surface's."""
    m = FACE_HEADER.match(raw[:512])
    if m is None:
        return "header"
    n, k = int(m.group(1)), int(m.group(2))
    if len(raw) != m.end() + _VERTEX * n + _TRIANGLE * k or (vertices is not None and n != vertices) \
            or (triangles is not None and k != triangles):
        return "size"
    start = m.end()
    coords = array.array("d")
    coords.frombytes(raw[start:start + _VERTEX * n])
    if sys.byteorder != "little":
        coords.byteswap()
    # one pass in C: the sum of a surface's coordinates is a finite number; with a NaN or an infinity among them it
    # is not (nor with coordinates so large that their sum overflows: no surface either)
    if not math.isfinite(sum(coords)):
        return "content"
    faces = raw[start + _VERTEX * n:]
    if set(faces[0::_TRIANGLE]) != {3}:
        return "content"
    index_bytes = bytearray(12 * k)
    for i in range(12):
        index_bytes[i::12] = faces[1 + i::_TRIANGLE]
    index = array.array("i")
    if index.itemsize != 4:                 # a platform whose C int is not 32 bits: read them one by one
        index = array.array("l", (struct.unpack_from("<i", index_bytes, 4 * j)[0] for j in range(3 * k)))
    else:
        index.frombytes(bytes(index_bytes))
        if sys.byteorder != "little":
            index.byteswap()
    if min(index) < 0 or max(index) >= n:
        return "content"
    return None


def report_problem(raw: bytes) -> str | None:
    """Why `raw` is not a report the platform shows (None when it is): `not_text`, `not_html`, `active_content` (a
    script, a frame, an object, an embedded or external resource)."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return "not_text"
    if not re.match(r"\s*<!doctype html|\s*<html", text, re.I):
        return "not_html"
    if _FORBIDDEN.search(raw):
        return "active_content"
    return None


class _Sections(HTMLParser):
    """The lines of the sections whose heading has one of `ids`, each to the next h2 or h3."""

    BREAK = {"p", "li", "h1", "h2", "h3", "h4", "tr", "br", "div", "caption", "small", "figcaption", "summary"}

    def __init__(self, ids):
        super().__init__(convert_charrefs=True)
        self.ids, self.out, self.current = set(ids), {i: [] for i in ids}, None
        self.line, self.cells = [], []

    def _flush(self):
        if self.current is None:
            self.line, self.cells = [], []
            return
        if self.cells:
            self.cells.append(" ".join("".join(self.line).split()))
            text = " · ".join(c for c in self.cells if c)
        else:
            text = " ".join("".join(self.line).split())
        if text:
            self.out[self.current].append(text[:MAX_LINE])
        self.line, self.cells = [], []

    def handle_starttag(self, tag, attrs):
        if tag in ("h2", "h3"):
            self._flush()
            ident = dict(attrs).get("id")
            self.current = ident if ident in self.ids else None
        elif tag in ("td", "th"):
            if self.line or self.cells:
                self.cells.append(" ".join("".join(self.line).split()))
                self.line = []
        elif tag in self.BREAK:
            self._flush()

    def handle_endtag(self, tag):
        if tag in self.BREAK:
            self._flush()

    def handle_data(self, data):
        if self.current is not None:
            self.line.append(data)

    def close(self):
        super().close()
        self._flush()


class _Blocks(HTMLParser):
    """The lines of the elements whose class is one of `classes` (dental-ct's banners, disclaimers and warnings), in
    the order of the report: each element a line, a `<br>` inside it a new one."""

    def __init__(self, classes):
        super().__init__(convert_charrefs=True)
        self.classes, self.out = set(classes), {c: [] for c in classes}
        self.current, self.tag, self.depth, self.line = None, None, 0, []

    def _flush(self):
        text = " ".join("".join(self.line).split())
        if self.current is not None and text:
            self.out[self.current].append(text[:MAX_LINE])
        self.line = []

    def handle_starttag(self, tag, attrs):
        if self.current is None:
            found = [c for c in (dict(attrs).get("class") or "").split() if c in self.classes]
            if found:
                self.current, self.tag, self.depth = found[0], tag, 1
            return
        if tag == self.tag:
            self.depth += 1
        elif tag == "br":
            self._flush()

    def handle_endtag(self, tag):
        if self.current is not None and tag == self.tag:
            self.depth -= 1
            if self.depth == 0:
                self._flush()
                self.current = None

    def handle_data(self, data):
        if self.current is not None:
            self.line.append(data)


def report_sections(raw: bytes) -> list[dict]:
    """dental-ct's caveats of a report, as `module_notices` (Д-48, Д-70): its banners, disclaimers and warnings, then one
    notice per caveat section the report holds, in the order of REPORT_SECTIONS; the report is in Ukrainian only
    (`en` empty)."""
    text = raw.decode("utf-8")
    b = _Blocks(REPORT_BLOCKS)
    b.feed(text)
    b.close()
    p = _Sections(REPORT_SECTIONS)
    p.feed(text)
    p.close()
    found = [(f"report#{REPORT_BLOCKS[c]}", b.out[c]) for c in REPORT_BLOCKS] + \
        [(f"report#{i}", p.out[i]) for i in REPORT_SECTIONS]
    return [{"source": source, "uk": adapters.notice_lines(lines), "en": []} for source, lines in found
            if adapters.notice_lines(lines)]
