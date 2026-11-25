"""Identifiers that must not appear in outputs (D-06, IN-25): dates and times, and how to remove them.

One set of patterns serves the validator (rule R12 rejects a document that contains one) and the
producers (``scrub`` removes them from free text that comes from outside the builder - model names,
licence notes, messages of the core - before it enters a document). Digit runs are delimited by
non-digits rather than word boundaries, so a date next to "_" (``model_2026-11-15``) is found too.
"""

from __future__ import annotations

import re

_D = r"(?<!\d)"
_E = r"(?!\d)"
DATE_RES = [
    re.compile(_D + r"(19|20)\d{2}[-/._](0[1-9]|1[0-2])[-/._](0[1-9]|[12]\d|3[01])" + _E),   # 2026-11-15, 2026_11_15
    re.compile(_D + r"(0[1-9]|[12]\d|3[01])[./_-](0[1-9]|1[0-2])[./_-](19|20)\d{2}" + _E),   # 15.11.2026
    re.compile(_D + r"(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])" + _E),               # 20261115 (also in 20261115093000)
    re.compile(_D + r"1[4-9]\d{8}" + _E),                                                     # Unix time in seconds
    re.compile(r"\d{2}:\d{2}:\d{2}"),                                                         # 09:30:00
]
_COMPACT_TS = re.compile(_D + r"(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{4,6}" + _E)   # 20261115093000


def has_date(text: str) -> bool:
    return any(r.search(text) for r in DATE_RES) or bool(_COMPACT_TS.search(text))


def scrub(text, limit: int = 300) -> str:
    """``text`` with every date or time replaced by ``<date>``, cut to ``limit`` characters."""
    s = _COMPACT_TS.sub("<date>", str(text))
    for r in DATE_RES:
        s = r.sub("<date>", s)
    return s[:limit]


# ------------------------------------------------------------------ automated privacy scan of artefacts (NFR-07)
TEXT_EXTS = {".json", ".jsonl", ".md", ".txt", ".csv", ".log", ".yaml", ".yml", ".html", ".htm", ".svg", ".xml",
             ".tsv"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}
STRICT_EXTS = {".json", ".jsonl", ".html", ".htm", ".svg", ".xml"} | IMAGE_EXTS | {".pt"}   # outputs, previews, models
MAX_TEXT_BYTES = 50_000_000


def _mask(line: str, spans) -> str:
    out, last = [], 0
    for a, b, tag in sorted(spans):
        out += [line[last:a], f"<{tag}>"]
        last = b
    out.append(line[last:])
    return "".join(out)[:200]


_HEX_RUN = re.compile(r"[0-9a-fA-F]{16,}")       # digests (sha256, md5): digit runs inside them are not dates
_NUMBER_POINT = re.compile(r"(?<![A-Za-z_\d])\d+\.$")   # "-84." or " 0." just before a digit run: a decimal fraction


def _fraction_digits(line: str, a: int, b: int) -> bool:
    """The span is the digits after the decimal point of a number (-84.2038041735719), not a date: only spans of
    digits alone, after the point of a number that does not continue a word ("file1.20261115" stays a date)."""
    return line[a:b].isdigit() and bool(_NUMBER_POINT.search(line[max(0, a - 40):a]))


def _date_spans(line: str):
    spans = [(m.start(), m.end(), "date") for m in _COMPACT_TS.finditer(line)]
    for r in DATE_RES:
        spans += [(m.start(), m.end(), "date") for m in r.finditer(line)]
    if spans:
        hexes = [(m.start(), m.end()) for m in _HEX_RUN.finditer(line)]
        spans = [s for s in spans if not any(h0 <= s[0] and s[1] <= h1 for h0, h1 in hexes)
                 and not _fraction_digits(line, s[0], s[1])]
    return spans


def scan_text(text: str, where: str, strict: bool, deny_res=()) -> list[dict]:
    """Findings in one text: a private identifier from the deny list is always an error; a date or time is an
    error in an output, preview or model file (``strict``) and a warning in a log or report."""
    out = []
    for i, line in enumerate(text.splitlines(), start=1):
        dspans = _date_spans(line)
        pspans = [(m.start(), m.end(), f"private id #{k}") for k, r in deny_res for m in r.finditer(line)]
        if pspans:
            out.append({"where": f"{where}:{i}", "kind": "private_identifier", "severity": "error",
                        "excerpt": _mask(line, pspans + dspans)})
        elif dspans:
            out.append({"where": f"{where}:{i}", "kind": "date_or_time", "severity": "error" if strict else "warning",
                        "excerpt": _mask(line, dspans)})
    return out


def _image_text(path) -> str:
    from PIL import Image

    with Image.open(path) as im:
        parts = [f"{k}: {v}" for k, v in (im.info or {}).items() if isinstance(v, (str, bytes))]
        try:
            exif = im.getexif()
            parts += [f"exif {k}: {v}" for k, v in exif.items() if isinstance(v, (str, bytes))]
        except Exception:  # noqa: BLE001 - an image without EXIF
            pass
    return "\n".join(p if isinstance(p, str) else p.decode("utf-8", "replace") for p in parts)


def _model_text(path) -> str:
    import json

    import torch

    ck = torch.load(path, map_location="cpu", weights_only=True)
    keep = {k: ck[k] for k in ("meta", "config", "epoch", "best_metric") if k in ck}
    return json.dumps(keep, indent=1, default=str)


def scan_file(path, deny_res=(), name: str | None = None, data: bytes | None = None) -> list[dict]:
    from pathlib import Path

    p = Path(path)
    label = name or str(p)
    ext = p.suffix.lower()
    out = scan_text(p.name, f"{label} (file name)", True, deny_res)
    if ext == ".zip":
        import io
        import zipfile

        with zipfile.ZipFile(io.BytesIO(data) if data is not None else p) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                inner = Path(info.filename)
                if inner.suffix.lower() in TEXT_EXTS | IMAGE_EXTS | {".zip", ".pt"} and info.file_size <= MAX_TEXT_BYTES:
                    out += scan_file(inner, deny_res, f"{label}!{info.filename}", z.read(info))
                else:
                    out += scan_text(inner.name, f"{label}!{info.filename} (file name)", True, deny_res)
        return out
    try:
        if ext in TEXT_EXTS:
            raw = data if data is not None else p.read_bytes()[:MAX_TEXT_BYTES]
            out += scan_text(raw.decode("utf-8", "replace"), label, ext in STRICT_EXTS, deny_res)
        elif ext in IMAGE_EXTS:
            if data is not None:
                import io

                out += scan_text(_image_text(io.BytesIO(data)), f"{label} (image metadata)", True, deny_res)
            else:
                out += scan_text(_image_text(p), f"{label} (image metadata)", True, deny_res)
        elif ext == ".pt":
            if data is not None:
                import io

                out += scan_text(_model_text(io.BytesIO(data)), f"{label} (model metadata)", True, deny_res)
            else:
                out += scan_text(_model_text(p), f"{label} (model metadata)", True, deny_res)
    except Exception as exc:  # noqa: BLE001 - an unreadable artefact is reported, never skipped silently
        out.append({"where": label, "kind": "unreadable", "severity": "error", "excerpt": f"{type(exc).__name__}"})
    return out


def deny_patterns(values) -> list:
    """(k, regex) for the private identifiers of a deny list (whole tokens, case-insensitive)."""
    vals = sorted({v.strip() for v in values if v and len(v.strip()) >= 3}, key=len, reverse=True)
    return [(k, re.compile(r"(?<![0-9A-Za-zА-Яа-яІіЇїЄєҐґ])" + re.escape(v) + r"(?![0-9A-Za-zА-Яа-яІіЇїЄєҐґ])", re.I))
            for k, v in enumerate(vals, start=1)]


# the identifying columns of the clinic's private tables: ids.csv (MAPPING_FIELDS of the anonymisers), scans_private.csv
# (alignerseg) and the CT anonymiser's private table (dentalct). anon_id is not private - every output carries it -
# and the dates of these tables are found by the scan's own date patterns.
PRIVATE_COLUMNS = ("case", "source", "file", "visit_key", "patient_id", "patient_name", "study_uid", "series_uid",
                   "sha256")


def deny_values_from_tables(paths) -> tuple[list[str], int]:
    """The deny list of the clinic Mac (NFR-07, stage 6) from its private tables: every value of their identifying
    columns (``PRIVATE_COLUMNS``) and, for a file path, its file name and stem too. Returns (values, tables read);
    the values stay in memory, never in a file."""
    import csv
    from pathlib import PurePosixPath, PureWindowsPath

    vals, n = set(), 0
    for p in paths or ():
        with open(p, newline="", encoding="utf-8-sig") as fh:
            sample = fh.read(4096)
            fh.seek(0)
            delim = ";" if sample.count(";") > sample.count(",") else ","
            rows = list(csv.DictReader(fh, delimiter=delim))
        n += 1
        for r in rows:
            for k in PRIVATE_COLUMNS:
                v = str(r.get(k) or "").strip()
                if not v:
                    continue
                vals.add(v)
                if k in ("source", "file"):
                    for pp in (PureWindowsPath(v), PurePosixPath(v)):
                        vals.update(x for x in (pp.name, pp.stem) if x)
    return sorted(vals), n


def privacy_scan(paths, deny_values=()) -> list[dict]:
    """Every file under ``paths`` (folders recursively, zip archives opened): dates and the private identifiers
    of the deny list. Scan meshes are skipped (no text); their file names are still checked."""
    from pathlib import Path

    deny_res = deny_patterns(deny_values)
    out = []
    for root in paths:
        root = Path(root)
        files = [root] if root.is_file() else sorted(x for x in root.rglob("*") if x.is_file())
        for f in files:
            out += scan_file(f, deny_res)
    return out
