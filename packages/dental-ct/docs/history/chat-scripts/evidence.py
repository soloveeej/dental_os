"""Copy the gates' evidence of the dental-ct audit of 17.11.2026 into a worktree (the audit's P2-05 and its process
rule: the mutant lists, their logs, the full-suite logs and the reviewers' reports live in the repository, not only
in a session's workspace).  usage: evidence.py <worktree> <stage> [<stage> ...]   stages: 2-3, 4, 5, 6"""
import shutil
import sys
from pathlib import Path

S = Path("/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit")
WT = Path(sys.argv[1])
DEST = WT / "packages" / "dental-ct" / "docs" / "reviews" / "evidence"
STAGES = {
    "2-3": ("2026-11-18-stages2-3", [
        ("review2/mut/mutants.py", "reviewer-mutants.py"),
        ("review_aac053afb75a1a6b4.txt", "review.md"),
        ("mutants_stage2.py", "author-mutants-before-review.py"),
        ("mutants_stage2.log", "author-mutants-before-review.log"),
        ("mut23/run.py", "author-mutants-after-review.py"),
        ("mut23/out/log.jsonl", "author-mutants-after-review.jsonl"),
        ("mut23/run2.py", "author-mutants-after-review-2.py"),
        ("mut23/out2/log.jsonl", "author-mutants-after-review-2.jsonl"),
        ("rev2re/run.py", "reviewer-survivors-rerun.py"),
        ("rev2re/out/log.jsonl", "reviewer-survivors-rerun.jsonl"),
        ("rev2re/run2.py", "reviewer-survivors-rerun-2.py"),
        ("rev2re/out2/log.jsonl", "reviewer-survivors-rerun-2.jsonl"),
        ("recheck_stages2-3.md", "recheck.md"),
    ]),
    "4": ("2026-11-18-stage4", [
        ("review3/mutants.tsv", "reviewer-mutants.tsv"),
        ("review_ae7a8f942705eb62f.txt", "review.md"),
        ("mut4b/run.py", "author-mutants.py"),
        ("mut4b/out/log.jsonl", "author-mutants.jsonl"),
        ("mut4c/run.py", "author-mutants-2.py"),
        ("mut4c/out/log.jsonl", "author-mutants-2.jsonl"),
        ("recheck_stage4.md", "recheck.md"),
    ]),
    "5": ("2026-11-18-stage5", [
        ("review5/mutants.tsv", "reviewer-mutants.tsv"),
        ("review5_round1.txt", "review.md"),
        ("review5_recheck.txt", "recheck-1.md"),
        ("mut5b/run.py", "author-mutants.py"),
        ("mut5b/out/log.jsonl", "author-mutants.jsonl"),
        ("mut5c/run.py", "author-mutants-2.py"),
        ("mut5c/out/log.jsonl", "author-mutants-2.jsonl"),
        ("mut5c/run2.py", "author-mutants-3.py"),
        ("mut5c/out2/log.jsonl", "author-mutants-3.jsonl"),
        ("recheck_stage5.md", "recheck-2.md"),
    ]),
    "6": ("2026-11-25-stage6", [
        ("mut6b/run.py", "author-mutants-slabs.py"),
        ("mut6b/out/log.jsonl", "author-mutants-slabs.jsonl"),
        ("mut6c/run.py", "author-mutants.py"),
        ("mut6c/out/log.jsonl", "author-mutants.jsonl"),
        ("casefix/compare.py", "outputs-compare.py"),
        ("casefix/diffpaths.py", "outputs-diff-by-key.py"),
        ("review6/report.md", "review.md"),
        ("recheck_stage6.md", "recheck.md"),
    ]),
}
README = """# Evidence of the gate

Files of the gate of this stage of the dental-ct audit of 17.11.2026, kept in the repository as the audit asks
(P2-05; its process rule "the gate accepts only what lies in the repository"): the mutant lists (scripts) with their
logs (one JSON line per mutant: `killed` - a test failed, `SURVIVED` - every named test passed, `rc=...` - the run
itself failed), the independent reviewer's report and recheck as the reviewer returned them, and the full-suite logs
of the trees the stage landed with. The scripts ran in the session's workspace (their paths name it); each makes one
exact change in a copy of the package and runs the named tests of the copy. Only synthetic data (the package's
phantoms) was used.
"""


def main() -> None:
    for st in sys.argv[2:]:
        name, files = STAGES[st]
        d = DEST / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "README.md").write_text(README, encoding="utf-8")
        for src, dst in files:
            p = S / src
            if p.is_file():
                shutil.copyfile(p, d / dst)
                print("copied ", src, "->", (d / dst).relative_to(WT))
            else:
                print("MISSING", src)


if __name__ == "__main__":
    main()
