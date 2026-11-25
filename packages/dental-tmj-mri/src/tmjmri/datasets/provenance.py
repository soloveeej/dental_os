"""Provenance and content hashes of an imported dataset (decision 2026-11-01, item 2).

* ``files.sha256`` lists every shareable file except the data card, ``files.sha256`` itself and
  the QA sheets (records about the data, not data). Hashes are taken over the content, not the
  compressed bytes: ``.gz`` files decompressed, ``.png`` files as decoded pixels, so another
  zlib build gives the same list. Its SHA-256 is the dataset hash a model records.
* ``provenance.json`` (listed, so covered by the dataset hash) holds what defines the import:
  dataset and manifest hash, licence, the files received and their checksums, the date
  received, the coverage of the source by them, the importer commit and package hash, the
  options and the stage-1 gate. The data card must agree with it (``integrity.verify_dataset``).
* Tool versions (Python, numpy, nibabel, pydicom, Pillow, FreeType, zlib, dcm2niix, tesseract)
  go into the data card only: they explain a difference, they do not define the data.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import platform
import re
import shutil
import subprocess
import tarfile
import zipfile
import zlib
from pathlib import Path
from typing import Any

NOT_HASHED_FILES = ("data_card.json", "data_card.md", "files.sha256")
NOT_HASHED_DIRS = ("qa",)
PROVENANCE_FILE = "provenance.json"
_CHUNK = 1 << 20


# ------------------------------------------------------------------------------- hashes
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_stream(fh) -> str:
    h = hashlib.sha256()
    for chunk in iter(lambda: fh.read(_CHUNK), b""):
        h.update(chunk)
    return h.hexdigest()


def content_sha256(path: Path) -> str:
    """SHA-256 of a file's content: .gz decompressed, .png as decoded pixels, else the bytes."""
    name = path.name.lower()
    if name.endswith(".gz"):
        with gzip.open(path, "rb") as fh:
            return _sha256_stream(fh)
    if name.endswith(".png"):
        from PIL import Image

        with Image.open(path) as im:
            im.load()
            h = hashlib.sha256(f"png|{im.mode}|{im.size[0]}x{im.size[1]}|".encode("ascii"))
            h.update(im.tobytes())
            return h.hexdigest()
    return sha256_file(path)


def is_hashed(rel: str) -> bool:
    return rel not in NOT_HASHED_FILES and rel.split("/", 1)[0] not in NOT_HASHED_DIRS


def write_file_hashes(dest: Path) -> tuple[int, str]:
    """Write files.sha256; returns (number of files, SHA-256 of the list = dataset hash)."""
    rels = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
    lines = [f"{content_sha256(dest / r)}  {r}" for r in rels if is_hashed(r)]
    text = "\n".join(lines) + "\n"
    (dest / "files.sha256").write_text(text, encoding="utf-8")
    return len(lines), hashlib.sha256(text.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------- received files
def received_items(paths: list[str | Path] | None) -> list[dict[str, Any]]:
    """Each file the source came from: an archive (zip, tar) whose regular members are hashed
    without extracting them, or a single plain file. 'name' is local only (it is free text)."""
    out: list[dict[str, Any]] = []
    for raw in paths or []:
        p = Path(raw)
        if not p.is_file():
            raise FileNotFoundError("a received file was not found")
        members: set[str] = set()
        if zipfile.is_zipfile(p):
            kind = "zip"
            with zipfile.ZipFile(p) as zf:
                for info in zf.infolist():
                    if not info.is_dir():
                        with zf.open(info) as fh:
                            members.add(_sha256_stream(fh))
        elif tarfile.is_tarfile(p):
            kind = "tar"
            with tarfile.open(p, "r:*") as tf:
                for m in tf:
                    if m.isreg():
                        fh = tf.extractfile(m)
                        if fh is not None:
                            members.add(_sha256_stream(fh))
        else:
            kind = "file"
        sha = sha256_file(p)
        if kind == "file":
            members.add(sha)
        out.append({"name": p.name, "sha256": sha, "bytes": p.stat().st_size, "kind": kind, "members": members})
    out.sort(key=lambda r: (r["sha256"], r["name"]))
    for i, r in enumerate(out, 1):
        r["label"] = f"received_{i}"
    return out


# ------------------------------------------------------------------------------- importer state
def package_sha256() -> str:
    """SHA-256 over the source files of the running tmjmri package (git-independent)."""
    pkg = Path(__file__).resolve().parent.parent
    lines = []
    for p in sorted(pkg.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo"):
            lines.append(f"{sha256_file(p)}  {p.relative_to(pkg).as_posix()}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def git_state() -> tuple[str | None, bool | None]:
    """(commit, dirty) of the running package. None when it is not a tracked part of a git
    checkout (e.g. an installed copy inside an ignored folder); dirty = any change or
    untracked file under the package, whatever the local git settings."""
    pkg = Path(__file__).resolve().parent.parent

    def git(*args: str) -> subprocess.CompletedProcess | None:
        try:
            return subprocess.run(["git", "-C", str(pkg), *args], capture_output=True, text=True,
                                  timeout=10, check=False)
        except (OSError, subprocess.SubprocessError):
            return None

    head = git("rev-parse", "HEAD")
    if head is None or head.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", head.stdout.strip()):
        return None, None
    tracked = git("ls-files", "--error-unmatch", "--", str(pkg / "__init__.py"))
    if tracked is None or tracked.returncode != 0:
        return None, None
    status = git("-c", "status.showUntrackedFiles=all", "status", "--porcelain", "--untracked-files=all",
                 "--", str(pkg))
    if status is None or status.returncode != 0:
        return head.stdout.strip(), None
    return head.stdout.strip(), bool(status.stdout.strip())


def _first_line(cmd: list[str]) -> str | None:
    if shutil.which(cmd[0]) is None:
        return None
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (res.stdout or res.stderr).strip().splitlines()
    return text[0].strip()[:120] if text else None


def environment(*, dcm2niix: bool, ocr: bool) -> dict[str, str | None]:
    """Versions of what produced the files (informational, data card only)."""
    def version(module: str) -> str | None:
        try:
            return __import__(module).__version__
        except Exception:   # noqa: BLE001 - absent or unusual module: recorded as unknown
            return None

    env: dict[str, str | None] = {"python": platform.python_version(), "numpy": version("numpy"),
                                  "nibabel": version("nibabel"), "pydicom": version("pydicom"),
                                  "pillow": version("PIL"), "zlib": zlib.ZLIB_RUNTIME_VERSION}
    try:
        from PIL import features

        env["freetype"] = features.version("freetype2")
    except Exception:   # noqa: BLE001
        env["freetype"] = None
    if dcm2niix:
        from ..ingest.convert import dcm2niix_path

        env["dcm2niix"] = _first_line([dcm2niix_path() or "dcm2niix", "-v"])
    if ocr:
        env["tesseract"] = _first_line(["tesseract", "--version"])
    return env


# ------------------------------------------------------------------------------- provenance
def core(card: dict[str, Any]) -> dict[str, Any]:
    """The part of a data card that defines the import (no date, no output hash)."""
    imp = card["import"]
    sw = imp["software"]
    out = {
        "dataset": {k: card["dataset"][k] for k in ("id", "manifest_sha256", "manifest_status")},
        "licence": card["licence"],
        "obligations": card["obligations"],
        "import": {
            "software": {k: sw.get(k) for k in ("name", "version", "git_sha", "git_dirty", "package_sha256")},
            "options": imp["options"],
            "received": imp["received"],
            "received_archives": imp["received_archives"],
            "source_files": imp["source_files"],
            "source_bytes": imp["source_bytes"],
            "content_sha256": imp["content_sha256"],
            "source_coverage": imp["source_coverage"],
            "archives": imp["archives"],
        },
        "gate_stage1": card["gate_stage1"],
        # what the safety gate of a disc model reads from the card (reference standard, eligibility
        # for acceptance) is hashed with the dataset, so a hand edit breaks the verification
        # (independent review of 2026-11-18, A-03)
        "labels": {"reference_standard": card["labels"].get("reference_standard")},
        "acceptance": card.get("acceptance"),
    }
    if "localizer" in imp:        # whole-head crops: the joint template and the localizer config
        out["import"]["localizer"] = imp["localizer"]
    return out


def write_provenance(dest: Path, card: dict[str, Any]) -> None:
    (dest / PROVENANCE_FILE).write_text(json.dumps(core(card), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                                        encoding="utf-8")
