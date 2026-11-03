#!/usr/bin/env python3
"""Refuse to commit files that must never enter the repository.

Used as a pre-commit hook (``.pre-commit-config.yaml``) and callable by hand:

    python3 scripts/guard_private_files.py path [path ...]

Blocked:
  * meshes, volumes, DICOM, archives and model weights - except small synthetic
    fixtures under a package's ``tests/data/``;
  * the clinic's identifier tables (``ids.csv``, ``*_private.csv``,
    ``*mapping*.csv``, ``test_patients.txt``);
  * CSV/TSV files whose header names a person (name, surname, birth date, phone).

Exit status 1 with one line per offending file; 0 when everything is allowed.
"""
from __future__ import annotations

import fnmatch
import re
import sys
from pathlib import Path, PurePosixPath

BLOCKED_SUFFIXES = {
    ".stl", ".ply", ".obj", ".nii", ".nii.gz", ".dcm", ".npz", ".zip",
    ".pt", ".pth", ".ckpt", ".safetensors", ".h5", ".dicom",
}
BLOCKED_NAMES = ("ids.csv", "*_private.csv", "*mapping*.csv", "test_patients.txt")
FIXTURE_DIR_PARTS = ("tests", "data")
PERSON_COLUMNS = re.compile(
    r"\b(patient[_ ]?name|surname|last[_ ]?name|first[_ ]?name|birth|dob|phone|"
    r"прізвище|ім'?я|дата[_ ]народження|телефон)\b",
    re.IGNORECASE,
)


def suffixes(path: PurePosixPath) -> set[str]:
    name = path.name.lower()
    out = set()
    for suf in BLOCKED_SUFFIXES:
        if name.endswith(suf):
            out.add(suf)
    return out


def is_fixture(path: PurePosixPath) -> bool:
    parts = path.parts
    for i in range(len(parts) - 1):
        if parts[i : i + 2] == FIXTURE_DIR_PARTS:
            return True
    return False


def check(path_str: str, read_header=True) -> str | None:
    """Return a reason when *path_str* must not be committed, else None."""
    path = PurePosixPath(path_str.replace("\\", "/"))
    name = path.name
    for pattern in BLOCKED_NAMES:
        if fnmatch.fnmatch(name.lower(), pattern):
            return f"{path}: identifier table ({pattern}) never enters the repository"
    hit = suffixes(path)
    if hit and not is_fixture(path):
        return f"{path}: {sorted(hit)[0]} files (data, meshes, volumes, archives, weights) stay outside git"
    if read_header and name.lower().endswith((".csv", ".tsv")):
        try:
            with open(path_str, encoding="utf-8", errors="replace") as fh:
                header = fh.readline()
        except OSError:
            return None
        if PERSON_COLUMNS.search(header):
            return f"{path}: CSV header names a person ({PERSON_COLUMNS.search(header).group(0)!r})"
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
