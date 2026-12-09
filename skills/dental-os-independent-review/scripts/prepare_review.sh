#!/usr/bin/env bash
# Give each reviewer a private clone of the repository and a work folder, all outside the
# developer's tree: nothing in that tree is changed, and a reviewer's clone has no remote to push to.
# Usage: bash prepare_review.sh <review-dir> <letter> [<letter> ...]     (run inside the developer's clone)
#   <review-dir>  a folder outside the repository (the session's scratch folder); made if absent
#   <letter>      one per reviewer; it also starts that reviewer's finding ids (E-01, F-01, ...).
#                 Take letters that no earlier review record of the package has used.
# Exit 2 and nothing made: the folder lies inside the repository, or a reviewer's folder exists.
# A clone that fails halfway leaves the folders of the reviewers before it: start again in a new folder.
set -eu
if [ $# -lt 2 ]; then sed -n '2,9p' "$0"; exit 2; fi
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "run it from inside the developer's clone"; exit 2; }
ROOT=$(cd "$ROOT" && pwd -P)
DIR=$1; shift
ABS=$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$DIR")
case "$ABS/" in "$ROOT"/*) echo "the review folder must lie outside the repository ($ROOT): $ABS"; exit 2;; esac
for r in "$@"; do
  case "$r" in ""|*[!A-Za-z0-9_-]*) echo "a reviewer's letter is made of letters and digits: '$r'"; exit 2;; esac
  if [ -e "$ABS/$r" ]; then echo "$ABS/$r exists already: choose a new folder or a new letter"; exit 2; fi
done
commit=$(git -C "$ROOT" rev-parse --short HEAD)
dirty=$(git -C "$ROOT" status --short | wc -l | tr -d ' ')
if [ "$dirty" != 0 ]; then
  echo "WARNING: $dirty changed or untracked files in the developer's tree are NOT in the clones: commit first, or the review misses them"
fi
if [ "$(git -C "$ROOT" rev-parse --is-shallow-repository 2>/dev/null)" = true ]; then
  echo "WARNING: the developer's clone is shallow, so the reviewers' clones are too: git log of the scope may be cut (git fetch --unshallow origin first)"
fi
mkdir -p "$ABS"
for r in "$@"; do
  mkdir -p "$ABS/$r/work/scripts" "$ABS/$r/work/out"
  git clone -q "$ROOT" "$ABS/$r/dental_os"
  git -C "$ABS/$r/dental_os" remote remove origin
  echo "reviewer $r: $ABS/$r  (clone at $(git -C "$ABS/$r/dental_os" rev-parse --short HEAD), no remote; work/scripts, work/out, work/REVIEW.md)"
done
echo
echo "commit under review: $commit"
echo "write the brief to:  $ABS/BRIEF.md   (references/brief-template.md)"
if [ -x "$ROOT/.venv/bin/python" ]; then
  echo "python for the reviewers: PATH=$ROOT/.venv/bin:\$PATH python, with PYTHONPATH=<clone>/packages/<package>/src:<clone>/packages/<package>/tests"
else
  echo "WARNING: $ROOT/.venv/bin/python is missing: build the developer's environment before the reviewers start"
fi
