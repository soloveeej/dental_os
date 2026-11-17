"""The mutation set of the module (``tests/mutation``; audit of 2026-11-18, step 7) agrees with
the source and with its journal.

Held here, in seconds: every break of the set still applies to exactly one place of the source;
every safeguard has a line in the journal about the present content of its file; every one is
caught, or is marked open with its reason and is still not caught. The breaks themselves are run
by ``tests/mutation/run.py`` (minutes for one file, hours for the whole set), which leaves this
file out: with a break applied it fails by construction.

When it fails after a change of the source:  uv run python packages/dental-tmj-mri/tests/mutation/run.py --stale
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
RERUN = "uv run python packages/dental-tmj-mri/tests/mutation/run.py --stale"


def _runner():
    spec = importlib.util.spec_from_file_location("tmjmri_mutation_run", HERE / "mutation" / "run.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = _runner()


# ------------------------------------------------------------------ the set and the source
def test_every_break_applies_to_exactly_one_place_of_the_source():
    """A changed line of a safeguard must change its entry: an entry whose old text is gone, or
    occurs twice, or whose break does not compile, stops the suite here."""
    assert M.problems(M.load()) == []


def test_retired_breaks_are_named_and_not_in_the_set():
    live = {s["id"] for s in M.load()}
    retired = M.load("retired")
    assert retired and all({"id", "origin", "what", "file", "found"} <= set(r) for r in retired)
    assert not live & {r["id"] for r in retired}
    assert len({r["id"] for r in retired}) == len(retired)


# ------------------------------------------------------------------ the set and its journal
def test_the_journal_holds_every_safeguard_for_the_present_source():
    """Caught N of N: every safeguard not marked open is caught by a named test, and the line
    that says so was written for this break and this content of its file."""
    safeguards = M.load()
    rows, _ = M.read_journal()
    wrong = {s["id"]: M.status_of(s, rows.get(s["id"])) for s in safeguards
             if M.status_of(s, rows.get(s["id"])) != M.expected(s)}
    assert not wrong, f"{len(wrong)} of {len(safeguards)} not held by the journal - run: {RERUN}\n{wrong}"
    for s in safeguards:
        row = rows[s["id"]]
        if not s.get("open"):
            assert row["by"] and not str(row["by"]).startswith(M.SELF_TEST), (s["id"], row)
    assert not set(rows) - {s["id"] for s in safeguards}, "lines of the journal about breaks that are not in the set"


def test_the_summary_of_the_journal_is_what_its_lines_say():
    safeguards = M.load()
    rows, summary = M.read_journal()
    assert summary is not None
    counts = M.counts(safeguards, rows)
    assert {k: summary[k] for k in counts} == counts
    assert counts["not_caught"] == counts["error"] == counts["not_run"] == 0
    assert counts["caught"] + counts["open"] == counts["of"] == len(safeguards)
    assert counts["open"] == sum(1 for s in safeguards if s.get("open"))


# ------------------------------------------------------------------ the rules of the runner itself
def _entry(**over):
    return {"id": "x1", "origin": "test", "what": "w", "file": "src/a.py", "old": "return 1", "new": "return 2",
            "tests": []} | over


def _tree(tmp_path, text="def f():\n    return 1\n"):
    (tmp_path / "src").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "a.py").write_text(text, encoding="utf-8")
    return tmp_path


def test_the_set_refuses_a_break_that_proves_nothing(tmp_path):
    pkg = _tree(tmp_path)
    assert M.problems([_entry()], pkg) == []
    assert "occurs 0 times" in M.problems([_entry(old="return 3")], pkg)[0]
    assert "occurs 2 times" in M.problems([_entry(old="\n")], pkg)[0]
    assert "changes nothing" in M.problems([_entry(new="return 1")], pkg)[0]
    assert "syntax error" in M.problems([_entry(new="return (")], pkg)[0]            # every test would fail with it
    assert "does not exist" in M.problems([_entry(file="src/b.py")], pkg)[0]
    assert "id used twice" in M.problems([_entry(), _entry()], pkg)[0]
    assert "no tests" in M.problems([{k: v for k, v in _entry().items() if k != "tests"}], pkg)[0]
    assert "without the reason" in M.problems([_entry(open=" ")], pkg)[0]


def test_a_line_of_the_journal_speaks_only_about_its_break_and_its_file(tmp_path):
    pkg = _tree(tmp_path)
    s = _entry()
    row = {"id": "x1", "key": M.key(s), "source": M.source_digest(pkg / s["file"]), "status": "caught", "by": "t::a"}
    assert M.status_of(s, row, pkg) == "caught" and M.status_of(s, None, pkg) == "not_run"
    assert M.status_of(_entry(new="return 3"), row, pkg) == "not_run"               # another break
    assert M.status_of(s, {**row, "status": "stale"}, pkg) == "not_run"
    (pkg / s["file"]).write_text("def f():\n    return 1  # changed\n", encoding="utf-8")
    assert M.status_of(s, row, pkg) == "not_run"                                    # another content of the file
    assert M.counts([s], {"x1": row}, pkg) == {"caught": 0, "open": 0, "not_caught": 0, "error": 0, "not_run": 1,
                                               "of": 1}


def test_only_a_failing_test_counts_as_caught(tmp_path, monkeypatch):
    """The verdict of one break: a hint counts only when a test fails with it (exit 1) - a hint
    that names no test (exit 4, 5) proves nothing and the whole suite decides; the file is put
    back whatever happens; an open safeguard that is not caught stays open."""
    copy = _tree(tmp_path / "copy0" / "packages" / "pkg")
    path = copy / "src" / "a.py"
    before = path.read_text(encoding="utf-8")
    calls = []

    def scripted(results):
        it = iter(results)

        def fake(c, python, targets):
            assert path.read_text(encoding="utf-8") != before                      # the break is applied
            calls.append(targets)
            return next(it)
        monkeypatch.setattr(M, "_pytest", fake)

    s = _entry(tests=["tests/t.py"])
    scripted([(1, "tests/t.py::test_a")])
    row = M.run_one(s, copy, "python", [["tests/t.py"]])
    assert (row["status"], row["by"]) == ("caught", "tests/t.py::test_a") and path.read_text(encoding="utf-8") == before
    assert row["key"] == M.key(s) and row["source"] == M.source_digest(path)

    calls.clear()
    scripted([(4, None), (5, None), (0, None)])                                     # stale hints, then the suite passes
    row = M.run_one(s, copy, "python", [["tests/gone.py::t"], ["tests/t.py"]])
    assert row["status"] == "not_caught" and calls[-1] == ["tests"] and len(calls) == 3

    scripted([(0, None), (1, "tests/u.py::test_b")])                                # the hint passes, the suite fails
    assert M.run_one(s, copy, "python", [["tests/t.py"]])["by"] == "tests/u.py::test_b"
    scripted([(2, None)])                                                           # the suite cannot be collected
    assert M.run_one(s, copy, "python", [])["status"] == "caught"
    scripted([(-1, None)])
    assert M.run_one(s, copy, "python", []) | {"key": 0, "source": 0} == {
        "id": "x1", "key": 0, "source": 0, "status": "error", "by": "timeout"}
    scripted([(0, None)])
    assert M.run_one(_entry(open="waits for a decision"), copy, "python", [])["status"] == "open"

    def broken(c, python, targets):
        raise RuntimeError("interrupted")
    monkeypatch.setattr(M, "_pytest", broken)
    try:
        M.run_one(s, copy, "python", [])
    except RuntimeError:
        pass
    assert path.read_text(encoding="utf-8") == before
