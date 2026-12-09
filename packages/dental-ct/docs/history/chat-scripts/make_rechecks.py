"""Write the recheck prompts with the branches' current hashes (after the last rebase)."""
import subprocess
from pathlib import Path

S = Path("/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit")
OUT = S / "recheck_prompts"
RUNS = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit"


def git(*a):
    return subprocess.run(["git", "-C", "/home/claude/wt_s6", *a], capture_output=True, text=True, check=True).stdout.strip()


def short(r):
    return git("rev-parse", "--short", r)


def commits(a, b):
    return ", ".join(git("log", "--reverse", "--format=%h", f"{a}..{b}").split())


S1 = "5de7a00"                      # the stage-1 commit the stage-2 branch is built on
T2, T3, T5 = short("wip/dental-ct-stage2"), short("wip/dental-ct-stage3"), short("wip/dental-ct-stage5")
RULES = f"""Rules as before: work on copies under {RUNS}/<your folder>/ (`git archive` snapshots; the copy's `src` first on an
absolute PYTHONPATH, DENTALCT_CONFIG at the copy's `configs`); every pytest under the shared lock
(`flock {RUNS}/pytest.lock ...`), one at a time, `MALLOC_ARENA_MAX=2`; no full suite; synthetic data only; nothing
written to the repository or its worktrees. Python: /home/claude/dental_os/.venv/bin/python. Report as your final
message: verdict (ready for main or not), a table per finding (fixed / partly / not, with the test), new findings
with severity, the mutant table, what you did not check."""

(OUT / "stages2-3.md").write_text(f"""Recheck of your review of dental-ct stages 2-3 (audit of 17.11.2026: P1-01 ... P1-06, P1-12, P3-01, P3-02).

You reviewed `wip/dental-ct-audit-17-11` at 0389a32 (stage 2 then). The fixes are on branch `wip/dental-ct-stage2`,
tip {T2} (commits {commits(S1, T2)} on top of the stage-1 commit {S1}; worktree /home/claude/wt_s2).
`git -C /home/claude/wt_s2 diff {S1}..{T2} -- packages/dental-ct` is stages 2-3 alone. Stages 4-6 sit on top of it in
other branches - not part of this recheck.

What to read first: the gate record `packages/dental-ct/docs/reviews/2026-11-18-audit-stages2-3.md` - section
"Незалежний огляд" has one row per finding of yours (S1-S6, m1-m12) with what was done; "Мутанти автора" has the
author's mutants (before your review, after it) and the rerun of your 25 survivors on the fixed branch, in three
rounds (the logs: {RUNS}/rev2re/out/log.jsonl, out2/, out3/; the author's own: {RUNS}/mut23/out*/log.jsonl).

Please check, read-only as before:
1. Each of S1-S6 and m1-m12: is the fix right and complete; does a test pin it (name the test); did the fix break
   something next to it. In particular: the three-way mirror check (`fusion.handedness`: the margin is the better
   orientation's median crown fit; "undetermined" also when the mirrored copy does not register or no crown can be
   compared; the jaw limited with `handedness_undetermined`); the report's reasons for "undetermined"; S3 (a
   confirmed renumbering in a doubtful jaw is applied and recorded - `jaws_with_doubtful_scan_side` - the refusal is
   left to the doctor's decision); the journal written before the map and the stale renumbering files removed (m5);
   wrong-side relations not assessed (S4); implant sites without their canal or sinus (S5); the C6/C7 tests (S6).
2. Your surviving mutants (review2/mut/mutants.py): re-run the ones whose anchor still exists against the new tests
   (the record names the six whose anchor the fixes removed and why the author holds H3 and B4 equivalent); say
   which are now killed, which survive and whether the survivors matter.
3. Anything new: a silent path the fixes opened, a text that names a patient's file or a doctor's ID, a claim of the
   README or the record that the code does not hold.

{RULES}
""", encoding="utf-8")

(OUT / "stage4.md").write_text(f"""Recheck of your review 3 of dental-ct (audit of 17.11.2026: P1-07, P1-08, P2-12 - the README calls this stage 4).

You reviewed `wip/dental-ct-stage3` at d6289aa (f8c93d3 + the report fix). The branch was since rebased onto the
fixed stages 2-3; its commits are now {commits(T2, T3)}; tip {T3}, worktree /home/claude/wt_s3.
`git -C /home/claude/wt_s3 diff {T2}..{T3} -- packages/dental-ct` is this stage alone.

What to read first: the gate record `packages/dental-ct/docs/reviews/2026-11-18-audit-stage4.md` - one row per
finding of yours (C1, S1, M1-M6, R1) with what was done, and the author's mutants (your survivors made again on the
fixed code, and new ones for each fix; logs {RUNS}/mut4b/out/log.jsonl and {RUNS}/mut4c/out/log.jsonl).

Please check, read-only as before:
1. C1: the bone is meshed with the canal voxels it encloses (`mesh.bone_with_canals`: a closing by a ball one voxel
   wider than the canal's own largest half-width, only canal voxels added) - is there still a tunnel (your
   canal_tunnel.py / canal_section.py on the new code), a bump outside the bone, or any canal class left out
   (3, 4, 92, 101-105; 101 in the maxilla)? Does the new test fail without the fill, and with the whole canal added?
2. S1 and M1-M6: right, complete, pinned by a test? In particular `require()` (same keys, same values of the same
   type, nothing more, not an object -> refused), the blocked planner file without `numbering_checks`, fusion.json's
   `qa`, `withdraw_numbers` keeping the rest of `qa`, the removal of an earlier canal STL (only a dental-ct header,
   not a link, not in a linked folder; the rest kept with a log line), `volume_review_recorded`.
3. Your 12 surviving mutants (review3/mutants.tsv): re-run them on the new code with the new tests.
4. Anything new, including the README and the record: a claim the code does not hold.

{RULES}
""", encoding="utf-8")

(OUT / "stage5.md").write_text(f"""Second recheck of dental-ct stage 5 (audit of 17.11.2026: the pod - P1-09, P2-01, P2-07, P2-08, P2-11, P3-03,
P3-06, P3-07, P3-08).

Your recheck raised R1-R7. The fixes for them are one commit; the branch `wip/dental-ct-stage5` was since rebased
onto the fixed stages 2-4 (and their new tests), so the hashes changed: the stage's commits are now
{commits(T3, T5)}; tip {T5}, worktree /home/claude/wt_s5. `git -C /home/claude/wt_s5 diff {T3}..{T5} --
packages/dental-ct` is this stage alone; the fixes for R1-R7 are the commit whose subject starts "ct: WIP - stage 5
fixes after the recheck (R1-R7)".

What to read first: the gate record `packages/dental-ct/docs/reviews/2026-11-18-audit-stage5.md` - "Повторна
перевірка" has one row per R1-R7 with what was done; "Мутанти раунду 2" the author's mutants.

Please check, read-only as before:
1. R1-R7: right, complete, pinned by a test? In particular: R1 (`is_pipeline` reads /proc/<pid>/cmdline, else `ps`;
   `trap 'rm -f "$PIDF"' EXIT`; a stale run.pid neither blocks `start` nor lets `stop` kill another process); R2 (the
   gate counts IDs with `dentalct/testlist.py`, the import's own reader; a BOM-only or blank list refused in the
   gate, the CLI and `make_splits`, under the C and the UTF-8 locale); R3 (`voxel_sha256` in slabs of 1<<22 voxels;
   the digest unchanged); R4 (the pipeline's wiring on a fake pod: stub python, planner and trainer); R5
   (`finish_outputs` before `mark_done 8`); R6 (a relative PYTHON whose folder is missing -> exit 2); R7 (the record's
   yes/no field «так»; the gate runs `env -u DENTALCT_LICENCES_MD`).
2. Your 15 surviving mutants: re-run the non-equivalent ones on the new code.
3. Anything new the fixes opened (the fake pod's stubs hiding a real call, a locale or a shell portability problem).

{RULES.replace("no full suite;", "no full suite; do not run `test_nnunet_smoke.py` (the author runs it); only your own processes for the PID scenarios;")}
""", encoding="utf-8")
print("written:", T2, T3, T5)
