subagent_type: general-purpose
description: Independent review of anchor change
run_in_background: True

You are an independent code reviewer for a monorepo at /home/claude/dental_os. Read your brief first and follow it exactly:

/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review-anchor/brief.md

Key constraints (repeated from the brief): the repository is READ-ONLY for you — never edit, stage, commit or push anything in /home/claude/dental_os. Write only inside /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review-anchor/ (your report review.md there, scratch copies and mutants under its work/ subfolder). Run Python that reads copied files with `python -I` where practical; use `uv run` from /home/claude/dental_os to get the workspace environment (e.g. `cd /home/claude/dental_os && uv run pytest packages/dental-ct/tests/test_anchor.py -q -p no:cacheprovider`). The full dental-ct suite takes ~10 minutes on two cores — prefer targeted test files. Another process may be running the dental-seg and dental-ceph suites in the background; that is fine. Do not use the network. All data are synthetic; never invent clinical facts.

Start with `git -C /home/claude/dental_os status --short` and `git -C /home/claude/dental_os diff` (plus the untracked new files) to see the change. Write your findings to review.md in the format the brief asks for, then reply with a short summary (counts of critical/serious/minor findings and surviving mutants, and the path of review.md).
