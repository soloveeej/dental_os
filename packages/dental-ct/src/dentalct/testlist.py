"""The held-out test list (S-INT of phase 4): one reader for ``dentalct import-dataset --test-list`` and the pod script.

A list is a text file of case IDs separated by white space (spaces, tabs, line ends, CRLF included); a byte-order mark
at its start is dropped (``utf-8-sig``).  The pod script counts the IDs with this reader before anything is installed,
so a list the import would read as empty (a byte-order mark alone, say) never passes the product gate (review of stage
5 of the dental-ct audit of 17.11.2026, recheck R2).  Standard library only, and no import of the rest of ``dentalct``:
the pod runs it with a bare Python.

    python3 -I src/dentalct/testlist.py count <file>    # prints the number of IDs; exit 2 if the file is not UTF-8
"""
from __future__ import annotations

import sys
from pathlib import Path


class TestListError(ValueError):
    __test__ = False        # not a test class (pytest collects names that start with "Test")


def read_test_list(path) -> list[str]:
    """The case IDs of a test-list file, in file order (duplicates kept: the split counts each case once)."""
    try:
        return Path(path).read_text(encoding="utf-8-sig").split()
    except UnicodeDecodeError:
        raise TestListError("the test list is not UTF-8 text (saved as UTF-16 or another encoding?): save it as "
                            "UTF-8, one case ID per line") from None


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] != "count":  # numeric: the command line's three words
        print("usage: testlist.py count <file>", file=sys.stderr)
        return 2
    try:
        print(len(read_test_list(argv[2])))
    except (OSError, TestListError) as exc:
        print(f"[test list] {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
