#!/usr/bin/env bash
# The facts a review brief needs, taken from git and nothing else: the range under review, its commits, the files it
# changed by kind, and - when <head> is HEAD - what is still uncommitted. It changes nothing. Paste the output into
# BRIEF.md: the reviewers must be told what changed, never what the developer concluded about it.
#   bash skills/dental-os-independent-review/scripts/review_packet.sh <base> [<head>] [-- <path>...]
# <base> is the commit the last review worked on (or the last gate); <head> defaults to HEAD. With a path the packet
# is limited to it, e.g.  ... review_packet.sh <base> -- packages/dental-seg
# The files are those changed on <head> since it left <base> (git diff <base>...<head>): commits that others pushed
# to <base> meanwhile are not counted. Lists are cut at 30 lines; a cut is said.
set -u
[ $# -ge 1 ] || { sed -n '2,9p' "$0"; exit 2; }
BASE="$1"; shift
HEAD_REF="HEAD"
if [ $# -ge 1 ] && [ "$1" != "--" ]; then HEAD_REF="$1"; shift; fi
[ "${1:-}" = "--" ] && shift
REPO="$(git rev-parse --show-toplevel)" || exit 1
cd "$REPO" || exit 1
git rev-parse -q --verify "$BASE^{commit}" > /dev/null || { echo "unknown base: $BASE"; exit 2; }
git rev-parse -q --verify "$HEAD_REF^{commit}" > /dev/null \
  || { echo "unknown head: $HEAD_REF (a path goes after --: review_packet.sh <base> -- <path>)"; exit 2; }
git merge-base "$BASE" "$HEAD_REF" > /dev/null 2>&1 \
  || { echo "base and head have no common ancestor in this clone (a shallow clone? run: git fetch --unshallow origin):"
       echo "the changed files cannot be listed"; exit 2; }
n=$(git rev-list --count "$BASE..$HEAD_REF" -- "$@")
echo "range: $(git rev-parse --short "$BASE")..$(git rev-parse --short "$HEAD_REF") ($n commit(s))${*:+, paths: $*}"
git log --format='  %h %s' "$BASE..$HEAD_REF" -- "$@" | cut -c1-140 | head -30
[ "$n" -gt 30 ] && echo "  ... $((n - 30)) more commit(s) not listed"
echo "changed files in the range, by kind:"
git diff --name-status "$BASE...$HEAD_REF" -- "$@" | awk -F'\t' '
  { f=$NF; k="other";
    if (f ~ /(^|\/)tests\//) k="tests"; else if (f ~ /(^|\/)src\//) k="source"; else if (f ~ /(^|\/)scripts\/|\.sh$/) k="scripts";
    else if (f ~ /\.md$|(^|\/)docs\//) k="documents";
    n[k]++; list[k]=list[k] "\n    " $1 " " f }
  END { m=split("source tests scripts documents other", order, " ");
        for (i=1; i<=m; i++) { k=order[i]; if (n[k]) printf "  %s (%d):%s\n", k, n[k], list[k] } }'
echo "size of the change: $(git diff --shortstat "$BASE...$HEAD_REF" -- "$@" | sed 's/^ //')"
if [ "$HEAD_REF" = "HEAD" ]; then
  dirty="$(git status --short -- "$@")"
  if [ -n "$dirty" ]; then
    echo "NOT in the range - uncommitted or untracked. The reviewers' clones hold commits only: commit these first and"
    echo "run this script again, or they are not reviewed:"
    echo "$dirty" | sed 's/^/    /' | head -30
    [ "$(echo "$dirty" | wc -l)" -gt 30 ] && echo "    ... more not listed"
  else
    echo "working tree: clean - the range is everything"
  fi
fi
echo "for the brief: name the heavy jobs already running on this machine (a full test run, a trial run of a pod script)"
echo "so that no reviewer starts them again."
