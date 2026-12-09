#!/usr/bin/env bash
# The checks of packages/dental-tmj-mri, one name per check. Run from anywhere inside the clone.
#   env        build the environment (pinned dcm2niix; Playwright of the system's version)
#   tests      the package's tests            (extra arguments go to pytest)
#   root       the repository's own tests
#   gate       rules-check, uv lock --check, the privacy guard on the package's files
#   guard      the privacy guard on the files that are staged, changed or new
#   stale      the breaks whose journal line is stale
#   only ID..  the named breaks
#   mutation   the whole mutation set (long: about an hour on two cores)
set -u
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "not inside a git clone"; exit 2; }
cd "$ROOT"; PKG=packages/dental-tmj-mri
quiet() { grep -v UV_NATIVE_TLS; }
need_env() { [ -x .venv/bin/python ] || { echo "no .venv: run '$0 env' first"; exit 2; }; }
cmd=${1:-}; [ $# -gt 0 ] && shift
case "$cmd" in
  env)
    uv sync --all-packages --python 3.11 --extra data 2>&1 | quiet | tail -n 3
    V=$(python3 -c "import importlib.metadata as m; print(m.version('playwright'))" 2>/dev/null || true)
    if [ -n "$V" ]; then uv pip install -q "playwright==$V" 2>&1 | quiet | tail -n 2; else echo "no system Playwright: the browser tests will skip"; fi
    .venv/bin/python --version
    for t in dcm2niix; do [ -x .venv/bin/$t ] && echo "$t: $(.venv/bin/$t --version 2>&1 | tail -n 1)" || echo "$t: MISSING in .venv (its tests will skip)"; done
    for t in tesseract node; do command -v $t >/dev/null && echo "$t: $(command -v $t)" || echo "$t: MISSING on PATH"; done
    .venv/bin/python -c "import playwright" 2>/dev/null && echo "playwright: importable" || echo "playwright: MISSING (browser tests skip)"
    ;;
  tests)   need_env; uv run --no-sync pytest $PKG/tests -q -p no:cacheprovider -rs "$@" 2>&1 | quiet | tail -n 25 ;;
  root)    need_env; uv run --no-sync pytest tests -q -p no:cacheprovider -rs "$@" 2>&1 | quiet | tail -n 8 ;;
  gate)
    need_env; rc=0
    uv run --no-sync tmjmri rules-check 2>&1 | quiet | tail -n 4 || rc=1
    uv lock --check 2>&1 | quiet | tail -n 2; [ "${PIPESTATUS[0]}" = 0 ] || rc=1
    python3 scripts/guard_private_files.py $(git ls-files $PKG); g=$?; echo "privacy guard on the package: exit $g"; [ $g = 0 ] || rc=1
    exit $rc ;;
  guard)
    files=$( { git diff --cached --name-only --diff-filter=d; git ls-files -mo --exclude-standard; } | sort -u )
    [ -z "$files" ] && { echo "nothing staged, changed or new"; exit 0; }
    python3 scripts/guard_private_files.py $files; g=$?; echo "privacy guard on $(echo "$files" | wc -l | tr -d ' ') files: exit $g"; exit $g ;;
  stale)    need_env; TMPDIR=${TMPDIR:-/tmp} uv run --no-sync python $PKG/tests/mutation/run.py --stale "$@" 2>&1 | quiet | tail -n 15 ;;
  only)     need_env; TMPDIR=${TMPDIR:-/tmp} uv run --no-sync python $PKG/tests/mutation/run.py --only "$@" 2>&1 | quiet | tail -n 15 ;;
  mutation) need_env; TMPDIR=${TMPDIR:-/tmp} uv run --no-sync python $PKG/tests/mutation/run.py --jobs 2 "$@" 2>&1 | quiet | tail -n 15 ;;
  *) sed -n '2,11p' "$0"; exit 2 ;;
esac
