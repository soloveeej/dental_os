"""Run the deliberate breaks of ``safeguards.py``: one safeguard removed at a time, in a copy of the
package, never in the working tree. A safeguard is held when at least one test fails with its
break applied.

    python tests/mutation/run.py                      # every safeguard; writes tests/mutation/journal.jsonl
    python tests/mutation/run.py --stale              # those the journal does not hold for the present source
    python tests/mutation/run.py --only P11 adr22-07  # some of them; their lines of the journal are replaced
    python tests/mutation/run.py --origin audit       # the entries whose origin holds the text
    python tests/mutation/run.py --jobs 2             # copies working in parallel (default: 2)
    python tests/mutation/run.py --cold               # ignore the hints: the whole suite for each break

Run it with the interpreter that runs the tests (``uv run python ...`` from the repository root).

For each break the hinted tests are tried first (the test that caught it in the journal, then
the entry's ``tests``); only when they pass is the whole suite run. Before any break the whole
suite must pass on the untouched copy (``--no-baseline`` skips this, for a tree whose suite was
just run). ``tests/test_mutation_set.py`` is left out of every run: it compares the source with
the journal, so it fails with any break by construction and proves nothing about a safeguard.

A line of the journal speaks about one break of one source file as it was: ``key`` binds it to
the break, ``source`` to the content of the file. When either changes the line is stale and the
break must be run again. Exit 0 only when every chosen safeguard that is not marked ``open`` is
caught and every ``open`` one is still not caught.

The copy is a clean git checkout of its own (the package reads its git state for data cards).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as _dt
import hashlib
import importlib.util
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PKG = HERE.parent.parent
JOURNAL = HERE / "journal.jsonl"
SELF_TEST = "tests/test_mutation_set.py"
SUITE_TIMEOUT_S = 1800
FIELDS = ("id", "origin", "what", "file", "old", "new", "tests")


def load(name: str = "safeguards") -> list[dict[str, Any]]:
    spec = importlib.util.spec_from_file_location(f"tmjmri_mutation_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return list(getattr(mod, name.upper()))


def key(s: dict[str, Any]) -> str:
    """What a line of the journal is bound to: the break itself."""
    return hashlib.sha256("\0".join((s["file"], s["old"], s["new"])).encode("utf-8")).hexdigest()[:16]


def source_digest(path: Path) -> str:
    """... and the content of the file it breaks."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def problems(safeguards: list[dict[str, Any]], pkg: Path = PKG) -> list[str]:
    """Why the set cannot be run as it is: an id used twice, a file that is gone, an old text that
    does not occur exactly once, a break that changes nothing or that only breaks the syntax."""
    out, seen = [], set()
    for s in safeguards:
        sid = s.get("id", "?")
        if sid in seen:
            out.append(f"{sid}: id used twice")
        seen.add(sid)
        missing = [k for k in FIELDS if k not in s]
        if missing:
            out.append(f"{sid}: no {', '.join(missing)}")
            continue
        path = pkg / s["file"]
        if not path.is_file():
            out.append(f"{sid}: {s['file']} does not exist")
            continue
        text = path.read_text(encoding="utf-8")
        n = text.count(s["old"])
        if n != 1:
            out.append(f"{sid}: the old text occurs {n} times in {s['file']} (must be once)")
        elif s["old"] == s["new"]:
            out.append(f"{sid}: the break changes nothing")
        elif path.suffix == ".py":
            try:
                compile(text.replace(s["old"], s["new"]), str(path), "exec")
            except SyntaxError as exc:
                out.append(f"{sid}: the break is a syntax error ({exc.msg}, line {exc.lineno})")
        if "open" in s and not str(s["open"]).strip():
            out.append(f"{sid}: marked open without the reason")
    return out


def read_journal(path: Path = JOURNAL) -> tuple[dict[str, dict[str, Any]], dict[str, Any] | None]:
    rows, summary = {}, None
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if "summary" in r:
                    summary = r["summary"]
                else:
                    rows[r["id"]] = r
    return rows, summary


def status_of(s: dict[str, Any], row: dict[str, Any] | None, pkg: Path = PKG) -> str:
    """What the journal says about a safeguard for the source as it is now: ``caught``, ``open``
    (not caught, and marked so with its reason), ``not_caught``, ``error`` or ``not_run`` (no line,
    or a line about another break or another content of the file)."""
    if row is None or row.get("key") != key(s) or row.get("source") != source_digest(pkg / s["file"]):
        return "not_run"
    return row["status"] if row.get("status") in ("caught", "open", "not_caught", "error") else "not_run"


def expected(s: dict[str, Any]) -> str:
    return "open" if s.get("open") else "caught"


def counts(safeguards: list[dict[str, Any]], rows: dict[str, dict[str, Any]], pkg: Path = PKG) -> dict[str, int]:
    out = dict.fromkeys(("caught", "open", "not_caught", "error", "not_run"), 0)
    for s in safeguards:
        out[status_of(s, rows.get(s["id"]), pkg)] += 1
    return out | {"of": len(safeguards)}


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=mutation", "-c", "user.email=mutation@example.invalid",
                    "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
                   check=True, capture_output=True, text=True)


def make_copy(root: Path) -> Path:
    """A copy of the package as it is now (caches left out), as a clean git checkout of its own."""
    dst = root / "packages" / PKG.name
    shutil.copytree(PKG, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.egg-info", ".venv",
                                                            "journal.jsonl.tmp"))
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A", "-f")
    _git(root, "commit", "-q", "-m", "copy for the mutation run")
    return dst


def _env(copy: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTEST_ADDOPTS", "PYTHONPATH")}
    env.update(PYTHONPATH=str(copy / "src"), PYTHONDONTWRITEBYTECODE="1")
    return env


def imports_the_copy(copy: Path, python: str) -> bool:
    """The tests of a copy must import the code of that copy, or no break would ever be seen."""
    r = subprocess.run([python, "-c", "import tmjmri, sys; sys.stdout.write(tmjmri.__file__)"], cwd=copy,
                       env=_env(copy), capture_output=True, text=True)
    return r.returncode == 0 and Path(r.stdout.strip()).resolve().is_relative_to(copy.resolve())


def _pytest(copy: Path, python: str, targets: list[str]) -> tuple[int, str | None]:
    root = copy.parents[1]
    try:
        r = subprocess.run([python, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "--no-header",
                            "-o", "addopts=", f"--basetemp={root.with_name(root.name + '-tmp')}",
                            f"--ignore={SELF_TEST}", *targets],
                           cwd=copy, env=_env(copy), capture_output=True, text=True, timeout=SUITE_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return -1, None
    first = next((line.split(" - ")[0].split(" ", 1)[1] for line in r.stdout.splitlines()
                  if line.startswith(("FAILED ", "ERROR "))), None)
    return r.returncode, first


def run_one(s: dict[str, Any], copy: Path, python: str, hints: list[list[str]]) -> dict[str, Any]:
    path = copy / s["file"]
    text = path.read_text(encoding="utf-8")
    row = {"id": s["id"], "key": key(s), "source": source_digest(path), "status": "not_caught", "by": None}
    path.write_text(text.replace(s["old"], s["new"]), encoding="utf-8")
    try:
        for targets in hints:                          # exit 1 = a test failed; a stale hint (4, 5) proves nothing
            code, first = _pytest(copy, python, targets)
            if code == 1 and first:
                row.update(status="caught", by=first)
                break
        else:
            code, first = _pytest(copy, python, ["tests"])
            if code in (1, 2):                         # 2: the suite cannot even be collected with the break
                row.update(status="caught", by=first or "collection")
            elif code != 0:
                row.update(status="error", by="timeout" if code == -1 else f"pytest exit {code}")
    finally:
        path.write_text(text, encoding="utf-8")
    if s.get("open") and row["status"] == "not_caught":
        row["status"] = "open"
    return row


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Remove one safeguard at a time; a test must fail.")
    ap.add_argument("--only", nargs="+", default=None, metavar="ID")
    ap.add_argument("--origin", default=None, help="only entries whose origin holds this text")
    ap.add_argument("--stale", action="store_true", help="only entries the journal does not hold as expected")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--cold", action="store_true", help="no hints: the whole suite for each break")
    ap.add_argument("--no-baseline", action="store_true")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--journal", default=str(JOURNAL))
    args = ap.parse_args(argv)

    safeguards = load()
    bad = problems(safeguards)
    if bad:
        print("the set cannot be run:\n  " + "\n  ".join(bad), file=sys.stderr)
        return 2
    journal_path = Path(args.journal)
    old_rows, _ = read_journal(journal_path)
    chosen = [s for s in safeguards if (args.only is None or s["id"] in args.only)
              and (args.origin is None or args.origin.lower() in s["origin"].lower())
              and (not args.stale or status_of(s, old_rows.get(s["id"])) != expected(s))]
    unknown = sorted(set(args.only or []) - {s["id"] for s in safeguards})
    if unknown:
        print(f"no such safeguard: {', '.join(unknown)}", file=sys.stderr)
        return 2
    if not chosen:
        c = counts(safeguards, old_rows)
        print(f"nothing to run: caught {c['caught']} of {c['of']}, open {c['open']}")
        return 0

    new_rows: dict[str, dict[str, Any]] = {}
    tmp = Path(tempfile.mkdtemp(prefix="tmjmri-mutation-"))
    try:
        copies = [make_copy(tmp / f"copy{i}") for i in range(max(1, min(args.jobs, len(chosen))))]
        if not imports_the_copy(copies[0], args.python):
            print("the tests of the copy do not import the code of the copy: nothing is run", file=sys.stderr)
            return 2
        if not args.no_baseline:
            t0 = time.time()
            code, first = _pytest(copies[0], args.python, ["tests"])
            if code != 0:
                print(f"the suite does not pass on the untouched copy (exit {code}, {first}): nothing is run",
                      file=sys.stderr)
                return 2
            print(f"  baseline  the suite passes on the untouched copy  [{time.time() - t0:.0f} s]", flush=True)
        free: queue.Queue = queue.Queue()
        for c in copies:
            free.put(c)
        written = threading.Lock()

        def work(s: dict[str, Any]) -> None:
            copy = free.get()
            t0 = time.time()
            try:
                hints: list[list[str]] = []
                if not args.cold:
                    by = str(old_rows.get(s["id"], {}).get("by") or "")
                    if "::" in by and not by.startswith(SELF_TEST):
                        hints.append([by])
                    if s["tests"] and [list(s["tests"])] != hints:
                        hints.append(list(s["tests"]))
                row = run_one(s, copy, args.python, hints)
            finally:
                free.put(copy)
            with written:                                # the journal is whole after every break
                new_rows[s["id"]] = row
                write_journal(journal_path, safeguards, {**old_rows, **new_rows}, argv)
            print(f"{row['status']:>10}  {s['id']:<9} {s['what'][:72]}  [{time.time() - t0:.0f} s]", flush=True)

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(copies)) as pool:
            list(pool.map(work, chosen))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    c = counts(safeguards, {**old_rows, **new_rows})
    wrong = [s["id"] for s in chosen if new_rows.get(s["id"], {}).get("status") != expected(s)]
    print(f"\ncaught {c['caught']} of {c['of']} (open {c['open']}, not caught {c['not_caught']}, "
          f"errors {c['error']}, not run {c['not_run']})")
    for sid in wrong:
        st = new_rows.get(sid, {}).get("status", "not_run")
        print(f"  {sid}: " + ("caught although marked open - remove the mark" if st == "caught" else st.upper()))
    return 1 if wrong else 0


def _package_sha256() -> str:
    """The digest the data cards carry (``tmjmri.datasets.provenance``), of the working tree."""
    sys.path.insert(0, str(PKG / "src"))
    try:
        from tmjmri.datasets.provenance import package_sha256
        return package_sha256()
    finally:
        sys.path.pop(0)


def write_journal(path: Path, safeguards: list[dict[str, Any]], rows: dict[str, dict[str, Any]],
                  argv: list[str] | None = None) -> None:
    """One line per safeguard that was ever run, in the order of the set, then the summary. A line
    that no longer speaks about the present source is kept as ``stale`` (its test is the first
    hint of the next run) and counts as not run."""
    lines = []
    for s in safeguards:
        row = rows.get(s["id"])
        if row is not None:
            if status_of(s, row) == "not_run":
                row = {**row, "status": "stale"}
            lines.append(json.dumps(row, ensure_ascii=False, sort_keys=True))
    summary = counts(safeguards, rows) | {
        "date_utc": _dt.datetime.now(_dt.timezone.utc).date().isoformat(),
        "python": ".".join(map(str, sys.version_info[:3])),
        "package_sha256": _package_sha256(),
        "last_command": "run.py " + " ".join(sys.argv[1:] if argv is None else argv)}
    lines.append(json.dumps({"summary": summary}, ensure_ascii=False, sort_keys=True))
    tmp_path = path.with_suffix(".jsonl.tmp")
    tmp_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp_path, path)


if __name__ == "__main__":
    sys.exit(main())
