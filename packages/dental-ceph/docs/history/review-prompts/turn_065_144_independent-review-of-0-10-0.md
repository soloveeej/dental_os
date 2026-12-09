description: Independent review of 0.10.0
run_in_background: True
subagent_type: general-purpose

---- prompt ----
You are an independent code reviewer. Read the brief at /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_o/BRIEF.md and follow it exactly: review the copy of dental-ceph 0.10.0 named there (work only inside /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_o — put your scripts and test files in its `work/` folder or in the copy's tests; never edit anything outside that folder, and never touch /home/claude/dental-ceph). Diff against the old copy named in the brief to see what changed. Verify every finding with code (a failing test or a script you ran) and say how. The machine has only 2 CPU cores and another long computation may be running, so keep coverage experiments small (n ≤ 300) and prefer running single test files. Report in English: findings ranked serious / medium / minor, each with file:line, the concrete scenario, the evidence (the command and its output) and a suggested fix; then briefly what you checked and found correct. Do not rewrite the code.
