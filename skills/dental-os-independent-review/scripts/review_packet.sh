#!/usr/bin/env bash
# The facts a reviewer's task needs, taken from git and nothing else (read-only): the clone, the range, its commits,
# the files changed by kind, what is still uncommitted or untracked. Paste the output into the task; the reviewer
# must be told what changed, never what you concluded about it.
#   bash skills/dental-os-independent-review/scripts/review_packet.sh <base> [<head>] [-- <path>...]
# <base> is the last reviewed or pushed state (a commit, or origin/main); <head> defaults to HEAD. With a path the
# packet is limited to it, e.g.  ... review_packet.sh origin/main -- packages/dental-seg
set -u
[ $# -ge 1 ] || { sed -n '2,8p' "$0"; exit 2; }
BASE="$1"; shift
HEAD_REF="HEAD"
if [ $# -ge 1 ] && [ "$1" != "--" ]; then HEAD_REF="$1"; shift; fi
[ "${1:-}" = "--" ] && shift
REPO="$(git rev-parse --show-toplevel)" || exit 1
cd "$REPO" || exit 1
git rev-parse -q --verify "$BASE^{commit}" > /dev/null || { echo "unknown base: $BASE"; exit 2; }
echo "repository: $REPO"
echo "range: $(git rev-parse --short "$BASE")..$(git rev-parse --short "$HEAD_REF") ($(git rev-list --count "$BASE..$HEAD_REF" -- "$@") commit(s))${*:+, paths: $*}"
git log --format='  %h %s' "$BASE..$HEAD_REF" -- "$@" | cut -c1-140 | head -30
echo "changed files in the range, by kind:"
git diff --name-status "$BASE" "$HEAD_REF" -- "$@" | awk '
  { f=$NF; k="other";
    if (f ~ /(^|\/)tests\//) k="tests"; else if (f ~ /\/src\//) k="source"; else if (f ~ /\/scripts\/|\.sh$/) k="scripts";
    else if (f ~ /\.md$|\/docs\//) k="documents";
    n[k]++; list[k]=list[k] "\n    " $1 " " f }
  END { for (k in n) printf "  %s (%d):%s\n", k, n[k], list[k] }'
echo "size of the change: $(git diff --shortstat "$BASE" "$HEAD_REF" -- "$@" | sed 's/^ //')"
if [ "$HEAD_REF" = "HEAD" ]; then
  dirty="$(git status --short -- "$@")"
  if [ -n "$dirty" ]; then
    echo "NOT in the range - uncommitted or untracked (name them to the reviewer or commit first):"
    echo "$dirty" | sed 's/^/    /' | head -30
  else
    echo "working tree: clean - the range is everything"
  fi
fi
echo "for the task: the reviewer changes nothing in $REPO; scratch files go to a new folder outside it; say which heavy"
echo "jobs are already running here (a full test run, a smoke run) so that the reviewer does not start them again."
