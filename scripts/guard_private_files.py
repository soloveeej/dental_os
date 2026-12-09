#!/usr/bin/env python3
"""Refuse to commit files that must never enter the repository.

Used as a pre-commit hook (``.pre-commit-config.yaml``) and callable by hand:

    python3 scripts/guard_private_files.py path [path ...]

Blocked:
  * meshes, volumes, DICOM and model weights - by their name, and a PLY or an ASCII STL by its
    content whatever its name - except small synthetic fixtures under a package's ``tests/data/``;
  * archives (zip, tar, gz, bz2, xz, 7z, rar, zst, lz4, and ``.skill`` - the zip a Claude skill is installed
    from) wherever they lie: what an archive holds is not checked here. A gzipped NIfTI volume (``.nii.gz``) is a
    volume, and its content is read;
  * a face scan's surface - a file in dental-face's own surface format, known by its header
    whatever its name and wherever it lies, the header as written or touched (bytes before it,
    comment lines, other spaces or line ends, gzipped) - except the synthetic head's three
    surfaces, each at its own path with its own sha256, written in this guard
    (``SYNTHETIC_FACE_SURFACES``: a parametric surface, not a person's face;
    ``tests/test_face_surfaces.py`` makes the head again and compares). A face is a biometric
    identifier that is never de-identified (dental-case brief, section 10; PLT-SEC-03);
  * raster images (PNG, JPEG, TIFF, BMP: X-ray exports and photos) - except
    fixtures under ``tests/data/`` and figures under ``docs/img/``; one recorded exception
    (the user's decision of 17.11.2026): the synthetic key images of the dental-tmj-mri examples,
    ``packages/dental-tmj-mri/examples/images/<sha256 of the pixels>.png``, which the package
    generates and its tests compare with the generated ones;
  * anything inside ``ceph_pending/`` (de-identified copies not yet checked for
    burned-in text) or ``ceph_unzip/`` (the originals of a zip case while dentalceph import
    reads them, ceph audit P3-06);
  * the clinic's identifier tables (``ids.csv``, ``*_private.csv``,
    ``*mapping*.csv``, ``pairs.csv``, ``*_pairs.csv``, ``test_patients.txt``);
  * CSV/TSV files whose header names a person (name, surname, birth date, phone);
  * text files holding the name of a real scan export (dental-seg audit P0-01, a first step of
    NFR-07): a card number with a scan time (``<card>_<YYYYMMDDhhmmss>``, refused in any form),
    a name or initials with a scan time (``<name>_<YYYYMMDDhhmmss>``) and a card number with a
    date (``<card>/<YYYY-MM-DD>``). Synthetic examples in code, tests and documents use a word
    prefix and a year 2090-2099, which no real export carries (``demo_20900101000000_UpperJaw.stl``).
    The report names the file, the kind and the line numbers - never the text itself.

Not caught: a surname or a card number alone, a date alone, names in other layouts; a face scan
in another format than dental-face's own (a scanner's raw OBJ, STL or PLY: a mesh like any other -
refused outside ``tests/data/``, and not told from a synthetic fixture inside it); a binary STL or
an OBJ under a name that is no mesh's (their content has no mark the guard can rely on). The rules
look at the files as they are; git history is not rewritten here.

Exit status 1 with one line per offending file; 0 when everything is allowed.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import re
import sys
from pathlib import Path, PurePosixPath

BLOCKED_SUFFIXES = {
    ".stl", ".ply", ".obj", ".nii", ".nii.gz", ".dcm", ".npz", ".zip",
    ".pt", ".pth", ".ckpt", ".safetensors", ".h5", ".dicom",
}
# archives are refused wherever they lie - the guard does not look into them (the re-check of platform phase 4,
# RC4-09: a face surface in a .ply.gz or a .tar passed); a gzipped NIfTI volume is a volume, its content is read
# a .skill file is a zip of a skill folder (docs/architecture.md, Skills): its sources lie in skills/<name>/ instead
ARCHIVE_SUFFIXES = (".zip", ".tar", ".tgz", ".tbz2", ".txz", ".gz", ".bz2", ".xz", ".7z", ".rar", ".zst", ".lz4",
                    ".skill")
VOLUME_GZ = ".nii.gz"
HEAD_BYTES = 4096
# HEIC/HEIF (phones) and WebP: formats the photo module accepts (photo audit 17.11.2026, P3-04)
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".heic", ".heif", ".webp"}
BLOCKED_NAMES = ("ids.csv", "*_private.csv", "*mapping*.csv", "pairs.csv", "*_pairs.csv", "test_patients.txt")
BLOCKED_DIRS = ("ceph_pending", "ceph_unzip")
FIXTURE_DIR_PARTS = ("tests", "data")
FIGURE_DIR_PARTS = ("docs", "img")
# The recorded exception (docs/architecture.md, Data and weights): generated synthetic key images.
SYNTHETIC_EXAMPLE_IMAGE = re.compile(r"packages/dental-tmj-mri/examples/images/[0-9a-f]{64}\.png")
PERSON_COLUMNS = re.compile(
    r"\b(patient[_ ]?name|surname|last[_ ]?name|first[_ ]?name|birth|dob|phone|"
    r"прізвище|ім'?я|дата[_ ]народження|телефон)\b",
    re.IGNORECASE,
)
# Contents: names of real scan exports. A year in SYNTHETIC_YEARS marks a synthetic example.
SYNTHETIC_YEARS = range(2090, 2100)
_SCAN_TIME = (r"(?P<year>(?:19|20)\d{2})(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])"
              r"(?:[01]\d|2[0-3])[0-5]\d[0-5]\d(?!\d)")
_DATE = r"(?P<year>(?:19|20)\d{2})-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?!\d)"
CONTENT_RULES = (  # (what it is, pattern, a synthetic year lets it pass and web links are left out)
    ("a card number with a scan time", re.compile(r"[0-9]{3,}_[0-9]{14}"), False),
    ("a name or initials with a scan time", re.compile(r"(?:[^\W_]|\.)_" + _SCAN_TIME), True),
    ("a card number with a date", re.compile(r"(?<!\d)\d{3,}[/_]" + _DATE), True),
)
_WEB_LINK = re.compile(r"https?://\S+")     # an EUR-Lex link holds /<number>/<date>/: a law, not a card
CONTENT_MAX_BYTES = 10_000_000
# dental-face's own surface file (its meshio.OWN_HEADER; tests/test_face_surfaces.py holds the two together)
FACE_SURFACE_HEADER = re.compile(rb"ply\nformat binary_little_endian 1\.0\nelement vertex [1-9][0-9]{0,9}\n"
                                 rb"property double x\nproperty double y\nproperty double z\n"
                                 rb"element face [1-9][0-9]{0,9}\nproperty list uchar int vertex_indices\nend_header\n")
ROOT = Path(__file__).resolve().parents[1]
FACE_FIXTURE_INDEX = "packages/dental-case/tests/data/modules/fixtures.json"
# The only face surfaces git holds: the synthetic head's (`dentalface phantom --step 6 --case-id SYNTHPT1`), each by
# its path and its sha256 - written here, not read from a list. A surface let through because a list names it would
# pass together with its own new line in that list, in one commit (the review of platform phase 4, R4-15): a new
# synthetic surface needs a change of this guard, which a person reads. tests/test_face_surfaces.py makes the head
# again and holds these lines, the fixtures index and the files to one another.
SYNTHETIC_FACE_SURFACES = {
    "packages/dental-case/tests/data/modules/dental-face/rest/face.ply":
        "a7c32e6a36f1d62420734b01915349f897da6dd43014ca6e1396047a36e22219",
    "packages/dental-case/tests/data/modules/dental-face/retractor/face.ply":
        "5c97cf1cfbc4b07158ee10c881bf0fe3e7bb62922c65e1523196d6390a123be7",
    "packages/dental-case/tests/data/modules/dental-face/smile/face.ply":
        "b773689145dfbf7a7ac9d6508deb71b348271812f59d40da01ed7ec288ad524b",
}


# the same header line by line, as a file touched by hand may hold it (`is_face_head`)
FACE_HEADER_LINES = (rb"ply", rb"format binary_little_endian 1\.0", rb"element vertex [1-9][0-9]{0,9}",
                     rb"property double x", rb"property double y", rb"property double z",
                     rb"element face [1-9][0-9]{0,9}", rb"property list uchar int vertex_indices", rb"end_header")


def file_head(path_str: str) -> bytes:
    """The first bytes of a file - of its content when it is gzipped (a `.gz`, whatever else its name says)."""
    try:
        with open(path_str, "rb") as fh:
            head = fh.read(HEAD_BYTES)
        if head[:2] == b"\x1f\x8b":
            import gzip

            with gzip.open(path_str, "rb") as fh:
                return fh.read(HEAD_BYTES)
        return head
    except (OSError, EOFError, ValueError):
        return b""


def is_face_head(head: bytes) -> bool:
    """Whether *head* - a file's first bytes - holds dental-face's surface header: as dental-face writes it
    (`FACE_SURFACE_HEADER`), or touched by hand - bytes before it, comment lines, other spaces or line ends (the
    re-check of platform phase 4, RC4-09: a surface with one comment line or one byte before its header passed)."""
    if FACE_SURFACE_HEADER.match(head):
        return True
    at = head.find(b"ply")
    while at != -1:
        lines = []
        for raw in head[at:].split(b"\n"):
            line = b" ".join(raw.split())
            if not line or line.startswith((b"comment", b"obj_info")):
                continue
            lines.append(line)
            if len(lines) == len(FACE_HEADER_LINES):
                break
        if len(lines) == len(FACE_HEADER_LINES) and all(
                re.fullmatch(rx, line) for rx, line in zip(FACE_HEADER_LINES, lines)):
            return True
        at = head.find(b"ply", at + 1)
    return False


def is_mesh_content(head: bytes) -> bool:
    """A PLY or an ASCII STL by its content, whatever the file's name."""
    bare = head.lstrip()
    return bare[:4] in (b"ply\n", b"ply\r") or (bare[:6].lower() == b"solid " and b"facet" in bare)


def check_face_surface(path_str: str, root: Path = ROOT) -> str | None:
    """A reason when the file *path_str* is a face scan's surface that is not one of the synthetic head's: let
    through only at its own path under *root* (the repository) and with its own sha256."""
    if not is_face_head(file_head(path_str)):
        return None
    try:
        with open(path_str, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None
    try:
        where = Path(path_str).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        where = None
    if where is not None and SYNTHETIC_FACE_SURFACES.get(where) == digest:
        return None
    return (f"{PurePosixPath(path_str.replace(chr(92), '/'))}: a face scan's surface (dental-face's own file) - a "
            f"face is a biometric identifier and never enters git; only the synthetic head's three surfaces are "
            f"fixtures, each at its own path with its own sha256 (SYNTHETIC_FACE_SURFACES in this guard)")


def content_findings(text: str) -> list[tuple[int, str]]:
    """(line number, kind) for every line of *text* that holds the name of a real scan export."""
    out = []
    for no, line in enumerate(text.splitlines(), start=1):
        bare = _WEB_LINK.sub(" ", line)
        for kind, rx, synthetic_ok in CONTENT_RULES:
            hits = rx.finditer(bare if synthetic_ok else line)
            if any(not (synthetic_ok and int(m.group("year")) in SYNTHETIC_YEARS) for m in hits):
                out.append((no, kind))
                break
    return out


def check_contents(path_str: str) -> str | None:
    """A reason when the text file *path_str* holds the name of a real scan export, else None."""
    try:
        with open(path_str, "rb") as fh:
            data = fh.read(CONTENT_MAX_BYTES)
    except OSError:
        return None
    if b"\0" in data[:8192]:          # binary: meshes, volumes and images are refused by name above
        return None
    found = content_findings(data.decode("utf-8", errors="replace"))
    if not found:
        return None
    kinds = sorted({k for _, k in found})
    lines = ", ".join(str(n) for n, _ in found[:5]) + (" …" if len(found) > 5 else "")
    return (f"{PurePosixPath(path_str.replace(chr(92), '/'))}: {'; '.join(kinds)} (line {lines}) - names of real "
            f"exports never enter git; synthetic examples use a word prefix and a year 2090-2099 "
            f"(demo_20900101000000_UpperJaw.stl)")


def suffixes(path: PurePosixPath) -> set[str]:
    name = path.name.lower()
    out = set()
    for suf in BLOCKED_SUFFIXES:
        if name.endswith(suf):
            out.add(suf)
    return out


def _under(path: PurePosixPath, pair: tuple[str, str]) -> bool:
    parts = path.parts
    return any(parts[i : i + 2] == pair for i in range(len(parts) - 1))


def is_fixture(path: PurePosixPath) -> bool:
    return _under(path, FIXTURE_DIR_PARTS)


def is_figure(path: PurePosixPath) -> bool:
    return _under(path, FIGURE_DIR_PARTS)


def check(path_str: str, read_header=True, read_contents=True) -> str | None:
    """Return a reason when *path_str* must not be committed, else None."""
    path = PurePosixPath(path_str.replace("\\", "/"))
    name = path.name
    for pattern in BLOCKED_NAMES:
        if fnmatch.fnmatch(name.lower(), pattern):
            return f"{path}: identifier table ({pattern}) never enters the repository"
    for part in path.parts[:-1]:
        if part.lower() in BLOCKED_DIRS:
            return f"{path}: {part}/ holds copies not yet checked for burned-in text - never in git"
    if read_contents:
        face = check_face_surface(path_str)
        if face:
            return face
    lowered = name.lower()
    if lowered.endswith(ARCHIVE_SUFFIXES) and not lowered.endswith(VOLUME_GZ):
        return (f"{path}: an archive - what it holds is not checked here, so archives never enter git, not as "
                f"fixtures either")
    hit = suffixes(path)
    if hit and not is_fixture(path):
        return f"{path}: {sorted(hit)[0]} files (data, meshes, volumes, archives, weights) stay outside git"
    if read_contents and not is_fixture(path) and is_mesh_content(file_head(path_str)):
        return f"{path}: a mesh (PLY or STL by its content, whatever its name) - meshes stay outside git"
    image = path.suffix.lower()
    if image in IMAGE_SUFFIXES and not (is_fixture(path) or is_figure(path)
                                        or SYNTHETIC_EXAMPLE_IMAGE.fullmatch(str(path))):
        return (f"{path}: {image} images (X-ray exports, photos) stay outside git - synthetic fixtures go to "
                f"tests/data/, figures to docs/img/")
    if read_header and name.lower().endswith((".csv", ".tsv")):
        try:
            with open(path_str, encoding="utf-8", errors="replace") as fh:
                header = fh.readline()
        except OSError:
            return None
        if PERSON_COLUMNS.search(header):
            return f"{path}: CSV header names a person ({PERSON_COLUMNS.search(header).group(0)!r})"
    if read_contents:
        return check_contents(path_str)
    return None


def main(argv: list[str]) -> int:
    problems = [p for p in (check(a) for a in argv) if p]
    for p in problems:
        print(f"BLOCKED  {p}", file=sys.stderr)
    if problems:
        print(
            f"{len(problems)} file(s) refused. Keep data under $DENTAL_OS_DATA (see docs/architecture.md).",
            file=sys.stderr,
        )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
