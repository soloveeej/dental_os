#!/bin/bash
# The state of the platform «Цифровий пацієнт» (packages/dental-case, packages/dental-face, apps/patient-viewer)
# as the files of the clone say it. No fetch, no pull, no file of the tree changed (git is asked not to refresh its
# index, Python not to write its cache).
#
# usage: state.sh [--breakages]      run it anywhere inside the clone
#   --breakages   also start every breakage script that has a `--check` with it (some 10 s per script: the texts
#                 and their syntax only, nothing changed and no test run); a script without one is named, not started
# What it prints: git (branch, how far from origin/main AS LAST FETCHED, uncommitted files, stashes, worktrees),
# versions (case document, glossary, packages, lenses), where the state file says the work stands, the last
# decision, the gate records, the requests to the module chats, the environment the tests need, free disk.
# Exit status: 0 printed; 2 not inside a clone of dental_os or the package is not there.
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "not inside a git clone: cd into the clone of dental_os" >&2; exit 2; }
cd "$ROOT" || exit 2
P=packages/dental-case
[ -f "$P/docs/STATUS.md" ] || { echo "no $P/docs/STATUS.md in $ROOT: is this the dental_os clone, and is main checked out?" >&2; exit 2; }

echo "== git ($ROOT)"
echo "branch: $(git rev-parse --abbrev-ref HEAD)   HEAD: $(git log --oneline -1 | cut -c1-110)"
if git rev-parse -q --verify origin/main >/dev/null; then
  echo "origin/main as last fetched: $(git log --oneline -1 origin/main | cut -c1-90)"
  echo "ahead of it: $(git rev-list --count origin/main..HEAD)   behind it: $(git rev-list --count HEAD..origin/main)   (run 'git fetch origin' first for today's truth)"
else
  echo "origin/main: not known here (no remote fetched)"
fi
echo "uncommitted files: $(git --no-optional-locks status --short | wc -l)   stashes: $(git stash list | wc -l)   worktrees: $(git worktree list | wc -l)"
git --no-optional-locks status --short | head -15
[ "$(git rev-parse --abbrev-ref HEAD)" = main ] || echo "NOTE: the branch is not main - the platform's work is committed on main and pushed to it"

echo
echo "== versions"
echo "case document: $(sed -n 's/^SCHEMA_VERSION = //p' $P/src/dentalcase/vocab.py | tr -d '"')   glossary: $(sed -n 's/^version: //p' $P/src/dentalcase/glossary.yaml | head -1) ($(sed -n 's/^status: //p' $P/src/dentalcase/glossary.yaml | head -1))"
echo "dental-case $(sed -n 's/^version = //p' $P/pyproject.toml | tr -d '"')   dental-face $(sed -n 's/^version = //p' packages/dental-face/pyproject.toml | tr -d '"')"
for f in $P/src/dentalcase/lenses/*.yaml; do
  id=$(sed -n 's/^id: //p' "$f" | head -1); v=$(sed -n 's/^version: //p' "$f" | head -1)
  spec="$P/docs/lenses/$(basename "$f" .yaml).md"; [ -f "$spec" ] && s="spec $spec" || s="NO SPEC FILE"
  echo "lens $id $v: $(grep -c '^  - id: ' "$f") questions, $s"
done

echo
echo "== where the work stands ($P/docs/STATUS.md)"
grep -n '^## ' $P/docs/STATUS.md | sed 's/^/section at line /'
echo "-- the start of 'Next step':"
awk '/^## Next step/{p=1;next} p&&/^## /{exit} p' $P/docs/STATUS.md | sed -n '1,12p' | cut -c1-260
echo "-- the last lines of the session log:"
tail -n 4 $P/docs/STATUS.md | cut -c1-260

echo
echo "== decisions ($P/docs/decisions.md)"
echo "last decision: $(grep -o 'Д-[0-9]\+' $P/docs/decisions.md | sort -t- -k2 -n | tail -1)   last section: $(grep '^## ' $P/docs/decisions.md | tail -1 | cut -c1-150)"

echo
echo "== gate records ($P/docs/gates/)"
ls $P/docs/gates/ | tr '\n' ' '; echo
echo "lens specifications: $(ls $P/docs/lenses/ 2>/dev/null | tr '\n' ' ')"

echo
echo "== requests to the module chats (ЗК) named in the state file"
echo "highest: $(grep -o 'ЗК-[0-9]\+' $P/docs/STATUS.md | sort -t- -k2 -n | tail -1)   (which were sent: the state file says, section 'Next step')"

echo
echo "== breakage scripts"
for f in $P/scripts/breakages_*.py; do
  if [ "${1:-}" != "--breakages" ]; then echo "$(basename "$f")"
  elif ! grep -q '^CHECK = ' "$f"; then echo "$(basename "$f"): has no --check of its texts - NOT started (without one it would edit this tree)"
  else echo "$(basename "$f"): $(python3 -I "$f" . --check 2>&1 | tail -1 | cut -c1-200)"; fi
done
[ "${1:-}" = "--breakages" ] || echo "(with --breakages: whether each script's texts still apply)"
echo "-- the breakage runs the state file records (the commit each was made on):"
runs=$(grep -n -o "fresh cop[a-z]* of [0-9a-f]\{7,40\}" $P/docs/STATUS.md | tail -4 | sed 's/^/STATUS.md line /')
if [ -n "$runs" ]; then echo "$runs"; echo "   the last of them is the commit to compare the script from (bk_changed.py of dental-os-case-breakages)"
else echo "   none found (the words 'fresh copies of <commit>'): read the state file for the last run's commit"; fi

echo
echo "== environment"
if [ -x .venv/bin/python ]; then
  .venv/bin/python -B - <<'PY'
import sys
print("venv python", sys.version.split()[0])
for name in ("dentalcase", "dentalface", "dentalct", "dentalceph", "pytest"):
    try:
        m = __import__(name); print(f"  {name}: {getattr(m, '__file__', '?')}")
    except Exception as exc:
        print(f"  {name}: NOT importable ({type(exc).__name__})")
PY
else
  echo "no .venv/bin/python: run 'uv sync --all-packages' in the clone"
fi
[ -x .venv/bin/dentalface ] && echo "  dentalface command: .venv/bin/dentalface" || echo "  dentalface command: MISSING beside the venv's python (the face tests start it)"
if command -v python3 >/dev/null; then
  python3 -B -c "import playwright" 2>/dev/null && echo "system python3 ($(command -v python3), $(python3 -c 'import sys; print(sys.version.split()[0])')): playwright importable (whether its Chrome is there, only a browser test shows)" || echo "system python3 ($(command -v python3)): NO playwright - the viewer's browser tests will skip (a skip is 'not run')"
else echo "no python3 on the path: the viewer's browser checks and the breakage tools cannot start"; fi
command -v node >/dev/null && echo "node: $(node --version)" || echo "node: missing (a breakage of viewer.js is then not syntax-checked)"
command -v uv >/dev/null && echo "uv: $(uv --version | cut -d' ' -f2)" || echo "uv: MISSING - the environment cannot be made and the breakage scripts cannot run their tests (they call 'uv run'): say so to the user, do not work round it"
[ -d packages/dental-photo/.venv ] && echo "dental-photo environment: packages/dental-photo/.venv" || echo "dental-photo environment: none - tests/test_seg_photo_contract.py skips one test, the contract test makes the fixtures without dental-photo's variants, and make_module_fixtures.py stops in mid-work; make it before the fixture generator or the final repository run (CLAUDE.md, rule 9: cd packages/dental-photo && uv venv && uv pip install -e '.[dev]')"
echo "DENTAL_CASE_PHASE2_CACHE: ${DENTAL_CASE_PHASE2_CACHE:-not set in this shell}"
echo "free disk for temporary folders: $(df -h "${TMPDIR:-/tmp}" | awk 'NR==2{print $4}')   memory: $(free -g 2>/dev/null | awk 'NR==2{print $2" GB"}')   processors: $(nproc 2>/dev/null)"
n=$(pgrep -fc 'pytest' 2>/dev/null); echo "pytest running now: ${n:-0} process(es)"
exit 0
