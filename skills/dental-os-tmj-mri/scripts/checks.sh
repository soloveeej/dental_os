#!/usr/bin/env bash
# The checks of packages/dental-tmj-mri, one name per check. Run from anywhere inside the clone.
# A check prints the command it runs and the end of its output (nothing until the command ends),
# and exits with that command's own status. For the whole output run the printed command yourself.
# Status 0 says the command passed; tests it SKIPPED and tools `env` calls MISSING are named in
# the output, not in the status: read it.
#   env        build the environment (the lock as it stands, pinned dcm2niix, the system's Playwright)
#   tests      the package's tests            (extra arguments go to pytest)
#   root       the repository's own tests     (extra arguments go to pytest)
#   gate       rules-check, uv lock --check, the privacy guard on the package's files
#   guard      the privacy guard on the files that are staged, changed or new
#   stale      the breaks whose journal line is stale        } these three rewrite the tracked
#   only ID..  the named breaks                               } tests/mutation/journal.jsonl; a trial
#   mutation   the whole mutation set (25 to 60 min, 2 cores) } run: add --journal <file outside the clone>
#              One run at a time. Extra arguments go to run.py.
set -u
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "not inside a git clone"; exit 2; }
cd "$ROOT" || exit 2
PKG=packages/dental-tmj-mri
RUN=$PKG/tests/mutation/run.py
# drop uv's TLS notice and pytest's lines of dots
quiet() { grep -v -E -e 'UV_NATIVE_TLS' -e '^[.sxXFE]+ +\[ *[0-9]+%\]$'; }
need_env() { [ -x .venv/bin/python ] || { echo "no .venv: run '$0 env' first"; exit 2; }; }
# run <lines> <command...>: print the command and the last <lines> lines of its output; return ITS status
run() { local n=$1; shift; echo "\$ $*"; "$@" 2>&1 | quiet | tail -n "$n"; return "${PIPESTATUS[0]}"; }
# existing_files: the NUL-separated names on stdin that exist, into the array FILES
existing_files() { FILES=(); while IFS= read -r -d '' f; do [ -e "$f" ] && FILES+=("$f"); done; }

cmd=${1:-}; [ $# -gt 0 ] && shift
case "$cmd" in
  env)
    rc=0
    run 3 uv sync --all-packages --python 3.11 --extra data --locked || { rc=$?; echo "uv sync FAILED (exit $rc)"; }
    V=""
    for py in python3 /usr/bin/python3 /usr/local/bin/python3; do
      V=$("$py" -c "import importlib.metadata as m; print(m.version('playwright'))" 2>/dev/null) || V=""
      [ -n "$V" ] && break
    done
    if [ -n "$V" ]; then
      run 2 uv pip install -q "playwright==$V" || { rc=$?; echo "installing Playwright FAILED (exit $rc)"; }
    else
      echo "no system Playwright found: the browser tests will skip"
    fi
    .venv/bin/python --version || rc=1
    if [ -x .venv/bin/dcm2niix ]; then echo "dcm2niix: $(.venv/bin/dcm2niix --version 2>&1 | tail -n 1)"
    else echo "dcm2niix: MISSING in .venv (the tests that convert DICOM will skip)"; fi
    for t in tesseract node; do
      if command -v "$t" >/dev/null; then echo "$t: $(command -v "$t")"; else echo "$t: MISSING on PATH (the tests that need it will skip)"; fi
    done
    if .venv/bin/python -c "import playwright" 2>/dev/null; then echo "playwright: importable"
    else echo "playwright: MISSING (the browser tests will skip)"; fi
    exit $rc ;;
  tests) need_env; run 40 uv run --no-sync pytest $PKG/tests -q -p no:cacheprovider -rfEs "$@"; exit $? ;;
  root)  need_env; run 40 uv run --no-sync pytest tests -q -p no:cacheprovider -rfEs "$@"; exit $? ;;
  gate)
    need_env; rc=0
    run 4 uv run --no-sync tmjmri rules-check || { rc=1; echo "rules-check FAILED"; }
    run 2 uv lock --check || { rc=1; echo "uv lock --check FAILED"; }
    existing_files < <(git ls-files -z -- "$PKG")
    python3 scripts/guard_private_files.py "${FILES[@]}"; g=$?
    echo "privacy guard on the package (${#FILES[@]} files): exit $g"; [ $g = 0 ] || rc=1
    exit $rc ;;
  guard)
    existing_files < <( { git diff --cached --name-only -z --diff-filter=d; git ls-files -z -mo --exclude-standard; } | sort -zu )
    [ ${#FILES[@]} -eq 0 ] && { echo "nothing staged, changed or new"; exit 0; }
    python3 scripts/guard_private_files.py "${FILES[@]}"; g=$?
    echo "privacy guard on ${#FILES[@]} files: exit $g"; exit $g ;;
  stale)    need_env; TMPDIR=${TMPDIR:-/tmp} run 15 uv run --no-sync python $RUN --stale "$@"; exit $? ;;
  only)     [ $# -ge 1 ] || { echo "name at least one break: $0 only <id> [<id> ...]"; exit 2; }
            need_env; TMPDIR=${TMPDIR:-/tmp} run 15 uv run --no-sync python $RUN --only "$@"; exit $? ;;
  mutation) need_env; TMPDIR=${TMPDIR:-/tmp} run 15 uv run --no-sync python $RUN --jobs 2 "$@"; exit $? ;;
  *) sed -n '2,15p' "$0"; exit 2 ;;
esac
