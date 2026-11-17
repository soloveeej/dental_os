"""Frozen test set manifest: the SHA-256 of every test image, kept in git
(``evaluation/frozen_test/manifest.json``; the format is described in
``evaluation/frozen_test/README.md``).

The harness verifies the manifest against the image files before it evaluates the test
split, and cross-checks that every test row of the input tables refers to a patient / image
of the manifest. Images themselves are not in git; ``data_root`` points to them.
"""
from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import json
import os
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from .io import Table, file_sha256

__all__ = [
    "FORMAT",
    "FORMAT_VERSION",
    "DEFAULT_PATTERNS",
    "ManifestError",
    "scan_entries",
    "read_index",
    "build_manifest",
    "write_manifest",
    "load_manifest",
    "fingerprint",
    "verify_manifest",
    "verification_status",
    "cross_check_tables",
]

FORMAT = "photoanalysis/frozen-test-manifest"
FORMAT_VERSION = 1
DEFAULT_PATTERNS = ("*.jpg", "*.jpeg", "*.png", "*.heic", "*.heif", "*.tif", "*.tiff", "*.webp", "*.dng")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_SHA_RE = re.compile(r"^[a-f0-9]{64}$")


class ManifestError(ValueError):
    """The manifest cannot be built or read."""


def _norm_path(path: str) -> str:
    p = PurePosixPath(str(path).replace("\\", "/"))
    if p.is_absolute() or any(part in ("..", "") for part in p.parts) or not p.parts:
        raise ManifestError(f"manifest paths must be relative to the data root without '..': {path!r}")
    return p.as_posix()


def _matches(name: str, patterns: Sequence[str]) -> bool:
    low = name.lower()
    return any(PurePosixPath(low).match(pat.lower()) for pat in patterns)


def scan_entries(data_root: str | Path, patterns: Sequence[str] = DEFAULT_PATTERNS) -> list[dict[str, str]]:
    """All image files under ``data_root`` (case-insensitive ``patterns``). The patient id is
    the first directory below the data root (``<patient_id>/.../<image_id>.<ext>``) and the
    image id is the file name without its extension."""
    root = Path(data_root)
    if not root.is_dir():
        raise ManifestError(f"data root {root} is not a directory")
    entries = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for fn in sorted(filenames):
            if not _matches(fn, patterns):
                continue
            rel = Path(dirpath, fn).relative_to(root).as_posix()
            parts = rel.split("/")
            if len(parts) < 2:
                raise ManifestError(f"{rel}: images must be stored as <patient_id>/<file> below the data root "
                                    "(or pass an index CSV with patient_id and image_id)")
            entries.append({"path": rel, "patient_id": parts[0], "image_id": PurePosixPath(fn).stem})
    return entries


def read_index(path: str | Path) -> list[dict[str, str]]:
    """Entries from an index CSV with the columns ``path`` (required), ``patient_id`` and
    ``image_id`` (optional)."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        cols = set(reader.fieldnames or ())
        if "path" not in cols or cols - {"path", "patient_id", "image_id"}:
            raise ManifestError(f"{path}: index columns must be path[, patient_id, image_id]")
        return [{k: (v or "").strip() for k, v in row.items() if (v or "").strip()} for row in reader]


def _entry(raw: str | Mapping[str, Any]) -> dict[str, str]:
    if isinstance(raw, (str, os.PathLike)):
        raw = {"path": str(raw)}
    path = _norm_path(str(raw["path"]))
    parts = path.split("/")
    patient = str(raw.get("patient_id") or (parts[0] if len(parts) > 1 else ""))
    image = str(raw.get("image_id") or PurePosixPath(parts[-1]).stem)
    for label, value in (("patient_id", patient), ("image_id", image)):
        if not _ID_RE.match(value):
            raise ManifestError(f"{path}: invalid {label} {value!r} (give it explicitly or store the file as "
                                "<patient_id>/<image_id>.<ext>)")
    return {"path": path, "patient_id": patient, "image_id": image}


def fingerprint(files: Iterable[Mapping[str, Any]]) -> str:
    """SHA-256 over the canonical, path-sorted file list; identifies one frozen test set."""
    h = hashlib.sha256()
    for f in sorted(files, key=lambda x: str(x["path"])):
        h.update(f"{f['sha256']}  {int(f['bytes'])}  {f['patient_id']}  {f['image_id']}  {f['path']}\n".encode())
    return h.hexdigest()


def build_manifest(
    entries: Iterable[str | Mapping[str, Any]],
    data_root: str | Path,
    *,
    description: str | None = None,
) -> dict[str, Any]:
    """Hash every entry (a relative path or a mapping with ``path`` and optionally
    ``patient_id`` / ``image_id``) below ``data_root`` and return the manifest mapping."""
    root = Path(data_root)
    files: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    seen_images: dict[tuple[str, str], str] = {}
    for raw in entries:
        e = _entry(raw)
        if e["path"] in seen_paths:
            raise ManifestError(f"duplicate path {e['path']}")
        key = (e["patient_id"], e["image_id"])
        if key in seen_images:
            raise ManifestError(f"{e['path']}: image {key[0]}/{key[1]} already listed as {seen_images[key]}")
        seen_paths.add(e["path"])
        seen_images[key] = e["path"]
        p = root / e["path"]
        if not p.is_file():
            raise ManifestError(f"{p}: file not found")
        files.append({**e, "bytes": p.stat().st_size, "sha256": file_sha256(p)})
    if not files:
        raise ManifestError("no files to put in the manifest")
    files.sort(key=lambda f: f["path"])
    return {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "hash": "sha256",
        "created_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "description": description or "",
        "n_files": len(files),
        "n_patients": len({f["patient_id"] for f in files}),
        "fingerprint": fingerprint(files),
        "files": files,
    }


def write_manifest(manifest: Mapping[str, Any], path: str | Path) -> Path:
    """Write the manifest as JSON (one file entry per line, so git diffs stay readable)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    head = {k: v for k, v in manifest.items() if k != "files"}
    lines = ["{"]
    for k, v in head.items():
        lines.append(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)},")
    files = manifest.get("files", [])
    lines.append('  "files": [')
    for i, f in enumerate(files):
        sep = "," if i < len(files) - 1 else ""
        lines.append("    " + json.dumps(f, ensure_ascii=False, sort_keys=True) + sep)
    lines.append("  ]")
    lines.append("}")
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def load_manifest(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestError(f"cannot read manifest {p}: {exc}") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ManifestError(f"{p}: not a {FORMAT} file")
    if data.get("format_version") != FORMAT_VERSION:
        raise ManifestError(f"{p}: unsupported format_version {data.get('format_version')!r}")
    if not isinstance(data.get("files"), list):
        raise ManifestError(f"{p}: 'files' must be a list")
    return data


def verify_manifest(manifest_path: str | Path, data_root: str | Path, *, check_extra: bool = False,
                    patterns: Sequence[str] = DEFAULT_PATTERNS) -> list[str]:
    """Problems found when checking the files under ``data_root`` against the manifest (an
    empty list means verified): missing, changed (size or SHA-256) or duplicated files, a
    manifest whose fingerprint or counts do not match its file list, and with
    ``check_extra`` image files present under the data root but not in the manifest."""
    return verification_status(manifest_path, data_root, check_extra=check_extra, patterns=patterns)["problems"]


def verification_status(manifest_path: str | Path, data_root: str | Path, *, check_extra: bool = False,
                        patterns: Sequence[str] = DEFAULT_PATTERNS) -> dict[str, Any]:
    """:func:`verify_manifest` plus what the report records (fingerprint, counts) and the
    set of ``(patient_id, image_id)`` entries used for the table cross-check."""
    status: dict[str, Any] = {"manifest": str(manifest_path), "data_root": str(data_root), "verified": False,
                              "problems": [], "fingerprint": None, "n_files": 0, "n_patients": 0, "entries": None}
    problems: list[str] = status["problems"]
    try:
        m = load_manifest(manifest_path)
    except ManifestError as exc:
        problems.append(str(exc))
        return status
    root = Path(data_root)
    if not root.is_dir():
        problems.append(f"data root {root} is not a directory")
        return status
    files = m["files"]
    entries: set[tuple[str, str]] = set()
    paths: set[str] = set()
    by_hash: dict[str, set[str]] = defaultdict(set)
    well_formed = []
    for i, f in enumerate(files):
        if not isinstance(f, dict) or not {"path", "patient_id", "image_id", "bytes", "sha256"} <= set(f):
            problems.append(f"manifest entry #{i + 1} is malformed")
            continue
        try:
            path = _norm_path(f["path"])
        except ManifestError as exc:
            problems.append(str(exc))
            continue
        if path in paths:
            problems.append(f"{path}: listed twice")
            continue
        if not _SHA_RE.match(str(f["sha256"])):
            problems.append(f"{path}: malformed sha256")
            continue
        paths.add(path)
        well_formed.append(f)
        entries.add((str(f["patient_id"]), str(f["image_id"])))
        by_hash[str(f["sha256"])].add(str(f["patient_id"]))
        p = root / path
        if not p.is_file():
            problems.append(f"{path}: missing")
            continue
        size = p.stat().st_size
        if size != int(f["bytes"]):
            problems.append(f"{path}: changed (size {size} bytes, manifest {f['bytes']})")
            continue
        digest = file_sha256(p)
        if digest != f["sha256"]:
            problems.append(f"{path}: changed (sha256 {digest[:12]}..., manifest {str(f['sha256'])[:12]}...)")
    if len(well_formed) == len(files):
        fp = fingerprint(well_formed)
        if fp != m.get("fingerprint"):
            problems.append("manifest fingerprint does not match its file list (the manifest was edited by hand)")
        status["fingerprint"] = m.get("fingerprint")
    if m.get("n_files") != len(files):
        problems.append(f"manifest n_files {m.get('n_files')} != {len(files)} listed files")
    n_pat = len({str(f.get("patient_id")) for f in well_formed})
    if m.get("n_patients") != n_pat:
        problems.append(f"manifest n_patients {m.get('n_patients')} != {n_pat} patients listed")
    for _digest, patients in sorted(by_hash.items()):
        if len(patients) > 1:
            problems.append(f"identical image content listed for different patients: {', '.join(sorted(patients))}")
    if check_extra:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            for fn in sorted(filenames):
                if _matches(fn, patterns):
                    rel = Path(dirpath, fn).relative_to(root).as_posix()
                    if rel not in paths:
                        problems.append(f"{rel}: present under the data root but not in the manifest")
    status.update({"verified": not problems, "n_files": len(files), "n_patients": n_pat, "entries": entries})
    return status


def cross_check_tables(entries: set[tuple[str, str]], tables: Mapping[str, Table], *, split: str = "test",
                       max_examples: int = 3) -> list[str]:
    """Rows of ``split`` that refer to an image (or, for tables without image ids, a patient)
    that is not in the manifest. Mirrored parity copies refer to their original image id."""
    patients = {p for p, _ in entries}
    problems = []
    for name, t in sorted(tables.items()):
        if "split" not in t or "patient_id" not in t:
            continue
        m = t["split"] == split
        if not m.any():
            continue
        pids = t["patient_id"][m].tolist()
        iids = t["image_id"][m].tolist() if "image_id" in t else [""] * len(pids)
        bad_images = sorted({f"{p}/{i}" for p, i in zip(pids, iids) if i and (p, i) not in entries})
        bad_patients = sorted({p for p, i in zip(pids, iids) if not i and p not in patients})
        if bad_images:
            problems.append(f"{name}: {len(bad_images)} test image(s) not in the manifest "
                            f"(e.g. {', '.join(bad_images[:max_examples])})")
        if bad_patients:
            problems.append(f"{name}: {len(bad_patients)} test patient(s) not in the manifest "
                            f"(e.g. {', '.join(bad_patients[:max_examples])})")
    return problems
