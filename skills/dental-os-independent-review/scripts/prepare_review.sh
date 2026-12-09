#!/usr/bin/env bash
# Give each reviewer a private clone of the repository and a work folder. Changes nothing in the
# developer's tree.
# Usage: bash prepare_review.sh <review-dir> <letter> [<letter> ...]
#   <review-dir>  a new folder outside the repository (the session's scratch folder)
#   <letter>      one per reviewer; it also starts that reviewer's finding ids (A-01, B-01, ...)
set -eu
[ $# -ge 2 ] || { sed -n '2,7p' "$0"; exit 2; }
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "run it from inside the developer's clone"; exit 2; }
DIR=$1; shift
case "$(cd "$(dirname "$DIR")" 2>/dev/null && pwd)/" in "$ROOT"/*) echo "the review folder must lie outside the repository"; exit 2;; esac
commit=$(git -C "$ROOT" rev-parse --short HEAD)
dirty=$(git -C "$ROOT" status --short | wc -l | tr -d ' ')
[ "$dirty" = 0 ] || echo "WARNING: $dirty changed or untracked files in the developer's tree are NOT in the clones: commit first, or the review misses them"
mkdir -p "$DIR"
for r in "$@"; do
  [ -e "$DIR/$r" ] && { echo "$DIR/$r exists already: choose a new folder"; exit 2; }
  mkdir -p "$DIR/$r/work/scripts"
  git clone -q "$ROOT" "$DIR/$r/dental_os"
  echo "reviewer $r: $DIR/$r  (clone at $(git -C "$DIR/$r/dental_os" rev-parse --short HEAD), work/ for its scripts and REVIEW.md)"
done
echo
echo "commit under review: $commit"
echo "write the brief to:  $DIR/BRIEF.md   (references/brief-template.md)"
echo "python for the reviewers: $ROOT/.venv/bin/python  with  PYTHONPATH=<clone>/packages/<package>/src:<clone>/packages/<package>/tests"
