#!/bin/bash
# Assisted replay of the phase build (turns 1-45): replay, and before phases 3 and 4 put in place the inputs that
# research agents and the phase-2 assembly had produced and the chat history does not hold (stand-ins: the tables the
# sandbox itself built, else the first committed versions from the repository).
# usage: assisted_replay.sh <sandbox dir>          (run from the rescue folder)
SB=$1; REPO=/home/claude/dental_os; FIRST=9674e5f; DOCS=packages/dental-ct/docs/ct-analysis
python3 -I sandbox_replay.py 1 17 "$SB" --fresh > "$SB.seg1.out" 2>&1
H="$SB/home/docs/ct-analysis"; mkdir -p "$H"
seed() {  # seed <name in docs> <sandbox-built file or ->
  if [ -f "$H/$1" ]; then echo "kept    $1 (built by the replay)"; return; fi
  if [ "$2" != "-" ] && [ -f "$2" ]; then cp "$2" "$H/$1"; echo "seeded  $1 from the sandbox build $2"; return; fi
  git -C "$REPO" show "$FIRST:$DOCS/$1" > "$H/$1" 2>/dev/null && echo "seeded  $1 from the repository at $FIRST" || { rm -f "$H/$1"; echo "MISSING $1"; }
}
{
echo "== seeds before phase 3 (turn 18)"
seed phase2-requirements.csv "$SB/scr/p2/out/requirements.csv"
seed phase2-traceability.csv "$SB/scr/p2/out/traceability.csv"
seed phase2-architecture.md -
seed phase1-coverage.md "$SB/scr/p1/draft/phase1-coverage.md"
} > "$SB.seeds.txt"
python3 -I sandbox_replay.py 18 25 "$SB" > "$SB.seg2.out" 2>&1
{
echo "== seeds before phase 4 (turn 26)"
for f in phase3-risk-regulatory.md phase3-hazards.csv phase3-breakage-tests.csv phase3-requirements-delta.csv phase3-documents.csv phase3-sources.csv; do seed $f -; done
} >> "$SB.seeds.txt"
python3 -I sandbox_replay.py 26 45 "$SB" > "$SB.seg3.out" 2>&1
{
echo "== comparison with the repository (first committed version $FIRST, then HEAD)"
for f in $(find "$SB/scr" "$SB/home" -type f \( -name "*.csv" -o -name "phase*.md" -o -name "*.schema.json" -o -name "snapshot*.json" \) | sort); do
  b=$(basename "$f")
  for cand in "$b" "phase2-$b" "phase3-$b" "phase4-$b"; do
    if git -C "$REPO" cat-file -e "$FIRST:$DOCS/$cand" 2>/dev/null; then
      if git -C "$REPO" show "$FIRST:$DOCS/$cand" | cmp -s - "$f"; then r="IDENTICAL(first)"; else r="differs(first:$(git -C "$REPO" show "$FIRST:$DOCS/$cand" | diff - "$f" | grep -c '^[<>]'))"; fi
      if cmp -s "$REPO/$DOCS/$cand" "$f"; then r="$r IDENTICAL(head)"; fi
      echo "$r  ${f#$SB/}  ~ $cand"
    fi
  done
done
} > "$SB.compare.txt"
echo DONE >> "$SB.compare.txt"
