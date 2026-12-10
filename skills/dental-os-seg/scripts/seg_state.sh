#!/usr/bin/env bash
# dental-seg at a glance. It changes no file of the working tree; it does run `git fetch`, so the remote-tracking
# refs move. It shows where the clone stands against origin/main, the last dental-seg commits, the
# last decision and issue ids (take the next free one only after this fetch), the schema draft, the headings of
# "Next step" in docs/STATUS.md, and what this environment has (uv, torch, model files against the registry).
#   bash skills/dental-os-seg/scripts/seg_state.sh [path-to-the-clone]
set -u
REPO="${1:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
cd "$REPO" || exit 1
PKG=packages/dental-seg
[ -f "$PKG/docs/STATUS.md" ] || { echo "not a dental_os clone: $REPO"; exit 1; }

echo "== repository =="
git fetch -q origin 2>/dev/null || echo "(git fetch failed: the lines below show the last fetched state)"
git rev-parse -q --verify origin/main > /dev/null || { echo "this clone has no origin/main: nothing to compare with"; exit 1; }
echo "HEAD $(git rev-parse --short HEAD) | origin/main $(git rev-parse --short origin/main)" \
     "| ahead $(git rev-list --count origin/main..HEAD) | behind $(git rev-list --count HEAD..origin/main)"
[ "$(git rev-parse --is-shallow-repository)" = "true" ] \
  && echo "SHALLOW clone: 'git merge-base --is-ancestor' and 'git log' lie here - run: git fetch --unshallow origin"
dirty=$(git status --short | wc -l)
[ "$dirty" -gt 0 ] && { echo "working tree: $dirty changed or untracked path(s)"; git status --short | head -8; }
stashes=$(git stash list | wc -l); [ "$stashes" -gt 0 ] && echo "stash: $stashes entr(y/ies) - look before you leave"

echo "== last dental-seg commits on origin/main =="
git log --format='%h %ad %s' --date=short -6 origin/main -- "$PKG" | cut -c1-140

echo "== last ids (after the fetch above; origin/main) =="
last() { git show "origin/main:$PKG/$1" 2>/dev/null | grep -oE "$2" | sort -t- -k2 -n | tail -1; }
echo "decisions: $(last docs/decisions.md '^### G-[0-9]+' | cut -c5-) (the user's), $(last docs/decisions.md '^### D-[0-9]+' | cut -c5-) (mine)" \
     "| known issues: $(last KNOWN_ISSUES.md '^\| K-[0-9]+' | cut -c3-) | schema $(git show "origin/main:$PKG/src/dentalseg/document.py" 2>/dev/null | grep -E '^SCHEMA_DRAFT *=' | head -1 | cut -d'"' -f2)"

echo "== Next step (docs/STATUS.md on origin/main, first line of each item; read the section itself) =="
git show "origin/main:$PKG/docs/STATUS.md" | awk '/^## Next step/{on=1; next} on && /^## /{on=0} on' \
  | grep -E '^[0-9]+[a-z]?\. ' | cut -c1-150

echo "== environment =="
echo "uv: $(uv --version 2>/dev/null || echo missing) | python: $(python3 --version 2>&1)" \
     "| torch: $(python3 -c 'import torch; print(torch.__version__)' 2>/dev/null || echo 'not installed (torch tests skip)')"
for m in teeth3ds_v1.pt main_v1.pt cand_b.pt; do
  f="$PKG/models/$m"
  if [ -f "$f" ]; then
    sha=$( (sha256sum "$f" 2>/dev/null || shasum -a 256 "$f") | cut -d' ' -f1)     # Linux, else macOS
    want=$(awk -v m="$m" '/^archives:/{exit} $1=="file:"{f=$2} $1=="sha256:" && f==m {print $2; exit}' models/registry.yaml)
    if [ ${#sha} -ne 64 ]; then
      echo "$f: present, sha256 NOT computed (no sha256sum or shasum here) - not compared with the registry"
    elif [ -z "$want" ]; then
      echo "$f: present, but models/registry.yaml has no entry 'file: $m' - not compared"
    elif [ "$sha" = "$want" ]; then
      echo "$f: present, sha256 as registered for $m"
    else
      echo "$f: present, sha256 is NOT the one registered for $m - do not use it"
    fi
  else
    echo "$f: missing (model tests skip; restore_models.py brings it back from the owner's archives)"
  fi
done
